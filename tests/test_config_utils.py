"""Unit tests for config_utils.require_config_keys (synthetic config only)."""

import json
import os
import sys
import types

import pytest

# config_utils uses package-relative imports; load it under a stand-in package so the
# other (plotting) modules in __init__.py are not imported.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
package = types.ModuleType('brainlife_utils')
package.__path__ = [ROOT]
sys.modules['brainlife_utils'] = package
from brainlife_utils.config_utils import require_config_keys  # noqa: E402


def test_missing_keys_exit_with_the_message_on_stderr_and_in_product_json(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        require_config_keys({'a': 1, 'c': None}, ['a', 'b', 'c'])
    assert exit_info.value.code == 1
    captured = capfd.readouterr()
    message = 'Missing required config parameter(s): b, c'
    assert captured.err.count(f'ERROR: {message}') == 1
    assert message not in captured.out
    items = json.loads((tmp_path / 'product.json').read_text())['brainlife']
    assert [(i['type'], i['msg']) for i in items] == [('error', message)]


def test_present_keys_pass_silently(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    require_config_keys({'a': 0, 'b': False, 'c': ''}, ['a', 'b', 'c'])   # falsy but not None
    captured = capfd.readouterr()
    assert captured.out == '' and captured.err == ''
    assert not (tmp_path / 'product.json').exists()
