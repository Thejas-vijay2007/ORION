#include "wifi_control.h"
#include "config.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <cstring>

static WiFiUDP udp;
static IPAddress telemetryClientIp;
static uint16_t telemetryClientPort = 0;
static bool hasTelemetryClient = false;
static bool controlLinkReady = false;
static bool apPasswordNeedsChange = false;
static bool apPasswordWarningPrinted = false;
static unsigned long lastApPasswordWarningMs = 0;

static const char* const AP_PASSWORD_PLACEHOLDER =
    "ORION_CHANGE_BEFORE_PUBLIC_REPO";

static bool isConfiguredPassword() {
  const size_t length = strlen(AP_PASSWORD);
  apPasswordNeedsChange = strcmp(AP_PASSWORD, AP_PASSWORD_PLACEHOLDER) == 0;
  return !apPasswordNeedsChange && length >= 8 && length <= 63;
}

static void printApPasswordWarningIfDue(bool force) {
  if (!apPasswordNeedsChange) return;

  const unsigned long now = millis();
  if (force || !apPasswordWarningPrinted ||
      (now - lastApPasswordWarningMs) >= PIN_WARNING_INTERVAL_MS) {
    Serial.println("AP disabled: change AP_PASSWORD in config.h");
    apPasswordWarningPrinted = true;
    lastApPasswordWarningMs = now;
  }
}

bool wifiControlBegin() {
  controlLinkReady = false;
  hasTelemetryClient = false;
  telemetryClientPort = 0;

  if (!isConfiguredPassword()) {
    printApPasswordWarningIfDue(true);
    if (!apPasswordNeedsChange) {
      Serial.println("Wi-Fi startup failed: AP_PASSWORD must be 8-63 characters");
    }
    return false;
  }
  if (!WiFi.mode(WIFI_AP)) {
    Serial.println("Wi-Fi startup failed: could not enable AP mode");
    return false;
  }
  if (!WiFi.softAP(AP_SSID, AP_PASSWORD)) {
    Serial.println("Wi-Fi startup failed: softAP could not start");
    return false;
  }
  if (udp.begin(UDP_PORT) != 1) {
    Serial.println("Wi-Fi startup failed: UDP listener could not bind");
    WiFi.softAPdisconnect(true);
    return false;
  }

  controlLinkReady = true;
  Serial.printf("AP started: %s | IP: %s | UDP port: %d\n",
                AP_SSID, WiFi.softAPIP().toString().c_str(), UDP_PORT);
  return true;
}

OrionCommand wifiControlPoll() {
  if (apPasswordNeedsChange) {
    printApPasswordWarningIfDue(false);
    return CMD_NONE;
  }
  if (!controlLinkReady) return CMD_NONE;
  int size = udp.parsePacket();
  if (size <= 0) return CMD_NONE;

  char buf[32];
  if (size > static_cast<int>(sizeof(buf))) {
    udp.flush();
    return CMD_UNKNOWN;
  }
  int len = udp.read(buf, sizeof(buf));
  if (len != size) {
    udp.flush();
    return CMD_UNKNOWN;
  }

  OrionCommand command = CMD_UNKNOWN;
  if (len == sizeof("CMD:STOP") - 1 && memcmp(buf, "CMD:STOP", sizeof("CMD:STOP") - 1) == 0) command = CMD_STOP;
  else if (len == sizeof("CMD:FWD") - 1 && memcmp(buf, "CMD:FWD", sizeof("CMD:FWD") - 1) == 0) command = CMD_FWD;
  else if (len == sizeof("CMD:REV") - 1 && memcmp(buf, "CMD:REV", sizeof("CMD:REV") - 1) == 0) command = CMD_REV;
  else if (len == sizeof("CMD:LEFT") - 1 && memcmp(buf, "CMD:LEFT", sizeof("CMD:LEFT") - 1) == 0) command = CMD_LEFT;
  else if (len == sizeof("CMD:RIGHT") - 1 && memcmp(buf, "CMD:RIGHT", sizeof("CMD:RIGHT") - 1) == 0) command = CMD_RIGHT;
  else if (len == sizeof("CMD:EXCAVATE") - 1 && memcmp(buf, "CMD:EXCAVATE", sizeof("CMD:EXCAVATE") - 1) == 0) command = CMD_EXCAVATE;
  else if (len == sizeof("CMD:RESET") - 1 && memcmp(buf, "CMD:RESET", sizeof("CMD:RESET") - 1) == 0) command = CMD_RESET;
  else if (len == sizeof("CMD:ARM_UP") - 1 && memcmp(buf, "CMD:ARM_UP", sizeof("CMD:ARM_UP") - 1) == 0) command = CMD_ARM_UP;
  else if (len == sizeof("CMD:ARM_DOWN") - 1 && memcmp(buf, "CMD:ARM_DOWN", sizeof("CMD:ARM_DOWN") - 1) == 0) command = CMD_ARM_DOWN;

  // Telemetry goes only to a client that sent a recognised command packet.
  if (command != CMD_UNKNOWN) {
    telemetryClientIp = udp.remoteIP();
    telemetryClientPort = udp.remotePort();
    hasTelemetryClient = telemetryClientPort != 0;
  }
  return command;
}

bool wifiControlSendTelemetry(const char* message) {
  if (!controlLinkReady || !hasTelemetryClient || message == nullptr) return false;
  if (udp.beginPacket(telemetryClientIp, telemetryClientPort) != 1) return false;
  udp.print(message);
  return udp.endPacket() == 1;
}

const char* commandName(OrionCommand c) {
  switch (c) {
    case CMD_STOP:     return "STOP";
    case CMD_FWD:      return "FWD";
    case CMD_REV:      return "REV";
    case CMD_LEFT:     return "LEFT";
    case CMD_RIGHT:    return "RIGHT";
    case CMD_EXCAVATE: return "EXCAVATE";
    case CMD_RESET:    return "RESET";
    case CMD_ARM_UP:   return "ARM_UP";
    case CMD_ARM_DOWN: return "ARM_DOWN";
    case CMD_UNKNOWN:  return "UNKNOWN";
    default:           return "NONE";
  }
}
