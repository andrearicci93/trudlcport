// TruFlashParity.asi: the flashlight's shadow the way the Xbox does it (sites in flash_parity_site.h).
// Test build for work/ws/flashlight_shadow: proof of the finding, meant as input for TruFlashShadow.
//  - the shadow stays on, as the level's byte says (the 40-byte site)
//  - FlashFirst: a draw takes three casting lights at most (Xbox seven); the flashlight is not the one left out
//  - AllZones (an addition, off): the spot with its shadow in bright zones too, where the game uses a point light
// The log says where the game has a dark zone, and whether the flashlight's shadow map is drawn.
// The bytes are checked first; on any difference nothing is patched. In-memory only: removing the .asi undoes it.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "flash_parity_site.h"
#include "SaveTarget.h"

namespace {

typedef unsigned char Byte;
char g_log[MAX_PATH];
char g_dir[MAX_PATH];
int g_flashFirst = 1, g_allZones = 0, g_texture = 0, g_pairs = 0;

const DWORD kZoneFlag = 0x00ed00aa, kMode = 0x00ecfc78, kArea = 0x00e7f0c0, kPlayer = 0x00e7f094;
const int kReattach = 15;  // frames after a zone or unit change before the spot is made again (AllZones)

template <class T> T &At(DWORD a) { return *reinterpret_cast<T *>(a); }

void Log(const char *fmt, ...) {
    FILE *f = nullptr;
    if (fopen_s(&f, g_log, "a") || !f) return;
    SYSTEMTIME t;
    GetLocalTime(&t);
    fprintf(f, "%02d:%02d:%02d.%03d ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

// ---- state of the running game ------------------------------------------------------------------------------------
DWORD g_light = 0, g_lightTick = 0;  // the spot's render light, and when the game last updated it
int g_levelShadow = 0;
struct Counts { long frames, spot, mapped, draws, crowded, moved; } g_n;
bool g_mapped = false;  // the spot's shadow map was asked for since the last frame

// Pairs: a picture of the scene with the shadow, then the shadow off for a few frames, and a second picture
const int kPairGap = 10000, kOffFrames = 3;     // ms between two pairs; the pictures may lag behind the update by a frame
int g_pairDone = 0, g_off = 0, g_litDraws = 0;  // g_off: 0 = normal, else frames with the shadow off so far
DWORD g_pairTick = 0;
char g_pairName[16];

void ReadArea(char (&out)[40]) {
    const char *src = reinterpret_cast<const char *>(kArea);
    int i = 0;
    for (; i < 39 && src[i] > 32 && src[i] < 127; ++i) out[i] = src[i];
    out[i] = 0;
}

// after SetCastShadow in UpdateLight, once per frame while the spot exists
void __fastcall OnUpdate(DWORD iface) {
    g_light = At<DWORD>(iface + 0xc);
    g_lightTick = GetTickCount();
    g_levelShadow = At<Byte>(g_light + 0xc5) & 4 ? 1 : 0;
    ++g_n.spot;
    if (g_off) {
        reinterpret_cast<void(__thiscall *)(DWORD, DWORD)>(At<DWORD>(At<DWORD>(iface) + 0x58))(iface, 0);
        ++g_off;
    }
    if (g_texture) return;
    // render light -> resource -> SetTexture(0), as the game does on PC
    DWORD res = reinterpret_cast<DWORD(__thiscall *)(DWORD)>(At<DWORD>(At<DWORD>(g_light) + 0x1c))(g_light);
    reinterpret_cast<void(__thiscall *)(DWORD, DWORD)>(At<DWORD>(At<DWORD>(res) + 0x20))(res, 0);
}

bool Casts(DWORD light) {
    return (reinterpret_cast<DWORD(__thiscall *)(DWORD)>(At<DWORD>(At<DWORD>(light) + 0x50))(light) & 0xff) != 0;
}

typedef void(__thiscall *SetLightsFn)(DWORD, const DWORD *, DWORD, const DWORD *, DWORD, DWORD);

void __fastcall OnSetLights(DWORD scene, DWORD, const DWORD *all, DWORD n, const DWORD *casting, DWORD nc, DWORD x) {
    DWORD list[64];
    if (g_light && n && n <= 64 && GetTickCount() - g_lightTick < 250) {
        DWORD at = 0;
        while (at < n && all[at] != g_light) ++at;
        if (at < n) {
            ++g_n.draws; ++g_litDraws;
            DWORD inst = At<DWORD>(g_light + 0x18);
            if (inst && At<Byte>(inst + 0x65)) g_mapped = true;
            int before = 0;
            for (DWORD i = 0; i < at; ++i) before += Casts(all[i]);
            if (before >= 3 && Casts(g_light)) {
                ++g_n.crowded;
                if (g_flashFirst) {
                    list[0] = g_light;
                    for (DWORD i = 0, k = 1; i < n; ++i) if (i != at) list[k++] = all[i];
                    all = list;
                    ++g_n.moved;
                }
            }
        }
    }
    reinterpret_cast<SetLightsFn>(0x00505530)(scene, all, n, casting, nc, x);
}

// right before scene list 0x400 (transparent things): the opaque scene is complete in render target 0
void SavePicture(const char *what) {
    IDirect3DDevice9 *dev = At<IDirect3DDevice9 *>(At<DWORD>(At<DWORD>(0x00ad75e4) + 0x284) + 0xc);
    IDirect3DSurface9 *rt = nullptr;
    if (!dev || FAILED(dev->GetRenderTarget(0, &rt)) || !rt) return;
    char path[MAX_PATH + 40];
    CreateDirectoryA(g_dir, nullptr);
    sprintf_s(path, "%s\\%s_%s.bmp", g_dir, g_pairName, what);
    Log("pair %d of %d: %s %s, draws lit by the flashlight %d", g_pairDone + 1, g_pairs, path, SaveTarget(dev, rt, path) ? "saved" : "FAILED",
        g_litDraws);
    rt->Release();
}

void __fastcall OnList400(DWORD scene) {
    if (g_pairDone < g_pairs && g_litDraws && !At<DWORD>(scene + 0x1c0)) {
        DWORD now = GetTickCount();
        if (!g_off && g_mapped && now - g_pairTick > kPairGap) {
            SYSTEMTIME t;
            GetLocalTime(&t);
            sprintf_s(g_pairName, "%02d%02d%02d", t.wHour, t.wMinute, t.wSecond);
            SavePicture("1_shadow");
            g_off = 1;
        } else if (g_off > kOffFrames) {
            SavePicture("2_no_shadow");
            g_off = 0; ++g_pairDone; g_pairTick = now;
        }
        g_litDraws = 0;
    }
    reinterpret_cast<void(__fastcall *)(DWORD)>(0x00512f30)(scene);
}

Byte g_dark = 0;  // what the mode picker reads instead of the game's flag

// the mode picker, once per frame while the flashlight is on
void __cdecl OnPick() {
    static char area[40] = "";
    static int zone = -1, mode = -1, wait = 0;
    static float last[3];
    static DWORD tick = 0;
    ++g_n.frames;
    if (g_mapped) ++g_n.mapped;
    g_mapped = false;
    char now[40];
    ReadArea(now);
    int z = At<Byte>(kZoneFlag) != 0, m = At<int>(kMode);
    g_dark = static_cast<Byte>(z || g_allZones);
    if (z != zone || strcmp(now, area))
        Log("area %s: %s zone%s", now, z ? "DARK" : "bright", z ? " - the flashlight has its shadow here" :
            g_allZones ? " - no shadow in the game, AllZones adds it" : " - no flashlight shadow, as on the Xbox");
    if (m != mode) Log("flashlight mode %d (0 off, 1 point light, 2 spot with shadow)", m);
    if (g_allZones) {
        // the game attaches the spot to Lara when it goes from mode 1 to 2; staying in 2 it would be left at the line
        bool jump = false;
        if (DWORD lara = At<DWORD>(kPlayer)) {
            const float *p = &At<float>(lara + 0x20);
            float d = 0;
            for (int i = 0; i < 3; ++i) { d += (p[i] - last[i]) * (p[i] - last[i]); last[i] = p[i]; }
            jump = d > 1500.0f * 1500.0f;
        }
        if (m == 2 && ((zone >= 0 && z != zone) || jump)) wait = kReattach;
        if (wait && !--wait && m == 2) { At<int>(kMode) = m = 1; Log("spot attached again"); }
    }
    zone = z; mode = m; strcpy_s(area, now);
    DWORD t = GetTickCount();
    if (t - tick < 5000) return;
    if (tick)
        Log("on for %ld frames: spot %ld, casting %d, shadow map drawn in %ld | draws lit by it %ld, with 3 or more other "
            "casting lights %ld, moved to the front %ld", g_n.frames, g_n.spot, g_levelShadow, g_n.mapped, g_n.draws,
            g_n.crowded, g_n.moved);
    tick = t;
    memset(&g_n, 0, sizeof(g_n));
}

__declspec(naked) void PickStub() {
    __asm {
        pushad
        call OnPick
        popad
        cmp byte ptr [g_dark], 0
        ret
    }
}

// ---- install --------------------------------------------------------------------------------------------------------
bool Holds(unsigned at, const unsigned char *bytes, size_t n) {
    MEMORY_BASIC_INFORMATION mbi;
    void *p = reinterpret_cast<void *>(at);
    return VirtualQuery(p, &mbi, sizeof(mbi)) && mbi.State == MEM_COMMIT && !(mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) &&
           !memcmp(p, bytes, n);
}

bool Write(unsigned at, const Byte *bytes, size_t n) {
    void *p = reinterpret_cast<void *>(at);
    DWORD old;
    if (!VirtualProtect(p, n, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(p, bytes, n);
    VirtualProtect(p, n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), p, n);
    return true;
}

void PutCall(Byte *code, unsigned at, const void *to) {
    code[0] = 0xe8;
    DWORD rel = reinterpret_cast<DWORD>(to) - (at + 5);
    memcpy(code + 1, &rel, 4);
}

void Install(HMODULE self) {
    using namespace flash_parity;
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    char *dot = n && n < MAX_PATH ? strrchr(ini, '.') : nullptr;
    if (!dot || strlen(dot) != 4) return;
    strcpy_s(dot, 5, ".log");
    strcpy_s(g_log, ini);
    strcpy_s(dot, 5, ".ini");
    if (!GetPrivateProfileIntA("FlashParity", "Enabled", 0, ini)) return Log("TruFlashParity 0.2: off (Enabled=0)");
    g_texture = GetPrivateProfileIntA("FlashParity", "BeamTexture", 0, ini) != 0;
    g_flashFirst = GetPrivateProfileIntA("FlashParity", "FlashFirst", 1, ini) != 0;
    g_allZones = GetPrivateProfileIntA("FlashParity", "AllZones", 0, ini) != 0;
    g_pairs = GetPrivateProfileIntA("FlashParity", "Pairs", 0, ini);
    strcpy_s(g_dir, ini);
    g_dir[strlen(g_dir) - 4] = 0;
    if (g_pairs && !Holds(kListSite, kList, sizeof(kList))) { Log("Pairs off: 0x%08x does not hold the expected bytes", kListSite); g_pairs = 0; }
    if (!Holds(kSite, kStock, kSize) || !Holds(kLightsSite, kLights, sizeof(kLights)) || !Holds(kZoneSite, kZone, sizeof(kZone)))
        return Log("TruFlashParity 0.2: a site does not hold the expected bytes: nothing patched");
    // SetCastShadow(level byte) as in kShadow, then mov ecx, edi / call OnUpdate / jmp to the end of the site
    Byte site[kSize];
    memset(site, 0x90, kSize);
    memcpy(site, kShadow, 15);
    site[15] = 0x8b; site[16] = 0xcf;
    PutCall(site + 17, kSite + 17, reinterpret_cast<const void *>(&OnUpdate));
    site[22] = 0xeb; site[23] = kSize - 24;
    Byte lights[5], zone[7] = {0, 0, 0, 0, 0, 0x90, 0x90};
    PutCall(lights, kLightsSite, reinterpret_cast<const void *>(&OnSetLights));
    PutCall(zone, kZoneSite, reinterpret_cast<const void *>(&PickStub));
    Byte list[5];
    PutCall(list, kListSite, reinterpret_cast<const void *>(&OnList400));
    if (g_pairs) Write(kListSite, list, sizeof(list));
    bool ok = Write(kSite, site, kSize) && Write(kLightsSite, lights, sizeof(lights)) && Write(kZoneSite, zone, sizeof(zone));
    Log("TruFlashParity 0.2.1: %s - FlashFirst %d, AllZones %d, BeamTexture %d, Pairs %d", ok ? "active" : "VirtualProtect failed",
        g_flashFirst, g_allZones, g_texture, g_pairs);
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE self, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(self);
        Install(self);
    }
    return TRUE;
}
