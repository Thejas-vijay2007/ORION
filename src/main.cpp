#include <Arduino.h>

#include "config.h"
#include "excavator_control.h"
#include "motor_control.h"
#include "pin_guard.h"
#include "safety_system.h"
#include "wifi_control.h"

static OrionCommand lastDriveState = CMD_STOP;
static OrionCommand lastArmCommand = CMD_STOP;
static OrionCommand lastArmOutputState = CMD_STOP;
static bool lastMode = false;
static bool lockoutDriveNoticed = false;
static unsigned long lastTelemetryMs = 0;

static bool isMotionCommand(OrionCommand cmd) {
  return cmd == CMD_FWD || cmd == CMD_REV ||
         cmd == CMD_LEFT || cmd == CMD_RIGHT;
}

static const char* armStateName(OrionCommand state) {
  if (state == CMD_ARM_UP) return "UP";
  if (state == CMD_ARM_DOWN) return "DOWN";
  return "IDLE";
}

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("ORION drive and excavation firmware");

  // Start the lockout timer immediately after serial initialization.
  safetyBegin();
  if (!wifiControlBegin()) {
    Serial.println("Command link unavailable; drive and arm commands disabled");
  }
  motorBegin();
  excavatorBegin();
  lastMode = safetyIsExcavationMode();
}

void loop() {
  pinGuardUpdate();
  OrionCommand cmd = wifiControlPoll();
  safetyUpdate(cmd);

  const bool excavationMode = safetyIsExcavationMode();
  const bool modeChanged = excavationMode != lastMode;
  const bool stopRequested = cmd == CMD_STOP || cmd == CMD_RESET;

  // Stop both modules in this loop on mode changes and explicit STOP/RESET.
  if (modeChanged || stopRequested) {
    motorStopAll();
    excavatorStopAll();
  }
  if (modeChanged) {
    Serial.printf("MODE -> %s\n", excavationMode ? "EXCAVATE" : "DRIVE");
  }
  lastMode = excavationMode;

  const OrionCommand safeDrive = safetyDriveCommand();
  const OrionCommand safeArmCommand = safetyArmCommand();
  if (excavationMode) {
    excavatorUpdate(safeArmCommand);
  } else {
    motorUpdate(safeDrive);
  }

  if (safetyIsLocked() && isMotionCommand(cmd) && !lockoutDriveNoticed) {
    Serial.println("LOCKOUT active: motion commands ignored");
    lockoutDriveNoticed = true;
  }
  if (!safetyIsLocked()) lockoutDriveNoticed = false;

  if (safeDrive != lastDriveState) {
    Serial.printf("DRIVE STATE -> %s\n", commandName(safeDrive));
    lastDriveState = safeDrive;
  }

  if (safeArmCommand != lastArmCommand) {
    Serial.printf("ARM COMMAND -> %s\n", armStateName(safeArmCommand));
    lastArmCommand = safeArmCommand;
  }

  const OrionCommand armOutputState = excavationMode ? excavatorState() : CMD_STOP;
  if (armOutputState != lastArmOutputState) {
    Serial.printf("ARM OUTPUT -> %s\n", armStateName(armOutputState));
    lastArmOutputState = armOutputState;
  }

  const unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    char telemetry[128];
    snprintf(telemetry, sizeof(telemetry),
             "TLM:drive=%s;locked=%u;mode=%s;arm=%s;uptime=%lu",
             commandName(safeDrive), safetyIsLocked() ? 1U : 0U,
             excavationMode ? "EXCAVATE" : "DRIVE",
             armStateName(armOutputState), static_cast<unsigned long>(now));
    wifiControlSendTelemetry(telemetry);
  }
}
