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

dp - go-alert: one chime when a stopped car may move off again, in the manner of Tesla's
Green Traffic Light Chime - the light turned green, or the car ahead pulled away.

GoAlert is the decision alone: no sockets, no params, no clock of its own, so it runs on
recorded drives and in a unit test. GoAlertReader feeds it from the car.
"""
import time

from opendbc.car.structs import car
from openpilot.cereal import messaging
from openpilot.common.params import Params

GearShifter = car.CarState.GearShifter
NOT_WAITING_GEARS = (GearShifter.park, GearShifter.neutral, GearShifter.reverse)

# The chime is its own sound, made by assets/sounds/make_go_alert.py. Not an AudibleAlert - a new
# enum value would break comma's log parsing - but an internal soundd key like upstream's
# CRITICAL_MAX. Upstream holds -1 and -2 and alka -101 and -102; the path is relative to
# openpilot's sounds dir so soundd's loader needs no change.
GO_ALERT = -111
GO_ALERT_WAV = "../../../../dragonpilot/selfdrive/assets/sounds/go_alert.wav"

# Tuned by replaying 348 real stops (18 h, one car: TOYOTA_CHR_TSS2) against the moment the car
# actually moved off. Driven by hand, 102 of 193 stops chime in the 5 s before the driver goes -
# a floor, an attentive driver often leaves first - and 13 chimes come earlier than that, mostly
# with nothing ahead and the brake held: the model wanted to go and the driver did not.
ARM_TIME = 2.0       # s held before a chime is owed; without it stop-and-creep doubles the early chimes
# The model stops asking to stop well before it wants to move, so its accel is the tell: with no
# threshold there are 40 early chimes. 0.5 saves 4 of the 13 and loses a third of the good chimes.
GO_ACCEL = 0.3       # m/s^2
# The model will also ask to go behind a queue that has not moved. Kept low: a stopped radar lead
# reads near zero, and at 0.5 the driver has followed the car ahead before the chime in 9 more stops.
LEAD_STOPPED = 0.2   # m/s
# Engaged or not, the rule is the same. openpilot moving off by itself is announced too: 125 of 155
# engaged stops chime, 0.9 s (median) before the car rolls.


class GoAlert:
  def __init__(self):
    self.reset()

  def reset(self):
    self.blocked_since = None
    self.armed = False

  def update(self, t: float, standstill: bool, gear, should_stop: bool, accel: float, lead_v: float | None) -> bool:
    """True on the one frame the chime is due. lead_v is None when there is no lead."""
    if not standstill or gear in NOT_WAITING_GEARS:
      self.reset()
      return False

    if should_stop or (lead_v is not None and lead_v < LEAD_STOPPED):
      if self.blocked_since is None:
        self.blocked_since = t
      self.armed = self.armed or t - self.blocked_since >= ARM_TIME
      return False
    self.blocked_since = None

    # one chime per wait: it takes another full ARM_TIME of being blocked to owe the next
    if self.armed and accel > GO_ACCEL:
      self.armed = False
      return True
    return False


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
