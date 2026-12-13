// TruQoL.asi 0.1.0 (minimal) - two player options for the PC tru.exe (Steam v1.1 Steamless output, image base
// 0x400000; the GOG exe normalised to it): a frame limiter and the CPU thread cap against the start-up crash on PCs with
// more than 31 logical CPUs. A minimal line cut from TruQoL 0.1.8 (the full plugin, src/asi/TruQoL in the fork): only
// these two features, and each hook is written only when its feature is on - nothing else in tru.exe is read or written
// (no FOV, camera shake, intro skip, fixes or diagnosis code). Options: TruQoL.ini next to tru.exe, read once at the
// start. Log: TruQoL.log next to tru.exe, one line per feature (installed / off / why). Site list (address, original
// bytes, new bytes, condition): extras/qol/extra.json of the trudlcport extras.
//
// 1. [FrameLimit] - the game's frame-time function 0x5da230 (called once per frame by the main-state handlers, e.g.
//    0x5e012e, 0x5dde91, 0x5daab8) reads the microsecond clock 0x597f10 (QueryPerformanceCounter 0x597e90, monotonic
//    sum 0xcdb4d8) at 0x5da247 (running) or 0x5da684 (paused branch, [0xe7f0b4] & 0x10000000), averages the last six
//    deltas (ring 0xe7ee10), clamps to 66 666 us and stores dt = us / 33 333.33 (double 0x855280) to 0xe7f190 / 0xe7f194
//    (1.0 = one 30 fps frame). With Enabled=1 the plugin points the rel32 of both clock calls to ClockStub = wait until
//    the next frame slot, then the game's clock: the game measures the limited frame itself, no D3D hook (no conflict
//    with a d3d9.dll wrapper or another plugin's Present hook). Waiting: a high-resolution waitable timer (Windows 10
//    1803+; else timeBeginPeriod(1) + a normal timer) until SpinUs before the slot, then a short pause loop - no busy
//    core. AutoOff=1: the wait stops by itself when the loaded d3d9.dll / dxgi.dll is DXVK (its tru.exe profile sets
//    d3d9.maxFrameRate = -60; dxvk.conf / DXVK_FRAME_RATE are read) or dxwrapper with LimitPerFrameFPS > 0; checked
//    once, read only, at the first frame after the game has loaded d3d9.dll. Enabled=0: nothing is patched.
// 2. [Startup] ThreadCap - the start-up crash with > 31 logical CPUs: the CPU topology count 0x4a21d0 (called once:
//    WinMain 0x479c80 -> 0x47a0bb -> 0x4a28e0 -> 0x4a2904) asks GetProcessAffinityMask at 0x4a2238 and walks mask =
//    1 << i while mask <= the system mask; the step 0x4a2455 `mov eax, 1; mov ecx, edi; shl eax, cl` shifts modulo 32,
//    so with bit 31 set (>= 32 threads; a 32-bit process sees 0xffffffff) the mask never becomes 0 or exceeds the
//    system mask and 0x4a235d `mov [ebp+edi+0x284], al` writes past a 256-byte stack array (0xc0000409). An unequal
//    process / system mask returns 8 at once (0x4a2244) - why the `start /affinity FFFF` work-around helps. With
//    ThreadCap > 0 the plugin replaces `call [0x83e0a8]` at 0x4a2238 (6 bytes) by `call CappedAffinity; nop`: both
//    masks & ((1 << ThreadCap) - 1), only when the system mask has a bit at or above ThreadCap. Default 8: tested on a
//    36-thread PC, 8 / 16 / 24 start and load, 25 / 26 / 28 / 31 hang at the first load (the worker pool keeps at most
//    20 of 24+ workers alive); more workers gave no faster loading. Early enough: the Ultimate ASI Loader (binkw32.dll)
//    loads the plugins at tru.exe's first GetStartupInfoA call (CRT 0x818255), before WinMain is called at 0x8183b3;
//    this plugin patches in DllMain. After the count WinMain pins the main thread to CPU 0 (0x47a0c9), so the capped
//    mask the count restores at 0x4a2477 has no lasting effect. ThreadCap=0: nothing is patched.
// Every engine address is byte-checked before it is patched; on a mismatch that feature stays off and the log says why.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <ctype.h>

#ifndef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#define CREATE_WAITABLE_TIMER_HIGH_RESOLUTION 0x00000002
#endif

namespace {

const char kVersion[] = "TruQoL 0.1.0 (minimal: FrameLimit + ThreadCap)";
const DWORD kImageBase = 0x00400000;

// ---- 1. frame limiter: the frame-time function 0x5da230 and its two clock reads ----
const DWORD kFrameTimer = 0x005da230;       // guard; holds the running-branch clock call at 0x5da247
const char *const kFrameTimerHex = "83ec0c f705b4f0e70000000010 53 56 57 0f85db030000 55 e8c4dcfbff 8b35c4ede700";
const DWORD kClockCallRun = 0x005da247;     // running: call 0x597f10, then the six-frame average
const DWORD kClockCallPause = 0x005da684;   // paused branch 0x5da621: call 0x597f10
const char *const kClockCallPauseHex = "e887d8fbff 8bc8 2b0d38eee700 8bf2 1b353ceee700";
const DWORD kClock = 0x00597f10;            // u64 microseconds (edx:eax), QueryPerformanceCounter 0x597e90
const char *const kClockHex = "56 e87affffff 8bc8 2b0de0b4cd00 8bf2 1b35e4b4cd00";
const DWORD kFrameStore = 0x005da47c;       // fdiv qword [0x855280] (us -> 30 fps units) ... fst dword [0xe7f190]
const char *const kFrameStoreHex = "dc3580528500 d91d88f1e700 d90588f1e700 d91594f1e700 d91590f1e700";

// ---- 2. start-up: the CPU topology count 0x4a21d0 ----
const DWORD kAffinityCall = 0x004a2238;     // call [0x83e0a8] GetProcessAffinityMask (the only caller in tru.exe)
const char *const kAffinityCallHex = "ff15a8e08300 8b557c 3b5578 7407 b008";
const DWORD kAffinityArgs = 0x004a2215;     // lea eax, [ebp+0x78] (system mask); ...; lea ecx, [ebp+0x7c] (process)
const char *const kAffinityArgsHex = "8d4578 894d60 50 8d4d7c 33ff 51";
const DWORD kAffinityIat = 0x0083e0a8;      // import slot GetProcessAffinityMask (read at run time, never written)
const DWORD kCpuLoopStep = 0x004a2455;      // mov eax, 1; mov ecx, edi; shl eax, cl (modulo 32 = the bug)
const char *const kCpuLoopStepHex = "b801000000 8bcf d3e0 897d64 85c0 894554 0f8504feffff";
const DWORD kCpuOverflow = 0x004a235d;      // mov [ebp+edi+0x284], al (256-byte array)
const char *const kCpuOverflowHex = "88843d84020000";
const DWORD kCpuCountCall = 0x0047a0bb;     // WinMain 0x479c80 -> 0x4a28e0; then SetThreadAffinityMask(thread, 1)
const char *const kCpuCountCallHex = "e820880200 6a01 ff1584e08300 50 ff1578e08300";

// ---- options (TruQoL.ini, read once at the start) ----
int g_enabled = 1, g_logLevel = 1;
int g_limitEnabled = 1, g_maxFps = 60, g_autoOff = 1, g_spinUs = 0;
int g_threadCap = 8;

char g_logPath[MAX_PATH], g_dir[MAX_PATH];
CRITICAL_SECTION g_logLock;
bool g_sessionWritten = false;

// "YYYY-MM-DD HH:MM:SS.mmm " (with the trailing space); returns the length (< 0 = cut)
int LogStamp(char *out, size_t size) {
    SYSTEMTIME t;
    GetLocalTime(&t);
    return _snprintf_s(out, size, _TRUNCATE, "%04d-%02d-%02d %02d:%02d:%02d.%03d ", t.wYear, t.wMonth, t.wDay, t.wHour,
                       t.wMinute, t.wSecond, t.wMilliseconds);
}

// once per process, before the first line: "=== <date time> TruQoL 0.1.0 session start (pid N) ==="
void LogSessionStart(FILE *f) {
    if (g_sessionWritten) return;
    g_sessionWritten = true;
    char stamp[32];
    const int n = LogStamp(stamp, sizeof(stamp));
    if (n > 0 && stamp[n - 1] == ' ') stamp[n - 1] = 0;
    fprintf(f, "=== %s TruQoL 0.1.0 session start (pid %lu) ===\n", stamp, GetCurrentProcessId());
}

void Log(int level, const char *fmt, ...) {
    if (level > g_logLevel || !g_logPath[0]) return;
    char line[900];
    const int n = LogStamp(line, sizeof(line));
    if (n <= 0) return;
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf_s(line + n, sizeof(line) - n, _TRUNCATE, fmt, ap);
    va_end(ap);
    EnterCriticalSection(&g_logLock);
    FILE *f = nullptr;
    if (fopen_s(&f, g_logPath, "a") == 0 && f) {
        LogSessionStart(f);
        fputs(line, f);
        fputs("\n", f);
        fclose(f);
    }
    LeaveCriticalSection(&g_logLock);
}

bool BytesAt(DWORD address, const BYTE *expected, size_t length) {
    __try {
        return memcmp(reinterpret_cast<const void *>(address), expected, length) == 0;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool HexBytesAt(DWORD address, const char *hex) {
    BYTE buf[96];
    size_t n = 0;
    for (const char *p = hex; *p && n < sizeof(buf);) {
        if (*p == ' ') {
            ++p;
            continue;
        }
        char two[3] = {p[0], p[1], 0};
        buf[n++] = static_cast<BYTE>(strtoul(two, nullptr, 16));
        p += 2;
    }
    return BytesAt(address, buf, n);
}

bool ReadDword(DWORD address, DWORD *value) {
    __try {
        *value = *reinterpret_cast<const DWORD *>(address);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool WriteCode(DWORD address, const void *bytes, size_t length) {
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(address), length, PAGE_EXECUTE_READWRITE, &old)) {
        Log(0, "VirtualProtect failed (%lu) at 0x%08lx", GetLastError(), address);
        return false;
    }
    memcpy(reinterpret_cast<void *>(address), bytes, length);
    DWORD dummy = 0;
    VirtualProtect(reinterpret_cast<void *>(address), length, old, &dummy);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(address), length);
    return true;
}

// target of the rel32 call at site (0 when the byte there is not E8)
DWORD CallTarget(DWORD site) {
    const BYTE call = 0xe8;
    DWORD rel = 0;
    if (!BytesAt(site, &call, 1) || !ReadDword(site + 1, &rel)) return 0;
    return site + 5 + rel;
}

// rel32 call sites that must all call `game` today; all are pointed to `hook`, or none
bool RedirectCalls(const DWORD *sites, int count, DWORD game, DWORD hook, const char *what) {
    for (int i = 0; i < count; ++i) {
        const DWORD target = CallTarget(sites[i]);
        if (target == game) continue;
        Log(0, "%s: off - the call at 0x%08lx goes to 0x%08lx, not the game's 0x%08lx (another plugin?); nothing patched",
            what, sites[i], target, game);
        return false;
    }
    for (int i = 0; i < count; ++i) {
        const DWORD rel = hook - (sites[i] + 5);
        if (WriteCode(sites[i] + 1, &rel, 4)) continue;
        for (int j = 0; j < i; ++j) {               // put back what was already written
            const DWORD back = game - (sites[j] + 5);
            WriteCode(sites[j] + 1, &back, 4);
        }
        Log(0, "%s: off - patch failed at 0x%08lx; nothing stays patched", what, sites[i]);
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------------------------------------------
// INI
void IniPath(char *out, size_t n) { _snprintf_s(out, n, _TRUNCATE, "%sTruQoL.ini", g_dir); }

int IniInt(const char *section, const char *key, int def, int lo, int hi) {
    char ini[MAX_PATH], v[64];
    IniPath(ini, sizeof(ini));
    GetPrivateProfileStringA(section, key, "", v, sizeof(v), ini);
    if (!v[0]) return def;
    char *end = nullptr;
    const long x = strtol(v, &end, 10);
    while (end && (*end == ' ' || *end == '\t')) ++end;
    if (end && end != v && !*end && x >= lo && x <= hi) return static_cast<int>(x);
    Log(0, "[%s] %s=%s is not a whole number in %d .. %d - %d used", section, key, v, lo, hi, def);
    return def;
}

void ModuleDir(HMODULE m, char *out, size_t n) {
    DWORD len = GetModuleFileNameA(m, out, static_cast<DWORD>(n));
    while (len > 0 && out[len - 1] != '\\' && out[len - 1] != '/') --len;
    out[len] = 0;
}

// ---------------------------------------------------------------------------------------------------------------
// 1. frame limiter
LONGLONG g_qpf = 0, g_period = 0, g_next = 0, g_spinTicks = 0;
HANDLE g_timer = nullptr;
bool g_hiRes = false;
bool g_limitHooked = false;                 // both clock calls go to ClockStub
bool g_otherLimiter = false;                // DetectLimiter: DXVK / dxwrapper limits the frame rate itself
bool g_detectPending = false, g_waitReady = false;
DWORD g_clockFn = kClock;                   // ClockStub jumps here (the game's clock)
// LogLevel 2: a frame-rate line every 10 s
LONGLONG g_statStart = 0, g_statWait = 0;
LONG g_statFrames = 0, g_statLate = 0;

LONGLONG Qpc() {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}

bool ReadableRegion(const MEMORY_BASIC_INFORMATION &mi) {
    const DWORD prot = mi.Protect & 0xff;
    return mi.State == MEM_COMMIT && !(mi.Protect & PAGE_GUARD) && prot != PAGE_NOACCESS && prot != PAGE_EXECUTE;
}

bool RangeHas(const BYTE *start, const BYTE *stop, const char *text, size_t len) {
    const int first = tolower(static_cast<unsigned char>(text[0]));
    __try {
        for (const BYTE *p = start; p + len <= stop; ++p) {
            if (tolower(*p) != first) continue;
            size_t k = 1;
            while (k < len && tolower(p[k]) == tolower(static_cast<unsigned char>(text[k]))) ++k;
            if (k == len) return true;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return false;
}

// case-insensitive search of an ASCII text in the readable pages of a loaded module's image
bool ModuleHas(HMODULE m, const char *text) {
    if (!m) return false;
    const BYTE *base = reinterpret_cast<const BYTE *>(m);
    DWORD size = 0;
    __try {
        const IMAGE_DOS_HEADER *dos = reinterpret_cast<const IMAGE_DOS_HEADER *>(base);
        const IMAGE_NT_HEADERS *nt = reinterpret_cast<const IMAGE_NT_HEADERS *>(base + dos->e_lfanew);
        size = nt->OptionalHeader.SizeOfImage;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    const size_t len = strlen(text);
    for (DWORD off = 0; off < size;) {
        MEMORY_BASIC_INFORMATION mi;
        if (!VirtualQuery(base + off, &mi, sizeof(mi))) break;
        const BYTE *start = reinterpret_cast<const BYTE *>(mi.BaseAddress);
        const BYTE *stop = start + mi.RegionSize;
        if (stop > base + size) stop = base + size;
        if (stop <= start) break;
        if (ReadableRegion(mi) && stop - start >= static_cast<ptrdiff_t>(len) && RangeHas(start, stop, text, len))
            return true;
        off = static_cast<DWORD>(stop - base);
    }
    return false;
}

// the value of `key = value` anywhere in a text file (any section; ';' and '#' start a comment); false = not found
bool FileKey(const char *path, const char *key, char *value, size_t n) {
    FILE *f = nullptr;
    if (fopen_s(&f, path, "r") != 0 || !f) return false;
    char line[512];
    bool found = false;
    const size_t klen = strlen(key);
    while (fgets(line, sizeof(line), f)) {
        char *p = line;
        while (*p == ' ' || *p == '\t') ++p;
        if (_strnicmp(p, key, klen) != 0) continue;
        char *q = p + klen;
        while (*q == ' ' || *q == '\t') ++q;
        if (*q != '=') continue;
        ++q;
        while (*q == ' ' || *q == '\t' || *q == '"') ++q;
        size_t k = 0;
        while (q[k] && q[k] != ';' && q[k] != '#' && q[k] != '"' && q[k] != '\r' && q[k] != '\n' && k + 1 < n) {
            value[k] = q[k];
            ++k;
        }
        while (k > 0 && (value[k - 1] == ' ' || value[k - 1] == '\t')) --k;
        value[k] = 0;
        found = true;                        // the last occurrence wins (as in both readers)
    }
    fclose(f);
    return found;
}

// game thread, every frame: the limiter waits unless AutoOff=1 and another limiter takes over
bool LimitActive() { return g_limitHooked && !(g_autoOff && g_otherLimiter); }

const char *OtherNote() {
    return g_autoOff ? " - AutoOff=1: TruQoL's limiter does not wait"
                     : " - AutoOff=0: TruQoL's limiter waits as well (the lower rate wins)";
}

// DXVK reads DXVK_FRAME_RATE, then d3d9.maxFrameRate of the conf file (DXVK_CONFIG_FILE or dxvk.conf in the game
// folder), else its built-in tru.exe profile: d3d9.maxFrameRate = -60
void DetectDxvk(const char *path) {
    char value[64] = "", conf[MAX_PATH] = "", source[MAX_PATH + 40] = "";
    if (GetEnvironmentVariableA("DXVK_FRAME_RATE", value, sizeof(value)) > 0) {
        strcpy_s(source, sizeof(source), "environment DXVK_FRAME_RATE");
    } else {
        value[0] = 0;
        if (!GetEnvironmentVariableA("DXVK_CONFIG_FILE", conf, sizeof(conf)))
            _snprintf_s(conf, sizeof(conf), _TRUNCATE, "%sdxvk.conf", g_dir);
        if (FileKey(conf, "d3d9.maxFrameRate", value, sizeof(value))) {
            _snprintf_s(source, sizeof(source), _TRUNCATE, "d3d9.maxFrameRate in %s", conf);
        } else {
            strcpy_s(value, sizeof(value), "-60");
            strcpy_s(source, sizeof(source), "DXVK's tru.exe profile (no d3d9.maxFrameRate in dxvk.conf)");
        }
    }
    if (strtol(value, nullptr, 10) == 0) {
        Log(1, "FrameLimit: d3d9.dll is DXVK (%s) with its limiter off (%s = %s) - TruQoL's limiter is the only one "
               "(%d fps)", path, source, value, g_maxFps);
        return;
    }
    g_otherLimiter = true;
    Log(1, "FrameLimit: d3d9.dll is DXVK (%s) and DXVK limits the frame rate itself (%s = %s)%s", path, source, value,
        OtherNote());
}

void DetectDxwrapper(HMODULE dxw, HMODULE d3d9, const char *path) {
    char dir[MAX_PATH], ini[MAX_PATH], value[64] = "";
    ModuleDir(dxw ? dxw : d3d9, dir, sizeof(dir));
    _snprintf_s(ini, sizeof(ini), _TRUNCATE, "%sdxwrapper.ini", dir);
    bool found = FileKey(ini, "LimitPerFrameFPS", value, sizeof(value));
    if (!found) {
        _snprintf_s(ini, sizeof(ini), _TRUNCATE, "%sdxwrapper.ini", g_dir);
        found = FileKey(ini, "LimitPerFrameFPS", value, sizeof(value));
    }
    const long v = found ? strtol(value, nullptr, 10) : 0;
    const char *what = dxw ? "dxwrapper.dll" : path;
    if (v <= 0) {
        Log(1, "FrameLimit: dxwrapper is loaded (%s) without LimitPerFrameFPS > 0 (%s) - TruQoL's limiter is the only "
               "one (%d fps)", what, found ? value : "key not found", g_maxFps);
        return;
    }
    g_otherLimiter = true;
    Log(1, "FrameLimit: dxwrapper is loaded (%s) and limits the frame rate (LimitPerFrameFPS = %ld in %s)%s", what, v,
        ini, OtherNote());
}

// decides once, as soon as d3d9.dll is loaded, whether a known limiter already caps the game (game thread, read only)
void DetectLimiter() {
    HMODULE d3d9 = GetModuleHandleA("d3d9.dll");
    if (!d3d9) return;                       // the game loads d3d9.dll itself (no static import); ask again next frame
    g_detectPending = false;
    char path[MAX_PATH] = "?";
    GetModuleFileNameA(d3d9, path, MAX_PATH);
    HMODULE dxgi = GetModuleHandleA("dxgi.dll");
    HMODULE dxw = GetModuleHandleA("dxwrapper.dll");
    // markers: DXVK's config reader names DXVK_CONFIG_FILE / dxvk.conf in every DXVK dll; dxwrapper names itself
    const bool dxvk = ModuleHas(d3d9, "DXVK_CONFIG_FILE") || ModuleHas(d3d9, "dxvk.conf") ||
                      (dxgi && (ModuleHas(dxgi, "DXVK_CONFIG_FILE") || ModuleHas(dxgi, "dxvk.conf")));
    if (dxvk) {
        DetectDxvk(path);
        return;
    }
    if (dxw || ModuleHas(d3d9, "dxwrapper")) {
        DetectDxwrapper(dxw, d3d9, path);
        return;
    }
    char sys[MAX_PATH] = "", wow[MAX_PATH] = "";
    GetSystemDirectoryA(sys, MAX_PATH);
    const bool system = sys[0] && _strnicmp(path, sys, strlen(sys)) == 0;
    const bool wow64 = GetSystemWow64DirectoryA(wow, MAX_PATH) > 0 && _strnicmp(path, wow, strlen(wow)) == 0;
    Log(1, "FrameLimit: d3d9.dll = %s (%s, no known limiter) - TruQoL's limiter is the only one (%d fps)", path,
        system || wow64 ? "the system's" : "a wrapper", g_maxFps);
}

// the pause-loop share of a wait (SpinUs; 0 = automatic)
int SpinUsNow() { return g_spinUs > 0 ? g_spinUs : (g_hiRes ? 600 : 2000); }

void PrepareWait() {
    g_waitReady = true;
    g_timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
    g_hiRes = g_timer != nullptr;
    if (!g_timer) {
        g_timer = CreateWaitableTimerExW(nullptr, nullptr, 0, TIMER_ALL_ACCESS);
        HMODULE winmm = GetModuleHandleA("winmm.dll");   // tru.exe imports WINMM.dll
        typedef UINT(WINAPI * PeriodFn)(UINT);
        PeriodFn begin = winmm ? reinterpret_cast<PeriodFn>(GetProcAddress(winmm, "timeBeginPeriod")) : nullptr;
        if (begin) begin(1);
    }
    const int spinUs = SpinUsNow();
    g_spinTicks = g_qpf * spinUs / 1000000;
    const char *how = g_hiRes ? "a high-resolution waitable timer"
                              : g_timer ? "timeBeginPeriod(1) + a waitable timer" : "Sleep(1)";
    Log(1, "FrameLimit: waiting with %s, last %d us as a short pause loop", how, spinUs);
}

void SleepUntil(LONGLONG target) {
    for (;;) {
        const LONGLONG left = target - Qpc();
        if (left <= g_spinTicks) break;
        LONGLONG hundredNs = (left - g_spinTicks) * 10000000 / g_qpf;
        if (hundredNs <= 0) break;
        if (hundredNs > 1000000) hundredNs = 1000000;        // never more than 100 ms in one wait
        if (!g_timer) {
            Sleep(1);
            continue;
        }
        LARGE_INTEGER due;
        due.QuadPart = -hundredNs;
        if (SetWaitableTimer(g_timer, &due, 0, nullptr, nullptr, FALSE))
            WaitForSingleObject(g_timer, 200);
        else
            Sleep(1);
    }
    while (Qpc() < target) YieldProcessor();
}

// LogLevel 2: one frame-rate line every 10 s
void FrameStats(LONGLONG now, LONGLONG waited, bool late) {
    if (!g_statStart) g_statStart = now;
    ++g_statFrames;
    g_statWait += waited;
    if (late) ++g_statLate;
    if (now - g_statStart < 10 * g_qpf) return;
    const double secs = static_cast<double>(now - g_statStart) / static_cast<double>(g_qpf);
    const double waitMs = 1000.0 * static_cast<double>(g_statWait) / static_cast<double>(g_qpf) / g_statFrames;
    Log(2, "FrameLimit: %ld frames in %.1f s = %.1f fps, waited %.2f ms per frame, %ld late frame(s)", g_statFrames, secs,
        g_statFrames / secs, waitMs, g_statLate);
    g_statStart = now;
    g_statFrames = g_statLate = 0;
    g_statWait = 0;
}

// game thread, once per frame (ClockStub): the one-time detection, then the wait - only while the limiter is active;
// while it is not, the next active frame starts a new cadence (no wait for a slot of long ago)
extern "C" void __cdecl LimiterWait() {
    if (g_detectPending) DetectLimiter();
    if (!LimitActive()) {
        g_next = 0;
        return;
    }
    if (!g_waitReady) PrepareWait();
    LONGLONG now = Qpc();
    LONGLONG target = g_next;
    if (target && target - now > 2 * g_period) target = now + g_period;   // clock oddity: never wait > 2 frames
    LONGLONG waited = 0;
    if (target && now < target) {
        SleepUntil(target);
        const LONGLONG after = Qpc();
        waited = after - now;
        now = after;
    }
    const bool late = !target || now - target > g_period;
    g_next = late ? now + g_period : target + g_period;   // late by more than a frame: new cadence, no catch-up burst
    if (g_logLevel >= 2) FrameStats(now, waited, late && target);
}

// in place of `call 0x597f10` at 0x5da247 / 0x5da684: wait, then the game's clock (its edx:eax is the result)
__declspec(naked) void ClockStub() {
    __asm {
        call LimiterWait
        jmp dword ptr [g_clockFn]
    }
}

void StartFrameLimit() {
    if (!g_limitEnabled) {
        Log(1, "FrameLimit: off ([FrameLimit] Enabled=0) - nothing patched, the game's own frame rate");
        return;
    }
    if (!HexBytesAt(kFrameTimer, kFrameTimerHex) || !HexBytesAt(kClockCallPause, kClockCallPauseHex) ||
        !HexBytesAt(kClock, kClockHex) || !HexBytesAt(kFrameStore, kFrameStoreHex)) {
        Log(0, "FrameLimit: off - the frame-time function 0x%08lx / clock 0x%08lx do not match this tru.exe; nothing "
               "patched", kFrameTimer, kClock);
        return;
    }
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    g_qpf = f.QuadPart;
    g_period = g_qpf / g_maxFps;
    const DWORD sites[2] = {kClockCallRun, kClockCallPause};
    if (!RedirectCalls(sites, 2, kClock, reinterpret_cast<DWORD>(&ClockStub), "FrameLimit")) return;
    g_limitHooked = true;
    g_detectPending = true;                  // read only, at the first frame after d3d9.dll is loaded
    Log(1, "FrameLimit: installed, %d fps - the clock calls 0x%08lx / 0x%08lx of the frame-time function 0x%08lx wait "
           "for the next frame slot (dt 0xe7f190 = %.3f x 1/30 s); check for other limiters (DXVK / dxwrapper) when "
           "d3d9.dll is loaded, AutoOff=%d", g_maxFps, kClockCallRun, kClockCallPause, kFrameTimer, 30.0 / g_maxFps,
        g_autoOff);
}

// ---------------------------------------------------------------------------------------------------------------
// 2. start-up: thread cap
typedef BOOL(WINAPI *AffinityFn)(HANDLE, PDWORD_PTR, PDWORD_PTR);
volatile LONG g_affinityCalls = 0;

int Bits(DWORD_PTR v) {
    int n = 0;
    for (; v; v &= v - 1) ++n;
    return n;
}

// in place of `call [0x83e0a8]` at 0x4a2238 (stdcall, the same three arguments)
BOOL WINAPI CappedAffinity(HANDLE process, PDWORD_PTR processMask, PDWORD_PTR systemMask) {
    DWORD slot = 0;
    AffinityFn real = ReadDword(kAffinityIat, &slot) && slot ? reinterpret_cast<AffinityFn>(slot)
                                                              : &GetProcessAffinityMask;
    const BOOL ok = real(process, processMask, systemMask);
    const LONG n = InterlockedIncrement(&g_affinityCalls);
    if (!ok || !processMask || !systemMask) {
        Log(0, "Startup ThreadCap: GetProcessAffinityMask failed (%lu) - the game's own answer passed on", GetLastError());
        return ok;
    }
    const DWORD_PTR cap = (static_cast<DWORD_PTR>(1) << g_threadCap) - 1;
    const DWORD_PTR proc = *processMask, sys = *systemMask;
    if (!(sys & ~cap)) {
        Log(1, "Startup ThreadCap: CPU count %ld - system mask 0x%08lx (%d logical CPUs) is within %d - unchanged", n,
            static_cast<DWORD>(sys), Bits(sys), g_threadCap);
        return ok;
    }
    *processMask = proc & cap;
    *systemMask = sys & cap;
    Log(1, "Startup ThreadCap: CPU count %ld - process / system mask 0x%08lx / 0x%08lx (%d logical CPUs) -> 0x%08lx / "
           "0x%08lx (%d): the count loop 0x4a2270 now ends at bit %d instead of running past its stack array%s",
        n, static_cast<DWORD>(proc), static_cast<DWORD>(sys), Bits(sys), static_cast<DWORD>(*processMask),
        static_cast<DWORD>(*systemMask), Bits(*systemMask), g_threadCap,
        *processMask != *systemMask ? " (masks differ, e.g. a start /affinity: the game returns 8 at once, as before)"
                                    : "");
    return ok;
}

void StartThreadCap() {
    if (!g_threadCap) {
        Log(1, "Startup ThreadCap: off (ThreadCap=0) - nothing patched, the game's own CPU count (crashes with more than "
               "31 threads; work-around: start /affinity FFFF)");
        return;
    }
    if (!HexBytesAt(kAffinityCall, kAffinityCallHex) || !HexBytesAt(kAffinityArgs, kAffinityArgsHex) ||
        !HexBytesAt(kCpuLoopStep, kCpuLoopStepHex) || !HexBytesAt(kCpuOverflow, kCpuOverflowHex) ||
        !HexBytesAt(kCpuCountCall, kCpuCountCallHex)) {
        Log(0, "Startup ThreadCap: off - the CPU count 0x%08lx / 0x%08lx does not match this tru.exe (or it already "
               "ran / another plugin patched it); nothing patched", kAffinityCall, kCpuLoopStep);
        return;
    }
    BYTE call[6] = {0xe8, 0, 0, 0, 0, 0x90};
    const DWORD rel = reinterpret_cast<DWORD>(&CappedAffinity) - (kAffinityCall + 5);
    memcpy(call + 1, &rel, 4);
    if (!WriteCode(kAffinityCall, call, sizeof(call))) return;
    Log(1, "Startup ThreadCap: installed, %d - GetProcessAffinityMask call 0x%08lx of the CPU count 0x4a21d0 -> TruQoL "
           "(masks capped only when the PC reports more logical CPUs; the count runs once, in WinMain, after this)",
        g_threadCap, kAffinityCall);
}

// ---------------------------------------------------------------------------------------------------------------
void ReadOptions() {
    g_enabled = IniInt("TruQoL", "Enabled", 1, 0, 1);
    g_logLevel = IniInt("TruQoL", "LogLevel", 1, 0, 2);
    g_limitEnabled = IniInt("FrameLimit", "Enabled", 1, 0, 1);
    g_maxFps = IniInt("FrameLimit", "MaxFps", 60, 20, 500);
    g_autoOff = IniInt("FrameLimit", "AutoOff", 1, 0, 1);
    g_spinUs = IniInt("FrameLimit", "SpinUs", 0, 0, 5000);
    g_threadCap = IniInt("Startup", "ThreadCap", 8, 0, 31);
}

void Start(HMODULE self) {
    ModuleDir(self, g_dir, sizeof(g_dir));
    _snprintf_s(g_logPath, sizeof(g_logPath), _TRUNCATE, "%sTruQoL.log", g_dir);
    ReadOptions();
    Log(1, "%s loaded (enabled %d, log level %d; FrameLimit %d / %d fps / AutoOff %d / SpinUs %d, ThreadCap %d)",
        kVersion, g_enabled, g_logLevel, g_limitEnabled, g_maxFps, g_autoOff, g_spinUs, g_threadCap);
    if (!g_enabled) {
        Log(1, "disabled by TruQoL.ini ([TruQoL] Enabled=0) - nothing patched");
        return;
    }
    const DWORD base = static_cast<DWORD>(reinterpret_cast<DWORD_PTR>(GetModuleHandleA(nullptr)));
    if (base != kImageBase) {
        Log(0, "image base 0x%08lx, expected 0x%08lx - nothing patched", base, kImageBase);
        return;
    }
    StartThreadCap();                        // first: the CPU count runs in WinMain, soon after the plugins are loaded
    StartFrameLimit();
}

}  // namespace

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason != DLL_PROCESS_ATTACH) return TRUE;
    DisableThreadLibraryCalls(instance);
    InitializeCriticalSection(&g_logLock);
    Start(instance);
    return TRUE;
}

extern "C" __declspec(dllexport) const char *TruQoLVersion() {
    return "TruQoL 0.1.0 (minimal: frame limiter at the game's frame clock 0x5da230, CPU thread cap for the start-up "
           "count 0x4a21d0; each hook only when its feature is on; options read once at the start)";
}
