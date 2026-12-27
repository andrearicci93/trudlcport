"""The camera shake DLC 2 brings along: the PC game's camerashakes.drm with the 21st shake of the Xbox DLC pack.

A movement of the player starts a shake by its number (event 11 of the animation's event list, exe 0x5ee940): the exe looks for the number in the list of
camerashakes.drm. pack11 has its own copy of this file with one entry more, number 21 = DTP 26087, and two movements of the DLC 2 player ask for it
(`doppelganger_casual`, event lists 22272 and 24382). The builds have no camerashakes.drm, so the game takes the PC one with 20 entries, does not find the
number and leaves the shake out.

What is made: the PC file of the player's bigfile.000, its list DTP 2548 with the entry {26087, strength, 21} of the Xbox list, and the table 26087 at the
end. Everything else stays as it is.
A shake table has seven channels, each a curve of 128 bytes and three u32, then two u32 and four bytes. The 20 tables both files have prove it on every
run: by this rule each Xbox table must give the PC table.

  python -I tools/camera_shake_add.py fix OUT_DIR [--dlc FOLDER] [--pc FOLDER]       writes OUT_DIR/camerashakes.drm
  python -I tools/camera_shake_add.py verify TREE [--dlc FOLDER] [--pc FOLDER]       TREE/camerashakes.drm is exactly this file (compared unpacked), else exit 1
  python -I tools/camera_shake_add.py selftest                                       the word forms and a made-up list, no game file
--dlc: Xbox DLC packs, --pc: PC game folder; without them `xbox_dlc_dir` and `game_dir` of trudlc.settings.json. Refused: a file with another md5 than KNOWN.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import drm_write as DW
import lang_variants_build as LV
import settings as S
from archive import Archive
from names import crc

FILE = 'camerashakes.drm'
KNOWN = {'PC game': '10520f716cf11b4a89b533d1781f0a74', 'Xbox DLC pack': 'a9646e8fc08ef3a9d06948b78931dbec'}
DTP, LIST_PC, LIST_XBOX, SHAKE = 7, 2548, 2743, 26087                      # section type and numbers
COUNT, ROWS, ROW, GROW = 0xf0, 0x100, 12, 16                               # list: place of the count, of the first entry {u32 DTP, float strength, u32 number}
CHANNELS, CHANNEL, CURVE, TABLE = 7, 0x8c, 0x80, 992                       # shake table: seven channels, each a curve and three u32


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(data).hexdigest()


def table(xbox):
    """a shake table in PC form"""
    out = bytearray(struct.pack('<248I', *struct.unpack('>248I', xbox)))
    for at in range(0, CHANNELS * CHANNEL, CHANNEL): out[at:at + CURVE] = xbox[at:at + CURVE]
    out[-4:] = xbox[-4:]
    return bytes(out)


def tables(drm): return [s for s in drm.sections if s.type == DTP and len(s.data) == TABLE and s.id != SHAKE]


def one(drm, number): return next(s for s in drm.sections if (s.type, s.id) == (DTP, number))


def longer_list(data, reloc, entry):
    """the list with one entry more: a row of 16 bytes behind the last entry, everything behind it moves up"""
    count = struct.unpack_from('<I', data, COUNT)[0]; end = ROWS + ROW * count; rel = R.parse(reloc, 'le')
    if end % GROW or any(data[end:end + GROW]): raise Refuse('the list does not end with an empty row')
    out = bytearray(data[:end] + struct.pack('<IfII', *entry, 0) + data[end:]); struct.pack_into('<I', out, COUNT, count + 1)
    rel.internal = [(at, to + GROW if to >= end else to) for at, to in rel.internal]
    if any(at >= end for at, _ in rel.internal): raise Refuse('a pointer behind the entries')
    return bytes(out), R.write(rel, 'le')


def xbox_entry(xbox):
    """the last entry of the Xbox list"""
    data = one(xbox, LIST_XBOX).data; count = struct.unpack_from('>I', data, COUNT)[0]
    entry = struct.unpack_from('>IfI', data, ROWS + ROW * (count - 1))
    if (entry[0], entry[2]) != (SHAKE, count): raise Refuse('the last entry of the Xbox list is %s' % (entry,))
    return entry


def add(pc_raw, xbox_raw):
    """the finished file, unpacked"""
    pc, xbox = DW.read(pc_raw, 'le'), DW.read(xbox_raw, 'be'); pairs = list(zip(tables(xbox), tables(pc)))
    wrong = [b.id for a, b in pairs if table(a.data) != b.data]
    if len(pairs) != 20 or wrong: raise Refuse('the rule for shake tables does not give the tables %s of the PC game (%d pairs)' % (wrong, len(pairs)))
    shakes, new = one(pc, LIST_PC), one(xbox, SHAKE)
    shakes.data, shakes.reloc = longer_list(shakes.data, shakes.reloc, xbox_entry(xbox))
    pc.sections.append(DW.Section(DTP, SHAKE, table(new.data), b'', new.flags, new.ver, new.spec, new.pad))
    return pc.write('le')


def known(data, where):
    if md5(data) != KNOWN[where]: raise Refuse('%s of the %s is not known, md5 %s' % (FILE, where, md5(data)))
    return data


def inputs(dlc, pc):
    packs = LV.Packages(LV.pack_root(dlc)); pack, records = packs.records(FILE)
    archive = Archive(os.path.join(S.setting('game_dir', pc, '--pc'), 'bigfile.000'), 'le'); entries = archive.find(crc('pc-w\\' + FILE))
    if not records or not entries: raise Refuse('%s is not in the %s' % (FILE, 'bigfile.000' if records else 'Xbox DLC packs'))
    return known(archive.read(entries[0]), 'PC game'), known(packs.archive(pack).read(next(iter(records.values()))), 'Xbox DLC pack')


def fix(out_dir, sources):
    raw = add(*sources); data = DW.cdrm_encode(raw, 'le'); path = os.path.join(out_dir, FILE)
    if os.path.exists(path): raise Refuse('%s is there already' % path)
    if DW.cdrm_decode(data, 'le') != raw: raise Refuse('the packed file does not read back')
    os.makedirs(out_dir, exist_ok=True)
    with open(path, 'wb') as f: f.write(data)
    print('%s: %d bytes, md5 %s' % (path, len(data), md5(data)))
    return 0


def verify(tree, sources):
    with open(os.path.join(tree, FILE), 'rb') as f: have = f.read()
    have, want = DW.cdrm_decode(have, 'le') if have[:4] == b'CDRM' else have, add(*sources)
    at = next((o for o in range(0, max(len(have), len(want)), 4) if have[o:o + 4] != want[o:o + 4]), None)
    print('verify ok: the PC file with shake 21' if at is None else 'verify FAILED: another word at 0x%x of the unpacked file' % at)
    return 0 if at is None else 1


def selftest():
    failed = []

    def check(what, good): failed.extend([] if good else [what]); print('%-4s %s' % ('ok' if good else 'FAIL', what))

    xbox = bytes(k % 251 for k in range(TABLE)); pc = table(xbox)
    check('curves stay, u32 are turned', pc[:CURVE] == xbox[:CURVE] and pc[CURVE:CURVE + 4] == xbox[CURVE:CURVE + 4][::-1] and pc[-4:] == xbox[-4:] and pc[-8:-4] == xbox[-8:-4][::-1])
    data = bytearray(ROWS + 4 * ROW + 32); struct.pack_into('<I', data, COUNT, 4); data[-1] = 7
    out, reloc = longer_list(bytes(data), R.write(R.Reloc([(8, COUNT), (0x20, ROWS + 4 * ROW + 16)]), 'le'), (5, 1.0, 5))
    check('one entry more, what is behind it moves up', struct.unpack_from('<I', out, COUNT)[0] == 5 and struct.unpack_from('<IfI', out, ROWS + 4 * ROW) == (5, 1.0, 5) and out[-1] == 7 and len(out) == len(data) + GROW)
    check('only the pointer behind the entries moves', R.parse(reloc, 'le').internal == [(8, COUNT), (0x20, ROWS + 4 * ROW + 32)])
    data[ROWS + 4 * ROW] = 1
    try: longer_list(bytes(data), b'', (5, 1.0, 5)); stopped = False
    except Refuse: stopped = True
    check('a list without an empty row is refused', stopped)
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def option(argv, key):
    if key not in argv[:-1]: return argv, None
    at = argv.index(key); return argv[:at] + argv[at + 2:], argv[at + 1]


def main(argv):
    if argv == ['selftest']: return selftest()
    argv, dlc = option(argv, '--dlc'); argv, pc = option(argv, '--pc')
    if len(argv) != 2 or argv[0] not in ('fix', 'verify'): print(__doc__); return 2
    try: return dict(fix=fix, verify=verify)[argv[0]](argv[1], inputs(dlc, pc))
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
