"""Red list of the AMI BIOS DS2501.A..002 (Dinson DS2501 board).

The settings whose writing can prevent the machine from booting or cut access to it, that
is, cut the very way back through the tool. Found by the audit of 2026-11-30, by
disassembling CbsBasePeiRN, CbsSetupDxeRN and AmdPbsSetupDxe, and checked against the
catalog of this BIOS version (offset, width, values).

The AMD_PBS_SETUP settings carry the labels of AMD's reference board: their effect on the
wiring of the DS2501 is not established. NVMe drives and the network card can sit behind
the PCIe ports of the chip.

Left out: SATA Mode = RAID (AmdSetup:0xda). The BIOS only passes it on when SATA
Controller is Enabled and Combo CBS is 0x10 or 0x12; on Auto (0x11), it has no effect.

The reasons and the ways back are written in English and translated when shown (fr.py).
"""
import collections

from . import cbs

BIOS_VERSION = cbs.BIOS_VERSION
GUID_PBS = 'a339d746-f678-49b3-9fc7-54ce0f9df226'          # AMD_PBS_SETUP
GUID_GLOBAL = '8be4df61-93ca-11d2-aa0d-00e098032b8c'       # global UEFI variables

# values: the dangerous values, or None for any change.
Entry = collections.namedtuple('Entry', 'variable guid offset width values reason recovery')

_RECOVERY_SATA = ('if the system starts from another drive (NVMe), restore over SSH; if the tool '
                  'or its backups were on the SATA drives, mount another copy first.')
_RECOVERY_USB = ('if the system starts from an NVMe drive: restore over the network (SSH); but no '
                 'local USB keyboard any more, nor a USB rescue drive.')
_RECOVERY_PCIE = ('if only the network is missing: local console (screen, USB keyboard), then '
                  'restore; if the boot NVMe drive is missing: the BIOS may fall back on another '
                  'boot device, without the tool or its backups if they were on the lost drive; '
                  'otherwise, an SPI programmer and an image of the chip kept off the machine.')
_RECOVERY_SPI = ('if the machine no longer boots: no established way back, clearing the CMOS has '
                 'no demonstrated effect on the variables; what is left is an SPI programmer and '
                 'an image of the chip kept off the machine.')
_USB_PORT = 'turns off a USB port, perhaps the one of a boot drive or of the keyboard.'
_CLOCK = ('PCIe clock management (CLKREQ#) of a slot: a device that does not handle it loses its '
          'clock; an NVMe drive or the network card may disappear.')

RED_LIST = [
    # AmdSetup, read at every boot by CbsBasePeiRN, without going through the APCB.
    Entry(cbs.NAME, cbs.GUID, 0xd9, 1, {0},                                 # SATA Controller
          'turns off the SATA controller of the chip (0000:09:00.0): the drives attached to it '
          'disappear, and everything stored on them.', _RECOVERY_SATA),
    Entry(cbs.NAME, cbs.GUID, 0xdf, 1, {0},                                 # XHCI0 controller enable
          'turns off a USB controller: a USB boot drive and any USB keyboard may disappear.',
          _RECOVERY_USB),
    Entry(cbs.NAME, cbs.GUID, 0xe0, 1, {0},                                 # XHCI1 controller enable
          'turns off a USB controller: a USB boot drive and any USB keyboard may disappear.',
          _RECOVERY_USB),
    Entry(cbs.NAME, cbs.GUID, 0x1aa, 1, None,                               # USB Port0 Disable
          'ambiguous label and no help: one of its values turns off a USB port, perhaps the one '
          'of a boot drive or of the keyboard.', _RECOVERY_USB),
] + [
    Entry(cbs.NAME, cbs.GUID, o, 1, {0}, _USB_PORT, _RECOVERY_USB)          # XHCI0/1 2.0 and 3.1 Port n
    for o in range(0x1b6, 0x1c2)
] + [
    Entry(cbs.NAME, cbs.GUID, 0x38, 1, {1},                                 # Custom Pstate0 = Custom
          'on screen, Custom also fills the voltage (Pstate0 VID, 0x39) and the frequency (0x115) '
          'from the processor; the tool writes only this choice and leaves them at 0xff and 0 MHz: '
          'effect at boot unknown.', _RECOVERY_SPI),

    # AMD_PBS_SETUP, read in PEI by AmdCpmOemInitPeim.
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x5b, 1, {1},                          # NVMe RAID mode
          'switches the NVMe drives to RAID mode: the boot drive and the others may disappear.',
          _RECOVERY_PCIE),
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x10, 1, None,                         # SSD Power Enable
          'power and width of the SSD slot ("SSD x1" turns off WWAN, LAN and WLAN): an NVMe drive '
          'or the network card may disappear.', _RECOVERY_PCIE),
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x12, 1, None,                         # DT Slot Power Enable
          'power and width of the DT slot; on screen, x2 and x4 also turn off WWAN, LAN or WLAN, '
          'which the tool does not reproduce: an NVMe drive or the network card may disappear.',
          _RECOVERY_PCIE),
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x14, 1, None,                         # LAN Power Enable
          'power of the LAN: the network card may disappear.', _RECOVERY_PCIE),
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x16, 1, {0},                          # EVAL Slot Power Enable
          'turns off the power of the EVAL slot: an NVMe drive or the network card may depend on it.',
          _RECOVERY_PCIE),
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x1c, 1, None,                         # Unused GPP Clocks Off
          'clocks of the PCIe ports the BIOS deems unused: an NVMe drive or the network card may '
          'lose theirs.', _RECOVERY_PCIE),
] + [
    Entry('AMD_PBS_SETUP', GUID_PBS, o, 1, None, _CLOCK, _RECOVERY_PCIE)    # Clock PM: CLK_REQ0 to 6
    for o in range(0x1d, 0x24)
] + [
    Entry('AMD_PBS_SETUP', GUID_PBS, 0x80, 1, None,                         # VDDIO voltage
          'the BIOS screen also writes this voltage to the CMOS, the tool only to the variable: it '
          'is unknown which one boot applies, and a wrong memory voltage can prevent booting.',
          'if the machine boots: restore; otherwise, nothing establishes that clearing the CMOS '
          'resets the variable; what is left is an SPI programmer and an image of the chip kept '
          'off the machine.'),

    # Global UEFI variable.
    Entry('Timeout', GUID_GLOBAL, 0x0, 2, {0xffff},                         # Setup Prompt Timeout
          'endless wait for a key at the BIOS prompt (BIOS help: 65535): the system no longer '
          'starts, so no network either.',
          'a key on a keyboard plugged into the machine should resume booting (assumed); then '
          'restore, or efibootmgr -t 1.'),
]


def out_of_scope(bios_version):
    """True when the red list says nothing: its offsets are only valid for DS2501.A..002."""
    return bios_version != BIOS_VERSION


def risk(q, value, bios_version):
    """The red list entry that flags writing `value` to question q of the catalog, or None.
    Only valid for a catalog built under DS2501.A..002, and for the variable of the same
    name and GUID."""
    if bios_version != BIOS_VERSION:
        return None
    for e in RED_LIST:
        if (q['variable'], q['guid'].lower()) != (e.variable, e.guid):
            continue
        if not (q['offset'] < e.offset + e.width and e.offset < q['offset'] + q['width']):
            continue
        same_field = (q['offset'], q['width']) == (e.offset, e.width)
        if e.values is None or not same_field or value in e.values:
            return e
    return None
