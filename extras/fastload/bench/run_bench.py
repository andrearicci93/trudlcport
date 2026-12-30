#!/usr/bin/env python3
"""Measure the game's loading in an isolated copy, with and without TruFastLoad.

    python -I run_bench.py prepare --game GAME --rig RIG --exe EXE --bench-asi A --fastload-asi F [--with-mods]
    python -I run_bench.py run     --rig RIG [--runs 3] [--units U,U,...] [--config name=Key:Value,... ...] [--sample]
    python -I run_bench.py report  --rig RIG
    python -I run_bench.py selftest

`prepare` makes RIG: hard links to the archives (never written: the game opens them read only), copies of everything
else. GAME is only read. `run` starts the copy once per configuration and run, in alternating order, waits for it to
end by itself and keeps one log per run. TruLoadBench.asi redirects the saves into RIG and drops registry writes.
A configuration is a name and the values of TruFastLoad.ini; `base=` is the game as it is (the plugin file is absent).
"""
import argparse
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

LINKED = re.compile(r"(bigfile\.\d+|patch\.\d+|pack\d\.\d+)$", re.I)
COPIED = ("binkw32.dll", "fmodex.dll")
EVENT = re.compile(r"EVENT ([\d.]+) (\S+) (\S+) (.*)")
DEFAULT_UNITS = "l1_seatop,l2_junglehub,@reload,l1_ship_exterior"
DEFAULT_CONFIGS = [
    "base=",
    "pump=Enabled:1,FastInflate:0",
    "fast=Enabled:1",
    "all=Enabled:1,SkipMinimumWait:1,AllCores:1",
]


def prepare(a):
    rig = Path(a.rig)
    if rig.exists():
        sys.exit(f"{rig} exists already: choose a new folder (nothing is overwritten)")
    rig.mkdir(parents=True)
    game = Path(a.game)
    for f in sorted(game.iterdir()):
        if f.is_file() and LINKED.match(f.name):
            os.link(f, rig / f.name)
        elif f.name.lower() in COPIED:
            shutil.copy2(f, rig / f.name)
    shutil.copy2(a.exe, rig / "tru.exe")
    shutil.copy2(a.bench_asi, rig / "TruLoadBench.asi")
    shutil.copy2(a.fastload_asi, rig / "TruFastLoad.asi.off")
    if a.with_mods:
        shutil.copy2(game / "ModLoader.asi", rig / "ModLoader.asi")
        for f in (game / "mods").rglob("*"):
            to = rig / "mods" / f.relative_to(game / "mods")
            if f.is_dir():
                to.mkdir(parents=True, exist_ok=True)
            else:
                to.parent.mkdir(parents=True, exist_ok=True)
                os.link(f, to)
    (rig / "docs" / "Eidos" / "Tomb Raider - Underworld").mkdir(parents=True)
    (rig / "logs").mkdir()
    print("rig ready:", rig)


def parse_config(text):
    name, _, values = text.partition("=")
    return name, dict(v.split(":", 1) for v in values.split(",") if v)


def cpu_seconds(p):
    """CPU time of a process started here (Windows)."""
    import ctypes
    t = (ctypes.c_uint64 * 4)()
    ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(p._handle)), *(ctypes.byref(t, 8 * k) for k in range(4)))
    return (t[2] + t[3]) / 1e7


def start(rig, timeout):
    """Exit code, "timeout", or "hang": no CPU used for 6 s. The game itself, also without the plugin, now and then hangs
    in its first seconds (it waits for the graphics driver in Present)."""
    p = subprocess.Popen([str(rig / "tru.exe")], cwd=rig)
    began, history = time.time(), []
    while p.poll() is None:
        history.append(cpu_seconds(p))
        if time.time() - began > timeout or (len(history) > 12 and history[-1] - history[-13] < 0.6):
            p.kill()  # only the process started here
            p.wait()
            return "timeout" if time.time() - began > timeout else "hang"
        time.sleep(0.5)
    return p.returncode


def run(a):
    rig = Path(a.rig)
    configs = [parse_config(c) for c in (a.config or DEFAULT_CONFIGS)]
    for i in range(a.runs):
        for name, values in configs if i % 2 == 0 else reversed(configs):
            asi, off = rig / "TruFastLoad.asi", rig / "TruFastLoad.asi.off"
            if values and off.exists():
                off.rename(asi)
            elif not values and asi.exists():
                asi.rename(off)
            (rig / "TruFastLoad.ini").write_text("[FastLoad]\n" + "".join(f"{k}={v}\n" for k, v in values.items()))
            (rig / "TruLoadBench.ini").write_text(
                f"[Bench]\nIsolated=1\nUnits={a.units}\nHoldFrames={a.hold}\nSample={int(a.sample)}\n"
                f"Play={a.play}\nPlayFrames={a.play_frames}\nPlayRounds={a.play_rounds}\nReg={a.reg}\nProfileLoad={a.profile_load}\nSkipWarm={int(a.skip_warm)}\nSettleMs={a.settle}\n")
            log = rig / "TruLoadBench.log"
            if log.exists():
                log.unlink()
            if a.not_with and a.not_with.lower() in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower():
                sys.exit(f"{a.not_with} is running: stopped before {name} run {i + 1}")
            for attempt in range(4):
                started = time.time()
                code = start(rig, a.timeout)
                if code != "hang":
                    break
                print(f"{name} run {i + 1}: hung after the start (attempt {attempt + 1}), started again", flush=True)
                time.sleep(3)
            keep = rig / "logs" / f"{time.strftime('%m%d_%H%M%S')}_{name}_{'s' if a.sample else 'p' if a.play or a.profile_load else 't'}.log"
            if log.exists():
                shutil.copy2(log, keep)
            print(f"{name} run {i + 1}: exit {code}, {time.time() - started:.1f} s -> {keep.name}", flush=True)
            time.sleep(3)
    report(a)


def loads(path):
    """[(unit, seconds, dict)] from the request of a load to the first gameplay frame."""
    out, start, ordinal, last = [], None, 0, {}
    for line in open(path, encoding="latin1"):
        m = EVENT.match(line)
        if not m:
            continue
        t, what, unit = float(m[1]), m[2], m[3]
        n = {k: float(v) for k, v in (x.split("=") for x in m[4].split())}
        if what == "attach":
            out.append(("(process start to plugin)", t / 1000, {}))
        elif what in ("load_begin", "reload_begin"):
            start, last = t, n
        elif what in ("load_end", "reload_end") and start is not None:
            ordinal += 1
            out.append((f"{ordinal} {unit}", (t - start) / 1000, {k: n[k] - last[k] for k in n}))
            start = None
    return out


def report(a):
    table, order, extra = {}, [], {}
    for f in sorted((Path(a.rig) / "logs").glob("*_t.log")):
        config = f.name.split("_", 2)[2][:-6]
        for unit, seconds, n in loads(f):
            table.setdefault((unit, config), []).append(seconds)
            extra[unit, config] = n
            if unit not in order:
                order.append(unit)
    configs = sorted({c for _, c in table}, key=lambda c: (c != "base", c))
    print("\nmedian seconds (min-max, runs); loads = begin of the level load to its end")
    for unit in order:
        print(unit)
        base = table.get((unit, "base"))
        for c in configs:
            v = table.get((unit, c))
            if not v:
                continue
            med = statistics.median(v)
            gain = f"  {statistics.median(base) / med:5.1f}x" if base and med else ""
            n = extra[unit, c]
            tail = (f"  | {n['bytes'] / 1e6:.0f} MB, {n['reads']:.0f} reads, {n['updates']:.0f} updates, {n['frames']:.0f} frames, "
                    f"{n['requests']:.0f} files") if n else ""
            print(f"  {c:10s} {med:7.2f} ({min(v):.2f}-{max(v):.2f}, {len(v)}){gain}{tail}")


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.log"
        tail = "updates=%d updateMs=1.0 frames=1 frameMs=1.0 sleeps=0 sleepMs=0.0 reads=2 bytes=%d requests=3"
        p.write_text("EVENT 100.0 attach - " + tail % (0, 0) + "\nEVENT 1000.0 load_begin u1 " + tail % (10, 100) +
                     "\nEVENT 1200.0 unit_begin u1 " + tail % (11, 100) + "\nEVENT 3500.0 load_end u1 " + tail % (30, 900) + "\n")
        got = loads(p)
        assert [g[0] for g in got] == ["(process start to plugin)", "1 u1"] and abs(got[1][1] - 2.5) < 1e-9
        assert got[1][2]["updates"] == 20 and got[1][2]["bytes"] == 800
        assert parse_config("all=Enabled:1,FrameMs:50") == ("all", {"Enabled": "1", "FrameMs": "50"})
        assert LINKED.match("bigfile.000") and not LINKED.match("tru.exe")
    print("selftest OK")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("prepare")
    for name in ("--game", "--rig", "--exe", "--bench-asi", "--fastload-asi"):
        q.add_argument(name, required=True)
    q.add_argument("--with-mods", action="store_true")
    q = s.add_parser("run")
    q.add_argument("--rig", required=True)
    q.add_argument("--runs", type=int, default=3)
    q.add_argument("--units", default=DEFAULT_UNITS)
    q.add_argument("--config", action="append")
    q.add_argument("--hold", type=int, default=120)
    q.add_argument("--sample", action="store_true")
    q.add_argument("--timeout", type=float, default=600)
    q.add_argument("--play", default="", help="gameplay profile modes, e.g. normal,nodraw,free,gpu,sample (read with play_report.py)")
    q.add_argument("--play-frames", type=int, default=200)
    q.add_argument("--play-rounds", type=int, default=3)
    q.add_argument("--profile-load", type=int, default=0, help="1: GPU and driver times of the loading screen's frames; 2: per draw call")
    q.add_argument("--settle", type=int, default=3000, help="ms of loading-screen frames before the first load")
    q.add_argument("--skip-warm", action="store_true", help="drop the draws of the shader warm-up (needs --profile-load)")
    q.add_argument("--reg", default="", help="game settings replaced for this run only, e.g. EnableVSync:0")
    q.add_argument("--not-with", help="stop before the next run when this process is running, e.g. another.exe")
    q = s.add_parser("report")
    q.add_argument("--rig", required=True)
    s.add_parser("selftest")
    a = p.parse_args()
    {"prepare": prepare, "run": run, "report": report, "selftest": lambda _: selftest()}[a.cmd](a)


if __name__ == "__main__":
    main()
