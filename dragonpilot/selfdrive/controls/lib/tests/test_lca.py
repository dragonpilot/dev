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

Tests for the dp lane-change assist additions to DesireHelper: the automatic
lane change fires once per blinker activation.
"""
import unittest
from types import SimpleNamespace
from unittest import mock

from openpilot.cereal import log
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib import desire_helper
from openpilot.selfdrive.controls.lib.desire_helper import DesireHelper, LANE_CHANGE_START_TIME

LaneChangeState = log.LaneChangeState

AUTO_SEC = 2.0
V_EGO = 20.  # m/s, above the 20 mph minimum the tests configure


def _cs(left=True, pressed=False, torque=0., blindspot=False):
  return SimpleNamespace(vEgo=V_EGO, leftBlinker=left, rightBlinker=False, steeringPressed=pressed,
                         steeringTorque=torque, leftBlindspot=blindspot, rightBlindspot=False)


class TestLcaAuto(unittest.TestCase):
  def setUp(self):
    self.now = 100.
    patcher = mock.patch.object(desire_helper.time, "monotonic", lambda: self.now)
    patcher.start()
    self.addCleanup(patcher.stop)
    self.dh = DesireHelper(dp_lat_lca_speed=20, dp_lat_lca_auto_sec=AUTO_SEC)

  def _step(self, cs, seconds=DT_MDL, lateral_active=True, lane_change_prob=0.):
    for _ in range(max(1, round(seconds / DT_MDL))):
      self.now += DT_MDL
      self.dh.update(cs, lateral_active, lane_change_prob)
    return self.dh.lane_change_state

  def _assert_waits(self, cs, seconds):
    # checked every frame: a second lane change would be back in preLaneChange by the end
    for _ in range(round(seconds / DT_MDL)):
      self.assertEqual(self._step(cs), LaneChangeState.preLaneChange)

  def _finish(self, cs):
    # the model reports the lane change done once its probability drops
    return self._step(cs, LANE_CHANGE_START_TIME + DT_MDL)

  def _auto_change(self):
    self.assertEqual(self._step(_cs()), LaneChangeState.preLaneChange)
    self.assertEqual(self._step(_cs(), AUTO_SEC - 0.5), LaneChangeState.preLaneChange)
    self.assertEqual(self._step(_cs(), 1.0), LaneChangeState.laneChangeStarting)

  def test_auto_starts_after_delay(self):
    self._auto_change()
    self.assertEqual(self.dh.desire, log.Desire.laneChangeLeft)

  def test_one_auto_change_per_blinker(self):
    self._auto_change()
    self.assertEqual(self._finish(_cs()), LaneChangeState.preLaneChange)
    # blinker left on: without the latch the next lane change starts at once
    self._assert_waits(_cs(), 5 * AUTO_SEC)

  def test_nudge_still_changes_after_auto(self):
    self._auto_change()
    self._finish(_cs())
    self.assertEqual(self._step(_cs(pressed=True, torque=1.)), LaneChangeState.laneChangeStarting)

  def test_blinker_off_rearms(self):
    self._auto_change()
    self._finish(_cs())
    self.assertEqual(self._step(_cs(left=False)), LaneChangeState.off)
    self._auto_change()

  def test_lateral_dropout_does_not_rearm(self):
    self._auto_change()
    self._finish(_cs())
    self.assertEqual(self._step(_cs(), lateral_active=False), LaneChangeState.off)
    self._assert_waits(_cs(), 5 * AUTO_SEC)

  def test_blindspot_holds_the_timer(self):
    self._step(_cs())
    self.assertEqual(self._step(_cs(blindspot=True), 2 * AUTO_SEC), LaneChangeState.preLaneChange)
    # the delay counts again from when the blindspot clears
    self.assertEqual(self._step(_cs(), AUTO_SEC - 0.5), LaneChangeState.preLaneChange)
    self.assertEqual(self._step(_cs(), 1.0), LaneChangeState.laneChangeStarting)


class TestLcaAutoOff(unittest.TestCase):
  # dp_lat_lca_auto_sec = 0 is upstream: a lane change needs a nudge, every time
  def setUp(self):
    self.dh = DesireHelper(dp_lat_lca_speed=20, dp_lat_lca_auto_sec=0.)

  def _step(self, cs, n=1, lane_change_prob=0.):
    for _ in range(n):
      self.dh.update(cs, True, lane_change_prob)
    return self.dh.lane_change_state

  def test_never_starts_without_a_nudge(self):
    self.assertEqual(self._step(_cs(), 1000), LaneChangeState.preLaneChange)
    self.assertFalse(self.dh.dp_lat_lca_auto_done)

  def test_nudge_changes_lane_repeatedly(self):
    self._step(_cs())
    for _ in range(2):
      self.assertEqual(self._step(_cs(pressed=True, torque=1.)), LaneChangeState.laneChangeStarting)
      done = round(LANE_CHANGE_START_TIME / DT_MDL) + 1
      self.assertEqual(self._step(_cs(), done), LaneChangeState.preLaneChange)


if __name__ == "__main__":
  unittest.main()
