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
Speed: every block is searched on its own and the blind encoder looks only one block back, so each channel is cut
into ranges of JOB_BLOCKS blocks (each with one lead block in front) and encoded by --jobs processes. The bytes do
not depend on --jobs, on the range size or on the beam chunk (--selftest checks all three).

Usage (from the repository root; ffmpeg with the XMA decoder as in tools/audio_parse.py):
  python -I tools/mul_audio_nch.py swap XBOX.mul PC_IN.mul PC_OUT.mul [--jobs N] [--encoder game|blind|fsb]
  python -I tools/mul_audio_nch.py check PC.mul XBOX.mul
        per channel: the PC .mul decoded as the game does (and in FSB order, for comparison) against the decoded Xbox
        stream: SNR, largest |difference|, 99.9 % quantile
  python -I tools/mul_audio_nch.py basepairs [--jobs N]
        base pairs work/music/*.mul.pc / *.mul.xb: re-encode, correlation with the real PC audio per channel
  python -I tools/mul_audio_nch.py --selftest
        synthetic signals and a synthetic .mul, no game data, no ffmpeg; exit 1 on a failed check
--jobs N: processes (default 1; 0 = all logical CPUs).
Library: swap(xd, pd, encoder=None, jobs=1) -> (bytes, info); encode_planes(pcm, encoder, jobs) -> [blocks per channel];
decode_game(blocks) -> samples; plane_blocks(pd) -> [blocks per channel].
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
CHUNK = 64               # blocks per numpy step of the beam search (rows are independent; small arrays stay in cache)
HEADER_SIZE = 0x800      # the audio / cinematic blocks start here

# ---- tru.exe's .mul IMA decoder (0x5957a0) --------------------------------------------------------------------------
STEP_GAME = np.minimum(np.array(IMA_STEP, dtype=np.int64), 8191)   # capped at start-up (cmp 0x1fff / jle), then x4
IDX16 = np.array(IMA_IDX * 2, dtype=np.int64)
_A16 = np.arange(16, dtype=np.int64)
MULT16 = np.where(_A16 & 8, -2048 * (2 * (_A16 & 7) + 1), 2048 * (2 * (_A16 & 7) + 1))   # table 0xcd3fd0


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


def _beam_rows(xb, K, K0, J0):
    """beam search for the blocks xb [m, 64] -> (blocks [m, 36], decoded [m, 64], squared error [m])"""
    m = len(xb)
    rows = np.arange(m)[:, None]
    idx = np.tile(np.arange(89, dtype=np.int64), (m, 1))
    o1 = np.repeat(xb[:, :1], 89, axis=1)
    o2 = o1.copy()
    dl = np.zeros_like(o1)
    cost = np.zeros((m, 89))
    start = idx.copy()
    hist = np.zeros((m, 89, 64), dtype=np.uint8)
    outs = np.zeros((m, 89, 64), dtype=np.int16)
    outs[:, :, 0] = xb[:, :1]
    for j in range(1, 64):
        S = idx.shape[1]
        d = (MULT16[None, None, :] * (4 * STEP_GAME[idx])[:, :, None]) >> 16                 # [m, S, 16]
        base = o1 if j % 4 in (0, 1) else o2 + dl
        p1 = _sat(base[:, :, None] + d)
        c1 = (cost[:, :, None] + ((xb[:, j][:, None, None] - p1).astype(np.float64)) ** 2).reshape(m, S * 16)
        keep = min(K0 if j < J0 else K, S * 16)
        sel = np.argpartition(c1, keep - 1, axis=1)[:, :keep]
        par, nsel = sel // 16, sel % 16
        o2 = o1[rows, par]
        dl = d.reshape(m, S * 16)[rows, sel]
        o1 = p1.reshape(m, S * 16)[rows, sel]
        idx = np.clip(idx[rows, par] + IDX16[nsel], 0, 88)
        cost = c1[rows, sel]
        start = start[rows, par]
        hist = hist[rows, par]
        hist[:, :, j] = nsel
        outs = outs[rows, par]
        outs[:, :, j] = o1
    best = np.argmin(cost, axis=1)
    r = np.arange(m)
    return _pack(xb[:, 0], start[r, best], hist[r, best].astype(np.int64)), outs[r, best], cost[r, best]


def encode_game_beam(pcm, K=16, K0=128, J0=8, chunk=CHUNK, model=False):
    """IMA blocks for tru.exe's decoder by beam search per block on the EXACT decoder (cap 8191, pmulhw rounding,
    4-lane saturating sums). State per path: last output o[j-1], o[j-2], last diff d[j-1], step index; the base of
    sample j is o[j-1] for j % 4 in (0, 1) and o[j-2] + d[j-1] for j % 4 in (2, 3) (see decode_game). All 89 start
    indices, the K0 cheapest paths (squared error so far) for samples 1..J0-1, then K. Every block is searched on
    its own, so chunk (blocks per numpy step) changes the speed, not the result. model=True also returns the
    encoder's own decoded samples (equal to decode_game of the blocks) and the squared error per block."""
    X = _pad_blocks(pcm)
    nb = len(X)
    out = np.zeros((nb, 36), dtype=np.uint8)
    dec = np.zeros((nb, 64), dtype=np.int64)
    sse = np.zeros(nb)
    for c0 in range(0, nb, chunk):
        out[c0:c0 + chunk], dec[c0:c0 + chunk], sse[c0:c0 + chunk] = _beam_rows(X[c0:c0 + chunk], K, K0, J0)
    return (out, dec.reshape(-1), sse) if model else out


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
    bb, bd, bs = encode_game_beam(pcm, K=K, chunk=chunk, model=True)
    ob = ima_encode_blind(pcm)
    od = decode_game(ob).astype(np.int64).reshape(-1, 64)
    os_ = ((X - od).astype(np.float64) ** 2).sum(axis=1)
    use = os_ < bs
    out = np.where(use[:, None], ob, bb)
    dec = np.where(use[:, None], od, bd.reshape(-1, 64))
    return (out, dec.reshape(-1)) if model else out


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


def encode_planes(pcm, encoder=None, jobs=1, job_blocks=JOB_BLOCKS, chunk=CHUNK, pool=None):
    """pcm [n, nch] -> [nch] arrays of IMA blocks; jobs > 1 (or a given ProcessPoolExecutor) spreads the ranges over
    processes. Same bytes for every jobs / job_blocks / chunk."""
    items = plane_jobs(pcm, encoder, job_blocks, chunk)
    if pool is not None:
        return join_planes(list(pool.map(encode_job, items)), pcm.shape[1])
    if jobs <= 1:
        return join_planes([encode_job(i) for i in items], pcm.shape[1])
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        return join_planes(list(ex.map(encode_job, items)), pcm.shape[1])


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


def swap_pcm(pcm, pd, encoder=None, jobs=1, pool=None):
    """replace the IMA data of every audio block of pd (silent stub) with pcm [n, nch] -> (bytes, audio blocks)"""
    pcm = fit_pcm(pcm, pd)
    return pack_planes(pd, encode_planes(pcm, encoder, jobs, pool=pool))


def swap(xd, pd, encoder=None, jobs=1, pool=None):
    """replace the IMA data of every audio block of pd (silent stub) with the decoded Xbox streams, one per channel"""
    rate, total, pcm = MA.xb_pcm(xd)
    o, nsw = swap_pcm(pcm, pd, encoder, jobs, pool)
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


def metrics(ref, dec):
    """SNR (dB), largest |difference| and its 99.9 % quantile of dec against ref"""
    n = min(len(ref), len(dec))
    if n == 0:
        return dict(snr_db=0.0, max_abs=0, p999_abs=0)
    r = np.asarray(ref[:n], dtype=np.float64)
    diff = np.abs(r - np.asarray(dec[:n], dtype=np.float64))
    noise = (diff ** 2).sum()
    snr = float('inf') if noise == 0 else float(10 * np.log10(max((r ** 2).sum(), 1e-9) / noise))
    return dict(snr_db=round(snr, 2), max_abs=int(diff.max()), p999_abs=int(np.percentile(diff, 99.9)))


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
        c.ok(np.array_equal(bd, decode_game(bb).astype(np.int64)), 'beam search model = decode_game, channel %d' % k)
        g, gd = encode_game(sig[:, k], model=True)
        c.ok(np.array_equal(gd, decode_game(g).astype(np.int64)), 'encode_game model = decode_game, channel %d' % k)
        x = _pad_blocks(sig[:, k])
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


def selftest():
    c = _Checks()
    sig = _signals()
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
    encoder = _opt(args, '--encoder')
    cmd = args[0]
    if cmd == 'swap' and len(args) == 4:
        xd = open(args[1], 'rb').read()
        pd = open(args[2], 'rb').read()
        t0 = time.perf_counter()
        o, info = swap(xd, pd, encoder, jobs)
        open(args[3], 'wb').write(o)
        print(info, 'processes %d, %.1f s' % (jobs, time.perf_counter() - t0))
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
