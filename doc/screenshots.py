#!/usr/bin/env python3
"""Make the screenshots of the README.

The interface runs in a private tmux server, read-only (never `--write`), and each screen
is captured with its colours and turned into an SVG: sharp at any size, a few kilobytes,
and the text stays selectable.

    python3 doc/screenshots.py CATALOG [--tmux PATH] [--out doc/images]

CATALOG must be the one of the DS2501 (the key sequences follow its menus). Nothing can be
written: the tool reads the UEFI variables and, as root on the machine, the menu database
the BIOS leaves in memory, as `browse` does without `--write`.
"""
import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# One screen: the arguments of the tool, the size of the terminal, then the steps. A step
# is ('keys', [...]) for tmux key names, ('type', text) for literal text, or
# ('until', text) to wait for a text on the screen.
_TO_GFX = [('until', 'AMD CBS'), ('keys', ['Down'] * 7 + ['Enter']), ('until', 'NBIO Common'),
           ('keys', ['Down'] * 3 + ['Enter']), ('until', 'GFX Configuration'),
           ('keys', ['Down'] * 4 + ['Enter']), ('until', 'iGPU Configuration')]
_PENDING = _TO_GFX + [('keys', ['Enter']), ('until', 'UMA_AUTO'), ('keys', ['Up', 'Up', 'Enter']),
                      ('until', 'UMA Frame buffer Size')]
SCREENS = {
    'browse': (['browse', '{catalog}'], (118, 36), _PENDING),
    'home': ([], (100, 28), [('until', 'Quit')]),
    'summary': (['browse', '{catalog}'], (118, 36), _PENDING + [('keys', ['F10']), ('until', '→')]),
    'search': (['browse', '{catalog}'], (118, 36),
               [('until', 'AMD CBS'), ('keys', ['/']), ('type', 'uma'), ('keys', ['Enter']),
                ('until', 'UMA Frame'), ('keys', ['Down'])]),
}

# The colours of xterm's 256-colour palette.
_BASE16 = ['000000', 'cd0000', '00cd00', 'cdcd00', '0000ee', 'cd00cd', '00cdcd', 'e5e5e5',
           '7f7f7f', 'ff0000', '00ff00', 'ffff00', '5c5cff', 'ff00ff', '00ffff', 'ffffff']


def xterm(n):
    if n < 16:
        return '#' + _BASE16[n]
    if n < 232:
        n -= 16
        level = [0, 95, 135, 175, 215, 255]
        return '#%02x%02x%02x' % (level[n // 36], level[n // 6 % 6], level[n % 6])
    v = 8 + 10 * (n - 232)
    return '#%02x%02x%02x' % (v, v, v)


FG, BG = xterm(252), xterm(234)  # the text and background of the interface


def parse(capture, width, height):
    """The screen as rows of cells (char, fg, bg, bold), from `tmux capture-pane -e`."""
    rows = []
    for line in capture.split('\n')[:height]:
        fg, bg, bold, rev = None, None, False, False
        cells = []
        for part in re.split(r'(\x1b\[[0-9;]*m)', line):
            if part.startswith('\x1b['):
                codes = [int(c) if c else 0 for c in part[2:-1].split(';')]
                i = 0
                while i < len(codes):
                    c = codes[i]
                    if c == 0:
                        fg, bg, bold, rev = None, None, False, False
                    elif c == 1:
                        bold = True
                    elif c == 22:
                        bold = False
                    elif c == 7:
                        rev = True
                    elif c == 27:
                        rev = False
                    elif c in (38, 48) and i + 2 < len(codes) and codes[i + 1] == 5:
                        if c == 38:
                            fg = codes[i + 2]
                        else:
                            bg = codes[i + 2]
                        i += 2
                    elif c == 39:
                        fg = None
                    elif c == 49:
                        bg = None
                    elif 30 <= c <= 37 or 90 <= c <= 97:
                        fg = c - 30 if c < 90 else c - 82
                    elif 40 <= c <= 47 or 100 <= c <= 107:
                        bg = c - 40 if c < 100 else c - 92
                    i += 1
                continue
            for ch in part:
                if ch == '\t':  # curses moves the cursor with tabs; tmux gives them back
                    cells += [(' ', FG, BG, False)] * (8 - len(cells) % 8)
                    continue
                f = xterm(fg) if fg is not None else FG
                b = xterm(bg) if bg is not None else BG
                if rev:
                    f, b = b, f
                cells.append((ch, f, b, bold))
        cells += [(' ', FG, BG, False)] * (width - len(cells))
        rows.append(cells[:width])
    while len(rows) < height:
        rows.append([(' ', FG, BG, False)] * width)
    return rows


CW, CH, FS = 8.4, 18.0, 13.6     # cell width, cell height, font size
PAD, BAR = 14, 30                # margin around the screen, height of the title bar
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"
# Box drawing, drawn as lines so that frames join whatever the font: (up, down, left, right).
_LINES = {'─': (0, 0, 1, 1), '│': (1, 1, 0, 0), '┌': (0, 1, 0, 1), '┐': (0, 1, 1, 0),
          '└': (1, 0, 0, 1), '┘': (1, 0, 1, 0), '├': (1, 1, 0, 1), '┤': (1, 1, 1, 0),
          '┬': (0, 1, 1, 1), '┴': (1, 0, 1, 1), '┼': (1, 1, 1, 1)}
_ROUND = {'╭': (0, 1, 0, 1), '╮': (0, 1, 1, 0), '╰': (1, 0, 0, 1), '╯': (1, 0, 1, 0)}


def _f(v):
    return ('%.2f' % v).rstrip('0').rstrip('.')


def svg(rows, title):
    h, w = len(rows), len(rows[0])
    W, H = 2 * PAD + w * CW, BAR + 2 * PAD + h * CH
    x0, y0 = PAD, BAR + PAD
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" viewBox="0 0 %s %s" '
           'role="img" aria-label="%s">' % (_f(W), _f(H), _f(W), _f(H), html.escape(title)),
           '<title>%s</title>' % html.escape(title),
           '<rect width="100%%" height="100%%" rx="10" fill="%s"/>' % BG,
           '<rect width="100%%" height="%d" rx="10" fill="#2b2b2b"/>' % BAR,
           '<rect y="%d" width="100%%" height="10" fill="#2b2b2b"/>' % (BAR - 10)]
    for i, c in enumerate(('#ff5f57', '#febc2e', '#28c840')):
        out.append('<circle cx="%d" cy="%d" r="6" fill="%s"/>' % (20 + 20 * i, BAR // 2, c))
    out.append('<text x="%s" y="%d" fill="#9a9a9a" font-family="%s" font-size="12" '
               'text-anchor="middle">%s</text>' % (_f(W / 2), BAR // 2 + 4, html.escape(FONT, quote=True),
                                                    html.escape(title)))
    # Backgrounds, merged along each row.
    for r, cells in enumerate(rows):
        c = 0
        while c < w:
            b = cells[c][2]
            e = c
            while e < w and cells[e][2] == b:
                e += 1
            if b != BG:
                out.append('<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (
                    _f(x0 + c * CW), _f(y0 + r * CH), _f((e - c) * CW), _f(CH), b))
            c = e
    # Lines.
    paths = {}
    for r, cells in enumerate(rows):
        for c, (ch, f, b, bold) in enumerate(cells):
            cx, cy = x0 + c * CW + CW / 2, y0 + r * CH + CH / 2
            left, top = x0 + c * CW, y0 + r * CH
            d = paths.setdefault(f, [])
            if ch in _LINES:
                u, dn, l, rt = _LINES[ch]
                if u or dn:
                    d.append('M%s %sV%s' % (_f(cx), _f(top if u else cy), _f(top + CH if dn else cy)))
                if l or rt:
                    d.append('M%s %sH%s' % (_f(left if l else cx), _f(cy), _f(left + CW if rt else cx)))
            elif ch in _ROUND:
                u, dn, l, rt = _ROUND[ch]
                rad = CW / 2
                ys = top if u else top + CH
                xe = left if l else left + CW
                d.append('M%s %sV%sQ%s %s %s %sH%s' % (
                    _f(cx), _f(ys), _f(cy - rad if u else cy + rad), _f(cx), _f(cy),
                    _f(cx - rad if l else cx + rad), _f(cy), _f(xe)))
    for f, d in paths.items():
        if d:
            out.append('<path d="%s" stroke="%s" stroke-width="1.2" fill="none"/>' % (''.join(d), f))
    # Text: each word on its cell, stretched to its exact width.
    out.append('<g font-family="%s" font-size="%s" xml:space="preserve">' % (html.escape(FONT, quote=True), _f(FS)))
    for r, cells in enumerate(rows):
        y = y0 + r * CH + CH * 0.72
        c = 0
        while c < w:
            ch, f, b, bold = cells[c]
            if ch == ' ' or ch in _LINES or ch in _ROUND:
                c += 1
                continue
            e = c
            word = ''
            while (e < w and cells[e][0] != ' ' and cells[e][0] not in _LINES and cells[e][0] not in _ROUND
                   and cells[e][1] == f and cells[e][3] == bold and (ord(cells[e][0]) < 128) == (ord(ch) < 128)):
                word += cells[e][0]
                e += 1
                if ord(ch) >= 128:
                    break
            attrs = ' font-weight="bold"' if bold else ''
            if len(word) > 1:
                attrs += ' textLength="%s" lengthAdjust="spacingAndGlyphs"' % _f(len(word) * CW)
            out.append('<text x="%s" y="%s" fill="%s"%s>%s</text>' % (
                _f(x0 + c * CW), _f(y), f, attrs, html.escape(word)))
            c = e
    out.append('</g></svg>')
    return '\n'.join(out) + '\n'


class Tmux:
    def __init__(self, path):
        self.cmd = [path, '-L', 'bios-settings-screenshots', '-f', '/dev/null']

    def __call__(self, *args, check=True):
        return subprocess.run(self.cmd + list(args), check=check, capture_output=True, text=True).stdout

    def screen(self, escapes=False):
        return self('capture-pane', '-p', '-t', 's', *(['-e'] if escapes else []))

    def until(self, text, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if text in self.screen():
                time.sleep(0.6)  # let the interface finish its drawing
                return
            time.sleep(0.3)
        raise SystemExit('screenshots: "%s" never appeared:\n%s' % (text, self.screen()))


def shoot(tmux, name, lang, catalog):
    args, (width, height), steps = SCREENS[name]
    tool = [os.path.join(ROOT, 'bios-settings'), '--lang', lang] + [a.format(catalog=catalog) for a in args]
    tmux('kill-server', check=False)
    tmux('new-session', '-d', '-s', 's', '-x', str(width), '-y', str(height),
         'env TERM=xterm-256color LANG=C.UTF-8 %s; sleep 600' % ' '.join("'%s'" % a for a in tool))
    for kind, value in steps:
        if kind == 'keys':
            for key in value:
                tmux('send-keys', '-t', 's', key)
                time.sleep(0.15)
        elif kind == 'type':
            tmux('send-keys', '-t', 's', '-l', value)
        else:
            tmux.until(value)
    time.sleep(0.8)
    rows = parse(tmux.screen(escapes=True), width, height)
    tmux('kill-server', check=False)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('catalog')
    p.add_argument('--tmux', default=shutil.which('tmux') or 'tmux')
    p.add_argument('--out', default=os.path.join(ROOT, 'doc', 'images'))
    p.add_argument('--only', nargs='*', default=list(SCREENS))
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmux = Tmux(a.tmux)
    for lang in ('en', 'fr'):
        for name in a.only:
            rows = shoot(tmux, name, lang, os.path.abspath(a.catalog))
            path = os.path.join(a.out, '%s-%s.svg' % (name, lang))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(svg(rows, 'bios-settings'))
            print(path, file=sys.stderr)


if __name__ == '__main__':
    main()
