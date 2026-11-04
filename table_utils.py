"""
Helpers for apps driven by a table whose rows only apply to *some* inputs.

On brainlife.io the same ``config.json`` is submitted for many datasets (pipeline
rules, multi-input processes). These helpers let a table row say "only for subject
02, run 3, tag rest" and let the app decide, per input, which rows apply.

Two public pieces:

``get_input_identities``
    One identity dict per input file (subject / session / task / run / tags /
    dataset_id), taken from brainlife's ``_inputs`` metadata and, for fields it does
    not provide, from BIDS entities in the file name.

``match_filters``
    Decide whether a row's filter cells match one identity.

Filter cells
------------
Each cell is either a shell-style wildcard (``*``, ``?``, ``[12]``; a plain value is
an exact match) or, when it starts with ``re:``, a Python regular expression that
must match the whole value. A blank cell or ``*`` means "any" (the field is then not
even required to be known).

``subject`` / ``session`` / ``task`` / ``run``: a plain value is compared after
normalising both sides (BIDS prefix stripped, leading zeros dropped from digit
strings), so ``1``, ``01`` and ``sub-01`` all match subject ``01`` and vice versa.
Wildcards and regexes are tried against several forms of the input's value. ``tag`` is a
``;``-separated list; every entry must match at least one of the input's tags or
datatype tags, ignoring case.
"""

import fnmatch
import functools
import json
import os
import re

IDENTITY_FIELDS = ('subject', 'session', 'task', 'run')
FILTER_FIELDS = IDENTITY_FIELDS + ('tag', 'dataset_id')

_BIDS_PREFIX = {'subject': 'sub-', 'session': 'ses-', 'task': 'task-', 'run': 'run-'}
_OBJECT_ID = re.compile(r'^[0-9a-f]{24}$')


# == INPUT IDENTITIES ==

def _entities_from_filename(path):
    """BIDS ``key-value`` entities found in a file name (None where absent)."""
    base = os.path.basename(str(path))
    out = {}
    for field, prefix in _BIDS_PREFIX.items():
        m = re.search(r'(?:^|_)' + re.escape(prefix) + r'([A-Za-z0-9]+)', base)
        out[field] = m.group(1) if m else None
    return out


def get_input_identities(config_path='config.json', input_key='raw'):
    """Describe each input file of ``input_key`` so table rows can be matched to it.

    Parameters
    ----------
    config_path : str
        Path to the raw ``config.json`` (the one with brainlife's ``_inputs``).
    input_key : str
        Config key holding the input path, or a list of paths.

    Returns
    -------
    identities : list of dict
        One per input path, in order, with keys ``path``, ``subject``, ``session``,
        ``task``, ``run`` (str or None when unknown), ``tags`` (list of str, or None
        when no ``_inputs`` metadata exists for this input) and ``dataset_id``
        (str or None). Metadata from ``_inputs`` wins; BIDS entities parsed from the
        file name fill the gaps (useful for local runs and BIDS-imported data).
    """
    with open(config_path, 'r') as f:
        config = json.load(f)

    paths = config.get(input_key)
    if paths is None or paths == '':
        return []
    if isinstance(paths, str):
        paths = [paths]

    inputs = config.get('_inputs') or []
    entries = [e for e in inputs if isinstance(e, dict) and e.get('id') == input_key] or \
        [e for e in inputs if isinstance(e, dict)]
    if len(entries) != len(paths):
        # Cannot pair metadata with files reliably: do not guess.
        entries = [None] * len(paths)

    identities = []
    for path, entry in zip(paths, entries):
        from_name = _entities_from_filename(path)
        meta = (entry or {}).get('meta') or {}
        identity = {'path': path}
        for field in IDENTITY_FIELDS:
            value = meta.get(field)
            if value is None or str(value).strip() == '':
                value = from_name[field]
            identity[field] = None if value is None else str(value).strip()

        if entry is None:
            identity['tags'] = None
        else:
            tags = list(entry.get('tags') or []) + list(entry.get('datatype_tags') or [])
            identity['tags'] = [str(t) for t in tags]

        dataset_id = (entry or {}).get('dataset_id')
        if not dataset_id:
            # Brainlife stages inputs as ../<task_id>/<dataset_id>/<file>
            parent = os.path.basename(os.path.dirname(str(path)))
            dataset_id = parent if _OBJECT_ID.match(parent) else None
        identity['dataset_id'] = dataset_id
        identities.append(identity)
    return identities


# == FILTER CELLS ==

def _is_any(cell):
    return cell is None or str(cell).strip() in ('', '*')


@functools.lru_cache(maxsize=None)
def _compile_entry(entry, ignore_case):
    """Return a ``str -> bool`` matcher for one wildcard or ``re:`` entry."""
    entry = entry.strip()
    if entry.startswith('re:'):
        flags = re.IGNORECASE if ignore_case else 0
        try:
            rx = re.compile(entry[3:], flags)
        except re.error as err:
            raise ValueError(f"invalid regular expression '{entry[3:]}': {err}") from err
        return lambda value: rx.fullmatch(value) is not None
    if ignore_case:
        pat = entry.lower()
        return lambda value: fnmatch.fnmatchcase(value.lower(), pat)
    return lambda value: fnmatch.fnmatchcase(value, entry)


def _normalize(field, value):
    """Canonical form of an identity value: BIDS prefix stripped, digit strings without leading zeros."""
    value = str(value).strip()
    prefix = _BIDS_PREFIX.get(field, '')
    if prefix and value.startswith(prefix):
        value = value[len(prefix):]
    return str(int(value)) if value.isdigit() else value


def _is_literal(entry):
    """True for a plain value: neither a ``re:`` regex nor containing wildcard characters."""
    entry = entry.strip()
    return not entry.startswith('re:') and not any(c in entry for c in '*?[')


def _candidate_forms(field, value):
    """Forms under which an identity value is compared (as-is, unprefixed, no leading zeros, prefixed)."""
    value = str(value)
    prefix = _BIDS_PREFIX.get(field, '')
    bare = value[len(prefix):] if prefix and value.startswith(prefix) else value
    forms = {value, bare}
    if bare.isdigit():
        forms.add(str(int(bare)))
    if prefix:
        forms.add(prefix + bare)
    return forms


def validate_filters(filters):
    """Raise ``ValueError`` if any filter cell cannot be used (bad field or regex).

    Call this while parsing a table so a typo is reported against its row, instead
    of surfacing later during matching.
    """
    for field, cell in (filters or {}).items():
        if field not in FILTER_FIELDS:
            raise ValueError(f"unknown filter column '{field}' (allowed: {', '.join(FILTER_FIELDS)})")
        if _is_any(cell):
            continue
        entries = str(cell).split(';') if field == 'tag' else [str(cell)]
        for entry in entries:
            if entry.strip():
                _compile_entry(entry, field == 'tag')


def match_filters(filters, identity):
    """Does a row with these filter cells apply to this input?

    Parameters
    ----------
    filters : dict
        Mapping filter field -> cell text. Blank / ``None`` / ``*`` cells are ignored.
    identity : dict
        One element of :func:`get_input_identities`.

    Returns
    -------
    matched : bool
        True iff every filled filter matches.
    unknown : list of str
        Filled filter fields the input carries no information for. When non-empty,
        ``matched`` is False: a filter is never silently satisfied by missing data.

    Raises
    ------
    ValueError
        On an unknown filter field or an invalid regular expression.
    """
    validate_filters(filters)
    matched = True
    unknown = []
    for field, cell in (filters or {}).items():
        if _is_any(cell):
            continue
        if field == 'tag':
            tags = identity.get('tags')
            if tags is None:
                unknown.append(field)
                matched = False
                continue
            for entry in str(cell).split(';'):
                if entry.strip() and not any(_compile_entry(entry, True)(t) for t in tags):
                    matched = False
            continue

        value = identity.get(field)
        if value is None:
            unknown.append(field)
            matched = False
            continue
        if field in IDENTITY_FIELDS and _is_literal(str(cell)):
            # Plain values are compared normalised on both sides, so run 1 == 01 == run-01
            if _normalize(field, cell) != _normalize(field, value):
                matched = False
            continue
        forms = _candidate_forms(field, value) if field in IDENTITY_FIELDS else {str(value)}
        matcher = _compile_entry(str(cell), False)
        if not any(matcher(form) for form in forms):
            matched = False
    return matched, unknown
