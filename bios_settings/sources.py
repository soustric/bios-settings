"""Where the menus come from: the machine's chip, a BIOS image or a catalog.

Shared by the command line and the interface. Nothing here writes to the BIOS.
"""
import datetime
import hashlib
import json
import os

from . import efivars, hii, image
from .i18n import _

CHIP = 'chip'                          # origin of a catalog read from the machine's chip
MAX_SIZE = 64 * 1024 * 1024            # beyond that, neither a chip image nor a catalog
CATALOG_FORMAT = 'bios-settings-catalog'
CATALOG_VERSION = 1


class SourceError(Exception):
    pass


def _nothing(_step):
    pass


# --- The chip ----------------------------------------------------------------

def chip_unavailable(iomem='/proc/iomem', mem='/dev/mem'):
    """Why the chip cannot be read here, or None if it can."""
    if not image.window_announced(iomem):
        return _('{iomem} does not announce the ff000000-ffffffff window of the chip').format(iomem=iomem)
    if not os.access(mem, os.R_OK):
        return _('{mem} unreadable: the tool must run as root').format(mem=mem)
    return None


def read_chip(reads=2, progress=_nothing):
    """Reads the memory window of the chip `reads` times, and refuses if the reads differ."""
    reason = chip_unavailable()
    if reason:
        raise SourceError(reason)
    contents = []
    for k in range(reads):
        progress(_('Reading the chip ({k}/{n})').format(k=k + 1, n=reads))
        contents.append(image.read_window())
    if len({hashlib.sha256(x).digest() for x in contents}) != 1:
        raise SourceError(_('{n} reads of the chip, different contents: nothing is decoded').format(n=reads))
    return contents[0]


# --- An image ----------------------------------------------------------------

def _version_in(blocks, version):
    """True if the BIOS version appears, in ASCII, in the image or its decompressed volumes.
    A hint that the image is the one of the running BIOS, not a proof."""
    if not version:
        return False
    v = version.encode('ascii', 'ignore')
    return bool(v) and any(v in b['data'] for b in blocks)


def catalog_from_image(img, origin, progress=_nothing):
    """Decodes the menus of a BIOS image. `origin`: CHIP, or the path of the file.

    The catalog records the running machine (`built_on`). For an image that comes from a
    file, it only records its BIOS version if the image carries it: otherwise the image most
    likely comes from another BIOS, and the catalog will not be valid for writing."""
    if not image.bios_hints(img)['uefi_volumes']:
        raise SourceError(_('no UEFI volume: this is not a BIOS image'))
    progress(_('Decompressing the volumes'))
    blocks = image.decompress(img)
    progress(_('Decoding the menus'))
    questions, formsets = hii.build_catalog(blocks)
    identity = efivars.machine_identity()
    cat = {'format': CATALOG_FORMAT, 'version': CATALOG_VERSION, 'image': origin,
           'image_sha256': hashlib.sha256(img).hexdigest(),
           'date': datetime.datetime.now().isoformat(timespec='seconds'),
           'built_on': identity, 'blocks': len(blocks), 'questions': questions, 'formsets': formsets}
    if origin != CHIP and identity.get('bios_version') and not _version_in(blocks, identity['bios_version']):
        cat['built_on'] = dict(identity, bios_version=None)
        cat['version_missing'] = identity['bios_version']
    return cat


# --- A catalog -------------------------------------------------------------------

def check_catalog(cat):
    """Refuses (SourceError) what is not a catalog of this tool."""
    if not isinstance(cat, dict) or not isinstance(cat.get('questions'), list):
        raise SourceError(_('this JSON is not a bios-settings catalog'))
    if 'jeux' in cat or any(isinstance(q, dict) and 'invite' in q for q in cat['questions'][:1]):
        raise SourceError(_('catalog of an earlier version (reglages-bios): build it again with '
                            '"bios-settings catalog IMAGE OUTPUT", or read the chip from the interface'))
    if 'formsets' not in cat:
        raise SourceError(_('this catalog lacks the menu tree: build it again with the catalog command'))
    for k, q in enumerate(cat['questions']):
        problem = _question_problem(q)
        if problem:
            raise SourceError(_('question no. {n} of the catalog: {problem}').format(n=k + 1, problem=problem))
    return cat


# The fields every question of a catalog must have, and their type.
_QUESTION_FIELDS = {'id': str, 'variable': str, 'guid': str, 'type': str, 'variable_size': int,
                    'offset': int, 'width': int}


def _integer(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _question_problem(q):
    """Why a question of a catalog cannot be used, or None. A catalog may have been edited by
    hand: better a refusal than a traceback, or a write computed from a wrong field."""
    if not isinstance(q, dict):
        return _('not an object')
    wrong = [c for c, kind in _QUESTION_FIELDS.items()
             if not (_integer(q.get(c)) if kind is int else isinstance(q.get(c), kind))]
    if q.get('type') == 'NUMERIC':
        wrong += [c for c in ('min', 'max', 'step') if not _integer(q.get(c))]
    if not isinstance(q.get('options', []), list) or not all(
            isinstance(o, dict) and _integer(o.get('value')) for o in q.get('options', [])):
        wrong.append('options')
    if wrong:
        return _('missing or wrong fields: {fields}').format(fields=', '.join(wrong))
    for c in ('prompt', 'help'):                 # shown everywhere: a text, possibly empty
        if not isinstance(q.get(c), str):
            q[c] = ''
    if not 1 <= q['width'] <= 8 or q['offset'] < 0:
        return _('{width} byte(s) at offset {offset}').format(width=q['width'], offset=q['offset'])
    return None


def load_catalog(path):
    try:
        with open(path, encoding='utf-8') as f:
            cat = json.load(f)
    except OSError as e:
        raise SourceError(f'{path}: {e.strerror or e}')
    except (UnicodeDecodeError, ValueError) as e:
        raise SourceError(_('unreadable JSON: {error}').format(error=e))
    return check_catalog(cat)


# --- A file ----------------------------------------------------------------------

def open_file(path, progress=_nothing):
    """A JSON catalog, or a BIOS image whose menus are decoded."""
    try:
        size = os.path.getsize(path)
        if size > MAX_SIZE:
            raise SourceError(_('{n} MiB: too big for a chip image or a catalog').format(n=size // (1024 * 1024)))
        progress(_('Reading the file'))
        with open(path, 'rb') as f:
            raw = f.read()
    except OSError as e:
        raise SourceError(f'{path}: {e.strerror or e}')
    if raw.lstrip()[:1] == b'{':
        try:
            cat = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as e:
            raise SourceError(_('unreadable JSON: {error}').format(error=e))
        check_catalog(cat)
        cat['opened_from'] = os.path.abspath(path)       # in memory only
        return cat
    return catalog_from_image(raw, os.path.abspath(path), progress)


def describe_origin(cat):
    """Where this catalog comes from, in a few words."""
    origin = cat.get('opened_from') or cat.get('image')
    if origin == CHIP:
        return _("this machine's chip")
    return os.path.basename(origin) if origin else _('catalog')


# --- Before browsing ---------------------------------------------------------------

def describe_mismatches(mismatches, where):
    """where: 'catalog', 'backup' or 'export' — where the reference values come from."""
    text = {'catalog': _('{field} {reference!r} in the catalog, {current!r} here'),
            'backup': _('{field} {reference!r} in the backup, {current!r} here'),
            'export': _('{field} {reference!r} in the export, {current!r} in the catalog')}[where]
    return ', '.join(text.format(field=c, reference=r, current=m) for c, r, m in mismatches)


def catalog_mismatch(cat, ev):
    """On the real variables, returns why the catalog is not valid for this machine (None if
    it is). The catalog records the machine on which it was built."""
    if not ev.real:
        return None
    if cat.get('version_missing'):
        return _("The image does not carry the version of the running BIOS ({version!r}): it most "
                 "likely comes from another BIOS. Read this machine's chip instead.").format(
                     version=cat['version_missing'])
    if not cat.get('built_on'):
        return _('This catalog does not say on which machine it was built: build it again on this '
                 'machine with the catalog command.')
    mismatches = efivars.identity_mismatches(cat['built_on'], efivars.machine_identity())
    if mismatches:
        return _('Catalog built on another machine or under another BIOS ({mismatches}): build it '
                 'again on this machine with the catalog command.').format(
                     mismatches=describe_mismatches(mismatches, 'catalog'))
    return None


def bios_texts(cat, ev):
    """On the real machine, puts into the menus the texts the BIOS filled at boot; returns
    the message to show. The catalog on disk does not change."""
    if not ev.real:
        return ''
    try:
        _q, formsets = hii.build_catalog([{'data': image.read_hii_database(ev)}])
    except image.ReadError as e:
        return _('BIOS texts in memory not read ({error})').format(error=e)
    n = hii.refresh_texts(cat['formsets'], formsets)
    return _('{n} line(s) of text taken from the memory of the BIOS').format(n=n)
