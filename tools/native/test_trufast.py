#!/usr/bin/env python3
"""test_trufast.py - the native library (tools/native/trufast.c) gives the bytes of the Python / numpy code.

usage:  python -I tools/native/test_trufast.py [--blocks N] [--npy DIR]

  search      N random audio blocks (default 3000, six kinds) and five signals: native, with and without AVX2, = the full
              numpy search (half=None, no window) = the numpy search the installer uses without the library
  planes      encode_planes with 4 threads native = 1 thread numpy
  sounds      Wave sounds of 0 to 700 samples in one pass and one by one, random blocks decoded both ways
  red, dxn    nine kinds of red blocks and random DXN blocks (both BC4 modes, equal and extreme ends): dxn_to_dxt5
  textures    synthetic Xbox sections of five formats (mips, packed tail, odd sizes, cubemap) through convert()
              of scripts/tex_convert.py, the copy the installer uses (tools/tex_convert.py has no native code)
  threads     8 texture chunks in 4 threads
  real        optional: every DIR/*.npy ([samples] or [samples, channels] int PCM); game data stays local
  fallback    TRU_NO_NATIVE=1, no library, a file that is no library: trufast.lib is None and the bytes are the same
No game data: every input is made here. Without a library only the fallback runs. Exit 1 when any case differs.
"""
import argparse
import glob
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(k, '1')
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

import numpy as np
import audio_parse as AP
import mul_audio_nch as MN
import trufast as TF
import wave_convert as WC

RESULTS = []


def check(same, text):
    RESULTS.append(bool(same))
    print('%-4s %s' % ('ok' if same else 'FAIL', text), flush=True)


def installer_tex_convert():
    """scripts/tex_convert.py by its path: tools/ has a copy of the same name without native code"""
    path = os.path.join(TOOLS, '..', 'scripts', 'tex_convert.py')
    spec = importlib.util.spec_from_file_location('installer_tex_convert', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.TF is TF, 'scripts/tex_convert.py does not use trufast'
    return mod


def numpy_only(call, *args):
    """the same call without the library"""
    keep, TF.lib = TF.lib, None
    try:
        return call(*args)
    finally:
        TF.lib = keep


# ---- audio -----------------------------------------------------------------------------------------------------------
def signals(n):
    rng = np.random.default_rng(7)
    t = np.arange(n * 64)
    return {'tone': 9000 * np.sin(t / 5), 'loud noise': rng.normal(0, 20000, len(t)), 'square': np.where(t // 40 % 2, 32767, -32768),
            'high tone': 30000 * np.sin(t * 2.6) + rng.normal(0, 3000, len(t)), 'silence': 0 * t}


def random_blocks(n):
    """n blocks of six kinds, int32 [n, 64]"""
    rng = np.random.default_rng(20261220)
    m = max(1, n // 6)
    walk = np.cumsum(rng.normal(0, 900, (m, 64)), 1)
    kinds = [rng.integers(-32768, 32768, (m, 64)), rng.normal(0, 300, (m, 64)), walk, rng.choice([-32768, 32767], (m, 64)),
             np.repeat(rng.integers(-32768, 32768, (m, 1)), 64, 1), rng.integers(-3, 4, (m, 64))]
    return np.clip(np.round(np.concatenate(kinds)), -32768, 32767).astype(np.int32)


def full_search(pcm):
    """encode_game without the window: per block the better of the search over every nibble and the plain encoder"""
    blocks = MN._pad_blocks(pcm)
    best, error = MN._beam_blocks(blocks, 16, 128, 8, MN.CHUNK, None)
    plain = MN.ima_encode_blind(pcm)
    plain_error = ((blocks - MN.decode_game(plain).astype(np.int64).reshape(-1, 64)) ** 2).sum(axis=1)
    return np.where((plain_error < error)[:, None], plain, best)


def case_search(nblk):
    inputs = {'random blocks': random_blocks(nblk).reshape(-1)}
    inputs.update({k: np.clip(np.round(v), -32768, 32767).astype(np.int32) for k, v in signals(200).items()})
    avx2 = TF.lib.tf_avx2(-1)
    for name, pcm in inputs.items():
        full = numpy_only(full_search, pcm)
        window = numpy_only(MN.encode_game, pcm)
        for on in ((0, 1) if avx2 else (0,)):
            TF.lib.tf_avx2(on)
            got = MN.encode_game(pcm)
            check(np.array_equal(got, full) and np.array_equal(got, window),
                  'search %s: native (AVX2 %s) = numpy full = numpy window' % (name, 'on' if on else 'off'))


def case_planes():
    pcm = np.stack([np.clip(np.round(v), -32768, 32767) for v in signals(1200).values()], 1).astype(np.int64)
    native = MN.encode_planes(pcm, 'game', threads=4)
    plain = numpy_only(MN.encode_planes, pcm, 'game')
    check(all(np.array_equal(a, b) for a, b in zip(native, plain)), 'planes: native 4 threads = numpy 1 thread')


def case_sounds(nblk):
    rng = np.random.default_rng(5)
    pcm = random_blocks(nblk).reshape(-1).astype(np.int16)
    cuts = np.cumsum(rng.integers(0, 700, len(pcm) // 350))
    sounds = [np.zeros(0, dtype=np.int16)] + np.split(pcm, cuts[cuts < len(pcm)])
    native = WC.ima_encode_fsb_many(sounds)
    check(native == numpy_only(WC.ima_encode_fsb_many, sounds), 'sounds: %d in one pass' % len(sounds))
    check(native == [WC.ima_encode_fsb(s)[0] for s in sounds], 'sounds: the same one by one')
    raw = rng.integers(0, 256, nblk * 4 * 36, dtype=np.uint8).tobytes()
    for name, call in (('as the game', MN.decode_game), ('as a Wave', AP.ima_decode_fsb)):
        a, b = call(raw), numpy_only(call, raw)
        check(a.dtype == b.dtype and np.array_equal(a, b), 'decode: %d random blocks %s' % (nblk * 4, name))


def case_real(folder):
    for path in sorted(glob.glob(os.path.join(folder, '*.npy'))):
        pcm = np.load(path).astype(np.int64)
        pcm = pcm[:, None] if pcm.ndim == 1 else pcm
        a, b = MN.encode_planes(pcm, 'game', threads=4), numpy_only(MN.encode_planes, pcm, 'game')
        check(all(np.array_equal(x, y) for x, y in zip(a, b)), 'real %s, %d channels' % (os.path.basename(path), pcm.shape[1]))


# ---- textures --------------------------------------------------------------------------------------------------------
def dxn_blocks(n, seed=20261222):
    """random DXN blocks uint8 [n, 16]: uniform bytes, equal ends, ends in 6-value order, ends 0 / 255"""
    rng = np.random.default_rng(seed)
    blk = rng.integers(0, 256, (n, 16)).astype(np.uint8)
    q = n // 4
    blk[:q, 1] = blk[:q, 0]
    ends = np.sort(blk[q:2 * q, :2], axis=1)
    blk[q:2 * q, :2] = ends
    blk[2 * q:2 * q + 50, :2] = (255, 0)
    blk[2 * q + 50:2 * q + 100, :2] = (0, 255)
    return blk


def flat_red_blocks():
    """DXN blocks whose red channel is flat, nearly flat or a hard edge: both ends and the index bits by hand"""
    ends = np.array([(a, b) for a in range(0, 256, 5) for b in (a, min(a + 1, 255), max(a - 1, 0), 0, 255)], dtype=np.uint8)
    blk = np.zeros((len(ends) * 3, 16), dtype=np.uint8)
    blk[:, :2] = np.tile(ends, (3, 1))
    blk[len(ends):2 * len(ends), 2:8] = 0x49
    blk[2 * len(ends):, 2:8] = (0x88, 0xC6, 0xFA, 0x88, 0xC6, 0xFA)
    return blk


def xbox_section(TC, fmt, w, h, mips, flags, seed):
    """a synthetic tiled Xbox texture section of the right size"""
    _, bdim, bpb = TC.XFMT[fmt & 63]
    total = TC.layout(w, h, mips + 1, bdim, bpb, 6 if flags & 0x8000 else 1)[1]
    data = np.random.default_rng(seed).integers(0, 256, total * bpb).astype(np.uint8).tobytes()
    return TC.XHDR.pack(b'X360', fmt, 0, 0, w, h, 32 if bdim == 1 else 0, mips, flags) + data


def case_textures(TC, nblk):
    for name, blk in (('random', dxn_blocks(nblk)), ('flat and hard edges', flat_red_blocks()), ('strided view', dxn_blocks(4000)[::2])):
        check(np.array_equal(TC.dxn_to_dxt5(blk), numpy_only(TC.dxn_to_dxt5, blk)), 'dxn %s, %d blocks' % (name, len(blk)))
    check(TC.dxn_to_dxt5(np.zeros((0, 16), np.uint8)).shape == (0, 16), 'dxn empty input')
    for fmt, name in ((0x1A200152, 'DXT1'), (0x1A200153, 'DXT3'), (0x1A200154, 'DXT5'), (0x1A200171, 'DXN'), (0x18280186, 'ARGB')):
        same = []
        for w, h, mips, flags in ((256, 128, 8, 3), (512, 512, 9, 3), (100, 36, 3, 3), (64, 64, 6, 0x8003), (1024, 64, 0, 3), (20, 12, 0, 0)):
            sec = xbox_section(TC, fmt, w, h, mips, flags, w * 7 + h)
            same.append(TC.convert(sec) == numpy_only(TC.convert, sec))
        check(all(same), 'texture %s, %d shapes with mips and a cubemap' % (name, len(same)))
    chunks = [dxn_blocks(2000 + k, k) for k in range(8)]
    with ThreadPoolExecutor(4) as pool:
        native = list(pool.map(TC.dxn_to_dxt5, chunks))
    check(all(np.array_equal(a, numpy_only(TC.dxn_to_dxt5, c)) for a, c in zip(native, chunks)), 'threads: 8 texture chunks in 4 threads')


# ---- without the library ---------------------------------------------------------------------------------------------
CHILD = """
import sys
sys.path.insert(0, sys.argv[1])
import numpy as np
import mul_audio_nch as MN, trufast as TF
pcm = np.clip(np.round(9000 * np.sin(np.arange(64 * 40) / 5)), -32768, 32767).astype(np.int32)
print('none' if TF.lib is None else 'loaded', MN.encode_game(pcm).tobytes().hex())
"""


def case_fallback():
    pcm = np.clip(np.round(9000 * np.sin(np.arange(64 * 40) / 5)), -32768, 32767).astype(np.int32)
    want = numpy_only(MN.encode_game, pcm).tobytes().hex()
    with tempfile.TemporaryDirectory() as tmp:
        script = os.path.join(tmp, 'child.py')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(CHILD)
        for case in ('TRU_NO_NATIVE=1', 'no library', 'a file that is no library'):
            folder, env = TOOLS, dict(os.environ)
            env.pop('TRU_NO_NATIVE', None)
            if case == 'TRU_NO_NATIVE=1':
                env['TRU_NO_NATIVE'] = '1'
            else:
                folder = os.path.join(tmp, case.replace(' ', '_'))
                os.makedirs(os.path.join(folder, 'native'))
                for path in glob.glob(os.path.join(TOOLS, '*.py')):
                    shutil.copy(path, folder)
                if case != 'no library':
                    with open(os.path.join(folder, 'native', TF.NAME), 'wb') as f:
                        f.write(b'this is no library')
            r = subprocess.run([sys.executable, '-I', script, folder], env=env, capture_output=True, text=True, timeout=120)
            check(r.stdout.split() == ['none', want], 'fallback, %s: numpy, the same bytes%s' % (
                case, '' if r.returncode == 0 else ' (%s)' % r.stderr.strip()[-200:]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--blocks', type=int, default=3000)
    ap.add_argument('--npy', help='folder with real PCM as .npy (local only)')
    a = ap.parse_args()
    if TF.lib is None:
        print('SKIPPED native cases: %s is not there or does not load' % TF.NAME)
    else:
        case_search(a.blocks)
        case_planes()
        case_sounds(a.blocks)
        case_textures(installer_tex_convert(), a.blocks * 4)
        if a.npy:
            case_real(a.npy)
    case_fallback()
    failed = RESULTS.count(False)
    print('test_trufast: %d passed, %d failed' % (len(RESULTS) - failed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
