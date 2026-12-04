#pragma once

// Proposed hardware pin plan. These assignments are not wiring-verified.
// Keep PIN_PLAN_VERIFIED at 0 until the human wiring check is complete.
#define PIN_PLAN_VERIFIED 0

// L298N board 1: left and right rover tracks.
#define PIN_LEFT_EN              25 // Proposed left track PWM / L298N ENA
#define PIN_LEFT_IN1             26 // Proposed L298N IN1
#define PIN_LEFT_IN2             27 // Proposed L298N IN2
#define PIN_RIGHT_EN             32 // Proposed right track PWM / L298N ENB
#define PIN_RIGHT_IN3            33 // Proposed L298N IN3
#define PIN_RIGHT_IN4            22 // Proposed L298N IN4

// L298N board 2: paired arm motors. Both motors receive the same motion request.
#define PIN_EXC_MOTOR_A_EN       18 // Proposed arm motor A PWM / L298N ENA
#define PIN_EXC_MOTOR_A_IN1      19 // Proposed L298N IN1
#define PIN_EXC_MOTOR_A_IN2      21 // Proposed L298N IN2
#define PIN_EXC_MOTOR_B_EN       23 // Proposed arm motor B PWM / L298N ENB
#define PIN_EXC_MOTOR_B_IN3      16 // Proposed L298N IN3
#define PIN_EXC_MOTOR_B_IN4      17 // Proposed L298N IN4

// Optional active-low limit switch inputs. Leave unset until wired and checked.
#define PIN_EXC_LIMIT_TOP        -1 // TBD, optional arm-top switch
#define PIN_EXC_LIMIT_BOTTOM     -1 // TBD, optional arm-bottom switch

// Never use GPIO 6-11 (flash). GPIO 34-39 are input-only and cannot drive outputs.
