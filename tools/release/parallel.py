"""One process-pool helper for the release tools (build_patches_kit.py, the PC-literal gate of patch_audit.py).

The kit build is bound by RAM more than by cores (a bsdiff worker on a 100 MB source peaks above 1.5 GB), so the worker
count is chosen from what the machine has free and from what a worker of that tool really used last time:

  jobs('auto', tool, profile, largest=...)  min(CPU count, available RAM / expected peak of one worker); the expected peak
                               is the largest peak RSS the workers of `tool` reported in the last run (JSON file
                               `profile`, next to the build output), scaled up when this run's largest item is bigger than
                               the largest item of that run (a worker's peak grows with its input); without a measurement
                               a conservative default. The result is an Auto (an int, the start estimate) that also
                               carries the RAM budget and the per-item memory model for run(adaptive=True)
  run(fn, items, jobs, ...)    ProcessPoolExecutor, items sorted largest first (key=size), results as they finish;
                               every worker reports its own peak RSS, which is written back to the profile
  run(..., adaptive=True)      with an Auto: the number of items in flight follows the free RAM, not a fixed count.
                               Each item costs an estimated base + k * size (MB, sizes under MIN_LEARN_MB count as
                               MIN_LEARN_MB); the next item starts while its estimate fits the headroom: free RAM now,
                               minus a reserve, minus what the items in flight have yet to grow (their estimates minus
                               what the workers already hold). Always at least one item, at most the CPU count. k and
                               base are learned while the run goes (from the items that raised their worker's peak RSS,
                               so the peak belongs to them) and kept in the profile. Items come largest first, so few run
                               together at the start and more as they get smaller

Standard library only: available RAM and peak RSS come from the OS (Windows: GlobalMemoryStatusEx /
GetProcessMemoryInfo; Linux: /proc/meminfo and resource; macOS: resource, RAM via sysctl, without available memory).
"""
import os, sys, json, ctypes

DEFAULT_PEAK_MB = {'patches': 1800, 'gate': 700, 'parse': 400}   # first run, before any measurement
RESERVE_MB = 700                                        # left to the main process and the OS
BASE_MB = 150                                           # a worker process with its imports, before any item
MIN_LEARN_MB = 4                                        # sizes below this count as this much in the per-MB model


class Auto(int):
    """the 'auto' worker count: the int is the start estimate; cpu, budget_mb, base_mb and per_mb (MB of worker peak per
    MB of item) drive run(adaptive=True)"""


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
        elif sys.platform == 'darwin':                   # vm_stat: free + purgeable + speculative pages only; 'inactive'
                                                         # pages are not free under the memory compressor (an estimate
                                                         # with them let 8 patch workers thrash a 16 GB Mac)
            import subprocess, re
            out = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=10).stdout
            page = int(re.search(r'page size of (\d+) bytes', out).group(1))
            pages = {k: int(v) for k, v in re.findall(r'^Pages (free|purgeable|speculative):\s+(\d+)', out, re.M)}
            if pages: return sum(pages.values()) * page / 2 ** 20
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


def rss_mb(pid):
    """current resident memory of process pid in MB (None if unknown)"""
    try:
        if sys.platform == 'win32':
            class PMC(ctypes.Structure):
                _fields_ = [('cb', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
                    'peak_ws', 'ws', 'qpp', 'qp', 'qpnp', 'qnp', 'pagefile', 'peak_pagefile')]
            k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p
            h = k.OpenProcess(0x1000, False, pid)                  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h: return None
            try:
                c = PMC(); c.cb = ctypes.sizeof(PMC)
                if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(c), c.cb): return c.ws / 2 ** 20
            finally:
                k.CloseHandle(ctypes.c_void_p(h))
        elif os.path.exists('/proc/%d/statm' % pid):
            return int(open('/proc/%d/statm' % pid).read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 2 ** 20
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
    a = Auto(n); a.cpu = cpu
    a.budget_mb = None if av is None else max(av - RESERVE_MB, 0)
    a.base_mb = rec.get('base_mb', BASE_MB)
    big = (largest or 0) / 2 ** 20
    a.per_mb = rec.get('per_mb') or max(per - a.base_mb, 0) / max(big, MIN_LEARN_MB)
    return a


def _call(fn_item):
    fn, item = fn_item
    p0 = peak_mb()
    r = fn(item)
    return r, p0, peak_mb()


def _save(profile, tool, rec):
    d = _load(profile); d[tool] = rec
    try:
        json.dump(d, open(profile, 'w'), indent=1)
    except OSError:
        pass


def _adaptive_run(fn, items, a, tool, size, initializer, initargs, log):
    """run(adaptive=True): items in flight bounded by the RAM budget (see the module docstring); yields
    (result, worker peak before, worker peak after, item size) and learns base / per (a.base_mb, a.per_mb) as it goes"""
    from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
    mb = lambda it: size(it) / 2 ** 20
    est = lambda it: a.base_mb + a.per_mb * max(mb(it), MIN_LEARN_MB)
    todo = list(items); flight = {}; most = 0; obs = []

    def headroom(ex, flight):
        """RAM an item may still take: free RAM now minus the reserve minus what the items in flight have yet to grow
        (their estimates minus what the pool's workers already hold); the start budget where the OS gives no free RAM"""
        want = sum(e for _, e in flight.values())
        av = available_mb()
        if av is None:
            return float('inf') if a.budget_mb is None else a.budget_mb - want   # no RAM figure: the CPU count limits
        held = sum(x for x in (rss_mb(pid) for pid in list(getattr(ex, '_processes', None) or {})) if x)
        return av - RESERVE_MB - max(want - held, 0)
    from concurrent.futures.process import BrokenProcessPool
    new_pool = lambda: ProcessPoolExecutor(max_workers=a.cpu, initializer=initializer, initargs=initargs)
    ex = new_pool(); solo = False; broke = {}
    try:
        while todo or flight:
            while todo and len(flight) < (1 if solo else a.cpu) and (not flight or est(todo[0]) <= headroom(ex, flight)):
                it = todo.pop(0); flight[ex.submit(_call, (fn, it))] = (it, est(it))
            if len(flight) > most:
                most = len(flight); h = headroom(ex, flight)
                log('%s: up to %d in flight (%s; headroom now %s MB)' % (
                    tool, most, 'next item %.1f MB, estimate %.0f MB' % (mb(todo[0]), est(todo[0])) if todo else 'no item left',
                    '?' if h is None else '%.0f' % h)); sys.stdout.flush()
            done, _ = wait(list(flight), return_when=FIRST_COMPLETED)
            try:
                for f in done:
                    r, p0, p1 = f.result()
                    it, _ = flight.pop(f)
                    if p0 and p1 and p1 > p0 + 1:                # this item raised its worker's peak: the peak is its own
                        obs.append((mb(it), p1))
                        a.base_mb = min(a.base_mb, p1)
                        a.per_mb = max((p - a.base_mb) / max(m, MIN_LEARN_MB) for m, p in obs)
                    solo = False
                    yield r, p0, p1, size(it)
            except BrokenProcessPool:
                # a worker died (out of memory on this machine, or killed): every item in flight goes back to the
                # front of the queue, a fresh pool runs them one at a time with a 25% higher per-MB estimate; an item
                # in flight at a third death stops the run
                back = [it for it, _ in flight.values()]; flight.clear()
                for it in back:
                    broke[id(it)] = broke.get(id(it), 0) + 1
                    if broke[id(it)] > 2: raise
                ex.shutdown(wait=True, cancel_futures=True); ex = new_pool()
                todo[:0] = sorted(back, key=size, reverse=True); solo = True; a.per_mb *= 1.25; a.retried = getattr(a, 'retried', 0) + len(back)
                log('%s: a worker died; %d item(s) in flight go again, one at a time, estimate x1.25' % (tool, len(back))); sys.stdout.flush()
    finally:
        for f in flight: f.cancel()
        ex.shutdown(wait=False, cancel_futures=True)
    a.most = most


def run(fn, items, njobs, tool=None, profile=None, size=None, initializer=None, initargs=(), adaptive=False, log=print):
    """yield fn(item) for every item, as they finish (one process when njobs is 1); items largest first by size(item);
    adaptive=True with an Auto njobs: items in flight follow the RAM budget (module docstring)"""
    items = sorted(items, key=size, reverse=True) if size else list(items)
    peaks = []; big = size(items[0]) if size and items else None
    if adaptive and isinstance(njobs, Auto) and size and items:
        for r, p0, p1, s in _adaptive_run(fn, items, njobs, tool, size, initializer, initargs, log):
            if p1: peaks.append(p1)
            yield r
        if profile and tool and peaks:
            rec = dict(peak_mb=round(max(peaks)), workers='auto (up to %d)' % njobs.most, items=len(items), largest=big,
                       base_mb=round(njobs.base_mb))
            rec['per_mb'] = round(njobs.per_mb, 2)
            _save(profile, tool, rec)
        return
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
                    r, p0, p = f.result(); peaks.append(p); yield r
            finally:
                for f in futs: f.cancel()
    peaks = [p for p in peaks if p]
    if profile and tool and peaks:
        _save(profile, tool, dict(peak_mb=round(max(peaks)), workers=njobs, items=len(items), largest=big))
