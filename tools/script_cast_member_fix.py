"""Member offsets of cast-then-access code in converted DLC scripts (2026-12-01, workspace notes; crash tru+0x3b35de
in the DLC 2 machine room after the script line "Machine power turned off").

Fault: a DLC script class whose super chain grew on the PC is re-laid by dlc_generic.script_rebase (root size, own
member offsets, sfi, and the member operands of its OWN code: ops 0x0c / 0x0f / 0x10). Code of OTHER scripts that
reaches a member of such a class through a cast keeps the Xbox offset:

    op7e <script T>      cast the object on the stack to class T
    op13 / op14 / op15 X load / address member X of that object ([[obj]+0xc] + X)

In dlc2_machine_room the switch class 25894 (base 16787 -> PC 12424: Xbox 108 B, PC 120 B) has its stickybool at
Xbox +108, PC +120; the room script reads it with `op7e 25894; op14 0x6c; op65 stickybool get` -> the native
0x7b6220 / sticky getter 0x7b35a0 takes the 'animation' member of the PC base class as a sticky (store pointer +8,
index +0xc) -> access violation.

Rule: X is the offset of one member of T's class chain (level = T, its super, ...; index in that class's member
list). X_pc = the offset of the member with the same level and index in T's PC class chain (same chain length and the
same member count at that level, else by name as below; no match = not touched). The PC chain of a DLC target is its
copy in the same PC DRM, then its supers in that DRM, then the PC base store (resident / base-game scripts).
Only words whose PC operand is still the Xbox operand are changed; a PC operand that is neither is NOT PAIRED.
Base classes re-authored on the PC (other member count at a level) are matched by the member's name Symbol, but only
through a proven Xbox -> PC Symbol pair (proven_sym: learned map, plus Symbol twins / placeholder evidence where
dlc_generic.DlcIds has them); a Symbol DlcIds.sym would have to guess makes the operand unprovable, never written.

All member paths (2026-12-01, workspace notes; handlers read through the jump table
0x57e52c): the member ops of ANOTHER object are op11 u8 / op12 u16 / op13 u32 / op14 address / op15 u32
(`[[obj]+0xc] + X`, 0x57cfcf / 0x57cffa / 0x57d029 / 0x57d04b / 0x57d06d); the member ops of the RUNNING object are
op0c u8 / op0d u16 / op0e u32 / op0f address / op10 u32 (`[self data] + X`, 0x57cf68 / 0x57cf82 / 0x57cf9e /
0x57cfb8; op0e and op10 share 0x57cf9e). T of an other-object op = the instruction before it: op7e T (cast), an own
u32 push op0c..op10 N (declared type of own member N), or op13 / op15 N (declared type of member N of the previous
object). In the base pairs nothing else precedes a member op (locals, arguments, return values and array elements
are always cast with op7e first). T of an own op = the running script. dlc_generic.script_rebase shifts op0c / op0f /
op10 only (not op0d / op0e); this tool checks every own op as well.

Base proof (`--selftest`): every member op of the base Xbox / PC script pairs (generic_store, same length): the PC
operand must equal the rule's offset. Exit 0 only when 0 are wrong, 0 untyped and at least one pair moves.

Modes (from the repository root; read-only except `fix`):
  python -I tools/script_cast_member_fix.py --selftest
        base proof over the base-game Xbox / PC script pairs (needs work/generic/store.pkl from the conversion)
  python -I tools/script_cast_member_fix.py check PC.drm [PC.drm ...]
        every member operand of every script in the DRMs against the rule; exit 1 when a word is wrong or not paired
  python -I tools/script_cast_member_fix.py fix OUTDIR PC.drm [PC.drm ...]
        writes repaired copies of the DRMs with wrong words to OUTDIR (never over the source)
  check and fix run the base proof first and stop when it fails.
  The Xbox original of each file is found by its name (convert_dlc.raw_dlc; set TRUDLC_PACK_FIRST=pack11 for DLC 2).
"""
import sys, os, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW, drm_reloc as R

CAST = 0x7e
MEMBER_OPS = (0x11, 0x12, 0x13, 0x14, 0x15)      # member of the object on the stack (u8 / u16 / u32 / address / u32)
OWN_OPS = (0x0c, 0x0d, 0x0e, 0x0f, 0x10)         # member of the running object (u8 / u16 / u32 / address / u32)
OBJ_OWN = (0x0c, 0x0d, 0x0e, 0x10)               # own member pushes that can feed a member op (value, not address)
OBJ_CHAIN = (0x13, 0x15)                         # other-object u32 loads that can feed a member op
EXTRA_WORDS = {0x02: 1, 0x05: 1, 0x34: 1, 0x65: 1, 0x66: 1, 0x67: 2, 0x68: 1, 0x69: 1, 0x6a: 1, 0x6b: 1, 0x77: 1,
               0x7e: 1}                          # script_conv.Walk.EXTRA plus op02 (float literal)
SYM = 100                                        # generic_learn.SYM: pseudo id type of script Symbols
_ST = None


def store():
    global _ST
    if _ST is None:
        import generic_store, dlc_generic as DG
        st = generic_store.load()
        _ST = (st, DG.DlcIds(st, None))
    return _ST


def _dm_type(d, a, E, it, ids):
    """script id of a DataMember's declared type (DataType union +8: id reference, or Compound {ScriptType, sub}), or
    None"""
    if a + 12 > len(d): return None
    if ids.get(a + 8) == 8: return struct.unpack_from(E + 'I', d, a + 8)[0]
    if struct.unpack_from(E + 'I', d, a)[0] & 0x80:
        t = it.get(a + 8)
        if t is not None and ids.get(t) == 8 and t + 4 <= len(d): return struct.unpack_from(E + 'I', d, t)[0]
    return None


def layout_typed(d, rl, e):
    """(super script id or None, [(own member offset, name Symbol, declared type script id or None)])"""
    E = '>' if e == 'be' else '<'
    if len(d) < 0x30: return None, []
    rel = R.parse(rl, e)
    it = dict(rel.internal); ids = rel.id_offsets()
    sup = struct.unpack_from(E + 'I', d, 0x18)[0] if ids.get(0x18) == 8 else None
    mem = []
    t = it.get(0x2c)
    if t is not None and t >= 4:
        for k in range(struct.unpack_from(E + 'I', d, t - 4)[0]):
            a = t + 20 * k
            if a + 20 > len(d): break
            mem.append(struct.unpack_from(E + 'HH', d, a + 12) + (_dm_type(d, a, E, it, ids),))
    return sup, mem


def layout(d, rl, e):
    """(super script id or None, [(own member offset, name Symbol)]) of one script section"""
    sup, mem = layout_typed(d, rl, e)
    return sup, [m[:2] for m in mem]


def chain(sid, getters, e, limit=32, typed=False):
    """[[(own member offset, name Symbol)] per level, T first]; None when a level cannot be found"""
    out = []; seen = set()
    while sid and sid not in seen and len(out) < limit:
        seen.add(sid)
        q = None
        for g in getters:
            q = g(sid)
            if q is not None: break
        if q is None: return None
        sup, mem = layout_typed(q[0], q[1], e)
        out.append(mem if typed else [m[:2] for m in mem])
        sid = sup
    return out


class Chains:
    """cached class chains of one platform; getters = [sid -> (data, reloc) or None, ...]"""
    def __init__(self, getters, e):
        self.g, self.e, self.c = getters, e, {}

    def typed(self, sid):
        if sid not in self.c: self.c[sid] = chain(sid, self.g, self.e, typed=True)
        return self.c[sid]

    def plain(self, sid):
        q = self.typed(sid) if sid is not None else None
        return None if q is None else [[m[:2] for m in mem] for mem in q]

    def member_type(self, sid, off):
        q = self.typed(sid) if sid is not None else None
        for mem in q or ():
            for m in mem:
                if m[0] == off: return m[2]
        return None


def proven_sym(ids):
    """Xbox Symbol -> PC Symbol only where the DlcIds in use holds a proven pair, else None (never a guess). Proven:
    the learned Symbol map (base[SYM], from the base Xbox / PC pairs) and, where that DlcIds has them, the Symbol twins
    (sym_twins) and the placeholder evidence (sym_placeholder), both taken from the base script pairs. Not used:
    DlcIds.sym's interpolation, neighbour guess, DLC-new shift and calibration entries - a guessed name that equals
    another PC member's name would give a wrong offset (class 13962 without twins: 1 wrong, 3 unprovable)."""
    tables = [ids.base.get(SYM, {})] + [getattr(ids, k, None) or {} for k in ('sym_twins', 'sym_placeholder')]

    def exact(xs):
        for t in tables:
            if xs in t: return t[xs]
        return None
    return exact


def map_member(xc, pc, xo, sym):
    """PC offset of the member at Xbox offset xo: same level, same index when the level has the same member count on
    both platforms, else the one PC member of that level whose name Symbol = sym(Xbox name Symbol) (classes
    re-authored on the PC; sym = proven_sym(ids): None for a Symbol without a proven pair). None = not provable (no
    exact member, other chain shape, name not proven or not unique)"""
    if xc is None or pc is None or len(xc) != len(pc): return None
    for lv, mem in enumerate(xc):
        offs = [m[0] for m in mem]
        if xo not in offs: continue
        k = offs.index(xo)
        if len(pc[lv]) == len(mem): return pc[lv][k][0]
        want = sym(mem[k][1])
        if want is None: return None
        hit = [m[0] for m in pc[lv] if m[1] == want]
        return hit[0] if len(hit) == 1 else None
    return None


def code_arrays(d, rel):
    """[(code start, word count)] of the functions (root +0x38, Function +0x18) of one big-endian script"""
    it = dict(rel.internal)
    def arr(o):
        t = it.get(o)
        if t is None or t < 4 or t > len(d): return None, 0
        return t, struct.unpack_from('>I', d, t - 4)[0]
    out = []
    t, n = arr(0x38)
    for k in range(n if t else 0):
        a = t + 28 * k
        if a + 28 > len(d): break
        ct, cn = arr(a + 0x18)
        if ct is not None and ct + 4 * cn <= len(d): out.append((ct, cn))
    return out


def accesses(xd, rel, own, member_type):
    """[(offset of the member op, Xbox class id T or None, member op, Xbox operand, path)] of one big-endian script;
    own = its Xbox script id, member_type(T, offset) = declared type of that member of T's Xbox chain. path = 'own',
    'cast', 'self' (an own member pushed before), 'chain' (op13 / op15 before) or 'op<xx>' (anything else: untyped)"""
    ids = rel.id_offsets()
    out = []
    for ct, cn in code_arrays(xd, rel):
        prev = None; prev_t = None; j = 0
        while j < cn:
            o = ct + 4 * j
            w = struct.unpack_from('>I', xd, o)[0]; op, arg = w >> 24, w & 0xffffff
            x = EXTRA_WORDS.get(op, 0)
            t = None
            if op in OWN_OPS:
                out.append((o, own, op, arg, 'own'))
                if op in OBJ_OWN: t = member_type(own, arg)
            elif op in MEMBER_OPS:
                if prev == CAST:
                    path, ty = 'cast', (struct.unpack_from('>I', xd, prev_o + 4)[0] if ids.get(prev_o + 4) == 8 else None)
                elif prev in OBJ_OWN:
                    path, ty = 'self', prev_t
                elif prev in OBJ_CHAIN:
                    path, ty = 'chain', prev_t
                else:
                    path, ty = 'op%02x' % (prev if prev is not None else 0xff), None
                if path != 'cast' and ty is None and path in ('self', 'chain'): path += '?'
                out.append((o, ty, op, arg, path))
                if op in OBJ_CHAIN and ty is not None: t = member_type(ty, arg)
            prev, prev_o, prev_t = op, o, t
            j += 1 + x
    return out


def _sec(stmap, t):
    def g(sid):
        q = stmap.get((t, sid))
        return None if q is None else (q['data'], q['reloc'])
    return g


def selftest():
    st, ids = store()
    XC, PC = Chains([_sec(st['xb_store'], 8)], 'be'), Chains([_sec(st['pc_store'], 8)], 'le')
    c = collections.Counter(); per = collections.Counter(); bad = []; sym = proven_sym(ids)
    for (t, x), xb in st['xb_store'].items():
        if t != 8 or len(xb['data']) < 0x54: continue
        pc = st['pc_store'].get((8, ids.base[8].get(x)))
        if pc is None or len(pc['data']) != len(xb['data']): continue
        rel = R.parse(xb['reloc'], 'be')
        for o, tx, op, xo, path in accesses(xb['data'], rel, x, XC.member_type):
            per[path] += 1
            if tx is None: c['untyped'] += 1; bad.append((x, o, -1, xo, -1, -1)); continue
            tp = ids.base[8].get(tx)
            want = map_member(XC.plain(tx), PC.plain(tp), xo, sym)
            if want is None: c['unprovable'] += 1; continue
            pw = struct.unpack_from('<I', pc['data'], o)[0]
            if pw >> 24 != op: c['op_differs'] += 1; continue
            c['pairs'] += 1
            if want != xo: c['moved'] += 1
            if (pw & 0xffffff) == want: c['ok'] += 1
            else:
                c['wrong'] += 1; bad.append((x, o, tx, xo, pw & 0xffffff, want))
    ok = c['wrong'] == 0 and c['untyped'] == 0 and c['moved'] > 0
    lines = ['member base proof: %s; paths %s' % (dict(sorted(c.items())), dict(sorted(per.items())))]
    lines += ['  WRONG / UNTYPED script %d +0x%x type %d Xbox %d PC %d rule %d' % b for b in bad[:20]]
    return ok, lines


_PROVEN = None


def proven():
    global _PROVEN
    if _PROVEN is None: _PROVEN = selftest()
    return _PROVEN


def fix_drm(XD, cur):
    """(new DRM object or None, changes, unexpected); XD = the Xbox original (drm_write.Drm, big endian), cur = PC bytes.
    changes / unexpected: (PC script id, offset, cast target, Xbox operand, PC operand, rule operand)"""
    st, ids = store()
    PD = DW.read(cur, 'le'); ids.local = {}
    xloc = {s.id: (s.data, s.reloc) for s in XD.sections if s.type == 8}
    ploc = {s.id: (s.data, s.reloc) for s in PD.sections if s.type == 8}
    XC = Chains([xloc.get, _sec(st['xb_store'], 8)], 'be')
    PC = Chains([ploc.get, _sec(st['pc_store'], 8)], 'le')
    pool = collections.defaultdict(list)
    for o in PD.sections: pool[o.type, o.id].append(o)
    changes, unexpected = [], []; sym = proven_sym(ids)
    for s in XD.sections:
        if s.type != 8 or len(s.data) < 0x54: continue
        lst = pool.get((8, ids(8, s.id)))
        if not lst: continue
        o = lst.pop(0)
        if len(o.data) != len(s.data): continue
        hits = accesses(s.data, R.parse(s.reloc, 'be'), s.id, XC.member_type)
        if not hits: continue
        b = bytearray(o.data)
        for off, tx, op, xo, path in hits:
            if tx is None: unexpected.append((o.id, off, -1, xo, -1, -1)); continue
            want = map_member(XC.plain(tx), PC.plain(ids(8, tx)), xo, sym)
            if want is None: continue
            pw = struct.unpack_from('<I', b, off)[0]
            if pw >> 24 != op:
                # op00 = line marker / nop: a call sequence neutralised on purpose (step achievement,
                # tools/script_missing_native_fix.py) - no member access left
                if pw >> 24 == 0: continue
                unexpected.append((o.id, off, tx, xo, pw, want)); continue
            got = pw & 0xffffff
            if got == want: continue
            if got != xo: unexpected.append((o.id, off, tx, xo, got, want)); continue
            struct.pack_into('<I', b, off, (op << 24) | (want & 0xffffff))
            changes.append((o.id, off, tx, xo, got, want))
        if bytes(b) != o.data: o.data = bytes(b)
    return (PD if changes else None), changes, unexpected


def _xbox(path):
    from convert_dlc import raw_dlc
    from drm import cdrm_decode
    raw, _ = raw_dlc(os.path.basename(path))
    if raw is None: return None
    return DW.read(cdrm_decode(raw, 'be'), 'be')


def main(argv):
    if not argv: print(__doc__); return 2
    if argv[0] == '--selftest':
        ok, lines = selftest()
        print('\n'.join(lines)); print('selftest', 'OK' if ok else 'FAILED')
        return 0 if ok else 1
    mode = argv[0]
    if mode == 'fix':
        out_dir, files = argv[1], argv[2:]
    elif mode == 'check':
        out_dir, files = None, argv[1:]
    else:
        print(__doc__); return 2
    ok, lines = proven()
    print(lines[0])
    if not ok: print('\n'.join(lines)); print('base proof FAILED - nothing checked'); return 1
    total = wrong = 0
    for p in files:
        XD = _xbox(p)
        if XD is None: print('%s: no Xbox original - skipped' % p); continue
        cur = open(p, 'rb').read()
        new, changes, unexpected = fix_drm(XD, cur)
        total += 1
        for c in changes:
            print('  %s script %d +0x%x type %d Xbox %d PC %d -> %d' % ((os.path.basename(p),) + c))
        for u in unexpected:
            print('  %s NOT PAIRED script %d +0x%x type %d Xbox %d PC %d rule %d' % ((os.path.basename(p),) + u))
        print('%s: %d words wrong, %d not paired' % (os.path.basename(p), len(changes), len(unexpected)))
        wrong += len(changes) + len(unexpected)
        if out_dir and new is not None:
            data = new.write('le')
            if cur[:4] == b'CDRM': data = DW.cdrm_encode(data, 'le')
            q = os.path.join(out_dir, os.path.basename(p))
            if os.path.abspath(q) == os.path.abspath(p): print('refusing to overwrite the source'); return 1
            os.makedirs(out_dir, exist_ok=True)
            open(q, 'wb').write(data)
            print('  written %s' % q)
    print('files %d, words wrong or not paired %d' % (total, wrong))
    return 1 if (mode == 'check' and wrong) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
