#!/usr/bin/env python3
"""test_mul_beam.py - the native beam search (tools/native/mul_beam.c) gives the bytes of the numpy search.

usage:  python -I tools/native/test_mul_beam.py [--seconds S] [--blocks N] [--npy DIR] [--lib PATH]

  synthetic   the five selftest signals (tone, loud noise, saturating square, loud high tone + noise, silence), S
              seconds (default 3), through encode_planes('game') - the path the installer takes - native and numpy
  random      N random blocks (default 3000, six kinds) for five beam sizes K / K0 / J0, native against the numpy
              full search (half=None, the reference of the window search) and the numpy window search
  threads     encode_planes with 4 threads native = 1 thread numpy (the library has no global state)
  ima         the plain IMA encoder on N random blocks: blind .mul encode, and Wave sounds of 0 to 700 samples in one pass
  decode      decode_game and the Wave decoder on N * 4 blocks of random bytes (every step index byte 0 to 255)
  real        optional: every DIR/*.npy ([samples] or [samples, channels] int PCM, e.g. decoded Xbox streams; game
              data stays local, never in the repository)
Without a loadable library (none next to mul_audio_nch.py, no --lib / MUL_NATIVE_LIB, MUL_NATIVE=0) every case is
reported as SKIPPED and the exit code is 0. Exit 1 when any case differs. Build the library first:
python tools/native/build_mul_beam.py
"""
import argparse
import glob
import hashlib
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def md5(arrays):
    h = hashlib.md5()
    for a in arrays:
        h.update(a.tobytes())
    return h.hexdigest()


class Result:
    def __init__(self):
        self.passed = self.failed = 0

    def check(self, same, text, digest=''):
        print('%s %s%s' % ('ok  ' if same else 'FAIL', text, '  md5 ' + digest if digest else ''), flush=True)
        if same:
            self.passed += 1
        else:
            self.failed += 1


def planes(M, pcm, native):
    """encode_planes('game') with the native search on or off"""
    M.use_native(native)
    t0 = time.perf_counter()
    out = M.encode_planes(pcm, 'game')
    return out, time.perf_counter() - t0


def case_synthetic(M, r, seconds):
    np = M.np
    sig = M._signals(n=int(44100 * seconds) // 64 * 64)
    a, ta = planes(M, sig, True)
    b, tb = planes(M, sig, False)
    same = all(np.array_equal(x, y) for x, y in zip(a, b))
    r.check(same, 'synthetic %.1f s x %d channels: native %.2f s, numpy %.2f s' % (seconds, sig.shape[1], ta, tb), md5(a))


def case_random(M, r, nblk):
    X = M._random_blocks(nblk, 20261220)
    np = M.np
    for K, K0, J0 in ((16, 128, 8), (8, 32, 4), (32, 200, 12), (1, 1, 1), (4, 256, 63)):
        M.use_native(True)
        a = M._beam_blocks(X, K, K0, J0, M.CHUNK)
        full = M._beam_blocks(X, K, K0, J0, M.CHUNK, half=None)
        win = M._beam_blocks(X, K, K0, J0, M.CHUNK, native=False)
        same = all(np.array_equal(p[i], q[i]) for p, q in ((a, full), (a, win)) for i in (0, 1))
        r.check(same, 'random %d blocks K %d K0 %d J0 %d: native = numpy full = numpy window (blocks, cost)' % (
            nblk, K, K0, J0), md5(a))


def case_threads(M, r):
    np = M.np
    sig = M._signals(n=64 * 2000, seed=3)
    M.use_native(True)
    a = M.encode_planes(sig, 'game', job_blocks=256, threads=4)
    b, _ = planes(M, sig, False)
    r.check(all(np.array_equal(x, y) for x, y in zip(a, b)), 'encode_planes: native 4 threads = numpy 1 thread', md5(a))


def both(M, call):
    """(native result, numpy result, native seconds, numpy seconds) of call()"""
    out = []
    for native in (True, False):
        M.use_native(native)
        t0 = time.perf_counter()
        out.append((call(), time.perf_counter() - t0))
    M.use_native(True)
    return out[0][0], out[1][0], out[0][1], out[1][1]


def case_ima(M, r, nblk):
    np = M.np
    import wave_convert as W
    pcm = M._random_blocks(nblk, 20261222).reshape(-1)
    a, b, ta, tb = both(M, lambda: M.ima_encode_blind(pcm))
    r.check(np.array_equal(a, b), 'ima: blind .mul encode of %d blocks: native %.4f s, numpy %.4f s' % (nblk, ta, tb), md5([a]))
    rng = np.random.default_rng(5)
    cuts = np.cumsum(rng.integers(0, 700, len(pcm) // 350))
    sounds = [np.zeros(0, dtype=np.int16)] + np.split(pcm.astype(np.int16), cuts[cuts < len(pcm)])
    a, b, ta, tb = both(M, lambda: W.ima_encode_fsb_many(sounds))
    r.check(a == b, 'ima: %d Wave sounds in one pass: native %.4f s, numpy %.4f s' % (len(sounds), ta, tb))
    r.check(a == [W.ima_encode_fsb(s)[0] for s in sounds], 'ima: the same sounds one by one (numpy)')


def case_decode(M, r, nblk):
    np = M.np
    blocks = np.random.default_rng(6).integers(0, 256, (nblk, 36), dtype=np.uint8)
    a, b, ta, tb = both(M, lambda: M.decode_game(blocks))
    r.check(a.dtype == b.dtype and np.array_equal(a, b), 'decode: %d random blocks as the game: native %.4f s, numpy %.4f s' % (
        nblk, ta, tb), md5([a]))
    import audio_parse as A
    raw = blocks.tobytes()
    a, b, ta, tb = both(M, lambda: A.ima_decode_fsb(raw))
    r.check(a.dtype == b.dtype and np.array_equal(a, b), 'decode: %d random blocks as Wave: native %.4f s, numpy %.4f s' % (
        nblk, ta, tb), md5([a]))


def case_real(M, r, folder):
    np = M.np
    files = sorted(glob.glob(os.path.join(folder, '*.npy')))
    if not files:
        print('SKIPPED real: no .npy in %s' % folder, flush=True)
    for path in files:
        pcm = np.load(path).astype(np.int64)
        pcm = pcm[:, None] if pcm.ndim == 1 else pcm
        a, ta = planes(M, pcm, True)
        b, tb = planes(M, pcm, False)
        same = all(np.array_equal(x, y) for x, y in zip(a, b))
        r.check(same, 'real %s (%d channels, %.1f s): native %.2f s, numpy %.2f s' % (
            os.path.basename(path), pcm.shape[1], len(pcm) / 44100, ta, tb), md5(a))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--seconds', type=float, default=3.0)
    ap.add_argument('--blocks', type=int, default=3000)
    ap.add_argument('--npy', help='folder with real PCM as .npy (local only)')
    ap.add_argument('--lib', help='the library to test (default: MUL_NATIVE_LIB, else next to mul_audio_nch.py)')
    a = ap.parse_args(argv)
    if a.lib:
        os.environ['MUL_NATIVE_LIB'] = os.path.abspath(a.lib)
    for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ.setdefault(k, '1')
    import mul_audio_nch as M
    print(M.native_line(), flush=True)
    if M.native_beam() is None:
        print('SKIPPED: no native library (%s); the numpy search is the only one here' % M.native_info()['reason'])
        return 0
    r = Result()
    case_synthetic(M, r, a.seconds)
    case_random(M, r, a.blocks)
    case_threads(M, r)
    M.use_native(True)
    if M.has_loops():
        case_ima(M, r, a.blocks)
        case_decode(M, r, a.blocks * 4)
    else:
        print('SKIPPED ima, decode: this library is older than the two loops')
    if a.npy:
        case_real(M, r, a.npy)
    print('test_mul_beam: %d passed, %d failed' % (r.passed, r.failed))
    return 1 if r.failed else 0


if __name__ == '__main__':
    sys.exit(main())
