#pragma once

// No GPIO assignments are populated until a human checks every connection.
// Keep the verification flag at 0 until that wiring check is complete.
#define PIN_PLAN_VERIFIED 0 // Set to 1 only after the human wiring check; valid values: 0 or 1

// Unset until wiring is checked. Do not invent or infer GPIO numbers.
#define PIN_LEFT_EN       -1 // TBD: L298N ENA / left speed PWM
#define PIN_LEFT_IN1      -1 // TBD: L298N IN1
#define PIN_LEFT_IN2      -1 // TBD: L298N IN2
#define PIN_RIGHT_EN      -1 // TBD: L298N ENB / right speed PWM
#define PIN_RIGHT_IN3     -1 // TBD: L298N IN3
#define PIN_RIGHT_IN4     -1 // TBD: L298N IN4

// Unset until wiring is checked. Servo control is not implemented yet.
#define PIN_SERVO_ARM     -1 // TBD: arm servo signal only
#define PIN_SERVO_BUCKET  -1 // TBD: bucket servo signal only

// Reserved spares: GPIO 16, 17, 21, 13, 4. Do not use.
// Never use GPIO 6-11 (flash) or GPIO 34-39 as outputs.
// Avoid boot-sensitive GPIO 0, 2, 5, 12, and 15.
