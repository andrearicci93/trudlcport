// Build (x86): cl /nologo /W3 extras\maptest.c /Fo:build\ /Fe:build\maptest.exe /link /BASE:0x20000000 /FIXED /DYNAMICBASE:NO
// Run:         build\maptest.exe CORE_EXE build\extras\skipintro\TruSkipIntro.asi skipintro [aspect]
//              build\maptest.exe CORE_EXE build\extras\dof\TruDoF.asi dof
// (the ini next to the .asi must say Enabled=1; "aspect" puts a stand-in for TruAspect's hook at 0x4a12b0)
// Offline harness: start a suspended copy of this exe, map the sections of a tru.exe image into it at the image base
// (before the OS maps anything there; no code of tru.exe runs), then the copy loads an extra's ASI so its guards and
// writes act on that image, and reports / exercises what it patched.
#include <windows.h>
#include <stdio.h>
#include <string.h>

static int MapInto(HANDLE proc, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    BYTE *raw = (BYTE *)malloc(n); fread(raw, 1, n, f); fclose(f);
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)raw;
    IMAGE_NT_HEADERS32 *nt = (IMAGE_NT_HEADERS32 *)(raw + dos->e_lfanew);
    void *base = VirtualAllocEx(proc, (void *)(ULONG_PTR)nt->OptionalHeader.ImageBase, nt->OptionalHeader.SizeOfImage,
                                MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (!base) { printf("VirtualAllocEx failed (%lu)\n", GetLastError()); return 0; }
    IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        DWORD len = s[i].SizeOfRawData < s[i].Misc.VirtualSize ? s[i].SizeOfRawData : s[i].Misc.VirtualSize;
        SIZE_T w = 0;
        WriteProcessMemory(proc, (BYTE *)base + s[i].VirtualAddress, raw + s[i].PointerToRawData, len, &w);
    }
    return 1;
}

typedef int(__cdecl *MovieFn)(const char *, int);

static int Child(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    if (!strcmp(argv[3], "skipintro")) {
        // simulate TruAspect: its hook at the player entry 0x4a12b0 -> here a stub returning 0x1234
        BYTE stub[] = {0xb8, 0x34, 0x12, 0x00, 0x00, 0xc3};
        int aspect = argc > 5 && !strcmp(argv[4], "aspect");
        if (aspect) memcpy((void *)0x4a12b0, stub, sizeof(stub));
        BYTE before[5]; memcpy(before, (void *)0x77bc7b, 5);
        HMODULE h = LoadLibraryA(argv[2]);
        printf("asi %s\n", h ? "loaded" : "failed");
        BYTE *p = (BYTE *)0x77bc7b;
        DWORD target = 0x77bc80 + *(LONG *)(p + 1);
        printf("0x77bc7b before %02x%02x%02x%02x%02x after %02x%02x%02x%02x%02x -> target 0x%08lx (%s)\n",
               before[0], before[1], before[2], before[3], before[4], p[0], p[1], p[2], p[3], p[4], target,
               (h && target >= (DWORD)(ULONG_PTR)h && target < (DWORD)(ULONG_PTR)h + 0x100000) ? "inside the ASI" : "not the ASI");
        if (target == 0x4a12b0) return 0;
        MovieFn hook = (MovieFn)(ULONG_PTR)target;
        *(volatile BYTE *)0xa039b8 = 7; *(volatile BYTE *)0xa039dc = 7; *(volatile BYTE *)0xa039dd = 7;
        *(volatile BYTE *)0xfae8da = 1; *(volatile DWORD *)0xe7ed60 = 10;
        int r = hook("intro", 0);
        printf("front-end 1, main 10: result %d, stop/loop/pause %d %d %d\n", r, *(BYTE *)0xa039b8, *(BYTE *)0xa039dc, *(BYTE *)0xa039dd);
        if (!aspect) return 0;
        *(volatile BYTE *)0xfae8da = 1; *(volatile DWORD *)0xe7ed60 = 2;
        printf("front-end 1, main 2 (level load): result 0x%x\n", hook("intro", 0));
        *(volatile BYTE *)0xfae8da = 2; *(volatile DWORD *)0xe7ed60 = 10;
        printf("front-end 2: result 0x%x\n", hook("medsea_loop", 1));
        *(volatile BYTE *)0xfae8da = 1;
        printf("front-end back to 1 after 2 (latch): result 0x%x\n", hook("intro", 0));
    } else {
        BYTE *p = (BYTE *)0x51755f;
        BYTE before[6]; memcpy(before, p, 6);
        HMODULE h = LoadLibraryA(argv[2]);
        printf("asi %s\n", h ? "loaded" : "failed");
        DWORD opnd = *(DWORD *)(p + 2);
        printf("0x51755f before %02x%02x%02x%02x%02x%02x after %02x%02x%02x%02x%02x%02x -> operand 0x%08lx = %g\n",
               before[0], before[1], before[2], before[3], before[4], before[5], p[0], p[1], p[2], p[3], p[4], p[5],
               opnd, *(double *)(ULONG_PTR)opnd);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 4) { printf("usage: maptest EXE ASI skipintro [aspect] | dof\n"); return 2; }
    if (!strcmp(argv[argc - 1], "child")) return Child(argc, argv);
    char cmd[4096], self[MAX_PATH];
    GetModuleFileNameA(NULL, self, MAX_PATH);
    snprintf(cmd, sizeof(cmd), "\"%s\"", self);
    for (int i = 1; i < argc; ++i) { strcat_s(cmd, sizeof(cmd), " \""); strcat_s(cmd, sizeof(cmd), argv[i]); strcat_s(cmd, sizeof(cmd), "\""); }
    strcat_s(cmd, sizeof(cmd), " child");
    STARTUPINFOA si = {sizeof(si)}; PROCESS_INFORMATION pi;
    if (!CreateProcessA(NULL, cmd, NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) { printf("CreateProcess failed\n"); return 1; }
    if (!MapInto(pi.hProcess, argv[1])) { TerminateProcess(pi.hProcess, 1); return 1; }
    ResumeThread(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 0; GetExitCodeProcess(pi.hProcess, &code);
    printf("child exit 0x%lx\n", code);
    return (int)code;
}
