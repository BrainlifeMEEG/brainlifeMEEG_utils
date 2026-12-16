"""Unit tests for the message helpers of report_utils (no data involved)."""

import json
import os
import sys
import types
import warnings

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
package = types.ModuleType('brainlife_utils')
package.__path__ = [ROOT]
sys.modules['brainlife_utils'] = package
from brainlife_utils.report_utils import (  # noqa: E402
    add_info_to_product, exit_with_error, warnings_to_product)


@pytest.mark.parametrize('msg_type,prefix', [('warning', 'WARNING'), ('error', 'ERROR'),
                                             ('danger', 'ERROR')])
def test_warnings_and_errors_are_echoed_to_stderr(msg_type, prefix, capfd):
    items = []
    add_info_to_product(items, 'something went wrong', msg_type)
    captured = capfd.readouterr()
    assert captured.err == f'{prefix}: something went wrong\n'
    assert captured.out == ''
    assert items == [{'type': msg_type, 'msg': 'something went wrong'}]


@pytest.mark.parametrize('msg_type', ['info', 'success'])
def test_info_and_success_stay_off_stderr(msg_type, capfd):
    add_info_to_product([], 'all good', msg_type)
    captured = capfd.readouterr()
    assert captured.err == '' and captured.out == ''


def test_echo_can_be_turned_off(capfd):
    add_info_to_product([], 'already printed', 'warning', echo=False)
    assert capfd.readouterr().err == ''


def test_exit_with_error_fails_the_task_and_keeps_earlier_items(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    items = []
    add_info_to_product(items, 'loaded the input')
    with pytest.raises(SystemExit) as exit_info:
        exit_with_error(items, "'cv' must be an integer >= 2, got 'abc'")
    assert exit_info.value.code == 1
    assert capfd.readouterr().err == "ERROR: 'cv' must be an integer >= 2, got 'abc'\n"
    written = json.loads((tmp_path / 'product.json').read_text())['brainlife']
    assert [(i['type'], i['msg']) for i in written] == [
        ('info', 'loaded the input'), ('error', "'cv' must be an integer >= 2, got 'abc'")]


def test_warnings_to_product_reports_each_distinct_warning_once(capfd):
    items = []
    with warnings_to_product(items, prefix='Filter: '):
        for _ in range(3):
            warnings.warn('distortion is likely', RuntimeWarning)
        warnings.warn('another one', UserWarning)
    assert [(i['type'], i['msg']) for i in items] == [
        ('warning', 'Filter: RuntimeWarning: distortion is likely'),
        ('warning', 'Filter: UserWarning: another one')]
    err = capfd.readouterr().err
    assert err.count('distortion is likely') == 1


def test_warnings_to_product_lets_exceptions_through():
    items = []
    with pytest.raises(ValueError):
        with warnings_to_product(items):
            warnings.warn('before the crash', RuntimeWarning)
            raise ValueError('boom')
    assert items == [{'type': 'warning', 'msg': 'RuntimeWarning: before the crash'}]
