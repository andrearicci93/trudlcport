"""field_types.py - word classes (byte orders) of Xbox DRM sections that follow from the format.

Part of the patch source 'fieldtyp' (scripts/install_dlc.py swapmix_aux, tools/typed_swap.py convert). A class says which bytes
of a 32-bit word form one number (typed_swap: S32, S16, RAW, RAW_S16, S16_RAW); GUESS = not known here, the guess by the value
stays. Every rule is a layout the port already reads:
  scripts (type 8)     the typed walk of tools/script_conv.py: type data, functions, bytecode with its operands, strings
  materials (type 10)  tools/material_convert.py: root, vertex inputs per pass, texture records
  data tables (type 7) strings; the two u16 streams of a model; a player's state chart (docs/ENGINE.md 12.1); draw lists,
                       target points, collision shapes and state graphs of tools/dtp_schema.py. The other fields: GUESS
  units (0, 13)        the navigation mesh (tools/navmesh_fix.py) and the header of a room's map; meshes: typed_swap
The same on every PC, no game data. Self-test: python -I tools/release/test_field_types.py
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_conv

GUESS, S32, S16, RAW, RAW_S16, S16_RAW = range(6)
KIND = {'s32': S32, 's16': S16, 'raw': RAW, 'b2s16': RAW_S16, 's16b2': S16_RAW}
BOOL, NATIVE_BASE = 1, 10                     # BaseType of a script DataType: one byte; a native type, its Symbol says which
MODEL_POINTERS = (0x0c, 0x24, 0x2c, 0x34)     # a model data table: segments, two streams and what lies between them
MAP_MARK = bytes.fromhex('beebbeeb')
LEVEL_UNIT = 0x4c                             # field of a Level: its number in the unit list
SOUND_NODES = 13                              # types of the nodes of a sound tree
CHART_MIN = 8                                 # fewest states of a chart, fewest entries of its animation array
TEXT_MIN = 3                                  # shortest string taken for one
PRINTABLE = frozenset(range(32, 127))
NATIVE = {(12, 221): S16, (24, 1762): RAW, (4, 1765): RAW, (4, 301): RAW, (4, 314): RAW, (4, 4485): S16, (4, 73): S16, (8, 909): RAW,
          (0, 516): RAW, **{(0, t): S16 for t in (15894, 1654, 1700, 193, 196, 223, 289, 4261, 4441, 4449, 4469, 68, 73, 909)}}
# start value of a member of a native type: {(offset, Symbol of the type on the Xbox): class}; every other word of it: s32
NATIVE_SYMBOL = {**{(1, 0, t): 'a' for t in (193, 196, 223, 909, 1654)}, (3, 0, 301): 'ab', (4, 0, 301): 'ab', (3, 0, 314): 'ab',
                 (1, 0, 68): 'u', (1, 0, 1700): 'u', (1, 4, 4485): 'u'}
# words of a start value with a Symbol (or two) or the number of a unit: {(depth of the block, offset, Symbol of the type): kind}
TEXT_TYPE, TEXT_FIELDS = 299, {0x5c: 't', 0x64: 'n'}     # native type uitext: number of its text (docs/ENGINE.md 7.3); 0 on the Xbox, {0, 1} on the PC
MATERIAL_ROOT = {0x00: S16, 0x4c: RAW, 0x50: RAW, 0x70: RAW}      # tools/material_convert.py; every other word is one number


def symbol_fields(walk):
    """[(offset, kinds)] of the words of a walked script that the PC numbers in another way: 'a', 'b', 'ab' = a Symbol in that half,
    't' = the number of a text, 'n' = TEXT_FIELDS, 'u' = the number of a unit"""
    out = []; start = {}
    for o, label in walk.lab.items():
        kind = walk.prior.get(label, '')
        if kind.startswith('id16'): out.append((o, kind[4:].split(':')[0])); continue
        if label[:2] != ('init', NATIVE_BASE): continue
        if label[3] == 0: start[label[2]] = o                  # label[3], the offset in the block, ends at 64
        kind = TEXT_FIELDS.get(o - start.get(label[2], o)) if label[2::2] == (1, TEXT_TYPE) else NATIVE_SYMBOL.get(label[2:])
        if kind: out.append((o, kind))
    return out


def script_classes(data, rel, symbols=None):
    """class of every word of a Script section (type 8): the port's walker names each field, a word it does not reach is s32;
    symbols (a list): gets symbol_fields()"""
    walk = script_conv.walk(data, rel); out = np.full(len(data) // 4, S32, np.uint8); fields = symbol_fields(walk)
    if symbols is not None: symbols += fields
    for o, label in walk.lab.items():
        c = KIND.get(walk.prior.get(label, 's32'), S16)        # id16 kinds: two u16, one of them a Symbol
        if label[:2] == ('dm.init', BOOL): c = RAW
        elif label[:3] == ('init', NATIVE_BASE, 1): c = NATIVE.get(label[3:], c)
        out[o // 4] = c
    for o, _ in fields: out[o // 4] = S16
    return out


def material_classes(data, rel):
    """class of every word of a Material section (type 10)"""
    out = np.full(len(data) // 4, S32, np.uint8); ptr = dict(rel.internal)

    def put(o, c):
        if 0 <= o and o // 4 < len(out): out[o // 4] = c

    for o, c in MATERIAL_ROOT.items(): put(o, c)
    for o in (0x08, 0x0c, 0x10):                               # vertex inputs per pass: count at +8, 28-byte records from +16
        at = ptr.get(o)
        if at is None or at + 12 > len(data): continue
        count, = struct.unpack_from('>I', data, at + 8)
        for k in range(min(count, len(data) // 28)): put(at + 16 + 28 * k + 8, S16)
    for typ, o in rel.idref + rel.idref_a:                     # texture records: {id, f32, type, u8, u8, u16}
        if typ == 5: put(o + 12, RAW_S16)
    return out


def mark_text(out, data, starts):
    """RAW for the words of every string (printable, then NUL) that begins at one of the offsets"""
    for a in starts:
        end = data.find(b'\0', a)
        if end - a >= TEXT_MIN and PRINTABLE.issuperset(data[a:end]): out[a // 4:end // 4 + 1] = RAW


def model_classes(out, data, ptr, ends):
    """a model (tools/dlc_generic.py model_fix): header of 0x74 bytes, u16 from +0x68 on, else u32; [+4] segments of 0x40 bytes
    at [+0xc], u32 but for the u16 pair +0x34; two long streams of u16 behind the pointers +0x24 and +0x34"""
    count, = struct.unpack_from('>I', data, 4); at = ptr[0x0c]
    if at % 4 or at + 0x40 * count > len(data): return
    out[:0x68 // 4] = S32; out[0x68 // 4:0x74 // 4] = S16
    repeat(out, at, at + 0x40 * count, (S32,) * 13 + (S16, S32, S32))
    for field in (0x24, 0x34):
        a = ptr[field]
        if a in ends: out[a // 4:ends[a] // 4] = S16


def repeat(out, a, b, pattern):
    """the classes of pattern again and again for the bytes a .. b"""
    words = out[a // 4:b // 4]; words[:] = np.resize(np.array(pattern, np.uint8), len(words))


def chart_classes(out, data, ptr, ends):
    """a player's state chart (docs/ENGINE.md 12.1). State, 0x28 bytes, pointers +0x14 .. +0x20 (the last two alike): u16 fields,
    [+0x18] and [+0x1c] lists of u16. Transition, 0x14 bytes: u16 fields, [+0xc] conditions of {u16, u16, u16, u8, u8}.
    Event, 0x10 bytes, one pointer (+0xc): bytes. Animation entry, 0x24 bytes in one array: u32 +0x10, u16 and bytes +0x14"""
    states = [a for a, b in ends.items() if b - a == 0x28 and a + 0x1c in ptr and ptr[a + 0x1c] == ptr.get(a + 0x20)]
    if len(states) < CHART_MIN: return
    for a in states:
        repeat(out, a, a + 0x14, (S16,))
        for field in (0x18, 0x1c):
            t = ptr.get(a + field)
            if t in ends and not out[t // 4]: repeat(out, t, ends[t], (S16,))
    for a, b in ends.items():
        used = [o for o in range(a, min(b, a + 0x14), 4) if o in ptr]
        if b - a == 0x14 and used and used[0] >= a + 8:
            repeat(out, a, a + 8, (S16,)); t = ptr.get(a + 0xc)
            if t in ends and not out[t // 4]: repeat(out, t, ends[t], (S16, S16_RAW))
        elif b - a == 0x10 and used == [a + 0xc]: repeat(out, a, a + 0xc, (RAW,))
        elif b - a >= 0x24 * CHART_MIN and all(a + 0x24 * k + 0xc in ptr and a + 0x24 * k + 0x10 not in ptr for k in range(CHART_MIN)):
            repeat(out, a, b, (GUESS, GUESS, GUESS, GUESS, S32, S16_RAW, RAW, RAW, RAW))
            lists = {ptr.get(o) for o in range(a + 4, b, 0x24)} & ends.keys()      # [+4]: {u16, u8, u8} each
            for t in lists:
                if not out[t // 4]: repeat(out, t, ends[t], (S16_RAW,))


def schema_classes(out, data, rel):
    """the structures of tools/dtp_schema.py: draw lists, target points and collision shapes of a model, state graphs"""
    import dtp_schema
    for item in dtp_schema.find_all(data, rel):
        for (name, off), (kinds, *_) in dtp_schema.RULES.items():
            if name == item.struct and (item.base + off) // 4 < len(out): out[(item.base + off) // 4] = KIND['raw' if 'raw' in kinds else kinds[0]]


def sound_waves(data, rel, ptr):
    """offsets of the leaves {u32 number of a Wave, u8, u8, u16} of a sound tree (docs/ENGINE.md 18.1); [] in any other data table"""
    if 4 not in ptr or not 1 <= struct.unpack_from('>I', data)[0] <= SOUND_NODES: return []
    import soundplex_wave_id_fix
    return soundplex_wave_id_fix.wave_leaves(data, rel, 'be')


def dtp_classes(data, rel, symbols=None):
    """class of the words of a data table (type 7) that belong to a structure known here; the others stay GUESS. symbols (a list):
    gets (offset, 'w') of the words with the number of a Wave"""
    out = np.zeros(len(data) // 4, np.uint8); ptr = dict(rel.internal)
    starts = sorted({t for t in ptr.values() if t < len(data) and t % 4 == 0})
    ends = dict(zip(starts, starts[1:] + [len(data)]))        # a target's bytes reach to the next target
    if len(data) >= 0x74 and all(o in ptr for o in MODEL_POINTERS): model_classes(out, data, ptr, ends)
    mark_text(out, data, starts)
    chart_classes(out, data, ptr, ends)
    schema_classes(out, data, rel)
    for o in sound_waves(data, rel, ptr):
        out[o // 4] = S32; out[o // 4 + 1] = RAW_S16
        if symbols is not None: symbols.append((o, 'w'))
    return out


def map_classes(data, rel):
    """the header of a room's map (type 13): one u16 pair, one word of bytes"""
    out = np.zeros(len(data) // 4, np.uint8)
    if len(data) >= 0x14 and data[:4] == data[12:16] == MAP_MARK: out[2] = S16; out[4] = RAW
    return out


def navmesh(parts, relocs):
    """{section: classes} of a level's navigation mesh ([Level+0x60]): little endian on the Xbox too, but for the word [Level+0x68]"""
    if 0 not in relocs or parts[0][0] != 0: return {}
    far = {source: (section, target) for section, source, target in relocs[0].external}
    k, start = far.get(0x60, (None, 0))
    if k not in relocs or parts[k][0] != 0 or start: return {}
    out = np.full(len(parts[k][3]) // 4, RAW, np.uint8); second = far.get(0x68, (None, 0))
    if second[0] == k and second[1] // 4 < len(out): out[second[1] // 4] = S32
    return {k: out}


def unit_fields(parts, relocs):
    """{section: [(offset, kind)]}: words of a level's sections (docs/ENGINE.md 4.3). 'U' = u32 number of a unit: the Level's own, the
    one behind a portal; 'o' = u16 number of an object: the intro and marker records of the unit data table [Level+0x74]"""
    if 0 not in relocs or parts[0][0] != 0 or len(parts[0][3]) < 0x78: return {}
    data = parts[0][3]; ptr = dict(relocs[0].internal); out = {0: [(LEVEL_UNIT, 'U')]}; terrain = ptr.get(0); portals = ptr.get((terrain or 0) + 4)
    if terrain is not None and portals is not None:
        count, = struct.unpack_from('>H', data, terrain + 2)
        out[0] += [(o, 'U') for o in range(portals + 0x84, portals + 0x100 * count, 0x100) if o + 4 <= len(data)]
    k, root = {source: (section, target) for section, source, target in relocs[0].external}.get(0x74, (None, 0))
    if k not in relocs or parts[k][0] != 7: return out
    data = parts[k][3]; ptr = dict(relocs[k].internal); out[k] = []
    for field in (0xc, 0x1c):
        a = ptr.get(root + field + 4)
        if a is None: continue
        count, = struct.unpack_from('>I', data, root + field)
        out[k] += [(o, 'o') for o in range(a + 0x50, min(a + 0x90 * count, len(data) - 3), 0x90)]
    return out


RULES = {7: dtp_classes, 8: script_classes, 10: material_classes, 13: map_classes}


def section_classes(typ, data, rel, **more):
    """class of every word of the section; None: this type has no rule here, or the section is not built like one of it"""
    rule = RULES.get(typ)
    try: return rule(data, rel, **more) if rule else None
    except (struct.error, IndexError, KeyError, RecursionError): return None


def classes(parts, relocs, symbols=None):
    """{section index: class of every word} for the sections of a DRM with a rule; relocs = {index: parsed relocations}; symbols
    (a dict): gets {index: symbol_fields()} of every script, the (offset, 'w') of every data table and unit_fields()"""
    def more(k): return dict(symbols=symbols.setdefault(k, [])) if symbols is not None and parts[k][0] in (7, 8) else {}
    out = {k: section_classes(parts[k][0], parts[k][3], r, **more(k)) for k, r in relocs.items()}
    out.update(navmesh(parts, relocs)); out = {k: c for k, c in out.items() if c is not None}
    try: units = unit_fields(parts, relocs)
    except struct.error: units = {}
    for k, fields in units.items():
        if k not in out: out[k] = np.zeros(len(parts[k][3]) // 4, np.uint8)
        for o, kind in fields: out[k][o // 4] = S32 if kind == 'U' else S16
        if symbols is not None: symbols.setdefault(k, []).extend(fields)
    return out
