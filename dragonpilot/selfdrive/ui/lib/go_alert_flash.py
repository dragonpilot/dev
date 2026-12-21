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

dp - go-alert, the UI's side: the road view tints green and fades as the chime plays. The decision is go_alert.py.
"""
import raylib_nb as rl

from openpilot.selfdrive.ui.ui_state import ui_state
from dragonpilot.selfdrive.ui.lib.go_alert import GoAlert

# Guesses, not yet looked at on a device.
FLASH_COLOR = rl.Color(0x00, 0xE0, 0x60, 0xFF)  # brighter than the engaged border, which is already green
FLASH_PEAK = 0.35   # of opaque - a tint, so the road stays visible and a dark cabin is not lit up
FLASH_TIME = 1.5    # s to fade out
RESUME_GAP = 1.0    # s without a frame: a new drive, or the road view was covered


def flash_alpha(elapsed: float) -> float:
  return FLASH_PEAK * min(max(1. - elapsed / FLASH_TIME, 0.), 1.)


class GoAlertFlash:
  """Off, this reads no messages and draws nothing - the road view is as upstream."""

  def __init__(self):
    self.go_alert = GoAlert()
    self.enabled = False
    self.last_t = self.flash_t = float('-inf')

  def update(self, t: float) -> float:
    """Opacity of the tint this frame."""
    # The UI outlives a drive and only draws this view while it shows, so on the way back in the wait
    # being timed is stale and the toggle may have changed. soundd restarts each drive and has neither problem.
    if t - self.last_t > RESUME_GAP:
      self.go_alert.reset()
      self.enabled = ui_state.params.get_bool("dp_dev_go_alert")
    self.last_t = t
    if not self.enabled:
      return 0.

    if self.go_alert.update_sm(t, ui_state.sm):
      self.flash_t = t
    return flash_alpha(t - self.flash_t)

  def render(self, rect: rl.Rectangle):
    alpha = self.update(rl.get_time())
    if alpha > 0.:
      rl.draw_rectangle_rec(rect, rl.fade(FLASH_COLOR, alpha))


go_alert_flash = GoAlertFlash()
