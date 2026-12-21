// TruPhotoMode.asi 0.4 - photo mode (extra `photomode`, enhancement, issue #152). A key (or L3 + R3 on the pad)
// freezes the game (or runs it in slow motion), takes Lara's controls away and hands the camera to the player (orbit
// around Lara, or free flight within a radius); the same key gives everything back exactly as it was. In the photo
// mode a capture key (or pad A) writes the next frame to a PNG file, and an on-screen panel with a hint bar
// (TruPhotoMode_ui.h, drawn by TruPhotoMode_overlay.h) lists the settings and the controls. Written from scratch; the
// engine facts it relies on are in extras/photomode/README.md, each site checked offline by tools/photomode_sites.py.
//
// Code writes: two 5-byte jmps with a trampoline that replays the original bytes: GAMELOOP_Process (0x5dfbe0),
// where the photo mode runs once per game loop on the game thread, and cdc::PCRenderContext::Present (0x524f20),
// where a requested screenshot reads the finished back buffer just before the swap chain presents it and the panel is
// drawn after that read (with Screenshot=1 or Ui=1); with HideHud=1 also the call at 0x5c5a35, which draws the
// game's own script screens (HUD, hints, subtitles): left out while the photo mode is on; with DepthOfField=1 also the
// calls at 0x5da128 and 0x512fc4, around the engine's depth-of-field effect (TruPhotoMode_dof.h). Everything else is a call into the
// engine (camera mode, camera restore, matrix build / inverse, the euler of a matrix, the collision segment query), a
// Direct3D 9 call on the game's own device (the UI) or a run-time flag the game itself owns (freeze bit, player
// control byte, the stopped render clock, the hidden flag of the button prompts); the flags are put back on leaving. While the photo mode is on
// with Mouse=1 the game window is subclassed for mouse look and the wheel (taken out again on leave). Nothing is installed
// unless every guard site holds the expected bytes (TruPhotoMode_sites.h, generated).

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
#include "TruPhotoMode_overlay.h"
#include "TruPhotoMode_dof.h"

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
#pragma comment(lib, "gdi32.lib")

namespace {

const char kVersion[] = "0.4";
const float kPi = 3.14159265f;

// engine (offline: tools/photomode_sites.py)
const DWORD kGameLoop = 0x005dfbe0;        // GAMELOOP_Process(GameTracker *), cdecl
const DWORD kGameLoopCopy = 11;            // push ecx; test [0xe7f0b4], 0x100
const DWORD kStreamFlags = 0x00e7f0b8;     // GameTracker 0xe7f088 + 0x30
const DWORD kFreezeBit = 0x1000;
const DWORD kRenderPause = 0x00db94de;     // 1 = the render device gets a time step of 0 (0x5bf840): water, sky and other
                                           // shaders stand still. The game sets it with the pause menu (0x5d47ae)
const DWORD kPlayerInstance = 0x00e7f094;  // GameTracker + 0xc
const DWORD kActiveCamera = 0x00e80534;
const DWORD kDebugCamera = 0x00e80de0;
const DWORD kCameraManager = 0x00e804f0;
const DWORD kSetMode = 0x005f39f0;         // CAMERA_SetMode(int), cdecl; 11 = debug camera
const DWORD kRestore = 0x005edf50;         // CameraManager restore, thiscall
const DWORD kMatrixBuild = 0x0049dd70;     // cdc::Matrix::Build(const Euler *), thiscall
const DWORD kInverse = 0x0049be10;         // OrthonormalInverse3x4(Matrix *result, const Matrix *m), cdecl
// the game's own HUD and button prompts (offline: tools/photomode_sites.py, 0.3.1)
const DWORD kUiDrawCall = 0x005c5a35;      // at the end of the frame: call 0x5a4340 = draw every script screen on [0xcdc9e0]
const DWORD kUiDraw = 0x005a4340;          // no arguments; the game skips it itself for save pictures ([0xcdc9a0])
const DWORD kDrawnFrames = 0x00e7f0a8;     // counted up once per drawn game frame (0x5d9f9e), before the UI draw
// depth of field (offline: tools/photomode_sites.py, 0.4)
const DWORD kFlushCall = 0x005da128;       // frame draw: call 0x52c4c0 = the scene's effect settings go to the effects
const DWORD kFlush = 0x0052c4c0;           // no arguments
const DWORD kFinishCall = 0x00512fc4;      // end of a scene: call 0x517de0 = queue the effects' draws
const DWORD kFinish = 0x00517de0;          // thiscall (effect manager, stack: list, scene), ret 8
const DWORD kRenderDevice = 0x00a1407c;    // +0xfa50 = scene being drawn, +0xfdd4 = effect manager (0 = none)
const DWORD kPromptList = 0x00fae134;      // button prompts in the world ("MetaIcon"): circular list, node +8 = handle
const DWORD kInstanceObject = 0x10;        // instance fields
const DWORD kInstanceFlags = 0x14;
const DWORD kInstanceId = 0x44;            // unique id; a handle is {instance, id} (0x5b39d0)
const DWORD kInstanceHidden = 0x800;       // not drawn: neither the instance nor its effects
const DWORD kMainState = 0x00e7ed60;       // 1 = playing (TRLAU: MS_PLAYGAME); a level load or a cinematic changes it
const DWORD kGameMode = 0x00e7f143;        // GameTracker + 0xbb: 0 = running, 6 = pause menu (set at 0x5d47a7)
const DWORD kPlayerControl = 0x008ab4e6;
const DWORD kTimeScale = 0x00e7f1d0;      // GameTracker + 0x148: 1.0 at init, multiplies the frame time step
const DWORD kInstancePos = 0x20;           // player instance position (offline: read by the player switch)
// camera layout (hypothesis, TRLAU-menu-hook; checked by the first in-game test)
const DWORD kCamTransform = 0x10;          // 4x4 matrix, column 3 = position
const DWORD kCamInverse = 0x50;
const DWORD kCamFov = 0xb0;                // radians
// the rest of the camera record, kept in step with the transform (offline: tools/photomode_sites.py, 0.2.2). The
// camera's own setters (0x5ef020 / 0x5ef0e0) write them; mode 11 sets them to position 0 / rotation 0 (0x5f2bda) and
// the photo mode writes only the transform, so without this the view global 0xe804a0, whose translation comes from
// +0xc0 (0x5f3e3a), keeps the camera at the world origin for whatever draws with it (the effects, 0x548cf0)
const DWORD kCamPosition = 0x90;           // vec4, input of SetPosition 0x5ef020
const DWORD kCamEuler = 0xa0;              // EulerOf(transform), vtable +0x34
const DWORD kCamViewPos = 0xc0;            // transform column 3, vtable +0x30 (0x5e1e50)
const DWORD kEulerOf = 0x005e1cb0;         // EulerOf(Euler *result, const Matrix *m): result, ret 8 (stdcall use)
// collision (offline: tools/photomode_sites.py, 0.2.2)
const DWORD kQuery = 0x00493330;           // bool Query(flags, from, to, result, ignore instance), cdecl
const DWORD kCameraLos = 0x302c5981;       // the flags of the game's camera line of sight 0x5e8dd0
// mouse (offline): the game window, created at 0x47917e
const DWORD kGameWindow = 0x009eede8;
// present (offline: tools/photomode_sites.py)
const DWORD kPresent = 0x00524f20;         // cdc::PCRenderContext::Present(src, dst, window), thiscall, ret 0xc
const DWORD kPresentCopy = 9;              // mov eax, [0xad75e4]; cmp dword ptr [eax + 0x10], 0
const DWORD kDeviceManager = 0x00ad75e4;   // the present skips while [dm + 0x10] != 0 or byte [dm + 0x15a] != 0
const DWORD kSwapChain = 0x40;             // render context + 0x40 = IDirect3DSwapChain9 *, presented through vtable +0xc

typedef void(__cdecl *GameLoopFn)(void *);
typedef void(__fastcall *FinishFn)(BYTE *manager, void *unused, void *list, void *scene);
typedef int(__fastcall *PresentFn)(void *self, void *unused, RECT *src, RECT *dst, HWND window);
typedef void(__cdecl *SetModeFn)(int);
typedef void(__fastcall *RestoreFn)(void *self, void *unused);
typedef void(__fastcall *MatrixBuildFn)(float *matrix, void *unused, const float *euler);
typedef void(__cdecl *InverseFn)(float *result, const float *m);
typedef float *(__stdcall *EulerOfFn)(float *result, const float *m);
typedef bool(__cdecl *QueryFn)(unsigned flags, const float *from, const float *to, float *result, void *ignore);

struct Config {
    int toggleKey = VK_F10;
    float moveSpeed = 1.0f;     // initial camera distances per second
    float turnSpeed = 1.2f;     // radians per second
    float fast = 4.0f;
    float slow = 0.25f;
    float radius = 6.0f;        // limit around Lara, in initial camera distances; 0 = no limit
    float slowMotion = 0.25f;   // time scale of the slow-motion state
    int timeKey = 'T';
    int slowKey = 'R';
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
    int hideHud = 1;            // HideHud: no HUD and no button prompts of the game while the photo mode is on
    int viewSync = 1;           // ViewSync: keep the camera's +0x90 / +0xa0 / +0xc0 in step with its transform
    int collision = 1;          // Collision: the camera stops at walls (the game's camera line of sight)
    float margin = 0.03f;       // CollisionMargin: distance kept from a wall, in initial camera distances
    int mouse = 1;              // Mouse: mouse look and wheel = field of view (game window subclassed while on)
    float mouseSpeed = 1.0f;
    int mouseInvertY = 0;
    int ui = 1;                 // Ui: the panel and the hint bar (drawn in the present hook)
    int shotNotice = 1;         // ShotNotice: flash and message for a screenshot (also with the panel hidden)
    float uiScale = 1.0f;       // UiScale: 1 = the size made for 1080 lines, scaled with the window height
    int uiKey = 'H';            // UiKey: hide / show the panel and the hint bar (pad: LB + Y)
    wchar_t uiFont[64] = L"Segoe UI";
    int dof = 1;                // DepthOfField: the rows and the two calls; 0 = nothing of the effect is touched
    int dofMode = pmui::kDofGame;  // DofMode at start: 0 = as in the game, 1 = off, 2 = focus set here
    int focusLara = 1;
    float sharpRange = 0.2f;
    float blur = 0.6f;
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
                      VK_ADD, VK_SUBTRACT, 'W', 'A', 'S', 'D', 'Q', 'E', 'Z', 'C', 'X', VK_NUMPAD2, VK_NUMPAD4,
                      VK_NUMPAD6, VK_NUMPAD8};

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
        PollKey(g_cfg.slowKey, focus);
        PollKey(g_cfg.stepKey, focus);
        PollKey(g_cfg.uiKey, focus);
    }
    PollPad(focus);
}

// the mouse: while the photo mode is on (Mouse=1) the game window [0x9eede8] is subclassed. WM_MOUSEMOVE adds the
// movement since the last cursor position the window saw; the game's own window procedure (0x478bc0) then re-centres
// the hidden cursor (0x478f15), so the position after it is the next reference. WM_MOUSEWHEEL is kept from the game
// while the photo mode is on (its notches go to the field of view). No raw input: nothing is registered for the process.
volatile LONG g_mouseDx, g_mouseDy, g_wheel;
volatile LONG g_mouseOn;
HWND g_hwnd;
WNDPROC g_prevProc;
POINT g_last;
bool g_lastValid;

bool CursorInClient(HWND w, POINT *p) { return GetCursorPos(p) && ScreenToClient(w, p); }

LRESULT CALLBACK MouseProc(HWND w, UINT msg, WPARAM wp, LPARAM lp) {
    WNDPROC prev = g_prevProc;
    if (g_mouseOn && msg == WM_MOUSEMOVE) {
        int x = static_cast<short>(LOWORD(lp)), y = static_cast<short>(HIWORD(lp));
        if (g_lastValid) {
            InterlockedExchangeAdd(&g_mouseDx, x - g_last.x);
            InterlockedExchangeAdd(&g_mouseDy, y - g_last.y);
        }
        LRESULT r = CallWindowProcW(prev, w, msg, wp, lp);
        POINT p;
        g_lastValid = CursorInClient(w, &p);
        if (g_lastValid) g_last = p;
        return r;
    }
    if (g_mouseOn && msg == WM_MOUSEWHEEL) {
        InterlockedExchangeAdd(&g_wheel, GET_WHEEL_DELTA_WPARAM(wp));
        return 0;
    }
    return CallWindowProcW(prev, w, msg, wp, lp);
}

void MouseOn() {
    InterlockedExchange(&g_mouseDx, 0);
    InterlockedExchange(&g_mouseDy, 0);
    InterlockedExchange(&g_wheel, 0);
    if (!g_cfg.mouse) return;
    if (!g_prevProc) {
        HWND w = At<HWND>(kGameWindow);
        DWORD pid = 0;
        if (!w || !IsWindow(w) || !GetWindowThreadProcessId(w, &pid) || pid != GetCurrentProcessId()) {
            Log(0, "mouse: no game window (%p), keyboard and pad only", w);
            return;
        }
        WNDPROC prev = reinterpret_cast<WNDPROC>(GetWindowLongPtrW(w, GWLP_WNDPROC));
        if (!prev) {
            Log(0, "mouse: cannot read the window procedure (%lu)", GetLastError());
            return;
        }
        g_prevProc = prev;
        g_hwnd = w;
        SetLastError(0);
        if (!SetWindowLongPtrW(w, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(&MouseProc)) && GetLastError()) {
            Log(0, "mouse: cannot subclass the game window (%lu)", GetLastError());
            g_prevProc = nullptr;
            g_hwnd = nullptr;
            return;
        }
        Log(1, "mouse: game window %p subclassed (previous procedure %p)", w, prev);
    }
    g_lastValid = CursorInClient(g_hwnd, &g_last);
    InterlockedExchange(&g_mouseOn, 1);
}

// the subclass comes out only if it is still the window's procedure; if another module subclassed the window after
// the photo mode, it stays in the chain and only passes messages on (switched off by g_mouseOn)
void MouseOff() {
    InterlockedExchange(&g_mouseOn, 0);
    if (!g_prevProc || !g_hwnd) return;
    if (!IsWindow(g_hwnd)) {
        g_prevProc = nullptr;
        g_hwnd = nullptr;
        return;
    }
    if (reinterpret_cast<WNDPROC>(GetWindowLongPtrW(g_hwnd, GWLP_WNDPROC)) == &MouseProc) {
        SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(g_prevProc));
        Log(1, "mouse: window procedure given back");
        g_prevProc = nullptr;
        g_hwnd = nullptr;
    } else {
        Log(0, "mouse: another module subclassed the game window after the photo mode; staying in the chain, inactive");
    }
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

// the feedback of a screenshot: a flash when the frame is taken, a message when the file is written (or not). Set by
// the render thread, the game loop and the PNG worker, read by the present; only while the photo mode is on
SRWLOCK g_uiLock = SRWLOCK_INIT;
struct ShotNotice {
    bool on;                       // photo mode active: messages are taken
    ULONGLONG flashAt, textAt;     // 0 = none
    char title[24], text[64];
};
ShotNotice g_notice;
ULONGLONG(WINAPI *g_uiClock)() = GetTickCount64;  // the offline render test sets its own

void NoticeOn(bool on) {
    AcquireSRWLockExclusive(&g_uiLock);
    g_notice = {};
    g_notice.on = on;
    ReleaseSRWLockExclusive(&g_uiLock);
}

void NoticeFlash() {
    AcquireSRWLockExclusive(&g_uiLock);
    if (g_notice.on) g_notice.flashAt = g_uiClock();
    ReleaseSRWLockExclusive(&g_uiLock);
}

void NoticeText(const char *title, const char *text) {
    AcquireSRWLockExclusive(&g_uiLock);
    if (g_notice.on) {
        g_notice.textAt = g_uiClock();
        snprintf(g_notice.title, sizeof(g_notice.title), "%s", title);
        snprintf(g_notice.text, sizeof(g_notice.text), "%s", text);
    }
    ReleaseSRWLockExclusive(&g_uiLock);
}

const char kNotSaved[] = "PHOTO NOT SAVED";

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
        NoticeText(kNotSaved, "The folder cannot be written");
    } else {
        PngFile png = {file, false};
        int ok = stbi_write_png_to_func(WriteChunk, &png, shot->w, shot->h, 3, shot->rgb, shot->w * 3);
        if (!FlushFileBuffers(file)) png.failed = true;
        if (!CloseHandle(file)) png.failed = true;
        if (ok && !png.failed) {
            Log(0, "screenshot: %ls (%dx%d)", path, shot->w, shot->h);
            char name[64];
            snprintf(name, sizeof(name), "%ls", wcsrchr(path, L'\\') + 1);  // TRU_<date>.png, plain ASCII
            NoticeText("PHOTO SAVED", name);
        } else {
            DWORD error = GetLastError();
            DeleteFileW(path);
            Log(0, "screenshot: %s, nothing kept (%lu)", ok ? "writing the file failed (disk full?)" : "PNG encoder failed",
                error);
            NoticeText(kNotSaved, ok ? "Writing the file failed" : "PNG encoder failed");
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
        NoticeText(kNotSaved, "See TruPhotoMode.log");
        return;
    }
    NoticeFlash();
    InterlockedIncrement(&g_shotsSaving);
    HANDLE th = CreateThread(nullptr, 0, SaveShot, shot, 0, nullptr);
    if (th) {
        CloseHandle(th);
    } else {
        Log(0, "screenshot: no worker thread (%lu)", GetLastError());
        NoticeText(kNotSaved, "See TruPhotoMode.log");
        free(shot->rgb);
        delete shot;
        InterlockedDecrement(&g_shotsSaving);
    }
}

bool g_shotBroken;

void RequestShot() {
    if (!g_present || !g_cfg.screenshot || g_shotBroken) {
        NoticeText(kNotSaved, g_shotBroken ? "See TruPhotoMode.log" : "Screenshots are off (Screenshot=0)");
        return;
    }
    if (g_shotsSaving > 2) {
        Log(0, "screenshot: still saving the previous ones, skipped");
        NoticeText(kNotSaved, "Still saving the previous ones");
        return;
    }
    InterlockedExchange(&g_shotPending, 1);
}

int CaptureFilter(unsigned code) {
    Log(0, "exception 0x%08x in the screenshot: screenshots switched off for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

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
        NoticeText(kNotSaved, "See TruPhotoMode.log");
    }
}

// --------------------------------------------------------------- on-screen UI

// the game loop builds the frame (what the panel and the hint bar show), the present draws it; the present may run on
// another thread than the game loop, so the frame is handed over as a copy under a lock (g_uiLock)
pmui::Frame g_uiFrame;    // written by the game loop
pmui::Overlay g_overlay;  // used by the present only
bool g_uiBroken;
const char *g_uiError;    // the last draw failure, logged when it changes
bool (*g_uiFocus)() = GameHasFocus;  // the offline render test stands in for the game window

void PublishUi(const pmui::Frame *frame) {
    AcquireSRWLockExclusive(&g_uiLock);
    if (frame) g_uiFrame = *frame;
    else g_uiFrame.visible = false;
    ReleaseSRWLockExclusive(&g_uiLock);
}

void DrawUi(BYTE *context) {
    pmui::Frame frame;
    AcquireSRWLockShared(&g_uiLock);
    frame = g_uiFrame;
    if (g_cfg.shotNotice && g_notice.on) {
        ULONGLONG now = g_uiClock();
        if (g_notice.flashAt) frame.flash = pmui::FlashAlpha(now - g_notice.flashAt);
        if (g_notice.textAt) frame.notice = pmui::NoticeAlpha(now - g_notice.textAt);
        memcpy(frame.noticeTitle, g_notice.title, sizeof(frame.noticeTitle));
        memcpy(frame.noticeText, g_notice.text, sizeof(frame.noticeText));
    }
    ReleaseSRWLockShared(&g_uiLock);
    // the font texture lives only while the UI is shown, and not while the game is in the background (alt-tab: the
    // game may re-create its device then, see TruPhotoMode_overlay.h)
    if ((!frame.visible && frame.flash <= 0 && frame.notice <= 0) || !g_uiFocus()) {
        g_overlay.Release();
        return;
    }
    // the same tests the engine's present makes: nothing is drawn into a frame that is not shown
    const BYTE *dm = At<const BYTE *>(kDeviceManager);
    IDirect3DSwapChain9 *chain = *reinterpret_cast<IDirect3DSwapChain9 **>(context + kSwapChain);
    if (!dm || *reinterpret_cast<const DWORD *>(dm + 0x10) != 0 || dm[0x15a] != 0 || !chain) return;
    const char *error = g_overlay.Draw(chain, frame, g_cfg.uiScale, g_cfg.uiFont) ? nullptr : g_overlay.LastError();
    if (error != g_uiError && error) Log(0, "ui: nothing drawn (%s)", error);
    g_uiError = error;
}

int UiFilter(unsigned code) {
    Log(0, "exception 0x%08x in the photo-mode UI: the UI is switched off for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

void SafeDrawUi(BYTE *context) {
    __try {
        DrawUi(context);
    } __except (UiFilter(GetExceptionCode())) {
        g_uiBroken = true;
    }
}

// a requested screenshot reads the back buffer first, then the UI is drawn on it: on screen, never in the PNG
int __fastcall PresentDetour(void *self, void *unused, RECT *src, RECT *dst, HWND window) {
    if (g_shotPending && !g_shotBroken) SafeCapture(static_cast<BYTE *>(self));
    if ((g_cfg.ui || g_cfg.shotNotice) && !g_uiBroken) SafeDrawUi(static_cast<BYTE *>(self));
    return g_present(self, unused, src, dst, window);
}

// --------------------------------------------------------------- photo mode

struct PhotoMode {
    bool active = false;
    bool orbit = true;
    int time = 0;              // 0 = frozen, 1 = slow motion, 2 = normal speed
    int runSpeed = 2;          // the speed TimeKey resumes at: 1 = slow motion, 2 = normal speed
    bool step = false;         // frozen: let one game loop run
    bool uiShown = true;       // the panel and the hint bar (UiKey / pad LB + Y), kept between entries
    pmui::Menu menu;
    pmui::Device device = pmui::kKeyboard;  // the hint bar follows the device used last
    pmui::Repeat repeat[4];    // up, down, left, right held in the panel
    // what the photo mode wrote, so that leaving puts back only that (the game may have changed the rest meanwhile)
    bool froze = false;        // the freeze bit was set by the photo mode in the last loop
    bool clockHeld = false;    // the render clock was stopped by the photo mode in the last loop
    float timeScaleWas = 1;    // time scale at entry
    float timeScaleSet = 1;    // the value the photo mode wrote last
    void *player = nullptr;
    // camera, engine euler convention: x = pitch (-pi/2 = level, 0 = straight up), z = yaw; roll is applied here
    float pitch = -kPi / 2, yaw = 0, roll = 0, fov = kPi / 4;
    float distance = 300;      // orbit distance
    float lift = 100;          // orbit target height above Lara's position
    float unit = 300;          // initial camera distance: the scale of every speed and limit
    Vec3 pos = {0, 0, 0};      // free camera position
    float entry[6];            // pitch, yaw, roll, fov, distance, lift at entry (Backspace)
    float focus = 300;         // focus distance: Lara's depth, or fixed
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

// --------------------------------------------------------------- collision

float Dot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

// the game's camera line of sight (0x5e8dd0 makes the same call): Query(0x302c5981, from, to, result, 0); result +0
// = hit kind (0 none), +0x10 = hit point, +0x20 = surface normal. All vectors 16-byte aligned as the game passes them
bool Cast(Vec3 from, Vec3 to, Vec3 *hit, Vec3 *normal) {
    __declspec(align(16)) float a[4] = {from.x, from.y, from.z, 1};
    __declspec(align(16)) float b[4] = {to.x, to.y, to.z, 1};
    __declspec(align(16)) float r[16] = {0};
    if (!reinterpret_cast<QueryFn>(kQuery)(kCameraLos, a, b, r, nullptr)) return false;
    *hit = {r[4], r[5], r[6]};
    *normal = {r[8], r[9], r[10]};
    return true;
}

// one straight move from a free point: on a hit, stop `margin` before it on the segment (never behind `from`)
bool Segment(Vec3 from, Vec3 to, float margin, Vec3 *out, Vec3 *normal) {
    *out = to;
    Vec3 d = Add(to, from, -1);
    float len2 = Dot(d, d);
    if (len2 < 1e-6f) return false;
    Vec3 hit;
    if (!Cast(from, to, &hit, normal)) return false;
    float t = Dot(Add(hit, from, -1), d) / len2;
    if (!(t >= -0.01f && t <= 1.01f)) return false;  // not on the segment (or NaN): ignore the answer
    float s = t - margin / sqrtf(len2);
    *out = Add(from, d, s > 0 ? s : 0);
    return true;
}

// from a free point towards `want`: stop before a wall, then slide once along it (the move without its part into the
// surface), checked by a second cast
Vec3 Sweep(Vec3 from, Vec3 want) {
    float margin = g_cfg.margin * g_pm.unit;
    Vec3 p, n;
    if (!Segment(from, want, margin, &p, &n)) return p;
    float nl = Length(n);
    if (nl < 0.5f || nl > 1.5f) return p;
    n = {n.x / nl, n.y / nl, n.z / nl};
    Vec3 rest = Add(want, p, -1);
    rest = Add(rest, n, -Dot(rest, n));
    if (Length(rest) < 1e-3f) return p;
    Vec3 q, n2;
    Segment(p, Add(p, rest, 1), margin, &q, &n2);
    return q;
}

// orbit: Lara (a little above her position) -> target -> camera, each leg from the free end of the previous one
Vec3 OrbitCollide(Vec3 lara, Vec3 target, Vec3 want) {
    float up = g_pm.lift * 0.5f;
    if (up < g_pm.unit * 0.05f) up = g_pm.unit * 0.05f;
    Vec3 start = Add(lara, {0, 0, 1}, up);
    Vec3 t, n;
    Segment(start, target, g_cfg.margin * g_pm.unit, &t, &n);
    Vec3 p;
    Segment(t, want, g_cfg.margin * g_pm.unit, &p, &n);
    return p;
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

// The game's own HUD and its button prompts, hidden while the photo mode is on.
// HUD: health, weapons, hints, subtitles and menus are script screens on one list ([0xcdc9e0]), drawn by one call per
// frame (0x5c5a35 -> 0x5a4340); the detour leaves that call out, as the game itself does for the picture of a save.
// The photo mode's own UI is drawn later, in the present hook; nothing of the game's state is written. Loading screens
// go through the same call, so it is left out only while the game plays (main state 1) and only in the one frame drawn
// right after a loop of the photo mode (the drawn-frame counter). Fades and flashes (the 2D batches, 0x5bfd60) stay.
// Prompts: instances in the world, created only by 0x70cc50, which puts their handle on the list [0xfae134]. The photo
// mode sets the engine's own hidden flag on them (new ones are found in every loop) and takes it off on leaving, only
// from those it set it on and only while the instance is still the same one.
volatile BYTE g_hideGameUi = 0;
volatile DWORD g_hideFrame = 0;            // the value of the drawn-frame counter in the frame to come

void __cdecl UiDrawDetour() {
    if (g_hideGameUi && At<DWORD>(kMainState) == 1 && At<DWORD>(kDrawnFrames) == g_hideFrame) return;
    reinterpret_cast<void(__cdecl *)()>(kUiDraw)();
}

struct Handle {
    BYTE *instance;
    DWORD id;
};

Handle g_hiddenPrompts[32];
int g_hiddenCount = 0;

void HideGameHud() {
    g_hideFrame = At<DWORD>(kDrawnFrames) + 1;
    g_hideGameUi = 1;
    BYTE **sentinel = At<BYTE **>(kPromptList);
    if (!sentinel) return;
    int guard = 0;
    for (BYTE **node = reinterpret_cast<BYTE **>(*sentinel); node && node != sentinel && guard < 64;
         node = reinterpret_cast<BYTE **>(*node), ++guard) {
        const Handle *h = reinterpret_cast<const Handle *>(node[2]);
        if (!h || !h->instance || *reinterpret_cast<DWORD *>(h->instance + kInstanceId) != h->id) continue;
        DWORD &flags = *reinterpret_cast<DWORD *>(h->instance + kInstanceFlags);
        if (flags & kInstanceHidden) continue;             // hidden already: by the photo mode, or by the game
        if (g_hiddenCount == 32) {
            // drop the entries whose instance is gone; still full: leave the prompt visible, it could not be given back
            int keep = 0;
            for (int i = 0; i < g_hiddenCount; ++i)
                if (*reinterpret_cast<DWORD *>(g_hiddenPrompts[i].instance + kInstanceId) == g_hiddenPrompts[i].id)
                    g_hiddenPrompts[keep++] = g_hiddenPrompts[i];
            g_hiddenCount = keep;
            if (g_hiddenCount == 32) return;
        }
        g_hiddenPrompts[g_hiddenCount++] = *h;
        flags |= kInstanceHidden;
        Log(1, "prompt hidden: instance %p, object %p", h->instance,
            *reinterpret_cast<void **>(h->instance + kInstanceObject));
    }
}

void ShowGameHud() {
    g_hideGameUi = 0;
    while (g_hiddenCount) {
        const Handle &h = g_hiddenPrompts[--g_hiddenCount];
        if (*reinterpret_cast<DWORD *>(h.instance + kInstanceId) == h.id)
            *reinterpret_cast<DWORD *>(h.instance + kInstanceFlags) &= ~kInstanceHidden;
    }
}

// Depth of field: the settings of this frame go into the engine's effect at the end of the main scene, before its draw is
// queued (TruPhotoMode_dof.h). The main scene is the one that takes the game's effect settings (the flush in the frame
// draw); other scenes run through the same function and are left alone. Only the frame drawn right after a loop of the
// photo mode is changed (as for the HUD), so leaving needs nothing: the engine resets the effect with the next scene.
bool g_dofReady;                   // both calls installed
bool g_dofBroken;
DWORD g_dofFrame;                  // the drawn-frame counter in the frame to come; 0 = the photo mode is off
void *g_mainScene;
unsigned g_dofApplied;             // frames changed, for the log

void __cdecl FlushDetour() {
    reinterpret_cast<void(__cdecl *)()>(kFlush)();
    const BYTE *device = At<const BYTE *>(kRenderDevice);
    g_mainScene = device ? *reinterpret_cast<void *const *>(device + 0xfa50) : nullptr;
}

BYTE *EffectOf(BYTE *manager, unsigned at) { return *reinterpret_cast<BYTE **>(manager + at); }

// the game's own switches made the effect: EnableFullscreenEffects, EnableDepthOfField (their gates at 0x516e86)
bool DofAvailable() {
    if (!g_dofReady || g_dofBroken) return false;
    const BYTE *device = At<const BYTE *>(kRenderDevice), *dm = At<const BYTE *>(kDeviceManager);
    if (!device || !dm || !dm[0x181] || !dm[0x182]) return false;
    BYTE *manager = *reinterpret_cast<BYTE *const *>(device + 0xfdd4);
    if (!manager || !manager[0]) return false;
    BYTE *effect = EffectOf(manager, 0xc);
    return effect && pmdof::Field<void *>(effect, pmdof::kLookup);
}

void ApplyDof(BYTE *manager) {
    BYTE *first = EffectOf(manager, 0xc), *second = EffectOf(manager, 0x10);  // two of them, each with its own settings
    if (second) pmdof::Off(second);
    if (g_cfg.dofMode == pmui::kDofOff) pmdof::Off(first);
    else pmdof::Focus(first, g_pm.focus, g_cfg.sharpRange, g_cfg.blur * pmdof::kBlurMax);
    if (g_dofApplied++ == 0) Log(1, "depth of field: drawn with focus %.0f, range %.2f, blur %.1f", g_pm.focus,
                                 g_cfg.sharpRange, g_cfg.blur);
}

int DofFilter(unsigned code) {
    Log(0, "exception 0x%08x in the depth of field: it stays as in the game for this session", code);
    return EXCEPTION_EXECUTE_HANDLER;
}

void __fastcall FinishDetour(BYTE *manager, void *unused, void *list, void *scene) {
    if (g_pm.active && g_cfg.dofMode != pmui::kDofGame && scene && scene == g_mainScene &&
        At<DWORD>(kDrawnFrames) == g_dofFrame) {
        __try {
            if (DofAvailable()) ApplyDof(manager);
        } __except (DofFilter(GetExceptionCode())) {
            g_dofBroken = true;
        }
    }
    reinterpret_cast<FinishFn>(kFinish)(manager, unused, list, scene);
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
    SaveEntry();

    g_pm.froze = false;
    g_pm.timeScaleWas = g_pm.timeScaleSet = At<float>(kTimeScale);
    g_pm.time = 0;
    g_pm.step = false;
    reinterpret_cast<SetModeFn>(kSetMode)(11);
    Log(1, "enter: camera mode 11, active camera now %p (debug camera %08lx)", At<void *>(kActiveCamera), kDebugCamera);
    QueryPerformanceCounter(&g_pm.last);
    g_pm.active = true;
    NoticeOn(true);
    MouseOn();
}

// stops or runs the world for the frame to come. The freeze bit does not stop the render device's own clock, which
// moves the water and other shaders: that is stopped too, with the engine's own switch
void HoldWorld(bool hold) {
    if (hold) At<DWORD>(kStreamFlags) |= kFreezeBit;
    else At<DWORD>(kStreamFlags) &= ~kFreezeBit;
    g_pm.froze = hold;
    if (hold) At<BYTE>(kRenderPause) = 1;
    else if (g_pm.clockHeld) At<BYTE>(kRenderPause) = 0;
    g_pm.clockHeld = hold;
}

// gives back only what the photo mode changed, judged on the engine state now (not on a copy taken at entry):
// - the gameplay camera, only while the debug camera is still the active one (engine call; skipped with engine=false);
// - the freeze bit, only if the photo mode set it (entry requires it clear, so a set bit is the plugin's);
// - the render clock, only if the photo mode stopped it and the pause menu is not open;
// - the time scale, only if it still holds the value the plugin wrote;
// - Lara's control (on at entry, which Enter requires), only while the game plays or shows the pause menu: during a
//   level load or a cinematic the game owns it and switches it on itself (0x5d5f45);
// - the game's HUD (the plugin's own switch) and the prompts the photo mode hid, if they still exist;
// - the game window's procedure (Mouse=1), only if the photo mode's subclass is still the first one.
// The debug camera's +0x90 / +0xa0 / +0xc0 need nothing: the game sets them again whenever it enters mode 11
// (0x5f2bda), and the view global is rebuilt every loop from the active camera, the gameplay one after the restore.
void Leave(const char *why, bool engine) {
    g_pm.active = false;
    if (g_dofApplied) Log(1, "depth of field: %u frames", g_dofApplied);
    g_dofApplied = 0;
    if (engine && At<DWORD>(kActiveCamera) == kDebugCamera)
        reinterpret_cast<RestoreFn>(kRestore)(reinterpret_cast<void *>(kCameraManager), nullptr);
    if (g_pm.froze) At<DWORD>(kStreamFlags) &= ~kFreezeBit;
    g_pm.froze = false;
    if (At<float>(kTimeScale) == g_pm.timeScaleSet) At<float>(kTimeScale) = g_pm.timeScaleWas;
    int state = At<int>(kMainState);
    BYTE mode = At<BYTE>(kGameMode);
    if (g_pm.clockHeld && mode != 6) At<BYTE>(kRenderPause) = 0;  // the pause menu has set it itself and clears it
    g_pm.clockHeld = false;
    bool control = state == 1 && (mode == 0 || mode == 6);
    if (control) At<BYTE>(kPlayerControl) = 1;
    ShowGameHud();
    PublishUi(nullptr);
    NoticeOn(false);
    MouseOff();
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

// orbit <-> free, keeping the view where it is
void SwitchCamera(float limit) {
    Vec3 target = Add(PlayerPos(), {0, 0, 1}, g_pm.lift);
    if (g_pm.orbit) {
        // with Collision=1 g_pm.pos is the position shown last loop (pulled in front of a wall if needed)
        if (!g_cfg.collision) g_pm.pos = Add(target, Forward(g_pm.pitch, g_pm.yaw), -g_pm.distance);
    } else {
        Vec3 dir = Add(target, g_pm.pos, -1);
        g_pm.distance = Clamp(Length(dir), g_pm.unit * 0.1f, limit);
        LookAlong(dir);
    }
    g_pm.orbit = !g_pm.orbit;
    Log(1, "mode %s", g_pm.orbit ? "orbit" : "free");
}

// the panel's view of the photo-mode state (TruPhotoMode_ui.h); the values it changes are session values: the ini
// is never written
pmui::Settings UiSettings() {
    pmui::Settings u;
    u.time = g_pm.time;
    u.runSpeed = g_pm.runSpeed;
    u.slowMotion = g_cfg.slowMotion;
    u.fov = g_pm.fov;
    u.roll = g_pm.roll;
    u.orbit = g_pm.orbit;
    u.moveSpeed = g_cfg.moveSpeed;
    u.collision = g_cfg.collision != 0;
    u.shotScale = g_cfg.shotScale;
    u.dof = g_cfg.dofMode;
    u.dofAvailable = DofAvailable();
    u.focusLara = g_cfg.focusLara != 0;
    u.focusDistance = g_pm.focus;
    u.sharpRange = g_cfg.sharpRange;
    u.blur = g_cfg.blur;
    return u;
}

pmui::Keys UiKeys() {
    pmui::Keys k;
    k.toggle = g_cfg.toggleKey;
    k.capture = g_cfg.captureKey;
    k.time = g_cfg.timeKey;
    k.ui = g_cfg.uiKey;
    k.padToggle = g_cfg.padToggle;
    return k;
}

// the panel: up / down select a row, left / right change its value (held keys repeat)
void Panel(float dt, float limit) {
    const bool held[4] = {g_down[VK_UP] || PadDown(XINPUT_GAMEPAD_DPAD_UP),
                          g_down[VK_DOWN] || PadDown(XINPUT_GAMEPAD_DPAD_DOWN),
                          g_down[VK_LEFT] || PadDown(XINPUT_GAMEPAD_DPAD_LEFT),
                          g_down[VK_RIGHT] || PadDown(XINPUT_GAMEPAD_DPAD_RIGHT)};
    int steps[4];
    for (int i = 0; i < 4; ++i) steps[i] = pmui::RepeatSteps(g_pm.repeat[i], held[i], dt);
    pmui::Settings u = UiSettings();
    unsigned changed = pmui::Navigate(g_pm.menu, u, steps[1] - steps[0], steps[3] - steps[2]);
    if (!(changed & (pmui::kChangedTime | pmui::kChangedValue | pmui::kChangedCamera))) return;
    g_pm.time = u.time;
    g_pm.runSpeed = u.runSpeed;
    g_cfg.slowMotion = u.slowMotion;
    g_pm.fov = u.fov;
    g_pm.roll = u.roll;
    g_cfg.moveSpeed = u.moveSpeed;
    g_cfg.collision = u.collision ? 1 : 0;
    g_cfg.shotScale = u.shotScale;
    g_cfg.dofMode = u.dof;
    g_cfg.focusLara = u.focusLara ? 1 : 0;
    g_pm.focus = u.focusDistance;
    g_cfg.sharpRange = u.sharpRange;
    g_cfg.blur = u.blur;
    if (changed & pmui::kChangedCamera) SwitchCamera(limit);
    char value[24];
    pmui::RowValue(g_pm.menu.sel, u, value, sizeof(value));
    Log(1, "panel: %s = %s", pmui::RowLabel(g_pm.menu.sel), value);
}

// the game loop publishes what the panel shows; the present hook draws it
void UpdateUi() {
    if (!g_cfg.ui) return;
    if (!g_pm.uiShown) {
        PublishUi(nullptr);
        return;
    }
    pmui::Frame frame;
    pmui::BuildFrame(frame, g_pm.menu, UiSettings(), g_pm.device, UiKeys());
    PublishUi(&frame);
}

// focus on Lara: her depth along the view, at the height the camera looked at on entry
void FollowFocus(Vec3 lara) {
    if (!g_cfg.focusLara) return;
    Vec3 body = Add(lara, {0, 0, 1}, g_pm.entry[5]);
    g_pm.focus = Clamp(Dot(Add(body, g_pm.pos, -1), Forward(g_pm.pitch, g_pm.yaw)), pmdof::kFocusMin, pmdof::kFocusMax);
}

void Control(float dt) {
    // keys give -1 / 0 / 1, the pad adds its analog values (Start and Back stay with the game)
    const bool padLb = PadDown(XINPUT_GAMEPAD_LEFT_SHOULDER);
    bool fast = g_down[VK_SHIFT] || PadDown(XINPUT_GAMEPAD_RIGHT_SHOULDER);
    bool slow = g_down[VK_CONTROL] || padLb;
    float speed = fast ? g_cfg.fast : (slow ? g_cfg.slow : 1.0f);
    float move = g_cfg.moveSpeed * g_pm.unit * speed * dt;
    float turn = g_cfg.turnSpeed * speed * dt;
    float limit = g_cfg.radius > 0 ? g_cfg.radius * g_pm.unit : 1e9f;
    // UiKey / pad LB + Y: hide or show the panel and the hint bar
    if (g_cfg.ui && (g_pressed[g_cfg.uiKey] || (padLb && PadPressed(XINPUT_GAMEPAD_Y)))) {
        g_pm.uiShown = !g_pm.uiShown;
        Log(1, "ui %s", g_pm.uiShown ? "shown" : "hidden");
    }
    // while the panel is shown the arrows and the D-pad drive it (look: mouse, right stick, numpad 8 / 4 / 6 / 2;
    // roll and field of view: the panel, Z / C, PgUp / PgDn, the wheel); with the panel hidden they work as in 0.2
    const bool panel = g_cfg.ui && g_pm.uiShown;
    float look = g_cfg.padLook * (g_pad.ry * (g_cfg.padInvertY ? -1.0f : 1.0f));
    float forward = Key('W') - Key('S') + g_pad.ly;
    float sideways = Key('D') - Key('A') + g_pad.lx;
    float up = Key('E') - Key('Q') + g_pad.rt - g_pad.lt;
    float yaw = Key(VK_NUMPAD4) - Key(VK_NUMPAD6) - g_cfg.padLook * g_pad.rx;
    float pitch = Key(VK_NUMPAD8) - Key(VK_NUMPAD2) + look;
    float roll = Key('C') - Key('Z');
    float zoom = Key(VK_NEXT) + Key(VK_SUBTRACT) - Key(VK_PRIOR) - Key(VK_ADD);
    if (!panel) {
        yaw += Key(VK_LEFT) - Key(VK_RIGHT);
        pitch += Key(VK_UP) - Key(VK_DOWN);
        roll += PadKey(XINPUT_GAMEPAD_DPAD_RIGHT) - PadKey(XINPUT_GAMEPAD_DPAD_LEFT);
        zoom += PadKey(XINPUT_GAMEPAD_DPAD_DOWN) - PadKey(XINPUT_GAMEPAD_DPAD_UP);
    }
    // mouse: what the window saw since the last loop, used only while the game is in front
    LONG mdx = InterlockedExchange(&g_mouseDx, 0), mdy = InterlockedExchange(&g_mouseDy, 0);
    LONG wheel = InterlockedExchange(&g_wheel, 0);
    if (!g_mouseOn || !GameHasFocus()) mdx = mdy = wheel = 0;
    const float perPixel = 0.0025f * g_cfg.mouseSpeed;  // radians per pixel at MouseSpeed=1

    // the hint bar shows the glyphs of the device used last
    bool keyboardInput = mdx || mdy || wheel;
    for (int k = 1; k < 256 && !keyboardInput; ++k) keyboardInput = g_down[k];
    bool padInput = g_pad.buttons || g_pad.lx || g_pad.ly || g_pad.rx || g_pad.ry || g_pad.lt || g_pad.rt;
    g_pm.device = pmui::PickDevice(g_pm.device, keyboardInput, padInput);

    if (g_pressed[VK_TAB] || (PadPressed(XINPUT_GAMEPAD_Y) && !padLb)) SwitchCamera(limit);
    if (g_pressed[VK_BACK] || PadPressed(XINPUT_GAMEPAD_X)) LoadEntry();
    if (g_pressed[g_cfg.captureKey] || PadPressed(XINPUT_GAMEPAD_A)) RequestShot();

    const int timeWas = g_pm.time;
    if (panel) {
        Panel(dt, limit);
    } else {
        for (pmui::Repeat &r : g_pm.repeat) pmui::RepeatSteps(r, false, dt);
    }
    g_pm.yaw += turn * yaw - perPixel * mdx;
    g_pm.pitch += turn * pitch - perPixel * mdy * (g_cfg.mouseInvertY ? -1.0f : 1.0f);
    g_pm.pitch = Clamp(g_pm.pitch, -kPi + 0.05f, -0.05f);
    g_pm.roll += turn * 0.5f * roll;
    if (g_pressed['X']) g_pm.roll = 0;
    g_pm.roll = pmui::WrapAngle(g_pm.roll);
    // TimeKey (pad B): frozen <-> running at the chosen speed; SlowKey (pad LB + B): running speed slow <-> normal
    // (from frozen it starts the world in slow motion); StepKey: one game loop while frozen
    const bool padB = PadPressed(XINPUT_GAMEPAD_B);
    if (g_pressed[g_cfg.slowKey] || (padB && padLb)) {
        g_pm.runSpeed = g_pm.time == 0 ? 1 : (g_pm.runSpeed == 1 ? 2 : 1);
        g_pm.time = g_pm.runSpeed;
    } else if (g_pressed[g_cfg.timeKey] || padB) {
        g_pm.time = g_pm.time == 0 ? g_pm.runSpeed : 0;
    }
    if (g_pm.time != timeWas)
        Log(1, "time: %s", g_pm.time == 0 ? "frozen" : (g_pm.time == 1 ? "slow motion" : "normal speed"));
    if (g_pressed[g_cfg.stepKey]) {
        if (g_pm.time == 0) {
            g_pm.step = true;
            Log(1, "time: one step");
        } else {
            Log(1, "time: step ignored (the world is running)");
        }
    }
    g_pm.fov += turn * 0.5f * zoom;
    if (wheel) g_pm.fov *= powf(0.92f, wheel / static_cast<float>(WHEEL_DELTA));  // wheel up = narrower
    g_pm.fov = Clamp(g_pm.fov, pmui::kFovMin, pmui::kFovMax);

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
        Vec3 target = Add(lara, {0, 0, 1}, g_pm.lift);
        Vec3 want = Add(target, Forward(g_pm.pitch, g_pm.yaw), -g_pm.distance);
        // the orbit keeps its distance; only the position shown comes in front of a wall
        g_pm.pos = g_cfg.collision ? OrbitCollide(lara, target, want) : want;
    } else {
        Vec3 want = Add(g_pm.pos, fwd, move * forward);
        want = Add(want, right, move * sideways);
        want.z += move * up;
        Vec3 off = Add(want, lara, -1);
        float len = Length(off);
        if (len > limit) want = Add(lara, off, limit / len);
        // from the last position shown (free of walls) to the new one
        g_pm.pos = g_cfg.collision ? Sweep(g_pm.pos, want) : want;
    }
    FollowFocus(lara);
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
    if (!g_cfg.viewSync) return;
    // what the camera's own setters write next to the transform (0x5ef020, tail of 0x5ef0e0): the position (its w
    // kept), the transform's column 3, and the engine's euler of the transform
    float *position = reinterpret_cast<float *>(cam + kCamPosition);
    position[0] = g_pm.pos.x;
    position[1] = g_pm.pos.y;
    position[2] = g_pm.pos.z;
    memcpy(cam + kCamViewPos, transform + 12, 4 * sizeof(float));
    __declspec(align(16)) float rot[4] = {0, 0, 0, 0};
    reinterpret_cast<EulerOfFn>(kEulerOf)(rot, transform);
    memcpy(cam + kCamEuler, rot, sizeof(rot));
}

void OnLoop() {
    PollKeys(g_pm.active);
    if (g_pressed[g_cfg.toggleKey] || PadPressed(static_cast<WORD>(g_cfg.padToggle))) {
        // the hint bar starts with the glyphs of the device that entered
        g_pm.device = g_pressed[g_cfg.toggleKey] ? pmui::kKeyboard : pmui::kPad;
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
    HoldWorld(!run);
    g_pm.timeScaleSet = g_pm.time == 1 ? g_pm.timeScaleWas * g_cfg.slowMotion : g_pm.timeScaleWas;
    At<float>(kTimeScale) = g_pm.timeScaleSet;
    At<BYTE>(kPlayerControl) = 0;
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
    if (g_cfg.hideHud) HideGameHud();
    g_dofFrame = At<DWORD>(kDrawnFrames) + 1;
    UpdateUi();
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

// an existing 5-byte call at `va` goes to `detour` instead (which calls the old target itself)
bool Redirect(DWORD va, void *detour) {
    BYTE call[5] = {0xe8};
    DWORD rel = reinterpret_cast<DWORD>(detour) - (va + 5);
    memcpy(call + 1, &rel, 4);
    return Write(va, call, sizeof(call));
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
    g_cfg.slowKey = GetPrivateProfileIntA("PhotoMode", "SlowKey", 'R', ini) & 0xff;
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
    g_cfg.hideHud = GetPrivateProfileIntA("PhotoMode", "HideHud", 1, ini);
    g_cfg.viewSync = GetPrivateProfileIntA("PhotoMode", "ViewSync", 1, ini);
    g_cfg.collision = GetPrivateProfileIntA("PhotoMode", "Collision", 1, ini);
    g_cfg.margin = Clamp(IniFloat(ini, "CollisionMargin", g_cfg.margin, true), 0.0f, 0.5f);
    g_cfg.mouse = GetPrivateProfileIntA("PhotoMode", "Mouse", 1, ini);
    g_cfg.mouseSpeed = IniFloat(ini, "MouseSpeed", g_cfg.mouseSpeed);
    g_cfg.mouseInvertY = GetPrivateProfileIntA("PhotoMode", "MouseInvertY", 0, ini);
    g_cfg.ui = GetPrivateProfileIntA("PhotoMode", "Ui", 1, ini);
    g_cfg.shotNotice = GetPrivateProfileIntA("PhotoMode", "ShotNotice", 1, ini);
    g_cfg.uiScale = Clamp(IniFloat(ini, "UiScale", g_cfg.uiScale), 0.5f, 2.0f);
    g_cfg.uiKey = GetPrivateProfileIntA("PhotoMode", "UiKey", 'H', ini) & 0xff;
    g_cfg.dof = GetPrivateProfileIntA("PhotoMode", "DepthOfField", 1, ini);
    g_cfg.dofMode = GetPrivateProfileIntA("PhotoMode", "DofMode", pmui::kDofGame, ini);
    if (g_cfg.dofMode < 0 || g_cfg.dofMode >= pmui::kDofModes) g_cfg.dofMode = pmui::kDofGame;
    g_cfg.focusLara = GetPrivateProfileIntA("PhotoMode", "FocusOnLara", 1, ini);
    g_cfg.sharpRange = Clamp(IniFloat(ini, "SharpRange", g_cfg.sharpRange), 0.01f, 3.0f);
    g_cfg.blur = Clamp(IniFloat(ini, "Blur", g_cfg.blur), 0.1f, 1.0f);
    if (!MultiByteToWideChar(CP_ACP, 0, ini, -1, g_iniW, MAX_PATH)) g_iniW[0] = 0;
    if (g_iniW[0]) GetPrivateProfileStringW(L"PhotoMode", L"UiFont", L"Segoe UI", g_cfg.uiFont, 64, g_iniW);
    Log(0, "TruPhotoMode %s - ToggleKey 0x%02x Screenshot %d CaptureKey 0x%02x Pad %d PadToggle 0x%04x HideHud %d "
        "ViewSync %d Collision %d (margin %.3f) Mouse %d (speed %.2f, invert %d) Ui %d (scale %.2f, key 0x%02x, font %ls)",
        kVersion, g_cfg.toggleKey, g_cfg.screenshot, g_cfg.captureKey, g_cfg.pad, g_cfg.padToggle, g_cfg.hideHud,
        g_cfg.viewSync, g_cfg.collision, g_cfg.margin, g_cfg.mouse, g_cfg.mouseSpeed, g_cfg.mouseInvertY, g_cfg.ui,
        g_cfg.uiScale, g_cfg.uiKey, g_cfg.uiFont);
    if (GetModuleHandleA("TR8-Menu-Hook.asi") || GetModuleHandleA("TR8-Menu-Hook.dll")) {
        Log(0, "refused: TRLAU-menu-hook is loaded (it hooks the same game loop and has its own free camera)");
        return;
    }
    bool dof = g_cfg.dof != 0;
    for (const GuardSite &s : kGuardSites) {
        if (s.outfits) continue;                          // outfits come with a later version
        if (s.dof) {  // other bytes there (another plugin): the photo mode works, without its own depth of field
            if (dof && (!Readable(s.va, s.len) || memcmp(reinterpret_cast<const void *>(s.va), s.orig, s.len) != 0)) {
                Log(0, "no depth of field: bytes at 0x%08lx differ (%s)", s.va, s.what);
                dof = false;
            }
            continue;
        }
        if (s.present && !g_cfg.screenshot && !g_cfg.ui) continue;  // the present sites: Screenshot=1 or Ui=1
        if (s.hud && !g_cfg.hideHud) continue;                      // the HUD and prompt sites: HideHud=1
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
    if (g_cfg.screenshot || g_cfg.ui) {
        g_present = reinterpret_cast<PresentFn>(Hook(kPresent, kPresentCopy, reinterpret_cast<void *>(&PresentDetour)));
        if (!g_present) Log(0, "no screenshots and no UI: could not install the present hook (%lu)", GetLastError());
    }
    if (g_cfg.hideHud) {
        if (!Redirect(kUiDrawCall, reinterpret_cast<void *>(&UiDrawDetour)))
            Log(0, "the game's HUD stays: could not write the call at 0x%08lx (%lu)", kUiDrawCall, GetLastError());
    }
    if (dof) {
        g_dofReady = Redirect(kFlushCall, reinterpret_cast<void *>(&FlushDetour)) &&
                     Redirect(kFinishCall, reinterpret_cast<void *>(&FinishDetour));
        if (!g_dofReady) Log(0, "no depth of field: could not write its calls (%lu)", GetLastError());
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
