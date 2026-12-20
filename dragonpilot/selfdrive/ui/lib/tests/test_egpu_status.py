import unittest

from openpilot.selfdrive.ui.ui_state import ChestnutState
from dragonpilot.selfdrive.ui.lib.egpu_status import EgpuStatus, egpu_status

C = ChestnutState


def status(state=C.ACTIVE, small_model_engaged=False, **kw):
  """Healthy running eGPU by default; override one signal per test."""
  return egpu_status(state, small_model_engaged, **kw)


class TestEgpuStatus(unittest.TestCase):
  def test_upstream_states_map_one_to_one(self):
    # with none of dp's own signals set, the corners say exactly what upstream decided
    expected = {C.DISCONNECTED: EgpuStatus.ABSENT, C.READY: EgpuStatus.ABSENT, C.UNCOMPILED: EgpuStatus.NOT_COMPILED,
                C.LOADING: EgpuStatus.LOADING, C.ACTIVE: EgpuStatus.RUNNING, C.FAILED: EgpuStatus.FAILED}
    self.assertEqual({s: status(s) for s in C}, expected)

  def test_absent_wins_over_everything(self):
    # no chestnut -> nothing is drawn, regardless of any other signal
    for s in (C.DISCONNECTED, C.READY):
      self.assertEqual(status(s, small_model_engaged=True, downloading=True, downloaded_this_drive=True), EgpuStatus.ABSENT)

  def test_fallback_needs_a_failure(self):
    # engaged on the small model, but only counts once the big model has failed
    self.assertEqual(status(C.FAILED, small_model_engaged=True), EgpuStatus.FALLBACK)
    for s in (C.ACTIVE, C.LOADING, C.UNCOMPILED):
      self.assertEqual(status(s, small_model_engaged=True), status(s))

  # --- download -----------------------------------------------------------
  def test_downloading_replaces_not_compiled(self):
    self.assertEqual(status(C.UNCOMPILED, downloading=True), EgpuStatus.DOWNLOADING)

  def test_downloading_only_while_uncompiled(self):
    for s in (C.LOADING, C.ACTIVE, C.FAILED):
      self.assertEqual(status(s, downloading=True), status(s))

  def test_model_arriving_mid_drive_is_downloaded_not_failed(self):
    # compiled now, but modeld started without it, which upstream reads as a failure
    self.assertEqual(status(C.FAILED, downloaded_this_drive=True), EgpuStatus.DOWNLOADED)
    self.assertEqual(status(C.FAILED, small_model_engaged=True, downloaded_this_drive=True), EgpuStatus.DOWNLOADED)
    self.assertEqual(status(C.LOADING, downloaded_this_drive=True), EgpuStatus.DOWNLOADED)

  def test_downloaded_gives_way_once_the_model_runs(self):
    self.assertEqual(status(C.ACTIVE, downloaded_this_drive=True), EgpuStatus.RUNNING)


if __name__ == "__main__":
  unittest.main()
