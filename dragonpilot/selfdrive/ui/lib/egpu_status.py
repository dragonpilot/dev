"""
dp - eGPU (chestnut) status, reduced to a single enum.

The mici UI splits this across two widgets: a readiness icon on the home screen
(layouts/home.py) and a four-state running icon in the onroad HUD
(onroad/hud_renderer.py). tici/tizi have neither, so the onroad border corners
carry the whole story. This module holds the state decision only - no drawing -
so it can be unit tested.
"""
from enum import Enum

from openpilot.selfdrive.ui.ui_state import ChestnutState


class EgpuStatus(Enum):
  ABSENT = "absent"            # no chestnut attached -> draw nothing
  NOT_COMPILED = "not_compiled"  # attached, but the big model was never built
  DOWNLOADING = "downloading"  # attached, the big model is being fetched
  DOWNLOADED = "downloaded"    # fetched during this drive; modeld loads it next drive
  LOADING = "loading"          # big model is coming up
  FAILED = "failed"            # attached and compiled, but not running
  FALLBACK = "fallback"        # engaged on the small model after a big-model failure
  RUNNING = "running"          # modeld is running on the eGPU


def egpu_status(state: ChestnutState, small_model_engaged: bool, downloading: bool = False,
                downloaded_this_drive: bool = False) -> EgpuStatus:
  """Lay dp's own states over upstream's ChestnutState.

  What "loading" and "failed" mean is decided once, in ui_state._update_chestnut_state, which the mici HUD
  reads as well - so the two UIs cannot drift. dp adds only what upstream has no state for:

  small_model_engaged   -- the driver engaged on the small model, so a failure is no longer news
  downloading           -- the big model is being fetched
  downloaded_this_drive -- the model appeared after this drive started

  A model that arrives mid-drive is compiled but not active - which would otherwise
  read as FAILED for the rest of the drive. modeld only loads it when it next starts.
  """
  # READY is upstream's offroad state: attached and compiled, with nothing running to report on
  if state in (ChestnutState.DISCONNECTED, ChestnutState.READY):
    return EgpuStatus.ABSENT
  if downloaded_this_drive and state != ChestnutState.ACTIVE:
    return EgpuStatus.DOWNLOADED
  if state == ChestnutState.UNCOMPILED:
    return EgpuStatus.DOWNLOADING if downloading else EgpuStatus.NOT_COMPILED
  if state == ChestnutState.LOADING:
    return EgpuStatus.LOADING
  if state == ChestnutState.FAILED:
    return EgpuStatus.FALLBACK if small_model_engaged else EgpuStatus.FAILED
  return EgpuStatus.RUNNING
