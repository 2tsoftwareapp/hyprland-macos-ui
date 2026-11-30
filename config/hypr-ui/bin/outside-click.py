#!/usr/bin/python3
"""Close hypr-ui popups when a left click lands outside them.

Bound in Hyprland as `bindn = , mouse:272, exec, ...` so it runs on every
left press without eating the click. Handles:
  - calendar popup   (layer surface, namespace waybar-calendar)
  - audio popup      (layer surface, namespace hypr-ui-audio)
  - notification ctr (floating window, class org.erikreider.swaync)
  - Spotlight        (rofi layer surface, namespace rofi)

Clicks that land on Waybar are ignored: the clock and bell widgets toggle
themselves. Closing from the bar used to race the toggle (closer hid the
panel, then the 500 ms stamp blocked reopen).
"""
import json
import os
import signal
import socket
import subprocess

RUN = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
CAL_PID = os.path.join(RUN, "waybar-calendar.pid")
CAL_STAMP = os.path.join(RUN, "waybar-calendar.closed")
CAL_CLASSES = ("org.waybar.Calendar", "calendar-popup.py")
SWAYNC_CLASS = "org.erikreider.swaync"


def hypr(*args):
    out = subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=2)
    return out.stdout


def cursor():
    x, y = hypr("cursorpos").strip().split(",")
    return int(x), int(y)


def inside(pt, x, y, w, h):
    return x <= pt[0] < x + w and y <= pt[1] < y + h


def stamp(path):
    with open(path, "w") as f:
        f.write(str(time_ns()))


def time_ns():
    import time
    return time.time_ns()


def calendar_pid():
    try:
        pid = int(open(CAL_PID).read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def rofi_running():
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                if open(f"/proc/{d}/comm").read().strip() == "rofi":
                    return True
            except OSError:
                pass
    return False


def layers():
    try:
        return json.loads(hypr("-j", "layers") or "{}")
    except json.JSONDecodeError:
        return {}


def on_waybar(pt):
    for mon in layers().values():
        for level in mon.get("levels", {}).values():
            for layer in level:
                if layer.get("namespace") == "waybar" and inside(
                    pt, layer["x"], layer["y"], layer["w"], layer["h"]
                ):
                    return True
    return False


def close_island_outside(pt):
    path = os.path.join(RUN, "hypr-ui-island.sock")
    if not os.path.exists(path):
        return
    for mon in layers().values():
        for level in mon.get("levels", {}).values():
            for layer in level:
                if layer.get("namespace") == "hypr-ui-island" and inside(
                    pt, layer["x"], layer["y"], layer["w"], layer["h"]
                ):
                    return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            client.sendto(b'["close"]', path)
    except (FileNotFoundError, ConnectionRefusedError):
        pass


def main():
    pt = cursor()
    close_island_outside(pt)
    if on_waybar(pt):
        return

    for mon in layers().values():
        for level in mon.get("levels", {}).values():
            for layer in level:
                if layer.get("namespace") in ("hypr-ui-power-anchor", "hypr-ui-audio") and layer.get("pid", 0) > 0 and not inside(
                    pt, layer["x"], layer["y"], layer["w"], layer["h"]
                ):
                    try:
                        os.kill(layer["pid"], signal.SIGTERM)
                    except ProcessLookupError:
                        pass

    cal = calendar_pid()
    rofi = rofi_running()
    clients = json.loads(hypr("-j", "clients") or "[]")
    # swaync runs with layer-shell: the control center is a layer surface.
    cc = None
    for mon in layers().values():
        for level in mon.get("levels", {}).values():
            for layer in level:
                if layer.get("namespace") == "swaync-control-center":
                    cc = {"at": (layer["x"], layer["y"]), "size": (layer["w"], layer["h"])}
    if not (cal or rofi or cc):
        return

    if cal:
        win = next((c for c in clients if c.get("class") in CAL_CLASSES), None)
        if win is None:
            for mon in layers().values():
                for level in mon.get("levels", {}).values():
                    for layer in level:
                        if layer.get("namespace") == "waybar-calendar":
                            win = {"at": (layer["x"], layer["y"]), "size": (layer["w"], layer["h"])}
        if win and not inside(pt, *win["at"], *win["size"]):
            stamp(CAL_STAMP)
            os.kill(cal, signal.SIGTERM)
            try:
                os.remove(CAL_PID)
            except OSError:
                pass

    if cc and not inside(pt, *cc["at"], *cc["size"]):
        subprocess.run(["swaync-client", "-cp", "-sw"], capture_output=True, timeout=2)

    if rofi:
        for mon in layers().values():
            for level in mon.get("levels", {}).values():
                for layer in level:
                    if layer.get("namespace") == "rofi":
                        rect = (layer["x"], layer["y"], layer["w"], layer["h"])
                        if not inside(pt, *rect):
                            subprocess.run(["pkill", "-x", "rofi"])
                        return


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
