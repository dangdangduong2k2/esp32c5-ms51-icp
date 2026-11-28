#!/usr/bin/env python3
"""Compare production fixed-three-digit display writes and legacy behavior.

Uses ms51_test_support paths: MS51_SOURCE_DIR and MS51_TEST_WORK overrides.
CC is a host C compiler executable/wrapper (default gcc); no MCU is contacted.
"""
import hashlib, json, os, re, subprocess
from ms51_test_support import MCU, WORK
src=MCU/'library/TM1650_multi.c'
text=src.read_text()
def extract(name):
    m=re.search(r'void\s+'+name+r'\s*\(',text);assert m,name
    b=text.index('{',m.start());n=1;i=b+1
    while n:
        n+=(text[i]=='{')-(text[i]=='}');i+=1
    return text[m.start():i]
code=r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define xdata
#define TM1650_DP_ON 1u
typedef struct { uint8_t init,cfg,cfg_new,DIG,first_address; } TM1650_INFO_t;
typedef struct { void (*set_SCL)(uint8_t);void (*set_SDA)(uint8_t);uint8_t (*read_SDA)(void);TM1650_INFO_t info;uint8_t dt_read,dt_write[4],dt_write_new[4]; } TM1650_class;
static unsigned stopped,ack,trace_len;
static uint8_t trace[128];
#define controller_stopped stopped
static void event(uint8_t v){assert(trace_len<sizeof(trace));trace[trace_len++]=v;}
static void TM1650_start(TM1650_class *tm){(void)tm;event(0xFA);}
static void TM1650_stop(TM1650_class *tm){(void)tm;event(0xFB);}
static uint8_t TM1650_write_byte(TM1650_class *tm,uint8_t v){(void)tm;event(v);return ack;}
void TM1650_config(TM1650_class *tm);
"""
code+='\n'.join(extract(f) for f in ('TM1650_write','TM1650_config','TM1650_write3','TM1650_write3_fixed'))
code+=r"""
static void reference(TM1650_class *tm,uint8_t a,uint8_t b,uint8_t c,unsigned fixed){
    uint8_t digits[3]={a,b,c};unsigned i;
    for(i=0;i<3;i++)if(fixed)tm->dt_write[i]=digits[i];else tm->dt_write_new[i]=digits[i];
    if(fixed){tm->info.cfg|=TM1650_DP_ON;TM1650_config(tm);TM1650_write(tm);}
}
int main(void){
    unsigned n,fixed;uint32_t rng=0x12345678;TM1650_class init,a,b;uint8_t expected[128];unsigned len;
    for(n=0;n<32768;n++){
        rng=rng*1664525u+1013904223u;memset(&init,0,sizeof init);
        memset(init.dt_write,0xA5,sizeof init.dt_write);memset(init.dt_write_new,0x5A,sizeof init.dt_write_new);
        init.info.DIG=3;init.info.first_address=0x6c;init.info.cfg=rng>>24;init.info.cfg_new=rng>>16;
        stopped=(n>>1)&1;ack=n&1;
        for(fixed=0;fixed<2;fixed++){
            a=b=init;trace_len=0;reference(&a,rng,rng>>8,rng>>16,fixed);len=trace_len;memcpy(expected,trace,len);
            trace_len=0;if(fixed)TM1650_write3_fixed(&b,rng,rng>>8,rng>>16);else TM1650_write3(&b,rng,rng>>8,rng>>16);
            assert(memcmp(&a,&b,sizeof a)==0);assert(len==trace_len);assert(memcmp(expected,trace,len)==0);
            assert(b.dt_write[3]==0xA5 && b.dt_write_new[3]==0x5A);
            if(fixed && stopped){assert((b.info.cfg&1)==0);assert((b.info.cfg_new&1)==0);}
            if(!fixed){assert(b.info.cfg==init.info.cfg && b.info.cfg_new==init.info.cfg_new);assert(trace_len==0);}
        }
    }
    puts("PASS: 65536 actual fixed3/legacy-equivalent cases; STOP gate, ACK, GPIO-byte trace, untouched fourth digit");return 0;
}
"""
out=WORK/'tm-fixed3';out.mkdir(parents=True,exist_ok=True)
(out/'test.c').write_text(code,encoding='utf8')
exe=out/('test.exe' if os.name=='nt' else 'test')
cc=os.environ.get('CC','gcc')
subprocess.run([cc,'-std=c11','-O2','-Wall','-Wextra','-Werror',str(out/'test.c'),'-o',str(exe)],check=True)
r=subprocess.run([str(exe)],check=True,text=True,capture_output=True)
print(r.stdout.strip())
(out/'validation.json').write_text(json.dumps({
    'passed':True,'cases':65536,'stdout':r.stdout.strip(),'actual_source':str(src),
    'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),
    'limitations':'Host GPIO mocks; no timing or physical board measurement.'
},indent=2)+'\n',encoding='utf8')
