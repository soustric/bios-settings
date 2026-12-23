"""State of a browsing session: values read, changes pending, writing.

No display here: it is what the keyboard interface (tui.py) and the import handle, and
what the tests check.
"""
import hashlib

from . import ds2501, efivars, hii
from .i18n import _


def value_error(q, v):
    """Returns None if the BIOS accepts value v for question q, else the reason."""
    if q.get('signed'):
        return _('signed number ({min} to {max}): the tool does not change it').format(min=q['min'], max=q['max'])
    if v < 0 or v >= 1 << (8 * q['width']):
        return _('0x{value:x} does not fit in {width} byte(s)').format(value=v, width=q['width'])
    if q.get('options'):
        if v not in {o['value'] for o in q['options']}:
            return _('0x{value:x} is not an option the BIOS allows').format(value=v)
    elif q['type'] == 'NUMERIC':
        if not (q['min'] <= v <= q['max']) or (q['step'] and (v - q['min']) % q['step']):
            return _('0x{value:x} out of the BIOS bounds: {min} to {max}, step {step}').format(
                value=v, min=q['min'], max=q['max'], step=q['step'])
    return None


def _possible_default(q, v):
    """A value the setting can hold: an option, or within the bounds (signed ones compared
    signed). The step is not checked: a BIOS default need not follow it."""
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < 1 << (8 * q['width']):
        return False
    if q.get('options'):
        return v in {o['value'] for o in q['options']}
    if q['type'] == 'NUMERIC':
        if q.get('signed'):
            v = v - (1 << (8 * q['width'])) if v >= 1 << (8 * q['width'] - 1) else v
        return q['min'] <= v <= q['max']
    return True


def outside(q):
    """Why a setting that does not fit in its variable is not read."""
    return _('{width} byte(s) at offset {offset}, beyond the end of the variable ({size} bytes)').format(
        width=q['width'], offset=q['offset'], size=q['variable_size'])


def label(q, v):
    for o in q.get('options', []):
        if o['value'] == v:
            return o['label']
    return None


def describe(q, v):
    if v is None:
        return '?'
    lab = label(q, v)
    if lab is not None:
        return lab
    if q['type'] != 'NUMERIC':
        return f'0x{v:x}'
    if q.get('signed') and v >= 1 << (8 * q['width'] - 1):
        v -= 1 << (8 * q['width'])
    return str(v)


class PartialWrite(efivars.VariableError):
    """A write failed along the way: `written` says which variables were written."""

    def __init__(self, error, written, backup):
        if isinstance(error, KeyboardInterrupt):
            error = _('interrupted (Ctrl-C)')
        super().__init__(str(error) or type(error).__name__)
        self.written = written          # [(name, guid)]
        self.backup = backup            # the backup taken before writing


class Session:
    def __init__(self, cat, ev):
        self.cat = cat
        self.ev = ev
        self.questions = cat['questions']
        self.formsets = cat.get('formsets', [])
        self.formsets_by_guid = {}
        # The form set of each question, by the question itself: a GUID may name several form
        # sets (one per port of a network card), and a question identifier only has a meaning
        # in its own.
        self._formset_index = {}
        for i, f in enumerate(self.formsets):
            self.formsets_by_guid.setdefault(f['guid'], i)
            listed = list(f.get('qids', {}).values())
            listed += [el.get('question') for form in f.get('forms', {}).values() for el in form.get('elements', [])
                       if el.get('kind') == 'question']
            for k in listed:
                if isinstance(k, int) and 0 <= k < len(self.questions):
                    self._formset_index.setdefault(id(self.questions[k]), i)
        self.data = {}           # (name, guid) -> bytes, or None if unreadable
        self.attributes = {}     # (name, guid) -> attributes, for the variables read
        self.reasons = {}        # (name, guid) -> why unreadable
        self.invisible = set()   # (name, guid) of the variables the system does not see
        self.pending = {}        # (name, guid, offset, width) -> new value
        self.reread()

    # --- Reading -----------------------------------------------------------
    def reread(self):
        self.data.clear()
        self.attributes.clear()
        self.reasons.clear()
        self.invisible.clear()
        sizes = {}
        for q in self.questions:
            sizes.setdefault((q['variable'], q['guid']), set()).add(q['variable_size'])
        for q in self.questions:
            k = (q['variable'], q['guid'])
            if k in self.data:
                continue
            try:
                a, d = self.ev.read(*k)
            except efivars.VariableMissing:
                self.data[k] = None
                self.invisible.add(k)
                self.reasons[k] = _('invisible to the operating system')
                continue
            except (efivars.VariableError, OSError) as e:
                self.data[k] = None
                self.reasons[k] = str(e)
                continue
            self.attributes[k] = a
            if sizes[k] != {len(d)}:
                self.data[k] = None
                self.reasons[k] = _('{n} bytes, the catalog expects {size}').format(
                    n=len(d), size='/'.join(str(n) for n in sorted(sizes[k])))
            else:
                self.data[k] = d

    @staticmethod
    def key(q):
        return (q['variable'], q['guid'], q['offset'], q['width'])

    def readable(self, q):
        d = self.data.get((q['variable'], q['guid']))
        return d is not None and q['offset'] + q['width'] <= len(d)

    def reason(self, q):
        reason = self.reasons.get((q['variable'], q['guid']))
        if reason is None and not self.readable(q):
            return outside(q)
        return reason

    def current_value(self, q):
        if not self.readable(q):
            return None
        d = self.data[(q['variable'], q['guid'])]
        return int.from_bytes(d[q['offset']:q['offset'] + q['width']], 'little')

    def value(self, q):
        """The pending value if there is one, else the current value."""
        k = self.key(q)
        return self.pending[k] if k in self.pending else self.current_value(q)

    def default(self, q):
        """The standard default: the option flagged so, else the DEFAULT of the standard store
        (0). A manufacturing default alone is not the default the BIOS restores. None when
        unknown: a default computed by an expression, or a value the setting does not accept
        (a catalog built before 0.3.4 read the first byte of the expression as the value)."""
        for o in q.get('options', []):
            if o['default']:
                return o['value']
        for d in q.get('defaults', []):
            if d.get('default_store') == 0:
                v = d.get('value')
                return v if _possible_default(q, v) else None
        return None

    # --- Conditions --------------------------------------------------------
    def _qid_value(self, formset):
        qids = formset.get('qids', {}) if formset else {}

        def f(qid):
            i = qids.get(str(qid))
            return None if i is None else self.value(self.questions[i])
        return f

    def formset_of(self, q):
        """The form set that lists the question; failing that, the first of its GUID."""
        i = self._formset_index.get(id(q))
        if i is None:
            i = self.formsets_by_guid.get(q.get('formset_guid'))
        return self.formsets[i] if i is not None else None

    def state(self, conditions, formset):
        """Returns (suppressed, grayed), each True, False or None (unknown).

        A disabled element (DISABLE_IF) is both suppressed and grayed: the BIOS neither
        shows it nor handles it."""
        lookup = self._qid_value(formset)
        res = {'suppress': False, 'grayout': False}
        for kind, expr in conditions:
            v = hii.evaluate(expr, lookup)
            for s in (('suppress', 'grayout') if kind == 'disable' else (kind,)):
                if v is True:
                    res[s] = True
                elif v is None and res[s] is False:
                    res[s] = None
        return res['suppress'], res['grayout']

    def visible_options(self, q, everything=False):
        formset = self.formset_of(q)
        res = []
        for o in q.get('options', []):
            suppressed, _g = self.state(o.get('conditions', []), formset)
            if everything or suppressed is not True:
                res.append((o, suppressed))
        return res

    # --- Changes ---------------------------------------------------------------
    def refusal(self, q, show_hidden=False):
        """Returns None if the setting can be changed in the current state, else the reason.

        Like the BIOS: a read-only (READ_ONLY), grayed or disabled setting is refused; a
        suppressed one is not, when showing hidden settings is asked (show_hidden). A
        condition the tool cannot evaluate blocks nothing."""
        if q.get('flags', 0) & hii.READ_ONLY:
            return _('read-only in the BIOS (READ_ONLY)')
        if not self.readable(q):
            return _('variable {name}: {reason}').format(name=q['variable'], reason=self.reason(q))
        a = self.attributes.get((q['variable'], q['guid']), 0)
        if not a & efivars.NV or not a & efivars.RT:
            return _('variable {name}: attributes 0x{attributes:x}, cannot be changed from the operating '
                     'system').format(name=q['variable'], attributes=a)
        suppressed, grayed = self.state(q.get('conditions', []), self.formset_of(q))
        if grayed is True:
            return _('grayed out by the BIOS in the current state')
        if suppressed is True and not show_hidden:
            return _('hidden by the BIOS in the current state (the c key shows hidden settings)')
        return None

    def change(self, q, v, show_hidden=False):
        """Puts a value on hold. Returns None, or the reason of the refusal (see refusal)."""
        r = self.refusal(q, show_hidden) or value_error(q, v)
        if r:
            return r
        k = self.key(q)
        if v == self.current_value(q):
            self.pending.pop(k, None)
            return None
        other = self._overlapping(k)
        if other is not None:
            return _('shares bytes of {variable} with the pending change of "{other}": undo that one '
                     'first').format(variable=q['variable'], other=other)
        self.pending[k] = v
        return None

    def _overlapping(self, k):
        """The name of a pending change at another location of the same variable that shares
        bytes with location k, or None. Two questions may describe the same bytes with two
        widths: written together, the second would undo part of the first, and the summary
        would show a value that is not the one written."""
        name, guid, offset, width = k
        for other in self.pending:
            if other != k and other[:2] == (name, guid) and other[2] < offset + width and offset < other[2] + other[3]:
                q = next((q for q in self.questions if self.key(q) == other), None)
                return (q['prompt'] or q['id']) if q else f'{name}:0x{other[2]:x}'
        return None

    def cancel(self, q):
        self.pending.pop(self.key(q), None)

    def is_pending(self, q):
        return self.key(q) in self.pending

    def changes(self):
        """[(question, old value, new value)], one question per location."""
        seen, res = set(), []
        for q in self.questions:
            k = self.key(q)
            if k in self.pending and k not in seen:
                seen.add(k)
                res.append((q, self.current_value(q), self.pending[k]))
        return res

    def risks(self):
        """[(question, old value, new value, entry)] of the pending changes that the red list
        of the DS2501 flags (ds2501.py)."""
        version = (self.cat.get('built_on') or {}).get('bios_version')
        res = []
        for q, a, n in self.changes():
            e = ds2501.risk(q, n, version)
            if e:
                res.append((q, a, n, e))
        return res

    def apply(self, backups, accept_risk=False):
        """Writes every change: backup, check of every variable, then one write per variable,
        read back.

        Returns (backup folder, [(variable, GUID, bytes changed)]). A change of the red list without
        accept_risk, or a variable that fails the check, and nothing is written
        (VariableError). If a write fails anyway along the way: PartialWrite, which says which
        variables are written; their changes are no longer pending, and everything is read
        again. The whole is done under the write lock (Efivars.lock).
        """
        if not self.pending:
            return None, []
        with self.ev.lock():
            return self._apply(backups, accept_risk)

    def _apply(self, backups, accept_risk):
        reds = self.risks()
        if reds and not accept_risk:
            names = ', '.join(q['prompt'] or q['id'] for q, _a, _n, _e in reds)
            raise efivars.VariableError(_('red list ({names}), risk not accepted: nothing is written').format(
                names=names))
        plan = {}                         # (name, guid) -> (new content, allowed offsets)
        for (name, guid, offset, width), v in self.pending.items():
            if (name, guid) not in plan:
                read = self.data.get((name, guid))
                if read is None:
                    raise efivars.VariableError(_('{name}: {reason}: nothing is written').format(
                        name=name, reason=self.reasons.get((name, guid))))
                plan[(name, guid)] = (bytearray(read), set())
            new, allowed = plan[(name, guid)]
            if allowed & set(range(offset, offset + width)):
                raise efivars.VariableError(_('{name}: two changes share the bytes at offset 0x{offset:x}: nothing '
                                              'is written').format(name=name, offset=offset))
            new[offset:offset + width] = v.to_bytes(width, 'little')
            allowed.update(range(offset, offset + width))
        # Every variable first, before the backup, so that a refusal leaves nothing behind:
        # content (hence size) unchanged since it was read, NV and RT attributes. And the
        # variables the display conditions of the changes read: a setting allowed when it was
        # put on hold may since be grayed out. A single one at fault, and nothing is written.
        refusals, changed = [], False
        for name, guid in sorted(set(plan) | self._condition_variables()):
            try:
                attributes, current = self.ev.read(name, guid)
            except (efivars.VariableError, OSError) as e:
                refusals.append(f'{name}: {e}')
                changed = changed or (name, guid) not in plan
                continue
            if current != self.data[(name, guid)]:
                refusals.append(_('{name} changed since it was read').format(name=name) if (name, guid) in plan
                                else _('{name}, read by the display conditions, changed since it was read').format(
                                    name=name))
                changed = True
            elif (name, guid) in plan and (not attributes & efivars.NV or not attributes & efivars.RT):
                refusals.append(_('{name}: attributes 0x{attributes:x}, cannot be changed from the operating '
                                  'system').format(name=name, attributes=attributes))
        if refusals and changed:
            # Read again, so that the next F10 starts from what the variables hold now; the
            # changes that the new values already hold are no longer pending.
            self.reread()
            for q in self.questions:
                k = self.key(q)
                if k in self.pending and self.pending[k] == self.current_value(q):
                    del self.pending[k]
            # Nor those the new state refuses (grayed out, read-only, unreadable): the next F10
            # would write them unchecked.
            dropped = []
            for q, _old, _new in self.changes():
                reason = self.refusal(q, show_hidden=True)
                if reason:
                    self.cancel(q)
                    dropped.append(f"{q['prompt'] or q['id']} ({reason})")
            raise efivars.VariableError(
                '; '.join(refusals) + _(': nothing is written. The values are read again: check the changes, then '
                                        'write again.')
                + (' ' + _('Changes no longer allowed, dropped: {settings}.').format(settings='; '.join(dropped))
                   if dropped else ''))
        if refusals:
            raise efivars.VariableError('; '.join(refusals) + _(': nothing is written'))
        to_back_up = sorted({(q['variable'], q['guid']) for q in self.questions
                             if self.data.get((q['variable'], q['guid'])) is not None})
        backup_folder, m = efivars.backup(self.ev, backups, to_back_up)
        saved = {(v.get('name'), v.get('guid')): v.get('sha256') for v in m['variables']}
        if not set(plan) <= set(saved):
            raise efivars.VariableError(_('the backup failed: nothing is written'))
        if any(saved[k] != hashlib.sha256(self.data[k]).hexdigest() for k in plan):
            # Changed between the check and the backup: the backup is not the way back.
            raise efivars.VariableError(_('the backup does not hold the variables as read: nothing is written'))
        report, written, in_progress = [], [], None
        try:
            for (name, guid), (new, allowed) in plan.items():
                in_progress = (name, guid)
                before, after = self.ev.write(name, guid, bytes(new), expected=self.data[(name, guid)])
                written.append(in_progress)
                in_progress = None
                changed = [i for i in range(len(before)) if before[i] != after[i]]
                outside = [i for i in changed if i not in allowed]
                if outside:
                    raise efivars.VariableError(_('{name}: bytes changed outside the settings: {offsets}').format(
                        name=name, offsets=outside))
                report.append((name, guid, len(changed)))
        except (Exception, KeyboardInterrupt) as err:
            raise PartialWrite(err, self._after_failure(written, in_progress, err), backup_folder) from err
        self.pending.clear()
        self.reread()
        return backup_folder, report

    def _condition_variables(self):
        """The readable variables that the display conditions of the pending changes read, the
        ones refusal() evaluates, through the questions they refer to."""
        res = set()
        for q, _old, _new in self.changes():
            formset = self.formset_of(q)
            qids = formset.get('qids', {}) if formset else {}

            def lookup(qid):
                i = qids.get(str(qid))
                if i is None:
                    return None
                other = self.questions[i]
                if self.data.get((other['variable'], other['guid'])) is not None:
                    res.add((other['variable'], other['guid']))
                return self.value(other)
            for _kind, expr in q.get('conditions', []):
                hii.evaluate(expr, lookup)
        return res

    def _after_failure(self, written, in_progress, err):
        """Reads everything again; returns the variables written, and drops their changes from
        the pending ones.

        The one whose write failed (in_progress) counts as written if its content changed,
        unless the write refused it because someone else had changed it."""
        read = self.data.get(in_progress)
        self.reread()
        if (in_progress is not None and not isinstance(err, efivars.VariableChanged)
                and self.data.get(in_progress) != read):
            written = written + [in_progress]
        for k in [k for k in self.pending if k[:2] in written]:
            del self.pending[k]
        return written

    # --- Search ------------------------------------------------------------------
    def search(self, pattern):
        m = pattern.lower()
        return [i for i, q in enumerate(self.questions)
                if m in f"{q['prompt']} {q['help']} {q['id']}".lower()]
