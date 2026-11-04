"""Unit tests for table_utils (synthetic metadata only)."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import table_utils as tu  # noqa: E402

TASK_ID = 'a' * 24
DS_ID = 'b' * 24


def ident(**kw):
    base = {'path': 'x.fif', 'subject': None, 'session': None, 'task': None,
            'run': None, 'tags': None, 'dataset_id': None}
    base.update(kw)
    return base


# -- match_filters ---------------------------------------------------------

def test_no_filters_matches_everything():
    assert tu.match_filters({}, ident()) == (True, [])
    assert tu.match_filters({'subject': '', 'tag': None, 'run': '*'}, ident()) == (True, [])


@pytest.mark.parametrize('cell', ['01', '1', 'sub-01', '0*', '0?', '[01]1', 're:0[12]', 're:sub-01'])
def test_subject_forms_match(cell):
    assert tu.match_filters({'subject': cell}, ident(subject='01'))[0]


@pytest.mark.parametrize('field, stored, cell', [
    ('run', '1', '01'), ('run', '1', '001'), ('run', '01', '1'), ('run', 'run-01', '1'), ('run', '1', 'run-01'),
    ('subject', '1', '01'), ('subject', 'sub-01', '1'), ('subject', '01', 'sub-1'),
    ('session', '1', '01'), ('session', 'ses-01', 'ses-1'),
])
def test_plain_values_are_normalised_on_both_sides(field, stored, cell):
    assert tu.match_filters({field: cell}, ident(**{field: stored}))[0]


@pytest.mark.parametrize('cell', ['02', '2', '1?', 're:0[23]', 'sub-11', 'run-1'])
def test_subject_forms_do_not_match(cell):
    assert not tu.match_filters({'subject': cell}, ident(subject='01'))[0]


def test_run_question_mark_is_one_character():
    assert tu.match_filters({'run': '?'}, ident(run='03'))[0]
    assert not tu.match_filters({'run': '?'}, ident(run='10'))[0]
    assert tu.match_filters({'run': '[12]'}, ident(run='2'))[0]


def test_regex_is_fullmatch_not_search():
    assert not tu.match_filters({'subject': 're:0'}, ident(subject='01'))[0]
    assert tu.match_filters({'subject': 're:0.'}, ident(subject='01'))[0]


def test_regex_case_sensitive_for_fields_insensitive_for_tags():
    assert not tu.match_filters({'task': 're:rest'}, ident(task='REST'))[0]
    assert tu.match_filters({'task': 're:(?i)rest'}, ident(task='REST'))[0]
    assert tu.match_filters({'tag': 're:rest.*'}, ident(tags=['REST_eyes']))[0]
    assert tu.match_filters({'tag': 'rest'}, ident(tags=['Rest']))[0]


def test_non_digit_task_not_zero_stripped():
    assert tu.match_filters({'task': 'back'}, ident(task='0back')) == (False, [])
    assert tu.match_filters({'task': '0back'}, ident(task='0back'))[0]


def test_all_filters_must_match():
    i = ident(subject='01', run='3')
    assert tu.match_filters({'subject': '01', 'run': '3'}, i)[0]
    assert not tu.match_filters({'subject': '01', 'run': '4'}, i)[0]


def test_tag_list_is_and():
    i = ident(tags=['rest', 'Run2', 'bads_marked'])
    assert tu.match_filters({'tag': 'rest;Run2'}, i)[0]
    assert tu.match_filters({'tag': 'rest ; run*'}, i)[0]
    assert not tu.match_filters({'tag': 'rest;task'}, i)[0]


def test_empty_known_tags_just_do_not_match():
    assert tu.match_filters({'tag': 'rest'}, ident(tags=[])) == (False, [])


def test_unknown_fields_never_match_and_are_reported():
    assert tu.match_filters({'subject': '01'}, ident()) == (False, ['subject'])
    assert tu.match_filters({'tag': 'x', 'run': '1'}, ident()) == (False, ['tag', 'run'])


def test_wildcard_all_does_not_need_known_field():
    assert tu.match_filters({'subject': '*'}, ident()) == (True, [])


def test_dataset_id_exact():
    assert tu.match_filters({'dataset_id': DS_ID}, ident(dataset_id=DS_ID))[0]
    assert not tu.match_filters({'dataset_id': 'c' * 24}, ident(dataset_id=DS_ID))[0]


def test_invalid_regex_and_unknown_field_raise():
    with pytest.raises(ValueError, match='invalid regular expression'):
        tu.match_filters({'subject': 're:(unclosed'}, ident(subject='01'))
    with pytest.raises(ValueError, match='invalid regular expression'):
        tu.validate_filters({'tag': 'ok;re:[bad'})
    with pytest.raises(ValueError, match='unknown filter column'):
        tu.validate_filters({'subjct': '01'})


# -- get_input_identities --------------------------------------------------

def write_cfg(tmp_path, cfg):
    p = tmp_path / 'config.json'
    p.write_text(json.dumps(cfg))
    return str(p)


def test_identities_from_inputs_meta(tmp_path):
    cfg = {
        'raw': [f'../{TASK_ID}/{DS_ID}/raw.fif', f'../{TASK_ID}/{"c" * 24}/raw.fif'],
        '_inputs': [
            {'id': 'raw', 'tags': ['rest'], 'datatype_tags': ['bads_marked'],
             'meta': {'subject': '01', 'session': 'meg', 'run': 1}},
            {'id': 'raw', 'tags': [], 'datatype_tags': [], 'meta': {'subject': '02'}},
        ],
    }
    a, b = tu.get_input_identities(write_cfg(tmp_path, cfg))
    assert (a['subject'], a['session'], a['run'], a['task']) == ('01', 'meg', '1', None)
    assert a['tags'] == ['rest', 'bads_marked']
    assert a['dataset_id'] == DS_ID           # parsed from the staged path
    assert b['subject'] == '02' and b['tags'] == [] and b['dataset_id'] == 'c' * 24


def test_identities_fall_back_to_filename_and_unknown_tags(tmp_path):
    cfg = {'raw': '/d/sub-05/ses-meg/meg/sub-05_ses-meg_task-rest_run-02_meg.fif'}
    (a,) = tu.get_input_identities(write_cfg(tmp_path, cfg))
    assert (a['subject'], a['session'], a['task'], a['run']) == ('05', 'meg', 'rest', '02')
    assert a['tags'] is None and a['dataset_id'] is None


def test_meta_wins_over_filename(tmp_path):
    cfg = {'raw': 'sub-05_run-02_meg.fif',
           '_inputs': [{'id': 'raw', 'tags': [], 'meta': {'subject': '09'}}]}
    (a,) = tu.get_input_identities(write_cfg(tmp_path, cfg))
    assert a['subject'] == '09' and a['run'] == '02'


def test_inputs_filtered_by_id_and_misaligned_ignored(tmp_path):
    cfg = {'raw': 'raw.fif',
           '_inputs': [{'id': 'channels', 'tags': ['x'], 'meta': {'subject': '07'}},
                       {'id': 'raw', 'tags': ['y'], 'meta': {'subject': '08'}}]}
    (a,) = tu.get_input_identities(write_cfg(tmp_path, cfg))
    assert a['subject'] == '08' and a['tags'] == ['y']

    cfg = {'raw': ['a.fif', 'b.fif'],
           '_inputs': [{'id': 'raw', 'tags': ['y'], 'meta': {'subject': '08'}}]}
    a, b = tu.get_input_identities(write_cfg(tmp_path, cfg))
    assert a['subject'] is None and a['tags'] is None


def test_missing_key_gives_empty_list(tmp_path):
    assert tu.get_input_identities(write_cfg(tmp_path, {}), 'raw') == []
