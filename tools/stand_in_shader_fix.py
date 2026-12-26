"""DLC materials that still draw their colour pass with a stand-in get their own pixel shader, translated from the Xbox original.

What is wrong in the data: the converter maps a DLC shader without a PC twin to the most similar PC base-game shader
(tools/shader_map.py, classes C1-C3 / D). The stand-in does not know what the DLC material puts on each sampler. The worst
case reads a blend mask (red / green / blue = share of each layer) as the picture itself: the frame rails of the DLC 1
canal gate `dlc1_uo_sewer_gate` (material 22597, mask 6771, stand-in 1018) are red and green patches. Others leave textures
out, read the material values in the layout of another shader, or have no fade variant (water not drawn at all).
The B289 files have translations of their own in all rows but one (`dlc_costume_j`): `scan` says "left alone" there.

What the step does, per row of GROUPS (one Xbox shader, its materials in every DRM that has them):
  1. Xbox side: shader, texture records and MaterialParams of the material in the Xbox original of the DRM.
  2. PC side: the stand-in in the tree file gives the PC light code (its `if b0 .. b6` chain with the PC shadows) and the
     constant registers; work/ws/shader4/per_light.py puts the Xbox shading into it, one shader per PC slot
     (slot k <- Xbox slot k & 1, so the fade slots exist too).
  3. MaterialParams := the Xbox ones. The pixel shaders of pass 0 / 1 (depth, alpha test) are not touched and must see what
     they saw before: a value only they read keeps its PC value. A register that they and the new shader both read with
     different values cannot hold both: `move` gives the new shader its own register (one that no pass of the material
     reads, inside the block or behind it) with the Xbox value; pass 0 / 1 keep theirs.
  4. Proof per slot and per material copy, on the bytes that are written: the PC shader with the material's own PC
     records and values == the Xbox shader with its Xbox registers, records and values, without a light and with each of the
     seven PC lights on its own (three with a shadow, three without, the sun), 2 seeds (VM, >= 0.999). Textures are keyed by the material record, not by the register, so a swapped
     sampler fails. f4_lint, no uninitialised read, no form Windows' own D3D9 refuses, every interpolator written by the
     vertex shader, pass 0 / 1 values unchanged.
  5. The new ShaderLib goes in behind the stand-in, the material's pass-2 word points at it. md5 of each lib is pinned in
     GROUPS (`out`); other bytes are refused. Read-back: only the materials of the rows and the new libs differ.

Usage (from the repository root; read-only except fix / apply):
  python -I tools/stand_in_shader_fix.py scan TREE [--dlc FOLDER]
        rows still on their stand-in (exit 1 when there is one)
  python -I tools/stand_in_shader_fix.py fix TREE OUT_DIR [--dlc FOLDER] [--report R.json] [--asm DIR] [--only XLIB,XLIB]
        translate, prove and write the changed DRMs into OUT_DIR (same relative path)
  python -I tools/stand_in_shader_fix.py apply TREE [...]      the same, written in place
TREE: a mods folder of converted PC DRMs. --dlc: folder with the Xbox DLC packs (searched for pack11, 10, 20, 2, 1);
without it the packs of tools/convert_dlc.py (TRUDLC_PACK_FIRST / TRUDLC_EXTRA_XBOX as there).
"""
import sys, os, struct, json, hashlib, collections, contextlib, io
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'work', 'ws', 'shader4'), os.path.join(ROOT, 'work', 'ws', 'xenos')]
import drm_write as DW, drm_reloc as R, shaderlib as SL
import eitr_shader_fix as E
from eitr_shader_fix import Fail, NONE, PASS2, VSW, XL, sm3asm, sm3dis, sm3vm

PL = E._require('per_light', 'the translation of lit shaders')
F9 = PL.F9
WATER, GATE = 'streamgroups/dlc2_treasure_room_cine_treasure_room_all.drm', 'dlc1_uo_cavern_hall_gate'

# xlib = Xbox pixel shader, stand_in = PC shader the materials point at before the step, new = id of the new library, move = {MaterialParams
# register of the new shader: register that holds it on the PC}, copies = {DRM: materials}, out = md5 of the library
GROUPS = (
    dict(xlib=2101, stand_in=1018, new=3650, move={}, copies={'dlc1_uo_sewer_gate.drm': (22597,)},
         out='9c70e7df78c88925fb8b05466a9546f4', what='DLC 1 canal gate: frame rails'),
    dict(xlib=2291, stand_in=1034, new=3651, move={}, copies={'dlc1_uo_sewer_gate.drm': (22596,)},
         out='e67f02759f60b03486096f28c066f124', what='DLC 1 canal gate: fittings, bolts, chain ends'),
    dict(xlib=2258, stand_in=356, new=3652, move={106: 110}, copies={'dlc1_uo_sewer_gate.drm': (21126,)},
         out='f93c11c76c0ce8f0fd16f8af736aa7ef', what='DLC 1 canal gate: rods'),
    dict(xlib=2230, stand_in=1018, new=3653, move={}, copies={'dlc1_uo_pillar_of_doom_a.drm': (23186,), 'dlc1_uo_pillar_of_doom_b.drm': (23186,)},
         out='f60ad7dc5b663ef5db933ad8eb27c19e', what='DLC 1 pillar trap'),
    dict(xlib=2296, stand_in=147, new=3654, move={}, copies={'dlc1_uo_wall_switch_b.drm': (24043,)},
         out='51ea5983dc804aa4ad82afd005562441', what='DLC 1 wall switch'),
    dict(xlib=2216, stand_in=1219, new=3655, move={}, copies={'dlc_caverns.drm': (23253,)},
         out='f07d9a4109874669c2563e63bcc5b05e', what='DLC 1 caverns'),
    # not for material 23171 of dlc_caverns_hall: it stands in 11 DRMs and must name the same library in all of them (tools/shared_number_check.py)
    dict(xlib=2195, stand_in=1008, new=3656, move={}, copies={WATER: (26586,)},
         out='cadd5258f432adb3419a94f13c1f78fc', what='water: DLC 2 treasure room'),
    dict(xlib=2106, stand_in=1038, new=3657, move={107: 111}, copies={
        GATE + '.drm': (20856, 20857), GATE + '_two.drm': (20856, 20857), 'dlc2_goo_spout.drm': (25264,), 'dlc2_goo_spout_lrg.drm': (25264,),
        'streamgroups/dlc2_hall_goo_machine_goo_machine_end.drm': (25264,)},
         out='662038cd70abb9d37f6aca0ca66472b6', what='DLC 1 cavern hall gates, DLC 2 goo spouts'),
    dict(xlib=2269, stand_in=225, new=3658, move={106: 110, 107: 111, 108: 112, 109: 113}, copies={'wp_dlc_gold_shotgun.drm': (23568,)},
         out='312557993410290f18d75b0df007904b', what='golden shotgun'),
    dict(xlib=2097, stand_in=712, new=3659, move={}, copies={'dlc_costume_j.drm': (24275,)},
         out='4ae802c145ffff3a79bae1cfc76ca798', what='costume j'),
    dict(xlib=2387, stand_in=207, new=3660, move={}, copies={'dlc2_uo_goo_cannonball.drm': (25334,)},
         out='b8b1209404775220cc362bfe778a4cda', what='DLC 2 goo cannonball'),
)
DETAIL = '--detail' in sys.argv        # print the light that does not match
SALT = b'TRU-DLC stand-ins|'            # entry hashes: blake2b(SALT + number + '|' + code)
LANEWISE = {'mov', 'add', 'mul', 'mad', 'max', 'min', 'slt', 'sge', 'frc', 'abs', 'cmp', 'lrp', 'dsx', 'dsy', 'mova', 'exp', 'log', 'rcp', 'rsq', 'pow',
            'sincos', 'texkill'}
SCALAR = {'exp', 'log', 'rcp', 'rsq', 'pow'}
MP, MP_END = 100, 132                   # MaterialParams registers of the PC pixel shaders (c132 = InstanceParams)


# ------------------------------------------------------------------------------------------------ files
_ARC = {}


def packs(dlc):
    import convert_dlc as CD
    if not dlc:
        import settings                     # a checkout without scripts/set_root.sh: the folder of trudlc.settings.json
        found = CD.search_order(); dlc = settings.setting('xbox_dlc_dir', None, '--dlc', required=False)
        if not dlc or any(os.path.isfile(p) for p in found): return found
    order = ['pack%d.000' % n for n in (11, 10, 20, 2, 1)]
    hit = {f.lower(): os.path.join(d, f) for d, _, fs in os.walk(dlc) for f in fs if f.lower() in order}
    return [hit[n] for n in order if n in hit]


def xbox_drm(rel, dlc):
    """the Xbox original of a tree DRM"""
    import convert_dlc as CD
    name = CD.crc('xenon-w\\' + rel.replace('/', '\\'))
    for p in packs(dlc):
        if p not in _ARC:
            if not os.path.isfile(p): continue
            _ARC[p] = CD.Archive(p, 'be')
        r = [x for x in _ARC[p].find(name) if x['spec'] == 0xffffffff]
        if r: return DW.read(_ARC[p].read(r[0]), 'be')
    raise Fail('no Xbox original of %s in the packs' % rel)


def tree_file(tree, rel): return os.path.join(tree, *rel.split('/'))


# ------------------------------------------------------------------------------------------------ MaterialParams
def op_lanes(i, o):
    """lanes of source operand o that instruction i reads"""
    sw = [(o.swz >> (2 * k)) & 3 for k in range(4)]
    if i.op == 'texkill': return set(sw)
    if i.op in SCALAR: return {sw[0]}
    if i.op in LANEWISE and i.ops and i.ops[0].isdst: return {sw[k] for k in range(4) if i.ops[0].wm & (1 << k)}
    return set(sw)


def mp_operands(prog):
    for i in prog.instrs():
        if i.op in E.SKIP: continue
        for o in i.ops:
            if not o.isdst and o.rtype == sm3asm.RT_CONST and MP <= o.num < MP_END:
                if o.rel: raise Fail('relative read of MaterialParams')
                yield i, o


def params_read(progs):
    """{(register, lane)} of the MaterialParams the programs read"""
    return {(o.num, k) for p in progs for i, o in mp_operands(p) for k in op_lanes(i, o)}


def programs(lib):
    return [F9.decode_pc(lib['entries'][o]['blob']) for o in sorted(set(lib['slots']) - {NONE})]


def early_reads(PS, m):
    """what the pixel shaders of pass 0 / 1 of the material read"""
    out = set()
    for k in (0, 1):
        i = struct.unpack_from('<I', PS[(10, m)].data, 0x28 + 4 * k)[0]
        if i in (0, NONE): continue
        if (9, i) not in PS: raise Fail('material %d: pass-%d library %d is not in the file' % (m, k, i))
        out |= params_read(programs(SL.parse(PS[(9, i)].data, 'le')))
    return out


def new_params(old, xp, new_reads, early, move):
    """MaterialParams of the material after the step: the Xbox values; what only pass 0 / 1 read as before; moved registers"""
    n = max([len(old), len(xp)] + [t - MP + 1 for t in move.values()])
    v = [list(xp[j]) if j < len(xp) else list(old[j]) if j < len(old) else [0.0] * 4 for j in range(n)]
    for a, t in move.items():
        if any(r == t for r, _ in early): raise Fail('move target c%d is read by pass 0 / 1' % t)
        v[t - MP] = list(xp[a - MP])
    for r, k in early:
        if r - MP >= len(old): continue
        if (r, k) not in new_reads: v[r - MP][k] = old[r - MP][k]
        elif v[r - MP][k] != old[r - MP][k]:
            raise Fail('c%d.%s is read by pass 0 / 1 (%g) and by the new shader (%g): needs a move' % (r, 'xyzw'[k], old[r - MP][k], v[r - MP][k]))
    return [tuple(x) for x in v]


def move_registers(prog, move):
    """the program with its MaterialParams registers renamed; the target must be free in it"""
    used = {o.num for _, o in mp_operands(prog)}
    for a, t in move.items():
        if t in used: raise Fail('move target c%d is used by the shader' % t)
    for _, o in mp_operands(prog):
        if o.num in move: o.num = move[o.num]
    return prog


# ------------------------------------------------------------------------------------------------ proof
def roles(recs):
    """{sampler register: record} - the texture the engine binds there: ordinary records by position, per-instance by kind"""
    out = {}; j = 0
    for r in recs:
        if r[4]: key = ('inst', r[2])
        else: key = ('ord', j, r[2]); j += 1
        out.setdefault(r[3], key)
    return out


def sides(PS, XS, m):
    """(PC roles, Xbox roles, PC DXN registers, Xbox DXN registers)"""
    pr, xr = E.records_all(PS[(10, m)], 'le'), E.records_all(XS[(10, m)], 'be')
    pro, xro = roles(pr), roles(xr)
    xd = {r[3] for r in xr if E.is_dxn(XS, r[0])}; names = {xro[r] for r in xd}
    return pro, xro, {p for p, ro in pro.items() if ro in names}, xd


def role_tex(ro, dxn): return E.dxn_tex(sm3vm.det_tex(lambda s: ro.get(s, ('engine', s))), dxn)


def match(T, xblob, PP, XP, side, seed, rangew):
    """share of samples where the PC program T == the Xbox shader (its registers, its records), the worst of: no light, and
    each of the seven PC lights on its own (three with a shadow, three without, the sun) against the same light of the Xbox"""
    pro, xro, pd, xd = side; worst = 1.0
    L = PL.light(np.random.RandomState(seed + 100), rangew); opts = {'dxn': set(xd), 'dxn_full': set(xd)} if xd else {}
    ex, ep = F9.Env(seed, XP), F9.Env(seed, PP)
    for r in range(224):
        if not MP <= r < MP_END: ep.consts[r] = ex.consts[r]
    want = {}
    for n in (None,) + tuple(range(7)):
        lit = n if n in (None, PL.SUN) else 0
        if lit not in want:
            with contextlib.redirect_stdout(io.StringIO()): X, LX = PL.xref_translate(xblob, F9.xsamp(xblob, None), opts, lit)
            cx = dict(ex.consts); (PL.set_x_sun if lit == PL.SUN else PL.set_x)(cx, LX, L)
            want[lit] = F9.run_state(X, F9.body(X), ex.state0(X), cx, role_tex(xro, xd), ex.N, {})
        cp = dict(ep.consts)
        if n is not None: PL.set_pc(cp, L, n)
        a, v = want[lit], 0.0
        for shadow in PL.NO_SHADOW:                         # the filter of the slot decides which value means 'lit'
            b = F9.run_state(T, F9.body(T), ep.state0(T), cp, PL.pc_tex(role_tex(pro, pd), shadow), ep.N, {} if n is None else PL.pc_bools(n))
            ca, cb = a[0].get((sm3asm.RT_COLOROUT, 0)), b[0].get((sm3asm.RT_COLOROUT, 0))
            if ca is None or cb is None: return 0.0
            v = max(v, float((np.isclose(ca, cb, **E.TOL).all(axis=1) & (a[1] == b[1]) | (a[1] & b[1])).mean()))
            if v == 1.0: break
        if v < 0.999 and DETAIL: print('    light %s seed %d: %.3f' % (n, seed, v))
        worst = min(worst, v)
    return worst


# ------------------------------------------------------------------------------------------------ one row
def xbox_blob(xl, k):
    o = xl['slots'][k & 1]
    return xl['entries'][o if o != NONE else xl['slots'][0]]['blob']


def signature(PS, XS, m, g):
    if (10, m) not in XS: raise Fail('Xbox material %d missing' % m)
    if struct.unpack_from('>I', XS[(10, m)].data, PASS2)[0] != g['xlib']: raise Fail('Xbox material %d: pass 2 is not %d' % (m, g['xlib']))
    smap, dxn, extra = E.sampler_map(PS[(10, m)], XS[(10, m)], XS)
    if extra: raise Fail('material %d: %d more PC than Xbox records' % (m, len(extra)))
    return tuple(sorted(smap.items())), tuple(sorted(dxn))


def translate_group(g, PS, XS, log, asm_dir):
    """the PC programs of the 8 slots (bytecode), from the first copy of the row"""
    m0 = g['copies'][log.rel][0]
    smap, dxn = signature(PS, XS, m0, g)
    xl, pl = SL.parse(XS[(9, g['xlib'])].data, 'be'), SL.parse(PS[(9, g['stand_in'])].data, 'le')
    names = {n: dict(smap)[r] for r, n in E.xbox_sampler_names(xl).items() if r in dict(smap)}
    XP = E.mparams(XS[(10, m0)], 'be')
    for a, t in g['move'].items():                          # checks() gives both sides one block: the moved value also at its new place
        XP += [(0.0,) * 4] * (t - MP + 1 - len(XP)); XP[t - MP] = XP[a - MP]
    if len(pl['slots']) != 8: raise Fail('stand-in %d has %d slots' % (g['stand_in'], len(pl['slots'])))
    PL.OPTS.clear(); PL.OPTS.update({'dxn': set(dxn), 'dxn_full': set(dxn)} if dxn else {})
    res = []
    for k in range(8):
        src = k if pl['slots'][k] != NONE else k & ~1
        if pl['slots'][src] == NONE: raise Fail('stand-in slot %d empty' % k)
        notes = []; xb = xbox_blob(xl, k)
        try: T = PL.build(xb, pl['entries'][pl['slots'][src]]['blob'], names, notes)
        except (PL.Fail, F9.Fail) as ex: raise Fail('slot %d: %s' % (k, ex))
        T = move_registers(T, g['move'])
        bc, n, off, probs = PL.checks(T, xb, XP, names)
        probs += E.native_forms(sm3asm.decode(bc))
        if probs: raise Fail('slot %d: %s' % (k, probs[:3]))
        log('  slot %d <- Xbox slot %d: %d instructions, lights off == Xbox %.3f, f4_lint ok, native forms ok' % (k, k & 1, n, off))
        if asm_dir:
            os.makedirs(asm_dir, exist_ok=True)
            with open(os.path.join(asm_dir, '%d_s%d.asm' % (g['new'], k)), 'w') as fh: fh.write(sm3asm.format_program(T))
            with open(os.path.join(asm_dir, '%d.log' % g['new']), 'a') as fh: fh.write('slot %d\n  %s\n' % (k, '\n  '.join(notes)))
        res.append(bc)
    return res


def library(codes, kind=1):
    """ShaderLib of the slots; the entry hashes depend on the code alone, so the bytes are the same in every tree"""
    taken = set(); uniq = {}
    for bc in codes:
        if bc not in uniq:
            for salt in range(1000):
                h = hashlib.blake2b(SALT + b'%d|' % salt + bc, digest_size=8).digest()
                if h not in taken: break
            taken.add(h); uniq[bc] = h
    return E.pc_lib(kind, [(uniq[bc], bc) for bc in codes]), set(uniq.values())


def prove_copy(g, codes, PS, XS, m, new_block):
    """worst match over slots, seeds and light on / off, with the material's final values"""
    side = sides(PS, XS, m); xl = SL.parse(XS[(9, g['xlib'])].data, 'be'); XP = E.mparams(XS[(10, m)], 'be'); worst = 1.0; done = {}
    for k, bc in enumerate(codes):
        T = sm3asm.decode(bc)
        lack = {role for r, role in side[1].items() if r in E.sampled(sm3asm.parse_text(sm3asm.format_program(xref(xl, k))))} \
            ^ {role for r, role in side[0].items() if r in E.sampled(T)}
        if lack: raise Fail('material %d slot %d: records %s sampled on one side only' % (m, k, sorted(lack)))
        for seed, rw in ((5, -100.0), (11, 0.3)):
            if (bc, k & 1, seed) not in done: done[(bc, k & 1, seed)] = match(T, xbox_blob(xl, k), new_block, XP, side, seed, rw)
            worst = min(worst, done[(bc, k & 1, seed)])
    if worst < 0.999: raise Fail('material %d: PC == Xbox only %.3f' % (m, worst))
    return worst


_XREF = {}


def xref(xl, k):
    b = xbox_blob(xl, k); h = hashlib.md5(b).digest()
    if h not in _XREF:
        with contextlib.redirect_stdout(io.StringIO()): _XREF[h] = PL.xref_translate(b, F9.xsamp(b, None), {})[0]
    return _XREF[h]


class Log(list):
    rel = None

    def __call__(self, s): self.append(s); print(s, flush=True)


def build_row(g, files, log, asm_dir):
    """translate once, check that every copy binds its textures the same way, prove every copy"""
    log('Xbox %d on stand-in %d -> %d (%s)%s' % (g['xlib'], g['stand_in'], g['new'], g['what'],
        ', moved %s' % ', '.join('c%d -> c%d' % kv for kv in g['move'].items()) if g['move'] else ''))
    rels = [r for r in g['copies'] if r in files]; sig = None
    for rel in rels:
        for m in g['copies'][rel]:
            s = signature(*files[rel][1:3], m, g)
            if sig not in (None, s): raise Fail('the copies differ in their texture records')
            sig = s
    log.rel = rels[0]; codes = translate_group(g, *files[rels[0]][1:3], log, asm_dir)
    progs = [sm3asm.decode(bc) for bc in codes]; reads = params_read(progs)
    need = {s for p in progs for s in E.ps_inputs(p) if s[0] in (5, 10)}
    data, hashes = library(codes); md5 = hashlib.md5(data).hexdigest(); blocks = {}
    for rel in rels:
        PS, XS = files[rel][1:3]
        for m in g['copies'][rel]:
            vid = struct.unpack_from('<I', PS[(10, m)].data, VSW)[0]
            if (9, vid) not in PS: raise Fail('%s material %d: vertex shader %d is not in the file' % (rel, m, vid))
            lack = need - E.vs_outputs(SL.parse(PS[(9, vid)].data, 'le'))
            if lack: raise Fail('%s material %d: vertex shader %d never writes %s' % (rel, m, vid, sorted(lack)))
            old, early = E.mparams(PS[(10, m)], 'le'), early_reads(PS, m)
            b = blocks[(rel, m)] = new_params(old, E.mparams(XS[(10, m)], 'be'), reads, early, g['move'])
            kept = sorted((r, k) for r, k in early if r - MP < len(old) and tuple(b[r - MP])[k] != old[r - MP][k])
            if kept: raise Fail('%s material %d: values of pass 0 / 1 changed %s' % (rel, m, kept))
            log('  %s material %d: PC == Xbox %.3f (8 slots, no light + 7 lights, 2 seeds), values %d -> %d vec4, %d values of pass 0 / 1 unchanged'
                % (rel, m, prove_copy(g, codes, PS, XS, m, b), len(old), len(b), len(early)))
    log('  library %d: %d bytes, md5 %s' % (g['new'], len(data), md5))
    if md5 != g['out']: raise Fail('library %d: md5 %s, expected %s (GROUPS out)' % (g['new'], md5, g['out']))
    return data, blocks


# ------------------------------------------------------------------------------------------------ writing
def write_file(raw, D, rows, files_rel, log):
    """rows [(group, library, {material: block})] into the DRM D (read from raw) -> bytes, read back"""
    PS = E.by_key(D); added = {}; changed = set()
    for g, data, blocks in rows:
        old = PS[(9, g['stand_in'])]
        D.sections.insert(D.sections.index(old) + 1, DW.Section(9, g['new'], data, b'', flags=old.flags, ver=old.ver, spec=old.spec, pad=old.pad))
        added[g['new']] = data
        for m, block in blocks.items():
            s = PS[(10, m)]
            if (9, PASS2) not in set(R.parse(s.reloc, 'le').idref): raise Fail('material %d: +%#x is not a ShaderLib reference' % (m, PASS2))
            d = bytearray(s.data); struct.pack_into('<I', d, PASS2, g['new']); s.data = bytes(d)
            E.grow_params(s, block); changed.add((10, m))
    o = D.write('le')
    if raw[:4] in (b'CDRM', b'MRDC'): o = DW.cdrm_encode(o, 'le')
    A, B = DW.read(raw, 'le'), DW.read(o, 'le')
    rest = [s for s in B.sections if not (s.type == 9 and s.id in added)]
    diff = {(a.type, a.id) for a, b in zip(A.sections, rest) if (a.type, a.id, a.data, a.reloc) != (b.type, b.id, b.data, b.reloc)}
    if len(rest) != len(A.sections) or not diff <= changed: raise Fail('%s: read-back, sections changed %s' % (files_rel, sorted(diff - changed)))
    for s in B.sections:
        if s.type == 9 and s.id in added and s.data != added[s.id]: raise Fail('%s: read-back of library %d' % (files_rel, s.id))
    if targets(A, set()) != targets(B, set(added)): raise Fail('%s: a pointer into another section moved' % files_rel)
    log('  %s: %d sections as before, %d materials changed, new libraries %s' % (files_rel, len(rest) - len(diff), len(diff), sorted(added)))
    return o


def targets(D, skip):
    """per section (without the new libraries): the sections its external pointers lead to"""
    names = [(s.type, s.id) for s in D.sections]; out = []
    for s in D.sections:
        if s.type == 9 and s.id in skip: continue
        try: ex = R.parse(s.reloc, 'le').external
        except Exception: ex = []
        out.append([(names[i] if i < len(names) else None, a, b) for i, a, b in ex])
    return out


def state(tree, g):
    """{rel: 'todo' / 'done' / reason} of the DRMs of the row that the tree has"""
    out = {}
    for rel, mats in g['copies'].items():
        p = tree_file(tree, rel)
        if not os.path.isfile(p): continue
        PS = E.by_key(DW.read(open(p, 'rb').read(), 'le'))
        w = {struct.unpack_from('<I', PS[(10, m)].data, PASS2)[0] if (10, m) in PS else None for m in mats}
        out[rel] = 'todo' if w == {g['stand_in']} else 'done' if w == {g['new']} else 'left alone, pass 2 = %s' % sorted(w, key=str)
    return out


def used_ids(tree):
    out = collections.defaultdict(set)
    for p in E.drms(tree):
        for s in DW.read(open(p, 'rb').read(), 'le').sections:
            if s.type == 9: out[s.id].add(hashlib.md5(s.data).hexdigest())
    return out


def run(tree, out_dir, dlc, only, report, asm_dir):
    log = Log(); refused = []; files = {}; rows = collections.defaultdict(list); written = []
    ids = used_ids(tree)
    for g in GROUPS:
        if only and g['xlib'] not in only: continue
        todo = [rel for rel, st in state(tree, g).items() if st == 'todo']
        if not todo: continue
        g = dict(g, copies={r: g['copies'][r] for r in todo})
        try:
            if ids.get(g['new'], set()) - {g['out']}: raise Fail('library id %d is already used in the tree' % g['new'])
            for rel in todo:
                if rel in files: continue
                raw = open(tree_file(tree, rel), 'rb').read(); D = DW.read(raw, 'le')
                files[rel] = (raw, E.by_key(D), E.by_key(xbox_drm(rel, dlc)), D)
            data, blocks = build_row(g, files, log, asm_dir)
            for rel in todo: rows[rel].append((g, data, {m: blocks[(rel, m)] for m in g['copies'][rel]}))
        except Fail as ex: refused.append('Xbox %d: %s' % (g['xlib'], ex)); log('REFUSED ' + refused[-1])
    for rel, rr in rows.items():
        raw, _, _, D = files[rel]; o = write_file(raw, D, rr, rel, log)
        dst = tree_file(out_dir or tree, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(o)
        written.append(rel); log('  %s: written, md5 %s (before %s)' % (rel, hashlib.md5(o).hexdigest(), hashlib.md5(raw).hexdigest()))
    left = sum(1 for g in GROUPS for st in state(out_dir or tree, g).values() if st == 'todo' and (not only or g['xlib'] in only))
    log('%d DRMs written, %d copies of %d Xbox shaders, %d refused, %d left on a stand-in in the written files' % (
        len(written), sum(len(b) for rr in rows.values() for _, _, b in rr), len({g['xlib'] for rr in rows.values() for g, _, _ in rr}), len(refused), left))
    if report:
        with open(report, 'w') as fh: json.dump(dict(written=written, refused=refused, log=list(log)), fh, indent=1)
    return 1 if refused or left else 0


def scan(tree):
    n = 0
    for g in GROUPS:
        for rel, st in state(tree, g).items():
            n += st == 'todo'; print('Xbox %d (%s) %s %s: %s' % (g['xlib'], g['what'], rel, list(g['copies'][rel]), st))
    print('scan: %d DRM entries still on a stand-in' % n)
    return 1 if n else 0


def main(a):
    a = [x for x in a if x != '--detail']; opt = {}
    for k in ('--dlc', '--report', '--asm', '--only'):
        if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    only = {int(x) for x in opt['--only'].split(',')} if '--only' in opt else None
    if len(a) == 2 and a[0] == 'scan': return scan(a[1])
    if len(a) == 3 and a[0] == 'fix' and os.path.abspath(a[1]) != os.path.abspath(a[2]):
        return run(a[1], a[2], opt.get('--dlc'), only, opt.get('--report'), opt.get('--asm'))
    if len(a) == 2 and a[0] == 'apply': return run(a[1], None, opt.get('--dlc'), only, opt.get('--report'), opt.get('--asm'))
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
