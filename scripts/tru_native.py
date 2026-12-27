#!/usr/bin/env python3
"""The ready-made native library of the installer (tools/native/trufast.c): which file fits this PC, and getting it.

The library is optional: without it the Python code gives the same files, many times slower. Not every PC can build it
(SteamOS has no compiler), so a release of the port can carry it. docs/data/native_library.json names the release, the
file per platform, its size and its SHA-256. While its "tag" is null there is no such release and nothing is offered.
Rules: a download only after a yes (install_dlc.py --wizard asks, together with the other missing tools; --fetch-tools or
--native-library get say it up front); a file with
another size or SHA-256 is not written; a library that is there and loads is never replaced; a new one must pass
tools/trufast.py --selftest, else it is put aside under another name and the installer runs without it.

  python -I scripts/tru_native.py                    what is here and what the release has (reads only)
  python -I scripts/tru_native.py get [--from FILE]  get it, or take a file that was downloaded by hand
  python -I scripts/tru_native.py pin --tag TAG [--repo URL] KEY=FILE [KEY=FILE ...]
                                                     for a release: write docs/data/native_library.json from the built files
  python -I scripts/tru_native.py --selftest         made-up files and a server on this PC; no game data, no internet
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import sysconfig
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join('docs', 'data', 'native_library.json')
FILES = {'win-amd64': 'trufast.dll', 'linux-x86_64': 'trufast.so'}      # sysconfig.get_platform() of the Python: name in tools/native/
UPSTREAM = 'https://github.com/andrearicci93/trudlcport'
PROOF_SECONDS = 300


class Problem(Exception):
    """the library cannot be taken; the installer goes on without it"""


def sha256(data): return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, 'rb') as f: return f.read()


def source_sha256(repo=REPO):
    """SHA-256 over the C source of the library (names and bytes, line ends as LF): tells whether a file was built from it"""
    base = os.path.join(repo, 'tools', 'native'); names = ['trufast.c']
    for folder, _, files in os.walk(os.path.join(base, 'libdeflate')):
        names += [os.path.relpath(os.path.join(folder, n), base).replace(os.sep, '/') for n in files if n.endswith(('.c', '.h'))]
    h = hashlib.sha256()
    for n in sorted(names): h.update(n.encode() + b'\0' + read(os.path.join(base, n)).replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()


def load_pins(repo=REPO):
    with open(os.path.join(repo, PINS), encoding='utf-8') as f: return json.load(f)


def offered(pins, key):
    """the release file for this platform, None: no release yet, or none for it"""
    return pins['files'].get(key) if pins.get('tag') else None


def url_of(pins, asset): return '%s/releases/download/%s/%s' % (pins['repo'], pins['tag'], asset['name'])


def place(repo, key): return os.path.join(repo, 'tools', 'native', FILES[key])


def _child(repo, *args):
    """(exit code, output) of this Python in a process of its own: a library this process loaded could not be moved on Windows"""
    env = {k: v for k, v in os.environ.items() if k != 'TRU_NO_NATIVE'}
    r = subprocess.run([sys.executable, '-I', *args], cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=PROOF_SECONDS)
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def loads(repo=REPO):
    """True when tools/trufast.py finds a library that loads. Problem: this Python cannot tell (numpy is missing)"""
    code = 'import sys; sys.path.insert(0, sys.argv[1]); import trufast; sys.exit(0 if trufast.lib is not None else 3)'
    code, text = _child(repo, '-c', code, os.path.join(repo, 'tools'))
    if code not in (0, 3):
        raise Problem('this Python cannot use the library (%s): start with install.bat / install.sh, or the Python of the installer' % (text.strip().splitlines() or ['no output'])[-1])
    return code == 0


def prove(repo=REPO):
    """Problem unless the self test of the library passes"""
    code, text = _child(repo, os.path.join('tools', 'trufast.py'), '--selftest')
    if code: raise Problem('its self test failed: %s' % (text.strip().splitlines() or ['no output'])[-1])


def state(repo=REPO, key=None, check=loads):
    """dict(key, have, asset, url, pins): have = a library is here and loads; asset = the release file for this PC or None"""
    key = key or sysconfig.get_platform(); pins = load_pins(repo); asset = offered(pins, key) if key in FILES else None
    return dict(key=key, have=check(repo), asset=asset, url=asset and url_of(pins, asset), pins=pins)


def _download(url, most):
    """at most `most` bytes: a wrong file is not read to its end. In a self test (TRU_TEST_LOCK) only from this PC"""
    if os.environ.get('TRU_TEST_LOCK') and not url.startswith('http://127.0.0.1:'): raise Problem('no download in a self test')
    with urllib.request.urlopen(url, timeout=60) as r: return r.read(most)


def aside(path, word):
    """rename a file so that nothing loads it; the new name"""
    new = '%s.%s_%s' % (path, word, time.strftime('%Y%m%d_%H%M%S')); os.replace(path, new); return new


def get(st, repo=REPO, source=None, downloader=_download, proof=prove):
    """the release file for this PC checked, written to tools/native/ and proved; source: a file downloaded by hand.
    Returns its path. Problem: nothing new is in use"""
    asset = st['asset']; path = place(repo, st['key']) if st['key'] in FILES else None
    if st['have']: raise Problem('a library is here already and works; it is not replaced')
    if not asset: raise Problem('there is no ready-made library for %s in a release' % st['key'])
    try: data = read(source) if source else downloader(st['url'], asset['size'] + 1)
    except Exception as e: raise Problem('%s could not be read: %s' % (source or st['url'], e))
    if len(data) != asset['size'] or sha256(data) != asset['sha256']:
        raise Problem('%s is not the file this installer knows (SHA-256 %s, expected %s): not used' % (asset['name'], sha256(data), asset['sha256']))
    part = path + '.part'
    try:
        with open(part, 'wb') as f: f.write(data)
        if os.path.isfile(path): aside(path, 'replaced')       # one that does not load
        os.replace(part, path)
    except OSError as e: raise Problem('%s cannot be written: %s' % (path, e))
    try: proof(repo)
    except (Problem, OSError, subprocess.TimeoutExpired) as e:
        raise Problem('%s does not work on this PC (%s); put aside as %s' % (asset['name'], e, os.path.basename(aside(path, 'not_used'))))
    return path


def offer(ui, choice='ask', offline=False, repo=REPO, st=None, getter=get):
    """the step of the guided mode; choice: ask / get / skip. Never stops the install. True when a library is in use"""
    try: st = st or state(repo)
    except (Problem, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
        ui.say('Native library: not checked (%s)' % e); return False
    if st['have']: ui.say('Native library: here, the fast way is used'); return True
    slow = 'Native library: not here. The install gives the same files without it, but takes many times longer.'
    if not st['asset']: ui.say(slow); return False
    ui.say('%s\nThe release has it ready: %s, %d KB, from %s' % (slow, st['asset']['name'], (st['asset']['size'] + 1023) // 1024, st['url']))
    if offline or choice == 'skip' or (choice == 'ask' and ui.yes):
        ui.say('Not downloaded (%s).' % ('--offline' if offline else '--native-library get would take it')); return False
    if choice == 'ask' and not ui.yesno('Download it now (its SHA-256 is checked)?', True): return False
    try: getter(st, repo)
    except Problem as e: ui.say('Not used: %s.\nThe install goes on without it.' % e); return False
    ui.say('Native library: downloaded, SHA-256 and self test are right, the fast way is used'); return True


def release_row(key=None, repo=REPO):
    """the line of the release file for a platform (tru_tools.row), whether a library is here or not; None: there is none"""
    import tru_tools
    try: pins = load_pins(repo); asset = offered(pins, key or sysconfig.get_platform())
    except (OSError, ValueError, KeyError): return None
    return asset and tru_tools.row('trufast', pins['tag'], asset['size'], pins['repo'].split('//')[-1])


def row(repo=REPO):
    """the line of the question about missing tools, None: nothing to offer"""
    try: return None if loads(repo) else release_row(repo=repo)
    except (Problem, OSError, subprocess.TimeoutExpired): return None


def pin(tag, items, url=UPSTREAM, repo=REPO):
    """write the pins from the built files; items: [(platform, file)]"""
    files = {}
    for key, path in items:
        if key not in FILES: raise Problem('unknown platform %s (known: %s)' % (key, ', '.join(FILES)))
        data = read(path); stem, end = os.path.splitext(FILES[key])
        files[key] = dict(name='%s-%s%s' % (stem, key, end), size=len(data), sha256=sha256(data))
    pins = dict(what=load_pins(repo)['what'], repo=url, tag=tag, source_sha256=source_sha256(repo), files=files)
    with open(os.path.join(repo, PINS), 'w', encoding='utf-8', newline='\n') as f: json.dump(pins, f, indent=1); f.write('\n')
    return pins


def report(st):
    print('platform %s; library: %s' % (st['key'], 'here, it loads' if st['have'] else 'not here'))
    if not st['pins'].get('tag'): print('release: none names a ready-made library yet')
    elif not st['asset']: print('release %s: no file for this platform' % st['pins']['tag'])
    else: print('release %s: %s, %d bytes, SHA-256 %s\n  %s' % (st['pins']['tag'], st['asset']['name'], st['asset']['size'], st['asset']['sha256'], st['url']))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='cmd'); g = sub.add_parser('get'); g.add_argument('--from', dest='source', metavar='FILE')
    p = sub.add_parser('pin'); p.add_argument('--tag', required=True); p.add_argument('--repo', default=UPSTREAM); p.add_argument('files', nargs='+', metavar='KEY=FILE')
    a = ap.parse_args(argv)
    if a.selftest: return selftest()
    try:
        if a.cmd == 'pin':
            for key, q in pin(a.tag, [f.split('=', 1) for f in a.files], a.repo)['files'].items(): print('%-13s upload as %-27s %7d bytes  %s' % (key, q['name'], q['size'], q['sha256']))
            return 0
        st = state()
        if a.cmd == 'get': print('ready: %s' % get(st, source=a.source))
        else: report(st)
        return 0
    except (Problem, OSError, ValueError) as e: print('STOPPED: %s' % e); return 1


# ------------------------------------------------------------------ self test
class _Ui:
    """the guided mode's Ui with given answers"""
    def __init__(self, yes=False, answer=True): self.yes, self.answer, self.said, self.asked = yes, answer, [], 0
    def say(self, text): self.said.append(text)
    def yesno(self, question, default=True): self.asked += 1; return self.answer


def _serve(folder):
    """a web server on this PC only, with the requests it got"""
    import functools, http.server, threading
    hits = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): hits.append(self.path)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, 'http://127.0.0.1:%d' % server.server_port, hits


def selftest():
    import tempfile
    bad = []; n = 0
    def chk(name, ok):
        nonlocal n
        n += 1; print('%-4s %s' % ('ok' if ok else 'FAIL', name)); bad.extend([] if ok else [name])
    def refused(f, *words):
        try: f()
        except Problem as e: return all(w in str(e) for w in words)
        return False
    def broken(repo): raise Problem('made to fail')
    real = load_pins(); key = 'linux-x86_64'; good = b'\x7fELF made up' * 99
    chk('the pins of this repository: readable, known platforms, whole SHA-256', set(real['files']) <= set(FILES) and
        all(len(q['sha256']) == 64 and q['size'] > 0 for q in real['files'].values()) and bool(real['files']) == bool(real['tag']))
    chk('a release named there was built from this C source', not real['tag'] or real['source_sha256'] == source_sha256())
    with tempfile.TemporaryDirectory() as t:
        repo, web = os.path.join(t, 'repo'), os.path.join(t, 'web'); native = os.path.join(repo, 'tools', 'native')
        for d in (os.path.join(repo, 'docs', 'data'), native, os.path.join(web, 'releases', 'download', 'v1')): os.makedirs(d)
        with open(os.path.join(native, 'trufast.c'), 'wb') as f: f.write(b'int a;\r\n')
        with open(os.path.join(repo, PINS), 'w') as f: json.dump(dict(what='test', repo='', tag=None, source_sha256=None, files={}), f)
        built = os.path.join(t, 'built.so'); path = place(repo, key)
        with open(built, 'wb') as f: f.write(good)
        no, yes = (lambda r: False), (lambda r: True)
        server, base, hits = _serve(web)
        try:
            none = state(repo, key, no); ui = _Ui()
            chk('no release yet: nothing offered, no question', none['asset'] is None and not offer(ui, 'ask', False, repo, none) and not ui.asked and 'longer' in ui.said[0])
            chk('no release yet: get refuses', refused(lambda: get(none, repo), 'no ready-made library'))
            pins = pin('v1', [(key, built)], base, repo); asset = pins['files'][key]; target = os.path.join(web, 'releases', 'download', 'v1', asset['name'])
            before = pins['source_sha256']
            with open(os.path.join(native, 'trufast.c'), 'wb') as f: f.write(b'int a;\n')
            same = source_sha256(repo) == before
            with open(os.path.join(native, 'trufast.c'), 'wb') as f: f.write(b'int b;\n')
            chk('source SHA-256: line ends do not count, a change does', same and source_sha256(repo) != before)
            st = state(repo, key, no)
            chk('a platform without a file: nothing offered', state(repo, 'macosx-11.0-arm64', no)['asset'] is None and state(repo, 'win-amd64', no)['asset'] is None)
            for name, ui, choice, offline in (('--yes', _Ui(True), 'ask', False), ('answer no', _Ui(answer=False), 'ask', False), ('--offline', _Ui(), 'get', True), ('skip', _Ui(), 'skip', False)):
                chk('%s: no download' % name, not offer(ui, choice, offline, repo, st) and not hits and not os.path.exists(path))
            chk('a release without the file: refused, the install goes on', not offer(_Ui(), 'ask', False, repo, st) and len(hits) > 0 and not os.path.exists(path))
            for name, data in (('changed byte', good[:-1] + b'!'), ('cut off', good[:-5]), ('longer', good * 2)):
                with open(target, 'wb') as f: f.write(data)
                chk('%s: not written' % name, refused(lambda: get(st, repo, proof=no), 'SHA-256') and os.listdir(native) == ['trufast.c'])
            with open(target, 'wb') as f: f.write(good)
            chk('self test fails: put aside, not in use', refused(lambda: get(st, repo, proof=broken), 'made to fail', 'not_used') and not os.path.exists(path) and len(os.listdir(native)) == 2)
            ui = _Ui(); ok = offer(ui, 'ask', False, repo, st, lambda s, r: get(s, r, proof=no))
            chk('answer yes: downloaded, the right bytes, no part file', ok and ui.asked == 1 and read(path) == good and not os.path.exists(path + '.part'))
            with open(path, 'wb') as f: f.write(b'old one that does not load')
            get(st, repo, proof=no); kept = [q for q in os.listdir(native) if '.replaced_' in q]
            chk('one that does not load: kept under another name', read(path) == good and len(kept) == 1 and read(os.path.join(native, kept[0])).startswith(b'old one'))
            mine = state(repo, key, yes); count = len(hits); ui = _Ui()
            chk('one that works: never replaced, no question, no download', refused(lambda: get(mine, repo), 'not replaced') and offer(ui, 'get', False, repo, mine) and not ui.asked and len(hits) == count)
            os.remove(path); ui = _Ui(True)
            chk('--yes with --native-library get: downloaded without a question', offer(ui, 'get', False, repo, st, lambda s, r: get(s, r, proof=no)) and not ui.asked and read(path) == good)
            chk('the line for the question about missing tools', release_row(key, repo) == dict(name='trufast', version='v1', size=len(good), source=base.split('//')[-1]) and
                release_row('macosx-11.0-arm64', repo) is None and release_row(key, t) is None)
            count = len(hits); os.makedirs(os.path.join(repo, 'tools'), exist_ok=True)
            with open(os.path.join(repo, 'tools', 'trufast.py'), 'w') as f: f.write('import no_such_module')
            chk('a Python without numpy: said before any download', refused(lambda: state(repo, key), 'this Python cannot use', 'install.bat') and len(hits) == count)
            os.remove(path); count = len(hits)
            chk('--from FILE: the same checks, no download', get(st, repo, source=built, proof=no) == path and len(hits) == count and refused(lambda: get(st, repo, source=os.path.join(native, 'trufast.c')), 'SHA-256'))
        finally: server.shutdown(); server.server_close()
    print('selftest: %d / %d ok' % (n - len(bad), n)); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
