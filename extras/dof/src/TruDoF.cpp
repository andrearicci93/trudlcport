// TruDoF.asi 0.1 - depth of field with the Xbox 360 blur radius. Extra `dof` (qol, off by default), sites in
// extras/dof/extra.json, gate tools/extras_check.py.
//
// The PC runs the same depth-of-field effect as the Xbox (PCColorDOFEffect, vtable 0x849c2c): the scene and camera
// settings (DTP records of 0x31c0 bytes, flag +0x130e) are blended into the effect, and the draw (0x5177e0) blurs a
// half-resolution pyramid of up to 4 levels by a radius r = blended [+0x1300] * scale (0x517948), level ceil(r).
// The Xbox draw uses scale = 2.0 (base default.xex, float at 0x82053830). The PC computes the scale once, in the
// effect constructor at device creation (0x517510 .. 0x517565): 0.75 * min(1, sqrt(width / 1280)) - so at 1280 wide
// and above the PC blur radius is 0.75 / 2.0 = 3/8 of the Xbox one, which reads as a flat picture.
//
// The plugin changes one operand: `fmul qword [0x8430c0]` (0.75) at 0x51755f reads RadiusScale from the plugin
// instead (default 2.0, the Xbox value). The resolution term min(1, sqrt(width / 1280)) stays as it is. The effect
// only runs with the registry values the game reads under HKCU\Software\Crystal Dynamics\Tomb Raider: Underworld\
// Graphics: EnableFullscreenEffects = 1, EnableDepthOfField = 1 and DisableNonPow2Textures = 0 (the installer sets
// them); the plugin does not lift those gates.
//
// Probe=1 (diagnostic, independent of Enabled): counts every link of the chain and logs it every 5 seconds -
// manager apply record (0x517d60, manager on/off byte, record flag +0x130e), effect update (0x516e70, the three gates:
// record flag, device manager +0x182 / +0x181), and the draw (0x5177e0, radius = [drawable+0x20] * [effect+0x1330]).
// Each hook is a 5-byte jmp over a relocatable prologue; the trampoline replays it.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

namespace {

const char kVersion[] = "0.1.1";

// effect constructor tail: fld [esp+8] (min(1, sqrt(width / 1280))); mov eax, esi; fmul qword [0x8430c0];
// fstp [esi+0x1330]; pop esi; ret 8 - the operand of the fmul (4 bytes at +8) is the one written
const DWORD kScaleSite = 0x00517559;
const BYTE kScaleBytes[19] = {0xd9, 0x44, 0x24, 0x08, 0x8b, 0xc6, 0xdc, 0x0d, 0xc0, 0x30, 0x84, 0x00,
                              0xd9, 0x9e, 0x30, 0x13, 0x00, 0x00, 0x5e};
const DWORD kScaleOperand = 0x00517561;
// guards (read only): the constant 0.75, and the draw that multiplies the radius by [effect+0x1330]
const DWORD kScaleConst = 0x008430c0;
const BYTE kScaleConstBytes[8] = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xe8, 0x3f};
const DWORD kDrawUse = 0x00517948;
const BYTE kDrawUseBytes[12] = {0xd9, 0x47, 0x20, 0x8b, 0x57, 0x10, 0xd8, 0x8a, 0x30, 0x13, 0x00, 0x00};

// Probe=1: prologues (relocatable: no relative operands) and their lengths
const DWORD kApply = 0x00517d60;   // push esi; mov esi, ecx; cmp byte [esi], 0
const BYTE kApplyBytes[6] = {0x56, 0x8b, 0xf1, 0x80, 0x3e, 0x00};
const DWORD kUpdate = 0x00516e70;  // push ecx; push esi; push edi; mov edi, [esp+0x10]
const BYTE kUpdateBytes[7] = {0x51, 0x56, 0x57, 0x8b, 0x7c, 0x24, 0x10};
const DWORD kDraw = 0x005177e0;    // push ebp; mov ebp, esp; and esp, -16
const BYTE kDrawBytes[6] = {0x55, 0x8b, 0xec, 0x83, 0xe4, 0xf0};
const DWORD kDeviceManager = 0x00ad75e4;

double g_radiusScale = 2.0;
char g_logPath[MAX_PATH];

void Log(const char *fmt, ...) {
    if (!g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

bool Readable(DWORD va, size_t len) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<void *>(va), &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    return va + len <= reinterpret_cast<DWORD>(mbi.BaseAddress) + mbi.RegionSize;
}

bool Holds(DWORD va, const BYTE *bytes, size_t len) {
    return Readable(va, len) && memcmp(reinterpret_cast<const void *>(va), bytes, len) == 0;
}

bool Write(DWORD va, const void *bytes, size_t len) {
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

// ---------------------------------------------------------------- probe

struct Counters {
    unsigned applies, managerOff, recordsFlagged;
    unsigned updates, updatesPassed;
    unsigned draws;
    float maxValue, maxRadius, scale;
};
Counters g_n;
DWORD g_lastTick;
bool g_devLogged;
DWORD g_applyTramp, g_updateTramp, g_drawTramp;

void Tick() {
    DWORD now = GetTickCount();
    if (!g_lastTick) g_lastTick = now;
    if (now - g_lastTick < 5000) return;
    g_lastTick = now;
    Log("probe 5 s: apply %u (manager off %u, record flag set %u) | update %u (all gates passed %u) | draw %u, "
        "max value %.3f, max radius %.3f, scale %.3f",
        g_n.applies, g_n.managerOff, g_n.recordsFlagged, g_n.updates, g_n.updatesPassed, g_n.draws, g_n.maxValue,
        g_n.maxRadius, g_n.scale);
    memset(&g_n, 0, sizeof(g_n));
}

const BYTE *DeviceManager() {
    const BYTE *dev = *reinterpret_cast<const BYTE *const *>(kDeviceManager);
    if (dev && !g_devLogged) {
        g_devLogged = true;
        Log("probe: device manager %p: +0x181 (fullscreen effects) %u, +0x182 (depth of field) %u, +0x18d (no non-pow2) %u",
            dev, dev[0x181], dev[0x182], dev[0x18d]);
    }
    return dev;
}

void __cdecl OnApply(const BYTE *manager, const BYTE *record) {
    ++g_n.applies;
    if (manager && !manager[0]) ++g_n.managerOff;
    if (record && record[0x130e]) ++g_n.recordsFlagged;
    Tick();
}

void __cdecl OnUpdate(const BYTE *, const BYTE *record) {
    ++g_n.updates;
    const BYTE *dev = DeviceManager();
    if (record && record[0x130e] && dev && dev[0x182] && dev[0x181]) ++g_n.updatesPassed;
    Tick();
}

void __cdecl OnDraw(const BYTE *drawable) {
    ++g_n.draws;
    if (drawable) {
        float value = *reinterpret_cast<const float *>(drawable + 0x20);
        const BYTE *effect = *reinterpret_cast<const BYTE *const *>(drawable + 0x10);
        float scale = effect ? *reinterpret_cast<const float *>(effect + 0x1330) : 0.0f;
        if (value > g_n.maxValue) g_n.maxValue = value;
        if (value * scale > g_n.maxRadius) g_n.maxRadius = value * scale;
        g_n.scale = scale;
    }
    Tick();
}

// thiscall entries: ecx = this, first stack argument at [esp+4]; pushad + pushfd move it to [esp+40]
__declspec(naked) void ApplyStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 40]
        push ecx
        call OnApply
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_applyTramp]
    }
}

__declspec(naked) void UpdateStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 40]
        push ecx
        call OnUpdate
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_updateTramp]
    }
}

__declspec(naked) void DrawStub() {
    __asm {
        pushad
        pushfd
        push ecx
        call OnDraw
        add esp, 4
        popfd
        popad
        jmp dword ptr [g_drawTramp]
    }
}

// trampoline = the prologue, then jmp back; the site gets a 5-byte jmp to the stub (rest of the prologue: nop)
bool Hook(DWORD site, const BYTE *orig, size_t len, void *stub, DWORD *tramp) {
    BYTE *t = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!t) return false;
    memcpy(t, orig, len);
    t[len] = 0xe9;
    *reinterpret_cast<DWORD *>(t + len + 1) = (site + len) - (reinterpret_cast<DWORD>(t) + len + 5);
    FlushInstructionCache(GetCurrentProcess(), t, 32);
    *tramp = reinterpret_cast<DWORD>(t);
    BYTE jmp[8];
    memset(jmp, 0x90, sizeof(jmp));
    jmp[0] = 0xe9;
    *reinterpret_cast<DWORD *>(jmp + 1) = reinterpret_cast<DWORD>(stub) - (site + 5);
    return Write(site, jmp, len);
}

void InstallProbe() {
    if (!Holds(kApply, kApplyBytes, sizeof(kApplyBytes)) || !Holds(kUpdate, kUpdateBytes, sizeof(kUpdateBytes)) ||
        !Holds(kDraw, kDrawBytes, sizeof(kDrawBytes))) {
        Log("probe refused: bytes at 0x%08lx / 0x%08lx / 0x%08lx differ - no probe", kApply, kUpdate, kDraw);
        return;
    }
    if (!Hook(kApply, kApplyBytes, sizeof(kApplyBytes), reinterpret_cast<void *>(&ApplyStub), &g_applyTramp) ||
        !Hook(kUpdate, kUpdateBytes, sizeof(kUpdateBytes), reinterpret_cast<void *>(&UpdateStub), &g_updateTramp) ||
        !Hook(kDraw, kDrawBytes, sizeof(kDrawBytes), reinterpret_cast<void *>(&DrawStub), &g_drawTramp)) {
        Log("probe: hook failed (%lu)", GetLastError());
        return;
    }
    Log("probe on: apply 0x%08lx, update 0x%08lx, draw 0x%08lx - a line every 5 s while any of them runs", kApply, kUpdate,
        kDraw);
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    strcpy(g_logPath, ini);
    strcpy(g_logPath + (dot - ini), ".log");
    strcpy(dot, ".ini");

    int enabled = GetPrivateProfileIntA("DoF", "Enabled", 0, ini);
    int probe = GetPrivateProfileIntA("DoF", "Probe", 0, ini);
    char text[32];
    GetPrivateProfileStringA("DoF", "RadiusScale", "2.0", text, sizeof(text), ini);
    double scale = atof(text);
    Log("TruDoF %s - Enabled %d RadiusScale %s Probe %d", kVersion, enabled, text, probe);
    if (probe) InstallProbe();
    if (!enabled) { Log("disabled in the ini - radius not patched"); return; }
    if (!(scale > 0.0 && scale <= 4.0)) {
        Log("refused: RadiusScale %s is outside (0, 4] - nothing patched", text);
        return;
    }
    if (!Holds(kScaleSite, kScaleBytes, sizeof(kScaleBytes)) ||
        !Holds(kScaleConst, kScaleConstBytes, sizeof(kScaleConstBytes)) ||
        !Holds(kDrawUse, kDrawUseBytes, sizeof(kDrawUseBytes))) {
        Log("refused: bytes at 0x%08lx / 0x%08lx / 0x%08lx differ - nothing patched", kScaleSite, kScaleConst, kDrawUse);
        return;
    }
    g_radiusScale = scale;
    const DWORD operand = reinterpret_cast<DWORD>(&g_radiusScale);
    if (!Write(kScaleOperand, &operand, sizeof(operand))) {
        Log("refused: VirtualProtect failed at 0x%08lx (%lu)", kScaleOperand, GetLastError());
        return;
    }
    Log("on: blur radius scale %.3f instead of 0.75 (times min(1, sqrt(width / 1280))), set when the device is created",
        g_radiusScale);
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
