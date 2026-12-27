#!/usr/bin/env python3
import unittest

from opendbc.car.subaru.values import SubaruSafetyFlags
from opendbc.safety.tests.test_subaru import SUBARU_MAIN_BUS, lkas_tx_msgs, \
                                             TestSubaruStockLongitudinalSafetyBase, TestSubaruTorqueSafetyBase


# The name keeps the TestSubaruGen prefix on purpose: test_tx_hook_on_wrong_safety_mode skips pairs of
# TestSubaruGen* classes, which share one safety mode and one TX list. Any other name needs an edit to common.py.
class TestSubaruGen1Impreza2018TorqueSafety(TestSubaruStockLongitudinalSafetyBase, TestSubaruTorqueSafetyBase):
  # Must match SUBARU_IMPREZA_2018_STEERING_LIMITS in subaru.h and CarControllerParams for SUBARU_IMPREZA.
  # Without the flag the stock 2047 limit applies, which TestSubaruGen1TorqueStockLongitudinalSafety pins.
  SAFETY_PARAM = SubaruSafetyFlags.IMPREZA_2018

  TX_MSGS = lkas_tx_msgs(SUBARU_MAIN_BUS)

  MAX_RATE_UP = 60
  MAX_RATE_DOWN = 60
  MAX_TORQUE_LOOKUP = [0], [3071]


# the imported bases would otherwise be collected and run a second time from this module
del TestSubaruStockLongitudinalSafetyBase, TestSubaruTorqueSafetyBase


if __name__ == "__main__":
  unittest.main()
