#!/usr/bin/env python3
"""mul_audio_nch.py - real audio for the DLC .mul streams, encoded for tru.exe's own IMA decoder (#106 step 2).

A PC .mul (cinstream, music, audio/streams) keeps its audio as IMA ADPCM. Word 3 of the header is the channel count
(= the Xbox stream count: 1, 2, 4 or 6); every audio block holds the channels one after another (plane k = Xbox
stream k), each as 36-byte blocks of 64 samples. swap() replaces only these IMA bytes in a converted .mul (the silent
stub written by mul_convert / music_convert) with the decoded Xbox streams; every other byte stays.

tru.exe does not decode .mul streams with FMOD but with its own MMX decoder (0x5957a0, tables built at 0x595670;
docs/ENGINE.md 18.5), modelled exactly by decode_game():
  * block = header sample (int16) + step index (byte 2); samples 1..63 come from nibbles 1..63, nibble 0 is ignored
    ("game order"; FMOD and the Wave sections use nibble 0 for sample 1, "FSB order")
  * the step is capped at 8191 (indices 75..88 all decode with 8191)
  * diff = (mult * 4 * step) >> 16 with mult = +-2048 * (2n + 1), i.e. floor(+-(2n + 1) * step / 8)
  * four samples per MMX step with saturating sums
An encoder that does not know the cap drifts in loud high-frequency parts (sibilants) and jumps back at the next
block header: a click. encode_game() searches every block on the exact decoder.

Encoders (--encoder, swap(..., encoder=)):
  game   default: per block the better (squared error under decode_game) of a beam search on the exact decoder (all 89
         start indices, 128 paths for samples 1..7, then 16) and the 'blind' encode of that block
  blind  the standard IMA encoder of wave_convert (steps up to 32767) in game order; fast, clicks where the cap bites
  fsb    wave_convert.ima_encode_fsb in FSB order, what this tool wrote before; kept for comparisons only
The beam keeps the K cheapest candidates by the integer key (cost << 12) | (path * 16 + position): the keys are unique,
so the kept set and its order (ties by path and position) are the same on every machine and numpy build. It scores
only the nibbles around each path's best one (HALF) and searches a block in full at the steps where a left-out
nibble could have made the cut, so the bytes are those of the full search (--selftest checks it).
Speed: every block is searched on its own and the blind encoder looks only one block back, so each channel is cut
into ranges of JOB_BLOCKS blocks (each with one lead block in front) and encoded by --jobs processes (or --threads
threads of one process: numpy releases the GIL in the array operations, and no samples are copied). The bytes do not
depend on --jobs, --threads, the range size, the beam chunk or HALF (--selftest checks them).
Native search: with the library built from tools/native/mul_beam.c (tools/native/build_mul_beam.py) the beam search of
the default window runs in C through ctypes (~6x faster under full load, the GIL is released during the call) with the
same bytes. Where it is looked for: MUL_NATIVE_LIB (a file path), else mul_beam.dll / mul_beam.so next to this file.
Missing, not loadable, another ABI version or MUL_NATIVE=0: the numpy search runs, same bytes. native_info() says which
one and the library's md5; --selftest checks the native search against numpy, tools/native/test_mul_beam.py in depth.

Usage (from the repository root; ffmpeg with the XMA decoder as in tools/audio_parse.py):
  python -I tools/mul_audio_nch.py swap XBOX.mul PC_IN.mul PC_OUT.mul [--jobs N | --threads N] [--encoder game|blind|fsb]
  python -I tools/mul_audio_nch.py check PC.mul XBOX.mul
        per channel: the PC .mul decoded as the game does (and in FSB order, for comparison) against the decoded Xbox
        stream: SNR, largest |difference|, 99.9 % quantile
  python -I tools/mul_audio_nch.py basepairs [--jobs N]
        base pairs work/music/*.mul.pc / *.mul.xb: re-encode, correlation with the real PC audio per channel
  python -I tools/mul_audio_nch.py --selftest
        synthetic signals and a synthetic .mul, no game data, no ffmpeg; exit 1 on a failed check (with the native
        library also native = numpy; MUL_NATIVE=0 runs every check on numpy alone)
--jobs N: processes (default 1; 0 = all logical CPUs). --threads N: threads of this process instead (0 = all CPUs).
Library: swap(xd, pd, encoder=None, jobs=1, threads=1) -> (bytes, info); encode_planes(pcm, encoder, jobs, threads=)
-> [blocks per channel]; decode_game(blocks) -> samples; plane_blocks(pd) -> [blocks per channel].
"""
import sys, os, struct, glob, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mul_audio as MA
import mul_convert as M
from wave_convert import _enc_step, ima_encode_fsb
from audio_parse import IMA_STEP, IMA_IDX, ima_decode_fsb

ENCODERS = ('game', 'blind', 'fsb')
JOB_BLOCKS = 2048        # blocks per work item (one range of one channel)
CHUNK = 256              # blocks per numpy step of the beam search (rows are independent)
HALF = (3, 1)            # beam window: nibbles best +- HALF around each path (samples 1..J0-1, then the rest)
HEADER_SIZE = 0x800      # the audio / cinematic blocks start here

# ---- tru.exe's .mul IMA decoder (0x5957a0) --------------------------------------------------------------------------
STEP_GAME = np.minimum(np.array(IMA_STEP, dtype=np.int64), 8191)   # capped at start-up (cmp 0x1fff / jle), then x4
IDX16 = np.array(IMA_IDX * 2, dtype=np.int64)
_A16 = np.arange(16, dtype=np.int64)
MULT16 = np.where(_A16 & 8, -2048 * (2 * (_A16 & 7) + 1), 2048 * (2 * (_A16 & 7) + 1))   # table 0xcd3fd0
# the beam search scores the nibbles by position in rising-diff order (the same order for every step index)
ORDER = np.array([15, 14, 13, 12, 11, 10, 9, 8, 0, 1, 2, 3, 4, 5, 6, 7])
DIFF = ((MULT16[None, :] * (4 * STEP_GAME)[:, None]) >> 16)[:, ORDER]    # [89, 16] diff per step index and position
NEXT = np.clip(np.arange(89)[:, None] + IDX16[None, ORDER], 0, 88)       # [89, 16] next step index
INV4 = 4.0 / STEP_GAME                                                    # nibble magnitude ~ |target| * 4 / step
_BIG = np.int64(1) << 62
_WINDOW = {}
_STATS = dict(full=0)    # block steps the window search handed to the full search (selftest)

# ---- native beam search (tools/native/mul_beam.c through ctypes; numpy below is the fallback with the same bytes) ------
NATIVE_ABI = 1           # mul_beam_version() of a library this file can call (LOOPS are optional: an older library lacks them)
NATIVE_NAME = 'mul_beam' + ('.dll' if os.name == 'nt' else '.dylib' if sys.platform == 'darwin' else '.so')
_TABLES_C = tuple(np.ascontiguousarray(t, dtype=np.int64) for t in (DIFF, NEXT, ORDER))
_DECODE_C = tuple(np.ascontiguousarray(t, dtype=np.int32) for t in (     # decode_game: diff and next index per step index and nibble
    (MULT16[None, :] * (4 * STEP_GAME)[:, None]) >> 16, np.clip(np.arange(89)[:, None] + IDX16[None, :], 0, 88)))
_IMA_C = tuple(np.ascontiguousarray(t, dtype=np.int32) for t in (IMA_STEP, IMA_IDX))
LOOPS = ('ima_blocks', 'game_decode', 'fsb_decode')
_NATIVE = {}             # 'fn': ctypes function or None, 'info': native_info(), LOOPS as 'fn' (all or none) - filled on first use


def native_lib_path():
    """the library this process would load: MUL_NATIVE_LIB, else mul_beam.dll / .so next to this file"""
    return os.environ.get('MUL_NATIVE_LIB') or os.path.join(os.path.dirname(os.path.abspath(__file__)), NATIVE_NAME)


def _load_native():
    """(ctypes function or None, info dict); info: native (bool), path, md5, reason (why numpy)"""
    path = native_lib_path()
    info = dict(native=False, path=path, md5=None, reason=None)
    if os.environ.get('MUL_NATIVE', '1') == '0':
        info['reason'] = 'MUL_NATIVE=0'
        return None, info
    if not os.path.isfile(path):
        info['reason'] = 'no library at %s' % path
        return None, info
    import ctypes
    import hashlib
    with open(path, 'rb') as fh:
        info['md5'] = hashlib.md5(fh.read()).hexdigest()
    try:
        lib = ctypes.CDLL(path)
        lib.mul_beam_version.restype = ctypes.c_int
        version = lib.mul_beam_version()
        fn = lib.mul_beam_blocks
    except (OSError, AttributeError) as err:
        info['reason'] = 'library not loadable: %s' % str(err)[:200]
        return None, info
    if version != NATIVE_ABI:
        info['reason'] = 'library ABI %d, this file needs %d' % (version, NATIVE_ABI)
        return None, info
    fn.restype = ctypes.c_int
    fn.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_int, ctypes.c_int, ctypes.c_int] + [ctypes.c_void_p] * 5
    info['native'] = True
    if all(hasattr(lib, name) for name in LOOPS):
        lib.ima_blocks.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_void_p, ctypes.c_int] + [ctypes.c_void_p] * 3
        lib.game_decode.argtypes = lib.fsb_decode.argtypes = [ctypes.c_void_p, ctypes.c_int64] + [ctypes.c_void_p] * 3
        for name in LOOPS:
            _NATIVE[name] = getattr(lib, name)
            _NATIVE[name].restype = ctypes.c_int
    return fn, info


def native_beam():
    """the ctypes function mul_beam_blocks, or None (no library, MUL_NATIVE=0, load error, other ABI)"""
    if 'fn' not in _NATIVE:
        _NATIVE['fn'], _NATIVE['info'] = _load_native()
    return _NATIVE['fn']


def native_info():
    """dict(native, path, md5, reason) of this process's beam search"""
    native_beam()
    return dict(_NATIVE['info'])


def native_line():
    """one log line: which beam search this process runs"""
    i = native_info()
    if i['native']:
        return 'audio encoder: native beam search %s (md5 %s)' % (i['path'], i['md5'])
    return 'audio encoder: numpy beam search (%s)' % i['reason']


def use_native(flag):
    """switch the native search on (if the library loads) or off for this process; returns whether it is on"""
    _NATIVE.clear()
    if not flag:
        _NATIVE['fn'] = None
        _NATIVE['info'] = dict(native=False, path=native_lib_path(), md5=None, reason='switched off (use_native)')
    return native_beam() is not None


def _beam_blocks_native(X, K, K0, J0):
    """(blocks, sse) from the library, or None when it is missing or refuses the parameters"""
    fn = native_beam()
    if fn is None or not len(X) or max(K, K0) > 256:
        return None
    xc = np.ascontiguousarray(X, dtype=np.int64)
    out = np.zeros((len(xc), 36), dtype=np.uint8)
    sse = np.zeros(len(xc), dtype=np.int64)
    diff, nxt, order = _TABLES_C
    rc = fn(xc.ctypes.data, len(xc), K, K0, J0, diff.ctypes.data, nxt.ctypes.data, order.ctypes.data,
            out.ctypes.data, sse.ctypes.data)
    return (out, sse) if rc == 0 else None


def has_loops():
    """True when the library in use also has the LOOPS"""
    return native_beam() is not None and all(name in _NATIVE for name in LOOPS)


def ima_blocks_native(x, first=None, fsb=False):
    """[nblk, 36] uint8 of the plain IMA encoder for int32 samples [nblk, 64], or None (no library with ima_blocks). first:
    uint8 per block, 1 = the start of a sound (index 0); fsb: nibble order of an FSB sound, else that of a .mul"""
    if not len(x) or not has_loops():
        return None
    fn = _NATIVE['ima_blocks']
    xc = np.ascontiguousarray(x, dtype=np.int32)
    out = np.empty((len(xc), 36), dtype=np.uint8)
    step, index = _IMA_C
    rc = fn(xc.ctypes.data, len(xc), None if first is None else first.ctypes.data, int(fsb), step.ctypes.data, index.ctypes.data,
            out.ctypes.data)
    return out if rc == 0 else None


def decode_native(b, fsb=False):
    """int16 samples of [nblk, 36] uint8 blocks by the library, or None: decode_game, fsb: audio_parse.ima_decode_fsb"""
    if not has_loops():
        return None
    fn, tables = (_NATIVE['fsb_decode'], _IMA_C) if fsb else (_NATIVE['game_decode'], _DECODE_C)
    bc = np.ascontiguousarray(b, dtype=np.uint8)
    out = np.empty(len(bc) * 64, dtype=np.int16)
    return out if fn(bc.ctypes.data, len(bc), *(t.ctypes.data for t in tables), out.ctypes.data) == 0 else None


def _sat(x):
    return np.clip(x, -32768, 32767)


def decode_game(blocks):
    """exact model of tru.exe 0x5957a0: mono IMA blocks ([nb, 36] uint8 or bytes) -> int16 samples (64 per block).
    Header: sample (int16) + step index (byte 2); nibble 0 is ignored, samples 1..63 from nibbles 1..63; step
    min(IMA_STEP[i], 8191); diff = (mult * 4 * step) >> 16; per group of 4 samples (MMX)
    o0 = sat(prev + d0), o1 = sat(o0 + d1), o2 = sat(o0 + sat(d1 + d2)), o3 = sat(o1 + sat(d2 + d3))."""
    b = blocks if isinstance(blocks, np.ndarray) else np.frombuffer(blocks[:len(blocks) // 36 * 36], dtype=np.uint8).reshape(-1, 36)
    nb = len(b)
    if nb == 0:
        return np.zeros(0, dtype=np.int16)
    fast = decode_native(b)
    if fast is not None:
        return fast
    nib = np.empty((nb, 64), dtype=np.int64)
    nib[:, 0::2] = b[:, 4:] & 15
    nib[:, 1::2] = b[:, 4:] >> 4
    idx = np.clip(b[:, 2].astype(np.int64), 0, 88)
    d = np.zeros((nb, 64), dtype=np.int64)
    for j in range(1, 64):
        d[:, j] = (MULT16[nib[:, j]] * (4 * STEP_GAME[idx])) >> 16
        idx = np.clip(idx + IDX16[nib[:, j]], 0, 88)
    hdr = b[:, 0].astype(np.int64) | (b[:, 1].astype(np.int64) << 8)
    prev = np.where(hdr >= 32768, hdr - 65536, hdr)
    out = np.empty((nb, 64), dtype=np.int64)
    for g in range(16):
        v = d[:, 4 * g:4 * g + 4].copy()
        v[:, 0] = _sat(v[:, 0] + prev)
        w = v.copy()
        w[:, 1:] = _sat(v[:, 1:] + v[:, :-1])
        o = w.copy()
        o[:, 2:] = _sat(w[:, 2:] + w[:, :-2])
        out[:, 4 * g:4 * g + 4] = o
        prev = o[:, 3]
    return out.reshape(-1).astype(np.int16)


# ---- encoders --------------------------------------------------------------------------------------------------------
def _pad_blocks(pcm):
    """1-D samples -> [nblocks, 64] int64, clipped to int16, the last sample repeated up to a whole block"""
    pcm = np.clip(np.asarray(pcm, dtype=np.int64), -32768, 32767)
    n = len(pcm)
    nb = max(1, -(-n // 64))
    x = np.empty(nb * 64, dtype=np.int64)
    x[:n] = pcm
    x[n:] = pcm[-1] if n else 0
    return x.reshape(nb, 64)


def _pack(first, start, nibs):
    """header sample, start index and 64 nibbles per block -> [nb, 36] uint8 (game order: nibble j = sample j)"""
    out = np.zeros((len(first), 36), dtype=np.uint8)
    p16 = first.astype(np.int16).view(np.uint16)
    out[:, 0] = p16 & 255
    out[:, 1] = p16 >> 8
    out[:, 2] = start
    out[:, 4:] = (nibs[:, 0::2] | (nibs[:, 1::2] << 4)).astype(np.uint8)
    return out


def _window(h):
    """[2h + 3, 89 * 16]: the diff at position lo - 1 + k (clipped to 0..15) for column index * 16 + lo; h=None: the
    16 positions (k) for column index * 16"""
    if h not in _WINDOW:
        pos = np.tile(np.arange(16), (16, 1)) if h is None else np.clip(np.arange(16)[:, None] + np.arange(-1, 2 * h + 2), 0, 15)
        _WINDOW[h] = np.ascontiguousarray(DIFF[:, pos].reshape(89 * 16, -1).T)
    return _WINDOW[h]


def _sq_err(d, tb, lo_b, hi_b):
    """squared error of every candidate, d [w, m, S]: (sat(base + d) - x)^2 = clip(d + base - x, -32768 - x, 32767 - x)^2"""
    e = d + tb
    np.clip(e, lo_b, hi_b, out=e)
    e *= e
    return e


def _top(e2, cost, first, keep):
    """the keep smallest keys (cost + err) << 12 | (path * 16 + first + k) of e2 [w, m, S] per block, cheapest first"""
    w, m, S = e2.shape
    key = np.empty((m, w, S), dtype=np.int64)
    kt = key.transpose(1, 0, 2)
    np.left_shift(e2, 12, out=kt)
    kt += ((cost << 12) + np.arange(S) * 16 + first)[None]
    kt += np.arange(w)[:, None, None]
    kk = np.partition(key.reshape(m, w * S), keep - 1, axis=1)[:, :keep]
    kk.sort(axis=1)
    return kk


def _beam_rows(xb, K, K0, J0, half=HALF):
    """beam search for the blocks xb [m, 64] -> (blocks [m, 36], squared error [m]). half=None: every nibble of every
    path is scored (the reference for the window search, same result)."""
    m = len(xb)
    rows = np.arange(m)[:, None]
    S = 89
    idx = np.tile(np.arange(89, dtype=np.int64), (m, 1))
    o1 = np.repeat(xb[:, :1], 89, axis=1)
    o2 = o1.copy()
    dl = np.zeros_like(o1)
    cost = np.zeros((m, 89), dtype=np.int64)
    par_h = np.zeros((64, m, max(K0, K, 89)), dtype=np.uint8)     # back pointers: path of the previous sample
    nib_h = np.zeros_like(par_h)                                  # and the nibble
    for j in range(1, 64):
        keep = min(K0 if j < J0 else K, S * 16)
        base = o1 if j % 4 in (0, 1) else o2 + dl
        xj = xb[:, j:j + 1]
        tb = base - xj
        lo_b, hi_b = np.repeat(-32768 - xj, S, axis=1), np.repeat(32767 - xj, S, axis=1)
        h = None if half is None else half[0] if j < J0 else half[1]
        if h is None or S * (2 * h + 1) < keep:                                         # window narrower than the beam
            kk = _top(_sq_err(_window(None)[:, idx * 16], tb, lo_b, hi_b), cost, 0, keep)
        else:
            n = np.minimum(7, (np.abs(tb) * INV4[idx]).astype(np.int64))
            lo = np.clip(np.where(tb <= 0, 8 + n, 7 - n) - h, 0, 15 - 2 * h)
            e2 = _sq_err(_window(h)[:, idx * 16 + lo], tb, lo_b, hi_b)                  # [2h + 3, m, S]
            kk = _top(e2[1:-1], cost, lo, keep)
            # the error is V-shaped along rising diffs: where it rises towards the window's outer neighbours, every
            # left-out nibble of the path costs at least the cheaper neighbour
            okL = (lo == 0) | (e2[0] > e2[1])
            okR = (lo == 15 - 2 * h) | (e2[-1] > e2[-2])
            bL = np.where(lo == 0, _BIG, (cost + e2[0]) << 12)
            bR = np.where(lo == 15 - 2 * h, _BIG, (cost + e2[-1]) << 12)
            bound = np.where(okL & okR, np.minimum(bL, bR), -1).min(axis=1)
            full = np.nonzero(kk[:, -1] >= bound)[0]                                   # a left-out nibble may make the cut
            _STATS['full'] += len(full)
            if len(full):
                kk[full] = _top(_sq_err(_window(None)[:, idx[full] * 16], tb[full], lo_b[full], hi_b[full]), cost[full], 0, keep)
        sel = kk & 4095
        cost = kk >> 12
        par, ps = sel >> 4, sel & 15
        fp = par + rows * S
        idxp = idx.ravel()[fp]
        dl = DIFF[idxp, ps]
        o2 = o1.ravel()[fp]
        o1 = _sat(base.ravel()[fp] + dl)
        idx = NEXT[idxp, ps]
        par_h[j, :, :keep] = par
        nib_h[j, :, :keep] = ORDER[ps]
        S = keep
    b = np.zeros(m, dtype=np.int64)                                # the cheapest path is the first one
    r = np.arange(m)
    nibs = np.zeros((m, 64), dtype=np.int64)
    for j in range(63, 0, -1):
        nibs[:, j] = nib_h[j, r, b]
        b = par_h[j, r, b].astype(np.int64)
    return _pack(xb[:, 0], b, nibs), cost[:, 0]                    # path j=1 came from start index b


def _beam_blocks(X, K, K0, J0, chunk, half=HALF, native=True):
    if native and half == HALF:                       # the default search runs native when the library is there
        res = _beam_blocks_native(X, K, K0, J0)
        if res is not None:
            return res
    out = np.zeros((len(X), 36), dtype=np.uint8)
    sse = np.zeros(len(X), dtype=np.int64)
    for c0 in range(0, len(X), chunk):
        out[c0:c0 + chunk], sse[c0:c0 + chunk] = _beam_rows(X[c0:c0 + chunk], K, K0, J0, half)
    return out, sse


def encode_game_beam(pcm, K=16, K0=128, J0=8, chunk=CHUNK, model=False, half=HALF):
    """IMA blocks for tru.exe's decoder by beam search per block on the EXACT decoder (cap 8191, pmulhw rounding,
    4-lane saturating sums). State per path: last output o[j-1], o[j-2], last diff d[j-1], step index; the base of
    sample j is o[j-1] for j % 4 in (0, 1) and o[j-2] + d[j-1] for j % 4 in (2, 3) (see decode_game). All 89 start
    indices, the K0 cheapest paths (squared error so far) for samples 1..J0-1, then K. Every block is searched on
    its own, so chunk (blocks per numpy step) changes the speed, not the result; half (window, None = every nibble)
    does not change it either. model=True also returns decode_game of the blocks and the squared error per block
    the search computed (checked against decode_game by --selftest)."""
    out, sse = _beam_blocks(_pad_blocks(pcm), K, K0, J0, chunk, half)
    return (out, decode_game(out).astype(np.int64), sse) if model else out


def _blind_start(x):
    """start index of every block of the blind encoder: block 0 -> 0, block i -> the index after encoding block i-1
    from index 0 (the warm-up of wave_convert.ima_encode_fsb)"""
    nb = len(x)
    idx = np.zeros(nb, dtype=np.int32)
    if nb < 2:
        return idx
    pred = x[:-1, 0].copy()
    i2 = np.zeros(nb - 1, dtype=np.int32)
    for j in range(1, 64):
        pred, i2, _ = _enc_step(x[:-1, j], pred, i2)
    idx[1:] = i2
    return idx


def ima_encode_blind(pcm):
    """standard IMA encoder (wave_convert._enc_step, steps up to 32767, start index from the previous block) in game
    order: the nibble of sample j (1..63) goes to position j, position 0 stays 0"""
    x = _pad_blocks(pcm).astype(np.int32)
    fast = ima_blocks_native(x)
    if fast is not None:
        return fast
    start = _blind_start(x)
    pred, idx = x[:, 0].copy(), start.copy()
    nibs = np.zeros((len(x), 64), dtype=np.int64)
    for j in range(1, 64):
        pred, idx, nib = _enc_step(x[:, j], pred, idx)
        nibs[:, j] = nib
    return _pack(x[:, 0], start, nibs)


def encode_game(pcm, K=16, chunk=CHUNK, model=False):
    """default encoder: per block the better (squared error under decode_game) of encode_game_beam and the blind
    encode decoded by the game - never worse than the blind encode in any block"""
    X = _pad_blocks(pcm)
    bb, bs = _beam_blocks(X, K, 128, 8, chunk)
    ob = ima_encode_blind(pcm)
    od = decode_game(ob).astype(np.int64).reshape(-1, 64)
    os_ = ((X - od) ** 2).sum(axis=1)
    out = np.where((os_ < bs)[:, None], ob, bb)
    return (out, decode_game(out).astype(np.int64)) if model else out


def ima_encode(pcm, encoder=None, chunk=CHUNK):
    """1-D samples -> [nblocks, 36] uint8 IMA blocks with the named encoder (None = 'game')"""
    enc = encoder or 'game'
    if enc == 'game':
        return encode_game(pcm, chunk=chunk)
    if enc == 'blind':
        return ima_encode_blind(pcm)
    if enc == 'fsb':
        data, nb = ima_encode_fsb(np.asarray(pcm, dtype=np.int32))
        return np.frombuffer(data, dtype=np.uint8).reshape(nb, 36).copy()
    raise ValueError('encoder must be one of %s, not %r' % ('/'.join(ENCODERS), enc))


# ---- block ranges and processes --------------------------------------------------------------------------------------
def plane_jobs(pcm, encoder=None, job_blocks=JOB_BLOCKS, chunk=CHUNK, tag=None):
    """pcm [n, nch] -> work items (tag, channel, first block, lead, samples, encoder, chunk). A range after the first
    carries one lead block in front (the blind encoder's warm-up), dropped again by encode_job."""
    items = []
    for k in range(pcm.shape[1]):
        x = _pad_blocks(pcm[:, k]).reshape(-1)
        nb = len(x) // 64
        for b0 in range(0, nb, job_blocks):
            lead = 1 if b0 else 0
            part = x[(b0 - lead) * 64:min(nb, b0 + job_blocks) * 64].copy()
            items.append((tag, k, b0, lead, part, encoder, chunk))
    return items


def encode_job(item):
    """one work item -> (tag, channel, first block, blocks [nb, 36])"""
    tag, k, b0, lead, part, encoder, chunk = item
    return tag, k, b0, ima_encode(part, encoder, chunk)[lead:]


def join_planes(results, nch):
    """encode_job results of one file -> one [nb, 36] array per channel, ranges in block order"""
    parts = sorted(((k, b0), blocks) for tag, k, b0, blocks in results)
    return [np.concatenate([blocks for (kk, b0), blocks in parts if kk == k]) for k in range(nch)]


def cpu_jobs(jobs):
    """--jobs value -> process count (0 = all logical CPUs)"""
    n = int(jobs)
    return n if n > 0 else max(1, os.cpu_count() or 1)


def encode_planes(pcm, encoder=None, jobs=1, job_blocks=JOB_BLOCKS, chunk=CHUNK, pool=None, threads=1):
    """pcm [n, nch] -> [nch] arrays of IMA blocks; jobs > 1 (or a given ProcessPoolExecutor) spreads the ranges over
    processes; otherwise one channel at a time (only its ranges in memory), threads > 1 spreads them over threads.
    Same bytes for every jobs / threads / job_blocks / chunk."""
    if pool is not None or jobs > 1:
        items = plane_jobs(pcm, encoder, job_blocks, chunk)
        if pool is not None:
            return join_planes(list(pool.map(encode_job, items)), pcm.shape[1])
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            return join_planes(list(ex.map(encode_job, items)), pcm.shape[1])
    planes = []
    nb = -(-len(pcm) // 64)
    if threads > 1:                                   # ranges for every thread also in short channels
        job_blocks = max(chunk, min(job_blocks, -(-nb // (2 * threads))))
    for k in range(pcm.shape[1]):
        items = plane_jobs(pcm[:, k:k + 1], encoder, job_blocks, chunk)
        if threads > 1 and len(items) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=threads) as ex:
                planes += join_planes(list(ex.map(encode_job, items)), 1)
        else:
            planes += join_planes([encode_job(i) for i in items], 1)
    return planes


# ---- .mul container --------------------------------------------------------------------------------------------------
def nch_of(pd):
    return struct.unpack_from('<4I', pd, 0)[3]


def stub_samples(pd, nch):
    """samples per channel the audio blocks of a PC .mul hold"""
    n = 0
    for t, a, b, p in M.blocks(pd, '<'):
        if t == 0:
            n = max(n, a + (struct.unpack_from('<I', p, 0)[0] // (36 * nch)) * 64)
    return n


def fit_pcm(pcm, pd):
    """decoded Xbox streams [n, nch] -> exactly the samples the stub holds (cut, or padded with silence)"""
    nch = nch_of(pd)
    if pcm.shape[1] != nch:
        raise ValueError('channels: Xbox streams %d, PC header %d' % (pcm.shape[1], nch))
    n = stub_samples(pd, nch)
    if len(pcm) < n:
        pcm = np.vstack([pcm, np.zeros((n - len(pcm), nch), dtype=pcm.dtype)])
    return pcm[:n]


def pack_planes(pd, planes):
    """write the planes into every audio block of pd -> (bytes, audio blocks); every other byte stays (checked)"""
    nch = len(planes)
    out = bytearray(pd)
    o = HEADER_SIZE
    nsw = 0
    while o + 16 <= len(out):
        t, sz, a, b = struct.unpack_from('<4I', out, o)
        if t == 0:
            nbytes = struct.unpack_from('<I', out, o + 16)[0]
            if a % 64 or nbytes % (36 * nch) or 16 + nbytes > sz:
                raise ValueError('audio block at %x: start %d, %d bytes for %d channels' % (o, a, nbytes, nch))
            k0, nb = a // 64, nbytes // (36 * nch)
            out[o + 32:o + 32 + nbytes] = b''.join(e[k0:k0 + nb].tobytes() for e in planes)
            nsw += 1
        o += 16 + sz
    if o != len(out) or len(out) != len(pd):
        raise ValueError('the block chain does not end at the end of the file')
    for (t1, a1, b1, p1), (t2, a2, b2, p2) in zip(M.blocks(pd, '<'), M.blocks(bytes(out), '<')):
        same = (t1, a1, b1, len(p1)) == (t2, a2, b2, len(p2)) and (p1 == p2 if t1 else p1[:16] == p2[:16])
        if not same:
            raise ValueError('a byte outside the IMA data changed (block at sample %d)' % a1)
    return bytes(out), nsw


def swap_pcm(pcm, pd, encoder=None, jobs=1, pool=None, threads=1):
    """replace the IMA data of every audio block of pd (silent stub) with pcm [n, nch] -> (bytes, audio blocks)"""
    pcm = fit_pcm(pcm, pd)
    return pack_planes(pd, encode_planes(pcm, encoder, jobs, pool=pool, threads=threads))


def swap(xd, pd, encoder=None, jobs=1, pool=None, threads=1):
    """replace the IMA data of every audio block of pd (silent stub) with the decoded Xbox streams, one per channel"""
    rate, total, pcm = MA.xb_pcm(xd)
    o, nsw = swap_pcm(pcm, pd, encoder, jobs, pool, threads)
    return o, dict(rate=rate, xb_total=total, samples=stub_samples(pd, nch_of(pd)), nch=nch_of(pd), blocks=nsw,
                   encoder=encoder or 'game')


# ---- checks ----------------------------------------------------------------------------------------------------------
def plane_blocks(pd):
    """IMA blocks per channel of a PC .mul: [nch] arrays [nblocks, 36]"""
    nch = nch_of(pd)
    blocks = [(a, p) for t, a, b, p in M.blocks(pd, '<') if t == 0]
    total = max(a // 64 + struct.unpack_from('<I', p, 0)[0] // (36 * nch) for a, p in blocks)
    out = [np.zeros((total, 36), dtype=np.uint8) for _ in range(nch)]
    for a, p in blocks:
        c = struct.unpack_from('<I', p, 0)[0] // nch
        for k in range(nch):
            seg = np.frombuffer(p[16 + k * c:16 + (k + 1) * c], dtype=np.uint8).reshape(-1, 36)
            out[k][a // 64:a // 64 + len(seg)] = seg
    return out


def planar_pcm(pd, order='game'):
    """decoded channels of a PC .mul [n, nch]: order 'game' (decode_game) or 'fsb' (ima_decode_fsb)"""
    dec = [decode_game(p) if order == 'game' else ima_decode_fsb(p.tobytes()) for p in plane_blocks(pd)]
    return np.stack([np.asarray(d, dtype=np.int32) for d in dec], 1)


def snr_db(ref, dec):
    """SNR (dB, 2 decimals, inf when equal) of dec against ref over the samples both have"""
    n = min(len(ref), len(dec))
    if n == 0:
        return 0.0
    r = np.asarray(ref[:n], dtype=np.float64)
    noise = ((r - np.asarray(dec[:n], dtype=np.float64)) ** 2).sum()
    return round(float('inf') if noise == 0 else float(10 * np.log10(max((r ** 2).sum(), 1e-9) / noise)), 2)


def metrics(ref, dec):
    """SNR (dB), largest |difference| and its 99.9 % quantile of dec against ref"""
    n = min(len(ref), len(dec))
    if n == 0:
        return dict(snr_db=0.0, max_abs=0, p999_abs=0)
    r = np.asarray(ref[:n], dtype=np.float64)
    diff = np.abs(r - np.asarray(dec[:n], dtype=np.float64))
    return dict(snr_db=snr_db(ref, dec), max_abs=int(diff.max()), p999_abs=int(np.percentile(diff, 99.9)))


def check(pd, xd):
    """per channel: metrics of the game decoding and of the FSB-order decoding against the decoded Xbox stream"""
    rate, total, xp = MA.xb_pcm(xd)
    xp = fit_pcm(xp, pd)
    rows = []
    for k, blocks in enumerate(plane_blocks(pd)):
        rows.append(dict(channel=k, game=metrics(xp[:, k], decode_game(blocks)),
                         fsb=metrics(xp[:, k], ima_decode_fsb(blocks.tobytes()))))
    return rows


def basepairs(jobs):
    """base pairs work/music/*.mul.pc + .mul.xb: re-encode in place, correlation with the real PC audio per channel"""
    for f in sorted(glob.glob('work/music/*.mul.pc')):
        pd = open(f, 'rb').read()
        xd = open(f[:-3] + '.xb', 'rb').read()
        o, info = swap(xd, pd, jobs=jobs)
        q0, q1 = planar_pcm(pd), planar_pcm(o)
        m = min(len(q0), len(q1), 44100 * 20)
        cs = [round(float(np.corrcoef(q0[:m, k], q1[:m, k])[0, 1]), 3) for k in range(info['nch'])]
        print('%-40s nch %d  corr(ours, true PC) per channel %s' % (os.path.basename(f), info['nch'], cs), flush=True)


# ---- selftest (synthetic, no game data) ------------------------------------------------------------------------------
def _signals(n=64 * 40, seed=7):
    """synthetic channels: tone, loud noise, a saturating square, a loud high tone with noise (sibilant-like), silence"""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    return np.stack([
        (6000 * np.sin(2 * np.pi * 440 * t / 44100)).astype(np.int64),
        np.clip(rng.normal(0, 9000, n), -32768, 32767).astype(np.int64),
        np.where((t // 37) % 2, 32767, -32768).astype(np.int64),
        (20000 * np.sin(2 * np.pi * 7000 * t / 44100) + rng.normal(0, 3000, n)).clip(-32768, 32767).astype(np.int64),
        np.zeros(n, dtype=np.int64),
    ], 1)


def _random_blocks(nblk, seed):
    """[nblk, 64] blocks of six kinds: noise of every loudness, squares at the limits, steps, near-silence, tones, full
    range noise (for the native search against numpy)"""
    rng = np.random.default_rng(seed)
    t = np.arange(64)
    rows = []
    for b in range(nblk):
        kind = b % 6
        if kind == 0:
            x = rng.normal(0, 10 ** rng.uniform(0, 4.6), 64)
        elif kind == 1:
            x = np.where(rng.random(64) < 0.5, 32767, -32768)
        elif kind == 2:
            x = np.repeat(rng.integers(-32768, 32768, 4), 16)
        elif kind == 3:
            x = rng.integers(-3, 4, 64)
        elif kind == 4:
            x = rng.uniform(1000, 32767) * np.sin(2 * np.pi * rng.uniform(20, 20000) * t / 44100 + rng.uniform(0, 6.3))
        else:
            x = rng.integers(-32768, 32768, 64)
        rows.append(np.clip(np.asarray(x), -32768, 32767).astype(np.int64))
    return np.stack(rows)


def _stub(nch, blocks_per_audio, n_audio, rate=44100):
    """synthetic PC .mul: header, audio blocks with zero IMA data and a non-audio block after each"""
    head = bytearray(HEADER_SIZE)
    struct.pack_into('<4I', head, 0, rate, 0, blocks_per_audio * n_audio * 64, nch)
    body = bytearray()
    for i in range(n_audio):
        nbytes = blocks_per_audio * 36 * nch
        payload = struct.pack('<4I', nbytes, 0, 0, 0) + bytes(nbytes)
        body += struct.pack('<4I', 0, len(payload), i * blocks_per_audio * 64, 0) + payload
        side = bytes(range(32)) * 2
        body += struct.pack('<4I', 1, len(side), i, 0) + side
    return bytes(head + body)


class _Checks:
    def __init__(self):
        self.failed = []

    def ok(self, cond, text):
        print('%s %s' % ('ok  ' if cond else 'FAIL', text), flush=True)
        if not cond:
            self.failed.append(text)


def _selftest_decoder(c):
    blk = np.zeros((1, 36), dtype=np.uint8)
    blk[0, 2] = 88
    blk[0, 4] = 0x70                                  # nibble 1 = 7 at index 88
    c.ok(int(decode_game(blk)[1]) == (2048 * 15 * 4 * 8191) >> 16, 'decoder: step capped at 8191 (index 88, nibble 7)')
    blk2 = blk.copy()
    blk2[0, 4] = 0x77                                 # nibble 0 changed as well
    c.ok(np.array_equal(decode_game(blk), decode_game(blk2)), 'decoder: nibble 0 is ignored')
    blk3 = blk.copy()
    blk3[0, 5] = 0x01                                 # nibble 2 changed
    c.ok(not np.array_equal(decode_game(blk), decode_game(blk3)), 'decoder: nibble 2 changes the output (the check moves)')


def _selftest_encoders(c, sig):
    for k in range(sig.shape[1]):
        bb, bd, bs = encode_game_beam(sig[:, k], model=True)
        x = _pad_blocks(sig[:, k])
        c.ok(np.array_equal(bs, ((x - bd.reshape(-1, 64)) ** 2).sum(axis=1)), 'beam search cost = squared error under decode_game, channel %d' % k)
        full0 = _STATS['full']
        same = [np.array_equal(bb, encode_game_beam(sig[:, k], half=h)) for h in (None, (0, 0), (1, 2))]
        c.ok(all(same), 'beam window search = full search (half 3/1, 0/0, 1/2), channel %d' % k)
        if k == 3:
            c.ok(_STATS['full'] > full0, 'beam window: some blocks searched in full (%d), loud high tone' % (_STATS['full'] - full0))
        g, gd = encode_game(sig[:, k], model=True)
        c.ok(np.array_equal(gd, decode_game(g).astype(np.int64)), 'encode_game model = decode_game, channel %d' % k)
        e_game = ((x - decode_game(g).reshape(-1, 64)) ** 2).sum(axis=1)
        e_blind = ((x - decode_game(ima_encode_blind(sig[:, k])).reshape(-1, 64)) ** 2).sum(axis=1)
        c.ok(bool((e_game <= e_blind).all()), 'game encode never worse than blind in any block, channel %d' % k)
    loud = sig[:, 3]
    snr_game = metrics(loud, decode_game(encode_game(loud)))['snr_db']
    snr_blind = metrics(loud, decode_game(ima_encode_blind(loud)))['snr_db']
    c.ok(snr_game > snr_blind, 'loud high tone: game %.2f dB > blind %.2f dB under the game decoder' % (snr_game, snr_blind))
    fsb = ima_encode(loud, 'fsb')
    snr_fsb, snr_fsb_game = metrics(loud, ima_decode_fsb(fsb.tobytes()))['snr_db'], metrics(loud, decode_game(fsb))['snr_db']
    c.ok(snr_fsb > snr_fsb_game, 'fsb encoder: %.2f dB under the FSB decoder, %.2f dB under the game decoder' % (snr_fsb, snr_fsb_game))


def _selftest_ranges(c, sig):
    from concurrent.futures import ProcessPoolExecutor
    whole = [encode_game(sig[:, k], chunk=2048) for k in range(sig.shape[1])]
    for jb, ch in ((40, 64), (7, 64), (5, 3), (1, 1)):
        planes = encode_planes(sig, job_blocks=jb, chunk=ch)
        c.ok(all(np.array_equal(a, b) for a, b in zip(whole, planes)), 'same bytes: ranges of %d blocks, chunk %d' % (jb, ch))
    with ProcessPoolExecutor(max_workers=3) as ex:
        planes = encode_planes(sig, job_blocks=6, pool=ex)
    c.ok(all(np.array_equal(a, b) for a, b in zip(whole, planes)), 'same bytes: 3 processes, ranges of 6 blocks')
    planes = encode_planes(sig, chunk=4, threads=3)
    c.ok(all(np.array_equal(a, b) for a, b in zip(whole, planes)), 'same bytes: 3 threads, chunk 4')
    c.ok(np.array_equal(ima_encode_blind(sig[:, 1]), encode_planes(sig[:, 1:2], 'blind', job_blocks=4)[0]),
         'blind encoder: same bytes in ranges of 4 blocks')
    return whole


def _selftest_container(c, sig, whole):
    pd = _stub(nch=5, blocks_per_audio=8, n_audio=5)
    o, nsw = swap_pcm(sig, pd)
    c.ok(len(o) == len(pd) and nsw == 5, 'swap: same size, 5 audio blocks written')
    back = planar_pcm(o)
    c.ok(all(np.array_equal(back[:, k], decode_game(whole[k])[:len(back)]) for k in range(5)), 'swap: plane k = channel k')
    c.ok(not planar_pcm(pd).any() and back[:, 0].any(), 'swap: the stub is silent before, the audio is there after')
    bad = bytearray(pd)
    struct.pack_into('<I', bad, 12, 4)
    try:
        swap_pcm(sig, bytes(bad))
        refused = False
    except ValueError:
        refused = True
    c.ok(refused, 'swap refuses a stub whose channel count differs from the Xbox streams')


def _selftest_native(c, sig):
    """the native search (if the library loads) against numpy; the fallback rules always"""
    saved = {k: os.environ.get(k) for k in ('MUL_NATIVE', 'MUL_NATIVE_LIB')}
    try:
        os.environ['MUL_NATIVE'] = '0'
        fn, info = _load_native()
        c.ok(fn is None and info['reason'] == 'MUL_NATIVE=0', 'native: MUL_NATIVE=0 -> numpy')
        os.environ.pop('MUL_NATIVE')
        os.environ['MUL_NATIVE_LIB'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'no_such_mul_beam.lib')
        fn, info = _load_native()
        c.ok(fn is None and info['reason'].startswith('no library'), 'native: missing library -> numpy')
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print(native_line(), flush=True)
    if native_beam() is None:
        print('skip native = numpy checks (%s): the numpy search runs every check' % native_info()['reason'], flush=True)
        return
    for k in range(sig.shape[1]):
        X = _pad_blocks(sig[:, k])
        a, b = _beam_blocks(X, 16, 128, 8, CHUNK), _beam_blocks(X, 16, 128, 8, CHUNK, native=False)
        c.ok(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]), 'native = numpy (blocks, cost), channel %d' % k)
    X = _random_blocks(600, 11)
    for K, K0, J0 in ((16, 128, 8), (8, 32, 4), (1, 1, 1), (4, 256, 63)):
        a, b = _beam_blocks(X, K, K0, J0, CHUNK), _beam_blocks(X, K, K0, J0, CHUNK, half=None)
        c.ok(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]),
             'native = numpy full search, 600 random blocks, K %d K0 %d J0 %d' % (K, K0, J0))


def selftest():
    c = _Checks()
    sig = _signals()
    _selftest_native(c, sig)
    _selftest_decoder(c)
    _selftest_encoders(c, sig)
    whole = _selftest_ranges(c, sig)
    _selftest_container(c, sig, whole)
    print('selftest: %d failed' % len(c.failed))
    return 1 if c.failed else 0


# ---- command line ----------------------------------------------------------------------------------------------------
def _opt(args, name, default=None):
    if name not in args:
        return default
    k = args.index(name)
    value = args[k + 1]
    del args[k:k + 2]
    return value


def _print_check(rows):
    for r in rows:
        g, f = r['game'], r['fsb']
        print('channel %d  game decoder: SNR %6.2f dB max %5d p99.9 %5d | FSB order: SNR %6.2f dB max %5d p99.9 %5d'
              % (r['channel'], g['snr_db'], g['max_abs'], g['p999_abs'], f['snr_db'], f['max_abs'], f['p999_abs']))


def main(argv):
    args = list(argv)
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if args else 2
    if args[0] == '--selftest':
        return selftest()
    jobs = cpu_jobs(_opt(args, '--jobs', '1'))
    threads = cpu_jobs(_opt(args, '--threads', '1'))
    encoder = _opt(args, '--encoder')
    cmd = args[0]
    if cmd == 'swap' and len(args) == 4:
        xd = open(args[1], 'rb').read()
        pd = open(args[2], 'rb').read()
        t0 = time.perf_counter()
        print(native_line(), flush=True)
        o, info = swap(xd, pd, encoder, jobs, threads=threads)
        open(args[3], 'wb').write(o)
        print(info, 'processes %d, threads %d, %.1f s' % (jobs, threads, time.perf_counter() - t0))
        _print_check(check(o, xd))
        return 0
    if cmd == 'check' and len(args) == 3:
        _print_check(check(open(args[1], 'rb').read(), open(args[2], 'rb').read()))
        return 0
    if cmd == 'basepairs':
        basepairs(jobs)
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
