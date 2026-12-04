# ORION Project Instructions

## Project summary

ORION is an ESP32 DevKit V1 rover project for Shaastra 2027 CAC. Firmware uses PlatformIO with the Arduino framework. A Python/Tkinter controller sends UDP commands to the ESP32 access point. The firmware currently has Wi-Fi command handling, startup lockout, a stale-command failsafe, track motor-control code, and telemetry. Excavation and reset are currently logged only; paired arm motor control is not integrated yet.

The provided two-board hardware pin plan is **proposed and not verified by a wiring check**. Its assigned GPIOs are recorded in `include/pins.h`, optional limit-switch pins remain `-1`, and `PIN_PLAN_VERIFIED` stays `0`. The shared pin guard validates the plan and prints a warning at boot and every 5 seconds; all actuator outputs remain disabled while the flag is `0`. Motor voltage, stall current, battery details, and fuse rating remain TBD.

The requested motor PWM settings are 5,000 Hz and 8-bit. `LEFT_INVERT`, `RIGHT_INVERT`, `EXC_MOTOR_A_INVERT`, and `EXC_MOTOR_B_INVERT` are editable direction settings. These values still require review and hardware verification before motor operation.

## Folder map

- `include/config.h` — firmware timing, drive, PWM, network, and other editable settings.
- `include/pins.h` — proposed GPIO assignments for track and arm motors, optional unset limit switches, and the wiring verification flag.
- `include/pin_guard.h`, `src/pin_guard.cpp` — shared GPIO validation, pin-plan warnings, and actuator output gate.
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
| E | `CMD:EXCAVATE` | Logged action; paired arm motor control is not integrated |
| R | `CMD:RESET` | Logged action; reset behavior is not integrated |
| Controller startup / drive-key release / quit | `CMD:STOP` | Stop request |

Do not rename these command strings or the existing `OrionCommand` enum values. The controller key map is in `orion controller/orion_settings.json`.

## Settings and hardware facts

- Firmware settings belong in `include/config.h`; proposed motor GPIO assignments belong in `include/pins.h` and remain unverified until the human wiring check.
- Laptop settings belong in `orion controller/orion_settings.json`. F5 reloads them while the app is running.
- The laptop virtual energy logger is a simulated preset model only; it is not measured rover data or a substitute for hardware telemetry.
- The supplied hardware reference describes two L298N boards: board 1 drives both tracks (three motors in parallel per channel), while board 2 drives two arm motors together. There is no separate bucket motor.
- Pin assignments are proposed and unverified. The shared pin guard blocks output setup while `PIN_PLAN_VERIFIED` is `0`. Do not power the ESP32 from an L298N 5 V pin.
- There is no physical DC energy logger in the system; the laptop logger remains simulated only.

## Hard rules

1. Never invent GPIO numbers, wiring, motor voltage/current, battery type/voltage, or fuse rating. Any unprovided pin values stay `-1` / TBD.
2. Actuator modules must use the shared pin guard. Unset required pins print `motor_control: pins TBD -> disabled`; when `PIN_PLAN_VERIFIED` is `0`, print `WARNING: pin plan not verified, outputs disabled` at boot and every 5 seconds. No output pin may be configured while the flag is `0` or pin validation fails.
3. Motors obey **only** `safetyDriveCommand()`. Never pass raw UDP commands directly to motor outputs.
4. Do not add `delay()` to the control loop or modules. Use `millis()` timing.
5. Preserve the 3,000 ms startup lockout and 500 ms stale-command failsafe. A software stop does not replace the latching hardware E-STOP.
6. Both arm motors receive the same command; separate inversion settings handle mirrored mounting. Keep unknown electrical ratings as TBD.
7. Keep one module per file and edit only files needed for the current task. Use clear comments suitable for a mechanical-engineering student.
8. Put human-adjustable firmware values in `config.h` or `pins.h`; put laptop settings in `orion_settings.json`. Document units and valid ranges. Mark simulation presets clearly as placeholders.
9. Never present simulated energy values as real measurements. Preserve the visible `SIMULATED (preset model, not a measurement)` warning in the UI and log.
10. Do not claim lockout, normal-drive, or failsafe hardware tests have passed unless the human has performed them and reported results.
11. Codex may run `pio run` to build firmware, but must **never upload firmware to hardware**. Do not execute motor commands on physical hardware without explicit human authorization.

## Required sign-off before safety-sensitive edits

Before editing `src/safety_system.*`, `src/motor_control.*`, `src/pin_guard.*`, `include/pins.h`, motor-driver configuration, E-STOP, lockout, or failsafe behavior:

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
