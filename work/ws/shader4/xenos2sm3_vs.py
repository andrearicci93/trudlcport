"""xenos2sm3_vs.py - Xenos (Xbox 360) VERTEX shader -> D3D9 vs_3_0, on the pixel-shader translator xenos2sm3.py.

The installer (scripts/install_dlc.py 'shdr') and the kit builder (tools/release/build_patches_kit.py) translate the vertex
shaders of the player's own Xbox files with it; the port's vertex-shader libraries take their instructions from the result.
The ALU, predicate and constant handling is the pixel-shader translator's (subclass). Added here: vertex fetches (vfetch ->
`dcl_<usage> vN` + mov with the fetch's destination swizzle), exports (62 = position, interpolator registers ->
`dcl_<usage> oN` by the shader's interpolator table), constants by name -> PC register, the vs_3_0 header.

This is the part of the port's vertex-shader builder that translates one shader without a PC twin. It must give the same
bytes as that builder did (the recipes of a kit name instructions by their position in its output): do not reorder or
optimise what it emits without a new kit.

translate(xblob, regs) -> sm3asm.Program; regs = {constant name: first PC vertex-shader register} (ctab_regs of the player's
PC shaders). Raises xenos2sm3.Reject when a shader has no safe translation or a constant has no PC register."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import xenos2sm3
from xenos2sm3 import XL, Reject, XYZW, bits, sm3asm

USAGE_NAME = {0: 'position', 1: 'blendweight', 2: 'blendindices', 3: 'normal', 4: 'psize', 5: 'texcoord', 6: 'tangent',
              7: 'binormal', 10: 'color', 11: 'fog', 12: 'depth'}
ALIAS = {'CameraPosition': 'g_CameraPosition', 'TexcoordScale': 'TexcoordScales'}      # Xbox constant name -> PC name
BLEND_INDICES = 2                                                                       # vertex element usage
POSITION_EXPORT = 62
NO_SWIZZLE = 0xE4
NEGATED = {0: 1, 1: 0, 11: 12, 12: 11}                                                  # source modifier -> the same, negated


def pc_name(name):
    """the name an Xbox constant has in the PC shaders' constant tables"""
    return ALIAS.get(name, name)


class VertexTr(xenos2sm3.Tr):
    def __init__(self, blob, consts):
        xenos2sm3.Tr.__init__(self, blob, consts)
        self.sh.is_ps = False
        self.vs_out = {i['reg']: (i['usage'], i['index']) for i in self.outputs}
        self.vin = {}                 # (usage, index) -> set(components) read
        self.vin_tmp = {}             # (usage, index) -> temp that holds the vertex element
        self.blend_reg = None         # register the BlendIndices were fetched into
        self.fetch_addr = [e[1] for e in XL.walk(self.sh) if e[0] == 'fetch']
        self.fetch_used = set()

    def parse(self, blob):
        """the parsed shader, dressed as a pixel shader without interpolators for the base class constructor"""
        sh = XL.parse(blob)
        if sh.is_ps: raise Reject('not a vertex shader')
        self.outputs, sh.interp, sh.is_ps = sh.interp, [], True
        return sh

    def expname(self, vdest):
        if vdest == POSITION_EXPORT: return 'o11'
        if vdest in self.vs_out: return 'o%d' % vdest
        raise Reject('VS export %d' % vdest)

    # ------------------------------------------------------------------ vertex fetch
    def fetch_body(self, d0, d1, d2):
        if bits(d0, 0, 5) != 0: raise Reject('VS texture fetch (opcode %d)' % bits(d0, 0, 5))
        dst = bits(d0, 12, 6)
        lanes = [(bits(d1, 0, 12) >> (3 * i)) & 7 for i in range(4)]
        e = self.element_of(self.address_of((d0, d1, d2)))
        if e is None:
            self.palette_fetch(d0, d2, dst, lanes); return
        key = (e['usage'], e['index'])
        if key[0] == BLEND_INDICES: self.blend_reg = dst
        read = {s for s in lanes if s <= 3}
        if read: self.vin.setdefault(key, set()).update(read)
        self.write_lanes(dst, lanes, 'vin_%d_%d' % key)

    def address_of(self, words):
        """the code address of this vfetch (the vertex element table names each element by it)"""
        code = self.sh.code
        for s in self.fetch_addr:
            if s in self.fetch_used or tuple(code[3 * s:3 * s + 3]) != words: continue
            self.fetch_used.add(s)
            return s
        raise Reject('vfetch not found in the code')

    def element_of(self, address):
        return next((v for v in self.sh.vtx if v['address'] == address), None)

    def write_lanes(self, dst, lanes, src):
        """dst.<lane> from src.<selected component>, 0 or 1 (selector 4 / 5); 7 = lane kept"""
        for i, s in enumerate(lanes):
            if s <= 3: self.emit('mov r%d.%s, %s.%s' % (dst, XYZW[i], src, XYZW[s]))
            elif s in (4, 5): self.emit('mov r%d.%s, %s.x' % (dst, XYZW[i], self.const1(s - 4)))
        self.mark_written(dst, sum(1 << i for i in range(4) if lanes[i] != 7))

    def palette_fetch(self, d0, d2, dst, lanes):
        """Xbox bone matrix row fetch: vfetch from the palette stream with the BlendIndices value as index (d0 src_reg
        5..10, src_swizzle 30..31; d2 offset 8..30 in dwords). PC: index = floor(BlendIndices * 255 + 0.5) * 4, rows
        SkinMatrices[index + row] (4 vec4 per bone), row = offset / 4. Only the rigid one-bone case (index register = the
        fetched BlendIndices, unchanged)."""
        src = bits(d0, 5, 6); comp = bits(d0, 30, 2); off = bits(d2, 8, 23)
        if self.blend_reg != src: raise Reject('palette fetch: index register r%d is not the BlendIndices one' % src)
        if off % 4: raise Reject('palette fetch: offset %d not a row' % off)
        base = self.consts_fn('SkinMatrices', 0, 1)
        if base is None: raise Reject('palette fetch: no PC SkinMatrices')
        self.used_c[base] = ('SkinMatrices', 0)
        k = self.defreg((255.0, 0.5, 4.0, 0.0))
        t = self.tmp(); u = self.tmp()
        self.emit('mad r%d.x, r%d.%s, c%d.x, c%d.y' % (t, src, XYZW[comp], k, k))
        self.emit('frc r%d.x, r%d.x' % (u, t))
        self.emit('add r%d.x, r%d.x, -r%d.x' % (t, t, u))
        self.emit('mul r%d.x, r%d.x, c%d.z' % (t, t, k))
        self.emit('mova a0.x, r%d.x' % t)
        self.emit('mov r%d, c[a0.x + %d]' % (u, base + off // 4))
        self.write_lanes(dst, lanes, 'r%d' % u)
        self.rel(t); self.rel(u)

    # ------------------------------------------------------------------ program
    def element_temp(self, key):
        return self.vin_tmp.setdefault(key, self.maxtemp + 1 + len(self.vin_tmp))

    def finish(self):
        inputs = sorted(self.vin, key=lambda k: (k[0] != 0, k))                          # position first
        dcls = ['dcl_%s v%d' % (self.semantic(key), n) for n, key in enumerate(inputs)]
        dcls.append('dcl_position o11')
        for reg, (u, ix) in sorted(self.vs_out.items()):
            dcls.append('dcl_%s%s o%d' % (USAGE_NAME.get(u, 'texcoord'), ix if ix else '', reg))
        prologue = ['mov r%d, v%d' % (self.element_temp(key), n) for n, key in enumerate(inputs)]
        body = [re.sub(r'vin_(\d+)_(\d+)', lambda m: 'r%d' % self.element_temp((int(m.group(1)), int(m.group(2)))), l) for l in self.out]
        defs = ['def c%d, %s' % (r, ', '.join('%.9g' % x for x in self.defs[r])) for r in sorted(self.defs)]
        return without_ps_ops(sm3asm.parse_text('\n'.join(['vs_3_0'] + defs + dcls + prologue + body) + '\n'))

    @staticmethod
    def semantic(key):
        usage, index = key
        if usage not in USAGE_NAME: raise Reject('input usage %d' % usage)
        return USAGE_NAME[usage] + (str(index) if index else '')


# ---------------------------------------------------------------------- instructions vs_3_0 does not have
def _copy(o, **kw):
    return sm3asm.Operand(kw.get('rtype', o.rtype), kw.get('num', o.num), o.isdst, o.rel, o.relop, kw.get('wm', o.wm),
                          kw.get('mod', o.mod), o.shift, kw.get('swz', o.swz), kw.get('smod', o.smod), o.resv)


def _dst(num, wm=15): return sm3asm.Operand(sm3asm.RT_TEMP, num, isdst=True, wm=wm)


def _src(num, swz=NO_SWIZZLE): return sm3asm.Operand(sm3asm.RT_TEMP, num, swz=swz)


def _lane(o, i):
    """swizzle that replicates the component lane i of the operand reads"""
    return ((o.swz >> (2 * i)) & 3) * 0x55


def _sincos(it, scratch):
    """D3DX9 X5768: dst must differ from the source register -> copy the one component read first"""
    d, s = it.ops[0], it.ops[1]
    if s.rtype != sm3asm.RT_TEMP or s.num != d.num: return [it]
    return [sm3asm.Instr('mov', [_dst(scratch + 1, 1), _copy(s, swz=_lane(s, 0))]),
            sm3asm.Instr('sincos', [d, _copy(s, num=scratch + 1, swz=0)] + it.ops[2:], it.ctrl, it.pred, it.imm, it.usage)]


def _dp2add(it, scratch):
    """dp2add d, a, b, c = a.x*b.x + a.y*b.y + c (replicated) -> mul / mad / add on a scratch lane"""
    d, a, b, c = it.ops; t = scratch + 2
    return [sm3asm.Instr('mul', [_dst(t, 1), _copy(a, swz=_lane(a, 0)), _copy(b, swz=_lane(b, 0))]),
            sm3asm.Instr('mad', [_dst(t, 1), _copy(a, swz=_lane(a, 1)), _copy(b, swz=_lane(b, 1)), _src(t, 0)]),
            sm3asm.Instr('add', [d, _src(t, 0), c], it.ctrl, it.pred)]


def _cmp(it, scratch):
    """cmp d, a, b, c (d = a >= 0 ? b : c) -> sge s, a, -a (1 where a >= 0, else 0) + lrp t, s, b, c + mov d, t (exact for s
    in {0, 1} and finite b / c; D3DX9 X5790: the lrp destination must differ from every source)"""
    d, a, b, c = it.ops
    if a.smod not in NEGATED or a.rel: raise Reject('cmp rewrite: source modifier %d' % a.smod)
    temp = lambda n: _copy(d, rtype=sm3asm.RT_TEMP, num=n, mod=0)
    return [sm3asm.Instr('sge', [temp(scratch), a, _copy(a, smod=NEGATED[a.smod])]),
            sm3asm.Instr('lrp', [temp(scratch + 3), _src(scratch), b, c]),
            sm3asm.Instr('mov', [d, _src(scratch + 3)], it.ctrl, it.pred)]


REWRITE = {'sincos': _sincos, 'dp2add': _dp2add, 'cmp': _cmp}


def without_ps_ops(prog):
    """the program with the instructions only ps_3_0 has rewritten; scratch temps above every used one"""
    ins = prog.instrs()
    if not any(i.op in REWRITE for i in ins): return prog
    scratch = max([o.num for i in ins for o in i.ops if o.rtype == sm3asm.RT_TEMP], default=-1) + 1
    if scratch > 60: raise Reject('rewrite: no free temp')
    out = []
    for it in ins: out += REWRITE[it.op](it, scratch) if it.op in REWRITE else [it]
    return sm3asm.Program(prog.kind, prog.major, prog.minor, out)


# ---------------------------------------------------------------------- interface
def ctab_regs(tables):
    """{constant name: first register} from the constant tables [(name, register set, register, count), ...] of PC vertex
    shaders; the first table that has a name decides"""
    regs = {}
    for t in tables:
        for name, rset, reg, count in t:
            if rset == 2: regs.setdefault(name, reg)
    return regs


def translate(xblob, regs):
    missing = set()
    def register(name, j, count):
        r = regs.get(pc_name(name))
        if r is None: missing.add(pc_name(name)); return None
        return r + j
    t = VertexTr(xblob, register)
    t.run()
    if missing: raise Reject('constants without a PC VS register: %s' % sorted(missing))
    return t.finish()
