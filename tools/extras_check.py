#!/usr/bin/env python3
"""extras_check.py - offline gate for the optional extras: do their patch sites still match an exe?

Every extra (extras/<id>/extra.json, format in extras/README.md) lists the exe sites its ASI plugin reads as a guard or
overwrites in memory. A plugin refuses to patch when the bytes differ, so an extra written against the stock exe can
silently do nothing on the core exe (the last exe chain stage), or patch next to a core fix. This tool reads an exe and,
for every site, reports:
  match     the exe holds the bytes the plugin expects
  differs   other bytes (the plugin refuses, or the site moved)
  absent    no file bytes at that address in this exe
and, against the exe patch catalogue (docs/data/exe_patches.json):
  overlap   a core patch site that is patched in this exe intersects a site the extra writes or reads
  near      a patched core site within NEAR bytes of a site, or of a `calls` target (control flow passes through it)
and between extras:
  clash     two extras use intersecting sites and at least one of them writes there: whichever plugin loads second
            finds other bytes and refuses that part, so the installer must not switch both on

Commands (from the repository root):
  python -I tools/extras_check.py EXE [--extras DIR] [--catalog CAT] [--json OUT] [--fetch]
      --fetch downloads the site lists named by `source.sites_path` (author's repository, pinned commit) into
      build/extras_cache before the check; without it only a cached copy is read
      exit 0 = every site of every extra matches, none overlaps a core patch, no clash; 1 = an extra fails;
      2 = every extra passes on its own but two of them clash
  python -I tools/extras_check.py --selftest       synthetic PE + manifests, no game data; exit 0 = pass
The tool only reads; it prints addresses, lengths and states, never game bytes.
"""
import argparse
import json
import os
import re
import struct
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import exe_patches  # noqa: E402  (Pe, load_catalog, site_state)

DEFAULT_EXTRAS = os.path.join(REPO, 'extras')
DEFAULT_CACHE = os.path.join(REPO, 'build', 'extras_cache')
NEAR = 16
CATEGORIES = ('parity', 'qol', 'cheat', 'enhancement')
TITLE_MAX = 40                  # player-facing name in the installer
DESCRIPTION_MAX = 300
REPO_URL = re.compile(r'^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)$')
COMMIT = re.compile(r'^[0-9a-f]{40}$')


def load_extras(folder, cache=DEFAULT_CACHE, fetch=False, fetcher=None):
    """every extras/<id>/extra.json, sorted by id; raises ValueError on a malformed manifest. An extra whose sites
    live in the author's repository (`source.sites_path`) gets them from the cache (downloaded first with fetch=True);
    when they cannot be read it keeps `sites` empty and carries the reason in `unresolved`."""
    out = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name, 'extra.json')
        if not os.path.isfile(path):
            continue
        with open(path, 'r', encoding='utf-8') as handle:
            extra = json.load(handle)
        problems = validate(extra, name)
        if not problems and 'sites' not in extra:
            try:
                extra['sites'] = remote_sites(extra, cache, fetch, fetcher)
            except (OSError, ValueError) as exc:
                extra['sites'], extra['unresolved'] = [], str(exc)
            else:
                problems = validate(extra, name)
        if problems:
            raise ValueError('%s: %s' % (path, '; '.join(problems)))
        out.append(extra)
    return out


def raw_url(source):
    """raw.githubusercontent.com URL of source.sites_path at the pinned commit"""
    owner, repo = REPO_URL.match(source['repo']).groups()
    return 'https://raw.githubusercontent.com/%s/%s/%s/%s' % (owner, repo, source['commit'],
                                                             source['sites_path'].lstrip('/'))


def _download(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def remote_sites(extra, cache, fetch, fetcher=None):
    """the site list named by source.sites_path, read from cache/<id>/<commit>/sites.json (fetched first when asked);
    the file is JSON data only: a list of sites or {"sites": [...]}"""
    source = extra['source']
    path = os.path.join(cache, extra['id'], source['commit'], 'sites.json')
    if fetch:
        data = (fetcher or _download)(raw_url(source))
        json.loads(data.decode('utf-8'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as handle:
            handle.write(data)
    if not os.path.isfile(path):
        raise ValueError('unresolved: site list %s not cached (run with --fetch)' % source['sites_path'])
    with open(path, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    sites = data.get('sites') if isinstance(data, dict) else data
    if not isinstance(sites, list):
        raise ValueError('unresolved: %s holds no site list' % source['sites_path'])
    return sites


def validate_source(extra):
    source = extra.get('source')
    if not isinstance(source, dict):
        return ['source must be an object {repo, commit, path, ...}']
    problems = []
    if not REPO_URL.match(str(source.get('repo', ''))):
        problems.append('source.repo must be https://github.com/<owner>/<name>')
    if not COMMIT.match(str(source.get('commit', ''))):
        problems.append('source.commit must be a full 40-character commit')
    if not isinstance(source.get('path'), str):
        problems.append('missing source.path')
    if 'sites' not in extra and not isinstance(source.get('sites_path'), str):
        problems.append('missing sites (inline, or source.sites_path)')
    asset = source.get('asset')
    if asset is not None and not (isinstance(asset, dict) and isinstance(asset.get('name'), str)
                                  and re.match(r'^[0-9a-f]{64}$', str(asset.get('sha256', '')))):
        problems.append('source.asset must be {name, sha256 (64 hex)}')
    return problems


def validate_compose(extra):
    """`compose`: pictures built on the player's PC from the author's strips and a picture of the base game"""
    compose = extra['compose']
    try:
        problems = [] if extra.get('kind', 'plugin') == 'plugin' else ['compose is for plugin extras']
        plain = re.compile(r'^[\w.-]+$')
        if not (plain.match(compose['recipe']) and compose['pictures'] and compose['stock']):
            problems.append('compose needs recipe (a file name), stock and pictures')
        for pic in compose['pictures']:
            if not re.match(r'^(?:[\w-]+/)*[\w-]+\.png$', pic['out']):
                problems.append('compose: out must be a relative .png path under the game folder, got %r' % pic['out'])
            if not (plain.match(pic['strips']) and isinstance(pic['recipe'], str)) or pic['stock'] not in compose['stock']:
                problems.append('compose: %s needs strips (a file name), recipe and a stock listed in compose.stock' % pic['out'])
        for name, stock in compose['stock'].items():
            width, height = stock['size']
            if (stock['format'] not in ('bgra', 'texture') or not isinstance(stock['file'], str) or not 0 < width <= 8192
                    or not 0 < height <= 8192 or not re.match(r'^[0-9a-f]{32}$', stock['md5'])
                    or (stock['format'] == 'texture' and not isinstance(stock['id'], int))
                    or not isinstance(stock.get('header', 0), int) or stock.get('header', 0) < 0):
                problems.append('compose.stock.%s must be {file, format bgra (header) | texture (id), size, md5}' % name)
        return problems
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return ['compose is malformed (%s: %s)' % (type(exc).__name__, exc)]


def validate(extra, folder):
    problems = []
    if extra.get('id') != folder:
        problems.append('id %r is not the folder name %r' % (extra.get('id'), folder))
    if extra.get('category') not in CATEGORIES:
        problems.append('category must be one of %s' % (CATEGORIES,))
    for key in ('name', 'version', 'exe', 'license'):
        if key not in extra:
            problems.append('missing %s' % key)
    for key, most in (('title', TITLE_MAX), ('description', DESCRIPTION_MAX)):
        if not (isinstance(extra.get(key), str) and extra[key].strip() and len(extra[key]) <= most):
            problems.append('%s must be a non-empty string of at most %d characters (what the player sees)' % (key, most))
    for key in extra:
        if re.match(r'^(title|description)_', key) and not (re.match(r'^(title|description)_[a-z]{2}$', key)
                                                            and isinstance(extra[key], str) and extra[key].strip()):
            problems.append('%s: translations are title_<lang> / description_<lang> (two-letter code), non-empty' % key)
    authors = extra.get('authors')
    if not (isinstance(authors, list) and authors and all(isinstance(a, dict) and a.get('name') for a in authors)):
        problems.append('authors must be a non-empty list of {name, github, role}')
    problems += validate_source(extra)
    if not isinstance(extra.get('sites', []), list):
        problems.append('sites must be a list')
    for index, site in enumerate(extra.get('sites', [])):
        where = 'site %d' % index
        try:
            int(site['va'], 16)
            orig = bytes.fromhex(site['orig'])
        except (KeyError, ValueError, TypeError):
            problems.append('%s: va / orig must be hex strings' % where)
            continue
        if not isinstance(site.get('len'), int) or site['len'] < len(orig) or site['len'] < 1:
            problems.append('%s: len must be an int >= the orig length' % where)
        if not isinstance(site.get('writes'), bool):
            problems.append('%s: writes must be true or false' % where)
        for target in site.get('calls', []):
            try:
                int(target, 16)
            except (ValueError, TypeError):
                problems.append('%s: calls must be hex strings' % where)
    if extra.get('kind', 'plugin') not in ('plugin', 'data'):
        problems.append('kind must be plugin or data')
    if extra.get('kind') == 'data':
        if extra.get('sites'):
            problems.append('a data extra has no exe sites (sites must be [])')
        if not extra.get('files') or not isinstance(extra.get('inputs'), list) or not extra.get('inputs'):
            problems.append('a data extra needs files (what it writes) and inputs (the player files it is built from)')
    if 'compose' in extra:
        problems += validate_compose(extra)
    for key in ('runtime', 'bss', 'files', 'registry', 'tested'):
        if not isinstance(extra.get(key, []), list):
            problems.append('%s must be a list' % key)
    return problems


def clashes(extras):
    """(id a, va a, id b, va b) for every pair of sites of two extras that intersect where at least one writes"""
    out = []
    for i, a in enumerate(extras):
        for b in extras[i + 1:]:
            for sa in a['sites']:
                lo_a = int(sa['va'], 16)
                for sb in b['sites']:
                    lo_b = int(sb['va'], 16)
                    if (sa['writes'] or sb['writes']) and lo_a < lo_b + sb['len'] and lo_b < lo_a + sa['len']:
                        out.append({'a': a['id'], 'a_va': sa['va'], 'a_when': sa.get('when', 'always'),
                                    'b': b['id'], 'b_va': sb['va'], 'b_when': sb.get('when', 'always')})
    return out


def patched_core_ranges(cat, pe):
    """(lo, hi, entry id) of every catalogue site that reads as patched in this exe"""
    ranges = []
    for entry in cat['patches']:
        for site in entry['sites']:
            if site.get('kind') == 'section':
                continue
            if exe_patches.site_state(pe, site, cat) == 'patched':
                ranges.append((site['va_int'], site['va_int'] + site['len'], entry['id']))
    return ranges


def check_site(pe, site, core):
    va = int(site['va'], 16)
    orig = bytes.fromhex(site['orig'])
    have = pe.read(va, len(orig))
    state = 'absent' if have is None else ('match' if have == orig else 'differs')
    lo, hi = va, va + site['len']
    overlap = sorted({cid for clo, chi, cid in core if clo < hi and lo < chi})
    near = set()
    for clo, chi, cid in core:
        if cid in overlap:
            continue
        if clo < hi + NEAR and lo - NEAR < chi:
            near.add(cid)
        for target in site.get('calls', []):
            t = int(target, 16)
            if clo < t + NEAR and t <= chi:
                near.add(cid)
    return {'va': site['va'], 'len': site['len'], 'writes': site['writes'], 'when': site.get('when', 'always'),
            'what': site.get('what', ''), 'state': state, 'overlap': overlap, 'near': sorted(near)}


def check(exe_data, extras, cat):
    pe = exe_patches.Pe(exe_data)
    core = patched_core_ranges(cat, pe) if cat else []
    report = []
    for extra in extras:
        rows = [check_site(pe, site, core) for site in extra['sites']]
        if extra.get('kind') == 'data':      # writes game data only, no exe byte: nothing to match
            ok = not rows
        else:
            ok = bool(rows) and all(r['state'] == 'match' and not r['overlap'] for r in rows)
        report.append({'id': extra['id'], 'name': extra['name'], 'version': extra['version'], 'title': extra['title'],
                       'category': extra['category'], 'ok': ok, 'unresolved': extra.get('unresolved'),
                       'authors': [a['name'] for a in extra['authors']], 'sites': rows})
    return report


def print_report(report, exe_md5, core_count):
    print('exe md5 %s, %d patched core sites' % (exe_md5, core_count))
    for extra in report:
        print('\n%s "%s" %s %s (%s, by %s): %s' % (extra['id'], extra['title'], extra['name'], extra['version'],
                                                  extra['category'], ', '.join(extra['authors']),
                                                  'OK' if extra['ok'] else 'NOT OK'))
        if extra['unresolved']:
            print('  ' + extra['unresolved'])
        for r in extra['sites']:
            notes = []
            if r['overlap']:
                notes.append('overlap ' + ','.join(r['overlap']))
            if r['near']:
                notes.append('near ' + ','.join(r['near']))
            print('  %-10s %2d %-5s %-8s %-28s %s %s' % (r['va'], r['len'], 'write' if r['writes'] else 'read',
                                                        r['state'], r['when'][:28], r['what'][:60],
                                                        ('[' + '; '.join(notes) + ']') if notes else ''))


# ---------------------------------------------------------------- self test

def _synthetic_pe(code):
    """minimal PE: one section .text at RVA 0x1000, file offset 0x200, holding `code`"""
    data = bytearray(0x200 + len(code))
    data[0:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x40)
    data[0x40:0x44] = b'PE\0\0'
    struct.pack_into('<H', data, 0x40 + 6, 1)          # sections
    struct.pack_into('<H', data, 0x40 + 20, 0xe0)      # optional header size
    struct.pack_into('<I', data, 0x40 + 0x34, 0x400000)
    struct.pack_into('<I', data, 0x40 + 0x54, 0x200)   # headers size
    sec = 0x40 + 24 + 0xe0
    data[sec:sec + 8] = b'.text\0\0\0'
    struct.pack_into('<IIII', data, sec + 8, len(code), 0x1000, len(code), 0x200)
    data[0x200:] = code
    return bytes(data)


def selftest():
    code = bytearray(0x100)
    code[0x10:0x15] = bytes.fromhex('e811223344')       # extra site A (call)
    code[0x40:0x42] = bytes.fromhex('7412')             # extra site B (je)
    code[0x80:0x84] = bytes.fromhex('aabbccdd')         # core patch, patched
    source = {'repo': 'https://github.com/someone/demo', 'commit': 'a' * 40, 'path': 'plugins/Demo'}
    extras = [{'id': 'demo', 'name': 'Demo', 'version': '1', 'category': 'parity', 'source': source, 'exe': '-',
               'title': 'Demo effect', 'description': 'Shows the demo effect. Off by default.',
               'license': 'MIT', 'authors': [{'name': 'someone', 'github': 'someone', 'role': 'code'}],
               'sites': [{'va': '0x401010', 'len': 5, 'orig': 'e811223344', 'writes': True, 'calls': ['0x401078']},
                         {'va': '0x401040', 'len': 2, 'orig': '7412', 'writes': True},
                         {'va': '0x401082', 'len': 1, 'orig': 'cc', 'writes': False}]}]
    cat = {'patches': [{'id': 'core.x', 'sites': [{'va': '0x401080', 'len': 4, 'orig': '00000000',
                                                   'patched': 'aabbccdd'}]}]}
    for entry in cat['patches']:
        for site in entry['sites']:
            site['va_int'] = int(site['va'], 16)
    fails = []
    assert not validate(extras[0], 'demo'), validate(extras[0], 'demo')
    rep = check(_synthetic_pe(bytes(code)), extras, cat)[0]
    s = rep['sites']
    if [r['state'] for r in s] != ['match', 'match', 'match']:
        fails.append('states on the reference exe: %s' % [r['state'] for r in s])
    if s[2]['overlap'] != ['core.x'] or rep['ok']:
        fails.append('a read site inside a patched core site must overlap and fail the extra')
    if s[0]['near'] != ['core.x']:
        fails.append('a calls target 8 bytes before a core patch must be near')
    if s[1]['near'] or s[1]['overlap']:
        fails.append('a site far from the core patch must be clean')
    # the harness must move: change one byte of site B and unpatch the core site
    code2 = bytearray(code)
    code2[0x41] = 0x13
    code2[0x80:0x84] = bytes(4)
    rep2 = check(_synthetic_pe(bytes(code2)), extras, cat)[0]
    if [r['state'] for r in rep2['sites']] != ['match', 'differs', 'differs'] or rep2['ok']:
        fails.append('changed bytes must read as differs: %s' % [r['state'] for r in rep2['sites']])
    if rep2['sites'][2]['overlap']:
        fails.append('an unpatched core site must not count as overlap')
    bad = dict(extras[0], id='other', category='bonus')
    if len(validate(bad, 'demo')) != 2:
        fails.append('validate must reject a wrong id and category')
    if validate(dict(extras[0], category='cheat'), 'demo'):
        fails.append('cheat must be a valid category')
    if len(validate({k: v for k, v in extras[0].items() if k != 'title'}, 'demo')) != 1:
        fails.append('validate must reject an extra without a player-facing title')
    if len(validate(dict(extras[0], description='x' * (DESCRIPTION_MAX + 1)), 'demo')) != 1:
        fails.append('validate must reject a description that is too long')
    if validate(dict(extras[0], title_de='Demo-Effekt'), 'demo'):
        fails.append('title_<lang> must be accepted')
    if len(validate(dict(extras[0], title_german='x'), 'demo')) != 1:
        fails.append('a translation key must be title_<two-letter code>')
    if len(validate(dict(extras[0], authors=[]), 'demo')) != 1:
        fails.append('validate must reject an extra without authors')
    if len(validate(dict(extras[0], source=dict(source, commit='8f8ce6c177')), 'demo')) != 1:
        fails.append('validate must reject a short (unpinned) commit')
    fails += _selftest_remote(extras[0], bytes(code), cat)
    reader = {'id': 'reader', 'sites': [{'va': '0x401012', 'len': 1, 'orig': '22', 'writes': False}]}
    far = {'id': 'far', 'sites': [{'va': '0x401050', 'len': 4, 'orig': '00000000', 'writes': True}]}
    two_readers = {'id': 'r2', 'sites': [{'va': '0x401082', 'len': 1, 'orig': 'cc', 'writes': False}]}
    got = clashes(extras + [reader, far, two_readers])
    if [(c['a'], c['b']) for c in got] != [('demo', 'reader')]:
        fails.append('clash: a write under another extra\'s guard must clash, reads alone must not: %s' % got)
    for f in fails:
        print('FAIL', f)
    print('selftest', 'FAIL' if fails else 'pass')
    return 1 if fails else 0


def _selftest_remote(inline, exe, cat):
    """sites_path: unresolved without a cache, fetched from the pinned raw URL, then read from the cache"""
    import tempfile
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        folder, cache = os.path.join(tmp, 'extras'), os.path.join(tmp, 'cache')
        manifest = {k: v for k, v in inline.items() if k != 'sites'}
        manifest['source'] = dict(inline['source'], sites_path='plugins/Demo/sites.json')
        os.makedirs(os.path.join(folder, 'demo'))
        with open(os.path.join(folder, 'demo', 'extra.json'), 'w', encoding='utf-8') as handle:
            json.dump(manifest, handle)
        got = load_extras(folder, cache)[0]
        if got['sites'] or not got.get('unresolved') or check(_synthetic_pe(exe), [got], cat)[0]['ok']:
            fails.append('an uncached sites_path must be unresolved and fail')
        asked = []

        def fetcher(url):
            asked.append(url)
            return json.dumps({'sites': inline['sites'][:2]}).encode()
        got = load_extras(folder, cache, fetch=True, fetcher=fetcher)[0]
        want = 'https://raw.githubusercontent.com/someone/demo/%s/plugins/Demo/sites.json' % ('a' * 40)
        if asked != [want] or len(got['sites']) != 2 or not check(_synthetic_pe(exe), [got], cat)[0]['ok']:
            fails.append('a fetched sites_path must come from the pinned raw URL and pass: %s' % asked)
        if len(load_extras(folder, cache)[0]['sites']) != 2:
            fails.append('a fetched site list must be read back from the cache')
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('exe', nargs='?')
    ap.add_argument('--extras', default=DEFAULT_EXTRAS)
    ap.add_argument('--catalog', default=exe_patches.DEFAULT_CATALOG)
    ap.add_argument('--cache', default=DEFAULT_CACHE)
    ap.add_argument('--fetch', action='store_true', help='download source.sites_path lists at their pinned commit')
    ap.add_argument('--json')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.exe:
        ap.error('EXE is required (or --selftest)')
    with open(args.exe, 'rb') as handle:
        data = handle.read()
    extras = load_extras(args.extras, args.cache, args.fetch)
    if not extras:
        print('no extras found in %s' % args.extras)
        return 1
    cat = exe_patches.load_catalog(args.catalog)
    report = check(data, extras, cat)
    pe = exe_patches.Pe(data)
    print_report(report, exe_patches.md5(data), len(patched_core_ranges(cat, pe)))
    clash = clashes(extras)
    if clash:
        print('\nclashes between extras (do not switch both on):')
        for c in clash:
            print('  %s %s [%s]  <->  %s %s [%s]' % (c['a'], c['a_va'], c['a_when'], c['b'], c['b_va'], c['b_when']))
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as handle:
            json.dump({'exe_md5': exe_patches.md5(data), 'extras': report, 'clashes': clash}, handle, indent=1)
    if not all(extra['ok'] for extra in report):
        return 1
    return 2 if clash else 0


if __name__ == '__main__':
    sys.exit(main())
