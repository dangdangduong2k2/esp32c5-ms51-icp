# STOP/START and automatic temperature settings

## Behavior

- The Overview button is STOP while running, START after a confirmed stop. Settings keeps its existing Save action.
- STOP disables all three relays and both TM1650 displays. It takes priority over temperature overrides and local controls.
- STOP freezes operational countdowns (OP, CL, ST, CF and SIG delays), elapsed/history accumulation, TRY usage, and primary/backup PIN period accounting. UART, telemetry, ADC sampling, the system clock and watchdog remain active so the controller can receive START.
- START restarts the currently selected operating cycle. TRY and PIN usage resume from their saved remainder; START neither renews usage nor bypasses a protection lock. Repeated START does not restart an already running cycle.
- STOP and the partial TRY/PIN ticks survive an ordinary reboot. The private EEPROM structure is 248 bytes; the public 217-byte settings payload is unchanged. Acknowledgment follows EEPROM readback. Power interruption during an EEPROM erase/write has not been validated on hardware.
- Temperature thresholds, enable switches and the 10k/20k selection automatically apply after 700 ms without editing. A held arrow, incomplete input, unchanged value, departed screen or disconnected session does not submit an abandoned draft. Writes are serialized and verified by readback; an older response cannot overwrite a newer edit.

## Protocol and compatibility

- UART command `0x5A`: one byte, `1` STOP or `0` START, existing CRC/sequence response framing.
- MS51 telemetry: `stop_v=1`, `stopped=0|1`.
- C5 status: `stop_write_supported=true`.
- HTTP/BLE/cloud command: `POST /api/stop` with exactly `{"stopped":true}` or `{"stopped":false}`.
- The app requires fresh MCU capability/state, transport support, acknowledgment and matching readback. It does not simulate successful STOP on older firmware or automatically resend an uncertain command.
- Online operation also requires the updated server allowlist. Existing owner checks and update-busy restrictions remain in force.

## Build and deployment status — 2026-11-28

Android version: **3.7.19 (75)**, package `vn.duong.ms51connect`, original signing identity.

The MS51 changes are source-only until a full licensed Keil C51 toolchain is restored. The available µVision interface is not a compiler. Existing HEX files, including MS51 3.7.6 and the embedded fallback firmware in C5, **do not contain STOP or the newer history fix**. Do not relabel them or use them to claim STOP is ready on a board.

C5 transport builds use separate standard and IO1 source snapshots, 4 MB DIO flash configuration, and automatic MS51 programming disabled. A C5-only update is insufficient to enable STOP. Standard pins remain DAT1/CLK0/RS3 with NTC10k5/20k6/50k4; the separately requested IO1 test uses DAT2/CLK3/RS4 and only NTC10k1.

No board has been flashed for this change. The server route has not been deployed; current SSH authentication is unavailable. Final C51 code size, linked firmware and real-board operation remain unverified.

## Verification entry points

- `tools/test_stop.py`: production MCU logic, UART parser, STOP priority, counters frozen over 10,000 simulated ticks, protection remainder restore, START without catch-up, history, EEPROM failure handling and protection gates.
- `tools/test_stop_api.py`: C5 HTTP/UART implementation, strict body, stale/absent capability, framing/CRC/sequence, lost ACK and operation serialization.
- `tests/ble/policy_test.c`: BLE route policy and error propagation.
- `server/test_managed.py`: authenticated device RPC, update-busy guard and invalid STOP payloads alongside managed-update regressions.
- Android instrumentation mode `stop-autosave`: Activity/executor/fake-device integration for autosave and STOP/START; `managed`, `ble`, and native UI preview regression modes.

Host tests and Android fake-device tests are not proof of physical relay/display behavior. Generated packages and verification logs are stored under `D:/Codex/Documents/2026-11-28/app-stop/outputs`.

Separate existing issue recorded during review: renewal verification in `usage_renew.c` compares the saved bytes with `eData` after `AP_EEPROM_Commit()` has reloaded that object. Its existing host mock does not model that reload. This pre-existing renewal failure-detection limitation is outside this change; the new STOP path checks the requested state and expected live counter fractions explicitly.
