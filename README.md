# Project ORION

**Omnidirectional Robotic Intelligent Observation & Navigation**

ESP32 firmware and a Python laptop controller for a tracked excavation rover, built for the
**IIT Madras Shaastra 2027 Caterpillar Autonomy Challenge (CAC 2027)**.
Current milestone: **Proof-of-Life video** (under 5 minutes).

## What it does

- **Teleoperation:** drive over Wi-Fi from a laptop. Arrow keys move the rover, `E` runs the excavation sequence, `R` resets the bucket.
- **Tracked drive:** 6 geared DC motors as two tracks (skid-steer), driven through an L298N.
- **Excavation:** 2 servos (arm and bucket) run a scoop, lift, dump and return sequence.
- **Safety:** 3 s startup lockout, a 500 ms communication-loss failsafe, and a separate hardware E-STOP that cuts motor power.
- **Live log:** timestamped command and telemetry panel with automatic `.txt` export.
- **Virtual energy logger:** a simulated display model, always labelled *SIMULATED*. It is not a measurement. The real measurement comes from a standalone DC energy logger on the rover.

## Hardware

| Part | Role |
|---|---|
| ESP32 DevKit V1 | Main controller, Wi-Fi access point `ORION_AP` |
| Tracked 6WD chassis, 6 BO motors | Locomotion |
| L298N dual H-bridge | Motor driver |
| 2x MG995 / MG996R servos | Excavation bucket |
| 6 V BEC | Servo power (never from ESP32 pins) |
| LM2596 buck converter | ESP32 supply |
| Hardware E-STOP, fuse, DC energy logger | Safety and energy measurement |

See `docs/` for the wiring blueprint.

## Repository layout

```
ORION/
├── src/                  firmware modules (main, wifi, safety, motor, servo)
├── include/              config.h (settings) and pins.h (GPIO map)
├── orion controller/     Python laptop app and orion_settings.json
├── docs/                 extension guide and hardware blueprint
├── AGENTS.md             rules for AI coding assistants
└── platformio.ini
```

## Quick start

**Firmware** (VS Code with PlatformIO):
1. Open the project folder and run **Build** (`pio run`).
2. Upload to an ESP32 DevKit V1 and open the Serial Monitor at 115200 baud.

**Laptop controller:**
1. Join the Wi-Fi network `ORION_AP`.
2. Run `python orion_controller.py` and click the window.
3. Hold the arrow keys to drive. `E` excavates, `R` resets, `F5` reloads settings.

## Safety notice

- All GPIO pins in `pins.h` are a **proposed plan** until `PIN_PLAN_VERIFIED` is set to `1` after a human wiring check. While it is `0`, outputs stay disabled.
- Motors obey only the safety-approved command, never the raw network packet.
- The software failsafe supports the hardware E-STOP and never replaces it.
- Motor stall current, battery and BEC ratings must be confirmed before real driving.

## Status

Firmware builds and the controller runs. **Hardware tests are pending.** Bench and safety testing follow the ORION Verification Manual.

## Team

Team Lead: Thejas Vijay. Built by the ORION team for CAC 2027.