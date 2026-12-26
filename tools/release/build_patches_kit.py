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
#  - the DTPs of the costume packs (pack1 / pack2 / pack20, DTPMASK_ARCHIVES): per u32 word one of four byte orders
#    (u32 swapped, u16 halves swapped, kept, the 'swapmix' guess) as a 2-bit mask ('dtpmask', dtpmask_plan; no game bytes):
#    only without docs/data/section_orders.json (--no-orders), the byte order table that holds the words of every DRM.
#  - 'layout' (tools/pc_layout.py): the installer lays out the whole finished DRM from these conversions and the PC sections; that DRM
#    and the PC sections are the source then, 'swap' is not made. The numbers of the PC: docs/data/section_numbers.json (--no-numbers); the words
#    the port changed: docs/data/section_fixes.json (--no-fixes); the vertex formats of the meshes: docs/data/vertex_formats.json.
#    The three section_*.json belong to one build (tools/release/section_<name>_build.py makes them); without them the rules work alone.
#  - the port's shader libraries as recipes ('shdr', shader_recipe.py): the instruction pools are the Xbox pixel shaders
#    translated, PC pixel shaders and, for a DRM with port vertex-shader libraries, its Xbox vertex shaders translated by the
#    installer ('xvs', work/ws/shader4/xenos2sm3_vs.py: the kit names them by number), every PC vertex shader and the shaders
#    of the DRM's own PC libraries (pc_entry_index); entry hashes by the port builders' prefix rules or the PC entry's.
#  - a DRM of the PC game that the title update also has (generalbank.drm):the title update's DRM, its sections in PC
#    byte order, its scripts and data tables also with the PC's numbers and pointers into the PC file, and its textures join the
#    source ('xdrm', xdrm_plan); TitleUpdate.000 is then required for that file.
#  - audio (issue #106 step 2, tools/audio_fill.py): a .mul with audio blocks and a DRM whose Wave sections come from its
#    Xbox DRM are patched to the baseline with that audio MUTED ('audio': md5 of the muted file, the Xbox record, the SNR
#    of the baseline per channel / Wave); the installer encodes the audio from the player's Xbox files with ffmpeg. The
#    bytes then match the baseline only where ffmpeg's XMA decoder gives the same PCM; the installer checks the rest.
#  - files in map_sources_kit.PC_ORIGINAL (issue #106 step 5) are not in the kit: the manifest lists them under 'pc_original'
#    and the installer checks the player's own copy.
#  - tru.exe: no patch and no exe bytes (format 4): the kit names only md5, size and profile; the installer makes the exe from the
#    player's own exe with docs/data/exe_patches.json + exe_range_recipe.json (tools/exe_from_catalogue.py ExeBook). Only an exe that
#    is no profile there gets a bsdiff4 patch, against the Steamless output (md5 56d1ce2d...), never against the encrypted Steam exe
#    (that patch would carry the code in clear). exe_plan() decides it before the long build.
#  - no .bik (the installer makes the end credits: scripts/credits_convert.py).
# Copia parametrizzata di ../../build_patches.py (l'originale non e' toccato). Le funzioni build_old/finish/pc_sections sono QUELLE dell'installatore.
# uso: python -I build_patches_kit.py --baseline B269_nativo --exe-md5 MD5 [--exe EXE --exe-source STEAMLESS_EXE] [--only a,b] [--jobs 3]
#      python -I build_patches_kit.py --exe-only --out KIT --exe-md5 MD5      only the exe entry of an existing kit, seconds, no baseline
import sys, os, json, hashlib, time, argparse, glob, struct
T =os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')).replace(os.sep, '/'); sys.path.insert(0, T + '/tools')   # repository root
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(KIT, 'scripts')); sys.path.insert(0, os.path.join(KIT, '..', 'scripts')); sys.path.insert(0, HERE)   # kit_B269/scripts oppure repo/scripts
import bsdiff4, trudev
import install_dlc as I
import convert_dlc as C
import map_sources_kit as M
import pc_copies as PCC
import bsdiff_refine as BR
import shader_recipe as SR

EXE_SRC_MD5 = '56d1ce2dffa62f16354063da2df44d5a'             # Steamless(tru.exe Steam v1.1)
ARC = None
PCIDX = None

def pc_index(path):
    global PCIDX
    if PCIDX is None: PCIDX = PCC.PCIndex(path)                    # written by main() before the workers start; memory-mapped
    return PCIDX

def arcs(dirs):
    """the kit's archives; also the optional Xbox files (scripts/install_dlc.py OPTIONAL_ARCHIVES: pack1 / pack2 under
    --dlc, TitleUpdate.000 from --xbox-tu) when they are there"""
    global ARC
    if ARC is None:
        ARC = {n: I.Archive(q, e) for n, q, e in M.archive_paths(*dirs)}
        for n in I.OPTIONAL_ARCHIVES:
            d = os.environ.get('TRU_KIT_XBOX_TU') if n == 'TitleUpdate.000' else dirs[1]
            q = I.find_file(d, n) if d and os.path.isdir(d) else (d if d and os.path.basename(d).lower() == n.lower() else None)
            if q: ARC[n] = I.Archive(q, 'be')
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
SWAPTYP = not os.environ.get('TRU_KIT_NO_SWAPTYP')             # --no-swaptyp: 'swapmix' as before (comparisons, or a kit an older installer reads)
FIELDTYP = SWAPTYP and not os.environ.get('TRU_KIT_NO_FIELDTYP')      # --no-fieldtyp: 'swaptyp' as before (the same reasons)
TABLES = {k: os.path.isfile('%s/docs/data/section_%s.json' % (T, k)) for k in ('orders', 'numbers', 'fixes')}   # made for one build by
                                                               # section_<k>_build.py; a repository without them: the rules alone
ORDERS = FIELDTYP and TABLES['orders'] and not os.environ.get('TRU_KIT_NO_ORDERS')     # --no-orders: 'fieldtyp' with the rules alone
DTPMASK = not os.environ.get('TRU_KIT_NO_DTPMASK')             # --no-dtpmask: comparisons only; not used with ORDERS, that table holds these words too
LAYOUT = FIELDTYP and not os.environ.get('TRU_KIT_NO_LAYOUT')  # --no-layout: the pieces alone, as an older installer builds them
NUMBERS = LAYOUT and TABLES['numbers'] and not os.environ.get('TRU_KIT_NO_NUMBERS')    # --no-numbers: 'layout' with the rules alone
FIXES = NUMBERS and TABLES['fixes'] and not os.environ.get('TRU_KIT_NO_FIXES')         # --no-fixes: 'layout' without the changed words
MUSCONV = not os.environ.get('TRU_KIT_NO_MUSCONV')             # --no-musconv: comparisons, or a kit an older installer reads
SHD = not os.environ.get('TRU_KIT_NO_SHD')
XTEX = not os.environ.get('TRU_KIT_NO_XTEX')
LOC = not os.environ.get('TRU_KIT_NO_LOC')
PCSHD = not os.environ.get('TRU_KIT_NO_PCSHD')
PCSHD_K = 3                                                    # donors per shader of a port library
SHDR = not os.environ.get('TRU_KIT_NO_SHDR')
XVS = not os.environ.get('TRU_KIT_NO_XVS')                     # --no-xvs: comparisons, or a kit an older installer reads
SHDR_K = 6                                                     # PC shaders per port shader offered to the 'shdr' recipes
CACHE_VER = 4                                                  # bump when work() writes other bytes for the same inputs
DTPMASK_ARCHIVES = ('pack1.000', 'pack2.000', 'pack20.000')    # 'dtpmask': the costume packs (their DTPs: learned word classes)
_AF = []


def audio_fill():
    if not _AF:
        import audio_fill as AF
        _AF.append(AF)
    return _AF[0]


def orders_md5():
    """md5 of the byte order table docs/data/section_orders.json as the installer reads it; the file must be there (--no-orders: without)"""
    if 'orders' not in _PS: _PS['orders'] = I.repo_tool('section_orders').Orders().md5
    return _PS['orders']


def numbers_md5():
    """md5 of the number table docs/data/section_numbers.json as the installer reads it; the file must be there (--no-numbers: without)"""
    if 'numbers' not in _PS: _PS['numbers'] = I.repo_tool('section_numbers').Numbers().md5
    return _PS['numbers']


def fixes_md5():
    """md5 of the table docs/data/section_fixes.json as the installer reads it; the file must be there (--no-fixes: without)"""
    if 'fixes' not in _PS: _PS['fixes'] = I.repo_tool('section_fixes').Fixes().md5
    return _PS['fixes']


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
    if audio_candidate(r['rel'], B): k.append(['audio', 5 if r['rel'].lower().endswith('.drm') else 2])          # only these keys change: the other cached patches stay valid
    if mulconv_candidate(r['rel']): k.append(['mulconv', 1])
    if music_file(r['rel']): k.append(['musconv', 1, MUSCONV])
    if r['rel'].lower().endswith('.drm'): k.append(['swap-shd-xtex', 2, SWAP, SHD, XTEX, 'pcshd', 1, PCSHD, PCSHD_K, 'swaptyp', 1, SWAPTYP, 'fieldtyp', 3, FIELDTYP, 'swapmix', 2, 'pcsec-heads', 2, 'pcshd-ab', 1, 'shdr', 7, SR.PMASK, SR.WMASK, SHDR, SHDR_K, XVS])
    if r['rel'].lower().endswith('.drm') and (r['source'] or {}).get('archive') in DTPMASK_ARCHIVES: k.append(['dtpmask', 1, SWAP, DTPMASK and not ORDERS])
    if r['rel'].lower().endswith('.drm') and ORDERS: k.append(['orders', orders_md5()])
    if r['rel'].lower().endswith('.drm') and LAYOUT: k.append(['layout', 2, NUMBERS and numbers_md5(), FIXES and fixes_md5()])
    if r['rel'].lower().endswith('.drm') and CONV: k.append(['formats', 1, formats_md5()])
    if r['rel'].lower().endswith('.drm') and r['source'] and r['source']['kind'] == 'pc':
        k.append(['xdrm', 3, SWAP, 'TitleUpdate.000' in arcs(dirs), NUMBERS and numbers_md5()])
    opt = sorted(n for n in I.OPTIONAL_ARCHIVES if n in arcs(dirs))      # optional Xbox files found (other sources, other bytes)
    if r['rel'].lower().startswith('local/locals.bin_'): k.append(['loc', 3, LOC, opt])
    elif r['source'] and r['source']['kind'] == 'pc' and not r['rel'].lower().endswith('.drm'): k.append(['xraw', 2, LOC, opt])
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


def formats_md5():
    """md5 of the table docs/data/vertex_formats.json as the installer reads it; the file must be there"""
    if 'formats' not in _PS: _PS['formats'] = I.repo_tool('vertex_formats').load()['md5']
    return _PS['formats']


def conv_md5s(e, raw_be, dirs):
    """md5 digests of the sections section_aux converts for a kit entry (data and relocation table, as it appends them)"""
    MC, TC, CG = I.converters(); out = set(); formats, why = I.vertex_formats(e, arcs(dirs))
    if why: raise RuntimeError(why)
    MC._DECL = formats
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
    """{'sid': {texture section id: [[archive, entry hash, spec], ...]}, 'conv': {md5 of its tex_convert output: [archive,
    entry hash, spec, section id]}} of every DRM in the kit's Xbox packs (pack11 first), as a JSON file in cache_dir
    (game-derived metadata, next to the kit), reused while the packs' sizes and mtimes match"""
    import tex_convert as TC
    packs = [(n, q) for n, q, e in M.archive_paths(*dirs) if e == 'be']
    key = hashlib.md5(json.dumps([(n, os.path.getsize(q), int(os.path.getmtime(q))) for n, q in packs]).encode()).hexdigest()[:16]
    out = os.path.join(cache_dir, 'xbox_tex2_%s.json' % key)
    if os.path.isfile(out): return out
    idx = {}; conv = {}
    for n, q in packs:
        a = arcs(dirs)[n]
        for h in sorted(a.idx):
            for rr in a.idx[h]:
                d = a.read_hash(h, rr['spec'])
                if d is None or d[:4] != b'CDRM': continue
                try: secs = I.drm_parts(I.cdrm_decode(d, 'be'), 'be')[1]
                except Exception: continue
                for typ, sid, rl, data in secs:
                    if typ != 5 or not data: continue
                    idx.setdefault(str(sid), []).append([n, h, rr['spec']])
                    try: conv.setdefault(hashlib.md5(TC.convert(data)).hexdigest(), [n, h, rr['spec'], sid])
                    except Exception: pass
    with open(out + '.tmp', 'w') as f: json.dump(dict(sid=idx, conv=conv), f)
    os.replace(out + '.tmp', out)
    return out


_XT = {}


def _shingles(np, b):
    """hashes of every 4-token (16-byte) window of an SM3 token stream"""
    a = np.frombuffer(b[:len(b) // 4 * 4], np.uint32).astype(np.uint64)
    if len(a) < 4: return np.zeros(0, np.uint64)
    return (a[:-3] * np.uint64(0x9E3779B97F4A7C15) ^ a[1:-2] * np.uint64(0xC2B2AE3D27D4EB4F)
            ^ a[2:-1] * np.uint64(0x165667B19E3779F9) ^ a[3:] * np.uint64(0x27D4EB2F165667C5))


def pc_shader_index(pc_dir, cache_dir):
    """'pcshd' donors: every pixel shader blob of the player's PC archives (patch.000 first, then bigfile.000; the first
    location of each blob), with the 4-token shingles of each, as a folder in cache_dir (game-derived, next to the kit,
    never published): loc.json [[archive, entry hash, spec, section id, entry offset, md5]], h.npy / b.npy (sorted
    shingle hashes and their blob index). Reused while the archives' sizes and mtimes match."""
    import numpy as np, shaderlib as SL
    arcs_ = [(n, os.path.join(pc_dir, n)) for n in ('patch.000', 'bigfile.000')]
    key = hashlib.md5(json.dumps([(n, os.path.getsize(q), int(os.path.getmtime(q))) for n, q in arcs_]).encode()).hexdigest()[:16]
    out = os.path.join(cache_dir, 'pcshd_%s' % key)
    if os.path.isfile(os.path.join(out, 'loc.json')): return out
    loc, seen, H, Bx = [], set(), [], []
    for n, q in arcs_:
        a = I.Archive(q, 'le')
        for h in sorted(a.idx):
            for rr in a.idx[h]:
                try: d = a.read_hash(h, rr['spec'])
                except Exception: continue
                if d is None or d[:4] != b'CDRM': continue
                try: parts = I.drm_parts(I.cdrm_decode(d, 'le'), 'le')[1]
                except Exception: continue
                for typ, sid, rl, data in parts:
                    if typ != 9 or not data or data[0] != 1: continue
                    try: lib = SL.parse(data, 'le')
                    except Exception: continue
                    for o, en in sorted(lib['entries'].items()):
                        m = hashlib.md5(en['blob']).hexdigest()
                        if m in seen: continue
                        seen.add(m); sh = np.unique(_shingles(np, en['blob']))
                        H.append(sh); Bx.append(np.full(len(sh), len(loc), np.int32)); loc.append([n, h, rr['spec'], sid, o, m])
    H = np.concatenate(H); Bx = np.concatenate(Bx); o = np.argsort(H, kind='stable')
    os.makedirs(out + '.tmp', exist_ok=True)
    np.save(os.path.join(out + '.tmp', 'h.npy'), H[o]); np.save(os.path.join(out + '.tmp', 'b.npy'), Bx[o])
    json.dump(loc, open(os.path.join(out + '.tmp', 'loc.json'), 'w'))
    os.replace(out + '.tmp', out)
    return out


def entry_keys(b):
    """the keys of a PC shader entry in pc_entry_index: md5 of its blob, and of the blob cut after its end token"""
    out = [hashlib.md5(b).hexdigest()]
    try: cut = b[:4 * (I.sm3_instrs(b)[2] + 1)]
    except struct.error: cut = b
    if cut != b: out.append(hashlib.md5(cut).hexdigest())
    return out


def pc_entry_index(pc_dir, cache_dir):
    """'shdr' vertex-shader pools and entry hashes: every shader-library entry of the player's PC archives (patch.000
    first, then bigfile.000), as a folder in cache_dir (game-derived, next to the kit, never published): vs.json = the
    rows of every distinct vertex shader (first location; rows as in pc_shader_list), vs.bin = their blobs (for the
    workers of this builder), ent.json = {md5 of an entry's blob, and of the blob cut after its end token (the port kept
    the PC hash of shaders it cut, CST.trim): {entry hash: row}}. Reused while the archives' sizes and mtimes match."""
    import shaderlib as SL
    arcs_ = [(n, os.path.join(pc_dir, n)) for n in ('patch.000', 'bigfile.000')]
    key = hashlib.md5(json.dumps([(n, os.path.getsize(q), int(os.path.getmtime(q))) for n, q in arcs_]).encode()).hexdigest()[:16]
    out = os.path.join(cache_dir, 'pcent_%s' % key)
    if os.path.isfile(os.path.join(out, 'ent.json')): return out
    vs, seen, blobs, ent = [], set(), bytearray(), {}
    for n, q in arcs_:
        a = I.Archive(q, 'le')
        for h in sorted(a.idx):
            for rr in a.idx[h]:
                try: d = a.read_hash(h, rr['spec'])
                except Exception: continue
                if d is None or d[:4] != b'CDRM': continue
                try: parts = I.drm_parts(I.cdrm_decode(d, 'le'), 'le')[1]
                except Exception: continue
                for typ, sid, rl, data in parts:
                    if typ != 9 or not data: continue
                    try: lib = SL.parse(data, 'le')
                    except Exception: continue
                    for o, en in sorted(lib['entries'].items()):
                        b = bytes(en['blob']); m = hashlib.md5(b).hexdigest(); row = [n, h, rr['spec'], sid, o, m]
                        for k in entry_keys(b): ent.setdefault(k, {}).setdefault(bytes(en['hash']).hex(), row)
                        if data[0] != 0 or m in seen: continue
                        seen.add(m); vs.append(row); blobs += struct.pack('<I', len(b)) + b
    os.makedirs(out + '.tmp', exist_ok=True)
    with open(os.path.join(out + '.tmp', 'vs.bin'), 'wb') as f: f.write(blobs)
    with open(os.path.join(out + '.tmp', 'vs.json'), 'w') as f: json.dump(vs, f)
    with open(os.path.join(out + '.tmp', 'ent.json'), 'w') as f: json.dump(ent, f)
    os.replace(out + '.tmp', out)
    return out


_PS = {}


def pc_entries():
    """(vertex-shader rows, their blobs, entry index) of pc_entry_index, loaded once per worker"""
    if 'ent' not in _PS:
        d = os.environ['TRU_KIT_PCENT_INDEX']; raw = open(os.path.join(d, 'vs.bin'), 'rb').read(); vb = []; p = 0
        while p < len(raw):
            n = struct.unpack_from('<I', raw, p)[0]; vb.append(raw[p + 4:p + 4 + n]); p += 4 + n
        _PS.update(vrows=json.load(open(os.path.join(d, 'vs.json'))), vblobs=vb, ent=json.load(open(os.path.join(d, 'ent.json'))))
    return _PS['vrows'], _PS['vblobs'], _PS['ent']


def pc_entry_hash(blob, h):
    """the row of a PC shader entry whose blob (or blob cut after its end token) is blob and whose hash is h, or None"""
    return pc_entries()[2].get(hashlib.md5(blob).hexdigest(), {}).get(h.hex())


def own_shaders(raw_le, port):
    """(rows, blobs) of the shaders of the DRM's own non-port libraries that the player's PC archives hold (the PC
    copies the port kept next to its translations; pools of the 'shdr' vertex-shader recipes), in file order"""
    import shaderlib as SL
    ent = pc_entries()[2]; rows, blobs = [], []
    for typ, sid, rl, data in I.drm_parts(raw_le, 'le')[1]:
        if typ != 9 or sid in port or not data: continue
        try: lib = SL.parse(data, 'le')
        except Exception: continue
        for o, en in sorted(lib['entries'].items()):
            b = bytes(en['blob']); m = hashlib.md5(b).hexdigest()
            row = next((r for r in ent.get(m, {}).values() if r[5] == m), None)
            if row: rows.append(row); blobs.append(b)
    return rows, blobs


def pc_instr_index():
    """shader_recipe.pc_instr_index over every PC pixel shader of the 'pcshd' index, as instr_<key masks>.json in its folder
    (made once, by the first worker that needs it; game-derived metadata next to the kit, never published)"""
    if 'instr' not in _PS:
        d = os.environ['TRU_KIT_PCSHD_INDEX']; p = os.path.join(d, 'instr_%08x_%08x.json' % (SR.PMASK, SR.WMASK))
        if not os.path.isfile(p):
            if 'loc' not in _PS: _PS['loc'] = json.load(open(os.path.join(d, 'loc.json')))
            blobs, why = I.pc_shader_list(_PS['loc'], arcs((os.environ['TRU_KIT_PC'], os.environ['TRU_KIT_DLC'])))
            if blobs is None: raise RuntimeError(why)
            with open(p + '.%d.tmp' % os.getpid(), 'w') as f: json.dump(SR.pc_instr_index(blobs), f)
            os.replace(p + '.%d.tmp' % os.getpid(), p)
        _PS['instr'] = json.load(open(p))
        if 'loc' not in _PS: _PS['loc'] = json.load(open(os.path.join(d, 'loc.json')))
    return _PS['instr']


def pcshd_plan(raw_le, sids, k=None):
    """'pcshd' list for one DRM: for every shader of the port libraries sids of the baseline DRM, the PCSHD_K PC pixel
    shaders sharing the most 4-token windows with it (windows found in more than 200 PC shaders skipped), in archive
    order so that the installer decompresses each PC DRM once"""
    import numpy as np, collections, shaderlib as SL
    if 'h' not in _PS:
        d = os.environ['TRU_KIT_PCSHD_INDEX']
        _PS.update(h=np.load(os.path.join(d, 'h.npy'), mmap_mode='r'), b=np.load(os.path.join(d, 'b.npy'), mmap_mode='r'),
                   loc=json.load(open(os.path.join(d, 'loc.json'))))
    H, Bx = _PS['h'], _PS['b']; pick = []
    for typ, sid, rl, data in I.drm_parts(raw_le, 'le')[1]:
        if typ != 9 or sid not in sids: continue
        for o, en in sorted(SL.parse(data, 'le')['entries'].items()):
            sh = np.unique(_shingles(np, en['blob']))
            lo = np.searchsorted(H, sh, 'left'); hi = np.searchsorted(H, sh, 'right')
            c = collections.Counter()
            for a, z in zip(lo.tolist(), hi.tolist()):
                if 0 < z - a <= 200: c.update(Bx[a:z].tolist())
            pick += [i for i, n in c.most_common(k or PCSHD_K)]
    pick = list(dict.fromkeys(pick))
    return sorted((_PS['loc'][i] for i in pick), key=lambda q: (q[0] != 'patch.000', q[1], q[2], q[3], q[4]))


def xtex_plan(raw_le, raw_be, have, idx, dirs):
    """'xtex' list for one DRM: every texture section of the baseline that the source does not give (have: md5 digests
    of the source parts and conversions; idx: the PC index or None) and that one conversion gives byte for byte: the
    same id in the source DRM re-encoded (op 'luma', tools/web_cutout.py), the same id in another DRM of the Xbox
    packs converted (op 'tex') or re-encoded, or any Xbox texture whose conversion is the section (op 'tex' with xsid:
    a texture the port renumbered)"""
    import tex_convert as TC
    if 'idx' not in _XT:
        j = json.load(open(os.environ['TRU_KIT_XTEX_INDEX'])) if os.environ.get('TRU_KIT_XTEX_INDEX') else {}
        _XT['idx'] = j.get('sid', {}); _XT['conv'] = j.get('conv', {})
    out = []
    for typ, sid, rl, data in I.drm_parts(raw_le, 'le')[1]:
        if typ != 5 or not data: continue
        h = hashlib.md5(data).digest()
        if h in have or (idx is not None and idx.exact(h)): continue
        c = _XT['conv'].get(h.hex())
        if c is not None and c[3] != sid:                     # renumbered: checked byte for byte like the others
            k = tuple(c[:3])
            if _XT.get('key') != k:
                b = arcs(dirs)[c[0]].read_hash(c[1], c[2]); _XT.update(key=k, raw=I.cdrm_decode(b, 'be'), md5=hashlib.md5(b).hexdigest())
            x = next((d for t, i, d in I.drm_sections(_XT['raw'], 'be') if t == 5 and i == c[3]), None)
            if x is not None and TC.convert(x) == data:
                out.append(dict(sid=sid, op='tex', xsid=c[3], archive=c[0], hash=c[1], spec=c[2], md5=_XT['md5'])); have.add(h); continue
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


def dtpmask_plan(raw_le, raw_be):
    """'dtpmask' entry for one costume DRM (scripts/install_dlc.py dtpmask_aux): every DTP section (type 7) of the baseline
    whose Xbox section at the same index is a DTP of the same size; per u32 word the first of the four forms that gives
    the baseline word (the 'swapmix' guess first, then u32 swapped, u16 halves, kept; a word no form gives keeps the
    guess and stays for the patch). Sections the guess gives entirely are not listed. Returns the entry or None."""
    import base64, zlib, numpy as np
    xp = I.drm_parts(raw_be, 'be')[1]; secs = []; cls = []
    for k, (t, sid, rl, data) in enumerate(I.drm_parts(raw_le, 'le')[1]):
        if t != 7 or k >= len(xp) or xp[k][0] != 7 or len(xp[k][3]) != len(data) or not data or len(data) % 4: continue
        pw = np.frombuffer(data, '<u4').astype(np.uint32)
        be, h, w, guess = I.dtp_words(np.frombuffer(xp[k][3], '<u4'))
        c = np.full(len(pw), 3, np.uint8)
        for f, form in ((2, w), (1, h), (0, be), (3, guess)): c[pw == form] = f     # later forms win: guess, u32, u16, kept
        if (c == 3).all(): continue
        secs.append(k); cls.append(c)
    if not secs: return None
    c = np.concatenate(cls)
    m = np.packbits(np.stack([c >> 1, c & 1], 1).reshape(-1)).tobytes()
    return dict(secs=secs, words=int(len(c)), mask=base64.b64encode(zlib.compress(m, 9)).decode(), md5=hashlib.md5(m).hexdigest())


def wrong_bytes(a, b):
    """bytes in which b is another than a, a missing or surplus byte counted too"""
    import numpy as np
    n = min(len(a), len(b))
    return 0 if a == b else int((np.frombuffer(a, np.uint8, n) != np.frombuffer(b, np.uint8, n)).sum()) + abs(len(a) - len(b))


CONVERSIONS = (-1, -2, -3)                    # pc_layout.CONVERTED, PLAIN, NARROW


def layout_take(new, raw_be, laid, copies):
    """'take' of a 'layout' file (scripts/install_dlc.py layout_aux): [[section of the Xbox DRM raw_be, n]] where not the usual one
    (pc_layout.Copies.usual) but the n-th PC section at hand, or one of the CONVERSIONS, is nearest to the finished DRM new. laid: per
    conversion the DRM laid out with it alone. PC sections of the same type and size (a data table also without the trailer of the
    DLC); with another number only the very same bytes or a data table / script (a material would name other shader libraries)"""
    keep = laid_sections(raw_be); near = {}; take = []; L = I.pc_layout()
    for n, (row, rel, data, rows) in enumerate(copies.listed): near.setdefault((row[1], row[0]), []).append(n)
    for k, want, have, *less in zip(keep, *(I.drm_parts(q, 'le')[1] for q in (new, *laid))):
        def wrong(n):
            return wrong_bytes((have, *less)[-1 - n][3] if n < 0 else copies.in_place(n, have[0], have[3]) or copies.listed[n][2], want[3])
        usual = copies.usual(have[0], have[1], have[3]); first = copies.first.get((have[0], have[1])); size = len(want[3])
        best = {n: wrong(n) for n in {-1, usual} | {n for n, q in zip(CONVERSIONS[1:], less) if q[3] != have[3]}}
        for n in near.get((want[0], size), []) + near.get((L.DATA, size - L.TRAILER), []) * (want[0] == L.DATA) if min(best.values()) else ():
            if n == first or not wrong(n) or want[0] in (L.DATA, L.SCRIPT): best[n] = wrong(n)
        pick = min(best, key=lambda n: (best[n], n != usual, n))
        if pick != usual: take.append([k, pick])
    return take


def layout_plan(e, raw_be, new, pieces):
    """layout_take() for one kit entry, from the pieces its conversions made"""
    laid = []
    for n in CONVERSIONS:
        b, why = I.layout_aux(dict(layout=dict(e['layout'], take=[(k, n) for k in laid_sections(raw_be)])), raw_be, pieces)
        if b is None: raise RuntimeError('%s: %s' % (e['rel'], why))
        laid.append(b)
    return layout_take(new, raw_be, laid, pieces.copies)


def laid_sections(raw_be):
    """indexes of the sections of an Xbox DRM that stay in the finished one: all but the shader libraries"""
    return [k for k, p in enumerate(I.drm_parts(raw_be, 'be')[1]) if p[0] != 9]


def xdrm_plan(name, dirs):
    """'xdrm' entry (scripts/install_dlc.py xdrm_aux) for a DRM of the PC game: the Xbox DRM of that name in the title
    update (the port took scripts, data tables and textures of the title update's generalbank), or None. Required by the
    installer for this file (no fallback: without it the patch would carry those sections literally)."""
    a = arcs(dirs).get('TitleUpdate.000')
    b = a.read(name, 0xffffffff) if a else None
    if b is None or b[:4] != b'CDRM': return None
    return dict(archive='TitleUpdate.000', name=name, spec=0xffffffff, md5=hashlib.md5(b).hexdigest(), **(dict(numbers=numbers_md5()) if NUMBERS else {}))


LOC_SPEC = {'001': 0xfffff7e1, '002': 0xfffff7e2, '004': 0xfffff7e4, '008': 0xfffff7e8, '016': 0xfffff7f0, '032': 0xffffffe0}
# tools/locals.py unwrap_descriptions (PC 456 / 457): every line break of the Xbox string becomes a blank. As a 'loc'
# row that is loc_wrap with rewrap and a width no string reaches (scripts/install_dlc.py: no wrap, the breaks joined),
# so an installer that reads 'loc' today rebuilds it unchanged
LOC_UNWRAP = 65535


def loc_plan(rel, tb, dirs):
    """'loc' entry for local/locals.bin_NNN (issue #106): every string of the baseline table that differs from the
    player's PC table of that language is looked up in the Xbox packs' tables of the same language (pack11 first, then
    pack10, then another id of the PC table), as it is or word-wrapped (tools/locals_wrap_desc.py widths 20..120, with
    and without rewrap; or its line breaks joined, LOC_UNWRAP); one button picture is named by its number (I.LOC_SIGN);
    the zero offsets as a difference to the PC table;
    strings a later rule re-pointed to the end of the file (tools/locals.py rule_dir) as 'append'. Returns the entry or
    None; the caller checks the result byte for byte (a string found nowhere stays for the patch)."""
    sfx = rel.rsplit('_', 1)[-1]
    if not rel.lower().startswith('local/locals.bin_') or sfx not in LOC_SPEC: return None
    spec = LOC_SPEC[sfx]; A = arcs(dirs); tabs = {}; meta = {}
    for an in ('patch.000', 'pack11.000', 'pack10.000', 'pack1.000', 'pack2.000'):
        if an not in A: continue
        kind = 'pc' if an == 'patch.000' else 'xbox'
        b = A[an].read(I.LOC_NAME[kind], spec)
        if b is None: continue
        tabs[an] = I.loc_parse(I.cdrm_decode(b, 'le' if kind == 'pc' else 'be'), 'le' if kind == 'pc' else 'be')
        meta[an] = dict(archive=an, spec=spec, md5=hashlib.md5(b).hexdigest())
    if 'patch.000' not in tabs: return None
    lang, st, offs = I.loc_parse(tb, 'le'); plang, pc, poffs = tabs['patch.000']
    if lang != plang: return None
    xs = [an for an in ('pack11.000', 'pack10.000', 'pack1.000', 'pack2.000') if an in tabs]
    exact = {}; flat = {}
    for an in [x for x in reversed(xs) if x in I.OPTIONAL_ARCHIVES] + ['patch.000'] + [x for x in reversed(xs) if x not in I.OPTIONAL_ARCHIVES]:
        # pack11 wins, then pack10, then the PC table's other ids, then the optional pack1 / pack2
        for x, v in enumerate(tabs[an][1]):
            exact[v] = (an, x); flat.setdefault(an, {}).setdefault(v.replace(b'\n', b' ').strip(), x)   # wrap drops end blanks
    def source(v):
        if v in exact: return list(exact[v]) + [0, False]
        for an in xs:
            x = flat.get(an, {}).get(v.replace(b'\n', b' ').strip())
            if x is None: continue
            for w in range(20, 121):
                for rw in (False, True):
                    if I.loc_wrap(tabs[an][1][x], w, rw) == v: return [an, x, w, rw]
            if I.loc_wrap(tabs[an][1][x], LOC_UNWRAP, True) == v: return [an, x, LOC_UNWRAP, True]
        return next(([I.LOC_SIGN, n, 0, False] for n in I.LOC_SIGNS if chr(n).encode('utf-8') == v), None)
    # ids a later rule_dir step re-pointed: in offset order after the highest id, ascending; their first string is the
    # one left unreferenced at their place in the write_pc body
    first = sorted((o, i) for i, o in enumerate(offs) if o and offs.index(o) == i)
    seq = [i for o, i in first]; app = seq[seq.index(max(seq)) + 1:]
    if app != sorted(app): return None
    st0 = list(st)
    if app:
        end = offs[app[0]]; body = []; p = 8 + 4 * len(st)
        while p < end:
            z = tb.index(b'\0', p); body.append((p, tb[p:z])); p = z + 1
        ref = set(offs); cur = 0; seen = set(); A = set(app)
        for i in range(len(st)):
            if offs[i] == 0: continue
            if i in A:
                if cur < len(body) and body[cur][0] not in ref:
                    st0[i] = body[cur][1]; seen.add(st0[i]); cur += 1
                    continue
                return None                                     # its first string was shared: not known
            if st0[i] in seen: continue
            if cur >= len(body) or body[cur][1] != st0[i]: return None
            seen.add(st0[i]); cur += 1
    ids = []
    for i, v in enumerate(st0):
        if offs[i] == 0 or (i < len(pc) and v == pc[i]): continue
        h = source(v)
        if h: ids.append([i] + h)
    append = []
    for i in app:
        h = source(st[i])
        if h: append.append([i] + h)                            # else the patch carries it
    pz = {i for i, o in enumerate(poffs) if o == 0}; bz = {i for i, o in enumerate(offs) if o == 0}
    used = {r[1] for r in ids + append} - {I.LOC_SIGN}
    return dict(pc=meta['patch.000'], packs={an: meta[an] for an in sorted(used)}, n=len(st),
                zero_add=sorted(bz - pz), zero_del=sorted(pz - bz), ids=ids, append=append)


PAD_DONOR = 'long_vol3_bridgecollapse'                        # the PC rumble entry the port's own DLC entry copies


def pad_fallback_plan(pc, tb):
    """'fallback' of padshocklib.tfb (scripts/install_dlc.py pad_fallback): the entry the baseline adds to the player's PC
    file (dlc1_adren_bridge, from the Xbox title update) replaced by a copy of the PC entry PAD_DONOR under its name.
    Checked first: the baseline is the PC file plus that entry in the same layout (pad_build)"""
    ver, pe = I.pad_entries(pc); bver, be = I.pad_entries(tb)
    add = [x for x in be if x[0] not in dict(pe)]
    if len(add) != 1 or I.pad_build(ver, pe + add) != tb: raise RuntimeError('padshocklib.tfb: not the PC file plus one entry')
    q = dict(kind='pad', needs=['TitleUpdate.000'], donor=PAD_DONOR, name=add[0][0].decode())
    q['md5'] = hashlib.md5(I.pad_fallback(q, pc)).hexdigest()
    return q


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
    """a .mul: its converted silent container joins the patch source ('mulconv': the block heads of the audio stream, the
    cinematic blocks of a cutscene)"""
    return AUDIO and rel.lower().endswith('.mul')


def music_file(rel):
    """a track's control file (.mus) or its test samples (.sam)"""
    return rel.lower().startswith('music/') and rel.lower().endswith(('.mus', '.sam'))


def base_track(ext, dirs):
    """the base game track's .mus / .sam in the player's PC archive: {archive, name, spec, md5}"""
    import mus_convert as MU
    q = dict(archive='bigfile.000', name=MU.pc_name(ext), spec=0xffffffff); b = entry_bytes(q, dirs)
    if b is None: raise RuntimeError('%s is not in %s' % (q['name'], q['archive']))
    return dict(q, md5=hashlib.md5(b).hexdigest())


def musconv_entry(rel, dirs):
    """'musconv' of a .mus: the Xbox stream of the same track (chosen like the audio of its .mul) and the PC base track"""
    rec = audio_fill().xbox_mul_record(arcs(dirs), rel[:-4] + '.mul')
    if rec is None: raise RuntimeError('%s: no Xbox stream of this track' % rel)
    q = dict(zip(('archive', 'name', 'spec'), rec))
    return dict(mul=dict(q, md5=hashlib.md5(entry_bytes(q, dirs)).hexdigest()), pc=base_track('mus', dirs))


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
        muted = AF.mute_waves(new, pairs, 2)                   # mute 2: the FSB4 / sample header too (no sample names in the kit)
        pw = AF.waves(new, 'le')
        e['aux'].append('audio')
        e['audio'] = dict(kind='wave', muted_md5=hashlib.md5(muted).hexdigest(), waves=pairs, stats=st, mute=2,
                          hdr=[AF.wave_header_md5(pw[k]['data']) for k, xk, ref in pairs])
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
    music = MUSCONV and music_file(rel) and r['source']['kind'] == 'xbox'
    if music and rel.lower().endswith('.sam') and not r.get('pc_also'): r = dict(r, pc_also=base_track('sam', dirs))   # the same file on the PC
    pb = entry_bytes(r.get('pc_also'), dirs)
    if pb is not None: e['pc_also'] = dict(r['pc_also'], md5=hashlib.md5(pb).hexdigest()); e['aux'].append('pc')
    if r['source']['kind'] == 'xbox' and tb[:4] == b'!WAR' and sb[:4] == b'!WAR':
        q = image_source(r, tb, dirs)
        if q: e['aux'].append('img'); e['img'] = q
    if LOC and r['source']['kind'] == 'pc':
        q = loc_plan(rel, tb, dirs)
        if q:
            b, why = I.loc_build(dict(e, loc=q), arcs(dirs))
            if b is not None:
                e['aux'].append('loc'); e['loc'] = q; e['loc_exact'] = b == tb
                need = sorted(set(q['packs']) & set(I.OPTIONAL_ARCHIVES))
                if need:                                       # without them: the rows left out (install_dlc.fallback)
                    fb, why = I.loc_build(e, arcs(dirs), skip=set(need))
                    if fb is None: raise RuntimeError('%s: fallback: %s' % (rel, why))
                    ids = {x[0] for x in q['ids'] + q['append'] if x[1] in need}   # the fallback has no patch: it may differ
                    fs, bs = I.loc_parse(fb, 'le')[1], I.loc_parse(tb, 'le')[1]     # from the baseline in these ids only
                    bad = [i for i in range(len(bs)) if fs[i] != bs[i] and i not in ids]
                    if bad: raise RuntimeError('%s: fallback differs from the baseline in ids %s (not from optional sources)' % (rel, bad[:10]))
                    e['fallback'] = dict(kind='loc', needs=need, md5=hashlib.md5(fb).hexdigest())
    if LOC and r['source']['kind'] == 'pc' and tb[:4] != b'CDRM' and 'pc-w' in r['source']['name']:
        xn = r['source']['name'].replace('pc-w', 'xenon-w'); q = []     # the same file in the Xbox packs (object / unit lists)
        for an in ('pack11.000', 'pack10.000', 'TitleUpdate.000'):
            if an == 'TitleUpdate.000' and q: break                 # the optional title update only where the packs lack it
            a = arcs(dirs).get(an)
            for rr in (a.idx.get(I.crc(xn), []) if a else []):
                xb = a.read_hash(I.crc(xn), rr['spec'])
                if xb is None or xb[:4] in (b'CDRM', b'MRDC'): continue
                for op in ('raw', 'swap32'):
                    q.append(dict(archive=an, name=xn, spec=rr['spec'], md5=hashlib.md5(xb).hexdigest(), op=op))
        if q: e['aux'].append('xraw'); e['xraw'] = q
        need = sorted({x['archive'] for x in q} & set(I.OPTIONAL_ARCHIVES))
        if need:
            if not rel.lower().endswith('padshocklib.tfb'): raise RuntimeError('%s: optional source %s without a fallback' % (rel, need))
            e['fallback'] = pad_fallback_plan(sb, tb)
    new = tb
    if tb[:4] == b'CDRM' and sb[:4] == b'CDRM':
        raw = I.cdrm_decode(tb, 'le')
        if I.cdrm_encode(raw) == tb:
            e['mode'] = 'cdrm'; e['raw_md5'] = hashlib.md5(raw).hexdigest(); new = raw
            if r['source']['kind'] == 'xbox':
                e['aux'].insert(0, 'tex')
                xparts = I.drm_parts(I.cdrm_decode(sb, 'be'), 'be')[1]
                if CONV and any(t in I.CONV_TYPES for t, *_ in xparts): e['aux'].append('conv'); e['conv'] = dict(formats=formats_md5())
                if SWAP and any(t not in I.SWAP_SKIP and d for t, i, rl, d in xparts):
                    e['aux'] += ['fieldtyp'] if LAYOUT else ['swap', 'fieldtyp' if FIELDTYP else 'swaptyp' if SWAPTYP else 'swapmix']
                if ORDERS and 'fieldtyp' in e['aux']: e['fieldtyp'] = dict(orders=orders_md5())
            elif SWAP and 'TitleUpdate.000' in arcs(dirs) and 'pc-w' in r['source']['name']:
                q = xdrm_plan(r['source']['name'].replace('pc-w', 'xenon-w'), dirs)   # a PC DRM the title update also has
                if q: e['aux'].append('xdrm'); e['xdrm'] = q
    new = audio_entry(e, r, tb, new, sb, dirs)
    if mulconv_candidate(rel) and r['source']['kind'] == 'xbox':
        rec = audio_fill().xbox_mul_record(arcs(dirs), rel)
        if rec:
            xd = arcs(dirs)[rec[0]].read(rec[1], rec[2]); e['aux'].append('mulconv')
            e['mulconv'] = dict(archive=rec[0], name=rec[1], spec=rec[2], md5=hashlib.md5(xd).hexdigest())
    if music and rel.lower().endswith('.mus'): e['aux'].append('musconv'); e['musconv'] = musconv_entry(rel, dirs)
    xb = None; named = I.Pieces(pb)                            # named.copies: the PC sections at hand one by one
    have = set()
    if e['mode'] == 'cdrm':
        have = PCC.parts_md5s(I.cdrm_decode(sb, 'be' if r['source']['kind'] == 'xbox' else 'le'),
                              'be' if r['source']['kind'] == 'xbox' else 'le')
        if pb is not None: have |= PCC.parts_md5s(I.cdrm_decode(pb, 'le'), 'le')
        if 'tex' in e['aux']: have |= tex_md5s(I.cdrm_decode(sb, 'be'))
        if 'conv' in e['aux']: have |= conv_md5s(e, I.cdrm_decode(sb, 'be'), dirs)
    if e['mode'] == 'cdrm' and r['source']['kind'] == 'xbox':
        idx = pc_index(pcidx) if pcidx else None; xraw = I.cdrm_decode(sb, 'be')
        if SWAP and DTPMASK and not ORDERS and r['source'].get('archive') in DTPMASK_ARCHIVES:
            q = dtpmask_plan(new, xraw)
            if q: e['aux'].append('dtpmask'); e['dtpmask'] = q
        if XTEX:
            q = xtex_plan(new, xraw, have, idx, dirs)
            if q: e['aux'].append('xtex'); e['xtex'] = q
        if SHD and any(t == 9 and d and d[0] == 1 for t, i, rl, d in I.drm_parts(xraw, 'be')[1]):
            port = [i for t, i, rl, d in I.drm_parts(new, 'le')[1] if t == 9 and d and hashlib.md5(d).digest() not in have
                    and not (idx is not None and idx.exact(hashlib.md5(d).digest()))]
            if port: e['aux'].append('shd')
            if port and SHDR:                                  # the port libraries rebuilt from recipes (shader_recipe.py)
                rows = pcshd_plan(new, set(port), k=SHDR_K); pcb, why = I.pc_shader_list(rows, arcs(dirs))
                if pcb is None: raise RuntimeError('%s: %s' % (rel, why))
                pch = pc_entry_hash if os.environ.get('TRU_KIT_PCENT_INDEX') else None; xvs = []
                if pch and any(t == 9 and i in port and d and d[0] == 0 for t, i, rl, d in I.drm_parts(new, 'le')[1]):
                    orows, ob = own_shaders(new, set(port)); vrows, vb = pc_entries()[:2]    # port vertex shaders:
                    rows = list(rows) + orows + vrows; pcb = list(pcb) + ob + vb               # the PC vertex-shader pools
                    if XVS: xvs = SR.xvs_pool(xraw, I.vs_registers(arcs(dirs)))                # + the Xbox ones translated
                q, st = SR.plan_more(new, set(port), I.shader_blobs(xraw), rows, pcb, pc_instr_index(), _PS['loc'],
                                     lambda rr: I.pc_shader_list(rr, arcs(dirs))[0], xraw, pch, xvs)
                if q:
                    e['aux'].append('shdr'); e['shdr'] = q; e['shdr_stats'] = st
                    if q.get('xvs'): e['aux'].append('xvs')
                    if {L['sid'] for L in q['libs']} >= set(port):   # all of them: no translation / donor source needed
                        e['aux'].remove('shd'); port = []
            if port and PCSHD:
                q = pcshd_plan(new, set(port))
                if q: e['aux'].append('pcshd'); e['pcshd'] = q
    if pcidx and (e['mode'] == 'cdrm' or extra):              # PC-copy source: parts the user's PC archives already hold
        ps = PCC.plan(new if e['mode'] == 'cdrm' else None, have, pc_index(pcidx),
                      [PCC.locate(arcs(dirs), *x) for x in sorted(extra or (), key=lambda x: (x[0], x[1], x[2]))])
        if ps:
            e['aux'].append('pcsec'); e['pcsec'] = ps
            xb, why = I.pc_sections(e, arcs(dirs), named)        # the installer's own reader
            if xb is None: raise RuntimeError('%s: %s' % (rel, why))
    if LAYOUT and 'fieldtyp' in e['aux']:                      # the whole finished DRM as far as it can be computed
        e['aux'].append('layout'); e['layout'] = {**(dict(numbers=numbers_md5()) if NUMBERS else {}), **(dict(fixes=fixes_md5()) if FIXES else {})}
    def make(e):
        pieces = I.Pieces(); pieces.copies = named.copies
        cb, why = I.conversions(e, arcs(dirs), sb, pieces=pieces)      # the installer's own conversions (menu images, sections)
        if cb is None: raise RuntimeError('%s: %s' % (rel, why))
        if 'layout' in e['aux'] and 'take' not in e['layout']:
            raw = I.cdrm_decode(sb, 'be'); I.tex_aux(raw, pieces); e['layout']['take'] = layout_plan(e, raw, new, pieces)
        old = I.build_old(e, sb, pb, xb, cb, pieces=pieces)
        d, mv = BR.refine(old, new, trudev.diff(old, new))   # literal stretches the source holds -> copies (gate of #106)
        return old, d, mv, len(BR.parse(d)[2])
    old, d, mv, lit = make(e)
    if 'pcshd' in e['aux']:                                   # the PC donors help some files and mislead bsdiff in others:
        e2 = dict(e, aux=[k for k in e['aux'] if k != 'pcshd']); e2.pop('pcshd')   # keep the patch with fewer literal bytes
        r2 = make(e2)
        if r2[3] < lit: e = e2; old, d, mv, lit = r2
    for k in ('dtpmask', 'xdrm'):                             # the same check for the word mask and the title-update DRM
        if k not in e['aux']: continue                        # (kept only where it gives fewer literal bytes: 'xdrm'
        e2 = dict(e, aux=[x for x in e['aux'] if x != k]); e2.pop(k)   # makes the title update required for the file)
        r2 = make(e2)
        if r2[3] <= lit: e = e2; old, d, mv, lit = r2
    e['old_md5'] = hashlib.md5(old).hexdigest()
    if 'tex' in e['aux']: e['tex_md5'] = hashlib.md5(I.tex_aux(I.cdrm_decode(sb, 'be'))).hexdigest()   # diagnosi deriva numpy
    if mv: e['refined'] = mv
    if 'audio' in e['aux']:                                   # the patch gives the muted file; the installer adds the audio
        st = 'exact' if hashlib.md5(bsdiff4.patch(old, d)).hexdigest() == e['audio']['muted_md5'] else 'muted MD5 mismatch'
    else: chk, st = I.finish(e, bsdiff4.patch(old, d))
    if st not in ('exact', 'equivalent'):                     # 'equivalent': the content is right, the installer packs it at another level
        raise RuntimeError('%s: verifica patch fallita (%s)' % (rel, st))
    with open(os.path.join(OUT, pf) + '.tmp', 'wb') as f: f.write(d)
    os.replace(os.path.join(OUT, pf) + '.tmp', os.path.join(OUT, pf))
    return e

def write_manifest(man, path):
    """manifest.json without indentation (it was 4 of 5 bytes of the kit), one line per key and per file; always a new file:
    the old one may be a hard link"""
    def text(v): return json.dumps(v, separators=(',', ':'))
    man['build_id'] = I.build_id(man)                          # to read: the installer works it out itself
    rows = ['"files":[\n%s\n]' % ',\n'.join(map(text, v)) if k == 'files' else '%s:%s' % (text(k), text(v)) for k, v in man.items()]
    with open(path + '.tmp', 'w', encoding='ascii', newline='\n') as f: f.write('{\n%s\n}\n' % ',\n'.join(rows))
    os.replace(path + '.tmp', path)


def file_md5(path):
    with open(path, 'rb') as f: return hashlib.md5(f.read()).hexdigest()

def exe_plan(a, book=None):
    """what the kit will say about tru.exe, decided and checked before the long build; None = a kit without an exe
    (--exe ''), else dict(entry, patch). patch None: the md5 is a profile of the exe catalogue and the recipe, the entry
    holds only rel, md5, size and profile. Otherwise --exe and --exe-source (the Steamless output) are needed for a
    bsdiff4 patch. Stops with a message that says what to pass"""
    if a.exe == '': return None
    if a.exe and not os.path.isfile(a.exe): sys.exit('--exe %s: no such file' % a.exe)
    have = file_md5(a.exe) if a.exe else None
    if have and a.exe_md5 and have != a.exe_md5: sys.exit('--exe %s: md5 %s, but --exe-md5 says %s' % (a.exe, have, a.exe_md5))
    want = a.exe_md5 or have
    if book is None:
        book = I.exe_book()[1]
        if book is None: sys.exit('the exe catalogue cannot be read: %s' % I._BOOK['why'])
    if not want:
        sys.exit('Which tru.exe does this kit install? Pass --exe-md5 MD5 of a chain exe the installer can make itself (profiles of '
                 'docs/data/exe_patches.json: %s), or --exe FILE. --exe "" builds a kit without tru.exe.' % ', '.join(
                     '%s %s' % (n, p['md5'][:8]) for n, p in list(book.recipe['profiles'].items())[-3:]))
    if a.exe_source and not os.path.isfile(a.exe_source): sys.exit('--exe-source %s: no such file' % a.exe_source)
    profile = book.profile(want)
    if profile:
        size = book.size(profile)
        if have and os.path.getsize(a.exe) != size: sys.exit('--exe %s: %d bytes, the catalogue says %d' % (a.exe, os.path.getsize(a.exe), size))
        return dict(entry=dict(rel='tru.exe', md5=want, size=size, profile=profile), patch=None)
    if not a.exe or not a.exe_source:
        sys.exit('tru.exe with md5 %s is no profile of the exe catalogue and recipe (docs/data/exe_patches.json, exe_range_recipe.json), so '
                 'the installer cannot make it from the player\'s exe. Add the stage there (docs/EXE_PATCHES.md), or pass --exe FILE and '
                 '--exe-source STEAMLESS_OUTPUT (md5 %s) for an exe patch in the kit.' % (want, EXE_SRC_MD5))
    if file_md5(a.exe_source) != EXE_SRC_MD5: sys.exit('--exe-source %s: md5 %s, needed is the Steamless output %s' % (
        a.exe_source, file_md5(a.exe_source), EXE_SRC_MD5))
    tb = open(a.exe, 'rb').read(); sb = open(a.exe_source, 'rb').read()
    return dict(entry=dict(rel='tru.exe', md5=want, size=len(tb), patch='patches/tru.exe.bsdiff', name=os.path.basename(a.exe),
                           source=dict(file='tru.exe (Steamless-unpacked)', md5=EXE_SRC_MD5, size=len(sb), steam_md5=I.STEAM_EXE_MD5)),
                patch=(sb, tb))

def exe_proof(plan, a, book=None):
    """the installer's own way to the exe, run here when the player's files are at hand (--exe-source, or --exe-check, any
    exe the installer takes, and pack11.000 under --dlc): the md5 of the entry, else the build stops"""
    src = a.exe_check or a.exe_source
    if not plan or plan['patch'] or not src: return False
    XFC, real = I.exe_book(); book = book or real
    pack11 = I.find_file(a.dlc, 'pack11.000') if os.path.isdir(a.dlc) else None
    if book.needs_pack11(plan['entry']['profile']) and not pack11: return False
    try: tb = book.build(XFC.normalise(open(src, 'rb').read())[0], plan['entry']['profile'], pack11)
    except (XFC.BuildError, OSError) as e: sys.exit('STOP: the installer could not make tru.exe from %s: %s' % (src, e))
    if hashlib.md5(tb).hexdigest() != plan['entry']['md5'] or len(tb) != plan['entry']['size']: sys.exit('STOP: tru.exe made from %s is another one' % src)
    return True

def write_exe(plan, man, out):
    """the exe entry (and its patch, only without a profile) into the manifest and the kit; an exe patch of an earlier
    build in this kit folder that no entry names any more goes: the kit must not carry exe bytes nobody needs"""
    man['exe'] = plan and plan['entry']
    man['format'] = I.FORMAT_NO_EXE_PATCH if plan and not plan['patch'] else I.FORMAT
    pf = os.path.join(out, 'patches', 'tru.exe.bsdiff')
    if plan and plan['patch']:
        sb, tb = plan['patch']; d = trudev.diff(sb, tb)
        if bsdiff4.patch(sb, d) != tb: sys.exit('STOP: tru.exe: the patch does not give the exe back')
        with open(pf + '.tmp', 'wb') as f: f.write(d)
        os.replace(pf + '.tmp', pf)
    elif os.path.isfile(pf): os.remove(pf)

def exe_text(plan, proved=False):
    """one line about tru.exe for the log"""
    if not plan: return 'tru.exe: not in this kit'
    if plan['patch']: return 'tru.exe: %s is no profile of the exe catalogue: the kit carries an exe patch' % plan['entry']['md5']
    return 'tru.exe: profile %s (%s), made by the installer from the player\'s exe: no exe patch in the kit%s' % (
        plan['entry']['profile'], plan['entry']['md5'], '; made here once: md5 as named' if proved else
        ' (not made here: --exe-check and pack11.000 under --dlc would prove it)')

def exe_only(a):
    """--exe-only: the exe entry of an existing kit written again, everything else in it stays"""
    if not a.out or not os.path.isfile(os.path.join(a.out, 'manifest.json')): sys.exit('--exe-only needs --out KIT with a manifest.json')
    plan = exe_plan(a); proved = exe_proof(plan, a)
    path = os.path.join(a.out, 'manifest.json')
    with open(path, encoding='utf-8') as f: man = json.load(f)
    if man.get('format') not in I.FORMATS_READ[1:]: sys.exit('%s: format %s, --exe-only needs %s' % (path, man.get('format'), I.FORMATS_READ[1:]))
    write_exe(plan, man, a.out)
    write_manifest(man, path)
    print(exe_text(plan, proved)); print('format %d, %d files unchanged -> %s' % (man['format'], len(man['files']), path))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', help='the build the kit installs (needed except with --exe-only)'); ap.add_argument('--sources')
    ap.add_argument('--exe', help='the tru.exe the kit installs; not needed when --exe-md5 is a profile of docs/data/exe_patches.json and '
                    'exe_range_recipe.json; "" = a kit without tru.exe')
    ap.add_argument('--exe-md5', help='md5 of that exe (default: read from --exe)')
    ap.add_argument('--exe-check', help='an exe of a player (Steamless output or GOG): make tru.exe from it once like the installer does')
    ap.add_argument('--exe-only', action='store_true', help='only write the exe entry of the kit in --out again (no baseline, seconds)')
    ap.add_argument('--out'); ap.add_argument('--only', help='solo questi rel (virgola): prova parziale')
    ap.add_argument('--jobs', default='auto', help='worker processes, or auto (parallel.py: CPUs and free RAM; default)')
    ap.add_argument('--exe-source', help='Steamless output of the Steam tru.exe v1.1 (md5 %s): needed for an exe patch' % EXE_SRC_MD5)
    ap.add_argument('--pc', default=T + '/pc', help='PC game files (patch.000, bigfile.000)')
    ap.add_argument('--dlc', default=C.R, help='Xbox DLC folder (pack10.000, pack11.000 searched recursively)')
    ap.add_argument('--no-pc-copy', action='store_true', help='format 2 behaviour: no PC-copy sections (for comparisons only)')
    ap.add_argument('--no-conv', action='store_true', help='no install-time section conversions (meshes, animations; for comparisons only)')
    ap.add_argument('--no-audio', action='store_true', help='audio carried in the patches (for comparisons only); default: muted, '
                    'built by the installer with ffmpeg (TRU_FFMPEG or PATH, also for this builder)')
    ap.add_argument('--no-swap', action='store_true', help="no 'swap' source (Xbox sections in PC byte order; comparisons only)")
    ap.add_argument('--no-shd', action='store_true', help="no 'shd' source (Xbox pixel shaders translated; comparisons only)")
    ap.add_argument('--no-xtex', action='store_true', help="no 'xtex' source (textures from other Xbox DRMs / re-encoded; comparisons only)")
    ap.add_argument('--xbox-tu', help='optional: the Xbox TitleUpdate.000 (or its folder): exact source of the DLC 1 rumble entry; '
                    'the kit then also lists the port\'s fallback for players without it')
    ap.add_argument('--no-shdr', action='store_true', help="no 'shdr' recipes (the port's shader libraries rebuilt; comparisons only)")
    ap.add_argument('--no-xvs', action='store_true', help="'shdr' recipes without the Xbox vertex shaders translated by the installer: "
                    "their instructions are then stored in the kit (comparisons, or a kit for an installer without 'xvs')")
    ap.add_argument('--no-pcshd', action='store_true', help="no 'pcshd' source (PC pixel shaders like the port's; comparisons only)")
    ap.add_argument('--no-swaptyp', action='store_true', help="'swapmix' instead of 'swaptyp': the byte order of collision meshes guessed as "
                    "before (comparisons, or a kit an older installer reads)")
    ap.add_argument('--no-fieldtyp', action='store_true', help="'swaptyp' instead of 'fieldtyp': the byte order of scripts, materials, data "
                    "tables and navigation meshes guessed as before (comparisons, or a kit an older installer reads)")
    ap.add_argument('--no-orders', action='store_true', help="'fieldtyp' with the rules of tools/field_types.py alone, without the table "
                    "docs/data/section_orders.json (comparisons only)")
    ap.add_argument('--no-layout', action='store_true', help="no 'layout' source: section table, relocation tables and order of the DRMs come "
                    "from the patch as before (comparisons, or a kit an older installer reads)")
    ap.add_argument('--no-numbers', action='store_true', help="'layout' with the rules of tools/pc_layout.py alone, without the table "
                    "docs/data/section_numbers.json (comparisons only)")
    ap.add_argument('--no-fixes', action='store_true', help="'layout' without the table docs/data/section_fixes.json (comparisons only)")
    ap.add_argument('--no-dtpmask', action='store_true', help="no 'dtpmask' source (the costume packs' data tables word by word; comparisons only)")
    ap.add_argument('--no-musconv', action='store_true', help="the .mus / .sam of the music from the Xbox bytes and the patch alone "
                    "(comparisons, or a kit an older installer reads)")
    ap.add_argument('--no-loc', action='store_true', help="no 'loc' / 'xraw' sources (locals.bin from the PC and Xbox text tables, the "
                    "Xbox object / unit lists; comparisons only)")
    ap.add_argument('--extra-parts', help='JSON {rel: [[archive, hash, spec, part, index(, size for part s)], ...]}: PC parts to add '
                    'to these files (build_release_kit.py writes PC byte ranges found by the PC-literal gate)')
    ap.add_argument('--update', action='store_true', help='with --only: replace these files in the existing OUT/manifest.json '
                    '(exe and other files kept)')
    a = ap.parse_args()
    if a.exe_only: exe_only(a); return
    if not a.baseline: ap.error('--baseline is needed (or --exe-only)')
    with_exe = not a.update and (not a.only or 'tru.exe' in a.only.split(','))
    plan = exe_plan(a) if with_exe else None                   # before the long build: a wrong exe stops in seconds
    if with_exe: print(exe_text(plan, exe_proof(plan, a)), flush=True)
    if a.no_conv: os.environ['TRU_KIT_NO_CONV'] = '1'; globals()['CONV'] = False
    if a.no_audio: os.environ['TRU_KIT_NO_AUDIO'] = '1'; globals()['AUDIO'] = False
    for f, k in ((a.no_swap, 'SWAP'), (a.no_shd, 'SHD'), (a.no_xtex, 'XTEX'), (a.no_loc, 'LOC'), (a.no_pcshd, 'PCSHD'), (a.no_shdr, 'SHDR'),
                 (a.no_xvs, 'XVS'), (a.no_swaptyp, 'SWAPTYP'), (a.no_swaptyp or a.no_fieldtyp, 'FIELDTYP'), (a.no_dtpmask, 'DTPMASK'),
                 (a.no_swaptyp or a.no_fieldtyp or a.no_orders, 'ORDERS'), (a.no_musconv, 'MUSCONV'),
                 (a.no_swaptyp or a.no_fieldtyp or a.no_layout, 'LAYOUT'),
                 (a.no_swaptyp or a.no_fieldtyp or a.no_layout or a.no_numbers, 'NUMBERS'),
                 (a.no_swaptyp or a.no_fieldtyp or a.no_layout or a.no_numbers or a.no_fixes, 'FIXES')):
        if f: os.environ['TRU_KIT_NO_' + k] = '1'; globals()[k] = False
    if a.xbox_tu: os.environ['TRU_KIT_XBOX_TU'] = os.path.abspath(a.xbox_tu)   # read by the workers too
    os.environ['TRU_KIT_PC'] = os.path.abspath(a.pc); os.environ['TRU_KIT_DLC'] = os.path.abspath(a.dlc)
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
    if PCSHD and not a.no_pc_copy:                             # read by the workers (os.environ is inherited)
        t1 = time.time(); os.environ['TRU_KIT_PCSHD_INDEX'] = pc_shader_index(a.pc, os.path.dirname(os.path.abspath(OUT)))
        print('PC shader index ready (%.0fs): %s' % (time.time() - t1, os.environ['TRU_KIT_PCSHD_INDEX']), flush=True)
        if SHDR:
            t1 = time.time(); pc_instr_index(); print('PC instruction index ready (%.0fs)' % (time.time() - t1), flush=True)
            t1 = time.time(); os.environ['TRU_KIT_PCENT_INDEX'] = pc_entry_index(a.pc, os.path.dirname(os.path.abspath(OUT)))
            print('PC shader entry index ready (%.0fs): %s' % (time.time() - t1, os.environ['TRU_KIT_PCENT_INDEX']), flush=True)
    elif PCSHD: os.environ['TRU_KIT_NO_PCSHD'] = '1'; globals()['PCSHD'] = False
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
        man['exe'] = old.get('exe'); man['format'] = old.get('format', man['format'])     # format 4 = no exe patch
    man['files'].sort(key=lambda e: e['rel'])
    man['pcsec_bytes'] = sum(p[2] for e in man['files'] for g in e.get('pcsec') or [] for p in g['parts'])
    lv = os.path.join(T, 'docs', 'data', 'lang_variants_md5.tsv')    # #142: the installer builds these; the kit has no bytes
    if AUDIO and os.path.isfile(lv):
        man['lang_variants'] = dict(list='docs/data/lang_variants_md5.tsv', md5=hashlib.md5(open(lv, 'rb').read()).hexdigest(),
                                    rows=sum(1 for ln in open(lv) if ln.strip() and not ln.startswith(('#', 'md5\t'))))
    print("PC-copy source: %d files, %d parts, %.1f MB read from the user's PC archives at install time" % (
        sum(1 for e in man['files'] if e.get('pcsec')), sum(len(g['parts']) for e in man['files'] for g in e.get('pcsec') or []),
        man['pcsec_bytes'] / 1e6), flush=True)
    if with_exe: write_exe(plan, man, OUT)
    write_manifest(man, OUT + '/manifest.json')
    print('fatto', len(man['files']), 'file', '+ exe' if man['exe'] else '', '%.0fs' % (time.time() - t0), '->', OUT)

if __name__ == '__main__':
    main()
