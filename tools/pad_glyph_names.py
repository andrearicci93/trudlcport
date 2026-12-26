"""Start and Back as pictures in the button prompts, as on the Xbox (locals.bin 5071 / 5072).

A prompt holds a button as one character, U+1800 and up. The Xbox draws the picture its font has for it. The PC game writes the name of the button
instead (0x5a7c20), and for a pad it takes the names from the texts 5061 .. 5076. The PC game itself has the picture in 14 of the 16 names, but a word for
Start and Back: `Press BACK to ...`. This is so in the PC game without the port too, in all six languages. The font has both pictures.

This tool puts the character of the picture into the two names. Everything that shows them changes, in the PC game and in the DLCs. Without a pad the
game shows the name of the key, as before. The file stays laid out as the build writes it, so the installer can make it from the player's tables.

  python -I tools/pad_glyph_names.py fix TREE OUT_DIR        TREE: mods folder of a build; the six changed local/locals.bin_NNN go to OUT_DIR
  python -I tools/pad_glyph_names.py verify BEFORE AFTER     two mods folders: AFTER has exactly this change; exit 1 otherwise
  python -I tools/pad_glyph_names.py selftest                made-up texts, no game file
Refused, and nothing written: a file that is missing or of another language, one of the 14 names that is not its picture, a word for Start or Back that is
not the known one of the language (WORDS), a word that another text shares.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locals as LC

FIRST = 5061                                                               # name of pad button 0; the order: Y X B A LT RT LB RB L3 R3 Start Back up down right left
PICTURES = (0x1801, 0x1800, 0x1802, 0x1803, 0x1805, 0x1807, 0x1804, 0x1806, 0x180c, 0x180d, 0x1810, 0x1811, 0x1808, 0x1809, 0x180b, 0x180a)
START, BACK = 5071, 5072
LANGUAGES = {1: 0, 2: 1, 4: 3, 8: 2, 16: 4, 32: 5}                         # number in the file name: language in the file
WORDS = {0: ('dc00764769e3abb0aa6ad0e932753c2f', 'd5c475525760257afd8e64888eb49909'),     # language: md5 of the word for Start, for Back
         1: ('1b8f900ab35d08a3775c1458beccf20b', '14026dbe032186f4f8d59628a5af61e5'),
         2: ('2ac1edb63b3fabd60c051e538ad00758', 'e23dfa0e8b1059307996c9c79b51b903'),
         3: ('b078ffd28db767c502ac367053f6e0ac', '1dd26f1f1790f0b56d5752fb0fbecef0'),
         4: ('d485ba03f862db50cafaad4193a5c935', '938f3039ece2e657bb8673f9aa591a87'),
         5: ('b078ffd28db767c502ac367053f6e0ac', '1dd26f1f1790f0b56d5752fb0fbecef0')}


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(data).hexdigest()


def picture(number): return chr(PICTURES[number - FIRST]).encode('utf-8')


def rel_of(suffix): return 'local/locals.bin_%03d' % suffix


def check(strings, offsets, words):
    """stops at a table that is not the one the two names are known for"""
    if len(strings) < FIRST + len(PICTURES): raise Refuse('only %d texts, no button names' % len(strings))
    for number in range(FIRST, FIRST + len(PICTURES)):
        if number not in (START, BACK):
            if strings[number] != picture(number): raise Refuse('text %d is not the picture of its button' % number)
            continue
        if strings[number] == picture(number): raise Refuse('text %d is the picture already' % number)
        if md5(strings[number]) != words[number - START]: raise Refuse('text %d is not the known word' % number)
        if picture(number) in strings: raise Refuse('another text is the picture of text %d already' % number)
        start, end = offsets[number], offsets[number] + len(strings[number])
        if sum(start <= o <= end for o in offsets) != 1: raise Refuse('another text shares the word of text %d' % number)


def replaced(raw, number, text):
    """the file with another text at the place of the old one; what stands behind it moves up"""
    _, strings, offsets = LC.parse(raw, 'le'); start = offsets[number]; end = start + len(strings[number])
    moved = [o + len(text) - len(strings[number]) if o > start else o for o in offsets]
    return raw[:8] + struct.pack('<%dI' % len(moved), *moved) + raw[8 + 4 * len(moved):start] + text + raw[end:]


def pictured(raw, language, words=None):
    """a locals.bin of this language with the pictures of Start and Back"""
    found, strings, offsets = LC.parse(raw, 'le')
    if found != language: raise Refuse('language %d, expected %d' % (found, language))
    check(strings, offsets, words or WORDS[language]); out = raw
    for number in (START, BACK): out = replaced(out, number, picture(number))
    return out


def load(tree, suffix):
    path = os.path.join(tree, *rel_of(suffix).split('/'))
    if not os.path.isfile(path): raise Refuse('%s is not there' % path)
    with open(path, 'rb') as f: return f.read()


def planned(tree):
    """{number in the file name: new content}"""
    out = {}
    for suffix, language in LANGUAGES.items():
        raw = load(tree, suffix)
        try: out[suffix] = pictured(raw, language)
        except Refuse as e: raise Refuse('%s: %s' % (rel_of(suffix), e))
    return out


def fix(tree, out_dir):
    for suffix, data in planned(tree).items():
        path = os.path.join(out_dir, *rel_of(suffix).split('/')); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)
        print('%s: md5 %s' % (rel_of(suffix), md5(data)))
    return 0


def difference(want, have):
    """what is wrong in a file, '' when nothing is"""
    if want == have: return ''
    try: texts, theirs = LC.parse(want, 'le')[1], LC.parse(have, 'le')[1]
    except (struct.error, ValueError): return 'not a table of texts'
    if len(texts) != len(theirs): return '%d texts, expected %d' % (len(theirs), len(texts))
    wrong = [i for i, text in enumerate(texts) if text != theirs[i]]
    return 'wrong texts: %s' % ', '.join(map(str, wrong[:10])) if wrong else 'the texts are right, the layout is another one'


def verify(before, after):
    bad = 0
    for suffix, want in planned(before).items():
        wrong = difference(want, load(after, suffix)); bad += bool(wrong)
        print('%-4s %s%s' % ('FAIL' if wrong else 'ok', rel_of(suffix), ': ' + wrong if wrong else ''))
    return 1 if bad else 0


def selftest():
    failed = []; words = (md5(b'begin'), md5(b'return')); size = FIRST + len(PICTURES) + 3

    def expect(what, good): failed.extend([] if good else [what]); print('%-4s %s' % ('ok' if good else 'FAIL', what))

    def table(**changed):
        strings = [b''] + [b'text %d' % i for i in range(1, size)]; strings[7] = b'text 6'      # one text twice: it stands in the file once
        for number in range(FIRST, FIRST + len(PICTURES)): strings[number] = picture(number)
        strings[START], strings[BACK] = b'begin', b'return'
        for number, text in changed.items(): strings[int(number[1:])] = text
        return LC.write_pc(3, strings, [0] + [1] * (size - 1))

    def refused(raw, language=3):
        try: pictured(raw, language, words)
        except Refuse: return True

    raw = table(); done = pictured(raw, 3, words); start, back = picture(START), picture(BACK)
    expect('the two pictures, as the build would write the file', done == table(t5071=start, t5072=back))
    expect('the word of another language is refused', refused(table(t5071=b'other')) and refused(table(t5072=b'other')))
    expect('another picture among the 14 is refused', refused(table(t5063=b'B')))
    expect('a second run is refused', refused(done))
    expect('a word another text shares is refused', refused(table(t12=b'begin')))
    expect('a picture another text has is refused', refused(table(t12=back)))
    expect('another language is refused', refused(raw, 2))
    expect('a table without button names is refused', refused(LC.write_pc(3, [b'', b'one'], [0, 1])))
    expect('a wrong text is found', difference(done, table(t5071=start, t5072=back, t12=b'x')) == 'wrong texts: 12')
    expect('another layout is found', 'layout' in difference(done, done + b'x\0'))
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def main(argv):
    if argv == ['selftest']: return selftest()
    if len(argv) != 3 or argv[0] not in ('fix', 'verify'): print(__doc__); return 2
    try: return dict(fix=fix, verify=verify)[argv[0]](argv[1], argv[2])
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
