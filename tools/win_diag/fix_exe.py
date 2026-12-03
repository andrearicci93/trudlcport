#!/usr/bin/env python3
"""Brings tru.exe to the state of the TRU DLC port (build B270_acqua), fully automatic.

1. if the correct unpacked exe (MD5 56d1ce2d...) is missing, rebuilds it with Steamless (--realign) from the original Steam exe;
2. applies the binary patch (tru.exe.bsdiff) and checks the final MD5 (2b7ee74c...);
3. saves the backup (tru.exe.steam_original) and updates trudlcport_install.json.
No Xbox files needed. Requirements: Python 3.9+ and  python -m pip install bsdiff4 (installed automatically if there is internet).
  python fix_exe.py [--game "C:/.../Tomb Raider Underworld"]      applies the fix
  python fix_exe.py --restore                                      puts the exe back as it was before
If the game folder requires administrator rights, it relaunches itself with an elevation prompt.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile

PATCHED = '2b7ee74c37394be208195efd0952cd5f'     # port exe (B269/B270)
UNPACKED = '56d1ce2dffa62f16354063da2df44d5a'     # Steam v1.1 unpacked with Steamless --realign
STEAM = 'b36da327a320eab8b5c8464b27685840'        # Steam v1.1 original
RECORD = 'trudlcport_install.json'
DEFAULT = r'C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld'
HERE = os.path.dirname(os.path.abspath(__file__))
SL_URL = 'https://github.com/atom0s/Steamless/releases/download/v3.1.0.5/Steamless.v3.1.0.5.-.by.atom0s.zip'


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def running():
    try:
        o = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq tru.exe'], capture_output=True, text=True).stdout
        return 'tru.exe' in o.lower()
    except Exception:
        return False


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return True


def writable(g):
    t = os.path.join(g, '.trudiag_write_test')
    try:
        open(t, 'w').write('x'); os.remove(t); return True
    except Exception:
        return False


def elevate():
    """relaunches this script as administrator in a new window (it stays open when done)"""
    import ctypes
    args = ' '.join('"%s"' % a for a in sys.argv[1:])
    cmd = '/c ""%s" "%s" %s & pause"' % (sys.executable, os.path.abspath(__file__), args)
    r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', 'cmd.exe', cmd, None, 1)
    if r <= 32:
        sys.exit('Elevation refused. Restart DIAG.bat with "Run as administrator".')
    print('Relaunched as administrator in another window: continue there.')
    sys.exit(0)


def save_record(g, extra=None, exe_backup=None):
    p = os.path.join(g, RECORD)
    if not os.path.isfile(p):
        return
    rec = json.load(open(p))
    if extra:
        rec.setdefault('extra', {}).update(extra)
    if exe_backup and not rec.get('exe_backup'):
        rec['exe_backup'] = exe_backup
    json.dump(rec, open(p, 'w'), indent=1)


def get_steamless(work):
    """returns the path of a ready-to-use Steamless.CLI.exe (local zip, otherwise downloaded from GitHub)"""
    z = None
    for c in (os.path.join(HERE, 'backends', 'steamless', 'sl.zip'), os.path.join(HERE, 'sl.zip')):
        if os.path.isfile(c):
            z = c; break
    if not z:
        print('Steamless not included: downloading it from GitHub...')
        z = os.path.join(work, 'sl.zip')
        try:
            import urllib.request
            urllib.request.urlretrieve(SL_URL, z)
        except Exception as e:
            sys.exit('ERROR: cannot download Steamless (%s). Put it manually in backends\\steamless\\sl.zip.' % e)
    d = os.path.join(work, 'steamless')
    zipfile.ZipFile(z).extractall(d)
    api = os.path.join(d, 'Plugins', 'Steamless.API.dll')
    if os.path.isfile(api):
        shutil.copy2(api, d)          # the CLI wants the API next to the executable
    cli = os.path.join(d, 'Steamless.CLI.exe')
    if not os.path.isfile(cli):
        sys.exit('ERROR: Steamless.CLI.exe not found in the zip.')
    return cli


def make_unpacked(g, original):
    """Steamless on the original exe -> unpacked exe with MD5 UNPACKED. Returns the path in the temporary folder."""
    work = tempfile.mkdtemp(prefix='trudiag_')
    cli = get_steamless(work)
    for opts in (['--realign'], ['--realign', '--recalcchecksum']):
        src = os.path.join(work, 'tru.exe')
        shutil.copy2(original, src)
        out = src + '.unpacked.exe'
        if os.path.isfile(out):
            os.remove(out)
        print('Steamless %s on %s ...' % (' '.join(opts), os.path.basename(original)))
        r = subprocess.run([cli, '--quiet'] + opts + [src], capture_output=True, text=True, cwd=os.path.dirname(cli))
        if os.path.isfile(out) and md5(out) == UNPACKED:
            print('  OK: unpacked exe with MD5 %s' % UNPACKED)
            return out
        print('  MD5 obtained: %s' % (md5(out) if os.path.isfile(out) else 'no file (%s)' % (r.stdout[-300:] + r.stderr[-300:]).strip()))
    sys.exit('ERROR: Steamless did not produce the expected exe (MD5 %s). Send the text above.' % UNPACKED)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game', default=DEFAULT)
    ap.add_argument('--patch', default=os.path.join(HERE, 'tru.exe.bsdiff'))
    ap.add_argument('--restore', action='store_true')
    a = ap.parse_args()
    g = a.game.rstrip('\\/')
    exe = os.path.join(g, 'tru.exe')
    if not os.path.isfile(exe):
        sys.exit('ERROR: tru.exe not found in %s (use --game)' % g)
    if running():
        sys.exit('ERROR: tru.exe is running: close the game and try again.')
    if not writable(g):
        if is_admin():
            sys.exit('ERROR: game folder not writable even as administrator: %s' % g)
        print('The game folder requires administrator rights.')
        elevate()
    cur = md5(exe)
    print('current tru.exe: MD5 %s' % cur)
    ts = time.strftime('%Y%m%d_%H%M%S')

    if a.restore:
        bk = os.path.join(g, 'tru.exe.steam_original')
        if not os.path.isfile(bk):
            try:
                bk = os.path.join(g, json.load(open(os.path.join(g, RECORD))).get('exe_backup') or 'tru.exe.steam_original')
            except Exception:
                pass
        if not os.path.isfile(bk):
            sys.exit('No exe backup to restore.')
        if cur != STEAM:
            shutil.copy2(exe, os.path.join(g, 'tru.exe.patched_%s' % ts))
        shutil.copy2(bk, exe)
        print('Original exe restored (the patched exe is saved as tru.exe.patched_%s).' % ts)
        return

    if cur == PATCHED:
        print('OK: tru.exe is already the port\'s patched exe. Nothing to do.')
        save_record(g, extra={'tru.exe': PATCHED})
        return

    if not os.path.isfile(a.patch):
        sys.exit('ERROR: missing %s' % a.patch)
    try:
        import bsdiff4
    except ImportError:
        print('Module bsdiff4 missing: trying to install it (needs internet)...')
        subprocess.call([sys.executable, '-m', 'pip', 'install', 'bsdiff4'])
        try:
            import bsdiff4
        except ImportError:
            sys.exit('ERROR: install it manually:  python -m pip install bsdiff4')

    # 1) correct unpacked exe
    unp = os.path.join(g, 'tru.exe.unpacked.exe')
    cands = [unp, exe, os.path.join(g, 'tru.exe.steam_original.unpacked.exe')]
    src = next((c for c in cands if os.path.isfile(c) and md5(c) == UNPACKED), None)
    if not src:
        if os.path.isfile(unp):
            print('tru.exe.unpacked.exe present but with MD5 %s (expected %s): made without the Steamless --realign option.' % (md5(unp), UNPACKED))
        original = next((c for c in (exe, os.path.join(g, 'tru.exe.steam_original')) if os.path.isfile(c) and md5(c) == STEAM), None)
        if not original:
            sys.exit('ERROR: no original Steam tru.exe (MD5 %s) to unpack. Use Steam\'s "Verify integrity of game files" and run again.' % STEAM)
        src = make_unpacked(g, original)
        if os.path.isfile(unp):
            shutil.copy2(unp, unp + '.old_%s' % ts)
        shutil.copy2(src, unp)
        print('Written %s' % unp)

    # 2) patch + check
    out = bsdiff4.patch(open(src, 'rb').read(), open(a.patch, 'rb').read())
    h = hashlib.md5(out).hexdigest()
    if h != PATCHED:
        sys.exit('ERROR: result has MD5 %s instead of %s. No file changed.' % (h, PATCHED))

    # 3) backup, write, record
    bk = os.path.join(g, 'tru.exe.steam_original')
    if cur == STEAM and not os.path.isfile(bk):
        shutil.copy2(exe, bk); bkname = 'tru.exe.steam_original'
    elif os.path.isfile(bk):
        bkname = 'tru.exe.steam_original'
        shutil.copy2(exe, os.path.join(g, 'tru.exe.before_fix_%s' % ts))
    else:
        bkname = 'tru.exe.before_fix_%s' % ts
        shutil.copy2(exe, os.path.join(g, bkname))
    tmp = exe + '.new'
    open(tmp, 'wb').write(out)
    os.replace(tmp, exe)
    save_record(g, extra={'tru.exe': PATCHED}, exe_backup=bkname)
    print('')
    print('DONE: tru.exe patched (MD5 %s). Backup of the previous exe: %s' % (PATCHED, bkname))
    print('Now start the game from Steam and test again (wall-run / trousers). To undo: python fix_exe.py --restore')
    print('Note: if Steam "verifies the integrity" of the files, it puts the original exe back: run the fix again.')


if __name__ == '__main__':
    main()
