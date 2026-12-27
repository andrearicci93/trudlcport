# Self-test of 'musconv' (tools/mus_convert.py, scripts/install_dlc.py mus_aux) on a made-up music control file, no game data:
#  1. every field in the order of its type, also where the bytes of a number look like text and the bytes of a name like a
#     number; two splits in a program, one and three layers in a preset; what stands behind the end of a name stays;
#  2. version, sample records and drive letter from the PC file, the length of the tracks from the Xbox stream;
#  3. a file that does not fit the layout is an error, not a guess;
#  4. the installer: the source part 'musconv' is that file, a changed or missing input is named.
# usage: python -I tools/release/test_mus_convert.py   (exit 0 = all checks passed)
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for q in ('scripts', 'tools'): sys.path.insert(0, os.path.join(HERE, '..', '..', q))
import install_dlc as I
import mus_convert as MU

RANGES = b'\x01\x7e\x02\x7f'


def name(text): return (text.encode('ascii') + b'\0\x09\x02 *old*behind*the*end*')[:20]


def program(e, splits):
    split = struct.pack(e + '16I', *[0x41424344 + k for k in range(16)]) + RANGES + struct.pack(e + '9I', *[0x20202020 + k for k in range(9)])
    return name('Rel 1') + struct.pack(e + 'I', splits) + split * splits


def preset(e, index, layers):
    return name('Pre 2') + struct.pack(e + '3I', 0, index, layers) + b''.join(
        struct.pack(e + 'i', -1) + RANGES + struct.pack(e + 'I', k) for k in range(layers))


def mus(e, version, sample, drive, samples):
    """a made-up .mus: every number packed with e, everything else the same in both byte orders"""
    progs, pres = [program(e, 1), program(e, 2)], [preset(e, 0, 1), preset(e, 1, 3)]
    at = 0x40 + 4 * (1 + 2 + 2); body = b''.join(name('Tone %d' % k) + struct.pack(e + '8I', *[sample + 8 * k + j for j in range(8)]) for k in range(2))
    offs = []; pos = at + len(body)
    for p in progs + pres: offs.append(pos); pos += len(p)
    song = b'QSMa' + struct.pack(e + 'I4HI', 600000, 480, 0x0106, 1, 0, 20) + b'\0\xff\xf0;' + drive + b':\\src\\track.x\0' + b'\x31\x05\x4c\0\xff\x44'
    song += bytes(-len(song) % 4); marks_at = pos + len(song); tracks_at = marks_at + 4 * 3
    head = b'Mus!' + struct.pack(e + '15I', pos - 8, 0x40 + 4 * 3, 0, version, 0, 1, 2, 120, tracks_at, 3, marks_at, 2, 2, 2, 0)
    tables = struct.pack(e + '5I', pos, *offs[:2], *offs[2:])
    tail = struct.pack(e + '3I', 5, 0x4142, 9) + struct.pack(e + '22I', 44100, 0, 2, 0, samples, *range(17)) * 2
    return head + tables + body + b''.join(progs + pres) + song + tail


class Arc:
    def __init__(self, files): self.files = files

    def read(self, n, spec): return self.files.get((n, spec))


def main():
    fails = []

    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)

    def error(*a):
        try: MU.convert(*a)
        except (ValueError, struct.error) as e: return str(e)

    x = mus('>', 5, 0x850, b'c', 1000); mul = struct.pack('>4I', 44100, 0, 1000, 6) + bytes(64)
    base = mus('<', 0, 0x100, b'e', 77); want = mus('<', 0, 0x100, b'e', 1024)
    got = MU.convert(x, mul, base)
    check(got == want, 'a made-up .mus: the PC bytes (%s)' % [hex(o) for o in range(0, len(want), 4) if got[o:o + 4] != want[o:o + 4]][:8])
    check(x != want and len(x) == len(want), 'the same size')
    for what, bad in (('another magic', b'mus?' + x[4:]), ('cut', x[:-4]), ('a track too many', x[:0x1c] + struct.pack('>I', 3) + x[0x20:]),
                      ('a program offset outside the file', x[:0x44] + struct.pack('>I', 1 << 20) + x[0x48:])):
        check(error(bad, mul, base), 'not converted: %s (%s)' % (what, error(bad, mul, base)))
    check('another name' in (error(x, mul, base.replace(b'Tone 1', b'Tune 1')) or ''), 'not converted: other samples in the PC file')
    at = MU.layout(x, '>')[1]['presets'][1] + 28
    check('parts' in (error(x[:at] + struct.pack('>I', 1 << 30) + x[at + 4:], mul, base) or ''), 'not converted: a preset with impossibly many layers')
    m = lambda b: hashlib.md5(b).hexdigest()   # noqa: E731
    arcs = {'pack': Arc({('t.mul', 1): mul}), 'bigfile.000': Arc({(MU.pc_name('mus'), 0xffffffff): base})}
    entry = dict(rel='music/t/t.mus', mode='plain', aux=['musconv'], musconv=dict(
        mul=dict(archive='pack', name='t.mul', spec=1, md5=m(mul)), pc=dict(archive='bigfile.000', name=MU.pc_name('mus'), spec=0xffffffff, md5=m(base))))
    b, why = I.conversions(entry, arcs, x)
    check(b == want and I.build_old(entry, x, None, None, b) == x + want, "the installer's source part 'musconv' (%s)" % why)
    entry['musconv']['pc']['md5'] = m(b'other')
    check('different MD5' in (I.conversions(entry, arcs, x)[1] or ''), 'another PC file: named, not used')
    check('missing' in (I.conversions(entry, {'pack': arcs['pack']}, x)[1] or ''), 'no PC archive: named')
    check('musconv' in I.KNOWN_AUX, "this installer knows 'musconv' (an older one stops at the unknown patch source)")
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
