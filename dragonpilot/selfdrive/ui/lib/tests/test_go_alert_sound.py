import unittest
from unittest import mock

from openpilot.cereal import messaging
from dragonpilot.selfdrive.ui.lib.go_alert import GO_ACCEL, GearShifter
from dragonpilot.selfdrive.ui.lib.go_alert_sound import GO_ALERT, GoAlertReader
from openpilot.selfdrive.ui.soundd import AudibleAlert, Soundd, sound_list


def reader(enabled):
  # not the real Params: tests run in parallel and share one store
  with mock.patch('dragonpilot.selfdrive.ui.lib.go_alert_sound.Params') as params:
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
