"""section_numbers_build.py - make docs/data/section_numbers.json: which PC number a section, Symbol or text of the Xbox DLC has.

The port keeps the order of the sections (tools/pc_layout.py), so the k-th Xbox section that is no shader library is the k-th
finished one: that pair gives a number, the id fields of both (relocation table) and the Symbol and text fields of both scripts
(tools/script_conv.py) give more. Majority over all files; what the runs get wrong for a field goes into 'references' unless the
section is a copy of the PC game. 'versions' needs --kit: the installer sees the versions of the PC DRMs that kit names. Reads the
build, the Xbox files and the kit, writes only the table.
usage: python -I section_numbers_build.py --baseline BUILD --sources SOURCES.json --pc PC_FOLDER --dlc XBOX_FOLDER --index FOLDER
       --kit KIT [--jobs N] [--out FILE]
--index: folder for the PC-copy index (large, made from game files: not in the repository)
"""
import argparse
import collections
import hashlib
import json
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import build_patches_kit as K
import drm_reloc as R
import field_types as F
import install_dlc as I
import parallel
import pc_layout as L
import script_conv
import section_numbers as SN


def symbol_votes(old, fields, new, votes):
    """count (Xbox number, PC number) of the fields (field_types.classes) with a Symbol or the number of a text, a unit or an object"""
    for o, kinds in fields:
        for kind in kinds:
            at = o + 2 * (kind == 'b'); form = 'I' if kind == 'U' else 'H'
            pair = struct.unpack_from('>' + form, old, at)[0], struct.unpack_from('<' + form, new, at)[0]
            if kind != 'n': votes[dict(t='text', u='unit', U='unit', o='object').get(kind, 'symbol')][pair] += 1


def pair(old, new, index, votes):
    """votes of one section pair, both (type, id, relocation bytes, data)"""
    typ, sid, rel_old, x = old; _, number, rel_new, n = new
    if typ not in L.UNNUMBERED: votes['section'][typ, sid, number] += 1
    a, b = R.parse(rel_old, 'be'), R.parse(rel_new, 'le'); wide = L.widened(x, a) if typ == L.DATA else None
    if wide and wide.relocs(a).internal == b.internal: a, x = wide.relocs(a), wide.data(x)
    fa, fb = sorted(a.id_offsets().items()), sorted(b.id_offsets().items()); same = len(x) == len(n) and fa == fb
    if not same and (typ != L.MATERIAL or [t for o, t in fa] != [t for o, t in fb]): return     # a material may have more parameters
    copy = typ != L.MATERIAL and bool(index.exact(hashlib.md5(n).digest()))
    for (o, t), (p, _) in zip(fa, fb):
        if o + 4 > len(x): continue
        had, = struct.unpack_from('>I', x, o); has, = struct.unpack_from('<I', n, p)
        if had in L.NO_NUMBER: continue
        votes['named'][t, had, has] += 1
        if not copy: votes['field'][typ, sid, o, (t, had, has)] += 1
    if typ == L.SCRIPT and a.internal == b.internal: symbol_votes(x, F.symbol_fields(script_conv.walk(x, a)), n, votes)


def libraries(rows, index, votes):
    """count (library the port made, (PC library before it, version))"""
    before = 0
    for r in rows:
        if r[1] != L.SHADERS: continue
        if index.near('d', L.SHADERS, r[6]): before = r[6]
        else: votes['library'][r[6], (before, r[3])] += 1


def places(old, new, index, numbers, votes):
    """count (Xbox script, offset, PC offset) of the pointers into scripts the PC game holds in another version, where
    pc_layout.new_places() does not know the place"""
    rels = [(R.parse(a[2], 'be'), R.parse(b[2], 'le')) for a, b in zip(old, new)]; known = {}
    for k, (a, b) in enumerate(zip(old, new)):
        if a[0] == L.SCRIPT and rels[k][0].internal != rels[k][1].internal and index.exact(hashlib.md5(b[3]).digest()):
            known[k] = L.new_places(a, rels[k][0], (None, b[2], b[3]), numbers)
    for a, b in rels:
        if [q[1] for q in a.external] != [q[1] for q in b.external]: continue
        for (_, _, x), (k, _, n) in zip(a.external, b.external):
            if k in known and known[k].get(x, x) != n: votes['place'][old[k][1], x, n] += 1


def one(job):
    """(file, its votes) of one DRM; with a table only those of places()"""
    row, base, dirs, index, entry, table = job
    votes = {k: collections.Counter() for k in ('section', 'named', 'field', 'symbol', 'text', 'unit', 'object', 'place', 'library', 'version')}; index = K.pc_index(index)
    with open(os.path.join(base, 'mods', row['rel']), 'rb') as f: new = f.read()
    if new[:4] != b'CDRM': return row['rel'], votes
    raw, new = I.cdrm_decode(K.entry_bytes(row['source'], dirs), 'be'), I.cdrm_decode(new, 'le')
    rows = L.table(new, 'le'); old = [r for r in L.table(raw, 'be') if r[1] != L.SHADERS]
    at = L.same_places([r[1] for r in old], [r[1] for r in rows])
    if at is None: raise RuntimeError('%s: not in the order of the Xbox DRM' % row['rel'])
    parts = I.drm_parts(raw, 'be')[1]; keep = [k for k, p in enumerate(parts) if p[0] != L.SHADERS]; made = I.drm_parts(new, 'le')[1]
    a, b, whole = [parts[k] for k in keep], [made[k] for k in at], at == list(range(len(at)))      # not whole: the port put a texture in between
    if table:
        if whole: places(a, b, index, SN.Numbers(table), votes)
        return row['rel'], votes
    for q in zip(a, b):
        if whole or q[0][0] != L.TEXTURE: pair(*q, index, votes)
    for k, fields in F.unit_fields(parts, {k: R.parse(p[2], 'be') for k, p in enumerate(parts) if p[0] in (0, L.DATA)}).items():
        n = b[keep.index(k)][3]
        if len(n) == len(parts[k][3]): symbol_votes(parts[k][3], fields, n, votes)
    libraries(rows, index, votes); copies, why = I.pc_copies(entry, K.arcs(dirs))
    if copies is None: raise RuntimeError('%s: %s' % (row['rel'], why))
    for a, b in zip(old, [rows[k] for k in at]):
        if b[1] in (L.DATA, L.SCRIPT): votes['version'][b[1], b[6], copies.version(b[1], b[6], b[0], b[4], a[3]), b[3]] += 1
    return row['rel'], votes


def most(votes):
    """{key: most frequent last item} of a Counter over (*key, item)"""
    by = collections.defaultdict(collections.Counter)
    for k, n in votes.items(): by[k[:-1]][k[-1]] += n
    return {k: max(sorted(c), key=c.__getitem__) for k, c in by.items()}


def runs(pairs):
    """[[first, shift]] of {old: new}; a run ends where the shift changes"""
    out = []; last = 0
    for old in sorted(pairs):
        if pairs[old] - old != last: last = pairs[old] - old; out.append([old, last])
    return out


def make(votes):
    """the table from the votes of all files"""
    numbers = {**most(votes['named']), **most(votes['section'])}
    symbols, texts, units, objects = ({a: b for (a,), b in most(votes[k]).items()} for k in ('symbol', 'text', 'unit', 'object'))
    fields = {k: v for k, v in most(votes['field']).items() if numbers[v[:2]] != v[2]}
    return dict(numbers={str(t): r for t in sorted({t for t, _ in numbers}) if (r := runs({a: b for (u, a), b in numbers.items() if u == t}))},
                symbols=runs({a: b for a, b in symbols.items() if a <= SN.SYMBOL_MAX}), texts=runs(texts), units=runs(units), objects=runs(objects),
                references=[[*k, v[2]] for k, v in sorted(fields.items())], places=[[*k, v] for k, v in sorted(most(votes['place']).items())],
                libraries=[[k, *v] for (k,), v in sorted(most(votes['library']).items())],
                versions=[[*k, v] for k, v in sorted(most(votes['version']).items()) if k[2] != v])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for k in ('--baseline', '--sources', '--pc', '--dlc', '--index', '--kit'): ap.add_argument(k, required=True)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default=SN.PATH)
    a = ap.parse_args(); t0 = time.time(); index = K.PCC.index(a.pc, a.index); total = {}
    with open(a.sources, encoding='utf-8') as f: rows = json.load(f)['rows']
    with open(os.path.join(a.kit, 'manifest.json'), encoding='utf-8') as f: entries = {e['rel']: e for e in json.load(f)['files']}
    rows = [r for r in rows if r['rel'] in entries and r['rel'].lower().endswith('.drm') and r['source'] and r['source']['kind'] == 'xbox']
    jobs = [(r, a.baseline, (a.pc, a.dlc), index, entries[r['rel']]) for r in sorted(rows, key=lambda r: -r['size'])]
    for table in (None, a.out):                                # 'places' needs the numbers of the first pass
        for rel, votes in parallel.run(one, [(*q, table) for q in jobs], a.jobs):
            for k, c in votes.items(): total.setdefault(k, collections.Counter()).update(c)
        SN.dump(make(total), a.out)
    table = SN.Numbers(a.out)
    print('%d DRMs, %.0f s -> %s, %d bytes, md5 %s' % (len(jobs), time.time() - t0, a.out, os.path.getsize(a.out), table.md5))
    print({k: len(table.table[k]) if k != 'numbers' else sum(map(len, table.table[k].values())) for k in SN.KEYS})


if __name__ == '__main__':
    main()
