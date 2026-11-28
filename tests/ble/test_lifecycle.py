"""Host fault injection of the production BLE GAP/startup functions."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
source = (root / 'main/ms51_ble.c').read_text(encoding='utf-8')

def function(name):
    match = re.search(r'^(?:static )?(?:void|bool|int|esp_err_t) ' + name + r'\([^;]*?\) \{', source, re.M)
    assert match, name
    start = source.index('{', match.start())
    depth = 1
    end = start + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[match.start():end] + '\n'

prefix = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define ESP_OK 0
#define ESP_FAIL 1
#define ESP_ERR_NO_MEM 2
#define ESP_LOGW(...) ((void)0)
#define ESP_LOGI(...) ((void)0)
#define BLE_HS_CONN_HANDLE_NONE 0xffff
#define BLE_GAP_EVENT_CONNECT 1
#define BLE_GAP_EVENT_DISCONNECT 2
#define BLE_GAP_EVENT_SUBSCRIBE 3
#define BLE_GAP_EVENT_NOTIFY_TX 4
#define BLE_GAP_EVENT_ADV_COMPLETE 5
#define BLE_GAP_EVENT_REPEAT_PAIRING 6
#define BLE_GAP_REPEAT_PAIRING_RETRY 1
#define BLE_HS_EDONE 14
#define BLE_HS_ADV_F_DISC_GEN 2
#define BLE_HS_ADV_F_BREDR_UNSUP 4
#define BLE_GAP_CONN_MODE_UND 1
#define BLE_GAP_DISC_MODE_GEN 2
#define BLE_HS_FOREVER -1
#define BLE_HS_IO_NO_INPUT_OUTPUT 3
#define BLE_SM_PAIR_KEY_DIST_ENC 1
#define BLE_SM_PAIR_KEY_DIST_ID 2
#define pdPASS 1
typedef int esp_err_t;
typedef void *QueueHandle_t;
typedef void *SemaphoreHandle_t;
typedef struct {int u;} ble_uuid128_t;
static ble_uuid128_t service_uuid;
static int services[1];
struct ble_gap_conn_desc {int peer_id_addr;};
struct ble_npl_event {int ignored;};
struct ble_npl_callout {bool armed;unsigned delay;void (*callback)(struct ble_npl_event *);};
struct ble_hs_adv_fields {int flags;ble_uuid128_t *uuids128;int num_uuids128,uuids128_is_complete;uint8_t *name;size_t name_len;int name_is_complete;};
struct ble_gap_adv_params {int conn_mode,disc_mode;};
struct ble_gap_event {
    int type;
    struct {int status;uint16_t conn_handle;} connect;
    struct {struct {uint16_t conn_handle;} conn;} disconnect;
    struct {uint16_t conn_handle,attr_handle;bool cur_indicate;} subscribe;
    struct {uint16_t conn_handle;bool indication;int status;} notify_tx;
    struct {uint16_t conn_handle;} repeat_pairing;
};
static struct {void (*sync_cb)(void);void (*reset_cb)(int);void (*store_status_cb)(void);
 int sm_io_cap,sm_bonding,sm_sc,sm_our_key_dist,sm_their_key_dist;} ble_hs_cfg;
static uint16_t tx_handle=7,connection=BLE_HS_CONN_HANDLE_NONE;
static unsigned generation,incoming_size;
static bool subscribed,tx_confirmed,host_synced;
static uint8_t address_type,retry_backoff;
static unsigned retry_generation;
static struct ble_npl_callout adv_retry;
static QueueHandle_t jobs;
static SemaphoreHandle_t tx_done;
typedef struct {char *json;unsigned generation;uint16_t conn;} job_t;
static int fail_queue,fail_sem,fail_init,fail_gatt,fail_worker,fail_adv_stage;
static int queue_count,sem_count,host_count,worker_count,init_calls,deinit_calls,security_calls,sem_gives;
static int adv_calls,adv_sets,adv_rsp_sets,callout_resets,callout_deinits;
static bool adv_active;
static void *xQueueCreate(int count,size_t size) {assert(count==1&&size==sizeof(job_t));if(fail_queue)return NULL;queue_count++;return (void*)1;}
static void *xSemaphoreCreateBinary(void) {if(fail_sem)return NULL;sem_count++;return (void*)2;}
static void vQueueDelete(void *q) {assert(q);queue_count--;}
static void vSemaphoreDelete(void *s) {assert(s);sem_count--;}
static void xSemaphoreGive(void *s) {assert(s);sem_gives++;}
static int nimble_port_init(void) {init_calls++;if(fail_init)return 91;host_count++;return 0;}
static void nimble_port_deinit(void) {deinit_calls++;host_count--;}
static void *nimble_port_get_dflt_eventq(void) {return (void*)3;}
static void ble_npl_callout_init(struct ble_npl_callout *c,void *q,void (*fn)(struct ble_npl_event*),void *arg) {(void)arg;assert(q);memset(c,0,sizeof(*c));c->callback=fn;}
static void ble_npl_callout_stop(struct ble_npl_callout *c) {c->armed=false;}
static void ble_npl_callout_reset(struct ble_npl_callout *c,unsigned ticks) {c->armed=true;c->delay=ticks;callout_resets++;}
static void ble_npl_callout_deinit(struct ble_npl_callout *c) {c->armed=false;callout_deinits++;}
static unsigned ble_npl_time_ms_to_ticks32(unsigned ms) {return ms;}
static bool ble_gap_adv_active(void) {return adv_active;}
static int ble_gap_adv_set_fields(struct ble_hs_adv_fields *f) {assert(f->num_uuids128==1);adv_sets++;return fail_adv_stage==1?11:0;}
static int ble_gap_adv_rsp_set_fields(struct ble_hs_adv_fields *f) {assert(f->name_len>0);adv_rsp_sets++;return fail_adv_stage==2?12:0;}
static int ble_gap_adv_start(int type,void *peer,int duration,struct ble_gap_adv_params *p,int(*cb)(struct ble_gap_event*,void*),void *arg) {
 (void)type;(void)peer;(void)arg;assert(duration==BLE_HS_FOREVER&&p->conn_mode==BLE_GAP_CONN_MODE_UND&&cb);
 adv_calls++;if(fail_adv_stage==3)return 13;adv_active=true;return 0;
}
static int ble_gap_security_initiate(uint16_t conn) {assert(conn!=BLE_HS_CONN_HANDLE_NONE);security_calls++;return 0;}
static int ble_gap_conn_find(uint16_t conn,struct ble_gap_conn_desc *d) {(void)conn;d->peer_id_addr=5;return 0;}
static void ble_store_util_delete_peer(int *addr) {assert(*addr==5);}
static int ble_hs_util_ensure_addr(int prefer_random) {(void)prefer_random;return 0;}
static int ble_hs_id_infer_auto(int privacy,uint8_t *type) {(void)privacy;*type=1;return 0;}
static void ble_store_util_status_rr(void) {}
static void ble_svc_gap_init(void) {}
static void ble_svc_gatt_init(void) {}
static int ble_gatts_count_cfg(int *s) {assert(s==services);return fail_gatt==1;}
static int ble_gatts_add_svcs(int *s) {assert(s==services);return fail_gatt==2;}
static const char *ms51_presence_id(void) {return "ms51-3844be1fe4e0";}
static int ble_svc_gap_device_name_set(const char *n) {assert(!strcmp(n,"HenGio-1fe4e0"));return 0;}
static const char *ble_svc_gap_device_name(void) {return "HenGio-1fe4e0";}
static void ble_att_set_preferred_mtu(int n) {assert(n==247);}
static void ble_store_config_init(void) {}
static void worker(void *arg) {(void)arg;}
static void host(void *arg) {(void)arg;}
static int xTaskCreate(void(*fn)(void*),const char *n,int stack,void *arg,int priority,void *handle) {
 (void)arg;(void)handle;assert(fn==worker&&!strcmp(n,"ble_commands")&&stack==6144&&priority==4);
 if(fail_worker)return 0;worker_count++;return pdPASS;
}
static void nimble_port_freertos_init(void(*fn)(void*)) {assert(fn==host);}
static void advertise(void);
'''
checks = r'''
static void fire_retry(void) {assert(adv_retry.armed);adv_retry.armed=false;adv_retry.callback(NULL);}
int main(void) {
    // Every pre-host-start failure frees both control objects; no phantom worker.
    fail_queue=1;assert(ms51_ble_start()==ESP_ERR_NO_MEM);fail_queue=0;
    assert(!queue_count&&!sem_count&&!jobs&&!tx_done);
    fail_sem=1;assert(ms51_ble_start()==ESP_ERR_NO_MEM);fail_sem=0;
    assert(!queue_count&&!sem_count);
    fail_init=1;assert(ms51_ble_start()==91);fail_init=0;
    assert(!queue_count&&!sem_count&&!host_count);
    for(int stage=1;stage<=2;stage++) {fail_gatt=stage;assert(ms51_ble_start()==ESP_FAIL);assert(!host_count&&!queue_count&&!sem_count);}
    fail_gatt=0;fail_worker=1;assert(ms51_ble_start()==ESP_ERR_NO_MEM);fail_worker=0;
    assert(!queue_count&&!sem_count&&!host_count&&!worker_count&&deinit_calls==3&&callout_deinits==3);
    assert(ms51_ble_start()==ESP_OK);assert(host_count==1&&worker_count==1&&queue_count==1&&sem_count==1);
    assert(!adv_calls);int initialized=init_calls;
    // Initial discovery: set-fields, scan response and start failures retry.
    fail_adv_stage=1;ble_hs_cfg.sync_cb();assert(adv_retry.armed&&adv_retry.delay==500&&!adv_calls);
    fail_adv_stage=2;fire_retry();assert(adv_retry.armed&&adv_retry.delay==1000&&!adv_calls);
    fail_adv_stage=3;fire_retry();assert(adv_retry.armed&&adv_retry.delay==2000&&adv_calls==1);
    for(int i=0;i<5;i++){fire_retry();assert(adv_retry.armed&&adv_retry.delay==4000);}
    fail_adv_stage=0;fire_retry();assert(adv_active&&!adv_retry.armed&&retry_backoff==0);
    assert(init_calls==initialized); // never reinitializes the stack on failure
    int starts=adv_calls;advertise();assert(adv_calls==starts);
    struct ble_gap_event event={.type=BLE_GAP_EVENT_CONNECT};event.connect.conn_handle=20;
    adv_active=false;gap_event(&event,NULL);assert(connection==20&&security_calls==1&&!subscribed);
    job_t stale={.generation=generation,.conn=20};assert(!live(&stale));
    event.type=BLE_GAP_EVENT_SUBSCRIBE;event.subscribe.conn_handle=19;event.subscribe.attr_handle=tx_handle;event.subscribe.cur_indicate=true;
    gap_event(&event,NULL);assert(!subscribed); // callback for an old connection
    event.subscribe.conn_handle=20;gap_event(&event,NULL);assert(subscribed&&live(&stale));
    advertise();assert(adv_calls==starts); // no second advertiser while connected
    event.type=BLE_GAP_EVENT_DISCONNECT;event.disconnect.conn.conn_handle=19;
    gap_event(&event,NULL);assert(connection==20&&subscribed&&live(&stale));
    fail_adv_stage=3;event.disconnect.conn.conn_handle=20;gap_event(&event,NULL);
    assert(connection==BLE_HS_CONN_HANDLE_NONE&&!subscribed&&!live(&stale)&&adv_retry.armed&&sem_gives==1);
    // A successful connection cancels retry; even already-queued callback cannot restart advertising.
    event.type=BLE_GAP_EVENT_CONNECT;event.connect.conn_handle=21;gap_event(&event,NULL);
    assert(!adv_retry.armed);starts=adv_calls;retry_advertise(NULL);assert(adv_calls==starts);
    // Host reset invalidates old jobs/subscriptions and waits for sync, then resumes advertising.
    job_t before_reset={.generation=generation,.conn=21};subscribed=true;assert(live(&before_reset));
    ble_hs_cfg.reset_cb(99);assert(!host_synced&&!subscribed&&!live(&before_reset)&&connection==BLE_HS_CONN_HANDLE_NONE);
    starts=adv_calls;advertise();assert(adv_calls==starts);
    fail_adv_stage=0;adv_active=false;ble_hs_cfg.sync_cb();assert(adv_active);
    // Failed connection attempts restart discoverability too.
    event.type=BLE_GAP_EVENT_CONNECT;event.connect.status=5;adv_active=false;gap_event(&event,NULL);
    assert(connection==BLE_HS_CONN_HANDLE_NONE&&adv_active&&!subscribed);
    assert(init_calls==initialized&&worker_count==1);
    puts("PASS BLE lifecycle: transient advertising failures/backoff/recovery, no advertising while connected, stale callbacks/jobs, disconnect/resync, startup allocation cleanup, no stack reinit");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='ble-lifecycle-', dir=os.environ.get('MS51_TEST_WORK')) as tmp:
    p = Path(tmp)
    p.joinpath('test.c').write_text(prefix + '\n'.join(function(n) for n in (
        'live', 'retry_advertise', 'schedule_advertise', 'gap_event', 'advertise',
        'reset_host', 'sync_host', 'ms51_ble_start')) + checks, encoding='utf-8')
    binary = p / ('test.exe' if os.name == 'nt' else 'test')
    subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra',
                    '-Wno-unused-parameter', '-Werror', str(p / 'test.c'), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
