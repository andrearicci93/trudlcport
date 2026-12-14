r"""The two tables tools/mesh_convert.py reads, built on the player's PC (issue #106 step 3).

  <out>/pc_vdecl_hash.pkl  {((semantic, offset, pc type), ...): 8-byte hash}
        the hash in the header of every PC vertex format, keyed by its element list
  <out>/dec3n_lut.pkl      [1024] Xbox DEC3N 10-bit component -> PC UBYTE4N byte
Without them mesh_convert falls back to a synthetic md5 hash per vertex format and the formula trunc(127.5 + s / 4) for
DEC3N, so a converted Mesh section differs from the kit in the vertex format hashes and in the normal / tangent bytes.

build (the player; needs only the PC game): the vertex formats come from every Mesh section of the PC bigfile.000 (no
file list, no Xbox files: 7339 records, 1056 DRMs, 1527 Mesh sections, 18 formats, 0 conflicting hashes); the DEC3N
table comes from docs/data/mesh_tables.json (learned once from the base pairs, below). Gate: the md5 of both tables
equals the one recorded there (exit 1, nothing written, otherwise - e.g. another game version).

learn (developers; needs the Xbox base game too): both tables from the base pairs = the names pc-w\<name>.drm of the PC
file list that exist in the PC bigfile.000 and as xenon-w\<name>.drm in the Xbox layer1.000 / layer2.000 (the list of
tools/generic_cache.py names(); PC side = the bigfile record, Xbox side = the first layer that has it, as tools/pairs.py):
  vertex formats  every format of the PC Mesh sections that pair with an Xbox Mesh section (first hash wins; a key seen
                  with another hash counts as a conflict) - the same 18 formats and hashes as the PC-only scan
  DEC3N table     majority vote: Mesh sections paired by position in the same DRM, batches with the same vertex count,
                  Xbox element type 0x11 against PC type 5 at the same offset (components x>>20, x>>10, x -> PC bytes 0,
                  1, 2); every Xbox Mesh id votes once (its first pair in name order); a value no pair shows keeps the
                  formula. Recorded: 1054 pairs, 1501 Mesh pairs, 1087 Xbox Mesh ids, 11 650 581 components, 95.92 % on
                  the majority byte, 0 ties, 1 value unseen, 127 values differ from the formula
Everything is read only.

Usage (from the repository root; default paths from tools/settings.py):
  python -I tools/mesh_tables_build.py [build] [--out DIR] [--game DIR] [--jobs N] [--knowledge JSON] [--report JSON]
        build both tables and write them to DIR (default work/render, where mesh_convert reads them)
  python -I tools/mesh_tables_build.py [build] --check [same options]
        build in memory and compare with the two files in DIR; exit 1 when one is missing or differs (nothing written)
  python -I tools/mesh_tables_build.py learn [--write] [--game DIR] [--xbox-game DIR] [--names FILE] [--pairs PKL]
                                             [--jobs N] [--knowledge JSON] [--report JSON]
        learn both tables from the base pairs and compare them with the knowledge file (exit 1 when it differs);
        --write records them. --pairs: read an existing work/render/pairs_render.pkl (tools/rend_extract.py pairs)
        instead of the archives
  python -I tools/mesh_tables_build.py --selftest
        pairing, first-pair rule, majority, ties, fallback, conflicts, knowledge file, gate, --check and mesh_convert's
        loaders on synthetic sections (no game data)
  --game: the PC game folder (bigfile.000), default the setting game_dir; --xbox-game: the Xbox game files (layer1.000,
  layer2.000), default the setting xbox_game_dir; --names: the PC file list 'Tomb Raider Underworld (PC).txt'
  (default: names.L, else ref/yura-release/FileLists/ in the repository); --jobs: worker processes (default 8);
  --knowledge: default docs/data/mesh_tables.json; --report: write the counts as JSON
"""
import collections
import hashlib
import json
import os
import pickle
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..'))
DEFAULT_OUT = os.path.join(REPO, 'work', 'render')     # = mesh_convert.W
DECL_NAME = 'pc_vdecl_hash.pkl'
LUT_NAME = 'dec3n_lut.pkl'
PC_LIST = 'Tomb Raider Underworld (PC).txt'
XBOX_LAYERS = ('layer1.000', 'layer2.000')
XBOX_DEC3N, PC_UBYTE4N = 0x11, 5
KNOW = os.path.join(REPO, 'docs', 'data', 'mesh_tables.json')
KNOW_COMMENT = ('Mesh tables of tools/mesh_convert.py (tools/mesh_tables_build.py): dec3n_lut = Xbox DEC3N 10-bit '
                'value (row r, column c = value 32 r + c) -> PC UBYTE4N byte, learned from the base pairs (learn); '
                'the vertex declaration hashes are not recorded - build reads them from the PC game and checks them '
                'against pc_vdecl_hash_md5')


def fallback(v):
    """mesh_convert's formula for a 10-bit two's complement value"""
    return max(0, min(255, int(127.5 + ((v - 1024 if v >= 512 else v) / 4.0))))


# ------------------------------------------------------------------------------------------------ one DRM pair
def decl_key(vf):
    return tuple((s, eo, t) for s, eo, t, _ in vf['elems'])


def batch_votes(xb, pb, votes):
    """DEC3N votes of one batch pair into votes {value: Counter(byte)}; -> number of elements compared"""
    xs, ps = xb['vf']['stride'], pb['vf']['stride']
    pc_types = {eo: t for s, eo, t, _ in pb['vf']['elems']}
    xd, pd = xb['vdata'], pb['vdata']
    elements = 0
    for s, eo, t, _ in xb['vf']['elems']:
        if t != XBOX_DEC3N or pc_types.get(eo) != PC_UBYTE4N: continue
        elements += 1
        for v in range(xb['numVerts']):
            x = struct.unpack_from('>I', xd, v * xs + eo)[0]
            q = pd[v * ps + eo:v * ps + eo + 3]
            for c, byte in zip(((x >> 20) & 0x3ff, (x >> 10) & 0x3ff, x & 0x3ff), q):
                votes.setdefault(c, collections.Counter())[byte] += 1
    return elements


def mesh_votes(Mx, Mp):
    """-> (votes {value: Counter(byte)}, elements, batches skipped) of one Mesh pair with the same batch count"""
    votes = {}; elements = skipped = 0
    for xb, pb in zip(Mx['batches'], Mp['batches']):
        if not xb['vf'] or not pb['vf'] or xb['numVerts'] != pb['numVerts']:
            skipped += 1; continue
        elements += batch_votes(xb, pb, votes)
    return votes, elements, skipped


def pair_items(X, P, parse):
    """Mesh pairs of one DRM pair (section lists zipped by position) -> [dict(status, xid, decl, votes, ...)]
    status: parse_error / empty (no vote, no vertex format) / batching_differs (vertex formats only) / ok"""
    out = []
    for a, b in zip(X, P):
        if a['type'] != 12 or b['type'] != 12 or a['data'][0x10:0x14] != b'hseM': continue
        try:
            Mp = parse(b['data'], 'le', b['reloc']); Mx = parse(a['data'], 'be', a['reloc'])
        except Exception:
            out.append(dict(status='parse_error', xid=a['id'])); continue
        if Mp['empty'] or Mx['empty']:
            out.append(dict(status='empty', xid=a['id'])); continue
        decl = [(decl_key(pb['vf']), pb['vf']['hash']) for pb in Mp['batches'] if pb['vf']]
        if len(Mx['batches']) != len(Mp['batches']):
            out.append(dict(status='batching_differs', xid=a['id'], decl=decl)); continue
        votes, elements, skipped = mesh_votes(Mx, Mp)
        out.append(dict(status='ok', xid=a['id'], decl=decl, votes=votes, elements=elements, skipped=skipped))
    return out


# ------------------------------------------------------------------------------------------------ merge
def merge(results):
    """results: [(name, items or None)] in name order -> (decl, lut, stats). Order matters: first hash per key, first
    pair per Xbox id, and the first byte seen wins a tie (as one pass over the pairs in name order)"""
    decl = {}; conflicts = set(); seen = set(); votes = [collections.Counter() for _ in range(1024)]
    st = collections.Counter()
    for name, items in results:
        if items is None: st['pair_failed'] += 1; continue
        st['pairs'] += 1
        for it in items:
            st['mesh_pairs'] += 1; st[it['status']] += 1
            if it['status'] in ('parse_error', 'empty'): continue
            first = it['xid'] not in seen; seen.add(it['xid'])
            for k, h in it['decl']:
                if k in decl and decl[k] != h: conflicts.add(k)
                decl.setdefault(k, h)
            if it['status'] != 'ok': continue
            st['batches_skipped'] += it['skipped']
            if not first: st['ok_not_first_pair'] += 1; continue
            st['dec3n_elements'] += it['elements']
            for v, c in it['votes'].items(): votes[v].update(c)
    lut, info = majority(votes)
    st.update(info); st['vertex_formats'] = len(decl); st['decl_conflicts'] = len(conflicts)
    st['xbox_mesh_ids'] = len(seen)
    return decl, lut, dict(st)


def majority(votes):
    lut = []; info = collections.Counter()
    for v in range(1024):
        if not votes[v]:
            lut.append(fallback(v)); info['values_unseen'] += 1; continue
        top = votes[v].most_common(2)
        lut.append(top[0][0])
        info['components'] += sum(votes[v].values()); info['components_majority'] += top[0][1]
        info['values_tied'] += len(top) == 2 and top[0][1] == top[1][1]
    info['values_not_formula'] = sum(1 for v in range(1024) if lut[v] != fallback(v))
    return lut, info


# ------------------------------------------------------------------------------------------------ sources
class Sources:
    """PC bigfile.000 + Xbox layer1/2.000, indexed by name hash (first record of a hash, as Archive.find()[0])"""

    def __init__(self, game_dir, xbox_dir):
        from archive import Archive
        self.pc = Archive(os.path.join(game_dir, 'bigfile.000'), 'le')
        self.xl = [Archive(os.path.join(xbox_dir, n), 'be') for n in XBOX_LAYERS]
        self.pc_first = first_records(self.pc)
        self.x_first = [first_records(a) for a in self.xl]

    def pc_sections(self, name):
        from names import crc
        r = self.pc_first.get(crc('pc-w\\' + name))
        return decode(self.pc, r, 'le') if r else None

    def xbox_sections(self, name):
        from names import crc
        h = crc('xenon-w\\' + name)
        for a, idx in zip(self.xl, self.x_first):
            if h in idx: return decode(a, idx[h], 'be')
        return None

    def names(self, list_path):
        """sorted base pair names (generic_cache.names())"""
        from names import load, crc
        xh = {h for idx in self.x_first for h in idx}
        out = []
        for h, n in load(list_path).items():
            if h not in self.pc_first or not n.lower().startswith('pc-w\\') or not n.lower().endswith('.drm'): continue
            if crc('xenon-w\\' + n[5:]) in xh: out.append(n[5:])
        return sorted(out)


def first_records(archive):
    out = {}
    for r in archive.idx: out.setdefault(r['hash'], r)
    return out


def decode(archive, r, endian):
    return decode_raw(archive.read(r), endian)


_W = {}


def _init(game_dir, xbox_dir):
    _W['src'] = Sources(game_dir, xbox_dir)


def _work(name):
    import mesh_convert as MC
    src = _W['src']
    try:
        X, P = src.xbox_sections(name), src.pc_sections(name)
    except Exception:
        return name, None
    if X is None or P is None: return name, None
    return name, pair_items(X, P, MC.parse)


def from_archives(game_dir, xbox_dir, list_path, jobs):
    from multiprocessing import Pool
    names = Sources(game_dir, xbox_dir).names(list_path)
    if not names: raise SystemExit('no base pairs: check --names (%s), --game and --xbox-game' % list_path)
    with Pool(jobs, initializer=_init, initargs=(game_dir, xbox_dir)) as pool:
        return pool.map(_work, names, chunksize=4)


def from_pairs_pickle(path):
    """(name, Xbox sections, PC sections) of tools/rend_extract.py pairs"""
    import mesh_convert as MC
    out = []
    for nm, X, P in pickle.load(open(path, 'rb')):
        ok = X is not None and isinstance(P, list)
        out.append((nm, pair_items(X, P, MC.parse) if ok else None))
    return out


def list_default():
    import names
    for folder in (names.L, os.path.join(REPO, 'ref', 'yura-release', 'FileLists')):
        p = os.path.join(folder, PC_LIST)
        if os.path.isfile(p): return p
    raise SystemExit('PC file list %r not found (names.L or ref/yura-release/FileLists/): give --names FILE' % PC_LIST)


# ------------------------------------------------------------------------------------------------ PC only (player)
def _scan_init(game_dir):
    from archive import Archive
    _W['pc'] = Archive(os.path.join(game_dir, 'bigfile.000'), 'le')


def _scan(k):
    """vertex formats of the Mesh sections of bigfile record k -> (k, [(key, hash)] or None = no DRM, Mesh sections,
    parse errors)"""
    import mesh_convert as MC
    a = _W['pc']
    try:
        raw = a.read(a.idx[k])
        if raw[:4] != b'CDRM': return k, None, 0, 0
        secs = decode_raw(raw, 'le')
    except Exception:
        return k, None, 0, 1
    out = []; meshes = errors = 0
    for s in secs:
        if s['type'] != 12 or s['data'][0x10:0x14] != b'Mesh': continue
        meshes += 1
        try:
            M = MC.parse(s['data'], 'le', s['reloc'])
        except Exception:
            errors += 1; continue
        if M['empty']: continue
        out.extend((decl_key(b['vf']), b['vf']['hash']) for b in M['batches'] if b['vf'])
    return k, out, meshes, errors


def decode_raw(raw, endian):
    from drm import cdrm_decode, sections_with_data
    return sections_with_data(cdrm_decode(raw, endian), endian)[1]


def pc_formats(game_dir, jobs):
    """{key: hash} of every vertex format of every Mesh section in the PC bigfile.000 (records in index order, first hash
    wins), stats"""
    from archive import Archive
    from multiprocessing import Pool
    n = len(Archive(os.path.join(game_dir, 'bigfile.000'), 'le').idx)
    with Pool(jobs, initializer=_scan_init, initargs=(game_dir,)) as pool:
        res = pool.map(_scan, range(n), chunksize=64)
    decl = {}; conflicts = set(); st = collections.Counter(records=n)
    for k, items, meshes, errors in res:
        st['drm_records'] += items is not None; st['mesh_sections'] += meshes; st['parse_errors'] += errors
        for key, h in items or []:
            if key in decl and decl[key] != h: conflicts.add(key)
            decl.setdefault(key, h)
    st['vertex_formats'] = len(decl); st['decl_conflicts'] = len(conflicts)
    return decl, dict(st)


# ------------------------------------------------------------------------------------------------ files
def dumps(obj):
    return pickle.dumps(obj, protocol=pickle.DEFAULT_PROTOCOL)


def md5(b):
    return hashlib.md5(b).hexdigest()


def write_tables(out_dir, decl, lut):
    os.makedirs(out_dir, exist_ok=True)
    files = {}
    for name, obj in ((DECL_NAME, decl), (LUT_NAME, lut)):
        b = dumps(obj)
        with open(os.path.join(out_dir, name), 'wb') as f: f.write(b)
        if pickle.load(open(os.path.join(out_dir, name), 'rb')) != obj: raise SystemExit('re-read differs: ' + name)
        files[name] = md5(b)
    return files


def compare(out_dir, decl, lut):
    """-> (ok, report) of the built tables against the files in out_dir"""
    rep = {}; ok = True
    for name, obj in ((DECL_NAME, decl), (LUT_NAME, lut)):
        p = os.path.join(out_dir, name)
        if not os.path.isfile(p):
            rep[name] = dict(state='missing'); ok = False; continue
        raw = open(p, 'rb').read(); old = pickle.loads(raw)
        r = dict(file_md5=md5(raw), built_md5=md5(dumps(obj)), state='equal' if old == obj else 'differs')
        r.update(decl_diff(old, obj) if name == DECL_NAME else lut_diff(old, obj))
        ok &= r['state'] == 'equal'; rep[name] = r
    return ok, rep


def decl_diff(old, new):
    if not isinstance(old, dict): return dict(file_type=type(old).__name__)
    return dict(entries_file=len(old), entries_built=len(new), only_file=len(set(old) - set(new)),
                only_built=len(set(new) - set(old)), hash_differs=sum(1 for k in set(old) & set(new) if old[k] != new[k]))


def lut_diff(old, new):
    if not isinstance(old, list) or len(old) != 1024: return dict(file_type=type(old).__name__)
    return dict(values_differ=sum(1 for a, b in zip(old, new) if a != b),
                first_differences=[[v, old[v], new[v]] for v in range(1024) if old[v] != new[v]][:20])


# ------------------------------------------------------------------------------------------------ selftest
def _fake_parse(d, endian, reloc):
    """synthetic model: the 'data' of a fake section carries the model itself (pickled after a 0x14-byte head)"""
    return pickle.loads(d[0x14:])['le' if endian == 'le' else 'be']


def _fake_vf(elems, stride, h=b''):
    return dict(elems=[(s, eo, t, 0) for s, eo, t in elems], stride=stride, hash=h)


def _fake_section(sid, xbox, pc, typ=12, magic=b'hseM'):
    return dict(type=typ, id=sid, reloc=b'', data=bytes(0x10) + magic + pickle.dumps(dict(be=xbox, le=pc)))


def _fake_pair(sid, xvals, pbytes, h=b'H' * 8, nverts=None):
    """one Mesh pair, one batch: Xbox DEC3N words built from xvals [(a, b, c)], PC bytes pbytes [(b0, b1, b2)]"""
    xd = b''.join(struct.pack('>I', (a << 20) | (b << 10) | c) for a, b, c in xvals)
    pd = b''.join(bytes(p) + b'\x7f' for p in pbytes)
    xb = dict(vf=_fake_vf([(0x1, 0, XBOX_DEC3N)], 4), numVerts=len(xvals), vdata=xd)
    pb = dict(vf=_fake_vf([(0x1, 0, PC_UBYTE4N)], 4, h), numVerts=nverts or len(pbytes), vdata=pd)
    return dict(empty=False, batches=[xb]), dict(empty=False, batches=[pb])


def selftest():
    fails = []

    def expect(cond, what):
        if not cond: fails.append(what)
    x1, p1 = _fake_pair(100, [(1, 2, 1023)], [(10, 20, 30)])
    x2, p2 = _fake_pair(100, [(1, 1, 1)], [(99, 99, 99)])                 # same Xbox id again: must not vote
    x3, p3 = _fake_pair(200, [(1, 5, 5), (1, 5, 5)], [(11, 50, 50), (11, 50, 50)], h=b'G' * 8)
    x4, p4 = _fake_pair(300, [(7, 7, 7)], [(1, 1, 1)], nverts=2)            # vertex count differs: no vote
    other = dict(type=12, id=1, reloc=b'', data=bytes(0x10) + b'Mesh')    # PC magic on the Xbox side: not a pair
    drm_a = ([_fake_section(100, x1, p1), other], [_fake_section(100, x1, p1), other])
    drm_b = ([_fake_section(100, x2, p2), _fake_section(200, x3, p3), _fake_section(300, x4, p4)],
             [_fake_section(100, x2, p2), _fake_section(200, x3, p3), _fake_section(300, x4, p4)])
    res = [('a.drm', pair_items(*drm_a, _fake_parse)), ('b.drm', pair_items(*drm_b, _fake_parse)), ('c.drm', None)]
    decl, lut, st = merge(res)
    expect(lut[1] == 11, 'majority: value 1 -> 11 (2 votes for 11 against 1 for 10), got %d' % lut[1])
    expect(lut[2] == 20 and lut[1023] == 30, 'first pair of id 100 votes')
    expect(lut[5] == 50, 'value 5 -> 50')
    expect(lut[7] == fallback(7) and lut[512] == fallback(512), 'unseen values keep the formula')
    expect(st['ok_not_first_pair'] == 1 and st['batches_skipped'] == 1, 'second pair of id 100 / vertex count: %s' % st)
    expect(st['pair_failed'] == 1 and st['mesh_pairs'] == 4, 'counts %s' % st)
    k = ((0x1, 0, PC_UBYTE4N),)
    expect(decl == {k: b'H' * 8}, 'first hash wins: %r' % decl)
    expect(st['decl_conflicts'] == 1, 'conflict counted (G after H)')
    tie = [collections.Counter() for _ in range(1024)]; tie[3].update([40, 41])
    expect(majority(tie)[0][3] == 40 and majority(tie)[1]['values_tied'] == 1, 'tie: first byte seen wins')
    with tempfile.TemporaryDirectory() as tmp:
        ok, rep = compare(tmp, decl, lut)
        expect(not ok and rep[DECL_NAME]['state'] == 'missing', 'check: missing files')
        write_tables(tmp, decl, lut)
        ok, rep = compare(tmp, decl, lut)
        expect(ok, 'check: equal after write %s' % rep)
        lut2 = list(lut); lut2[5] = 51
        ok, rep = compare(tmp, decl, lut2)
        expect(not ok and rep[LUT_NAME]['values_differ'] == 1, 'check: one value differs')
        expect(loaders_accept(tmp, k), 'mesh_convert reads the written files')
        kp = os.path.join(tmp, 'mesh_tables.json')
        write_knowledge(kp, knowledge_of(decl, lut, st))
        K = load_knowledge(kp)
        expect(K['dec3n_lut'] == lut and knowledge_diff(K, knowledge_of(decl, lut, st)) == 'equal', 'knowledge round trip')
        expect(all(v == 'ok' for v in gate(decl, lut, K).values()), 'gate passes on the recorded tables')
        expect(gate({k: b'X' * 8}, lut, K)['pc_vdecl_hash_md5'] != 'ok', 'gate: another vertex hash fails')
        expect(gate(decl, lut2, K)['dec3n_lut_md5'] != 'ok', 'gate: another DEC3N table fails')
        expect(knowledge_diff(K, knowledge_of(decl, lut2, st))['lut_values_differ'] == 1, 'knowledge diff counts values')
        expect(decl_md5({k: b'H' * 8, (): b'A' * 8}) == decl_md5({(): b'A' * 8, k: b'H' * 8}), 'decl md5 order-free')
    print('selftest: %d checks failed' % len(fails) if fails else 'selftest OK')
    for f in fails: print('  FAIL', f)
    return 1 if fails else 0


def loaders_accept(folder, key):
    """mesh_convert's own loaders on the files in folder (module state restored afterwards)"""
    import mesh_convert as MC
    saved = (MC.W, MC._DECL, MC._DEC3N_LUT)
    try:
        MC.W, MC._DECL, MC._DEC3N_LUT = folder, None, None
        h, known = MC.pc_decl_hash([list(e) for e in key])
        lut = MC.dec3n_lut()
        return known and h == b'H' * 8 and len(lut) == 1024 and lut[5] == 50
    finally:
        MC.W, MC._DECL, MC._DEC3N_LUT = saved


# ------------------------------------------------------------------------------------------------ main
def opt(argv, key, default=None):
    return argv[argv.index(key) + 1] if key in argv and argv.index(key) + 1 < len(argv) else default


def build(argv):
    """player: vertex formats from the PC bigfile.000 + the recorded DEC3N table, gated by the recorded md5s"""
    out_dir = opt(argv, '--out', DEFAULT_OUT)
    K = load_knowledge(opt(argv, '--knowledge', KNOW))
    game = S.setting('game_dir', opt(argv, '--game'), '--game')
    decl, st = pc_formats(game, int(opt(argv, '--jobs', '8')))
    lut = list(K['dec3n_lut'])
    rep = dict(source=dict(game_dir=game, knowledge=opt(argv, '--knowledge', KNOW)), out=os.path.abspath(out_dir), stats=st)
    print('PC bigfile.000: %d records, %d DRMs, %d Mesh sections, %d parse errors' % (
        st['records'], st['drm_records'], st['mesh_sections'], st['parse_errors']))
    rep['gate'] = gate(decl, lut, K)
    for k, v in rep['gate'].items(): print('gate %s: %s' % (k, v))
    if not all(v == 'ok' for v in rep['gate'].values()):
        finish(argv, rep); print('gate FAILED - nothing written'); return 1
    code = 0
    if '--check' in argv:
        ok, rep['check'] = compare(out_dir, decl, lut)
        for name, r in rep['check'].items(): print('check %s: %s' % (name, json.dumps(r)))
        print('check: %s' % ('equal' if ok else 'DIFFERS'))
        code = 0 if ok else 1
    else:
        rep['written'] = write_tables(out_dir, decl, lut)
        print('wrote %s (md5 %s)' % (', '.join(os.path.join(out_dir, n) for n in rep['written']),
                                     ', '.join(rep['written'].values())))
    finish(argv, rep)
    return code


def gate(decl, lut, K):
    g = dict(vertex_formats='ok' if len(decl) == K['vertex_formats'] else '%d, recorded %d' % (len(decl), K['vertex_formats']))
    g['pc_vdecl_hash_md5'] = 'ok' if decl_md5(decl) == K['pc_vdecl_hash_md5'] else \
        '%s, recorded %s (another game version?)' % (decl_md5(decl), K['pc_vdecl_hash_md5'])
    g['dec3n_lut_md5'] = 'ok' if lut_md5(lut) == K['dec3n_lut_md5'] else \
        '%s, recorded %s (knowledge file edited?)' % (lut_md5(lut), K['dec3n_lut_md5'])
    return g


def learn(argv):
    """developer: both tables from the base pairs (PC + Xbox base game), compared with the knowledge file"""
    know = opt(argv, '--knowledge', KNOW)
    pairs_pkl = opt(argv, '--pairs')
    if pairs_pkl:
        source = dict(pairs=os.path.abspath(pairs_pkl)); results = from_pairs_pickle(pairs_pkl)
    else:
        game = S.setting('game_dir', opt(argv, '--game'), '--game')
        xbox = S.setting('xbox_game_dir', opt(argv, '--xbox-game'), '--xbox-game')
        names = opt(argv, '--names') or list_default()
        source = dict(game_dir=game, xbox_game_dir=xbox, names=names)
        results = from_archives(game, xbox, names, int(opt(argv, '--jobs', '8')))
    decl, lut, st = merge(results)
    if not st.get('pairs'): raise SystemExit('no base pair could be read')
    rep = dict(source=source, stats=st)
    print('pairs %d (failed %d), Mesh pairs %d, Xbox Mesh ids %d' % (st['pairs'], st.get('pair_failed', 0),
                                                                     st['mesh_pairs'], st['xbox_mesh_ids']))
    print('%s: %d vertex formats, %d with a conflicting hash, md5 %s' % (DECL_NAME, st['vertex_formats'],
                                                                         st['decl_conflicts'], decl_md5(decl)))
    print('%s: %d components, majority %.2f %%, %d values unseen (formula), %d tied, %d differ from the formula, md5 %s' % (
        LUT_NAME, st.get('components', 0), 100.0 * st.get('components_majority', 0) / max(1, st.get('components', 0)),
        st.get('values_unseen', 0), st.get('values_tied', 0), st.get('values_not_formula', 0), lut_md5(lut)))
    learned = knowledge_of(decl, lut, st)
    if '--write' in argv:
        write_knowledge(know, learned); rep['written'] = know; print('recorded', know)
        finish(argv, rep); return 0
    old = load_knowledge(know) if os.path.isfile(know) else None
    rep['knowledge'] = 'missing' if old is None else knowledge_diff(old, learned)
    print('knowledge %s: %s' % (know, json.dumps(rep['knowledge'])))
    finish(argv, rep)
    return 0 if rep['knowledge'] == 'equal' else 1


def finish(argv, rep):
    report = opt(argv, '--report')
    if not report: return
    with open(report, 'w', encoding='utf-8') as f: json.dump(rep, f, indent=1, sort_keys=True)


# ------------------------------------------------------------------------------------------------ knowledge file
def decl_md5(decl):
    """order-free md5 of the vertex declaration table (keys and hashes, one line each, sorted)"""
    lines = sorted('%s=%s' % (','.join('%08x:%d:%d' % e for e in k), h.hex()) for k, h in decl.items())
    return md5('\n'.join(lines).encode())


def lut_md5(lut):
    return md5(bytes(lut))


def knowledge_of(decl, lut, st):
    keep = ('pairs', 'mesh_pairs', 'xbox_mesh_ids', 'components', 'components_majority', 'values_unseen',
            'values_tied', 'values_not_formula', 'decl_conflicts')
    return dict(vertex_formats=len(decl), pc_vdecl_hash_md5=decl_md5(decl), dec3n_lut_md5=lut_md5(lut),
                learned={k: st.get(k, 0) for k in keep}, dec3n_lut=list(lut))


def knowledge_diff(old, new):
    diff = [k for k in ('vertex_formats', 'pc_vdecl_hash_md5', 'dec3n_lut_md5', 'dec3n_lut') if old.get(k) != new[k]]
    return 'equal' if not diff else dict(differs=diff, lut_values_differ=sum(
        1 for a, b in zip(old.get('dec3n_lut', []), new['dec3n_lut']) if a != b))


def load_knowledge(path):
    if not os.path.isfile(path): raise SystemExit('knowledge file %s not found' % path)
    K = json.load(open(path, encoding='utf-8'))
    lut = K.get('dec3n_lut')
    if not isinstance(lut, list) or len(lut) != 1024 or not all(isinstance(v, int) and 0 <= v <= 255 for v in lut):
        raise SystemExit('%s: dec3n_lut must be 1024 values 0..255' % path)
    return K


def write_knowledge(path, K):
    """JSON with the table as 32 rows of 32 values (row r = Xbox values 32 r .. 32 r + 31)"""
    head = {'_comment': KNOW_COMMENT}
    head.update({k: v for k, v in K.items() if k != 'dec3n_lut'})
    text = json.dumps(head, indent=1, sort_keys=True)[:-2]
    rows = [', '.join('%d' % v for v in K['dec3n_lut'][r:r + 32]) for r in range(0, 1024, 32)]
    text += ',\n "dec3n_lut": [\n  ' + ',\n  '.join(rows) + '\n ]\n}\n'
    if json.loads(text) != dict(head, dec3n_lut=K['dec3n_lut']): raise SystemExit('knowledge text does not read back')
    with open(path, 'w', encoding='utf-8', newline='\n') as f: f.write(text)


def main(argv):
    if '--selftest' in argv: return selftest()
    if argv[:1] == ['learn']: return learn(argv[1:])
    return build(argv[1:] if argv[:1] == ['build'] else argv)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
