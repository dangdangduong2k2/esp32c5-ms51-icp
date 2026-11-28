#!/usr/bin/env python3
"""Validate a fresh SDCC image, vector destinations and exact MS51 memory bounds."""
from pathlib import Path
import argparse, hashlib, json, re
def require(value,message):
    if not value: raise ValueError(message)
p=argparse.ArgumentParser()
p.add_argument('--build',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
hexfile=a.build/'MS51-STOP.ihx'
receipt=json.loads((a.build/'build-result.json').read_text(encoding='utf8'))
sha=hashlib.sha256(hexfile.read_bytes()).hexdigest()
require(receipt['compiler_exit_code']==0 and receipt['assembler_exit_code']==0,'Build did not succeed')
require(sha==receipt['ihx_sha256'],'Image changed since fresh successful build')
memory={};base=0;eof=False
for n,line in enumerate(hexfile.read_text().splitlines(),1):
    require(line.startswith(':'),f'HEX line{n}')
    b=bytes.fromhex(line[1:])
    require(len(b)>=5 and len(b)==b[0]+5 and sum(b)%256==0,f'HEX length/checksum line{n}')
    count,offset,kind=b[0],int.from_bytes(b[1:3],'big'),b[3]
    data=b[4:-1];require(not eof,'Trailing HEX records')
    if kind==0:
        for i,v in enumerate(data):
            address=base+offset+i
            require(address not in memory or memory[address]==v,'Conflicting HEX data')
            memory[address]=v
    elif kind==1:
        require(count==0,'Invalid EOF');eof=True
    elif kind in (2,4):
        require(count==2,'Invalid address record');base=int.from_bytes(data,'big')<<(4 if kind==2 else 16)
    else: raise ValueError(f'Unexpected HEX record type{kind}')
require(eof and memory,'Missing data/EOF')
require(min(memory)==0 and max(memory)<0x7F00,'Missing reset or image overlaps reserved EEPROM0x7F00')
image=bytearray([255])*(max(memory)+1)
for k,v in memory.items(): image[k]=v
mapping=(a.build/'MS51-STOP.map').read_text(encoding='latin1')
def symbol(name):
    m=re.search(r'^C:\s+([0-9A-F]+)\s+'+re.escape(name)+r'\b',mapping,re.M)
    require(m is not None,'Missing map symbol '+name)
    return int(m[1],16)
vectors={}
for name,offset,target in [('reset',0,'__sdcc_gsinit_startup'),('timer1',0x1B,'_Timer1_ISR'),('adc',0x5B,'_ADC_ISR'),('uart1',0x7B,'_telemetry_UART1_ISR')]:
    require(all(offset+i in memory for i in range(3)) and memory[offset]==2,'Missing LJMP vector '+name)
    dest=memory[offset+1]*256+memory[offset+2]
    require(dest in memory and dest==symbol(target),'Wrong vector target '+name)
    vectors[name]={'offset':offset,'destination':dest}
for marker in (b'stop_v\0',b'stopped\0',b'usage_v\0',b'usage_id\0'):
    require(marker in image,'Missing firmware marker '+repr(marker))
mem=(a.build/'MS51-STOP.mem').read_text()
log=(a.build/'build.log').read_text(encoding='utf8',errors='replace')
require(not re.search(r'(?im)(ASlink-Error|\*\*\* ERROR|^ERROR:|error \d+:)',log+mem),'Compile/link error')
asm=(a.build/'MS51-STOP.asm').read_text(encoding='latin1')
require('.optsdcc -mmcs51 --model-small' in asm,'Require audited SMALL memory model')
require(symbol('l_PSEG')==0,'Paged XRAM unsupported: PSEG must be empty')
require(re.search(r'__mcs51_genXINIT\s+ms51_crtxinit\b',mapping) is not None,'MS51-specific XINIT override not linked')
external=re.search(r'EXTERNAL RAM\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\d+)\s+(\d+)',mem,re.I)
require(external and int(external[2],16)<2048 and int(external[3])<=2048,'XRAM overflow')
stack=re.search(r'Stack starts at: 0x([0-9a-f]+).*with (\d+) bytes available',mem,re.I)
require(stack and int(stack[1],16)+int(stack[2])<=256 and int(stack[2])>=100,'Insufficient stack reservation')
result={'ok':True,'compiler':receipt['compiler'],'model':'small','hex':str(hexfile.resolve()),'sha256':sha,
 'covered_bytes':len(memory),'highest_code_address':max(memory),'reserved_eeprom_start':0x7F00,
 'code_spare':0x7F00-len(image),'xdata_bytes':int(external[3]),'xdata_spare':2048-int(external[2],16)-1,
 'stack_start':int(stack[1],16),'reserved_stack_bytes':int(stack[2]),'vectors':vectors,
 'paged_xram_bytes':0,'ms51_dual_dptr_xinit':True,'eeprom_untouched':True,'stop_markers_present':True,'hardware_tested':False}
a.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2))
