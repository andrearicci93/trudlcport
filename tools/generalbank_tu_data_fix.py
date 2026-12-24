"""Generalbank title-update data: four additions of the Xbox title update (TU) to `generalbank.drm` that the PC
generalbank lacks. generalbank.drm is a base-game file, but the port rewrites it (the DLC needs TU content in it), so
the TU values belong into the file the game loads. Every rule reads its values from the player's own Xbox archives
at run time (TitleUpdate.000 minus the retail layer); nothing is typed in. Each rule is proven on the base game
(`proof`, pinned counts) and every write is proven (only the planned section changes, only in the planned way,
re-plan 0).

Rules (applied in this order by `fix`, all only on generalbank.drm; without --rules the first three):
  inputmap    input action map (Xbox DTP 48, PC DTP 47): {u32 binding count, u32 -> bindings, u32 source count,
              u32 -> sources}; a binding is 4 bytes {action, set, source A, source B (0xff = none)}, a source a
              0x18-byte record {u8, u8, u16 code, 5 x u32}. The TU's DTP 48 = the retail DTP 48 + 6 bindings, all in
              set 17 (Lara): actions 141 / 142 / 143 / 145 / 146 / 147 from sources 32 / 3 / 2 / 33 / 2 / 3. The PC
              map is PC-authored (167 bindings, 63 sources) and has none of them, so these action records never see
              the pad. Fix: the TU-only bindings (TU DTP 48 minus retail DTP 48, in TU order) are appended after the
              PC's last binding (PC binding indices stay), the source records move up, the internal pointer +0x0c
              follows, the count +0x00 grows. Refused when a source they use has another descriptor on the PC (all
              0x18 bytes, field by field), when the PC map has another layout, when only some of them are there, or
              when another section holds an external pointer into the map DTP.
  playerlist  GlobalInfo player object list (DTP 2 +0xf0 = GlobalInfo, +4 -> {u16 count; pad; +4 -> u16 ids}): the
              TU list = the retail list (28 ids, objects 8..35) + 857 doppelganger_casual (the DLC 2 player); the PC
              list = the retail list. Fix: a new id block (PC ids + TU-only ids, u16, padded to 4 bytes) at the end
              of DTP 2; the list pointer (+4, an internal relocation) moves to it and the count becomes the TU count.
              The old block stays as unused bytes, so no other pointer and no external relocation into DTP 2 changes.
              Refused when the PC list is not the retail list, the TU list does not start with it, or a TU-only id
              names another object in the PC object list (DLC ids >= 822 keep their Xbox id, tools/objlists.py).
  tailoring   mission screen script (TU script 134 = PC script 104, function 9, branch "no game in progress": main
              menu -> DLC -> level -> yes): the TU prints 'Resetting player tailoring to Medium difficulty.' (corebase
              f7) and calls the five player adjustment setters (native script uiexperienceadjustmentmenu f6..f10, PC
              exe 0x6e75a0 .. 0x6e76a0: EnemyHP, AmmoAdj, PlayerHP, SavingGrabAdj, fifth value) with 1 between the
              internal call (op68) and the level test (op0e); the retail Xbox and the PC script have no such calls, so
              a lowered step survives a DLC start from the menu (enemy health on Easy = half the DLC 2 thralls' hit
              points). Fix: the TU block (op00 line markers dropped) is translated word by word into a block appended
              to PC script 104, reached from the line marker right after f9's only op68 (now an op63; the marker is
              the block's first word) and jumping on to the level test. Call targets are mapped by their native name
              (TU and PC script with the same native, same function offset); the TU's member of the native type (no
              init) becomes a new PC member at the next free instance offset, its entry copied from the PC member
              that pairs with the TU member of another TU script (same type, TU name, member index, instance offset),
              so the PC name comes from the PC file; members and dependencies are re-homed (appended copies, root
              pointers +0x2c / +0x48 follow), the dependency list gets the native type as the TU's does, the
              instance size grows by the member, f9's stackSize = max(PC, TU). Refused when the TU block is not
              exactly print + five calls between op68 and op0e, the PC f9 has not exactly one op68 followed by a line
              marker and the level test, a target has no unique PC native, the member pair is not unique, or the PC
              script already holds part of it.
  camera      (only with --rules camera; build step B319_camdtp) the TU's camera settings of the doppelganger: DTP 21237
              (Lara camera, TU GlobalInfo +0x14c), 21238 (combat camera, +0x150) and 22194 (86 curve / position
              records both reference by id). The TU picks 21237 / 21238 while the doppelganger flag is set, and only
              21237 has per-mode values for the climbing modes 60..63 (mode 61 = hanging on a rock vein); the PC and
              retail Xbox generalbank and every DLC pack lack all three, and no PC file uses these ids. The exe reads
              them only with chain stage 52 `veincam`; without that stage the sections are loaded and unused. Fix: the
              three converted sections appended at the end of the file (TU order), every other section byte-equal.
              Word forms from the base pairs retail Xbox 21 / PC 20 and 22 / PC 21 (same size): a TU word aligned with
              the retail twin (word LCS) takes the PC twin's bytes; single-byte words b000000 keep their bytes; the
              rest swaps as u32; id references 31 / 21 / 22 -> 30 / 20 / 21, 22194 kept; 22194: per record u16 pair
              (+0), 64-byte u8 LUT (+0x20, monotone), u8 (+0x68), the rest u32; relocations as the TU's, little
              endian. Refused when one of the ids is already in the file with other bytes (or only some of them), when
              DTP 20 / 21 / 30 is not the PC base one, or a word has no known form.

Inputs (all produced by the repository's own tools):
  Xbox generalbank  tools/locals.py SRC 'tu' (TitleUpdate.000) and 'xbase' / 'xbase2' (retail), read with
                    chunkdoll_record_fix.load_named
  PC base           SRC 'pcpatch' / 'pcbig' (for `proof`; rule camera also in `scan` / `fix`: the PC twins DTP 20 / 21)
  object lists      objlists.LISTS (xboxtu_objectlist.txt, pc_objectlist.txt) and the tree's tr8/pc-w/objectlist.txt
                    (a later tree wins; without one, the list objlists.merge() builds)

Modes (from the repository root; read-only except `fix`):
  python -I tools/generalbank_tu_data_fix.py proof [--rules a,b] [--report R.json]
        base proof of every rule: exit 1 when a pinned count differs or the base contradicts a rule
  python -I tools/generalbank_tu_data_fix.py scan TREE[,TREE2] [--rules a,b] [--report R.json]
        what a fix would add to the tree's generalbank.drm (nothing written); exit 0 = nothing, 1 = something to
        add, 2 = no generalbank.drm, an input not readable or a rule refused the file
  python -I tools/generalbank_tu_data_fix.py fix TREE OUT_DIR [--rules a,b]
        the rules one after another; the changed generalbank.drm goes to OUT_DIR/<relative path> (each write proven),
        then the written file is re-scanned; exit 1 when the re-scan still finds something or a proof failed
Library: fix_drm(rule, raw, X, po) -> (new raw or None, info); xbox_inputs() -> X; proven(rule) -> (ok, lines).
"""
import sys, os, struct, collections, json, io, contextlib, hashlib, difflib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW
import objlists as OL

RULES = ('inputmap', 'playerlist', 'tailoring', 'camera')
DEFAULT_RULES = ('inputmap', 'playerlist', 'tailoring')   # without --rules; camera only by name (build step B319)
GB = 'generalbank.drm'
MAP_XBOX, MAP_PC = 48, 47                   # input action map DTP: Xbox / PC id
GI = 0xf0                                   # GlobalInfo in DTP 2
TU_LIST = 'xboxtu_objectlist.txt'
PC_LIST = 'pc_objectlist.txt'
TREE_LIST = os.path.join('tr8', 'pc-w', 'objectlist.txt')
PROOF_EXPECT = {
    # TU DTP 48 = retail + 6 bindings (retail order kept), all in set 17; TU and retail sources equal (34); the PC base
    # map (167 bindings, 63 sources) has none of the 6, and the 4 sources they use have the TU descriptor on the PC
    'inputmap': {'contra': 0, 'TU bindings': 145, 'retail bindings': 139, 'TU only': 6, 'TU only set 17': 6,
                 'retail order kept': 1, 'sources TU': 34, 'sources retail': 34, 'sources TU = retail': 1,
                 'PC bindings': 167, 'PC sources': 63, 'TU only on PC': 0, 'sources used': 4,
                 'sources used equal on PC': 4},
    # TU list = retail list + 857; the PC base list = the retail list; 857 is a DLC object (not in the PC base list,
    # so tools/objlists.py keeps its id)
    'playerlist': {'contra': 0, 'TU ids': 29, 'retail ids': 28, 'TU starts with retail': 1, 'TU only': 1,
                   'TU only named': 1, 'TU only kept by objlists': 1, 'PC base ids': 28, 'PC base = retail': 1},
    # TU script 134 f9: print + 5 native calls (18 instructions without markers) between op68 and op0e; the retail
    # Xbox script 134 has neither the text nor a call into the native; the PC base script 104 f9 has the anchor and
    # none of it; the two call scripts (corebase, uiexperienceadjustmentmenu) and the member type map to unique PC
    # natives, the member pair is unique; the TU f9 needs a larger stack than the PC f9
    'tailoring': {'contra': 0, 'TU block instructions': 18, 'TU block prints': 1, 'TU block native calls': 5,
                  'retail script 134': 1, 'retail text prints': 0, 'retail native calls': 0,
                  'PC anchor (op68, marker, op0e)': 1, 'PC native calls': 0, 'PC text': 0, 'TU call scripts': 2,
                  'TU call scripts mapped': 2, 'member pairs': 1, 'TU stackSize > PC': 1},
    # the three ids only in the TU; the twins of 21237 / 21238 (retail 21 / 22 = PC 20 / 21) have equal sizes; every
    # word of the three has a known form: aligned twin words take the PC twin's bytes, single-byte words keep their
    # bytes, the rest swaps as u32; 22194 = 86 records (u16 pair, 64-byte u8 LUT, u8 at +0x68, the rest u32), every LUT
    # monotone; id references 31 / 21 / 22 -> 30 / 20 / 21, 22194 kept
    'camera': {'contra': 0, 'TU has 21237': 1, 'retail has 21237': 0, 'PC base has 21237': 0, 'TU has 21238': 1,
               'retail has 21238': 0, 'PC base has 21238': 0, 'TU has 22194': 1, 'retail has 22194': 0,
               'PC base has 22194': 0, 'twin 21 / 20 same size': 1, 'twin 22 / 21 same size': 1, '21237 twin words': 978,
               '21237 other words (u32)': 366, '21237 single-byte words': 3, '21237 id references': 51,
               '21237 LUT tables': 0, '21238 twin words': 1117, '21238 other words (u32)': 71, '21238 id references': 60,
               '21238 LUT tables': 0, '22194 u32 words': 780, '22194 u16 words': 86, '22194 u8 words': 1462,
               '22194 LUT tables': 86},
}


class Refused(Exception):
    """the file is not the expected base: nothing is planned or written"""


# ------------------------------------------------------------------------------------------------ shared inputs
def objlist(name):
    return OL.read_objectlist(open(os.path.join(OL.LISTS, name), 'rb').read())


def pc_objectlist(tree):
    """(PC object list, where from): the tree's own tr8/pc-w/objectlist.txt (a later tree wins), else the merged list
    of objlists.merge()"""
    for t in reversed(tree.split(',')):
        p = os.path.join(os.path.abspath(t), TREE_LIST)
        if os.path.exists(p): return OL.read_objectlist(open(p, 'rb').read()), p
    return OL.merge()[0], 'objlists.merge()'


def load_generalbank(kind):
    """decoded generalbank Drm: 'tu' (TitleUpdate.000), 'retail' (layer1 / layer2) or 'pc' (patch / bigfile); or None"""
    import chunkdoll_record_fix as CR
    order, e = {'tu': (('tu',), 'be'), 'retail': (('xbase', 'xbase2'), 'be'), 'pc': (('pcpatch', 'pcbig'), 'le')}[kind]
    return CR.load_named(GB, order, e)[0]


_X = {}


def xbox_inputs():
    """the TU / retail values of both rules, read once: dict(tu_b, tu_s, rt_b, rt_s, tu_list, rt_list)"""
    if not _X:
        T, Rt = load_generalbank('tu'), load_generalbank('retail')
        if T is None or Rt is None:
            raise OSError('generalbank.drm not found in the Xbox archives (TU %s, retail %s)'
                          % ('ok' if T else 'missing', 'ok' if Rt else 'missing'))
        tu_b, tu_s = xbox_map(T)
        rt_b, rt_s = xbox_map(Rt)
        tl, e1 = player_list(T, 'be', GI)
        rl, e2 = player_list(Rt, 'be', GI)
        if e1 or e2: raise OSError('Xbox list not readable: TU %s, retail %s' % (e1, e2))
        _X.update(tu_b=tu_b, tu_s=tu_s, rt_b=rt_b, rt_s=rt_s, tu_list=tl[2], rt_list=rl[2], T=T, Rt=Rt)
    return _X


# ------------------------------------------------------------------------------------------------ inputmap
def xbox_map(D):
    """(bindings as 4-byte strings in memory order, source records) of the Xbox action map DTP 48 (big endian)"""
    s = next(s for s in D.sections if s.type == 7 and s.id == MAP_XBOX)
    d = bytes(s.data); it = dict(R.parse(bytes(s.reloc), 'be').internal)
    n, n2 = struct.unpack_from('>I', d, 0)[0], struct.unpack_from('>I', d, 8)[0]
    binds = [bytes(d[it[4] + 4 * k:it[4] + 4 * k + 4]) for k in range(n)]
    srcs = [struct.unpack_from('>BBH5I', d, it[0xc] + 0x18 * k) for k in range(n2)]
    return binds, srcs


def tu_only(tu_b, rt_b):
    """TU minus retail (as multisets), in TU order"""
    extra = list((collections.Counter(tu_b) - collections.Counter(rt_b)).elements())
    extra.sort(key=tu_b.index)
    return extra


def pc_map(D, dtp=MAP_PC):
    """the PC action map: dict(si, n, n2, b0, s0, binds, srcs, reloc) - Refused on another layout"""
    si = next((i for i, s in enumerate(D.sections) if s.type == 7 and s.id == dtp), None)
    if si is None: raise Refused('PC DTP %d not found' % dtp)
    s = D.sections[si]; d = bytes(s.data)
    r = R.parse(bytes(s.reloc), 'le'); it = dict(r.internal)
    n, n2 = struct.unpack_from('<I', d, 0)[0], struct.unpack_from('<I', d, 8)[0]
    b0, s0 = it.get(4), it.get(0xc)
    if b0 != 0x10 or s0 != 0x10 + 4 * n or s0 + 0x18 * n2 != len(d) or sorted(it) != [4, 0xc] or r.external:
        raise Refused('PC DTP %d layout not as expected (bindings +0x%x, sources +0x%s, %d / %d, size 0x%x, relocs %r)'
                      % (dtp, b0 or 0, '%x' % s0 if s0 is not None else '-', n, n2, len(d), r))
    pc_b = [bytes(d[b0 + 4 * k:b0 + 4 * k + 4]) for k in range(n)]
    pc_s = [struct.unpack_from('<BBH5I', d, s0 + 0x18 * k) for k in range(n2)]
    return dict(si=si, n=n, n2=n2, b0=b0, s0=s0, binds=pc_b, srcs=pc_s, reloc=r)


def plan_inputmap(D, X):
    """dict(status 'todo' / 'done', add [bindings], lines [report], m [pc_map]) - Refused when not translatable"""
    m = pc_map(D)
    extra = tu_only(X['tu_b'], X['rt_b'])
    lines = ['TU-only bindings (Xbox DTP 48: TU %d, retail %d): %d' % (len(X['tu_b']), len(X['rt_b']), len(extra))]
    for src in sorted(set(x for b in extra for x in b[2:4] if x != 0xff)):
        if src >= m['n2'] or src >= len(X['tu_s']) or m['srcs'][src] != X['tu_s'][src]:
            raise Refused('source %d differs: PC %r, TU %r - not translated' % (
                src, m['srcs'][src] if src < m['n2'] else None, X['tu_s'][src] if src < len(X['tu_s']) else None))
        lines.append('source %d: PC = TU (u8 %d, u8 0x%x, code %d, ...)' % (src, m['srcs'][src][0], m['srcs'][src][1],
                                                                          m['srcs'][src][2]))
    have = [b for b in extra if b in m['binds']]
    if have and len(have) == len(extra): return dict(status='done', add=[], lines=lines, m=m)
    if have: raise Refused('only %d of %d TU bindings in the PC map - not changed' % (len(have), len(extra)))
    for oi, o in enumerate(D.sections):
        if oi == m['si'] or not o.reloc: continue
        if any(t == m['si'] for t, _, _ in R.parse(bytes(o.reloc), 'le').external):
            raise Refused('section %d (type %d id %d) points into DTP %d - not changed' % (oi, o.type, o.id, MAP_PC))
    for j, b in enumerate(extra):
        lines.append('add PC binding %d: action %d set %d source %s / %s' % (
            m['n'] + j, b[0], b[1], b[2], 'none' if b[3] == 0xff else b[3]))
    return dict(status='todo', add=extra, lines=lines, m=m)


def apply_inputmap(raw, info):
    """append the planned bindings; read-back check as in the pipeline tool -> new raw"""
    D = DW.read(raw, 'le'); m = info['m']; extra = info['add']
    si, n, s0, r = m['si'], m['n'], m['s0'], m['reloc']
    s = D.sections[si]; d = bytearray(s.data)
    add = b''.join(extra)
    nd = bytearray(d[:s0]) + add + d[s0:]
    struct.pack_into('<I', nd, 0, n + len(extra))
    r.internal = [(o, t + len(add) if o == 0xc else t) for o, t in r.internal]
    D.sections[si] = DW.Section(s.type, s.id, bytes(nd), R.write(r, 'le'), s.flags, s.ver, s.spec, s.pad)
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    D2 = DW.read(out, 'le'); s2 = next(x for x in D2.sections if x.type == 7 and x.id == MAP_PC)
    it2 = dict(R.parse(bytes(s2.reloc), 'le').internal); d2 = bytes(s2.data)
    n_new = struct.unpack_from('<I', d2, 0)[0]
    ok = (n_new == n + len(extra) and it2[0xc] == s0 + len(add) and d2[s0 + len(add):] == bytes(d[s0:])
          and d2[0x10:s0] == bytes(d[0x10:s0]) and d2[s0:s0 + len(add)] == add
          and all(a.data == b.data for a, b in zip(D.sections, D2.sections)))
    if not ok: raise AssertionError('read-back failed')
    return out


def prove_inputmap(raw, out, info):
    """only DTP 47 changed: old bindings / sources kept, the TU bindings in between, count and one pointer moved"""
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and (A.names, A.pad, A.ver, A.u0, A.u1) == \
        (B.names, B.pad, B.ver, B.u0, B.u1), 'file layout changed'
    m = info['m']; k = m['si']; s0 = m['s0']; add = b''.join(info['add'])
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        if j == k: continue
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    a, b = A.sections[k], B.sections[k]
    assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad) == (b.type, b.id, b.flags, b.ver, b.spec, b.pad), 'header'
    ad, bd = bytes(a.data), bytes(b.data)
    assert bd[4:s0] == ad[4:s0] and bd[s0:s0 + len(add)] == add and bd[s0 + len(add):] == ad[s0:], 'map bytes'
    assert struct.unpack_from('<I', bd, 0)[0] == m['n'] + len(info['add']), 'count'
    ra, rb = R.parse(bytes(a.reloc), 'le'), R.parse(bytes(b.reloc), 'le')
    assert rb.internal == [(o, t + len(add) if o == 0xc else t) for o, t in ra.internal], 'internal relocations'
    assert (ra.external, ra.idref, ra.idref_a, ra.unk3) == (rb.external, rb.idref, rb.idref_a, rb.unk3), 'relocations'
    return len(bd) - len(ad)


# ------------------------------------------------------------------------------------------------ playerlist
def player_list(D, e, gi):
    """((header offset, ids offset, ids), None) of the GlobalInfo +4 list in DTP 2, or (None, error)"""
    s = next((x for x in D.sections if x.type == 7 and x.id == 2), None)
    if s is None: return None, 'DTP 2 not found'
    d = bytes(s.data); f = '>' if e == 'be' else '<'
    it = dict(R.parse(bytes(s.reloc), e).internal)
    p = it.get(gi + 4)
    if p is None: return None, 'GlobalInfo +4 (DTP 2 +0x%x) is not a pointer' % (gi + 4)
    n = struct.unpack_from(f + 'H', d, p)[0]
    q = it.get(p + 4)
    if q is None: return None, 'list +4 (DTP 2 +0x%x) is not a pointer' % (p + 4)
    ids = [struct.unpack_from(f + 'H', d, q + 2 * k)[0] for k in range(n)]
    return (p, q, ids), None


def pc_list(D):
    """(DTP 2 section index, header offset p, ids offset q, ids) of a PC Drm"""
    k = next((i for i, s in enumerate(D.sections) if s.type == 7 and s.id == 2), None)
    if k is None: raise SystemExit('DTP 2 not found')
    s = D.sections[k]; d = bytes(s.data)
    it = dict(R.parse(bytes(s.reloc), 'le').internal)
    p = it.get(GI + 4); q = it.get(p + 4) if p is not None else None
    if p is None or q is None: raise SystemExit('GlobalInfo +4 / list +4 is not a pointer in DTP 2')
    n = struct.unpack_from('<H', d, p)[0]
    return k, p, q, [struct.unpack_from('<H', d, q + 2 * j)[0] for j in range(n)]


def plan_playerlist(D, X, po, xn):
    """dict(status, tu, retail, pc, header, ids_at, added, names, section, lines) - Refused when not translatable"""
    tu, rt = X['tu_list'], X['rt_list']
    try:
        k, p, q, ids = pc_list(D)
    except SystemExit as ex:
        raise Refused(str(ex.code))
    info = dict(tu=tu, retail=rt, pc=ids, header=p, ids_at=q, added=[], names={}, section=k,
                lines=['TU list %d ids, retail %d, PC %d' % (len(tu), len(rt), len(ids))])
    if ids == tu: info['status'] = 'done'; return info
    if tu[:len(rt)] != rt: raise Refused('TU list does not start with the retail list - not a pure append: TU %s retail %s'
                                         % (tu, rt))
    if ids != rt: raise Refused('PC list differs from the retail list (another base?): PC %s retail %s' % (ids, rt))
    added = tu[len(rt):]
    for i in added:
        if xn.get(i) != po.get(i):
            raise Refused('id %d: TU object %r, PC object list has %r - not the same object' % (i, xn.get(i), po.get(i)))
        info['names'][i] = xn.get(i)
        info['lines'].append('add id %d %s (TU name = PC name)' % (i, xn.get(i)))
    info.update(added=added, status='todo')
    return info


def apply(raw, info):
    D = DW.read(raw, 'le')
    k = info['section']; s = D.sections[k]
    d = bytearray(s.data); p = info['header']
    new_ids = info['pc'] + info['added']
    q2 = (len(d) + 3) & ~3
    blk = struct.pack('<%dH' % len(new_ids), *new_ids)
    blk += b'\0' * ((-len(blk)) % 4)
    d += b'\0' * (q2 - len(d)) + blk
    struct.pack_into('<H', d, p, len(new_ids))
    rel = R.parse(bytes(s.reloc), 'le')
    hits = [j for j, (o, t) in enumerate(rel.internal) if o == p + 4]
    assert len(hits) == 1, 'header pointer relocation not unique'
    rel.internal[hits[0]] = (p + 4, q2)
    # the pointer slot holds the target offset on disk in this format? keep the stored word in step with the relocation
    old_word = struct.unpack_from('<I', d, p + 4)[0]
    if old_word == info['ids_at']: struct.pack_into('<I', d, p + 4, q2)
    D.sections[k] = DW.Section(s.type, s.id, bytes(d), R.write(rel, 'le'), s.flags, s.ver, s.spec, s.pad)
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    return out, q2, old_word


def prove(raw, out, info, q2):
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    k = info['section']; p = info['header']
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        if j == k: continue
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    a, b = A.sections[k], B.sections[k]
    assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad) == (b.type, b.id, b.flags, b.ver, b.spec, b.pad), 'DTP 2 header changed'
    ad, bd = bytes(a.data), bytes(b.data)
    diff = [i for i in range(len(ad)) if ad[i] != bd[i]]
    assert all(p <= i < p + 2 or p + 4 <= i < p + 8 for i in diff), 'DTP 2 bytes changed outside count / pointer: %s' % diff[:8]
    ra, rb = R.parse(bytes(a.reloc), 'le'), R.parse(bytes(b.reloc), 'le')
    ia, ib = dict(ra.internal), dict(rb.internal)
    assert set(ia) == set(ib) and all(ia[o] == ib[o] for o in ia if o != p + 4) and ib[p + 4] == q2, 'relocations changed'
    assert (ra.external, ra.idref, ra.idref_a) == (rb.external, rb.idref, rb.idref_a), 'external / id relocations changed'
    got = pc_list(B)[3]
    assert got == info['tu'], 'list read back %s != TU %s' % (got, info['tu'])
    return len(diff), len(bd) - len(ad)


# ------------------------------------------------------------------------------------------------ tailoring
TAIL = dict(pc='8:104', tu='8:134', func=9, native='uiexperienceadjustmentmenu',
            text='Resetting player tailoring to Medium difficulty.', calls=5)
PH_WORD = 0xBEEBBEEB                        # operand word of a relocated reference in a PC script
BLOCK_OPS = (0x03, 0x04, 0x05, 0x0f, 0x65, 0x66)
_EXTRA = None


def key(s):
    return '%d:%d' % (s.type, s.id)


def _op(o, n=0):
    return ((o & 0xff) << 24) | (n & 0xffffff)


def _s24(v):
    v &= 0xffffff
    return v - (1 << 24) if v & 0x800000 else v


def _cstr(d, a):
    return bytes(d[a:d.index(b'\0', a)]).decode('latin-1')


class Scr:
    """one script section of a Drm (endian e): words, relocations, arrays, members, code ranges, instructions"""
    def __init__(self, D, k, e):
        global _EXTRA
        import script_conv as SC
        if _EXTRA is None: _EXTRA = dict(SC.Walk.EXTRA); _EXTRA[0x02] = 1      # op02 float literal
        self.D, self.e, self.E = D, e, ('>' if e == 'be' else '<')
        self.keys = [key(x) for x in D.sections]
        if k not in self.keys: raise Refused('no script %s in the file' % k)
        self.k = self.keys.index(k)
        s = D.sections[self.k]
        self.d, self.rel = bytes(s.data), R.parse(bytes(s.reloc), e)
        self.it = dict(self.rel.internal)
        self.ext = {so: (si, do) for si, so, do in self.rel.external}
        self.ids = self.rel.id_offsets()
        self.arr = {n: (t, c, sz) for n, t, c, sz in SC.Walk(self.d, self.rel, e).run().arrays}

    def w(self, a): return struct.unpack_from(self.E + 'I', self.d, a)[0]
    def h(self, a): return struct.unpack_from(self.E + 'H', self.d, a)[0]

    def func(self, j):
        t, n, sz = self.arr['funcs']
        if j >= n: raise Refused('script has %d functions, no f%d' % (n, j))
        return t + sz * j

    def code_range(self, j):
        ct = self.it.get(self.func(j) + 0x18)
        if ct is None: raise Refused('f%d has no code' % j)
        return ct, ct + 4 * self.w(ct - 4)

    def instrs(self, lo, hi):
        o = lo
        while o < hi:
            x = self.w(o); n = _EXTRA.get(x >> 24, 0)
            yield o, x >> 24, x, [o + 4 * (q + 1) for q in range(n)]
            o += 4 * (1 + n)

    def members(self):
        t, n, sz = self.arr['members']
        return [dict(i=j, a=t + sz * j, tag=self.w(t + sz * j), ty=self.w(t + sz * j + 8), tyref=self.ids.get(t + sz * j + 8),
                     off=self.h(t + sz * j + 12), name=self.h(t + sz * j + 14), init=self.it.get(t + sz * j + 16))
                for j in range(n)]

    def target(self, a):
        si, do = self.ext[a]
        return self.keys[si], do


def natives(D, e):
    """{section key: native name} of every native script type (root +0x10 -> name string)"""
    out = {}
    for s in D.sections:
        if s.type != 8 or not s.data: continue
        it = dict(R.parse(bytes(s.reloc), e).internal)
        if 0x10 in it: out[key(s)] = _cstr(s.data, it[0x10])
    return out


def func_index(S, off):
    t, n, sz = S.arr['funcs']
    return (off - t) // sz if t <= off < t + n * sz and (off - t) % sz == 0 else None


def tu_block(T):
    """the TU block of script 134 f9: (Scr, instructions without op00 markers, member, (lo, hi), stackSize)"""
    tu = Scr(T, TAIL['tu'], 'be'); tnat = natives(T, 'be')
    lo, hi = tu.code_range(TAIL['func'])
    ins = [x for x in tu.instrs(lo, hi) if x[1] != 0x00]
    at = [j for j, x in enumerate(ins) if x[1] == 0x05 and x[3][0] in tu.it and _cstr(tu.d, tu.it[x[3][0]]) == TAIL['text']]
    if len(at) != 1: raise Refused('TU script 134 f9: %d prints of the tailoring text (expected 1)' % len(at))
    j0 = j = at[0]; calls = 0
    while calls < TAIL['calls']:
        j += 1
        if j >= len(ins): raise Refused('TU script 134 f9: block runs past the function')
        if ins[j][1] == 0x65:
            if tnat.get(tu.target(ins[j][3][0])[0]) != TAIL['native']: raise Refused('TU +0x%x: call not into %s' % (ins[j][0], TAIL['native']))
            calls += 1
    block = ins[j0:j + 1]
    if ins[j0 - 1][1] != 0x68 or ins[j + 1][1] != 0x0e:
        raise Refused('TU block not between op68 and the level test (op%02x / op%02x)' % (ins[j0 - 1][1], ins[j + 1][1]))
    bad = [x for x in block if x[1] not in BLOCK_OPS]
    if bad: raise Refused('TU block: opcode %02x at +0x%x not handled' % (bad[0][1], bad[0][0]))
    used = sorted({x[2] & 0xffffff for x in block if x[1] == 0x0f})
    if len(used) != 1: raise Refused('TU block uses %d members (expected 1)' % len(used))
    xm = {m['off']: m for m in tu.members()}[used[0]]
    if xm['tyref'] != 8 or xm['init'] is not None or tnat.get('8:%d' % xm['ty']) != TAIL['native']:
        raise Refused('TU member %d: not a %s member without init' % (xm['off'], TAIL['native']))
    return tu, block, xm, (block[0][0], block[-1][0] + 4 * (1 + len(block[-1][3]))), tu.h(tu.func(TAIL['func']) + 10)


def pc_site(pc):
    """f9's only op68 in PC script 104 -> (site = the line marker after it, the level test after the marker)"""
    lo, hi = pc.code_range(TAIL['func'])
    p68 = [x for x in pc.instrs(lo, hi) if x[1] == 0x68]
    if len(p68) != 1: raise Refused('PC script 104 f9: %d op68 (expected 1)' % len(p68))
    site = p68[0][0] + 8
    return site, pc.w(site), pc.w(site + 4)


def native_map(T, P):
    """{TU native script key: PC script key} for every native name both files hold exactly once"""
    tn, pn = natives(T, 'be'), natives(P, 'le')
    tc, pcn = collections.Counter(tn.values()), collections.Counter(pn.values())
    pk = {v: k for k, v in pn.items()}
    return {k: pk[v] for k, v in tn.items() if tc[v] == 1 and pcn[v] == 1}


def member_template(T, P, xm, pty):
    """the PC member that pairs with the TU member: (TU script, PC script, index, offset, PC member) list"""
    pmem = []
    for q in P.sections:
        if q.type != 8 or not q.data: continue
        ps = Scr(P, key(q), 'le')
        if 'members' in ps.arr: pmem += [(key(q), x) for x in ps.members() if x['tyref'] == 8 and x['ty'] == pty]
    pairs = []
    for s in T.sections:
        if s.type != 8 or not s.data or key(s) == TAIL['tu']: continue
        ts = Scr(T, key(s), 'be')
        if 'members' not in ts.arr: continue
        for m in ts.members():
            if m['tyref'] == 8 and m['ty'] == xm['ty'] and m['name'] == xm['name']:
                pairs += [(key(s), qk, m['i'], m['off'], x) for qk, x in pmem if x['i'] == m['i'] and x['off'] == m['off']]
    return pairs


def plan_tailoring(D, X):
    T = X['T']
    tu, block, xm, (tlo, thi), tst = tu_block(T)
    pc = Scr(D, TAIL['pc'], 'le')
    nmap = native_map(T, D)
    pnat = natives(D, 'le')
    k108 = [k for k, v in pnat.items() if v == TAIL['native']]
    if len(k108) != 1: raise Refused('PC: %d scripts of native %s' % (len(k108), TAIL['native']))
    k108 = k108[0]; pty = int(k108.split(':')[1])
    calls = sum(1 for si, so, do in pc.rel.external if pc.keys[si] == k108)
    has_text = TAIL['text'].encode('latin-1') + b'\0' in pc.d
    has_member = any(m['tyref'] == 8 and m['ty'] == pty for m in pc.members())
    lines = ['TU script 134 f9 block +0x%x..+0x%x: %d instructions (op00 markers dropped), between op68 and op0e'
             % (tlo, thi, len(block))]
    if calls == TAIL['calls'] and has_text and has_member:
        lines.append('PC script 104 already calls %s %d times, has the text and the member' % (TAIL['native'], calls))
        return dict(status='done', added=[], lines=lines)
    if calls or has_text or has_member:
        raise Refused('PC script 104 holds part of the block (calls %d, text %s, member %s)' % (calls, has_text, has_member))
    site, sw, nw = pc_site(pc)
    if sw >> 24 != 0x00 or nw >> 24 != 0x0e:
        raise Refused('PC script 104 +0x%x: %08x %08x, not a line marker and the level test after the op68' % (site, sw, nw))
    mapped = []
    for o, opc, x, ex in block:
        if opc not in (0x65, 0x66): continue
        tk, to = tu.target(ex[0])
        pk = nmap.get(tk)
        if pk is None: raise Refused('TU call target %s: no unique PC script of the same native' % tk)
        fj = func_index(tu if tk == TAIL['tu'] else Scr(T, tk, 'be'), to)
        if fj is None or func_index(Scr(D, pk, 'le'), to) != fj:
            raise Refused('TU %s +0x%x: no function entry at the same PC offset in %s' % (tk, to, pk))
        mapped.append((o, pk, to, '%s f%d -> PC %s f%d' % (tk, fj, pk, fj)))
    if nmap.get('8:%d' % xm['ty']) != k108: raise Refused('TU member type 8:%d does not map to %s' % (xm['ty'], k108))
    pairs = member_template(T, D, xm, pty)
    if len(pairs) != 1: raise Refused('member name: %d TU / PC script pairs (expected 1)' % len(pairs))
    tk_, pk_, mi, moff, tmpl = pairs[0]
    if tmpl['tag'] != xm['tag'] or tmpl['init'] is not None: raise Refused('template member %s m%d differs' % (pk_, mi))
    size, align = pc.h(0x1c), pc.h(0x1e)
    new_off = (size + align - 1) // align * align if align else size
    f9 = pc.func(TAIL['func']); pst = pc.h(f9 + 10)
    lines += ['call %s' % m[3] for m in mapped]
    lines.append('member TU %d (type 8:%d, name %d) -> new PC %d (type %s, name %d: TU %s m%d = PC %s m%d, offset %d); '
                 'instance size %d -> %d' % (xm['off'], xm['ty'], xm['name'], new_off, k108, tmpl['name'], tk_, mi, pk_, mi,
                                            moff, size, new_off + 4))
    lines.append('site +0x%x (line marker %08x after f9\'s op68) -> op63 to the block; the block jumps on to the level '
                 'test +0x%x; f9 stackSize %d -> %d' % (site, sw, site + 4, pst, max(pst, tst)))
    return dict(status='todo', added=['tailoring block'], lines=lines, block=[(o, opc, x, ex) for o, opc, x, ex in block],
                mapped={m[0]: (m[1], m[2]) for m in mapped}, site=site, site_word=sw, k108=k108, pty=pty, tmpl_script=pk_,
                tmpl_a=tmpl['a'], tmpl_name=tmpl['name'], new_off=new_off, size=size, pst=pst, tst=tst,
                section=pc.k)


def apply_tailoring(raw, info):
    D = DW.read(raw, 'le')
    pc = Scr(D, TAIL['pc'], 'le'); tsrc = Scr(D, info['tmpl_script'], 'le')
    d = bytearray(pc.d); r = R.parse(bytes(D.sections[pc.k].reloc), 'le')
    old_len = len(d)

    def pad():
        while len(d) % 4: d.append(0)

    def dup(lo, hi, delta):
        r.internal += [(a + delta, t) for a, t in list(r.internal) if lo <= a < hi]
        r.external += [(si, a + delta, dd) for si, a, dd in list(r.external) if lo <= a < hi]
        r.idref += [(t, a + delta) for t, a in list(r.idref) if lo <= a < hi]
        r.idref_a += [(t, a + delta) for t, a in list(r.idref_a) if lo <= a < hi]

    def retarget(a, t):
        n0 = len(r.internal)
        r.internal = [(x, y) for x, y in r.internal if x != a]
        assert len(r.internal) == n0 - 1, 'no internal pointer at +0x%x' % a
        r.internal.append((a, t))

    pad()
    stro = len(d); d += TAIL['text'].encode('latin-1') + b'\0'; pad()
    mt, mn, msz = pc.arr['members']
    assert msz == 20, 'member entry size %d' % msz
    d += struct.pack('<I', mn + 1); nmt = len(d)
    d += pc.d[mt:mt + msz * mn]; dup(mt, mt + msz * mn, nmt - mt)
    na = len(d); d += tsrc.d[info['tmpl_a']:info['tmpl_a'] + 12] + struct.pack('<HHI', info['new_off'], info['tmpl_name'], 0)
    r.idref.append((8, na + 8))
    retarget(0x2c, nmt)
    dt, dn, _ = pc.arr['deps']
    d += struct.pack('<I', dn + 1); ndt = len(d)
    d += pc.d[dt:dt + 4 * dn]; dup(dt, dt + 4 * dn, ndt - dt)
    d += struct.pack('<I', info['pty']); r.idref.append((8, ndt + 4 * dn))
    retarget(0x48, ndt)
    code = [(info['site_word'], None)]                       # the moved line marker
    for o, opc, x, ex in info['block']:
        if opc in (0x03, 0x04): code.append((x, None))
        elif opc == 0x05: code.append((x, None)); code.append((PH_WORD, ('int', stro)))
        elif opc == 0x0f: code.append((_op(0x0f, info['new_off']), None))
        else:
            pk, po = info['mapped'][o]
            code.append((x, None)); code.append((PH_WORD, ('ext', pc.keys.index(pk), po)))
    blk = len(d)
    back = info['site'] + 4
    code.append((_op(0x63, (back - (blk + 4 * len(code) + 4)) // 4), None))
    for j, (x, rel) in enumerate(code):
        a = blk + 4 * j
        d += struct.pack('<I', x)
        if rel and rel[0] == 'int': r.internal.append((a, rel[1]))
        elif rel and rel[0] == 'ext': r.external.append((rel[1], a, rel[2]))
    struct.pack_into('<I', d, info['site'], _op(0x63, (blk - (info['site'] + 4)) // 4))
    struct.pack_into('<H', d, 0x1c, info['new_off'] + 4)
    f9 = pc.func(TAIL['func'])
    if info['tst'] > info['pst']: struct.pack_into('<H', d, f9 + 10, info['tst'])
    D.sections[pc.k].data = bytes(d); D.sections[pc.k].reloc = R.write(r, 'le')
    info.update(old_len=old_len, block_at=blk, words=len(code), string_at=stro, members_at=nmt, deps_at=ndt)
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    return out


def prove_tailoring(raw, out, info, X):
    """every other section unchanged; in script 104 only the planned old words / root pointers changed, everything
    else appended; the appended block decoded from the file = the TU block (opcodes, operands, call targets)"""
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    k = info['section']
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        if j == k: continue
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    a, b = A.sections[k], B.sections[k]
    assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad) == (b.type, b.id, b.flags, b.ver, b.spec, b.pad), 'header changed'
    ad, bd = bytes(a.data), bytes(b.data)
    pa, pb = Scr(A, TAIL['pc'], 'le'), Scr(B, TAIL['pc'], 'le')
    f9 = pa.func(TAIL['func'])
    allowed = {info['site'], 0x1c} | ({f9 + 8} if info['tst'] > info['pst'] else set())
    diff = sorted({i // 4 * 4 for i in range(len(ad)) if ad[i] != bd[i]})
    assert set(diff) <= allowed, 'script 104 old words changed outside the plan: %s' % [hex(x) for x in diff if x not in allowed]
    ra, rb = R.parse(bytes(a.reloc), 'le'), R.parse(bytes(b.reloc), 'le')
    ia, ib = dict(ra.internal), dict(rb.internal)
    assert all(ib.get(o) == ia[o] for o in ia if o not in (0x2c, 0x48)), 'old internal pointers changed'
    assert ib[0x2c] == info['members_at'] and ib[0x48] == info['deps_at'], 'root pointers'
    assert set(ra.external) <= set(rb.external) and set(ra.idref) <= set(rb.idref), 'old relocations lost'
    assert all(o >= len(ad) for o in set(ib) - set(ia)), 'new internal pointer inside the old data'
    assert all(so >= len(ad) for si, so, do in set(rb.external) - set(ra.external)), 'new external pointer inside the old data'
    # the block, decoded from the written file
    site = info['site']; sw = pb.w(site)
    assert sw >> 24 == 0x63 and site + 4 + 4 * _s24(sw) == info['block_at'], 'site does not jump to the block'
    got = list(pb.instrs(info['block_at'], info['block_at'] + 4 * info['words']))
    assert got[0][2] == info['site_word'], 'moved line marker'
    tail = got[-1]
    assert tail[1] == 0x63 and tail[0] + 4 + 4 * _s24(tail[2]) == site + 4 and pb.w(site + 4) >> 24 == 0x0e, 'way back'
    tu = Scr(X['T'], TAIL['tu'], 'be')
    body = got[1:-1]
    assert len(body) == len(info['block']), 'block length %d / TU %d' % (len(body), len(info['block']))
    for (o, opc, x, ex), (to_, topc, tx, tex) in zip(body, info['block']):
        assert opc == topc, '+0x%x op%02x / TU op%02x' % (o, opc, topc)
        if opc == 0x0f: assert x & 0xffffff == info['new_off'], 'member operand'
        else: assert x == tx, '+0x%x word %08x / TU %08x' % (o, x, tx)
        if opc == 0x05: assert _cstr(bd, pb.it[ex[0]]) == _cstr(tu.d, tu.it[tex[0]]), 'text'
        if opc in (0x65, 0x66): assert pb.target(ex[0]) == info['mapped'][to_], 'call target'
    m = [x for x in pb.members() if x['off'] == info['new_off']]
    assert len(m) == 1 and m[0]['tyref'] == 8 and m[0]['ty'] == info['pty'] and m[0]['name'] == info['tmpl_name'], 'member'
    assert pb.h(0x1c) == info['new_off'] + 4 and pb.h(pb.func(TAIL['func']) + 10) == max(info['pst'], info['tst']), 'sizes'
    return len(bd) - len(ad)


# ------------------------------------------------------------------------------------------------ camera
CAM_IDS = (21237, 21238, 22194)             # TU order: Lara / combat camera settings (doppelganger), curve records
CAM_TWINS = {21237: 21, 21238: 22}          # TU id -> retail Xbox twin (= PC DTP 20 / 21: Xbox id = PC id + 1 here)
CAM_XBOX_TO_PC = {31: 30, 21: 20, 22: 21}   # DTP ids referenced / twins, Xbox -> PC (the base pairs' own references)
CAM_KEEP = {22194}                          # added under its TU id
CAM_REC0, CAM_RECSZ, CAM_NREC = 0x10, 0x6c, 86
_PCB = {}


def pc_base():
    """decoded PC base generalbank (twin words of DTP 20 / 21), read once"""
    if not _PCB:
        P = load_generalbank('pc')
        if P is None: raise OSError('PC base generalbank.drm not found (SRC pcpatch / pcbig)')
        _PCB['P'] = P
    return _PCB['P']


def cam_put(out, o, a, f):
    """write the Xbox word a at offset o in PC form f: u8 = bytes kept, u16 = two u16 swapped, u32 = swapped"""
    b = struct.pack('>I', a)
    if f == 'u8': out[o:o + 4] = b
    elif f == 'u16': out[o:o + 4] = struct.pack('<HH', *struct.unpack('>HH', b))
    else: out[o:o + 4] = struct.pack('<I', a)


def cam_single_byte(a):
    """b000000 with 0 < b < 0x20: as a float below 1e-29, as an int above 16 million - a byte field (base pairs 01000000)"""
    return a & 0x00ffffff == 0 and 0 < (a >> 24) < 0x20


def cam_plausible(w):
    ex = (w >> 23) & 0xff
    return w in (0, 0xbeebbeeb, 0xffffffff) or w < 0x10000 or 0x60 <= ex <= 0x9f or cam_single_byte(w)


def cam_sec(D, ty, i):
    return next((s for s in D.sections if s.type == ty and s.id == i), None)


def cam_convert(tid, T, Rt, P, cnt):
    """the PC section of TU DTP tid (21237 / 21238: word alignment with the retail twin, an aligned word takes the twin's
    PC word; 22194: the record layout) -> DW.Section; counts the word forms into cnt; Refused on an unknown form"""
    t = cam_sec(T, 7, tid)
    rel = R.parse(bytes(t.reloc), 'be')
    ptr = {o for o, _ in rel.internal}
    ids = {o: ty for ty, o in rel.idref}
    if rel.external or rel.idref_a or rel.unk3: raise Refused('%d: unexpected relocation kinds' % tid)
    if len(t.data) % 4: raise Refused('%d: size not a multiple of 4' % tid)
    n = len(t.data) // 4
    tw = struct.unpack('>%dI' % n, bytes(t.data))
    out = bytearray(len(t.data))
    lut = []
    if tid in CAM_TWINS:
        xs, ps = cam_sec(Rt, 7, CAM_TWINS[tid]), cam_sec(P, 7, CAM_XBOX_TO_PC[CAM_TWINS[tid]])
        if xs is None or ps is None or len(xs.data) != len(ps.data): raise Refused('%d: twin missing or sizes differ' % tid)
        xw = struct.unpack('>%dI' % (len(xs.data) // 4), bytes(xs.data))
        al = {}
        for a, b, m in difflib.SequenceMatcher(None, tw, xw, autojunk=False).get_matching_blocks():
            for k in range(m): al[a + k] = b + k
        xids = {o for ty, o in R.parse(bytes(xs.reloc), 'be').idref}
        unk = []
        for k in range(n):
            o = 4 * k
            if o in ids: continue
            if k in al and 4 * al[k] not in xids:
                out[o:o + 4] = ps.data[4 * al[k]:4 * al[k] + 4]; cnt['%d twin words' % tid] += 1
            elif cam_single_byte(tw[k]) and o not in ptr:
                cam_put(out, o, tw[k], 'u8'); cnt['%d single-byte words' % tid] += 1
            else:
                cam_put(out, o, tw[k], 'u32'); cnt['%d other words (u32)' % tid] += 1
                if o not in ptr and not cam_plausible(tw[k]): unk.append('+0x%x' % o)
        if unk: raise Refused('%d: words of unknown form %s' % (tid, unk[:8]))
    elif tid == 22194:
        if tw[0] != CAM_NREC or 4 in ids: raise Refused('22194: unexpected head')
        for k in range(n):
            o = 4 * k
            if o in ids: continue
            f = 'u32'
            if CAM_REC0 <= o < CAM_REC0 + CAM_NREC * CAM_RECSZ:
                r = (o - CAM_REC0) % CAM_RECSZ
                if r == 0x00: f = 'u16'
                elif 0x20 <= r < 0x60: f = 'u8'; lut.append(o)
                elif r == 0x68: f = 'u8'
            cam_put(out, o, tw[k], f); cnt['22194 %s words' % f] += 1
    for o, ty in ids.items():
        v = tw[o // 4]
        if ty != 7: raise Refused('%d: id reference of type %d' % (tid, ty))
        pv = v if v in CAM_KEEP else CAM_XBOX_TO_PC.get(v)
        if pv is None: raise Refused('%d +0x%x: no PC id for Xbox DTP %d' % (tid, o, v))
        struct.pack_into('<I', out, o, pv); cnt['%d id references' % tid] += 1
    tables, cur = [], []
    for o in sorted(lut):
        if cur and o == cur[-1] + 4: cur.append(o)
        else:
            if cur: tables.append(cur)
            cur = [o]
    if cur: tables.append(cur)
    cnt['22194 LUT tables' if tid == 22194 else '%d LUT tables' % tid] += len(tables)
    bad = [tb[0] for tb in tables if any(out[i] > out[i + 1] for i in range(tb[0], tb[-1] + 3))]
    if bad: raise Refused('%d: LUT not monotone at %s' % (tid, ['+0x%x' % o for o in bad[:4]]))
    return DW.Section(7, tid, bytes(out), R.write(rel, 'le'), t.flags, t.ver, t.spec, t.pad)


def cam_sections(X, cnt=None):
    """the three PC sections, converted once per process"""
    if 'cam' not in X:
        c = collections.Counter()
        X['cam'] = [cam_convert(i, X['T'], X['Rt'], pc_base(), c) for i in CAM_IDS]
        X['cam_counts'] = dict(c)
    if cnt is not None: cnt.update(X['cam_counts'])
    return X['cam']


def plan_camera(D, X):
    """todo: none of the three ids in the file (any section type) and DTP 20 / 21 / 30 as the PC base; done: all three
    there with the converted bytes; Refused otherwise"""
    want = cam_sections(X)
    have = [s for s in D.sections if s.id in CAM_IDS]
    P = pc_base()
    if not have:
        for i in (20, 21, 30):
            a, b = cam_sec(D, 7, i), cam_sec(P, 7, i)
            if a is None or b is None or (bytes(a.data), bytes(a.reloc)) != (bytes(b.data), bytes(b.reloc)):
                raise Refused('DTP %d is not the PC base one (the TU words are mapped against it)' % i)
        return dict(status='todo', added=list(CAM_IDS), secs=want,
                    lines=['DTP %d (%d bytes) to add' % (s.id, len(s.data)) for s in want])
    got = {(s.type, s.id): s for s in have}
    for s in want:
        g = got.get((7, s.id))
        if g is None or len(have) != len(CAM_IDS) or (bytes(g.data), bytes(g.reloc)) != (s.data, s.reloc):
            raise Refused('ids %s present, not as this rule writes them' % sorted(i for _, i in got))
    return dict(status='done', added=[], secs=[], lines=['DTP 21237 / 21238 / 22194 present as converted'])


def apply_camera(raw, info):
    D = DW.read(raw, 'le')
    D.sections = list(D.sections) + list(info['secs'])
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    return out


def prove_camera(raw, out, info):
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert A.names == B.names and A.pad == B.pad and len(B.sections) == len(A.sections) + len(CAM_IDS), 'file layout'
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    new = B.sections[len(A.sections):]
    assert [(s.type, s.id) for s in new] == [(7, i) for i in CAM_IDS], 'added ids'
    for s, w in zip(new, info['secs']):
        assert (bytes(s.data), bytes(s.reloc), s.flags, s.ver, s.spec) == (w.data, w.reloc, w.flags, w.ver, w.spec), 'bytes'
    return sum(len(s.data) for s in new)


def camera_counts(X, P, got):
    """the three ids only in the TU (not retail, not PC base); twins of equal size in retail and PC; every word of the
    three converted with a known form; the converted twin words on the base pairs: retail 21 / 22 -> PC 20 / 21"""
    for i in CAM_IDS:
        got['TU has %d' % i] = int(cam_sec(X['T'], 7, i) is not None)
        got['retail has %d' % i] = int(any(s.id == i for s in X['Rt'].sections))
        got['PC base has %d' % i] = int(any(s.id == i for s in P.sections))
    got['contra'] += sum(1 - got['TU has %d' % i] + got['retail has %d' % i] + got['PC base has %d' % i] for i in CAM_IDS)
    for x, p in ((21, 20), (22, 21)):
        a, b = cam_sec(X['Rt'], 7, x), cam_sec(P, 7, p)
        got['twin %d / %d same size' % (x, p)] = int(a is not None and b is not None and len(a.data) == len(b.data))
        got['contra'] += 1 - got['twin %d / %d same size' % (x, p)]
    try:
        cam_sections(X, got)
    except Refused:
        got['contra'] += 1
    return dict(got)


# ------------------------------------------------------------------------------------------------ proof
def proof_counts(rule):
    """base counts of one rule; 'contra' = base cases against the rule (must be 0)"""
    got = collections.Counter(contra=0)
    X = xbox_inputs()
    P = load_generalbank('pc')
    if P is None: raise OSError('PC base generalbank.drm not found (SRC pcpatch / pcbig)')
    if rule == 'inputmap':
        tu_b, rt_b = X['tu_b'], X['rt_b']
        extra = tu_only(tu_b, rt_b)
        got['TU bindings'] = len(tu_b); got['retail bindings'] = len(rt_b); got['TU only'] = len(extra)
        got['TU only set 17'] = sum(1 for b in extra if b[1] == 17)
        rest = list(tu_b)
        for b in extra: rest.remove(b)
        got['retail order kept'] = int(rest == rt_b)
        if rest != rt_b: got['contra'] += 1
        got['sources TU'] = len(X['tu_s']); got['sources retail'] = len(X['rt_s'])
        got['sources TU = retail'] = int(X['tu_s'] == X['rt_s'])
        try:
            m = pc_map(P)
        except Refused:
            got['contra'] += 1; return dict(got)
        got['PC bindings'] = m['n']; got['PC sources'] = m['n2']
        got['TU only on PC'] = sum(1 for b in extra if b in m['binds'])
        used = sorted(set(x for b in extra for x in b[2:4] if x != 0xff))
        got['sources used'] = len(used)
        got['sources used equal on PC'] = sum(1 for x in used if x < m['n2'] and x < len(X['tu_s'])
                                              and m['srcs'][x] == X['tu_s'][x])
        got['contra'] += got['sources used'] - got['sources used equal on PC']
        return dict(got)
    if rule == 'playerlist':
        tu, rt = X['tu_list'], X['rt_list']
        got['TU ids'] = len(tu); got['retail ids'] = len(rt)
        got['TU starts with retail'] = int(tu[:len(rt)] == rt)
        if tu[:len(rt)] != rt: got['contra'] += 1
        added = tu[len(rt):]
        xn, pcb = objlist(TU_LIST), objlist(PC_LIST)
        base_names = set(pcb.values())
        got['TU only'] = len(added)
        got['TU only named'] = sum(1 for i in added if i in xn)
        got['TU only kept by objlists'] = sum(1 for i in added if i in xn and xn[i] not in base_names and i > max(pcb))
        try:
            ids = pc_list(P)[3]
        except SystemExit:
            got['contra'] += 1; return dict(got)
        got['PC base ids'] = len(ids); got['PC base = retail'] = int(ids == rt)
        if ids != rt: got['contra'] += 1
        return dict(got)
    if rule == 'tailoring':
        return tailoring_counts(X, P, got)
    if rule == 'camera':
        return camera_counts(X, P, got)
    raise SystemExit('rule? %s' % rule)


def tailoring_counts(X, P, got):
    """TU block found (print + 5 calls between op68 and op0e), the retail Xbox script has no print of the text and no
    call into the native, the PC base f9 has the anchor, no call / member / text yet, the call targets and the member
    type map to unique PC natives, the member pair is unique"""
    T, Rt = X['T'], X['Rt']
    try:
        tu, block, xm, _, tst = tu_block(T)
    except Refused:
        got['contra'] += 1; return dict(got)
    got['TU block instructions'] = len(block)
    got['TU block prints'] = sum(1 for x in block if x[1] == 0x05)
    got['TU block native calls'] = sum(1 for x in block if x[1] == 0x65)
    rn = natives(Rt, 'be')
    try:
        rs = Scr(Rt, TAIL['tu'], 'be')
        got['retail script 134'] = 1
        got['retail text prints'] = int(TAIL['text'].encode('latin-1') + b'\0' in rs.d)
        got['retail native calls'] = sum(1 for si, so, do in rs.rel.external if rn.get(rs.keys[si]) == TAIL['native'])
    except Refused:
        got['retail script 134'] = 0; got['retail text prints'] = 0; got['retail native calls'] = 0
    got['contra'] += got['retail text prints'] + got['retail native calls']
    pc = Scr(P, TAIL['pc'], 'le'); pn = natives(P, 'le')
    site, sw, nw = pc_site(pc)
    got['PC anchor (op68, marker, op0e)'] = int(sw >> 24 == 0x00 and nw >> 24 == 0x0e)
    got['PC native calls'] = sum(1 for si, so, do in pc.rel.external if pn.get(pc.keys[si]) == TAIL['native'])
    got['PC text'] = int(TAIL['text'].encode('latin-1') + b'\0' in pc.d)
    nmap = native_map(T, P)
    targets = {tu.target(x[3][0])[0] for x in block if x[1] in (0x65, 0x66)}
    got['TU call scripts'] = len(targets)
    got['TU call scripts mapped'] = sum(1 for t in targets if t in nmap)
    pty = [k for k, v in pn.items() if v == TAIL['native']]
    got['member pairs'] = len(member_template(T, P, xm, int(pty[0].split(':')[1]))) if len(pty) == 1 else 0
    got['TU stackSize > PC'] = int(tst > pc.h(pc.func(TAIL['func']) + 10))
    got['contra'] += (1 - got['PC anchor (op68, marker, op0e)']) + got['PC native calls'] + got['PC text'] + \
        (got['TU call scripts'] - got['TU call scripts mapped']) + int(got['member pairs'] != 1)
    return dict(got)


def proof(rules=None, strict=True, report=None):
    res = {}; ok = True
    for r in rules or RULES:
        got = proof_counts(r)
        exp = PROOF_EXPECT.get(r)
        good = got.get('contra', 0) == 0 and (exp is None or got == exp)
        ok = ok and good and exp is not None
        res[r] = dict(got=got, expect=exp, ok=good)
        print('%-10s %s  %s%s' % (r, 'PROVEN' if good and exp is not None else ('CALIBRATE' if exp is None else 'FAILED'),
                                  got, '' if exp is None or got == exp else ' (expected %s)' % exp), flush=True)
    print('proof: %s' % ('every rule holds on the base game' if ok else 'FAILED'))
    if report:
        os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
        json.dump(res, open(report, 'w', encoding='utf-8'), indent=1)
    return 0 if ok or not strict else 1


_PROVEN = {}


def proven(rule):
    """the base proof of one rule once per process (stdout kept quiet) -> (ok, lines)"""
    if rule not in _PROVEN:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = proof([rule], True)
        _PROVEN[rule] = (rc == 0, [l[:300] for l in buf.getvalue().splitlines()])
    return _PROVEN[rule]


# ------------------------------------------------------------------------------------------------ plan / fix one file
def plan(rule, D, X, po):
    if rule == 'inputmap': return plan_inputmap(D, X)
    if rule == 'playerlist': return plan_playerlist(D, X, po, objlist(TU_LIST))
    if rule == 'tailoring': return plan_tailoring(D, X)
    if rule == 'camera': return plan_camera(D, X)
    raise SystemExit('rule? %s' % rule)


def items(rule, info):
    return len(info['add']) if rule == 'inputmap' else len(info['added'])


def fix_drm(rule, raw, X, po):
    """-> (new raw or None, info). The base proof of the rule must hold (SystemExit otherwise); Refused when the file
    is not the expected base; AssertionError when a write fails its proof (the caller keeps its file)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    info = plan(rule, DW.read(raw, 'le'), X, po)
    if info['status'] == 'done': return None, info
    if rule == 'inputmap':
        out = apply_inputmap(raw, info)
        info['grow'] = prove_inputmap(raw, out, info)
    elif rule == 'tailoring':
        out = apply_tailoring(raw, info)
        info['grow'] = prove_tailoring(raw, out, info, X)
    elif rule == 'camera':
        out = apply_camera(raw, info)
        info['grow'] = prove_camera(raw, out, info)
    else:
        out, q2, old_word = apply(raw, info)
        info['diff'], info['grow'] = prove(raw, out, info, q2)
    again = plan(rule, DW.read(out, 'le'), X, po)
    assert again['status'] == 'done', 're-plan not done'
    return out, info


# ------------------------------------------------------------------------------------------------ CLI
def _generalbank(tree):
    """(relative path, file) of generalbank.drm in the trees joined with ',' (a later tree wins), or (None, None)"""
    import dtp_audit as DA
    f = sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], {GB}).items())
    return f[-1] if f else (None, None)


def scan(tree, rules, report=None):
    """what a fix would add -> exit code (0 nothing, 1 something, 2 no generalbank / refused)"""
    rel, path = _generalbank(tree)
    if rel is None: print('scan: no %s in %s' % (GB, tree)); return 2
    X = xbox_inputs()
    po, pop = pc_objectlist(tree)
    print('%s: %s; PC object list: %s (%d ids)' % (rel, path, pop, len(po)))
    raw = open(path, 'rb').read(); D = DW.read(raw, 'le')
    out = []; todo = refused = 0
    for r in rules:
        ok, lines = proven(r)
        if not ok: print('%-10s base proof FAILED - %s' % (r, ' / '.join(lines[-2:]))); refused += 1; continue
        try:
            info = plan(r, D, X, po)
        except Refused as ex:
            print('%-10s REFUSED: %s' % (r, ex)); refused += 1
            out.append(dict(rule=r, rel=rel, status='refused', why=str(ex))); continue
        n = items(r, info); todo += n
        print('%-10s %s: %s, %d to add' % (r, rel, info['status'], n), flush=True)
        for l in info['lines']: print('    ' + l)
        out.append(dict(rule=r, rel=rel, status=info['status'], add=n, lines=info['lines']))
    print('scan: %s md5 %s, %d item(s) to add, %d rule(s) refused' % (rel, hashlib.md5(raw).hexdigest(), todo, refused))
    if report: json.dump(out, open(report, 'w', encoding='utf-8'), indent=1)
    return 2 if refused else (1 if todo else 0)


def fix_tree(tree, out_dir, rules):
    """write generalbank.drm with every rule applied to OUT_DIR/<rel> (each write proven), then re-scan it"""
    rel, path = _generalbank(tree)
    if rel is None: print('fix: no %s in %s' % (GB, tree)); return 2
    X = xbox_inputs()
    po, pop = pc_objectlist(tree)
    print('%s: %s; PC object list: %s (%d ids)' % (rel, path, pop, len(po)))
    raw = cur = open(path, 'rb').read(); done = []
    try:
        for r in rules:
            new, info = fix_drm(r, cur, X, po)
            for l in info['lines']: print('    %s: %s' % (r, l))
            if new is None: print('%-10s nothing to add' % r); continue
            cur = new; done.append((r, items(r, info), info['grow']))
            print('%-10s added %d, section +%d bytes, proof ok' % (r, items(r, info), info['grow']), flush=True)
    except Refused as ex:
        print('REFUSED: %s - not written' % ex); return 2
    except AssertionError as ex:
        print('proof failed (%s) - not written' % ex); return 1
    if not done: print('fix: nothing to add, nothing written'); return 0
    dst = os.path.join(out_dir, rel)
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    open(dst, 'wb').write(cur)
    assert open(dst, 'rb').read() == cur
    left = 0
    D = DW.read(open(dst, 'rb').read(), 'le')
    for r in rules:
        info = plan(r, D, X, po)
        left += items(r, info)
        if info['status'] != 'done': print('RE-SCAN %s: %s %d left' % (rel, r, items(r, info)))
    print('fix: wrote %s (%s), md5 %s (before %s), re-scan %d left' % (
        dst, ', '.join('%s %d' % (r, n) for r, n, g in done), hashlib.md5(cur).hexdigest(), hashlib.md5(raw).hexdigest(),
        left))
    return 1 if left else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rules = (opt(a, '--rules') or ','.join(DEFAULT_RULES)).split(',')
    rep = opt(a, '--report')
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, True, rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
