#include "safety_system.h"
#include "config.h"

static unsigned long bootTimeMs = 0;
static unsigned long lastDriveCmdMs = 0;
static OrionCommand driveState = CMD_STOP;

static bool isDriveCommand(OrionCommand c) {
  return c == CMD_FWD || c == CMD_REV || c == CMD_LEFT || c == CMD_RIGHT;
}

void safetyBegin() {
  bootTimeMs = millis();
  lastDriveCmdMs = bootTimeMs;
  driveState = CMD_STOP;
}

bool safetyIsLocked() {
  return (millis() - bootTimeMs) < STARTUP_LOCKOUT_MS;
}

void safetyUpdate(OrionCommand incoming) {
  unsigned long now = millis();

  if (incoming == CMD_STOP) {
    driveState = CMD_STOP;
  } else if (isDriveCommand(incoming)) {
    if (safetyIsLocked()) {
      driveState = CMD_STOP;            // lockout: ignore motion
    } else {
      driveState = incoming;
      lastDriveCmdMs = now;
    }
  }

  // Failsafe: stale drive command -> STOP
  if (driveState != CMD_STOP && (now - lastDriveCmdMs) > FAILSAFE_TIMEOUT_MS) {
    driveState = CMD_STOP;
    Serial.printf("[%lu ms] FAILSAFE: no drive command for %d ms -> STOP\n",
                  now, FAILSAFE_TIMEOUT_MS);
  }
}

OrionCommand safetyDriveCommand() {
  return driveState;
} 