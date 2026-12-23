"""Shaders of the motion-blur parity extra (extras/motionblur): our own D3D9 SM3 assembly for the Xbox per-object motion
blur (pass 0x10), assembled with work/ws/shader4/sm3asm.py and proven offline with sm3vm.

Not a translation: the programs below are written from the algorithm (docs/ENGINE.md "Per-object motion blur"); the
Xbox shaders only serve as the oracle the proof compares against.

Xbox algorithm (offline, proven equal to the Xbox shaders on random inputs, see `proof --xbox`):
  VS (Xbox 0x82742858 rigid; 0x82742bb0 skinned uses the same tail on blended bones):
      p = world position now, q = world position one frame ago, n = world normal
      cur = ViewProject(p), prev = PrevViewProject(q), full = cur + s * (prev - cur), s = MotionBlurStrength
      oPos = dot(n, p - q) > 0 ? cur : full        (leading side stays, trailing side is pulled back)
      oT0  = (cur.xy / cur.w - full.xy / full.w, cur.z, cur.w)
  PS (Xbox 0x82743a9c): P = pixel position, v = oT0.xy * VelocityScale / 16 (VelocityScale = (W/2, -H/2))
      out = sum_k a_k (16-k)/16 C(P + k v) / sum_k a_k (16-k)/16, k = 0..15, samples at (pos + 0.5) / size,
      a_0 = 1, a_k = W(D(P + k v)) > oT0.w - 100, W(d) = 1 / max(d * DepthToW.x + DepthToW.y, 1e-6)

PC programs:
  ps_mb_packed / ps_mb_raw: depth texture = the PC engine DepthBuffer (RGBA8, d = dot(tex.wxy, DepthFactors.xyz)) or a
      raw depth in .x (e.g. INTZ). Constants c0 (1/W, 1/H), c1 (W/32, -H/32), c2 DepthToW, c3 DepthFactors; s0 colour
      copy, s1 depth; input texcoord0 (the VS oT0) and vPos.
  vs_mb_w4 / vs_mb_w1: PC skinned vertex (dcl as the engine's own model VS: position, normal, blendweight (w4 only),
      blendindices). Constants c0-c3 ViewProject rows, c4-c7 PrevViewProject rows, c8 = (strength, v of the previous
      palette in s0, normal scale, normal offset), current palette from c85 as the engine uploads it (4 registers per
      bone: 3 rows of the bone's world matrix, 1 not used here; at most 42 bones). The previous palette does not fit
      next to it (42 x 6 + 11 registers > 256), so it is read from a vertex texture: s0 = A32B32G32R32F, 256 wide, one
      row per batch, 4 texels per bone in the same layout (the Xbox VS fetches its palette too).
  vs_mb_rigid: PC rigid vertex (position, normal), the Xbox rigid VS with the matrices the PC engine already has, all in
      the engine's memory layout (row vectors, register i = matrix row i): c0-c3 WorldViewProject (World x ViewProject,
      as the engine uploads to its own VS c0), c4-c7 the same product one frame ago, c8 as above, c11-c14 World, c15-c18
      World one frame ago. cur = pos x WVP is computed in the same order as the engine VS.
      The normal only decides the sign of the lead test: n = v1.xyz * c8.z + c8.w (SHORT4: 1 / 32512, 0; D3DCOLOR and
      UBYTE4N: 2, -1), which equals the engine's own decode up to the low byte of a SHORT4.
  ps_mb_show: the motion itself as a colour (|x| red, |y| green, blue where the pass draws), to see where the pass acts.
  vs_mb_copy / ps_mb_copy: full-screen copy of the INTZ depth (s0, .x) into an R32F target, c0 = (1/W, 1/H).

Usage (from the repository root):
  python -I tools/motion_blur_shaders.py proof [--xbox IMAGE]   model proofs + mutation check (+ Xbox oracle with the
                                                                Xbox exe image, the decrypted PE of default.xex, e.g.
                                                                tru_patched.bin)
  python -I tools/motion_blur_shaders.py header OUT.h           proofs, then the C header with the bytecode
  python -I tools/motion_blur_shaders.py check-header H         proofs, then H must equal the generated header
Exit 0 = every proof holds (and the mutated shaders all fail it).
"""
import sys, os, re, struct, importlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path[:0] = [os.path.join(ROOT, 'work', 'ws', 'shader4'), os.path.join(ROOT, 'work', 'ws', 'xenos')]


def _require(name, needed_by):
    """import a shader helper of work/ws/shader4 or work/ws/xenos with a clear message when it is missing"""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name != name: raise
        sys.exit('motion_blur_shaders: %s.py (work/ws/shader4 or work/ws/xenos) is needed for %s' % (name, needed_by))


sm3asm = _require('sm3asm', 'assembling the shaders')
sm3vm = _require('sm3vm', 'the proofs')
F = np.float32
MAX_BONES = 42
PAL = 85                                 # first palette register of the VS (the engine's own, 4 per bone)
PAL_W, PAL_H = 256, 128                  # previous palettes: texels per row, batches
NS = 1 / 32512.0                         # normal scale of a SHORT4 normal (127 x 256 = 1)
XBOX_PS, XBOX_VS = 0x82743a9c, 0x82742858  # Xbox TU image VAs (CTAB-checked below)


# ------------------------------------------------------------------------------------------------------------ PS
def ps_asm(depth):
    """16 colour taps, 15 depth-tested taps; depth = 'packed' (PC DepthBuffer RGBA8) or 'raw' (.x)"""
    L = ['ps_3_0',
         'def c4, 100, 0.000001, 0.5, 1',
         'def c5, 0.9375, 0.875, 0.8125, 0.75',
         'def c6, 0.6875, 0.625, 0.5625, 0.5',
         'def c7, 0.4375, 0.375, 0.3125, 0.25',
         'def c8, 0.1875, 0.125, 0.0625, 0',
         'def c9, 0, 1, 0, 0',
         'dcl_texcoord v0',
         'dcl_position vPos.xy',
         'dcl_2d s0',
         'dcl_2d s1',
         'mul r0.xy, v0.xy, c1.xy',             # r0.xy = step in pixels
         'add r0.zw, vPos.xyxy, c4.z',          # r0.zw = P + 0.5
         'add r1.x, v0.w, -c4.x',               # r1.x = threshold T = w - 100
         'mul r2.xy, r0.zw, c0.xy',
         'texld r6, r2, s0',                    # r6 = colour sum (centre weight 1)
         'mov r7.x, c4.w']                      # r7.x = weight sum
    W = ['c5.x', 'c5.y', 'c5.z', 'c5.w', 'c6.x', 'c6.y', 'c6.z', 'c6.w', 'c7.x', 'c7.y', 'c7.z', 'c7.w', 'c8.x', 'c8.y', 'c8.z']
    for k in range(1, 16):
        L += ['mad r2.xy, r0.xy, c%d.%s, r0.zw' % (10 + (k - 1) // 4, 'xyzw'[(k - 1) % 4]),   # P + k step + 0.5
              'mul r2.xy, r2.xy, c0.xy',
              'texld r3, r2, s0',
              'texld r4, r2, s1']
        if depth == 'packed': L.append('dp3 r4.x, r4.wxyy, c3')
        L += ['mad r4.x, r4.x, c2.x, c2.y',       # 1/W
              'max r4.x, r4.x, c4.y',
              'rcp r4.x, r4.x',                   # W of the tap
              'add r4.x, r1.x, -r4.x',            # T - W (< 0 = accepted)
              'cmp r4.x, r4.x, c9.x, c9.y',        # accepted -> 1, else 0
              'mul r4.x, r4.x, %s' % W[k - 1],     # weight (16-k)/16
              'mad r6, r3, r4.x, r6',
              'add r7.x, r7.x, r4.x']
    L[1:1] = ['def c10, 1, 2, 3, 4', 'def c11, 5, 6, 7, 8', 'def c12, 9, 10, 11, 12', 'def c13, 13, 14, 15, 0']
    L += ['rcp r7.x, r7.x', 'mul oC0, r6, r7.x']
    return '\n'.join(L) + '\n'


def ps_model(v0, vpos, consts, tex):
    """numpy model of the Xbox PS algorithm (float64)"""
    inv, vs, dtw, df = [np.asarray(consts[i], float) for i in range(4)]
    depth_packed = consts.get('packed', True)
    P = vpos[:, :2].astype(float); step = v0[:, :2] * vs[:2]
    acc = np.zeros((len(v0), 4)); ws = np.zeros(len(v0))
    for k in range(16):
        uv = (P + k * step + 0.5) * inv[:2]
        c = tex(0, uv); w = (16 - k) / 16.0
        if k:
            t = tex(1, uv)
            d = (t[:, 3] * df[0] + t[:, 0] * df[1] + t[:, 1] * df[2]) if depth_packed else t[:, 0]
            Wk = 1.0 / np.maximum(d * dtw[0] + dtw[1], 1e-6)
            w = np.where(Wk > v0[:, 3] - 100.0, w, 0.0)
        acc += np.asarray(w).reshape(-1, 1) * c if np.ndim(w) else w * c; ws += w
    return acc / ws[:, None]


# ------------------------------------------------------------------------------------------------------------ VS
def tail_asm():
    """r2 = cur, r3 = prev, r1.x = lead -> oPos, oT0 (the tail of both Xbox VS)"""
    return ['add r3, r3, -r2', 'mad r3, r3, c8.x, r2',                                # full
            'slt r1.y, -r1.x, r1.x', 'add r1.z, -r1.y, c9.w',                        # lead > 0 (no cmp in vs_3_0)
            'mul r7, r3, r1.z', 'mad o0, r2, r1.y, r7',                                 # lead ? cur : full, exact
            'rcp r4.x, r2.w', 'rcp r4.y, r3.w', 'mul r5.xy, r2.xy, r4.x', 'mul r6.xy, r3.xy, r4.y',
            'add o1.xy, r5.xy, -r6.xy', 'mov o1.zw, r2']


def vs_asm(weights):
    """weights = 4 (blendweight + blendindices) or 1 (blendindices only, weight 1)"""
    L = ['vs_3_0', 'def c9, 255, 0.5, 4, 1',
         'def c10, %.10g, %.10g, %.10g, %.10g' % (1 / PAL_W, 0.5 / PAL_W, 1.5 / PAL_W, 2.5 / PAL_W), 'def c11, 0, 0, 0, 0',
         'dcl_position v0', 'dcl_normal v1']
    if weights == 4: L += ['dcl_blendweight v2']
    L += ['dcl_blendindices v3', 'dcl_2d s0', 'dcl_position o0', 'dcl_texcoord o1',
          'mad r0.xyz, v1, c8.z, c8.w',                                             # r0.xyz = normal (object space)
          'mad r1, v3, c9.x, c9.y', 'frc r2, r1', 'add r1, r1, -r2', 'mul r1, r1, c9.z', 'mova a0, r1',
          'mul r12, r1, c10.x',                                                       # r12 = first texel of each bone / width
          'mov r13, c11.x', 'mov r13.y, c8.y',
          'mov r11.xyz, v0', 'mov r11.w, c9.w']                                      # r11 = (pos, 1)
    comps = 'yxzw' if weights == 4 else 'x'       # the engine's own order: the position must round to the same depth
    for row in range(3):                                                             # r2..r4 current rows, r5..r7 previous rows
        for dst, prev in (('r%d' % (2 + row), False), ('r%d' % (5 + row), True)):
            for j, c in enumerate(comps):
                src = 'c[a0.%s + %d]' % (c, PAL + row)
                if prev:
                    L += ['add r13.x, r12.%s, c10.%s' % (c, 'yzw'[row]), 'texldl r14, r13, s0']; src = 'r14'
                if weights == 1: L.append('mov %s, %s' % (dst, src))
                elif j == 0: L.append('mul %s, v2.%s, %s' % (dst, c, src))
                else: L.append('mad %s, %s, v2.%s, %s' % (dst, src, c, dst))
    L += ['dp4 r8.x, r2, r11', 'dp4 r8.y, r3, r11', 'dp4 r8.z, r4, r11',          # p (world now)
          'dp4 r9.x, r5, r11', 'dp4 r9.y, r6, r11', 'dp4 r9.z, r7, r11',          # q (world one frame ago)
          'dp3 r10.x, r2, r0', 'dp3 r10.y, r3, r0', 'dp3 r10.z, r4, r0',          # n (world)
          'add r1.xyz, r8, -r9', 'dp3 r1.x, r10, r1',                              # lead = dot(n, p - q)
          'mul r2, r8.y, c1', 'mad r2, r8.x, c0, r2', 'mad r2, r8.z, c2, r2', 'add r2, r2, c3',      # cur
          'mul r3, r9.y, c5', 'mad r3, r9.x, c4, r3', 'mad r3, r9.z, c6, r3', 'add r3, r3, c7']      # prev
    return '\n'.join(L + tail_asm()) + '\n'


def scene_asm():
    """test only (mb_engine_test): a skinned object drawn as the engine's model VS computes its position (same operations in
    the same order; matrices c12-c15 and c85), with stripes along object x; writes the depth the blur pass is tested against"""
    L = ['vs_3_0', 'def c0, 255, 0.5, 4, 0', 'def c1, 1, 0, 0, 0', 'dcl_position v0', 'dcl_blendweight v4', 'dcl_blendindices v5',
         'dcl_position o0', 'dcl_texcoord o1', 'mad r1, v5, c0.x, c0.y', 'frc r2, r1', 'add r1, r1, -r2', 'mul r1, r1, c0.z', 'mova a0, r1']
    for r in range(3):
        d = 'r%d' % (1 + r)
        L += ['mul %s, v4.y, c[a0.y + %d]' % (d, PAL + r)] + ['mad %s, c[a0.%s + %d], v4.%s, %s' % (d, c, PAL + r, c, d) for c in 'xzw']
    L += ['mov r0.xyz, v0', 'mov r0.w, c1.x', 'dp4 r2.y, r2, r0', 'mul r4, r2.y, c13', 'dp4 r2.x, r1, r0', 'dp4 r2.z, r3, r0',
          'mad r0, r2.x, c12, r4', 'mad r0, r2.z, c14, r0', 'add o0, r0, c15', 'mov o1, v0.xyzz']
    ps = ('ps_3_0\ndef c0, 1.5, -0.5, 0, 1\ndef c1, 0.75, 0.19, 0.12, 1\ndcl_texcoord v0\n'
          'mul r0.x, v0.x, c0.x\nfrc r0.x, r0.x\nadd r0.x, r0.x, c0.y\nmov r1, c1\ncmp r0, r0.x, c0.w, r1\nmov oC0, r0\n')
    return '\n'.join(L) + '\n', ps


def normal(nrm_raw, consts): return nrm_raw[:, :3] * consts[8][2] + consts[8][3]


def vs_model(pos, nrm_raw, bw, bi, consts, prev):
    """numpy model of the Xbox VS on PC inputs: bones blended from the palettes (consts: current rows, prev[bone, row]: previous)"""
    n = normal(nrm_raw, consts)
    idx = np.floor(bi * 255 + 0.5).astype(int)
    VP = np.array([consts[i] for i in range(4)], float); PVP = np.array([consts[4 + i] for i in range(4)], float)
    s = consts[8][0]
    N = len(pos); rows = np.zeros((N, 6, 4))
    for j in range(4):
        for r in range(3):
            rows[:, r] += bw[:, j:j + 1] * np.array([consts[PAL + 4 * idx[i, j] + r] for i in range(N)])
            rows[:, 3 + r] += bw[:, j:j + 1] * prev[idx[:, j], r]
    P4 = np.concatenate([pos[:, :3], np.ones((N, 1))], 1)
    p = np.stack([(rows[:, r] * P4).sum(1) for r in range(3)], 1); q = np.stack([(rows[:, 3 + r] * P4).sum(1) for r in range(3)], 1)
    nw = np.stack([(rows[:, r, :3] * n).sum(1) for r in range(3)], 1)
    cur = p @ VP[:3] + VP[3]; prev = q @ PVP[:3] + PVP[3]; full = cur + s * (prev - cur)
    lead = (nw * (p - q)).sum(1) > 0
    o0 = np.where(lead[:, None], cur, full)
    o1 = np.concatenate([cur[:, :2] / cur[:, 3:] - full[:, :2] / full[:, 3:], cur[:, 2:]], 1)
    return o0, o1


def vs_rigid_asm():
    """the Xbox rigid VS on the PC engine's own matrices (row vectors, register i = row i, mad chains as the engine)"""
    def xform(dst, src, base, comps='xyz'):         # dst = src.x * c[base] + src.y * c[base+1] + src.z * c[base+2] (+ c[base+3])
        m = '' if comps == 'xyzw' else '.' + comps
        return ['mul %s%s, %s.y, c%d' % (dst, m, src, base + 1), 'mad %s%s, %s.x, c%d, %s' % (dst, m, src, base, dst),
                'mad %s%s, %s.z, c%d, %s' % (dst, m, src, base + 2, dst)]
    L = ['vs_3_0',
         'def c9, 0, 0, 0, 1',
         'dcl_position v0', 'dcl_normal v1', 'dcl_position o0', 'dcl_texcoord o1',
         'mad r0.xyz, v1, c8.z, c8.w']                               # r0.xyz = normal (object space)
    L += xform('r8', 'v0', 11) + ['add r8.xyz, r8, c14']             # p = world position now
    L += xform('r9', 'v0', 15) + ['add r9.xyz, r9, c18']             # q = world position one frame ago
    L += xform('r10', 'r0', 11)                                      # n = world normal
    L += ['add r1.xyz, r8, -r9', 'dp3 r1.x, r10, r1']                # lead = dot(n, p - q)
    L += xform('r2', 'v0', 0, 'xyzw') + ['add r2, r2, c3']           # cur = pos x WVP
    L += xform('r3', 'v0', 4, 'xyzw') + ['add r3, r3, c7']           # prev = pos x WVP one frame ago
    L += tail_asm()
    return '\n'.join(L) + '\n'


def vs_rigid_model(pos, nrm_raw, consts):
    """numpy model of the Xbox rigid VS written with the PC matrices: p = pos World, q = pos PrevWorld, cur = pos WVP"""
    n = normal(nrm_raw, consts)
    M = lambda b: np.array([consts[b + i] for i in range(4)], float)
    P4 = np.concatenate([pos[:, :3], np.ones((len(pos), 1))], 1)
    W, PW, WVP, PWVP, s = M(11), M(15), M(0), M(4), consts[8][0]
    p, q, nw = (P4 @ W)[:, :3], (P4 @ PW)[:, :3], n @ W[:3, :3]
    cur, prev = P4 @ WVP, P4 @ PWVP
    full = cur + s * (prev - cur)
    lead = (nw * (p - q)).sum(1) > 0
    o0 = np.where(lead[:, None], cur, full)
    o1 = np.concatenate([cur[:, :2] / cur[:, 3:] - full[:, :2] / full[:, 3:], cur[:, 2:]], 1)
    return o0, o1


def copy_asm():
    """full-screen copy of the INTZ depth (.x) into an R32F target: VS passes clip-space corners, PS fetches pixel centres"""
    vs = 'vs_3_0\ndcl_position v0\ndcl_position o0\nmov o0, v0\n'
    ps = ('ps_3_0\ndef c1, 0.5, 0, 0, 1\ndcl_position vPos.xy\ndcl_2d s0\n'
          'add r0.xy, vPos.xy, c1.x\nmul r0.xy, r0.xy, c0.xy\ntexld r1, r0, s0\nmov oC0, r1.xxxx\n')
    return vs, ps


def show_asm():
    """the motion as a colour: |oT0.xy| x 16 in red / green (1/16 of the clip range = full), blue 0.25 wherever the pass draws"""
    return ('ps_3_0\ndef c0, 16, 0.25, 1, 0\ndcl_texcoord v0\n'
            'abs r0.xy, v0\nmul r0.xy, r0.xy, c0.x\nmov r0.z, c0.y\nmov r0.w, c0.z\nmov oC0, r0\n')


# ------------------------------------------------------------------------------------------------------------ helpers
def assemble(text):
    return sm3asm.assemble(text)


def run_vm(text, N, inputs, consts, tex=None):
    prog = sm3asm.parse_text(text)
    st = {}
    for i in prog.instrs():
        if i.op == 'dcl' and i.ops[0].rtype == sm3asm.RT_INPUT:
            key = (i.usage & 31, (i.usage >> 16) & 15)
            if key in inputs: st[(sm3asm.RT_INPUT, i.ops[0].num)] = np.asarray(inputs[key], F)
    if 'vPos' in inputs: st[(sm3asm.RT_MISC, 0)] = np.asarray(inputs['vPos'], F)
    vm = sm3vm.VM(prog, N, st, {r: np.asarray(v, F) for r, v in consts.items()}, tex or (lambda *a: np.zeros((N, 4), F)), {})
    vm.exec()
    return vm.reg


def lint_native(text):
    """D3D9 forms Windows' own runtime refuses (docs B271) and the 1-constant-register rule"""
    errs = []
    for k, l in enumerate(text.split('\n')):
        if not l or l[0] in 'dvp' and (l.startswith('def') or l.startswith('dcl') or l.startswith('ps_') or l.startswith('vs_')): continue
        cs = set(re.findall(r'(?<![\w\[])c(\d+)', l))
        if len(cs) > 1: errs.append('line %d: two constant registers: %s' % (k, l))
        if re.search(r'-?\|c\d+|c\d+[.\w]*_abs', l): errs.append('line %d: abs on a constant: %s' % (k, l))
        if text.startswith('vs_') and re.match(r'\s*cmp\b', l): errs.append('line %d: cmp is ps only (vs_3_0 has no cmp): %s' % (k, l))
    return errs


USAGE = {'position': 0, 'blendweight': 1, 'blendindices': 2, 'normal': 3, 'texcoord': 5}


def smooth_tex(N):
    def f(smp, uv, mode='t'):
        u, v = uv[:, 0], uv[:, 1]
        if smp == 0:
            return np.stack([0.5 + 0.5 * np.sin(7 * u + 1), 0.5 + 0.5 * np.cos(5 * v), 0.5 + 0.5 * np.sin(3 * u + 4 * v),
                             0.5 + 0.25 * np.cos(9 * u)], 1).astype(F)
        d = 0.3 + 0.4 * (0.5 + 0.5 * np.sin(11 * u + 3 * v))
        return np.stack([d, d * 0.5, d * 0.25, d], 1).astype(F)       # packed: dot(wxy, DF) with DF below = d
    return f


# ------------------------------------------------------------------------------------------------------------ proofs
def proof_ps(log, depth, W=64.0, H=48.0, seed=7, N=400, text=None):
    text = text or ps_asm(depth); bc = assemble(text)
    f4 = _require('f4_lint', 'the ps lint')
    errs = f4.lint(bc) + lint_native(text)
    rng = np.random.RandomState(seed)
    v0 = np.stack([rng.uniform(-0.3, 0.3, N), rng.uniform(-0.3, 0.3, N), rng.uniform(-1, 1, N), rng.uniform(2, 220, N)], 1).astype(F)
    vpos = np.stack([np.floor(rng.uniform(2, W - 2, N)), np.floor(rng.uniform(2, H - 2, N)), np.zeros(N), np.zeros(N)], 1).astype(F)
    # smooth_tex depth = (d, d/2, d/4, d): packed decode dot(tex.wxy, DF) with DF = (0.25, 0.25, 1) gives d as well
    df = [0.25, 0.25, 1.0, 0] if depth == 'packed' else [0, 0, 0, 0]
    C = {0: [1 / W, 1 / H, 0, 0], 1: [W / 32, -H / 32, 0, 0], 2: [-1.0, 0.705, 0, 0], 3: df}
    tex = smooth_tex(N)
    out = run_vm(text, N, {(5, 0): v0, 'vPos': vpos}, C, lambda s, c, m: tex(s, c))[(sm3asm.RT_COLOROUT, 0)]
    C2 = dict(C); C2['packed'] = depth == 'packed'
    ref = ps_model(v0.astype(float), vpos, C2, lambda s, uv: tex(s, uv).astype(float))
    eq = np.isclose(out, ref, rtol=1e-4, atol=1e-5).all(1).mean()
    # harness sanity: zero velocity must change the result, and the depth must matter (rejection active)
    out0 = run_vm(text, N, {(5, 0): np.concatenate([v0[:, :2] * 0, v0[:, 2:]], 1), 'vPos': vpos}, C, lambda s, c, m: tex(s, c))[(sm3asm.RT_COLOROUT, 0)]
    flat = lambda s, c, m: (tex(s, c) if s == 0 else np.full((N, 4), 0.5, F))
    outf = run_vm(text, N, {(5, 0): v0, 'vPos': vpos}, C, flat)[(sm3asm.RT_COLOROUT, 0)]
    mv = (~np.isclose(out, out0, atol=1e-4).all(1)).mean(); md = (~np.isclose(out, outf, atol=1e-4).all(1)).mean()
    ok = not errs and eq == 1.0 and mv > 0.2 and md > 0.05
    log.append('PS %-6s %3d instr  lint %s  model == sm3vm %.4f  velocity moves %.2f  depth moves %.2f  -> %s' % (
        depth, sum(1 for l in text.split('\n') if l and not l.startswith(('def', 'dcl', 'ps_'))), errs or 'ok', eq, mv, md, 'OK' if ok else 'FAIL'))
    return ok, bc, eq


def palette(rng, nb):
    """current rows as the engine's constants, previous rows as [bone, texel 0..3] (texel 3 = noise: must not be read)"""
    C = {}; prev = np.zeros((nb, 4, 4))
    for b in range(nb):
        M = np.eye(4)[:3].copy(); M[:, :3] = rng.normal(size=(3, 3)) * 0.5 + np.eye(3); M[:, 3] = rng.normal(size=3) * 2
        Pm = M.copy(); Pm[:, 3] += rng.normal(size=3) * 0.2; Pm[:, :3] += rng.normal(size=(3, 3)) * 0.03
        for r in range(3): C[PAL + 4 * b + r] = M[r]; prev[b, r] = Pm[r]
        C[PAL + 4 * b + 3] = prev[b, 3] = rng.normal(size=4) * 50
    return C, prev


def pal_tex(prev, row):
    """point-sampled palette texture: row `row` = prev, every other row = noise (a wrong v or texel offset is seen)"""
    img = np.random.RandomState(1).normal(size=(PAL_H, PAL_W, 4)) * 9; img[row, :4 * len(prev)] = prev.reshape(-1, 4)

    def f(smp, uv, mode):
        assert smp == 0 and mode == 'l'
        x = np.clip(np.floor(uv[:, 0] * PAL_W), 0, PAL_W - 1).astype(int); y = np.clip(np.floor(uv[:, 1] * PAL_H), 0, PAL_H - 1).astype(int)
        return img[y, x].astype(F)
    return f


def vs_consts(rng, nb, row=37):
    C, prev = palette(rng, nb)
    VP = rng.normal(size=(4, 4)); VP[:, 3] = [0.01, 0.02, 0.03, 10.0]; PVP = VP + rng.normal(size=(4, 4)) * 0.05; PVP[:, 3] = VP[:, 3] + [0.01, 0, 0, 0.2]
    for i in range(4): C[i] = VP[i]; C[4 + i] = PVP[i]
    C[8] = np.array([0.7, (row + 0.5) / PAL_H, NS, 0])
    return C, prev, pal_tex(prev, row)


def vs_inputs(rng, N, nb, weights):
    pos = np.concatenate([rng.normal(size=(N, 3)), np.ones((N, 1))], 1)
    nq = np.round(rng.normal(size=(N, 3)).clip(-1, 1) * 127)
    nrm = np.concatenate([nq * 256, np.zeros((N, 1))], 1)
    bi = rng.randint(0, nb, (N, 4)) / 255.0
    if weights == 4:
        bw = rng.uniform(0, 1, (N, 4)); bw /= bw.sum(1, keepdims=True)
    else:
        bw = np.zeros((N, 4)); bw[:, 0] = 1
    return pos, nrm, bw, bi


def run_skin(text, N, pos, nrm, bw, bi, C, tex):
    Cn = {r: np.tile(np.asarray(v, F), (N, 1)) for r, v in C.items()}        # relative reads index per sample
    reg = run_vm(text, N, {(0, 0): pos, (3, 0): nrm, (1, 0): bw, (2, 0): bi}, Cn, tex)
    o0 = reg[(sm3asm.RT_RAST, 0)] if (sm3asm.RT_RAST, 0) in reg else reg[(sm3asm.RT_TEXOUT, 0)]
    return o0, reg[(sm3asm.RT_TEXOUT, 1)]


def proof_vs(log, weights, seed=11, N=300, nb=MAX_BONES, text=None):
    text = text or vs_asm(weights); bc = assemble(text)
    errs = lint_native(text)
    rng = np.random.RandomState(seed)
    C, prev, tex = vs_consts(rng, nb); pos, nrm, bw, bi = vs_inputs(rng, N, nb, weights)
    o0, o1 = run_skin(text, N, pos, nrm, bw, bi, C, tex)
    r0, r1 = vs_model(pos, nrm, bw, bi, C, prev)
    e0 = np.isclose(o0, r0, rtol=2e-4, atol=2e-4).all(1).mean(); e1 = np.isclose(o1, r1, rtol=2e-3, atol=2e-4).all(1).mean()
    # harness sanity: previous palette = current palette and previous camera = camera -> no motion
    C2 = dict(C); still = np.array([[C[PAL + 4 * b + r] for r in range(4)] for b in range(nb)])
    for r in range(4): C2[4 + r] = C[r]
    s1 = run_skin(text, N, pos, nrm, bw, bi, C2, pal_tex(still, 37))[1]
    zero = np.isclose(s1[:, :2], 0, atol=1e-4).all(1).mean(); moves = (~np.isclose(o1[:, :2], s1[:, :2], atol=1e-4).all(1)).mean()
    top = PAL + 4 * nb
    ok = not errs and e0 == 1.0 and e1 == 1.0 and top <= 256 and 4 * nb <= PAL_W and zero == 1.0 and moves > 0.5
    log.append('VS w%d %3d instr  lint %s  palette c%d..c%d (<= c255: %s)  oPos %.4f  oT0 %.4f  still -> v=0 %.2f  motion moves %.2f  -> %s' % (
        weights, sum(1 for l in text.split('\n') if l and not l.startswith(('def', 'dcl', 'vs_'))), errs or 'ok', PAL, top - 1,
        top <= 256, e0, e1, zero, moves, 'OK' if ok else 'FAIL'))
    return ok, bc, min(e0, e1)


# ------------------------------------------------------------------------------------------------------------ Xbox oracle
def xbox_blob(img, va):
    pe = struct.unpack_from('<I', img, 0x3c)[0]; ns = struct.unpack_from('<H', img, pe + 6)[0]; opt = struct.unpack_from('<H', img, pe + 20)[0]
    for i in range(ns):
        o = pe + 24 + opt + 40 * i; vs, vaddr, rs, ro = struct.unpack_from('<4I', img, o + 8)
        if 0x82000000 + vaddr <= va < 0x82000000 + vaddr + max(vs, rs):
            off = ro + va - 0x82000000 - vaddr
            h = struct.unpack_from('>7I', img, off)
            return img[off:off + h[1] + h[2] + 64]
    raise ValueError('VA %x not in the image' % va)


def xl_eval(XL, blob, regs, consts, ctab, tex=None, N=None):
    """run the xenos_xlat text (XenosRecomp semantics) with numpy: regs {n: (N,4)}, consts {name or reg: row or rows}"""
    sh = XL.parse(blob); t = XL.text(sh, 'compat'); t = t if isinstance(t, str) else '\n'.join(t.lines)
    SW = {'x': 0, 'y': 1, 'z': 2, 'w': 3}; ix = lambda s: [SW[c] for c in s]
    R = {k: np.asarray(v, float).copy() for k, v in regs.items()}; st = {'ps': np.zeros(N)}; out = {}
    defs = {r: np.asarray(v, float) for r, v in sh.defs.items()}

    def G(name, s, idx):
        if name == 'ps': v = np.repeat(st['ps'][:, None], 4, 1)
        elif re.fullmatch(r'r\d+', name): v = R.setdefault(int(name[1:]), np.zeros((N, 4)))
        elif re.fullmatch(r'c\d+', name): v = np.tile(defs[int(name[1:])], (N, 1))
        else: v = np.tile(np.asarray(consts[name][idx or 0], float), (N, 1))
        return v[:, ix(s)] if s else v[:, :1]

    def TF(nm, c, ox, oy): return tex(nm, c[:, :2] + np.array([ox, oy]))
    env = dict(G=G, TF=TF, np=np, FLT_MIN=1.1754944e-38, FLT_MAX=3.4028235e38, select=lambda c, a, b: np.where(c, a, b),
               rcp=lambda a: 1.0 / a, clamp=lambda a, lo, hi: np.clip(a, lo, hi), abs=np.abs, max=np.maximum,
               dot=lambda a, b: (a * b).sum(1, keepdims=True))
    tf = re.compile(r'tfetch2DDenorm\((\w+?)_Texture2DDescriptorIndex, \w+_SamplerDescriptorIndex, (r\d+)\.(\w+), float2\(([-\d.]+), ([-\d.]+)\)\)\.(\w+)')
    op = re.compile(r'(?<![\w.\'])(ps|r\d+|c\d+|[A-Z]\w*?)(?:\((\d+)\))?(?:\.([xyzw]+))?(?![\w(\'])')
    for line in t.split('\n'):
        line = line.strip().rstrip(';')
        if not line or line.startswith('//') or line == 'return': continue
        lhs, rhs = line.split(' = ', 1)
        rhs = tf.sub(lambda m: "TF('%s', G('%s','%s',None), %s, %s)[:, %s]" % (m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), ix(m.group(6))), rhs)
        rhs = op.sub(lambda m: m.group(0) if m.group(1) in ('FLT_MIN', 'FLT_MAX', 'TF', 'None') else "G('%s','%s',%s)" % (m.group(1), m.group(3) or '', m.group(2) or 'None'), rhs)
        val = np.asarray(eval(rhs, env), float)
        if val.ndim == 1: val = val[:, None]
        m = re.fullmatch(r'(ps|r\d+|o\w+)(?:\.([xyzw]+))?', lhs.strip())
        nm, s = m.group(1), m.group(2) or 'x'
        if nm == 'ps': st['ps'] = val[:, 0].copy(); continue
        tgt = out.setdefault(nm, np.zeros((N, 4))) if nm.startswith('o') else R.setdefault(int(nm[1:]), np.zeros((N, 4)))
        for i, c in enumerate(s): tgt[:, SW[c]] = val[:, i if val.shape[1] > 1 else 0]
    return out, {c['name'] for c in sh.ctab}


def proof_xbox(log, img_path):
    XL = _require('xenos_xlat', 'the Xbox oracle')
    img = open(img_path, 'rb').read()
    ok = True
    # PS: Xbox shader (XenosRecomp semantics) == our raw-depth PS on the same inputs
    W, H, N = 64.0, 48.0, 400
    rng = np.random.RandomState(5)
    v0 = np.stack([rng.uniform(-0.3, 0.3, N), rng.uniform(-0.3, 0.3, N), rng.uniform(-1, 1, N), rng.uniform(2, 220, N)], 1)
    vpos = np.stack([np.floor(rng.uniform(2, W - 2, N)), np.floor(rng.uniform(2, H - 2, N)), np.zeros(N), np.zeros(N)], 1)
    tex = smooth_tex(N)
    xt = lambda nm, pix: tex(0 if nm.startswith('BackBuffer') else 1, pix / np.array([W, H])).astype(float)
    dtw = [-1.0, 0.705, 0, 0]
    xo, names = xl_eval(XL, xbox_blob(img, XBOX_PS), {0: v0, 1: vpos}, {'VelocityScale': [[W / 2, -H / 2, 0, 0]], 'DepthToW': [dtw]}, None, xt, N)
    if names != {'BackBufferSampler', 'DepthBufferSampler', 'DepthToW', 'VelocityScale'}: log.append('Xbox PS CTAB differs: %s' % names); return False
    C = {0: [1 / W, 1 / H, 0, 0], 1: [W / 32, -H / 32, 0, 0], 2: dtw, 3: [0, 0, 0, 0]}
    ours = run_vm(ps_asm('raw'), N, {(5, 0): v0, 'vPos': vpos}, C, lambda s, c, m: tex(s, c))[(sm3asm.RT_COLOROUT, 0)]
    eq = np.isclose(ours, xo['oC0'], rtol=1e-4, atol=1e-5).all(1).mean()
    log.append('Xbox PS 0x%08x == our PS (raw depth) %.4f' % (XBOX_PS, eq)); ok &= eq == 1.0
    # VS: Xbox rigid VS == our VS with one bone (palette row j = column j of World / PrevWorld)
    N = 300; rng = np.random.RandomState(9)
    Wm = np.eye(4); Wm[:3, :3] = rng.normal(size=(3, 3)) * 0.5 + np.eye(3); Wm[3, :3] = rng.normal(size=3) * 2
    PW = Wm.copy(); PW[3, :3] += rng.normal(size=3) * 0.2; PW[:3, :3] += rng.normal(size=(3, 3)) * 0.03
    C, prev, _ = vs_consts(rng, 1)
    for r in range(3): C[PAL + r] = Wm[:, r]; prev[0, r] = PW[:, r]
    pos, nrm, bw, bi = vs_inputs(rng, N, 1, 1)
    ndec = normal(nrm, C)
    xc = {'World': [Wm[i] for i in range(4)], 'WorldViewProject': [PW[i] for i in range(4)], 'ViewProject': [C[i] for i in range(4)],
          'PrevViewProject': [C[4 + i] for i in range(4)], 'MotionBlurStrength': [C[8]]}
    xo, names = xl_eval(XL, xbox_blob(img, XBOX_VS), {2: pos, 4: np.concatenate([ndec, np.zeros((N, 1))], 1)}, xc, None, None, N)
    if names != {'MotionBlurStrength', 'PrevViewProject', 'ViewProject', 'World', 'WorldViewProject'}: log.append('Xbox VS CTAB differs: %s' % names); return False
    o0, o1 = run_skin(vs_asm(1), N, pos, nrm, bw, bi, C, pal_tex(prev, 37))
    e0 = np.isclose(o0, xo['oPos'], rtol=2e-4, atol=2e-4).all(1).mean(); e1 = np.isclose(o1, xo['oI0'], rtol=2e-3, atol=2e-4).all(1).mean()
    log.append('Xbox VS 0x%08x == our VS (1 bone)  oPos %.4f  oT0 %.4f' % (XBOX_VS, e0, e1)); ok &= e0 == 1.0 and e1 == 1.0
    return ok


def rigid_consts(rng):
    """PC-layout constants of the rigid VS from random World / PrevWorld / ViewProject / PrevViewProject (row vectors)"""
    Wm = np.eye(4); Wm[:3, :3] = rng.normal(size=(3, 3)) * 0.5 + np.eye(3); Wm[3, :3] = rng.normal(size=3) * 2
    PW = Wm.copy(); PW[3, :3] += rng.normal(size=3) * 0.2; PW[:3, :3] += rng.normal(size=(3, 3)) * 0.03
    VP = rng.normal(size=(4, 4)); VP[:, 3] = [0.01, 0.02, 0.03, 10.0]; PVP = VP + rng.normal(size=(4, 4)) * 0.05; PVP[:, 3] = VP[:, 3] + [0.01, 0, 0, 0.2]
    C = {}
    for i, M in ((0, Wm @ VP), (4, PW @ PVP), (11, Wm), (15, PW)):
        for r in range(4): C[i + r] = M[r]
    C[8] = np.array([0.7, 0, NS, 0])
    return C, Wm, PW, VP, PVP


def run_rigid(text, N, pos, nrm, C):
    reg = run_vm(text, N, {(0, 0): pos, (3, 0): nrm}, C)
    o0 = reg[(sm3asm.RT_RAST, 0)] if (sm3asm.RT_RAST, 0) in reg else reg[(sm3asm.RT_TEXOUT, 0)]
    return o0, reg[(sm3asm.RT_TEXOUT, 1)]


def proof_vs_rigid(log, seed=13, N=300, text=None):
    text = text or vs_rigid_asm(); bc = assemble(text)
    errs = lint_native(text)
    rng = np.random.RandomState(seed)
    C, *_ = rigid_consts(rng); pos, nrm, _, _ = vs_inputs(rng, N, 1, 1)
    o0, o1 = run_rigid(text, N, pos, nrm, C)
    r0, r1 = vs_rigid_model(pos, nrm, C)
    e0 = np.isclose(o0, r0, rtol=2e-4, atol=2e-4).all(1).mean(); e1 = np.isclose(o1, r1, rtol=2e-3, atol=2e-4).all(1).mean()
    # harness sanity: both sides of the lead test occur, and moving the previous matrices moves the output
    lead = 1 - np.isclose(r0, (np.concatenate([pos[:, :3], np.ones((N, 1))], 1) @ np.array([C[i] for i in range(4)])), atol=1e-6).all(1).mean()
    C2 = dict(C)
    for r in range(4): C2[4 + r] = C[r]; C2[15 + r] = C[11 + r]          # previous = current: no motion
    s0, s1 = run_rigid(text, N, pos, nrm, C2)
    still = np.isclose(s1[:, :2], 0, atol=1e-5).all(1).mean()            # no motion -> zero velocity everywhere
    moves = (~np.isclose(o1[:, :2], s1[:, :2], atol=1e-4).all(1)).mean()
    ok = not errs and e0 == 1.0 and e1 == 1.0 and 0.2 < lead < 0.8 and still == 1.0 and moves > 0.5
    log.append('VS rigid %3d instr  lint %s  oPos %.4f  oT0 %.4f  trailing share %.2f  still -> v=0 %.2f  motion moves %.2f  -> %s' % (
        sum(1 for l in text.split('\n') if l and not l.startswith(('def', 'dcl', 'vs_'))), errs or 'ok', e0, e1, lead, still, moves,
        'OK' if ok else 'FAIL'))
    return ok, bc, min(e0, e1)


def proof_copy(log, W=64.0, H=48.0, N=200, ps_text=None):
    vs, ps = copy_asm(); ps = ps_text or ps
    rng = np.random.RandomState(3)
    vpos = np.stack([np.floor(rng.uniform(0, W, N)), np.floor(rng.uniform(0, H, N)), np.zeros(N), np.zeros(N)], 1).astype(F)
    depth = lambda s, c, m: np.stack([np.sin(13 * c[:, 0]) * 0.5 + 0.5 + c[:, 1], np.full(N, 7.0), np.full(N, 9.0), np.ones(N)], 1).astype(F)
    out = run_vm(ps, N, {'vPos': vpos}, {0: [1 / W, 1 / H, 0, 0]}, depth)[(sm3asm.RT_COLOROUT, 0)]
    uv = (vpos[:, :2] + 0.5) / np.array([W, H])
    ref = np.sin(13 * uv[:, 0]) * 0.5 + 0.5 + uv[:, 1]
    eq = np.isclose(out, ref[:, None], rtol=1e-5, atol=1e-6).all(1).mean()
    corners = np.array([[-1, -1, 0, 1], [1, 1, 0.5, 1]], F)
    vo = run_vm(vs, 2, {(0, 0): corners}, {})
    vo = vo[(sm3asm.RT_RAST, 0)] if (sm3asm.RT_RAST, 0) in vo else vo[(sm3asm.RT_TEXOUT, 0)]
    ok = eq == 1.0 and np.array_equal(vo, corners) and not lint_native(ps)
    log.append('copy VS/PS  depth .x at pixel centres %.4f  corners passed %s  -> %s' % (eq, np.array_equal(vo, corners), 'OK' if ok else 'FAIL'))
    return ok, assemble(vs), assemble(ps), eq


def proof_show(log, N=100):
    text = show_asm(); v = np.random.RandomState(2).uniform(-0.05, 0.05, (N, 4))
    out = run_vm(text, N, {(5, 0): v}, {})[(sm3asm.RT_COLOROUT, 0)]
    ref = np.concatenate([np.abs(v[:, :2]) * 16, np.full((N, 1), 0.25), np.ones((N, 1))], 1)
    ok = bool(np.isclose(out, ref, atol=1e-5).all()) and not lint_native(text)
    log.append('show PS  |motion| x 16 as red / green -> %s' % ('OK' if ok else 'FAIL'))
    return ok, assemble(text)


def mutants():
    """deliberately wrong variants: every one must fail its proof (shows the proofs can see the errors they guard)"""
    ps, vr, vw, (_, cp) = ps_asm('raw'), vs_rigid_asm(), vs_asm(4), copy_asm()
    sub = lambda t, a, b: t.replace(a, b, 1) if a in t else None
    return [('PS weight of tap 1', 'ps', sub(ps, 'mul r4.x, r4.x, c5.x', 'mul r4.x, r4.x, c5.y')),
            ('PS depth test reversed', 'ps', sub(ps, 'cmp r4.x, r4.x, c9.x, c9.y', 'cmp r4.x, r4.x, c9.y, c9.x')),
            ('PS no half-texel offset', 'ps', sub(ps, 'add r0.zw, vPos.xyxy, c4.z', 'add r0.zw, vPos.xyxy, c9.x')),
            ('VS lead test reversed', 'vs', sub(vr, 'slt r1.y, -r1.x, r1.x', 'slt r1.y, r1.x, -r1.x')),
            ('VS previous world for p', 'vs', sub(vr, 'add r8.xyz, r8, c14', 'add r8.xyz, r8, c18')),
            ('VS strength ignored', 'vs', sub(vr, 'mad r3, r3, c8.x, r2', 'add r3, r3, r2')),
            ('skin previous row 1 from texel 0', 'w4', sub(vw, 'add r13.x, r12.x, c10.z', 'add r13.x, r12.x, c10.y')),
            ('skin previous palette of row 0', 'w4', sub(vw, 'mov r13.y, c8.y', 'mov r13.y, c11.x')),
            ('skin previous bone 2 = bone 1', 'w4', sub(vw, 'add r13.x, r12.y, c10.y', 'add r13.x, r12.x, c10.y')),
            ('skin normal offset for scale', 'w4', sub(vw, 'mad r0.xyz, v1, c8.z, c8.w', 'mad r0.xyz, v1, c8.w, c8.z')),
            ('skin current camera for prev', 'w4', sub(vw, 'add r3, r3, c7', 'add r3, r3, c3')),
            ('copy reads .y', 'copy', sub(cp, 'mov oC0, r1.xxxx', 'mov oC0, r1.yyyy'))]


def proof_mutants(log):
    ok = True
    for name, kind, text in mutants():
        if text is None: log.append('mutant %-34s pattern not found -> FAIL' % name); ok = False; continue
        sink = []
        eq = (proof_ps(sink, 'raw', text=text)[2] if kind == 'ps' else
              proof_vs_rigid(sink, text=text)[2] if kind == 'vs' else proof_vs(sink, 4, text=text)[2] if kind == 'w4' else proof_copy(sink, ps_text=text)[3])
        caught = eq < 1.0
        log.append('mutant %-34s model == sm3vm %.4f  -> %s' % (name, eq, 'caught' if caught else 'NOT CAUGHT'))
        ok &= caught
    return ok


def proof_xbox_rigid(log, XL, img):
    """the Xbox rigid VS (World, previous world in c0-c3, ViewProject, PrevViewProject) == our rigid VS on PC matrices"""
    N = 300; rng = np.random.RandomState(17)
    C, Wm, PW, VP, PVP = rigid_consts(rng)
    pos, nrm, _, _ = vs_inputs(rng, N, 1, 1)
    ndec = normal(nrm, C)
    xc = {'World': [Wm[i] for i in range(4)], 'WorldViewProject': [PW[i] for i in range(4)], 'ViewProject': [VP[i] for i in range(4)],
          'PrevViewProject': [PVP[i] for i in range(4)], 'MotionBlurStrength': [C[8]]}
    xo, _ = xl_eval(XL, xbox_blob(img, XBOX_VS), {2: pos, 4: np.concatenate([ndec, np.zeros((N, 1))], 1)}, xc, None, None, N)
    o0, o1 = run_rigid(vs_rigid_asm(), N, pos, nrm, C)
    e0 = np.isclose(o0, xo['oPos'], rtol=2e-4, atol=2e-4).all(1).mean(); e1 = np.isclose(o1, xo['oI0'], rtol=2e-3, atol=2e-4).all(1).mean()
    m0, _ = run_rigid(vs_rigid_asm().replace('slt r1.y, -r1.x, r1.x', 'slt r1.y, r1.x, -r1.x'), N, pos, nrm, C)
    caught = np.isclose(m0, xo['oPos'], rtol=2e-4, atol=2e-4).all(1).mean() < 1.0      # the oracle sees a reversed lead test
    log.append('Xbox VS 0x%08x == our rigid VS (PC matrices)  oPos %.4f  oT0 %.4f  (lead-reversed mutant caught: %s)' % (
        XBOX_VS, e0, e1, caught))
    return e0 == 1.0 and e1 == 1.0 and caught


def header(blobs):
    out = ['// generated by tools/motion_blur_shaders.py - do not edit', '#pragma once', '#include <windows.h>']
    for name, bc in blobs:
        w = struct.unpack('<%dI' % (len(bc) // 4), bc)
        out.append('static const DWORD %s[%d] = {' % (name, len(w)))
        for i in range(0, len(w), 8): out.append('    ' + ', '.join('0x%08x' % x for x in w[i:i + 8]) + ',')
        out.append('};')
    return '\n'.join(out) + '\n'


def main(argv):
    if not argv or argv[0] not in ('proof', 'header', 'check-header'): print(__doc__); return 2
    log = []; ok = True; blobs = []
    for depth in ('packed', 'raw'):
        r, bc, _ = proof_ps(log, depth); ok &= r; blobs.append(('g_ps_mb_' + depth, bc))
    for w in (4, 1):
        r, bc, _ = proof_vs(log, w); ok &= r; blobs.append(('g_vs_mb_w%d' % w, bc))
    r, bc, _ = proof_vs_rigid(log); ok &= r; blobs.append(('g_vs_mb_rigid', bc))
    r, vbc, pbc, _ = proof_copy(log); ok &= r; blobs += [('g_vs_mb_copy', vbc), ('g_ps_mb_copy', pbc)]
    r, bc = proof_show(log); ok &= r; blobs.append(('g_ps_mb_show', bc))
    blobs += [('g_vs_mb_test_scene', assemble(scene_asm()[0])), ('g_ps_mb_test_scene', assemble(scene_asm()[1]))]
    ok &= proof_mutants(log)
    if '--xbox' in argv:
        img = argv[argv.index('--xbox') + 1]
        ok &= proof_xbox(log, img)
        ok &= proof_xbox_rigid(log, _require('xenos_xlat', 'the Xbox oracle'), open(img, 'rb').read())
    print('\n'.join(log)); print('RESULT', 'OK' if ok else 'FAIL')
    if argv[0] == 'header' and ok:
        open(argv[1], 'w', newline='\n').write(header(blobs)); print('wrote', argv[1])
    if argv[0] == 'check-header' and ok:
        same = os.path.isfile(argv[1]) and open(argv[1], 'r', newline='').read() == header(blobs)
        print('header', argv[1], 'matches the proven shaders' if same else 'DIFFERS from the proven shaders: regenerate it')
        ok &= same
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
