// Offline harness for TruCinematics.asi: maps a tru.exe image into a suspended child (no exe code runs), then loads
// the ASI and checks that the fifteen guarded jmp detours install when Enabled=1, that nothing is written when
// Enabled=0, and that a changed guard byte (hook site or guarded data site) makes the plugin refuse everything.
// Build: see hook_check.cmd. Usage: hook_check.exe <tru.exe> <path\to\TruCinematics.asi>
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <string.h>

typedef struct Site {
    DWORD va;
    BYTE orig[12];
    int len;
} Site;

static const Site kSites[] = {
    {0x0079d8f4, {0xe8, 0xa7, 0xb1, 0xfd, 0xff}, 5},
    {0x0057ad10, {0x51, 0x53, 0x55, 0x8d, 0x41, 0x10}, 6},
    {0x0057af00, {0x53, 0x55, 0x56, 0x8b, 0xd9}, 5},
    {0x0057b380, {0x55, 0x56, 0x8b, 0x74, 0x24, 0x0c}, 6},
    {0x005dae69, {0x0f, 0xb6, 0x0d, 0xda, 0xe8, 0xfa, 0x00}, 7},
    {0x0047afd0, {0xd9, 0x44, 0x24, 0x04, 0x51}, 5},
    {0x005b2460, {0x33, 0xc9, 0xb8, 0x40, 0x50, 0xda, 0x00}, 7},
    {0x005df811, {0x53, 0x8b, 0x5c, 0x24, 0x08}, 5},
    {0x0058ac60, {0xa1, 0xac, 0x9c, 0xcd, 0x00}, 5},
    {0x0058ad60, {0xa1, 0xac, 0x9c, 0xcd, 0x00}, 5},
    {0x005e000e, {0xe8, 0xad, 0xa1, 0xff, 0xff}, 5},
    {0x0075aa50, {0x55, 0x8b, 0xec, 0x83, 0xe4, 0xf0}, 6},
    {0x006f4f70, {0x51, 0xf7, 0x05, 0x74, 0xda, 0xfa, 0x00, 0x00, 0x00, 0x02, 0x00}, 11},
    {0x006f55a0, {0xa1, 0x58, 0xdb, 0xfa, 0x00}, 5},
    {0x005b8fc0, {0x83, 0xec, 0x08, 0x55, 0x8b, 0x6c, 0x24, 0x10}, 8},
};
#define NSITES (int)(sizeof(kSites) / sizeof(kSites[0]))

static const BYTE kMovieOrig[4] = {0x8b, 0x4c, 0x24, 0x04};
static const BYTE kSceneOrig[30] = {
    0x4c, 0x33, 0x5f, 0x6d, 0x61, 0x69, 0x6e, 0x5f, 0x62, 0x65, 0x64, 0x72, 0x6f, 0x6f, 0x6d, 0x00,
    0x6d, 0x65, 0x64, 0x73, 0x65, 0x61, 0x5f, 0x6c, 0x6f, 0x6f, 0x70, 0x00, 0x00, 0x00
};

static int MapInto(HANDLE proc, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    BYTE *raw = (BYTE *)malloc((size_t)n);
    if (!raw) { fclose(f); return 0; }
    if (fread(raw, 1, (size_t)n, f) != (size_t)n) { fclose(f); free(raw); return 0; }
    fclose(f);
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)raw;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { free(raw); return 0; }
    IMAGE_NT_HEADERS32 *nt = (IMAGE_NT_HEADERS32 *)(raw + dos->e_lfanew);
    void *base = VirtualAllocEx(proc, (void *)(ULONG_PTR)nt->OptionalHeader.ImageBase, nt->OptionalHeader.SizeOfImage,
                                MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (!base) { free(raw); return 0; }
    IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        DWORD len = s[i].SizeOfRawData < s[i].Misc.VirtualSize ? s[i].SizeOfRawData : s[i].Misc.VirtualSize;
        SIZE_T w = 0;
        WriteProcessMemory(proc, (BYTE *)base + s[i].VirtualAddress, raw + s[i].PointerToRawData, len, &w);
    }
    free(raw);
    return 1;
}

static int Child(int argc, char **argv) {
    if (argc < 4) return 2;
    const char *asi = argv[2];
    const char *mode = argv[3];
    if (!strcmp(mode, "tamper")) {
        // a late hook guard byte differs: the plugin must refuse and write nothing
        *(volatile BYTE *)kSites[NSITES - 1].va ^= 0xff;
    } else if (!strcmp(mode, "tamper_scene")) {
        // a guarded data site differs: the plugin must refuse and write nothing
        *(volatile BYTE *)0x8552a0 ^= 0xff;
    }
    HMODULE h = LoadLibraryA(asi);
    if (!h) {
        printf("FAIL LoadLibraryA(%s) error %lu\n", asi, GetLastError());
        return 1;
    }
    MODULEINFO mi;
    memset(&mi, 0, sizeof(mi));
    GetModuleInformation(GetCurrentProcess(), h, &mi, sizeof(mi));
    DWORD hlo = (DWORD)(ULONG_PTR)h, hhi = hlo + mi.SizeOfImage;
    int enabled = !strcmp(mode, "enabled");
    int ok = 1;
    printf("mode %s, asi %p..%p\n", mode, (void *)(ULONG_PTR)hlo, (void *)(ULONG_PTR)hhi);
    for (int i = 0; i < NSITES; ++i) {
        const BYTE *p = (const BYTE *)kSites[i].va;
        DWORD target = 0;
        int isJmp = p[0] == 0xe9;
        if (isJmp) {
            LONG rel = *(const LONG *)(p + 1);
            target = kSites[i].va + 5 + (DWORD)rel;
        }
        if (enabled) {
            int good = isJmp && target >= hlo && target < hhi;
            printf("  %s 0x%08lx: jmp=%d target=0x%08lx %s\n", good ? "PASS" : "FAIL", (unsigned long)kSites[i].va,
                   isJmp, (unsigned long)target, good ? "inside ASI" : "NOT inside ASI");
            if (!good) ok = 0;
        } else {
            BYTE expect[12];
            memcpy(expect, kSites[i].orig, (size_t)kSites[i].len);
            if (!strcmp(mode, "tamper") && i == NSITES - 1) expect[0] ^= 0xff;
            int good = memcmp(p, expect, (size_t)kSites[i].len) == 0;
            printf("  %s 0x%08lx: %s (%s)\n", good ? "PASS" : "FAIL", (unsigned long)kSites[i].va,
                   good ? "unchanged" : "CHANGED", mode);
            if (!good) ok = 0;
        }
    }
    BYTE guardMovie[4];
    BYTE guardScene[30];
    memcpy(guardMovie, kMovieOrig, sizeof(guardMovie));
    memcpy(guardScene, kSceneOrig, sizeof(guardScene));
    if (!strcmp(mode, "tamper_scene")) guardScene[8] ^= 0xff;
    int movieOk = memcmp((const void *)0x4a12b0, guardMovie, sizeof(guardMovie)) == 0;
    int sceneOk = memcmp((const void *)0x855298, guardScene, sizeof(guardScene)) == 0;
    printf("  %s 0x004a12b0: %s (%s)\n", movieOk ? "PASS" : "FAIL", movieOk ? "unchanged" : "CHANGED", mode);
    printf("  %s 0x00855298: %s (%s)\n", sceneOk ? "PASS" : "FAIL", sceneOk ? "unchanged" : "CHANGED", mode);
    if (!movieOk || !sceneOk) ok = 0;
    if (!FreeLibrary(h)) printf("note: FreeLibrary failed (hooks still installed)\n");
    return ok ? 0 : 1;
}

static void WriteIni(const char *asi, int enabled) {
    char path[MAX_PATH];
    strcpy(path, asi);
    char *dot = strrchr(path, '.');
    if (dot) *dot = 0;
    strcat(path, ".ini");
    FILE *f = fopen(path, "w");
    if (!f) return;
    fprintf(f, "[Cinematics]\nEnabled=%d\n", enabled);
    fclose(f);
}

int main(int argc, char **argv) {
    if (argc >= 2 && !strcmp(argv[argc - 1], "child")) return Child(argc, argv);
    if (argc < 3) {
        printf("usage: hook_check.exe <tru.exe> <TruCinematics.asi>\n");
        return 2;
    }
    const char *exe = argv[1], *asi = argv[2];
    char self[MAX_PATH];
    GetModuleFileNameA(NULL, self, MAX_PATH);
    const char *modes[4] = {"enabled", "disabled", "tamper", "tamper_scene"};
    int rc = 0;
    for (int m = 0; m < 4; ++m) {
        WriteIni(asi, strcmp(modes[m], "disabled") != 0);
        char cmd[4096];
        snprintf(cmd, sizeof(cmd), "\"%s\" \"%s\" \"%s\" %s child", self, exe, asi, modes[m]);
        STARTUPINFOA si;
        PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof(si));
        si.cb = sizeof(si);
        if (!CreateProcessA(NULL, cmd, NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
            printf("FAIL CreateProcess\n");
            return 1;
        }
        if (!MapInto(pi.hProcess, exe)) {
            printf("FAIL MapInto\n");
            TerminateProcess(pi.hProcess, 1);
            return 1;
        }
        ResumeThread(pi.hThread);
        WaitForSingleObject(pi.hProcess, INFINITE);
        DWORD code = 1;
        GetExitCodeProcess(pi.hProcess, &code);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        printf("child %s exit %lu\n", modes[m], (unsigned long)code);
        if (code != 0) rc = 1;
    }
    printf("RESULT %s\n", rc == 0 ? "PASS" : "FAIL");
    return rc;
}
