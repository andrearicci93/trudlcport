// TruMotionBlur - Xbox per-object motion blur for the PC port of Tomb Raider: Underworld (parity extra, off by default).
// Findings: docs/ENGINE.md 17.5. Shaders: tools/motion_blur_shaders.py (own assembly, proven equal to the Xbox ones).
//
// 0.1 = probe build for the in-game gates of docs/INVESTIGATION.md 20 (no rendering change):
//   T0  script switch: every call of the PC NtGlobalEffect bool setter 0x5bfe00 (byte 0x8aa838) is logged
//   T1  per frame: InstanceDrawable draws, objects with the Xbox motion-blur flag, gate results; with ApplyFlag=1 the
//       PC also passes the Xbox gate to SetMotionBlur (RenderModelInstance slot 0x34, nothing on the PC reads it) and
//       the probe logs the skin-palette size of the flagged batches (VS c85, 4 registers per bone)
//   T3  per main-scene frame: engine DepthBuffer / BackBuffer textures present, water list count; once: depth-stencil
//       and render-target formats, INTZ support
// Every site is compared with the expected bytes first; on a mismatch nothing is written.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

namespace {

const char kVersion[] = "0.1 (probe)";

// ---------------------------------------------------------------------------------------------------- sites
struct Site { DWORD va; BYTE len; BYTE orig[10]; const char *what; };
const Site kGate1   = {0x5bbbd5, 5, {0x83, 0xc4, 0x0c, 0x6a, 0x00}, "add esp,0Ch / push 0 before SetMotionBlur (instance)"};
const Site kGate2   = {0x5bbe2a, 5, {0x83, 0xc4, 0x0c, 0x6a, 0x00}, "add esp,0Ch / push 0 before SetMotionBlur (attachments)"};
const Site kSwitch  = {0x5bfe00, 10, {0x8a, 0x44, 0x24, 0x04, 0xa2, 0x38, 0xa8, 0x8a, 0x00, 0xc3}, "NtGlobalEffect bool setter -> byte 0x8aa838"};
const Site kModel   = {0x50f4a0, 9, {0x83, 0xec, 0x0c, 0x8b, 0x15, 0xe4, 0x75, 0xad, 0x00}, "PCModelDrawable per-pass draw (prologue)"};
const Site kVSConst = {0x5269b0, 5, {0x0f, 0xb7, 0x54, 0x24, 0x0c}, "SetVertexShaderConstantF wrapper (prologue)"};
const Site kPass400 = {0x512f30, 5, {0xa1, 0xe4, 0x75, 0xad, 0x00}, "scene list 0x400 (prologue)"};

const DWORD kSwitchByte = 0x8aa838;     // written by the script setter, read by nothing on the PC
const DWORD kSequence = 0xe7f1c0;       // gameTracker+0x138 (Xbox gate: blur only when 0)
const DWORD kRenderGlobal = 0xad75e4;   // [[kRenderGlobal]+0x284]+0xc = IDirect3DDevice9*

// ---------------------------------------------------------------------------------------------------- settings, log
int g_enabled = 0, g_applyFlag = 0, g_logFrames = 600;
char g_logPath[MAX_PATH];
CRITICAL_SECTION g_logLock;

void Log(const char *fmt, ...) {
    EnterCriticalSection(&g_logLock);
    FILE *f = nullptr;
    if (fopen_s(&f, g_logPath, "a") == 0 && f) {
        SYSTEMTIME t; GetLocalTime(&t);
        fprintf(f, "%02d:%02d:%02d.%03d ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
        va_list a; va_start(a, fmt); vfprintf(f, fmt, a); va_end(a);
        fputc('\n', f); fclose(f);
    }
    LeaveCriticalSection(&g_logLock);
}

// ---------------------------------------------------------------------------------------------------- statistics
volatile LONG g_draws, g_flagged, g_gateOn, g_switchCalls, g_lastSwitch = -1;
volatile LONG g_flaggedBatches, g_maxBones, g_bones40;
LONG g_frames, g_depthPresent, g_backPresent, g_waterFrames;
bool g_formatsLogged;

// read a dword chain without faulting
bool ReadDword(DWORD a, DWORD *out) {
    __try { *out = *reinterpret_cast<volatile DWORD *>(a); return true; }
    __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
}

// the Xbox gate: object flag bit 7 of [[[drawable+4]+0x10]+0]+8, script switch, no active sequence
int __cdecl Gate(DWORD drawable) {
    InterlockedIncrement(&g_draws);
    DWORD inst, obj, root, flags, seq = 0;
    if (!ReadDword(drawable + 4, &inst) || !inst || !ReadDword(inst + 0x10, &obj) || !obj ||
        !ReadDword(obj, &root) || !root || !ReadDword(root + 8, &flags)) return 0;
    if (!(flags & 0x80)) return 0;
    InterlockedIncrement(&g_flagged);
    ReadDword(kSequence, &seq);
    const bool sw = *reinterpret_cast<volatile BYTE *>(kSwitchByte) != 0;
    if (!sw || seq) return 0;
    InterlockedIncrement(&g_gateOn);
    return g_applyFlag ? 1 : 0;
}

// replaces "add esp,0Ch / push 0" (5 bytes) by a call; eax (the slot 0x34 target) and ecx, edx are preserved
__declspec(naked) void GateStub() {
    __asm {
        push eax
        push ecx
        push edx
        push ebx                // InstanceDrawable
        call Gate
        add esp, 4
        mov [esp + 24], eax     // the argument SetMotionBlur gets (where "push 0" put it)
        mov eax, [esp + 12]     // return address
        mov [esp + 20], eax
        pop edx
        pop ecx
        pop eax
        add esp, 8
        ret
    }
}

void __cdecl ScriptSwitch(BYTE v) {
    *reinterpret_cast<volatile BYTE *>(kSwitchByte) = v;
    InterlockedIncrement(&g_switchCalls);
    LONG prev = InterlockedExchange(&g_lastSwitch, v);
    if (prev != v) Log("T0 script switch (NtGlobalEffect bool setter) -> %u", v);
}

// trampolines (original prologue + jmp back), filled at install
typedef void(__fastcall *ModelDrawFn)(DWORD, DWORD, DWORD, DWORD);
typedef void(__fastcall *VSConstFn)(DWORD, DWORD, DWORD, const float *, DWORD);
typedef void(__fastcall *Pass400Fn)(DWORD);
ModelDrawFn g_modelDraw; VSConstFn g_vsConst; Pass400Fn g_pass400;
volatile LONG g_inFlagged;

void __fastcall ModelDraw(DWORD self, DWORD edx, DWORD pass, DWORD ctx) {
    DWORD extras = 0;
    BYTE on = 0;
    if (ReadDword(self + 0x14, &extras) && extras) on = *reinterpret_cast<volatile BYTE *>(extras + 0x88);
    if (on && (pass == 0x80 || pass == 0x200)) {
        InterlockedIncrement(&g_flaggedBatches);
        g_inFlagged = 1;
        g_modelDraw(self, edx, pass, ctx);
        g_inFlagged = 0;
        return;
    }
    g_modelDraw(self, edx, pass, ctx);
}

void __fastcall VSConst(DWORD self, DWORD edx, DWORD reg, const float *data, DWORD count) {
    if (g_inFlagged && (reg & 0xffff) == 0x55) {
        LONG bones = static_cast<LONG>((count & 0xffff) / 4);
        LONG m = g_maxBones;
        while (bones > m && InterlockedCompareExchange(&g_maxBones, bones, m) != m) m = g_maxBones;
        if (bones > 40) InterlockedIncrement(&g_bones40);
    }
    g_vsConst(self, edx, reg, data, count);
}

IDirect3DDevice9 *Device() {
    DWORD g, r, dev;
    if (!ReadDword(kRenderGlobal, &g) || !g || !ReadDword(g + 0x284, &r) || !r || !ReadDword(r + 0xc, &dev)) return nullptr;
    return reinterpret_cast<IDirect3DDevice9 *>(dev);
}

void LogFormats() {
    IDirect3DDevice9 *dev = Device();
    if (!dev) return;
    g_formatsLogged = true;
    IDirect3DSurface9 *ds = nullptr, *rt = nullptr;
    D3DSURFACE_DESC dd = {}, rd = {};
    if (SUCCEEDED(dev->GetDepthStencilSurface(&ds)) && ds) { ds->GetDesc(&dd); ds->Release(); }
    if (SUCCEEDED(dev->GetRenderTarget(0, &rt)) && rt) { rt->GetDesc(&rd); rt->Release(); }
    IDirect3D9 *d3d = nullptr;
    HRESULT intz = E_FAIL, rawz = E_FAIL;
    if (SUCCEEDED(dev->GetDirect3D(&d3d)) && d3d) {
        intz = d3d->CheckDeviceFormat(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, D3DFMT_X8R8G8B8, D3DUSAGE_DEPTHSTENCIL,
                                      D3DRTYPE_TEXTURE, static_cast<D3DFORMAT>(MAKEFOURCC('I', 'N', 'T', 'Z')));
        rawz = d3d->CheckDeviceFormat(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, D3DFMT_X8R8G8B8, D3DUSAGE_DEPTHSTENCIL,
                                      D3DRTYPE_TEXTURE, static_cast<D3DFORMAT>(MAKEFOURCC('R', 'A', 'W', 'Z')));
        d3d->Release();
    }
    Log("T3 formats: depth-stencil fmt %d %ux%u ms %d; render target 0 fmt %d %ux%u; INTZ %s; RAWZ %s", dd.Format, dd.Width,
        dd.Height, dd.MultiSampleType, rd.Format, rd.Width, rd.Height, SUCCEEDED(intz) ? "yes" : "no", SUCCEEDED(rawz) ? "yes" : "no");
}

void __fastcall Pass400(DWORD scene) {
    DWORD sub = 1, depth = 0, back = 0, water = 0;
    ReadDword(scene + 0x1c0, &sub);
    if (!sub) {
        ReadDword(scene + 0x494, &depth); ReadDword(scene + 0x490, &back); ReadDword(scene + 0x654, &water);
        ++g_frames;
        if (depth) ++g_depthPresent;
        if (back) ++g_backPresent;
        if (water) ++g_waterFrames;
        if (!g_formatsLogged) LogFormats();
        if (g_frames % g_logFrames == 0) {
            LONG draws = InterlockedExchange(&g_draws, 0), fl = InterlockedExchange(&g_flagged, 0), on = InterlockedExchange(&g_gateOn, 0);
            LONG fb = InterlockedExchange(&g_flaggedBatches, 0), b40 = InterlockedExchange(&g_bones40, 0);
            DWORD seq = 0; ReadDword(kSequence, &seq);
            Log("T1 %ld frames: instance draws %ld, flagged objects %ld, gate on %ld (ApplyFlag %d); flagged batches %ld, max bones %ld, "
                "batches > 40 bones %ld | T0 switch byte %u, setter calls %ld, sequence %08lx | T3 DepthBuffer %ld/%ld frames, "
                "BackBuffer %ld, water list %ld", static_cast<long>(g_logFrames), draws, fl, on, g_applyFlag, fb, g_maxBones, b40,
                *reinterpret_cast<volatile BYTE *>(kSwitchByte), g_switchCalls, seq, g_depthPresent, static_cast<long>(g_logFrames),
                g_backPresent, g_waterFrames);
            g_depthPresent = g_backPresent = g_waterFrames = 0;
        }
    }
    g_pass400(scene);
}

// ---------------------------------------------------------------------------------------------------- patching
bool Matches(const Site &s) {
    __try { return memcmp(reinterpret_cast<const void *>(s.va), s.orig, s.len) == 0; }
    __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
}

void WriteJump(DWORD at, BYTE op, const void *to, int len) {
    DWORD old;
    VirtualProtect(reinterpret_cast<void *>(at), len, PAGE_EXECUTE_READWRITE, &old);
    BYTE *p = reinterpret_cast<BYTE *>(at);
    p[0] = op;
    *reinterpret_cast<LONG *>(p + 1) = static_cast<LONG>(reinterpret_cast<DWORD>(to) - (at + 5));
    for (int i = 5; i < len; ++i) p[i] = 0x90;
    VirtualProtect(reinterpret_cast<void *>(at), len, old, &old);
    FlushInstructionCache(GetCurrentProcess(), p, len);
}

// copy the prologue (no relative operands at these sites) + jmp back; then redirect the original to `hook`
void *Detour(const Site &s, const void *hook) {
    BYTE *t = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!t) return nullptr;
    memcpy(t, s.orig, s.len);
    t[s.len] = 0xe9;
    *reinterpret_cast<LONG *>(t + s.len + 1) = static_cast<LONG>((s.va + s.len) - (reinterpret_cast<DWORD>(t) + s.len + 5));
    WriteJump(s.va, 0xe9, hook, s.len);
    return t;
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    GetModuleFileNameA(self, ini, MAX_PATH);
    char *dot = strrchr(ini, '.');
    if (dot) *dot = 0;
    sprintf_s(g_logPath, "%s.log", ini);
    strcat_s(ini, ".ini");
    g_enabled = GetPrivateProfileIntA("MotionBlur", "Enabled", 0, ini);
    g_applyFlag = GetPrivateProfileIntA("MotionBlur", "ApplyFlag", 0, ini);
    g_logFrames = GetPrivateProfileIntA("MotionBlur", "LogFrames", 600, ini);
    if (g_logFrames < 30) g_logFrames = 30;
    if (!g_enabled) return;
    Log("TruMotionBlur %s: ApplyFlag %d LogFrames %d", kVersion, g_applyFlag, g_logFrames);
    const Site *all[] = {&kGate1, &kGate2, &kSwitch, &kModel, &kVSConst, &kPass400};
    for (const Site *s : all) {
        if (!Matches(*s)) { Log("site 0x%08lx (%s) differs from the expected bytes: nothing patched", s->va, s->what); return; }
    }
    WriteJump(kGate1.va, 0xe8, reinterpret_cast<const void *>(&GateStub), kGate1.len);
    WriteJump(kGate2.va, 0xe8, reinterpret_cast<const void *>(&GateStub), kGate2.len);
    WriteJump(kSwitch.va, 0xe9, reinterpret_cast<const void *>(&ScriptSwitch), kSwitch.len);
    g_modelDraw = reinterpret_cast<ModelDrawFn>(Detour(kModel, reinterpret_cast<const void *>(&ModelDraw)));
    g_vsConst = reinterpret_cast<VSConstFn>(Detour(kVSConst, reinterpret_cast<const void *>(&VSConst)));
    g_pass400 = reinterpret_cast<Pass400Fn>(Detour(kPass400, reinterpret_cast<const void *>(&Pass400)));
    Log("patched 6 sites; initial switch byte %u", *reinterpret_cast<volatile BYTE *>(kSwitchByte));
}

}  // namespace

BOOL WINAPI DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        InitializeCriticalSection(&g_logLock);
        Install(module);
    }
    return TRUE;
}
