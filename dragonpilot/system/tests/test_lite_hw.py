import unittest
from unittest import mock

from openpilot.common.hardware.comma.amplifier import Amplifier
from dragonpilot.system.hardware import lite_hw


class FakeBus:
  def __init__(self, *results):
    self.results = list(results)
    self.reads = []

  def __enter__(self):
    return self

  def __exit__(self, *args):
    pass

  def read_byte_data(self, addr, register, force=False):
    self.reads.append((addr, register, force))
    result = self.results.pop(0)
    if isinstance(result, Exception):
      raise result
    return result


class TestAmpMissing(unittest.TestCase):
  def test_amp_answers(self):
    bus = FakeBus(0x43)
    self.assertFalse(lite_hw.amp_missing(bus, delay=0))
    self.assertEqual(bus.reads, [(Amplifier.AMP_ADDRESS, 0x00, True)])

  def test_amp_never_answers(self):
    bus = FakeBus(*[OSError()] * lite_hw.TRIES)
    self.assertTrue(lite_hw.amp_missing(bus, delay=0))
    self.assertEqual(len(bus.reads), lite_hw.TRIES)

  def test_one_failed_read_is_not_lite(self):
    bus = FakeBus(OSError(), 0x43)
    self.assertFalse(lite_hw.amp_missing(bus, delay=0))

  def test_broken_probe_is_not_lite(self):
    with self.assertRaises(TypeError):
      lite_hw.amp_missing(FakeBus(TypeError()), delay=0)


class TestMain(unittest.TestCase):
  def test_exit_codes(self):
    for bus, code in ((FakeBus(*[OSError()] * lite_hw.TRIES), 0), (FakeBus(0x43), 1)):
      with mock.patch.object(lite_hw, "SMBus", return_value=bus), mock.patch.object(lite_hw.time, "sleep"):
        self.assertEqual(lite_hw.main(), code)

  def test_bus_that_cannot_open_is_not_lite(self):
    # the regression: a probe that could not run used to look the same as "no amplifier"
    for err in (FileNotFoundError, PermissionError):
      with mock.patch.object(lite_hw, "SMBus", side_effect=err), self.assertRaises(err):
        lite_hw.main()


if __name__ == "__main__":
  unittest.main()
