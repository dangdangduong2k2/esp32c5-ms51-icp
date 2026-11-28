"""Check the production MS51 XINIT routine and optionally its linked firmware.

Assembles MCU/ms51_crtxinit.asm and executes the actual resulting 8051 opcodes
under a small, explicit MS51 AUXR1.DPS/dual-DPTR model. Unknown instructions fail
closed. This models documented behavior; it does not test real silicon, power-on
state, oscillator timing, reset flags with hardware side effects, or electrical
conditions. A successful result never replaces a physical-board smoke test.

Environment: SDCC_PATH selects the SDCC executable, bin directory or installation
root (default: sdcc on PATH).
Shared ms51_test_support resolves the repository MCU source and scratch location;
MS51_SOURCE_DIR and MS51_TEST_WORK may override these for isolated builds.
Run with --build PATH to verify that PATH/MS51-STOP.ihx contains exactly this
startup routine relocated to the addresses in PATH/MS51-STOP.map.
"""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil, subprocess
from ms51_test_support import MCU, WORK

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--build', type=Path, help='SDCC output directory containing MS51-STOP.ihx and .map')
args = parser.parse_args()
out = WORK / 'xinit-tests'
out.mkdir(parents=True, exist_ok=True)
compiler_name = os.environ.get('SDCC_PATH', 'sdcc')
compiler = Path(shutil.which(compiler_name) or compiler_name).resolve()
if compiler.is_dir():
    executable = 'sdcc.exe' if os.name == 'nt' else 'sdcc'
    compiler = compiler / executable if (compiler / executable).is_file() else compiler / 'bin' / executable
assembler = compiler.with_name('sdas8051.exe' if os.name == 'nt' else 'sdas8051')
if not compiler.is_file() or not assembler.is_file():
    raise SystemExit('SDCC compiler/assembler not found: set SDCC_PATH to the SDCC executable.')
startup_source = MCU / 'ms51_crtxinit.asm'
production = startup_source.read_text(encoding='utf-8')

def assemble(length, source, destination):
    text = re.sub(r'^\s*\.area.*$', '', production, flags=re.M)
    text = (f'l_XINIT = {length}\ns_XINIT = {source}\ns_XISEG = {destination}\n'
            '.area TEST (ABS,CODE)\n.org 0\n') + text
    path = out / 'xinit-case.asm'
    path.write_text(text)
    result = subprocess.run([str(assembler), '-plos', str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    binary = bytearray()
    for line in path.with_suffix('.lst').read_text().splitlines():
        match = re.match(r'^\s*([0-9A-Fa-f]{6})\s+((?:[0-9A-Fa-f]{2} ){1,})\s+\[', line)
        if match:
            address = int(match[1], 16)
            values = bytes.fromhex(match[2])
            assert address == len(binary), (address, len(binary), line)
            binary.extend(values)
    assert binary and len(binary) < 64, len(binary)
    return bytes(binary)

def execute(binary, length, source, destination, initial_aux):
    ram = bytearray([0xa5] * 65536)
    expected = bytearray(ram)
    rom = bytearray(65536)
    pattern = bytes(((i * 73 + 19) ^ (i >> 8)) & 255 for i in range(length))
    rom[source:source+length] = pattern
    expected[destination:destination+length] = pattern
    registers = [0] * 8
    pointers = [0x1234, 0x5678]
    direct = {0xa2: initial_aux}
    pc = acc = steps = writes = 0
    while pc < len(binary):
        assert steps < 25000, 'loop does not terminate'
        steps += 1
        opcode = binary[pc]; pc += 1
        if opcode in (0x79, 0x7a):
            registers[opcode - 0x78] = binary[pc]; pc += 1
        elif opcode == 0xe9:
            acc = registers[1]
        elif opcode == 0x44:
            acc |= binary[pc]; pc += 1
        elif opcode == 0x60:
            offset = binary[pc]; pc += 1
            if acc == 0: pc += offset if offset < 128 else offset - 256
        elif opcode in (0x43, 0x53):
            address, value = binary[pc:pc+2]; pc += 2
            assert address == 0xa2
            direct[address] = direct[address] | value if opcode == 0x43 else direct[address] & value
        elif opcode == 0x90:
            pointers[direct[0xa2] & 1] = (binary[pc] << 8) | binary[pc+1]; pc += 2
        elif opcode == 0xe4:
            acc = 0
        elif opcode in (0x05, 0x15):
            address = binary[pc]; pc += 1
            assert address == 0xa2
            direct[address] = (direct[address] + (1 if opcode == 0x05 else -1)) & 255
        elif opcode == 0x93:
            assert direct[0xa2] & 1 == 1, 'read uses code DPTR1'
            acc = rom[(pointers[1] + acc) & 65535]
        elif opcode == 0xa3:
            index = direct[0xa2] & 1
            pointers[index] = (pointers[index] + 1) & 65535
        elif opcode == 0xf0:
            assert direct[0xa2] & 1 == 0, 'write uses XRAM DPTR0'
            ram[pointers[0]] = acc; writes += 1
        elif opcode in (0xd9, 0xda):
            register = opcode - 0xd8
            offset = binary[pc]; pc += 1
            registers[register] = (registers[register] - 1) & 255
            if registers[register]: pc += offset if offset < 128 else offset - 256
        else:
            raise AssertionError(f'Unsupported opcode {opcode:02x} at {pc-1:04x}')
    assert pc == len(binary)
    assert writes == length, (writes, length)
    assert ram == expected, (length, source, destination)
    assert direct[0xa2] == initial_aux, 'DPS0 and all other AUXR1 bits preserved'
    if length:
        assert pointers == [destination + length, source + length]
    return steps

cases = 0
maximum_steps = 0
for length in (0, 1, 2, 254, 255, 256, 257, 511, 512, 513, 1024, 2048):
    for source in (0x6000, 0x60ff):
        for destination in (0, 0xff, 0x100, 0x67d):
            if destination + length > 2048:
                continue
            binary = assemble(length, source, destination)
            for initial_aux in (0, 0x40, 0x80, 0xe0, 0xfe):
                maximum_steps = max(maximum_steps, execute(binary, length, source, destination, initial_aux))
                cases += 1
report = {'passed': True, 'cases': cases, 'routine_bytes': len(binary), 'maximum_steps': maximum_steps,
          'coverage': 'actual assembled opcodes; length0/1/255/256/257 and larger; XRAM page crossings; AUXR1 reset flags; exact write boundaries'}
if args.build:
    build = args.build.resolve()
    map_text = (build / 'MS51-STOP.map').read_text()
    def symbol(name):
        match = re.search(r'^C:[ \t]+([0-9A-Fa-f]+)[ \t]+' + re.escape(name) + r'(?:[ \t]+\S+)?[ \t]*$', map_text, re.M)
        assert match, name
        return int(match[1], 16)
    linked = {}
    upper = 0
    for line in (build / 'MS51-STOP.ihx').read_text().splitlines():
        record = bytes.fromhex(line[1:])
        assert sum(record) & 255 == 0
        count, hi, lo, kind = record[:4]
        payload = record[4:4+count]
        if kind == 0:
            for offset, byte in enumerate(payload): linked[upper + (hi<<8) + lo + offset] = byte
        elif kind == 4:
            upper = int.from_bytes(payload, 'big') << 16
        elif kind == 1:
            break
        else:
            raise AssertionError(f'Unsupported IHEX record {kind}')
    length, source, destination, start = [symbol(s) for s in ('l_XINIT','s_XINIT','s_XISEG','__mcs51_genXINIT')]
    expected_code = assemble(length, source, destination)
    actual_code = bytes(linked[start+i] for i in range(len(expected_code)))
    assert actual_code == expected_code, ('Final HEX does not use verified startup', actual_code.hex(), expected_code.hex())
    execute(actual_code, length, source, destination, 0)
    report['linked_hex'] = str(build / 'MS51-STOP.ihx')
    report['linked_ihx_sha256'] = hashlib.sha256((build / 'MS51-STOP.ihx').read_bytes()).hexdigest()
    report['linked_symbols'] = {'length':length,'source':source,'destination':destination,'startup':start}
report['startup_source'] = str(startup_source)
report['startup_source_sha256'] = hashlib.sha256(startup_source.read_bytes()).hexdigest()
report['limitation'] = 'Documented instruction-model simulation and linked-code check; not physical-board validation.'
(out / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report))
