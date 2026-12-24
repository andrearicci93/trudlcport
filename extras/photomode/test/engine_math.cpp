// engine_math.cpp - offline check of the two engine math functions TruPhotoMode calls (run engine_math.cmd).
// Maps tru.exe .text / .rdata / .data at their own addresses (a suspended child reserves the range first, before
// Windows maps NLS files there) and calls them with the same function types as TruPhotoMode.cpp.
#include <windows.h>
#include <stdio.h>
#include <math.h>
typedef void(__fastcall *MatrixBuildFn)(float *matrix, void *unused, const float *euler);
typedef void(__cdecl *InverseFn)(float *result, const float *m);
int child(const char *path);
// parent: start a suspended copy of this exe, reserve the game's image range in it before Windows maps the NLS files
// there, then let it run the test (child mode)
int main(int argc, char **argv) {
    if (argc > 2) return child(argv[1]);
    char self[MAX_PATH], cmd[2 * MAX_PATH];
    GetModuleFileNameA(nullptr, self, MAX_PATH);
    sprintf(cmd, "\"%s\" \"%s\" child", self, argv[1]);
    STARTUPINFOA si = {sizeof(si)};
    PROCESS_INFORMATION pi;
    if (!CreateProcessA(nullptr, cmd, nullptr, nullptr, FALSE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 3;
    if (!VirtualAllocEx(pi.hProcess, (void *)0x400000, 0xe45000, MEM_RESERVE, PAGE_EXECUTE_READWRITE)) {
        printf("reserve failed %lu\n", GetLastError()); TerminateProcess(pi.hProcess, 4); return 4;
    }
    ResumeThread(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 5;
    GetExitCodeProcess(pi.hProcess, &code);
    return (int)code;
}
int child(const char *path) {
    FILE *f = fopen(path, "rb"); fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    BYTE *raw = (BYTE *)malloc(n); fread(raw, 1, n, f); fclose(f);
    IMAGE_NT_HEADERS32 *nt = (IMAGE_NT_HEADERS32 *)(raw + ((IMAGE_DOS_HEADER *)raw)->e_lfanew);
    BYTE *img = (BYTE *)nt->OptionalHeader.ImageBase;
    IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < 3; ++i) {
        BYTE *at = (BYTE *)VirtualAlloc(img + s[i].VirtualAddress, s[i].Misc.VirtualSize, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
        if (!at) { printf("cannot commit %.8s at %p (%lu)\n", (char *)s[i].Name, img + s[i].VirtualAddress, GetLastError()); return 2; }
        memcpy(at, raw + s[i].PointerToRawData, min(s[i].SizeOfRawData, s[i].Misc.VirtualSize));
    }
    const DWORD delta = 0;
    int fails = 0;
    float cases[][3] = {{-1.5707963f, 0, 0}, {-1.2f, 0, 0.7f}, {-2.0f, 0.3f, -2.5f}, {-0.3f, -0.8f, 2.9f}};
    for (auto &c : cases) {
        __declspec(align(16)) float m[16] = {0}, inv[16] = {0};
        __declspec(align(16)) float e[4] = {c[0], 0, c[2], 0};
        DWORD sp0, sp1;
        __asm mov sp0, esp
        ((MatrixBuildFn)(0x0049dd70 + delta))(m, nullptr, e);
        m[12] = 100; m[13] = -50; m[14] = 25; m[15] = 1;
        ((InverseFn)(0x0049be10 + delta))(inv, m);
        __asm mov sp1, esp
        // orthonormal 3x3, and inverse * m = identity
        float err = 0;
        for (int a = 0; a < 3; ++a) for (int b = 0; b < 3; ++b) {
            float d = 0; for (int k = 0; k < 3; ++k) d += m[a * 4 + k] * m[b * 4 + k];
            err = fmaxf(err, fabsf(d - (a == b)));
        }
        float ierr = 0;
        for (int r = 0; r < 4; ++r) for (int cc = 0; cc < 4; ++cc) {
            float d = 0; for (int k = 0; k < 4; ++k) d += inv[k * 4 + r] * m[cc * 4 + k];
            ierr = fmaxf(ierr, fabsf(d - (r == cc)));
        }
        // roll about the view axis exactly as TruPhotoMode.cpp Apply(), then the view direction of Forward()
        float rc = cosf(c[1]), rs = sinf(c[1]);
        for (int i = 0; i < 3; ++i) {
            float x = m[i], y = m[4 + i];
            m[i] = rc * x + rs * y;
            m[4 + i] = -rs * x + rc * y;
        }
        float el = c[0] + 1.5707963f;
        float fwd[3] = {-sinf(c[2]) * cosf(el), cosf(c[2]) * cosf(el), sinf(el)};
        float right[3] = {cosf(c[2]), sinf(c[2]), 0};
        float dview = m[8] * fwd[0] + m[9] * fwd[1] + m[10] * fwd[2];
        float dright = m[0] * right[0] + m[1] * right[1] + m[2] * right[2];
        printf("euler %6.3f %6.3f %6.3f  stack %s  orthonormal %.1e  inverse %.1e  col2.view %.4f  col0.right %.4f (cos roll %.4f)\n",
               c[0], c[1], c[2], sp0 == sp1 ? "ok" : "UNBALANCED", err, ierr, dview, dright, rc);
        if (fabsf(dview - 1) > 1e-4f || fabsf(dright - rc) > 1e-4f) ++fails;
        if (sp0 != sp1 || err > 1e-4f || ierr > 1e-3f) ++fails;
    }
    printf("%s\n", fails ? "FAIL" : "PASS");
    return fails;
}
