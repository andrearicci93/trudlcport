// Runs the exe's own code in process: UpdateLight 0x5c94a0 up to the end of the patched site, with the real scene-light
// interface and the real PCRenderLight / PCLightResource methods, then the scene's shadow flag (0x559030) and the
// "does this instance cast for this light" test (0x55e7a0). Stock bytes and both patches; the exe file is only read.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/flash_parity_site.h"

namespace {

typedef unsigned char Byte;
int g_fails = 0, g_changed = 0;

template <class T> T &Field(void *p, int off) { return *reinterpret_cast<T *>(static_cast<Byte *>(p) + off); }

void Expect(bool ok, const char *patch, const char *what) {
    printf("%s  %-14s %s\n", ok ? "ok  " : "FAIL", patch, what);
    if (!ok) ++g_fails;
}

__declspec(align(16)) Byte g_inst[0x100], g_owner[0x100], g_unit[0x100], g_level[0x300], g_light[0x400], g_render[0x200],
    g_resource[0x1900], g_scene[0x400], g_mesh[0x200], g_record[16];
DWORD g_kind[4];
void *g_recordVt[16];

void *__fastcall Kind(void *) { return g_kind; }
void __fastcall Changed(void *, void *, int) { ++g_changed; }  // stands for 0x572db0 (tells the scene)

void Jump(DWORD at, const void *to) {
    Byte *p = reinterpret_cast<Byte *>(at);
    p[0] = 0xe9;
    *reinterpret_cast<DWORD *>(p + 1) = reinterpret_cast<DWORD>(to) - (at + 5);
}

void Setup(int spotShadows, int flashShadows) {
    Byte *all[] = {g_inst, g_owner, g_unit, g_level, g_light, g_render, g_resource, g_scene, g_record};
    size_t sizes[] = {sizeof(g_inst), sizeof(g_owner), sizeof(g_unit), sizeof(g_level), sizeof(g_light), sizeof(g_render),
                      sizeof(g_resource), sizeof(g_scene), sizeof(g_record)};
    for (int i = 0; i < 9; ++i) memset(all[i], 0, sizes[i]);
    g_kind[0] = 1;  // spot
    g_recordVt[7] = reinterpret_cast<void *>(&Kind);
    Field<void *>(g_record, 0) = g_recordVt;
    Field<void *>(g_inst, 0x10) = g_owner;
    Field<void *>(g_inst, 0x38) = g_light + 0x140;
    Field<void *>(g_inst, 0x3c) = g_record;
    Field<DWORD>(g_owner, 0xe0) = 77;
    *reinterpret_cast<void **>(0xed00b0) = g_owner;  // the personal light object
    Byte *slot = reinterpret_cast<Byte *>(0xdbab40);
    Field<DWORD>(slot, 0) = 77;
    slot[4] = 2;  // loaded
    Field<void *>(slot, 8) = g_unit;
    Field<void *>(g_unit, 0x70) = g_level;
    g_level[0x1f8] = static_cast<Byte>(spotShadows);
    g_level[0x1f9] = static_cast<Byte>(flashShadows);
    // the light as the creation leaves it: casts, has its texture, Lara's group taken out of the shadow mask
    Field<void *>(g_light, 4) = g_scene;
    Field<DWORD>(g_light, 0x140) = 0x84ddec;
    Field<void *>(g_light, 0x14c) = g_render;
    g_light[0x150] = g_light[0x151] = 1;
    Field<DWORD>(g_light, 0x154) = 0xffffffff;
    Field<DWORD>(g_light, 0x158) = 0xffffffff & ~8u;
    Field<DWORD>(g_scene, 0x280) = 5;  // frame
    Field<DWORD>(g_scene, 0x1b0) = 0xffffffff;
    Field<DWORD>(g_render, 0) = 0x849594;
    Field<void *>(g_render, 0x1c) = g_resource;
    g_render[0xc5] = 4;
    Field<DWORD>(g_resource, 0) = 0x8494ec;
    g_resource[0x1878] = 1;  // shadow byte of record 3407
    Field<DWORD>(g_resource, 0x418) = 0x1234;
    g_changed = 0;
}

void Update() {
    __asm {
        push esi
        push edi
        push ebx
        lea esi, g_inst
        mov eax, 5c94a0h
        call eax
        pop ebx
        pop edi
        pop esi
    }
}

bool Casts(DWORD group) {
    void *light = g_light;
    memset(g_mesh, 0, sizeof(g_mesh));
    g_mesh[0xe0] = 1;  // the instance is a caster
    Field<DWORD>(g_mesh, 0xe4) = group;
    g_mesh[0x104] = 1;
    Field<DWORD>(g_light, 0x1f8) = 0;
    reinterpret_cast<void(__thiscall *)(void *)>(0x559030)(light);
    Field<DWORD>(g_mesh, 0x100) = 9;
    return (reinterpret_cast<int(__thiscall *)(void *, int, int, int, void *)>(0x55e7a0)(g_mesh, 9, 1, 2, light) & 0xff) != 0;
}

void Run(const char *name, const Byte *patch, bool fixed, bool texture) {
    if (patch) memcpy(reinterpret_cast<void *>(flash_parity::kSite), patch, flash_parity::kSize);  // else: the plugin did it
    FlushInstructionCache(GetCurrentProcess(), nullptr, 0);

    Setup(1, 1);
    Update();
    Expect((g_light[0x150] != 0) == fixed && ((g_render[0xc5] & 4) != 0) == fixed, name,
           fixed ? "level (1,1): the light keeps casting" : "level (1,1): the game switches the shadow off");
    Expect(g_changed == (fixed ? 0 : 1), name, "level (1,1): the scene is told only of a change");
    Expect((Field<DWORD>(g_resource, 0x418) != 0) == texture, name, texture ? "beam texture kept" : "beam texture removed");
    Expect(Casts(1) == fixed, name, fixed ? "an object of group 1 casts" : "an object of group 1 does not cast");
    Expect(!Casts(8), name, "group 8 (Lara, her gear) does not cast");
    Update();
    Expect((g_light[0x150] != 0) == fixed, name, "second frame: the same");

    Setup(1, 0);
    Update();
    Expect(!g_light[0x150] && !(g_render[0xc5] & 4) && !Casts(1), name, "level (1,0): no flashlight shadow");
    g_level[0x1f9] = 1;
    Update();
    Expect((g_light[0x150] != 0) == fixed, name, "level (1,0) -> (1,1): the shadow comes back only with the patch");

    Setup(0, 1);
    Update();
    Expect(g_light[0x150] && Field<DWORD>(g_resource, 0x418) == 0x1234, name, "level (0,x): returns before the site");

    Setup(1, 0);
    *reinterpret_cast<void **>(0xed00b0) = g_unit;
    Update();
    Expect(g_light[0x150] && Field<DWORD>(g_resource, 0x418) == 0x1234, name, "any other spot light: untouched");
}

// ---- the per-draw light list: SetLights 0x5076a0, then the selector 0x504cc0 with four casting lights ----
__declspec(align(16)) Byte g_device[0x11600], g_other[3][0x200], g_instance[4][0x100], g_config[0x200];
const DWORD *g_lists[2][64];
DWORD g_key[8];

DWORD __fastcall Combination(void *, void *, const DWORD *key, DWORD) {  // stands for 0x504700 (the finished selection)
    memcpy(g_key, key, sizeof(g_key));
    return 1;
}

bool Lit(int casting, bool flashCasts) {  // is the flashlight, last of the list, among the lights the draw gets?
    Setup(1, 1);
    Update();
    if (!flashCasts) g_render[0xc5] &= ~4;
    Byte *scene = g_device + 0xfdfc;
    memset(g_device, 0, sizeof(g_device));
    Field<void *>(scene, 0x123c) = g_lists[0];
    Field<void *>(scene, 0x1248) = g_lists[1];
    Field<DWORD>(scene, 0x1238) = Field<DWORD>(scene, 0x1244) = 64;
    *reinterpret_cast<void **>(0xad75e4) = g_config;
    const void *all[4];
    for (int i = 0; i <= casting; ++i) {
        Byte *light = i < casting ? g_other[i] : g_render;
        if (i < casting) {
            memcpy(light, g_render, sizeof(g_render));
            light[0xc5] |= 4;
        }
        memset(g_instance[i], 0, sizeof(g_instance[i]));
        Field<void *>(light, 0x14) = g_device;
        Field<void *>(light, 0x18) = g_instance[i];
        light[0xc4] = 0;
        all[i] = light;
    }
    memset(g_key, 0, sizeof(g_key));
    reinterpret_cast<void(__thiscall *)(void *, DWORD, const void **, DWORD, const void **, DWORD, DWORD, DWORD)>(0x5076a0)(
        g_device, 0, all, casting + 1, nullptr, 0, 0, 0);
    reinterpret_cast<DWORD(__thiscall *)(void *)>(0x504cc0)(scene);
    int found = 0, lights = g_key[0] >> 16 & 0xff;  // key: flags with the count in byte 2, then the light instances
    for (int i = 1; i <= lights && i < 8; ++i) found += g_key[i] == reinterpret_cast<DWORD>(g_instance[casting]);
    if (lights != (flashCasts ? 3 : 4)) ++g_fails, printf("FAIL  %d lights in the draw\n", lights);
    return found == 1;
}

void Crowd(const char *name, bool fixed) {
    if (!fixed) memcpy(reinterpret_cast<void *>(flash_parity::kSite), flash_parity::kShadow, flash_parity::kSize);
    Expect(Lit(2, true), name, "two other shadow lights: the flashlight is in the draw");
    Expect(Lit(3, true) == fixed, name, fixed ? "three other shadow lights: the flashlight is in the draw"
                                              : "three other shadow lights: the flashlight is left out of the draw");
    Expect(Lit(3, false), name, "three other shadow lights, flashlight without shadow: in the draw");
}

// ---- the mode picker 0x6b17c0 ----
int g_mode;
void __cdecl Mode(void *, int mode) { g_mode = mode; }  // stands for the setter 0x6b1620

int Pick(int dark) {
    static DWORD state[0x40];
    static void *object[0x100], *a[0x100], **b = a;
    object[0x2d0 / 4] = &b;
    a[0x2ec / 4] = state;
    state[0x54 / 4] = 0x4000;  // on
    *reinterpret_cast<Byte *>(0xed00aa) = static_cast<Byte>(dark);
    g_mode = -1;
    reinterpret_cast<void(__cdecl *)(void *)>(0x6b17c0)(object);
    return g_mode;
}

void Zones() {
    char all[8] = "";
    GetEnvironmentVariableA("PARITY_ALLZONES", all, sizeof(all));
    Jump(0x6b1620, reinterpret_cast<void *>(&Mode));
    Expect(Pick(1) == 2, "plugin", "dark zone: the spot");
    Expect(Pick(0) == (all[0] == '1' ? 2 : 1), "plugin", all[0] == '1' ? "bright zone, AllZones=1: the spot"
                                                                         : "bright zone: the point light");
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
        void *at = VirtualAlloc(img + s[i].VirtualAddress, s[i].Misc.VirtualSize, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
        if (!at) return 2;
        memcpy(at, raw + s[i].PointerToRawData, min(s[i].SizeOfRawData, s[i].Misc.VirtualSize));
    }
    if (memcmp(reinterpret_cast<void *>(flash_parity::kSite), flash_parity::kStock, flash_parity::kSize)) {
        printf("FAIL  0x5c9504 does not hold the expected bytes\n");
        return 1;
    }
    Jump(0x5c952c, reinterpret_cast<void *>(0x5c9814));  // stop after the site: straight to the function's own exit
    Jump(0x572db0, reinterpret_cast<void *>(&Changed));
    Jump(0x504700, reinterpret_cast<void *>(&Combination));
    Byte shadow[flash_parity::kSize], both[flash_parity::kSize];
    memcpy(shadow, flash_parity::kShadow, sizeof(shadow));
    memcpy(both, flash_parity::kShadowTexture, sizeof(both));
#ifdef BREAK_PARITY
    shadow[3] = both[3] = 0xf8;  // harness sanity: the wrong level byte
#endif
    Run("stock", flash_parity::kStock, false, false);
    Run("shadow", shadow, true, false);
    Run("shadow+texture", both, true, true);
    Crowd("stock", false);
    char asi[MAX_PATH];
    if (GetEnvironmentVariableA("PARITY_ASI", asi, MAX_PATH)) {  // optional: the built plugin, its ini with Enabled=1
        memcpy(reinterpret_cast<void *>(flash_parity::kSite), flash_parity::kStock, flash_parity::kSize);
        Expect(LoadLibraryA(asi) != nullptr && memcmp(reinterpret_cast<void *>(flash_parity::kSite), flash_parity::kStock,
               flash_parity::kSize), "plugin", "loads and patches the site");
        Run("plugin", nullptr, true, false);
        Crowd("plugin", true);
        Zones();
    }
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
