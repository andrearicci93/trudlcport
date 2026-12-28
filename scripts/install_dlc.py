#!/usr/bin/env python3
"""Install the Tomb Raider: Underworld Xbox 360 DLC port (Beneath the Ashes + Lara's Shadow) on the PC game (Steam or GOG).

What it builds by is a kit (--kit, formats 2 - 4: binary patches) or, when the repository has one, its build plan (docs/data/install_plan,
tools/install_plan.py: places, numbers, checksums and the port's own corrections, no game data); "kit" below means either. Every output file is rebuilt on YOUR machine from YOUR OWN files:
  * the PC game (Steam, v1.1): bigfile.000-003, patch.000 and tru.exe unpacked with Steamless (default options are fine,
    see README); GOG: its tru.exe is used as it is (no Steamless). The port's tru.exe is made from that exe with the exe
    catalogue and recipe of this repository (docs/data/exe_patches.json, exe_range_recipe.json, tools/exe_from_catalogue.py)
    and a few values of your pack11.000; a kit's own exe patch is only used when its exe is not in the catalogue,
  * the Xbox 360 DLC packages: pack10.000 (Beneath the Ashes) and pack11.000 (Lara's Shadow), unpacked or still in the packages as the
    console has them (tru_packages.py takes the files out, into a folder of their own),
  * credits_DLC1.wmv / credits_DLC2.wmv of the same packages (end credits, made into .bik movies here: credits_convert.py).
How: each DRM is decompressed, its Xbox textures are converted on your PC (tex_convert.py), then the corrections of the plan (a
kit: a binary patch, bsdiff4) turn that into the PC file, which is recompressed. DRM sections the port takes unchanged from the base game (animations,
shader libraries, ...) are read from YOUR patch.000 / bigfile.000 (format 3, 'pcsec': only their location is in the kit).
The menu images are converted from YOUR Xbox files on this PC (image_convert.py, 'img'), so are the meshes and animations
of the Xbox DRMs ('conv': the repository's mesh_convert.py / terrain_convert.py / convert_generic.py), their other sections
in PC byte order ('swap', 'fieldtyp', older kits 'swaptyp', 'swapmix' and, for the costume packs, 'dtpmask'), the
control files of the music ('musconv'); from all these pieces the whole DRM is laid out ('layout', tools/pc_layout.py), so the
patch only corrects single values; the DRMs' pixel shaders translated to D3D9 ('shd': work/ws/shader4/xenos2sm3.py) with
the PC pixel shaders of YOUR archives the port's shaders resemble ('pcshd'), the port's shader libraries rebuilt from the
translated Xbox pixel and vertex shaders and PC shaders ('shdr', 'xvs'), the textures the port took from other Xbox
DRMs, renumbered or re-encoded ('xtex'), the six text tables from YOUR PC and Xbox tables ('loc') and the object / unit
lists next to YOUR Xbox ones ('xraw'); files the port takes unchanged from the base game are not written at all: the
game reads your own copy in bigfile.000 ('pc_original'). The DLC audio is not in the kit either: the patches build every file
with its audio muted, and the audio is decoded from YOUR Xbox files with ffmpeg and encoded on this PC ('audio',
tools/audio_fill.py); ffmpeg with the XMA decoder is needed (not shipped: --ffmpeg, TRU_FFMPEG or PATH). When the kit
lists them, the DLC cutscenes and voice lines in the other speech languages (<name>.mul_002 French ... _016 Spanish,
tools/lang_variants_build.py, docs/data/lang_variants_md5.tsv) are built the same way from YOUR Xbox files.
Every source, every intermediate and every written file is checked against the MD5 in manifest.json. Nothing is deleted:
the old mods/ and tru.exe are kept, and --restore puts them back.

Requirements: Python 3.9+,   python -m pip install bsdiff4 numpy,   and ffmpeg (https://ffmpeg.org) for the audio;
  tools/native/trufast.dll (.so, .dylib) is optional: the same files, many times faster
Usage:
  python install_dlc.py --game "<game folder>" --dlc "<folder with the Xbox DLC files>" --check   verify only (builds all, writes nothing)
  python install_dlc.py --game ... --dlc ... --check-inputs                  only the checks before a build: seconds
  python install_dlc.py --game ... --dlc ...                                 install (DLC1 + DLC2); the same build already
                                                       installed and intact: "nothing to do" (--reinstall installs it again)
                                                       the end credits are made too when they are not there (--no-credits:
                                                       not; --redo-credits: again)
  python install_dlc.py --game ... --verify                                  re-check the installed files against the record
  python install_dlc.py --game ... --restore                                 undo the last install (mods/, tru.exe, credits, extras)
  python install_dlc.py --wizard                                             guided mode: finds the game, asks, checks, installs
Options: --no-exe (keep tru.exe), --dlc1-only (UNTESTED: skip DLC2 files; without pack11.000 only with --no-exe or a kit with
         an exe patch: the port's tru.exe takes a few values from it),
         --languages EN,FR,DE,IT,ES (the speech languages to build; default all five), --no-languages,
         --fetch-tools (a missing ffmpeg / Steamless is downloaded, tru_tools.py; never with --offline).
Extras (tru_extras.py, extras/README.md): --list-extras [--game ...] shows them with their state; an install also installs
the extras marked default "on" (the 60 fps limiter) and every --extra <id>, minus --no-extra <id>; --extras-only adds or
removes extras on an installed build; --allow-cheats for the cheat ones; --extras-dir for local files; --no-extras skips them.
"""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, tempfile, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
for _v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_v, '1')   # before numpy loads, inherited by the worker processes: the installer needs no BLAS
                                     # threads, and their pool commits ~20 MB per CPU in every process (0.75 GB at 36 CPUs)
ALIGN = 0x7FF00000
CDRM_BLOCK = 0x40000
RECORD = 'trudlcport_install.json'
STEAM_EXE_MD5 = 'b36da327a320eab8b5c8464b27685840'        # Steam tru.exe v1.1 (SteamStub-wrapped)
GOG_EXE_MD5 = '76b4da2fd9178299065bb83412f324ef'          # GOG tru.exe (no DRM)
RAD_BINK_MD5 = '2f912c88c18c4aa65b2153339482f320'         # the game's own binkw32.dll (RAD Bink, no ASI loader)
FORMAT = 3
FORMAT_NO_EXE_PATCH = 4                                   # format 3 whose tru.exe entry names only md5, size and profile (an
                                                          # older installer then says "use the install_dlc.py of the kit")
FORMATS_READ = (2, 3, 4)                                  # format 2 = format 3 without 'pcsec'
KNOWN_AUX = {'tex', 'pc', 'pcsec', 'img', 'conv', 'audio', 'mulconv', 'swap', 'swapmix', 'shd', 'xtex', 'loc', 'xraw', 'pcshd', 'shdr',
             'dtpmask', 'xdrm', 'xvs', 'swaptyp', 'fieldtyp', 'musconv', 'layout'}  # patch source parts this installer can build ('xvs': see shdr_aux)
AUDIO_ZEROS = 1 << 20                                     # 'audio': zeros appended to the patch source (the muted audio is copied from them)


def gog_to_steamless(b):
    """The GOG tru.exe is the Steamless output of the Steam exe with two differences, both outside executed code:
    0x40..0xFF (DOS stub area) holds the SteamStub 'VLV' block that Steamless zeroes, and the last 16 bytes of .text
    (file 0x43DFF0, VA 0x83DFF0) are 0x10 padding instead of zeros. Zeroing both gives the Steamless output byte for
    byte (whole-file MD5). Returns None for any other exe. Used by the converter's GOG step; the install itself takes
    tools/exe_from_catalogue.py normalise(), which also aligns the Steamless output of the default options."""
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

    def read_hash(self, h, spec, lazy=False):
        """the entry with name hash h and this spec (None if absent); lazy: a FileSpan when it is stored as it is"""
        for r in self.idx.get(h, []):
            if r['spec'] != spec: continue
            pos = r['offset'] << 11
            part, off = divmod(pos, ALIGN) if self.path.endswith('.000') else (0, pos)
            p = '%s.%03d' % (self.base, part) if self.path.endswith('.000') else self.path
            if lazy and r['clen'] <= 0: return FileSpan(p, off, r['size'])
            with open(p, 'rb') as f:
                f.seek(off)
                return zlib.decompress(f.read(r['clen'])) if r['clen'] > 0 else f.read(r['size'])
        return None


class FileSpan:
    """a part of a file, read when it is sliced (plain slices, as of bytes)"""
    _open = {}

    def __init__(self, path, off, size):
        if path not in self._open: self._open[path] = open(path, 'rb')
        self.f, self.off = self._open[path], off
        self.size = max(0, min(size, self.f.seek(0, 2) - off))

    def __len__(self): return self.size

    def __getitem__(self, s):
        a, e, _ = s.indices(self.size)
        self.f.seek(self.off + a); return self.f.read(max(0, e - a))


def md5(b): return hashlib.md5(b).hexdigest()


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''): h.update(blk)
    return h.hexdigest()


def native():
    """tools/trufast.py (native kernels, the same bytes faster) when it is here and its library loads, else None"""
    if 'fast' not in _CONV:
        _CONV['fast'] = None
        try:
            import numpy  # noqa: F401  (a kit without textures needs no numpy)
            d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'trufast.py'))), None)
            if d:
                if os.path.abspath(d) not in sys.path: sys.path.append(os.path.abspath(d))
                import trufast
                if trufast.lib is not None: _CONV['fast'] = trufast
        except ImportError: pass
    return _CONV['fast']


def run_cache():
    """tools/run_cache.py: conversion results shared by the processes of this run"""
    if 'cache' not in _CONV:
        d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'run_cache.py'))), None)
        if d is None: raise RuntimeError('run_cache.py is needed next to install_dlc.py or in the repository')
        if os.path.abspath(d) not in sys.path: sys.path.append(os.path.abspath(d))
        import run_cache
        _CONV['cache'] = run_cache
    return _CONV['cache']


def _spread(f, items):
    """[f(i) for i in items] on this process's threads (for native code: it runs without the GIL)"""
    items = list(items); n = min(_W.get('threads', 1), len(items))
    if n < 2: return [f(i) for i in items]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(n) as ex: return list(ex.map(f, items))


def cdrm_decode(d, endian):
    """the DRM bytes of a CDRM container. The last result is kept: the steps of one file decode the same source"""
    if d[:4] not in (b'CDRM', b'MRDC'): return d
    last = _CONV.get('raw')
    if last is not None and last[0] is d and last[1] == endian: return last[2]
    raw = _cdrm_native(d, endian) if native() else None
    if raw is None: raw = _cdrm_decode(d, endian)
    _CONV['raw'] = (d, endian, raw)
    return raw


def _cdrm_native(d, endian):
    """_cdrm_decode with libdeflate, None when a block does not inflate to the size its header gives"""
    import numpy as np
    e = '>' if endian == 'be' else '<'; TF = native()
    n, = struct.unpack(e + 'I', d[8:12]); pos = (16 + 8 * n + 15) & ~15; at = 0; blocks = []
    for i in range(n):
        u, c = struct.unpack(e + 'II', d[16 + 8 * i:24 + 8 * i]); z = (u & 0xff) == 2
        size = u >> 8 if z else len(d[pos:pos + c]); blocks.append((z, pos, c, at, size)); at += size; pos = (pos + c + 15) & ~15
    out = np.empty(at, dtype=np.uint8); src = np.frombuffer(d, dtype=np.uint8)
    def run(b):
        z, pos, c, at, size = b
        if z: return TF.inflate_into(src, pos, c, out, at, size)
        out[at:at + size] = src[pos:pos + size]; return True
    return out.tobytes() if all(_spread(run, blocks)) else None


def _cdrm_decode(d, endian):
    e = '>' if endian == 'be' else '<'
    n, = struct.unpack(e + 'I', d[8:12])
    ents = [struct.unpack(e + 'II', d[16 + 8 * i:24 + 8 * i]) for i in range(n)]
    pos = (16 + 8 * n + 15) & ~15; out = bytearray()
    for u, c in ents:
        blk = d[pos:pos + c]
        out += zlib.decompress(blk) if (u & 0xff) == 2 else blk
        pos = (pos + c + 15) & ~15
    return bytes(out)


FAST_LEVEL = 6           # libdeflate level: the size of zlib level 9 (+0.1 %) at 8 times its speed


def cdrm_md5(d):
    """md5 of cdrm_decode(d, 'le') block by block: with threads 5x as fast as joining the content first (2 465 MB: 2.8 s)"""
    if d[:4] != b'CDRM': return md5(d)
    n, = struct.unpack_from('<I', d, 8); pos = (16 + 8 * n + 15) & ~15; h = hashlib.md5(); d = memoryview(d)
    for i in range(n):
        u, c = struct.unpack_from('<II', d, 16 + 8 * i); blk = d[pos:pos + c]
        h.update(zlib.decompress(blk) if (u & 0xff) == 2 else blk); pos = (pos + c + 15) & ~15
    return h.hexdigest()


def cdrm_encode(raw, block=CDRM_BLOCK, level=9):
    """Same encoder as tools/drm_write.py (PC, little endian, zlib level 9, 256 KiB blocks); in the installer's
    worker processes with the native library (native()) libdeflate makes the zlib streams: the same content in other bytes ('equivalent')."""
    blocks = [raw[i:i + block] for i in range(0, len(raw), block)] or [b'']
    TF = native() if _W.get('fast_zlib') else None
    comp = _spread(lambda b: TF.deflate(b, FAST_LEVEL) or zlib.compress(b, level), blocks) if TF else [zlib.compress(b, level) for b in blocks]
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


SKIPS = []              # sections a converter refused in this process: (kind, section id, exception); _process_file reports them


def note_skip(kind, sid, exc):
    """a texture / section left out (the bytes stay as before: it was always left out); listed in the log at the end"""
    SKIPS.append((kind, sid, '%s: %s' % (type(exc).__name__, str(exc)[:160])))


class Pieces:
    """the converted sections of one DRM one by one ('layout'), kept by the functions that make them: tex, conv, typed = {section
    index of the Xbox DRM: bytes, conv (data, relocation table)}, found = {'relocs', 'symbols'} of typed_swap.convert, other = {id:
    texture of 'xtex'}, libs = {id: shader library of 'shdr'}, copies: pc_layout.Copies, the PC sections at hand: all of the PC file
    of the same name (pc_bytes, 'pc'), then those of 'pcsec'"""
    def __init__(self, pc_bytes=None):
        self.tex, self.conv, self.typed, self.found, self.other, self.libs = {}, {}, {}, {}, {}, {}
        self.copies = pc_layout().Copies()
        if not pc_bytes or pc_bytes[:4] != b'CDRM': return
        raw = cdrm_decode(pc_bytes, 'le'); rows = pc_layout().table(raw, 'le')
        for k, (typ, sid, rel, data) in enumerate(drm_parts(raw, 'le')[1]): self.copies.add(k, rel, data, rows)


def tex_aux(raw_be, pieces=None):
    """Xbox texture sections of the user's DRM converted to PC layout on this machine (no game data in the kit). A
    texture the converter refuses is left out (the same on every PC) and noted (note_skip)."""
    sys.path.insert(0, HERE)
    import tex_convert as TC
    out = bytearray()
    for k, (typ, sid, data) in enumerate(drm_sections(raw_be, 'be')):
        if typ != 5: continue
        try: b = TC.convert(data)
        except Exception as e: note_skip('texture', sid, e); continue
        out += b
        if pieces: pieces.tex[k] = bytes(b)
    return bytes(out)


def pc_sections(entry, arcs, pieces=None):
    """Format 3: the DRM parts listed in entry['pcsec'], read from the player's own PC archives (patch.000, bigfile.000).
    entry['pcsec'] = [{archive, hash, spec, parts: [[part, section index, size, md5], ...]}, ...] with part 'h' (the DRM
    header: section table and names), 'r' (relocation table of a section), 'd' (data of a section) or 's' (size bytes at
    offset 'section index' of the entry, decompressed if it is a CDRM): the kit holds only these locations (our own
    metadata), never the bytes. Returns (bytes in list order, None) or (None, error).
    The kit builder (tools/release/build_patches_kit.py) calls the very same function."""
    out = bytearray()
    for g in entry.get('pcsec') or []:
        a = arcs.get(g['archive'])
        d = a.read_hash(g['hash'], g['spec'], lazy=True) if a else None
        if d is None: return None, 'PC archive entry %08x missing in %s' % (g['hash'], g['archive'])
        raw = LazyCdrm(d); got, bad = _pc_parts(raw, g['parts'])                 # only the blocks the parts need
        if got is None: raw = cdrm_decode(d[:], 'le'); got, bad = _pc_parts(raw, g['parts'])   # the whole entry, as before
        if got is None:
            return None, 'part %s of PC archive entry %08x in %s differs (different game version?)' % (bad, g['hash'], g['archive'])
        out += got
        if pieces and d[:4] == b'CDRM': _keep_copies(pieces.copies, raw, g['parts'])
    return bytes(out), None


def _keep_copies(copies, raw, parts):
    """the PC DRM raw and the section data the kit names from it into a pc_layout.Copies (md5 checked by _pc_parts)"""
    rows = pc_layout().table(raw, 'le'); copies.see(rows); spans = None
    for part, i, size, h in parts:
        if part != 'd': continue
        if spans is None: spans = drm_part_spans(raw)[1]
        copies.add(i, raw[slice(*spans[i][0])], raw[slice(*spans[i][1])], rows)


def pc_copies(entry, arcs):
    """(pc_layout.Copies of the PC sections at hand for this file, None) or (None, error)"""
    q = entry.get('pc_also'); pieces = Pieces(arcs[q['archive']].read(q['name'], q['spec']) if q else None); b, why = pc_sections(entry, arcs, pieces)
    return (None, why) if b is None else (pieces.copies, None)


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
        for u, c in struct.iter_unpack('<II', d[16:16 + 8 * n]):
            size = u >> 8 if (u & 0xff) == 2 else c
            self.blocks.append((a, a + size, (u & 0xff) == 2, pos, c)); a += size; pos = (pos + c + 15) & ~15
        self.n = a
        self.starts = [b[0] for b in self.blocks]

    def _block(self, k):
        if k not in self.cache:
            a, e, z, pos, c = self.blocks[k]; blk = self.d[pos:pos + c]
            TF = native() if z else None
            if TF:
                import numpy as np
                out = np.empty(e - a, dtype=np.uint8)
                if TF.inflate_into(blk, 0, c, out, 0, e - a): self.cache[k] = out.tobytes(); return self.cache[k]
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


def vertex_formats(entry, arcs):
    """({elements: hash} of the PC game's vertex formats, None) for a 'conv' file made with them, entry['conv'] = {formats: md5 of
    docs/data/vertex_formats.json}; ({}, None) for one made without; (None, error)"""
    want = (entry.get('conv') or {}).get('formats')
    if not want: return {}, None
    if 'formats' not in _CONV:
        V = repo_tool('vertex_formats'); a = arcs.get(V.ARCHIVE)

        def drm(name, spec):
            d = a.read_hash(name, spec, lazy=True) if a else None
            return None if d is None else LazyCdrm(d)
        try: table = V.load(V.PATH)
        except (OSError, ValueError) as e: return None, 'docs/data/vertex_formats.json cannot be read: %s' % e
        got, why = V.read(table, drm)
        if why: return None, why
        _CONV['formats'] = table['md5'], got
    if _CONV['formats'][0] == want: return _CONV['formats'][1], None
    return None, 'the kit was made with another docs/data/vertex_formats.json (md5 %s, here %s): use the installer of the kit' % (want, _CONV['formats'][0])


def section_aux(raw_be, pieces=None, formats=None):
    """'conv': the animation and render mesh sections of the player's Xbox DRM converted to the PC layout (data, then
    relocation table, section by section); a section its converter refuses is left out (the same on every PC) and
    noted (note_skip). formats: vertex_formats(), without them a made-up hash stands in the meshes"""
    MC, TC, CG = converters(); MC._DECL = formats or {}
    out = bytearray()
    for k, (typ, sid, rel, data) in enumerate(drm_parts(raw_be, 'be')[1]):
        if typ not in CONV_TYPES or not data: continue
        try:
            if typ == 2: d, r = CG.convert(data, 2, rel, CG.same_ids, sid)
            elif TC.is_terrain(data): d, r = TC.convert(data, rel)
            else: d, r = MC.convert(data, rel)
        except Exception as e:
            note_skip('animation section' if typ == 2 else 'mesh section', sid, e)
            continue
        out += d; out += r
        if pieces: pieces.conv[k] = bytes(d), bytes(r)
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
        try: d, r = CG.convert(data, typ, rel, CG.same_ids, sid)
        except Exception: d, r = bytes(CG.base_swap32(data)), b''
        out += d; out += r; out += swap16(data)
    return bytes(out)


def swap_guess(data):
    """an Xbox section with every 32-bit word byte-swapped when it looks like a float (exponent 101..159), a small integer
    (< 0x10000) or -1, else its two 16-bit halves swapped; trailing bytes kept"""
    import numpy as np
    n = len(data) // 4 * 4; a = np.frombuffer(data[:n], '>u4'); e = (a >> 23) & 0xff
    w32 = ((e > 100) & (e < 160)) | (a < 0x10000) | (a == 0xffffffff)
    m = np.frombuffer(swap16(data[:n]), np.uint8).reshape(-1, 4).copy()
    m[w32] = a.astype('<u4').view(np.uint8).reshape(-1, 4)[w32]
    return m.tobytes() + data[n:]


def repo_tool(name, more=''):
    """the module tools/<name>.py of the repository (next to this file or in ../tools); more: the files it needs"""
    if name not in _CONV:
        d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, name + '.py'))), None)
        if d is None: raise RuntimeError('%s.py%s is needed next to install_dlc.py or in the repository' % (name, more))
        if os.path.abspath(d) not in sys.path: sys.path.insert(0, os.path.abspath(d))
        import importlib
        _CONV[name] = importlib.import_module(name)
    return _CONV[name]


def typed_swap():
    """tools/typed_swap.py: DRM sections in PC byte order by their field types"""
    return repo_tool('typed_swap', ' (with drm_reloc.py)')


def mus_aux(entry, arcs, src_bytes):
    """'musconv': the Xbox .mus (src_bytes) as a PC file by its layout (tools/mus_convert.py). entry['musconv'] = {mul: the
    Xbox stream of the track (its length), pc: the .mus of a base game track in the player's archive}, each {archive,
    name, spec, md5}. Returns (bytes, None) or (None, error)."""
    got = {}
    for k in ('mul', 'pc'):
        q = entry['musconv'][k]; a = arcs.get(q['archive']); got[k] = a.read(q['name'], q['spec']) if a else None
        if got[k] is None or md5(got[k]) != q['md5']:
            return None, 'music file %s in %s %s' % (q['name'], q['archive'], 'missing' if got[k] is None else 'has a different MD5')
    try: return repo_tool('mus_convert').convert(src_bytes, got['mul'], got['pc']), None
    except (ValueError, struct.error, RuntimeError) as e: return None, 'music file not converted: %s' % e


def section_orders(entry):
    """(the table docs/data/section_orders.json, None) for a 'fieldtyp' file made with it, entry['fieldtyp'] = {orders: md5};
    (None, None) for one made with the rules alone; (None, error) when the repository's table is another one"""
    want = (entry.get('fieldtyp') or {}).get('orders')
    if not want: return None, None
    try:
        SO = repo_tool('section_orders')
        if 'orders' not in _CONV: _CONV['orders'] = SO.Orders(SO.PATH)
    except (OSError, ValueError, KeyError) as e: return None, 'docs/data/section_orders.json cannot be read: %s' % e
    if _CONV['orders'].md5 == want: return _CONV['orders'], None
    return None, 'the kit was made with another docs/data/section_orders.json (md5 %s, here %s): use the installer of the kit' % (want, _CONV['orders'].md5)


def pc_layout():
    """tools/pc_layout.py: the finished DRM laid out from the converted sections"""
    return repo_tool('pc_layout', ' (with drm_reloc.py and xma_length.py)')


def section_numbers(entry):
    """(the numbers for a 'layout' file, None): entry['layout'] = {numbers: md5 of the table docs/data/section_numbers.json; without
    it the rules alone}; (None, error) when the repository's table is another one"""
    want = entry['layout'].get('numbers'); SN = repo_tool('section_numbers')
    if not want: return SN.Rules(), None
    try:
        if 'numbers' not in _CONV: _CONV['numbers'] = SN.Numbers(SN.PATH)
    except (OSError, ValueError, KeyError) as e: return None, 'docs/data/section_numbers.json cannot be read: %s' % e
    if _CONV['numbers'].md5 == want: return _CONV['numbers'], None
    return None, 'the kit was made with another docs/data/section_numbers.json (md5 %s, here %s): use the installer of the kit' % (want, _CONV['numbers'].md5)


def section_fixes(entry):
    """(the table docs/data/section_fixes.json, None) for a 'layout' file made with it, entry['layout'] = {fixes: md5}; (None, None) for
    one made without; (None, error) when the repository's table is another one"""
    want = entry['layout'].get('fixes')
    if not want: return None, None
    try:
        if 'fixes' not in _CONV: SF = repo_tool('section_fixes'); _CONV['fixes'] = SF.Fixes(SF.PATH)
    except (OSError, ValueError, KeyError) as e: return None, 'docs/data/section_fixes.json cannot be read: %s' % e
    if _CONV['fixes'].md5 == want: return _CONV['fixes'], None
    return None, 'the kit was made with another docs/data/section_fixes.json (md5 %s, here %s): use the installer of the kit' % (want, _CONV['fixes'].md5)


def layout_aux(entry, raw_be, pieces):
    """'layout': the whole finished DRM as far as rules and tables know it (tools/pc_layout.py), from the pieces the other conversions
    of this file made; entry['layout'] = {numbers (section_numbers()), fixes (section_fixes()), take: [[k, n], ...]: section k of the
    Xbox DRM is the n-th PC section at hand (Pieces.copies), or with -1 the converted one, with -2 that one without the numbers no
    relocation entry names, with -3 also without the wider record list, where the rule for that is wrong}. Returns (bytes, None) or
    (None, error)."""
    L = pc_layout(); numbers, why = section_numbers(entry); fixes, also = section_fixes(entry)
    if why or also: return None, why or also
    parts = drm_parts(raw_be, 'be')[1]; none = L.R.Reloc()

    def made(k):
        typ, sid, rel, data = parts[k]
        if typ == L.TEXTURE: return pieces.other.get(numbers.number(typ, sid)) or pieces.tex.get(k, data), none, ()
        if typ == L.WAVE:
            try: return L.wave(data), none, ()
            except (ValueError, struct.error): return data, none, ()
        if k in pieces.conv: return pieces.conv[k][0], L.R.parse(pieces.conv[k][1], 'le'), ()
        if k in pieces.typed: return pieces.typed[k], pieces.found['relocs'][k], pieces.found['symbols'].get(k, ())
        return data, none, ()
    return L.lay_out(raw_be, parts, made, pieces.libs, pieces.copies, dict(entry['layout'].get('take', ())), numbers, fixes), None


def swapmix_aux(raw_be, typed=False, fields=False, orders=None, pieces=None):
    """'swapmix' (issue #106): the DRM header in PC byte order, the header of each Wave section as the kit mutes it, then
    the sections of swap_aux() once more, every 32-bit word byte-swapped when it looks like a float (exponent 101..159),
    a small integer (< 0x10000) or -1, else its two 16-bit halves swapped: structures that mix 16- and 32-bit fields
    come out closer than either plain swap. typed ('swaptyp'): the same bytes, but the fields whose type is known
    (collision meshes, pointers, ids, name streams: tools/typed_swap.py) in their exact order. fields ('fieldtyp'): also
    those of scripts, materials, data tables and navigation meshes (tools/field_types.py), orders: and the words
    these rules do not know (section_orders()). The same on every PC."""
    ver, namesz, padsz, u0, u1, ns = struct.unpack('>6i', raw_be[:24])       # first the DRM header in PC byte order
    out = bytearray(struct.pack('<6i', ver, namesz, padsz, u0, u1, ns))
    for k in range(ns): out += struct.pack('<iBBHIII', *struct.unpack('>iBBHIII', raw_be[24 + 20 * k:44 + 20 * k]))
    out += raw_be[24 + 20 * ns:24 + 20 * ns + namesz + padsz]
    parts = drm_parts(raw_be, 'be')[1]
    typed = typed or fields; rules = repo_tool('field_types', ' (with script_conv.py and dtp_schema.py)').classes if fields else None
    exact = typed_swap().convert(parts, SWAP_SKIP, swap_guess, rules, orders, pieces and pieces.found) if typed else {}
    if pieces: pieces.typed = exact
    for k, (typ, sid, rel, data) in enumerate(parts):
        if typ == 6 and len(data) >= 16:                   # Wave: the PC pre-header (wave_convert.build_pc_wave) and the
            rate, z, pre2, pre3 = struct.unpack('>IIII', data[:16])         # header muted by audio_fill (mute 2)
            out += struct.pack('<IIII', rate, 0, pre2, pre3) + bytes(16 + 0x30 + 0x50 - 16)
        if typ in SWAP_SKIP or not data: continue
        out += exact[k] if typed else swap_guess(data)
    return bytes(out)


def xdrm_aux(entry, arcs, src_bytes=None):
    """'xdrm' (generalbank.drm): a DRM of the player's Xbox title update whose sections the port took over into a file
    of the PC game (loading screen, hint box, HUD scripts and their textures): that DRM decompressed, its sections in PC
    byte order (swap_aux, swapmix_aux) and its textures converted (tex_aux). entry['xdrm'] = {archive, name, spec, md5,
    numbers (as in entry['layout'], section_numbers()): also its scripts and data tables with the PC's numbers and pointers
    to the sections of the PC file src_bytes (pc_layout.for_pc_file)}. Required: without that archive the file is not built
    (the error names it). Returns (bytes, None) or (None, error)."""
    q = entry['xdrm']; a = arcs.get(q['archive'])
    if a is None: return None, 'needs the Xbox title update %s (--xbox-tu)' % q['archive']
    b = a.read(q['name'], q['spec'])
    if b is None or md5(b) != q['md5']:
        return None, 'Xbox file %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
    raw = cdrm_decode(b, 'be'); more = b''
    try:
        if q.get('numbers'):
            numbers, why = section_numbers(dict(layout=q))
            if why: return None, why
            parts = drm_parts(raw, 'be')[1]; found = {}; rules = repo_tool('field_types', ' (with script_conv.py and dtp_schema.py)').classes
            typed = typed_swap().convert(parts, SWAP_SKIP, swap_guess, rules, None, found)
            more = pc_layout().for_pc_file(parts, typed, found, drm_parts(cdrm_decode(src_bytes, 'le'), 'le')[1], numbers)
        return raw + swap_aux(raw) + swapmix_aux(raw) + tex_aux(raw) + more, None
    except RuntimeError as e: return None, str(e)


def dtp_words(xbox_words):
    """the four forms of 'dtpmask' for the u32 words of an Xbox DTP section (numpy array of the Xbox bytes read as
    little endian): (swap32, u16 halves swapped, raw, the swapmix guess)"""
    import numpy as np
    w = xbox_words.astype(np.uint32); be = w.byteswap()
    h = ((w & 0x00ff00ff) << 8) | ((w >> 8) & 0x00ff00ff)
    e = (be >> 23) & 0xff
    guess = np.where(((e > 100) & (e < 160)) | (be < 0x10000) | (be == 0xffffffff), be, h)
    return be, h, w, guess


def dtpmask_aux(entry, raw_be):
    """'dtpmask' (costume packs pack1 / pack2 / pack20): the DTP sections (type 7) of the player's Xbox DRM with every
    32-bit word in the byte order the port's converter gave it. The port converted these DTPs with the learned word
    classes of its generic converter (base data generation not on the disc, docs/COSTUMES.md), which no plain swap
    reproduces: entry['dtpmask'] = {secs: [Xbox section index, ...], words, mask (base64 of zlib of 2 bits per word, in
    section order: 0 = u32 swapped, 1 = u16 halves swapped, 2 = kept, 3 = the 'swapmix' guess), md5 of the mask}. The
    mask holds no game bytes (only which of four byte orders); ids the port renumbered stay for the patch. Returns
    (bytes, None) or (None, error). The same on every PC."""
    import base64, numpy as np
    q = entry['dtpmask']
    try: m = zlib.decompress(base64.b64decode(q['mask']))
    except (ValueError, zlib.error) as e: return None, 'dtpmask: %s' % e
    if md5(m) != q['md5']: return None, 'dtpmask: mask MD5 mismatch'
    cls = np.unpackbits(np.frombuffer(m, np.uint8)).reshape(-1, 2)
    cls = (cls[:, 0] * 2 + cls[:, 1])[:q['words']]
    parts = drm_parts(raw_be, 'be')[1]; out = bytearray(); p = 0
    for i in q['secs']:
        if i >= len(parts) or parts[i][0] != 7 or len(parts[i][3]) % 4: return None, 'dtpmask: section %d is not a DTP' % i
        forms = dtp_words(np.frombuffer(parts[i][3], '<u4')); n = len(forms[0])
        c = cls[p:p + n]; p += n
        if len(c) != n: return None, 'dtpmask: mask shorter than the sections'
        out += np.choose(c, forms).astype('<u4').tobytes()
    if p != q['words']: return None, 'dtpmask: mask longer than the sections'
    return bytes(out), None


SHD_BOOLS = (None, {i: 0 for i in range(256)}, {i: 1 for i in range(256)})


def shader_tools():
    """(xenos2sm3, sm3asm, shaderlib, xenos_xlat) of the repository: work/ws/shader4 (translator, assembler),
    work/ws/xenos (Xenos decoder), tools/shaderlib.py; found next to this file or in the repository"""
    if 'shd' not in _CONV:
        roots = [os.path.abspath(q) for q in (HERE, os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..', 'work', 'ws', 'shader4'),
                                              os.path.join(HERE, '..', 'work', 'ws', 'xenos'))]
        need = ('xenos2sm3.py', 'xenos2sm3_vs.py', 'sm3asm.py', 'sm3opt.py', 'xenos_xlat.py', 'shaderlib.py')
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


def _unpack_blobs(b):
    """the list packed by shader_blobs() for the run cache (length + bytes each)"""
    out = []; p = 0
    while p < len(b):
        n, = struct.unpack_from('<I', b, p); out.append(bytes(b[p + 4:p + 4 + n])); p += 4 + n
    return out


def shader_blobs(raw_be):
    """the translations of shader_aux() as a list, in the same order (also the instruction pools of 'shdr')"""
    X2S, ASM, SL, XL = shader_tools(); RC = run_cache()
    out = []; seen = set()
    for typ, sid, rel, data in drm_parts(raw_be, 'be')[1]:
        if typ != 9 or not data or data[0] != 1: continue      # kind 1: pixel shader library
        try: lib = SL.parse(data, 'be')
        except Exception: continue
        for o, e in sorted(lib['entries'].items()):
            if e['blob'] in seen: continue
            seen.add(e['blob'])
            key = RC.key('shd', e['blob']); v = RC.get(key)      # translated for another DRM of this run
            if v is not None: out += _unpack_blobs(v); continue
            try: xs = XL.parse(e['blob'])
            except Exception: RC.put(key, b''); continue
            xr = {c['name']: c['reg'] for c in xs.ctab if c['set'] == 2}; a = len(out)
            for bv in SHD_BOOLS:
                try: out.append(ASM.encode(ASM.parse_text(X2S.translate(e['blob'], lambda n, j, k: xr.get(n, 0) + j, bools=bv,
                                                                         samp=lambda n, c: c, opts={}).text)))
                except Exception: continue
            RC.put(key, b''.join(struct.pack('<I', len(x)) + x for x in out[a:]))
    return out


def vertex_shaders(raw, endian):
    """the vertex shaders of a DRM's shader libraries, in file order (a shader can come more than once)"""
    SL = shader_tools()[2]
    for typ, sid, rel, data in drm_parts(raw, endian)[1]:
        if typ != 9 or not data or data[0] != 0: continue      # kind 0: vertex shader library
        try: lib = SL.parse(data, endian)
        except Exception: continue
        for o, e in sorted(lib['entries'].items()): yield bytes(e['blob'])


def xbox_vs_blobs(raw_be):
    """the distinct vertex shaders of an Xbox DRM (Xenos bytes): number k of a 'shdr' recipe's xvs is the k-th of them"""
    return list(dict.fromkeys(vertex_shaders(raw_be, 'be')))


class VsRegisters(dict):
    """{constant name: register} from the constant tables of PC vertex shaders, read only as far as names are asked for (a
    base-game constant has the same register in every PC vertex shader)"""
    def __init__(self, blobs): dict.__init__(self); self.left = iter(blobs)

    def get(self, name, default=None):
        SL = shader_tools()[2]
        import xenos2sm3_vs
        while name not in self:
            b = next(self.left, None)
            if b is None: return default
            for n, reg in xenos2sm3_vs.ctab_regs([SL.constants(b, 'p')[1]]).items(): self.setdefault(n, reg)
        return self[name]


PC_SHADERLIB = ('bigfile.000', 'pc-w\\shaderlib.drm', 0xffffffff)   # the PC game's common shader libraries
_VS_REGISTERS = {}                                        # per archive file, once per process


def vs_registers(arcs):
    """the registers the PC game's own vertex shaders use for its constants (VsRegisters over PC_SHADERLIB of the player's
    archives), or None when that DRM is missing"""
    a = arcs.get(PC_SHADERLIB[0]); path = getattr(a, 'path', None)
    if path is None or path not in _VS_REGISTERS:
        b = a.read_hash(crc(PC_SHADERLIB[1]), PC_SHADERLIB[2]) if a else None
        if b is None: return None
        _VS_REGISTERS[path] = VsRegisters(vertex_shaders(cdrm_decode(b, 'le'), 'le'))
    return _VS_REGISTERS[path]


def translate_vs(blob, regs):
    """one Xbox vertex shader as D3D9 vs_3_0 (work/ws/shader4/xenos2sm3_vs.py), or None when the translator refuses it"""
    X2S, ASM, SL, XL = shader_tools()
    import xenos2sm3_vs
    try: return ASM.encode(xenos2sm3_vs.translate(blob, regs))
    except X2S.Reject: return None


def pcshd_aux(entry, arcs):
    """'pcshd' (issue #106): pixel shaders of the player's PC archives that the port's shader libraries resemble (the
    port transplanted the PC light code into its translations): entry['pcshd'] = [[archive, entry hash, spec, section
    id, entry offset, md5], ...], the blob of that shader library entry (tools/shaderlib.py layout) of that PC DRM. Only
    the locations are in the kit. Returns (bytes, None) or (None, error)."""
    b, why = pc_shader_list(entry['pcshd'], arcs)
    return (None, why) if b is None else (b''.join(b), None)


_PC_SHADER_LIBS = {}                                      # per process: 34 PC DRMs serve all 92 files (at most 66 MB)


def pc_shader_libs(archive, h, spec):
    """{section id: shader library} of a PC DRM of the player's archive, None when it is missing; read once per process"""
    key = (getattr(archive, 'path', archive), h, spec)
    if key not in _PC_SHADER_LIBS:
        d = archive.read_hash(h, spec)
        if d is None: return None
        _PC_SHADER_LIBS[key] = {i: x for t, i, r, x in drm_parts(cdrm_decode(d, 'le'), 'le')[1] if t == 9}
    return _PC_SHADER_LIBS[key]


def pc_shader_list(rows, arcs, hashes=None):
    """the PC shader blobs of rows [[archive, entry hash, spec, section id, entry offset, md5], ...] (pcshd_aux, 'shdr';
    pixel or vertex shaders): (list, None) or (None, error). hashes (a list): the
    8-byte entry hash of each row is appended to it"""
    out = []
    for an, h, spec, sid, off, m in rows:
        libs = pc_shader_libs(arcs[an], h, spec) if an in arcs else None
        if libs is None: return None, 'PC archive entry %08x missing in %s' % (h, an)
        lib = libs.get(sid); b = None
        if lib is not None and 4 + off + 16 <= len(lib):
            n = struct.unpack_from('<I', lib, 4 + off + 4)[0]; b = lib[4 + off + 16:4 + off + 8 + n]
        if b is None or md5(b) != m:
            return None, 'shader %d+%d of PC archive entry %08x in %s differs (different game version?)' % (sid, off, h, an)
        out.append(b)
        if hashes is not None: hashes.append(lib[4 + off + 8:4 + off + 16])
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
    many instructions of a pool as they are), ['d', pool, index, [[token, xor], ...]] (one instruction with its
    registers changed - number, type, swizzle, write mask, modifier: the xor touches only those bits), ['x', opcode, register, [4 offsets]] (a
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


SHDR_HASH = 'TRU-DLC1-xenos2sm3|%d|'


def shdr_hash(blob, salt, rule=SHDR_HASH):
    """the entry hash the port's builders gave a shader: blake2b-64 over a prefix with the salt, then the shader;
    rule = that prefix as a format string (default work/ws/shader4/f4_build.py make_hash; the others are listed in the
    recipe, 'rules')"""
    return hashlib.blake2b(rule.encode('ascii') % salt + blob, digest_size=8).digest()


def shdr_lib(q, pools, xraw=b'', rules=(), pch=()):
    """one shader library section (tools/shaderlib.py layout) from its 'shdr' recipe: q = {kind, slots (entry index or
    -1), entries: [{junk, add (entry size - blob length), salt [+ rule] or hpc or hash, rec}], ds (dataSize - length
    after it)}; the entry hash: shdr_hash with the salt and the prefix rules[rule] (default SHDR_HASH), or the hash of
    the PC entry pch[hpc] (the port kept the hash of the PC shader it started from), or stored. Each shader rebuilt is
    appended to pools"""
    n = len(q['slots']); tb = 4 * n; body = bytearray(); offs = []
    for e in q['entries']:
        b = shdr_blob(e['rec'], pools, xraw)
        if 'hash' in e: h = bytes.fromhex(e['hash'])
        elif 'hpc' in e: h = pch[e['hpc']]
        else: h = shdr_hash(b, e['salt'], rules[e['rule']] if 'rule' in e else SHDR_HASH)
        offs.append(8 + tb + len(body)); body += struct.pack('<II', e['junk'], len(b) + e['add']) + h + b
        pools.append(sm3_instrs(b)[1])                 # the next shaders may take instructions from this one
    slots = [0xffffffff if k < 0 else offs[k] for k in q['slots']]
    return bytes([q['kind'], 0, 0, 0]) + struct.pack('<II', tb, 8 + tb + len(body) + q['ds']) + struct.pack('<%dI' % n, *slots) + bytes(body)


def xvs_blobs(numbers, arcs, raw_be):
    """the vertex shaders of the Xbox DRM with these numbers (xbox_vs_blobs order) translated to D3D9, constants on the
    registers the PC game uses: (list, None) or (None, error)"""
    if not numbers: return [], None
    have = xbox_vs_blobs(raw_be); regs = vs_registers(arcs); out = []
    if regs is None: return None, '%s missing in %s' % (PC_SHADERLIB[1], PC_SHADERLIB[0])
    for k in numbers:
        b = translate_vs(have[k], regs) if k < len(have) else None
        if b is None: return None, 'Xbox vertex shader %d of the DRM %s' % (k, 'is not translated' if k < len(have) else 'is missing')
        out.append(b)
    return out, None


def shdr_aux(entry, arcs, raw_be, pieces=None):
    """'shdr' (issue #106): the port's shader libraries of the DRM rebuilt exactly on this PC from recipes:
    entry['shdr'] = {pc: [PC shader rows as in 'pcshd'], md5: [per library], libs: [shdr_lib() recipes], rules: [hash
    prefixes], pch: [PC shader rows whose entry hash a shader keeps], xvs: [numbers in xbox_vs_blobs()]}; the instruction pools are the Xbox pixel shaders of the source
    DRM translated as for 'shd' (shader_blobs), its Xbox vertex shaders of xvs translated, then the listed PC shaders (pixel
    and vertex shaders of the player's PC archives). A file with xvs also has 'xvs' in its aux, so that an installer that
    does not know it refuses the kit (KNOWN_AUX). Returns (bytes, None) or (None, error)."""
    q = entry['shdr']; hashes = []; n = len(q['pc'])
    pcb, why = pc_shader_list(q['pc'] + q.get('pch', []), arcs, hashes)   # read together: each PC DRM is decompressed once
    if pcb is None: return None, why
    pch = hashes[n:]
    xvb, why = xvs_blobs(q.get('xvs'), arcs, raw_be)
    if xvb is None: return None, why
    pools = [sm3_instrs(b)[1] for b in shader_blobs(raw_be) + xvb + pcb[:n]]
    out = bytearray()
    for k, lq in enumerate(q['libs']):
        try: b = shdr_lib(lq, pools, raw_be, q.get('rules', ()), pch)
        except (IndexError, struct.error) as e: return None, 'shader library %d: recipe does not fit the translation (%s)' % (lq['sid'], e)
        if md5(b) != lq['md5']: return None, 'shader library %d: rebuilt bytes differ (translator or numpy difference?)' % lq['sid']
        out += b
        if pieces: pieces.libs[lq['sid']] = b
    return bytes(out), None


def xtex_aux(entry, arcs, raw_be, pieces=None):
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
        k = run_cache().key('luma', x) if q['op'] == 'luma' else None
        c = run_cache().get(k) if k else None               # the same texture in several DRMs
        try:
            if c is None:
                c = TC.convert(x)
                if k: c = TC.luma_alpha_dxt5(c)[0]; run_cache().put(k, c)
        except Exception as e:
            return None, 'texture %d: conversion failed (%s)' % (q['sid'], e)
        out += c
        if pieces: pieces.other[q['sid']] = bytes(c)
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
        if an in skip: continue                         # left out like the append rows: the id keeps the PC string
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


TITLE_UPDATE = 'TitleUpdate.000'
CREDITS_WMV = ('credits_DLC1.wmv', 'credits_DLC2.wmv')
OPTIONAL_ARCHIVES = ('pack1.000', 'pack2.000', 'pack20.000', TITLE_UPDATE)   # Xbox files a player may not have (fallback(),
# and the costume packs Wetsuit / Classic / Designer: a file whose source is one of them is left out when it is missing). A build plan
# can need the title update: made_from_update()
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


def missing_packs(files, packs, dlc):
    """one line per Xbox package that files of the kit are made from and that is not there (said before the build). The
    optional ones (OPTIONAL_ARCHIVES) are no problem: their files are left out and listed"""
    need = {}
    for f in files:
        archive = (f.get('source') or {}).get('archive')
        if archive and archive not in packs and archive not in ('patch.000', 'bigfile.000') + OPTIONAL_ARCHIVES: need.setdefault(archive, []).append(f['rel'])
    return ['%s: %d file(s) of this kit are made from it (%s%s), but %s' % (
        n, len(rels), ', '.join(rels[:3]), ', ...' if len(rels) > 3 else '',
        'it is not under %s' % dlc if n in ('pack10.000', 'pack11.000') else
        'this installer does not know the package: use the install_dlc.py that came with the kit') for n, rels in sorted(need.items())]


def made_from_update(files):
    """the files that cannot be made without the title update: its DRM is a source ('xdrm'), or the corrections of a build plan take words from it"""
    return [f['rel'] for f in files if 'xdrm' in f['aux'] or (f.get('fix') or {}).get('update')]


def update_missing(a, rels):
    """what a player without the title update is told before the build: the file, where it was looked for, where it belongs"""
    return ('%s (the Xbox 360 title update of the game) not found under %s.\nThis build makes %d file(s) from it (%s%s), so it is required: put '
            'the file into the folder of --dlc, or name it with --xbox-tu <file or folder>.\nNothing was built, the game folder was not changed.' % (
                TITLE_UPDATE, a.xbox_tu or a.dlc, len(rels), ', '.join(rels[:3]), ', ...' if len(rels) > 3 else ''))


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


def conversions(entry, arcs, src_bytes=None, clock=None, pieces=None):
    """Install-time conversions of the player's own Xbox files that join the patch source (issue #106 steps 3 and 4):
    'img': entry['img'] = {archive, name, spec, md5}, that Xbox '!WAR' image converted to the PC layout (image_convert.py);
    'conv': section_aux() of the source DRM (src_bytes); 'swap': swap_aux(), 'swapmix' / 'swaptyp' / 'fieldtyp': swapmix_aux(), 'shd':
    shader_aux(), 'dtpmask': dtpmask_aux(), 'xdrm': xdrm_aux(), a title-update DRM, 'xtex': xtex_aux() of the source DRM; 'pcshd': pcshd_aux(), PC pixel shaders; 'shdr': shdr_aux(), the port's shader libraries rebuilt; 'xraw': entry['xraw'] =
    [{archive, name, spec, md5, op raw|swap32}, ...], Xbox files of the packs (object / unit lists) as they are or 32-bit
    swapped; 'loc': loc_build(), a language table of locals.bin; 'mulconv': entry['mulconv'] = {archive, name, spec,
    md5}, a .mul converted to a silent PC container (tools/lang_variants_build.stub_of: mul_convert.convert with
    the pinned unit ids of #142); 'musconv': mus_aux(), a .mus by its layout. Returns (bytes, None) or (None, error). The kit builder calls the very same function.
    clock: a Clock that gets one phase per conversion ('cv_' + kind, the decompression 'cv_cdrm_decode'). pieces: a Pieces that
    keeps the converted sections for 'layout' (build_old); 'conv', 'fieldtyp' and 'shdr' are then only there."""
    out = bytearray(); loose = 'layout' not in entry['aux']
    raw = cdrm_decode(src_bytes, 'be') if any(k in entry['aux'] for k in ('conv', 'swap', 'swapmix', 'swaptyp', 'fieldtyp', 'shd', 'xtex', 'shdr', 'dtpmask')) else None
    _mark(clock, 'cv_cdrm_decode')
    try:
        if 'conv' in entry['aux']:
            formats, why = vertex_formats(entry, arcs)
            if why: return None, why
            b = section_aux(raw, pieces, formats); out += b if loose else b''; _mark(clock, 'cv_conv')
        if 'swap' in entry['aux']: out += swap_aux(raw); _mark(clock, 'cv_swap')
        if 'swapmix' in entry['aux']: out += swapmix_aux(raw); _mark(clock, 'cv_swapmix')
        if 'swaptyp' in entry['aux']: out += swapmix_aux(raw, typed=True); _mark(clock, 'cv_swaptyp')
        if 'fieldtyp' in entry['aux']:
            orders, why = section_orders(entry)
            if why: return None, why
            b = swapmix_aux(raw, fields=True, orders=orders, pieces=pieces); out += b if loose else b''; _mark(clock, 'cv_fieldtyp')
        if 'shd' in entry['aux']: out += shader_aux(raw); _mark(clock, 'cv_shd')
    except RuntimeError as e: return None, str(e)
    if 'dtpmask' in entry['aux']:
        b, why = dtpmask_aux(entry, raw)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_dtpmask')
    if 'xdrm' in entry['aux']:
        b, why = xdrm_aux(entry, arcs, src_bytes)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_xdrm')
    if 'xtex' in entry['aux']:
        b, why = xtex_aux(entry, arcs, raw, pieces)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_xtex')
    if 'pcshd' in entry['aux']:
        b, why = pcshd_aux(entry, arcs)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_pcshd')
    if 'shdr' in entry['aux']:
        try: b, why = shdr_aux(entry, arcs, raw, pieces)
        except RuntimeError as e: return None, str(e)
        if b is None: return None, why
        out += b if loose else b''; _mark(clock, 'cv_shdr')
    if 'mulconv' in entry['aux']:                          # a .mul: its Xbox record as a silent PC container
        q = entry['mulconv']; a = arcs.get(q['archive'])
        b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox stream %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        try: out += lang_tools().stub_of(entry['rel'], b)
        except (RuntimeError, ImportError) as e: return None, str(e)
        _mark(clock, 'cv_mulconv')
    if 'musconv' in entry['aux']:
        b, why = mus_aux(entry, arcs, src_bytes)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_musconv')
    for q in (entry.get('xraw') or []) if 'xraw' in entry['aux'] else []:
        a = arcs.get(q['archive']); b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox file %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        out += swap32(b) if q['op'] == 'swap32' else b
        _mark(clock, 'cv_xraw')
    if 'loc' in entry['aux']:
        b, why = loc_build(entry, arcs)
        if b is None: return None, why
        out += b; _mark(clock, 'cv_loc')
    if 'img' in entry['aux']:
        q = entry['img']; a = arcs.get(q['archive'])
        b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox image %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        sys.path.insert(0, HERE)
        import image_convert as IC
        out += IC.xbox_to_pc(b); _mark(clock, 'cv_img')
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


def steam_originals(g, only=None):
    """every .exe of the game folder other than tru.exe that is the Steam original by md5 (the notebook keeps it as
    tru_steam_b36da327.exe next to a port exe): Steamless writes <name>.unpacked.exe next to it. only: only these
    files of the folder count (tru_setup.py build-copy: the files it stages)"""
    found = []
    for n in sorted(os.listdir(g)):
        if only is not None and n not in only: continue
        p = os.path.join(g, n)
        if n.lower().endswith('.exe') and n.lower() != 'tru.exe' and os.path.isfile(p) and md5_file(p) == STEAM_EXE_MD5:
            found.append(p)
    return found


def migrate_exe(g, target, clang=None, rec=None, run=True, only=None, blocked=None):
    """migration steps (tools/exe_migrate.py) from a chain-stage exe of the game folder to the kit exe: every
    .exe / tru.exe.* of the folder (and the record's exe backup) by md5, tru.exe first; the first plan that can run
    here runs on copies in a temporary folder (removed afterwards). Returns (bytes, info, None) or (None, None, why).
    run=False only plans (the check before the build): (None, info, None) for the first plan that can run here.
    only: only these files of the folder count (tru_setup.py build-copy: the files it stages). blocked: a list that
    gets the first plan that cannot run here as a dict (source, label, reason, clang_stages = the steps that need a
    clang this machine lacks), so a message can name it in any language."""
    d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'exe_migrate.py'))), None)
    if d is None: return None, None, 'tools/exe_migrate.py not found'
    if os.path.abspath(d) not in sys.path: sys.path.insert(0, os.path.abspath(d))
    import exe_migrate as EM
    names = sorted(n for n in os.listdir(g) if os.path.isfile(os.path.join(g, n)) and (
        n.lower().endswith('.exe') or n.lower().startswith('tru.exe')))
    names.sort(key=lambda n: n.lower() != 'tru.exe')
    if rec and rec.get('exe_backup') and rec['exe_backup'] not in names: names.append(rec['exe_backup'])
    if only is not None: names = [n for n in names if n in only]
    graph = EM.load_graph(EM.HASH_LIST, EM.REPO)
    why = None
    for n in names:
        p = os.path.join(g, n)
        if not os.path.isfile(p): continue
        h = md5_file(p)
        if not any(e.dst == h for e in graph.edges): continue          # not a chain stage
        pl = EM.plan(graph, h, target, clang)
        if not pl['ready']:
            if blocked is not None and not blocked:
                blocked.append(dict(source=n, label=pl['input_label'], reason=pl['reason'], clang_stages=[
                    s['stage'] for s in pl['steps'] if s.get('needs_clang')] if pl['needs_clang'] and not pl['clang'] else []))
            why = why or '%s (%s): %s' % (n, pl['input_label'], pl['reason']); continue
        if not run:
            return None, dict(source=n, source_md5=h, source_stage=pl['input_label'], target=target,
                              steps=[s['stage'] for s in pl['steps']]), None
        work = tempfile.mkdtemp(prefix='trudlc_exe_migrate_')
        try:
            rep = EM.run_plan(graph, pl, p, work, say=lambda s: print(s, flush=True))
            if not rep['ok']:
                why = '%s: %s' % (n, rep['reason']); continue
            with open(rep['final'], 'rb') as fh: data = fh.read()
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if md5(data) != target: why = '%s: result md5 %s' % (n, md5(data)); continue
        return data, dict(source=n, source_md5=h, source_stage=pl['input_label'], target=target,
                          steps=[s['stage'] for s in pl['steps']]), None
    return None, None, why or 'no exe of the game folder is a chain stage of docs/data/exe_hash_list.tsv'


_BOOK = {}
PACK11_LATER = object()  # exe_way(pack11=...): the caller has not looked for pack11.000 yet (its own check reports it)


def exe_book():
    """(tools/exe_from_catalogue.py as a module, its ExeBook) - the exe patch catalogue and the recipe of this checkout
    (docs/data/exe_patches.json, exe_range_recipe.json): tru.exe of the port from the player's own exe, no exe patch in
    the kit; (None, None) with the reason in _BOOK['why'] when those files are not here"""
    if 'book' not in _BOOK:
        _BOOK.update(book=(None, None), why='tools/exe_from_catalogue.py not found')
        d = next((q for q in (HERE, os.path.join(HERE, '..', 'tools')) if os.path.isfile(os.path.join(q, 'exe_from_catalogue.py'))), None)
        if d is not None:
            if os.path.abspath(d) not in sys.path: sys.path.insert(0, os.path.abspath(d))
            try:
                import exe_from_catalogue as XFC
                _BOOK.update(book=(XFC, XFC.ExeBook()), why='')
            except Exception as e: _BOOK['why'] = 'the exe catalogue cannot be read (%s: %s)' % (type(e).__name__, e)
    return _BOOK['book']


def exe_plan(x, pack11=PACK11_LATER):
    """what makes the kit exe x from the player's exe: dict(how, profile, src_md5, inputs, why, code). how 'catalogue':
    its md5 is a profile of the catalogue and the recipe (the normal way, no patch in the kit); 'patch': the kit's own
    exe patch, only when the md5 is no profile, or when the profile needs pack11.000 and the player has none; None:
    neither (code = the message of EXE_MESSAGES). inputs: md5 of the player's exes that way takes, best first"""
    XFC, book = exe_book()
    src = (x.get('source') or {}).get('md5')
    p = dict(how=None, profile=book.profile(x['md5']) if book else None, src_md5=src, inputs=[], why='', code=None)
    if p['profile'] and (pack11 or not book.needs_pack11(p['profile'])):
        p.update(how='catalogue', inputs=list(XFC.INPUTS))
    elif x.get('patch') and src:
        p.update(how='patch', inputs=[src] + ([m for m in XFC.INPUTS if m != src] if XFC and src == XFC.STEAMLESS_MD5 else []),
                 why='pack11.000 is not there' if p['profile'] else _BOOK['why'] or 'its md5 is no profile of the exe catalogue')
    else: p['code'] = 'no_pack11' if p['profile'] else 'kit_unknown'
    return p


def make_kit_exe(way, x, kit, pack11=None):
    """(the bytes of the kit exe, None) for a way 'source' / 'gog', or (None, why): in memory only, and only with the
    md5 the manifest names"""
    if way['how'] == 'catalogue':
        XFC, book = exe_book()
        try: tb = book.build(way['src'], way['profile'], pack11)
        except XFC.BuildError as e: return None, EXE_MESSAGES['build_failed'].format(e)
    else:
        import bsdiff4
        try:
            with open(os.path.join(kit, x['patch']), 'rb') as fh: tb = bsdiff4.patch(way['src'], fh.read())
        except (OSError, ValueError) as e: return None, EXE_MESSAGES['build_failed'].format('%s: %s' % (x['patch'], e))
    if md5(tb) != x['md5']: return None, EXE_MESSAGES['build_failed'].format('result MD5 mismatch: %s, expected %s' % (md5(tb), x['md5']))
    return tb, None


def exe_way(g, x, rec=None, exe_source=None, no_migrate=False, clang=None, run=True, say=print, only=None, pack11=PACK11_LATER):
    """how this install gets the kit exe x (manifest 'exe'), decided BEFORE the build so that a missing way stops in
    seconds and not after the whole build (Steam Deck 12 min, notebook 19.5 min measured). The order is the one the
    install always used: tru.exe is the kit exe already, the Steamless output by md5 (candidates below), the GOG exe,
    the Steamless output made with its default options (aligned in memory), then the migration steps of a chain-stage
    exe. Returns a dict: kind 'same' / 'source' / 'gog' / 'migrate' / None, cur (md5 of tru.exe), src (the Steamless
    output make_kit_exe starts from: 'source' / 'gog'), file (its name), how + profile (exe_plan: 'catalogue' = built from
    the catalogue and the recipe, 'patch' = the kit's exe patch), mig + info ('migrate'; mig is None when run=False: only
    planned), problem (the message when there is no way; kind None), msg (the same message as dict(code, args) of
    EXE_MESSAGES, for a translation).
    run=False / say: tru_setup.py's check (nothing runs, nothing printed); only: tru_setup.py build-copy (the files it
    stages); pack11: the player's pack11.000, None = not there (--dlc1-only), PACK11_LATER = not looked for yet."""
    def here(p):                                       # a file the install would see (only: the staged files)
        if not p or not os.path.isfile(p): return False
        inside = os.path.normcase(os.path.dirname(os.path.abspath(p))) == os.path.normcase(os.path.abspath(g))
        return only is None or not inside or os.path.basename(p) in only
    cur = md5_file(os.path.join(g, 'tru.exe'))
    way = dict(kind=None, cur=cur, src=None, file=None, how=None, profile=None, mig=None, info=None, problem=None, msg=None)
    if cur == x['md5']:
        say('tru.exe is already the patched one'); way['kind'] = 'same'; return way
    cands = [exe_source] if exe_source else [os.path.join(g, n) for n in (
        'tru.exe.unpacked.exe', 'tru.exe', 'tru.exe.steam_original.unpacked.exe', 'tru.exe.steamless_original')]
    if not exe_source and rec and rec.get('exe_backup'):    # update over an install: the exe it replaced (GOG original)
        cands.append(os.path.join(g, rec['exe_backup']))
    steam_named = [] if exe_source else steam_originals(g, only)   # the Steam original under another name (notebook)
    cands += [os.path.splitext(p)[0] + '.unpacked.exe' for p in steam_named]   # what Steamless writes next to it
    if not exe_source:                                 # last: any other kept copy (tru.exe.before_trudlcport_* without its record)
        cands += [p for p in (os.path.join(g, n) for n in sorted(os.listdir(g)) if n.lower().startswith('tru.exe.')) if p not in cands]
    plan = exe_plan(x, pack11)
    have = [(c, md5_file(c)) for c in cands if here(c)]
    sp, h = next(((c, h) for want in plan['inputs'] for c, h in have if h == want), (None, None))
    if sp:
        with open(sp, 'rb') as fh: src = fh.read()
        XFC = exe_book()[0]
        gog = h == GOG_EXE_MD5
        if XFC and h in XFC.INPUTS: src = XFC.normalise(src)[0]    # GOG / default options: the Steamless output, in memory
        if gog: say('tru.exe: GOG exe found (%s), used without Steamless' % sp)
        say('tru.exe: made from %s, %s' % (os.path.basename(sp), 'with the exe catalogue and recipe (profile %s)' % plan['profile'] if plan['how'] == 'catalogue' else 'with the exe patch of the kit (%s)' % plan['why']))
        way.update(kind='gog' if gog else 'source', src=src, file=os.path.basename(sp), how=plan['how'], profile=plan['profile'])
        return way
    mig_bytes = mig_info = mig_why = None
    blocked = []
    if not exe_source and not no_migrate:              # a chain-stage exe: migration steps
        mig_bytes, mig_info, mig_why = migrate_exe(g, x['md5'], clang, rec, run, only, blocked)
    if mig_info is not None:
        if run: say('tru.exe: %s migrated to the port\'s tru.exe in %d step(s) (%s), md5 checked after every step' % (
            mig_info['source'], len(mig_info['steps']), ', '.join(mig_info['steps'])))
        way.update(kind='migrate', mig=mig_bytes, info=mig_info); return way
    if mig_why: say('tru.exe: no migration steps (%s)' % mig_why)
    if plan['code']:                                       # no input exe would help
        code, args = plan['code'], [x['md5'], _BOOK['why'] or 'no profile of docs/data/exe_patches.json']
    elif exe_source: code, args = 'exe_source', [exe_source]
    else: code, args = no_way_message(g, x, cur, here, steam_named, blocked[0] if blocked else None)
    way.update(problem=EXE_MESSAGES[code].format(*args), msg=dict(code=code, args=args))
    return way


def tools_module():
    """scripts/tru_tools.py (ffmpeg, Steamless: found here or fetched), None in an older checkout without it"""
    if HERE not in sys.path: sys.path.insert(0, HERE)
    try: import tru_tools
    except ImportError: return None
    return tru_tools


def unlocked_way(a, g, x, rec, pack11):
    """exe_way for a game folder that has only the Steam tru.exe: Steamless (found here, or fetched with --fetch-tools)
    unlocks a copy of it outside the game folder, the way then starts from that file; None when that is not possible"""
    T = tools_module()
    if T is None or exe_plan(x, pack11)['code']: return None        # or no input exe would help
    original = T.steam_original(g)
    if original is None: return None
    if T.unlock_way(a.fetch_tools) is None and T.unlock_way(True) is not None:
        print('Steamless is not here. With --fetch-tools the installer downloads it and unlocks a copy of tru.exe itself:')
        print('\n'.join(T.table([T.unlock_way(True)['fetch']])))
    try: path = T.unlocked(original, a.fetch_tools, a.offline, print)
    except T.Problem as e: print(e); return None
    return exe_way(g, x, rec, str(path), a.no_exe_migrate, a.clang, pack11=pack11)


# the messages when there is no way to the kit exe (exe_way 'problem'); tru_setup.py check shows them translated from
# 'msg' (code + args: md5 values and file names) with the texts Setup.ExeMsg.<code> of scripts/lang
# (the window has its own plain words for them, Gui.ExeMsg.<code>)
EXE_MESSAGES = {
    'older_build': 'tru.exe: your tru.exe was patched by an older build of this port (MD5 {0}). Run Steamless (default options) on '
                   'tru.exe.steam_original: it writes tru.exe.steam_original.unpacked.exe next to it, then start again.',
    'steam_named': 'tru.exe: need the Steamless-unpacked v1.1 exe. Your tru.exe is {1}; the Steam original is in the '
                   'game folder as {2} (found by MD5). Run Steamless on {2} with default options (it writes {3} next to it) '
                   'and start again, or use --no-exe.',
    'steam_named_clang': 'tru.exe: need the Steamless-unpacked v1.1 exe. Your tru.exe is {1}; the Steam original is in '
                         'the game folder as {2} (found by MD5). Run Steamless on {2} with default options (it writes {3} next '
                         'to it) and start again; with clang (--clang or CLANG_DIR) the exe is migrated without Steamless, or '
                         'use --no-exe.',
    'steam': 'tru.exe: need the Steamless-unpacked v1.1 exe. Your tru.exe is {2} (the Steam '
             'original, as expected). Run Steamless on tru.exe with default options (it writes tru.exe.unpacked.exe next '
             'to it) and start again, or use --no-exe.',
    'unpacked_bad': 'tru.exe: {0} is there, but it is not what Steamless makes from the Steam exe v1.1 (its MD5 is {1}: damaged, '
                    'changed or made from another exe). Delete {0}, run Steamless on {2} again with default options and start '
                    'again, or use --no-exe.',
    'other': 'tru.exe: need the Steamless-unpacked v1.1 exe or the GOG exe (MD5 {1}). Your tru.exe is {2}: not a version this '
             'installer knows (changed, or another game version). Let Steam ("Verify integrity of game files") or GOG Galaxy '
             '("Verify / Repair") put the original back. Steam: then run Steamless on tru.exe with default options (it writes '
             'tru.exe.unpacked.exe next to it) and start again, or use --no-exe.',
    'other_gog': 'tru.exe: your tru.exe is {0}, not the GOG original (MD5 {1}): changed, or another game version. Let GOG Galaxy put '
                 'the original back ("Verify / Repair") and start again, or use --no-exe.',
    'chain_clang': 'tru.exe: need the Steamless-unpacked v1.1 exe or the GOG exe (MD5 {1}). Your tru.exe is {2}; {3} '
                   '(chain stage {4}) becomes the port\'s tru.exe only with clang (stages {5}), which was not found: --clang DIR or '
                   'CLANG_DIR. Without clang: put the Steam original (MD5 {6}) into the game folder, run Steamless on it with '
                   'default options and start again, or use --no-exe.',
    'exe_source': 'tru.exe: the file given with --exe-source ({0}) is neither the Steamless output of the Steam exe v1.1 nor the '
                  'GOG exe, or it is not there. Leave --exe-source out (the game folder is searched) or give the right file.',
    'no_pack11': 'tru.exe: pack11.000 (Lara\'s Shadow) not found; the port\'s tru.exe takes a few values from it, also for DLC 1 alone, '
                 'and this kit has no exe patch to use instead. Put pack11.000 into the DLC folder, or use --no-exe (only the DLC '
                 'files, tru.exe stays as it is).',
    'kit_unknown': 'tru.exe: this installer does not know the exe of this kit (MD5 {0}: {1}) and the kit has no exe patch. '
                   'The kit is newer than this installer: use the installer that came with the kit, or --no-exe.',
    'build_failed': 'tru.exe: the port\'s tru.exe could not be made ({0}). Nothing was written.',
}


# the names Steamless gives its output, with the file it was run on
UNPACKED_OF = (('tru.exe.unpacked.exe', 'tru.exe'), ('tru.exe.steam_original.unpacked.exe', 'tru.exe.steam_original'))


def no_way_message(g, x, cur, here, steam_named, blocked):
    """(code, args) of the message when exe_way finds no way: a file with the name of a Steamless output that is none, an
    exe of an older build of this port with its Steam original kept, the Steam original under another name, a chain-stage
    exe whose migration only lacks clang, else the general one (the Steam original or another exe)"""
    src = (x.get('source') or {}).get('md5') or 'any known'
    bad = next((n for n, of in UNPACKED_OF if here(os.path.join(g, n)) and here(os.path.join(g, of))
                and (md5_file(os.path.join(g, of)) == STEAM_EXE_MD5)), None)
    if bad:                                            # Steamless ran (or not), yet the file next to the original is no output
        return 'unpacked_bad', [bad, md5_file(os.path.join(g, bad)), dict(UNPACKED_OF)[bad]]
    if here(os.path.join(g, 'tru.exe.steam_original')) and cur != STEAM_EXE_MD5:
        return 'older_build', [cur, src]
    clang_only = bool(blocked and blocked['clang_stages'])
    if steam_named:
        name = os.path.basename(steam_named[0])
        return ('steam_named_clang' if clang_only else 'steam_named'), [src, cur, name, os.path.splitext(name)[0] + '.unpacked.exe']
    if cur == STEAM_EXE_MD5:
        return 'steam', [src, GOG_EXE_MD5, cur]
    if clang_only:
        return 'chain_clang', [src, GOG_EXE_MD5, cur, blocked['source'], blocked['label'], ', '.join(blocked['clang_stages']),
                               STEAM_EXE_MD5]
    if gog_folder(g): return 'other_gog', [cur, GOG_EXE_MD5]
    return 'other', [src, GOG_EXE_MD5, cur]


def gog_folder(g):
    """the game folder is a GOG install (GOG writes goggame-<id>.info / .hashdb next to the game)"""
    return os.path.isdir(g) and any(n.lower().startswith('goggame-') for n in os.listdir(g))


PLAN = os.path.normpath(os.path.join(HERE, '..', 'docs', 'data', 'install_plan'))   # the build plan of this repository
PLAN_HEAD = 'plan.json'


def recipe_folder(kit=None):
    """the folder with what this install is built by: the kit when one is named, else the build plan of the repository when it has one, else
    the folder kit next to this file"""
    return kit or (PLAN if is_plan(PLAN) else os.path.join(HERE, 'kit'))


def is_plan(folder):
    """the folder holds a build plan (tools/install_plan.py), not a kit"""
    return os.path.isfile(os.path.join(folder, PLAN_HEAD))


def recipe_head(folder):
    """the file that says the folder is a kit or a build plan (its time and size change with the content)"""
    return os.path.join(folder, PLAN_HEAD if is_plan(folder) or os.path.abspath(folder) == PLAN else 'manifest.json')


def read_plan(folder):
    """the build plan as a manifest; a clear stop (exit 1) when it is not complete"""
    try:
        P = repo_tool('install_plan'); plan = P.load(folder); missing = P.missing_tables(plan)
        if missing: raise ValueError(P.MISSING % ('docs/data/%s missing' % ', docs/data/'.join(missing)))
        return plan
    except (ValueError, KeyError, RuntimeError) as e: sys.exit('%s; nothing was built, the game folder was not changed.' % e)


def corrected(f, old, src_bytes, arcs):
    """(the finished file with its audio muted, None) from old (build_old) and the corrections of the build plan, f['fix'] as
    tools/install_plan.py apply() has it; (None, error) when a file of the player it takes words from is not there or another one"""
    fix = f['fix']; read = {}; pc, why = pc_sections(dict(pcsec=fix.get('places')), arcs); q = fix.get('update')
    if why: return None, why
    if q:
        b = arcs[q['archive']].read(q['name'], q['spec']) if q['archive'] in arcs else None
        if b is None or md5(b) != q['md5']: return None, 'Xbox file %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        read['update'] = cdrm_decode(b, 'be') if b[:4] == b'CDRM' else b
    if f['mode'] == 'cdrm': src_bytes = cdrm_decode(src_bytes, 'be' if f['source']['kind'] == 'xbox' else 'le')
    try: return repo_tool('install_plan').apply(old, fix, dict(read, old=old, file=src_bytes, pc=pc)), None
    except (ValueError, KeyError, struct.error) as e: return None, 'corrections do not fit (%s)' % e


def read_manifest(kit):
    """manifest.json of the kit folder, or the build plan (is_plan) in the same form; a clear stop with the path (exit 1, no
    traceback) when it is not there or is not a readable JSON object"""
    if recipe_head(kit).endswith(PLAN_HEAD): return read_plan(kit)
    p = os.path.join(kit, 'manifest.json')
    if not os.path.isfile(p):
        sys.exit('No manifest.json in the kit folder %s: choose the kit folder in which manifest.json lies (next to '
                 'patches/); nothing was built, the game folder was not changed.' % os.path.abspath(kit))
    try:
        with open(p, encoding='utf-8') as fh: man = json.load(fh)
    except (OSError, ValueError) as e:
        sys.exit('The kit manifest %s cannot be read (%s): choose the kit folder in which a complete manifest.json lies '
                 '(unpack or download the kit again); nothing was built, the game folder was not changed.' % (os.path.abspath(p), e))
    if not isinstance(man, dict) or not isinstance(man.get('files'), list):
        sys.exit('The kit manifest %s is not a kit manifest (no file list): choose the kit folder in which manifest.json '
                 'lies; nothing was built, the game folder was not changed.' % os.path.abspath(p))
    return man


PACK_ZLIB_LEVEL = 6     # every packed DRM: what counts is raw_md5 (the content). Level 9 only gave the kit's packed md5 with the
                         # zlib that built the kit; level 6 is 3 - 4.5x faster for +0.8 % size (the game reads any level)


def zlib_level():
    """level for the packed DRMs without libdeflate: 9 with --reference-zlib (the kit's packed md5), else PACK_ZLIB_LEVEL"""
    return PACK_ZLIB_LEVEL if _W.get('fast_zlib', True) else 9


def fill_audio(entry, patched, src_bytes, arcs, clock=None):
    """'audio' (issue #106 step 2): the patch gives the file with its audio muted (checked by MD5); the audio is decoded
    from the player's Xbox record with ffmpeg and encoded here. Returns (bytes, status): 'exact' (the reference MD5),
    'equivalent' (same content, other zlib), 'audio' (other audio bytes: ffmpeg's XMA decoder differs a little between
    PCs; every other byte is the reference's and every channel / Wave is within audio_fill.TOL_DB of the kit's SNR).
    clock: a Clock that gets the audio phases of audio_fill (ffmpeg, encode, SNR) and 'au_zlib'."""
    AF = audio_tools(); q = entry['audio']
    if md5(patched) != q['muted_md5']: return None, 'muted MD5 mismatch'
    times = {}
    try:
        if q['kind'] == 'mul':
            x = q['xbox']; xd = arcs[x['archive']].read(x['name'], x['spec']) if x['archive'] in arcs else None
            if xd is None or md5(xd) != x['md5']:
                return None, 'Xbox audio %s in %s %s' % (x['name'], x['archive'], 'missing' if xd is None else 'has a different MD5')
            _mark(clock, 'au_read')
            out, snr = AF.fill_mul(patched, xd, threads=_W.get('threads', 1), pool=_W.get('pool'), times=times,
                                   share=entry.get('twin', False)); ref = q['snr']
            # pool: main process only (split_first); threads: the CPUs the worker processes leave free
        else:
            xraw = cdrm_decode(src_bytes, 'be'); _mark(clock, 'au_cdrm_decode')
            out, snr = AF.fill_waves(patched, xraw, q['waves'], q.get('mute', 1), q.get('hdr'), times=times)
            ref = [w[2] for w in q['waves']]
    except (ValueError, OSError) as e:
        return None, 'audio conversion failed (%s); is ffmpeg with the XMA decoder installed?' % str(e)[:200]
    if clock is not None:
        for k, v in times.items(): clock.add('au_' + k, v)
    bad = AF.quality(snr, ref)
    if bad:
        return None, 'audio quality below the kit (%s %d: %s dB, kit %s dB): a different ffmpeg? Please report its version.' % (
            'channel' if q['kind'] == 'mul' else 'Wave', bad[0], snr[bad[0]], ref[bad[0]])
    if entry['mode'] == 'cdrm':
        if md5(out) != entry['raw_md5']:
            enc = cdrm_encode(out, level=zlib_level()); _mark(clock, 'au_zlib')
            return enc, 'audio'
        enc = cdrm_encode(out, level=zlib_level()); _mark(clock, 'au_zlib')
        return enc, 'exact' if md5(enc) == entry['md5'] else 'equivalent'
    return out, 'exact' if md5(out) == entry['md5'] else 'audio'


def lang_tools():
    """tools/lang_variants_build.py of the repository (#142): the language files of the DLC cutscenes and voice lines"""
    if 'lang' not in _CONV:
        audio_tools()                                      # same folder, on sys.path
        import lang_variants_build
        _CONV['lang'] = lang_variants_build
    return _CONV['lang']


def lang_packages(packs):
    pk = lang_tools().Packages('')
    pk.packs = [packs[n] for n in ('pack11.000', 'pack10.000') if n in packs]   # the files the installer found
    return pk


def language_files(packs, langs, dlc1_only):
    """the language files to build (issue #106 step 2, #142) from the player's packages, as entries for the worker
    processes: (entries, problems)"""
    LV = lang_tools()
    rows = [r for r in LV.read_list() if r['language'] in langs]
    pk = lang_packages(packs)
    if dlc1_only: rows = [r for r in rows if pk.records(LV.stream_of(r['path']))[0] == packs.get('pack10.000')]
    bad = []
    for r in rows:                                         # every record there before anything is built
        if int(r['spec'], 16) not in pk.records(LV.stream_of(r['path']))[1]:
            bad.append('%s: no %s record %s in your Xbox packages' % (r['path'], r['language'], r['spec']))
    return [dict(rel=r['path'], size=r['size'], aux=['audio'], audio=dict(kind='mul'), lang=r) for r in rows], bad


def gate_languages(rows, reps, stage):
    """the #142 gate on the built language files: problems"""
    res = lang_tools().gate(rows, reps, stage, walk=False)
    return ['%s: %s %s' % (x['path'], x['verdict'], x['note']) for x in res if x['verdict'] not in ('ok', 'ok-quality')]


def keep_languages(g, stage, lang_files, have):
    """have: {rel: md5} of language files an earlier install of the same build left in mods/ (reuse_languages): the ones
    of lang_files are linked (else copied) into the stage instead of built. Returns {rel: md5} of the files taken over."""
    kept = {}
    for f in lang_files:
        h = have.get(f['rel'])
        if not h: continue
        dst = os.path.join(stage, f['rel']); os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            src = os.path.join(g, 'mods', f['rel'])
            try: os.link(src, dst)
            except OSError: shutil.copy2(src, dst)
        if md5_file(dst) == h: kept[f['rel']] = h
    return kept


def build_old(entry, src_bytes, pc_bytes, pcsec_bytes=None, conv_bytes=None, clock=None, pieces=None):
    """Patch source for one file (the kit builder calls the very same function). pcsec_bytes: pc_sections() output,
    conv_bytes: conversions() output; clock: a Clock that gets 'old_cdrm_decode', 'tex' (texture sections), 'old_pc', 'layout';
    pieces: for 'layout', the Pieces both kept the sections in. With 'layout' the source is the laid out DRM and the PC sections, without
    it the Xbox DRM with every converted piece behind it."""
    if entry['mode'] == 'cdrm':
        raw = cdrm_decode(src_bytes, 'be' if entry['source']['kind'] == 'xbox' else 'le')
        old = bytearray(raw); _mark(clock, 'old_cdrm_decode')
        if 'tex' in entry['aux']: old += tex_aux(raw, pieces); _mark(clock, 'tex')
        if 'layout' in entry['aux']:                          # instead of the loose pieces: they are all in it
            b, why = layout_aux(entry, raw, pieces)
            if b is None: raise RuntimeError('%s: %s' % (entry['rel'], why))
            old = bytearray(b); _mark(clock, 'layout')
        if 'pc' in entry['aux'] and pc_bytes is not None: old += cdrm_decode(pc_bytes, 'le'); _mark(clock, 'old_pc')
    else:
        old = bytearray(src_bytes)
        if 'pc' in entry['aux'] and pc_bytes is not None: old += pc_bytes
    if any(k in entry['aux'] for k in ('img', 'conv', 'mulconv', 'musconv', 'swap', 'swapmix', 'swaptyp', 'fieldtyp', 'shd', 'xtex', 'loc', 'xraw', 'pcshd', 'shdr', 'dtpmask', 'xdrm')):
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
        out = cdrm_encode(new, level=zlib_level())
        return out, 'exact' if md5(out) == entry['md5'] else 'equivalent'   # 'equivalent' = same content, other zlib build
    return (new, 'exact') if md5(new) == entry['md5'] else (None, 'result MD5 mismatch')


# ------------------------------------------------------------------ progress
class Clock:
    """seconds per phase of one file (--timing and the timing lines at the end): mark(phase) books the time since the
    last mark, add(phase, s) books seconds measured elsewhere (and restarts the clock)"""
    def __init__(self):
        self.t = {}; self.last = time.perf_counter()

    def mark(self, phase):
        now = time.perf_counter(); self.t[phase] = self.t.get(phase, 0.0) + now - self.last; self.last = now

    def add(self, phase, s):
        self.t[phase] = self.t.get(phase, 0.0) + s; self.last = time.perf_counter()


def _mark(clock, phase):
    if clock is not None: clock.mark(phase)


def timing_lines(files, results, wall):
    """the timing summary: wall clock per install phase, worker seconds per file phase and per file type"""
    out = ['Timing (wall clock): ' + ', '.join('%s %.1f s' % kv for kv in wall.items())]
    phases, kinds, n = {}, {}, 0
    for f in files:
        r = results.get(f['rel']) or {}
        if not r.get('t'): continue
        n += 1; s = sum(r['t'].values())
        for k, v in r['t'].items(): phases[k] = phases.get(k, 0.0) + v
        k = os.path.splitext(f['rel'])[1].lower() or '(none)'
        c = kinds.setdefault(k, [0, 0.0]); c[0] += 1; c[1] += s
    tot = sum(phases.values()) or 1.0
    out.append('Timing (worker seconds, %d files built, %.0f s): ' % (n, tot) + ', '.join(
        '%s %.1f s (%.1f %%)' % (k, v, 100 * v / tot) for k, v in sorted(phases.items(), key=lambda kv: -kv[1])))
    out.append('Timing by file type: ' + ', '.join('%s %d files %.1f s' % (k, c[0], c[1]) for k, c in sorted(
        kinds.items(), key=lambda kv: -kv[1][1])))
    return out


def skip_lines(files, results):
    """every texture / section a converter left out (file, kind, section id, exception) and the counts: the bytes are
    the same as before (they were always left out), only now it is visible"""
    out, counts = [], {}
    for f in files:
        for kind, sid, err in (results.get(f['rel']) or {}).get('skip') or []:
            out.append('  skipped %s %08x in %s: %s' % (kind, sid, f['rel'], err))
            counts[kind] = counts.get(kind, 0) + 1
    if not counts: return ['Converters left nothing out (0 textures, 0 sections skipped).']
    return ['Converters left out (the same on every PC; the patch carries the difference): %s' % ', '.join(
        '%d %s%s' % (n, k, '' if n == 1 else 's') for k, n in sorted(counts.items()))] + out


def write_timing(path, files, results, jobs, summary=None):
    """--timing FILE: one JSON line per built file (rel, type, aux, status, size, seconds per phase), then a summary
    line; appended, so a stopped and resumed install keeps both parts"""
    if not path: return
    with open(path, 'a', encoding='utf-8') as fh:
        for f in files:
            r = results.get(f['rel']) or {}
            if not r.get('t'): continue
            fh.write(json.dumps(dict(rel=f['rel'], ext=os.path.splitext(f['rel'])[1].lower(), aux=f['aux'], st=r.get('st'),
                                     size=f.get('size'), sec=round(sum(r['t'].values()), 4), t=r['t'])) + '\n')
        if summary is not None:
            fh.write(json.dumps(dict(summary=summary, jobs=jobs, cpus=os.cpu_count())) + '\n')


def _cost(f):
    """rough cost of a kit file (seconds on one laptop core) for the order and the time-left estimate: the .mul audio is
    encoded block by block (~45 us per 64 samples per channel), a DRM costs ~0.2 s per MB and ~5 ms per Wave; without
    the native library about 1 ms per block, 2 s per MB and 40 ms per Wave"""
    q = f.get('audio') if 'audio' in f['aux'] else None; slow = not native()
    if q and q['kind'] == 'mul': return 0.1 + f['size'] / 36 * (1e-3 if slow else 45e-6)
    return 0.1 + f['size'] * (2e-6 if slow else 0.2e-6) + ((0.04 if slow else 0.005) * len(q['waves']) if q else 0)


def _ram_need(f):
    """RAM (bytes) a file takes at its peak in a worker process, on top of the idle process (measured: big DRMs 13 - 17
    times the file, .mul about 7 times), and in the ffmpeg that decodes its Waves"""
    need = (17 if f.get('mode') == 'cdrm' else 7) * f['size'] + (10 << 20); q = f.get('audio') or {}
    if q.get('kind') == 'mul' or not q.get('waves'): return need
    AF = audio_tools(); return need + (min(len(q['waves']), AF.FFMPEG_BATCH) * AF.FFMPEG_WAVE_MB << 20)


class Queue:
    """which file starts next: the long ones first, never more RAM than the budget (one file always runs). Files that need
    much RAM get at most half of the processes while others wait, so the audio (little RAM) keeps the CPUs busy. A .mul
    of the same size as one before it ('twin': the English language file of a plain file, music with common channels)
    comes last: by then the channels it shares are encoded (run_cache.py)."""
    BIG = 200 << 20

    def __init__(self, files, jobs, budget):
        files = sorted(files, key=lambda f: -_cost(f)); first = {}
        for f in files:
            if (f.get('audio') or {}).get('kind') == 'mul': first.setdefault(f['size'], []).append(f)
        late = []
        for q in first.values():
            if len(q) > 1:
                for f in q: f['twin'] = True
                late += [f['rel'] for f in q[1:]]
        files.sort(key=lambda f: f['rel'] in late)
        self.jobs, self.budget = jobs, budget; self.run = []
        self.big = [f for f in files if _ram_need(f) > self.BIG]; self.small = [f for f in files if _ram_need(f) <= self.BIG]

    def next(self):
        """the next file to start, None when nothing (more) may start now"""
        if len(self.run) >= self.jobs: return None
        left = self.budget - sum(_ram_need(f) for f in self.run) if self.budget else float('inf')
        half = sum(_ram_need(f) > self.BIG for f in self.run) >= max(1, self.jobs // 2)
        for q in ((self.small, self.big) if half else (self.big, self.small)):
            for i, f in enumerate(q):
                if _ram_need(f) <= left or not self.run: self.run.append(q.pop(i)); return f
        return None

    def done(self, f): self.run.remove(f)


def _hms(s):
    s = int(s); return '%d h %02d min' % (s // 3600, s // 60 % 60) if s >= 3600 else '%d min %02d s' % (s // 60, s % 60)


class Progress:
    """progress lines for the file phase: every 25 files, and at most every QUIET seconds while long files run, with
    the share of the estimated work done, the time left (extrapolated from the work done so far) and the running files"""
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


def _init_worker(pack_paths, game, kit, stage, check, ffmpeg=None, threads=1, cache=None, reference_zlib=False):
    if cache: run_cache().open_dir(cache)              # conversion results shared with the other processes
    _W['packs'] = pack_paths; _W['fast_zlib'] = not reference_zlib
    if ffmpeg: audio_tools().set_ffmpeg(ffmpeg)
    _W['threads'] = threads                            # encode threads per worker for the .mul audio (same bytes)
    arcs = {k: Archive(q, 'be') for k, q in pack_paths.items()}
    arcs['patch.000'] = Archive(os.path.join(game, 'patch.000'), 'le')
    arcs['bigfile.000'] = Archive(os.path.join(game, 'bigfile.000'), 'le')
    _W.update(arcs=arcs, kit=kit, stage=stage, check=check)


def _process_file(f):
    """Rebuild one kit file. Returns dict(rel, err, st, h, t). The result is written straight to the stage folder;
    t = seconds per phase (Clock)."""
    ck = Clock()
    del SKIPS[:]
    r = _process_timed(f, ck)
    if ck.t: r['t'] = {k: round(v, 4) for k, v in ck.t.items()}
    if SKIPS: r['skip'] = list(SKIPS)
    return r


def _process_timed(f, ck):
    arcs, kit, stage, check = _W['arcs'], _W['kit'], _W['stage'], _W['check']
    if 'lang' in f:                                   # a language file (#142)
        if 'lang_packs' not in _W: _W['lang_packs'] = lang_packages(_W['packs'])
        rep = lang_tools().build_row(f['lang'], _W['lang_packs'], stage, _W['threads'], share=f.get('twin', False))
        if md5_file(os.path.join(stage, f['rel'])) != rep['md5']:
            return dict(rel=f['rel'], err='%s: written file differs from memory (disk problem?)' % f['rel'])
        ck.mark('language')
        return dict(rel=f['rel'], err=None, st='lang', h=rep['md5'], rep=rep)
    s = f['source']
    if s is None:                                     # port-authored text (MD5.txt, notes): shipped as is
        if check: return dict(rel=f['rel'], err=None)
        tb = open(os.path.join(kit, f['patch']), 'rb').read(); st = 'exact' if md5(tb) == f['md5'] else 'bad'
    else:
        if s['archive'] in OPTIONAL_ARCHIVES and s['archive'] not in arcs:   # a costume pack the player does not have
            return dict(rel=f['rel'], err=None, st='optional', needs=s['archive'])
        sb = arcs[s['archive']].read(s['name'], s['spec']) if s['archive'] in arcs else None
        if sb is None or md5(sb) != s['md5']:
            return dict(rel=f['rel'], err='%s: source %s in %s %s' % (f['rel'], s['name'], s['archive'], 'missing' if sb is None else 'has a different MD5 (different game/DLC version?)'))
        ck.mark('read')
        if f.get('fallback') and not all(n in arcs for n in f['fallback']['needs']):   # optional Xbox file missing
            if check: return dict(rel=f['rel'], err=None)
            tb, st = fallback(f, arcs, sb)
            if tb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], st))
            ck.mark('fallback')
            out = os.path.join(stage, f['rel']); os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as fo: fo.write(tb)
            h = md5_file(out)
            if h != md5(tb): return dict(rel=f['rel'], err='%s: written file differs from memory (disk problem?)' % f['rel'])
            ck.mark('write')
            return dict(rel=f['rel'], err=None, st=st, h=h)
        pb = None
        if f.get('pc_also'):
            q = f['pc_also']; pb = arcs[q['archive']].read(q['name'], q['spec'])
            if pb is None or md5(pb) != q['md5']: return dict(rel=f['rel'], err='%s: PC file %s missing or different' % (f['rel'], q['name']))
            ck.mark('read')
        xb = None; pieces = Pieces(pb) if 'layout' in f['aux'] else None
        if 'pcsec' in f['aux']:
            xb, why = pc_sections(f, arcs, pieces)
            if xb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], why))
            ck.mark('pcsec')
        cb, why = conversions(f, arcs, sb, ck, pieces)
        if cb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], why))
        old = build_old(f, sb, pb, xb, cb, ck, pieces)                 # also in --check: catches numpy/Python conversion drift before installing
        ck.mark('build_old')
        if f.get('old_md5') and md5(old) != f['old_md5']:
            why = ''
            if f.get('tex_md5') and 'tex' in f['aux']:
                why = ' (texture conversion differs: numpy %s)' % __import__('numpy').__version__ if md5(tex_aux(cdrm_decode(sb, 'be'))) != f['tex_md5'] else ' (decompression differs)'
            return dict(rel=f['rel'], err='%s: converted source differs from the kit%s. Please report your Python and numpy versions.' % (f['rel'], why or ' (numpy/python difference?)'))
        if check: return dict(rel=f['rel'], err=None)
        if 'fix' in f:
            new, why = corrected(f, old, sb, arcs); ck.mark('corrections')
            if new is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], why))
        else:
            import bsdiff4
            with open(os.path.join(kit, f['patch']), 'rb') as fh: new = bsdiff4.patch(old, fh.read())
            ck.mark('bsdiff')
        if 'audio' in f['aux']: tb, st = fill_audio(f, new, sb, arcs, ck)
        else: tb, st = finish(f, new); ck.mark('zlib')
        if tb is None: return dict(rel=f['rel'], err='%s: %s' % (f['rel'], st))
    if st == 'bad': return dict(rel=f['rel'], err='%s: kit file damaged' % f['rel'])
    out = os.path.join(stage, f['rel']); os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'wb') as fo: fo.write(tb)
    h = md5_file(out)                                  # re-read from disk: catches disk/antivirus problems
    if h != md5(tb): return dict(rel=f['rel'], err='%s: written file differs from memory (disk problem?)' % f['rel'])
    ck.mark('write')
    return dict(rel=f['rel'], err=None, st=st, h=h)


def _process_safe(f):
    try: return _process_file(f)
    except Exception as e: return dict(rel=f['rel'], err='%s: unexpected error %s: %s' % (f['rel'], type(e).__name__, e))
    finally: _CONV.pop('raw', None)                    # cdrm_decode's last result


# ------------------------------------------------------------------ workers, order, a stopped install
WORKER_MB = 150          # RAM one worker process needs for a small file (idle ~70 MB); the big files wait in Queue until the
                         # free RAM holds them (_ram_need)
RESERVE_MB = 512         # left free for the main process and the system
MAX_AUTO_JOBS = 64       # default ceiling without --jobs; the real limit is the physical cores and the free RAM (on an
                         # i9-9980XE 18 cores / 36 threads: 18 processes 10.1x, 32 processes 9.6x - hyperthreads add nothing)
JOURNAL = 'trudlcport_progress.jsonl'   # in the stage folder: the build, then one line per finished file


def avail_ram_mb():
    """free physical RAM in MB (Windows, Linux / Steam Deck), None when unknown (macOS: the CPU count decides)"""
    try:
        if os.name == 'nt':
            import ctypes
            class _MS(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_uint32), ('dwMemoryLoad', ctypes.c_uint32)] + [(n, ctypes.c_uint64) for n in (
                    'ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile', 'ullTotalVirtual', 'ullAvailVirtual',
                    'ullAvailExtendedVirtual')]
            m = _MS(); m.dwLength = ctypes.sizeof(_MS)
            return m.ullAvailPhys >> 20 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else None
        with open('/proc/meminfo') as fh:
            for line in fh:
                if line.startswith('MemAvailable:'): return int(line.split()[1]) >> 10
    except (OSError, ValueError, AttributeError):
        return None
    return None


def physical_cores():
    """physical CPU cores (Windows: GetLogicalProcessorInformationEx RelationProcessorCore; Linux / Steam Deck: distinct
    physical id + core id in /proc/cpuinfo); None when unknown (macOS, errors)"""
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.windll.kernel32; size = ctypes.c_uint32(0)
            k32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))
            buf = ctypes.create_string_buffer(size.value)
            if not size.value or not k32.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(size)): return None
            n = off = 0
            while off < size.value:                        # one record per core: Relationship, Size, ...
                n += 1; off += struct.unpack_from('<I', buf.raw, off + 4)[0]
            return n or None
        cores, phys = set(), None
        with open('/proc/cpuinfo') as fh:
            for line in fh:
                key, _, value = line.partition(':')
                if key.strip() == 'physical id': phys = value.strip()
                if key.strip() == 'core id': cores.add((phys, value.strip()))
        return len(cores) or None
    except (OSError, ValueError, AttributeError, struct.error):
        return None


def auto_jobs(n_files, requested=0):
    """worker processes and why: --jobs when given; else one per physical core (logical CPUs when unknown) up to
    MAX_AUTO_JOBS, and no more than the free RAM holds (WORKER_MB each after RESERVE_MB)"""
    if requested > 0: return max(1, min(requested, n_files or 1)), '--jobs'
    cores = physical_cores()
    cpus = cores or os.cpu_count() or 1
    jobs, why = min(cpus, MAX_AUTO_JOBS), '%d %s' % (cpus, 'cores' if cores else 'CPUs')
    ram = avail_ram_mb()
    if ram is not None and (ram - RESERVE_MB) // WORKER_MB < jobs:
        jobs, why = int((ram - RESERVE_MB) // WORKER_MB), '%.1f GB free RAM' % (ram / 1024.0)
    return max(1, min(jobs, n_files or 1)), why


def split_first(order, jobs, share_factor=1.0):
    """the .mul files that would end last on their own: longer than share_factor x an even share of all the work
    (sum of _cost / jobs). The main process encodes them one by one with their ranges spread over the whole pool
    (mul_audio_nch.plane_jobs: same bytes for any process count, tools/mul_audio_nch.py --selftest); everything else goes
    one file per process. Night run 20.12.: with factor 1.0 no kit file qualified (longest 544 vs share 920 at 18 jobs),
    yet the first files only ended after ~1000 s under load - hence the factor"""
    if jobs < 2: return []
    share = sum(_cost(f) for f in order) / jobs * share_factor
    return [f for f in order if (f.get('audio') or {}).get('kind') == 'mul' and 'audio' in f['aux'] and 'lang' not in f and _cost(f) > share]


def language_list():
    """{path: (md5, md5 without its audio)} of the language files this installer builds (docs/data/lang_variants_md5.tsv)"""
    p = os.path.join(os.path.dirname(HERE), 'docs', 'data', 'lang_variants_md5.tsv')
    if not os.path.isfile(p): return {}
    with open(p, encoding='utf-8') as fh: rows = [ln.rstrip('\r\n').split('\t') for ln in fh if ln.strip() and ln[0] != '#']
    return {r[2]: (r[0], r[5]) for r in rows if len(r) > 5 and r[0] != 'md5'}


def build_id(man):
    """the id of what a kit installs: md5 over path and md5 of every finished file (a packed DRM: of its content), tru.exe
    and the language files. The same result has the same id, whatever the patches, sources and names of the kit are.
    Worked out from the manifest, so older kits have one too (the kit's own field 'build_id' is for reading only)"""
    rows = {f['rel']: f.get('raw_md5') or f.get('md5') for f in man.get('files') or []}
    rows['tru.exe'] = (man.get('exe') or {}).get('md5')
    if man.get('lang_variants'): rows.update((rel, h[0]) for rel, h in language_list().items())
    return md5('\n'.join('%s\t%s' % (rel, h) for rel, h in sorted(rows.items())).encode('utf-8'))


def build_text(d):
    """name and id of a kit or an install record, for the output"""
    return '%s (id %s)' % (d.get('build'), d['build_id'][:8]) if d.get('build_id') else str(d.get('build'))


def installed_as(f, path, h, reencoded=False):
    """what a finished file (path, its md5 h) is for the kit file f, by its content alone: 'exact' = the kit's md5,
    'equivalent' = the same content packed otherwise, 'fallback' = the port's own version of a part, 'audio' = every
    byte but the audio is the kit's (only when reencoded: an install encoded it here and checked its quality); None =
    another file, or it cannot be told (no numpy for the audio)"""
    if h == f['md5']: return 'exact'
    if h == (f.get('fallback') or {}).get('md5'): return 'fallback'
    packed, q = f.get('mode') == 'cdrm', f.get('audio') if reencoded else None
    if not packed and not q: return None
    try:
        with open(path, 'rb') as fh: b = fh.read()
        if packed and cdrm_md5(b) == f['raw_md5']: return 'equivalent'
        if not q: return None
        AF = audio_tools(); b = cdrm_decode(b, 'le') if packed else b
        muted = AF.mute_mul(b) if q['kind'] == 'mul' else AF.mute_waves(b, q['waves'], q.get('mute', 1))
        return 'audio' if md5(muted) == q['muted_md5'] else None
    except (OSError, ValueError, IndexError, struct.error, zlib.error, RuntimeError, ImportError): return None


def language_is(row, path, h):
    """the installed language file (its md5 h) is the one of the list row (md5, md5 without its audio)"""
    if h == row[0]: return True
    try:
        with open(path, 'rb') as fh: return lang_tools().container_md5(fh.read()) == row[1]
    except (OSError, ValueError, IndexError, struct.error, RuntimeError, ImportError): return False


def side_by_side(work, items):
    """[work(item)] with a few threads: reading, md5 and zlib run beside each other"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool: return list(pool.map(work, items))


def other_files(g, rec, man):
    """what in the record of an installer without ids is not the result of this kit: paths, [] = all of it is. The md5
    values of the record decide where they can, only the files packed or encoded here are read (verify() checks that the
    files are still the recorded ones)"""
    have = dict(rec.get('files') or {}); exe = (rec.get('extra') or {}).get('tru.exe')
    languages = language_list() if man.get('lang_variants') else {}
    audio = set(rec.get('audio_reencoded') or []); made_here = audio | set(rec.get('equivalent') or []); bad = []; read = []
    if man.get('exe') and exe and exe != man['exe']['md5']: bad.append('tru.exe')
    for f in man['files']:
        h = have.pop(f['rel'], None)
        if h is None:                                      # not installed: only where the player chose or lacks it
            if not (rec.get('dlc1_only') and f.get('dlc') == 'dlc2') and (f.get('source') or {}).get('archive') not in OPTIONAL_ARCHIVES:
                bad.append(f['rel'])
        elif h not in (f['md5'], (f.get('fallback') or {}).get('md5')): (read if f['rel'] in made_here else bad).append(f['rel'])
    bad += [rel for rel in have if rel not in languages]
    if bad: return bad                                     # known without reading a file
    kit = {f['rel']: f for f in man['files']}

    def is_kit(rel):
        path, h = os.path.join(g, 'mods', rel), rec['files'][rel]
        return installed_as(kit[rel], path, h, rel in audio) if rel in kit else language_is(languages[rel], path, h)

    todo = read + sorted(have)
    return [rel for rel, ok in zip(todo, side_by_side(is_kit, todo)) if not ok]


def record_is_kit(g, rec, man):
    """the install record names the result of this kit: the same id; a record of an installer without ids: the same name
    and every file by its content (two kits can have the same name)"""
    if not rec or rec.get('build') is None: return False
    if rec.get('build_id'): return rec['build_id'] == build_id(man)
    return rec['build'] == man.get('build') and not other_files(g, rec, man)


def note_id(g, rec, man):
    """the id into a record without one, once its files were found to be this kit's: the next run needs not read them"""
    if rec.get('build_id'): return
    rec['build_id'] = build_id(man)
    with open(os.path.join(g, RECORD), 'w') as fh: json.dump(rec, fh, indent=1)


def open_journal(stage, man):
    """append handle of the stage's journal (first line: the build), so a stopped install can go on"""
    os.makedirs(stage, exist_ok=True)
    p = os.path.join(stage, JOURNAL); new = not os.path.isfile(p)
    fh = open(p, 'a', encoding='utf-8')
    if new: fh.write(json.dumps(dict(build=man['build'], build_id=build_id(man))) + '\n'); fh.flush()
    return fh


def resume_stage(g, man):
    """the newest stage folder a stopped install of the same build left: (path, {rel: result}) with only the files whose
    md5 on disk is the one the journal recorded; (None, {}) when there is none. A journal without an id (older
    installer, same name): only the files that are this kit's by their content"""
    kit = {f['rel']: f for f in man['files']}; ident = build_id(man)
    for d in sorted((n for n in os.listdir(g) if n.startswith('mods.new_')), reverse=True):
        p = os.path.join(g, d, JOURNAL)
        if not os.path.isfile(p): continue
        rows = [json.loads(ln) for ln in open(p, encoding='utf-8') if ln.strip()]
        if not rows or (rows[0]['build_id'] != ident if 'build_id' in rows[0] else rows[0].get('build') != man['build']): continue
        done = {}
        for r in rows[1:]:
            q = os.path.join(g, d, r['rel']); st = r['st']
            if not os.path.isfile(q) or md5_file(q) != r['h']: continue
            if 'build_id' not in rows[0]: st = installed_as(kit[r['rel']], q, r['h'], st == 'audio') if r['rel'] in kit else None
            if st: done[r['rel']] = dict(rel=r['rel'], err=None, st=st, h=r['h'], **({'rep': r['rep']} if 'rep' in r else {}))
        return os.path.join(g, d), done
    return None, {}


def folder_size(folder):
    """bytes of the files below a folder"""
    return sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(folder) for n in names)


def leftovers(g, used=None):
    """a line for every stage folder a stopped install left that this one does not go on with: named, never deleted"""
    names = sorted(n for n in os.listdir(g) if n.startswith('mods.new_') and os.path.isdir(os.path.join(g, n))) if os.path.isdir(g) else []
    return ['NOTE: %s (%.1f GB) is left of an earlier stopped install and not used any more: delete it to free the space.' % (
        n, folder_size(os.path.join(g, n)) / 1e9) for n in names if os.path.join(g, n) not in (used, '%s.cache' % used)]


def reusable_status(f, rec):
    """the status the install that wrote rec gave a file of the same build: 'fallback', 'audio' (other encoder bytes
    within the kit's SNR), 'equivalent' (other zlib) or 'exact'"""
    if f['rel'] in (rec.get('fallback') or []): return 'fallback'
    if f['rel'] in (rec.get('audio_reencoded') or []): return 'audio'
    return 'equivalent' if f['rel'] in (rec.get('equivalent') or []) else 'exact'


def reuse_present(g, man, rec, stage, todo, packs, res):
    """'already there' check: every kit file of todo that is not built yet (res) and lies in the game's mods/ as
    this kit makes it - with the md5 the install record of the same build (id) wrote, else by its content (installed_as:
    any build, any machine) - is linked (else copied) into the stage folder instead of being built again. A fallback is
    not taken over when the optional Xbox file it lacked is there now (the exact bytes can be built). The old mods/ itself
    is kept as before (renamed). Returns {rel: result} of the files taken over."""
    mods = os.path.join(g, 'mods')
    if not os.path.isdir(mods): return {}
    recorded = (rec or {}).get('files') or {}; audio = set((rec or {}).get('audio_reencoded') or [])
    same_build = bool(rec) and rec.get('build_id') == build_id(man)

    def take(f):
        rel = f['rel']; src = os.path.join(mods, rel); dst = os.path.join(stage, rel)
        if rel in res or not os.path.isfile(src) or os.path.exists(dst): return None
        if not same_build and f.get('mode') != 'cdrm' and f.get('size') is not None and os.path.getsize(src) != f['size']: return None
        h = md5_file(src); known = recorded.get(rel) == h
        st = reusable_status(f, rec) if same_build and known and h != f['md5'] else installed_as(f, src, h, known and rel in audio)
        if st is None or (st == 'fallback' and all(n in packs for n in (f.get('fallback') or {}).get('needs', []))): return None
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try: os.link(src, dst)                             # never written in place later: a link is enough
        except OSError: shutil.copy2(src, dst)
        if md5_file(dst) != h: os.remove(dst); return None   # disk / antivirus: build it instead
        return dict(rel=rel, err=None, st=st, h=h, reused=True)

    return {r['rel']: r for r in side_by_side(take, todo) if r}


def reuse_languages(g, rec, man, langs):
    """language files of the record that are in mods/ with the recorded md5: {rel: md5}; of another build (id) only the ones
    that are the listed ones by their content (keep_languages takes only the ones of the languages chosen now)"""
    if not rec or not langs: return {}
    kit_rels = {f['rel'] for f in man['files']}; same_build = rec.get('build_id') == build_id(man); listed = language_list()
    out = {}
    for rel, h in (rec.get('files') or {}).items():
        if rel in kit_rels: continue                       # a kit file: reuse_present handles it
        p = os.path.join(g, 'mods', rel)
        if not os.path.isfile(p) or md5_file(p) != h: continue
        if same_build or (rel in listed and language_is(listed[rel], p, h)): out[rel] = h
    return out


# ------------------------------------------------------------------ the player's files, checked before the build
def packs_missing(packs, man, dlc1_only=False):
    """(the DLC packages this install needs and that are not there, what to do about it), or None"""
    names = {'pack10.000': 'Beneath the Ashes', 'pack11.000': "Lara's Shadow"}; exe = man.get('exe') or {}
    from_pack11 = bool(exe) and not exe.get('patch')       # tru.exe made with the catalogue takes a few values from it
    lost = [n for n in names if n not in packs and (n == 'pack10.000' or not dlc1_only)]
    if not lost: return None
    more = ''
    if 'pack11.000' in lost:
        more = '\nThe shared files of this build are made for both DLCs%s.' % (', and the port\'s tru.exe takes a few values from pack11.000, also for DLC 1 alone' if from_pack11 else
                                                                               '; use --dlc1-only to install without it (UNTESTED)')
    return ' and '.join('%s (%s)' % (n, names[n]) for n in lost), more


def named_inputs(f):
    """the entries of the player's archives a file is made from, as far as the recipe names them one by one: [{archive, name, spec, md5}]"""
    rows = [f.get('source'), f.get('pc_also'), f.get('img'), f.get('mulconv'), f.get('xdrm'), (f.get('audio') or {}).get('xbox'), (f.get('fix') or {}).get('update')]
    rows += list((f.get('musconv') or {}).values()) + list(f.get('xraw') or [])
    return [q for q in rows if q and q.get('md5') and q.get('name')]


def contents_md5(archive):
    """md5 of the table of contents of an Archive (names, sizes and places of its entries): tells one version of it from another"""
    return md5(json.dumps(sorted((h, [[r[k] for k in ('size', 'offset', 'spec', 'clen')] for r in rows]) for h, rows in archive.idx.items())).encode())


def other_parts(files, archive, name):
    """how many places of a PC archive the files take sections from, and the entries where one of them is not what the recipe names"""
    want = {}
    for f in files:
        for g in (f.get('pcsec') or []) + ((f.get('fix') or {}).get('places') or []):
            if g['archive'] == name: want.setdefault((g['hash'], g['spec']), {}).update({tuple(p): None for p in g['parts']})

    bad = []
    for (h, spec), parts in want.items():                  # one after the other: FileSpan has one file handle per archive
        if pc_sections(dict(pcsec=[dict(archive=name, hash=h, spec=spec, parts=list(parts))]), {name: archive})[1]: bad.append('%08x' % h)
    return len(want), bad


def input_problems(files, packs, g, known=None):
    """the player's archives against the recipe before anything is built or written: every entry it names is read (md5). known = {archive:
    contents_md5} of the archives the recipe was made with: a PC archive with other contents is also looked through for the
    sections taken from it. One line per archive that is another version or damaged, with what differs; [] = all as they should be"""
    paths = dict(packs, **{n: os.path.join(g, n) for n in ('patch.000', 'bigfile.000')}); rows, bad = {}, []
    for f in files:
        for q in named_inputs(f):
            if q['archive'] in paths: rows[q['archive'], q['name'], q['spec']] = q['md5']
    arcs = {n: Archive(paths[n], 'be' if n in packs else 'le') for n in sorted({k[0] for k in rows} | set(known or {})) if n in paths}

    def wrong(item):
        (archive, name, spec), want = item
        try: b = arcs[archive].read(name, spec)
        except (OSError, zlib.error): b = None
        return None if b is not None and md5(b) == want else (archive, name.replace('\\', '/').rsplit('/', 1)[-1])
    found = {}
    for q in side_by_side(wrong, list(rows.items())):
        if q: found.setdefault(q[0], []).append(q[1])
    for n, archive in arcs.items():
        count, other = sum(k[0] == n for k in rows), sorted(set(found.get(n, ())))
        if not other and n not in packs and (known or {}).get(n, '') and contents_md5(archive) != known[n]:
            print('%s has other contents than the one this port was made with: looking at every part ...' % n, flush=True)
            count, other = other_parts(files, archive, n)
            if not other: print('  every part the DLC needs is the same: fine')
        if other: bad.append('%s (%s) is another version than the one this port knows, or damaged: %d of the %d entries the DLC is made from differ (%s%s).' % (
            n, paths[n], len(other), count, ', '.join(other[:3]), ', ...' if len(other) > 3 else ''))
    return bad


# ------------------------------------------------------------------ install
def find_file(root, name):
    for dp, dn, fn in os.walk(root, followlinks=True):
        for f in fn:
            if f.lower() == name.lower(): return os.path.join(dp, f)
    return None


def load_record(g):
    p = os.path.join(g, RECORD)
    return json.load(open(p)) if os.path.isfile(p) else None


def clean_argv(argv):
    """Windows: a quoted folder ending in a backslash ("<game folder>\\") makes the C runtime read \\" as a quote
    character, so the value ends with " or swallows the options after it. A Windows path never holds a quote: a
    trailing one is dropped, any other one stops with a clear message (nothing is written)."""
    if os.name != 'nt': return argv
    out = []
    for v in argv:
        if v.endswith('"') and v.count('"') == 1: v = v[:-1]
        if '"' in v:
            sys.exit('This value holds a quote: %r\nA folder written as "...\\" (a backslash before the closing quote) runs into '
                     'the options after it. Write the folder without the last backslash: --game "<game folder>" instead of '
                     '--game "<game folder>\\". Nothing has been changed.' % v)
        out.append(v)
    return out


def running_games(g):
    """tru.exe processes started from the game folder g (process list of tru_setup.py; [] if it is not next to this file)"""
    try:
        if HERE not in sys.path: sys.path.insert(0, HERE)
        import tru_setup
    except ImportError as e:
        print('NOTE: cannot check for a running game (%s): close the game before installing / restoring.' % e)
        return []
    return [p for p in tru_setup.list_processes(game=g) if p.under_game]


def stop_if_running(g, stage=None):
    """exit before anything is written while the game runs from g (its tru.exe cannot be replaced while it runs)"""
    procs = running_games(g)
    if not procs: return
    print('\nPROBLEMS (nothing has been changed in the game folder):')
    for p in procs: print('  the game is running from this folder: PID %d, %s' % (p.pid, p.path))
    print('  Close the game, then start again.')
    if stage and os.path.isdir(stage): shutil.rmtree(stage)
    sys.exit(1)


def restore_problems(g, rec):
    """what --restore could not put back: the backups the record names but the folder no longer has"""
    bad = []
    if rec.get('exe_backup') and not os.path.isfile(os.path.join(g, rec['exe_backup'])):
        bad.append('tru.exe: the backup %s named in %s is missing, so the previous tru.exe cannot be put back. Steam: '
                   '"Verify integrity of game files"; GOG: "Verify / Repair". Then run --restore --keep-exe to undo the rest '
                   '(tru.exe stays as it is).' % (rec['exe_backup'], RECORD))
    if rec.get('mods_backup') and not os.path.isdir(os.path.join(g, rec['mods_backup'])):
        bad.append('mods/: the backup folder %s named in %s is missing; --restore --keep-exe moves the installed mods/ '
                   'aside anyway.' % (rec['mods_backup'], RECORD))
    return bad


def verify(g, rec, later=False):
    """the files (and registry values of the extras) the record names; later: a build for another device (--registry-later)"""
    bad = []
    for rel, h in rec['files'].items():
        p = os.path.join(g, 'mods', rel)
        if not os.path.isfile(p): bad.append('missing: mods/' + rel)
        elif md5_file(p) != h: bad.append('changed: mods/' + rel)
    for rel, h in rec.get('extra', {}).items():
        p = os.path.join(g, rel)
        if not os.path.isfile(p) or md5_file(p) != h: bad.append('missing/changed: ' + rel)
    if rec.get('extras'): bad += extras_module().verify(g, rec, later=later)
    return bad


def extras_module():
    sys.path.insert(0, HERE)
    import tru_extras
    return tru_extras


def restore(g, keep_exe=False):
    rec = load_record(g)
    if not rec: sys.exit('No %s in %s: nothing to restore (or it was not installed with this installer).' % (RECORD, g))
    stop_if_running(g)
    bad = restore_problems(g, rec)
    if bad and not keep_exe:
        print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]; sys.exit(1)
    ts = time.strftime('%Y%m%d_%H%M%S')
    if rec.get('extras'):
        for ln in extras_module().remove(g, rec, sorted(rec['extras']), ts): print(ln)
        if rec['extras'] and not keep_exe:                 # an extra whose registry values cannot be put back stays whole
            json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
            print('Restore stopped: %s still installed, mods/ and tru.exe are as before. --restore --keep-exe undoes the rest anyway.' % (
                ', '.join(sorted(rec['extras'])))); sys.exit(1)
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
    if bad:
        print('Restore done EXCEPT:'); [print('  ' + b.split(':')[0] + ': NOT put back (backup missing)') for b in bad]
        print('Nothing was deleted: the removed files carry the suffix _%s.' % ts); sys.exit(2)
    print('Restore done. Nothing was deleted: the removed files carry the suffix _%s.' % ts)


def credits_module():
    sys.path.insert(0, HERE)
    import credits_convert
    return credits_convert


def credits_numbers(a): return ('1',) if a.dlc1_only else ('1', '2')


def credits_plan(a, g):
    """credits_convert.plan(); a .wmv that is still in an Xbox package counts, too: unpack_xbox takes it out before the movie is made"""
    C, rows = credits_module(), []
    for n, what, src in C.plan(g, a.dlc, credits_numbers(a), a.redo_credits):
        wanting = what in (C.STAND_IN, C.MISSING) or (what == C.KEEP and not src and C.is_stand_in(g, n))
        rows.append((n, C.MAKE if wanting and a.dlc and optional_there(a, 'credits_DLC%s.wmv' % n) else what, src))
    return rows


def credits_to_do(a, g):
    """an end credits movie can be made now (or, without its .wmv, stood in for) that is not there, or they lie in a second folder"""
    if a.no_credits: return False
    C = credits_module()
    return bool(C.second_folders(g)) or any(what in (C.MAKE, C.STAND_IN) for _, what, _ in credits_plan(a, g))


def credits_lines(a, g):
    """what an install would do for the end credits, in words"""
    if a.no_credits: return ['End credits: not made (--no-credits)']
    C = credits_module()
    text = {C.MAKE: 'made from your credits_DLC%s.wmv', C.KEEP: 'credits_DLC%s.bik is there already',
            C.STAND_IN: 'credits_DLC%s.wmv not found: the credits of the main game will play instead',
            C.MISSING: 'credits_DLC%s.wmv not found: the game will stay on a black screen after the final cutscene'}
    return ['End credits: a second folder %s is there, its credits movies move into %s' % (o, C.folder(g)) for o in C.second_folders(g)] + [
            'End credits of DLC %s: %s' % (n, text[what] % n) for n, what, _ in credits_plan(a, g)]


def run_credits(a, g, old, ffmpeg):
    """end credits (credits_convert.py). Returns the movies the installer made, those of the earlier record old that are
    still there included: --restore takes them out. Trouble here never stops an install"""
    C = credits_module(); two = []
    if not a.no_credits:
        try: two = C.join_folders(g)
        except OSError as e: two = ['the second movies folder stays: %s' % e]
        for b in two: print('NOTE: ' + b)
    own = {'%s/%s' % (C.folder(g), os.path.basename(rel)) for rel in (old or {}).get('credits', [])}      # by name: join_folders may have moved them
    made = {rel for rel in own if os.path.isfile(os.path.join(g, rel))}
    if a.no_credits: return sorted(made)
    ff = ffmpeg or a.ffmpeg or os.environ.get('TRU_FFMPEG') or shutil.which('ffmpeg')
    try:
        if not ff and any(what == C.MAKE for _, what, _ in C.plan(g, a.dlc, credits_numbers(a), a.redo_credits)):
            print('End credits: ffmpeg not found. %s' % vendor_way('ffmpeg')); return sorted(made)
        written, bad = C.make(g, a.dlc, ff, credits_numbers(a), a.redo_credits, a.jobs)
        made |= {'%s/credits_DLC%s.bik' % (C.folder(g), n) for n in written}
        for b in bad: print('NOTE: ' + b)
    except (OSError, ValueError, ImportError) as e: print('End credits not made: %s. The DLC is installed; start the installer again to try once more.' % e)
    return sorted(made)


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
        ids = {e['id'] for e in X.offered(ex, a.extras_manifests)}
        ex = [e if e['id'] in ids else dict(e, default='off') for e in ex]
        chosen = X.choose(ex, a.extra, a.no_extra, a.allow_cheats, defaults)
        ready, notes, bad = X.prepare(chosen, set(a.extra), exe_bytes, a.extras_dir, download=not a.offline, dlc=a.dlc, game=a.game,
                                      later=a.registry_later)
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
    ex = X.offered(ex, a.extras_manifests, set((rec or {}).get('extras', {})) | set(a.extra))
    if not ex: print('This release has no extras.')
    for ln in X.format_rows(X.rows(ex, rec, exe, a.extras_dir), a.allow_cheats): print(ln)


def extras_only(a, g):
    """--extras-only: add (--extra) or remove (--no-extra) extras on an installed, intact build"""
    rec = load_record(g)
    if not rec: sys.exit('No install record (%s) in %s: install the DLC first' % (RECORD, g))
    if not a.extra and not a.no_extra: sys.exit('--extras-only needs --extra <id> and/or --no-extra <id>')
    if not a.check: stop_if_running(g)
    a.no_extra, drop = [], a.no_extra
    exe = open(os.path.join(g, 'tru.exe'), 'rb').read()
    X, ready, notes, bad = plan_extras(a, exe, defaults=False) if a.extra else (extras_module(), [], [], [])
    for n in notes: print('note:', n)
    bad += [b for b in verify(g, rec) if '(extra ' not in b]
    if not bad and a.check: bad += X.check_data(ready, g)
    if bad:
        print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]; sys.exit(1)
    if ready: add_modloader(a, g)                          # a plugin loads only through ModLoader's binkw32.dll
    if a.check: print('Extras OK: %s' % (', '.join(r['extra']['id'] for r in ready) or 'nothing to install')); return
    ts = time.strftime('%Y%m%d_%H%M%S')
    for ln in X.remove(g, rec, [i for i in drop if i in rec.get('extras', {})], ts): print(ln)
    stayed = [i for i in drop if i in rec.get('extras', {})]   # its registry values could not be put back
    failed = False
    try:
        for ln in X.install(g, rec, ready, ts): print(ln)
    except OSError as e: failed = True; print('EXTRAS FAILED: %s' % e)
    json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    bad2 = verify(g, rec)
    print('Final check of the installed files:', 'OK' if not bad2 else '%d problems: %s' % (len(bad2), bad2[:5]))
    sys.exit(1 if bad2 or stayed or failed else 0)


def parser():
    """the command line"""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--wizard', action='store_true', help='guided mode (tru_wizard.py): finds the game, asks for the folders, checks, installs')
    ap.add_argument('--game', help='PC game folder (contains tru.exe, bigfile.000, patch.000)')
    ap.add_argument('--dlc', help='folder with the Xbox 360 DLC files (searched recursively for pack10.000, pack11.000, credits_DLC*.wmv; '
                    'with a build plan also TitleUpdate.000; optional: pack1.000, pack2.000, with a kit TitleUpdate.000)')
    ap.add_argument('--xbox-tu', help='the Xbox title update TitleUpdate.000 (or its folder) if it is not under --dlc. A build plan makes files '
                    'from it and stops without it; with a kit it is optional: the exact DLC 1 rumble entry, without it the port\'s own entry is used')
    ap.add_argument('--kit', help='kit: folder with manifest.json and patches/; without it the build plan of this repository is used '
                    '(docs/data/install_plan), or the folder kit next to this file when there is no plan')
    ap.add_argument('--check', action='store_true', help='build every file once and compare it, write nothing (as long as an install)')
    ap.add_argument('--check-inputs', action='store_true', help='only what is checked before the build: the Xbox files, the game archives, the way to '
                    'tru.exe, the tools, the extras; takes seconds, writes nothing')
    ap.add_argument('--no-exe', action='store_true', help='do not patch tru.exe')
    ap.add_argument('--exe-source', help='Steamless output of your tru.exe (default: <game>/tru.exe.unpacked.exe or an already unpacked tru.exe)')
    ap.add_argument('--dlc1-only', action='store_true', help='UNTESTED: skip the Lara\'s Shadow files; without pack11.000 '
                    'only with --no-exe or a kit with an exe patch (the port\'s tru.exe takes a few values from it)')
    ap.add_argument('--no-credits', action='store_true', help='do not make the end credits (movies/credits_DLC1.bik, credits_DLC2.bik)')
    ap.add_argument('--credits', action='store_true', help=argparse.SUPPRESS)   # what every install does
    ap.add_argument('--redo-credits', action='store_true', help='make the end credits again, also when they are there'); ap.add_argument('--ffmpeg')
    ap.add_argument('--jobs', '-j', type=int, default=0, help='parallel worker processes (default: one per physical core; 1 = sequential). '
                    'The installer starts no more big files at a time than fit into the free RAM; the CPUs the processes leave free '
                    'encode the audio as threads')
    ap.add_argument('--reference-zlib', action='store_true', help='compress the DRMs with zlib level 9 as the reference build (slower; '
                    'the same content either way)')
    ap.add_argument('--split-share', type=float, default=1.0, help='without the native library: split a long .mul over all workers when its cost exceeds this factor x (total cost / workers); lower = more files split (same bytes)')
    ap.add_argument('--reinstall', action='store_true', help='install again even if the same build is installed and intact')
    ap.add_argument('--rebuild-all', action='store_true', help='build every file, also the ones already in mods/ with the right md5 '
                    '(default: those are taken over - the kit md5, or the same content packed / its audio encoded here)')
    ap.add_argument('--no-exe-migrate', action='store_true', help='do not migrate a chain-stage tru.exe to the kit exe '
                    '(tools/exe_migrate.py); only the original exe is used')
    ap.add_argument('--clang', help='folder with clang for the exe migration steps that assemble code (default: CLANG_DIR, PATH)')
    ap.add_argument('--languages', default='EN,FR,DE,IT,ES', help='speech languages of the DLC cutscenes / voice lines to build '
                    '(when the kit lists them; default all five; the game falls back to English for the others)')
    ap.add_argument('--no-languages', action='store_true', help='build no language files (every language then hears English)')
    ap.add_argument('--verify', action='store_true', help='re-check the installed files against the install record')
    ap.add_argument('--restore', action='store_true', help='undo the last install (old mods/, tru.exe; credits renamed; extras taken out)')
    ap.add_argument('--keep-exe', action='store_true', help='with --restore: undo the rest even though a backup the record names is '
                    'missing (tru.exe then stays as it is; exit code 2)')
    ap.add_argument('--list-extras', action='store_true', help='list the extras (with --game: gate against its tru.exe, installed ones)')
    ap.add_argument('--extra', action='append', default=[], metavar='ID', help='install this extra too (repeatable)')
    ap.add_argument('--no-extra', action='append', default=[], metavar='ID', help='do not install this extra, also a default one (repeatable); with --extras-only: remove it')
    ap.add_argument('--no-extras', action='store_true', help='no extras at all, not even the default ones')
    ap.add_argument('--extras-only', action='store_true', help='only add / remove extras on an installed build (needs --extra / --no-extra)')
    ap.add_argument('--extras-dir', help='folder with extras files: release files (checked against their SHA-256) or local builds')
    ap.add_argument('--allow-cheats', action='store_true', help='allow extras of the cheat category')
    ap.add_argument('--modloader', nargs='?', const='', metavar='FILE', help='put ModLoader into the game folder when it is missing '
                    '(its release file: FILE, else downloaded from GitHub and checked against its SHA-256); the game\'s own binkw32.dll is kept')
    ap.add_argument('--fetch-tools', action='store_true', help='download a missing ffmpeg (Windows, Linux x86_64), the native library of a release and Steamless (Windows, '
                    'for the Steam tru.exe) as fixed releases, checked by SHA-256, into the installer\'s own folder build/tools '
                    '(also with --check: the inputs are checked with them); without it they are only named')
    ap.add_argument('--native-library', choices=('get', 'skip'), help='the native library of a release when none works here: get = download '
                    'only this one, skip = not with --fetch-tools either')
    ap.add_argument('--offline', action='store_true', help='never download, also not with --fetch-tools (extras only from --extras-dir or '
                    'the cache)')
    ap.add_argument('--registry-later', action='store_true', help='this build goes to another device (tru_setup.py build-copy sets it): '
                    'the registry values of the extras are only noted in the record, the import on the device sets them')
    ap.add_argument('--extras-manifests', help=argparse.SUPPRESS)          # tests: another folder of extra.json manifests
    ap.add_argument('--timing', metavar='FILE', help='write the seconds per file and phase as JSON lines to FILE (the summary '
                    'is in the log of every run)')
    return ap


def main():
    sys.argv[1:] = clean_argv(sys.argv[1:])
    if '--wizard' in sys.argv[1:]:
        sys.path.insert(0, HERE)
        import tru_wizard
        return tru_wizard.main([x for x in sys.argv[1:] if x != '--wizard'])
    ap = parser(); a = ap.parse_args()
    if a.check_inputs: a.check = True                      # writes nothing, like --check
    wall = Clock()                                         # wall clock per install phase (timing lines at the end)
    g = a.game
    if a.list_extras: return list_extras(a)
    if not g: ap.error('--game is required (or --wizard / --list-extras)')
    if a.restore: return restore(g, a.keep_exe)
    if a.extras_only and a.no_extras:
        sys.exit('--extras-only and --no-extras do not go together. To take an extra out: --extras-only --no-extra <id> (once per '
                 'extra, --list-extras --game shows them). Nothing was changed.')
    if a.extras_only: return extras_only(a, g)
    if a.verify:
        rec = load_record(g)
        if not rec: sys.exit('No install record (%s) in %s' % (RECORD, g))
        bad = verify(g, rec)
        n = len(rec['files']) + len(rec.get('extra', {})) + sum(len(x['files']) for x in rec.get('extras', {}).values())
        print('Installed build %s: %d files checked%s, %s' % (build_text(rec), n, ' (extras: %s)' % ', '.join(sorted(rec['extras'])) if rec.get('extras') else '',
                                                          'all OK' if not bad else '%d problems' % len(bad)))
        for b in bad[:50]: print('  ' + b)
        sys.exit(1 if bad else 0)
    if not a.dlc: sys.exit('--dlc is required to install')
    keep_awake()
    a.kit = recipe_folder(a.kit); plan = recipe_head(a.kit).endswith(PLAN_HEAD); man = read_manifest(a.kit)
    if not plan and man.get('format') not in FORMATS_READ:
        sys.exit('This installer reads kits of format %s (this kit: %s). Use the install_dlc.py that came with the kit.' % (
            '/'.join(map(str, FORMATS_READ)), man.get('format')))
    if not plan and not have_module('bsdiff4'):
        sys.exit('Missing module bsdiff4 (it applies the patches of a kit); the game folder was not changed. ' + vendor_way('numpy'))
    unknown = {k for f in man['files'] for k in f['aux']} - KNOWN_AUX
    if unknown: sys.exit('This kit needs a newer install_dlc.py (unknown patch sources: %s). Use the install_dlc.py that came with the kit.' % (
        ', '.join(sorted(unknown))))
    ffmpeg = None
    langs = speech_languages(a, man)
    if langs - {'EN', 'FR', 'DE', 'IT', 'ES'}: sys.exit('--languages: only EN, FR, DE, IT, ES have speech in the Xbox DLC')
    if (langs or any(k in f['aux'] for f in man['files'] for k in ('audio', 'tex', 'img'))) and not have_module('numpy'):
        # before audio_fill.py is imported (it needs numpy): one clear stop instead of "repository tools missing"
        sys.exit('Missing module numpy: the audio and texture encoders need it; the game '
                 'folder was not changed. ' + vendor_way('numpy'))
    if a.native_library == 'get' or a.fetch_tools and a.native_library != 'skip': fetch_native(a)
                        # before audio_fill.py: it looks for the library when it is imported
    if langs or any('audio' in f['aux'] for f in man['files']):   # the DLC audio is built on this PC (issue #106 step 2)
        try: AF = audio_tools()
        except (RuntimeError, ImportError) as e: sys.exit('The audio step needs the repository tools: %s' % e)
        if a.ffmpeg: AF.set_ffmpeg(a.ffmpeg)
        okf, why = AF.ffmpeg_ok()
        if not okf and not a.ffmpeg and tools_module():        # winget's folder, the installer's own, or fetched (--fetch-tools)
            a.ffmpeg = tools_module().ffmpeg(a.fetch_tools, a.offline, lambda ln: print(ln, flush=True))
            if a.ffmpeg: AF.set_ffmpeg(a.ffmpeg); okf, why = AF.ffmpeg_ok()
        if not okf: sys.exit('The DLC audio is converted on your PC and needs ffmpeg with the XMA decoder (not part of the release): '
                             '%s; the game folder was not changed. %s' % (why, vendor_way('ffmpeg')))
        ffmpeg = why; print('ffmpeg for the audio:', ffmpeg)
    if any(k in f['aux'] for f in man['files'] for k in ('tex', 'img')):
        try:
            import numpy  # noqa: F401  (tex_convert.py, image_convert.py)
        except ImportError as e:
            sys.exit('Module numpy does not load (%s); the game folder was not changed. %s' % (e, vendor_way('numpy')))
    this = build_text(dict(build=man['build'], build_id=build_id(man))); print('Reference build:', this)
    rec = load_record(g)
    more = more_to_install(a, man, rec, g) if rec else ''
    same = not a.reinstall and same_install(a, man, rec, langs, g)
    if same and a.check_inputs:                            # what the install says too, before it is started
        print(same_text(a, g, this)); return 0
    if same and not a.check:
        note_id(g, rec, man); add_modloader(a, g)
        if credits_to_do(a, g):
            print('Build %s is already installed, every file intact: only the end credits are made.' % this)
            unpack_xbox(a, CREDITS_WMV)
            stop_if_running(g); rec['credits'] = run_credits(a, g, rec, ffmpeg); json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
            return 0
        print('Build %s is already installed, same version, every file intact: nothing to do (exit 0).\n'
              '  --reinstall installs it again, --extras-only --extra / --no-extra changes the extras, --verify checks.' % this)
        for ln in leftovers(g): print(ln)
        return 0
    if rec and not a.check: print('Installed now: build %s%s%s' % (
        build_text(rec), '' if rec.get('build_id') else ' (written by an older installer)', '; %s' % more if more else ''))
    for f in ('tru.exe', 'bigfile.000', 'patch.000'):
        if not os.path.isfile(os.path.join(g, f)): sys.exit('Not a TRU game folder (missing %s): %s' % (f, g))
    if not a.check: stop_if_running(g)                     # before the long work, and again right before writing
    packs = {}
    chosen = [f for f in man['files'] if not (a.dlc1_only and f['dlc'] == 'dlc2')]
    updated = made_from_update(chosen) if plan else []
    unpack_xbox(a, ('pack10.000', 'pack11.000') + OPTIONAL_ARCHIVES + (() if a.no_credits else CREDITS_WMV),
                ('pack10.000', 'pack11.000') + ((TITLE_UPDATE,) if updated else ()))
    for p in ('pack10.000', 'pack11.000'):
        q = find_file(a.dlc, p)
        if q: packs[p] = q; print('found', p, '->', q)
    why = packs_missing(packs, man, a.dlc1_only)
    if why: sys.exit('%s not found under %s.%s' % (why[0], a.dlc, why[1]))
    for p in OPTIONAL_ARCHIVES:                            # optional: exact Xbox bytes of two small parts (fallback())
        q = optional_input(a, p)
        if q: packs[p] = q; print('found', p, '->', q, *([] if p == TITLE_UPDATE and updated else ['(optional)']))
    if updated and TITLE_UPDATE not in packs: sys.exit(update_missing(a, updated))
    opt = sorted({n for f in man['files'] for n in (f.get('fallback') or {}).get('needs', [])} - set(packs))
    if opt: print('Not found (optional): %s. The port\'s own version is used for the parts that need them.' % ', '.join(opt))
    ts = time.strftime('%Y%m%d_%H%M%S'); stage = os.path.join(g, 'mods.new_' + ts)
    ok = skip = 0; bad = []; equiv = []; res = {}
    if not a.check:                                        # an install that was stopped: go on with its finished files
        old_stage, res = resume_stage(g, man)
        if old_stage:
            stage = old_stage; print('Going on with %s: %d files from the stopped install are reused (md5 checked)' % (
                os.path.basename(stage), len(res)))
        for ln in leftovers(g, stage): print(ln)
    bad += input_problems(chosen, packs, g, man.get('archives'))
    for f in man.get('pc_original') or []:                 # used as the player has it: checked, never written to mods/
        a0 = Archive(os.path.join(g, f['archive']), 'le')
        b = a0.read(f['name'], f['spec'])
        if b is None or md5(b) != f['md5']:
            bad.append('%s: the game\'s own %s in %s is %s (different game version?)' % (
                f['rel'], f['name'], f['archive'], 'missing' if b is None else 'different (MD5 %s)' % md5(b)))
    if man.get('pc_original'): print('%d file(s) come from your PC game unchanged: %s' % (
        len(man['pc_original']), ', '.join(f['rel'] for f in man['pc_original'])))
    exe_out = exe_new = exe_migration = exe_made = None   # the exe way before the build: no way = stop in seconds
    x = man.get('exe')
    if x and not a.no_exe:
        pack11 = packs.get('pack11.000')
        way = exe_way(g, x, rec, a.exe_source, a.no_exe_migrate, a.clang, pack11=pack11)
        if way['problem'] and not a.exe_source: way = unlocked_way(a, g, x, rec, pack11) or way
        if way['problem']: bad.append(way['problem'])
        elif way['kind'] == 'migrate':
            exe_migration = way['info']
            if a.check: exe_new = way['mig']; ok += 1
            else: exe_out = way['mig']
        elif way['kind'] in ('source', 'gog'):             # also in --check: the extras gate needs the exe this install leaves
            t0 = time.time()
            tb, why = make_kit_exe(way, x, a.kit, pack11)
            exe_made = dict(file=way['file'], how=way['how'], profile=way['profile'])
            if why: bad.append(why)
            elif a.check: exe_new = tb; ok += 1
            else: exe_out = tb
            if not why: print('tru.exe: ready in %.2f s, MD5 %s as expected%s' % (
                time.time() - t0, x['md5'], '' if a.check else ' (goes into the game folder at the end of the install)'))
    bad += missing_packs([f for f in man['files'] if not (a.dlc1_only and f['dlc'] == 'dlc2')], packs, a.dlc)
    todo = [f for f in man['files'] if not (a.dlc1_only and f['dlc'] == 'dlc2')]
    lang_files, lbad = language_files(packs, langs, a.dlc1_only) if langs else ([], [])   # built next to the plain files
    bad += lbad
    if bad:                                                # known before the build: nothing is built
        print('\nPROBLEMS before the build (nothing was built, nothing has been changed in the game folder):')
        for b in bad: print('  ' + b)
        sys.exit(1)
    add_modloader(a, g)                                    # after every check, before the long work: a failed download stops here
    skip = len(man['files']) - len(todo)
    if a.check_inputs:                                     # the build itself only goes live when every file of it is right
        X, xready, xnotes, bad = plan_extras(a, exe_new or open(os.path.join(g, 'tru.exe'), 'rb').read())
        for n in xnotes: print('note:', n)
        if X and not bad: bad = X.check_data(xready, g)
        if bad: print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]; sys.exit(1)
        for ln in credits_lines(a, g): print(ln)
        print('\nInputs OK, nothing was built or changed (%d files to build%s).' % (
            len(todo) + len(lang_files), '; extras ready: %s' % ', '.join(r['extra']['id'] for r in xready) if xready else '')); return
    if a.check: lang_files = []                            # their records are there: nothing more to check
    present = {} if a.check or a.rebuild_all else reuse_present(g, man, rec, stage, todo, packs, res)
    if present:
        res.update(present)
        kinds = {}
        for r in present.values(): kinds[r['st']] = kinds.get(r['st'], 0) + 1
        print('%d of %d files already there (mods/, md5 checked: %s): not built again (--rebuild-all builds every file)' % (
            len(present), len(todo), ', '.join('%d %s' % (n, k) for k, n in sorted(kinds.items()))), flush=True)
    kept = {}
    if lang_files and not a.rebuild_all:
        kept = keep_languages(g, stage, [f for f in lang_files if f['rel'] not in res], reuse_languages(g, rec, man, langs))
        if kept: print('%d language files already there (same build, md5 checked): not built again' % len(kept), flush=True)
    wanted = {f['rel'] for f in todo + lang_files}
    order = [f for f in todo + lang_files if f['rel'] not in res and f['rel'] not in kept]
    for rel in [f['rel'] for f in order] + [r for r in res if r not in wanted]:
        # left in the stage by a stopped run: not finished, or not part of this run. Removed, not written over: it may be a
        # hard link to the file in mods/
        q = os.path.join(stage, rel)
        if os.path.isfile(q): os.remove(q)
    order.sort(key=lambda f: -_cost(f))                    # longest first
    jobs, why = auto_jobs(len(order), a.jobs)
    ram = avail_ram_mb()                                   # what the queue may use: a worker keeps ~200 MB between two files
    budget = max(int(0.8 * ram) - jobs * 200, 1) << 20 if ram else None
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')     # numpy in the workers: no linear algebra, so no buffers for it
    threads = max(1, (os.cpu_count() or 1) // jobs)   # CPUs the processes leave free: threads (no extra RAM)
    nlang = sum('lang' in f for f in order); total = len(todo) + len(lang_files)
    print('Processing %d files%s with %d worker process%s (%s)%s%s%s' % (
        len(order), ' (%d of them language files: %s)' % (nlang, ','.join(sorted(langs))) if nlang else '', jobs,
        '' if jobs == 1 else 'es', why, ', %d threads each' % threads if threads > 1 else '',
        '; %d of %d already done' % (total - len(order), total) if len(order) < total else '',
        '' if native() else ' (no native library: many times slower, see scripts/tru_native.py)'), flush=True)
    cache = None if a.check else stage + '.cache'
    if cache:
        if os.path.isdir(cache): shutil.rmtree(cache)      # of a stopped run
        try: run_cache()
        except RuntimeError as e: sys.exit(str(e))
    initargs = (packs, g, a.kit, stage, a.check, ffmpeg, threads, cache, a.reference_zlib)
    wall.mark('prepare')
    prog = Progress(order, jobs)
    journal = None if a.check else open_journal(stage, man)
    for r in present.values():                              # a stopped run goes on with them too
        journal.write(json.dumps(dict(rel=r['rel'], h=r['h'], st=r.get('st'))) + '\n')
    if present: journal.flush()
    def note(r, f):
        res[r['rel']] = r; prog.done(f)
        if journal and not r['err'] and r.get('h'):
            row = dict(rel=r['rel'], h=r['h'], st=r.get('st'))
            if 'rep' in r: row['rep'] = r['rep']           # a language file: the gate at the end needs it
            journal.write(json.dumps(row) + '\n'); journal.flush()
    if jobs == 1:
        _init_worker(*initargs)
        queue = Queue(order, 1, None); f = queue.next()
        while f is not None:
            prog.start(f); note(_process_safe(f), f); queue.done(f); f = queue.next()
    else:
        from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
        first = [] if native() else split_first(order, jobs, a.split_share)   # native: the longest takes seconds
        with ProcessPoolExecutor(max_workers=jobs, initializer=_init_worker, initargs=initargs) as ex:
            if first:                                      # the critical path: spread these over all workers first
                print('  %d long audio file(s) split over %d processes' % (len(first), jobs), flush=True)
                _init_worker(*initargs); _W['pool'] = ex
                for f in first: prog.start(f); note(_process_safe(f), f)
                _W.pop('pool')
            queue = Queue([f for f in order if f not in first], jobs, budget); futs = {}
            while True:
                f = queue.next()
                while f is not None:
                    futs[ex.submit(_process_safe, f)] = f; prog.start(f); f = queue.next()
                if not futs: break
                for fu in wait(futs, timeout=15, return_when=FIRST_COMPLETED)[0]:
                    f = futs.pop(fu); queue.done(f); note(fu.result(), f)
                prog.tick()
    if journal: journal.close()
    wall.mark('files')
    for ln in skip_lines(order, res): print(ln)
    write_timing(a.timing, order, res, jobs)
    written = {}; reenc = []; fell = []; left_out = []
    for f in todo:                                         # manifest order, so messages and the record are deterministic
        r = res[f['rel']]
        if r['err']: bad.append(r['err']); continue
        if r.get('st') == 'optional': left_out.append('%s (needs %s)' % (f['rel'], r['needs'])); continue
        ok += 1
        if not a.check:
            written[f['rel']] = r['h']
            if r['st'] == 'equivalent': equiv.append(f['rel'])
            if r['st'] == 'audio': reenc.append(f['rel'])
            if r['st'] == 'fallback': fell.append(f['rel'])
    lang_written = {}
    if lang_files:                                         # the language files (#142)
        built = [f for f in lang_files if f['rel'] not in kept]
        bad += [res[f['rel']]['err'] for f in built if res[f['rel']]['err']]
        reps = {f['rel']: res[f['rel']]['rep'] for f in built if not res[f['rel']]['err']}
        if not bad and built: bad += gate_languages([f['lang'] for f in built], reps, stage)
        lang_written = {r: q['md5'] for r, q in reps.items()}; lang_written.update(kept); written.update(lang_written)
    if cache and os.path.isdir(cache):
        run_cache().open_dir(None); shutil.rmtree(cache)   # (--jobs 1: this process has its files open)
    exe_after = exe_out or exe_new or open(os.path.join(g, 'tru.exe'), 'rb').read()
    wall.mark('exe')
    X, xready, xnotes, xbad = plan_extras(a, exe_after)
    for n in xnotes: print('note:', n)
    bad += xbad
    if X and a.check and not bad: bad += X.check_data(xready, g)
    if bad:
        print('\nPROBLEMS (nothing has been changed in the game folder):'); [print('  ' + b) for b in bad]
        if os.path.isdir(stage): shutil.rmtree(stage)
        sys.exit(1)
    if a.check:
        for ln in credits_lines(a, g): print(ln)
        print('\nAll inputs OK (%d files verified, %d DLC2 files skipped%s). %s' % (
            ok, skip, '; extras ready: %s' % ', '.join(r['extra']['id'] for r in xready) if xready else '',
            same_text(a, g, this) if same else 'Run again without --check to install.')); return
    stop_if_running(g, stage)
    old = rec
    rec = dict(build=man['build'], build_id=build_id(man), kit_format=man['format'], time=ts, files=written, extra={}, mods_backup=None, exe_backup=None, credits=[],
               equivalent=equiv, audio_reencoded=reenc, fallback=fell, dlc1_only=a.dlc1_only, languages=sorted(langs) if lang_written else [],
               left_out=left_out)
    if left_out: print('Left out (an optional costume pack is not in your Xbox files): %s' % ', '.join(left_out))
    if present: rec['present'] = sorted(present)            # taken over from the old mods/ (md5 checked), not built again
    if exe_migration and exe_out: rec['exe_migration'] = exe_migration
    if exe_made and exe_out: rec['exe_made'] = exe_made     # from which file, with the catalogue (profile) or the kit's patch
    # over an earlier install of the port its backups stay the way back, so one --restore returns to the state before the
    # FIRST install; the replaced build is kept beside them (mods_replaced_*, tru.exe.replaced_*), never deleted
    old_bk = old.get('exe_backup') if old and old.get('exe_backup') and os.path.isfile(os.path.join(g, old['exe_backup'])) else None
    if old: rec['mods_backup'] = old.get('mods_backup')
    mods = os.path.join(g, 'mods')
    if os.path.isdir(mods):
        keep = 'mods_replaced_' + ts if old else 'mods_backup_' + ts
        if not old: rec['mods_backup'] = keep
        os.rename(mods, os.path.join(g, keep)); print('old mods/ kept as', keep)
    if os.path.isfile(os.path.join(stage, JOURNAL)): os.remove(os.path.join(stage, JOURNAL))   # only for a stopped install
    os.rename(stage, mods)
    if old_bk and not exe_out:
        rec['exe_backup'] = old_bk
        x_old = (old.get('extra') or {}).get('tru.exe')
        if x_old and md5_file(os.path.join(g, 'tru.exe')) == x_old: rec['extra']['tru.exe'] = x_old
    if exe_out:
        bk = old_bk or 'tru.exe.before_trudlcport_' + ts
        shutil.copy2(os.path.join(g, 'tru.exe'), os.path.join(g, 'tru.exe.replaced_' + ts if old_bk else bk)); rec['exe_backup'] = bk
        if not os.path.isfile(os.path.join(g, 'tru.exe.steam_original')) and md5_file(os.path.join(g, 'tru.exe')) == STEAM_EXE_MD5:
            shutil.copy2(os.path.join(g, 'tru.exe'), os.path.join(g, 'tru.exe.steam_original'))
        with open(os.path.join(g, 'tru.exe'), 'wb') as fo: fo.write(exe_out)
        if md5_file(os.path.join(g, 'tru.exe')) != x['md5']: print('WARNING: tru.exe on disk differs after writing (antivirus?)')
        rec['extra']['tru.exe'] = x['md5']
        print('tru.exe patched (previous one kept as %s%s)' % ('tru.exe.replaced_' + ts if old_bk else bk,
              '; --restore puts back %s' % bk if old_bk else ''))
    json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    if old and old.get('extras'):                          # the extras of the previous install are taken out, then this run's go in
        for ln in extras_module().remove(g, old, sorted(old['extras']), ts): print(ln)
        if old['extras']:                                  # stayed whole (its registry values cannot be put back)
            rec['extras'] = dict(old['extras']); json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    if X and xready:
        rec.setdefault('extras', {})
        try:
            for ln in X.install(g, rec, xready, ts, later=a.registry_later): print(ln)
        except OSError as e: print('EXTRAS FAILED: %s (the core install is complete; --restore takes everything out)' % e)
        json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    rec['credits'] = run_credits(a, g, old, ffmpeg)
    json.dump(rec, open(os.path.join(g, RECORD), 'w'), indent=1)
    wall.mark('credits')
    if present: print('\n%d of the installed files were already there (md5 checked) and not built again; %d built.' % (
        len(present), ok - len(present)))
    print('\nInstalled: %d files (%d DLC2 files skipped).%s' % (ok, skip, (' %d DRM are content-identical, only '
          'packed differently (faster): fine.' % len(equiv)) if equiv else '') + ((' %d files have audio encoded on this PC with bytes other than the '
          'reference (ffmpeg rounding; quality checked): fine.' % len(reenc)) if reenc else '') + ((' %d files use the port\'s own '
          'version of a part your Xbox files do not have (%s): see README.' % (len(fell), ', '.join(fell))) if fell else ''))
    wall.mark('install')
    bad2 = verify(g, rec, a.registry_later)
    print('Final check of the installed files:', 'OK' if not bad2 else '%d problems: %s' % (len(bad2), bad2[:5]))
    wall.mark('final_check')
    wall.t['total'] = sum(wall.t.values())
    for ln in timing_lines(order, res, wall.t): print(ln)
    write_timing(a.timing, [], {}, jobs, dict(wall=wall.t))
    for n in ('1', '2'):
        if n == '2' and a.dlc1_only: continue
        if not os.path.isfile(credits_module().movie(g, n)):
            print('NOTE: movies/credits_DLC%s.bik is missing: the game stays on a black screen after the final cutscene. Put credits_DLC%s.wmv '
                  'into the folder with your Xbox files and start the installer again.' % (n, n))
    for need in ('ModLoader.asi', 'binkw32.dll'):
        if not os.path.isfile(os.path.join(g, need)): print('WARNING: %s not found in the game folder: install ModLoader (see README).' % need)
    bk = os.path.join(g, 'binkw32.dll')
    if os.path.isfile(bk) and md5_file(bk) == RAD_BINK_MD5:
        print('WARNING: binkw32.dll is the original RAD Bink DLL, not an ASI loader: ModLoader will not load and the DLC will not '
              'appear. Install ModLoader\'s binkw32.dll proxy (see INSTALL).')
    print('Undo at any time with:  python install_dlc.py --game "%s" --restore' % os.path.normpath(g))   # no "...\" (it eats the quote)


def fetch_native(a):
    """--fetch-tools / --native-library get: the native library of a release when none works here (tru_native.py); never a reason to stop"""
    import types, tru_native
    tru_native.offer(types.SimpleNamespace(yes=True, say=lambda text: print(text, flush=True)), 'get', a.offline)


def add_modloader(a, g):
    """--modloader: ModLoader into the game folder when it is missing (tru_modloader.py; --check only says it)"""
    if a.modloader is None: return
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import tru_modloader
    if not a.check: stop_if_running(g)
    try:
        for ln in tru_modloader.add(g, a.modloader, a.offline, a.check): print(ln, flush=True)
    except (tru_modloader.Problem, OSError) as e: sys.exit('%s. Nothing was built.' % e)


def same_install(a, man, rec, langs, g):
    """True when this run would install what is already there: the same choices (DLC 1 only, languages, no explicit exe /
    extras options), nothing the last install had to leave out (more_to_install), the same build by its content
    (record_is_kit) and every recorded file intact (md5)"""
    if not rec or not same_choices(a, rec, langs) or more_to_install(a, man, rec, g): return False
    return record_is_kit(g, rec, man) and not verify(g, rec, getattr(a, 'registry_later', False))


def same_choices(a, rec, langs):
    """this run asks for what the recorded install has: DLC 1 only, the speech languages (the record of an older installer does
    not name them), no explicit exe / extras options"""
    if bool(rec.get('dlc1_only')) != bool(a.dlc1_only): return False
    if 'languages' in rec and sorted(rec['languages'] or []) != sorted(langs): return False
    if a.extra or a.no_extra or a.exe_source or (a.no_extras and rec.get('extras')): return False
    return not (a.no_exe and 'tru.exe' in (rec.get('extra') or {}))


def speech_languages(a, man):
    """the speech languages this run builds: none with --no-languages or a kit that has none"""
    return set() if a.no_languages or not man.get('lang_variants') else {x.strip().upper() for x in a.languages.split(',') if x.strip()}


NOTHING_TO_DO = 'an install has nothing to do'             # the window looks for it in the output of the check (tru_run_steps.py)


def same_text(a, g, this):
    """for a check that found the result of this install in the game folder: nothing to do, or the small rest an install still does"""
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import tru_modloader
    rest = (['adds ModLoader'] if a.modloader is not None and tru_modloader.needed(g) else []) + (
        ['makes the end credits'] if credits_to_do(a, g) else [])
    return 'Build %s is already installed, same version, every file intact: %s.' % (
        this, 'an install only %s' % ' and '.join(rest) if rest else NOTHING_TO_DO)


def missing_inputs(a, man, rec):
    """the optional Xbox files the recorded install did not have, although a part of the build is made from them"""
    fell = set(rec.get('fallback') or []); have = rec.get('files') or {}; names = []
    for f in man['files']:                                 # parts made without an optional Xbox file, files of a costume pack
        needs = (f.get('fallback') or {}).get('needs', []) if f['rel'] in fell else []
        source = (f.get('source') or {}).get('archive')
        if source in OPTIONAL_ARCHIVES and f['rel'] not in have and not (a.dlc1_only and f.get('dlc') == 'dlc2'): needs = [source]
        names += [n for n in needs if n not in names]
    return names


def more_to_install(a, man, rec, g):
    """what an install of the same build would do now that the recorded one could not: '' = nothing, else in words"""
    found = [n for n in missing_inputs(a, man, rec) if a.dlc and optional_there(a, n)]
    if found: return '%s is there now' % found[0]
    x, exe = man.get('exe'), os.path.join(g, 'tru.exe')
    if x and not a.no_exe and os.path.isfile(exe) and 'tru.exe' not in (rec.get('extra') or {}) and md5_file(exe) != x['md5']:
        return 'tru.exe was left as it is by the last install'
    return ''


def optional_there(a, p):
    """the optional Xbox file p is there, unpacked or in an Xbox package (more_to_install, tru_remote.py: nothing is unpacked yet)"""
    return packages_module().holds(a.dlc, p, a.xbox_tu, content_roots())


def packages_module():
    """scripts/tru_packages.py: Xbox files that are still in their packages"""
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import tru_packages
    return tru_packages


def content_roots():
    """EmuDeck's content folders (the title update may be there), as the setup check looks for them"""
    if os.name == 'nt': return []
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import tru_setup
    return tru_setup.emudeck_paths(mounts=tru_setup.sd_mounts())


def unpack_xbox(a, names, required=()):
    """the Xbox files names, as far as they are only in packages, are taken out into a folder of their own (tru_packages.prepare); then
    a.dlc and a.xbox_tu name the unpacked files. Nothing happens when all of them are there"""
    P = packages_module()
    names = [n for n in names if not (a.dlc1_only and n in P.DLC2_FILES)]
    try: a.dlc, a.xbox_tu = P.prepare(a.dlc, a.xbox_tu, a.game, names, [n for n in required if n in names], content_roots(), lambda ln: print(ln, flush=True))
    except P.Problem as e: sys.exit('%s\nNothing was built, the game folder was not changed.' % e)


def optional_input(a, p):
    """path of the optional Xbox file p (OPTIONAL_ARCHIVES) under --dlc, the TU also from --xbox-tu (file or folder)"""
    d = a.xbox_tu if p == TITLE_UPDATE and a.xbox_tu else a.dlc
    return find_file(d, p) if os.path.isdir(d) else (d if os.path.basename(d).lower() == p.lower() else None)


def vendor_way(tool):
    """how to get a missing tool on this platform (scripts/tru_find.py hint(): the builds ffmpeg.org links, the
    launcher's venv for numpy / bsdiff4); nothing is downloaded"""
    try:
        if HERE not in sys.path: sys.path.insert(0, HERE)
        import tru_find
        return tru_find.hint(tool)
    except (ImportError, AttributeError, KeyError):
        return {'ffmpeg': 'Install ffmpeg (Windows: winget install Gyan.FFmpeg; Linux: the distribution package; see '
                          'https://ffmpeg.org/download.html) or pass --ffmpeg "<path to ffmpeg>".',
                'numpy': 'Start the launcher install.bat / ./install.sh (it sets up a venv with the pinned modules) or run   '
                         'python -m pip install --require-hashes -r scripts/requirements-installer.txt'}.get(tool, '')


def have_module(name):
    """the module can be imported (found; not imported here)"""
    import importlib.util
    return importlib.util.find_spec(name) is not None


def keep_awake():
    """the device stays awake until this run ends (scripts/tru_awake.py: Windows SetThreadExecutionState + a warning
    when the AC standby time is shorter than the estimated build; SteamOS / Linux a systemd inhibitor lock - Steam puts
    the device to sleep after 1 h without input on mains power); given back at the end (and by the OS at any exit)"""
    sys.path.insert(0, HERE)
    try: import tru_awake
    except ImportError: print('keep awake: scripts/tru_awake.py not found, the device may fall asleep during the build'); return
    awake = tru_awake.KeepAwake('building the Tomb Raider Underworld DLC', _estimate_s())
    awake.__enter__()
    import atexit
    atexit.register(awake.__exit__, None, None, None)
    for ln in awake.lines: print(ln)


def _estimate_s():
    """estimated seconds of a whole build on this device (tru_platform.build_estimate, not measured), None if unknown"""
    try:
        import tru_platform
        return tru_platform.build_estimate(tru_platform.hardware())['seconds']
    except (ImportError, OSError, ValueError, KeyError, AttributeError) as e:
        print('keep awake: no build estimate (%s: %s)' % (type(e).__name__, e)); return None


def logged(main):
    """main with a log file per run (scripts/run_log.py); without that file (an older checkout) no log"""
    sys.path.insert(0, HERE)
    try: import run_log
    except ImportError: return main()
    return run_log.logged_main('install_dlc', main)


if __name__ == '__main__':
    sys.exit(logged(main))                                 # the wizard's exit code (STOPPED = 1) reaches the caller
