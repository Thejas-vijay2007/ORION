# Extending ORION

This guide describes how to extend the current ORION firmware and laptop controller while keeping the safety boundary clear.

## Current architecture

- The Python/Tkinter controller sends UDP command strings to the ESP32 access point.
- `wifi_control` parses command strings into `OrionCommand` values and sends telemetry back to the latest sender of a valid command.
- `safety_system` applies the startup lockout and stale-command failsafe. Its `safetyDriveCommand()` result is the only command motor code may use.
- `pin_guard` validates the complete proposed GPIO map, owns pin-plan warnings, and gates actuator output setup.
- `motor_control` maps safety-approved drive commands to the track outputs. `PIN_PLAN_VERIFIED` is `0`, so actuator outputs are disabled.
- Excavation and reset are currently log-only. Paired arm motor control is not integrated.
- The laptop virtual energy logger is a preset simulation. It does not read the rover; there is no physical energy logger in the system.

## Hardware status and safety boundary

The supplied hardware reference describes two L298N boards. Board 1 drives the left and right tracks, with three DC motors in parallel per channel. Board 2 drives two arm motors together; there is no separate bucket motor. The proposed GPIO assignments are recorded in `include/pins.h` but have not been checked against physical wiring. `PIN_PLAN_VERIFIED` remains `0`; the shared pin guard prints `WARNING: pin plan not verified, outputs disabled` at boot and every 5 seconds, and no actuator outputs are configured while the flag is `0`.

The requested PWM settings are 5,000 Hz and 8-bit, with `LEFT_INVERT` and `RIGHT_INVERT` available to adjust direction. These settings and motor wiring still require human review and hardware verification before motor operation.

Motor voltage and stall current, battery type and voltage, and fuse rating remain TBD. The physical power layout and E-STOP path require human verification. Do not power the ESP32 from an L298N 5 V pin. The laptop energy logger is simulated only and is not hardware measurement data.

Before changing `safety_system`, `motor_control`, `pin_guard`, `pins.h`, driver configuration, E-STOP, lockout, or failsafe behavior, explain the change and exact files, describe consequences, and wait for human sign-off. Never test motors on hardware without explicit authorization.

## Add a command

Keep the existing strings and enum values unchanged. A new command needs coordinated changes across the firmware and, if the laptop will send it, the controller settings:

1. Add a new `OrionCommand` value in `src/wifi_control.h`. Do not rename existing values or move `CMD_UNKNOWN` in a way that changes existing values.
2. Add the exact packet string to the parser in `src/wifi_control.cpp` and add its readable name in `commandName()`.
3. Decide whether the command requests motion or an action. Drive requests must pass through `safety_system`; motor outputs may consume only a safety-approved command. Keep actions gated by the lockout. Excavation/reset are currently logging only because arm motor control is not integrated.
4. Add or update the handling in `src/main.cpp`. If a new drive state is included in telemetry, update the controller telemetry parser too.
5. Add a key mapping in `orion controller/orion_settings.json` if needed. A new key can map to an existing firmware command with a JSON edit alone; a new command string still requires firmware support.
6. Build with `pio run`. This confirms compilation, not safe hardware behavior. Do not upload firmware from Codex.

## Add a controller key

1. Add a Tk key name and an existing command string to the `keys` object in `orion controller/orion_settings.json`.
2. Press F5 in the running controller to reload the settings.
3. Drive commands (`CMD:FWD`, `CMD:REV`, `CMD:LEFT`, `CMD:RIGHT`) repeat while held and send `CMD:STOP` after release. Other mapped commands send once per key press.
4. F5, Esc, and the configured virtual-logger reset key have controller functions; do not assign them as ordinary command keys without changing and reviewing that behavior.
5. A JSON key mapping only sends a packet. It does not add support for a command that firmware does not recognize.

## Add a firmware module

1. Create one header/source pair in `src/` and give the module a small, clear API.
2. Put tunable firmware values in `include/config.h`; use only the supplied proposed GPIO map in `include/pins.h`. Keep `PIN_PLAN_VERIFIED` at `0` until the wiring check; while it is `0`, firmware must keep every actuator output disabled.
3. Initialize the module from `setup()` and call its non-blocking update from `loop()` in the correct order. Use `millis()` timing; do not add `delay()` to the control loop or modules.
4. Motor code must receive only `safetyDriveCommand()`. Preserve the 3-second startup lockout and 500 ms failsafe. Software stop does not replace the latching hardware E-STOP.
5. Any actuator module must call the shared `pin_guard` before configuring outputs. Both arm motors receive the same arm command; use their independent inversion settings for mirrored mounting.
6. Run `pio run`. Codex must not upload firmware. Perform hardware checks only with the human’s authorization and verified pin/power details.

## Add a setting

### Firmware

- Put editable timing, drive, and PWM values in `include/config.h` with units and allowed ranges.
- Keep the supplied GPIO map marked as proposed in `include/pins.h`. Do not set `PIN_PLAN_VERIFIED` to `1` before the human wiring check; while it is `0`, firmware keeps actuator outputs disabled.
- If a setting affects safety, explain it and wait for human sign-off before changing it.

### Laptop application

- Add the setting to `orion controller/orion_settings.json` and to the matching defaults/validation in `orion controller/python orion_controller.py`.
- Handle missing values with defaults, validate types/ranges, and report malformed settings in the UI log. F5 reloads settings.
- Keep simulated logger presets visibly marked as placeholders. The display and `.txt` log must retain `SIMULATED (preset model, not a measurement)`; never describe these values as measurements or hardware specifications.

## Build, run, and verification

From the ORION firmware root:

```powershell
pio run
```

This builds firmware only. **Codex must not upload to the ESP32.**

From the `orion controller/` folder:

```powershell
python "python orion_controller.py"
```

The application uses standard-library Python modules and Tkinter. A syntax check can be run with:

```powershell
python -m py_compile "python orion_controller.py"
```

Builds and syntax checks do not prove hardware safety. The required lockout, normal-drive, and failsafe tests have not been reported as completed. Do not claim they passed based on the existence of code.
