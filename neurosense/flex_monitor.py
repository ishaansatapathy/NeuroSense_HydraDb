"""
Live view of the rehab glove's flex sensors (esp32_rehab_glove.ino).

    python flex_monitor.py               # finds the ESP32 automatically
    python flex_monitor.py --port COM7

Shows one bar per connected finger: 0% = straight, 100% = fully bent. It calibrates itself: straighten and bend each
finger once and the range is learned. Keys: Ctrl+C to quit.
"""
from __future__ import annotations

import argparse
import sys
import time

import serial
from serial.tools import list_ports

PINS = [34, 35, 32, 33, 39]
FINGERS = ["thumb", "index", "middle", "ring", "little"]
MIN_RANGE = 120  # raw ADC units of movement before a sensor counts as "connected"


def find_port() -> str | None:
    for p in list_ports.comports():
        text = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in text for k in ("cp210", "ch340", "ch910", "uart", "esp32", "usb serial", "jtag")):
            return p.device
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    args = ap.parse_args(argv)
    port = args.port or find_port()
    if not port:
        print("No ESP32 found. Plug it in with a data cable, or pass --port COMx.")
        return 1

    lo = [4095] * len(PINS)
    hi = [0] * len(PINS)
    with serial.Serial(port, 115200, timeout=1) as s:
        print(f"Reading {port}. Straighten and bend each finger once to calibrate. Ctrl+C to stop.\n")
        try:
            while True:
                line = s.readline().decode("utf-8", "replace").strip()
                if not line.startswith("F,"):
                    if line:
                        print(f"[esp32] {line}")
                    continue
                try:
                    raw = [int(v) for v in line.split(",")[1:]]
                except ValueError:
                    continue
                parts = []
                for i, v in enumerate(raw[: len(PINS)]):
                    lo[i], hi[i] = min(lo[i], v), max(hi[i], v)
                    span = hi[i] - lo[i]
                    if span < MIN_RANGE:
                        continue  # not moved yet, or nothing connected
                    bend = (hi[i] - v) / span  # resistance rises with bending, so the reading falls
                    bar = "#" * int(bend * 20)
                    parts.append(f"{FINGERS[i]:>6} GPIO{PINS[i]} {bend * 100:5.1f}% |{bar:<20}| raw {v:4d}")
                out = "   ".join(parts) if parts else "waiting: bend a connected sensor  raw " + " ".join(map(str, raw))
                sys.stdout.write("\r" + out[:220].ljust(220))
                sys.stdout.flush()
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            s.write(b"0")
    return 0


if __name__ == "__main__":
    time.sleep(0)
    sys.exit(main())
