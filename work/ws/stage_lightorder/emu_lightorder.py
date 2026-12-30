"""emu_lightorder.py IN65.exe NEW.exe [--cases N] [--seed N]  - unicorn gate of stage 66 `lightorder`.

Runs the game's own code on both exes: the set builder 0x504cc0 with the real light classes (vtables 0x849594 / 0x8494ec) and
the set table 0x504700, then the slot distributor 0x5042b0. Only the device calls behind it (0x50a5f0 constants of a slot,
0x526940 bool mask) are recorded instead of run.

  throne  the lights of the throne room as read in the game (positions, kinds), the list in every order: IN leaves out
          another shadow light depending on the order; NEW always draws all six, #91 (15 500 units away) without a shadow
          the level geometry of the same room: IN and NEW the same
  random  N cases (default 20000): 0 .. 10 lights, sun / point / spot, casting or not, with or without projector picture,
          shadows switched on or off, three callers. Every light has a place in IN -> NEW byte-equal: set, slots, mask, list,
          instance flags. A light is missing in IN -> NEW against a model of the rule written in Python and, with up to 2
          projector lights, no slot twice, not fewer lights than IN, no shadow light missing while a plain slot is free;
          models: the same set for the list in other orders; level geometry: every light of IN keeps its slot
  both    kept registers ebx esi edi ebp esp, xmm0 .. xmm7; no write outside the stack, the scene, the instances, the sets
Exit 0 = all PASS."""
import hashlib
import itertools
import os
import random
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_XMM0)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe   # noqa: E402

IN_MD5 = '96c66d2cae9450538407da10d0eacbe8'
BUILDER, DISTRIBUTOR, SLOT_CALL, MASK_CALL = 0x504cc0, 0x5042b0, 0x50a5f0, 0x526940
MODEL, LEVEL, DIRECT = 0x50e701, 0x511ad7, 0x50332e
RENDERER_PTR = 0xad75e4
HEAP, STACK, RETURN = 0x30000000, 0x20000000, 0x70000000
SCENE, LIST, LIGHTS, RESOURCES, INSTANCES, SETS, MISC = (HEAP + k * 0x20000 for k in range(7))
HEAP_SIZE = 7 * 0x20000
KEPT = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444}
SUN, PROJECTOR, CASTER, PLAIN = 'sun', 'projector', 'caster', 'plain'
results = []


def check(name, bad, detail=''):
    results.append(not bad)
    print('%s %s %s' % ('FAIL' if bad else 'PASS', name, bad[:3] if bad else detail))


class Light:
    def __init__(self, number, kind=1, casts=True, picture=False, always=False, pos=(0.0, 0.0, 0.0)):
        self.n, self.kind, self.casts, self.picture, self.always, self.pos = number, kind, casts, picture, always, pos

    def role(self):
        if self.kind == 2:
            return SUN
        if self.picture and self.kind:
            return PROJECTOR
        return CASTER if self.casts else PLAIN


class Machine:
    def __init__(self, path):
        pe = Pe(path)
        self.md5 = hashlib.md5(pe.d).hexdigest()
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        top = max(va + max(size, 0x1000) for _, va, size, _, _ in pe.secs)
        uc.mem_map(0x400000, (top - 0x400000 + 0xfffff) & ~0xfffff, UC_PROT_ALL)
        for _, va, _, raw, raw_size in pe.secs:
            uc.mem_write(va, bytes(pe.d[raw:raw + raw_size]))
        uc.mem_map(HEAP, (HEAP_SIZE + 0xfffff) & ~0xfffff, UC_PROT_ALL)
        uc.mem_map(STACK, 0x100000, UC_PROT_ALL)
        uc.mem_map(RETURN, 0x1000, UC_PROT_ALL)
        spoil = b'\xb8\xef\xbe\xad\xde' b'\xb9\xef\xbe\xad\xde' b'\xba\xef\xbe\xad\xde' b'\xc2\x04\x00'   # eax, ecx, edx; ret 4
        uc.mem_write(SLOT_CALL, spoil)
        uc.mem_write(MASK_CALL, spoil)
        # MISC: allocator object (+0), its vtable (+0x100), its code (+0x300), renderer (+0x1000)
        uc.mem_write(MISC, struct.pack('<I', MISC + 0x100))
        uc.mem_write(MISC + 0x100 + 0x94, struct.pack('<I', MISC + 0x300))
        code = b'\xa1' + struct.pack('<I', MISC + 0x200) + b'\x83\x05' + struct.pack('<I', MISC + 0x200) + b'\x24' b'\xc2\x04\x00'
        uc.mem_write(MISC + 0x300, code)
        uc.mem_write(RENDERER_PTR, struct.pack('<I', MISC + 0x1000))
        self.slots, self.mask, self.writes, self.watch, self.steps = [], None, [], False, 0
        uc.hook_add(UC_HOOK_CODE, self.on_slot, begin=SLOT_CALL, end=SLOT_CALL)
        uc.hook_add(UC_HOOK_CODE, self.on_mask, begin=MASK_CALL, end=MASK_CALL)
        self.clean = bytes(uc.mem_read(HEAP, SETS - HEAP))

    def on_slot(self, uc, *_):
        esp = uc.reg_read(UC_X86_REG_ESP)
        self.slots.append((uc.reg_read(UC_X86_REG_ECX), struct.unpack('<I', uc.mem_read(esp + 4, 4))[0]))

    def on_mask(self, uc, *_):
        self.mask = struct.unpack('<I', uc.mem_read(uc.reg_read(UC_X86_REG_ESP) + 4, 4))[0]

    def on_write(self, uc, access, address, size, value, data):
        ok = STACK <= address < STACK + 0x100000 or SCENE <= address < SCENE + 0x20000 or LIST <= address < LIST + 0x1000 \
            or INSTANCES <= address < INSTANCES + 0x20000 or SETS <= address < SETS + 0x20000 or address == MISC + 0x200
        if not ok:
            self.writes.append(hex(address))

    def on_step(self, uc, *_):
        self.steps += 1

    def load(self, lights, order, shadows, addresses):
        uc = self.uc
        uc.mem_write(HEAP, self.clean)
        uc.mem_write(SETS, b'\0' * 0x400)
        for light, at in zip(lights, addresses):
            base, res, inst = LIGHTS + at * 0x120, RESOURCES + at * 0x1d20, INSTANCES + light.n * 0x2e0
            body = bytearray(0x120)
            struct.pack_into('<I', body, 0, 0x849594)
            struct.pack_into('<III', body, 0x14, 0, inst, res)
            struct.pack_into('<4f', body, 0x50, *light.pos, 1.0)
            body[0xc5] = 4 if light.casts else 0
            uc.mem_write(base, bytes(body))
            uc.mem_write(res, struct.pack('<I', 0x8494ec))
            uc.mem_write(res + 0x418, struct.pack('<I', 1 if light.picture else 0))
            uc.mem_write(res + 0x42c, struct.pack('<I', light.kind))
            uc.mem_write(res + 0x1878, bytes([1, 1 if light.always else 0]))
            uc.mem_write(inst, struct.pack('<I', base) + b'\0' * 0x68)
        self.base = [LIGHTS + at * 0x120 for at in addresses]
        self.name = {b: light.n for b, light in zip(self.base, lights)}
        uc.mem_write(LIST, b''.join(struct.pack('<I', self.base[i]) for i in order))
        uc.mem_write(SCENE + 0xc, struct.pack('<I', MISC))
        uc.mem_write(SCENE + 0x1234, struct.pack('<III', len(order), len(order), LIST))
        uc.mem_write(SCENE + 0x1250, b'\0' * 0x40c)
        uc.mem_write(MISC + 0x200, struct.pack('<I', SETS))
        uc.mem_write(MISC + 0x1000 + 0x184, bytes([shadows]))

    def call(self, address, ret, args=()):
        uc = self.uc
        esp = STACK + 0x80000
        uc.mem_write(STACK + 0x7f000, b'\xcc' * 0x1000)                       # old stack bytes must not matter
        uc.mem_write(esp, struct.pack('<%dI' % (1 + len(args)), ret, *args))
        uc.reg_write(UC_X86_REG_ESP, esp)
        uc.reg_write(UC_X86_REG_ECX, SCENE)
        for reg, value in KEPT.items():
            uc.reg_write(reg, value)
        for k in range(8):
            uc.reg_write(UC_X86_REG_XMM0 + k, 0x1111111111111111 * (k + 1))
        uc.emu_start(address, ret, count=200000)
        bad = [reg for reg, value in KEPT.items() if uc.reg_read(reg) != value]
        bad += ['xmm%d' % k for k in range(8) if uc.reg_read(UC_X86_REG_XMM0 + k) != 0x1111111111111111 * (k + 1)]
        if uc.reg_read(UC_X86_REG_ESP) != esp + 4 + 4 * len(args):
            bad.append('esp')
        return uc.reg_read(UC_X86_REG_EAX), bad

    def run(self, lights, order, shadows, addresses, caller, watch=False):
        self.load(lights, order, shadows, addresses)
        hooks = []
        if watch:
            hooks = [self.uc.hook_add(UC_HOOK_MEM_WRITE, self.on_write), self.uc.hook_add(UC_HOOK_CODE, self.on_step)]
        self.steps, self.writes = 0, []
        address, bad = self.call(BUILDER, caller)
        steps = self.steps
        self.slots, self.mask = [], None
        _, bad2 = self.call(DISTRIBUTOR, RETURN, (address,))
        for hook in hooks:
            self.uc.hook_del(hook)
        raw = bytes(self.uc.mem_read(address, 0x20))
        count = raw[2]
        entries = [struct.unpack('<I', self.uc.mem_read(e, 4))[0] for e in struct.unpack_from('<%dI' % count, raw, 4)]
        used = tuple(self.uc.mem_read(INSTANCES + light.n * 0x2e0 + 0x64, 1)[0] for light in lights)
        return dict(set=raw[:4 + 4 * count], category=raw[3], entries=[self.name[e] for e in entries],
                    slots=[((e - INSTANCES) // 0x2e0, slot) for e, slot in self.slots], mask=self.mask, used=used,
                    list=bytes(self.uc.mem_read(LIST, 4 * len(order))), bad=bad + bad2 + self.writes, steps=steps)


def game_loop(lights, order):
    """the game's rule (0x504d20 .. 0x504e66): kept lights in list order, counts"""
    kept, shadow, plain, projector, sun, always = [], 0, 0, 0, 0, False
    for i in order:
        if len(kept) >= 7:
            break
        light = lights[i]
        role = light.role()
        if role == SUN:
            if sun:
                continue
            sun = 1
        else:
            picture = role == PROJECTOR and projector < 2
            if light.casts or picture:
                if shadow == 3:
                    continue
                shadow += 1
                projector += picture
                always = always or light.always
            elif plain < 3:
                plain += 1
            elif shadow < 3:
                shadow += 1
            else:
                continue
        kept.append(i)
    return kept, dict(shadow=shadow, plain=plain, projector=projector, sun=sun, always=always)


def single(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def fixed_order(lights, order, addresses):
    """sun, projector lights, then coarse distance to the middle of the lights, address; single precision like the exe"""
    by_address = sorted(order, key=lambda i: addresses[i])
    others = [i for i in by_address if lights[i].kind != 2]
    middle = [0.0, 0.0, 0.0]
    for i in others:
        middle = [single(m + p) for m, p in zip(middle, lights[i].pos)]
    middle = [single(m / len(others)) for m in middle] if others else middle

    def key(i):
        if lights[i].role() in (SUN, PROJECTOR):
            return 0 if lights[i].role() == SUN else 1 if lights[i].casts else 2
        x, y, z = [single(single(p - m) ** 2) for p, m in zip(lights[i].pos, middle)]
        return (struct.unpack('<I', struct.pack('<f', single(single(x + y) + z)))[0] >> 22) + 3
    return sorted(by_address, key=key)


def expected(lights, order, addresses, shadows, caller):
    kept, count = game_loop(lights, order)
    added = []
    if len(kept) < len(order):
        if caller != LEVEL and len(order) <= 64:
            order = fixed_order(lights, order, addresses)
            kept, count = game_loop(lights, order)
        if count['shadow'] == 3 and sum(lights[i].role() == PROJECTOR for i in kept) <= 2:
            for i in order:
                if i not in kept and lights[i].role() == CASTER and count['plain'] < 3 and len(kept) + len(added) < 7:
                    added.append(i)
                    count['plain'] += 1
    category = count['shadow'] | count['plain'] << 2 | count['projector'] << 4 | count['sun'] << 6
    if not shadows and count['always']:
        category |= 0x80
    entries = [lights[i].n for i in sorted(kept, key=lambda i: lights[i].n)] + [lights[i].n for i in added]
    return entries, category, [lights[i].n for i in added]


def random_light(rng, number):
    kind = rng.choice((0, 0, 1, 1, 1, 1, 1, 1, 2)) if rng.random() < 0.5 else 1
    span = rng.choice((100, 5000, 20000))
    pos = tuple(round(rng.uniform(-span, span), 1) for _ in range(3))
    return Light(number, kind, rng.random() < 0.6, rng.random() < 0.12, rng.random() < 0.15, pos)


THRONE = [Light(0, 1, True, pos=(1370.3, 1395.3, -6770.9)), Light(1, 1, True, pos=(17328.7, -103.6, -5810.1)),
          Light(2, 1, False, pos=(4001.2, -1645.4, -8006.1)), Light(3, 1, True, pos=(2187.7, -1744.1, -6729.6)),
          Light(4, 1, True, pos=(1798.2, 1410.7, -6015.9)), Light(5, 1, False, pos=(2485.7, -972.9, -6763.6))]
THRONE_NAMES = {k: '#%d' % (90 + k) for k in range(6)}
FLOOR = [Light(0, 1, True, pos=(17329, -104, -5810)), Light(1, 0, False, pos=(9133, -3551, -7480)),
         Light(2, 0, False, pos=(2281, -4698, -6750)), Light(3, 1, True, True, pos=(3744, -257, 9590)),
         Light(4, 1, True, pos=(4200, 2288, -2784)), Light(5, 1, True, pos=(4005, -3058, -3473)),
         Light(6, 0, False, pos=(1544, 1165, -5651)), Light(7, 0, False, pos=(1447, -1394, -5665))]


def throne(a, b):
    missing, seen, bad, steps = set(), set(), [], [0, 0]
    for order in itertools.permutations(range(6)):
        for addresses in ((0, 1, 2, 3, 4, 5), (5, 3, 1, 4, 0, 2)):
            old = a.run(THRONE, order, 1, addresses, MODEL, True)
            new = b.run(THRONE, order, 1, addresses, MODEL, True)
            missing |= {THRONE_NAMES[k] for k in range(6)} - {THRONE_NAMES[n] for n in old['entries']}
            seen.add((addresses, tuple(new['slots']), new['mask'], new['category']))
            slots = dict(new['slots'])
            steps = [max(steps[0], old['steps']), max(steps[1], new['steps'])]
            if len(new['slots']) != 6 or slots.get(1) not in (3, 4, 5) or sorted(slots[k] for k in (0, 3, 4)) != [0, 1, 2] \
                    or old['bad'] or new['bad'] or new['mask'] != 0x3f:
                bad.append((order, new))
    check('throne: IN leaves out one of the four shadow lights, depending on the order', missing != {'#90', '#91', '#93', '#94'},
          'missing in IN: ' + ' '.join(sorted(missing)))
    check('throne: NEW draws all six in 1440 orders, #91 in a plain slot, the rest as before', bad)
    check('throne: NEW gives one result per address layout', [] if len(seen) == 2 else sorted(map(str, seen)))
    print('     instructions of the builder at most: IN %d, NEW %d' % tuple(steps))
    old = a.run(FLOOR, range(8), 1, range(8), LEVEL, True)
    new = b.run(FLOOR, range(8), 1, range(8), LEVEL, True)
    check('throne: level geometry as IN (no plain slot free)', [] if old['slots'] == new['slots'] and old['set'] == new['set']
          and not new['bad'] else [old, new], 'IN and NEW keep %d of 8' % len(new['entries']))


def random_cases(a, b, count, seed):
    rng = random.Random(seed)
    bad = {k: [] for k in ('same', 'state', 'model', 'fewer', 'twice', 'idle', 'order', 'level', 'mask')}
    n = dict(all=0, whole=0, cut=0, added=0, reordered=0, level=0, sun=0, twice_in=0, twice_new=0,fewer=0)
    for case in range(count):
        lights = [random_light(rng, k) for k in range(rng.randint(0, 10))]
        addresses = rng.sample(range(16), len(lights))
        order = rng.sample(range(len(lights)), len(lights))
        shadows, caller = rng.randint(0, 1), rng.choice((MODEL, MODEL, LEVEL, DIRECT))
        watch = case % 20 == 0
        old = a.run(lights, order, shadows, addresses, caller, watch)
        new = b.run(lights, order, shadows, addresses, caller, watch)
        tag = (seed, case)
        n['all'] += 1
        n['sun'] += any(light.kind == 2 for light in lights)
        if old['bad'] or new['bad']:
            bad['state'].append((tag, old['bad'], new['bad']))
        kept, _ = game_loop(lights, order)
        if len(kept) == len(order):
            n['whole'] += 1
            fields = ('set', 'slots', 'mask', 'used', 'list')
            if any(old[f] != new[f] for f in fields) or len(old['entries']) != len(order):
                bad['same'].append((tag, old, new))
            continue
        n['cut'] += 1
        entries, category, added = expected(lights, order, addresses, shadows, caller)
        n['added'] += bool(added)
        if (new['entries'], new['category']) != (entries, category):
            bad['model'].append((tag, new['entries'], hex(new['category']), entries, hex(category)))
        slots_old, slots_new = [s for _, s in old['slots']], [s for _, s in new['slots']]
        pictures = sum(light.role() == PROJECTOR for light in lights)
        if len(new['entries']) < len(old['entries']):
            if pictures > 2:
                n['fewer'] += 1
            else:
                bad['fewer'].append((tag, old['entries'], new['entries']))
        if len(set(slots_new)) != len(slots_new):
            if pictures <= 2:
                bad['twice'].append((tag, slots_old, slots_new))
            n['twice_new'] += 1                         # the third projector light: the game's distributor gives it slot 2
        n['twice_in'] += len(set(slots_old)) != len(slots_old)
        mask = 0
        for slot in slots_new:
            mask |= 1 << slot
        if mask != new['mask'] or any(lights[k].role() != SUN and s > 5 or lights[k].role() == PLAIN and s < 3
                                      and len([1 for _, t in new['slots'] if 3 <= t < 6]) < 3 for k, s in new['slots']):
            bad['mask'].append((tag, new['slots'], new['mask']))
        left = [light for light in lights if light.n not in new['entries']
                and light.role() in ((CASTER, PROJECTOR) if caller != LEVEL else (CASTER,))]
        if left and pictures <= 2 and not {3, 4, 5} <= set(slots_new):
            bad['idle'].append((tag, new['slots']))
        if caller == LEVEL:
            n['level'] += 1
            if not set(old['slots']) <= set(new['slots']) or old['list'] != new['list']:
                bad['level'].append((tag, old['slots'], new['slots']))
            continue
        for _ in range(3):
            other = b.run(lights, rng.sample(order, len(order)), shadows, addresses, caller)
            n['reordered'] += 1
            if any(other[f] != new[f] for f in ('set', 'slots', 'mask')):
                bad['order'].append((tag, new['slots'], other['slots']))
    print('     %(all)d cases, %(sun)d with a sun; every light has a place in %(whole)d, one is missing in IN in %(cut)d '
          '(level geometry %(level)d)' % n)
    check('random: every light has a place in IN -> NEW byte-equal', bad['same'], '%d cases' % n['whole'])
    check('random: kept registers, xmm, esp, writes', bad['state'], 'both exes')
    check('random: NEW = the model of the rule', bad['model'], '%d cases, a shadow light added in %d' % (n['cut'], n['added']))
    check('random: NEW never draws fewer lights than IN', bad['fewer'], 'with 3 or more projector lights: %(fewer)d cases do' % n)
    check('random: no slot used twice with up to 2 projector lights', bad['twice'],
          'with 3 or more, a fault of the game: IN %(twice_in)d cases, NEW %(twice_new)d' % n)
    check('random: mask = the slots; plain lights in shadow slots only when the plain slots are full', bad['mask'])
    check('random: no shadow light missing while a plain slot is free', bad['idle'])
    check('random: the order of the list does not matter for models', bad['order'], '%d more orders' % n['reordered'])
    check('random: level geometry keeps the lights and slots of IN', bad['level'], '%d cases' % n['level'])


def main():
    argv = sys.argv[1:]
    options = {'--cases': 20000, '--seed': 66}
    for name in options:
        if name in argv:
            k = argv.index(name)
            options[name] = int(argv[k + 1])
            del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    a, b = Machine(argv[0]), Machine(argv[1])
    check('IN md5 = stage 65', [] if a.md5 == IN_MD5 else [a.md5])
    throne(a, b)
    random_cases(a, b, options['--cases'], options['--seed'])
    print('%d / %d PASS' % (results.count(True), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
