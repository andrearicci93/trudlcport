"""DLC loading screens: the title-update loading script (generalbank section 8:6, "uiloading") for the PC generalbank.

The PC generalbank ships the pre-title-update loading script. Without the title-update version every DLC load shows
the Croft Manor background with base hints: the DLC branch (DLC unit -> level 101 / 102, DLC title and description,
the pictures loading_bg_dlc1 / loading_bg_dlc2) is missing.

What this tool does (only one section of generalbank.drm changes):
  - replaces section 8:6 with the title-update script,
  - appends section 8:20082, the one extra section 8:6 needs (referenced by id),
  - sets the start-list count of 8:6 at +0x11b20 from 182 to 193. The value 182 leaves six base-game loading
    backgrounds black (Mediterranean among them); 193 is the count the title update uses.

Every other section is kept byte for byte, and every external target of the new 8:6 must already be identical in the
base file (checked before writing).

Credit: the script 8:6 port comes from the Tomb Raider: Underworld DLC PC fork of Lukas Kurth
(LukasKurthRocks/tomb-raider-underworld-dlc-pc, MIT, generalbank_pc_build knowledge K20261111-4). The count fix is
from the same knowledge build.

Input: FORK01 is the generalbank built by that fork's generalbank_pc_build (step 01, the script's knowledge build).
This upstream tool does not build FORK01 itself yet; see docs/INVESTIGATION.md, "DLC loading screens".

Usage (from the repository root):
  python -I tools/generalbank_tu_loadscreen.py build BASE.drm FORK01.drm OUT.drm [--base-md5 HEX]
  python -I tools/generalbank_tu_loadscreen.py verify BASE.drm OUT.drm FORK01.drm
      BASE.drm  generalbank.drm of the checkout you install into (decoded or CDRM-encoded, as read by drm_write)
      --base-md5  optional: stop unless the base file has this md5
"""
import sys, os, struct, hashlib, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW
import drm_reloc as R

SECTION_LOAD = (8, 6)
SECTION_DEP = (8, 20082)
SFI_OFF, SFI_OLD, SFI_NEW = 0x11B20, 182, 193


def md5(b):
    return hashlib.md5(bytes(b)).hexdigest()


def load(path):
    raw = open(path, 'rb').read()
    return raw, DW.read(raw, 'le')


def check_inputs(braw, B, F, base_md5):
    if base_md5 and md5(braw) != base_md5:
        sys.exit('base md5 %s != expected %s' % (md5(braw), base_md5))
    bk = [(s.type, s.id) for s in B.sections]
    fk = [(s.type, s.id) for s in F.sections]
    if fk[:len(bk)] != bk:
        sys.exit('section order of the base and of FORK01 differs')
    return bk, fk


def build(base_path, fork_path, out_path, base_md5=None):
    braw, B = load(base_path)
    _, F = load(fork_path)
    bk, fk = check_inputs(braw, B, F, base_md5)
    fs = dict(zip(fk, F.sections))

    s6 = fs[SECTION_LOAD]
    for si, _, _ in R.parse(s6.reloc, 'le').external:
        a, b = B.sections[si], F.sections[si]
        if bytes(a.data) != bytes(b.data) or bytes(a.reloc) != bytes(b.reloc):
            sys.exit('dependency %r of 8:6 differs in the base' % (bk[si],))

    d6 = bytearray(s6.data)
    old = struct.unpack_from('<I', d6, SFI_OFF)[0]
    if old != SFI_OLD:
        sys.exit('start-list count at +0x%x is %d, expected %d' % (SFI_OFF, old, SFI_OLD))
    struct.pack_into('<I', d6, SFI_OFF, SFI_NEW)

    k6 = bk.index(SECTION_LOAD)
    B.sections[k6] = DW.Section(8, 6, bytes(d6), bytes(s6.reloc), s6.flags, s6.ver, s6.spec, s6.pad)
    n0 = fs[SECTION_DEP]
    B.sections.append(DW.Section(n0.type, n0.id, bytes(n0.data), bytes(n0.reloc),
                                 n0.flags, n0.ver, n0.spec, n0.pad))
    out = B.write('le')
    open(out_path, 'wb').write(out)
    print('written %s (%d B, md5 %s)' % (out_path, len(out), md5(out)))
    verify(base_path, out_path, fork_path)


def verify(base_path, out_path, fork_path):
    braw, B = load(base_path)
    _, C = load(out_path)
    _, F = load(fork_path)
    bk = [(s.type, s.id) for s in B.sections]
    ck = [(s.type, s.id) for s in C.sections]
    assert ck == bk + [SECTION_DEP], 'section list: %r' % (ck[-3:],)

    k6 = bk.index(SECTION_LOAD)
    for i, (s, t) in enumerate(zip(B.sections, C.sections)):
        if i == k6:
            continue
        assert (bytes(s.data), bytes(s.reloc), s.flags, s.spec) == \
               (bytes(t.data), bytes(t.reloc), t.flags, t.spec), 'section %r changed' % (ck[i],)

    fs = dict(zip([(s.type, s.id) for s in F.sections], F.sections))
    c6, f6 = C.sections[k6], fs[SECTION_LOAD]
    assert struct.unpack_from('<I', c6.data, SFI_OFF)[0] == SFI_NEW, 'count word'
    diff = [o for o in range(0, len(c6.data), 4) if c6.data[o:o + 4] != f6.data[o:o + 4]]
    assert diff == [SFI_OFF], 'words differing from FORK01: %r' % (diff,)
    assert bytes(c6.reloc) == bytes(f6.reloc), '8:6 relocations'
    print('verify ok: %d sections (base %d + %s), all other sections identical, 8:6 = FORK01 except +0x%x (%d -> %d)'
          % (len(ck), len(bk), SECTION_DEP, SFI_OFF, SFI_OLD, SFI_NEW))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('base'); b.add_argument('fork01'); b.add_argument('out')
    b.add_argument('--base-md5', default=None)
    v = sub.add_parser('verify')
    v.add_argument('base'); v.add_argument('out'); v.add_argument('fork01')
    a = ap.parse_args()
    if a.cmd == 'build':
        build(a.base, a.fork01, a.out, a.base_md5)
    else:
        verify(a.base, a.out, a.fork01)


if __name__ == '__main__':
    main()
