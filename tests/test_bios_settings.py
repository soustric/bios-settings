"""Tests on built data: they need neither the BIOS nor efivarfs.

    python3 -m unittest discover -s tests
"""
import ast
import hashlib
import io
import json
import lzma
import os
import string
import struct
import sys
import tempfile
import unittest
import uuid
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from bios_settings import cbs, cli, ds2501, efivars, exports, fr, hii, i18n, image, session, sources  # noqa: E402

GUID_VAR = uuid.UUID('3a997502-647a-4c82-998e-52ef9486a247')
i18n.choose('en')


def string_package(texts):
    blocks = b''.join(b'\x14' + t.encode('utf-16-le') + b'\x00\x00' for t in texts) + b'\x00'
    lang = b'en-US\x00'
    header_size = 0x2E + len(lang)
    body = struct.pack('<II', header_size, header_size) + b'\x00' * 32 + struct.pack('<H', 0) + lang
    total = 4 + len(body) + len(blocks)
    return total.to_bytes(3, 'little') + bytes([hii.STRINGS_PACKAGE]) + body + blocks


def op(code, body, scope=False):
    return bytes([code, (len(body) + 2) | (0x80 if scope else 0)]) + body


def form_package(variable_size=16, uma_flags=0):
    """A form set "Formset": form 1 (root) with a subtitle and a reference to form 2 "GFX
    Configuration", which holds "iGPU Configuration" (offset 1, question 0x20) and "UMA Frame
    buffer Size" (offset 4), suppressed if iGPU != 1 — with the scope on the first operation
    of the expression, as AMI does. uma_flags: the question flags byte of "UMA Frame buffer
    Size"."""
    ops = op(hii.OP_FORM_SET, uuid.uuid4().bytes_le + struct.pack('<HHB', 1, 0, 0), True)
    ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, variable_size) + b'AmdSetup\x00')
    ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
    ops += op(hii.OP_SUBTITLE, struct.pack('<HHB', 9, 0, 0))
    ops += op(hii.OP_REF, struct.pack('<HHHHHBH', 2, 0, 0, 0, 0, 0, 2))      # REF1 to form 2
    ops += op(hii.OP_END, b'')
    ops += op(hii.OP_FORM, struct.pack('<HH', 2, 2), True)
    ops += op(hii.OP_ONE_OF, struct.pack('<HHHHHBB', 7, 0, 0x20, 0x5000, 1, 0, 0)
              + struct.pack('<BBB', 0, 0xFF, 0), True)
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 10, 0x10, 0, 1))   # UMA_SPECIFIED, default
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 11, 0x00, 0, 2))   # UMA_AUTO
    ops += op(hii.OP_END, b'')
    ops += op(hii.OP_SUPPRESS_IF, b'', True)
    ops += op(0x12, struct.pack('<HH', 0x20, 1), True)                       # EQ_ID_VAL, AMI scope
    ops += op(0x17, b'')                                                     # NOT
    ops += op(hii.OP_END, b'')                                               # end of the group
    # ONE_OF "UMA Frame buffer Size": string 3, help 4, variable 0x5000, offset 4, 4 bytes
    ops += op(hii.OP_ONE_OF, struct.pack('<HHHHHBB', 3, 4, 0x10, 0x5000, 4, uma_flags, 2)
              + struct.pack('<III', 0, 0xFFFFFFFF, 0), True)
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBI', 5, 0x10, 2, 0x800))   # 2G, default
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBI', 6, 0x00, 2, 0x1000))  # 4G
    ops += op(hii.OP_END, b'')                                               # end of the ONE_OF
    ops += op(hii.OP_END, b'')                                               # end of the SUPPRESS_IF
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')                         # form, form set
    total = 4 + len(ops)
    return total.to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops


STRINGS = ['Formset', 'GFX Configuration', 'UMA Frame buffer Size', 'Set UMA FB size', '2G', '4G',
           'iGPU Configuration', '', 'Graphics settings', 'UMA_SPECIFIED', 'UMA_AUTO']


def pe_image(content):
    """A PE image reduced to its headers and one section that carries `content`."""
    start = 0x40 + 24 + 40                     # MZ header, signature and COFF header, one section
    header = b'MZ' + b'\x00' * 0x3A + struct.pack('<I', 0x40) + b'PE\x00\x00'
    header += struct.pack('<HHIIIHH', 0x8664, 1, 0, 0, 0, 0, 0)           # one section, no optional header
    header += b'.data\x00\x00\x00' + struct.pack('<IIII', len(content), 0, len(content), start) + b'\x00' * 16
    return header + content


def lzma_section(content):
    comp = lzma.compress(content, format=lzma.FORMAT_ALONE)
    header = image.LZMA_GUID + struct.pack('<HH', 24, 1)
    size = 4 + len(header) + len(comp)
    return size.to_bytes(3, 'little') + bytes([image.EFI_SECTION_GUID_DEFINED]) + header + comp


def flip(path, offset):
    """Another writer flips a byte of the variable."""
    with open(path, 'r+b') as f:
        f.seek(4 + offset)
        byte = f.read(1)[0]
        f.seek(4 + offset)
        f.write(bytes([byte ^ 0xff]))


@contextmanager
def other_writer(path, offset):
    """Another writer flips a byte of the variable right after the backup."""
    real = efivars.backup

    def backup(*args, **kw):
        res = real(*args, **kw)
        flip(path, offset)
        return res
    with mock.patch.object(efivars, 'backup', backup):
        yield


class TestImage(unittest.TestCase):
    def test_recursive_decompression(self):
        inner = b'XX' + lzma_section(b'deep' * 50) + b'YY'
        img = b'\xff' * 100 + lzma_section(inner) + b'\xff' * 100
        blocks = image.decompress(img)
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[1]['data'], inner)
        self.assertEqual(blocks[2]['data'], b'deep' * 50)
        self.assertEqual(blocks[2]['parent'], 1)

    def test_corrupt_section_ignored(self):
        s = bytearray(lzma_section(b'abc' * 30))
        s[24] = 0xFF                      # invalid LZMA properties byte
        self.assertEqual(len(image.decompress(bytes(s))), 1)


class TestBiosTexts(unittest.TestCase):
    """The text lines the BIOS fills at boot, read in its memory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.efi = os.path.join(self.tmp.name, 'efivars')
        os.makedirs(self.efi)
        self.mem = os.path.join(self.tmp.name, 'mem')
        with open(self.mem, 'wb') as f:                 # sparse: any read succeeds
            f.write(bytes(0x1000) + b'HII BASE')
            f.truncate(0x3002000)
        self.iomem = os.path.join(self.tmp.name, 'iomem')
        with open(self.iomem, 'w') as f:
            f.write('00000000-00000fff : System RAM\n00001000-02ffffff : Reserved\n'
                    '03000000-03000fff : PCI Bus 0000:00\n  03000000-030000ff : 0000:00:01.0\n')

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, size, address, raw=None):
        with open(os.path.join(self.efi, '-'.join(image.HIIDB)), 'wb') as f:
            f.write(struct.pack('<I', 6) + (struct.pack('<II', size, address) if raw is None else raw))
        return image.read_hii_database(efivars.Efivars(self.efi), self.mem, self.iomem)

    def test_reading_the_database(self):
        self.assertEqual(self.read(8, 0x1000), b'HII BASE')
        for size, address in ((8, 0x800),                 # RAM
                              (8, 0x3000000),             # a device's memory
                              (8, 0xffc),                 # across two ranges
                              (0x10, 0x2fffff8),          # overflows into the device
                              (0, 0x1800), (image.HIIDB_MAX_SIZE + 1, 0x1000)):
            with self.assertRaises(image.ReadError):
                self.read(size, address)
        with self.assertRaises(image.ReadError):
            self.read(0, 0, raw=b'\x08\x00\x00\x00')       # a variable of another shape
        os.remove(os.path.join(self.efi, '-'.join(image.HIIDB)))
        with self.assertRaises(image.ReadError):
            image.read_hii_database(efivars.Efivars(self.efi), self.mem, self.iomem)

    def test_refreshing_texts(self):
        def formset(guid, *values, prompt='Version'):
            return {'guid': guid, 'forms': {'1': {'elements': [
                {'kind': 'subtitle', 'text': prompt}] + [
                {'kind': 'text', 'text': prompt, 'text2': v} for v in values]}}}

        def values(f):
            return [el['text2'] for el in f['forms']['1']['elements'] if el['kind'] == 'text']
        cat = [formset('a', 'N/A', 'N/A', '0'), formset('b', 'N/A'), formset('c', 'N/A'), formset('d', 'N/A')]
        memory = [formset('a', '5.19', ' ', '0'),             # empty or unchanged: the catalog is kept
                  formset('b', 'port 1'), formset('b', 'port 2'),  # the same GUID twice: ambiguous
                  formset('d', '1.0', prompt='Other')]         # another prompt: not the same line
        self.assertEqual(hii.refresh_texts(cat, memory), 1)
        self.assertEqual([values(f) for f in cat], [['5.19', 'N/A', '0'], ['N/A'], ['N/A'], ['N/A']])

    def test_browsing_off_the_machine_does_not_read_memory(self):
        with mock.patch.object(image, 'read_hii_database') as read:
            self.assertEqual(sources.bios_texts({'formsets': []}, efivars.Efivars(self.efi)), '')
        read.assert_not_called()


class TestHii(unittest.TestCase):
    def setUp(self):
        self.block = b'\x00' * 64 + form_package() + b'\x00' * 32 + string_package(STRINGS)

    def test_strings(self):
        sp = list(hii.string_packages(self.block))
        self.assertEqual(len(sp), 1)
        t = hii.parse_strings(self.block, sp[0])
        self.assertEqual(t[3], 'UMA Frame buffer Size')
        self.assertEqual(t[6], '4G')

    def test_catalog(self):
        qs = hii.build_catalog([{'data': self.block}])[0]
        self.assertEqual(len(qs), 2)
        q = qs[1]
        self.assertEqual(q['id'], 'AmdSetup:0x4')
        self.assertEqual(q['prompt'], 'UMA Frame buffer Size')
        self.assertEqual(q['guid'], str(GUID_VAR))
        self.assertEqual((q['offset'], q['width'], q['variable_size']), (4, 4, 16))
        self.assertEqual([(o['value'], o['label'], o['default']) for o in q['options']],
                         [(0x800, '2G', True), (0x1000, '4G', False)])
        self.assertEqual(q['form'], 'GFX Configuration')

    def test_choice_of_strings(self):
        # The right package has a string filled at run time: a bigger package of another module
        # covers the cited identifiers better, and must not win.
        f, right = form_package(), string_package(STRINGS[:8] + [''] + STRINGS[9:])
        other = string_package([f'Other {i}' for i in range(1, 30)])
        hii_list = f + right + b'\x04\x00\x00\xdf'            # HII packages end to end, then the end
        cases = [
            ('same-hii-list', pe_image(other + bytes(16) + struct.pack('<I', 20 + len(hii_list)) + hii_list)),
            ('same-pe-image', pe_image(other) + pe_image(f + bytes(256) + right)),
            # two packages in the image: the nearest is not the right one, coverage decides
            ('same-pe-image', pe_image(f + string_package(['English', "Can't add string"]) + bytes(256)
                                       + string_package(STRINGS))),
            ('nearest', f + right + bytes(256) + other),
        ]
        for i, (choice, block) in enumerate(cases):
            with self.subTest(i=i, choice=choice):
                q = hii.build_catalog([{'data': block}])[0][1]
                self.assertEqual((q['prompt'], q['source']['strings_choice']), ('UMA Frame buffer Size', choice))

    def test_flags_kept(self):
        block = form_package(uma_flags=hii.CALLBACK | hii.RESET_REQUIRED) + string_package(STRINGS)
        igpu, uma = hii.build_catalog([{'data': block}])[0]
        self.assertEqual((igpu['flags'], uma['flags']), (0, 0x14))


class TestWriting(unittest.TestCase):
    """The whole cycle on a fake efivarfs folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.efi = os.path.join(t, 'efivars')
        self.backups = os.path.join(t, 'backups')
        os.makedirs(self.efi)
        self.var = os.path.join(self.efi, f'AmdSetup-{GUID_VAR}')
        data = bytearray(range(16))
        data[4:8] = (0x800).to_bytes(4, 'little')          # 2G; offset 1: iGPU = 1
        with open(self.var, 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes(data))
        self.cat = os.path.join(t, 'catalog.json')
        with open(self.cat, 'w') as f:
            qs, formsets = hii.build_catalog([{'data': form_package() + string_package(STRINGS)}])
            json.dump({'format': sources.CATALOG_FORMAT, 'version': sources.CATALOG_VERSION,
                       'questions': qs, 'formsets': formsets}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(['--efivars', self.efi, *args])
        i18n.choose('en')
        return out.getvalue()

    def content(self):
        with open(self.var, 'rb') as f:
            return f.read()

    def test_dry_run_changes_nothing(self):
        before = self.content()
        s = self.run_cli('set', self.cat, 'UMA Frame buffer Size', '4G', '--backups', self.backups)
        self.assertIn('Dry run', s)
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))

    def test_write_then_restore(self):
        before = self.content()
        s = self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertIn('1 byte(s) changed', s)
        after = self.content()
        self.assertEqual(after[:4], before[:4])                      # attributes kept
        self.assertEqual(after[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))
        self.assertEqual(after[4 + 8:], before[4 + 8:])              # the rest untouched
        backup = os.path.join(self.backups, sorted(os.listdir(self.backups))[0])
        self.run_cli('restore', backup, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)

    def test_value_outside_options_refused(self):
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'UMA Frame buffer Size', '0x123', '--apply', '--backups', self.backups)
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'UMA Frame buffer Size', '32G', '--apply', '--backups', self.backups)

    def test_unexpected_size_refused(self):
        with open(self.var, 'wb') as f:
            f.write(struct.pack('<I', 7) + b'\x00' * 20)
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'UMA Frame buffer Size', '4G', '--apply', '--backups', self.backups)

    def test_variable_without_runtime_access_refused(self):
        with open(self.var, 'r+b') as f:
            f.write(struct.pack('<I', 3))                              # NV + BS, without RT
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'UMA Frame buffer Size', '4G', '--apply', '--backups', self.backups)


class TestTree(unittest.TestCase):
    def setUp(self):
        self.qs, self.formsets = hii.build_catalog([{'data': form_package() + string_package(STRINGS)}])

    def test_forms_and_reference(self):
        self.assertEqual(len(self.formsets), 1)
        f = self.formsets[0]
        self.assertEqual(f['first'], 1)
        root = f['forms']['1']['elements']
        self.assertEqual([e['kind'] for e in root], ['subtitle', 'ref'])
        self.assertEqual(root[0]['text'], 'Graphics settings')
        self.assertEqual((root[1]['text'], root[1]['target']), ('GFX Configuration', 2))
        gfx = f['forms']['2']
        self.assertEqual(gfx['title'], 'GFX Configuration')
        self.assertEqual([self.qs[e['question']]['prompt'] for e in gfx['elements']],
                         ['iGPU Configuration', 'UMA Frame buffer Size'])

    def test_ami_scope_condition(self):
        q = self.qs[1]
        self.assertEqual(q['conditions'], [['suppress', [['eq_id_val', 0x20, 1], ['not']]]])
        self.assertEqual(self.qs[0]['conditions'], [])
        self.assertEqual(self.formsets[0]['qids'], {'32': 0, '16': 1})

    def test_evaluate(self):
        e = [['eq_id_val', 0x20, 1], ['not']]
        self.assertIs(hii.evaluate(e, lambda q: 1), False)
        self.assertIs(hii.evaluate(e, lambda q: 2), True)
        self.assertIsNone(hii.evaluate(e, lambda q: None))
        # "false AND unknown" is false; "true OR unknown" is true
        self.assertIs(hii.evaluate([['const', 0], ['qref', 9], ['and']], lambda q: None), False)
        self.assertIs(hii.evaluate([['const', 1], ['qref', 9], ['or']], lambda q: None), True)
        self.assertIsNone(hii.evaluate([['unknown', 0x22]], lambda q: 1))


class TestSession(TestWriting):
    """Pending changes, the conditions that depend on them, writing them together."""

    def session(self):
        with open(self.cat) as f:
            cat = json.load(f)
        return session.Session(cat, efivars.Efivars(self.efi)), cat

    def test_conditions_follow_changes(self):
        s, cat = self.session()
        igpu, uma = cat['questions'][0], cat['questions'][1]
        formset = s.formset_of(uma)
        self.assertEqual(s.state(uma['conditions'], formset), (False, False))  # UMA_SPECIFIED: visible
        self.assertIsNone(s.change(igpu, 2))                                    # UMA_AUTO, pending
        self.assertEqual(s.state(uma['conditions'], formset), (True, False))   # suppressed
        s.cancel(igpu)
        self.assertEqual(s.state(uma['conditions'], formset), (False, False))

    def test_refusal_and_back_to_current(self):
        s, cat = self.session()
        uma = cat['questions'][1]
        self.assertIsNotNone(s.change(uma, 0x123))
        self.assertIsNone(s.change(uma, 0x1000))
        self.assertEqual(len(s.changes()), 1)
        self.assertIsNone(s.change(uma, s.current_value(uma)))             # back to 2G
        self.assertEqual(s.changes(), [])

    def test_apply_two_settings(self):
        s, cat = self.session()
        before = self.content()
        s.change(cat['questions'][1], 0x1000)        # before UMA_AUTO, which suppresses it
        s.change(cat['questions'][0], 2)
        folder, report = s.apply(self.backups)
        self.assertEqual(report, [('AmdSetup', str(GUID_VAR), 2)])
        after = self.content()
        self.assertEqual(after[4 + 1], 2)
        self.assertEqual(after[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))
        self.assertEqual([i for i in range(len(before)) if before[i] != after[i]], [4 + 1, 4 + 5])
        self.assertTrue(os.path.exists(os.path.join(folder, 'manifest.json')))
        self.assertEqual(s.changes(), [])

    def test_variable_changed_meanwhile(self):
        s, cat = self.session()
        s.change(cat['questions'][1], 0x1000)
        with open(self.var, 'r+b') as f:
            f.seek(4 + 10)
            f.write(b'\x99')
        with self.assertRaises(efivars.VariableError):
            s.apply(self.backups)


class TestInterface(TestWriting):
    """The interface in a real simulated terminal (pty): enter, choose 4G, F10, quit."""

    def drive(self, keys, write, command=None, language='en'):
        """command: the arguments after --efivars; by default, browse the catalog."""
        import pty, select, signal, time, fcntl, termios
        args = [sys.executable, '-I', os.path.join(os.path.dirname(HERE), 'bios-settings'), '--efivars', self.efi]
        args += command if command is not None else ['browse', self.cat, '--backups', self.backups]
        if write:
            args.append('--write')
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(TERM='xterm', LANG='C.UTF-8', LC_ALL='C.UTF-8', BIOS_SETTINGS_LANG=language)
            os.execv(sys.executable, args)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 100, 0, 0))
        os.kill(pid, signal.SIGWINCH)
        output = b''

        def read(duration):
            nonlocal output
            end = time.time() + duration
            while time.time() < end:
                r, _w, _x = select.select([fd], [], [], 0.05)
                if r:
                    try:
                        output += os.read(fd, 65536)
                    except OSError:
                        # Terminal closed: the interface stops. Wait anyway, or the loop that
                        # waits for its end spins idle and concludes too early.
                        time.sleep(max(0.0, end - time.time()))
                        return

        read(1.0)
        for k in keys:
            os.write(fd, k)
            read(0.3)
        for _i in range(50):
            p, status = os.waitpid(pid, os.WNOHANG)
            if p:
                return os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status), output
            read(0.1)
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        self.fail('the interface did not stop')

    DOWN, ENTER = b'j', b'\r'          # j: like the down arrow, without depending on the terminal

    def test_read_only_writes_nothing(self):
        before = self.content()
        # root > Formset > GFX Configuration > UMA (2nd question) > 4G > F10 > key > q > y
        code, output = self.drive([self.ENTER, self.ENTER, self.DOWN, self.ENTER, self.DOWN, self.ENTER,
                                   b's', b' ', b'q', b'y'], write=False)
        self.assertEqual(code, 0, output[-2000:])
        self.assertIn(b'1 change(s) pending', output)
        self.assertIn(b'Pending changes (read-only)', output)
        self.assertEqual(self.content(), before)

    def test_home_opens_a_file(self):
        """Without a command: the home screen; 2 opens a file, typed by its path; q goes back to
        the home screen, q quits. The file picker starts in the folder that holds the backups."""
        before = self.content()
        code, output = self.drive([b'2', b'/', b'catalog.json\r', self.ENTER, b'q', b'q'], write=False,
                                  command=['--backups', self.backups])
        self.assertEqual(code, 0, output[-2000:])
        self.assertGreaterEqual(output.count(b'WHAT DO YOU WANT TO DO?'), 2)
        self.assertIn(b'Open a file', output)
        self.assertIn(b'catalog.json', output)
        self.assertIn(b'GFX Configuration', output)
        self.assertEqual(self.content(), before)

    def test_french_interface(self):
        """In French, the same path: o confirms, and the words are French."""
        code, output = self.drive([self.ENTER, self.ENTER, self.DOWN, self.ENTER, self.DOWN, self.ENTER,
                                   b's', b'o', b' ', b'q'], write=True, language='fr')
        self.assertEqual(code, 0, output[-2000:])
        self.assertIn('Écrit et relu'.encode(), output)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))

    def test_setting_sheet(self):
        """The help panel: the BIOS help, the values, the choices, what to know."""
        from bios_settings import tui
        s, cat = TestSession.session(self)
        cat['questions'][1]['flags'] = hii.CALLBACK
        screen = mock.Mock()
        screen.getmaxyx.return_value = (30, 100)
        with mock.patch('curses.has_colors', return_value=False):
            menus = tui.Menus(screen, s, False, self.backups)
        text = '\n'.join(menus._help_text(menus._question_line(1, [])))
        for expected in ('UMA Frame buffer Size', 'Set UMA FB size', 'Current', '2G', 'Default',
                         'GOOD TO KNOW', 'Setting with a callback', 'POSSIBLE CHOICES (2)', 'AmdSetup:0x4',
                         'Changeable'):
            self.assertIn(expected, text)
        s.change(cat['questions'][1], 0x1000)
        text = '\n'.join(menus._help_text(menus._question_line(1, [])))
        self.assertIn('Pending', text)
        self.assertIn('4G pending', text)

    def test_write_confirmed(self):
        code, output = self.drive([self.ENTER, self.ENTER, self.DOWN, self.ENTER, self.DOWN, self.ENTER,
                                   b's', b'y', b' ', b'q'], write=True)
        self.assertEqual(code, 0, output[-2000:])
        self.assertIn(b'Written and read back', output)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))
        self.assertEqual(len(os.listdir(self.backups)), 1)


class TestCbsChecksum(unittest.TestCase):
    """The checksum the DS2501 BIOS stores in AmdSetup and in the APCB."""

    def test_defaults(self):
        # The value the BIOS writes itself with its default values.
        self.assertEqual(cbs.checksum(cbs.default_data()), 0x0ba08eea)

    def test_uma_4g(self):
        # Computed by the code of the BIOS replayed as is, on 2026-11-30.
        d = bytearray(cbs.default_data())
        d[0xc4:0xc8] = (0x1000).to_bytes(4, 'little')
        self.assertEqual(cbs.checksum(bytes(d)), 0x5e3d08f1)
        self.assertEqual(cbs.differences_from_defaults(bytes(d)), [(0xc4, 4, 0x800, 0x1000)])

    def test_field_outside_checksum(self):
        d = bytearray(cbs.default_data())
        d[0xc8] = 0                                     # NB Azalia: not copied into the APCB
        self.assertEqual(cbs.checksum(bytes(d)), cbs.DEFAULTS_CHECKSUM)

    def test_structure(self):
        self.assertEqual(cbs.check_structure(cbs.default_data()), [])
        self.assertTrue(cbs.check_structure(b'\0' * cbs.SIZE))
        self.assertTrue(cbs.check_structure(cbs.default_data()[:-1]))


class TestChecksumCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.efi = os.path.join(self.tmp.name, 'efivars')
        self.backups = os.path.join(self.tmp.name, 'backups')
        os.makedirs(self.efi)
        self.var = os.path.join(self.efi, f'{cbs.NAME}-{cbs.GUID}')
        d = bytearray(cbs.default_data())
        d[0xc4:0xc8] = (0x1000).to_bytes(4, 'little')    # 4G, checksum left at the one of the defaults
        d[cbs.CHECKSUM_OFFSET:cbs.CHECKSUM_OFFSET + 4] = cbs.DEFAULTS_CHECKSUM.to_bytes(4, 'little')
        self.before = struct.pack('<I', 7) + bytes(d)
        with open(self.var, 'wb') as f:
            f.write(self.before)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(['--efivars', self.efi, 'apcb-checksum', '--backups', self.backups, *args])
        return out.getvalue()

    def content(self):
        with open(self.var, 'rb') as f:
            return f.read()

    def test_reading_and_dry_run(self):
        self.assertIn('does not match', self.run_cli())
        self.assertIn('Dry run', self.run_cli('--update'))
        self.assertEqual(self.content(), self.before)
        self.assertFalse(os.path.exists(self.backups))

    def test_writing(self):
        out = self.run_cli('--update', '--apply')
        self.assertIn('Written and read back', out)
        after = self.content()
        diff = [i - 4 for i in range(len(after)) if after[i] != self.before[i]]
        self.assertTrue(diff and all(8 <= i < 12 for i in diff))
        self.assertEqual(cbs.stored_checksum(after[4:]), 0x5e3d08f1)
        self.assertEqual(len(os.listdir(self.backups)), 1)
        self.assertIn('Up to date', self.run_cli())

    def test_refuses_another_structure(self):
        with open(self.var, 'wb') as f:
            f.write(struct.pack('<I', 7) + b'\1' * cbs.SIZE)
        with self.assertRaises(SystemExit):
            self.run_cli('--update', '--apply')

    def test_variable_changed_before_writing(self):
        with other_writer(self.var, 0xc1), self.assertRaises(SystemExit):
            self.run_cli('--update', '--apply')
        expected = bytearray(self.before)
        expected[4 + 0xc1] ^= 0xff                                  # its change stays, alone
        self.assertEqual(self.content(), bytes(expected))

    def test_field_never_tried_refused(self):
        d = bytearray(self.before)
        d[4 + 0x4b] = 0x14                                          # Memory Clock Speed, beyond 0xc1 and 0xc4
        with open(self.var, 'wb') as f:
            f.write(bytes(d))
        with self.assertRaises(SystemExit):
            self.run_cli('--update', '--apply')
        self.assertEqual(self.content(), bytes(d))
        self.assertFalse(os.path.exists(self.backups))
        with self.assertRaises(SystemExit):                         # 75: 0x4b in decimal, refused
            self.run_cli('--update', '--apply', '--accept', '75')
        self.assertEqual(self.content(), bytes(d))
        self.assertIn('Written and read back', self.run_cli('--update', '--apply', '--accept', '0x4b'))

    def test_abnormal_read_back_nonzero_exit(self):
        d = self.before[4:]
        read_back = bytearray(cbs.with_checksum(d))
        read_back[0x200] ^= 0xff                                     # a byte outside the checksum
        with mock.patch.object(efivars.Efivars, 'write', return_value=(d, bytes(read_back))), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('--update', '--apply')
        self.assertTrue(e.exception.code)


def numeric_package():
    """A one-byte NUMERIC at offset 2: from 10 to 100, step 5."""
    ops = op(hii.OP_FORM_SET, b'\x11' * 16 + struct.pack('<HHB', 1, 0, 0), True)
    ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, 16) + b'AmdSetup\x00')
    ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
    ops += op(hii.OP_NUMERIC, struct.pack('<HHHHHBB', 3, 4, 0x30, 0x5000, 2, 0, 0)
              + struct.pack('<BBB', 10, 100, 5), True)
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'') + op(hii.OP_END, b'')
    return (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops


class TestNumeric(unittest.TestCase):
    """The bounds are the only safeguard of numeric fields, which have no options."""

    def test_bounds_read(self):
        q = hii.build_catalog([{'data': numeric_package() + string_package(STRINGS)}])[0][0]
        self.assertEqual((q['type'], q['min'], q['max'], q['step']), ('NUMERIC', 10, 100, 5))

    def test_bounds_applied(self):
        q = {'type': 'NUMERIC', 'width': 1, 'min': 10, 'max': 100, 'step': 5, 'options': []}
        self.assertIsNone(session.value_error(q, 15))
        for v in (5, 105, 12):
            self.assertIsNotNone(session.value_error(q, v))


MACHINE = {'board_name': 'Board', 'product_name': 'Product', 'bios_version': 'V1'}


class TestSafeguards(unittest.TestCase):
    """The refusals before writing. Reuses the helpers of TestWriting without running its tests again."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    run_cli, content, session = TestWriting.run_cli, TestWriting.content, TestSession.session

    @contextmanager
    def real_variables(self, machine=MACHINE):
        """The fake folder passes for efivarfs, on a machine of given identity; its variables
        immutable as the kernel makes them, chattr neutralized."""
        with mock.patch.object(efivars, 'EFIVARS', self.efi), \
                mock.patch.object(efivars, 'machine_identity', return_value=machine), \
                mock.patch.object(efivars, 'immutable', return_value=True), \
                mock.patch.object(efivars.subprocess, 'run'):
            yield

    def change_catalog(self, **fields):
        with open(self.cat) as f:
            cat = json.load(f)
        cat.update(fields)
        with open(self.cat, 'w') as f:
            json.dump(cat, f)

    def test_catalog_of_another_machine(self):
        before = self.content()
        for built_on in (None, dict(MACHINE, bios_version='V2')):
            self.change_catalog(built_on=built_on)
            with self.real_variables(), self.assertRaises(SystemExit):
                self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
            with self.real_variables(), mock.patch('bios_settings.tui.launch') as tui, \
                    self.assertRaises(SystemExit):
                self.run_cli('browse', self.cat, '--write', '--backups', self.backups)
            tui.assert_not_called()
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))
        self.change_catalog(built_on=MACHINE)
        with self.real_variables():
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))

    def test_restore(self):
        before = self.content()
        self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        after = self.content()
        backup = os.path.join(self.backups, os.listdir(self.backups)[0])
        restore = ('restore', backup, 'AmdSetup', '--apply', '--backups', self.backups)

        def manifest_of(machine):
            m = efivars.read_manifest(backup)
            m['machine'] = machine
            m['efivars']['real'] = True                   # as if taken on the machine, not on this copy
            with open(os.path.join(backup, 'manifest.json'), 'w') as f:
                json.dump(m, f)
        for saved, here in ((dict(MACHINE, board_name='OtherBoard'), MACHINE), ({}, {})):  # or unreadable
            manifest_of(saved)
            with self.real_variables(here), self.assertRaises(SystemExit):
                self.run_cli(*restore)
        manifest_of(MACHINE)
        failed = mock.patch.object(efivars, 'backup', return_value=(backup, {'variables': []}))
        with self.real_variables(), failed, self.assertRaises(SystemExit):
            self.run_cli(*restore)                        # backing up the current state failed
        self.assertEqual(self.content(), after)
        with other_writer(self.var, 1), self.assertRaises(SystemExit):
            self.run_cli(*restore)
        expected = bytearray(after)
        expected[4 + 1] ^= 0xff                                       # its change stays, alone
        self.assertEqual(self.content(), bytes(expected))
        with self.real_variables():
            self.run_cli(*restore)
        self.assertEqual(self.content(), before)

    def test_restore_a_backup_of_the_french_version(self):
        """A backup made by reglages-bios (manifeste.json, French keys) stays restorable."""
        before = self.content()
        self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        backup = os.path.join(self.backups, os.listdir(self.backups)[0])
        m = efivars.read_manifest(backup)
        french = {'date': m['date'], 'machine': m['machine'], 'illisibles': [],
                  'variables': [{'nom': v['name'], 'guid': v['guid'], 'attributs': v['attributes'],
                                 'taille': v['size'], 'fichier': v['file'], 'sha256': v['sha256']}
                                for v in m['variables']]}
        os.remove(os.path.join(backup, 'manifest.json'))
        with open(os.path.join(backup, 'manifeste.json'), 'w') as f:
            json.dump(french, f)
        self.run_cli('restore', backup, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)

    def test_variable_changed_before_writing(self):
        before = self.content()
        with other_writer(self.var, 1), self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        expected = bytearray(before)
        expected[4 + 1] ^= 0xff                                       # its change stays, alone
        self.assertEqual(self.content(), bytes(expected))

    def test_abnormal_read_back_nonzero_exit(self):
        _a, d = efivars.Efivars(self.efi).read('AmdSetup', str(GUID_VAR))
        read_back = bytearray(d)
        read_back[4:8], read_back[15] = (0x1000).to_bytes(4, 'little'), 0x77   # one byte too many
        with mock.patch.object(efivars.Efivars, 'write', return_value=(d, bytes(read_back))), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertTrue(e.exception.code)

    def test_catalog_overwrites_nothing(self):
        cat = self.content_of(self.cat)
        img = os.path.join(self.tmp.name, 'bios.bin')
        with open(img, 'wb') as f:
            f.write(b'\xff' * 64 + b'_FVH' + b'\xff' * 64)
        with self.assertRaises(SystemExit):
            self.run_cli('catalog', img, self.cat)                       # existing output
        self.assertEqual(self.content_of(self.cat), cat)
        output = os.path.join(self.tmp.name, 'new.json')
        with self.assertRaises(SystemExit):
            self.run_cli('catalog', self.cat, output)                    # arguments swapped
        self.assertFalse(os.path.exists(output))

    @staticmethod
    def content_of(path):
        with open(path, 'rb') as f:
            return f.read()

    def two_variables(self, attributes=7):
        """The test catalog, plus "iGPU Configuration" in a second variable, Other."""
        with open(self.cat) as f:
            cat = json.load(f)
        other = dict(cat['questions'][0], variable='Other', id='Other:0x1')
        cat['questions'].append(other)
        self.other = os.path.join(self.efi, f'Other-{GUID_VAR}')
        with open(self.other, 'wb') as f:
            f.write(struct.pack('<I', attributes) + bytes(16))
        return session.Session(cat, efivars.Efivars(self.efi)), cat['questions'][0], other

    def test_unchangeable_variable_never_pending(self):
        s, _igpu, other = self.two_variables(attributes=6)          # without NV
        self.assertIsNotNone(s.change(other, 2))
        self.assertEqual(s.changes(), [])

    def test_f10_checks_everything_before_writing(self):
        before = self.content()
        for offset, byte in ((4 + 9, 1), (0, 6)):                  # content changed, then attributes without NV
            s, igpu, other = self.two_variables()
            s.change(igpu, 2)                                      # AmdSetup, written first
            s.change(other, 2)
            with open(self.other, 'r+b') as f:
                f.seek(offset)
                f.write(bytes([byte]))
            with self.assertRaises(efivars.VariableError):
                s.apply(self.backups)
            self.assertEqual(self.content(), before)

    def test_f10_failure_along_the_way(self):
        s, igpu, other = self.two_variables()
        s.change(igpu, 2)
        s.change(other, 2)
        real = s.ev.write

        def write(name, guid, data, expected):
            res = real(name, guid, data, expected=expected)
            if name == 'AmdSetup':                                 # another writer changes Other meanwhile
                with open(self.other, 'r+b') as f:
                    f.seek(4 + 9)
                    f.write(b'\x01')
            return res
        s.ev.write = write
        with self.assertRaises(session.PartialWrite) as e:
            s.apply(self.backups)
        self.assertEqual(e.exception.written, [('AmdSetup', str(GUID_VAR))])
        self.assertTrue(os.path.isdir(e.exception.backup))
        self.assertEqual([q['variable'] for q, _a, _n in s.changes()], ['Other'])
        self.assertEqual(s.current_value(igpu), 2)                  # read again

    def test_f10_failure_after_writing(self):
        s, _igpu, other = self.two_variables()
        s.change(other, 2)
        real = s.ev.write

        def write(name, guid, data, expected):
            real(name, guid, data, expected=expected)
            raise efivars.VariableError('read back differs from what was written')
        s.ev.write = write
        with self.assertRaises(session.PartialWrite) as e:
            s.apply(self.backups)
        self.assertEqual(e.exception.written, [('Other', str(GUID_VAR))])
        self.assertEqual(s.changes(), [])

    def test_f10_says_what_is_written(self):
        from bios_settings import tui
        s, igpu, other = self.two_variables()
        s.change(igpu, 2)
        s.change(other, 2)
        s.apply = mock.Mock(side_effect=session.PartialWrite(
            efivars.VariableError('failure'), [('AmdSetup', str(GUID_VAR))], self.backups))
        screen = mock.Mock()
        screen.getmaxyx.return_value = (30, 100)
        screen.getch.side_effect = [ord('y'), ord(' ')]             # confirm, then close the box
        with mock.patch('curses.has_colors', return_value=False):
            tui.Menus(screen, s, True, self.backups).save()
        lines = [c.args[2].strip() for c in screen.addstr.call_args_list]
        self.assertIn('Variables written: AmdSetup', lines)
        self.assertNotIn('Nothing is written.', lines)

    def test_grayed_suppressed_disabled(self):
        s, cat = self.session()
        igpu, uma = cat['questions']
        self.assertIsNone(s.change(igpu, 2))             # UMA_AUTO suppresses "UMA Frame buffer Size"
        self.assertIsNotNone(s.change(uma, 0x1000))
        self.assertIsNone(s.change(uma, 0x1000, show_hidden=True))
        s.cancel(uma)
        for kind in ('grayout', 'disable'):
            igpu['conditions'] = [[kind, [['const', 1]]]]
            self.assertIsNotNone(s.change(igpu, 1, show_hidden=True))
        self.assertEqual(s.state(igpu['conditions'], s.formset_of(igpu)), (True, True))

    def test_read_only_refused(self):
        before = self.content()
        with open(self.cat) as f:
            cat = json.load(f)
        cat['questions'][1]['flags'] = hii.READ_ONLY
        with open(self.cat, 'w') as f:
            json.dump(cat, f)
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        s, cat = self.session()
        self.assertIsNotNone(s.change(cat['questions'][1], 0x1000))
        self.assertEqual(s.changes(), [])
        self.assertEqual(self.content(), before)

    def add_timeout(self):
        """The test catalog under DS2501.A..002, plus "Setup Prompt Timeout" (global variable
        Timeout, 2 bytes, value 1), whose 65535 is on the red list; without flags, as in a
        catalog built before they were recorded."""
        self.change_catalog(built_on=dict(MACHINE, bios_version=ds2501.BIOS_VERSION))
        with open(self.cat) as f:
            cat = json.load(f)
        cat['questions'].append({
            'id': 'Timeout:0x0', 'prompt': 'Setup Prompt Timeout', 'help': '', 'type': 'NUMERIC',
            'variable': 'Timeout', 'guid': ds2501.GUID_GLOBAL, 'variable_size': 2, 'offset': 0,
            'width': 2, 'min': 0, 'max': 65535, 'step': 1, 'options': [], 'conditions': []})
        with open(self.cat, 'w') as f:
            json.dump(cat, f)
        self.timeout = os.path.join(self.efi, f'Timeout-{ds2501.GUID_GLOBAL}')
        with open(self.timeout, 'wb') as f:
            f.write(struct.pack('<I', 7) + b'\x01\x00')

    def test_red_list_set(self):
        self.add_timeout()
        set_ = ('set', self.cat, 'Timeout:0x0')
        self.run_cli(*set_, '5', '--apply', '--backups', self.backups)      # not on the red list
        self.assertEqual(self.content_of(self.timeout)[4:], b'\x05\x00')
        with self.assertRaises(SystemExit):
            self.run_cli(*set_, '65535', '--apply', '--backups', self.backups)
        self.assertEqual(self.content_of(self.timeout)[4:], b'\x05\x00')
        self.run_cli(*set_, '65535', '--apply', '--accept-risk', '--backups', self.backups)
        self.assertEqual(self.content_of(self.timeout)[4:], b'\xff\xff')

    def test_red_list_any_change(self):
        q = {'variable': 'AMD_PBS_SETUP', 'guid': ds2501.GUID_PBS, 'offset': 0x14, 'width': 1}
        self.assertIsNotNone(ds2501.risk(q, 1, ds2501.BIOS_VERSION))             # LAN Power Enable
        self.assertIsNone(ds2501.risk(q, 1, 'V1'))                                # another BIOS
        self.assertIsNone(ds2501.risk(dict(q, guid=str(GUID_VAR)), 1, ds2501.BIOS_VERSION))

    def test_red_list_f10(self):
        self.add_timeout()
        s, cat = self.session()
        self.assertIsNone(s.change(cat['questions'][-1], 0xffff))
        self.assertEqual([e.variable for _q, _a, _n, e in s.risks()], ['Timeout'])
        with self.assertRaises(efivars.VariableError):
            s.apply(self.backups)
        self.assertEqual(self.content_of(self.timeout)[4:], b'\x01\x00')
        self.assertFalse(os.path.exists(self.backups))
        s.apply(self.backups, accept_risk=True)
        self.assertEqual(self.content_of(self.timeout)[4:], b'\xff\xff')

    def test_chattr_failure(self):
        """A failing chattr gives an error of the tool, not a traceback; and the tool tells the
        truth about what is written."""
        import subprocess
        self.change_catalog(built_on=MACHINE)
        set_ = ('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        before = self.content()

        def chattr(failing):
            def run(cmd, check):
                if cmd[1] in failing:
                    raise subprocess.CalledProcessError(1, cmd)
            return mock.patch.object(efivars.subprocess, 'run', side_effect=run)
        with self.real_variables(), chattr(('-i',)), self.assertRaises(SystemExit) as e:
            self.run_cli(*set_)
        self.assertTrue(e.exception.code)
        self.assertEqual(self.content(), before)                      # nothing is written
        with self.real_variables(), mock.patch.object(efivars.subprocess, 'run', side_effect=OSError('missing')), \
                self.assertRaises(SystemExit):
            self.run_cli(*set_)                                       # chattr not found
        self.assertEqual(self.content(), before)
        with self.real_variables(), chattr(('+i',)), self.assertRaises(SystemExit) as e:
            self.run_cli(*set_)
        self.assertIn('written and read back', str(e.exception.code))  # written, and it says so
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))

    def test_chattr_failure_while_browsing(self):
        import subprocess
        s, cat = self.session()
        s.ev.real = True
        s.change(cat['questions'][1], 0x1000)

        def run(cmd, check):
            if cmd[1] == '+i':
                raise subprocess.CalledProcessError(1, cmd)
        with mock.patch.object(efivars.subprocess, 'run', side_effect=run), \
                mock.patch.object(efivars, 'immutable', return_value=True), \
                self.assertRaises(session.PartialWrite) as e:
            s.apply(self.backups)
        self.assertEqual(e.exception.written, [('AmdSetup', str(GUID_VAR))])
        self.assertEqual(s.changes(), [])

    def test_write_refused_by_the_system(self):
        before = self.content()
        with mock.patch.object(efivars.os, 'write', side_effect=OSError(30, 'read-only')), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertTrue(e.exception.code)
        self.assertEqual(self.content(), before)
        ev = efivars.Efivars(self.efi)
        with mock.patch.object(efivars.os, 'write', side_effect=OSError(30, 'read-only')), \
                self.assertRaises(efivars.VariableError):            # the session expects it so
            ev.write('AmdSetup', str(GUID_VAR), bytes(16), expected=before[4:])
        with self.assertRaises(SystemExit) as e:                     # missing file: no traceback
            self.run_cli('catalog', os.path.join(self.tmp.name, 'missing.bin'),
                         os.path.join(self.tmp.name, 'new.json'))
        self.assertTrue(e.exception.code)

    def test_damaged_backup(self):
        """Truncated file, unreadable or incomplete manifest: a refusal, and nothing is written."""
        self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        after = self.content()
        backup = os.path.join(self.backups, os.listdir(self.backups)[0])
        restore = ('restore', backup, 'AmdSetup', '--apply', '--backups', self.backups)
        manifest = os.path.join(backup, 'manifest.json')
        good = self.content_of(manifest)
        m = json.loads(good)
        file = os.path.join(backup, m['variables'][0]['file'])
        variable = self.content_of(file)

        def refused():
            with self.assertRaises(SystemExit) as e:
                self.run_cli(*restore)
            self.assertTrue(e.exception.code)
            self.assertEqual(self.content(), after)
        import hashlib
        empty = dict(m, variables=[dict(m['variables'][0], sha256=hashlib.sha256(b'').hexdigest())])
        without_file = dict(m, variables=[{'name': 'AmdSetup'}])
        for content in (b'{not json', b'[]', b'{}', json.dumps(without_file).encode()):
            with open(manifest, 'wb') as f:
                f.write(content)
            refused()
        with open(file, 'wb') as f:
            f.write(variable[:2])                                     # truncated in the attributes
        for content in (good, json.dumps(empty).encode()):            # even if the hash matches
            with open(manifest, 'wb') as f:
                f.write(content)
            refused()
        os.remove(file)
        refused()
        with self.assertRaises(efivars.VariableError):
            efivars.read_backup(backup, 'AmdSetup')
        for path, content in ((file, variable), (manifest, good)):
            with open(path, 'wb') as f:
                f.write(content)
        self.run_cli(*restore)                                        # intact: it serves
        self.assertNotEqual(self.content(), after)

    def test_silent_red_list_announced(self):
        self.assertFalse(ds2501.out_of_scope(ds2501.BIOS_VERSION))
        self.assertTrue(ds2501.out_of_scope('DS2501.A..003'))
        self.assertTrue(ds2501.out_of_scope(None))
        self.add_timeout()
        set_ = ('set', self.cat, 'Timeout:0x0', '65535', '--backups', self.backups)
        self.assertNotIn('WARNING', self.run_cli(*set_))
        self.change_catalog(built_on=dict(MACHINE, bios_version='DS2501.A..003'))
        s = self.run_cli(*set_)
        self.assertIn('WARNING', s)
        self.assertNotIn('RED LIST', s)

    def test_unexpected_size_refused_while_browsing(self):
        with open(self.var, 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes([0, 1]) + bytes(18))     # iGPU = 1: UMA visible
        s, cat = self.session()
        self.assertIsNotNone(s.change(cat['questions'][1], 0x1000))
        self.assertEqual(s.changes(), [])

    def test_volatile_backups_flagged(self):
        mounts = os.path.join(self.tmp.name, 'mounts')
        with open(mounts, 'w') as f:
            f.write('rootfs / rootfs rw 0 0\n/dev/sda1 /mnt/disk ext4 rw 0 0\ntmpfs /run tmpfs rw 0 0\n')
        self.assertEqual(efivars.volatile('/var/lib/bios-settings/backups', mounts), 'rootfs')
        self.assertEqual(efivars.volatile('/run/x', mounts), 'tmpfs')
        self.assertIsNone(efivars.volatile('/mnt/disk/backups', mounts))
        with mock.patch.object(efivars, 'volatile', return_value='tmpfs'):
            out = self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertIn('will not survive a reboot', out)


    # --- Found by the audit of 0.3.1 -----------------------------------------------------

    def test_restore_two_variables_of_the_same_name(self):
        """A backup that holds two AmdSetup: the way back given by set names the GUID, and works."""
        other_guid = '11111111-2222-3333-4444-555555555555'
        with open(self.cat) as f:
            cat = json.load(f)
        cat['questions'].append(dict(cat['questions'][0], guid=other_guid))  # iGPU, AmdSetup:0x1
        with open(self.cat, 'w') as f:
            json.dump(cat, f)
        with open(os.path.join(self.efi, f'AmdSetup-{other_guid}'), 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes(16))
        before = self.content()
        out = self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        backup = os.path.join(self.backups, os.listdir(self.backups)[0])
        self.assertIn(f'restore {backup} AmdSetup-{GUID_VAR} --apply', out)
        with self.assertRaises(SystemExit) as e:
            self.run_cli('restore', backup, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertIn('NAME-GUID', str(e.exception.code))
        self.run_cli('restore', backup, f'AmdSetup-{GUID_VAR}', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)

    def test_backups_before_the_command(self):
        """--backups before the command is taken, or refused: never dropped in silence."""
        self.run_cli('--backups', self.backups, 'set', self.cat, 'AmdSetup:0x4', '4G', '--apply')
        self.assertEqual(len(os.listdir(self.backups)), 1)
        for args in (('--backups', self.backups, 'get', self.cat, 'AmdSetup:0x4'),
                     ('--backups', self.backups, 'set', self.cat, 'AmdSetup:0x4', '2G', '--apply',
                      '--backups', os.path.join(self.tmp.name, 'elsewhere'))):
            with self.subTest(args=args[2]), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
                self.run_cli(*args)
            self.assertEqual(e.exception.code, 2)
        self.assertEqual(len(os.listdir(self.backups)), 1)

    def test_set_refuses_a_grayed_setting(self):
        before = self.content()
        with open(self.cat) as f:
            cat = json.load(f)
        cat['questions'][1]['conditions'] = [['grayout', [['const', 1]]]]
        with open(self.cat, 'w') as f:
            json.dump(cat, f)
        with self.assertRaises(SystemExit) as e:
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertIn('grayed out', str(e.exception.code))
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))

    def test_set_checks_the_backup_by_guid(self):
        """A backup that only holds a variable of the same name, under another GUID, is no backup."""
        before = self.content()
        homonym = {'name': 'AmdSetup', 'guid': '11111111-2222-3333-4444-555555555555'}
        failed = mock.patch.object(efivars, 'backup', return_value=(self.backups, {'variables': [homonym]}))
        with failed, self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)

    def test_immutable_set_back_after_ctrl_c(self):
        calls = []
        with self.real_variables(), \
                mock.patch.object(efivars.subprocess, 'run', side_effect=lambda cmd, check: calls.append(cmd[1])), \
                mock.patch.object(efivars.os, 'write', side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            efivars.Efivars(self.efi).write('AmdSetup', str(GUID_VAR), bytes(16), expected=self.content()[4:])
        self.assertEqual(calls, ['-i', '+i'])

    def test_catalog_of_a_damaged_image(self):
        img = os.path.join(self.tmp.name, 'bios.bin')
        with open(img, 'wb') as f:
            f.write(b'\xff' * 64 + b'_FVH' + b'\xff' * 64)
        output = os.path.join(self.tmp.name, 'new.json')
        with mock.patch.object(hii, 'build_catalog', side_effect=RuntimeError('broken')), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('catalog', img, output)
        self.assertIn('decoding failed', str(e.exception.code))
        self.assertFalse(os.path.exists(output))


def one_of_package(options, display=0):
    """A one-byte ONE_OF at offset 2 with options [(value, flags)], and a one-byte NUMERIC at
    offset 3, from 0xFB to 5 (-5 to 5 if signed), with the given display flags."""
    ops = op(hii.OP_FORM_SET, b'\x11' * 16 + struct.pack('<HHB', 1, 0, 0), True)
    ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, 16) + b'AmdSetup\x00')
    ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
    ops += op(hii.OP_ONE_OF, struct.pack('<HHHHHBB', 3, 4, 0x30, 0x5000, 2, 0, 0)
              + struct.pack('<BBB', 0, 0xFF, 0), True)
    for value, flags in options:
        ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 5, flags, 0, value))
    ops += op(hii.OP_END, b'')
    ops += op(hii.OP_NUMERIC, struct.pack('<HHHHHBB', 3, 4, 0x31, 0x5000, 3, 0, display)
              + struct.pack('<BBB', 0xFB, 5, 1), True)
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'') + op(hii.OP_END, b'')
    return (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops


class TestDecodingEdges(unittest.TestCase):
    """Cases found by the audit of 0.3.1."""

    def catalog(self, block):
        return hii.build_catalog([{'data': block + string_package(STRINGS)}])[0]

    def test_standard_default_only(self):
        """0x20 marks the manufacturing default; the default is the one flagged 0x10."""
        q = self.catalog(one_of_package([(1, 0x20), (2, 0x10)]))[0]
        self.assertEqual([o['default'] for o in q['options']], [False, True])
        s = session.Session({'questions': []}, None)
        self.assertEqual(s.default(q), 2)
        q = {'type': 'NUMERIC', 'width': 1, 'min': 0, 'max': 9, 'step': 1, 'options': [],
             'defaults': [{'default_store': 1, 'value': 5}, {'default_store': 0, 'value': 7}]}
        self.assertEqual(s.default(q), 7)
        self.assertIsNone(s.default(dict(q, defaults=[{'default_store': 1, 'value': 5}])))

    def test_signed_numeric(self):
        q = self.catalog(one_of_package([(1, 0x10)], display=0))[1]
        self.assertEqual((q['min'], q['max'], q.get('signed')), (-5, 5, True))
        self.assertIn('signed', session.value_error(q, 1))
        self.assertEqual(session.describe(q, 0xFE), '-2')
        q = self.catalog(one_of_package([(1, 0x10)], display=0x10))[1]   # unsigned: as read
        self.assertEqual((q['min'], q['max'], q.get('signed')), (0xFB, 5, None))

    def test_truncated_input(self):
        """A block cut anywhere gives a catalog, possibly empty, never an exception."""
        strings = string_package(STRINGS)
        self.assertEqual(hii.build_catalog([{'data': strings + b'\x40\x00\x00\x02\x0e'}])[0], [])
        # A VARSTORE cut after its header, at the end of the block
        ops = op(hii.OP_FORM_SET, b'\x11' * 16 + struct.pack('<HHB', 1, 0, 0), True) + op(hii.OP_SUBTITLE, b'\0\0')
        ops += bytes([hii.OP_VARSTORE, 0x1a])
        package = (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops
        self.assertEqual(hii.build_catalog([{'data': strings + package}])[0], [])
        block = form_package() + strings
        for n in range(0, len(block), 7):
            hii.build_catalog([{'data': block[:n]}])


class TestSources(unittest.TestCase):
    """What the interface opens: a catalog, a BIOS image, or something else."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    real_variables, run_cli = TestSafeguards.real_variables, TestWriting.run_cli

    def image(self, version=b''):
        path = os.path.join(self.tmp.name, 'bios.bin')
        with open(path, 'wb') as f:
            f.write(b'\xff' * 64 + b'_FVH' + lzma_section(form_package() + string_package(STRINGS) + version)
                    + b'\xff' * 64)
        return path

    def test_catalog(self):
        cat = sources.open_file(self.cat)
        self.assertEqual(len(cat['questions']), 2)
        self.assertEqual(sources.describe_origin(cat), 'catalog.json')

    def test_refusals(self):
        other = os.path.join(self.tmp.name, 'other.json')
        old = json.dumps({'questions': [{'invite': 'x'}], 'jeux': []}).encode()
        for content in (b'{"a": 1}', b'{not json', b'\x00' * 100, b'{"questions": []}', b'', old):
            with open(other, 'wb') as f:
                f.write(content)
            with self.assertRaises(sources.SourceError):
                sources.open_file(other)
        with self.assertRaises(sources.SourceError) as e:
            sources.load_catalog(other)
        self.assertIn('reglages-bios', str(e.exception))           # an old catalog says so
        with self.assertRaises(sources.SourceError):
            sources.open_file(os.path.join(self.tmp.name, 'missing.bin'))

    def test_image_of_this_bios(self):
        with mock.patch.object(efivars, 'machine_identity', return_value=MACHINE):
            cat = sources.open_file(self.image(b'V1'))
        self.assertEqual(len(cat['questions']), 2)
        self.assertEqual(cat['built_on'], MACHINE)
        self.assertEqual(cat['format'], sources.CATALOG_FORMAT)
        self.assertNotIn('version_missing', cat)
        self.assertEqual(sources.describe_origin(cat), 'bios.bin')

    def test_image_of_another_bios(self):
        """An image that does not carry the version of the running BIOS only serves to read."""
        machine = dict(MACHINE, bios_version='DS-9.99')
        with mock.patch.object(efivars, 'machine_identity', return_value=machine):
            cat = sources.open_file(self.image(b'V1'))
        self.assertEqual(cat['version_missing'], 'DS-9.99')
        self.assertIsNone(cat['built_on']['bios_version'])
        with self.real_variables(machine):
            self.assertIn('another BIOS', sources.catalog_mismatch(cat, efivars.Efivars(self.efi)))
            out = self.run_cli('catalog', self.image(b'V1'), os.path.join(self.tmp.name, 'n.json'))
        self.assertIn('WARNING', out)
        # The machine's chip, itself, does not have to carry its version.
        with open(self.image(), 'rb') as f:
            img = f.read()
        with mock.patch.object(efivars, 'machine_identity', return_value=machine):
            cat = sources.catalog_from_image(img, sources.CHIP)
        self.assertEqual(cat['built_on'], machine)

    def test_without_a_command(self):
        """Without a command: the home screen in a terminal, the help without one."""
        from bios_settings import tui
        with mock.patch.object(cli, '_terminal', return_value=False), mock.patch.object(tui, 'home') as home, \
                mock.patch('sys.stderr', io.StringIO()) as err, self.assertRaises(SystemExit) as e:
            cli.main(['--efivars', self.efi])
        self.assertTrue(e.exception.code)
        self.assertIn('usage', err.getvalue())
        home.assert_not_called()
        with mock.patch.object(cli, '_terminal', return_value=True), mock.patch.object(tui, 'home') as home:
            cli.main(['--efivars', self.efi, '--write', '--backups', self.backups])
        self.assertTrue(home.call_args[1]['write'])
        self.assertEqual(home.call_args[1]['backups'], self.backups)
        with mock.patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['--efivars', self.efi, '--write', 'get', self.cat, 'AmdSetup:0x4'])


class TestExports(unittest.TestCase):
    """Exporting the settings by name, importing them back; one writer at a time."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    run_cli, content = TestWriting.run_cli, TestWriting.content
    change_catalog, real_variables = TestSafeguards.change_catalog, TestSafeguards.real_variables

    def export(self, *options):
        self.change_catalog(built_on=MACHINE)
        path = os.path.join(self.tmp.name, f'export{len(os.listdir(self.tmp.name))}.json')
        self.run_cli('export', self.cat, path, *options)
        with open(path, encoding='utf-8') as f:
            return path, json.load(f)

    def rewrite(self, path, **values):
        """Changes the value of settings of the export, named by their prompt."""
        with open(path, encoding='utf-8') as f:
            e = json.load(f)
        for r in e['settings']:
            if r['prompt'] in values:
                r['value'] = values[r['prompt']]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(e, f, ensure_ascii=False)

    def test_round_trip(self):
        path, e = self.export()
        self.assertEqual(e['machine'], MACHINE)
        values = {r['prompt']: r['value'] for r in e['settings']}
        self.assertEqual(values, {'iGPU Configuration': 'UMA_SPECIFIED', 'UMA Frame buffer Size': '2G'})
        with open(path, encoding='utf-8') as f:
            self.assertEqual(sum(1 for line in f if line.startswith('  {"id"')), 2)     # one setting per line
        self.assertIn('Nothing to change', self.run_cli('import', self.cat, path))

    def test_import(self):
        before = self.content()
        path, _e = self.export()
        self.rewrite(path, **{'UMA Frame buffer Size': '4G'})
        s = self.run_cli('import', self.cat, path, '--backups', self.backups)
        self.assertIn('2G) -> 0x1000 (4G)', s)
        self.assertIn('Dry run', s)
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))
        s = self.run_cli('import', self.cat, path, '--apply', '--backups', self.backups)
        self.assertIn('Written and read back', s)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))
        self.assertEqual(len(os.listdir(self.backups)), 1)

    def test_order_does_not_matter(self):
        """UMA_AUTO suppresses "UMA Frame buffer Size": accepted as by set, in both orders."""
        path, _e = self.export()
        self.rewrite(path, **{'iGPU Configuration': 'UMA_AUTO', 'UMA Frame buffer Size': '0x1000'})
        self.run_cli('import', self.cat, path, '--apply', '--backups', self.backups)
        self.assertEqual(self.content()[4 + 1], 2)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))

    def test_refusals_write_nothing(self):
        before = self.content()
        path, e = self.export()
        cases = []
        for r in e['settings']:
            if r['prompt'] == 'iGPU Configuration':
                r['value'] = 'UMA_AUTO'                          # valid, but not alone
        for change in (lambda r: r.update(value='32G'), lambda r: r.update(prompt='Something else'),
                       lambda r: r.update(offset=12)):
            e2 = json.loads(json.dumps(e))
            change(next(r for r in e2['settings'] if r['prompt'] == 'UMA Frame buffer Size'))
            cases.append(e2)
        cases.append(dict(json.loads(json.dumps(e)), machine=dict(MACHINE, bios_version='V2')))
        cases.append({'format': 'other'})
        for k, content in enumerate(cases):
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(content, f)
            with self.assertRaises(SystemExit, msg=k) as err:
                self.run_cli('import', self.cat, path, '--apply', '--backups', self.backups)
            self.assertTrue(err.exception.code)
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))

    def test_non_default_and_standard_input(self):
        _p, e = self.export('--non-default')
        self.assertEqual(e['settings'], [])
        path, e = self.export()
        self.rewrite(path, **{'UMA Frame buffer Size': '4G'})
        with open(path, encoding='utf-8') as f, mock.patch('sys.stdin', io.StringIO(f.read())):
            self.assertIn('-> 0x1000 (4G)', self.run_cli('import', self.cat, '-'))

    def test_one_writer(self):
        """Another bios-settings holds the lock: nothing is written, neither by set, nor by F10."""
        import subprocess
        import time
        before = self.content()
        path = efivars.lock_path(self.efi)
        other = subprocess.Popen([sys.executable, '-c', 'import fcntl, sys, time\n'
                                  'f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX)\n'
                                  'print("held", flush=True); time.sleep(30)', path],
                                 stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(other.stdout.readline().strip(), 'held')
            with self.assertRaises(SystemExit) as e:
                self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
            self.assertIn('lock', str(e.exception.code))
            s, cat = TestSession.session(self)
            s.change(cat['questions'][1], 0x1000)
            with self.assertRaises(efivars.Busy):
                s.apply(self.backups)
        finally:
            other.kill()
            other.wait()
            other.stdout.close()
        ev = efivars.Efivars(self.efi)
        with ev.lock(), efivars.Efivars(self.efi).lock():       # reentrant within a process
            time.sleep(0)
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))
        self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertEqual(self.content()[4 + 4:4 + 8], (0x1000).to_bytes(4, 'little'))

    def test_version(self):
        from bios_settings import __version__
        with mock.patch('sys.stdout', io.StringIO()) as out, self.assertRaises(SystemExit):
            cli.main(['--version'])
        self.assertIn(__version__, out.getvalue())


class TestAuditSecondPass(unittest.TestCase):
    """Points 10 to 21 of the audit of 0.3.1."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    run_cli, content = TestWriting.run_cli, TestWriting.content
    change_catalog, real_variables = TestSafeguards.change_catalog, TestSafeguards.real_variables
    session, export = TestSession.session, TestExports.export

    def catalog_json(self):
        with open(self.cat) as f:
            return json.load(f)

    def write_catalog(self, cat):
        with open(self.cat, 'w') as f:
            json.dump(cat, f)

    # --- Decoding --------------------------------------------------------------------

    def test_no_phantom_form_package(self):
        """Two bytes "02 0E" and a plausible length, in data that does not chain as operations:
        no form set comes out of it (on the DS2501 image, one did: "#24592")."""
        junk = bytes([0x40, 0x00, 0x00, 0x02, 0x0e, 0x97]) + bytes(range(0x20, 0x5a))
        qs, formsets = hii.build_catalog([{'data': junk + string_package(STRINGS)}])
        self.assertEqual((qs, formsets), ([], []))
        qs, formsets = hii.build_catalog([{'data': form_package() + string_package(STRINGS)}])
        self.assertEqual((len(qs), len(formsets)), (2, 1))

    def test_duplicate_string(self):
        blocks = (b'\x14' + 'A'.encode('utf-16-le') + b'\x00\x00' + b'\x20' + struct.pack('<H', 1)
                  + b'\x14' + 'C'.encode('utf-16-le') + b'\x00\x00' + b'\x00')
        package = string_package([])[:-1]
        package = (len(package) + len(blocks)).to_bytes(3, 'little') + package[3:] + blocks
        sp = list(hii.string_packages(package))[0]
        self.assertEqual(hii.parse_strings(package, sp), {1: 'A', 2: 'A', 3: 'C'})

    def test_truncated_lzma_volume(self):
        content = b'_FVH' + bytes(range(256)) * 64
        section = lzma_section(content)
        self.assertEqual(len(image.decompress(b'\xff' * 16 + section)), 2)
        cut = section[:len(section) // 2]
        cut = len(cut).to_bytes(3, 'little') + cut[3:]                   # a section that says its size
        self.assertEqual(len(image.decompress(b'\xff' * 16 + cut)), 1)

    # --- Catalogs and exports edited by hand -----------------------------------------

    def test_damaged_catalog_refused_without_traceback(self):
        for damage in (lambda q: q.pop('variable_size'), lambda q: q.update(offset='4'),
                       lambda q: q.update(options=[{'value': '1'}])):
            cat = self.catalog_json()
            damage(cat['questions'][1])
            self.write_catalog(cat)
            with self.assertRaises(SystemExit) as e:
                self.run_cli('get', self.cat, 'AmdSetup:0x1')
            self.assertIn('question no. 2', str(e.exception.code))
        cat = self.catalog_json()
        cat['questions'][0] = 'not a question'
        with self.assertRaises(sources.SourceError):
            sources.check_catalog(cat)

    def test_setting_beyond_the_variable(self):
        cat = self.catalog_json()
        cat['questions'][1].update(offset=14, id='AmdSetup:0xe')
        self.write_catalog(cat)
        with self.assertRaises(SystemExit) as e:
            self.run_cli('get', self.cat, 'AmdSetup:0xe')
        self.assertIn('beyond the end of the variable', str(e.exception.code))
        before = self.content()
        with self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'AmdSetup:0xe', '4G', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))               # refused before the backup

    def test_every_size_of_a_variable_checked(self):
        cat = self.catalog_json()
        cat['questions'][1]['variable_size'] = 20                    # the first one says 16
        s = session.Session(cat, efivars.Efivars(self.efi))
        self.assertFalse(s.readable(cat['questions'][0]))
        self.assertIn('16/20', s.reason(cat['questions'][0]))

    def test_export_with_a_wrong_variable(self):
        path, e = self.export()
        e['settings'][0]['variable'] = ['x']
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(e, f)
        with self.assertRaises(SystemExit) as err:
            self.run_cli('import', self.cat, path)
        self.assertIn('not a text', str(err.exception.code))

    def test_import_duplicate_refused_in_any_order(self):
        path, e = self.export()
        uma = next(r for r in e['settings'] if r['prompt'] == 'UMA Frame buffer Size')
        for values in (('2G', '4G'), ('4G', '2G')):              # 2G is the current value
            e2 = dict(e, settings=[dict(uma, value=v) for v in values])
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(e2, f)
            out = io.StringIO()
            with self.subTest(values=values), redirect_stdout(out), self.assertRaises(SystemExit):
                cli.main(['--efivars', self.efi, 'import', self.cat, path])
            self.assertIn('present twice', out.getvalue())

    # --- Writing -----------------------------------------------------------------------

    def test_efivarfs_recognised_by_its_type(self):
        self.assertFalse(efivars.Efivars(self.efi).real)
        with mock.patch.object(efivars, 'mount_type', return_value='efivarfs'):
            self.assertTrue(efivars.Efivars(self.efi).real)
            self.assertTrue(efivars.lock_path(self.efi).startswith(('/run/', '/tmp/')))
        with mock.patch.dict(os.environ, {'TMPDIR': self.tmp.name}):
            self.assertNotIn(self.tmp.name, efivars.lock_path(efivars._EFIVARFS))

    def test_backup_read_back(self):
        """A backup copy that is not the variable: no backup, hence no write."""
        real = efivars._on_disk

        def damaged(f):
            real(f)
            if f.name.endswith('.var'):
                f.seek(5)
                f.write(b'\xee')
                real(f)
        before = self.content()
        with mock.patch.object(efivars, '_on_disk', damaged), self.assertRaises(SystemExit):
            self.run_cli('set', self.cat, 'AmdSetup:0x4', '4G', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)
        m = efivars.read_manifest(os.path.join(self.backups, os.listdir(self.backups)[0]))
        self.assertEqual((m['variables'], [u['name'] for u in m['unreadable']]), ([], ['AmdSetup']))

    def test_values_read_again_after_a_refused_write(self):
        s, cat = self.session()
        igpu, uma = cat['questions']
        s.change(uma, 0x1000)
        flip(self.var, 1)                                             # another writer, before F10
        with self.assertRaises(efivars.VariableError) as e:
            s.apply(self.backups)
        self.assertIn('read again', str(e.exception))
        self.assertEqual(s.current_value(igpu), 1 ^ 0xff)            # the other writer's byte
        self.assertTrue(s.is_pending(uma))                            # still to write
        self.assertFalse(os.path.exists(self.backups))                # the refusal left nothing behind

    def test_ctrl_c_named(self):
        self.assertEqual(str(session.PartialWrite(KeyboardInterrupt(), [], 'folder')), 'interrupted (Ctrl-C)')

    def test_read_chip(self):
        output = os.path.join(self.tmp.name, 'chip.bin')
        with self.assertRaises(SystemExit) as e:
            self.run_cli('read-chip', output, '--reads', '1')
        self.assertIn('at least 2', str(e.exception.code))
        with mock.patch.object(sources, 'chip_unavailable', return_value=None), \
                mock.patch.object(image, 'read_window', side_effect=[b'a' * 16, b'b' * 16]), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('read-chip', output)
        self.assertIn('different contents', str(e.exception.code))
        self.assertFalse(os.path.exists(output))
        with mock.patch.object(sources, 'chip_unavailable', return_value=None), \
                mock.patch.object(image, 'read_window', return_value=b'_FVH' + b'\xff' * 60):
            out = self.run_cli('read-chip', output)
        self.assertIn('2 identical reads', out)
        self.assertEqual(self.content_of(output), b'_FVH' + b'\xff' * 60)

    content_of = staticmethod(TestSafeguards.content_of)


class TestChecksumLock(unittest.TestCase):
    """What the checksum of the defaults cannot catch: it is built from FIELDS itself."""

    def test_pattern(self):
        self.assertEqual(cbs.checksum(cbs.pattern_data()), cbs.PATTERN_CHECKSUM)
        self.assertTrue(cbs.self_test())
        # A field read one byte off, in FIELDS and in DEFAULTS alike
        fields = [(0x024, 1)] + list(cbs.FIELDS[1:])
        defaults = {**cbs.DEFAULTS, 0x024: cbs.DEFAULTS[0x023]}
        with mock.patch.object(cbs, 'FIELDS', fields), mock.patch.object(cbs, 'DEFAULTS', defaults):
            self.assertEqual(cbs.checksum(cbs.default_data()), cbs.DEFAULTS_CHECKSUM)  # unseen
            self.assertFalse(cbs.self_test())                                          # seen

    def test_fields(self):
        self.assertEqual(len(cbs.FIELDS), 130)
        covered = [i for o, w in cbs.FIELDS for i in range(o, o + w)]
        self.assertEqual(len(covered), len(set(covered)))            # no overlap
        self.assertLessEqual(max(covered), cbs.USEFUL_SIZE - 1)
        self.assertFalse(set(range(8, 12)) & set(covered))           # not the checksum itself
        self.assertEqual(cbs._mix(cbs.HEADER), cbs.FINAL_WORD)

    def test_game_optimized(self):
        """Mode 3 and 4G: the checksum the BIOS kept, copied into the APCB, on 2026-11-30."""
        d = bytearray(cbs.default_data())
        d[0xc1], d[0xc4:0xc8] = 3, (0x1000).to_bytes(4, 'little')
        self.assertEqual(cbs.checksum(bytes(d)), 0x375565f8)


def bit_field_package():
    """A one-byte ONE_OF "UMA Frame buffer Size" at offset 2, then the same question wrapped in
    the GUID opcode of EDK2's bit varstore (offset 13 in bits: byte 1, bit 5), as a CHECKBOX."""
    ops = op(hii.OP_FORM_SET, b'\x11' * 16 + struct.pack('<HHB', 1, 0, 0), True)
    ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, 16) + b'AmdSetup\x00')
    ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
    ops += op(hii.OP_ONE_OF, struct.pack('<HHHHHBB', 3, 4, 0x30, 0x5000, 2, 0, 0)
              + struct.pack('<BBB', 0, 0xFF, 0), True)
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 5, 0x10, 0, 1))
    ops += op(hii.OP_END, b'')
    ops += op(hii.OP_GUID, hii.BIT_VARSTORE_GUID.bytes_le, True)
    ops += op(hii.OP_CHECKBOX, struct.pack('<HHHHHBB', 7, 4, 0x31, 0x5000, 13, 0, 0), True)
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')               # checkbox, GUID
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')               # form, form set
    return (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops


def computed_default_package():
    """A one-byte ONE_OF at offset 2, options 0 and 1, none flagged default, whose DEFAULT
    (store 0, type OTHER) is the value of question 0x31, as Intel's UNDI driver does."""
    ops = op(hii.OP_FORM_SET, b'\x11' * 16 + struct.pack('<HHB', 1, 0, 0), True)
    ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, 16) + b'AmdSetup\x00')
    ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
    ops += op(hii.OP_ONE_OF, struct.pack('<HHHHHBB', 3, 4, 0x30, 0x5000, 2, 0, 0)
              + struct.pack('<BBB', 0, 0xFF, 0), True)
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 5, 0, 0, 0))
    ops += op(hii.OP_ONE_OF_OPTION, struct.pack('<HBBB', 6, 0, 0, 1))
    ops += op(hii.OP_DEFAULT, struct.pack('<HB', 0, hii.TYPE_OTHER), True)
    ops += op(0x5A, b'', True)                                    # VALUE
    ops += op(0x40, struct.pack('<H', 0x31))                      # QUESTION_REF1 0x31
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')              # VALUE, DEFAULT
    ops += op(hii.OP_END, b'')                                    # ONE_OF
    ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')              # form, form set
    return (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops


class TestOpenPoints(unittest.TestCase):
    """The three points left open by the audit of 0.3.1."""

    def build(self, *packages):
        return hii.build_catalog([{'data': b''.join(packages) + string_package(STRINGS)}])

    def test_bit_field_left_out(self):
        """Read as a byte, the checkbox at bit 13 would be AmdSetup:0xd: a write would change
        the whole byte, so other settings."""
        questions, formsets = self.build(bit_field_package())
        self.assertEqual([q['id'] for q in questions], ['AmdSetup:0x2'])
        elements = formsets[0]['forms']['1']['elements']
        self.assertEqual([(e['kind'], e.get('text'), e.get('bit_field')) for e in elements],
                         [('question', None, None), ('text', 'iGPU Configuration', True)])

    def test_bit_field_in_catalog_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = os.path.join(tmp, 'bios.bin')
            with open(img, 'wb') as f:
                f.write(b'\xff' * 64 + b'_FVH' + bit_field_package() + string_package(STRINGS))
            with mock.patch('sys.stdout', new_callable=io.StringIO) as out:
                cli.main(['catalog', img, os.path.join(tmp, 'c.json')])
            self.assertIn('1 setting(s) stored bit by bit, left out', out.getvalue())

    def test_computed_default(self):
        """The default is computed by an expression: no value, rather than the first byte of
        the expression (0x5a), which is not an option."""
        q = self.build(computed_default_package())[0][0]
        self.assertEqual(q['defaults'], [{'default_store': 0, 'computed': True}])
        s = session.Session({'questions': []}, None)
        self.assertIsNone(s.default(q))
        # A catalog built before: the first byte of the expression, refused as a default
        self.assertIsNone(s.default(dict(q, defaults=[{'default_store': 0, 'value': 0x5a}])))
        self.assertEqual(s.default(dict(q, defaults=[{'default_store': 0, 'value': 1}])), 1)

    def test_signed_default_kept(self):
        q = self.build(one_of_package([(1, 0x10)], display=0))[0][1]
        s = session.Session({'questions': []}, None)
        self.assertEqual(s.default(dict(q, defaults=[{'default_store': 0, 'value': 0xFE}])), 0xFE)
        self.assertIsNone(s.default(dict(q, defaults=[{'default_store': 0, 'value': 0x80}])))

    def test_namesake_variables(self):
        """Two variables AmdSetup under two GUID: each identifier names one setting."""
        other = form_package().replace(GUID_VAR.bytes_le, uuid.UUID(int=0xabcdef01 << 96).bytes_le)
        questions = self.build(form_package(), other)[0]
        ids = [q['id'] for q in questions]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertIn('AmdSetup-3a997502:0x1', ids)
        self.assertIn('AmdSetup-abcdef01:0x1', ids)
        # Alone, a variable keeps the short identifier
        self.assertEqual([q['id'] for q in self.build(form_package())[0]], ['AmdSetup:0x1', 'AmdSetup:0x4'])

    def test_namesake_same_start(self):
        a = {'variable': 'Setup', 'guid': 'ec87d643-0000-0000-0000-000000000001', 'offset': 0}
        b = {'variable': 'Setup', 'guid': 'EC87D643-0000-0000-0000-000000000002', 'offset': 0}
        c = {'variable': 'Setup', 'guid': '80e1202e-0000-0000-0000-000000000000', 'offset': 0}
        hii._distinguish_namesakes([a, b, c])
        self.assertEqual([a['id'], b['id'], c['id']],
                         ['Setup-ec87d643-0000-0000-0000-000000000001:0x0',
                          'Setup-ec87d643-0000-0000-0000-000000000002:0x0', 'Setup-80e1202e:0x0'])


def _messages():
    """Every literal passed to _() in the package: {message: [where]}."""
    package = os.path.join(os.path.dirname(HERE), 'bios_settings')
    found = {}
    for name in sorted(os.listdir(package)):
        if not name.endswith('.py') or name == 'fr.py':
            continue
        with open(os.path.join(package, name), encoding='utf-8') as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_'
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, []).append(f'{name}:{node.lineno}')
    for e in ds2501.RED_LIST:                 # translated when shown: _(e.reason)
        found.setdefault(e.reason, []).append('ds2501.py')
        found.setdefault(e.recovery, []).append('ds2501.py')
    return found


def _fields(text):
    """The placeholders with their conversion and format: {n:.1f} translated by {n} would
    show another number."""
    return sorted({(f[1], f[3], f[2]) for f in string.Formatter().parse(text) if f[1] is not None})


class TestAuditOf034(unittest.TestCase):
    """The audit of 0.3.4."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    run_cli, content = TestWriting.run_cli, TestWriting.content
    catalog_json, write_catalog = TestAuditSecondPass.catalog_json, TestAuditSecondPass.write_catalog

    # --- 1. A manifest or a catalog that leads out of its folder -----------------------

    def backup_folder(self):
        folder, _m = efivars.backup(efivars.Efivars(self.efi), self.backups, [('AmdSetup', str(GUID_VAR))])
        return folder

    def edit_manifest(self, folder, **fields):
        path = os.path.join(folder, 'manifest.json')
        with open(path) as f:
            m = json.load(f)
        m['variables'][0].update(fields)
        with open(path, 'w') as f:
            json.dump(m, f)

    def test_manifest_file_outside_the_backup(self):
        outside = os.path.join(self.tmp.name, 'outside.var')
        with open(outside, 'wb') as f:
            f.write(b'\7\0\0\0secret')
        digest = hashlib.sha256(b'secret').hexdigest()          # a manifest can give the right hash
        for file in (outside, '../outside.var', '..', ''):
            folder = self.backup_folder()
            self.edit_manifest(folder, file=file, sha256=digest)
            with self.assertRaises(efivars.VariableError) as e:
                efivars.read_backup(folder, 'AmdSetup')
            self.assertIn('outside the backup', str(e.exception))
        folder = self.backup_folder()
        os.symlink(outside, os.path.join(folder, 'link.var'))
        self.edit_manifest(folder, file='link.var', sha256=digest)
        with self.assertRaises(efivars.VariableError) as e:
            efivars.read_backup(folder, 'AmdSetup')
        self.assertIn('not a plain file', str(e.exception))

    def test_manifest_name_and_guid_checked(self):
        for fields, word in (({'name': '../AmdSetup'}, 'variable name'), ({'guid': '../x'}, 'GUID')):
            folder = self.backup_folder()
            self.edit_manifest(folder, **fields)
            with self.assertRaises(efivars.VariableError) as e:
                efivars.read_backup(folder, fields.get('name', 'AmdSetup'))
            self.assertIn(word, str(e.exception))

    def test_variable_path_stays_in_the_folder(self):
        ev = efivars.Efivars(self.efi)
        for name, guid in (('../../tmp/evil', str(GUID_VAR)), ('AmdSetup', '../../x'), ('', str(GUID_VAR)),
                           ('AmdSetup', 'not-a-guid')):
            with self.assertRaises(efivars.VariableError) as e:
                ev.read(name, guid)
            self.assertNotIsInstance(e.exception, efivars.VariableMissing)
            self.assertIn('not allowed', str(e.exception))

    # --- 2. A catalog checked beyond the fields of its questions -------------------------

    def test_catalog_checked_deeper(self):
        def question(**fields):
            return lambda c: c['questions'][1].update(fields)
        damages = {
            'format': lambda c: c.update(format='other'),
            'version': lambda c: c.update(version=2),
            'formsets': lambda c: c.update(formsets='oops'),
            'question index': lambda c: c['formsets'][0]['forms']['2']['elements'][0].update(question=99),
            'qids': lambda c: c['formsets'][0].update(qids={'32': 'x'}),
            'first': lambda c: c['formsets'][0].update(first=77),
            'title': lambda c: c['formsets'][0].update(title=5),
            'condition': question(conditions=[['x']]),
            'condition kind': question(conditions=[['hide', [['const', 1]]]]),
            'option label': question(options=[{'value': 1, 'label': 5}]),
            'defaults': question(defaults=['x']),
            'variable': question(variable='../../tmp/evil'),
            'guid': question(guid='nope'),
        }
        pristine = json.dumps(self.catalog_json())
        for what, damage in damages.items():
            with self.subTest(what):
                cat = json.loads(pristine)
                damage(cat)
                with self.assertRaises(sources.SourceError):
                    sources.check_catalog(cat)
                self.write_catalog(cat)
                with self.assertRaises(sources.SourceError):
                    sources.open_file(self.cat)                     # what browse opens
                with self.assertRaises(SystemExit) as e:
                    self.run_cli('get', self.cat, 'AmdSetup:0x4')
                self.assertIsInstance(e.exception.code, str)       # a message, not a traceback

    def test_term_edited_by_hand(self):
        self.assertIsNone(hii.evaluate([['const', 'x'], ['to_uint']], lambda q: None))

    # --- 3. Checked before the backup, and under the lock ----------------------------------

    def cross_variable_catalog(self):
        """iGPU moved to a variable Other, and "UMA Frame buffer Size" grayed out (not only
        suppressed) unless iGPU is 1: its condition reads another variable than its own."""
        cat = self.catalog_json()
        cat['questions'][0].update(variable='Other', id='Other:0x1')
        cat['questions'][1]['conditions'] = [['grayout', c[1]] for c in cat['questions'][1]['conditions']]
        self.write_catalog(cat)
        self.other = os.path.join(self.efi, f'Other-{GUID_VAR}')
        with open(self.other, 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes([0, 1]) + bytes(14))
        return session.Session(sources.load_catalog(self.cat), efivars.Efivars(self.efi)), cat

    def test_condition_variable_changed_before_f10(self):
        s, _cat = self.cross_variable_catalog()
        uma = s.questions[1]
        self.assertIsNone(s.change(uma, 0x1000))
        before = self.content()
        flip(self.other, 1)                                  # iGPU 1 -> 0xfe: UMA grayed out
        with self.assertRaises(efivars.VariableError) as e:
            s.apply(self.backups)
        self.assertIn('read by the display conditions', str(e.exception))
        self.assertIn('dropped', str(e.exception))
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))      # nothing left behind
        self.assertEqual(s.changes(), [])                    # the next F10 has nothing to write

    def test_condition_variable_unchanged(self):
        s, _cat = self.cross_variable_catalog()
        s.change(s.questions[1], 0x1000)
        _folder, report = s.apply(self.backups)
        self.assertEqual(report, [('AmdSetup', str(GUID_VAR), 1)])

    def test_restore_checks_the_backup_content(self):
        folder = self.backup_folder()
        flip(self.var, 2)                                    # something to restore
        before = self.content()
        stale = {'variables': [{'name': 'AmdSetup', 'guid': str(GUID_VAR), 'sha256': '0' * 64}]}
        with mock.patch.object(efivars, 'backup', return_value=(self.backups, stale)), \
                self.assertRaises(SystemExit) as e:
            self.run_cli('restore', folder, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertIn('failed', str(e.exception.code))
        self.assertEqual(self.content(), before)

    # --- 4. Decompression capped -------------------------------------------------------------

    def test_decompression_capped(self):
        img = b'_FVH' + b'\xff' * 100 + lzma_section(b'XX' + lzma_section(b'deep' * 50)) + b'\xff' * 100
        self.assertEqual(len(image.decompress(img)), 3)
        for cap in ({'MAX_BLOCKS': 2}, {'MAX_TOTAL': 150}):
            with mock.patch.multiple(image, **cap):
                with self.assertRaises(image.ReadError):
                    image.decompress(img)
                with self.assertRaises(sources.SourceError):
                    sources.catalog_from_image(img, 'bios.bin')

    def test_catalog_command_size_capped(self):
        img, output = os.path.join(self.tmp.name, 'bios.bin'), os.path.join(self.tmp.name, 'new.json')
        with open(img, 'wb') as f:
            f.write(b'_FVH' + b'\xff' * 100)
        with mock.patch.object(sources, 'MAX_SIZE', 50), self.assertRaises(SystemExit) as e:
            self.run_cli('catalog', img, output)
        self.assertIn('too big', str(e.exception.code))
        self.assertFalse(os.path.exists(output))

    # --- 5 and 6. Exports -------------------------------------------------------------------

    def test_export_boolean_is_not_an_integer(self):
        setting = {'variable': 'AmdSetup', 'guid': str(GUID_VAR), 'offset': 1, 'width': 1, 'value': 1}
        for field in ('offset', 'width'):
            e = {'format': exports.FORMAT, 'version': exports.VERSION, 'machine': {},
                 'settings': [dict(setting, **{field: True})]}
            with self.assertRaises(exports.ExportError):
                exports.read_export(json.dumps(e))

    def test_export_namesakes_kept_apart(self):
        cat = self.catalog_json()
        g2, g3 = '11111111-2222-3333-4444-555555555555', '66666666-2222-3333-4444-555555555555'
        for g in (g2, g3):
            cat['questions'].append(dict(cat['questions'][0], guid=g, id=f'AmdSetup-{g[:8]}:0x1'))
        with open(os.path.join(self.efi, f'AmdSetup-{g2}'), 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes(8))                   # 8 bytes, 16 expected
        with open(os.path.join(self.efi, f'AmdSetup-{g3}'), 'wb') as f:
            f.write(struct.pack('<I', 7) + bytes(20))                  # 20 bytes
        s = session.Session(cat, efivars.Efivars(self.efi))
        _text, _n, unreadable, invisible = exports.export(cat, s, {})
        self.assertEqual(sorted(unreadable), [('AmdSetup', g2), ('AmdSetup', g3)])
        self.assertIn('8 bytes', unreadable[('AmdSetup', g2)])
        self.assertIn('20 bytes', unreadable[('AmdSetup', g3)])
        self.assertEqual(invisible, set())


class TestAuditOf035(unittest.TestCase):
    """The audit of 0.3.5."""

    setUp, tearDown = TestWriting.setUp, TestWriting.tearDown
    run_cli, content = TestWriting.run_cli, TestWriting.content

    @staticmethod
    def numeric(name, offset, width, **fields):
        return dict({'id': name, 'prompt': name, 'help': '', 'type': 'NUMERIC', 'flags': 0, 'variable': 'AmdSetup',
                     'guid': str(GUID_VAR), 'variable_size': 16, 'offset': offset, 'width': width, 'options': [],
                     'defaults': [], 'conditions': [], 'min': 0, 'max': (1 << 8 * width) - 1, 'step': 0,
                     'formset_guid': None}, **fields)

    # --- 1. Two changes on the same bytes ----------------------------------------------

    def test_overlapping_changes_refused(self):
        """Two questions may describe the same bytes with two widths: put on hold together, the
        second would undo part of the first, and the summary would lie."""
        word, high, next_ = self.numeric('word', 8, 2), self.numeric('high', 9, 1), self.numeric('next', 10, 1)
        s = session.Session({'questions': [word, high, next_], 'formsets': []}, efivars.Efivars(self.efi))
        self.assertIsNone(s.change(word, 0x1234))
        self.assertIn('"word"', s.change(high, 0x99))
        self.assertIsNone(s.change(next_, 0x77))                       # the neighbour is not concerned
        self.assertIsNone(s.change(word, 0x4321))                      # nor the same setting, changed again
        self.assertEqual([(q['id'], new) for q, _old, new in s.changes()], [('word', 0x4321), ('next', 0x77)])
        s.cancel(word)
        self.assertIsNone(s.change(high, 0x99))                        # once the first is undone
        self.assertIn('"high"', s.change(word, 0x1234))

    def test_overlapping_changes_never_written(self):
        """Even put on hold without change(): nothing is written, not even the backup."""
        word, high = self.numeric('word', 8, 2), self.numeric('high', 9, 1)
        s = session.Session({'questions': [word, high], 'formsets': []}, efivars.Efivars(self.efi))
        s.pending[s.key(word)], s.pending[s.key(high)] = 0x1234, 0x99
        before = self.content()
        with self.assertRaises(efivars.VariableError) as e:
            s.apply(self.backups)
        self.assertNotIsInstance(e.exception, session.PartialWrite)
        self.assertIn('nothing is written', str(e.exception))
        self.assertEqual(self.content(), before)
        self.assertFalse(os.path.exists(self.backups))


    # --- 2. The backup of a copy is not one of the machine ----------------------------------

    real_variables = TestSafeguards.real_variables

    def test_backup_of_a_copy_not_restored_on_the_machine(self):
        """A trial on a copy (--efivars) leaves its backup among the others, with the identity of
        the running machine: restore must not take it for the state of the real variables."""
        name = ('AmdSetup', str(GUID_VAR))
        with mock.patch.object(efivars, 'machine_identity', return_value=MACHINE):
            copy, manifest = efivars.backup(efivars.Efivars(self.efi), self.backups, [name])
        self.assertEqual(manifest['efivars'], {'directory': self.efi, 'real': False})
        with self.real_variables():
            real, manifest = efivars.backup(efivars.Efivars(self.efi), self.backups, [name])
        self.assertTrue(manifest['efivars']['real'])
        flip(self.var, 4)
        changed = self.content()
        with self.real_variables(), self.assertRaises(SystemExit) as e:
            self.run_cli('restore', copy, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertIn('copy of the variables', str(e.exception.code))
        self.assertEqual(self.content(), changed)
        self.run_cli('restore', copy, 'AmdSetup', '--apply', '--backups', self.backups)     # onto the copy: yes
        self.assertNotEqual(self.content(), changed)
        flip(self.var, 4)
        with self.real_variables():
            self.run_cli('restore', real, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertNotEqual(self.content(), changed)

    def test_backup_that_does_not_say_where_it_comes_from(self):
        """A backup taken before 0.3.6 stays restorable on the machine."""
        with mock.patch.object(efivars, 'machine_identity', return_value=MACHINE):
            folder, _m = efivars.backup(efivars.Efivars(self.efi), self.backups, [('AmdSetup', str(GUID_VAR))])
        path = os.path.join(folder, 'manifest.json')
        with open(path) as f:
            manifest = json.load(f)
        del manifest['efivars']
        with open(path, 'w') as f:
            json.dump(manifest, f)
        before = self.content()
        flip(self.var, 4)
        with self.real_variables():
            self.run_cli('restore', folder, 'AmdSetup', '--apply', '--backups', self.backups)
        self.assertEqual(self.content(), before)


    # --- 3. The files of the tool are UTF-8, whatever the locale -----------------------------

    def test_files_written_in_utf8_under_another_locale(self):
        """catalog, export and backup under an ASCII locale: BIOS texts hold more than ASCII, and
        the catalog was left cut in the middle, by a traceback."""
        import subprocess
        texts = list(STRINGS)
        texts[2], texts[5] = 'UMA ≤ 4 Go — taille', '4G 默认'             # prompt and label of AmdSetup:0x4
        img = os.path.join(self.tmp.name, 'bios.bin')
        with open(img, 'wb') as f:
            f.write(b'_FVH' + form_package() + string_package(texts))
        cat, export = os.path.join(self.tmp.name, 'new.json'), os.path.join(self.tmp.name, 'export.json')
        tool = os.path.join(os.path.dirname(HERE), 'bios-settings')
        env = dict(os.environ, LC_ALL='C', PYTHONCOERCECLOCALE='0', BIOS_SETTINGS_LANG='fr')
        env.pop('PYTHONUTF8', None), env.pop('PYTHONIOENCODING', None)

        def run(*args, stdin=None, code=0):
            r = subprocess.run([sys.executable, '-X', 'utf8=0', tool, '--efivars', self.efi, *args], env=env,
                               capture_output=True, input=stdin)
            self.assertEqual(r.returncode, code, r.stderr.decode('utf-8', 'replace'))
            return r.stderr if code else r.stdout
        with open(os.path.join(self.efi, f'Short-{GUID_VAR}'), 'wb') as f:
            f.write(b'\x07')                                           # unreadable: its reason, in French
        run('catalog', img, cat)
        self.assertEqual(sources.load_catalog(cat)['questions'][1]['prompt'], 'UMA ≤ 4 Go — taille')
        with open(cat, 'rb') as f:
            self.assertIn('默认'.encode('utf-8'), f.read())
        run('export', cat, export)
        with open(export, encoding='utf-8') as f:
            self.assertEqual(exports.read_export(f.read())['settings'][1]['prompt'], 'UMA ≤ 4 Go — taille')
        piped = run('export', cat)                                     # to the standard output: UTF-8 too
        self.assertEqual(exports.read_export(piped.decode('utf-8'))['settings'][1]['prompt'], 'UMA ≤ 4 Go — taille')
        self.assertIn(b'UMA ? 4 Go', run('search', cat, 'UMA'))        # shown as the terminal can
        # Read back from the standard input, as far as the check of the machine: the image
        # built here carries no BIOS version, so its catalog only serves to read.
        self.assertIn(b'bios_version', run('import', cat, '-', stdin=piped, code=1))
        run('backup', '--backups', self.backups)
        manifest = efivars.read_manifest(os.path.join(self.backups, os.listdir(self.backups)[0]))
        self.assertEqual([v['name'] for v in manifest['unreadable']], ['Short'])

    def test_manifest_in_another_encoding_still_read(self):
        """A manifest written under a Latin-1 locale, before 0.3.6, with an accent in a reason."""
        folder, _m = efivars.backup(efivars.Efivars(self.efi), self.backups, [('AmdSetup', str(GUID_VAR))])
        path = os.path.join(folder, 'manifest.json')
        with open(path, encoding='utf-8') as f:
            manifest = json.load(f)
        manifest['unreadable'] = [{'name': 'X', 'guid': str(GUID_VAR), 'error': 'variable illisible : X-…'[:-1] + 'é'}]
        with open(path, 'w', encoding='latin-1') as f:
            json.dump(manifest, f, ensure_ascii=False)
        e, _attributes, data = efivars.read_backup(folder, 'AmdSetup')
        self.assertEqual((e['name'], data), ('AmdSetup', self.content()[4:]))

    def test_identity_fields_that_are_not_text(self):
        """A DMI field of undecodable bytes gave a traceback, at each command."""
        real = open

        def dmi(path, *args, **kw):
            if str(path).startswith('/sys/class/dmi/id/'):
                path = os.path.join(self.tmp.name, 'dmi')
                with real(path, 'wb') as f:
                    f.write(b'Board \xff\xfe\n')
            return real(path, *args, **kw)
        with mock.patch('builtins.open', dmi):
            identity = efivars.machine_identity()
        self.assertEqual(identity['board_name'], 'Board \ufffd\ufffd')


    # --- 4. The immutable attribute is set back only where it was ----------------------------

    def test_immutable_attribute_left_as_found(self):
        """The kernel does not make the standard variables immutable (Timeout, BootOrder): the
        tool left them so after a write, until the next boot."""
        ev = efivars.Efivars(self.efi)
        ev.real = True
        for found, expected in ((False, []), (True, ['-i', '+i'])):
            calls, before = [], self.content()[4:]
            with mock.patch.object(efivars, 'immutable', return_value=found), \
                    mock.patch.object(efivars.subprocess, 'run', side_effect=lambda cmd, check: calls.append(cmd[1])):
                ev.write('AmdSetup', str(GUID_VAR), bytes([before[0] ^ 1]) + before[1:], expected=before)
            self.assertEqual(calls, expected)
            self.assertEqual(self.content()[4], before[0] ^ 1)                  # written in both cases

    def test_reading_the_immutable_attribute(self):
        self.assertIs(efivars.immutable(os.path.join(self.efi, 'missing')), True)     # unreadable: as before
        self.assertIsInstance(efivars.immutable(self.var), bool)
        with mock.patch.object(efivars.fcntl, 'ioctl', return_value=struct.pack('=iI', 0x10, 0)):
            self.assertIs(efivars.immutable(self.var), True)
        with mock.patch.object(efivars.fcntl, 'ioctl', return_value=struct.pack('=iI', 0x80, 0)):
            self.assertIs(efivars.immutable(self.var), False)
        self.assertEqual(efivars._GETFLAGS, 0x80086601 if struct.calcsize('l') == 8 else 0x80046601)


    # --- 5. A string block shorter than its own header ----------------------------------------

    def test_string_block_of_length_zero(self):
        """An extension block (SIBT_EXT) that gives itself a length of 0 was read again, forever."""
        import signal
        for code, size in ((0x30, 1), (0x31, 2), (0x32, 4)):
            package = bytearray(string_package(['first', 'second']))
            info = struct.unpack_from('<I', package, 8)[0]
            end = info + 1 + len('first'.encode('utf-16-le')) + 2
            package[end:end + 2 + size] = bytes([code, 0]) + bytes(size)       # in place of "second"
            sp = list(hii.string_packages(bytes(package)))[0]
            signal.signal(signal.SIGALRM, lambda *_: self.fail('parse_strings does not end'))
            signal.alarm(5)
            try:
                self.assertEqual(hii.parse_strings(bytes(package), sp), {1: 'first'})
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, signal.SIG_DFL)

    def test_string_extension_block_skipped(self):
        """A well-formed one is skipped, and the strings after it are read."""
        blocks = (b'\x14' + 'a'.encode('utf-16-le') + b'\x00\x00' + b'\x30\x07\x05\xaa\xbb'
                  + b'\x14' + 'b'.encode('utf-16-le') + b'\x00\x00' + b'\x00')
        package = bytearray(string_package([]))
        info = struct.unpack_from('<I', package, 8)[0]
        package = package[:info] + blocks
        package[0:3] = len(package).to_bytes(3, 'little')
        sp = list(hii.string_packages(bytes(package)))[0]
        self.assertEqual(hii.parse_strings(bytes(package), sp), {1: 'a', 2: 'b'})

    # --- 6. The default of a statement the tool does not decode -------------------------------

    def test_default_after_a_question_without_scope(self):
        """A NUMERIC without scope, then a TIME with its DEFAULT: the default is not the one of
        the NUMERIC."""
        ops = op(hii.OP_FORM_SET, uuid.uuid4().bytes_le + struct.pack('<HHB', 1, 0, 0), True)
        ops += op(hii.OP_VARSTORE, GUID_VAR.bytes_le + struct.pack('<HH', 0x5000, 16) + b'AmdSetup\x00')
        ops += op(hii.OP_FORM, struct.pack('<HH', 1, 1), True)
        ops += op(hii.OP_NUMERIC, struct.pack('<HHHHHBB', 2, 0, 0x20, 0x5000, 1, 0, 0) + struct.pack('<BBB', 0, 9, 1))
        ops += op(0x1B, struct.pack('<HHHHHBB', 3, 0, 0x21, 0, 0, 0, 0), True)             # TIME
        ops += op(hii.OP_DEFAULT, struct.pack('<HBB', 0, 0, 7))
        ops += op(hii.OP_END, b'')
        ops += op(hii.OP_NUMERIC, struct.pack('<HHHHHBB', 2, 0, 0x22, 0x5000, 2, 0, 0) + struct.pack('<BBB', 0, 9, 1),
                  True)
        ops += op(hii.OP_DEFAULT, struct.pack('<HBB', 0, 0, 5))                            # its own: kept
        ops += op(hii.OP_END, b'')
        ops += op(hii.OP_END, b'') + op(hii.OP_END, b'')
        package = (4 + len(ops)).to_bytes(3, 'little') + bytes([hii.FORMS_PACKAGE]) + ops
        qs, _formsets = hii.build_catalog([{'data': package + string_package(['Formset', 'Number', 'Time'])}])
        self.assertEqual([q['defaults'] for q in qs], [[], [{'default_store': 0, 'value': 5}]])


    # --- 7. Two form sets of the same GUID ----------------------------------------------------

    def test_conditions_read_in_the_form_set_of_the_question(self):
        """One form set per port of a network card, under one GUID: question 0x20 is not the same
        setting in each, and a condition of the second read the one of the first."""
        guid = str(uuid.uuid4())
        gray = [['grayout', [['eq_id_val', 0x20, 1]]]]
        qs = [self.numeric('mode A', 1, 1, formset_guid=guid), self.numeric('speed A', 2, 1, formset_guid=guid,
                                                                          conditions=gray),
              self.numeric('mode B', 3, 1, formset_guid=guid), self.numeric('speed B', 5, 1, formset_guid=guid,
                                                                          conditions=gray)]

        def formset(mode, speed):
            return {'guid': guid, 'title': 'Port', 'help': '', 'first': 1, 'qids': {'32': mode, '33': speed},
                    'forms': {'1': {'title': 'Port', 'elements': [
                        {'kind': 'question', 'question': k, 'conditions': qs[k]['conditions']}
                        for k in (mode, speed)]}}}
        cat = {'format': sources.CATALOG_FORMAT, 'version': sources.CATALOG_VERSION, 'questions': qs,
               'formsets': [formset(0, 1), formset(2, 3)]}
        sources.check_catalog(cat)
        s = session.Session(cat, efivars.Efivars(self.efi))            # the variable holds 0, 1, 2, 3...
        self.assertEqual((s.current_value(qs[0]), s.current_value(qs[2])), (1, 3))
        self.assertIs(s.formset_of(qs[1]), cat['formsets'][0])
        self.assertIs(s.formset_of(qs[3]), cat['formsets'][1])
        self.assertIn('grayed out', s.refusal(qs[1]))                  # mode A is 1
        self.assertIsNone(s.refusal(qs[3]))                            # mode B is 3: not the mode of port A
        self.assertIsNone(s.change(qs[2], 1))
        self.assertIn('grayed out', s.refusal(qs[3]))                  # and it follows its own
        # A question no form set lists falls back on the first of its GUID, as before.
        lone = self.numeric('lone', 6, 1, formset_guid=guid)
        s = session.Session(dict(cat, questions=qs + [lone]), efivars.Efivars(self.efi))
        self.assertIs(s.formset_of(lone), cat['formsets'][0])


class TestFrench(unittest.TestCase):
    """English in the code, French on demand: no message without its translation."""

    def tearDown(self):
        i18n.choose('en')

    def test_every_message_translated(self):
        missing = {m: w for m, w in _messages().items() if m not in fr.MESSAGES}
        self.assertEqual(missing, {}, 'messages without a French translation')

    def test_same_placeholders(self):
        wrong = {m: t for m, t in fr.MESSAGES.items() if _fields(m) != _fields(t)}
        self.assertEqual(wrong, {})

    def test_no_orphan_translation(self):
        orphans = set(fr.MESSAGES) - set(_messages())
        self.assertEqual(orphans, set())

    def test_choice_of_language(self):
        with mock.patch.dict(os.environ, {'LANG': 'fr_FR.UTF-8', 'BIOS_SETTINGS_LANG': ''}, clear=False):
            os.environ.pop('LANGUAGE', None), os.environ.pop('LC_ALL', None), os.environ.pop('LC_MESSAGES', None)
            self.assertEqual(i18n.choose(), 'fr')
            self.assertEqual(i18n.choose('en'), 'en')
        with mock.patch.dict(os.environ, {'BIOS_SETTINGS_LANG': 'fr', 'LANG': 'en_US.UTF-8'}):
            self.assertEqual(i18n.choose(), 'fr')

    def test_command_line_in_french(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = io.StringIO()
        with redirect_stdout(out), mock.patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit) as e:
            cli.main(['--lang', 'fr', '--efivars', tmp.name, 'get', os.path.join(tmp.name, 'missing.json'), 'x'])
        self.assertIn('Erreur', str(e.exception.code))


if __name__ == '__main__':
    unittest.main()
