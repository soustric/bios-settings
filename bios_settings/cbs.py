"""Checksum of the AMD CBS settings that the BIOS copies into the APCB.

Specific to the AMI BIOS DS2501.A..002 (Dinson DS2501 board, Ryzen 7 5825U), from the
decompiled code of its CbsSetupDxeRN module. See doc/ds2501.md.

The AMD security processor reads some settings (among them the size of the video memory)
from the APCB, a block stored on the chip, and not from the AmdSetup variable. The
CbsSetupDxeRN module copies the variable into the APCB in two cases: when settings are saved
in the BIOS screen, and at every boot if the checksum stored in the variable (4 bytes at
offset 8) differs from the one stored in the APCB (token 0xb331378e). Changing a setting
without changing the checksum therefore copies nothing.

The checksum is a hand-made 32-bit MurmurHash3: each field, whatever its width, counts as a
32-bit word; 130 fields, then a constant, 131 words. Verified: applied to the BIOS default
values, it gives 0x0ba08eea, the value the BIOS writes itself with its defaults.
"""
from .i18n import _

NAME, GUID = 'AmdSetup', '3a997502-647a-4c82-998e-52ef9486a247'
BIOS_VERSION = 'DS2501.A..002'
SIZE = 0x5a8                   # 1,448 bytes
HEADER = 0x8325d204            # first word: identifier of the CBS structure
USEFUL_SIZE = 0x1da            # second word
CHECKSUM_OFFSET = 8
DEFAULTS_CHECKSUM = 0x0ba08eea
RECOVERY = 0x56434552          # "RECV": a reserved value, the BIOS replaces it

SEED = 0xacb55eed
FINAL_WORD = 0x52b7af57        # 131st word: HEADER, already mixed (_mix) by the compiler
WORD_COUNT = 131

# (offset, width) in the order of the computation, read in FUN_00004748.
FIELDS = [
    (0x023, 1), (0x027, 1), (0x029, 4), (0x033, 1), (0x034, 1), (0x043, 1), (0x0fd, 1),
    (0x0fc, 1), (0x042, 1), (0x044, 1), (0x045, 1), (0x0fa, 1), (0x04a, 1), (0x04b, 1),
    (0x04c, 1), (0x04d, 1), (0x04e, 1), (0x04f, 1), (0x050, 1), (0x051, 1), (0x052, 1),
    (0x053, 1), (0x054, 1), (0x055, 1), (0x056, 1), (0x057, 1), (0x058, 1), (0x059, 1),
    (0x05a, 1), (0x05b, 1), (0x05c, 2), (0x05e, 1), (0x05f, 1), (0x060, 1), (0x061, 1),
    (0x062, 1), (0x063, 2), (0x065, 1), (0x066, 2), (0x068, 1), (0x069, 2), (0x06b, 1),
    (0x06c, 1), (0x06d, 1), (0x06e, 1), (0x06f, 1), (0x070, 1), (0x071, 1), (0x072, 1),
    (0x073, 1), (0x074, 1), (0x075, 1), (0x076, 1), (0x077, 1), (0x078, 1), (0x13f, 1),
    (0x079, 1), (0x1c7, 1), (0x1c4, 1), (0x1c5, 1), (0x1c6, 1), (0x07a, 1), (0x07b, 1),
    (0x07c, 1), (0x07d, 1), (0x07e, 1), (0x07f, 1), (0x080, 1), (0x081, 1), (0x082, 1),
    (0x083, 1), (0x084, 1), (0x085, 1), (0x086, 1), (0x087, 1), (0x088, 1), (0x089, 1),
    (0x08a, 1), (0x08b, 1), (0x08c, 1), (0x08d, 1), (0x08e, 1), (0x08f, 1), (0x090, 1),
    (0x091, 1), (0x092, 1), (0x093, 1), (0x094, 1), (0x095, 1), (0x096, 1), (0x097, 1),
    (0x098, 1), (0x099, 1), (0x09a, 1), (0x137, 1), (0x138, 1), (0x09b, 1), (0x09c, 1),
    (0x09d, 1), (0x09e, 1), (0x09f, 1), (0x0a0, 1), (0x0a1, 1), (0x0a2, 1), (0x0a3, 4),
    (0x0a7, 4), (0x0ab, 1), (0x0ac, 1), (0x0ad, 1), (0x0ae, 4), (0x0b2, 4), (0x0b6, 1),
    (0x0b7, 1), (0x0b8, 1), (0x0b9, 1), (0x0ba, 1), (0x0bb, 1), (0x0bc, 1), (0x0bd, 1),
    (0x0c1, 1), (0x0c4, 4), (0x13d, 1), (0x112, 1), (0x113, 1), (0x114, 1), (0x0ee, 1),
    (0x1d9, 1), (0x143, 1), (0x14c, 1), (0x1a8, 1),
]

# The only fields whose copy was tried on the machine, on 2026-11-30: the mode and the size of
# the video memory. apcb-checksum --update --apply refuses to copy others that differ from the
# default, unless they are accepted one by one (--accept).
TRIED = (0xc1, 0xc4)

_M = 0xffffffff


def _rotl(x, n):
    return ((x << n) | (x >> (32 - n))) & _M


def _mix(k):
    return (_rotl((k * 0xcc9e2d51) & _M, 15) * 0x1b873593) & _M


def checksum(data):
    """Checksum of the fields copied into the APCB; data without the 4 attribute bytes."""
    if len(data) < USEFUL_SIZE:
        raise ValueError(_('{n} bytes: too short').format(n=len(data)))
    h = SEED
    for offset, width in FIELDS:
        h ^= _mix(int.from_bytes(data[offset:offset + width], 'little'))
        h = (_rotl(h, 13) * 5 + 0xe6546b64) & _M
    h ^= FINAL_WORD
    h = (_rotl(h, 13) * 5 + 0xe6546b64) & _M
    h ^= WORD_COUNT
    h ^= h >> 16
    h = (h * 0x85ebca6b) & _M
    h ^= h >> 13
    h = (h * 0xc2b2ae35) & _M
    h ^= h >> 16
    return RECOVERY + 1 if h == RECOVERY else h


def copied_to_apcb(q, bios_version):
    """True if question q of the catalog covers one of the fields that the DS2501.A..002 BIOS
    copies into the APCB: writing it alone has no effect (see doc/ds2501.md)."""
    if bios_version != BIOS_VERSION or q['variable'] != NAME or q['guid'].lower() != GUID:
        return False
    o, n = q['offset'], q['width']
    return any(d < o + n and o < d + w for d, w in FIELDS)


def stored_checksum(data):
    return int.from_bytes(data[CHECKSUM_OFFSET:CHECKSUM_OFFSET + 4], 'little')


def check_structure(data):
    """Returns the reasons to refuse this variable (empty if it fits)."""
    reasons = []
    if len(data) != SIZE:
        reasons.append(_('{n} bytes instead of {size}').format(n=len(data), size=SIZE))
    else:
        if int.from_bytes(data[0:4], 'little') != HEADER:
            reasons.append(_('unexpected structure identifier'))
        if int.from_bytes(data[4:8], 'little') != USEFUL_SIZE:
            reasons.append(_('unexpected useful size'))
    return reasons


def with_checksum(data):
    """A copy of the data whose stored checksum is computed again."""
    after = bytearray(data)
    after[CHECKSUM_OFFSET:CHECKSUM_OFFSET + 4] = checksum(data).to_bytes(4, 'little')
    return bytes(after)


# Default values of these fields, read in the code of the BIOS (CbsBasePeiRN, the function
# that fills the structure when the variable is missing).
DEFAULTS = {
    0x023: 0x01, 0x027: 0x03, 0x029: 0x00000001, 0x033: 0x03, 0x034: 0xff, 0x043: 0x03,
    0x0fd: 0x03, 0x0fc: 0xff, 0x042: 0x03, 0x044: 0x07, 0x045: 0x07, 0x0fa: 0x03,
    0x04a: 0xff, 0x04b: 0xff, 0x04c: 0xff, 0x04d: 0xff, 0x04e: 0xff, 0x04f: 0xff,
    0x050: 0xff, 0x051: 0x00, 0x052: 0x39, 0x053: 0xff, 0x054: 0xff, 0x055: 0x00,
    0x056: 0x1a, 0x057: 0xff, 0x058: 0xff, 0x059: 0x00, 0x05a: 0x12, 0x05b: 0x00,
    0x05c: 0x0000, 0x05e: 0x00, 0x05f: 0x03, 0x060: 0x00, 0x061: 0x03, 0x062: 0x00,
    0x063: 0x0138, 0x065: 0x00, 0x066: 0x00c0, 0x068: 0x00, 0x069: 0x0084, 0x06b: 0xff,
    0x06c: 0xff, 0x06d: 0xff, 0x06e: 0xff, 0x06f: 0xff, 0x070: 0xff, 0x071: 0xff,
    0x072: 0xff, 0x073: 0xff, 0x074: 0xff, 0x075: 0xff, 0x076: 0xff, 0x077: 0xff,
    0x078: 0xff, 0x13f: 0x00, 0x079: 0xff, 0x1c7: 0xff, 0x1c4: 0x01, 0x1c5: 0x01,
    0x1c6: 0xff, 0x07a: 0xff, 0x07b: 0x00, 0x07c: 0x00, 0x07d: 0x00, 0x07e: 0xff,
    0x07f: 0xff, 0x080: 0xff, 0x081: 0xff, 0x082: 0xff, 0x083: 0xff, 0x084: 0xff,
    0x085: 0xff, 0x086: 0xff, 0x087: 0xff, 0x088: 0x00, 0x089: 0x00, 0x08a: 0x00,
    0x08b: 0x08, 0x08c: 0x00, 0x08d: 0x00, 0x08e: 0x08, 0x08f: 0x01, 0x090: 0xff,
    0x091: 0xff, 0x092: 0x00, 0x093: 0xff, 0x094: 0xff, 0x095: 0xff, 0x096: 0xff,
    0x097: 0xff, 0x098: 0xff, 0x099: 0xff, 0x09a: 0x01, 0x137: 0xff, 0x138: 0xff,
    0x09b: 0x00, 0x09c: 0x01, 0x09d: 0xff, 0x09e: 0xff, 0x09f: 0x00, 0x0a0: 0x06,
    0x0a1: 0x01, 0x0a2: 0x00, 0x0a3: 0x00000000, 0x0a7: 0x00000000, 0x0ab: 0x00,
    0x0ac: 0x00, 0x0ad: 0x00, 0x0ae: 0x00000000, 0x0b2: 0x00000000, 0x0b6: 0x00,
    0x0b7: 0x00, 0x0b8: 0x03, 0x0b9: 0x00, 0x0ba: 0x04, 0x0bb: 0x01, 0x0bc: 0x02,
    0x0bd: 0x01, 0x0c1: 0x01, 0x0c4: 0x00000800, 0x13d: 0x0f, 0x112: 0xff, 0x113: 0x00,
    0x114: 0xff, 0x0ee: 0x0f, 0x1d9: 0xff, 0x143: 0x02, 0x14c: 0xff, 0x1a8: 0xff,
}


def default_data():
    """A structure where only the fields copied into the APCB hold a value (the defaults)."""
    d = bytearray(SIZE)
    d[0:4] = HEADER.to_bytes(4, 'little')
    d[4:8] = USEFUL_SIZE.to_bytes(4, 'little')
    for offset, width in FIELDS:
        d[offset:offset + width] = DEFAULTS[offset].to_bytes(width, 'little')
    return bytes(d)


def pattern_data():
    """Bytes that owe nothing to FIELDS nor to DEFAULTS: every field holds a different value."""
    return bytes((7 * i + 3) & 0xFF for i in range(SIZE))


# Computed by this module on 2026-12-08. default_data() is built from FIELDS, so the checksum of
# the defaults stays right whatever the offsets of FIELDS: this second value catches a change
# of an offset, a width or the order. It locks the computation; it does not prove it against
# the BIOS (see doc/ds2501.md for what does).
PATTERN_CHECKSUM = 0xca85c364


def self_test():
    """True if the computation gives the two known values."""
    return checksum(default_data()) == DEFAULTS_CHECKSUM and checksum(pattern_data()) == PATTERN_CHECKSUM


def differences_from_defaults(data):
    """[(offset, width, default, current)] of the copied fields that differ from the default."""
    res = []
    for offset, width in FIELDS:
        v = int.from_bytes(data[offset:offset + width], 'little')
        if v != DEFAULTS[offset]:
            res.append((offset, width, DEFAULTS[offset], v))
    return res
