#include "excavator_control.h"

#include <Arduino.h>

#include "config.h"
#include "pin_guard.h"
#include "pins.h"

// Motor drive owns LEDC channels 0 and 1; the arm uses channels 2 and 3.
static const uint8_t ARM_A_PWM_CHANNEL = 2;
static const uint8_t ARM_B_PWM_CHANNEL = 3;

static bool excavatorEnabled = false;
static OrionCommand activeArmCommand = CMD_STOP;
static OrionCommand blockedArmCommand = CMD_STOP;
static float armSpeedNow = 0.0f;
static unsigned long armRunStartedMs = 0;
static unsigned long lastRampUpdateMs = 0;
static bool limitStopNoticed = false;

static bool settingsAreValid() {
  return (EXC_MOTOR_A_INVERT == 0 || EXC_MOTOR_A_INVERT == 1) &&
         (EXC_MOTOR_B_INVERT == 0 || EXC_MOTOR_B_INVERT == 1) &&
         EXC_SPEED_PERCENT >= 1 && EXC_SPEED_PERCENT <= 100 &&
         EXC_RAMP_PERCENT_PER_SEC >= 1 && EXC_RAMP_PERCENT_PER_SEC <= 100 &&
         EXC_MAX_RUN_MS > 0 &&
         PWM_FREQ_HZ > 0 &&
         PWM_RESOLUTION_BITS >= 1 && PWM_RESOLUTION_BITS <= 16 &&
         MAX_DUTY_PERCENT >= 1 && MAX_DUTY_PERCENT <= 100;
}

static void setPinLowBeforeOutput(int pin) {
  digitalWrite(pin, LOW);
  pinMode(pin, OUTPUT);
  digitalWrite(pin, LOW);
}

static void establishSafePinLevels() {
  setPinLowBeforeOutput(PIN_EXC_MOTOR_A_EN);
  setPinLowBeforeOutput(PIN_EXC_MOTOR_A_IN1);
  setPinLowBeforeOutput(PIN_EXC_MOTOR_A_IN2);
  setPinLowBeforeOutput(PIN_EXC_MOTOR_B_EN);
  setPinLowBeforeOutput(PIN_EXC_MOTOR_B_IN3);
  setPinLowBeforeOutput(PIN_EXC_MOTOR_B_IN4);
}

static bool limitIsActive(int pin) {
  return pin >= 0 && digitalRead(pin) == LOW;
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

static void applyArmMotor(int in1,
                          int in2,
                          uint8_t pwmChannel,
                          float signedPercent,
                          bool invert,
                          uint32_t maxDuty) {
  if (invert) signedPercent = -signedPercent;

  float magnitude = signedPercent;
  if (magnitude < 0.0f) magnitude = -magnitude;

  // Remove enable before changing the bridge direction pins.
  ledcWrite(pwmChannel, 0);
  if (signedPercent > 0.0f) {
    digitalWrite(in1, HIGH);
    digitalWrite(in2, LOW);
  } else if (signedPercent < 0.0f) {
    digitalWrite(in1, LOW);
    digitalWrite(in2, HIGH);
  } else {
    digitalWrite(in1, LOW);
    digitalWrite(in2, LOW);
    return;
  }

  const float dutyPercent = magnitude * MAX_DUTY_PERCENT / 100.0f;
  const uint32_t duty = static_cast<uint32_t>(
      dutyPercent * maxDuty / 100.0f + 0.5f);
  ledcWrite(pwmChannel, duty);
}

void excavatorBegin() {
  excavatorEnabled = false;
  activeArmCommand = CMD_STOP;
  blockedArmCommand = CMD_STOP;
  armSpeedNow = 0.0f;
  armRunStartedMs = millis();
  lastRampUpdateMs = armRunStartedMs;
  limitStopNoticed = false;

  // pinGuard owns pin validation and its diagnostics; no per-module pin map is copied here.
  pinGuardBegin();
  if (!pinGuardOutputsAllowed()) {
    Serial.println("excavator_control: outputs disabled by pin guard");
    return;
  }
  if (!settingsAreValid()) {
    Serial.println("excavator_control: invalid settings -> disabled");
    return;
  }

  establishSafePinLevels();
  if (PIN_EXC_LIMIT_TOP >= 0) pinMode(PIN_EXC_LIMIT_TOP, INPUT_PULLUP);
  if (PIN_EXC_LIMIT_BOTTOM >= 0) pinMode(PIN_EXC_LIMIT_BOTTOM, INPUT_PULLUP);

  if (ledcSetup(ARM_A_PWM_CHANNEL, PWM_FREQ_HZ, PWM_RESOLUTION_BITS) == 0 ||
      ledcSetup(ARM_B_PWM_CHANNEL, PWM_FREQ_HZ, PWM_RESOLUTION_BITS) == 0) {
    ledcWrite(ARM_A_PWM_CHANNEL, 0);
    ledcWrite(ARM_B_PWM_CHANNEL, 0);
    Serial.println("excavator_control: LEDC setup failed -> disabled");
    return;
  }

  ledcAttachPin(PIN_EXC_MOTOR_A_EN, ARM_A_PWM_CHANNEL);
  ledcAttachPin(PIN_EXC_MOTOR_B_EN, ARM_B_PWM_CHANNEL);
  excavatorEnabled = true;
  excavatorStopAll();
}

void excavatorStopAll() {
  activeArmCommand = CMD_STOP;
  blockedArmCommand = CMD_STOP;
  armSpeedNow = 0.0f;
  armRunStartedMs = millis();
  lastRampUpdateMs = armRunStartedMs;
  limitStopNoticed = false;

  if (!excavatorEnabled) return;
  ledcWrite(ARM_A_PWM_CHANNEL, 0);
  ledcWrite(ARM_B_PWM_CHANNEL, 0);
  digitalWrite(PIN_EXC_MOTOR_A_IN1, LOW);
  digitalWrite(PIN_EXC_MOTOR_A_IN2, LOW);
  digitalWrite(PIN_EXC_MOTOR_B_IN3, LOW);
  digitalWrite(PIN_EXC_MOTOR_B_IN4, LOW);
}

void excavatorUpdate(OrionCommand safeArm) {
  if (!pinGuardOutputsAllowed() || !excavatorEnabled) {
    activeArmCommand = CMD_STOP;
    return;
  }

  if (safeArm != CMD_ARM_UP && safeArm != CMD_ARM_DOWN) {
    excavatorStopAll();
    return;
  }

  if (blockedArmCommand == safeArm) return;
  if (blockedArmCommand != CMD_STOP && blockedArmCommand != safeArm) {
    blockedArmCommand = CMD_STOP;
  }

  const unsigned long now = millis();
  if (activeArmCommand != safeArm) {
    activeArmCommand = safeArm;
    armRunStartedMs = now;
    armSpeedNow = 0.0f;
    lastRampUpdateMs = now;
    limitStopNoticed = false;
  }

  const bool movingUp = safeArm == CMD_ARM_UP;
  const int activeLimitPin = movingUp ? PIN_EXC_LIMIT_TOP : PIN_EXC_LIMIT_BOTTOM;
  if (limitIsActive(activeLimitPin)) {
    blockedArmCommand = safeArm;
    excavatorStopAll();
    blockedArmCommand = safeArm;
    if (!limitStopNoticed) {
      Serial.printf("[%lu ms] LIMIT: arm %s switch active -> STOP\n",
                    now, movingUp ? "top" : "bottom");
      limitStopNoticed = true;
    }
    return;
  }

  if ((now - armRunStartedMs) >= EXC_MAX_RUN_MS) {
    blockedArmCommand = safeArm;
    activeArmCommand = CMD_STOP;
    armSpeedNow = 0.0f;
    ledcWrite(ARM_A_PWM_CHANNEL, 0);
    ledcWrite(ARM_B_PWM_CHANNEL, 0);
    digitalWrite(PIN_EXC_MOTOR_A_IN1, LOW);
    digitalWrite(PIN_EXC_MOTOR_A_IN2, LOW);
    digitalWrite(PIN_EXC_MOTOR_B_IN3, LOW);
    digitalWrite(PIN_EXC_MOTOR_B_IN4, LOW);
    Serial.printf("[%lu ms] ARM run cap reached (%lu ms) -> STOP\n",
                  now, static_cast<unsigned long>(EXC_MAX_RUN_MS));
    return;
  }

  const float target = movingUp ? EXC_SPEED_PERCENT : -EXC_SPEED_PERCENT;
  const unsigned long elapsedMs = now - lastRampUpdateMs;
  lastRampUpdateMs = now;
  const float maxStep = EXC_RAMP_PERCENT_PER_SEC * elapsedMs / 1000.0f;
  armSpeedNow = approachTarget(armSpeedNow, target, maxStep);
  const uint32_t maxDuty = (1UL << PWM_RESOLUTION_BITS) - 1UL;

  applyArmMotor(PIN_EXC_MOTOR_A_IN1, PIN_EXC_MOTOR_A_IN2,
                ARM_A_PWM_CHANNEL, armSpeedNow,
                EXC_MOTOR_A_INVERT == 1, maxDuty);
  applyArmMotor(PIN_EXC_MOTOR_B_IN3, PIN_EXC_MOTOR_B_IN4,
                ARM_B_PWM_CHANNEL, armSpeedNow,
                EXC_MOTOR_B_INVERT == 1, maxDuty);
}

OrionCommand excavatorState() {
  return activeArmCommand;
}
