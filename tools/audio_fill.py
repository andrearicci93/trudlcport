#!/usr/bin/env python3
"""audio_fill.py - the DLC audio built at install time from the player's own Xbox files (issue #106 step 2).

The kit carries no audio bytes. For every file with audio the kit patch builds the file with its audio MUTED (every byte
that depends on the audio set to zero, md5 checked), and the installer fills the audio in from the player's Xbox record:
  .mul  (cinstream, music, audio/streams): the IMA data of every audio block (after the 16-byte block header and the
        16-byte audio header), re-encoded from the Xbox XMA streams for the game's own decoder (mul_audio_nch.py, #140,
        encoder 'game'); every other byte stays (cinematic blocks, headers).
  Wave  (DRM sections of type 6, FMOD): the IMA data after the FSB4 sample header and the 16-byte FSB4 header hash
        (md5 of the sample name + the first 256 data bytes, wave_convert.build_pc_wave); the k-th Wave of the PC file
        comes from the k-th Wave of the Xbox DRM (as tools/wave_swap.py paired them), converted by
        wave_convert.xbox_wave_to_pc; every other byte of the section header must come out as in the muted file.
        Mute version 2 (the kit's 'mute': 2): the FSB4 and sample header (bytes 16 - 144: sample name, lengths) is muted
        too and written from the conversion; the md5 of the section header with the hash zeroed ('hdr' of the kit) is
        checked. The 16-byte pre-header stays (muting it too left bsdiff without anchors: 10x the delta bytes).
Why not the baseline bytes themselves: the IMA bytes depend on the PCM ffmpeg's XMA decoder gives, and that PCM is not
the same on every PC (offline, same 3 streams: SIMD and '-cpuflags 0' differ in 11 - 23 samples by 1; the same ffmpeg
commit with '-cpuflags 0' gives other PCM on Linux and on Windows; the baseline was encoded on macOS). So the bytes
are checked as #142 checks its language files: 'exact' = the baseline md5; else every byte outside the audio is the
baseline's (muted md5) and every channel / Wave is within TOL_DB of the SNR the kit lists for it (the baseline decoded
against the Xbox stream decoded on the build machine), under the decoder the game uses (decode_game for .mul, the FSB
order for Wave sections). ffmpeg with the XMA decoder is needed on the player's PC (not shipped; audio_parse.FFMPEG,
TRU_FFMPEG or PATH).

usage: python -I tools/audio_fill.py --selftest       (synthetic data, no game data, no ffmpeg)
Library: mul_spans / mute_mul / fill_mul, wave_plan / mute_waves / fill_waves, xbox_mul_record, ffmpeg_ok.
"""
import sys, os, struct, hashlib, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mul_convert as M
import mul_audio as MA
import mul_audio_nch as MN
import audio_parse as AP
import wave_convert as WC
import drm
import run_cache as RC

TOL_DB = 1.0                       # an install-time channel / Wave may be this much below the SNR the kit lists (#142: 1.0)
ENCODER = 'game'                   # mul_audio_nch encoder for the .mul audio (#140)
WAVE_HDR = 16 + 0x30 + 0x50        # pre-header + FSB4 header + sample header (wave_swap.HDR)
WAVE_HASH = (16 + 0x20, 16)        # FSB4 header hash: md5(name + data[:256]) -> depends on the audio
WAVE_NAME = b'silence.wav'         # the sample name wave_swap.py wrote (it is part of the hash)
MIN_PLAN_DB = 30.0                 # a PC Wave is only muted when it decodes this close to our conversion of its Xbox Wave
FFMPEG_BATCH = 24                  # Xbox Waves decoded by one ffmpeg process (starting ffmpeg costs more than a short Wave)
FFMPEG_WAVE_MB = 12                # RAM that process takes per Wave (48 at once: 546 MB in 8.0 s for 738 Waves; 24: 287 MB, 8.8 s)


def md5(b): return hashlib.md5(b).hexdigest()


def round_db(x): return None if x is None or not np.isfinite(x) else round(float(x), 2)


def set_ffmpeg(path):
    """use this ffmpeg for every XMA decode (the modules keep their own copy of the path)"""
    if path:
        AP.FFMPEG = path; MA.FFMPEG = path


def ffmpeg_ok():
    """(True, path) when the configured ffmpeg runs and has the XMA1 decoder, else (False, why)"""
    import subprocess
    try:
        pr = subprocess.run([AP.FFMPEG, '-hide_banner', '-decoders'], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, 'ffmpeg not found (%s): %s' % (AP.FFMPEG, e)
    if b'xma1' not in pr.stdout: return False, '%s has no XMA1 decoder' % AP.FFMPEG
    return True, AP.FFMPEG


# ---- .mul ------------------------------------------------------------------------------------------------------------
def mul_spans(pd):
    """(offset, length) of the IMA data of every audio block of a PC .mul"""
    out = []; o = MN.HEADER_SIZE
    while o + 16 <= len(pd):
        t, sz, a, b = struct.unpack_from('<4I', pd, o)
        if t == 0:
            n = struct.unpack_from('<I', pd, o + 16)[0]
            if 16 + n > sz: raise ValueError('audio block at %x: %d bytes in a %d-byte block' % (o, n, sz))
            out.append((o + 32, n))
        o += 16 + sz
    if o != len(pd): raise ValueError('the block chain does not end at the end of the file')
    return out


def mute_mul(pd):
    out = bytearray(pd)
    for o, n in mul_spans(pd): out[o:o + n] = bytes(n)
    return bytes(out)


def xbox_mul_record(arcs, rel):
    """the Xbox record the .mul audio comes from, chosen as mul_audio_batch.find_xb chooses it (pack11 first; spec
    ffffffff, then ffffffe1 = English, then the lowest): (archive, name, spec) or None. arcs: {archive name: Archive
    of scripts/install_dlc.py} (entries by name hash in .idx)"""
    from names import crc
    name = 'xenon-w\\' + rel.replace('/', '\\')
    for an in ('pack11.000', 'pack10.000'):
        a = arcs.get(an)
        specs = {r['spec'] for r in a.idx.get(crc(name), [])} if a is not None else set()
        if specs:
            return an, name, 0xffffffff if 0xffffffff in specs else (0xffffffe1 if 0xffffffe1 in specs else min(specs))
    return None


def mul_snr(pd, pcm):
    """SNR per channel of the audio of pd (decoded as the game does) against pcm [n, nch]"""
    pcm = MN.fit_pcm(pcm, pd)
    return [round_db(MN.snr_db(pcm[:, k], MN.decode_game(b))) for k, b in enumerate(MN.plane_blocks(pd))]


def _book(times, key, t0):
    """add the seconds since t0 to times[key] (times None: nothing); returns now"""
    now = time.perf_counter()
    if times is not None: times[key] = times.get(key, 0.0) + now - t0
    return now


def fill_mul(muted, xd, encoder=ENCODER, jobs=1, threads=1, pool=None, times=None, share=False):
    """muted .mul + Xbox .mul -> (bytes, SNR per channel of the new audio against the decoded Xbox streams);
    threads: encode threads of this process; jobs > 1 or a ProcessPoolExecutor spreads the encode ranges over processes
    (mul_audio_nch.encode_planes: same bytes for every jobs / threads / pool). times: dict that gets the seconds of
    mul_ffmpeg (XMA decode), mul_encode, mul_pack, mul_snr; in one process the first two and the SNR run side by side and
    count as mul_encode. share: see mul_audio_nch.xbox_planes"""
    t = time.perf_counter()
    if jobs <= 1 and pool is None:
        planes, snr, rate = MN.xbox_planes(xd, muted, encoder, threads, share); t = _book(times, 'mul_encode', t)
        out = MN.pack_planes(muted, planes)[0]; _book(times, 'mul_pack', t)
        return out, [round_db(x) for x in snr]
    rate, total, pcm = MA.xb_pcm(xd)
    pcm = MN.fit_pcm(pcm, muted); t = _book(times, 'mul_ffmpeg', t)
    planes = MN.encode_planes(pcm, encoder, jobs, pool=pool, threads=threads); t = _book(times, 'mul_encode', t)
    out, nsw = MN.pack_planes(muted, planes); t = _book(times, 'mul_pack', t)
    snr = mul_snr(out, pcm); _book(times, 'mul_snr', t)
    return out, snr


# ---- Wave sections ---------------------------------------------------------------------------------------------------
def waves(raw, endian):
    return [s for s in drm.sections_with_data(raw, endian)[1] if s['type'] == 6]


def _mute_wave_bytes(d, v=1):
    """v 1: the hash and the data zeroed; v 2: also the FSB4 and sample header (16 .. WAVE_HDR)"""
    d = bytearray(d); o, n = WAVE_HASH
    d[o:o + n] = bytes(n); d[WAVE_HDR:] = bytes(len(d) - WAVE_HDR)
    if v == 2: d[16:WAVE_HDR] = bytes(WAVE_HDR - 16)
    return bytes(d)


def wave_header_md5(d):
    """md5 of the header of a Wave section with the hash zeroed (what mute version 2 removes besides the hash)"""
    return md5(_mute_wave_bytes(d)[:WAVE_HDR])


def _wave_pcm_snr(pc_data, xpcm):
    """SNR of a PC Wave (FSB order) against the decoded Xbox samples"""
    y = AP.ima_decode_fsb(pc_data[WAVE_HDR:])
    n = min(len(xpcm), struct.unpack_from('<I', pc_data, 16 + 0x30 + 0x20)[0])
    return round_db(MN.snr_db(xpcm[:n], y[:n]))


def _xbox_wave(xdata):
    """Xbox Wave payload -> (PC payload as wave_swap.py wrote it: wave_convert.xbox_wave_to_pc, decoded samples)"""
    rate, z, pre2, pre3 = struct.unpack('>IIII', xdata[:16])
    a, sr, ch, err = AP.xma_decode(xdata[16:])
    if a is None: raise ValueError('xma decode failed: ' + err[:200])
    pcm = a[:, 0]
    return WC.build_pc_wave(pcm, sr, WAVE_NAME, pre2, pre3), np.asarray(pcm, dtype=np.int32)


def wave_plan(raw_pc, raw_xb):
    """kit builder: which Wave sections of the baseline DRM (little endian, decompressed) the installer can rebuild from
    the Xbox DRM. Pairs k-th Wave with k-th Wave (wave_swap.py); a pair is taken when the conversion has the same length
    and the same section header as the baseline (all but the hash) and the baseline decodes at MIN_PLAN_DB+ against our
    conversion (same encoder; a bright sound may sit far below that against the Xbox samples). Returns (pairs, stats) with
    pairs = [[k, k, snr_db], ...] (k = index among the Wave sections, snr_db = the baseline against the Xbox samples)."""
    pw, xw = waves(raw_pc, 'le'), waves(raw_xb, 'be')
    st = dict(waves=len(pw), xbox=len(xw), taken=0, exact=0, silent=0, other=0)
    if len(pw) != len(xw): st['other'] = len(pw); return [], st
    pairs = []
    for k, (p, x) in enumerate(zip(pw, xw)):
        d = p['data']
        if len(d) <= WAVE_HDR or d[WAVE_HDR:].count(0) >= 0.97 * (len(d) - WAVE_HDR): st['silent'] += 1; continue
        try: new, xpcm = _xbox_wave(x['data'])
        except Exception: st['other'] += 1; continue
        if len(new) != len(d) or _mute_wave_bytes(new) != _mute_wave_bytes(d): st['other'] += 1; continue
        same = _snr_vs(AP.ima_decode_fsb(new[WAVE_HDR:]), AP.ima_decode_fsb(d[WAVE_HDR:]))
        if same < MIN_PLAN_DB: st['other'] += 1; continue
        snr = _wave_pcm_snr(d, xpcm)
        pairs.append([k, k, snr]); st['taken'] += 1; st['exact'] += new == d
    return pairs, st


def mute_waves(raw, pairs, v=1):
    """zero the audio-dependent bytes of the listed Wave sections of a little-endian DRM (v: mute version)"""
    pw = waves(raw, 'le'); out = bytearray(raw)
    for k, xk, ref in pairs:
        s = pw[k]; out[s['data_off']:s['data_off'] + s['size']] = _mute_wave_bytes(s['data'], v)
    return bytes(out)


def _wav_pcm(w):
    """WAV bytes from ffmpeg -> (int16 array [n, ch], rate, ch), parsed as audio_parse.xma_decode parses them"""
    if len(w) < 44: return None, 0, 0
    ch, = struct.unpack('<H', w[22:24]); sr, = struct.unpack('<I', w[24:28]); p = 12
    while p < len(w):
        cid = w[p:p + 4]; sz, = struct.unpack('<I', w[p + 4:p + 8])
        if cid == b'data':
            return np.frombuffer(w[p + 8:p + 8 + sz] if sz != 0xffffffff else w[p + 8:], dtype='<i2').reshape(-1, ch), sr, ch
        p += 8 + sz
    return None, 0, 0


def xma_decode_many(riffs, batch=FFMPEG_BATCH):
    """audio_parse.xma_decode of many XMA RIFF blobs, one ffmpeg process per batch (temporary files): [(a, rate, ch,
    err)]. A batch ffmpeg does not finish cleanly is decoded one by one, so a failure reads as in xma_decode."""
    import subprocess, tempfile
    out = []
    with tempfile.TemporaryDirectory(prefix='trudlc_xma_') as td:
        for b0 in range(0, len(riffs), batch):
            part = riffs[b0:b0 + batch]
            cmd = [AP.FFMPEG, '-v', 'error', '-y', '-nostdin']; o = 0
            with open(os.path.join(td, 'all.bin'), 'wb') as f:      # one input file: half the time of one per Wave
                for r in part: f.write(r); cmd += ['-f', 'wav', '-i', 'subfile,,start,%d,end,%d,,:all.bin' % (o, o + len(r))]; o += len(r)
            for i in range(len(part)): cmd += ['-map', '%d:a' % i, '-f', 'wav', '%d.wav' % i]
            try:
                pr = subprocess.run(cmd, cwd=td, capture_output=True)
                res = [_wav_pcm(open(os.path.join(td, '%d.wav' % i), 'rb').read()) for i in range(len(part))] if pr.returncode == 0 else None
            except OSError:
                res = None
            if res is None or any(a is None for a, sr, ch in res):
                out += [AP.xma_decode(r) for r in part]
            else:
                out += [(a, sr, ch, '') for a, sr, ch in res]
    return out


def _xbox_waves(xdatas, times=None):
    """_xbox_wave of many Xbox Wave payloads (ffmpeg and the IMA encoder in batches, same bytes); times: wave_ffmpeg,
    wave_encode seconds"""
    t = time.perf_counter()
    dec = xma_decode_many([x[16:] for x in xdatas])
    pcms = []
    for a, sr, ch, err in dec:
        if a is None: raise ValueError('xma decode failed: ' + err[:200])
        pcms.append(a[:, 0])
    t = _book(times, 'wave_ffmpeg', t)
    datas = WC.ima_encode_fsb_many(pcms)
    out = []
    for x, (a, sr, ch, err), pcm, data in zip(xdatas, dec, pcms, datas):
        rate, z, pre2, pre3 = struct.unpack('>IIII', x[:16])
        out.append((WC.build_pc_wave(pcm, sr, WAVE_NAME, pre2, pre3, data=data), np.asarray(pcm, dtype=np.int32)))
    _book(times, 'wave_encode', t)
    return out


def _wave_snrs(news, xpcms):
    """_wave_pcm_snr of many PC Waves (one FSB decode for all: every block decodes on its own)"""
    nbs = [(len(d) - WAVE_HDR) // 36 for d in news]
    y = AP.ima_decode_fsb(b''.join(d[WAVE_HDR:WAVE_HDR + nb * 36] for d, nb in zip(news, nbs)))
    snr, a = [], 0
    for d, nb, xpcm in zip(news, nbs, xpcms):
        n = min(len(xpcm), struct.unpack_from('<I', d, 16 + 0x30 + 0x20)[0])
        snr.append(round_db(MN.snr_db(xpcm[:n], y[a:a + n]))); a += nb * 64
    return snr


def _cached_db(v):
    db, = struct.unpack_from('<d', v)
    return None if db != db else db


def fill_waves(muted, raw_xb, pairs, v=1, hdr=None, times=None):
    """muted DRM (little endian, decompressed) + Xbox DRM (big endian, decompressed) -> (bytes, SNR per pair);
    v: mute version, hdr: wave_header_md5 per pair (version 2); times: dict that gets the seconds of wave_sections,
    wave_ffmpeg, wave_encode, wave_snr"""
    t = time.perf_counter()
    pw, xw = waves(muted, 'le'), waves(raw_xb, 'be')
    out = bytearray(muted); snr = [None] * len(pairs); todo = {}
    def fill(i, new, db):
        k, xk, ref = pairs[i]; s = pw[k]; d = s['data']
        if len(new) != len(d) or _mute_wave_bytes(new, v) != d or (v == 2 and wave_header_md5(new) != hdr[i]):
            raise ValueError('Wave %d: the converted header or length differs from the kit (%d / %d bytes)' % (k, len(new), len(d)))
        out[s['data_off']:s['data_off'] + s['size']] = new; snr[i] = db
    for i, (k, xk, ref) in enumerate(pairs):                       # Waves met before in this run (run_cache.py) are copied
        key = RC.key('wave', xw[xk]['data']); c = RC.get(key) if key not in todo else None
        if c is None: todo.setdefault(key, []).append(i)
        else: fill(i, c[8:], _cached_db(c))
    keys = list(todo); _book(times, 'wave_sections', t)
    for b0 in range(0, len(keys), FFMPEG_BATCH):                   # a batch at a time: the samples of all Waves are big
        part = keys[b0:b0 + FFMPEG_BATCH]
        conv = _xbox_waves([xw[pairs[todo[key][0]][1]]['data'] for key in part], times)
        t = time.perf_counter()
        for key, (new, xpcm), db in zip(part, conv, _wave_snrs([n for n, x in conv], [x for n, x in conv])):
            for i in todo[key]: fill(i, new, db)
            RC.put(key, struct.pack('<d', float('nan') if db is None else db) + new)
        _book(times, 'wave_snr', t)
    return bytes(out), snr


def _snr_vs(ref, got):
    """SNR of got against ref (inf when equal)"""
    x = MN.snr_db(ref, got)
    return x if x == float('inf') else round(float(x), 2)


def compare(entry, ref_bytes, got_bytes):
    """kit install test: an installed file of an 'audio' entry against the baseline file. Returns (same_structure,
    SNR per channel / Wave of the installed audio against the baseline audio, each decoded as the game decodes it)."""
    q = entry['audio']
    if q['kind'] == 'mul':
        same = md5(mute_mul(got_bytes)) == q['muted_md5']
        a, b = MN.plane_blocks(ref_bytes), MN.plane_blocks(got_bytes)
        return same, [_snr_vs(MN.decode_game(x), MN.decode_game(y)) for x, y in zip(a, b)]
    ra, rb = drm.cdrm_decode(ref_bytes, 'le'), drm.cdrm_decode(got_bytes, 'le')
    v = q.get('mute', 1)
    same = md5(mute_waves(rb, q['waves'], v)) == q['muted_md5']
    wa, wb = waves(ra, 'le'), waves(rb, 'le')
    if v == 2: same = same and all(wave_header_md5(wb[k]['data']) == wave_header_md5(wa[k]['data']) for k, xk, ref in q['waves'])
    return same, [_snr_vs(AP.ima_decode_fsb(wa[k]['data'][WAVE_HDR:]), AP.ima_decode_fsb(wb[k]['data'][WAVE_HDR:]))
                  for k, xk, ref in q['waves']]


def quality(snr, ref, tol=TOL_DB):
    """indices whose SNR is more than tol below the listed one (None = no reference: silence on both sides)"""
    return [k for k, (s, r) in enumerate(zip(snr, ref)) if r is not None and (s is None or s < r - tol)]


# ---- selftest --------------------------------------------------------------------------------------------------------
def _synthetic_mul(nch=2, nblk=(3, 2)):
    """a PC .mul: 0x800 header, a cinematic block, audio blocks with random IMA bytes"""
    rng = np.random.default_rng(3)
    hd = bytearray(0x800); struct.pack_into('<4I', hd, 0, 44100, 0, 64 * sum(nblk), nch)
    body = bytearray(); a = 0
    cine = b'CINE' * 8; body += struct.pack('<4I', 1, len(cine), 0, 0) + cine
    for nb in nblk:
        n = 36 * nch * nb; p = struct.pack('<4I', n, 0, 0, 0) + rng.integers(0, 256, n, dtype=np.uint8).tobytes() + b'\0' * 8
        body += struct.pack('<4I', 0, len(p), a, 0) + p; a += 64 * nb
    return bytes(hd + body)


def _selftest():
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', name))
    pd = _synthetic_mul()
    sp = mul_spans(pd); mu = mute_mul(pd)
    chk('mul: 2 audio blocks found', len(sp) == 2)
    chk('mul: muting zeroes exactly the IMA data', all(mu[o:o + n] == bytes(n) for o, n in sp)
        and sum(a != b for a, b in zip(pd, mu)) == sum(1 for o, n in sp for q in range(n) if pd[o + q]))
    chk('mul: muting is idempotent and keeps the size', mute_mul(mu) == mu and len(mu) == len(pd))
    t = np.arange(64 * 5)
    pcm = np.stack([(8000 * np.sin(t / 7)).astype(np.int32), (3000 * np.sin(t / 3)).astype(np.int32)], 1)
    out, nsw = MN.pack_planes(mu, MN.encode_planes(pcm, ENCODER, 1))
    chk('mul: filling writes only the muted bytes', mute_mul(out) == mu and out != mu)
    s = mul_snr(out, pcm)
    chk('mul: SNR of the filled audio is high (%s)' % s, all(x > 25 for x in s))
    chk('quality(): within / below the tolerance', quality([30.0, 28.9], [30.5, 30.0]) == [1] and quality([None], [None]) == [])
    w = WC.build_pc_wave(pcm[:, 0], 44100, WAVE_NAME)
    mw = _mute_wave_bytes(w)
    chk('wave: hash and data muted, header kept', mw[:WAVE_HASH[0]] == w[:WAVE_HASH[0]] and mw[WAVE_HASH[0]:WAVE_HASH[0] + 16] == bytes(16)
        and mw[WAVE_HASH[0] + 16:WAVE_HDR] == w[WAVE_HASH[0] + 16:WAVE_HDR] and mw[WAVE_HDR:] == bytes(len(w) - WAVE_HDR))
    m2 = _mute_wave_bytes(w, 2)
    chk('wave: mute 2 also zeroes the FSB4 / sample header, keeps the pre-header', m2[:16] == w[:16] and m2[16:] == bytes(len(w) - 16)
        and _mute_wave_bytes(m2, 2) == m2 and wave_header_md5(w) == wave_header_md5(bytes(w[:WAVE_HASH[0]]) + b'x' * 16 + w[WAVE_HASH[0] + 16:]))
    chk('wave: FSB-order SNR of the encode (slow start from index 0) > 15 dB', _wave_pcm_snr(w, pcm[:, 0]) > 15)
    rng = np.random.default_rng(5)
    sounds = [rng.integers(-32768, 32767, n).astype(np.int16) for n in (0, 1, 63, 64, 65, 640, 3000)] + [pcm[:, 1]]
    many = WC.ima_encode_fsb_many(sounds)
    chk('wave: ima_encode_fsb_many = ima_encode_fsb of every sound (8 sounds, 0 .. 3000 samples)',
        all(m == WC.ima_encode_fsb(p)[0] for m, p in zip(many, sounds)))
    news = [WC.build_pc_wave(p, 44100, WAVE_NAME, data=m) for p, m in zip(sounds, many)]
    chk('wave: build_pc_wave(data=) = build_pc_wave', news[-1] == WC.build_pc_wave(sounds[-1], 44100, WAVE_NAME))
    xs = [np.asarray(p, dtype=np.int32) for p in sounds]
    chk('wave: SNR of many Waves in one decode = one by one', _wave_snrs(news, xs) == [_wave_pcm_snr(n, x) for n, x in zip(news, xs)])
    chk('mul: 3 encode threads give the same bytes', MN.pack_planes(mu, MN.encode_planes(pcm, ENCODER, 1, chunk=1, threads=3))[0] == out)
    print('selftest: %d / %d ok' % (sum(ok), len(ok)))
    return all(ok)


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(0 if _selftest() else 1)
    print(__doc__)
