import unittest
from types import SimpleNamespace
from unittest import mock

from dragonpilot.selfdrive.ui.lib import go_alert_flash as gf
from dragonpilot.selfdrive.ui.lib.go_alert import ARM_TIME, GO_ACCEL, GearShifter
from dragonpilot.selfdrive.ui.lib.go_alert_flash import FLASH_PEAK, FLASH_TIME, RESUME_GAP, GoAlertFlash, flash_alpha

DT = 0.05


class Car:
  """ui_state as the flash sees it: a stopped car in drive with no lead, held by the model until go()."""
  def __init__(self, enabled=True):
    self.enabled, self.reads = enabled, 0
    self.action = SimpleNamespace(shouldStop=True, desiredAcceleration=-0.5)
    self.params = SimpleNamespace(get_bool=lambda key: {"dp_dev_go_alert": self.enabled}[key])
    self.flash, self.t = GoAlertFlash(), 100.

  @property
  def sm(self):
    self.reads += 1
    return {'carState': SimpleNamespace(standstill=True, gearShifter=GearShifter.drive),
            'modelV2': SimpleNamespace(action=self.action),
            'radarState': SimpleNamespace(leadOne=SimpleNamespace(present=False, vLead=0.))}

  def go(self):
    self.action = SimpleNamespace(shouldStop=False, desiredAcceleration=GO_ACCEL + 0.1)

  def run(self, seconds):
    """Opacity on each frame of the period."""
    alphas = []
    with mock.patch.object(gf, 'ui_state', self):
      for _ in range(round(seconds / DT)):
        alphas.append(self.flash.update(self.t))
        self.t += DT
    return alphas


class TestFlashAlpha(unittest.TestCase):
  def test_fades_from_the_peak_to_nothing(self):
    self.assertEqual(flash_alpha(0.), FLASH_PEAK)
    self.assertAlmostEqual(flash_alpha(FLASH_TIME / 2), FLASH_PEAK / 2)
    self.assertEqual(flash_alpha(FLASH_TIME), 0.)
    self.assertEqual(flash_alpha(float('inf')), 0.)   # never flashed


class TestGoAlertFlash(unittest.TestCase):
  def test_off_reads_nothing_and_never_tints(self):
    car = Car(enabled=False)
    car.run(ARM_TIME + 1)
    car.go()
    self.assertFalse(any(car.run(1)))
    self.assertEqual(car.reads, 0)

  def test_flashes_once_when_the_wait_ends_then_fades_out(self):
    car = Car()
    self.assertFalse(any(car.run(ARM_TIME + 1)))
    car.go()
    alphas = car.run(FLASH_TIME + 1)
    self.assertEqual(alphas[0], FLASH_PEAK)
    fade = alphas[:round(FLASH_TIME / DT)]
    self.assertEqual(fade, sorted(fade, reverse=True))
    self.assertFalse(any(alphas[round(FLASH_TIME / DT) + 1:]))

  def test_a_wait_from_before_the_view_was_covered_is_forgotten(self):
    # armed at the last light of one drive, then the first frame of the next asks to go
    car = Car()
    car.run(ARM_TIME + 1)
    car.t += RESUME_GAP + 1
    car.go()
    self.assertFalse(any(car.run(1)))

  def test_the_toggle_is_picked_up_when_the_view_comes_back(self):
    car = Car(enabled=False)
    car.run(1)
    car.enabled = True
    car.run(1)
    self.assertEqual(car.reads, 0)   # still showing: the param is not read every frame
    car.t += RESUME_GAP + 1
    car.run(ARM_TIME + 1)
    car.go()
    self.assertEqual(car.run(DT), [FLASH_PEAK])

  def test_render_draws_the_tint_only_while_it_shows(self):
    car = Car()
    car.run(ARM_TIME + 1)
    with mock.patch.object(gf, 'ui_state', car), mock.patch.object(gf.rl, 'get_time', side_effect=lambda: car.t), \
         mock.patch.object(gf.rl, 'draw_rectangle_rec') as draw:
      car.flash.render('rect')
      draw.assert_not_called()
      car.go()
      car.flash.render('rect')
      (rect, color), _ = draw.call_args
      self.assertEqual((rect, color.a), ('rect', int(255 * FLASH_PEAK)))


if __name__ == "__main__":
  unittest.main()
