#!/usr/bin/env python3
"""End credits: makes movies/credits_DLC1.bik and credits_DLC2.bik from the player's own Xbox 360 files credits_DLC*.wmv.

The game stays on a black screen after the final cutscene of a chapter when its credits movie is missing. install_dlc.py
makes both movies at the end of an install; this script does the same by hand. It needs ffmpeg and numpy (bink_write.py
writes the .bik), on any system; the movies are never part of a release.

Without a .wmv the credits of the main game (movies/credits.bik) are copied under the missing name, so that the chapter can
be finished. Such a copy is replaced as soon as the .wmv is there.

  python credits_convert.py "<folder with the Xbox files>" --game "<game folder>" [--dlc 1] [--ffmpeg F] [--jobs N] [--redo]
  python credits_convert.py --selftest [--ffmpeg F]        a made-up movie, written and read back (no game data)
"""
import argparse, filecmp, os, shutil, struct, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = {'1': 12271, '2': 12181}                             # frames of the Xbox movies
MAKE, KEEP, STAND_IN, MISSING = 'make', 'keep', 'stand-in', 'missing'


def _bink():
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import bink_write
    return bink_write


def folder(game):
    """name of the game's movies folder as it is written there (Steam and GOG: Movies). On Linux movies would be a second folder, and
    under Proton the game then finds only the files in that one. With both there: the one with the game's own movies"""
    try: names = sorted(n for n in os.listdir(game) if n.lower() == 'movies' and os.path.isdir(os.path.join(game, n)))
    except OSError: names = []
    return next((n for n in names if os.path.isfile(os.path.join(game, n, 'credits.bik'))), names[0] if names else 'Movies')


def movie(game, n): return os.path.join(game, folder(game), 'credits_DLC%s.bik' % n)


def base(game): return os.path.join(game, folder(game), 'credits.bik')


def second_folders(game):
    """other movies folders beside folder(game) (Linux: movies next to Movies). A link to the same folder is none"""
    main = os.path.join(game, folder(game))
    if not os.path.isdir(main): return []
    return [n for n in sorted(os.listdir(game)) if n.lower() == 'movies' and os.path.isdir(os.path.join(game, n))
            and not os.path.islink(os.path.join(game, n)) and not os.path.samefile(os.path.join(game, n), main)]


def join_folders(game, say=print):
    """moves our credits files out of a second movies folder into the game's own one; the second folder goes only when nothing is left in
    it. A different finished movie with the same name is kept beside the other. Returns [problems]"""
    main = folder(game); bad = []
    for other in second_folders(game):
        for name in sorted(os.listdir(os.path.join(game, other))):
            src, n = os.path.join(game, other, name), name[11:12]
            if not name.lower().startswith(('credits_dlc1.bik', 'credits_dlc2.bik')) or not os.path.isfile(src) or os.path.islink(src): continue
            dst = os.path.join(game, main, 'credits_DLC' + n + name[12:].lower() if len(name) == 16 else name)
            if os.path.isfile(dst) and filecmp.cmp(src, dst, False):
                os.remove(src); say('%s/%s: the same file is in %s, removed' % (other, name, main)); continue
            if os.path.exists(dst) and (len(name) != 16 or whole(dst) and not is_stand_in(game, n)): dst += '.from_%s_%s' % (other, time.strftime('%Y%m%d_%H%M%S'))
            os.replace(src, dst); say('%s/%s moved to %s/%s' % (other, name, main, os.path.basename(dst)))
        left = sorted(os.listdir(os.path.join(game, other)))
        if not left: os.rmdir(os.path.join(game, other)); say('empty folder %s removed' % other); continue
        bad.append('there are two folders, %s and %s. The game finds only the files in one of them. Move what is left in %s into %s, then remove %s: %s%s'
                   % (main, other, other, main, other, ', '.join(left[:5]), ' and %d more' % (len(left) - 5) if len(left) > 5 else ''))
    return bad


def is_stand_in(game, n):
    """the movie is a copy of the main game's credits"""
    a, b = movie(game, n), base(game)
    return os.path.isfile(a) and os.path.isfile(b) and os.path.getsize(a) == os.path.getsize(b) and filecmp.cmp(a, b, False)


def whole(path):
    """a finished Bink movie: its header names the length of the file. Without bink_write.py: a device without numpy asks this too"""
    try:
        with open(path, 'rb') as f: head = f.read(12)
        return len(head) == 12 and head[:3] == b'BIK' and struct.unpack('<I', head[4:8])[0] + 8 == os.path.getsize(path) and head[8:] != bytes(4)
    except OSError: return False


def find(folder, n):
    """credits_DLC<n>.wmv below folder (or that file itself), None when it is not there"""
    name = 'credits_dlc%s.wmv' % n
    if folder and os.path.isfile(folder): return folder if os.path.basename(folder).lower() == name else None
    for root, dirs, files in os.walk(folder or os.devnull):
        dirs.sort()
        for f in files:
            if f.lower() == name: return os.path.join(root, f)
    return None


def plan(game, dlc, numbers=('1', '2'), redo=False):
    """[(number, what to do, the .wmv or None)]"""
    out = []
    for n in numbers:
        src = find(dlc, n); there = whole(movie(game, n)); stand = there and is_stand_in(game, n)
        if there and not stand and not (redo and src): what = KEEP
        elif src: what = MAKE
        elif stand: what = KEEP
        else: what = STAND_IN if whole(base(game)) else MISSING
        out.append((n, what, src))
    return out


def readable(ffmpeg, path):
    r = subprocess.run([ffmpeg, '-v', 'error', '-nostdin', '-xerror', '-i', path, '-f', 'null', '-'], capture_output=True, text=True, errors='replace')
    return r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[-300:]


def make(game, dlc, ffmpeg, numbers=('1', '2'), redo=False, jobs=0, say=print):
    """does what plan() says; returns ([numbers written], [problems])"""
    todo = plan(game, dlc, numbers, redo); written, bad = [], []; t0 = time.time()
    os.makedirs(os.path.join(game, folder(game)), exist_ok=True)
    movies = [(n, src) for n, what, src in todo if what == MAKE]

    def stand_in(n, why):
        if whole(base(game)):
            tmp = movie(game, n) + '.new'; shutil.copyfile(base(game), tmp); os.replace(tmp, movie(game, n)); written.append(n)
            say('End credits of DLC %s: %s; the credits of the main game play instead.' % (n, why))
        else: bad.append('credits_DLC%s.bik is missing (%s): the game stays on a black screen after the final cutscene' % (n, why))
    if movies:
        import concurrent.futures as cf
        B = _bink(); jobs = max(1, min(jobs or os.cpu_count() or 1, 2 * len(movies) + 2))
        say('End credits: making %d movie(s) from your Xbox files ...' % len(movies))
        with (cf.ProcessPoolExecutor(jobs) if jobs > 1 else cf.ThreadPoolExecutor(1)) as pool:
            started = []
            for n, src in movies:
                try: started.append((n, B.start(src, movie(game, n), ffmpeg, pool)))
                except (OSError, ValueError) as e: started.append((n, e))
            for n, job in started:
                try:
                    if isinstance(job, Exception): raise job
                    frames, size = B.finish(job); ok, why = readable(ffmpeg, movie(game, n))
                    if not ok:
                        os.remove(movie(game, n)); raise ValueError('the finished movie cannot be read: %s' % why)
                    if frames != FRAMES[n]: say('note: credits_DLC%s.wmv has %d frames, the known file %d' % (n, frames, FRAMES[n]))
                    written.append(n); say('End credits of DLC %s: %d frames, %.0f MB' % (n, frames, size / 1e6))
                except Exception as e:                        # one bad movie must not stop the install
                    say('End credits of DLC %s: %s' % (n, e))
                    if not whole(movie(game, n)): stand_in(n, 'the movie could not be made')
        say('End credits: %.0f s' % (time.time() - t0))
    for n, what, _ in todo:
        if what == STAND_IN: stand_in(n, 'credits_DLC%s.wmv is not in your Xbox files' % n)
        elif what == MISSING: stand_in(n, 'no credits_DLC%s.wmv' % n)
    return sorted(written), bad


def selftest(ffmpeg):
    """a movie with still, fading and moving parts and a tone: written, read back by ffmpeg, compared; the plan and the stand-in"""
    import numpy as np
    B = _bink(); fails = []
    with tempfile.TemporaryDirectory() as tmp:
        game, dlc = os.path.join(tmp, 'game'), os.path.join(tmp, 'xbox'); os.makedirs(os.path.join(game, 'Movies')); os.makedirs(dlc)
        src = os.path.join(dlc, 'credits_DLC1.wmv')
        subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=1280x720:r=30:d=4', '-f', 'lavfi', '-i', 'testsrc=s=320x176:r=30:d=4',
                        '-f', 'lavfi', '-i', 'sine=f=440:r=44100:d=4', '-filter_complex', '[1]fade=in:20:20,fade=out:70:20[t];[0][t]overlay=400:200:shortest=1',
                        '-c:v', 'wmv2', '-b:v', '4M', '-c:a', 'wmav2', '-ac', '2', '-f', 'asf', src], check=True)
        if [x[1] for x in plan(game, dlc)] != [MAKE, MISSING]: fails.append('plan of an empty game folder: %s' % plan(game, dlc))
        written, bad = make(game, dlc, ffmpeg, jobs=2)
        if written != ['1'] or len(bad) != 1: fails.append('make: written %s, problems %s' % (written, bad))
        else:
            out = movie(game, '1'); h = B.read_header(out)
            if (h['width'], h['height'], h['tracks']) != (1280, 720, 1): fails.append('header %s' % h)
            raw = lambda p, *o: np.frombuffer(subprocess.run([ffmpeg, '-v', 'error', '-i', p, *o, '-'], stdout=subprocess.PIPE, check=True).stdout,
                                              np.uint8 if '0:v' in o else np.int16).astype(np.int16 if '0:v' in o else float)
            v = ['-map', '0:v', '-r', '30', '-pix_fmt', 'yuv420p', '-f', 'rawvideo']; a, b = raw(src, *v), raw(out, *v)
            if len(a) != len(b) or np.abs(a - b).max() > B.THRESHOLD: fails.append('picture: %d / %d bytes, worst difference %s' % (len(a), len(b), np.abs(a - b).max() if len(a) == len(b) else '-'))
            s = ['-map', '0:a', '-ar', '44100', '-f', 's16le']; a, b = raw(src, *s), raw(out, *s)
            b = b[:len(a)]; snr = 10 * np.log10((a * a).sum() / max(((a - b) ** 2).sum(), 1))
            if snr < 20: fails.append('sound: %.1f dB' % snr)
            one = open(out, 'rb').read(); make(game, dlc, ffmpeg, ('1',), redo=True, jobs=1)
            if open(out, 'rb').read() != one: fails.append('one process and two make different files')
            shutil.copyfile(out, base(game)); os.remove(out)
            if [x[1] for x in plan(game, None)] != [STAND_IN] * 2 or make(game, None, ffmpeg)[0] != ['1', '2'] or not is_stand_in(game, '2'):
                fails.append('without the .wmv the main game\'s credits must be copied')
            if [x[1] for x in plan(game, dlc)] != [MAKE, KEEP]: fails.append('a stand-in gives way to the .wmv: %s' % plan(game, dlc))
            open(base(game), 'ab').write(b'x')
            if [x[1] for x in plan(game, dlc)] != [KEEP, KEEP]: fails.append('a finished movie stays: %s' % plan(game, dlc))
            open(out, 'r+b').truncate(5000)
            if plan(game, dlc)[0][1] != MAKE: fails.append('a cut movie is made again')
        fails += selftest_rows(B)
        if os.listdir(game) != ['Movies']: fails.append('the movies must go into the folder that is there: %s' % os.listdir(game))
        if [f for f in os.listdir(os.path.join(game, 'Movies')) if not f.endswith('.bik')]: fails.append('files left over: %s' % os.listdir(os.path.join(game, 'Movies')))
        two = os.path.join(tmp, 'two'); os.makedirs(os.path.join(two, 'Movies')); open(os.path.join(two, 'Movies', 'credits.bik'), 'wb').close()
        os.makedirs(os.path.join(two, 'movies'), exist_ok=True)      # a second folder only where upper and lower case differ
        if folder(two) != 'Movies' or folder(tmp) != 'Movies': fails.append('folder: %s, %s' % (folder(two), folder(tmp)))
        fails += selftest_join(two)
    for f in fails: print('FAIL', f)
    print('credits_convert selftest', 'FAIL' if fails else 'pass'); return 1 if fails else 0


def selftest_rows(B):
    """block types: one row in each count, also where many rows are alike (ModLoader's binkw32.dll has room for one row)"""
    import numpy as np
    types = np.full((90, 160), B.SKIP); types[40, 10:20] = B.FILL; types[60:70] = B.FILL
    data = [bytes(int((r == B.FILL).sum())) for r in types]; sizes = []; put = B.put_types
    B.put_types = lambda o, row, bits: (sizes.append(len(row)), put(o, row, bits))
    try: B.plane_bits(types, data)
    finally: B.put_types = put
    return [] if sizes == [160] * 90 else ['block types: %d counts, the longest %d; wanted one row of 160 in each of 90' % (len(sizes), max(sizes))]


def selftest_join(game):
    """two movies folders become one, nothing that is not ours is touched (only where upper and lower case differ)"""
    if len(os.listdir(game)) < 2: return [] if not second_folders(game) and not join_folders(game, str) else ['one folder was taken for two']
    put = lambda rel, data: open(os.path.join(game, rel), 'wb').write(data)
    has = lambda: {os.path.join(r, f)[len(game) + 1:].replace(os.sep, '/'): open(os.path.join(r, f), 'rb').read() for r, _, fs in os.walk(game) for f in fs}
    fails = []; put('Movies/credits.bik', b'own'); put('Movies/credits_DLC2.bik', b'own')          # DLC 2: a stand-in
    put('movies/credits_DLC1.bik', b'one'); put('movies/credits_DLC2.bik', b'two'); put('movies/credits_DLC1.bik.removed_1', b'old')
    want = {'Movies/credits.bik': b'own', 'Movies/credits_DLC1.bik': b'one', 'Movies/credits_DLC2.bik': b'two', 'Movies/credits_DLC1.bik.removed_1': b'old'}
    if join_folders(game, str) or has() != want or os.path.exists(os.path.join(game, 'movies')): fails.append('join: %s' % has())
    os.makedirs(os.path.join(game, 'movies')); put('movies/credits_DLC1.bik', b'one'); put('movies/mine.bik', b'mine')
    if len(join_folders(game, str)) != 1 or has() != dict(want, **{'movies/mine.bik': b'mine'}): fails.append('join, a file that is not ours: %s' % has())
    os.remove(os.path.join(game, 'movies', 'mine.bik')); os.rmdir(os.path.join(game, 'movies')); os.symlink('Movies', os.path.join(game, 'movies'))
    if join_folders(game, str) or has() != want: fails.append('join, a link to the same folder: %s' % has())
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dlc_folder', nargs='?', help='folder with the Xbox files (searched for credits_DLC1.wmv / credits_DLC2.wmv)')
    ap.add_argument('--game', help='game folder'); ap.add_argument('--dlc', choices=('1', '2'), help='only this DLC')
    ap.add_argument('--ffmpeg', default=os.environ.get('TRU_FFMPEG')); ap.add_argument('--jobs', '-j', type=int, default=0)
    ap.add_argument('--redo', action='store_true', help='make movies again that are there'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(); ff = a.ffmpeg or shutil.which('ffmpeg')
    if not ff: sys.exit('ffmpeg not found: https://ffmpeg.org/download.html, or --ffmpeg "<path>"')
    if a.selftest: return selftest(ff)
    if not a.game or not a.dlc_folder: ap.error('the folder with the Xbox files and --game are needed')
    if not os.path.isfile(os.path.join(a.game, 'tru.exe')): sys.exit('Not a TRU game folder (no tru.exe): %s' % a.game)
    if not os.path.exists(a.dlc_folder): sys.exit('Folder not found: %s' % a.dlc_folder)
    numbers = (a.dlc,) if a.dlc else ('1', '2'); two = join_folders(a.game)
    for n, what, _ in plan(a.game, a.dlc_folder, numbers, a.redo):
        if what == KEEP: print('credits_DLC%s.bik is there already (--redo makes it again)' % n)
    written, bad = make(a.game, a.dlc_folder, ff, numbers, a.redo, a.jobs)
    for b in two + bad: print('PROBLEM:', b)
    return 1 if two + bad else 0


if __name__ == '__main__':
    sys.exit(main())
