"""Import audit: every module a tool imports - at module level AND inside functions - must exist in the checkout.

Why: a tool that imports a helper only inside one function (e.g. a cached base-pair extraction) passes every test run
that never reaches that function, and fails later on a fresh checkout with a bare ModuleNotFoundError. This audit reads
the source with `ast` (nothing is executed) and checks each import against the checkout you are about to push.

A name counts as available when it is
  - a module of the audited folder (`tools/<name>.py` or a package folder `tools/<name>/`),
  - part of the Python standard library (sys.stdlib_module_names), or
  - importable from the installed packages (importlib.util.find_spec, e.g. numpy from requirements.txt).
Everything else is reported as MISSING with file, line, the enclosing function ('<module>' = module level) and the
import statement. Imports guarded by `try: ... except ImportError` and modules loaded through a `_require('name',
'needed_by')` helper (which stops with a clear message) are reported as OPTIONAL instead (not a failure).
Literal `importlib.import_module('name')` / `__import__('name')` calls are checked too.

Usage (from the repository root of the checkout to check):
  python -I tools/import_audit.py [FILE.py ...] [--tools DIR] [--all] [--quiet]
      FILE.py   files to audit (default: every *.py in --tools)
      --tools   folder whose modules count as local (default: the folder this script lives in)
      --all     also list the imports that resolve (one line each)
      --quiet   only the summary line
Exit: 0 = nothing missing, 1 = at least one MISSING import, 2 = usage / unreadable file.
"""
import ast
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def local_modules(tools_dir):
    """names importable from the tools folder itself"""
    names = set()
    for entry in os.listdir(tools_dir):
        path = os.path.join(tools_dir, entry)
        if entry.endswith('.py'):
            names.add(entry[:-3])
            continue
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, '__init__.py')):
            names.add(entry)
    return names


def drop_tool_folders(*folders):
    """remove the tools folders from sys.path: Python puts this script's own folder first, and find_spec would then
    count every helper module of OUR checkout as 'installed' - the very gap this audit is for"""
    gone = {os.path.normcase(os.path.abspath(f)) for f in folders}
    sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p or '.')) not in gone]


def is_installed(name):
    """True when the module resolves outside the tools folder (standard library or installed package)"""
    if name in sys.stdlib_module_names or name in sys.builtin_module_names:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


class ImportCollector(ast.NodeVisitor):
    """collects (top-level module name, line, enclosing function, statement text, optional) for one source file"""

    def __init__(self, lines):
        self.lines = lines
        self.scope = ['<module>']
        self.guarded = 0
        self.found = []

    def _add(self, name, node):
        if not name:
            return
        text = self.lines[node.lineno - 1].strip() if node.lineno <= len(self.lines) else ''
        self.found.append((name.split('.')[0], node.lineno, self.scope[-1], text, self.guarded > 0))

    def _visit_scope(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_FunctionDef = _visit_scope
    visit_AsyncFunctionDef = _visit_scope
    visit_ClassDef = _visit_scope

    def visit_Try(self, node):
        catches_import = any(_catches_import_error(h) for h in node.handlers)
        if catches_import:
            self.guarded += 1
        for child in node.body:
            self.visit(child)
        if catches_import:
            self.guarded -= 1
        for part in node.handlers + node.orelse + node.finalbody:
            self.visit(part)

    def visit_Import(self, node):
        for alias in node.names:
            self._add(alias.name, node)

    def visit_ImportFrom(self, node):
        if node.level:          # relative import: package-internal, not a tools module
            return
        self._add(node.module, node)

    def visit_Call(self, node):
        name = _literal_import_call(node)
        if name:
            self._add(name, node)
        required = _literal_require_call(node)
        if required:
            self.guarded += 1           # _require stops with a clear message: listed as OPTIONAL, not MISSING
            self._add(required, node)
            self.guarded -= 1
        self.generic_visit(node)


def _catches_import_error(handler):
    """except ImportError / ModuleNotFoundError (also in a tuple) or a bare except"""
    if handler.type is None:
        return True
    types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(t, ast.Name) and t.id in ('ImportError', 'ModuleNotFoundError') for t in types)


def _literal_import_call(node):
    """the module name of importlib.import_module('x') / __import__('x') with a string literal, else None"""
    func = node.func
    is_import_module = isinstance(func, ast.Attribute) and func.attr == 'import_module'
    is_dunder = isinstance(func, ast.Name) and func.id == '__import__'
    if not (is_import_module or is_dunder) or not node.args:
        return None
    first = node.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def _literal_require_call(node):
    """the module name of _require('x', ...) with a string literal (the helper of tools that load optional step
    modules: it stops with a clear message when the module is not in the repository yet), else None"""
    func = node.func
    if not (isinstance(func, ast.Name) and func.id == '_require') or not node.args:
        return None
    first = node.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def audit_file(path):
    """[(name, line, scope, text, optional)] of one file; raises SyntaxError / OSError"""
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        source = f.read()
    collector = ImportCollector(source.splitlines())
    collector.visit(ast.parse(source, filename=path))
    return collector.found


def parse_args(argv):
    """-> (files, tools_dir, show_all, quiet) or None on a usage error"""
    files, tools_dir, show_all, quiet = [], HERE, False, False
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == '--tools':
            if not args:
                return None
            tools_dir = os.path.abspath(args.pop(0))
            continue
        if a == '--all':
            show_all = True
            continue
        if a == '--quiet':
            quiet = True
            continue
        if a.startswith('-'):
            return None
        files.append(a)
    if not files:
        files = sorted(os.path.join(tools_dir, f) for f in os.listdir(tools_dir) if f.endswith('.py'))
    return files, tools_dir, show_all, quiet


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        print(__doc__)
        return 2
    files, tools_dir, show_all, quiet = parsed
    drop_tool_folders(HERE, tools_dir)
    local = local_modules(tools_dir)
    missing = optional = ok = 0
    for path in files:
        try:
            found = audit_file(path)
        except (SyntaxError, OSError) as e:
            print('UNREADABLE %s: %s' % (path, e))
            return 2
        rel = os.path.relpath(path)
        for name, line, scope, text, guarded in found:
            if name in local or is_installed(name):
                ok += 1
                if show_all and not quiet:
                    print('ok         %-24s %s:%d  in %s' % (name, rel, line, scope))
                continue
            if guarded:
                optional += 1
                if not quiet:
                    print('OPTIONAL   %-24s %s:%d  in %s  (guarded by except ImportError)' % (name, rel, line, scope))
                continue
            missing += 1
            if not quiet:
                print('MISSING    %-24s %s:%d  in %s' % (name, rel, line, scope))
    print('import audit: %d file(s), %d import(s) resolve, %d MISSING, %d optional (guarded) - tools folder %s'
          % (len(files), ok, missing, optional, os.path.relpath(tools_dir)))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
