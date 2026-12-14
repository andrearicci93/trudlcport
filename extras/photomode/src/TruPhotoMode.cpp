// TruPhotoMode.asi 0.1 - photo mode (extra `photomode`, enhancement, issue #152). A key freezes the game, hides the
// HUD, takes Lara's controls away and hands the camera to the player (orbit around Lara, or free flight within a
// radius); the same key gives everything back exactly as it was. Written from scratch; the engine facts it relies on
// are in extras/photomode/README.md, each site checked offline by tools/photomode_sites.py.
//
// The only code write is a 5-byte jmp at GAMELOOP_Process (0x5dfbe0): the photo mode runs once per game loop, on the
// game thread, before the original loop body (the trampoline replays the 11 original bytes). Everything else is a
// call into the engine (camera mode, camera restore, matrix build / inverse) or a run-time flag the game itself owns
// (freeze bit, hide-UI byte, player control byte); the flags are put back to the values they had on entry.
// Nothing is installed unless every guard site holds the expected bytes (TruPhotoMode_sites.h, generated).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

#include "TruPhotoMode_sites.h"

#pragma comment(lib, "user32.lib")

namespace {

const char kVersion[] = "0.1";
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
const DWORD kHideUi = 0x00cdc9a0;
const DWORD kPlayerControl = 0x008ab4e6;
const DWORD kInstancePos = 0x20;           // player instance position (offline: read by the player switch)
// camera layout (hypothesis, TRLAU-menu-hook; checked by the first in-game test)
const DWORD kCamTransform = 0x10;          // 4x4 matrix, column 3 = position
const DWORD kCamInverse = 0x50;
const DWORD kCamFov = 0xb0;                // radians

typedef void(__cdecl *GameLoopFn)(void *);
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
    float radius = 6.0f;        // limit around Lara, in initial camera distances
    int log = 1;
};

Config g_cfg;
char g_logPath[MAX_PATH];
GameLoopFn g_original;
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

void PollKeys() {
    bool focus = GameHasFocus();
    for (int k = 1; k < 256; ++k) {
        bool now = focus && (GetAsyncKeyState(k) & 0x8000) != 0;
        g_pressed[k] = now && !g_down[k];
        g_down[k] = now;
    }
}

// --------------------------------------------------------------- photo mode

struct PhotoMode {
    bool active = false;
    bool orbit = true;
    bool hudHidden = true;
    // entry state, put back on exit
    DWORD freezeWas = 0;
    BYTE hideUiWas = 0;
    BYTE controlWas = 0;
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

void Enter() {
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
    g_pm.hudHidden = true;
    SaveEntry();

    g_pm.freezeWas = At<DWORD>(kStreamFlags) & kFreezeBit;
    g_pm.hideUiWas = At<BYTE>(kHideUi);
    g_pm.controlWas = At<BYTE>(kPlayerControl);
    reinterpret_cast<SetModeFn>(kSetMode)(11);
    Log(1, "enter: camera mode 11, active camera now %p (debug camera %08lx)", At<void *>(kActiveCamera), kDebugCamera);
    QueryPerformanceCounter(&g_pm.last);
    g_pm.active = true;
}

void Leave(const char *why) {
    g_pm.active = false;
    reinterpret_cast<RestoreFn>(kRestore)(reinterpret_cast<void *>(kCameraManager), nullptr);
    At<DWORD>(kStreamFlags) = (At<DWORD>(kStreamFlags) & ~kFreezeBit) | g_pm.freezeWas;
    At<BYTE>(kHideUi) = g_pm.hideUiWas;
    At<BYTE>(kPlayerControl) = g_pm.controlWas;
    Log(1, "leave (%s): active camera %p", why, At<void *>(kActiveCamera));
}

void Control(float dt) {
    float speed = g_down[VK_SHIFT] ? g_cfg.fast : (g_down[VK_CONTROL] ? g_cfg.slow : 1.0f);
    float move = g_cfg.moveSpeed * g_pm.unit * speed * dt;
    float turn = g_cfg.turnSpeed * speed * dt;
    float limit = g_cfg.radius * g_pm.unit;

    if (g_pressed[VK_TAB]) {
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
    if (g_pressed[VK_BACK]) LoadEntry();

    if (g_down[VK_LEFT]) g_pm.yaw += turn;
    if (g_down[VK_RIGHT]) g_pm.yaw -= turn;
    if (g_down[VK_UP]) g_pm.pitch += turn;
    if (g_down[VK_DOWN]) g_pm.pitch -= turn;
    g_pm.pitch = Clamp(g_pm.pitch, -kPi + 0.05f, -0.05f);
    if (g_down['Z']) g_pm.roll -= turn * 0.5f;
    if (g_down['C']) g_pm.roll += turn * 0.5f;
    if (g_pressed['X']) g_pm.roll = 0;
    if (g_down[VK_PRIOR] || g_down[VK_ADD]) g_pm.fov -= turn * 0.5f;
    if (g_down[VK_NEXT] || g_down[VK_SUBTRACT]) g_pm.fov += turn * 0.5f;
    g_pm.fov = Clamp(g_pm.fov, 0.1f, 2.6f);
    if (g_pressed['H']) g_pm.hudHidden = !g_pm.hudHidden;

    Vec3 fwd = Forward(g_pm.pitch, g_pm.yaw);
    Vec3 right = {cosf(g_pm.yaw), sinf(g_pm.yaw), 0};  // matrix column 0 at roll 0
    Vec3 lara = PlayerPos();
    if (g_pm.orbit) {
        // W/S: closer / farther; A/D: around Lara; Q/E: target down / up
        if (g_down['W']) g_pm.distance -= move;
        if (g_down['S']) g_pm.distance += move;
        if (g_down['A']) g_pm.yaw -= turn;
        if (g_down['D']) g_pm.yaw += turn;
        if (g_down['Q']) g_pm.lift -= move;
        if (g_down['E']) g_pm.lift += move;
        g_pm.lift = Clamp(g_pm.lift, -limit * 0.5f, limit * 0.5f);
        g_pm.distance = Clamp(g_pm.distance, g_pm.unit * 0.1f, limit - fabsf(g_pm.lift));
        g_pm.pos = Add(Add(lara, {0, 0, 1}, g_pm.lift), Forward(g_pm.pitch, g_pm.yaw), -g_pm.distance);
    } else {
        if (g_down['W']) g_pm.pos = Add(g_pm.pos, fwd, move);
        if (g_down['S']) g_pm.pos = Add(g_pm.pos, fwd, -move);
        if (g_down['A']) g_pm.pos = Add(g_pm.pos, right, -move);
        if (g_down['D']) g_pm.pos = Add(g_pm.pos, right, move);
        if (g_down['Q']) g_pm.pos.z -= move;
        if (g_down['E']) g_pm.pos.z += move;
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
    PollKeys();
    if (g_pressed[g_cfg.toggleKey]) {
        if (g_pm.active) Leave("key");
        else Enter();
    }
    if (!g_pm.active) return;
    if (At<void *>(kPlayerInstance) != g_pm.player) {
        Leave("the player instance changed");
        return;
    }
    // the game clears the freeze bit on its own in some paths: re-assert every loop
    At<DWORD>(kStreamFlags) |= kFreezeBit;
    At<BYTE>(kPlayerControl) = 0;
    At<BYTE>(kHideUi) = g_pm.hudHidden ? 1 : g_pm.hideUiWas;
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
}

void __cdecl GameLoopDetour(void *tracker) {
    if (!g_broken) SafeLoop();
    g_original(tracker);
}

bool Hook() {
    BYTE *tramp = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!tramp) return false;
    memcpy(tramp, reinterpret_cast<void *>(kGameLoop), kGameLoopCopy);  // position independent: push, test [abs]
    tramp[kGameLoopCopy] = 0xe9;
    *reinterpret_cast<DWORD *>(tramp + kGameLoopCopy + 1) =
        (kGameLoop + kGameLoopCopy) - (reinterpret_cast<DWORD>(tramp) + kGameLoopCopy + 5);
    FlushInstructionCache(GetCurrentProcess(), tramp, 32);
    g_original = reinterpret_cast<GameLoopFn>(tramp);

    BYTE jmp[kGameLoopCopy];
    memset(jmp, 0x90, sizeof(jmp));
    jmp[0] = 0xe9;
    *reinterpret_cast<DWORD *>(jmp + 1) = reinterpret_cast<DWORD>(&GameLoopDetour) - (kGameLoop + 5);
    return Write(kGameLoop, jmp, sizeof(jmp));
}

float IniFloat(const char *ini, const char *key, float def) {
    char buf[32], defs[32];
    sprintf(defs, "%g", def);
    GetPrivateProfileStringA("PhotoMode", key, defs, buf, sizeof(buf), ini);
    float v = static_cast<float>(atof(buf));
    return v > 0 ? v : def;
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

    int enabled = GetPrivateProfileIntA("PhotoMode", "Enabled", 0, ini);
    g_cfg.toggleKey = GetPrivateProfileIntA("PhotoMode", "ToggleKey", VK_F10, ini) & 0xff;
    g_cfg.moveSpeed = IniFloat(ini, "MoveSpeed", g_cfg.moveSpeed);
    g_cfg.turnSpeed = IniFloat(ini, "TurnSpeed", g_cfg.turnSpeed);
    g_cfg.fast = IniFloat(ini, "FastFactor", g_cfg.fast);
    g_cfg.slow = IniFloat(ini, "SlowFactor", g_cfg.slow);
    g_cfg.radius = IniFloat(ini, "Radius", g_cfg.radius);
    g_cfg.log = GetPrivateProfileIntA("PhotoMode", "LogLevel", 1, ini);
    Log(0, "TruPhotoMode %s - Enabled %d ToggleKey 0x%02x", kVersion, enabled, g_cfg.toggleKey);
    if (!enabled) {
        Log(0, "disabled in the ini - nothing installed");
        return;
    }
    if (GetModuleHandleA("TR8-Menu-Hook.asi") || GetModuleHandleA("TR8-Menu-Hook.dll")) {
        Log(0, "refused: TRLAU-menu-hook is loaded (it hooks the same game loop and has its own free camera)");
        return;
    }
    for (const GuardSite &s : kGuardSites) {
        if (s.outfits) continue;  // outfits come with 0.2
        if (!Readable(s.va, s.len) || memcmp(reinterpret_cast<const void *>(s.va), s.orig, s.len) != 0) {
            Log(0, "refused: bytes at 0x%08lx differ (%s) - not the expected tru.exe, nothing installed", s.va, s.what);
            return;
        }
    }
    if (!Hook()) {
        Log(0, "refused: could not install the game loop hook (%lu)", GetLastError());
        return;
    }
    Log(0, "installed: press 0x%02x in game", g_cfg.toggleKey);
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
