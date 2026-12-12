#!/usr/bin/env python3
"""uitext_id_fix.py - the text id of `uitext` script members in already converted DLC DRMs (scan / fix).

What: a Script member / argument / local whose DataType resolves to the native Script `uitext` has an init block
whose depth-0 node points at depth-1 nodes; the text id sits at +0x5c of each depth-1 node (Xbox: big-endian u16 in
the first half of the word, second half 0; PC: little-endian u32). docs/ENGINE.md 7.3.
The DLC converter's learned script table has no class for this word as a text id: in the converted copies it wrote
the Xbox id through the Symbol map (dlc_generic.DlcIds.sym), so the PC reads another text (Xbox 30 'MEDITERRANEAN
SEA' -> PC 30 'Are you sure? No progress...'; the text map gives PC 52). The right PC id is the text map of
tools/locals.py build (Xbox TU string index -> PC id, work/generic/locals/locmap_xbox_to_pc.json key 'map').

Rule `uitextid` (per DLC DRM of the kit manifest with an Xbox source, per type-8 section; the k-th type-8 section of
the Xbox original pairs with the k-th of the PC file, as the converter keeps the order):
  layout  the member / argument / local arrays (names, counts, DataType tags) of both sections must agree, the uitext
          entry must have the same index and the same depth-1 node offsets on both sides, the Xbox userType Symbol must
          map to the PC one, the Xbox word's second half must be 0, and neither word may be relocated; else LAYOUT
          (never written, the scan fails)
  word    wanted = text map of the Xbox u16. PC word == wanted -> ok; PC word == a converter output for the Xbox id
          (Symbol map value `sym`, the unmapped id `raw`, the Xbox bytes copied as they are `bytes`) -> fix;
          PC word == the word of the PC base game's own copy of the Script (generalbank, patch.000), the PC section
          data equal to that copy and the Xbox section data equal to the Xbox title update's generalbank copy ->
          `pcbase` (the converter took the PC base section on purpose; the base game itself differs here between
          the title update and PC 1.1; left as the PC game has it, reported, not written); anything else, or an
          Xbox id the text map lacks -> UNEXPECTED (never written, the scan fails).
B290: 2 003 fields in 26 unit DRMs: 900 ok, 993 `sym` (fixed; DLC 1 842, DLC 2 151), 110 `pcbase` (14 DLC 2 copies of
Script 72, members 54..59; 26 copies of Script 73, re-authored on the PC), 0 UNEXPECTED / LAYOUT. Reference for the pairing and the field: tools/text_catalog.py (branch text-catalog, PR #58:
script_fields, member_sig, read_field), re-implemented here, not imported.

Inputs: the kit manifest (default docs/data/B289_uidebug.kit_manifest.json: per file the Xbox source pack, name,
md5; the md5 is checked), the DLC packs of tools/convert_dlc.py (R, PACKS), the text map (--locmap, default
work/generic/locals/locmap_xbox_to_pc.json), the Symbol map of tools/dlc_generic.py (work/generic/idmap.json), the
tree's own generalbank.drm (native Script names) and, for `pcbase` only, generalbank of the PC patch.000 and the
Xbox TitleUpdate.000 (tools/locals.py SRC).

Modes (from the repository root; read-only except `fix`):
  python -I tools/uitext_id_fix.py scan TREE[,TREE2] [--names a.drm,b.drm] [--manifest M] [--locmap L] [--all]
        [--report R.tsv]   exit 1 when a field is to fix or UNEXPECTED / LAYOUT, 2 when no DRM found its Xbox source
  python -I tools/uitext_id_fix.py fix TREE OUT_DIR [--names ...] [--manifest M] [--locmap L]
        changed files go to OUT_DIR/<relative path> (each write proven: only the planned bytes differ, headers and
        relocations equal, re-plan clean), then the written files are re-scanned. The input tree is never written.
`scan TREE,OUT_DIR` checks the tree as it will be installed (a later tree wins).
"""
import sys, os, struct, collections, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R, script_conv as SC

REPO = os.path.normpath(os.path.join(HERE, '..'))
MANIFEST = os.path.join(REPO, 'docs', 'data', 'B289_uidebug.kit_manifest.json')
LOCMAP = os.path.join(REPO, 'work', 'generic', 'locals', 'locmap_xbox_to_pc.json')
FIELD = 0x5c                 # offset of the text id in the depth-1 init node of a uitext member
NATIVE = 'uitext'
STOP = ('UNEXPECTED', 'LAYOUT')


class Sec:
    """one type-8 section: data, endian, relocations, walker"""
    def __init__(self, s, endian):
        self.id, self.data, self.e = s.id, bytes(s.data), endian
        self.E = '>' if endian == 'be' else '<'
        self.rel = R.parse(bytes(s.reloc), endian)
        self.it = dict(self.rel.internal)
        self.ids = self.rel.id_offsets()
        self.slots = set(self.rel.pointer_offsets()) | set(self.ids)
        self._W = None

    @property
    def W(self):
        if self._W is None: self._W = SC.walk(self.data, self.rel, self.e)
        return self._W


# ------------------------------------------------------------------------------------------------ inputs
_IDS = None
def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def load_locmap(path=None):
    with open(path or LOCMAP, encoding='utf-8') as f: m = json.load(f)
    out = {int(a): b for a, b in m['map'].items()}
    n = m.get('info', {}).get('tu_n')
    if n is not None and len(out) != n: raise ValueError('%s: %d entries, info.tu_n %d' % (path or LOCMAP, len(out), n))
    return out


def load_manifest(path=None):
    with open(path or MANIFEST, encoding='utf-8') as f: return {e['rel']: e for e in json.load(f)['files']}


_ARCH = {}
def xbox_source(entry):
    """decoded Xbox Drm of a manifest entry (source kind 'xbox'; md5 of the archive record checked) or None"""
    src = (entry or {}).get('source')
    if not src or src.get('kind') != 'xbox': return None
    import convert_dlc as CD
    from archive import Archive
    from names import crc
    p = [q for q in CD.PACKS if q.split('/')[-1].lower() == src['archive'].lower()]
    if not p: raise OSError('pack %s not in tools/convert_dlc.py PACKS' % src['archive'])
    if p[0] not in _ARCH: _ARCH[p[0]] = Archive(CD.R + p[0], 'be')
    A = _ARCH[p[0]]
    r = [x for x in A.find(crc(src['name'])) if x['spec'] == src.get('spec', 0xffffffff)]
    if not r: raise OSError('%s not in %s' % (src['name'], src['archive']))
    raw = A.read(r[0])
    if src.get('md5') and hashlib.md5(raw).hexdigest() != src['md5']:
        raise OSError('%s in %s: md5 %s, manifest %s' % (src['name'], src['archive'], hashlib.md5(raw).hexdigest(), src['md5']))
    return DW.read(raw, 'be')


_BASE = {}
def base_script(kind, sid):
    """data of Script `sid` in generalbank of the base game: 'tu' (Xbox TitleUpdate.000) or 'pc' (patch.000 / bigfile)"""
    if kind not in _BASE:
        import chunkdoll_record_fix as CR
        D = CR.load_named('generalbank', ('tu',) if kind == 'tu' else ('pcpatch', 'pcbig'), 'be' if kind == 'tu' else 'le')[0]
        _BASE[kind] = {s.id: bytes(s.data) for s in D.sections if s.type == 8} if D is not None else {}
    return _BASE[kind].get(sid)


def native_names(D, endian, out):
    """Script section id -> native type name (root +0x10) for the native Scripts of one Drm"""
    for s in D.sections:
        if s.type != 8 or not s.data: continue
        it = dict(R.parse(bytes(s.reloc), endian).internal)
        if 0x10 in it:
            d = bytes(s.data); z = d.find(b'\0', it[0x10])
            if z > 0: out[s.id] = d[it[0x10]:z].decode('latin1')
    return out


# ------------------------------------------------------------------------------------------------ fields
def member_type(S, a, depth=0):
    """Script id of the native type of the DataType at a (arrays / maps: their element type), else None
    (tools/text_catalog.py member_type)"""
    d = S.data
    if depth > 4 or a + 12 > len(d): return None
    tag = struct.unpack_from(S.E + 'I', d, a)[0]
    if S.ids.get(a + 8) == 8 and not tag & 0x80: return struct.unpack_from(S.E + 'I', d, a + 8)[0]
    if not tag & 0x80 and (tag & 15) in (6, 7, 8) and a + 8 in S.it: return member_type(S, S.it[a + 8], depth + 1)
    return None


def node_run(W, t):
    """word offsets of the init node at t (one walker run of ('init', ..., depth, ...) labels; a pointer target ends it)"""
    lab = W.lab.get(t)
    if not lab or lab[0] != 'init': return []
    out = [t]; o = t + 4
    while o in W.lab and W.lab[o][0] == 'init' and W.lab[o][2] == lab[2] and o not in W.targets:
        out.append(o); o += 4
    return out


def entries(S):
    """[(array name, index, entry offset, native script id or None, [depth-1 node offsets])] of every member /
    argument / local with an init block"""
    out = []
    for an, t, n, sz in S.W.arrays:
        if an not in ('members', 'args', 'locals') or sz != 20: continue
        for k in range(n):
            a = t + 20 * k
            ip = S.it.get(a + 16)
            if ip is None: continue
            out.append((an, k, a, member_type(S, a), [S.it[o] for o in node_run(S.W, ip) if o in S.it]))
    return out


def member_sig(S):
    """(array, count, DataType tags) of every member / argument / local array (tags are not remapped)"""
    return [(an, n, tuple(struct.unpack_from(S.E + 'I', S.data, t + 20 * k)[0] for k in range(n)))
            for an, t, n, sz in S.W.arrays if an in ('members', 'args', 'locals') and sz == 20]


def fault_forms(x):
    """{form: PC u32} the converter could have written for Xbox text id x (first form wins when two agree)"""
    out = {}
    try: out['sym'] = ids().sym(x)
    except (KeyError, ValueError, TypeError): pass
    out.setdefault('raw', x)
    out.setdefault('bytes', struct.unpack('<I', struct.pack('>HH', x, 0))[0])
    return out


def plan(XD, PD, natives, locmap):
    """-> dict(rows=[(PC section index, script id, offset, where, Xbox id, PC word, wanted, state, form)],
    layout=[...], fields=n) for one DRM"""
    res = dict(rows=[], layout=[], fields=0)
    nat = dict(natives); native_names(PD, 'le', nat)
    xs = [(k, s) for k, s in enumerate(XD.sections) if s.type == 8]
    ps = [(k, s) for k, s in enumerate(PD.sections) if s.type == 8]
    if len(xs) != len(ps):
        res['layout'].append('%d Xbox / %d PC type-8 sections' % (len(xs), len(ps))); return res
    for (_, xr), (k, pr) in zip(xs, ps):
        if not pr.data or not xr.data: continue
        P = Sec(pr, 'le')
        fl = [e for e in entries(P) if nat.get(e[3]) == NATIVE and e[4]]
        if not fl: continue
        X = Sec(xr, 'be')
        if member_sig(X) != member_sig(P):
            if pc_base_section(X, P):      # PC 1.1 re-authored the Script; the converter kept the PC base copy
                for an, i, a, nid, nodes in fl:
                    for e, b in enumerate(nodes):
                        o = b + FIELD
                        if o + 4 > len(P.data) or o in P.slots: continue
                        res['fields'] += 1
                        res['rows'].append((k, P.id, o, '%s[%d]' % (an, i) + ('[%d]' % e if len(nodes) > 1 else ''), -1,
                                            struct.unpack_from('<I', P.data, o)[0], None, 'pcbase',
                                            'PC base generalbank copy, member list re-authored'))
                continue
            res['layout'].append('script %d (Xbox %d): member lists differ' % (P.id, X.id)); continue
        xe = {(an, i): (a, nodes) for an, i, a, nid, nodes in entries(X)}
        for an, i, a, nid, nodes in fl:
            where = '%s[%d]' % (an, i)
            xa = xe.get((an, i))
            if xa is None or xa[1] != nodes:
                res['layout'].append('script %d %s: Xbox init nodes %s, PC %s' % (P.id, where, xa and [hex(o) for o in xa[1]],
                                                                               [hex(o) for o in nodes])); continue
            xut = struct.unpack_from('>H', X.data, xa[0] + 4)[0]; put = struct.unpack_from('<H', P.data, a + 4)[0]
            if ids().sym(xut) != put:
                res['layout'].append('script %d %s: userType Xbox %d PC %d' % (P.id, where, xut, put)); continue
            for e, b in enumerate(nodes):
                o = b + FIELD
                w = where + ('[%d]' % e if len(nodes) > 1 else '')
                if o not in node_run(P.W, b) or o not in node_run(X.W, b) or o in P.slots or o in X.slots:
                    res['layout'].append('script %d %s +%#x: not a plain word of the init node' % (P.id, w, o)); continue
                x, x2 = struct.unpack_from('>HH', X.data, o)
                pw = struct.unpack_from('<I', P.data, o)[0]
                res['fields'] += 1
                if x2:
                    res['layout'].append('script %d %s +%#x: Xbox second half %#x' % (P.id, w, o, x2)); continue
                want = locmap.get(x)
                form = ''
                if want is None: st = 'UNEXPECTED'; form = 'Xbox id not in the text map'
                elif pw == want: st = 'ok'
                else:
                    ff = [f for f, v in fault_forms(x).items() if v == pw]
                    if ff: st, form = 'fix', ff[0]
                    elif pc_base_copy(X, P, o): st, form = 'pcbase', 'PC base generalbank copy'
                    else: st = 'UNEXPECTED'
                res['rows'].append((k, P.id, o, w, x, pw, want, st, form))
    return res


def pc_base_section(X, P):
    """the PC section is the PC base game's generalbank Script of the same id (data equal) and the Xbox section is the
    Xbox title update's (data equal): the converter's PC base copy"""
    pb, tb = base_script('pc', P.id), base_script('tu', X.id)
    return pb is not None and tb is not None and pb == P.data and tb == X.data


def pc_base_copy(X, P, o):
    """pc_base_section and the PC word is that base word"""
    return pc_base_section(X, P) and base_script('pc', P.id)[o:o + 4] == P.data[o:o + 4]


def todo_rows(info): return [r for r in info['rows'] if r[7] == 'fix']
def stop_rows(info): return [r for r in info['rows'] if r[7] in STOP]


def fix_drm(XD, raw, natives, locmap):
    """-> (new raw or None, changes [(section index, offset, old, new, script id)], plan info); raises ValueError on an
    UNEXPECTED field or a layout fault, AssertionError when the write cannot be proven"""
    PD = DW.read(raw, 'le')
    info = plan(XD, PD, natives, locmap)
    if stop_rows(info) or info['layout']:
        raise ValueError('%d UNEXPECTED field(s), layout %s' % (len(stop_rows(info)), info['layout'][:5]))
    todo = todo_rows(info)
    if not todo: return None, [], info
    secs, changes = {}, []
    for k, sid, o, w, x, pw, want, st, form in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert struct.unpack_from('<I', b, o)[0] == pw
        struct.pack_into('<I', b, o, want)
        changes.append((k, o, struct.pack('<I', pw), struct.pack('<I', want), sid))
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    new = PD.write('le')
    if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    verify(raw, new, changes, XD, natives, locmap)
    return new, changes, info


def verify(raw, new, changes, XD, natives, locmap):
    """assert: the files differ only in the planned bytes, section headers / relocations / names identical, re-plan
    finds no field to fix -> number of differing bytes"""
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
    again = plan(XD, B, natives, locmap)
    assert not (todo_rows(again) or stop_rows(again) or again['layout']), 're-plan is not clean'
    return len(got)


# ------------------------------------------------------------------------------------------------ CLI
def tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    out = {}
    for t in tree.split(','):
        t = os.path.abspath(t)
        for r, _, fs in os.walk(t):
            for f in fs:
                if f.lower().endswith('.drm'): out[os.path.relpath(os.path.join(r, f), t).replace('\\', '/')] = os.path.join(r, f)
    if names: out = {k: v for k, v in out.items() if k in names or os.path.basename(k) in names}
    return sorted(out.items())


def tree_natives(tree):
    """native Script names of the tree's generalbank.drm (the last tree that has it)"""
    gb = [p for r, p in tree_files(tree) if r == 'generalbank.drm']
    if not gb: raise OSError('generalbank.drm not in %s' % tree)
    return native_names(DW.read(open(gb[-1], 'rb').read(), 'le'), 'le', {})


def row_text(rel, r):
    k, sid, o, w, x, pw, want, st, form = r
    return '%-10s %s script %d sec %d %s +%#x Xbox %d PC %d text map %s%s' % (
        'ok' if st == 'ok' else ('WRONG' if st == 'fix' else st), rel, sid, k, w, o, x, pw, want, (' (%s)' % form) if form else '')


def scan(tree, names=None, manifest=None, locmap=None, show_all=False, report=None):
    """per DRM the fields a fix would change -> exit code (0 none, 1 fix / stop / layout, 2 no source)"""
    man = load_manifest(manifest); lm = load_locmap(locmap); nat = tree_natives(tree)
    tot, forms, rep = collections.Counter(), collections.Counter(), []
    per_dlc = collections.Counter()
    for rel, path in tree_files(tree, names):
        ent = man.get(rel)
        if not ent or (ent.get('source') or {}).get('kind') != 'xbox': tot['no Xbox source'] += 1; continue
        PD = DW.read(open(path, 'rb').read(), 'le')
        info = plan(xbox_source(ent), PD, nat, lm)
        tot['files'] += 1
        if not info['fields'] and not info['layout']: continue
        tot['files with uitext'] += 1; tot['fields'] += info['fields']; tot['layout'] += len(info['layout'])
        st = collections.Counter(r[7] for r in info['rows'])
        for s, n in st.items(): tot[s] += n
        for r in info['rows']:
            if r[7] != 'ok': forms[(r[7], r[8])] += 1
        per_dlc[(ent['dlc'], 'fix')] += st['fix']
        if st['fix'] or info['layout'] or any(st[s] for s in STOP): tot['files to fix'] += 1
        for u in info['layout']: print('LAYOUT     %s %s' % (rel, u))
        for r in info['rows']:
            if show_all or r[7] != 'ok': print(row_text(rel, r))
            rep.append((rel, ent['dlc']) + r)
    print('uitextid: %d DRMs with an Xbox source (%d without), %d with uitext fields, %d fields: %d ok, %d to fix '
          '(%d DRMs), %d pcbase, %d UNEXPECTED, %d LAYOUT' % (
              tot['files'], tot['no Xbox source'], tot['files with uitext'], tot['fields'], tot['ok'], tot['fix'],
              tot['files to fix'], tot['pcbase'], tot['UNEXPECTED'], tot['layout']))
    for (s, f), n in sorted(forms.items()): print('   %-10s %-28s %d' % (s, f or '-', n))
    for (d, _), n in sorted(per_dlc.items()):
        if n: print('   to fix in %s: %d' % (d, n))
    if report:
        with open(report, 'w', encoding='utf-8') as f:
            f.write('file\tdlc\tsec\tscript\toffset\twhere\txbox\tpc\twanted\tstate\tform\n')
            for r in rep: f.write('%s\t%s\t%d\t%d\t0x%x\t%s\t%d\t%d\t%s\t%s\t%s\n' % r)
    if not tot['files']:
        print('uitextid: no DRM found its Xbox source - check the manifest and tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if tot['fix'] or tot['UNEXPECTED'] or tot['layout'] else 0


def fix_tree(tree, out_dir, names=None, manifest=None, locmap=None):
    """write every DRM of TREE the rule changes to OUT_DIR/<rel> (each write proven), then re-scan the written files"""
    man = load_manifest(manifest); lm = load_locmap(locmap); nat = tree_natives(tree)
    written, refused, n = [], 0, 0
    for rel, path in tree_files(tree, names):
        ent = man.get(rel)
        if not ent or (ent.get('source') or {}).get('kind') != 'xbox': continue
        raw = open(path, 'rb').read()
        XD = xbox_source(ent)
        try:
            new, ch, info = fix_drm(XD, raw, nat, lm)
        except (ValueError, AssertionError) as ex:
            print('%s: refused (%s) - not written' % (rel, ex)); refused += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst, XD)); n += len(ch)
        print('%-40s %s %3d fields, md5 %s (before %s)' % (rel, ent['dlc'], len(ch), hashlib.md5(new).hexdigest(),
                                                         hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst, XD in written:
        info = plan(XD, DW.read(open(dst, 'rb').read(), 'le'), nat, lm)
        m = len(todo_rows(info)) + len(stop_rows(info)) + len(info['layout'])
        if m: print('RE-SCAN %s: %d field(s) left' % (rel, m))
        left += m
    print('fix: %d file(s) written to %s, %d fields, re-scan %d left, refused %d' % (len(written), out_dir, n, left, refused))
    return 1 if left or refused else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rep, man, lm = opt(a, '--report'), opt(a, '--manifest'), opt(a, '--locmap')
    names = opt(a, '--names')
    names = set(names.split(',')) if names else None
    show_all = '--all' in a
    if show_all: a.remove('--all')
    if len(a) == 3 and a[0] == 'fix' and os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], names, man, lm, show_all, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], names, man, lm)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
