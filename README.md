[Version française](README.fr.md)

<h1 align="center">bios-settings</h1>

<p align="center">
  <b>Read, back up and change the settings of a UEFI BIOS from Linux — in its own menus, in your terminal.</b>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Python 3.7 or later" src="https://img.shields.io/badge/python-3.7%2B-informational">
  <img alt="Standard library only" src="https://img.shields.io/badge/dependencies-none-success">
  <img alt="Linux, UEFI" src="https://img.shields.io/badge/platform-Linux%20%C2%B7%20UEFI-lightgrey">
</p>

<p align="center">
  <img src="doc/images/browse-en.svg" width="820"
       alt="The keyboard interface open on AMD CBS, GFX Configuration. On the left, iGPU Configuration is changed to UMA_SPECIFIED and marked pending, which makes UMA Frame buffer Size appear. On the right, the sheet of the setting: current, pending and default values, a warning that the setting is copied into the APCB, the five possible choices and the variable, offset and flags.">
  <br>
  <sub>The AMD CBS menus of a Dinson DS2501 mini PC. A change is pending: nothing is written until F10, and never in read-only mode.</sub>
</p>

bios-settings reads the menus of the BIOS from its flash chip and shows them as the BIOS setup
screen would, with the current value of each setting read from the UEFI variables. It was
written for a Dinson DS2501 mini PC (Ryzen 7 5825U, AMI BIOS) whose setup screen stays black,
and it works on any UEFI machine whose settings are variables the operating system can reach.

- **The real menus of the BIOS**, decoded from the chip: prompts, help, options, default
  values, display conditions, hidden and grayed-out settings.
- **Nothing is written unless asked**: the interface opens read-only, every command is a dry
  run until `--apply`.
- **A checked backup before every write**, the variable read again just before writing and
  read back just after.
- **Python 3.7 or later, standard library only**: nothing to install, nothing downloaded.

## Quick start

```
git clone https://github.com/soustric/bios-settings.git
cd bios-settings
sudo ./bios-settings               # the keyboard interface, read-only
sudo ./bios-settings --write       # the same, where F10 may write after confirmation
./bios-settings --help             # the commands
```

Writing also needs the `chattr` command. The messages are in English, or in French when the
locale is French (`LANG=fr_FR.UTF-8`), when `BIOS_SETTINGS_LANG=fr`, or with `--lang fr`.
The files the tool writes (catalog, export, manifest of a backup) are UTF-8 whatever the
locale; on a terminal that is not, a character it cannot show is replaced by `?`.

<p align="center">
  <img src="doc/images/home-en.svg" width="700"
       alt="The home screen: the board (Dinson DS2501), the BIOS version (DS2501.A..002 of 12/12/2012, AMI), the read-only mode, and three choices: read the BIOS of this motherboard, open a file, quit.">
  <br>
  <sub>The home screen offers to read the BIOS of the motherboard (about ten seconds, nothing written) or to open a BIOS image or a catalog.</sub>
</p>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/how-it-works-en-dark.svg">
  <img src="doc/images/how-it-works-en-light.svg" width="100%"
       alt="The BIOS chip is read through /dev/mem into a BIOS image (read-chip). The image is decoded into a catalog of the menus (catalog). The catalog names the bytes of the UEFI variables that set and import change. Before any write: a checked backup, the variable read again, one write read back, nothing without --apply.">
</picture>

A BIOS setting is one byte (or a few bytes) in a **UEFI variable**, which Linux exposes under
`/sys/firmware/efi/efivars`. What is still needed is to know **which variable, which offset,
which width, which values**: the description of the BIOS menus says it (the IFR, *Internal
Forms Representation*). It sits in the BIOS image, compressed.

1. **Read the BIOS image** (`read-chip`). The processor maps the last 16 MiB of the chip just
   below 4 GiB, at addresses `ff000000` to `ffffffff`. They are read through `/dev/mem`,
   twice, and the tool refuses if the two reads differ.
2. **Decode the menus** (`catalog`): decompression of the LZMA volumes, then reading of the
   HII string and form packages. The result is a JSON catalog of every question: prompt,
   help, menu, variable, GUID, offset, width, options, default value and flags.
3. **Read and back up** (`search`, `get`, `backup`, `export`).
4. **Write** (`set`, `restore`, `import`), as a dry run until `--apply` is added.
5. **Or do it all with the keyboard** (the interface), in the BIOS menus, as in its setup
   screen.

Why not `flashrom`? On the DS2501, the BIOS closes direct access to the chip to the operating
system (`SpiAccessMacRomEn=0, SpiHostAccessRomEn=0`). The memory window, on the other hand,
stays readable. Why not UEFIExtract and IFRExtractor? They are downloaded binaries, and the
decoding needed fits in a few hundred lines that can be read.

## Usage

```
D=/var/lib/bios-settings

# 1. BIOS image and catalog of the menus (once per BIOS version, on the machine)
./bios-settings read-chip $D/bios.bin                       # --reads N: N reads (2 by default, at least 2)
./bios-settings catalog $D/bios.bin $D/catalog.json

# 2. Search and read
./bios-settings search $D/catalog.json uma -d               # -d: options, help, menu, flags
./bios-settings get $D/catalog.json "UMA Frame buffer Size"
./bios-settings get $D/catalog.json AmdSetup:0xc4

# 3. Back up (every variable, except the dump-type* crash reports)
./bios-settings backup
./bios-settings backup --catalog $D/catalog.json            # only those of the menus

# 4. Write: first as a dry run, then for real
./bios-settings set $D/catalog.json "UMA Frame buffer Size" 4G
./bios-settings set $D/catalog.json "UMA Frame buffer Size" 4G --apply

# Go back
./bios-settings restore $D/backups/<date> AmdSetup --apply

# 5. Export the settings by name, and apply them again (see below)
./bios-settings export $D/catalog.json $D/settings.json
./bios-settings export $D/catalog.json --non-default      # on screen, those that differ from the default
./bios-settings import $D/catalog.json $D/settings.json             # dry run
./bios-settings import $D/catalog.json $D/settings.json --apply

# DS2501 only: have the BIOS copy AmdSetup into the APCB (see below)
./bios-settings apcb-checksum --catalog $D/catalog.json
./bios-settings apcb-checksum --update                     # dry run
./bios-settings apcb-checksum --update --apply
```

`read-chip` and `catalog` refuse to overwrite an existing file; `catalog` also refuses an
input in which it finds no UEFI volume, which is therefore not a BIOS image.

The `--efivars FOLDER` option, placed before the command, makes the tool work on a copy of
the efivarfs folder, for tests. On a copy, the tool does not compare the identity of the
machine (see the safeguards). A folder mounted as efivarfs, in a container for example, counts
as the real variables, wherever it is.

A question is designated by its exact prompt, or by its identifier `Variable:0xoffset` when
several questions share the same name. When two variables share a name under two GUIDs, the
identifier carries the start of the GUID: `Setup-80e1202e:0x0`. A value is given by the label of the option (`4G`) or
by a number (`0x1000`).

**The backups** go to `/var/lib/bios-settings/backups`, or to the folder given by `--backups`
or by the `BIOS_SETTINGS_BACKUPS` environment variable. Each one is a dated folder: the raw
efivarfs files (attributes and data) and a `manifest.json` with the hash of each variable, the
identity of the machine and the folder the variables were read from (a trial on a copy also
lands here). On a system whose root filesystem lives in memory (unRAID, live
systems), `/var/lib` does not survive a reboot: the tool says so after each backup, and in
the F10 summary. Point `BIOS_SETTINGS_BACKUPS` at a disk.

`restore` takes the name of the variable. When the backup holds two variables of the same
name, under two GUIDs, give `NAME-GUID`, the name of its file without `.var`; the way back
that `set`, `import` and `apcb-checksum` print already does.

## Browsing with the keyboard

```
./bios-settings                                         # home: chip or file
./bios-settings browse $D/catalog.json                  # a catalog directly, read-only
./bios-settings browse $D/bios.bin --write              # or an image; F10 may write
```

The home screen shows the machine (board, BIOS version) and the mode, read-only or write.
"Open a file" browses the folders, starting from the one that holds the backups, and only
shows the images and the catalogs (`.` shows everything, `/` lets a path be typed). Leaving
the menus with `q` goes back to the home screen.

<p align="center">
  <img src="doc/images/search-en.svg" width="820"
       alt="A search for uma: three results. UMA Frame buffer Size is selected, marked c because the BIOS hides it in the current state; its sheet lists fifteen sizes in three columns, 4G current and 2G default.">
  <br>
  <sub>The search (<code>/</code>) finds a setting by its prompt, its help or its identifier, even in a menu the BIOS hides.</sub>
</p>

The menus on the left, the sheet of the selected setting on the right, in five parts:

- **the help of the BIOS**, with its line breaks;
- **Value**: current, pending, default, bounds of a number, and whether the setting can be
  changed — otherwise why not (read-only, grayed out, hidden, invisible variable);
- **Good to know**, in plain words: setting with a callback, reboot asked, copy into the
  APCB, red list and its way back, condition that cannot be evaluated;
- **Possible choices**, in columns when they are many: the chosen one filled, the current
  one and the default named, the values of the red list marked `!`;
- **Technical details**: identifier, variable and offset, type, flags, menu.

A sheet too long for the panel is read in full with `i`. The colours adapt to the terminal:
256 colours, 8, or none (bold and reverse).

| Key | Effect |
| --- | --- |
| ↑ ↓ (or j k), Page ↑ ↓, Home, End | move |
| Enter, → | open a menu, or choose the value of a setting |
| Esc, ←, Backspace | back to the previous menu |
| / | search a setting by its prompt, its help or its identifier |
| i | read the whole sheet of the selected setting |
| ?, F1 | every key |
| c | also show the settings the BIOS hides (marked `c`) |
| u | undo the pending change of the selected setting |
| F10 or s | sum up the changes, and write them with `--write` |
| q | back to the home screen, or quit (confirmation if changes are pending) |

**Nothing is written while browsing.** A changed setting is marked `●` and stays pending.
F10 shows the summary, before and after; in write mode, it asks for confirmation (`y`, or the
word `risk` for the red list), then checks each variable to write: content unchanged since it
was opened, NV and RT attributes; and the variables that the display conditions of the changes
read, unchanged too. A single one at fault, and nothing is written, not even the backup; if
one changed, the values are read again, and the changes the new state refuses (grayed out,
for instance) are dropped, so that the next F10 starts from them. Then it backs up every
readable variable of the catalog, writes each variable once and reads it back. If
a write fails anyway along the way, it says which variables are written, drops their changes
from the pending ones, reads everything again and recalls where the backup is.

<p align="center">
  <img src="doc/images/summary-en.svg" width="820"
       alt="The F10 summary in read-only mode: iGPU Configuration, UMA_GAME_OPTIMIZED to UMA_SPECIFIED, AmdSetup:0xc1. Started read-only: run again with --write to write.">
  <br>
  <sub>F10 sums up the changes, before and after. Started read-only, the interface says how to write instead of writing.</sub>
</p>

**As in the BIOS, a grayed-out setting cannot be changed**, nor a read-only setting, nor a
hidden setting, except when the `c` key shows the hidden settings. An element the BIOS
disables (`DISABLE_IF`) is hidden and never changeable. A setting whose variable cannot be
changed from the operating system (without NV or without RT) is refused too, before anything
is put on hold. A condition the tool cannot evaluate (marked `?`) blocks nothing. Only the
conditions of the setting itself count, not those of the link that leads to its menu: through
the search (`/`), a setting of a hidden menu stays changeable without the `c` key.

**Display conditions are evaluated with the pending values**: choosing `UMA_AUTO` in "iGPU
Configuration" makes "UMA Frame buffer Size" disappear, as in the BIOS. When a condition
depends on a variable the system does not see (on the DS2501, `Setup`), the tool cannot
decide: the setting stays shown, marked `?`.

<details>
<summary><b>Texts the BIOS only fills at boot</b></summary>

The text lines the BIOS only fills at boot (version and date of the BIOS, installed memory,
TPM…) are `N/A` or empty in the image of the chip. On the machine, the interface takes them
from the menu database the BIOS leaves in memory: the `HiiDB` variable of AMI BIOSes gives its
address and size, and the tool only reads it, read-only, if `/proc/iomem` places it in a range
reserved for the firmware. The message at the bottom says how many lines were taken, or why
none. The catalog on disk does not change. The lines the BIOS only fills when their screen
opens stay as they are, shown as "(at boot)", as well as the menus absent from this database
or present several times (one network card per port).

</details>

## Export and import

`backup` keeps raw bytes: a way back, but nothing readable. `export` writes the settings
**by name**, in a JSON file with one setting per line, so that a `diff` between two exports
reads at a glance:

```
{"id": "AmdSetup:0xc1", "prompt": "iGPU Configuration", "value": "UMA_GAME_OPTIMIZED", "default": "UMA_SPECIFIED", "menu": "AMD CBS > GFX Configuration", ...}
```

The header carries the identity of the machine (board, product, BIOS version). A value is
written as the label of its option, or as a number when the label is missing or ambiguous. To
change a setting by hand, change its `value`. `-` instead of the file: the standard output for
`export`, the standard input for `import`. The variables invisible to the operating system are
not exported; the tool says how many, and names those it does not read for another reason.

`import` only changes the settings that differ from the current state, as a dry run until
`--apply` is added, with the safeguards of `set` (red list and `--accept-risk`, callbacks,
copy into the APCB) and a single backup before writing. It is **all or nothing**: a setting
missing from the catalog, with another prompt, with a value not allowed, read-only or grayed
out, and nothing is written. **The BIOS version is enforced**: the export must come from the
machine and the BIOS of the catalog (board, product, version), otherwise it is refused; its
offsets would no longer be valid. Display conditions are evaluated with the pending values,
whatever the order of the file; a hidden setting is accepted, as by `set`.

Uses: keeping the state of the BIOS in a repository and comparing it from one time to the
next; applying it again after a *clear CMOS* or a reset to the defaults. After a BIOS update,
the export of the old version is refused: it then serves as a list to redo by hand.

## Safety

> [!WARNING]
> A value the hardware does not support can keep the machine from booting, even if it is in
> the menu, and the *clear CMOS* is not guaranteed to reset the UEFI variables. Try a write on
> a copy of efivarfs first (`--efivars`), keep an image of the chip off the machine, and read
> the risks below.

Every write goes through the same steps, whether it comes from `set`, `import`, `restore`,
`apcb-checksum` or F10:

1. **a dry run by default**: without `--apply` (or F10 in an interface started with
   `--write`), nothing is written;
2. **checks** of the value (an option the BIOS offers, within the bounds), of the setting
   (not read-only, not grayed out), of the variable (expected size, changeable from the
   operating system) and of the machine (the catalog, or the backup, must come from this
   machine and this BIOS);
3. **a lock**, so that a single writer works on the variables at a time;
4. **the variable read again**: if it changed since it was read, or one that the display
   conditions of the change read, nothing is written, not even the backup;
5. **a backup**, forced to disk and read back, which must hold the variable as it was read:
   every readable variable of the catalog, or the variable concerned for `restore` and
   `apcb-checksum`;
6. **the variable read again right before writing**, then **a single write**, with the original attributes, **then read back**: only the bytes of the
   setting may have changed.

<details>
<summary><b>All the safeguards of writing</b></summary>

- **Dry run by default**: without `--apply`, nothing is written; the tool shows the old and
  the new value, bytes included.
- **Only the values the BIOS offers** are accepted: an option of the list, or a number within
  the bounds of a numeric field. Field by field: what the callbacks of the BIOS would change
  along with it is not reproduced (see the risks).
- **A read-only setting is not written**: `set`, `import` and the interface refuse a question
  the BIOS declares read-only (`READ_ONLY` flag).
- **A red list for the DS2501** (`bios_settings/ds2501.py`): the settings whose writing can
  prevent booting or cut access to the machine. SATA controller turned off; USB controllers
  (XHCI0, XHCI1) and USB ports turned off, and "USB Port0 Disable"; in `AMD_PBS_SETUP`, RAID
  mode of the NVMe drives, power of the SSD, DT, LAN and EVAL slots, clocks of the PCIe ports
  ("Unused GPP Clocks Off", `CLK_REQ0` to `CLK_REQ6`) and VDDIO voltage; "Custom Pstate0" on
  Custom; `Timeout` at 65535, the endless wait. Each entry gives the reason and the way back
  that remains. `set` and `import` show them, as a dry run as when writing, and do not write
  without `--accept-risk`. F10, in the interface, marks these changes with a `!`, gives reason
  and way back, and asks to type `risk` instead of `y`. After writing, `set` and F10 warn that
  restoring the backup assumes that the machine boots and stays reachable, and give the other
  way back. The list only applies to a catalog built under `DS2501.A..002`, and to the
  variable of the same name and GUID. Under another BIOS, `set` and F10 warn that it no longer
  flags anything.
- **Failures are told, not as a Python traceback**: a failing `chattr`, a write the system
  refuses, a truncated backup or an unreadable manifest give an `Error:` line and a non-zero
  exit code. If `chattr +i` fails after the write, the message says the variable is written
  and read back. Backups are forced to disk (`fsync`) before any write to the BIOS.
- **A warning for the settings with a callback** (`CALLBACK` flag): the dry run and the
  success message of `set`, and the F10 summary, recall that the BIOS screen would run driver
  code, which may change other settings, and that the tool writes only this one. It is not a
  refusal.
- **`apcb-checksum --update --apply` refuses if fields never tried differ from the default**
  (tried: `0xc1`, `0xc4`), except those accepted one by one with `--accept` (see below).
- **The catalog must come from this machine**: on the real variables, `set`, `import`,
  `export` and `browse --write` compare the board, the product and the BIOS version recorded
  when the catalog was built (`built_on`) with those of the running machine, and refuse at
  the slightest difference, or if the catalog does not carry them; browsing read-only only
  warns. A catalog built under another BIOS version is therefore refused. The check bears on
  the machine where the catalog was built; for the decoded image, the tool only has a hint: an
  image that comes from a file must contain, in clear, the version of the running BIOS (on the
  DS2501, `DS2501.A..002` appears there once). Otherwise `catalog` warns, and the catalog, like
  the image opened from the home screen, only serves to read. The hint proves nothing for a
  short or common version: the safest remains to read the chip of the machine, from the home
  screen or with `read-chip`.
- **A catalog or a backup edited by hand is checked before use**: format and version of the
  catalog, fields of its questions, menus and display conditions; a variable name, a GUID or
  a backup file that would lead out of the efivarfs folder or out of the backup is refused.
  Decompressing an image stops beyond 256 volumes or 256 MiB (the DS2501 gives 15 blocks,
  25 MiB), and `catalog` refuses an image of more than 64 MiB.
- **Two changes on the same bytes are refused.** When two questions describe the same bytes of a
  variable with two widths, the second change is refused until the first is undone: written
  together, one would undo part of the other.
- **The variable must have the size the catalog expects.**
- **It must be changeable from the operating system** (NV and RT attributes).
- **`restore` refuses a backup of another machine**: on the real variables, the identity
  recorded in its manifest (board, product, BIOS version) must be the one of the running
  machine. Backups taken by the former French version of the tool (`reglages-bios`,
  `manifeste.json` manifest) can still be restored.
- **`restore` refuses, on the real variables, the backup of a copy**: a trial with `--efivars`
  leaves its backup in the same folder as the others, with the identity of the running machine.
  Since 0.3.6 the manifest records where the variables were read; a backup taken before does
  not say, and is accepted.
- **Automatic backup** before writing: every readable variable of the catalog for `set`,
  `import` and the interface, the variable concerned for `restore` and `apcb-checksum`; no
  backup, no write.
- **Right before writing, the tool reads the variable again**: if it changed since the read
  from which it computed its write, it writes nothing.
- **A single write**, with the original attributes, then **read back**: the tool checks that
  only the bytes of the setting changed, and exits with an error otherwise.
- **The immutable attribute is left as found**: the kernel puts it on most variables; the tool
  lifts it for the write and sets it back. A variable that did not carry it (`Timeout`,
  `BootOrder`) is written without `chattr`, and stays without.
- **One writer at a time**: every command run with `--apply`, and F10 in the interface, take
  a lock (`/run/lock/bios-settings-efivars.lock`; for a copy given with `--efivars`, inside
  the copy) before the backup. If it is already held — the interface in another terminal, a
  script —, the tool refuses without waiting and writes nothing, not even the backup.

</details>

<details>
<summary><b>What the tool does not know, and the risks</b></summary>

- **The BIOS may ignore a value written.** On the DS2501, `AmdSetup` already held 16G for the
  memory reserved for the graphics, while the system only saw 2 GiB: this setting goes through
  the APCB, and even copied, the forced size is dropped there (see below and
  `doc/ds2501.md`). After a write, check the real effect at reboot, not only the variable.
- **A value the hardware does not support may prevent booting**, even if it is in the menu.
  The way out is then the *clear CMOS* of the motherboard — nothing guarantees that it also
  resets the UEFI variables.
- **The callbacks of the BIOS are not reproduced.** In the BIOS screen, changing a setting
  marked `CALLBACK` runs driver code, which may change others. On the DS2501: "DT Slot Power
  Enable" on x4 also turns off LAN, WLAN and WWAN; "SATA Controller" on Auto sets "SATA Mode"
  back to AHCI; "Custom Pstate0" on Custom fills the voltage and the frequency. The tool
  writes only the setting asked, and may thus produce a combination the screen would not: it
  warns, without refusing, and the red list covers the known dangerous cases.
- **A catalog built before the flags were recorded does not have them.** The tool says so
  (`search -d`, interface, `set`, F10); it can then neither refuse a read-only setting nor
  warn of a callback. Build it again with the `catalog` command.
- **The red list is neither complete nor proven.** Its entries come from the code and the
  menus of the BIOS; their effect was not tried. The `AMD_PBS_SETUP` settings carry the labels
  of AMD's reference board, and their effect on the DS2501 is not established: the list keeps
  them because NVMe drives and the network card can sit behind these PCIe ports. It does not
  cover the fields copied into the APCB, which the allow list of `apcb-checksum` guards.
- **Display conditions are only evaluated by the interface, `set` and `import`**, and only for
  the common operations (comparisons, AND, OR, NOT). `search` and `get` also list settings the
  BIOS hides or grays out in the current state; `set` accepts a hidden one, named on purpose,
  not a grayed one. The same holds for an option the BIOS hides in the current state: the
  interface only offers it when hidden settings are shown (the `c` key), `set` and `import`
  accept it without a warning.
- **Only LZMA compression is supported.** A BIOS compressed otherwise (Tiano, LZMA with an x86
  filter) will give an incomplete catalog.
- **The prompts come from a matching** between string packages and form packages, which the
  image does not always declare. The tool takes the string package of the same list of HII
  packages; failing that, the one of the same PE image; failing that, the nearest in bytes.
  When the list or the image holds several, it takes the one that finds the most strings
  cited. The catalog records for each question how the package was chosen
  (`source.strings_choice`: `same-hii-list`, `same-pe-image` or `nearest`) and the proportion
  of strings found (`source.strings_coverage`). A proportion of 1 proves nothing: a big
  package of another module may cover everything (on the DS2501, the RAID questions once
  carried, with a coverage of 1, the prompts of AMD Overclocking), and the right package loses
  points on the strings the driver fills at run time. These strings stay empty in the catalog:
  a question without a prompt shows up in the interface under its identifier. What remain
  suppositions: `nearest`, and the choice between several packages of the same image. Always
  check the help and the options of a question before writing to it.
- **Some variables are invisible to the operating system** (without the RT attribute): the
  catalog describes them, but they can be neither read nor written. On the DS2501, this is the
  case of the main `Setup` variable.
- **Settings stored bit by bit are left out.** EDK2 can pack several settings into one byte
  (a structure with bit fields): the tool reads and writes whole bytes, so a write would change
  the neighbouring settings. The catalog command counts them; the interface shows them as text,
  "bit field: not handled". The DS2501 has none.
- **A default computed by an expression is not shown.** The BIOS computes it when it loads its
  defaults (on the DS2501, three settings of the Intel network card take the value of another
  question); the tool does not reproduce that.
- **A catalog built before 0.3.4** keeps the old identifiers of the two `Setup` variables, and
  may hold settings stored bit by bit: build it again with the `catalog` command.

</details>

## The AMD CBS checksum (DS2501)

On AMD boards, some settings — among them the memory reserved for the graphics — are not read
from the `AmdSetup` variable but from the **APCB**, a block stored on the chip that the AMD
security processor reads. The DS2501 BIOS copies it from the variable when the settings are
saved in its screen, or at boot when the checksum stored at offset 8 of the variable differs
from the one of the APCB. Writing a setting without changing the checksum copies nothing: the
setting stays without effect.

`apcb-checksum` computes this checksum again (`bios_settings/cbs.py`) and lists the copied
settings that differ from the default. With `--update --apply`, it stores the computed
checksum: at the next boot, **the BIOS writes the APCB again on the chip**, and the security
processor reads it at the boot after. On the DS2501, it applies the mode of the video memory
but drops the forced size: UMA_GAME_OPTIMIZED gives 4 GiB there, UMA_SPECIFIED stayed at
2 GiB. The mechanism, what is verified about it and what is not: `doc/ds2501.md`.

<details>
<summary><b>The command in detail</b></summary>

What the security processor applies remains to be checked setting by setting: on the DS2501,
UMA_SPECIFIED stayed at 2 GiB with 16G as with 4G, the two sizes tried. The command refuses
any other BIOS than `DS2501.A..002` and any variable whose structure is not the expected one.

With `--apply`, the command refuses to store the checksum if fields other than those already
tried on the machine, the mode and the size of the video memory (`0xc1`, `0xc4`), differ from
the default, unless they are accepted one by one (`--accept 0x4b,0x52`, in hexadecimal with
`0x`): the BIOS would copy them into the APCB, which the security processor reads before it,
and a wrong setting can prevent booting. It lists the fields that differ from the default,
marks those never tried, and names them if given `--catalog`; without it, it says it only
designates them by their offset. `--accept` refuses an offset that is not one of the copied
fields.

"Up to date" only says that the variable is consistent with its checksum: the tool does not
read the APCB, and therefore does not know whether it holds these settings. The backup that
`apcb-checksum --update --apply` takes already holds the new settings: restoring it only
undoes the checksum, and only before the reboot. To go back on the settings themselves,
restore the backup that `set` or F10 took before changing them.

For a setting copied into the APCB, `set`, `import` and the interface say so: it has no
effect until `apcb-checksum --update --apply`.

</details>

## Tests

```
python3 -m unittest discover -s tests
```

They build their own images, HII packages and efivarfs folder: they touch neither the chip
nor the real variables. A test checks that every message has its French translation.

The screenshots come from `doc/screenshots.py`, which drives the interface read-only in tmux
and turns each screen into an SVG (`python3 doc/screenshots.py CATALOG`, with the catalog of
the DS2501); the diagram comes from `doc/diagram.py`.

## Contributing a translation

The messages are written in English in the code, wrapped in `_()`; the French translations are
in `bios_settings/fr.py`, keyed by the English text. See `AGENTS.md`.

## License

MIT, see `LICENSE`.
