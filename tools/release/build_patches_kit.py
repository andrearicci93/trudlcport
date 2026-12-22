# Release kit v2 (format 2): patch bsdiff4 dai file dell'utente verso la baseline, SENZA dati di gioco letterali dove evitabile:
#  - DRM: patch tra contenuti decompressi; la sorgente e' la DRM Xbox decompressa + le sue texture convertite al formato PC
#    (tex_convert.py, eseguito anche dall'installatore) + l'eventuale DRM PC omonima; l'installatore ricomprime (CDRM zlib 9).
#  - altri file: sorgente = voce d'archivio dell'utente (+ file PC omonimo).
#  - DRM sections byte-identical to a section of the user's PC archives (patch.000, bigfile.000): only their location goes into
#    the manifest ('pcsec', pc_copies.py); the installer reads them from the user's archives and appends them to the source
#    (format 3, converter step 1 of issue #106). Every patch then goes through bsdiff_refine.py: a literal run holding 64+
#    bytes that the source has is rewritten as a copy from the source (same bsdiff4 format, checked like any patch).
#  - menu images ('!WAR' .raw): the player's Xbox image converted to the PC layout at install time (image_convert.py) joins
#    the source ('img', issue #106 step 4); the Xbox copy whose conversion equals the baseline file is chosen.
#  - render meshes, terrain and animations of an Xbox DRM: its sections converted at install time (scripts/install_dlc.py
#    section_aux: mesh_convert / terrain_convert / conv_anim with pinned tables) join the source ('conv', #106 step 3).
#  - the other sections of an Xbox DRM in PC byte order ('swap': data tables, scripts, general, collision meshes, ...), its
#    pixel shaders translated to D3D9 by work/ws/shader4/xenos2sm3.py ('shd', #106 step 6: only where the baseline has
#    shader libraries that are not PC copies) and the textures the port took from another Xbox DRM or re-encoded ('xtex':
#    only where that conversion equals the baseline section byte for byte) join the source, made at install time too.
#  - audio (issue #106 step 2, tools/audio_fill.py): a .mul with audio blocks and a DRM whose Wave sections come from its
#    Xbox DRM are patched to the baseline with that audio MUTED ('audio': md5 of the muted file, the Xbox record, the SNR
#    of the baseline per channel / Wave); the installer encodes the audio from the player's Xbox files with ffmpeg. The
#    bytes then match the baseline only where ffmpeg's XMA decoder gives the same PCM; the installer checks the rest.
#  - files in map_sources_kit.PC_ORIGINAL (issue #106 step 5) are not in the kit: the manifest lists them under 'pc_original'
#    and the installer checks the player's own copy.
#  - tru.exe: patch dall'exe Steam sbustato con Steamless (md5 56d1ce2d...), non dall'exe Steam cifrato (che darebbe il codice in chiaro).
#  - niente .bik (i crediti li genera l'utente con credits_convert.py / RAD Video Tools).
# Copia parametrizzata di ../../build_patches.py (l'originale non e' toccato). Le funzioni build_old/finish/pc_sections sono QUELLE dell'installatore.
# uso: python -I build_patches_kit.py --baseline B269_nativo [--exe .../tru_s8n_sap_cs2_cs.exe --exe-md5 2b7ee74c...] [--only a,b] [--jobs 3]
import sys, os, json, hashlib, time, argparse, glob
T = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')).replace(os.sep, '/'); sys.path.insert(0, T + '/tools')   # repository root
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(KIT, 'scripts')); sys.path.insert(0, os.path.join(KIT, '..', 'scripts')); sys.path.insert(0, HERE)   # kit_B269/scripts oppure repo/scripts
import bsdiff4
import install_dlc as I
import convert_dlc as C
import map_sources_kit as M
import pc_copies as PCC
import bsdiff_refine as BR

DEF_EXE = T + '/work/ws/b269_crash/tru_s8n_sap_cs2_cs.exe'; DEF_EXE_MD5 = '2b7ee74c37394be208195efd0952cd5f'
EXE_SRC = T + '/work/laa/tru_steam.exe.unpacked.exe'; EXE_SRC_MD5 = '56d1ce2dffa62f16354063da2df44d5a'   # Steamless(tru.exe Steam v1.1)
ARC = None
PCIDX = None

def pc_index(path):
    global PCIDX
    if PCIDX is None: PCIDX = PCC.PCIndex(path)                    # written by main() before the workers start; memory-mapped
    return PCIDX

def arcs(dirs):
    global ARC
    if ARC is None:
        ARC = {n: I.Archive(q, e) for n, q, e in M.archive_paths(*dirs)}
    return ARC

def entry_bytes(s, dirs):
    return arcs(dirs)[s['archive']].read(s['name'], s['spec']) if s else None

def tex_md5s(raw_be):
    """md5 digests of the Xbox texture sections converted to PC layout (what tex_aux appends, piece by piece)"""
    import tex_convert as TC
    out = set()
    for typ, sid, data in I.drm_sections(raw_be, 'be'):
        if typ == 5:
            try: out.add(hashlib.md5(TC.convert(data)).digest())
            except Exception: pass
    return out

CONV = not os.environ.get('TRU_KIT_NO_CONV')                   # --no-conv (set for the workers too): comparisons only
AUDIO = not os.environ.get('TRU_KIT_NO_AUDIO')                 # --no-audio (set for the workers too): comparisons only
SWAP = not os.environ.get('TRU_KIT_NO_SWAP')                   # --no-swap / --no-shd / --no-xtex: comparisons only
SHD = not os.environ.get('TRU_KIT_NO_SHD')
XTEX = not os.environ.get('TRU_KIT_NO_XTEX')
CACHE_VER = 3                                                  # bump when work() writes other bytes for the same inputs
_AF = []


def audio_fill():
    if not _AF:
        import audio_fill as AF
        _AF.append(AF)
    return _AF[0]


def audio_candidate(rel, B):
    """a file whose patch the audio step may change: a .mul, or a DRM of the baseline with Wave sections"""
    if not AUDIO: return False
    if rel.lower().endswith('.mul'): return True
    if not rel.lower().endswith('.drm'): return False
    tb = open(os.path.join(B, 'mods', rel), 'rb').read()
    try: return any(t == 6 for t, *_ in I.drm_sections(I.cdrm_decode(tb, 'le'), 'le'))
    except Exception: return False


def job_key(job):
    """key of one file's job: its baseline row, the source of the exe-free inputs, the PC extra parts and the PC index"""
    r, B, OUT, dirs, pcidx, extra = job
    k = [CACHE_VER, CONV, r, os.path.basename(B), os.path.basename(pcidx or ''), extra]
    if audio_candidate(r['rel'], B): k.append(['audio', 2])          # only these keys change: the other cached patches stay valid
    if mulconv_candidate(r['rel']): k.append(['mulconv', 1])
    if r['rel'].lower().endswith('.drm'): k.append(['swap-shd-xtex', 1, SWAP, SHD, XTEX])   # #106 steps 6 / 7
    return hashlib.md5(json.dumps(k, sort_keys=True).encode()).hexdigest()


def work_cached(job):
    """work(job), unless patch_cache/ next to the kit folder holds this job's entry from an earlier, interrupted run of
    the same build (same key) and the patch file it names still has the md5 written then: a long build that stops (a
    worker out of memory, a restart) goes on from the files it finished. The cache stays outside the kit"""
    r, B, OUT, dirs, pcidx, extra = job
    k = job_key(job)
    cf = os.path.join(os.path.dirname(os.path.abspath(OUT)), 'patch_cache', r['rel'].replace('/', '__') + '.json')
    try:
        c = json.load(open(cf))
        if c['key'] == k and hashlib.md5(open(os.path.join(OUT, c['entry']['patch']), 'rb').read()).hexdigest() == c['patch_md5']:
            return c['entry']
    except (OSError, ValueError, KeyError):
        pass
    e = work(job)
    os.makedirs(os.path.dirname(cf), exist_ok=True)
    pm = hashlib.md5(open(os.path.join(OUT, e['patch']), 'rb').read()).hexdigest()
    with open(cf + '.tmp', 'w') as f: json.dump(dict(key=k, patch_md5=pm, entry=e), f)
    os.replace(cf + '.tmp', cf)
    return e


def conv_md5s(raw_be):
    """md5 digests of the sections section_aux converts (data and relocation table, as it appends them)"""
    MC, TC, CG = I.converters(); out = set()
    for typ, sid, rel, data in I.drm_parts(raw_be, 'be')[1]:
        if typ not in I.CONV_TYPES or not data: continue
        try:
            if typ == 2: d, r = CG.convert(data, 2, rel, lambda t, v: v, sid)
            elif TC.is_terrain(data): d, r = TC.convert(data, rel)
            else: d, r = MC.convert(data, rel)
        except Exception: continue
        out.add(hashlib.md5(d).digest()); out.add(hashlib.md5(r).digest())
    return out


def xbox_tex_index(dirs, cache_dir):
    """{texture section id: [[archive, entry hash, spec], ...]} of every DRM in the kit's Xbox packs (pack11 first), as
    a JSON file in cache_dir (game-derived metadata, next to the kit), reused while the packs' sizes and mtimes match"""
    packs = [(n, q) for n, q, e in M.archive_paths(*dirs) if e == 'be']
    key = hashlib.md5(json.dumps([(n, os.path.getsize(q), int(os.path.getmtime(q))) for n, q in packs]).encode()).hexdigest()[:16]
    out = os.path.join(cache_dir, 'xbox_tex_%s.json' % key)
    if os.path.isfile(out): return out
    idx = {}
    for n, q in packs:
        a = arcs(dirs)[n]
        for h in sorted(a.idx):
            for rr in a.idx[h]:
                d = a.read_hash(h, rr['spec'])
                if d is None or d[:4] != b'CDRM': continue
                try: secs = I.drm_parts(I.cdrm_decode(d, 'be'), 'be')[1]
                except Exception: continue
                for typ, sid, rl, data in secs:
                    if typ == 5 and data: idx.setdefault(str(sid), []).append([n, h, rr['spec']])
    with open(out + '.tmp', 'w') as f: json.dump(idx, f)
    os.replace(out + '.tmp', out)
    return out


_XT = {}


def xtex_plan(raw_le, raw_be, have, idx, dirs):
    """'xtex' list for one DRM: every texture section of the baseline that the source does not give (have: md5 digests
    of the source parts and conversions; idx: the PC index or None) and that one conversion gives byte for byte: the
    same id in the source DRM re-encoded (op 'luma', tools/web_cutout.py), or the same id in another DRM of the Xbox
    packs converted (op 'tex') or re-encoded"""
    import tex_convert as TC
    if 'idx' not in _XT: _XT['idx'] = json.load(open(os.environ['TRU_KIT_XTEX_INDEX'])) if os.environ.get('TRU_KIT_XTEX_INDEX') else {}
    out = []
    for typ, sid, rl, data in I.drm_parts(raw_le, 'le')[1]:
        if typ != 5 or not data: continue
        h = hashlib.md5(data).digest()
        if h in have or (idx is not None and idx.exact(h)): continue
        cands = [None] + [c for c in _XT['idx'].get(str(sid), [])]
        for c in cands:
            if c is None: raw = raw_be
            else:
                k = tuple(c)
                if _XT.get('key') != k:
                    b = arcs(dirs)[c[0]].read_hash(c[1], c[2]); _XT.update(key=k, raw=I.cdrm_decode(b, 'be'), md5=hashlib.md5(b).hexdigest())
                raw = _XT['raw']
            x = next((d for t, i, d in I.drm_sections(raw, 'be') if t == 5 and i == sid), None)
            if x is None: continue
            try: cv = TC.convert(x)
            except Exception: continue
            ops = (('tex', lambda: cv), ('luma', lambda: TC.luma_alpha_dxt5(cv)[0])) if c is not None else (('luma', lambda: TC.luma_alpha_dxt5(cv)[0]),)
            hit = None
            for op, f in ops:
                try: y = f()
                except Exception: continue
                if y == data: hit = op; break
            if hit:
                q = dict(sid=sid, op=hit)
                if c is not None: q.update(archive=c[0], hash=c[1], spec=c[2], md5=_XT['md5'])
                out.append(q); have.add(h); break
    return out


def image_source(r, tb, dirs):
    """'img' entry for a menu image: the Xbox copy (the source, then the same name in the other DLC pack) whose conversion
    equals the baseline file; else the source with exact=False. A name can sit in both packs with other header words
    (dlc_outfit_costume_n: flags 0x70 in pack11, 0x10 in pack10, same pixels), so the pixel source and the patch source
    may differ"""
    import image_convert as IC
    s = r['source']; cands = [(s['archive'], s['spec'])]
    cands += [(p.split('/')[-1], s['spec']) for p in M.KIT_PACKS if p.split('/')[-1] != s['archive']]
    first = None
    for an, spec in cands:
        b = arcs(dirs)[an].read(s['name'], spec)
        if b is None: continue
        try: cv = IC.xbox_to_pc(b)
        except ValueError: continue
        q = dict(archive=an, name=s['name'], spec=spec, md5=hashlib.md5(b).hexdigest(), exact=cv == tb)
        if q['exact']: return q
        first = first or q
    return first


def mulconv_candidate(rel):
    """a cutscene .mul: its converted silent container joins the patch source ('mulconv'; the cinematic blocks)"""
    return AUDIO and rel.lower().startswith('cinstream/') and rel.lower().endswith('.mul')


def audio_entry(e, r, tb, new, sb, dirs):
    """issue #106 step 2: the audio of this file muted in the patch target, rebuilt by the installer. Returns the new
    patch target (new unchanged when the file has no audio the installer can rebuild)."""
    if not AUDIO or r['source']['kind'] != 'xbox': return new
    AF = audio_fill()
    if e['mode'] == 'plain' and r['rel'].lower().endswith('.mul'):
        if not any(n for o, n in AF.mul_spans(tb)): return new
        rec = AF.xbox_mul_record(arcs(dirs), r['rel'])
        if rec is None: raise RuntimeError('%s: no Xbox record for the audio' % r['rel'])
        xd = arcs(dirs)[rec[0]].read(rec[1], rec[2])
        rate, total, pcm = AF.MA.xb_pcm(xd)
        muted = AF.mute_mul(tb)
        e['aux'].append('audio')
        e['audio'] = dict(kind='mul', muted_md5=hashlib.md5(muted).hexdigest(), encoder=AF.ENCODER,
                          xbox=dict(archive=rec[0], name=rec[1], spec=rec[2], md5=hashlib.md5(xd).hexdigest()),
                          snr=AF.mul_snr(tb, pcm))
        return muted
    if e['mode'] == 'cdrm':
        pairs, st = AF.wave_plan(new, I.cdrm_decode(sb, 'be'))
        if not pairs: return new
        muted = AF.mute_waves(new, pairs)
        e['aux'].append('audio')
        e['audio'] = dict(kind='wave', muted_md5=hashlib.md5(muted).hexdigest(), waves=pairs, stats=st)
        return muted
    return new


def work(job):
    r, B, OUT, dirs, pcidx, extra = job
    rel = r['rel']; tb = open(os.path.join(B, 'mods', rel), 'rb').read()
    pf = 'patches/' + rel.replace('/', '__') + '.bsdiff'
    e = dict(rel=rel, md5=r['md5'], size=r['size'], dlc=r['dlc'], patch=pf, source=None, pc_also=None, mode='plain', aux=[])
    if r['source'] is None:                                   # file scritto dal port (MD5.txt): copiato com'e'
        pf = 'authored/' + rel.replace('/', '__'); e['patch'] = pf
        os.makedirs(os.path.join(OUT, 'authored'), exist_ok=True); open(os.path.join(OUT, pf), 'wb').write(tb)
        return e
    sb = entry_bytes(r['source'], dirs); e['source'] = dict(r['source'], md5=hashlib.md5(sb).hexdigest())
    pb = entry_bytes(r.get('pc_also'), dirs)
    if pb is not None: e['pc_also'] = dict(r['pc_also'], md5=hashlib.md5(pb).hexdigest()); e['aux'].append('pc')
    if r['source']['kind'] == 'xbox' and tb[:4] == b'!WAR' and sb[:4] == b'!WAR':
        q = image_source(r, tb, dirs)
        if q: e['aux'].append('img'); e['img'] = q
    new = tb
    if tb[:4] == b'CDRM' and sb[:4] == b'CDRM':
        raw = I.cdrm_decode(tb, 'le')
        if I.cdrm_encode(raw) == tb:
            e['mode'] = 'cdrm'; e['raw_md5'] = hashlib.md5(raw).hexdigest(); new = raw
            if r['source']['kind'] == 'xbox':
                e['aux'].insert(0, 'tex')
                xparts = I.drm_parts(I.cdrm_decode(sb, 'be'), 'be')[1]
                if CONV and any(t in I.CONV_TYPES for t, *_ in xparts): e['aux'].append('conv')
                if SWAP and any(t not in I.SWAP_SKIP and d for t, i, rl, d in xparts): e['aux'].append('swap')
    new = audio_entry(e, r, tb, new, sb, dirs)
    if mulconv_candidate(rel) and r['source']['kind'] == 'xbox':
        rec = audio_fill().xbox_mul_record(arcs(dirs), rel)
        if rec:
            xd = arcs(dirs)[rec[0]].read(rec[1], rec[2]); e['aux'].append('mulconv')
            e['mulconv'] = dict(archive=rec[0], name=rec[1], spec=rec[2], md5=hashlib.md5(xd).hexdigest())
    xb = None
    have = set()
    if e['mode'] == 'cdrm':
        have = PCC.parts_md5s(I.cdrm_decode(sb, 'be' if r['source']['kind'] == 'xbox' else 'le'),
                              'be' if r['source']['kind'] == 'xbox' else 'le')
        if pb is not None: have |= PCC.parts_md5s(I.cdrm_decode(pb, 'le'), 'le')
        if 'tex' in e['aux']: have |= tex_md5s(I.cdrm_decode(sb, 'be'))
        if 'conv' in e['aux']: have |= conv_md5s(I.cdrm_decode(sb, 'be'))
    if e['mode'] == 'cdrm' and r['source']['kind'] == 'xbox':
        idx = pc_index(pcidx) if pcidx else None; xraw = I.cdrm_decode(sb, 'be')
        if XTEX:
            q = xtex_plan(new, xraw, have, idx, dirs)
            if q: e['aux'].append('xtex'); e['xtex'] = q
        if SHD and any(t == 9 and d and d[0] == 1 for t, i, rl, d in I.drm_parts(xraw, 'be')[1]):
            port = [i for t, i, rl, d in I.drm_parts(new, 'le')[1] if t == 9 and d and hashlib.md5(d).digest() not in have
                    and not (idx is not None and idx.exact(hashlib.md5(d).digest()))]
            if port: e['aux'].append('shd')
    if pcidx and (e['mode'] == 'cdrm' or extra):              # PC-copy source: parts the user's PC archives already hold
        ps = PCC.plan(new if e['mode'] == 'cdrm' else None, have, pc_index(pcidx),
                      [PCC.locate(arcs(dirs), *x) for x in sorted(extra or (), key=lambda x: (x[0], x[1], x[2]))])
        if ps:
            e['aux'].append('pcsec'); e['pcsec'] = ps
            xb, why = I.pc_sections(e, arcs(dirs))               # the installer's own reader
            if xb is None: raise RuntimeError('%s: %s' % (rel, why))
    cb, why = I.conversions(e, arcs(dirs), sb)                # the installer's own conversions (menu images, sections)
    if cb is None: raise RuntimeError('%s: %s' % (rel, why))
    old = I.build_old(e, sb, pb, xb, cb); e['old_md5'] = hashlib.md5(old).hexdigest()
    if 'tex' in e['aux']: e['tex_md5'] = hashlib.md5(I.tex_aux(I.cdrm_decode(sb, 'be'))).hexdigest()   # diagnosi deriva numpy
    d = bsdiff4.diff(old, new)
    d, mv = BR.refine(old, new, d)                            # literal stretches the source holds -> copies (gate of #106)
    if mv: e['refined'] = mv
    if 'audio' in e['aux']:                                   # the patch gives the muted file; the installer adds the audio
        st = 'exact' if hashlib.md5(bsdiff4.patch(old, d)).hexdigest() == e['audio']['muted_md5'] else 'muted MD5 mismatch'
    else: chk, st = I.finish(e, bsdiff4.patch(old, d))
    if st != 'exact': raise RuntimeError('%s: verifica patch fallita (%s)' % (rel, st))
    with open(os.path.join(OUT, pf) + '.tmp', 'wb') as f: f.write(d)
    os.replace(os.path.join(OUT, pf) + '.tmp', os.path.join(OUT, pf))
    return e

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True); ap.add_argument('--sources')
    ap.add_argument('--exe', default=DEF_EXE); ap.add_argument('--exe-md5', default=DEF_EXE_MD5)
    ap.add_argument('--out'); ap.add_argument('--only', help='solo questi rel (virgola): prova parziale')
    ap.add_argument('--jobs', default='auto', help='worker processes, or auto (parallel.py: CPUs and free RAM; default)')
    ap.add_argument('--exe-source', default=EXE_SRC, help='Steamless output of the Steam tru.exe v1.1 (md5 %s)' % EXE_SRC_MD5)
    ap.add_argument('--pc', default=T + '/pc', help='PC game files (patch.000, bigfile.000)')
    ap.add_argument('--dlc', default=C.R, help='Xbox DLC folder (pack10.000, pack11.000 searched recursively)')
    ap.add_argument('--no-pc-copy', action='store_true', help='format 2 behaviour: no PC-copy sections (for comparisons only)')
    ap.add_argument('--no-conv', action='store_true', help='no install-time section conversions (meshes, animations; for comparisons only)')
    ap.add_argument('--no-audio', action='store_true', help='audio carried in the patches (for comparisons only); default: muted, '
                    'built by the installer with ffmpeg (TRU_FFMPEG or PATH, also for this builder)')
    ap.add_argument('--no-swap', action='store_true', help="no 'swap' source (Xbox sections in PC byte order; comparisons only)")
    ap.add_argument('--no-shd', action='store_true', help="no 'shd' source (Xbox pixel shaders translated; comparisons only)")
    ap.add_argument('--no-xtex', action='store_true', help="no 'xtex' source (textures from other Xbox DRMs / re-encoded; comparisons only)")
    ap.add_argument('--extra-parts', help='JSON {rel: [[archive, hash, spec, part, index(, size for part s)], ...]}: PC parts to add '
                    'to these files (build_release_kit.py writes PC byte ranges found by the PC-literal gate)')
    ap.add_argument('--update', action='store_true', help='with --only: replace these files in the existing OUT/manifest.json '
                    '(exe and other files kept)')
    a = ap.parse_args()
    if a.no_conv: os.environ['TRU_KIT_NO_CONV'] = '1'; globals()['CONV'] = False
    if a.no_audio: os.environ['TRU_KIT_NO_AUDIO'] = '1'; globals()['AUDIO'] = False
    for f, k in ((a.no_swap, 'SWAP'), (a.no_shd, 'SHD'), (a.no_xtex, 'XTEX')):
        if f: os.environ['TRU_KIT_NO_' + k] = '1'; globals()[k] = False
    B = M.resolve_baseline(a.baseline); name = os.path.basename(B).split('-')[0]
    SRCJ = a.sources or os.path.join(KIT, 'sources_%s.json' % name)
    if not os.path.isfile(SRCJ): sys.exit('manca %s: lanciare prima map_sources_kit.py --baseline %s' % (SRCJ, a.baseline))
    src = json.load(open(SRCJ))
    if src['baseline'] != os.path.basename(B): sys.exit('sources %s e\' di %s, non di %s' % (SRCJ, src['baseline'], os.path.basename(B)))
    OUT = a.out or os.path.join(KIT, 'out_' + name, 'kit'); os.makedirs(OUT + '/patches', exist_ok=True)
    pcidx = None
    if not a.no_pc_copy:                                       # built once here, read by the workers (game-derived: next to the kit)
        t1 = time.time(); pcidx = PCC.index(a.pc, os.path.dirname(os.path.abspath(OUT)))
        print('PC-copy index ready (%.0fs): %s' % (time.time() - t1, pcidx), flush=True)
    if XTEX:                                                   # read by the workers (os.environ is inherited)
        t1 = time.time(); os.environ['TRU_KIT_XTEX_INDEX'] = xbox_tex_index((a.pc, a.dlc), os.path.dirname(os.path.abspath(OUT)))
        print('Xbox texture index ready (%.0fs): %s' % (time.time() - t1, os.environ['TRU_KIT_XTEX_INDEX']), flush=True)
    rows = src['rows']
    back = sorted(r['rel'] for r in rows if r['rel'].lower() in M.PC_ORIGINAL)
    if back: sys.exit('STOP: %s must come from the PC archives of the player (map_sources_kit.PC_ORIGINAL), not from a patch' % ', '.join(back))
    if a.only: keep = set(a.only.split(',')); rows = [r for r in rows if r['rel'] in keep]
    if a.update and not a.only: sys.exit('--update needs --only')
    extra = json.load(open(a.extra_parts)) if a.extra_parts else {}
    man = dict(format=I.FORMAT, build=os.path.basename(B), files=[], exe=None,
               notes='Binary patches against the user\'s own files; no game data, no .bik. Built by build_patches_kit.py',
               pc_original=[{k: v for k, v in x.items() if k != 'baseline_md5'} for x in src.get('pc_original') or []])
    t0 = time.time(); todo = sorted(rows, key=lambda r: -r['size'])
    import parallel
    prof = os.path.join(os.path.dirname(os.path.abspath(OUT)), 'release_jobs.json')
    nj = parallel.jobs(a.jobs, 'patches', prof, largest=max((r['size'] for r in todo), default=None))
    for k, e in enumerate(parallel.run(work_cached, [(r, B, OUT, (a.pc, a.dlc), pcidx, extra.get(r['rel'])) for r in todo], nj, 'patches',
                                       prof, size=lambda j: j[0]['size'], adaptive=True)):
        man['files'].append(e)
        if k % 20 == 0: print(k, e['rel'], e['mode'], e['aux'], '%.0fs' % (time.time() - t0), flush=True)
    if a.update:                                               # second pass: the other files and the exe stay as they are
        old = json.load(open(OUT + '/manifest.json')); done = {e['rel'] for e in man['files']}
        if old.get('lang_variants') and 'lang_variants' not in man: man['lang_variants'] = old['lang_variants']
        man['files'] += [e for e in old['files'] if e['rel'] not in done and e['rel'].lower() not in M.PC_ORIGINAL]
        man['exe'] = old.get('exe')
    man['files'].sort(key=lambda e: e['rel'])
    man['pcsec_bytes'] = sum(p[2] for e in man['files'] for g in e.get('pcsec') or [] for p in g['parts'])
    lv = os.path.join(T, 'docs', 'data', 'lang_variants_md5.tsv')    # #142: the installer builds these; the kit has no bytes
    if AUDIO and os.path.isfile(lv):
        man['lang_variants'] = dict(list='docs/data/lang_variants_md5.tsv', md5=hashlib.md5(open(lv, 'rb').read()).hexdigest(),
                                    rows=sum(1 for ln in open(lv) if ln.strip() and not ln.startswith(('#', 'md5\t'))))
    print("PC-copy source: %d files, %d parts, %.1f MB read from the user's PC archives at install time" % (
        sum(1 for e in man['files'] if e.get('pcsec')), sum(len(g['parts']) for e in man['files'] for g in e.get('pcsec') or []),
        man['pcsec_bytes'] / 1e6), flush=True)
    if not a.update and (a.exe and not a.only or (a.only and 'tru.exe' in a.only)):
        tb = open(a.exe, 'rb').read(); sb = open(a.exe_source, 'rb').read()
        if hashlib.md5(tb).hexdigest() != a.exe_md5: sys.exit('exe %s: md5 %s != atteso %s' % (a.exe, hashlib.md5(tb).hexdigest(), a.exe_md5))
        if hashlib.md5(sb).hexdigest() != EXE_SRC_MD5: sys.exit('sorgente exe Steamless con md5 inatteso')
        d = bsdiff4.diff(sb, tb); assert bsdiff4.patch(sb, d) == tb
        open(os.path.join(OUT, 'patches/tru.exe.bsdiff'), 'wb').write(d)
        man['exe'] = dict(rel='tru.exe', md5=a.exe_md5, size=len(tb), patch='patches/tru.exe.bsdiff', name=os.path.basename(a.exe),
                          source=dict(file='tru.exe (Steamless-unpacked)', md5=EXE_SRC_MD5, size=len(sb), steam_md5=I.STEAM_EXE_MD5))
    json.dump(man, open(OUT + '/manifest.json', 'w'), indent=1)
    print('fatto', len(man['files']), 'file', '+ exe' if man['exe'] else '', '%.0fs' % (time.time() - t0), '->', OUT)

if __name__ == '__main__':
    main()
