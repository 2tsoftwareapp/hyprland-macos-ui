#!/usr/bin/python3
"""Forward actual Cava FFT levels as Eww JSON; zero bars represent silence."""
import json
import signal
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    previous = json.dumps([0] * 12)
    print(previous, flush=True)
    process = subprocess.Popen(["cava", "-p", str(ROOT / "cava.conf")], stdout=subprocess.PIPE)
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
        process.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for line in process.stdout:
            values = line.decode("ascii").strip().strip(";").split(";")
            if len(values) == 12:
                output = json.dumps([max(0, min(100, int(v))) for v in values])
                if output != previous:
                    print(output, flush=True)
                    previous = output
        code = process.wait()
        if code and not stopping:
            raise RuntimeError(f"Cava exited with {code}")
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait()


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
