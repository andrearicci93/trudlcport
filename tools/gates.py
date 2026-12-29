#!/usr/bin/env python3
"""gates.py - every data gate on a mods tree, in one go: each gate tool's own `scan` / `check`, file by file, in a few
worker processes, with every result kept until something it was made from changes.

A gate is one of the tools of GATES run read-only. Run one after another each of them unpacks the whole tree and its Xbox
originals again and first proves its rule on the base game again, although the base game never changes. Here
  - a worker loads the tools once and gives them the tree one DRM at a time (a folder of hard links with that DRM and the
    files of the tree that are no DRM), so a DRM and its Xbox original are unpacked once for all gates;
  - the base proofs and base tables (Gate.base) are kept on disk;
  - the output of a gate on a DRM is kept too: a tree that differs from an earlier one in nine files scans nine files.
The tools are not changed and do not know about this file; the parts are put together to the output of the whole run
(verify proves it for a tree).

  python -I tools/gates.py scan TREE [--only a,b] [--skip a,b] [--jobs N] [--out DIR] [--fresh] [--cache DIR]
        one line per gate; exit 0 = every gate is green, 1 = findings, 3 = a gate stopped with an error or nothing was judged. --out: the
        output of each gate as DIR/<gate>.txt; --fresh: nothing kept is used (what is found is kept)
  python -I tools/gates.py verify TREE [--only a,b] [--ref DIR]
        each gate also as its own process on the whole tree; exit 1 when exit code or output differ. --ref: a folder
        with such outputs (<gate>.txt, last line "exit N") instead of running them
  python -I tools/gates.py list
  python -I tools/gates.py selftest           the merging, the keys and the kept results on made-up data

What a kept result depends on (its key): the source of the tool and of every module of the repository it can import
(followed through the sources), the files of docs/data they name, the TRUDLC_* variables, size and time of the game archives, the DLC packs and
work/generic, and the content of the DRM and of the other tree files. A file read outside that list makes the result
"not kept" and is named. Kept results hold offsets and words of game files: they stay in the cache folder
(TRU_GATE_CACHE, default <local application data>/tru-gates), never in the repository. It keeps up to 5 GB of base results; a run
needs 3 GB of free disk space.
"""
import ast, collections, contextlib, glob, hashlib, io, json, os, pickle, re, shutil, sqlite3, subprocess, sys, tempfile
import threading, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import diskdict
VERSION = 1                       # part of every key: raise it when the way results are made or stored changes


# ---------------------------------------------------------------------------------------------------- the gates
class Gate:
    """name; module; mode ('scan' / 'check' / '' = the tree is the only argument); names: the tool takes --names;
    files: only these DRMs, together in one folder; context: DRMs of the tree the tool reads next to the one it judges;
    single: the DRM is given as a file, not as a folder; base: functions of the module that depend on the base game only,
    with the argument tuples to work out first; total: patterns of summary lines whose numbers are added;
    once: patterns of lines that say the same for every DRM; labels: summary lines are "  label   number";
    empty: output of a DRM the gate has nothing to say about, where the tool itself reports an error because the whole
    tree had none; counters: Counters of the module that a run prints and that start at 0 in a new process;
    state: dicts of the module that its base functions fill besides their result; big: base functions whose result stays on
    the disk (diskdict)"""
    def __init__(self, name, module, mode='scan', names=False, files=None, context=(), single=False, base=(), total=(),
                 once=(), labels=False, empty=None, counters=(), state=(), big=()):
        self.name, self.module, self.mode, self.names, self.files, self.context = name, module, mode, names, files, tuple(context)
        self.single, self.base, self.total, self.once, self.labels, self.empty = single, tuple(base), tuple(total), tuple(once), labels, empty
        self.counters, self.state, self.big = tuple(counters), tuple(state), tuple(big)

    def argv(self, tree, rel):
        a = ([self.mode] if self.mode else []) + [os.path.join(tree, rel) if self.single else tree]
        return a + (['--names', rel] if self.names else [])

    def whole(self, tree):
        """the arguments of the usual run on the whole tree"""
        a = [self.mode] if self.mode else []
        return a + (sorted(p.replace('\\', '/') for p in glob.glob(glob.escape(tree) + '/*.drm')) if self.single else [tree])


NOSRC = r'(?s).*(no (unit )?DRM( with uidebugtext members)? found its Xbox (original|source)|0 of [01] DRM\(s\) (with an uber block )?found their Xbox original)'
P = 'proven'
GATES = [
    Gate('uber', 'uber_record_order_fix', base=[(P, ())], empty=NOSRC),
    Gate('castmember', 'script_cast_member_fix', 'check', single=True, base=[(P, ())], once=['^member base proof'],
         total=[r'^files \d+, words']),
    Gate('halfswap', 'halfswap_value_fix', base=[(P, ())], empty=NOSRC),
    Gate('markup', 'markup_poly_fix', base=[(P, ())], total=['^compared: '], empty=NOSRC, counters=['STATS']),
    Gate('typed', 'typed_family_fix', empty=NOSRC,
         base=[(P, ('basecopy',)), (P, ('introtyped',)), (P, ('uberact',)), (P, ('plexswitch',)), ('uberact_table', ()),
               ('intro_table', ()), ('path_table', ()), ('pc_content_count', ()), ('l7_levels', ())], big=['path_table']),
    Gate('playerchart', 'dlc2_player_chart_fix', base=[(P, ('ids',)), (P, ('translist',))], once=['^PC object list'], empty=NOSRC),
    Gate('generalbank', 'generalbank_tu_data_fix', files=['generalbank.drm'],
         base=[(P, ('inputmap',)), (P, ('playerlist',)), (P, ('tailoring',)), (P, ('camera',))]),
    Gate('particle', 'particle_light_bytes_fix', base=[('objrec_calibrate', ()), (P, ('objrec',)), (P, ('unitlight',))], empty=NOSRC),
    Gate('waveid', 'soundplex_wave_id_fix', base=[(P, ())]),
    Gate('waveclash', 'wave_number_clash_fix', total=[r'^files \d+ wrong']),
    Gate('mapmesh', 'map_mesh_fix', 'check', empty=r"FAIL: .* \{('no_xbox': 1)?\}\s*$"),
    Gate('melee', 'melee_link_record_fix'),
    Gate('watervol', 'watervolume_ids', 'check', total=[r'^volumes \d+ in', r'^\d+ word\(s\) to set']),
    Gate('eventlists', 'object_event_lists_fix', base=[('tables', ()), (P, ('eventlist',)), (P, ('animfx',))], empty=NOSRC),
    Gate('thrallext', 'thrall_extension_fix', base=[(P, ('ext',)), (P, ('ownerid',)), (P, ('move',))], empty=NOSRC),
    Gate('chunkowner', 'chunkdoll_owner_fix', base=[(P, ())], empty=NOSRC),
    Gate('unitid', 'unit_intro_id_fix', base=[(P, (('waterlink', 'unitid', 'intro70'),))], empty=NOSRC),
    Gate('uidebug', 'uidebugtext_fix', empty=NOSRC),
    Gate('texcount', 'texlist_count_fix', total=['^texcount: ']),
    Gate('uitextid', 'uitext_id_fix', names=True, context=['generalbank.drm'], total=[r'^uitextid: \d+ DRMs'], labels=True, empty=NOSRC),
    Gate('uiinit', 'ui_init_fix', labels=True, base=[('learn', ())], state=['LOC_PC', 'REAUTH_POS', 'REAUTH']),
    Gate('textinit', 'ui_text_init_scan', '', total=[r'^files \d+ sections']),
    Gate('rottarget', 'rottarget_fix', labels=True),
    Gate('jumpflags', 'jump_flags_fix', labels=True),
    Gate('symplace', 'symbol_placeholder_fix', labels=True),
    Gate('reclist', 'model_reclist_stride_fix', labels=True),
    Gate('indexword', 'record_index_word_fix', labels=True),
    Gate('seqrepeat', 'soundplex_sequence_fix'),
    Gate('ring', 'rule_owned', 'check', files=['dlc1_ei_grapple_wall.drm', 'dlc1_ei_grapple_ceiling.drm']),
    Gate('modelpoint', 'model_point_words_fix', labels=True),
    Gate('look', 'look_material_fix', labels=True),
    Gate('eitr', 'eitr_shader_fix', files=['co_dlc2_goo.drm'], labels=True),
    Gate('recwords', 'record_words_fix', base=[('Evidence', ())], total=[r'^\d+ files read'], empty=r'(?ms).*^0 files read'),
]


# ---------------------------------------------------------------------------------------------------- merging
INTS = re.compile(r'(?<![\w.+#-])\d+(?![\w.])')
DICT = re.compile(r'^(.*?)(\{.*\})(.*)$')
DICT_LINE = ('TOTAL', 'Xbox source packs', 'scan: ', 'ok: ', 'FAIL: ', 'wrong words per rule')
LABEL = re.compile(r'^ {2,3}(\S.*?) +(\d+)$')
RULE = re.compile(r'^rule \S+ +\d+ words|^scan: \d+ (unit )?DRMs')
VERDICT = re.compile(r'^scan: ')
TREE = '<tree>'                   # stands for the folder of the tree in kept results: the same DRM is found again in another tree
BRACES = re.compile(r'\{[^{}]*\}')
NAMED = re.compile(r'\(((?:[A-Za-z][\w:]* \d+(?:, )?)+|none|)\)')


def _counts(s):
    try: d = ast.literal_eval(s)
    except (ValueError, SyntaxError): return None
    return d if isinstance(d, dict) and all(isinstance(v, int) for v in d.values()) else None


def classify(line, g):
    """(kind, key, value) of one output line; kind detail (kept as it is), once, dict, label, total, named, verdict"""
    if any(re.search(p, line) for p in g.once): return 'once', line, None
    m = DICT.match(line)
    if m and line.startswith(DICT_LINE):
        d = _counts(m.group(2))
        w = re.match('ok|FAIL', line)         # 'ok: TREE {..}' of one DRM and 'FAIL: TREE {..}' of the next are one line
        if d is not None: return 'dict', m.group(1)[w.end():] if w else m.group(1), (d, m.group(3), w.group() if w else '')
    if RULE.match(line) or any(re.search(p, line) for p in g.total): return 'total', None, line
    m = re.match(r'^(  blk\+0x\w+: )(.*)$', line)
    if m: return 'named', m.group(1), m.group(2)
    if re.match(r'^wrong words per rule: -$', line): return 'dict', line[:-1], ({}, '', '')       # the tool's word for {}
    if VERDICT.match(line): return 'verdict', line.split(':')[0], line
    m = LABEL.match(line) if g.labels else None
    if m: return 'label', re.sub(' +', ' ', m.group(1)), int(m.group(2))
    return 'detail', None, line


def _add(dicts):
    out = {}
    for d in dicts:
        for k, n in d.items(): out[k] = out.get(k, 0) + n
    return out


def _names(text):
    """'ok 13, unchecked 2' -> Counter"""
    c = collections.Counter()
    for q in text.split(', '):
        m = re.match(r'^(.+?) (\d+)$', q)
        if m: c[m.group(1)] += int(m.group(2))
    return c


def _form(line): return INTS.sub('#', NAMED.sub('()', BRACES.sub('{}', line)))


def _add_total(lines):
    """summary lines of one form -> one line with the numbers added; a list of named counts in brackets, '(ok 3, stop 1)'
    or '(none)', and dicts of counts are added by name"""
    if len({_form(l) for l in lines}) != 1: raise ValueError('summary lines of different forms: %s' % sorted({_form(l) for l in lines})[:3])
    tail, dicts = None, [[_counts(b) for b in BRACES.findall(l)] for l in lines]
    if any(None in d for d in dicts): raise ValueError('no counts in %s' % lines[0])
    lines = [BRACES.sub('{}', l) for l in lines]; dicts = [str(_add(col)) for col in zip(*dicts)]
    if all(NAMED.search(l) for l in lines):
        tot = collections.Counter()
        for l in lines: tot.update(_names(NAMED.search(l).group(1)))
        tail = '(%s)' % (', '.join('%s %d' % kv for kv in sorted(tot.items())) or 'none')
        lines = [NAMED.sub('()', l) for l in lines]
    nums = iter([sum(int(v) for v in col) for col in zip(*(INTS.findall(l) for l in lines))])
    out = INTS.sub(lambda m: str(next(nums)), lines[0])
    for d in dicts: out = out.replace('{}', d.replace('{}', '{ }'), 1)
    return (out if tail is None else out.replace('()', tail)).replace('{ }', '{}')


def merge(parts, g):
    """the outputs of a gate on every DRM, in tree order -> the output of one run on the whole tree"""
    detail, once, order, bag = [], [], [], collections.defaultdict(list)
    for text in parts:
        nth = collections.Counter()
        for line in text.splitlines():
            kind, key, val = classify(line, g)
            if kind == 'detail': detail.append(line); continue
            if kind == 'once':
                if line not in once: once.append(line)
                continue
            if kind == 'total': f = _form(line); key = (f, nth[f]); nth[f] += 1        # the n-th summary line of its form
            if (kind, key) not in bag: order.append((kind, key))
            bag[kind, key].append(val)
    out, labels = [], []
    for kind, key in order:
        v = bag[kind, key]
        if kind == 'dict':
            tot = _add(q[0] for q in v)
            tails = [q[1] for q in v]; tails = [t for t in tails if 'FAIL' in t] or tails[:1]          # ' -> FAIL (3 words wrong)'
            out.append(max((q[2] for q in v), key=('', 'ok', 'FAIL').index) + key + (str(tot) if tot or not key.startswith('wrong words') else '-') + _add_total(tails))
        elif kind == 'total': out.append(_add_total(v))
        elif kind == 'named':
            c = collections.Counter()
            for q in v: c.update(_names(q))
            out.append(key + (', '.join('%s %d' % kv for kv in sorted(c.items())) or 'none'))
        elif kind == 'verdict' and any('file(s) to fix' in q for q in v): out.append('scan: %d file(s) to fix' % sum(int(q.split()[1]) for q in v if 'file(s)' in q))
        elif kind == 'verdict': out.append(next((q for q in v if not q.endswith((': ok', ': -'))), v[0]))
        else: labels.append((key, sum(v)))
    return '\n'.join(once + detail + out + ['  %-60s %d' % kv for kv in sorted(labels)])


def canon(text, g, tree=''):
    """output -> comparable form: its lines without their order and column widths, summaries without zero counts"""
    out = collections.Counter()
    for t in (tree, tree.replace('/', '\\'), tree.replace('\\', '/')):
        if t: text = text.replace(t, TREE)
    for line in text.splitlines():
        kind, key, val = classify(line, g)
        if kind == 'dict': out['dict', key, tuple(sorted((str(k), v) for k, v in val[0].items() if v)), val[1:]] += 1
        elif kind == 'label': out[kind, key, val] += 1
        else:
            if kind == 'total': line = BRACES.sub(lambda m: str(sorted((k, v) for k, v in (_counts(m.group()) or {'?': m.group()}).items() if v)), line)
            out[re.sub(r'[\\/]+', '/', line.rstrip())] += 1
    return out


# ---------------------------------------------------------------------------------------------------- keys
def sha(*parts):
    h = hashlib.sha256()
    for p in parts:
        b = p if isinstance(p, bytes) else repr(p).encode(); h.update(b'%d:' % len(b)); h.update(b)
    return h.hexdigest()[:40]


_SRC, _IMP, _CLO, _KEY = {}, {}, {}, {}


def sources():
    """{module name: [files]} of the Python files a tool can import"""
    if not _SRC:
        for d in ('tools', 'scripts', 'work/ws'):
            for r, ds, fs in os.walk(os.path.join(REPO, d)):
                ds[:] = [x for x in ds if x not in ('__pycache__', 'venv', 'pr_watch', 'baseline')]
                for f in fs:
                    if f.endswith('.py'): _SRC.setdefault(f[:-3], []).append(os.path.join(r, f))
    return _SRC


def imports(path):
    """(md5, names, (text, words)) of a source: imported modules and the string arguments that can name one (_require('x'), __import__)"""
    if path not in _IMP:
        with open(path, 'rb') as f: b = f.read()
        names, text = set(), b.decode('utf-8', 'replace')
        try:
            for n in ast.walk(ast.parse(b)):
                if isinstance(n, ast.Import): names |= {a.name.split('.')[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module: names.add(n.module.split('.')[0])
                elif isinstance(n, ast.Call) and re.search('import|require|load', ast.unparse(n.func)):
                    names |= {a.value for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.isidentifier()}
        except SyntaxError: pass
        _IMP[path] = hashlib.md5(b.replace(b'\r\n', b'\n')).hexdigest(), names, (text, set(re.findall(r'\w+', text)))
    return _IMP[path]


def closure(module):
    """{file: md5} of the module and everything of the repository it can import"""
    if module not in _CLO:
        S = sources(); todo = list(S.get(module, ())); out = {}
        if not todo: raise SystemExit('gates: tools/%s.py is missing' % module)
        while todo:
            p = todo.pop()
            if p in out: continue
            out[p], names, _ = imports(p)
            for n in names:                   # the file next to the importer or in tools/ comes first, as on sys.path; else all
                fs = S.get(n, ()); near = [q for q in fs if os.path.dirname(q) in (os.path.dirname(p), HERE)]
                todo += near or fs
        _CLO[module] = out
    return _CLO[module]


def code_key(module):
    """key of the sources and the data files of the repository a module depends on"""
    if module not in _KEY:
        fs = {**closure(module), **data_files(module)}
        _KEY[module] = sha(*(x for q in sorted((os.path.relpath(p, REPO).replace('\\', '/'), m) for p, m in fs.items()) for x in q))
    return _KEY[module]


def input_files():
    """(files known by size and time: game archives, packs, work/generic, name lists; files known by content: docs/data and
    the data next to the shader modules of work/ws)"""
    import locals as LC, convert_dlc as CD
    from names import L
    big, dirs = set(), [os.path.join(REPO, 'work', 'generic'), L, os.environ.get('TRUDLC_LOCMAP') or '']
    for p in [v[0] for v in LC.SRC.values()] + [CD.R + p for p in CD.PACKS]: big.update(glob.glob(glob.escape(p[:-4]) + '.[0-9][0-9][0-9]'))
    for k in ('TRUDLC_XBOX_DLC_DIR', 'TRUDLC_XBOX_GAME_DIR', 'TRUDLC_GAME_DIR'):
        if os.environ.get(k): big.update(glob.glob(glob.escape(os.environ[k]) + '/**/*.[0-9][0-9][0-9]', recursive=True))
    for d in dirs:
        if d and os.path.isdir(d): big.update(q for q in glob.glob(glob.escape(d) + '/**/*', recursive=True) if os.path.isfile(q))
    small = glob.glob(os.path.join(glob.escape(REPO), 'docs', 'data', '**', '*'), recursive=True)
    for d in ('shader4', 'xenos'): small += [q for q in glob.glob(os.path.join(glob.escape(REPO), 'work', 'ws', d, '*')) if not q.endswith('.py')]
    return sorted(big), sorted(q for q in small if os.path.isfile(q))


def _real(p): return os.path.normcase(os.path.realpath(p))


_SMALL = []


def data_files(module):
    """{file: md5} of the data files of the repository whose name without its ending stands in a source of the
    closure of the module. A file read although no source names it is reported by the worker and the result not kept"""
    if not _SMALL:
        for p in input_files()[1]:
            with open(p, 'rb') as f: _SMALL.append((p, os.path.basename(p).split('.')[0], hashlib.md5(f.read().replace(b'\r\n', b'\n')).hexdigest()))
    src = [imports(p)[2] for p in closure(module)]
    return {p: m for p, n, m in _SMALL if any(n in words if n.isidentifier() else n in text for text, words in src)}


def world_key():
    """(key, the files it covers) of the inputs shared by all gates: size and time of the big ones"""
    big = input_files()[0]; h = [VERSION, sys.version_info[:2]]; cover = set()
    for p in big:
        st = os.stat(p); h += [os.path.basename(p), st.st_size, st.st_mtime_ns]; cover.add(_real(p))
    return sha(*h, *sorted((k, v) for k, v in os.environ.items() if k.startswith('TRUDLC_'))), cover


# ---------------------------------------------------------------------------------------------------- kept results
def cache_dir(d=None):
    d = d or os.environ.get('TRU_GATE_CACHE') or os.path.join(os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.cache'), 'tru-gates')
    os.makedirs(os.path.join(d, 'base'), exist_ok=True); os.makedirs(os.path.join(d, 'views'), exist_ok=True)
    return d


KEEP_MB, FREE_MB = 5000, 3000      # base results kept (least recently used go first); free disk space a run needs


def trim(d, keep=KEEP_MB, need=FREE_MB, free=None):
    """drop base results of old code until `keep` MB are left, never one used in the last hour; stop when the disk is full"""
    old, now = [], time.time()
    for f in os.scandir(os.path.join(d, 'base')):
        with contextlib.suppress(OSError): st = f.stat(); old.append((st.st_atime, st.st_size / 1e6, f.path))
    total = sum(x[1] for x in old)
    for t, mb, p in sorted(old):
        if total <= keep or t > now - 3600: break
        with contextlib.suppress(OSError): os.remove(p); total -= mb
    free = shutil.disk_usage(d).free / 1e6 if free is None else free
    if free < need: raise SystemExit('gates: %.0f MB free on the disk of %s, a run needs %d' % (free, d, need))


class Kept:
    """results.db: results (key -> exit code, output) and the md5 of files by path, size and time"""
    def __init__(self, d):
        self.db = sqlite3.connect(os.path.join(d, 'results.db'), timeout=60)
        self.db.executescript('pragma journal_mode=wal; pragma synchronous=off;'
                              'create table if not exists res(k text primary key, rc int, out blob, t real) without rowid;'
                              'create table if not exists md5(p text primary key, size int, mtime int, md5 text) without rowid;')

    def get(self, k):
        r = self.db.execute('select rc, out from res where k=?', (k,)).fetchone()
        return None if r is None else (r[0], r[1].decode('utf-8'))

    def put(self, k, rc, out):
        self.db.execute('insert or replace into res values(?,?,?,?)', (k, rc, out.encode('utf-8', 'replace'), time.time()))

    def md5s(self, paths):
        """{path: md5}, read only when size or time changed"""
        out, todo = {}, []
        for p in paths:
            st = os.stat(p); q = _real(p)
            r = self.db.execute('select size, mtime, md5 from md5 where p=?', (q,)).fetchone()
            if r and r[:2] == (st.st_size, st.st_mtime_ns): out[p] = r[2]
            else: todo.append((p, q, st))
        def one(a):
            h = hashlib.md5()
            with open(a[0], 'rb') as f:
                for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
            return a, h.hexdigest()
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(4) as ex:
            for (p, q, st), m in ex.map(one, todo):
                out[p] = m; self.db.execute('insert or replace into md5 values(?,?,?,?)', (q, st.st_size, st.st_mtime_ns, m))
        self.db.commit()
        return out


# ---------------------------------------------------------------------------------------------------- base proofs / tables
def _plain(x): return x is None or isinstance(x, (str, int, bool)) or isinstance(x, (tuple, list)) and all(_plain(q) for q in x)


class Base:
    """keeps the results of functions that depend on the base game and the code only: <cache>/base/<key>.pkl;
    since: older files do not count (--fresh)"""
    def __init__(self, d, world, since=0):
        self.d, self.world, self.since, self.mem = os.path.join(d, 'base'), world, since, {}

    def path(self, module, fn, args):
        return os.path.join(self.d, '%s.%s.%s.pkl' % (module, fn, sha(self.world, code_key(module), fn, args)))

    def has(self, p): return os.path.exists(p) and os.path.getmtime(p) >= self.since

    def get(self, module, fn, args, make): return self.at(self.path(module, fn, args), lambda p: diskdict.dump(make(*args), p))

    def at(self, p, write):
        """what is kept at p; write(p) makes it when it is not there"""
        lock = p + '.lock'; t0 = time.time()
        if p in self.mem: return self.mem[p]
        while not self.has(p):
            try: os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            except OSError:                   # another worker makes it: wait for the result (a lock of a dead run: 30 min)
                if time.time() - t0 > 1800:
                    with contextlib.suppress(OSError): os.remove(lock)
                time.sleep(0.2); continue
            try: write(p)
            finally:
                with contextlib.suppress(OSError): os.remove(lock)
        with contextlib.suppress(OSError): os.utime(p, (time.time(), os.path.getmtime(p)))       # last use, for trim
        self.mem[p] = diskdict.load(p); return self.mem[p]

    def stores(self):
        """generic_store.load / generic_cache.load_pairs give the same content from the disk instead of the whole pickle"""
        import generic_cache as GC, generic_store as GS
        def copy(src, write):             # known by size and time of the pickle: no code takes part
            def kept():
                st = os.stat(src); n = '%s.%s.pkl' % (os.path.basename(src), sha(VERSION, st.st_size, st.st_mtime_ns))
                return self.at(os.path.join(self.d, n), write)
            return kept
        def small(src):
            def write(p):
                with open(src, 'rb') as f: diskdict.dump(pickle.load(f), p)
            return write
        GS.load = copy(GS.STORE, small(GS.STORE)); base = copy(GC.OUT, lambda p: diskdict.convert(GC.OUT, p)); more = copy(GC.PATCH_OUT, small(GC.PATCH_OUT))
        GC.load_pairs = lambda patch=True: collections.ChainMap(more(), base()) if patch and os.path.exists(GC.PATCH_OUT) else base()

    def install(self, g, M):
        """the functions of g.base in the loaded tool M answer from the kept results"""
        done = {}
        for fn in sorted({f for f, _ in g.base}):
            real = getattr(M, fn)
            if fn == 'Evidence': self._evidence(g, M, real); continue
            def kept(*a, _f=fn, _r=real, **k):
                if k or not all(_plain(x) for x in a): return _r(*a, **k)
                a = tuple(tuple(x) if isinstance(x, list) else x for x in a); k = (g.module, _f, a)
                if k in done: return done[k]
                if _f in g.big: done[k] = self.get(*k, _r); return done[k]
                b = self.get(*k, lambda *q: pickle.dumps((_r(*q), {n: getattr(M, n) for n in g.state}), 4))
                done[k], state = pickle.loads(b)
                for n, v in state.items(): getattr(M, n).clear(); getattr(M, n).update(v)
                return done[k]
            setattr(M, fn, kept)

    def _evidence(self, g, M, cls):
        """record_words_fix fills one Evidence from every base table before it scans: keep what fills it"""
        tables, one = M.base_tables, []
        def make():
            ev = cls(); files = M.Files(None, None, None)
            for n, t, pc in tables(files, M.base_names()): ev.add(t, pc)
            return pickle.dumps(ev.fields, 4)            # small, and asked for every word: not left on the disk
        def filled():
            if not one: one.append(cls()); one[0].fields = pickle.loads(self.get(g.module, 'Evidence', (), make))
            return one[0]
        M.Evidence = filled
        M.base_tables = lambda files, names: ()


# ---------------------------------------------------------------------------------------------------- a worker
class Worker:
    def __init__(self, cache, world, cover, tree, since):
        self.cover, self.tree, self.cache = cover, os.path.abspath(tree), _real(cache)
        self.base, self.mods, self.odd, self.held, self.busy = Base(cache, world, since), {}, set(), [], False
        self.data, self.early = {}, set(); self.base.stores()
        self.tmp = tempfile.mkdtemp(prefix='w%d_' % os.getpid(), dir=os.path.join(cache, 'views')); self.view = os.path.join(self.tmp, 'mods')
        self.fine = tuple(os.path.normcase(p) for p in {sys.prefix, sys.base_prefix, os.environ.get('SystemRoot', '/usr')})
        self.others, self.mine = False, frozenset()
        sys.addaudithook(self._opened)

    def _opened(self, ev, a):
        """while a gate runs: a file it opens must be one its key covers; it must not write"""
        if ev != 'open' or not self.busy or not isinstance(a[0], str): return
        p, mode = a[0], a[1]; q = os.path.normcase(os.path.abspath(p))
        if q in self.cover or q in self.mine or q.startswith(self.fine) or q.endswith(('.py', '.pyc')) or q == os.path.normcase(os.devnull): return
        self.busy = False
        try: r = _real(p)
        finally: self.busy = True
        if r in self.cover or r in self.mine or r.startswith(self.cache): return
        if isinstance(mode, str) and any(c in mode for c in 'wax+'): raise PermissionError('a gate must not write: %s' % p)
        if os.path.isfile(p): self.odd.add(p)

    def module(self, g):
        if g.module not in self.mods:
            import importlib
            self.data[g.module] = frozenset(_real(p) for p in data_files(g.module)); self.mine, self.odd, self.busy = self.data[g.module], set(), True
            try: M = importlib.import_module(g.module)
            finally: self.busy = False
            self.early |= self.odd            # read by a module that other gates may share: counts for all of them
            self.base.install(g, M); self.mods[g.module] = M
        self.mine = self.data[g.module]
        return self.mods[g.module]

    def show(self, rels, others):
        """the folder with only these DRMs (and the files of the tree that are no DRM)"""
        if not self.others:
            os.makedirs(self.view, exist_ok=True); self.others = True
            for r in others: _link(os.path.join(self.tree, r), os.path.join(self.view, r))
        if rels == self.held: return
        for r in self.held: _unlink(os.path.join(self.view, r))
        self.held = []
        for r in rels: _link(os.path.join(self.tree, r), os.path.join(self.view, r)); self.held.append(r)

    def run(self, g, rel, others, tree_name):
        """-> (exit code, output, files read that no key covers); exit code 3 = the tool stopped with an error"""
        buf = io.StringIO(); rc = 3
        try:
            M = self.module(g); self.odd = set()
            self.show(list(g.files or dict.fromkeys(g.context + (rel,))), others)
            for c in g.counters: getattr(M, c).clear()
            self.busy = True
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try: rc = M.main(g.argv(self.view, rel)); rc = 0 if rc is None else int(rc)
                except SystemExit as e:
                    if isinstance(e.code, str): print(e.code)
                    rc = 3 if isinstance(e.code, str) else e.code or 0
        except Exception: buf.write(traceback.format_exc()); rc = 3
        finally: self.busy = False
        out = buf.getvalue()
        for a in (self.view, self.view.replace('\\', '/')): out = out.replace(a, tree_name)
        return rc, out, sorted(self.odd | self.early)

    def warm(self, g):
        """work out the base results of a gate -> (error or None, modules of the repository its key does not cover)"""
        try:
            M = self.module(g); self.odd, self.busy = set(), True
            with contextlib.redirect_stdout(io.StringIO()):
                for fn, a in g.base: getattr(M, fn)(*a)
        except (Exception, SystemExit): return traceback.format_exc(), []
        finally: self.busy = False
        known = {os.path.normcase(p) for m in (g.module, 'gates') for p in closure(m)}
        used = [os.path.abspath(m.__file__) for m in list(sys.modules.values()) if getattr(m, '__file__', None)]
        return None, sorted(self.odd | self.early) + [p for p in used if os.path.normcase(p).startswith(os.path.normcase(REPO) + os.sep) and p.endswith('.py')
                      and os.path.normcase(p) not in known]


def _link(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try: os.link(src, dst)
    except OSError: shutil.copyfile(src, dst)


def _unlink(p):
    """remove one name of a file. A baseline file is read-only, which os.remove refuses on Windows, and the attribute belongs
    to the file, not to the name: clearing it would unprotect the baseline. So the name is deleted with the flag that
    ignores the attribute (Windows 10 1809 and later)"""
    try: return os.remove(p)
    except PermissionError:
        if os.name != 'nt': raise
    import ctypes as C, ctypes.wintypes as W
    k = C.WinDLL('kernel32', use_last_error=True); k.CreateFileW.restype = W.HANDLE
    h = k.CreateFileW(C.c_wchar_p(os.path.abspath(p)), 0x10000, 7, None, 3, 0x200000, None)      # DELETE; share all; open existing
    if h == W.HANDLE(-1).value: raise C.WinError(C.get_last_error())
    flags = W.DWORD(0x1 | 0x2 | 0x10)                # delete, at once, although read-only
    done, err = k.SetFileInformationByHandle(W.HANDLE(h), 21, C.byref(flags), 4), C.get_last_error()
    k.CloseHandle(W.HANDLE(h))
    if not done: raise C.WinError(err)


def _rmview(d):
    for r, ds, fs in os.walk(d, topdown=False):
        with contextlib.suppress(OSError):
            for f in fs: _unlink(os.path.join(r, f))
            os.rmdir(r)


def used_mb():
    """memory this process has committed, in MB (0 = unknown)"""
    if os.name != 'nt':
        try:
            with open(os.path.join(os.sep, 'proc', 'self', 'statm')) as f: return int(f.read().split()[1]) * 4096 / 1e6
        except OSError: return 0
    import ctypes as C, ctypes.wintypes as W
    class M(C.Structure): _fields_ = [('cb', W.DWORD), ('pf', W.DWORD)] + [(n, C.c_size_t) for n in ('peak', 'ws', 'a', 'b', 'c', 'd', 'commit', 'pc')]
    m = M(); m.cb = C.sizeof(m); k = C.WinDLL('kernel32'); k.GetCurrentProcess.restype = W.HANDLE
    C.WinDLL('psapi').GetProcessMemoryInfo(W.HANDLE(k.GetCurrentProcess()), C.byref(m), m.cb)
    return m.commit / 1e6


def free_mb():
    if os.name == 'nt':
        import ctypes as C
        class S(C.Structure): _fields_ = [('n', C.c_ulong), ('load', C.c_ulong)] + [(x, C.c_ulonglong) for x in ('tot', 'avail', 'tp', 'ap', 'tv', 'av', 'ext')]
        s = S(); s.n = C.sizeof(s); C.windll.kernel32.GlobalMemoryStatusEx(C.byref(s)); return s.avail / 1e6
    try: return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 1e6
    except (ValueError, OSError): return 4000


LIMIT_MB = 1100                    # a worker above this is replaced by a new one


def serve():
    """worker process: one pickled job per line on stdin (hex), one pickled answer per line on stdout"""
    out = sys.stdout.buffer; sys.stdout = sys.stderr
    def say(*o): out.write(pickle.dumps(o + (used_mb(),)).hex().encode() + b'\n'); out.flush()
    W = Worker(**pickle.loads(bytes.fromhex(sys.stdin.readline()))); G = {g.name: g for g in GATES}
    try:
        for line in sys.stdin:
            job = pickle.loads(bytes.fromhex(line)); t = time.time()
            if job[0] == 'warm': r = W.warm(G[job[1]]); say('warm', job[1], *r, time.time() - t); continue
            _, rel, names, others, tree_name = job; res = []
            for n in names:
                t = time.time(); r = W.run(G[n], rel, others, tree_name); res.append((n, *r, time.time() - t))
            say('scan', rel, res)
    finally: _rmview(W.tmp)


class Pool:
    """worker processes that take jobs one at a time; a worker that grew above LIMIT_MB is replaced (once: after each job)"""
    def __init__(self, n, init, once=False): self.n, self.init, self.once = n, pickle.dumps(init).hex().encode() + b'\n', once

    def _start(self):
        p = subprocess.Popen([sys.executable, '-I', '-B', os.path.abspath(__file__), '--serve'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             env=dict(os.environ, TRU_THREADS=os.environ.get('TRU_THREADS', '2')))
        p.stdin.write(self.init); p.stdin.flush(); return p

    def run(self, jobs, done):
        """every job once; done(answer) in this thread, in the order of arrival"""
        import queue
        q, ans, lock = collections.deque(jobs), queue.Queue(), threading.Lock()
        def stop(p): p.stdin.close(); p.wait()
        def loop():
            p = job = None
            try:
                while True:
                    with lock:
                        if not q: break
                        job = q.popleft()
                    p = p or self._start()
                    p.stdin.write(pickle.dumps(job).hex().encode() + b'\n'); p.stdin.flush()
                    line = p.stdout.readline()
                    if not line: ans.put(('died', job, p.wait())); p = None; continue
                    a = pickle.loads(bytes.fromhex(line.decode())); ans.put(a)
                    if self.once or a[-1] > LIMIT_MB: stop(p); p = None
            except Exception as e: ans.put(('died', job, repr(e)))
            finally:
                if p is not None: stop(p)
                ans.put(None)
        left = min(self.n, len(q))
        for _ in range(left): threading.Thread(target=loop, daemon=True).start()
        while left:
            a = ans.get()
            if a is None: left -= 1
            else: done(a)


# ---------------------------------------------------------------------------------------------------- scan
UNREAD = re.compile(r'(?i)(\.(mul|mus|bik|wav|raw(_\d+)?|dds|md|log)|(^|/)MD5\.txt)$')      # files no gate reads: not in the view, not in the key


def tree_files(tree):
    """(DRMs, other files) of the tree, relative with '/', sorted"""
    d, o = [], []
    for r, _, fs in os.walk(tree):
        for f in fs:
            q = os.path.relpath(os.path.join(r, f), tree).replace('\\', '/')
            if f.lower().endswith('.drm'): d.append(q)
            elif not UNREAD.search(q): o.append(q)
    return sorted(d), sorted(o)


def say(x): print(x, flush=True)


def scan(tree, gates, jobs=None, fresh=False, cache=None, log=say):
    """-> {gate: (exit code, output, DRMs judged, results worked out now, seconds)}"""
    t0 = time.time(); name = tree; tree = os.path.abspath(tree); cache = cache_dir(cache)
    if not os.path.isdir(tree): raise SystemExit('gates: no such tree: %s' % tree)
    drms, others = tree_files(tree)
    if not drms: raise SystemExit('gates: no DRM in %s' % tree)
    for d in glob.glob(os.path.join(glob.escape(cache), 'views', '*')):          # left by a run that was killed
        if os.path.getmtime(d) < t0 - 86400: _rmview(d)
    trim(cache); K = Kept(cache); md5 = K.md5s([os.path.join(tree, r) for r in drms + others]); md5 = {r: md5[os.path.join(tree, r)] for r in drms + others}
    world, cover = world_key(); rest = sha(*(x for o in others for x in (o, md5[o])))
    G = {g.name: g for g in gates}; results, keys, todo = {}, {}, collections.defaultdict(list); me = imports(os.path.abspath(__file__))[0]
    for g in gates:
        code, spec = code_key(g.module), sha(g.argv('T', 'R'), g.files, g.context)
        rels = [r for r in drms if '/' not in r] if g.single else drms
        if g.files: rels = [g.files[0]] if all(f in md5 for f in g.files) else []
        for r in rels:
            keys[g.name, r] = sha(me, world, code, spec, rest, r, *(x for q in g.files or g.context + (r,) for x in (q, md5.get(q))))
            results[g.name, r] = None if fresh else K.get(keys[g.name, r])
            if results[g.name, r] is None: todo[r].append(g.name)
    new = collections.Counter(n for ns in todo.values() for n in ns); notes, secs, unkept = set(), collections.Counter(), set()
    if todo:
        since = t0 if fresh else 0; init = dict(cache=cache, world=world, cover=cover, tree=tree, since=since)
        n = jobs or max(1, min(os.cpu_count() or 1, int((free_mb() - 300) // 700))); B = Base(cache, world, since)
        broken, died = {}, []; cold = [g for g in gates if new[g.name] and not all(B.has(B.path(g.module, *f)) for f in g.base)]
        def warmed(a):
            if a[0] == 'died': died.append(a[1]); broken[a[1][1]] = 'worker process died (%s)' % (a[2],); return
            broken.pop(a[1], None)
            _, gate, fail, odd, t, mb = a; secs[gate] += t
            log('  base %-12s %6.1f s  %5.0f MB' % (gate, t, mb))
            if fail: broken[gate] = 'the base results cannot be worked out:\n' + fail
            for p in odd: notes.add('%s: results not kept, the base results read a file outside the key: %s' % (gate, p)); unkept.add(gate)
        if cold: Pool(min(n, 3), init, once=True).run([('warm', g.name) for g in cold], warmed)
        if died: Pool(1, init, once=True).run(died[:], warmed)          # out of memory next to the others: once more, alone
        for (gate, rel) in results:
            if gate in broken: results[gate, rel] = (3, broken[gate])
        todo = {r: [n for n in ns if n not in broken] for r, ns in todo.items()}; todo = {r: ns for r, ns in todo.items() if ns}
        def scanned(a):
            if a[0] == 'died':
                notes.add('worker died: %s' % (a[1:],))
                for q in a[1][2]: results[q, a[1][1]] = (3, 'worker process died (%s)' % a[2])
                return
            for gate, rc, out, odd, t in a[2]:
                results[gate, a[1]] = (rc, out); secs[gate] += t
                for p in odd: notes.add('%s: result not kept, a file outside the key was read: %s' % (gate, p))
                if rc != 3 and not odd and gate not in unkept: K.put(keys[gate, a[1]], rc, out)
            K.db.commit()
        big = sorted(todo, key=lambda r: -os.path.getsize(os.path.join(tree, r)))
        Pool(n, init).run([('scan', r, todo[r], others, TREE) for r in big], scanned)
    out = {}
    for g in gates:
        parts = [r or (3, 'no answer') for (q, _), r in results.items() if q == g.name]
        rc, text = combine(parts, g); out[g.name] = rc, text.replace(TREE, name), len(parts), new[g.name], secs[g.name]
    for x in sorted(notes)[:40]: log('NOTE ' + x)
    log('%d DRMs, %d gates, %d results worked out, %d kept: %.1f s' % (len(drms), len(gates), sum(new.values()), len(results) - sum(new.values()), time.time() - t0))
    return out


def combine(parts, g):
    """[(exit code, output)] of the DRMs -> (exit code, output) of the gate"""
    if not parts: return 3, 'no file of the tree for this gate (%s)' % ', '.join(g.files or ['*.drm'])
    rcs, keep = [], []
    for rc, text in parts:
        void = rc in (1, 2) and g.empty and re.match(g.empty, text)
        if void: text = '\n'.join(l for l in text.splitlines() if not re.match(r'.*check the (pack paths|manifest)|scan: 1 file\(s\) to fix', l))
        if void: text = re.sub('^FAIL: ', 'ok: ', text)
        rcs.append(None if void else rc); keep.append(text)
    judged = [r for r in rcs if r is not None]
    if any(r not in (0, 1) for r in judged): return 3, '\n'.join(dict.fromkeys(t for r, t in zip(rcs, keep) if r not in (None, 0, 1)))
    try: return max(judged, default=2), merge(keep, g)
    except ValueError as e: return 3, 'gates.py cannot add up the outputs (%s)\n%s' % (e, '\n'.join(keep))


def show(res, log=print):
    for n, (rc, text, files, new, s) in res.items():
        last = next((l for l in reversed(text.splitlines()) if l.strip()), '')
        log('%-12s %s  %4d of %4d new  %6.1f s  %s' % (n, {0: 'ok  ', 1: 'FIND'}.get(rc, 'STOP'), new, files, s, last[:110]))
    return max((min(r[0], 3) for r in res.values()), default=0)


def verify(tree, gates, ref=None, jobs=None, cache=None):
    res = scan(tree, gates, jobs, cache=cache); bad = 0
    for g in gates:
        if ref:
            with open(os.path.join(ref, g.name + '.txt'), encoding='utf-8', errors='replace') as f: text, _, rc = f.read().rstrip().rpartition('exit ')
            rc = int(rc)
        else:
            p = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, g.module + '.py')] + g.whole(tree), cwd=REPO, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
            rc, text = p.returncode, p.stdout.decode('utf-8', 'replace')
        a, b = canon(text, g, tree), canon(res[g.name][1], g, tree); same = a == b and rc == res[g.name][0]; bad += not same
        print('%-12s %s  exit %d / %d, %d lines' % (g.name, 'same' if same else 'DIFFERENT', rc, res[g.name][0], sum(a.values())), flush=True)
        for t, d in (('whole run', a - b), ('gates.py ', b - a)):
            for l in list(d.items())[:6]: print('    only %s: %s' % (t, l))
    print('verify: %d gate(s), %d different' % (len(gates), bad))
    return 1 if bad else 0


# ---------------------------------------------------------------------------------------------------- self test
def selftest():
    ok = []
    def chk(n, c): ok.append(bool(c)); print('%-4s %s' % ('ok' if c else 'FAIL', n))
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, 'base')); ps = [os.path.join(d, 'base', n) for n in 'abc']; now = time.time()
        for p, age in zip(ps, (9000, 90000, 60)):
            with open(p, 'wb') as f: f.write(bytes(2000000))
            os.utime(p, (now - age, now))
        def left(**k): trim(d, need=0, **k); return ''.join(sorted(os.listdir(os.path.join(d, 'base'))))
        chk('kept base results: the least recently used go first, one in use stays', [left(keep=9), left(keep=4), left(keep=1)] == ['abc', 'ac', 'c'])
        try: trim(d, free=10); full = False
        except SystemExit: full = True
        chk('a run does not start on a full disk', full)
    g = Gate('t', 'gates', total=[r'^volumes'], once=['^base'])
    a = "base fine\na.drm: 1 word\nrule x  1 words in 1 DRMs, 0 kept\nTOTAL {'files': 1, 'bad': 1}\nvolumes 2 in 1 DRMs\n  blk+0x10: ok 2\nscan: FAIL"
    b = "base fine\nrule x  0 words in 0 DRMs, 5 kept\nTOTAL {'files': 1}\nvolumes 0 in 0 DRMs\n  blk+0x10: none\nscan: ok"
    chk('numbers are added, details kept, a finding wins', merge([b, a, b], g).splitlines() == ['base fine', 'a.drm: 1 word',
        'rule x  1 words in 1 DRMs, 10 kept', "TOTAL {'files': 3, 'bad': 1}", 'volumes 2 in 1 DRMs', '  blk+0x10: ok 2', 'scan: FAIL'])
    f, h = "wrong words per rule: %s\nscan: {'ok': 1} -> %s", "wrong words per rule: {'R8': 4}\nscan: {'ok': 1} -> FAIL (%d word(s) wrong)"
    chk('findings of several DRMs in one line are added', merge([f % ('-', 'ok'), h % 21, h % 2], g).splitlines()
        == ["wrong words per rule: {'R8': 8}", "scan: {'ok': 3} -> FAIL (23 word(s) wrong)"])
    chk('no findings stay no findings', merge([f % ('-', 'ok')] * 2, g) == "wrong words per rule: -\nscan: {'ok': 2} -> ok")
    chk('one part stays as it is', canon(merge([a], g), g) == canon(a, g))
    chk('ok and FAIL lines of one summary become one', merge(["ok: T {'files': 1}", "FAIL: T {'files': 1, 'bad': 2}", "ok: T {}"], g) == "FAIL: T {'files': 2, 'bad': 2}")
    chk('dicts inside a summary are added by name', _add_total(["2 files, judged {'a': 1}, wrong {}", "1 files, judged {'a': 2, 'b': 1}, wrong {'a': 1}"])
        == "3 files, judged {'a': 3, 'b': 1}, wrong {'a': 1}")
    chk('named counts are added by name', _add_total(['rule r 3 words checked (ok 3)', 'rule r 0 words checked (none)',
        'rule r 2 words checked (ok 1, stop 1)']) == 'rule r 5 words checked (ok 4, stop 1)')
    chk('numbers inside names and offsets are no counts', _add_total(['x l7_2 +0x10 a3: 1', 'x l7_2 +0x10 a3: 4']) == 'x l7_2 +0x10 a3: 5')
    try: _add_total(['a 1', 'b 1']); chk('different forms are refused', False)
    except ValueError: chk('different forms are refused', True)
    e = Gate('e', 'gates', empty=NOSRC); fine = (0, 'scan: 1 DRMs, 1 with an Xbox original, 0 words to fix')
    void = (2, 'scan: 1 DRMs, 0 with an Xbox original, 0 words to fix\nscan: no DRM found its Xbox original - check the pack paths')
    chk('a DRM without a source does not stop the gate', combine([void, fine], e) == (0, 'scan: 2 DRMs, 1 with an Xbox original, 0 words to fix'))
    chk('no DRM with a source at all does', combine([void, void], e)[0] == 2)
    chk('any other exit code 2 does', combine([fine, (2, 'an input is not readable')], e)[0] == 3)
    chk('exit code 1 wins over 0, 3 over 1', combine([fine, (1, fine[1])], e)[0] == 1 and combine([(1, fine[1]), (3, 'x')], e)[0] == 3)
    chk('keys: parts and their borders count', len({sha('a', 'bc'), sha('ab', 'c'), sha('abc'), sha(b'abc')}) == 4)
    with tempfile.TemporaryDirectory() as d:
        d = cache_dir(d); K = Kept(d); K.put('k', 1, 'x\u00e8'); chk('results are kept', K.get('k') == (1, 'x\u00e8') and K.get('j') is None)
        f = os.path.join(d, 'f'); got = []
        for t in ('1', '22'):
            with open(f, 'w') as h: h.write(t)
            got.append(K.md5s([f])[f])
        chk('a changed file is read again', got[0] != got[1])
        lk = os.path.join(d, 'views', 'x', 'f'); os.chmod(f, 0o444); _link(f, lk); _rmview(os.path.dirname(lk))
        chk('a read-only file loses the link, not its protection', not os.path.exists(os.path.dirname(lk)) and not os.stat(f).st_mode & 0o200)
        os.chmod(f, 0o644); n = []; mk = lambda x: n.append(x) or {x}; B = Base(d, 'w')
        r = [q.get('gates', 'f', (1,), mk) for q in (B, B, Base(d, 'w'), Base(d, 'v'))]
        chk('a base result is made once per input', r == [{1}] * 4 and len(n) == 2)
        K.db.close()
    print('selftest: %d / %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(argv):
    a = list(argv)
    def opt(k):
        if k not in a: return None
        i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    only, skip, jobs, out, cache, ref = (opt(k) for k in ('--only', '--skip', '--jobs', '--out', '--cache', '--ref'))
    fresh = '--fresh' in a
    if fresh: a.remove('--fresh')
    only, skip = set((only or '').split(',')) - {''}, set((skip or '').split(',')) - {''}; jobs = int(jobs) if jobs else None
    bad = (only | skip) - {g.name for g in GATES}
    if bad: print('gates: unknown gate(s) %s' % ', '.join(sorted(bad))); return 2
    gates = [g for g in GATES if (not only or g.name in only) and g.name not in skip]
    if a == ['selftest']: return selftest()
    if a == ['list']:
        for g in gates: print('%-12s tools/%s.py %s' % (g.name, g.module, ' '.join(g.argv('TREE', 'x.drm'))))
        return 0
    if len(a) == 2 and a[0] in ('scan', 'verify'):
        try: res = scan(a[1], gates, jobs, fresh, cache) if a[0] == 'scan' else verify(a[1], gates, ref, jobs, cache)
        except SystemExit as e: print(e.code); return 3                 # no such tree, disk full: nothing was judged
        if a[0] == 'verify': return res
        if out:
            os.makedirs(out, exist_ok=True)
            for n, r in res.items():
                with open(os.path.join(out, n + '.txt'), 'w', encoding='utf-8') as f: f.write(r[1] + '\nexit %d\n' % r[0])
        return show(res)
    print(__doc__); return 2


if __name__ == '__main__':
    if sys.argv[1:] == ['--serve']: sys.modules['gates'] = sys.modules['__main__']; serve()
    else: sys.exit(main(sys.argv[1:]))
