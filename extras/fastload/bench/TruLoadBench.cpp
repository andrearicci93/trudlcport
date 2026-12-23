// TruLoadBench.asi - measures the game's loading. Developer tool, never installed for players and not part of the
// extra: for an isolated copy of the game only (run_bench.py makes one).
//
// It starts the units named in the ini one after the other, without input, and writes for each load: how long every
// phase takes, how many file system updates, reads, sleeps and loading-screen frames it needs, which files are
// requested, and (Sample=1) where the main thread spends its time (one sample per millisecond).
// Saves are redirected into the bench folder and registry writes are dropped, so the player's own data stays as it is.
// It works the same with and without TruFastLoad: the two share no site.

#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <mmsystem.h>
#include <stdio.h>
#include <string.h>
#include <string>
#include <vector>
#pragma comment(lib, "user32.lib")

namespace {

std::string g_dir;
std::wstring g_docs;
std::vector<std::string> g_units;
int g_holdFrames, g_sample;
FILE *g_log;
double g_msPerTick, g_startMs;
volatile LONG g_phase;   // 0 = not loading
volatile bool g_sampling;
HANDLE g_main;
DWORD g_mainId;

double NowMs() { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart * g_msPerTick - g_startMs; }

struct Counters { unsigned updates, frames, sleeps, reads, requests; double updateMs, frameMs, sleepMs; unsigned long long bytes; };
Counters g_n;
std::vector<std::string> g_requests;

void Event(const char *what, const char *name) {
    fprintf(g_log, "EVENT %.1f %s %s updates=%u updateMs=%.1f frames=%u frameMs=%.1f sleeps=%u sleepMs=%.1f reads=%u bytes=%llu requests=%u\n",
            NowMs(), what, name, g_n.updates, g_n.updateMs, g_n.frames, g_n.frameMs, g_n.sleeps, g_n.sleepMs, g_n.reads, g_n.bytes, g_n.requests);
    fflush(g_log);
}

// ---------------------------------------------------------------- isolation

std::wstring Redirect(LPCWSTR p) {
    if (!p) return L"";
    const wchar_t *hit = wcsstr(p, L"\\Eidos\\Tomb Raider - Underworld");
    return hit ? g_docs + hit : std::wstring(p);
}
HANDLE WINAPI CreateFileWHook(LPCWSTR n, DWORD a, DWORD s, LPSECURITY_ATTRIBUTES sa, DWORD c, DWORD f, HANDLE t) {
    return CreateFileW(Redirect(n).c_str(), a, s, sa, c, f, t);
}
BOOL WINAPI DeleteFileWHook(LPCWSTR n) { return DeleteFileW(Redirect(n).c_str()); }
HANDLE WINAPI FindFirstFileWHook(LPCWSTR n, LPWIN32_FIND_DATAW d) { return FindFirstFileW(Redirect(n).c_str(), d); }
BOOL WINAPI CopyFileWHook(LPCWSTR a, LPCWSTR b, BOOL f) { return CopyFileW(Redirect(a).c_str(), Redirect(b).c_str(), f); }
BOOL WINAPI SetFileAttributesWHook(LPCWSTR n, DWORD a) { return SetFileAttributesW(Redirect(n).c_str(), a); }
BOOL WINAPI CreateDirectoryWHook(LPCWSTR n, LPSECURITY_ATTRIBUTES s) { return CreateDirectoryW(Redirect(n).c_str(), s); }
DWORD WINAPI GetFileAttributesWHook(LPCWSTR n) { return GetFileAttributesW(Redirect(n).c_str()); }
LSTATUS WINAPI RegSetValueExAHook(HKEY, LPCSTR, DWORD, DWORD, const BYTE *, DWORD) { return ERROR_SUCCESS; }
LSTATUS WINAPI RegSetValueExWHook(HKEY, LPCWSTR, DWORD, DWORD, const BYTE *, DWORD) { return ERROR_SUCCESS; }

// ---------------------------------------------------------------- counters

BOOL WINAPI ReadFileHook(HANDLE h, LPVOID b, DWORD n, LPDWORD r, LPOVERLAPPED o) {
    if (o) { ++g_n.reads; g_n.bytes += n; }
    return ReadFile(h, b, n, r, o);
}
VOID WINAPI SleepHook(DWORD ms) {
    if (GetCurrentThreadId() != g_mainId) { Sleep(ms); return; }
    double t = NowMs(); Sleep(ms); g_n.sleepMs += NowMs() - t; ++g_n.sleeps;
}
typedef void(__fastcall *UpdateFn)(void *, void *);
UpdateFn g_update;
void __fastcall UpdateHook(void *self, void *edx) { double t = NowMs(); g_update(self, edx); g_n.updateMs += NowMs() - t; ++g_n.updates; }
typedef void *(__fastcall *RequestFn)(void *, void *, void *, const char *, unsigned);
RequestFn g_request;
void *__fastcall RequestHook(void *self, void *edx, void *receiver, const char *name, unsigned start) {
    ++g_n.requests;
    if (name) g_requests.push_back(name);
    return g_request(self, edx, receiver, name, start);
}
DWORD g_frameTramp;
void __cdecl FrameHook() { double t = NowMs(); reinterpret_cast<void(__cdecl *)()>(g_frameTramp)(); g_n.frameMs += NowMs() - t; ++g_n.frames; }

// ---------------------------------------------------------------- sampler

struct Sample { DWORD phase, eip, caller; };
std::vector<Sample> g_samples;
DWORD WINAPI Sampler(void *) {
    timeBeginPeriod(1);  // only with Sample=1: it also makes the game's own Sleep(5) shorter
    for (;;) {
        Sleep(1);
        if (!g_sampling) continue;
        CONTEXT c = {};
        c.ContextFlags = CONTEXT_CONTROL;
        DWORD stack[192]; SIZE_T got = 0;
        if (SuspendThread(g_main) == DWORD(-1)) continue;
        BOOL ok = GetThreadContext(g_main, &c);
        if (ok) ReadProcessMemory(GetCurrentProcess(), reinterpret_cast<void *>(c.Esp), stack, sizeof(stack), &got);
        ResumeThread(g_main);
        if (!ok) continue;
        Sample s = {static_cast<DWORD>(g_phase), c.Eip, 0};
        if (c.Eip < 0x401000 || c.Eip >= 0x83e000)
            for (size_t i = 0; i < got / 4; ++i) if (stack[i] > 0x401005 && stack[i] < 0x83e000) {
                const BYTE *p = reinterpret_cast<const BYTE *>(stack[i]);
                if (p[-5] == 0xe8 || p[-2] == 0xff || p[-3] == 0xff || p[-6] == 0xff) { s.caller = stack[i]; break; }
            }
        if (g_samples.size() < g_samples.capacity()) g_samples.push_back(s);
    }
}

// ---------------------------------------------------------------- driving the game

typedef int(__cdecl *Fn2)(void *, void *);
size_t g_unit;
unsigned g_playFrames;
double g_playFrom;
bool g_started;

int __cdecl ArgHook(void *p, void *q) {
    reinterpret_cast<void(__cdecl *)(void *, void *)>(0x4778c0)(p, q);
    g_main = OpenThread(THREAD_ALL_ACCESS, FALSE, GetCurrentThreadId());
    g_mainId = GetCurrentThreadId();
    Event("init", "-");
    if (!g_units.empty()) {
        strcpy(reinterpret_cast<char *>(0x9eec48), g_units[0].c_str());
        *reinterpret_cast<char *>(0x8ab4e5) = 0;
    }
    if (g_sample) { g_samples.reserve(400000); CreateThread(nullptr, 0, Sampler, nullptr, 0, nullptr); }
    return 0;
}

int Phase(LONG id, const char *name, DWORD fn, void *a, void *b, const char *unit) {
    LONG old = g_phase;
    std::string u = unit ? unit : "-";
    Event((std::string(name) + "_begin").c_str(), u.c_str());
    g_phase = id; g_sampling = true;
    int r = reinterpret_cast<Fn2>(fn)(a, b);
    g_phase = old; g_sampling = old != 0;
    Event((std::string(name) + "_end").c_str(), u.c_str());
    return r;
}
int __cdecl LoadHook(void *a, void *b) { g_requests.clear(); return Phase(1, "load", 0x5de2b0, a, b, static_cast<char *>(a)); }
int __cdecl FirstHook(void *a, void *b) { return Phase(2, "first", 0x5dded0, a, b, static_cast<char *>(a)); }
int __cdecl UnitHook(void *a, void *b) { return Phase(3, "unit", 0x5de040, a, b, static_cast<char *>(a)); }
int __cdecl ReloadHook(void *a) { return Phase(4, "reload", 0x5de480, a, nullptr, "@reload"); }

void __cdecl GameplayHook(void *ctx) {
    if (g_playFrames == 0) {
        Event("play", g_units.empty() ? "-" : g_units[g_unit].c_str());
        for (const std::string &r : g_requests) fprintf(g_log, "REQ %u %s\n", static_cast<unsigned>(g_unit), r.c_str());
        g_requests.clear();
        fflush(g_log);
        g_playFrom = NowMs();
    }
    reinterpret_cast<void(__cdecl *)(void *)>(0x5dffe0)(ctx);
    if (++g_playFrames < static_cast<unsigned>(g_holdFrames) || g_units.empty()) return;
    fprintf(g_log, "FPS %u frames in %.1f ms\n", g_playFrames, NowMs() - g_playFrom);
    if (++g_unit >= g_units.size()) {
        Event("end", "-");
        for (const Sample &s : g_samples) fprintf(g_log, "S %lu %lx %lx\n", s.phase, s.eip, s.caller);
        fclose(g_log);
        TerminateProcess(GetCurrentProcess(), 0);
    }
    g_playFrames = 0;
    Event("ask", g_units[g_unit].c_str());
    if (g_units[g_unit] == "@reload") *reinterpret_cast<DWORD *>(static_cast<BYTE *>(ctx) + 0x30) |= 0x80000;
    else reinterpret_cast<void(__cdecl *)(const char *, char)>(0x5dfb20)(g_units[g_unit].c_str(), 1);
}

// ---------------------------------------------------------------- install

void Poke(DWORD va, const void *b, size_t n) {
    DWORD o; VirtualProtect(reinterpret_cast<void *>(va), n, PAGE_EXECUTE_READWRITE, &o);
    memcpy(reinterpret_cast<void *>(va), b, n);
}
void Slot(DWORD va, void *f) { DWORD v = reinterpret_cast<DWORD>(f); Poke(va, &v, 4); }
bool CallTo(DWORD site, DWORD expect, void *f) {
    if (*reinterpret_cast<BYTE *>(site) != 0xe8 || site + 5 + *reinterpret_cast<LONG *>(site + 1) != expect) {
        fprintf(g_log, "ERROR site %lx\n", site);
        return false;
    }
    Slot(site + 1, reinterpret_cast<void *>(reinterpret_cast<DWORD>(f) - (site + 5)));
    return true;
}

void Install(HMODULE self) {
    char path[MAX_PATH];
    GetModuleFileNameA(self, path, MAX_PATH);
    g_dir = path; g_dir.resize(g_dir.rfind('\\'));
    std::string ini = g_dir + "\\TruLoadBench.ini";
    char buf[1024];
    GetPrivateProfileStringA("Bench", "Units", "", buf, sizeof(buf), ini.c_str());
    for (char *t = strtok(buf, ", "); t; t = strtok(nullptr, ", ")) g_units.push_back(t);
    g_holdFrames = GetPrivateProfileIntA("Bench", "HoldFrames", 120, ini.c_str());
    g_sample = GetPrivateProfileIntA("Bench", "Sample", 0, ini.c_str());
    if (!GetPrivateProfileIntA("Bench", "Isolated", 0, ini.c_str())) return;  // written by run_bench.py only
    g_docs = std::wstring(g_dir.begin(), g_dir.end()) + L"\\docs";
    g_log = fopen((g_dir + "\\TruLoadBench.log").c_str(), "w");
    LARGE_INTEGER f, t; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t);
    g_msPerTick = 1000.0 / f.QuadPart;
    FILETIME c, x, now; GetProcessTimes(GetCurrentProcess(), &c, &x, &x, &x); GetSystemTimePreciseAsFileTime(&now);
    ULARGE_INTEGER a = {{c.dwLowDateTime, c.dwHighDateTime}}, b = {{now.dwLowDateTime, now.dwHighDateTime}};
    g_startMs = t.QuadPart * g_msPerTick - (b.QuadPart - a.QuadPart) / 1e4;

    Slot(0x83e0c4, CreateFileWHook); Slot(0x83e0cc, DeleteFileWHook); Slot(0x83e0d0, FindFirstFileWHook);
    Slot(0x83e0e8, CopyFileWHook); Slot(0x83e0ec, SetFileAttributesWHook); Slot(0x83e0f0, CreateDirectoryWHook);
    Slot(0x83e04c, GetFileAttributesWHook); Slot(0x83e000, RegSetValueExAHook); Slot(0x83e018, RegSetValueExWHook);
    Slot(0x83e0fc, ReadFileHook); Slot(0x83e104, SleepHook);
    g_update = *reinterpret_cast<UpdateFn *>(0x84cd74 + 0x1c); Slot(0x84cd74 + 0x1c, UpdateHook);
    g_request = *reinterpret_cast<RequestFn *>(0x84cd74); Slot(0x84cd74, RequestHook);
    BYTE *tr = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    memcpy(tr, reinterpret_cast<void *>(0x5dddf0), 7);
    tr[7] = 0xe9; *reinterpret_cast<DWORD *>(tr + 8) = 0x5dddf7 - (reinterpret_cast<DWORD>(tr) + 12);
    g_frameTramp = reinterpret_cast<DWORD>(tr);
    BYTE j[7] = {0xe9, 0, 0, 0, 0, 0x90, 0x90};
    *reinterpret_cast<DWORD *>(j + 1) = reinterpret_cast<DWORD>(&FrameHook) - 0x5dddf5;
    Poke(0x5dddf0, j, 7);
    CallTo(0x5df416, 0x4778c0, ArgHook); CallTo(0x5de89c, 0x5de2b0, LoadHook); CallTo(0x5de2c1, 0x5dded0, FirstHook);
    CallTo(0x5de3c0, 0x5de040, UnitHook); CallTo(0x5dfcda, 0x5de480, ReloadHook); CallTo(0x5e007e, 0x5dffe0, GameplayHook);
    Event("attach", "-");
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) Install(module);
    return TRUE;
}
