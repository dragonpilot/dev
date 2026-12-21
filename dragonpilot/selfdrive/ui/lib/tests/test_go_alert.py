import unittest
from unittest import mock

from openpilot.cereal import messaging
from dragonpilot.selfdrive.ui.lib.go_alert import ARM_TIME, GO_ACCEL, GO_ALERT, LEAD_STOPPED, GearShifter, GoAlert, GoAlertReader
from openpilot.selfdrive.ui.soundd import AudibleAlert, Soundd, sound_list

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


def reader(enabled):
  # not the real Params: tests run in parallel and share one store
  with mock.patch('dragonpilot.selfdrive.ui.lib.go_alert.Params') as params:
    params.return_value.get_bool.side_effect = {"dp_dev_go_alert": enabled}.__getitem__
    return GoAlertReader()


class TestGoAlertReader(unittest.TestCase):
  def test_off_opens_nothing_and_never_chimes(self):
    r = reader(False)
    self.assertIsNone(r.sm)
    self.assertFalse(any(r.update() for _ in range(100)))

  def test_on_reads_the_fields_the_decision_needs(self):
    # a renamed cereal field (LeadData.status became present in 0.11.2) has to fail here, not in the car
    r = reader(True)
    self.assertFalse(r.update())   # nothing received: defaults are a moving car

    held = messaging.new_message('carState')
    held.carState.standstill = True
    held.carState.gearShifter = GearShifter.drive
    r.sm.data['carState'] = held.carState.as_reader()
    self.assertEqual([r.update() for _ in range(3)], [False] * 3)   # no model yet: accel 0 is not a go

    go = messaging.new_message('modelV2')
    go.modelV2.action.desiredAcceleration = GO_ACCEL + 0.1
    lead = messaging.new_message('radarState')
    lead.radarState.leadOne.present = True
    stop = messaging.new_message('modelV2')
    stop.modelV2.action.shouldStop = True
    stop.modelV2.action.desiredAcceleration = GO_ACCEL + 0.1   # so only shouldStop is holding it
    for msg, blocked in ((stop, True), (go, False)):
      r.sm.data['modelV2'] = msg.modelV2.as_reader()
      r.sm.data['radarState'] = lead.radarState.as_reader()
      r.go_alert.reset()
      r.go_alert.armed = True
      # a stopped lead holds the chime back either way
      self.assertFalse(r.update())
      r.sm.data['radarState'] = messaging.new_message('radarState').radarState.as_reader()
      self.assertEqual(r.update(), not blocked)



class TestGoAlertSound(unittest.TestCase):
  def test_soundd_loads_the_chime(self):
    # soundd loads every sound at start, toggle or not: a missing or misformatted wav stops it for everyone
    self.assertIn(GO_ALERT, Soundd().loaded_sounds)

  def test_plays_through_once_then_clears(self):
    # selfdriveState says "no alert" on every pass; a looping entry would be cut by the first one
    self.assertEqual(sound_list[GO_ALERT][1], 1)
    soundd = Soundd()
    soundd.update_alert(GO_ALERT)
    remaining = len(soundd.loaded_sounds[GO_ALERT])
    while remaining > 0:
      soundd.update_alert(AudibleAlert.none)
      self.assertEqual(soundd.current_alert, GO_ALERT)
      remaining -= len(soundd.get_sound_data(2400))
    soundd.update_alert(AudibleAlert.none)
    self.assertEqual(soundd.current_alert, AudibleAlert.none)


if __name__ == "__main__":
  unittest.main()
