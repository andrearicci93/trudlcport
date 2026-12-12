"""emu_melee.py IN44.exe NEW.exe  - unicorn gate of stage 45 `melee`: runs the 4 patched places of both exes on the mapped
image and compares the way out, the brain flag, the registers and the answer of slot 13. Masks 0xfffc (stage default),
bit 14 cleared, bit 15 cleared, 0x3ffc (both clear) - a clear bit must give exactly the stage 44 result.
  T-M1  jump table entries 0 / 5 (0x66672c / 0x666740) from the switch: data == 0 -> 0x6663c7 (+0xa4 = 2), data != 0
        -> the default 0x666721 (NEW with bit 14); IN: entry 0 -> 0x6663c7, entry 5 -> 0x6663b8 (the PC's self check)
  T-M2  0x65c9ea -> 0x65c9f4: record+8 bit 2 clear -> brain+0xc |= 1 (NEW with bit 14), else unchanged; eax = record,
        ecx = (short) record+0x1f8, ebx / esi / edi / ebp / esp kept
  T-M3  vtable 0x859160 (thiscall, ret 0x10) with the PC slot 13 replaced by a recorder (answer -1 or 6): -1 + Vaulted
        -> [Vaulted+4] = 5, -1 + RegenerateDeath with a companion -> 6 (NEW with bit 15; companion = the stage 44 lookup
        on a made-up thrall), else the PC answer; self / arguments passed through
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_melee.py IN44.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import emu_death as E                                                     # image, recorders and the made-up thrall

FULL, NO_TM12, NO_TM3, NONE = 0xfffc, 0xbffc, 0x7ffc, 0x3ffc
MASKS = [('full', FULL), ('no bit 14', NO_TM12), ('no bit 15', NO_TM3), ('none (stage 44 mask)', NONE)]
results = E.results


def tm1(img, mask, entry_slot, data):
    img.mask(mask)
    ebp = E.STACK + 0x8000
    img.w32(ebp + 0x14, data)
    entry = img.r32(entry_slot)
    base, out = img.run(entry, {0x6663c7, 0x666721, 0x6663b8}, dict(ebp=ebp, esp=ebp - 0x80), [])
    return out['eip'], E.kept(base, out, ('ebx', 'ecx', 'esi', 'edi', 'ebp', 'esp'))


def tm2(img, mask, flags):
    img.mask(mask)
    img.thrall()
    sd, rec, brain = E.HEAP + 0xf000, E.HEAP + 0xf400, E.HEAP + 0xf800
    img.w32(sd + 0x50, rec)
    img.w32(rec + 8, flags)
    img.uc.mem_write(rec + 0x1f8, struct.pack('<h', -7))
    img.w32(brain + 0xc, 0x10)
    base, out = img.run(0x65c9ea, {0x65c9f4}, dict(esi=sd, edi=brain, ebx=E.INST), [])
    ok = out['eip'] == 0x65c9f4 and out['eax'] == rec and out['ecx'] == 0xfffffff9 and \
        E.kept(base, out, ('ebx', 'esi', 'edi', 'ebp', 'esp'))
    return ok, img.r32(brain + 0xc)


def tm3(img, mask, nxt, pc_answer, companion=True):
    img.mask(mask)
    img.thrall(companion=companion)
    entry = img.r32(0x859160)
    fakes = {0x642f40: ('slot 13', 0x10, pc_answer, 4)}
    base, out = img.run(entry, {E.MAGIC}, dict(esp=E.STACK + 0x8000, ecx=0x5e1f), [E.MAGIC, E.INST, 0, nxt, 0x77], fakes)
    pc = [(c[1], c[2]) for c in img.calls if c[0] == 'slot 13']
    ok = out['eip'] == E.MAGIC and out['esp'] == base['esp'] + 0x14 and E.kept(base, out) and \
        pc == [(0x5e1f, [E.INST, 0, nxt, 0x77])]
    return ok, out['eax'] & 0xffffffff


def main(argv):
    old, new = E.Image(argv[1]), E.Image(argv[2])
    E.check('IN without stage 45 entries, NEW with', old.r32(0x66672c) == 0x6663c7 and new.r32(0x66672c) >= 0x1243000)
    for slot, label, pc_way in ((0x66672c, 'entry 0 (0x15 / 0x8a)', 0x6663c7), (0x666740, 'entry 5 (0xbe)', 0x6663b8)):
        for data in (0, E.HEAP + 0x500):
            for mname, m in MASKS:
                exp = (0x6663c7 if data == 0 else 0x666721) if m & 0x4000 else pc_way
                eip, ok = tm1(new, m, slot, data)
                E.check('T-M1 44 %s data %s [%s] -> %#x' % (label, '0' if not data else 'set', mname, exp),
                        ok and eip == exp, 'eip %#x' % eip)
            eip, ok = tm1(old, FULL, slot, data)
            E.check('T-M1 43 %s data %s -> %#x' % (label, '0' if not data else 'set', pc_way), ok and eip == pc_way, 'eip %#x' % eip)
    for flags, fl in ((0x0, 'record+8 bit 2 clear'), (0x4, 'record+8 bit 2 set'), (0x1000004, 'bits 24 + 2 set')):
        for mname, m in MASKS:
            exp = 0x11 if (m & 0x4000 and not flags & 4) else 0x10
            ok, b = tm2(new, m, flags)
            E.check('T-M2 44 %s [%s] -> brain+0xc %#x' % (fl, mname, exp), ok and b == exp, 'ok %s brain+0xc %#x' % (ok, b))
        ok, b = tm2(old, FULL, flags)
        E.check('T-M2 43 %s -> brain+0xc 0x10' % fl, ok and b == 0x10, 'ok %s brain+0xc %#x' % (ok, b))
    cases = [('Vaulted, PC -1', E.ST_VAULTED, -1, True, 5), ('Vaulted, PC -1, no companion', E.ST_VAULTED, -1, False, 5),
             ('RegenerateDeath, PC -1, companion', E.ST_RD, -1, True, 6),
             ('RegenerateDeath, PC -1, no companion', E.ST_RD, -1, False, -1),
             ('Death, PC -1', E.ST_DEATH, -1, True, -1), ('Fall, PC 6', E.ST_FALL, 6, True, 6),
             ('RegenerateDeath, PC 3', E.ST_RD, 3, True, 3)]
    for label, nxt, pc_answer, comp, tu in cases:
        for mname, m in MASKS:
            exp = tu if m & 0x8000 else pc_answer
            ok, r = tm3(new, m, nxt, pc_answer, comp)
            E.check('T-M3 44 %s [%s] -> %d' % (label, mname, exp), ok and r == exp & 0xffffffff, 'ok %s answer %#x' % (ok, r))
        ok, r = tm3(old, FULL, nxt, pc_answer, comp)
        E.check('T-M3 43 %s -> %d' % (label, pc_answer), ok and r == pc_answer & 0xffffffff, 'ok %s answer %#x' % (ok, r))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
