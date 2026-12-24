#!/usr/bin/env python3
"""Real audio for all the .mul files of an overlay (cinstream, music, audio\\streams): mul_audio_nch.swap per file, the Xbox
source taken from the DLC packages (same variant choice as music_convert: 0xffffffff, then 0xffffffe1 = English, then
the first one).

The 64-sample blocks of all files are spread over the processes (ranges of mul_audio_nch.JOB_BLOCKS blocks of one
channel), so a few large files do not leave the other processes idle; while the processes encode, the next files are
read and their Xbox streams decoded (ffmpeg). Files are finished and written in name order. The bytes are the same
for every --jobs (mul_audio_nch.py --selftest).

usage (from the repository root):
  python -I tools/mul_audio_batch.py SRC_MODS_DIR OUT_DIR [--jobs N] [--encoder game|blind|fsb] [--xbox-dlc DIR]
  --jobs N      processes (default 0 = all logical CPUs; 1 = no extra process)
  --encoder     see mul_audio_nch.py (default game: encoded for tru.exe's own decoder)
  --xbox-dlc    the Xbox DLC packages (default: setting xbox_dlc_dir of tools/settings.py, else convert_dlc.R)
Writes OUT_DIR/<the same relative path> for every file with an Xbox source and OUT_DIR/mul_audio_report.json."""
import sys, os, json, time
from collections import deque
import numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mul_audio as MA
import mul_audio_nch as MN   # planar swap with nch from the header, encoded for the game's decoder
import settings as S
from archive import Archive
from names import crc
from convert_dlc import R, PACKS

LOOKAHEAD = 4   # files decoded and queued for the processes ahead of the one being finished


def pack_root(cli_value=None):
    """folder that holds the Xbox DLC package folders: --xbox-dlc, the setting xbox_dlc_dir, else convert_dlc.R"""
    return S.setting('xbox_dlc_dir', cli_value, '--xbox-dlc', required=S.is_placeholder(R)) or R


def find_xb(rel, root=None):
    nm = 'xenon-w\\' + rel.replace('/', '\\')
    root = root or pack_root()
    for p in PACKS:
        a = Archive(os.path.join(root, p), 'be'); rr = {x['spec']: x for x in a.find(crc(nm))}
        if rr:
            sp = 0xffffffff if 0xffffffff in rr else (0xffffffe1 if 0xffffffe1 in rr else sorted(rr)[0])
            return a.read(rr[sp]), p.split('/')[1], sp, sorted(hex(s) for s in rr)
    return None, None, None, None


def rms_of(o):
    q = MN.planar_pcm(o)
    return int(np.sqrt((q.astype(float) ** 2).mean()))


def job(args):
    """(src, out, rel) -> report dict; one file in this process (library use, e.g. work/ws/lukas_check/mul_check.py)"""
    src, out, rel = args
    pd = open(src, 'rb').read()
    xd, pack, sp, specs = find_xb(rel)
    r = dict(file=rel, pack=pack, spec=hex(sp) if sp else None, variants=specs)
    if xd is None: r['status'] = 'SKIP Xbox source not found'; return r
    try:
        o, info = MN.swap(xd, pd)
    except Exception as e:
        r['status'] = 'SKIP ' + str(e)[:120]; return r
    r.update(info); r['rms'] = rms_of(o)
    if len(o) != len(pd): r['status'] = 'SKIP size'; return r
    os.makedirs(os.path.dirname(out), exist_ok=True); open(out, 'wb').write(o)
    r['status'] = 'OK'; return r


def prepare(item, root, encoder):
    """read the stub, find and decode the Xbox source -> (report, (stub, pcm, out) or None)"""
    src, out, rel = item
    pd = open(src, 'rb').read()
    xd, pack, sp, specs = find_xb(rel, root)
    r = dict(file=rel, pack=pack, spec=hex(sp) if sp else None, variants=specs)
    if xd is None:
        r['status'] = 'SKIP Xbox source not found'
        return r, None
    try:
        rate, total, pcm = MA.xb_pcm(xd)
        pcm = MN.fit_pcm(pcm, pd)
    except Exception as e:
        r['status'] = 'SKIP ' + str(e)[:120]
        return r, None
    r.update(rate=rate, xb_total=total, samples=len(pcm), nch=pcm.shape[1], encoder=encoder or 'game')
    return r, (pd, pcm, out)


def finish(r, work, results):
    """pack the encoded planes into the stub, write the file, complete the report"""
    pd, pcm, out = work
    try:
        o, nsw = MN.pack_planes(pd, MN.join_planes(results, pcm.shape[1]))
    except ValueError as e:
        r['status'] = 'SKIP ' + str(e)[:120]
        return r
    r.update(blocks=nsw, rms=rms_of(o))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'wb') as f:
        f.write(o)
    r['status'] = 'OK'
    return r


def run(items, root, encoder, jobs):
    """all files; the encode ranges of up to LOOKAHEAD + 1 files are queued at a time"""
    reps, queue, t0 = [], deque(), time.perf_counter()

    def complete(entry):
        r, work, pending = entry
        if work is not None:
            r = finish(r, work, [f.result() for f in pending] if ex else pending)
        r['seconds'] = round(time.perf_counter() - t0, 1)
        print('%-75s %-6s %s rms=%s samples=%s/%s %s (%.0f s)' % (r['file'], r['pack'], r['spec'], r.get('rms'),
              r.get('samples'), r.get('xb_total'), r['status'], r['seconds']), flush=True)
        return r

    ex = ProcessPoolExecutor(max_workers=jobs) if jobs > 1 else None
    try:
        for item in items:
            r, work = prepare(item, root, encoder)
            parts = MN.plane_jobs(work[1], encoder) if work else []
            pending = [ex.submit(MN.encode_job, p) for p in parts] if ex else [MN.encode_job(p) for p in parts]
            queue.append((r, work, pending))
            while len(queue) > LOOKAHEAD:
                reps.append(complete(queue.popleft()))
        while queue:
            reps.append(complete(queue.popleft()))
    finally:
        if ex:
            ex.shutdown()
    return reps, time.perf_counter() - t0


def main(argv):
    args = list(argv)

    def opt(name, default=None):
        if name not in args: return default
        k = args.index(name); v = args[k + 1]; del args[k:k + 2]; return v

    jobs = MN.cpu_jobs(opt('--jobs', '0')); encoder = opt('--encoder'); dlc = opt('--xbox-dlc')
    if len(args) != 2 or args[0].startswith('-'):
        print(__doc__); return 2
    src, dst = args
    root = pack_root(dlc)
    items = []
    for dp, dn, fn in os.walk(src):
        for f in fn:
            if f.endswith('.mul'):
                rel = os.path.relpath(os.path.join(dp, f), src)
                items.append((os.path.join(dp, f), os.path.join(dst, rel), rel))
    print('%d .mul in %s, %d processes, encoder %s' % (len(items), src, jobs, encoder or 'game'), flush=True)
    reps, seconds = run(sorted(items), root, encoder, jobs)
    os.makedirs(dst, exist_ok=True)
    json.dump(reps, open(os.path.join(dst, 'mul_audio_report.json'), 'w'), indent=1)
    print('OK', sum(r['status'] == 'OK' for r in reps), 'of', len(reps), 'in %.1f s' % seconds)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
