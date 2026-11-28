"""Audit actual SDCC assembly for MS51 protected writes and ISR hazards.

Run after every compiler/model change. This is static evidence, not a timing
measurement on the real 1T MS51 or a substitute for an on-board test.
"""
from pathlib import Path
import json
import re
import sys

assembly = Path(sys.argv[1])
source = assembly.read_text()
instructions = [
    (i + 1, line.strip())
    for i, line in enumerate(source.splitlines())
    if line.startswith("\t") and not line.lstrip().startswith((".", ";"))
]

protected = []
for index, (line, instruction) in enumerate(instructions):
    if re.fullmatch(r"mov\s+_TA,#0xaa", instruction):
        sequence = [text for _, text in instructions[index:index + 3]]
        assert re.fullmatch(r"mov\s+_TA,#0x55", sequence[1]), (line, sequence)
        assert re.fullmatch(
            r"(?:mov|orl|anl)\s+_(?:CHPCON|IAPTRG|IAPUEN|WDCON|RCTRIM0|RCTRIM1),[^,]+",
            sequence[2],
        ), ("Intervening instruction in TA window", line, sequence)
        protected.append({"line": line, "instructions": sequence})
assert len(protected) >= 20, "Missing protected-write code"

def function(name):
    match = re.search(r"^_" + re.escape(name) + r":$", source, re.M)
    assert match, name
    following = re.search(r"^_[A-Za-z]\w*:$", source[match.end():], re.M)
    return source[match.end():match.end() + following.start()] if following else source[match.end():]

for name in ("Timer1_ISR", "ADC_ISR"):
    body = function(name)
    assert not re.search(r"^\s*(?:lcall|acall)\b", body, re.M), (name, "ISR calls nonreentrant helper")
    assert re.search(r"^\s*reti\s*$", body, re.M), name
timer = function("Timer1_ISR")
assert re.search(r"mov\s+_TH1,#0xbf", timer)
assert re.search(r"mov\s+_TL1,#0x28", timer)

millis = function("millis")
assert re.search(r"clr\s+_EA", millis)
assert re.search(r"mov\s+_EA,c", millis)
assert millis.index("clr\t_EA") < millis.index("_millis_second") < millis.index("mov\t_EA,c")

delay = function("delay_timer0_ticks")
assert re.search(r"jnb\s+_TF0,", delay)
assert re.search(r"orl\s+_CKCON,#0x08", delay)
assert not re.search(r"\b_(?:TH1|TL1|T3CON|RH3|RL3)\b", delay)
for register in ("RCTRIM0", "RCTRIM1"):
    writes = [s for s in protected if "_" + register + "," in s["instructions"][2]]
    assert len(writes) == 1, (register, writes)
    assert re.fullmatch(r"mov\s+_" + register + r",(?:r[0-7]|_[A-Za-z]\w*)", writes[0]["instructions"][2])

print(json.dumps({
    "assembly": str(assembly),
    "protected_sequences": len(protected),
    "ta_writes_have_no_intervening_instructions": True,
    "hirc_direct_register_writes": True,
    "timer1_reload": "0xBF28 / 16600 clocks at 16.6 MHz",
    "timer1_adc_no_helper_calls": True,
    "millis_atomic": True,
    "delay_timer0_only": True,
    "hardware_timing_measured": False,
    "sequences": protected,
}, indent=2))
