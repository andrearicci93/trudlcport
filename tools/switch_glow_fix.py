"""The light inside the switches of DLC 2 (`dlc2_uo_punch_switch` material 22844, `dlc2_uo_capsuleadren_switch` material 26589) goes out again.

What is wrong in the data: the converter gives both materials the PC base-game shaders 688 (pixel) and 689 (vertex). On the Xbox the light is
drawn by unlit shaders of its own (pixel 2476 / 2473, vertex 2477 / 2474). They take two values from the vertex shader that 688 / 689 do not know:
  COLOR0  the colour of the vertex
  COLOR1  the fourth row of the bone matrix: a colour per part of the model, which the game changes at run time to fade the light
Without them the light is always drawn, and as a lit surface with the textures in the wrong roles: a white cylinder inside the column.

What the step does, per row of ROWS:
  1. Pixel shader: every slot k of a new library from slot k & 1 of the Xbox shader (work/ws/shader4/xenos2sm3.py). Constant registers come from the
     constant tables of the PC shaders of the same file, the sampler registers from the texture records of the material.
     Proof: the same shader with the Xbox registers gives the same colour in the shader VM (two seeds), f4_lint, the forms Windows' own D3D9 takes.
  2. Vertex shader: 689 with COLOR0 and COLOR1 added in the slots that draw colour, written the way the PC game writes them in its own shader 1512:
     the vertex colour; the fourth row of the bone, weighted where the slot has weights, 0 without bones. All instructions of 689 stay as they are.
     Proof: COLOR0 and COLOR1 == those of the Xbox vertex shader of the material (translated with xenos2sm3_vs.py) in the VM.
  3. Material: the two library words, and bit 31 of +0x44 (the material is lit) as on the Xbox: off, the new shader has no lights.
The md5 of the new libraries is pinned; a file with other libraries, another flag or other MaterialParams than the Xbox is left alone.
Open: the Xbox vertex shader 2474 also moves the surface of the capsule switch's light in small waves; 689 does not, before and after this step.

  python -I tools/switch_glow_fix.py scan TREE [--dlc FOLDER]             nothing is written; exit 1 when a material is still on 688 / 689
  python -I tools/switch_glow_fix.py fix TREE OUT_DIR [--dlc FOLDER]      changed DRMs go to OUT_DIR/<same path>, each verified; TREE is not written
  python -I tools/switch_glow_fix.py verify TREE OUT_DIR [--dlc FOLDER]   compares every section of the files in OUT_DIR with a fresh result
  python -I tools/switch_glow_fix.py selftest                             made-up shaders, no game file
TREE: mods folder of converted PC DRMs; --dlc: folder with the Xbox DLC packs, without it `xbox_dlc_dir` of trudlc.settings.json.
"""
import hashlib
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import drm_write as DW
import eitr_shader_fix as E
import look_material_fix as LM
import shaderlib as SL
import start_scene_restore as SR

XV = E._require('xenos2sm3_vs', 'the Xbox vertex shader')
A, Fail, NONE = E.sm3asm, E.Fail, E.NONE
PASS2, VSW, LIT = E.PASS2, E.VSW, 0x44                                      # material words: pixel library, vertex library, flags
OLD_PS, OLD_VS, NEW_VS = 688, 689, 3672
VS_MD5 = '0429264e7046e04e0bfe3787ec8ab516'
ROWS = (
    dict(rel='dlc2_uo_punch_switch.drm', mat=22844, xps=2476, xvs=2477, new=3670, md5='48e2c9e79331e612d7fa2e293a963b3a'),
    dict(rel='dlc2_uo_capsuleadren_switch.drm', mat=26589, xps=2473, xvs=2474, new=3671, md5='9a68a0cd507bdf923dd9637055d71cf6'),
)
COLOR0, COLOR1, WEIGHT, BONE, WORLD_POS = (10, 0), (10, 1), (1, 0), (2, 0), (5, 5)
BONES, ROW4 = 85, 88                                                       # SkinMatrices: four registers per bone
VS_REGS = {'SkinMatrices': BONES, 'ViewProject': 12, 'World': 4, 'WorldViewProject': 0, 'TexcoordScales': 254, 'CameraPos': 24,
           'fogScaleAndOffset': 22, 'TimeVector': 23, 'MaterialParams': 25}
SALT = b'TRU-DLC switch glow|'


def u32(data, at, order='<'): return struct.unpack_from(order + 'I', data, at)[0]


def md5(data): return hashlib.md5(data).hexdigest()


def entry_hash(code): return hashlib.blake2b(SALT + code, digest_size=8).digest()


def refused_by_d3dx(code):
    """what D3DX9 says against the shader; nothing when it is not there (not Windows)"""
    result = LM.d3dx_check(code)
    return ['D3DX9: %s' % result[1]] if result is not None and not result[0] else []


# ---------------------------------------------------------------------------------------------- pixel shader
class Constants(E.Consts):
    """Xbox constant name -> PC register: the table of the stand-in; a name it lacks from the other pixel shaders of the file, which must agree"""
    def __init__(self, tables):
        E.Consts.__init__(self, tables[0])
        for name in {n for t in tables[1:] for n, rset, _, _ in t if rset == 2} - set(self.reg):
            where = {r for t in tables[1:] for n, rset, r, _ in t if rset == 2 and n == name}
            if len(where) == 1: self.reg[name] = where.pop()


def tables_of(PS):
    """constant tables of the pixel shaders of the file, the stand-in first"""
    out = []
    for key in sorted((k for k in PS if k[0] == 9), key=lambda k: k[1] != OLD_PS):
        lib = SL.parse(PS[key].data, 'le')
        if lib['kind'] == 1: out += [E.pc_ctab(lib['entries'][o]['blob']) for o in sorted(set(lib['slots']) - {NONE})]
    return out


def pixel_library(row, PS, XS):
    """(library, log lines); every slot proven"""
    pm, xm = PS[(10, row['mat'])], XS[(10, row['mat'])]
    lib = SL.parse(XS[(9, row['xps'])].data, 'be'); params = E.mparams(xm, 'be')
    if params != E.mparams(pm, 'le'): raise Fail('the MaterialParams are not those of the Xbox')
    smap, dxn, extra = E.sampler_map(pm, xm, XS)
    names = {n: smap[r] for r, n in E.xbox_sampler_names(lib).items() if r in smap}
    if len(names) != len(E.xbox_sampler_names(lib)): raise Fail('a sampler of the Xbox shader has no texture record')
    regs = Constants(tables_of(PS)); done = []; lines = []
    for k in (0, 1):
        blob = lib['entries'][lib['slots'][k]]['blob']; own = E.xbox_regs(blob)
        prog = E.translate(blob, regs.fn, names, dxn)
        if regs.missing: raise Fail('constants without a PC register: %s' % sorted(regs.missing))
        code = A.encode(prog)
        problems = E.f4_lint.lint(code, True) + E.native_forms(A.decode(code)) + ['reads s%d' % s for s in sorted(E.sampled(prog) & extra)] + refused_by_d3dx(code)
        if problems: raise Fail('slot %d: %s' % (k, problems[:3]))
        ref = E.translate(blob, lambda n, j, c: own[n] + j if n in own else None, names, dxn)
        same = min(E.vm_proof(prog, ref, blob, regs, params, dxn, seed) for seed in (5 + k, 105 + k))
        if same < 0.999: raise Fail('slot %d: PC == Xbox only %.3f' % (k, same))
        lines.append('  pixel shader %d slot %d <- Xbox %d: %d instructions, PC == Xbox %.3f' % (row['new'], k, row['xps'], len(E.body(prog)), same))
        done.append((entry_hash(code), code))
    return E.pc_lib(1, [done[k & 1] for k in range(8)]), lines


# ---------------------------------------------------------------------------------------------- vertex shader
def free_constant(prog):
    """lowest constant register the program does not use; only for programs without bones (no relative reads)"""
    used = {o.num for i in prog.instrs() for o in i.ops if o.rtype == A.RT_CONST}
    if any(o.rel for i in prog.instrs() for o in i.ops): raise Fail('relative read in a slot without bones')
    return next(r for r in range(256) if r not in used)


def with_colours(prog):
    """the program with COLOR0 / COLOR1 behind its last instruction"""
    lines = A.format_program(prog, comments=False).splitlines()
    vin, vout = LM.io_regs(prog, A.RT_INPUT), LM.io_regs(prog, A.RT_TEXOUT)
    if COLOR0 in vin or {COLOR0, COLOR1} & set(vout): raise Fail('the vertex shader has a colour already')
    v, o = max(vin.values()) + 1, max(vout.values()) + 1
    if o + 1 > 11: raise Fail('no free output register')
    head, tail = [], ['mov o%d, v%d' % (o, v)]
    if WEIGHT in vin:
        w = vin[WEIGHT]
        tail += ['mul r0, v%d.y, c[a0.y+%d]' % (w, ROW4), 'mad r0, c[a0.x+%d], v%d.x, r0' % (ROW4, w), 'mad r0, c[a0.z+%d], v%d.z, r0' % (ROW4, w),
                 'mad o%d, c[a0.w+%d], v%d.w, r0' % (o + 1, ROW4, w)]
    elif BONE in vin: tail.append('mov o%d, c[a0.x+%d]' % (o + 1, ROW4))
    else:
        zero = free_constant(prog); head = ['def c%d, 0, 0, 0, 0' % zero]; tail.append('mov o%d, c%d' % (o + 1, zero))
    last = max(k for k, l in enumerate(lines) if l.strip().startswith('dcl'))
    text = lines[:1] + head + lines[1:last + 1] + ['dcl_color v%d' % v, 'dcl_color o%d' % o, 'dcl_color1 o%d' % (o + 1)] + lines[last + 1:] + tail
    new = A.parse_text('\n'.join(text) + '\n')
    old = [A.fmt_instr(i, 'vs') for i in E.body(prog)]
    if [A.fmt_instr(i, 'vs') for i in E.body(new)][:len(old)] != old: raise Fail('an instruction of the old vertex shader changed')
    return new


def draws_colour(k, prog): return bool(k & 0x40) or WORLD_POS in LM.io_regs(prog, A.RT_TEXOUT)


def vertex_library(old):
    """(library, {slot: program}) from library 689"""
    lib, slots, word0 = LM.lib_slots(old)
    if lib['kind'] != 0: raise Fail('library %d is no vertex shader' % OLD_VS)
    new, made, progs = list(slots), {}, {}
    for k, s in enumerate(slots):
        if s is None: continue
        prog = A.decode(s[1])
        if not draws_colour(k, prog): continue
        if s[1] not in made:
            code = A.encode(with_colours(prog)); problems = refused_by_d3dx(code)
            if problems: raise Fail('vertex slot %d: %s' % (k, problems[0]))
            made[s[1]] = (entry_hash(code), code, None)
        new[k] = made[s[1]]; progs[k] = A.decode(new[k][1])
    if not progs: raise Fail('no slot draws colour')
    return LM.pc_lib(0, new, word0), progs


def run_vertex(prog, values, consts, n):
    """{(usage, index): output} of a vertex shader in the VM"""
    regs = {(A.RT_INPUT, r): values[s].copy() for s, r in LM.io_regs(prog, A.RT_INPUT).items()}
    vm = E.sm3vm.VM(prog, n, regs, dict(consts), None, {}); vm.exec()
    return {s: vm.reg.get((A.RT_TEXOUT, r)) for s, r in LM.io_regs(prog, A.RT_TEXOUT).items()}


def colours_match(prog, xprog, seed, n=200):
    """largest difference of COLOR0 / COLOR1 between the two programs on the same random mesh, bones and constants"""
    rng = np.random.RandomState(seed); values = {}
    for s in sorted(set(LM.io_regs(prog, A.RT_INPUT)) | set(LM.io_regs(xprog, A.RT_INPUT))):
        v = rng.uniform(-1, 1, (n, 4))
        if s == BONE: v = rng.randint(0, 24, (n, 4)) / 255.0
        if s == WEIGHT: v = -np.sort(-rng.dirichlet((1, 1, 1, 1), n), axis=1)
        values[s] = v.astype(np.float32)
    consts = {r: rng.uniform(-1, 1, 4).astype(np.float32) for r in range(256)}
    a, b = run_vertex(prog, values, consts, n), run_vertex(xprog, values, consts, n)
    if any(x.get(c) is None for x in (a, b) for c in (COLOR0, COLOR1)): return 1e9
    return max(float(np.abs(a[c] - b[c]).max()) for c in (COLOR0, COLOR1))


def prove_vertex(row, progs, XS):
    """COLOR0 / COLOR1 of every slot against the Xbox shader; its fog slots are 40..42 / 168..170 where the PC has 32..34 / 160..162"""
    lib = SL.parse(XS[(9, row['xvs'])].data, 'be'); regs = dict(VS_REGS, NormalScaleOffset=21); n = 0
    for k, prog in sorted(progs.items()):
        at = lib['slots'][k if k & 0x40 else k + 8]
        if at == NONE: raise Fail('vertex slot %d is not on the Xbox' % k)
        try: xprog = XV.translate(lib['entries'][at]['blob'], regs)
        except XV.Reject as e: raise Fail('Xbox vertex slot %d: %s' % (k, e))
        worst = max(colours_match(prog, xprog, seed) for seed in (k, k + 1000))
        if worst > 1e-4: raise Fail('vertex slot %d: colours differ by %g' % (k, worst))
        n += 1
    return '  vertex shader %d = %d + COLOR0 / COLOR1 in %d slots, both == Xbox %d' % (NEW_VS, OLD_VS, n, row['xvs'])


# ---------------------------------------------------------------------------------------------- file
def state(row, PS):
    """'todo', 'done' or why the file is left alone"""
    s = PS.get((10, row['mat']))
    if s is None: return 'material %d is not in the file' % row['mat']
    libs, lit = (u32(s.data, PASS2), u32(s.data, VSW)), u32(s.data, LIT) >> 28
    if libs == (OLD_PS, OLD_VS) and lit == 9: return 'todo'
    if libs == (row['new'], NEW_VS) and lit == 1: return 'done'
    return 'left alone: libraries %d / %d, +0x44 = %#x' % (libs + (u32(s.data, LIT),))


def add_behind(drm, old, number, data):
    drm.sections.insert(drm.sections.index(old) + 1, DW.Section(9, number, data, b'', flags=old.flags, ver=old.ver, spec=old.spec, pad=old.pad))


def convert(row, raw, xdrm):
    """(new file, log lines)"""
    drm = DW.read(raw, 'le'); PS, XS = E.by_key(drm), E.by_key(xdrm); mat, xmat = PS[(10, row['mat'])], XS.get((10, row['mat']))
    if xmat is None or (u32(xmat.data, PASS2, '>'), u32(xmat.data, VSW, '>')) != (row['xps'], row['xvs']): raise Fail('other shaders in the Xbox file')
    if u32(mat.data, LIT) & 0x7fffffff != u32(xmat.data, LIT, '>'): raise Fail('+0x44 is not the Xbox word with bit 31')
    if not {(9, PASS2), (9, VSW)} <= set(R.parse(mat.reloc, 'le').idref): raise Fail('the library words are no references')
    if {(9, row['new']), (9, NEW_VS)} & set(PS): raise Fail('a new library number is already in the file')
    if any(R.parse(s.reloc, 'le').external for s in drm.sections if s.type in (9, 10)): raise Fail('a material points into another section')
    ps, lines = pixel_library(row, PS, XS); vs, progs = vertex_library(PS[(9, OLD_VS)].data)
    lines.append(prove_vertex(row, progs, XS))
    written = set().union(*(set(LM.io_regs(p, A.RT_TEXOUT)) for p in progs.values()))
    need = {s for o in SL.parse(ps, 'le')['entries'].values() for s in E.ps_inputs(A.decode(LM.trim(o['blob'])))}
    if need - written: raise Fail('the pixel shader reads %s, which no vertex slot writes' % sorted(need - written))
    for name, data, want in (('pixel', ps, row['md5']), ('vertex', vs, VS_MD5)):
        if md5(data) != want: raise Fail('%s library has md5 %s, expected %s' % (name, md5(data), want))
    add_behind(drm, PS[(9, OLD_PS)], row['new'], ps); add_behind(drm, PS[(9, OLD_VS)], NEW_VS, vs)
    d = bytearray(mat.data)
    struct.pack_into('<II', d, PASS2, row['new'], NEW_VS); struct.pack_into('<I', d, LIT, u32(xmat.data, LIT, '>')); mat.data = bytes(d)
    out = drm.write('le')
    return DW.cdrm_encode(out, 'le') if raw[:4] in (b'CDRM', b'MRDC') else out, lines


def pointers(drm):
    """per section the (type, number) its pointers into other sections lead to"""
    names = [(s.type, s.id) for s in drm.sections]
    return {k: [(names[i] if i < len(names) else None, a, b) for i, a, b in R.parse(s.reloc, 'le').external]
            for k, s in zip(names, drm.sections) if s.reloc and k[0] not in (9, 10)}


def differences(row, raw, new):
    """what in the new file is neither the old file nor the planned change"""
    a, b = DW.read(raw, 'le'), DW.read(new, 'le'); added = {(9, row['new']), (9, NEW_VS)}; out = []
    rest = [s for s in b.sections if (s.type, s.id) not in added]
    if [(s.type, s.id) for s in a.sections] != [(s.type, s.id) for s in rest] or len(b.sections) != len(rest) + 2: return ['other sections']
    for s, t in zip(a.sections, rest):
        if (s.data, s.reloc) == (t.data, t.reloc): continue
        words = [k for k in range(0, len(s.data), 4) if s.data[k:k + 4] != t.data[k:k + 4]]
        if (s.type, s.id) != (10, row['mat']) or s.reloc != t.reloc or len(s.data) != len(t.data) or words != [PASS2, VSW, LIT]: out.append('section %d:%d' % (s.type, s.id))
    if state(row, E.by_key(b)) != 'done': out.append('material %d' % row['mat'])
    for key, want in (((9, row['new']), row['md5']), ((9, NEW_VS), VS_MD5)):
        if md5(E.by_key(b)[key].data) != want: out.append('library %d' % key[1])
    if pointers(a) != pointers(b): out.append('pointers between sections')
    return out


def other_use(tree):
    """files of the tree that hold one of the new numbers with other bytes"""
    want = {row['new']: row['md5'] for row in ROWS}; want[NEW_VS] = VS_MD5; out = []
    for rel in SR.drms(tree):
        with open(os.path.join(tree, *rel.split('/')), 'rb') as f: raw = f.read()
        out += ['%s: library %d' % (rel, s.id) for s in DW.read(raw, 'le').sections if s.type == 9 and s.id in want and md5(s.data) != want[s.id]]
    return out


def run(mode, tree, out_dir, dlc):
    todo = bad = 0; archives = SR.packs(dlc) if mode != 'scan' else None
    if mode == 'fix':
        clash = other_use(tree)
        if clash: print('numbers in use: %s' % ', '.join(clash)); return 1
    for row in ROWS:
        src = os.path.join(tree, row['rel'])
        if not os.path.isfile(src): print('%s: not in the tree' % row['rel']); continue
        with open(src, 'rb') as f: raw = f.read()
        now = state(row, E.by_key(DW.read(raw, 'le'))); todo += now == 'todo'
        print('%s material %d: %s' % (row['rel'], row['mat'], now)); bad += now not in ('todo', 'done')
        if mode == 'scan' or now != 'todo': continue
        dst = os.path.join(out_dir, row['rel'])
        try:
            new, lines = convert(row, raw, SR.xbox_drm(row['rel'], archives)); print('\n'.join(lines))
            if mode == 'verify':
                with open(dst, 'rb') as f: new = f.read()
            wrong = differences(row, raw, new)
            if wrong: raise Fail(', '.join(wrong))
        except (Fail, SR.Fail, OSError, ValueError) as e: bad += 1; print('  REFUSED: %s' % e); continue
        if mode == 'fix':
            os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
            with open(dst, 'wb') as f: f.write(new)
        print('  %s: md5 %s (before %s), other sections equal' % ('verified' if mode == 'verify' else 'written', md5(new), md5(raw)))
    return 1 if bad or (mode == 'scan' and todo) else 0


# ---------------------------------------------------------------------------------------------- selftest
def selftest():
    ok = []

    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))

    def refused(call):
        try: call()
        except Fail: return True
    start = 'vs_3_0\ndcl_position v0\n'
    plain = A.parse_text(start + 'dcl_position o0\nmul r0, v0, c0\nmov o0, r0\n')
    index = 'mad r1, v1, c0.x, c0.y\nfrc r2, r1\nadd r1, r1, -r2\nmul r1, r1, c0.z\nmova a0%s, r1%s\n'
    rigid = A.parse_text('vs_3_0\ndef c0, 255, 0.5, 4, 0\ndcl_position v0\ndcl_blendindices v1\ndcl_position o0\n' + index % ('.x', '.x') + 'mov o0, v0\n')
    heavy = A.parse_text('vs_3_0\ndef c0, 255, 0.5, 4, 0\ndcl_position v0\ndcl_blendindices v1\ndcl_blendweight v2\ndcl_position o0\n' + index % ('', '') + 'mov o0, v0\n')
    rng = np.random.RandomState(1); n = 50; bone = rng.randint(0, 24, (n, 4)); weight = rng.dirichlet((1, 1, 1, 1), n).astype(np.float32)
    values = {(0, 0): rng.uniform(0, 1, (n, 4)).astype(np.float32), COLOR0: rng.uniform(0, 1, (n, 4)).astype(np.float32),
              BONE: (bone / 255.0).astype(np.float32), WEIGHT: weight}
    consts = {r: rng.uniform(0, 1, 4).astype(np.float32) for r in range(256)}
    row4 = np.array([[consts[ROW4 + 4 * b] for b in line] for line in bone])
    want = {'no bones': (plain, np.zeros((n, 4))), 'one bone': (rigid, row4[:, 0]), 'four bones': (heavy, (row4 * weight[:, :, None]).sum(1))}
    for name, (prog, colour1) in want.items():
        out = run_vertex(with_colours(prog), values, consts, n)
        check('%s: COLOR0 = vertex colour, COLOR1 = fourth row' % name, np.allclose(out[COLOR0], values[COLOR0]) and np.allclose(out[COLOR1], colour1, atol=1e-5))
    check('a vertex shader with a colour is refused', refused(lambda: with_colours(with_colours(plain))))
    check('a wrong row of the bone is found', colours_match(with_colours(rigid), A.parse_text(A.format_program(with_colours(rigid)).replace('+88', '+87')), 3) > 1e-4)
    table = [('MaterialOpacity', 2, 98, 1)]
    check('a constant missing in the stand-in comes from the other shaders', Constants([table, [('TimeVectorPS', 2, 53, 1)]]).fn('TimeVector', 0, 1) == 53)
    check('two registers for one name are refused', Constants([table, [('TimeVectorPS', 2, 53, 1)], [('TimeVectorPS', 2, 54, 1)]]).fn('TimeVector', 0, 1) is None)
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    a = list(a); dlc = None
    if '--dlc' in a: i = a.index('--dlc'); dlc = a[i + 1]; del a[i:i + 2]
    if a == ['selftest']: return selftest()
    if len(a) == 2 and a[0] == 'scan': return run('scan', a[1], None, dlc)
    if len(a) != 3 or a[0] not in ('fix', 'verify'): print(__doc__); return 2
    if os.path.abspath(a[1]) == os.path.abspath(a[2]): print('OUT_DIR must be another folder'); return 2
    return run(a[0], a[1], a[2], dlc)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
