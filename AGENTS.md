# bios-settings — instructions for an agent

`README.md` says what the tool does and how to use it. This file says how to work on it.

## The repository

- `bios-settings` — the entry point, run as is (`./bios-settings`).
- `bios_settings/` — the package, standard library only:
  - `hii.py` decodes the BIOS menus (HII strings and IFR forms);
  - `image.py` reads the chip window and decompresses its volumes;
  - `efivars.py` reads, backs up and writes the UEFI variables, under a lock;
  - `session.py` holds the values read and the pending changes, and applies them;
  - `sources.py` loads a catalog from the chip, an image or a file;
  - `exports.py` exports the settings by name and prepares their import;
  - `cbs.py` and `ds2501.py` are specific to the AMI BIOS DS2501.A..002 (APCB checksum,
    red list);
  - `cli.py` is the command line, `tui.py` the keyboard interface;
  - `i18n.py` chooses the language, `fr.py` holds the French translations.
- `tests/test_bios_settings.py` — the tests. They build their own images, HII packages
  and efivarfs folder, and never touch the chip or the real variables.
- `doc/ds2501.md` — what was established on the DS2501, and how.
- `doc/images/` — the pictures of the README: screenshots made by `doc/screenshots.py` (the
  interface driven read-only in tmux, each screen turned into an SVG) and the diagram drawn by
  `doc/diagram.py`. When a screen or a message they show changes, make them again.

## The rules

- **English** for identifiers, comments, docstrings, commit messages and documentation.
- **Every message shown to the user goes through `_()`**, with `str.format` placeholders
  (`_('{n} settings').format(n=n)`), never an f-string inside `_()`. Add its French
  translation to `fr.py` in the same commit: a test fails otherwise, and also when a
  translation is left over or its placeholders differ.
- `README.fr.md` is the French version of `README.md`: when `README.md` changes, update
  `README.fr.md` in the same commit.
- A commit says what it does, in the imperative: "Export the settings by name".
- A comment says why, not what the line does.
- A text file the tool reads or writes is opened with `encoding='utf-8'`: the encoding of the
  locale is not UTF-8 everywhere, and BIOS texts hold more than ASCII.
- Work on a branch; `main` is written only with the maintainer's agreement. The clone may
  be shared between several agents and may have been left on `main`: before the first
  commit, check `git branch --show-current`.
- Run `python3 -m unittest discover -s tests` before proposing a merge, and say what it
  returns.
- **Versions**: `__version__` in `bios_settings/__init__.py` is the only place. One bump
  per batch merged into `main`, not one per branch: the middle number for a notable change
  (a new command, a change of behaviour or of format), the last one otherwise. A branch
  that only touches the documentation or the tests does not bump.

## What must not change without discussion

- **Nothing is written without `--apply`** (or F10 in an interface started with
  `--write`), and never without a backup taken just before and checked.
- **The variable is read again right before writing**, and the write is refused if it
  changed; one write per variable, read back, only the expected bytes changed.
- **Two pending changes never share bytes**: the second is refused.
- **The immutable attribute is left as found**: lifted and set back only on a variable that
  carried it.
- **A backup says where its variables were read**, and `restore` refuses on the real
  variables the backup of a copy.
- **The write lock** is taken before the backup, and a refusal leaves nothing behind.
- **The catalog must come from the running machine** to write (`built_on`), and an import
  from the same BIOS version.
- **The red list and the allow list of `apcb-checksum` only grow**: removing an entry
  needs a reason established on the machine.
- `/dev/mem` is only ever read: the chip window, and the HII database only within a range
  `/proc/iomem` marks as reserved for the firmware.
- No dependency beyond the standard library.

## Trying it on a real machine

Read-only is safe: `read-chip`, `catalog`, `search`, `get`, `export`, the interface
without `--write`, and every command without `--apply`. **Never run a command with
`--apply`, nor F10 with `--write`, on the real variables without the maintainer's
agreement**: a wrong value can keep the machine from booting. To try a write, use a copy
of efivarfs with `--efivars`.
