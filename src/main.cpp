#include <Arduino.h>
#include "wifi_control.h"
#include "safety_system.h"
#include "motor_control.h"
#include "config.h"

static OrionCommand lastDrive = CMD_STOP;
static bool lockoutNoticed = false;
static unsigned long lastTelemetryMs = 0;

static bool isMotionCommand(OrionCommand cmd) {
  return cmd == CMD_FWD || cmd == CMD_REV ||
         cmd == CMD_LEFT || cmd == CMD_RIGHT;
}

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("ORION motor control integration");
  if (!wifiControlBegin()) {
    Serial.println("Command link unavailable; drive commands and telemetry disabled");
  }
  safetyBegin();
  motorBegin();
}

void loop() {
  OrionCommand cmd = wifiControlPoll();

  if (cmd == CMD_UNKNOWN) {
    Serial.printf("[%lu ms] RX UNKNOWN packet ignored\n", millis());
  }

  if (safetyIsLocked() && isMotionCommand(cmd) && !lockoutNoticed) {
    Serial.println("LOCKOUT active: motion commands ignored");
    lockoutNoticed = true;
  }

  safetyUpdate(cmd);

  // Motors receive only the command approved by the safety system.
  OrionCommand safeDrive = safetyDriveCommand();
  motorUpdate(safeDrive);

  if (safeDrive != lastDrive) {
    Serial.printf("[%lu ms] DRIVE STATE -> %s\n",
                  millis(), commandName(safeDrive));
    lastDrive = safeDrive;
  }

  // Excavation hardware is not integrated yet, so accepted actions are logged only.
  if ((cmd == CMD_EXCAVATE || cmd == CMD_RESET) && !safetyIsLocked()) {
    Serial.printf("[%lu ms] ACTION %s (logging only; servo module not integrated)\n",
                  millis(), commandName(cmd));
  }

  const unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    char telemetry[96];
    snprintf(telemetry, sizeof(telemetry),
             "TLM:drive=%s;locked=%u;servo=LOG_ONLY;uptime=%lu",
             commandName(safeDrive), safetyIsLocked() ? 1U : 0U,
             static_cast<unsigned long>(now));
    wifiControlSendTelemetry(telemetry);
  }
}
