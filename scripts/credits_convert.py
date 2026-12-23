#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
credits_convert.py - builds credits_DLC1.bik (Bink 1) from the Xbox 360 credits movie of DLC1 "Beneath the Ashes".

Python 3.8+ standard library only (nothing to pip-install).

It does NOT bundle or redistribute ffmpeg, RAD Video Tools, the Xbox movie or the produced .bik.

Exit code: 0 = .bik created and validated, 1 = error (see message and log).
"""
import argparse, json, os, re, shutil, struct, subprocess, sys, time

# parameterized for DLC1/DLC2 (b266): --dlc 1|2 (default 1 = original behaviour)
PROFILES = {
    '1': dict(frames=12271, dur=409.5),
    '2': dict(frames=12181, dur=406.5),
}
DLC = '1'
SRC_NAME = 'credits_DLC1.wmv'
OUT_NAME = 'credits_DLC1.bik'
# validated profile (compared with credits.bik of the base game, see REPORT.md)
EXPECT = dict(container='asf', vcodec='wmv3', w=1280, h=720, fps=30.0, acodec='wmav2', frames=12271, dur=409.5)
RAD_VIDEO_ARGS = ['/V100', '/F30', '/D200000', '/O']   # Bink 1, 30 fps, data rate 200000 B/s, overwrite
RAD_AUDIO_LEVEL = '5'                                   # /L5 ~ 12.5-13 KB/s, as the base credits.bik
URL_RAD = 'https://www.radgametools.com/bnkdown.htm (RAD Video Tools, encrypted 7z, password: RAD)'
URL_FFMPEG = 'https://www.gyan.dev/ffmpeg/builds/ (Windows) / https://evermeet.cx/ffmpeg/ (macOS) / the ffmpeg package of your distro'

LOG = None


def log(s):
    line = time.strftime('%H:%M:%S ') + s
    print(line, flush=True)
    if LOG:
        LOG.write(line + '\n'); LOG.flush()


class Fail(Exception):
    pass


def fail(s):
    raise Fail(s)


# ---------------------------------------------------------------- find
def find_source(path):
    if os.path.isfile(path):
        return path
    if not os.path.isdir(path):
        fail('ERROR: path not found: %s' % path)
    hits = []
    for root, _dirs, files in os.walk(path):
        for f in files:
            if f.lower() == SRC_NAME.lower():
                hits.append(os.path.join(root, f))
    if not hits:
        fail('ERROR: %s not found under %s. Pass the DLC1 Xbox content folder '
             '(e.g. .../Content/534307EC/00000002/<id>/).' % (SRC_NAME, path))
    hits.sort()
    if len(hits) > 1:
        log('WARNING: several copies found, using the first: ' + hits[0])
    return hits[0]


def find_tool(name, explicit):
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        fail('ERROR: %s given but does not exist: %s' % (name, explicit))
    return shutil.which(name)


def find_rad(explicit):
    """Find radvideo64.exe / radvideo32.exe (RAD Video Tools, contains the command-line Bink 1 compressor)."""
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        fail('ERROR: --rad given but does not exist: %s' % explicit)
    cands = []
    env = os.environ.get('RAD_VIDEO_TOOLS')
    if env:
        cands += [env, os.path.join(env, 'radvideo64.exe'), os.path.join(env, 'radvideo32.exe')]
    for nm in ('radvideo64.exe', 'radvideo64', 'radvideo32.exe', 'radvideo32'):
        w = shutil.which(nm)
        if w:
            cands.append(w)
    for base in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('LOCALAPPDATA'),
                 os.path.expanduser('~/Desktop'), os.path.expanduser('~/Downloads'), 'C:\\'):
        if not base:
            continue
        for sub in ('RADVideo', 'RAD Video Tools', 'RAD Game Tools\\RAD Video Tools', 'RAD Game Tools', 'Epic Games Tools\\RAD Video Tools', 'Bink', ''):
            for exe in ('radvideo64.exe', 'radvideo32.exe'):
                cands.append(os.path.join(base, sub, exe))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


# ---------------------------------------------------------------- ffprobe / format
def probe(ffprobe, src):
    r = subprocess.run([ffprobe, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', src],
                       capture_output=True, text=True)
    if r.returncode != 0:
        fail('ERROR: ffprobe cannot read %s:\n%s' % (src, r.stderr.strip()))
    return json.loads(r.stdout)


def check_format(info, force):
    fmt = info.get('format', {})
    streams = info.get('streams', [])
    v = next((s for s in streams if s.get('codec_type') == 'video'), None)
    a = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    probs = []
    if 'asf' not in fmt.get('format_name', ''):
        probs.append('container %s != asf' % fmt.get('format_name'))
    if not v:
        probs.append('no video stream')
    else:
        if v.get('codec_name') != EXPECT['vcodec']:
            probs.append('video %s != %s' % (v.get('codec_name'), EXPECT['vcodec']))
        if (v.get('width'), v.get('height')) != (EXPECT['w'], EXPECT['h']):
            probs.append('resolution %sx%s != %dx%d' % (v.get('width'), v.get('height'), EXPECT['w'], EXPECT['h']))
        try:
            n, d = v.get('r_frame_rate', '0/1').split('/')
            fps = float(n) / float(d)
        except Exception:
            fps = 0.0
        if abs(fps - EXPECT['fps']) > 0.01:
            probs.append('fps %.3f != %.1f' % (fps, EXPECT['fps']))
    if not a:
        probs.append('no audio stream')
    elif a.get('codec_name') != EXPECT['acodec']:
        probs.append('audio %s != %s' % (a.get('codec_name'), EXPECT['acodec']))
    try:
        dur = float(fmt.get('duration', 0))
    except Exception:
        dur = 0.0
    if abs(dur - EXPECT['dur']) > 5.0:
        probs.append('duration %.1f s != ~%.1f s' % (dur, EXPECT['dur']))
    if probs:
        text = '; '.join(probs)
        if force:
            log('WARNING: format differs from the expected one (--force): ' + text)
        else:
            fail('ERROR: unexpected format: %s.\n          Expected: ASF, WMV3 1280x720 30 fps, WMA2, ~%.1f s. '
                 'Use --force if it is really the right file.' % (text, EXPECT['dur']))
    return v, a, dur


# ---------------------------------------------------------------- decoding
def run(cmd, what):
    log('> ' + ' '.join('"%s"' % c if ' ' in c else c for c in cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        fail('ERROR: %s failed (code %d):\n%s' % (what, r.returncode, r.stderr[-1500:]))
    return r


def decode(ffmpeg, src, work, limit):
    png = os.path.join(work, 'png')
    os.makedirs(png, exist_ok=True)
    wav = os.path.join(work, 'credits_DLC%s.wav' % DLC)
    for f in os.listdir(png):
        if f.endswith('.png'):
            os.remove(os.path.join(png, f))
    # video -> lossless PNG sequence (tested with RAD; a utvideo AVI produced no output in the VM, see REPORT)
    vcmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', src, '-map', '0:v:0', '-an',
            '-start_number', '1', '-compression_level', '3']
    if limit:
        vcmd += ['-frames:v', str(limit)]
    run(vcmd + [os.path.join(png, 'f%05d.png')], 'ffmpeg video->PNG')
    acmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', src, '-map', '0:a:0', '-vn', '-c:a', 'pcm_s16le']
    if limit:
        acmd += ['-t', '%.3f' % (limit / 30.0)]
    run(acmd + [wav], 'ffmpeg audio->WAV')
    n = len([f for f in os.listdir(png) if f.endswith('.png')])
    if n == 0 or not os.path.isfile(wav):
        fail('ERROR: decoding produced no frames/audio.')
    return png, wav, n


# ---------------------------------------------------------------- RAD (GUI with a command line)
# RAD Video Tools has no console mode: it is a window that does not exit by itself. Measured 21.12.2026
# (scripts/Bink/Test-BinkCli.ps1): started hidden it works the same, its fields are readable with WM_GETTEXT
# ("Frame:" "Processing 208 of 300 (52%)...", "Remaining:" "850 milliseconds", title "52% - Bink Video Compressor",
# "... - Done!" at the end), and WM_CLOSE ends it with exit 0.
SW_HIDE = 0
WM_GETTEXT, WM_CLOSE = 0x000D, 0x0010
NOISE_WINDOWS = ('Default IME', 'MSCTFIME UI')     # input-method windows of every process, not RAD's
CLOSE_WAIT_S = 10                                    # after WM_CLOSE; then terminate (with a log line)
PROGRESS_EVERY_S = 2                                 # at most one progress line this often (the window shows them)
RAD_TIME = re.compile(r'(\d+)\s*(millisecond|second|minute|hour)s?', re.I)
RAD_FRAME = re.compile(r'Processing (\d+) of (\d+) \((\d+)%\)')
RAD_PERCENT = re.compile(r'^(\d+)%')


def _rad_windows(pid):
    """The windows of the process (Windows only, ctypes): [(handle, title, field texts, visible)]; the texts are read
    with WM_GETTEXT (SendMessageTimeout, 500 ms), input-method windows and empty titles left out."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPVOID,
                                           wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def text(hwnd):
        buf = ctypes.create_unicode_buffer(1024)
        result = ctypes.c_size_t()
        user32.SendMessageTimeoutW(hwnd, WM_GETTEXT, 1024, ctypes.cast(buf, wintypes.LPVOID), 0x0002, 500,
                                   ctypes.byref(result))
        return buf.value.strip()

    tops = []

    def on_top(hwnd, _lp):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            tops.append(hwnd)
        return True
    keep_top = enum_proc(on_top)
    user32.EnumWindows(keep_top, 0)
    out = []
    for hwnd in tops:
        title = text(hwnd)
        if not title or title in NOISE_WINDOWS or title.startswith('GroupyListen'):
            continue
        children = []

        def on_child(child, _lp):
            children.append(child)
            return True
        keep_child = enum_proc(on_child)
        user32.EnumChildWindows(hwnd, keep_child, 0)
        fields = [t for t in (text(child) for child in children) if t]
        out.append((hwnd, title, fields, bool(user32.IsWindowVisible(hwnd))))
    return out


def field_after(fields, label):
    """the field that follows the label field (RAD shows 'Frame:' then its value)"""
    for index, value in enumerate(fields[:-1]):
        if value.startswith(label):
            return fields[index + 1]
    return ''


def rad_seconds(text):
    """'850 milliseconds' / '1 second' / '2 minutes, 5 seconds' -> seconds (None when there is no time in it)"""
    found = RAD_TIME.findall(text or '')
    if not found:
        return None
    scale = dict(millisecond=0.001, second=1, minute=60, hour=3600)
    return sum(int(number) * scale[unit.lower()] for number, unit in found)


def rad_progress(title, fields):
    """(percent, frame, frames, rest seconds) from the RAD window; None for what it does not show (the rest also at 0 %:
    RAD says '0 milliseconds' there before it knows one, seen 22.12.2026)"""
    frame = RAD_FRAME.search(field_after(fields, 'Frame'))
    percent = RAD_PERCENT.match(title)
    rest = rad_seconds(field_after(fields, 'Remaining'))
    if frame:
        done = int(frame.group(3))
        return done, int(frame.group(1)), int(frame.group(2)), rest if done else None
    done = int(percent.group(1)) if percent else None
    return done, None, None, rest if done else None


def rad_window(windows):
    """(RAD's own window, the others): the one that says Done, else the one named Bink; another window of the process
    is a message box of RAD, which would stand in front of a hidden window"""
    ranked = sorted(windows, key=lambda w: ('Done' not in w[1], 'Bink' not in w[1]))
    return (ranked[0], ranked[1:]) if ranked else (None, [])


def progress_line(what, percent, frame, frames, rest):
    """the line tru_setup_gui.py reads: 'RAD progress: DLC1 Binkc 52% frame 208/300 rest 12 s'"""
    line = 'RAD progress: DLC%s %s %d%%' % (DLC, what, percent or 0)
    if frame is not None:
        line += ' frame %d/%d' % (frame, frames)
    if rest is not None:
        line += ' rest %d s' % round(rest)
    return line


def hidden_start():
    """STARTUPINFO that starts RAD's window hidden (SW_HIDE), None outside Windows"""
    if os.name != 'nt':
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = SW_HIDE
    return info


def close_rad(p, hwnd, what):
    """WM_CLOSE to RAD's window, then wait CLOSE_WAIT_S; terminate only when it is still running then (logged)"""
    if p.poll() is not None:
        return
    if hwnd:
        import ctypes
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        log('  %s: closing RAD with WM_CLOSE' % what)
    try:
        p.wait(CLOSE_WAIT_S)
        log('  %s: RAD ended, exit %s' % (what, p.returncode))
        return
    except subprocess.TimeoutExpired:
        log('  %s: RAD still running %d s after WM_CLOSE: terminate()' % (what, CLOSE_WAIT_S))
    p.terminate()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()


def run_rad(rad, args, out_file, timeout, what):
    """Launch RADVideo hidden (no window of its own); every second its fields are read and a progress line printed
    (at most every PROGRESS_EVERY_S, the installer window shows it); 'Done' in the title = finished -> WM_CLOSE. The
    timeout per step stays the watchdog."""
    if os.path.exists(out_file):
        os.remove(out_file)
    cmd = [rad] + args
    log('> ' + ' '.join('"%s"' % c if ' ' in c else c for c in cmd) + '  (window hidden)')
    p = subprocess.Popen(cmd, cwd=os.path.dirname(os.path.abspath(out_file)), startupinfo=hidden_start())
    t0 = time.time()
    last, last_line, shown_state, hwnd = None, 0.0, None, None
    noted = set()
    done = False
    try:
        while time.time() - t0 < timeout:
            rc = p.poll()
            if rc is not None:
                done = rc == 0
                break
            main, others = rad_window(_rad_windows(p.pid))
            for _hwnd, title, fields, _visible in others:
                if title not in noted:                  # a message box of RAD: its text belongs into the log
                    log('  %s: further RAD window "%s": %s' % (what, title, ' | '.join(fields)[:300]))
                    noted.add(title)
            if main:
                hwnd, title, fields, visible = main
                state = 'VISIBLE' if visible else 'hidden'
                if state != shown_state:
                    log('  %s: RAD window %s' % (what, state))
                    shown_state = state
                if 'Done' in title:
                    log('  %s: %s (%s)' % (what, title, field_after(fields, 'Total time') or '-'))
                    done = True
                    break
                now = rad_progress(title, fields)
                if now != last and time.time() - last_line >= PROGRESS_EVERY_S:
                    log('  ' + progress_line(what, *now))
                    last, last_line = now, time.time()
            time.sleep(1)
        else:
            fail('ERROR: %s: timeout after %d s.' % (what, timeout))
    finally:
        close_rad(p, hwnd, what)
    if not done or not os.path.isfile(out_file) or os.path.getsize(out_file) < 1024:
        fail('ERROR: %s did not produce %s (RAD window closed or error: check the paths, no spaces or accented characters).' % (what, out_file))


# ---------------------------------------------------------------- .bik validation
def validate_bik(path, ffmpeg, nframes, dur):
    d = open(path, 'rb').read(4096)
    magic = d[:4]
    if magic[:3] != b'BIK' or magic[3:4] not in b'fghi':
        fail('ERROR: header is not Bink 1 f-i: %r (the game only accepts BIKf/g/h/i).' % magic)
    size, frames, _largest, _f2, w, h, fn, fd, flags, ntr = struct.unpack_from('<IIIIIIIIII', d, 4)
    probs = []
    if (w, h) != (EXPECT['w'], EXPECT['h']):
        probs.append('size %dx%d' % (w, h))
    if frames != nframes:
        probs.append('frame %d != %d' % (frames, nframes))
    if fd == 0 or abs(fn / fd - 30.0) > 0.01:
        probs.append('fps %d/%d' % (fn, fd))
    if ntr < 1:
        probs.append('no audio track')
    else:
        info, = struct.unpack_from('<I', d, 44 + 4 * ntr)
        if (info & 0xffff) != 44100 or (info >> 16) != 0x7000:
            probs.append('audio rate=%d flags=0x%x (expected 44100 / 0x7000)' % (info & 0xffff, info >> 16))
    if os.path.getsize(path) - 8 != size:
        probs.append('file size does not match the header')
    if probs:
        fail('ERROR: .bik validation failed: ' + '; '.join(probs))
    log('Header OK: %s %dx%d %d frames %.3f fps, %d audio track(s), %d bytes' %
        (magic.decode(), w, h, frames, fn / fd, ntr, os.path.getsize(path)))
    if ffmpeg:
        r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', '-v', 'error', '-xerror', '-i', path, '-f', 'null', '-'],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fail('ERROR: ffmpeg cannot decode the .bik to the end:\n' + r.stderr[-800:])
        log('Full ffmpeg decode OK')
    else:
        log('WARNING: no ffmpeg, decode not verified')


# ---------------------------------------------------------------- main
def set_dlc(n):
    global DLC, SRC_NAME, OUT_NAME
    DLC = n
    SRC_NAME = 'credits_DLC%s.wmv' % n
    OUT_NAME = 'credits_DLC%s.bik' % n
    EXPECT.update(PROFILES[n])


def main():
    global LOG
    ap = argparse.ArgumentParser(description='Converts the DLC1 Xbox credits movie to credits_DLC1.bik (Bink 1).')
    ap.add_argument('xbox_content', help='DLC1 Xbox content folder (recursive search for credits_DLC1.wmv) or the file itself')
    ap.add_argument('-o', '--out', default='.', help='output folder (or .bik file) [default: .]')
    ap.add_argument('--game-dir', help='game folder: also copy to <game-dir>\\movies\\')
    ap.add_argument('--work', help='work folder (needs ~1.5 GB free)')
    ap.add_argument('--ffmpeg'); ap.add_argument('--ffprobe')
    ap.add_argument('--rad', help='path to radvideo64.exe (RAD Video Tools)')
    ap.add_argument('--prepare-only', action='store_true', help='decode only (PNG+WAV) + manual RAD instructions')
    ap.add_argument('--force', action='store_true', help='ignore the format check')
    ap.add_argument('--keep-work', action='store_true', help='keep intermediate files')
    ap.add_argument('--limit-frames', type=int, default=0, help='(test only) convert only the first N frames')
    ap.add_argument('--timeout', type=int, default=3 * 3600, help='timeout for each RAD step in seconds')
    ap.add_argument('--dlc', choices=sorted(PROFILES), default='1', help='which DLC (1 or 2) [default: 1]')
    a = ap.parse_args()
    set_dlc(a.dlc)

    out = a.out
    if out.lower().endswith('.bik'):
        out_dir, out_file = os.path.dirname(os.path.abspath(out)), os.path.abspath(out)
    else:
        out_dir = os.path.abspath(out); out_file = os.path.join(out_dir, OUT_NAME)
    os.makedirs(out_dir, exist_ok=True)
    work = os.path.abspath(a.work or os.path.join(out_dir, 'credits_work'))
    os.makedirs(work, exist_ok=True)
    LOG = open(os.path.join(out_dir, 'credits_convert.log'), 'a', encoding='utf-8')
    log('=== credits_convert %s ===' % time.strftime('%Y-%m-%d %H:%M:%S'))
    try:
        src = find_source(a.xbox_content)
        log('Source: ' + src)
        ffmpeg = find_tool('ffmpeg', a.ffmpeg)
        ffprobe = find_tool('ffprobe', a.ffprobe) or (os.path.join(os.path.dirname(ffmpeg), 'ffprobe' + ('.exe' if os.name == 'nt' else '')) if ffmpeg else None)
        if not ffmpeg or not ffprobe or not os.path.isfile(ffprobe):
            fail('ERROR: ffmpeg/ffprobe not found. Download from %s and pass --ffmpeg/--ffprobe or add them to PATH.' % URL_FFMPEG)
        v, _a, dur = check_format(probe(ffprobe, src), a.force)
        log('Format OK: WMV3 %sx%s, duration %.1f s' % (v.get('width'), v.get('height'), dur))
        png, wav, n = decode(ffmpeg, src, work, a.limit_frames)
        log('Decoded %d frames + WAV' % n)

        rad = find_rad(a.rad)
        if a.prepare_only or not rad or os.name != 'nt':
            manual = ('MANUAL STEPS (RAD Video Tools, Windows only):\n'
                      '  1) Download RAD Video Tools: %s\n'
                      '  2) From a command prompt, in the folder %s:\n'
                      '     radvideo64.exe Binkc "%s" credits_DLC%s_v.bik %s\n'
                      '     (wait for "Done!" in the window, then close it)\n'
                      '     radvideo64.exe BinkMix credits_DLC%s_v.bik "%s" credits_DLC%s.bik /L%s /T0 /O\n'
                      '  3) Same as in the GUI: Bink 1 (/V100), 30 fps, data rate 200000 B/s, audio 44100 Hz stereo, audio level %s, track 0.\n'
                      '  4) Copy credits_DLC%s.bik to <game folder>\\movies\\' %
                      (URL_RAD, work, os.path.join(png, 'f?????.png*1-%d' % n), DLC, ' '.join(RAD_VIDEO_ARGS), DLC, wav, DLC, RAD_AUDIO_LEVEL, RAD_AUDIO_LEVEL, DLC))
            if a.prepare_only:
                log('Preparation done.\n' + manual)
                return 0
            if not rad:
                fail('ERROR: RAD Video Tools (radvideo64.exe) not found: install it or pass --rad.\n' + manual)
            fail('ERROR: RAD Bink compression only runs on Windows.\n' + manual)
        log('RAD Video Tools: ' + rad)
        vtmp = os.path.join(work, 'credits_DLC%s_v.bik' % DLC)
        run_rad(rad, ['Binkc', os.path.join(png, 'f?????.png*1-%d' % n), vtmp, '/V100', '/F30', '/D200000', '/O'],
                vtmp, a.timeout, 'Binkc')
        mixed = os.path.join(work, OUT_NAME)
        run_rad(rad, ['BinkMix', vtmp, wav, mixed, '/L' + RAD_AUDIO_LEVEL, '/T0', '/O'], mixed, a.timeout, 'BinkMix')
        validate_bik(mixed, ffmpeg, n, dur)
        shutil.copyfile(mixed, out_file)
        log('Created: %s (%d bytes)' % (out_file, os.path.getsize(out_file)))
        if a.game_dir:
            mv = os.path.join(a.game_dir, 'movies')
            if not os.path.isdir(a.game_dir):
                fail('ERROR: --game-dir does not exist: %s' % a.game_dir)
            try:
                os.makedirs(mv, exist_ok=True)
                shutil.copyfile(out_file, os.path.join(mv, OUT_NAME))
            except OSError as e:
                fail('ERROR: could not copy to %s (%s). The file is ready at %s: copy it by hand to <game>\\movies\\ '
                     'or rerun as administrator (folders under Program Files are protected).' % (mv, e, out_file))
            log('Copied to: ' + os.path.join(mv, OUT_NAME))
        if not a.keep_work:
            shutil.rmtree(png, ignore_errors=True)
            for f in (wav, vtmp):
                if os.path.exists(f):
                    os.remove(f)
        return 0
    except Fail as e:
        log(str(e))
        return 1
    except Exception as e:  # noqa
        log('ERROR: unexpected error: %r' % (e,))
        return 1
    finally:
        LOG.close()


if __name__ == '__main__':
    sys.exit(main())
