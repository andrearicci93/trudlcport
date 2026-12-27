"""pc_layout.py - the finished PC DRM laid out from the sections the installer converts anyway (patch source 'layout').

The other sources of scripts/install_dlc.py hand the patch loose pieces; the patch then carried the section table, the relocation
tables with the new section numbers and the order. This module knows how the port writes a DRM:
  1. order: the sections in the order of the Xbox DRM without its shader libraries (type 9), then the PC shader libraries by
     number, a library the port made itself right behind the PC library whose place it takes;
  2. section table: type, flags and load mask of the Xbox entry, sizes of the finished sections, version of the entry with the
     same type, number and sizes in one of the PC DRMs the file's copies come from, else the Xbox version;
  3. relocation tables: the Xbox table in PC byte order, only the section numbers of pointers into other sections move with 1; a
     pointer into a script the PC game holds in another version goes to the same function, prototype or member there;
  4. a Wave: its pre-header and the space of the sound (tools/xma_length.py), the sound is filled in later;
  5. an animation, data table, script or material the kit names from the PC game with the number and the size of the converted one is
     taken from there, a data table also when the DLC gave it a trailer; the file's list 'take' names the exceptions;
  6. scripts: a Symbol above 16348 is 480 higher on the PC (docs/data/dlc_symbol_shift.json);
  7. data tables: a word with the number of another data table of the file is that number, also without a relocation entry (106 000
     words; about 900 are another number, and tables of the base game hold such numbers by chance: 'take' names those);
  8. a data table with a record list in its head (RECORDS): a record has 0x24 bytes on the Xbox and 0x28 on the PC, so the list and
     the section grow and everything behind it moves, the pointers with it (docs/ENGINE.md 5.3).
Numbers of sections that differ on the PC: tools/section_numbers.py; without its table they stay as on the Xbox. Not exact: a
patch source, the patch carries the rest and the installed file is checked by md5. The same on every PC.
Self-test: python -I tools/release/test_pc_layout.py
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import script_conv
import xma_length

ENTRY = 'iBBHIII'                             # size, type, 0, version, relocation bytes << 8 | flags, number, load mask
TEXTURE, WAVE, DATA, SCRIPT, SHADERS, MATERIAL = 5, 6, 7, 8, 9, 10
NO_NUMBER = (0, 0xffffffff)
UNNUMBERED = (0, 13)                          # general and collision sections: number 0 on both
COPIED = (2, 7, 8, 10)                        # animation, data table, script, material
TRAILER = 36                                  # bytes some data tables of the DLC have behind those of the base game (docs/ENGINE.md 2.2)
TRAILER_ENDS = (bytes.fromhex('cafebabe'), bytes.fromhex('bebafeca'))
CONVERTED, PLAIN, NARROW = -1, -2, -3         # instead of the index of a PC copy: the converted Xbox section; without rule 7; without 7 and 8
RECORDS, XBOX_RECORD, PC_RECORD, BLOCK = (0x34, 0x38), 0x24, 0x28, 16      # u16 count and pointer of a record list; blocks begin at 16 bytes
WAVE_HEAD = 16
MATERIAL_SHADERS, MATERIAL_FLAGS = 0x28, 0x4d  # 4 numbers of shader libraries; two render flags, {6, 0} on the Xbox is {3, 3} on the PC


class Section:
    """one section of the finished DRM; reloc: the bytes of its relocation table"""
    __slots__ = ('typ', 'sid', 'version', 'flags', 'mask', 'reloc', 'data')

    def __init__(self, typ, sid, version, flags, mask, reloc, data):
        self.typ, self.sid, self.version, self.flags, self.mask, self.reloc, self.data = typ, sid, version, flags, mask, reloc, data

    def entry(self):
        return struct.pack('<' + ENTRY, len(self.data), self.typ, 0, self.version, len(self.reloc) << 8 | self.flags, self.sid, self.mask)


def table(raw, endian):
    """[(size, type, 0, version, relocation bytes, flags, number, load mask)] of a decompressed DRM (bytes or LazyCdrm)"""
    e = '>' if endian == 'be' else '<'; count, = struct.unpack(e + 'i', raw[20:24])
    return [(size, typ, pad, version, packed >> 8, packed & 255, sid, mask)
            for size, typ, pad, version, packed, sid, mask in struct.iter_unpack(e + ENTRY, raw[24:24 + 20 * count])]


def same_places(old, new):
    """for every section of the Xbox DRM without its shader libraries (old: their types) the index of the one made from it in the finished DRM
    (new: its types), or None when that has another order. A texture the port put between them is stepped over"""
    out, k = [], 0
    for typ in old:
        while k < len(new) and new[k] == TEXTURE != typ: k += 1
        if k == len(new) or new[k] != typ: return None
        out.append(k); k += 1
    return out


def wave(data):
    """a Wave section as the kit mutes it: the pre-header, then zeros for as many samples as the Xbox sound has"""
    head = struct.pack('<4I', *struct.unpack('>4I', data[:WAVE_HEAD]))
    return head + bytes(xma_length.pc_size(xma_length.samples(data[WAVE_HEAD:])) - WAVE_HEAD)


def numbered(typ, sid, data, rel, symbols, numbers):
    """a converted section with the PC numbers in its id fields (relocation table rel) and in its symbols: Symbols and numbers of
    texts, Waves ('w'), units and objects (field_types.classes)"""
    fields = rel.id_offsets()
    if not fields and not symbols: return data
    out = bytearray(data); names = dict(t=numbers.text, u=numbers.unit, U=numbers.unit, o=numbers.object, n=lambda old: 1)
    for o, target in fields.items():
        if o + 4 > len(out): continue
        old, = struct.unpack_from('<I', out, o)
        if old not in NO_NUMBER: struct.pack_into('<I', out, o, numbers.reference(typ, sid, o, target, old))
    for o, kind in ((o, kind) for o, kinds in symbols for kind in kinds):
        if kind == 'w':
            old, = struct.unpack_from('<I', out, o)
            if old not in NO_NUMBER: struct.pack_into('<I', out, o, numbers.number(WAVE, old))
            continue
        at = o + 2 * (kind in 'bn'); old, = struct.unpack_from('<H', out, at)
        struct.pack_into('<H', out, at, names.get(kind, numbers.symbol)(old))
    return bytes(out)


def loose_numbers(data, rel, tables, others=()):
    """a converted data table with the PC number in every word that holds the number of another data table of the file; no relocation
    entry names these words. tables = {Xbox number: PC number} of the data tables whose number changes, others: words with the number
    of something else"""
    words = np.frombuffer(data, '<u4', len(data) // 4); hits = np.flatnonzero(np.isin(words, np.fromiter(tables, np.uint32, len(tables))))
    if not len(hits): return data
    out = words.copy(); fixed = rel.id_offsets().keys() | set(rel.pointer_offsets()) | set(others)
    for w in hits.tolist():
        if 4 * w not in fixed: out[w] = tables[int(words[w])]
    return out.tobytes() + data[4 * len(words):]


def filled(size):
    """size rounded up to the next block"""
    return -(-size // BLOCK) * BLOCK


class Widened:
    """a data table whose record list begins at start (count records) and whose next block begins at stop, as the PC has it: one word
    of 0 behind every record"""
    def __init__(self, start, count, stop):
        self.start, self.count, self.stop = start, count, stop; self.end = filled(start + PC_RECORD * count)

    def get(self, offset, default=None):
        """where the byte at this offset of the Xbox section is (used like the maps of new_places())"""
        if offset < self.start: return offset
        if offset >= self.stop: return offset + self.end - self.stop
        return offset + (PC_RECORD - XBOX_RECORD) * min((offset - self.start) // XBOX_RECORD, self.count)

    def data(self, data):
        """the section with the wider list"""
        records = [data[a:a + XBOX_RECORD] + bytes(PC_RECORD - XBOX_RECORD) for a in range(self.start, self.start + XBOX_RECORD * self.count, XBOX_RECORD)]
        return (data[:self.start] + b''.join(records)).ljust(self.end, b'\0') + data[self.stop:]

    def relocs(self, rel):
        """its relocation table"""
        return R.Reloc([(self.get(a), self.get(b)) for a, b in rel.internal], [(k, self.get(a), b) for k, a, b in rel.external],
                       [(t, self.get(a)) for t, a in rel.idref_a], rel.unk3, [(t, self.get(a)) for t, a in rel.idref])


def widened(data, rel):
    """the Widened of an Xbox data table (its bytes and relocation table), None: no record list of the Xbox size in its head"""
    if len(data) < RECORDS[1] + 4: return None
    count, zero = struct.unpack_from('>2H', data, RECORDS[0]); start = dict(rel.internal).get(RECORDS[1])
    if not count or zero or start is None: return None
    stop = min((b for a, b in rel.internal if b > start), default=len(data))
    return Widened(start, count, stop) if stop == filled(start + XBOX_RECORD * count) else None


def with_order(rel, place):
    """the relocation table in PC byte order, its section numbers sent through place; None: a target is not there"""
    if any(k not in place for k, _, _ in rel.external): return None
    return R.write(R.Reloc(rel.internal, [(place[k], a, b) for k, a, b in rel.external], rel.idref_a, rel.unk3, rel.idref), 'le')


class Copies:
    """the PC sections the kit names for a file: listed = [(table entry, relocation bytes, data, table of its DRM)] in the order of
    the kit, first = {(type, number): index in listed}, rows = {(type, number): [table entries]} of all PC DRMs they come from"""
    def __init__(self):
        self.listed, self.first, self.rows = [], {}, {}

    def see(self, rows):
        """remember the section table of one PC DRM"""
        for r in rows: self.rows.setdefault((r[1], r[6]), []).append(r)

    def add(self, k, rel, data, rows):
        """section k of a PC DRM with this table"""
        self.first.setdefault((rows[k][1], rows[k][6]), len(self.listed)); self.listed.append((rows[k], rel, data, rows))

    def in_place(self, n, typ, data):
        """listed copy n as bytes that take the place of the converted section data: the same size, or a data table the DLC gave a
        trailer (then the converted trailer behind it); else None"""
        copy = self.listed[n][2]
        if len(copy) == len(data): return copy
        return copy + data[-TRAILER:] if typ == DATA and len(copy) == len(data) - TRAILER and data[-4:] in TRAILER_ENDS else None

    def usual(self, typ, sid, data):
        """rule: a listed copy with the number of the converted section data that can take its place is the finished section (COPIED);
        else CONVERTED"""
        n = self.first.get((typ, sid), CONVERTED)
        return n if typ in COPIED and n != CONVERTED and self.in_place(n, typ, data) is not None else CONVERTED

    def version(self, typ, sid, size, rel_size, default):
        """version of a PC section with this type, number and these sizes, else default"""
        return next((r[3] for r in self.rows.get((typ, sid), ()) if (r[0], r[4]) == (size, rel_size)), default)

    def section(self, n, sid, places, converted=b'', instead=b'', taken=()):
        """listed copy n with the number sid instead of the converted section with these bytes. converted: the relocation table of the
        Xbox section, right when both have one layout, but for the place inside a section that is a PC copy too (taken = their
        indexes): there the copy knows it. Else the pointers of the copy go to the sections with the same type and number, places =
        {(type, number): index}, one that is not in the file to section 0"""
        row, rel, copy, rows = self.listed[n]; data = self.in_place(n, row[1], instead) or copy
        if rel != converted and data is copy:
            rel, had = R.parse(rel, 'le'), R.parse(converted, 'le'); place = {k: places.get((rows[k][1], rows[k][6]), 0) for k, _, _ in rel.external}
            if (rel.internal, rel.idref, rel.idref_a) != (had.internal, had.idref, had.idref_a): converted = with_order(rel, place)
            else:
                known = {(place[k], a): b for k, a, b in rel.external if place[k] in taken}
                had.external = [(k, a, known.get((k, a), b)) for k, a, b in had.external]; converted = R.write(had, 'le')
        return Section(row[1], sid, row[3], row[5], row[7], converted, data)


def libraries(kept, recipes, copies, numbers):
    """the shader libraries of the file in their order: the port's own (recipes = {number: bytes}), the PC libraries they stand
    behind and those the materials name; without a table of numbers all PC libraries at hand"""
    hand = {n for t, n in copies.first if t == SHADERS}; wanted = {numbers.behind(n)[0] for n in recipes}; out = []
    for s in kept:
        if s.typ == MATERIAL and len(s.data) >= MATERIAL_SHADERS + 16: wanted.update(struct.unpack_from('<4I', s.data, MATERIAL_SHADERS))
    for n in sorted((hand & wanted if numbers.md5 else hand) | set(recipes), key=lambda n: (numbers.behind(n)[:2], n)):
        if n in recipes: out.append(Section(SHADERS, n, numbers.behind(n)[2], 0, 0xffffffff, b'', recipes[n]))
        else: out.append(copies.section(copies.first[SHADERS, n], n, {}))
    return out


class Names:
    """the Symbols as the map {Xbox: PC} script_conv.offset_map reads"""
    def __init__(self, numbers): self.numbers = numbers
    def __contains__(self, old): return True
    def __getitem__(self, old): return self.numbers.symbol(old)


def new_places(part, rel, copy, numbers):
    """{offset in the Xbox script: offset in the PC script} of its functions, prototypes and members when the PC game holds another
    version of it (tools/script_conv.py offset_map, by the names); {} when both have one layout"""
    other = R.parse(copy[1], 'le')
    if other.internal == rel.internal: return {}
    try: found = script_conv.offset_map(part[3], rel, copy[2], other, Names(numbers))
    except (struct.error, IndexError, TypeError): found = {}
    return {**found, **numbers.places(part[1])}


def follow(rel, jumps):
    """the relocation table with its pointers into PC scripts moved to where the target is there; jumps = {section: new_places()}"""
    if not any(jumps.get(k) for k, _, _ in rel.external): return rel
    return R.Reloc(rel.internal, [(k, a, jumps.get(k, {}).get(b, b)) for k, a, b in rel.external], rel.idref_a, rel.unk3, rel.idref)


def pc_material(data, recipes, numbers):
    """a converted material with the PC's flags (tools/material_convert.py) and the shader libraries of the port that are in this
    file; for one that is not: the PC library it stands behind"""
    if data[MATERIAL_FLAGS:MATERIAL_FLAGS + 2] == b'\6\0': data = data[:MATERIAL_FLAGS] + b'\3\3' + data[MATERIAL_FLAGS + 2:]
    names = struct.unpack_from('<4I', data, MATERIAL_SHADERS)
    names = [numbers.behind(n)[0] if numbers.behind(n)[1] and n not in recipes else n for n in names]
    return data[:MATERIAL_SHADERS] + struct.pack('<4I', *names) + data[MATERIAL_SHADERS + 16:]


def converted(typ, old, sid, row, data, rel, symbols, tables, recipes, numbers):
    """the converted section with number old as Section with the number sid; row: its Xbox table entry; tables: see loose_numbers(),
    None = a data table without the numbers no relocation entry names"""
    if typ == DATA and tables is None: symbols = [q for q in symbols if q[1] != 'w']
    elif typ == DATA and tables: data = loose_numbers(data, rel, tables, [o for o, _ in symbols])
    data = numbered(typ, old, data, rel, symbols, numbers)
    if typ == MATERIAL and len(data) >= MATERIAL_SHADERS + 16: data = pc_material(data, recipes, numbers)
    return Section(typ, sid, row[3], row[5], row[7], b'', data)


def kept_sections(rows, parts, made, recipes, copies, take, numbers, fixes=None):
    """the sections of the Xbox DRM that stay, in their order; rows: its table(), the others as in lay_out()"""
    keep = [k for k, p in enumerate(parts) if p[0] != SHADERS]; place = {k: j for j, k in enumerate(keep)}; places = {}; out = []
    if not numbers.md5: numbers = type(numbers)({parts[k][:2]: copies.listed[n][0][6] for k, n in take.items() if n >= 0})
    sids = [parts[k][1] if parts[k][0] in UNNUMBERED else numbers.number(*parts[k][:2]) for k in keep]
    for j, k in enumerate(keep): places.setdefault((parts[k][0], sids[j]), j)
    tables = {parts[k][1]: sid for sid, k in zip(sids, keep) if parts[k][0] == DATA and parts[k][1] != sid}
    pieces = [made(k) for k in keep]; wider = {k: widened(parts[k][3], p[1]) for k, p in zip(keep, pieces) if parts[k][0] == DATA and take.get(k) != NARROW}
    pieces = [(wider[k].data(p[0]), wider[k].relocs(p[1]), [(wider[k].get(o), q) for o, q in p[2]]) if wider.get(k) else p for k, p in zip(keep, pieces)]
    picks = [take[k] if k in take else copies.usual(parts[k][0], sid, p[0]) for sid, k, p in zip(sids, keep, pieces)]
    jumps = {k: new_places(parts[k], p[1], copies.listed[n], numbers) for k, p, n in zip(keep, pieces, picks) if parts[k][0] == SCRIPT and n >= 0}
    jumps.update({k: w for k, w in wider.items() if w}); taken = {j for j, n in enumerate(picks) if n >= 0}
    for sid, k, (data, rel, symbols), n in zip(sids, keep, pieces, picks):
        typ, old = parts[k][:2]; row = rows[k]
        if n < 0:
            s = converted(typ, old, sid, row, data, rel, symbols, tables if n == CONVERTED else None, recipes, numbers)
            s.reloc = with_order(follow(rel, jumps), place) or b''
        else: s = copies.section(n, sid, places, with_order(follow(rel, jumps), place) or b'', data, taken); s.flags, s.mask = row[5], row[7]
        if fixes: s.data = fixes.apply(typ, old, s.data, data, parts[k][3], numbers)
        s.version = numbers.version(typ, sid, copies.version(typ, sid, len(s.data), len(s.reloc), row[3])) if typ in (DATA, SCRIPT) else row[3]
        out.append(s)
    return out


def for_pc_file(parts, typed, found, pc, numbers):
    """the scripts and data tables of an Xbox DRM (the title update's) as they would stand in a PC DRM that has its own sections:
    relocation table, then data, one section after the other, with the numbers of the PC and pointers to the sections of that DRM.
    parts, pc: install_dlc.drm_parts of both; typed, found: typed_swap.convert() of parts"""
    place = {}; jumps = {}; out = bytearray(); relocs = found['relocs']
    for k, p in enumerate(pc): place.setdefault(p[:2], k)
    names = [p[:2] if p[0] in UNNUMBERED else (p[0], numbers.number(*p[:2])) for p in parts]
    for k, name in enumerate(names):
        if name[0] == SCRIPT and name in place and k in relocs: q = pc[place[name]]; jumps[k] = new_places(parts[k], relocs[k], (None, q[2], q[3]), numbers)
    for k, (typ, sid, _, _) in enumerate(parts):
        if typ not in (DATA, SCRIPT) or k not in typed: continue
        rel = follow(relocs[k], jumps)
        out += R.write(R.Reloc(rel.internal, [(place.get(names[q], 0), a, b) for q, a, b in rel.external], rel.idref_a, rel.unk3, rel.idref), 'le')
        out += numbered(typ, sid, typed[k], rel, found['symbols'].get(k, ()), numbers)
    return bytes(out)


def lay_out(raw, parts, made, recipes, copies, take, numbers, fixes=None):
    """the finished DRM as bytes. raw, parts: the Xbox DRM (install_dlc.drm_parts); made(k) = (data, relocation table with Xbox
    section numbers, Symbols as in numbered()) of the converted section k; recipes: {number: the port's shader library}; take: {k:
    index of the listed PC copy that section k is, or CONVERTED, PLAIN or NARROW} where Copies.usual() is wrong; fixes: a
    section_fixes.Fixes, what the port changed in single words"""
    out = kept_sections(table(raw, 'be'), parts, made, recipes, copies, take, numbers, fixes); out += libraries(out, recipes, copies, numbers)
    head = struct.unpack_from('>6i', raw, 0); names = 24 + 20 * head[5]
    body = [struct.pack('<6i', *head[:5], len(out)), *(s.entry() for s in out), raw[names:names + head[1] + head[2]]]
    for s in out: body += (s.reloc, s.data)
    return b''.join(body)
