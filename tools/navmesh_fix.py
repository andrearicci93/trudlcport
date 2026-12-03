"""navmesh_fix.py - NavPower navmesh of the levels (section pointed to by Level+0x60, second block at Level+0x68).
The NavPower blob is ALREADY little-endian on the Xbox: in the base Xbox and PC are identical byte for byte (81 levels: 0 words with a swap at
16 bit; differences only in the levels re-exported from the PC), except the header word of the second block [Level+0x68]:
00000000 -> 00000000 (67) / 00000001 -> 01000000 (14) = s32, 0 exceptions.
The generic DLC converter treated the section (type 0) with the learned table and swapped hundreds of words at 16 bit
(1.0f 0000803f -> 00003f80): dlc_dungeon 1026 words, hallA 99, hallB 79, pillory 174, level1_start 187, caverns 13 ...
-> navigation mesh corrupted, enemies (thrall and spiders) spawned but immobile (VM test B121, 19/10/2026).
Fix: section = Xbox bytes, word [Level+0x68] swapped to s32.
Usage (python -I): tools/venv/bin/python -I tools/navmesh_fix.py selftest | scan DIR | fix OUTDIR DIR
Hook: fix_secs(xsecs, out) -> [(section index, words changed)]   (xsecs: Xbox sections with reloc; out: PC sections with .data)"""
import sys, os, glob, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R, drm_write as DW

def target(secs, e):
    """(navmesh section index, block-2 offset or None) from the Level header (section 0), or None"""
    if not secs or secs[0]['type'] != 0 or secs[0]['data'] is None: return None
    ext = {so: (si, do) for si, so, do in R.parse(secs[0]['reloc'], e).external}
    if 0x60 not in ext: return None
    si, do = ext[0x60]
    if do != 0 or secs[si]['type'] != 0: return None
    b2 = ext.get(0x68)
    return si, (b2[1] if b2 and b2[0] == si else None)

def want(xd, b2):
    w = bytearray(xd)
    if b2 is not None and b2 + 4 <= len(w): w[b2:b2 + 4] = w[b2:b2 + 4][::-1]
    return bytes(w)

def fix_secs(xsecs, out, pi=None):
    """pi = index of the navmesh in the PC sections if different from the Xbox one (DRM with added sections)"""
    t = target(xsecs, 'be')
    if t is None: return []
    si, b2 = t; xd = xsecs[si]['data']; pi = si if pi is None else pi
    if xd is None or len(out[pi].data) != len(xd): return []
    w = want(xd, b2)
    n = sum(1 for o in range(0, len(w) - 3, 4) if out[pi].data[o:o + 4] != w[o:o + 4])
    if n: out[pi].data = w
    return [(pi, n)] if n else []

def selftest():
    import generic_cache as G
    n = ok = 0
    for name, ((xh, bx), (ph, bp)) in sorted(G.load_pairs(patch=False).items()):
        t = target(bx, 'be'); tp = target(bp, 'le')
        if not t or not tp: continue
        x = bx[t[0]]['data']; p = bp[tp[0]]['data']; n += 1
        if len(x) == len(p) and want(x, t[1]) == p: ok += 1
    print('base levels', n, 'reproduced byte for byte', ok, '(the others are re-exported from the PC: different sizes/values)')

def scan(d, outdir=None):
    import convert_dlc as C, drm
    md5 = []; tot = 0
    for p in sorted(glob.glob(d + '/*.drm') + glob.glob(d + '/streamgroups/*.drm')):
        rel = os.path.relpath(p, d)
        try: raw, _ = C.raw_dlc(os.path.basename(p))
        except Exception: raw = None
        if raw is None: continue
        xs = drm.sections_with_data(drm.cdrm_decode(raw, 'be'), 'be')[1]
        t = target(xs, 'be')
        if not t: continue
        data = open(p, 'rb').read(); D = DW.read(data, 'le')
        ps = [dict(type=q.type, data=q.data, reloc=q.reloc) for q in D.sections]
        tp = target(ps, 'le')
        if not tp: print('  PC navmesh not found', rel); continue
        lg = fix_secs(xs, D.sections, tp[0])
        for si, nw in lg: print(rel, 'sec', si, 'words', nw); tot += nw
        if lg and outdir:
            o = os.path.join(outdir, rel); os.makedirs(os.path.dirname(o), exist_ok=True)
            enc = DW.cdrm_encode(D.write('le'), 'le') if data[:4] == b'CDRM' else D.write('le')
            open(o, 'wb').write(enc); md5.append('%s  %s' % (hashlib.md5(enc).hexdigest(), rel))
    print('words', tot)
    if outdir: open(os.path.join(outdir, 'md5.txt'), 'w').write('\n'.join(md5) + '\n')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'selftest': selftest()
    elif a[0] == 'scan': scan(a[1])
    elif a[0] == 'fix': scan(a[2], a[1])
