"""The texts of the DLC mission screen as on the Xbox: look of the text elements (script 104) and the descriptions themselves (locals.bin 456 / 457).

The title update gave the description of a DLC a text element that is 12 units wide and breaks its lines itself, and a light blue title. The PC script 104
has the element from before the title update: one line without an end. The build worked around it: line breaks every 45 to 52 characters in the two
texts (tools/locals_wrap_desc.py), and the descriptions of all six slots moved down so that they do not cover the title. With both the text stands lower
than on the Xbox, and its lines are broken at other places.

This tool takes both back and brings the title update's own values, read from the player's TitleUpdate.000:
  script 104      the fields of WORDS in the text elements; TU script 134 has the same elements 12 bytes further on
  locals.bin_NNN  text 456 = the title update's 459, 457 = its 460, in each of the six languages; only spaces and line breaks change. The
                  file is written as the build writes it (equal texts once, text 5211 at the end), so the installer can make it from the player's tables
Texts and look belong together: the texts without the look are one line across the whole screen.

  python -I tools/mission_text_style.py fix TREE OUT_DIR [--tu FILE]        TREE: mods folder of a build; the seven changed files go to OUT_DIR
  python -I tools/mission_text_style.py verify BEFORE AFTER [--tu FILE]     two mods folders: AFTER has exactly these changes; exit 1 otherwise
  python -I tools/mission_text_style.py selftest                            made-up texts, no game file
--tu: TitleUpdate.000, without it the one in `xbox_game_dir` of trudlc.settings.json. Refused: a script 104 with another md5 than KNOWN, a word or a text that
is not the expected one.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlc_screen_panel as P
import drm_write as DW
import locals as LC
import settings as S
from archive import Archive
from names import crc

SCRIPT, SCREEN, SCREEN_TU, SHIFT = 8, 104, 134, 12                         # SHIFT: the elements of the TU script stand this much further on
KNOWN = {'3a76dac33994e92fe5100e6dd6d6aea8': 'since build step B296_tailoring',                                          # data + relocations
         '41cb996e97f35ddb8dd8c24dc962c551': 'the same with the dark box of tools/dlc_screen_panel.py'}
TITLES, DLC_TEXTS, OTHER_TEXTS = (0x0cc, 0x0e4), (0x0d8, 0x0f0), (0x108, 0x120, 0x138, 0x150)     # elements by their place in the script object
LOWER = {0x1c: 0xc039999a, 0x28: 0xc039999a}                               # y -2.9, the workaround
WORDS = {**{e: {0x4c: 0xffc0c0c0} for e in TITLES},                        # element: {field: word before}; colour
         **{e: {**LOWER, 0x18: 0x41000000, 0x24: 0x41000000, 0x34: 0x3f800000, 0x6c: 0, 0x74: 8} for e in DLC_TEXTS},     # y, x, width, own breaks, anchor
         **{e: LOWER for e in OTHER_TEXTS}}
FLAG = 0x6c                                                                # one byte, not a word
TEXTS = {456: 459, 457: 460}                                               # text of the PC: text of the title update
LATE = (5211, 1326)                                                        # text the build appends at the end of the file, and its place in the title update
FILES = ['local/locals.bin_%03d' % n for n in (1, 2, 4, 8, 16, 32)]
BANK = 'generalbank.drm'


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(data).hexdigest()


def script(sections, number): return next(s for s in sections if (s.type, s.id) == (SCRIPT, number))


def fields(section, endian, shift):
    """{(element, field): place of the word}"""
    walk = P.Sc(section.data, section.reloc, endian); at = {m['off']: walk.init_data(m) for m in walk.members()}
    return {(e, f): at[e + shift] + f for e, words in WORDS.items() for f in words}


def look(raw, tu):
    """the generalbank (raw) with the title update's text elements in script 104"""
    drm = DW.read(raw, 'le'); screen, xbox = script(drm.sections, SCREEN), script(tu.sections, SCREEN_TU); found = md5(screen.data + screen.reloc)
    if found not in KNOWN: raise Refuse('script %d is not known, md5 %s' % (SCREEN, found))
    out = bytearray(screen.data); theirs = fields(xbox, 'be', SHIFT)
    for (e, f), at in fields(screen, 'le', 0).items():
        have = struct.unpack_from('<I', out, at)[0]
        if have != WORDS[e][f]: raise Refuse('script %d element 0x%x +0x%x is 0x%08x, expected 0x%08x' % (SCREEN, e, f, have, WORDS[e][f]))
        word = xbox.data[theirs[e, f]:theirs[e, f] + 4]; out[at:at + 4] = word if f == FLAG else word[::-1]
    screen.data = bytes(out)
    return drm.write('le')


def words_of(text): return text.split()


def written(language, strings, offsets, late, before_late):
    """the file as the build writes it: equal texts once, then the text `late` at the end, where it stood as before_late when the rest was written"""
    out = bytearray(LC.write_pc(language, [*strings[:late], before_late, *strings[late + 1:]], offsets))
    struct.pack_into('<I', out, 8 + 4 * late, len(out))
    return bytes(out + strings[late] + b'\0')


def texts(raw, theirs, late=LATE):
    """a locals.bin of the build with the two descriptions of the title update"""
    language, ours, offsets = LC.parse(raw, 'le')
    if language not in theirs: raise Refuse('language %d is not in the title update' % language)
    tu = theirs[language]; layout = (offsets, late[0], tu[late[1]])
    if written(language, ours, *layout) != raw: raise Refuse('locals.bin of language %d is not laid out as the build writes it' % language)
    for pc, xbox in TEXTS.items():
        if words_of(ours[pc]) != words_of(tu[xbox]): raise Refuse('text %d of language %d has other words than the title update' % (pc, language))
        ours[pc] = tu[xbox]
    return written(language, ours, *layout)


def title_update(path):
    path = path or os.path.join(S.setting('xbox_game_dir', None, '--tu'), 'TitleUpdate.000'); archive = Archive(path, 'be')
    found = {name: [archive.read(e) for e in archive.find(crc('xenon-w\\' + name))] for name in ('generalbank.drm', 'local\\locals.bin')}
    if not all(found.values()): raise Refuse('no generalbank.drm or locals.bin in %s' % path)
    return DW.read(found['generalbank.drm'][0], 'be'), {parsed[0]: parsed[1] for parsed in (LC.parse(b, 'be') for b in found['local\\locals.bin'])}


def load(tree, rel):
    path = os.path.join(tree, *rel.split('/'))
    if not os.path.isfile(path): raise Refuse('%s is not there' % path)
    with open(path, 'rb') as f: return f.read()


def unpacked(data): return DW.cdrm_decode(data, 'le') if data[:4] == b'CDRM' else data


def planned(tree, tu):
    """{file: new content}, the DRM unpacked"""
    bank, theirs = title_update(tu)
    return {BANK: look(unpacked(load(tree, BANK)), bank), **{rel: texts(load(tree, rel), theirs) for rel in FILES}}


def fix(tree, out_dir, tu):
    files = planned(tree, tu)
    if load(tree, BANK)[:4] == b'CDRM':
        packed = DW.cdrm_encode(files[BANK], 'le')
        if unpacked(packed) != files[BANK]: raise Refuse('%s does not read back' % BANK)
        files[BANK] = packed
    for rel, data in files.items():
        path = os.path.join(out_dir, *rel.split('/')); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)
        print('%s: md5 %s' % (rel, md5(data)))
    return 0


def verify(before, after, tu):
    bad = 0
    for rel, want in planned(before, tu).items():
        have = unpacked(load(after, rel)); at = next((o for o in range(0, max(len(want), len(have)), 4) if want[o:o + 4] != have[o:o + 4]), None)
        bad += at is not None; print('%-4s %s%s' % ('ok' if at is None else 'FAIL', rel, '' if at is None else ': another word at 0x%x' % at))
    return 1 if bad else 0


def selftest():
    failed = []

    def check(what, good): failed.extend([] if good else [what]); print('%-4s %s' % ('ok' if good else 'FAIL', what))

    late = (459, 0)                                                        # the made-up tables: text 459 at the end, text 0 of the title update

    def table(first, second): return written(3, [b'', *[b'x%d' % i for i in range(1, 456)], first, second, b'a long\ntext', b'late'], [0] + [1] * 459, late[0], b'no text')

    def refused(raw, theirs):
        try: texts(raw, theirs, late)
        except Refuse: return True

    theirs = {3: [b'no text', *[b''] * 458, b'a long\ntext', b'one\ntwo ']}; raw = table(b'a\nlong text', b'one two'); done = texts(raw, theirs, late)
    check('the texts of the title update, everything else as before', LC.parse(done, 'le')[1] == [*LC.parse(raw, 'le')[1][:456], b'a long\ntext', b'one\ntwo ', b'a long\ntext', b'late'])
    check('the file is the one the build would write', done == table(b'a long\ntext', b'one\ntwo '))
    check('equal texts stand in the file once', done.count(b'a long\ntext\0') == 1)
    check('other words are refused', refused(table(b'a\nlong word', b'one two'), theirs))
    check('another layout is refused', refused(raw + b'x\0', theirs))
    check('a language the title update has not is refused', refused(raw, {4: theirs[3]}))
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def main(argv):
    if argv == ['selftest']: return selftest()
    tu = None
    if '--tu' in argv[:-1]: at = argv.index('--tu'); tu = argv[at + 1]; argv = argv[:at] + argv[at + 2:]
    if len(argv) != 3 or argv[0] not in ('fix', 'verify'): print(__doc__); return 2
    try: return dict(fix=fix, verify=verify)[argv[0]](argv[1], argv[2], tu)
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
