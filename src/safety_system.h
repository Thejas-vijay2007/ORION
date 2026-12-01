#pragma once
#include <Arduino.h>
#include "wifi_control.h"

void safetyBegin();
void safetyUpdate(OrionCommand incoming);   // call every loop
OrionCommand safetyDriveCommand();          // the ONLY drive command motors may obey
bool safetyIsLocked();                      // true during startup lockout