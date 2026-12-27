# Copyright (c) 2026, Rick Lan
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, and/or sublicense,
# for non-commercial purposes only, subject to the following conditions:
#
# - The above copyright notice and this permission notice shall be included in
#   all copies or substantial portions of the Software.
# - Commercial use (e.g. use in a product, service, or activity intended to
#   generate revenue) is prohibited without explicit written permission from
#   the copyright holder.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
# PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
# SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

"""dashy extractors and display units: the numbers and placeholders the HUD shows,
driven with real cereal messages rather than stubs so a renamed field fails here too."""

import openpilot.cereal.messaging as messaging
from openpilot.common.test import OpenpilotTestCase
from dragonpilot.dashy import extractors, units


class _SM:
  """The slice of SubMaster the extractors read. Each keyword is a topic and the
  function that fills its default message."""

  def __init__(self, invalid=(), **fill):
    self.events = {t: messaging.new_message(t) for t in fill}
    self.valid = {t: t not in invalid for t in fill}
    for t, f in fill.items():
      f(self[t])

  def __getitem__(self, topic):
    return getattr(self.events[topic], topic)


def _ego(v_ego):
  return lambda cs: setattr(cs, 'vEgo', v_ego)


def _lead_one(d_rel, v_rel, v_ego, **kw):
  def lead(rs):
    rs.leadOne.present, rs.leadOne.dRel, rs.leadOne.vRel = True, d_rel, v_rel
  return extractors.extract_radar_state(_SM(radarState=lead, carState=_ego(v_ego), **kw))['leadOne']


def _track_distances(**kw):
  """Three tracks at 10, 20 and 30 m; track 1 is the lead, track 2 paces the car."""
  def lead(rs):
    rs.leadOne.present, rs.leadOne.radarTrackId = True, 1

  def tracks(lt):
    for pt, (track_id, v_rel) in zip(lt.init('points', 3), ((1, -8.0), (2, 0.2), (3, -8.0)), strict=True):
      pt.trackId, pt.vRel, pt.dRel = track_id, v_rel, track_id * 10.0
  return [p['d'] for p in extractors.extract_live_tracks(_SM(radarTracks=tracks, radarState=lead, **kw))['points']]


def _set_speed(v_cruise_cluster, v_cruise):
  def fill(cs):
    cs.vCruiseCluster, cs.vCruise = v_cruise_cluster, v_cruise
  return extractors.extract_car_state(_SM(carState=fill))['setSpeed']


class TestExtractors(OpenpilotTestCase):
  def setUp(self):
    self.addCleanup(units.set_metric, True)

  # ---- lead ----
  def test_no_lead_shows_placeholders(self):
    lead = extractors.extract_radar_state(_SM(radarState=lambda rs: None, carState=_ego(20.0)))['leadOne']
    assert (lead['status'], lead['distValue'], lead['speedValue'], lead['ttcValue'], lead['ttcUrgent']) == (False, "--", "--", "—", False)

  def test_lead_in_metric_and_imperial(self):
    lead = _lead_one(40.0, -5.0, 20.0)
    assert (lead['distValue'], lead['distUnit'], lead['speedValue'], lead['speedUnit']) == ("40.0", "m", "54.0", "km/h")
    units.set_metric(False)
    lead = _lead_one(40.0, -5.0, 20.0)
    assert (lead['distValue'], lead['distUnit'], lead['speedValue'], lead['speedUnit']) == ("131.2", "ft", "33.6", "mph")

  def test_ttc_shown_only_under_five_seconds(self):
    lead = _lead_one(40.0, -5.0, 20.0)
    assert (lead['ttcValue'], lead['ttcUrgent']) == ("2.0", True)
    lead = _lead_one(100.0, -5.0, 20.0)  # exactly 5.0 s
    assert (lead['ttcValue'], lead['ttcUrgent']) == ("—", False)

  def test_lead_speed_never_negative(self):
    assert _lead_one(40.0, -30.0, 20.0)['speedValue'] == "0.0"

  def test_lead_without_valid_car_state(self):
    # ego speed unknown: read as standstill, so no TTC rather than a made-up one
    lead = _lead_one(40.0, 5.0, 20.0, invalid=('carState',))
    assert (lead['speedValue'], lead['ttcValue'], lead['ttcUrgent']) == ("18.0", "—", False)

  # ---- radar tracks ----
  def test_tracks_drop_the_lead_and_what_keeps_pace(self):
    assert _track_distances() == [30.0]

  def test_tracks_keep_the_lead_while_radar_state_is_invalid(self):
    assert _track_distances(invalid=('radarState',)) == [10.0, 30.0]

  def test_tracks_survive_a_missing_topic(self):
    assert extractors.extract_live_tracks(_SM()) == {'points': []}

  # ---- set speed ----
  def test_set_speed_falls_back_from_cluster_to_cruise_to_unset(self):
    assert _set_speed(100.0, 90.0) == 100
    assert _set_speed(0.0, 90.0) == 90
    assert _set_speed(255.0, 90.0) == 90
    assert _set_speed(0.0, 255.0) == units.SET_SPEED_NA
    assert _set_speed(0.0, 0.0) == units.SET_SPEED_NA
    units.set_metric(False)
    assert _set_speed(100.0, 90.0) == 62

  def test_cluster_speed_falls_back_to_ego_speed(self):
    assert extractors.extract_car_state(_SM(carState=_ego(10.0)))['speedClusterDisplay'] == "36"

  # ---- units ----
  def test_speed_and_temperature_formatting(self):
    assert (units.format_speed(10.0), units.format_speed(-1.0), units.format_temp(50.0), units.format_temp(0.0)) == ("36", "0", "50°", "--")
    units.set_metric(False)
    assert (units.format_speed(10.0), units.format_temp(50.0)) == ("22", "122°")

  def test_metric_preference_follows_the_param_and_defaults_to_metric(self):
    class _Params:
      def __init__(self, value):
        self.value = value

      def get_bool(self, key):
        if self.value is None:
          raise RuntimeError("params unavailable")
        return self.value

    units.refresh_metric_preference(_Params(False))
    assert not units.is_metric()
    units.refresh_metric_preference(_Params(None))
    assert units.is_metric()
