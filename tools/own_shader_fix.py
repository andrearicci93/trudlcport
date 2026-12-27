"""DLC materials that are drawn with a similar shader of the PC game get the shader of the Xbox, translated from the user's own files.

What is wrong in the data: a DLC shader without a PC twin was replaced by the most similar shader of the PC game (tools/shader_map.py). The stand-in
does not know what the DLC material puts on each sampler and into each value: textures are left out, masks are shown as pictures, surfaces are black.
tools/shader_role_check.py lists them. tools/stand_in_shader_fix.py did the first ones; this tool does the rest, one build step per group.

The rows are data: docs/data/own_shaders.json, one entry per Xbox pixel shader:
  step    build step the row belongs to        xlib    Xbox pixel shader (colour pass)
  old     PC libraries the materials may point at before the step         new     number of the new library
  donor   PC library the light code comes from (without it: the first of `old`)
  vertex  name of an entry of `vertex` when the vertex shader is wrong, too
  move    {MaterialParams register of the new shader: register that holds it on the PC}
  copies  {DRM: [material, or [PC material, Xbox material]]}              md5     of the new library
  renumber  {section type: {number: number after the step}} for materials (10) and meshes (12) the PC game has under the same number. The engine keeps
          one section per number, the first one loaded: a changed material under the old number could be drawn with the library of the other file
An entry of `vertex`: old = libraries before the step, xvs = Xbox vertex shader, base = library of the PC game that computes the same (taken from the
tree), new = its number after the step (`base` itself when nothing is added), add = what is added behind its last instruction ("colour1": the fourth
row of the bone matrix as COLOR1, "uv1": the second texture coordinate in TEXCOORD0.zw; "wave": the waves the Xbox shader moves the surface with;
"terrain": true = only in the slots without bones, terrain has none), md5 = of the library after the step. `textures`: {Xbox number of a texture of the base game: its PC number}.

What the step does, per row:
  1. Pixel shader: slot k of the new library from slot k & 1 of the Xbox shader, constants by name, samplers by the texture records of the material.
     A shader with lights gets the light code of the PC (work/ws/shader4/per_light.py), one without lights is translated directly.
  2. MaterialParams := the Xbox ones. A value only pass 0 / 1 (depth, alpha test) read keeps its PC value.
  3. Texture records := the list of the Xbox (class Binding): the stand-in had some in another order, too many or too few; +0x40 / +0x44 := the Xbox words.
  4. Vertex shader, where the row names one.
Proof per slot and per copy, on the bytes that are written: PC shader with its own records and values == Xbox shader with its own (shader VM, two
seeds, without light and with each of the seven lights, >= 0.999), f4_lint, the forms Windows' own D3D9 takes, D3DX9 on Windows, and every
interpolator the pixel shader reads == the one the Xbox vertex shader writes. A row that does not prove is refused, its files stay as they are.

  python -I tools/own_shader_fix.py scan TREE STEP                                nothing is written; exit 1 when a copy is still on the old library
  python -I tools/own_shader_fix.py fix TREE OUT_DIR STEP [--dlc FOLDER] [--only XLIB,XLIB] [--asm DIR] [--jobs N]
                                                                                  changed DRMs go to OUT_DIR/<same path>; TREE is not written
  python -I tools/own_shader_fix.py verify TREE OUT_DIR STEP [--dlc FOLDER]       the files of OUT_DIR == a fresh result
  python -I tools/own_shader_fix.py selftest                                      made-up shaders and materials, no game file
TREE: mods folder of converted PC DRMs; --dlc: folder with the Xbox DLC packs (as tools/stand_in_shader_fix.py).
"""
import collections
import hashlib
import json
import multiprocessing
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import look_material_fix as LM
import stand_in_shader_fix as S

E, PL, F9, SL, DW, R, NONE = S.E, S.PL, S.F9, S.SL, S.DW, S.R, S.NONE
XV = E._require('xenos2sm3_vs', 'the Xbox vertex shader')
A, XL, Fail = E.sm3asm, E.XL, E.Fail
TABLE = os.path.join(S.ROOT, 'docs', 'data', 'own_shaders.json')
PASS2, VSW, FORMAT, FLAGS = E.PASS2, E.VSW, 0x40, 0x44                      # material words: pixel library, vertex library, vertex format, flags
VS_VALUES = 0x68                                                            # number of MaterialParams of the vertex shader, pointer behind it
RECORDS, INST, OWN, ORD, TOTAL = 0x54, 0x50, 0x51, 0x52, 0x4f               # pointer to the texture records and the four counts
MATERIAL, MESH = 10, 12                                                     # section types
TEXTURE, ENGINE_TEXTURES, FIRST_LIGHT_SAMPLER = 5, 9, 11                    # section type; texture numbers up to 9 are pictures the engine makes
ENGINE_SAMPLERS = {'AttenuationSampler': 15}                                # the only sampler of an unlit shader no record covers
COLOR1, UV, UV1, WEIGHT, BONE, WORLD_POS = (10, 1), (5, 0), (5, 1), (1, 0), (2, 0), (5, 5)
ROW4 = 85 + 3                                                               # SkinMatrices c85, four registers per bone
VS_REGS = {'SkinMatrices': 85, 'ViewProject': 12, 'World': 4, 'WorldViewProject': 0, 'TexcoordScales': 254, 'CameraPos': 24,
           'fogScaleAndOffset': 22, 'TimeVector': 23, 'MaterialParams': 25, 'NormalScaleOffset': 21, 'g_CameraPosition': 24}
DIRECTIONS = (3, 6, 7)                                                      # vertex element usages normal, tangent, binormal
SALT = b'TRU-DLC own shaders|'
VS_TOL = 1e-3


def u32(data, at, order='<'): return struct.unpack_from(order + 'I', data, at)[0]


def md5(data): return hashlib.md5(data).hexdigest()


def table(step):
    """(rows of the step, vertex entries, {Xbox number of a texture: PC number})"""
    with open(TABLE, encoding='utf-8') as f: t = json.load(f)
    rows = [r for r in t['rows'] if r['step'] == step]
    if not rows: raise SystemExit('no rows for step %s in %s' % (step, os.path.basename(TABLE)))
    return rows, t['vertex'], t['textures']


def pairs(entries):
    """[(PC material, Xbox material)]"""
    return [(m, m) if isinstance(m, int) else tuple(m) for m in entries]


def refused_by_d3dx(code):
    """what D3DX9 says against the shader; nothing when it is not there (not Windows)"""
    r = LM.d3dx_check(code)
    return ['D3DX9: %s' % r[1]] if r is not None and not r[0] else []


# ---------------------------------------------------------------------------------------------- texture records
Record = collections.namedtuple('Record', 'texture word1 use kind register flags instance')


def records(s, e):
    """the texture records of a material: the ordinary ones, then the ones the engine fills per instance (terrain)"""
    at = E.internal(s, e).get(RECORDS); n = s.data[ORD]
    if at is None: return []
    return [Record(*struct.unpack_from(('>' if e == 'be' else '<') + 'IIIBBH', s.data, at + 16 * k), k >= n) for k in range(n + s.data[INST])]


def early_samplers(PS, s):
    """sampler registers the pixel shaders of pass 0 / 1 of the material read"""
    out = set()
    for k in (0, 1):
        i = u32(s.data, 0x28 + 4 * k)
        if i not in (0, NONE): out |= set().union(*(E.sampled(p) for p in S.programs(SL.parse(PS[(9, i)].data, 'le'))))
    return out


class Binding:
    """the texture records of the material after the step: the list of the Xbox with the PC numbers of the textures. A record the PC material has
    already keeps its sampler register, so pass 0 / 1 find their textures; a missing one gets a free register. What only the PC material has stays
    when pass 0 / 1 read it."""
    def __init__(self, PS, XS, s, x, textures):
        mine, his, early = records(s, 'le'), records(x, 'be'), early_samplers(PS, s)
        number = lambda r: textures.get(str(r.texture), r.texture)
        left, self.map = list(mine), {}
        for r in his:
            hit = next((q for q in left if (q.texture, q.use, q.instance) == (number(r), r.use, r.instance)), None)
            if hit is not None: left.remove(hit); self.map[r.register] = hit.register
        for r in his:
            if r.register in self.map: continue
            free = [q for q in range(FIRST_LIGHT_SAMPLER) if q not in early and q not in self.map.values()]
            if not free: raise Fail('material %d: no free sampler register' % s.id)
            self.map[r.register] = free[0]
        if len(self.map) != len(his): raise Fail('material %d: two Xbox records on one register' % s.id)
        keep = [q for q in left if q.register in early and q.register not in self.map.values()]
        new = [r._replace(texture=number(r), register=self.map[r.register]) for r in his]
        self.records = [r for i in (False, True) for r in new + keep if r.instance == i]
        self.own = x.data[OWN] + sum(1 for q in keep if not q.instance and q.texture > ENGINE_TEXTURES)
        self.added = sorted({r.texture for r in self.records} - {q.texture for q in mine})
        xd = {r.register for r in his if E.is_dxn(XS, r.texture)}
        role = lambda r, n: ('instance', r.kind) if r.instance else ('texture', n)
        self.dxn = {self.map[r] for r in xd}
        self.side = {r.register: role(r, r.texture) for r in new}, {r.register: role(r, number(r)) for r in his}, self.dxn, xd

    def sign(self): return tuple(sorted(self.map.items())), tuple(sorted(self.dxn))


def write_records(s, new, own):
    """the records into the material; the section grows when the list does. Every record has a reference to its texture"""
    old = records(s, 'le')
    if new == old and s.data[OWN] == own: return
    r = R.parse(s.reloc, 'le'); at = dict(r.internal)[RECORDS]; d = bytearray(s.data); end = at + 16 * len(old); more = 16 * max(0, len(new) - len(old))
    if r.external: raise Fail('material %d has external pointers' % s.id)
    r.idref = [(t, o) for t, o in r.idref if not at <= o < end]; r.idref_a = [(t, o) for t, o in r.idref_a if not at <= o < end]
    d[end:end] = bytes(more); move = lambda o: o + more if o >= end else o
    r.internal = [(move(a), move(b) if b != at else b) for a, b in r.internal]
    r.idref = [(t, move(o)) for t, o in r.idref] + [(TEXTURE, at + 16 * k) for k in range(len(new))]; r.idref_a = [(t, move(o)) for t, o in r.idref_a]
    d[at:at + 16 * len(old) + more] = b''.join(struct.pack('<IIIBBH', *q[:6]) for q in new).ljust(16 * len(old) + more, b'\0')
    d[INST], d[OWN], d[ORD], d[TOTAL] = sum(q.instance for q in new), own, sum(not q.instance for q in new), len(new)
    s.data, s.reloc = bytes(d), R.write(r, 'le')
    if records(s, 'le') != new: raise Fail('material %d: records read-back' % s.id)


# ---------------------------------------------------------------------------------------------- pixel shader
def is_lit(xl): return any(c['name'] == 'p_Lights' for c in XL.parse(S.xbox_blob(xl, 0)).ctab)


def sampler_names(xl, smap):
    """{Xbox sampler name: PC register}; a sampler without a texture record must be one the engine sets on both sides"""
    names = {}
    for r, n in E.xbox_sampler_names(xl).items():
        if r in smap: names[n] = smap[r]
        elif n in ENGINE_SAMPLERS and ENGINE_SAMPLERS[n] == r: names[n] = r
    return names


def translate_unlit(blob, tab, names, dxn):
    """the PC program of an Xbox shader without lights"""
    regs = F9.Consts(tab)
    prog = E.translate(blob, regs.fn, names, dxn)
    if regs.extra: raise Fail('constants without a PC register: %s' % sorted({n for n, _ in regs.extra}))
    return prog


def translate_lit(blob, donor, names, dxn, params):
    PL.OPTS.clear(); PL.OPTS.update({'dxn': set(dxn), 'dxn_full': set(dxn)} if dxn else {})
    try: prog = PL.build(blob, donor, names, [])
    except (PL.Fail, F9.Fail) as e: raise Fail(str(e))
    return prog, lambda p: PL.checks(p, blob, params, names)[3]


def pixel_programs(row, xl, donor, smap, dxn, params):
    """[bytecode of the 8 slots]"""
    lit, names, out, made = is_lit(xl), sampler_names(xl, smap), [], {}
    for k in range(8):
        at = donor['slots'][k] if donor['slots'][k] != NONE else donor['slots'][k & ~1]
        if at == NONE: at = next(o for o in donor['slots'] if o != NONE)
        code = donor['entries'][at]['blob']; blob = S.xbox_blob(xl, k); key = (blob, code if lit else None)
        if key in made: out.append(made[key]); continue
        if lit: prog, check = translate_lit(blob, code, names, dxn, params)
        else: prog, check = translate_unlit(blob, F9.pc_ctab(code), names, dxn), lambda p: []
        prog = S.move_registers(prog, {int(a): b for a, b in row.get('move', {}).items()}); bc = A.encode(prog)
        problems = check(prog) + E.f4_lint.lint(bc, True) + E.native_forms(A.decode(bc)) + refused_by_d3dx(bc)
        if problems: raise Fail('slot %d: %s' % (k, problems[:3]))
        made[key] = bc; out.append(bc)
    return out


def same_unlit(prog, blob, pp, xp, side, seed, tab):
    """share of samples where the PC program with its records and values == the Xbox shader with its own"""
    pro, xro, pd, xd = side; regs = E.xbox_regs(blob); names = F9.Consts(tab)
    ref = E.translate(blob, lambda n, j, c: regs[n] + j if n in regs else None, own_registers(blob), xd)
    ex, ep = F9.Env(seed, xp), F9.Env(seed, pp)
    for r in range(224):
        if not S.MP <= r < S.MP_END: ep.consts[r] = ex.consts[r]
    for c in XL.parse(blob).ctab:
        if c['set'] != 2 or c['name'] == 'MaterialParams': continue
        for j in range(max(1, c['count'])): ep.consts[names.fn(c['name'], j, c['count'])] = ex.consts[c['reg'] + j]
    for j, v in enumerate(xp):
        if 'MaterialParams' in regs: ex.consts[regs['MaterialParams'] + j] = np.array(v, np.float32)
    a = F9.run_state(ref, F9.body(ref), ex.state0(ref), ex.consts, S.role_tex(xro, xd), ex.N, {})
    b = F9.run_state(prog, F9.body(prog), ep.state0(prog), ep.consts, S.role_tex(pro, pd), ep.N, {})
    ca, cb = a[0].get((A.RT_COLOROUT, 0)), b[0].get((A.RT_COLOROUT, 0))
    if ca is None or cb is None: return 0.0
    return float((np.isclose(ca, cb, **E.TOL).all(axis=1) & (a[1] == b[1]) | (a[1] & b[1])).mean())


def own_registers(blob):
    """every sampler of the Xbox shader on its own register"""
    return {c['name']: c['reg'] for c in XL.parse(blob).ctab if c['set'] == 3}


def prove_copy(row, codes, XS, pm, xm, side, block, tab):
    """worst share over slots and seeds with the records and values that are written"""
    xl = SL.parse(XS[(9, row['xlib'])].data, 'be'); xp = E.mparams(XS[(10, xm)], 'be'); lit = is_lit(xl); worst, done = 1.0, {}
    for k, bc in enumerate(codes):
        prog, blob = A.decode(bc), S.xbox_blob(xl, k)
        for seed, reach in ((5, -100.0), (11, 0.3)):
            key = (bc, k & 1, seed)
            if key not in done: done[key] = S.match(prog, blob, block, xp, side, seed, reach) if lit else same_unlit(prog, blob, block, xp, side, seed, tab)
            worst = min(worst, done[key])
    if worst < 0.999: raise Fail('material %d: PC == Xbox only %.3f' % (pm, worst))
    return worst


# ---------------------------------------------------------------------------------------------- vertex shader
def draws_colour(k, prog): return bool(k & 0x40) or WORLD_POS in LM.io_regs(prog, A.RT_TEXOUT)


def added(prog, head, dcls, tail):
    """the program with more definitions, declarations and instructions at its end; the ones it has must stay as they are"""
    lines = A.format_program(prog, comments=False).splitlines(); last = max(k for k, l in enumerate(lines) if l.strip().startswith('dcl'))
    new = A.parse_text('\n'.join(lines[:1] + head + lines[1:last + 1] + dcls + lines[last + 1:] + tail) + '\n')
    old = [A.fmt_instr(i, 'vs') for i in E.body(prog)]
    if [A.fmt_instr(i, 'vs') for i in E.body(new)][:len(old)] != old: raise Fail('an instruction of the vertex shader changed')
    return new


def with_uv1(prog):
    """the program with the second texture coordinate of the mesh in TEXCOORD0.zw, scaled as the Xbox does it (w = u, z = v)"""
    vin, vout = LM.io_regs(prog, A.RT_INPUT), LM.io_regs(prog, A.RT_TEXOUT)
    if UV not in vout or UV1 in vin: raise Fail('no free place for the second texture coordinate')
    v = next(r for r in range(16) if r not in vin.values())
    return added(prog, [], ['dcl_texcoord1 v%d' % v], ['mul o%d.zw, v%d.yyyx, c%d.y' % (vout[UV], v, VS_REGS['TexcoordScales'])])


def with_colour1(prog):
    """the program with COLOR1 behind its last instruction: the fourth row of the bone matrix, weighted where the slot has weights, 0 without bones"""
    vin, vout = LM.io_regs(prog, A.RT_INPUT), LM.io_regs(prog, A.RT_TEXOUT)
    if COLOR1 in vout: raise Fail('the vertex shader has a second colour already')
    o = next(r for r in range(12) if r not in vout.values()); head = []
    if WEIGHT in vin:
        w = vin[WEIGHT]
        tail = ['mul r0, v%d.y, c[a0.y+%d]' % (w, ROW4), 'mad r0, c[a0.x+%d], v%d.x, r0' % (ROW4, w), 'mad r0, c[a0.z+%d], v%d.z, r0' % (ROW4, w),
                'mad o%d, c[a0.w+%d], v%d.w, r0' % (o, ROW4, w)]
    elif BONE in vin: tail = ['mov o%d, c[a0.x+%d]' % (o, ROW4)]
    else:
        used = {q.num for i in prog.instrs() for q in i.ops if q.rtype == A.RT_CONST}; zero = next(r for r in range(256) if r not in used)
        head = ['def c%d, 0, 0, 0, 0' % zero]; tail = ['mov o%d, c%d' % (o, zero)]
    return added(prog, head, ['dcl_color1 o%d' % o], tail)


# ------------------------------------------------------------------ waves
def temps(ins): return {o.num for i in ins for o in i.ops if o.rtype == A.RT_TEMP}


def constants(prog):
    """(registers the program defines itself, registers it takes from the game)"""
    own = {i.ops[0].num for i in prog.instrs() if i.op == 'def'}
    return own, {o.num for i in E.body(prog) for o in i.ops if o.rtype == A.RT_CONST} - own


def renumber(prog, kind, to):
    """a copy of the program with registers of one kind renamed"""
    out = A.parse_text(A.format_program(prog, comments=False))
    for i in out.instrs():
        for o in i.ops:
            if o.rtype == kind and o.num in to: o.num = to[o.num]
    return out


def meshes(progs, packed, consts, rng, n):
    """(mesh as the PC program gets it, the same as the Xbox program gets it)"""
    pc = {s: rng.uniform(0, 1, (n, 4)).astype(np.float32) for s in sorted(set().union(*(LM.io_regs(p, A.RT_INPUT) for p in progs)))}
    pc[(0, 0)][:, 3] = 1; scale, offset = consts[VS_REGS['NormalScaleOffset']][:2]
    return pc, {s: np.concatenate([v[:, :3] * scale + offset, v[:, 3:]], axis=1) if packed and s[0] in DIRECTIONS else v for s, v in pc.items()}


def moved_position(prog, xprog, packed, n=40):
    """(number of instructions, three operands): after so many instructions of the Xbox program these hold x, y, z of the moved position of the
    vertex, the place where the PC program must have the vertex to put it where the Xbox puts it. None when the Xbox shader does not move it"""
    rng = np.random.RandomState(7); consts = {r: rng.uniform(-1, 1, 4).astype(np.float32) for r in range(256)}
    for r in (0, 4, 12):                                                    # WorldViewProject, World, ViewProject: far from singular
        for j in range(4): consts[r + j] = (consts[r + j] * 0.1 + np.eye(4)[j] + (j == 2) * np.eye(4)[3]).astype(np.float32)
    xyw = [0, 1, 3]                                                         # some depth slots write z x |w|
    pc, xbox = meshes((prog, xprog), packed, consts, rng, n)
    want = run_vertex(xprog, xbox, consts, n)[(0, 0)].astype(np.float64)[:, xyw]; probe = {s: v[:4] * 0 for s, v in pc.items()}
    probe[(0, 0)] = np.array([[0, 0, 0, 1], [1, 0, 0, 1], [0, 1, 0, 1], [0, 0, 1, 1]], np.float32)
    corner = run_vertex(prog, probe, consts, 4)[(0, 0)].astype(np.float64)[:, xyw]
    place = np.linalg.lstsq((corner[1:] - corner[0]).T, (want - corner[0]).T, rcond=None)[0].T
    if np.abs(place - pc[(0, 0)][:, :3]).max() < 1e-4: return None
    head, code = [i for i in xprog.instrs() if i.op in E.SKIP], E.body(xprog)
    for k in range(1, len(code) + 1):
        regs = {(A.RT_INPUT, r): xbox[s].copy() for s, r in LM.io_regs(xprog, A.RT_INPUT).items()}
        vm = E.sm3vm.VM(A.Program(xprog.kind, xprog.major, xprog.minor, head + code[:k]), n, regs, dict(consts), None, {}); vm.exec()
        lanes = [((r, c), v[:, c]) for (kind, r), v in sorted(vm.reg.items()) if kind == A.RT_TEMP for c in range(4)]
        near = [[at for at, v in lanes if np.abs(v - place[:, w]).max() < 1e-3] for w in range(3)]
        if all(near): return k, [at[0] for at in near]
    raise Fail('the moved position is in no register of the Xbox vertex shader')


def needed(code, live):
    """the instructions of straight code the registers `live` depend on"""
    out, live = [], set(live)
    for i in reversed(code):
        if i.ops[0].rtype != A.RT_TEMP or i.ops[0].num not in live: continue
        out.append(i); live |= {o.num for o in i.ops[1:] if o.rtype == A.RT_TEMP}
    return out[::-1]


def joined(prog, xprog, hit, turned, packed):
    """the Xbox code that moves the vertex, then the PC program with the moved position; the outputs `turned` come from the Xbox code"""
    pown, pgame = constants(prog); xown, xgame = constants(xprog); used = pown | pgame | xown | xgame | set(VS_REGS.values())
    free = [r for r in range(80, 26, -1) if r not in used]; prog = renumber(prog, A.RT_CONST, {r: free.pop(0) for r in sorted(pown)})
    xprog = renumber(xprog, A.RT_CONST, {r: free.pop(0) for r in sorted(xown)}); first = max(temps(prog.instrs()) | {-1}) + 1
    xprog = renumber(xprog, A.RT_TEMP, {r: r + first for r in range(64)}); at = max(temps(xprog.instrs())) + 1
    pin, xin = LM.io_regs(prog, A.RT_INPUT), LM.io_regs(xprog, A.RT_INPUT); pout, xout = LM.io_regs(prog, A.RT_TEXOUT), LM.io_regs(xprog, A.RT_TEXOUT)
    k, where = hit; place = at; keep = {s: at + 1 + j for j, s in enumerate(turned)}; at += 1 + len(turned); dcls, lead, vmap = [], [], {}
    for s, r in sorted(xin.items()):
        if s not in pin: pin[s] = next(q for q in range(16) if q not in pin.values()); dcls.append('dcl_%s v%d' % (XV.VertexTr.semantic(s), pin[s]))
        if packed and s[0] in DIRECTIONS:
            lead += ['mad r%d.xyz, v%d, c%d.x, c%d.y' % (at, pin[s], *(VS_REGS['NormalScaleOffset'],) * 2), 'mov r%d.w, v%d.w' % (at, pin[s])]; vmap[r] = 'r%d' % at; at += 1
        else: vmap[r] = 'v%d' % pin[s]
    code = E.body(xprog)
    for i in code:
        if i.ops[0].rtype == A.RT_TEXOUT:
            s = next(q for q, r in xout.items() if r == i.ops[0].num); i.ops[0].rtype, i.ops[0].num = A.RT_TEMP, keep.get(s, 99)
    hold = A.parse_text('vs_3_0\n' + ''.join('mov r%d.%s, r%d.%s\n' % (place, 'xyz'[w], r + first, 'xyzw'[c]) for w, (r, c) in enumerate(where))).instrs()
    front = [A.fmt_instr(i, 'vs') for i in needed(code[:k] + hold + code[k:], {place} | set(keep.values()))]
    swapin = lambda text: ' '.join(swap_input(w, vmap) for w in text.split(' '))
    back = [' '.join(swap_input(w, {pin[(0, 0)]: 'r%d' % place}) for w in A.fmt_instr(i, 'vs').split(' ')) for i in E.body(prog)]
    head = [A.fmt_instr(i, 'vs') for i in prog.instrs() if i.op in E.SKIP]; defs = [A.fmt_instr(i, 'vs') for i in xprog.instrs() if i.op == 'def']
    text = ['vs_3_0'] + defs + head + dcls + lead + [swapin(l) for l in front] + ['mov r%d.w, v%d.w' % (place, pin[(0, 0)])] + back
    return packed_temps(A.parse_text('\n'.join(text + ['mov o%d.xyz, r%d' % (pout[s], r) for s, r in keep.items()]) + '\n'))


def swap_input(word, to):
    """one operand of a printed instruction with a vertex input replaced"""
    m = re.match(r'^(-?)v(\d+)((?:_abs)?(?:\.[xyzw]+)?,?)$', word)
    return m.group(1) + to[int(m.group(2))] + m.group(3) if m and int(m.group(2)) in to else word


def packed_temps(prog):
    """the straight program with as few temporaries as possible: a register is free again after its last use"""
    code = E.body(prog); last, to, free = {}, {}, list(range(32))
    for n, i in enumerate(code):
        for r in temps([i]): last[r] = n
    for n, i in enumerate(code):
        mine = temps([i])
        for r in sorted(mine - set(to)):
            if not free: raise Fail('more than 32 temporaries')
            to[r] = free.pop(0)
        for o in i.ops:
            if o.rtype == A.RT_TEMP: o.num = to[o.num]
        for r in mine:
            if last[r] == n: free = sorted(free + [to.pop(r)])
    return A.parse_text(A.format_program(prog, comments=False))


def with_wave(prog, xprog, packed, still=None):
    """the PC program with the moved position of the Xbox shader, and with its normal where the Xbox turns the normal with the wave. The wave moves
    the vertex before the bones do: a slot with bones gets the same code, found with `still`, the PC program of the slot without bones"""
    hit = moved_position(still or prog, xprog, packed)
    if hit is None: return prog
    new = joined(still or prog, xprog, hit, [], packed); both = set(LM.io_regs(new, A.RT_TEXOUT)) & set(LM.io_regs(xprog, A.RT_TEXOUT)) & {(5, 2), (5, 3), (5, 4)}
    turned = [s for s in sorted(both) if vertex_gap(new, xprog, 3, {s}, packed) > VS_TOL]
    if still is not None and turned: raise Fail('a turned normal in a slot with bones')
    return joined(prog, xprog, hit, turned, packed)


def xbox_slot(k): return k + 8 if k & 0x38 else k


ADD = {'uv1': with_uv1, 'colour1': with_colour1}


def vertex_library(v, data, xdata):
    """the library after the step from the one of the PC game"""
    if not v.get('add'): return data
    lib, slots, word0 = LM.lib_slots(data)
    if lib['kind'] != 0: raise Fail('library %d is no vertex shader' % v['base'])
    made, new = {}, list(slots); xlib = SL.parse(xdata, 'be'); wave = 'wave' in v['add']
    for k, s in enumerate(slots):
        if s is None: continue
        prog = A.decode(s[1])
        if not wave and not draws_colour(k, prog): continue
        bones = BONE in LM.io_regs(prog, A.RT_INPUT)
        if wave and bones and v.get('terrain'): continue
        at = (s[1], k if wave else 0)
        if at not in made:
            if wave: prog = with_wave(prog, XV.translate(xlib['entries'][xlib['slots'][xbox_slot(k & ~3)]]['blob'], VS_REGS), not k & 0x80, A.decode(slots[k & ~3][1]) if bones else None)
            for what in v['add']: prog = ADD[what](prog) if what in ADD and draws_colour(k, prog) else prog
            code = A.encode(prog); problems = refused_by_d3dx(code)
            if problems: raise Fail('vertex slot %d: %s' % (k, problems[0]))
            made[at] = (hashlib.blake2b(SALT + code, digest_size=8).digest(), code, None)
        new[k] = made[at]
    return LM.pc_lib(0, new, word0)


def run_vertex(prog, values, consts, n):
    """{(usage, index): output} of a vertex shader in the VM"""
    regs = {(A.RT_INPUT, r): values[s].copy() for s, r in LM.io_regs(prog, A.RT_INPUT).items()}
    vm = E.sm3vm.VM(prog, n, regs, dict(consts), None, {}); vm.exec()
    return {s: vm.reg.get((A.RT_TEXOUT, r)) for s, r in LM.io_regs(prog, A.RT_TEXOUT).items()}


def written_lanes(prog):
    out = collections.defaultdict(int); sem = {r: s for s, r in LM.io_regs(prog, A.RT_TEXOUT).items()}
    for i in E.body(prog):
        if i.ops and i.ops[0].isdst and i.ops[0].rtype == A.RT_TEXOUT: out[sem.get(i.ops[0].num)] |= i.ops[0].wm
    return out


def vertex_gap(prog, xprog, seed, need, packed=False, n=200):
    """largest relative difference of the outputs `need` on the same random mesh, bones and constants; packed: the PC mesh holds its normals and
    tangents as 0 .. 1 and the PC shader unpacks them with NormalScaleOffset, the Xbox shader gets them unpacked"""
    rng = np.random.RandomState(seed); values = {}
    for s in sorted(set(LM.io_regs(prog, A.RT_INPUT)) | set(LM.io_regs(xprog, A.RT_INPUT))):
        v = rng.uniform(0, 1, (n, 4))
        if s == (0, 0): v[:, :3] = rng.uniform(-50, 50, (n, 3)); v[:, 3] = 1
        if s == BONE: v = rng.randint(0, 24, (n, 4)) / 255.0
        if s == WEIGHT: v = -np.sort(-rng.dirichlet((1, 1, 1, 1), n), axis=1)
        values[s] = v.astype(np.float32)
    consts = {r: rng.uniform(-1, 1, 4).astype(np.float32) for r in range(256)}
    scale, offset = consts[VS_REGS['NormalScaleOffset']][:2]
    own = {s: np.concatenate([v[:, :3] * scale + offset, v[:, 3:]], axis=1) if packed and s[0] in DIRECTIONS else v for s, v in values.items()}
    a, b = run_vertex(prog, values, consts, n), run_vertex(xprog, own, consts, n); la, lb = written_lanes(prog), written_lanes(xprog); worst = 0.0
    for s in need:
        if a.get(s) is None or b.get(s) is None: return 1e9
        lanes = [c for c in range(4) if (la[s] & lb[s]) >> c & 1]
        if (lb[s] & ~la[s]): return 1e9
        worst = max(worst, float((np.abs(a[s][:, lanes] - b[s][:, lanes]) / (1 + np.abs(b[s][:, lanes]))).max()))
    return worst


def prove_vertex(v, data, xdata, need):
    """every slot that draws colour == the Xbox shader; the PC game left the group 8 .. 15 of the Xbox slots out, so its slot k with one of the
    bits 0x38 is the Xbox slot k + 8. Slots without bit 0x80 are for meshes with packed normals"""
    lib, xlib, n, skipped = SL.parse(data, 'le'), SL.parse(xdata, 'be'), 0, 0; wave = 'wave' in v.get('add', ())
    for k, at in enumerate(lib['slots']):
        if at == NONE: continue
        prog = A.decode(LM.trim(lib['entries'][at]['blob']))
        if not (draws_colour(k, prog) or wave) or (v.get('terrain') and BONE in LM.io_regs(prog, A.RT_INPUT)): continue
        xat = xlib['slots'][xbox_slot(k)]
        if xat == NONE: raise Fail('vertex slot %d is not on the Xbox' % k)
        try: xprog = XV.translate(xlib['entries'][xat]['blob'], VS_REGS)
        except XV.Reject: skipped += 1; continue                            # weighted bones: the translator has no safe form
        both = (need | {(0, 0)} if draws_colour(k, prog) else {(0, 0)}) & set(LM.io_regs(xprog, A.RT_TEXOUT)); lack = both - set(LM.io_regs(prog, A.RT_TEXOUT))
        if lack: raise Fail('vertex slot %d does not write %s' % (k, sorted(lack)))
        gap = max(vertex_gap(prog, xprog, s, both, packed=not k & 0x80) for s in (k, k + 1000))
        if gap > VS_TOL: raise Fail('vertex slot %d: differs from the Xbox by %.3g' % (k, gap))
        n += 1
    if not n: raise Fail('no vertex slot could be compared')
    return '%d slots == Xbox %d%s' % (n, v['xvs'], ', %d with weighted bones not translatable' % skipped if skipped else '')


# ---------------------------------------------------------------------------------------------- one tree
class Tree:
    """the DRMs of a step and the libraries of the whole tree"""
    def __init__(self, root, dlc):
        self.root, self.dlc, self.files, self.numbers, self._libs = root, dlc, {}, set(), None

    def load(self, rel):
        if rel not in self.files:
            with open(S.tree_file(self.root, rel), 'rb') as f: raw = f.read()
            d = DW.read(raw, 'le'); self.files[rel] = raw, d, E.by_key(d), E.by_key(S.xbox_drm(rel, self.dlc))
        return self.files[rel]

    def libs(self):
        """{library number: [(md5, relative path)]} of the whole tree"""
        if self._libs is None:
            self._libs = collections.defaultdict(dict)
            for p in E.drms(self.root):
                with open(p, 'rb') as f: raw = f.read()
                for s in DW.read(raw, 'le').sections:
                    if s.type == 9: self._libs[s.id].setdefault(md5(s.data), p)
                    elif s.type in (MATERIAL, MESH): self.numbers.add((s.type, s.id))
        return self._libs

    def library(self, number):
        """a library section by its number, from any file; every file must hold the same bytes"""
        hits = self.libs().get(number)
        if not hits: raise Fail('library %d is in no file of the tree' % number)
        if len(hits) != 1: raise Fail('library %d has %d versions in the tree' % (number, len(hits)))
        with open(next(iter(hits.values())), 'rb') as f: raw = f.read()
        return E.by_key(DW.read(raw, 'le'))[(9, number)]

    def section(self, kind, number):
        """a section from any file of the tree; every file that has it must hold the same bytes"""
        hits = {}
        for p in E.drms(self.root):
            with open(p, 'rb') as f: raw = f.read()
            for s in DW.read(raw, 'le').sections:
                if (s.type, s.id) == (kind, number): hits[md5(s.data + s.reloc)] = s
        if len(hits) != 1: raise Fail('section %d:%d has %d versions in the tree' % (kind, number, len(hits)))
        return next(iter(hits.values()))


def words(s): return u32(s.data, PASS2), u32(s.data, VSW)


def new_numbers(row):
    """{(section type, number of the PC game): number after the step}"""
    return {(int(t), int(a)): b for t, pairs_ in row.get('renumber', {}).items() for a, b in pairs_.items()}


def number_section(drm, kind, old, new):
    """a section of the file gets another number, and every section that names it names the new one"""
    s = next((q for q in drm.sections if (q.type, q.id) == (kind, old)), None)
    if s is None: return False
    if any((q.type, q.id) == (kind, new) for q in drm.sections): raise Fail('section %d:%d is in the file already' % (kind, new))
    s.id = new
    for q in drm.sections:
        if not q.reloc or q.type in (9, TEXTURE): continue
        r = R.parse(q.reloc, 'le'); at = [o for t, o in r.idref + r.idref_a if t == kind and u32(q.data, o) == old]
        if not at: continue
        d = bytearray(q.data)
        for o in at: struct.pack_into('<I', d, o, new)
        q.data = bytes(d)
    return True


def state(row, vertex, PS, pm):
    """'todo', 'done' or why the copy is left alone"""
    s = PS.get((MATERIAL, pm)) or PS.get((MATERIAL, new_numbers(row).get((MATERIAL, pm))))
    if s is None: return 'material is not in the file'
    ps, vs = words(s); v = vertex.get(row.get('vertex'))
    if ps == row['new'] and (v is None or vs == v['new']): return 'done'
    if ps in row['old'] and (v is None or vs in v['old']): return 'todo'
    return 'left alone: libraries %d / %d' % (ps, vs)


def build(row, vertex, textures, tree, todo, log, asm_dir=None):
    """(pixel library, vertex library or None, {(rel, PC material): MaterialParams}, {(rel, PC material): Binding}) of one row, everything proven"""
    rels = sorted(todo); _, _, PS, XS = tree.load(rels[0]); pm, xm = todo[rels[0]][0]
    if u32(XS[(10, xm)].data, PASS2, '>') != row['xlib']: raise Fail('Xbox material %d is not drawn with %d' % (xm, row['xlib']))
    xl = SL.parse(XS[(9, row['xlib'])].data, 'be'); number = row.get('donor') or words(PS[(10, pm)])[0]
    donor = SL.parse((PS[(9, number)] if (9, number) in PS else tree.library(number)).data, 'le'); sign = None; bound = {}
    for rel in rels:
        _, _, P2, X2 = tree.load(rel)
        for p, x in todo[rel]:
            if u32(X2[(10, x)].data, PASS2, '>') != row['xlib'] or md5(X2[(9, row['xlib'])].data) != md5(XS[(9, row['xlib'])].data):
                raise Fail('%s: Xbox material %d has another shader' % (rel, x))
            b = bound[(rel, p)] = Binding(P2, X2, P2[(10, p)], X2[(10, x)], textures)
            if sign not in (None, b.sign()): raise Fail('%s material %d: other texture records than the first copy' % (rel, p))
            sign = b.sign()
    codes = pixel_programs(row, xl, donor, dict(sign[0]), set(sign[1]), E.mparams(XS[(10, xm)], 'be'))
    progs = [A.decode(c) for c in codes]; reads = S.params_read(progs); data, _ = S.library(codes)
    tab = F9.pc_ctab(donor['entries'][next(o for o in donor['slots'] if o != NONE)]['blob'])
    need = {s for p in progs for s in E.ps_inputs(p) if s[0] in (5, 10)}
    if asm_dir:
        os.makedirs(asm_dir, exist_ok=True)
        for k, p in enumerate(progs):
            with open(os.path.join(asm_dir, '%d_s%d.asm' % (row['new'], k)), 'w') as f: f.write(A.format_program(p))
    log('Xbox %d -> %d (%s): %s, %d instructions, md5 %s' % (row['xlib'], row['new'], row['what'], 'lights' if is_lit(xl) else 'no lights',
                                                            max(len(E.body(p)) for p in progs), md5(data)))
    v = vertex.get(row.get('vertex')); vdata = None; xvs = {u32(tree.load(r)[3][(10, x)].data, VSW, '>') for r in rels for _, x in todo[r]}
    if len(xvs) != 1: raise Fail('the copies have different Xbox vertex shaders %s' % sorted(xvs))
    if v is not None:
        if xvs != {v['xvs']}: raise Fail('Xbox vertex shader %s, expected %d' % (sorted(xvs), v['xvs']))
        vdata = vertex_library(v, tree.library(v['base']).data, XS[(9, v['xvs'])].data)
        log('  vertex shader %s -> %d%s: %s' % (' / '.join(map(str, v['old'])), v['new'], ' = %d + %s' % (v['base'], ', '.join(v['add'])) if v.get('add') else ' (PC game)',
                                               prove_vertex(v, vdata, XS[(9, v['xvs'])].data, need)))
        if md5(vdata) != v['md5']: raise Fail('vertex library %d has md5 %s, expected %s' % (v['new'], md5(vdata), v['md5']))
    blocks, proof, proven = {}, [], {}; move = {int(a): b for a, b in row.get('move', {}).items()}
    for rel in rels:
        _, _, P2, X2 = tree.load(rel)
        for p, x in todo[rel]:
            vs = SL.parse(vdata or P2[(9, words(P2[(10, p)])[1])].data, 'le'); lack = need - E.vs_outputs(vs)
            if lack: raise Fail('%s material %d: the vertex shader never writes %s' % (rel, p, sorted(lack)))
            old, early = E.mparams(P2[(10, p)], 'le'), S.early_reads(P2, p)
            blocks[(rel, p)] = S.new_params(old, E.mparams(X2[(10, x)], 'be'), reads, early, move)
            same = repr((blocks[(rel, p)], E.mparams(X2[(10, x)], 'be'), bound[(rel, p)].side))     # the same values and textures: proven once
            if same not in proven: proven[same] = prove_copy(row, codes, X2, p, x, bound[(rel, p)].side, blocks[(rel, p)], tab)
            proof.append(proven[same])
    log('  %d copies in %d files: PC == Xbox %.3f' % (len(proof), len(rels), min(proof)))
    if md5(data) != row['md5']: raise Fail('library %d has md5 %s, expected %s' % (row['new'], md5(data), row['md5']))
    return data, vdata, blocks, bound


def add_library(drm, behind, number, data):
    """the library into the file (once); behind = section it stands behind"""
    for s in drm.sections:
        if (s.type, s.id) == (9, number):
            if s.data != data: raise Fail('library %d is in the file with other bytes' % number)
            return False
    drm.sections.insert(drm.sections.index(behind) + 1, DW.Section(9, number, data, b'', flags=behind.flags, ver=behind.ver, spec=behind.spec, pad=behind.pad))
    return True


def vertex_values(s, e):
    """MaterialParams of the vertex shader"""
    f = '>' if e == 'be' else '<'; at = dict(R.parse(s.reloc, e).internal).get(VS_VALUES + 4)
    return [struct.unpack_from(f + '4f', s.data, at + 16 * j) for j in range(u32(s.data, VS_VALUES, f))] if at is not None else []


def write_vertex_values(s, new):
    """the values of the Xbox for the vertex shader; a longer block goes to the end of the section"""
    if not new or vertex_values(s, 'le') == new: return
    r = R.parse(s.reloc, 'le'); d = bytearray(s.data); at = dict(r.internal).get(VS_VALUES + 4)
    if at is None or u32(s.data, VS_VALUES) < len(new):
        d += bytes(-len(d) % 16); at = len(d); d += bytes(16 * len(new)); r.internal = sorted([(a, b) for a, b in r.internal if a != VS_VALUES + 4] + [(VS_VALUES + 4, at)])
    struct.pack_into('<I', d, VS_VALUES, len(new))
    for j, v in enumerate(new): struct.pack_into('<4f', d, at + 16 * j, *v)
    s.data, s.reloc = bytes(d), R.write(r, 'le')
    if vertex_values(s, 'le') != new: raise Fail('material %d: vertex values read-back' % s.id)


def change_material(s, x, row, v, block, bound):
    if not {(9, PASS2), (9, VSW)} <= set(R.parse(s.reloc, 'le').idref): raise Fail('material %d: the library words are no references' % s.id)
    write_records(s, bound.records, bound.own); d = bytearray(s.data); struct.pack_into('<I', d, PASS2, row['new'])
    if v is not None: struct.pack_into('<I', d, VSW, v['new'])
    for o in (FORMAT, FLAGS): struct.pack_into('<I', d, o, u32(x.data, o, '>'))
    s.data = bytes(d); E.grow_params(s, block)
    if v is not None: write_vertex_values(s, vertex_values(x, 'be'))


def add_texture(drm, tree, number):
    """a texture a record names and the file does not have, from another file of the tree; True when it was added"""
    if any((s.type, s.id) == (TEXTURE, number) for s in drm.sections): return False
    s = tree.section(TEXTURE, number); last = max(k for k, q in enumerate(drm.sections) if q.type == TEXTURE)
    drm.sections.insert(last + 1, DW.Section(TEXTURE, number, s.data, s.reloc, flags=s.flags, ver=s.ver, spec=s.spec, pad=s.pad))
    return True


def targets(drm, skip):
    """per section that was there before: the sections its external pointers lead to"""
    names = [(s.type, s.id) for s in drm.sections]
    return [[(names[i] if i < len(names) else None, a, b) for i, a, b in R.parse(s.reloc, 'le').external] if s.reloc and s.type not in (9, TEXTURE) else []
            for s in drm.sections if (s.type, s.id) not in skip]


def new_file(rel, tree, rows, vertex, todo, built):
    """the changed file and the numbers of its new libraries"""
    raw, _, _, XS = tree.load(rel); drm = DW.read(raw, 'le'); PS = E.by_key(drm); added, changed = set(), set()
    for row in rows:
        if rel not in todo[row['new']]: continue
        data, vdata, blocks, bound = built[row['new']]; v = vertex.get(row.get('vertex'))
        for p, x in todo[row['new']][rel]:
            s = PS[(10, p)]; ps, vs = words(s)
            if add_library(drm, PS[(9, ps)], row['new'], data): added.add((9, row['new']))
            if v is not None and add_library(drm, PS[(9, vs)], v['new'], vdata): added.add((9, v['new']))
            added |= {(TEXTURE, n) for n in bound[(rel, p)].added if n > ENGINE_TEXTURES and add_texture(drm, tree, n)}
            change_material(s, XS[(10, x)], row, v, blocks[(rel, p)], bound[(rel, p)]); changed.add((10, p))
    own = {k: n for row in rows if rel in todo[row['new']] for k, n in new_numbers(row).items()}; own = {k: n for k, n in own.items() if number_section(drm, *k, n)}
    out = drm.write('le')
    if raw[:4] in (b'CDRM', b'MRDC'): out = DW.cdrm_encode(out, 'le')
    a, b = DW.read(raw, 'le'), DW.read(out, 'le')
    for (kind, old), new in own.items(): number_section(b, kind, new, old)       # with the old numbers back, only the materials differ
    rest = [s for s in b.sections if (s.type, s.id) not in added]
    if len(rest) != len(a.sections): raise Fail('%s: other sections' % rel)
    diff = {(s.type, s.id) for s, t in zip(a.sections, rest) if (s.type, s.id, s.data, s.reloc) != (t.type, t.id, t.data, t.reloc)}
    if diff != changed: raise Fail('%s: changed sections %s' % (rel, sorted(diff ^ changed)))
    if targets(a, set()) != targets(b, added): raise Fail('%s: a pointer into another section moved' % rel)
    return out, sorted(added) + [(kind, n) for (kind, _), n in sorted(own.items())], len(changed)


def work(job):
    """one row in a process of its own: (number, result or None, printed lines)"""
    row, vertex, textures, root, dlc, todo, asm_dir = job; lines = []
    try: return row['new'], build(row, vertex, textures, Tree(root, dlc), todo, lines.append, asm_dir), lines
    except Fail as e: return row['new'], None, lines + ['REFUSED Xbox %d -> %d: %s' % (row['xlib'], row['new'], e)]


def build_rows(rows, vertex, textures, tree, todo, asm_dir, jobs):
    jobs_ = [(r, vertex, textures, tree.root, tree.dlc, todo[r['new']], asm_dir) for r in rows if todo[r['new']]]
    if jobs < 2 or len(jobs_) < 2: yield from map(work, jobs_); return
    with multiprocessing.Pool(min(jobs, len(jobs_))) as pool: yield from pool.imap(work, jobs_)


def run(mode, root, out_dir, step, dlc, only, asm_dir, jobs):
    rows, vertex, textures = table(step); rows = [r for r in rows if not only or r['xlib'] in only]; tree = Tree(root, dlc); todo, left, bad = {}, 0, []
    for row in rows:
        mine = todo[row['new']] = {}
        for rel, mats in row['copies'].items():
            if not os.path.isfile(S.tree_file(root, rel)): print('%s: not in the tree' % rel); continue
            with open(S.tree_file(root, rel), 'rb') as f: PS = E.by_key(DW.read(f.read(), 'le'))
            for p, x in pairs(mats):
                now = state(row, vertex, PS, p); left += now == 'todo'
                if now == 'todo': mine.setdefault(rel, []).append((p, x))
                elif now != 'done': bad.append('%s material %d: %s' % (rel, p, now))
    for b in bad: print(b)
    if mode == 'scan':
        print('scan %s: %d copies still on the old libraries, %d left alone' % (step, left, len(bad)))
        return 1 if left else 0
    want = {r['new']: r['md5'] for r in rows}; want.update({v['new']: v['md5'] for v in vertex.values() if v['new'] != v['base']})
    clash = sorted(n for n, m in want.items() if set(tree.libs().get(n, {})) - {m})
    clash += sorted({(k[0], n) for r in rows if todo[r['new']] for k, n in new_numbers(r).items()} & tree.numbers)
    if clash: print('numbers in use with other bytes: %s' % clash); return 1
    built, refused = {}, []
    for number, result, lines in build_rows(rows, vertex, textures, tree, todo, asm_dir, jobs):
        print('\n'.join(lines), flush=True); built[number] = result
        if result is None: refused.append(number); todo[number] = {}
    done = copies = 0
    for rel in sorted({r for t in todo.values() for r in t}):
        data, added, n = new_file(rel, tree, rows, vertex, todo, built); dst = S.tree_file(out_dir, rel); copies += n
        if mode == 'verify':
            with open(dst, 'rb') as f: same = f.read() == data
            if not same: refused.append(rel)
            print('%s: %s' % (rel, 'equal' if same else 'DIFFERENT')); done += same; continue
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, 'wb') as f: f.write(data)
        done += 1; print('%s: %d materials, new sections %s, md5 %s (before %s)' % (rel, n, ['%d:%d' % q for q in added], md5(data), md5(tree.load(rel)[0])))
    print('%s %s: %d files, %d material copies, %d refused, %d left alone' % (mode, step, done, copies, len(refused), len(bad)))
    return 1 if refused or bad else 0


# ---------------------------------------------------------------------------------------------- selftest
def made_material():
    """a material section with three ordinary records, one per-instance record and two values"""
    d = bytearray(0xa0 + 4 * 16); at, val = 0xa0, 0x80
    d[INST], d[OWN], d[ORD], d[TOTAL] = 1, 2, 3, 4
    struct.pack_into('<I', d, 0x58, 2); struct.pack_into('<8f', d, val, *range(8))
    for k, reg in enumerate((4, 7, 2, 1)): struct.pack_into('<IIIBB', d, at + 16 * k, 100 + k, 0, k, 0, reg)
    r = R.Reloc(); r.internal = [(RECORDS, at), (0x5C, val)]; r.idref = [(9, PASS2), (9, VSW)] + [(5, at + 16 * k) for k in range(4)]
    return DW.Section(10, 1, bytes(d), R.write(r, 'le'))


def made_references(*idref):
    r = R.Reloc(); r.idref = list(idref); return r


def made_file(*sections): return DW.Drm(list(sections))


def selftest():
    ok = []

    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))

    def refused(call):
        try: call()
        except Fail: return True
    s = made_material(); old = records(s, 'le'); write_records(s, [old[2], old[0], old[3]], 2); r = R.parse(s.reloc, 'le')
    check('a shorter list: order, registers, counts', [(q.texture, q.register, q.instance) for q in records(s, 'le')] == [(102, 2, False), (100, 4, False), (103, 1, True)]
          and tuple(s.data[o] for o in (INST, OWN, ORD, TOTAL)) == (1, 2, 2, 3))
    check('one reference per record', sorted(o for t, o in r.idref if t == TEXTURE) == [0xa0, 0xb0, 0xc0])
    check('the values are untouched', E.mparams(s, 'le') == [(0.0, 1.0, 2.0, 3.0), (4.0, 5.0, 6.0, 7.0)])
    s = made_material(); more = old[:3] + [old[0]._replace(texture=200, register=9)] + old[3:]; write_records(s, more, 4)
    check('a longer list: the section grows', records(s, 'le') == more and len(s.data) == 0xa0 + 5 * 16 and len([1 for t, o in R.parse(s.reloc, 'le').idref if t == TEXTURE]) == 5)
    s = made_material(); before = s.data; write_records(s, old, s.data[OWN]); check('the same list: nothing changes', s.data == before)
    write_vertex_values(s, [(5.0, 1.0, 2.0, 0.0)]); check('values of the vertex shader are added', vertex_values(s, 'le') == [(5.0, 1.0, 2.0, 0.0)] and records(s, 'le') == old and E.mparams(s, 'le')[1] == (4.0, 5.0, 6.0, 7.0))
    start = 'vs_3_0\ndcl_position v0\n'
    plain = A.parse_text(start + 'dcl_position o0\nmul r0, v0, c0\nmov o0, r0\n')
    index = 'mad r1, v1, c0.x, c0.y\nfrc r2, r1\nadd r1, r1, -r2\nmul r1, r1, c0.z\nmova a0%s, r1%s\n'
    rigid = A.parse_text('vs_3_0\ndef c0, 255, 0.5, 4, 0\ndcl_position v0\ndcl_blendindices v1\ndcl_position o0\n' + index % ('.x', '.x') + 'mov o0, v0\n')
    heavy = A.parse_text('vs_3_0\ndef c0, 255, 0.5, 4, 0\ndcl_position v0\ndcl_blendindices v1\ndcl_blendweight v2\ndcl_position o0\n' + index % ('', '') + 'mov o0, v0\n')
    rng = np.random.RandomState(1); n = 50; bone = rng.randint(0, 24, (n, 4)); weight = rng.dirichlet((1, 1, 1, 1), n).astype(np.float32)
    values = {(0, 0): rng.uniform(0, 1, (n, 4)).astype(np.float32), BONE: (bone / 255.0).astype(np.float32), WEIGHT: weight}
    consts = {r: rng.uniform(0, 1, 4).astype(np.float32) for r in range(256)}
    row4 = np.array([[consts[ROW4 + 4 * b] for b in line] for line in bone])
    for name, prog, want in (('no bones', plain, np.zeros((n, 4))), ('one bone', rigid, row4[:, 0]), ('four bones', heavy, (row4 * weight[:, :, None]).sum(1))):
        check('%s: COLOR1 = fourth row of the bone' % name, np.allclose(run_vertex(with_colour1(prog), values, consts, n)[COLOR1], want, atol=1e-5))
    check('a second COLOR1 is refused', refused(lambda: with_colour1(with_colour1(plain))))
    flat = A.parse_text(start + 'dcl_texcoord v1\ndcl_position o0\ndcl_texcoord o1\nmov o0, v0\nmov o1, v1\n')
    values.update({UV: rng.uniform(0, 1, (n, 4)).astype(np.float32), UV1: rng.uniform(0, 1, (n, 4)).astype(np.float32)}); out = run_vertex(with_uv1(flat), values, consts, n)[UV]
    check('second texture coordinate in zw, the first stays', np.allclose(out[:, :2], values[UV][:, :2]) and np.allclose(out[:, 2:], values[UV1][:, 1::-1] * consts[VS_REGS['TexcoordScales']][1]))
    check('two equal vertex shaders: no gap', vertex_gap(plain, plain, 3, {(0, 0)}) == 0)
    check('a moved position is found', vertex_gap(plain, A.parse_text(A.format_program(plain).replace('c0', 'c1')), 3, {(0, 0)}) > VS_TOL)
    with open(TABLE, encoding='utf-8') as f: t = json.load(f)
    rows, vertex = t['rows'], t['vertex']
    sea = 'dcl_normal v1\ndcl_position o0\ndcl_texcoord2 o1\n'; flat = A.parse_text(start + sea + 'def c5, 2, 0, 0, 0\nmul r0, v0.y, c1\nmad r0, v0.x, c0, r0\nmad r0, v0.z, c2, r0\nadd o0, r0, c3\nmov o1.xyz, v1\n')
    xsea = A.parse_text(start + sea + 'def c1, 0.5, 0, 0, 0\n'.replace('c1', 'c200') + 'mov r3, v0\nmul r1.xyz, v1, c23.x\nmad r2.xyz, r1, c200.x, r3\nmul r0, r2.y, c1\nmad r0, r2.x, c0, r0\nmad r0, r2.z, c2, r0\nadd o0, r0, c3\nmov o1.xyz, r1\n')
    check('a flat sea is found', vertex_gap(flat, xsea, 3, {(0, 0)}) > VS_TOL and moved_position(flat, xsea, False)[1] == [(2, 0), (2, 1), (2, 2)])
    check('waves: position and turned normal == Xbox', vertex_gap(with_wave(flat, xsea, False), xsea, 3, {(0, 0), (5, 2)}) < 1e-5)
    check('no waves: the program stays', with_wave(flat, flat, False) is flat)
    numbers = [r['new'] for r in rows] + sorted({(v['new'], v['md5']) for v in vertex.values() if v['new'] != v['base']})
    numbers = [q if isinstance(q, int) else q[0] for q in numbers]
    check('every new library has its own number', len(numbers) == len(set(numbers)))
    check('no material stands in two rows', len({(rel, p) for r in rows for rel, m in r['copies'].items() for p, _ in pairs(m)}) == sum(len(m) for r in rows for m in r['copies'].values()))
    check('every vertex entry a row names exists', all(r['vertex'] in vertex for r in rows if r.get('vertex')))
    user = DW.Section(MESH, 7, struct.pack('<4I', 1, 5, 1, 9), R.write(made_references((MATERIAL, 0), (TEXTURE, 4), (MATERIAL, 8)), 'le'))
    small = made_file(made_material(), user); number_section(small, MATERIAL, 1, 99)
    check('a new number: the section and every word that names it', [s.id for s in small.sections] == [99, 7] and struct.unpack('<4I', user.data) == (99, 5, 99, 9))
    check('a number that is taken is refused', refused(lambda: number_section(made_file(made_material(), DW.Section(MATERIAL, 2, b'', b'')), MATERIAL, 1, 2)))
    fresh = [(k[0], n) for r in rows for k, n in new_numbers(r).items()]
    check('new section numbers are used once', len(fresh) == len(set(fresh)) and not set(fresh) & {k for r in rows for k in new_numbers(r)})
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    a = list(a); opt = {}
    for k in ('--dlc', '--only', '--asm', '--jobs'):
        if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    only = {int(x) for x in opt['--only'].split(',')} if '--only' in opt else None
    if a == ['selftest']: return selftest()
    if len(a) == 3 and a[0] == 'scan': return run('scan', a[1], None, a[2], opt.get('--dlc'), only, None, 1)
    if len(a) != 4 or a[0] not in ('fix', 'verify'): print(__doc__); return 2
    if os.path.abspath(a[1]) == os.path.abspath(a[2]): print('OUT_DIR must be another folder'); return 2
    return run(a[0], a[1], a[2], a[3], opt.get('--dlc'), only, opt.get('--asm'), int(opt.get('--jobs', 4)))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
