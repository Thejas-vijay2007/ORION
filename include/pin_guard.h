#pragma once

// Shared pin-plan validation and output-enable gate for actuator modules.
void pinGuardBegin();
void pinGuardUpdate();
bool pinGuardOutputsAllowed();
