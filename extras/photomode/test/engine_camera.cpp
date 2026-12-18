// engine_camera.cpp - offline check of the engine calls TruPhotoMode 0.2.2 adds (run engine_camera.cmd).
// Maps tru.exe .text / .rdata / .data at their own addresses (as engine_math.cpp does) and calls:
//   EulerOf 0x5e1cb0 (stdcall use: result, matrix) on the matrix the plugin's Apply() builds, then the engine's own
//   camera transform builder 0x5eda10 (thiscall: camera, position, euler) with that euler: the rebuilt transform must
//   be the plugin's transform, so the +0xa0 the plugin writes is the engine's rotation of the photo camera's view;
//   Query 0x493330 (cdecl, five arguments) with flags 0 (no world needed): stack balanced, returns false, result +0 = 0.
// Harness check: the same round trip with the euler's yaw moved by 0.1 must fail.
#include <windows.h>
#include <stdio.h>
#include <math.h>
typedef void(__fastcall *MatrixBuildFn)(float *matrix, void *unused, const float *euler);
typedef float *(__stdcall *EulerOfFn)(float *result, const float *m);
typedef void(__fastcall *CamBuildFn)(void *camera, void *unused, const float *position, const float *euler);
typedef bool(__cdecl *QueryFn)(unsigned flags, const float *from, const float *to, float *result, void *ignore);
int child(const char *path);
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
// the plugin's Apply(): Matrix::Build(pitch, 0, yaw), roll about column 2, position into column 3
void PluginTransform(float *m, float pitch, float roll, float yaw, const float *pos) {
    __declspec(align(16)) float e[4] = {pitch, 0, yaw, 0};
    ((MatrixBuildFn)0x0049dd70)(m, nullptr, e);
    float c = cosf(roll), s = sinf(roll);
    for (int i = 0; i < 3; ++i) {
        float x = m[i], y = m[4 + i];
        m[i] = c * x + s * y;
        m[4 + i] = -s * x + c * y;
    }
    m[12] = pos[0]; m[13] = pos[1]; m[14] = pos[2];
}
// EulerOf of the plugin transform, then the engine's builder; returns the largest difference of the 4x3 part
float RoundTrip(const float *c, float yawShift, bool *stackOk, float *eulerOut) {
    __declspec(align(16)) float m[16] = {0}, e[4] = {0}, pos[4] = {100, -50, 25, 0};
    __declspec(align(16)) static float cam[0x100 / 4];
    PluginTransform(m, c[0], c[1], c[2], pos);
    DWORD sp0, sp1, sp2;
    float *ret;
    __asm mov sp0, esp
    ret = ((EulerOfFn)0x005e1cb0)(e, m);
    __asm mov sp1, esp
    e[2] += yawShift;
    memset(cam, 0, sizeof(cam));
    ((CamBuildFn)0x005eda10)(cam, nullptr, pos, e);
    __asm mov sp2, esp
    *stackOk = sp0 == sp1 && sp1 == sp2 && ret == e;
    memcpy(eulerOut, e, sizeof(e));
    float err = 0;
    for (int i = 0; i < 15; ++i) if ((i & 3) != 3) err = fmaxf(err, fabsf(cam[4 + i] - m[i]));
    return err;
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
    int fails = 0;
    // pitch, roll, yaw as the plugin keeps them (pitch -pi/2 = level)
    float cases[][3] = {{-1.5707963f, 0, 0}, {-1.2f, 0, 0.7f}, {-2.0f, 0.3f, -2.5f}, {-0.3f, -0.8f, 2.9f},
                        {-3.0f, 0, 1.0f}, {-0.1f, 0.5f, -1.0f}};
    for (auto &c : cases) {
        bool stack = false, stack2 = false;
        float e[4], e2[4];
        float err = RoundTrip(c, 0, &stack, e);
        float wrong = RoundTrip(c, 0.1f, &stack2, e2);
        printf("pitch %6.3f roll %6.3f yaw %6.3f  euler %7.4f %7.4f %7.4f  stack %s  round trip %.1e  (yaw +0.1: %.1e)\n",
               c[0], c[1], c[2], e[0], e[1], e[2], stack && stack2 ? "ok" : "UNBALANCED", err, wrong);
        if (!stack || !stack2 || err > 1e-3f) ++fails;  // the engine's own euler extraction is good to ~3e-4
        if (wrong < 1e-2f) { printf("  harness check failed: a changed euler still matches\n"); ++fails; }
    }
    __declspec(align(16)) float a[4] = {0, 0, 0, 1}, b[4] = {0, 0, 100, 1}, r[16];
    for (float &x : r) x = 12345;
    DWORD sp0, sp1;
    bool hit;
    __asm mov sp0, esp
    hit = ((QueryFn)0x00493330)(0, a, b, r, nullptr);
    __asm mov sp1, esp
    printf("Query(flags 0): returns %d, result[0] %g, stack %s\n", hit, r[0], sp0 == sp1 ? "ok" : "UNBALANCED");
    if (hit || r[0] != 0 || sp0 != sp1) ++fails;
    printf("%s\n", fails ? "FAIL" : "PASS");
    return fails;
}
