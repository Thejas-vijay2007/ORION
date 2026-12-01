# ORION Laptop Controller Instructions

## Project summary and folder map

This folder contains the Python 3/Tkinter ground-control application and its settings file. The app sends UDP commands to the ESP32 access point and displays telemetry when received.

- `python orion_controller.py` — controller application (the filename itself contains a space).
- `orion_settings.json` — network, key map, logging, virtual logger, and UI settings.
- `logs/` — timestamped `.txt` logs created when the app runs.
- `../src/` and `../include/` — ESP32 firmware and firmware settings.
- `../docs/EXTENDING.md` — cross-project extension guide.

From this folder, run the app with:

```powershell
python "python orion_controller.py"
```

F5 reloads `orion_settings.json`; F6 resets the virtual energy logger by default; Esc closes the app and sends `CMD:STOP`.

## Command table

| Default key | Command | Controller behavior |
| --- | --- | --- |
| Up | `CMD:FWD` | Resends while held, about 10 Hz |
| Down | `CMD:REV` | Resends while held, about 10 Hz |
| Left | `CMD:LEFT` | Resends while held, about 10 Hz |
| Right | `CMD:RIGHT` | Resends while held, about 10 Hz |
| E | `CMD:EXCAVATE` | Sends once per press; firmware currently logs only |
| R | `CMD:RESET` | Sends once per press; firmware currently logs only |
| Release a drive key | `CMD:STOP` | Sent when no drive key remains held |
| F6 | — | Resets only the simulated energy logger |
| F5 | — | Reloads settings |
| Esc | `CMD:STOP` then quit | Sends a stop request before closing |

Existing command strings and `OrionCommand` enum names must not be renamed. Adding a key for a command already understood by firmware can be done in the JSON key map. A new rover command still requires a coordinated firmware change; a JSON entry alone cannot make the rover implement it.

## Settings and logging

Edit `orion_settings.json` for:

- `network`: rover IP, UDP port, and resend interval.
- `keys`: Tk key name to command string mappings.
- `logging`: log folder, filename prefix, and simulated logger output interval.
- `virtual_logger`: placeholder voltage/current model, terrain factor, capacity, update interval, and reset key.
- `ui`: font size and high-contrast colors.

Missing settings use application defaults. Invalid JSON is reported in the log panel and the app continues with the last valid settings. Do not remove the persistent simulated-data warning. The model is not a measurement. The COTS DC energy logger is a separate physical competition requirement and must remain connected and visible in the demonstration video.

## Hard rules

1. Never invent GPIO numbers, wiring, motor voltage/current, battery type/voltage, BEC rating, or fuse rating. Any unprovided pin values stay `-1` / TBD.
2. A module with unset pins must print its required `pins TBD -> disabled` message and safely do nothing. When `PIN_PLAN_VERIFIED` is `0`, firmware must print `WARNING: pin plan not verified` at boot and every 5 seconds and keep motor outputs disabled.
3. Motors obey **only** `safetyDriveCommand()`. Never pass raw UDP commands directly to motor outputs.
4. Do not add `delay()` to the control loop or modules. Use `millis()` timing.
5. Preserve the 3,000 ms startup lockout and 500 ms stale-command failsafe. A software stop does not replace the latching hardware E-STOP.
6. Servos use the external 6 V BEC, never an ESP32 pin. Clamp servo angles.
7. Keep one module per file and edit only files needed for the current task. Use clear comments for a mechanical-engineering student.
8. Human-adjustable firmware values belong in `config.h` or `pins.h`; laptop values belong in this JSON file. Document units and valid ranges. Simulation values must be marked as placeholders.
9. Never present simulated energy values as measurements. Keep `SIMULATED (preset model, not a measurement)` visible wherever simulated values appear, including the `.txt` log.
10. Do not claim lockout, normal-drive, or failsafe hardware tests passed unless the human performed them and reported the results.
11. Codex may build firmware with `pio run`, but must **never upload** it to hardware. Do not execute motor or servo commands on physical hardware without explicit human authorization.

## Safety-sensitive firmware changes

Before editing `safety_system`, `motor_control`, `pins.h`, motor-driver configuration, servo control, E-STOP, lockout, or failsafe behavior, explain the proposed change, list the files, describe consequences, and wait for explicit human sign-off. Never infer or populate unverified hardware specifications.
