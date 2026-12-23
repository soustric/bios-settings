"""Reading, backing up and writing UEFI variables through efivarfs.

An efivarfs file holds 4 bytes of attributes followed by the data. It is written in a
single write() call, with the same attributes as the variable in place. The kernel
protects most of these files with the immutable attribute: where a file carries it, it is
lifted for the time of the write, then set back.
"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import stat
import struct
import subprocess

from .i18n import _

EFIVARS = '/sys/firmware/efi/efivars'
_EFIVARFS = EFIVARS                   # the real one, even when tests replace EFIVARS
NV, BS, RT = 0x1, 0x2, 0x4


class VariableError(Exception):
    pass


class VariableChanged(VariableError):
    """The variable is no longer the one the caller read: nothing was written."""


class VariableMissing(VariableError):
    """No such variable is visible to the operating system."""


class Busy(VariableError):
    """Another bios-settings is writing to the same variables: nothing was written."""


_LOCKS = {}                           # lock path -> [descriptor, holds], for this process
_GUID = re.compile(r'[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def name_problem(name, guid):
    """Why NAME-GUID cannot name a variable file, or None. A catalog or a manifest may have
    been edited by hand: a name with a / would lead out of the variable folder."""
    if not isinstance(name, str) or not name or '/' in name or '\0' in name:
        return _('variable name {name!r} not allowed').format(name=name)
    if not isinstance(guid, str) or not _GUID.fullmatch(guid):
        return _('GUID {guid!r} not allowed').format(guid=guid)
    return None


def lock_path(directory):
    """The lock file of a variable directory. For efivarfs, where no file can be created,
    in /run/lock; for a copy, inside the copy (list() does not see it)."""
    if not is_efivarfs(directory, _EFIVARFS):
        return os.path.join(directory, '.bios-settings.lock')
    # A fixed place, not $TMPDIR: two processes with two TMPDIR would take two locks.
    base = next(b for b in ('/run/lock', '/run', '/tmp') if os.path.isdir(b))
    return os.path.join(base, 'bios-settings-efivars.lock')


# FS_IOC_GETFLAGS, _IOR('f', 1, long) in the encoding every architecture with UEFI shares; the
# kernel fills an int.
_GETFLAGS = (2 << 30) | (struct.calcsize('l') << 16) | (ord('f') << 8) | 1
_IMMUTABLE = 0x10


def immutable(path):
    """True if the file carries the immutable attribute. The kernel sets it on the variables it
    does not know, most of them, and not on the standard ones (Timeout, BootOrder...). When the
    attribute cannot be read: True, what the tool assumed of every variable before 0.3.6;
    chattr then fails the same way, and nothing is written."""
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            flags = fcntl.ioctl(fd, _GETFLAGS, bytes(8))
        finally:
            os.close(fd)
    except OSError:
        return True
    return bool(struct.unpack_from('=i', flags)[0] & _IMMUTABLE)


def is_efivarfs(directory, reference=None):
    """True for the real UEFI variables: the efivarfs folder, or any folder mounted as
    efivarfs (in a container, a chroot). Then the identity of the machine is checked and the
    immutable attribute handled."""
    reference = EFIVARS if reference is None else reference
    return os.path.realpath(directory) == os.path.realpath(reference) or mount_type(directory) == 'efivarfs'


class Efivars:
    def __init__(self, directory=EFIVARS):
        self.directory = directory
        self.real = is_efivarfs(directory)

    @contextlib.contextmanager
    def lock(self):
        """One writer at a time on these variables, among every bios-settings of the machine
        (interface, command line, agents). Reentrant within a process. Held by another
        process: Busy, without waiting."""
        path = lock_path(self.directory)
        if path not in _LOCKS:
            fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                raise Busy(_('another bios-settings is already writing these variables (lock {path}): '
                             'nothing is written').format(path=path))
            _LOCKS[path] = [fd, 0]
        _LOCKS[path][1] += 1
        try:
            yield
        finally:
            _LOCKS[path][1] -= 1
            if _LOCKS[path][1] == 0:
                fd = _LOCKS.pop(path)[0]
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

    def path(self, name, guid):
        problem = name_problem(name, guid)
        if problem:
            raise VariableError(problem)
        return os.path.join(self.directory, f'{name}-{guid.lower()}')

    def exists(self, name, guid):
        return os.path.exists(self.path(name, guid))

    def read(self, name, guid):
        """Returns (attributes, data)."""
        try:
            with open(self.path(name, guid), 'rb') as f:
                raw = f.read()
        except FileNotFoundError:
            raise VariableMissing(_('variable missing: {name}-{guid}').format(name=name, guid=guid))
        if len(raw) < 4:
            raise VariableError(_('variable unreadable: {name}-{guid}').format(name=name, guid=guid))
        return struct.unpack('<I', raw[:4])[0], raw[4:]

    def list(self):
        """Returns [(name, guid)]; the GUID always takes the last 36 characters."""
        res = []
        for f in sorted(os.listdir(self.directory)):
            if len(f) > 37 and f[-37] == '-':
                res.append((f[:-37], f[-36:]))
        return res

    def _immutable(self, path, on):
        if not self.real:
            return
        option = '+i' if on else '-i'
        try:
            subprocess.run(['chattr', option, path], check=True)
        except (subprocess.CalledProcessError, OSError) as e:
            raise VariableError(_('chattr {option} {path} failed: {error}').format(option=option, path=path,
                                                                                  error=e))

    def write(self, name, guid, data, *, expected):
        """Replaces the data of an existing variable, with its current attributes.

        expected: the content from which the caller computed `data`. The variable is read
        again right before writing; if it differs, nothing is written. All of it under the
        lock (see lock).
        """
        with self.lock():
            return self._write(name, guid, data, expected)

    def _write(self, name, guid, data, expected):
        attributes, before = self.read(name, guid)
        if before != bytes(expected):
            raise VariableChanged(_('{name} changed since it was read: nothing is written').format(name=name))
        if len(data) != len(before):
            raise VariableError(_('different size: {before} -> {after} bytes').format(before=len(before),
                                                                                     after=len(data)))
        if not attributes & NV or not attributes & RT:
            raise VariableError(_('attributes 0x{attributes:x}: the variable cannot be changed from the '
                                  'operating system').format(attributes=attributes))
        path = self.path(name, guid)
        # Set back only where it was: a variable left immutable that was not (Timeout) would no
        # longer be the one found, until the next boot.
        protected = self.real and immutable(path)
        if protected:
            self._immutable(path, False)          # on failure: nothing is written
        failure = reset = None
        try:
            try:
                fd = os.open(path, os.O_WRONLY)
                try:
                    buffer = struct.pack('<I', attributes) + bytes(data)
                    n = os.write(fd, buffer)
                    if n != len(buffer):
                        failure = VariableError(_('partial write: {n} bytes of {total}').format(
                            n=n, total=len(buffer)))
                finally:
                    os.close(fd)
            except OSError as e:
                failure = VariableError(_('writing {name} refused by the system: {error}').format(name=name,
                                                                                               error=e))
        finally:
            # The immutable attribute is set back whatever happens, Ctrl-C included; if it is
            # not, say so without hiding what the write did.
            if protected and os.path.exists(path):
                try:
                    self._immutable(path, True)
                except VariableError as e:
                    reset = _('immutable attribute not set back ({error})').format(error=e)
        if failure:
            raise VariableError(f'{failure}; {reset}') if reset else failure
        attributes2, after = self.read(name, guid)
        if after != bytes(data) or attributes2 != attributes:
            raise VariableError(_('read back differs from what was written')
                                + (f'; {reset}' if reset else ''))
        if reset:
            raise VariableError(_('{name} is written and read back, but: {problem}').format(name=name,
                                                                                         problem=reset))
        return before, after


def machine_identity():
    """A few DMI fields, to know which machine a backup comes from."""
    res = {}
    for field in ('board_vendor', 'board_name', 'product_name', 'bios_vendor', 'bios_version', 'bios_date'):
        try:
            # A board may leave anything in these fields: undecodable bytes are replaced.
            with open(f'/sys/class/dmi/id/{field}', encoding='utf-8', errors='replace') as f:
                res[field] = f.read().strip()
        except OSError:
            pass
    return res


# The fields that must match between the running machine and the one of a catalog or a
# backup.
IDENTITY_FIELDS = ('board_name', 'product_name', 'bios_version')


def identity_mismatches(reference, current):
    """[(field, reference value, current value)] for each field of IDENTITY_FIELDS that
    differs, or is missing on one side: a missing field proves nothing about the machine."""
    reference = reference or {}
    return [(c, reference.get(c), current.get(c)) for c in IDENTITY_FIELDS
            if not reference.get(c) or reference.get(c) != current.get(c)]


_VOLATILE = {'tmpfs', 'ramfs', 'rootfs'}


def mount_type(path, mounts='/proc/mounts'):
    """The type of the filesystem that holds `path`, or None: the deepest mount point that
    holds the path wins."""
    path = os.path.realpath(path)
    best, kind = '', None
    try:
        with open(mounts, encoding='utf-8', errors='replace') as f:      # a mount point is any bytes
            for line in f:
                fields = line.split()
                if len(fields) < 3:
                    continue
                point = fields[1].replace('\\040', ' ')
                if (path == point or path.startswith(point.rstrip('/') + '/')) and len(point) >= len(best):
                    best, kind = point, fields[2]
    except OSError:
        return None
    return kind


def volatile(path, mounts='/proc/mounts'):
    """The filesystem type if `path` lives in memory (tmpfs, ramfs, rootfs) and will not
    survive a reboot, else None."""
    kind = mount_type(path, mounts)
    return kind if kind in _VOLATILE else None


def backup(ev, destination, variables=None, exclude=('dump-type',)):
    """Copies variables (raw efivarfs files) and a manifest into a dated folder.

    variables: list of (name, guid); by default all of them, except the names starting
    with a prefix of `exclude` (the kernel's crash reports).
    """
    stamp = datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')
    os.makedirs(destination, exist_ok=True)
    folder, n = os.path.join(destination, stamp), 1
    while True:                       # two backups within the same second
        try:
            os.mkdir(folder)
            break
        except FileExistsError:
            n += 1
            folder = os.path.join(destination, f'{stamp}-{n}')
    if variables is None:
        variables = [v for v in ev.list() if not v[0].startswith(tuple(exclude))]
    # Where the variables were read: `machine` is the running one even for a copy given with
    # --efivars, and such a backup must not pass for one of the machine (see restore).
    manifest = {'date': stamp, 'machine': machine_identity(),
                'efivars': {'directory': os.path.abspath(ev.directory), 'real': ev.real},
                'variables': [], 'unreadable': []}
    for name, guid in variables:
        try:
            attributes, data = ev.read(name, guid)
        except (VariableError, OSError) as e:
            manifest['unreadable'].append({'name': name, 'guid': guid, 'error': str(e)})
            continue
        file = f'{name}-{guid}.var'
        with open(os.path.join(folder, file), 'wb') as f:
            f.write(struct.pack('<I', attributes) + data)
            _on_disk(f)
        # Read back: a backup that is not the variable is no way back, and no write follows.
        with open(os.path.join(folder, file), 'rb') as f:
            if f.read() != struct.pack('<I', attributes) + data:
                manifest['unreadable'].append({'name': name, 'guid': guid,
                                               'error': _('the copy read back differs from the variable')})
                continue
        manifest['variables'].append({'name': name, 'guid': guid, 'attributes': attributes,
                                      'size': len(data), 'file': file,
                                      'sha256': hashlib.sha256(data).hexdigest()})
    with open(os.path.join(folder, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        _on_disk(f)
    for d in (folder, destination):           # the names too: the backup is the way back
        fd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return folder, manifest


def _on_disk(f):
    """A power cut right after writing the BIOS must not take the backup with it."""
    f.flush()
    os.fsync(f.fileno())


# Backups made before the tool switched to English (reglages-bios, up to 0.2.0) have a
# French manifest: manifeste.json, with French keys. They stay restorable.
_LEGACY_KEYS = {'nom': 'name', 'attributs': 'attributes', 'taille': 'size', 'fichier': 'file',
                'illisibles': 'unreadable', 'erreur': 'error'}


def _english(value):
    if isinstance(value, dict):
        return {_LEGACY_KEYS.get(k, k): _english(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_english(v) for v in value]
    return value


def read_manifest(folder):
    path = os.path.join(folder, 'manifest.json')
    if not os.path.exists(path) and os.path.exists(os.path.join(folder, 'manifeste.json')):
        path = os.path.join(folder, 'manifeste.json')
    try:
        # A manifest written before 0.3.6 is in the encoding of its locale: what restore
        # needs of it (names, files, hashes) is ASCII, the rest is replaced.
        with open(path, encoding='utf-8', errors='replace') as f:
            manifest = _english(json.load(f))
    except (OSError, ValueError) as e:
        raise VariableError(_('manifest unreadable: {path}: {error}').format(path=path, error=e))
    if not isinstance(manifest, dict) or not isinstance(manifest.get('variables'), list):
        raise VariableError(_('manifest without a list of variables: {path}').format(path=path))
    return manifest


def from_a_copy(manifest):
    """The folder the backup was taken from when it is a copy of the variables, not those of the
    machine; None otherwise, and for a backup taken before 0.3.6, which does not say."""
    origin = manifest.get('efivars')
    if isinstance(origin, dict) and origin.get('real') is False:
        return str(origin.get('directory') or '?')
    return None


def _entries(manifest, variable):
    """The entries of a manifest for `variable`: a name, or NAME-GUID as the backup files are
    named, for when two variables share a name."""
    entries = [v for v in manifest['variables'] if isinstance(v, dict) and v.get('name') == variable]
    if not entries and len(variable) > 37 and variable[-37] == '-':
        name, guid = variable[:-37], variable[-36:].lower()
        entries = [v for v in manifest['variables'] if isinstance(v, dict) and v.get('name') == name
                   and str(v.get('guid', '')).lower() == guid]
    return entries


def restore_argument(folder, name, guid):
    """What to give restore for this variable of the backup: its name, or NAME-GUID when the
    name alone is ambiguous."""
    try:
        manifest = read_manifest(folder)
    except VariableError:
        return f'{name}-{guid}'
    return name if len(_entries(manifest, name)) == 1 else f'{name}-{guid}'


def read_backup(folder, variable):
    """Returns (manifest entry, attributes, data) for a backed-up variable, given by its name
    or by NAME-GUID."""
    manifest = read_manifest(folder)
    entries = _entries(manifest, variable)
    if len(entries) > 1:
        raise VariableError(_('{n} variables named {name} in the backup: give NAME-GUID, as the backup files '
                              'are named').format(n=len(entries), name=variable))
    if not entries:
        raise VariableError(_('no variable {name} in the backup').format(name=variable))
    e = entries[0]
    if not all(isinstance(e.get(c), str) for c in ('guid', 'file', 'sha256')):
        raise VariableError(_('incomplete manifest for {name}: {folder}').format(name=variable, folder=folder))
    problem = name_problem(e['name'], e['guid'])
    if problem:
        raise VariableError(_('manifest of {folder}: {problem}').format(folder=folder, problem=problem))
    # The manifest says which file to read: only a file of the backup folder itself. Its
    # hash proves nothing here, since the manifest gives it too.
    if e['file'] in ('', '.', '..') or '/' in e['file'] or '\0' in e['file']:
        raise VariableError(_('manifest of {folder}: file {file!r} outside the backup').format(
            folder=folder, file=e['file']))
    path = os.path.join(folder, e['file'])
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            raise VariableError(_('backup unreadable: {error}').format(error=_('{file} is not a plain file').format(
                file=e['file'])))
        with open(path, 'rb') as f:
            raw = f.read()
    except OSError as err:
        raise VariableError(_('backup unreadable: {error}').format(error=err))
    data = raw[4:]
    if len(raw) < 4 or hashlib.sha256(data).hexdigest() != e['sha256']:
        raise VariableError(_('truncated, or hash different from the manifest: {file}').format(file=e['file']))
    return e, struct.unpack('<I', raw[:4])[0], data
