#pragma once
#define STARTUP_LOCKOUT_MS 3000

// Wi-Fi Access Point
#define AP_SSID        "ORION_AP"
#define AP_PASSWORD    "SET_A_UNIQUE_PASSWORD" // Replace with a unique 8-63 character password before AP use

// UDP
#define UDP_PORT       4210          // must match orion_controller.py

// Safety and telemetry
#define FAILSAFE_TIMEOUT_MS 500
#define TELEMETRY_INTERVAL_MS 500 // Telemetry interval; 500 ms gives about 2 updates/second
#define PIN_WARNING_INTERVAL_MS 5000 // Repeat unverified pin-plan warning every 5 seconds

// Drive settings. These are PLACEHOLDER tuning values, not hardware-validated limits.
#define DRIVE_SPEED_PERCENT       35   // Forward/reverse speed; setting range 1..100 %
#define TURN_SPEED_PERCENT        20   // Pivot speed or gentle inner-side speed; setting range 0..100 %
#define ORION_PIVOT_TURNS         1    // 1 = pivot; 0 = gentle turn; setting range 0..1
#define LEFT_INVERT               0    // Reverse left-side electrical direction; setting range 0..1
#define RIGHT_INVERT              0    // Reverse right-side electrical direction; setting range 0..1
#define RAMP_PERCENT_PER_SEC      80   // Speed change rate; setting range 1..100 %/s

// Motor PWM settings requested by the hardware reference; verify on the actual driver.
#define PWM_FREQ_HZ               5000 // Motor PWM frequency; requested value (Hz)
#define PWM_RESOLUTION_BITS       8    // Motor LEDC resolution; requested value (bits)
#define MAX_DUTY_PERCENT          80   // PLACEHOLDER duty ceiling; setting range 1..100 %
