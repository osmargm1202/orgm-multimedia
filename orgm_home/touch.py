"""Local touch UI and a UID-authenticated, fixed-action session client."""

import asyncio
import json
import os
from pathlib import Path
import sys
import subprocess

from .config import Settings
from .protocol import AgentClient, ControlError


def main():
    os.environ["ORGM_ASSET_DIR"] = str(Path(__file__).parent / "static")
    ui = Path(__file__).parent / "touch/shell.qml"
    os.execvp("qs", ["qs", "--no-duplicate", "--path", str(ui)])


def control():
    action = sys.argv[1] if len(sys.argv) >= 2 else "status"
    if action == "poll":
        if len(sys.argv) != 3 or sys.argv[2] not in {"status", "pairing-pending"}:
            raise SystemExit("Expected poll status or poll pairing-pending")
        action = sys.argv[2]
        for line in sys.stdin:
            if line != "poll\n":
                continue
            try:
                _control(action)
            except SystemExit as exc:
                if exc.code != 1:
                    raise
        return
    _control(action)


def _control(action):
    if action in {"pairing-wake", "pairing-dim", "pairing-sleep"}:
        backlight = Path("/sys/class/backlight/intel_backlight/bl_power")
        if backlight.exists():
            value = {"pairing-wake": 100, "pairing-dim": 20, "pairing-sleep": 0}[action]
            backlight.write_text("4\n" if value == 0 else "0\n")
            subprocess.run(["brightnessctl", "--device=intel_backlight", "--min-value=0", "set", f"{value}%"], check=True, timeout=3, stdout=subprocess.DEVNULL)
        return
    if action in {"pairing-pending", "pairing-decide"}:
        _pairing(action)
        return
    actions = {
        "status": ("status", {}),
        "apps": ("apps", {}),
        "switch-app": ("switch-app", {"id": sys.argv[2] if len(sys.argv) == 3 else ""}),
        "home": ("home", {}),
        "previous-app": ("previous-app", {}),
        "rotate": ("rotate", {}),
        "preferences": ("preferences", {}),
        "background": ("background", {"id": sys.argv[2] if len(sys.argv) == 3 else ""}),
        "restart-launcher": ("restart-launcher", {}),
        "reboot": ("reboot", {}),
        "poweroff": ("poweroff", {}),
        "close": ("close", {}),
        "wifi-open": ("wifi-open", {}),
        "back": ("key", {"key": "back"}),
        "play": ("key", {"key": "play"}),
        "stop": ("key", {"key": "stop"}),
        "next": ("key", {"key": "next"}),
        "previous": ("key", {"key": "previous"}),
        "mute": ("mute", {}),
        "volume-up": ("volume", {"delta": 5}),
        "volume-down": ("volume", {"delta": -5}),
    }
    if action == "touch-always-on":
        if len(sys.argv) != 3 or sys.argv[2] not in {"on", "off"}:
            raise SystemExit("Expected touch-always-on on or off")
        actions[action] = (action, {"enabled": sys.argv[2] == "on"})
    if action not in actions:
        raise SystemExit("Unsupported local touch action")
    try:
        verb, data = actions[action]
        result = asyncio.run(
            AgentClient(Settings.from_env().agent_socket).call(verb, **data)
        )
        print(json.dumps({"ok": True, "data": result}), flush=True)
    except ControlError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), flush=True)
        raise SystemExit(1)


def reboot():
    _finish_session("reboot")


def poweroff():
    _finish_session("poweroff")


def _finish_session(action):
    # This helper lives outside the session target it stops. Quickshell and
    # portals leave before the compositor disappears during an admin reboot.
    subprocess.run(["systemctl", "--user", "stop", "orgm-home-session.target", "xdg-desktop-portal-gtk.service", "xdg-desktop-portal-wlr.service"], timeout=25, check=False)
    subprocess.run(["systemctl", action, "--no-block"], timeout=10, check=True)


def _pairing(action):
    # A local-only, signed session. No secret is passed in argv or a URL.
    from urllib.request import Request, build_opener, ProxyHandler
    from .pairing import Sessions

    settings = Settings.from_env()
    cookie, csrf = Sessions(settings.token_file.read_text().strip(), settings.cookie_age).issue()
    headers = {"Origin": "http://127.0.0.1:8765", "Cookie": "orgm_session=" + cookie, "X-CSRF-Token": csrf, "Content-Type": "application/json"}
    path, body = "/api/admin/pairing", None
    if action == "pairing-decide":
        try:
            import re
            value = json.loads(sys.stdin.readline(1024))
            if set(value) != {"id", "approve"} or not re.fullmatch(r"[a-f0-9]{32}", value['id']) or type(value['approve']) is not bool:
                raise ValueError()
            path += "/" + value['id']
            body = json.dumps({"approve": value['approve']}).encode()
        except (ValueError, TypeError, KeyError):
            raise SystemExit("Invalid pairing decision")
    try:
        request = Request("http://127.0.0.1:8765" + path, data=body, headers=headers)
        with build_opener(ProxyHandler({})).open(request, timeout=3) as response:
            print(json.dumps({"ok": True, "data": json.load(response)}), flush=True)
    except (OSError, ValueError):
        print(json.dumps({"ok": False, "error": "No se pudo consultar la autorización. Inténtalo de nuevo."}), flush=True)
        raise SystemExit(1)
