"""Data step "uiinit" (2026-11-09): re-derive the init value words of UI element members in DLC scripts from the Xbox
original, with the byte order per field proven on the base game (generalbank, Xbox <-> PC).

Why: the converter picks the byte order of script init words per label (init, base type, depth, offset, userType of
the top member - tools/script_conv.py initdata), not per real field. For the UI element userTypes (Xbox symbols 299 /
301 / 314 / 318 = PC 301 / 303 / 316 / 320) of the DLC 2 objective / hint notifier scripts (24482, 26535, 26556, ...),
the DLC 2 caption / title screen (26728) and the UI text script 3581 it wrote floats through the symbol map (0.1 ->
cccd334f, -1.0 -> 0000c160), u32 fields as 2 x u16 (field 4 -> 00040000, 1 -> 00010000) and the colour word ff606060
as two u16: the banner "OBJECTIVE / HINT REVEALED" runs on PC but is invisible (docs/ENGINE.md 7.4;
tools/ui_text_init_scan.py finds no intact text anchor in those scripts).

Rule (proof): base scripts of the same name in xbox:generalbank.drm and pc:generalbank.drm are paired by their name
Symbol (Xbox -> PC through the id map), their members by the place in the declaration order
(tools/script_member_pairs.align; pairing by (array, guessed name Symbol, type tag, userType) paired neighbour
entries: PC prompt ids 129 -> 139 / 131 -> 150 said other texts), same type tag and userType; the init trees of paired
members with a UI userType are walked in parallel (tools/script_init_from_pc.py leaves: same tree shape required). Per
(PC userType, type tag, path in the init tree) the word classes of tools/script_learn.py that turn EVERY informative
Xbox word into the PC word give the rule; where no class fits, a consistent whole-word value map (Xbox word -> PC word)
is the rule (the PC-only field +0x08 behind a text id: Xbox 0 -> PC 00010000); anything else is a contradiction
(exit 1). Apply: in a DLC script (the PC file keeps the Xbox offsets) every leaf of a UI member's init tree whose key
has a rule gets the rule's word from the Xbox original; id classes (symbols, ...) and leaves without a rule keep the
converter's word (counted); relocation / id slots are never touched.

Locals string ids (2026-11-11): with the locals string id map (tools/locals.py build; dlc_generic.locmap_path(),
TRUDLC_LOCMAP) the text id leaf of the UI text element (ut 301, path [0, 92]) proves as the locals class id16a:101 on
the base pairs (without the map a coincidental id16a:110 from 4 observations). Such leaves (LOC_CLASSES) are applied:
Xbox index (high u16) -> PC string id by the map, except where every base observation of that Xbox index shows one
other PC id (the PC's own button prompts, LOC_PC); an index outside the map keeps the converter's word (counted). The
map is required (exit 2 without it). Scripts are paired with their Xbox source by tools/dlc_script_pairs.py (id map +
name Symbol, renumbered scripts included, e.g. Xbox 1015 = PC 3581); scripts whose PC bytes are a PC base copy (route
pc_copy) are not touched.

Re-authored base copies (2026-11-30): a DLC script whose Xbox data is a copy of a base script (same name, same size)
and that kept the Xbox base word at a UI init leaf where the PC base holds another VALUE (no word class fits) gets the
PC base word (REAUTH; text id and id leaves never).

Usage (from the repository root; read-only except fix / apply):
  python -I tools/ui_init_fix.py proof [--report R.json]
        learn + prove on the base pairs; exit 1 on a contradiction or when a pinned count differs
  python -I tools/ui_init_fix.py scan TREE [--pack P] [--report R.json]
        the words the step would change (nothing written); exit 1 when any
  python -I tools/ui_init_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path> (only the planned words; relocations, headers and every other byte
        kept, each written file re-read and compared), then the written files are scanned again; the input tree is never
        written. Exit 1 on a write that does not prove or a re-scan that still plans words
  python -I tools/ui_init_fix.py apply TREE [--pack P] [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs (DLC scripts keep the Xbox offsets). The Xbox source of a name is found the
way tools/convert_dlc.py finds it (pack11 before pack10); --pack P moves pack P to the front (TRUDLC_PACK_FIRST).
Inputs: Xbox base layers (tools/dtp_word_classes.py BASE), PC base game (PC), Xbox DLC packs (tools/convert_dlc.py R),
the converter's id maps and section store (work/generic), the locals map.
Gate afterwards: tools/ui_text_init_scan.py TREE (exit 1 on a broken text anchor).
"""
import sys, os, struct, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R, script_conv as SC, script_func_list as FL, script_learn as L
import script_init_from_pc as SIP
import script_member_pairs as MP
from settings import shown

UI_UTS = (301, 303, 316, 320)          # PC userTypes of the UI element native types (Xbox 299 / 301 / 314 / 318)
BASE_SRC = ('generalbank.drm',)
ID_CLASSES = {c for c in L.CLASSES if c.startswith('id') or c in ('syma_r', 'r_symb')}
LOC_CLASSES = {'id16a:101'}             # locals string id in the high u16 (Xbox) -> PC string id (applied)
LOC_PC = {}             # {key: {Xbox index: PC id}} - every base observation of the index shows this other PC id
PREF = ('s32', 'raw', 's16', 'b2s16', 's16b2')
ZERO_RULE_MIN = 5       # Xbox 0 -> one non-zero PC value: only with at least this many unanimous base observations
# pinned proof counts: changing data or code must not move them silently. Measured with the Symbol map of this
# repository's tools/dlc_generic.py (2026-12-10). A Symbol map that also knows the declaration-order twin Symbols of the
# base script pairs (the contributor's tree) pairs more base scripts by name: 148 pairs, 573 members, 33336
# observations, s32 143, zero rule 213, 0 contradictions; on the two DLC 2 files checked (rebuilt from the B289 kit)
# the UI words this map gives equal that tree's word for word.
PINNED = {'base script pairs': 142, 'UI members paired': 518, 'observations': 30328, 'contradictions': 0,
          'rule s32': 139, 'zero rule ut 301 path [0, 100]: base observations': 194,
          # the text id leaf proves as the locals class once the map is read
          'rule id16a:101': 1,
          'locals text ids: PC prompt ids learned': 3}

_IDS = None
REAUTH_POS = {}         # learn: {Xbox base script name: (Xbox size, [(Xbox offset, key, Xbox word, PC word)]) or None}
REAUTH = {}             # re-authored copies: {Xbox base script name: (Xbox size, {Xbox offset: (Xbox word, PC word, key)})}


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def walk(data, reloc, e):
    rel = R.parse(reloc, e)
    W = SC.Walk(data, rel, e).run()
    return W, rel


def no_touch(rel):
    """offsets that are relocation / id slots (never rewritten)"""
    return set(rel.pointer_offsets()) | set(rel.id_offsets()) | set(dict(rel.internal))


def text_word(x):
    """4 bytes that start a NUL-terminated ASCII string (first byte printable, the rest printable or NUL)"""
    return 32 <= x[0] < 127 and all(32 <= b < 127 or b == 0 for b in x) and x != b'\0\0\0\0'


def script_name(d, e):
    return struct.unpack_from(('>' if e == 'be' else '<') + 'HH', d, 0x08)


def learn():
    """observations per (PC userType, tag, path) from the base pairs -> (rules, stats, contradictions)"""
    I = ids()
    obs = collections.defaultdict(list)
    st = collections.Counter()
    REAUTH_POS.clear()
    for name in BASE_SRC:
        X, xe = FL.sections('xbox:' + name)
        P, pe = FL.sections('pc:' + name)
        pmap = {}
        for t, sid, d, rl in P:
            if t == 8 and d: pmap.setdefault(script_name(d, 'le'), []).append((sid, d, rl))
        for t, sid, xd, xrl in X:
            if t != 8 or not xd: continue
            a, b = script_name(xd, 'be')
            cand = pmap.get((I.sym(a), I.sym(b)))
            if not cand: st['base scripts without a PC script of the same name'] += 1; continue
            if len(cand) > 1: st['base scripts with several PC scripts of the same name (first taken)'] += 1
            _, pd, prl = cand[0]
            Wx, rx = walk(xd, xrl, 'be'); Wp, rp = walk(pd, prl, 'le')
            nx, np_ = no_touch(rx), no_touch(rp)
            mx = SIP.members(Wx, xd, 'be')
            # the PC twin of a member / arg / local by its place in the declaration order
            # (script_member_pairs.align), not by the converter's guessed name Symbol
            twin, _ = MP.align(xd, xrl, pd, prl, I, None, Wx=Wx, Wp=Wp)
            st['base script pairs'] += 1
            xname = (a, b)
            if xname in REAUTH_POS: REAUTH_POS[xname] = None        # two Xbox base scripts of one name: no copy rule
            else: REAUTH_POS[xname] = (len(xd), [])
            for (arr, nm, tag, ut), la in mx.items():
                put = I.sym(ut)
                if put not in UI_UTS: continue
                for ma in la:
                    mb = twin.get(ma)
                    if mb is None: st['UI members without a PC twin'] += 1; continue
                    if struct.unpack_from('<IH', pd, mb) != (tag, put):
                        st['UI members whose PC twin has another userType (skipped)'] += 1; continue
                    if struct.unpack_from('<H', pd, mb + 14)[0] != I.sym(nm): st['UI members paired, PC name != DlcIds.sym(Xbox name)'] += 1
                    ia, ib = Wx.it.get(ma + 16), Wp.it.get(mb + 16)
                    if ia is None or ib is None: continue
                    lx, lp = list(SIP.leaves(Wx, Wx.it, ia)), list(SIP.leaves(Wp, Wp.it, ib))
                    if [p for p, _ in lx] != [p for p, _ in lp]: st['UI members with another init tree shape (skipped)'] += 1; continue
                    st['UI members paired'] += 1
                    for (path, ox), (_, op) in zip(lx, lp):
                        if ox in nx or op in np_ or ox + 4 > len(xd) or op + 4 > len(pd): continue
                        obs[(put, tag, path)].append((bytes(xd[ox:ox + 4]), bytes(pd[op:op + 4])))
                        if REAUTH_POS.get(xname) is not None:
                            REAUTH_POS[xname][1].append((ox, (put, tag, path), bytes(xd[ox:ox + 4]), bytes(pd[op:op + 4])))
    rules, contra = {}, []
    for key, Lo in obs.items():
        st['observations'] += len(Lo)
        info, zero = [], collections.Counter()
        for x, p in Lo:
            outs = {c: L.apply_word(x, c, I) for c in L.CLASSES}
            if x == b'\0\0\0\0': zero[p.hex()] += 1
            if len(set(outs.values())) == 1 and outs['s32'] == p: continue
            cs = {c for c, v in outs.items() if v == p}
            if not cs:
                # the PC holds another VALUE (Crystal re-authored the UI: positions, sizes, the PC-only field) - says
                # nothing about the byte order; counted, never taken over except the zero rule below
                st['observations with a re-authored PC value (no byte order fits)'] += 1; continue
            info.append((x, p, cs))
        zr = None
        if zero and len(zero) == 1:
            v, n = next(iter(zero.items()))
            if v != '00000000' and n >= ZERO_RULE_MIN: zr = v
        if not info and zr is None: st['keys without information'] += 1; continue
        ok = set.intersection(*[s for _, _, s in info]) if info else set()
        if info and not ok and all('s32' in s or ('raw' in s and text_word(x)) for x, _, s in info):
            # a union word: a number (s32) or the first 4 characters of a string ("null", "00") - both seen, nothing else
            rules[key] = ('cls', 's32text', len(info), zr); st['rule s32 / text start raw'] += 1; continue
        if info and not ok:
            if all(s & ID_CLASSES for _, _, s in info):
                rules[key] = ('cls', 'id-mixed', len(info), zr); st['rule id (mixed id classes, kept)'] += 1; continue
            contra.append((key, [(x.hex(), p.hex(), sorted(s)) for x, p, s in info[:6]])); continue
        c = (next((q for q in PREF if q in ok), None) or sorted(ok, key=lambda q: L.CLASSES.index(q))[0]) if ok else None
        rules[key] = ('cls', c, len(info), zr)
        st['rule %s' % c] += 1
        if zr:
            st['zero rule (Xbox 0 -> one PC value in every base observation)'] += 1
            st['zero rule ut %d path %s: base observations' % (key[0], list(key[2]))] = sum(zero.values())
    # locals string id leaves - per Xbox index the PC ids of ALL base observations; one id other than the map's =
    # the PC's own prompt (LOC_PC); several ids = the map is kept (counted)
    LOC_PC.clear()
    for key, r in rules.items():
        if r[1] not in LOC_CLASSES: continue
        seen = collections.defaultdict(set)
        for x, p in obs[key]:
            hi, lo = struct.unpack('>HH', x)
            if lo or hi in (0, 0xffff): continue
            seen[hi].add(struct.unpack('<I', p)[0])
            st['locals text id base observations: %s' % ('= map' if L.apply_word(x, r[1], I) == p else 'other PC id')] += 1
        for hi, ps in seen.items():
            if len(ps) > 1: st['locals text ids with several PC ids on the base (map kept)'] += 1; continue
            pv = next(iter(ps))
            if struct.pack('<I', pv) != L.apply_word(struct.pack('>HH', hi, 0), r[1], I):
                LOC_PC.setdefault(key, {})[hi] = pv
        st['locals text ids: PC prompt ids learned'] += len(LOC_PC.get(key, {}))
    reauth_learn(rules, st, I)
    st['contradictions'] = len(contra)
    return rules, st, contra


def reauth_learn(rules, st, I):
    """re-authored copies (2026-11-30): the re-authored base observations (no word
    class turns the Xbox word into the PC word: the PC set another VALUE) per Xbox base script name and Xbox offset ->
    REAUTH. Text id leaves (LOC_CLASSES: the PC base holds test texts there, generalbank 72 +0x51d0 429) and id / Symbol
    leaves (ID_CLASSES, id-mixed) are never taken. Applied by plan_drm only to a DLC script whose Xbox data is a copy
    of that base script (same name, same size) and only where the DLC kept the Xbox base word."""
    REAUTH.clear()
    for xname, v in REAUTH_POS.items():
        if v is None: st['re-authored copy rule: base names with several Xbox scripts (no rule)'] += 1; continue
        n, rows = v
        words = {}
        for ox, key, x, p in rows:
            r = rules.get(key)
            if r is not None and (r[1] in LOC_CLASSES or r[1] in ID_CLASSES or r[1] == 'id-mixed'): continue
            if any(L.apply_word(x, c, I) == p for c in L.CLASSES): continue
            words[ox] = (x, p, key)
        if words:
            REAUTH[xname] = (n, words)
            st['re-authored copy rule: base words'] += len(words)
    st['re-authored copy rule: base scripts'] = len(REAUTH)


def reauth_word(xd, o, xw):
    """the PC base word for a UI init leaf at Xbox offset o of a DLC script that is a copy of a base script and kept
    the Xbox base word there (None otherwise)"""
    r = REAUTH.get(script_name(xd, 'be'))
    if r is None or r[0] != len(xd) or o not in r[1]: return None
    x, p, _ = r[1][o]
    return p if xw == x else None


def xbox_sections(name, cache):
    """all Xbox sections of the DRM's source (list of drm.sections_with_data dicts, [] when none)"""
    if name not in cache:
        import convert_dlc as CD
        from drm import cdrm_decode, sections_with_data
        raw, _ = CD.raw_dlc(name)
        cache[name] = sections_with_data(cdrm_decode(raw, 'be'), 'be')[1] if raw else []
    return cache[name]


def same_tree(Wx, xd, W, a, tag, ut, lv, I):
    """a script longer than its Xbox source (e.g. a vtable re-laid behind the data): the member entry at a and its
    whole init tree must sit at the same offsets on both sides - Xbox entry with the same tag and (mapped) userType,
    the same init pointer, the same leaf paths at the same offsets"""
    if a + 20 > len(xd): return False
    xt, xut = struct.unpack_from('>IH', xd, a)
    if xt != tag or I.sym(xut) != ut: return False
    ia = Wx.it.get(a + 16)
    return ia is not None and ia == W.it.get(a + 16) and list(SIP.leaves(Wx, Wx.it, ia)) == lv


def plan_drm(path, rules, cache, st, raw=None):
    """[(section index, offset, old, new, script id, key, class)] for one PC DRM (raw = its bytes when not read from
    path; path then only names the Xbox source)"""
    import dlc_script_pairs as SP
    I = ids()
    D = DW.read(raw if raw is not None else open(path, 'rb').read(), 'le')
    out = []
    pm = None
    for si, s in enumerate(D.sections):
        if s.type != 8 or not s.data: continue
        W, rel = walk(s.data, s.reloc, 'le')
        mem = SIP.members(W, s.data, 'le')
        ui = [(k, a) for k, la in mem.items() if k[3] in UI_UTS for a in la if W.it.get(a + 16) is not None]
        if not ui: continue
        if pm is None:
            # the Xbox script by the converter's id map + name Symbol (dlc_script_pairs; the Xbox section of the PC id
            # would miss renumbered scripts such as PC 3581 = Xbox 1015)
            pm, pst = SP.pairs(xbox_sections(os.path.basename(path), cache), D, I)
            for k, v in pst.items(): st['pairing: ' + k] += v
        x, route = pm.get(si, (None, None))
        if x is None: st['scripts with UI members but no Xbox section (kept)'] += 1; continue
        if route == 'pc_copy': st['scripts with UI members, PC bytes (route pc_copy, kept)'] += 1; continue
        if x['id'] != s.id: st['scripts with UI members, renumbered (Xbox id != PC id)'] += 1
        xd = x['data']
        longer = len(s.data) > len(xd)
        if len(s.data) < len(xd): st['scripts shorter than the Xbox section (kept)'] += 1; continue
        Wx = ntx = None
        if longer:
            # B289: one more vtable entry (count +0x3c one higher), the pointer table behind the data re-laid, 16 or
            # 32 bytes more; every member is checked on its own (same_tree), Xbox relocation slots are never written
            Wx, rx = walk(xd, x['reloc'], 'be'); ntx = no_touch(rx)
            st['scripts longer than the Xbox section (members checked one by one)'] += 1
        nt = no_touch(rel)
        st['scripts with UI members'] += 1
        seen = set()
        for (arr, nm, tag, ut), a in ui:
            lv = list(SIP.leaves(W, W.it, W.it[a + 16]))
            if longer and not same_tree(Wx, xd, W, a, tag, ut, lv, I):
                st['UI members of a longer script not at the Xbox offsets (kept)'] += 1; continue
            for path_, o in lv:
                if o in seen or o in nt or o + 4 > len(xd) or (longer and o in ntx): continue
                seen.add(o)
                r = rules.get((ut, tag, path_))
                pw = bytes(s.data[o:o + 4]); xw = bytes(xd[o:o + 4])
                ra = reauth_word(xd, o, xw)
                if ra is not None:
                    # copy of a base script, word kept by the DLC, PC base re-authored it -> the PC value
                    st['UI words of a base copy re-authored on the PC'] += 1
                    if ra != pw: out.append((si, o, pw, ra, s.id, (ut, tag, path_), REAUTH_CLASS, xw))
                    continue
                if r is None: st['UI words without a base rule (kept)'] += 1; continue
                _, c, _, zr = r
                if zr is not None and xw == b'\0\0\0\0':
                    new, c = bytes.fromhex(zr), 'zero->%s' % zr
                elif c is None: st['UI words with only a zero rule, Xbox not 0 (kept)'] += 1; continue
                elif c in LOC_CLASSES:
                    hi, lo = struct.unpack('>HH', xw)
                    I.loc(1)                                    # loads the map (main() checked that it exists)
                    if lo or hi == 0xffff: st['UI text id words not in the index form (kept)'] += 1; continue
                    if hi == 0: new = L.apply_word(xw, c, I)
                    elif hi in LOC_PC.get((ut, tag, path_), {}): new, c = struct.pack('<I', LOC_PC[(ut, tag, path_)][hi]), c + ' PC prompt'
                    elif hi in I._loc: new = L.apply_word(xw, c, I)
                    else: st['UI text id words outside the locals map (kept)'] += 1; continue
                    st['UI text id words (locals map)'] += 1
                elif c == 'id-mixed' or c in ID_CLASSES: st['UI id words (kept: converter id maps)'] += 1; continue
                elif c == 's32text': new = xw if text_word(xw) else L.apply_word(xw, 's32', I)
                else: new = L.apply_word(xw, c, I)
                if new == pw: st['UI words already right'] += 1; continue
                out.append((si, o, pw, new, s.id, (ut, tag, path_), c, xw))
    return D, out


REAUTH_CLASS = 'reauthored-copy'


def drms(tree):
    for r, _, fs in os.walk(tree):
        for f in sorted(fs):
            if f.lower().endswith('.drm'): yield os.path.join(r, f)


def run_tree(tree, write, rules, report, out_dir=None):
    """plan (and with write: write) every DRM of tree; out_dir = write the changed files to out_dir/<relative path>
    instead of in place -> (stats, files that did not prove, [(relative path, written file)])"""
    cache, st, rows, bad, written = {}, collections.Counter(), [], 0, []
    for p in drms(tree):
        try:
            D, plan = plan_drm(p, rules, cache, st)
        except Exception as ex:
            st['DRMs not read'] += 1; print('%s: not read (%s)' % (p, ex)); continue
        if not plan: continue
        st['DRMs with changes'] += 1; st['words changed'] += len(plan)
        for si, o, old, new, sid, key, c, xw in plan:
            rows.append(dict(drm=os.path.basename(p), script=sid, off=o, old=old.hex(), new=new.hex(), ut=key[0],
                             path=list(key[2]), rule=c, xbox=xw.hex()))
        print('%s: %d words (scripts %s)' % (os.path.basename(p), len(plan), ','.join(sorted({str(x[4]) for x in plan}))))
        if not write: continue
        old_raw = open(p, 'rb').read()
        before = DW.read(old_raw, 'le')
        for si, o, oldw, new, *_ in plan:
            s = D.sections[si]
            d = bytearray(s.data); d[o:o + 4] = new; s.data = bytes(d)
        raw = DW.cdrm_encode(D.write('le'), 'le')
        E = DW.read(raw, 'le')
        want = {(si, o): new for si, o, _, new, *_ in plan}
        ok = len(E.sections) == len(before.sections)
        for si, (a, b) in enumerate(zip(before.sections, E.sections)):
            if (a.type, a.id, a.reloc) != (b.type, b.id, b.reloc) or len(a.data) != len(b.data): ok = False; break
            for o in range(0, len(a.data), 4):
                exp = want.get((si, o), a.data[o:o + 4])
                if b.data[o:o + 4] != exp: ok = False; break
            if len(a.data) % 4 and a.data[-(len(a.data) % 4):] != b.data[-(len(a.data) % 4):]: ok = False
            if not ok: break
        if not ok:
            bad += 1; print('%s: write does NOT prove - file left unchanged' % p); continue
        rel = os.path.relpath(p, tree)
        dst = os.path.join(out_dir, rel) if out_dir else p
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(raw)
        written.append((rel, dst))
        st['DRMs written'] += 1
        print('%s: written, md5 %s (before %s)' % (rel, hashlib.md5(raw).hexdigest(), hashlib.md5(old_raw).hexdigest()))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    if report:
        json.dump(dict(tree=shown(tree), write=write, out=out_dir and shown(out_dir), stats=dict(st),
                       rows=rows), open(report, 'w'), indent=1)
    return st, bad, written


def rescan(written, rules):
    """words still planned in the written files (0 = the step is idempotent on its own output)"""
    st, left = collections.Counter(), 0
    for rel, dst in written:
        _, plan = plan_drm(dst, rules, {}, st)
        if plan: print('RE-SCAN %s: %d word(s) left' % (rel, len(plan)))
        left += len(plan)
    print('re-scan: %d file(s), %d word(s) left' % (len(written), left))
    return left


def main(argv):
    if not argv:
        print(__doc__); return 2
    rep = None
    if '--report' in argv: k = argv.index('--report'); rep = argv[k + 1]; del argv[k:k + 2]
    if '--pack' in argv:
        k = argv.index('--pack'); os.environ['TRUDLC_PACK_FIRST'] = argv[k + 1]; del argv[k:k + 2]
    import dlc_generic as DG
    if not os.path.exists(DG.locmap_path()):
        # without the map the text id leaf proves as a coincidental id class and every UI text id keeps the
        # Symbol-mapped Xbox index (a wrong text instead of none)
        print('no locals string id map %s (tools/locals.py build OUT, then TRUDLC_LOCMAP=OUT)'
              % os.path.normpath(DG.locmap_path()))
        return 2
    if argv[0] == 'fix' and len(argv) == 3 and os.path.abspath(argv[2]) == os.path.abspath(argv[1]):
        print('OUT_DIR must not be the input tree (use apply to write in place)'); return 2
    rules, st, contra = learn()
    if argv[0] == 'proof':
        for k in sorted(st): print('  %-60s %d' % (k, st[k]))
        for key, ex in contra: print('CONTRADICTION ut %d tag %#x path %s: %s' % (key[0], key[1], key[2], ex))
        pin = [k for k, v in PINNED.items() if st.get(k) != v]
        for k in pin: print('PINNED COUNT DIFFERS: %s = %s (pinned %s)' % (k, st.get(k), PINNED[k]))
        maps = {('%d %#x %s' % (k[0], k[1], list(k[2]))): r[3] for k, r in rules.items() if r[3]}
        for k, v in sorted(maps.items()): print('zero rule %s: Xbox 0 -> %s' % (k, v))
        for k, m in sorted(LOC_PC.items()):
            print('locals text id %d %#x %s: PC prompt ids %s' % (k[0], k[1], list(k[2]), dict(sorted(m.items()))))
        print('rules %d (%s), contradictions %d' % (len(rules), ', '.join('%s %d' % kv for kv in sorted(collections.Counter(
            str(r[1]) for r in rules.values()).items())), len(contra)))
        if rep:
            json.dump(dict(stats=dict(st), contradictions=[[list(map(str, k)), e] for k, e in contra], zero_rules=maps,
                           loc_pc={'%d %#x %s' % (k[0], k[1], list(k[2])): {str(a): b for a, b in sorted(m.items())}
                                   for k, m in LOC_PC.items()},
                           rules={'%d %#x %s' % (k[0], k[1], list(k[2])): [r[1], r[2], r[3]] for k, r in rules.items()}),
                      open(rep, 'w'), indent=1)
        return 1 if contra or pin else 0
    if contra:
        print('base rule has %d contradictions - not applied (run proof)' % len(contra)); return 1
    if argv[0] == 'scan' and len(argv) == 2:
        st2, _, _ = run_tree(argv[1], False, rules, rep)
        return 1 if st2.get('words changed') or st2.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st2, bad, written = run_tree(argv[1], True, rules, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, rules)
        print('%s: %d file(s) written, %d words, %d refused, %d not read, re-scan %d word(s) left'
              % (argv[0], len(written), st2.get('words changed', 0), bad, st2.get('DRMs not read', 0), left))
        return 1 if bad or left or st2.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
