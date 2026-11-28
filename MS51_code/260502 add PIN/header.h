#ifndef __Header_H_
#define __Header_H_

// #define DEBUG
#define btnTotal 3

/* P1.6 is the physical ICE_DAT wire.  Telemetry owns it through UART1, so
 * the legacy bit-banged debug UART must never be enabled on this pin. */
#define MS51_DISABLE_LEGACY_SOFT_UART 1

#define HIS_MAX 30 

typedef enum Progress_t
{
	CL,
	OP
} Progress_t;
typedef enum mode_t
{
	LCD,
	LED
} mode_t;
typedef enum
{
	LED_GREEN,
	LED_RED
};
typedef enum
{
	ICE_FLUSH_OP_TIME, //minute/second
	HIDE_MODE_DF,
	HIDE_MODE_END,
	HIDE_MODE_SL,	
	HIDE_MODE_HCF,
	HIDE_MODE_HDF,
	TRY_TIME_UNIT //days/hours
};
#define eeprom_init_val 2
struct eeprom_type
{
	uint8_t init;
	uint32_t time[2][2]; // 1 minute unit
	uint8_t delayST;	 // 100ms Unit
	// adv_setting
	uint8_t ST_LED;					// relay 2 ON, 100ms unit
	uint8_t DF;					// relay 3 ON, 0.1 min unit, ex: 25 -> 2.5 min
	uint8_t END;				// allow RL3 to turn on 15 seconds before OP event stops
	uint8_t first_progress1; // Persisted OP/CL is one byte on both compilers.
	uint8_t first_progress2;
	uint8_t mode;				// Persisted LCD/LED is one byte, not a C enum.
	uint16_t lock_time;
	uint8_t led_bri[2];
	uint8_t HCF;
	uint8_t hDF;
	uint8_t on_time;
	uint8_t touch_num;
	uint16_t try_time;
	uint16_t HCF_time;
	uint16_t time_delay;
	uint8_t check_box[7];
	uint8_t shutdown;
	uint32_t tried_time;
	uint8_t sig_index;
	uint32_t sig_count[30];
	uint16_t time_min[3][2];
	uint16_t time_max[3][2];
	uint8_t  hide_st;
	uint8_t ST_LCD;	
	uint16_t pin_password;
	uint16_t pin_period_day;
	uint16_t pin_day_count;
	uint8_t pin_request;
	uint16_t pin_backup_password;
	uint8_t pin_locked;
	uint8_t pin_backup_used;
	uint16_t pin_backup_period_day;
	uint8_t pin_period_unit; // 0: hours, 1: days
	uint8_t pin_backup_period_unit; // 0: hours, 1: days
	uint8_t pin_enable;
	uint8_t pin_period_show;
	uint8_t pin_wrong_limit;
	uint8_t pin_request_mark;
	uint8_t pin_request_mark_inv;
	/* Private persisted owner; first 217 configuration bytes stay unchanged. */
	uint8_t mode_owner_mark;
	uint8_t mode_owner_value; /* 0 physical, 1 app COOL, 2 app ICE_FLUSH */
	uint8_t mode_owner_inverse;
    uint8_t trigger_mark;
    uint8_t trigger_source; /* 0 SIG, 1 10k, 2 20k, 3 50k */
    uint8_t trigger_inverse;
	/* Private renewal receipt; the public 217-byte configuration stays unchanged. */
	uint8_t usage_mark;
	uint8_t usage_token[16];
	/* Private STOP latch; never part of the public 217-byte settings blob. */
	uint8_t stop_mark;
	uint8_t stop_value;
	uint8_t stop_inverse;
	uint16_t stop_try_ticks; /* Paused remainder, 100 ms ticks. */
	uint16_t stop_pin_ticks;
	uint8_t stop_pause_check;
} xdata eData;

typedef char stop_eeprom_fits[(sizeof(eData) < 256u) ? 1 : -1];
/* Native integer byte order may differ, but padding/field offsets may not. */
#include <stddef.h>
typedef char eeprom_layout_248[(sizeof(eData) == 248u) ? 1 : -1];
typedef char eeprom_layout_public[(offsetof(struct eeprom_type, pin_request_mark_inv) == 0xD8u) ? 1 : -1];
typedef char eeprom_layout_history[(offsetof(struct eeprom_type, sig_count) == 0x33u) ? 1 : -1];
typedef char eeprom_layout_limits[(offsetof(struct eeprom_type, time_min) == 0xABu) ? 1 : -1];
typedef char eeprom_layout_stop[(offsetof(struct eeprom_type, stop_mark) == 0xF0u) ? 1 : -1];
typedef char eeprom_layout_pause[(offsetof(struct eeprom_type, stop_pause_check) == 0xF7u) ? 1 : -1];
uint8_t controller_stopped = 0;
uint8_t controller_restart_pending = 0;
uint8_t controller_set_stopped(uint8_t stopped);
void controller_stop_outputs(void);
void controller_prepare_eeprom(void);

#include "TM1650_multi.h"
#include "debug.h"
#include "gpio_manager.c"
#include "interrupt_manager.h"
#include "button_lib.c"
#include "TM1650_multi.c"
#include "global_variables.h"

#endif
