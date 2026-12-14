"""Count the frames the game really shows per second, independent of any in-game or overlay counter.

Overlays count Present calls; when a frame is presented twice they show twice the rate the game renders. This tool
records the game window with ffmpeg (gdigrab) for a few seconds and then counts how many of the recorded images are
different from the one before (ffmpeg's mpdecimate filter). Nothing in the game or its folder is read or changed.

Usage (game running in a level, move the camera the whole time):
    python -I tools/win_diag/fps_check.py [--seconds 30] [--rate 60] [--title "Tomb Raider: Underworld"]
                                          [--out DIR] [--ffmpeg PATH] [--keep]

Prints two numbers per second of recording:
    captured  - images ffmpeg could grab per second (the upper limit of this measurement)
    distinct  - images that differ from the previous one = frames the game really showed
If distinct is clearly below captured, the game shows that many frames per second. If distinct is close to captured,
the game is at least that fast and the capture is the limit (try a smaller window or --rate 30 to check).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

FRAME_RE = re.compile(r"^frame=(\d+)\s*$", re.MULTILINE)


def find_ffmpeg(path):
    if path:
        return path if os.path.isfile(path) else None
    return shutil.which("ffmpeg")


def last_frame_count(progress_file):
    with open(progress_file, encoding="utf-8", errors="replace") as f:
        hits = FRAME_RE.findall(f.read())
    return int(hits[-1]) if hits else 0


def run(cmd, what):
    print("  %s ..." % what, flush=True)
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-5:])
        raise RuntimeError("%s failed (exit %d):\n%s" % (what, result.returncode, tail))
    return result.stderr


def record(ffmpeg, title, seconds, rate, video, progress):
    cmd = [ffmpeg, "-hide_banner", "-nostats", "-loglevel", "error", "-y", "-progress", progress,
           "-f", "gdigrab", "-framerate", str(rate), "-t", str(seconds), "-i", "title=" + title,
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", video]
    run(cmd, "recording %d s of the window '%s' at %d fps" % (seconds, title, rate))
    return last_frame_count(progress)


def count_distinct(ffmpeg, video, progress):
    cmd = [ffmpeg, "-hide_banner", "-nostats", "-loglevel", "error", "-y", "-progress", progress,
           "-i", video, "-vf", "mpdecimate", "-fps_mode", "vfr", "-f", "null", os.devnull]
    run(cmd, "counting distinct images (mpdecimate)")
    return last_frame_count(progress)


def verdict(captured_ps, distinct_ps):
    if captured_ps <= 0:
        return "no images captured - is the window title right and the game not minimised?"
    share = distinct_ps / captured_ps
    if share < 0.9:
        return ("the game shows about %.0f frames per second (%.0f %% of the captured images are new); "
                "a higher number in an overlay counts repeated frames" % (distinct_ps, 100 * share))
    return ("the game shows at least %.0f frames per second; the capture (%.0f per second) is the limit, "
            "so the real rate may be higher" % (distinct_ps, captured_ps))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--rate", type=int, default=60, help="capture rate asked from gdigrab (default 60)")
    ap.add_argument("--title", default="Tomb Raider: Underworld", help="game window title")
    ap.add_argument("--out", help="folder for the video (default: a temporary folder)")
    ap.add_argument("--ffmpeg", help="path to ffmpeg.exe (default: from PATH)")
    ap.add_argument("--keep", action="store_true", help="keep the video")
    a = ap.parse_args(argv)
    ffmpeg = find_ffmpeg(a.ffmpeg)
    if not ffmpeg:
        print("ffmpeg not found: put ffmpeg.exe on PATH or pass --ffmpeg (https://ffmpeg.org/download.html)")
        return 2
    out = a.out or tempfile.mkdtemp(prefix="tru_fps_")
    os.makedirs(out, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    video = os.path.join(out, "fps_check_%s.mp4" % stamp)
    progress_rec = os.path.join(out, "fps_check_%s.record.txt" % stamp)
    progress_cnt = os.path.join(out, "fps_check_%s.count.txt" % stamp)
    print("fps_check: ffmpeg %s" % ffmpeg)
    print("  move the camera in the game the whole time (a still picture has no new frames)")
    try:
        captured = record(ffmpeg, a.title, a.seconds, a.rate, video, progress_rec)
        distinct = count_distinct(ffmpeg, video, progress_cnt)
    except RuntimeError as e:
        print(e)
        return 1
    captured_ps = captured / float(a.seconds)
    distinct_ps = distinct / float(a.seconds)
    print("captured  %5d images = %5.1f per second (asked %d)" % (captured, captured_ps, a.rate))
    print("distinct  %5d images = %5.1f per second" % (distinct, distinct_ps))
    print("result: " + verdict(captured_ps, distinct_ps))
    for f in (progress_rec, progress_cnt):
        os.remove(f)
    if a.keep:
        print("video: " + video)
    else:
        os.remove(video)
        if not a.out:
            os.rmdir(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
