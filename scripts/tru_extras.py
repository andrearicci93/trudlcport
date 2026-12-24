#!/usr/bin/env python3
"""Extras for install_dlc.py: list, choose, fetch, gate, install, verify and restore the optional extras.

An extra is described by extras/<id>/extra.json (format: extras/README.md, gate: tools/extras_check.py). Two kinds:
  plugin  an ASI plugin (+ ini) copied next to tru.exe; it patches the exe in memory only. Before anything is written its
          site list is checked against the tru.exe the install leaves behind (the gate): every site 'match', no overlap
          with a core patch, no clash with another chosen extra. Pictures that contain game art are not in the release:
          the manifest's `compose` says how they are built from the player's own files (tru_art.py).
  data    game files rebuilt from the player's own files like the core files (a small kit: manifest.json + patches/,
          the release asset), written into mods/ (e.g. the costume packs).
Where the files come from: source.asset (release file of the author at the pinned commit, checked against its SHA-256),
taken from --extras-dir, the cache (build/extras_cache/<id>/<commit>/) or downloaded. An extra without a release yet can
only be installed from a local build in --extras-dir (recorded as 'local build, unpinned').
Rules: cheats only with allow_cheats; two extras that clash are refused; an extra marked "default": "on" is chosen
unless switched off, and skipped with a note when it has no release yet; one asked for by name must install or the run
stops before anything is written. Every file written is recorded (md5) in the install record under "extras"; a file it
replaces and a registry value it changes are kept, and remove() puts them back. Nothing is deleted.

  python -I scripts/tru_extras.py --selftest      synthetic manifests, files and exe; no game data, no network
"""
import hashlib, json, os, sys, tempfile, textwrap, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EXTRAS = os.path.join(REPO, 'extras')
CACHE = os.path.join(REPO, 'build', 'extras_cache')
CATALOG = os.path.join(REPO, 'docs', 'data', 'exe_patches.json')
GROUPS = ('parity', 'qol', 'enhancement', 'cheat')         # display order; cheats last, in a group of their own


class Problem(Exception):
    """an extra cannot be installed as asked: the run stops before anything is written"""


def _ec():
    """tools/extras_check.py (manifest reader, gate, clash check) of this repository"""
    tools = os.path.join(REPO, 'tools')
    if not os.path.isfile(os.path.join(tools, 'extras_check.py')):
        raise Problem('tools/extras_check.py not found: the extras need the repository next to scripts/')
    if tools not in sys.path: sys.path.insert(0, tools)
    import extras_check
    return extras_check


def _installer():
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import install_dlc
    return install_dlc


def sha256(b): return hashlib.sha256(b).hexdigest()


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''): h.update(blk)
    return h.hexdigest()


def load(folder=EXTRAS, cache=CACHE, fetch=False, fetcher=None):
    """every manifest, validated by extras_check (sites_path lists from the cache, downloaded first with fetch=True)"""
    return _ec().load_extras(folder, cache, fetch, fetcher)


def default_on(e): return str(e.get('default', 'off')).lower() in ('on', 'true', '1', 'yes')


def kind(e): return e.get('kind', 'plugin')


def asset_url(e):
    s = e['source']; a = s.get('asset')
    if not a: return None
    if not s.get('tag'): raise Problem('%s: source.asset needs source.tag (the release it belongs to)' % e['id'])
    return '%s/releases/download/%s/%s' % (s['repo'], s['tag'], a['name'])


def _download(url):
    with urllib.request.urlopen(url, timeout=60) as r: return r.read()


def _safe(name):
    n = name.replace('\\', '/')
    if n.startswith('/') or ':' in n or '..' in n.split('/'): raise Problem('unsafe path %r in an extra' % name)
    return n


def _wanted(e):
    """names the payload must provide: plugin = the files copied next to tru.exe + the author's part of the pictures to
    compose; data = a kit (manifest.json, patches)"""
    if kind(e) == 'data': return None
    return [os.path.basename(f) for f in e.get('files', [])] + (_art().names(e['compose']) if e.get('compose') else [])


def _art():
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import tru_art
    return tru_art


def _compose(e, files, game):
    """{path under the game folder: bytes} of the pictures built from the player's own game files (nothing written)"""
    if not game: raise Problem('%s: needs the game folder to build its pictures' % e['id'])
    A = _art()
    try: return {_safe(rel): data for rel, data in A.build(e['compose'], files, game).items()}
    except (A.ArtError, OSError) as x: raise Problem('%s: %s' % (e['id'], x))


def _unpack(e, name, data):
    """{relative name: bytes} of a release asset: a .zip (plugin: members matched by file name; data: every member),
    or one plain file when the extra has exactly that one file"""
    want = _wanted(e)
    if not name.lower().endswith('.zip'):
        if want != [name]: raise Problem('%s: asset %s is not a .zip, so it must be the extra\'s only file' % (e['id'], name))
        return {name: data}
    out = {}
    with zipfile.ZipFile(__import__('io').BytesIO(data)) as z:
        for m in z.infolist():
            if m.is_dir(): continue
            rel = _safe(m.filename)
            if want is None: out[rel] = z.read(m)
            elif os.path.basename(rel) in want:
                if os.path.basename(rel) in out: raise Problem('%s: %s twice in %s' % (e['id'], os.path.basename(rel), name))
                out[os.path.basename(rel)] = z.read(m)
    if want is not None and sorted(out) != sorted(want):
        raise Problem('%s: %s lacks %s' % (e['id'], name, ', '.join(sorted(set(want) - set(out)))))
    return out


def _local_tree(folder):
    out = {}
    for dp, dn, fn in os.walk(folder):
        for f in fn:
            p = os.path.join(dp, f)
            out[os.path.relpath(p, folder).replace(os.sep, '/')] = open(p, 'rb').read()
    return out


def payload(e, extras_dir=None, cache=CACHE, download=False, downloader=None):
    """(files {name: bytes}, origin, sha256 of the asset or None). Raises Problem."""
    asset = e['source'].get('asset')
    if asset:
        data = origin = None
        for d in ([os.path.join(extras_dir, e['id']), extras_dir] if extras_dir else []):
            p = os.path.join(d, asset['name'])
            if os.path.isfile(p): data, origin = open(p, 'rb').read(), 'local ' + p; break
        cached = os.path.join(cache, e['id'], e['source']['commit'], asset['name'])
        if data is None and os.path.isfile(cached): data, origin = open(cached, 'rb').read(), 'cache'
        if data is None:
            url = asset_url(e)
            if not download: raise Problem('%s: release file %s not found (put it in --extras-dir, or allow the download from %s)' % (e['id'], asset['name'], url))
            try: data = (downloader or _download)(url)
            except Exception as x: raise Problem('%s: download of %s failed: %s' % (e['id'], url, x))
            origin = 'download ' + url
        if sha256(data) != asset['sha256']:
            raise Problem('%s: %s has SHA-256 %s, the manifest pins %s: not installed' % (e['id'], asset['name'], sha256(data), asset['sha256']))
        if origin.startswith('download'):
            os.makedirs(os.path.dirname(cached), exist_ok=True); open(cached, 'wb').write(data)
        return _unpack(e, asset['name'], data), origin, asset['sha256']
    if not extras_dir:
        raise Problem('%s: no release yet (source.asset is null): only a local build can be installed, with --extras-dir' % e['id'])
    want = _wanted(e)
    for d in (os.path.join(extras_dir, e['id']), extras_dir):
        if want is None:
            if os.path.isfile(os.path.join(d, 'manifest.json')): return _local_tree(d), 'local build (unpinned) ' + d, None
        elif all(os.path.isfile(os.path.join(d, f)) for f in want):
            return {f: open(os.path.join(d, f), 'rb').read() for f in want}, 'local build (unpinned) ' + d, None
    raise Problem('%s: no release yet and %s not found in %s (or its %s/ folder)' % (
        e['id'], 'a kit (manifest.json)' if want is None else ', '.join(want), extras_dir, e['id']))


def choose(extras, want=(), drop=(), allow_cheats=False, defaults=True):
    """the extras to install: "default": "on" ones (unless defaults=False) + want - drop. Raises Problem for an unknown id,
    a cheat without allow_cheats, or two extras that clash."""
    by = {e['id']: e for e in extras}
    unknown = [i for i in list(want) + list(drop) if i not in by]
    if unknown: raise Problem('unknown extra %s (known: %s)' % (', '.join(unknown), ', '.join(sorted(by))))
    both = sorted(set(want) & set(drop))
    if both: raise Problem('both switched on and off: %s' % ', '.join(both))
    ids = [e['id'] for e in extras if ((defaults and default_on(e)) or e['id'] in want) and e['id'] not in drop]
    cheats = [i for i in ids if by[i]['category'] == 'cheat']
    if cheats and not allow_cheats: raise Problem('%s %s a cheat: add --allow-cheats to install it' % (', '.join(cheats), 'is' if len(cheats) == 1 else 'are'))
    clash = _ec().clashes([by[i] for i in ids])
    if clash:
        raise Problem('these extras patch the same exe bytes and cannot both be on: ' + '; '.join(
            '%s %s <-> %s %s' % (c['a'], c['a_va'], c['b'], c['b_va']) for c in clash))
    return [by[i] for i in ids]


def gate(exe_bytes, extras, catalog=CATALOG):
    """{id: extras_check report row} of the plugin extras against this exe (core patches from the catalogue)"""
    ec = _ec(); import exe_patches
    cat = exe_patches.load_catalog(catalog) if catalog and os.path.isfile(catalog) else None
    return {r['id']: r for r in ec.check(exe_bytes, [e for e in extras if kind(e) != 'data'], cat)}


def gate_text(r):
    if r.get('unresolved'): return 'site list unresolved'
    bad = [s for s in r['sites'] if s['state'] != 'match' or s['overlap']]
    return 'OK' if r['ok'] else ('NOT OK: %d of %d sites %s' % (len(bad), len(r['sites']), ', '.join(sorted({s['state'] if s['state'] != 'match' else 'overlap' for s in bad}))) if bad else 'NOT OK')


def _data_plan(e, files, dlc):
    """data extra: (kit manifest, files to rebuild, {pack: path}, notes). A pack the player does not have is skipped
    with its outfits (the extra's 'inputs')."""
    I = _installer()
    if 'manifest.json' not in files: raise Problem('%s: the kit has no manifest.json' % e['id'])
    man = json.loads(files['manifest.json'].decode('utf-8'))
    if man.get('format') not in I.FORMATS_READ: raise Problem('%s: kit format %s, this installer reads %s' % (e['id'], man.get('format'), I.FORMATS_READ))
    allowed = {f.replace('\\', '/') for f in e.get('files', [])}
    for f in man['files']:
        if 'mods/' + _safe(f['rel']) not in allowed: raise Problem('%s: the kit writes %s, which the manifest does not list' % (e['id'], f['rel']))
        if f.get('patch') and f['patch'] not in files: raise Problem('%s: the kit lacks %s' % (e['id'], f['patch']))
    packs, notes = {}, []
    for inp in e.get('inputs', []):
        p = I.find_file(dlc, inp['pack']) if dlc and os.path.isdir(dlc) else None
        if p: packs[inp['pack']] = p
        else: notes.append('%s: %s (%s) not found: %s skipped' % (e['id'], inp['pack'], inp.get('official_name', ''), ', '.join(inp.get('drm', []))))
    todo = [f for f in man['files'] if f['source'] is None or f['source']['archive'] in packs]
    return man, todo, packs, notes


def prepare(chosen, explicit, exe_bytes=None, extras_dir=None, cache=CACHE, download=False, downloader=None, dlc=None,
            catalog=CATALOG, os_name=os.name, game=None):
    """fetch and check every chosen extra before anything is written: (ready, notes, problems). `game` is
    the folder whose files the pictures of an extra are built from. An extra only chosen by
    default that is not available is skipped with a note; one asked for by name that fails is a problem."""
    ready, notes, problems = [], [], []
    rows = gate(exe_bytes, chosen, catalog) if exe_bytes is not None else {}
    for e in chosen:
        why = None
        try:
            if e.get('registry') and os_name != 'nt':
                raise Problem('%s sets registry values; on Linux / Steam Deck (Proton) the installer does not write the prefix '
                              'registry yet' % e['id'])
            files, origin, sha = payload(e, extras_dir, cache, download, downloader)
            r = dict(extra=e, files=files, origin=origin, sha256=sha)
            if kind(e) == 'data':
                r['manifest'], r['todo'], r['packs'], n = _data_plan(e, files, dlc); notes += n
                if not r['todo']: raise Problem('%s: none of its packs was found under the DLC folder' % e['id'])
            elif exe_bytes is None: raise Problem('%s: no tru.exe to check its sites against' % e['id'])
            elif not rows[e['id']]['ok']:
                raise Problem('%s: its exe sites do not fit this tru.exe (%s): the plugin would refuse to patch' % (e['id'], gate_text(rows[e['id']])))
            elif e.get('compose'): r['composed'] = _compose(e, files, game)
            ready.append(r)
        except Problem as x:
            why = str(x)
        if why: (problems if e['id'] in explicit else notes).append(why if e['id'] in explicit else why + ' (default extra skipped)')
    return ready, notes, problems


# ------------------------------------------------------------------ registry (Windows; a fake one in the self test)
class WinRegistry:
    ROOTS = {'HKCU': 'HKEY_CURRENT_USER', 'HKLM': 'HKEY_LOCAL_MACHINE'}

    def _open(self, key, write=False):
        import winreg
        root, sub = key.split('\\', 1)
        h = getattr(winreg, self.ROOTS.get(root, root))
        return winreg.CreateKeyEx(h, sub, 0, winreg.KEY_ALL_ACCESS) if write else winreg.OpenKey(h, sub)

    def get(self, key, name):
        import winreg
        try:
            with self._open(key) as k: v, t = winreg.QueryValueEx(k, name)
        except OSError: return None
        return [v, t]

    def set(self, key, name, typ, value):
        import winreg
        t = getattr(winreg, typ) if isinstance(typ, str) else typ
        with self._open(key, True) as k: winreg.SetValueEx(k, name, 0, t, value)

    def delete(self, key, name):
        import winreg
        try:
            with self._open(key, True) as k: winreg.DeleteValue(k, name)
        except OSError: pass


def _registry(reg):
    return reg if reg is not None else (WinRegistry() if os.name == 'nt' else None)


# ------------------------------------------------------------------ install / verify / remove
def _free(p):
    """p, or p.1, p.2 ... when a file of that name is already there (two runs in the same second)"""
    n, q = 0, p
    while os.path.exists(q): n += 1; q = '%s.%d' % (p, n)
    return q


def _put(g, rel, data, entry, ts):
    """write one file under the game folder; a file already there (not ours) is kept as <name>.before_trudlcport_<ts>"""
    dst = os.path.join(g, rel)
    os.makedirs(os.path.dirname(dst) or g, exist_ok=True)
    if os.path.isfile(dst):
        bk = os.path.relpath(_free(os.path.join(g, rel + '.before_trudlcport_' + ts)), g).replace(os.sep, '/')
        os.rename(dst, os.path.join(g, bk)); entry['backups'][rel] = bk
    with open(dst, 'wb') as f: f.write(data)
    h = md5_file(dst)
    if h != hashlib.md5(data).hexdigest(): raise OSError('%s differs on disk after writing (antivirus?)' % rel)
    entry['files'][rel] = h


def check_data(ready, g):
    """--check for data extras: sources and converted inputs verified, nothing written. Returns problems."""
    I = _installer(); bad = []
    for r in ready:
        if kind(r['extra']) != 'data': continue
        with tempfile.TemporaryDirectory() as kit:
            _write_tree(kit, r['files'])
            I._init_worker(r['packs'], g, kit, os.path.join(kit, 'stage'), True)
            bad += [x['err'] for x in map(I._process_safe, r['todo']) if x['err']]
    return bad


def _write_tree(root, files):
    for rel, data in files.items():
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(data)


def install(g, rec, ready, ts, registry=None):
    """write the ready extras into the game folder and record them in rec['extras']; returns lines to print. An extra
    already in the record is removed first (its files renamed, backups and registry values put back)."""
    out = []
    rec.setdefault('extras', {})
    again = [r['extra']['id'] for r in ready if r['extra']['id'] in rec['extras']]
    if again: out += remove(g, rec, again, ts, registry)
    for r in ready:
        e = r['extra']
        entry = dict(title=e['title'], name=e['name'], version=e['version'], category=e['category'], kind=kind(e), commit=e['source']['commit'],
                     asset_sha256=r['sha256'], origin=r['origin'], time=ts, files={}, backups={}, registry=[])
        rec['extras'][e['id']] = entry               # recorded before writing: a failure half way is still restorable
        if kind(e) == 'data':
            I = _installer()
            with tempfile.TemporaryDirectory() as kit:
                _write_tree(kit, r['files'])
                stage = os.path.join(kit, 'stage')
                I._init_worker(r['packs'], g, kit, stage, False)
                for f in r['todo']:
                    x = I._process_safe(f)
                    if x['err']: raise OSError(x['err'])
                    _put(g, 'mods/' + f['rel'], open(os.path.join(stage, f['rel']), 'rb').read(), entry, ts)
        else:
            own = {os.path.basename(f) for f in e.get('files', [])}
            for name in sorted(own & set(r['files'])): _put(g, name, r['files'][name], entry, ts)
            for rel in sorted(r.get('composed', {})): _put(g, rel, r['composed'][rel], entry, ts)
        reg = _registry(registry)
        for v in e.get('registry', []):
            entry['registry'].append(dict(key=v['key'], name=v['name'], type=v['type'], value=v['value'], old=reg.get(v['key'], v['name'])))
            reg.set(v['key'], v['name'], v['type'], v['value'])
        out.append('extra "%s" (%s %s) installed (%d file%s%s; from %s)' % (e['title'], e['name'], e['version'], len(entry['files']), '' if len(entry['files']) == 1 else 's',
                   ', %d registry value%s' % (len(entry['registry']), '' if len(entry['registry']) == 1 else 's') if entry['registry'] else '', r['origin']))
    return out


def verify(g, rec, registry=None):
    bad = []
    for i, x in sorted(rec.get('extras', {}).items()):
        for rel, h in x['files'].items():
            p = os.path.join(g, rel)
            if not os.path.isfile(p): bad.append('missing: %s (extra %s)' % (rel, i))
            elif md5_file(p) != h: bad.append('changed: %s (extra %s)' % (rel, i))
        if x['registry']:
            reg = _registry(registry)
            for v in x['registry']:
                have = reg.get(v['key'], v['name']) if reg else None
                if have is None or have[0] != v['value']: bad.append('registry %s\\%s is not %r (extra %s)' % (v['key'], v['name'], v['value'], i))
    return bad


def remove(g, rec, ids, ts, registry=None):
    """take extras out: their files renamed to <name>.removed_<ts>, the files they replaced and the registry values they
    changed put back; the entries leave rec['extras']. Returns lines to print."""
    out = []
    for i in ids:
        x = rec.get('extras', {}).pop(i, None)
        if x is None: out.append('extra %s is not installed' % i); continue
        for rel in x['files']:
            p = os.path.join(g, rel)
            if os.path.isfile(p): os.rename(p, _free(p + '.removed_' + ts))
            bk = x['backups'].get(rel)
            if bk and os.path.isfile(os.path.join(g, bk)): os.rename(os.path.join(g, bk), p)
        reg = _registry(registry) if x['registry'] else None
        for v in reversed(x['registry']):
            if v['old'] is None: reg.delete(v['key'], v['name'])
            else: reg.set(v['key'], v['name'], v['old'][1], v['old'][0])
        out.append('extra "%s" removed (files renamed *.removed_%s%s)' % (x.get('title', x['name']), ts, ', registry values put back' if x['registry'] else ''))
    return out


# ------------------------------------------------------------------ list
def rows(extras, rec=None, exe_bytes=None, extras_dir=None, cache=CACHE, catalog=CATALOG):
    """one dict per extra for --list-extras and the wizard"""
    g = gate(exe_bytes, extras, catalog) if exe_bytes is not None else {}
    inst = (rec or {}).get('extras', {})
    out = []
    for e in extras:
        a = e['source'].get('asset')
        try:
            payload(e, extras_dir, cache, False); have = 'here'
        except Problem:
            have = None
        avail = ('release %s' % (e['source'].get('tag') or '?')) if a else ('local build' if have else 'no release yet')
        if a and have: avail += ' (here)'
        gt = '-' if kind(e) == 'data' or e['id'] not in g else gate_text(g[e['id']])
        out.append(dict(id=e['id'], title=e['title'], description=e['description'], name=e['name'], version=e['version'],
                        category=e['category'], kind=kind(e),
                        authors=', '.join(x['name'] for x in e['authors']), license=e.get('license', '?'),
                        default='on' if default_on(e) else 'off', available=avail, gate=gt,
                        installed=inst[e['id']]['version'] if e['id'] in inst else '', registry=bool(e.get('registry'))))
    return out


def format_rows(rs, allow_cheats=False):
    lines = []
    shown = [r for r in rs if r['category'] != 'cheat' or allow_cheats]
    for grp in GROUPS:
        part = [r for r in shown if r['category'] == grp]
        if not part: continue
        lines.append('%s%s' % (grp.upper(), ' (never on by default; they change the game\'s rules)' if grp == 'cheat' else ''))
        for r in part:
            lines.append('  %-30s default %-3s  %s' % (r['title'], r['default'], '[INSTALLED %s]' % r['installed'] if r['installed'] else ''))
            lines += ['      ' + ln for ln in textwrap.wrap(r['description'], 74)]
            lines.append('      by %s, licence %s | %s | gate %s%s | --extra %s' % (r['authors'], r['license'], r['available'], r['gate'],
                         ' | sets registry values' if r['registry'] else '', r['id']))
    hidden = len(rs) - len(shown)
    if hidden: lines.append('(%d cheat extra%s hidden: add --allow-cheats to show %s)' % (hidden, '' if hidden == 1 else 's', 'it' if hidden == 1 else 'them'))
    return lines


# ------------------------------------------------------------------ self test
def _manifest(i, cat='qol', default='off', sites=None, files=None, asset=None, **kw):
    m = {'id': i, 'name': 'Tru' + i.title(), 'version': '0.1', 'category': cat, 'default': default, 'license': 'MIT',
         'title': 'Demo ' + i, 'description': 'Demo extra %s for the self test.' % i,
         'authors': [{'name': 'someone', 'github': 'someone', 'role': 'code'}], 'exe': '-',
         'source': {'repo': 'https://github.com/someone/demo', 'commit': 'a' * 40, 'path': 'p', 'asset': asset, 'tag': 'v0.1' if asset else None},
         'files': files if files is not None else ['Tru%s.asi' % i.title(), 'Tru%s.ini' % i.title()],
         'registry': [], 'sites': sites if sites is not None else []}
    m.update(kw)
    return m


class FakeRegistry(dict):
    def get(self, key, name): return dict.get(self, (key, name))
    def set(self, key, name, typ, value): self[(key, name)] = [value, typ]
    def delete(self, key, name): self.pop((key, name), None)


def selftest():
    ec = _ec(); fails = []
    code = bytearray(0x100)
    code[0x10:0x15] = bytes.fromhex('e811223344'); code[0x40:0x42] = bytes.fromhex('7412')
    exe = ec._synthetic_pe(bytes(code))
    s_a = [{'va': '0x401010', 'len': 5, 'orig': 'e811223344', 'writes': True}]
    s_b = [{'va': '0x401040', 'len': 2, 'orig': '7412', 'writes': True}]
    s_c = [{'va': '0x401012', 'len': 1, 'orig': '22', 'writes': False}]          # guard under a's write: clash with a
    s_bad = [{'va': '0x401040', 'len': 2, 'orig': '7413', 'writes': True}]
    zipb = __import__('io').BytesIO()
    with zipfile.ZipFile(zipb, 'w') as z:
        z.writestr('TruRel/TruRel.asi', b'ASI-REL'); z.writestr('TruRel/TruRel.ini', b'[x]\n'); z.writestr('README.txt', b'r')
    zipb = zipb.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        folder, cache, local, g = (os.path.join(tmp, n) for n in ('extras', 'cache', 'local', 'game'))
        ms = [_manifest('lim', default='on', sites=s_b),                                   # default on, local build
              _manifest('rel', cat='parity', sites=s_a, asset={'name': 'TruRel.zip', 'sha256': sha256(zipb)}),
              _manifest('guard', cat='enhancement', sites=s_c),
              _manifest('cheaty', cat='cheat', sites=s_b[:0] + [{'va': '0x401000', 'len': 1, 'orig': '00', 'writes': True}]),
              _manifest('old', sites=s_bad),
              _manifest('dof', sites=[{'va': '0x401001', 'len': 1, 'orig': '00', 'writes': True}],
                        registry=[{'key': 'HKCU\\Software\\Demo', 'name': 'Dof', 'type': 'REG_DWORD', 'value': 1}])]
        for m in ms:
            os.makedirs(os.path.join(folder, m['id'])); json.dump(m, open(os.path.join(folder, m['id'], 'extra.json'), 'w'))
        os.makedirs(os.path.join(local, 'lim')); os.makedirs(os.path.join(local, 'old'))
        for n in ('TruLim.asi', 'TruLim.ini'): open(os.path.join(local, 'lim', n), 'wb').write(n.encode())
        for n in ('TruOld.asi', 'TruOld.ini'): open(os.path.join(local, 'old', n), 'wb').write(n.encode())
        for n in ('TruDof.asi', 'TruDof.ini'): open(os.path.join(local, n), 'wb').write(n.encode())
        os.makedirs(g); open(os.path.join(g, 'TruLim.ini'), 'wb').write(b'player ini')
        extras = load(folder, cache)
        ids = lambda xs: [x['id'] for x in xs]
        if ids(choose(extras)) != ['lim']: fails.append('only the default-on extra must be chosen by default')
        if ids(choose(extras, drop=['lim'])): fails.append('--no-extra must switch a default off')
        for want, why in ((['nope'], 'unknown'), (['cheaty'], 'cheat'), (['rel', 'guard'], 'clash')):
            try: choose(extras, want=want); fails.append('choose must refuse: ' + why)
            except Problem: pass
        if ids(choose(extras, want=['cheaty'], allow_cheats=True)) != ['cheaty', 'lim']: fails.append('--allow-cheats must allow a cheat')
        asked = []
        def dl(url): asked.append(url); return zipb
        ready, notes, probs = prepare(choose(extras, want=['rel']), ['rel'], exe, local, cache, True, dl, os_name='nt')
        if probs or ids([r['extra'] for r in ready]) != ['lim', 'rel'] or sorted(ready[1]['files']) != ['TruRel.asi', 'TruRel.ini']:
            fails.append('prepare: default local build + pinned download: %s %s' % (probs, notes))
        if asked != ['https://github.com/someone/demo/releases/download/v0.1/TruRel.zip']: fails.append('download URL: %s' % asked)
        if not os.path.isfile(os.path.join(cache, 'rel', 'a' * 40, 'TruRel.zip')): fails.append('a downloaded asset must be cached')
        _, _, probs = prepare(choose(extras, want=['rel']), ['rel'], exe, None, os.path.join(tmp, 'c2'), True, lambda u: zipb + b'x')
        if not any('SHA-256' in p for p in probs): fails.append('a wrong SHA-256 must be refused: %s' % probs)
        _, notes, probs = prepare(choose(extras), [], exe, None, os.path.join(tmp, 'c3'))
        if probs or not any('default extra skipped' in n for n in notes): fails.append('an unavailable default extra must be a note only')
        _, _, probs = prepare(choose(extras, want=['old'], drop=['lim']), ['old'], exe, local, cache)
        if not any('do not fit' in p for p in probs): fails.append('a gate failure must refuse the extra: %s' % probs)
        _, _, probs = prepare(choose(extras, want=['dof']), ['dof'], exe, local, cache, os_name='posix')
        if not any('registry' in p for p in probs): fails.append('registry extras must be refused off Windows')
        # install, verify, change, remove
        rec, reg = {}, FakeRegistry()
        ts = time.strftime('%Y%m%d_%H%M%S')
        ready_d, _, _ = prepare(choose(extras, want=['dof'], drop=['lim']), ['dof'], exe, local, cache, os_name='nt')
        install(g, rec, ready + ready_d, ts, reg)
        if sorted(rec['extras']) != ['dof', 'lim', 'rel'] or reg.get('HKCU\\Software\\Demo', 'Dof') != [1, 'REG_DWORD']:
            fails.append('install must record every extra and set the registry value')
        if rec['extras']['lim']['backups'] != {'TruLim.ini': 'TruLim.ini.before_trudlcport_' + ts}: fails.append('the player ini must be kept')
        if verify(g, rec, reg): fails.append('verify after install: %s' % verify(g, rec, reg))
        open(os.path.join(g, 'TruRel.asi'), 'ab').write(b'!'); reg.set('HKCU\\Software\\Demo', 'Dof', 'REG_DWORD', 0)
        if len(verify(g, rec, reg)) != 2: fails.append('verify must see a changed file and a changed registry value')
        remove(g, rec, ['lim', 'rel', 'dof'], ts + 'r', reg)
        left = sorted(f for f in os.listdir(g) if not f.endswith('.removed_' + ts + 'r'))
        if rec['extras'] or left != ['TruLim.ini'] or open(os.path.join(g, 'TruLim.ini'), 'rb').read() != b'player ini' or reg:
            fails.append('remove must put the folder and registry back: %s %s' % (left, dict(reg)))
        lines = format_rows(rows(extras, rec, exe, local, cache))
        if not any('hidden' in ln for ln in lines) or any('cheaty' in ln for ln in lines): fails.append('cheats must be hidden in the list')
        if not any('cheaty' in ln for ln in format_rows(rows(extras, rec, exe, local, cache), True)): fails.append('--allow-cheats must list cheats')
        fails += _selftest_data(tmp) + _selftest_compose(tmp, exe)
    for f in fails: print('FAIL', f)
    print('tru_extras selftest', 'FAIL' if fails else 'pass')
    return 1 if fails else 0


def _selftest_compose(tmp, exe):
    """a plugin extra with a picture: built from the player's files, installed, verified, removed; refused before writing
    when the game file is another one or the author's part is incomplete"""
    fails = []; A = _art(); ec = _ec()
    g, d = os.path.join(tmp, 'agame'), os.path.join(tmp, 'alocal'); os.makedirs(g); os.makedirs(os.path.join(d, 'art'))
    compose, author, _ = A.demo(g)
    e = _manifest('art', files=['TruArt.asi'], compose=compose, sites=[{'va': '0x401040', 'len': 2, 'orig': '7412', 'writes': True}])
    if ec.validate(e, 'art'): fails.append('compose manifest must be valid: %s' % ec.validate(e, 'art'))
    for part, bad in (('out', '../x.png'), ('out', 'C:/x.png'), ('out', 'tru.exe'), ('stock', 'nope')):
        c = json.loads(json.dumps(compose)); c['pictures'][0][part] = bad
        if not ec.validate(dict(e, compose=c), 'art'): fails.append('compose with %s = %s must be invalid' % (part, bad))
    for n, b in dict(author, **{'TruArt.asi': b'ASI'}).items(): open(os.path.join(d, 'art', n), 'wb').write(b)
    ready, _, probs = prepare([e], ['art'], exe, d, game=g)
    if probs or len(ready) != 1: return fails + ['compose prepare: %s' % probs]
    rec = {}; install(g, rec, ready, 'T')
    have = sorted(rec['extras']['art']['files'])
    if have != ['Demo/a.png', 'TruArt.asi'] or os.path.exists(os.path.join(g, 'a_strips.png')) or verify(g, rec): fails.append('compose install: %s' % have)
    open(os.path.join(g, 'Demo', 'a.png'), 'ab').write(b'!')
    if len(verify(g, rec)) != 1: fails.append('verify must see a changed picture')
    remove(g, rec, ['art'], 'R')
    if os.path.exists(os.path.join(g, 'Demo', 'a.png')) or os.path.exists(os.path.join(g, 'TruArt.asi')): fails.append('remove must take the picture out')
    c = json.loads(json.dumps(compose)); c['stock']['s']['md5'] = '0' * 32
    if not any('not the original' in p for p in prepare([dict(e, compose=c)], ['art'], exe, d, game=g)[2]): fails.append('another game file must be refused')
    os.rename(os.path.join(d, 'art', 'a_strips.png'), os.path.join(d, 'art', 'gone.png'))
    if not prepare([e], ['art'], exe, d, game=g)[2]: fails.append('missing strips must be refused')
    return fails


def _bigfile(path, entries, endian='>'):
    """tiny cdcEngine archive: {name: (spec, bytes)}, data at 2048-byte blocks"""
    I = _installer(); import struct
    names = sorted(entries); n = len(names)
    head = 4 + 4 * n + 16 * n; pos = (head + 2047) // 2048 * 2048; body = bytearray(); recs = []
    for nm in names:
        spec, b = entries[nm]; off = pos + len(body)
        recs.append((I.crc(nm), len(b), off >> 11, spec)); body += b + bytes(-len(b) % 2048)
    out = bytearray(struct.pack(endian + 'I', n))
    for r in recs: out += struct.pack(endian + 'I', r[0])
    for r in recs: out += struct.pack(endian + 'IIIi', r[1], r[2], r[3], 0)
    out += bytes(pos - len(out)); out += body
    open(path, 'wb').write(bytes(out))


def _selftest_data(tmp):
    """a data extra (kit + patches) rebuilt from a synthetic Xbox pack into mods/, with a missing second pack skipped"""
    fails = []
    try:
        import bsdiff4
    except ImportError:
        return ['bsdiff4 missing: the data extra part of the self test needs it']
    I = _installer()
    g, dlc, kit = (os.path.join(tmp, n) for n in ('dgame', 'ddlc', 'dkit'))
    for d in (g, os.path.join(dlc, 'Content', 'x'), os.path.join(kit, 'patches')): os.makedirs(d)
    _bigfile(os.path.join(g, 'patch.000'), {}, '<'); _bigfile(os.path.join(g, 'bigfile.000'), {}, '<')
    src = b'xbox costume k' * 50; new = b'pc costume k' * 60
    _bigfile(os.path.join(dlc, 'Content', 'x', 'pack1.000'), {'costume_k.drm': (0xffffffff, src)})
    open(os.path.join(kit, 'patches', 'k.bsdiff'), 'wb').write(bsdiff4.diff(src, new))
    md5 = lambda b: hashlib.md5(b).hexdigest()
    man = {'format': 3, 'build': 'costumes-test', 'files': [
        {'rel': 'dlc_costume_k.drm', 'md5': md5(new), 'mode': 'raw', 'aux': [], 'patch': 'patches/k.bsdiff', 'dlc': 'costumes',
         'source': {'kind': 'xbox', 'archive': 'pack1.000', 'name': 'costume_k.drm', 'spec': 0xffffffff, 'md5': md5(src)}},
        {'rel': 'dlc_costume_a.drm', 'md5': '0' * 32, 'mode': 'raw', 'aux': [], 'patch': 'patches/k.bsdiff', 'dlc': 'costumes',
         'source': {'kind': 'xbox', 'archive': 'pack2.000', 'name': 'costume_a.drm', 'spec': 0xffffffff, 'md5': '0' * 32}}]}
    json.dump(man, open(os.path.join(kit, 'manifest.json'), 'w'))
    e = _manifest('costumes', cat='parity', kind='data', files=['mods/dlc_costume_k.drm', 'mods/dlc_costume_a.drm'],
                  inputs=[{'pack': 'pack1.000', 'drm': ['dlc_costume_k.drm']}, {'pack': 'pack2.000', 'drm': ['dlc_costume_a.drm']}])
    ready, notes, probs = prepare([e], ['costumes'], None, os.path.join(tmp, 'dkit'), dlc=dlc)
    if probs or len(ready) != 1 or [f['rel'] for f in ready[0]['todo']] != ['dlc_costume_k.drm'] or not any('pack2.000' in n for n in notes):
        return fails + ['data extra prepare: %s %s' % (probs, notes)]
    if check_data(ready, g): fails.append('data extra --check: %s' % check_data(ready, g))
    rec = {}
    install(g, rec, ready, 'T')
    p = os.path.join(g, 'mods', 'dlc_costume_k.drm')
    if not os.path.isfile(p) or open(p, 'rb').read() != new or verify(g, rec): fails.append('data extra must be rebuilt into mods/')
    bad = dict(e, files=['mods/other.drm'])
    _, _, probs = prepare([bad], ['costumes'], None, os.path.join(tmp, 'dkit'), dlc=dlc)
    if not any('does not list' in p for p in probs): fails.append('a data kit writing an unlisted file must be refused')
    return fails


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(selftest())
    print(__doc__)
