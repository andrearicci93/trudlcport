"""PC-copy source of the release kit (converter step 1, issue #106).

Many DRM sections of the port (base-game animations, shader libraries, scripts, ...) are byte-identical to a section of
some DRM in the player's own PC archives (patch.000, bigfile.000), and others share long stretches with one (a base-game
section the port edited, the section table of the base-game DRM a costume was made from). The kit builder records WHERE
such PC parts are (archive, entry name hash, spec, part, section index, size, md5: our own metadata, no bytes) in the
manifest entry ('pcsec'); the installer reads them from the player's archives (scripts/install_dlc.py pc_sections) and
appends them to the bsdiff source, so the patch references those bytes instead of carrying them.

Parts of a PC DRM: 'h' header (section table and names), 'r' relocation table of section i, 'd' data of section i;
's' a byte range of a PC entry (decompressed if it is a CDRM): index = offset.
For one decompressed PC DRM of the kit (plan()):
  1. 'd' / 'r' exact: every section data / relocation table of MIN_SECTION+ bytes whose md5 is in the PC archives and
     not already in the patch source;
  2. near: section data (or a relocation table) of MIN_SECTION+ bytes with no exact copy gets the data (relocation table)
     of the PC section with the same type and section id (the base-game resource the port edited), if one exists; else
     one of the same type and size in one of the PC DRMs that already give parts (a base-game resource the port renumbered);
  3. 'h': the header of the PC DRM that gives most parts (the base-game DRM this one was made from, as a rule);
  4. extra parts named by the caller: build_release_kit.py feeds back the PC byte ranges ('s' parts) where the gate
     (patch_audit.py --pc) still found literal runs equal to PC content, for a second patch pass on those files.
Each part's location is the PC entry that already gives most parts of this file (fewer entries to decompress at install).
The gate (patch_audit.py --pc) checks the result: no literal run of the patches may equal PC archive content.

  index(pc_dir, cache_dir)  md5, type + section id and type + size of every part of every DRM in the PC archives, as flat
                        .npy arrays in cache_dir/pc_parts_<key> (key: md5 of the archive list with sizes and mtimes, of
                        MIN_SECTION and of the format); about 1-2 min to build, reused while the key matches; written to a
                        folder named with the process id and renamed when complete; game-derived, keep it next to the kit
  PCIndex(folder)       that index memory-mapped: worker processes share one copy through the OS file cache
  plan(raw, have, idx)  the 'pcsec' list for one decompressed PC DRM (idx: a PCIndex); have = md5 set of the source's
                        parts (parts_md5s)
Library only (used by build_patches_kit.py).
"""
import os, sys, hashlib, collections
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(T, 'scripts'))
import install_dlc as I

PC_ARCHIVES = ('patch.000', 'bigfile.000')        # the names the installer opens in the game folder (lookup order)
MIN_SECTION = 64                                   # = patch_audit.py FIND_RUN: shorter parts are not searched by the gate
CACHE_VERSION = 5


def _key(pc_dir):
    """cache key: the PC archive list (name, part, size, mtime), MIN_SECTION and the format version"""
    st = []
    for n in PC_ARCHIVES:
        base = os.path.join(pc_dir, n)[:-4]
        k = 0
        while os.path.isfile('%s.%03d' % (base, k)):
            s = os.stat('%s.%03d' % (base, k)); st.append('%s.%03d:%d:%d' % (n[:-4], k, s.st_size, int(s.st_mtime))); k += 1
    return hashlib.md5(('%d|%d|%s' % (CACHE_VERSION, MIN_SECTION, ';'.join(st))).encode()).hexdigest()[:16]


_ARRAYS = ('ent_arc', 'ent_hash', 'ent_spec', 'ent_hsize', 'ent_hmd5', 'p_ent', 'p_part', 'p_sec', 'p_size', 'p_md5',
           'o_md5', 'k_md5', 'o_near', 'k_near', 'o_size', 'k_size')


def index(pc_dir, cache_dir, log=print):
    """build (or reuse) the PC part index in cache_dir/pc_parts_<key>/ (flat .npy arrays) and return that folder.
    Written to a folder named with this process id and renamed when complete, so two builders never mix their files."""
    import numpy as np
    out = os.path.join(cache_dir, 'pc_parts_' + _key(pc_dir))
    if all(os.path.isfile(os.path.join(out, a + '.npy')) for a in _ARRAYS): return out
    ent, part = [], []
    nd = 0
    for ai, an in enumerate(PC_ARCHIVES):
        a = I.Archive(os.path.join(pc_dir, an), 'le')
        for h in sorted(a.idx):
            for r in a.idx[h]:
                d = a.read_hash(h, r['spec'])
                if d[:4] != b'CDRM': continue
                try:
                    hd, secs = I.drm_parts(I.cdrm_decode(d, 'le'), 'le')
                except Exception:
                    continue
                nd += 1; e = len(ent)
                ent.append((ai, h, r['spec'], len(hd), hashlib.md5(hd).digest()))
                for k, (typ, sid, rl, data) in enumerate(secs):
                    for pi, b in ((0, rl), (1, data)):
                        if len(b) >= MIN_SECTION: part.append((e, pi, k, len(b), typ, sid, hashlib.md5(b).digest()))
    A = {}
    A['ent_arc'] = np.array([x[0] for x in ent], np.uint8); A['ent_hash'] = np.array([x[1] for x in ent], np.uint32)
    A['ent_spec'] = np.array([x[2] for x in ent], np.uint32); A['ent_hsize'] = np.array([x[3] for x in ent], np.int64)
    A['ent_hmd5'] = np.frombuffer(b''.join(x[4] for x in ent), np.uint8).reshape(-1, 16)
    A['p_ent'] = np.array([x[0] for x in part], np.int32); A['p_part'] = np.array([x[1] for x in part], np.uint8)
    A['p_sec'] = np.array([x[2] for x in part], np.int32); A['p_size'] = np.array([x[3] for x in part], np.int64)
    md5 = np.frombuffer(b''.join(x[6] for x in part), np.uint8).reshape(-1, 16); A['p_md5'] = md5
    k_md5 = md5[:, :8].copy().view('>u8').ravel()   # first 8 bytes of the md5, big-endian: sortable key
    typ = np.array([x[4] for x in part], np.uint64); sid = np.array([x[5] for x in part], np.uint64)
    pp = A['p_part'].astype(np.uint64)
    k_near = (pp << np.uint64(40)) | (typ << np.uint64(32)) | sid
    k_size = (pp << np.uint64(56)) | (typ << np.uint64(48)) | A['p_size'].astype(np.uint64)
    for name, k in (('md5', k_md5), ('near', k_near), ('size', k_size)):
        o = np.argsort(k, kind='stable'); A['o_' + name] = o.astype(np.int32); A['k_' + name] = k[o]
    tmp = '%s.%d.tmp' % (out, os.getpid())
    os.makedirs(tmp, exist_ok=True)
    for name in _ARRAYS: np.save(os.path.join(tmp, name + '.npy'), A[name])
    try:
        os.replace(tmp, out)
    except OSError:                                  # another process finished first: keep its folder
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    log('PC-copy index: %d DRMs, %d parts of %d+ bytes -> %s' % (nd, len(part), MIN_SECTION, out))
    return out


class PCIndex:
    """the folder written by index(), memory-mapped (worker processes share one copy through the OS file cache)"""
    def __init__(self, path):
        import numpy as np
        self.np = np
        for name in _ARRAYS: setattr(self, name, np.load(os.path.join(path, name + '.npy'), mmap_mode='r'))

    def _loc(self, r):
        e = int(self.p_ent[r])
        return (PC_ARCHIVES[int(self.ent_arc[e])], int(self.ent_hash[e]), int(self.ent_spec[e]), 'rd'[int(self.p_part[r])],
                int(self.p_sec[r]), int(self.p_size[r]), bytes(self.p_md5[r]).hex())

    def _rows(self, name, key):
        k = getattr(self, 'k_' + name); t = k.dtype.type(key)
        lo, hi = int(self.np.searchsorted(k, t, 'left')), int(self.np.searchsorted(k, t, 'right'))
        return [int(x) for x in getattr(self, 'o_' + name)[lo:hi]]

    def exact(self, digest):
        """locations of the parts with this md5 (16 raw bytes)"""
        return [self._loc(r) for r in self._rows('md5', int.from_bytes(digest[:8], 'big')) if bytes(self.p_md5[r]) == digest]

    def near(self, part, typ, sid):
        return [self._loc(r) for r in self._rows('near', ('rd'.index(part) << 40) | (typ << 32) | sid)]

    def size(self, part, typ, size):
        return [self._loc(r) for r in self._rows('size', ('rd'.index(part) << 56) | (typ << 48) | size)]

    def head(self, ent):
        """(size, md5 hex) of the header of the PC DRM ent = (archive, hash, spec), or None"""
        if not hasattr(self, '_ents'):
            self._ents = {(PC_ARCHIVES[int(a)], int(h), int(s)): i for i, (a, h, s) in enumerate(zip(self.ent_arc, self.ent_hash, self.ent_spec))}
        i = self._ents.get(ent)
        if i is None or int(self.ent_hsize[i]) < MIN_SECTION: return None
        return int(self.ent_hsize[i]), bytes(self.ent_hmd5[i]).hex()


def parts_md5s(raw, endian):
    """md5 digests of the section data and relocation tables of a decompressed DRM (empty set if it does not parse)"""
    try:
        hd, secs = I.drm_parts(raw, endian)
        return {hashlib.md5(b).digest() for typ, sid, rl, data in secs for b in (rl, data) if b}
    except Exception:
        return set()


_LAST = {}


def locate(arcs, archive, h, spec, part, i, size=None):
    """full location (archive, hash, spec, part, index, size, md5 hex) of one PC part, read with the installer's reader
    (size only for part 's'); the last decompressed entry is kept, so call it grouped by entry"""
    key = (archive, h, spec)
    if _LAST.get('key') != key:
        _LAST.clear(); _LAST.update(key=key, raw=I.cdrm_decode(arcs[archive].read_hash(h, spec), 'le'), parts=None)
    raw = _LAST['raw']
    if part == 's': b = raw[i:i + size]
    else:
        if _LAST['parts'] is None: _LAST['parts'] = I.drm_parts(raw, 'le')
        hd, secs = _LAST['parts']
        b = hd if part == 'h' else secs[i][2 if part == 'r' else 3]
    return (archive, h, spec, part, i, len(b), hashlib.md5(b).hexdigest())


HEADS = 3                                            # PC DRM headers added to a 'pcsec' list (each one is read at install)


def plan(raw, have, idx, extra=()):
    """'pcsec' list for the decompressed PC DRM raw (None: not a DRM, only the extra parts):
    [{archive, hash, spec, parts: [[part, index, size, md5], ...]}, ...]; extra = full locations (locate()) to add"""
    want = []                                        # (candidate locations,) per needed part, in file order
    loose = []                                       # (part, type, size) with no exact or same-id PC part
    seen = set()
    for typ, sid, rl, data in (I.drm_parts(raw, 'le')[1] if raw is not None else []):
        for part, b in (('r', rl), ('d', data)):
            if len(b) < MIN_SECTION: continue
            h = hashlib.md5(b).digest()
            if h in have or h in seen: continue
            seen.add(h)
            ex = idx.exact(h)
            if ex: want.append([l for l in ex if l[3] == part] or ex); continue
            nr = idx.near(part, typ, sid)
            if nr: want.append(nr)
            else: loose.append((part, typ, len(b)))
    cover = collections.Counter()
    for c in want:
        for e in {l[:3] for l in c}: cover[e] += 1
    for k in loose:                                  # same type and size in a PC DRM that already gives parts
        c = [l for l in idx.size(*k) if l[:3] in cover]
        if c: want.append(c)
    want += [[l] for l in extra]
    groups, used = {}, set()

    def add(loc):
        if loc[6] in used: return
        used.add(loc[6])
        g = groups.setdefault(loc[:3], dict(archive=loc[0], hash=loc[1], spec=loc[2], parts=[]))
        g['parts'].append([loc[3], loc[4], loc[5], loc[6]])
    rank = lambda l: (-cover[l[:3]], PC_ARCHIVES.index(l[0]), l[1], l[2], l[4], l[3])
    for c in want:
        c = [l for l in c if bytes.fromhex(l[6]) not in have]       # a near part may already be in the source
        if c: add(min(c, key=rank))
    for e in sorted(cover, key=lambda e: (-cover[e], PC_ARCHIVES.index(e[0]), e[1], e[2]))[:HEADS]:
        hd = idx.head(e)                             # the headers of the PC DRMs giving most parts (their section tables;
        if hd: add(e + ('h', 0) + hd)                # #106: the port's tables mix their entries)
    return list(groups.values())
