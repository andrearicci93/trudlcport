"""Dutch texts of the DLCs: the text file gets the name a Dutch game asks for.

The game sets the specialisation mask 1 << language, the ModLoader asks for <path>_%03d with it (docs/ENGINE.md 18.6, "File name").
Dutch is language 11 on the PC, so it asks for local/locals.bin_2048. The build had the Dutch table as locals.bin_032: that is
language 5, Japanese. A Dutch game found nothing, used its own table and showed "DLC Missie 1 / Unavailable".

  python -I tools/locals_dutch_slot.py fix MODS OUT     OUT/local/locals.bin_2048 = MODS/local/locals.bin_032, byte for byte
  python -I tools/locals_dutch_slot.py check MODS       exit 1 when the table is under the wrong name
  python -I tools/locals_dutch_slot.py selftest         no game files needed
"""
import os
import struct
import sys
import tempfile

OLD, NEW = 'local/locals.bin_032', 'local/locals.bin_2048'
XBOX_DUTCH = 5          # first word of the table: the language number of the Xbox; the PC game does not compare it


def path(root, rel): return os.path.join(root, *rel.split('/'))


def read_table(p):
    with open(p, 'rb') as f: raw = f.read()
    if len(raw) < 8: sys.exit('%s: too short for a text table' % p)
    lang = struct.unpack_from('<I', raw)[0]
    if lang != XBOX_DUTCH: sys.exit('%s: language field %d, expected %d (Dutch)' % (p, lang, XBOX_DUTCH))
    return raw


def fix(mods, out):
    if os.path.exists(path(mods, NEW)): sys.exit('%s is there already' % NEW)
    raw = read_table(path(mods, OLD))
    os.makedirs(os.path.dirname(path(out, NEW)), exist_ok=True)
    with open(path(out, NEW), 'wb') as f: f.write(raw)
    print('%s -> %s, %d bytes' % (OLD, NEW, len(raw)))


def problems(mods):
    bad = []
    if os.path.exists(path(mods, OLD)): bad.append('%s: this name belongs to Japanese' % OLD)
    if not os.path.exists(path(mods, NEW)): bad.append('%s is missing: a Dutch game shows no DLC texts' % NEW)
    return bad


def check(mods):
    bad = problems(mods)
    for line in bad: print('WRONG', line)
    if not bad: read_table(path(mods, NEW)); print('ok', NEW)
    return 1 if bad else 0


def refused(call):
    try: call()
    except SystemExit as e: return bool(e.code)
    return False


def selftest():
    done = []

    def ok(cond, what):
        done.append(bool(cond)); print('%s %s' % ('ok  ' if cond else 'FAIL', what))

    with tempfile.TemporaryDirectory() as tmp:
        mods, out = os.path.join(tmp, 'mods'), os.path.join(tmp, 'out')
        os.makedirs(os.path.join(mods, 'local'))
        table = struct.pack('<2I', XBOX_DUTCH, 1) + b'tekst\0'
        with open(path(mods, OLD), 'wb') as f: f.write(table)
        ok(len(problems(mods)) == 2, 'before: wrong name and missing file are found')
        fix(mods, out)
        with open(path(out, NEW), 'rb') as f: ok(f.read() == table, 'fix: same bytes under the new name')
        ok(os.path.exists(path(mods, OLD)), 'fix: the tree itself is not changed')
        os.replace(path(mods, OLD), path(mods, NEW))
        ok(check(mods) == 0, 'after: check is content')
        ok(refused(lambda: fix(mods, out)), 'fix: refused when the new name is there')
        os.remove(path(mods, NEW))
        with open(path(mods, OLD), 'wb') as f: f.write(struct.pack('<2I', 0, 1))
        ok(refused(lambda: fix(mods, out)), 'fix: a table of another language is refused')
    print('%d of %d' % (sum(done), len(done)))
    return 0 if all(done) else 1


def main(argv):
    if argv[:1] == ['fix'] and len(argv) == 3: return fix(argv[1], argv[2])
    if argv[:1] == ['check'] and len(argv) == 2: return check(argv[1])
    if argv == ['selftest']: return selftest()
    sys.exit(__doc__)


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
