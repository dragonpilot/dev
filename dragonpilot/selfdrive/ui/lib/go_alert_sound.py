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

dp - go-alert, soundd's side: the chime, the param and the sockets. The decision is go_alert.py.
"""
import time

from openpilot.cereal import messaging
from openpilot.common.params import Params
from dragonpilot.selfdrive.ui.lib.go_alert import GoAlert

# Not an AudibleAlert - a new enum value would break comma's log parsing - but an internal soundd key
# like upstream's CRITICAL_MAX. Upstream holds -1 and -2 and alka -101 and -102; the path is relative
# to openpilot's sounds dir so soundd's loader needs no change.
GO_ALERT = -111
GO_ALERT_WAV = "../../../../dragonpilot/selfdrive/assets/sounds/go_alert.wav"


class GoAlertReader:
  """Off, this opens no sockets and update() is always False - soundd behaves as upstream."""

  def __init__(self):
    self.go_alert = GoAlert()
    self.sm = None
    if Params().get_bool("dp_dev_go_alert"):
      self.sm = messaging.SubMaster(['carState', 'modelV2', 'radarState'])

  def update(self) -> bool:
    if self.sm is None:
      return False
    self.sm.update(0)
    CS, action, lead = self.sm['carState'], self.sm['modelV2'].action, self.sm['radarState'].leadOne
    return self.go_alert.update(time.monotonic(), CS.standstill, CS.gearShifter, action.shouldStop, action.desiredAcceleration,
                                lead.vLead if lead.present else None)
