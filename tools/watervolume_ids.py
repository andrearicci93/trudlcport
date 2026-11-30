#!/usr/bin/env python3
"""Check / fix the byte order of the two u16-pair words in the water volume intro data of converted PC units.

Reader (PC tru.exe, offline): WATERVOLUME_ProcessIntroData 0x6ac720 gets the intro data block + 4 (after the type
word) and reads, relative to the block start:
  +0x12 u16  intro id of a linked instance (INSTANCE_Find, volume +0xb4)
  +0x4c u16  -> volume +0xc0
  +0x4e u16  flags -> volume +0x7c (0x2 ocean; 0x4 / 0x8 surface parameters, used only with a linked instance)
So the words at block +0x10 and +0x4c are pairs of u16, not u32. A whole-word (u32) swap moves the linked id to
+0x10 and the flags to +0x4c: the PC then reads linked id 0 and flags 0 (or the wrong half).

Base-game proof (offline): in the 21 base units with water volumes (55 volumes, Xbox and PC paired by rounded
position) the PC keeps both words as u16 pairs: +0x10 55 / 55 (first half equal, the id in the second half,
renumbered with the unit's own intros), +0x4c 13 / 13 where the two orders differ (42 give equal bytes either way).
In the DLC units the Xbox +0x10 first half is 0 and the intro ids are kept, so the PC word must be {u16 0, u16 id}.

Checks per volume word:
  with --xbox: the PC word must be the u16-pair swap of the Xbox word (exact, both words);
               'same' = both orders give equal bytes (nothing to decide), 'other' = neither order (not a byte-order
               fault; reported, never changed)
  without:     only +0x10, by layout: {0, id} ok, {id, 0} = whole-word swap, {0, 0} empty, else 'other'
Usage:
  python -I tools/watervolume_ids.py check TREE [--xbox DIR|packages] [-v]
  python -I tools/watervolume_ids.py fix TREE OUT [--xbox DIR|packages]
  python -I tools/watervolume_ids.py selftest TREE [--xbox DIR|packages]
TREE = folder with the converted PC .drm files (recursive). --xbox DIR = folder with the Xbox .drm files of the
same names (CDRM or raw, recursive); --xbox packages = the DLC packages through convert_dlc.raw_dlc.
fix writes only the DRMs with words to set into OUT (same relative path) and prints their md5: inside the
decompressed DRM only the planned 4-byte words change, CDRM blocks without a change keep their compressed bytes,
and the written file is read back (header, relocations, all other bytes equal; check of the written words).
selftest swaps every decidable word in memory and requires the check to flag it and the fix to restore it.
Exit: 0 nothing to set, 1 words to set (check) / harness failure (selftest), 2 usage or format error.
"""
import sys, os, struct, hashlib, zlib, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from drm import cdrm_decode, sections_with_data, parse_drm
import drm_reloc as R
from unit_ids import level_info

WATER_OBJ = 7                 # object id of the water volume intro (PC and Xbox)
BLOCK = 0xc0                  # size of its intro data block
FIELDS = (0x10, 0x4c)         # u16-pair words (block offsets)
QUIET = ('ok', 'same', 'empty', 'unchecked')   # states not printed without -v


def drm_files(root):
    for d, dirs, files in os.walk(root):
        dirs.sort()
        for f in sorted(files):
            if f.lower().endswith('.drm'):
                yield os.path.relpath(os.path.join(d, f), root).replace('\\', '/')


def load(blob, endian):
    raw = cdrm_decode(blob, endian)
    return raw, sections_with_data(raw, endian)[1]


def volumes(secs, endian):
    """water volume intros of a unit DRM: dicts with intro index, uid, rounded position, section and block offset"""
    info = level_info(secs, endian)
    if info is None:
        return []
    E = '>' if endian == 'be' else '<'
    relocs = {}
    out = []
    for k, (si, o) in enumerate(info['intros']):
        d = secs[si]['data']
        if struct.unpack_from(E + 'H', d, o + 0x50)[0] != WATER_OBJ:
            continue
        if si not in relocs:
            relocs[si] = dict(R.parse(secs[si]['reloc'], endian).internal)
        t = relocs[si].get(o + 0x78)
        if t is None or t + BLOCK > len(d):
            continue
        out.append(dict(index=k, uid=struct.unpack_from(E + 'I', d, o + 0x58)[0], sec=si, sid=secs[si]['id'], off=t,
                        pos=tuple(round(v) for v in struct.unpack_from(E + '3f', d, o + 0x10))))
    return out


def u16_pairs(xb):
    """Xbox big-endian word -> PC bytes of the same two u16 values"""
    return bytes((xb[1], xb[0], xb[3], xb[2]))


def classify(field, pc, xb):
    """state and wanted PC bytes of one word; xb = Xbox bytes or None"""
    if xb is not None:
        good, bad = u16_pairs(xb), xb[::-1]
        if pc == good:
            return ('same' if good == bad else 'ok'), good
        return ('wrong' if pc == bad else 'other'), good
    if field != 0x10:
        return 'unchecked', None
    first, second = struct.unpack('<HH', pc)
    if first == 0:
        return ('ok' if second else 'empty'), pc
    if second == 0:
        return 'wrong', pc[2:] + pc[:2]
    return 'other', None


class XboxSource:
    def __init__(self, arg):
        self.arg, self.index = arg, {}
        if arg and arg != 'packages':
            for rel in drm_files(arg):
                self.index.setdefault(rel.lower(), rel)
                self.index.setdefault(os.path.basename(rel).lower(), rel)

    def volumes(self, rel):
        """Xbox water volumes of the same DRM, or None if there is no Xbox file"""
        blob = self.read(rel)
        if blob is None:
            return None
        raw, secs = load(blob, 'be')
        return [dict(v, data=secs[v['sec']]['data']) for v in volumes(secs, 'be')]

    def read(self, rel):
        if not self.arg:
            return None
        if self.arg == 'packages':
            from convert_dlc import raw_dlc
            return raw_dlc(rel.replace('/', '\\'))[0]
        hit = self.index.get(rel.lower()) or self.index.get(os.path.basename(rel).lower())
        return open(os.path.join(self.arg, hit), 'rb').read() if hit else None


def pair_xbox(vol, xvols):
    """the Xbox volume of a PC volume: same intro uid (DLC ids are kept), else same rounded position"""
    for key in ('uid', 'pos'):
        hits = [x for x in xvols if x[key] == vol[key]]
        if len(hits) == 1:
            return hits[0]
    return None


def scan_drm(tree, rel, xbox):
    """rows (one per checked word) of one PC DRM, plus raw bytes and sections"""
    raw, secs = load(open(os.path.join(tree, rel), 'rb').read(), 'le')
    vols = volumes(secs, 'le')
    if not vols:
        return [], raw, secs
    xvols = xbox.volumes(rel)
    rows = []
    for v in vols:
        x = pair_xbox(v, xvols) if xvols else None
        for field in FIELDS:
            rows.append(check_word(rel, secs, v, x, field))
    return rows, raw, secs


def check_word(rel, secs, v, x, field):
    at = v['off'] + field
    pc = secs[v['sec']]['data'][at:at + 4]
    xb = x['data'][x['off'] + field:x['off'] + field + 4] if x else None
    state, want = classify(field, pc, xb)
    return dict(drm=rel, sid=v['sid'], sec=v['sec'], at=at, index=v['index'], uid=v['uid'], field=field,
                pc=pc, xbox=xb, state=state, want=want)


def row_text(r):
    want = r['want'].hex() if r['want'] else '-'
    xb = r['xbox'].hex() if r['xbox'] else '-'
    reads = struct.unpack('<H', r['pc'][2:])[0]
    name = 'linked id' if r['field'] == 0x10 else 'flags'
    return '%-9s %s dtp %d +0x%x intro %d uid %d blk+0x%x pc %s want %s xbox %s (PC reads %s %d)' % (
        r['state'].upper(), r['drm'], r['sid'], r['at'], r['index'], r['uid'], r['field'], r['pc'].hex(), want, xb,
        name, reads)


def summary(rows, ndrm):
    nvol = sum(1 for r in rows if r['field'] == 0x10)
    print('volumes %d in %d DRMs' % (nvol, ndrm))
    for field in FIELDS:
        counts = {}
        for r in rows:
            if r['field'] == field:
                counts[r['state']] = counts.get(r['state'], 0) + 1
        print('  blk+0x%x: %s' % (field, ', '.join('%s %d' % kv for kv in sorted(counts.items())) or 'none'))


def scan_tree(tree, xbox, verbose):
    rows, ndrm, missing = [], 0, []
    for rel in drm_files(tree):
        found, _, _ = scan_drm(tree, rel, xbox)
        if not found:
            continue
        ndrm += 1
        if xbox.arg and all(r['xbox'] is None for r in found):
            missing.append(rel)
        rows += found
    for r in rows:
        if verbose or r['state'] not in QUIET:
            print(row_text(r))
    for rel in missing:
        print('NOXBOX    %s (no Xbox volumes paired; +0x10 by layout, +0x4c unchecked)' % rel)
    summary(rows, ndrm)
    return rows


def cmd_check(a):
    rows = scan_tree(a.tree, XboxSource(a.xbox), a.verbose)
    wrong = sum(1 for r in rows if r['state'] == 'wrong')
    print('%d word(s) to set in %d DRM(s)' % (wrong, len({r['drm'] for r in rows if r['state'] == 'wrong'})))
    return 1 if wrong else 0


def split_cdrm(blob):
    """CDRM (PC, little-endian) -> (header, [[usize_type, compressed]], tail); raises if it does not rebuild 1:1"""
    n = struct.unpack_from('<I', blob, 8)[0]
    ents = [list(struct.unpack_from('<II', blob, 16 + 8 * k)) for k in range(n)]
    pos = (16 + 8 * n + 15) & ~15
    blocks = []
    for u, c in ents:
        blocks.append([u, blob[pos:pos + c]])
        end = pos + c
        pos = (end + 15) & ~15
    parts = (blob[:16], blocks, blob[end:] if n else b'')
    if join_cdrm(*parts) != blob:
        raise ValueError('CDRM layout not understood')
    return parts


def join_cdrm(head, blocks, tail):
    out = bytearray(head)
    for u, c in blocks:
        out += struct.pack('<II', u, len(c))
    for _, c in blocks:
        out += b'\0' * (-len(out) % 16)
        out += c
    return bytes(out + tail)


def patch_file(blob, edits):
    """edits {raw offset: 4 bytes}; only the CDRM blocks that hold an edit are re-compressed"""
    if blob[:4] != b'CDRM':
        raw = bytearray(blob)
        for at, val in edits.items():
            raw[at:at + 4] = val
        return bytes(raw)
    head, blocks, tail = split_cdrm(blob)
    start = 0
    for blk in blocks:
        size = blk[0] >> 8
        hits = {at: val for at, val in edits.items() if start <= at < start + size}
        if hits:
            blk[1] = patch_block(blk, start, hits)
        start += size
    return join_cdrm(head, blocks, tail)


def patch_block(blk, start, hits):
    packed = (blk[0] & 0xff) == 2
    data = bytearray(zlib.decompress(blk[1]) if packed else blk[1])
    for at, val in hits.items():
        if at - start + 4 > len(data):
            raise ValueError('word crosses a CDRM block at 0x%x' % at)
        data[at - start:at - start + 4] = val
    return zlib.compress(bytes(data), 9) if packed else bytes(data)


def raw_edits(secs, rows):
    return {secs[r['sec']]['data_off'] + r['at']: r['want'] for r in rows if r['state'] == 'wrong'}


def verify_written(path, raw_before, edits, xbox, rel):
    """read the written file back: only the planned bytes differ, header and relocations equal, words now right"""
    raw_after, secs = load(open(path, 'rb').read(), 'le')
    if len(raw_after) != len(raw_before):
        return 'size changed'
    expected = bytearray(raw_before)
    for at, val in edits.items():
        expected[at:at + 4] = val
    if raw_after != bytes(expected):
        return 'bytes differ from the planned words'
    h0, s0, _ = parse_drm(raw_before, 'le')
    h1, s1, _ = parse_drm(raw_after, 'le')
    same_relocs = all(raw_before[a['reloc_off']:a['data_off']] == raw_after[b['reloc_off']:b['data_off']]
                      for a, b in zip(s0, s1))
    if h0 != h1 or len(s0) != len(s1) or not same_relocs:
        return 'header or relocations changed'
    left = [r for r in scan_drm(os.path.dirname(path), os.path.basename(path), xbox)[0] if r['state'] == 'wrong']
    return '%d word(s) still wrong' % len(left) if left else None


def cmd_fix(a):
    xbox = XboxSource(a.xbox)
    rows = scan_tree(a.tree, xbox, False)
    bad = 0
    for rel in sorted({r['drm'] for r in rows if r['state'] == 'wrong'}):
        bad += fix_one(a, xbox, rel)
    print('fix: %d DRM(s) failed' % bad)
    return 1 if bad else 0


def fix_one(a, xbox, rel):
    src = open(os.path.join(a.tree, rel), 'rb').read()
    found, raw, secs = scan_drm(a.tree, rel, xbox)
    edits = raw_edits(secs, found)
    out = os.path.join(a.out, rel)
    if os.path.exists(out):
        print('FAIL      %s exists, not overwritten' % out)
        return 1
    os.makedirs(os.path.dirname(out), exist_ok=True)
    new = patch_file(src, edits)
    with open(out, 'wb') as f:
        f.write(new)
    problem = verify_written(out, raw, edits, xbox, rel)
    if problem:
        print('FAIL      %s: %s' % (rel, problem))
        return 1
    print('WROTE     %s %d word(s) md5 %s' % (rel, len(edits), hashlib.md5(new).hexdigest()))
    return 0


def cmd_selftest(a):
    """harness check: every decidable word, swapped as a whole u32, must be flagged and restored"""
    xbox = XboxSource(a.xbox)
    tested = failed = 0
    for rel in drm_files(a.tree):
        rows, raw, secs = scan_drm(a.tree, rel, xbox)
        for r in rows:
            if r['state'] not in ('ok',):
                continue
            t, f = flip_and_check(r)
            tested += t
            failed += f
        if rows:
            blob = open(os.path.join(a.tree, rel), 'rb').read()
            if patch_file(blob, {}) != blob:
                print('FAIL      %s: unchanged re-pack differs' % rel)
                failed += 1
    print('selftest: %d swapped word(s) tested, %d failed' % (tested, failed))
    return 1 if failed or not tested else 0


def flip_and_check(r):
    # a whole-word swap of the Xbox word = the right PC word with its two u16 halves exchanged
    swapped = r['pc'][2:] + r['pc'][:2]
    if swapped == r['pc']:
        return 0, 0
    state, want = classify(r['field'], swapped, r['xbox'])
    if state == 'wrong' and want == r['pc']:
        return 1, 0
    print('FAIL      %s blk+0x%x: swapped word classed %s' % (r['drm'], r['field'], state))
    return 1, 1


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('check', 'fix', 'selftest'):
        s = sub.add_parser(name)
        s.add_argument('tree')
        if name == 'fix':
            s.add_argument('out')
        s.add_argument('--xbox', help='folder with the Xbox .drm files, or "packages"')
        s.add_argument('-v', '--verbose', action='store_true', help='print every word, not only the faults')
    a = p.parse_args(argv)
    if not os.path.isdir(a.tree):
        print('not a folder: %s' % a.tree)
        return 2
    return {'check': cmd_check, 'fix': cmd_fix, 'selftest': cmd_selftest}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
