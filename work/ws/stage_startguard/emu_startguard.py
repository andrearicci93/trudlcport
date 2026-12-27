"""emu_startguard.py IN59.exe NEW.exe [--show]  - unicorn gate of stage 60 `startguard`.

Runs the game's sound start 0x586db0 with the FMOD code of the exe, then what the game does with the sound system on the way
to the menu and in a level: sound groups (one called "music") with every effect type, samples, streams, a generated tone,
mute, System::update, shutdown. Replaced are only Windows, the game heap, the log printf and the answers of the first output
driver (1 device, then it fails). Memory that nothing has written holds 0xCD (heap) or 0xA5 (stack), so its use as a pointer
is an access violation here.

  control   IN without the stage 2 / stage 17 guard crashes at 0x7b92fb / 0x7c4984, the two addresses known from dumps
  IN        output opened but not started: crash at 0x7bdfe0 ("music" group) and 0x7c4be4 (release of a group)
  NEW       every failure: no crash; the silent output runs, a stream plays, System::update returns 0 (the sample is empty
            memory, so FMOD refuses its format; without an initialised system it answers 0x4d instead)
  NEW       the silent output fails too: no crash
  NEW = IN  no device (the game's own silent start): init once, no second output, same results
Exit 0 = all PASS."""
import struct
import sys

import pefile
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_MODE_32, UC_PROT_ALL, Uc, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX,
                               UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ES,
                               UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_FS, UC_X86_REG_GDTR, UC_X86_REG_SS)

STACK, STACK_SIZE = 0x20000000, 0x200000
HEAP, HEAP_SIZE = 0x30000000, 0x8000000
STUB, TEB = 0x70000000, 0x7f000000
RETURN = STUB + 0xfff0
SYSTEM = 0xcc9f80                                                            # the game's FMOD system
CHANNELS = 0x8a8108                                                          # the game's channel list
OUTPUT_ERROR, NO_SOUND = 0x3a, 2
GUARDS = {'fmodinit': (0x582200, '83ec0c568bf1'), 'fmodempty': (0x7c497b, '8d71546a1759')}
# imports on the way: argument count (stdcall), result
IMPORTS = {
    'InitializeCriticalSection': (1, 0), 'EnterCriticalSection': (1, 0), 'LeaveCriticalSection': (1, 0),
    'DeleteCriticalSection': (1, 0), 'timeGetTime': (0, 1000), 'GetTickCount': (0, 1000), 'timeBeginPeriod': (1, 0),
    'timeEndPeriod': (1, 0), 'timeGetDevCaps': (2, 0), 'waveOutGetNumDevs': (0, 1), 'waveInGetNumDevs': (0, 1),
    'CreateSemaphoreA': (4, 0x44), 'ReleaseSemaphore': (3, 1), 'CreateEventA': (4, 0x48), 'SetEvent': (1, 1),
    'CloseHandle': (1, 1), 'WaitForSingleObject': (2, 0), 'SetThreadPriority': (2, 1), 'Sleep': (1, 0),
    'GetCurrentThreadId': (0, 1), 'GetLastError': (0, 0), 'SetLastError': (1, 0), 'CoUninitialize': (0, 0),
    'CoInitialize': (1, 0), 'CoCreateInstance': (5, 0x80040154), 'CreateThread': (6, 0x4c), 'ResumeThread': (1, 1),
    'CreateFileMappingA': (6, 0), 'OpenFileMappingA': (3, 0), 'UnmapViewOfFile': (1, 1),
}


class Machine:
    """the exe in memory, with replaced imports and a game heap"""

    def __init__(self, path, undo=()):
        self.pe = pefile.PE(path, fast_load=False)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.fault, self.heap, self.imports, self.counts, self.clock = None, HEAP + 0x1000, {}, {}, 1000
        self.map_image()
        self.map_rest()
        self.fill_imports()
        self.build_heap()
        for name in undo:
            va, code = GUARDS[name]
            self.uc.mem_write(va, bytes.fromhex(code))

    def map_image(self):
        base = self.pe.OPTIONAL_HEADER.ImageBase
        self.uc.mem_map(base, (self.pe.OPTIONAL_HEADER.SizeOfImage + 0xffff) & ~0xffff, UC_PROT_ALL)
        for section in self.pe.sections:
            self.uc.mem_write(base + section.VirtualAddress, section.get_data())

    def map_rest(self):
        self.uc.mem_map(STACK, STACK_SIZE)
        self.uc.mem_map(HEAP, HEAP_SIZE)
        self.uc.mem_map(STUB, 0x10000, UC_PROT_ALL)
        self.uc.mem_write(STUB, b'\xc3' * 0x10000)
        self.uc.mem_map(TEB, 0x1000)
        self.set_segments()
        self.uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=STUB, end=RETURN - 1)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self.on_invalid)

    def set_segments(self):
        """flat segments, and fs on the thread block for the exception chain"""
        def entry(base, access):
            return struct.pack('<Q', 0xffff | (base & 0xffffff) << 16 | access << 40 | 0xcf << 48 | (base >> 24) << 56)
        self.uc.mem_write(TEB + 0x800, bytes(8) + entry(0, 0x9b) + entry(0, 0x93) + entry(TEB, 0x93))
        self.uc.reg_write(UC_X86_REG_GDTR, (0, TEB + 0x800, 0x1f, 0))
        self.uc.reg_write(UC_X86_REG_CS, 0x08)
        for r in (UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS):
            self.uc.reg_write(r, 0x10)
        self.uc.reg_write(UC_X86_REG_FS, 0x18)

    def fill_imports(self):
        slot = STUB + 0x100
        for library in self.pe.DIRECTORY_ENTRY_IMPORT:
            for item in library.imports:
                self.imports[slot] = item.name.decode() if item.name else '#%d' % item.ordinal
                self.put(item.address, slot)
                slot += 4

    def build_heap(self):
        """the game's heap objects: [0xcd9cac] +0x48 / +0x4c, [0x9eee34] and [0x8c9f40]"""
        table, heap, root = STUB + 0x8000, STUB + 0x8200, STUB + 0x8210
        self.methods = {STUB + 0x7000: (2, 0), STUB + 0x7010: (1, None), STUB + 0x7020: (3, 1)}   # arguments, which is the size
        self.put(table + 0x34, STUB + 0x7000, STUB + 0x7010)
        self.put(table + 0x60, STUB + 0x7020)
        self.put(heap, table)
        self.put(root + 0x48, heap, heap)
        self.put(0xcd9cac, root)
        self.put(0x9eee34, heap)
        self.put(0x8c9f40, heap)

    def reg(self, r):
        return self.uc.reg_read(r)

    def dword(self, va):
        return struct.unpack('<I', self.uc.mem_read(va, 4))[0]

    def argument(self, k):
        return self.dword(self.reg(UC_X86_REG_ESP) + 4 + 4 * k)

    def put(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *values))

    def alloc(self, size, fill=0xcd):
        va, self.heap = self.heap, (self.heap + size + 0x1f) & ~0xf
        assert self.heap <= HEAP + HEAP_SIZE, 'emulated heap full'
        self.uc.mem_write(va, bytes([fill]) * size)
        return va

    def leave(self, value, arguments):
        """return from a replaced stdcall function"""
        esp = self.reg(UC_X86_REG_ESP)
        self.uc.reg_write(UC_X86_REG_EAX, value)
        self.uc.reg_write(UC_X86_REG_ESP, esp + 4 + 4 * arguments)
        self.uc.reg_write(UC_X86_REG_EIP, self.dword(esp))

    def resume(self, value, arguments, eip):
        """go on behind a replaced call instruction"""
        self.uc.reg_write(UC_X86_REG_EAX, value)
        self.uc.reg_write(UC_X86_REG_ESP, self.reg(UC_X86_REG_ESP) + 4 * arguments)
        self.uc.reg_write(UC_X86_REG_EIP, eip)

    def on_stub(self, uc, address, size, user):
        if address in self.methods:
            arguments, which = self.methods[address]
            self.leave(0 if which is None else self.alloc(self.argument(which)), arguments)
            return
        name = self.imports.get(address, hex(address))
        if name == 'GetSystemInfo':                                          # page size, one CPU, allocation granularity
            self.put(self.argument(0), 0, 0x1000, 0x10000, 0x7ffeffff, 1, 1, 586, 0x10000, 0)
            self.leave(0, 1)
            return
        if name in ('QueryPerformanceCounter', 'QueryPerformanceFrequency'):
            self.clock += 10
            self.put(self.argument(0), 10_000_000 if name.endswith('Frequency') else self.clock * 10_000, 0)
            self.leave(1, 1)
            return
        if name not in IMPORTS:
            self.fault = 'import not replaced: %s, called from %#x' % (name, self.dword(self.reg(UC_X86_REG_ESP)))
            uc.emu_stop()
            return
        arguments, value = IMPORTS[name]
        if name in ('timeGetTime', 'GetTickCount'):                          # the clock runs, else a wait would never end
            self.clock += 10
            value = self.clock
        self.leave(value, arguments)

    def on_invalid(self, uc, access, address, size, value, user):
        self.fault = 'crash %#x at address %#x' % (self.reg(UC_X86_REG_EIP), address)
        return False

    def replace(self, va, action):
        self.uc.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: action(), begin=va, end=va)

    def count(self, va, name):
        def add():
            self.counts[name] = self.counts.get(name, 0) + 1
        self.replace(va, add)

    def call(self, va, *arguments, this=0):
        """-> eax, or None after a crash (self.fault)"""
        esp = STACK + STACK_SIZE - 0x10000 - 4 * len(arguments)
        self.uc.mem_write(STACK, b'\xa5' * STACK_SIZE)
        for r in (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP):
            self.uc.reg_write(r, 0xa5a5a5a5)
        self.put(esp, RETURN, *arguments)
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.uc.reg_write(UC_X86_REG_ECX, this)
        self.fault = None
        try:
            self.uc.emu_start(va, RETURN, count=8_000_000)
        except UcError as error:
            self.fault = self.fault or 'unicorn: %s' % error
        if self.fault is None and self.reg(UC_X86_REG_EIP) != RETURN:
            self.fault = 'no return, eip %#x' % self.reg(UC_X86_REG_EIP)
        return None if self.fault else self.reg(UC_X86_REG_EAX)


class Failure:
    """the answers of the first output driver, and of the silent one when silent_fails is set"""

    def __init__(self, machine, kind, output=9, silent_fails=False):
        self.m, self.kind, self.output, self.silent_fails = machine, kind, output, silent_fails
        m = machine
        m.replace(0x7e7387, self.pick_output)
        m.replace(0x7bbdfd, self.device_count)
        m.replace(0x7bbecb, self.device_caps)
        m.replace(0x7bbe10, self.device_info)
        m.replace(0x7c14bc, self.open_output)
        m.replace(0x7c18b7, self.start_output)
        m.replace(0x7c1887, self.start_mixer)
        m.replace(0x6457a0, lambda: m.leave(0, 0))                            # log printf, cdecl
        m.replace(0x813a81, lambda: m.leave(0, 0))                            # atexit
        m.replace(0x7ce959, self.new_thread)
        m.count(0x7c13c6, 'init')
        m.count(0x7bbc23, 'setOutput')
        m.replace(0x586aaa, lambda: m.counts.update({'sample error': m.reg(UC_X86_REG_EAX)}))

    def pick_output(self):                                                   # 9 on Windows 7 and newer, else 6
        self.m.put(self.m.argument(0), self.output)
        self.m.leave(0, 0)

    def new_thread(self):
        """FMOD's thread start (name, function, object ...), cdecl: only report "running" (object +0x108), as 0x7d0289 does"""
        self.m.uc.mem_write(self.m.argument(2) + 0x108, b'\1')
        self.m.counts['threads'] = self.m.counts.get('threads', 0) + 1
        self.m.leave(0, 0)

    def device_count(self):
        self.m.put(self.m.dword(self.m.reg(UC_X86_REG_ESP) + 4), 0 if self.kind == 'no device' else 1)
        self.m.resume(0, 2, 0x7bbe03)

    def device_caps(self):
        for k in (1, 2, 3, 4):
            if self.m.argument(k):
                self.m.put(self.m.argument(k), 0)
        self.m.leave(0, 5)

    def device_info(self):
        self.m.put(self.m.argument(1), 0)
        self.m.leave(0, 4)

    def open_output(self):                                                   # only the real outputs come this way
        self.m.resume({'open': OUTPUT_ERROR, 'speaker mode': 0x38}.get(self.kind, 0), 12, 0x7c14c2)

    def start_output(self):                                                  # WASAPI and DirectSound; NoSound has none
        self.m.resume(OUTPUT_ERROR if self.kind == 'start' else 0, 1, 0x7c18bd)

    def start_mixer(self):                                                   # `call [eax+8]`; the real one runs on
        if self.silent_fails and self.m.dword(self.m.dword(SYSTEM) + 0x4d4) == NO_SOUND:
            self.m.resume(OUTPUT_ERROR, 1, 0x7c188a)


def play(machine):
    """-> [(step, result, fault)]: the sound start and what the game does with the sound system afterwards"""
    m, steps = machine, []

    def step(name, va, *arguments, this=0):
        value = m.call(va, *arguments, this=this)
        steps.append((name, value, m.fault))
        return value

    for va in (0x83b906, 0x83b910, 0x83b926):
        step('constructor %#x' % va, va)
    if step('sound start', 0x586db0) is None:
        return steps
    playing = m.alloc(0x4c)                                                  # as 0x590518: the list of what plays
    step('list of playing sounds', 0x58e690, this=playing)
    m.put(0xccdc60, playing)
    top, other, child, music =(m.alloc(0x100) for _ in range(4))
    step('group', 0x590600, 0, 0, 0, 0, 0, 0, this=top)
    step('group below it', 0x590600, 0, 0, 0, 0, top, 0, this=child)
    step('group "music"', 0x590600, 0, 0, 0, 0, top, 1, this=music)
    values = m.alloc(0x100, 0)
    for kind in range(1, 12):
        effect = m.alloc(0x40, 0)
        m.put(effect, kind, *[values] * 15)
        number = step('effect %d added' % kind, 0x58dad0, effect, this=child + 0x50)
        if number and kind % 2:
            step('effect %d removed' % kind, 0x58dbe0, number, this=child + 0x50)
    step('second group', 0x590600, 0, 0, 0, 0, 0, 0, this=other)
    step('group moved', 0x58d9b0, other + 0x50, this=child + 0x50)
    wave, sample, rate = m.alloc(0x2000, 0), m.alloc(0x28, 0), m.dword(0xcc9f90)
    m.put(sample + 0xc, 2, 0x1000, 44100, 0, rate)
    step('sample created', 0x586a20, 0, wave, 0x1000, this=sample)
    step('sample played', 0x58bfc0, sample, this=CHANNELS)
    stream = step('stream object', 0x5869d0, 1, 0x1000, 0, 44100, rate)
    if stream:
        step('stream created', 0x586b90, wave, 2, this=stream)
        step('stream priority', 0x5825e0, 0xff, this=stream)
        step('stream played', 0x58bfc0, stream, this=CHANNELS)
    tone, spec, owner = m.alloc(0x40), m.alloc(0x40, 0), m.alloc(0x100, 0)
    step('tone', 0x587c60, spec, spec, spec, owner, this=tone)
    step('muted', 0x587410)
    step('unmuted', 0x587460)
    step('System::update', 0x7b9854, m.dword(SYSTEM))
    step('group released', 0x58d930, this=child + 0x50)
    step('group "music" released', 0x58d930, this=music + 0x50)
    step('shutdown', 0x587030)
    return steps


results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok else ': ' + str(detail)))


def crashes(steps):
    return [fault for _, _, fault in steps if fault]


def run(path, kind, show, undo=(), **options):
    machine = Machine(path, undo)
    Failure(machine, kind, **options)
    steps = play(machine)
    if show:
        print('--', path, kind, options, undo, machine.counts)
        for name, value, fault in steps:
            print('   %-28s %s' % (name, fault or hex(value)))
    return steps, machine.counts


def main():
    arguments = [a for a in sys.argv[1:] if a != '--show']
    if len(arguments) != 2:
        print(__doc__)
        return 2
    old, new = arguments
    show = '--show' in sys.argv
    steps, _ = run(old, 'open', show, undo=('fmodinit',))
    check('control: without fmodinit the sound start crashes at 0x7b92fb', crashes(steps)[:1] and '0x7b92fb' in crashes(steps)[0],
          crashes(steps))
    steps, _ = run(old, 'open', show, undo=('fmodempty',))
    check('control: without fmodempty an effect crashes at 0x7c4984', crashes(steps)
          and all('0x7c4984' in c for c in crashes(steps)), crashes(steps))
    for output in (9, 6):
        for kind in ('open', 'speaker mode', 'start'):
            label = 'output %d, failure "%s"' % (output, kind)
            before, _ = run(old, kind, show, output=output)
            want = ['0x7bdfe0', '0x7c4be4'] if kind == 'start' else []
            found = [c.split()[1] for c in crashes(before)]
            check('IN  %s: crashes %s' % (label, want or 'none'), found == want, crashes(before))
            after, counts = run(new, kind, show, output=output)
            done = {name: value for name, value, _ in after}
            check('NEW %s: no crash in %d steps' % (label, len(after)), not crashes(after), crashes(after))
            check('NEW %s: the silent output runs, System::update = 0' % label, done.get('System::update') == 0, done)
            check('NEW %s: a stream plays, FMOD reads the sample (error %#x, not 0x4d = not initialised)'
                  % (label, counts['sample error']), done.get('stream played') and counts['sample error'] != 0x4d, done)
            check('NEW %s: init %d times' % (label, 3 if kind == 'speaker mode' else 2),
                  counts['init'] == (3 if kind == 'speaker mode' else 2), counts)
            both, _ = run(new, kind, show, output=output, silent_fails=True)
            check('NEW %s, the silent output fails too: no crash' % label, len(both) > 30 and not crashes(both), crashes(both))
    before, counts_before = run(old, 'no device', show)
    after, counts_after = run(new, 'no device', show)
    check('no device: NEW as IN, init once', before == after and not crashes(after) and counts_before == counts_after
          and counts_after['init'] == 1, (crashes(before), crashes(after), counts_before, counts_after))
    print('%d / %d PASS' % (results.count(True), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
