#include "motor_control.h"

#include "config.h"
#include "pins.h"

static const uint8_t LEFT_PWM_CHANNEL = 0;
static const uint8_t RIGHT_PWM_CHANNEL = 1;

static bool motorEnabled = false;
static bool pinWarningPrinted = false;
static float leftSpeedNow = 0.0f;
static float rightSpeedNow = 0.0f;
static unsigned long lastRampUpdateMs = 0;
static unsigned long lastPinWarningMs = 0;

static void printPinPlanWarningIfDue() {
  const unsigned long now = millis();
  if (!pinWarningPrinted || (now - lastPinWarningMs) >= PIN_WARNING_INTERVAL_MS) {
    Serial.println("WARNING: pin plan not verified");
    pinWarningPrinted = true;
    lastPinWarningMs = now;
  }
}

static bool motorPinsAreValid() {
  const int pins[] = {
    PIN_LEFT_EN, PIN_LEFT_IN1, PIN_LEFT_IN2,
    PIN_RIGHT_EN, PIN_RIGHT_IN3, PIN_RIGHT_IN4
  };
  const uint8_t pinCount = sizeof(pins) / sizeof(pins[0]);

  for (uint8_t i = 0; i < pinCount; ++i) {
    if (pins[i] < 0) return false;
    for (uint8_t j = i + 1; j < pinCount; ++j) {
      if (pins[i] == pins[j]) return false;
    }
  }
  return true;
}

static bool settingsAreValid() {
  return PIN_WARNING_INTERVAL_MS > 0 &&
         PWM_FREQ_HZ > 0 &&
         PWM_RESOLUTION_BITS >= 1 && PWM_RESOLUTION_BITS <= 16 &&
         MAX_DUTY_PERCENT >= 1 && MAX_DUTY_PERCENT <= 100 &&
         DRIVE_SPEED_PERCENT >= 1 && DRIVE_SPEED_PERCENT <= 100 &&
         TURN_SPEED_PERCENT >= 0 && TURN_SPEED_PERCENT <= 100 &&
         (ORION_PIVOT_TURNS == 0 || ORION_PIVOT_TURNS == 1) &&
         (LEFT_INVERT == 0 || LEFT_INVERT == 1) &&
         (RIGHT_INVERT == 0 || RIGHT_INVERT == 1) &&
         RAMP_PERCENT_PER_SEC >= 1 && RAMP_PERCENT_PER_SEC <= 100;
}

static float clampPercent(float percent) {
  if (percent < 0.0f) return 0.0f;
  if (percent > 100.0f) return 100.0f;
  return percent;
}

static float approachTarget(float current, float target, float maxStep) {
  if (current < target) {
    current += maxStep;
    if (current > target) current = target;
  } else if (current > target) {
    current -= maxStep;
    if (current < target) current = target;
  }
  return current;
}

static void setPinLowBeforeOutput(int pin) {
  // Set the output latch low before enabling output mode to avoid a high glitch.
  digitalWrite(pin, LOW);
  pinMode(pin, OUTPUT);
  digitalWrite(pin, LOW);
}

static void establishSafePinLevels() {
  setPinLowBeforeOutput(PIN_LEFT_EN);
  setPinLowBeforeOutput(PIN_LEFT_IN1);
  setPinLowBeforeOutput(PIN_LEFT_IN2);
  setPinLowBeforeOutput(PIN_RIGHT_EN);
  setPinLowBeforeOutput(PIN_RIGHT_IN3);
  setPinLowBeforeOutput(PIN_RIGHT_IN4);
}

static void applyChannelSpeed(int directionPin1,
                              int directionPin2,
                              uint8_t pwmChannel,
                              float signedPercent,
                              bool invert,
                              uint32_t maxDuty) {
  if (invert) signedPercent = -signedPercent;

  float magnitude = signedPercent;
  if (magnitude < 0.0f) magnitude = -magnitude;

  // Disable the H-bridge before changing its direction inputs.
  ledcWrite(pwmChannel, 0);

  if (signedPercent > 0.0f) {
    digitalWrite(directionPin1, HIGH);
    digitalWrite(directionPin2, LOW);
  } else if (signedPercent < 0.0f) {
    digitalWrite(directionPin1, LOW);
    digitalWrite(directionPin2, HIGH);
  } else {
    digitalWrite(directionPin1, LOW);
    digitalWrite(directionPin2, LOW);
    return;
  }

  const float dutyPercent = magnitude * MAX_DUTY_PERCENT / 100.0f;
  const uint32_t duty = static_cast<uint32_t>(
      dutyPercent * maxDuty / 100.0f + 0.5f);
  ledcWrite(pwmChannel, duty);
}

void motorBegin() {
  motorEnabled = false;
  leftSpeedNow = 0.0f;
  rightSpeedNow = 0.0f;
  lastRampUpdateMs = millis();

  if (PIN_PLAN_VERIFIED != 1) {
    printPinPlanWarningIfDue();
    return;
  }

  if (!motorPinsAreValid()) {
    Serial.println("motor_control: pins TBD -> disabled");
    return;
  }

  // Establish low enable and direction levels before any later failure return.
  establishSafePinLevels();

  if (!settingsAreValid()) {
    Serial.println("motor_control: invalid PWM or drive settings -> disabled");
    return;
  }

  // The installed Arduino-ESP32 2.x core uses ledcSetup/ledcAttachPin.
  if (ledcSetup(LEFT_PWM_CHANNEL, PWM_FREQ_HZ, PWM_RESOLUTION_BITS) == 0 ||
      ledcSetup(RIGHT_PWM_CHANNEL, PWM_FREQ_HZ, PWM_RESOLUTION_BITS) == 0) {
    ledcWrite(LEFT_PWM_CHANNEL, 0);
    ledcWrite(RIGHT_PWM_CHANNEL, 0);
    Serial.println("motor_control: LEDC setup failed -> disabled");
    return;
  }

  ledcAttachPin(PIN_LEFT_EN, LEFT_PWM_CHANNEL);
  ledcAttachPin(PIN_RIGHT_EN, RIGHT_PWM_CHANNEL);

  motorEnabled = true;
  motorStopAll();
}

void motorStopAll() {
  leftSpeedNow = 0.0f;
  rightSpeedNow = 0.0f;
  lastRampUpdateMs = millis();

  if (!motorEnabled) return;

  // Set both PWM enables to zero immediately, then coast the bridges.
  ledcWrite(LEFT_PWM_CHANNEL, 0);
  ledcWrite(RIGHT_PWM_CHANNEL, 0);
  digitalWrite(PIN_LEFT_IN1, LOW);
  digitalWrite(PIN_LEFT_IN2, LOW);
  digitalWrite(PIN_RIGHT_IN3, LOW);
  digitalWrite(PIN_RIGHT_IN4, LOW);
}

void motorUpdate(OrionCommand safeDrive) {
  if (PIN_PLAN_VERIFIED != 1) {
    printPinPlanWarningIfDue();
    return;
  }
  if (!motorEnabled) return;

  float targetLeft = 0.0f;
  float targetRight = 0.0f;
  const float driveSpeed = clampPercent(DRIVE_SPEED_PERCENT);
  const float turnSpeed = clampPercent(TURN_SPEED_PERCENT);
  const float gentleInnerSpeed = turnSpeed < driveSpeed ? turnSpeed : driveSpeed;

  switch (safeDrive) {
    case CMD_FWD:
      targetLeft = driveSpeed;
      targetRight = driveSpeed;
      break;
    case CMD_REV:
      targetLeft = -driveSpeed;
      targetRight = -driveSpeed;
      break;
    case CMD_LEFT:
#if ORION_PIVOT_TURNS
      targetLeft = -turnSpeed;
      targetRight = turnSpeed;
#else
      targetLeft = gentleInnerSpeed;
      targetRight = driveSpeed;
#endif
      break;
    case CMD_RIGHT:
#if ORION_PIVOT_TURNS
      targetLeft = turnSpeed;
      targetRight = -turnSpeed;
#else
      targetLeft = driveSpeed;
      targetRight = gentleInnerSpeed;
#endif
      break;
    case CMD_STOP:
      motorStopAll();
      return;
    default:
      // Only safety-approved drive states are accepted; other values stop motion.
      motorStopAll();
      return;
  }

  const unsigned long now = millis();
  const unsigned long elapsedMs = now - lastRampUpdateMs;
  lastRampUpdateMs = now;
  const float maxStep = RAMP_PERCENT_PER_SEC * elapsedMs / 1000.0f;

  leftSpeedNow = approachTarget(leftSpeedNow, targetLeft, maxStep);
  rightSpeedNow = approachTarget(rightSpeedNow, targetRight, maxStep);

  const uint32_t maxDuty = (1UL << PWM_RESOLUTION_BITS) - 1UL;
  applyChannelSpeed(PIN_LEFT_IN1, PIN_LEFT_IN2,
                    LEFT_PWM_CHANNEL, leftSpeedNow, LEFT_INVERT == 1, maxDuty);
  applyChannelSpeed(PIN_RIGHT_IN3, PIN_RIGHT_IN4,
                    RIGHT_PWM_CHANNEL, rightSpeedNow, RIGHT_INVERT == 1, maxDuty);
}
