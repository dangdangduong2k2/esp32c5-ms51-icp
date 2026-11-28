#!/usr/bin/env python3
"""Exercise real C5 STOP HTTP handler, UART framing/parser and capability gate."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
uart = (root / 'main/ms51_debug_uart.c').read_text(encoding='utf-8')
web = (root / 'main/ms51_web.c').read_text(encoding='utf-8')
cloud = (root / 'main/ms51_cloud.c').read_text(encoding='utf-8')

def function(source, name):
    match = re.search(r'^(?:static )?(?:void|bool|int|esp_err_t|uint16_t) ' + name + r'\([^;]*?\)\s*\{', source, re.M)
    assert match, name
    start = source.index('{', match.start())
    depth, end = 1, start + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[match.start():end] + '\n'

cjson_dir = Path(os.environ['CJSON_SOURCE_DIR'])
defines = '\n'.join(re.findall(r'^#define MS51_(?:RUNTIME_[A-Z_]+|DEBUG_LINE_SIZE|DEBUG_UART_PORT) .*$', uart, re.M))
# The transport state and parser enum are copied verbatim, not a parallel model.
types = uart[uart.index('typedef enum {'):uart.index('/* GPIO0 and GPIO1')]
prefix = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "cJSON.h"
#include "ms51_debug_uart.h"
#define ESP_FAIL 9
#define ESP_ERR_TIMEOUT 10
#define UART_NUM_1 1
#define pdTRUE 1
#define portMAX_DELAY 0xffffffffu
#define pdMS_TO_TICKS(ms) (ms)
typedef unsigned TickType_t;
typedef void *SemaphoreHandle_t;
typedef void *TaskHandle_t;
static uint64_t now=10000000;
static uint64_t esp_timer_get_time(void) {return now;}
static int xSemaphoreTake(void *,TickType_t);
static void xSemaphoreGive(void *);
static int uart_write_bytes(int,const char *,size_t);
static esp_err_t uart_wait_tx_done(int,TickType_t);
'''
stubs = r'''
static int response_tokens,write_count,scenario,ack_status,held,web_busy;
static uint8_t last_frame[256];static size_t last_size;
static int xSemaphoreTake(void *semaphore,TickType_t wait) {
    assert(semaphore);
    if(semaphore==s_state.response_semaphore) {
        if(!response_tokens)return 0;
        response_tokens--;return pdTRUE;
    }
    (void)wait;return pdTRUE;
}
static void xSemaphoreGive(void *semaphore) {
    assert(semaphore);if(semaphore==s_state.response_semaphore)response_tokens++;
}
static int uart_write_bytes(int port,const char *text,size_t length) {
    assert(port==UART_NUM_1);write_count++;memcpy(last_frame,text,length);last_size=length;
    assert(length==7&&last_frame[0]==0xA5&&last_frame[1]==0x5A&&last_frame[2]&&last_frame[3]==1&&last_frame[4]<=1);
    uint16_t crc=0xffff;
    for(size_t i=1;i<length-2;i++)crc=crc16_update(crc,last_frame[i]);
    assert(last_frame[length-2]==(uint8_t)(crc>>8)&&last_frame[length-1]==(uint8_t)crc);
    if(scenario==5)return -1;
    if(scenario==1)return (int)length;
    uint8_t response[8]={0xA6,0x5A,last_frame[2],(uint8_t)ack_status,0,0,0,0};
    if(scenario==2)response[2]++;
    if(scenario==3)response[1]=MS51_RUNTIME_COMMAND_MODE;
    size_t size=7;
    if(scenario==6){response[4]=1;response[5]=7;size=8;}
    crc=0xffff;for(size_t i=1;i<size-2;i++)crc=crc16_update(crc,response[i]);
    response[size-2]=(uint8_t)(crc>>8);response[size-1]=(uint8_t)crc;
    if(scenario==4)response[size-1]^=1;
    for(size_t i=0;i<size;i++)assert(process_runtime_response_byte_locked(response[i]));
    return (int)length;
}
static esp_err_t uart_wait_tx_done(int port,TickType_t wait) {(void)port;(void)wait;return scenario==7?ESP_FAIL:ESP_OK;}
typedef struct {const char *body;bool wrong;} httpd_req_t;
#define HTTP_JSON_BODY_SIZE 1024
#define MS51_OPERATION_FOREGROUND_WAIT 1000
static int http_code,send_count,finish_count;static bool replied_stopped,replied_ok;
static bool wrong_device(httpd_req_t *r) {return r->wrong;}
static esp_err_t receive_json(httpd_req_t *r,char *out,size_t size) {
    if(!r->body||strlen(r->body)>=size)return ESP_ERR_INVALID_ARG;
    strcpy(out,r->body);return ESP_OK;
}
static esp_err_t send_error_json(httpd_req_t *r,const char *status,const char *message,esp_err_t error) {
    (void)r;assert(message&&error);http_code=atoi(status);replied_ok=false;send_count++;return ESP_OK;
}
static esp_err_t send_json(httpd_req_t *r,const char *text,void *arg) {
    (void)r;(void)arg;cJSON *json=cJSON_Parse(text);assert(json);
    http_code=200;replied_ok=cJSON_IsTrue(cJSON_GetObjectItem(json,"ok"));
    replied_stopped=cJSON_IsTrue(cJSON_GetObjectItem(json,"stopped"));cJSON_Delete(json);send_count++;return ESP_OK;
}
static esp_err_t ms51_operation_lock(int wait) {(void)wait;if(web_busy==1)return ESP_ERR_TIMEOUT;assert(!held);held=1;return 0;}
static void ms51_operation_unlock(void) {assert(held);held=0;}
static bool state_begin_runtime_operation(const char *op,const char *message) {assert(!strcmp(op,"stop")&&message&&held);return web_busy!=2;}
static void state_finish_runtime_operation(const char *message,esp_err_t error) {(void)error;assert(message&&held);finish_count++;}
'''
checks = r'''
static void setup(void) {
    memset(&s_state,0,sizeof(s_state));s_state.mutex=(void*)1;s_state.command_mutex=(void*)2;s_state.response_semaphore=(void*)3;
    s_state.initialized=s_state.enabled=s_state.receiver_attached=true;
    strcpy(s_state.variables[0].name,"stop_v");strcpy(s_state.variables[0].value,"1");s_state.variables[0].updated_us=now-1;
    response_tokens=write_count=scenario=ack_status=held=web_busy=http_code=send_count=finish_count=0;
    replied_ok=false;
}
static void request(const char *body) {httpd_req_t req={body,false};assert(stop_handler(&req)==ESP_OK);assert(!held);}
int main(void) {
    assert(allowed("POST","/api/stop")&&!allowed("GET","/api/stop")&&!allowed("DELETE","/api/stop"));
    setup();uint8_t status=0xff;
    for(int i=0;i<260;i++) {
        assert(ms51_debug_uart_set_stop(i%2,&status)==ESP_OK&&status==0);
        assert(last_frame[4]==i%2&&last_frame[2]!=0); // 8-bit sequence wraps safely
    }
    int before=write_count;
    uint8_t invalid=2;
    assert(runtime_config_request(MS51_RUNTIME_COMMAND_STOP,&invalid,1,NULL,&status)==ESP_ERR_INVALID_ARG);
    assert(runtime_config_request(MS51_RUNTIME_COMMAND_STOP,&invalid,0,NULL,&status)==ESP_ERR_INVALID_ARG);
    assert(runtime_config_request(MS51_RUNTIME_COMMAND_STOP,&invalid,2,NULL,&status)==ESP_ERR_INVALID_ARG);
    assert(write_count==before);
    setup();request("{\"stopped\":true}");assert(http_code==200&&replied_ok&&replied_stopped&&write_count==1&&finish_count==1);
    request("{\"stopped\":false}");assert(http_code==200&&replied_ok&&!replied_stopped&&write_count==2);
    const char *invalid_json[]={"{}","[]","{\"stopped\":1}","{\"stopped\":0}","{\"stopped\":\"true\"}",
        "{\"stopped\":null}","{\"stopped\":true,\"extra\":1}","{\"stopped\":true,\"stopped\":false}","{"};
    for(unsigned i=0;i<sizeof(invalid_json)/sizeof(*invalid_json);i++) {
        setup();request(invalid_json[i]);assert(http_code==400&&!write_count&&!replied_ok);
    }
    for(int failure=0;failure<8;failure++) {
        setup();
        if(failure==0)s_state.variables[0].name[0]=0;
        if(failure==1)strcpy(s_state.variables[0].value,"2");
        if(failure==2)s_state.variables[0].updated_us=now-5000000;
        if(failure==3)s_state.variables[0].updated_us=now+1;
        if(failure==4)s_state.variables[0].updated_us=0;
        if(failure==5)s_state.receiver_attached=false;
        if(failure==6)s_state.paused_for_icp=true;
        if(failure==7)s_state.enabled=false;
        request("{\"stopped\":true}");assert(http_code==409&&!write_count&&!replied_ok);
    }
    setup();s_state.variables[0].updated_us=now-4999999;
    request("{\"stopped\":true}");assert(http_code==200&&write_count==1);
    for(int failure=1;failure<=7;failure++) {
        setup();scenario=failure;request("{\"stopped\":true}");
        assert(!replied_ok&&http_code>=400&&write_count==1); // never resend after uncertain result
    }
    setup();ack_status=2;request("{\"stopped\":false}");assert(http_code==409&&!replied_ok&&write_count==1);
    for(int busy=1;busy<=2;busy++) {setup();web_busy=busy;request("{\"stopped\":true}");assert(http_code==409&&!write_count&&!finish_count);}
    setup();httpd_req_t wrong={"{\"stopped\":true}",true};stop_handler(&wrong);assert(!write_count&&!send_count);
    puts("PASS C5 STOP: strict boolean JSON, fresh capability, absent/old/paused MCU blocked, UART0x5A CRC/sequence/ACK validation, STOP+START, no fake success/retry after lost ACK, operation serialization");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='stop-api-', dir=os.environ.get('MS51_TEST_WORK')) as tmp:
    p=Path(tmp)
    text=prefix+defines+'\n'+types+'\n'+''.join(function(uart,n) for n in (
        'crc16_update','reset_partial_line_locked','reset_runtime_parser_locked',
        'finish_runtime_response_locked','process_runtime_response_byte_locked','runtime_config_request',
        'stop_supported','ms51_debug_uart_set_stop'))+stubs+function(web,'stop_handler')+function(cloud,'allowed')+checks
    (p/'test.c').write_text(text,encoding='utf-8')
    exe=p/('test.exe' if os.name=='nt' else 'test')
    subprocess.run([os.environ.get('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror',
                    '-I',str(root/'tests/image'),'-I',str(root/'main'),'-I',str(cjson_dir),
                    str(p/'test.c'),str(cjson_dir/'cJSON.c'),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
