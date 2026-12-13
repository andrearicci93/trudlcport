#!/usr/bin/env python3
"""uidebugtext_fix.py - the init words of `uidebugtext` script members in already converted DLC DRMs (scan / fix / base).

Why: the converter's learned script table has no informative base word for the native type `uidebugtext` (Xbox
userType Symbol 329), so every init word of such a member fell back to the generic label prefix and came out as u16
halves with the first half Symbol-mapped (flag 1 -> 0x00010000, 0.1 -> 0xcccd334f, -1.0 -> 0x0000c160).
`tools/script_learn.py` now classes these words by the PC layout (`uidebug_words`, docs/ENGINE.md 7.2); that helps
new conversions only. This tool applies the same rule to a finished tree (a baseline), without converting again.

One source of truth: the leaves and their classes come from `script_learn.uidebug_roots` / `uidebug_words` on the
Xbox original; the wanted PC word is `script_learn.apply_word(Xbox word, class)`. Nothing is typed in here.

Rule `uidebug` (per DLC DRM, per type-8 section that the Xbox original has under the same id):
  layout  every uidebugtext member / argument / local of the Xbox section must sit at the same offset in the PC
          section, with the PC userType 331 and the same init pointer; otherwise the section is LAYOUT (never written)
  word    for every init leaf: PC word = wanted -> ok; PC word = one of the converter's outputs for that Xbox word
          (any class of script_learn.CLASSES, i.e. the fault) -> fix; anything else -> UNEXPECTED (never written, the
          scan fails). Pointers / relocated words are never written.
  path    a leaf word that is the count or a data word of an inline u16 array of the Xbox section ({u32 n, internal
          pointer to the next word, u16[n]}, tools/script_u16array_check.arrays) is a Symbol path that tru.exe resolves
          by name (0x4c9410 -> 0x4d08e0); it is never planned (status `path`, kept). The u32 swap of such a path
          turned {0x14f6} into {0x0000, 0x14f6}: 0x4d08e0 found no member, and 0x4c94ac read a NULL vtable (crash).
  g_pda   g_pda.drm is never planned (SKIP): tools/gpda_port.py builds it and its gates own every init word and path
          of the ported PDA scripts (step GPDA of tools/build_chain.py, after this one).
B281: 415 words in 46 members of 24 unit DRMs (19 script ids), 0 UNEXPECTED / LAYOUT, 0 path words.

Inputs: the DLC packs of tools/convert_dlc.py (R, PACKS): every pack that holds the name, the copy that pairs best is
used. No cache, nothing from `work/` (except `base`: the base pairs and the saved table of
tools/script_learn.py in `work/script/`, built by tools/script_pairs.py and `script_learn.py save`).

Modes (from the repository root; read-only except `fix`):
  python -I tools/uidebugtext_fix.py scan TREE[,TREE2] [--names a.drm,b.drm] [--pack P] [--all] [--report R.json]
        per DRM the words a fix would change (nothing written); exit 1 when a word is to fix or UNEXPECTED / LAYOUT,
        2 when no DRM with uidebugtext members found its Xbox original
  python -I tools/uidebugtext_fix.py fix TREE OUT_DIR [--names a.drm,b.drm] [--pack P]
        changed files go to OUT_DIR/<relative path> (each write proven: only the planned bytes differ, headers and
        relocations equal, re-plan 0), then the written files are re-scanned; exit 1 when a re-scan still finds words
        or a file was refused. The input tree is never written.
  python -I tools/uidebugtext_fix.py base [--all]
        the rule on the base pairs that `tools/script_learn.py eval` uses (work/script/pairs_8.pkl, saved table
        work/script/script_table.pkl): every pair whose Xbox section has uidebugtext init words is converted with the
        rule off and on (TRUDLC_SCRIPT_UIDEBUG) and compared with its PC section; --all lists every such pair.
        Writes nothing (`eval` re-saves the table). Exit 1 when a pair gets worse with the rule.
`scan TREE,OUT_DIR` checks the tree as it will be installed (a later tree wins).
Library: fix_drm(XD, raw) -> (new raw or None, changes, info).
"""
import sys, os, struct, collections, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW, script_conv as SC, script_learn as SL

UIDEBUG_PC_UT = 331        # PC userType Symbol of uidebugtext (Xbox SL.UIDEBUG_UT = 329)
STOP = ('UNEXPECTED', 'LAYOUT')
SKIP = {'g_pda.drm'}       # built by tools/gpda_port.py (step GPDA); its gates own the ported scripts' init words


class Sec:
    """one type-8 section: data, endian, internal pointer map, pointer / id slots"""
    def __init__(self, s, endian):
        self.type, self.id, self.data, self.e = s.type, s.id, bytes(s.data), endian
        self.E = '>' if endian == 'be' else '<'
        self.rel = R.parse(bytes(s.reloc), endian)
        self.it = dict(self.rel.internal)
        self.slots = set(self.rel.pointer_offsets()) | set(self.rel.id_offsets())


_IDS = None
def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def scripts(D, endian):
    return {s.id: (k, Sec(s, endian)) for k, s in enumerate(D.sections) if s.type == 8}


def fault_forms(xw):
    """every word the converter could have written for this Xbox word (one per class of the learned table)"""
    out = set()
    for c in SL.CLASSES:
        try: out.add(SL.apply_word(xw, c, ids()))
        except (KeyError, ValueError, TypeError, struct.error): pass
    return out


def u16_array_words(x):
    """offsets of the count and data words of every inline u16 array of the Xbox section x (Symbol paths)"""
    from script_u16array_check import arrays
    out = set()
    for co, n, t, words in arrays(x.data, x.rel):
        out.add(co)
        out.update(t + 4 * k for k in range(words))
    return out


def plan(XD, PD):
    """-> dict(rows=[(PC section index, section id, offset, Xbox word, PC word, wanted, status)], members=n,
    layout=[...]) for one DRM; status ok / fix / UNEXPECTED / path (a u16 array word, kept)"""
    res = dict(rows=[], members=0, layout=[])
    ps = scripts(PD, 'le')
    for sid, (_, x) in scripts(XD, 'be').items():
        W = SC.walk(x.data, x.rel)
        roots = SL.uidebug_roots(x.data, W)
        if not roots: continue
        paths = u16_array_words(x)
        if sid not in ps: res['layout'].append('script %d: not in the PC file' % sid); continue
        k, p = ps[sid]
        bad = [a for a, ia in roots if a + 20 > len(p.data) or p.it.get(a + 16) != ia or
               struct.unpack_from('<H', p.data, a + 4)[0] != UIDEBUG_PC_UT]
        if bad: res['layout'].append('script %d: member entries %s differ' % (sid, ', '.join('+%#x' % a for a in bad[:5]))); continue
        res['members'] += len(roots)
        for o, c in sorted(SL.uidebug_words(x.data, W).items()):
            if o in x.slots or o in p.slots or o + 4 > len(p.data):
                res['layout'].append('script %d +%#x: pointer / outside the PC section' % (sid, o)); continue
            xw, pw = x.data[o:o + 4], p.data[o:o + 4]
            if o in paths:
                res['rows'].append((k, sid, o, xw, pw, pw, 'path')); continue
            want = SL.apply_word(xw, c, ids())
            st = 'ok' if pw == want else ('fix' if pw in fault_forms(xw) else 'UNEXPECTED')
            res['rows'].append((k, sid, o, xw, pw, want, st))
    return res


def todo_rows(info): return [r for r in info['rows'] if r[6] == 'fix']
def stop_rows(info): return [r for r in info['rows'] if r[6] in STOP]
def path_rows(info): return [r for r in info['rows'] if r[6] == 'path']


def fix_drm(XD, raw):
    """-> (new raw or None, changes [(section index, offset, old, new, script id)], plan info); raises ValueError on an
    UNEXPECTED word or a layout fault, AssertionError when the write cannot be proven"""
    PD = DW.read(raw, 'le')
    info = plan(XD, PD)
    if stop_rows(info) or info['layout']:
        raise ValueError('%d UNEXPECTED word(s), layout %s' % (len(stop_rows(info)), info['layout'][:5]))
    todo = todo_rows(info)
    if not todo: return None, [], info
    secs, changes = {}, []
    for k, sid, o, xw, pw, want, st in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert bytes(b[o:o + 4]) == pw
        b[o:o + 4] = want
        changes.append((k, o, pw, want, sid))
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    new = PD.write('le')
    if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    verify(raw, new, changes, XD)
    return new, changes, info


def verify(raw, new, changes, XD):
    """assert: decoded files differ only in the planned bytes, section headers / relocations / names identical,
    re-plan finds 0 words -> number of differing bytes"""
    A, B = DW.read(raw, 'le'), DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    planned = {(k, q + j) for k, q, a, b, _ in changes for j in range(4) if a[j] != b[j]}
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
    again = plan(XD, B)
    assert not (todo_rows(again) or stop_rows(again)), 're-plan finds %d words' % len(todo_rows(again) + stop_rows(again))
    return len(got)


# ------------------------------------------------------------------------------------------------ CLI
def xbox_sources(rel, pack=None):
    """[(Xbox Drm, pack)] of every DLC pack of convert_dlc.PACKS that holds the name (sub folder first, then the bare
    name); pack = only that pack (e.g. pack10)"""
    import convert_dlc as CD
    from archive import Archive
    from drm import cdrm_decode
    from names import crc
    out = []
    for p in CD.PACKS:
        label = p.split('/')[-1][:-4]
        if pack and label != pack: continue
        A = Archive(CD.R + p, 'be')
        for n in (rel.replace('/', '\\'), os.path.basename(rel)):
            r = [x for x in A.find(crc('xenon-w\\' + n)) if x['spec'] == 0xffffffff]
            if r: out.append((DW.read(cdrm_decode(A.read(r[0]), 'be'), 'be'), label)); break
    return out


def has_uidebug(PD):
    """pre-filter (no archive read): a PC type-8 section with a member / argument / local entry of userType 331"""
    for s in PD.sections:
        if s.type != 8: continue
        d = bytes(s.data)
        W = SC.walk(d, R.parse(bytes(s.reloc), 'le'), 'le')
        for nm, t, n, sz in W.arrays:
            if nm not in ('members', 'args', 'locals') or sz != 20: continue
            if any(struct.unpack_from('<H', d, t + 20 * k + 4)[0] == UIDEBUG_PC_UT for k in range(n) if t + 20 * k + 6 <= len(d)):
                return True
    return False


def pick_source(rel, PD, pack):
    """(Xbox Drm, pack) whose uidebugtext members pair best with the PC file (most members, fewest layout faults /
    words to fix), or (None, None)"""
    best = None
    for XD, label in xbox_sources(rel, pack):
        info = plan(XD, PD)
        score = (info['members'], -len(info['layout']), -len(todo_rows(info)))
        if best is None or score > best[0]: best = (score, XD, label, info)
    return (best[1], best[2]) if best and best[3]['members'] else (None, None)


def tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def skipped(rel):
    """True (and one line) for a file of SKIP"""
    if os.path.basename(rel).lower() not in SKIP: return False
    print('%-45s skipped: built by tools/gpda_port.py (step GPDA), never planned here' % rel)
    return True


def row_text(r):
    k, sid, o, xw, pw, want, st = r
    if st == 'path': return 'script %d sec %d +%#07x Xbox %s PC %s u16 array word (Symbol path), kept' % (sid, k, o, xw.hex(), pw.hex())
    return 'script %d sec %d +%#07x Xbox %s PC %s rule %s %s' % (sid, k, o, xw.hex(), pw.hex(), want.hex(),
                                                                'ok' if st == 'ok' else ('WRONG' if st == 'fix' else st))


def scan(tree, names=None, pack=None, show_all=False, report=None):
    """per DRM the words a fix would change -> exit code (0 none, 1 words / stop / layout, 2 no source)"""
    tot, out = collections.Counter(), []
    for rel, path in tree_files(tree, names):
        if skipped(rel): continue
        PD = DW.read(open(path, 'rb').read(), 'le')
        if not has_uidebug(PD): continue
        tot['candidates'] += 1
        XD, label = pick_source(rel, PD, pack)
        if XD is None: print('%s: no Xbox original with uidebugtext members' % rel); continue
        info = plan(XD, PD)
        todo, stop = todo_rows(info), stop_rows(info)
        tot['files'] += 1; tot['members'] += info['members']; tot['leaves'] += len(info['rows'])
        tot['words'] += len(todo); tot['stop'] += len(stop); tot['layout'] += len(info['layout'])
        tot['path'] += len(path_rows(info))
        tot['files to fix'] += 1 if todo or stop or info['layout'] else 0
        ids_ = sorted({r[1] for r in todo})
        print('%-45s (%s) %d members, %d leaves, %d to fix, %d stop, %d layout, %d path (kept)%s' % (
            rel, label, info['members'], len(info['rows']), len(todo), len(stop), len(info['layout']),
            len(path_rows(info)), (' - scripts ' + ', '.join(map(str, ids_))) if ids_ else ''), flush=True)
        for u in info['layout']: print('   LAYOUT %s' % u)
        for x in (info['rows'] if show_all else [x for x in info['rows'] if x[6] != 'ok']): print('   ' + row_text(x))
        out.append(dict(rel=rel, pack=label, members=info['members'], words=len(todo), stop=len(stop),
                        layout=info['layout'], rows=[row_text(x) for x in info['rows'] if x[6] != 'ok']))
    print('scan: %d DRMs with uidebugtext members and an Xbox original, %d members, %d leaves, %d words to fix in %d '
          'DRMs, %d UNEXPECTED, %d layout, %d u16 array words kept' % (tot['files'], tot['members'], tot['leaves'],
                                                                     tot['words'], tot['files to fix'], tot['stop'],
                                                                     tot['layout'], tot['path']))
    if report: json.dump(dict(totals=dict(tot), files=out), open(report, 'w', encoding='utf-8'), indent=1)
    if tot['candidates'] and not tot['files']:
        print('scan: no DRM with uidebugtext members found its Xbox original - check the pack paths in '
              'tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if tot['words'] or tot['stop'] or tot['layout'] else 0


def fix_tree(tree, out_dir, names=None, pack=None):
    """write every DRM of TREE the rule changes to OUT_DIR/<rel> (each write proven), then re-scan the written files:
    exit 0 = every written file plans 0 words, 1 = a re-scan found words or a file was refused"""
    written, refused, words = [], 0, 0
    for rel, path in tree_files(tree, names):
        if skipped(rel): continue
        raw = open(path, 'rb').read()
        PD = DW.read(raw, 'le')
        if not has_uidebug(PD): continue
        XD, label = pick_source(rel, PD, pack)
        if XD is None: continue
        try:
            new, ch, info = fix_drm(XD, raw)
        except (ValueError, AssertionError) as ex:
            print('%s: refused (%s) - not written' % (rel, ex)); refused += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst, XD))
        words += len(ch)
        for k, q, a, b, sid in ch: print('   script %d sec %d +%#07x %s -> %s' % (sid, k, q, a.hex(), b.hex()))
        print('%-45s (%s) %d words, md5 %s (before %s)' % (rel, label, len(ch), hashlib.md5(new).hexdigest(),
                                                          hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst, XD in written:
        info = plan(XD, DW.read(open(dst, 'rb').read(), 'le'))
        n = len(todo_rows(info)) + len(stop_rows(info)) + len(info['layout'])
        if n: print('RE-SCAN %s: %d word(s) left' % (rel, n))
        left += n
    print('fix: %d file(s) written to %s, %d words, re-scan %d word(s) left, refused %d' % (
        len(written), out_dir, words, left, refused))
    return 1 if left or refused else 0


# ------------------------------------------------------------------------------------------------ base pairs
def convert_ab(xd, rel, T, W, rule):
    """script_learn.convert with the rule on / off (TRUDLC_SCRIPT_UIDEBUG); the variable is restored afterwards"""
    old = os.environ.get('TRUDLC_SCRIPT_UIDEBUG')
    os.environ['TRUDLC_SCRIPT_UIDEBUG'] = 'on' if rule else 'off'
    try:
        return SL.convert(xd, rel, ids(), T, W=W)[0]
    finally:
        if old is None: os.environ.pop('TRUDLC_SCRIPT_UIDEBUG', None)
        else: os.environ['TRUDLC_SCRIPT_UIDEBUG'] = old


def wrong_words(d, pd):
    return sum(1 for w in range(0, min(len(d), len(pd)) // 4 * 4, 4) if d[w:w + 4] != pd[w:w + 4])


def uidebug_entries(xd, W):
    """(member / argument / local entries with the uidebugtext userType, of them without an init block)"""
    n = no_init = 0
    for nm, t, cnt, sz in W.arrays:
        if nm not in ('members', 'args', 'locals') or sz != 20: continue
        for k in range(cnt):
            a = t + 20 * k
            if a + 20 > len(xd) or struct.unpack_from('>H', xd, a + 4)[0] != SL.UIDEBUG_UT: continue
            n += 1
            no_init += W.it.get(a + 16) is None
    return n, no_init


def base(show_all=False, t=8):
    """the rule on the base pairs -> exit code (0 no pair worse, 1 a pair worse); writes nothing"""
    T, pairs = SL.table(), SL.load_pairs(t)
    st = collections.Counter()
    for r in pairs:
        rel = R.parse(r['xr'], 'be')
        W = SC.walk(r['xd'], rel)
        n, no_init = uidebug_entries(r['xd'], W)
        st['entries'] += n
        st['no init'] += no_init
        u = SL.uidebug_words(r['xd'], W)
        if not u: continue
        a = wrong_words(convert_ab(r['xd'], rel, T, W, False), r['pd'])
        b = wrong_words(convert_ab(r['xd'], rel, T, W, True), r['pd'])
        st['pairs'] += 1; st['words'] += len(u); st['wrong off'] += a; st['wrong on'] += b
        st['better' if b < a else 'worse' if b > a else 'same'] += 1
        if show_all or b > a:
            print('  %-40s xid %-6s uidebugtext words %4d, wrong words off %4d on %4d%s' % (
                r.get('name', '?'), r.get('xid', '?'), len(u), a, b, '  WORSE' if b > a else ''))
    print('base: %d type-%d pairs, %d entries with the uidebugtext userType (%d without an init block), %d pairs with '
          'uidebugtext init words (%d words); wrong words off %d -> on %d; pairs better %d, same %d, worse %d' % (
              len(pairs), t, st['entries'], st['no init'], st['pairs'], st['words'], st['wrong off'], st['wrong on'],
              st['better'], st['same'], st['worse']))
    return 1 if st['worse'] else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rep, pack = opt(a, '--report'), opt(a, '--pack')
    names = opt(a, '--names')
    names = set(names.split(',')) if names else None
    show_all = '--all' in a
    if show_all: a.remove('--all')
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], names, pack, show_all, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], names, pack)
        if len(a) == 1 and a[0] == 'base': return base(show_all)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
