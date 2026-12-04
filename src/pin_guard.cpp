#include "pin_guard.h"

#include <Arduino.h>
#include <stddef.h>

#include "config.h"
#include "pins.h"

struct PinAssignment {
  const char* name;
  int gpio;
  bool required;
  bool output;
};

static const PinAssignment pinAssignments[] = {
  {"PIN_LEFT_EN", PIN_LEFT_EN, true, true},
  {"PIN_LEFT_IN1", PIN_LEFT_IN1, true, true},
  {"PIN_LEFT_IN2", PIN_LEFT_IN2, true, true},
  {"PIN_RIGHT_EN", PIN_RIGHT_EN, true, true},
  {"PIN_RIGHT_IN3", PIN_RIGHT_IN3, true, true},
  {"PIN_RIGHT_IN4", PIN_RIGHT_IN4, true, true},
  {"PIN_EXC_MOTOR_A_EN", PIN_EXC_MOTOR_A_EN, true, true},
  {"PIN_EXC_MOTOR_A_IN1", PIN_EXC_MOTOR_A_IN1, true, true},
  {"PIN_EXC_MOTOR_A_IN2", PIN_EXC_MOTOR_A_IN2, true, true},
  {"PIN_EXC_MOTOR_B_EN", PIN_EXC_MOTOR_B_EN, true, true},
  {"PIN_EXC_MOTOR_B_IN3", PIN_EXC_MOTOR_B_IN3, true, true},
  {"PIN_EXC_MOTOR_B_IN4", PIN_EXC_MOTOR_B_IN4, true, true},
  {"PIN_EXC_LIMIT_TOP", PIN_EXC_LIMIT_TOP, false, false},
  {"PIN_EXC_LIMIT_BOTTOM", PIN_EXC_LIMIT_BOTTOM, false, false},
};

static bool guardInitialized = false;
static bool pinPlanValid = false;
static bool pinWarningPrinted = false;
static unsigned long lastPinWarningMs = 0;

static void printUnverifiedWarningIfDue(bool force) {
  if (PIN_PLAN_VERIFIED == 1) return;

  const unsigned long now = millis();
  if (force || !pinWarningPrinted ||
      (now - lastPinWarningMs) >= PIN_WARNING_INTERVAL_MS) {
    Serial.println("WARNING: pin plan not verified, outputs disabled");
    pinWarningPrinted = true;
    lastPinWarningMs = now;
  }
}

void pinGuardBegin() {
  if (guardInitialized) return;
  guardInitialized = true;
  pinPlanValid = true;

  // Report missing required pins before any verification warning or pin setup.
  bool hasUnsetRequiredPin = false;
  for (size_t i = 0; i < sizeof(pinAssignments) / sizeof(pinAssignments[0]); ++i) {
    if (pinAssignments[i].required && pinAssignments[i].gpio < 0) {
      hasUnsetRequiredPin = true;
      pinPlanValid = false;
    }
  }
  if (hasUnsetRequiredPin) {
    Serial.println("motor_control: pins TBD -> disabled");
  }

  const size_t pinCount = sizeof(pinAssignments) / sizeof(pinAssignments[0]);
  for (size_t i = 0; i < pinCount; ++i) {
    const PinAssignment& pin = pinAssignments[i];
    if (pin.gpio == -1 && !pin.required) continue;

    // Check duplicates even when a GPIO would also fail a range check.
    if (pin.gpio >= 0) {
      for (size_t j = i + 1; j < pinCount; ++j) {
        if (pin.gpio == pinAssignments[j].gpio) {
          Serial.printf("pin_guard: duplicate GPIO %d: %s and %s -> outputs disabled\n",
                        pin.gpio, pin.name, pinAssignments[j].name);
          pinPlanValid = false;
        }
      }
    }

    // The unset-required case was already reported above; avoid a redundant
    // invalid-GPIO line for the -1 sentinel.
    if (pin.gpio == -1 && pin.required) continue;
    if (pin.gpio < 0 || pin.gpio > 39) {
      Serial.printf("pin_guard: invalid GPIO %d for %s -> outputs disabled\n",
                    pin.gpio, pin.name);
      pinPlanValid = false;
      continue;
    }
    if (pin.gpio >= 6 && pin.gpio <= 11) {
      Serial.printf("pin_guard: forbidden flash GPIO %d on %s -> outputs disabled\n",
                    pin.gpio, pin.name);
      pinPlanValid = false;
    }
    if (pin.output && pin.gpio >= 34 && pin.gpio <= 39) {
      Serial.printf("pin_guard: input-only GPIO %d on output %s -> outputs disabled\n",
                    pin.gpio, pin.name);
      pinPlanValid = false;
    }
  }

  printUnverifiedWarningIfDue(true);
}

void pinGuardUpdate() {
  if (!guardInitialized) pinGuardBegin();
  printUnverifiedWarningIfDue(false);
}

bool pinGuardOutputsAllowed() {
  if (!guardInitialized) pinGuardBegin();
  return pinPlanValid && PIN_PLAN_VERIFIED == 1;
}
