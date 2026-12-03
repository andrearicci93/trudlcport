#!/usr/bin/env python3
"""mul_audio_nch.py - variant of tools/mul_audio.swap fixed for .mul with nch != 2 (mono VO, 4/6-channel music).

Defect of tools/mul_audio.swap: it ALWAYS assumes 2 channels (nb = nbytes // 72, writes L then R). The PC instead uses nch from the header
(word [3]) and the audio block is PLANAR: nch consecutive planes of nbytes/nch bytes, plane k = Xbox channel k (verified on
l2_cliffclimb_mus_01 nch 4 and l2_cliffclimb_mus_02 nch 6: corr 1.00 per channel). With nch=1 swap writes half a block
(samples [a, a+S/2)) twice; with nch=4/6 it writes only the Xbox channels 0/1, shifted by one block, and loses layers 2..5.

usage: mul_audio_nch.py swap XBOX.mul PC_IN.mul PC_OUT.mul
     mul_audio_nch.py check PC.mul XBOX.mul          (corr per channel, planar)
     mul_audio_nch.py selftest                      (base pairs work/music/*.mul.pc|xb: re-encode in place, corr against the true PC)
"""
import sys, os, struct, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', '..', 'tools'))
sys.path.insert(0, 'tools')
import numpy as np
import mul_audio as MA
import mul_convert as M
from wave_convert import ima_encode_fsb
from audio_parse import ima_decode_fsb


def nch_of(pd):
    return struct.unpack_from('<4I', pd, 0)[3]


def planar_pcm(pd):
    nch = nch_of(pd); seg = []
    for t, a, b, p in M.blocks(pd, '<'):
        if t: continue
        nb = struct.unpack_from('<I', p, 0)[0]; c = nb // nch
        seg.append((a, [ima_decode_fsb(p[16 + k * c:16 + (k + 1) * c]) for k in range(nch)]))
    n = max(a + len(s[0]) for a, s in seg); out = np.zeros((n, nch), dtype=np.int32)
    for a, s in seg:
        for k in range(nch): out[a:a + len(s[k]), k] = s[k]
    return out


def swap(xd, pd):
    rate, total, pcm = MA.xb_pcm(xd)
    nch = nch_of(pd)
    if pcm.shape[1] != nch:
        raise ValueError('canali Xbox %d != PC %d' % (pcm.shape[1], nch))
    bpc = 36 * nch                                   # bytes per 64 samples (all channels)
    n = 0
    for t, a, b, p in M.blocks(pd, '<'):
        if t == 0: n = max(n, a + (struct.unpack_from('<I', p, 0)[0] // bpc) * 64)
    if len(pcm) < n: pcm = np.vstack([pcm, np.zeros((n - len(pcm), nch), dtype=np.int32)])
    enc = []
    for k in range(nch):
        e, nbk = ima_encode_fsb(pcm[:n, k])
        enc.append(np.frombuffer(e, dtype=np.uint8).reshape(nbk, 36))
    out = bytearray(pd); o = 0x800; nsw = 0
    while o + 16 <= len(out):
        t, sz, a, b = struct.unpack_from('<4I', out, o)
        if t == 0:
            nbytes = struct.unpack_from('<I', out, o + 16)[0]
            assert a % 64 == 0 and nbytes % bpc == 0 and 16 + nbytes <= sz
            k0, nb = a // 64, nbytes // bpc
            out[o + 32:o + 32 + nbytes] = b''.join(enc[k][k0:k0 + nb].tobytes() for k in range(nch)); nsw += 1
        o += 16 + sz
    assert o == len(out) and len(out) == len(pd)
    # everything that is not IMA payload of the audio blocks stays identical
    for (t1, a1, b1, p1), (t2, a2, b2, p2) in zip(M.blocks(pd, '<'), M.blocks(bytes(out), '<')):
        assert (t1, a1, b1, len(p1)) == (t2, a2, b2, len(p2))
        if t1: assert p1 == p2
        else: assert p1[:16] == p2[:16]
    return bytes(out), dict(rate=rate, nch=nch, samples=len(pcm), blocks=nsw)


def check(pd, xd, maxs=44100 * 20):
    q = planar_pcm(pd); rate, total, xp = MA.xb_pcm(xd)
    return [round(float(MA.corr(q[:, k], xp[:, k], maxs)[0]), 3) for k in range(q.shape[1])]


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'swap':
        xd = open(sys.argv[2], 'rb').read(); pd = open(sys.argv[3], 'rb').read()
        o, info = swap(xd, pd); open(sys.argv[4], 'wb').write(o)
        print(info, 'corr per channel', check(o, xd))
    elif cmd == 'check':
        print(check(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read()))
    elif cmd == 'selftest':
        for f in sorted(glob.glob('work/music/*.mul.pc')):
            pd = open(f, 'rb').read(); xd = open(f[:-3] + '.xb', 'rb').read() if os.path.exists(f[:-3] + '.xb') else open(f.replace('.mul.pc', '.mul.xb'), 'rb').read()
            o, info = swap(xd, pd)
            q0 = planar_pcm(pd); q1 = planar_pcm(o)
            m = min(len(q0), len(q1), 44100 * 20)
            cs = [round(float(np.corrcoef(q0[:m, k], q1[:m, k])[0, 1]), 3) for k in range(info['nch'])]
            print('%-40s nch %d  corr(ours, true PC) per channel %s' % (os.path.basename(f), info['nch'], cs), flush=True)
