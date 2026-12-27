"""Audit "no game data copied" on the bsdiff4 patches of a release kit, plus the PC-literal gate (converter step 1, issue #106).

Per patch: the output bytes that come from the EXTRA block (= carried literally inside the patch, not derived from the user's
files) and the non-zero bytes of the DIFF block (source + delta). Also the PC-copy share: the bytes the installer reads from
the user's own PC archives as unchanged DRM sections ('pcsec' in the manifest, format 3), which the patches only reference.

--pc DIR (the gate): every EXTRA run of FIND_RUN (64) bytes or more is compared with the whole content of the PC archives
in DIR (patch.000, bigfile.000..003: every entry, DRMs decompressed). Every stretch of 64+ consecutive bytes that a literal
run shares with that content is listed with its PC location (archive, entry hash, offset, DRM part) and counted by length;
stretches of MIN_RUN (128) bytes or more are PC game data inside the patch: the audit exits 1 (FAIL).
How: the literal runs are indexed by a 32-byte rolling hash at a stride of FIND_RUN - 31 (any common stretch of FIND_RUN
bytes contains one indexed window), the PC content is streamed and hashed at every offset, every hash hit is checked byte
by byte (a vectorized pre-check first drops hits that cannot reach FIND_RUN bytes) and extended to the full common
stretch. Every hit is verified, with no 'already found' shortcut, so the result does not depend on how the work is split
among the --jobs worker processes (an earlier version that skipped windows already matched missed longer stretches). Windows that repeat with a period of 1, 2, 3, 4, 6, 8, 12 or 16 bytes (fill, constant vectors) are not indexed:
a common stretch made only of such fill is not reported. The patches are decompressed in parallel and their literal runs
streamed into a temporary file next to the kit (pc_gate_literal.tmp, game-derived, deleted at the end); that file and
the index arrays (.npy next to it) are memory-mapped and shared by the --jobs worker processes that read the PC entries.
--fail-fast (sanity runs on a kit expected to fail): stop at the first stretch of --min-run+ bytes.
Why 64 / 128: the matcher looks at 64+ bytes (32-byte windows alone match constants that unrelated data share). The PC-copy
source (pc_copies.py) and the gate feedback of build_release_kit.py turn every real copy into a reference: on the RC1 data
(4 large DRMs, offline) the stretches went 38.7 KB -> 3.9 KB -> 3.5 KB over two feedback passes, the stretches of 128+ bytes
to 0, while 86 stretches of 64..105 bytes stayed (dtp 41, wave 38, texture 5, script 1, rendermesh 1): byte patterns that
unrelated audio frames, texture blocks and data tables share by chance, which a new patch source does not remove. They are
reported, not failed; a real copy of a part (a section, a relocation table, a header) is longer. --min-run / --find-run
override both.

--baseline DIR: the literal share by DRM section type (the EXTRA runs of a DRM patch mapped onto the parts of the
decompressed baseline file: header, relocation tables, section data by type), other files by extension; this is how the
install-time conversions of issue #106 steps 3 and 4 are measured. --sections TSV writes every part with literal bytes.

--allowlist TSV (with --baseline; issue #106 step 7, the literal gate): every literal byte of the kit (DRM parts, other
files, tru.exe) must be covered by a row of the allowlist (docs/data/kit_literal_allowlist.tsv): columns rel (fnmatch
pattern on the kit path), part (h header, r relocation table, d section data, f a whole file other than a DRM, or *),
type (the part type as --baseline prints it: shaderlib, reloc:dtp, .mul, .exe ..., fnmatch), sid (section id or *),
max_bytes (the most literal bytes the row covers, all its parts together, or *) and the reason. A part is counted on the
first row that matches it; bytes beyond a row's max_bytes and bytes no row matches are outside the allowlist. Exit 2 when
more than --literal-limit (default 0) bytes are outside it.

usage: python -I patch_audit.py KIT_DIR [--top 30] [--json out.json] [--baseline B_DIR [--sections TSV] [--allowlist TSV [--literal-limit 0]]]
       [--pc PC_DIR [--min-run 128] [--find-run 64] [--max-pc-bytes 0] [--jobs N] [--fail-fast]]
       --jobs: worker processes over the PC entries; --fail-fast: stop at the first failing stretch
exit 1 when --pc is given and more than --max-pc-bytes literal bytes equal PC archive content in stretches of --min-run+;
exit 2 when the literal gate (--allowlist) fails.
"""
import sys, os, json, bz2, struct, argparse, collections, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'scripts')); sys.path.insert(0, HERE)

W = 32                                     # rolling hash window
FIND_RUN = 64                              # shortest stretch the matcher finds and reports
MIN_RUN = 128                              # shortest stretch that fails the gate (see the docstring)
PC_ARCHIVES = ('patch.000', 'bigfile.000')
TYPES = {0: 'general', 1: 'empty', 2: 'animation', 3: 'pushbuf_wc', 4: 'pushbuf', 5: 'texture', 6: 'wave', 7: 'dtp',
         8: 'script', 9: 'shaderlib', 10: 'material', 11: 'object', 12: 'rendermesh', 13: 'collisionmesh', 14: 'streamgrouplist'}


def offtin(b):
    y = int.from_bytes(b[:7] + bytes([b[7] & 0x7f]), 'little')
    return -y if b[7] & 0x80 else y


def parse(p):
    d = open(p, 'rb').read()
    if d[:8] != b'BSDIFF40': raise ValueError('not bsdiff4: ' + p)
    lc, ld, nsz = offtin(d[8:16]), offtin(d[16:24]), offtin(d[24:32])
    ctrl = bz2.decompress(d[32:32 + lc]); diff = bz2.decompress(d[32 + lc:32 + lc + ld]); extra = bz2.decompress(d[32 + lc + ld:])
    tri = [(offtin(ctrl[i:i + 8]), offtin(ctrl[i + 8:i + 16]), offtin(ctrl[i + 16:i + 24])) for i in range(0, len(ctrl), 24)]
    runs, pos, epos = [], 0, 0                       # EXTRA runs: (offset in the new file, offset in the extra block, length)
    for x, y, z in tri:
        pos += x
        if y: runs.append((pos, epos, y))
        pos += y; epos += y
    return dict(new=nsz, diff_bytes=sum(t[0] for t in tri), extra_bytes=sum(t[1] for t in tri), patch=len(d),
                diff_nonzero=len(diff) - diff.count(0), extra=extra, runs=runs)


# ------------------------------------------------------------------ PC-literal gate
class Hasher:
    """h(i) = sum_j b[i+j] * P^j mod 2^64 over W bytes, at every offset (prefix sums, numpy uint64 wraps)"""
    def __init__(self, np, chunk):
        self.np = np; P = 0x100000001B3; Pi = pow(P, -1, 1 << 64)
        self.pw = np.cumprod(np.full(chunk + W, P, np.uint64)); self.pw = np.concatenate(([np.uint64(1)], self.pw[:-1]))
        self.ipw = np.cumprod(np.full(chunk + W, Pi, np.uint64)); self.ipw = np.concatenate(([np.uint64(1)], self.ipw[:-1]))
        self.pw32 = self.pw[:W].copy()

    def every(self, a):                               # a: uint8 array, len >= W -> len(a)-W+1 hashes
        np = self.np; n = len(a)
        c = np.empty(n + 1, np.uint64); c[0] = 0
        np.cumsum(a.astype(np.uint64) * self.pw[:n], out=c[1:])
        return (c[W:] - c[:-W]) * self.ipw[:n - W + 1]

    def at(self, a, starts):                          # hashes of the windows starting at starts (same values as every())
        np = self.np; out = np.empty(len(starts), np.uint64)
        for k in range(0, len(starts), 1 << 18):
            s = starts[k:k + (1 << 18)]
            m = a[s[:, None] + np.arange(W)].astype(np.uint64)
            out[k:k + len(s)] = (m * self.pw32).sum(axis=1, dtype=np.uint64)
        return out


def periodic(np, a, starts):
    """windows (at starts) that repeat with a period of 1, 2, 3, 4, 6, 8, 12 or 16 bytes (fill, constant vectors)"""
    out = np.zeros(len(starts), bool)
    for k in range(0, len(starts), 1 << 18):
        s = starts[k:k + (1 << 18)]; m = a[s[:, None] + np.arange(W)]; r = np.zeros(len(s), bool)
        for p in (1, 2, 3, 4, 6, 8, 12, 16): r |= (m[:, p:] == m[:, :-p]).all(axis=1)
        out[k:k + len(s)] = r
    return out


def _common(A, i, B, j, lim, back):
    """number of equal bytes from A[i] / B[j] forwards (or backwards from A[i-1] / B[j-1]), at most lim"""
    n, step = 0, 256
    while n < lim:
        k = min(step, lim - n)
        if back: x, y = A[i - n - k:i - n][::-1], B[j - n - k:j - n][::-1]
        else: x, y = A[i + n:i + n + k], B[j + n:j + n + k]
        ne = (x != y).nonzero()[0]
        if ne.size: return n + int(ne[0])
        n += k; step = min(step * 4, 1 << 22)
    return lim


def _prefilter(np, A, B, g, q, RS, RE, min_run, batch=1 << 16):
    """mask of the hits (literal offset g, PC offset q) whose common stretch can reach min_run bytes: equal bytes counted
    at most min_run - 1 backwards and W + min_run - 1 forwards (within the literal run and the PC entry). Exact: a stretch
    of min_run+ bytes through the window always passes; chance 32-byte window matches are dropped without a Python loop."""
    K = min_run - 1; out = np.zeros(len(g), bool)
    kb = np.arange(1, K + 1); kf = np.arange(W + K)
    for i in range(0, len(g), batch):
        gg, qq = g[i:i + batch], q[i:i + batch]
        ri = np.searchsorted(RS, gg, 'right') - 1; ra, rb = RS[ri], RE[ri]
        ib = gg[:, None] - kb; jb = qq[:, None] - kb; vb = (ib >= ra[:, None]) & (jb >= 0)
        eb = vb & (A[np.where(vb, ib, 0)] == B[np.where(vb, jb, 0)])
        bk = np.where(eb.all(axis=1), K, eb.argmin(axis=1))
        jf_max = len(B)
        i_f = gg[:, None] + kf; jf = qq[:, None] + kf; vf = (i_f < rb[:, None]) & (jf < jf_max)
        ef = vf & (A[np.where(vf, i_f, 0)] == B[np.where(vf, jf, 0)])
        fw = np.where(ef.all(axis=1), W + K, ef.argmin(axis=1))
        out[i:i + batch] = bk + fw >= min_run
    return out


def _parts(raw):
    """[(start, end, label, part, section index, part size)] of a decompressed little-endian DRM (parts as scripts/install_dlc.py
    pc_sections names them: 'h' header, 'r' relocation table, 'd' section data; section id last), or [] if it does not parse"""
    try:
        ver, namesz, padsz, u0, u1, n = struct.unpack('<iiiiii', raw[:24]); p = 24; secs = []
        for _ in range(n):
            size, typ, pad, vid, packed, sid, spec = struct.unpack('<iBBHIII', raw[p:p + 20]); p += 20; secs.append((size, typ, packed >> 8, sid))
        p += namesz + padsz; out = [(0, p, 'header', 'h', 0, p, -1)]
        for i, (size, typ, rel, sid) in enumerate(secs):
            t = TYPES.get(typ, 't%d' % typ)
            out.append((p, p + rel, 'reloc:' + t, 'r', i, rel, sid)); p += rel
            out.append((p, p + size, t, 'd', i, size, sid)); p += size
        return out
    except Exception:
        return []


def _log(*a): print(*a, flush=True)


def by_section_type(B, ents, kit, detail=None):
    """{label: [output bytes, EXTRA bytes]}: the DRM parts of the baseline files (mode cdrm) by section type, the other
    files by extension; EXTRA runs counted on the part they fall in. detail (a dict): {(rel, part, section index): [label,
    section id, part size, EXTRA bytes]} for every part with EXTRA bytes (rel, 'f', 0 for a file that is not a DRM)"""
    import bisect
    import install_dlc as I
    out = collections.defaultdict(lambda: [0, 0])
    if detail is None: detail = {}
    for e in ents:
        p = os.path.join(B, 'mods', e['rel'])
        if not os.path.isfile(p): continue
        runs = parse(os.path.join(kit, e['patch']))['runs']
        parts = _parts(I.cdrm_decode(open(p, 'rb').read(), 'le')) if e.get('mode') == 'cdrm' else []
        if not parts:
            k = os.path.splitext(e['rel'])[1].lower() or e['rel']; x = sum(r[2] for r in runs)
            out[k][0] += e['size']; out[k][1] += x
            if x: detail[(e['rel'], 'f', 0)] = [k, -1, e['size'], x]
            continue
        starts = [q[0] for q in parts]
        for a0, b0, lab, *_ in parts: out[lab][0] += b0 - a0
        for pos, _, n in runs:
            while n > 0:
                i = max(0, bisect.bisect_right(starts, pos) - 1); a0, b0, lab, part, si, size, sid = parts[i]
                k = min(n, b0 - pos) if pos < b0 else n
                out[lab][1] += k; pos += k; n -= k
                detail.setdefault((e['rel'], part, si), [lab, sid, size, 0])[3] += k
    return out


def pc_gate(kit, ents, pc_dir, min_run, tmp, log=_log, jobs=1, stop_at=None, profile=None):
    """literal runs of the kit's patches that share min_run+ consecutive bytes with the PC archives' content.
    The literal bytes go to the file tmp and the index arrays next to it (memory-mapped, shared by the worker processes,
    deleted at the end). jobs: worker processes over the PC entries. stop_at: return as soon as one stretch of that many
    bytes is found (fail-fast)."""
    import numpy as np
    t0 = time.time(); s = min_run - W + 1
    if s < 1: sys.exit('--min-run must be at least %d' % W)
    import parallel
    runs = []; n = 0                                 # runs: (start in the literal file, length, entry index, offset in the new file)
    items = [(k, os.path.join(kit, e['patch']), min_run) for k, e in enumerate(ents)]
    sizes = {it[1]: os.path.getsize(it[1]) for it in items}
    nj = parallel.jobs(jobs, 'parse', profile, log, largest=max(sizes.values(), default=None))  # the patches are decompressed in parallel, streamed into the file
    with open(tmp, 'wb') as f:
        for k, lits in parallel.run(_literal_runs, items, nj, 'parse', profile, size=lambda it: sizes[it[1]]):
            for npos, b in lits: runs.append((n, len(b), k, npos)); f.write(b); n += len(b)
    files = [tmp] + ['%s.%s.npy' % (tmp, k) for k in ('RS', 'RE', 'LW', 'LHs', 'order', 'BM')]
    try:
        if not n: return []
        A = np.memmap(tmp, np.uint8, 'r')
        RS = np.array([r[0] for r in runs] + [len(A)], np.int64)
        RE = np.array([r[0] + r[1] for r in runs] + [len(A)], np.int64)
        LW = np.concatenate([np.arange(a, a + ln - W + 1, s, dtype=np.int64) for a, ln, _, _ in runs])
        H = Hasher(np, 1 << 22)
        keep = ~periodic(np, A, LW); LW = LW[keep].astype(np.uint32 if len(A) < 1 << 32 else np.int64); del keep
        LH = H.at(A, LW.astype(np.int64)); order = np.argsort(LH, kind='stable').astype(np.uint32); LHs = LH[order]; del LH
        BM = np.zeros(1 << 28, np.uint8)             # 2^31-bit prefilter on the top 31 hash bits
        key = LHs >> np.uint64(33); np.bitwise_or.at(BM, (key >> np.uint64(3)).astype(np.int64), (np.uint64(1) << (key & np.uint64(7))).astype(np.uint8))
        del key
        for p, arr in zip(files[1:], (RS, RE, LW, LHs, order, BM)): np.save(p, arr)
        del RS, RE, LW, LHs, order, BM, A
        log('PC gate: %d literal runs of %d+ bytes (%.1f MB), index ready (%.0fs)' % (len(runs), min_run, n / 1e6, time.time() - t0))
        import install_dlc as I
        todo = []
        for an in PC_ARCHIVES:
            arc = I.Archive(os.path.join(pc_dir, an), 'le')
            todo += [(an, h, r['spec'], r['size']) for h in sorted(arc.idx) for r in arc.idx[h]]
        import parallel
        jobs = parallel.jobs(jobs, 'gate', profile, log, largest=max(e[3] for e in todo))
        matches = []; nent = 0; nbytes = 0
        it = parallel.run(_gate_entry, todo, jobs, 'gate', profile, size=lambda e: e[3], initializer=_gate_init,
                          initargs=(files, pc_dir, min_run, stop_at))
        try:
            for size, ms in it:
                nent += 1; nbytes += size; matches += ms
                if nent % 1000 == 0: log('  %d PC entries, %.1f GB, %d matches (%.0fs)' % (nent, nbytes / 1e9, len(matches), time.time() - t0))
                if stop_at and any(m[2] >= stop_at for m in ms): log('PC gate: fail-fast, stopped after %d PC entries' % nent); break
        finally:
            it.close(); _G.clear()
        log('PC gate: %d PC archive entries streamed (%.1f GB), %d matches, %d worker(s) (%.0fs)' % (
            nent, nbytes / 1e9, len(matches), max(1, jobs), time.time() - t0))
        return [dict(rel=ents[runs[m[0]][2]]['rel'], new_offset=runs[m[0]][3] + m[1] - runs[m[0]][0], length=m[2], pc_archive=m[3],
                     pc_hash='%08x' % m[4], pc_spec=m[5], pc_offset=m[6], pc_section=m[7], pc_part=m[8], pc_index=m[9],
                     pc_part_size=m[10]) for m in matches]
    finally:
        for p in files:
            try: os.remove(p)
            except OSError: pass                     # Windows: a map may still be open; the next run overwrites it


def _literal_runs(item):
    """(entry index, [(offset in the new file, bytes)]) of the EXTRA runs of min_run+ bytes of one patch"""
    k, path, min_run = item
    r = parse(path); x = r['extra']
    return k, [(npos, x[epos:epos + ln]) for npos, epos, ln in r['runs'] if ln >= min_run]


_G = {}


def _gate_init(files, pc_dir, min_run, stop_at=None):
    """per process: the shared index (memory-mapped), the PC archives and a hasher"""
    import numpy as np
    import install_dlc as I
    _G.update(np=np, I=I, A=np.memmap(files[0], np.uint8, 'r'), min_run=min_run, stop_at=stop_at, H=Hasher(np, 1 << 22),
              arcs={an: I.Archive(os.path.join(pc_dir, an), 'le') for an in PC_ARCHIVES})
    for k, p in zip(('RS', 'RE', 'LW', 'LHs', 'order', 'BM'), files[1:]): _G[k] = np.load(p, mmap_mode='r')


def _gate_entry(e):
    """(entry size, matches) of one PC archive entry: [(run index, literal offset, length, archive, hash, spec, PC offset,
    PC part label, part, index, part size)]"""
    np, I, A, H = _G['np'], _G['I'], _G['A'], _G['H']
    RS, RE, LW, LHs, order, BM, min_run, stop_at = (_G[k] for k in ('RS', 'RE', 'LW', 'LHs', 'order', 'BM', 'min_run', 'stop_at'))
    an, h, spec, size = e
    d = _G['arcs'][an].read_hash(h, spec); cd = d[:4] == b'CDRM'
    if cd: d = I.cdrm_decode(d, 'le')
    matches = []
    if len(d) < min_run: return len(d), matches
    B = np.frombuffer(d, np.uint8); secs = None
    # every hit is verified (no 'already found' marks): the result does not depend on the order or the split of the work
    for c0 in range(0, len(B) - W + 1, 1 << 22):
        hw = H.every(B[c0:c0 + (1 << 22) + W - 1])
        k2 = hw >> np.uint64(33)
        hit = ((BM[(k2 >> np.uint64(3)).astype(np.int64)] >> (k2 & np.uint64(7)).astype(np.uint8)) & 1).nonzero()[0]
        if not hit.size: continue
        hc = hw[hit]; lo = np.searchsorted(LHs, hc, 'left'); hi = np.searchsorted(LHs, hc, 'right')
        ok = hi > lo
        if not ok.any(): continue
        hit, lo, hi = hit[ok], lo[ok], hi[ok]; cnt = hi - lo
        q = np.repeat(hit, cnt) + c0                 # one row per (PC offset, literal window with that hash)
        j = np.repeat(lo - np.cumsum(np.concatenate(([0], cnt[:-1]))), cnt) + np.arange(cnt.sum())
        wi = np.asarray(order[j]).astype(np.int64); del j
        g = np.asarray(LW[wi]).astype(np.int64)
        pf = _prefilter(np, A, B, g, q, RS, RE, min_run)
        if not pf.any(): continue
        q, g = q[pf], g[pf]; diag = g - q
        o = np.lexsort((g, diag)); q, g, diag = q[o], g[o], diag[o]
        u, first = np.unique(diag, return_index=True); bounds = list(first) + [len(diag)]
        for t in range(len(u)):
            i, end_i = bounds[t], bounds[t + 1]
            while i < end_i:
                gi, qi = int(g[i]), int(q[i])
                ri = int(np.searchsorted(RS, gi, 'right')) - 1; ra, rb = int(RS[ri]), int(RE[ri])
                bk = _common(A, gi, B, qi, min(gi - ra, qi), True)
                fw = _common(A, gi, B, qi, min(rb - gi, len(B) - qi), False)
                a0, ln = gi - bk, bk + fw
                if ln >= min_run:
                    if cd and secs is None: secs = _parts(d)
                    pq = qi - bk; st = [x[2:6] for x in (secs or []) if x[0] <= pq < x[1]]
                    matches.append((ri, a0, ln, an, h, spec, pq) + (st[0] if st else ('file', 'f', 0, len(d))))
                    if stop_at and ln >= stop_at: return len(d), matches     # fail-fast
                i = int(np.searchsorted(g[i:end_i], gi + max(fw, 1))) + i
    return len(d), matches


def read_allowlist(path):
    """rows of the literal allowlist: [dict(rel, part, type, sid, max, reason, line)]"""
    out = []
    for n, ln in enumerate(open(path, encoding='utf-8'), 1):
        if not ln.strip() or ln.startswith('#'): continue
        c = ln.rstrip('\n').split('\t')
        if c[0] == 'rel': continue
        if len(c) < 6 or not c[5].strip(): raise ValueError('%s:%d: 6 columns needed, the last one the reason' % (path, n))
        out.append(dict(rel=c[0], part=c[1], type=c[2], sid=c[3], max=None if c[4] == '*' else int(c[4]), reason=c[5], line=n, used=0))
    return out


def literal_gate(detail, allow):
    """detail {(rel, part, index): [type, sid, size, literal bytes]} against the allowlist rows: (bytes outside the
    allowlist, [(rel, part, index, type, sid, bytes outside)]); the rows get their 'used' byte counts"""
    import fnmatch
    out, outside = 0, []
    for (rel, part, si), (lab, sid, size, x) in sorted(detail.items()):
        left = x
        for a in allow:
            if not (fnmatch.fnmatchcase(rel, a['rel']) and a['part'] in ('*', part) and fnmatch.fnmatchcase(lab, a['type'])
                    and a['sid'] in ('*', str(sid))): continue
            k = left if a['max'] is None else max(0, min(left, a['max'] - a['used']))
            a['used'] += k; left -= k
            break                                       # the first matching row only
        if left: out += left; outside.append((rel, part, si, lab, sid, left))
    return out, outside


def literal_union(rows, t):
    """literal bytes covered by matches of t+ bytes: (total, per file, per PC part type); a literal byte equal to several
    PC places counts once in the totals and once per place in the per-type sums"""
    iv = collections.defaultdict(list); by_type = collections.Counter()
    for m in rows:
        if m['length'] >= t: iv[m['rel']].append((m['new_offset'], m['new_offset'] + m['length'])); by_type[m['pc_section']] += m['length']
    per_file = collections.Counter()
    for rel, v in iv.items():
        v.sort(); ca, cb = v[0]
        for a, b in v[1:]:
            if a > cb: per_file[rel] += cb - ca; ca, cb = a, b
            else: cb = max(cb, b)
        per_file[rel] += cb - ca
    return sum(per_file.values()), per_file, by_type


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kit'); ap.add_argument('--top', type=int, default=25); ap.add_argument('--json')
    ap.add_argument('--pc', help='PC game folder (patch.000, bigfile.000..): run the PC-literal gate')
    ap.add_argument('--min-run', type=int, default=MIN_RUN, help='gate: shortest stretch that fails it (default %(default)s)')
    ap.add_argument('--find-run', type=int, default=FIND_RUN, help='shortest stretch searched and reported (default %(default)s)')
    ap.add_argument('--max-pc-bytes', type=int, default=0)
    ap.add_argument('--jobs', default='auto', help='gate worker processes, or auto (parallel.py: CPUs and free RAM; default)')
    ap.add_argument('--fail-fast', action='store_true', help='gate: stop at the first stretch of --min-run+ bytes and exit 1')
    ap.add_argument('--baseline', help='baseline folder (mods/): literal share by DRM section type')
    ap.add_argument('--sections', help='with --baseline: write every DRM part (or other file) with EXTRA bytes to this TSV '
                                       '(rel, part h/r/d/f, section index, type, section id, part size, EXTRA bytes)')
    ap.add_argument('--allowlist', help='with --baseline: the literal gate (issue #106 step 7), e.g. docs/data/kit_literal_allowlist.tsv')
    ap.add_argument('--literal-limit', type=int, default=0, help='literal gate: most bytes allowed outside the allowlist (default 0)')
    a = ap.parse_args()
    man = json.load(open(os.path.join(a.kit, 'manifest.json')))
    rows = []; by = collections.defaultdict(lambda: [0, 0, 0, 0, 0])
    ents = man['files'] + man.get('extra', [])
    x = man.get('exe')
    if x and x.get('patch'): ents.append(x)
    elif x:                                                # format 4: the installer makes it (exe catalogue + recipe)
        print('tru.exe: no patch in the kit, 0 bytes of it carried (profile %s, md5 %s, made from the player\'s exe)' % (x.get('profile'), x['md5']))
    auth = [e for e in ents if not e['patch'].endswith('.bsdiff')]
    if auth: print('port-authored files shipped as they are (not game data):', ', '.join('%s (%d B)' % (e['rel'], e['size']) for e in auth))
    pent = [e for e in ents if e not in auth]
    for e in pent:
        r = parse(os.path.join(a.kit, e['patch'])); ext = os.path.splitext(e['rel'])[1].lower() or e['rel']
        pcs = sum(s[2] for g in e.get('pcsec') or [] for s in g['parts'])
        lit = r['extra_bytes'] + r['diff_nonzero']
        rows.append(dict(rel=e['rel'], new=r['new'], extra=r['extra_bytes'], diff_nonzero=r['diff_nonzero'], patch=r['patch'], pcsec=pcs,
                         extra_pct=100.0 * r['extra_bytes'] / max(1, r['new']), new_pct=100.0 * lit / max(1, r['new'])))
        b = by[ext]; b[0] += r['new']; b[1] += r['extra_bytes']; b[2] += r['diff_nonzero']; b[3] += 1; b[4] += pcs
    import shader_recipe as SR                             # 'shdr': port instructions the recipes store as they are
    glue = {e['rel']: SR.glue_bytes(e['shdr']) for e in pent if e.get('shdr')}
    T = sum(r['new'] for r in rows); X = sum(r['extra'] for r in rows); Z = sum(r['diff_nonzero'] for r in rows)
    PCS = sum(r['pcsec'] for r in rows)
    print('kit %s (format %s)  files %d  output bytes %d' % (man.get('build'), man.get('format'), len(rows), T))
    print('  literal share (EXTRA, carried in the patches): %d = %.2f%%' % (X, 100.0 * X / T))
    print('  non-zero DIFF bytes (delta against the source): %d = %.2f%%' % (Z, 100.0 * Z / T))
    if glue: print('  shader glue stored in the recipes (shdr, counted as literal by the gate): %d bytes in %d files' % (sum(glue.values()), len(glue)))
    print('  PC-copy source (sections read from the user\'s PC archives, referenced only): %d = %.2f%% (%d files)' % (
        PCS, 100.0 * PCS / T, sum(1 for r in rows if r['pcsec'])))
    print('\nby extension: n  MB_output  %extra  %delta  %pc-copy')
    for k, (n, x, z, c, p) in sorted(by.items(), key=lambda kv: -kv[1][0]):
        print('  %-8s %4d %9.1f %6.1f %6.1f %6.1f' % (k, c, n / 1e6, 100.0 * x / max(1, n), 100.0 * z / max(1, n), 100.0 * p / max(1, n)))
    print('\nmost literal (extra%):')
    for r in sorted(rows, key=lambda r: -r['extra'])[:a.top]:
        print('  %6.1f%%  %10d  %s' % (r['extra_pct'], r['extra'], r['rel']))
    out = dict(total=T, extra=X, diff_nonzero=Z, pcsec=PCS, rows=rows, shader_glue=sum(glue.values()))
    if a.baseline:
        det = {}
        bt = by_section_type(a.baseline, [e for e in pent if e['rel'] != 'tru.exe'], a.kit, det)
        if a.sections:
            with open(a.sections, 'w') as fo:
                fo.write('rel\tpart\tindex\ttype\tsid\tsize\textra\n')
                for (rel, part, si), (lab, sid, size, x) in sorted(det.items(), key=lambda kv: -kv[1][3]):
                    fo.write('%s\t%s\t%d\t%s\t%d\t%d\t%d\n' % (rel, part, si, lab, sid, size, x))
        print('\nby DRM part type (baseline %s): MB_output  MB_extra  %%extra' % os.path.basename(os.path.normpath(a.baseline)))
        for k, (n, x) in sorted(bt.items(), key=lambda kv: -kv[1][1]):
            if x or n > 1e6: print('  %-22s %9.1f %9.1f %6.1f' % (k, n / 1e6, x / 1e6, 100.0 * x / max(1, n)))
        out['by_type'] = {k: v for k, v in bt.items()}
        for r in rows:                                     # the exe patch (port code) is a part of its own
            if r['rel'] == 'tru.exe' and r['extra']: det[('tru.exe', 'f', 0)] = ['.exe', -1, r['new'], r['extra']]
        for rel, g in glue.items():                        # stored shader glue: a part of its own (part g)
            if g: det[(rel, 'g', 0)] = ['shaderglue', -1, g, g]
    lit_fail = False
    if a.allowlist:
        if not a.baseline: sys.exit('--allowlist needs --baseline')
        allow = read_allowlist(a.allowlist); n_out, outside = literal_gate(det, allow)
        print('\nliteral gate (issue #106 step 7), allowlist %s:' % a.allowlist)
        for r in allow:
            print('  line %3d  %10d / %-10s  %s %s %s %s  %s' % (r['line'], r['used'], '*' if r['max'] is None else r['max'], r['rel'],
                                                               r['part'], r['type'], r['sid'], r['reason'][:70]))
        for rel, part, si, lab, sid, x in sorted(outside, key=lambda t: -t[5])[:a.top]:
            print('  outside: %10d  %s %s%d %s id %d' % (x, rel, part, si, lab, sid))
        lit_fail = n_out > a.literal_limit
        print('literal gate: %d literal bytes outside the allowlist in %d parts: %s (limit %d bytes)' % (
            n_out, len(outside), 'FAIL' if lit_fail else 'PASS', a.literal_limit))
        out.update(literal_outside=n_out, literal_allow=[{k: v for k, v in r.items()} for r in allow])
    fail = False
    if a.pc:
        if a.find_run > a.min_run: sys.exit('--find-run must not exceed --min-run')
        mrows = pc_gate(a.kit, pent, a.pc, a.find_run, os.path.join(os.path.dirname(os.path.abspath(a.kit)), 'pc_gate_literal.tmp'),
                        jobs=a.jobs, stop_at=a.min_run if a.fail_fast else None,
                        profile=os.path.join(os.path.dirname(os.path.abspath(a.kit)), 'release_jobs.json'))
        print("\nliteral bytes equal to the PC archives' content, by stretch length (bytes counted per stretch):")
        for lo, hi in ((a.find_run, 128), (128, 256), (256, 1024), (1024, 1 << 62)):
            sel = [m for m in mrows if lo <= m['length'] < hi]
            if lo < hi: print('  %5d..%-6s %6d stretches  %10d bytes' % (lo, '' if hi > 1 << 40 else hi - 1, len(sel), sum(m['length'] for m in sel)))
        nf = literal_union(mrows, a.find_run)[0]
        n, per_file, by_type = literal_union(mrows, a.min_run)
        print('  in stretches of %d+ bytes: %d (%.4f%% of the output), information only' % (a.find_run, nf, 100.0 * nf / T))
        print("PC-literal gate: literal bytes equal to the PC archives' content in stretches of %d+ bytes: %d (%.4f%% of the output)" % (
            a.min_run, n, 100.0 * n / T))
        if n:
            print('  by PC part type (a stretch found at several PC places counts each time):', ', '.join('%s %.2f MB' % (k, v / 1e6) for k, v in by_type.most_common()))
            for rel, v in per_file.most_common(a.top): print('  %10d  %s' % (v, rel))
            for m in sorted((m for m in mrows if m['length'] >= a.min_run), key=lambda m: -m['length'])[:a.top]:
                print('    %8d B  %s @%d  =  %s %s spec %s @%d (%s)' % (m['length'], m['rel'], m['new_offset'], m['pc_archive'], m['pc_hash'],
                                                                     m['pc_spec'], m['pc_offset'], m['pc_section']))
        fail = n > a.max_pc_bytes
        print('PC-literal gate: %s (limit %d bytes)%s' % ('FAIL' if fail else 'PASS', a.max_pc_bytes,
                                                         ' - fail-fast: the counts above cover the PC entries read so far' if a.fail_fast and fail else ''))
        out.update(pc_literal=n, pc_literal_found=nf, pc_literal_files=dict(per_file), pc_literal_types=dict(by_type),
                   pc_literal_matches=mrows, pc_min_run=a.min_run, pc_find_run=a.find_run)
    import parallel
    print('peak RSS of this process: %s MB' % ('%.0f' % parallel.peak_mb() if parallel.peak_mb() else '?'))
    if a.json: json.dump(out, open(a.json, 'w'), indent=1)
    sys.exit(1 if fail else 2 if lit_fail else 0)


if __name__ == '__main__':
    main()
