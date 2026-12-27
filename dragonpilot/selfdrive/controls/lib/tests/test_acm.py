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

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_planner import A_CRUISE_MIN, A_FORCE_DECEL_MIN, LongitudinalPlanner
from openpilot.selfdrive.modeld.constants import ModelConstants
from dragonpilot.selfdrive.controls.lib import acm as acm_module
from dragonpilot.selfdrive.controls.lib.acm import ACM, COAST_FLAT, LEAD_COOLDOWN_TIME, CoastLogger
from dragonpilot.selfdrive.controls.lib.dp_lon_params import DP_LON

V_CRUISE = 25.0
DOWNHILL = -0.1  # rad


def _cc(pitch=0.0):
  return SimpleNamespace(orientationNED=[0.0, pitch, 0.0])


def _rs(d_rel=None, v_lead=0.0):
  return SimpleNamespace(leadOne=SimpleNamespace(present=d_rel is not None, dRel=d_rel or 0.0, vLead=v_lead))


class TestACM(unittest.TestCase):
  def setUp(self):
    self.now = 100.0
    patcher = mock.patch.object(acm_module.time, "monotonic", lambda: self.now)
    patcher.start()
    self.addCleanup(patcher.stop)
    self.acm = ACM()

  def update(self, v_ego=V_CRUISE + 1, user=False, **kw):
    self.acm.update_states(_cc(kw.pop("pitch", 0.0)), _rs(**kw), user, v_ego, V_CRUISE)
    return self.acm.active

  def test_active_only_over_the_set_speed(self):
    self.assertTrue(self.update())
    self.assertFalse(self.update(v_ego=V_CRUISE * 0.97))

  def test_inactive_when_the_user_has_the_speed(self):
    self.assertFalse(self.update(user=True))

  def test_inactive_without_pitch(self):
    self.acm.update_states(SimpleNamespace(orientationNED=[]), _rs(), False, V_CRUISE + 1, V_CRUISE)
    self.assertFalse(self.acm.active)

  def test_coast_is_a_floor_only_while_active(self):
    self.assertEqual(self.acm.coast(-0.5), -0.5)
    self.update()
    self.assertAlmostEqual(self.acm.coast(-0.5), COAST_FLAT)
    self.assertEqual(self.acm.coast(0.4), 0.4)

  def test_coast_follows_the_slope(self):
    self.update(pitch=DOWNHILL)
    self.assertGreater(self.acm.coast(-0.5), 0.0)   # rolling downhill, the car speeds up on its own
    self.update(pitch=-DOWNHILL)
    self.assertEqual(self.acm.coast(-0.5), -0.5)    # uphill it sheds more than cruise asks: nothing to add

  def test_near_lead_holds_off_until_the_cooldown_passes(self):
    self.assertFalse(self.update(d_rel=50.0, v_lead=V_CRUISE))   # 50 m at 26 m/s is under 3 s
    self.assertFalse(self.update())
    self.now += LEAD_COOLDOWN_TIME + 0.01
    self.assertTrue(self.update())

  def test_far_lead_does_not_hold_off(self):
    self.assertTrue(self.update(d_rel=120.0, v_lead=V_CRUISE))

  def test_closing_fast_on_a_close_lead_drops_out(self):
    self.assertTrue(self.update())
    self.assertFalse(self.update(d_rel=20.0, v_lead=5.0))
    self.assertFalse(self.update())   # and stays out for the cooldown


def _messages(v_ego, pitch=0.0, force_decel=False, enabled=True, lead=None):
  model = log.ModelDataV2()
  model.init('leadsV3', len(ModelConstants.LEAD_T_OFFSETS))
  model.action.desiredAcceleration = 2.0   # keep the model out of the way: cruise must be what limits
  radar = log.RadarState()
  if lead is not None:
    radar.leadOne = log.RadarState.LeadData(present=True, dRel=lead, vLead=v_ego, vLeadK=v_ego, vRel=0.0)
  return {
    'radarState': radar,
    'modelV2': model,
    'carState': car.CarState(vEgo=v_ego, aEgo=0.0, vCruise=V_CRUISE * CV.MS_TO_KPH),
    'carControl': car.CarControl(orientationNED=[0.0, pitch, 0.0]),
    'controlsState': log.ControlsState(longControlState=LongCtrlState.pid if enabled else LongCtrlState.off, forceDecel=force_decel),
    'selfdriveState': log.SelfdriveState(),
    'vehicleParameters': log.VehicleParameters(),
  }


class TestPlannerHook(unittest.TestCase):
  def setUp(self):
    # CoastLogger writes under /data; it is not what is being tested here
    patcher = mock.patch.object(CoastLogger, "update", lambda self, sm: None)
    patcher.start()
    self.addCleanup(patcher.stop)
    self.planner = LongitudinalPlanner(CarInterface.get_non_essential_params(CAR.HONDA_CIVIC), init_v=V_CRUISE + 2)

  def run_planner(self, acm_on, steps=60, **kw):
    out = []
    with mock.patch.dict(DP_LON, {"dp_lon_acm": acm_on}):
      for _ in range(steps):
        self.planner.update(_messages(V_CRUISE + 2, **kw))
        out.append(float(self.planner.output_a_target))
    return out

  def test_off_brakes_back_to_the_set_speed(self):
    self.assertAlmostEqual(self.run_planner(False)[-1], A_CRUISE_MIN, places=3)
    self.assertFalse(self.planner.acm.active)

  def test_on_coasts_on_the_flat(self):
    self.assertAlmostEqual(self.run_planner(True)[-1], COAST_FLAT, places=3)

  def test_on_does_not_brake_downhill(self):
    self.assertGreater(self.run_planner(True, pitch=DOWNHILL)[-1], 0.0)

  def test_force_decel_is_not_coasted(self):
    self.assertAlmostEqual(self.run_planner(True, force_decel=True)[-1], A_FORCE_DECEL_MIN, places=3)

  def test_disengaged_is_left_alone(self):
    self.run_planner(True, enabled=False)
    self.assertFalse(self.planner.acm.active)

  def test_braking_ramps_back_in_when_acm_lets_go(self):
    self.run_planner(True, pitch=DOWNHILL)
    out = self.run_planner(True, pitch=DOWNHILL, lead=40.0)   # a lead inside 3 s: ACM lets go
    self.assertFalse(self.planner.acm.active)
    self.assertLess(out[-1], 0.0)
    self.assertLess(np.max(np.abs(np.diff(out))), 0.1)   # upstream's jerk limit, not a step


if __name__ == "__main__":
  unittest.main()
