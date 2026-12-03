"""Object event lists: record words of the two event list kinds in converted DLC DRMs, checked against the Xbox
original by the byte order that the base-game Xbox / PC pairs prove for each record word. The rules are re-derived
at run time (`proof`, pinned counts); `fix` changes only words whose PC bytes are another order of the wanted bytes
and proves every write (decoded DRM differs only in the planned bytes, file / section headers and relocations
identical, re-plan 0).

Record format (both kinds; tru.exe 2008 Steam build):
  +0 u16 h     bits 0-1 kind, bit 2 skip, bits 4-9 id, bits 12-15 payload words
  +2 s16 frame (anim lists; 0 in object lists)
  +4 u8 event type, 3 bytes
  +8 payload of (h >> 12) * 4 bytes; next record = rec + (h >> 12) * 4 + 8; the list ends at u16 h == 0xffff
  Kind 0 goes to 0x5b99c0(payload): payload byte 0 == 0 passes the u32 pointer at payload + 4 to the emitter
  0x5935d0; payload byte 0 == 1 passes the u32 at payload + 8 (a section id) to 0x5953e0, which looks it up with
  0x54df80 = [0xc36f28 + 4 * id]. Kind 1 goes to 0x547b40, which switches on the u16 sub type at payload +0
  (`movzx eax, word [esi]`, `dec`, `jmp [eax*4 + 0x54872c]`); case 0x32 (0x5486b2) reads payload word 1 with
  `mov eax, dword [esi + 4]` and passes it to 0x535eb0 -> 0x54df80(id): one u32 section id.

Key of a record word: (kind, payload words, word index[, payload byte 0 for word index >= 2]); the anim lists key
kind 2 with one payload word by its u16 event type as well (the form of the other 2 bytes depends on it). Per key the
byte class - the order that turns the Xbox bytes into the PC bytes: u16 (two u16), u32, raw, u8u8u16 or u16u8u8 - is
the set of classes consistent with every base word of that key. Header word 0 {u16 h, s16 frame} and the terminator
are u16 (checked on the base: any header key whose base words do not fit u16 counts against the rule). One word is
taken from its reader instead of its key: payload word 1 of a kind-1 record of sub type 0x32 is one u32 section id
(key (1, 2, 3, 0) has the class u16 on the base, where no such record carries an id; a u16 pair there hands 0x54df80
the id with its halves swapped, e.g. 0x688c0000 for 0x688c). It is set to the u32 of the Xbox word only when that id
names a section of the PC file.

Rules (applied in this order by `fix`):
  eventlist  object event lists: the DTP an object section (type 11) names at +4 (id reference to type 7), walked by
             0x5ba000 (instance init 0x5ba480, `cmp word [obj+0x6e], 0`) from byte 0. Objects are paired in section
             order (only when both sides have the same number). After the terminator the sound structs that kind-0
             records point to hold the list DTP's own id: PC = u32 of the PC DTP id. Base: every type-11 base pair.
  animfx     anim event lists: type-7 DTPs that start with a u32 0, walked by 0x5b26c0 (anim player callback
             0x7181a0). Lists are paired by DTP id (k-th copy with k-th copy); a PC list whose Xbox partner by
             position (converter_faults_fix.pairs_by_position) has another id is a renumbered base DTP and is skipped.
             The section id word of kind-0 records with payload byte 0 == 1 and 8 payload words (key (0, 8, 4, 1))
             has no byte class (the PC renumbers base ids): it is set to the u32 of the Xbox id only where the Xbox
             id is <= 0xffff and the PC value is > 0xffff (u16 pair written). Base: every base pair, lists paired by
             position among the type-7 sections.
A word is written only when the rule gives one value (a key whose base classes give different bytes for this Xbox
word is kept, as is a key without a class) and the PC bytes are a permutation of that value; any other word is kept
and counted (`kept`), never changed.

Inputs (all read with the repository's own loaders):
  base pairs   tools/locals.py SRC 'pcbig' (PC) and 'xbase' / 'xbase2' (Xbox), names from the PC file list of names.L
               (the same pairs as tools/generic_cache.py, read directly; no cache)
  DLC packs    tools/convert_dlc.py raw_dlc (R, PACKS)

Modes (from the repository root; read-only except `fix`):
  python -I tools/object_event_lists_fix.py proof [--rules a,b] [--report R.json] [--keys]
        base proof of every rule: exit 1 when a pinned count differs or a base word contradicts a rule; --keys lists
        every key with its base words and class
  python -I tools/object_event_lists_fix.py scan TREE[,TREE2] [--rules a,b] [--names a.drm,b.drm] [--report R.json]
        per DRM / rule the words a fix would change (nothing written); exit 1 when any, 2 when no DRM found its Xbox
        original (check the pack paths); several trees joined with ',' (a later relative name wins)
  python -I tools/object_event_lists_fix.py fix TREE OUT_DIR [--rules a,b] [--names a.drm,b.drm]
        the rules one after another on every DRM; changed files go to OUT_DIR/<relative path> (each write proven as
        in fix_drm), then the written files are re-scanned with the same rules; exit 1 when a re-scan still finds
        words or a write failed its proof
Library: fix_drm(rule, XD, raw) -> (new raw or None, changes [(section index, offset, old, new, section id, tag)],
  info dict(rows, kept, faults, notes)); proven(rule) -> (ok, lines) once per process.
"""
import sys, os, struct, collections, json, io, contextlib, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW

RULES = ('eventlist', 'animfx')
CLASSES = ('raw', 'u32', 'u16', 'u8u8u16', 'u16u8u8')    # byte transforms Xbox -> PC of one 4-byte word
PC_FILES = 'Tomb Raider Underworld (PC).txt'
BS = chr(92)
ID_KEY = (0, 8, 4, 1)                                     # anim list kind 0, payload byte 0 == 1: u32 section id
SUB_ID = 0x32                                             # kind-1 sub type whose payload word 1 is one u32 section id

PROOF_EXPECT = {
    # 1 054 base pairs, 794 with objects: 324 paired object event lists (2 705 records), 470 objects without a list on
    # one side; 22 keys, 11 271 words (8 653 informative), every key has a class, every header / terminator key fits
    # u16; 657 self id words after the terminator, all the u32 of the PC list id
    'eventlist': {'drms': 794, 'lists': 324, 'records': 2705, 'no list': 470, 'pointer words': 343,
                  'self id words': 657, 'self id PC u32 ok': 657, 'base pairs': 1054, 'contra': 0, 'keys': 22,
                  'words': 11271, 'informative': 8653, 'keys ruled': 22, 'keys with 2 classes': 12},
    # 13 483 of 13 485 Xbox anim event lists paired (184 772 records); 118 keys, 633 456 words (428 391 informative);
    # 106 keys with a class (every header / terminator key fits u16), 12 without (all words invariant, or no class
    # fits: the effect object id (0, 8, 4, 1) and (0, 5, 3, 3) - those words are never written by a class); one
    # sub 0x32 id word (value 0)
    'animfx': {'drms': 1054, 'Xbox lists': 13485, 'lists': 13483, 'records': 184772, 'pointer words': 116573,
               'no PC twin': 2, 'base pairs': 1054, 'contra': 0, 'keys': 118, 'words': 633456, 'informative': 428391,
               'keys ruled': 106, 'keys with 2 classes': 65, 'keys without a class': 12, 'words without a class': 160453,
               'sub 0x32 words': 1, 'sub 0x32 u32 ok': 1},
}


def conv(x4, c):
    if c == 'raw': return bytes(x4)
    if c == 'u32': return bytes(x4[::-1])
    if c == 'u16': return bytes(x4[1::-1] + x4[3:1:-1])
    if c == 'u8u8u16': return bytes(x4[0:2] + x4[3:1:-1])
    if c == 'u16u8u8': return bytes(x4[1::-1] + x4[2:4])
    raise ValueError(c)


def key(d, e, a, h, w):
    """structural key of word w of the record at a"""
    k = (h & 3, h >> 12, w)
    if w >= 2: k += (d[a + 8],)          # payload byte 0 (kind 0: 0 = sound, pointer at payload + 4; 1 = effect)
    return k


def choose(e):
    n, nv, cs = e[:3]
    for c in ('u16', 'u32', 'raw', 'u8u8u16', 'u16u8u8'):
        if c in cs and len(cs) <= 2 or cs == {c}: return c
    return None


def rule_class(T, kk):
    """class for a key: the base class; header words (word 0) and the terminator are structural (u16)"""
    if kk == 'T': return 'u16'
    if kk[2] == 0: return 'u16'                      # {u16 h, s16 frame} (reader: u16 h; checked in the proof)
    e = T.get(kk)
    if e is None:
        # unseen payload key: same kind / size / word index with any payload byte 0, if all agree
        alt = [v for k, v in T.items() if k != 'T' and k[:3] == kk[:3]]
        cs = set(CLASSES)
        for v in alt: cs &= v[2]
        return choose([1, 1, cs]) if alt else None
    return choose(e)


def sub_id_words(d, recs):
    """offsets of payload word 1 (record +12) of the kind-1 records whose u16 sub type at payload +0 (Xbox bytes) is
    0x32: the kind-1 handler reads that word as one u32 section id, whatever the class of the key says"""
    return {a + 12 for a, h, sz in recs if h & 3 == 1 and sz >= 16 and struct.unpack_from('>H', d, a + 8)[0] == SUB_ID}


def _sub_id_proof(xl, pl, recs, st):
    for o in sub_id_words(xl.data, recs):
        st['sub 0x32 words'] += 1
        st['sub 0x32 u32 ok'] += bytes(pl.data[o:o + 4]) == bytes(xl.data[o:o + 4])[::-1]


def _tally(T, kk, x4, p4, ex=None):
    if kk == 'T': x4, p4 = x4[:2] + b'\0\0', p4[:2] + b'\0\0'
    cs = set(c for c in CLASSES if conv(x4, c) == p4)
    e = T.setdefault(kk, [0, 0, set(CLASSES), collections.Counter(), []])
    e[0] += 1; e[1] += len(cs) < len(CLASSES); e[2] &= cs; e[3].update(cs or {'none'})
    if not cs and ex is not None and len(e[4]) < 4: e[4].append(ex)


# ------------------------------------------------------------------------------------------------ base pairs
def _index(path, e):
    from archive import Archive
    A = Archive(path, e); first = {}
    for r in A.idx: first.setdefault(r['hash'], r)
    return A, first


def base_pairs(st):
    """yield (name, Xbox Drm, PC Drm) of every base DRM in the PC bigfile and in Xbox layer 1 / 2 (layer 1 first), the
    pairs of tools/generic_cache.py"""
    import locals as LC, names as NM
    pc = _index(LC.SRC['pcbig'][0], 'le')
    xl = [_index(LC.SRC[k][0], 'be') for k in ('xbase', 'xbase2')]
    pcn = NM.load(NM.L + PC_FILES)
    xh = set(h for _, f in xl for h in f)
    names = sorted(set(n[5:] for h, n in pcn.items() if h in pc[1] and n.lower().startswith('pc-w' + BS)
                       and n.lower().endswith('.drm') and NM.crc('xenon-w' + BS + n[5:]) in xh))
    for nm in names:
        xr = None
        for A, f in xl:
            r = f.get(NM.crc('xenon-w' + BS + nm))
            if r is not None: xr = (A, r); break
        try:
            XD = DW.read(xr[0].read(xr[1]), 'be')
            PD = DW.read(pc[0].read(pc[1][NM.crc('pc-w' + BS + nm)]), 'le')
        except (ValueError, struct.error, KeyError, TypeError) as ex:
            st['not readable'] += 1
            continue
        st['pairs'] += 1
        yield nm, XD, PD


# ------------------------------------------------------------------------------------------------ eventlist
def ev_objects(D, e):
    """[(k, object section, event list DTP or None)] in section order"""
    f = '>' if e == 'be' else '<'
    dtp = {s.id: s for s in D.sections if s.type == 7}
    out = []
    for s in [x for x in D.sections if x.type == 11]:
        lst = None
        if len(s.data) >= 8:
            ids = R.parse(bytes(s.reloc), e).id_offsets()
            if ids.get(4) == 7:
                lst = dtp.get(struct.unpack_from(f + 'I', s.data, 4)[0])
        out.append((len(out), s, lst))
    return out


def ev_walk(d, e, limit=100000):
    """records [(off, h, size)] and the terminator offset (None if the walk leaves the section)"""
    f = '>' if e == 'be' else '<'
    a = 0; recs = []
    while a + 2 <= len(d) and len(recs) < limit:
        h = struct.unpack_from(f + 'H', d, a)[0]
        if h == 0xffff: return recs, a
        sz = (h >> 12) * 4 + 8
        if a + sz > len(d): return recs, None
        recs.append((a, h, sz)); a += sz
    return recs, None


def ev_word_keys(d, e, rel):
    """({word offset: key}, records, terminator) of the list, 'T' for the terminator; pointer / id words -> 'P'"""
    recs, end = ev_walk(d, e)
    if end is None: return None
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets())
    out = {}
    for a, h, sz in recs:
        for w in range(sz // 4):
            o = a + 4 * w
            out[o] = 'P' if o in skip else key(d, e, a, h, w)
    out[end] = 'T'
    return out, recs, end


def self_id_words(xl, xr, end):
    skip = set(xr.pointer_offsets()) | set(xr.id_offsets())
    return [o for o in range((end + 4 + 3) // 4 * 4, len(xl.data) // 4 * 4, 4)
            if o not in skip and struct.unpack_from('>I', xl.data, o)[0] == xl.id]


def ev_proof_one(XD, PD, T, st):
    xo, po = ev_objects(XD, 'be'), ev_objects(PD, 'le')
    if len(xo) != len(po): st['object count differs'] += 1; return
    for (k, xs, xl), (_, ps, pl) in zip(xo, po):
        if xl is None or pl is None: st['no list'] += 1; continue
        if len(xl.data) != len(pl.data): st['size differs'] += 1; continue
        xr = R.parse(bytes(xl.reloc), 'be'); pr = R.parse(bytes(pl.reloc), 'le')
        wk = ev_word_keys(xl.data, 'be', xr)
        pw = ev_walk(pl.data, 'le')
        if wk is None or pw[1] is None: st['walk fails'] += 1; continue
        if [(a, h) for a, h, _ in wk[1]] != [(a, h) for a, h, _ in pw[0]]: st['framing differs'] += 1; continue
        st['lists'] += 1; st['records'] += len(wk[1])
        if sorted(xr.pointer_offsets()) != sorted(pr.pointer_offsets()): st['pointer layout differs'] += 1
        for o, kk in wk[0].items():
            if kk == 'P': st['pointer words'] += 1; continue
            _tally(T, kk, bytes(xl.data[o:o + 4]), bytes(pl.data[o:o + 4]))
        _sub_id_proof(xl, pl, wk[1], st)
        # sound structs after the terminator: words holding the list DTP's own id -> PC: u32 of the PC DTP id
        for o in self_id_words(xl, xr, wk[2]):
            st['self id words'] += 1
            st['self id PC u32 ok'] += struct.unpack_from('<I', pl.data, o)[0] == pl.id


def plan_eventlist(XD, PD):
    T = table('eventlist')
    idx = {id(s): k for k, s in enumerate(PD.sections)}
    ids = {s.id for s in PD.sections}
    xo, po = ev_objects(XD, 'be'), ev_objects(PD, 'le')
    rows, kept, notes = {}, collections.Counter(), []
    if len(xo) != len(po):
        if any(l is not None for _, _, l in po):
            notes.append('objects Xbox %d / PC %d - event lists not paired' % (len(xo), len(po)))
        return [], kept, notes
    for (_, xs, xl), (_, ps, pl) in zip(xo, po):
        if xl is None or pl is None: continue
        if len(xl.data) != len(pl.data):
            notes.append('object %d list DTP %d: size Xbox 0x%x / PC 0x%x - not checked' % (
                ps.id, pl.id, len(xl.data), len(pl.data)))
            continue
        xr = R.parse(bytes(xl.reloc), 'be')
        wk = ev_word_keys(xl.data, 'be', xr)
        if wk is None:
            notes.append('object %d list DTP %d: the Xbox list does not walk - not checked' % (ps.id, pl.id)); continue
        k = idx[id(pl)]
        idw = sub_id_words(xl.data, wk[1])
        for o, kk in sorted(wk[0].items()):
            if kk == 'P': continue
            x4 = bytes(xl.data[o:o + 4]); p4 = bytes(pl.data[o:o + 4])
            if o in idw:
                _sub_id_row(rows, kept, k, o, x4, p4, ids, 'eventlist object %d list DTP %d' % (ps.id, pl.id))
                continue
            c = rule_class(T, kk)
            if c is None:
                if x4 != x4[::-1] or conv(x4, 'u16') != x4: kept['no class'] += 1
                continue
            want = conv(x4, c)
            if kk == 'T': want = want[:2] + p4[2:]           # terminator: only the u16 0xffff is read
            elif kk in T and len(set(conv(x4, c2) for c2 in T[kk][2])) > 1:
                kept['ambiguous'] += p4 not in set(conv(x4, c2) for c2 in T[kk][2])
                continue
            _row(rows, kept, k, o, x4, p4, want, 'eventlist object %d list DTP %d key %s' % (ps.id, pl.id, kk))
        for o in self_id_words(xl, xr, wk[2]):
            x4 = bytes(xl.data[o:o + 4]); p4 = bytes(pl.data[o:o + 4])
            _row(rows, kept, k, o, x4, p4, struct.pack('<I', pl.id),
                 'eventlist object %d list DTP %d self id' % (ps.id, pl.id))
    return sorted(rows.values()), kept, notes


def ev_framing(XD, PD, changed):
    """lists of changed PC sections whose PC walk does not give the Xbox records"""
    idx = {id(s): k for k, s in enumerate(PD.sections)}; bad = []
    for (_, xs, xl), (_, ps, pl) in zip(ev_objects(XD, 'be'), ev_objects(PD, 'le')):
        if xl is None or pl is None or idx[id(pl)] not in changed: continue
        rx, ex = ev_walk(xl.data, 'be'); rp, ep = ev_walk(pl.data, 'le')
        if [(a, h) for a, h, _ in rp] != [(a, h) for a, h, _ in rx] or ep != ex: bad.append(pl.id)
    return bad


# ------------------------------------------------------------------------------------------------ animfx
def af_walk(d, e):
    """records [(off, h, size)] and the terminator offset of an anim event list, or None"""
    if len(d) < 8 or bytes(d[:4]) != b'\0\0\0\0': return None
    f = '>' if e == 'be' else '<'
    a = 4; recs = []
    while a + 4 <= len(d):
        h, fr = struct.unpack_from(f + 'Hh', d, a)
        if h == 0xffff: return (recs, a) if recs else None
        sz = (h >> 12) * 4 + 8
        if fr < 0 or not 1 <= (h >> 12) <= 8 or a + sz > len(d): return None
        recs.append((a, h, sz)); a += sz
    return None


def af_word_keys(d, e, rel):
    w = af_walk(d, e)
    if w is None: return None
    recs, end = w
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets())
    out = {}
    for a, h, sz in recs:
        for k in range(sz // 4):
            o = a + 4 * k
            kk = key(d, e, a, h, k)
            if kk == (2, 1, 2, 0):          # kind 2, 1 payload word: u16 event type + 2 bytes whose form depends on it
                kk += (struct.unpack_from(('>' if e == 'be' else '<') + 'H', d, a + 8)[0],)
            out[o] = 'P' if o in skip else kk
    out[end] = 'T'
    return out, recs, end


def af_lists(D, e):
    return [s for s in D.sections if s.type == 7 and af_walk(s.data, e) is not None]


def af_proof_one(XD, PD, T, st):
    xs = [s for s in XD.sections if s.type == 7]; ps = [s for s in PD.sections if s.type == 7]
    # pair by position among the type-7 sections; fall back to the unique same-size / same-pointer-layout section
    for i, xl in enumerate(xs):
        if af_walk(xl.data, 'be') is None: continue
        st['Xbox lists'] += 1
        xr = R.parse(bytes(xl.reloc), 'be')
        cand = [p for p in ps if len(p.data) == len(xl.data)
                and sorted(R.parse(bytes(p.reloc), 'le').pointer_offsets()) == sorted(xr.pointer_offsets())
                and af_walk(p.data, 'le') is not None]
        pl = ps[i] if i < len(ps) and ps[i] in cand else (cand[0] if len(cand) == 1 else None)
        if pl is None: st['no PC twin'] += 1; continue
        wk = af_word_keys(xl.data, 'be', xr); pw = af_walk(pl.data, 'le')
        if [(a, h) for a, h, _ in wk[1]] != [(a, h) for a, h, _ in pw[0]]: st['framing differs'] += 1; continue
        st['lists'] += 1; st['records'] += len(wk[1])
        for o, kk in wk[0].items():
            if kk == 'P': st['pointer words'] += 1; continue
            x4 = bytes(xl.data[o:o + 4]); p4 = bytes(pl.data[o:o + 4])
            _tally(T, kk, x4, p4, (xl.id, pl.id, o, x4.hex(), p4.hex()))
        _sub_id_proof(xl, pl, wk[1], st)


def af_check_lists(T, XD, PD):
    """[(Xbox list, PC list, word keys or None, diffs [(off, key, xbox, pc, want)], kept Counter)]; the same DTP id can
    occur several times in one DRM: the k-th Xbox copy is paired with the k-th PC copy"""
    pd = collections.defaultdict(list)
    for s in PD.sections:
        if s.type == 7: pd[s.id].append(s)
    seen = collections.Counter()
    xd7 = collections.Counter(s.id for s in XD.sections if s.type == 7)
    res = []
    for xl in af_lists(XD, 'be'):
        k = seen[xl.id]; seen[xl.id] += 1
        cand = pd.get(xl.id, [])
        pl = cand[k] if len(cand) == xd7[xl.id] else (cand[0] if len(cand) == 1 else None)
        if pl is None or len(pl.data) != len(xl.data):
            res.append((xl, pl, None, [], collections.Counter())); continue
        xr = R.parse(bytes(xl.reloc), 'be')
        wk = af_word_keys(xl.data, 'be', xr)
        idw = sub_id_words(xl.data, wk[1])
        diffs = []; kept = collections.Counter()
        for o, kk in sorted(wk[0].items()):
            if kk == 'P': continue
            x4 = bytes(xl.data[o:o + 4]); p4 = bytes(pl.data[o:o + 4])
            if o in idw:                         # one u32 section id (kind-1 handler), not the key's class
                if p4 != x4[::-1]: diffs.append((o, 'ID32', x4, p4, x4[::-1]))
                continue
            c = rule_class(T, kk)
            if c is None and kk == ID_KEY:
                # section id (kind 0, payload byte 0 == 1): the PC re-numbers base ids (no byte class fits on the
                # base pairs); an id the converter's map does not know must stay the same number, i.e. a u32
                xv = struct.unpack('>I', x4)[0]; pv = struct.unpack('<I', p4)[0]
                if pv > 0xffff and xv <= 0xffff: diffs.append((o, kk, x4, p4, struct.pack('<I', xv)))
                continue
            if c is None:
                if x4 != x4[::-1] or conv(x4, 'u16') != x4: kept['no class'] += 1
                continue
            want = conv(x4, c)
            if kk == 'T': want = want[:2] + p4[2:]
            elif kk in T and len(set(conv(x4, c2) for c2 in T[kk][2])) > 1:
                kept['ambiguous'] += p4 not in set(conv(x4, c2) for c2 in T[kk][2])
                continue                     # base classes disagree on this word's bytes: not proven, keep
            if p4 != want: diffs.append((o, kk, x4, p4, want))
        res.append((xl, pl, wk, diffs, kept))
    return res


def plan_animfx(XD, PD):
    import converter_faults_fix as CF
    T = table('animfx')
    idx = {id(s): k for k, s in enumerate(PD.sections)}
    ids = {s.id for s in PD.sections}
    res = af_check_lists(T, XD, PD)
    own = {id(p) for k, x, p in CF.pairs_by_position(XD, PD) if x.id == p.id}
    rows, kept, notes = {}, collections.Counter(), []
    skipped = unchecked = 0
    for xl, pl, wk, diffs, kc in res:
        if wk is None: unchecked += 1; continue
        if id(pl) not in own:
            skipped += bool(diffs); continue
        kept.update(kc)
        for o, kk, x4, p4, want in diffs:
            if kk == 'ID32': _sub_id_row(rows, kept, idx[id(pl)], o, x4, p4, ids, 'animfx list DTP %d' % pl.id)
            else: _row(rows, kept, idx[id(pl)], o, x4, p4, want, 'animfx list DTP %d key %s' % (pl.id, kk))
    if skipped: notes.append('%d base-mapped list(s) with an id-coincident Xbox list skipped' % skipped)
    if unchecked: notes.append('%d list(s) without a PC twin of the same id and size - not checked' % unchecked)
    return sorted(rows.values()), kept, notes


# ------------------------------------------------------------------------------------------------ rows / tables
def _sub_id_row(rows, kept, k, o, x4, p4, ids, tag):
    """kind-1 sub 0x32 id word: PC = the u32 of the Xbox word, written only when that id names a section of the PC
    file (else kept)"""
    want = x4[::-1]
    if p4 == want: return
    if struct.unpack('>I', x4)[0] not in ids:
        kept['sub 0x32 id not a section'] += 1; return
    _row(rows, kept, k, o, x4, p4, want, '%s sub 0x32 id' % tag)


def _row(rows, kept, k, o, x4, p4, want, tag):
    if p4 == want: return
    if sorted(p4) != sorted(want):
        kept['other value'] += 1; return
    how = [c for c in CLASSES if conv(x4, c) == p4]
    rows[(k, o)] = (k, o, p4, want, '%s (Xbox %s, converter %s)' % (tag, x4.hex(), how[0] if how else 'other'))


_TABLES = None


def tables():
    """{rule: (key table, counts)} from one pass over the base pairs"""
    global _TABLES
    if _TABLES is None:
        ev, af = {}, {}
        evs, afs, st = collections.Counter(), collections.Counter(), collections.Counter()
        for nm, XD, PD in base_pairs(st):
            if any(s.type == 11 for s in XD.sections):
                evs['drms'] += 1
                ev_proof_one(XD, PD, ev, evs)
            afs['drms'] += 1
            af_proof_one(XD, PD, af, afs)
        evs['base pairs'] = afs['base pairs'] = st['pairs']
        evs['not readable'] = afs['not readable'] = st['not readable']
        _TABLES = {'eventlist': (ev, evs), 'animfx': (af, afs)}
    return _TABLES


def table(rule):
    return tables()[rule][0]


def proof_counts(rule):
    """pinned counts of one rule; 'contra' = header / terminator keys whose base words do not fit u16 + self id words
    that are not the u32 of the PC DTP id + sub 0x32 id words that are not the u32 of the Xbox word"""
    T, st = tables()[rule]
    got = collections.Counter({k: v for k, v in st.items() if v})
    got['contra'] = 0
    for kk, e in T.items():
        got['keys'] += 1; got['words'] += e[0]; got['informative'] += e[1]
        c = rule_class(T, kk)
        if c is None: got['keys without a class'] += 1; got['words without a class'] += e[0]; continue
        got['keys ruled'] += 1
        if (kk == 'T' or kk[2] == 0) and 'u16' not in e[2]:
            got['contra'] += 1; got['header keys not u16'] += 1
        if len(set(e[2]) & set(CLASSES)) > 1: got['keys with 2 classes'] += 1
    got['contra'] += st['self id words'] - st['self id PC u32 ok']
    got['contra'] += st['sub 0x32 words'] - st['sub 0x32 u32 ok']
    return dict(got)


def show_keys(rule):
    T, st = tables()[rule]
    for kk in sorted(T, key=str):
        n, nv, cs, cnt = T[kk][:4]
        print('  %-9s key %-24s words %6d informative %6d classes %-30s -> %s' % (
            rule, kk, n, nv, ','.join(sorted(cs)) or '-', rule_class(T, kk)))


# ------------------------------------------------------------------------------------------------ proof
def proof(rules=None, strict=True, report=None, keys=False):
    res = {}; ok = True
    for r in rules or RULES:
        got = proof_counts(r)
        exp = (PROOF_EXPECT or {}).get(r)
        good = got.get('contra', 0) == 0 and (exp is None or got == exp)
        ok = ok and good and exp is not None
        res[r] = dict(got=got, expect=exp, ok=good)
        if keys: show_keys(r)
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


# ------------------------------------------------------------------------------------------------ plan / fix one DRM
def plan(rule, XD, PD):
    """-> dict(rows=[(PC section index, offset, PC word, wanted word, tag)], kept=words left (no class / ambiguous /
    other value), faults=0, notes=[...])"""
    if rule == 'eventlist': rows, kept, notes = plan_eventlist(XD, PD)
    elif rule == 'animfx': rows, kept, notes = plan_animfx(XD, PD)
    else: raise SystemExit('rule? %s' % rule)
    kept = +kept
    if kept: notes.append('kept %s' % dict(kept))
    return dict(rows=rows, kept=sum(kept.values()), faults=0, notes=notes)


def fix_drm(rule, XD, raw):
    """-> (new raw or None, changes [(k, offset, old, new, section id, tag)], info). The base proof of the rule must hold
    (SystemExit otherwise). Proven write: decoded bytes differ only in the planned bytes, headers / relocations / names
    identical, re-plan 0 rows, eventlist: the PC walk of every changed list gives the Xbox records - AssertionError
    otherwise (the caller keeps its DRM)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    PD = DW.read(raw, 'le')
    info = plan(rule, XD, PD)
    if not info['rows']: return None, [], info
    changes = []
    for k, o, pw, want, tag in info['rows']:
        s = PD.sections[k]; d = bytearray(s.data)
        assert bytes(d[o:o + len(pw)]) == pw
        d[o:o + len(want)] = want; s.data = bytes(d)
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
    planned = {bases[k] + o + j for k, o, a, b, sid, tag in changes for j in range(len(a)) if a[j] != b[j]}
    diff = {i for i in range(len(dec0)) if dec0[i] != dec1[i]}
    assert diff == planned, 'byte diff %d != planned %d' % (len(diff), len(planned))
    again = plan(rule, XD, D1)
    assert not again['rows'], 're-plan %d rows' % len(again['rows'])
    if rule == 'eventlist':
        bad = ev_framing(XD, D1, {c[0] for c in changes})
        assert not bad, 'PC walk of list DTP(s) %s differs from the Xbox records' % bad
    return out, changes, info


# ------------------------------------------------------------------------------------------------ CLI
def _xbox_source(rel):
    """decoded Xbox Drm of a converted DRM by its relative name (sub folder kept first, then the bare name), or None
    (also when the packs cannot be read: the message names the error)"""
    from convert_dlc import raw_dlc
    from drm import cdrm_decode
    try:
        xr, src = raw_dlc(rel.replace('/', BS))
        if xr is None: xr, src = raw_dlc(os.path.basename(rel))
    except (OSError, ValueError, struct.error) as ex:
        print('%s: DLC packs not readable (%s)' % (rel, ex)); return None
    if xr is None: return None
    return DW.read(cdrm_decode(xr, 'be'), 'be')


def _tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def _fix_one(XD, raw, rules):
    """the rules one after another on one DRM -> (final raw or None, [(rule, changes)])"""
    cur, done = raw, []
    for r in rules:
        new, ch, info = fix_drm(r, XD, cur)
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
            new, ch, info = fix_drm(r, XD, raw)
            tot[r] += len(ch); drms[r] += 1 if ch else 0; kept[r] += info['kept']
            if not (ch or info['kept'] or info['notes']): continue
            print('%-10s %-55s %d words, %d kept%s' % (
                r, rel, len(ch), info['kept'], ('; ' + '; '.join(info['notes'])) if info['notes'] else ''), flush=True)
            for c in ch: print('    %s +%#x %s -> %s' % (c[5], c[1], c[2].hex(), c[3].hex()))
            out.append(dict(rule=r, rel=rel, words=len(ch), kept=info['kept'], notes=info['notes'],
                            changes=['%d +%#x %s -> %s' % (c[4], c[1], c[2].hex(), c[3].hex()) for c in ch]))
    for r in rules:
        print('rule %-10s %d words in %d DRMs, %d kept' % (r, tot[r], drms[r], kept[r]))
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
            new, done = _fix_one(XD, raw, rules)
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
        again, done = _fix_one(_xbox_source(rel), open(dst, 'rb').read(), rules)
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
    keys = '--keys' in a
    if keys: a.remove('--keys')
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, True, rep, keys)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules, names)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
