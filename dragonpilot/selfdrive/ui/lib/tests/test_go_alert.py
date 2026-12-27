import unittest
from types import SimpleNamespace

from dragonpilot.selfdrive.ui.lib.go_alert import ARM_TIME, GO_ACCEL, LEAD_STOPPED, GearShifter, GoAlert

DT = 0.05
STOP = {'should_stop': True, 'accel': -0.5}   # red light, or a queue the model will not drive into
GO = {'should_stop': False, 'accel': GO_ACCEL + 0.1}


class Sim:
  """A stopped car in drive with no lead, unless a step says otherwise."""
  def __init__(self):
    self.go_alert, self.t = GoAlert(), 0.

  def run(self, seconds, standstill=True, gear=GearShifter.drive, should_stop=False, accel=0., lead_v=None):
    """Number of chimes over the period."""
    chimes = 0
    for _ in range(round(seconds / DT)):
      chimes += self.go_alert.update(self.t, standstill, gear, should_stop, accel, lead_v)
      self.t += DT
    return chimes


class TestGoAlert(unittest.TestCase):
  def setUp(self):
    self.sim = Sim()

  def test_green_light_chimes_once(self):
    self.assertEqual(self.sim.run(10, **STOP), 0)
    self.assertEqual(self.sim.run(DT, **GO), 1)
    # still sitting there with the way clear: the driver has been told
    self.assertEqual(self.sim.run(30, **GO), 0)

  def test_lead_pulling_away_chimes(self):
    # the model would go, the car ahead has not
    self.assertEqual(self.sim.run(10, lead_v=0., **GO), 0)
    self.assertEqual(self.sim.run(DT, lead_v=LEAD_STOPPED + 0.1, **GO), 1)

  def test_lead_gone_from_view_chimes(self):
    self.sim.run(10, lead_v=0., **GO)
    self.assertEqual(self.sim.run(DT, lead_v=None, **GO), 1)

  def test_model_must_want_to_move(self):
    # shouldStop drops at 0.1 m/s^2, well before the model means it
    self.sim.run(10, **STOP)
    self.assertEqual(self.sim.run(10, should_stop=False, accel=GO_ACCEL), 0)
    self.assertEqual(self.sim.run(DT, **GO), 1)

  def test_short_stop_owes_nothing(self):
    # stop-and-creep: never held long enough to have looked away
    self.sim.run(ARM_TIME - 2 * DT, **STOP)
    self.assertEqual(self.sim.run(5, **GO), 0)

  def test_arming_needs_one_unbroken_hold(self):
    for _ in range(5):
      self.sim.run(ARM_TIME / 2, **STOP)
      self.assertEqual(self.sim.run(DT, **GO), 0)

  def test_chimes_again_after_being_held_again(self):
    # the queue creeps one car length and stops: two waits, two chimes
    self.sim.run(10, lead_v=0., **GO)
    self.assertEqual(self.sim.run(1, lead_v=2., **GO), 1)
    self.assertEqual(self.sim.run(10, lead_v=0., **GO), 0)
    self.assertEqual(self.sim.run(1, lead_v=2., **GO), 1)

  def test_brief_block_after_a_chime_does_not_rearm(self):
    self.sim.run(10, **STOP)
    self.assertEqual(self.sim.run(1, **GO), 1)
    self.sim.run(ARM_TIME / 2, **STOP)
    self.assertEqual(self.sim.run(5, **GO), 0)

  def test_moving_off_clears_the_wait(self):
    # armed, then the driver goes before the light does: nothing carries into the next stop
    self.sim.run(10, **STOP)
    self.sim.run(DT, standstill=False, **STOP)
    self.assertEqual(self.sim.run(5, **GO), 0)

  def test_not_in_a_forward_gear(self):
    for gear in (GearShifter.park, GearShifter.neutral, GearShifter.reverse):
      with self.subTest(gear=gear):
        sim = Sim()
        sim.run(10, gear=gear, **STOP)
        self.assertEqual(sim.run(5, gear=gear, **GO), 0)
        # and shifting back into drive does not inherit the wait
        self.assertEqual(sim.run(5, **GO), 0)

  def test_other_forward_gears_and_unknown_count(self):
    # a car that reports no gear at all must still chime
    for gear in (GearShifter.unknown, GearShifter.sport, GearShifter.low, GearShifter.manumatic):
      with self.subTest(gear=gear):
        sim = Sim()
        sim.run(10, gear=gear, **STOP)
        self.assertEqual(sim.run(DT, gear=gear, **GO), 1)

  def test_update_sm_ignores_a_lead_that_is_not_there(self):
    # an absent lead still carries vLead 0; read as a stopped car it would hold the chime back for good
    def sm(present):
      return {'carState': SimpleNamespace(standstill=True, gearShifter=GearShifter.drive),
              'modelV2': SimpleNamespace(action=SimpleNamespace(shouldStop=False, desiredAcceleration=GO_ACCEL + 0.1)),
              'radarState': SimpleNamespace(leadOne=SimpleNamespace(present=present, vLead=0.))}
    for present, chimes in ((False, True), (True, False)):
      with self.subTest(present=present):
        go_alert = GoAlert()
        go_alert.armed = True
        self.assertEqual(go_alert.update_sm(0., sm(present)), chimes)


if __name__ == "__main__":
  unittest.main()
