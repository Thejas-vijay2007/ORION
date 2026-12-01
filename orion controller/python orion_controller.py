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
SIMULATION_LABEL = "SIMULATED (preset model, not a measurement) — NOT REAL MEASUREMENTS"
DRIVE_COMMANDS = {"CMD:FWD", "CMD:REV", "CMD:LEFT", "CMD:RIGHT"}
MODEL_STATES = {"IDLE", "FWD", "REV", "TURN", "EXCAVATE"}

DEFAULT_SETTINGS = {
    "network": {
        "rover_ip": "192.168.4.1",
        "rover_port": 4210,
        "send_interval_ms": 100,
    },
    "keys": {
        "Up": "CMD:FWD",
        "Down": "CMD:REV",
        "Left": "CMD:LEFT",
        "Right": "CMD:RIGHT",
        "e": "CMD:EXCAVATE",
        "r": "CMD:RESET",
    },
    "logging": {
        "log_folder": "logs",
        "filename_prefix": "orion_log",
        "logger_interval_s": 5,
    },
    "virtual_logger": {
        "placeholder_notice": (
            "PLACEHOLDER PRESETS: replace these display-model values with team-approved "
            "simulation values. They are not hardware specifications."
        ),
        "bus_voltage_v": 12.0,
        "current_a": {
            "IDLE": 0.20,
            "FWD": 1.20,
            "REV": 1.20,
            "TURN": 1.80,
            "EXCAVATE": 1.00,
        },
        "terrain_load_factor": 1.0,
        "battery_capacity_wh": 100.0,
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

    key_map = settings.get("keys", {})
    if not isinstance(key_map, dict):
        errors.append("keys must be an object; defaults used")
        settings["keys"] = copy.deepcopy(defaults["keys"])
        key_map = settings["keys"]
    else:
        for key, command in list(key_map.items()):
            if not isinstance(key, str) or not key or not isinstance(command, str) or not command:
                errors.append(f"Invalid key mapping {key!r}; mapping ignored")
                del key_map[key]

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
    for key in ("bus_voltage_v", "terrain_load_factor", "battery_capacity_wh"):
        value = virtual.get(key)
        minimum = 0.000001 if key == "battery_capacity_wh" else 0
        if not is_number(value) or value < minimum:
            errors.append(f"virtual_logger.{key} must be a non-negative number; default used")
            virtual[key] = defaults["virtual_logger"][key]
    current_map = virtual.get("current_a")
    if not isinstance(current_map, dict):
        errors.append("virtual_logger.current_a must be an object; defaults used")
        virtual["current_a"] = copy.deepcopy(defaults["virtual_logger"]["current_a"])
    else:
        for state in MODEL_STATES:
            value = current_map.get(state)
            if not is_number(value) or value < 0:
                errors.append(f"virtual_logger.current_a.{state} must be non-negative; default used")
                current_map[state] = defaults["virtual_logger"]["current_a"][state]
    update_interval = virtual.get("update_interval_ms")
    if (isinstance(update_interval, bool) or not isinstance(update_interval, int)
            or not 50 <= update_interval <= 5000):
        errors.append("virtual_logger.update_interval_ms must be 50..5000 ms; default used")
        virtual["update_interval_ms"] = defaults["virtual_logger"]["update_interval_ms"]
    if not isinstance(virtual.get("reset_key"), str) or not virtual["reset_key"].strip():
        errors.append("virtual_logger.reset_key must be a non-empty key name; default used")
        virtual["reset_key"] = defaults["virtual_logger"]["reset_key"]

    # Keep special application keys distinct from command keys in the JSON map.
    for key in list(key_map):
        if key.lower() in {"f5", "escape"}:
            errors.append(f"keys.{key} conflicts with a reserved application key; mapping ignored")
            del key_map[key]
    reset_key = virtual["reset_key"]
    command_keys = {key.lower() for key in key_map}
    if reset_key.lower() in {"f5", "escape"} or reset_key.lower() in command_keys:
        errors.append("virtual_logger.reset_key conflicts with another key; default F6 used")
        reset_key = defaults["virtual_logger"]["reset_key"]
        virtual["reset_key"] = reset_key
    if reset_key.lower() in {key.lower() for key in key_map}:
        errors.append(f"keys.{reset_key} is reserved for logger reset; mapping ignored")
        for key in list(key_map):
            if key.lower() == reset_key.lower():
                del key_map[key]
    if not isinstance(virtual.get("placeholder_notice"), str):
        errors.append("virtual_logger.placeholder_notice must be a string; default used")
        virtual["placeholder_notice"] = defaults["virtual_logger"]["placeholder_notice"]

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
        self.was_driving = False
        self.last_drive_command = None

        self.virtual_state = "IDLE"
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
        self.log(SIMULATION_LABEL)
        self.log(self.settings["virtual_logger"]["placeholder_notice"])
        self.send("CMD:STOP")  # Registers this socket as the rover's telemetry destination.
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
        self.root.geometry("980x760")

        self.header = tk.Label(self.root, text="ORION GROUND CONTROL",
                               font=("Consolas", 20, "bold"))
        self.header.pack(pady=(10, 4))
        self.status = tk.Label(self.root, text="STATUS: IDLE", font=("Consolas", 16, "bold"))
        self.status.pack(pady=4)
        self.telemetry_status = tk.Label(self.root, text="TELEMETRY WAITING",
                                         font=("Consolas", 12, "bold"))
        self.telemetry_status.pack(pady=3)
        self.instructions = tk.Label(self.root, text="",
                                     font=("Consolas", 10), wraplength=940)
        self.instructions.pack(pady=4)

        self.logger_frame = tk.LabelFrame(self.root, text="Virtual energy logger",
                                          font=("Consolas", 12, "bold"), padx=12, pady=8)
        self.logger_frame.pack(fill="x", padx=14, pady=8)
        self.simulation_warning = tk.Label(
            self.logger_frame, text=SIMULATION_LABEL,
            font=("Consolas", 11, "bold"), wraplength=920
        )
        self.simulation_warning.grid(row=0, column=0, columnspan=2,
                                     sticky="w", pady=(0, 4))
        self.placeholder_label = tk.Label(self.logger_frame, text="",
                                          font=("Consolas", 9), wraplength=920)
        self.placeholder_label.grid(row=1, column=0, columnspan=2,
                                    sticky="w", pady=(0, 6))

        self.logger_values = {}
        rows = (
            ("State", "state"),
            ("Bus voltage", "voltage"),
            ("Current", "current"),
            ("Power", "power"),
            ("Energy used", "energy"),
            ("Elapsed", "elapsed"),
            ("Battery remaining", "battery"),
        )
        for row, (label_text, key) in enumerate(rows):
            tk.Label(self.logger_frame, text=f"{label_text}:",
                     font=("Consolas", 11, "bold")).grid(row=row + 2, column=0,
                                                           sticky="w", padx=(0, 12), pady=2)
            value = tk.Label(self.logger_frame, text="--", font=("Consolas", 11))
            value.grid(row=row + 2, column=1, sticky="w", pady=2)
            self.logger_values[key] = value
        self.logger_frame.columnconfigure(1, weight=1)

        log_frame = tk.Frame(self.root)
        log_frame.pack(fill="both", expand=True, padx=14, pady=(4, 12))
        self.text = tk.Text(log_frame, font=("Consolas", 10), state="disabled",
                            wrap="none", height=12)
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
        self.header.configure(bg=background, fg=foreground,
                              font=("Consolas", size + 8, "bold"))
        self.status.configure(bg=background, font=("Consolas", size + 4, "bold"))
        self.instructions.configure(bg=background, fg=foreground,
                                   font=("Consolas", max(8, size - 2)), wraplength=940)
        self.logger_frame.configure(bg=colors["panel"], fg=foreground,
                                    font=("Consolas", size, "bold"))
        self.simulation_warning.configure(bg=colors["panel"], fg=colors["error"],
                                           font=("Consolas", max(8, size - 1), "bold"))
        self.placeholder_label.configure(bg=colors["panel"], fg=colors["accent"],
                                         font=("Consolas", max(8, size - 3)))
        for child in self.logger_frame.winfo_children():
            if isinstance(child, tk.Label) and child not in self.logger_values.values():
                if child not in (self.simulation_warning, self.placeholder_label):
                    child.configure(bg=colors["panel"], fg=foreground,
                                   font=("Consolas", size, "bold"))
        for value in self.logger_values.values():
            value.configure(bg=colors["panel"], fg=foreground,
                            font=("Consolas", size, "bold"))
        self.text.configure(bg=background, fg=foreground,
                            insertbackground=foreground,
                            font=("Consolas", max(8, size - 2)))
        self._refresh_instructions()
        self._refresh_status_theme()
        self._refresh_telemetry_theme()

    def _refresh_instructions(self):
        reset_key = self.settings["virtual_logger"]["reset_key"]
        self.instructions.configure(
            text=f"Configured keys send commands | {reset_key} resets the SIMULATED logger "
                 "| F5 reloads settings | Esc quits"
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

    def _normalized_key(self, key):
        if key in self.settings["keys"]:
            return key
        lowered = key.lower()
        for configured_key in self.settings["keys"]:
            if configured_key.lower() == lowered:
                return configured_key
        return None

    def _command_for_key(self, key):
        configured_key = self._normalized_key(key)
        if configured_key is None:
            return None, None
        return configured_key, self.settings["keys"].get(configured_key)

    def _set_virtual_state_from_command(self, command):
        state_by_command = {
            "CMD:STOP": "IDLE",
            "CMD:FWD": "FWD",
            "CMD:REV": "REV",
            "CMD:LEFT": "TURN",
            "CMD:RIGHT": "TURN",
            "CMD:EXCAVATE": "EXCAVATE",
            "CMD:RESET": "IDLE",
        }
        self.virtual_state = state_by_command.get(command, "IDLE")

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
        for part in message[4:].split(";"):
            if "=" not in part:
                return None
            key, value = part.split("=", 1)
            fields[key] = value

        required = {"drive", "locked", "servo", "uptime"}
        if not required.issubset(fields):
            return None
        if fields["drive"] not in {"STOP", "FWD", "REV", "LEFT", "RIGHT"}:
            return None
        if fields["locked"] not in {"0", "1"} or not fields["uptime"].isdigit():
            return None
        if not fields["servo"]:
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
            self.telemetry_locked = fields["locked"] == "1"
            locked_text = "YES" if self.telemetry_locked else "NO"
            self.telemetry_status.configure(
                text=(f"ROVER: drive={fields['drive']} | locked={locked_text} "
                      f"| servo={fields['servo']} | uptime={fields['uptime']} ms")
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
        if key == "F5":
            self.reload_settings()
            return
        if key.lower() == self.settings["virtual_logger"]["reset_key"].lower():
            self.reset_virtual_logger()
            return
        if key == "Escape":
            self.quit()
            return

        configured_key, command = self._command_for_key(key)
        if command is None:
            return

        if command in DRIVE_COMMANDS:
            if configured_key not in self.pressed:
                self.pressed.append(configured_key)
        elif configured_key not in self.pressed_actions:
            self.pressed_actions.add(configured_key)
            self.send(command)

    def on_release(self, event):
        configured_key, _ = self._command_for_key(event.keysym)
        if configured_key in self.pressed:
            self.pressed.remove(configured_key)
        self.pressed_actions.discard(configured_key)

    def on_focus_out(self, event):
        if self.pressed or self.pressed_actions:
            self.pressed.clear()
            self.pressed_actions.clear()
            self.log("Window lost focus: held keys cleared")

    def tick(self):
        if self.closed:
            return
        self.poll_telemetry()
        self.check_telemetry_timeout()
        if self.pressed:
            key = self.pressed[-1]
            command = self.settings["keys"].get(key)
            if command in DRIVE_COMMANDS:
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
        dt = max(0.0, now - self.last_energy_update)
        self.last_energy_update = now
        self.elapsed_seconds += dt

        virtual = self.settings["virtual_logger"]
        current_presets = virtual["current_a"]
        model_current = current_presets.get(self.virtual_state, current_presets["IDLE"])
        self.current_a = model_current * virtual["terrain_load_factor"]
        self.power_w = virtual["bus_voltage_v"] * self.current_a
        self.energy_wh += self.power_w * dt / 3600.0
        self.refresh_virtual_logger()

        log_interval = self.settings["logging"]["logger_interval_s"]
        if now - self.last_periodic_log >= log_interval:
            self.log(self._simulation_log_line())
            self.last_periodic_log = now

        self.root.after(virtual["update_interval_ms"], self.logger_tick)

    def _simulation_log_line(self):
        battery_percent = self._battery_percent()
        elapsed = self._format_elapsed(self.elapsed_seconds)
        return (
            f"{SIMULATION_LABEL} | state={self.virtual_state} "
            f"voltage={self.settings['virtual_logger']['bus_voltage_v']:.2f} V "
            f"current={self.current_a:.2f} A power={self.power_w:.2f} W "
            f"energy={self.energy_wh:.4f} Wh elapsed={elapsed} "
            f"battery={battery_percent:.1f}%"
        )

    def _battery_percent(self):
        capacity = self.settings["virtual_logger"]["battery_capacity_wh"]
        return max(0.0, min(100.0, 100.0 * (1.0 - self.energy_wh / capacity)))

    @staticmethod
    def _format_elapsed(seconds):
        total_seconds = max(0, int(seconds))
        hours, remainder = divmod(total_seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def refresh_virtual_logger(self):
        virtual = self.settings["virtual_logger"]
        self.placeholder_label.configure(text=virtual["placeholder_notice"])
        self.logger_values["state"].configure(text=self.virtual_state)
        self.logger_values["voltage"].configure(text=f"{virtual['bus_voltage_v']:.2f} V")
        self.logger_values["current"].configure(text=f"{self.current_a:.2f} A")
        self.logger_values["power"].configure(text=f"{self.power_w:.2f} W")
        self.logger_values["energy"].configure(text=f"{self.energy_wh:.4f} Wh")
        self.logger_values["elapsed"].configure(text=self._format_elapsed(self.elapsed_seconds))
        self.logger_values["battery"].configure(text=f"{self._battery_percent():.1f}%")

    def reset_virtual_logger(self):
        self.virtual_state = "IDLE"
        self.energy_wh = 0.0
        self.elapsed_seconds = 0.0
        self.current_a = 0.0
        self.power_w = 0.0
        now = time.monotonic()
        self.last_energy_update = now
        self.last_periodic_log = now
        self.refresh_virtual_logger()
        self.log(f"{SIMULATION_LABEL} | virtual logger reset")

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
            self.pressed.clear()
            self.pressed_actions.clear()
            self.was_driving = False
            self.last_drive_command = None
            self.status.configure(text="STATUS: IDLE")
            self._refresh_status_theme()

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
            self.telemetry_status.configure(text="TELEMETRY WAITING")
            self._refresh_telemetry_theme()
            # Register this controller socket with the newly selected rover.
            self.send("CMD:STOP")
        self._apply_theme()
        virtual = self.settings["virtual_logger"]
        self.current_a = (virtual["current_a"].get(self.virtual_state,
                                                    virtual["current_a"]["IDLE"])
                          * virtual["terrain_load_factor"])
        self.power_w = virtual["bus_voltage_v"] * self.current_a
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
        self.log(SIMULATION_LABEL)
        self.log(self.settings["virtual_logger"]["placeholder_notice"])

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
