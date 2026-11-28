#!/usr/bin/env python3
"""Compile the production STOP latch, relay/display gates and UART parser on host."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

from ms51_test_support import ROOT as root, MCU as mcu
source = (mcu / 'main.c').read_text(encoding='utf-8')
uart = (mcu / 'telemetry.c').read_text(encoding='utf-8')
header = (mcu / 'header.h').read_text(encoding='utf-8')
gpio = (mcu / 'gpio_manager.c').read_text(encoding='utf-8')
display = (mcu / 'library/TM1650_multi.c').read_text(encoding='utf-8')

def function(text, name):
    match = re.search(r'^(?:static\s+)?(?:void|int|bool|uint8_t|uint16_t|uint32_t|const char code \*)\s*' + name + r'\([^;{}]*\)\s*\{', text, re.M)
    assert match, name
    start, cursor, depth = match.start(), match.end(), 1
    while depth:
        depth += (text[cursor] == '{') - (text[cursor] == '}')
        cursor += 1
    return text[start:cursor] + '\n'

config = header[header.index('struct eeprom_type'):header.index('} xdata eData;') + len('} xdata eData;')]
prefix = r'''
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define code
#define xdata
#define TICK_TYPE uint32_t
typedef uint8_t Progress_t;
typedef uint8_t mode_t;
#pragma pack(push,1)
'''
prefix += config + r'''
#pragma pack(pop)
struct eeprom_type saved;
uint8_t controller_stopped,controller_restart_pending, fail_write, password_gate, password_change_enable;
typedef enum { COOL,ICE_FLUSH,IDLE,SETTING,ADVANCE_SETTING,PASSWORD_CHECK,PASSWORD_CHANGE,PASSWORD_TIME_SETTING,PASSWORD_BACKUP } program_t;
typedef enum { SW_COOL,SW_ICE_FLUSH,SW_IDLE } switch_t;
program_t program;
switch_t switch_state,physical_switch_state,mode_candidate;
uint8_t physical_switch_ready,mode_candidate_count,mode_from_app,program_init;
uint8_t RL1_is_on,RL2_is_on,RL1_output_is_on,RL2_output_is_on,RL3_output_is_on;
uint8_t RL2_LED_skip_on,RL2_LED_had_on,RL3_sig_is_on;
uint8_t relay3_override,relay3_legacy,relay3_thermal_on,safety_active;
uint8_t enable_hcf_CL_timeout_sig,run_hcf_CL_timeout_sig,enable_hcf_OP_timeout_sig;
uint8_t mode_LED_on,mode_END_disable,enable_open_time,open_time_is_sucess,show_his;
uint32_t sig_time,open_time,count_log,countdown,now,relay3_tick;
uint32_t countdown_RL3,countdown_delay_RL3,countdown_sig,shutdown_timeout,password_day_tick;
uint32_t sys_tick,tick,tick_hcf,tick_sig,tick_open_time,tick_delay_30s_RL3;
uint8_t progress,hcf_mode_timeout,popup_timeout;
uint8_t hcf_mode,SET_press_timeout,DOWN_press_timeout,UP_press_timeout,lock;
uint16_t lock_timeout;
int commits,restarts,button_resets,gate_updates;
int watchdog_calls,uart_calls,button_updates;
uint8_t pins[3];
#define RL1_PIN 0
#define RL2_PIN 1
#define RL3_PIN 2
#define RL1_ACTIVE_LEVEL 1
#define RL2_ACTIVE_LEVEL 1
#define RL3_ACTIVE_LEVEL 1
#define CL 0
#define OP 1
#define btnTotal 3
#define TM1650_DP_ON 1u
#define CLR_BIT0 0xFEu
#define LOCK_OFF 0
#define LOCK_ON 1
#define TRY_TIME_UNIT 6
#define HIS_MAX 30
#define password_hour_tick_max 36000UL
#define shutdown_timeout_refresh() (shutdown_timeout=0)
#define lock_timeout_refresh() (lock_timeout=eData.lock_time*10)
#define popup_timeout_refresh() (popup_timeout=10)
#define sMap(v) 0
#define ticks_reset(t) (*(t)=now)
int tick_timeout(uint32_t *anchor,uint32_t timeout) {if((uint32_t)(now-*anchor)<timeout)return 0;*anchor=now;return 1;}
typedef struct { struct {uint8_t cfg,cfg_new,init;} info; uint8_t actual; } TM1650_class;
TM1650_class RED,GREEN;
void PIN_write(int pin,uint8_t value) { assert(!controller_stopped || value==0); pins[pin]=value; }
uint32_t trigger_now(void) { return now; }
void TM1650_start(TM1650_class *tm) { (void)tm; }
void TM1650_stop(TM1650_class *tm) { (void)tm; }
int TM1650_write_byte(TM1650_class *tm,uint8_t value) { if(value!=0x48) { assert(!controller_stopped || !(value&1)); tm->actual=value&1; } return 0; }
void TM1650_config(TM1650_class *tm);
void TM1650_update(TM1650_class *tm) { tm->info.cfg=tm->info.cfg_new; TM1650_config(tm); }
void TM1650_SET_ENABLE(TM1650_class *tm,uint8_t value) { tm->info.cfg_new=(tm->info.cfg_new&0xfe)|value; }
void controller_prepare_eeprom(void);
void AP_EEPROM_Commit(void) { controller_prepare_eeprom(); commits++; if(!fail_write) saved=eData; eData=saved; }
void button_reset(int total) { assert(total==3); button_resets++; }
int password_request_valid(void) { return eData.pin_request; }
void switch_program_core(program_t selected);
void switch_program(program_t selected) { restarts++;switch_program_core(selected); }
void program_PASSWORD_CHECK(void) { program_init=1;gate_updates++; }
void program_PASSWORD_BACKUP(void) { program_init=1;gate_updates++; }
void TM1650_number(TM1650_class *tm,uint32_t value) {(void)tm;(void)value;}
void TM1650_string(TM1650_class *tm,const char *value) {(void)tm;(void)value;}
void TM1650_write_n_bytes_fixed(TM1650_class *tm,int count,...) {(void)count;tm->info.cfg=1;TM1650_config(tm);}
void Clear_WDT(void) {watchdog_calls++;}
void ADC_update(void) {}
void button_update(void) {button_updates++;}
void telemetry_update(void) {uart_calls++;}
void password_request_clear(void) {eData.pin_request=0;}
void password_request_set(void) {eData.pin_request=1;}
'''
flash = (mcu/'library/Data_Flash.c').read_text()
prefix += 'uint8_t xdata *page_buffer=(uint8_t xdata *)&eData;\n'+flash[flash.index('#ifdef __SDCC'):flash.index('void AP_EEPROM_Init')]
prefix += gpio[gpio.index('#define RL_OUTPUT_LEVEL'):]
production = ''.join(function(source, name) for name in [
    'relay3_refresh','relay3_request','default_state','display_set_enable',
    'mode_owner_valid','mode_save_owner','mode_restore_owner','mode_observe_switch','mode_select_app',
    'controller_pause_check','controller_prepare_eeprom','controller_stop_valid','controller_restore_stop','controller_stop_outputs',
    'controller_save_stop','controller_set_stopped','controller_stopped_update'])
production += function(display, 'TM1650_config')
production += function(source, 'switch_program').replace('void switch_program(', 'void switch_program_core(',1)
production += ''.join(function(source,name) for name in ['password_period_to_hours',
    'password_backup_target_count','password_request_target_count','password_period_tick_max',
    'password_period_tick_reset','password_periodic_update'])
main = source[source.index('void main(void)'):]
iteration = main[main.index('\t\tADC_update();'):main.index('\t\tswitch (program)')]
production += 'void loop_step(void) {\n'+iteration.replace('continue;', 'return;')+'}\n'
history_start=source.index('\n\tif (hcf_mode_timeout)\n',source.index('void countdown_timer'))
history_end=source.index('\nvoid open_time_t(void)',history_start)
guard_start=source.index('\n\tif (controller_stopped) return;',source.index('void countdown_timer'))
guard_end=source.index('\n\tif (safety_finish_op1()',guard_start)
production += 'void history_step(void) {uint8_t i;static uint8_t lock_reset_value=0,lock_increase_sig_index=1;'+source[guard_start:guard_end]+source[history_start:history_end]+'\n'

protocol = '\n'.join(line for line in uart.splitlines() if line.startswith('#define TELEMETRY_')) + '\n'
protocol += uart[uart.index('typedef enum {'):uart.index('} telemetry_rx_state_t;')+len('} telemetry_rx_state_t;')]
protocol += r'''
telemetry_rx_state_t telemetry_rx_state;
uint8_t telemetry_rx_command,telemetry_rx_sequence,telemetry_rx_length,telemetry_rx_index;
uint16_t telemetry_rx_crc,telemetry_rx_received_crc;
uint32_t telemetry_rx_tick;
uint8_t telemetry_command_pending,telemetry_pending_command,telemetry_pending_sequence;
uint8_t telemetry_rx_payload[217];
uint8_t EA=1;
#define USAGE_RECEIPT_MARK 0xA9u
#define eeprom_init_val 2
#define USAGE_READ_SAVED(i) ((const uint8_t*)&saved)[AP_EEPROM_RAM_Offset(i)]
uint8_t response_command,response_status,response_sequence;
uint16_t telemetry_tx_length;
uint8_t telemetry_buffer_overflow,telemetry_tx_buffer[TELEMETRY_TX_BUFFER_SIZE];
void telemetry_schedule_config_response(uint8_t cmd,uint8_t seq,uint8_t status,uint8_t cfg,uint8_t reset) {
  (void)cfg;(void)reset;response_command=cmd;response_sequence=seq;response_status=status;
}
uint8_t password_remote_unlock(uint8_t kind,uint16_t value) {(void)kind;(void)value;return 0;}
uint8_t safety_set(uint8_t a,uint8_t b,uint8_t c,uint8_t d) {(void)a;(void)b;(void)c;(void)d;return 0;}
uint8_t thermal_set(uint8_t a,uint8_t b,uint8_t c,uint8_t d) {(void)a;(void)b;(void)c;(void)d;return 0;}
uint8_t trigger_set(uint8_t a,uint8_t b) {(void)a;(void)b;return 0;}
uint8_t telemetry_apply_local_settings(void) {return 0;}
uint8_t telemetry_config_blob_is_valid(const uint8_t *blob) {(void)blob;return 0;}
uint8_t telemetry_display_number(TM1650_class *d,uint16_t *value) {(void)d;*value=999;return 1;}
void telemetry_append_display(const char *name,TM1650_class *d);
uint8_t password_remote_state(void) {return 3;}
uint8_t signal_read(void) {return 0;}
'''
protocol += (mcu/'usage_renew.c').read_text(encoding='utf-8')+'\n'
protocol += ''.join(function(uart, name) for name in [
    'telemetry_crc16_update','telemetry_reset_rx_parser','telemetry_finish_config_command',
    'telemetry_process_command_byte','telemetry_append_char','telemetry_append_text',
    'telemetry_append_u16','telemetry_append_var_prefix','telemetry_append_var_text',
    'telemetry_append_var_u16','telemetry_mode_text','telemetry_countdown_active','telemetry_build_snapshot'])
protocol += r'''
void telemetry_append_display(const char *name,TM1650_class *d) {(void)d;telemetry_append_var_text(name,"N/A");}
void command(uint8_t stopped,uint8_t length,uint8_t corrupt) {
 uint8_t frame[]={0xA5,0x5A,42,length,stopped};
 uint16_t crc=0xffff;
 for(unsigned i=1;i<sizeof(frame);++i) crc=telemetry_crc16_update(crc,frame[i]);
 telemetry_reset_rx_parser();telemetry_command_pending=0;response_status=99;
 for(unsigned i=0;i<sizeof(frame);++i) telemetry_process_command_byte(frame[i]);
 telemetry_process_command_byte(crc>>8);telemetry_process_command_byte((uint8_t)crc ^ corrupt);
 if(telemetry_command_pending) telemetry_finish_config_command();
}
void assert_off(void) {
 assert(!pins[0]&&!pins[1]&&!pins[2]);
 assert(!RL1_output_is_on&&!RL2_output_is_on&&!RL3_output_is_on);
 assert(!RED.actual&&!GREEN.actual);
}
void assert_snapshot(uint8_t stopped) {
 telemetry_build_snapshot();assert(!telemetry_buffer_overflow);
 assert(telemetry_tx_length<sizeof(telemetry_tx_buffer));telemetry_tx_buffer[telemetry_tx_length]=0;
 assert(strstr((char*)telemetry_tx_buffer,"@var,stop_v,1\r\n"));
 assert(strstr((char*)telemetry_tx_buffer,stopped ? "@var,stopped,1\r\n" : "@var,stopped,0\r\n"));
 if(stopped) assert(strstr((char*)telemetry_tx_buffer,"@var,countdown_active,NONE\r\n"));
}
int main(void) {
 uint8_t protected[240];
 assert(sizeof(eData)==248 && offsetof(struct eeprom_type,stop_mark)==240);
 assert(offsetof(struct eeprom_type,pin_request_mark_inv)==216);
 memset(&eData,0,sizeof(eData));memset((uint8_t*)&eData+240,255,3);
 controller_restore_stop();mode_restore_owner();assert(!controller_stopped);saved=eData;
 physical_switch_ready=1;switch_state=SW_COOL;program=COOL;
 memset(eData.usage_token,0x5a,16);eData.time[0][0]=999;eData.sig_count[29]=123456;
 eData.try_time=10;eData.tried_time=3;eData.pin_day_count=7;saved=eData;
 memcpy(protected,&eData,240);
 command(1,1,1);assert(!controller_stopped && response_status==1);
 command(1,2,0);assert(!controller_stopped && response_status==1);
 command(2,1,0);assert(!controller_stopped && response_status==2);
 for(unsigned mode=0;mode<=PASSWORD_BACKUP;++mode) {
   program=(program_t)mode;RL1_ON();RL2_ON();relay3_override=1;relay3_thermal_on=1;relay3_tick=now;
   relay3_request(1);RED.info.cfg=GREEN.info.cfg=1;TM1650_config(&RED);TM1650_config(&GREEN);
   command(1,1,0);assert(controller_stopped && response_command==0x5a && response_sequence==42 && response_status==0);
   assert_off();assert(memcmp(protected,&eData,240)==0);
   int before=commits;command(1,1,0);assert(commits==before);assert_off();
   for(unsigned lease=0;lease<2;++lease) {
     relay3_override=lease;relay3_tick=now;relay3_thermal_on=1;
     RL1_ON();RL2_ON();RL3_ON();assert_off();now+=3001;relay3_refresh();assert_off();
     RED.info.cfg=RED.info.cfg_new=1;GREEN.info.cfg=GREEN.info.cfg_new=1;
     TM1650_config(&RED);TM1650_config(&GREEN);assert_off();
   }
   assert(!mode_select_app(SW_ICE_FLUSH));assert_snapshot(1);
   controller_stopped=0;controller_restore_stop();assert(controller_stopped); // reboot
   controller_stop_outputs();assert_off();
   int previous_restarts=restarts;command(0,1,0);assert(!controller_stopped && response_status==0);
   assert(program==COOL && !program_init && restarts==previous_restarts+1);
   assert(!relay3_override&&!relay3_legacy&&!safety_active);
   command(0,1,0);assert(restarts==previous_restarts+1);assert_snapshot(0);
 }
 // Physical switch chooses the next mode but never clears the persisted STOP.
 assert(controller_set_stopped(1));mode_observe_switch(SW_COOL);
 mode_observe_switch(SW_ICE_FLUSH);mode_observe_switch(SW_ICE_FLUSH);mode_observe_switch(SW_ICE_FLUSH);
 assert(controller_stopped&&switch_state==SW_ICE_FLUSH);assert_off();
 assert(controller_set_stopped(0));assert(program==ICE_FLUSH&&!program_init);
 // START cannot bypass any lock, renewal prompt or unsettled switch.
 assert(controller_set_stopped(1));eData.pin_enable=1;
 uint8_t *gates[]={&eData.shutdown,&eData.pin_locked,&password_gate,&eData.pin_request,&mode_candidate_count};
 for(unsigned i=0;i<5;++i) {*gates[i]=1;assert(!controller_set_stopped(0));assert(controller_stopped);assert_off();*gates[i]=0;}
 physical_switch_ready=0;assert(!controller_set_stopped(0));physical_switch_ready=1;
 // The remote PIN gate remains serviceable while physical events are discarded.
 program=COOL;eData.pin_request=1;controller_stopped_update();
 assert(program==PASSWORD_CHECK&&program_init&&password_gate&&gate_updates==1);assert_off();
 eData.pin_request=0;eData.pin_locked=1;controller_stopped_update();
 assert(program==PASSWORD_BACKUP&&program_init&&gate_updates==2);assert_off();
 eData.pin_locked=0;password_gate=0;eData.pin_enable=0;saved=eData;
 // Failed clear never starts; failed STOP still cuts outputs and reports failure.
 fail_write=1;assert(!controller_set_stopped(0));assert(controller_stopped);assert_off();
 fail_write=0;assert(controller_set_stopped(0));
 fail_write=1;assert(!controller_set_stopped(1));assert(controller_stopped);assert_off();
 fail_write=0;assert(controller_set_stopped(1));controller_stopped=0;controller_restore_stop();assert(controller_stopped);
 eData.stop_inverse=0;controller_restore_stop();assert(controller_stopped); // bad private record fails off
 // Every logical countdown pauses; system time/UART/watchdog still progress.
 for(unsigned backup=0;backup<2;++backup) {
   controller_stopped=0;program=COOL;program_init=1;switch_state=SW_COOL;physical_switch_ready=1;
   eData.shutdown=0;eData.pin_locked=0;eData.pin_request=0;password_gate=0;
   eData.pin_enable=1;eData.pin_backup_used=backup;eData.pin_period_day=999;eData.pin_backup_period_day=999;
   eData.try_time=999;eData.check_box[TRY_TIME_UNIT]=0;eData.tried_time=3;eData.pin_day_count=7;
   shutdown_timeout=5998;password_day_tick=35998;SET_press_timeout=UP_press_timeout=DOWN_press_timeout=9;
   count_log=42;hcf_mode_timeout=1;countdown=1234;countdown_RL3=2345;countdown_sig=3456;
   controller_restart_pending=0;history_step(); // A real HCF recording was in progress.
   assert(controller_set_stopped(1));
   uint32_t held_history=count_log;int saved_commits=commits,prior_uart=uart_calls,prior_watchdog=watchdog_calls;
   for(unsigned n=0;n<10000;++n) {now+=100;loop_step();history_step();password_periodic_update();}
   assert(shutdown_timeout==5998&&password_day_tick==35998&&eData.tried_time==3&&eData.pin_day_count==7);
   assert(SET_press_timeout==9&&UP_press_timeout==9&&DOWN_press_timeout==9);
   assert(countdown==1234&&countdown_RL3==2345&&countdown_sig==3456&&count_log==held_history);
   assert(commits==saved_commits&&uart_calls==prior_uart+10000&&watchdog_calls==prior_watchdog+10000);
   assert(eData.stop_try_ticks==5998&&eData.stop_pin_ticks==35998);
   // A stopped reboot must restore the exact saved 100 ms fractions.
   shutdown_timeout=password_day_tick=0;controller_stopped=0;eData=saved;controller_restore_stop();
   assert(controller_stopped&&shutdown_timeout==5998&&password_day_tick==35998);
   now=0xffffffc0u;assert(controller_set_stopped(0)); // Resume across millis rollover.
   saved_commits=commits;history_step();assert(commits==saved_commits&&count_log==0); // no phantom history record
   now+=99;loop_step();assert(shutdown_timeout==5998&&password_day_tick==35998);
   now+=1;loop_step();assert(shutdown_timeout==5999&&password_day_tick==35999);
   now+=100;loop_step();assert(shutdown_timeout==0&&password_day_tick==0);
   assert(eData.tried_time==4&&eData.pin_day_count==8&&!eData.pin_request&&!eData.pin_locked);
   // An explicit remote unlock while paused resets only its intended PIN period,
   // and the existing commit stores the updated fraction for a stopped reboot.
   assert(controller_set_stopped(1));password_day_tick=123;shutdown_timeout=456;
   password_period_tick_reset();AP_EEPROM_Commit();
   shutdown_timeout=password_day_tick=0;controller_stopped=0;eData=saved;controller_restore_stop();
   assert(controller_stopped&&shutdown_timeout==456&&password_day_tick==0);
 }
 // Explicit admin renewal remains allowed while STOP, saving a fresh TRY
 // fraction together with the latch, without changing the paused PIN remainder.
 uint8_t grant[217]={0};memcpy(grant,"\xe3TRY1",5);grant[6]=3;
 for(unsigned i=8;i<24;++i) grant[i]=(uint8_t)i;
 eData.init=2;password_day_tick=345;shutdown_timeout=123;AP_EEPROM_Commit();
 assert(usage_renew_apply(grant)==1&&controller_stopped&&shutdown_timeout==0);
 assert(eData.try_time==3&&eData.stop_try_ticks==0&&eData.stop_pin_ticks==345);
 shutdown_timeout=password_day_tick=0;controller_stopped=0;eData=saved;controller_restore_stop();
 assert(controller_stopped&&shutdown_timeout==0&&password_day_tick==345);
 puts("PASS: STOP/START hardware and UART; all logical counters frozen, TRY/PIN primary+backup remainders survive STOP reboot, no catch-up across clock wrap, no phantom history, persistence failures and locks");
 return 0;
}
'''

# The stopped path precedes EVERY logical counter but still services UART/WDT.
main = source[source.index('void main(void)'):]
stop_branch = main.index('if (controller_stopped) {')
assert main.index('if (!eData.shutdown && eData.try_time != 0)') > stop_branch
assert main.index('password_periodic_update();') > stop_branch
stop_body = main[stop_branch:main.index('button_update();', stop_branch)]
assert 'telemetry_update();' in stop_body and 'continue;' in stop_body and 'Clear_WDT();' in stop_body
assert main.index('controller_restore_stop();') < main.index('display_init();')

with tempfile.TemporaryDirectory(prefix='ms51-stop-', dir=os.environ.get('MS51_TEST_WORK')) as directory:
    p = Path(directory)
    (p/'stop.c').write_text(prefix+production+protocol, encoding='utf-8')
    binary = p/('stop.exe' if os.name=='nt' else 'stop')
    subprocess.run([os.environ.get('CC','gcc'),'-D__SDCC','-std=c99','-Wall','-Wextra','-Werror',str(p/'stop.c'),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
