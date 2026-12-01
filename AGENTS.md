# ORION Project Instructions

## Project summary

ORION is an ESP32 DevKit V1 rover project for Shaastra 2027 CAC. Firmware uses PlatformIO with the Arduino framework. A Python/Tkinter controller sends UDP commands to the ESP32 access point. The firmware currently has Wi-Fi command handling, startup lockout, a stale-command failsafe, motor-control code, and telemetry. Excavation and reset are currently logged only; no servo-control module is present.

The provided hardware pin plan is **proposed and not verified by a wiring check**. `include/pins.h` leaves all GPIO macros at `-1` and keeps `PIN_PLAN_VERIFIED` at `0`. The motor module prints a warning at boot and every 5 seconds and keeps motor outputs disabled while the flag is `0`. Do not populate pins or set the flag to `1` until the human wiring check is complete. Motor and battery electrical ratings, BEC capacity, and fuse rating remain TBD.

The requested motor PWM settings are 5,000 Hz and 8-bit. `LEFT_INVERT` and `RIGHT_INVERT` are editable direction settings. These values still require review and hardware verification before motor operation.

## Folder map

- `include/config.h` — firmware timing, drive, PWM, network, and other editable settings.
- `include/pins.h` — unset motor/servo GPIO macros (`-1`) and the wiring verification flag.
- `src/` — firmware modules. `main.cpp` coordinates Wi-Fi, safety, motor updates, and telemetry.
- `lib/` — project-specific PlatformIO libraries, if added later.
- `test/` — PlatformIO tests; project-specific tests are not present yet.
- `orion controller/` — laptop controller, its `orion_settings.json`, and runtime `logs/` folder.
- `docs/EXTENDING.md` — guide for adding commands, keys, modules, and settings.
- `.pio/` — generated PlatformIO build output; do not treat it as source.

## Command table

| Controller input | UDP command | Current firmware meaning |
| --- | --- | --- |
| Up arrow | `CMD:FWD` | Forward drive request |
| Down arrow | `CMD:REV` | Reverse drive request |
| Left arrow | `CMD:LEFT` | Left turn request |
| Right arrow | `CMD:RIGHT` | Right turn request |
| E | `CMD:EXCAVATE` | Logged action; excavation hardware is not integrated |
| R | `CMD:RESET` | Logged action; servo reset is not integrated |
| Controller startup / drive-key release / quit | `CMD:STOP` | Stop request |

Do not rename these command strings or the existing `OrionCommand` enum values. The controller key map is in `orion controller/orion_settings.json`.

## Settings and hardware facts

- Firmware settings belong in `include/config.h`; verified motor GPIO assignments belong in `include/pins.h`.
- Laptop settings belong in `orion controller/orion_settings.json`. F5 reloads them while the app is running.
- Virtual energy logger numbers are placeholders for a display model only. They are not measured rover data or confirmed battery/motor specifications.
- The actual hardware reference describes one L298N board and three motors in parallel per track as the current plan. A second board is only a possibility and must not be coded in without approval.
- The proposed servo signals and motor pin plan have not been verified by a wiring check and are unset in firmware. Servos must use the external 6 V BEC; never power them from an ESP32 GPIO. Do not power the ESP32 from the L298N 5 V pin.
- The COTS DC energy logger is a physical competition requirement and must remain connected and visible during the demonstration. The virtual logger cannot replace it.

## Hard rules

1. Never invent GPIO numbers, wiring, motor voltage/current, battery type/voltage, BEC rating, or fuse rating. Any unprovided pin values stay `-1` / TBD.
2. A module with unset pins must print its required `pins TBD -> disabled` message and safely do nothing. When `PIN_PLAN_VERIFIED` is `0`, print `WARNING: pin plan not verified` at boot and every 5 seconds, and keep motor outputs disabled.
3. Motors obey **only** `safetyDriveCommand()`. Never pass raw UDP commands directly to motor outputs.
4. Do not add `delay()` to the control loop or modules. Use `millis()` timing.
5. Preserve the 3,000 ms startup lockout and 500 ms stale-command failsafe. A software stop does not replace the latching hardware E-STOP.
6. Servo power comes from the external 6 V BEC, never an ESP32 pin. Clamp servo angles. Keep the servo signal and power paths separate.
7. Keep one module per file and edit only files needed for the current task. Use clear comments suitable for a mechanical-engineering student.
8. Put human-adjustable firmware values in `config.h` or `pins.h`; put laptop settings in `orion_settings.json`. Document units and valid ranges. Mark simulation presets clearly as placeholders.
9. Never present simulated energy values as real measurements. Preserve the visible `SIMULATED (preset model, not a measurement)` warning in the UI and log.
10. Do not claim lockout, normal-drive, or failsafe hardware tests have passed unless the human has performed them and reported results.
11. Codex may run `pio run` to build firmware, but must **never upload firmware to hardware**. Do not execute motor or servo commands on physical hardware without explicit human authorization.

## Required sign-off before safety-sensitive edits

Before editing `src/safety_system.*`, `src/motor_control.*`, `include/pins.h`, motor-driver configuration, servo control, E-STOP, lockout, or failsafe behavior:

- Explain the proposed change and the exact files involved.
- Describe the hardware and software consequences.
- Wait for explicit human sign-off before editing.
- Leave unverified pins and electrical specifications as TBD.

## Build

From the ORION project root, run:

```powershell
pio run
```

This is a build only. Do not upload to the rover from Codex.
