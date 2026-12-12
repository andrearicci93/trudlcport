"""Base-twin check of a converted DLC tree (read-only).

Oracle: an Xbox DLC section (types 2 / 7 / 8 / 11) whose normalised content equals an Xbox base content of the same id
(generic_store xb_hash) is a copy the DLC did not change, so its PC section should equal the PC base content of the
mapped id (generic_store pc_store). Every word that differs is reported and classified:
  u16swap   PC word = the base word with its two u16 halves swapped (a u32 written as two u16)
  bswap     PC word = the base word byte-reversed (left in Xbox order)
  zero      PC word 0, base non-zero
  other     anything else
Relocated words (pointers, id references) are counted apart, not classified.
'strict' = the Xbox base content stored in xb_store (the one the PC store was built against) has the same hash;
'loose' = the hash matches another Xbox base version of that id (the PC base content may be another version).
Second check, for base sections the DLC changed (Xbox DLC content != Xbox base content): when the Xbox DLC section, the
Xbox base section (xb_store), the PC base section and the PC DLC section have one size and the Xbox relocation offsets
are equal, every word the DLC left equal to the Xbox base must be the PC base word ('word faults' below).
Sections of another size or relocation layout (e.g. scripts the converter wrote longer) are counted and skipped.

Inputs: the converter's section store (work/generic/store.pkl, tools/generic_store.py), the id map (tools/dlc_generic.py),
the Xbox DLC packages (tools/convert_dlc.py raw_dlc); renumbered DLC scripts from docs/data/script_clash_ids.json when
that file exists (else none).
usage (from the repository root): python -I tools/base_twin_check.py TREE [--detail N]
      exit 0 = nothing differs, 1 = a section or word differs (listed)
"""
import sys, os, struct, collections
import json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R
import generic_store as GS, dlc_generic as DG
import convert_dlc as CD
from drm import cdrm_decode, sections_with_data

TYPES = (2, 7, 8, 11)
CLASH_FILE = os.path.join(HERE, '..', 'docs', 'data', 'script_clash_ids.json')


def clash_ids():
    """{old PC id: new PC id} of the renumbered type-8 sections (empty without docs/data/script_clash_ids.json)"""
    if not os.path.exists(CLASH_FILE): return {}
    return {e['old']: e['new'] for e in json.load(open(CLASH_FILE, encoding='utf-8'))['ids'] if e['type'] == 8}


def classify(b, p):
    if p == ((b >> 16) | ((b & 0xffff) << 16)): return 'u16swap'
    if p == struct.unpack('<I', struct.pack('>I', b))[0]: return 'bswap'
    if p == 0: return 'zero'
    return 'other'


def reloc_layout(blob, e):
    r = R.parse(blob, e)
    return set(r.pointer_offsets()) | set(r.id_offsets())


def words_check(f, t, x, xs, D, pool, st, I, clash, tot, wrows, detail):
    """DLC-changed base section: the words the DLC left equal to the Xbox base must be the PC base words
    (only with one layout: Xbox DLC, Xbox base, PC base and PC DLC of one size, Xbox relocation offsets equal)"""
    key = (t, x['id']); xb = st['xb_store'].get(key)
    if xb is None: return
    nid = I(t, x['id'])
    ks = pool.get((t, nid), []) or (pool.get((t, clash[nid]), []) if t == 8 and nid in clash else [])
    base = st['pc_store'].get((t, nid))
    if len(ks) != 1 or base is None: return
    s = D.sections[ks[0]]
    if not (len(x['data']) == len(xb['data']) == len(base['data']) == len(s.data)):
        tot['words: DLC-changed base sections, other size (skipped)'] += 1; return
    if reloc_layout(x['reloc'], 'be') != reloc_layout(xb['reloc'], 'be'):
        tot['words: DLC-changed base sections, other relocations (skipped)'] += 1; return
    relo = reloc_layout(s.reloc, 'le') if s.reloc else set()
    tot['words: DLC-changed base sections checked'] += 1
    c = collections.Counter(); ex = []
    for o in range(0, len(s.data) - 3, 4):
        if x['data'][o:o + 4] != xb['data'][o:o + 4]: c['DLC-changed'] += 1; continue
        if s.data[o:o + 4] == base['data'][o:o + 4]: continue
        if o in relo: c['relocated'] += 1; continue
        pw = struct.unpack_from('<I', s.data, o)[0]; bw = struct.unpack_from('<I', base['data'], o)[0]
        k = classify(bw, pw); c[k] += 1
        if len(ex) < detail: ex.append((o, bw, pw, k))
    bad = sum(v for k, v in c.items() if k not in ('DLC-changed', 'relocated'))
    if not bad: tot['words: checked sections clean'] += 1; return
    for k, v in c.items(): tot['words: ' + k] += v
    wrows.append((f, t, s.id, c, ex))


def main(argv):
    tree = argv[0]; detail = int(argv[argv.index('--detail') + 1]) if '--detail' in argv else 0
    st = GS.load(); I = DG.DlcIds(); clash = clash_ids()
    tot = collections.Counter(); rows = []; wrows = []
    for r, _, fs in os.walk(tree):
        for f in sorted(fs):
            if not f.lower().endswith('.drm'): continue
            raw, _ = CD.raw_dlc(f)
            if not raw: tot['DRMs without an Xbox DLC source'] += 1; continue
            xs = sections_with_data(cdrm_decode(raw, 'be'), 'be')[1]
            D = DW.read(open(os.path.join(r, f), 'rb').read(), 'le')
            pool = collections.defaultdict(list)
            for k, s in enumerate(D.sections): pool[s.type, s.id].append(k)
            tot['DRMs'] += 1
            for x in xs:
                t = x['type']
                if t not in TYPES or x['data'] is None: continue
                key = (t, x['id']); h = GS.norm_hash(x, xs, 'be')
                if h not in st['xb_hash'].get(key, ()):
                    words_check(f, t, x, xs, D, pool, st, I, clash, tot, wrows, detail); continue
                xb = st['xb_store'].get(key)
                strict = xb is not None and xb['data'] == x['data']
                nid = I(t, x['id'])
                ks = pool.get((t, nid), []) or (pool.get((t, clash[nid]), []) if t == 8 and nid in clash else [])
                base = st['pc_store'].get((t, nid))
                if len(ks) != 1 or base is None: tot['unchanged base copies without one PC section / PC base'] += 1; continue
                s = D.sections[ks[0]]; tot['unchanged base copies'] += 1
                if s.data == base['data']: tot['equal to the PC base'] += 1; continue
                if len(s.data) != len(base['data']):
                    tot['other length than the PC base'] += 1
                    rows.append((f, t, s.id, 'strict' if strict else 'loose', 'len %d vs %d' % (len(s.data), len(base['data'])), {}, []))
                    continue
                rl = R.parse(s.reloc, 'le') if s.reloc else None
                relo = set()
                if rl:
                    relo = set(rl.pointer_offsets()) | set(rl.id_offsets())
                c = collections.Counter(); ex = []
                for o in range(0, len(s.data) - 3, 4):
                    if s.data[o:o + 4] == base['data'][o:o + 4]: continue
                    if o in relo: c['relocated'] += 1; continue
                    pw = struct.unpack_from('<I', s.data, o)[0]; bw = struct.unpack_from('<I', base['data'], o)[0]
                    k = classify(bw, pw); c[k] += 1
                    if len(ex) < detail: ex.append((o, bw, pw, k))
                if not c: tot['equal outside unaligned bytes'] += 1; continue
                tot['differ from the PC base'] += 1
                for k, v in c.items(): tot['words ' + k] += v
                rows.append((f, t, s.id, 'strict' if strict else 'loose', '', c, ex))
    for f, t, i, sl, note, c, ex in rows:
        print('%-36s type %2d id %6d %-6s %s %s' % (f, t, i, sl, note, dict(c)))
        for o, bw, pw, k in ex: print('      +0x%x base %08x PC %08x %s' % (o, bw, pw, k))
    by = collections.Counter((t, i) for f, t, i, *_ in rows)
    print('\nsections (type, id) that differ, with the number of DRMs:', dict(by.most_common()))
    print('\nDLC-changed base sections with unchanged words that differ from the PC base:')
    for f, t, i, c, ex in wrows:
        print('%-36s type %2d id %6d %s' % (f, t, i, dict(c)))
        for o, bw, pw, k in ex: print('      +0x%x base %08x PC %08x %s' % (o, bw, pw, k))
    wb = collections.Counter((t, i) for f, t, i, *_ in wrows)
    print('\nword faults per section (type, id), number of DRMs:', dict(wb.most_common()))
    for k in sorted(tot): print('  %-60s %d' % (k, tot[k]))
    return 1 if rows or wrows else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
