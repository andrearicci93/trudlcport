"""Offline check of the orphaned pre-release CINEMATICS gallery (read-only).

Reads the installed PC game files and, optionally, the Xbox 360 files. Writes nothing.

PC checks (base `pc-w\\generalbank.drm` and `bigfile.000`):
  * Script 116 (unnamed `uiscreen`, 15 functions) is separate from the stock TRAILERS & CREDITS
    screen Script 110 (14 functions); Script 116 has the CINEMATICS title 150, LOCKED text 470,
    warning text 471 and the `locked_concept` / `pda_bkgd` render images, and no `uidialogyesno`
    member or reference;
  * Script 7 has one member of type 116 (offset 0xb54) and one of type 110 (offset 0xb58), and
    its only screen-select word for them is `0x10000b58` in function f8 (data +0x1b724): the stock
    code opens Script 110, never 116;
  * Script 116 calls `unlockablecinematic` (Script 252) only at +0x54 / +0x70 / +0xa8; 252 has
    five functions and lacks the movie-launch function `0xc21`. The working screen Script 110
    calls `unlockablemovie` (Script 131) at +0x54 / +0x70 / +0x8c / +0xe0, has a
    `uidialogyesno` (Script 109) member/reference, and 131 has seven functions including `0xc21`
    at +0x8c;
  * DTP section 36 has 46 unique entries (PC ids 178..223, `001_pro_corridor` ..
    `340_hel_endgame`); every name resolves to `pc-w\\image\\<name>.raw` in `bigfile.000`, and
    every image is a 570x320 32-bpp `!WAR` (format 3, 729,728 bytes); the 46 blobs are distinct.

Xbox checks (when `--xbox-base DIR` or `xbox_game_dir` is set; TitleUpdate.000 required, layer1 /
layer2 checked when present):
  * Script 106 (13 functions, unnamed `uiscreen`) mirrors PC Script 116; it has no
    `uidialogyesno` member/reference and calls `unlockablecinematic` (247) only at +0x54 / +0x70 /
    +0xa8; 247 has five functions and its +0x8c slot has symbol 0x0b57 (the PC twin's extra
    launch symbol 0xc21 is in `unlockablemovie` 129, Xbox symbol 0x0b56 at +0x8c); working
    TRAILERS Script 102 calls `unlockablemovie` (129, seven functions) and `uidialogyesno` (121);
  * Script 7 has a member of type 106 and one of type 110; its stock select word points at the
    type-110 member (retail layers 0x10000af8, Title Update 0x10000b8c) and never at 106
    (0x10000b48 / 0x10000bdc absent);
  * DTP section 37 has the same 46 unique names as the PC DTP (22672 bytes in the Title Update,
    21984 in the retail layers).

Usage:
  python -I work/ws/cinematics_gallery/check.py [--pc DIR] [--xbox-base DIR]
  python -I tools/import_audit.py work/ws/cinematics_gallery/check.py

Paths come from tools/settings.py unless given on the command line. Exit 0 only when every
executed check passes. Not checked here: engine/runtime movie playback, whether any pre-release
movie file exists outside the archive data, or any custom playback mod (none is implemented).
"""
import argparse
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
TOOLS = os.path.join(ROOT, 'tools')
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

from archive import Archive
from names import crc
from drm import cdrm_decode, sections_with_data
import drm_reloc as R
import locals as L
import raw_image_convert as RI
import settings
import ui_catalog as U

PC_GB = 'pc-w\\generalbank.drm'
PC_LOCALS = 'pc-w\\local\\locals.bin'
PC_LOCALS_EN = 0xfffff7e1
PC_IMAGE_PREFIX = 'pc-w\\image\\'
XB_GB = 'xenon-w\\generalbank.drm'

CINEMATIC_NAMES_FIRST = '001_pro_corridor'
CINEMATIC_NAMES_LAST = '340_hel_endgame'
CINEMATIC_COUNT = 46
CINEMATIC_WIDTH = 570
CINEMATIC_HEIGHT = 320
CINEMATIC_BLOB = 128 + CINEMATIC_WIDTH * CINEMATIC_HEIGHT * 4
WARNING_471 = (b'Playing a video requires you to exit the current game.  Any progress since the last '
               b'saved checkpoint will be lost.\n\nDo you want to exit the game?')


class Checker:
    def __init__(self):
        self.ok = 0
        self.bad = []

    def expect(self, cond, msg):
        if cond:
            self.ok += 1
        else:
            self.bad.append(msg)
            print('  FAIL: ' + msg)
        return bool(cond)

    def note(self, msg):
        print('  ' + msg)


def u32(d, e, off):
    if off < 0 or off + 4 > len(d):
        return None
    return struct.unpack_from(e + 'I', d, off)[0]


def cstr(d, off):
    if off is None or off < 0 or off >= len(d):
        return None
    z = d.find(b'\0', off)
    if z < 0:
        return None
    return d[off:z].decode('latin1')


def archive_records(path, name, endian, spec=None):
    if not os.path.isfile(path):
        return None
    a = Archive(path, endian)
    recs = [r for r in a.find(crc(name)) if spec is None or r.get('spec') == spec]
    if not recs:
        return None
    return a, recs


def read_pc_inputs(pc_dir):
    """-> (generalbank raw, source path, bigfile Archive or None, English locals or None)"""
    patch = os.path.join(pc_dir, 'patch.000')
    big_path = os.path.join(pc_dir, 'bigfile.000')
    raw = source = None
    for path in (patch, big_path):
        got = archive_records(path, PC_GB, 'le')
        if got:
            a, recs = got
            raw = cdrm_decode(a.read(recs[0]), 'le')
            source = path
            break
    loc = None
    for path in (patch, big_path):
        got = archive_records(path, PC_LOCALS, 'le', PC_LOCALS_EN)
        if got:
            a, recs = got
            loc = L.parse(a.read(recs[0]), 'le')[1]
            break
    big = Archive(big_path, 'le') if os.path.isfile(big_path) else None
    return raw, source, big, loc


def script_ext_dests(g, sid):
    """{target script id: {destination offsets}} for one script's external relocations."""
    s = g.scr[sid]
    r = R.parse(s['reloc'], g.e)
    out = {}
    for si, _src, dst in r.external:
        tid = g.secs[si]['id']
        out.setdefault(tid, set()).add(dst)
    return out


def scripts_referencing(g, target):
    out = set()
    for sid in sorted(g.scr):
        if target in script_ext_dests(g, sid):
            out.add(sid)
    return out


def script_functions(g, sid):
    """[(function table offset, prototype name symbol)] in declaration order."""
    s = g.scr[sid]
    r = R.parse(s['reloc'], g.e)
    d, it = s['data'], dict(r.internal)
    ft = it.get(0x38)
    if ft is None:
        return []
    n = u32(d, g.E, ft - 4)
    if not n:
        return []
    out = []
    for k in range(n):
        fo = ft + 28 * k
        pr = it.get(fo)
        name = u32(d, g.E, pr + 8) if pr is not None else None
        out.append((fo, name & 0xffff if name is not None else None))
    return out


def function_containing(g, sid, offset):
    """(function index, code offset, word count) containing offset in data, or None."""
    s = g.scr[sid]
    r = R.parse(s['reloc'], g.e)
    d, it = s['data'], dict(r.internal)
    ft = it.get(0x38)
    if ft is None:
        return None
    n = u32(d, g.E, ft - 4)
    if not n:
        return None
    for k in range(n):
        fo = ft + 28 * k
        code = it.get(fo + 0x18)
        if code is None or code < 4 or code > len(d):
            continue
        count = u32(d, g.E, code - 4)
        if count is not None and code <= offset < code + 4 * count:
            return k, code, count
    return None


def member_types(g, sid):
    out = set()
    for m in g.members(sid):
        ty = m[4]
        if ty is not None:
            out.add(g.native.get(ty) or 'script-%d' % ty)
    return out


def member_offsets_of_type(g, sid, ty):
    return sorted(m[5] for m in g.members(sid) if m[4] == ty)


def owners_of_member_type(g, ty):
    return sorted(sid for sid in g.scr if any(m[4] == ty for m in g.members(sid)))


def parse_dtp_names(g, sec):
    """Parse the cinematic DTP record list: -> (count, base, ids, names) or raise ValueError."""
    d = sec['data']
    r = R.parse(sec['reloc'], g.e)
    it = dict(r.internal)
    count = u32(d, g.E, 0x18)
    base = it.get(0x1c)
    if count is None or base is None:
        raise ValueError('missing count/base at root +0x18/+0x1c')
    ids, names = [], []
    for k in range(count):
        rec = base + 0x1c * k
        if rec + 0x1c > len(d):
            raise ValueError('record %d outside data' % k)
        ids.append(u32(d, g.E, rec))
        ptr = it.get(rec + 0x14)
        name = cstr(d, ptr)
        if name is None:
            raise ValueError('record %d has no name pointer at +0x14' % k)
        names.append(name)
    return count, base, ids, names


def dtp_with_name(g, needle, sec_id=None):
    for sec in g.secs:
        if sec['type'] == 7 and needle.encode('ascii') in sec['data']:
            if sec_id is None or sec['id'] == sec_id:
                return sec
    return None


def aligned_word_offsets(d, endian, word):
    return [o for o in range(0, len(d) - 3, 4) if struct.unpack_from(endian + 'I', d, o)[0] == word]


def check_pc(ck, pc_dir):
    print('== PC: %s ==' % pc_dir)
    raw, source, big, loc = read_pc_inputs(pc_dir)
    if raw is None:
        ck.expect(False, 'no %s in patch.000 / bigfile.000' % PC_GB)
        return None
    ck.note('generalbank from %s, decoded %d bytes' % (os.path.basename(source), len(raw)))
    g = U.Gb(raw, 'le', loc)
    needed = (7, 109, 110, 116, 131, 252)
    missing = [sid for sid in needed if sid not in g.scr]
    if not ck.expect(not missing, 'PC generalbank lacks scripts %s' % missing):
        return None

    # --- screen script and widgets
    print('-- Script 116 (orphaned screen) and Script 110 (TRAILERS & CREDITS)')
    d116 = g.scr[116]['data']
    ck.expect(len(d116) == 15284, 'Script 116 size %d != 15284' % len(d116))
    ck.expect(u32(d116, '<', 0x14) == 116, 'Script 116 self id +0x14 != 116')
    ck.expect(u32(d116, '<', 0x18) == 93, 'Script 116 super +0x18 != 93 (uiscreen)')
    ck.expect(len(script_functions(g, 116)) == 15, 'Script 116 has %d functions, expected 15'
              % len(script_functions(g, 116)))
    mt116 = member_types(g, 116)
    ck.expect('uirenderimage' in mt116 and 'uitext' in mt116 and 'uimenu' in mt116,
              'Script 116 lacks uitext / uimenu / uirenderimage members (%s)' % sorted(mt116))
    ck.expect('uidialogyesno' not in mt116, 'Script 116 unexpectedly has a uidialogyesno member')
    ck.expect('uidialogyesno' in member_types(g, 110),
              'working Script 110 has no uidialogyesno member')

    rows = [r for r in U.rows_of(g, 'base') if r['script'] == 116]
    text_ids = {r.get('text_id') for r in rows if r['wtype'] == 'uitext'}
    images = {r.get('image') for r in rows if r['wtype'] == 'uirenderimage'}
    ck.expect({150, 470, 471} <= text_ids, 'Script 116 widget texts %s lack 150/470/471'
              % sorted(x for x in text_ids if x is not None))
    ck.expect({'locked_concept', 'pda_bkgd'} <= images,
              'Script 116 render images %s lack locked_concept / pda_bkgd' % sorted(images))
    if loc is None:
        ck.expect(False, 'English locals.bin (spec %08x) not found' % PC_LOCALS_EN)
    else:
        ck.expect(loc[150] == b'CINEMATICS', 'text 150 is not CINEMATICS')
        ck.expect(loc[470] == b'LOCKED', 'text 470 is not LOCKED')
        ck.expect(loc[471] == WARNING_471, 'text 471 differs from the warning string')
        ck.note('texts: 150 CINEMATICS, 470 LOCKED, 471 warning (%d bytes); images: %s'
                % (len(loc[471]), ', '.join(sorted(images))))

    # --- unlockable natives and calls
    print('-- unlockable native classes')
    ck.expect(g.native.get(252) == 'unlockablecinematic',
              'Script 252 native name %r != unlockablecinematic' % g.native.get(252))
    ck.expect(g.native.get(131) == 'unlockablemovie',
              'Script 131 native name %r != unlockablemovie' % g.native.get(131))
    ck.expect(g.native.get(109) == 'uidialogyesno',
              'Script 109 native name %r != uidialogyesno' % g.native.get(109))
    f252 = script_functions(g, 252)
    f131 = script_functions(g, 131)
    ck.expect([o for o, _ in f252] == [0x54, 0x70, 0x8c, 0xa8, 0xc4],
              'Script 252 function offsets %s differ' % [hex(o) for o, _ in f252])
    ck.expect([n for _, n in f252] == [0xc1f, 0xc20, 0xc22, 0xc23, 0xc24],
              'Script 252 function names %s differ' % [hex(n) if n is not None else None for _, n in f252])
    ck.expect([o for o, _ in f131] == [0x54, 0x70, 0x8c, 0xa8, 0xc4, 0xe0, 0xfc],
              'Script 131 function offsets %s differ' % [hex(o) for o, _ in f131])
    ck.expect([n for _, n in f131] == [0xc1f, 0xc20, 0xc21, 0xad5, 0xc22, 0xc23, 0xc24],
              'Script 131 function names %s differ' % [hex(n) if n is not None else None for _, n in f131])
    ck.expect(0xc21 not in {n for _, n in f252}, 'unlockablecinematic unexpectedly has 0xc21')
    ck.expect(dict(f131).get(0x8c) == 0xc21, 'unlockablemovie +0x8c is not function 0xc21')

    e116 = script_ext_dests(g, 116)
    e110 = script_ext_dests(g, 110)
    ck.expect(e116.get(252) == {0x54, 0x70, 0xa8},
              'Script 116 calls unlockablecinematic at %s, expected 0x54/0x70/0xa8'
              % sorted(hex(x) for x in e116.get(252, ())))
    ck.expect(131 not in e116 and 109 not in e116,
              'Script 116 references unlockablemovie or uidialogyesno')
    ck.expect(e110.get(131) == {0x54, 0x70, 0x8c, 0xe0},
              'Script 110 calls unlockablemovie at %s, expected 0x54/0x70/0x8c/0xe0'
              % sorted(hex(x) for x in e110.get(131, ())))
    ck.expect(e110.get(109) == {0x1c0},
              'Script 110 calls uidialogyesno at %s, expected 0x1c0'
              % sorted(hex(x) for x in e110.get(109, ())))
    ck.expect(scripts_referencing(g, 252) == {116},
              'scripts referencing unlockablecinematic: %s' % sorted(scripts_referencing(g, 252)))
    ck.expect(scripts_referencing(g, 131) == {110},
              'scripts referencing unlockablemovie: %s' % sorted(scripts_referencing(g, 131)))
    ck.expect(116 not in scripts_referencing(g, 109),
              'Script 116 references uidialogyesno')

    # --- Script 7 screen selection
    print('-- Script 7 screen wiring')
    ck.expect(owners_of_member_type(g, 116) == [7],
              'scripts with member type 116: %s' % owners_of_member_type(g, 116))
    offs = {m[5]: m[4] for m in g.members(7)}
    ck.expect(offs.get(0xb54) == 116 and offs.get(0xb58) == 110,
              'Script 7 members at 0xb54/0xb58 are %r/%r, expected 116/110'
              % (offs.get(0xb54), offs.get(0xb58)))
    d7 = g.scr[7]['data']
    stock = aligned_word_offsets(d7, '<', 0x10000b58)
    orphan = aligned_word_offsets(d7, '<', 0x10000b54)
    ck.expect(stock == [0x1b724] and not orphan,
              'Script 7 stock select words: 0x10000b58 at %s, 0x10000b54 at %s'
              % ([hex(x) for x in stock], [hex(x) for x in orphan]))
    if stock:
        where = function_containing(g, 7, stock[0])
        ck.expect(where is not None and where[0] == 8,
                  'Script 7 stock select word is not in f8 (%r)' % (where,))
        ck.note('Script 7 f8 selects member 0xb58 (Script 110) at data +0x%x' % stock[0])

    # --- DTP 36 and thumbnails
    print('-- DTP 36 and 46 thumbnails')
    sec = dtp_with_name(g, CINEMATIC_NAMES_FIRST, 36)
    if not ck.expect(sec is not None, 'PC DTP section 36 not found'):
        return None
    ck.expect(len(sec['data']) == 21984, 'PC DTP 36 size %d != 21984' % len(sec['data']))
    try:
        count, base, ids, names = parse_dtp_names(g, sec)
    except ValueError as exc:
        ck.expect(False, 'PC DTP 36 parse failed: %s' % exc)
        return None
    ck.expect(count == CINEMATIC_COUNT, 'PC DTP 36 count %d != 46' % count)
    ck.expect(base == 0xf90, 'PC DTP 36 record base 0x%x != 0xf90' % base)
    ck.expect(ids == list(range(178, 224)), 'PC DTP 36 ids are not 178..223')
    ck.expect(len(set(names)) == CINEMATIC_COUNT,
              'PC DTP 36 has %d unique names, expected 46' % len(set(names)))
    ck.expect(names and names[0] == CINEMATIC_NAMES_FIRST and names[-1] == CINEMATIC_NAMES_LAST,
              'PC DTP 36 names run %r .. %r' % (names[:1], names[-1:]))
    ck.note('DTP 36: %d entries, ids %d..%d, %s .. %s'
            % (count, ids[0], ids[-1], names[0], names[-1]))

    if big is None:
        ck.expect(False, 'bigfile.000 not found for thumbnails')
        return names
    missing, bad_headers, digests = [], [], []
    for name in names:
        recs = big.find(crc(PC_IMAGE_PREFIX + name + '.raw'))
        if not recs:
            missing.append(name)
            continue
        blob = big.read(recs[0])
        digests.append(hashlib.sha256(blob).hexdigest())
        if len(blob) != CINEMATIC_BLOB:
            bad_headers.append('%s len %d != %d' % (name, len(blob), CINEMATIC_BLOB))
            continue
        try:
            hdr, _px = RI.decode_pc(blob)
        except Exception as exc:
            bad_headers.append('%s: %s' % (name, exc))
            continue
        if (hdr[5], hdr[6], hdr[7], hdr[8], hdr[3]) != (
                CINEMATIC_WIDTH, CINEMATIC_HEIGHT, CINEMATIC_WIDTH * 4, 32, 3):
            bad_headers.append('%s header %r' % (name, hdr[:9]))
    ck.expect(not missing, 'missing PC thumbnails: %s' % missing[:5])
    ck.expect(not bad_headers, 'bad PC thumbnail headers: %s' % bad_headers[:5])
    ck.expect(len(digests) == CINEMATIC_COUNT and len(set(digests)) == CINEMATIC_COUNT,
              'PC thumbnails: %d found / %d distinct, expected 46 / 46'
              % (len(digests), len(set(digests))))
    ck.note('all 46 PC thumbnails are 570x320 !WAR format 3, %d bytes, %d distinct blobs'
            % (CINEMATIC_BLOB, len(set(digests))))
    return names


def check_xbox(ck, xb_dir, pc_names):
    print('== Xbox: %s ==' % xb_dir)
    tu = os.path.join(xb_dir, 'TitleUpdate.000')
    if not ck.expect(os.path.isfile(tu), 'TitleUpdate.000 not found in xbox folder'):
        return
    for fname in ('layer1.000', 'layer2.000', 'TitleUpdate.000'):
        path = os.path.join(xb_dir, fname)
        if not os.path.isfile(path):
            if fname != 'TitleUpdate.000':
                ck.note('%s not present, retail-layer check skipped' % fname)
            continue
        got = archive_records(path, XB_GB, 'be')
        if not ck.expect(got is not None, '%s has no %s' % (fname, XB_GB)):
            continue
        a, recs = got
        raw = cdrm_decode(a.read(recs[0]), 'be')
        g = U.Gb(raw, 'be')
        print('-- Xbox %s generalbank (%d bytes)' % (fname, len(raw)))
        needed = (7, 102, 106, 121, 129, 247)
        missing = [sid for sid in needed if sid not in g.scr]
        if not ck.expect(not missing, 'Xbox %s lacks scripts %s' % (fname, missing)):
            continue
        ck.expect(g.native.get(247) == 'unlockablecinematic',
                  'Xbox %s Script 247 native %r != unlockablecinematic' % (fname, g.native.get(247)))
        ck.expect(g.native.get(129) == 'unlockablemovie',
                  'Xbox %s Script 129 native %r != unlockablemovie' % (fname, g.native.get(129)))
        ck.expect(g.native.get(121) == 'uidialogyesno',
                  'Xbox %s Script 121 native %r != uidialogyesno' % (fname, g.native.get(121)))
        d106 = g.scr[106]['data']
        ck.expect(len(d106) == 13700, 'Xbox %s Script 106 size %d != 13700' % (fname, len(d106)))
        ck.expect(u32(d106, '>', 0x14) == 106, 'Xbox %s Script 106 self id +0x14 != 106' % fname)
        ck.expect(u32(d106, '>', 0x18) == 93, 'Xbox %s Script 106 super +0x18 != 93' % fname)
        ck.expect(len(script_functions(g, 106)) == 13,
                  'Xbox %s Script 106 has %d functions, expected 13'
                  % (fname, len(script_functions(g, 106))))
        mt106 = member_types(g, 106)
        ck.expect('uirenderimage' in mt106 and 'uitext' in mt106 and 'uimenu' in mt106,
                  'Xbox %s Script 106 lacks uitext / uimenu / uirenderimage' % fname)
        ck.expect('uidialogyesno' not in mt106,
                  'Xbox %s Script 106 unexpectedly has uidialogyesno member' % fname)
        ck.expect('uidialogyesno' in member_types(g, 102),
                  'Xbox %s working Script 102 has no uidialogyesno member' % fname)
        f247, f129 = script_functions(g, 247), script_functions(g, 129)
        ck.expect([o for o, _ in f247] == [0x54, 0x70, 0x8c, 0xa8, 0xc4]
                  and [n for _, n in f247] == [0xb54, 0xb55, 0xb57, 0xb58, 0xb59],
                  'Xbox %s Script 247 functions differ' % fname)
        ck.expect([o for o, _ in f129] == [0x54, 0x70, 0x8c, 0xa8, 0xc4, 0xe0, 0xfc]
                  and [n for _, n in f129] == [0xb54, 0xb55, 0xb56, 0xa10, 0xb57, 0xb58, 0xb59],
                  'Xbox %s Script 129 functions differ' % fname)
        ck.expect(dict(f129).get(0x8c) == 0xb56,
                  'Xbox %s unlockablemovie +0x8c is not 0xb56' % fname)
        e106, e102 = script_ext_dests(g, 106), script_ext_dests(g, 102)
        ck.expect(e106.get(247) == {0x54, 0x70, 0xa8},
                  'Xbox %s Script 106 calls unlockablecinematic at %s'
                  % (fname, sorted(hex(x) for x in e106.get(247, ()))))
        ck.expect(129 not in e106 and 121 not in e106,
                  'Xbox %s Script 106 references unlockablemovie or uidialogyesno' % fname)
        ck.expect(e102.get(129) == {0x54, 0x70, 0x8c, 0xe0},
                  'Xbox %s Script 102 calls unlockablemovie at %s'
                  % (fname, sorted(hex(x) for x in e102.get(129, ()))))
        ck.expect(e102.get(121) == {0x1c0},
                  'Xbox %s Script 102 calls uidialogyesno at %s'
                  % (fname, sorted(hex(x) for x in e102.get(121, ()))))
        ck.expect(scripts_referencing(g, 247) == {106},
                  'Xbox %s scripts referencing 247: %s'
                  % (fname, sorted(scripts_referencing(g, 247))))
        ck.expect(scripts_referencing(g, 129) == {102},
                  'Xbox %s scripts referencing 129: %s'
                  % (fname, sorted(scripts_referencing(g, 129))))

        ck.expect(owners_of_member_type(g, 106) == [7],
                  'Xbox %s scripts with member type 106: %s'
                  % (fname, owners_of_member_type(g, 106)))
        if fname == 'TitleUpdate.000':
            off110, off106, word110, word106 = 0xb8c, 0xbdc, 0x10000b8c, 0x10000bdc
        else:
            off110, off106, word110, word106 = 0xaf8, 0xb48, 0x10000af8, 0x10000b48
        m7 = {m[5]: m[4] for m in g.members(7)}
        ck.expect(m7.get(off110) == 110 and m7.get(off106) == 106,
                  'Xbox %s Script 7 members at 0x%x/0x%x are %r/%r'
                  % (fname, off110, off106, m7.get(off110), m7.get(off106)))
        d7 = g.scr[7]['data']
        hits110 = aligned_word_offsets(d7, '>', word110)
        hits106 = aligned_word_offsets(d7, '>', word106)
        ck.expect(len(hits110) == 2 and not hits106,
                  'Xbox %s Script 7 select words: 0x%x at %s, 0x%x at %s'
                  % (fname, word110, [hex(x) for x in hits110], word106,
                     [hex(x) for x in hits106]))

        sec = dtp_with_name(g, CINEMATIC_NAMES_FIRST, 37)
        if not ck.expect(sec is not None, 'Xbox %s DTP section 37 not found' % fname):
            continue
        want_size = 22672 if fname == 'TitleUpdate.000' else 21984
        ck.expect(len(sec['data']) == want_size,
                  'Xbox %s DTP 37 size %d != %d' % (fname, len(sec['data']), want_size))
        try:
            count, base, _ids, names = parse_dtp_names(g, sec)
        except ValueError as exc:
            ck.expect(False, 'Xbox %s DTP 37 parse failed: %s' % (fname, exc))
            continue
        ck.expect(count == CINEMATIC_COUNT and base == 0xf90,
                  'Xbox %s DTP 37 count/base %s/0x%x != 46/0xf90' % (fname, count, base))
        ck.expect(len(set(names)) == CINEMATIC_COUNT and names[:1] == [CINEMATIC_NAMES_FIRST]
                  and names[-1:] == [CINEMATIC_NAMES_LAST],
                  'Xbox %s DTP 37 names differ from the 46 cinematic names' % fname)
        if pc_names is not None:
            ck.expect(names == pc_names, 'Xbox %s DTP 37 names differ from PC DTP 36 names' % fname)
        ck.note('DTP 37: %d names, %s .. %s' % (count, names[0], names[-1]))


def main(argv):
    parser = argparse.ArgumentParser(description='Offline check of the orphaned CINEMATICS gallery (read-only).')
    parser.add_argument('--pc', help='PC game folder (patch.000, bigfile.000)')
    parser.add_argument('--xbox-base', dest='xbox_base',
                        help='Xbox 360 game folder (TitleUpdate.000; layer1.000/layer2.000 optional)')
    args = parser.parse_args(argv)
    pc_dir = settings.setting('game_dir', args.pc, '--pc')
    if not os.path.isdir(pc_dir):
        raise SystemExit('game_dir: no such folder (%s)' % pc_dir)
    xb_dir, xb_why = settings.lookup('xbox_game_dir', args.xbox_base)
    if xb_dir is not None and not os.path.isdir(xb_dir):
        raise SystemExit('xbox_game_dir: no such folder (%s)' % (xb_why, xb_dir))

    ck = Checker()
    print('Cinematics gallery check (offline, read-only)\n')
    pc_names = check_pc(ck, pc_dir)
    if xb_dir is None:
        print('\n== Xbox checks skipped: xbox_game_dir: %s (use --xbox-base DIR) ==' % xb_why)
    else:
        check_xbox(ck, xb_dir, pc_names)

    if ck.bad:
        print('\nRESULT: FAIL (%d failed, %d passed)' % (len(ck.bad), ck.ok))
        return 1
    print('\nRESULT: PASS (%d checks)' % ck.ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
