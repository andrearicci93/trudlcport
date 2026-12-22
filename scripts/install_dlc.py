#!/usr/bin/env python3
"""Install the Tomb Raider: Underworld Xbox 360 DLC port (Beneath the Ashes + Lara's Shadow) on the PC game (Steam or GOG).

Kit format 3 (format 2 kits are still read). Every output file is rebuilt on YOUR machine from YOUR OWN files:
  * the PC game (Steam, v1.1): bigfile.000-003, patch.000 and tru.exe unpacked with Steamless (see README);
    GOG: its tru.exe is used as it is (no Steamless): see gog_to_steamless() below,
  * the Xbox 360 DLC packages: pack10.000 (Beneath the Ashes) and pack11.000 (Lara's Shadow),
  * optionally credits_DLC1.wmv / credits_DLC2.wmv (end credits; converted locally with RAD Video Tools, --credits).
How: each DRM is decompressed, its Xbox textures are converted on your PC (tex_convert.py), then a binary patch (bsdiff4)
turns that into the PC file, which is recompressed. DRM sections the port takes unchanged from the base game (animations,
shader libraries, ...) are read from YOUR patch.000 / bigfile.000 (format 3, 'pcsec': only their location is in the kit).
The menu images are converted from YOUR Xbox files on this PC (image_convert.py, 'img'), so are the meshes and animations
of the Xbox DRMs ('conv': the repository's mesh_convert.py / terrain_convert.py / convert_generic.py), their other sections
in PC byte order ('swap', 'swapmix'), their pixel shaders translated to D3D9 ('shd': work/ws/shader4/xenos2sm3.py) with
the PC pixel shaders of YOUR archives the port's shaders resemble ('pcshd'), the textures the port took from other Xbox
DRMs, renumbered or re-encoded ('xtex'), the six text tables from YOUR PC and Xbox tables ('loc') and the object / unit
lists next to YOUR Xbox ones ('xraw'); files the port takes unchanged from the base game are not written at all: the
game reads your own copy in bigfile.000 ('pc_original'). The DLC audio is not in the kit either: the patches build every file
with its audio muted, and the audio is decoded from YOUR Xbox files with ffmpeg and encoded on this PC ('audio',
tools/audio_fill.py); ffmpeg with the XMA decoder is needed (not shipped: --ffmpeg, TRU_FFMPEG or PATH). When the kit
lists them, the DLC cutscenes and voice lines in the other speech languages (<name>.mul_002 French ... _016 Spanish,
tools/lang_variants_build.py, docs/data/lang_variants_md5.tsv) are built the same way from YOUR Xbox files.
Every source, every intermediate and every written file is checked against the MD5 in manifest.json. Nothing is deleted:
the old mods/ and tru.exe are kept, and --restore puts them back.

Requirements: Python 3.9+,   python -m pip install bsdiff4 numpy,   and ffmpeg (https://ffmpeg.org) for the audio
Usage:
  python install_dlc.py --game "<game folder>" --dlc "<folder with the Xbox DLC files>" --kit kit --check   verify only
  python install_dlc.py --game ... --dlc ... --kit kit                       install (DLC1 + DLC2)
  python install_dlc.py --game ... --dlc ... --kit kit --credits --rad "<...\\radvideo64.exe>"   + end credits (Windows);
                                                       if this build is already installed and intact, only the credits are built
  python install_dlc.py --game ... --verify                                  re-check the installed files against the record
  python install_dlc.py --game ... --restore                                 undo the last install (mods/, tru.exe, credits, extras)
  python install_dlc.py --wizard                                             guided mode: finds the game, asks, checks, installs
Options: --no-exe (keep tru.exe), --dlc1-only (UNTESTED: skip DLC2 files, pack11.000 not needed),
         --languages EN,FR,DE,IT,ES (the speech languages to build; default all five), --no-languages.
Extras (tru_extras.py, extras/README.md): --list-extras [--game ...] shows them with their state; an install also installs
the extras marked default "on" (the 60 fps limiter) and every --extra <id>, minus --no-extra <id>; --extras-only adds or
removes extras on an installed build; --allow-cheats for the cheat ones; --extras-dir for local files; --no-extras skips them.
"""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ALIGN = 0x7FF00000
CDRM_BLOCK = 0x40000
RECORD = 'trudlcport_install.json'
STEAM_EXE_MD5 = 'b36da327a320eab8b5c8464b27685840'        # Steam tru.exe v1.1 (SteamStub-wrapped)
GOG_EXE_MD5 = '76b4da2fd9178299065bb83412f324ef'          # GOG tru.exe (no DRM)
RAD_BINK_MD5 = '2f912c88c18c4aa65b2153339482f320'         # the game's own binkw32.dll (RAD Bink, no ASI loader)
FORMAT = 3
FORMATS_READ = (2, 3)                                     # format 2 = format 3 without 'pcsec'
KNOWN_AUX = {'tex', 'pc', 'pcsec', 'img', 'conv', 'audio', 'mulconv', 'swap', 'swapmix', 'shd', 'xtex', 'loc', 'xraw', 'pcshd', 'shdr'}   # patch source parts this installer can build
AUDIO_ZEROS = 1 << 20                                     # 'audio': zeros appended to the patch source (the muted audio is copied from them)


def gog_to_steamless(b):
    """The GOG tru.exe is the Steamless output of the Steam exe with two differences, both outside executed code:
    0x40..0xFF (DOS stub area) holds the SteamStub 'VLV' block that Steamless zeroes, and the last 16 bytes of .text
    (file 0x43DFF0, VA 0x83DFF0) are 0x10 padding instead of zeros. Zeroing both gives the Steamless output byte for
    byte (whole-file MD5), so the exe patch of the kit applies unchanged. Returns None for any other exe."""
    if md5(b) != GOG_EXE_MD5: return None
    d = bytearray(b); d[0x40:0x100] = bytes(0xc0); d[0x43dff0:0x43e000] = bytes(16)
    return bytes(d)


# ------------------------------------------------------------------ archive / container helpers (shared with the kit builder)
def crc(s):
    h = 0xffffffff
    for c in s.lower():
        h ^= ord(c) << 24
        for _ in range(8):
            h = ((h << 1) ^ 0x4c11db7) & 0xffffffff if h & 0x80000000 else (h << 1) & 0xffffffff
    return ~h & 0xffffffff


class Archive:
    """cdcEngine bigfile (PC: little endian, Xbox 360: big endian)."""
    def __init__(self, path, endian):
        e = '>' if endian == 'be' else '<'
        self.path = path; self.base = os.path.splitext(path)[0]
        with open(path, 'rb') as f:
            n, = struct.unpack(e + 'I', f.read(4))
            hashes = struct.unpack(e + '%dI' % n, f.read(4 * n))
            recs = [struct.unpack(e + 'IIIi', f.read(16)) for _ in range(n)]
        self.idx = {}
        for h, r in zip(hashes, recs):
            self.idx.setdefault(h, []).append(dict(size=r[0], offset=r[1], spec=r[2], clen=r[3]))

    def read(self, name, spec):
        return self.read_hash(crc(name), spec)

    def read_hash(self, h, spec):
        """the entry with name hash h and this spec (None if absent)"""
        for r in self.idx.get(h, []):
            if r['spec'] != spec: continue
            pos = r['offset'] << 11
            part, off = divmod(pos, ALIGN) if self.path.endswith('.000') else (0, pos)
            p = '%s.%03d' % (self.base, part) if self.path.endswith('.000') else self.path
            with open(p, 'rb') as f:
                f.seek(off)
                return zlib.decompress(f.read(r['clen'])) if r['clen'] > 0 else f.read(r['size'])
        return None


def md5(b): return hashlib.md5(b).hexdigest()


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''): h.update(blk)
    return h.hexdigest()


def cdrm_decode(d, endian):
    if d[:4] not in (b'CDRM', b'MRDC'): return d
    e = '>' if endian == 'be' else '<'
    n, = struct.unpack(e + 'I', d[8:12])
    ents = [struct.unpack(e + 'II', d[16 + 8 * i:24 + 8 * i]) for i in range(n)]
    pos = (16 + 8 * n + 15) & ~15; out = bytearray()
    for u, c in ents:
        blk = d[pos:pos + c]
        out += zlib.decompress(blk) if (u & 0xff) == 2 else blk
        pos = (pos + c + 15) & ~15
    return bytes(out)


def cdrm_encode(raw, block=CDRM_BLOCK, level=9):
    """Same encoder as tools/drm_write.py (PC, little endian, zlib level 9, 256 KiB blocks)."""
    blocks = [raw[i:i + block] for i in range(0, len(raw), block)] or [b'']
    comp = [zlib.compress(b, level) for b in blocks]
    out = bytearray(struct.pack('<4sIII', b'CDRM', 0, len(blocks), 0))
    for b, c in zip(blocks, comp): out += struct.pack('<II', len(b) << 8 | 2, len(c))
    for c in comp:
        out += b'\0' * (-len(out) % 16); out += c
    return bytes(out)


def drm_parts(raw, endian):
    """(header bytes, [(type, id, relocation bytes, data bytes), ...]) of a decompressed DRM"""
    e = '>' if endian == 'be' else '<'
    ver, namesz, padsz, u0, u1, n = struct.unpack(e + 'iiiiii', raw[:24])
    secs, p = [], 24
    for _ in range(n):
        size, typ, pad, vid, packed, sid, spec = struct.unpack(e + 'iBBHIII', raw[p:p + 20]); p += 20
        secs.append((size, typ, packed >> 8, sid))
    p += namesz + padsz; head = raw[:p]; out = []
    for size, typ, rel, sid in secs:
        out.append((typ, sid, raw[p:p + rel], raw[p + rel:p + rel + size])); p += rel + size
    return head, out


def drm_sections(raw, endian):
    e = '>' if endian == 'be' else '<'
    ver, namesz, padsz, u0, u1, n = struct.unpack(e + 'iiiiii', raw[:24])
    secs, p = [], 24
    for _ in range(n):
        size, typ, pad, vid, packed, sid, spec = struct.unpack(e + 'iBBHIII', raw[p:p + 20]); p += 20
        secs.append([size, typ, packed >> 8, sid])
    p += namesz + padsz
    for s in secs:
        p += s[2]; yield s[1], s[3], raw[p:p + s[0]]; p += s[0]


def tex_aux(raw_be):
    """Xbox texture sections of the user's DRM converted to PC layout on this machine (no game data in the kit)."""
    sys.path.insert(0, HERE)
    import tex_convert as TC
    out = bytearray()
    for typ, sid, data in drm_sections(raw_be, 'be'):
        if typ == 5:
            try: out += TC.convert(data)
            except Exception: pass
    return bytes(out)


def pc_sections(entry, arcs):
    """Format 3: the DRM parts listed in entry['pcsec'], read from the player's own PC archives (patch.000, bigfile.000).
    entry['pcsec'] = [{archive, hash, spec, parts: [[part, section index, size, md5], ...]}, ...] with part 'h' (the DRM
    header: section table and names), 'r' (relocation table of a section), 'd' (data of a section) or 's' (size bytes at
    offset 'section index' of the entry, decompressed if it is a CDRM): the kit holds only these locations (our own
    metadata), never the bytes. Returns (bytes in list order, None) or (None, error).
    The kit builder (tools/release/build_patches_kit.py) calls the very same function."""
    out = bytearray()
    for g in entry.get('pcsec') or []:
        a = arcs.get(g['archive'])
        d = a.read_hash(g['hash'], g['spec']) if a else None
        if d is None: return None, 'PC archive entry %08x missing in %s' % (g['hash'], g['archive'])
        got, bad = _pc_parts(LazyCdrm(d), g['parts'])         # only the blocks the parts need
        if got is None: got, bad = _pc_parts(cdrm_decode(d, 'le'), g['parts'])   # the whole entry, as before
        if got is None:
            return None, 'part %s of PC archive entry %08x in %s differs (different game version?)' % (bad, g['hash'], g['archive'])
        out += got
    return bytes(out), None


def _pc_parts(raw, parts):
    """the listed parts of a decompressed DRM (bytes or LazyCdrm), md5-checked: (bytes, None) or (None, first bad part)"""
    out = bytearray(); head = secs = None
    for part, i, size, h in parts:
        if part == 's': b = raw[i:i + size]                  # a byte range of the entry (decompressed if CDRM), i = offset
        else:
            if head is None: head, secs = drm_part_spans(raw)
            if part == 'h': b = raw[:head]
            else: b = raw[slice(*secs[i][0 if part == 'r' else 1])] if i < len(secs) else None
        if b is None or len(b) != size or md5(b) != h: return None, '%s%d' % (part, i)
        out += b
    return bytes(out), None


def drm_part_spans(raw):
    """drm_parts as spans: (header length, [((relocation start, end), (data start, end)), ...]) of a little-endian DRM"""
    ver, namesz, padsz, u0, u1, n = struct.unpack('<iiiiii', raw[:24])
    tab = raw[24:24 + 20 * n]; secs = []
    p = 24 + 20 * n + namesz + padsz; head = p
    for k in range(n):
        size, typ, pad, vid, packed, sid, spec = struct.unpack('<iBBHIII', tab[20 * k:20 * k + 20])
        rel = packed >> 8; secs.append(((p, p + rel), (p + rel, p + rel + size))); p += rel + size
    return head, secs


class LazyCdrm:
    """a PC CDRM entry decompressed block by block when sliced (pc_sections needs a few sections of big DRMs; whole
    entries are ~80 times more bytes). Slices read like slices of cdrm_decode(d, 'le'), assuming every zlib block
    inflates to the size its header gives; pc_sections checks every part by md5 and decodes the whole entry if not."""
    def __init__(self, d):
        self.d, self.blocks, self.cache = d, [], {}
        if d[:4] != b'CDRM': self.blocks = [(0, len(d), None, 0, len(d))]; self.n = len(d); return
        n, = struct.unpack('<I', d[8:12]); pos = (16 + 8 * n + 15) & ~15; a = 0
        for i in range(n):
            u, c = struct.unpack('<II', d[16 + 8 * i:24 + 8 * i])
            size = u >> 8 if (u & 0xff) == 2 else c
            self.blocks.append((a, a + size, (u & 0xff) == 2, pos, c)); a += size; pos = (pos + c + 15) & ~15
        self.n = a
        self.starts = [b[0] for b in self.blocks]

    def _block(self, k):
        if k not in self.cache:
            a, e, z, pos, c = self.blocks[k]; blk = self.d[pos:pos + c]
            self.cache[k] = zlib.decompress(blk) if z else blk
        return self.cache[k]

    def __len__(self): return self.n

    def __getitem__(self, s):
        if not isinstance(s, slice) or s.step not in (None, 1): raise TypeError('LazyCdrm: plain slices only')
        a, e, _ = s.indices(self.n)
        if a >= e: return b''
        if len(self.blocks) == 1 and self.blocks[0][2] is None: return self.d[a:e]
        import bisect
        k = bisect.bisect_right(self.starts, a) - 1; out = bytearray()
        while k < len(self.blocks) and self.blocks[k][0] < e:
            b0 = self.blocks[k][0]; out += self._block(k)[max(a - b0, 0):e - b0]; k += 1
        return bytes(out)


CONV_TYPES = (2, 12)                                      # 'conv': animation, render mesh / terrain
SWAP_SKIP = (2, 5, 6, 9, 12)                              # 'swap': every other section type ('tex', audio, 'shd' have 5, 6, 9)


def converters():
    """(mesh_convert, terrain_convert, convert_generic) of the repository's tools/ (next to this file or in ../tools), with
    their tables pinned so that every PC converts alike: the DEC3N table of docs/data/mesh_tables.json, no vertex format
    hash table (synthetic hashes: 8 bytes per format then come from the patch), no terrain Y-hash table. Not exact
    conversions: they are a patch source, the patch carries the difference."""
    if 'conv' not in _CONV:
        d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'mesh_convert.py'))), None)
        k = next((q for q in (os.path.join(HERE, 'mesh_tables.json'), os.path.join(HERE, '..', 'docs', 'data', 'mesh_tables.json'))
                  if os.path.isfile(q)), None)
        if d is None or k is None:
            raise RuntimeError('mesh_convert.py (with drm_reloc.py, mesh_tr8.py, terrain_convert.py, convert_generic.py) and '
                               'mesh_tables.json are needed next to install_dlc.py or in the repository')
        sys.path.insert(0, os.path.abspath(d))
        import mesh_convert as MC, terrain_convert as TC, convert_generic as CG
        MC._DECL = {}; MC._DEC3N_LUT = list(json.load(open(k))['dec3n_lut']); TC._YHASH = {}
        _CONV['conv'] = (MC, TC, CG)
    return _CONV['conv']


_CONV = {}


def section_aux(raw_be):
    """'conv': the animation and render mesh sections of the player's Xbox DRM converted to the PC layout (data, then
    relocation table, section by section); a section its converter refuses is left out (the same on every PC)"""
    MC, TC, CG = converters()
    out = bytearray()
    for typ, sid, rel, data in drm_parts(raw_be, 'be')[1]:
        if typ not in CONV_TYPES or not data: continue
        try:
            if typ == 2: d, r = CG.convert(data, 2, rel, lambda t, v: v, sid)
            elif TC.is_terrain(data): d, r = TC.convert(data, rel)
            else: d, r = MC.convert(data, rel)
        except Exception:
            continue
        out += d; out += r
    return bytes(out)


def swap16(b):
    """every aligned 16-bit word byte-swapped (a trailing odd byte kept)"""
    n = len(b) // 2 * 2; out = bytearray(b); out[0:n:2] = b[1:n:2]; out[1:n:2] = b[0:n:2]
    return bytes(out)


def swap32(b):
    """every aligned 32-bit word byte-swapped (trailing bytes kept)"""
    n = len(b) // 4 * 4; out = bytearray(b)
    for k in range(4): out[k:n:4] = b[3 - k:n:4]
    return bytes(out)


def swap_aux(raw_be):
    """'swap' (issue #106): the Xbox sections of the other types (data tables, scripts, general, collision meshes,
    materials, objects, ...) in PC byte order: convert_generic.convert with the ids NOT remapped (32-bit words swapped,
    pointer and id fields by the relocation table, which is converted exactly), then the data again with its 16-bit
    words swapped. Not exact conversions (16-bit and byte fields, ids the port remapped, port fixes): a patch source, the
    patch carries the difference. The same on every PC."""
    CG = converters()[2]
    out = bytearray()
    for typ, sid, rel, data in drm_parts(raw_be, 'be')[1]:
        if typ in SWAP_SKIP or not data: continue
        try: d, r = CG.convert(data, typ, rel, lambda t, v: v, sid)
        except Exception: d, r = bytes(CG.base_swap32(data)), b''
        out += d; out += r; out += swap16(data)
    return bytes(out)


def swapmix_aux(raw_be):
    """'swapmix' (issue #106): the DRM header in PC byte order, the header of each Wave section as the kit mutes it, then
    the sections of swap_aux() once more, every 32-bit word byte-swapped when it looks like a float (exponent 101..159),
    a small integer (< 0x10000) or -1, else its two 16-bit halves swapped: structures that mix 16- and 32-bit fields
    come out closer than either plain swap. The same on every PC."""
    import numpy as np
    ver, namesz, padsz, u0, u1, ns = struct.unpack('>6i', raw_be[:24])       # first the DRM header in PC byte order
    out = bytearray(struct.pack('<6i', ver, namesz, padsz, u0, u1, ns))
    for k in range(ns): out += struct.pack('<iBBHIII', *struct.unpack('>iBBHIII', raw_be[24 + 20 * k:44 + 20 * k]))
    out += raw_be[24 + 20 * ns:24 + 20 * ns + namesz + padsz]
    for typ, sid, rel, data in drm_parts(raw_be, 'be')[1]:
        if typ == 6 and len(data) >= 16:                   # Wave: the PC pre-header (wave_convert.build_pc_wave) and the
            rate, z, pre2, pre3 = struct.unpack('>IIII', data[:16])         # header muted by audio_fill (mute 2)
            out += struct.pack('<IIII', rate, 0, pre2, pre3) + bytes(16 + 0x30 + 0x50 - 16)
        if typ in SWAP_SKIP or not data: continue
        n = len(data) // 4 * 4; a = np.frombuffer(data[:n], '>u4'); e = (a >> 23) & 0xff
        w32 = ((e > 100) & (e < 160)) | (a < 0x10000) | (a == 0xffffffff)
        m = np.frombuffer(swap16(data[:n]), np.uint8).reshape(-1, 4).copy()
        m[w32] = a.astype('<u4').view(np.uint8).reshape(-1, 4)[w32]
        out += m.tobytes() + data[n:]
    return bytes(out)


SHD_BOOLS = (None, {i: 0 for i in range(256)}, {i: 1 for i in range(256)})


def shader_tools():
    """(xenos2sm3, sm3asm, shaderlib, xenos_xlat) of the repository: work/ws/shader4 (translator, assembler),
    work/ws/xenos (Xenos decoder), tools/shaderlib.py; found next to this file or in the repository"""
    if 'shd' not in _CONV:
        roots = [os.path.abspath(q) for q in (HERE, os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..', 'work', 'ws', 'shader4'),
                                              os.path.join(HERE, '..', 'work', 'ws', 'xenos'))]
        need = ('xenos2sm3.py', 'sm3asm.py', 'sm3opt.py', 'xenos_xlat.py', 'shaderlib.py')
        miss = [n for n in need if not any(os.path.isfile(os.path.join(q, n)) for q in roots)]
        if miss: raise RuntimeError('%s needed next to install_dlc.py or in the repository' % ', '.join(miss))
        for q in reversed(roots):
            if os.path.isdir(q) and q not in sys.path: sys.path.insert(0, q)
        import xenos2sm3, sm3asm, shaderlib, xenos_xlat
        _CONV['shd'] = (xenos2sm3, sm3asm, shaderlib, xenos_xlat)
    return _CONV['shd']


def shader_aux(raw_be):
    """'shd' (issue #106 step 6): every Xbox pixel shader of the DRM's shader libraries translated to D3D9 ps_3_0 on this
    PC (work/ws/shader4/xenos2sm3.py + sm3asm.py), constants and samplers on their Xbox registers, boolean constants
    unset / all 0 / all 1; a shader the translator refuses is left out. The port's shader libraries were made from these
    shaders by research builders over many baselines (light transplant, sampler contracts, later fixes) that cannot be
    replayed here (docs/FINDINGS.md); this generic translation is a patch source, the patch carries the difference. The
    same on every PC."""
    return b''.join(shader_blobs(raw_be))


def shader_blobs(raw_be):
    """the translations of shader_aux() as a list, in the same order (also the instruction pools of 'shdr')"""
    X2S, ASM, SL, XL = shader_tools()
    out = []; seen = set()
    for typ, sid, rel, data in drm_parts(raw_be, 'be')[1]:
        if typ != 9 or not data or data[0] != 1: continue      # kind 1: pixel shader library
        try: lib = SL.parse(data, 'be')
        except Exception: continue
        for o, e in sorted(lib['entries'].items()):
            if e['blob'] in seen: continue
            seen.add(e['blob'])
            try: xs = XL.parse(e['blob'])
            except Exception: continue
            xr = {c['name']: c['reg'] for c in xs.ctab if c['set'] == 2}
            for bv in SHD_BOOLS:
                try: out.append(ASM.encode(ASM.parse_text(X2S.translate(e['blob'], lambda n, j, k: xr.get(n, 0) + j, bools=bv,
                                                                         samp=lambda n, c: c, opts={}).text)))
                except Exception: continue
    return out


def pcshd_aux(entry, arcs):
    """'pcshd' (issue #106): pixel shaders of the player's PC archives that the port's shader libraries resemble (the
    port transplanted the PC light code into its translations): entry['pcshd'] = [[archive, entry hash, spec, section
    id, entry offset, md5], ...], the blob of that shader library entry (tools/shaderlib.py layout) of that PC DRM. Only
    the locations are in the kit. Returns (bytes, None) or (None, error)."""
    b, why = pc_shader_list(entry['pcshd'], arcs)
    return (None, why) if b is None else (b''.join(b), None)


def pc_shader_list(rows, arcs):
    """the PC shader blobs of rows [[archive, entry hash, spec, section id, entry offset, md5], ...] (pcshd_aux, 'shdr'):
    (list, None) or (None, error)"""
    out = []; key = libs = None
    for an, h, spec, sid, off, m in rows:
        if (an, h, spec) != key:
            a = arcs.get(an); d = a.read_hash(h, spec) if a else None
            if d is None: return None, 'PC archive entry %08x missing in %s' % (h, an)
            key = (an, h, spec); libs = {i: x for t, i, r, x in drm_parts(cdrm_decode(d, 'le'), 'le')[1] if t == 9}
        lib = libs.get(sid); b = None
        if lib is not None and 4 + off + 16 <= len(lib):
            n = struct.unpack_from('<I', lib, 4 + off + 4)[0]; b = lib[4 + off + 16:4 + off + 8 + n]
        if b is None or md5(b) != m:
            return None, 'shader %d+%d of PC archive entry %08x in %s differs (different game version?)' % (sid, off, h, an)
        out.append(b)
    return out, None


SM3_END = 0x0000FFFF


def sm3_instrs(blob):
    """D3D9 shader model 3 token stream -> (version token, [instruction token tuples], index of the end token); comments
    are instructions too"""
    n = len(blob) // 4; t = struct.unpack('<%dI' % n, blob[:4 * n]); out = []; i = 1
    while i < n and t[i] != SM3_END:
        op = t[i] & 0xffff
        ln = (t[i] >> 16) & 0x7fff if op == 0xfffe else (t[i] >> 24) & 0xf
        out.append(t[i:i + 1 + ln]); i += 1 + ln
    return t[0], out, i


def shdr_blob(rec, pools, xraw=b''):
    """one shader of a 'shdr' recipe: rec = {v: version token, ops: [...], tail: hex}; ops: ['r', pool, index, count] (that
    many instructions of a pool as they are), ['d', pool, index, [[token, xor], ...]] (one instruction with register
    numbers / swizzles / write masks changed: the xor touches only those bits), ['x', opcode, register, [4 offsets]] (a
    def whose 4 floats are words of the player's Xbox DRM xraw, big endian: the material values the port's builders
    baked into the shader), ['g', hex] (port instructions stored as they are)"""
    toks = [rec['v']]
    for op in rec['ops']:
        if op[0] == 'r': toks += [x for k in range(op[3]) for x in pools[op[1]][op[2] + k]]
        elif op[0] == 'd':
            ins = list(pools[op[1]][op[2]])
            for k, x in op[3]: ins[k] ^= x
            toks += ins
        elif op[0] == 'x': toks += [op[1], op[2]] + [struct.unpack_from('>I', xraw, o)[0] for o in op[3]]
        else: toks += struct.unpack('<%dI' % (len(op[1]) // 8), bytes.fromhex(op[1]))
    toks.append(SM3_END)
    return struct.pack('<%dI' % len(toks), *toks) + bytes.fromhex(rec.get('tail', ''))


def shdr_hash(blob, salt):
    """work/ws/shader4/f4_build.py make_hash: the entry hash the port's builders gave a shader"""
    return hashlib.blake2b(b'TRU-DLC1-xenos2sm3|%d|' % salt + blob, digest_size=8).digest()


def shdr_lib(q, pools, xraw=b''):
    """one shader library section (tools/shaderlib.py layout) from its 'shdr' recipe: q = {kind, slots (entry index or
    -1), entries: [{junk, add (entry size - blob length), salt or hash, rec}], ds (dataSize - length after it)}; each
    shader rebuilt is appended to pools"""
    n = len(q['slots']); tb = 4 * n; body = bytearray(); offs = []
    for e in q['entries']:
        b = shdr_blob(e['rec'], pools, xraw)
        h = bytes.fromhex(e['hash']) if 'hash' in e else shdr_hash(b, e['salt'])
        offs.append(8 + tb + len(body)); body += struct.pack('<II', e['junk'], len(b) + e['add']) + h + b
        pools.append(sm3_instrs(b)[1])                 # the next shaders may take instructions from this one
    slots = [0xffffffff if k < 0 else offs[k] for k in q['slots']]
    return bytes([q['kind'], 0, 0, 0]) + struct.pack('<II', tb, 8 + tb + len(body) + q['ds']) + struct.pack('<%dI' % n, *slots) + bytes(body)


def shdr_aux(entry, arcs, raw_be):
    """'shdr' (issue #106): the port's shader libraries of the DRM rebuilt exactly on this PC from recipes:
    entry['shdr'] = {pc: [PC shader rows as in 'pcshd'], md5: [per library], libs: [shdr_lib() recipes]}; the
    instruction pools are the Xbox pixel shaders of the source DRM translated as for 'shd' (shader_blobs), then the
    listed PC shaders. Returns (bytes, None) or (None, error)."""
    q = entry['shdr']
    pcb, why = pc_shader_list(q['pc'], arcs)
    if pcb is None: return None, why
    pools = [sm3_instrs(b)[1] for b in shader_blobs(raw_be) + pcb]
    out = bytearray()
    for k, lq in enumerate(q['libs']):
        try: b = shdr_lib(lq, pools, raw_be)
        except (IndexError, struct.error) as e: return None, 'shader library %d: recipe does not fit the translation (%s)' % (lq['sid'], e)
        if md5(b) != lq['md5']: return None, 'shader library %d: rebuilt bytes differ (translator or numpy difference?)' % lq['sid']
        out += b
    return bytes(out), None


def xtex_aux(entry, arcs, raw_be):
    """'xtex' (issue #106): texture sections the port took from another Xbox DRM of the DLC or re-encoded, converted on
    this PC: entry['xtex'] = [{sid, op[, xsid, archive, hash, spec, md5]}, ...]: the Xbox texture section xsid (default
    sid; the port renumbered some textures, e.g. Xbox 2079 of doppelganger.drm is 2226 in the DLC 2 costumes) of that DRM
    (of the source DRM when no archive is given) through tex_convert.convert, then for op 'luma' tex_convert.luma_alpha_dxt5
    (the DXT5 re-encode of tools/web_cutout.py). Returns (bytes, None) or (None, error)."""
    sys.path.insert(0, HERE)
    import tex_convert as TC
    out = bytearray(); cache = {}
    for q in entry['xtex']:
        raw = raw_be
        if q.get('archive'):
            k = (q['archive'], q['hash'], q['spec'])
            if k not in cache:
                a = arcs.get(q['archive']); b = a.read_hash(q['hash'], q['spec']) if a else None
                if b is None or md5(b) != q['md5']:
                    return None, 'Xbox DRM %08x in %s %s' % (q['hash'], q['archive'], 'missing' if b is None else 'has a different MD5')
                cache[k] = cdrm_decode(b, 'be')
            raw = cache[k]
        xs = q.get('xsid', q['sid'])                      # the Xbox id, when the port renumbered the texture
        x = next((d for t, i, d in drm_sections(raw, 'be') if t == 5 and i == xs), None)
        if x is None: return None, 'texture %d missing in its Xbox DRM' % xs
        try:
            c = TC.convert(x)
            if q['op'] == 'luma': c = TC.luma_alpha_dxt5(c)[0]
        except Exception as e:
            return None, 'texture %d: conversion failed (%s)' % (q['sid'], e)
        out += c
    return bytes(out), None


LOC_NAME = {'pc': 'pc-w\\local\\locals.bin', 'xbox': 'xenon-w\\local\\locals.bin'}   # one entry per language (spec)


def loc_parse(b, endian):
    """locals.bin (tools/locals.py): u32 language, u32 n, u32 offset[n], NUL-terminated UTF-8 strings.
    Returns (language, strings, offsets)."""
    e = '>' if endian == 'be' else '<'
    lang, n = struct.unpack_from(e + 'II', b, 0)
    offs = struct.unpack_from(e + '%dI' % n, b, 8)
    return lang, [b[o:b.index(b'\0', o)] for o in offs], offs


def loc_wrap(s, width, rewrap):
    """tools/locals_wrap_desc.py: greedy word wrap at width characters with explicit '\n' (rewrap: the old line breaks
    joined first)"""
    import textwrap
    t = s.decode('utf-8')
    if rewrap: t = t.replace('\n', ' ')
    if len(t) <= width or ('\n' in t and not rewrap): return t.encode('utf-8') if rewrap else s
    return '\n'.join(textwrap.wrap(t, width=width, break_long_words=False, break_on_hyphens=False)).encode('utf-8')


def loc_build(entry, arcs, skip=()):
    """'loc' (issue #106): one language table of the port's local/locals.bin_NNN rebuilt on this PC from the player's PC
    table of that language (patch.000) and the DLC strings of the Xbox packs' tables (pack11 = the title update text,
    pack10): entry['loc'] = {pc: {archive, spec, md5}, packs: {archive: {spec, md5}}, n, zero_add, zero_del,
    ids: [[id, archive, Xbox index, wrap width, rewrap], ...], append: [rows like ids]}: the PC strings, the ids rows
    replaced by the Xbox string (wrapped by loc_wrap when width > 0), written like tools/locals.py write_pc (offset 0
    for the ids of the PC table's zero list plus zero_add minus zero_del, equal strings shared), then each append row's
    string added at the end and its id pointed at it (tools/locals.py rule_dir). Our metadata only: no text in the kit.
    skip: optional archives the player does not have (fallback(): their rows are left out). Returns (bytes, None) or
    (None, error)."""
    q = entry['loc']; tabs = {}
    for an, r in [(q['pc']['archive'], q['pc'])] + sorted(q['packs'].items()):
        if an in skip: continue
        a = arcs.get(an); kind = 'pc' if an in ('patch.000', 'bigfile.000') else 'xbox'
        b = a.read(LOC_NAME[kind], r['spec']) if a else None
        if b is None or md5(b) != r['md5']:
            return None, 'text table %s %08x in %s %s' % (LOC_NAME[kind], r['spec'], an, 'missing' if b is None else 'has a different MD5')
        tabs[an] = loc_parse(cdrm_decode(b, 'le' if kind == 'pc' else 'be'), 'le' if kind == 'pc' else 'be')
    lang, pc, offs = tabs[q['pc']['archive']]
    st = list(pc) + [b''] * (q['n'] - len(pc))
    for i, an, x, width, rewrap in q['ids']:
        if an not in tabs or x >= len(tabs[an][1]): return None, 'text %d: Xbox string %d missing in %s' % (i, x, an)
        st[i] = loc_wrap(tabs[an][1][x], width, rewrap) if width else tabs[an][1][x]
    zero = ({i for i, o in enumerate(offs) if o == 0} | set(q['zero_add'])) - set(q['zero_del'])
    hdr = 8 + 4 * len(st); body = bytearray(); out = []; seen = {}
    for i, s in enumerate(st):
        if i in zero: out.append(0); continue
        if s in seen: out.append(seen[s]); continue
        out.append(hdr + len(body)); seen[s] = out[-1]; body += s + b'\0'
    for i, an, x, width, rewrap in q.get('append', []):  # tools/locals.py rule_dir: a later text rule appends the string
        if an in skip: continue
        if an not in tabs or x >= len(tabs[an][1]): return None, 'text %d: Xbox string %d missing in %s' % (i, x, an)
        out[i] = hdr + len(body); body += (loc_wrap(tabs[an][1][x], width, rewrap) if width else tabs[an][1][x]) + b'\0'
    return struct.pack('<II', lang, len(st)) + struct.pack('<%dI' % len(st), *out) + bytes(body), None


OPTIONAL_ARCHIVES = ('pack1.000', 'pack2.000', 'TitleUpdate.000')   # Xbox files a player may not have (fallback())
PAD_NAME = (8, 0x48)                                    # padshocklib.tfb entry: 'PHI!', u32 version, char name[64], words


def pad_entries(b):
    """padshock\\padshocklib.tfb (tools/padshock_convert.py, PC byte order): (version, [(name, entry bytes)])"""
    ver, n = struct.unpack_from('<II', b, 0); out = []
    for k in range(n):
        size, off = struct.unpack_from('<II', b, 8 + 8 * k)
        out.append((b[off + PAD_NAME[0]:off + PAD_NAME[1]].split(b'\0')[0], b[off:off + size]))
    return ver, out


def pad_build(ver, ents):
    """padshock_convert.build: the entries sorted by name (the game's lookup is a binary search with stricmp)"""
    ents = sorted(ents, key=lambda e: e[0].lower())
    out = bytearray(struct.pack('<II', ver, len(ents))); off = 8 + 8 * len(ents)
    for nm, b in ents: out += struct.pack('<II', len(b), off); off += len(b)
    for nm, b in ents: out += b
    return bytes(out)


def pad_fallback(q, pc_bytes):
    """the port's own rumble entry q['name']: a copy of the player's PC entry q['donor'] under that name (name buffer
    zero-filled), added to the player's PC padshocklib.tfb"""
    ver, ents = pad_entries(pc_bytes)
    d = dict(ents).get(q['donor'].encode())
    if d is None: raise ValueError('rumble entry %s missing in your PC padshocklib.tfb' % q['donor'])
    nm = q['name'].encode()
    new = d[:PAD_NAME[0]] + nm.ljust(PAD_NAME[1] - PAD_NAME[0], b'\0') + d[PAD_NAME[1]:]
    return pad_build(ver, [e for e in ents if e[0] != nm] + [(nm, new)])


def fallback(entry, arcs, src_bytes):
    """issue #106: a file whose exact bytes need an Xbox file the player may not have (OPTIONAL_ARCHIVES:
    entry['fallback']['needs']) is built without it when it is missing, from the port's own recipe:
    'loc': the text table without the rows of the missing archives (text 5211, used by no DLC script, keeps the empty
    pack11 text); 'pad': the rumble library with the port's own entry (pad_fallback). Returns (bytes, 'fallback') or
    (None, error)."""
    q = entry['fallback']
    try:
        if q['kind'] == 'loc':
            b, why = loc_build(entry, arcs, skip=set(q['needs']) - set(arcs))
            if b is None: return None, why
        elif q['kind'] == 'pad': b = pad_fallback(q, src_bytes)
        else: return None, 'unknown fallback %s' % q['kind']
    except ValueError as e: return None, str(e)
    return (b, 'fallback') if md5(b) == q['md5'] else (None, 'fallback MD5 mismatch')


def conversions(entry, arcs, src_bytes=None):
    """Install-time conversions of the player's own Xbox files that join the patch source (issue #106 steps 3 and 4):
    'img': entry['img'] = {archive, name, spec, md5}, that Xbox '!WAR' image converted to the PC layout (image_convert.py);
    'conv': section_aux() of the source DRM (src_bytes); 'swap': swap_aux(), 'swapmix': swapmix_aux(), 'shd':
    shader_aux(), 'xtex': xtex_aux() of the source DRM; 'pcshd': pcshd_aux(), PC pixel shaders; 'shdr': shdr_aux(), the port's shader libraries rebuilt; 'xraw': entry['xraw'] =
    [{archive, name, spec, md5, op raw|swap32}, ...], Xbox files of the packs (object / unit lists) as they are or 32-bit
    swapped; 'loc': loc_build(), a language table of locals.bin; 'mulconv': entry['mulconv'] = {archive, name, spec,
    md5}, a cutscene .mul converted to a silent PC container (tools/lang_variants_build.stub_of: mul_convert.convert with
    the pinned unit ids of #142). Returns (bytes, None) or (None, error). The kit builder calls the very same function."""
    out = bytearray()
    raw = cdrm_decode(src_bytes, 'be') if any(k in entry['aux'] for k in ('conv', 'swap', 'swapmix', 'shd', 'xtex', 'shdr')) else None
    try:
        if 'conv' in entry['aux']: out += section_aux(raw)
        if 'swap' in entry['aux']: out += swap_aux(raw)
        if 'swapmix' in entry['aux']: out += swapmix_aux(raw)
        if 'shd' in entry['aux']: out += shader_aux(raw)
    except RuntimeError as e: return None, str(e)
    if 'xtex' in entry['aux']:
        b, why = xtex_aux(entry, arcs, raw)
        if b is None: return None, why
        out += b
    if 'pcshd' in entry['aux']:
        b, why = pcshd_aux(entry, arcs)
        if b is None: return None, why
        out += b
    if 'shdr' in entry['aux']:
        try: b, why = shdr_aux(entry, arcs, raw)
        except RuntimeError as e: return None, str(e)
        if b is None: return None, why
        out += b
    if 'mulconv' in entry['aux']:                          # a cutscene .mul: its Xbox record as a silent PC container
        q = entry['mulconv']; a = arcs.get(q['archive'])
        b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox stream %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        try: out += lang_tools().stub_of(entry['rel'], b)
        except (RuntimeError, ImportError) as e: return None, str(e)
    for q in (entry.get('xraw') or []) if 'xraw' in entry['aux'] else []:
        a = arcs.get(q['archive']); b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox file %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        out += swap32(b) if q['op'] == 'swap32' else b
    if 'loc' in entry['aux']:
        b, why = loc_build(entry, arcs)
        if b is None: return None, why
        out += b
    if 'img' in entry['aux']:
        q = entry['img']; a = arcs.get(q['archive'])
        b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox image %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        sys.path.insert(0, HERE)
        import image_convert as IC
        out += IC.xbox_to_pc(b)
    return bytes(out), None


def audio_tools():
    """tools/audio_fill.py of the repository (next to this file or in ../tools): the install-time audio of issue #106
    step 2 (.mul audio encoded for the game's decoder, Wave sections), with the XMA decoder of ffmpeg"""
    if 'audio' not in _CONV:
        d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'audio_fill.py'))), None)
        if d is None: raise RuntimeError('audio_fill.py (with mul_audio_nch.py, mul_audio.py, mul_convert.py, wave_convert.py, '
                                         'audio_parse.py, drm.py, names.py) is needed next to install_dlc.py or in the repository')
        sys.path.insert(0, os.path.abspath(d))
        import audio_fill
        _CONV['audio'] = audio_fill
    return _CONV['audio']


AUDIO_ZLIB_LEVEL = 6     # a DRM whose audio bytes differ from the reference cannot match its md5 at level 9 either:
                         # level 6 is ~3x faster for +0.5 % size (zlib, the game reads any level)


def fill_audio(entry, patched, src_bytes, arcs):
    """'audio' (issue #106 step 2): the patch gives the file with its audio muted (checked by MD5); the audio is decoded
    from the player's Xbox record with ffmpeg and encoded here. Returns (bytes, status): 'exact' (the reference MD5),
    'equivalent' (same content, other zlib), 'audio' (other audio bytes: ffmpeg's XMA decoder differs a little between
    PCs; every other byte is the reference's and every channel / Wave is within audio_fill.TOL_DB of the kit's SNR)"""
    AF = audio_tools(); q = entry['audio']
    if md5(patched) != q['muted_md5']: return None, 'muted MD5 mismatch'
    try:
        if q['kind'] == 'mul':
            x = q['xbox']; xd = arcs[x['archive']].read(x['name'], x['spec']) if x['archive'] in arcs else None
            if xd is None or md5(xd) != x['md5']:
                return None, 'Xbox audio %s in %s %s' % (x['name'], x['archive'], 'missing' if xd is None else 'has a different MD5')
            out, snr = AF.fill_mul(patched, xd, threads=_W.get('threads', 1)); ref = q['snr']
        else:
            out, snr = AF.fill_waves(patched, cdrm_decode(src_bytes, 'be'), q['waves'], q.get('mute', 1), q.get('hdr'))
            ref = [w[2] for w in q['waves']]
    except (ValueError, OSError) as e:
        return None, 'audio conversion failed (%s); is ffmpeg with the XMA decoder installed?' % str(e)[:200]
    bad = AF.quality(snr, ref)
    if bad:
        return None, 'audio quality below the kit (%s %d: %s dB, kit %s dB): a different ffmpeg? Please report its version.' % (
            'channel' if q['kind'] == 'mul' else 'Wave', bad[0], snr[bad[0]], ref[bad[0]])
    if entry['mode'] == 'cdrm':
        if md5(out) != entry['raw_md5']: return cdrm_encode(out, level=AUDIO_ZLIB_LEVEL), 'audio'
        enc = cdrm_encode(out)
        return enc, 'exact' if md5(enc) == entry['md5'] else 'equivalent'
    return out, 'exact' if md5(out) == entry['md5'] else 'audio'


def lang_tools():
    """tools/lang_variants_build.py of the repository (#142): the language files of the DLC cutscenes and voice lines"""
    if 'lang' not in _CONV:
        audio_tools()                                      # same folder, on sys.path
        import lang_variants_build
        _CONV['lang'] = lang_variants_build
    return _CONV['lang']


def build_languages(packs, stage, langs, jobs, check, dlc1_only):
    """the language files the kit lists (issue #106 step 2, #142), built from the player's packages into stage.
    Returns (written {rel: md5}, problems, seconds)."""
    LV = lang_tools()
    rows = [r for r in LV.read_list() if r['language'] in langs]
    pk = LV.Packages('')
    pk.packs = [packs[n] for n in ('pack11.000', 'pack10.000') if n in packs]   # the files the installer found
    if dlc1_only: rows = [r for r in rows if pk.records(LV.stream_of(r['path']))[0] == packs.get('pack10.000')]
    bad = []
    for r in rows:                                         # every record there before anything is built
        if int(r['spec'], 16) not in pk.records(LV.stream_of(r['path']))[1]:
            bad.append('%s: no %s record %s in your Xbox packages' % (r['path'], r['language'], r['spec']))
    if bad or check or not rows: return {}, bad, 0.0
    print('Building %d language files (%s) with %d processes' % (len(rows), ','.join(sorted(langs)), jobs), flush=True)
    reps, secs = LV.run(rows, pk, stage, jobs)
    res = LV.gate(rows, {r['path']: r for r in reps}, stage, walk=False)
    bad = ['%s: %s %s' % (x['path'], x['verdict'], x['note']) for x in res if x['verdict'] not in ('ok', 'ok-quality')]
    return {r['path']: r['md5'] for r in reps}, bad, secs


def build_old(entry, src_bytes, pc_bytes, pcsec_bytes=None, conv_bytes=None):
    """Patch source for one file (the kit builder calls the very same function). pcsec_bytes: pc_sections() output,
    conv_bytes: conversions() output."""
    if entry['mode'] == 'cdrm':
        raw = cdrm_decode(src_bytes, 'be' if entry['source']['kind'] == 'xbox' else 'le')
        old = bytearray(raw)
        if 'tex' in entry['aux']: old += tex_aux(raw)
        if 'pc' in entry['aux'] and pc_bytes is not None: old += cdrm_decode(pc_bytes, 'le')
    else:
        old = bytearray(src_bytes)
        if 'pc' in entry['aux'] and pc_bytes is not None: old += pc_bytes
    if any(k in entry['aux'] for k in ('img', 'conv', 'mulconv', 'swap', 'swapmix', 'shd', 'xtex', 'loc', 'xraw', 'pcshd', 'shdr')):
        if conv_bytes is None: raise ValueError('%s: install-time conversions not made' % entry['rel'])
        old += conv_bytes
    if 'pcsec' in entry['aux']:
        if pcsec_bytes is None: raise ValueError('%s: PC sections not read' % entry['rel'])
        old += pcsec_bytes
    if 'audio' in entry['aux']: old += bytes(AUDIO_ZEROS)
    return bytes(old)


def finish(entry, new):
    """Patched bytes -> final file bytes. Returns (bytes, status) with status 'exact' or 'equivalent'."""
    if entry['mode'] == 'cdrm':
        if md5(new) != entry['raw_md5']: return None, 'raw MD5 mismatch'
        out = cdrm_encode(new)
        return out, 'exact' if md5(out) == entry['md5'] else 'equivalent'   # 'equivalent' = same content, other zlib build
    return (new, 'exact') if md5(new) == entry['md5'] else (None, 'result MD5 mismatch')


# ------------------------------------------------------------------ progress
def _cost(f):
    """rough relative cost of a kit file (seconds on one laptop core) for the time-left estimate: the .mul audio is
    encoded block by block (~1 ms per 64 samples per channel), a DRM costs ~2 s per MB (textures, shaders, zlib) and
    ~0.04 s per Wave, everything else ~1 s"""
    q = f.get('audio') if 'audio' in f['aux'] else None
    if q and q['kind'] == 'mul': return f['size'] / 36 * 1e-3
    return 1.0 + f['size'] * 2e-6 + (0.04 * len(q['waves']) if q else 0)


def _hms(s):
    s = int(s); return '%d h %02d min' % (s // 3600, s // 60 % 60) if s >= 3600 else '%d min %02d s' % (s // 60, s % 60)


class Progress:
    """progress lines for the file phase: every 25 files, and at most every QUIET seconds while long files run, with
    the share of the estimated work done, the time left (extrapolated from the work done so far) and the running files
    (since they were handed to a process: one file per process may still wait in its queue)"""
    QUIET = 120

    def __init__(self, files, jobs):
        self.n, self.N, self.jobs = 0, len(files), jobs
        self.W, self.w = sum(_cost(f) for f in files) or 1.0, 0.0
        self.t0 = self.last = time.time(); self.running = {}

    def start(self, f):
        self.running.setdefault(f['rel'], (time.time(), _cost(f)))

    def done(self, f):
        self.n += 1; self.w += _cost(f); self.running.pop(f['rel'], None)
        if self.n % 25 == 0 or self.n == self.N: self.line()

    def tick(self):
        if time.time() - self.last >= self.QUIET: self.line()

    def line(self):
        now = time.time(); el = max(now - self.t0, 1e-3); rate = self.w / el / self.jobs   # work per second and process
        part = sum(c * min(0.9, (now - t) * rate / c) for t, c in self.running.values()) if self.w else 0.0
        frac = (self.w + part) / self.W                                       # running files count with their share
        msg = '  %d/%d files  %.0f%% of the work  %s' % (self.n, self.N, 100 * frac, _hms(el))
        if self.n < self.N and frac >= 0.02: msg += ', about %s left' % _hms(el * (1 - frac) / frac)
        run = sorted(self.running.items(), key=lambda kv: kv[1])[:self.jobs]
        if run and self.n < self.N:
            msg += '  | running: ' + ', '.join('%s (%s)' % (os.path.basename(r), _hms(now - t)) for r, (t, c) in run)
        print(msg, flush=True); self.last = now


# ------------------------------------------------------------------ per-file work (runs in worker processes)
_W = {}


def _init_worker(pack_paths, game, kit, stage, check, ffmpeg=None, threads=1):
    if ffmpeg: audio_tools().set_ffmpeg(ffmpeg)
    _W['threads'] = threads                            # encode threads per worker for the .mul audio (same bytes)
    arcs = {k: Archive(q, 'be') for k, q in pack_paths.items()}
    arcs['patch.000'] = Archive(os.path.join(game, 'patch.000'), 'le')
    arcs['bigfile.000'] = Archive(os.path.join(game, 'bigfile.000'), 'le')
    import bsdiff4
    _W.update(arcs=arcs, kit=kit, stage=stage, check=check, bsdiff4=bsdiff4)


def _process_file(f):
    """Rebuild one kit file. Returns dict(rel, err, st, h). The result is written straight to the stage folder."""
    arcs, kit, stage, check = _W['arcs'], _W['kit'], _W['stage'], _W['check']
    s = f['source']
    if s is None:                                     # port-authored text (MD5.txt, notes): shipped as is
        if check: return dict(rel=f['rel'], err=None)
        tb = open(os.path.join(kit, f['patch']), 'rb').read(); st = 'exact' if md5(tb) == f['md5'] else 'bad'
    else:
        sb = arcs[s['archive']].read(s['name'], s['spec']) if s['archive'] in arcs else None
        if sb is None or md5(sb) != s['md5']:
            return dict(rel=f['rel'], err='%s: source %s in %s %s' % (f['rel'], s['name'], s['archive'], 'missing' if sb is None else 'has a different MD5 (different game/DLC version?)'))
        if f.get('fallback') and not all(n in arcs for n in f['fallback']['needs']):   # optional Xbox file missing
            if check: return dict(rel=f['rel'], err=None)
            tb, st = fallback(f, arcs, sb)
            if tb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], st))
            out = os.path.join(stage, f['rel']); os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as fo: fo.write(tb)
            h = md5_file(out)
            if h != md5(tb): return dict(rel=f['rel'], err='%s: written file differs from memory (disk problem?)' % f['rel'])
            return dict(rel=f['rel'], err=None, st=st, h=h)
        pb = None
        if f.get('pc_also'):
            q = f['pc_also']; pb = arcs[q['archive']].read(q['name'], q['spec'])
            if pb is None or md5(pb) != q['md5']: return dict(rel=f['rel'], err='%s: PC file %s missing or different' % (f['rel'], q['name']))
        xb = None
        if 'pcsec' in f['aux']:
            xb, why = pc_sections(f, arcs)
            if xb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], why))
        cb, why = conversions(f, arcs, sb)
        if cb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], why))
        old = build_old(f, sb, pb, xb, cb)                      # also in --check: catches numpy/Python conversion drift before installing
        if f.get('old_md5') and md5(old) != f['old_md5']:
            why = ''
            if f.get('tex_md5') and 'tex' in f['aux']:
                why = ' (texture conversion differs: numpy %s)' % __import__('numpy').__version__ if md5(tex_aux(cdrm_decode(sb, 'be'))) != f['tex_md5'] else ' (decompression differs)'
            return dict(rel=f['rel'], err='%s: converted source differs from the kit%s. Please report your Python and numpy versions.' % (f['rel'], why or ' (numpy/python difference?)'))
        if check: return dict(rel=f['rel'], err=None)
        new = _W['bsdiff4'].patch(old, open(os.path.join(kit, f['patch']), 'rb').read())
        tb, st = fill_audio(f, new, sb, arcs) if 'audio' in f['aux'] else finish(f, new)
        if tb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], st))
    if st == 'bad': return dict(rel=f['rel'], err='%s: kit file damaged' % f['rel'])
    out = os.path.join(stage, f['rel']); os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'wb') as fo: fo.write(tb)
    h = md5_file(out)                                  # re-read from disk: catches disk/antivirus problems
    if h != md5(tb): return dict(rel=f['rel'], err='%s: written file differs from memory (disk problem?)' % f['rel'])
    return dict(rel=f['rel'], err=None, st=st, h=h)


def _process_safe(f):
    try: return _process_file(f)
    except Exception as e: return dict(rel=f['rel'], err='%s: unexpected error %s: %s' % (f['rel'], type(e).__name__, e))


# ------------------------------------------------------------------ install
def find_file(root, name):
    for dp, dn, fn in os.walk(root, followlinks=True):
        for f in fn:
            if f.lower() == name.lower(): return os.path.join(dp, f)
    return None


def load_record(g):
    p = os.path.join(g, RECORD)
    return json.load(open(p)) if os.path.isfile(p) else None


def verify(g, rec):
    bad = []
    for rel, h in rec['files'].items():
        p = os.path.join(g, 'mods', rel)
        if not os.path.isfile(p): bad.append('missing: mods/' + rel)
        elif md5_file(p) != h: bad.append('changed: mods/' + rel)
    for rel, h in rec.get('extra', {}).items():
        p = os.path.join(g, rel)
        if not os.path.isfile(p) or md5_file(p) != h: bad.append('missing/changed: ' + rel)
    if rec.get('extras'): bad += extras_module().verify(g, rec)
    return bad


def extras_module():
    sys.path.insert(0, HERE)
    import tru_extras
    return tru_extras


def restore(g):
    rec = load_record(g)
    if not rec: sys.exit('No %s in %s: nothing to restore (or it was not installed with this installer).' % (RECORD, g))
    ts = time.strftime('%Y%m%d_%H%M%S')
    if rec.get('extras'):
        for ln in extras_module().remove(g, rec, sorted(rec['extras']), ts): print(ln)
    mods = os.path.join(g, 'mods')
    if os.path.isdir(mods):
        os.rename(mods, os.path.join(g, 'mods_removed_' + ts)); print('installed mods/ moved to mods_removed_' + ts)
    if rec.get('mods_backup') and os.path.isdir(os.path.join(g, rec['mods_backup'])):
        os.rename(os.path.join(g, rec['mods_backup']), mods); print('previous mods/ restored from', rec['mods_backup'])
    if rec.get('exe_backup'):
        bk = os.path.join(g, rec['exe_backup'])
        if os.path.isfile(bk):
            shutil.copy2(os.path.join(g, 'tru.exe'), os.path.join(g, 'tru.exe.removed_' + ts))
            shutil.copy2(bk, os.path.join(g, 'tru.exe')); print('tru.exe restored from', rec['exe_backup'])
    for rel in rec.get('credits', []):
        p = os.path.join(g, rel)
        if os.path.isfile(p): os.rename(p, p + '.removed_' + ts); print(rel, 'renamed to', os.path.basename(p) + '.removed_' + ts)
    os.rename(os.path.join(g, RECORD), os.path.join(g, RECORD + '.restored_' + ts))
    print('Restore done. Nothing was deleted: the removed files carry the suffix _%s.' % ts)


def run_credits(a, g):
    """End credits: credits_convert.py (ffmpeg + RAD Video Tools, Windows). The .bik is never shipped: it is made here."""
    made = []
    conv = os.path.join(HERE, 'credits_convert.py')
    if not os.path.isfile(conv): print('credits_convert.py missing next to install_dlc.py: credits skipped'); return made
    for n in ('1', '2'):
        if n == '2' and a.dlc1_only: continue
        out = os.path.join(g, 'movies', 'credits_DLC%s.bik' % n)
        if os.path.isfile(out) and not a.redo_credits: print('movies/credits_DLC%s.bik already there (use --redo-credits to rebuild)' % n); continue
        cmd = [sys.executable, conv, '--dlc', n, a.dlc, '-o', os.path.join(g, 'trudlcport_credits'), '--game-dir', g]
        for k in ('rad', 'ffmpeg', 'ffprobe'):
            if getattr(a, k): cmd += ['--' + k, getattr(a, k)]
        print('\n> credits DLC%s (5-20 min, ~1.5 GB free space needed)' % n)
        r = subprocess.call(cmd)
        if r == 0 and os.path.isfile(out): made.append('movies/credits_DLC%s.bik' % n)
        else: print('Credits DLC%s FAILED (see trudlcport_credits/credits_convert.log). The DLC still installs, but WITHOUT this movie the '
                    'game hangs on a black screen after the final cutscene.' % n)
    return made


def plan_extras(a, exe_bytes, defaults=True):
    """(tru_extras, ready, notes, problems): the extras of this run fetched and checked against exe_bytes, nothing
    written. Without the extras folder (installer used outside the repository) only an explicit --extra is a problem."""
    if a.no_extras: return None, [], [], []
    try:
        X = extras_module()
        ex = X.load(a.extras_manifests or X.EXTRAS, fetch=not a.offline)
    except Exception as e:
        why = 'extras not available here (%s)' % e
        return None, [], ([] if a.extra else [why]), ([why] if a.extra else [])
    try:
        chosen = X.choose(ex, a.extra, a.no_extra, a.allow_cheats, defaults)
        ready, notes, bad = X.prepare(chosen, set(a.extra), exe_bytes, a.extras_dir, download=not a.offline, dlc=a.dlc)
    except X.Problem as e:
        return X, [], [], [str(e)]
    return X, ready, notes, bad


def list_extras(a):
    X = extras_module()
    try: ex = X.load(a.extras_manifests or X.EXTRAS, fetch=not a.offline)
    except Exception as e: sys.exit('extras: %s' % e)
    exe = rec = None
    if a.game:
        p = os.path.join(a.game, 'tru.exe')
        exe = open(p, 'rb').read() if os.path.isfile(p) else None; rec = load_record(a.game)
        print('Gate against %s (md5 %s)' % (p, md5(exe)) if exe else 'No tru.exe in %s: no gate' % a.game)
    for ln in X.format_rows(X.rows(ex, rec, exe, a.extras_dir), a.allow_cheats): print(ln)


def extras_only(a, g):
    """--extras-only: add (--extra) or remove (--no-extra) extras on an installed, intact build"""
    rec = load_record(g)
    if not rec: sys.exit('No install record (%s) in %s: install the DLC first' % (RECORD, g))
    if not a.extra and not a.no_extra: sys.exit('--extras-only needs --extra <id> and/or --no-extra <id>')
    a.no_extra, drop = [], a.no_extra
    exe = open(os.path.join(g, 'tru.exe'), 'rb').read()
    X, ready, notes, bad = plan_extras(a, exe, defaults=False) if a.extra else (extras_module(), [], [], [])
    for n in notes: print('note:', n)
    bad += [b for b in verify(g, rec) if '(extra ' not in b]
    if not bad and a.check: bad += X.check_data(ready, g)
    if bad:
        print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]; sys.exit(1)
    if a.check: print('Extras OK: %s' % (', '.join(r['extra']['id'] for r in ready) or 'nothing to install')); return
    ts = time.strftime('%Y%m%d_%H%M%S')
    for ln in X.remove(g, rec, [i for i in drop if i in rec.get('extras', {})], ts) + X.install(g, rec, ready, ts): print(ln)
    json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    bad2 = verify(g, rec)
    print('Final check of the installed files:', 'OK' if not bad2 else '%d problems: %s' % (len(bad2), bad2[:5]))
    sys.exit(1 if bad2 else 0)


def main():
    if '--wizard' in sys.argv[1:]:
        sys.path.insert(0, HERE)
        import tru_wizard
        return tru_wizard.main([x for x in sys.argv[1:] if x != '--wizard'])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--wizard', action='store_true', help='guided mode (tru_wizard.py): finds the game, asks for the folders, checks, installs')
    ap.add_argument('--game', help='PC game folder (contains tru.exe, bigfile.000, patch.000)')
    ap.add_argument('--dlc', help='folder with the Xbox 360 DLC files (searched recursively for pack10.000, pack11.000, credits_DLC*.wmv; '
                    'optional: pack1.000, pack2.000, TitleUpdate.000)')
    ap.add_argument('--xbox-tu', help='optional: the Xbox title update TitleUpdate.000 (or its folder) if it is not under --dlc: the '
                    'exact DLC 1 rumble entry; without it the port\'s own entry is used')
    ap.add_argument('--kit', default=os.path.join(HERE, 'kit'), help='folder with manifest.json and patches/')
    ap.add_argument('--check', action='store_true', help='verify all inputs, write nothing')
    ap.add_argument('--no-exe', action='store_true', help='do not patch tru.exe')
    ap.add_argument('--exe-source', help='Steamless output of your tru.exe (default: <game>/tru.exe.unpacked.exe or an already unpacked tru.exe)')
    ap.add_argument('--dlc1-only', action='store_true', help='UNTESTED: skip the Lara\'s Shadow files (pack11.000 not needed)')
    ap.add_argument('--credits', action='store_true', help='also build movies/credits_DLC1.bik and credits_DLC2.bik (Windows, ffmpeg + RAD Video Tools)')
    ap.add_argument('--redo-credits', action='store_true'); ap.add_argument('--rad'); ap.add_argument('--ffmpeg'); ap.add_argument('--ffprobe')
    ap.add_argument('--jobs', '-j', type=int, default=0, help='parallel worker processes (default: CPU cores, max 8; 1 = sequential). Lower it if '
                    'the PC runs out of RAM: the CPUs it leaves free encode the audio as threads (no extra RAM); the language files then use every CPU')
    ap.add_argument('--reinstall', action='store_true', help='install again even if the same build is installed and intact')
    ap.add_argument('--languages', default='EN,FR,DE,IT,ES', help='speech languages of the DLC cutscenes / voice lines to build '
                    '(when the kit lists them; default all five; the game falls back to English for the others)')
    ap.add_argument('--no-languages', action='store_true', help='build no language files (every language then hears English)')
    ap.add_argument('--verify', action='store_true', help='re-check the installed files against the install record')
    ap.add_argument('--restore', action='store_true', help='undo the last install (old mods/, tru.exe; credits renamed; extras taken out)')
    ap.add_argument('--list-extras', action='store_true', help='list the extras (with --game: gate against its tru.exe, installed ones)')
    ap.add_argument('--extra', action='append', default=[], metavar='ID', help='install this extra too (repeatable)')
    ap.add_argument('--no-extra', action='append', default=[], metavar='ID', help='do not install this extra, also a default one (repeatable); with --extras-only: remove it')
    ap.add_argument('--no-extras', action='store_true', help='no extras at all, not even the default ones')
    ap.add_argument('--extras-only', action='store_true', help='only add / remove extras on an installed build (needs --extra / --no-extra)')
    ap.add_argument('--extras-dir', help='folder with extras files: release files (checked against their SHA-256) or local builds')
    ap.add_argument('--allow-cheats', action='store_true', help='allow extras of the cheat category')
    ap.add_argument('--offline', action='store_true', help='never download (extras only from --extras-dir or the cache)')
    ap.add_argument('--extras-manifests', help=argparse.SUPPRESS)          # tests: another folder of extra.json manifests
    a = ap.parse_args()
    g = a.game
    if a.list_extras: return list_extras(a)
    if not g: ap.error('--game is required (or --wizard / --list-extras)')
    if a.restore: return restore(g)
    if a.extras_only: return extras_only(a, g)
    if a.verify:
        rec = load_record(g)
        if not rec: sys.exit('No install record (%s) in %s' % (RECORD, g))
        bad = verify(g, rec)
        n = len(rec['files']) + len(rec.get('extra', {})) + sum(len(x['files']) for x in rec.get('extras', {}).values())
        print('Installed build %s: %d files checked%s, %s' % (rec['build'], n, ' (extras: %s)' % ', '.join(sorted(rec['extras'])) if rec.get('extras') else '',
                                                          'all OK' if not bad else '%d problems' % len(bad)))
        for b in bad[:50]: print('  ' + b)
        sys.exit(1 if bad else 0)
    if not a.dlc: sys.exit('--dlc is required to install')
    try:
        import bsdiff4
    except ImportError:
        sys.exit('Missing module: run   python -m pip install bsdiff4 numpy')
    man = json.load(open(os.path.join(a.kit, 'manifest.json')))
    if man.get('format') not in FORMATS_READ: sys.exit('This installer reads kits of format %s (this kit: %s). Use the install_dlc.py that came with the kit.' % (
        '/'.join(map(str, FORMATS_READ)), man.get('format')))
    unknown = {k for f in man['files'] for k in f['aux']} - KNOWN_AUX
    if unknown: sys.exit('This kit needs a newer install_dlc.py (unknown patch sources: %s). Use the install_dlc.py that came with the kit.' % (
        ', '.join(sorted(unknown))))
    ffmpeg = None
    langs = set() if a.no_languages or not man.get('lang_variants') else {x.strip().upper() for x in a.languages.split(',') if x.strip()}
    if langs - {'EN', 'FR', 'DE', 'IT', 'ES'}: sys.exit('--languages: only EN, FR, DE, IT, ES have speech in the Xbox DLC')
    if langs or any('audio' in f['aux'] for f in man['files']):   # the DLC audio is built on this PC (issue #106 step 2)
        try: AF = audio_tools()
        except (RuntimeError, ImportError) as e: sys.exit('The audio step needs the repository tools: %s' % e)
        if a.ffmpeg: AF.set_ffmpeg(a.ffmpeg)
        okf, why = AF.ffmpeg_ok()
        if not okf: sys.exit('The DLC audio is converted on your PC and needs ffmpeg with the XMA decoder (not shipped with the kit): '
                             '%s. Install ffmpeg (e.g. winget install Gyan.FFmpeg) or pass --ffmpeg "<...\\ffmpeg.exe>".' % why)
        ffmpeg = why; print('ffmpeg for the audio:', ffmpeg)
    if any(k in f['aux'] for f in man['files'] for k in ('tex', 'img')):
        try:
            import numpy  # noqa: F401  (tex_convert.py, image_convert.py)
        except ImportError:
            sys.exit('Missing module: run   python -m pip install numpy')
    print('Reference build:', man['build'])
    rec = load_record(g)
    if a.credits and rec and rec.get('build') == man['build'] and not a.check and not a.reinstall:
        bad = verify(g, rec)
        if not bad:                                      # same build already installed and intact: only (re)build the credits
            print('Build %s is already installed and intact: only the credits are built (use --reinstall to install again).' % man['build'])
            rec['credits'] = sorted(set(rec.get('credits', []) + run_credits(a, g)))
            json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1); return
        print('Installed files differ from the record (%d problems): installing again.' % len(bad))
    for f in ('tru.exe', 'bigfile.000', 'patch.000'):
        if not os.path.isfile(os.path.join(g, f)): sys.exit('Not a TRU game folder (missing %s): %s' % (f, g))
    packs = {}
    for p in ('pack10.000', 'pack11.000'):
        q = find_file(a.dlc, p)
        if q: packs[p] = q; print('found', p, '->', q)
    if 'pack10.000' not in packs: sys.exit('pack10.000 (Beneath the Ashes) not found under %s' % a.dlc)
    if 'pack11.000' not in packs and not a.dlc1_only:
        sys.exit('pack11.000 (Lara\'s Shadow) not found under %s.\nThe shared files of this build are made for both DLCs; '
                 'use --dlc1-only to install without it (UNTESTED).' % a.dlc)
    for p in OPTIONAL_ARCHIVES:                            # optional: exact Xbox bytes of two small parts (fallback())
        d = a.xbox_tu if p == 'TitleUpdate.000' and a.xbox_tu else a.dlc
        q = find_file(d, p) if os.path.isdir(d) else (d if os.path.basename(d).lower() == p.lower() else None)
        if q: packs[p] = q; print('found', p, '->', q, '(optional)')
    opt = sorted({n for f in man['files'] for n in (f.get('fallback') or {}).get('needs', [])} - set(packs))
    if opt: print('Not found (optional): %s. The port\'s own version is used for the parts that need them.' % ', '.join(opt))
    ts = time.strftime('%Y%m%d_%H%M%S'); stage = os.path.join(g, 'mods.new_' + ts)
    ok = skip = 0; bad = []; equiv = []; res = {}
    for f in man.get('pc_original') or []:                 # used as the player has it: checked, never written to mods/
        a0 = Archive(os.path.join(g, f['archive']), 'le')
        b = a0.read(f['name'], f['spec'])
        if b is None or md5(b) != f['md5']:
            bad.append('%s: the game\'s own %s in %s is %s (different game version?)' % (
                f['rel'], f['name'], f['archive'], 'missing' if b is None else 'different (MD5 %s)' % md5(b)))
    if man.get('pc_original'): print('%d file(s) come from your PC game unchanged: %s' % (
        len(man['pc_original']), ', '.join(f['rel'] for f in man['pc_original'])))
    todo = [f for f in man['files'] if not (a.dlc1_only and f['dlc'] == 'dlc2')]
    skip = len(man['files']) - len(todo)
    jobs = a.jobs if a.jobs > 0 else min(os.cpu_count() or 1, 8)
    jobs = max(1, min(jobs, len(todo) or 1))
    threads = max(1, (os.cpu_count() or 1) // jobs)   # CPUs the processes leave free: threads (no extra RAM)
    print('Processing %d files with %d worker process%s%s' % (len(todo), jobs, '' if jobs == 1 else 'es',
          ', %d audio encode threads each' % threads if threads > 1 else ''), flush=True)
    initargs = (packs, g, a.kit, stage, a.check, ffmpeg, threads)
    order = sorted(todo, key=lambda f: (-('audio' in f['aux']), -f['size']))   # the audio encodes are the long ones: first
    prog = Progress(order, jobs)
    def note(r, f):
        res[r['rel']] = r; prog.done(f)
    if jobs == 1:
        _init_worker(*initargs)
        for f in order: prog.start(f); note(_process_safe(f), f)
    else:
        from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
        with ProcessPoolExecutor(max_workers=jobs, initializer=_init_worker, initargs=initargs) as ex:
            futs = {ex.submit(_process_safe, f): f for f in order}; pending = set(futs)
            while pending:
                fin, pending = wait(pending, timeout=15, return_when=FIRST_COMPLETED)
                for fu in fin: note(fu.result(), futs[fu])
                for fu in pending:
                    if fu.running(): prog.start(futs[fu])
                prog.tick()
    written = {}; reenc = []; fell = []
    for f in todo:                                         # manifest order, so messages and the record are deterministic
        r = res[f['rel']]
        if r['err']: bad.append(r['err']); continue
        ok += 1
        if not a.check:
            written[f['rel']] = r['h']
            if r['st'] == 'equivalent': equiv.append(f['rel'])
            if r['st'] == 'audio': reenc.append(f['rel'])
            if r['st'] == 'fallback': fell.append(f['rel'])
    lang_written = {}
    if langs and not bad:                                  # the language files (#142): after the plain files, same stage
        ljobs = jobs if jobs == 1 else max(jobs, min(os.cpu_count() or 1, 8))   # these processes only encode: little RAM
        lang_written, lbad, lsecs = build_languages(packs, stage, langs, ljobs, a.check, a.dlc1_only)
        bad += lbad
        if lang_written: print('  %d language files in %.0f s' % (len(lang_written), lsecs), flush=True)
        if not a.check: written.update(lang_written)
    exe_out = exe_new = None
    x = man.get('exe')
    if x and not a.no_exe:
        cur = md5_file(os.path.join(g, 'tru.exe'))
        if cur == x['md5']: print('tru.exe is already the patched one')
        else:
            cands = [a.exe_source] if a.exe_source else [os.path.join(g, n) for n in (
                'tru.exe.unpacked.exe', 'tru.exe', 'tru.exe.steam_original.unpacked.exe', 'tru.exe.steamless_original')]
            sp = next((c for c in cands if c and os.path.isfile(c) and md5_file(c) == x['source']['md5']), None)
            sb = open(sp, 'rb').read() if sp else None
            if not sp:                                     # GOG: the exe itself, normalised to the Steamless output
                for c in cands:
                    if c and os.path.isfile(c) and md5_file(c) == GOG_EXE_MD5:
                        nb = gog_to_steamless(open(c, 'rb').read())
                        if nb is not None and md5(nb) == x['source']['md5']:
                            sp, sb = c, nb; print('tru.exe: GOG exe found (%s), used without Steamless' % c); break
            if not sp and os.path.isfile(os.path.join(g, 'tru.exe.steam_original')) and cur != STEAM_EXE_MD5:
                bad.append('tru.exe: your tru.exe was patched by an older build of this port (MD5 %s). Run Steamless (default options) on '
                           'tru.exe.steam_original: it writes tru.exe.steam_original.unpacked.exe (MD5 %s), then start again.' % (cur, x['source']['md5']))
            elif not sp:
                bad.append('tru.exe: need the Steamless-unpacked v1.1 exe (MD5 %s) or the GOG exe (MD5 %s). Your tru.exe is %s%s. '
                           'Steam: run Steamless on tru.exe with default options (it writes tru.exe.unpacked.exe next to it) and '
                           'start again, or use --no-exe.' % (
                               x['source']['md5'], GOG_EXE_MD5, cur, ' (the Steam original, as expected)' if cur == STEAM_EXE_MD5 else ''))
            else:                                          # also in --check: the extras gate needs the exe this install leaves
                tb = bsdiff4.patch(sb, open(os.path.join(a.kit, x['patch']), 'rb').read())
                if md5(tb) != x['md5']: bad.append('tru.exe: result MD5 mismatch')
                elif a.check: exe_new = tb; ok += 1
                else: exe_out = tb
    exe_after = exe_out or exe_new or open(os.path.join(g, 'tru.exe'), 'rb').read()
    X, xready, xnotes, xbad = plan_extras(a, exe_after)
    for n in xnotes: print('note:', n)
    bad += xbad
    if X and a.check and not bad: bad += X.check_data(xready, g)
    if bad:
        print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]
        if os.path.isdir(stage): shutil.rmtree(stage)
        sys.exit(1)
    if a.check:
        print('\nAll inputs OK (%d files verified, %d DLC2 files skipped%s). Run again without --check to install.' % (
            ok, skip, '; extras ready: %s' % ', '.join(r['extra']['id'] for r in xready) if xready else '')); return
    old = rec
    rec = dict(build=man['build'], kit_format=man['format'], time=ts, files=written, extra={}, mods_backup=None, exe_backup=None, credits=[],
               equivalent=equiv, audio_reencoded=reenc, fallback=fell, dlc1_only=a.dlc1_only, languages=sorted(langs) if lang_written else [])
    mods = os.path.join(g, 'mods')
    if os.path.isdir(mods):
        rec['mods_backup'] = 'mods_backup_' + ts; os.rename(mods, os.path.join(g, rec['mods_backup'])); print('old mods/ kept as', rec['mods_backup'])
    os.rename(stage, mods)
    if exe_out:
        bk = 'tru.exe.before_trudlcport_' + ts
        shutil.copy2(os.path.join(g, 'tru.exe'), os.path.join(g, bk)); rec['exe_backup'] = bk
        if not os.path.isfile(os.path.join(g, 'tru.exe.steam_original')) and md5_file(os.path.join(g, 'tru.exe')) == STEAM_EXE_MD5:
            shutil.copy2(os.path.join(g, 'tru.exe'), os.path.join(g, 'tru.exe.steam_original'))
        with open(os.path.join(g, 'tru.exe'), 'wb') as fo: fo.write(exe_out)
        if md5_file(os.path.join(g, 'tru.exe')) != x['md5']: print('WARNING: tru.exe on disk differs after writing (antivirus?)')
        rec['extra']['tru.exe'] = x['md5']; print('tru.exe patched (previous one kept as %s)' % bk)
    json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    if old and old.get('extras'):                          # the extras of the previous install are taken out, then this run's go in
        for ln in extras_module().remove(g, old, sorted(old['extras']), ts): print(ln)
    if X and xready:
        rec['extras'] = {}
        try:
            for ln in X.install(g, rec, xready, ts): print(ln)
        except OSError as e: print('EXTRAS FAILED: %s (the core install is complete; --restore takes everything out)' % e)
        json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    if a.credits:
        rec['credits'] = run_credits(a, g)
        json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    print('\nInstalled: %d files (%d DLC2 files skipped).%s' % (ok, skip, (' %d DRM are content-identical but recompressed by a different '
          'zlib build: fine.' % len(equiv)) if equiv else '') + ((' %d files have audio encoded on this PC with bytes other than the '
          'reference (ffmpeg rounding; quality checked): fine.' % len(reenc)) if reenc else '') + ((' %d files use the port\'s own '
          'version of a part your Xbox files do not have (%s): see README.' % (len(fell), ', '.join(fell))) if fell else ''))
    bad2 = verify(g, rec)
    print('Final check of the installed files:', 'OK' if not bad2 else '%d problems: %s' % (len(bad2), bad2[:5]))
    for n in ('1', '2'):
        if n == '2' and a.dlc1_only: continue
        if not os.path.isfile(os.path.join(g, 'movies', 'credits_DLC%s.bik' % n)):
            print('NOTE: movies/credits_DLC%s.bik is missing. It is REQUIRED to finish the DLC (without it the game stays on a black screen '
                  'after the final cutscene). Build it with --credits (Windows, RAD Video Tools) - see README.' % n)
    for need in ('ModLoader.asi', 'binkw32.dll'):
        if not os.path.isfile(os.path.join(g, need)): print('WARNING: %s not found in the game folder: install ModLoader (see README).' % need)
    bk = os.path.join(g, 'binkw32.dll')
    if os.path.isfile(bk) and md5_file(bk) == RAD_BINK_MD5:
        print('WARNING: binkw32.dll is the original RAD Bink DLL, not an ASI loader: ModLoader will not load and the DLC will not '
              'appear. Install ModLoader\'s binkw32.dll proxy (see INSTALL).')
    print('Undo at any time with:  python install_dlc.py --game "%s" --restore' % g)


if __name__ == '__main__':
    main()
