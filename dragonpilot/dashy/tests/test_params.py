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

"""Tier 2 - what dashy lets a LAN client read and write: the settings conditions, the
param allowlist, the typed read/write paths and the car-params gate. No server needed."""

import json

from openpilot.common.test import OpenpilotTestCase
from dragonpilot.dashy.dashy_server import cache, handlers, params_util
from dragonpilot.dashy.tests.helpers import car_params_bytes


class _FakeParams:
  """Params with a chosen type per key, so the typed paths need no registered key."""

  def __init__(self, types=None, store=None):
    self.types, self.store = types or {}, store or {}

  def get_type(self, key):
    return self.types.get(key, 0)

  def get(self, key):
    return self.store.get(key)

  def get_bool(self, key):
    return bool(self.store.get(key))

  def put(self, key, value):
    self.store[key] = value

  put_bool = put


class _BrokenParams:
  def get(self, key):
    raise RuntimeError("params unavailable")

  get_bool = get


class TestDashyParams(OpenpilotTestCase):
  # ---- settings conditions ----
  def test_eval_condition(self):
    ctx = {'brand': 'toyota', 'openpilotLongitudinalControl': True, 'LITE': False, 'level': 2}
    for cond, want in [
      (None, True),
      ('', True),
      ("brand == 'toyota'", True),
      ("brand != 'toyota'", False),
      ("openpilotLongitudinalControl and not LITE", True),
      ("LITE or brand == 'honda'", False),
      ("level >= 2", True),
      ("NOT_IN_CONTEXT", False),  # a gate on a flag nobody set hides the setting
    ]:
      with self.subTest(cond=cond):
        assert params_util.eval_condition(cond, ctx) is want

  def test_eval_condition_refuses_everything_else(self):
    # This walker replaced eval(). What it does not know must hide the setting: it must
    # neither run nor raise into the settings request.
    for cond in ["__import__('os').system('true')", "brand.__class__", "brand[0] == 't'", "1 + 1", "1 < 2 < 3", "True if brand else False", "brand =="]:
      with self.subTest(cond=cond):
        assert params_util.eval_condition(cond, {'brand': 'toyota'}) is False

  # ---- param allowlist ----
  def test_action_names_are_not_params(self, monkeypatch):
    settings = [{'settings': [{'key': 'A', 'type': 'toggle_item'}, {'key': 'do_it', 'type': 'action_item'}, {'type': 'toggle_item'}]}]
    monkeypatch.setattr(params_util, 'SETTINGS', settings)
    assert list(params_util._build_param_setting_map()) == ['A']

  # ---- typed writes ----
  def test_save_param_by_type(self):
    from openpilot.common.params import ParamKeyType
    # _save_param switches on these numbers
    assert (ParamKeyType.BOOL, ParamKeyType.INT, ParamKeyType.FLOAT, ParamKeyType.JSON) == (1, 2, 3, 5)
    p = _FakeParams({'b': 1, 'i': 2, 'f': 3, 'j': 5})
    for key, value, stored in [('b', True, True), ('i', '12', 12), ('f', '1.5', 1.5), ('j', '{"a": 1}', {'a': 1}), ('j', [1], [1]), ('s', 7, '7')]:
      with self.subTest(key=key, value=value):
        params_util._save_param(p, key, value)
        assert p.store[key] == stored and type(p.store[key]) is type(stored)

  def test_save_param_bad_value_is_a_valueerror(self):
    # save_param_api answers ValueError with a 400; anything else becomes a 500
    p = _FakeParams({'b': 1, 'i': 2, 'f': 3, 'j': 5})
    for key, value in [('b', 'false'), ('b', 1), ('i', 'abc'), ('f', 'x'), ('j', '{not json')]:
      with self.subTest(key=key, value=value), self.assertRaises(ValueError):
        params_util._save_param(p, key, value)
    assert p.store == {}

  # ---- typed reads ----
  def test_raw_string_param_reads_back_as_json(self):
    key = next(iter(params_util._RAW_STRING_PARAMS))
    doc = {'active': "Stock", 'profiles': [{'name': "driver's"}]}
    # Params hands a JSON param back as a dict; str(dict) is not JSON the web can parse
    assert json.loads(params_util._get_param_value(_FakeParams(store={key: doc}), key)) == doc
    assert params_util._get_param_value(_FakeParams(store={key: b'{"a": 1}'}), key) == '{"a": 1}'
    assert params_util._get_param_value(_FakeParams(), key) is None
    assert params_util._get_param_value(_FakeParams(), 'NotAllowlisted') is None

  def test_setting_value_when_unset_or_unreadable(self):
    # one bad param must not take the whole settings page down
    defaults = [('toggle_item', False), ('double_spin_button_item', 2.0), ('spin_button_item', 2), ('text_input_item', ''), ('action_item', None)]
    for setting_type, want in defaults:
      setting = {'key': 'k', 'type': setting_type, 'default': 2}
      with self.subTest(type=setting_type):
        assert params_util._get_setting_value(_FakeParams(), setting) == want
        assert params_util._get_setting_value(_BrokenParams(), setting) == want

  # ---- cache ----
  def test_get_bool_safe_reaches_a_true_default(self):
    c = cache.AppCache()
    assert c.get_bool_safe('IsMetric', True) is True  # unset: get_bool alone says False
    c.params.put_bool('IsMetric', False, block=True)  # a 1.0 write is asynchronous by default
    assert c.get_bool_safe('IsMetric', True) is False
    c._params = _BrokenParams()
    assert c.get_bool_safe('IsMetric', True) is True

  def test_car_params_come_from_the_last_car(self):
    c = cache.AppCache()
    never_driven = {'brand': '', 'openpilot_longitudinal_control': False}
    assert c._parse_car_params() == never_driven
    c.params.put('CarParamsPersistent', b'not a capnp message', block=True)
    assert c._parse_car_params() == never_driven
    c.params.put('CarParamsPersistent', car_params_bytes('toyota', True), block=True)
    assert c._parse_car_params() == {'brand': 'toyota', 'openpilot_longitudinal_control': True}
    assert cache.AppCache(car_brand='honda')._parse_car_params()['brand'] == 'honda'

  # ---- ssh key action ----
  def test_github_username_validation(self):
    for name in ['a', 'ok-name', 'A1', 'a' * 39]:
      assert handlers._validate_github_username(name), name
    # the name is put into a URL and fetched by the device
    for name in ['', None, 'a' * 40, '-a', 'a-', 'a--b', 'a/b', '../etc', 'a.b', 'a b', 'a\n', 'a?b', 'a@b']:
      assert not handlers._validate_github_username(name), name
