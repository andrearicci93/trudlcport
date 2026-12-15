"""Rewrite a bsdiff4 patch so that no EXTRA (literal) run keeps a stretch of FIND_RUN+ (64) bytes that is present in the
patch source (converter step 1, issue #106).

bsdiff picks its matches with a heuristic and sometimes leaves bytes literal that its source holds byte for byte (for
example a relocation table of a base-game script that the PC-copy source added). refine() finds every such stretch
(32-byte rolling hash of the source at a stride of FIND_RUN - 31, fill windows included, the literal runs hashed at every
offset, each hit checked byte by byte and extended, greedy from the left) and turns it into a copy from the source with a
zero delta, by
splitting the control triple: (x, y, z) -> (x, y1, seek to the match), (L, y2, seek), ... with the last seek landing where
the original triple did. The result is an ordinary bsdiff4 patch for the same (old, new): the installer applies it with
bsdiff4.patch as before, and build_patches_kit.py re-applies and checks every patch before writing it.
Kit-builder side only; the hash and the byte comparison are the ones of patch_audit.py (the gate).
"""
import bz2, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import patch_audit as PA

_H = []


def _hasher():
    if not _H: _H.append(PA.Hasher(np, 1 << 22))
    return _H[0]


def offtout(x):
    b = bytearray(abs(x).to_bytes(8, 'little'))
    if x < 0: b[7] |= 0x80
    return bytes(b)


def parse(patch):
    """(control triples, diff bytes, extra bytes, new size) of a bsdiff4 patch"""
    if patch[:8] != b'BSDIFF40': raise ValueError('not bsdiff4')
    lc, ld, nsz = PA.offtin(patch[8:16]), PA.offtin(patch[16:24]), PA.offtin(patch[24:32])
    ctrl = bz2.decompress(patch[32:32 + lc]); diff = bz2.decompress(patch[32 + lc:32 + lc + ld])
    extra = bz2.decompress(patch[32 + lc + ld:])
    tri = [(PA.offtin(ctrl[i:i + 8]), PA.offtin(ctrl[i + 8:i + 16]), PA.offtin(ctrl[i + 16:i + 24])) for i in range(0, len(ctrl), 24)]
    return tri, diff, extra, nsz


def encode(tri, diff, extra, nsz):
    c = bz2.compress(b''.join(offtout(x) + offtout(y) + offtout(z) for x, y, z in tri), 9)
    d = bz2.compress(bytes(diff), 9); e = bz2.compress(bytes(extra), 9)
    return b'BSDIFF40' + offtout(len(c)) + offtout(len(d)) + offtout(nsz) + c + d + e


def _source_index(O, min_run):
    H = _hasher(); s = min_run - PA.W + 1
    st = np.arange(0, len(O) - PA.W + 1, s, dtype=np.int64)
    # fill windows stay in: a literal stretch of real bytes inside zeros may have only fill windows at the source stride
    h = H.at(O, st); o = np.argsort(h, kind='stable')
    z = np.concatenate(([0], (O == 0).astype(np.int8), [0])); d = np.diff(z)
    a, b = (d == 1).nonzero()[0], (d == -1).nonzero()[0]      # the longest zero run of the source: every all-zero
    k = int(np.argmax(b - a)) if len(a) else -1                # window of the literal maps there (all of them hash
    return h[o], st[o], (int(a[k]), int(b[k] - a[k])) if k >= 0 else (0, 0)   # alike, the first one may be short)


def _matches(E, O, idx, min_run):
    """[(offset in E, offset in O, length)] non-overlapping stretches of min_run+ bytes of E present in O"""
    H = _hasher(); hs, st, (zs, zl) = idx; hits = []
    if not len(hs) or len(E) < PA.W: return []
    for c0 in range(0, len(E) - PA.W + 1, 1 << 22):
        hw = H.every(E[c0:c0 + (1 << 22) + PA.W - 1])
        j = np.searchsorted(hs, hw); j[j >= len(hs)] = 0
        ok = (hs[j] == hw).nonzero()[0]
        o = st[j[ok]]
        if zl >= PA.W:                                 # an all-zero window of the literal -> the zero run
            seg = E[c0:c0 + (1 << 22) + PA.W - 1]
            cz = np.concatenate(([0], np.cumsum(seg == 0)))
            o = np.where(cz[ok + PA.W] - cz[ok] == PA.W, zs, o)
        hits += zip((ok + c0).tolist(), o.tolist())
    out, cur = [], 0
    for i, o in hits:                                  # ascending offset in E: greedy from the left
        if i < cur: continue
        bk = PA._common(E, i, O, o, min(i - cur, o), True)
        fw = PA._common(E, i, O, o, min(len(E) - i, len(O) - o), False)
        if bk + fw >= min_run: out.append((i - bk, o - bk, bk + fw)); cur = i + fw
    return out


def refine(old, new, patch, min_run=PA.FIND_RUN):
    """(patch with literal stretches present in old turned into copies, literal bytes moved)"""
    tri, diff, extra, nsz = parse(patch)
    if not any(y >= min_run for x, y, z in tri): return patch, 0
    O = np.frombuffer(old, np.uint8); X = np.frombuffer(extra, np.uint8); idx = None
    out, dout, eout = [], bytearray(), bytearray()
    op = dp = ep = 0; moved = 0
    for x, y, z in tri:
        dseg = diff[dp:dp + x]; dp += x; eseg = X[ep:ep + y]; ep += y
        ms = []
        if y >= min_run:
            if idx is None: idx = _source_index(O, min_run)
            ms = _matches(eseg, O, idx, min_run)
        if not ms:
            out.append((x, y, z)); dout += dseg; eout += eseg.tobytes(); op += x + z; continue
        end = op + x + z                               # where the original triple leaves the old position
        a0 = ms[0][0]
        out.append((x, a0, ms[0][1] - (op + x))); dout += dseg; eout += eseg[:a0].tobytes()
        for k, (a, o, ln) in enumerate(ms):
            b = ms[k + 1][0] if k + 1 < len(ms) else y
            nxt = ms[k + 1][1] if k + 1 < len(ms) else end
            out.append((ln, b - a - ln, nxt - (o + ln))); dout += bytes(ln); eout += eseg[a + ln:b].tobytes(); moved += ln
        op = end
    return encode(out, dout, eout, nsz), moved
