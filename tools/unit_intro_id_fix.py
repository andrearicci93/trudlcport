"""Unit / intro id words of converted DLC unit DRMs, checked against the Xbox original by rules proven on the base game.
`proof` re-checks every rule on the base units at run time (pinned counts); `scan` lists the words a fix would change;
`fix` changes only those words and proves every write (decoded DRM differs only in the planned bytes, file / section
headers and relocations identical, re-plan 0).

Rules (select with --rules, default all):
  waterlink  water volume intro data block +0x10 = {u16 0, u16 linked id} (reader: tools/watervolume_ids.py).
             Base game (Xbox TU / layers vs PC patch / bigfile, volumes paired by rounded position): the PC id is the
             Xbox id renumbered as an intro uniqueID (level blocks: the nearest pair of the base intro map, unit_ids
             space 113, at or below the id, plus its offset), first u16 equal. The Symbol id map (DlcIds.sym, idmap
             type 100) gives the right value only by chance.
  unitid     (name kept for compatibility) the UnderWaterRay record array of the unit DTP (underwater light rays):
             count u32 at root +0x160, root +0x164 -> that many records of 0x100 bytes; record +0 = {u16 intro id of
             the instance the rays attach to, u16 0}. tru.exe reads the u16 at 0x6d7585 / 0x6d98c6 through
             INSTANCE_Find (0x5b3950) when record +0x84 bit 0 is clear. Every record below the count is judged. Base:
             the same intro renumbering; every record of a unit holds the same id (in the base game it is also the id
             the unit's water links name).
  intro70    Intro record (0x90 B, unit DTP +0x10 -> records) word +0x70: the base game keeps its bytes raw (Xbox byte
             order) in every word where the byte orders differ.
DLC side: the DLC intro ids are kept (the converter's intro rule: an id outside the base map stays as it is unless it
collides with a PC base intro id). So for waterlink / unitid the PC id must be the Xbox id; an Xbox id that is a base
Xbox intro id or a PC base intro id is AMBIGUOUS (never written, the scan fails). The fault form the converter wrote is
the Symbol map: a PC id = sym(Xbox id) (other half equal) is set (SYM); unitid also knows the record word swapped as a
u32 (PC word = the Xbox word in u32 byte order, so the u16 reads the other half; U32), set as well; any other
disagreement is UNEXPECTED (never written, the scan fails). intro70: a PC word that is another byte order of the Xbox word is set to the Xbox bytes
(ORDER); a PC word that is no byte order of it is UNEXPECTED. Relocated words are never judged or written.

Inputs (all read with the repository's own loaders; no cache):
  base pairs   tools/locals.py SRC ('tu' / 'xbase2' / 'xbase' against 'pcpatch' / 'pcbig') through
               chunkdoll_record_fix.load_named, units of work/generic/lists/pc_unitlist.txt
  id maps      dlc_generic.DlcIds (Symbol map), generic_type0.space_maps() (base intro map, space 113)
  DLC packs    tools/convert_dlc.py (R, PACKS) through thrall_extension_fix.xbox_sources: every pack that holds the
               name, the copy whose intros pair best with the PC unit is used (pack10 = DLC1, pack11 = DLC2)

Modes (from the repository root; read-only except `fix`):
  python -I tools/unit_intro_id_fix.py proof [--rules R1,R2] [--perturb] [--report R.json]
        base proof (pinned counts); exit 1 on any difference or when an input is not readable.
        --perturb is the harness check: Xbox id + 1 (waterlink, unitid: every record), u32 order instead of raw
        (intro70); the proof must then FAIL
  python -I tools/unit_intro_id_fix.py scan TREE[,TREE2] [--rules ..] [--names a.drm,b.drm] [--pack P] [--all]
                                       [--report R.json]
        per unit DRM the words a fix would change (nothing written); exit 1 when a word is to fix, a word is
        UNEXPECTED / AMBIGUOUS or the layout does not pair, 2 when no unit DRM found its Xbox original or a proof failed
  python -I tools/unit_intro_id_fix.py fix TREE OUT_DIR [--rules ..] [--names ..] [--pack P]
        changed files go to OUT_DIR/<relative path> (each write proven), then the written files are re-scanned;
        exit 1 when a re-scan still finds words or a file was refused
Library: plan(rules, XD, PD), fix_drm(rules, XD, raw) -> (new raw or None, changes, info); proven(rule).
"""
import sys, os, struct, collections, hashlib, json, bisect
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW
import drm_reloc as R
import thrall_extension_fix as TE
import watervolume_ids as WV
from unit_ids import level_info

RULES = ('waterlink', 'unitid', 'intro70')
LINK = 0x10                                  # water volume block word {u16 0, u16 linked id}
RAY_N, RAY_A, RAY = 0x160, 0x164, 0x100      # unit DTP root: UnderWaterRay count, pointer to the records, record size
INTRO70 = 0x70
ORDERS = TE.ORDERS                           # raw, u32, u16x2, u8u8u16, u16u8u8
STOP = ('UNEXPECTED', 'AMBIGUOUS')           # never written; the scan fails, fix refuses the file
FIXES = ('SYM', 'U32', 'ORDER')              # the known fault forms, written by fix
UNITLIST = 'pc_unitlist.txt'

PROOF_EXPECT = {
    # 21 base units with water volumes, 64 Xbox volumes paired by rounded position; PC id = intro renumbering of the
    # Xbox id in 64 / 64, the Symbol map only in 6; first u16 equal in all
    'waterlink': {'units': 21, 'volumes': 64, 'unpaired': 0, 'relocated': 0, 'first_equal': 64,
                  'R_block': 64, 'R_sym': 6, 'contradicting': 0},
    # 27 base units with UnderWaterRay records, 84 records (Xbox / PC counts equal; l2_cliffclimb and l2_puzzleroom
    # hold the array at another offset on each side); id = intro renumbering in 84 / 84 records (Symbol map 5),
    # second u16 0, every record = record 0 of its unit on both sides; 15 / 15 units with water: a water link = the id
    'unitid': {'units': 27, 'records': 84, 'one_side': 0, 'count_differs': 0, 'outside': 0, 'relocated': 0,
               'second_zero': 84, 'same_as_rec0': 84, 'R_block': 84, 'R_sym': 5, 'contradicting': 0,
               'water_units': 15, 'water_link_is_unit_id': 15},
    # intro +0x70 of every paired intro (77 units, 7 287 words): raw in 7 287 / 7 287; informative words (byte orders
    # differ) raw in 1 619 / 1 619
    'intro70': {'units': 77, 'words': 7287, 'raw_all': 7287, 'informative': 1619, 'raw': 1619, 'contradicting': 0,
                'relocated': 0},
}


# ------------------------------------------------------------------------------------------------ id rules
class Ids:
    """Symbol map and base intro map (both loaded once)"""
    _I = None

    @classmethod
    def get(cls):
        if cls._I is None: cls._I = cls()
        return cls._I

    def __init__(self):
        import dlc_generic as DG
        import generic_type0 as G0
        self.dg = DG.DlcIds()
        self.imap = G0.space_maps().get(G0.INTRO, {})
        if not self.imap: raise OSError('base intro map (generic_type0 space 113) is empty')
        self.ik = sorted(self.imap)
        self.pc_intro = set(self.imap.values())

    def sym(self, x):
        return self.dg.sym(x)

    def block(self, x):
        """base: Xbox id renumbered in the intro uniqueID numbering (nearest base pair at or below + its offset)"""
        k = bisect.bisect_right(self.ik, x) - 1
        return None if k < 0 else self.imap[self.ik[k]] + (x - self.ik[k])

    def dlc(self, x):
        """DLC: (wanted PC id or None, note) - the Xbox id kept; None when it is a base id on either side"""
        if x in (0, 0xffff): return x, 'null'
        if x in self.imap: return None, 'Xbox id %d is a base Xbox intro id' % x
        if x in self.pc_intro: return None, 'Xbox id %d collides with a PC base intro id' % x
        return x, 'kept'


# ------------------------------------------------------------------------------------------------ unit layout
class Unit:
    """a unit DRM (Drm of drm_write) on one platform: sections as dicts, level info, relocation caches"""
    def __init__(self, D, endian):
        self.D, self.e, self.E = D, endian, '>' if endian == 'be' else '<'
        self.secs = [dict(type=s.type, id=s.id, size=len(s.data), data=bytes(s.data), reloc=bytes(s.reloc))
                     for s in D.sections]
        self.info = level_info(self.secs, endian)
        self._r = {}

    def rel(self, si):
        """(internal pointer map, set of relocated word offsets) of section si"""
        if si not in self._r:
            r = R.parse(self.secs[si]['reloc'], self.e)
            self._r[si] = (dict(r.internal), set(r.pointer_offsets()) | set(r.id_offsets()))
        return self._r[si]

    def word(self, si, o):
        return self.secs[si]['data'][o:o + 4]

    def dtp(self):
        """section index of the unit DTP (Level +0x74 -> section, offset 0) or None"""
        if self.info is None: return None
        for si, so, do in R.parse(self.secs[0]['reloc'], self.e).external:
            if so == 0x74 and do == 0 and self.secs[si]['type'] == 7: return si
        return None

    def rays(self):
        """(section index, offset of record 0, count) of the UnderWaterRay array (root +0x160 count, root +0x164 ->
        records of 0x100 bytes), or None when the unit DTP has no +0x164 pointer"""
        si = self.dtp()
        if si is None: return None
        it, slots = self.rel(si)
        t = it.get(RAY_A)
        if t is None or RAY_N in slots: return None
        return si, t, struct.unpack_from(self.E + 'I', self.secs[si]['data'], RAY_N)[0]

    def ray_offsets(self, r):
        """record offsets of rays() r, or None when a record lies outside the section"""
        si, t, n = r
        return None if t + n * RAY > self.secs[si]['size'] else [t + k * RAY for k in range(n)]

    def volumes(self):
        return WV.volumes(self.secs, self.e) if self.info else []

    def intros(self):
        return self.info['intros'] if self.info else []

    def uid(self, si, o):
        return struct.unpack_from(self.E + 'I', self.secs[si]['data'], o + 0x58)[0]


def perm(w, p):
    return bytes(w[i] for i in p)


def judge_id(xw, pw, want_id, note, ids, id_half, u32=False):
    """u16-pair word whose half id_half (0 / 1) is an id: -> (status, wanted bytes or None, note); u32: the word
    swapped as a u32 is a known fault form too"""
    x = list(struct.unpack('>HH', xw)); p = list(struct.unpack('<HH', pw))
    if want_id is None:
        return 'AMBIGUOUS', None, note
    w = list(x); w[id_half] = want_id
    want = struct.pack('<HH', *w)
    if pw == want: return 'ok', want, note
    if p[1 - id_half] == x[1 - id_half] and p[id_half] == ids.sym(x[id_half]) and p[id_half] != want_id:
        return 'SYM', want, 'PC = sym(Xbox %d), want %d' % (x[id_half], want_id)
    if u32 and pw == perm(xw, ORDERS['u32']):
        return 'U32', want, 'PC = Xbox word in u32 order, want %d' % want_id
    return 'UNEXPECTED', want, 'PC %d/%d, want %d, sym(Xbox) %d' % (p[0], p[1], want_id, ids.sym(x[id_half]))


def judge_70(xw, pw):
    if pw == xw: return 'ok', xw, ''
    ords = sorted(n for n, q in ORDERS.items() if perm(xw, q) == pw)
    if ords: return 'ORDER', xw, 'PC = %s order of the Xbox word' % '/'.join(ords)
    return 'UNEXPECTED', xw, 'PC is no byte order of the Xbox word'


def intro_pairs(X, P):
    """[(Xbox (si, o), PC (si, o))] by index when both units hold the same intro count at the same offsets, else None"""
    xi, pi = X.intros(), P.intros()
    if len(xi) != len(pi) or any(a[1] != b[1] for a, b in zip(xi, pi)): return None
    return list(zip(xi, pi))


# ------------------------------------------------------------------------------------------------ plan / fix
def plan(rules, XD, PD):
    """-> dict(rows=[(rule, PC section index, section id, offset, key, Xbox word, PC word, wanted, status, note)],
    layout=[...], intros=(kept, paired)) for the DLC unit pair (Xbox Drm, PC Drm)"""
    ids = Ids.get()
    X, P = Unit(XD, 'be'), Unit(PD, 'le')
    res = dict(rows=[], layout=[], intros=(0, 0))
    if X.info is None or P.info is None:
        res['layout'].append('not a unit DRM on %s' % ('Xbox' if X.info is None else 'PC')); return res
    prs = intro_pairs(X, P)
    if prs is None:
        res['layout'].append('intros do not pair (Xbox %d, PC %d)' % (len(X.intros()), len(P.intros())))
    else:
        res['intros'] = (sum(1 for (xs, xo), (ps, po) in prs if X.uid(xs, xo) == P.uid(ps, po)), len(prs))

    def add(rule, xs, xo, ps, po, key, judge):
        xslots, pslots = X.rel(xs)[1], P.rel(ps)[1]
        if xo in xslots or po in pslots:
            res['layout'].append('%s DTP %d +0x%x: word relocated' % (rule, P.secs[ps]['id'], po)); return
        xw, pw = X.word(xs, xo), P.word(ps, po)
        if len(xw) != 4 or len(pw) != 4:
            res['layout'].append('%s DTP %d +0x%x: word outside the section' % (rule, P.secs[ps]['id'], po)); return
        st, want, note = judge(xw, pw)
        res['rows'].append((rule, ps, P.secs[ps]['id'], po, key, xw, pw, want, st, note))

    if 'waterlink' in rules:
        xv = X.volumes()
        for v in P.volumes():
            x = WV.pair_xbox(v, xv)
            if x is None:
                res['layout'].append('waterlink: PC volume intro %d uid %d has no Xbox volume' % (v['index'], v['uid'])); continue
            xid = struct.unpack_from('>H', X.secs[x['sec']]['data'], x['off'] + LINK + 2)[0]
            want, note = ids.dlc(xid)
            add('waterlink', x['sec'], x['off'] + LINK, v['sec'], v['off'] + LINK, 'blk+10 uid %d' % v['uid'],
                lambda xw, pw, w=want, n=note: judge_id(xw, pw, w, n, ids, 1))
    if 'unitid' in rules:
        rx, rp = X.rays(), P.rays()
        if (rx is None) != (rp is None):
            res['layout'].append('unitid: UnderWaterRay array on one side only (Xbox %s, PC %s)' % (rx, rp))
        elif rx is not None:
            xo, po = X.ray_offsets(rx), P.ray_offsets(rp)
            if rx[2] != rp[2]:
                res['layout'].append('unitid: UnderWaterRay count Xbox %d, PC %d' % (rx[2], rp[2]))
            elif xo is None or po is None:
                res['layout'].append('unitid: UnderWaterRay records outside the section (count %d)' % rx[2])
            else:
                for k, (a, b) in enumerate(zip(xo, po)):
                    xid = struct.unpack_from('>H', X.secs[rx[0]]['data'], a)[0]
                    want, note = ids.dlc(xid)
                    add('unitid', rx[0], a, rp[0], b, 'ray %d' % k,
                        lambda xw, pw, w=want, n=note: judge_id(xw, pw, w, n, ids, 0, u32=True))
    if 'intro70' in rules and prs is not None:
        for (xs, xo), (ps, po) in prs:
            add('intro70', xs, xo + INTRO70, ps, po + INTRO70, 'i+70 uid %d' % P.uid(ps, po), judge_70)
    return res


def todo_rows(info):
    return [r for r in info['rows'] if r[8] in FIXES]


def stop_rows(info):
    return [r for r in info['rows'] if r[8] in STOP]


def row_text(r):
    rule, k, sid, o, key, xw, pw, want, st, note = r
    return '%-9s DTP %d sec %d +%#07x %-16s Xbox %s PC %s rule %s %s%s' % (
        rule, sid, k, o, key, xw.hex(), pw.hex(), want.hex() if want else '?', st, (' [%s]' % note) if note else '')


def fix_drm(rules, XD, raw):
    """-> (new raw or None, changes [(rule, section index, offset, old, new, section id, key)], plan info); raises
    ValueError on an UNEXPECTED / AMBIGUOUS word or a layout fault, AssertionError when the write cannot be proven"""
    PD = DW.read(raw, 'le')
    info = plan(rules, XD, PD)
    bad = stop_rows(info)
    if bad or info['layout']:
        raise ValueError('%d stop word(s) %s, layout %s' % (len(bad), '; '.join(row_text(r) for r in bad[:5]), info['layout'][:5]))
    todo = todo_rows(info)
    if not todo: return None, [], info
    secs, changes = {}, []
    for rule, k, sid, o, key, xw, pw, want, st, note in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert bytes(b[o:o + 4]) == pw
        b[o:o + 4] = want
        changes.append((rule, k, o, pw, want, sid, key))
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    new = PD.write('le')
    if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    verify(rules, raw, new, changes, XD)
    return new, changes, info


def verify(rules, raw, new, changes, XD):
    """assert: decoded files differ only in the planned bytes, section headers / relocation blobs / names identical,
    re-plan finds 0 words -> number of differing bytes"""
    A, B = DW.read(raw, 'le'), DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    assert (A.ver, A.u0, A.u1) == (B.ver, B.u0, B.u1), 'file header changed'
    planned = {(k, q + j) for _, k, q, a, b, *_ in changes for j in range(4) if a[j] != b[j]}
    got = set()
    for k, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), len(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), len(b.data)), 'section %d header changed' % k
        if a.data != b.data: got |= {(k, i) for i in range(len(a.data)) if a.data[i] != b.data[i]}
    assert got == planned, '%d bytes differ, %d planned' % (len(got), len(planned))
    dec0, dec1 = DW.cdrm_decode(raw, 'le'), DW.cdrm_decode(new, 'le')
    assert len(dec0) == len(dec1), 'decoded size changed'
    nd = sum(1 for i in range(len(dec0)) if dec0[i] != dec1[i])
    assert nd == len(planned), 'decoded byte diff %d != planned %d' % (nd, len(planned))
    again = plan(rules, XD, B)
    assert not (todo_rows(again) or stop_rows(again) or again['layout']), 're-plan finds %d words' % (
        len(todo_rows(again) + stop_rows(again)))
    return len(got)


# ------------------------------------------------------------------------------------------------ proof
def base_units():
    """(name, Xbox Unit, PC Unit, Xbox source, PC source) of every base unit of the PC unit list that both sides hold"""
    import chunkdoll_record_fix as CR
    import objlists as OL
    names = [l.strip().split('\\')[-1] for l in open(os.path.join(OL.LISTS, UNITLIST)) if '\\' in l]
    n = 0
    for nm in names:
        if nm.startswith('dlc') or nm.startswith('container'): continue
        XD, xs = CR.load_named(nm, ('tu', 'xbase2', 'xbase'), 'be')
        PD, ps = CR.load_named(nm, ('pcpatch', 'pcbig'), 'le')
        if XD is None or PD is None: continue
        X, P = Unit(XD, 'be'), Unit(PD, 'le')
        if X.info is None or P.info is None: continue
        n += 1
        yield nm, X, P, xs, ps
    if not n: raise OSError('no base unit pair readable - check the archive paths in tools/locals.py (SRC)')


def proof_all(rules, log, perturb=False):
    """one pass over the base units -> {rule: counts}"""
    ids = Ids.get()
    dx = 1 if perturb else 0
    c = {r: collections.Counter() for r in rules}
    for nm, X, P, xs, ps in base_units():
        links = []
        if 'waterlink' in rules or 'unitid' in rules:
            pbypos = {v['pos']: v for v in P.volumes()}
            xv = X.volumes()
            for v in xv:
                xw = X.word(v['sec'], v['off'] + LINK)
                links.append(struct.unpack('>HH', xw)[1])
            if 'waterlink' in rules and xv:
                cw = c['waterlink']; cw['units'] += 1
                for v in xv:
                    p = pbypos.get(v['pos'])
                    if p is None: cw['unpaired'] += 1; continue
                    if v['off'] + LINK in X.rel(v['sec'])[1] or p['off'] + LINK in P.rel(p['sec'])[1]:
                        cw['relocated'] += 1; continue
                    xa, xb = struct.unpack('>HH', X.word(v['sec'], v['off'] + LINK))
                    pa, pb = struct.unpack('<HH', P.word(p['sec'], p['off'] + LINK))
                    xb += dx
                    cw['volumes'] += 1; cw['first_equal'] += xa == pa
                    ok = ids.block(xb) == pb
                    cw['R_block'] += ok; cw['R_sym'] += ids.sym(xb) == pb; cw['contradicting'] += not ok
                    if not ok: log('  waterlink %s vol uid %d: Xbox %d PC %d block %s' % (nm, v['uid'], xb, pb, ids.block(xb)))
        if 'unitid' in rules:
            cu = c['unitid']
            rx, rp = X.rays(), P.rays()
            if (rx is None) != (rp is None): cu['one_side'] += 1; log('  unitid %s: ray array on one side only' % nm)
            elif rx is not None and (rx[2] or rp[2]):
                xo, po = X.ray_offsets(rx), P.ray_offsets(rp)
                if rx[2] != rp[2]: cu['count_differs'] += 1; log('  unitid %s: count Xbox %d PC %d' % (nm, rx[2], rp[2]))
                elif xo is None or po is None: cu['outside'] += 1; log('  unitid %s: records outside the section' % nm)
                else:
                    cu['units'] += 1
                    x0 = p0 = None
                    for k, (a, b) in enumerate(zip(xo, po)):
                        if a in X.rel(rx[0])[1] or b in P.rel(rp[0])[1]: cu['relocated'] += 1; continue
                        xa, xb = struct.unpack('>HH', X.word(rx[0], a)); pa, pb = struct.unpack('<HH', P.word(rp[0], b))
                        if x0 is None: x0, p0 = xa, pa
                        cu['records'] += 1
                        cu['second_zero'] += xb == 0 and pb == 0
                        cu['same_as_rec0'] += xa == x0 and pa == p0
                        ok = ids.block(xa + dx) == pa
                        cu['R_block'] += ok; cu['R_sym'] += ids.sym(xa + dx) == pa; cu['contradicting'] += not ok
                        if not ok: log('  unitid %s ray %d: Xbox %d PC %d block %s' % (nm, k, xa + dx, pa, ids.block(xa + dx)))
                    if links and x0 is not None:
                        cu['water_units'] += 1; cu['water_link_is_unit_id'] += x0 in links
        if 'intro70' in rules:
            prs = intro_pairs(X, P)
            if prs is None: continue
            ci = c['intro70']; ci['units'] += 1
            for (xs_, xo), (ps_, po) in prs:
                xo += INTRO70; po += INTRO70
                if xo in X.rel(xs_)[1] or po in P.rel(ps_)[1]: ci['relocated'] += 1; continue
                xw, pw = X.word(xs_, xo), P.word(ps_, po)
                ci['words'] += 1; ci['raw_all'] += pw == (perm(xw, ORDERS['u32']) if perturb else xw)
                if len({perm(xw, q) for q in ORDERS.values()}) < 2: continue
                ci['informative'] += 1
                rule_w = perm(xw, ORDERS['u32']) if perturb else xw
                ok = pw == rule_w
                ci['raw'] += ok; ci['contradicting'] += not ok
                if not ok and ci['contradicting'] <= 5:
                    log('  intro70 %s uid %d: Xbox %s PC %s' % (nm, P.uid(ps_, po - INTRO70), xw.hex(), pw.hex()))
    return {r: dict(c[r]) for r in rules}


def matches(rule, got):
    exp = PROOF_EXPECT[rule]
    return all(got.get(k, 0) == v for k, v in exp.items()) and not set(got) - set(exp)


_PROVEN = {}


def proven(rules, log=None, perturb=False):
    """{rule: (ok, counts)} of the base proof, computed once per process (one pass for every rule not yet proven)"""
    todo = [r for r in rules if (r, perturb) not in _PROVEN]
    if todo:
        say = log or (lambda s: None)
        try:
            got = proof_all(todo, say, perturb)
        except OSError as ex:
            say('base proof: input not readable (%s)' % ex)
            got = {r: None for r in todo}
        for r in todo:
            ok = got[r] is not None and matches(r, got[r])
            say('rule %-9s: %s  %s%s' % (r, 'PROVEN' if ok else 'FAILED', got[r], '' if ok else ' (expected %s)' % PROOF_EXPECT[r]))
            _PROVEN[r, perturb] = (ok, got[r])
    return {r: _PROVEN[r, perturb] for r in rules}


def proof(rules, perturb=False, report=None):
    res = proven(rules, lambda s: print(s, flush=True), perturb)
    ok = all(v[0] for v in res.values())
    print('proof%s: %s' % (' (perturbed: Xbox id + 1, intro70 u32 order)' if perturb else '', 'PROVEN' if ok else 'FAILED'))
    if report: json.dump({r: dict(result='PROVEN' if v[0] else 'FAILED', counts=v[1]) for r, v in res.items()},
                         open(report, 'w', encoding='utf-8'), indent=1)
    return 0 if ok else 1


def require_proof(rules):
    res = proven(rules)
    bad = [r for r, v in res.items() if not v[0]]
    for r in bad: print('base proof of rule %s failed: %s - nothing checked (run `proof`)' % (r, res[r][1]))
    return not bad


# ------------------------------------------------------------------------------------------------ CLI
def is_unit(PD):
    U = Unit(PD, 'le')
    return U.info is not None and bool(U.intros())


def pick_source(rel, PD, pack, rules):
    """(Xbox Drm, pack) whose intros pair best with the PC unit (pairs, kept uids, fewest layout faults), or (None, None)"""
    best = None
    for XD, label in TE.xbox_sources(rel, pack):
        info = plan(rules, XD, PD)
        score = (info['intros'][1], info['intros'][0], -len(info['layout']))
        if best is None or score > best[0]: best = (score, XD, label)
    return (best[1], best[2]) if best else (None, None)


def units_of(tree, names, pack, rules):
    for rel, path in TE.tree_files(tree, names):
        raw = open(path, 'rb').read()
        PD = DW.read(raw, 'le')
        if not is_unit(PD): continue
        XD, label = pick_source(rel, PD, pack, rules)
        yield rel, raw, PD, XD, label


def scan(tree, rules, names=None, pack=None, show_all=False, report=None):
    """per unit DRM the words a fix would change -> exit code (0 none, 1 words / stop / layout, 2 no source / no proof)"""
    if not require_proof(rules): return 2
    tot, out, packs = collections.Counter(), [], collections.Counter()
    files = found = 0
    for rel, raw, PD, XD, label in units_of(tree, names, pack, rules):
        files += 1
        if XD is None: print('%s: no Xbox original in the DLC packs - not judged' % rel); continue
        found += 1; packs[label] += 1
        info = plan(rules, XD, PD)
        per = collections.Counter((r[0], r[8]) for r in info['rows'])
        for (r, st), n in per.items(): tot[r, st] += n
        tot['layout', ''] += len(info['layout'])
        todo, stop = todo_rows(info), stop_rows(info)
        tot['files', ''] += 1 if todo or stop or info['layout'] else 0
        if todo or stop or info['layout'] or show_all:
            print('%-40s (%s) intros kept %d/%d; %s' % (rel, label, info['intros'][0], info['intros'][1], ', '.join(
                '%s %d checked / %d to fix / %d stop' % (r, sum(per[r, s] for s in ('ok',) + FIXES + STOP),
                                                         sum(per[r, s] for s in FIXES), sum(per[r, s] for s in STOP))
                for r in rules)), flush=True)
            for u in info['layout']: print('   LAYOUT %s' % u)
            for x in (info['rows'] if show_all else [x for x in info['rows'] if x[8] != 'ok']): print('   ' + row_text(x))
        out.append(dict(rel=rel, pack=label, intros=info['intros'], layout=info['layout'],
                        rows=[row_text(x) for x in info['rows'] if x[8] != 'ok']))
    for r in rules:
        print('rule %-9s %d words checked, %d to fix, %d stop (%s)' % (
            r, sum(n for (q, s), n in tot.items() if q == r), sum(tot[r, s] for s in FIXES), sum(tot[r, s] for s in STOP),
            ', '.join('%s %d' % (s, n) for (q, s), n in sorted(tot.items(), key=str) if q == r) or 'none'))
    nfix = sum(tot[r, s] for r in rules for s in FIXES)
    nstop = sum(tot[r, s] for r in rules for s in STOP) + tot['layout', '']
    print('scan: %d unit DRMs, %d with an Xbox original (%s), %d words to fix, %d DRMs with findings, %d stop / layout' % (
        files, found, ', '.join('%s %d' % kv for kv in sorted(packs.items())), nfix, tot['files', ''], nstop))
    if report: json.dump(dict(totals={('%s %s' % k).strip(): v for k, v in tot.items()},
                              packs=dict(packs), files=out), open(report, 'w', encoding='utf-8'), indent=1)
    if files and not found:
        print('scan: no unit DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if nfix or nstop else 0


def fix_tree(tree, out_dir, rules, names=None, pack=None):
    """write every unit DRM of TREE that a rule changes to OUT_DIR/<rel> (each write proven), then re-scan the written
    files: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a file was refused"""
    if not require_proof(rules): return 2
    tot, written, refused = collections.Counter(), [], 0
    for rel, raw, PD, XD, label in units_of(tree, names, pack, rules):
        if XD is None: print('%s: no Xbox original in the DLC packs - not judged' % rel); continue
        try:
            new, ch, info = fix_drm(rules, XD, raw)
        except (ValueError, AssertionError) as ex:
            print('%s: refused (%s) - not written' % (rel, ex)); refused += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst, XD))
        for rule, k, q, a, b, sid, key in ch:
            tot[rule] += 1
            print('   %-9s DTP %d sec %d +%#07x %-16s %s -> %s' % (rule, sid, k, q, key, a.hex(), b.hex()))
        print('%-40s (%s) %d word(s), md5 %s (before %s)' % (rel, label, len(ch), hashlib.md5(new).hexdigest(),
                                                           hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst, XD in written:
        info = plan(rules, XD, DW.read(open(dst, 'rb').read(), 'le'))
        n = len(todo_rows(info)) + len(stop_rows(info)) + len(info['layout'])
        if n: print('RE-SCAN %s: %d word(s) left' % (rel, n))
        left += n
    print('fix: %d file(s) written to %s, words %s, re-scan %d word(s) left, refused %d' % (
        len(written), out_dir, dict(tot), left, refused))
    return 1 if left or refused else 0


def main(argv):
    a = list(argv)
    rules = (TE.opt(a, '--rules') or ','.join(RULES)).split(',')
    rep, pack, names = TE.opt(a, '--report'), TE.opt(a, '--pack'), TE.opt(a, '--names')
    names = set(names.split(',')) if names else None
    flags = {f for f in ('--all', '--perturb') if f in a}
    for f in flags: a.remove(f)
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        return proof(rules, '--perturb' in flags, rep)
    if '--perturb' in flags: print('--perturb is a proof option'); return 2
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, pack, '--all' in flags, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules, names, pack)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
