import copy
import ipaddress
import json
import math
import re
import socket
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path


APP_FOLDER = Path(__file__).resolve().parent
SETTINGS_PATH = APP_FOLDER / "orion_settings.json"
SIMULATION_LABEL = "SIMULATED (preset model, not a measurement)"
DRIVE_COMMANDS = {"CMD:FWD", "CMD:REV", "CMD:LEFT", "CMD:RIGHT"}
ARM_COMMANDS = {"CMD:ARM_UP", "CMD:ARM_DOWN"}
REPEAT_COMMANDS = DRIVE_COMMANDS | ARM_COMMANDS
DRIVE_KEY_COMMANDS = DRIVE_COMMANDS
EXCAVATION_KEY_COMMANDS = ARM_COMMANDS
MODE_NAMES = {"DRIVE", "EXCAVATE"}
MODEL_STATES = {"IDLE", "FWD", "REV", "TURN", "ARM_UP", "ARM_DOWN"}

DEFAULT_SETTINGS = {
    "network": {
        "rover_ip": "192.168.4.1",
        "rover_port": 4210,
        "send_interval_ms": 100,
    },
    "keys": {
        "drive": {
            "Up": "CMD:FWD",
            "Down": "CMD:REV",
            "Left": "CMD:LEFT",
            "Right": "CMD:RIGHT",
        },
        "excavation": {
            "Up": "CMD:ARM_UP",
            "Down": "CMD:ARM_DOWN",
        },
        "mode_toggle_key": "e",
        "exit_key": "r",
    },
    "logging": {
        "log_folder": "logs",
        "filename_prefix": "orion_log",
        "logger_interval_s": 5,
    },
    "virtual_logger": {
        "state_presets": {
            "IDLE": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 0.20, "power_w": 2.4},
            "FWD": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 1.20, "power_w": 14.4},
            "REV": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 1.20, "power_w": 14.4},
            "TURN": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 1.80, "power_w": 21.6},
            "ARM_UP": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 1.00, "power_w": 12.0},
            "ARM_DOWN": {"label": "PLACEHOLDER", "bus_voltage_v": 12.0, "current_a": 1.00, "power_w": 12.0},
        },
        "battery_capacity_wh": {"label": "PLACEHOLDER", "value": 100.0},
        "update_interval_ms": 250,
        "reset_key": "F6",
    },
    "ui": {
        "font_size": 12,
        "colors": {
            "background": "#000000",
            "foreground": "#00FF66",
            "accent": "#FFCC00",
            "error": "#FF4040",
            "panel": "#101010",
        },
    },
}


def merge_settings(defaults, overrides, errors, path="settings"):
    """Merge JSON values onto defaults while retaining defaults for wrong types."""
    result = copy.deepcopy(defaults)
    if not isinstance(overrides, dict):
        errors.append(f"{path} must be a JSON object; defaults used")
        return result

    for key, value in overrides.items():
        if key in defaults and isinstance(defaults[key], dict):
            if isinstance(value, dict):
                result[key] = merge_settings(
                    defaults[key], value, errors, f"{path}.{key}"
                )
            else:
                errors.append(f"{path}.{key} must be an object; default used")
        elif key in defaults and not (
            is_number(value)
            if isinstance(defaults[key], (int, float)) and not isinstance(defaults[key], bool)
            else isinstance(value, type(defaults[key]))
        ):
            errors.append(f"{path}.{key} has the wrong type; default used")
        else:
            result[key] = value
    return result


def load_settings_file():
    """Load settings; missing keys use defaults and malformed files do not crash."""
    errors = []
    try:
        with SETTINGS_PATH.open("r", encoding="utf-8") as settings_file:
            loaded = json.load(settings_file)
        settings = merge_settings(DEFAULT_SETTINGS, loaded, errors)
        validate_settings(settings, errors)
        return settings, errors
    except FileNotFoundError:
        errors.append(f"Settings file not found: {SETTINGS_PATH}; defaults used")
        return copy.deepcopy(DEFAULT_SETTINGS), errors
    except (OSError, UnicodeDecodeError, ValueError, OverflowError, RecursionError) as error:
        errors.append(f"Could not read settings: {error}")
        return None, errors


def is_number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def validate_settings(settings, errors):
    """Replace invalid individual values with safe defaults and report each issue."""
    defaults = DEFAULT_SETTINGS

    network = settings.get("network", {})
    for key, low, high in (
        ("rover_port", 1, 65535),
        ("send_interval_ms", 20, 5000),
    ):
        value = network.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            errors.append(f"network.{key} must be an integer from {low} to {high}; default used")
            network[key] = defaults["network"][key]
    rover_ip = network.get("rover_ip")
    try:
        if not isinstance(rover_ip, str) or not rover_ip.strip():
            raise ValueError("not a non-empty string")
        ipaddress.IPv4Address(rover_ip)
    except ValueError:
        errors.append("network.rover_ip must be an IPv4 address; default used")
        network["rover_ip"] = defaults["network"]["rover_ip"]

    key_settings = settings.get("keys", {})
    if not isinstance(key_settings, dict):
        errors.append("keys must be an object; defaults used")
        settings["keys"] = copy.deepcopy(defaults["keys"])
        key_settings = settings["keys"]

    allowed_key_settings = {"drive", "excavation", "mode_toggle_key", "exit_key"}
    for setting_name in list(key_settings):
        if setting_name not in allowed_key_settings:
            errors.append(f"keys.{setting_name} is obsolete or unknown; ignored")
            del key_settings[setting_name]

    for mode_name, allowed_commands in (
            ("drive", DRIVE_KEY_COMMANDS),
            ("excavation", EXCAVATION_KEY_COMMANDS)):
        key_map = key_settings.get(mode_name)
        if not isinstance(key_map, dict):
            errors.append(f"keys.{mode_name} must be an object; defaults used")
            key_settings[mode_name] = copy.deepcopy(defaults["keys"][mode_name])
            key_map = key_settings[mode_name]
        for key, command in list(key_map.items()):
            if (not isinstance(key, str) or not key.strip() or
                    not isinstance(command, str) or command not in allowed_commands):
                errors.append(f"Invalid keys.{mode_name} mapping {key!r}; mapping ignored")
                del key_map[key]
            elif mode_name == "excavation" and key.lower() in {"left", "right"}:
                errors.append(f"keys.excavation.{key} is disabled; left/right do nothing in excavation mode")
                del key_map[key]

    for setting_name in ("mode_toggle_key", "exit_key"):
        key_name = key_settings.get(setting_name)
        if not isinstance(key_name, str) or not key_name.strip():
            errors.append(f"keys.{setting_name} must be a non-empty key name; default used")
            key_settings[setting_name] = defaults["keys"][setting_name]

    logging_settings = settings.get("logging", {})
    for key in ("log_folder", "filename_prefix"):
        value = logging_settings.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"logging.{key} must be a non-empty string; default used")
            logging_settings[key] = defaults["logging"][key]
    prefix = logging_settings["filename_prefix"]
    if Path(prefix).name != prefix or any(char in prefix for char in "<>:\"/\\|?*"):
        errors.append("logging.filename_prefix must be a simple filename prefix; default used")
        logging_settings["filename_prefix"] = defaults["logging"]["filename_prefix"]
    interval = logging_settings.get("logger_interval_s")
    if not is_number(interval) or not 1 <= interval <= 3600:
        errors.append("logging.logger_interval_s must be 1..3600 seconds; default used")
        logging_settings["logger_interval_s"] = defaults["logging"]["logger_interval_s"]

    virtual = settings.get("virtual_logger", {})
    presets = virtual.get("state_presets")
    if not isinstance(presets, dict):
        errors.append("virtual_logger.state_presets must be an object; defaults used")
        virtual["state_presets"] = copy.deepcopy(defaults["virtual_logger"]["state_presets"])
        presets = virtual["state_presets"]
    for state in MODEL_STATES:
        preset = presets.get(state)
        if not isinstance(preset, dict):
            errors.append(f"virtual_logger.state_presets.{state} must be an object; default used")
            presets[state] = copy.deepcopy(defaults["virtual_logger"]["state_presets"][state])
            preset = presets[state]
        preset["label"] = "PLACEHOLDER"
        for key in ("bus_voltage_v", "current_a", "power_w"):
            value = preset.get(key)
            if not is_number(value) or value < 0:
                errors.append(f"virtual_logger.state_presets.{state}.{key} must be non-negative; default used")
                preset[key] = defaults["virtual_logger"]["state_presets"][state][key]
    capacity = virtual.get("battery_capacity_wh")
    if not isinstance(capacity, dict):
        errors.append("virtual_logger.battery_capacity_wh must be an object; default used")
        virtual["battery_capacity_wh"] = copy.deepcopy(defaults["virtual_logger"]["battery_capacity_wh"])
        capacity = virtual["battery_capacity_wh"]
    capacity["label"] = "PLACEHOLDER"
    if not is_number(capacity.get("value")) or capacity["value"] <= 0:
        errors.append("virtual_logger.battery_capacity_wh.value must be greater than zero; default used")
        capacity["value"] = defaults["virtual_logger"]["battery_capacity_wh"]["value"]
    update_interval = virtual.get("update_interval_ms")
    if (isinstance(update_interval, bool) or not isinstance(update_interval, int)
            or not 50 <= update_interval <= 5000):
        errors.append("virtual_logger.update_interval_ms must be 50..5000 ms; default used")
        virtual["update_interval_ms"] = defaults["virtual_logger"]["update_interval_ms"]
    if not isinstance(virtual.get("reset_key"), str) or not virtual["reset_key"].strip():
        errors.append("virtual_logger.reset_key must be a non-empty key name; default used")
        virtual["reset_key"] = defaults["virtual_logger"]["reset_key"]

    special_keys = [
        key_settings["mode_toggle_key"].lower(),
        key_settings["exit_key"].lower(),
        virtual["reset_key"].lower(),
    ]
    if (len(set(special_keys)) != len(special_keys) or
            any(key in {"f5", "escape"} for key in special_keys)):
        errors.append("Mode, exit, and logger reset keys must be distinct and not reserved; defaults used")
        key_settings["mode_toggle_key"] = defaults["keys"]["mode_toggle_key"]
        key_settings["exit_key"] = defaults["keys"]["exit_key"]
        virtual["reset_key"] = defaults["virtual_logger"]["reset_key"]

    reserved_keys = {
        key_settings["mode_toggle_key"].lower(),
        key_settings["exit_key"].lower(),
        virtual["reset_key"].lower(),
        "f5", "escape",
    }
    for mode_name in ("drive", "excavation"):
        for key in list(key_settings[mode_name]):
            if key.lower() in reserved_keys:
                errors.append(f"keys.{mode_name}.{key} conflicts with a reserved application key; mapping ignored")
                del key_settings[mode_name][key]

    ui = settings.get("ui", {})
    font_size = ui.get("font_size")
    if isinstance(font_size, bool) or not isinstance(font_size, int) or not 8 <= font_size <= 48:
        errors.append("ui.font_size must be 8..48; default used")
        ui["font_size"] = defaults["ui"]["font_size"]
    colors = ui.get("colors")
    if not isinstance(colors, dict):
        errors.append("ui.colors must be an object; defaults used")
        ui["colors"] = copy.deepcopy(defaults["ui"]["colors"])
    else:
        for name, default_color in defaults["ui"]["colors"].items():
            color = colors.get(name)
            if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                errors.append(f"ui.colors.{name} must be a six-digit hex color; default used")
                colors[name] = default_color


class OrionController:
    def __init__(self, root):
        self.root = root
        self.settings, self.settings_errors = load_settings_file()
        if self.settings is None:
            self.settings = copy.deepcopy(DEFAULT_SETTINGS)

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.logfile = None
        self.closed = False
        self.pressed = []
        self.pressed_actions = set()
        self.keys_down = set()
        self.blocked_until_release = set()
        self.was_driving = False
        self.last_drive_command = None
        self.mode = "DRIVE"
        self.telemetry_mode = None
        self.mode_disagree_since = None
        self.mode_mismatch = False
        self.pending_mode_target = None
        self.pending_mode_command = None
        self.mode_command_attempts = 0
        self.next_mode_retry_at = None

        self.virtual_state = "IDLE"
        self.bus_voltage_v = 0.0
        self.energy_wh = 0.0
        self.elapsed_seconds = 0.0
        self.current_a = 0.0
        self.power_w = 0.0
        now = time.monotonic()
        self.last_energy_update = now
        self.last_periodic_log = now
        self.telemetry_started_at = now
        self.last_telemetry_at = None
        self.telemetry_seen = False
        self.telemetry_lost = False
        self.telemetry_locked = None

        self._build_ui()
        self._open_logfile()
        for error in self.settings_errors:
            self.log(f"SETTINGS ERROR: {error}")

        network = self.settings["network"]
        self.log(f"Controller started. Target {network['rover_ip']}:{network['rover_port']}")
        self.send("CMD:STOP")
        self._start_mode_confirmation("DRIVE", "CMD:RESET")
        self.refresh_virtual_logger()

        root.bind_all("<KeyPress>", self.on_press)
        root.bind_all("<KeyRelease>", self.on_release)
        root.bind("<FocusOut>", self.on_focus_out)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.focus_force()
        self.tick()
        self.logger_tick()
        self.text.configure(takefocus=0)

    def _build_ui(self):
        self.root.title("ORION Ground Control")
        self.root.geometry("1280x820")

        self.header = tk.Label(self.root, text="ORION GROUND CONTROL",
                               font=("Consolas", 20, "bold"))
        self.header.pack(pady=(10, 4))
        self.dashboard = tk.Frame(self.root)
        self.dashboard.pack(fill="x", padx=14, pady=8)
        self.control_panel = tk.Frame(self.dashboard)
        self.control_panel.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self.status = tk.Label(self.control_panel, text="STATUS: IDLE", font=("Consolas", 16, "bold"))
        self.status.pack(anchor="w", pady=4)
        self.mode_banner = tk.Label(self.control_panel, text="MODE: DRIVE",
                                    font=("Consolas", 22, "bold"))
        self.mode_banner.pack(anchor="w", pady=4)
        self.telemetry_status = tk.Label(self.control_panel, text="TELEMETRY WAITING",
                                         font=("Consolas", 12, "bold"))
        self.telemetry_status.pack(anchor="w", pady=3)
        self.instructions = tk.Label(self.control_panel, text="",
                                     font=("Consolas", 10), wraplength=460, justify="left")
        self.instructions.pack(anchor="w", pady=4)

        self.logger_frame = tk.LabelFrame(self.dashboard, text="VIRTUAL ENERGY MODEL",
                                          font=("Consolas", 12, "bold"), padx=12, pady=8)
        self.logger_frame.pack(side="right", fill="both", expand=True)
        self.simulation_warning = tk.Label(
            self.logger_frame, text=SIMULATION_LABEL,
            font=("Consolas", 13, "bold"), wraplength=580, justify="left"
        )
        self.simulation_warning.grid(row=0, column=0, columnspan=2,
                                     sticky="w", pady=(0, 4))

        self.logger_values = {}
        rows = (
            ("State", "state"),
            ("Bus voltage", "voltage"),
            ("Current", "current"),
            ("Power", "power"),
            ("Energy used", "energy"),
            ("Elapsed", "elapsed"),
            ("Battery capacity", "capacity"),
            ("Battery remaining", "battery"),
        )
        for row, (label_text, key) in enumerate(rows):
            tk.Label(self.logger_frame, text=f"{label_text}:",
                     font=("Consolas", 14, "bold")).grid(row=row + 1, column=0,
                                                           sticky="w", padx=(0, 12), pady=2)
            value = tk.Label(self.logger_frame, text="--", font=("Consolas", 14, "bold"))
            value.grid(row=row + 1, column=1, sticky="w", pady=2)
            self.logger_values[key] = value
        self.logger_frame.columnconfigure(1, weight=1)

        log_frame = tk.LabelFrame(self.root, text="EVENT AND MODEL LOG",
                                  font=("Consolas", 12, "bold"))
        log_frame.pack(fill="both", expand=True, padx=14, pady=(4, 12))
        self.text = tk.Text(log_frame, font=("Consolas", 12), state="disabled",
                            wrap="none", height=14)
        scroll = tk.Scrollbar(log_frame, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        self._apply_theme()

    def _apply_theme(self):
        ui = self.settings["ui"]
        colors = ui["colors"]
        size = ui["font_size"]
        background = colors["background"]
        foreground = colors["foreground"]

        self.root.configure(bg=background)
        self.dashboard.configure(bg=background)
        self.control_panel.configure(bg=background)
        for child in self.root.winfo_children():
            if isinstance(child, tk.LabelFrame) and child is not self.logger_frame:
                child.configure(bg=background, fg=foreground)
        self.header.configure(bg=background, fg=foreground,
                              font=("Consolas", size + 8, "bold"))
        self.status.configure(bg=background, font=("Consolas", size + 4, "bold"))
        self.instructions.configure(bg=background, fg=foreground,
                                   font=("Consolas", max(11, size)), wraplength=460)
        self.logger_frame.configure(bg=colors["panel"], fg=foreground,
                                    font=("Consolas", size, "bold"))
        self.simulation_warning.configure(bg=colors["panel"], fg=colors["error"],
                                           font=("Consolas", max(13, size + 2), "bold"),
                                           wraplength=580)
        for child in self.logger_frame.winfo_children():
            if isinstance(child, tk.Label) and child not in self.logger_values.values():
                if child is not self.simulation_warning:
                    child.configure(bg=colors["panel"], fg=foreground,
                                   font=("Consolas", max(13, size + 2), "bold"))
        for value in self.logger_values.values():
            value.configure(bg=colors["panel"], fg=foreground,
                            font=("Consolas", max(13, size + 2), "bold"))
        self.text.configure(bg=background, fg=foreground,
                            insertbackground=foreground,
                            font=("Consolas", max(11, size)))
        self._refresh_instructions()
        self._refresh_status_theme()
        self._refresh_mode_banner()
        self._refresh_telemetry_theme()

    def _refresh_instructions(self):
        keys = self.settings["keys"]
        self.instructions.configure(
            text=(f"Drive: arrows | Excavation: Up/Down arm | "
                  f"{keys['mode_toggle_key']} toggles mode | {keys['exit_key']} returns to DRIVE "
                  f"| {self.settings['virtual_logger']['reset_key']} resets model energy | "
                  f"F5 reloads | Esc quits")
        )

    def _refresh_status_theme(self):
        colors = self.settings["ui"]["colors"]
        color = colors["accent"] if self.was_driving else colors["foreground"]
        self.status.configure(bg=colors["background"], fg=color)

    def _refresh_telemetry_theme(self):
        colors = self.settings["ui"]["colors"]
        if self.telemetry_lost or self.telemetry_locked:
            color = colors["error"]
        elif not self.telemetry_seen:
            color = colors["accent"]
        else:
            color = colors["foreground"]
        self.telemetry_status.configure(
            bg=colors["background"], fg=color,
            font=("Consolas", self.settings["ui"]["font_size"], "bold")
        )

    def _refresh_mode_banner(self):
        colors = self.settings["ui"]["colors"]
        if self.mode_mismatch:
            text = "MODE MISMATCH"
            color = colors["error"]
        else:
            shown_mode = self.telemetry_mode or self.mode
            if shown_mode == "EXCAVATE":
                text = "MODE: EXCAVATION (Up/Down = arm)"
            else:
                text = "MODE: DRIVE"
            color = colors["foreground"]
        self.mode_banner.configure(
            text=text, bg=colors["background"], fg=color,
            font=("Consolas", self.settings["ui"]["font_size"] + 8, "bold")
        )

    def _log_path(self, settings):
        folder = Path(settings["logging"]["log_folder"])
        if not folder.is_absolute():
            folder = APP_FOLDER / folder
        filename = (
            f"{settings['logging']['filename_prefix']}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        )
        return folder / filename

    def _create_logfile(self, settings):
        try:
            log_path = self._log_path(settings)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            return log_path.open("a", encoding="utf-8"), None
        except OSError as error:
            return None, f"Could not open log file: {error}"

    def _open_logfile(self):
        self.logfile, error = self._create_logfile(self.settings)
        if error:
            self._append_log_panel(f"LOG FILE ERROR: {error}")

    def _append_log_panel(self, message):
        if SIMULATION_LABEL not in message:
            message = f"{SIMULATION_LABEL} | {message}"
        line = f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {message}"
        self.text.configure(state="normal")
        self.text.insert("end", line + "\n")
        self.text.see("end")
        self.text.configure(state="disabled")
        return line

    def log(self, message):
        line = self._append_log_panel(message)
        if self.logfile is not None:
            try:
                self.logfile.write(line + "\n")
                self.logfile.flush()
            except OSError as error:
                self.logfile = None
                self._append_log_panel(f"LOG FILE ERROR: {error}")

    def _active_key_map(self):
        map_name = "excavation" if self.mode == "EXCAVATE" else "drive"
        return self.settings["keys"][map_name]

    def _normalized_key(self, key):
        key_map = self._active_key_map()
        if key in key_map:
            return key
        lowered = key.lower()
        for configured_key in key_map:
            if configured_key.lower() == lowered:
                return configured_key
        return None

    def _command_for_key(self, key):
        configured_key = self._normalized_key(key)
        if configured_key is None:
            return None, None
        return configured_key, self._active_key_map().get(configured_key)

    def _clear_held_keys(self, block_until_release=True):
        if block_until_release:
            self.blocked_until_release.update(self.keys_down)
        self.pressed.clear()
        self.pressed_actions.clear()
        self.was_driving = False
        self.last_drive_command = None
        self.status.configure(text="STATUS: IDLE")
        self._refresh_status_theme()

    def _start_mode_confirmation(self, target_mode, command):
        self.pending_mode_target = target_mode
        self.pending_mode_command = command
        self.mode_command_attempts = 0
        self.next_mode_retry_at = time.monotonic()
        self._send_mode_retry_if_due()

    def _send_mode_retry_if_due(self, now=None):
        if self.pending_mode_command is None:
            return
        if now is None:
            now = time.monotonic()
        if now < self.next_mode_retry_at:
            return
        if self.mode_command_attempts >= 5:
            self.log(f"MODE NOT CONFIRMED after 5 attempts: {self.pending_mode_target}")
            self.pending_mode_command = None
            self.pending_mode_target = None
            self.next_mode_retry_at = None
            return

        self.send(self.pending_mode_command)
        self.mode_command_attempts += 1
        self.next_mode_retry_at = now + 0.2

    def _change_mode(self, new_mode, command, force_reset=False):
        changed = new_mode != self.mode
        if changed or force_reset:
            self._clear_held_keys(block_until_release=True)
            self.send("CMD:STOP")

        self.mode = new_mode
        self._refresh_mode_banner()
        self._start_mode_confirmation(new_mode, command)

    def _toggle_mode(self):
        if self.mode == "DRIVE":
            self._change_mode("EXCAVATE", "CMD:EXCAVATE")
        else:
            self._change_mode("DRIVE", "CMD:RESET")

    def _update_mode_mismatch(self, now=None):
        if now is None:
            now = time.monotonic()
        if self.telemetry_mode is None or self.telemetry_mode == self.mode:
            if self.mode_mismatch:
                self.log(f"MODE SYNCED: {self.mode}")
            self.mode_disagree_since = None
            self.mode_mismatch = False
        else:
            if self.mode_disagree_since is None:
                self.mode_disagree_since = now
            elif now - self.mode_disagree_since >= 1.0 and not self.mode_mismatch:
                self.mode_mismatch = True
                self.log(
                    f"MODE MISMATCH: controller={self.mode} rover={self.telemetry_mode}"
                )
        self._refresh_mode_banner()

    def _set_virtual_state_from_command(self, command):
        state_by_command = {
            "CMD:STOP": "IDLE",
            "CMD:RESET": "IDLE",
            "CMD:EXCAVATE": "IDLE",
            "CMD:FWD": "FWD",
            "CMD:REV": "REV",
            "CMD:LEFT": "TURN",
            "CMD:RIGHT": "TURN",
            "CMD:ARM_UP": "ARM_UP",
            "CMD:ARM_DOWN": "ARM_DOWN",
        }
        if command not in state_by_command:
            return
        self._integrate_virtual_energy()
        self.virtual_state = state_by_command[command]
        self._apply_virtual_state_preset()

    def _apply_virtual_state_preset(self):
        preset = self.settings["virtual_logger"]["state_presets"][self.virtual_state]
        self.bus_voltage_v = preset["bus_voltage_v"]
        self.current_a = preset["current_a"]
        self.power_w = preset["power_w"]

    def send(self, command, quiet=False):
        network = self.settings["network"]
        try:
            self.sock.sendto(command.encode("ascii"),
                             (network["rover_ip"], network["rover_port"]))
            self._set_virtual_state_from_command(command)
            if not quiet:
                self.log(f"TX {command}")
            return True
        except (OSError, UnicodeEncodeError) as error:
            self.log(f"SEND ERROR: {error}")
            return False

    @staticmethod
    def parse_telemetry(message):
        if not message.startswith("TLM:"):
            return None
        fields = {}
        known_fields = {"drive", "locked", "mode", "arm", "uptime"}
        for part in message[4:].split(";"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            if key in known_fields:
                fields[key] = value

        if not fields:
            return None
        if "drive" in fields and fields["drive"] not in {
                "STOP", "FWD", "REV", "LEFT", "RIGHT", "UNKNOWN"}:
            return None
        if "locked" in fields and fields["locked"] not in {"0", "1"}:
            return None
        if "mode" in fields and fields["mode"] not in MODE_NAMES:
            return None
        if "arm" in fields and fields["arm"] not in {"IDLE", "UP", "DOWN"}:
            return None
        if "uptime" in fields and not fields["uptime"].isdigit():
            return None
        return fields

    def poll_telemetry(self):
        while True:
            try:
                packet, sender = self.sock.recvfrom(512)
            except BlockingIOError:
                break
            except OSError as error:
                self.log(f"TELEMETRY RECEIVE ERROR: {error}")
                break

            network = self.settings["network"]
            if sender[0] != network["rover_ip"] or sender[1] != network["rover_port"]:
                continue

            try:
                message = packet.decode("ascii").strip()
            except UnicodeDecodeError:
                self.log("RX invalid telemetry encoding ignored")
                continue

            fields = self.parse_telemetry(message)
            if fields is None:
                continue

            if self.telemetry_lost:
                self.log("TELEMETRY RESTORED")
            self.telemetry_seen = True
            self.telemetry_lost = False
            self.last_telemetry_at = time.monotonic()
            self.telemetry_mode = fields.get("mode")
            if (self.pending_mode_command is not None and
                    self.telemetry_mode == self.pending_mode_target):
                self.log(f"MODE CONFIRMED: {self.telemetry_mode}")
                self.pending_mode_command = None
                self.pending_mode_target = None
                self.next_mode_retry_at = None
            self._update_mode_mismatch(self.last_telemetry_at)

            locked_value = fields.get("locked")
            self.telemetry_locked = (None if locked_value is None
                                     else locked_value == "1")
            locked_text = ("UNKNOWN" if self.telemetry_locked is None
                           else "YES" if self.telemetry_locked else "NO")
            self.telemetry_status.configure(
                text=(f"ROVER: drive={fields.get('drive', 'UNKNOWN')} "
                      f"| locked={locked_text} "
                      f"| mode={fields.get('mode', 'UNKNOWN')} "
                      f"| arm={fields.get('arm', 'UNKNOWN')} "
                      f"| uptime={fields.get('uptime', '?')} ms")
            )
            self._refresh_telemetry_theme()
            self.log(f"RX {message}")

    def check_telemetry_timeout(self):
        reference_time = (self.last_telemetry_at if self.last_telemetry_at is not None
                          else self.telemetry_started_at)
        if time.monotonic() - reference_time >= 2.0:
            if not self.telemetry_lost:
                self.telemetry_lost = True
                self.telemetry_status.configure(text="LINK LOST")
                self._refresh_telemetry_theme()
                self.log("LINK LOST: no telemetry received for 2 seconds")
        elif not self.telemetry_seen:
            self.telemetry_status.configure(text="TELEMETRY WAITING")
            self._refresh_telemetry_theme()

    def on_press(self, event):
        key = event.keysym
        physical_key = key.lower()
        if physical_key in self.blocked_until_release or physical_key in self.keys_down:
            return
        self.keys_down.add(physical_key)

        keys = self.settings["keys"]
        if physical_key == "f5":
            self.reload_settings()
            return
        if physical_key == "escape":
            self.quit()
            return
        if physical_key == self.settings["virtual_logger"]["reset_key"].lower():
            self.reset_virtual_logger()
            return
        if physical_key == keys["mode_toggle_key"].lower():
            self._toggle_mode()
            return
        if physical_key == keys["exit_key"].lower():
            self._change_mode("DRIVE", "CMD:RESET", force_reset=True)
            return

        configured_key, command = self._command_for_key(key)
        if command is None:
            return

        if command in REPEAT_COMMANDS:
            if configured_key not in self.pressed:
                self.pressed.append(configured_key)
        elif configured_key not in self.pressed_actions:
            self.pressed_actions.add(configured_key)
            self.send(command)

    def on_release(self, event):
        physical_key = event.keysym.lower()
        self.keys_down.discard(physical_key)
        self.blocked_until_release.discard(physical_key)
        configured_key, _ = self._command_for_key(event.keysym)
        if configured_key in self.pressed:
            was_active = self.pressed and self.pressed[-1] == configured_key
            self.pressed.remove(configured_key)
            if was_active and self.was_driving:
                self.send("CMD:STOP")
                self.was_driving = False
                self.last_drive_command = None
                self.status.configure(text="STATUS: IDLE")
                self._refresh_status_theme()
        self.pressed_actions.discard(configured_key)

    def on_focus_out(self, event):
        had_held_keys = bool(self.keys_down or self.pressed or self.pressed_actions)
        self._clear_held_keys(block_until_release=True)
        self.keys_down.clear()
        self.send("CMD:STOP")
        if had_held_keys:
            self.log("Window lost focus: held keys cleared")

    def tick(self):
        if self.closed:
            return
        self.poll_telemetry()
        self.check_telemetry_timeout()
        now = time.monotonic()
        self._send_mode_retry_if_due(now)
        self._update_mode_mismatch(now)
        if self.pressed:
            key = self.pressed[-1]
            command = self._active_key_map().get(key)
            if command in REPEAT_COMMANDS:
                quiet = self.was_driving and command == self.last_drive_command
                if self.send(command, quiet=quiet):
                    self.was_driving = True
                    self.last_drive_command = command
                    self.status.configure(text=f"STATUS: {command}")
                    self._refresh_status_theme()
        elif self.was_driving:
            self.send("CMD:STOP")
            self.was_driving = False
            self.last_drive_command = None
            self.status.configure(text="STATUS: IDLE")
            self._refresh_status_theme()

        self.root.after(self.settings["network"]["send_interval_ms"], self.tick)

    def logger_tick(self):
        if self.closed:
            return
        now = time.monotonic()
        self._integrate_virtual_energy(now)
        virtual = self.settings["virtual_logger"]
        self.refresh_virtual_logger()

        log_interval = self.settings["logging"]["logger_interval_s"]
        if now - self.last_periodic_log >= log_interval:
            self.log(self._simulation_log_line())
            self.last_periodic_log = now

        self.root.after(virtual["update_interval_ms"], self.logger_tick)

    def _integrate_virtual_energy(self, now=None):
        if now is None:
            now = time.monotonic()
        dt = max(0.0, now - self.last_energy_update)
        self.last_energy_update = now
        self.elapsed_seconds += dt
        self.energy_wh += self.power_w * dt / 3600.0

    def _simulation_log_line(self):
        battery_percent = self._battery_percent()
        elapsed = self._format_elapsed(self.elapsed_seconds)
        return (
            f"{SIMULATION_LABEL} | state={self.virtual_state} "
            f"voltage=PLACEHOLDER {self.bus_voltage_v:.2f} V "
            f"current=PLACEHOLDER {self.current_a:.2f} A "
            f"power=PLACEHOLDER {self.power_w:.2f} W "
            f"energy=PLACEHOLDER {self.energy_wh:.4f} Wh "
            f"elapsed=PLACEHOLDER {elapsed} "
            f"capacity=PLACEHOLDER {self.settings['virtual_logger']['battery_capacity_wh']['value']:.1f} Wh "
            f"battery=PLACEHOLDER {battery_percent:.1f}%"
        )

    def _battery_percent(self):
        capacity = self.settings["virtual_logger"]["battery_capacity_wh"]["value"]
        return max(0.0, min(100.0, 100.0 * (1.0 - self.energy_wh / capacity)))

    @staticmethod
    def _format_elapsed(seconds):
        total_seconds = max(0, int(seconds))
        hours, remainder = divmod(total_seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def refresh_virtual_logger(self):
        virtual = self.settings["virtual_logger"]
        self.logger_values["state"].configure(text=self.virtual_state)
        self.logger_values["voltage"].configure(text=f"PLACEHOLDER {self.bus_voltage_v:.2f} V")
        self.logger_values["current"].configure(text=f"PLACEHOLDER {self.current_a:.2f} A")
        self.logger_values["power"].configure(text=f"PLACEHOLDER {self.power_w:.2f} W")
        self.logger_values["energy"].configure(text=f"PLACEHOLDER {self.energy_wh:.4f} Wh")
        self.logger_values["elapsed"].configure(
            text=f"PLACEHOLDER {self._format_elapsed(self.elapsed_seconds)}")
        self.logger_values["capacity"].configure(
            text=f"PLACEHOLDER {virtual['battery_capacity_wh']['value']:.1f} Wh")
        self.logger_values["battery"].configure(
            text=f"PLACEHOLDER {self._battery_percent():.1f}%")

    def reset_virtual_logger(self):
        self.energy_wh = 0.0
        self.elapsed_seconds = 0.0
        self._apply_virtual_state_preset()
        now = time.monotonic()
        self.last_energy_update = now
        self.last_periodic_log = now
        self.refresh_virtual_logger()
        self.log("Virtual logger reset; last-command state retained")

    def reload_settings(self):
        new_settings, errors = load_settings_file()
        if new_settings is None:
            for error in errors:
                self.log(f"SETTINGS ERROR: {error}; current settings retained")
            return

        old_network = self.settings["network"]
        new_network = new_settings["network"]
        network_changed = (old_network["rover_ip"] != new_network["rover_ip"] or
                           old_network["rover_port"] != new_network["rover_port"])
        if network_changed:
            # Stop the previous target before changing the destination.
            self.send("CMD:STOP")
        self._clear_held_keys(block_until_release=True)

        old_logging = self.settings["logging"]
        new_logging = new_settings["logging"]
        replace_log = (old_logging["log_folder"] != new_logging["log_folder"] or
                       old_logging["filename_prefix"] != new_logging["filename_prefix"])
        new_logfile = self.logfile
        log_open_error = None
        if replace_log:
            new_logfile, log_open_error = self._create_logfile(new_settings)
            if log_open_error:
                new_settings["logging"]["log_folder"] = old_logging["log_folder"]
                new_settings["logging"]["filename_prefix"] = old_logging["filename_prefix"]

        self.settings = new_settings
        if network_changed:
            self.telemetry_started_at = time.monotonic()
            self.last_telemetry_at = None
            self.telemetry_seen = False
            self.telemetry_lost = False
            self.telemetry_locked = None
            self.telemetry_mode = None
            self.mode_disagree_since = None
            self.mode_mismatch = False
            self.telemetry_status.configure(text="TELEMETRY WAITING")
            self._refresh_telemetry_theme()
            self.pending_mode_command = None
            self.pending_mode_target = None
            self.next_mode_retry_at = None
            # Register with the new rover, then synchronize the current mode.
            self.send("CMD:STOP")
            mode_command = "CMD:EXCAVATE" if self.mode == "EXCAVATE" else "CMD:RESET"
            self._start_mode_confirmation(self.mode, mode_command)
        else:
            self.send("CMD:STOP")
        self._apply_theme()
        self._apply_virtual_state_preset()
        self.refresh_virtual_logger()
        self.last_energy_update = time.monotonic()

        if replace_log and new_logfile is not None:
            old_logfile = self.logfile
            self.logfile = new_logfile
            if old_logfile is not None:
                old_logfile.close()
        if log_open_error:
            self.log(f"LOG FILE ERROR: {log_open_error}; previous log retained")

        for error in errors:
            self.log(f"SETTINGS ERROR: {error}")
        self.log("Settings reloaded")

    def quit(self):
        if self.closed:
            return
        self.send("CMD:STOP")
        self.log("Controller closed.")
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass
        if self.logfile is not None:
            self.logfile.close()
            self.logfile = None
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    OrionController(root)
    root.mainloop()
