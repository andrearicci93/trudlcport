"""Script 25699 (opening scene of the DLC 2 ceremony room) back to the code of the Xbox: the workaround fix259 out again.

The title update's loading screen script (generalbank script 6) sends message 103 to `dlc2_ceremony_room`, and script 25699 starts the scene on
it. As long as the PC had the older script 6, three words of 25699 were changed so that the script starts the scene by itself (fix259 variant b,
work/ws/analysis_uiloading/REPORT.md section 3). Since B320 the message is there. With both the game crashes when the room is entered from
`dlc2_hall_machine_ceremony` before the scene has played.

Rule: a word of script code is one u32, so the PC word is the Xbox word in the other byte order. The words come from the user's own Xbox DLC file.
Before a word is written, the word in front of it and the word behind it must already be the Xbox words by the same rule, and the word itself must be
the one of the workaround (WORDS). Anything else is reported and left.

  python -I tools/start_scene_restore.py scan TREE [--dlc FOLDER]             nothing is written; exit 1 when a word of the workaround is there
  python -I tools/start_scene_restore.py fix TREE OUT_DIR [--dlc FOLDER]      changed DRMs go to OUT_DIR/<same path>, each read back; TREE is not written
  python -I tools/start_scene_restore.py selftest                             made-up sections, no game file
TREE: mods folder of converted PC DRMs; --dlc: folder with the Xbox DLC packs, without it `xbox_dlc_dir` of trudlc.settings.json.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import convert_dlc as CD
import drm_write as DW

SCRIPT, NUMBER = 8, 25699
WORDS = {0x9e0: 0x64000021, 0xa60: 0x04000001, 0xa64: 0x7d000000}          # place in the section: the word of the workaround
CHECKED = (0x9dc, 0x9e4, 0xa5c, 0xa68)                                     # neighbours that must be the Xbox words


class Fail(Exception):
    pass


def word(data, at, order): return struct.unpack_from(order + 'I', data, at)[0]


def restore(pc, xbox):
    """(new section or None when nothing is to do, number of words); Fail when the section is neither the workaround nor the Xbox code"""
    if len(pc) != len(xbox) or len(pc) < max(CHECKED) + 4: raise Fail('%d bytes, on the Xbox %d' % (len(pc), len(xbox)))
    other = [hex(o) for o in CHECKED if word(pc, o, '<') != word(xbox, o, '>')]
    if other: raise Fail('other code at %s' % ', '.join(other))
    todo = [o for o in WORDS if word(pc, o, '<') != word(xbox, o, '>')]
    strange = [hex(o) for o in todo if word(pc, o, '<') != WORDS[o]]
    if strange: raise Fail('a word of neither at %s' % ', '.join(strange))
    if not todo: return None, 0
    out = bytearray(pc)
    for o in todo: struct.pack_into('<I', out, o, word(xbox, o, '>'))
    return bytes(out), len(todo)


def packs(dlc):
    """the Xbox DLC packs, opened, in the order the converter searches them"""
    if not dlc:
        import settings                     # a checkout without scripts/set_root.sh: the folder of trudlc.settings.json
        found = [CD.Archive(p, 'be') for p in CD.search_order() if os.path.isfile(p)]; dlc = settings.setting('xbox_dlc_dir', None, '--dlc', required=False)
        if found or not dlc: return found
    order = ['pack%d.000' % n for n in (11, 10, 20, 2, 1)]
    here = {name.lower(): os.path.join(folder, name) for folder, _, names in os.walk(dlc) for name in names}
    return [CD.Archive(here[n], 'be') for n in order if n in here]


def xbox_drm(rel, archives):
    """the Xbox original of a DRM of the tree"""
    name = CD.crc('xenon-w\\' + rel.replace('/', '\\'))
    for a in archives:
        for entry in a.find(name):
            if entry['spec'] == 0xffffffff: return DW.read(a.read(entry), 'be')
    raise Fail('no Xbox original in the packs')


def drms(tree):
    for folder, _, names in os.walk(tree):
        for name in sorted(names):
            if name.lower().endswith('.drm'): yield os.path.relpath(os.path.join(folder, name), tree).replace(os.sep, '/')


def of_script(drm): return [s for s in drm.sections if (s.type, s.id) == (SCRIPT, NUMBER)]


def write(raw, drm, changed, dst):
    """the DRM to dst; its other sections must come back unchanged"""
    out = drm.write('le')
    if raw[:4] in (b'CDRM', b'MRDC'): out = DW.cdrm_encode(out, 'le')
    before, after = DW.read(raw, 'le').sections, DW.read(out, 'le').sections
    diff = {k for k, (a, b) in enumerate(zip(before, after)) if (a.type, a.id, a.data, a.reloc) != (b.type, b.id, b.data, b.reloc)}
    if len(before) != len(after) or diff != changed: raise Fail('read-back: sections %s changed' % sorted(diff))
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, 'wb') as f: f.write(out)
    return hashlib.md5(out).hexdigest()


def run(tree, out_dir, dlc):
    seen = found = bad = 0; archives = packs(dlc)
    if not archives: print('no Xbox DLC packs: name their folder with --dlc'); return 1
    for rel in drms(tree):
        with open(os.path.join(tree, *rel.split('/')), 'rb') as f: raw = f.read()
        if raw[:4] not in (b'CDRM', b'MRDC'): continue
        drm = DW.read(raw, 'le'); mine = of_script(drm)
        if not mine: continue
        seen += 1; changed, count = set(), 0
        try:
            xbox = of_script(xbox_drm(rel, archives))
            if len(xbox) != 1: raise Fail('%d copies of the script in the Xbox file' % len(xbox))
            for s in mine:
                new, n = restore(s.data, xbox[0].data); count += n
                if new: s.data = new; changed.add(drm.sections.index(s))
            text = '%d words of the workaround' % count if count else 'the code of the Xbox'
            if count and out_dir: text += ' -> Xbox, md5 %s' % write(raw, drm, changed, os.path.join(out_dir, *rel.split('/')))
        except Fail as e: bad += 1; text = 'left as it is: %s' % e
        found += bool(count); print('%s: %s' % (rel, text), flush=True)
    print('script %d in %d files, workaround in %d, not judged %d' % (NUMBER, seen, found, bad))
    return 1 if bad or not seen or (found and not out_dir) else 0


def selftest():
    ok = []

    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))

    def refused(pc, xbox):
        try: restore(pc, xbox)
        except Fail as e: return str(e)
    n = 0xa70 // 4; xbox = struct.pack('>%dI' % n, *(0x01000000 + 7 * k for k in range(n))); good = struct.pack('<%dI' % n, *(0x01000000 + 7 * k for k in range(n)))
    old = bytearray(good)
    for o, w in WORDS.items(): struct.pack_into('<I', old, o, w)
    check('the three words of the workaround become the Xbox words, nothing else changes', restore(bytes(old), xbox) == (good, 3))
    check('the Xbox code stays', restore(good, xbox) == (None, 0))
    half = bytearray(good); struct.pack_into('<I', half, 0xa60, WORDS[0xa60]); check('one word alone', restore(bytes(half), xbox) == (good, 1))
    strange = bytearray(old); struct.pack_into('<I', strange, 0x9e0, 5); check('a word of neither is refused', '0x9e0' in (refused(bytes(strange), xbox) or ''))
    moved = bytearray(old); struct.pack_into('<I', moved, 0xa68, 5); check('other code next to it is refused', '0xa68' in (refused(bytes(moved), xbox) or ''))
    check('another size is refused', refused(good + bytes(4), xbox))
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    a = list(a); dlc = None
    if '--dlc' in a: i = a.index('--dlc'); dlc = a[i + 1]; del a[i:i + 2]
    if a == ['selftest']: return selftest()
    if len(a) not in (2, 3) or a[0] not in ('scan', 'fix') or (a[0] == 'fix') != (len(a) == 3): print(__doc__); return 2
    if a[0] == 'fix' and os.path.abspath(a[1]) == os.path.abspath(a[2]): print('OUT_DIR must be another folder'); return 2
    return run(a[1], a[2] if a[0] == 'fix' else None, dlc)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
