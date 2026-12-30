#!/usr/bin/env python3
"""Summarise the gameplay profile in TruLoadBench logs (ini key Play).

    python -I play_report.py LOG [LOG ...] [--functions INDEX.tsv] [--top 25]
    python -I play_report.py selftest

Per unit and mode: frame times, where they go, threads, GPU time per render target. With --functions (a table whose
rows contain function addresses, one per row) also the functions the main thread is in, own and inclusive time.
The first frames of every mode are left out: they still carry the queue of the mode before.
"""
import argparse
import bisect
import collections
import re
import statistics
import sys

SKIP = 15
FIELDS = ("total", "present", "update", "render", "draw", "create", "gpu", "draws", "prims", "targets", "creates")


def percentile(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]


def read(path):
    log = {"frames": {}, "threads": collections.defaultdict(lambda: [0.0, 0.0]), "passes": [], "stacks": [], "modules": [], "errors": []}
    for line in open(path, encoding="latin1"):
        w = line.split()
        if not w:
            continue
        if w[0] == "F" and len(w) == 15:
            log["frames"].setdefault((w[1], w[3]), {}).setdefault(int(w[2]), []).append(dict(zip(FIELDS, map(float, w[4:]))))
        elif w[0] == "T":
            t = log["threads"][w[1], w[3], w[4]]
            t[0] += float(w[5])
            t[1] += float(w[6])
        elif w[0] == "G":
            log["passes"].append((w[1], w[2], w[3], w[4], float(w[5]), int(w[6])))
        elif w[0] == "P":
            log["stacks"].append((int(w[1]), [int(x, 16) for x in w[2:]]))
        elif w[0] == "M":
            log["modules"].append((int(w[1], 16), int(w[2], 16), w[3]))
        elif w[0] == "ERROR":
            log["errors"].append(line.strip())
    return log


def summary(rounds):
    f = [x for r in rounds.values() for x in r[SKIP:]]
    out = {k: statistics.median(x[k] for x in f) for k in FIELDS}
    out["p95"] = percentile([x["total"] for x in f], 0.95)
    out["p99"] = percentile([x["total"] for x in f], 0.99)
    out["max"] = max(x["total"] for x in f)
    out["n"] = len(f)
    return out


def functions(path):
    starts = set()
    for line in open(path, encoding="latin1"):
        m = re.search(r"\b(?:FUN_|0x)?(00[4-7][0-9a-fA-F]{5}|008[0-3][0-9a-fA-F]{4})\b", line)
        if m:
            starts.add(int(m[1], 16))
    return sorted(starts)


def show(path, starts, top):
    log = read(path)
    print(f"\n== {path}")
    for e in log["errors"]:
        print(e)
    print(f"{'unit/mode':28s} {'n':>5s} {'frame':>7s} {'p95':>7s} {'p99':>7s} {'max':>7s} {'present':>8s} {'update':>7s} {'render':>7s} "
          f"{'drawApi':>7s} {'gpu':>7s} {'draws':>6s} {'tris':>8s} {'targets':>7s}")
    for (unit, mode), rounds in log["frames"].items():
        s = summary(rounds)
        print(f"{unit + ' ' + mode:28s} {s['n']:5d} {s['total']:7.2f} {s['p95']:7.2f} {s['p99']:7.2f} {s['max']:7.1f} {s['present']:8.2f} "
              f"{s['update']:7.2f} {s['render']:7.2f} {s['draw']:7.2f} {s['gpu']:7.2f} {s['draws']:6.0f} {s['prims']:8.0f} {s['targets']:7.0f}")
    print("threads, CPU % of one core (* = main)")
    for (unit, mode, tid), (used, wall) in sorted(log["threads"].items(), key=lambda x: (x[0][0], x[0][1], -x[1][0])):
        if used > wall * 0.03:
            print(f"  {unit} {mode} {tid}: {100 * used / wall:.0f}%")
    if log["passes"]:
        print("GPU ms per render target change (order in the frame, size, D3D format)")
        for unit, i, size, fmt, ms, n in sorted(log["passes"], key=lambda p: (p[0], -p[4]))[:60]:
            if ms >= 0.2:
                print(f"  {unit} #{i} {size} fmt {fmt}: {ms:.2f} ({n} frames)")
    if starts and log["stacks"]:
        def name(a):
            if 0x401000 <= a < 0x83e000:
                return "%x" % starts[bisect.bisect_right(starts, a) - 1]
            return next((m for b, n, m in log["modules"] if b <= a < b + n), "?")
        for unit in sorted({u for u, _ in log["stacks"]}):
            st = [s for u, s in log["stacks"] if u == unit]
            own = collections.Counter(name(s[0]) for s in st)
            caller = collections.Counter(name(s[0]) + " <- " + name(s[1]) for s in st if len(s) > 1 and not name(s[0])[0].isdigit())
            within = collections.Counter(n for s in st for n in {name(a) for a in s})
            print(f"unit {unit}: {len(st)} samples of the main thread")
            for title, c in (("own", own), ("outside the exe, first exe caller", caller), ("on the stack", within)):
                print(f"  {title}: " + ", ".join(f"{k} {100 * v / len(st):.1f}%" for k, v in c.most_common(top)))


def selftest():
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p, q = os.path.join(d, "a.log"), os.path.join(d, "i.tsv")
        with open(p, "w") as f:
            for i in range(40):
                f.write(f"F u 0 normal {99 if i < SKIP else 10 + (i == 39) * 40} 1 2 3 4 0 5 100 2000 6 0\n")
            f.write("T u 0 normal 12* 90 100\nP 0 77000010 501005\nP 0 500020\nM 77000000 1000 ntdll.dll\n")
        open(q, "w").write("00500000\tx\n00501000\ty\n")
        log = read(p)
        s = summary(log["frames"]["u", "normal"])
        assert s["total"] == 10 and s["max"] == 50 and s["n"] == 40 - SKIP and s["draws"] == 100
        assert log["threads"]["u", "normal", "12*"] == [90, 100] and functions(q) == [0x500000, 0x501000]
        show(p, functions(q), 5)
    print("selftest OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        a.add_argument("logs", nargs="+")
        a.add_argument("--functions")
        a.add_argument("--top", type=int, default=25)
        a = a.parse_args()
        for x in a.logs:
            show(x, functions(a.functions) if a.functions else [], a.top)
