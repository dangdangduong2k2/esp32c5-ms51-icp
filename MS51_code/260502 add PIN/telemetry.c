#ifndef _MS51_TELEMETRY_C_
#define _MS51_TELEMETRY_C_

#include "telemetry.h"

/*
 * UART1 shares the two existing ICP wires only while the MS51 is running:
 *
 *   P0.2 / ICE_CLK  <- ESP32-S3 GPIO5 (UART1 RXD)
 *   P1.6 / ICE_DAT  -> ESP32-S3 GPIO6 (UART1 TXD)
 *
 * The ESP32 removes its UART peripheral from both GPIOs before it enters ICP,
 * so the programmer and runtime UART never own the wires at the same time.
 */

#define TELEMETRY_INTERVAL_MS       1000UL
#define TELEMETRY_RX_FRAME_TIMEOUT_MS 250UL
#define TELEMETRY_TX_BUFFER_SIZE    512u
#define TELEMETRY_RX_BUFFER_SIZE    256u
#define TELEMETRY_CONFIG_SIZE       217u

/* Binary UART protocol.  It is deliberately length-delimited so the raw
 * app.py EEPROM image can be transferred without escaping its bytes.
 *
 * Request:  A5 command sequence length payload... crc16_hi crc16_lo
 * Response: A6 command sequence status length payload... crc16_hi crc16_lo
 * CRC16-CCITT covers every byte after the SOF through the payload.
 */
#define TELEMETRY_REQUEST_SOF       0xA5u
#define TELEMETRY_RESPONSE_SOF      0xA6u
#define TELEMETRY_COMMAND_GET       0x47u /* 'G' */
#define TELEMETRY_COMMAND_SET       0x53u /* 'S' */
#define TELEMETRY_COMMAND_THERMAL 0x55u
#define TELEMETRY_COMMAND_SAFETY 0x56u
#define TELEMETRY_COMMAND_UNLOCK 0x57u
#define TELEMETRY_COMMAND_SET_LOCAL 0x58u /* Basic settings only; keep live protection state. */
#define TELEMETRY_COMMAND_STOP 0x5Au /* One byte: 1 STOP, 0 START. */
#define TELEMETRY_COMMAND_TRIGGER 0x54u /* source, active; renewed every 500 ms */
#define TELEMETRY_COMMAND_MODE      0x4Du /* M: one byte COOL=0, ICE_FLUSH=1 */

#define TELEMETRY_STATUS_OK          0u
#define TELEMETRY_STATUS_BAD_FRAME   1u
#define TELEMETRY_STATUS_BAD_CONFIG  2u
#include "usage_renew.c"

typedef enum {
	telemetry_rx_wait_sof = 0,
	telemetry_rx_state_command,
	telemetry_rx_state_sequence,
	telemetry_rx_state_length,
	telemetry_rx_state_data,
	telemetry_rx_state_crc_high,
	telemetry_rx_state_crc_low
} telemetry_rx_state_t;

static volatile uint8_t xdata telemetry_tx_busy;
static volatile uint16_t xdata telemetry_tx_index;
static volatile uint16_t xdata telemetry_tx_length;
static uint8_t xdata telemetry_tx_buffer[TELEMETRY_TX_BUFFER_SIZE];
static TICK_TYPE xdata telemetry_tick;
static uint8_t xdata telemetry_buffer_overflow;

/* UART1 RX is kept extremely short in the ISR.  The main loop parses this
 * 256-byte ring, so a whole 223-byte SET frame fits even when the control loop
 * is temporarily busy updating displays or relays. */
static uint8_t xdata telemetry_rx_buffer[TELEMETRY_RX_BUFFER_SIZE];
static volatile uint8_t xdata telemetry_rx_head;
static volatile uint8_t xdata telemetry_rx_tail;
static volatile uint8_t xdata telemetry_rx_overflow;

static telemetry_rx_state_t xdata telemetry_rx_state;
static uint8_t xdata telemetry_rx_command;
static uint8_t xdata telemetry_rx_sequence;
static uint8_t xdata telemetry_rx_length;
static uint8_t xdata telemetry_rx_index;
static uint16_t xdata telemetry_rx_crc;
static uint16_t xdata telemetry_rx_received_crc;
static uint8_t xdata telemetry_rx_payload[TELEMETRY_CONFIG_SIZE];
static uint8_t xdata telemetry_command_pending;
static uint8_t xdata telemetry_pending_command;
static uint8_t xdata telemetry_pending_sequence;
static TICK_TYPE xdata telemetry_rx_tick;

static uint8_t xdata telemetry_response_pending;
static uint8_t xdata telemetry_response_command;
static uint8_t xdata telemetry_response_sequence;
static uint8_t xdata telemetry_response_status;
static uint8_t xdata telemetry_response_with_config;
static uint8_t xdata telemetry_reset_after_response;
static volatile uint8_t xdata telemetry_reset_after_tx;
static volatile uint8_t xdata telemetry_reset_ready;

static uint16_t telemetry_crc16_update(uint16_t crc, uint8_t value)
{
	uint8_t bit_index;
	crc ^= (uint16_t)value << 8;
	for (bit_index = 0; bit_index < 8; ++bit_index)
	{
		if (crc & 0x8000u)
			crc = (uint16_t)((crc << 1) ^ 0x1021u);
		else
			crc <<= 1;
	}
	return crc;
}

static void telemetry_append_char(uint8_t value)
{
	if (telemetry_tx_length < TELEMETRY_TX_BUFFER_SIZE)
	{
		telemetry_tx_buffer[telemetry_tx_length++] = value;
	}
	else
	{
		telemetry_buffer_overflow = 1;
	}
}

static void telemetry_append_text(const char code *text)
{
	if (text == 0)
		return;
	while (*text)
	{
		telemetry_append_char((uint8_t)*text++);
	}
}

static void telemetry_append_u16(uint16_t value)
{
	uint8_t xdata digits[5];
	uint8_t count = 0;
	do
	{
		digits[count++] = (uint8_t)('0' + (value % 10));
		value /= 10;
	} while (value && count < sizeof(digits));

	while (count)
	{
		telemetry_append_char(digits[--count]);
	}
}

static void telemetry_append_var_prefix(const char code *name)
{
	telemetry_append_text("@var,");
	telemetry_append_text(name);
	telemetry_append_char(',');
}

static void telemetry_append_var_text(const char code *name, const char code * xdata value)
{
	telemetry_append_var_prefix(name);
	telemetry_append_text(value);
	telemetry_append_char('\r');
	telemetry_append_char('\n');
}

static void telemetry_append_var_u16(const char code *name, uint16_t xdata value)
{
	telemetry_append_var_prefix(name);
	telemetry_append_u16(value);
	telemetry_append_char('\r');
	telemetry_append_char('\n');
}

static const char code *telemetry_mode_text(void)
{
	switch (program)
	{
	case COOL:
		return "COOL";
	case ICE_FLUSH:
		return "ICE_FLUSH";
	case SETTING:
		return "SETTING";
	case ADVANCE_SETTING:
		return "ADVANCE_SETTING";
	case PASSWORD_CHECK:
	case PASSWORD_CHANGE:
	case PASSWORD_TIME_SETTING:
	case PASSWORD_BACKUP:
		return "PASSWORD_CONFIG";
	case IDLE:
	default:
		return "IDLE";
	}
}

static uint8_t telemetry_segment_to_digit(uint8_t segment, uint8_t xdata *digit)
{
	uint8_t i;
	for (i = 0; i < 10; ++i)
	{
		if (segment == seg_map[i])
		{
			*digit = i;
			return 1;
		}
	}
	return 0;
}

/* Decode the actual three-digit image last written to a TM1650 display. */
static uint8_t telemetry_display_number(TM1650_class xdata *display, uint16_t xdata * xdata value)
{
	uint8_t xdata i;
	uint8_t xdata digit;
	uint8_t xdata saw_digit = 0;
	uint8_t xdata saw_leading_blank = 0;
	uint16_t xdata multiplier = 1;
	uint16_t xdata result = 0;

	for (i = 0; i < display->info.DIG; ++i)
	{
		if (display->dt_write[i] == sMap(OFF))
		{
			if (!saw_digit)
				return 0;
			saw_leading_blank = 1;
		}
		else
		{
			if (saw_leading_blank ||
				!telemetry_segment_to_digit(display->dt_write[i], &digit))
				return 0;
			result += (uint16_t)digit * multiplier;
			saw_digit = 1;
		}
		multiplier *= 10;
	}

	if (!saw_digit)
		return 0;
	*value = result;
	return 1;
}

static uint8_t telemetry_display_contains_time(void)
{
	if (show_his || popup_timeout)
		return 0;
	return program == COOL || program == ICE_FLUSH || program == SETTING;
}

static void telemetry_append_display(const char code *name, TM1650_class xdata * xdata display)
{
	uint16_t xdata value;
	if (telemetry_display_contains_time() && telemetry_display_number(display, &value))
	{
		telemetry_append_var_u16(name, value);
	}
	else
	{
		telemetry_append_var_text(name, "N/A");
	}
}

/* The running phase is authoritative even while displayed minutes are unchanged.
 * HCF can hold the main countdown; history/popups do not display that timer. */
static const char code *telemetry_countdown_active(void)
{
	uint16_t xdata displayed;
	if ((program != COOL && program != ICE_FLUSH) || !program_init ||
		eData.shutdown || controller_stopped || hcf_mode_timeout || countdown == 0 || show_his || popup_timeout)
		return "NONE";
	/* HCF OP still counts even when its green display stays at zero. */
	if (progress == OP)
	{
		return telemetry_display_number(&GREEN, &displayed) ? "GREEN" : "NONE";
	}
	if (progress == CL)
		return telemetry_display_number(&RED, &displayed) ? "RED" : "NONE";
	return "NONE";
}

static void telemetry_build_snapshot(void)
{
	uint8_t relay1_on;
	uint8_t relay2_on;
	uint8_t relay3_on;
	uint8_t saved_ea;

	telemetry_tx_length = 0;
	telemetry_buffer_overflow = 0;
	saved_ea = EA;
	EA = 0;
	/* ON/OFF macros update these logical states, independent of relay polarity. */
	relay1_on = RL1_output_is_on;
	relay2_on = RL2_output_is_on;
	relay3_on = RL3_output_is_on;
	EA = saved_ea;

	telemetry_append_var_u16("unlock_v", 1);
    telemetry_append_var_u16("local_settings", 2);
    telemetry_append_var_u16("usage_v", 2);
    telemetry_append_var_u16("stop_v", 1);
    telemetry_append_var_u16("stopped", controller_stopped);
    telemetry_append_var_prefix("usage_id");
    {
        uint8_t i, value;
        static const char code digits[] = "0123456789abcdef";
        for (i = 0; i < 16; ++i) {
            value = eData.usage_mark == USAGE_RECEIPT_MARK ? eData.usage_token[i] : 0;
            telemetry_append_char(digits[value >> 4]);
            telemetry_append_char(digits[value & 15]);
        }
        telemetry_append_char('\r'); telemetry_append_char('\n');
    }
    telemetry_append_var_u16("pin_state", password_remote_state());
	telemetry_append_var_text("mode", telemetry_mode_text());
	telemetry_append_var_text("mode_source", mode_from_app ? "APP" : "PHYSICAL");
	telemetry_append_var_u16("selected_mode", (uint16_t)switch_state);
	telemetry_append_display("green_min", &GREEN);
	telemetry_append_display("red_min", &RED);
	telemetry_append_var_text("countdown_active", telemetry_countdown_active());
	telemetry_append_var_text("relay1", relay1_on ? "ON" : "OFF");
	telemetry_append_var_text("relay2", relay2_on ? "ON" : "OFF");
	telemetry_append_var_text("relay3", relay3_on ? "ON" : "OFF");
    telemetry_append_var_u16("thermal_v", 1);
    telemetry_append_var_u16("safe_v", 1);
    telemetry_append_var_u16("sig_source", 0); /* physical SIG, regardless of saved app source */
    telemetry_append_var_text("sig_active", signal_read() ? "OFF" : "ON");
    telemetry_append_var_u16("sig_link", 1); /* physical input needs no temperature heartbeat */
}

static void telemetry_start_transmit(void)
{
	uint8_t saved_ea;
	uint8_t saved_sfrs;

	if (telemetry_buffer_overflow || telemetry_tx_length == 0 || telemetry_tx_busy)
		return;

	saved_ea = EA;
	EA = 0;
	saved_sfrs = SFRS;
	telemetry_tx_busy = 1;
	telemetry_tx_index = 1;
	SFRS = 0;
	TI_1 = 0;
	SBUF_1 = telemetry_tx_buffer[0];
	/* EIE1.0 stays enabled permanently so RX remains live between snapshots. */
	SFRS = saved_sfrs;
	EA = saved_ea;
}

static void telemetry_reset_rx_parser(void)
{
	telemetry_rx_state = telemetry_rx_wait_sof;
	telemetry_rx_command = 0;
	telemetry_rx_sequence = 0;
	telemetry_rx_length = 0;
	telemetry_rx_index = 0;
	telemetry_rx_crc = 0xFFFFu;
	telemetry_rx_received_crc = 0;
}

static uint16_t telemetry_read_u16_be(const uint8_t xdata *blob)
{
	return (uint16_t)(((uint16_t)blob[0] << 8) | blob[1]);
}

static uint32_t telemetry_read_u32_be(const uint8_t xdata *blob)
{
	return ((uint32_t)blob[0] << 24) | ((uint32_t)blob[1] << 16) |
		   ((uint32_t)blob[2] << 8) | blob[3];
}

/* Compact constraints keep the full wire validator within MS51 code space.
 * Each pair is a byte offset and its inclusive maximum. */
static const uint8_t code telemetry_byte_caps[] = {
    0x12,90, 0x13,1, 0x14,1, 0x15,1, 0x16,1, 0x17,1,
    0x1A,7, 0x1B,7, 0x1C,1, 0x1D,1, 0x1E,3, 0x1F,1,
    0x26,1, 0x27,1, 0x28,1, 0x29,1, 0x2A,1, 0x2B,1, 0x2C,1,
    0xC3,1, 0xC4,90
};
static const uint8_t code telemetry_word_caps[] = {0x18,0x20,0x22,0xC5,0xC7,0xCC,0xD0};

static uint8_t telemetry_config_blob_is_valid(const uint8_t xdata * xdata blob)
{
    uint8_t xdata i;
    uint8_t xdata offset;
    uint16_t xdata minimum, maximum;
    if (blob[0] != eeprom_init_val || blob[0x11] == 0) return 0;
    for (i=1; i<17; i+=4) {
        /* Public times are uint32 BE, but the accepted range is only1..999. */
        if (blob[i] || blob[i+1]) return 0;
        minimum=telemetry_read_u16_be(blob+i+2);
        if (!minimum || minimum>999) return 0;
    }
    for(i=0;i<sizeof(telemetry_byte_caps);i+=2)
        if(blob[telemetry_byte_caps[i]]>telemetry_byte_caps[i+1]) return 0;
    for(i=0;i<3;++i)
        if(telemetry_read_u16_be(blob+telemetry_word_caps[i])>999) return 0;
    if(!telemetry_read_u16_be(blob+0x22) || telemetry_read_u16_be(blob+0x24)>90) return 0;
    for(i=0;i<6;++i) {
        offset=i*2;
        minimum=telemetry_read_u16_be(blob+0xAB+offset);
        maximum=telemetry_read_u16_be(blob+0xB7+offset);
        if(minimum>maximum) return 0;
        if(i<4) { if(!minimum || maximum>999) return 0; }
        else if(maximum>90) return 0;
    }
    /* no-PIN is a canonical all-zero block, not just a disabled flag. */
    if(!blob[0xD4]) {
        for(i=0xC5;i<=0xD8;++i) if(blob[i]) return 0;
        return 1;
    }
    if(blob[0xD4]!=1 || blob[0xD2]>1 || blob[0xD3]>1 || blob[0xD5]>1 ||
       !blob[0xD6] || blob[0xD6]>99 || !telemetry_read_u16_be(blob+0xD0)) return 0;
    for(i=3;i<sizeof(telemetry_word_caps);++i)
        if(telemetry_read_u16_be(blob+telemetry_word_caps[i])>999) return 0;
    if(telemetry_read_u16_be(blob+0xC9) || blob[0xCB] || blob[0xCE] ||
       blob[0xCF] || blob[0xD7] || blob[0xD8]) return 0;
    return 1;
}

static void telemetry_schedule_config_response(uint8_t command, uint8_t sequence,
										 uint8_t status, uint8_t with_config,
										 uint8_t reset_after_response)
{
	telemetry_response_command = command;
	telemetry_response_sequence = sequence;
	telemetry_response_status = status;
	telemetry_response_with_config = with_config;
	telemetry_reset_after_response = reset_after_response;
	telemetry_response_pending = 1;
}

static void telemetry_build_config_response(void)
{
	uint8_t xdata index;
	uint8_t xdata length = telemetry_response_with_config ? TELEMETRY_CONFIG_SIZE : 0;
	uint16_t xdata crc = 0xFFFFu;

	telemetry_tx_length = 0;
	telemetry_buffer_overflow = 0;
	telemetry_append_char(TELEMETRY_RESPONSE_SOF);
	telemetry_append_char(telemetry_response_command);
	crc = telemetry_crc16_update(crc, telemetry_response_command);
	telemetry_append_char(telemetry_response_sequence);
	crc = telemetry_crc16_update(crc, telemetry_response_sequence);
	telemetry_append_char(telemetry_response_status);
	crc = telemetry_crc16_update(crc, telemetry_response_status);
	telemetry_append_char(length);
	crc = telemetry_crc16_update(crc, length);
	for (index = 0; index < length; ++index)
	{
		telemetry_append_char(AP_EEPROM_RAM_Read(index));
		crc = telemetry_crc16_update(crc, AP_EEPROM_RAM_Read(index));
	}
	telemetry_append_char((uint8_t)(crc >> 8));
	telemetry_append_char((uint8_t)crc);
}

static uint8_t telemetry_local_editable(uint8_t index)
{
    return (index >= 1 && index <= 0x10) || index == 0x15 || index == 0x16 ||
        (index == 0x12 && AP_EEPROM_RAM_Read(0xC3) == 1 && (AP_EEPROM_RAM_Read(0x29) == 1 || AP_EEPROM_RAM_Read(0x17) == 1)) ||
        (index == 0xC4 && AP_EEPROM_RAM_Read(0xC3) == 1 && (AP_EEPROM_RAM_Read(0x29) == 1 || AP_EEPROM_RAM_Read(0x17) == 0)) ||
        (index == 0x13 && AP_EEPROM_RAM_Read(0x27) == 1) ||
        (index == 0x14 && AP_EEPROM_RAM_Read(0x28) == 1) ||
        (index == 0x1D && AP_EEPROM_RAM_Read(0x2B) == 1) ||
        (index == 0x17 && AP_EEPROM_RAM_Read(0x29) == 1) ||
        (index == 0x1C && AP_EEPROM_RAM_Read(0x2A) == 1);
}

static uint8_t telemetry_apply_local_settings(void)
{
    uint8_t xdata index;
    uint32_t xdata value;
    if (password_remote_state() != 0) return 0;
    /* Ignore every non-local byte from the client. Validate against current limits,
     * and never copy passwords, elapsed counters, menu permissions or relay setup. */
    for (index = 0; index < TELEMETRY_CONFIG_SIZE; ++index) {
        if (!telemetry_local_editable(index)) {
            /* A stale client must not report success for a now-hidden menu. */
            if (((index >= 0x12 && index <= 0x17) || index == 0x1C ||
                 index == 0x1D || index == 0xC4) && telemetry_rx_payload[index] != AP_EEPROM_RAM_Read(index)) return 0;
            telemetry_rx_payload[index] = AP_EEPROM_RAM_Read(index);
        }
    }
    /* Legacy validator expects cleared PIN state. Clear only the validation copy;
     * the protected live bytes are never assigned back to eData. */
    for (index = 0xC5; index < TELEMETRY_CONFIG_SIZE; ++index) telemetry_rx_payload[index] = 0;
    if (!telemetry_config_blob_is_valid(telemetry_rx_payload)) return 0;
    for (index = 0; index < 4; ++index) {
        value = telemetry_read_u32_be(telemetry_rx_payload + 1u + ((uint16_t)index * 4u));
        if (value < AP_EEPROM_RAM_Read16(0xABu + index * 2u) ||
            value > AP_EEPROM_RAM_Read16(0xB7u + index * 2u)) return 0;
    }
    if (telemetry_rx_payload[0xC4] < AP_EEPROM_RAM_Read16(0xB3) ||
        telemetry_rx_payload[0xC4] > AP_EEPROM_RAM_Read16(0xBF) ||
        telemetry_rx_payload[0x12] < AP_EEPROM_RAM_Read16(0xB5) ||
        telemetry_rx_payload[0x12] > AP_EEPROM_RAM_Read16(0xC1)) return 0;
    for (index = 0; index < TELEMETRY_CONFIG_SIZE; ++index)
        if (telemetry_local_editable(index)) AP_EEPROM_RAM_Write(index, telemetry_rx_payload[index]);
    AP_EEPROM_Commit();
    return 1;
}

static void telemetry_finish_config_command(void)
{
    uint8_t xdata index;
    uint8_t xdata status = TELEMETRY_STATUS_BAD_FRAME;
    uint8_t xdata with_config = 0;
    uint8_t xdata reset = 0;
    switch(telemetry_pending_command) {
    case TELEMETRY_COMMAND_GET:
        status=TELEMETRY_STATUS_OK; with_config=1; break;
    case TELEMETRY_COMMAND_UNLOCK:
        status=password_remote_unlock(telemetry_rx_payload[0],
            ((uint16_t)telemetry_rx_payload[1]<<8)|telemetry_rx_payload[2]);
        telemetry_rx_payload[0]=telemetry_rx_payload[1]=telemetry_rx_payload[2]=0;
        break;
    case TELEMETRY_COMMAND_STOP:
        status=controller_set_stopped(telemetry_rx_payload[0]) ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        break;
    case TELEMETRY_COMMAND_SAFETY:
        status=safety_set(telemetry_rx_payload[0],telemetry_rx_payload[1],telemetry_rx_payload[2],telemetry_rx_payload[3]) ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        break;
    case TELEMETRY_COMMAND_THERMAL:
        status=thermal_set(telemetry_rx_payload[0],telemetry_rx_payload[1],telemetry_rx_payload[2],telemetry_rx_payload[3]) ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        break;
    case TELEMETRY_COMMAND_TRIGGER:
        status=trigger_set(telemetry_rx_payload[0],telemetry_rx_payload[1]) ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        break;
    case TELEMETRY_COMMAND_MODE:
        status=mode_select_app(telemetry_rx_payload[0]) ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        break;
    case TELEMETRY_COMMAND_SET_LOCAL:
        index=telemetry_apply_local_settings();
        status=index ? TELEMETRY_STATUS_OK : TELEMETRY_STATUS_BAD_CONFIG;
        reset=index; break;
    case TELEMETRY_COMMAND_SET:
        status=TELEMETRY_STATUS_BAD_CONFIG;
        if(telemetry_rx_payload[0]==0xE3) {
            if(usage_renew_apply(telemetry_rx_payload)) {
                status=TELEMETRY_STATUS_OK; reset=usage_reset_required;
            }
        } else if(telemetry_config_blob_is_valid(telemetry_rx_payload)) {
            for(index=0;index<TELEMETRY_CONFIG_SIZE;++index)
                AP_EEPROM_RAM_Write(index,telemetry_rx_payload[index]);
            AP_EEPROM_Commit();
            status=TELEMETRY_STATUS_OK; reset=1;
        }
        break;
    default: break;
    }
    telemetry_schedule_config_response(telemetry_pending_command,telemetry_pending_sequence,status,with_config,reset);
    telemetry_command_pending=0;
    telemetry_pending_command=0;
    telemetry_pending_sequence=0;
}

static void telemetry_process_command_byte(uint8_t value)
{
	if (telemetry_command_pending)
		return;
	ticks_reset(&telemetry_rx_tick);

	switch (telemetry_rx_state)
	{
	case telemetry_rx_wait_sof:
		if (value == TELEMETRY_REQUEST_SOF)
		{
		telemetry_rx_state = telemetry_rx_state_command;
			telemetry_rx_crc = 0xFFFFu;
		}
		break;
	case telemetry_rx_state_command:
		if (value != TELEMETRY_COMMAND_GET && value != TELEMETRY_COMMAND_SET && value != TELEMETRY_COMMAND_SET_LOCAL && value != TELEMETRY_COMMAND_MODE && value != TELEMETRY_COMMAND_TRIGGER && value != TELEMETRY_COMMAND_THERMAL && value != TELEMETRY_COMMAND_SAFETY && value != TELEMETRY_COMMAND_UNLOCK && value != TELEMETRY_COMMAND_STOP)
		{
			telemetry_reset_rx_parser();
			break;
		}
		telemetry_rx_command = value;
		telemetry_rx_crc = telemetry_crc16_update(telemetry_rx_crc, value);
		telemetry_rx_state = telemetry_rx_state_sequence;
		break;
	case telemetry_rx_state_sequence:
		telemetry_rx_sequence = value;
		telemetry_rx_crc = telemetry_crc16_update(telemetry_rx_crc, value);
		telemetry_rx_state = telemetry_rx_state_length;
		break;
	case telemetry_rx_state_length:
		telemetry_rx_length = value;
		telemetry_rx_crc = telemetry_crc16_update(telemetry_rx_crc, value);
		if (((telemetry_rx_command == TELEMETRY_COMMAND_THERMAL || telemetry_rx_command == TELEMETRY_COMMAND_SAFETY) && value != 4) ||
            (telemetry_rx_command == TELEMETRY_COMMAND_UNLOCK && value != 3) ||
            (telemetry_rx_command == TELEMETRY_COMMAND_TRIGGER && value != 2) ||
            (telemetry_rx_command == TELEMETRY_COMMAND_MODE && value != 1) ||
            (telemetry_rx_command == TELEMETRY_COMMAND_STOP && value != 1) ||
			(telemetry_rx_command == TELEMETRY_COMMAND_GET && value != 0) ||
			((telemetry_rx_command == TELEMETRY_COMMAND_SET || telemetry_rx_command == TELEMETRY_COMMAND_SET_LOCAL) &&
			 value != TELEMETRY_CONFIG_SIZE))
		{
			telemetry_schedule_config_response(telemetry_rx_command,
				telemetry_rx_sequence, TELEMETRY_STATUS_BAD_FRAME, 0, 0);
			telemetry_reset_rx_parser();
			break;
		}
		telemetry_rx_index = 0;
		telemetry_rx_state = value ? telemetry_rx_state_data : telemetry_rx_state_crc_high;
		break;
	case telemetry_rx_state_data:
		telemetry_rx_payload[telemetry_rx_index++] = value;
		telemetry_rx_crc = telemetry_crc16_update(telemetry_rx_crc, value);
		if (telemetry_rx_index >= telemetry_rx_length)
			telemetry_rx_state = telemetry_rx_state_crc_high;
		break;
	case telemetry_rx_state_crc_high:
		telemetry_rx_received_crc = (uint16_t)value << 8;
		telemetry_rx_state = telemetry_rx_state_crc_low;
		break;
	case telemetry_rx_state_crc_low:
		telemetry_rx_received_crc |= value;
		if (telemetry_rx_received_crc == telemetry_rx_crc)
		{
			/* Preserve these before resetting the parser.  The main loop commits
			 * after the full frame is parsed, so it must not depend on parser state. */
			telemetry_pending_command = telemetry_rx_command;
			telemetry_pending_sequence = telemetry_rx_sequence;
			telemetry_command_pending = 1;
		}
		else
		{
			telemetry_schedule_config_response(telemetry_rx_command,
				telemetry_rx_sequence, TELEMETRY_STATUS_BAD_FRAME, 0, 0);
		}
		telemetry_reset_rx_parser();
		break;
	default:
		telemetry_reset_rx_parser();
		break;
	}
}

static uint8_t telemetry_rx_pop(uint8_t *value)
{
	uint8_t saved_ea;
	uint8_t has_value = 0;

	saved_ea = EA;
	EA = 0;
	if (telemetry_rx_tail != telemetry_rx_head)
	{
		*value = telemetry_rx_buffer[telemetry_rx_tail++];
		has_value = 1;
	}
	EA = saved_ea;
	return has_value;
}

static void telemetry_process_rx(void)
{
	uint8_t value;
	uint8_t saved_ea;
	uint8_t overflowed;

	saved_ea = EA;
	EA = 0;
	overflowed = telemetry_rx_overflow;
	telemetry_rx_overflow = 0;
	EA = saved_ea;
	if (overflowed)
	{
		telemetry_reset_rx_parser();
	}
	if (telemetry_rx_state != telemetry_rx_wait_sof &&
		tick_timeout(&telemetry_rx_tick, TELEMETRY_RX_FRAME_TIMEOUT_MS))
	{
		/* A dropped partial frame must not prevent the ESP from retrying three
		 * seconds later.  Do not use SOF as an escape byte: 0xA5 is valid data
		 * inside the raw app.py EEPROM image. */
		telemetry_reset_rx_parser();
	}

	while (telemetry_rx_pop(&value))
	{
		telemetry_process_command_byte(value);
	}
	if (telemetry_command_pending)
	{
		telemetry_finish_config_command();
	}
}

static void telemetry_maybe_reset(void)
{
	uint8_t saved_ea;
	uint8_t should_reset;

	saved_ea = EA;
	EA = 0;
	should_reset = telemetry_reset_ready;
	telemetry_reset_ready = 0;
	EA = saved_ea;
	if (should_reset)
	{
		/* The OK response has fully left UART1; reboot to apply every setting
		 * exactly as an app.py Save & Flash operation does. */
		reboot_system_AP_ROM();
	}
}

void telemetry_init(void)
{
	uint8_t saved_ea;
	uint8_t saved_sfrs;

	saved_ea = EA;
	EA = 0;
	saved_sfrs = SFRS;

	/* P1.6 is UART1 TX / ICE_DAT.  P0.2 is UART1 RX / ICE_CLK. */
	SFRS = 0;
	P1 |= SET_BIT6;
	P1M1 &= CLR_BIT6;
	P1M2 &= CLR_BIT6;
	P0 |= SET_BIT2;
	P0M1 |= SET_BIT2;
	P0M2 &= CLR_BIT2;

	/* UART1 TXD=P1.6 and RXD=P0.2: AUXR2[3:0] = 0101b.
	 * This is the same routing as ENABLE_UART1_TXD_P16 and
	 * ENABLE_UART1_RXD_P02 in the MS51 BSP. */
	SFRS = 2;
	AUXR2 = (AUXR2 & 0xF0) | 0x05;

	/* UART1 uses Timer3 directly; BRCK controls UART0 only.  Keep the
	 * proven timing used on this board, stopping Timer3 before loading it. */
	SFRS = 0;
	T3CON = 0x80;
	RH3 = 0xFF;
	RL3 = 0xF7;
	SCON_1 = 0x50; /* SM1=1, REN1=1: full-duplex UART1. */
	TI_1 = 0;
	RI_1 = 0;
	T3CON = 0x88;
	EIE1 |= SET_BIT0; /* UART1 RX interrupt must remain enabled while idle. */

	telemetry_tx_busy = 0;
	telemetry_tx_index = 0;
	telemetry_tx_length = 0;
	telemetry_buffer_overflow = 0;
	telemetry_rx_head = 0;
	telemetry_rx_tail = 0;
	telemetry_rx_overflow = 0;
	telemetry_command_pending = 0;
	telemetry_pending_command = 0;
	telemetry_pending_sequence = 0;
	telemetry_response_pending = 0;
	telemetry_response_with_config = 0;
	telemetry_reset_after_response = 0;
	telemetry_reset_after_tx = 0;
	telemetry_reset_ready = 0;
	telemetry_reset_rx_parser();
	telemetry_tick = 0;
	telemetry_rx_tick = 0;
	SFRS = saved_sfrs;
	EA = saved_ea;
}

void telemetry_update(void)
{
    if (controller_stopped) controller_stop_outputs();
    relay3_refresh();
	telemetry_process_rx();
	telemetry_maybe_reset();

	if (!telemetry_tx_busy && telemetry_response_pending)
	{
		telemetry_build_config_response();
		telemetry_response_pending = 0;
		telemetry_reset_after_tx = telemetry_reset_after_response;
		telemetry_reset_after_response = 0;
		telemetry_start_transmit();
		return;
	}
	if (telemetry_tx_busy)
		return;
	if (!tick_timeout(&telemetry_tick, TELEMETRY_INTERVAL_MS))
		return;

	telemetry_build_snapshot();
	telemetry_start_transmit();
}

static void telemetry_rx_enqueue(uint8_t value)
{
	uint8_t next = telemetry_rx_head + 1;
	if (next == telemetry_rx_tail)
	{
		telemetry_rx_overflow = 1;
		return;
	}
	telemetry_rx_buffer[telemetry_rx_head] = value;
	telemetry_rx_head = next;
}

void telemetry_UART1_ISR(void) MS51_ISR(INT_NO_UART1)
{
	uint8_t saved_sfrs;

	saved_sfrs = SFRS;
	SFRS = 0;

	/* RX and TX can both be pending in full-duplex mode. */
	if (RI_1)
	{
		const uint8_t received = SBUF_1;
		RI_1 = 0;
		telemetry_rx_enqueue(received);
	}
	if (TI_1)
	{
		TI_1 = 0;
		if (telemetry_tx_index < telemetry_tx_length)
		{
			SBUF_1 = telemetry_tx_buffer[telemetry_tx_index++];
		}
		else
		{
			telemetry_tx_busy = 0;
			if (telemetry_reset_after_tx)
			{
				telemetry_reset_after_tx = 0;
				telemetry_reset_ready = 1;
			}
		}
	}

	SFRS = saved_sfrs;
}

#endif
