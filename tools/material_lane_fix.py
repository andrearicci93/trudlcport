"""DLC materials whose MaterialParams stand in the wrong places for their (right) PC shader: measure the places in both shaders.

What is wrong in the data: the PC build of a base-game shader reads its material values from other places than the Xbox build. The converter
learns the places from the base materials of the same shaders (tools/material_convert.py, learn_rule): PC value = Xbox value of equal size.
With one base material only, several of its values are equal (1.0 six times), and the first equal one was taken. The base material is right
that way, a DLC material with other values is not: `dlc1_uo_sluice_gate` 21084 / 23198 and `dlc1_health_pack` 21016.

The measurement needs no base material and no table: give EVERY value the same number on both sides - then the places do not matter and both
shaders must draw the same picture (this is checked). Raise one value on the PC side and one on the Xbox side: equal answers = the same
value. Done at three numbers, without a light, with a lamp and with the sun, slot by slot until the picture is proven; a PC place gets the
Xbox value that answers alike each time. Values that are only multiplied with each other answer alike: for such a group every order is tried
with different numbers in it, and the first one that gives the Xbox picture is taken (when several do, the order makes no difference). Places
without any answer keep what they hold.
Proof on the bytes that are written: PC shader with the new values == Xbox shader with the Xbox values, every slot, no light and each of the
seven PC lights, 2 seeds (VM, >= 0.999); with the values of today it must not be.

Which materials: every one whose picture differs from the Xbox by more than FAR (mean colour distance), whose shaders agree at the equal
numbers and for which the measured places give the Xbox picture. Others are listed and left (pairs in KNOWN of tools/shader_role_check.py
are not listed: the PC game has the same difference).

Usage (from the repository root):
  python -I tools/material_lane_fix.py scan TREE [--dlc FOLDER] [--only REL,REL]               (exit 1: a material to fix)
  python -I tools/material_lane_fix.py fix TREE OUT_DIR [--dlc FOLDER] [--only REL,REL]        changed DRMs go to OUT_DIR/<same path>
  python -I tools/material_lane_fix.py selftest                                                made-up shaders, no game file
TREE: mods folder of converted PC DRMs; --dlc: Xbox DLC packs (as tools/stand_in_shader_fix.py).
"""
import contextlib, hashlib, io, itertools, os, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shader_role_check as C
S, E, PL, F9, SL, DW, NONE = C.S, C.E, C.PL, C.F9, C.SL, C.DW, C.NONE
OC0 = C.OC0
LEVELS, RAISE, FAR = (0.71, 1.25, 1.6), 0.13, 0.002  # below about 0.4 the two sides cut a faint highlight off at another point
ANSWER, NEAR = 1e-3, 0.05                         # smallest answer that counts; alike: relative difference (the proof is the whole picture)
GROUP = 5                                         # largest group of places that is tried in every order


class Shaders:
    """the colour shaders of one slot of a material as functions of the MaterialParams, without a light (lit None), with a lamp (0) or the sun (PL.SUN)"""
    def __init__(self, xblob, pblob, side, lit, shadow, seed=5):
        self.side, self.seed, self.lit, self.shadow = side, seed, lit, shadow
        opts = {'dxn': set(side[3]), 'dxn_full': set(side[3])} if side[3] else {}
        with contextlib.redirect_stdout(io.StringIO()): self.X, self.LX = PL.xref_translate(xblob, F9.xsamp(xblob, None), opts, lit)
        self.T, self.L = F9.decode_pc(pblob), PL.light(np.random.RandomState(seed + 100), -100.0)

    def xbox(self, block):
        env = F9.Env(self.seed, block); c = dict(env.consts)
        if self.lit is not None: (PL.set_x_sun if self.lit == PL.SUN else PL.set_x)(c, self.LX, self.L)
        return F9.run_state(self.X, F9.body(self.X), env.state0(self.X), c, S.role_tex(self.side[1], self.side[3]), env.N, {})[0][OC0]

    def pc(self, block):
        ex, ep = F9.Env(self.seed, []), F9.Env(self.seed, block); c = dict(ep.consts)
        for r in range(224):
            if not S.MP <= r < S.MP_END: c[r] = ex.consts[r]
        if self.lit is not None: PL.set_pc(c, self.L, self.lit)
        return F9.run_state(self.T, F9.body(self.T), ep.state0(self.T), c, PL.pc_tex(S.role_tex(self.side[0], self.side[2]), self.shadow), ep.N,
                            {} if self.lit is None else PL.pc_bools(self.lit))[0][OC0]


def level(n, v, put=()):
    """n vec4 that all hold v, but for put = [((vec4, lane), value)]"""
    b = [[v] * 4 for _ in range(n)]
    for (i, k), w in put: b[i][k] = w
    return [tuple(q) for q in b]


def groups(cand):
    """the places with more than one candidate, put together when they share one"""
    out = []
    for q, c in sorted(cand.items()):
        if len(c) == 1: continue
        hit = [g for g in out if g[1] & c]
        for g in hit: out.remove(g)
        out.append((sorted(sum((g[0] for g in hit), [q])), set().union(c, *(g[1] for g in hit))))
    return out


def measure(sides, nx, np_, reads):
    """({PC place: Xbox place}, places with an answer that no Xbox value gives) for the places in reads; None when the two shaders do not draw
    the same picture with all values equal. sides: [(xbox, pc)], functions block -> colours, one pair per light"""
    cand = {}
    for v in LEVELS:
        for xbox, pc in sides:
            x0, p0 = xbox(level(nx, v)), pc(level(np_, v))
            if not np.allclose(x0, p0, **E.TOL): return None
            rx = {(i, k): xbox(level(nx, v, [((i, k), v + RAISE)])) - x0 for i in range(nx) for k in range(4)}
            for q in reads:
                a = pc(level(np_, v, [(q, v + RAISE)])) - p0; size = float(np.abs(a).max())
                if size < ANSWER: continue
                same = {i for i, b in rx.items() if np.abs(a - b).max() <= NEAR * size}
                cand[q] = cand[q] & same if q in cand else same
    found, open_ = {q: next(iter(c)) for q, c in cand.items() if len(c) == 1}, sorted(q for q, c in cand.items() if not c)
    rng = np.random.RandomState(3)
    for places, names in groups({q: c for q, c in cand.items() if c}):
        names = sorted(names - set(found.values())) or sorted(names); good = None
        if len(places) <= GROUP and len(names) <= GROUP:
            for order in itertools.product(names, repeat=len(places)) if len(names) < len(places) else itertools.permutations(names, len(places)):
                if any(i not in cand[q] for q, i in zip(places, order)): continue
                w = {i: float(x) for i, x in zip(names, rng.uniform(0.3, 1.9, len(names)))}
                if all(np.allclose(xbox(level(nx, 0.71, w.items())), pc(level(np_, 0.71, [(q, w[i]) for q, i in zip(places, order)])), **E.TOL) for xbox, pc in sides):
                    good = order; break
        if good is None: open_ += places
        else: found.update(zip(places, good))
    return found, sorted(open_)


def same_picture(xblob, pblob, side, lit, nx, np_):
    """Shaders with the shadow value that means 'lit' in this slot (its filter decides), or None when neither gives the Xbox picture"""
    for shadow in PL.NO_SHADOW:
        sh = Shaders(xblob, pblob, side, lit, shadow)
        if all(np.allclose(sh.xbox(level(nx, v)), sh.pc(level(np_, v)), **E.TOL) for v in LEVELS): return sh
    return None


def new_block(PS, XS, m):
    """(new MaterialParams of the PC material or None, text)"""
    ps, xs = PS[(10, m)], XS[(10, m)]
    pl = SL.parse(PS[(9, struct.unpack_from('<I', ps.data, S.PASS2)[0])].data, 'le'); xl = SL.parse(XS[(9, struct.unpack_from('>I', xs.data, S.PASS2)[0])].data, 'be')
    old, xp = E.mparams(ps, 'le'), E.mparams(xs, 'be'); side = S.sides(PS, XS, m)
    pairs = {}                                              # the different shader pairs of the slots
    for k, o in enumerate(pl['slots']):
        if o != NONE and xl['slots'][k & 1] != NONE: pairs.setdefault((pl['entries'][o]['blob'], S.xbox_blob(xl, k)), k)
    reads = sorted((r - S.MP, k) for r, k in S.params_read(S.programs(pl)))
    if max(r for r, _ in reads) >= len(old): return None, 'the shader reads behind the values of the material'
    def worst(block, stop=-1.0):
        w = 1.0
        for (pblob, xblob) in pairs:
            for seed in (5, 6):
                w = min(w, S.match(F9.decode_pc(pblob), xblob, block, xp, side, seed, -100.0))
                if w < stop: return w
        return w
    now, places = worst(old), {}
    if now >= 0.999: return None, 'the full comparison finds no difference'
    for (pblob, xblob), slot in pairs.items():              # the other slots only as long as the picture is not proven
        mine = [q for q in reads if q not in places and (S.MP + q[0], q[1]) in S.params_read([F9.decode_pc(pblob)])]
        if not mine: continue
        lights = [same_picture(xblob, pblob, side, lit, len(xp), len(old)) for lit in (None, 0, PL.SUN)]
        got = measure([(q.xbox, q.pc) for q in lights], len(xp), len(old), mine) if None not in lights else None
        if got is None: return None, 'slot %d: the two shaders differ in more than the places of their values' % slot
        if got[1]: return None, 'no single Xbox value for %s' % ['c%d.%s' % (S.MP + r, 'xyzw'[k]) for r, k in got[1]]
        places.update(got[0]); new = [list(v) for v in old]
        for (r, k), (i, q) in places.items(): new[r][k] = xp[i][q]
        new = [tuple(v) for v in new]; then = worst(new, 0.999)
        if then >= 0.999: break
    moved = sum(new[r][k] != old[r][k] for r, k in reads)
    text = '%d of %d places measured, %d hold another value, PC == Xbox at worst %.3f, then %.3f' % (len(places), len(reads), moved, now, then)
    return (new, text) if then >= 0.999 else (None, text + ': not proven')


def distance(PS, XS, pm, xm):
    """mean colour distance of the material as it is, None when it has no colour pass of its own"""
    pid, xid = struct.unpack_from('<I', PS[(10, pm)].data, S.PASS2)[0], struct.unpack_from('>I', XS[(10, xm)].data, S.PASS2)[0]
    if pid in (0, NONE) or xid in (0, NONE) or (9, pid) not in PS or (9, xid) not in XS or (xid, pid) in C.KNOWN: return None
    pl, xl = SL.parse(PS[(9, pid)].data, 'le'), SL.parse(XS[(9, xid)].data, 'be')
    both = [k for k, (a, b) in enumerate(zip(pl['slots'], xl['slots'])) if a != NONE and b != NONE]
    if not both: return None
    (rx, _), (rp, _) = C.runners(PS, XS, pm, xm, pl['entries'][pl['slots'][both[0]]]['blob'], xl['entries'][xl['slots'][both[0]]]['blob'])
    return float(np.minimum(np.abs(rx() - rp()), 10).mean())


def run(tree, out_dir, dlc, only):
    rels = [os.path.relpath(p, tree).replace(os.sep, '/') for p in E.drms(tree)]; done = {}; left = count = read = 0
    for rel in sorted(r for r in rels if not only or r in only):
        try: XS = E.by_key(S.xbox_drm(rel, dlc))
        except S.Fail: continue
        with open(S.tree_file(tree, rel), 'rb') as fh: raw = fh.read()
        D = DW.read(raw, 'le'); PS = E.by_key(D); todo = {}; read += 1
        for pm, xm in sorted(C.pairs(PS, XS).items()):
            key = hashlib.md5(b''.join((PS[(10, pm)].data, XS[(10, xm)].data))).digest()
            if key not in done:
                count += 1; d = distance(PS, XS, pm, xm)
                done[key] = (None, None) if d is None or d < FAR else new_block(PS, XS, pm) + (d,) if pm == xm else (None, 'a base material', d)
                if done[key][1]: print('%s material %d: distance %.3f, %s' % (rel, pm, done[key][2], done[key][1]))
            if done[key][0]: todo[pm] = done[key][0]
        if not todo: continue
        if out_dir is None: left += len(todo); continue
        for m, block in todo.items():
            s = PS[(10, m)]; at = E.internal(s, 'le')[0x5C]; d = bytearray(s.data)
            for j, v in enumerate(block): struct.pack_into('<4f', d, at + 16 * j, *v)
            s.data = bytes(d)
        o = D.write('le')
        if raw[:4] in (b'CDRM', b'MRDC'): o = DW.cdrm_encode(o, 'le')
        A, B = DW.read(raw, 'le').sections, DW.read(o, 'le').sections
        diff = {(x.type, x.id) for x, y in zip(A, B) if (x.type, x.id, x.data, x.reloc) != (y.type, y.id, y.data, y.reloc)}
        if len(A) != len(B) or diff != {(10, m) for m in todo}: raise S.Fail('%s: read-back, %s changed' % (rel, sorted(diff)))
        dst = S.tree_file(out_dir, rel); os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(o)
        print('  %s written, %d sections, changed: materials %s, md5 %s (before %s)' % (rel, len(B), sorted(todo), hashlib.md5(o).hexdigest(), hashlib.md5(raw).hexdigest()))
    print('%d files with an Xbox original, %d different materials, %d to fix' % (read, count, left))
    return 1 if left or not read else 0


def selftest():
    ok = []
    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))
    s = np.random.RandomState(1).rand(50, 3).astype(np.float64)
    xbox = lambda b: s * b[0][0] + s[:, ::-1] * b[0][1] * b[1][2] ** 2 + b[1][3] ** 2 + s[:, :1] * b[1][0] * b[1][1]
    pc = lambda b: s * b[1][1] + s[:, ::-1] * b[0][3] * b[0][0] ** 2 + b[2][0] ** 2 + s[:, :1] * b[2][2] * b[2][3]
    reads = [(0, 0), (0, 3), (1, 1), (2, 0), (2, 1), (2, 2), (2, 3)]
    places, open_ = measure([(xbox, pc)], 2, 3, reads)
    check('a value used alone is found', places.get((1, 1)) == (0, 0) and places.get((2, 0)) == (1, 3))
    check('values used in another power are told apart', places.get((0, 0)) == (1, 2) and places.get((0, 3)) == (0, 1))
    check('two values that are only multiplied with each other: both are named, the order makes no difference', {places.get((2, 2)), places.get((2, 3))} == {(1, 0), (1, 1)})
    check('a place without an answer is not named', (2, 1) not in places and not open_)
    check('shaders that differ are refused', measure([(xbox, lambda b: pc(b) + 0.01)], 2, 3, reads) is None)
    half = lambda b: s * (b[1][1] + b[1][2])
    check('one Xbox value in two PC places is no single answer', measure([(lambda b: s * 2 * b[0][0], half)], 1, 2, [(1, 1), (1, 2)])[1] == [(1, 1), (1, 2)])
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    a = list(a); opt = {}
    for k in ('--dlc', '--only'):
        if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    if a == ['selftest']: return selftest()
    if len(a) not in (2, 3) or a[0] not in ('scan', 'fix') or (a[0] == 'fix') != (len(a) == 3): print(__doc__); return 2
    if a[0] == 'fix' and os.path.abspath(a[1]) == os.path.abspath(a[2]): print('OUT_DIR must be another folder'); return 2
    return run(a[1], a[2] if a[0] == 'fix' else None, opt.get('--dlc'), set(opt['--only'].split(',')) if '--only' in opt else None)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
