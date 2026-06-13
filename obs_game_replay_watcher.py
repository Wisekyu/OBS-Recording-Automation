#!/usr/bin/env python3
import argparse
import base64
import hashlib
import json
import os
import plistlib
import random
import re
import socket
import struct
import subprocess
import time
from pathlib import Path


OBS_WS_CONFIG = (
    Path.home()
    / "Library/Application Support/obs-studio/plugin_config/obs-websocket/config.json"
)
USER_CONFIG = Path.home() / ".config/obs-game-replay/config.json"
DEFAULT_OBS_PORT = 4455

DEFAULT_CONFIG = {
    "poll_interval_seconds": 3,
    "active_check_interval_seconds": 15,
    "geforce_now_check_interval_seconds": 5,
    "retry_after_start_failure_seconds": 60,
    "obs_launch_timeout_seconds": 45,
    "stop_replay_buffer_when_games_close": True,
    "quit_obs_when_games_close": True,
    "respect_manual_obs_quit": True,
    "geforce_now_visible_process_starts_replay": True,
    "extra_game_process_matches": [],
    "extra_game_app_names": [],
    "excluded_process_matches": [
        "GeForceNOWContainer",
    ],
    "excluded_app_names": [
        "Steam",
        "OBS",
        "OBS Studio",
        "Epic Games Launcher",
        "Battle.net",
        "GeForceNOW",
        "GeForceNOWContainer",
    ],
}


_last_geforce_now_check = 0
_last_geforce_now_active = False
_geforce_now_permission_warning_shown = False


def log(message):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


def load_json(path, default=None):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default if default is not None else {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Could not parse {path}: {exc}") from exc


def load_config():
    config = dict(DEFAULT_CONFIG)
    config.update(load_json(USER_CONFIG, {}))
    config["extra_game_process_matches"] = [
        s.lower() for s in config.get("extra_game_process_matches", [])
    ]
    config["excluded_process_matches"] = [
        s.lower() for s in config.get("excluded_process_matches", [])
    ]
    config["extra_game_app_names"] = set(config.get("extra_game_app_names", []))
    config["excluded_app_names"] = set(config.get("excluded_app_names", []))
    return config


def load_obs_ws_settings():
    data = load_json(OBS_WS_CONFIG, {})
    return {
        "enabled": bool(data.get("server_enabled")),
        "auth_required": bool(data.get("auth_required")),
        "password": data.get("server_password", ""),
        "port": int(data.get("server_port") or DEFAULT_OBS_PORT),
    }


def enable_obs_websocket_config():
    data = load_json(OBS_WS_CONFIG, {})
    if not data:
        raise RuntimeError(f"OBS WebSocket config not found at {OBS_WS_CONFIG}")
    data["server_enabled"] = True
    OBS_WS_CONFIG.write_text(json.dumps(data, indent=4) + "\n")
    log(f"Enabled OBS WebSocket in {OBS_WS_CONFIG}")


def app_name_from_path(app_path):
    return Path(app_path).stem


def extract_app_path(command):
    match = re.search(r"(/(?:Applications|Users/[^/]+)/(?:.*?\.app))/", command)
    if match:
        return match.group(1)
    match = re.search(r"(/(?:Applications|Users/[^/]+)/(?:.*?\.app))$", command)
    return match.group(1) if match else None


_app_category_cache = {}


def is_game_app(app_path):
    app_path = str(Path(app_path))
    if app_path in _app_category_cache:
        return _app_category_cache[app_path]

    info_plist = Path(app_path) / "Contents/Info.plist"
    category = ""
    try:
        with info_plist.open("rb") as handle:
            data = plistlib.load(handle)
        category = data.get("LSApplicationCategoryType", "") or ""
    except Exception:
        category = ""

    result = category == "public.app-category.games"
    _app_category_cache[app_path] = result
    return result


def process_rows():
    result = subprocess.run(
        ["/bin/ps", "-axo", "pid=,args="],
        text=True,
        check=True,
        capture_output=True,
    )
    rows = []
    for line in result.stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        pid_text, _, command = stripped.partition(" ")
        if pid_text.isdigit():
            rows.append((int(pid_text), command))
    return rows


def geforce_now_session_active(config):
    global _last_geforce_now_active
    global _last_geforce_now_check
    global _geforce_now_permission_warning_shown

    if not config.get("geforce_now_visible_process_starts_replay", True):
        return False

    now = time.time()
    if now - _last_geforce_now_check < config["geforce_now_check_interval_seconds"]:
        return _last_geforce_now_active

    _last_geforce_now_check = now
    script = (
        'tell application "System Events" to get name of every process '
        'whose visible is true and name contains "GeForceNOW"'
    )
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            text=True,
            capture_output=True,
            timeout=2,
        )
    except subprocess.TimeoutExpired:
        _last_geforce_now_active = False
        return False

    if result.returncode == 0:
        _last_geforce_now_active = bool(result.stdout.strip())
        return _last_geforce_now_active

    output = f"{result.stdout}\n{result.stderr}"
    if "-25211" in output and not _geforce_now_permission_warning_shown:
        log(
            "GeForce NOW visible-session detection needs Accessibility access for "
            "the watcher/Python helper in System Settings > Privacy & Security."
        )
        _geforce_now_permission_warning_shown = True

    _last_geforce_now_active = False
    return False


def find_running_games(config):
    games = []
    own_pid = os.getpid()
