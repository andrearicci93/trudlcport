"""fin1008_asm.py - source of the stage-38 code (x86 port of the Xbox TU state-1008 enter / tick and state-1015 exit).

Assembled with work/ws/dlc2_tuport/exe_build/asmx.py (clang, target i386). The patch script does NOT need clang: it embeds
the bytes; `python -I -B fin1008_asm.py` re-assembles and checks that the bytes are the ones embedded in patch_fin1008.py.

TU sources (Xbox TU image, see NOTES.md):  enter 0x8245f7b0 (record 1008 slot 0), tick 0x8245fa40 (slot 3),
empty 0x82455a38 (slot 2, blr), exit 0x8245fe58 (record 1015 slot 2).
PC slot calling convention (dispatcher 0x785a30 / 0x7859a0 / 0x7857d0): cdecl, one argument = the state machine, no return value.

Data (DATA = .tufin+0xd60):  +0 machine of the kept handle, +4 kept object, +8 kept object id (TU: machine+0x4f4 / +0x4f8; the PC
machine uses +0x4f0..+0x4fc for other fields, so the handle lives here, keyed by the machine).
Record 1008 keeps the retail slot 4 (0x76d9a0, gameTracker+0x1260 / +0x1270 blackboard; see NOTES.md, deviation D1).
Switch: bit 6 (0x40) of the fin mask byte 0x1242020. Clear -> retail behaviour (enter and tick do nothing, exit tail-jumps
to the retail 1015 slot 2 0x75e0f0)."""
import os, sys

CODE = 0x1242d70            # code start (.tufin+0xd70)
DATA = 0x1242d60            # 12 bytes of data (.tufin+0xd60), 4 bytes pad
MASK = 0x1242020            # fin mask byte

SYMS = {
    'sym_data': DATA, 'sym_mask': MASK,
    'pc_targeter': 0x71c9a0,     # thiscall(CM, slot) -> handle* (TU 0x823dd138)
    'pc_face': 0x76a750,         # cdecl(out, target) -> out (TU 0x82457b28 with flag 1)
    'pc_n': 0x75f3e0,            # cdecl(&n, machine) (TU 0x82463af8 with r5 = 0)
    'pc_mode2': 0x438d00,        # thiscall(ch, &pos, float t), ret 8
    'pc_mode3': 0x438dc0,        # thiscall(ch, &face, &point, float t), ret 0xc
    'pc_frames': 0x43e480,       # thiscall(ch, &face, &point), ret 8 (mode 3, t = frame count)
    'pc_death': 0x641650,        # cdecl(target, &v, b, d, b, kind, b) (TU 0x823258c8)
    'pc_clear1015': 0x6e66d0,    # thiscall(CM): CM+0x48 handle = 0, CM+0x1fc &= ~0x40000000
    'pc_slot2_1015': 0x75e0f0,   # retail record 1015 slot 2
}

ASM = r'''
.globl fin8_empty
.globl fin8_enter
.globl fin8_tick
.globl fin8_exit
.globl fin8_steer
.globl fin8_end

fin8_empty:                         # record 1008 slot 2 (TU 0x82455a38: blr)
    ret

fin8_enter:                         # record 1008 slot 0 (TU 0x8245f7b0)
    test byte ptr [sym_mask], 0x40
    jz fin8_empty                   # switch off: nothing (slot 4 keeps the retail handler)
    push esi
    push edi
    mov esi, dword ptr [esp + 0xc]  # machine
    mov eax, dword ptr [0xfadb58]   # gameTracker
    mov ecx, dword ptr [eax + 0x504] # combat manager
    push 7                          # targeter 7 (TU numbering, = up.s4.slot7)
    call pc_targeter                # eax = handle {object, id} or 0
    xor edi, edi                    # t = 0
    test eax, eax
    jz 1f                           # no handle: the kept handle stays as it was (TU)
    mov ecx, dword ptr [eax]
    mov edx, dword ptr [eax + 4]
    mov dword ptr [sym_data], esi
    mov dword ptr [sym_data + 4], ecx
    mov dword ptr [sym_data + 8], edx
    test ecx, ecx
    jz 1f
    cmp dword ptr [ecx + 0x44], edx
    jne 1f
    mov edi, ecx                    # t = valid target
1:
    push edi
    push esi
    call fin8_steer
    add esp, 8
    pop edi
    pop esi
    ret

fin8_tick:                          # record 1008 slot 3 (TU 0x8245fa40)
    test byte ptr [sym_mask], 0x40
    jz 3f
    mov ecx, dword ptr [esp + 4]    # machine
    xor eax, eax                    # t = 0
    cmp dword ptr [sym_data], ecx
    jne 2f
    mov edx, dword ptr [sym_data + 4]
    test edx, edx
    jz 2f
    push esi
    mov esi, dword ptr [sym_data + 8]
    cmp dword ptr [edx + 0x44], esi
    pop esi
    jne 2f
    mov eax, edx                    # t = kept object, still the same id
2:
    push eax
    push ecx
    call fin8_steer
    add esp, 8
3:
    ret

fin8_steer:                         # common tail of TU enter / tick: steer(machine, t)
    push ebp
    mov ebp, esp
    push esi
    push edi
    push ebx
    and esp, -16
    sub esp, 0x30                   # [esp] face (16), [esp+0x10] point (16), [esp+0x20] n
    mov esi, dword ptr [ebp + 8]    # machine
    mov edi, dword ptr [ebp + 0xc]  # t
    mov eax, dword ptr [esi + 4]
    movzx ecx, word ptr [eax + 2]
    imul ecx, ecx, 0x320
    mov eax, dword ptr [esi + 8]    # instance
    mov eax, dword ptr [eax + 0x280]
    add ecx, dword ptr [eax + 0x14]
    mov ebx, ecx                    # ch = anim channel of the machine's section
    mov eax, dword ptr [0xfadb58]   # busy test (TU): g && g+0x31c && byte g+0x320 && u16 [g+0x31c]+0x40 == 2
    test eax, eax
    jz 4f
    mov edx, dword ptr [eax + 0x31c]
    test edx, edx
    jz 4f
    cmp byte ptr [eax + 0x320], 0
    je 4f
    cmp word ptr [edx + 0x40], 2
    jne 4f
    movzx eax, byte ptr [ebx + 0xf8]   # busy: mode 2 {instance+0x20, (0,0,0,1), entry+0x28 - 1.0f}
    imul eax, eax, 0x70
    add eax, dword ptr [ebx + 0x80]
    fld dword ptr [eax + 0x28]
    fsub dword ptr [0x841134]       # 1.0f
    push eax
    fstp dword ptr [esp]
    mov eax, dword ptr [esi + 8]
    add eax, 0x20
    push eax
    mov ecx, ebx
    call pc_mode2
    jmp 8f
4:
    test edi, edi
    jz 8f                           # no target: nothing (TU)
    mov eax, esp
    push edi
    push eax
    call pc_face                    # face = FaceTarget(&face, t)
    add esp, 8
    test dword ptr [edi + 0x14], 0x400000
    jnz 5f
    lea eax, [edi + 0x20]           # point = t+0x20
    jmp 6f
5:
    mov eax, dword ptr [0xe7f094]   # point = player+0x20
    add eax, 0x20
6:
    movups xmm0, xmmword ptr [eax]
    movaps xmmword ptr [esp + 0x10], xmm0
    mov dword ptr [esp + 0x20], 0   # n = 0
    lea eax, [esp + 0x20]
    push esi
    push eax
    call pc_n
    add esp, 8
    mov eax, dword ptr [esp + 0x20]
    test eax, eax
    jle 7f
    fild dword ptr [esp + 0x20]     # mode 3 {face, point, n * 100.0}
    fmul qword ptr [0x841640]       # 100.0
    push eax
    fstp dword ptr [esp]
    lea eax, [esp + 0x14]
    push eax
    lea eax, [esp + 8]
    push eax
    mov ecx, ebx
    call pc_mode3
    jmp 8f
7:
    lea eax, [esp + 0x10]           # mode 3 {face, point, frame count}
    push eax
    lea eax, [esp + 4]
    push eax
    mov ecx, ebx
    call pc_frames
8:
    lea esp, [ebp - 0xc]
    pop ebx
    pop edi
    pop esi
    pop ebp
    ret

fin8_exit:                          # record 1015 slot 2 (TU 0x8245fe58, ThrallFatalityEnd)
    test byte ptr [sym_mask], 0x40
    jz pc_slot2_1015                # switch off: retail exit (clear only)
    push esi
    push edi
    mov eax, dword ptr [0xfadb58]
    mov esi, dword ptr [eax + 0x504] # CM
    mov edi, dword ptr [esi + 0x48]  # handle CM+0x48 / +0x4c
    test edi, edi
    jz 9f
    mov ecx, dword ptr [esi + 0x4c]
    cmp dword ptr [edi + 0x44], ecx
    jne 9f
    push ebp                        # target still there: kill it (death switch, kind 0)
    mov ebp, esp
    and esp, -16
    sub esp, 0x10
    mov eax, dword ptr [0xe7f094]
    movups xmm0, xmmword ptr [eax + 0x20]
    movups xmm1, xmmword ptr [edi + 0x20]
    subps xmm0, xmm1                # v = player+0x20 - target+0x20
    movaps xmmword ptr [esp], xmm0
    mov dword ptr [esp + 8], 0      # v.z = 0.0
    mov eax, esp
    push 1
    push 0
    push 0
    push 0
    push 0
    push eax
    push edi
    call pc_death                   # 0x641650(t, &v, 0, 0, 0, 0, 1)
    mov esp, ebp
    pop ebp
9:
    mov ecx, esi
    pop edi
    pop esi
    jmp pc_clear1015                # retail clear (CM+0x48 = 0, CM+0x1fc &= ~0x40000000)
fin8_end:
'''


def build():
    sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dlc2_tuport', 'exe_build')))
    import asmx
    return asmx.assemble(ASM, CODE, SYMS)


if __name__ == '__main__':
    code, labels = build()
    print('code %d bytes at 0x%x..0x%x' % (len(code), CODE, CODE + len(code)))
    for k in sorted(labels, key=labels.get): print('  %-12s 0x%x' % (k, labels[k]))
    print(code.hex())
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, 'patch_fin1008.py')).read() if os.path.exists(os.path.join(here, 'patch_fin1008.py')) else ''
    if src:
        import re
        m = re.search(r"CODE_HEX = \(\s*((?:'[0-9a-f]*'\s*)+)\)", src)
        emb = ''.join(re.findall(r"'([0-9a-f]*)'", m.group(1))) if m else ''
        print('embedded bytes in patch_fin1008.py:', 'IDENTICAL' if emb == code.hex() else 'DIFFERENT')
