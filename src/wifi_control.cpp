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

static bool isConfiguredPassword() {
  const size_t length = strlen(AP_PASSWORD);
  return strcmp(AP_PASSWORD, "SET_A_UNIQUE_PASSWORD") != 0 &&
         length >= 8 && length <= 63;
}

bool wifiControlBegin() {
  controlLinkReady = false;
  hasTelemetryClient = false;
  telemetryClientPort = 0;

  if (!isConfiguredPassword()) {
    Serial.println("Wi-Fi startup failed: set a unique AP_PASSWORD (8-63 characters)");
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
    case CMD_UNKNOWN:  return "UNKNOWN";
    default:           return "NONE";
  }
}
