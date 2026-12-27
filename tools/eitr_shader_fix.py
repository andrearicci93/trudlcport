"""Step B315_eitr: the Eitr of the DLC 2 end sequence (co_dlc2_goo.drm) gets its own pixel shaders, translated from the
Xbox originals, instead of the PC base-game surrogates the converter picks.

What is wrong in the data: the converter maps a DLC shader that has no PC twin to a surrogate PC lib (tools/shader_map.py,
classes C1-C3 / D). For co_dlc2_goo that is
  * material 26298 (the Eitr surface Natla drowns in, 7 textures incl. a cube map, 21 MaterialParams): Xbox pass-2 PS
    2712 -> PC surrogate 1594 (base-game goo shader: other sampler layout, reads 20 params);
  * materials 26639 / 26640 (goo refraction): Xbox pass-2 PS 2375 -> PC surrogate 163 (refraction shader of the base
    game with two extra engine texture records the Xbox material does not have).
The shaders then draw what the base-game shader computes, not what the DLC shader computes.

What the step does (per group, fixed table GROUPS below - the step needs no pickle and no work/ data):
  0. A group is done only when all its materials point at one of its surrogates (163 or 3603 = the copy of 163 with
     filled fade slots from tools/fade_slots_fix.py, B314_fadeslots, so this step gives the same result before or after that one).
  1. Xbox side: the Xbox original co_dlc2_goo.drm (found the way tools/convert_dlc.py finds it), its ShaderLib of the
     group and the material's texture records and MaterialParams.
  2. PC side: the surrogate lib in the tree file supplies the PC constant registers (its CTAB: CameraPosition,
     TimeVector, GlobalParams, MaterialOpacity, MaterialParams c100+j); the material's texture records give the Xbox ->
     PC sampler map (ordinary records by position, per-instance records by kind byte; PC records the Xbox material does
     not have are allowed only behind the Xbox ones and must not be sampled by the new shader); DXN textures (Xbox
     texture format 0x31) get the translator's `dxn` option.
  3. Every PC slot k of the surrogate's slot table is translated from Xbox slot k & 1 (odd = fade variant, so no empty
     odd slot is left) with work/ws/shader4/xenos2sm3.py (the translator of main, with its native D3D9 guards).
  4. Proofs per slot, all must hold or the group is refused (file left unchanged):
       - VM: the PC program == the same Xbox shader translated with the Xbox constant registers (sm3vm, random inputs,
         deterministic textures with the game's DXN layout, the Xbox MaterialParams), >= 99.9 % of 300 pixels;
       - f4_lint (strict, one constant register per instruction) and the native D3D9 forms (no abs / -abs on a
         constant, no sincos dst == src, no two constant registers in one instruction);
       - every interpolator the PS reads is written by the material's PC vertex shader (when that lib is in the file).
  5. The slots are packed as a new ShaderLib (base PC layout, new entry hashes not used anywhere in the tree), inserted
     after the surrogate lib; the materials' pass-2 word -> the new lib; their PS MaterialParams := the Xbox material's
     (26298: 20 -> 21 vec4, the block grows in place). New lib ids 3432 / 3431 (the ids the community fork gave the same
     translations, so the two builds agree); refused when an id is already used by any DRM of the tree. The md5 of
     each new lib is fixed in GROUPS (`out`): a translator or input that gives other bytes is refused, not written.
  6. Read-back: all original sections in order, only the group's materials changed, the new libs byte-equal, params
     read back. Re-scan of the written file: 0 groups left.

Usage (from the repository root; read-only except fix / apply):
  python -I tools/eitr_shader_fix.py scan TREE [--report R.json]
        groups still on their surrogate (exit 1 when there is one)
  python -I tools/eitr_shader_fix.py fix TREE OUT_DIR [--report R.json] [--asm DIR]
        translate, prove and write the changed DRM(s) into OUT_DIR (same relative path); --asm: disassembly per slot
  python -I tools/eitr_shader_fix.py apply TREE [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs. TRUDLC_PACK_FIRST / TRUDLC_EXTRA_XBOX as for tools/convert_dlc.py.
"""
import sys, os, re, struct, json, hashlib, collections, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'work', 'ws', 'shader4'), os.path.join(ROOT, 'work', 'ws', 'xenos')]
import drm_write as DW, drm_reloc as R, shaderlib as SL
from settings import shown


def _require(name, needed_by):
    """import a shader helper of work/ws/shader4 or work/ws/xenos: stop with a clear message instead of a bare
    ModuleNotFoundError (tools/import_audit.py lists these calls as OPTIONAL)"""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name != name: raise
        raise SystemExit('%s needs %s.py of work/ws/shader4 or work/ws/xenos, which is not in this checkout' % (needed_by, name))


XL = _require('xenos_xlat', 'the Xbox shader reader')
xenos2sm3 = _require('xenos2sm3', 'the translation')
sm3asm = _require('sm3asm', 'the shader assembler')
sm3dis = _require('sm3dis', 'the shader reader')
sm3vm = _require('sm3vm', 'the VM proof')
f4_lint = _require('f4_lint', 'the lint')

NONE = 0xffffffff
FILE = 'co_dlc2_goo.drm'
PASS2, VSW = 0x30, 0x34                 # material words: pass-2 (colour) PS lib, VS lib
# surrogates: the PC libs a material of the group may point at before this step - the converter's surrogate, and 3603 =
# the copy of 163 with filled fade slots that the fade-slot step (tools/fade_slots_fix.py, B314_fadeslots) gives the
# refraction materials; this step gives the same libs before or after that one
GROUPS = (
    dict(xlib=2712, surrogates=(1594,), new=3432, mats=(26298,), out='5b2aa7c90226f852e32209e84101254a', what='Eitr surface of the end sequence'),
    dict(xlib=2375, surrogates=(163, 3603), new=3431, mats=(26639, 26640), out='bb104e35d817fdea7e5fc21dd6259659', what='goo refraction'),
)
ALIAS = {'CameraPosition': 'g_CameraPosition', 'TimeVector': 'TimeVectorPS', 'GlobalAmbientColor': 'g_Ambient'}
SALT = b'TRU-DLC B315_eitr|'
TOL = dict(rtol=1e-3, atol=1e-4)
N = 300
SKIP = ('dcl', 'def', 'defi', 'defb')


class Fail(Exception):
    pass


# ------------------------------------------------------------------------------------------------ material records
def internal(s, e):
    return dict(R.parse(s.reloc, e).internal)


def records_all(s, e):
    """texture records: byte(+0x52) ordinary ones, then byte(+0x50) per-instance ones ->
    [(tex id, type, kind byte, sampler register, per_instance)]"""
    tp = internal(s, e).get(0x54); f = '>' if e == 'be' else '<'
    if tp is None: return []
    n_ord, n_inst = s.data[0x52], s.data[0x50]; out = []
    for k in range(n_ord + n_inst):
        tid, _, typ = struct.unpack_from(f + 'III', s.data, tp + 16 * k)
        out.append((tid, typ, s.data[tp + 16 * k + 12], s.data[tp + 16 * k + 13], k >= n_ord))
    return out


def mparams(s, e):
    f = '>' if e == 'be' else '<'
    o = internal(s, e).get(0x5C); n = struct.unpack_from(f + 'I', s.data, 0x58)[0]
    return [tuple(struct.unpack_from(f + '4f', s.data, o + 16 * j)) for j in range(n)] if o is not None else []


def is_dxn(XS, tid):
    return (5, tid) in XS and struct.unpack_from('>I', XS[(5, tid)].data, 4)[0] & 0x3f == 0x31


def sampler_map(ps, xs, XS):
    """Xbox -> PC sampler registers of one material. Ordinary records by position (kind byte must agree); PC records
    behind the Xbox ones are returned as `extra` (their registers must stay unsampled); per-instance records by kind."""
    pr, xr = records_all(ps, 'le'), records_all(xs, 'be')
    po = [r for r in pr if not r[4]]; xo = [r for r in xr if not r[4]]
    if len(po) < len(xo): raise Fail('%d PC / %d Xbox ordinary records' % (len(po), len(xo)))
    pairs = []
    for j, (p, x) in enumerate(zip(po, xo)):
        if p[2] != x[2]: raise Fail('ordinary record %d: kind PC %d / Xbox %d' % (j, p[2], x[2]))
        pairs.append((x, p))
    byk = collections.defaultdict(list)
    for p in (r for r in pr if r[4]): byk[p[2]].append(p)
    for x in (r for r in xr if r[4]):
        if not byk.get(x[2]): raise Fail('per-instance Xbox record %s without a PC partner' % (x,))
        pairs.append((x, byk[x[2]].pop(0)))
    smap = {}
    for x, p in pairs:
        if smap.get(x[3], p[3]) != p[3]: raise Fail('Xbox sampler s%d on two PC registers' % x[3])
        smap[x[3]] = p[3]
    return smap, {p[3] for x, p in pairs if is_dxn(XS, x[0])}, {p[3] for p in po[len(xo):]}


# ------------------------------------------------------------------------------------------------ translation
def xbox_sampler_names(lib):
    out = {}
    for s in set(lib['slots']):
        if s == NONE: continue
        for c in XL.parse(lib['entries'][s]['blob']).ctab:
            if c['set'] == 3:
                for j in range(max(1, c.get('count', 1) or 1)): out.setdefault(c['reg'] + j, c['name'])
    return out


def norm_x(n): return re.sub(r'_[0-9A-F]{12,18}(?=_|$)', '_#', n)


def xsamp(xblob, regs_by_name):
    sm = {c['reg']: c['name'] for c in XL.parse(xblob).ctab if c['set'] == 3}
    def f(name, c):
        n = sm.get(c, name)
        return regs_by_name.get(n, regs_by_name.get(norm_x(n), c))
    return f


def pc_ctab(blob):
    return sm3dis.ctab_of(blob[:sm3dis.bytecode_len(blob)]) or []


class Consts:
    """Xbox constant name -> PC register: the surrogate's CTAB (with the PC names of ALIAS), MaterialParams c100 + j.
    A name the surrogate does not have is refused (no learned table)."""
    def __init__(self, pct):
        self.reg = {n: ri for n, rs, ri, rc in pct if rs == 2}; self.missing = set()

    def fn(self, name, j, count):
        n2 = ALIAS.get(name, name)
        if n2 in self.reg: return self.reg[n2] + j
        if name == 'MaterialParams': return 100 + j
        self.missing.add(name); return None


def translate(xblob, cfn, names, dxn):
    opts = {'dxn': set(dxn), 'dxn_full': set(dxn)} if dxn else {}
    try: t = xenos2sm3.translate(xblob, cfn, bools=None, samp=xsamp(xblob, names), opts=opts)
    except xenos2sm3.Reject as ex: raise Fail('translator: %s' % ex)
    return sm3asm.parse_text(t.text)


def xbox_regs(xblob):
    return {c['name']: c['reg'] for c in XL.parse(xblob).ctab if c['set'] == 2}


# ------------------------------------------------------------------------------------------------ proofs
def body(prog): return [i for i in prog.instrs() if i.op not in SKIP]


def run(prog, vals, consts, tex):
    vmap = {(i.usage & 31, (i.usage >> 16) & 15): i.ops[0].num for i in prog.instrs()
            if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_INPUT}
    state = {(sm3asm.RT_INPUT, r): vals[s].copy() for s, r in vmap.items()}
    hdr = [i for i in prog.instrs() if i.op in SKIP]
    vm = sm3vm.VM(sm3asm.Program(prog.kind, prog.major, prog.minor, hdr + body(prog)), N, state, consts, tex, {})
    vm.exec()
    return vm.reg, vm.kill


def dxn_tex(tex, dxn):
    """the game's DXN layout (our DXN -> DXT5): y = A, z = 0"""
    def f(smp, coords, mode):
        out = tex(smp, coords, mode)
        if smp in dxn: out = out.copy(); out[:, 1] = 1.0; out[:, 2] = 0.0
        return out
    return f


def vm_proof(T, Rx, xblob, K, XP, dxn, seed):
    """fraction of pixels where the PC program == the Xbox-register reference (colour output and kill mask)"""
    rng = np.random.RandomState(seed)
    vals = {(u, i): rng.uniform(0, 1, (N, 4)).astype(np.float32) for u in range(16) for i in range(16)}
    cx = {r: rng.uniform(0.05, 1.5, 4).astype(np.float32) for r in range(224)}
    cp = {r: rng.uniform(0.05, 1.5, 4).astype(np.float32) for r in range(224)}
    for c in XL.parse(xblob).ctab:
        if c['set'] != 2: continue
        for j in range(max(1, c['count'])):
            r = K.fn(c['name'], j, c['count'])
            if r is not None: cp[r] = cx[c['reg'] + j]
    regs = xbox_regs(xblob)
    for j, v in enumerate(XP):
        cx[100 + j] = cp[100 + j] = np.array(v, np.float32)
        if 'MaterialParams' in regs: cx[regs['MaterialParams'] + j] = np.array(v, np.float32)
    tex = dxn_tex(sm3vm.det_tex(lambda s: s), dxn)
    a, b = run(T, vals, cp, tex), run(Rx, vals, cx, tex)
    ca, cb = a[0].get((sm3asm.RT_COLOROUT, 0)), b[0].get((sm3asm.RT_COLOROUT, 0))
    if ca is None or cb is None: return 0.0 if (ca is None) != (cb is None) else 1.0
    return float((np.isclose(ca, cb, **TOL).all(axis=1) & (a[1] == b[1]) | (a[1] & b[1])).mean())


def native_forms(prog):
    """forms Windows' own D3D9 refuses (AMD, docs/DATA_FIXES.md B271): abs on a constant, sincos dst == src, two
    constant registers in one instruction -> list of findings"""
    out = []
    for i in prog.instrs():
        if i.op in SKIP: continue
        srcs = [o for o in i.ops if not o.isdst]
        cr = {(o.rtype, o.num) for o in srcs if o.rtype in (sm3asm.RT_CONST, sm3asm.RT_CONST2)}
        if any(o.rtype in (sm3asm.RT_CONST, sm3asm.RT_CONST2) and o.smod in (11, 12) for o in srcs): out.append('%s: abs on a constant' % i.op)
        if len(cr) > 1: out.append('%s: %d constant registers' % (i.op, len(cr)))
        if i.op == 'sincos' and any(o.rtype == i.ops[0].rtype and o.num == i.ops[0].num for o in srcs): out.append('sincos dst == src')
    return out


def sampled(prog):
    return {o.num for i in prog.instrs() if i.op in ('texld', 'texldl', 'texldb', 'texldd', 'texldp')
            for o in i.ops if o.rtype == sm3asm.RT_SAMPLER}


def ps_inputs(prog):
    return {(i.usage & 31, (i.usage >> 16) & 15) for i in prog.instrs() if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_INPUT}


def vs_outputs(lib):
    outs = set()
    for o in lib['slots']:
        if o == NONE: continue
        p = sm3asm.decode(lib['entries'][o]['blob'][:sm3dis.bytecode_len(lib['entries'][o]['blob'])])
        outs |= {(i.usage & 31, (i.usage >> 16) & 15) for i in p.instrs() if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_TEXOUT}
    return outs


# ------------------------------------------------------------------------------------------------ packing / writing
def cube_mask(bc):
    m = 0
    for i in sm3asm.decode(bc).instrs():
        if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_SAMPLER and (i.usage >> 27) & 15 == 3: m |= 1 << i.ops[0].num
    return m


def pc_lib(kind, sb):
    """base PC ShaderLib layout: slot table, entries {word0 = 0, size word (16 + bytecode) | dcl_cube mask << 16, hash}"""
    n = len(sb); tb = 4 * n; body_ = bytearray(); offs = {}; slots = []
    for h, bc in sb:
        if (h, bc) not in offs:
            offs[(h, bc)] = 8 + tb + len(body_)
            body_ += struct.pack('<II', 0, (16 + len(bc)) | (cube_mask(bc) << 16)) + h + bc
        slots.append(offs[(h, bc)])
    out = bytearray(bytes([kind, 0, 0, 0]) + struct.pack('<II', tb, 0) + struct.pack('<%dI' % n, *slots) + bytes(body_))
    struct.pack_into('<I', out, 8, len(out) - 4)
    return bytes(out)


def new_hash(bc, taken):
    for salt in range(1000):
        h = hashlib.blake2b(SALT + b'%d|' % salt + bc, digest_size=8).digest()
        if h not in taken: taken.add(h); return h
    raise Fail('no free entry hash')


def grow_params(s, vals):
    """PS MaterialParams := vals; the block grows in place when the Xbox has more vec4 than the PC material (bytes
    inserted at the block end, internal pointers / targets and id references behind it moved)"""
    r = R.parse(s.reloc, 'le'); o = dict(r.internal).get(0x5C); n = struct.unpack_from('<I', s.data, 0x58)[0]
    if o is None: raise Fail('material %d: no params block' % s.id)
    if r.external: raise Fail('material %d has external pointers' % s.id)
    d = bytearray(s.data); info = 'size kept'
    if len(vals) > n:
        at = o + 16 * n; add = 16 * (len(vals) - n)
        d[at:at] = bytes(add)
        r.internal = [(a + add if a >= at else a, b + add if (b > at or (b == at and not (a == 0x5C and n == 0))) else b)
                      for a, b in r.internal]
        r.idref = [(t, off + add if off >= at else off) for t, off in r.idref]
        r.idref_a = [(t, off + add if off >= at else off) for t, off in r.idref_a]
        s.reloc = R.write(r, 'le'); info = 'grown %d -> %d vec4' % (n, len(vals))
    struct.pack_into('<I', d, 0x58, max(n, len(vals)))
    for j, v in enumerate(vals): struct.pack_into('<4f', d, dict(R.parse(s.reloc, 'le').internal)[0x5C] + 16 * j, *v)
    s.data = bytes(d)
    got = mparams(s, 'le')
    if [tuple(np.float32(x) for x in g) for g in got[:len(vals)]] != [tuple(np.float32(x) for x in v) for v in vals]:
        raise Fail('material %d: params read-back' % s.id)
    return info


# ------------------------------------------------------------------------------------------------ tree
def drms(tree):
    out = []
    for r, _, fs in os.walk(tree):
        out += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith('.drm')]
    return sorted(out)


def tree_libs(tree, skip):
    """ShaderLib ids and entry hashes of every DRM of the tree except skip -> (ids {id: [file]}, hashes)"""
    ids = collections.defaultdict(list); hs = set()
    for p in drms(tree):
        if os.path.abspath(p) == os.path.abspath(skip): continue
        for s in DW.read(open(p, 'rb').read(), 'le').sections:
            if s.type != 9: continue
            ids[s.id].append(os.path.relpath(p, tree))
            try: hs |= {bytes(e['hash']) for e in SL.parse(s.data, 'le')['entries'].values()}
            except Exception: pass
    return ids, hs


def xbox_original():
    import convert_dlc as CD
    raw, src = CD.raw_dlc(FILE)
    if raw is None: raise Fail('Xbox original %s not found (TRUDLC_PACK_FIRST / TRUDLC_EXTRA_XBOX)' % FILE)
    return raw, src


def by_key(D):
    out = {}
    for s in D.sections: out.setdefault((s.type, s.id), s)
    return out


def current(PS, g):
    """the pass-2 libs the group's materials point at (None when a material is missing)"""
    if any((10, m) not in PS for m in g['mats']): return None
    return {struct.unpack_from('<I', PS[(10, m)].data, PASS2)[0] for m in g['mats']}


def state(PS, g):
    """'todo' (all materials on one surrogate), 'done' (all on the new lib) or a refusal text"""
    words = current(PS, g)
    if words is None: return 'materials %s not all in the file' % list(g['mats'])
    if len(words) == 1 and words <= set(g['surrogates']): return 'todo'
    if words == {g['new']}: return 'done'
    return 'other pass-2 libs %s (left alone)' % sorted(words)


def build_group(g, PS, XS, log, asm_dir=None):
    """-> list of 8 (or the surrogate's slot count) PC bytecodes, every slot proven"""
    m0 = g['mats'][0]; sur = min(current(PS, g))
    xm = XS.get((10, m0))
    if xm is None: raise Fail('Xbox material %d missing' % m0)
    if struct.unpack_from('>I', xm.data, PASS2)[0] != g['xlib']: raise Fail('Xbox material %d pass 2 is not lib %d' % (m0, g['xlib']))
    if (9, g['xlib']) not in XS or (9, sur) not in PS: raise Fail('Xbox lib %d / PC lib %d missing' % (g['xlib'], sur))
    XL_ = SL.parse(XS[(9, g['xlib'])].data, 'be'); PL = SL.parse(PS[(9, sur)].data, 'le')
    XP = mparams(xm, 'be')
    sig = None
    for m in g['mats']:
        s = (sampler_map(PS[(10, m)], XS[(10, m)], XS), )
        if sig is not None and s != sig: raise Fail('materials of the group differ in their records')
        sig = s
    smap, dxn, extra = sig[0]
    pslots = PL['slots']
    occ = next(o for o in pslots if o != NONE)
    pct = pc_ctab(PL['entries'][occ]['blob'])
    K = Consts(pct)
    # samplers of the material records through the record map; an engine sampler no record covers (2375:
    # AttenuationSampler s15) by its name in the surrogate's CTAB
    xnames = xbox_sampler_names(XL_); psamp = {n: ri for n, rs, ri, rc in pct if rs == 3}
    log.append('group %d -> %d: materials %s on PC lib %d, sampler map %s, DXN %s, extra PC records on %s, %d Xbox params, %d slots'
               % (g['xlib'], g['new'], list(g['mats']), sur, sorted(smap.items()), sorted(dxn), sorted(extra), len(XP), len(pslots)))
    names = {}
    for r, n in sorted(xnames.items()):
        if r in smap: names[n] = smap[r]
        elif n in psamp and psamp[n] not in set(smap.values()) | extra: names[n] = psamp[n]; log.append('  engine sampler %s: Xbox s%d -> PC s%d (surrogate CTAB)' % (n, r, psamp[n]))
        else: raise Fail('Xbox sampler s%d %s: no PC record and not in the surrogate CTAB' % (r, n))
    res = []
    for k in range(len(pslots)):
        xs = XL_['slots'][k & 1] if XL_['slots'][k & 1] != NONE else XL_['slots'][0]
        xblob = XL_['entries'][xs]['blob']
        T = translate(xblob, K.fn, names, dxn)
        if K.missing: raise Fail('slot %d: constants without a PC register in the surrogate: %s' % (k, sorted(K.missing)))
        regs = xbox_regs(xblob)
        Rx = translate(xblob, lambda n, j, c: regs[n] + j if n in regs else None, names, dxn)
        bc = sm3asm.encode(T)
        errs = f4_lint.lint(bc, True)
        if errs: raise Fail('slot %d: f4_lint %s' % (k, errs[:3]))
        nf = native_forms(sm3asm.decode(bc))
        if nf: raise Fail('slot %d: native D3D9 forms %s' % (k, nf[:3]))
        bad = sorted(sampled(T) & extra)
        if bad: raise Fail('slot %d samples the extra PC records s%s' % (k, bad))
        m = min(vm_proof(T, Rx, xblob, K, XP, dxn, 5 + k), vm_proof(T, Rx, xblob, K, XP, dxn, 105 + k))
        if m < 0.999: raise Fail('slot %d: PC != Xbox %.3f' % (k, m))
        log.append('  slot %d <- Xbox slot %d: %d instructions, PC == Xbox %.3f, f4_lint ok, native forms ok' % (k, k & 1, len(body(T)), m))
        if asm_dir:
            os.makedirs(asm_dir, exist_ok=True)
            open(os.path.join(asm_dir, '%d_s%d.asm' % (g['new'], k)), 'w').write(sm3asm.format_program(T))
        res.append(bc)
    for m in g['mats']:
        vid = struct.unpack_from('<I', PS[(10, m)].data, VSW)[0]
        if (9, vid) not in PS: log.append('  material %d: VS %d not in the file, interpolators not checked' % (m, vid)); continue
        need = set()
        for bc in res: need |= {s for s in ps_inputs(sm3asm.decode(bc)) if s[0] in (5, 10)}
        lack = need - vs_outputs(SL.parse(PS[(9, vid)].data, 'le'))
        if lack: raise Fail('PS reads %s, PC VS %d of material %d never writes them' % (sorted(lack), vid, m))
        log.append('  material %d: every interpolator the PS reads is written by VS %d' % (m, vid))
    return res


def apply_groups(raw, D, XS, todo, taken, log, asm_dir):
    PS = by_key(D)
    added = {}; changed = {}
    for g in todo:
        res = build_group(g, PS, XS, log, asm_dir)
        uniq = {}
        sb = []
        for bc in res:
            if bc not in uniq: uniq[bc] = new_hash(bc, taken)
            sb.append((uniq[bc], bc))
        sur = min(current(PS, g))
        old = PS[(9, sur)]
        data = pc_lib(old.data[0], sb)
        D.sections.insert(D.sections.index(old) + 1, DW.Section(9, g['new'], data, b'', flags=old.flags, ver=old.ver, spec=old.spec, pad=old.pad))
        added[g['new']] = data
        XP = mparams(XS[(10, g['mats'][0])], 'be')
        for m in g['mats']:
            s = PS[(10, m)]
            if (9, PASS2) not in set(R.parse(s.reloc, 'le').idref): raise Fail('material %d: +%#x is not a ShaderLib reference' % (m, PASS2))
            d = bytearray(s.data); struct.pack_into('<I', d, PASS2, g['new']); s.data = bytes(d)
            changed[m] = 'pass 2 %d -> %d, params = Xbox %d vec4 (%s)' % (sur, g['new'], len(XP), grow_params(s, mparams(XS[(10, m)], 'be')))
        h = hashlib.md5(data).hexdigest()
        log.append('  lib %d: %d slots, %d unique, %d bytes, md5 %s' % (g['new'], len(res), len(uniq), len(data), h))
        if h != g['out']: raise Fail('lib %d md5 %s, expected %s (GROUPS out)' % (g['new'], h, g['out']))
    o = D.write('le')
    if raw[:4] in (b'CDRM', b'MRDC'): o = DW.cdrm_encode(o, 'le')
    A = DW.read(raw, 'le').sections; B = DW.read(o, 'le').sections
    rest = [s for s in B if not (s.type == 9 and s.id in added)]
    if len(rest) != len(A): raise Fail('read-back: section count')
    diff = {(a.type, a.id) for a, b in zip(A, rest) if (a.type, a.id, a.data, a.reloc) != (b.type, b.id, b.data, b.reloc)}
    if not diff <= {(10, m) for m in changed}: raise Fail('read-back: unexpected sections changed %s' % sorted(diff))
    for nid, data in added.items():
        if next(x for x in B if x.type == 9 and x.id == nid).data != data: raise Fail('read-back: lib %d' % nid)
    for m in sorted(changed): log.append('  material %d: %s' % (m, changed[m]))
    log.append('  read-back: %d original sections in order, %d materials changed, new libs %s' % (len(A), len(changed), sorted(added)))
    return o


def run_tree(tree, write, report, out_dir=None, asm_dir=None):
    st = collections.Counter(); log = []; written = []; refused = []
    paths = [p for p in drms(tree) if os.path.basename(p).lower() == FILE]
    if not paths: st['%s not in the tree' % FILE] += 1
    for p in paths:
        raw = open(p, 'rb').read(); D = DW.read(raw, 'le'); PS = by_key(D)
        rel = os.path.relpath(p, tree)
        todo = []
        for g in GROUPS:
            s = state(PS, g)
            st['group %d: %s' % (g['xlib'], s)] += 1
            print('%s group %d (%s, materials %s): %s' % (rel, g['xlib'], g['what'], list(g['mats']), s))
            if s == 'todo': todo.append(g)
        if not todo or not write: continue
        try:
            XR, src = xbox_original(); XS = by_key(DW.read(XR, 'be'))
            log.append('Xbox original %s md5 %s' % (src.replace('\\', '/').split('/')[-1], hashlib.md5(XR).hexdigest()[:8]))
            ids, taken = tree_libs(tree, p)
            used = {g['new']: ids[g['new']] for g in todo if g['new'] in ids or (9, g['new']) in PS}
            if used: raise Fail('lib ids already used in the tree: %s' % used)
            taken |= {bytes(e['hash']) for s in D.sections if s.type == 9 for e in SL.parse(s.data, 'le')['entries'].values()}
            o = apply_groups(raw, D, XS, todo, taken, log, asm_dir)
        except Fail as ex:
            refused.append('%s: %s' % (rel, ex)); print('REFUSED %s: %s' % (rel, ex)); continue
        dst = os.path.join(out_dir, rel) if out_dir else p
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(o)
        written.append((rel, dst)); st['groups translated'] += len(todo)
        log.append('%s: written, md5 %s (before %s)' % (rel, hashlib.md5(o).hexdigest(), hashlib.md5(raw).hexdigest()))
    for l in log: print(l)
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    if report:
        json.dump(dict(tree=shown(tree), write=write, stats=dict(st), log=log, refused=refused), open(report, 'w'), indent=1)
    return st, refused, written


def rescan(written):
    left = 0
    for rel, dst in written:
        PS = by_key(DW.read(open(dst, 'rb').read(), 'le'))
        left += sum(1 for g in GROUPS if state(PS, g) == 'todo')
    print('re-scan: %d file(s), %d group(s) left' % (len(written), left))
    return left


def main(argv):
    if not argv:
        print(__doc__); return 2
    opt = {}
    for k in ('--report', '--asm'):
        if k in argv: i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    if argv[0] == 'scan' and len(argv) == 2:
        st, _, _ = run_tree(argv[1], False, opt.get('--report'))
        return 1 if any(k.endswith(': todo') for k in st) else 0
    if argv[0] == 'fix' and len(argv) == 3 and os.path.abspath(argv[2]) == os.path.abspath(argv[1]):
        print('OUT_DIR must not be the input tree (use apply to write in place)'); return 2
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, refused, written = run_tree(argv[1], True, opt.get('--report'), argv[2] if argv[0] == 'fix' else None, opt.get('--asm'))
        left = rescan(written)
        print('%s: %d file(s) written, %d group(s) translated, %d refused, re-scan %d left'
              % (argv[0], len(written), st.get('groups translated', 0), len(refused), left))
        return 1 if refused or left else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
