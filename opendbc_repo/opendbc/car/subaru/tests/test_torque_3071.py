import unittest

from opendbc.car.subaru.interface import CarInterface
from opendbc.car.subaru.values import CAR, CarControllerParams, SubaruSafetyFlags

RAISED = (3071, 60, 60)  # SUBARU_IMPREZA_2018_STEERING_LIMITS in safety/modes/subaru.h


class TestTorque3071(unittest.TestCase):
  def test_car_and_safety_limits_move_together(self):
    # the panda runs the raised limits exactly where the car side sends them. A panda that is looser only widens
    # what a fault may command; one whose rate limit is tighter than the car's drops the frames that exceed it.
    raised = set()
    for car in CAR:
      CP = CarInterface.get_non_essential_params(car)
      p = CarControllerParams(CP)
      car_side = (p.STEER_MAX, p.STEER_DELTA_UP, p.STEER_DELTA_DOWN) == RAISED
      safety_side = bool(CP.safetyConfigs[0].safetyParam & SubaruSafetyFlags.IMPREZA_2018)
      self.assertEqual(car_side, safety_side, car)
      if car_side:
        raised.add(car)
    self.assertEqual(raised, {CAR.SUBARU_IMPREZA})


if __name__ == "__main__":
  unittest.main()
