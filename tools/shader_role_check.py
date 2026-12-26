"""Check of a build: does the colour shader of every DLC material use its textures the way the Xbox shader does?

The converter puts a similar PC shader on a DLC material whose own shader has no PC twin. Such a stand-in can read a blend mask
as a picture (the rails of the DLC 1 canal gate were red and green), leave textures out or lack the slot the game draws with (water
not drawn). Nothing said so while building; this check does. It knows no shader classes: it runs both shaders of every material
in the shader VM and compares what they do.

Per DRM with an Xbox original and per material (paired by the material lists of the meshes, else by number):
  SLOT    the Xbox shader has a permutation slot that the PC library lacks: the game draws nothing with it
  MASK    one channel of the texture moves all colours on the Xbox (a mask, a gloss map, a normal map) but only its own colour on
          the PC: the texture is shown as a picture; or the other way round
  UNUSED  only one side uses the texture
  VALUES  the textures agree but the picture does not (mean colour distance >= 0.05): MaterialParams of another layout
SLOT, MASK and UNUSED are errors, VALUES is a warning. KNOWN lists what is so in the PC game itself or on purpose.
How a texture is used: each channel is raised by 0.15, one light on; the share of the reaction that stays in the own colour
decides (>= 0.75 = picture, below = weight).

Usage (from the repository root, read-only):
  python -I tools/shader_role_check.py check TREE [--dlc FOLDER] [--jobs N] [--only REL,REL] [--report FILE.json]
        exit 1: an error that is not in KNOWN
  python -I tools/shader_role_check.py selftest
TREE: a mods folder of converted PC DRMs; --dlc: folder with the Xbox DLC packs (as tools/stand_in_shader_fix.py).
"""
import collections, contextlib, hashlib, io, json, os, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stand_in_shader_fix as S
E, PL, F9, SL, DW, R, NONE = S.E, S.PL, S.F9, S.SL, S.DW, S.R, S.NONE
A = S.sm3asm
PICTURE, REACH, FAR, STEP = 0.75, 0.004, 0.05, 0.15
SAME = 0.001                    # mean colour distance below which both sides draw the same picture: no roles to compare
OC0 = (A.RT_COLOROUT, 0)
# (Xbox library, PC library): the PC game has the same difference in its own materials of this shader pair
NIXXES = 'changed by the PC game itself'
KNOWN = {k: NIXXES for k in ((57, 74), (61, 64), (73, 52), (125, 141), (277, 333), (439, 491), (630, 29), (672, 712), (938, 1825))}
# base-game shaders whose own PC twin has no fade slot (1): the PC game draws its materials with the same library. Not here: (69, 56), the hair;
# the DLC files have the hair light of the Xbox (own_shader_fix.py, group hair), 56 in one of them is an error
KNOWN_SLOT = {(2, 2), (12, 217), (31, 21), (81, 45), (127, 143), (156, 199), (188, 252), (277, 333), (746, 778), (1026, 1448), (1452, 1081)}
RING = 'on purpose: base ring material 16637 (tools/rule_owned.py)'
KNOWN.update({(2052, 1706): RING, (2118, 1706): RING, (2254, 1706): RING})


def mesh_materials(s, e):
    f = '>' if e == 'be' else '<'
    return [struct.unpack_from(f + 'I', s.data, o)[0] for t, o in sorted(R.parse(s.reloc, e).idref, key=lambda x: x[1]) if t == 10]


def pairs(PS, XS):
    """{PC material: Xbox material} by the material lists of the meshes both files have, the rest by number"""
    out = {}
    for (t, i), x in XS.items():
        if t != 12 or (12, i) not in PS: continue
        try: a, b = mesh_materials(PS[(12, i)], 'le'), mesh_materials(x, 'be')
        except Exception: continue
        if len(a) == len(b):
            for p, q in zip(a, b): out.setdefault(p, q)
    done = set(out.values())
    out.update({i: i for t, i in XS if t == 10 and i not in done and i not in out})
    return {p: q for p, q in out.items() if (10, p) in PS and (10, q) in XS}


# ------------------------------------------------------------------------------------------------ one material
def roles(recs):
    """{sampler register: texture}: per-instance records by kind, the others by their use (word 2) and their place among the records of that use.
    Not by the place in the whole list: a PC shader of the base game often comes with its list in another order"""
    out, seen = {}, collections.Counter()
    for r in recs:
        key = ('inst', r[2]) if r[4] else ('ord', r[1], seen[r[1]], r[2]); seen[r[1]] += not r[4]
        out.setdefault(r[3], key)
    return out


def runners(PS, XS, pm, xm, pblob, xblob):
    """(Xbox, PC): run(role, channel) -> colour with that channel of that texture raised, and the roles each side samples"""
    pro, xro = roles(E.records_all(PS[(10, pm)], 'le')), roles(E.records_all(XS[(10, xm)], 'be'))
    xd = {r[3] for r in E.records_all(XS[(10, xm)], 'be') if E.is_dxn(XS, r[0])}; pd = {p for p, ro in pro.items() if ro in {xro[r] for r in xd}}
    XP, PP = E.mparams(XS[(10, xm)], 'be'), E.mparams(PS[(10, pm)], 'le')
    T = F9.decode_pc(pblob); opts = {'dxn': set(xd), 'dxn_full': set(xd)} if xd else {}
    ex, ep = F9.Env(5, XP), F9.Env(5, PP); consts = [c for c in S.XL.parse(xblob).ctab if c['set'] == 2]; bools = {}
    if any(c['name'] == 'p_Lights' for c in consts):
        with contextlib.redirect_stdout(io.StringIO()): X, LX = PL.xref_translate(xblob, F9.xsamp(xblob, None), opts)
        for r in range(224):
            if not S.MP <= r < S.MP_END: ep.consts[r] = ex.consts[r]
        L = PL.light(np.random.RandomState(105), -100.0); PL.set_x(ex.consts, LX, L); PL.set_pc(ep.consts, L, 3); bools = PL.pc_bools(3)
    else:
        regs = {c['name']: c['reg'] for c in consts}; K = F9.Consts(F9.pc_ctab(pblob))
        X = A.parse_text(PL.xenos2sm3.translate(xblob, lambda n, j, c: regs[n] + j if n in regs else None, bools=None, samp=F9.xsamp(xblob, None), opts=opts).text)
        for c in consts:
            for j in range(max(1, c['count'])):
                q = K.fn(c['name'], j, c['count'])
                if q is not None: ep.consts[q] = ex.consts[c['reg'] + j]
        for j, v in enumerate(PP): ep.consts[S.MP + j] = np.array(v, np.float32)
        for j, v in enumerate(XP):
            if 'MaterialParams' in regs: ex.consts[regs['MaterialParams'] + j] = np.array(v, np.float32)

    def side(prog, env, ro, dxn, on):
        return (lambda role=None, chan=0: colour(prog, env, ro, S.role_tex(ro, dxn), on, role, chan)), {ro[r] for r in E.sampled(prog) if r in ro}
    return side(X, ex, xro, xd, {}), side(T, ep, pro, pd, bools)


def colour(prog, env, ro, base, bools, role, chan):
    def tex(smp, co, mode):
        o = base(smp, co, mode)
        if role is not None and ro.get(smp) == role: o = o.copy(); o[:, chan] += np.float32(STEP)
        return o
    v = F9.run_state(prog, F9.body(prog), env.state0(prog), env.consts, tex, env.N, bools)[0].get(OC0)
    return np.zeros((env.N, 3), np.float32) if v is None else np.nan_to_num(v[:, :3])


def use_of(run, role, b):
    """'picture', 'weight' or None (no effect); b = run() with no channel raised"""
    M = np.array([np.minimum(np.abs(run(role, c) - b), 10).mean(0) for c in range(4)])
    if M.max() < REACH: return None
    return 'picture' if np.trace(M[:3]) >= PICTURE * M[:3].sum() else 'weight'


def findings(PS, XS, pm, xm):
    pid = struct.unpack_from('<I', PS[(10, pm)].data, S.PASS2)[0]; xid = struct.unpack_from('>I', XS[(10, xm)].data, S.PASS2)[0]
    if pid in (0, NONE) or xid in (0, NONE) or (9, pid) not in PS or (9, xid) not in XS: return None
    pl, xl = SL.parse(PS[(9, pid)].data, 'le'), SL.parse(XS[(9, xid)].data, 'be'); out = []
    occ = lambda l: {i for i, o in enumerate(l['slots']) if o != NONE}
    miss = sorted(occ(xl) - occ(pl)); both = sorted(occ(xl) & occ(pl))
    if miss: out.append(('SLOT', 'slot %s of the Xbox shader is missing' % miss))
    if both:
        k = both[0]; recs = E.records_all(PS[(10, pm)], 'le'); place = roles(recs); tid = {place[r[3]]: r[0] for r in reversed(recs)}
        (rx, sx), (rp, sp) = runners(PS, XS, pm, xm, pl['entries'][pl['slots'][k]]['blob'], xl['entries'][xl['slots'][k]]['blob'])
        bx, bp = rx(), rp(); d = float(np.minimum(np.abs(bx - bp), 10).mean())
        for ro in sorted(sx | sp, key=str) if d >= SAME else ():
            a, b = use_of(rx, ro, bx) if ro in sx else None, use_of(rp, ro, bp) if ro in sp else None
            if a and b and a != b: out.append(('MASK', 'texture %s: %s on the Xbox, %s on the PC' % (tid.get(ro), a, b)))
            elif bool(a) != bool(b): out.append(('UNUSED', 'texture %s: only the %s uses it' % (tid.get(ro), 'Xbox' if a else 'PC')))
        if d >= FAR and not out: out.append(('VALUES', 'colour distance %.3f' % d))
    return pid, xid, out


_DONE = {}


def one(job):
    tree, rel, dlc = job; rows = []; n = 0
    try: XS = E.by_key(S.xbox_drm(rel, dlc))
    except S.Fail: return rel, None, 0
    PS = E.by_key(DW.read(open(S.tree_file(tree, rel), 'rb').read(), 'le'))
    for pm, xm in sorted(pairs(PS, XS).items()):
        key = hashlib.md5(b''.join((PS[(10, pm)].data, XS[(10, xm)].data) + tuple(
            SS[(9, i)].data for SS, m, f in ((PS, pm, '<I'), (XS, xm, '>I')) for i in struct.unpack_from(f, SS[(10, m)].data, S.PASS2) if (9, i) in SS))).digest()
        if key not in _DONE:
            try: _DONE[key] = findings(PS, XS, pm, xm)
            except Exception as ex: _DONE[key] = (0, 0, [('ERROR', '%s: %s' % (type(ex).__name__, str(ex)[:120]))])
        r = _DONE[key]
        if r is None: continue
        n += 1; rows += [(rel, pm, r[1], r[0], kind, text) for kind, text in r[2]]
    return rel, rows, n


def check(tree, dlc, jobs, only, report):
    rels = [os.path.relpath(p, tree).replace(os.sep, '/') for p in E.drms(tree)]
    work = [(tree, r, dlc) for r in rels if not only or r in only]
    if jobs > 1:
        import multiprocessing as mp
        with mp.Pool(jobs) as pool: res = list(pool.imap_unordered(one, work, chunksize=4))
    else: res = [one(w) for w in work]
    rows = sorted(r for _, q, _ in res if q for r in q); err = 0; known = collections.Counter()
    for rel, m, xid, pid, kind, text in rows:
        why = KNOWN.get((xid, pid)) or (kind == 'SLOT' and (xid, pid) in KNOWN_SLOT and 'the PC twin has no fade slot either')
        if why: known[(xid, pid, why)] += 1; continue
        err += kind != 'VALUES'
        print('%s %s material %d (Xbox %d, PC %d): %s %s' % ('WARNING' if kind == 'VALUES' else 'ERROR', rel, m, xid, pid, kind, text))
    for (x, p, why), n in sorted(known.items()): print('known: Xbox %d, PC %d: %d findings, %s' % (x, p, n, why))
    print('shader_role_check: %d DRMs with an Xbox original (%d without), %d materials, %d errors, %d warnings' % (
        sum(q is not None for _, q, _ in res), sum(q is None for _, q, _ in res), sum(n for _, _, n in res), err,
        sum(r[4] == 'VALUES' and (r[2], r[3]) not in KNOWN for r in rows)))
    if report:
        with open(report, 'w') as fh: json.dump(rows, fh, indent=1)
    return 1 if err else 0


def selftest():
    """three small shaders: a texture shown as a picture, the same texture as a blend mask, and not used"""
    head = 'ps_3_0\ndef c0, 0.299, 0.587, 0.114, 0\ndcl_texcoord v0.xy\ndcl_2d s0\ntexld r0, v0, s0\n'; env = F9.Env(5, []); ok = []
    for name, code, want in (('picture', 'mov oC0, r0\n', 'picture'), ('mask', 'dp3 r1.x, r0, c0\nmov oC0, r1.x\n', 'weight'), ('no effect', 'mul oC0, r0, c0.w\n', None)):
        prog = A.parse_text(head + code); ro = {0: ('ord', 0, 0)}
        run = lambda role=None, chan=0: colour(prog, env, ro, S.role_tex(ro, set()), {}, role, chan)
        got = use_of(run, ro[0], run()); ok.append(got == want)
        print('%s %s: %s' % ('ok  ' if got == want else 'FAIL', name, got))
    print('selftest: %d of %d' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    a = list(a); opt = {}
    for k in ('--dlc', '--jobs', '--only', '--report'):
        if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    if a == ['selftest']: return selftest()
    if len(a) != 2 or a[0] != 'check': print(__doc__); return 2
    return check(a[1], opt.get('--dlc'), int(opt.get('--jobs', 4)), set(opt['--only'].split(',')) if '--only' in opt else None, opt.get('--report'))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
