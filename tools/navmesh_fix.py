"""navmesh_fix.py - navmesh NavPower dei livelli (sezione puntata da Level+0x60, secondo blocco a Level+0x68).
Il blob NavPower e' little-endian GIA' sull'Xbox: nel base Xbox e PC sono identici byte per byte (81 livelli: 0 parole con scambio a
16 bit; differenze solo nei livelli ri-esportati dal PC), tranne la parola d'intestazione del secondo blocco [Level+0x68]:
00000000 -> 00000000 (67) / 00000001 -> 01000000 (14) = s32, 0 eccezioni.
Il convertitore generico DLC trattava la sezione (tipo 0) con la tabella appresa e scambiava a 16 bit centinaia di parole
(1.0f 0000803f -> 00003f80): dlc_dungeon 1026 parole, hallA 99, hallB 79, pillory 174, level1_start 187, caverns 13 ...
-> mesh di navigazione corrotta, nemici (thrall e ragni) nati ma immobili (prova VM B121, 19/10/2026).
Correzione: sezione = byte Xbox, parola [Level+0x68] scambiata s32.
Usage (python -I): tools/venv/bin/python -I tools/navmesh_fix.py selftest | scan DIR | fix OUTDIR DIR
Hook: fix_secs(xsecs, out) -> [(indice sezione, parole cambiate)]   (xsecs: sezioni Xbox con reloc; out: sezioni PC con .data)"""
import sys, os, glob, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R, drm_write as DW

def target(secs, e):
    """(indice sezione navmesh, offset blocco 2 o None) dall'header Level (sezione 0), o None"""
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
    """pi = indice della navmesh nelle sezioni PC se diverso da quello Xbox (DRM con sezioni aggiunte)"""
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
    print('livelli base', n, 'riprodotti byte per byte', ok, '(gli altri sono ri-esportati dal PC: dimensioni/valori diversi)')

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
        if not tp: print('  navmesh PC non trovata', rel); continue
        lg = fix_secs(xs, D.sections, tp[0])
        for si, nw in lg: print(rel, 'sec', si, 'parole', nw); tot += nw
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
