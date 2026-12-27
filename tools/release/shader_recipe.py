"""Shader-library recipes of the release kit (issue #106, 'shdr'): kit-builder side of scripts/install_dlc.py shdr_aux.

The port's pixel-shader libraries (ids 27xx-29xx, 3100 / 3101) were made by research builders (work/ws/shader4 f9 / f10 /
f12 / f13: the Xbox shader translated, the PC light code transplanted, then the RGB bridge of B158 and the native D3D9
fixes of B133 / B271) that a player's PC cannot rerun. Each shader is recorded here as a recipe instead: every instruction
of it is taken from an instruction pool the installer rebuilds from the player's own files - the Xbox pixel shaders of
the DRM translated by xenos2sm3 (install_dlc.shader_blobs), a few PC pixel shaders of the player's archives and the
shaders of the DRM rebuilt before it - as it is ('r'), or with its registers changed (number, type, swizzle, write mask,
modifier; 'd': an xor over those bits only), and only an instruction found nowhere is stored as it is ('g', the glue). The same
recipes serve the vertex-shader libraries of a port that translated Xbox vertex shaders onto PC twins (tu_vs vsmerge):
the pools then also hold the Xbox vertex shaders of the DRM translated on the player's PC (xvs_pool: xenos2sm3_vs, the
constants on the registers of the PC game's own vertex shaders, install_dlc.vs_registers) and, after them, the vertex shaders of
the player's PC archives and the DRM's own PC libraries. The entry hash is recomputed (work/ws/shader4/f4_build.py make_hash: blake2b with a salt, the salt is stored; the prefixes of the
other builders: HASH_RULES) or read from the PC entry the shader started from; only a hash none of these gives is stored.
The library layout is rebuilt and every library is checked byte for byte against the baseline here (and by md5 at
install time).

Library: plan(raw_le, sids, xblobs, pc_rows, pc_blobs, X, pch, xvs) -> (entry['shdr'] or None, stats).
"""
import os, sys, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
for q in (os.path.join(HERE, '..', '..', 'scripts'), os.path.join(HERE, '..', 'scripts')):
    if os.path.isdir(q) and q not in sys.path: sys.path.insert(0, q)
import install_dlc as I

PMASK = 0xffffffff & ~(0x7ff | 0xff0000)        # parameter token without register number (0-10) and swizzle / mask (16-23)
WMASK = PMASK & ~(0x70001800 | 0x0f000000)      # also without register type (11-12, 28-30) and modifier (24-27): only for
                                                # an instruction no pool holds under PMASK
MAX_CAND = 64                                   # candidates compared per instruction (after the continuation)
SALTS = 1000                                    # f4_build.make_hash tries salts 0..999
HASH_RULES = (                                  # the entry-hash prefixes of the port's other shader builders (salt 0..999,
    'TRU-DLC test48g|%d|test50m|',              # then the shader): tu_batch.py (unlit / lit groups)
    'TRU-DLC test46|%d|',                       # column_shader_translate.py, tu_vs.py / tu_vs_deform.py (vertex shaders)
    'TRU-DLC test48g|%d|17r native|',           # shader_step.py / tu_batch.py (native D3D9 fixes)
    'TRU-DLC test48g|%d|',                      # fade_slots_translate.py
    'TRU-DLC test48g|%d|test50a|',              # tu_light_transplant.py
    'TRU-DLC test48g|%d|TRU-DLC look VS|',      # look_material_fix.py (vertex shaders)
    'TRU-DLC test48g|%d|TRU-DLC look 20744|')   # look_material_fix.py (pixel shaders)


def key(ins, mask=PMASK):
    """an instruction with its register numbers, swizzles and write masks cleared (WMASK: also register types and modifiers;
    def / defi / defb: only the register; dcl: the usage token kept)"""
    op = ins[0] & 0xffff
    if op == 0xfffe: return ins
    m = (1,) if op in (0x51, 0x30, 0x2f) else (2,) if op == 0x1f else range(1, len(ins))
    l = list(ins)
    for k in m:
        if k < len(l): l[k] &= mask
    return tuple(l)


class Pools:
    """the instruction pools in installer order, with the indexes the matcher needs"""
    def __init__(self, blobs):
        self.p = []; self.exact = {}; self.keyed = {}; self.wide = {}
        for b in blobs: self.add(I.sm3_instrs(b)[1])

    def add(self, ins):
        s = len(self.p); self.p.append(ins)
        for i, x in enumerate(ins):
            self.exact.setdefault(x, (s, i))
            for index, mask in ((self.keyed, PMASK), (self.wide, WMASK)):
                c = index.setdefault(key(x, mask), [])
                if len(c) < 512: c.append((s, i))


def xwords(X, w):
    """offsets in the Xbox DRM X of the big-endian words w (one vector first, else word by word), or None"""
    be = b''.join(struct.pack('>I', v) for v in w)
    k = X.find(be)
    if k >= 0: return [k + 4 * i for i in range(len(w))]
    o = [X.find(struct.pack('>I', v)) for v in w]
    return o if min(o) >= 0 else None


def recipe(blob, P, X=b''):
    """(rec, stats) for one shader; stats: instructions taken as they are / changed / stored, glue bytes, xor tokens"""
    v, ins, end = I.sm3_instrs(blob)
    n = len(blob) // 4
    if end >= n or struct.unpack_from('<I', blob, 4 * end)[0] != I.SM3_END: return None, None
    ops = []; prev = None; glue = []; st = dict(same=0, changed=0, stored=0, glue=0, xor=0, xconst=0)

    def flush():
        if glue:
            h = b''.join(struct.pack('<%dI' % len(g), *g) for g in glue); ops.append(['g', h.hex()]); st['glue'] += len(h); glue.clear()
    for x in ins:
        pick = None; dl = None
        if prev is not None and prev[1] + 1 < len(P.p[prev[0]]) and P.p[prev[0]][prev[1] + 1] == x: pick = (prev[0], prev[1] + 1); dl = []
        if pick is None and x in P.exact: pick = P.exact[x]; dl = []
        if pick is None:
            mask = PMASK if key(x) in P.keyed else WMASK
            c = (P.keyed if mask == PMASK else P.wide).get(key(x, mask))
            if c:
                cands = ([(prev[0], prev[1] + 1)] if prev is not None and prev[1] + 1 < len(P.p[prev[0]])
                         and key(P.p[prev[0]][prev[1] + 1], mask) == key(x, mask) else []) + c[:MAX_CAND]
                best = None
                for s, i in cands:
                    y = P.p[s][i]; d = [(k, a ^ b) for k, (a, b) in enumerate(zip(y, x)) if a != b]
                    if best is None or len(d) < len(best[1]): best = ((s, i), d)
                pick, dl = best
        if pick is None and (x[0] & 0xffff) == 0x51 and len(x) == 6 and X:   # a def: the floats from the Xbox DRM?
            o = xwords(X, x[2:6])
            if o is not None:
                flush(); ops.append(['x', x[0], x[1], o]); st['xconst'] += 1; prev = None; continue
        if pick is None:
            glue.append(x); st['stored'] += 1; prev = None; continue
        flush()
        if not dl:
            st['same'] += 1
            if ops and ops[-1][0] == 'r' and ops[-1][1] == pick[0] and ops[-1][2] + ops[-1][3] == pick[1]: ops[-1][3] += 1
            else: ops.append(['r', pick[0], pick[1], 1])
        else:
            st['changed'] += 1; st['xor'] += len(dl); ops.append(['d', pick[0], pick[1], [list(t) for t in dl]])
        prev = pick
    flush()
    rec = dict(v=v, ops=ops)
    tail = blob[4 * (end + 1):]
    if tail: rec['tail'] = tail.hex(); st['glue'] += len(tail)
    return rec, st


def layout(d):
    """a library section in the port's layout: (kind, slot entry indexes, [(junk, size, hash, blob)], ds) or None"""
    kind = d[0]
    if d[1:4] != b'\0\0\0': return None
    tb, ds = struct.unpack_from('<II', d, 4)
    slots = list(struct.unpack_from('<%dI' % (tb // 4), d, 12))
    offs = sorted(set(s for s in slots if s != 0xffffffff))
    ents = []
    for k, o in enumerate(offs):
        a = 4 + o; b = 4 + offs[k + 1] if k + 1 < len(offs) else len(d)
        junk, size = struct.unpack_from('<II', d, a)
        ents.append((junk, size, d[a + 8:a + 16], d[a + 16:b]))
    idx = {o: k for k, o in enumerate(offs)}
    if offs and offs[0] != 8 + tb: return None
    return kind, [idx[s] if s != 0xffffffff else -1 for s in slots], ents, ds - (len(d) - 4)


def entry_hash(blob, h, pch=None):
    """how the installer gets the entry hash h of a shader: {'salt': s} (install_dlc.SHDR_HASH), {'salt': s, 'rule': k}
    (HASH_RULES[k]), {'hpc': PC row} (the hash of a PC entry with these bytes: pch(blob, h) -> row or None) or
    {'hash': hex} (stored, 8 glue bytes)"""
    salt = next((s for s in range(SALTS) if I.shdr_hash(blob, s) == h), None)
    if salt is not None: return dict(salt=salt)
    for k, rule in enumerate(HASH_RULES):
        salt = next((s for s in range(SALTS) if I.shdr_hash(blob, s, rule) == h), None)
        if salt is not None: return dict(salt=salt, rule=k)
    row = pch(blob, h) if pch else None
    return dict(hpc=row) if row else dict(hash=h.hex())


def compact_hashes(libs):
    """the rules and PC rows the entries use, as the recipe's 'rules' / 'pch' lists (entries renumbered to them)"""
    rules, rows = {}, {}
    for q in libs:
        for e in q['entries']:
            if 'rule' in e: e['rule'] = rules.setdefault(e['rule'], len(rules))
            if 'hpc' in e: e['hpc'] = rows.setdefault(tuple(e['hpc']), len(rows))
    out = {}
    if rules: out['rules'] = [HASH_RULES[k] for k in sorted(rules, key=rules.get)]
    if rows: out['pch'] = [list(r) for r in sorted(rows, key=rows.get)]
    return out


def xvs_pool(xraw_be, regs):
    """[(number, translation)] of the vertex shaders of an Xbox DRM (install_dlc.xbox_vs_blobs order) that the installer's
    translator takes; regs = install_dlc.vs_registers()"""
    all_ = ((k, I.translate_vs(b, regs)) for k, b in enumerate(I.xbox_vs_blobs(xraw_be)))
    return [(k, v) for k, v in all_ if v is not None]


def plan(raw_le, sids, xblobs, pc_rows, pc_blobs, X=b'', pch=None, xvs=()):
    """entry['shdr'] for the port libraries sids of the baseline DRM raw_le (only those rebuilt byte for byte), and the
    stats; xblobs = install_dlc.shader_blobs of the Xbox DRM X (decompressed), pc_rows / pc_blobs = the PC shaders
    (pc_shader_list order: pixel and vertex shaders), pch(blob, hash) -> the row of a PC entry with these bytes and
    this hash, or None (entry_hash), xvs = xvs_pool() of X"""
    donors = [v for k, v in xvs] + list(pc_blobs)
    P = Pools(list(xblobs) + donors)
    libs = []; tot = dict(libs=0, libs_failed=0, shaders=0, same=0, changed=0, stored=0, glue=0, xor=0, xconst=0, hashes_stored=0, bytes=0,
                          hash_rule=0, hash_pc=0, xvs=0)
    hmap = {}
    for typ, sid, rl, d in I.drm_parts(raw_le, 'le')[1]:
        if typ != 9 or sid not in sids: continue
        L = layout(d)
        if L is None: tot['libs_failed'] += 1; continue
        kind, slots, ents, dsadd = L
        q = dict(sid=sid, kind=kind, slots=slots, ds=dsadd, entries=[])
        n0 = len(P.p); ok = True
        for junk, size, h, blob in ents:
            rec, st = recipe(blob, P, X)
            if rec is None: ok = False; break
            e = dict(junk=junk, add=size - len(blob), rec=rec)
            e.update(entry_hash(blob, h, pch))
            if 'hpc' in e: hmap[tuple(e['hpc'])] = h
            if 'hash' in e: tot['hashes_stored'] += 1
            tot['hash_rule'] += 'rule' in e; tot['hash_pc'] += 'hpc' in e
            q['entries'].append(e); P.add(I.sm3_instrs(blob)[1])
            for k in st: tot[k] += st[k]
            tot['shaders'] += 1
        if ok:
            pools = [list(x) for x in P.p[:n0]]                # the installer's rebuild, from the pools as they were
            hq = dict(q, entries=[dict(e) for e in q['entries']]); hl = compact_hashes([hq])
            hs = [hmap[tuple(r)] for r in hl.get('pch', [])]   # the installer reads these hashes from its PC archives
            b = I.shdr_lib(hq, pools, X, hl.get('rules', ()), hs)
            ok = b == d
        if not ok:                                             # not exact: this library stays with the patch
            del P.p[n0:]; tot['libs_failed'] += 1
            P.exact = {k: v for k, v in P.exact.items() if v[0] < n0}
            for name in ('keyed', 'wide'):
                left = {k: [t for t in v if t[0] < n0] for k, v in getattr(P, name).items()}
                setattr(P, name, {k: v for k, v in left.items() if v})
            continue
        q['md5'] = hashlib.md5(d).hexdigest(); libs.append(q); tot['libs'] += 1; tot['bytes'] += len(d)
    if not libs: return None, tot
    used = set()                                               # the donors some recipe takes instructions from
    npx = len(xblobs)
    for q in libs:
        for e in q['entries']:
            for op in e['rec']['ops']:
                if op[0] in 'rd' and npx <= op[1] < npx + len(donors): used.add(op[1] - npx)
    keep = sorted(used); remap = {npx + o: npx + n for n, o in enumerate(keep)}
    shift = len(donors) - len(keep)
    for q in libs:                                             # drop the unused donors, renumber the pools after them
        for e in q['entries']:
            for op in e['rec']['ops']:
                if op[0] in 'rd':
                    if op[1] in remap: op[1] = remap[op[1]]
                    elif op[1] >= npx + len(donors): op[1] -= shift
    out = dict(pc=[pc_rows[i - len(xvs)] for i in keep if i >= len(xvs)], libs=libs, **compact_hashes(libs))
    vs = [xvs[i][0] for i in keep if i < len(xvs)]; tot['xvs'] = len(vs)
    if vs: out['xvs'] = vs
    return out, tot


def ihash(ins):
    """a short hash of an instruction (or of its key)"""
    return hashlib.md5(struct.pack('<%dI' % len(ins), *ins)).hexdigest()[:16]


def pc_instr_index(blobs):
    """{'exact': {instruction hash: PC shader index}, 'key': {key hash: ...}, 'wide': {WMASK key hash: ...}} over the PC
    pixel shaders (the first one that has it), for the glue lookup of plan_more()"""
    ex, ky, wide = {}, {}, {}
    for n, b in enumerate(blobs):
        for x in I.sm3_instrs(b)[1]:
            ex.setdefault(ihash(x), n); ky.setdefault(ihash(key(x)), n); wide.setdefault(ihash(key(x, WMASK)), n)
    return dict(exact=ex, key=ky, wide=wide)


def glue_instrs(q):
    out = []
    for L in q['libs']:
        for e in L['entries']:
            for op in e['rec']['ops']:
                if op[0] == 'g':
                    t = struct.unpack('<%dI' % (len(op[1]) // 8), bytes.fromhex(op[1]))
                    out += I.sm3_instrs(struct.pack('<%dI' % (len(t) + 2), 0xFFFF0300, *t, I.SM3_END))[1]
    return out


def plan_more(raw_le, sids, xblobs, pc_rows, pc_blobs, idx, loc, read, X=b'', pch=None, xvs=()):
    """plan(), then once more with the PC shaders that hold the glue instructions (idx = pc_instr_index over every PC
    pixel shader, loc = their rows, read(rows) -> blobs); the plan with less glue is kept"""
    q, st = plan(raw_le, sids, xblobs, pc_rows, pc_blobs, X, pch, xvs)
    if not q or not st['stored']: return q, st
    have = {tuple(r) for r in pc_rows}; add = []
    for x in glue_instrs(q):
        n = idx['exact'].get(ihash(x), idx['key'].get(ihash(key(x)), idx['wide'].get(ihash(key(x, WMASK)))))
        if n is not None and tuple(loc[n]) not in have: have.add(tuple(loc[n])); add.append(loc[n])
    if not add: return q, st
    q2, st2 = plan(raw_le, sids, xblobs, list(pc_rows) + add, list(pc_blobs) + read(add), X, pch, xvs)
    return (q2, st2) if q2 and st2['glue'] < st['glue'] else (q, st)


def glue_bytes(q):
    """bytes of port instructions a 'shdr' recipe stores as they are (the literal gate counts them)"""
    return sum(len(op[1]) // 2 for L in q['libs'] for e in L['entries'] for op in e['rec']['ops'] if op[0] == 'g') + \
        sum(len(e['rec'].get('tail', '')) // 2 for L in q['libs'] for e in L['entries']) + \
        sum(8 for L in q['libs'] for e in L['entries'] if 'hash' in e)
