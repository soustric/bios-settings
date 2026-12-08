"""Keyboard interface.

The home screen offers to read the machine's chip or to open a file (BIOS image or
catalog). The BIOS menus are then browsed like its setup screen: the menus on the left,
the sheet of the selected setting on the right.

Nothing is written while browsing: changes stay pending until F10, which sums them up and
asks for confirmation. Read-only (the default), F10 only shows them.
"""
import curses
import locale
import os
import re
import textwrap

from . import cbs, ds2501, efivars, hii, i18n, sources
from .i18n import _
from .session import PartialWrite, Session, describe

FILE_KINDS = {'.bin': 'image', '.rom': 'image', '.img': 'image', '.fd': 'image', '.cap': 'image',
              '.json': 'catalog'}


def _kind_name(kind):
    return {'image': _('BIOS image'), 'catalog': _('catalog')}.get(kind, '')


def _runtime():
    """The value shown for a text the driver fills at run time, absent from the image."""
    return _('(at boot)')


def _types():
    return {'ONE_OF': _('list of choices (ONE_OF)'), 'NUMERIC': _('number (NUMERIC)'),
            'CHECKBOX': _('checkbox (CHECKBOX)')}


# --- Look ----------------------------------------------------------------------
# name: (foreground, background, style); style: b bold, d dim, r reverse.
_K, _R, _G, _Y, _B, _M, _C, _W = range(8)
PALETTE_256 = {
    'background': (252, 234, ''), 'text': (252, 234, ''), 'muted': (244, 234, ''),
    'frame': (240, 234, ''), 'frame_active': (68, 234, ''), 'frame_title': (153, 234, 'b'),
    'accent': (117, 234, 'b'), 'link': (153, 234, ''), 'value': (116, 234, ''),
    'subtitle': (180, 234, 'b'), 'section': (110, 234, 'b'),
    'selected': (231, 25, 'b'), 'selected_value': (195, 25, 'b'), 'selected_muted': (153, 25, ''),
    'pending': (221, 234, 'b'), 'danger': (210, 234, 'b'), 'success': (114, 234, ''),
    'header': (250, 237, ''), 'header_name': (16, 117, 'b'), 'badge_read': (16, 114, 'b'),
    'badge_write': (231, 160, 'b'), 'badge_pending': (16, 221, 'b'),
    'footer': (246, 236, ''), 'key': (231, 239, 'b'),
    'box': (252, 237, ''), 'box_frame': (110, 237, ''), 'box_title': (231, 237, 'b'),
    'box_selected': (231, 25, 'b'), 'box_muted': (246, 237, ''), 'box_danger': (210, 237, 'b'),
    'box_pending': (221, 237, 'b'), 'box_success': (114, 237, 'b'),
    'shadow': (232, 232, ''), 'input': (231, 238, ''), 'scrollbar': (75, 234, ''),
}
PALETTE_8 = {
    'background': (_W, _K, ''), 'text': (_W, _K, ''), 'muted': (_W, _K, 'd'),
    'frame': (_B, _K, ''), 'frame_active': (_C, _K, ''), 'frame_title': (_C, _K, 'b'),
    'accent': (_C, _K, 'b'), 'link': (_C, _K, ''), 'value': (_C, _K, ''),
    'subtitle': (_Y, _K, ''), 'section': (_B, _K, 'b'),
    'selected': (_W, _B, 'b'), 'selected_value': (_W, _B, 'b'), 'selected_muted': (_C, _B, ''),
    'pending': (_Y, _K, 'b'), 'danger': (_R, _K, 'b'), 'success': (_G, _K, ''),
    'header': (_W, _B, ''), 'header_name': (_K, _C, 'b'), 'badge_read': (_K, _G, ''),
    'badge_write': (_W, _R, 'b'), 'badge_pending': (_K, _Y, ''),
    'footer': (_C, _K, ''), 'key': (_K, _C, ''),
    'box': (_W, _B, ''), 'box_frame': (_C, _B, ''), 'box_title': (_W, _B, 'b'),
    'box_selected': (_K, _C, ''), 'box_muted': (_C, _B, ''), 'box_danger': (_W, _R, 'b'),
    'box_pending': (_Y, _B, 'b'), 'box_success': (_G, _B, 'b'),
    'shadow': (_K, _K, ''), 'input': (_K, _W, ''), 'scrollbar': (_C, _K, ''),
}
# Without colour: attributes only.
_REVERSE = {'selected', 'selected_value', 'selected_muted', 'header', 'header_name', 'badge_read',
            'badge_write', 'badge_pending', 'key', 'box_selected', 'input'}
_BOLD = {'accent', 'frame_title', 'section', 'subtitle', 'pending', 'danger', 'box_title',
         'box_danger', 'box_pending', 'header_name', 'badge_write', 'selected'}

UNICODE_GLYPHS = dict(tl='╭', tr='╮', bl='╰', br='╯', h='─', v='│', link='▸', bullet='•',
                      pending='●', full='●', empty='○', more='▾', less='▴', thumb='┃',
                      sep=' › ', alert='!', ellipsis='…')
ASCII_GLYPHS = dict(tl='+', tr='+', bl='+', br='+', h='-', v='|', link='>', bullet='*',
                    pending='*', full='(*)', empty='( )', more='v', less='^', thumb='#',
                    sep=' > ', alert='!', ellipsis='...')


class Theme:
    """The attributes of each element: 256 colours if the terminal has them, 8 otherwise, and
    bold or reverse without colour."""

    def __init__(self):
        self.a = {}
        try:
            colours = curses.has_colors()
        except curses.error:
            colours = False
        if colours:
            try:
                curses.start_color()
                palette = PALETTE_256 if curses.COLORS >= 256 else PALETTE_8
                if curses.COLOR_PAIRS > len(palette):
                    for i, (name, (fg, bg, style)) in enumerate(sorted(palette.items()), start=1):
                        curses.init_pair(i, fg, bg)
                        self.a[name] = curses.color_pair(i) | self._style(style)
                    return
            except curses.error:
                self.a = {}
        for name in PALETTE_8:
            attr = curses.A_REVERSE if name in _REVERSE else 0
            if name in _BOLD:
                attr |= curses.A_BOLD
            if name == 'muted':
                attr |= curses.A_DIM
            self.a[name] = attr

    @staticmethod
    def _style(style):
        return ((curses.A_BOLD if 'b' in style else 0) | (curses.A_DIM if 'd' in style else 0)
                | (curses.A_REVERSE if 'r' in style else 0))

    def __getitem__(self, name):
        return self.a.get(name, 0)


def _clean(text):
    """A BIOS help text, its line ends turned into \\n."""
    t = (text or '').replace('\r\n', '\n').replace('\r', '\n')
    return '\n'.join(line.rstrip() for line in t.split('\n')).strip()


def _template(text):
    """True if the text is a template the driver fills at run time (%s, %02x...)."""
    return bool(re.search(r'%[-0-9.]*[sdxXuc]', text or ''))


def _text_value(text):
    """The value of a BIOS text line, as it can be shown."""
    text = (text or '').strip()
    if re.fullmatch(r'#\d+', text):              # string identifier, without text
        return ''
    return _runtime() if _template(text) else text


def _size(n):
    if n is None:
        return ''
    for unit, factor in ((_('GiB'), 1 << 30), (_('MiB'), 1 << 20), (_('KiB'), 1 << 10)):
        if n >= factor:
            text = _('{n:.1f} {unit}').format(n=n / factor, unit=unit)
            return text.replace('.', ',') if i18n.language() == 'fr' else text
    return _('{n} B').format(n=n)


class Screen:
    """What the home screen and the menus share: colours, frames, boxes, input, reader."""

    def __init__(self, screen):
        self.e = screen
        self.unicode = 'utf' in (locale.getpreferredencoding(False) or '').lower()
        self.g = UNICODE_GLYPHS if self.unicode else ASCII_GLYPHS
        self.t = Theme()
        self.message, self.tone = '', 'info'

    # --- Primitives ----------------------------------------------------------------
    def _put(self, y, x, text, attr=0, width=None):
        """Writes text at (y, x), cut or padded with spaces to `width`."""
        h, w = self.e.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        width = (w - x) if width is None else min(width, w - x)
        if width <= 0:
            return
        t = str(text)[:width].ljust(width)
        if y == h - 1 and x + len(t) >= w:
            t = t[:max(0, w - 1 - x)]               # the bottom right corner cannot be written
        if not t:
            return
        try:
            self.e.addstr(y, x, t, attr)
        except curses.error:
            pass

    def _word(self, y, x, text, attr=0, end=None):
        """Writes text without padding; stops before column end. Returns the next column."""
        _h, w = self.e.getmaxyx()
        end = w if end is None else min(end, w)
        t = str(text)[:max(0, end - x)]
        if t:
            self._put(y, x, t, attr, len(t))
        return x + len(t)

    def _cut(self, text, n):
        """text in n columns at most, with an ellipsis if it is cut."""
        text = str(text)
        if len(text) <= n:
            return text
        p = self.g['ellipsis']
        return text[:max(0, n - len(p))] + p if n > len(p) else text[:n]

    def _frame(self, y, x, h, w, title='', attr='frame', title_attr='frame_title', fill='background', bottom=''):
        """A frame with rounded corners, inside filled; title at the top, text at the bottom."""
        g = self.g
        if h < 2 or w < 4:
            return
        self._put(y, x, g['tl'] + g['h'] * (w - 2) + g['tr'], self.t[attr], w)
        for k in range(1, h - 1):
            self._put(y + k, x, g['v'], self.t[attr], 1)
            self._put(y + k, x + 1, '', self.t[fill], w - 2)
            self._put(y + k, x + w - 1, g['v'], self.t[attr], 1)
        self._put(y + h - 1, x, g['bl'] + g['h'] * (w - 2) + g['br'], self.t[attr], w)
        if title:
            self._word(y, x + 2, f' {self._cut(title, w - 6)} ', self.t[title_attr])
        if bottom:
            bottom = f' {self._cut(bottom, w - 6)} '
            self._word(y + h - 1, x + w - 2 - len(bottom), bottom, self.t[attr])

    def _shadow(self, y, x, h, w):
        H, _W = self.e.getmaxyx()
        for k in range(1, h + 1):
            if y + k < H - 1:
                self._put(y + k, x + w, ' ', self.t['shadow'], 1)
        if y + h < H - 1:
            self._put(y + h, x + 1, ' ', self.t['shadow'], w)

    def _scrollbar(self, y, x, height, total, top, attr='scrollbar'):
        """A vertical scrollbar, on the right edge of a frame."""
        if total <= height or height < 2:
            return
        size = max(1, height * height // total)
        pos = (height - size) * top // max(1, total - height)
        for k in range(size):
            self._put(y + pos + k, x, self.g['thumb'], self.t[attr], 1)

    def _header(self, description, badges):
        """The top bar: the name of the tool, a description, badges on the right."""
        _h, w = self.e.getmaxyx()
        self._put(0, 0, '', self.t['header'], w)
        x = self._word(0, 0, ' bios-settings ', self.t['header_name'])
        right = w
        for text, attr in reversed(badges):
            text = f' {text} '
            if right - len(text) - 1 <= x + 10:
                continue
            right -= len(text)
            self._word(0, right, text, self.t[attr])
            right -= 1
        self._word(0, x + 1, self._cut(description, max(0, right - x - 2)), self.t['header'])

    def _footer(self, keys):
        """The bottom bar: key and effect, as many as fit."""
        h, w = self.e.getmaxyx()
        self._put(h - 1, 0, '', self.t['footer'], w)
        x = 1
        for key, effect in keys:
            if x + len(key) + len(effect) + 4 > w - 1:
                break
            x = self._word(h - 1, x, f' {key} ', self.t['key'])
            x = self._word(h - 1, x, f' {effect}  ', self.t['footer'], w - 1)

    def _message_line(self, y):
        _h, w = self.e.getmaxyx()
        attr = {'info': 'value', 'pending': 'pending', 'danger': 'danger', 'success': 'success'}
        self._put(y, 0, '', self.t['background'], w)
        if self.message:
            self._word(y, 1, self._cut(self.message, w - 2), self.t[attr.get(self.tone, 'value')])

    def say(self, message, tone='info'):
        self.message, self.tone = message, tone

    def _arrows(self):
        return '↑↓' if self.unicode else _('arrows')

    # --- Laid-out text -----------------------------------------------------------
    def _render(self, elements, width):
        """Lays out a sheet: each line is a list of (text, attribute).

        Elements: ('title', t); ('text', t[, attr]); ('blank',); ('section', t);
        ('kv', key, value[, attr]); ('bullet', glyph, t, attr); ('line', [(t, attr)]);
        ('grid', [[(t, attr)]]): cells, in columns when there are more than six."""
        lines = []
        width = max(12, width)

        def wrap(t, n):
            return textwrap.wrap(t, max(8, n), break_on_hyphens=False, break_long_words=True) or ['']

        def blank():
            if lines and lines[-1]:
                lines.append([])
        for el in elements:
            kind = el[0]
            if kind == 'blank':
                blank()
            elif kind == 'title':
                lines += [[(m, 'accent')] for m in wrap(el[1], width)]
            elif kind == 'text':
                attr = el[2] if len(el) > 2 else 'text'
                for para in el[1].split('\n'):
                    if not para.strip():
                        blank()
                        continue
                    indent = min(len(para) - len(para.lstrip()), width // 3)
                    lines += [[(' ' * indent + m, attr)] for m in wrap(para.strip(), width - indent)]
            elif kind == 'section':
                t = el[1].upper()[:width]
                lines.append([(t, 'section'), (' ' + self.g['h'] * max(0, width - len(t) - 1), 'frame')])
            elif kind == 'kv':
                attr = el[3] if len(el) > 3 else 'text'
                n = 12 if width >= 30 else 0
                pieces = wrap(str(el[2]), width - n)
                lines.append([(el[1].ljust(n)[:n] if n else el[1] + ': ', 'muted'), (pieces[0], attr)])
                lines += [[(' ' * n, 'text'), (m, attr)] for m in pieces[1:]]
            elif kind == 'bullet':
                _k, glyph, t, attr = el
                pieces = wrap(t, width - 2)
                lines.append([(glyph + ' ', attr), (pieces[0], attr)])
                lines += [[('  ', attr), (m, attr)] for m in pieces[1:]]
            elif kind == 'line':
                lines.append(el[1])
            elif kind == 'grid':
                cells = el[1]
                wide = max(sum(len(t) for t, _a in c) for c in cells) + 3
                columns = max(1, min(4, width // wide)) if len(cells) > 6 else 1
                rows = -(-len(cells) // columns)
                for r in range(rows):
                    line = []
                    for c in range(columns):
                        k = c * rows + r
                        if k >= len(cells):
                            break
                        cell = list(cells[k])
                        if c < columns - 1:
                            cell.append((' ' * (wide - sum(len(t) for t, _a in cell)), 'text'))
                        line += cell
                    lines.append(line)
        while lines and not lines[-1]:
            lines.pop()
        return lines

    def _segments(self, y, x, segments, width, fill='background'):
        """Writes a line of (text, attribute) in width columns, the rest in the background."""
        self._put(y, x, '', self.t[fill], width)
        end = x + width
        for text, attr in segments:
            if x >= end:
                break
            x = self._word(y, x, text, self.t[attr], end)

    def _reader(self, title, elements):
        """A long text in full screen, scrolled; another key closes it."""
        top = 0
        while True:
            h, w = self.e.getmaxyx()
            y0, x0, hh, ww = 1, 1, h - 2, w - 2
            lines = self._render(elements, min(ww - 6, 100))
            visible = hh - 4
            top = max(0, min(top, len(lines) - visible))
            for y in range(1, h - 1):
                self._put(y, 0, '', self.t['background'], w)
            self._frame(y0, x0, hh, ww, title, attr='frame_active',
                        bottom=_('{first}-{last} of {n}').format(first=top + 1, last=min(len(lines), top + visible),
                                                                n=len(lines)) if len(lines) > visible else '')
            self._footer(([(self._arrows(), _('scroll')), (_('Page ↑↓'), _('page'))]
                          if len(lines) > visible else []) + [(_('Esc'), _('close'))])
            for k in range(visible):
                if top + k < len(lines):
                    self._segments(y0 + 2 + k, x0 + 3, lines[top + k], ww - 6)
            self._scrollbar(y0 + 2, x0 + ww - 1, visible, len(lines), top)
            self.e.refresh()
            t = self.e.getch()
            if t in (curses.KEY_DOWN, ord('j')):
                top += 1
            elif t in (curses.KEY_UP, ord('k')):
                top -= 1
            elif t in (curses.KEY_NPAGE, ord(' ')):
                top += visible - 1
            elif t == curses.KEY_PPAGE:
                top -= visible - 1
            elif t == curses.KEY_HOME:
                top = 0
            elif t == curses.KEY_END:
                top = len(lines)
            elif t == curses.KEY_RESIZE:
                continue
            else:
                return

    # --- Dialog boxes ----------------------------------------------------------------
    def _wrap(self, text, indent=''):
        """Cuts a long text into lines that fit in a box."""
        _h, w = self.e.getmaxyx()
        return textwrap.wrap(text, max(20, w - 12), initial_indent=indent, subsequent_indent=indent + '  ',
                             break_on_hyphens=False) or ['']

    def _box_lines(self, lines, width, wrap):
        """The lines of a box, as (text, attribute); '! ' at the start marks a danger."""
        res = []
        for line in lines:
            text, attr = line if isinstance(line, tuple) else (line, None)
            if attr is None:
                attr = 'box_danger' if text.startswith('! ') else 'box'
            if not wrap or len(text) <= width:
                res.append((text, attr))
                continue
            indent = len(text) - len(text.lstrip())
            res += [(m, attr) for m in textwrap.wrap(text, width, subsequent_indent=' ' * (indent + 2),
                                                     break_on_hyphens=False)]
        return res

    def _panel(self, title, lines, tone='box', cursor=None, top=0, bottom='', wrap=True):
        """Draws a centred box; returns (laid-out lines, visible lines)."""
        h, w = self.e.getmaxyx()
        texts = [line[0] if isinstance(line, tuple) else line for line in lines]
        width = min(w - 4, max(len(title) + 8, len(bottom) + 8, 44, *((len(t) + 6) for t in texts)) if texts
                    else max(len(title) + 8, 44), 96 if wrap else w - 4)
        laid = self._box_lines(lines, width - 6, wrap)
        height = min(h - 4, len(laid) + 4)
        y0, x0 = max(1, (h - height) // 2), max(0, (w - width) // 2)
        visible = max(1, height - 4)
        frame_attr = {'danger': 'box_danger', 'pending': 'box_pending'}.get(tone, 'box_frame')
        self._shadow(y0, x0, height, width)
        self._frame(y0, x0, height, width, title, attr=frame_attr, title_attr='box_title', fill='box',
                    bottom=bottom)
        for k in range(top, min(len(laid), top + visible)):
            text, attr = laid[k]
            if cursor is not None and k == cursor:
                attr = 'box_selected'
            self._put(y0 + 2 + k - top, x0 + 2, ' ' + text if cursor is not None else text, self.t[attr], width - 4)
        if len(laid) > visible:
            if top > 0:
                self._put(y0 + 1, x0 + width - 3, self.g['less'], self.t['box_muted'], 1)
            if top + visible < len(laid):
                self._put(y0 + height - 2, x0 + width - 3, self.g['more'], self.t['box_muted'], 1)
        self.e.refresh()
        return laid, visible

    def _box(self, title, lines, choice=None, cursor=0, prompt=None, tone='box'):
        """Shows a box; with choice, returns the chosen index or None; with prompt, returns the
        text typed at that prompt, below the box. Otherwise returns the key pressed; the arrows
        scroll a text that is too long."""
        top = 0
        while True:
            if choice is not None:
                h, _w = self.e.getmaxyx()
                visible = max(1, min(h - 4, len(lines) + 4) - 4)
                top = min(max(top, cursor - visible + 1), cursor)
                self._panel(title, lines, tone, cursor=cursor, top=top, wrap=False,
                            bottom=_('↑↓ ⏎ choose · Esc cancel') if self.unicode else _('Enter: choose'))
            else:
                laid, visible = self._panel(title, lines, tone, top=top)
            if prompt is not None:
                return self._input(prompt)
            key = self.e.getch()
            if key == curses.KEY_RESIZE:
                continue
            if choice is None:
                if len(laid) > visible and key in (curses.KEY_DOWN, curses.KEY_UP, curses.KEY_NPAGE,
                                                   curses.KEY_PPAGE):
                    step = 1 if key in (curses.KEY_DOWN, curses.KEY_UP) else visible - 1
                    sign = 1 if key in (curses.KEY_DOWN, curses.KEY_NPAGE) else -1
                    top = max(0, min(len(laid) - visible, top + sign * step))
                    continue
                return key
            if key in (curses.KEY_UP, ord('k')) and cursor > 0:
                cursor -= 1
            elif key in (curses.KEY_DOWN, ord('j')) and cursor < len(lines) - 1:
                cursor += 1
            elif key == curses.KEY_HOME:
                cursor = 0
            elif key == curses.KEY_END:
                cursor = len(lines) - 1
            elif key in (10, 13, curses.KEY_ENTER):
                return cursor
            elif key in (27, ord('q'), curses.KEY_LEFT):
                return None

    def _input(self, prompt, length=40):
        h, w = self.e.getmaxyx()
        self._put(h - 2, 0, '', self.t['input'], w)
        self._word(h - 2, 1, prompt, self.t['input'])
        curses.echo()
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        try:
            raw = self.e.getstr(h - 2, min(w - 2, len(prompt) + 1), length)
        finally:
            curses.noecho()
            try:
                curses.curs_set(0)
            except curses.error:
                pass
        text = raw.decode('utf-8', 'replace') if isinstance(raw, bytes) else str(raw)
        return text.strip()

    def _confirm(self, title, lines, tone='box'):
        yes = _('y')                       # the key that confirms, in the language shown
        k = self._box(title, lines + ['', (_('{yes}: yes    any other key: no').format(yes=yes), 'box_title')],
                      tone=tone)
        return k in (ord(yes.lower()), ord(yes.upper()))

    def _confirm_word(self, title, lines):
        """A confirmation stronger than y: the word of risk must be typed."""
        word = _('risk')
        text = self._box(title, lines, prompt=_('Red list: type {word} to write, Enter alone to give up: ').format(
            word=word), tone='danger')
        return text.strip().lower() == word


class Line:
    def __init__(self, kind, text, value='', selectable=False, suppressed=False, grayed=False,
                 element=None, question=None, target=None):
        self.kind, self.text, self.value = kind, text, value
        self.selectable, self.suppressed, self.grayed = selectable, suppressed, grayed
        self.element, self.question, self.target = element, question, target


class Menus(Screen):
    """The BIOS menus, and the sheet of the selected setting."""

    def __init__(self, screen, session, write, backups, message='', source='', from_home=False, warning=False):
        super().__init__(screen)
        self.s = session
        self.write = write
        self.backups = backups
        self.source = source
        self.from_home = from_home
        self.show_hidden = False
        self.say(message, 'pending' if warning else 'info')
        self.pages = [{'kind': 'root', 'cursor': 0, 'top': 0}]
        self.version = (self.s.cat.get('built_on') or {}).get('bios_version')

    # --- Content of the pages -------------------------------------------------------
    def _page_title(self, page):
        if page['kind'] == 'root':
            return _('BIOS menus')
        if page['kind'] == 'search':
            return _('Search "{pattern}"').format(pattern=page['pattern'])
        formset = self.s.formsets[page['formset']]
        f = formset['forms'].get(str(page['fid']), {})
        return f.get('title') or formset.get('title') or '?'

    def _lines(self, page):
        if page['kind'] == 'root':
            res = []
            for i, f in enumerate(self.s.formsets):
                if not f['forms']:
                    continue
                res.append(Line('ref', f.get('title') or f['guid'], selectable=True,
                                element={'help': f.get('help') or ''}, target=(i, f['first'])))
            return res
        if page['kind'] == 'search':
            return [self._question_line(i, []) for i in page['results']]
        formset = self.s.formsets[page['formset']]
        f = formset['forms'].get(str(page['fid']))
        if f is None:
            return [Line('text', _('(form not found)'))]
        res = []
        for el in f['elements']:
            suppressed, grayed = self.s.state(el.get('conditions', []), formset)
            if suppressed is True and not self.show_hidden:
                continue
            if el['kind'] == 'question':
                line = self._question_line(el['question'], el.get('conditions', []), formset)
            elif el['kind'] == 'ref':
                target = self._resolve_ref(page['formset'], el)
                line = Line('ref', el.get('text') or '', selectable=target is not None, element=el, target=target)
            elif el['kind'] == 'subtitle':
                line = Line('subtitle', el.get('text') or '', element=el)
            else:
                value = _('bit field: not handled') if el.get('bit_field') else _text_value(el.get('text2'))
                line = Line('text', el.get('text') or '', value, element=el)
            line.suppressed = suppressed if line.suppressed is not True else True
            line.grayed = line.grayed or grayed
            res.append(line)
        return res

    def _question_line(self, i, conditions, formset=None):
        q = self.s.questions[i]
        if formset is None:
            formset = self.s.formset_of(q)
            conditions = q.get('conditions', [])
        suppressed, grayed = self.s.state(conditions, formset)
        value = describe(q, self.s.value(q)) if self.s.readable(q) else _('unreadable')
        return Line('question', q['prompt'] or q['id'], value, selectable=True,
                    suppressed=suppressed, grayed=grayed if self.s.readable(q) else True, question=i)

    def _resolve_ref(self, iformset, el):
        if el.get('target_formset'):
            j = self.s.formsets_by_guid.get(el['target_formset'])
            if j is None:
                return None
            target = el.get('target') or self.s.formsets[j]['first']
            return (j, target) if str(target) in self.s.formsets[j]['forms'] else (j, self.s.formsets[j]['first'])
        if el.get('target') is not None and str(el['target']) in self.s.formsets[iformset]['forms']:
            return (iformset, el['target'])
        return None

    # --- Drawing ---------------------------------------------------------------------
    def _description(self):
        m = self.s.cat.get('built_on') or {}
        machine = ' '.join(x for x in (m.get('board_name'), m.get('product_name')) if x and x != 'Default string')
        parts = [machine or None,
                 _('BIOS {version}').format(version=self.version) if self.version else _('BIOS of unknown version'),
                 self.source or None]
        return ' · '.join(x for x in parts if x)

    def _badges(self):
        res = []
        pending = len(self.s.changes())
        if pending:
            res.append((_('{n} change(s) pending').format(n=pending), 'badge_pending'))
        res.append((_('WRITE'), 'badge_write') if self.write else (_('READ-ONLY'), 'badge_read'))
        return res

    def _keys(self):
        return [(self._arrows(), _('choose')), (_('Enter'), _('open')), (_('Esc'), _('back')),
                ('/', _('search')), ('i', _('help')), ('F10', _('write') if self.write else _('sum up')),
                ('q', _('home') if self.from_home else _('quit')), ('?', _('all keys')),
                ('c', _('hidden settings')), ('u', _('undo'))]

    def draw(self):
        e = self.e
        h, w = e.getmaxyx()
        e.erase()
        e.bkgd(' ', self.t['background'])
        if h < 12 or w < 60:
            self._put(0, 0, _('Window too small (60 × 12 at least)'), self.t['danger'])
            e.refresh()
            return
        page = self.pages[-1]
        self._header(self._description(), self._badges())
        # Breadcrumb
        titles = [self._page_title(p) for p in self.pages]
        path = self.g['sep'].join(titles[:-1])
        path = (path + self.g['sep']) if path else ''
        room = w - 2 - len(titles[-1])
        if len(path) > room:
            path = self.g['ellipsis'] + path[-max(0, room - len(self.g['ellipsis'])):]
        x = self._word(1, 1, path, self.t['muted'])
        self._word(1, x, titles[-1], self.t['accent'])

        left = max(40, min(w - 30, int(w * 0.56)))
        y0, height = 2, h - 4
        lines = self._lines(page)
        sel = [k for k, line in enumerate(lines) if line.selectable]
        if sel and page['cursor'] not in sel:
            page['cursor'] = min(sel, key=lambda k: abs(k - page['cursor']))
        visible = height - 2
        if page['cursor'] < page['top']:
            page['top'] = page['cursor']
        if page['cursor'] >= page['top'] + visible:
            page['top'] = page['cursor'] - visible + 1
        page['top'] = max(0, min(page['top'], max(0, len(lines) - visible)))
        count = (_('{n} item(s)').format(n=len(sel)) if page['kind'] != 'search'
                 else _('{n} result(s)').format(n=len(lines)))
        self._frame(y0, 0, height, left, titles[-1], attr='frame_active', bottom=count)
        for k in range(page['top'], min(len(lines), page['top'] + visible)):
            self._draw_line(y0 + 1 + k - page['top'], 1, left - 2, lines[k],
                            k == page['cursor'] and lines[k].selectable)
        if not lines:
            self._word(y0 + 1, 3, _('(empty)'), self.t['muted'])
        self._scrollbar(y0 + 1, left - 1, visible, len(lines), page['top'])

        # Sheet of the selected setting
        current = lines[page['cursor']] if lines and page['cursor'] < len(lines) else None
        lx, lw = left, w - left
        sheet = self._render(self._sheet(current), lw - 4) if current else []
        vis = height - 2
        cut = len(sheet) > vis
        self._frame(y0, lx, height, lw, _('Help'))
        if cut:
            more = ' ' + _('{glyph} more: key i').format(glyph=self.g['more']) + ' '
            self._word(y0 + height - 1, lx + lw - 2 - len(more), more, self.t['accent'])
        for k in range(min(vis, len(sheet))):
            self._segments(y0 + 1 + k, lx + 2, sheet[k], lw - 4)

        self._message_line(h - 2)
        self._footer(self._keys())
        e.refresh()

    def _draw_line(self, y, x, width, line, selected):
        """A menu line: mark, prompt on the left, value on the right."""
        pending = line.question is not None and self.s.is_pending(self.s.questions[line.question])
        off = line.grayed is True or line.suppressed is True
        if selected:
            a_text, a_value, a_mark = 'selected', 'selected_value', 'selected_value'
        else:
            a_text = {'ref': 'link', 'subtitle': 'subtitle', 'text': 'muted'}.get(line.kind, 'text')
            a_value = ('pending' if pending else 'muted' if line.value == _runtime()
                       else 'text' if line.kind == 'text' else 'value')
            a_mark = 'pending' if pending else 'muted'
            if off:
                a_text = a_value = 'muted'
        self._put(y, x, '', self.t['selected' if selected else 'background'], width)
        mark = (self.g['pending'] if pending else '?' if (line.suppressed is None or line.grayed is None)
                else 'c' if line.suppressed is True else ' ')
        self._word(y, x + 1, mark[:1], self.t[a_mark])
        value = str(line.value or '')
        if value and not self.unicode:
            value = f'[{value}]'
        value = self._cut(value, max(6, width * 2 // 5))
        text_end = x + width - (len(value) + 3 if value else 1)
        start = x + 3
        if line.kind == 'ref':
            start = self._word(y, start, self.g['link'] + ' ', self.t[a_text])
        self._word(y, start, self._cut(line.text, max(1, text_end - start)), self.t[a_text], text_end)
        if value:
            self._word(y, x + width - 1 - len(value), value, self.t[a_value])

    # --- The sheet of a setting ------------------------------------------------------
    def _sheet(self, line):
        """What the help panel shows of line: a list of elements (see _render)."""
        if line is None:
            return []
        if line.question is None:
            return self._element_sheet(line)
        q = self.s.questions[line.question]
        res = [('title', q['prompt'] or q['id']), ('blank',)]
        help_ = _clean(q.get('help'))
        res.append(('text', help_) if help_ else ('text', _('The BIOS gives no help for this setting.'), 'muted'))
        res += [('blank',), ('section', _('Value'))]
        if not self.s.readable(q):
            res.append(('kv', _('Current'), _('unreadable: variable {name}, {reason}').format(
                name=q['variable'], reason=self.s.reason(q)), 'pending'))
        else:
            res.append(('kv', _('Current'), describe(q, self.s.current_value(q)), 'value'))
            if self.s.is_pending(q):
                res.append(('kv', _('Pending'), _('{value} (not written yet)').format(
                    value=describe(q, self.s.value(q))), 'pending'))
        d = self.s.default(q)
        if d is not None:
            res.append(('kv', _('Default'), describe(q, d)))
        if q['type'] == 'NUMERIC':
            res.append(('kv', _('Range'), _('from {min} to {max}, in steps of {step}').format(
                min=q['min'], max=q['max'], step=q['step'] or 1)))
        refusal = self.s.refusal(q, self.show_hidden)
        if refusal:
            res.append(('kv', _('Changeable'), _('no: {reason}').format(reason=refusal), 'muted'))
        else:
            res.append(('kv', _('Changeable'), _('yes') if self.write else _('yes, but F10 only writes with --write')))
        notes = self._notes(q, line)
        if notes:
            res += [('blank',), ('section', _('Good to know'))] + notes
        res += self._option_sheet(q)
        flags = (', '.join(hii.flag_names(q['flags'])) or _('none')) if 'flags' in q else _('unknown')
        res += [('blank',), ('section', _('Technical details')),
                ('kv', _('Identifier'), q['id'], 'muted'),
                ('kv', _('Variable'), _('{name}, offset 0x{offset:x}, {width} byte(s)').format(
                    name=q['variable'], offset=q['offset'], width=q['width']), 'muted'),
                ('kv', _('Type'), _types().get(q['type'], q['type']), 'muted'),
                ('kv', _('Flags'), flags, 'muted'),
                ('kv', _('Menu'), f"{q.get('formset') or '?'}{self.g['sep']}{q.get('form') or '?'}", 'muted')]
        return res

    def _option_sheet(self, q):
        """The choices of the BIOS: the chosen one full, the current one and the default named. In
        columns when they are many."""
        opts = self.s.visible_options(q, self.show_hidden) if q.get('options') else []
        if not opts:
            return []
        current, value = self.s.current_value(q), self.s.value(q)
        cells = []
        for o, suppressed in opts:
            v = o['value']
            notes = [n for n, true in ((_('current'), v == current), (_('pending'), v == value and v != current),
                                       (_('default'), o['default']), (_('hidden'), suppressed is True)) if true]
            mark = self.g['full'] if v == value else self.g['empty']
            attr = 'pending' if v == value and v != current else 'value' if v == value else 'text'
            segs = [(mark + ' ', attr), (o['label'] or f'0x{v:x}', attr)]
            if notes:
                segs.append((' ' + ', '.join(notes), 'muted'))
            if v != current and ds2501.risk(q, v, self.version):
                segs.append((f" {self.g['alert']}", 'danger'))
            cells.append(segs)
        return [('blank',), ('section', _('Possible choices ({n})').format(n=len(opts))), ('grid', cells)]

    def _notes(self, q, line):
        """What to know before changing this setting, in plain words."""
        res = []
        alert, bullet = self.g['alert'], self.g['bullet']
        if 'flags' not in q:
            res.append(('bullet', '?', _('BIOS flags unknown: the catalog was built before they were recorded. '
                                         'Build it again with the catalog command to see them.'), 'muted'))
        else:
            if q['flags'] & hii.READ_ONLY:
                res.append(('bullet', bullet, _('Read-only: the BIOS does not let this setting change.'), 'text'))
            if q['flags'] & hii.CALLBACK:
                res.append(('bullet', alert, _('Setting with a callback: in the BIOS screen, changing it runs '
                                               'driver code, which may change others. The tool writes only this '
                                               'one.'), 'pending'))
            if q['flags'] & hii.RESET_REQUIRED:
                res.append(('bullet', bullet, _('The BIOS asks for a reboot after it is changed.'), 'text'))
        if cbs.copied_to_apcb(q, self.version):
            res.append(('bullet', alert, _('Copied into the APCB: no effect until the checksum is computed again '
                                           '(command "apcb-checksum --update --apply").'), 'pending'))
        red = ds2501.risk(q, self.s.value(q), self.version) if self.s.is_pending(q) else None
        red = red or next((ds2501.risk(q, o['value'], self.version) for o in q.get('options', [])
                           if ds2501.risk(q, o['value'], self.version)), None)
        if red is None and q['type'] == 'NUMERIC' and not q.get('options'):
            red = ds2501.risk(q, -1, self.version) or next(
                (ds2501.risk(q, v, self.version) for e in ds2501.RED_LIST if e.values
                 for v in e.values if ds2501.risk(q, v, self.version)), None)
        if red:
            res.append(('bullet', alert, _('Red list: {reason}').format(reason=_(red.reason)), 'danger'))
            res.append(('bullet', ' ', _('Possible way back: {recovery}').format(recovery=_(red.recovery)), 'muted'))
        if line.suppressed is True and self.show_hidden:
            res.append(('bullet', bullet, _('Hidden by the BIOS in the current state: shown because the c key shows '
                                            'hidden settings.'), 'muted'))
        elif line.suppressed is None:
            res.append(('bullet', '?', _('Perhaps hidden by the BIOS: the condition depends on a variable the '
                                         'operating system does not see.'), 'muted'))
        if line.grayed is None:
            res.append(('bullet', '?', _('Perhaps grayed out by the BIOS: a condition the tool cannot evaluate.'),
                        'muted'))
        return res

    def _element_sheet(self, line):
        el = line.element or {}
        res = [('title', line.text or _('(untitled)')), ('blank',)]
        help_ = _clean(el.get('help'))
        if help_ and not help_.startswith('#'):
            res.append(('text', help_))
        if line.kind == 'ref':
            res += [('blank',), ('text', _('Enter to open this menu.') if line.target is not None
                                 else _('Reference to a form not found in the image.'), 'muted')]
        elif line.kind == 'text' and line.value == _runtime():
            res += [('blank',), ('text', _('Value filled by the driver when the BIOS shows this screen: neither the '
                                         'image nor the memory of the BIOS holds it.'), 'muted')]
        elif line.kind == 'text' and line.value:
            res += [('blank',), ('kv', _('Value'), line.value)]
        elif line.kind == 'subtitle':
            res.append(('text', _('Section title.'), 'muted'))
        if line.suppressed is None or line.grayed is None:
            res += [('blank',), ('text', _('Display subject to a condition the tool cannot evaluate.'), 'muted')]
        return res

    def _help_text(self, line):
        """The sheet as plain text, one line per paragraph."""
        res = []
        for segs in self._render(self._sheet(line), 400):
            res.append(''.join(t for t, _a in segs).strip())
        return res

    def _keys_help(self):
        return [('title', _('The keys')), ('blank',), ('section', _('Moving')),
                ('kv', '↑ ↓  j k', _('choose a line')), ('kv', _('Page ↑ ↓'), _('a page up or down')),
                ('kv', _('Home, End'), _('first or last line')),
                ('kv', _('Enter, →'), _('open a menu, or choose the value of a setting')),
                ('kv', _('Esc, ←'), _('back to the previous menu')),
                ('blank',), ('section', _('Reading')),
                ('kv', 'i', _('read the whole sheet of the selected setting')),
                ('kv', '/', _('search a setting by its prompt, its help or its identifier')),
                ('kv', 'c', _('also show the settings the BIOS hides (marked c)')),
                ('blank',), ('section', _('Changing')),
                ('kv', 'u', _('undo the pending change of the selected setting')),
                ('kv', 'F10, s', _('sum up the changes; with --write, write them')),
                ('kv', 'q', _('back to the home screen') if self.from_home else _('quit')),
                ('blank',), ('section', _('The marks')),
                ('kv', self.g['pending'], _('change pending, not written yet'), 'pending'),
                ('kv', 'c', _('setting the BIOS hides in the current state')),
                ('kv', '?', _('condition the tool cannot evaluate')),
                ('blank',),
                ('text', _('Nothing is written while browsing. F10 sums up the changes; in write mode, it asks for '
                           'confirmation, backs up the variables, writes, then reads back.'), 'muted')]

    # --- Actions -------------------------------------------------------------------------
    def change(self, i):
        q = self.s.questions[i]
        r = self.s.refusal(q, self.show_hidden)
        if r:
            self.say(_('Not changeable: {reason}').format(reason=r), 'pending')
            return
        if q['type'] == 'NUMERIC' and not q.get('options'):
            text = self._input(_('{prompt} ({min} to {max}, step {step}): ').format(
                prompt=q['prompt'], min=q['min'], max=q['max'], step=q['step']))
            if not text:
                return
            try:
                v = int(text, 0)
            except ValueError:
                self.say(_('"{text}" is not a number').format(text=text), 'pending')
                return
        else:
            opts = self.s.visible_options(q, self.show_hidden)
            if not opts:
                self.say(_('No visible option'), 'pending')
                return
            current, value = self.s.current_value(q), self.s.value(q)
            lines = []
            for o, suppressed in opts:
                notes = [n for n, true in ((_('current'), o['value'] == current), (_('default'), o['default']),
                                           (_('hidden'), suppressed is True), ('?', suppressed is None)) if true]
                if o['value'] != current and ds2501.risk(q, o['value'], self.version):
                    notes.append(_('red list'))
                lines.append(o['label'] + (f"   ({', '.join(notes)})" if notes else ''))
            start = next((k for k, (o, _s) in enumerate(opts) if o['value'] == value), 0)
            k = self._box(q['prompt'] or q['id'], lines, choice=True, cursor=start)
            if k is None:
                return
            v = opts[k][0]['value']
        r = self.s.change(q, v, self.show_hidden)
        if r:
            self.say(r, 'pending')
        elif self.s.is_pending(q):
            self.say(_('{prompt}: {value} pending (F10 to sum up)').format(prompt=q['prompt'], value=describe(q, v)),
                     'pending')
        else:
            self.say(_('{prompt}: back to the current value').format(prompt=q['prompt']))

    def _effect(self, questions):
        """When these settings take effect: returns (lines, settings copied into the APCB)."""
        apcb = [q for q in questions if cbs.copied_to_apcb(q, self.version)]
        if not apcb:
            return [_('Takes effect at the next boot.')], apcb
        lines = [_('Copied into the APCB, no effect until "apcb-checksum --update --apply":')]
        lines += [f"  {q['prompt'] or q['id']}" for q in apcb]
        if len(apcb) < len(questions):
            lines.append(_('The other settings: take effect at the next boot.'))
        return lines, apcb

    def _warnings(self, changes, reds):
        """Lines of the F10 summary: red list, callbacks, unknown flags."""
        res = []
        if ds2501.out_of_scope(self.version):
            res += [''] + self._wrap('! ' + _('The red list only applies to {version}; under the BIOS {bios!r}, no '
                                              'dangerous setting is flagged.').format(
                                                  version=ds2501.BIOS_VERSION, bios=self.version))
        if reds:
            res += ['', '! ' + _('Red list ({version}): the machine may no longer boot or be reachable.').format(
                version=ds2501.BIOS_VERSION)]
            for q, _a, _n, e in reds:
                res += [(x, 'box_danger') for x in self._wrap(f"{q['prompt'] or q['id']}: {_(e.reason)}", '  ')]
                res += self._wrap(_('Possible way back: {recovery}').format(recovery=_(e.recovery)), '    ')
        callbacks = [q['prompt'] or q['id'] for q, _a, _n in changes if q.get('flags', 0) & hii.CALLBACK]
        if callbacks:
            res += [''] + [(x, 'box_pending') for x in self._wrap(
                _('Settings with a callback (CALLBACK): in the BIOS screen, changing them runs driver code, which '
                  'may change others; the tool writes only these: {names}.').format(names=', '.join(callbacks)))]
        if any('flags' not in q for q, _a, _n in changes):
            res += ['', _('Flags unknown: build the catalog again to see the settings with a callback.')]
        return res

    def _way_back(self, reds):
        """For the red list changes written: restoring assumes that the machine boots and stays
        reachable, and the other way back of each."""
        if not reds:
            return []
        res = ['', '! ' + _('Red list: restoring this backup assumes that the machine boots'),
               '! ' + _('and stays reachable. Otherwise, other way back:')]
        for q, _a, _n, e in reds:
            res += self._wrap(f"{q['prompt'] or q['id']}: {_(e.recovery)}", '  ')
        return res

    def _backup_warning(self, folder):
        kind = efivars.volatile(folder)
        if not kind:
            return []
        return ['', '! ' + _('The backups are on a memory filesystem ({kind}): they will not survive a reboot.').format(
            kind=kind)]

    def save(self):
        changes = self.s.changes()
        if not changes:
            self.say(_('No change pending'))
            return
        reds = self.s.risks()
        red_keys = {Session.key(q) for q, _a, _n, _e in reds}
        arrow = ' → ' if self.unicode else ' -> '
        lines = [f"{'! ' if Session.key(q) in red_keys else ''}{q['prompt']}: {describe(q, a)}{arrow}"
                 f"{describe(q, n)}   ({q['id']})" for q, a, n in changes]
        lines += self._warnings(changes, reds)
        if not self.write:
            self._box(_('Pending changes (read-only)'),
                      lines + ['', (_('Started read-only: run again with --write to write.'), 'box_muted'),
                               (_('Any key to go back.'), 'box_muted')])
            return
        effect, apcb = self._effect([q for q, _a, _n in changes])
        title = _('Write {n} change(s) to the BIOS?').format(n=len(changes))
        details = lines + ['', _('The variables are backed up first.')] + effect
        if efivars.volatile(self.backups or '.'):
            details += self._backup_warning(self.backups)
        if not (self._confirm_word(title, details) if reds else self._confirm(title, details, tone='pending')):
            self.say(_('Nothing is written'))
            return
        try:
            folder, report = self.s.apply(self.backups, accept_risk=bool(reds))
        except PartialWrite as err:
            written = ', '.join(name for name, _g in err.written) or _('none')
            written_effect = self._effect([q for q, _a, _n in changes if (q['variable'], q['guid']) in err.written])[0]
            self._box(_('Failure while writing'),
                      [str(err), '', _('Variables written: {names}').format(names=written),
                       _('Their changes are no longer pending; those of the others still are.'),
                       _('Backup: {folder}').format(folder=err.backup)]
                      + (written_effect if err.written else [])
                      + self._way_back([r for r in reds if (r[0]['variable'], r[0]['guid']) in err.written])
                      + [_('Any key to go back.')], tone='danger')
            self.say(_('Write interrupted. Variables written: {names}').format(names=written), 'danger')
            return
        except (efivars.VariableError, OSError) as err:
            self._box(_('Failure'), [str(err), '', _('Nothing is written.'), _('Any key to go back.')], tone='danger')
            return
        self._box(_('Written and read back'),
                  [(_('{name}: {n} byte(s) changed').format(name=n, n=k), 'box_success') for n, _g, k in report]
                  + ['', _('Backup: {folder}').format(folder=folder)] + self._backup_warning(folder) + effect
                  + self._way_back(reds) + [_('Any key to go back.')])
        self.say(_('Written. For the settings copied into the APCB: apcb-checksum --update --apply.') if apcb
                 else _('Written. Check the effect at the next boot.'), 'success')

    def search(self):
        pattern = self._input(_('Search: '))
        if not pattern:
            return
        res = self.s.search(pattern)
        if not res:
            self.say(_('Nothing for "{pattern}"').format(pattern=pattern), 'pending')
            return
        self.pages.append({'kind': 'search', 'pattern': pattern, 'results': res, 'cursor': 0, 'top': 0})

    def loop(self):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self.e.keypad(True)
        while True:
            self.draw()
            page = self.pages[-1]
            lines = self._lines(page)
            sel = [k for k, line in enumerate(lines) if line.selectable]
            t = self.e.getch()
            if t == curses.KEY_RESIZE:
                continue
            self.say('')
            h, _w = self.e.getmaxyx()
            current = lines[page['cursor']] if lines and page['cursor'] < len(lines) else None
            if t in (curses.KEY_DOWN, ord('j')) and sel:
                page['cursor'] = next((k for k in sel if k > page['cursor']), page['cursor'])
            elif t in (curses.KEY_UP, ord('k')) and sel:
                page['cursor'] = next((k for k in reversed(sel) if k < page['cursor']), page['cursor'])
            elif t == curses.KEY_NPAGE and sel:
                target = page['cursor'] + (h - 7)
                page['cursor'] = next((k for k in sel if k >= target), sel[-1])
            elif t == curses.KEY_PPAGE and sel:
                target = page['cursor'] - (h - 7)
                page['cursor'] = next((k for k in reversed(sel) if k <= target), sel[0])
            elif t == curses.KEY_HOME and sel:
                page['cursor'] = sel[0]
            elif t == curses.KEY_END and sel:
                page['cursor'] = sel[-1]
            elif t in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT) and sel:
                line = lines[page['cursor']]
                if line.kind == 'ref' and line.target is not None:
                    self.pages.append({'kind': 'form', 'formset': line.target[0], 'fid': line.target[1],
                                       'cursor': 0, 'top': 0})
                elif line.question is not None:
                    self.change(line.question)
            elif t in (27, curses.KEY_LEFT, curses.KEY_BACKSPACE, 127, 8):
                if len(self.pages) > 1:
                    self.pages.pop()
            elif t == ord('/'):
                self.search()
            elif t == ord('i') and current is not None:
                self._reader(_('Help'), self._sheet(current))
            elif t in (ord('?'), curses.KEY_F1):
                self._reader(_('Keys'), self._keys_help())
            elif t == ord('c'):
                self.show_hidden = not self.show_hidden
                self.say(_('Hidden settings: shown (marked c)') if self.show_hidden else _('Hidden settings: masked'))
            elif t == ord('u') and sel:
                line = lines[page['cursor']]
                if line.question is not None:
                    self.s.cancel(self.s.questions[line.question])
                    self.say(_('Change undone'))
            elif t in (curses.KEY_F10, ord('s')):
                self.save()
            elif t == ord('q'):
                n = len(self.s.changes())
                if not n or self._confirm(_('Quit without writing?') if not self.from_home
                                          else _('Back to the home screen without writing?'),
                                          [_('{n} change(s) will be lost.').format(n=n)], tone='pending'):
                    return


class Home(Screen):
    """The first screen: read the machine's chip, or open a file."""

    def __init__(self, screen, ev, write, backups):
        super().__init__(screen)
        self.ev, self.write, self.backups = ev, write, backups
        self.identity = efivars.machine_identity()
        self.chip = sources.chip_unavailable()
        self.cursor = 0 if not self.chip else 1
        parent = os.path.dirname(os.path.abspath(backups)) if backups else ''
        self.folder = parent if parent and os.path.isdir(parent) else os.getcwd()

    def _actions(self):
        return (('chip', _('Read the BIOS of this motherboard'),
                 _('Reads the chip through memory (/dev/mem), twice, then decodes its menus. Nothing is written, '
                   'neither to the BIOS nor to the disk.')),
                ('file', _('Open a file…'),
                 _('A BIOS image (.bin, .rom) or a catalog (.json) built earlier.')),
                ('quit', _('Quit'), ''))

    # --- Drawing ---------------------------------------------------------------------------
    def _mode_badge(self):
        return (_('WRITE'), 'badge_write') if self.write else (_('READ-ONLY'), 'badge_read')

    def _background(self, description=''):
        self.e.erase()
        self.e.bkgd(' ', self.t['background'])
        self._header(description or _('the BIOS settings, from Linux'), [self._mode_badge()])

    def draw(self):
        h, w = self.e.getmaxyx()
        self._background()
        if h < 16 or w < 56:
            self._put(2, 1, _('Window too small (56 × 16 at least)'), self.t['danger'])
            self._footer([('q', _('quit'))])
            self.e.refresh()
            return
        cw = min(w - 4, 78)
        for logo, details in ((True, True), (False, True), (False, False)):
            lines = self._render(self._content(cw - 6, logo, details), cw - 6)
            if len(lines) + 4 <= h - 3:
                break
        ch = min(h - 3, len(lines) + 4)
        y0, x0 = max(1, (h - 1 - ch) // 2), (w - cw) // 2
        self._shadow(y0, x0, ch, cw)
        self._frame(y0, x0, ch, cw, attr='frame_active')
        for k, segs in enumerate(lines[:ch - 4]):
            selected = any(a == 'selected' for _t, a in segs)
            self._segments(y0 + 2 + k, x0 + 3, segs, cw - 6, 'selected' if selected else 'background')
        self._message_line(h - 2)
        self._footer([(self._arrows(), _('choose')), (_('Enter'), _('confirm')), ('1 2 3', _('shortcuts')),
                      ('q', _('quit'))])
        self.e.refresh()

    def _logo(self):
        if not self.unicode:
            return [[('[BIOS]', 'accent'), ('   bios-settings', 'accent')],
                    [('         ' + _('The BIOS settings, from Linux'), 'muted')]]
        return [[(' ┌┴┴┴┴┴┴┐ ', 'frame_active')],
                [('─┤', 'frame_active'), (' BIOS ', 'accent'), ('├─', 'frame_active'), ('   bios-settings', 'accent')],
                [(' └┬┬┬┬┬┬┘ ', 'frame_active'), ('   ' + _('The BIOS settings, from Linux'), 'muted')]]

    def _content(self, width, logo=True, details=True):
        m = self.identity
        board = ' '.join(x for x in (m.get('board_vendor'), m.get('board_name'), m.get('product_name'))
                         if x and x != 'Default string') or _('unknown')
        vendor = m.get('bios_vendor') or ''
        if 'American Megatrends' in vendor:
            vendor = 'AMI'
        bios = ' '.join(x for x in (m.get('bios_version'),
                                    m.get('bios_date') and _('of {date}').format(date=m['bios_date']),
                                    vendor and f'({vendor})') if x) or _('unknown')
        res = [('line', s) for s in self._logo()] + [('blank',)] if logo else []
        res += [('section', _('This machine')), ('kv', _('Board'), board), ('kv', 'BIOS', bios)]
        if self.write:
            res.append(('kv', _('Mode'), _('write: F10 writes to the BIOS, after confirmation'), 'danger'))
        else:
            res.append(('kv', _('Mode'), _('read-only: nothing will be written'), 'success'))
            res.append(('kv', '', _('to be able to write, run again with --write'), 'muted'))
        res += [('blank',), ('section', _('What do you want to do?'))]
        for k, (code, title, detail) in enumerate(self._actions()):
            selected = k == self.cursor
            unavailable = code == 'chip' and self.chip
            a = 'selected' if selected else ('muted' if unavailable else 'text')
            segs = [(f" {self.g['link'] if selected else ' '} {k + 1}  ", a), (title, a)]
            segs.append((' ' * max(0, width - sum(len(t) for t, _a in segs)), a))
            res.append(('line', segs))
            if unavailable:
                res.append(('line', [('      ', 'background'),
                                     (self._cut(_('Unavailable: {reason}').format(reason=self.chip), width - 6),
                                      'pending')]))
            elif detail and details:
                for piece in textwrap.wrap(detail, width - 6):
                    res.append(('line', [('      ', 'background'), (piece, 'muted')]))
            if details:
                res.append(('blank',))
        return res

    # --- Loading ---------------------------------------------------------------------------
    def _progress(self, title):
        def f(step):
            self._panel(title, [step + self.g['ellipsis']])
        return f

    def _load(self, title, function):
        """Runs function(progress); returns its result, or None after showing the error."""
        try:
            return function(self._progress(title))
        except sources.SourceError as e:
            self._box(_('Impossible'), [str(e), '', _('Any key to go back.')], tone='danger')
        except Exception as e:  # noqa: BLE001 - any file can make the decoding fail
            self._box(_('Decoding failed'), [f'{type(e).__name__}: {e}', '', _('Any key to go back.')], tone='danger')
        return None

    def _read_chip(self):
        def f(progress):
            img = sources.read_chip(progress=progress)
            return sources.catalog_from_image(img, sources.CHIP, progress)
        return self._load(_('Reading the BIOS'), f)

    def _browse(self, cat):
        mismatch = sources.catalog_mismatch(cat, self.ev)
        write = self.write
        if mismatch and write:
            self._box(_('Writing impossible'), self._wrap(mismatch) + ['', _('The menus open read-only.'),
                                                                      _('Any key to continue.')], tone='pending')
            write = False
        if mismatch:
            message = _('WARNING: {problem}').format(problem=mismatch)
        else:
            self._progress(_('Preparing'))(_('Texts filled by the BIOS at boot'))
            message = sources.bios_texts(cat, self.ev)
        try:
            session = Session(cat, self.ev)
        except Exception as e:  # noqa: BLE001
            self._box(_('Catalog unusable'), [f'{type(e).__name__}: {e}', '', _('Any key to go back.')], tone='danger')
            return
        Menus(self.e, session, write, self.backups, message, source=sources.describe_origin(cat), from_home=True,
              warning=bool(mismatch)).loop()
        self.say('')

    # --- Browsing the files ----------------------------------------------------------------
    def _entries(self, folder, everything):
        dirs, files = [], []
        with os.scandir(folder) as it:
            for e in it:
                if not everything and e.name.startswith('.'):
                    continue
                try:
                    is_dir = e.is_dir()
                except OSError:
                    is_dir = False
                if is_dir:
                    dirs.append((e.name + '/', e.path, True, None, ''))
                    continue
                kind = FILE_KINDS.get(os.path.splitext(e.name)[1].lower())
                if kind is None and not everything:
                    continue
                try:
                    size = e.stat().st_size
                except OSError:
                    size = None
                files.append((e.name, e.path, False, size, _kind_name(kind)))
        key = lambda x: x[0].lower()  # noqa: E731
        res = sorted(dirs, key=key) + sorted(files, key=key)
        parent = os.path.dirname(folder.rstrip('/')) or '/'
        if folder != '/':
            res.insert(0, ('..', parent, True, None, _('parent folder')))
        return res

    def _pick_file(self):
        """Choose a file; returns its path, or None."""
        cursor, top, everything = 0, 0, False
        entries, error = None, ''
        while True:
            if entries is None:
                try:
                    entries, error = self._entries(self.folder, everything), ''
                except OSError as e:
                    entries, error = ([('..', os.path.dirname(self.folder.rstrip('/')) or '/', True, None,
                                        _('parent folder'))], e.strerror or str(e))
                cursor = min(cursor, len(entries) - 1)
            h, w = self.e.getmaxyx()
            self._background(_('open a BIOS image or a catalog'))
            y0, hh = 2, h - 4
            visible = hh - 4
            cursor = max(0, min(cursor, len(entries) - 1))
            top = max(min(top, cursor), cursor - visible + 1, 0)
            n_files = sum(1 for x in entries if not x[2])
            self._frame(y0, 1, hh, w - 2, _('Open a file'), attr='frame_active',
                        bottom=(_('{n} file(s)') if everything else _('{n} file(s) recognized')).format(n=n_files))
            path = self.folder
            if len(path) > w - 8:
                path = self.g['ellipsis'] + path[-(w - 8 - len(self.g['ellipsis'])):]
            self._word(y0 + 1, 4, path, self.t['accent'])
            if error:
                self._word(y0 + 1, 4 + len(path) + 2, self._cut(error, w - len(path) - 10), self.t['danger'])
            iw = w - 6
            for k in range(top, min(len(entries), top + visible)):
                name, _p, is_dir, size, kind = entries[k]
                selected = k == cursor
                y = y0 + 3 + k - top
                self._put(y, 3, '', self.t['selected' if selected else 'background'], iw)
                a_name = 'selected' if selected else ('link' if is_dir else 'text' if kind else 'muted')
                a_detail = 'selected_muted' if selected else 'muted'
                start = self._word(y, 4, (self.g['link'] + ' ') if is_dir else '  ', self.t[a_name])
                right = f'{_size(size):>10}  {kind:<14}' if not is_dir else f'{kind:<14}'
                self._word(y, start, self._cut(name, iw - len(right) - 4), self.t[a_name])
                self._word(y, 3 + iw - len(right) - 1, right, self.t[a_detail])
            if not [x for x in entries if x[0] != '..']:
                self._word(y0 + 3 + len(entries), 6, _('No recognized file here ("." shows everything).'),
                           self.t['muted'])
            self._scrollbar(y0 + 3, w - 2, visible, len(entries), top)
            self._message_line(h - 2)
            self._footer([(_('Enter'), _('open')), ('⌫' if self.unicode else _('Backspace'), _('parent folder')),
                          ('/', _('type a path')), ('~', _('home folder')),
                          ('.', _('filter') if everything else _('show everything')), (_('Esc'), _('home'))])
            self.e.refresh()
            t = self.e.getch()
            self.say('')
            if t == curses.KEY_RESIZE:
                continue
            if t in (curses.KEY_DOWN, ord('j')):
                cursor += 1
            elif t in (curses.KEY_UP, ord('k')):
                cursor -= 1
            elif t == curses.KEY_NPAGE:
                cursor += visible - 1
            elif t == curses.KEY_PPAGE:
                cursor -= visible - 1
            elif t == curses.KEY_HOME:
                cursor = 0
            elif t == curses.KEY_END:
                cursor = len(entries) - 1
            elif t in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT) and entries:
                name, path, is_dir, _s, _k = entries[cursor]
                if not is_dir:
                    return path
                old = os.path.basename(self.folder.rstrip('/'))
                self.folder, entries, cursor, top = os.path.abspath(path), None, 0, 0
                if name == '..':
                    try:
                        cursor = [x[0] for x in self._entries(self.folder, everything)].index(old + '/')
                    except (OSError, ValueError):
                        cursor = 0
            elif t in (curses.KEY_BACKSPACE, 127, 8, curses.KEY_LEFT):
                self.folder, entries, cursor, top = os.path.dirname(self.folder.rstrip('/')) or '/', None, 0, 0
            elif t == ord('~'):
                self.folder, entries, cursor, top = os.path.expanduser('~'), None, 0, 0
            elif t == ord('.'):
                everything, entries = not everything, None
            elif t == ord('/'):
                text = self._input(_('Path: '), 255)
                if not text:
                    continue
                path = os.path.abspath(os.path.join(self.folder, os.path.expanduser(text)))
                if os.path.isdir(path):
                    self.folder, entries, cursor, top = path, None, 0, 0
                elif os.path.isfile(path):
                    return path
                else:
                    self.say(_('Not found: {path}').format(path=path), 'pending')
            elif t in (27, ord('q')):
                return None

    def _open(self):
        while True:
            path = self._pick_file()
            if path is None:
                return
            cat = self._load(_('Opening {name}').format(name=os.path.basename(path)),
                             lambda progress: sources.open_file(path, progress))
            if cat is not None:
                self._browse(cat)
                return

    # --- Loop -----------------------------------------------------------------------------------
    def loop(self):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self.e.keypad(True)
        actions = self._actions()
        while True:
            self.draw()
            t = self.e.getch()
            self.say('')
            choice = None
            if t in (curses.KEY_DOWN, ord('j')):
                self.cursor = min(len(actions) - 1, self.cursor + 1)
            elif t in (curses.KEY_UP, ord('k')):
                self.cursor = max(0, self.cursor - 1)
            elif t in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT):
                choice = actions[self.cursor][0]
            elif ord('1') <= t < ord('1') + len(actions):
                self.cursor = t - ord('1')
                choice = actions[self.cursor][0]
            elif t in (27, ord('q')):
                return
            if choice == 'quit':
                return
            if choice == 'chip':
                if self.chip:
                    self.say(_('Reading the chip impossible: {reason}').format(reason=self.chip), 'pending')
                    continue
                cat = self._read_chip()
                if cat is not None:
                    self._browse(cat)
            elif choice == 'file':
                self._open()


def _locale():
    """A UTF-8 locale if possible; otherwise stay in ASCII, without crashing."""
    for name in ('', 'C.UTF-8', 'C.utf8', 'en_US.UTF-8', 'en_US.utf8'):
        try:
            locale.setlocale(locale.LC_ALL, name)
            if 'utf' in (locale.getpreferredencoding(False) or '').lower():
                return
        except locale.Error:
            continue
    try:
        locale.setlocale(locale.LC_ALL, 'C')
    except locale.Error:
        pass


def _start():
    _locale()
    os.environ.setdefault('ESCDELAY', '25')


def launch(cat, ev, write=False, backups=None, message='', source='', warning=False):
    """The menus of a catalog already loaded (browse CATALOG)."""
    _start()
    session = Session(cat, ev)
    curses.wrapper(lambda screen: Menus(screen, session, write, backups, message, source=source,
                                        warning=warning).loop())


def home(ev, write=False, backups=None):
    """The home screen: read the machine's chip, or open a file."""
    _start()
    curses.wrapper(lambda screen: Home(screen, ev, write, backups).loop())
