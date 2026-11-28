#ifndef __Global_variables_H
#define __Global_variables_H
#include "header.h"
#include "millis.h"
#include "seg_map.h"

#ifndef u8d
typedef uint8_t data u8d;
#endif

#ifndef u8dv
typedef volatile uint8_t data u8dv;
#endif

#ifndef u32dv
typedef volatile uint32_t data u32dv;
#endif

TM1650_class xdata RED   = {TM1_set_SCL, TM1_set_SDA, TM1_read_SDA};
TM1650_class xdata GREEN = {TM2_set_SCL, TM2_set_SDA, TM2_read_SDA};

volatile TICK_TYPE xdata millis_second;
TICK_TYPE xdata sys_tick;
TICK_TYPE xdata tick;
TICK_TYPE xdata tick_hcf;
TICK_TYPE xdata tick_open_time;
TICK_TYPE xdata tick_sig;
TICK_TYPE xdata tick_delay_30s_RL3;
uint16_t xdata sig_time=0;
uint16_t xdata open_time=0;
#ifdef __SDCC
__bit open_time_is_sucess=0;
#else
uint16_t xdata open_time_is_sucess=0;
#endif
#ifdef __SDCC
__bit enable_open_time=0;
#else
uint8_t xdata enable_open_time=0;
#endif
uint8_t xdata test=1; // thay sig
uint32_t xdata countdown;    // 100ms unit
uint32_t xdata countdown_RL3;
uint32_t xdata countdown_delay_RL3;
uint32_t xdata countdown_sig;
uint32_t xdata event_ST_on;  // 100ms unit
uint32_t xdata event_ST_off; // 100ms unit
uint32_t xdata event_ST_on2;  // 100ms unit
uint32_t xdata event_ST_off2; // 100ms unit
uint8_t xdata ST_OFFSET = 0;
uint8_t xdata is_delay=0;
#ifdef __SDCC
enum program_t_values { COOL, ICE_FLUSH, IDLE, SETTING, ADVANCE_SETTING, PASSWORD_CHECK, PASSWORD_CHANGE, PASSWORD_TIME_SETTING, PASSWORD_BACKUP };
typedef uint8_t program_t;
#else
typedef enum program_t { COOL, ICE_FLUSH, IDLE, SETTING, ADVANCE_SETTING, PASSWORD_CHECK, PASSWORD_CHANGE, PASSWORD_TIME_SETTING, PASSWORD_BACKUP } program_t;
#endif
program_t xdata program      = IDLE;
#ifdef __SDCC
__bit program_init = false;
#else
bool xdata program_init = false;
#endif
#ifdef __SDCC
__bit hcf_mode   = false;
#else
bool xdata hcf_mode   = false;
#endif
#ifdef __SDCC
__bit hcf_mode_timeout = 0;
#else
uint8_t xdata hcf_mode_timeout = 0;
#endif
#ifdef __SDCC
__bit enable_hcf_CL_timeout_sig = 0;
#else
uint8_t xdata enable_hcf_CL_timeout_sig = 0;
#endif
#ifdef __SDCC
__bit run_hcf_CL_timeout_sig = 0;
#else
uint8_t xdata run_hcf_CL_timeout_sig = 0;
#endif
#ifdef __SDCC
__bit enable_hcf_OP_timeout_sig = 0;
#else
uint8_t xdata enable_hcf_OP_timeout_sig = 0;
#endif
#ifdef __SDCC
__bit mode_LED_on = 0;
#else
uint8_t xdata mode_LED_on = 0;
#endif
#ifdef __SDCC
__bit RL1_is_on = 0;
#else
uint8_t xdata RL1_is_on = 0;
#endif
#ifdef __SDCC
__bit RL2_is_on = 0;
#else
uint8_t xdata RL2_is_on = 0;
#endif
#ifdef __SDCC
__bit RL2_LED_skip_on = 0;
#else
uint8_t xdata RL2_LED_skip_on = 0;
#endif
#ifdef __SDCC
__bit RL2_LED_had_on = 0;
#else
uint8_t xdata RL2_LED_had_on = 0;
#endif
#ifdef __SDCC
__bit RL3_sig_is_on = 0;
#else
uint8_t xdata RL3_sig_is_on = 0;
#endif
/* Logical output states for UART telemetry; updated by RLx_ON/RLx_OFF. */
#ifdef __SDCC
__bit RL1_output_is_on = 0;
#else
uint8_t xdata RL1_output_is_on = 0;
#endif
#ifdef __SDCC
__bit RL2_output_is_on = 0;
#else
uint8_t xdata RL2_output_is_on = 0;
#endif
#ifdef __SDCC
__bit RL3_output_is_on = 0;
#else
uint8_t xdata RL3_output_is_on = 0;
#endif
#ifdef __SDCC
__bit mode_END_disable = 0;
#else
uint8_t xdata mode_END_disable = 0;
#endif
uint8_t xdata test;
uint8_t xdata HCF_temp;
enum button_name { SET, UP, DOWN };
enum { MIN, MAX };
enum { ST=2};



const uint8_t code btn_pin[btnTotal] = {SET_PIN, UP_PIN, DOWN_PIN};

#ifdef __SDCC
enum switch_t_values { SW_COOL, SW_ICE_FLUSH, SW_IDLE };
typedef uint8_t switch_t;
#else
typedef enum switch_t { SW_COOL, SW_ICE_FLUSH, SW_IDLE } switch_t;
#endif
switch_t xdata switch_state = SW_IDLE;
switch_t xdata physical_switch_state = SW_IDLE;
#ifdef __SDCC
__bit mode_from_app = 0;
#else
uint8_t xdata mode_from_app = 0;
#endif
#ifdef __SDCC
__bit physical_switch_ready = 0;
#else
uint8_t xdata physical_switch_ready = 0;
#endif
static switch_t xdata mode_candidate = SW_IDLE;
static uint8_t xdata mode_candidate_count = 0;
void switch_program(program_t pr);
uint8_t mode_select_app(uint8_t mode);


#ifdef __SDCC
enum RL_t_values { R1, R2, R3 };
typedef uint8_t RL_t;
#else
typedef enum RL_t { R1, R2, R3 } RL_t;
#endif
Progress_t xdata progress;
Progress_t xdata progress_RL3;

uint8_t xdata SET_press_timeout  = 0;
uint8_t xdata UP_press_timeout = 0;
uint8_t xdata DOWN_press_timeout = 0;
uint8_t xdata setting_timeout    = 0;
#define setting_timeout_refresh() setting_timeout = 12;


#define adv_settings_menu_total 6
typedef enum adv_setting_t {
	set_FirstProgress,  // set_FirstProgress OP/CL
	set_DF,            	// set_DF ON/OFF
	set_HCF,            // set_HCF //H,CF
	set_Mode,           // set_Mode SL // Lcd, LEd
	set_ST,            	// set_ST
	set_END,           	// eData.END
};
uint16_t xdata adv_minmax[adv_settings_menu_total][2] = {
    {0, 1},   // set_FirstProgress OP/CL
    {0, 1}, 	// set_DF ON/OFF
    {0, 1},   // eData.END
		{0, 1},   // set_Mode SL // Lcd, LEd
    {0, 90},  // set_ST
		{0, 1}    // set_HCF  //H,CF
};

const uint8_t code adv_rotate[adv_settings_menu_total] = {
    1, // set_FirstProgress, OP/CL
    1, // set_DF 0-30.0
    1, // eData.END
		1, // set_Mode SL // Lcd, LEd  
		0, // set_ST
		1  // set_HCF //H,CF 
}; // rotate adjust_parameter
const uint8_t code adv_increase[adv_settings_menu_total] = {
    0, // set_FirstProgress OP/CL
    0, // set_DF 0-30.0
    0, // eData.END
		0, // set_Mode SL // Lcd, LEd
    0, // set_ST
		0 // set_HCF //H,CF 
}; // when hold UP, DOWN to adjust parameter
uint8_t xdata adv_total_menu;

TICK_TYPE xdata setting_tick;
uint8_t xdata SET_MODE; // COOL or ICE_FLUSH
uint8_t xdata setting_idx;
uint8_t xdata setting_led_state = 0;
uint8_t xdata setting_increase;
uint8_t xdata adj_const = 1;
uint32_t xdata setting_para; // setting parameter
uint32_t xdata password_para;
uint32_t xdata password_day_tick;
uint8_t xdata password_gate;
uint8_t xdata password_change_enable;
uint8_t xdata password_wrong_count;
uint8_t xdata password_blink_state;
TICK_TYPE xdata password_blink_tick;
#define password_max_value 999
#define password_hour_tick_max 36000UL
#define password_day_tick_max  864000UL
#define password_request_mark  0x6D

#ifdef __SDCC
enum lock_t_values { LOCK_OFF, LOCK_ON };
typedef uint8_t lock_t;
#else
typedef enum lock_t { LOCK_OFF, LOCK_ON } lock_t;
#endif
lock_t xdata lock         = LOCK_OFF;
uint16_t xdata lock_timeout;
uint8_t xdata show_mode=0;
uint8_t xdata show_his=0;
int8_t xdata list_data=0;
uint32_t xdata count_log=0;
const uint8_t code num_hex[10]={0x3F,0x06,0x5B,0x4F,0x66,0x6D,0x7D,0x07,0x7F,0x6F};
#define lock_timeout_max (eData.lock_time * 10) 
#define lock_timeout_refresh() lock_timeout = lock_timeout_max

uint32_t xdata shutdown_timeout; //shutdown time


#define shutdown_timeout_refresh() do{shutdown_timeout = 0;} while(0)

uint8_t xdata popup_timeout = 0;
#define popup_timeout_max       10 // 100ms unit
#define popup_timeout_refresh() popup_timeout = popup_timeout_max
#define popup_timeout_refresh_4s() popup_timeout = 40

#define adc_count_max 8
uint16_t xdata vdd = 0;
volatile uint16_t xdata ADC_Result[2][adc_count_max];
const uint8_t     adc_channel_idx[2] = {AIN3, Band_Gap};
uint16_t xdata adc_avg[2]         = {0, 0};
uint8_t xdata adc_stable_count   = 0;
u8dv              adc_idx            = 0;
u8dv              adc_done           = 0;
u8dv              adc_channel        = 0;

#ifdef DEBUG
uint32_t xdata c;

#endif


uint8_t xdata trigger_source = 0;
#ifdef __SDCC
static __bit trigger_active = 0, trigger_received = 0, safety_active = 0;
#else
static uint8_t xdata trigger_active = 0, trigger_received = 0, safety_active = 0;
#endif
uint8_t safety_set(uint8_t source, uint8_t active, uint8_t valid, uint8_t on);
static TICK_TYPE xdata trigger_tick;
uint8_t trigger_set(uint8_t source, uint8_t active);
uint8_t thermal_set(uint8_t source, uint8_t active, uint8_t valid, uint8_t on);
void relay3_refresh(void);
#ifdef __SDCC
static __bit relay3_legacy, relay3_override, relay3_thermal_on;
#else
static uint8_t xdata relay3_legacy, relay3_override, relay3_thermal_on;
#endif
static TICK_TYPE xdata relay3_tick;
uint8_t signal_read(void);
uint8_t trigger_fresh(void);

#endif

uint8_t password_remote_state(void);
uint8_t password_remote_unlock(uint8_t kind, uint16_t value);
