"""One process-pool helper for the release tools (build_patches_kit.py, the PC-literal gate of patch_audit.py).

The kit build is bound by RAM more than by cores (a bsdiff worker on a 100 MB source peaks above 1.5 GB), so the worker
count is chosen from what the machine has free and from what a worker of that tool really used last time:

  jobs('auto', tool, profile, largest=...)  min(CPU count, available RAM / expected peak of one worker); the expected peak
                               is the largest peak RSS the workers of `tool` reported in the last run (JSON file
                               `profile`, next to the build output), scaled up when this run's largest item is bigger than
                               the largest item of that run (a worker's peak grows with its input); without a measurement
                               a conservative default
  run(fn, items, jobs, ...)    ProcessPoolExecutor, items sorted largest first (key=size), results as they finish;
                               every worker reports its own peak RSS, which is written back to the profile

Standard library only: available RAM and peak RSS come from the OS (Windows: GlobalMemoryStatusEx /
GetProcessMemoryInfo; Linux: /proc/meminfo and resource; macOS: resource, RAM via sysctl, without available memory).
"""
import os, sys, json, ctypes

DEFAULT_PEAK_MB = {'patches': 1800, 'gate': 700, 'parse': 400}   # first run, before any measurement
RESERVE_MB = 700                                        # left to the main process and the OS


def available_mb():
    """free physical memory in MB (None if unknown)"""
    try:
        if sys.platform == 'win32':
            class MS(ctypes.Structure):
                _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in (
                    'total', 'avail', 'tpage', 'apage', 'tvirt', 'avirt', 'aext')]
            m = MS(); m.len = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)): return m.avail / 2 ** 20
        elif os.path.exists('/proc/meminfo'):
            for ln in open('/proc/meminfo'):
                if ln.startswith('MemAvailable:'): return int(ln.split()[1]) / 1024
    except Exception:
        pass
    return None


def peak_mb():
    """peak resident memory of this process in MB (None if unknown)"""
    try:
        if sys.platform == 'win32':
            class PMC(ctypes.Structure):
                _fields_ = [('cb', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
                    'peak_ws', 'ws', 'qpp', 'qp', 'qpnp', 'qnp', 'pagefile', 'peak_pagefile')]
            c = PMC(); c.cb = ctypes.sizeof(PMC)
            k = ctypes.windll.kernel32; psapi = ctypes.windll.psapi
            k.GetCurrentProcess.restype = ctypes.c_void_p
            if psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb): return c.peak_ws / 2 ** 20
        else:
            import resource
            r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return r / 2 ** 20 if sys.platform == 'darwin' else r / 1024
    except Exception:
        pass
    return None


def _load(profile):
    try: return json.load(open(profile))
    except Exception: return {}


def jobs(value, tool, profile=None, log=print, largest=None):
    """worker count: an int as given, or 'auto' (see the module docstring); largest: size of the largest item of this run"""
    if str(value) != 'auto': return max(1, int(value))
    cpu = os.cpu_count() or 1
    rec = _load(profile).get(tool, {}) if profile else {}
    peak = rec.get('peak_mb')
    per = peak or DEFAULT_PEAK_MB.get(tool, 1000)
    if peak and largest and rec.get('largest'): per = max(peak, peak * largest / rec['largest'])
    av = available_mb()
    n = cpu if av is None else max(1, min(cpu, int((av - RESERVE_MB) // per)))
    log('jobs auto (%s): %d (CPUs %d, available RAM %s MB, worker peak %d MB %s)' % (
        tool, n, cpu, '?' if av is None else '%.0f' % av, per, 'measured' if peak else 'default'))
    return n


def _call(fn_item):
    fn, item = fn_item
    return fn(item), peak_mb()


def run(fn, items, njobs, tool=None, profile=None, size=None, initializer=None, initargs=()):
    """yield fn(item) for every item, as they finish (one process when njobs is 1); items largest first by size(item)"""
    items = sorted(items, key=size, reverse=True) if size else list(items)
    peaks = []; big = size(items[0]) if size and items else None
    if njobs <= 1:
        if initializer: initializer(*initargs)
        for it in items: yield fn(it)
        peaks.append(peak_mb())
    else:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        with ProcessPoolExecutor(max_workers=njobs, initializer=initializer, initargs=initargs) as ex:
            futs = [ex.submit(_call, (fn, it)) for it in items]
            try:
                for f in as_completed(futs):
                    r, p = f.result(); peaks.append(p); yield r
            finally:
                for f in futs: f.cancel()
    peaks = [p for p in peaks if p]
    if profile and tool and peaks:
        d = _load(profile); d[tool] = dict(peak_mb=round(max(peaks)), workers=njobs, items=len(items), largest=big)
        try:
            json.dump(d, open(profile, 'w'), indent=1)
        except OSError:
            pass
