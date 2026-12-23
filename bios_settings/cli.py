"""Command line interface of bios-settings."""
import argparse
import hashlib
import json
import os
import sys

from . import __version__, cbs, ds2501, efivars, exports, hii, i18n, image, sources
from .i18n import _
from .session import PartialWrite, Session, label

BACKUPS = os.environ.get('BIOS_SETTINGS_BACKUPS', '/var/lib/bios-settings/backups')


def _hex(b):
    return ' '.join(f'{x:02x}' for x in b)


def _load(path):
    return sources.load_catalog(path)


def _version(cat):
    return (cat.get('built_on') or {}).get('bios_version')


def _effect(cat, q):
    """When writing this setting will take effect."""
    if cbs.copied_to_apcb(q, _version(cat)):
        return _('The BIOS copies this setting into the APCB: it has no effect until '
                 '"apcb-checksum --update --apply".')
    return _('Takes effect at the next boot.')


def _out_of_scope(version):
    return _('the red list only applies to {version}; under the BIOS {bios!r}, no dangerous setting is '
             'flagged.').format(version=ds2501.BIOS_VERSION, bios=version)


def _flags(q):
    """The flags the tool shows, or why it does not know them."""
    if 'flags' not in q:
        return _('unknown: catalog built before they were recorded, build it again with the catalog command')
    return ', '.join(hii.flag_names(q['flags'])) or _('none')


def _describe(q, v):
    lab = label(q, v)
    return f'0x{v:x}' + (f' ({lab})' if lab else '')


def _find(cat, question):
    """By identifier (Variable:0xoffset) or by exact prompt, ignoring case."""
    qs = [q for q in cat['questions'] if q['id'] == question]
    if not qs:
        qs = [q for q in cat['questions'] if (q['prompt'] or '').strip().lower() == question.strip().lower()]
    if not qs:
        sys.exit(_('No question "{question}". Look for it with: search CATALOG PATTERN').format(question=question))
    locations = {(q['variable'], q['guid'], q['offset'], q['width']) for q in qs}
    if len(locations) > 1:
        lines = '\n'.join(f"  {q['id']}  \"{q['prompt']}\"" for q in qs)
        sys.exit(_('Several locations for "{question}"; give the identifier:').format(question=question)
                 + '\n' + lines)
    return qs[0]


def _interpret(q, text):
    v, reason = exports.interpret(q, text)
    if reason:
        sys.exit(f'{reason} ("{q["prompt"] or q["id"]}").')
    return v


def _backed_up(folder):
    """Says where the backup is, and warns when it will not survive a reboot."""
    print(_('  backup: {folder}').format(folder=folder))
    kind = efivars.volatile(folder)
    if kind:
        print(_('WARNING: the backups are on a memory filesystem ({kind}): they will not survive a reboot. '
                'Set BIOS_SETTINGS_BACKUPS, or --backups, to a folder on a disk.').format(kind=kind))


# --- Commands -----------------------------------------------------------------

def cmd_read_chip(a):
    if a.reads < 2:
        sys.exit(_('--reads: at least 2, so that the reads are compared.'))
    if os.path.exists(a.output):
        sys.exit(_('{path} already exists.').format(path=a.output))
    img = sources.read_chip(reads=a.reads)
    with open(a.output, 'xb') as f:            # never over a file that appeared during the reads
        f.write(img)
    hints = image.bios_hints(img)
    print(_('{reads} identical reads, {n} bytes -> {path}').format(reads=a.reads, n=len(img), path=a.output))
    print(f'sha256 {hashlib.sha256(img).hexdigest()}')
    print(_('UEFI volumes: {volumes}, FF bytes: {ff:.0%}, AMD signature: {amd}').format(
        volumes=hints['uefi_volumes'], ff=hints['ff_ratio'], amd=_('yes') if hints['amd_efs_signature'] else _('no')))
    if not hints['uefi_volumes']:
        print(_('WARNING: no UEFI volume, this is probably not a BIOS.'))


def cmd_catalog(a):
    if os.path.exists(a.output):
        sys.exit(_('{path} already exists.').format(path=a.output))
    size = os.path.getsize(a.image)
    if size > sources.MAX_SIZE:
        sys.exit(_('{path}: {error}. Nothing is written.').format(
            path=a.image, error=_('{n} MiB: too big for a chip image or a catalog').format(n=size // (1024 * 1024))))
    with open(a.image, 'rb') as f:
        img = f.read()
    try:
        cat = sources.catalog_from_image(img, os.path.abspath(a.image))
    except sources.SourceError as e:
        sys.exit(_('{path}: {error}. Nothing is written.').format(path=a.image, error=e))
    except Exception as e:  # noqa: BLE001 - any file can make the decoding fail
        sys.exit(_('{path}: decoding failed ({error}). Nothing is written.').format(
            path=a.image, error=f'{type(e).__name__}: {e}'))
    # UTF-8 whatever the locale, as load_catalog reads it: BIOS texts hold more than ASCII.
    with open(a.output, 'x', encoding='utf-8') as f:
        json.dump(cat, f, indent=1, ensure_ascii=False)
    qs = cat['questions']
    variables = sorted({(q['variable'], q['variable_size']) for q in qs})
    print(_('{blocks} blocks (image and decompressed volumes), {formsets} form sets, {questions} questions '
            '-> {path}').format(blocks=cat['blocks'], formsets=len(cat['formsets']), questions=len(qs),
                                path=a.output))
    print(_('variables: {list}').format(list=', '.join(f"{n} ({_('{n} B').format(n=t)})" for n, t in variables)))
    bits = sum(e.get('bit_field', False) for fs in cat['formsets'] for f in fs['forms'].values()
               for e in f['elements'])
    if bits:
        print(_('{n} setting(s) stored bit by bit, left out: the tool reads and writes whole bytes.').format(n=bits))
    if cat.get('version_missing'):
        print(_('WARNING: the image does not carry the version of the running BIOS ({version!r}): the catalog '
                'will only serve to read, not to write.').format(version=cat['version_missing']))


def cmd_search(a):
    cat = _load(a.catalog)
    s = Session(cat, efivars.Efivars(a.efivars))
    patterns = [m.lower() for m in a.patterns]
    for q in cat['questions']:
        text = f"{q.get('prompt') or ''} {q.get('help') or ''} {q['id']}".lower()
        if not all(m in text for m in patterns):
            continue
        v = s.current_value(q)
        current = _describe(q, v) if v is not None else _('unreadable: {reason}').format(reason=s.reason(q))
        print(_('{id:<22} "{prompt}"  [{type}, {width} B]  current {current}').format(
            id=q['id'], prompt=q.get('prompt') or '', type=q['type'], width=q['width'], current=current))
        if a.details:
            if q.get('help'):
                print(_('    help: {help}').format(help=q['help']))
            print(_('    menu: {formset} > {form}').format(formset=q.get('formset'), form=q.get('form')))
            print(_('    flags: {flags}').format(flags=_flags(q)))
            for o in q.get('options', []):
                print(f"    0x{o['value']:x} = {o['label']}" + (_('  (default)') if o['default'] else ''))
            if 'min' in q:
                print(_('    from {min} to {max}, step {step}').format(min=q['min'], max=q['max'], step=q['step']))


def cmd_get(a):
    cat = _load(a.catalog)
    q = _find(cat, a.question)
    s = Session(cat, efivars.Efivars(a.efivars))
    v = s.current_value(q)
    if v is None:
        sys.exit(_('unreadable: {reason}').format(reason=s.reason(q)))
    print(f"{q['id']} \"{q.get('prompt') or ''}\" = {_describe(q, v)}")


def _catalog_variables(cat, ev):
    seen = sorted({(q['variable'], q['guid']) for q in cat['questions']})
    return [v for v in seen if ev.exists(*v)]


def cmd_backup(a):
    ev = efivars.Efivars(a.efivars)
    variables = _catalog_variables(_load(a.catalog), ev) if a.catalog else None
    folder, m = efivars.backup(ev, a.backups, variables)
    print(_('{n} variables backed up to {folder}').format(n=len(m['variables']), folder=folder))
    for i in m['unreadable']:
        print(_('  unreadable: {name} ({error})').format(name=i['name'], error=i['error']))
    kind = efivars.volatile(folder)
    if kind:
        print(_('WARNING: the backups are on a memory filesystem ({kind}): they will not survive a reboot. '
                'Set BIOS_SETTINGS_BACKUPS, or --backups, to a folder on a disk.').format(kind=kind))


def _partial_write(e):
    """Exits after a write that failed along the way, saying what is written and how to go back."""
    written = ', '.join(name for name, _g in e.written) or _('none')
    message = _('Error while writing: {error}\nVariables written: {written}\nBackup taken before: {folder}').format(
        error=e, written=written, folder=e.backup)
    if e.written:
        message += '\n' + _('To go back: restore {folder} VARIABLE --apply, for each of: {names}').format(
            folder=e.backup, names=', '.join(efivars.restore_argument(e.backup, n, g) for n, g in e.written))
    sys.exit(message)


def cmd_set(a):
    cat = _load(a.catalog)
    q = _find(cat, a.question)
    ev = efivars.Efivars(a.efivars)
    mismatch = sources.catalog_mismatch(cat, ev)
    if mismatch:
        sys.exit(mismatch + ' ' + _('Nothing is written.'))
    # The same checks as F10: read-only, grayed or disabled, variable unreadable, of another
    # size or not changeable. A hidden setting is not refused: it is named on purpose.
    s = Session(cat, ev)
    refusal = s.refusal(q, show_hidden=True)
    if refusal:
        sys.exit(_('"{prompt}": {reason}. Nothing is written.').format(prompt=q['prompt'] or q['id'],
                                                                      reason=refusal))
    k = (q['variable'], q['guid'])
    attributes, before = s.attributes[k], s.data[k]
    new = _interpret(q, a.value)
    o, n = q['offset'], q['width']
    old = s.current_value(q)
    after = bytearray(before)
    after[o:o + n] = new.to_bytes(n, 'little')
    print(f"{q['id']} \"{q.get('prompt') or ''}\"")
    print(_('  variable {variable}-{guid}, attributes 0x{attributes:x}, {n} bytes').format(
        variable=q['variable'], guid=q['guid'], attributes=attributes, n=len(before)))
    print(_('  current {value:<22} bytes {bytes}').format(value=_describe(q, old), bytes=_hex(before[o:o + n])))
    print(_('  new     {value:<22} bytes {bytes}').format(value=_describe(q, new), bytes=_hex(after[o:o + n])))
    if old == new:
        print(_('Nothing to change.'))
        return
    if 'flags' not in q:
        print(_('BIOS flags unknown (catalog built before they were recorded): the tool does not know whether '
                'this setting is read-only or has a callback. Build the catalog again to know.'))
    elif q['flags'] & hii.CALLBACK:
        print(_('BIOS callback (CALLBACK): in the BIOS screen, this choice runs driver code, which may change '
                'other settings; the tool writes only this one.'))
    version = _version(cat)
    if ds2501.out_of_scope(version):
        print(_('WARNING: {problem}').format(problem=_out_of_scope(version)))
    red = ds2501.risk(q, new, version)
    if red:
        print(_('RED LIST ({version}): {reason}').format(version=ds2501.BIOS_VERSION, reason=_(red.reason)))
        print(_('  Possible way back: {recovery}').format(recovery=_(red.recovery)))
    if not a.apply:
        print(_('Dry run: nothing is written. Add --apply to write, and --accept-risk for this red list setting.')
              if red else _('Dry run: nothing is written. Add --apply to write.'))
        return
    if red and not a.accept_risk:
        sys.exit(_('Red list setting: nothing is written. Add --accept-risk to write it anyway.'))
    refusal = s.change(q, new, show_hidden=True)
    if refusal:
        sys.exit(_('"{prompt}": {reason}. Nothing is written.').format(prompt=q['prompt'] or q['id'],
                                                                      reason=refusal))
    try:
        folder, report = s.apply(a.backups, accept_risk=bool(red))
    except PartialWrite as e:
        _partial_write(e)
    _backed_up(folder)
    print(_('Written and read back: {n} byte(s) changed.').format(n=report[0][2]))
    print(_effect(cat, q))
    if q.get('flags', 0) & hii.CALLBACK:
        print(_('BIOS callback (CALLBACK): only this setting is written; in the BIOS screen, this choice would '
                'have run driver code, which may change other settings.'))
    print(_('To go back: restore {folder} {variable} --apply').format(
        folder=folder, variable=efivars.restore_argument(folder, *k)))
    if red:
        print(_('WARNING: with this setting, the machine may no longer boot or be reachable, and restoring '
                'assumes both. Other way back: {recovery}').format(recovery=_(red.recovery)))


def cmd_restore(a):
    ev = efivars.Efivars(a.efivars)
    if ev.real:
        manifest = efivars.read_manifest(a.backup)
        copy = efivars.from_a_copy(manifest)
        if copy:
            sys.exit(_('Backup taken from a copy of the variables ({directory}), not from those of the machine: '
                       'nothing is written.').format(directory=copy))
        mismatches = efivars.identity_mismatches(manifest.get('machine'), efivars.machine_identity())
        if mismatches:
            sys.exit(_('Backup made on another machine or under another BIOS ({mismatches}): nothing is '
                       'written.').format(mismatches=sources.describe_mismatches(mismatches, 'backup')))
    e, saved_attributes, data = efivars.read_backup(a.backup, a.variable)
    attributes, current = ev.read(e['name'], e['guid'])
    if attributes != saved_attributes or len(current) != len(data):
        sys.exit(_('Attributes or size different from the backup: nothing is written.'))
    diff = [i for i in range(len(current)) if current[i] != data[i]]
    offsets = ', '.join(hex(i) for i in diff[:16]) + (' ...' if len(diff) > 16 else '')
    print(_('{name}-{guid}: {n} byte(s) different from the backup').format(name=e['name'], guid=e['guid'], n=len(diff))
          + (' ' + _('(offsets {offsets})').format(offsets=offsets) if diff else ''))
    if not diff:
        return
    if not a.apply:
        print(_('Dry run: nothing is written. Add --apply to restore.'))
        return
    with ev.lock():                    # main() already holds it with --apply: for any other caller
        if ev.read(e['name'], e['guid']) != (attributes, current):
            sys.exit(_('{name} changed since it was read: nothing is written').format(name=e['name']))
        folder, m = efivars.backup(ev, a.backups, [(e['name'], e['guid'])])
        if not _saved(m, e['name'], e['guid'], current):
            sys.exit(_('Backing up the current state failed: nothing is written.'))
        _backed_up(folder)
        ev.write(e['name'], e['guid'], data, expected=current)
    print(_('Restored and read back. Takes effect at the next boot.'))


def _saved(manifest, name, guid, content):
    """True if the backup holds the variable with this content: the state the write replaces."""
    digest = hashlib.sha256(content).hexdigest()
    return any(v.get('name') == name and v.get('guid') == guid and v.get('sha256') == digest
               for v in manifest['variables'])


def _field_name(cat, offset):
    if not cat:
        return ''
    for q in cat['questions']:
        if q['variable'] == cbs.NAME and q['offset'] == offset:
            return f" \"{q['prompt']}\""
    return ''


def _offsets(text):
    """The offsets of --accept, in hexadecimal with 0x, as apcb-checksum shows them: without
    the prefix, 52 would read 0x34 in decimal, or 0x52 in hexadecimal."""
    items = [x.strip() for x in text.split(',') if x.strip()]
    try:
        if all(x[:2].lower() == '0x' for x in items):
            return {int(x, 16) for x in items}
    except ValueError:
        pass
    sys.exit(_('--accept "{text}": expected offsets in hexadecimal, with 0x, separated by commas '
               '(0x4b,0x52).').format(text=text))


def cmd_apcb_checksum(a):
    accepted = _offsets(a.accept)
    unknown = sorted(accepted - {o for o, _w in cbs.FIELDS})
    if unknown:
        sys.exit(_('--accept: {offsets}: not a field copied into the APCB. Nothing is done.').format(
            offsets=', '.join(f'0x{o:x}' for o in unknown)))
    ev = efivars.Efivars(a.efivars)
    if ev.real:
        version = efivars.machine_identity().get('bios_version')
        if version != cbs.BIOS_VERSION:
            sys.exit(_('BIOS {version!r}: this computation only applies to {expected}. Nothing is done.').format(
                version=version, expected=cbs.BIOS_VERSION))
    attributes, data = ev.read(cbs.NAME, cbs.GUID)
    reasons = cbs.check_structure(data)
    if reasons:
        sys.exit(_('{name} does not look like the expected structure ({reasons}). Nothing is done.').format(
            name=cbs.NAME, reasons=', '.join(reasons)))
    if not cbs.self_test():
        sys.exit(_('The computation does not find its known values (defaults and test pattern): nothing is '
                   'done.'))
    cat = _load(a.catalog) if a.catalog else None
    stored, computed = cbs.stored_checksum(data), cbs.checksum(data)
    print(_('{name}: stored checksum 0x{stored:08x}, computed on the variable 0x{computed:08x}').format(
        name=cbs.NAME, stored=stored, computed=computed))
    differences = cbs.differences_from_defaults(data)
    print(_('Settings copied into the APCB that differ from the default: {n}').format(n=len(differences))
          + ('' if cat else ' ' + _('(named by their offset only: --catalog to name them)')))
    for o, n, default, current in differences:
        note = ('' if o in cbs.TRIED else '  ' + _('(accepted)') if o in accepted else '  ' + _('(never tried)'))
        print(_('  0x{offset:03x}{name}: default 0x{default:x}, current 0x{current:x}').format(
            offset=o, name=_field_name(cat, o), default=default, current=current) + note)
    never = ','.join(f'0x{o:x}' for o, _n, _d, _a in differences if o not in cbs.TRIED and o not in accepted)
    if stored == computed:
        print(_('Up to date: the stored checksum matches the settings of the variable. This does not prove\n'
                'that the APCB holds them: at boot, the BIOS only copies the variable when this checksum\n'
                'differs from the one stored in the APCB, which the tool does not read.'))
        return
    print(_('The stored checksum does not match the settings of the variable. What the APCB holds, the\n'
            'tool does not read: at boot, the BIOS only copies the variable when the stored checksum\n'
            'differs from the one of the APCB.'))
    if not a.update:
        print(_('With --update, the computed checksum replaces the stored one; at the next boot, the BIOS\n'
                'will see the difference with the APCB and copy the variable into it, read at the boot after.'))
        return
    after = cbs.with_checksum(data)
    print(_('  bytes 8 to 11: {before} -> {after}').format(before=_hex(data[8:12]), after=_hex(after[8:12])))
    tried = _(' and ').join(f'0x{o:x}' for o in cbs.TRIED)
    refusal = _('Fields never tried on the machine (only {tried} were): {never}. The security processor reads '
                'them from the APCB before the BIOS: a wrong setting can prevent booting, and restoring assumes '
                'that the machine boots. To copy them anyway, name them one by one: --accept {never}').format(
                    tried=tried, never=never)
    if not a.apply:
        if never:
            print(refusal)
        print(_('Dry run: nothing is written. Add --apply to write.'))
        return
    if never:
        sys.exit(refusal + '\n' + _('Nothing is written.'))
    with ev.lock():                    # main() already holds it with --apply: for any other caller
        if ev.read(cbs.NAME, cbs.GUID) != (attributes, data):
            sys.exit(_('{name} changed since it was read: nothing is written').format(name=cbs.NAME))
        folder, m = efivars.backup(ev, a.backups, [(cbs.NAME, cbs.GUID)])
        if not _saved(m, cbs.NAME, cbs.GUID, data):
            sys.exit(_('Backing up the variable failed: nothing is written.'))
        _backed_up(folder)
        bef, aft = ev.write(cbs.NAME, cbs.GUID, after, expected=data)
    changed = [i for i in range(len(bef)) if bef[i] != aft[i]]
    if any(not (8 <= i < 12) for i in changed):
        sys.exit(_('WARNING: written, but reading back shows bytes changed outside the checksum: {offsets}\n'
                   'To go back: restore {folder} {name} --apply').format(
                       offsets=changed, folder=folder, name=efivars.restore_argument(folder, cbs.NAME, cbs.GUID)))
    print(_('Written and read back: {n} byte(s) changed.').format(n=len(changed)))
    print(_('At the next boot, the BIOS copies the variable into the APCB (it writes the chip); the\n'
            'security processor reads it at the boot after. Check the real effect then: it does not\n'
            'apply everything (on the DS2501, it drops the forced UMA size).\n'
            'To go back before the next boot:\n'
            '  restore {folder} {name} --apply\n'
            'This backup only undoes the checksum, and only before that boot: it already holds the new\n'
            'settings. After a boot, to go back on the settings themselves, restore the backup taken by\n'
            'set or by F10 before changing them.').format(
                folder=folder, name=efivars.restore_argument(folder, cbs.NAME, cbs.GUID)))


def cmd_export(a):
    cat = _load(a.catalog)
    ev = efivars.Efivars(a.efivars)
    mismatch = sources.catalog_mismatch(cat, ev)
    if mismatch:
        sys.exit(mismatch + ' ' + _('Nothing is exported: the export would serve to write.'))
    if a.output != '-' and os.path.exists(a.output):
        sys.exit(_('{path} already exists.').format(path=a.output))
    machine = efivars.machine_identity() if ev.real else (cat.get('built_on') or {})
    text, n, unreadable, invisible = exports.export(cat, Session(cat, ev), machine, a.non_default)
    if a.output == '-':
        # The export is data: UTF-8 as in a file, not the encoding of the terminal.
        binary = getattr(sys.stdout, 'buffer', None)
        if binary is None:
            sys.stdout.write(text)
        else:
            sys.stdout.flush()
            binary.write(text.encode('utf-8'))
    else:
        with open(a.output, 'x', encoding='utf-8') as f:
            f.write(text)
    stream = sys.stderr if a.output == '-' else sys.stdout
    print((_('{n} settings exported (those that differ from the default) -> {path}') if a.non_default
           else _('{n} settings exported -> {path}')).format(n=n, path=a.output), file=stream)
    if invisible:
        print(_('{n} variables invisible to the operating system (without the RT attribute), not exported: '
                'normal, only the BIOS reads them.').format(n=len(invisible)), file=stream)
    names = [name for name, _g in unreadable]
    for (name, guid), reason in sorted(unreadable.items()):
        shown = f'{name}-{guid}' if names.count(name) > 1 else name
        print(_('Not exported: {name} ({reason})').format(name=shown, reason=reason), file=stream)


def cmd_import(a):
    cat = _load(a.catalog)
    ev = efivars.Efivars(a.efivars)
    mismatch = sources.catalog_mismatch(cat, ev)
    if mismatch:
        sys.exit(mismatch + ' ' + _('Nothing is written.'))
    try:
        if a.file == '-':
            binary = getattr(sys.stdin, 'buffer', None)
            text = sys.stdin.read() if binary is None else binary.read().decode('utf-8')
        else:
            with open(a.file, encoding='utf-8') as f:
                text = f.read()
        export = exports.read_export(text)
    except (exports.ExportError, UnicodeDecodeError) as e:
        sys.exit(f'{a.file}: {e}')
    mismatches = efivars.identity_mismatches(export['machine'], cat.get('built_on') or {})
    if mismatches:
        sys.exit(_('Export made on another machine or under another BIOS than this catalog ({mismatches}): '
                   'nothing is written.').format(mismatches=sources.describe_mismatches(mismatches, 'export')))
    s = Session(cat, ev)
    changes, errors, unchanged = exports.prepare_import(cat, s, export)
    print(_('Export of {date}: {n} settings, {unchanged} already at the right value, {changes} to change.').format(
        date=export.get('date', '?'), n=len(export['settings']), unchanged=unchanged, changes=len(changes)))
    for q, old, new in changes:
        print(f"  {q['id']:<22} \"{q['prompt']}\": {_describe(q, old)} -> {_describe(q, new)}")
    if errors:
        print(_('{n} setting(s) refused:').format(n=len(errors)))
        for e in errors:
            print(f'  {e}')
        sys.exit(_('Import refused: nothing is written, not even the other settings.'))
    if not changes:
        print(_('Nothing to change.'))
        return
    version = _version(cat)
    if ds2501.out_of_scope(version):
        print(_('WARNING: {problem}').format(problem=_out_of_scope(version)))
    reds = s.risks()
    for q, _a, _n, e in reds:
        print(_('RED LIST ({version}): "{prompt}": {reason}').format(
            version=ds2501.BIOS_VERSION, prompt=q['prompt'], reason=_(e.reason)))
        print(_('  Possible way back: {recovery}').format(recovery=_(e.recovery)))
    callbacks = [q['prompt'] or q['id'] for q, _a, _n in changes if q.get('flags', 0) & hii.CALLBACK]
    if callbacks:
        print(_('BIOS callbacks (CALLBACK): in the BIOS screen, changing these settings would run driver code, '
                'which may change others; the tool writes only these: {names}').format(names=', '.join(callbacks)))
    if any('flags' not in q for q, _a, _n in changes):
        print(_('BIOS flags unknown (catalog built before they were recorded): build the catalog again to see '
                'the read-only settings and those with a callback.'))
    apcb = [q['prompt'] or q['id'] for q, _a, _n in changes if cbs.copied_to_apcb(q, version)]
    if apcb:
        print(_('Copied by the BIOS into the APCB, no effect until "apcb-checksum --update --apply": {names}').format(
            names=', '.join(apcb)))
    if not a.apply:
        print(_('Dry run: nothing is written. Add --apply to write, and --accept-risk for the red list settings.')
              if reds else _('Dry run: nothing is written. Add --apply to write.'))
        return
    if reds and not a.accept_risk:
        sys.exit(_('Red list settings: nothing is written. Add --accept-risk to write them anyway.'))
    try:
        folder, report = s.apply(a.backups, accept_risk=bool(reds))
    except PartialWrite as e:
        _partial_write(e)
    for name, _g, k in report:
        print(_('Written and read back: {name}, {n} byte(s) changed.').format(name=name, n=k))
    _backed_up(folder)
    print(_('Takes effect at the next boot, except for the settings copied into the APCB: after '
            '"apcb-checksum --update --apply".') if apcb else _('Takes effect at the next boot.'))
    print(_('To go back: restore {folder} VARIABLE --apply, for each of: {names}').format(
        folder=folder, names=', '.join(efivars.restore_argument(folder, name, g) for name, g, _k in report)))
    if reds:
        print(_('WARNING: with the red list settings, the machine may no longer boot or be reachable, and '
                'restoring assumes both.'))


def _terminal():
    """True if the input and the output are a terminal: without one, no interface."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _require_terminal():
    if not _terminal():
        sys.exit(_('The interface needs a terminal: the input or the output is not one.'))


def cmd_browse(a):
    write = a.write or a.write_interface
    ev = efivars.Efivars(a.efivars)
    from . import tui
    if not a.catalog:
        _require_terminal()
        tui.home(ev, write=write, backups=a.backups)
        return
    try:
        cat = sources.open_file(a.catalog)
    except sources.SourceError as e:
        sys.exit(f'{a.catalog}: {e}')
    mismatch = sources.catalog_mismatch(cat, ev)
    if mismatch and write:
        sys.exit(mismatch + ' ' + _('Nothing is written: run again without --write to only read.'))
    if mismatch:
        print(_('WARNING: {problem}').format(problem=mismatch), file=sys.stderr)
    _require_terminal()
    message = _('WARNING: {problem}').format(problem=mismatch) if mismatch else sources.bios_texts(cat, ev)
    tui.launch(cat, ev, write=write, backups=a.backups, message=message, source=sources.describe_origin(cat),
               warning=bool(mismatch))


def _language_from(argv):
    """--lang is read before the parser is built, so that its help is translated."""
    for k, arg in enumerate(argv):
        if arg == '--lang' and k + 1 < len(argv):
            return argv[k + 1]
        if arg.startswith('--lang='):
            return arg.split('=', 1)[1]
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    i18n.choose(_language_from(argv))
    # A message the terminal cannot show (an accent, a BIOS text, under an ASCII locale) must
    # not end a command in a traceback: the character is replaced.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    p = argparse.ArgumentParser(
        prog='bios-settings', description=_('Read, back up and change the settings of the BIOS. Without a command: '
                                            "the keyboard interface, which reads the machine's chip or opens a file."))
    p.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    p.add_argument('--lang', choices=('en', 'fr'), help=_('language of the messages (default: from the locale)'))
    p.add_argument('--efivars', default=efivars.EFIVARS, help=_('efivarfs folder (for tests)'))
    p.add_argument('--write', action='store_true', dest='write_interface',
                   help=_('without a command: F10 may write to the BIOS, after confirmation'))
    p.add_argument('--backups', dest='backups_interface',
                   help=_('folder of the backups, for the interface or for the command that follows'))
    s = p.add_subparsers(dest='command', metavar='COMMAND')
    backups_help = _('folder of the backups (default: $BIOS_SETTINGS_BACKUPS, else {default})').format(
        default='/var/lib/bios-settings/backups')
    catalog_help = _('a catalog (.json), made by the catalog command')
    question_help = _('identifier (Variable:0xoffset) or exact prompt of the setting')
    apply_help = _('write; without it, a dry run that writes nothing')

    c = s.add_parser('read-chip', help=_('copy the memory window of the chip (16 MiB below 4 GiB)'))
    c.add_argument('output', help=_('the image to write (.bin)'))
    c.add_argument('--reads', type=int, default=2, help=_('number of reads compared'))
    c.set_defaults(f=cmd_read_chip)

    c = s.add_parser('catalog', help=_('decode the menus of a BIOS image'))
    c.add_argument('image', help=_('a BIOS image (.bin)'))
    c.add_argument('output', help=_('the catalog to write (.json)'))
    c.set_defaults(f=cmd_catalog)

    c = s.add_parser('search', help=_('search settings and read their current value'))
    c.add_argument('catalog', help=catalog_help)
    c.add_argument('patterns', nargs='+', help=_('words searched in the prompt, the help and the identifier'))
    c.add_argument('-d', '--details', action='store_true', help=_('options, help, menu, flags'))
    c.set_defaults(f=cmd_search)

    c = s.add_parser('get', help=_('current value of a setting'))
    c.add_argument('catalog', help=catalog_help); c.add_argument('question', help=question_help)
    c.set_defaults(f=cmd_get)

    c = s.add_parser('backup', help=_('back up the UEFI variables'))
    c.add_argument('--catalog', help=_('back up only the variables of this catalog'))
    c.add_argument('--backups', help=backups_help)
    c.set_defaults(f=cmd_backup)

    c = s.add_parser('set', help=_('change a setting (dry run without --apply)'))
    c.add_argument('catalog', help=catalog_help); c.add_argument('question', help=question_help)
    c.add_argument('value', help=_('the label of an option, or a number'))
    c.add_argument('--apply', action='store_true', help=apply_help); c.add_argument('--backups', help=backups_help)
    c.add_argument('--accept-risk', action='store_true', help=_('also write a setting of the DS2501 red list'))
    c.set_defaults(f=cmd_set)

    c = s.add_parser('export', help=_('write the settings by name to a readable file (JSON)'))
    c.add_argument('catalog', help=catalog_help)
    c.add_argument('output', nargs='?', default='-', help=_('a file, or - (default)'))
    c.add_argument('--non-default', action='store_true', help=_('only the settings that differ from the default'))
    c.set_defaults(f=cmd_export)

    c = s.add_parser('import', help=_('apply an export again (dry run without --apply)'))
    c.add_argument('catalog', help=catalog_help)
    c.add_argument('file', help=_('an export, or - for the standard input'))
    c.add_argument('--apply', action='store_true', help=apply_help); c.add_argument('--backups', help=backups_help)
    c.add_argument('--accept-risk', action='store_true', help=_('also write the settings of the DS2501 red list'))
    c.set_defaults(f=cmd_import)

    c = s.add_parser('browse', help=_('browse the menus with the keyboard (read-only without --write); without '
                                      'a file, the home screen of the interface'))
    c.add_argument('catalog', nargs='?', help=_('a catalog (.json) or a BIOS image (.bin)'))
    c.add_argument('--write', action='store_true', help=_('F10 may write to the BIOS, after confirmation'))
    c.add_argument('--backups', help=backups_help)
    c.set_defaults(f=cmd_browse)

    c = s.add_parser('restore', help=_('put a variable back from a backup (dry run without --apply)'))
    c.add_argument('backup', help=_('a dated folder of backups'))
    c.add_argument('variable', help=_('the name of the variable, or NAME-GUID'))
    c.add_argument('--apply', action='store_true', help=apply_help); c.add_argument('--backups', help=backups_help)
    c.set_defaults(f=cmd_restore)

    c = s.add_parser('apcb-checksum', help=_('AMD CBS checksum of the DS2501: check it, or compute it again so '
                                             'that the BIOS copies the variable into the APCB (dry run without '
                                             '--apply)'))
    c.add_argument('--catalog', help=_('to name the settings'))
    c.add_argument('--update', action='store_true', help=_('replace the stored checksum with the computed one'))
    c.add_argument('--apply', action='store_true', help=apply_help); c.add_argument('--backups', help=backups_help)
    c.add_argument('--accept', default='', metavar='0x4b,0x52',
                   help=_('also copy these fields, beyond those tried on the machine (0xc1, 0xc4)'))
    c.set_defaults(f=cmd_apcb_checksum)

    a = p.parse_args(argv)
    if a.command is None:
        if not _terminal():
            p.print_help(sys.stderr)
            sys.exit('\n' + _('Without a terminal, no interface: give a command.'))
        a.f, a.catalog, a.write, a.backups = cmd_browse, None, False, a.backups_interface or BACKUPS
    else:
        if a.write_interface and a.command != 'browse':
            p.error(_('--write before the command only applies to the interface (browse, or no command)'))
        # --backups before the command must not be dropped in silence: the backup would land
        # elsewhere than asked.
        if a.backups_interface is not None:
            if not hasattr(a, 'backups'):
                p.error(_('--backups: the command {command} takes no backup').format(command=a.command))
            if a.backups is not None and a.backups != a.backups_interface:
                p.error(_('--backups given twice, with two folders'))
            a.backups = a.backups or a.backups_interface
        if hasattr(a, 'backups'):
            a.backups = a.backups or BACKUPS
    try:
        if getattr(a, 'apply', False):
            # The lock before the backup: a refusal must leave nothing behind.
            with efivars.Efivars(a.efivars).lock():
                a.f(a)
        else:
            a.f(a)
    except (efivars.VariableError, image.ReadError, sources.SourceError, OSError) as e:
        sys.exit(_('Error: {error}').format(error=e))
