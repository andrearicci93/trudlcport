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
of the Xbox DRMs ('conv': the repository's mesh_convert.py / terrain_convert.py / convert_generic.py), and files the port takes unchanged
from the base game are not written at all: the game reads your own copy in bigfile.000 ('pc_original').
Every source, every intermediate and every written file is checked against the MD5 in manifest.json. Nothing is deleted:
the old mods/ and tru.exe are kept, and --restore puts them back.

Requirements: Python 3.9+ and   python -m pip install bsdiff4 numpy
Usage:
  python install_dlc.py --game "<game folder>" --dlc "<folder with the Xbox DLC files>" --kit kit --check   verify only
  python install_dlc.py --game ... --dlc ... --kit kit                       install (DLC1 + DLC2)
  python install_dlc.py --game ... --dlc ... --kit kit --credits --rad "<...\\radvideo64.exe>"   + end credits (Windows);
                                                       if this build is already installed and intact, only the credits are built
  python install_dlc.py --game ... --verify                                  re-check the installed files against the record
  python install_dlc.py --game ... --restore                                 undo the last install (mods/, tru.exe, credits, extras)
  python install_dlc.py --wizard                                             guided mode: finds the game, asks, checks, installs
Options: --no-exe (keep tru.exe), --dlc1-only (UNTESTED: skip DLC2 files, pack11.000 not needed).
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
KNOWN_AUX = {'tex', 'pc', 'pcsec', 'img', 'conv'}                 # patch source parts this installer can build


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
        raw = cdrm_decode(d, 'le'); head = secs = None
        for part, i, size, h in g['parts']:
            if part == 's': b = raw[i:i + size]              # a byte range of the entry (decompressed if CDRM), i = offset
            else:
                if head is None: head, secs = drm_parts(raw, 'le')
                b = head if part == 'h' else (secs[i][2 if part == 'r' else 3] if i < len(secs) else None)
            if b is None or len(b) != size or md5(b) != h:
                return None, 'part %s%d of PC archive entry %08x in %s differs (different game version?)' % (part, i, g['hash'], g['archive'])
            out += b
    return bytes(out), None


CONV_TYPES = (2, 12)                                      # 'conv': animation, render mesh / terrain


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


def conversions(entry, arcs, src_bytes=None):
    """Install-time conversions of the player's own Xbox files that join the patch source (issue #106 steps 3 and 4):
    'img': entry['img'] = {archive, name, spec, md5}, that Xbox '!WAR' image converted to the PC layout (image_convert.py);
    'conv': section_aux() of the source DRM (src_bytes). Returns (bytes, None) or (None, error). The kit builder calls the
    very same function."""
    out = bytearray()
    if 'conv' in entry['aux']:
        try: out += section_aux(cdrm_decode(src_bytes, 'be'))
        except RuntimeError as e: return None, str(e)
    if 'img' in entry['aux']:
        q = entry['img']; a = arcs.get(q['archive'])
        b = a.read(q['name'], q['spec']) if a else None
        if b is None or md5(b) != q['md5']:
            return None, 'Xbox image %s in %s %s' % (q['name'], q['archive'], 'missing' if b is None else 'has a different MD5')
        sys.path.insert(0, HERE)
        import image_convert as IC
        out += IC.xbox_to_pc(b)
    return bytes(out), None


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
    if 'img' in entry['aux'] or 'conv' in entry['aux']:
        if conv_bytes is None: raise ValueError('%s: install-time conversions not made' % entry['rel'])
        old += conv_bytes
    if 'pcsec' in entry['aux']:
        if pcsec_bytes is None: raise ValueError('%s: PC sections not read' % entry['rel'])
        old += pcsec_bytes
    return bytes(old)


def finish(entry, new):
    """Patched bytes -> final file bytes. Returns (bytes, status) with status 'exact' or 'equivalent'."""
    if entry['mode'] == 'cdrm':
        if md5(new) != entry['raw_md5']: return None, 'raw MD5 mismatch'
        out = cdrm_encode(new)
        return out, 'exact' if md5(out) == entry['md5'] else 'equivalent'   # 'equivalent' = same content, other zlib build
    return (new, 'exact') if md5(new) == entry['md5'] else (None, 'result MD5 mismatch')


# ------------------------------------------------------------------ per-file work (runs in worker processes)
_W = {}


def _init_worker(pack_paths, game, kit, stage, check):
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
        tb, st = finish(f, _W['bsdiff4'].patch(old, open(os.path.join(kit, f['patch']), 'rb').read()))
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
        ready, notes, bad = X.prepare(chosen, set(a.extra), exe_bytes, a.extras_dir, download=not a.offline, dlc=a.dlc, game=a.game)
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
    ap.add_argument('--dlc', help='folder with the Xbox 360 DLC files (searched recursively for pack10.000, pack11.000, credits_DLC*.wmv)')
    ap.add_argument('--kit', default=os.path.join(HERE, 'kit'), help='folder with manifest.json and patches/')
    ap.add_argument('--check', action='store_true', help='verify all inputs, write nothing')
    ap.add_argument('--no-exe', action='store_true', help='do not patch tru.exe')
    ap.add_argument('--exe-source', help='Steamless output of your tru.exe (default: <game>/tru.exe.unpacked.exe or an already unpacked tru.exe)')
    ap.add_argument('--dlc1-only', action='store_true', help='UNTESTED: skip the Lara\'s Shadow files (pack11.000 not needed)')
    ap.add_argument('--credits', action='store_true', help='also build movies/credits_DLC1.bik and credits_DLC2.bik (Windows, ffmpeg + RAD Video Tools)')
    ap.add_argument('--redo-credits', action='store_true'); ap.add_argument('--rad'); ap.add_argument('--ffmpeg'); ap.add_argument('--ffprobe')
    ap.add_argument('--jobs', '-j', type=int, default=0, help='parallel worker processes (default: CPU cores, max 8; 1 = sequential). Lower it if the PC runs out of RAM')
    ap.add_argument('--reinstall', action='store_true', help='install again even if the same build is installed and intact')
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
    print('Processing %d files with %d worker process%s' % (len(todo), jobs, '' if jobs == 1 else 'es'), flush=True)
    t0 = time.time(); done = 0
    initargs = (packs, g, a.kit, stage, a.check)
    def note(r):
        nonlocal done
        done += 1; res[r['rel']] = r
        if done % 25 == 0 or done == len(todo): print('  %d/%d  %.0fs' % (done, len(todo), time.time() - t0), flush=True)
    if jobs == 1:
        _init_worker(*initargs)
        for f in todo: note(_process_safe(f))
    else:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        with ProcessPoolExecutor(max_workers=jobs, initializer=_init_worker, initargs=initargs) as ex:
            for fu in as_completed([ex.submit(_process_safe, f) for f in todo]): note(fu.result())
    written = {}
    for f in todo:                                         # manifest order, so messages and the record are deterministic
        r = res[f['rel']]
        if r['err']: bad.append(r['err']); continue
        ok += 1
        if not a.check:
            written[f['rel']] = r['h']
            if r['st'] == 'equivalent': equiv.append(f['rel'])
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
               equivalent=equiv, dlc1_only=a.dlc1_only)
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
          'zlib build: fine.' % len(equiv)) if equiv else ''))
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
