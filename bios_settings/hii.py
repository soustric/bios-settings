"""Decoding the BIOS menus: HII string packages and form packages (IFR).

References: UEFI specification 2.x, chapters 33 (HII) and 34 (IFR).

Two things come out of it:
- the list of questions (ONE_OF, NUMERIC, CHECKBOX) with their variable, offset, width,
  options, default values and flags;
- the menu tree (form sets, forms, subtitles, texts, references) and the display
  conditions (SUPPRESS_IF, GRAYOUT_IF, DISABLE_IF), kept as expressions to evaluate with
  the values of the moment. DISABLE_IF becomes "disable": like the BIOS, browsing neither
  shows the element nor lets it be changed.
"""
import struct
import uuid

FORMS_PACKAGE = 0x02
STRINGS_PACKAGE = 0x04

OP_FORM = 0x01
OP_SUBTITLE = 0x02
OP_TEXT = 0x03
OP_ONE_OF = 0x05
OP_CHECKBOX = 0x06
OP_NUMERIC = 0x07
OP_ONE_OF_OPTION = 0x09
OP_SUPPRESS_IF = 0x0A
OP_FORM_SET = 0x0E
OP_REF = 0x0F
OP_GRAY_OUT_IF = 0x19
OP_DISABLE_IF = 0x1E
OP_ORDERED_LIST = 0x23
OP_VARSTORE = 0x24
OP_VARSTORE_EFI = 0x26
OP_END = 0x29
OP_DEFAULT = 0x5B
OP_GUID = 0x5F

# EDK2 wraps a question of a structure with bit fields in a GUID opcode of this GUID; its
# offset is then in bits, and its width in the type flags. The tool leaves these questions
# out of the catalog: read as bytes, a write would change the neighbouring settings.
BIT_VARSTORE_GUID = uuid.UUID('82ddd68b-9163-4187-9b27-20a8fd60a71d')

QUESTION_TYPES = {OP_ONE_OF: 'ONE_OF', OP_NUMERIC: 'NUMERIC', OP_CHECKBOX: 'CHECKBOX'}
NUMERIC_SIZE = {0: 1, 1: 2, 2: 4, 3: 8}
NUMERIC_DISPLAY = 0x30         # 0: signed decimal (INT_DEC), 0x10: unsigned, 0x20: hexadecimal
OPTION_DEFAULT = 0x10          # the standard default; 0x20 (DEFAULT_MFG) is the manufacturing one
# EFI_IFR_TYPE_* value types: 0 to 3 = integers of 1, 2, 4, 8 bytes; 4 = boolean.
TYPE_SIZE = {0: 1, 1: 2, 2: 4, 3: 8, 4: 1}
# A DEFAULT of type OTHER has no value: it opens a scope whose expression computes it.
TYPE_OTHER = 8

CONDITIONS = {OP_SUPPRESS_IF: 'suppress', OP_GRAY_OUT_IF: 'grayout', OP_DISABLE_IF: 'disable'}

# Question flags (Flags byte of EFI_IFR_QUESTION_HEADER) that the tool shows. READ_ONLY: the
# BIOS screen does not let it change. CALLBACK: the screen runs driver code when it changes,
# which may change other settings.
READ_ONLY, CALLBACK, RESET_REQUIRED = 0x01, 0x04, 0x10
FLAG_NAMES = ((READ_ONLY, 'READ_ONLY'), (CALLBACK, 'CALLBACK'), (RESET_REQUIRED, 'RESET_REQUIRED'))


def flag_names(flags):
    """The names of the flags the tool shows, among those of a question."""
    return [name for bit, name in FLAG_NAMES if flags & bit]


# Opcodes that belong to expressions (UEFI spec, 34.3).
# (0x18 is RULE, a statement; 0x3F is RULE_REF, an expression.)
EXPRESSION_OPS = (set(range(0x12, 0x18)) | {0x20, 0x21, 0x22} | set(range(0x2A, 0x2F))
                  | set(range(0x2F, 0x40)) | set(range(0x40, 0x5B)) | {0x5E, 0x64})
BINARY = {0x2F: 'eq', 0x30: 'ne', 0x31: 'gt', 0x32: 'ge', 0x33: 'lt', 0x34: 'le',
          0x35: 'band', 0x36: 'bor', 0x3A: 'add', 0x3B: 'sub'}


def _int(d, p, n):
    return int.from_bytes(d[p:p + n], 'little')


def _signed(v, width):
    return v - (1 << (8 * width)) if v >= 1 << (8 * width - 1) else v


# --- Strings ---------------------------------------------------------------

def string_packages(d):
    """Finds the string packages by their language (Language field, ASCII)."""
    seen = set()
    for lang in (b'en-US\x00', b'en\x00', b'eng\x00'):
        i = -1
        while True:
            i = d.find(lang, i + 1)
            if i < 0:
                break
            s = i - 0x2E           # Length(3) Type(1) HdrSize(4) StringInfoOffset(4)
            if s < 0 or s in seen or d[s + 3] != STRINGS_PACKAGE:   # LanguageWindow(32) LanguageName(2)
                continue
            length = int.from_bytes(d[s:s + 3], 'little')
            header, info = struct.unpack_from('<II', d, s + 4)
            if not (0x2E < header <= info < length) or s + length > len(d):
                continue
            seen.add(s)
            yield {'position': s, 'length': length, 'info': info,
                   'language': lang.rstrip(b'\x00').decode()}


def _ucs2(d, p):
    e = p
    while d[e:e + 2] != b'\x00\x00':
        e += 2
        if e >= len(d):
            raise ValueError('unterminated string')
    return d[p:e].decode('utf-16-le', 'replace'), e + 2


def parse_strings(d, package):
    """Returns {identifier: text}. Identifiers start at 1."""
    p = package['position'] + package['info']
    end = package['position'] + package['length']
    sid, t = 1, {}
    try:
        while p < end:
            b = d[p]
            p += 1
            if b == 0x00:                      # SIBT_END
                break
            elif b == 0x14:                    # SIBT_STRING_UCS2
                t[sid], p = _ucs2(d, p)
                sid += 1
            elif b == 0x15:                    # SIBT_STRING_UCS2_FONT
                t[sid], p = _ucs2(d, p + 1)
                sid += 1
            elif b in (0x16, 0x17):            # SIBT_STRINGS_UCS2(_FONT)
                if b == 0x17:
                    p += 1
                n = struct.unpack_from('<H', d, p)[0]
                p += 2
                for _ in range(n):
                    t[sid], p = _ucs2(d, p)
                    sid += 1
            elif b == 0x20:                    # SIBT_DUPLICATE: the text of an earlier string
                if struct.unpack_from('<H', d, p)[0] in t:
                    t[sid] = t[struct.unpack_from('<H', d, p)[0]]
                p += 2
                sid += 1
            elif b == 0x21:                    # SIBT_SKIP2
                sid += struct.unpack_from('<H', d, p)[0]
                p += 2
            elif b == 0x22:                    # SIBT_SKIP1
                sid += d[p]
                p += 1
            elif b in (0x30, 0x31, 0x32):      # SIBT_EXT1, 2, 4: type, length (u8, u16, u32)
                size = {0x30: 1, 0x31: 2, 0x32: 4}[b]
                length = _int(d, p + 1, size)
                if length < 2 + size:          # shorter than its own header: it would be read again, forever
                    break
                p += length - 1
            else:                              # SCSU, fonts...: stop there
                break
    except (ValueError, IndexError, struct.error):
        pass
    return t


# --- Expressions -----------------------------------------------------------

def _term(d, p, op, n):
    """Turns an expression opcode into a JSON term: [name, arguments...]."""
    if op == 0x12:
        return ['eq_id_val', *struct.unpack_from('<HH', d, p + 2)]
    if op == 0x13:
        return ['eq_id_id', *struct.unpack_from('<HH', d, p + 2)]
    if op == 0x14:
        qid, count = struct.unpack_from('<HH', d, p + 2)
        return ['eq_id_list', qid, list(struct.unpack_from(f'<{count}H', d, p + 6))]
    if op in (0x15, 0x16, 0x17):
        return [{0x15: 'and', 0x16: 'or', 0x17: 'not'}[op]]
    if op == 0x46:
        return ['const', 1]
    if op in (0x47, 0x52):
        return ['const', 0]
    if op == 0x53:
        return ['const', 1]
    if op == 0x54:
        return ['const', (1 << 64) - 1]
    if op in (0x42, 0x43, 0x44, 0x45):
        return ['const', _int(d, p + 2, {0x42: 1, 0x43: 2, 0x44: 4, 0x45: 8}[op])]
    if op == 0x40:
        return ['qref', struct.unpack_from('<H', d, p + 2)[0]]
    if op in BINARY:
        return [BINARY[op]]
    if op in (0x48, 0x4A):
        return [{0x48: 'to_uint', 0x4A: 'to_bool'}[op]]
    return ['unknown', op]


def evaluate(expr, question_value):
    """Evaluates an expression: True, False, or None when it depends on the unknown.

    question_value(qid) returns the value of a question, or None when it is unreadable.
    """
    stack = []

    def and_(a, b):
        if a is False or b is False:
            return False
        return None if a is None or b is None else True

    def or_(a, b):
        if a is True or b is True:
            return True
        return None if a is None or b is None else False

    def boolean(v):
        return None if v is None else bool(v)

    try:
        for t in expr:
            name = t[0]
            if name == 'unknown':
                return None
            if name == 'eq_id_val':
                v = question_value(t[1])
                stack.append(None if v is None else v == t[2])
            elif name == 'eq_id_id':
                a, b = question_value(t[1]), question_value(t[2])
                stack.append(None if a is None or b is None else a == b)
            elif name == 'eq_id_list':
                v = question_value(t[1])
                stack.append(None if v is None else v in t[2])
            elif name == 'const':
                stack.append(t[1])
            elif name == 'qref':
                stack.append(question_value(t[1]))
            elif name == 'not':
                a = boolean(stack.pop())
                stack.append(None if a is None else not a)
            elif name in ('and', 'or'):
                b, a = boolean(stack.pop()), boolean(stack.pop())
                stack.append(and_(a, b) if name == 'and' else or_(a, b))
            elif name == 'to_bool':
                stack.append(boolean(stack.pop()))
            elif name == 'to_uint':
                a = stack.pop()
                stack.append(None if a is None else int(a))
            else:                                  # binary operators
                b, a = stack.pop(), stack.pop()
                if a is None or b is None:
                    stack.append(None)
                    continue
                a, b = int(a), int(b)
                stack.append({'eq': a == b, 'ne': a != b, 'gt': a > b, 'ge': a >= b, 'lt': a < b,
                              'le': a <= b, 'band': a & b, 'bor': a | b, 'add': a + b,
                              'sub': a - b}[name])
    except (IndexError, KeyError, TypeError, ValueError):   # a term edited by hand, in a catalog
        return None
    if len(stack) != 1:
        return None
    return boolean(stack[0])


# --- Forms ---------------------------------------------------------------

def form_packages(d):
    """A form package starts with its header, followed by a FORM_SET."""
    i = -1
    while True:
        i = d.find(bytes([FORMS_PACKAGE, OP_FORM_SET]), i + 1)
        if i < 0:
            return
        s = i - 3
        # FORM_SET: header 2, GUID 16, title 2, help 2, flags 1 = 23 bytes,
        # plus 16 per class GUID.
        if s < 0 or i + 2 >= len(d) or not (0x17 <= (d[i + 2] & 0x7F) <= 0x60):
            continue
        length = int.from_bytes(d[s:s + 3], 'little')
        if 0x20 < length < 0x400000 and s + length <= len(d):
            yield {'position': s, 'length': length}


def well_formed(d, package):
    """True if the package reads as a chain of operations that ends exactly at its end, with
    every scope closed. Two bytes "02 0E" and a plausible length are enough for form_packages:
    data that is not a form package almost never passes this."""
    p, end, depth = package['position'] + 4, package['position'] + package['length'], 0
    while p + 2 <= end:
        n = d[p + 1] & 0x7F
        if n < 2:
            return False
        if d[p + 1] & 0x80:
            depth += 1
        if d[p] == OP_END:
            depth -= 1
            if depth < 0:
                return False
        p += n
    return p == end and depth == 0


def parse_forms(d, package):
    """Parses a form package by following scopes (Scope bit / END).

    Returns (variables, questions, formsets, cited):
    - questions: a list of dicts; strings are still identifiers there;
    - formsets: [{guid, title, help, forms: {id: {title, elements}}, first}]
      where each element is {kind, text, help, conditions, ...};
    - cited: string identifiers cited, to choose the right string package.
    """
    p = package['position'] + 4
    end = package['position'] + package['length']
    variables, questions, formsets, cited = {}, [], [], set()
    stack = []          # scope frames
    formset = form = q = None

    def active_conditions():
        return [[c['kind'], c['expr']] for c in stack if c['frame'] == 'condition']

    def add(element):
        if form is not None:
            form['elements'].append(element)

    while p + 2 <= end:
        op = d[p]
        n = d[p + 1] & 0x7F
        scope = bool(d[p + 1] & 0x80)
        if n < 2:
            break
        top = stack[-1] if stack else None
        try:
            # 1. The expression of a condition, before its statements. AMI's compiler opens
            #    a scope on the first operation of the expression (e.g. "12 86": EQ_ID_VAL
            #    with the Scope bit), closed by an END right after the expression: it is
            #    followed as a group.
            if top is not None and top['frame'] == 'expr-group':
                if op == OP_END:
                    stack.pop()
                else:
                    if op in EXPRESSION_OPS:
                        top['condition']['expr'].append(_term(d, p, op, n))
                    else:
                        top['condition']['expr'].append(['unknown', op])
                    if scope:
                        stack.append({'frame': 'expr-group', 'condition': top['condition']})
                p += n
                continue
            if top is not None and top['frame'] == 'condition' and top['phase'] == 'expr':
                if op in EXPRESSION_OPS:
                    top['expr'].append(_term(d, p, op, n))
                    if scope:
                        stack.append({'frame': 'expr-group', 'condition': top})
                    p += n
                    continue
                top['phase'] = 'body'
            # 2. Statements
            if op == OP_END:
                if stack:
                    frame = stack.pop()
                    if frame['frame'] == 'question':
                        q = None
                    elif frame['frame'] == 'form':
                        form = None
                    elif frame['frame'] == 'formset':
                        formset = None
            elif op == OP_FORM_SET:
                title, help_ = struct.unpack_from('<HH', d, p + 18)
                formset = {'guid': str(uuid.UUID(bytes_le=bytes(d[p + 2:p + 18]))), 'title': title,
                           'help': help_, 'forms': {}, 'first': None}
                formsets.append(formset)
                cited.update((title, help_))
                if scope:
                    stack.append({'frame': 'formset'})
            elif op == OP_FORM:
                fid, title = struct.unpack_from('<HH', d, p + 2)
                form = {'title': title, 'elements': []}
                if formset is not None:
                    formset['forms'][fid] = form
                    if formset['first'] is None:
                        formset['first'] = fid
                cited.add(title)
                if scope:
                    stack.append({'frame': 'form'})
            elif op in CONDITIONS:
                stack.append({'frame': 'condition', 'kind': CONDITIONS[op], 'expr': [], 'phase': 'expr'})
            elif op in (OP_SUBTITLE, OP_TEXT):
                prompt, help_ = struct.unpack_from('<HH', d, p + 2)
                el = {'kind': 'subtitle' if op == OP_SUBTITLE else 'text', 'text': prompt,
                      'help': help_, 'conditions': active_conditions()}
                if op == OP_TEXT and n >= 8:
                    el['text2'] = struct.unpack_from('<H', d, p + 6)[0]
                    cited.add(el['text2'])
                cited.update((prompt, help_))
                add(el)
                if scope:
                    stack.append({'frame': 'other'})
            elif op == OP_REF:
                prompt, help_, qid, vid, offset, _qf = struct.unpack_from('<HHHHHB', d, p + 2)
                el = {'kind': 'ref', 'text': prompt, 'help': help_, 'conditions': active_conditions(),
                      'target': struct.unpack_from('<H', d, p + 13)[0] if n >= 15 else None}
                if n >= 0x21:                   # REF3: to another form set
                    el['target_formset'] = str(uuid.UUID(bytes_le=bytes(d[p + 17:p + 33])))
                cited.update((prompt, help_))
                add(el)
                if scope:
                    stack.append({'frame': 'other'})
            elif op == OP_VARSTORE:
                guid = uuid.UUID(bytes_le=bytes(d[p + 2:p + 18]))
                vid, size = struct.unpack_from('<HH', d, p + 18)
                name = bytes(d[p + 22:p + n]).split(b'\x00')[0].decode('ascii', 'replace')
                variables[vid] = {'name': name, 'guid': str(guid), 'size': size, 'kind': 'VARSTORE'}
            elif op == OP_VARSTORE_EFI:
                vid = struct.unpack_from('<H', d, p + 2)[0]
                guid = uuid.UUID(bytes_le=bytes(d[p + 4:p + 20]))
                attributes, size = struct.unpack_from('<IH', d, p + 20)
                name = bytes(d[p + 26:p + n]).split(b'\x00')[0].decode('ascii', 'replace')
                variables[vid] = {'name': name, 'guid': str(guid), 'size': size,
                                  'kind': 'VARSTORE_EFI', 'attributes': attributes}
            elif op == OP_GUID and scope:
                bits = uuid.UUID(bytes_le=bytes(d[p + 2:p + 18])) == BIT_VARSTORE_GUID
                stack.append({'frame': 'bits' if bits else 'other'})
            elif op in QUESTION_TYPES:
                prompt, help_, qid, vid, offset, qf = struct.unpack_from('<HHHHHB', d, p + 2)
                type_flags = d[p + 13]           # those of the type (width, a checkbox's default)
                width = 1 if op == OP_CHECKBOX else NUMERIC_SIZE[type_flags & 3]
                q = {'type': QUESTION_TYPES[op], 'prompt': prompt, 'help': help_,
                     'question': qid, 'varstore': vid, 'offset': offset, 'flags': qf,
                     'width': width, 'options': [], 'defaults': [],
                     'formset': formset['title'] if formset else None,
                     'form': form['title'] if form else None,
                     'formset_guid': formset['guid'] if formset else None,
                     'conditions': active_conditions()}
                if any(c['frame'] == 'bits' for c in stack):
                    q['bits'] = True
                if op == OP_NUMERIC:
                    q['min'] = _int(d, p + 14, width)
                    q['max'] = _int(d, p + 14 + width, width)
                    q['step'] = _int(d, p + 14 + 2 * width, width)
                    # Bounds that only make sense signed (display INT_DEC, e.g. -5 to 5): kept
                    # signed and flagged, so that no write takes them for unsigned ones.
                    low, high = _signed(q['min'], width), _signed(q['max'], width)
                    if type_flags & NUMERIC_DISPLAY == 0 and q['min'] > q['max'] and low <= high:
                        q['min'], q['max'], q['signed'] = low, high, True
                if op == OP_CHECKBOX:
                    q['options'] = [{'value': 0, 'label': 'Disabled', 'default': not type_flags & 1,
                                     'conditions': []},
                                    {'value': 1, 'label': 'Enabled', 'default': bool(type_flags & 1),
                                     'conditions': []}]
                cited.update((prompt, help_))
                questions.append(q)
                add({'kind': 'question', 'local_index': len(questions) - 1, 'conditions': q['conditions']})
                if scope:
                    stack.append({'frame': 'question'})
                else:
                    # Without a scope it has neither options nor defaults: those met next
                    # belong to a statement the tool does not decode (TIME, DATE, STRING).
                    q = None
            elif op == OP_ORDERED_LIST:
                q = None                       # its options are not those of a ONE_OF
                if scope:
                    stack.append({'frame': 'other'})
            elif op == OP_ONE_OF_OPTION and q is not None and q['type'] == 'ONE_OF':
                sid, fl, typ = struct.unpack_from('<HBB', d, p + 2)
                question_conditions = len(q['conditions'])
                q['options'].append({'value': _int(d, p + 6, TYPE_SIZE.get(typ, q['width'])),
                                     'label': sid, 'default': bool(fl & OPTION_DEFAULT),
                                     'conditions': active_conditions()[question_conditions:]})
                cited.add(sid)
                if scope:
                    stack.append({'frame': 'other'})
            elif op == OP_DEFAULT and q is not None:
                did, typ = struct.unpack_from('<HB', d, p + 2)
                if typ in TYPE_SIZE:
                    q['defaults'].append({'default_store': did, 'value': _int(d, p + 5, TYPE_SIZE[typ])})
                elif typ == TYPE_OTHER:          # the first byte would be that of the expression
                    q['defaults'].append({'default_store': did, 'computed': True})
                if scope:
                    stack.append({'frame': 'other'})
            elif scope:
                stack.append({'frame': 'other'})
        except (struct.error, IndexError, KeyError, ValueError):     # truncated: ignored
            if scope:
                stack.append({'frame': 'other'})
        p += n
    return variables, questions, formsets, cited


def _coverage(strings, cited):
    if not cited:
        return 0
    return sum(1 for c in cited if strings.get(c)) / len(cited)


# --- Matching strings to forms -------------------------------------------

END_PACKAGE = 0xDF
PACKAGE_TYPES = {0x01, 0x02, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, END_PACKAGE}


def _list_end(d, p):
    """Follows HII packages laid end to end from p, by their length.

    Returns the position of the end package (type 0xDF) of the list, or None when the chain
    breaks before: two packages that lead to the same end package are in the same list.
    The start of the list is not checked: a package stuck before the first one, without the
    list header, would pass as part of it.
    """
    while p + 4 <= len(d):
        n, t = _int(d, p, 3), d[p + 3]
        if t == END_PACKAGE:
            return p if n == 4 else None
        if n < 4 or t not in PACKAGE_TYPES:
            return None
        p += n
    return None


def _pe_images(d):
    """Extent (start, end) of each PE image of the block, from its section table."""
    images, i = [], -1
    while True:
        i = d.find(b'MZ', i + 1)
        if i < 0:
            return images
        try:
            e = struct.unpack_from('<I', d, i + 0x3C)[0]
            if e > 0x1000 or d[i + e:i + e + 4] != b'PE\x00\x00':
                continue
            count = struct.unpack_from('<H', d, i + e + 6)[0]
            table = i + e + 24 + struct.unpack_from('<H', d, i + e + 20)[0]
            # End of a section: PointerToRawData + SizeOfRawData (bytes 20 and 16).
            end = max((i + sum(struct.unpack_from('<II', d, table + 40 * s + 16)) for s in range(count)),
                      default=i)
        except struct.error:
            continue
        images.append((i, end))


def _pe_image(images, p):
    """Start of the PE image that holds p (the innermost one), or None."""
    return max((a for a, b in images if a <= p < b), default=None)


def _gap(a, b):
    """Bytes between two packages; 0 when they touch."""
    return max(0, a['position'] - b['position'] - b['length'], b['position'] - a['position'] - a['length'])


def _choose_strings(d, pf, psp, cited, images):
    """Chooses the string package of a form package, from the structure:

    1. the one of the same HII package list;
    2. otherwise, one of the same PE image;
    3. otherwise, the nearest in bytes.
    When a level offers several, the one that best covers the cited identifiers wins, then
    the nearest. Coverage never moves to another module: a big package of another driver
    often covers better than the right one.
    Returns (package, strings, choice).
    """
    hii_list = _list_end(d, pf['position'])
    image = _pe_image(images, pf['position'])
    same_list = [x for x in psp if hii_list is not None and _list_end(d, x[0]['position']) == hii_list]
    same_image = [x for x in psp if image is not None and _pe_image(images, x[0]['position']) == image]
    for choice, candidates in (('same-hii-list', same_list), ('same-pe-image', same_image)):
        if candidates:
            sp, strings = max(candidates, key=lambda x: (_coverage(x[1], cited), -_gap(x[0], pf)))
            return sp, strings, choice
    sp, strings = min(psp, key=lambda x: _gap(x[0], pf))
    return sp, strings, 'nearest'


def build_catalog(blocks):
    """Returns (questions, formsets).

    questions: every question that has a variable, with its prompt, variable, offset and
    options (the JSON catalog format).
    formsets: the menu tree; its elements of kind "question" refer to their index in
    `questions`.

    The strings of a form package are taken from a string package of the same block,
    chosen by _choose_strings; `source.strings_choice` says how.
    """
    result, all_formsets = [], []
    for k, block in enumerate(blocks):
        d = block['data']
        psp = [(sp, parse_strings(d, sp)) for sp in string_packages(d)]
        if not psp:
            continue
        images = _pe_images(d)
        for pf in form_packages(d):
            if not well_formed(d, pf):
                continue
            variables, questions, formsets, cited = parse_forms(d, pf)
            if not questions and not formsets:
                continue
            sp, strings, choice = _choose_strings(d, pf, psp, cited, images)
            coverage = _coverage(strings, cited)
            source = {'block': k, 'forms': pf['position'], 'strings': sp['position'],
                      'strings_choice': choice, 'strings_coverage': round(coverage, 3)}

            def txt(sid):
                return strings.get(sid, f'#{sid}') if sid is not None else None

            indices = {}                       # local index -> global index
            for il, q in enumerate(questions):
                v = variables.get(q['varstore'])
                if v is None or q.get('bits'):
                    continue
                indices[il] = len(result)
                result.append({
                    'id': f"{v['name']}:0x{q['offset']:x}",
                    'prompt': txt(q['prompt']),
                    'help': txt(q['help']),
                    'formset': txt(q['formset']),
                    'form': txt(q['form']),
                    'formset_guid': q['formset_guid'],
                    'qid': q['question'],
                    'type': q['type'],
                    'flags': q['flags'],
                    'variable': v['name'], 'guid': v['guid'], 'variable_size': v['size'],
                    'offset': q['offset'], 'width': q['width'],
                    'options': [dict(o, label=txt(o['label']) if isinstance(o['label'], int) else o['label'])
                                for o in q['options']],
                    'defaults': q['defaults'],
                    'conditions': [[c, e] for c, e in q['conditions']],
                    **({k2: q[k2] for k2 in ('min', 'max', 'step', 'signed') if k2 in q}),
                    'source': dict(source),
                })
            for formset in formsets:
                forms = {}
                for fid, f in formset['forms'].items():
                    elements = []
                    for el in f['elements']:
                        e = {'kind': el['kind'], 'conditions': [[c, x] for c, x in el['conditions']]}
                        if el['kind'] == 'question':
                            if el['local_index'] not in indices:
                                q = questions[el['local_index']]
                                e = {'kind': 'text', 'text': txt(q['prompt']), 'help': txt(q['help']),
                                     'conditions': e['conditions'], 'no_variable': True}
                                if q.get('bits'):
                                    e['bit_field'] = True
                            else:
                                e['question'] = indices[el['local_index']]
                        else:
                            e['text'] = txt(el['text'])
                            e['help'] = txt(el['help'])
                            if 'text2' in el:
                                e['text2'] = txt(el['text2'])
                            if el['kind'] == 'ref':
                                e['target'] = el['target']
                                if 'target_formset' in el:
                                    e['target_formset'] = el['target_formset']
                        elements.append(e)
                    forms[str(fid)] = {'title': txt(f['title']), 'elements': elements}
                qids = {}
                for il, q in enumerate(questions):
                    if il in indices and q['formset_guid'] == formset['guid']:
                        qids.setdefault(str(q['question']), indices[il])
                all_formsets.append({'guid': formset['guid'], 'title': txt(formset['title']),
                                     'help': txt(formset['help']), 'first': formset['first'],
                                     'forms': forms, 'qids': qids, 'source': dict(source)})
    _distinguish_namesakes(result)
    return result, all_formsets


def _distinguish_namesakes(questions):
    """Two variables of the same name (the DS2501 has two Setup) would give the same
    identifier to two settings: the identifier of their questions carries the start of the
    GUID, all of it if that is not enough."""
    guids = {}
    for q in questions:
        guids.setdefault(q['variable'], set()).add(q['guid'].lower())
    for q in questions:
        others = guids[q['variable']]
        if len(others) > 1:
            g = q['guid'].lower()
            short = g[:8] if sum(o[:8] == g[:8] for o in others) == 1 else g
            q['id'] = f"{q['variable']}-{short}:0x{q['offset']:x}"


def refresh_texts(formsets, memory_formsets):
    """Replaces, in the form sets of a catalog, the value of the text lines with the one the
    BIOS put in memory at boot (versions, installed memory...). Returns their number.

    A line is recognized by its form set (GUID), its form and its prompt, the n-th of the
    same prompt in the form. A GUID present several times in memory (one network card per
    port) is left aside: there would be no telling which to take."""
    def lines(formset):
        res = {}
        for fid, f in formset.get('forms', {}).items():
            rank = {}
            for el in f.get('elements', []):
                if el.get('kind') == 'text':
                    n = rank[el.get('text')] = rank.get(el.get('text'), -1) + 1
                    res[(str(fid), el.get('text'), n)] = el
        return res
    guids = [f.get('guid') for f in memory_formsets]
    memory = {f.get('guid'): lines(f) for f in memory_formsets if guids.count(f.get('guid')) == 1}
    n = 0
    for formset in formsets:
        live = memory.get(formset.get('guid'), {})
        for key, el in lines(formset).items():
            value = live.get(key, {}).get('text2')
            if value and value.strip() and value != el.get('text2'):
                el['text2'] = value
                n += 1
    return n
