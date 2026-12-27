"""Typed record families: words of converted DLC DRMs that the generic converter wrote with the right bytes in the wrong
order for the field width. Every DTP without a same-size base twin takes the generic `convert` route, which classes
each word by the learned type-7 table (label key + Xbox value shape); where no base sample reached a field, a coarse
key answers. Four record families have a firm rule. Each rule re-derives its truth from base-game Xbox / PC pairs at
run time (`proof`, pinned counts), changes a word only where the PC word is ANOTHER BYTE ORDER of the Xbox word
(anything else is kept and counted), and proves every write (decoded DRM differs only in the planned bytes, file /
section headers and relocations identical, re-plan 0).

Rules (applied in this order by `fix`):
  basecopy   type-7 DTPs whose Xbox payload equals the base Xbox DTP of the same id (one Xbox content in the base game;
             the PC id = the converter's base id map, one PC content): payload = the PC base copy word for word; a
             36-byte DLC trailer {.., 9c6f3e84, size, .., cafebabe} after the payload is kept (unread on PC); the
             payload relocations must equal the PC base copy's
  introtyped unit DTP (Level+0x74 target) intro data: intro +0x7c u32 (s32), intro data blocks by (PC object id, block
             size) with one byte order over every base intro of BASE_UNITS, name strings (>= 8 printable bytes at a
             pointer target) raw; the root +0xa4 block +0x90 / +0x94 has no rule over the base units, but the unit's
             own base twin (the l7_* unit whose Level shares >= 50 % of the non-zero Xbox words at the same offset)
             decides where its Xbox word is the same (root_twin_words); the water volume blocks (object 7) +0x10 /
             +0x4c as u16 pairs (s16) before every other rule (water_table: base units of the PC unit list).
             Then the unit-DTP pointer-path table: every pointer-target region of the unit DTP labelled by its pointer
             path from the root (intros by object name), base samples of all base units with an Xbox + PC unit DTP of
             the same intro count / names, tiers K1 exact (label, size, offset) -> KS root/+1a4 stride 0x100 -> KA
             alias -> K3 last step wild; a tier decides when the intersection of its samples' byte orders gives ONE
             wanted word for this Xbox word, no sample is 'other' and >= TABLE_MIN votes come from base samples of the
             same zero / non-zero byte shape as the DLC word; the rules above win where they speak. Not the word unit
             DTP 23100 +0x6268 (TABLE_EXCLUDE: a curve record word another rule owns)
  uberact    uber action argument words (action record 16 B {kind, +4, +8, +0xc}, walk uber_actions) with a firm base
             rule per (kind, word): >= UBER_ACT_MIN informative base samples of one byte order, no sample in another
             permutation / no byte order (uberact_table; kind 2 / 3 +4 = play-anim requests, not ruled here). Today
             kind 6 +4 raw (reader 0x4837d0 `mov dl, [ecx]`), kind 11 / 20 +4 s32
  plexswitch SoundPlex node type 9 records (Xbox: record count byte +6, records 0x1c B at [+8]): record +0 = s16 of the
             Xbox word (readers 0x587ff6 / 0x592728 `movzx word`; 1 of the 934 informative base samples fits s16
             only, so not s16b2); DTPs paired by position with the same id or the base id map

Inputs (all produced by the repository's own tools, nothing from a private work folder):
  base archives     tools/locals.py SRC 'xbase' / 'xbase2' (Xbox layer1 / layer2) and 'pcbig' (PC bigfile.000)
  DLC packs         tools/convert_dlc.py raw_dlc (R, PACKS)
  converter store   work/generic/store.pkl (tools/generic_store.py) and the base id map (dlc_generic.DlcIds)
  base pair cache   work/generic/pairs.pkl + pairs_patch.pkl (tools/generic_cache.py): PC contents per DTP id
  object / unit lists  work/generic/lists (pc_objectlist.txt, pc_unitlist.txt, xbox_objectlist.txt or, without it,
                    ids 1..821 of xboxtu_objectlist.txt, dlc_pack10 / dlc_pack11_objectlist.txt)
  PC file list      ref/yura-release/FileLists/Tomb Raider Underworld (PC).txt

Modes (from the repository root; read-only except `fix`):
  python -I tools/typed_family_fix.py proof [--rules a,b] [--report R.json]
        base proof of every rule: exit 1 when a pinned count differs or a base word contradicts a rule
  python -I tools/typed_family_fix.py scan TREE[,TREE2] [--rules a,b] [--names a.drm,b.drm] [--report R.json]
        per DRM / rule the words a fix would change (nothing written); exit 1 when any, 2 when no DRM found its Xbox
        original (check the pack paths); several trees joined with ',' (a later relative name wins)
  python -I tools/typed_family_fix.py fix TREE OUT_DIR [--rules a,b] [--names a.drm,b.drm]
        the rules one after another on every DRM; changed files go to OUT_DIR/<relative path> (each write proven as
        in fix_drm), then the written files are re-scanned with all rules; exit 1 when a re-scan still finds words
        or a write failed its proof
Library: fix_drm(rule, XD, raw, rel) -> (new raw or None, changes [(section index, offset, old, new, section id, tag)],
  info dict(rows, kept, notes)); proven(rule) -> (ok, lines) once per process.
"""
import sys, os, struct, collections, json, io, contextlib, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW

RULES = ('basecopy', 'introtyped', 'uberact', 'plexswitch')
PERMS = {'s32': (3, 2, 1, 0), 's16': (1, 0, 3, 2), 'raw': (0, 1, 2, 3)}
# u16 / u8 mixes (unit-DTP path table): b2s16 = bytes 0, 1 in place + u16 at byte 2, s16b2 = u16 at byte 0
XPERMS = dict(PERMS, b2s16=(0, 1, 3, 2), s16b2=(1, 0, 2, 3))
# introtyped path table
TABLE_MIN = 10                     # votes a tier key needs
TABLE_EXCLUDE = {(23100, 0x6268): 'rule conflict (fp rule s32, path table K1 s16) - a word of a 0xb0 curve record, '
                                  'owned by another rule'}
PC_FILELIST = 'Tomb Raider Underworld (PC).txt'     # in names.L (the yura-release FileLists folder)
XBOX_BASE_LIST = 'xbox_objectlist.txt'
XBOX_TU_LIST = 'xboxtu_objectlist.txt'
XBOX_BASE_MAX = 821               # the TU list keeps the base ids 1..821 (same names) and appends the DLC objects
UBER_MAGIC = 0x8080b00b
UBER_ANIM_KINDS = (2, 3)      # action kinds whose argument +4 is a play-anim request {u16 mode, u16 anim} (not uberact)
UBER_ACT_WORDS = (4, 8, 12)   # uberact: argument words of an action record {kind, +4, +8, +0xc}
UBER_ACT_MIN = 3              # uberact: informative base samples a (kind, word) rule needs
PLEX_CLS = 's16'              # plexswitch: SoundPlex type-9 record +0 (calibrated with s16b2: ok 933 / contra 1)
CAFE = b'\xca\xfe\xba\xbe'
TRAILER = 36
L7_UNITS = ('l7_arctic_sea', 'l7_helheim01', 'l7_helheim02', 'l7_helheim03', 'l7_helheim_hall01', 'l7_helheim_hall02',
            'l7_himalaya_end', 'l7_monastery', 'l7_thin_ice', 'l7_yggdrasil', 'l7_yggdrasil_end', 'l7_yggdrasil_hall01',
            'l7_yggdrasil_hall02')
# introtyped: the base units whose intros give the (object, block size) table
BASE_UNITS = ('l7_yggdrasil_end', 'l7_yggdrasil_hall02', 'l7_yggdrasil_hall01', 'l7_yggdrasil')
TWIN_MIN = 0.5               # unit twin: share of the DLC Level's non-zero Xbox words equal at the same offset
TWIN_MIN_WORDS = 256         # ... and at least this many: unrelated l7 units share up to 9 words of the Level head,
                             # a tiny Level (dlc2_costumes 0xa0 B: 9 of 14) is no twin

# pinned base counts; `proof` fails when a count differs or a base word contradicts the rule
PROOF_EXPECT = {
    'uberact': {'dtps': 195, 'rules': 3, 'ok': 46, 'amb': 88, 'contra': 0, 'rule_keys': '6+4:raw 11+4:s32 20+4:s32'},
    'plexswitch': {'dtps': 138, 'ok': 934, 'amb': 128, 'contra': 0},
    'basecopy': {'ids_one_xbox_content': 8979, 'ok': 8979, 'contra': 0},
    'introtyped': {'units': 4, 'intros': 595, 'keys': 10, 'keys_with_rules': 10, 'rule_words': 181, 'i7c_u32': 595,
                   'contra': 0, 'root_block_not_one_order': 1, 'string_raw': 1167,
                   # unit-DTP path table (81 base units, 77 with equal intro count / names)
                   'tbl_units_all': 81, 'tbl_units': 77, 'tbl_samples': 774257, 'tbl_keys_K1': 254442, 'tbl_keys_KS': 64,
                   'tbl_keys_K3': 186022, 'loo_K1_n': 315349, 'loo_K1_wrong': 3,
                   'loo_K3_n': 203862, 'loo_K3_wrong': 21, 'loo_KS_n': 19526, 'loo_KS_wrong': 0,
                   # water volume +0x4c / +0x10 u16 pairs (21 base units of the PC unit list, 55 volumes)
                   'wv_units': 21, 'wv_volumes': 55, 'wv4c_ok': 13, 'wv4c_amb': 42, 'wv10_ok': 55, 'wv10_id_same': 0,
                   'wv10_id_renumbered': 55},
}


def perm(w, c): return bytes(w[i] for i in PERMS[c])


def byteorder(x, p):
    """p is some byte order of x (the same four bytes)"""
    return len(x) == 4 and len(p) == 4 and sorted(x) == sorted(p)


def cls(x, p):
    """'s32' / 's16' / 'raw' (one byte order), 'amb' (several: symmetric bytes), 'perm' (another permutation),
    'other' (no byte order of x)"""
    c = [n for n, pm in PERMS.items() if bytes(x[i] for i in pm) == p]
    if not c: return 'perm' if byteorder(x, p) else 'other'
    return c[0] if len(c) == 1 else 'amb'


def slots(s, e):
    """pointer / id offsets of a section (both kinds of relocation slot)"""
    r = R.parse(bytes(s.reloc) if hasattr(s, 'reloc') else s['reloc'], e)
    return set(r.pointer_offsets()) | set(r.id_offsets())


# ------------------------------------------------------------------------------------------------ shared inputs
_ST = {}


def archive_paths():
    """(Xbox layer1 / layer2 paths, PC bigfile.000 path) from tools/locals.py SRC"""
    import locals as LC
    return [LC.SRC['xbase'][0], LC.SRC['xbase2'][0]], LC.SRC['pcbig'][0]


def list_path(n):
    """path of an object / unit list in tools/objlists.py LISTS (work/generic/lists)"""
    import objlists as OL
    return os.path.join(OL.LISTS, n)


def pc_filelist():
    """path of the PC file list (tools/names.py L)"""
    from names import L
    return L + PC_FILELIST


def pc_content_count():
    """{PC DTP id: number of different PC contents} over the PC side of the base pair cache (generic_cache.load_pairs:
    pairs.pkl + pairs_patch.pkl), contents told apart by md5(data)[:16]"""
    from generic_cache import load_pairs
    keys = set()
    for nm, (x, p) in load_pairs().items():
        for s in p[1]:
            if s['type'] != 7 or s['data'] is None: continue
            keys.add((s['id'], hashlib.md5(s['data']).hexdigest()[:16]))
    return collections.Counter(i for i, h in keys)


def store():
    """(store, ids, pc content count per PC DTP id) of the generic converter (work/generic/store.pkl, idmap)"""
    if 'st' not in _ST:
        import dtpid_sweep as DS
        st, ids = DS.ctx()
        _ST['st'] = (st, ids, pc_content_count())
    return _ST['st']


def base_pairs7():
    """[(xbox id, pc id, xbox rec, pc rec)] of the same-size type-7 base pairs of the store"""
    if 'p7' not in _ST:
        st, ids, _ = store()
        out = []
        for (t, x), xb in st['xb_store'].items():
            if t != 7: continue
            p = ids.base[7].get(x)
            pc = st['pc_store'].get((7, p)) if p is not None else None
            if pc is None or len(pc['data']) != len(xb['data']): continue
            out.append((x, p, xb, pc))
        _ST['p7'] = out
    return _ST['p7']


_UNITS = {}
UNITS_KEPT = 4             # whole DRMs: all of them together are 6 GB


def base_unit(name):
    """(Xbox Drm, PC Drm) of a base unit (Xbox layer1 / layer2, PC bigfile.000) or (None, None); the last few are kept"""
    if name not in _UNITS:
        from archive import Archive
        from names import crc
        xlayers, pcbig = archive_paths()
        X = P = None
        for path in xlayers:
            A = Archive(path, 'be')
            r = [q for q in A.find(crc('xenon-w\\' + name + '.drm')) if q['spec'] == 0xffffffff]
            if r: X = DW.read(A.read(r[0]), 'be'); break
        A = Archive(pcbig, 'le')
        r = [q for q in A.find(crc('pc-w\\' + name + '.drm')) if q['spec'] == 0xffffffff]
        if r: P = DW.read(A.read(r[0]), 'le')
        while len(_UNITS) >= UNITS_KEPT: del _UNITS[next(iter(_UNITS))]
        _UNITS[name] = (X, P)
    return _UNITS[name]


def pairs(XD, PD):
    import converter_faults_fix as CF
    return CF.pairs_by_position(XD, PD)


# ------------------------------------------------------------------------------------------------ detectors
class _Sec:
    def __init__(self, data, reloc, e):
        self.d = data; self.e = '<' if e == 'le' else '>'
        self.ptr = dict(R.parse(reloc, e).internal)

    def u32(self, o):
        return struct.unpack_from(self.e + 'I', self.d, o)[0] if 0 <= o <= len(self.d) - 4 else None


def uber_actions(data, reloc, e):
    """[(action offset, kind)] of an uber object DTP: DTP +0xc8 -> U (U+4 = 0x8080b00b), U+8 DESC count, U+0xc -> DESCs
    (strides 0x54 / 0x60 / 0x40 .. 0xfc, the first whose node pointers are all relocated); DESC +4 node count, +8 ->
    nodes (28 B: +0x14 action count, +0x18 -> actions 16 B); every action of every node"""
    p = _Sec(data, reloc, e)
    U = p.ptr.get(0xc8)
    if U is None or p.u32(U + 4) != UBER_MAGIC: return []
    nd = p.u32(U + 8); D0 = p.ptr.get(U + 0xc)
    if D0 is None or not nd or nd > 64: return []
    stride = next((s for s in [0x54, 0x60] + list(range(0x40, 0x100, 4))
                   if all(p.ptr.get(D0 + s * m + 8) is not None for m in range(nd))), None)
    if stride is None: return []
    out = set()
    for m in range(nd):
        D = D0 + stride * m
        n_nodes = p.u32(D + 4); N = p.ptr.get(D + 8)
        if N is None or not n_nodes or n_nodes > 500: continue
        for k in range(n_nodes):
            out.update(_node_actions(p, N + 28 * k))
    return sorted(out)


def _node_actions(p, nb):
    na = p.u32(nb + 0x14); A = p.ptr.get(nb + 0x18)
    if A is None or not na or na > 200: return []
    acts = ((A + 16 * j, p.u32(A + 16 * j)) for j in range(na))
    return [(a, kind) for a, kind in acts if kind is not None]


def uberact_table():
    """(base uber DTPs with actions, {(kind, word): Counter of cls}, {(kind, word): byte order}) - a rule is firm when
    >= UBER_ACT_MIN informative base samples have ONE byte order and no sample is 'perm' / 'other'; kind 2 / 3 +4 are
    play-anim requests and not ruled here"""
    if 'ua' in _ST: return _ST['ua']
    stat = collections.defaultdict(collections.Counter); dtps = 0
    for x, pid, xb, pc in base_pairs7():
        if R.parse(xb['reloc'], 'be').internal != R.parse(pc['reloc'], 'le').internal: continue
        acts = uber_actions(pc['data'], pc['reloc'], 'le')
        if not acts: continue
        dtps += 1
        sl = slots(xb, 'be') | slots(pc, 'le')
        for a, kind in acts:
            for w in UBER_ACT_WORDS:
                o = a + w
                if o in sl or o + 4 > len(pc['data']): continue
                stat[(kind, w)][cls(xb['data'][o:o + 4], pc['data'][o:o + 4])] += 1
    rules = {}
    for key, c in stat.items():
        if key[0] in UBER_ANIM_KINDS and key[1] == 4: continue
        inf = {k: v for k, v in c.items() if k in PERMS}
        bad = c.get('perm', 0) + c.get('other', 0)
        if len(inf) == 1 and sum(inf.values()) >= UBER_ACT_MIN and not bad: rules[key] = list(inf)[0]
    _ST['ua'] = (dtps, stat, rules)
    return _ST['ua']


def s9_rec0(d, reloc):
    """offsets of the record +0 words of every SoundPlex type-9 node (Xbox BE data): node target tg (relocated, a node
    itself), records at [tg + 8], count = byte tg + 6 (1 .. 32), 0x1c B each, every record +0x18 relocated"""
    import soundplex_wave_id_fix as SW
    nd, it, _ = SW.plex_nodes(d, reloc, 'be')
    out = set()
    for off, (t, tg) in nd.items():
        if t != 9 or tg + 12 > len(d): continue
        if tg not in it or it[tg] not in nd or (tg + 8) not in it: continue
        a = it[tg + 8]; n = d[tg + 6]
        if not 1 <= n <= 32 or a + 0x1c * n > len(d): continue
        if any((a + 0x1c * r + 0x18) not in it for r in range(n)): continue
        out.update(a + 0x1c * r for r in range(n))
    return sorted(out)


def trailer_at(xd):
    """offset of the 36-byte DLC trailer (cafebabe at the end) or None"""
    return len(xd) - TRAILER if len(xd) >= TRAILER and xd[-4:] == CAFE else None


def unit_dtp(D, e):
    """section index of the unit DTP (Level+0x74 external target) or None"""
    if not D.sections or D.sections[0].type != 0: return None
    for si, so, do in R.parse(bytes(D.sections[0].reloc), e).external:
        if so == 0x74 and si < len(D.sections) and D.sections[si].type == 7: return si
    return None


def intros(u, e):
    """[(record offset, PC/Xbox object id, data pointer or None, data block size)] of a unit DTP (0x90-byte records,
    count +0xc, array +0x10; block size = distance to the next pointer target)"""
    E = '<' if e == 'le' else '>'
    d = bytes(u.data); ptr = dict(R.parse(bytes(u.reloc), e).internal)
    a = ptr.get(0x10)
    if a is None or len(d) < 0x14: return [], ptr
    n = struct.unpack_from(E + 'I', d, 0xc)[0]
    if a + 0x90 * n > len(d): return [], ptr
    tg = sorted(set(ptr.values()))
    import bisect
    out = []
    for k in range(n):
        o = a + 0x90 * k
        obj = struct.unpack_from(E + 'H', d, o + 0x50)[0]
        dp = ptr.get(o + 0x78)
        dsz = 0
        if dp is not None:
            j = bisect.bisect_right(tg, dp)
            dsz = (tg[j] if j < len(tg) else len(d)) - dp
        out.append((o, obj, dp, dsz))
    return out, ptr


def name_strings(xd, xptr):
    """word offsets of the name strings of a section: NUL-terminated runs of >= 8 printable bytes with >= 3 letters at
    a 4-aligned pointer target (e.g. 'SIGNALS|Yggdrasil_END')"""
    out = set()
    for t in set(xptr.values()):
        if t % 4 or t >= len(xd): continue
        z = xd.find(b'\0', t, t + 256)
        if z < 0 or z - t < 8: continue
        s = xd[t:z]
        if not all(0x20 <= c < 0x7f for c in s) or sum(chr(c).isalpha() for c in s) < 3: continue
        out |= set(range(t, z + 1, 4))
    return out


# ------------------------------------------------------------------------------------------------ base tables
def intro_table():
    """from the intros of BASE_UNITS: (classes of intro +0x7c, {(obj, size): {w: class}} with one byte order,
    classes of root +0xa4 block +0x90 / +0x94, classes of name-string words, statistics)"""
    if 'it' in _ST: return _ST['it']
    i7c = collections.Counter(); D = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    root = collections.Counter(); strs = collections.Counter(); st = collections.Counter()
    for name in BASE_UNITS:
        X, P = base_unit(name)
        if X is None or P is None: st['missing'] += 1; continue
        kx, kp = unit_dtp(X, 'be'), unit_dtp(P, 'le')
        if kx is None or kp is None: st['no unit DTP'] += 1; continue
        ux, up = X.sections[kx], P.sections[kp]
        if len(ux.data) != len(up.data): st['unit DTP size differs'] += 1; continue
        st['units'] += 1
        IX, px = intros(ux, 'be'); IP, pp = intros(up, 'le')
        xd, pd = bytes(ux.data), bytes(up.data)
        for (xo, xobj, xdp, xsz), (po, pobj, pdp, psz) in zip(IX, IP):
            st['intros'] += 1
            i7c[cls(xd[xo + 0x7c:xo + 0x80], pd[po + 0x7c:po + 0x80])] += 1
            if xdp is None or pdp is None or xsz != psz: continue
            for w in range(0, psz - 3, 4):
                c = cls(xd[xdp + w:xdp + w + 4], pd[pdp + w:pdp + w + 4])
                D[(pobj, psz)][w][c] += 1
        rb = pp.get(0xa4); rbx = px.get(0xa4)
        if rb is not None and rbx is not None:
            for w in (0x90, 0x94): root[cls(xd[rbx + w:rbx + w + 4], pd[rb + w:rb + w + 4])] += 1
        for o in name_strings(xd, px):
            if o + 4 <= len(xd): strs[cls(xd[o:o + 4], pd[o:o + 4])] += 1
    rules = {}
    for key, ws in D.items():
        for w, c in ws.items():
            inf = {k: v for k, v in c.items() if k != 'amb'}
            if len(inf) == 1 and next(iter(inf)) in PERMS: rules.setdefault(key, {})[w] = next(iter(inf))
    st['keys'] = len(D); st['keys_with_rules'] = len(rules); st['rule_words'] = sum(len(v) for v in rules.values())
    _ST['it'] = (i7c, rules, root, strs, st)
    return _ST['it']


# Water volume intro data block (PC object id 7, 0xc0 B): two u16-pair words the BASE_UNITS (no water volume) give no
# rule for: +0x4c {u16 a, u16 flags} (PC ProcessIntroData 0x6ac720 reads +0x4e as the zone flags -> +0x7c, +0x4c ->
# +0xc0) and +0x10 {u16, u16 intro id of a linked instance} (+0x12 -> INSTANCE_Find, zone +0xb4). Both s16 (the DLC
# intro ids are not renumbered; the base pairs renumber +0x12 with the unit's intros). Proof: water_table() over the
# base units of the PC unit list (volumes paired by rounded position). docs/ENGINE.md 11.1.
WATER_OBJ = 7
WATER_U16 = {0x10: 's16', 0x4c: 's16'}
WATER_UNITLIST = 'pc_unitlist.txt'


def water_table():
    """counts over the watervolume intros of the base units (Xbox layer1 / layer2 vs PC bigfile, paired by rounded
    position): +0x4c byte order, +0x10 first u16 in place + second u16 = the PC id of the same unit intro"""
    if 'wv' in _ST: return _ST['wv']
    got = collections.Counter()
    names = [l.strip().split('\\')[-1] for l in open(list_path(WATER_UNITLIST)) if '\\' in l]      # 'levels\l1\l1_baldrs_hall'
    for nm in names:
        if nm.startswith('dlc') or nm.startswith('container'): continue
        X, P = base_unit(nm)
        if X is None or P is None: continue
        kx, kp = unit_dtp(X, 'be'), unit_dtp(P, 'le')
        if kx is None or kp is None: continue
        ux, up = X.sections[kx], P.sections[kp]
        IX, px = intros(ux, 'be'); IP, pp = intros(up, 'le')
        xd, pd = bytes(ux.data), bytes(up.data)
        def vols(I, d, E):
            out = {}
            for o, obj, dp, sz in I:
                if obj != WATER_OBJ or dp is None or sz < 0x50: continue
                out[tuple(round(v) for v in struct.unpack_from(E + '3f', d, o + 0x10))] = (o, dp)
            return out
        VX, VP = vols(IX, xd, '>'), vols(IP, pd, '<')
        common = sorted(set(VX) & set(VP))
        if not common: continue
        # the converter's base intro id map (generic_type0 space 113, unit_ids: Xbox intro uniqueID -> PC uniqueID)
        if 'wv_imap' not in _ST:
            import generic_type0 as G0
            _ST['wv_imap'] = G0.space_maps().get(G0.INTRO, {})
        imap = _ST['wv_imap']
        got['wv_units'] += 1
        for k in common:
            (xo, xdp), (po, pdp) = VX[k], VP[k]
            got['wv_volumes'] += 1
            c = cls(xd[xdp + 0x4c:xdp + 0x50], pd[pdp + 0x4c:pdp + 0x50])
            got['wv4c_' + ('ok' if c == 's16' else 'amb' if c == 'amb' else 'contra')] += 1
            # +0x10: the PC keeps the u16 pair layout {u16 a in place, u16 intro id}; the id itself is renumbered with the
            # unit's intro block (l1_* +1, l2_* / l7_* other offsets; not in the space-113 map) - so the proof is the
            # layout: first half equal, second half non-zero exactly when the Xbox one is (s32 would move the id to +0x10)
            xa, xb = struct.unpack_from('>HH', xd, xdp + 0x10); pa, pb = struct.unpack_from('<HH', pd, pdp + 0x10)
            ok = xa == pa and (xb == 0) == (pb == 0) and (xb, pb) != (0, 0) or (xa, xb) == (pa, pb)
            got['wv10_' + ('ok' if ok else 'contra')] += 1
            if ok and xb: got['wv10_id_same' if pb == xb else 'wv10_id_renumbered'] += 1
            if not ok: _ST.setdefault('wv_bad', []).append((nm, xa, xb, pa, pb, imap.get(xb)))
    _ST['wv'] = got
    return got


def l7_levels():
    """{name: (Xbox Level bytes, PC Level bytes, slot offsets of both)} of the l7_* base units"""
    if 'l7' not in _ST:
        out = {}
        for n in L7_UNITS:
            X, P = base_unit(n)
            if X is None or P is None or X.sections[0].type != 0 or P.sections[0].type != 0: continue
            out[n] = (bytes(X.sections[0].data), bytes(P.sections[0].data), slots(X.sections[0], 'be') | slots(P.sections[0], 'le'))
        _ST['l7'] = out
    return _ST['l7']


def level_twin(lx):
    """(name, equal words, non-zero words, Xbox Level, PC Level, slots) of the best l7 twin of a DLC Level (Xbox bytes)
    with >= TWIN_MIN of its non-zero words (and >= TWIN_MIN_WORDS) equal at the same offset, or None"""
    nz = sum(1 for w in range(len(lx) // 4) if lx[4 * w:4 * w + 4] != b'\0\0\0\0')
    best = None
    for n, (bx, bp, sl) in l7_levels().items():
        m = min(len(bx), len(lx)) // 4
        eq = sum(1 for w in range(m) if bx[4 * w:4 * w + 4] == lx[4 * w:4 * w + 4] and bx[4 * w:4 * w + 4] != b'\0\0\0\0')
        if best is None or eq > best[1]: best = (n, eq, nz, bx, bp, sl)
    if best is None or not nz or best[1] < TWIN_MIN * nz or best[1] < TWIN_MIN_WORDS: return None
    return best


def root_twin_words(XD, ux, px, pp, w):
    """root +0xa4 block +0x90 / +0x94 of a DLC unit DTP from the unit's base twin (the l7 unit whose Level is the
    level_twin of the DLC Level): where the DLC Xbox word equals the twin's Xbox word, w[offset] = the twin's PC word
    (bytes). -> notes"""
    if not XD.sections or XD.sections[0].type != 0: return []
    tw = level_twin(bytes(XD.sections[0].data))
    if tw is None: return []
    X, P = base_unit(tw[0])
    if X is None or P is None: return []
    kx, kp = unit_dtp(X, 'be'), unit_dtp(P, 'le')
    if kx is None or kp is None: return []
    bx, bp = X.sections[kx], P.sections[kp]
    bpx, bpp = dict(R.parse(bytes(bx.reloc), 'be').internal), dict(R.parse(bytes(bp.reloc), 'le').internal)
    rbx, rb, brx, brp = px.get(0xa4), pp.get(0xa4), bpx.get(0xa4), bpp.get(0xa4)
    if None in (rbx, rb, brx, brp) or rbx != rb: return []
    xd, bxd, bpd = bytes(ux.data), bytes(bx.data), bytes(bp.data)
    out = []
    for q in (0x90, 0x94):
        xw, twx, twp = xd[rbx + q:rbx + q + 4], bxd[brx + q:brx + q + 4], bpd[brp + q:brp + q + 4]
        if len(xw) == 4 and xw == twx and byteorder(twx, twp):
            w[rb + q] = twp
            out.append('root block +%#x: Xbox %s = twin %s Xbox -> twin PC %s' % (q, xw.hex(), tw[0], twp.hex()))
    return out


# ------------------------------------------------------------------------------------------------ unit-DTP path table
def xperm(w, c): return bytes(w[i] for i in XPERMS[c])


_FITS, _SAME = {}, {}     # millions of samples, a few thousand word pairs, a few dozen sets: each kept once


def fits(x, p):
    """the byte orders of XPERMS that turn the Xbox word x into the PC word p (empty = 'other')"""
    k = x + p; f = _FITS.get(k)
    if f is None:
        f = frozenset(c for c in XPERMS if xperm(x, c) == p); f = _FITS[k] = _SAME.setdefault(f, f)
    return f


def objlist(n):
    """{id: name} of an object list (list_path); the base Xbox list falls back to the ids 1..XBOX_BASE_MAX of the TU list
    when xbox_objectlist.txt is not there (the TU list keeps the base ids and names)"""
    path, top = list_path(n), None
    if n == XBOX_BASE_LIST and not os.path.exists(path): path, top = list_path(XBOX_TU_LIST), XBOX_BASE_MAX
    d = {}
    for l in open(path, encoding='latin-1').read().splitlines()[1:]:
        if ',' not in l: continue
        i, s = l.split(',', 1)
        if top is None or int(i) <= top: d[int(i)] = s.strip()
    return d


def dlc_names():
    """object id -> name for DLC units: Xbox base list + pack10 + pack11 (they agree on every common id)"""
    if 'dn' not in _ST:
        d = objlist(XBOX_BASE_LIST)
        for n in ('dlc_pack10_objectlist.txt', 'dlc_pack11_objectlist.txt'):
            if os.path.exists(list_path(n)): d.update(objlist(n))
        _ST['dn'] = d
    return _ST['dn']


def labels(data, ptr, intr, name_of):
    """{region start: (label, size)}, start(o): every pointer-target region of a unit DTP labelled by its pointer path
    (BFS from the root; the intro array = ('intros',); a region reached from intro k at intro offset r = (object name of
    intro k, 'i+r'); from region L at offset r = L + ('+r',))"""
    import bisect
    T = sorted(set(ptr.values()) | {0})
    T = [t for t in T if t < len(data)]
    size = {t: (T[i + 1] if i + 1 < len(T) else len(data)) - t for i, t in enumerate(T)}

    def start(o):
        i = bisect.bisect_right(T, o) - 1
        return T[i] if i >= 0 else 0
    ia = ptr.get(0x10); n = len(intr)
    lab = {0: ('root',)}
    if ia is not None: lab[ia] = ('intros',)
    src = collections.defaultdict(list)
    for s, t in ptr.items(): src[start(s)].append((s, t))
    q = collections.deque([0] + ([ia] if ia is not None else []))
    while q:
        rs = q.popleft(); L = lab[rs]
        for s, t in sorted(src.get(rs, [])):
            if t not in size or t in lab: continue
            if L == ('intros',) and ia is not None and ia <= s < ia + 0x90 * n:
                k, r = divmod(s - ia, 0x90); lab[t] = (name_of(k), 'i+%x' % r)
            else:
                lab[t] = L + ('+%x' % (s - rs),)
            q.append(t)
    return {t: (lab.get(t, ('unreached',)), size[t]) for t in T}, start


def alias(n):
    for a, b in (('_dlc2_', ''), ('_dlc1_', ''), ('_dlc_', ''), ('dlc2_', ''), ('dlc1_', ''), ('dlc_', '')):
        if a in n: n = n.replace(a, b)
    return n.strip('_')


def shape(w):
    """zero / non-zero mask of the four bytes (the table's votes come only from base samples of the DLC word's shape)"""
    return (w[0] != 0, w[1] != 0, w[2] != 0, w[3] != 0)


class Votes:
    """byte-order votes of one table key (strict, shape votes): decided for an Xbox word when the intersection of all
    sample sets gives one wanted word, no sample is 'other' and >= TABLE_MIN samples OF THE SAME BYTE SHAPE as the word
    alone fix that word (without the shape condition the table typed DLC words the base never showed in that shape -
    triggervolume +0x24 / +0x3c 01000000 from base 00000001 samples)"""
    __slots__ = ('f', 'units', 'other')

    def __init__(self): self.f = collections.Counter(); self.units = set(); self.other = 0

    def add(self, f, unit, sh):
        self.units.add(unit)
        if not f: self.other += 1
        else: self.f[(f, sh)] += 1

    def decide_for(self, xw):
        if not self.f and not self.other: return None, 'no sample'
        C = None
        for f, sh in self.f: C = set(f) if C is None else C & f
        if self.other or not C: return None, 'contradictory'
        if len({xperm(xw, c) for c in C}) != 1: return None, 'ambiguous for this word'
        mx = shape(xw)
        v = sum(n for (f, sh), n in self.f.items() if sh == mx and len({xperm(xw, c) for c in f}) == 1)
        if v < TABLE_MIN: return None, 'too few'
        return sorted(C)[0], 'votes %d' % v


def tier_keys(lab, sz, ro):
    """tiers K1 / KS / KA / K3; a size-only tier is NOT used (it typed the float records of DLC 1 dlc_caverns 20872
    root/+20/+14/+68/+4/+b8 (0x160) and dlc_dungeon 20258 as u16 pairs from unrelated base regions of the same size)"""
    if lab == ('intros',): return [('K1', (lab, 0x90, ro % 0x90))]
    k = [('K1', (lab, sz, ro))]
    if lab == ('root', '+1a4') and sz % 0x100 == 0: k.append(('KS', ro % 0x100))   # as the base side (0x100 records)
    if lab[0] not in ('root', 'intros') and alias(lab[0]) != lab[0]: k.append(('KA', ((alias(lab[0]),) + lab[1:], sz, ro)))
    if len(lab) >= 2: k.append(('K3', (lab[:-1] + ('*',), sz, ro)))
    return k


def judge(T, lab, sz, ro, xw):
    """(tier, byte order or None, why): the first tier with a sample decides; a contradictory / ambiguous tier stops"""
    for tn, k in tier_keys(lab, sz, ro):
        s = T[tn].get(k)
        if s is None: continue
        c, why = s.decide_for(xw)
        if c: return tn, c, why
        if why in ('too few', 'no sample'): continue
        return tn, None, why
    return '-', None, 'no base key with votes'


def table_units():
    """[(name, Xbox unit DTP, Xbox ptr, Xbox intros, PC unit DTP, PC ptr, PC intros)] of every base unit (PC file list
    pc-w\\*.drm with a Level+0x74 unit DTP, Xbox DRM of the same name from layer1 / layer2)"""
    if 'tu' in _ST: return _ST['tu']
    from archive import Archive
    from names import crc
    xlayers, pcbig = archive_paths()
    names = [l.strip()[5:] for l in open(pc_filelist(), encoding='utf-8', errors='ignore')
             if l.lower().startswith('pc-w\\') and l.strip().lower().endswith('.drm') and '\\' not in l.strip()[5:]]
    P = Archive(pcbig, 'le'); XA = [Archive(p, 'be') for p in xlayers]

    def unit_of(raw, e):
        D = DW.read(raw, e)
        k = unit_dtp(D, e)
        if k is None: return None
        u = D.sections[k]
        I, ptr = intros(u, e)
        return u, ptr, I
    out = []
    for n in names:
        r = P.find(crc('pc-w\\' + n), 0xffffffff) or P.find(crc('pc-w\\' + n))
        if not r: continue
        try: pu = unit_of(P.read(r[0]), 'le')
        except Exception: continue
        if pu is None: continue
        xu = None
        for A in XA:
            q = A.find(crc('xenon-w\\' + n), 0xffffffff) or A.find(crc('xenon-w\\' + n))
            if q:
                try: xu = unit_of(A.read(q[0]), 'be')
                except Exception: pass
                break
        if xu is None: continue
        out.append((n, xu[0], xu[1], xu[2], pu[0], pu[1], pu[2]))
    _ST['tu'] = out
    return out


def table_samples():
    """[(unit, label, region size, region offset, Xbox word, fit set)] of the base units with the same intro count and
    the same intro object names on both sides; region pairs = same label + size; pointer words skipped"""
    if 'ts' in _ST: return _ST['ts']
    xn, pn = objlist(XBOX_BASE_LIST), objlist('pc_objectlist.txt')
    out, words = [], {}
    for name, ux, px, IX, up, pp, IP in table_units():
        if len(IX) != len(IP) or any(xn.get(a[1]) != pn.get(b[1]) for a, b in zip(IX, IP)): continue
        xd, pd = bytes(ux.data), bytes(up.data)
        LX, _ = labels(xd, px, IX, lambda k: xn.get(IX[k][1], '?'))
        LP, _ = labels(pd, pp, IP, lambda k: pn.get(IP[k][1], '?'))
        bx = {v[0]: (t, v[1]) for t, v in LX.items()}; bp = {v[0]: (t, v[1]) for t, v in LP.items()}
        for lab in set(bx) & set(bp):
            (tx, zx), (tp, zp) = bx[lab], bp[lab]
            if zx != zp or lab == ('unreached',): continue
            for w in range(0, zp - 3, 4):
                if tx + w in px or tp + w in pp: continue
                xw = xd[tx + w:tx + w + 4]; xw = words.setdefault(xw, xw)
                out.append((name, lab, zp, w, xw, fits(xw, pd[tp + w:tp + w + 4])))
    _ST['ts'] = out
    return out


def path_table():
    """{tier: {key: Votes}} over all base samples"""
    if 'pt' in _ST: return _ST['pt']
    T = {k: collections.defaultdict(Votes) for k in ('K1', 'KS', 'K3')}
    for un, lab, zp, w, xw, f in table_samples():
        sh = shape(xw)
        if lab == ('intros',): T['K1'][(lab, 0x90, w % 0x90)].add(f, un, sh); continue
        T['K1'][(lab, zp, w)].add(f, un, sh)
        if lab == ('root', '+1a4') and zp % 0x100 == 0: T['KS'][w % 0x100].add(f, un, sh)
        if len(lab) >= 2: T['K3'][(lab[:-1] + ('*',), zp, w)].add(f, un, sh)
    T = {k: dict(v) for k, v in T.items()}
    T['KA'] = T['K1']
    _ST['pt'] = T
    return T


def table_loo():
    """leave-one-unit-out per tier: {tier: (held-out decided samples, wrong)}"""
    idx = {k: collections.defaultdict(lambda: collections.defaultdict(list)) for k in ('K1', 'KS', 'K3')}
    for un, lab, zp, w, xw, f in table_samples():
        ks = [('K1', (lab, 0x90, w % 0x90))] if lab == ('intros',) else [('K1', (lab, zp, w))]
        if lab == ('root', '+1a4') and zp % 0x100 == 0: ks.append(('KS', w % 0x100))
        if lab != ('intros',) and len(lab) >= 2: ks.append(('K3', (lab[:-1] + ('*',), zp, w)))
        for tn, k in ks: idx[tn][k][un].append((xw, f))
    res = {}
    for tn, K in idx.items():
        right = wrong = 0
        for k, byu in K.items():
            if len(byu) < 2: continue
            for un, mine in byu.items():
                st = Votes()
                for o, lst in byu.items():
                    if o != un:
                        for xw, f in lst: st.add(f, o, shape(xw))
                for xw, f in mine:
                    if f and len({xperm(xw, c) for c in f}) != 1: continue      # held-out sample not informative
                    c, why = st.decide_for(xw)
                    if not c: continue
                    if f and xperm(xw, c) == xperm(xw, next(iter(f))): right += 1
                    else: wrong += 1
        res[tn] = (right + wrong, wrong)
    return res


def table_words(XD, PD, kx, kp, IX, px, IP, pp):
    """{offset: wanted PC word} of the unit DTP by the path table (labels from the PC section, intro names from the
    Xbox intros), {tier: n}, notes"""
    T = path_table(); nm = dlc_names()
    u, ux = PD.sections[kp], XD.sections[kx]
    pd, xd = bytes(u.data), bytes(ux.data)
    L, start = labels(pd, pp, IP, lambda k: nm.get(IX[k][1], '?x%d' % IX[k][1]))
    out = {}; tiers = collections.Counter(); notes = []
    for o in range(0, len(pd) - 3, 4):
        if o in pp: continue
        rs = start(o); lab, sz = L[rs]
        if lab == ('unreached',): continue
        xw = xd[o:o + 4]
        tn, c, why = judge(T, lab, sz, o - rs, xw)
        if not c: continue
        if (u.id, o) in TABLE_EXCLUDE:
            notes.append('unit DTP %d +%#x: %s - left alone' % (u.id, o, TABLE_EXCLUDE[(u.id, o)])); continue
        out[o] = xperm(xw, c); tiers[tn] += 1
    return out, tiers, notes


# ------------------------------------------------------------------------------------------------ proofs
def proof_counts(rule):
    """base-pair statistics of one rule -> dict (contra = base words that contradict the rule)"""
    got = collections.Counter()
    if rule == 'uberact':
        # the firm (kind, word) rules: samples of the rule's byte order (ok), symmetric (amb), any other (contra; 0 by
        # construction of a firm rule) - pinned with the rule keys
        dtps, stat, rules = uberact_table()
        got['dtps'] = dtps; got['rules'] = len(rules)
        for key, c in rules.items():
            st = stat[key]
            got['ok'] += st.get(c, 0); got['amb'] += st.get('amb', 0)
            got['contra'] += sum(v for kk, v in st.items() if kk not in (c, 'amb'))
        got['rule_keys'] = ' '.join('%d+%x:%s' % (k[0], k[1], v) for k, v in sorted(rules.items()))
    elif rule == 'plexswitch':
        # every type-9 record +0 word of the base pairs (same internal relocs): PC == PLEX_CLS of the Xbox word (ok),
        # every byte order gives the same bytes (amb), else contra
        for x, pid, xb, pc in base_pairs7():
            if R.parse(xb['reloc'], 'be').internal != R.parse(pc['reloc'], 'le').internal: continue
            offs = s9_rec0(xb['data'], xb['reloc'])
            if not offs: continue
            got['dtps'] += 1
            for o in offs:
                xw, pw = xb['data'][o:o + 4], pc['data'][o:o + 4]
                if len({xperm(xw, c) for c in XPERMS}) == 1: got['amb'] += 1
                elif pw == xperm(xw, PLEX_CLS): got['ok'] += 1
                else: got['contra'] += 1
    elif rule == 'basecopy':
        # global DTP ids: one Xbox content in the base game -> one PC content (every PC copy of the id is the same)
        st, ids, pcn = store()
        for (t, x), hs in st['xb_hash'].items():
            if t != 7 or len(hs) != 1: continue
            p = ids.base[7].get(x)
            if p is None or not pcn.get(p): continue
            got['ids_one_xbox_content'] += 1
            got['ok' if pcn[p] == 1 else 'contra'] += 1
    elif rule == 'introtyped':
        i7c, rules, root, strs, st = intro_table()
        got.update({'units': st['units'], 'intros': st['intros'], 'keys': st['keys'], 'keys_with_rules': st['keys_with_rules'],
                    'rule_words': st['rule_words']})
        got['i7c_u32'] = i7c['s32'] + i7c['other'] + i7c['amb']; got['contra'] += i7c['s16'] + i7c['raw'] + i7c['perm']
        # root +0xa4 block +0x90 / +0x94: no rule (the base units disagree) - counted for the record only
        got['root_block_not_one_order'] = int(len({k for k in root if k != 'amb'}) > 1)
        got['string_raw'] = strs['raw'] + strs['amb']; got['contra'] += sum(v for k, v in strs.items() if k not in ('raw', 'amb'))
        # unit-DTP path table: base units / samples / keys and the leave-one-unit-out result per tier (held-out
        # decided samples, wrong) - pinned like every other count
        got['tbl_units_all'] = len(table_units())
        S = table_samples(); got['tbl_units'] = len({s[0] for s in S}); got['tbl_samples'] = len(S)
        T = path_table()
        for tn in ('K1', 'KS', 'K3'): got['tbl_keys_' + tn] = len(T[tn])
        for tn, (n, bad) in sorted(table_loo().items()): got['loo_%s_n' % tn] = n; got['loo_%s_wrong' % tn] = bad
        # water volume +0x4c / +0x10 u16 pairs on the base units with water volumes
        wv = water_table()
        for k in ('wv_units', 'wv_volumes', 'wv4c_ok', 'wv4c_amb', 'wv10_ok', 'wv10_id_same', 'wv10_id_renumbered'):
            got[k] = wv[k]
        got['contra'] += wv['wv4c_contra'] + wv['wv10_contra']
    got.setdefault('contra', 0)
    return dict(got)


def proof(rules=None, strict=True, report=None):
    res = {}; ok = True
    for r in rules or RULES:
        got = proof_counts(r)
        exp = (PROOF_EXPECT or {}).get(r)
        good = got.get('contra', 0) == 0 and (exp is None or got == exp)
        ok = ok and good and exp is not None
        res[r] = dict(got=got, expect=exp, ok=good)
        print('%-10s %s  %s%s' % (r, 'PROVEN' if good and exp is not None else ('CALIBRATE' if exp is None else 'FAILED'),
                                  got, '' if exp is None or got == exp else ' (expected %s)' % exp), flush=True)
    print('proof: %s' % ('every rule holds on the base pairs' if ok else 'FAILED'))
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


# ------------------------------------------------------------------------------------------------ plan one DRM
def _want_rows(k, x, p, words, rows, kept, tag, sl):
    """words {offset: class or bytes}: rows += (k, off, xw, pw, want, tag) where the PC word is another byte order of
    the Xbox word; kept += the ones that are no byte order"""
    xd, pd = bytes(x.data), bytes(p.data)
    for o, c in sorted(words.items()):
        if o in sl or o + 4 > len(xd) or o + 4 > len(pd): continue
        xw, pw = xd[o:o + 4], pd[o:o + 4]
        want = perm(xw, c) if isinstance(c, str) else c
        if pw == want: continue
        if byteorder(xw, pw) and byteorder(xw, want): rows.append((k, o, xw, pw, want, tag))
        else: kept.append((k, o, xw, pw, want, tag))


def plan(rule, XD, PD, rel=''):
    """-> dict(rows=[(PC section index, offset, Xbox word, PC word, wanted word, tag)], kept=[...], notes=[...])"""
    rows, kept, notes = [], [], []
    if rule == 'uberact':
        # the firm (kind, word) rules of uberact_table on every action of the PC uber DTP
        rules = uberact_table()[2]
        for k, x, p in pairs(XD, PD):
            if x.type != 7 or p.type != 7 or x.id != p.id or len(x.data) != len(p.data): continue
            if UBER_MAGIC.to_bytes(4, 'little') not in bytes(p.data): continue
            acts = uber_actions(bytes(p.data), bytes(p.reloc), 'le')
            w = {a + wo: rules[(kind, wo)] for a, kind in acts for wo in UBER_ACT_WORDS if (kind, wo) in rules}
            if not w: continue
            if dict(R.parse(bytes(x.reloc), 'be').internal) != dict(R.parse(bytes(p.reloc), 'le').internal):
                notes.append('DTP %d: uber relocations differ from the Xbox section - skipped' % p.id); continue
            _want_rows(k, x, p, w, rows, kept, 'uberact DTP %d' % p.id, slots(x, 'be') | slots(p, 'le'))
    elif rule == 'plexswitch':
        # SoundPlex type-9 record +0 = PLEX_CLS of the Xbox word; same id or the base id map
        st, ids, pcn = store()
        for k, x, p in pairs(XD, PD):
            if x.type != 7 or p.type != 7 or len(x.data) != len(p.data): continue
            if x.id != p.id and ids.base[7].get(x.id) != p.id: continue
            offs = s9_rec0(bytes(x.data), bytes(x.reloc))
            if not offs: continue
            if dict(R.parse(bytes(x.reloc), 'be').internal) != dict(R.parse(bytes(p.reloc), 'le').internal):
                notes.append('DTP %d: SoundPlex relocations differ from the Xbox section - skipped' % p.id); continue
            _want_rows(k, x, p, {o: PLEX_CLS for o in offs}, rows, kept, 'plexswitch DTP %d' % p.id,
                       slots(x, 'be') | slots(p, 'le'))
    elif rule == 'basecopy':
        st, ids, pcn = store()
        for k, x, p in pairs(XD, PD):
            if x.type != 7 or p.type != 7: continue
            xb = st['xb_store'].get((7, x.id))
            if xb is None: continue
            xd, bxd = bytes(x.data), xb['data']
            tr = None
            if xd != bxd:
                tr = trailer_at(xd)
                if tr is None or tr != len(bxd) or xd[:tr] != bxd: continue
            pid = ids.base[7].get(x.id)
            if pid is None or p.id != pid: continue
            why = None
            if len(st['xb_hash'].get((7, x.id), ())) != 1: why = 'several Xbox base contents'
            elif pcn.get(pid) != 1: why = '%s PC base contents' % pcn.get(pid, 0)
            pb = st['pc_store'].get((7, pid))
            if why is None and (pb is None or len(pb['data']) != len(bxd)): why = 'PC base copy of another size'
            if why is None and len(p.data) != len(xd): why = 'PC section of another size than the Xbox section'
            if why is None:
                pr = R.parse(bytes(p.reloc), 'le'); br = R.parse(pb['reloc'], 'le')
                n = len(bxd)
                if sorted(q for q in pr.internal if q[0] < n) != sorted(br.internal) or \
                        sorted((t, o) for t, o in pr.idref if o < n) != sorted(br.idref) or \
                        sorted((t, o) for t, o in pr.idref_a if o < n) != sorted(br.idref_a):
                    why = 'payload relocations differ from the PC base copy'
            if why:
                notes.append('DTP %d (Xbox %d): Xbox = base copy, %s - skipped' % (p.id, x.id, why)); continue
            w = {o: pb['data'][o:o + 4] for o in range(0, len(bxd) - 3, 4)}
            _want_rows(k, x, p, w, rows, kept, 'basecopy DTP %d (Xbox %d%s)' % (p.id, x.id, ', trailer kept' if tr else ''),
                       slots(p, 'le'))
    elif rule == 'introtyped':
        kp, kx = unit_dtp(PD, 'le'), unit_dtp(XD, 'be')
        if kp is None or kx is None: return dict(rows=rows, kept=kept, notes=notes)
        u, ux = PD.sections[kp], XD.sections[kx]
        if u.id != ux.id:      # renumbered base unit DTP (the converter's base id map): the PC game's own section
            notes.append('unit DTP %d = Xbox %d (base-mapped) - left alone' % (u.id, ux.id))
            return dict(rows=rows, kept=kept, notes=notes)
        if len(u.data) != len(ux.data):
            notes.append('unit DTP %d: Xbox %d B / PC %d B (other layout) - skipped' % (u.id, len(ux.data), len(u.data)))
            return dict(rows=rows, kept=kept, notes=notes)
        IP, pp = intros(u, 'le'); IX, px = intros(ux, 'be')
        if [(o, dp, sz) for o, ob, dp, sz in IP] != [(o, dp, sz) for o, ob, dp, sz in IX]:
            notes.append('unit DTP %d: intro layout differs from the Xbox section - skipped' % u.id)
            return dict(rows=rows, kept=kept, notes=notes)
        i7c, rules, root, strs, st = intro_table()
        w = {}
        for o, obj, dp, sz in IP:
            w[o + 0x7c] = 's32'
            if obj == WATER_OBJ and dp is not None:          # water volume u16 pairs (water_table)
                for q, c in WATER_U16.items():
                    if q + 4 <= sz: w[dp + q] = c
            for q, c in rules.get((obj, sz), {}).items(): w.setdefault(dp + q, c)
        for q in name_strings(bytes(ux.data), px): w.setdefault(q, 'raw')
        # root +0xa4 block +0x90 / +0x94 - no rule over the base units (they disagree), but the unit's own base twin
        # decides when its Xbox word is the same: then the twin's PC word (dlc_yggdrasil_end 21218 +0x14f04 =
        # l7_yggdrasil_end 18550: Xbox 02000000 -> PC 02000000 raw)
        notes.extend(root_twin_words(XD, ux, px, pp, w))
        sl = slots(ux, 'be') | slots(u, 'le')
        _want_rows(kp, ux, u, w, rows, kept, 'introtyped DTP %d' % u.id, sl)
        # the unit-DTP path table where the rules above do not speak
        tw, tiers, tn = table_words(XD, PD, kx, kp, IX, px, IP, pp)
        notes.extend(tn)
        tw = {o: v for o, v in tw.items() if o not in w}
        _want_rows(kp, ux, u, tw, rows, kept, 'introtyped DTP %d table' % u.id, sl)
    else:
        raise SystemExit('rule? %s' % rule)
    return dict(rows=rows, kept=kept, notes=notes)


def fix_drm(rule, XD, raw, rel=''):
    """-> (new raw or None, changes [(k, offset, old, new, section id, tag)], info). The base proof of the rule must hold
    (SystemExit otherwise). Proven write: decoded bytes differ only in the planned bytes, headers / relocations / names
    identical, re-plan 0 rows - AssertionError otherwise (the caller keeps its DRM)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    PD = DW.read(raw, 'le')
    info = plan(rule, XD, PD, rel)
    if not info['rows']: return None, [], info
    changes = []
    for k, o, xw, pw, want, tag in info['rows']:
        s = PD.sections[k]; d = bytearray(s.data)
        assert bytes(d[o:o + 4]) == pw
        d[o:o + 4] = want; s.data = bytes(d)
        changes.append((k, o, pw, want, s.id, tag))
    out = PD.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    dec0, dec1 = DW.cdrm_decode(raw, 'le'), DW.cdrm_decode(out, 'le')
    D0, D1 = DW.read(raw, 'le'), DW.read(out, 'le')
    assert D0.write('le') == bytes(dec0), 'writer not lossless'
    assert len(dec0) == len(dec1) and len(D0.sections) == len(D1.sections), 'size / section count changed'
    assert (D0.names, D0.pad, D0.ver, D0.u0, D0.u1) == (D1.names, D1.pad, D1.ver, D1.u0, D1.u1), 'file header changed'
    base = 24 + 20 * len(D0.sections) + len(D0.names) + len(D0.pad); bases = []
    for a, b in zip(D0.sections, D1.sections):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, a.reloc, len(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, b.reloc, len(b.data)), 'section header / relocation changed'
        bases.append(base + len(a.reloc)); base += len(a.reloc) + len(a.data)
    planned = {bases[k] + o + j for k, o, a, b, sid, tag in changes for j in range(4) if a[j] != b[j]}
    diff = {i for i in range(len(dec0)) if dec0[i] != dec1[i]}
    assert diff == planned, 'byte diff %d != planned %d' % (len(diff), len(planned))
    again = plan(rule, XD, D1, rel)
    assert not again['rows'], 're-plan %d rows' % len(again['rows'])
    return out, changes, info


# ------------------------------------------------------------------------------------------------ CLI
def _xbox_source(rel):
    """decoded Xbox Drm of a converted DRM by its relative name (sub folder kept first, then the bare name), or None
    (also when the packs cannot be read: the message names the error)"""
    from convert_dlc import raw_dlc
    from drm import cdrm_decode
    try:
        xr, src = raw_dlc(rel.replace('/', '\\'))
        if xr is None: xr, src = raw_dlc(os.path.basename(rel))
    except (OSError, ValueError, struct.error) as ex:
        print('%s: DLC packs not readable (%s)' % (rel, ex)); return None
    if xr is None: return None
    return DW.read(cdrm_decode(xr, 'be'), 'be')


def _tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def _fix_one(XD, raw, rel, rules):
    """the rules one after another on one DRM -> (final raw or None, [(rule, changes)])"""
    cur, done = raw, []
    for r in rules:
        new, ch, info = fix_drm(r, XD, cur, rel)
        if ch:
            cur = new
            done.append((r, ch))
    return (cur if done else None), done


def scan(tree, rules, names=None, report=None):
    """per DRM / rule the words a fix would change -> exit code (0 none, 1 words, 2 no DRM found its Xbox original)"""
    tot = collections.Counter(); drms = collections.Counter(); kept = collections.Counter(); out = []
    files = found = 0
    for rel, path in _tree_files(tree, names):
        files += 1
        XD = _xbox_source(rel)
        if XD is None: print('%s: no Xbox original' % rel); continue
        found += 1
        raw = open(path, 'rb').read()
        for r in rules:
            new, ch, info = fix_drm(r, XD, raw, rel)
            tot[r] += len(ch); drms[r] += 1 if ch else 0; kept[r] += len(info['kept'])
            if not (ch or info['kept'] or info['notes']): continue
            print('%-10s %-55s %d words, %d kept (no byte order)%s' % (
                r, rel, len(ch), len(info['kept']), ('; ' + '; '.join(info['notes'])) if info['notes'] else ''), flush=True)
            for c in ch: print('    %s +%#x %s -> %s' % (c[5], c[1], c[2].hex(), c[3].hex()))
            out.append(dict(rule=r, rel=rel, words=len(ch), kept=len(info['kept']), notes=info['notes'],
                            changes=['%d +%#x %s -> %s' % (c[4], c[1], c[2].hex(), c[3].hex()) for c in ch]))
    for r in rules: print('rule %-10s %d words in %d DRMs, %d kept' % (r, tot[r], drms[r], kept[r]))
    print('scan: %d DRMs, %d with an Xbox original, %d words to fix' % (files, found, sum(tot.values())))
    if report: json.dump(out, open(report, 'w', encoding='utf-8'), indent=1)
    if not found:
        print('scan: no DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if sum(tot.values()) else 0


def fix_tree(tree, out_dir, rules, names=None):
    """write every DRM of TREE that a rule changes to OUT_DIR/<rel> (each write proven by fix_drm), then re-scan the
    written files with all rules: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a proof
    failed"""
    tot = collections.Counter(); written = []; failed = 0
    for rel, path in _tree_files(tree, names):
        XD = _xbox_source(rel)
        if XD is None: continue
        raw = open(path, 'rb').read()
        try:
            new, done = _fix_one(XD, raw, rel, rules)
        except AssertionError as ex:
            print('%s: proof failed (%s) - not written' % (rel, ex)); failed += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst))
        for r, ch in done: tot[r] += len(ch)
        print('%-55s %s, md5 %s (before %s)' % (rel, ', '.join('%s %d' % (r, len(ch)) for r, ch in done),
                                               hashlib.md5(new).hexdigest(), hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst in written:
        again, done = _fix_one(_xbox_source(rel), open(dst, 'rb').read(), rel, rules)
        if not done: continue
        left += sum(len(ch) for r, ch in done)
        print('RE-SCAN %s: %s' % (rel, ', '.join('%s %d' % (r, len(ch)) for r, ch in done)), flush=True)
    print('fix: %d file(s) written to %s, words %s, re-scan %d word(s) left, proof failed %d' % (
        len(written), out_dir, dict(tot), left, failed))
    return 1 if left or failed else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rules = (opt(a, '--rules') or ','.join(RULES)).split(',')
    rep = opt(a, '--report')
    names = opt(a, '--names')
    names = set(names.split(',')) if names else None
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, True, rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, rep)
    if len(a) == 3 and a[0] == 'fix':
        if os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
            print('OUT_DIR must not be the input tree'); return 2
        return fix_tree(a[1], a[2], rules, names)
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
