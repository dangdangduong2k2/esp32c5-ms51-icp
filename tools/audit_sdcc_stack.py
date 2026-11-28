#!/usr/bin/env python3
"""Bound stack use of the SDCC 4.6 small-model MS51 assembly.

Usage: python tools/audit_sdcc_stack.py BUILD/MS51-STOP.asm [--stack-size 100]
JSON goes to stdout; any unresolved call, stack mutation or unbalanced path
fails closed. Optional --output writes the same report to a file.
Requires the shipped small-model helpers and unchanged equal-priority IRQs.
This is static evidence, not a hardware stack watermark measurement.
"""
import argparse, hashlib, json, re
from pathlib import Path
from functools import lru_cache
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('assembly',type=Path)
parser.add_argument('--stack-size',type=int,default=100)
parser.add_argument('--output',type=Path)
args=parser.parse_args()
assert args.stack_size>0
asm=args.assembly.read_text(encoding='utf8')
parts=list(re.finditer(r';\s+function (\w+)\s*\n',asm))
funcs={}
for n,m in enumerate(parts):
    name='_'+m[1]; raw=asm[m.end():parts[n+1].start() if n+1<len(parts) else len(asm)]
    labels={}; ins=[]
    for line in raw.splitlines():
        line=line.split(';')[0].strip()
        if not line:continue
        if re.match(r'^[\w$]+:{1,2}$',line):labels[line.rstrip(':')]=len(ins)
        elif not line.startswith('.') and re.match(r'^[a-z]+\s|^(ret|reti)$',line):
            a=line.split(None,1); ins.append((a[0],a[1].strip() if len(a)>1 else ''))
    dbtargets=set(re.findall(r'\.db\s+(\d+\$)',raw))
    funcs[name]=(ins,labels,dbtargets)
external={'__divuint':0,'__moduint':0,'__divulong':0,'__modulong':0,'__mulint':1,'__mullong':0,'__modsint':2,'__divsint':2,'_memset':2,'__gptrput':0,'__sdcc_call_dptr':0}
callers={}; reports={}; active=set()
@lru_cache(None)
def analyze(name):
    if name in external:return external[name], [name]
    if name not in funcs:raise AssertionError('unrecognized external '+name)
    if name in active:raise AssertionError('recursive call '+name)
    active.add(name)
    ins,labels,dbtargets=funcs[name]; work=[(labels[name],0)]; seen=set(); heights={}; peak=0; peakpath=[name]
    while work:
        idx,sp=work.pop()
        if (idx,sp) in seen:continue
        assert -1<sp<args.stack_size,(name,idx,sp)
        seen.add((idx,sp)); heights.setdefault(idx,set()).add(sp)
        if idx>=len(ins):continue
        op,arg=ins[idx]; nextsp=sp; succ=[idx+1]; localpeak=sp; path=[name]
        if op=='push':nextsp+=1;localpeak=nextsp
        elif op=='pop':nextsp-=1;assert nextsp>=0,(name,idx,'negative stack')
        elif op in ('lcall','acall'):
            if arg in labels:
                # SDCC function-pointer trampoline: PUSH targetlow/high; RET.
                j=labels[arg]; block=ins[j:j+5]
                assert [x[0] for x in block[:2]]==['push','push'],(name,arg,block)
                assert any(x[0]=='ret' for x in block),(name,arg,block)
                assert name.startswith('_TM1650_') or name=='_readBtn',(name,arg)
                localpeak=sp+4 # 2 call PC + 2 indirect-target bytes; audited callbacks are leaves.
                path=[name,'indirect-leaf-callback']
            else:
                child,cp=analyze(arg);localpeak=sp+2+child;path=[name]+cp
                callers.setdefault(arg,set()).add(name)
        elif op in ('ljmp','ajmp','sjmp'):
            if arg in labels:succ=[labels[arg]]
            elif arg=='.':succ=[]
            else:
                child,cp=analyze(arg);localpeak=sp+child;path=[name]+cp;succ=[]
                callers.setdefault(arg,set()).add(name)
        elif op in ('ret','reti'):
            assert sp==0 or (name=='_readBtn' and sp==2),(name,idx,'unbalanced return',sp)
            succ=[]
        elif op=='jmp' and arg=='@a+dptr':
            targets=set(dbtargets)
            j=idx+1
            while j<len(ins) and ins[j][0] in ('ljmp','sjmp','ajmp'):targets.add(ins[j][1]);j+=1
            assert targets,(name,idx,'unresolved computedjump')
            succ=[labels[t] for t in targets]
        elif op.startswith('j') or op in ('cjne','djnz'):
            target=arg.split(',')[-1].strip();assert target in labels,(name,idx,op,target)
            succ.append(labels[target])
        assert not (re.match(r'(sp|_sp)\s*,',arg,re.I) and op not in ('push','pop')),(name,idx,'explicit SP change',op,arg)
        if localpeak>peak:peak=localpeak;peakpath=path
        for nxt in succ:work.append((nxt,nextsp))
    active.remove(name); reports[name]={'peak':peak,'path':peakpath,'reachable_instructions':len(heights),'multiple_heights':[i for i,h in heights.items() if len(h)>1]}
    return peak,peakpath
# Validate all targets of the only two production callback tables are leaves.
callback_names=('_TM1_set_SCL','_TM1_set_SDA','_TM1_read_SDA','_TM2_set_SCL','_TM2_set_SDA','_TM2_read_SDA','_readButtonState')
for callback in callback_names:
    assert analyze(callback)[0]==0,('callback no longer stack-free',callback)
assert not re.search(r'^\s*(?:mov|anl|orl|xrl|inc|dec)\s+_(?:IP|IPH|EIP|EIPH|EIP1|EIPH1)\s*[,\n]',asm,re.M),'Interrupt priority write needs a nesting audit'
foreground,path=analyze('_main')
isrs={n:analyze(n)[0]+2 for n in ('_Timer1_ISR','_ADC_ISR','_telemetry_UART1_ISR')}
# Default equal priority means no ISR nesting; audited no IP/EIP writes.
result={'foreground_bytes':foreground,'foreground_path':path,'isr_bytes_including_hardware_pc':isrs,'worst_total_bytes':foreground+max(isrs.values()),'allocated_stack_bytes':args.stack_size,'headroom_bytes':args.stack_size-foreground-max(isrs.values()),'reachable_functions':len(reports),'external_helpers_conservative_max':external,'functions':reports,'limitations':['Static control-flow bound; no hardware stack watermark measured.','Indirect callbacks audited leaves: TM1/TM2 GPIO and readButtonState.','Default equal interrupt priorities required; priority changes require re-audit.']}
assert result['headroom_bytes']>=0
result['assembly_sha256']=hashlib.sha256(args.assembly.read_bytes()).hexdigest()
report=json.dumps(result,indent=2)+'\n'
if args.output:
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(report,encoding='utf8')
print(report,end='')
