// TruXboxGamma 0.2.2 - Xbox 360 colour profile extra for Tomb Raider: Underworld (Steam PC 1.1, D3D9 x86).
// 0.2.2 logs adapter / presentation parameters and, by default (GdiFallback=1), also sets the selected ramp with GDI
// SetDeviceGammaRamp on the game monitor's DC. One player report on an RTX 5050 laptop: the D3D9 ramp read-back
// matched the captured ramp but the screen did not change; the GDI ramp read-back matched and was visible. The exact
// cause was not established (hypothesis: the D3D9 ramp did not reach the panel through that display path).
// MIT License (see LICENSE in the repository root).
//
// Applies the Xbox 360 DC_LUT gamma ramp captured from a gameplay GPU trace in Xenia canary:
//   534307EC_6385.xtr - one gameplay frame, title 0x534307EC, canary_experimental@ff7fc3b,
//   d3d12_edram_rov=false, draw_resolution_scale_x/y=1.
//   kGammaRamp at frame start (0x1710): 256 x DC_LUT_30_COLOR + 128 x 3 DC_LUT_PWL_DATA.
//   The 256 entries are R=G=B, strictly increasing, 0..1023, not linear (concave, below linear).
//   The PWL table is Xenia's untouched default. A launch-time streaming trace showed the linear
//   default ramp (0,4,8,12,...), so the game sets this table before / at gameplay.
// PC 16-bit mapping: out16 = round(v10 * 65535 / 1023); [0,64,128,192,255] = [0,12428,29661,47534,65535].
//
// Hooks: the exe's GetProcAddress import slot (it answers "Direct3DCreate9" with this plugin; the export's own
// code is never patched, so wrappers - dxwrapper, dgVoodoo, DXVK - and overlays keep working), IDirect3D9::
// CreateDevice (vt[16]), IDirect3DDevice9::Reset (vt[16]) and IDirect3DDevice9::SetGammaRamp (vt[21]). Every successful
// CreateDevice applies the ramp: the game recreates its device when entering gameplay and when regaining focus,
// sometimes reusing the same pointer. While enabled, external SetGammaRamp calls are redirected to the captured
// ramp: the game sets its own PC gamma ramp right after device creation, which otherwise overwrites ours. The
// 50 ms thread also re-applies the ramp when the game regains the foreground (the Windows-key path can regain
// focus without a device recreate). Enabled in TruXboxGamma.ini decides at start; no hotkey is used by default.
// An optional comparison hotkey (ToggleKey, 0 = off) is polled in the same thread.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")

static const uint16_t kXboxGammaRamp256[256] = {
    0, 64, 192, 256, 384, 448, 512, 641, 705, 833, 897, 961, 1089, 1153, 1281, 1409,
    1537, 1666, 1794, 1922, 2050, 2178, 2370, 2498, 2691, 2883, 3011, 3203, 3395, 3587, 3780, 4036,
    4228, 4484, 4676, 4933, 5189, 5445, 5701, 5958, 6214, 6470, 6726, 6983, 7239, 7495, 7751, 8008,
    8264, 8520, 8776, 9033, 9289, 9545, 9801, 10058, 10314, 10570, 10826, 11083, 11339, 11595, 11851, 12108,
    12428, 12684, 12940, 13261, 13517, 13773, 14029, 14286, 14542, 14798, 15054, 15311, 15631, 15887, 16144, 16400,
    16656, 16912, 17169, 17425, 17745, 18001, 18258, 18514, 18770, 19026, 19347, 19603, 19859, 20115, 20372, 20628,
    20948, 21204, 21461, 21717, 21973, 22293, 22550, 22806, 23062, 23318, 23639, 23895, 24151, 24407, 24728, 24984,
    25240, 25497, 25817, 26073, 26329, 26586, 26906, 27162, 27418, 27675, 27995, 28251, 28507, 28764, 29084, 29340,
    29661, 29917, 30237, 30493, 30750, 31070, 31326, 31582, 31903, 32159, 32415, 32671, 32992, 33248, 33504, 33825,
    34081, 34337, 34657, 34914, 35170, 35490, 35746, 36003, 36323, 36579, 36835, 37156, 37412, 37668, 37989, 38245,
    38501, 38821, 39078, 39334, 39654, 39910, 40167, 40487, 40743, 40999, 41320, 41576, 41896, 42153, 42409, 42729,
    42985, 43242, 43562, 43818, 44138, 44395, 44651, 44971, 45227, 45484, 45804, 46060, 46381, 46637, 46893, 47213,
    47534, 47854, 48110, 48431, 48687, 48943, 49263, 49520, 49840, 50096, 50352, 50673, 50929, 51249, 51506, 51826,
    52082, 52338, 52659, 52915, 53235, 53491, 53812, 54068, 54388, 54645, 54901, 55221, 55477, 55798, 56054, 56374,
    56630, 56951, 57207, 57527, 57784, 58040, 58360, 58616, 58937, 59193, 59513, 59769, 60090, 60346, 60666, 60923,
    61243, 61499, 61819, 62076, 62396, 62652, 62973, 63229, 63549, 63805, 64126, 64382, 64702, 64958, 65279, 65535
};

namespace {
// Guard strings in tru.exe (stage-52 core exe c2b13f5f): the exe calls LoadLibraryA("d3d9.dll") and
// GetProcAddress(h, "Direct3DCreate9"). The plugin replaces the exe's GetProcAddress import slot in memory
// and never writes to the export's code (the old 5-byte trampoline crashed with wrappers and overlays).
// Virtual addresses at image base 0x400000.
const DWORD kGuardRvaDllName = 0x44b610;    // VA 0x84b610: "d3d9.dll\0"
const DWORD kGuardRvaExportName = 0x44b600; // VA 0x84b600: "Direct3DCreate9\0"
const char kGuardDllName[] = "d3d9.dll";
const char kGuardExportName[] = "Direct3DCreate9";

const char kVersion[] = "0.2.2";

char g_logPath[MAX_PATH];
char g_iniPath[MAX_PATH];
volatile LONG g_enabled = 0;
D3DGAMMARAMP g_ramp;
D3DGAMMARAMP g_identity;
CRITICAL_SECTION g_cs;
IDirect3DDevice9* g_device = nullptr;
int g_toggleKey = 0; // 0 = no hotkey (default); optional comparison key in TruXboxGamma.ini
int g_gdiFallback = 1; // default: also set the ramp with GDI SetDeviceGammaRamp on the game monitor's DC
HWND g_focusWindow = nullptr;
D3DGAMMARAMP g_gdiOriginal;
bool g_gdiOriginalValid = false;
bool g_gdiDirty = false; // a GDI ramp is currently set by us
volatile LONG g_inGammaApply = 0; // our own SetGammaRamp call is in progress (bypass the hook)

void Log(const char* fmt, ...) {
    FILE* f = fopen(g_logPath, "a");
    if (!f) return;
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(f, "[%04u-%02u-%02u %02u:%02u:%02u] ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

void BuildRamps() {
    for (int i = 0; i < 256; ++i) {
        WORD v = kXboxGammaRamp256[i];
        g_ramp.red[i] = v;
        g_ramp.green[i] = v;
        g_ramp.blue[i] = v;
        WORD id = (WORD)(i * 257);
        g_identity.red[i] = id;
        g_identity.green[i] = id;
        g_identity.blue[i] = id;
    }
}

bool ReadEnabled() {
    char buf[16] = {0};
    GetPrivateProfileStringA("Gamma", "Enabled", "0", buf, (DWORD)sizeof(buf), g_iniPath);
    char c = buf[0];
    return !(c == '0' || c == 'f' || c == 'F' || c == 'n' || c == 'N');
}

int ReadToggleKey() {
    int key = (int)GetPrivateProfileIntA("Gamma", "ToggleKey", 0, g_iniPath);
    if (key < 0 || key > 0xFE) key = 0;
    return key;
}

int ReadGdiFallback() {
    return GetPrivateProfileIntA("Gamma", "GdiFallback", 1, g_iniPath) ? 1 : 0;
}

void LogModule(const char* tag, const void* addr) {
    if (!addr) return;
    HMODULE mod = nullptr;
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           static_cast<LPCSTR>(addr), &mod) && mod) {
        char path[MAX_PATH];
        DWORD n = GetModuleFileNameA(mod, path, MAX_PATH);
        Log("%s: %s", tag, n ? path : "(unknown path)");
    } else {
        Log("%s: (module not found)", tag);
    }
}

void LogPresentParams(const char* tag, const D3DPRESENT_PARAMETERS* pp) {
    if (!pp) { Log("%s pp=null", tag); return; }
    Log("%s windowed=%u %ux%u fmt=%u count=%u swap=%u interval=%u flags=0x%lX ms=%u/%u hwnd=%p",
        tag, (unsigned)pp->Windowed, (unsigned)pp->BackBufferWidth, (unsigned)pp->BackBufferHeight,
        (unsigned)pp->BackBufferFormat, (unsigned)pp->BackBufferCount, (unsigned)pp->SwapEffect,
        (unsigned)pp->PresentationInterval, (unsigned long)pp->Flags, (unsigned)pp->MultiSampleType,
        (unsigned)pp->MultiSampleQuality, (void*)pp->hDeviceWindow);
}

struct DisplayDc {
    HDC dc;
    bool created;
    char device[64];
};

void OpenDisplayDc(HWND hwnd, DisplayDc* out) {
    out->dc = nullptr;
    out->created = false;
    out->device[0] = '\0';
    HMONITOR mon = hwnd ? MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST) : nullptr;
    MONITORINFOEXA mi;
    ZeroMemory(&mi, sizeof(mi));
    mi.cbSize = sizeof(mi);
    if (mon && GetMonitorInfoA(mon, &mi)) {
        strncpy_s(out->device, sizeof(out->device), mi.szDevice, _TRUNCATE);
        HDC dc = CreateDCA("DISPLAY", mi.szDevice, nullptr, nullptr);
        if (dc) {
            out->dc = dc;
            out->created = true;
            return;
        }
    }
    HDC dc = GetDC(nullptr);
    if (dc) {
        out->dc = dc;
        strncpy_s(out->device, sizeof(out->device), "primary", _TRUNCATE);
    }
}

void CloseDisplayDc(DisplayDc* d) {
    if (!d->dc) return;
    if (d->created) DeleteDC(d->dc);
    else ReleaseDC(nullptr, d->dc);
    d->dc = nullptr;
}

// GDI fallback (default in 0.2.2): also set the same table on the game monitor's display DC, alongside the D3D9
// ramp. In the reported RTX 5050 laptop run the D3D9 ramp was accepted but not visible while the GDI ramp was visible;
// the cause is not proven (hypothesis: the D3D9 ramp did not reach the panel on that display path). Restored to the
// captured desktop ramp on foreground loss and on process exit. GDI has its own validation heuristics, so the call
// result and read-back are logged.
void ApplyGdiRampLocked(bool on) {
    if (!g_gdiFallback) return;
    DisplayDc d;
    OpenDisplayDc(g_focusWindow, &d);
    if (!d.dc) { Log("GDI ApplyRamp(%s): no display DC", on ? "on" : "off"); return; }
    if (!g_gdiOriginalValid) {
        D3DGAMMARAMP orig;
        ZeroMemory(&orig, sizeof(orig));
        if (GetDeviceGammaRamp(d.dc, &orig)) {
            g_gdiOriginal = orig;
            g_gdiOriginalValid = true;
            Log("GDI original ramp captured on %s: %u,%u,%u,%u,%u", d.device,
                (unsigned)orig.red[0], (unsigned)orig.red[64], (unsigned)orig.red[128],
                (unsigned)orig.red[192], (unsigned)orig.red[255]);
        } else {
            Log("GDI GetDeviceGammaRamp before apply failed err=%lu on %s",
                (unsigned long)GetLastError(), d.device);
        }
    }
    const D3DGAMMARAMP* src = on ? &g_ramp : &g_identity;
    WORD table[3][256];
    for (int i = 0; i < 256; ++i) {
        table[0][i] = src->red[i];
        table[1][i] = src->green[i];
        table[2][i] = src->blue[i];
    }
    SetLastError(0);
    BOOL ok = SetDeviceGammaRamp(d.dc, table);
    DWORD err = ok ? 0 : GetLastError();
    ZeroMemory(table, sizeof(table));
    SetLastError(0);
    BOOL readOk = GetDeviceGammaRamp(d.dc, table);
    DWORD rerr = readOk ? 0 : GetLastError();
    Log("GDI ApplyRamp(%s) dc=%p device=%s SetDeviceGammaRamp=%s err=%lu GetDeviceGammaRamp=%s err=%lu "
        "read[0,64,128,192,255]=%u,%u,%u,%u,%u",
        on ? "on" : "off", (void*)d.dc, d.device, ok ? "ok" : "FAIL", (unsigned long)err,
        readOk ? "ok" : "FAIL", (unsigned long)rerr,
        (unsigned)table[0][0], (unsigned)table[0][64], (unsigned)table[0][128],
        (unsigned)table[0][192], (unsigned)table[0][255]);
    if (ok) g_gdiDirty = true;
    CloseDisplayDc(&d);
}

void RestoreGdiOriginalLocked(bool logIt) {
    if (!g_gdiFallback || !g_gdiDirty) return;
    DisplayDc d;
    OpenDisplayDc(g_focusWindow, &d);
    if (!d.dc) { if (logIt) Log("GDI restore: no display DC"); return; }
    const D3DGAMMARAMP* src = g_gdiOriginalValid ? &g_gdiOriginal : &g_identity;
    WORD table[3][256];
    for (int i = 0; i < 256; ++i) {
        table[0][i] = src->red[i];
        table[1][i] = src->green[i];
        table[2][i] = src->blue[i];
    }
    SetLastError(0);
    BOOL ok = SetDeviceGammaRamp(d.dc, table);
    DWORD err = ok ? 0 : GetLastError();
    if (ok) g_gdiDirty = false;
    if (logIt) {
        Log("GDI restore%s dc=%p device=%s SetDeviceGammaRamp=%s err=%lu",
            g_gdiOriginalValid ? " original" : " identity", (void*)d.dc, d.device,
            ok ? "ok" : "FAIL", (unsigned long)err);
    }
    CloseDisplayDc(&d);
}

void ApplyRamp(bool on) {
    EnterCriticalSection(&g_cs);
    IDirect3DDevice9* dev = g_device;
    if (dev && g_gdiFallback) ApplyGdiRampLocked(on);
    D3DGAMMARAMP got;
    ZeroMemory(&got, sizeof(got));
    if (dev) {
        InterlockedIncrement(&g_inGammaApply);
        dev->SetGammaRamp(0, D3DSGR_NO_CALIBRATION, on ? &g_ramp : &g_identity);
        dev->GetGammaRamp(0, &got);
        InterlockedDecrement(&g_inGammaApply);
    }
    LeaveCriticalSection(&g_cs);
    Log("ApplyRamp(%s) dev=%p read[0,64,128,192,255]=%u,%u,%u,%u,%u",
        on ? "on" : "off", (void*)dev,
        (unsigned)got.red[0], (unsigned)got.red[64], (unsigned)got.red[128],
        (unsigned)got.red[192], (unsigned)got.red[255]);
}

typedef HRESULT (STDMETHODCALLTYPE *Reset_t)(IDirect3DDevice9*, D3DPRESENT_PARAMETERS*);
typedef void (STDMETHODCALLTYPE *SetGammaRamp_t)(IDirect3DDevice9*, UINT, DWORD, const D3DGAMMARAMP*);
typedef HRESULT (STDMETHODCALLTYPE *CreateDevice_t)(IDirect3D9*, UINT, D3DDEVTYPE, HWND, DWORD,
                                                    D3DPRESENT_PARAMETERS*, IDirect3DDevice9**);
typedef IDirect3D9* (WINAPI *Direct3DCreate9_t)(UINT);
typedef FARPROC (WINAPI *GetProcAddress_t)(HMODULE, LPCSTR);
Reset_t g_origReset = nullptr;
SetGammaRamp_t g_origSetGammaRamp = nullptr;
CreateDevice_t g_origCreateDevice = nullptr;
Direct3DCreate9_t g_realDirect3DCreate9 = nullptr; // resolved by the exe's own GetProcAddress call
GetProcAddress_t g_origGetProcAddress = nullptr;

void STDMETHODCALLTYPE HookSetGammaRamp(IDirect3DDevice9* self, UINT iSwapChain, DWORD flags,
                                        const D3DGAMMARAMP* ramp) {
    if (g_inGammaApply == 0 && InterlockedCompareExchange(&g_enabled, 0, 0)) {
        Log("SetGammaRamp overridden (enabled): external flags=0x%lX -> captured ramp", (unsigned long)flags);
        InterlockedIncrement(&g_inGammaApply);
        g_origSetGammaRamp(self, iSwapChain, D3DSGR_NO_CALIBRATION, &g_ramp);
        InterlockedDecrement(&g_inGammaApply);
        return;
    }
    g_origSetGammaRamp(self, iSwapChain, flags, ramp);
}

HRESULT STDMETHODCALLTYPE HookReset(IDirect3DDevice9* self, D3DPRESENT_PARAMETERS* pp) {
    LogPresentParams("Reset params", pp);
    HRESULT hr = g_origReset(self, pp);
    if (SUCCEEDED(hr)) {
        EnterCriticalSection(&g_cs);
        g_device = self;
        LeaveCriticalSection(&g_cs);
        LONG enabled = InterlockedCompareExchange(&g_enabled, 0, 0);
        if (enabled) ApplyRamp(true);
        Log("Reset ok, ramp=%s", enabled ? "on, reapplied" : "off (identity)");
    } else {
        Log("Reset hr=0x%08lX", (unsigned long)hr);
    }
    return hr;
}

void HookDevice(IDirect3DDevice9* dev) {
    if (!dev) return;
    EnterCriticalSection(&g_cs);
    g_device = dev;
    LeaveCriticalSection(&g_cs);
    void** vt = *(void***)dev;
    Log("HookDevice dev=%p vt=%p", (void*)dev, (void*)vt);
    // Patch each distinct device vtable once (d3d9 can hand out more than one vtable).
    if (vt[16] != (void*)&HookReset) {
        void** target = &vt[16]; // IDirect3DDevice9::Reset
        DWORD old = 0;
        if (VirtualProtect(target, sizeof(void*), PAGE_EXECUTE_READWRITE, &old)) {
            Reset_t orig = (Reset_t)vt[16];
            bool firstReset = g_origReset == nullptr;
            if (firstReset) g_origReset = orig;
            vt[16] = (void*)&HookReset;
            VirtualProtect(target, sizeof(void*), old, &old);
            Log("Hooked Reset vt[16] orig=%p", (void*)orig);
            if (firstReset) LogModule("Reset method module", (const void*)orig);
        } else {
            Log("VirtualProtect failed for Reset");
        }
    }
    if (vt[21] != (void*)&HookSetGammaRamp) {
        void** target = &vt[21]; // IDirect3DDevice9::SetGammaRamp(UINT iSwapChain, DWORD Flags, const D3DGAMMARAMP*)
        DWORD old = 0;
        if (VirtualProtect(target, sizeof(void*), PAGE_EXECUTE_READWRITE, &old)) {
            SetGammaRamp_t orig = (SetGammaRamp_t)vt[21];
            bool firstGamma = g_origSetGammaRamp == nullptr;
            if (firstGamma) g_origSetGammaRamp = orig;
            vt[21] = (void*)&HookSetGammaRamp;
            VirtualProtect(target, sizeof(void*), old, &old);
            Log("Hooked SetGammaRamp vt[21] orig=%p", (void*)orig);
            if (firstGamma) LogModule("SetGammaRamp method module", (const void*)orig);
        } else {
            Log("VirtualProtect failed for SetGammaRamp");
        }
    }
    // Always (re)apply: the game can destroy and recreate the device (new or reused pointer).
    if (InterlockedCompareExchange(&g_enabled, 0, 0)) ApplyRamp(true);
}

HRESULT STDMETHODCALLTYPE HookCreateDevice(IDirect3D9* self, UINT Adapter, D3DDEVTYPE DeviceType, HWND hFocusWindow,
    DWORD BehaviorFlags, D3DPRESENT_PARAMETERS* pp, IDirect3DDevice9** ppReturnedDeviceInterface) {
    Log("CreateDevice request: adapter=%u/%u type=%u flags=0x%08lX hwnd=%p",
        (unsigned)Adapter, (unsigned)self->GetAdapterCount(), (unsigned)DeviceType,
        (unsigned long)BehaviorFlags, (void*)hFocusWindow);
    D3DADAPTER_IDENTIFIER9 ident;
    ZeroMemory(&ident, sizeof(ident));
    HRESULT ahr = self->GetAdapterIdentifier(Adapter, 0, &ident);
    if (SUCCEEDED(ahr)) {
        Log("Adapter: description=\"%s\" driver=\"%s\" device=\"%s\" VendorId=0x%04X DeviceId=0x%04X "
            "SubSysId=0x%08lX Revision=0x%04X DriverVersion=0x%08lX%08lX",
            ident.Description, ident.Driver, ident.DeviceName,
            (unsigned)ident.VendorId, (unsigned)ident.DeviceId,
            (unsigned long)ident.SubSysId, (unsigned)ident.Revision,
            (unsigned long)ident.DriverVersion.HighPart, (unsigned long)ident.DriverVersion.LowPart);
    } else {
        Log("Adapter identifier failed hr=0x%08lX", (unsigned long)ahr);
    }
    D3DDISPLAYMODE dm;
    ZeroMemory(&dm, sizeof(dm));
    HRESULT dhr = self->GetAdapterDisplayMode(Adapter, &dm);
    if (SUCCEEDED(dhr)) {
        Log("Adapter display mode: %ux%u format=%u refresh=%u", (unsigned)dm.Width, (unsigned)dm.Height,
            (unsigned)dm.Format, (unsigned)dm.RefreshRate);
    } else {
        Log("Adapter display mode failed hr=0x%08lX", (unsigned long)dhr);
    }
    LogPresentParams("CreateDevice params", pp);
    if (hFocusWindow) {
        g_focusWindow = hFocusWindow;
        HMONITOR mon = MonitorFromWindow(hFocusWindow, MONITOR_DEFAULTTONEAREST);
        MONITORINFOEXA mi;
        ZeroMemory(&mi, sizeof(mi));
        mi.cbSize = sizeof(mi);
        if (mon && GetMonitorInfoA(mon, &mi)) {
            Log("Monitor: %s rect=%ld,%ld,%ld,%ld", mi.szDevice, mi.rcMonitor.left, mi.rcMonitor.top,
                mi.rcMonitor.right, mi.rcMonitor.bottom);
        } else {
            Log("Monitor: (unknown)");
        }
    }
    HRESULT hr = g_origCreateDevice(self, Adapter, DeviceType, hFocusWindow, BehaviorFlags, pp,
                                    ppReturnedDeviceInterface);
    Log("CreateDevice hr=0x%08lX dev=%p", (unsigned long)hr,
        (void*)(ppReturnedDeviceInterface ? *ppReturnedDeviceInterface : nullptr));
    if (SUCCEEDED(hr) && ppReturnedDeviceInterface && *ppReturnedDeviceInterface) {
        HookDevice(*ppReturnedDeviceInterface);
    }
    return hr;
}

void HookD3D9Object(IDirect3D9* d3d) {
    if (!d3d || g_origCreateDevice) return;
    void** vt = *(void***)d3d;
    void** target = &vt[16]; // IDirect3D9::CreateDevice
    DWORD old = 0;
    if (!VirtualProtect(target, sizeof(void*), PAGE_EXECUTE_READWRITE, &old)) {
        Log("VirtualProtect failed for CreateDevice");
        return;
    }
    g_origCreateDevice = (CreateDevice_t)vt[16];
    LogModule("CreateDevice method module", (const void*)g_origCreateDevice);
    vt[16] = (void*)&HookCreateDevice;
    VirtualProtect(target, sizeof(void*), old, &old);
    Log("Hooked IDirect3D9::CreateDevice vt[16] orig=%p", (void*)g_origCreateDevice);
}

IDirect3D9* WINAPI HookDirect3DCreate9(UINT sdk);

FARPROC WINAPI HookGetProcAddress(HMODULE module, LPCSTR name) {
    FARPROC p = g_origGetProcAddress ? g_origGetProcAddress(module, name) : nullptr;
    // String names only (an ordinal import has its high word 0).
    if (p && name && ((ULONG_PTR)name >> 16) != 0 && strcmp(name, kGuardExportName) == 0) {
        if (!g_realDirect3DCreate9) {
            g_realDirect3DCreate9 = (Direct3DCreate9_t)p;
            Log("GetProcAddress(\"%s\") -> hook, real=%p", kGuardExportName, (void*)p);
            LogModule("Direct3DCreate9 module", (const void*)p);
        }
        return (FARPROC)&HookDirect3DCreate9;
    }
    return p;
}

IDirect3D9* WINAPI HookDirect3DCreate9(UINT sdk) {
    Log("Direct3DCreate9 called sdk=0x%X", (unsigned)sdk);
    IDirect3D9* d3d = g_realDirect3DCreate9 ? g_realDirect3DCreate9(sdk) : nullptr;
    Log("Direct3DCreate9 returned %p", (void*)d3d);
    if (d3d) HookD3D9Object(d3d);
    return d3d;
}

bool ExeGuardOk() {
    HMODULE exe = GetModuleHandleA(nullptr);
    if (!exe) return false;
    const unsigned char* base = (const unsigned char*)exe;
    return memcmp(base + kGuardRvaDllName, kGuardDllName, sizeof(kGuardDllName)) == 0 &&
           memcmp(base + kGuardRvaExportName, kGuardExportName, sizeof(kGuardExportName)) == 0;
}

// Replaces the exe's GetProcAddress IAT entry (found from the PE import directory in memory; nothing in the
// game's code or in d3d9.dll is touched, so wrappers and overlays that patch d3d9 exports are left alone).
bool InstallGetProcAddressHook() {
    HMODULE exe = GetModuleHandleA(nullptr);
    if (!exe) return false;
    const unsigned char* base = (const unsigned char*)exe;
    const IMAGE_DOS_HEADER* dos = (const IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    const IMAGE_NT_HEADERS32* nt = (const IMAGE_NT_HEADERS32*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC)
        return false;
    const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir.VirtualAddress || dir.Size < sizeof(IMAGE_IMPORT_DESCRIPTOR)) return false;
    const IMAGE_IMPORT_DESCRIPTOR* imp = (const IMAGE_IMPORT_DESCRIPTOR*)(base + dir.VirtualAddress);
    for (; imp->Name; ++imp) {
        const char* dll = (const char*)(base + imp->Name);
        if (_stricmp(dll, "kernel32.dll") != 0) continue;
        if (!imp->OriginalFirstThunk || !imp->FirstThunk) continue;
        const IMAGE_THUNK_DATA32* names = (const IMAGE_THUNK_DATA32*)(base + imp->OriginalFirstThunk);
        IMAGE_THUNK_DATA32* iat = (IMAGE_THUNK_DATA32*)(base + imp->FirstThunk);
        for (DWORD i = 0; names[i].u1.AddressOfData; ++i) {
            if (names[i].u1.Ordinal & IMAGE_ORDINAL_FLAG32) continue;
            const IMAGE_IMPORT_BY_NAME* ibn = (const IMAGE_IMPORT_BY_NAME*)(base + names[i].u1.AddressOfData);
            if (strcmp((const char*)ibn->Name, "GetProcAddress") != 0) continue;
            void** slot = (void**)&iat[i].u1.Function;
            DWORD old = 0;
            if (!VirtualProtect(slot, sizeof(void*), PAGE_EXECUTE_READWRITE, &old)) {
                Log("VirtualProtect failed for GetProcAddress IAT slot %p", (void*)slot);
                return false;
            }
            g_origGetProcAddress = (GetProcAddress_t)slot[0];
            slot[0] = (void*)&HookGetProcAddress;
            VirtualProtect(slot, sizeof(void*), old, &old);
            Log("Hooked GetProcAddress IAT slot %p orig=%p", (void*)slot, (void*)g_origGetProcAddress);
            return true;
        }
    }
    Log("GetProcAddress import not found in exe");
    return false;
}

bool GameForeground() {
    HWND fg = GetForegroundWindow();
    if (!fg) return false;
    DWORD pid = 0;
    GetWindowThreadProcessId(fg, &pid);
    return pid == GetCurrentProcessId();
}

DWORD WINAPI KeyThread(LPVOID) {
    bool wasDown = false;
    bool wasForeground = GameForeground();
    for (;;) {
        Sleep(50);
        bool foreground = GameForeground();
        if (foreground != wasForeground) {
            wasForeground = foreground;
            if (foreground) {
                LONG enabled = InterlockedCompareExchange(&g_enabled, 0, 0);
                Log("Foreground regained, ramp %s", enabled ? "enabled -> reapply" : "disabled (no reapply)");
                if (enabled) ApplyRamp(true);
            } else {
                Log("Foreground lost");
                if (g_gdiFallback) {
                    EnterCriticalSection(&g_cs);
                    RestoreGdiOriginalLocked(true);
                    LeaveCriticalSection(&g_cs);
                }
            }
        }
        if (g_toggleKey == 0) continue;
        SHORT s = GetAsyncKeyState(g_toggleKey);
        bool down = (s & 0x8000) != 0;
        if (down && !wasDown) {
            if (!GameForeground()) {
                Log("ToggleKey 0x%02X ignored (game not foreground)", g_toggleKey);
            } else {
                LONG cur = InterlockedCompareExchange(&g_enabled, 0, 0);
                LONG nw = cur ? 0 : 1;
                InterlockedExchange(&g_enabled, nw);
                Log("ToggleKey 0x%02X pressed -> %s", g_toggleKey, nw ? "enabled" : "disabled");
                ApplyRamp(nw != 0);
            }
        }
        wasDown = down;
    }
}

DWORD WINAPI InitThread(LPVOID) {
    Sleep(100);
    InitializeCriticalSection(&g_cs);
    BuildRamps();
    g_toggleKey = ReadToggleKey();
    g_gdiFallback = ReadGdiFallback();
    LONG en = ReadEnabled() ? 1 : 0;
    InterlockedExchange(&g_enabled, en);
    if (g_toggleKey)
        Log("TruXboxGamma %s init. Enabled=%ld ToggleKey=0x%02X GdiFallback=%d",
            kVersion, (long)en, g_toggleKey, g_gdiFallback);
    else
        Log("TruXboxGamma %s init. Enabled=%ld ToggleKey=off (no hotkey) GdiFallback=%d",
            kVersion, (long)en, g_gdiFallback);
    Log("Ramp: 256 entries, R=G=B, [0,64,128,192,255]=%u,%u,%u,%u,%u (Xenia trace 534307EC_6385.xtr)",
        (unsigned)kXboxGammaRamp256[0], (unsigned)kXboxGammaRamp256[64],
        (unsigned)kXboxGammaRamp256[128], (unsigned)kXboxGammaRamp256[192],
        (unsigned)kXboxGammaRamp256[255]);
    if (!ExeGuardOk()) {
        Log("Exe guard mismatch: expected \"d3d9.dll\" and \"Direct3DCreate9\" strings; refusing to hook");
        return 0;
    }
    Log("Exe guard ok");
    if (!InstallGetProcAddressHook()) return 0;
    CreateThread(nullptr, 0, KeyThread, nullptr, 0, nullptr);
    return 0;
}
} // namespace

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);
        char path[MAX_PATH];
        if (GetModuleFileNameA(hModule, path, MAX_PATH) == 0) return TRUE;
        char* dot = strrchr(path, '.');
        strcpy(g_iniPath, path);
        strcpy(g_logPath, path);
        if (dot) {
            strcpy(g_iniPath + (dot - path), ".ini");
            strcpy(g_logPath + (dot - path), ".log");
        } else {
            strcat(g_iniPath, ".ini");
            strcat(g_logPath, ".log");
        }
        CreateThread(nullptr, 0, InitThread, nullptr, 0, nullptr);
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_gdiFallback && g_gdiDirty) RestoreGdiOriginalLocked(false);
    }
    return TRUE;
}
