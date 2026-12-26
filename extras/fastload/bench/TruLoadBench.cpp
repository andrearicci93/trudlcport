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
#include "play_profile.h"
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
// Settings the ini replaces for this run only (Reg=EnableVSync:0,...); the registry itself is not changed.
std::map<std::wstring, DWORD> g_reg;
typedef LSTATUS(WINAPI *QueryA)(HKEY, LPCSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
typedef LSTATUS(WINAPI *QueryW)(HKEY, LPCWSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
LSTATUS Replaced(const std::wstring &name, LSTATUS r, LPDWORD type, LPBYTE data, LPDWORD size) {
    auto i = g_reg.find(name);
    if (i == g_reg.end() || !data || !size) return r;
    if (type) *type = REG_DWORD;
    memcpy(data, &i->second, 4); *size = 4;
    fprintf(g_log, "REG %ls=%lu\n", name.c_str(), i->second);
    return ERROR_SUCCESS;
}
LSTATUS WINAPI RegQueryAHook(HKEY k, LPCSTR n, LPDWORD z, LPDWORD t, LPBYTE d, LPDWORD s) {
    std::string a = n ? n : "";
    return Replaced(std::wstring(a.begin(), a.end()), RegQueryValueExA(k, n, z, t, d, s), t, d, s);
}
LSTATUS WINAPI RegQueryWHook(HKEY k, LPCWSTR n, LPDWORD z, LPDWORD t, LPBYTE d, LPDWORD s) {
    return Replaced(n ? n : L"", RegQueryValueExW(k, n, z, t, d, s), t, d, s);
}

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
int g_profileLoad;   // ProfileLoad=1: the frames of the loading screen go through the gameplay profiler too, mode "load"
void __cdecl FrameHook() {
    if (g_profileLoad && g_phase) {
        BYTE *manager = *reinterpret_cast<BYTE **>(0xad75e4);
        play::BeforeLoadFrame(manager ? *reinterpret_cast<IDirect3DDevice9 **>(manager + 0x20) : nullptr);
    }
    double t = NowMs(); reinterpret_cast<void(__cdecl *)()>(g_frameTramp)(); g_n.frameMs += NowMs() - t; ++g_n.frames;
    if (g_profileLoad && g_phase) play::AfterLoadFrame(float(NowMs() - t));
}

// ---------------------------------------------------------------- sampler

struct Sample { DWORD phase, eip, caller; };
std::vector<Sample> g_samples;
DWORD WINAPI Sampler(void *) {
    timeBeginPeriod(1);  // only with Sample=1: it also makes the game's own Sleep(5) shorter
    for (;;) {
        Sleep(1);
        if (play::sampling && !g_phase || g_profileLoad && g_phase) play::TakeSample();
        if (!g_sample || !g_sampling) continue;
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
    play::mainThread = g_main;
    if (g_sample || g_profileLoad || !play::modes.empty()) { g_samples.reserve(g_sample ? 400000 : 1); play::stacks.reserve(120000); CreateThread(nullptr, 0, Sampler, nullptr, 0, nullptr); }
    return 0;
}

int Phase(LONG id, const char *name, DWORD fn, void *a, void *b, const char *unit) {
    LONG old = g_phase;
    std::string u = unit ? unit : "-";
    Event((std::string(name) + "_begin").c_str(), u.c_str());
    g_phase = id; g_sampling = true;
    play::unitName = "load:" + u; play::unitNo = 100 + static_cast<DWORD>(id);
    int r = reinterpret_cast<Fn2>(fn)(a, b);
    if (g_profileLoad && !old) play::WriteLoad();
    g_phase = old; g_sampling = old != 0; play::unitNo = 100 + static_cast<DWORD>(old);
    Event((std::string(name) + "_end").c_str(), u.c_str());
    return r;
}
// SettleMs: loading-screen frames before the first load. The bench skips the logos and the menu, so the first load would
// start within a second of the change to full screen, where the game now and then hangs in Present, with or without the plugin.
// Settling did not make these hangs go away; it only keeps the start of the first timed load clear of the mode change.
int g_settleMs;
int __cdecl LoadHook(void *a, void *b) {
    for (double end = NowMs() + g_settleMs; NowMs() < end; Sleep(5)) reinterpret_cast<void(__cdecl *)()>(g_frameTramp)();
    g_settleMs = 0;
    g_requests.clear(); return Phase(1, "load", 0x5de2b0, a, b, static_cast<char *>(a)); }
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
    // The scene settles for HoldFrames, then the profiler has it.
    bool profile = !play::modes.empty() && g_playFrames >= static_cast<unsigned>(g_holdFrames);
    if (profile) {
        play::unitName = g_units.empty() ? "-" : g_units[g_unit]; play::unitNo = static_cast<DWORD>(g_unit);
        BYTE *manager = *reinterpret_cast<BYTE **>(0xad75e4);
        play::BeforeFrame(manager ? *reinterpret_cast<IDirect3DDevice9 **>(manager + 0x20) : nullptr);
    }
    reinterpret_cast<void(__cdecl *)(void *)>(0x5dffe0)(ctx);
    if (profile) { if (!play::AfterFrame()) return; }
    else if (++g_playFrames >= static_cast<unsigned>(g_holdFrames) && !play::modes.empty()) return;
    if (!profile && g_playFrames < static_cast<unsigned>(g_holdFrames) || g_units.empty()) return;
    if (!profile) fprintf(g_log, "FPS %u frames in %.1f ms\n", g_playFrames, NowMs() - g_playFrom);
    if (++g_unit >= g_units.size()) {
        Event("end", "-");
        if (!play::modes.empty() || g_profileLoad) play::Finish();
        for (const Sample &s : g_samples) fprintf(g_log, "S %lu %lx %lx\n", s.phase, s.eip, s.caller);
        fclose(g_log);
        TerminateProcess(GetCurrentProcess(), 0);
    }
    g_playFrames = 0;
    Event("ask", g_units[g_unit].c_str());
    if (g_units[g_unit] == "@reload") *reinterpret_cast<DWORD *>(static_cast<BYTE *>(ctx) + 0x30) |= 0x80000;
    else reinterpret_cast<void(__cdecl *)(const char *, char)>(0x5dfb20)(g_units[g_unit].c_str(), 1);
}

typedef void(__cdecl *CtxFn)(void *);
void __cdecl UpdateFrameHook(void *c) { double t = NowMs(); reinterpret_cast<CtxFn>(0x5dfbe0)(c); play::cur.update += float(NowMs() - t); }
void __cdecl RenderFrameHook(void *c) { double t = NowMs(); reinterpret_cast<CtxFn>(0x5da1c0)(c); play::cur.render += float(NowMs() - t); }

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

// The two import slots are found by their content: they hold the address of the function.
void HookRegistryReads() {
    HMODULE m = GetModuleHandleA("advapi32");
    DWORD a = reinterpret_cast<DWORD>(GetProcAddress(m, "RegQueryValueExA")), w = reinterpret_cast<DWORD>(GetProcAddress(m, "RegQueryValueExW"));
    int n = 0;
    for (DWORD s = 0x83e000; s < 0x83e030; s += 4) {
        DWORD v = *reinterpret_cast<DWORD *>(s);
        if (v == a) { Slot(s, RegQueryAHook); ++n; }
        else if (v == w) { Slot(s, RegQueryWHook); ++n; }
    }
    if (n != 2) fprintf(g_log, "ERROR registry slots %d\n", n);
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
    GetPrivateProfileStringA("Bench", "Play", "", buf, sizeof(buf), ini.c_str());
    for (char *m = strtok(buf, ", "); m; m = strtok(nullptr, ", ")) play::modes.push_back(m);
    play::framesPerMode = GetPrivateProfileIntA("Bench", "PlayFrames", 200, ini.c_str());
    play::rounds = GetPrivateProfileIntA("Bench", "PlayRounds", 3, ini.c_str());
    g_profileLoad = GetPrivateProfileIntA("Bench", "ProfileLoad", 0, ini.c_str());
    g_settleMs = GetPrivateProfileIntA("Bench", "SettleMs", 0, ini.c_str());
    play::perDraw = g_profileLoad == 2;
    play::skipWarm = GetPrivateProfileIntA("Bench", "SkipWarm", 0, ini.c_str()) != 0;
    play::log = g_log; play::Now = NowMs;
    GetPrivateProfileStringA("Bench", "Reg", "", buf, sizeof(buf), ini.c_str());
    for (char *m = strtok(buf, ", "); m; m = strtok(nullptr, ", ")) if (char *c = strchr(m, ':')) g_reg[std::wstring(m, c)] = strtoul(c + 1, nullptr, 0);
    LARGE_INTEGER f, t; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t);
    g_msPerTick = 1000.0 / f.QuadPart;
    FILETIME c, x, now; GetProcessTimes(GetCurrentProcess(), &c, &x, &x, &x); GetSystemTimePreciseAsFileTime(&now);
    ULARGE_INTEGER a = {{c.dwLowDateTime, c.dwHighDateTime}}, b = {{now.dwLowDateTime, now.dwHighDateTime}};
    g_startMs = t.QuadPart * g_msPerTick - (b.QuadPart - a.QuadPart) / 1e4;

    Slot(0x83e0c4, CreateFileWHook); Slot(0x83e0cc, DeleteFileWHook); Slot(0x83e0d0, FindFirstFileWHook);
    Slot(0x83e0e8, CopyFileWHook); Slot(0x83e0ec, SetFileAttributesWHook); Slot(0x83e0f0, CreateDirectoryWHook);
    Slot(0x83e04c, GetFileAttributesWHook); Slot(0x83e000, RegSetValueExAHook); Slot(0x83e018, RegSetValueExWHook);
    if (!g_reg.empty()) HookRegistryReads();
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
    CallTo(0x5e0000, 0x5dfbe0, UpdateFrameHook); CallTo(0x5e000e, 0x5da1c0, RenderFrameHook);
    Event("attach", "-");
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) Install(module);
    return TRUE;
}
