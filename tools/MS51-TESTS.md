# MS51 host and EEPROM compatibility tests

Place these Python files in the repository's `tools/` directory. They use the
checkout containing the scripts and `MS51_code/260502 add PIN` by default. No
machine-specific paths are embedded in the scripts.

Environment overrides:

- `CC`: host C compiler executable or wrapper; defaults to `gcc`.
- `MS51_SOURCE_DIR`: another MCU source directory, such as an isolated SDCC port.
- `MS51_REPO_DIR`: checkout supplying shared fixtures and `main/ms51_ntc.c`.
- `MS51_TEST_WORK`: scratch/output directory; defaults to
  `build/ms51-host-tests` in the selected checkout. Python and compiler temporary
  files also use this directory.
- `SDCC_PATH`: optional SDCC executable, `bin` directory, or installation root.
  When set, the EEPROM test also runs the actual 8051 simulator.

Run with Python 3:

```text
python tools/test_stop.py
python tools/test_history.py
python tools/test_mode_owner.py
python tools/test_trigger.py
python tools/test_countdown_telemetry.py
python tools/test_usage_renew.py
python tools/test_eeprom_codec.py
python tools/test_tm_fixed3.py
```

For the simulator, set `SDCC_PATH`, or put `sdcc` and `s51` on `PATH` and run:

```text
python tools/test_eeprom_codec.py --simulate
```

The EEPROM test compiles the real byte codec, EEPROM load/commit loops and UART
configuration code. It checks all 248 stored bytes, 120 typed fields, the public
217-byte big-endian packet and CRC, and protected history/TRY/PIN/STOP values
during local edits. The simulator compiles the same codec and typed-field golden
vectors for the 8051 small memory model. Output, source hashes and simulator
evidence are written under `eeprom-codec` in the scratch directory. These are
software tests; they do not flash or claim validation on physical hardware.

For MS51-specific startup and the exact linked HEX, run:

```text
python tools/test_ms51_xinit.py --build PATH_TO_SDCC_BUILD
python tools/audit_sdcc_stack.py PATH_TO_SDCC_BUILD/MS51-STOP.asm
```

The startup test interprets the assembled dual-DPTR instruction sequence using
an MS51 register model. The stack audit follows emitted foreground/ISR paths,
callbacks and switch jump tables. Neither claims on-board timing or measured
stack usage. The firmware build script runs the stack and timed-access audits
before creating its final `.hex` deliverable.

The renewal test retains the existing compact mock EEPROM fixture in
`tests/programmer/usage_renew_test.c`. Its mock read adapter verifies renewal
behavior; the separate EEPROM suite verifies actual storage byte order.

The one-time differential optimization checks remain in the migration work
directory with their frozen baseline fixtures; they are not part of this
integration set.
