"""Path audit: every path written into the sources, with the setting of tools/settings.py that should replace it.

Why: the tools were written on one machine, with its folders in the code (the /path/to/ placeholders that
scripts/set_root.sh rewrites, drive letters, home folders). tools/settings.py gives each machine its own paths through
trudlc.settings.json. This audit lists what is still written into the code, so the move can be done file by file, and
the check keeps new tools from adding paths of their own (a baseline holds today's list; only NEW paths fail).

What counts as a fixed path (a "finding"):
  placeholder   a /path/to/... placeholder (set_root.sh or a manual edit has to rewrite it)
  drive         a drive letter path (Windows)
  absolute      an absolute POSIX path (/opt/..., /home/...) or a network path (//server/share)
  home          a path below ~/
  relative      a path relative to the current folder that belongs to a setting (pc/ -> game_dir, out/ -> out_dir,
                mods/ -> tree_dir); other repository folders (work/, tools/, docs/ ...) are listed as "repo" (info,
                not counted: they only assume that the tool runs from the repository root)
Python files are read with `ast` (nothing is executed): string literals, f-strings, `+` / `/` chains, % formats and
os.path.join / Path(...) calls are joined to one text; a module-level name that holds a string (B = '/path/to/') is
filled in where it is used (B + 'pc/bigfile.000'). A path joined to a computed folder (os.path.join(HERE, 'work'))
is not a finding. Docstrings, bare strings, help= / description= texts, messages (print, exceptions, logging),
re.* patterns, substring tests ('mods/' in p, p.split('out/')) and relative paths inside a sentence are class
"doc": listed with --all, never counted. Comments are not read at all.
Scripts (.ps1, .psm1, .sh, .cmd, .bat) are read line by line: comments and echo / Write-Host lines are skipped,
relative paths next to Join-Path / $PSScriptRoot / dirname are anchored and not counted.

Every finding gets the suggested key of tools/settings.py: the placeholders of trudlc.settings.example.json name
their key, plus the layouts below (KEY_RULES); REPO = the checkout itself (settings.REPO, no key needed); ? = no key
fits (e.g. a program like /opt/homebrew/bin/ffmpeg).

Usage (from the repository root):
  python -I tools/path_audit.py scan [--root DIR ...] [--json OUT] [--markdown] [--details] [--all]
        table per file (findings, keys, whether the file imports settings) and the sums per kind and key.
        --root     folders to scan, relative to the repository (default: tools, work/ws, scripts)
        --details  one line per finding: file:line kind key path
        --all      also the "doc" and "repo" lines (with --details)
        --markdown the summary as Markdown (for an issue comment)
        --json     every finding with path and line text into OUT (for your own use; holds the paths themselves)
  python -I tools/path_audit.py baseline --write FILE [--root DIR ...]
        save today's findings as the baseline (file, line, kind, key and a fingerprint; not the path text)
  python -I tools/path_audit.py check [--baseline FILE] [--root DIR ...]
        exit 1 when a file has a finding that is not in the baseline (default docs/data/path_audit_baseline.json).
        The match is file + path text (fingerprint), so moving lines does not fail; removed findings are reported
        as a hint to write the baseline again.
  python -I tools/path_audit.py --selftest
        synthetic files (findings, non-findings, settings users, scripts) and the baseline gate; no real paths
  --repo DIR   (any command) audit another checkout instead of the one this script lives in
Exit: 0 = ok, 1 = check found new paths / selftest failed, 2 = usage error.
"""
import ast
import hashlib
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import settings as S  # noqa: E402  (the keys and the example file are the source of the key table)

DEFAULT_ROOTS = ('tools', 'work/ws', 'scripts')
DEFAULT_BASELINE = 'docs/data/path_audit_baseline.json'
SELF_FILES = ('tools/settings.py', 'tools/path_audit.py')   # they name placeholders on purpose
SKIP_DIRS = {'.git', '__pycache__', 'venv', '.venv', 'node_modules'}
SCRIPT_EXT = ('.ps1', '.psm1', '.sh', '.cmd', '.bat')
REPO_DIRS = ('work', 'input', 'out', 'pc', 'data', 'ref', 'mods', 'build', 'tools', 'docs', 'scripts', 'xbox',
             'dist', 'kit')

# ------------------------------------------------------------------------------------------------ key table
# (regex on the path with / as separator, key); the first match wins. The placeholders of the example settings file
# are added in front by key_rules(). REPO = the checkout (settings.REPO).
KEY_RULES = [
    (r'(^|/)Content/534307EC/00000002(/|$)', 'xbox_dlc_dir'),        # Xbox 360 DLC packages, any prefix (Xenia)
    (r'(^|/)TombRaiderUnderworld_Patched(/|$)', 'xbox_game_dir'),    # Xbox 360 game files
    (r'(^|/)(layer[12]\.000|TitleUpdate\.000)$', 'xbox_game_dir'),
    (r'(^|/)steamapps/common/Tomb Raider', 'game_dir'),              # the Steam install
    (r'(^|/)Tomb Raider - Underworld(/|$)', 'game_dir'),
    (r'^(\./)?pc/', 'game_dir'),                                     # pc/ = a copy of the PC game files
    (r'(^|/)(trudlcport|tru-port)/pc(/|$)', 'game_dir'),
    (r'^(\./)?out(/|$)', 'out_dir'),
    (r'(^|/)(trudlcport|tru-port)/out(/|$)', 'out_dir'),
    (r'(^|/)trudlcport-kit[^/]*(/|$)', 'kit_dir'),
    (r'^(\./)?mods(/|$)', 'tree_dir'),
    (r'^/path/to/mods(/|$)', 'tree_dir'),
    (r'(^|/)v?env/(bin|Scripts)/python[0-9.]*(\.exe)?$', 'python'),
    (r'(^|/)(trudlcport|tru-port)(/|$)', 'REPO'),                    # the checkout under its new / old name
    (r'^(\./)?(work|input|data|ref|tools|docs|scripts|build|xbox|dist|kit)(/|$)', 'REPO'),
]
PSEUDO_KEYS = ('REPO', '?')


def example_rules(repo=S.REPO):
    """(regex, key) for every placeholder value of trudlc.settings.example.json: the example names the key"""
    path = os.path.join(repo, S.EXAMPLE_NAME)
    if not os.path.isfile(path):
        path = os.path.join(S.REPO, S.EXAMPLE_NAME)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    rules = []
    for key in S.KEYS:
        value = str(data.get(key) or '').replace('\\', '/').rstrip('/')
        if S.is_placeholder(value + '/') and value + '/' != S.PLACEHOLDER:
            rules.append(('^' + re.escape(value) + '(/|$)', key))
    return rules


def key_rules(repo=S.REPO):
    return [(re.compile(rx), key) for rx, key in example_rules(repo) + KEY_RULES]


def suggest_key(path, rules):
    norm = path.replace('\\', '/')
    for rx, key in rules:
        if rx.search(norm):
            return key
    return '?'


# ------------------------------------------------------------------------------------------------ path tokens
_END = r'[^\s"\'<>|*?,;()\[\]]*'
TOKEN_RX = [   # (kind, regex) on text with / as separator; checked in this order, matched spans are not reused
    ('placeholder', re.compile(r'/path/to/' + _END)),
    ('drive', re.compile(r'(?<![A-Za-z0-9_])[A-Za-z]:/' + _END)),
    ('absolute', re.compile(r'(?<![:\w/])//[\w.$-]+/' + _END)),                 # network share
    ('home', re.compile(r'(?<![\w/.])~/' + _END)),
    ('absolute', re.compile(r'(?<![\w/.:~{}$%-])/[A-Za-z0-9_.-]+/' + _END)),
    ('relative', re.compile(r'(?<![\w/.:~{}$%-])(\./)?(' + '|'.join(REPO_DIRS) + ')/' + _END)),
]
NOT_PATHS = ('/dev/null', '/dev/stdout', '/dev/stderr', '/usr/bin/env')
RAW_KINDS = ('absolute', 'home')         # POSIX forms: only with real /, so \r\n or \tr8\ (archive names) do not count
MARKER_RX = re.compile(r'^/[^/]+/$')     # '/mods/' alone is a substring test (x in path), not a path


def find_tokens(raw):
    """[(kind, path, prose)] in a text; a string that starts with the path keeps its full text (with / as
    separator); prose = a relative path inside a sentence or a report line (not counted: 'see out/x', 'mods\\  3 files')"""
    text = raw.replace('\\', '/')
    taken, found = [], []
    for kind, rx in TOKEN_RX:
        for m in rx.finditer(raw if kind in RAW_KINDS else text):
            if kind in RAW_KINDS and MARKER_RX.match(m.group(0)) and m.group(0).strip() == raw.strip():
                continue
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            token = m.group(0)
            whole = m.start() == len(text) - len(text.lstrip()) and '\n' not in text and len(text) < 260
            if whole and (kind != 'relative' or len(raw.split()) == 1):
                token = text.strip()                     # the whole string is the path (keeps spaces in names)
                taken.append((0, len(text)))
            taken.append((m.start(), m.end()))
            if token.rstrip('/') in NOT_PATHS or token.startswith(NOT_PATHS):
                continue
            found.append((kind, token, kind == 'relative' and len(raw.split()) > 1))
    return found


def fingerprint(rel, kind, token):
    return hashlib.sha1(('%s\0%s\0%s' % (rel, kind, token)).encode('utf-8')).hexdigest()[:12]


# ------------------------------------------------------------------------------------------------ python files
MESSAGE_NAMES = {'print', 'SystemExit', 'exit', 'warn', 'log', 'fail', 'die'}
MESSAGE_ATTRS = {'info', 'warning', 'warn', 'error', 'debug', 'critical', 'exception', 'log', 'exit'}
DOC_KEYWORDS = {'help', 'description', 'epilog', 'usage', 'metavar', 'prog'}
RE_FUNCS = {'compile', 'match', 'search', 'fullmatch', 'sub', 'subn', 'findall', 'finditer', 'split'}
STR_METHODS = {'split', 'rsplit', 'startswith', 'endswith', 'find', 'rfind', 'index', 'rindex', 'count',
               'partition', 'rpartition', 'strip', 'lstrip', 'rstrip', 'removeprefix', 'removesuffix'}
PATH_CALLS = {'Path', 'PurePath', 'PosixPath', 'WindowsPath', 'PurePosixPath', 'PureWindowsPath'}
UNKNOWN = '{}'


def call_reason(func):
    """'message' / 'pattern' when the arguments of this call are text for people or a regex, else None"""
    if isinstance(func, ast.Name):
        name = func.id
        if name in MESSAGE_NAMES or name.endswith(('Error', 'Exception', 'Warning')):
            return 'message'
        return None
    if not isinstance(func, ast.Attribute):
        return None
    if isinstance(func.value, ast.Name) and func.value.id == 're' and func.attr in RE_FUNCS:
        return 'pattern'
    if func.attr in STR_METHODS:
        return 'substring'
    if func.attr in MESSAGE_ATTRS:
        return 'message'
    if func.attr == 'write' and isinstance(func.value, ast.Attribute) and func.value.attr in ('stderr', 'stdout'):
        return 'message'
    return None


def is_path_call(node):
    """os.path.join / posixpath.join / ntpath.join / join / Path(...) and friends"""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id == 'join' or func.id in PATH_CALLS
    if not isinstance(func, ast.Attribute):
        return False
    if func.attr in PATH_CALLS:
        return True
    if func.attr != 'join':
        return False
    owner = func.value
    if isinstance(owner, ast.Attribute):
        return owner.attr == 'path'
    return isinstance(owner, ast.Name) and owner.id in ('path', 'posixpath', 'ntpath', 'osp')


class Rendered(object):
    __slots__ = ('text', 'literal', 'opaque')

    def __init__(self, text, literal, opaque):
        self.text, self.literal, self.opaque = text, literal, opaque


class PathFinder(ast.NodeVisitor):
    """collects (line, text, reason) for each string expression; reason None = code, else why it is doc"""

    def __init__(self):
        self.names = {}
        self.reason = None
        self.found = []

    # -- rendering: one text for a whole expression ('{}' for parts that are not known)
    def render(self, node):
        if isinstance(node, ast.Constant):
            return Rendered(node.value, True, []) if isinstance(node.value, str) else None
        if isinstance(node, ast.JoinedStr):
            return self._render_fstring(node)
        if isinstance(node, ast.Name):
            return Rendered(self.names[node.id], False, []) if node.id in self.names else None
        if isinstance(node, ast.BinOp):
            return self._render_binop(node)
        if isinstance(node, ast.Call) and is_path_call(node):
            return self._render_parts(node.args, '/')
        return None

    def _render_fstring(self, node):
        text, opaque = '', []
        for part in node.values:
            if isinstance(part, ast.Constant):
                text += str(part.value)
                continue
            inner = self.render(part.value) if isinstance(part, ast.FormattedValue) else None
            if inner is None or not isinstance(inner.text, str):
                text += UNKNOWN
                opaque.append(part)
                continue
            text += inner.text
        return Rendered(text, any(isinstance(p, ast.Constant) for p in node.values), opaque)

    def _render_binop(self, node):
        if isinstance(node.op, ast.Mod):
            left = node.left
            if isinstance(left, ast.Constant) and isinstance(left.value, str):
                return Rendered(left.value, True, [node.right])
            return None
        if isinstance(node.op, ast.Add):
            return self._render_parts([node.left, node.right], '')
        if isinstance(node.op, ast.Div):
            return self._render_parts([node.left, node.right], '/')
        return None

    def _render_parts(self, parts, sep):
        texts, opaque, literal, any_text = [], [], False, False
        for part in parts:
            if isinstance(part, ast.Starred):
                texts.append(UNKNOWN)
                opaque.append(part)
                continue
            inner = self.render(part)
            if inner is None:
                texts.append(UNKNOWN)
                opaque.append(part)
                continue
            any_text = True
            literal = literal or inner.literal
            opaque.extend(inner.opaque)
            texts.append(inner.text)
        if not any_text:
            return None
        return Rendered(sep.join(texts), literal, opaque)

    # -- module-level names that hold a string
    def learn_names(self, tree):
        for stmt in tree.body:
            target, value = None, None
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                target, value = stmt.targets[0].id, stmt.value
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                target, value = stmt.target.id, stmt.value
            if target is None:
                continue
            rendered = self.render(value)
            if rendered is not None and isinstance(rendered.text, str) and UNKNOWN not in rendered.text:
                self.names[target] = rendered.text
            else:
                self.names.pop(target, None)

    # -- visiting
    def take(self, node):
        rendered = self.render(node)
        if rendered is None:
            self.generic_visit(node)
            return
        if rendered.literal and isinstance(rendered.text, str):
            self.found.append((node.lineno, rendered.text, self.reason))
        for child in rendered.opaque:
            self.visit(child)

    def visit_Expr(self, node):
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            self.found.append((node.lineno, node.value.value, 'docstring'))
            return
        self.generic_visit(node)

    visit_Constant = take
    visit_JoinedStr = take
    visit_BinOp = take

    def visit_Compare(self, node):
        """'mods/' in path: the left side is a substring test, not a path"""
        if not any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            self.generic_visit(node)
            return
        saved = self.reason
        self.reason = saved or 'substring'
        self.visit(node.left)
        self.reason = saved
        for right in node.comparators:
            self.visit(right)

    def visit_Call(self, node):
        if is_path_call(node):
            self.take(node)
            return
        reason = call_reason(node.func)
        saved = self.reason
        self.visit(node.func)               # 'text {}'.format(...): the text keeps the reason of the outer call
        self.reason = reason                # the arguments of any other call are values again
        for arg in node.args:
            self.visit(arg)
        for keyword in node.keywords:
            self.reason = 'help text' if keyword.arg in DOC_KEYWORDS else reason
            self.visit(keyword.value)
        self.reason = saved


def imports_settings(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split('.')[0] == 'settings' for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or '').split('.')[0] == 'settings':
            return True
    return False


def scan_python(text):
    """-> (records [(line, kind, path, reason)], imports settings) ; SyntaxError -> line scan"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return scan_lines(text, '.py'), 'settings' in text and 'import' in text
    finder = PathFinder()
    finder.learn_names(tree)
    finder.visit(tree)
    records, seen = [], set()
    for line, value, reason in finder.found:
        for kind, token, prose in find_tokens(value):
            if (line, kind, token) in seen:
                continue
            seen.add((line, kind, token))
            records.append((line, kind, token, reason or ('text' if prose else None)))
    return records, imports_settings(tree)


# ------------------------------------------------------------------------------------------------ scripts
QUOTED_RX = re.compile(r'"([^"]*)"|\'([^\']*)\'')
ANCHOR_RX = re.compile(r'Join-Path|\$PSScriptRoot|\$HERE\b|\$ROOT\b|dirname|%~dp0', re.I)
MESSAGE_LINE_RX = re.compile(r'^\s*(echo|printf|Write-(Host|Output|Verbose|Warning|Error|Log|Debug|Information))\b',
                             re.I)


def comment_line(stripped, ext, state):
    """True for a comment line; state['block'] tracks PowerShell <# ... #> blocks"""
    if ext in ('.ps1', '.psm1'):
        if state['block']:
            state['block'] = '#>' not in stripped
            return True
        if stripped.startswith('<#'):
            state['block'] = '#>' not in stripped
            return True
    if ext in ('.cmd', '.bat'):
        low = stripped.lower()
        return low.startswith(('rem ', '@rem ', '::')) or low == 'rem'
    return stripped.startswith('#')


def scan_lines(text, ext):
    """line scan for scripts (and Python files that do not parse): [(line, kind, path, reason)]"""
    records, state = [], {'block': False}
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or comment_line(stripped, ext, state):
            continue
        reason = 'message' if MESSAGE_LINE_RX.match(line) else None
        anchored = bool(ANCHOR_RX.search(line))
        pieces = [m.group(1) if m.group(1) is not None else m.group(2) for m in QUOTED_RX.finditer(line)]
        pieces.append(QUOTED_RX.sub(' ', line))
        seen = set()
        for piece in pieces:
            for kind, token, prose in find_tokens(piece):
                if (kind, token) in seen or (kind == 'relative' and anchored):
                    continue
                seen.add((kind, token))
                records.append((number, kind, token, reason or ('text' if prose else None)))
    return records


# ------------------------------------------------------------------------------------------------ the audit
def iter_files(repo, roots):
    for root in roots:
        top = os.path.join(repo, *root.split('/'))
        if os.path.isfile(top):
            yield root, top
            continue
        for folder, dirs, files in os.walk(top):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith('.py') or name.endswith(SCRIPT_EXT):
                    yield root, os.path.join(folder, name)


def classify(kind, key, reason):
    """code = counted; doc = docstring / help / message / pattern; repo = relative repository folder (info)"""
    if reason:
        return 'doc'
    if kind == 'relative' and key == 'REPO':
        return 'repo'
    return 'code'


def audit(repo, roots):
    """-> list of file dicts {file, kind, settings, findings: [dict]}"""
    rules = key_rules(repo)
    result = []
    for root, path in iter_files(repo, roots):
        rel = os.path.relpath(path, repo).replace('\\', '/')
        if rel in SELF_FILES:
            continue
        with open(path, encoding='utf-8', errors='replace') as handle:
            text = handle.read()
        ext = os.path.splitext(path)[1].lower()
        if ext == '.py':
            records, uses = scan_python(text)
        else:
            records, uses = scan_lines(text, ext), 'settings.py' in text or 'TRUDLC_' in text
        lines = text.splitlines()
        findings = []
        for line, kind, token, reason in sorted(records, key=lambda r: r[0]):
            key = suggest_key(token, rules)
            findings.append(dict(line=line, kind=kind, key=key, path=token, reason=reason or '',
                                 cls=classify(kind, key, reason), id=fingerprint(rel, kind, token),
                                 text=lines[line - 1].strip()[:160] if 0 < line <= len(lines) else ''))
        result.append(dict(file=rel, root=root, ext=ext, settings=bool(uses), findings=findings))
    return result


def counted(entry):
    return [f for f in entry['findings'] if f['cls'] == 'code']


def summary(files):
    """-> dict of sums for the report"""
    by_kind, by_key, by_ext, by_root = {}, {}, {}, {}
    total = doc = repo = 0
    for entry in files:
        row = by_root.setdefault(entry['root'], dict(files=0, files_with=0, paths=0, settings=0))
        row['files'] += 1
        row['files_with'] += bool(counted(entry))
        row['paths'] += len(counted(entry))
        row['settings'] += entry['settings']
        for f in entry['findings']:
            if f['cls'] == 'doc':
                doc += 1
                continue
            if f['cls'] == 'repo':
                repo += 1
                continue
            total += 1
            by_kind[f['kind']] = by_kind.get(f['kind'], 0) + 1
            by_key[f['key']] = by_key.get(f['key'], 0) + 1
            by_ext[entry['ext']] = by_ext.get(entry['ext'], 0) + 1
    with_findings = [e for e in files if counted(e)]
    return dict(files=len(files), files_with=len(with_findings),
                settings_files=sum(e['settings'] for e in files),
                settings_with=sum(e['settings'] for e in with_findings),
                total=total, doc=doc, repo=repo, by_kind=by_kind, by_key=by_key, by_ext=by_ext, by_root=by_root)


def key_order(by_key):
    order = list(S.KEYS) + list(PSEUDO_KEYS)
    return sorted(by_key, key=lambda k: (order.index(k) if k in order else len(order), k))


def file_keys(entry):
    keys = {}
    for f in counted(entry):
        keys[f['key']] = keys.get(f['key'], 0) + 1
    return ', '.join('%s %d' % (k, keys[k]) for k in key_order(keys))


def print_text(files, roots, details, show_all, out=print):
    rows = sorted((e for e in files if counted(e)), key=lambda e: (-len(counted(e)), e['file']))
    out('%-60s %6s %-8s %s' % ('file', 'paths', 'settings', 'keys'))
    for entry in rows:
        out('%-60s %6d %-8s %s' % (entry['file'], len(counted(entry)), 'yes' if entry['settings'] else 'no',
                                   file_keys(entry)))
    if details:
        out('')
        for entry in files:
            for f in entry['findings']:
                if f['cls'] != 'code' and not show_all:
                    continue
                out('%s:%d  %-5s %-11s %-13s %s%s   | %s' % (entry['file'], f['line'], f['cls'], f['kind'], f['key'],
                                                             f['path'], '  (%s)' % f['reason'] if f['reason'] else '',
                                                             f['text'][:80]))
    s = summary(files)
    out('')
    out('per kind: ' + ', '.join('%s %d' % (k, s['by_kind'][k]) for k in sorted(s['by_kind'])))
    out('per key:  ' + ', '.join('%s %d' % (k, s['by_key'][k]) for k in key_order(s['by_key'])))
    out('per file type: ' + ', '.join('%s %d' % (k, s['by_ext'][k]) for k in sorted(s['by_ext'])))
    for root in roots:
        row = s['by_root'].get(root, dict(files=0, files_with=0, paths=0, settings=0))
        out('per folder: %-10s %4d file(s), %4d with fixed paths, %5d path(s), %d import settings'
            % (root, row['files'], row['files_with'], row['paths'], row['settings']))
    out('path audit: %d file(s) in %s, %d with fixed paths, %d fixed path(s); not counted: %d doc, %d repo-relative; '
        '%d file(s) import settings (%d of those with fixed paths)'
        % (s['files'], ', '.join(roots), s['files_with'], s['total'], s['doc'], s['repo'], s['settings_files'],
           s['settings_with']))


def print_markdown(files, roots, top=15, out=print):
    s = summary(files)
    out('### Path audit (`tools/path_audit.py scan`)')
    out('')
    out('Scanned: %s - %d files, **%d with fixed paths**, **%d fixed paths** (not counted: %d in docstrings, help '
        'texts, messages and substring tests, %d repository-relative). %d files already import `tools/settings.py`.'
        % (', '.join('`%s`' % r for r in roots), s['files'], s['files_with'], s['total'], s['doc'], s['repo'],
           s['settings_files']))
    out('')
    out('| folder | files | with fixed paths | fixed paths | import settings |')
    out('|---|---:|---:|---:|---:|')
    for root in roots:
        row = s['by_root'].get(root, dict(files=0, files_with=0, paths=0, settings=0))
        out('| `%s` | %d | %d | %d | %d |' % (root, row['files'], row['files_with'], row['paths'], row['settings']))
    out('')
    out('| suggested key | paths |')
    out('|---|---:|')
    for key in key_order(s['by_key']):
        out('| `%s` | %d |' % (key, s['by_key'][key]))
    out('')
    out('| kind | paths |')
    out('|---|---:|')
    for kind in sorted(s['by_kind']):
        out('| %s | %d |' % (kind, s['by_kind'][kind]))
    out('')
    rows = sorted((e for e in files if counted(e)), key=lambda e: (-len(counted(e)), e['file']))[:top]
    out('| file | paths | settings | keys |')
    out('|---|---:|---|---|')
    for entry in rows:
        out('| `%s` | %d | %s | %s |' % (entry['file'], len(counted(entry)), 'yes' if entry['settings'] else 'no',
                                         file_keys(entry)))


# ------------------------------------------------------------------------------------------------ baseline / check
def baseline_entries(files):
    entries = []
    for entry in files:
        for f in counted(entry):
            entries.append(dict(file=entry['file'], line=f['line'], kind=f['kind'], key=f['key'], id=f['id']))
    return entries


def write_baseline(path, files, roots):
    entries = baseline_entries(files)
    head = {'tool': 'tools/path_audit.py', 'roots': list(roots), 'count': len(entries),
            'note': 'fixed paths in the sources today; check fails only on paths that are not listed here. '
                    'id = fingerprint of file, kind and path text (the path itself is not stored).'}
    lines = ['{']
    for name in ('tool', 'roots', 'count', 'note'):
        lines.append(' %s: %s,' % (json.dumps(name), json.dumps(head[name])))
    lines.append(' "entries": [')
    body = [' ' * 2 + json.dumps(e, sort_keys=False) for e in entries]
    lines.append(',\n'.join(body))
    lines.append(' ]')
    lines.append('}')
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('\n'.join(lines) + '\n')
    return len(entries)


def load_baseline(path):
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    return data.get('entries', []), data.get('roots') or list(DEFAULT_ROOTS)


def compare(files, entries):
    """-> (new findings [(file, finding)], gone baseline entries); matched by file + fingerprint, with counts"""
    left = {}
    for e in entries:
        left[(e['file'], e['id'])] = left.get((e['file'], e['id']), 0) + 1
    new = []
    for entry in files:
        for f in counted(entry):
            k = (entry['file'], f['id'])
            if left.get(k, 0) > 0:
                left[k] -= 1
                continue
            new.append((entry['file'], f))
    gone = []
    for e in entries:
        k = (e['file'], e['id'])
        if left.get(k, 0) > 0:
            left[k] -= 1
            gone.append(e)
    return new, gone


def run_check(repo, baseline, roots, out=print):
    if not os.path.isfile(baseline):
        out('no baseline %s: write it with  python -I tools/path_audit.py baseline --write %s'
            % (baseline, os.path.relpath(baseline, repo).replace('\\', '/')))
        return 2
    entries, base_roots = load_baseline(baseline)
    roots = roots or base_roots
    files = audit(repo, roots)
    new, gone = compare(files, entries)
    for rel, f in new:
        out('NEW  %s:%d  %s  key %s  %s' % (rel, f['line'], f['kind'], f['key'], f['path']))
    if gone:
        out('hint: %d path(s) of the baseline are gone (moved to settings?): write the baseline again with '
            'python -I tools/path_audit.py baseline --write %s' % (len(gone), os.path.relpath(baseline, repo)
                                                                   .replace('\\', '/')))
    out('path check: %d new fixed path(s), %d in the baseline, %d gone - %s'
        % (len(new), len(entries), len(gone), 'ok' if not new else
           'read new paths through tools/settings.py (or, if it is really needed, write the baseline again)'))
    return 1 if new else 0


# ------------------------------------------------------------------------------------------------ self test
DRIVE = 'D:'   # kept apart from the paths below, so this source holds no drive letter path itself

SYNTH_PY = '''"""Example tool. Run it as: python tools/demo.py /path/to/TombRaiderUnderworld_Patched/layer1.000"""
import os, re, argparse
B = '/path/to/'
HERE = os.path.dirname(os.path.abspath(__file__))
XB = '/path/to/TombRaiderUnderworld_Patched/layer2.000'
PC = B + 'trudlcport/pc/bigfile.000'
DLC = '/path/to/Xenia-SteveRepack/Content/534307EC/00000002/'
GAME = '<DRIVE>/Games/TRU/bigfile.000'
WIN = '<DRIVE>\\\\Games\\\\TRU'
FF = '/opt/homebrew/bin/ffmpeg'
# a comment: /path/to/trudlcport/work/never.txt
def run(name):
    """Writes /path/to/trudlcport/out/doc.txt (an example in a docstring)."""
    out = f'/path/to/trudlcport/out/{name}.txt'
    work = os.path.join('work', 'audio', name)
    anchored = os.path.join(HERE, 'work', name)
    url = 'https://example.org/a/b'
    null = open('/dev/null')
    date = '12/05/2026'
    print('wrote work/audio/%s.json' % name)
    ap = argparse.ArgumentParser(description='reads pc/bigfile.000')
    ap.add_argument('--tree', default='mods/', help='e.g. /path/to/mods')
    rx = re.compile(r'^/path/to/(\\\\w+)/')
    raise SystemExit('missing /path/to/trudlcport/work/x.json')
    marker = '/mods/' in out and crc('\\\\tr8\\\\' + name + '\\\\objectlist.txt')
    rel = out.split('mods/')[1] if 'pc/' in out else 'see out/x.txt for details'
'''.replace('<DRIVE>', DRIVE)

SYNTH_USER = '''import settings as S
GAME = S.setting('game_dir')
LOG = os.path.join(S.setting('out_dir'), 'demo')
'''

SYNTH_PS1 = '''<#
.EXAMPLE
  demo.ps1 -Out <DRIVE>/example/out
#>
# <DRIVE>/comment/only
$Share = '<DRIVE>\\tru-port\\work\\runs'
$Local = Join-Path $PSScriptRoot 'work\\runs'
Write-Host "copied to <DRIVE>/message/only"
$Steam = 'C_DRIVE/Program Files (x86)/Steam/steamapps/common/Tomb Raider Underworld'
$Text = $Text -replace "\\r\\n", "\\n"
'''.replace('<DRIVE>', DRIVE).replace('C_DRIVE', 'C:')

EXPECT_PY = {   # (line, kind, key, cls)
    (5, 'placeholder', 'xbox_game_dir', 'code'),
    (6, 'placeholder', 'game_dir', 'code'),
    (7, 'placeholder', 'xbox_dlc_dir', 'code'),
    (8, 'drive', '?', 'code'),
    (9, 'drive', '?', 'code'),
    (10, 'absolute', '?', 'code'),
    (3, 'placeholder', '?', 'code'),
    (14, 'placeholder', 'out_dir', 'code'),
    (15, 'relative', 'REPO', 'repo'),
    (22, 'relative', 'tree_dir', 'code'),
}
EXPECT_DOC = {1, 13, 20, 21, 22, 23, 24, 26}   # docstrings, message, description=, help=, re pattern, exception
#                                                text, substring tests and a path inside a sentence


def selftest():
    results = []

    def case(name, ok):
        results.append(bool(ok))
        print('%-66s %s' % (name, 'ok' if ok else 'FAILED'))

    rules = key_rules()
    case('1 key table: only keys of settings.py (or REPO / ?)',
         all(key in S.KEYS or key in PSEUDO_KEYS for _, key in KEY_RULES))
    example_keys = {key for _, key in example_rules()}
    case('2 every placeholder key of the example file is in the table',
         example_keys and example_keys <= set(S.KEYS) and 'game_dir' in example_keys)
    case('3 suggest_key: Xenia layout -> xbox_dlc_dir, pc/ -> game_dir, out/ -> out_dir',
         suggest_key('/path/to/Xenia/Content/534307EC/00000002/x', rules) == 'xbox_dlc_dir' and
         suggest_key('pc/patch.000', rules) == 'game_dir' and suggest_key('out/x', rules) == 'out_dir' and
         suggest_key('/opt/homebrew/bin/ffmpeg', rules) == '?')
    with tempfile.TemporaryDirectory() as tmp:
        tools = os.path.join(tmp, 'tools')
        os.makedirs(tools)

        def put(name, text):
            with open(os.path.join(tools, name), 'w', encoding='utf-8', newline='\n') as handle:
                handle.write(text)

        put('demo.py', SYNTH_PY)
        put('user.py', SYNTH_USER)
        put('demo.ps1', SYNTH_PS1)
        put('broken.py', 'print "py2"\nX = "/path/to/trudlcport/work/a"\n# "/path/to/no"\n')
        files = {e['file']: e for e in audit(tmp, ['tools'])}
        demo = files['tools/demo.py']['findings']
        got = {(f['line'], f['kind'], f['key'], f['cls']) for f in demo if f['cls'] != 'doc'}
        case('4 python: findings, keys and classes as expected', got == EXPECT_PY)
        if got != EXPECT_PY:
            print('   missing: %s\n   extra:   %s' % (sorted(EXPECT_PY - got), sorted(got - EXPECT_PY)))
        doc_lines = {f['line'] for f in demo if f['cls'] == 'doc'}
        case('5 docstrings, help=, description=, messages, re patterns -> doc', doc_lines == EXPECT_DOC)
        case('6 comments, anchored joins, URLs, /dev/null, dates, markers, archive names -> nothing',
             not [f for f in demo if f['line'] in (11, 16, 17, 18, 19, 25)])
        case('7 settings users are marked, others not',
             files['tools/user.py']['settings'] and not files['tools/demo.py']['settings'] and
             not files['tools/user.py']['findings'])
        ps1 = {(f['line'], f['kind'], f['key'], f['cls']) for f in files['tools/demo.ps1']['findings']}
        expect_ps1 = {(6, 'drive', 'REPO', 'code'), (8, 'drive', '?', 'doc'), (9, 'drive', 'game_dir', 'code')}
        case('8 scripts: help block, comments, Join-Path skipped; Write-Host -> doc', ps1 == expect_ps1)
        if ps1 != expect_ps1:
            print('   missing: %s\n   extra:   %s' % (sorted(expect_ps1 - ps1), sorted(ps1 - expect_ps1)))
        broken = files['tools/broken.py']['findings']
        case('9 a file that does not parse falls back to the line scan',
             [(f['line'], f['key']) for f in broken] == [(2, 'REPO')])
        base = os.path.join(tmp, 'docs', 'data', 'baseline.json')
        n = write_baseline(base, audit(tmp, ['tools']), ['tools'])
        lines = []
        case('10 check against its own baseline -> exit 0', run_check(tmp, base, None, lines.append) == 0 and n > 0)
        with open(base, encoding='utf-8') as handle:
            stored = handle.read()
        case('11 the baseline holds no path text', '/path/to/' not in stored and DRIVE not in stored)
        put('demo.py', '\n\n' + SYNTH_PY)
        lines = []
        case('12 moved lines -> still exit 0', run_check(tmp, base, None, lines.append) == 0)
        put('new_tool.py', 'OUT = "/path/to/trudlcport/out/new.txt"\nDOC = """see /path/to/x"""\n')
        lines = []
        code = run_check(tmp, base, None, lines.append)
        case('13 a new tool with a fixed path -> exit 1, named in the output',
             code == 1 and any(ln.startswith('NEW  tools/new_tool.py:1') for ln in lines))
        os.remove(os.path.join(tools, 'new_tool.py'))
        put('demo.py', SYNTH_PY.replace("FF = '/opt/homebrew/bin/ffmpeg'", "FF = 'ffmpeg'"))
        lines = []
        case('14 a removed path -> exit 0 and a hint to write the baseline again',
             run_check(tmp, base, None, lines.append) == 0 and any(ln.startswith('hint:') for ln in lines))
        put('demo.py', SYNTH_PY + "X2 = '/path/to/TombRaiderUnderworld_Patched/layer2.000'\n")
        lines = []
        case('15 the same path once more in the same file -> exit 1 (counts, not sets)',
             run_check(tmp, base, None, lines.append) == 1)
        lines = []
        print_markdown(audit(tmp, ['tools']), ['tools'], out=lines.append)
        case('16 markdown summary has the key table', any(ln.startswith('| `xbox_game_dir` |') for ln in lines))
    print('selftest: %d / %d ok' % (sum(results), len(results)))
    return 0 if all(results) else 1


# ------------------------------------------------------------------------------------------------ command line
def parse(argv):
    """-> dict or None on a usage error"""
    if not argv:
        return None
    opts = dict(cmd=argv[0], roots=[], json=None, markdown=False, details=False, all=False, write=None,
                baseline=None, repo=S.REPO)
    args = list(argv[1:])
    takes = {'--root': 'roots', '--json': 'json', '--write': 'write', '--baseline': 'baseline', '--repo': 'repo'}
    while args:
        a = args.pop(0)
        if a in takes:
            if not args:
                return None
            value = args.pop(0)
            if takes[a] == 'roots':
                opts['roots'].append(value.replace('\\', '/').strip('/'))
            else:
                opts[takes[a]] = value
            continue
        if a in ('--markdown', '--details', '--all'):
            opts[a[2:]] = True
            continue
        return None
    opts['repo'] = os.path.abspath(opts['repo'])
    return opts


def main(argv):
    if argv[:1] == ['--selftest']:
        return selftest()
    opts = parse(argv)
    if opts is None or opts['cmd'] not in ('scan', 'check', 'baseline'):
        print(__doc__)
        return 2
    repo = opts['repo']
    if opts['cmd'] == 'check':
        baseline = opts['baseline'] or os.path.join(repo, *DEFAULT_BASELINE.split('/'))
        return run_check(repo, baseline, opts['roots'])
    roots = opts['roots'] or list(DEFAULT_ROOTS)
    files = audit(repo, roots)
    if opts['cmd'] == 'baseline':
        if not opts['write']:
            print(__doc__)
            return 2
        n = write_baseline(opts['write'], files, roots)
        print('baseline: %d fixed path(s) of %d file(s) written to %s' % (n, len(files), opts['write']))
        return 0
    if opts['json']:
        with open(opts['json'], 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(dict(roots=roots, summary=summary(files), files=files), handle, indent=1)
    if opts['markdown']:
        print_markdown(files, roots)
        return 0
    print_text(files, roots, opts['details'], opts['all'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
