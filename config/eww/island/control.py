#!/usr/bin/python3
"""Send an Island command without starting another MPRIS observer."""
import json
import os
import socket
import sys
import subprocess
from pathlib import Path

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))


def send(action, *args):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        client.sendto(json.dumps([action, *args]).encode(), str(RUNTIME / "hypr-ui-island.sock"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: control.py ACTION [ARG ...]")
    args = list(sys.argv[1:])
    if len(args) > 1 and args[1] == "focused":
        active = json.loads(subprocess.check_output(["hyprctl", "-j", "activeworkspace"], text=True))
        args[1] = active["monitor"]
    try:
        send(*args)
    except OSError as error:
        sys.exit(f"Island is not running: {error}")
