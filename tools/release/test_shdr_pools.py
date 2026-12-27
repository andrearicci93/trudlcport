# Self-test of the 'shdr' vertex-shader pools and entry-hash rules on made-up shaders, no game data:
#  1. a port vertex-shader library whose shaders take their instructions from PC vertex shaders (rows of a PC archive)
#     is planned by tools/release/shader_recipe.py plan with no glue but the one instruction no pool holds;
#  2. its entry hashes come back by a builder prefix (HASH_RULES, salt), by the hash of the PC entry the shader was cut
#     from (pch rows, build_patches_kit.entry_keys) and by the old xenos2sm3 prefix; only an unknown hash is stored;
#  3. scripts/install_dlc.py shdr_aux rebuilds the library byte for byte from the player's PC archive (hashes read
#     there too); a PC entry with other bytes and a recipe with a wrong rule are refused;
#  4. a library made from an Xbox vertex shader has no glue when the installer translates that shader ('xvs'): the kit
#     only names it by number, the constant registers come from the player's PC shader libraries; without the pool there
#     is glue; a number the DRM does not have, a shader the translator refuses and missing constants are refused.
#  5. an instruction whose only counterpart has another register type or modifier is taken from it (WMASK), but only
#     when no instruction of a pool matches without that (PMASK).
# usage: python -I tools/release/test_shdr_pools.py   (exit 0 = all checks passed)
import os, sys, struct, copy, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_patches_kit as K
import shader_recipe as SR

I = K.I
VS = 0xFFFE0300                                          # vs_3_0 version token


def ins(op, *params):
    """one SM3 instruction: opcode token with the parameter count in bits 24-27, then its parameter tokens"""
    return [op | len(params) << 24] + list(params)


def shader(*instrs, tail=b''):
    toks = [VS] + [t for x in instrs for t in x] + [I.SM3_END]
    return struct.pack('<%dI' % len(toks), *toks) + tail


def raw_lib(kind, entries, e='<'):
    """a shader-library section (tools/shaderlib.py layout) of [(blob, hash)], one slot per entry: kind, table size,
    data size, slots, then junk / size / hash / blob; and the entry offsets"""
    n = len(entries); tb = 4 * n; body = bytearray(); offs = []
    for b, h in entries:
        offs.append(8 + tb + len(body)); body += struct.pack(e + 'II', 0, len(b) + 8) + h + b   # size: hash + blob
    return bytes([kind, 0, 0, 0]) + struct.pack(e + 'II', tb, 8 + tb + len(body)) + struct.pack(e + '%dI' % n, *offs) + bytes(body), offs


def const_table(consts, e):
    """a D3DX constant table of float constants [(name, first register, count)]"""
    info = 28; names = info + 20 * len(consts); rec = b''; text = b''
    for name, reg, count in consts:
        rec += struct.pack(e + 'IHHHHII', names + len(text), 2, reg, count, 0, 0, 0); text += name.encode('ascii') + b'\0'
    text += b'\0' * (-len(text) % 4)
    return struct.pack(e + '7I', 28, 0, 0, len(consts), info, 0, 0) + rec + text


def table_comment(consts):
    """the constant table of a PC shader as the comment instruction the compiler writes"""
    b = b'CTAB' + const_table(consts, '<')
    return [0xfffe | (len(b) // 4) << 16] + list(struct.unpack('<%dI' % (len(b) // 4), b))


def alu(vopc, dst, a, b, export=0):
    """one Xenos ALU slot: vector operation on two operands ('r' / 'c', register), every lane, no scalar operation"""
    d0 = dst | export << 15 | 15 << 16 | 50 << 26
    d2 = b[1] << 8 | a[1] << 16 | vopc << 24 | (b[0] == 'r') << 30 | (a[0] == 'r') << 31
    return d0, 0, d2


def xenos_vs(consts, fetch_opcode=0):
    """a made-up Xbox vertex shader (work/ws/xenos/xenos_xlat.py container): fetch the position, position * c0, >= c1,
    export the sum as position"""
    fetch = (fetch_opcode | 1 << 12, 0o3210, 0)                                       # r1 = element, lanes xyzw
    code = [fetch, alu(1, 2, ('r', 1), ('c', 0)), alu(6, 3, ('r', 2), ('c', 1)), alu(0, 62, ('r', 2), ('r', 3), export=1)]
    clause = 1 | len(code) << 12 | 1 << 16 | 2 << 44                                  # exec_end from slot 1, slot 1 = fetch
    words = [clause & 0xffffffff, clause >> 32, 0] + [w for x in code for w in x]
    table = const_table(consts, '>'); table_at = 28; struct_at = table_at + 4 + len(table)
    desc = struct.pack('>6I', 0, 4 * len(words), 0, 0xff00, 0, 0) + struct.pack('>3I', 0, 1, 0) + struct.pack('>I', 1)   # one element
    head = struct.pack('>7I', 0x102A1101, struct_at + len(desc), 0, 0, table_at, 0, struct_at)
    return head + struct.pack('>I', len(table)) + table + desc + struct.pack('>%dI' % len(words), *words)


def drm(sections, endian):
    """a decompressed DRM: header (version 22, no names), section table, then data of each section (no relocations)"""
    e = '>' if endian == 'be' else '<'
    out = bytearray(struct.pack(e + '6i', 22, 0, 0, 0, 0, len(sections)))
    for t, sid, data in sections: out += struct.pack(e + 'iBBHIII', len(data), t, 0, 0, 0, sid, 0xffffffff)
    for t, sid, data in sections: out += data
    return bytes(out)


class Arc:
    """an archive of one PC DRM (CDRM, little endian) under the name hash 0x1234, and of the game's shader libraries"""
    def __init__(self, raw, shaderlib=None):
        self.b = {0x1234: I.cdrm_encode(raw)}
        if shaderlib: self.b[I.crc(I.PC_SHADERLIB[1])] = I.cdrm_encode(shaderlib)
    def read_hash(self, h, spec): return self.b.get(h)


def xvs_checks(check):
    """4. the Xbox vertex shaders translated at install time"""
    consts = [('WorldViewProject', 0, 1), ('MaterialParams', 1, 1)]
    refused, good = xenos_vs(consts, fetch_opcode=1), xenos_vs(consts)                 # number 0: a texture fetch, no translation
    raw_be = drm([(9, 300, raw_lib(0, [(refused, bytes(8)), (good, bytes(8))], '>')[0])], 'be')
    check(I.xbox_vs_blobs(raw_be) == [refused, good], 'xbox_vs_blobs lists the vertex shaders of the Xbox DRM in file order')
    dcl = ins(0x1f, 0x80000000, 0x900f0000)
    tables = [[('World', 4, 4)], [('WorldViewProject', 40, 4), ('MaterialParams', 25, 6)]]
    pcs = [shader(table_comment(t), dcl) for t in tables]
    lib, offs = raw_lib(0, [(b, bytes(8)) for b in pcs]); pc = drm([(9, 100, lib)], 'le'); arcs = {'bigfile.000': Arc(pc, pc)}
    rows = [['bigfile.000', 0x1234, 0xffffffff, 100, o, hashlib.md5(b).hexdigest()] for o, b in zip(offs, pcs)]
    regs = I.vs_registers(arcs)
    check(regs.get('World') == 4 and len(regs) == 1, "vs_registers reads the player's shader libraries as far as it is asked (%s)" % regs)
    xvs = SR.xvs_pool(raw_be, regs)
    check([k for k, v in xvs] == [1] and dict(regs) == dict(World=4, WorldViewProject=40, MaterialParams=25),
          'the shader the translator refuses is left out, the other keeps its number (registers now %s)' % regs)
    check(regs.get('Unknown') is None and I.vs_registers({'bigfile.000': Arc(pc)}) is None, 'an unknown constant and a missing library give None')
    v, code, end = I.sm3_instrs(xvs[0][1]); ops = [x[0] & 0xffff for x in code]
    check(v == VS and 0x0d in ops and 0x12 in ops and 0x58 not in ops, "vs_3_0 with sge + lrp instead of the pixel shaders' cmp (%s)" % ops)
    check(any(x[0] & 0xffff == 5 and x[3] & 0x7ff == 40 for x in code), 'the constant is on the PC register')
    mul = next(x for x in code if x[0] & 0xffff == 5)
    e1 = shader(*map(list, code[:-1]), [mul[0], mul[1], mul[2], mul[3] ^ 3], list(code[-1]))   # one more instruction, on another register
    port = raw_lib(0, [(e1, I.shdr_hash(e1, 0))])[0]; raw = drm([(9, 200, port)], 'le')
    q0, st0 = SR.plan(raw, {200}, [], rows, pcs, raw_be)
    q, st = SR.plan(raw, {200}, [], rows, pcs, raw_be, None, xvs)
    check(SR.glue_bytes(q0) > 0 and 'xvs' not in q0 and SR.glue_bytes(q) == 0 and st['xvs'] == 1,
          'glue without the translated pool %d, with it %d' % (SR.glue_bytes(q0), SR.glue_bytes(q)))
    check(q.get('xvs') == [1] and not q['pc'], 'the kit names shader 1 of the Xbox DRM and nothing else (%s)' % q.get('xvs'))
    b, why = I.shdr_aux(dict(shdr=q), arcs, raw_be)
    check(b == port, 'shdr_aux translates it and rebuilds the library byte for byte (%s)' % why)
    b, why = I.shdr_aux(dict(shdr=q0), arcs, raw_be)
    check(b == port, 'a recipe of an older kit (no xvs) still gives the library (%s)' % why)
    no_names = {'bigfile.000': Arc(pc, drm([(9, 100, raw_lib(0, [(pcs[0], bytes(8))])[0])], 'le'))}
    for what, nums, a, text in (('a number the DRM does not have', [2], arcs, 'Xbox vertex shader'),
                                ('a shader the translator refuses', [0], arcs, 'Xbox vertex shader'),
                                ('a PC library without the constants', [1], no_names, 'Xbox vertex shader'),
                                ('a PC archive without the library', [1], {'bigfile.000': Arc(pc)}, 'shaderlib.drm missing')):
        b, why = I.shdr_aux(dict(shdr=dict(q, xvs=nums)), a, raw_be)
        check(b is None and text in (why or ''), '%s is refused (%s)' % (what, why))
    check('xvs' in I.KNOWN_AUX, "this installer knows 'xvs' (an older one stops at the unknown patch source)")


def wide_checks(check):
    """5. register type and modifier changed only where nothing closer is there"""
    PS = 0xFFFF0300; CONST, TEMP, NEG = 0xa0e40000, 0x80e40000, 0x01000000
    def ps(*instrs): return struct.pack('<%dI' % (2 + sum(map(len, instrs))), PS, *[t for x in instrs for t in x], I.SM3_END)
    add = ins(0x02, 0x800f0000, CONST | 1, TEMP | 2)                                     # add r0, c1, r2
    port_add = ins(0x02, 0x800f0003, TEMP | 1, (TEMP | 4) + NEG)                         # add r3, r1, -r4
    donors = [ps(add), ps(add, ins(0x02, 0x800f0000, TEMP | 9, (TEMP | 9) + NEG))]
    rows = [['bigfile.000', 0x1234, 0xffffffff, 100, k, hashlib.md5(b).hexdigest()] for k, b in enumerate(donors)]
    e = ps(port_add); port = raw_lib(1, [(e, I.shdr_hash(e, 0))])[0]; raw = drm([(9, 200, port)], 'le')
    q, st = SR.plan(raw, {200}, [], rows[:1], donors[:1])
    op = q['libs'][0]['entries'][0]['rec']['ops']
    check(st['glue'] == 0 and st['changed'] == 1 and [k for k, x in op[0][3]] == [1, 2, 3], 'another register type and a sign: changed, not stored (%s)' % op)
    check(I.shdr_blob(dict(v=PS, ops=op), [I.sm3_instrs(donors[0])[1]]) == e, 'the installer rebuilds that shader byte for byte')
    q, st = SR.plan(raw, {200}, [], rows, donors)
    op = q['libs'][0]['entries'][0]['rec']['ops']
    check(st['glue'] == 0 and q['pc'] == rows[1:] and op[0][1:3] == [0, 1], 'the counterpart with the same types comes first (%s)' % op)
    idx = SR.pc_instr_index([ps(ins(0x01, 0x800f0000, CONST)), donors[0]])
    q, st = SR.plan_more(raw, {200}, [], [], [], idx, [None, rows[0]], lambda rr: [donors[0]])
    check(st['glue'] == 0 and q['pc'] == rows[:1], 'plan_more finds the PC shader with such a counterpart (%s)' % q['pc'])


def main():
    fails = []
    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)
    xvs_checks(check)
    wide_checks(check)
    dcl = [ins(0x1f, 0x80000000, 0x900f0000 + k) for k in range(3)]                 # dcl_position v0..v2
    body = [ins(0x04, 0xc00f0000 + k, 0x90e40000, 0xa0e40000 + k, 0x90e40001) for k in range(4)]   # mad oPos..
    pa = shader(*dcl, *body[:3], tail=b'\xaa' * 8)       # PC shader A with 8 bytes after its end token
    pb = shader(dcl[0], body[3], ins(0x01, 0x800f0001, 0xa0e40007))
    ha, hb = bytes(range(8)), bytes(range(8, 16))
    pclib, poffs = raw_lib(0, [(pa, ha), (pb, hb)])
    arcs = {'bigfile.000': Arc(drm([(9, 100, pclib)], 'le'))}
    rows = [['bigfile.000', 0x1234, 0xffffffff, 100, o, hashlib.md5(b).hexdigest()] for o, b in zip(poffs, (pa, pb))]
    hs = []
    blobs, why = I.pc_shader_list(rows, arcs, hs)
    check(blobs == [pa, pb] and hs == [ha, hb], 'pc_shader_list reads vertex shaders and their entry hashes (%s)' % why)
    ent = {}
    for r, b, h in zip(rows, (pa, pb), (ha, hb)):
        for k in K.entry_keys(b): ent.setdefault(k, {}).setdefault(h.hex(), r)
    pch = lambda b, h: ent.get(hashlib.md5(b).hexdigest(), {}).get(h.hex())
    e1 = shader(*dcl, *body[:2], body[3], ins(0x01, 0x800f0001, 0xa0e40007))         # A's start + B's end, other order
    e2 = shader(*dcl, *body[:3])                                                         # A cut after its end token
    e3 = shader(dcl[0], ins(0x02, 0xe00f0000, 0x80e40001, 0xa0e4002a))                  # 'add' no pool holds
    e4 = shader(dcl[1], body[1])
    h1 = I.shdr_hash(e1, 5, SR.HASH_RULES[1]); h3 = b'\x55' * 8; h4 = I.shdr_hash(e4, 2)
    port, offs = raw_lib(0, [(e1, h1), (e2, ha), (e3, h3), (e4, h4)])
    raw = drm([(9, 200, port)], 'le')
    q, st = SR.plan(raw, {200}, [], rows, blobs, b'', pch)
    check(q is not None and st['libs'] == 1 and st['libs_failed'] == 0, 'the library is planned (%s)' % st)
    if q is None:
        print('%d checks failed' % len(fails)); return 1
    E = q['libs'][0]['entries']
    check(E[0].get('rule') == 0 and E[0].get('salt') == 5 and q.get('rules') == [SR.HASH_RULES[1]],
          'hash of shader 1 by the tu_vs prefix, salt 5 (%s, rules %s)' % ({k: E[0].get(k) for k in ('salt', 'rule')}, q.get('rules')))
    check(E[1].get('hpc') == 0 and q.get('pch') == [rows[0]], 'hash of shader 2 = the PC entry it was cut from (%s)' % E[1].get('hpc'))
    check(E[2].get('hash') == h3.hex(), 'an unknown hash is stored')
    check(E[3].get('salt') == 2 and 'rule' not in E[3], 'the xenos2sm3 prefix needs no rule (%s)' % E[3])
    glue = SR.glue_bytes(q); want = 4 * len(ins(0x02, 0, 0, 0)) + 8
    check(glue == want, 'glue = the one instruction no pool holds + the stored hash (%d, expected %d)' % (glue, want))
    check(st['hash_rule'] == 1 and st['hash_pc'] == 1 and st['hashes_stored'] == 1, 'stats count the hash kinds (%s)' % st)
    raw_be = drm([], 'be')
    b, why = I.shdr_aux(dict(shdr=q), arcs, raw_be)
    check(b == port, 'shdr_aux rebuilds the library byte for byte (%s)' % why)
    bad = copy.deepcopy(q); bad['pch'][0][5] = '0' * 32
    b, why = I.shdr_aux(dict(shdr=bad), arcs, raw_be)
    check(b is None and 'differs' in (why or ''), 'a PC entry with other bytes is refused (%s)' % why)
    bad = copy.deepcopy(q); bad['rules'] = [SR.HASH_RULES[0]]
    b, why = I.shdr_aux(dict(shdr=bad), arcs, raw_be)
    check(b is None and 'differ' in (why or ''), 'a recipe with a wrong hash rule fails the md5 check (%s)' % why)
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
