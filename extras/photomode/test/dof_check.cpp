// Offline check of the photo mode's depth of field (src/TruPhotoMode_dof.h).
//   maths:  the palette read as the game's pixel shader reads it (saturate(depth / far), linear filter, clamp) gives the
//           blur asked for: none at the focus, full beyond the ramp in front and behind, nowhere far from the curve.
//   engine: the exe's own code runs on the effect: cleared (0x517230), filled in by the module, finished and turned
//           into its drawable (0x517570 .. 0x5172b0). The drawable must hold exactly the module's values, with and
//           without colour curves of the scene (then scene and blurred copy must have the same curves), and Off must
//           leave the colour curves alone.
// Usage: dof_check.exe <tru.exe>   (exit 0 = PASS). A variant built with /DBREAK_DOF must FAIL (dof_check.cmd).
#include <windows.h>
#include <stdio.h>
#include "../src/TruPhotoMode_dof.h"

using namespace pmdof;

namespace {

int g_fails;

void Expect(bool ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++g_fails;
}

// texld of a 256 x 1 texture: linear filter, clamped
float Sample(const Byte *palette, float u) {
    float x = u * 256 - 0.5f;
    int i = static_cast<int>(floorf(x));
    float t = x - i;
    int a = i < 0 ? 0 : (i > 255 ? 255 : i), b = i + 1 < 0 ? 0 : (i + 1 > 255 ? 255 : i + 1);
    return (palette[a] * (1 - t) + palette[b] * t) / 255;
}

float Shader(const Byte *palette, float z, float near_, float far_) {
    float scale = 1 / (far_ - near_), u = z * scale - near_ * scale;  // c79, as the draw makes it (0x517a0a)
    return Sample(palette, u < 0 ? 0 : (u > 1 ? 1 : u));
}

void Maths() {
    const float focus[] = {20, 75, 300, 1200, 20000}, range[] = {0.02f, 0.2f, 1, 3};
    float worst = 0, atFocus = 0, behind = 1, front = 1;
    for (float f : focus) for (float r : range) {
        Byte palette[256];
        MakePalette(f, r, palette);
        float far_ = PaletteFar(f, r);
        for (int i = 0; i <= 5000; ++i) {
            float z = far_ * 1.5f * i / 5000;
            float d = fabsf(Shader(palette, z, 0, far_) - BlurAt(z, f, r));
            if (d > worst) worst = d;
        }
        float a = Shader(palette, f, 0, far_), b = Shader(palette, f * (1.01f + r + kRamp), 0, far_);
        if (a > atFocus) atFocus = a;
        if (b < behind) behind = b;
        if (r + kRamp < 1) {
            float c = Shader(palette, f * (0.99f - r - kRamp), 0, far_);
            if (c < front) front = c;
        }
    }
    printf("     worst distance from the curve %.4f, at the focus %.4f, behind the ramp %.4f, in front of it %.4f\n",
           worst, atFocus, behind, front);
    Expect(worst < 0.02f, "maths: the shader sees the asked blur at every depth (within 0.02)");
    Expect(atFocus == 0 && behind > 0.995f && front > 0.995f, "maths: sharp at the focus, full beyond the ramps");
}

typedef void(__fastcall *ResetFn)(Byte *effect);
typedef void(__fastcall *EndFn)(Byte *effect, void *unused, void *list, void *scene);

Byte g_effect[kEffectSize], g_arena[0x8000];
Byte g_renderer[0x100];
DWORD g_pool[4];
void *g_added;

// stands in for 0x5027c0, the list the finish puts its drawable on: thiscall, one argument
void __fastcall Add(void *, void *, void *drawable) { g_added = drawable; }

void Clear() { reinterpret_cast<ResetFn>(0x517230)(g_effect); }

Byte *End() {
    g_pool[0] = reinterpret_cast<DWORD>(g_arena);  // base, used, size, grows
    g_pool[1] = 0;
    g_pool[2] = sizeof(g_arena);
    g_pool[3] = 0;
    g_added = nullptr;
    int list = 0, scene = 0;
    reinterpret_cast<EndFn>(0x517570)(g_effect, nullptr, &list, &scene);
    return static_cast<Byte *>(g_added);
}

bool Identity(const Byte *curves) {
    for (int t = 0; t < 9; ++t)
        for (int i = 0; i < 256; ++i)
            if (curves[t * 256 + i] != (t % 4 ? 0 : i)) return false;  // tables 0, 4 and 8: the diagonal
    return true;
}

void Engine() {
    Field<float>(g_effect, kRadiusScale) = 0.75f;
    Field<Byte *>(g_effect, 0x1538) = g_renderer;
    *reinterpret_cast<DWORD **>(g_renderer + 0x70) = g_pool;
    for (int i = 0; i < 256; ++i) {  // the constructor's identity tables (0x5174a8)
        g_effect[0x1434 + i] = static_cast<Byte>(i);
        g_effect[0x1334 + i] = 0xff;
    }
    Clear();
    Expect(!End(), "engine: a cleared effect queues nothing");

    // no settings of the scene at all: the module alone switches it on
    Clear();
    Focus(g_effect, 300, 0.2f, 2.4f);
#ifdef BREAK_DOF
    Field<Byte>(g_effect, kActive) = 0;  // harness sanity: the engine then queues nothing
#endif
    Byte *d = End();
    Expect(d != nullptr, "engine: the drawable is queued");
    if (!d) return;
    Byte palette[256];
    MakePalette(300, 0.2f, palette);
    Expect(Field<float>(d, 0x14) == 0 && Field<float>(d, 0x18) == PaletteFar(300, 0.2f), "engine: near and far kept");
    Expect(Field<float>(d, 0x1c) == 1 && fabsf(Field<float>(d, 0x20) * 0.75f - 2.4f) < 1e-4f,
           "engine: amount 1, radius times the effect's scale = the blur asked for");
    Expect((Field<unsigned>(d, 0x24) & 0xffffff) == 0xffffff && d[0x28] == 0 && d[0x29] == 1,
           "engine: white tint, no colour curves, palette on");
    Expect(!memcmp(d + 0x122a, palette, 256), "engine: palette kept byte for byte");
    Expect(Identity(d + 0x2a), "engine: the blurred copy keeps its colours");

    // colour curves of the scene at weight 0.4, with the scene's own blur settings: the curves of both must agree
    for (int part = 0; part < 2; ++part) {
        float weight = part ? 1.0f : 0.4f;
        Clear();
        for (int i = 0; i < 0x900; ++i) {
            g_effect[kGrade + i] = static_cast<Byte>((i * 7 + i / 256) % 90 * weight);
            g_effect[kBlurCurves + i] = static_cast<Byte>(i % 50);
        }
        Field<Byte>(g_effect, kGradeOn) = 1;
        Field<Byte>(g_effect, kActive) = 1;
        Field<float>(g_effect, kGradeWeight) = weight;
        Field<float>(g_effect, kBlurWeight) = weight;
        Field<float>(g_effect, kAmount) = 0.359f;
        Focus(g_effect, 300, 0.2f, 2.4f);
        d = End();
        Expect(d && d[0x28] == 1 && !memcmp(d + 0x2a, d + 0x92a, 0x900),
               part ? "engine: full colour curves: scene and blurred copy the same" :
                      "engine: colour curves at weight 0.4: scene and blurred copy the same");
    }

    // off: no blur, the colour curves stay
    Byte grade[0x900];
    memcpy(grade, d + 0x92a, sizeof(grade));
    Clear();
    for (int i = 0; i < 0x900; ++i) g_effect[kGrade + i] = static_cast<Byte>((i * 7 + i / 256) % 90);
    Field<Byte>(g_effect, kGradeOn) = 1;
    Field<Byte>(g_effect, kActive) = 1;
    Field<float>(g_effect, kGradeWeight) = 1;
    Field<float>(g_effect, kPaletteWeight) = 1;  // below 1 the engine asks its renderer for near and far
    Field<float>(g_effect, kAmount) = 0.359f;
    Off(g_effect);
    d = End();
    Expect(d && Field<float>(d, 0x1c) == 0 && d[0x28] == 1 && !memcmp(d + 0x92a, grade, 0x900),
           "engine: off = amount 0, colour curves untouched");
}

int Child(const char *path) {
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
    Maths();
    Engine();
    printf("%s\n", g_fails ? "FAIL" : "PASS");
    fflush(stdout);
    return g_fails ? 1 : 0;
}

}  // namespace

// a suspended copy of this exe gets the game's image range reserved before Windows maps anything there
int main(int argc, char **argv) {
    setvbuf(stdout, nullptr, _IONBF, 0);
    if (argc > 2) return Child(argv[1]);
    if (argc < 2) return 2;
    char self[MAX_PATH], cmd[2 * MAX_PATH + 16];
    GetModuleFileNameA(nullptr, self, MAX_PATH);
    sprintf(cmd, "\"%s\" \"%s\" child", self, argv[1]);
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
