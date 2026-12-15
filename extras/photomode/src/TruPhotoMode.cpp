// TruPhotoMode.asi 0.2 - photo mode (extra `photomode`, enhancement, issue #152). A key (or L3 + R3 on the pad)
// freezes the game (or runs it in slow motion), takes Lara's controls away and hands the camera to the player (orbit around Lara, or free flight
// within a radius); the same key gives everything back exactly as it was. In the photo mode a capture key (or pad A)
// writes the next frame to a PNG file. Written from scratch; the engine facts it relies on are in
// extras/photomode/README.md, each site checked offline by tools/photomode_sites.py.
//
// Two code writes, both 5-byte jmps with a trampoline that replays the original bytes: GAMELOOP_Process (0x5dfbe0),
// where the photo mode runs once per game loop on the game thread, and cdc::PCRenderContext::Present (0x524f20),
// where a requested screenshot reads the finished back buffer just before the swap chain presents it (only with
// Screenshot=1). Everything else is a call into the engine (camera mode, camera restore, matrix build / inverse) or a
// run-time flag the game itself owns (freeze bit, hide-UI byte, player control byte); the flags are put back to the
// values they had on entry. Nothing is installed unless every guard site holds the expected bytes
// (TruPhotoMode_sites.h, generated).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <d3d9.h>
#include <xinput.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#include "TruPhotoMode_sites.h"

// PNG encoder: stb_image_write (public domain or MIT, see third_party/README.md), compiled into this file only
#pragma warning(push, 0)
#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STB_IMAGE_WRITE_STATIC
#define STBI_WRITE_NO_STDIO
#include "third_party/stb_image_write.h"
#pragma warning(pop)

#pragma comment(lib, "user32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")

namespace {

const char kVersion[] = "0.2.1";
const float kPi = 3.14159265f;

// engine (offline: tools/photomode_sites.py)
const DWORD kGameLoop = 0x005dfbe0;        // GAMELOOP_Process(GameTracker *), cdecl
const DWORD kGameLoopCopy = 11;            // push ecx; test [0xe7f0b4], 0x100
const DWORD kStreamFlags = 0x00e7f0b8;     // GameTracker 0xe7f088 + 0x30
const DWORD kFreezeBit = 0x1000;
const DWORD kPlayerInstance = 0x00e7f094;  // GameTracker + 0xc
const DWORD kActiveCamera = 0x00e80534;
const DWORD kDebugCamera = 0x00e80de0;
const DWORD kCameraManager = 0x00e804f0;
const DWORD kSetMode = 0x005f39f0;         // CAMERA_SetMode(int), cdecl; 11 = debug camera
const DWORD kRestore = 0x005edf50;         // CameraManager restore, thiscall
const DWORD kMatrixBuild = 0x0049dd70;     // cdc::Matrix::Build(const Euler *), thiscall
const DWORD kInverse = 0x0049be10;         // OrthonormalInverse3x4(Matrix *result, const Matrix *m), cdecl
const DWORD kHideUi = 0x00cdc9a0;          // not the HUD (refuted in game): written only with ExperimentalHudFlag=1
const DWORD kMainState = 0x00e7ed60;       // 1 = playing (TRLAU: MS_PLAYGAME); a level load or a cinematic changes it
const DWORD kGameMode = 0x00e7f143;        // GameTracker + 0xbb: 0 = running, 6 = pause menu (set at 0x5d47a7)
const DWORD kPlayerControl = 0x008ab4e6;
const DWORD kTimeScale = 0x00e7f1d0;      // GameTracker + 0x148: 1.0 at init, multiplies the frame time step
const DWORD kInstancePos = 0x20;           // player instance position (offline: read by the player switch)
// camera layout (hypothesis, TRLAU-menu-hook; checked by the first in-game test)
const DWORD kCamTransform = 0x10;          // 4x4 matrix, column 3 = position
const DWORD kCamInverse = 0x50;
const DWORD kCamFov = 0xb0;                // radians
// present (offline: tools/photomode_sites.py)
const DWORD kPresent = 0x00524f20;         // cdc::PCRenderContext::Present(src, dst, window), thiscall, ret 0xc
const DWORD kPresentCopy = 9;              // mov eax, [0xad75e4]; cmp dword ptr [eax + 0x10], 0
const DWORD kDeviceManager = 0x00ad75e4;   // the present skips while [dm + 0x10] != 0 or byte [dm + 0x15a] != 0
const DWORD kSwapChain = 0x40;             // render context + 0x40 = IDirect3DSwapChain9 *, presented through vtable +0xc

typedef void(__cdecl *GameLoopFn)(void *);
typedef int(__fastcall *PresentFn)(void *self, void *unused, RECT *src, RECT *dst, HWND window);
typedef void(__cdecl *SetModeFn)(int);
typedef void(__fastcall *RestoreFn)(void *self, void *unused);
typedef void(__fastcall *MatrixBuildFn)(float *matrix, void *unused, const float *euler);
typedef void(__cdecl *InverseFn)(float *result, const float *m);

struct Config {
    int toggleKey = VK_F10;
    float moveSpeed = 1.0f;     // initial camera distances per second
    float turnSpeed = 1.2f;     // radians per second
    float fast = 4.0f;
    float slow = 0.25f;
    float radius = 6.0f;        // limit around Lara, in initial camera distances; 0 = no limit
    float slowMotion = 0.25f;   // time scale of the slow-motion state
    int timeKey = 'T';
    int stepKey = 'G';
    int log = 1;
    int screenshot = 1;
    int captureKey = VK_F6;
    float shotScale = 1.0f;     // 1 = full size, never upscaled
    int pad = 1;
    int padToggle = XINPUT_GAMEPAD_LEFT_THUMB | XINPUT_GAMEPAD_RIGHT_THUMB;
    int padIndex = -1;          // -1 = first connected pad
    float padLook = 1.0f;
    int padInvertY = 0;
    int hudFlag = 0;            // ExperimentalHudFlag: write the hide-UI byte (H); off until it is confirmed in game
};

Config g_cfg;
char g_logPath[MAX_PATH];
wchar_t g_shotDir[MAX_PATH];
GameLoopFn g_original;
PresentFn g_present;
bool g_broken;

void Log(int level, const char *fmt, ...) {
    if (level > g_cfg.log || !g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

template <typename T> T &At(DWORD va) { return *reinterpret_cast<T *>(va); }

bool Readable(DWORD va, size_t len) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<void *>(va), &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    return va + len <= reinterpret_cast<DWORD>(mbi.BaseAddress) + mbi.RegionSize;
}

bool Write(DWORD va, const BYTE *bytes, size_t len) {
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

float Clamp(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

struct Vec3 {
    float x, y, z;
};

Vec3 Add(Vec3 a, Vec3 b, float k) { return {a.x + b.x * k, a.y + b.y * k, a.z + b.z * k}; }
float Length(Vec3 a) { return sqrtf(a.x * a.x + a.y * a.y + a.z * a.z); }

// --------------------------------------------------------------- input

bool g_down[256];
bool g_pressed[256];

bool GameHasFocus() {
    HWND w = GetForegroundWindow();
    DWORD pid = 0;
    if (w) GetWindowThreadProcessId(w, &pid);
    return pid == GetCurrentProcessId();
}

// the pad: the game reads it through XInputGetState of xinput9_1_0.dll (resolved at 0x4824f0, read at 0x484b70);
// the plugin reads the same pad through the same DLL, so on the Steam Deck the Steam Input pad is seen as well
typedef DWORD(WINAPI *XInputGetStateFn)(DWORD, XINPUT_STATE *);

struct Pad {
    bool connected = false;
    WORD buttons = 0, prev = 0;
    float lx = 0, ly = 0, rx = 0, ry = 0, lt = 0, rt = 0;
    int slot = -1;
    DWORD nextProbe = 0;
};

Pad g_pad;
XInputGetStateFn g_xinput;

float Stick(SHORT x, SHORT y, bool second, int deadzone) {
    float fx = x / 32767.0f, fy = y / 32767.0f;
    float len = sqrtf(fx * fx + fy * fy), dz = deadzone / 32767.0f;
    if (len <= dz) return 0;
    float k = Clamp((len - dz) / (1 - dz), 0, 1) / len;
    return (second ? fy : fx) * k;
}

float Trigger(BYTE v) { return Clamp((v - XINPUT_GAMEPAD_TRIGGER_THRESHOLD) / (255.0f - XINPUT_GAMEPAD_TRIGGER_THRESHOLD), 0, 1); }

void PollPad(bool focus) {
    g_pad.prev = g_pad.buttons;
    g_pad.buttons = 0;
    g_pad.lx = g_pad.ly = g_pad.rx = g_pad.ry = g_pad.lt = g_pad.rt = 0;
    if (!g_cfg.pad) return;
    if (!g_xinput) {
        HMODULE dll = GetModuleHandleW(L"xinput9_1_0.dll");
        if (!dll) return;  // the game has not loaded it yet
        g_xinput = reinterpret_cast<XInputGetStateFn>(GetProcAddress(dll, "XInputGetState"));
        if (!g_xinput) return;
    }
    XINPUT_STATE st;
    if (g_pad.slot < 0) {
        // probing empty slots is slow in XInput: once a second at most
        DWORD now = GetTickCount();
        if (static_cast<LONG>(now - g_pad.nextProbe) < 0) return;
        g_pad.nextProbe = now + 1000;
        for (int i = 0; i < 4 && g_pad.slot < 0; ++i) {
            if (g_cfg.padIndex >= 0 && i != g_cfg.padIndex) continue;
            if (g_xinput(i, &st) == ERROR_SUCCESS) g_pad.slot = i;
        }
        if (g_pad.slot < 0) return;
        Log(1, "pad: XInput slot %d", g_pad.slot);
    }
    if (g_xinput(g_pad.slot, &st) != ERROR_SUCCESS) {
        Log(1, "pad: slot %d disconnected", g_pad.slot);
        g_pad.slot = -1;
        return;
    }
    if (!focus) return;
    const XINPUT_GAMEPAD &gp = st.Gamepad;
    g_pad.buttons = gp.wButtons;
    g_pad.lx = Stick(gp.sThumbLX, gp.sThumbLY, false, XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE);
    g_pad.ly = Stick(gp.sThumbLX, gp.sThumbLY, true, XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE);
    g_pad.rx = Stick(gp.sThumbRX, gp.sThumbRY, false, XINPUT_GAMEPAD_RIGHT_THUMB_DEADZONE);
    g_pad.ry = Stick(gp.sThumbRX, gp.sThumbRY, true, XINPUT_GAMEPAD_RIGHT_THUMB_DEADZONE);
    g_pad.lt = Trigger(gp.bLeftTrigger);
    g_pad.rt = Trigger(gp.bRightTrigger);
}

bool PadDown(WORD bits) { return bits && (g_pad.buttons & bits) == bits; }
bool PadPressed(WORD bits) { return PadDown(bits) && (g_pad.prev & bits) != bits; }

// the keys the photo mode reads (the configured ones are added by PollKeys); outside the photo mode only the toggle
const BYTE kKeys[] = {VK_TAB, VK_BACK, VK_SHIFT, VK_CONTROL, VK_LEFT, VK_RIGHT, VK_UP, VK_DOWN, VK_PRIOR, VK_NEXT,
                      VK_ADD, VK_SUBTRACT, 'W', 'A', 'S', 'D', 'Q', 'E', 'Z', 'C', 'X', 'H'};

void PollKey(int k, bool focus) {
    bool now = focus && (GetAsyncKeyState(k) & 0x8000) != 0;
    g_pressed[k] = now && !g_down[k];
    g_down[k] = now;
}

void PollKeys(bool all) {
    bool focus = GameHasFocus();
    PollKey(g_cfg.toggleKey, focus);
    if (all) {
        for (BYTE k : kKeys) PollKey(k, focus);
        PollKey(g_cfg.captureKey, focus);
        PollKey(g_cfg.timeKey, focus);
        PollKey(g_cfg.stepKey, focus);
    }
    PollPad(focus);
}

// --------------------------------------------------------------- screenshots

volatile LONG g_shotPending;
volatile LONG g_shotsSaving;

struct Shot {
    int w, h;
    unsigned char *rgb;  // w * h * 3
};

bool RowToRgb(D3DFORMAT fmt, const BYTE *src, int w, unsigned char *dst) {
    for (int x = 0; x < w; ++x, dst += 3) {
        switch (fmt) {
        case D3DFMT_X8R8G8B8:
        case D3DFMT_A8R8G8B8:
            dst[0] = src[4 * x + 2];
            dst[1] = src[4 * x + 1];
            dst[2] = src[4 * x];
            break;
        case D3DFMT_A2R10G10B10: {
            DWORD v = reinterpret_cast<const DWORD *>(src)[x];
            dst[0] = static_cast<unsigned char>(((v >> 20) & 0x3ff) >> 2);
            dst[1] = static_cast<unsigned char>(((v >> 10) & 0x3ff) >> 2);
            dst[2] = static_cast<unsigned char>((v & 0x3ff) >> 2);
            break;
        }
        case D3DFMT_R5G6B5: {
            WORD v = reinterpret_cast<const WORD *>(src)[x];
            dst[0] = static_cast<unsigned char>(((v >> 11) & 0x1f) * 255 / 31);
            dst[1] = static_cast<unsigned char>(((v >> 5) & 0x3f) * 255 / 63);
            dst[2] = static_cast<unsigned char>((v & 0x1f) * 255 / 31);
            break;
        }
        case D3DFMT_X1R5G5B5:
        case D3DFMT_A1R5G5B5: {
            WORD v = reinterpret_cast<const WORD *>(src)[x];
            dst[0] = static_cast<unsigned char>(((v >> 10) & 0x1f) * 255 / 31);
            dst[1] = static_cast<unsigned char>(((v >> 5) & 0x1f) * 255 / 31);
            dst[2] = static_cast<unsigned char>((v & 0x1f) * 255 / 31);
            break;
        }
        default:
            return false;
        }
    }
    return true;
}

template <typename T> void Release(T *&p) {
    if (p) p->Release();
    p = nullptr;
}

// what a back buffer copy holds while it runs; ReadBackBuffer releases all of it on every path, an exception included
// (a D3DPOOL_DEFAULT render target left alive would make a later device Reset fail)
struct Surfaces {
    IDirect3DDevice9 *dev;
    IDirect3DSurface9 *back, *resolved, *sys;
    bool locked;
};

bool CopyBackBuffer(IDirect3DSwapChain9 *chain, Shot *out, Surfaces *s) {
    D3DSURFACE_DESC desc = {};
    D3DLOCKED_RECT lr = {};
    HRESULT hr = chain->GetBackBuffer(0, D3DBACKBUFFER_TYPE_MONO, &s->back);
    if (SUCCEEDED(hr)) hr = chain->GetDevice(&s->dev);
    if (SUCCEEDED(hr)) hr = s->back->GetDesc(&desc);
    if (FAILED(hr)) {
        Log(0, "screenshot: no back buffer (0x%08lx)", hr);
        return false;
    }
    if (desc.MultiSampleType != D3DMULTISAMPLE_NONE) {
        hr = s->dev->CreateRenderTarget(desc.Width, desc.Height, desc.Format, D3DMULTISAMPLE_NONE, 0, FALSE,
                                        &s->resolved, nullptr);
        if (SUCCEEDED(hr)) hr = s->dev->StretchRect(s->back, nullptr, s->resolved, nullptr, D3DTEXF_NONE);
    } else {
        s->resolved = s->back;
        s->resolved->AddRef();
    }
    if (SUCCEEDED(hr)) hr = s->dev->CreateOffscreenPlainSurface(desc.Width, desc.Height, desc.Format,
                                                                D3DPOOL_SYSTEMMEM, &s->sys, nullptr);
    if (SUCCEEDED(hr)) hr = s->dev->GetRenderTargetData(s->resolved, s->sys);
    if (SUCCEEDED(hr)) hr = s->sys->LockRect(&lr, nullptr, D3DLOCK_READONLY);
    if (FAILED(hr)) {
        Log(0, "screenshot: copy of the %ux%u back buffer (format %d, msaa %d) failed (0x%08lx)", desc.Width,
            desc.Height, desc.Format, desc.MultiSampleType, hr);
        return false;
    }
    s->locked = true;
    out->w = desc.Width;
    out->h = desc.Height;
    out->rgb = static_cast<unsigned char *>(malloc(static_cast<size_t>(out->w) * out->h * 3));
    bool ok = out->rgb != nullptr;
    for (int y = 0; ok && y < out->h; ++y) {
        const BYTE *row = static_cast<const BYTE *>(lr.pBits) + static_cast<size_t>(y) * lr.Pitch;
        ok = RowToRgb(desc.Format, row, out->w, out->rgb + static_cast<size_t>(y) * out->w * 3);
    }
    if (!ok) Log(0, "screenshot: back buffer format %d not supported", desc.Format);
    return ok;
}

// on the render thread, inside the engine's present, before the swap chain shows the frame: copy the back buffer
// to system memory (resolving multisampling first) and convert it to RGB
bool ReadBackBuffer(IDirect3DSwapChain9 *chain, Shot *out) {
    Surfaces s = {};
    bool ok = false;
    __try {
        ok = CopyBackBuffer(chain, out, &s);
    } __finally {
        if (s.locked) s.sys->UnlockRect();
        Release(s.sys);
        Release(s.resolved);
        Release(s.back);
        Release(s.dev);
        if (!ok) {
            free(out->rgb);
            out->rgb = nullptr;
        }
    }
    return ok;
}

// box filter down to `scale` of the size (the capture is never upscaled)
void Downscale(Shot *shot, float scale) {
    int w = static_cast<int>(shot->w * scale), h = static_cast<int>(shot->h * scale);
    if (scale >= 1.0f || w < 16 || h < 16) return;
    unsigned char *dst = static_cast<unsigned char *>(malloc(static_cast<size_t>(w) * h * 3));
    if (!dst) return;
    for (int y = 0; y < h; ++y) {
        int y0 = y * shot->h / h, y1 = (y + 1) * shot->h / h;
        for (int x = 0; x < w; ++x) {
            int x0 = x * shot->w / w, x1 = (x + 1) * shot->w / w;
            unsigned sum[3] = {0, 0, 0}, n = 0;
            for (int sy = y0; sy < y1; ++sy) {
                const unsigned char *p = shot->rgb + (static_cast<size_t>(sy) * shot->w + x0) * 3;
                for (int sx = x0; sx < x1; ++sx, p += 3, ++n) {
                    sum[0] += p[0];
                    sum[1] += p[1];
                    sum[2] += p[2];
                }
            }
            unsigned char *d = dst + (static_cast<size_t>(y) * w + x) * 3;
            for (int c = 0; c < 3; ++c) d[c] = static_cast<unsigned char>(n ? sum[c] / n : 0);
        }
    }
    free(shot->rgb);
    shot->rgb = dst;
    shot->w = w;
    shot->h = h;
}

struct PngFile {
    HANDLE file;
    bool failed;
};

void WriteChunk(void *context, void *data, int size) {
    PngFile *png = static_cast<PngFile *>(context);
    DWORD written = 0;
    if (png->failed) return;
    if (!WriteFile(png->file, data, static_cast<DWORD>(size), &written, nullptr) || written != static_cast<DWORD>(size))
        png->failed = true;
}

// the folder is looked up on the first screenshot (shell call, kept out of DllMain and the loader lock)
void ShotFolder(const wchar_t *ini);
wchar_t g_iniW[MAX_PATH];

// on a worker thread, so the game does not wait for the PNG encoder
DWORD WINAPI SaveShot(LPVOID param) {
    Shot *shot = static_cast<Shot *>(param);
    Downscale(shot, g_cfg.shotScale);
    if (!g_shotDir[0]) {
        ShotFolder(g_iniW);
        Log(0, "screenshots go to %ls", g_shotDir);
    }
    int made = SHCreateDirectoryExW(nullptr, g_shotDir, nullptr);
    if (made != ERROR_SUCCESS && made != ERROR_ALREADY_EXISTS && made != ERROR_FILE_EXISTS)
        Log(0, "screenshot: cannot create the folder %ls (%d)", g_shotDir, made);
    SYSTEMTIME t;
    GetLocalTime(&t);
    wchar_t path[MAX_PATH + 64];
    HANDLE file = INVALID_HANDLE_VALUE;
    for (int n = 1; n < 100 && file == INVALID_HANDLE_VALUE; ++n) {
        _snwprintf(path, MAX_PATH + 63, L"%ls\\TRU_%04u-%02u-%02u_%02u-%02u-%02u%ls%.0d.png", g_shotDir, t.wYear,
                   t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, n > 1 ? L"_" : L"", n > 1 ? n : 0);
        path[MAX_PATH + 63] = 0;
        file = CreateFileW(path, GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE && GetLastError() != ERROR_FILE_EXISTS) break;
    }
    if (file == INVALID_HANDLE_VALUE) {
        Log(0, "screenshot: cannot write in %ls (%lu)", g_shotDir, GetLastError());
    } else {
        PngFile png = {file, false};
        int ok = stbi_write_png_to_func(WriteChunk, &png, shot->w, shot->h, 3, shot->rgb, shot->w * 3);
        if (!FlushFileBuffers(file)) png.failed = true;
        if (!CloseHandle(file)) png.failed = true;
        if (ok && !png.failed) {
            Log(0, "screenshot: %ls (%dx%d)", path, shot->w, shot->h);
        } else {
            DeleteFileW(path);
            Log(0, "screenshot: %s, nothing kept (%lu)", ok ? "writing the file failed (disk full?)" : "PNG encoder failed",
                GetLastError());
        }
    }
    free(shot->rgb);
    delete shot;
    InterlockedDecrement(&g_shotsSaving);
    return 0;
}

Shot *g_capturing;  // the shot being read, freed by the exception handler if the copy throws

void Capture(BYTE *context) {
    // the same tests the engine's present makes before it presents: no capture of a frame that is not shown
    const BYTE *dm = At<const BYTE *>(kDeviceManager);
    IDirect3DSwapChain9 *chain = *reinterpret_cast<IDirect3DSwapChain9 **>(context + kSwapChain);
    if (!dm || *reinterpret_cast<const DWORD *>(dm + 0x10) != 0 || dm[0x15a] != 0 || !chain) return;
    InterlockedExchange(&g_shotPending, 0);
    Shot *shot = g_capturing = new Shot();
    bool read = ReadBackBuffer(chain, shot);
    g_capturing = nullptr;
    if (!read) {
        delete shot;
        return;
    }
    InterlockedIncrement(&g_shotsSaving);
    HANDLE th = CreateThread(nullptr, 0, SaveShot, shot, 0, nullptr);
    if (th) {
        CloseHandle(th);
    } else {
        Log(0, "screenshot: no worker thread (%lu)", GetLastError());
        free(shot->rgb);
        delete shot;
        InterlockedDecrement(&g_shotsSaving);
    }
}

void RequestShot() {
    if (!g_present) return;
    if (g_shotsSaving > 2) {
        Log(0, "screenshot: still saving the previous ones, skipped");
        return;
    }
    InterlockedExchange(&g_shotPending, 1);
}

int CaptureFilter(unsigned code) {
    Log(0, "exception 0x%08x in the screenshot: screenshots switched off for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

bool g_shotBroken;

void SafeCapture(BYTE *context) {
    __try {
        Capture(context);
    } __except (CaptureFilter(GetExceptionCode())) {
        g_shotBroken = true;
        if (g_capturing) {
            free(g_capturing->rgb);
            delete g_capturing;
            g_capturing = nullptr;
        }
    }
}

int __fastcall PresentDetour(void *self, void *unused, RECT *src, RECT *dst, HWND window) {
    if (g_shotPending && !g_shotBroken) SafeCapture(static_cast<BYTE *>(self));
    return g_present(self, unused, src, dst, window);
}

// --------------------------------------------------------------- photo mode

struct PhotoMode {
    bool active = false;
    bool orbit = true;
    bool hudHidden = true;
    int time = 0;              // 0 = frozen, 1 = slow motion, 2 = normal speed
    bool step = false;         // frozen: let one game loop run
    // what the photo mode wrote, so that leaving puts back only that (the game may have changed the rest meanwhile)
    bool froze = false;        // the freeze bit was set by the photo mode in the last loop
    float timeScaleWas = 1;    // time scale at entry
    float timeScaleSet = 1;    // the value the photo mode wrote last
    BYTE hideUiWas = 0;        // ExperimentalHudFlag only
    BYTE hideUiSet = 0;
    bool hideUiWritten = false;
    void *player = nullptr;
    // camera, engine euler convention: x = pitch (-pi/2 = level, 0 = straight up), z = yaw; roll is applied here
    float pitch = -kPi / 2, yaw = 0, roll = 0, fov = kPi / 4;
    float distance = 300;      // orbit distance
    float lift = 100;          // orbit target height above Lara's position
    float unit = 300;          // initial camera distance: the scale of every speed and limit
    Vec3 pos = {0, 0, 0};      // free camera position
    float entry[6];            // pitch, yaw, roll, fov, distance, lift at entry (Backspace)
    LARGE_INTEGER last;
};

PhotoMode g_pm;

Vec3 PlayerPos() {
    const float *p = reinterpret_cast<const float *>(reinterpret_cast<BYTE *>(g_pm.player) + kInstancePos);
    return {p[0], p[1], p[2]};
}

// view direction = column 2 of the matrix Matrix::Build makes from (pitch, 0, yaw); the camera frame is x right,
// y down, z forward (offline: the engine function called on the core exe, see extras/photomode/README.md)
Vec3 Forward(float pitch, float yaw) {
    float e = pitch + kPi / 2;
    return {-sinf(yaw) * cosf(e), cosf(yaw) * cosf(e), sinf(e)};
}

void LookAlong(Vec3 dir) {
    float len = Length(dir);
    if (len < 1e-3f) return;
    g_pm.pitch = asinf(Clamp(dir.z / len, -1, 1)) - kPi / 2;
    g_pm.yaw = atan2f(-dir.x, dir.y);
}

void SaveEntry() {
    float v[6] = {g_pm.pitch, g_pm.yaw, g_pm.roll, g_pm.fov, g_pm.distance, g_pm.lift};
    memcpy(g_pm.entry, v, sizeof(v));
}

void LoadEntry() {
    g_pm.pitch = g_pm.entry[0];
    g_pm.yaw = g_pm.entry[1];
    g_pm.roll = g_pm.entry[2];
    g_pm.fov = g_pm.entry[3];
    g_pm.distance = g_pm.entry[4];
    g_pm.lift = g_pm.entry[5];
    g_pm.orbit = true;
}

// photo mode only from plain gameplay: the game running (not paused, not loading, no cinematic) and Lara in control
bool Playing(const char **why) {
    int state = At<int>(kMainState);
    BYTE mode = At<BYTE>(kGameMode);
    if (state != 1) *why = "no gameplay (level load, cinematic or menu)";
    else if (mode != 0) *why = mode == 6 ? "pause menu" : "game not running";
    else return true;
    return false;
}

void Enter() {
    const char *why = nullptr;
    if (!Playing(&why)) {
        Log(0, "enter refused: %s (main state %d, game mode %d)", why, At<int>(kMainState), At<BYTE>(kGameMode));
        return;
    }
    if (At<BYTE>(kPlayerControl) != 1) {
        Log(0, "enter refused: Lara has no control (scripted sequence or cinematic)");
        return;
    }
    if (At<DWORD>(kStreamFlags) & kFreezeBit) {
        Log(0, "enter refused: the game is frozen already");
        return;
    }
    void *player = At<void *>(kPlayerInstance);
    BYTE *cam = At<BYTE *>(kActiveCamera);
    if (!player || !cam) {
        Log(0, "enter refused: player %p camera %p", player, cam);
        return;
    }
    if (reinterpret_cast<DWORD>(cam) == kDebugCamera) {
        Log(0, "enter refused: the debug camera is already active (another tool?)");
        return;
    }
    g_pm.player = player;
    Vec3 lara = PlayerPos();

    // start from the gameplay camera when its numbers look like a camera near Lara
    const float *t = reinterpret_cast<const float *>(cam + kCamTransform);
    Vec3 camPos = {t[12], t[13], t[14]};
    float gameFov = *reinterpret_cast<const float *>(cam + kCamFov);
    float d = Length(Add(camPos, lara, -1));
    Log(1, "enter: active camera %p pos %.1f %.1f %.1f fov %.3f; Lara %p pos %.1f %.1f %.1f; distance %.1f",
        cam, camPos.x, camPos.y, camPos.z, gameFov, player, lara.x, lara.y, lara.z, d);
    if (d > 1.0f && d < 100000.0f && camPos.x == camPos.x) {
        g_pm.unit = d;
        g_pm.lift = Clamp(camPos.z - lara.z, 0, d) * 0.6f;
        Vec3 target = {lara.x, lara.y, lara.z + g_pm.lift};
        Vec3 dir = Add(target, camPos, -1);
        g_pm.distance = Length(dir);
        LookAlong(dir);
    } else {
        Log(0, "enter: gameplay camera position not usable, default orbit");
        g_pm.unit = 300;
        g_pm.lift = 100;
        g_pm.distance = 300;
        g_pm.pitch = -kPi / 2 + 0.2f;
        g_pm.yaw = 0;
    }
    g_pm.fov = (gameFov > 0.2f && gameFov < 2.6f) ? gameFov : kPi / 4;
    g_pm.roll = 0;
    g_pm.orbit = true;
    g_pm.hudHidden = g_cfg.hudFlag != 0;
    SaveEntry();

    g_pm.froze = false;
    g_pm.hideUiWritten = false;
    g_pm.timeScaleWas = g_pm.timeScaleSet = At<float>(kTimeScale);
    g_pm.time = 0;
    g_pm.step = false;
    reinterpret_cast<SetModeFn>(kSetMode)(11);
    Log(1, "enter: camera mode 11, active camera now %p (debug camera %08lx)", At<void *>(kActiveCamera), kDebugCamera);
    QueryPerformanceCounter(&g_pm.last);
    g_pm.active = true;
}

// gives back only what the photo mode changed, judged on the engine state now (not on a copy taken at entry):
// - the gameplay camera, only while the debug camera is still the active one (engine call; skipped with engine=false);
// - the freeze bit, only if the photo mode set it (entry requires it clear, so a set bit is the plugin's);
// - the time scale, only if it still holds the value the plugin wrote;
// - Lara's control (on at entry, which Enter requires), only while the game plays or shows the pause menu: during a
//   level load or a cinematic the game owns it and switches it on itself (0x5d5f45);
// - the hide-UI byte, only with ExperimentalHudFlag=1 and only if it still holds the plugin's value.
void Leave(const char *why, bool engine) {
    g_pm.active = false;
    if (engine && At<DWORD>(kActiveCamera) == kDebugCamera)
        reinterpret_cast<RestoreFn>(kRestore)(reinterpret_cast<void *>(kCameraManager), nullptr);
    if (g_pm.froze) At<DWORD>(kStreamFlags) &= ~kFreezeBit;
    g_pm.froze = false;
    if (At<float>(kTimeScale) == g_pm.timeScaleSet) At<float>(kTimeScale) = g_pm.timeScaleWas;
    int state = At<int>(kMainState);
    BYTE mode = At<BYTE>(kGameMode);
    bool control = state == 1 && (mode == 0 || mode == 6);
    if (control) At<BYTE>(kPlayerControl) = 1;
    if (g_pm.hideUiWritten && At<BYTE>(kHideUi) == g_pm.hideUiSet) At<BYTE>(kHideUi) = g_pm.hideUiWas;
    g_pm.hideUiWritten = false;
    Log(1, "leave (%s): active camera %p, main state %d, game mode %d, control %s", why, At<void *>(kActiveCamera),
        state, mode, control ? "given back" : "left to the game");
}

int LeaveFilter(unsigned code) {
    Log(0, "exception 0x%08x while leaving the photo mode", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

// leaving that survives a fault: first the full leave, then (if the camera restore faults) the plain values alone
void SafeLeave(const char *why, bool engine) {
    if (!g_pm.active) return;
    __try {
        Leave(why, engine);
        return;
    } __except (LeaveFilter(GetExceptionCode())) {
    }
    __try {
        Leave("values only, after a fault", false);
    } __except (LeaveFilter(GetExceptionCode())) {
    }
}

float Key(int vk) { return g_down[vk] ? 1.0f : 0.0f; }

float PadKey(WORD bit) { return (g_pad.buttons & bit) ? 1.0f : 0.0f; }

void Control(float dt) {
    // keys give -1 / 0 / 1, the pad adds its analog values (Start and Back stay with the game)
    bool fast = g_down[VK_SHIFT] || PadDown(XINPUT_GAMEPAD_RIGHT_SHOULDER);
    bool slow = g_down[VK_CONTROL] || PadDown(XINPUT_GAMEPAD_LEFT_SHOULDER);
    float speed = fast ? g_cfg.fast : (slow ? g_cfg.slow : 1.0f);
    float move = g_cfg.moveSpeed * g_pm.unit * speed * dt;
    float turn = g_cfg.turnSpeed * speed * dt;
    float limit = g_cfg.radius > 0 ? g_cfg.radius * g_pm.unit : 1e9f;
    float look = g_cfg.padLook * (g_pad.ry * (g_cfg.padInvertY ? -1.0f : 1.0f));
    float forward = Key('W') - Key('S') + g_pad.ly;
    float sideways = Key('D') - Key('A') + g_pad.lx;
    float up = Key('E') - Key('Q') + g_pad.rt - g_pad.lt;
    float yaw = Key(VK_LEFT) - Key(VK_RIGHT) - g_cfg.padLook * g_pad.rx;
    float pitch = Key(VK_UP) - Key(VK_DOWN) + look;
    float roll = Key('C') - Key('Z') + PadKey(XINPUT_GAMEPAD_DPAD_RIGHT) - PadKey(XINPUT_GAMEPAD_DPAD_LEFT);
    float zoom = Key(VK_NEXT) + Key(VK_SUBTRACT) - Key(VK_PRIOR) - Key(VK_ADD) + PadKey(XINPUT_GAMEPAD_DPAD_DOWN) -
                 PadKey(XINPUT_GAMEPAD_DPAD_UP);

    if (g_pressed[VK_TAB] || PadPressed(XINPUT_GAMEPAD_Y)) {
        // keep the view where it is when switching mode
        Vec3 target = Add(PlayerPos(), {0, 0, 1}, g_pm.lift);
        if (g_pm.orbit) {
            g_pm.pos = Add(target, Forward(g_pm.pitch, g_pm.yaw), -g_pm.distance);
        } else {
            Vec3 dir = Add(target, g_pm.pos, -1);
            g_pm.distance = Clamp(Length(dir), g_pm.unit * 0.1f, limit);
            LookAlong(dir);
        }
        g_pm.orbit = !g_pm.orbit;
        Log(1, "mode %s", g_pm.orbit ? "orbit" : "free");
    }
    if (g_pressed[VK_BACK] || PadPressed(XINPUT_GAMEPAD_X)) LoadEntry();
    if (g_pressed[g_cfg.captureKey] || PadPressed(XINPUT_GAMEPAD_A)) RequestShot();

    g_pm.yaw += turn * yaw;
    g_pm.pitch += turn * pitch;
    g_pm.pitch = Clamp(g_pm.pitch, -kPi + 0.05f, -0.05f);
    g_pm.roll += turn * 0.5f * roll;
    if (g_pressed['X']) g_pm.roll = 0;
    if (g_pressed[g_cfg.timeKey] || PadPressed(XINPUT_GAMEPAD_B)) {
        g_pm.time = (g_pm.time + 1) % 3;
        Log(1, "time: %s", g_pm.time == 0 ? "frozen" : (g_pm.time == 1 ? "slow motion" : "normal speed"));
    }
    if (g_pressed[g_cfg.stepKey] && g_pm.time == 0) g_pm.step = true;
    g_pm.fov += turn * 0.5f * zoom;
    g_pm.fov = Clamp(g_pm.fov, 0.1f, 2.6f);
    if (g_pressed['H'] && g_cfg.hudFlag) g_pm.hudHidden = !g_pm.hudHidden;

    Vec3 fwd = Forward(g_pm.pitch, g_pm.yaw);
    Vec3 right = {cosf(g_pm.yaw), sinf(g_pm.yaw), 0};  // matrix column 0 at roll 0
    Vec3 lara = PlayerPos();
    if (g_pm.orbit) {
        // forward: closer / farther; sideways: around Lara; up: target up / down
        g_pm.distance -= move * forward;
        g_pm.yaw += turn * sideways;
        g_pm.lift += move * up;
        g_pm.lift = Clamp(g_pm.lift, -limit * 0.5f, limit * 0.5f);
        g_pm.distance = Clamp(g_pm.distance, g_pm.unit * 0.1f, limit - fabsf(g_pm.lift));
        g_pm.pos = Add(Add(lara, {0, 0, 1}, g_pm.lift), Forward(g_pm.pitch, g_pm.yaw), -g_pm.distance);
    } else {
        g_pm.pos = Add(g_pm.pos, fwd, move * forward);
        g_pm.pos = Add(g_pm.pos, right, move * sideways);
        g_pm.pos.z += move * up;
        Vec3 off = Add(g_pm.pos, lara, -1);
        float len = Length(off);
        if (len > limit) g_pm.pos = Add(lara, off, limit / len);
    }
}

void Apply() {
    BYTE *cam = reinterpret_cast<BYTE *>(kDebugCamera);
    float *transform = reinterpret_cast<float *>(cam + kCamTransform);
    const float euler[4] = {g_pm.pitch, 0, g_pm.yaw, 0};
    reinterpret_cast<MatrixBuildFn>(kMatrixBuild)(transform, nullptr, euler);
    // roll about the view axis (column 2); the engine's own y angle would also tilt the view direction
    float c = cosf(g_pm.roll), s = sinf(g_pm.roll);
    for (int i = 0; i < 3; ++i) {
        float x = transform[i], y = transform[4 + i];
        transform[i] = c * x + s * y;
        transform[4 + i] = -s * x + c * y;
    }
    transform[12] = g_pm.pos.x;
    transform[13] = g_pm.pos.y;
    transform[14] = g_pm.pos.z;
    reinterpret_cast<InverseFn>(kInverse)(reinterpret_cast<float *>(cam + kCamInverse), transform);
    *reinterpret_cast<float *>(cam + kCamFov) = g_pm.fov;
}

void OnLoop() {
    PollKeys(g_pm.active);
    if (g_pressed[g_cfg.toggleKey] || PadPressed(static_cast<WORD>(g_cfg.padToggle))) {
        if (g_pm.active) Leave("key", true);
        else Enter();
        if (g_pm.active) PollKeys(true);  // entered: read the photo mode keys from this loop on
    }
    if (!g_pm.active) return;
    if (At<void *>(kPlayerInstance) != g_pm.player) {
        Leave("the player instance changed", true);
        return;
    }
    // the pause menu (Start), a cinematic or a level load: leave before the game goes on, so a save from the pause
    // menu sees the game's own values, not the photo mode's
    const char *why = nullptr;
    if (!Playing(&why)) {
        Leave(why, true);
        return;
    }
    // the game clears the freeze bit on its own in some paths: re-assert every loop. Slow motion and normal speed
    // let the world run (Lara keeps no control) with the engine's own time scale
    bool run = g_pm.time != 0 || g_pm.step;
    g_pm.step = false;
    if (run) At<DWORD>(kStreamFlags) &= ~kFreezeBit;
    else At<DWORD>(kStreamFlags) |= kFreezeBit;
    g_pm.froze = !run;
    g_pm.timeScaleSet = g_pm.time == 1 ? g_pm.timeScaleWas * g_cfg.slowMotion : g_pm.timeScaleWas;
    At<float>(kTimeScale) = g_pm.timeScaleSet;
    At<BYTE>(kPlayerControl) = 0;
    if (g_cfg.hudFlag) {
        if (!g_pm.hideUiWritten) g_pm.hideUiWas = At<BYTE>(kHideUi);
        g_pm.hideUiSet = g_pm.hudHidden ? 1 : g_pm.hideUiWas;
        At<BYTE>(kHideUi) = g_pm.hideUiSet;
        g_pm.hideUiWritten = true;
    }
    if (At<DWORD>(kActiveCamera) != kDebugCamera) {
        Log(1, "the game changed the camera (%p): debug camera again", At<void *>(kActiveCamera));
        reinterpret_cast<SetModeFn>(kSetMode)(11);
    }
    LARGE_INTEGER now, freq;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&freq);
    float dt = Clamp(static_cast<float>(now.QuadPart - g_pm.last.QuadPart) / freq.QuadPart, 0, 0.1f);
    g_pm.last = now;
    Control(dt);
    Apply();
}

int Filter(unsigned code) {
    Log(0, "exception 0x%08x in the photo mode: photo mode switched off for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

void SafeLoop() {
    __try {
        OnLoop();
    } __except (Filter(GetExceptionCode())) {
        g_broken = true;
    }
    // after a fault the game must not stay frozen or without control: leave at once (guarded)
    if (g_broken) SafeLeave("exception", true);
}

void __cdecl GameLoopDetour(void *tracker) {
    if (!g_broken) SafeLoop();
    g_original(tracker);
}

// 5-byte jmp at `va` to `detour`; the trampoline returned replays the `copy` original bytes (position independent at
// both sites: no relative operand) and jumps back to va + copy
void *Hook(DWORD va, DWORD copy, void *detour) {
    BYTE *tramp = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!tramp) return nullptr;
    memcpy(tramp, reinterpret_cast<void *>(va), copy);
    tramp[copy] = 0xe9;
    *reinterpret_cast<DWORD *>(tramp + copy + 1) = (va + copy) - (reinterpret_cast<DWORD>(tramp) + copy + 5);
    FlushInstructionCache(GetCurrentProcess(), tramp, 32);

    BYTE jmp[16];
    memset(jmp, 0x90, sizeof(jmp));
    jmp[0] = 0xe9;
    *reinterpret_cast<DWORD *>(jmp + 1) = reinterpret_cast<DWORD>(detour) - (va + 5);
    if (!Write(va, jmp, copy)) {
        VirtualFree(tramp, 0, MEM_RELEASE);
        return nullptr;
    }
    return tramp;
}

// the folder for the PNG files: ScreenshotDir (environment variables expanded, relative = the game folder), or
// <Pictures>\Tomb Raider Underworld\PhotoMode; under Proton, Pictures is the one inside the game's Wine prefix
void ShotFolder(const wchar_t *ini) {
    wchar_t game[MAX_PATH], raw[MAX_PATH], expanded[MAX_PATH];
    DWORD len = GetModuleFileNameW(nullptr, game, MAX_PATH);
    wchar_t *slash = (len && len < MAX_PATH) ? wcsrchr(game, L'\\') : nullptr;
    if (slash) *slash = 0;
    else wcscpy(game, L".");
    GetPrivateProfileStringW(L"PhotoMode", L"ScreenshotDir", L"", raw, MAX_PATH, ini);
    if (raw[0]) {
        DWORD n = ExpandEnvironmentStringsW(raw, expanded, MAX_PATH);
        if (n == 0 || n > MAX_PATH) wcscpy(expanded, raw);
        bool absolute = (expanded[0] && expanded[1] == L':') || (expanded[0] == L'\\' && expanded[1] == L'\\');
        if (absolute) wcscpy(g_shotDir, expanded);
        else _snwprintf(g_shotDir, MAX_PATH - 1, L"%ls\\%ls", game, expanded);
    } else {
        // FOLDERID_Pictures, spelled out so no import library is needed for it
        const GUID pictures = {0x33e28130, 0x4e1e, 0x4676, {0x83, 0x5a, 0x98, 0x39, 0x5c, 0x3b, 0xc3, 0xbb}};
        PWSTR base = nullptr;
        if (SUCCEEDED(SHGetKnownFolderPath(pictures, 0, nullptr, &base)) && base)
            _snwprintf(g_shotDir, MAX_PATH - 1, L"%ls\\Tomb Raider Underworld\\PhotoMode", base);
        else
            _snwprintf(g_shotDir, MAX_PATH - 1, L"%ls\\PhotoMode", game);
        CoTaskMemFree(base);
    }
    g_shotDir[MAX_PATH - 1] = 0;
    size_t n = wcslen(g_shotDir);
    while (n > 3 && (g_shotDir[n - 1] == L'\\' || g_shotDir[n - 1] == L'/')) g_shotDir[--n] = 0;
}

float IniFloat(const char *ini, const char *key, float def, bool zero = false) {
    char buf[32], defs[32];
    sprintf(defs, "%g", def);
    GetPrivateProfileStringA("PhotoMode", key, defs, buf, sizeof(buf), ini);
    float v = static_cast<float>(atof(buf));
    return (v > 0 || (zero && v == 0)) ? v : def;
}

// runs in DllMain: only kernel32 calls (ini, module name, memory compare, VirtualProtect); the shell lookup of the
// screenshot folder waits for the first screenshot. Enabled=0 returns before anything is written, the log included.
void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    char base[MAX_PATH];
    strcpy(base, ini);
    strcpy(dot, ".ini");
    if (!GetPrivateProfileIntA("PhotoMode", "Enabled", 0, ini)) return;
    strcpy(g_logPath, base);
    strcpy(g_logPath + (dot - ini), ".log");
    g_cfg.toggleKey = GetPrivateProfileIntA("PhotoMode", "ToggleKey", VK_F10, ini) & 0xff;
    g_cfg.moveSpeed = IniFloat(ini, "MoveSpeed", g_cfg.moveSpeed);
    g_cfg.turnSpeed = IniFloat(ini, "TurnSpeed", g_cfg.turnSpeed);
    g_cfg.fast = IniFloat(ini, "FastFactor", g_cfg.fast);
    g_cfg.slow = IniFloat(ini, "SlowFactor", g_cfg.slow);
    g_cfg.radius = IniFloat(ini, "Radius", g_cfg.radius, true);
    g_cfg.slowMotion = Clamp(IniFloat(ini, "SlowMotion", g_cfg.slowMotion), 0.01f, 1.0f);
    g_cfg.timeKey = GetPrivateProfileIntA("PhotoMode", "TimeKey", 'T', ini) & 0xff;
    g_cfg.stepKey = GetPrivateProfileIntA("PhotoMode", "StepKey", 'G', ini) & 0xff;
    g_cfg.log = GetPrivateProfileIntA("PhotoMode", "LogLevel", 1, ini);
    g_cfg.screenshot = GetPrivateProfileIntA("PhotoMode", "Screenshot", 1, ini);
    g_cfg.captureKey = GetPrivateProfileIntA("PhotoMode", "CaptureKey", VK_F6, ini) & 0xff;
    g_cfg.shotScale = Clamp(IniFloat(ini, "ScreenshotScale", g_cfg.shotScale), 0.1f, 1.0f);
    g_cfg.pad = GetPrivateProfileIntA("PhotoMode", "Pad", 1, ini);
    g_cfg.padToggle = GetPrivateProfileIntA("PhotoMode", "PadToggle", g_cfg.padToggle, ini) & 0xffff;
    g_cfg.padIndex = GetPrivateProfileIntA("PhotoMode", "PadIndex", -1, ini);
    g_cfg.padLook = IniFloat(ini, "PadLookSpeed", g_cfg.padLook);
    g_cfg.padInvertY = GetPrivateProfileIntA("PhotoMode", "PadInvertY", 0, ini);
    g_cfg.hudFlag = GetPrivateProfileIntA("PhotoMode", "ExperimentalHudFlag", 0, ini);
    if (!MultiByteToWideChar(CP_ACP, 0, ini, -1, g_iniW, MAX_PATH)) g_iniW[0] = 0;
    Log(0, "TruPhotoMode %s - ToggleKey 0x%02x Screenshot %d CaptureKey 0x%02x Pad %d PadToggle 0x%04x HudFlag %d",
        kVersion, g_cfg.toggleKey, g_cfg.screenshot, g_cfg.captureKey, g_cfg.pad, g_cfg.padToggle, g_cfg.hudFlag);
    if (GetModuleHandleA("TR8-Menu-Hook.asi") || GetModuleHandleA("TR8-Menu-Hook.dll")) {
        Log(0, "refused: TRLAU-menu-hook is loaded (it hooks the same game loop and has its own free camera)");
        return;
    }
    for (const GuardSite &s : kGuardSites) {
        if (s.outfits) continue;                          // outfits come with a later version
        if (s.screenshot && !g_cfg.screenshot) continue;  // the present sites matter only with Screenshot=1
        if (!Readable(s.va, s.len) || memcmp(reinterpret_cast<const void *>(s.va), s.orig, s.len) != 0) {
            Log(0, "refused: bytes at 0x%08lx differ (%s) - not the expected tru.exe, nothing installed", s.va, s.what);
            return;
        }
    }
    g_original = reinterpret_cast<GameLoopFn>(Hook(kGameLoop, kGameLoopCopy, reinterpret_cast<void *>(&GameLoopDetour)));
    if (!g_original) {
        Log(0, "refused: could not install the game loop hook (%lu)", GetLastError());
        return;
    }
    if (g_cfg.screenshot) {
        g_present = reinterpret_cast<PresentFn>(Hook(kPresent, kPresentCopy, reinterpret_cast<void *>(&PresentDetour)));
        if (!g_present) Log(0, "no screenshots: could not install the present hook (%lu)", GetLastError());
    }
    Log(0, "installed: press 0x%02x in game", g_cfg.toggleKey);
}

}  // namespace

// no DisableThreadLibraryCalls: the plugin uses the static CRT (/MT) and a CRT-using worker thread, a pairing for
// which the thread notifications must stay on
BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) Install(module);
    // unloaded while the photo mode is on: plain values back, no engine call under the loader lock
    if (reason == DLL_PROCESS_DETACH) SafeLeave("plugin unloaded", false);
    return TRUE;
}
