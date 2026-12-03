"""Chunkdoll owner id: the object id at chunkdoll object data D+0x08 of converted DLC DRMs, checked against the Xbox
original by the object id remap. `proof` re-checks the rule on every base-game chunkdoll at run time (pinned counts);
`fix` changes only this word and proves every write (decoded DRM differs only in the planned bytes, file / section
headers and relocations identical, re-plan 0).

Chunkdoll data (the pieces a thrall breaks into; its piece records: tools/chunkdoll_record_fix.py):
  object DTP +0xc8 -> D (internal pointer); D+0x00 {u16 1, u16 0x3b}, D+0x04 u16 0xb00b, D+0x08 {u16 object id, u16 0},
  D+0x18 piece count, D+0x1c -> piece records.
  D+0x08 is the object id of the creature the chunkdoll belongs to. Base game, Xbox and PC: viking_thrall_chunkdoll ->
  viking_thrall (Xbox 361, PC 603), yeti_thrall_chunkdoll -> yeti_thrall (363, 705), panther_thrall_chunkdoll ->
  panther_thrall (690, 516); the PC holds the renumbered id, the high u16 is 0, the word is not relocated. No reader of
  D+0x08 is known (the chunkdoll create reads D+0x18 / D+0x1c); the base game sets it on both platforms.

Rule owner: D+0x08 = {u16 object id, u16 0}; the PC id is objlists.build_remap(PC base list, Xbox TU list) of the Xbox
id - base ids by name, DLC ids (>= 822) kept. The same remap as rule ownerid of tools/thrall_extension_fix.py, whose
judge_owner, object lists, pack search, tree overlay and section pairing are used here. A PC word of this form with
another id is set (ID); a PC word of another form is UNEXPECTED (never written, the scan fails); an Xbox word that is no
{u16 object id, 0} is not judged. Pointers / relocated words are never written.

Inputs (all read with the repository's own loaders; no cache):
  base pairs   tools/locals.py SRC ('tu' / 'xbase2' / 'xbase' against 'pcpatch' / 'pcbig') through
               chunkdoll_record_fix.load_named; the base chunkdolls are the objects of the Xbox TU list whose name
               holds 'chunkdoll' and whose id is a base id
  object lists `\\tr8\\<platform>\\objectlist.txt` of SRC 'tu' and 'pcbig' (thrall_extension_fix.object_lists)
  DLC packs    tools/convert_dlc.py (R, PACKS): every pack that holds the name, the copy that pairs best is used

Modes (from the repository root; read-only except `fix`):
  python -I tools/chunkdoll_owner_fix.py proof [--report R.json]
        base proof (pinned counts); exit 1 on any difference or when an input is not readable
  python -I tools/chunkdoll_owner_fix.py scan TREE[,TREE2] [--names a.drm,b.drm] [--pack P] [--all] [--report R.json]
        per DRM the words a fix would change (nothing written); exit 1 when a word is to fix or UNEXPECTED / a section
        does not pair, 2 when no chunkdoll DRM found its Xbox original or the base proof failed
  python -I tools/chunkdoll_owner_fix.py fix TREE OUT_DIR [--names a.drm,b.drm] [--pack P]
        changed files go to OUT_DIR/<relative path> (each write proven), then the written files are re-scanned;
        exit 1 when a re-scan still finds words or a file was refused
Library: fix_drm(XD, raw) -> (new raw or None, changes, info); proven() -> (ok, lines) once per process.
"""
import sys, os, struct, collections, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW
import thrall_extension_fix as TE

CHUNK_TYPE, MAGIC = 0x3b, 0xb00b
D_LEN = 0x20                                 # D+0x00 .. +0x1f must fit into the section
OWNER, OWNER_KEY = 0x08, 'D+08'

PROOF_EXPECT = {
    # object lists: Xbox TU 1 045 ids (821 base + 224 DLC), PC base 821 (= thrall_extension_fix rule ownerid)
    'xbox_ids': 1045, 'pc_base_ids': 821, 'by_name': 821, 'kept': 224,
    # base chunkdolls of the TU list: viking / yeti / panther thrall; each pair D+0x08 = remap(Xbox), all renumbered
    'base_chunkdolls': 3, 'pairs': 3, 'fields': 3, 'ok': 3, 'renumbered': 3, 'contradicting': 0,
    'missing': 0, 'unpaired': 0, 'layout': 0, 'relocated': 0,
}


def chunk_root(S):
    """offset of the chunkdoll data D when the section holds it (DTP +0xc8 -> D, D+2 0x3b, D+4 0xb00b), else None"""
    if S is None: return None
    b = S.root()
    if b is None or b + D_LEN > len(S.data): return None
    if struct.unpack_from(S.E + 'H', S.data, b + 2)[0] != CHUNK_TYPE: return None
    return b if struct.unpack_from(S.E + 'H', S.data, b + 4)[0] == MAGIC else None


def has_chunk(PD):
    return any(chunk_root(s) is not None for s in TE.secs_of(PD, 'le'))


# ------------------------------------------------------------------------------------------------ plan / fix
def plan(XD, PD):
    """-> dict(rows=[(PC section index, section id, offset, key, Xbox word, PC word, wanted, status, note)],
    roots=[...], unpaired=[...], layout=[...])"""
    res = dict(rows=[], roots=[], unpaired=[], layout=[])
    prs, un = TE.pair_sections(XD, PD, chunk_root)
    res['unpaired'] += ['chunkdoll DTP %d' % i for i in un]
    for x, p, k in prs:
        b = chunk_root(x)
        if chunk_root(p) != b: res['layout'].append('DTP %d: PC root %s' % (x.id, chunk_root(p))); continue
        res['roots'].append(dict(id=x.id, pid=p.id, si=k, root=b))
        o = b + OWNER
        if o in x.slots or o in p.slots:
            res['layout'].append('DTP %d +0x%x: owner word relocated' % (x.id, o)); continue
        xw, pw = x.data[o:o + 4], p.data[o:o + 4]
        st, want, note = TE.judge_owner(xw, pw)
        res['rows'].append((k, p.id, o, OWNER_KEY, xw, pw, want, st, note))
    return res


STOP = ('UNEXPECTED',)                       # never written; the scan fails, fix refuses the file


def todo_rows(info):
    return [r for r in info['rows'] if r[7] == 'ID']


def stop_rows(info):
    return [r for r in info['rows'] if r[7] in STOP]


def fix_drm(XD, raw):
    """-> (new raw or None, changes [(section index, offset, old, new, section id, key)], plan info); raises ValueError
    on an UNEXPECTED word or a layout fault, AssertionError when the write cannot be proven"""
    PD = DW.read(raw, 'le')
    info = plan(XD, PD)
    bad = stop_rows(info)
    if bad or info['layout']:
        raise ValueError('%d UNEXPECTED word(s) %s, layout %s' % (len(bad), ', '.join(
            'DTP %d +%#x Xbox %s PC %s' % (r[1], r[2], r[4].hex(), r[5].hex()) for r in bad[:10]), info['layout'][:5]))
    todo = todo_rows(info)
    if not todo: return None, [], info
    secs, changes = {}, []
    for k, sid, o, key, xw, pw, want, st, note in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert bytes(b[o:o + 4]) == pw
        b[o:o + 4] = want
        changes.append((k, o, pw, want, sid, key))
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    new = PD.write('le')
    if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    verify(raw, new, changes, XD)
    return new, changes, info


def verify(raw, new, changes, XD):
    """assert: decoded files differ only in the planned bytes, section headers / relocation blobs / names identical,
    re-plan finds 0 words -> number of differing bytes"""
    A, B = DW.read(raw, 'le'), DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    planned = {(k, q + j) for k, q, a, b, *_ in changes for j in range(4) if a[j] != b[j]}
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


# ------------------------------------------------------------------------------------------------ proof
def proof_owner(log):
    """object lists + every base chunkdoll pair: PC D+0x08 = remap(Xbox D+0x08)"""
    import chunkdoll_record_fix as CR
    xl, pl, remap = TE.object_lists()
    pmax = max(pl)
    names = sorted((i, n) for i, n in xl.items() if i <= pmax and 'chunkdoll' in n)
    c = collections.Counter()
    for i, n in names:
        XD, xs = CR.load_named(n, ('tu', 'xbase2', 'xbase'), 'be')
        PD, ps = CR.load_named(n, ('pcpatch', 'pcbig'), 'le')
        if XD is None or PD is None:
            log('  %s: Xbox %s PC %s - missing' % (n, xs, ps)); c['missing'] += 1; continue
        c['pairs'] += 1
        info = plan(XD, PD)
        c['unpaired'] += len(info['unpaired'])
        for u in info['unpaired'] + info['layout']: log('  %s: %s' % (n, u))
        c['relocated'] += sum(1 for u in info['layout'] if 'relocated' in u)
        c['layout'] += sum(1 for u in info['layout'] if 'relocated' not in u)
        for k, sid, o, key, xw, pw, want, st, note in info['rows']:
            c['fields'] += 1
            c['ok' if st == 'ok' else 'contradicting'] += 1
            c['renumbered'] += xw[:2] != pw[1::-1]
            log('  %s (Xbox %s, PC %s) PC DTP %d +0x%x: Xbox %s PC %s %s [%s]' % (n, xs, ps, sid, o, xw.hex(), pw.hex(), st, note))
    if not c['pairs']: raise OSError('no base chunkdoll pair readable - check the archive paths in tools/locals.py (SRC)')
    by_name = sum(1 for x in remap if x <= pmax)
    kept = sum(1 for x, p in remap.items() if x > pmax and x == p)
    log('  Xbox TU list %d ids, PC base list %d ids; remap: %d base ids by name, %d DLC ids kept' % (len(xl), len(pl), by_name, kept))
    got = dict(xbox_ids=len(xl), pc_base_ids=len(pl), by_name=by_name, kept=kept, base_chunkdolls=len(names))
    got.update({k: c[k] for k in ('pairs', 'fields', 'ok', 'renumbered', 'contradicting', 'missing', 'unpaired', 'layout',
                                  'relocated')})
    return got


_PROVEN = None


def proven(log=None):
    """(ok, lines) of the base proof, computed once per process"""
    global _PROVEN
    if _PROVEN is None:
        lines = []

        def say(s):
            lines.append(s)
            if log: log(s)
        try:
            got = proof_owner(say)
        except OSError as ex:
            say('rule owner: input not readable (%s)' % ex); _PROVEN = (False, lines, None); return _PROVEN[:2]
        ok = got == PROOF_EXPECT
        say('rule owner: %s  %s%s' % ('PROVEN' if ok else 'FAILED', got, '' if ok else ' (expected %s)' % PROOF_EXPECT))
        _PROVEN = (ok, lines, got)
    return _PROVEN[:2]


def proof(report=None):
    ok, lines = proven(lambda s: print(s, flush=True))
    print('proof: %s' % ('PROVEN' if ok else 'FAILED'))
    if report: json.dump(dict(result='PROVEN' if ok else 'FAILED', counts=_PROVEN[2], lines=lines),
                         open(report, 'w', encoding='utf-8'), indent=1)
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ CLI
def pick_source(rel, PD, pack):
    """(Xbox Drm, pack) whose chunkdoll sections pair best with the PC file, or (None, None)"""
    best = None
    for XD, label in TE.xbox_sources(rel, pack):
        info = plan(XD, PD)
        score = (len(info['roots']), -len(info['unpaired']) - len(info['layout']), -len(todo_rows(info)))
        if best is None or score > best[0]: best = (score, XD, label)
    return (best[1], best[2]) if best else (None, None)


def require_proof():
    ok, lines = proven()
    if ok: return True
    for l in lines[-3:]: print(l)
    print('base proof failed - nothing checked (run `proof`)')
    return False


def scan(tree, names=None, pack=None, show_all=False, report=None):
    """per DRM the words a fix would change -> exit code (0 none, 1 words / stop rows / layout, 2 no source / no proof)"""
    if not require_proof(): return 2
    tot, out = collections.Counter(), []
    files = found = 0
    for rel, path in TE.tree_files(tree, names):
        PD = DW.read(open(path, 'rb').read(), 'le')
        if not has_chunk(PD): continue
        files += 1
        XD, label = pick_source(rel, PD, pack)
        if XD is None: print('%s: no Xbox original' % rel); continue
        found += 1
        info = plan(XD, PD)
        todo, stop = todo_rows(info), stop_rows(info)
        kept = [x for x in info['rows'] if x[7] == 'UNJUDGED']
        tot['words'] += len(todo); tot['stop'] += len(stop); tot['kept'] += len(kept)
        tot['layout'] += len(info['layout']) + len(info['unpaired']); tot['files'] += 1 if todo or stop else 0
        print('%-45s (%s) %s, %d to fix, %d stop, %d kept' % (
            rel, label, ['DTP %d D +0x%x' % (e['id'], e['root']) for e in info['roots']], len(todo), len(stop), len(kept)), flush=True)
        for u in info['unpaired']: print('   UNPAIRED %s' % u)
        for u in info['layout']: print('   LAYOUT %s' % u)
        for x in (info['rows'] if show_all else [x for x in info['rows'] if x[7] != 'ok']): print('   ' + TE.row_text(x))
        out.append(dict(rel=rel, pack=label, words=len(todo), stop=len(stop), kept=len(kept),
                        layout=info['layout'] + info['unpaired'], rows=[TE.row_text(x) for x in info['rows']]))
    bad = tot['words'] + tot['stop'] + tot['layout']
    print('scan: %d DRMs with chunkdoll data, %d with an Xbox original, %d words to fix in %d DRMs, %d stop / layout, %d kept' % (
        files, found, tot['words'], tot['files'], tot['stop'] + tot['layout'], tot['kept']))
    if report: json.dump(dict(totals=dict(tot), files=out), open(report, 'w', encoding='utf-8'), indent=1)
    if files and not found:
        print('scan: no DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if bad else 0


def fix_tree(tree, out_dir, names=None, pack=None):
    """write every DRM of TREE that the rule changes to OUT_DIR/<rel> (each write proven), then re-scan the written
    files: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a file was refused"""
    if not require_proof(): return 2
    written, refused, nwords = [], 0, 0
    for rel, path in TE.tree_files(tree, names):
        raw = open(path, 'rb').read()
        PD = DW.read(raw, 'le')
        if not has_chunk(PD): continue
        XD, label = pick_source(rel, PD, pack)
        if XD is None: print('%s: no Xbox original' % rel); continue
        try:
            new, ch, info = fix_drm(XD, raw)
        except (ValueError, AssertionError) as ex:
            print('%s: refused (%s) - not written' % (rel, ex)); refused += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst, XD)); nwords += len(ch)
        for k, q, a, b, sid, key in ch: print('   DTP %d %s sec %d +%#07x %s -> %s' % (sid, key, k, q, a.hex(), b.hex()))
        print('%-45s (%s) %d word(s), md5 %s (before %s)' % (rel, label, len(ch), hashlib.md5(new).hexdigest(),
                                                           hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst, XD in written:
        info = plan(XD, DW.read(open(dst, 'rb').read(), 'le'))
        n = len(todo_rows(info)) + len(stop_rows(info))
        if n: print('RE-SCAN %s: %d word(s) left' % (rel, n))
        left += n
    print('fix: %d file(s) written to %s, %d word(s), re-scan %d word(s) left, refused %d' % (
        len(written), out_dir, nwords, left, refused))
    return 1 if left or refused else 0


def main(argv):
    a = list(argv)
    rep, pack, names = TE.opt(a, '--report'), TE.opt(a, '--pack'), TE.opt(a, '--names')
    names = set(names.split(',')) if names else None
    show_all = '--all' in a
    if show_all: a.remove('--all')
    if a == ['proof']:
        try:
            return proof(rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], names, pack, show_all, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], names, pack)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
