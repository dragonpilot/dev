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

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

ESCC module tests.
"""
from opendbc.can import CANPacker
from opendbc.car.hyundai.escc import ESCC, EsccBus

# HyundaiFlags.ESCC lands in Task 2; the module must not depend on values.py load order,
# so ESCC takes raw flags. 2 ** 27 is the value Task 2 assigns.
ESCC_FLAG = 2 ** 27


class TestEsccModule:
  def test_msg_id(self):
    assert ESCC.MSG_ID == 0x2AB

  def test_enabled_flag(self):
    assert ESCC(ESCC_FLAG).enabled
    assert not ESCC(0).enabled

  def test_bus_key(self):
    assert EsccBus.escc == "escc"

  def test_update_scc12_injects_mirror(self):
    escc = ESCC(ESCC_FLAG)
    escc.cmd_act = 1
    escc.aeb_warning = 2
    escc.aeb_dec_cmd_act = 1
    escc.aeb_dec_cmd = 0.5
    values = {}
    escc.update_scc12(values)
    assert values["AEB_CmdAct"] == 1
    assert values["CF_VSM_Warn"] == 2
    assert values["CF_VSM_DecCmdAct"] == 1
    assert values["CR_VSM_DecCmd"] == 0.5
    assert values["AEB_Status"] == 2  # AEB enabled on dash

  def test_update_states_from_parser(self):
    escc = ESCC(ESCC_FLAG)
    parser = escc.get_parser()
    packer = CANPacker("hyundai_escc")
    msg = packer.make_can_msg("ESCC", 0, {
      "AEB_CmdAct": 1,
      "CF_VSM_Warn_SCC12": 2,
      "CF_VSM_DecCmdAct_SCC12": 1,
      "CR_VSM_DecCmd_SCC12": 0.5,
    })
    parser.update([0, [msg]])
    escc.update_states(parser)
    assert escc.cmd_act == 1
    assert escc.aeb_warning == 2
    assert escc.aeb_dec_cmd_act == 1
    assert abs(escc.aeb_dec_cmd - 0.5) < 0.011  # signal scale is 0.01

  def test_parser_reads_lead_signals(self):
    escc = ESCC(ESCC_FLAG)
    parser = escc.get_parser()
    packer = CANPacker("hyundai_escc")
    msg = packer.make_can_msg("ESCC", 0, {
      "ACC_ObjStatus": 1,
      "ACC_ObjDist": 42.5,
      "ACC_ObjRelSpd": -3.2,
      "ACC_ObjLatPos": 1.5,
    })
    parser.update([0, [msg]])
    vl = parser.vl["ESCC"]
    assert abs(vl["ACC_ObjDist"] - 42.5) < 0.11
    assert abs(vl["ACC_ObjRelSpd"] - (-3.2)) < 0.11
    assert abs(vl["ACC_ObjLatPos"] - 1.5) < 0.11
    assert vl["ACC_ObjStatus"] == 1


from opendbc.car import gen_empty_fingerprint
from opendbc.car.hyundai.interface import CarInterface
from opendbc.car.hyundai.values import CAR, HyundaiFlags, HyundaiSafetyFlags

RADAR_TRACK_ADDR = 0x500  # first Mando radar track message, bus 1


def _get_params(with_escc, with_radar_tracks=False, candidate=CAR.HYUNDAI_SONATA):
  fingerprint = gen_empty_fingerprint()
  if with_escc:
    fingerprint[0][ESCC.MSG_ID] = 8
  if with_radar_tracks:
    fingerprint[1][RADAR_TRACK_ADDR] = 8
  return CarInterface.get_params(candidate, fingerprint, [], alpha_long=True, is_release=False, docs=False)


class TestEsccDetection:
  def test_no_escc_no_flag(self):
    CP = _get_params(with_escc=False)
    assert not (CP.flags & HyundaiFlags.ESCC.value)
    assert not (CP.safetyConfigs[-1].safetyParam & HyundaiSafetyFlags.ESCC.value)

  def test_escc_detected(self):
    CP = _get_params(with_escc=True)
    assert CP.flags & HyundaiFlags.ESCC.value
    assert CP.safetyConfigs[-1].safetyParam & HyundaiSafetyFlags.ESCC.value
    assert not CP.radarUnavailable

  def test_escc_lead_fallback_when_no_tracks(self):
    CP = _get_params(with_escc=True, with_radar_tracks=False)
    assert CP.flags & HyundaiFlags.ESCC_LEAD.value

  def test_escc_tracks_path_when_tracks_fingerprinted(self):
    # HYUNDAI_SONATA is a Mando-radar platform with Bus.radar in its DBC config
    CP = _get_params(with_escc=True, with_radar_tracks=True)
    assert CP.flags & HyundaiFlags.ESCC.value
    assert not (CP.flags & HyundaiFlags.ESCC_LEAD.value)
    assert not CP.radarUnavailable

  def test_canfd_never_detects_escc(self):
    fingerprint = gen_empty_fingerprint()
    fingerprint[0][ESCC.MSG_ID] = 8
    CP = CarInterface.get_params(CAR.HYUNDAI_IONIQ_5, fingerprint, [], alpha_long=True, is_release=False, docs=False)
    assert not (CP.flags & HyundaiFlags.ESCC.value)
