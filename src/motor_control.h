#pragma once

#include <Arduino.h>
#include "wifi_control.h"

// Motor commands must come from safetyDriveCommand(), never from raw input.
void motorBegin();
void motorUpdate(OrionCommand safeDrive);
void motorStopAll();
