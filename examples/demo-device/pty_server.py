#!/usr/bin/env python3
"""Demo serial device using a pty pair.

Creates a virtual serial port for local testing on macOS/Linux.
No external dependencies — pure stdlib.

Usage:
    python3 pty_server.py

Then connect the Serial MCP server (or screen/minicom) to the
printed slave path.
"""

from __future__ import annotations

import os
import select
import termios
import tty

from demo_device import DemoDevice

# ---------------------------------------------------------------------------
# PTY transport
# ---------------------------------------------------------------------------


def main() -> None:
    master_fd, slave_fd = os.openpty()
    slave_path = os.ttyname(slave_fd)

    # Put the slave side in raw mode and set baud rate.
    tty.setraw(slave_fd)
    # Restore baud to 115200 (B115200 = 0x1002 on macOS, termios has it).
    baud = termios.B115200
    attrs_raw = termios.tcgetattr(slave_fd)
    attrs_raw[4] = baud  # ispeed
    attrs_raw[5] = baud  # ospeed
    termios.tcsetattr(slave_fd, termios.TCSANOW, attrs_raw)

    print("DemoDevice pty ready.", flush=True)
    print(f"Connect to: {slave_path}", flush=True)
    print(f"  screen {slave_path} 115200", flush=True)
    print("  or point the Serial MCP server at this path.", flush=True)
    print(flush=True)

    def send(data: bytes) -> None:
        try:
            os.write(master_fd, data)
        except OSError:
            pass

    device = DemoDevice(send)
    device.boot()

    try:
        while True:
            readable, _, _ = select.select([master_fd], [], [], 0.05)
            if readable:
                try:
                    data = os.read(master_fd, 4096)
                    if not data:
                        break
                    device.feed(data)
                except OSError:
                    break
            device.tick()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        os.close(master_fd)
        os.close(slave_fd)


if __name__ == "__main__":
    main()
