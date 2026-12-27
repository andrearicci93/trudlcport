"""Local paths for the tools: one settings file per checkout, instead of paths written into the sources.

Every machine keeps the PC game, the Xbox files and the release kit somewhere else, so different paths cannot be
avoided. The tools read them from `trudlc.settings.json` in the repository root: your own copy, ignored by git. Start
from `trudlc.settings.example.json` (every key with a comment and a placeholder value).

Lookup order for a key (the first one that has a value wins):
  1. the value given to the tool on its command line (e.g. `--game DIR`)
  2. the environment variable TRUDLC_<KEY> (e.g. TRUDLC_GAME_DIR)
  3. `trudlc.settings.json` (another file: environment variable TRUDLC_SETTINGS)
  4. a default: `out_dir` = out/ in the repository, `python` = the Python that runs the tool (no other key has
     one)
Relative paths in the settings file count from the folder of that file. A value that still starts with `/path/to/`
(the example's placeholder) counts as not set. A key without a value stops the tool with a message that names the
key, the settings file and an example line. Keys that start with `gui_` are the settings of the installer window
(scripts/tru_setup_gui.py writes them on OK in its settings dialog, leaving every other key as it is).

Usage (from the repository root):
  python -I tools/settings.py --check [KEY ...]
        every key: found / missing / path does not exist, and where the value came from. Only game_dir is required:
        exit 1 when it (or a KEY named on the command line) has no value, or when a path set in the settings file or
        the environment does not exist. A key left at its default (out_dir, python) only gives a hint; optional keys
        only matter for the tools that use them.
  python -I tools/settings.py --get KEY
        print the value (for shell scripts); exit 1 when it is not set
  python -I tools/settings.py --selftest
        lookup order, placeholders, relative paths and messages on a temporary settings file (no real paths)
Library: setting(key, cli_value=None, flag=None, required=True) -> str or None; lookup(key, cli_value=None);
shown(path, base=None): a path for a message or a report, also when it is on another drive than base
"""
import importlib.util
import json
import os
import sys
import tempfile

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SETTINGS_NAME = 'trudlc.settings.json'
EXAMPLE_NAME = 'trudlc.settings.example.json'
PLACEHOLDER = '/path/to/'
ENV_FILE = 'TRUDLC_SETTINGS'
# keys of the installer window (scripts/tru_setup_gui.py: language, appearance, conversion, tool paths, expert flags)
# share the file; no tool here reads them and --check does not call them unknown
GUI_PREFIX = 'gui_'

# key -> required for --check, default (relative to the repository, '/' separated), created by the tools, what it is,
# the tools that read it
KEYS = {
    'game_dir': dict(required=True, default=None, created=False,
                     what='PC game folder (Steam or GOG) with bigfile.000 and patch.000; read only',
                     used_by='tools/globalsoundinfo_build.py, tools/kit_rebuild.py, tools/mesh_tables_build.py, '
                             'tools/lang_variants_build.py check'),
    'out_dir': dict(required=False, default='out', created=True,
                    what='folder for the output of the tools (each tool writes into its own subfolder)',
                    used_by='tools/globalsoundinfo_build.py, tools/kit_rebuild.py, tools/kit_dependency.py, '
                            'tools/lang_variants_build.py'),
    'python': dict(required=False, default=None, created=False,
                   what='the Python for scripts that start a tool; default: the Python that runs the tool (the venv '
                        'of AGENTS.md is recommended: tools/kit_inspect.py and tools/kit_rebuild.py need numpy)',
                   used_by='shell scripts (python -I tools/settings.py --get python)'),
    'kit_dir': dict(required=False, default=None, created=False,
                    what='an extracted release kit (manifest.json, patches/, authored/); read only',
                    used_by='tools/kit_rebuild.py, tools/kit_dependency.py'),
    'tree_dir': dict(required=False, default=None, created=False,
                     what='a mods tree your build produced, to compare with a kit; read only',
                     used_by='tools/kit_dependency.py'),
    'xbox_dlc_dir': dict(required=False, default=None, created=False,
                         what='your copy of the Xbox 360 DLC packages (Content/534307EC/00000002, with the two '
                              'package folders that hold pack10.000 and pack11.000); read only',
                         used_by='tools/kit_rebuild.py (format 2 kits), tools/mul_audio_batch.py, '
                                 'tools/lang_variants_build.py'),
    'xbox_game_dir': dict(required=False, default=None, created=False,
                          what='your copy of the Xbox 360 game files (layer1.000, layer2.000, TitleUpdate.000); '
                               'developers only',
                          used_by='tools/globalsoundinfo_build.py learn, tools/mesh_tables_build.py learn'),
}


def default_of(key):
    """the default value of key as an absolute path, or None; python: the interpreter that runs this code"""
    if key == 'python':
        return sys.executable or None
    rel = KEYS[key]['default']
    if rel is None:
        return None
    return os.path.join(REPO, *rel.split('/'))


def settings_path(settings_file=None):
    """the settings file in use: the argument, else TRUDLC_SETTINGS, else trudlc.settings.json in the repository"""
    if settings_file:
        return settings_file
    return os.environ.get(ENV_FILE) or os.path.join(REPO, SETTINGS_NAME)


def load(path):
    """the settings file as a dict ({} when it does not exist); comment keys are dropped"""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except ValueError as exc:
        raise SystemExit('%s is not valid JSON: %s' % (path, exc))
    if not isinstance(data, dict):
        raise SystemExit('%s must hold one JSON object {"key": "value", ...}' % path)
    return {k: v for k, v in data.items() if not k.startswith('_') and not k.endswith('_comment')}


def is_placeholder(value):
    return str(value).replace('\\', '/').startswith(PLACEHOLDER)


def resolve(value, base):
    """~ expanded; a relative path counts from base"""
    value = os.path.expanduser(str(value))
    return value if os.path.isabs(value) else os.path.normpath(os.path.join(base, value))


def lookup(key, cli_value=None, settings_file=None):
    """-> (value or None, origin text); origin says where the value came from or why there is none"""
    if key not in KEYS:
        raise KeyError('unknown setting %r (known: %s)' % (key, ', '.join(KEYS)))
    if cli_value not in (None, ''):
        return cli_value, 'argument'
    env_name = 'TRUDLC_' + key.upper()
    env = os.environ.get(env_name)
    if env and not is_placeholder(env):
        return env, 'environment ' + env_name
    path = settings_path(settings_file)
    data = load(path)
    value = data.get(key)
    if value not in (None, '') and not is_placeholder(value):
        return resolve(value, os.path.dirname(os.path.abspath(path))), os.path.basename(path)
    default = default_of(key)
    if default is not None:
        return default, 'default'
    if value not in (None, ''):
        return None, 'still the placeholder in ' + os.path.basename(path)
    return None, 'not set'


def missing_message(key, flag=None, settings_file=None, why='not set'):
    """the message for a key without a value: key, file, example line, the other ways to give it"""
    path = settings_path(settings_file)
    ways = ['the environment variable TRUDLC_%s' % key.upper()]
    if flag:
        ways.insert(0, ('the option %s' if flag.startswith('-') else 'the argument %s') % flag)
    state = 'exists' if os.path.isfile(path) else 'does not exist yet: copy %s to %s' % (EXAMPLE_NAME, SETTINGS_NAME)
    return ('setting "%s" is %s (%s).\n'
            '  Add it to the settings file %s (%s), for example:\n'
            '    "%s": "%s...",\n'
            '  or give it with %s.\n'
            '  Check every setting with: python -I tools/settings.py --check'
            % (key, why, KEYS[key]['what'], path, state, key, PLACEHOLDER, ' or '.join(ways)))


def setting(key, cli_value=None, flag=None, required=True, settings_file=None):
    """the value of key (see the lookup order above); without a value: SystemExit with missing_message, or None
    when required is False"""
    value, origin = lookup(key, cli_value, settings_file)
    if value is not None:
        return value
    if not required:
        return None
    why = 'still the example placeholder' if origin.startswith('still') else 'not set'
    raise SystemExit(missing_message(key, flag, settings_file, why))


def shown(path, base=None):
    """path for a message or a report: relative to base (default: the working directory), absolute when it is on
    another drive (Windows; os.path.relpath raises ValueError there)"""
    try:
        return os.path.relpath(path, base)
    except ValueError:
        return os.path.abspath(path)


def state_of(key, value):
    """found / path does not exist / will be created"""
    if os.path.exists(value):
        return 'found'
    if KEYS[key]['created'] and os.path.isdir(os.path.dirname(os.path.abspath(value))):
        return 'found (will be created)'
    return 'path does not exist'


def default_hint(key, value, state):
    """the hint for a key left at its default (a hint, never an error)"""
    if key != 'python':
        return '%s is not set: the default %s is used (%s)' % (key, value, state)
    hint = 'python is not set: tools started by scripts use the Python that runs this check (%s)' % value
    if importlib.util.find_spec('numpy') is None:
        hint += ('; numpy is missing there (tools/kit_inspect.py and tools/kit_rebuild.py need it): use the venv of '
                 'AGENTS.md (python3 -m venv tools/venv, then tools/venv/bin/pip install -r requirements.txt)')
    return hint


def check(keys=(), settings_file=None, out=print):
    """--check -> exit code; keys = keys that must be set in addition to the required ones"""
    for key in keys:
        if key not in KEYS:
            out('unknown key %s (known: %s)' % (key, ', '.join(KEYS)))
            return 2
    path = settings_path(settings_file)
    out('settings file: %s (%s)' % (path, 'found' if os.path.isfile(path) else
                                     'not found: copy %s to %s and enter your paths' % (EXAMPLE_NAME, SETTINGS_NAME)))
    data = load(path)
    for extra in sorted(k for k in data if k not in KEYS and not k.startswith(GUI_PREFIX)):
        out('  unknown key in the settings file: %s (typo?)' % extra)
    bad, hints = 0, []
    out('%-14s %-28s %-26s %s' % ('key', 'state', 'from', 'value'))
    for key in KEYS:
        value, origin = lookup(key, None, settings_file)
        needed = KEYS[key]['required'] or key in keys
        if value is None:
            state = 'missing' if needed else 'missing (optional)'
            bad += needed
            out('%-14s %-28s %-26s %s' % (key, state, origin, 'used by ' + KEYS[key]['used_by']))
            continue
        state = state_of(key, value)
        if origin == 'default':
            hints.append(default_hint(key, value, state))
        else:
            bad += state == 'path does not exist'
        out('%-14s %-28s %-26s %s' % (key, state, origin, value))
    for hint in hints:
        out('hint: ' + hint)
    out('settings check: %s' % ('ok' if not bad else '%d problem(s); fix them in %s' % (bad, path)))
    return 1 if bad else 0


# ------------------------------------------------------------------------------------------------ self test
def selftest():
    """lookup order, placeholders, relative paths, messages, --check exit codes, the example file -> exit code"""
    saved = {k: v for k, v in os.environ.items() if k.startswith('TRUDLC_')}
    for k in saved:
        del os.environ[k]
    results = []

    def case(name, ok):
        results.append(ok)
        print('%-62s %s' % (name, 'ok' if ok else 'FAILED'))

    try:
        with tempfile.TemporaryDirectory() as tmp:
            game = os.path.join(tmp, 'game')
            os.makedirs(game)
            path = os.path.join(tmp, SETTINGS_NAME)

            def write(data):
                with open(path, 'w', encoding='utf-8') as handle:
                    json.dump(data, handle)

            write({'_comment': 'x', 'game_dir': game, 'game_dir_comment': 'x', 'kit_dir': 'kit',
                   'tree_dir': PLACEHOLDER + 'mods', 'typo_dir': 'x', 'gui_theme': 'dark', 'gui_jobs': 8})
            case('1 settings file value', lookup('game_dir', None, path) == (game, SETTINGS_NAME))
            os.environ['TRUDLC_GAME_DIR'] = os.path.join(tmp, 'env')
            case('2 environment before the file', lookup('game_dir', None, path)[0] == os.path.join(tmp, 'env'))
            case('3 argument before the environment', lookup('game_dir', 'cli', path) == ('cli', 'argument'))
            del os.environ['TRUDLC_GAME_DIR']
            case('4 relative path counts from the settings file',
                 lookup('kit_dir', None, path)[0] == os.path.normpath(os.path.join(tmp, 'kit')))
            value, origin = lookup('tree_dir', None, path)
            case('5 placeholder counts as not set', value is None and origin.startswith('still the placeholder'))
            try:
                setting('tree_dir', None, '--tree', settings_file=path)
                case('6 message names key, file and example', False)
            except SystemExit as exc:
                msg = str(exc)
                case('6 message names key, file and example', '"tree_dir"' in msg and path in msg and
                     '--tree' in msg and 'TRUDLC_TREE_DIR' in msg and 'placeholder' in msg)
            case('7 optional key without a value -> None',
                 setting('xbox_game_dir', required=False, settings_file=path) is None)
            case('8 default relative to the repository',
                 lookup('out_dir', None, path) == (os.path.join(REPO, 'out'), 'default'))
            case('9 comment keys are ignored', '_comment' not in load(path) and 'game_dir_comment' not in load(path))
            lines = []
            code = check((), path, lines.append)
            case('10 --check: a set path that does not exist (kit_dir) -> exit 1',
                 code == 1 and any(ln.startswith('kit_dir') and 'path does not exist' in ln for ln in lines))
            case('11 --check reports the unknown key', any('typo_dir' in ln for ln in lines))
            case('11b --check is silent about the window keys (gui_...)', not any('gui_' in ln for ln in lines))
            write({'game_dir': game, 'python': sys.executable, 'out_dir': os.path.join(tmp, 'out')})
            lines = []
            case('12 --check: all required keys set and present -> exit 0', check((), path, lines.append) == 0)
            lines = []
            case('13 --check KEY makes an optional key required -> exit 1', check(('kit_dir',), path, lines.append) == 1)
            write({'game_dir': os.path.join(tmp, 'nowhere'), 'python': sys.executable})
            lines = []
            case('14 --check: a set path that does not exist -> exit 1', check((), path, lines.append) == 1 and
                 any('path does not exist' in ln for ln in lines))
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('{"game_dir": ')
            try:
                load(path)
                case('15 invalid JSON stops with the file name', False)
            except SystemExit as exc:
                case('15 invalid JSON stops with the file name', path in str(exc))
            os.environ[ENV_FILE] = os.path.join(tmp, 'other.json')
            case('16 TRUDLC_SETTINGS selects another file', settings_path() == os.path.join(tmp, 'other.json'))
            del os.environ[ENV_FILE]
            write({'game_dir': game})
            lines = []
            case('17 --check: only game_dir set -> exit 0 (out_dir, python: defaults)', check((), path, lines.append) == 0)
            case('18 python not set -> the running Python, a hint, no error',
                 lookup('python', None, path) == (sys.executable, 'default') and
                 any(ln.startswith('hint: python is not set') for ln in lines))
            case('19 out_dir not set -> out/ in the repository, a hint',
                 lookup('out_dir', None, path) == (os.path.join(REPO, 'out'), 'default') and
                 any(ln.startswith('hint: out_dir is not set') for ln in lines))
            write({})
            lines = []
            case('20 --check: game_dir missing -> exit 1 (the only required key)',
                 check((), path, lines.append) == 1 and
                 any(ln.startswith('game_dir') and ' missing ' in ln for ln in lines))
            case('20b shown: relative to the base folder', shown(os.path.join(game, 'x.drm'), tmp) == os.path.join('game', 'x.drm'))
            here = os.path.splitdrive(os.getcwd())[0].upper()
            other = os.sep.join([next(d + ':' for d in 'XYZ' if d + ':' != here), 'build', 'mods'])   # the drive need not exist
            case('20c shown: another drive -> absolute (Windows only)',
                 os.name != 'nt' or (shown(other) == other and shown(other, tmp) == other))
        example = os.path.join(REPO, EXAMPLE_NAME)
        if os.path.isfile(example):
            with open(example, encoding='utf-8') as handle:
                data = json.load(handle)
            keys = [k for k in data if not k.startswith('_') and not k.endswith('_comment')]
            case('21 example: the same keys as the tools, each with a comment',
                 sorted(keys) == sorted(KEYS) and all(k + '_comment' in data for k in KEYS))
            case('22 example: only placeholders or repository defaults',
                 all(is_placeholder(data[k]) or not os.path.isabs(str(data[k])) for k in keys))
        else:
            case('21 example file %s present' % EXAMPLE_NAME, False)
    finally:
        for k in [k for k in os.environ if k.startswith('TRUDLC_')]:
            del os.environ[k]
        os.environ.update(saved)
    print('selftest: %d / %d ok' % (sum(results), len(results)))
    return 0 if all(results) else 1


def main(argv):
    if argv[:1] == ['--check']:
        return check(argv[1:])
    if argv[:1] == ['--get'] and len(argv) == 2:
        if argv[1] not in KEYS:
            print('unknown key %s (known: %s)' % (argv[1], ', '.join(KEYS)))
            return 2
        value, origin = lookup(argv[1])
        if value is None:
            print(missing_message(argv[1]), file=sys.stderr)
            return 1
        print(value)
        return 0
    if argv[:1] == ['--selftest']:
        return selftest()
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
