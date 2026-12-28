// Offline harness for TruCinematics.asi: maps a tru.exe image into a suspended child (no exe code runs), then loads
// the ASI and checks that the four guarded jmp detours are installed when Enabled=1 and that nothing is written when
// Enabled=0 or when one guard byte differs (negative control).
// Build: see hook_check.cmd. Usage: hook_check.exe <tru.exe> <path\to\TruCinematics.asi>
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <string.h>

typedef struct Site {
    DWORD va;
    BYTE orig[8];
    int len;
} Site;

static const Site kSites[] = {
    {0x0079da04, {0xe8, 0x67, 0xb1, 0xfd, 0xff}, 5},
    {0x0057ad10, {0x51, 0x53, 0x55, 0x8d, 0x41, 0x10}, 6},
    {0x0057af00, {0x53, 0x55, 0x56, 0x8b, 0xd9}, 5},
    {0x0057b380, {0x55, 0x56, 0x8b, 0x74, 0x24, 0x0c}, 6},
};
#define NSITES (int)(sizeof(kSites) / sizeof(kSites[0]))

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
        // one guard byte differs: the plugin must refuse and write nothing
        *(volatile BYTE *)0x57ad10 ^= 0xff;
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
            BYTE expect[8];
            memcpy(expect, kSites[i].orig, (size_t)kSites[i].len);
            if (!strcmp(mode, "tamper") && kSites[i].va == 0x57ad10) expect[0] ^= 0xff;
            int good = memcmp(p, expect, (size_t)kSites[i].len) == 0;
            printf("  %s 0x%08lx: %s (%s)\n", good ? "PASS" : "FAIL", (unsigned long)kSites[i].va,
                   good ? "unchanged" : "CHANGED", mode);
            if (!good) ok = 0;
        }
    }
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
    const char *modes[3] = {"enabled", "disabled", "tamper"};
    int rc = 0;
    for (int m = 0; m < 3; ++m) {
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
