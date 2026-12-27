#!/usr/bin/env python3
"""
Copyright (c) 2026, Rick Lan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, and/or sublicense,
for non-commercial purposes only, subject to the following conditions:

- The above copyright notice and this permission notice shall be included in
  all copies or substantial portions of the Software.
- Commercial use (e.g. use in a product, service, or activity intended to
  generate revenue) is prohibited without explicit written permission from
  the copyright holder.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
import sys
import time

from openpilot.common.hardware.comma.amplifier import Amplifier
from openpilot.common.i2c import SMBus

TRIES = 3
RETRY_DELAY = 0.1


def amp_missing(bus, tries=TRIES, delay=RETRY_DELAY) -> bool:
  # dp - a Lite board has no amplifier, so nothing acknowledges its address. One answered read proves an
  # amplifier is there; one failed read does not prove it is absent, so only repeated failures count.
  for _ in range(tries):
    try:
      bus.read_byte_data(Amplifier.AMP_ADDRESS, 0x00, force=True)
      return False
    except OSError:
      time.sleep(delay)
  return True


def main() -> int:
  # dp - exit 0 only when the probe ran and found no amplifier. Opening the bus stays outside amp_missing():
  # a probe that cannot run must not read as "Lite". The i2cget probe this replaces did exactly that once
  # AGNOS 20 dropped i2c-tools, and flagged every comma three as Lite.
  with SMBus(Amplifier.AMP_I2C_BUS) as bus:
    return 0 if amp_missing(bus) else 1


if __name__ == "__main__":
  sys.exit(main())
