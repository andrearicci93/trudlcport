# Self-test of the kit's tru.exe entry (build_patches_kit.exe_plan / write_exe, patch_audit, kit_inspect), no game data:
#  1. an exe the catalogue and the recipe know is only named (rel, md5, size, profile; format 4), a patch of an earlier build
#     goes from the kit folder;
#  2. another exe needs --exe and --exe-source and gets a bsdiff4 patch (format 3); every wrong call stops with a message;
#  3. the readers of the kit (patch_audit.py, kit_inspect.py stats / exesites) take a kit without an exe patch.
# usage: python -I tools/release/test_exe_entry.py   (exit 0 = all checks passed)
import argparse, contextlib, hashlib, io, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bsdiff4
import build_patches_kit as K

I = K.I
PORT = 'c2b13f5faef10b10eae89ae202085c47'       # profile b318 of the real catalogue
RESULTS = []


def check(name, cond):
    """record and print one check"""
    RESULTS.append(bool(cond))
    print('  %s %s' % ('ok  ' if cond else 'FAIL', name))


def options(**given):
    """the exe options of the builder"""
    return argparse.Namespace(**dict(dict(exe=None, exe_md5=None, exe_source=None, exe_check=None, dlc='nowhere', out=None), **given))


def stops(want, **given):
    """exe_plan stops with a message that holds every word of want"""
    try: K.exe_plan(options(**given))
    except SystemExit as e: return all(w in str(e) for w in want)
    return False


def run(script, *args):
    """a tool of this repository as a process: exit code, output"""
    p = subprocess.run([sys.executable, '-I', '-X', 'utf8', script] + list(args), capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout + p.stderr


def put(path, data):
    """write a file, return its path"""
    with open(path, 'wb') as f: f.write(data)
    return path


def make_kit(root, exe):
    """a kit with one patched file, one port-written file and this exe entry"""
    kit = os.path.join(root, 'kit'); os.makedirs(os.path.join(kit, 'patches'), exist_ok=True); os.makedirs(os.path.join(kit, 'authored'), exist_ok=True)
    old, new = b'player file ' * 50, b'player file ' * 40 + b'port words ' * 9
    put(os.path.join(kit, 'patches', 'a.drm.bsdiff'), bsdiff4.diff(old, new)); put(os.path.join(kit, 'authored', 'MD5.txt'), b'x')
    files = [dict(rel='pc-w/a.drm', md5=hashlib.md5(new).hexdigest(), size=len(new), dlc='dlc1', patch='patches/a.drm.bsdiff', mode='plain',
                  aux=[], source=dict(archive='pack10.000', name='a.drm', kind='xbox'), pc_also=None),
             dict(rel='MD5.txt', md5='m', size=1, dlc='dlc1', patch='authored/MD5.txt', mode='plain', aux=[], source=None, pc_also=None)]
    man = dict(format=3, build='T1', files=files, exe=exe)
    with open(os.path.join(kit, 'manifest.json'), 'w') as f: json.dump(man, f)
    return kit


def named(root):
    """an exe the installer makes itself: named only, checks 1"""
    plan = K.exe_plan(options(exe_md5=PORT))
    check('a profile needs only its md5: entry %s' % plan['entry'],
          plan['patch'] is None and plan['entry'] == dict(rel='tru.exe', md5=PORT, size=6483968, profile='b318'))
    check('--exe "" = a kit without tru.exe', K.exe_plan(options(exe='')) is None)
    XFC, book = I.exe_book()
    cat = XFC.EP.load_catalog(str(XFC.CATALOG)); newest = XFC.last_profile(cat)
    check('the newest stage of the catalogue is in the recipe: %s' % newest, book.profile(cat['profiles'][newest]['md5']) == newest)
    check('stage 54: a new section without bytes in the file adds no range and no size to the exe',
          book.recipe['profiles']['b328']['ranges'] == book.recipe['profiles']['b323']['ranges'] and book.size('b328') == book.size('b323'))
    check('no exe at hand: nothing proved, the log line says so', K.exe_proof(plan, options()) is False and 'not made here' in K.exe_text(plan))
    kit = make_kit(root, dict(rel='tru.exe', md5='old', size=1, patch='patches/tru.exe.bsdiff', source=dict(md5='s')))
    left = put(os.path.join(kit, 'patches', 'tru.exe.bsdiff'), b'exe bytes of an earlier build')
    out = io.StringIO()
    with contextlib.redirect_stdout(out): K.exe_only(options(out=kit, exe_md5=PORT))
    with open(os.path.join(kit, 'manifest.json')) as f: man = json.load(f)
    check('--exe-only: format 4, the entry without a patch, the files kept, the old exe patch gone',
          man['format'] == I.FORMAT_NO_EXE_PATCH == 4 and man['exe'] == plan['entry'] and len(man['files']) == 2 and not os.path.exists(left))
    check('the installer reads that format and finds the way by the catalogue',
          man['format'] in I.FORMATS_READ and I.exe_plan(man['exe'])['how'] == 'catalogue')
    rc, text = run(os.path.join(HERE, 'patch_audit.py'), kit)
    check('patch_audit.py: exit 0, 0 exe bytes, only the file counted (rc %d)' % rc,
          rc == 0 and '0 bytes of it carried (profile b318' in text and 'files 1 ' in text)
    inspect = os.path.join(HERE, '..', 'kit_inspect.py')
    rc, text = run(inspect, 'stats', kit)
    check('kit_inspect.py stats: exit 0, nothing missing or left over (rc %d)' % rc,
          rc == 0 and 'no patch in the kit (profile b318)' in text and 'unreferenced: none, missing: none' in text)
    rc, text = run(inspect, 'exesites', kit, left)
    check('kit_inspect.py exesites: a message, no traceback (rc %d)' % rc, rc == 1 and 'no exe patch' in text and 'Traceback' not in text)


def patched(root):
    """an exe the catalogue does not know: a patch against the Steamless output, checks 2"""
    source, target = b'steamless stand-in ' * 80, b'steamless stand-in ' * 70 + b'port code ' * 30
    exe, unpacked = put(os.path.join(root, 'new.exe'), target), put(os.path.join(root, 'unpacked.exe'), source)
    md5 = hashlib.md5(target).hexdigest()
    name, profile = list(I.exe_book()[1].recipe['profiles'].items())[-1]
    check('no exe named: says what to pass, no path that is not there', stops(['--exe-md5', '%s %s' % (name, profile['md5'][:8]), '--exe FILE']))
    check('unknown md5 without files: names the catalogue and the way out', stops(['no profile', 'exe_patches.json', '--exe-source'], exe_md5=md5))
    check('--exe that is not there', stops(['no such file'], exe=os.path.join(root, 'gone.exe')))
    check('--exe with another md5 than --exe-md5', stops([md5, PORT], exe=exe, exe_md5=PORT))
    check('--exe-source that is no Steamless output', stops([K.EXE_SRC_MD5], exe=exe, exe_source=unpacked))
    saved, K.EXE_SRC_MD5 = K.EXE_SRC_MD5, hashlib.md5(source).hexdigest()
    try: plan = K.exe_plan(options(exe=exe, exe_source=unpacked))
    finally: K.EXE_SRC_MD5 = saved
    kit = make_kit(os.path.join(root, 'p'), None); man = {}
    K.write_exe(plan, man, kit)
    with open(os.path.join(kit, man['exe']['patch']), 'rb') as f: again = bsdiff4.patch(source, f.read())
    check('an exe without a profile: format 3, a patch that gives it back', man['format'] == 3 and man['exe']['md5'] == md5 and again == target)
    kit = make_kit(os.path.join(root, 'q'), man['exe']); K.write_exe(plan, {}, kit)
    rc, text = run(os.path.join(HERE, 'patch_audit.py'), kit)
    check('patch_audit.py: the exe patch is counted as before (rc %d)' % rc, rc == 0 and 'files 2 ' in text and '.exe' in text)


def main():
    """all checks in a temporary folder"""
    with tempfile.TemporaryDirectory() as tmp:
        for test in (named, patched):
            root = os.path.join(tmp, test.__name__); os.makedirs(root)
            test(root)
    bad = RESULTS.count(False)
    print('test_exe_entry: %d checks, %d failed -> %s' % (len(RESULTS), bad, 'FAIL' if bad else 'pass'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
