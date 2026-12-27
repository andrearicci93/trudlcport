"""The two DLC 2 sound streams the builds do not have: named by a script, there in the Xbox DLC pack, never converted.

Script 26727 (sounds of the machine room, in 10 DLC 2 DRMs) plays
  event_triggered/reveals/dlc2_machine_room_second_bridge_reveal   variable +0x0c, function 2, called by script 22895 (dlc2_machine_room)
  music/l7_valhalla_2/entering_hellheim(1)                         variable +0x30, function 11, called by scripts 22751, 26731, 26823
Both records are in pack11 without a name in the Xbox file list, so the media step passed them by (docs/data/dlc_names_extra.txt names them).
The other streams of the script are in the tree.

Conversion as for every other stream: the PC container of tools/music_convert.py, the sound of tools/mul_audio_nch.py (needs ffmpeg with its
XMA decoder). The Xbox record must have the md5 of STREAMS, another one is refused.

  python -I tools/dlc_streams_add.py scan TREE [--dlc FOLDER]      every stream the DRMs of TREE name that is in the Xbox DLC packs but not in
                                                                   TREE; exit 1 when there is one
  python -I tools/dlc_streams_add.py fix OUT_DIR [--dlc FOLDER]    writes the two files below OUT_DIR (a mods folder); a file is never replaced
  python -I tools/dlc_streams_add.py verify TREE [--dlc FOLDER]    makes both again and compares byte for byte, exit 1 at any difference. The
                                                                   sound bytes depend on the ffmpeg: run it on the PC that made the files
  python -I tools/dlc_streams_add.py selftest                      made-up streams, no game file, no ffmpeg
TREE: mods folder of converted PC DRMs; --dlc: folder with the Xbox DLC packs, without it `xbox_dlc_dir` of trudlc.settings.json.
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW
import lang_variants_build as LV
import mul_audio_nch as MN

FOLDER = 'audio/streams/'
STREAMS = {                                                                # file: md5 of the Xbox record
    FOLDER + 'event_triggered/reveals/dlc2_machine_room_second_bridge_reveal.mul': 'c01bb4c94dda2c1d8a59624468ee1f18',
    FOLDER + 'music/l7_valhalla_2/entering_hellheim(1).mul': '19da9ba52dc3d5f3939172520cc5de89',
}
NEUTRAL = 0xffffffff                                                       # the record for every language
NAME = re.compile(rb'[ -~]*\\[ -~]+')                                      # a text with a folder in it


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(data).hexdigest()


def in_tree(tree, rel): return os.path.join(tree, *rel.split('/'))


def xbox_record(packs, rel):
    pack, records = packs.records(rel)
    if NEUTRAL not in records: raise Refuse('%s: not in the Xbox DLC packs' % rel)
    data = packs.archive(pack).read(records[NEUTRAL])
    if md5(data) != STREAMS[rel]: raise Refuse('%s: another Xbox record, md5 %s' % (rel, md5(data)))
    return data


def convert(rel, xbox): return MN.swap(xbox, LV.stub_of(rel, xbox))[0]


def write_new(files, out_dir):
    """all files or none: one that is there already stops before the first is written"""
    there = [rel for rel in files if os.path.exists(in_tree(out_dir, rel))]
    if there: raise Refuse('there already: %s' % ', '.join(there))
    for rel, data in files.items():
        path = in_tree(out_dir, rel); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)


def fix(out_dir, packs):
    files = {rel: convert(rel, xbox_record(packs, rel)) for rel in STREAMS}
    write_new(files, out_dir)
    for rel, data in files.items(): print('%s: %d bytes, md5 %s' % (rel, len(data), md5(data)))
    return 0


def difference(have, ours):
    """None when equal, else where the file of a tree is different from the one made here"""
    if have == ours: return None
    if len(have) != len(ours): return '%d bytes, expected %d' % (len(have), len(ours))
    at = [i for i in range(0, len(ours), 4) if have[i:i + 4] != ours[i:i + 4]]
    try: inside = LV.container_md5(have) == LV.container_md5(ours)
    except Exception: inside = False                                       # a damaged block header can stop the reader anywhere
    return '%d words differ, the first at 0x%x%s' % (len(at), at[0], ', all in the sound data (another ffmpeg?)' if inside else ', outside the sound data')


def verify(tree, packs):
    bad = 0
    for rel in STREAMS:
        text = 'missing'
        if os.path.isfile(in_tree(tree, rel)):
            with open(in_tree(tree, rel), 'rb') as f: text = difference(f.read(), convert(rel, xbox_record(packs, rel)))
        bad += text is not None; print('%-4s %s: %s' % ('FAIL' if text else 'ok', rel, text or 'equal'))
    return 1 if bad else 0


def drms(tree):
    for folder, _, names in os.walk(tree):
        for name in sorted(names):
            if name.lower().endswith('.drm'): yield os.path.join(folder, name)


def names_in(data):
    """the stream files the texts of a DRM section may name, as paths of the tree"""
    return {FOLDER + m.decode('ascii').replace('\\', '/').lower() + '.mul' for m in NAME.findall(data)}


def scan(tree, packs):
    users = {}
    for path in drms(tree):
        with open(path, 'rb') as f: raw = f.read()
        for section in DW.read(raw, 'le').sections:
            for rel in names_in(section.data): users.setdefault(rel, set()).add('%s %d:%d' % (os.path.basename(path), section.type, section.id))
    there = sorted(rel for rel in users if packs.records(rel)[0])
    missing = [rel for rel in there if not os.path.isfile(in_tree(tree, rel))]
    for rel in missing: print('missing: %s, named in %s' % (rel, ', '.join(sorted(users[rel]))))
    print('%d streams of the Xbox DLC packs named in the DRMs, %d not in the tree' % (len(there), len(missing)))
    return 1 if missing or not there else 0


def selftest():
    import tempfile
    failed = []

    def check(what, good): failed.extend([] if good else [what]); print('%-4s %s' % ('ok' if good else 'FAIL', what))

    check('a text with a folder is a stream name, one without is none',
          names_in(b'\0\1music\\a\\B(1)\0word\0') == {FOLDER + 'music/a/b(1).mul'})
    stream = MN._stub(1, 4, 2)
    check('equal files have no difference', difference(stream, stream) is None)
    check('a shorter file is found', 'expected' in difference(stream[:-4], stream))
    sound, head = bytearray(stream), bytearray(stream)
    sound[MN.HEADER_SIZE + 32 + 8] ^= 1; head[8] ^= 1
    check('a wrong word in the sound is found', 'all in the sound' in difference(bytes(sound), stream))
    check('a wrong word in the head is found', 'outside' in difference(bytes(head), stream))
    with tempfile.TemporaryDirectory() as folder:
        write_new({'a/x.mul': b'1'}, folder)
        try: write_new({'a/y.mul': b'2', 'a/x.mul': b'3'}, folder); stopped = False
        except Refuse: stopped = True
        check('a file that is there stops, nothing is written', stopped and os.listdir(os.path.join(folder, 'a')) == ['x.mul'])
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def main(argv):
    if argv == ['selftest']: return selftest()
    dlc = None
    if '--dlc' in argv[:-1]: at = argv.index('--dlc'); dlc = argv[at + 1]; argv = argv[:at] + argv[at + 2:]
    if len(argv) != 2 or argv[0] not in ('scan', 'fix', 'verify'): print(__doc__); return 2
    try: return dict(scan=scan, fix=fix, verify=verify)[argv[0]](argv[1], LV.Packages(LV.pack_root(dlc)))
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
