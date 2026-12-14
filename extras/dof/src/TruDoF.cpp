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

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

namespace {

const char kVersion[] = "0.1";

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
    char text[32];
    GetPrivateProfileStringA("DoF", "RadiusScale", "2.0", text, sizeof(text), ini);
    double scale = atof(text);
    Log("TruDoF %s - Enabled %d RadiusScale %s", kVersion, enabled, text);
    if (!enabled) { Log("disabled in the ini - nothing patched"); return; }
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
