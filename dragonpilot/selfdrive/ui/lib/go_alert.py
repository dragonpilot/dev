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

This module holds the decision only - no params, no sockets, no clock of its own - so it
runs on recorded drives and in a unit test. go_alert_sound.py and go_alert_flash.py feed it from the car.
"""
from opendbc.car.structs import car

GearShifter = car.CarState.GearShifter
NOT_WAITING_GEARS = (GearShifter.park, GearShifter.neutral, GearShifter.reverse)

# Tuned by replaying 348 real stops against the moment the car actually moved off - all from one car.
ARM_TIME = 2.0       # s blocked before a chime is owed, or stop-and-creep chimes
GO_ACCEL = 0.3       # m/s^2 - shouldStop drops well before the model means to move, so its accel is the tell
LEAD_STOPPED = 0.2   # m/s - the model will also ask to go behind a queue that has not moved


class GoAlert:
  """The rule is the same engaged or not, so openpilot moving off by itself is announced too."""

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

  def update_sm(self, t: float, sm) -> bool:
    """update() from carState, modelV2 and radarState. soundd and the UI each run a GoAlert, so they read alike here."""
    CS, action, lead = sm['carState'], sm['modelV2'].action, sm['radarState'].leadOne
    return self.update(t, CS.standstill, CS.gearShifter, action.shouldStop, action.desiredAcceleration,
                       lead.vLead if lead.present else None)
