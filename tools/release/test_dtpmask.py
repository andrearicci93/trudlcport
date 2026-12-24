# Self-test of the 'dtpmask' source (costume-pack DTPs) and of the 'xdrm' guard on made-up DRMs, no game data:
#  1. a DTP whose words mix four byte orders (u32 swapped, u16 halves swapped, kept, the 'swapmix' guess) is found by
#     build_patches_kit.dtpmask_plan and rebuilt word for word by scripts/install_dlc.py dtpmask_aux; a word no form
#     gives (a renumbered id) keeps the guess and is the only difference;
#  2. a section the guess gives entirely is not listed; a damaged mask is refused;
#  3. 'xdrm' without the title update names the missing file.
# usage: python -I tools/release/test_dtpmask.py   (exit 0 = all checks passed)
import os, sys, struct, copy
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_patches_kit as K

I = K.I


def drm(sections, endian):
    """a decompressed DRM: header (version 22, no names), section table, then relocation table + data of each section"""
    e = '>' if endian == 'be' else '<'
    out = bytearray(struct.pack(e + '6i', 22, 0, 0, 0, 0, len(sections)))
    for t, sid, data in sections: out += struct.pack(e + 'iBBHIII', len(data), t, 0, 0, 0, sid, 0xffffffff)
    for t, sid, data in sections: out += data
    return bytes(out)


def main():
    fails = []
    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)
    xv = [0x3f800000, 0x00010002, 0x11223344, 0x55667788, 0x00000007, 0xa1b2c3d4, 0x000004cb, 0x12345678]   # Xbox values
    xb = struct.pack('>%dI' % len(xv), *xv)
    be, h, w, guess = [f.tolist() for f in I.dtp_words(np.frombuffer(xb, '<u4'))]
    # PC words: guess (float), u16 halves, kept, u32 swapped, guess (small), u16 halves, renumbered id (-200), kept
    pv = [guess[0], h[1], w[2], be[3], guess[4], h[5], 0x000004cb - 200, w[7]]
    pc = struct.pack('<%dI' % len(pv), *pv)
    plain = struct.pack('>2I', 0x3f800000, 5)                # a DTP the guess gives entirely
    xraw = drm([(7, 10, xb), (7, 11, plain), (5, 12, b'\0' * 16)], 'be')
    praw = drm([(7, 10, pc), (7, 11, struct.pack('<2I', 0x3f800000, 5)), (5, 12, b'\0' * 16)], 'le')
    q = K.dtpmask_plan(praw, xraw)
    check(q is not None and q['secs'] == [0] and q['words'] == len(xv), 'plan lists the mixed DTP only (%s)' % (q and q['secs']))
    b, why = I.dtpmask_aux(dict(dtpmask=q), xraw)
    got = list(struct.unpack('<%dI' % len(xv), b)) if b else []
    diff = [k for k in range(len(xv)) if got[k] != pv[k]] if got else None
    check(why is None and diff == [6], 'aux rebuilds every word but the renumbered id (differing %s)' % diff)
    check(got and got[6] == guess[6], 'the renumbered id keeps the swapmix guess')
    bad = copy.deepcopy(q); bad['md5'] = '0' * 32
    check(I.dtpmask_aux(dict(dtpmask=bad), xraw)[0] is None, 'a mask with another MD5 is refused')
    short = copy.deepcopy(q); short['secs'] = [0, 1]
    check(I.dtpmask_aux(dict(dtpmask=short), xraw)[0] is None, 'a mask shorter than its sections is refused')
    b, why = I.xdrm_aux(dict(xdrm=dict(archive='TitleUpdate.000', name='xenon-w\\x.drm', spec=0xffffffff, md5='0' * 32)), {})
    check(b is None and 'TitleUpdate.000' in why, "'xdrm' without the title update names it (%s)" % why)
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
