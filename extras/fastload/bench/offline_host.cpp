// Offline host for TruFastLoad: runs the exe's own file system, CDRM layer, worker threads and loading loop (0x5d2870)
// on the real archives, without starting the game (no window, no Direct3D, no sound). Developer tool.
//
// The process starts itself suspended, reserves the image range at 0x400000, maps the sections of the exe there, fills
// the import table, and runs the exe's entry point; WinMain (0x479c80) is replaced by body(). Files are opened read
// only, anything else is refused. The display is a made-up 60 Hz one: a frame waits for the refresh after the previous
// frame. Modes: loop = the exe's loop 0x5d2870 (with --asi: as the plugin patches it); base / pump = the same written
// out here.
//
// Build: cl /nologo /O2 /MT /EHa /std:c++17 offline_host.cpp /link /BASE:0x60000000 /FIXED /DYNAMICBASE:NO
//        /NXCOMPAT:NO /LARGEADDRESSAWARE        Run: see offline_bench.py

#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string>
#include <math.h>
#include <stdarg.h>
#include <vector>
#include <nmmintrin.h>
#pragma comment(lib, "winmm.lib")
typedef unsigned int u32;
typedef unsigned char u8;
static const u32 BASE = 0x400000, IMGSZ = 0xe80000;
static double g_f;
static double now() {
    LARGE_INTEGER q;
    QueryPerformanceCounter(&q);
    return q.QuadPart * g_f;
}
static std::string g_mode = "base", g_list, g_out, g_asi;
static u32 g_handle[8];
static u32 g_obj[64];
static int g_budget = 15, g_sleep = 5, g_vsync = 1, g_period = 0, g_pin = 1, g_iters = 1, g_fly = 0;
static u32 g_reads;
static unsigned long long g_readBytes;
static u32 g_updates, g_frames;
static BOOL WINAPI hkReadFile(HANDLE h, LPVOID b, DWORD n, LPDWORD r, LPOVERLAPPED o) {
    g_reads++;
    g_readBytes += n;
    return ReadFile(h, b, n, r, o);
}
static HANDLE WINAPI hkCreateFileA(LPCSTR n, DWORD a, DWORD s, LPSECURITY_ATTRIBUTES sa, DWORD c, DWORD f, HANDLE t) {
    if ((a & GENERIC_WRITE) || c != OPEN_EXISTING) {
        printf("blocked write open %s\n", n);
        SetLastError(5);
        return INVALID_HANDLE_VALUE;
    }
    return CreateFileA(n, a, s, sa, c, f, t);
}
static void __cdecl binkStub() {
    printf("bink stub called\n");
    ExitProcess(9);
}
struct Req;
struct Recv {
    virtual u32 ReceiveData(void* d, u32 n, u32 off) = 0;
    virtual void ReceiveStarted(Req*, u32) = 0;
    virtual void ReceiveCancelled(Req*) = 0;
    virtual void ReceiveDone(Req*) = 0;
};
struct Req {
    virtual void AddRef() = 0;
    virtual void Release() = 0;
    virtual void f8(u32) = 0;
    virtual void fc(u32) = 0;
    virtual int GetStatus() = 0;
    virtual void Submit(int) = 0;
    virtual void Cancel() = 0;
};
struct FS {
    virtual Req* RequestRead(Recv*, const char*, u32) = 0;
    virtual void* OpenFile(const char*) = 0;
    virtual bool FileExists(const char*) = 0;
    virtual u32 GetFileSize(const char*) = 0;
    virtual void SetSpecMask(u32) = 0;
    virtual u32 GetSpecMask() = 0;
    virtual int GetStatus() = 0;
    virtual void Update() = 0;
    virtual void Synchronize() = 0;
};
static int g_pending;
#include <map>
static std::map<std::string, std::vector<u8>> g_buf;
struct File : Recv {
    std::string name;
    u32 crc = 0, total = 0;
    double t0 = 0, t1 = 0;
    bool done = false;
    std::vector<u8>& dst;
    File(const char* n) : name(n), dst(g_buf[n]) {}
    u32 ReceiveData(void* d, u32 n, u32 off) override {
        if (off != total) {
            printf("offset mismatch %s %u %u\n", name.c_str(), off, total);
        }
        if (dst.size() < total + n) dst.resize((total + n) * 3 / 2 + 4096);
        memcpy(&dst[total], d, n);
        total += n;
        return n;
    }
    void ReceiveStarted(Req*, u32) override {}
    void ReceiveCancelled(Req*) override { printf("cancel\n"); }
    void ReceiveDone(Req*) override;
};
static std::vector<File*> g_files;
static FS* top() {
    return *(FS**)0x9ce278;
}
static void request(const char* n) {
    for (File* f : g_files)
        if (f->name == n) return;
    File* f = new File(n);
    f->t0 = now();
    g_files.push_back(f);
    g_pending++;
    Req* r = top()->RequestRead(f, n, 0);
    r->Submit(2);
    r->Release();
}
void File::ReceiveDone(Req*) {
    if (done) printf("double done\n");
    done = true;
    t1 = now();
    g_pending--;
    struct Z {
        ~Z() {
            if (!g_pending) g_handle[2] = 0;
        }
    } z;
    if (total < 32) return;
    u32* h = (u32*)&dst[0];
    if (h[0] != 19 || name.find(".drm") == std::string::npos) return;
    u32 q = 24 + 20 * h[5];
    if (q + h[1] > total) return;
    std::vector<std::string> v;
    for (u32 i = 0; i < h[1];) {
        std::string s((char*)&dst[q + i]);
        i += (u32)s.size() + 1;
        if (s.size()) v.push_back("pc-w\\" + s + ".drm");
    }
    for (auto& s : v) request(s.c_str());
}
static void frame() {
    g_frames++;
    if (!g_vsync) return;
    const double T = 1.0 / 60;
    double t = now();
    static double ready = 0;
    double e = ready;
    ready = (floor((t > e ? t : e) / T) + 1) * T;
    while (now() < e) {
        if (e - now() > 0.003)
            Sleep(1);
        else
            YieldProcessor();
    }
}
static void jmp(u32 at, void* to);
static void __cdecl framecb() {
    frame();
}
static int body() {
    if (g_asi.size()) {
        HMODULE m = LoadLibraryA(g_asi.c_str());
        if (!m) {
            printf("asi load %u\n", GetLastError());
            return 6;
        }
    }
    if (g_mode == "loop") jmp(0x5dddf0, (void*)framecb);
    void(__cdecl * init)(int) = (void(__cdecl*)(int))0x472a50;
    init(0);
    ((void(__cdecl*)())0x597ee0)();
    ((void(__cdecl*)())0x473840)();
    top()->SetSpecMask(0xffffffff);
    ((int(__cdecl*)())0x4a28e0)();
    ((void(__cdecl*)())0x472a90)();
    if (g_pin) SetThreadAffinityMask(GetCurrentThread(), 1);
    if (g_period) timeBeginPeriod(g_period);
    FILE* lf = fopen(g_list.c_str(), "r");
    std::vector<std::string> names;
    char l[512];
    while (fgets(l, 512, lf)) {
        l[strcspn(l, "\r\n")] = 0;
        if (*l) names.push_back(l);
    }
    fclose(lf);
    for (int it = 0; it < g_iters; it++) {
        for (File* f : g_files) delete f;
        g_files.clear();
        g_pending = 0;
        g_reads = g_updates = g_frames = 0;
        g_readBytes = 0;
        FILETIME a, b, k0, u0, k1, u1;
        GetProcessTimes(GetCurrentProcess(), &a, &b, &k0, &u0);
        double t = now();
        for (auto& n : names) request(n.c_str());
        if (g_mode == "loop") {
            g_handle[2] = g_pending ? 1 : 0;
            ((u8*)g_obj)[4] = 1;
            g_obj[0x8c / 4] = (u32)g_handle;
            *(u8*)0x9de714 = 1;
            ((void(__cdecl*)(void*, int))0x5d2870)(g_obj, 1);
            if (g_pending) printf("loop left with %d pending\n", g_pending);
        }
        while (g_pending || top()->GetStatus() == 1) {
            if (g_mode == "base") {
                if (g_sleep) Sleep(g_sleep);
                frame();
                top()->Update();
                g_updates++;
            } else {
                double e = now() + g_budget / 1000.0;
                u32 r0 = g_reads;
                int idle = 0;
                static double w[4], t9;
                static int cls = 0;
                do {
                    double tt = now();
                    if (t9) w[cls] += tt - t9;
                    t9 = tt;
                    top()->Update();
                    double t2 = now();
                    w[3] += t2 - t9;
                    t9 = t2;
                    g_updates++;
                    {
                        u32* c = *(u32**)0x9ce280;
                        u32* dk = *(u32**)0x9ce27c;
                        u32 hd = dk[0x1442c / 4];
                        bool rd = hd && *(int*)(hd + 0x134) == 2;
                        bool inf = c[0x10] != 0 && c[0xe] > 1;
                        cls = inf ? (rd ? 2 : 1) : 0;
                    }
                    if (!g_pending) {
                        printf("wait disk %.2f inflate %.2f both %.2f update-calls %.2f\n", w[0], w[1], w[2], w[3]);
                        w[0] = w[1] = w[2] = w[3] = t9 = 0;
                    }
                    if (top()->GetStatus() != 1 && !g_pending) break;
                    if (g_fly) SwitchToThread();
                } while (now() < e);
                frame();
            }
        }
        double dt = now() - t;
        GetProcessTimes(GetCurrentProcess(), &a, &b, &k1, &u1);
        unsigned long long tot = 0;
        for (File* f : g_files) {
            tot += f->total;
        }
        auto q = [](FILETIME x) { return ((unsigned long long)x.dwHighDateTime << 32 | x.dwLowDateTime) / 1e7; };
        printf(
            "RESULT mode=%s it=%d sec=%.3f files=%u disk=%.1fMB out=%.1fMB rate=%.1fMB/s reads=%u updates=%u frames=%u "
            "cpu=%.2fs\n",
            g_mode.c_str(), it, dt, (u32)g_files.size(), g_readBytes / 1e6, tot / 1e6, tot / 1e6 / dt, g_reads,
            g_updates, g_frames, q(k1) + q(u1) - q(k0) - q(u0));
        fflush(stdout);
    }
    if (g_out.size()) {
        FILE* o = fopen(g_out.c_str(), "w");
        for (File* f : g_files) {
            static u32 T[256];
            if (!T[1])
                for (u32 i = 0; i < 256; i++) {
                    u32 x = i;
                    for (int j = 0; j < 8; j++) x = x & 1 ? (x >> 1) ^ 0xedb88320 : x >> 1;
                    T[i] = x;
                }
            u32 c = ~0u;
            std::string cs;
            for (u32 i = 0; i < f->total; i++) {
                if (f->total - i < 16) {
                    char b[12];
                    sprintf(b, "%08x,", ~c);
                    cs += b;
                }
                c = T[(c ^ f->dst[i]) & 255] ^ (c >> 8);
            }
            fprintf(o, "%s %u %s%08x\n", f->name.c_str(), f->total, cs.c_str(), ~c);
        }
        fclose(o);
    }
    return 0;
}
static int __stdcall winmain(int, int, char*, int) {
    int r = body();
    fflush(stdout);
    TerminateProcess(GetCurrentProcess(), r);
    return 0;
}
static LONG WINAPI flt(EXCEPTION_POINTERS* e) {
    printf("CRASH %08x at %p acc %p\n", e->ExceptionRecord->ExceptionCode, e->ExceptionRecord->ExceptionAddress,
           (void*)e->ExceptionRecord->ExceptionInformation[1]);
    u32* s = (u32*)e->ContextRecord->Esp;
    for (int i = 0; i < 64; i++)
        if (s[i] > 0x401000 && s[i] < 0x83e000) printf(" %08x", s[i]);
    puts("");
    fflush(stdout);
    TerminateProcess(GetCurrentProcess(), 7);
    return 0;
}
static int __cdecl logfn(const char* f, ...) {
    if ((u32)f < 0x401000 || (u32)f > 0x1236000) return 0;
    return 0;
}
static void __cdecl fatal(const char* f, ...) {
    va_list v;
    va_start(v, f);
    printf("ENGINE FATAL: ");
    __try {
        vprintf(f, v);
    } __except (1) {
    }
    puts("");
    fflush(stdout);
    TerminateProcess(GetCurrentProcess(), 8);
}
static void jmp(u32 at, void* to) {
    u8* p = (u8*)at;
    p[0] = 0xe9;
    *(u32*)(p + 1) = (u32)to - at - 5;
}
static int child(const char* exe) {
    FILE* f = fopen(exe, "rb");
    if (!f) {
        puts("no exe");
        return 2;
    }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    std::vector<u8> d(n);
    fread(&d[0], 1, n, f);
    fclose(f);
    u8* b = (u8*)BASE;
    memcpy(b, &d[0], 0x1000);
    IMAGE_NT_HEADERS32* nt = (IMAGE_NT_HEADERS32*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew);
    IMAGE_SECTION_HEADER* s = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < nt->FileHeader.NumberOfSections; i++)
        memcpy(b + s[i].VirtualAddress, &d[s[i].PointerToRawData], s[i].SizeOfRawData);
    IMAGE_IMPORT_DESCRIPTOR* im = (IMAGE_IMPORT_DESCRIPTOR*)(b + nt->OptionalHeader.DataDirectory[1].VirtualAddress);
    for (; im->Name; im++) {
        const char* dn = (char*)b + im->Name;
        bool bink = !_stricmp(dn, "binkw32.dll");
        HMODULE m = bink ? 0 : LoadLibraryA(dn);
        if (!m && !bink) {
            printf("dll %s\n", dn);
            return 3;
        }
        u32 *o = (u32*)(b + (im->OriginalFirstThunk ? im->OriginalFirstThunk : im->FirstThunk)),
            *t = (u32*)(b + im->FirstThunk);
        for (; *o; o++, t++) {
            if (bink) {
                *t = (u32)binkStub;
                continue;
            }
            const char* nm = (*o & 0x80000000) ? (char*)(*o & 0xffff) : (char*)b + *o + 2;
            *t = (u32)GetProcAddress(m, nm);
            if (!*t) {
                printf("import %s\n", dn);
                return 4;
            }
            if (!(*o & 0x80000000) && !strcmp(nm, "ReadFile")) *t = (u32)hkReadFile;
            if (!(*o & 0x80000000) && !strcmp(nm, "CreateFileA")) *t = (u32)hkCreateFileA;
        }
    }
    SetUnhandledExceptionFilter(flt);
    AddVectoredExceptionHandler(1, [](EXCEPTION_POINTERS* e) -> LONG {
        if (e->ExceptionRecord->ExceptionCode == 0xc0000005 || e->ExceptionRecord->ExceptionCode == 0xc000001d ||
            e->ExceptionRecord->ExceptionCode == 0xc00000fd) {
            CONTEXT* c = e->ContextRecord;
            printf("AV eip %08x eax %08x ecx %08x edx %08x esi %08x edi %08x esp %08x\n", c->Eip, c->Eax, c->Ecx,
                   c->Edx, c->Esi, c->Edi, c->Esp);
            HMODULE m = 0;
            GetModuleHandleExA(6, (LPCSTR)c->Eip, &m);
            printf("module %p\n", m);
            flt(e);
        }
        return 0;
    });
    *(u32*)0x83e000;
    jmp(0x479c80, (void*)winmain);
    jmp(0x6457a0, (void*)logfn);
    jmp(0x596cb0, (void*)fatal);
    ((void(__cdecl*)())0x818421)();
    return 5;
}
int main(int c, char** v) {
    LARGE_INTEGER q;
    QueryPerformanceFrequency(&q);
    g_f = 1.0 / q.QuadPart;
    bool ch = false;
    const char *exe = 0, *cwd = 0;
    for (int i = 1; i < c; i++) {
        std::string a = v[i];
        auto val = [&] { return v[++i]; };
        if (a == "--child")
            ch = true;
        else if (a == "--exe")
            exe = val();
        else if (a == "--cwd")
            cwd = val();
        else if (a == "--list")
            g_list = val();
        else if (a == "--out")
            g_out = val();
        else if (a == "--mode")
            g_mode = val();
        else if (a == "--asi")
            g_asi = val();
        else if (a == "--budget")
            g_budget = atoi(val());
        else if (a == "--sleep")
            g_sleep = atoi(val());
        else if (a == "--vsync")
            g_vsync = atoi(val());
        else if (a == "--period")
            g_period = atoi(val());
        else if (a == "--pin")
            g_pin = atoi(val());
        else if (a == "--iters")
            g_iters = atoi(val());
        else if (a == "--yield")
            g_fly = atoi(val());
        else {
            printf("arg %s\n", a.c_str());
            return 2;
        }
    }
    if (ch) {
        int r = child(exe);
        printf("child returned %d\n", r);
        return r;
    }
    std::string cl = GetCommandLineA();
    cl += " --child";
    for (int k = 0; k < 20; k++) {
        STARTUPINFOA si = {sizeof si};
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        PROCESS_INFORMATION pi;
        char self[MAX_PATH];
        GetModuleFileNameA(0, self, MAX_PATH);
        if (!CreateProcessA(self, &cl[0], 0, 0, TRUE, CREATE_SUSPENDED, 0, cwd, &si, &pi)) {
            printf("cp %u\n", GetLastError());
            return 2;
        }
        if (!VirtualAllocEx(pi.hProcess, (void*)BASE, IMGSZ, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE)) {
            TerminateProcess(pi.hProcess, 0);
            CloseHandle(pi.hProcess);
            CloseHandle(pi.hThread);
            continue;
        }
        ResumeThread(pi.hThread);
        WaitForSingleObject(pi.hProcess, INFINITE);
        DWORD r;
        GetExitCodeProcess(pi.hProcess, &r);
        return r;
    }
    puts("could not reserve 0x400000");
    return 3;
}
