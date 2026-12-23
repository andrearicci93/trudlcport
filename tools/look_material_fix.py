"""Step B316_look: the two full-screen look materials of the DLC 2 doppelganger and the DLC 2 thralls get pixel shaders
translated from the Xbox originals, a vertex shader that passes the vertex colour, and their Xbox MaterialParams, instead
of the PC stand-in pixel shader 405 the converter picks (the grey flashback of the DLC 2 end scene draws black).

What is wrong in the data (B289 kit, the same in every DRM that holds the materials: doppelganger_casual,
dlc_doppel_costume_a and the four DLC 2 thrall DRMs; the engine keeps the first loaded copy of a material id, so every
copy must be the same):
  * material 24958: Xbox libs (2367, 0, 2368, 2402), mask texture 6619 on s1, the engine back buffer on s0 / s2 / s3 and
    7 PS MaterialParams (grey weights 0.3 / 0.59 / 0.11). Xbox PS 2368 samples the back buffer 13 times towards the
    screen centre, mixes it with its grey value and a tint (MaterialParams, GlobalParams[7]) and writes alpha =
    MaterialOpacity, i.e. it redraws the whole screen. It is drawn as a full-screen effect (model record list DTP 20134
    of doppelganger_casual, records 12 / 13: material word 24958, colour 0x80ffffff, held until removed).
  * material 24356: Xbox libs (2323, 0, 2324, 2325), mask 6619 on s0, no params: a full-screen colour flash (records
    10 / 11): rgb = 2 x vertex colour, alpha = 2 x vertex alpha x mask x MaterialOpacity.
  * The converter maps both pixel shaders to the PC stand-in 405 (rgb = s0 x InstanceParams.w x InstanceParams.y + s1 x
    InstanceParams.z, alpha = MaterialOpacity) and drops the 7 params of 24958. A full-screen quad gets no
    InstanceParams, so the stand-in draws black with alpha = MaterialOpacity: a black screen where the Xbox shows the
    grey look. Both Xbox vertex shaders (2325 / 2402, identical entries) are base Xbox 350 plus `Color0` passed on in
    their colour slots; the converter gives the PC twin of 350, VS 406, which outputs no colour, and both translated
    pixel shaders read COLOR0.
  * The third look material of these DRMs, 20744 (Xbox 2327), has its own translation in the kit (lib 3100) and is
    not touched here (its empty fade slots are B314_fadeslots' rule 3100).

What the step does (fixed tables below; the step needs no pickle and no work/ data):
  0. A material is done when it points at one of its stand-ins (405, or 3606 = the copy of 405 with filled fade slots
     from tools/fade_slots_fix.py, B314_fadeslots - so the result is the same before or after that step) and at VS 406.
  1. Xbox side: the Xbox original of each DRM (found the way tools/convert_dlc.py finds it; the costume clone
     dlc_doppel_costume_a has none and is checked against doppelganger_casual, ALIAS), its ShaderLibs and the
     material's texture records and MaterialParams.
  2. Pixel shader per GROUP: every PC slot k of the stand-in's 8 slots from Xbox slot k & 1 (odd = fade variant, so no
     empty odd slot) with work/ws/shader4/xenos2sm3.py; constants by name through the stand-in's CTAB (ScreenExtents
     c51, MaterialOpacity c98) plus GlobalParams c140 (docs/ENGINE.md: GlobalParams[7] = PC c147, the exe stage gp7)
     and MaterialParams c100 + j; samplers through the material's texture records (Xbox and PC records must be the same).
     Proof per slot: sm3vm, the PC program == the same Xbox shader translated with the Xbox constant registers (>= 99.9 %
     of 300 pixels, two seeds); f4_lint; the native D3D9 forms (no abs on a constant, no two constant registers in one
     instruction, no sincos dst == src); D3DX9 re-assembly when d3dx9_43.dll / d3dcompiler_47.dll are there.
  3. Vertex shader VS_NEW: VS 406 slot by slot (the layout must rebuild 406 byte for byte), plus `dcl_color vN / dcl_color
     oM / mov oM, vN` in every occupied slot with bit 6 (vertex colour) and in the fog group (the entry that writes
     texcoord5; the Xbox fog group 40 / 168 fetches Color0 too). Every changed entry = the 406 instructions in order + those
     3 lines; D3DX9 when there. Every colour input of the new pixel shaders is written by the new VS.
  4. Libs packed in the base PC layout (new entry hashes: blake2b of SALT + bytecode, not used in the file); ids 3610 /
     3611 (PS) and 3612 (VS), refused when a DRM of the tree holds one of these ids with other bytes (B289 kit: free in
     all 289 DRMs). The md5 of every new lib is fixed below (`out`, VS_OUT; the input VS 406: VS_SRC): a translator or
     input that gives other bytes is refused, not written. The libs are the same bytes in every file, before or after
     B314_fadeslots.
  5. Materials: pass-2 word (+0x30) -> the group's lib, VS word (+0x34) -> 3612, PS MaterialParams := the Xbox
     material's (24958: 0 -> 7 vec4, inserted at the block start; the texture records and everything behind move).
  6. Read-back of every written file: all original sections in order, only the group materials changed, the new libs
     byte-equal, params read back. Re-scan of the written files: 0 materials left.

Usage (from the repository root; read-only except fix / apply):
  python -I tools/look_material_fix.py scan TREE [--report R.json]
        materials still on their stand-in (exit 1 when there is one)
  python -I tools/look_material_fix.py fix TREE OUT_DIR [--report R.json] [--asm DIR]
        translate, prove and write the changed DRMs into OUT_DIR (same relative path); --asm: disassembly per slot
  python -I tools/look_material_fix.py apply TREE [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs. TRUDLC_PACK_FIRST / TRUDLC_EXTRA_XBOX as for tools/convert_dlc.py.
"""
import sys, os, struct, json, hashlib, collections, ctypes, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'work', 'ws', 'shader4'), os.path.join(ROOT, 'work', 'ws', 'xenos')]
import drm_write as DW, drm_reloc as R, shaderlib as SL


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
PASS2, VSW = 0x30, 0x34                 # material words: pass-2 (colour) PS lib, VS lib
# stand-ins: 405 = the converter's, 3606 = the copy of 405 with filled fade slots (tools/fade_slots_fix.py, B314_fadeslots)
GROUPS = (
    dict(mat=24958, xlib=2368, standins=(405, 3606), new=3610, out='9b76e92c7dc94ddb89b6955e0e77f101',
         what='full-screen grey look (records 12 / 13 of the doppelganger model record list)'),
    dict(mat=24356, xlib=2324, standins=(405, 3606), new=3611, out='3ecebb3daf78ff224011981bd512efca',
         what='full-screen colour flash (records 10 / 11)'),
)
VS_OLD, VS_NEW, VS_XBOX = 406, 3612, (2325, 2402)
VS_SRC = 'ae4022dfe466a42ee0f562c78d1e0225'     # md5 of VS 406 (section data) in the kit
VS_OUT = '571efbc9e9c76c455520bbdc10204e8e'     # md5 of the new VS lib 3612
ALIAS = {'dlc_doppel_costume_a.drm': 'doppelganger_casual.drm'}     # clone without an Xbox DRM (tools/doppel_costume_clone.py)
NAME_ALIAS = {'CameraPosition': 'g_CameraPosition', 'TimeVector': 'TimeVectorPS', 'GlobalAmbientColor': 'g_Ambient'}
FIXED_REGS = {'GlobalParams': 140}      # PC c140 + index (docs/ENGINE.md: GlobalParams[7] = c147); not in the stand-in CTAB
SALT = b'TRU-DLC B316_look|'
TOL = dict(rtol=1e-3, atol=1e-4)
N = 300
SKIP = ('dcl', 'def', 'defi', 'defb')
BY_MAT = {g['mat']: g for g in GROUPS}


class Fail(Exception):
    pass


def md5(b): return hashlib.md5(b).hexdigest()


# ------------------------------------------------------------------------------------------------ material records
def internal(s, e):
    return dict(R.parse(s.reloc, e).internal)


def records_all(s, e):
    """texture records -> [(tex id, type, kind byte, sampler register, per_instance)]"""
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


def libs_of(s, e):
    return struct.unpack_from(('>' if e == 'be' else '<') + '4I', s.data, 0x28)


# ------------------------------------------------------------------------------------------------ translation
def xsamp(xblob):
    """Xbox sampler register -> PC register: the same register (the PC records are the Xbox ones, checked per material)"""
    return lambda name, c: c


def pc_ctab(blob):
    return sm3dis.ctab_of(blob[:sm3dis.bytecode_len(blob)]) or []


class Consts:
    """Xbox constant name -> PC register: the stand-in's CTAB (with the PC names of NAME_ALIAS), FIXED_REGS,
    MaterialParams c100 + j. Any other name is refused (no learned table)."""
    def __init__(self, pct):
        self.reg = {n: ri for n, rs, ri, rc in pct if rs == 2}; self.missing = set(); self.used = set()

    def fn(self, name, j, count):
        n2 = NAME_ALIAS.get(name, name)
        if n2 in self.reg: self.used.add((name, self.reg[n2] + j)); return self.reg[n2] + j
        if name in FIXED_REGS: self.used.add((name, FIXED_REGS[name] + j)); return FIXED_REGS[name] + j
        if name == 'MaterialParams': self.used.add((name, 100 + j)); return 100 + j
        self.missing.add(name); return None


def translate(xblob, cfn):
    try: t = xenos2sm3.translate(xblob, cfn, bools=None, samp=xsamp(xblob), opts={})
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


def vm_proof(T, Rx, xblob, K, XP, seed):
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
    tex = sm3vm.det_tex(lambda s: s)
    a, b = run(T, vals, cp, tex), run(Rx, vals, cx, tex)
    ca, cb = a[0].get((sm3asm.RT_COLOROUT, 0)), b[0].get((sm3asm.RT_COLOROUT, 0))
    if ca is None or cb is None: return 0.0 if (ca is None) != (cb is None) else 1.0
    return float((np.isclose(ca, cb, **TOL).all(axis=1) & (a[1] == b[1]) | (a[1] & b[1])).mean())


def native_forms(prog):
    """forms Windows' own D3D9 refuses (docs/DATA_FIXES.md B271): abs on a constant, sincos dst == src, two constant
    registers in one instruction -> list of findings"""
    out = []
    for i in prog.instrs():
        if i.op in SKIP: continue
        srcs = [o for o in i.ops if not o.isdst]
        cr = {(o.rtype, o.num) for o in srcs if o.rtype in (sm3asm.RT_CONST, sm3asm.RT_CONST2)}
        if any(o.rtype in (sm3asm.RT_CONST, sm3asm.RT_CONST2) and o.smod in (11, 12) for o in srcs): out.append('%s: abs on a constant' % i.op)
        if len(cr) > 1: out.append('%s: %d constant registers' % (i.op, len(cr)))
        if i.op == 'sincos' and any(o.rtype == i.ops[0].rtype and o.num == i.ops[0].num for o in srcs): out.append('sincos dst == src')
    return out


def d3dx_check(bc):
    """None when D3DX9 / d3dcompiler are not there (not Windows), else (ok, message): disassemble with d3dcompiler_47
    and assemble the text again with D3DX9 (the shader-model rules of Windows' own Direct3D 9)"""
    if os.name != 'nt': return None
    try:
        dc = ctypes.WinDLL('d3dcompiler_47.dll'); dx = ctypes.WinDLL('d3dx9_43.dll')
    except OSError:
        return None

    def blob_bytes(p):
        vt = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_ptr = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(vt[3])
        get_size = ctypes.WINFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(vt[4])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])
        b = ctypes.string_at(get_ptr(p), get_size(p)); release(p); return b
    blob = ctypes.c_void_p()
    hr = dc.D3DDisassemble(ctypes.c_char_p(bc), ctypes.c_size_t(len(bc)), ctypes.c_uint(0), None, ctypes.byref(blob))
    if hr != 0: return False, 'D3DDisassemble 0x%08x' % (hr & 0xffffffff)
    src = blob_bytes(blob).rstrip(b'\0')
    shader, errs = ctypes.c_void_p(), ctypes.c_void_p()
    hr = dx.D3DXAssembleShader(ctypes.c_char_p(src), ctypes.c_uint(len(src)), None, None, ctypes.c_uint(0),
                               ctypes.byref(shader), ctypes.byref(errs))
    msg = blob_bytes(errs).decode('ascii', 'replace').rstrip('\0').strip() if errs.value else ''
    if shader.value: blob_bytes(shader)
    return hr == 0 and not msg, msg[:200]


def io_regs(prog, rtype):
    """{(usage, index): register} of the dcl lines of one register type"""
    return {(i.usage & 31, (i.usage >> 16) & 15): i.ops[0].num for i in prog.instrs() if i.op == 'dcl' and i.ops[0].rtype == rtype}


# ------------------------------------------------------------------------------------------------ packing
def trim(b):
    return bytes(b[:sm3dis.bytecode_len(b)])


def cube_mask(bc):
    m = 0
    for i in sm3asm.decode(bc).instrs():
        if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_SAMPLER and (i.usage >> 27) & 15 == 3: m |= 1 << i.ops[0].num
    return m


def pc_lib(kind, sb, word0):
    """base PC ShaderLib layout: slot table, entries {word0, size word (16 + bytecode) | dcl_cube mask << 16, hash};
    sb = [None | (hash, bytecode, size word or None)]; identical entries share one offset"""
    n = len(sb); tb = 4 * n; body_ = bytearray(); offs = {}; slots = []
    for s in sb:
        if s is None: slots.append(NONE); continue
        h, bc, sz = bytes(s[0]), bytes(s[1]), s[2]
        if (h, bc) not in offs:
            offs[(h, bc)] = 8 + tb + len(body_)
            body_ += struct.pack('<II', word0, sz if sz is not None else (16 + len(bc)) | (cube_mask(bc) << 16)) + h + bc
        slots.append(offs[(h, bc)])
    out = bytearray(bytes([kind, 0, 0, 0]) + struct.pack('<II', tb, 0) + struct.pack('<%dI' % n, *slots) + bytes(body_))
    struct.pack_into('<I', out, 8, len(out) - 4)
    return bytes(out)


def lib_slots(data):
    """(parsed lib, [None | (hash, bytecode, size word)], word0); refuses a layout pc_lib does not rebuild byte for byte"""
    lib = SL.parse(data, 'le')
    words = {e['junk'] for e in lib['entries'].values()}
    if len(words) != 1: raise Fail('lib with %d different entry words' % len(words))
    word0 = words.pop()
    sb = [None if s == NONE else (lib['entries'][s]['hash'], trim(lib['entries'][s]['blob']), lib['entries'][s]['size'])
          for s in lib['slots']]
    if pc_lib(lib['kind'], sb, word0) != bytes(data): raise Fail('the lib layout does not rebuild byte for byte')
    return lib, sb, word0


def new_hash(bc, taken):
    for salt in range(1000):
        h = hashlib.blake2b(SALT + b'%d|' % salt + bc, digest_size=8).digest()
        if h not in taken: taken.add(h); return h
    raise Fail('no free entry hash')


def grow_params(s, vals):
    """PS MaterialParams := vals; the block grows in place when the Xbox has more vec4 than the PC material (bytes
    inserted at the block end; internal pointers / targets and id references behind it moved; an empty block keeps its
    own pointer +0x5C, the texture records that started there move)"""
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
    elif len(vals) < n:
        raise Fail('material %d: PC has %d params, the Xbox %d' % (s.id, n, len(vals)))
    struct.pack_into('<I', d, 0x58, len(vals))
    for j, v in enumerate(vals): struct.pack_into('<4f', d, dict(R.parse(s.reloc, 'le').internal)[0x5C] + 16 * j, *v)
    s.data = bytes(d)
    got = mparams(s, 'le')
    if [tuple(np.float32(x) for x in g) for g in got] != [tuple(np.float32(x) for x in v) for v in vals]:
        raise Fail('material %d: params read-back' % s.id)
    return info


# ------------------------------------------------------------------------------------------------ builds (once per run)
_PS, _VS = {}, {}


def build_ps(g, XS, standin, log, asm_dir):
    """the group's new PS lib from the Xbox lib and the stand-in (8 slots, slot k <- Xbox slot k & 1), every slot proven"""
    xl = XS[(9, g['xlib'])]
    PL, _, word0 = lib_slots(standin.data)
    if PL['kind'] != 1 or len(PL['slots']) != 8: raise Fail('stand-in %d: kind %d, %d slots' % (standin.id, PL['kind'], len(PL['slots'])))
    occ = next(o for o in PL['slots'] if o != NONE)
    pct = pc_ctab(PL['entries'][occ]['blob'])
    key = (md5(xl.data), word0, tuple(pct))     # what the build reads from the two libs
    if g['new'] in _PS:
        if _PS[g['new']][0] != key: raise Fail('lib %d: other Xbox lib / stand-in CTAB than in the first file' % g['new'])
        return _PS[g['new']][1]
    XLb = SL.parse(xl.data, 'be')
    if len(XLb['slots']) != 2 or NONE in XLb['slots']: raise Fail('Xbox lib %d slots %s' % (g['xlib'], XLb['slots']))
    K = Consts(pct)
    XP = mparams(XS[(10, g['mat'])], 'be')
    taken = set()                               # fresh salt per lib: the same bytes before / after B314 (3606 has more hashes)
    sb, res = [], {}
    for k in range(8):
        xs = k & 1
        if xs not in res:
            xblob = XLb['entries'][XLb['slots'][xs]]['blob']
            T = translate(xblob, K.fn)
            if K.missing: raise Fail('Xbox %d slot %d: constants without a PC register: %s' % (g['xlib'], xs, sorted(K.missing)))
            regs = xbox_regs(xblob)
            Rx = translate(xblob, lambda n, j, c: regs[n] + j if n in regs else None)
            bc = sm3asm.encode(T)
            errs = f4_lint.lint(bc, True)
            if errs: raise Fail('Xbox %d slot %d: f4_lint %s' % (g['xlib'], xs, errs[:3]))
            nf = native_forms(sm3asm.decode(bc))
            if nf: raise Fail('Xbox %d slot %d: native D3D9 forms %s' % (g['xlib'], xs, nf[:3]))
            m = min(vm_proof(T, Rx, xblob, K, XP, 5 + xs), vm_proof(T, Rx, xblob, K, XP, 105 + xs))
            if m < 0.999: raise Fail('Xbox %d slot %d: PC != Xbox %.3f' % (g['xlib'], xs, m))
            dx = d3dx_check(bc)
            if dx is not None and not dx[0]: raise Fail('Xbox %d slot %d: D3DX9 rejects it: %s' % (g['xlib'], xs, dx[1]))
            res[xs] = (new_hash(bc, taken), bc)
            log.append('  PS %d slot k & 1 = %d <- Xbox %d slot %d: %d instructions, PC == Xbox %.3f, f4_lint ok, native forms ok, '
                       'D3DX9 %s' % (g['new'], xs, g['xlib'], xs, len(body(T)), m, 'not here' if dx is None else 'ok'))
            if asm_dir:
                os.makedirs(asm_dir, exist_ok=True)
                open(os.path.join(asm_dir, '%d_x%d.asm' % (g['new'], xs)), 'w').write(sm3asm.format_program(T))
        sb.append((res[xs][0], res[xs][1], None))
    for xs, (_, bc) in sorted(res.items()):
        p = sm3asm.decode(bc)
        defs = {i.ops[0].num for i in p.instrs() if i.op == 'def'}
        read = sorted({o.num for i in body(p) for o in i.ops if not o.isdst and o.rtype == sm3asm.RT_CONST} - defs)
        names = sorted({n for n, r in K.used if r in read})
        log.append('  PS %d slot k & 1 = %d reads %s' % (g['new'], xs, ' '.join('c%d' % r for r in read) + ' (%s)' % ', '.join(names)
                                                                     if read else 'no constant'))
    data = pc_lib(1, sb, word0)
    h = md5(data)
    log.append('  PS lib %d (Xbox %d, stand-in %d): 8 slots, %d bytes, md5 %s' % (g['new'], g['xlib'], standin.id, len(data), h))
    if h != g['out']: raise Fail('lib %d md5 %s, expected %s (GROUPS out)' % (g['new'], h, g['out']))
    _PS[g['new']] = (key, data)
    return data


def add_colour(bc):
    """vs_3_0 entry + vertex colour pass-through: dcl_color vN / dcl_color oM after the last dcl, mov oM, vN at the end"""
    p = sm3asm.decode(bc)
    lines = sm3asm.format_program(p, comments=False).splitlines()
    dcl = [l.split() for l in lines if l.strip().startswith('dcl_')]
    if any(d[0] == 'dcl_color' for d in dcl): raise Fail('VS entry already has a colour')
    vin = [int(d[1][1:].split('.')[0]) for d in dcl if d[1].startswith('v')]
    vout = [int(d[1][1:].split('.')[0]) for d in dcl if d[1].startswith('o')]
    vn, on = max(vin) + 1, max(vout) + 1
    last = max(i for i, l in enumerate(lines) if l.strip().startswith('dcl'))
    out = lines[:last + 1] + ['    dcl_color v%d' % vn, '    dcl_color o%d' % on] + lines[last + 1:] + ['    mov o%d, v%d' % (on, vn)]
    nb = sm3asm.encode(sm3asm.parse_text('\n'.join(out)))
    a = [sm3asm.fmt_instr(i, 'vs') for i in body(p)]
    b = [sm3asm.fmt_instr(i, 'vs') for i in body(sm3asm.decode(nb))]
    if b != a + ['mov o%d, v%d' % (on, vn)]: raise Fail('VS colour entry is not the old instructions + mov')
    return nb


def build_vs(src, log):
    """VS_NEW from VS 406: colour pass-through in the bit-6 slots and the fog group"""
    if _VS:
        if _VS['src'] != md5(src.data): raise Fail('VS %d: other bytes than in the first file' % VS_OLD)
        return _VS['data']
    if md5(src.data) != VS_SRC: raise Fail('VS %d md5 %s, expected %s' % (VS_OLD, md5(src.data), VS_SRC))
    lib, sb, word0 = lib_slots(src.data)
    if lib['kind'] != 0 or len(sb) != 256: raise Fail('VS %d: kind %d, %d slots' % (VS_OLD, lib['kind'], len(sb)))
    taken = {bytes(e['hash']) for e in lib['entries'].values()}
    new, colour = {}, []
    for k, s in enumerate(sb):
        if s is None: continue
        prog = sm3asm.decode(s[1])
        fog = (5, 5) in io_regs(prog, sm3asm.RT_TEXOUT)
        if not (k & 0x40 or fog): continue
        if s[1] not in new:
            nb = add_colour(s[1])
            dx = d3dx_check(nb)
            if dx is not None and not dx[0]: raise Fail('VS slot %d: D3DX9 rejects it: %s' % (k, dx[1]))
            new[s[1]] = (new_hash(nb, taken), nb, None)
        sb[k] = new[s[1]]; colour.append(k)
    data = pc_lib(0, sb, word0)
    log.append('  VS lib %d = VS %d (md5 %s) + vertex colour in slots %s (%d new entries = the old instructions + 3, D3DX9 %s), '
               '%d bytes, md5 %s' % (VS_NEW, VS_OLD, md5(src.data), colour, len(new),
                                     'not here' if d3dx_check(b'') is None else 'ok', len(data), md5(data)))
    if md5(data) != VS_OUT: raise Fail('VS lib %d md5 %s, expected %s' % (VS_NEW, md5(data), VS_OUT))
    _VS.update(src=md5(src.data), data=data)
    return data


# ------------------------------------------------------------------------------------------------ tree
def drms(tree):
    out = []
    for r, _, fs in os.walk(tree):
        out += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith('.drm')]
    return sorted(out)


def tree_libs(tree):
    """the DRMs of the tree that hold one of the new lib ids with OTHER bytes than this step's -> {id: {relative path}}
    (read once, before writing; a file already done by this step holds the same bytes and does not count)"""
    ids = collections.defaultdict(set); want = {g['new']: g['out'] for g in GROUPS}; want[VS_NEW] = VS_OUT
    for p in drms(tree):
        for s in DW.read(open(p, 'rb').read(), 'le').sections:
            if s.type == 9 and s.id in want and md5(s.data) != want[s.id]: ids[s.id].add(os.path.relpath(p, tree))
    return ids


def xbox_original(name):
    import convert_dlc as CD
    src = ALIAS.get(name.lower(), name)
    raw, pk = CD.raw_dlc(src)
    if raw is None: raise Fail('Xbox original %s not found (TRUDLC_PACK_FIRST / TRUDLC_EXTRA_XBOX)' % src)
    return raw, src


def by_key(D):
    out = {}
    for s in D.sections: out.setdefault((s.type, s.id), s)
    return out


def state(PS, g):
    """'todo' (on a stand-in and VS 406), 'done' (on the new libs), None (material not in the file) or a refusal text"""
    s = PS.get((10, g['mat']))
    if s is None: return None
    libs = libs_of(s, 'le')
    if libs[2] in g['standins'] and libs[3] == VS_OLD: return 'todo'
    if libs[2] == g['new'] and libs[3] == VS_NEW: return 'done'
    return 'other libs %s (left alone)' % (libs,)


def apply_file(raw, D, XS, todo, log, asm_dir):
    PS = by_key(D)
    added, changed = {}, {}
    if (9, VS_OLD) not in PS: raise Fail('VS %d not in the file' % VS_OLD)
    there = [i for i in [g['new'] for g in GROUPS] + [VS_NEW] if (9, i) in PS]
    if there: raise Fail('lib ids %s already in the file' % there)
    have = set()                               # entry hashes of the file: a new entry must not reuse one
    for s in D.sections:
        if s.type == 9: have |= {bytes(e['hash']) for e in SL.parse(s.data, 'le')['entries'].values()}
    for g in todo:
        s, x = PS[(10, g['mat'])], XS.get((10, g['mat']))
        if x is None: raise Fail('Xbox material %d missing' % g['mat'])
        xlibs = libs_of(x, 'be')
        if xlibs[2] != g['xlib'] or xlibs[3] not in VS_XBOX: raise Fail('Xbox material %d libs %s' % (g['mat'], xlibs))
        pr = [r[:4] for r in records_all(s, 'le')]; xr = [r[:4] for r in records_all(x, 'be')]
        if pr != xr: raise Fail('material %d: PC records %s differ from the Xbox %s' % (g['mat'], pr, xr))
        refs = set(R.parse(s.reloc, 'le').idref)
        if not {(9, PASS2), (9, VSW)} <= refs: raise Fail('material %d: +0x30 / +0x34 are not ShaderLib references' % g['mat'])
        standin = PS[(9, libs_of(s, 'le')[2])]
        data = build_ps(g, XS, standin, log, asm_dir)
        if g['new'] not in added:
            D.sections.insert(D.sections.index(standin) + 1, DW.Section(9, g['new'], data, b'', flags=standin.flags,
                                                                       ver=standin.ver, spec=standin.spec, pad=standin.pad))
            added[g['new']] = data
    vs = PS[(9, VS_OLD)]
    vdata = build_vs(vs, log)
    D.sections.insert(D.sections.index(vs) + 1, DW.Section(9, VS_NEW, vdata, b'', flags=vs.flags, ver=vs.ver, spec=vs.spec, pad=vs.pad))
    added[VS_NEW] = vdata
    old_vs = {bytes(e['hash']) for e in SL.parse(vs.data, 'le')['entries'].values()}
    for nid, data in added.items():
        clash = {bytes(e['hash']) for e in SL.parse(data, 'le')['entries'].values()} - old_vs & have
        if clash: raise Fail('lib %d: entry hashes already in the file %s' % (nid, sorted(h.hex() for h in clash)))
    for g in todo:
        s = PS[(10, g['mat'])]; old = libs_of(s, 'le')
        d = bytearray(s.data); struct.pack_into('<I', d, PASS2, g['new']); struct.pack_into('<I', d, VSW, VS_NEW); s.data = bytes(d)
        XP = mparams(XS[(10, g['mat'])], 'be')
        changed[g['mat']] = 'libs %s -> %s, params = Xbox %d vec4 (%s)' % (old, libs_of(s, 'le'), len(XP), grow_params(s, XP))
    # every colour / texcoord input of the new pixel shaders is written by the new VS (some slot)
    outs = set()
    vl = SL.parse(vdata, 'le')
    for o in set(vl['slots']) - {NONE}: outs |= set(io_regs(sm3asm.decode(trim(vl['entries'][o]['blob'])), sm3asm.RT_TEXOUT))
    for g in todo:
        pl = SL.parse(added[g['new']], 'le')
        for o in set(pl['slots']) - {NONE}:
            need = {u for u in io_regs(sm3asm.decode(trim(pl['entries'][o]['blob'])), sm3asm.RT_INPUT) if u[0] in (5, 10)}
            if need - outs: raise Fail('PS %d reads %s, VS %d never writes them' % (g['new'], sorted(need - outs), VS_NEW))
    o = D.write('le')
    if raw[:4] in (b'CDRM', b'MRDC'): o = DW.cdrm_encode(o, 'le')
    A = DW.read(raw, 'le').sections; B = DW.read(o, 'le').sections
    rest = [s for s in B if not (s.type == 9 and s.id in added)]
    if len(rest) != len(A): raise Fail('read-back: section count')
    diff = {(a.type, a.id) for a, b in zip(A, rest) if (a.type, a.id, a.data, a.reloc) != (b.type, b.id, b.data, b.reloc)}
    if diff != {(10, m) for m in changed}: raise Fail('read-back: sections changed %s' % sorted(diff))
    for nid, data in added.items():
        if [x.data for x in B if x.type == 9 and x.id == nid] != [data]: raise Fail('read-back: lib %d' % nid)
    for m in sorted(changed): log.append('  material %d: %s' % (m, changed[m]))
    log.append('  read-back: %d original sections in order, %d materials changed, new libs %s' % (len(A), len(changed), sorted(added)))
    return o


def run_tree(tree, write, report, out_dir=None, asm_dir=None):
    st = collections.Counter(); log = []; written = []; refused = []; ids = None
    for p in drms(tree):
        raw = open(p, 'rb').read(); D = DW.read(raw, 'le'); PS = by_key(D)
        rel = os.path.relpath(p, tree)
        todo = []
        for g in GROUPS:
            s = state(PS, g)
            if s is None: continue
            st['material %d: %s' % (g['mat'], s)] += 1
            print('%s material %d (%s): %s' % (rel, g['mat'], g['what'], s))
            if s == 'todo': todo.append(g)
        if not todo or not write: continue
        try:
            XR, src = xbox_original(os.path.basename(p))
            XS = by_key(DW.read(XR, 'be'))
            log.append('%s: Xbox original %s md5 %s' % (rel, src, md5(XR)[:8]))
            if ids is None: ids = tree_libs(tree)
            used = {i: sorted(f) for i, f in ids.items() if f}
            if used: raise Fail('lib ids already used in the tree: %s' % used)
            o = apply_file(raw, D, XS, todo, log, asm_dir)
        except Fail as ex:
            refused.append('%s: %s' % (rel, ex)); print('REFUSED %s: %s' % (rel, ex)); continue
        dst = os.path.join(out_dir, rel) if out_dir else p
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(o)
        written.append((rel, dst)); st['materials changed'] += len(todo)
        log.append('%s: written, md5 %s (before %s)' % (rel, md5(o), md5(raw)))
    for l in log: print(l)
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    if report:
        json.dump(dict(tree=os.path.basename(os.path.abspath(tree)), write=write, stats=dict(st), log=log, refused=refused),
                  open(report, 'w'), indent=1)
    return st, refused, written


def rescan(written):
    left = 0
    for rel, dst in written:
        PS = by_key(DW.read(open(dst, 'rb').read(), 'le'))
        left += sum(1 for g in GROUPS if state(PS, g) == 'todo')
    print('re-scan: %d file(s), %d material(s) left' % (len(written), left))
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
        print('%s: %d file(s) written, %d material(s) changed, %d refused, re-scan %d left'
              % (argv[0], len(written), st.get('materials changed', 0), len(refused), left))
        return 1 if refused or left else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
