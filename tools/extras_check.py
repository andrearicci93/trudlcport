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
  python -I tools/extras_check.py EXE [--extras DIR] [--catalog CAT] [--json OUT]
      exit 0 = every site of every extra matches, none overlaps a core patch, no clash; 1 = an extra fails;
      2 = every extra passes on its own but two of them clash
  python -I tools/extras_check.py --selftest       synthetic PE + manifests, no game data; exit 0 = pass
The tool only reads; it prints addresses, lengths and states, never game bytes.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import exe_patches  # noqa: E402  (Pe, load_catalog, site_state)

DEFAULT_EXTRAS = os.path.join(REPO, 'extras')
NEAR = 16
CATEGORIES = ('parity', 'enhancement')


def load_extras(folder):
    """every extras/<id>/extra.json, sorted by id; raises ValueError on a malformed manifest"""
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
        if problems:
            raise ValueError('%s: %s' % (path, '; '.join(problems)))
        out.append(extra)
    return out


def validate(extra, folder):
    problems = []
    if extra.get('id') != folder:
        problems.append('id %r is not the folder name %r' % (extra.get('id'), folder))
    if extra.get('category') not in CATEGORIES:
        problems.append('category must be one of %s' % (CATEGORIES,))
    for key in ('name', 'version', 'source', 'exe', 'sites'):
        if key not in extra:
            problems.append('missing %s' % key)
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
        ok = all(r['state'] == 'match' and not r['overlap'] for r in rows)
        report.append({'id': extra['id'], 'name': extra['name'], 'version': extra['version'],
                       'category': extra['category'], 'ok': ok, 'sites': rows})
    return report


def print_report(report, exe_md5, core_count):
    print('exe md5 %s, %d patched core sites' % (exe_md5, core_count))
    for extra in report:
        print('\n%s %s (%s): %s' % (extra['name'], extra['version'], extra['category'],
                                    'OK' if extra['ok'] else 'NOT OK'))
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
    extras = [{'id': 'demo', 'name': 'Demo', 'version': '1', 'category': 'parity', 'source': '-', 'exe': '-',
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
    bad = dict(extras[0], id='other', category='qol')
    if len(validate(bad, 'demo')) != 2:
        fails.append('validate must reject a wrong id and category')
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('exe', nargs='?')
    ap.add_argument('--extras', default=DEFAULT_EXTRAS)
    ap.add_argument('--catalog', default=exe_patches.DEFAULT_CATALOG)
    ap.add_argument('--json')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.exe:
        ap.error('EXE is required (or --selftest)')
    with open(args.exe, 'rb') as handle:
        data = handle.read()
    extras = load_extras(args.extras)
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
