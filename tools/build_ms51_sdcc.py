#!/usr/bin/env python3
"""Build the full MS51 STOP firmware with the free SDCC toolchain.

An empty output directory is required, so a failed build cannot expose an old
HEX as a new firmware. No programmer, network service or board is contacted.
"""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess, sys

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--compiler',default=os.environ.get('SDCC_PATH','sdcc'))
p.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1]/'MS51_code/260502 add PIN')
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
source=a.source.resolve(); build=a.output.resolve()
if os.name=='nt' and build.drive.upper()!='D:':
    raise SystemExit('Use an output directory on D: (workspace storage preference).')
if build.exists() and any(build.iterdir()): raise SystemExit('Output must be empty: choose a fresh build directory.')
compiler=Path(shutil.which(a.compiler) or a.compiler).resolve()
assembler=compiler.with_name('sdas8051.exe' if os.name=='nt' else 'sdas8051')
if not compiler.is_file() or not assembler.is_file(): raise SystemExit('SDCC compiler/assembler not found.')
build.mkdir(parents=True,exist_ok=True)
temp=build/'tmp'; temp.mkdir()
env=os.environ.copy(); env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp),PATH=str(compiler.parent)+os.pathsep+env.get('PATH',''))
env.pop('PYTHONOPTIMIZE',None) # Assembly audit assertions must remain active.
version=subprocess.check_output([str(compiler),'--version'],env=env,text=True).splitlines()[0]
if '4.6.0 #16555' not in version:
    raise SystemExit('Use audited SDCC 4.6.0 #16555; another compiler needs a new runtime/stack audit.')
inputs={str(f.relative_to(source)).replace('\\','/'):hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(source.rglob('*')) if f.is_file() and f.suffix.lower() in ('.c','.h','.asm') and not any(x in f.parts for x in ('Objects','Listings'))}
def run(args,log):
    with (build/log).open('w',encoding='utf8') as stream:
        done=subprocess.run([str(v) for v in args],cwd=build,env=env,stdout=stream,stderr=subprocess.STDOUT)
    if done.returncode:
        print((build/log).read_text(),file=sys.stderr)
        raise SystemExit(f'Build failed ({done.returncode}); see {build/log}. No deliverable created.')
startup=build/'ms51_crtxinit.rel'
run([assembler,'-plosgff',startup,source/'ms51_crtxinit.asm'],'assemble.log')
args=[compiler,'-mmcs51','--model-small','--std-sdcc11','--opt-code-size','--peep-return',
      '--norestartseqatomics','--iram-size','256','--xram-loc','0','--xram-size','2048',
      '--code-loc','0','--code-size','32512','--stack-size','100','-DFOSC_160000',
      '-I'+str(source),'-I'+str(source/'library'),'-o',build/'MS51-STOP.ihx',source/'main.c',startup]
run(args,'build.log')
for rel,digest in inputs.items():
    if hashlib.sha256((source/rel).read_bytes()).hexdigest()!=digest:
        raise SystemExit('Source changed during build; rebuild from a frozen snapshot.')
receipt={'compiler':version,'compiler_exit_code':0,'assembler_exit_code':0,'source':str(source),
         'command':[str(v) for v in args],'inputs_sha256':inputs,
         'ihx_sha256':hashlib.sha256((build/'MS51-STOP.ihx').read_bytes()).hexdigest()}
(build/'build-result.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
validator=Path(__file__).with_name('validate_ms51_sdcc.py')
audit=Path(__file__).with_name('audit_ms51_sdcc_hardware.py')
stack_audit=Path(__file__).with_name('audit_sdcc_stack.py')
run([sys.executable,validator,'--build',build,'--output',build/'hex-validation.json'],'validation.log')
run([sys.executable,audit,build/'MS51-STOP.asm'],'hardware-audit.json')
run([sys.executable,stack_audit,build/'MS51-STOP.asm','--stack-size','100'],'stack-audit.json')
shutil.copyfile(build/'MS51-STOP.ihx',build/'MS51-STOP.hex')
print((build/'hex-validation.json').read_text())
print('Built and validated: '+str(build/'MS51-STOP.hex'))
