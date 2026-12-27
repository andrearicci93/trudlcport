"""emu_slowcam.py IN57.exe NEW.exe [--out FILE]  - unicorn gate of stage 58 `slowcam`: the game's own code of both exes on
the mapped image with made-up cameras, model and renderer.

Part A, the camera time step. The game's own code scales the frame time (0x5da59b .. 0x5da5bb: gt+0x100 = frame * world
scale), then each of the five functions runs from its first instruction to its first call behind the site, and the time
step it hands on is read there. Varied: 8 frame times (30 to 240 fps and slow frames), 12 world scales (1, the shadow
power's 0.3, its ramp 0.671, scales seen in logs down to 0.001, 2), the mask (bit 27 on / off with the other bits on /
off), x87 precision 24 and 64 bit. IN = the model of the retail Xbox code (gt+0x100 * 1/30), NEW = the model of the title
update (gt+0x100 / gt+0x118 * 1/30), both written down here with the Xbox's own single-precision steps. So with the bit
set the time step does not depend on the scale. The shake pool's 0 for gt+0xbb == 6 stays 0. World scale 0 gives what
the title update gives (0 / 0 = no number); the game never sets it (its own player update divides by it too).
Part B, the site alone: eax / ecx / edx / ebx / esi / edi / ebp / esp and the x87 stack depth as in IN, gt unchanged,
count cell + 1 for a scale that is not 1.
Part C, InstanceParams[1]: the stage 28 code from 0x1241a4d to its end with the game's own setter 0x4f4f60 on a made-up
model. Varied: cinematic object (none / byte +0xdd 0 / id -1 / running), drawable and model there or not, model index,
doppelganger flag, mask. IN never writes InstanceParams[1]; NEW writes (1, 0, 0, 0) or 0 with bit 28 and only when the
stage 28 code runs its call; GlobalParams[7] gets the same call with the same vector in both; the function returns with
the same stack and registers; no other byte of the parameter block changes.
Usage (from the repository root): python -I -B work/ws/stage_slowcam/emu_slowcam.py IN57.exe NEW.exe [--out FILE]
Exit 0 = all PASS."""
import itertools
import math
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_CR4, UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
                               UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
                               UC_X86_REG_FPCW, UC_X86_REG_FPSW)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

GT = 0xe7f088
FRAME, SCALE, MODE = GT + 0x100, GT + 0x118, GT + 0xbb
MASK, CELLS = 0x1243000, 0x1243fe0
STACK, HEAP, STOP = 0x10000000, 0x20000000, 0x2000f000
ESP = STACK + 0x8000
CAMERA, SETTINGS, DRAWABLE, MODEL, TABLE, INFO, BLOCK, RENDERER, VTABLE, CINE, TRACKER, PLAYER = (
    HEAP + 0x5000 + 0x400 * k for k in range(12))
SECTIONS = 0xc36f28
THIRTIETH = struct.unpack('>f', bytes.fromhex('3d088889'))[0]                # the title update's 1/30
# name: first instruction, site, first call behind the site, where the time step is on the stack there
CAMERAS = {
    'manager': (0x5f3c70, 0x5f3c79, 0x5f3c9c, 0),
    'LaraCamera': (0x5fe2d0, 0x5fe30a, 0x5fe360, 4),
    'LaraCameraRewrite': (0x602690, 0x6026ca, 0x602720, 4),
    'LaraCombatCamera': (0x604470, 0x6044aa, 0x6044cc, 0x38),
    'shake pool': (0x5f3390, 0x5f339e, 0x5f33da, 0),
}
FRAMES = [1.0, 0.5, 0.25, 0.20833333, 0.125, 0.91254, 2.0, 3.7]
SCALES = [1.0, 0.671, 0.5, 1 / 3, 0.301, 0.3, 0.25, 0.1, 0.01, 0.001, 1.5, 2.0]
MASKS = [0x1ffffffc, 0x17fffffc, 0x8000000, 0]
REGS = dict(eax=UC_X86_REG_EAX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, ebx=UC_X86_REG_EBX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP)
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok and results.count(False) <= 40:
        print(lines[-1])


def single(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def retail(scaled, scale):
    return single(scaled * THIRTIETH)


def title_update(scaled, scale):
    return single(single(scaled / scale) * THIRTIETH)


class Machine:
    def __init__(self, path):
        pe = Pe(path)
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x400000, 0x1000)
        for _, va, n, rp, rs in pe.secs:
            uc.mem_map(va, (n + 0xfff) & ~0xfff, UC_PROT_ALL)
            uc.mem_write(va, pe.d[rp:rp + rs])
        uc.mem_map(STACK, 0x10000)
        uc.mem_map(HEAP, 0x10000)
        uc.reg_write(UC_X86_REG_CR4, uc.reg_read(UC_X86_REG_CR4) | 0x600)
        self.calls = []
        for address in (HEAP + 0x100, 0x4f45c0):
            uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=address, end=address)

    def on_stub(self, uc, address, size, user):
        """HEAP+0x100 = the renderer's "set GlobalParams" (thiscall, 3 arguments); 0x4f45c0 = the model's own preparation"""
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, index, count, vector = struct.unpack('<4I', bytes(uc.mem_read(esp, 16)))
        pop = 0
        if address != 0x4f45c0:
            self.calls.append((index, count, bytes(uc.mem_read(vector, 16)), uc.reg_read(UC_X86_REG_ECX)))
            pop = 12
        uc.reg_write(UC_X86_REG_EAX, 0xdeadbeef)
        uc.reg_write(UC_X86_REG_ECX, 0xdeadbeef)
        uc.reg_write(UC_X86_REG_EDX, 0xdeadbeef)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + pop)
        uc.reg_write(UC_X86_REG_EIP, back)

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def f32(self, va):
        return struct.unpack('<f', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *values))

    def wf(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%df' % len(values), *values))

    def reset(self, mask, precision=0x27f):
        self.uc.mem_write(HEAP, b'\0' * 0x10000)
        self.uc.mem_write(STACK, b'\x5a' * 0x10000)
        self.w32(MASK, mask)
        self.w32(CELLS, 0, 0)
        self.uc.reg_write(UC_X86_REG_FPCW, precision)
        self.uc.reg_write(UC_X86_REG_FPSW, 0)
        for k, reg in enumerate(REGS.values()):
            self.uc.reg_write(reg, 0x11110000 + k)
        self.uc.reg_write(UC_X86_REG_ESP, ESP)
        self.calls = []

    def scale_frame(self, frame, scale):
        """the game's own multiplication of the frame time"""
        self.wf(FRAME, frame)
        self.wf(SCALE, scale)
        self.uc.emu_start(0x5da59b, 0x5da5bb, count=20)

    def run(self, start, stop, count=3000):
        self.uc.emu_start(start, stop, count=count)
        return self.uc.reg_read(UC_X86_REG_EIP) == stop


def camera_setup(m, mask, precision):
    m.reset(mask, precision)
    m.w32(SECTIONS + 4 * 20, SETTINGS)                                       # camera settings 20 = loaded
    m.w32(CAMERA + 0x190, 20)
    m.w32(CAMERA + 0x1d0, 20)
    m.w32(CAMERA + 0x144, 20)
    m.uc.mem_write(0xe80020, b'\0' * 0x4d0)                                  # shake pool: one active slot of 8
    m.w32(0xe80020 + 2 * 0x90, 1)
    m.wf(0xe80020 + 2 * 0x90 + 4, 0.0, 1.0)
    m.uc.mem_write(MODE, b'\0')
    m.uc.reg_write(UC_X86_REG_ECX, CAMERA)
    m.uc.reg_write(UC_X86_REG_ESP, ESP - 4)
    m.w32(ESP - 4, STOP)


def time_step(m, name, frame, scale, mask, precision=0x27f, mode=0):
    start, _, call, slot = CAMERAS[name]
    camera_setup(m, mask, precision)
    m.scale_frame(frame, scale)
    scaled = m.f32(FRAME)
    m.uc.mem_write(MODE, bytes([mode]))
    reached = m.run(start, call)
    return m.f32(m.uc.reg_read(UC_X86_REG_ESP) + slot), scaled, reached


def close(a, b):
    return abs(a - b) <= 3e-7 * max(abs(a), abs(b))


def part_a(machines):
    spread = {}
    for name, frame, scale, mask, precision in itertools.product(CAMERAS, FRAMES, SCALES, MASKS, (0x7f, 0x27f, 0x37f)):
        for who, m in machines:
            got, scaled, reached = time_step(m, name, frame, scale, mask, precision)
            divided = who == 'NEW' and bool(mask & 0x8000000)
            want = (title_update if divided else retail)(scaled, m.f32(SCALE))
            check('A %s %s frame %.4f scale %.4f mask %#x cw %#x' % (who, name, frame, scale, mask, precision),
                  reached and close(got, want), 'got %.9g want %.9g' % (got, want))
            if divided:
                spread.setdefault((name, frame), []).append(got)
    check('A NEW: the time step does not depend on the scale', all(close(min(v), max(v)) or max(v) - min(v) <= 4e-7 * max(v)
                                                                 for v in spread.values()), '%d groups' % len(spread))
    for who, m in machines:
        got, _, reached = time_step(m, 'shake pool', 1.0, 0.3, MASKS[0], mode=6)
        check('A %s shake pool with gt+0xbb = 6: 0' % who, reached and got == 0.0, repr(got))
        got, _, reached = time_step(m, 'LaraCameraRewrite', 1.0, 0.0, MASKS[0])
        check('A %s scale 0' % who, reached and (math.isnan(got) if who == 'NEW' else got == 0.0), repr(got))
    slow = [time_step(m, 'LaraCameraRewrite', 1.0, 0.3, MASKS[0])[0] for _, m in machines]
    check('A shadow power (0.3): the camera of IN is 3.33 times slower', close(slow[1] / slow[0], 1 / 0.3), repr(slow))


def part_b(machines):
    for name, (_, site, _, _) in CAMERAS.items():
        for scale, mask in itertools.product((1.0, 0.3, 2.0), MASKS):
            state = []
            for who, m in machines:
                camera_setup(m, mask, 0x27f)
                m.scale_frame(1.0, scale)
                before = bytes(m.uc.mem_read(GT, 0x400))
                m.uc.ctl_flush_tb()                                          # a translated block of part A ends elsewhere
                m.run(site, site + 6)
                state.append([m.uc.reg_read(r) for r in REGS.values()] + [m.uc.reg_read(UC_X86_REG_ESP),
                                                                        (m.uc.reg_read(UC_X86_REG_FPSW) >> 11) & 7])
                check('B %s %s scale %.1f mask %#x: gt unchanged' % (who, name, scale, mask),
                      bytes(m.uc.mem_read(GT, 0x400)) == before)
                want = int(who == 'NEW' and bool(mask & 0x8000000) and scale != 1.0)
                check('B %s %s scale %.1f mask %#x: count' % (who, name, scale, mask), m.r32(CELLS) == want, str(m.r32(CELLS)))
            check('B %s scale %.1f mask %#x: registers and stacks as IN' % (name, scale, mask), state[0] == state[1], repr(state))


def look_setup(m, mask, cinematic, drawable, model, index, doppelganger):
    m.reset(mask)
    m.w32(0xfadb58, TRACKER)
    m.uc.mem_write(TRACKER + 0x1244 - 0x1000, b'\0')
    m.uc.mem_write(TRACKER + 0x1244, bytes([doppelganger]))
    m.w32(0x123d704, TRACKER)                                                # the meter of stage 2 belongs to this game
    m.wf(0x123d710 + 8, 50.0, 100.0)
    m.w32(0xa1407c, RENDERER)
    m.w32(RENDERER, VTABLE)
    m.w32(VTABLE + 0x84, HEAP + 0x100)
    m.w32(0xe7f1c0, 0 if cinematic == 'none' else CINE)
    m.uc.mem_write(CINE + 0xdd, bytes([cinematic != 'flag 0']))
    m.w32(CINE + 0x2c, 0xffffffff if cinematic == 'id -1' else 7)
    m.w32(PLAYER + 0x244, DRAWABLE if drawable else 0)
    m.w32(DRAWABLE + 4, INFO)
    m.w32(DRAWABLE + 0x10, TABLE)
    m.uc.mem_write(INFO + 0x234, bytes([index]))
    m.w32(TABLE + 4 * index, MODEL if model else 0)
    m.w32(MODEL, 0x849764)                                                   # the game's PCRenderModelInstance
    m.w32(MODEL + 0x18, BLOCK, BLOCK)
    m.uc.mem_write(BLOCK, b'\xcc' * 0x90)


def part_c(machines):
    states = ('none', 'flag 0', 'id -1', 'running')
    masks = [0x1ffffffc, 0xffffffc, 0x10000000, 0]
    cases = itertools.product(states, (True, False), (True, False), (0, 2), (1, 0), masks)
    vectors = {True: struct.pack('<4f', 1, 0, 0, 0), False: b'\0' * 16}
    for cinematic, drawable, model, index, doppelganger, mask in cases:
        tag = 'C cinematic %s drawable %d model %d index %d doppelganger %d mask %#x ' % (
            cinematic, drawable, model, index, doppelganger, mask)
        seen = []
        for who, m in machines:
            look_setup(m, mask, cinematic, drawable, model, index, doppelganger)
            m.w32(ESP - 4, STOP)                                             # the frame of 0x773a70 as at 0x773bea
            m.w32(ESP - 8, 0xe0e0e0e0)
            m.uc.reg_write(UC_X86_REG_EBP, ESP - 8)
            m.uc.reg_write(UC_X86_REG_ESP, ESP - 0x28)
            m.w32(ESP - 0x28, 0xd1d1d1d1, 0x51515151)
            m.uc.reg_write(UC_X86_REG_ESI, PLAYER)
            reached = m.run(0x1241a4d, STOP)
            block = bytes(m.uc.mem_read(BLOCK, 0x90))
            written = who == 'NEW' and bool(mask & 0x10000000) and drawable and model and doppelganger
            want = b'\xcc' * 0x10 + vectors[cinematic == 'running'] + b'\xcc' * 0x70 if written else b'\xcc' * 0x90
            check(tag + who, reached and block == want, block[:0x20].hex())
            check(tag + who + ' count', m.r32(CELLS + 4) == int(bool(written) and cinematic == 'running'))
            seen.append((m.calls, [m.uc.reg_read(REGS[r]) for r in ('ebx', 'esi', 'edi', 'ebp')],
                         m.uc.reg_read(UC_X86_REG_ESP)))
        check(tag + 'GlobalParams[7], registers and stack as IN', seen[0] == seen[1] and len(seen[0][0]) == doppelganger,
              repr(seen))
        check(tag + 'saved registers restored', seen[0][1][1:] == [0x51515151, 0xd1d1d1d1, 0xe0e0e0e0], repr(seen[0][1]))


def main():
    argv = sys.argv[1:]
    out = None
    if '--out' in argv:
        k = argv.index('--out')
        out = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    machines = [('IN', Machine(argv[0])), ('NEW', Machine(argv[1]))]
    part_a(machines)
    part_b(machines)
    part_c(machines)
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
