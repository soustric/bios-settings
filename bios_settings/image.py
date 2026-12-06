"""Reading the BIOS flash chip and decompressing its volumes.

Nothing here runs the content of the image: bytes are read and decompressed.
"""
import hashlib
import lzma
import struct
import uuid

from . import efivars
from .i18n import _

# Window where the processor maps the last 16 MiB of the chip, below 4 GiB.
WINDOW_START = 0xFF000000
WINDOW_SIZE = 16 * 1024 * 1024

# GUID_DEFINED section compressed with LZMA (EFI_LZMA_CUSTOM_DECOMPRESS_GUID).
LZMA_GUID = uuid.UUID('EE4E5898-3914-4259-9D6E-DC7BD79403CF').bytes_le
EFI_SECTION_GUID_DEFINED = 0x02


# Variable through which an AMI BIOS publishes the HII database it filled at boot:
# size (4 bytes) then physical address (4 bytes).
HIIDB = ('HiiDB', '1b838190-4625-4ead-abc9-cd5e6af18fe0')
HIIDB_MAX_SIZE = 16 * 1024 * 1024


class ReadError(Exception):
    pass


def read_hii_database(ev, mem='/dev/mem', iomem='/proc/iomem'):
    """The HII packages the BIOS left in memory, with the texts it put there at boot.
    Read only, and only within a range /proc/iomem says is reserved for the firmware:
    never in a device's memory."""
    try:
        _a, d = ev.read(*HIIDB)
    except (efivars.VariableError, OSError) as e:
        raise ReadError(_('HiiDB variable unreadable: {error}').format(error=e))
    if len(d) != 8:
        raise ReadError(_('HiiDB variable of {n} bytes, 8 expected').format(n=len(d)))
    size, address = struct.unpack('<II', d)
    if not 0 < size <= HIIDB_MAX_SIZE:
        raise ReadError(_('HII database of {n} bytes: implausible').format(n=size))
    if not _firmware_range(address, size, iomem):
        raise ReadError(_('0x{address:x} (+{size}) is not in a reserved range of {iomem}').format(
            address=address, size=size, iomem=iomem))
    try:
        return read_window(mem, address, size)
    except OSError as e:
        raise ReadError(_('reading {mem} refused: {error}').format(mem=mem, error=e))


def _firmware_range(address, size, iomem):
    """True if [address, address + size) fits in a range named Reserved or ACPI: the first
    line that holds the range, hence the top-level range."""
    try:
        with open(iomem) as f:
            lines = f.readlines()
    except OSError:
        return False
    for line in lines:
        if ' : ' not in line:
            continue
        span, name = line.strip().split(' : ', 1)
        try:
            start, end = (int(x, 16) for x in span.split('-'))
        except ValueError:
            continue
        if start <= address and address + size - 1 <= end:
            return name.startswith(('Reserved', 'ACPI'))
    return False


def window_announced(iomem='/proc/iomem'):
    """True if /proc/iomem announces the ff000000-ffffffff window."""
    try:
        with open(iomem) as f:
            return any(line.strip().startswith('ff000000-ffffffff') for line in f)
    except OSError:
        return False


def read_window(mem='/dev/mem', start=WINDOW_START, size=WINDOW_SIZE):
    """Reads the memory window of the chip. Read only."""
    with open(mem, 'rb', buffering=0) as f:
        f.seek(start)
        chunks = []
        left = size
        while left:
            chunk = f.read(min(left, 1 << 20))
            if not chunk:
                raise ReadError(_('read interrupted at 0x{at:x}').format(at=start + size - left))
            chunks.append(chunk)
            left -= len(chunk)
    return b''.join(chunks)


def read_window_checked(reads=2, **kw):
    """Reads the window several times and refuses if the reads differ."""
    contents = [read_window(**kw) for _i in range(reads)]
    hashes = {hashlib.sha256(c).hexdigest() for c in contents}
    if len(hashes) != 1:
        raise ReadError(_('{reads} reads, {n} different contents').format(reads=reads, n=len(hashes)))
    return contents[0]


def bios_hints(img):
    """A few hints that this is a UEFI image (and not FF bytes or zeros)."""
    return {
        'uefi_volumes': img.count(b'_FVH'),
        'ff_ratio': img.count(b'\xff') / max(1, len(img)),
        'amd_efs_signature': img.find(b'\xaa\x55\xaa\x55') >= 0,
    }


def lzma_sections(d):
    """Yields (position, compressed data) for each LZMA section found."""
    i = -1
    while True:
        i = d.find(LZMA_GUID, i + 1)
        if i < 0:
            return
        s = i - 4                              # header: size (3 bytes) + type (1)
        if s < 0 or d[s + 3] != EFI_SECTION_GUID_DEFINED:
            continue
        size = int.from_bytes(d[s:s + 3], 'little')
        if size == 0xFFFFFF or size < 24 or s + size > len(d):
            continue
        offset = struct.unpack_from('<H', d, i + 16)[0]
        if offset < 24 or offset >= size:
            continue
        yield s, d[s + offset:s + size]


def decompress(img):
    """Decompresses every LZMA section, recursively.

    Returns a list of blocks: the first is the image itself, the next ones the
    decompressed volumes, each with its origin (parent block, position).
    """
    blocks = [{'parent': None, 'position': None, 'data': img}]
    seen = {hashlib.sha256(img).digest()}
    to_explore = [0]
    while to_explore:
        k = to_explore.pop(0)
        for pos, comp in lzma_sections(blocks[k]['data']):
            try:
                out = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(comp)
            except lzma.LZMAError:
                continue
            h = hashlib.sha256(out).digest()
            if h in seen:
                continue
            seen.add(h)
            blocks.append({'parent': k, 'position': pos, 'data': out})
            to_explore.append(len(blocks) - 1)
    return blocks
