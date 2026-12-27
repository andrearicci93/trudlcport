// TruDoF.asi 0.2.2 - depth of field with the Xbox 360 blur width, and an optional focus in cutscenes. Extra `dof` (qol, off
// by default), sites in extras/dof/extra.json, gate tools/extras_check.py.
//
// The PC runs the same depth-of-field effect as the Xbox (PCColorDOFEffect, vtable 0x849c2c): the scene and camera
// settings (DTP records of 0x31c0 bytes, flag +0x130e) are blended into the effect, and the draw (0x5177e0) blurs a
// half-resolution pyramid of up to 4 levels by a radius r = blended [+0x1300] * scale (0x517948), level ceil(r). The PC
// computes the scale once, in the effect constructor at device creation (0x517510 .. 0x517565):
// 0.75 * min(1, sqrt(width / 1280)). The Xbox multiplies by 2.0, but reads the result as the width of a Gaussian and not
// as a pyramid level; the scale that gives the PC the Xbox width is about 1.15 (extras/dof/blur_width.py).
//
// Enabled=1 changes one operand: `fmul qword [0x8430c0]` (0.75) at 0x51755f reads RadiusScale from the plugin instead.
// The resolution term min(1, sqrt(width / 1280)) stays as it is. The effect only runs with the registry values the game
// reads under HKCU\Software\Crystal Dynamics\Tomb Raider: Underworld\Graphics: EnableFullscreenEffects = 1,
// EnableDepthOfField = 1 and DisableNonPow2Textures = 0 (the installer sets them); the plugin does not lift those gates.
//
// Cinematic=1 (enhancement, independent of Enabled): in cutscenes the character the shot is about is kept sharp and the
// rest is blurred, more so in close-ups (TruDoF_cine.h). The game's own cutscene focus runs from the call at 0x5da13c in
// the frame draw, right after the scene's settings went to the effects; the plugin makes that call and then writes its
// values into the same effect. No cutscene uses the game's own focus, on the Xbox either, so this is an addition.
//
// Probe=1 (diagnostic, independent of the rest): counts every link of the chain and logs it every 5 seconds -
// manager apply record (0x517d60, manager on/off byte, record flag +0x130e), effect update (0x516e70, the three gates:
// record flag, device manager +0x182 / +0x181), and the draw (0x5177e0, radius = [drawable+0x20] * [effect+0x1330]).
// Each hook is a 5-byte jmp over a relocatable prologue; the trampoline replays it.
//
// The probe also logs the composite (read only, no new site). The draw blends the blurred pyramid over the
// scene with the ps_3_0 at 0x10d9018 (ColorDOFDepthScaleOffset): t = saturate((W - focusNear) / (focusFar -
// focusNear)), alpha = Palette[t] * amount, rgb = blurred * tint. focusNear / focusFar = drawable +0x14 / +0x18
// (effect +0x1320 / +0x1324: record +0x1310 / +0x1314 when record +0x130f is set, else the camera near / far clip
// planes), amount = drawable +0x1c (record +0x1304), Palette = drawable +0x122a (record +0x1200, 256 bytes, used
// when drawable +0x29 is set). The Xbox (TU 0x821c3cc0 update, 0x821c4588 draw) builds the same constants. The log
// line gives the view distance (game units) where the palette first leaves 0 and where it reaches 50 %: nearer
// than that nothing is blurred, on the Xbox as on the PC.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#include "TruDoF_cine.h"

namespace {

const char kVersion[] = "0.2.2";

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

// Cinematic=1: frame draw, the call of the game's own cutscene focus (ecx = cutscene object, never 0 here)
const DWORD kCineCall = 0x005da13c;
const BYTE kCineCallBytes[5] = {0xe8, 0x7f, 0xaa, 0xe7, 0xff};
const DWORD kCineFocus = 0x00454bc0;
const BYTE kCineFocusBytes[5] = {0xe9, 0x0b, 0xfc, 0xff, 0xff};  // jmp 0x4547d0
const DWORD kAspect = 0x005bfdc0;        // float (), aspect ratio of the picture
const BYTE kAspectBytes[6] = {0x51, 0xa1, 0xe4, 0x75, 0xad, 0x00};
const DWORD kActiveCamera = 0x00e80534;
const DWORD kRenderDevice = 0x00a1407c;  // +0xfdd4 = effect manager (0 = none)

double g_radiusScale = 1.15;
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
    // composite of the last draw
    bool have;
    float amount, focusNear, focusFar, camNear, camFar;
    unsigned char depthPath, colourPath;
    int onsetIdx, halfIdx;
    DWORD tint;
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
    if (g_n.have) {
        // palette index i is read at t = i / 255 (256-texel lookup, linear in t)
        float range = g_n.focusFar - g_n.focusNear;
        float onset = g_n.onsetIdx < 0 ? -1.0f : g_n.focusNear + range * (float)g_n.onsetIdx / 255.0f;
        float half = g_n.halfIdx < 0 ? -1.0f : g_n.focusNear + range * (float)g_n.halfIdx / 255.0f;
        Log("probe composite (last draw): amount %.3f (alpha %d/255), focus %.1f .. %.1f, camera near / far %.1f / "
            "%.1f, depth palette %u, colour curves %u, palette > 0 from index %d = %.0f units, >= 50 %% from index %d = "
            "%.0f units, tint 0x%06lx",
            g_n.amount, (int)(g_n.amount * 255.0f), g_n.focusNear, g_n.focusFar, g_n.camNear, g_n.camFar,
            g_n.depthPath, g_n.colourPath, g_n.onsetIdx, onset, g_n.halfIdx, half, g_n.tint & 0xffffff);
    }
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

void ReadComposite(const BYTE *drawable) {
    if (!Readable(reinterpret_cast<DWORD>(drawable), 0x132a)) return;
    g_n.have = true;
    g_n.focusNear = *reinterpret_cast<const float *>(drawable + 0x14);
    g_n.focusFar = *reinterpret_cast<const float *>(drawable + 0x18);
    float amount = *reinterpret_cast<const float *>(drawable + 0x1c);
    g_n.amount = amount < 0.0f ? 0.0f : (amount > 1.0f ? 1.0f : amount);
    g_n.tint = *reinterpret_cast<const DWORD *>(drawable + 0x24);
    g_n.colourPath = drawable[0x28];
    g_n.depthPath = drawable[0x29];
    g_n.onsetIdx = g_n.halfIdx = -1;
    if (g_n.depthPath) {
        const BYTE *palette = drawable + 0x122a;
        for (int i = 0; i < 256; ++i) {
            if (g_n.onsetIdx < 0 && palette[i] > 0) g_n.onsetIdx = i;
            if (g_n.halfIdx < 0 && palette[i] >= 128) { g_n.halfIdx = i; break; }
        }
    }
    g_n.camNear = g_n.camFar = -1.0f;
    const BYTE *scene = *reinterpret_cast<const BYTE *const *>(drawable + 4);
    if (scene && Readable(reinterpret_cast<DWORD>(scene) + 0x38, 8)) {
        g_n.camNear = *reinterpret_cast<const float *>(scene + 0x38);
        g_n.camFar = *reinterpret_cast<const float *>(scene + 0x3c);
    }
}

void __cdecl OnDraw(const BYTE *drawable) {
    ++g_n.draws;
    if (drawable) {
        ReadComposite(drawable);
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

// ---------------------------------------------------------------- cutscene focus

float g_strength = 1.0f;
dofcine::State g_cine;
LARGE_INTEGER g_cineLast, g_cineFreq;
bool g_cineBroken;
unsigned g_cineShots, g_cineFrames;

BYTE *CineEffect(unsigned at) {
    const BYTE *device = *reinterpret_cast<const BYTE *const *>(kRenderDevice);
    const BYTE *dm = *reinterpret_cast<const BYTE *const *>(kDeviceManager);
    if (!device || !dm || !dm[0x181] || !dm[0x182]) return nullptr;  // the game's own switches
    BYTE *manager = *reinterpret_cast<BYTE *const *>(device + 0xfdd4);
    if (!manager || !manager[0]) return nullptr;
    BYTE *effect = *reinterpret_cast<BYTE **>(manager + at);
    return effect && dofx::Field<void *>(effect, dofx::kLookup) ? effect : nullptr;
}

void CineStep(const BYTE *cine) {
    const BYTE *camera = *reinterpret_cast<const BYTE *const *>(kActiveCamera);
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    float dt = static_cast<float>(now.QuadPart - g_cineLast.QuadPart) / static_cast<float>(g_cineFreq.QuadPart);
    g_cineLast = now;
    if (!camera || !dofcine::Playing(cine)) {
        g_cine.on = false;
        return;
    }
    if (dt > 0.5f) g_cine.on = false;  // another cutscene, or back from a pause: no focus pull from the old shot
    dofcine::Shot shot;
    bool cut = false, wasOn = g_cine.on;
    unsigned before = g_cine.id;
    float aspect = reinterpret_cast<float(__cdecl *)()>(kAspect)();
    bool write = dofcine::Step(cine, camera, aspect, g_strength, dt, &g_cine, &shot, &cut);
    BYTE *first = write ? CineEffect(0xc) : nullptr;
    if (first) {
        BYTE *second = CineEffect(0x10);
        if (second) dofx::Off(second);
        dofx::Focus(first, g_cine.focus, dofcine::kSharpRange, g_cine.blur, dofcine::AmountFor(g_cine.blur));
        ++g_cineFrames;
    }
    if (((cut && !wasOn) || shot.id != before) && g_cineShots < 400) {
        ++g_cineShots;
        if (shot.actor < 0) Log("cutscene frame %d: nobody in the shot, %s", dofcine::At<int>(cine, dofcine::kFrame),
                                write ? "the focus stays where it was" : "the scene's own depth of field");
        else Log("cutscene frame %d: focus on actor %d (id %d) at %.0f, half height of the frame there %.0f, blur %.2f%s",
                 dofcine::At<int>(cine, dofcine::kFrame), shot.actor, static_cast<int>(shot.id), shot.depth, shot.framing,
                 g_cine.blur, first ? "" : (write ? " (the effect is not available)" : " (too little: not drawn)"));
    }
}

int CineFilter(unsigned code) {
    Log("cutscene focus: exception 0x%08x - off for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

void __fastcall CineDetour(BYTE *cine) {
    reinterpret_cast<void(__fastcall *)(BYTE *)>(kCineFocus)(cine);
    if (g_cineBroken) return;
    __try {
        CineStep(cine);
    } __except (CineFilter(GetExceptionCode())) {
        g_cineBroken = true;
    }
}

void InstallCinematic() {
    if (!Holds(kCineCall, kCineCallBytes, sizeof(kCineCallBytes)) ||
        !Holds(kCineFocus, kCineFocusBytes, sizeof(kCineFocusBytes)) ||
        !Holds(kAspect, kAspectBytes, sizeof(kAspectBytes))) {
        Log("cutscene focus refused: bytes at 0x%08lx / 0x%08lx / 0x%08lx differ", kCineCall, kCineFocus, kAspect);
        return;
    }
    QueryPerformanceFrequency(&g_cineFreq);
    const DWORD to = reinterpret_cast<DWORD>(&CineDetour) - (kCineCall + 5);
    if (!Write(kCineCall + 1, &to, sizeof(to))) {
        Log("cutscene focus: VirtualProtect failed at 0x%08lx (%lu)", kCineCall, GetLastError());
        return;
    }
    Log("cutscene focus on: strength %.2f", g_strength);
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
    GetPrivateProfileStringA("DoF", "RadiusScale", "1.15", text, sizeof(text), ini);
    double scale = atof(text);
    int cinematic = GetPrivateProfileIntA("DoF", "Cinematic", 0, ini);
    char strength[32];
    GetPrivateProfileStringA("DoF", "CinematicStrength", "1.0", strength, sizeof(strength), ini);
    g_strength = static_cast<float>(atof(strength));
    if (!(g_strength > 0.0f && g_strength <= 2.0f)) g_strength = 1.0f;
    Log("TruDoF %s - Enabled %d RadiusScale %s Cinematic %d CinematicStrength %s Probe %d", kVersion, enabled, text,
        cinematic, strength, probe);
    if (probe) InstallProbe();
    if (cinematic) InstallCinematic();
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
