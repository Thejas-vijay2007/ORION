#pragma once
#include <Arduino.h>
#include "wifi_control.h"

void safetyBegin();
void safetyUpdate(OrionCommand incoming);   // call every loop
OrionCommand safetyDriveCommand();          // the ONLY drive command motors may obey
OrionCommand safetyArmCommand();            // the ONLY arm command excavation code may obey
bool safetyIsExcavationMode();              // true when arm commands are permitted
bool safetyIsLocked();                      // true during startup lockout
