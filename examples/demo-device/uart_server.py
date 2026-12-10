#!/usr/bin/env python3
"""Demo serial device on a real UART port.

Designed for Raspberry Pi but works with any serial port.
Requires pyserial: pip install pyserial

Usage:
    python3 uart_server.py                      # default: /dev/serial0 at 115200
    python3 uart_server.py --port /dev/ttyAMA0
    python3 uart_server.py --port /dev/ttyUSB0 --baud 9600
"""

from __future__ import annotations

import argparse

import serial
from demo_device import DemoDevice

# ---------------------------------------------------------------------------
# UART transport
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Demo serial device on a real UART port.")
    parser.add_argument("--port", default="/dev/serial0", help="Serial port (default: /dev/serial0)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    args = parser.parse_args()

    ser = serial.Serial(args.port, args.baud, timeout=0.05)
    print(f"DemoDevice running on {args.port} at {args.baud} baud.")
    print("Press Ctrl+C to stop.")
    print()

    def send(data: bytes) -> None:
        ser.write(data)

    device = DemoDevice(send)
    device.boot()

    try:
        while True:
            data = ser.read(ser.in_waiting or 1)
            if data:
                device.feed(data)
            device.tick()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
