#include "safety_system.h"
#include "config.h"

static unsigned long bootTimeMs = 0;
static unsigned long lastDriveCmdMs = 0;
static unsigned long lastArmCmdMs = 0;
static OrionCommand driveState = CMD_STOP;
static OrionCommand armState = CMD_STOP;
static bool excavationMode = false;
static bool excavationLockoutNoticed = false;
static bool armIgnoredInDriveNoticed = false;

static bool isDriveCommand(OrionCommand c) {
  return c == CMD_FWD || c == CMD_REV || c == CMD_LEFT || c == CMD_RIGHT;
}

static bool isArmCommand(OrionCommand c) {
  return c == CMD_ARM_UP || c == CMD_ARM_DOWN;
}

void safetyBegin() {
  bootTimeMs = millis();
  lastDriveCmdMs = bootTimeMs;
  lastArmCmdMs = bootTimeMs;
  driveState = CMD_STOP;
  armState = CMD_STOP;
  excavationMode = false;
  excavationLockoutNoticed = false;
  armIgnoredInDriveNoticed = false;
}

bool safetyIsLocked() {
  return (millis() - bootTimeMs) < STARTUP_LOCKOUT_MS;
}

void safetyUpdate(OrionCommand incoming) {
  unsigned long now = millis();

  if (!safetyIsLocked()) {
    excavationLockoutNoticed = false;
  }

  if (incoming == CMD_RESET) {
    // Reset is unconditional: it is accepted during lockout and returns to DRIVE.
    driveState = CMD_STOP;
    armState = CMD_STOP;
    excavationMode = false;
    lastDriveCmdMs = now;
    lastArmCmdMs = now;
    armIgnoredInDriveNoticed = false;
  } else if (incoming == CMD_STOP) {
    // STOP halts both mechanisms while preserving the selected mode.
    driveState = CMD_STOP;
    armState = CMD_STOP;
    lastDriveCmdMs = now;
    lastArmCmdMs = now;
    armIgnoredInDriveNoticed = false;
  } else if (incoming == CMD_EXCAVATE) {
    armIgnoredInDriveNoticed = false;
    if (safetyIsLocked()) {
      driveState = CMD_STOP;
      armState = CMD_STOP;
      lastDriveCmdMs = now;
      lastArmCmdMs = now;
      if (!excavationLockoutNoticed) {
        Serial.printf("[%lu ms] LOCKOUT active: CMD:EXCAVATE ignored\n", now);
        excavationLockoutNoticed = true;
      }
    } else if (!excavationMode) {
      // Entering excavation mode always clears both prior command states.
      excavationMode = true;
      driveState = CMD_STOP;
      armState = CMD_STOP;
      lastDriveCmdMs = now;
      lastArmCmdMs = now;
    }
  } else if (isArmCommand(incoming)) {
    if (!excavationMode) {
      armState = CMD_STOP;
      if (!armIgnoredInDriveNoticed) {
        Serial.printf("[%lu ms] ARM command ignored in DRIVE mode\n", now);
        armIgnoredInDriveNoticed = true;
      }
    } else if (safetyIsLocked()) {
      armState = CMD_STOP;
    } else {
      armState = incoming;
      lastArmCmdMs = now;
    }
  } else if (isDriveCommand(incoming)) {
    armIgnoredInDriveNoticed = false;
    if (excavationMode) {
      // Drive commands cannot change the safe drive state in excavation mode.
      driveState = CMD_STOP;
    } else if (safetyIsLocked()) {
      driveState = CMD_STOP;            // lockout: ignore motion
    } else {
      driveState = incoming;
      lastDriveCmdMs = now;
    }
  }

  // Failsafe: stale drive command -> STOP (preserved 500 ms rule).
  if (driveState != CMD_STOP && (now - lastDriveCmdMs) > FAILSAFE_TIMEOUT_MS) {
    driveState = CMD_STOP;
    Serial.printf("[%lu ms] FAILSAFE: no drive command for %d ms -> STOP\n",
                  now, FAILSAFE_TIMEOUT_MS);
  }

  // Failsafe: stale arm command -> STOP using the same timeout as drive.
  if (armState != CMD_STOP && (now - lastArmCmdMs) > FAILSAFE_TIMEOUT_MS) {
    armState = CMD_STOP;
    Serial.printf("[%lu ms] FAILSAFE: no arm command for %d ms -> STOP\n",
                  now, FAILSAFE_TIMEOUT_MS);
  }
}

OrionCommand safetyDriveCommand() {
  return driveState;
}

OrionCommand safetyArmCommand() {
  return armState;
}

bool safetyIsExcavationMode() {
  return excavationMode;
}
