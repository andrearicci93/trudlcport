// Offline check of the cutscene focus: the built TruDoF.asi (Cinematic=1) is loaded over the exe's own code and data,
// and called through the call it patched, with a made-up cutscene, actors, camera and effect manager. The camera is set
// with the exe's own function (0x5eda10), the effect is cleared (0x517230) and finished (0x517570) by the exe.
// Usage: cine_check.exe <tru.exe> <TruDoF.asi>   (exit 0 = PASS). Built with /DBREAK_CINE (the camera looks the other
// way, so nobody is in the shot) it must FAIL (cine_check.cmd).
#include <windows.h>
#include <stdio.h>
#include "../src/TruDoF_cine.h"

using namespace dofcine;

namespace {

int g_fails;

void Expect(bool ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++g_fails;
}

template <typename T> T &Set(Byte *p, unsigned at) { return *reinterpret_cast<T *>(p + at); }
template <typename T> T &G(DWORD va) { return *reinterpret_cast<T *>(va); }

typedef void(__fastcall *ResetFn)(Byte *effect);
typedef void(__fastcall *EndFn)(Byte *effect, void *unused, void *list, void *scene);
typedef void(__fastcall *CamBuildFn)(void *camera, void *unused, const float *position, const float *euler);
typedef void(__fastcall *CineFn)(Byte *cine);

__declspec(align(16)) Byte g_effect[2][dofx::kEffectSize], g_camera[0x100];
Byte g_renderer[0x100], g_arena[0x8000], g_cine[0x120], g_actors[4 * kActorSize], g_inst[4][0x400];
Byte g_device[0x10000], g_manager[0x40], g_dm[0x200];
float g_bones[4][116][16];
DWORD g_pool[4];
void *g_added;

void __fastcall Add(void *, void *, void *drawable) { g_added = drawable; }  // for 0x5027c0, the list of draws

Byte *End() {
    g_pool[0] = reinterpret_cast<DWORD>(g_arena);
    g_pool[1] = 0;
    g_pool[2] = sizeof(g_arena);
    g_pool[3] = 0;
    g_added = nullptr;
    int list = 0, scene = 0;
    reinterpret_cast<EndFn>(0x517570)(g_effect[0], nullptr, &list, &scene);
    return static_cast<Byte *>(g_added);
}

void Clear() {
    for (Byte *e : g_effect) reinterpret_cast<ResetFn>(0x517230)(e);
}

// a standing figure: bones from the feet to `height`, 40 units deep, 100 wide
void Figure(int i, unsigned id, int bones, float x, float y, float z, float height) {
    Byte *a = g_actors + i * kActorSize;
    Set<unsigned>(a, kActorId) = id;
    Set<int>(a, kActorBones) = bones;
    Set<Byte *>(a, kActorInstance) = g_inst[i];
    Set<float *>(g_inst[i], kInstanceMatrices) = &g_bones[i][0][0];
    Set<unsigned>(g_inst[i], kInstanceFlags) = 0;
    for (int b = 0; b < bones; ++b) {
        float *t = g_bones[i][b] + 12;
        t[0] = x + ((b * 37) % 101 - 50);
        t[1] = y + ((b * 13) % 41 - 20);
        t[2] = z + height * b / (bones - 1);
    }
}

void Camera(float x, float y, float z, float yaw, float fovH) {
    __declspec(align(16)) float pos[4] = {x, y, z, 1}, euler[4] = {0, 0, yaw, 0};
#ifdef BREAK_CINE
    euler[2] += 3.14159f;
#endif
    reinterpret_cast<CamBuildFn>(0x5eda10)(g_camera, nullptr, pos, euler);
    Set<float>(g_camera, kCamFov) = 2 * atanf(tanf(fovH / 2) * 9 / 16);
}

// a drawn frame: cleared effect, the patched call, the finish; `cut` marks a new shot
Byte *Frame(bool cut, int frame) {
    Clear();
    Set<int>(g_cine, kFrame) = frame;
    Set<Byte>(g_cine, kCut) = cut;
    DWORD to = 0x5da141 + G<LONG>(0x5da13d);
    DWORD sp0, sp1;
    __asm mov sp0, esp
    reinterpret_cast<CineFn>(to)(g_cine);
    __asm mov sp1, esp
    if (sp0 != sp1) Expect(false, "the call keeps the stack");
    return End();
}

float FocusOf(Byte *d) {  // the middle of the zero stretch of the drawable's palette
    float far_ = Set<float>(d, 0x18);
    int a = -1, b = -1;
    for (int i = 0; i < 256; ++i) if (!d[0x122a + i]) { if (a < 0) a = i; b = i; }
    return a < 0 ? -1 : (a + b + 1) / 2.0f / 256 * far_;
}

bool Near(float a, float b, float tol) { return fabsf(a - b) <= tol * b; }

void Tests() {
    G<Byte *>(0xe80534) = g_camera;
    G<Byte *>(0xa1407c) = g_device;
    G<Byte *>(0xad75e4) = g_dm;
    Set<int>(g_dm, 0x170) = 17777;  // aspect ratio times 10000, read by 0x5bfdc0
    g_dm[0x181] = g_dm[0x182] = 1;
    Set<Byte *>(g_device, 0xfdd4) = g_manager;
    g_manager[0] = 1;
    Set<Byte *>(g_manager, 0xc) = g_effect[0];
    Set<Byte *>(g_manager, 0x10) = g_effect[1];
    for (Byte *e : g_effect) {
        Set<float>(e, dofx::kRadiusScale) = 1.15f;
        Set<Byte *>(e, 0x1538) = g_renderer;
        Set<Byte *>(e, dofx::kLookup) = g_renderer;
        for (int i = 0; i < 256; ++i) { e[0x1434 + i] = static_cast<Byte>(i); e[0x1334 + i] = 0xff; }
    }
    Set<DWORD *>(g_renderer, 0x70) = g_pool;

    float channels[64][4] = {};     // the camera's channels, for the game's own focus function: flags 12, as in every stream
    channels[10][0] = channels[10][1] = 12;
    Set<int>(g_cine, kActorCount) = 3;
    Set<Byte *>(g_cine, kActors) = g_actors;
    Set<int>(g_cine, kCameraCount) = 1;
    Set<int>(g_cine, 0x6c) = 0;
    Set<void *>(g_cine, 0xd0) = channels;
    Set<Byte>(g_cine, kRuns) = 1;

    // the camera looks along +y from the origin at head height
    Figure(0, 0xffffffff, 113, 0, 400, 0, 600);       // Lara, close
    Figure(1, 10017, 63, 700, 1500, 0, 600);          // another character, further back and to the side
    Figure(2, 10865, 8, 0, 120, 480, 60);             // a prop right in front of the lens
    Camera(0, 0, 500, 0, 0.65f);
    const float *m = reinterpret_cast<float *>(g_camera + kCamTransform);
    printf("     camera: right %.2f %.2f %.2f, down %.2f %.2f %.2f, forward %.2f %.2f %.2f, position %.0f %.0f %.0f, "
           "aspect %.2f\n", m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10], m[12], m[13], m[14],
           reinterpret_cast<float(__cdecl *)()>(0x5bfdc0)());
    Byte *d = Frame(true, 1);
    Expect(d != nullptr, "close-up: the engine queues the blur");
    if (!d) return;
    float close = Set<float>(d, 0x20) * 1.15f;
    printf("     focus %.0f (subject at 400), blur %.2f levels, far %.0f\n", FocusOf(d), close, Set<float>(d, 0x18));
    Expect(Near(FocusOf(d), 400, 0.05f), "close-up: the focus is on Lara, not on the prop or the one behind");
    Expect(Set<float>(d, 0x1c) == 1 && close > 1.15f && close < 1.25f, "close-up: full blur, 1.2 levels");
    Expect(Set<float>(g_effect[1], dofx::kAmount) == 0, "the second effect is off");
    Expect(d[0x122a + 255] == 255, "the far background is fully blurred");
    // the palette spans 8 focus distances: entry 32 k = k distances
    int twice = d[0x122a + 64], three = d[0x122a + 96], five = d[0x122a + 160];
    printf("     opacity at 2, 3 and 5 focus distances: %d %d %d of 255\n", twice, three, five);
    Expect(twice > 40 && twice < three - 30 && three < five - 15 && five < 255, "the blur grows with the distance");

    // within the shot Lara walks away: the focus follows without a jump
    float first = FocusOf(d);
    Figure(0, 0xffffffff, 113, 0, 520, 0, 600);
    Sleep(30);
    d = Frame(false, 2);
    float step = d ? FocusOf(d) : 0;
    for (int i = 0; i < 80; ++i) { Sleep(20); d = Frame(false, 3 + i); }
    float end = d ? FocusOf(d) : 0;
    printf("     focus pull: %.0f -> %.0f after one frame -> %.0f\n", first, step, end);
    Expect(step > first && step < 470 && Near(end, 520, 0.05f), "the focus is pulled, not switched, within a shot");

    // a cut to the other character
    Camera(700, 1100, 500, 0, 0.65f);
    d = Frame(true, 100);
    Expect(d && Near(FocusOf(d), 400, 0.06f), "a cut moves the focus at once");
    // the same with the mark lost: the jump of the camera counts
    Camera(0, 0, 500, 0, 0.65f);
    d = Frame(false, 101);
    Expect(d && Near(FocusOf(d), 520, 0.06f), "a cut without its mark is seen by the camera's jump");

    // the wider the shot, the less of it: no step from full to nothing
    Camera(0, -1500, 500, 0, 0.8f);
    d = Frame(true, 198);
    float medium = d ? Set<float>(d, 0x1c) : 0, blur = d ? Set<float>(d, 0x20) * 1.15f : 0;
    Camera(0, -6000, 500, 0, 1.0f);
    d = Frame(true, 199);
    float wide = d ? Set<float>(d, 0x1c) : 0;
    printf("     medium shot: %.2f levels, laid on with %.2f; wide shot: %.2f\n", blur, medium, wide);
    Expect(medium > 0.5f && medium < 1 && blur > 0.5f && blur < 1 && wide > 0 && wide < 0.3f, "wider shots fade it out");
    Camera(0, -22000, 500, 0, 1.0f);
    Expect(!Frame(true, 200), "very wide shot: nothing is written");
    // the character walks out of a running shot: the focus stays until the next cut
    Camera(0, 0, 500, 0, 0.65f);
    d = Frame(true, 210);
    float kept = d ? Set<float>(d, 0x20) : 0;
    Figure(0, 0xffffffff, 113, 9000, 520, 0, 600);
    Figure(1, 10017, 63, 9000, 1500, 0, 600);
    d = Frame(false, 211);
    Expect(d && kept > 0 && Near(Set<float>(d, 0x20), kept, 0.01f) && Near(FocusOf(d), 520, 0.06f),
           "nobody left in a running shot: the focus stays");
    Figure(0, 0xffffffff, 113, 0, 520, 0, 600);
    Figure(1, 10017, 63, 700, 1500, 0, 600);
    // nobody in the shot
    Camera(0, 5000, 500, 0, 0.65f);
    Expect(!Frame(true, 300), "nobody in the shot: nothing is written");
    // hidden actor
    Camera(0, 0, 500, 0, 0.65f);
    Set<unsigned>(g_inst[0], kInstanceFlags) = kInstanceHidden;
    d = Frame(true, 400);
    Expect(!d || !Near(FocusOf(d), 520, 0.1f), "a hidden actor takes no focus");
    Set<unsigned>(g_inst[0], kInstanceFlags) = 0;
    // the cutscene is over / in-game talk without a camera / the game's switch is off
    Set<Byte>(g_cine, kRuns) = 0;
    Expect(!Frame(true, 500), "not playing: nothing is written");
    Set<Byte>(g_cine, kRuns) = 1;
    g_dm[0x182] = 0;
    Expect(!Frame(true, 501), "EnableDepthOfField=0: nothing is written");
    g_dm[0x182] = 1;
    Expect(Frame(true, 502) != nullptr, "and it comes back");
}

int Child(const char *path, const char *asi) {
    FILE *f = fopen(path, "rb");
    if (!f) return 2;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    Byte *raw = static_cast<Byte *>(malloc(n));
    if (!raw || fread(raw, 1, n, f) != static_cast<size_t>(n)) return 2;
    fclose(f);
    IMAGE_NT_HEADERS32 *nt = reinterpret_cast<IMAGE_NT_HEADERS32 *>(raw + reinterpret_cast<IMAGE_DOS_HEADER *>(raw)->e_lfanew);
    Byte *img = reinterpret_cast<Byte *>(nt->OptionalHeader.ImageBase);
    IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < 3; ++i) {
        Byte *at = static_cast<Byte *>(VirtualAlloc(img + s[i].VirtualAddress, s[i].Misc.VirtualSize, MEM_COMMIT, PAGE_EXECUTE_READWRITE));
        if (!at) return 2;
        memcpy(at, raw + s[i].PointerToRawData, min(s[i].SizeOfRawData, s[i].Misc.VirtualSize));
    }
    Byte *add = reinterpret_cast<Byte *>(0x5027c0);
    add[0] = 0xe9;
    *reinterpret_cast<DWORD *>(add + 1) = reinterpret_cast<DWORD>(&Add) - (0x5027c0 + 5);
    LONG before = G<LONG>(0x5da13d);
    HMODULE h = LoadLibraryA(asi);
    Expect(h != nullptr, "the plugin loads");
    Expect(G<LONG>(0x5da13d) != before, "the call at 0x5da13c is redirected (Cinematic=1 in the ini)");
    if (g_fails) return 1;
    Tests();
    printf("%s\n", g_fails ? "FAIL" : "PASS");
    fflush(stdout);
    return g_fails ? 1 : 0;
}

}  // namespace

// a suspended copy of this exe gets the game's image range reserved before Windows maps anything there
int main(int argc, char **argv) {
    setvbuf(stdout, nullptr, _IONBF, 0);
    if (argc > 3) return Child(argv[1], argv[2]);
    if (argc < 3) return 2;
    char self[MAX_PATH], cmd[3 * MAX_PATH + 16];
    GetModuleFileNameA(nullptr, self, MAX_PATH);
    sprintf(cmd, "\"%s\" \"%s\" \"%s\" child", self, argv[1], argv[2]);
    STARTUPINFOA si = {sizeof(si)};
    PROCESS_INFORMATION pi;
    if (!CreateProcessA(nullptr, cmd, nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 3;
    if (!VirtualAllocEx(pi.hProcess, reinterpret_cast<void *>(0x400000), 0xe45000, MEM_RESERVE, PAGE_EXECUTE_READWRITE)) {
        printf("reserve failed %lu\n", GetLastError());
        TerminateProcess(pi.hProcess, 4);
        return 4;
    }
    ResumeThread(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 5;
    GetExitCodeProcess(pi.hProcess, &code);
    return static_cast<int>(code);
}
