#!/usr/bin/env python3
"""Golden vectors for actual MCU EEPROM byte codec on host and an 8051 simulator."""
from pathlib import Path
import argparse,hashlib,itertools,json,os,re,shutil,subprocess
from ms51_test_support import MCU as source, WORK as work

out=work/'eeprom-codec'
out.mkdir(parents=True,exist_ok=True)
(out/'validation.json').write_text('{"ok": false, "status": "running"}\n',encoding='utf-8')
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--simulate',action='store_true',help='Also compile and run actual8051 golden vectors with SDCC/s51')
args=parser.parse_args()
header=(source/'header.h').read_text(encoding='utf-8')
flash=(source/'library/Data_Flash.c').read_text(encoding='utf-8')
uart=(source/'telemetry.c').read_text(encoding='utf-8')
struct=header[header.index('struct eeprom_type'):header.index('} xdata eData;')+len('} xdata eData;')]

def function(text,name):
    m=re.search(r'^(?:static\s+)?(?:void|uint8_t|uint16_t|uint32_t)\s+'+name+r'\([^;{}]*\)\s*\{',text,re.M)
    assert m,name
    p=m.end();depth=1
    while depth:
        depth+=(text[p]=='{')-(text[p]=='}');p+=1
    return text[m.start():p]+'\n'

fields=[];offset=0
for line in struct.splitlines():
    m=re.search(r'(uint8_t|uint16_t|uint32_t)\s+(\w+)((?:\[\d+\])*)\s*;',line)
    if not m:continue
    kind,name,dims=m.groups();width={'uint8_t':1,'uint16_t':2,'uint32_t':4}[kind]
    dimensions=[int(x) for x in re.findall(r'\d+',dims)]
    for indices in itertools.product(*(range(x) for x in dimensions)):
        field=name+''.join(f'[{i}]' for i in indices)
        fields.append((field,offset,width));offset+=width
assert offset==248
golden=bytes((i*37+11)&255 for i in range(248))
second=bytes((i*61+19)&255 for i in range(248))
format_array=lambda b:','.join(f'0x{x:02x}' for x in b)
prefix=r'''
#include <stdint.h>
#include <stddef.h>
#ifdef TEST_HOST
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define code
#define xdata
#pragma pack(push,1)
#else
#define code __code
#define xdata __xdata
#endif
'''+struct+r'''
#ifdef TEST_HOST
#pragma pack(pop)
#endif
typedef char exact_layout[(sizeof(eData)==248)?1:-1];
uint8_t xdata * xdata page_buffer;
'''
codec=flash[flash.index('#ifdef __SDCC'):flash.index('void AP_EEPROM_Init')]
common=prefix+codec+f'const uint8_t code golden[248]={{{format_array(golden)}}};\n'+f'const uint8_t code second[248]={{{format_array(second)}}};\n'
native_checks=''.join(f'if(eData.{name}!=0x{int.from_bytes(golden[at:at+width],"big"):X}UL)return 3;\n' for name,at,width in fields)
native_sets=''.join(f'eData.{name}=0x{int.from_bytes(second[at:at+width],"big"):X}UL;\n' for name,at,width in fields)
read16_checks=''.join(f'if(AP_EEPROM_RAM_Read16({at})!=0x{int.from_bytes(golden[at:at+width],"big"):X}U)return 4;\n' for name,at,width in fields if width==2)
vectors=r'''
static uint8_t vectors(void) {
 uint16_t i,j;
 const uint8_t code example[2]={0x12,0x34};
 page_buffer=(uint8_t*)&eData;
 for(i=0;i<248;i++)AP_EEPROM_RAM_Write(i,golden[i]);
 for(i=0;i<248;i++)if(AP_EEPROM_RAM_Read(i)!=golden[i])return 2;
'''+native_checks+read16_checks+native_sets+r'''
 for(i=0;i<248;i++)if(AP_EEPROM_RAM_Read(i)!=second[i])return 5;
 // Every individual byte setter changes just that canonical byte.
 for(i=0;i<248;i++) {
   for(j=0;j<248;j++)AP_EEPROM_RAM_Write(j,golden[j]);
   AP_EEPROM_RAM_Write(i,(uint8_t)(golden[i]^0xff));
   for(j=0;j<248;j++)if(AP_EEPROM_RAM_Read(j)!=(j==i?(uint8_t)(golden[j]^0xff):golden[j]))return 6;
 }
 for(i=0;i<248;i++)AP_EEPROM_RAM_Write(i,golden[i]);
 for(i=0;i<217;i++)AP_EEPROM_RAM_Write(i,second[i]);
 for(i=0;i<248;i++)if(AP_EEPROM_RAM_Read(i)!=(i<217?second[i]:golden[i]))return 7;
 if(AP_EEPROM_Read((const uint16_t code*)example)!=0x12)return 8;
 return 0xA5;
}
'''

# Host executes actual load/commit loops. Only physical CODE/IAP accesses are
# replaced by a flash array; serialization/index/readback code is unmodified.
host=common+r'''
#include <stdbool.h>
uint8_t flash_image[32768];
uint16_t Size_Buffer,Address_Flash;
uint8_t EA=1,IAPAL,IAPAH,IAPFD,IAPCN,IAPUEN,CHPCON,WDCON;
#define No_Load 0
#define SET_BIT0 1
#define SET_BIT6 64
#define CLR_BIT0 0xfe
#define TA_protected ((void)0)
int commits;
void controller_prepare_eeprom(void) {}
void simulate_iap(void) {
 uint16_t address=((uint16_t)IAPAH<<8)|IAPAL;
 assert(address>=0x7f00&&address<0x8000);
 if(IAPCN==0x22)memset(flash_image+address,255,128);
 else {assert(IAPCN==0x21);flash_image[address]=IAPFD;}
}
uint8_t flash_read(uint16_t address) {assert(address<0x8000);return flash_image[address];}
'''
host+=function(flash,'AP_EEPROM_Init').replace('AP_EEPROM_Read((const uint16_t code *)(Address_Flash + i))','flash_read(Address_Flash + i)')
host+=function(flash,'AP_Erase_Page').replace('IAPTRG |= SET_BIT0;','simulate_iap();')
host+=function(flash,'AP_EEPROM_Commit').replace('IAPTRG |= SET_BIT0;','simulate_iap();')
host+=r'''
#define TELEMETRY_CONFIG_SIZE 217u
#define TELEMETRY_TX_BUFFER_SIZE 512u
#define TELEMETRY_RESPONSE_SOF 0xA6u
#define eeprom_init_val 2
uint8_t telemetry_tx_buffer[512],telemetry_buffer_overflow,telemetry_response_with_config=1;
uint8_t telemetry_response_command=0x47,telemetry_response_sequence=11,telemetry_response_status;
uint16_t telemetry_tx_length;
uint8_t telemetry_rx_payload[217];
uint8_t password_remote_state(void) {return 0;}
'''
for name in ['telemetry_append_char','telemetry_crc16_update','telemetry_build_config_response']:
    host+=function(uart,name)
host+=uart[uart.index('static uint16_t telemetry_read_u16_be'):uart.index('static void telemetry_schedule_config_response')]
host+=uart[uart.index('static uint8_t telemetry_local_editable'):uart.index('static void telemetry_finish_config_command')]
host+=vectors+r'''
int main(void) {
 uint16_t i;uint8_t before[248];
 assert(vectors()==0xa5);
 memset(flash_image,0xa5,sizeof(flash_image));memcpy(flash_image+0x7f00,golden,248);
 AP_EEPROM_Init(0x8000,256,(uint8_t*)&eData,sizeof(eData));
 assert(EA==1);for(i=0;i<248;i++)assert(AP_EEPROM_RAM_Read(i)==golden[i]);
'''+native_checks.replace('return 3','assert(0)')+r'''
 telemetry_build_config_response();assert(telemetry_tx_length==224);
 assert(!memcmp(telemetry_tx_buffer+5,golden,217));
 uint16_t crc=0xffff;for(i=1;i<222;i++)crc=telemetry_crc16_update(crc,telemetry_tx_buffer[i]);
 assert(telemetry_tx_buffer[222]==(crc>>8)&&telemetry_tx_buffer[223]==(crc&255));
'''+native_sets+r'''
 AP_EEPROM_Commit();assert(!memcmp(flash_image+0x7f00,second,248));
 for(i=0;i<0x7f00;i++)assert(flash_image[i]==0xa5);
 for(i=0;i<248;i++)assert(AP_EEPROM_RAM_Read(i)==second[i]);
 // A genuine local settings write must read multi-byte limits in legacy BE,
 // preserve protected history/PIN/TRY/STOP receipts and serialize native values.
 memset(&eData,0,sizeof(eData));eData.init=2;eData.delayST=70;eData.HCF_time=10;
 for(i=0;i<4;i++){eData.time[i/2][i%2]=5;eData.time_min[i/2][i%2]=1;eData.time_max[i/2][i%2]=999;}
 eData.time_max[2][0]=eData.time_max[2][1]=90;eData.hide_st=1;eData.mode=1;
 eData.pin_password=321;eData.pin_day_count=7;eData.pin_enable=1;eData.pin_backup_password=456;
 eData.tried_time=0x12345678UL;eData.sig_count[29]=0x98765432UL;
 eData.stop_mark=0xac;eData.stop_value=1;eData.stop_inverse=0xfe;eData.stop_try_ticks=5799;eData.stop_pin_ticks=35999;
 for(i=0;i<248;i++)before[i]=AP_EEPROM_RAM_Read(i);
 for(i=0;i<217;i++)telemetry_rx_payload[i]=before[i];
 telemetry_rx_payload[1]=0;telemetry_rx_payload[2]=0;telemetry_rx_payload[3]=3;telemetry_rx_payload[4]=0xe7;
 assert(telemetry_apply_local_settings());assert(eData.time[0][0]==999);
 for(i=0;i<248;i++)if(i<1||i>4)assert(AP_EEPROM_RAM_Read(i)==before[i]);
 assert(eData.pin_password==321&&eData.pin_backup_password==456&&eData.pin_day_count==7);
 assert(eData.tried_time==0x12345678UL&&eData.sig_count[29]==0x98765432UL);
 assert(eData.stop_try_ticks==5799&&eData.stop_pin_ticks==35999);
 // 1000 is rejected against the actual native 999 limit, without changing data.
 for(i=0;i<217;i++)telemetry_rx_payload[i]=AP_EEPROM_RAM_Read(i);
 telemetry_rx_payload[4]=0xe8;assert(!telemetry_apply_local_settings());assert(eData.time[0][0]==999);
 puts("PASS: 248-byte native/golden mapping, each field and every byte; legacy EEPROM load+commit; UART G217+CRC; local settings preserve TRY/PIN/history/STOP");
 return 0;
}
'''
(out/'host.c').write_text(host)
cc=os.environ.get('CC','gcc')
exe=out/('host.exe' if os.name=='nt' else 'host')
subprocess.run([cc,'-D__SDCC','-DTEST_HOST','-std=c99','-Wall','-Wextra','-Werror',str(out/'host.c'),'-o',str(exe)],check=True)
subprocess.run([str(exe)],check=True)

report={'ok':True,'layout_bytes':248,'public_bytes':217,'native_endian':'little','persisted_wire_endian':'big',
        'fields_tested':len(fields),'extra_eeprom_image_ram':0,'simulator_tested':False,
        'input_sha256':{name:hashlib.sha256(contents.encode('utf-8')).hexdigest()
                        for name,contents in [('header.h',header),('library/Data_Flash.c',flash),('telemetry.c',uart)]}}
if not args.simulate and not os.environ.get('SDCC_PATH'):
    (out/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Host codec tests passed; use --simulate or SDCC_PATH for actual8051 simulation.')
    raise SystemExit(0)

# Exact same byte codec/native-field vectors compiled by SDCC for actual8051.
sim=common+vectors+r'''
volatile __xdata __at(0x07f0) uint8_t result;
void test_done(void) { __asm nop __endasm; }
void main(void) { result=vectors();test_done();while(1){} }
'''
(out/'sim.c').write_text(sim)
selected=os.environ.get('SDCC_PATH') or shutil.which('sdcc')
if not selected:raise SystemExit('SDCC not found; set SDCC_PATH to sdcc executable, bin directory, or installation root.')
sdcc=Path(selected)
if sdcc.is_dir():
    candidates=[sdcc/name for name in ('sdcc.exe','sdcc','bin/sdcc.exe','bin/sdcc')]
    sdcc=next((p for p in candidates if p.is_file()),None)
if sdcc is None or not sdcc.is_file():raise SystemExit('SDCC_PATH does not resolve to an SDCC executable.')
sdcc=sdcc.resolve()
s51=sdcc.with_name('s51.exe' if os.name=='nt' else 's51')
if not s51.is_file():
    selected=shutil.which('s51')
    if not selected:raise SystemExit('s51 simulator not found beside SDCC or on PATH.')
    s51=Path(selected)
os.environ['PATH']=str(sdcc.parent)+os.pathsep+os.environ['PATH']
subprocess.run([str(sdcc),'-mmcs51','--model-small','--std-sdcc11','--out-fmt-ihx','--iram-size','256','--xram-size','2048','sim.c'],cwd=out,check=True)
mapping=(out/'sim.map').read_text(encoding='utf-8')
m=re.search(r'^\s*C:\s+([0-9A-F]+)\s+_test_done\b',mapping,re.M)
if not m:m=re.search(r'^\s*([0-9A-F]{6,})\s+_test_done\b',mapping,re.M)
assert m,'test_done symbol not found'
address=int(m[1],16)
commands=f'break 0x{address:x}\nrun\ndump xram 0x7f0 0x7f0\nquit\n'
run=subprocess.run([str(s51),'-t','8052','-c','-','sim.ihx'],cwd=out,input=commands,text=True,capture_output=True,timeout=60,check=True)
(out/'sim.log').write_text(run.stdout+'\n'+run.stderr)
assert re.search(r'0x0*7f0\s+a5\b',run.stdout,re.I),run.stdout[-2000:]
report.update({'model':'small','simulator_tested':True,'simulator':'s51 8052','simulator_result':'0xA5','simulator_hex_sha256':hashlib.sha256((out/'sim.ihx').read_bytes()).hexdigest()})
(out/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
print('PASS: SDCC actual8051 simulation golden vectors result=0xA5')
