#pragma once

#include "wifi_control.h"

// Arm outputs accept only the safety-approved arm command.
void excavatorBegin();
void excavatorUpdate(OrionCommand safeArm);
void excavatorStopAll();
OrionCommand excavatorState();
