"""emu_hit.py IN47.exe NEW.exe  - unicorn gate of stage 48 `hit` (first built as stage 47 on stage 46; IN may be any
chain exe before the stage, the check names keep "47" for NEW and "46" for IN): runs the 6 patched places of both exes on the mapped
image with a made-up thrall (stage 44 thrall of emu_death.py plus companion hit records) and compares the selected hit
structure, the answer, the redirect call, the knockback factors and the flag argument. Masks 0x7fffc (stage default),
each stage 48 bit cleared alone, and 0xfffc (stage 47 mask) - a clear bit must give exactly the stage 47 result.
  HIT   call targets of 0x623429 (inst = stack slot 7), 0x63b157 (inst = esi), 0x64f338 (inst = [ebp+0x28]) with a
        cdecl frame (&s, msg, D): record of type msg+0x50 (msg+0x6e = 0) -> s = record + 0xc, the redirect 0x613c70
        (a recorder) gets (msg, s), answer 1 -> s = D+0x758; answer = bit 30 of s+0x14. Otherwise the PC selector
        (table for types 0..16, D+0x53c with msg+0x6e). ebx / esi / edi / ebp kept, plain ret.
  KB    0x62092b..0x62094c: (factor [esp+0x54] * F) / divisor with F = record +0x40 (NEW with bit 17) or 3.0;
        0x620971..0x620983: the float argument -F (NEW with bit 17) or -3.0
  KBF   0x620983..0x62098b: argument 3 = the byte [E+0x19] (NEW with bit 18) or 1, argument 4 = 1, ecx = esp+0x30
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_hit.py IN47.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import emu_death as E                                                     # image, recorders and the made-up thrall

FULL, NO_HIT, NO_KB, NO_KBF, NONE = 0x7fffc, 0x6fffc, 0x5fffc, 0x3fffc, 0xfffc
MASKS = [('full', FULL), ('no bit 16', NO_HIT), ('no bit 17', NO_KB), ('no bit 18', NO_KBF), ('none (stage 47 mask)', NONE)]
REDIRECT = 0x613c70
RECS, D, MSG, SCELL, FRAME = E.HEAP + 0x14000, E.HEAP + 0x18000, E.HEAP + 0x1c000, E.HEAP + 0x1d000, E.STACK + 0x9000
BIT30 = 0x40000000
# companion hit records (type, flags of the structure at +0xc (+0x14 there), force +0x40)
RECORDS = [(0, 0x0, 6.0), (21, BIT30, 9.0), (25, 0x0, 18.0)]
results = E.results


class Image(E.Image):
    """E.Image with the redirect 0x613c70 as a recorder that answers like the PC function: 0 when s == 0, else the
    chosen answer (the real one reads msg+0x64 / msg+0x30 and the structure's bytes +0x1c..+0x1e)"""
    redirect_answer = 0

    def _hook(self, uc, address, size, data):
        if address == REDIRECT and address not in self.stop:
            sp = uc.reg_read(E.REGS['esp'])
            args = [self.r32(sp + 4), self.r32(sp + 8)]
            self.calls.append(('redirect', uc.reg_read(E.REGS['ecx']), args, {}))
            uc.reg_write(E.REGS['esp'], sp + 4)
            uc.reg_write(E.REGS['eax'], self.redirect_answer if args[1] else 0)
            uc.reg_write(E.UC_X86_REG_EIP, self.r32(sp))
            return
        E.Image._hook(self, uc, address, size, data)


def setup(img, mask, companion=True, count=None, type_=21, b6e=0):
    img.mask(mask)
    img.thrall(companion=companion)
    for k, (t, flags, force) in enumerate(RECORDS):
        r = RECS + 0xc4 * k
        img.w32(r, t)
        img.w32(r + 0xc + 0x14, flags)
        img.w32(r + 0x40, E.fbits(force))
    if companion:
        img.w32(E.COMP + 0x28, RECS)
        img.w32(E.COMP + 0x2c, len(RECORDS) if count is None else count)
    img.w32(D + 0x50 + 0x14, BIT30)                     # PC table type 0 -> D+0x50, answer 1
    img.w32(D + 0x53c + 0x14, 0)                        # msg+0x6e -> D+0x53c, answer 0
    img.w32(D + 0x758 + 0x14, BIT30)                    # redirect -> D+0x758, answer 1
    img.w32(MSG + 0x50, type_)
    img.uc.mem_write(MSG + 0x6e, bytes([b6e]))
    img.w32(SCELL, 0)
    clear_counters(img)


CNT = 0x1243080                                         # diagnostics counters HIT / KB / KBF


def clear_counters(img):
    img.uc.mem_write(CNT, bytes(12))


def counters(img):
    return tuple(img.r32(CNT + 4 * k) for k in range(3))


def target(img, site):
    return site + 5 + struct.unpack('<i', bytes(img.uc.mem_read(site + 1, 4)))[0]


def sel(img, site, mask, redirect=0, **kw):
    setup(img, mask, **kw)
    regs = dict(esp=E.STACK + 0x8000)
    stack = [E.MAGIC, SCELL, MSG, D]
    if site == 0x623429:
        stack += [0x11, 0x22, 0x33, E.INST]
    elif site == 0x63b157:
        regs['esi'] = E.INST
    else:
        regs['ebp'] = FRAME
        img.w32(FRAME + 0x28, E.INST)
    img.redirect_answer = redirect
    base, out = img.run(target(img, site), {E.MAGIC}, regs, stack)
    red = [c[2] for c in img.calls if c[0] == 'redirect']
    ok = out['eip'] == E.MAGIC and out['esp'] == base['esp'] + 4 and E.kept(base, out)
    return ok, img.r32(SCELL), out['eax'] & 0xff, red, counters(img)


def expect_sel(mask, stage, companion, count, type_, b6e, redirect):
    """(s, answer, redirect args) as the TU (bit 16 on) or the PC selector"""
    rec = None
    if stage and mask & 0x10000 and companion and b6e == 0 and (count is None or count > 0):
        n = len(RECORDS) if count is None else min(count, len(RECORDS))
        for k in range(n):
            if RECORDS[k][0] == type_:
                rec = RECS + 0xc4 * k
                break
    if rec is not None:
        s = rec + 0xc
        red = [[MSG, s]]
        if redirect:
            s = D + 0x758
        flags = BIT30 if s == D + 0x758 else RECORDS[(rec - RECS) // 0xc4][1]
        return s, 1 if flags & BIT30 else 0, red, (1, 0, 0)
    if b6e:
        s = D + 0x53c
    elif type_ == 0:
        s = D + 0x50
    else:
        s = 0                                           # types 18..27 (and 3 / 5 / 7 ...): no structure
    red = [[MSG, s]]
    if redirect and s:
        s = D + 0x758
    flags = {0: 0, D + 0x50: BIT30, D + 0x53c: 0, D + 0x758: BIT30}[s]
    return s, 1 if flags & BIT30 else 0, red, (0, 0, 0)


def kb_mul(img, mask, factor, divisor, **kw):
    setup(img, mask, **kw)
    sp = E.STACK + 0x8000
    img.w32(sp + 0x10, E.fbits(divisor))
    img.w32(sp + 0x54, E.fbits(factor))
    img.w32(FRAME + 8, E.INST)
    img.w32(FRAME + 0xc, MSG)
    base, out = img.run(0x62092b, {0x62094c}, dict(esp=sp, ebp=FRAME), [])
    ok = out['eip'] == 0x62094c and out['esp'] == sp and E.kept(base, out)
    return ok, struct.unpack('<f', bytes(img.uc.mem_read(sp + 0x10, 4)))[0], counters(img)


def kb_neg(img, mask, **kw):
    setup(img, mask, **kw)
    sp = E.STACK + 0x8000
    img.w32(sp + 0x60, 0x6e6e6e6e)
    img.w32(FRAME + 8, E.INST)
    img.w32(FRAME + 0xc, MSG)
    base, out = img.run(0x620971, {0x620983}, dict(esp=sp, ebp=FRAME), [])
    ok = out['eip'] == 0x620983 and out['esp'] == sp and E.kept(base, out) and img.r32(sp + 4) == 0x6e6e6e6e
    return ok, struct.unpack('<f', bytes(img.uc.mem_read(sp, 4)))[0]


def kb_flag(img, mask, flag):
    img.mask(mask)
    clear_counters(img)
    sp = E.STACK + 0x8000                               # = E - 8 at 0x620983
    img.w32(sp + 0x20, 0xa5a5a5a5)
    img.uc.mem_write(sp + 0x21, bytes([flag]))          # E+0x19
    base, out = img.run(0x620983, {0x62098b}, dict(esp=sp, ebp=FRAME), [])
    ok = out['eip'] == 0x62098b and out['esp'] == sp - 8 and out['ecx'] == sp + 0x28 and E.kept(base, out)
    return ok, img.r32(sp - 8), img.r32(sp - 4), counters(img)


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    E.check('IN calls the PC selector at 0x623429, NEW the stage', target(old, 0x623429) == 0x6159a0 and
            target(new, 0x623429) >= 0x1243000)
    cases = [('type 21, record (bit 30)', dict(type_=21)), ('type 25, record (no bit 30)', dict(type_=25)),
             ('type 0, record before the PC table', dict(type_=0)), ('type 18, no record', dict(type_=18)),
             ('type 21, msg+0x6e set', dict(type_=21, b6e=1)), ('type 21, redirect answers 1', dict(type_=21, redirect=1)),
             ('type 18, no record, redirect would answer 1', dict(type_=18, redirect=1)),
             ('type 0, PC table, redirect answers 1', dict(type_=0, companion=False, redirect=1)),
             ('type 0, no companion', dict(type_=0, companion=False)), ('type 21, no companion', dict(type_=21, companion=False)),
             ('type 21, record count 0', dict(type_=21, count=0)), ('type 25, count 2 (record 3 not read)', dict(type_=25, count=2)),
             ('type 21, count 300 (guard: not read)', dict(type_=21, count=300))]
    for site, sname in ((0x623429, 'decision 0x623429'), (0x63b157, 'hit reaction 0x63b157'), (0x64f338, 'launch 0x64f338')):
        for label, kw in cases:
            companion, count = kw.get('companion', True), kw.get('count')
            type_, b6e, redirect = kw.get('type_', 21), kw.get('b6e', 0), kw.get('redirect', 0)
            if count == 300:
                count_eff = 0                           # the guard reads nothing: PC answer
            else:
                count_eff = count
            for mname, m in MASKS:
                exp = expect_sel(m, True, companion, count_eff, type_, b6e, redirect)
                ok, s, r, red, cnt = sel(new, site, m, **kw)
                E.check('HIT 47 %s %s [%s] -> s %#x answer %d counters %s' % (sname, label, mname, exp[0], exp[1], exp[3]),
                        ok and (s, r, red, cnt) == exp, 'ok %s s %#x answer %d redirect %s counters %s' % (ok, s, r, red, cnt))
            exp = expect_sel(FULL, False, companion, count_eff, type_, b6e, redirect)
            ok, s, r, red, cnt = sel(old, site, FULL, **kw)
            E.check('HIT 46 %s %s -> s %#x answer %d' % (sname, label, exp[0], exp[1]), ok and (s, r, red, cnt) == exp,
                    'ok %s s %#x answer %d redirect %s counters %s' % (ok, s, r, red, cnt))
    kb_cases = [('type 21 (record 9.0)', dict(type_=21), 9.0), ('type 25 (record 18.0)', dict(type_=25), 18.0),
                ('type 18 (no record)', dict(type_=18), 3.0), ('type 21, no companion', dict(type_=21, companion=False), 3.0),
                ('type 0 (record 6.0), msg+0x6e set', dict(type_=0, b6e=1), 6.0)]
    for label, kw, force in kb_cases:
        for mname, m in MASKS:
            f = force if m & 0x20000 else 3.0
            c = (0, 1 if (m & 0x20000 and force != 3.0) else 0, 0)
            ok, v, cnt = kb_mul(new, m, 6.0, 2.0, **kw)
            E.check('KB 47 factor %s [%s] -> 6 * %.1f / 2 = %.1f, counters %s' % (label, mname, f, 6.0 * f / 2.0, c),
                    ok and v == E.f32(6.0 * f / 2.0) and cnt == c, 'ok %s value %r counters %s' % (ok, v, cnt))
            ok, v = kb_neg(new, m, **kw)
            E.check('KB 47 second factor %s [%s] -> %.1f' % (label, mname, -f), ok and v == -f, 'ok %s value %r' % (ok, v))
        ok, v, cnt = kb_mul(old, FULL, 6.0, 2.0, **kw)
        E.check('KB 46 factor %s -> 9.0' % label, ok and v == 9.0 and cnt == (0, 0, 0), 'ok %s value %r counters %s' % (ok, v, cnt))
        ok, v = kb_neg(old, FULL, **kw)
        E.check('KB 46 second factor %s -> -3.0' % label, ok and v == -3.0, 'ok %s value %r' % (ok, v))
    for flag in (0, 1, 0x80):
        for mname, m in MASKS:
            a3 = flag if m & 0x40000 else 1
            c = (0, 0, 1 if (m & 0x40000 and flag == 0) else 0)
            ok, v3, v4, cnt = kb_flag(new, m, flag)
            E.check('KBF 47 flag byte %#x [%s] -> argument 3 = %#x, argument 4 = 1, counters %s' % (flag, mname, a3, c),
                    ok and (v3, v4, cnt) == (a3, 1, c), 'ok %s arguments %#x / %#x counters %s' % (ok, v3, v4, cnt))
        ok, v3, v4, cnt = kb_flag(old, FULL, flag)
        E.check('KBF 46 flag byte %#x -> arguments 1 / 1' % flag, ok and (v3, v4, cnt) == (1, 1, (0, 0, 0)),
                'ok %s arguments %#x / %#x counters %s' % (ok, v3, v4, cnt))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
