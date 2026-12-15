"""photomode_sites.py - offline oracle for the photo mode extra (issue #152): are the engine entry points it relies on
where we think they are, with the meaning we think they have?

The photo mode is written from scratch; TRLAU-menu-hook (TR8 build) only pointed at the addresses. This tool does not
trust those addresses: for every site it disassembles the exe and checks that the instructions there are the ones that
give the site its meaning (the global they read or write, the call they make, the record layout they use). A site
passes only when every expected instruction is found, in order, inside its byte range.

    python -I tools/photomode_sites.py EXE [EXE ...]            check every site on every exe (and that the bytes agree)
    python -I tools/photomode_sites.py EXE --write MANIFEST      also refresh the `sites` of extras/photomode/extra.json
    python -I tools/photomode_sites.py EXE --header HEADER        also write the plugin's guard table (C++ header)
    python -I tools/photomode_sites.py --selftest EXE            harness check: a changed byte must turn a site red

Exit 0 = every site passes on every exe and the exes hold the same bytes at every site.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exe_patches  # noqa: E402  (Pe)

# (va, len, writes, when, what, expected instructions in order: substrings of "mnemonic op_str")
SITES = [
    # per-frame entry: the only code the plugin overwrites
    (0x5dfbe0, 11, True, 'always',
     'GAMELOOP_Process prologue: push ecx; test [0xe7f0b4],0x100 -> 5-byte jmp to the per-frame hook '
     '(the trampoline runs the 11 original bytes, then 0x5dfbeb)',
     ['push ecx', 'test dword ptr [0xe7f0b4], 0x100']),

    # freeze: GameTracker 0xe7f088 + 0x30 = streamFlags, bit 0x1000
    (0x5dfc2c, 10, False, 'always', 'game loop skips the timer step while streamFlags & 0x1000 (freeze, guard)',
     ['test dword ptr [0xe7f0b8], 0x1000']),
    (0x5d479b, 10, False, 'always', 'the game clears the freeze bit on its own here: the plugin re-asserts it (guard)',
     ['and dword ptr [0xe7f0b8], 0xffffefff']),

    # slow motion: GameTracker 0xe7f088 + 0x148 = time scale, 1.0 at init, multiplies every frame time step
    (0x5d3d1d, 14, False, 'always', 'level init: time scale [0xe7f1d0] = 1.0 (its only write in the exe) (guard)',
     ['fld1', 'mov byte ptr [0xe7f145], bl', 'fst dword ptr [0xe7f1d0]']),
    (0x5da3a0, 16, False, 'always', 'time step (fixed-rate branch): timeMult [0xe7f188] = step * [0xe7f1d0] (guard)',
     ['fld dword ptr [0xe7f1d0]', 'fmulp st(2)', 'fdivp st(1)', 'fstp dword ptr [0xe7f188]']),
    (0x5da412, 12, False, 'always', 'time step (debug branch): timeMult [0xe7f188] *= [0xe7f1d0] (guard)',
     ['fmul dword ptr [0xe7f1d0]', 'fstp dword ptr [0xe7f188]']),
    (0x5da49a, 12, False, 'always', 'time step (measured branch): timeMult [0xe7f188] *= [0xe7f1d0] (guard)',
     ['fmul dword ptr [0xe7f1d0]', 'fstp dword ptr [0xe7f188]']),

    # outfits: costume database at [0xe7f338], count at +0x40, 12-byte records at [+0x44]
    (0x5d6900, 14, False, 'Outfits=1', 'costume count: lazy load of the database [0xe7f338] (guard)',
     ['mov eax, dword ptr [0xe7f338]', 'test eax, eax', 'jne 0x5d6938', 'mov eax, dword ptr [0xe7ee50]']),
    (0x5d6938, 4, False, 'Outfits=1', 'costume count = [db + 0x40] (guard)',
     ['mov eax, dword ptr [eax + 0x40]', 'ret']),
    (0x5d6974, 13, False, 'Outfits=1', 'costume record = [db + 0x44] + index * 12 (guard)',
     ['mov eax, dword ptr [esp + 8]', 'lea edx, [eax + eax*2]', 'mov eax, dword ptr [esi + 0x44]',
      'lea eax, [eax + edx*4]']),
    (0x79db30, 9, False, 'Outfits=1', 'native unlockablecostume.IsUnlocked -> 0x778c60 (guard)',
     ['mov ecx, dword ptr [esp + 4]', 'call 0x778c60']),
    (0x778c60, 19, False, 'Outfits=1',
     'costume IsUnlocked: unlock id = record +4, -1 = always unlocked; stops before 0x778c74 (TruUnlockAll site) (guard)',
     ['call 0x5d6940', 'mov eax, dword ptr [eax + 4]', 'cmp eax, -1']),
    (0x79db50, 9, False, 'Outfits=1', 'native NtUnlockableCostume.SwitchPlayerCostume -> 0x778ca0 (guard)',
     ['mov ecx, dword ptr [esp + 4]', 'jmp 0x778ca0']),
    (0x778ca0, 26, False, 'Outfits=1',
     'SwitchPlayerCostume: altPlayerObjectID [0xe7f1cc] = record +8 (u16 object id), then the player switch (guard)',
     ['call 0x5d6940', 'movzx ecx, word ptr [eax + 8]', 'mov dword ptr [0xe7f1cc], ecx', 'jmp 0x6f0a90']),
    (0x6f0a90, 5, False, 'Outfits=1', 'player switch reads the player instance [0xe7f094] = GameTracker +0xc (guard)',
     ['mov eax, dword ptr [0xe7f094]']),
    (0x6f0ab1, 5, False, 'Outfits=1', 'player switch: alt object 0 = cycle the player object list (guard)',
     ['mov eax, dword ptr [0xe7f1cc]']),
    (0x6f0b04, 15, False, 'Outfits=1',
     'currentPlayerObjectID [0xe7f1c8] = new object, altPlayerObjectID cleared (guard)',
     ['mov dword ptr [0xe7f1c8], eax', 'mov dword ptr [0xe7f1cc], 0']),
    (0x6f0bb4, 14, False, 'Outfits=1', 'new player object entry = objectList [0xdb94d0] + id * 8 (guard)',
     ['mov eax, dword ptr [0xe7f1c8]', 'mov ecx, dword ptr [0xdb94d0]', 'mov eax, dword ptr [ecx + eax*8]']),
    (0x6f0bcf, 9, False, 'Outfits=1',
     'the switch pumps the loader itself until the object is in (synchronous inside the call) (guard)',
     ['call 0x5c1da0', 'test al, al', 'je 0x6f0bfb']),
    (0x5b3750, 13, False, 'Outfits=1', 'INSTANCE_Post(instance, message, data) prologue (guard; name from TRLAU)',
     ['push esi', 'mov esi, dword ptr [esp + 8]', 'lea eax, [esi + 0x110]']),

    # camera: manager 0xe804f0, active camera [0xe80534], debug camera object 0xe80de0
    (0x6f0b13, 16, False, 'always', 'player instance position = instance +0x20 (read by the player switch) (guard)',
     ['fld dword ptr [ecx + 0x20]', 'mov edi, dword ptr [ecx + 0xe0]', 'fld dword ptr [ecx + 0x24]']),
    (0x49dd70, 17, False, 'always', 'cdc::Matrix::Build(euler) prologue, thiscall: this = matrix, euler on the stack (guard)',
     ['fldz', 'sub esp, 0x18', 'mov edi, dword ptr [esp + 0x24]', 'mov esi, ecx']),
    (0x49dda1, 8, False, 'always', 'Matrix::Build returns with ret 4 (thiscall, one argument) (guard)',
     ['pop edi', 'pop esi', 'add esp, 0x18', 'ret 4']),
    (0x49be10, 13, False, 'always', 'OrthonormalInverse3x4(result, m), cdecl prologue (guard)',
     ['push ebp', 'mov ebp, esp', 'mov eax, dword ptr [ebp + 0xc]']),
    (0x49bec6, 1, False, 'always', 'OrthonormalInverse3x4 returns with a plain ret (cdecl) (guard)', ['ret']),
    (0x5f39f0, 20, False, 'always', 'CAMERA_SetMode(mode) prologue, reads the active camera [0xe80534] (guard)',
     ['push esi', 'mov esi, dword ptr [esp + 8]', 'cmp esi, 6', 'cmp dword ptr [0xe80534], 0xe8eae0']),
    (0x5f3a3c, 24, False, 'always', 'mode 11 = switch the manager 0xe804f0 to the debug camera 0xe80de0 (guard)',
     ['cmp esi, 0xb', 'cmp eax, 0xe80de0', 'push 0', 'mov ecx, 0xe804f0', 'call 0x5f2ba0']),
    (0x5edf50, 9, False, 'always', 'CameraManager restore of the gameplay camera, thiscall (guard)',
     ['fld dword ptr [0x841130]', 'push esi', 'mov esi, ecx']),
    (0x5f24fc, 11, False, 'always', 'the game calls that restore on the manager 0xe804f0 (guard)',
     ['mov ecx, 0xe804f0', 'pop esi', 'jmp 0x5edf50']),

    # HUD and player control
    (0x5a434c, 14, False, 'always', 'a whole draw function is skipped while byte [0xcdc9a0] != 0 (hide UI, guard)',
     ['cmp byte ptr [0xcdc9a0], 0', 'push esi', 'jne 0x5a4852']),
    (0x774ac5, 7, False, 'always', 'the game sets the same hide-UI byte itself (guard)',
     ['mov byte ptr [0xcdc9a0], 1']),
    (0x5d5f45, 7, False, 'always', 'player control on: byte [0x8ab4e6] = 1 (guard)',
     ['mov byte ptr [0x8ab4e6], 1']),
    (0x5d5f60, 7, False, 'always', 'player control off: byte [0x8ab4e6] = 0 (guard)',
     ['mov byte ptr [0x8ab4e6], 0']),

    # screenshots (0.2): cdc::PCRenderContext::Present, reached through the vtable slot 0x84b864 (no direct caller)
    (0x524f20, 9, True, 'Screenshot=1',
     'cdc::PCRenderContext::Present(src, dst, window) prologue: mov eax,[0xad75e4]; cmp [eax+0x10],0 -> 5-byte jmp '
     'to the screenshot hook (the trampoline runs the 9 original bytes, then 0x524f29)',
     ['mov eax, dword ptr [0xad75e4]', 'cmp dword ptr [eax + 0x10], 0']),
    (0x524f29, 47, False, 'Screenshot=1',
     'the present goes on only while byte [dm + 0x15a] == 0 and the swap chain [this + 0x40] != 0, then calls its '
     'vtable +0xc (IDirect3DSwapChain9::Present) (guard)',
     ['jne 0x524f64', 'cmp byte ptr [eax + 0x15a], 0', 'jne 0x524f64', 'cmp dword ptr [ecx + 0x40], 0',
      'je 0x524f64', 'mov eax, dword ptr [ecx + 0x40]', 'mov ecx, dword ptr [eax]', 'mov eax, dword ptr [ecx + 0xc]',
      'call eax']),
    (0x524f5c, 13, False, 'Screenshot=1', 'Present returns with ret 0xc (thiscall, three arguments) (guard)',
     ['mov eax, 1', 'ret 0xc', 'xor eax, eax', 'ret 0xc']),

    # game state (0.2.1): enter only from plain gameplay, leave when the game pauses, loads or plays a cinematic
    (0x5d47a5, 9, False, 'always',
     'pause menu opens: game mode [0xe7f143] = 6, right after the freeze bit is cleared at 0x5d479b (guard)',
     ['push 1', 'mov byte ptr [0xe7f143], 6']),
    (0x5d475c, 9, False, 'always', 'pause menu closes: game mode [0xe7f143] = 0 (guard)',
     ['push 0', 'mov byte ptr [0xe7f143], 0']),
    (0x5dfc1e, 7, False, 'always', 'the game loop tests game mode 6 (paused) (guard)',
     ['cmp byte ptr [0xe7f143], 6']),
    (0x5de9f0, 10, False, 'always', 'main state [0xe7ed60] = 1 (playing) (guard)',
     ['mov dword ptr [0xe7ed60], 1']),
]

# data the plugin reads or writes at run time: no file bytes to compare, the guards above tie them to the code
RUNTIME = [
    {'va': '0xe7f088', 'what': 'GameTracker: +0xc player instance, +0x30 streamFlags, +0x140 currentPlayerObjectID, '
                               '+0x144 altPlayerObjectID', 'level': 'offline (guards above)'},
    {'va': '0xe7f338', 'what': 'costume database pointer (count +0x40, records +0x44, 12 bytes: +4 unlock id, '
                               '+8 u16 object id)', 'level': 'offline (guards above)'},
    {'va': '0xe80534', 'what': 'active camera pointer; the debug camera object is 0xe80de0', 'level': 'offline'},
    {'va': '0xe80de0', 'what': 'debug camera: transform +0x10 (4x4; the plugin writes the position into its column 3 '
                               'at +0x40), inverse +0x50, fov +0xb0 (layout from TRLAU-menu-hook)', 'level': 'hypothesis'},
    {'va': '0xcdc9a0', 'what': 'hide-UI byte; not the HUD (refuted in game); written only with ExperimentalHudFlag=1',
     'level': 'in game (refuted as HUD)'},
    {'va': '0xe7ed60', 'what': 'main state: the photo mode enters only at 1 (playing) and leaves when it changes',
     'level': 'offline (guard above; value 1 = MS_PLAYGAME per TRLAU-menu-hook)'},
    {'va': '0xe7f143', 'what': 'game mode (GameTracker + 0xbb): 0 = running, 6 = pause menu; the photo mode enters only '
                               'at 0 and leaves when the pause menu opens', 'level': 'offline (guards above)'},
    {'va': '0x8ab4e6', 'what': 'player control byte', 'level': 'offline'},
    {'va': '0xe7f1d0', 'what': 'time scale (GameTracker + 0x148): 1.0 at init, multiplies the frame time step; the '
                               'slow-motion state writes a smaller value and puts the old one back', 'level': 'offline (guards above)'},
    {'va': '0xad75e4', 'what': 'device manager pointer: the present skips while [+0x10] != 0 or byte [+0x15a] != 0; '
                               'the render context passed to the present holds the swap chain at +0x40',
     'level': 'offline (guards above)'},
]


def disasm(md, data, va):
    return ['%s %s' % (ins.mnemonic, ins.op_str) for ins in md.disasm(data, va)]


def check_site(md, pe, site):
    va, length, _, _, _, expect = site
    data = pe.read(va, length)
    if data is None:
        return None, 'absent'
    lines = disasm(md, data, va)
    covered = sum(ins.size for ins in md.disasm(data, va))
    if covered != length:
        return data, 'range cuts an instruction (%d of %d bytes decode)' % (covered, length)
    pos = 0
    for want in expect:
        while pos < len(lines) and want not in lines[pos]:
            pos += 1
        if pos == len(lines):
            return data, 'missing: %s' % want
        pos += 1
    return data, None


def run(paths, md):
    pes = []
    for path in paths:
        with open(path, 'rb') as handle:
            raw = handle.read()
        pes.append((path, exe_patches.md5(raw), exe_patches.Pe(raw)))
    failures = 0
    rows = []
    for site in SITES:
        seen = []
        for path, digest, pe in pes:
            data, problem = check_site(md, pe, site)
            if problem:
                failures += 1
                print('FAIL %#x on %s (%s): %s' % (site[0], os.path.basename(path), digest[:8], problem))
            seen.append(data)
        if len(set(seen)) > 1:
            failures += 1
            print('FAIL %#x: the exes hold different bytes here' % site[0])
        rows.append((site, seen[0]))
    for path, digest, _ in pes:
        print('exe %s md5 %s' % (os.path.basename(path), digest))
    print('%d sites, %d exes: %s' % (len(SITES), len(pes), 'PASS' if not failures else '%d FAIL' % failures))
    return failures, rows


def manifest_sites(rows):
    out = []
    for (va, length, writes, when, what, _), data in rows:
        site = {'va': '%#x' % va, 'len': length, 'orig': data.hex(), 'writes': writes, 'when': when, 'what': what}
        if writes:
            site['calls'] = ['%#x' % (va + length)]
        out.append(site)
    return out


def write_header(path, rows):
    """the plugin's guard table, generated so the plugin and the manifest can never disagree"""
    lines = ['// Generated by tools/photomode_sites.py --header: do not edit. Every site the plugin checks before it',
             '// touches anything; `writes` = the plugin overwrites the range (the per-frame hook and the present hook).',
             '#pragma once', '', 'struct GuardSite {', '    unsigned long va;', '    unsigned len;', '    bool writes;',
             '    bool outfits;', '    bool screenshot;', '    const unsigned char *orig;', '    const char *what;', '};', '']
    for (va, _, _, _, _, _), data in rows:
        lines.append('static const unsigned char kOrig_%06x[] = {%s};' % (va, ', '.join('0x%02x' % b for b in data)))
    lines += ['', 'static const GuardSite kGuardSites[] = {']
    for (va, length, writes, when, what, _), _ in rows:
        lines.append('    {0x%08x, %d, %s, %s, %s, kOrig_%06x, "%s"},' % (
            va, length, 'true' if writes else 'false', 'true' if when.startswith('Outfits') else 'false',
            'true' if when.startswith('Screenshot') else 'false', va,
            what.replace('\\', '/').replace('"', "'")))
    lines += ['};', '']
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('\n'.join(lines))
    print('written', path)


def selftest(path, md):
    """a byte changed inside an expected instruction must fail; the untouched exe must pass"""
    with open(path, 'rb') as handle:
        raw = bytearray(handle.read())
    pe = exe_patches.Pe(bytes(raw))
    fails = []
    if any(check_site(md, pe, site)[1] for site in SITES):
        fails.append('the untouched exe does not pass')
    for site in (SITES[1], SITES[13], SITES[21]):
        mutated = bytearray(raw)
        off = pe.va2off(site[0]) + site[1] - 2
        mutated[off] ^= 0x01
        if check_site(md, exe_patches.Pe(bytes(mutated)), site)[1] is None:
            fails.append('a changed byte at %#x still passes' % (site[0] + site[1] - 2))
    print('selftest:', 'PASS' if not fails else fails)
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('exe', nargs='+')
    ap.add_argument('--write', metavar='MANIFEST', help='refresh `sites` and `runtime` of this extra.json')
    ap.add_argument('--header', metavar='HEADER', help='write the plugin guard table (C++ header)')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    if args.selftest:
        return selftest(args.exe[0], md)
    failures, rows = run(args.exe, md)
    if args.write and not failures:
        with open(args.write, 'r', encoding='utf-8') as handle:
            extra = json.load(handle)
        extra['sites'] = manifest_sites(rows)
        extra['runtime'] = RUNTIME
        with open(args.write, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(extra, handle, indent=1)
            handle.write('\n')
        print('written', args.write)
    if args.header and not failures:
        write_header(args.header, rows)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
