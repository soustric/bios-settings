"""Exporting the settings by name to a readable file, and importing them back.

The file is JSON, one setting per line, so that a diff stays readable:

    {
     "format": "bios-settings-export",
     "version": 1,
     "date": "...",
     "machine": {"board_name": ..., "product_name": ..., "bios_version": ...},
     "settings": [
      {"id": "AmdSetup:0xc1", "prompt": "iGPU Configuration", "value": "UMA_AUTO", ...},
      ...
     ]
    }

A value is written as the label of its option, or as a number. To change a setting by
hand, change its `value`; the other fields are there to find it and to check that the
catalog is the right one. Nothing here writes to the BIOS: the import prepares the changes
of a session (session.Session), which the command line shows and then applies.
"""
import datetime
import json

from .i18n import _
from .session import label, value_error

FORMAT = 'bios-settings-export'
VERSION = 1


class ExportError(Exception):
    pass


def _integer(v):
    return isinstance(v, int) and not isinstance(v, bool)        # true is 1 to Python


def location(q):
    return (q['variable'], q['guid'].lower(), q['offset'], q['width'])


def value_text(q, v):
    """The value as the export writes it: the label of the option if it alone designates it,
    else the number (decimal for a numeric field, hexadecimal otherwise)."""
    lab = label(q, v)
    if lab is not None:
        same = [o for o in q.get('options', []) if str(o['label']).strip().lower() == str(lab).strip().lower()]
        if len(same) == 1:
            return lab
    return str(v) if q['type'] == 'NUMERIC' else f'0x{v:x}'


def interpret(q, value):
    """Returns (value, None), or (None, why it is not allowed)."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None, _('value {value!r}: neither a label nor a number').format(value=value)
    if isinstance(value, str):
        for o in q.get('options', []):
            if str(o['label']).strip().lower() == value.strip().lower():
                return o['value'], None
        try:
            value = int(value, 0)
        except ValueError:
            return None, _('"{value}" is neither an option nor a number').format(value=value)
    reason = value_error(q, value)
    return (None, reason) if reason else (value, None)


def _by_location(cat):
    """One question per location: the first; its namesakes only add a prompt."""
    res, prompts = {}, {}
    for q in cat['questions']:
        loc = location(q)
        res.setdefault(loc, q)
        prompts.setdefault(loc, set()).add((q.get('prompt') or '').strip())
    return res, prompts


def export(cat, session, machine, non_default=False):
    """Returns (text, number of settings exported, {(unreadable variable, GUID): reason},
    {(invisible variable, GUID)}): by name and GUID, since two variables may share a name."""
    questions, _prompts = _by_location(cat)
    settings, unreadable, invisible = [], {}, set()
    for q in questions.values():
        if not session.readable(q):
            k = (q['variable'], q['guid'].lower())
            if (q['variable'], q['guid']) in session.invisible:
                invisible.add(k)
            else:
                unreadable.setdefault(k, session.reason(q))
            continue
        v = session.current_value(q)
        d = session.default(q)
        if non_default and (d is None or v == d):
            continue
        r = {'id': q['id'], 'prompt': q.get('prompt') or '', 'value': value_text(q, v)}
        if d is not None:
            r['default'] = value_text(q, d)
        r['menu'] = f"{q.get('formset') or '?'} > {q.get('form') or '?'}"
        r.update(variable=q['variable'], guid=q['guid'].lower(), offset=q['offset'], width=q['width'])
        settings.append(r)
    header = {'format': FORMAT, 'version': VERSION,
              'date': datetime.datetime.now().isoformat(timespec='seconds'),
              'machine': {k: machine.get(k) for k in ('board_vendor', 'board_name', 'product_name',
                                                       'bios_vendor', 'bios_version', 'bios_date')
                          if machine.get(k) is not None},
              'image_sha256': cat.get('image_sha256'), 'non_default': bool(non_default)}
    head = json.dumps(header, ensure_ascii=False, indent=1)
    body = ',\n'.join('  ' + json.dumps(r, ensure_ascii=False) for r in settings)
    text = head[:-2] + ',\n "settings": [\n' + body + ('\n' if body else '') + ' ]\n}\n'
    return text, len(settings), unreadable, invisible


def read_export(text):
    """The content of an export, checked in its form. ExportError otherwise."""
    try:
        e = json.loads(text)
    except ValueError as err:
        raise ExportError(_('unreadable JSON: {error}').format(error=err))
    if not isinstance(e, dict) or e.get('format') != FORMAT:
        raise ExportError(_('this is not a bios-settings export'))
    if e.get('version') != VERSION:
        raise ExportError(_('export in version {version!r}, the tool reads version {expected}').format(
            version=e.get('version'), expected=VERSION))
    if not isinstance(e.get('machine'), dict) or not isinstance(e.get('settings'), list):
        raise ExportError(_('export without a machine or without a list of settings'))
    for k, r in enumerate(e['settings']):
        if not isinstance(r, dict):
            raise ExportError(_('setting no. {n}: not an object').format(n=k + 1))
        missing = [c for c in ('variable', 'guid', 'offset', 'width', 'value') if c not in r]
        if missing:
            raise ExportError(_('setting no. {n} ({id}): without {fields}').format(
                n=k + 1, id=r.get('id', '?'), fields=', '.join(missing)))
        if not isinstance(r['variable'], str) or not isinstance(r['guid'], str):
            raise ExportError(_('setting no. {n} ({id}): variable or GUID not a text').format(
                n=k + 1, id=r.get('id', '?')))
        if not _integer(r['offset']) or not _integer(r['width']):
            raise ExportError(_('setting no. {n} ({id}): offset or width not an integer').format(
                n=k + 1, id=r.get('id', '?')))
    return e


def prepare_import(cat, session, export_):
    """Puts on hold in the session the settings of the export that differ from the current
    state.

    Returns (changes, errors, unchanged): changes as Session.changes(), errors a list of
    sentences (a single one, and nothing must be written), unchanged the number of settings
    already at the right value. Display conditions are evaluated with the pending values,
    whatever the order of the file; a hidden setting is accepted, as by the set command, a
    grayed or read-only one is not."""
    questions, prompts = _by_location(cat)
    errors, wanted, seen, unchanged = [], {}, {}, 0
    for r in export_['settings']:
        name = f"{r.get('id') or r['variable']} \"{r.get('prompt', '')}\""
        loc = (r['variable'], str(r['guid']).lower(), r['offset'], r['width'])
        q = questions.get(loc)
        if q is None:
            errors.append(_('{setting}: not in the catalog (another BIOS?)').format(setting=name))
            continue
        if 'prompt' in r and str(r['prompt']).strip() not in prompts[loc]:
            errors.append(_('{setting}: the catalog calls it "{prompt}" (another BIOS?)').format(
                setting=name, prompt=q.get('prompt')))
            continue
        v, reason = interpret(q, r['value'])
        if reason:
            errors.append(f'{name}: {reason}')
            continue
        # Before comparing with the current value: whichever comes first, two different
        # values for one setting are refused.
        if loc in seen and seen[loc] != v:
            errors.append(_('{setting}: present twice, with two values').format(setting=name))
            continue
        seen[loc] = v
        if not session.readable(q):
            errors.append(_('{setting}: variable {variable} {reason}').format(
                setting=name, variable=q['variable'], reason=session.reason(q)))
            continue
        if v == session.current_value(q):
            unchanged += 1
            continue
        wanted[loc] = (q, v)
    # Several passes: a change may un-gray a setting that comes before it in the file.
    left = dict(wanted)
    while left:
        refused = {}
        for loc, (q, v) in left.items():
            r = session.change(q, v, show_hidden=True)
            if r:
                refused[loc] = r
        if len(refused) == len(left):
            break
        left = {loc: wanted[loc] for loc in refused}
    for loc, reason in (refused.items() if left else ()):
        q = wanted[loc][0]
        errors.append(f"{q['id']} \"{q.get('prompt')}\": {reason}")
    return session.changes(), errors, unchanged
