#!/usr/bin/env python3
"""Draw the diagram of the README: doc/images/how-it-works-{en,fr}-{light,dark}.svg.

    python3 doc/diagram.py
"""
import html
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'images')
THEMES = {
    'light': dict(fill='#f6f8fa', stroke='#d0d7de', text='#1f2328', muted='#59636e', accent='#0969da',
                  write='#bc4c00', write_fill='#fff1e5'),
    'dark': dict(fill='#161b22', stroke='#3d444d', text='#e6edf3', muted='#9198a1', accent='#4493f8',
                 write='#f0883e', write_fill='#2b1d12'),
}
TEXT = {
    'en': dict(
        boxes=[('BIOS chip', ['SPI flash, 16 MiB', 'not reachable', 'by flashrom']),
               ('BIOS image', ['bios.bin', 'compressed volumes,', 'menus (IFR, HII)']),
               ('Catalog', ['catalog.json', 'each question: variable,', 'offset, options, default']),
               ('UEFI variables', ['efivarfs', 'where the BIOS', 'reads its settings'])],
        arrows=[('read-chip', '/dev/mem, read twice'), ('catalog', 'LZMA, IFR, HII'),
                ('set · import', 'by name, not by byte')],
        write=('Before any write: a backup, checked · the variable read again · one write, read back · '
               'nothing without --apply'),
        title=('How bios-settings works: the BIOS chip is read through memory into an image, the image is '
               'decoded into a catalog of the menus, and the catalog names the bytes of the UEFI variables '
               'that are read and written.')),
    'fr': dict(
        boxes=[('Puce du BIOS', ['flash SPI, 16 Mio', 'inaccessible', 'à flashrom']),
               ('Image du BIOS', ['bios.bin', 'volumes compressés,', 'menus (IFR, HII)']),
               ('Catalogue', ['catalog.json', 'chaque question : variable,', 'décalage, choix, défaut']),
               ('Variables UEFI', ['efivarfs', 'où le BIOS lit', 'ses réglages'])],
        arrows=[('read-chip', '/dev/mem, lue deux fois'), ('catalog', 'LZMA, IFR, HII'),
                ('set · import', 'par nom, pas par octet')],
        write=('Avant toute écriture : une sauvegarde vérifiée · la variable relue · une seule écriture, '
               'relue · rien sans --apply'),
        title=('Le fonctionnement de bios-settings : la puce du BIOS est lue par la mémoire dans une image, '
               "l'image est décodée en un catalogue des menus, et le catalogue désigne les octets des "
               'variables UEFI qui sont lues et écrites.')),
}
BW, BH, GAP, TOP = 176, 112, 112, 16
W = 4 * BW + 3 * GAP + 2
H = TOP + BH + 64
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"


def esc(s):
    return html.escape(s, quote=True)


for lang, t in TEXT.items():
    for theme, c in THEMES.items():
        o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" '
             'aria-label="%s">' % (W, H, W, H, esc(t['title'])), '<title>%s</title>' % esc(t['title']),
             '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
             'orient="auto"><path d="M0 0L10 5L0 10z" fill="%s"/></marker></defs>' % c['accent']]
        for i, (name, lines) in enumerate(t['boxes']):
            x = 1 + i * (BW + GAP)
            last = i == 3
            o.append('<rect x="%d" y="%d" width="%d" height="%d" rx="10" fill="%s" stroke="%s" '
                     'stroke-width="%s"/>' % (
                x, TOP, BW, BH, c['fill'], c['accent'] if last else c['stroke'], 1.5 if last else 1))
            o.append('<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-size="15" font-weight="600" '
                     'fill="%s">%s</text>' % (x + BW // 2, TOP + 30, esc(SANS), c['text'], esc(name)))
            for k, line in enumerate(lines):
                mono = k == 0 and ('.' in line or line == 'efivarfs')
                o.append('<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-size="%s" '
                         'fill="%s">%s</text>' % (
                    x + BW // 2, TOP + 56 + 19 * k, esc(MONO if mono else SANS), 11.5 if mono else 12.5,
                    c['accent'] if mono else c['muted'], esc(line)))
        for i, (cmd, desc) in enumerate(t['arrows']):
            x1 = 1 + i * (BW + GAP) + BW + 6
            x2 = x1 + GAP - 12
            y = TOP + BH // 2
            o.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="1.6" marker-end="url(#a)"/>' % (
                x1, y, x2, y, c['accent']))
            o.append('<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-size="12" font-weight="600" '
                     'fill="%s">%s</text>' % ((x1 + x2) // 2, y - 9, esc(MONO), c['text'], esc(cmd)))
            for k, part in enumerate(desc.split(', ', 1) if len(desc) > 16 else [desc]):
                o.append('<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-size="11" '
                         'fill="%s">%s</text>' % (
                    (x1 + x2) // 2, y + 18 + 14 * k, esc(SANS), c['muted'], esc(part)))
        y = TOP + BH + 22
        o.append('<rect x="1" y="%d" width="%d" height="34" rx="8" fill="%s" stroke="%s"/>' % (
            y, W - 2, c['write_fill'], c['write']))
        o.append('<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-size="12.5" fill="%s">%s</text>' % (
            W // 2, y + 22, esc(SANS), c['write'], esc(t['write'])))
        o.append('</svg>')
        with open(os.path.join(OUT, 'how-it-works-%s-%s.svg' % (lang, theme)), 'w', encoding='utf-8') as f:
            f.write('\n'.join(o) + '\n')
