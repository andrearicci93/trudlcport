"""section_fixes_build.py - make docs/data/section_fixes.json: the words of Xbox DLC sections the port changed and no rule gives.

Every DRM of the kit with an Xbox source is laid out by the installer's own functions (rules, byte orders, numbers, the PC sections
the kit names), without this table and without a patch, and compared with the build word by word. A word that is wrong goes into the
table when most files with the section want the same: as the kind of number it holds, as another byte order of the Xbox word, as the
place where the Xbox section holds it, or as a value with what it is. Left out and only counted: a word a file with the same section has right or wants otherwise, a word the PC
game holds at the same place of the section with that number or (many words) of one with that size, a section of another size.
Run it after section_orders_build.py and section_numbers_build.py. Reads build, Xbox files, PC archives and kit, writes the table.
usage: python -I section_fixes_build.py --baseline BUILD --pc PC_FOLDER --dlc XBOX_FOLDER --index FOLDER --kit KIT [--jobs N]
       [--out FILE] [--list]
--index: folder for the PC-copy index (large, made from game files: not in the repository); --list: also print the words left out
"""
import argparse
import collections
import json
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import build_patches_kit as K
import drm_reloc as R
import install_dlc as I
import parallel
import pc_layout as L
import section_fixes as SF
import section_numbers as SN
import typed_swap

TYPES = (0, 7, 8, 10, 11)
NUMBERS = (7, 6, 10, 9, 8, 5, 11)             # section types a word may name, the likely ones first
MAX_NUMBER = 1 << 16
MIN_NAMED = 255                               # a small value may be a number of a section by chance
MANY = 16                                     # changed values from which on the PC sections of the same size are looked at too


class PcSections:
    """the PC sections next to a finished one, read once per process"""
    def __init__(self, index, arcs): self.index, self.arcs, self.kept = index, arcs, {}

    def data(self, places):
        """the bytes of the sections at these places (pc_copies.PCIndex), each content once"""
        found = {q[6]: q for q in places}
        for md5, (a, h, spec, part, k, size, _) in found.items():
            if md5 not in self.kept:
                raw = I.LazyCdrm(self.arcs[a].read_hash(h, spec, lazy=True)); self.kept[md5] = raw[slice(*I.drm_part_spans(raw)[1][k][1])]
        return [self.kept[md5] for md5 in found]

    def hold(self, typ, number, data, offsets):
        """the offsets whose word a PC section with this type and number has at the same place, and, for many of them, one of the same
        type and size"""
        out = {o for d in self.data(self.index.near('d', typ, number)) for o in offsets if d[o:o + 4] == data[o:o + 4]}
        if len(offsets) >= MANY:
            for d in self.data(self.index.size('d', typ, len(data))):
                same = {o for o in offsets if d[o:o + 4] == data[o:o + 4]}
                if len(same) >= MANY: out |= same
        return out


def laid_out(e, base, dirs):
    """(Xbox sections that stay, their converted bytes, sections laid out, finished sections) of a kit entry"""
    q = e['source']; src = K.arcs(dirs)[q['archive']].read(q['name'], q['spec']); raw = I.cdrm_decode(src, 'be'); a = e.get('pc_also')
    pieces = I.Pieces(K.arcs(dirs)[a['archive']].read(a['name'], a['spec']) if a else None); b, why = I.pc_sections(e, K.arcs(dirs), pieces)
    want = dict(e, conv=dict(formats=K.formats_md5()), fieldtyp=dict(orders=K.orders_md5()), layout=dict(numbers=K.numbers_md5()))
    if not why: b, why = I.conversions(dict(want, aux=[k for k in e['aux'] if k in ('conv', 'fieldtyp', 'xtex')]), K.arcs(dirs), src, pieces=pieces)
    if why: raise RuntimeError('%s: %s' % (e['rel'], why))
    with open(os.path.join(base, 'mods', e['rel']), 'rb') as f: new = I.cdrm_decode(f.read(), 'le')
    own = {q['sid'] for q in (e.get('shdr') or {}).get('libs', ())}; pieces.libs = {i: d for t, i, _, d in I.drm_parts(new, 'le')[1] if t == L.SHADERS and i in own}
    want['layout']['take'] = K.layout_plan(want, raw, new, pieces); b, why = I.layout_aux(want, raw, pieces)
    keep = K.laid_sections(raw); parts = I.drm_parts(raw, 'be')[1]
    return [parts[k] for k in keep], [pieces.typed.get(k, b'') for k in keep], I.drm_parts(b, 'le')[1], I.drm_parts(new, 'le')[1]


def kind_of(xbox, word, want, o, numbers):
    """(names or values, kind) of a word: xbox = the bytes of the Xbox section or None (another size), word: the converted one"""
    if want == word: return 'names', 0
    for form in sorted(typed_swap.word_forms(b'\0' * 4)) if xbox else ():
        if SF.ordered('=%d' % form, xbox, o) == want: return 'names', '=%d' % form
    for t in NUMBERS if 0 < word < MAX_NUMBER else ():
        if numbers.number(t, word) == want: return 'names', t
    for kind in 'uo':
        if SF.named(kind, word, numbers) == want: return 'names', kind
    return 'values', want


def elsewhere(xbox, word, near):
    """the place of a word (u32) in the Xbox section, the one nearest to near; None: not there, or a small number that says nothing"""
    if word < MAX_NUMBER: return None
    places = np.flatnonzero(np.frombuffer(xbox, '>u4', len(xbox) // 4) == word)
    return int(4 * places[np.abs(4 * places - near).argmin()]) if len(places) else None


def meaning(typ, x, o, want, here):
    """what a changed value is, by the place of the word (docs/ENGINE.md 17.1); here: numbers of the finished file's data tables and Waves"""
    if typ == 7 and want > MIN_NAMED and want in here: return 'number of a data table or a Wave of the file'
    if typ == 10:
        at = R.parse(x[2], 'be').id_offsets()
        if at.get(o - 12) == L.TEXTURE: return 'slot of a texture in the shader of the PC'
        return 'parameter of the shader of the PC'
    if typ == 8: return 'size, place or call in the script class of the PC'
    if typ == 7: return 'value the port corrected'
    return 'field of the level'


def one(job):
    """{(type, Xbox number, size): (times it is there, {offset: Counter of (kind of row, kind, meaning)})} of one DRM, and what was left out"""
    e, base, dirs, index = job; out, left = {}, collections.Counter(); numbers = SN.Numbers(); pc = PcSections(K.pc_index(index), K.arcs(dirs))
    old, plains, laid, new = laid_out(e, base, dirs); at = L.same_places([p[0] for p in old], [p[0] for p in new])
    if at is None: raise RuntimeError('%s: not in the order of the Xbox DRM' % e['rel'])
    new = [new[k] for k in at]; here = {p[1] for p in new if p[0] in (L.DATA, L.WAVE)}
    for x, plain, a, b in zip(old, plains, laid, new):
        if x[0] not in TYPES: continue
        if len(a[3]) != len(b[3]): left['another size'] += K.wrong_bytes(a[3], b[3]); continue
        key = x[0], x[1], len(b[3]); times, rows = out.setdefault(key, (0, {})); out[key] = times + 1, rows
        if a[3] == b[3]: continue
        n = len(a[3]) // 4; wide = L.widened(x[3], R.parse(x[2], 'be')) if x[0] == L.DATA and len(plain) != len(b[3]) else None
        if wide: plain = wide.data(plain)
        same = len(plain) == len(b[3]); found = {}
        for w in np.flatnonzero(np.frombuffer(a[3], '<u4', n) != np.frombuffer(b[3], '<u4', n)).tolist():
            o = 4 * w; want, = struct.unpack_from('<I', b[3], o)
            found[o] = kind_of(None if wide else x[3], struct.unpack_from('<I', plain, o)[0], want, o, numbers) if same else ('values', want)
        held = pc.hold(b[0], b[1], b[3], [o for o, q in found.items() if q[0] == 'values']); left['in the PC game, same place'] += len(held)
        for o, (what, kind) in found.items():
            if o in held: continue
            place = elsewhere(x[3], kind, o) if what == 'values' else None
            if place is not None: what, kind = 'moved', place
            rows.setdefault(o, collections.Counter())[what, kind, meaning(x[0], x, o, kind, here) if what == 'values' else ''] += 1
    return e['rel'], out, left


def make(total, left, show=False):
    """the table from the votes of all files"""
    out = dict(names=[], moved=[], values=[])
    for (typ, number, size), (times, rows) in sorted(total.items()):
        kinds = collections.defaultdict(list)
        for o, votes in sorted(rows.items()):
            (what, kind, means), n = max(sorted(votes.items(), key=str), key=lambda q: q[1])
            if 2 * n <= times:
                left['other files want something else'] += sum(votes.values())
                if show: print('left: type %d number %d, %d bytes, +%#x: %d of %d' % (typ, number, size, o, n, times))
            elif what == 'names': kinds['names', kind].append(o)
            else: kinds[what, means if what == 'values' else typed_swap.S32] += (o, kind)
        for (what, kind), rest in kinds.items(): out[what].append([typ, number, size, kind, *rest])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for k in ('--baseline', '--pc', '--dlc', '--index', '--kit'): ap.add_argument(k, required=True)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default=SF.PATH); ap.add_argument('--list', action='store_true')
    a = ap.parse_args(); t0 = time.time(); index = K.PCC.index(a.pc, a.index); total, left = {}, collections.Counter()
    with open(os.path.join(a.kit, 'manifest.json'), encoding='utf-8') as f: entries = [e for e in json.load(f)['files'] if 'layout' in e['aux']]
    for rel, found, more in parallel.run(one, [(e, a.baseline, (a.pc, a.dlc), index) for e in sorted(entries, key=lambda e: -e['size'])], a.jobs):
        left.update(more)
        for key, (times, rows) in found.items():
            had, all_rows = total.get(key, (0, {})); total[key] = had + times, all_rows
            for o, votes in rows.items(): all_rows.setdefault(o, collections.Counter()).update(votes)
    table = make(total, left, a.list); SF.dump(dict(table, md5=''), a.out); fixes = SF.Fixes(a.out)
    print('%d DRMs, %.0f s -> %s, %d bytes, md5 %s' % (len(entries), time.time() - t0, a.out, os.path.getsize(a.out), fixes.md5))
    print({k: len(table[k]) for k in SF.KEYS}, 'left out', dict(left))


if __name__ == '__main__':
    main()
