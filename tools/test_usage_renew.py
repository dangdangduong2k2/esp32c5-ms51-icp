#!/usr/bin/env python3
"""Run existing renewal scenarios against a selected isolated MCU source tree."""
from pathlib import Path
import os, subprocess, tempfile

from ms51_test_support import ROOT as root, MCU as mcu
source=(root/'tests/programmer/usage_renew_test.c').read_text()
# The existing test deliberately uses a small mock EEPROM struct. Its adapter
# reads native mock bytes; real canonical 248-byte storage has a separate suite.
source=source.replace('#include "../../MS51_code/260502 add PIN/usage_renew.c"',
    'static uint8_t AP_EEPROM_RAM_Read(uint16_t i) {return ((const uint8_t*)&eData)[i];}\n'
    '#include "'+(mcu/'usage_renew.c').as_posix()+'"')
with tempfile.TemporaryDirectory(prefix='ms51-renew-',dir=os.environ.get('MS51_TEST_WORK')) as directory:
    p=Path(directory);(p/'test.c').write_text(source)
    binary=p/('test.exe' if os.name=='nt' else 'test')
    subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
