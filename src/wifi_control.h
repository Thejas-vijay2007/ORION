#pragma once
#include <Arduino.h>

enum OrionCommand {
  CMD_NONE = 0,   // nothing received this pass
  CMD_STOP,
  CMD_FWD,
  CMD_REV,
  CMD_LEFT,
  CMD_RIGHT,
  CMD_EXCAVATE,
  CMD_RESET,
  CMD_UNKNOWN,    // packet received but not recognised
  CMD_ARM_UP,
  CMD_ARM_DOWN
};

bool wifiControlBegin(); // false when the AP or UDP command link could not start
OrionCommand wifiControlPoll();        // non-blocking; returns CMD_NONE if idle
bool wifiControlSendTelemetry(const char* message); // replies to latest valid command sender
const char* commandName(OrionCommand c);
