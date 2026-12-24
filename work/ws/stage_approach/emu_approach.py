"""emu_approach.py IN55.exe NEW.exe  - unicorn gate of stage 56 `approach`: runs the game's own function 0x647080 of both exes.

Only the position setter 0x60f680 is replaced (it takes the new position). Per case: enemy, target, step, stop distance, t =
frame time in 1/30 s.
  30 fps   random cases: IN and NEW give the same position bit for bit
  speed    far from the target, 30 .. 165 fps: NEW moves step * 30 units per second at every rate, IN step * fps
  limit    random cases with t < 1: NEW never moves further than step * t or than what is left to the stop distance, and the
           move is exactly the smaller of both; IN goes past the stop distance in some
  slow     t > 1 (below 30 fps): the same rule
  stack    the x87 stack is empty at every return
Exit 0 = all PASS."""
import math
import random
import struct
import sys

from unicorn import UC_ARCH_X86, UC_MODE_32, Uc
from unicorn.x86_const import UC_X86_REG_CR0, UC_X86_REG_CR4, UC_X86_REG_ESP, UC_X86_REG_FPCW, UC_X86_REG_FPSW, UC_X86_REG_FPTAG

IB, FUNCTION, SETTER = 0x400000, 0x647080, 0x60f680
MEM, STACK, RET = 0x20000000, 0x30000000, 0x40000000
INST, TARGET, SLOT, NODE, BRAIN = MEM, MEM + 0x800, MEM + 0x900, MEM + 0x1000, MEM + 0x2000
N = 3000
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Game:
    def __init__(self, path):
        d = open(path, 'rb').read(); pe = struct.unpack_from('<I', d, 0x3c)[0]
        s = pe + 24 + struct.unpack_from('<H', d, pe + 20)[0]; count = struct.unpack_from('<H', d, pe + 6)[0]
        size = struct.unpack_from('<I', d, pe + 80)[0]
        u = self.u = Uc(UC_ARCH_X86, UC_MODE_32)
        u.mem_map(IB, (size + 0xffff) & ~0xffff); u.mem_map(MEM, 0x10000); u.mem_map(STACK, 0x10000); u.mem_map(RET, 0x1000)
        for i in range(count):
            _, rva, rs, rp = struct.unpack_from('<IIII', d, s + 40 * i + 8)
            if rs: u.mem_write(IB + rva, d[rp:rp + rs])
        # setter(inst, position, text): inst +0x20 = position
        u.mem_write(SETTER, bytes.fromhex('8b442408' '0f1000' '8b442404' '0f114020' 'c3'))
        u.mem_write(INST + 0x2d0, struct.pack('<I', SLOT)); u.mem_write(SLOT, struct.pack('<I', NODE)); u.mem_write(NODE + 0x2ec, struct.pack('<I', BRAIN))
        u.reg_write(UC_X86_REG_CR0, (u.reg_read(UC_X86_REG_CR0) & ~4) | 2); u.reg_write(UC_X86_REG_CR4, u.reg_read(UC_X86_REG_CR4) | 0x600)
        self.dirty = 0

    def move(self, pos, target, step, stop, t):
        """the bytes of the new position"""
        u = self.u
        u.mem_write(INST + 0x20, struct.pack('<4f', *pos, 1)); u.mem_write(TARGET, struct.pack('<4f', *target, 1))
        u.mem_write(BRAIN + 0x1254 + 0x9ec, struct.pack('<f', t))
        esp = STACK + 0x8000
        u.mem_write(esp, struct.pack('<IIIff', RET, INST, TARGET, step, stop)); u.reg_write(UC_X86_REG_ESP, esp)
        u.reg_write(UC_X86_REG_FPCW, 0x27f); u.reg_write(UC_X86_REG_FPSW, 0); u.reg_write(UC_X86_REG_FPTAG, 0xffff)
        u.emu_start(FUNCTION, RET, count=400)
        self.dirty += u.reg_read(UC_X86_REG_FPTAG) != 0xffff or u.reg_read(UC_X86_REG_FPSW) >> 11 & 7 != 0 or u.reg_read(UC_X86_REG_ESP) != esp + 4
        return bytes(u.mem_read(INST + 0x20, 12))


def main():
    old, new = Game(sys.argv[1]), Game(sys.argv[2]); R = random.Random(56)
    vec = lambda k: tuple(struct.unpack('<f', struct.pack('<f', R.uniform(-k, k)))[0] for _ in range(3))
    same = moved = 0
    for _ in range(N):
        p = vec(6000); q = tuple(a + b for a, b in zip(p, vec(1500))); a = (p, q, R.uniform(0, 200), R.uniform(0, 500), 1.0)
        x, y = old.move(*a), new.move(*a); same += x == y; moved += x != struct.pack('<3f', *p)
    check('30 fps: bit for bit as before', same == N, '%d of %d, %d of them move' % (same, N, moved))
    check('30 fps: the cases do move', moved > N // 2)
    for fps in (30, 45, 60, 72, 100, 144, 165):
        v = [struct.unpack('<3f', g.move((0, 0, 0), (2700, 0, 0), 94.82, 316.1, 30 / fps))[0] * fps for g in (old, new)]
        check('%3d fps: %5.0f units/s before, %5.0f now' % (fps, *v), abs(v[0] - 94.82 * fps) < 1 and abs(v[1] - 94.82 * 30) < 1)
    for name, lo, hi in (('above 30 fps', .18, .98), ('below 30 fps', 1.02, 3)):
        far = [0, 0]; exact = limited = 0
        for _ in range(N):
            q, step, stop, t = vec(800), R.uniform(1, 200), R.uniform(0, 300), R.uniform(lo, hi); dist = math.dist((0, 0, 0), q)
            left = max(dist - stop, 0); m = [math.dist((0, 0, 0), struct.unpack('<3f', g.move((0, 0, 0), q, step, stop, t))) for g in (old, new)]
            for k in (0, 1): far[k] += m[k] > left + .01
            want = min(left, step * t); limited += step * t < left; exact += abs(m[1] - want) <= 1e-3 * want + .01
        check('%s: NEW moves the smaller of step * t and what is left' % name, exact == N, '%d of %d, %d of them limited' % (exact, N, limited))
        check('%s: NEW never passes the stop distance' % name, far[1] == 0, 'before %d, now %d' % tuple(far))
        if hi < 1: check('%s: IN passes it (the fault is there)' % name, far[0] > 0, str(far[0]))
    check('x87 stack and esp at every return', old.dirty == new.dirty == 0, '%d, %d' % (old.dirty, new.dirty))
    print('%d / %d %s' % (sum(results), len(results), 'PASS' if all(results) else 'FAIL'))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
