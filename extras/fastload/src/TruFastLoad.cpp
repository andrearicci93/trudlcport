// TruFastLoad.asi 0.1 - loading without the waits. Extra `fastload` (qol, off by default), sites in
// extras/fastload/extra.json, gate tools/extras_check.py.
//
// Why loading is slow: every loading loop of the game (level load, objects, reload after death, stream portals) does
//     Sleep(5); draw and present one loading-screen frame (0x5dddf0, waits for the display); one file system Update
// and one Update advances a small state machine by one step: at most one ReadFile of 512 KB in flight, and one 1 MB
// batch of zlib blocks. So the display paces the disk: about 20 steps are needed for 10 MB, at 60 (or fewer) steps a
// second. Disk and CPU are idle for more than 90 % of the time (extras/fastload/bench).
//
// The plugin leaves all of the engine's own code in charge of reading, inflating and resolving. It only
//   - repeats the same Update for up to FrameMs between two loading-screen frames, until the queue is empty, and
//   - drops the Sleep(5) of these loops.
// When the queue is empty the loops run frame by frame as before, because the end of a load also waits for work that
// is done once per frame (shaders still to be created, stream groups).
//
// FastInflate=1: the worker threads unpack the zlib blocks with libdeflate (src/libdeflate, MIT) instead of the zlib of
// 2008 in the exe. A block it does not accept goes to the game's own code (0x554ec0).
//
// SkipMinimumWait=1: the first level load after the game starts lasts at least 15 s and a reload after death at least
// 3 s, whatever the loading itself takes (0x5de211, 0x5de6e2). This removes both minimums.
//
// AllCores=1: the game ties its main thread to the first CPU core (0x47a0c9), where it competes with a worker thread
// and with the drivers. This leaves the choice of the core to Windows.
//
// Every byte is compared before anything is written; one difference and the plugin writes nothing.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "libdeflate/libdeflate.h"

namespace {

const char kVersion[] = "0.1";

// calls of the loading-screen frame, one per loading loop
struct Call { DWORD va; BYTE bytes[5]; };
const Call kFrameCalls[] = {
    {0x005d28ee, {0xe8, 0xfd, 0xb4, 0x00, 0x00}},  // wait for one DRM
    {0x005ddff4, {0xe8, 0xf7, 0xfd, 0xff, 0xff}},  // level load, first part
    {0x005de146, {0xe8, 0xa5, 0xfc, 0xff, 0xff}},  // level load, the unit
    {0x005de22c, {0xe8, 0xbf, 0xfb, 0xff, 0xff}},  // level load, stream groups and shaders
    {0x005de45e, {0xe8, 0x8d, 0xf9, 0xff, 0xff}},  // reload, stream groups and shaders
    {0x005de6ed, {0xe8, 0xfe, 0xf6, 0xff, 0xff}},  // reload after death
};
// mov reg, [0x83e104] (Sleep) at the head of the same loops; the operand (4 bytes at +2) is the one written
struct Load { DWORD va; BYTE bytes[6]; };
const Load kSleepLoads[] = {
    {0x005d28a8, {0x8b, 0x1d, 0x04, 0xe1, 0x83, 0x00}}, {0x005d2bab, {0x8b, 0x1d, 0x04, 0xe1, 0x83, 0x00}},
    {0x005ddf90, {0x8b, 0x3d, 0x04, 0xe1, 0x83, 0x00}}, {0x005de137, {0x8b, 0x3d, 0x04, 0xe1, 0x83, 0x00}},
    {0x005de423, {0x8b, 0x35, 0x04, 0xe1, 0x83, 0x00}}, {0x005de6b7, {0x8b, 0x1d, 0x04, 0xe1, 0x83, 0x00}},
};
// guards (read only): the loading-screen frame and the getter of the file system
const DWORD kFrame = 0x005dddf0;
const BYTE kFrameBytes[7] = {0x51, 0xdb, 0x05, 0x44, 0xbf, 0x8a, 0x00};
const DWORD kFileSystem = 0x00472b50;
const BYTE kFileSystemBytes[6] = {0xa1, 0x78, 0xe2, 0x9c, 0x00, 0xc3};

// SkipMinimumWait=1: cmp eax, 15000; jae out / cmp eax, 3000; jae out - the immediate becomes 0
const DWORD kFirstLoadWait = 0x005de211;
const BYTE kFirstLoadWaitBytes[7] = {0x3d, 0x98, 0x3a, 0x00, 0x00, 0x73, 0x1b};
const DWORD kReloadWait = 0x005de6e2;
const BYTE kReloadWaitBytes[7] = {0x3d, 0xb8, 0x0b, 0x00, 0x00, 0x73, 0x0b};

// FastInflate=1: the call of the inflate routine (ecx = job) in the inflate job
const DWORD kInflateCall = 0x00554f9b;
const BYTE kInflateCallBytes[5] = {0xe8, 0x20, 0xff, 0xff, 0xff};
const DWORD kInflate = 0x00554ec0;
const BYTE kInflateBytes[10] = {0xb8, 0x54, 0xa5, 0x00, 0x00, 0xe8, 0x16, 0xf2, 0x2b, 0x00};
// inflate job: the fields 0x554ec0 reads
const int kJobInSize = 0x08 / 4, kJobOutSize = 0x10 / 4, kJobIn = 0xdc / 4, kJobOut = 0x1d4 / 4;

// AllCores=1: call [0x83e078] (SetThreadAffinityMask) in WinMain, mask 1
const DWORD kAffinity = 0x0047a0c9;
const BYTE kAffinityBytes[6] = {0xff, 0x15, 0x78, 0xe0, 0x83, 0x00};

const int kStatus = 0x18 / 4, kUpdate = 0x1c / 4;  // file system vtable
const int kBusy = 1;

char g_logPath[MAX_PATH];
double g_ticksPerMs;
LONGLONG g_lastFrame;
double g_frameMs = 33.0;
volatile LONG g_refused;  // blocks libdeflate did not accept

void Log(const char *fmt, ...) {
    FILE *f = g_logPath[0] ? fopen(g_logPath, "a") : nullptr;
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

LONGLONG Ticks() {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}

// ---------------------------------------------------------------- hooks

typedef int(__fastcall *Method)(void *self, void *edx);

bool Step() {  // one Update; true while there is work
    void *fs = reinterpret_cast<void *(__cdecl *)()>(kFileSystem)();
    if (!fs) return false;
    Method *vtable = *reinterpret_cast<Method **>(fs);
    vtable[kUpdate](fs, nullptr);
    return vtable[kStatus](fs, nullptr) == kBusy;
}

void __cdecl LoadingFrame() {
    LONGLONG end = g_lastFrame + static_cast<LONGLONG>(g_frameMs * g_ticksPerMs), now = Ticks();
    if (now >= end) end = now + static_cast<LONGLONG>(g_frameMs * g_ticksPerMs);  // first frame of a loop
    while (Step() && Ticks() < end) SwitchToThread();
    reinterpret_cast<void(__cdecl *)()>(kFrame)();
    g_lastFrame = Ticks();
}

VOID WINAPI NoSleep(DWORD) { SwitchToThread(); }
void(WINAPI *const g_noSleep)(DWORD) = NoSleep;

void __fastcall InflateBlock(void *const *job) {  // on the worker threads, and on the main thread when it helps out
    static thread_local libdeflate_decompressor *decompressor;
    if (!decompressor) decompressor = libdeflate_alloc_decompressor();
    size_t used = 0, made = 0;  // both sizes in the job are rounded up to 16 bytes
    if (decompressor &&
        libdeflate_zlib_decompress_ex(decompressor, job[kJobIn], reinterpret_cast<size_t>(job[kJobInSize]), job[kJobOut],
                                      reinterpret_cast<size_t>(job[kJobOutSize]), &used, &made) == LIBDEFLATE_SUCCESS)
        return;
    InterlockedIncrement(&g_refused);
    reinterpret_cast<void(__fastcall *)(void *const *)>(kInflate)(job);
}

DWORD_PTR WINAPI KeepAffinity(HANDLE, DWORD_PTR) { return 1; }
DWORD_PTR(WINAPI *const g_keepAffinity)(HANDLE, DWORD_PTR) = KeepAffinity;

// ---------------------------------------------------------------- patching

bool Holds(DWORD va, const BYTE *bytes, size_t len) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<void *>(va), &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    if (va + len > reinterpret_cast<DWORD>(mbi.BaseAddress) + mbi.RegionSize) return false;
    if (memcmp(reinterpret_cast<const void *>(va), bytes, len) == 0) return true;
    Log("refused: other bytes at 0x%08lx - nothing changed", va);
    return false;
}

void Write(DWORD va, DWORD value) {
    DWORD old = 0, tmp = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), 4, PAGE_EXECUTE_READWRITE, &old)) {
        Log("cannot write 0x%08lx (%lu)", va, GetLastError());
        return;
    }
    memcpy(reinterpret_cast<void *>(va), &value, 4);
    VirtualProtect(reinterpret_cast<void *>(va), 4, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), 4);
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, sizeof(ini));
    if (n < 5 || n >= sizeof(ini)) return;
    memcpy(g_logPath, ini, n + 1);
    memcpy(g_logPath + n - 4, ".log", 5);
    memcpy(ini + n - 4, ".ini", 5);
    remove(g_logPath);

    auto option = [&](const char *key, int fallback) { return GetPrivateProfileIntA("FastLoad", key, fallback, ini) != 0; };
    const bool enabled = option("Enabled", 0);
    const bool pump = enabled && option("NoFramePacing", 1), inflate = enabled && option("FastInflate", 1);
    const bool noWait = enabled && option("SkipMinimumWait", 0), allCores = enabled && option("AllCores", 0);
    int ms = static_cast<int>(GetPrivateProfileIntA("FastLoad", "FrameMs", 33, ini));
    g_frameMs = ms < 1 ? 1 : (ms > 250 ? 250 : ms);
    Log("TruFastLoad %s - Enabled %d, NoFramePacing %d, FrameMs %d, FastInflate %d, SkipMinimumWait %d, AllCores %d",
        kVersion, enabled, pump, static_cast<int>(g_frameMs), inflate, noWait, allCores);

    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    g_ticksPerMs = static_cast<double>(freq.QuadPart) / 1000.0;

    if (pump) {
        if (!Holds(kFrame, kFrameBytes, sizeof(kFrameBytes))) return;
        if (!Holds(kFileSystem, kFileSystemBytes, sizeof(kFileSystemBytes))) return;
        for (const Call &c : kFrameCalls) if (!Holds(c.va, c.bytes, sizeof(c.bytes))) return;
        for (const Load &l : kSleepLoads) if (!Holds(l.va, l.bytes, sizeof(l.bytes))) return;
    }
    if (noWait && (!Holds(kFirstLoadWait, kFirstLoadWaitBytes, sizeof(kFirstLoadWaitBytes)) ||
                   !Holds(kReloadWait, kReloadWaitBytes, sizeof(kReloadWaitBytes)))) return;
    if (inflate && (!Holds(kInflateCall, kInflateCallBytes, sizeof(kInflateCallBytes)) ||
                    !Holds(kInflate, kInflateBytes, sizeof(kInflateBytes)))) return;
    if (allCores && !Holds(kAffinity, kAffinityBytes, sizeof(kAffinityBytes))) return;

    if (pump) {
        for (const Call &c : kFrameCalls) Write(c.va + 1, reinterpret_cast<DWORD>(&LoadingFrame) - (c.va + 5));
        for (const Load &l : kSleepLoads) Write(l.va + 2, reinterpret_cast<DWORD>(&g_noSleep));
        Log("on: 6 loading loops run the file system for up to %d ms per loading-screen frame", static_cast<int>(g_frameMs));
    }
    if (inflate) {
        Write(kInflateCall + 1, reinterpret_cast<DWORD>(&InflateBlock) - (kInflateCall + 5));
        Log("on: libdeflate %s unpacks the blocks", LIBDEFLATE_VERSION_STRING);
    }
    if (noWait) {
        Write(kFirstLoadWait + 1, 0);
        Write(kReloadWait + 1, 0);
        Log("on: no minimum duration (15 s first load, 3 s reload)");
    }
    if (allCores) {
        Write(kAffinity + 2, reinterpret_cast<DWORD>(&g_keepAffinity));
        Log("on: the main thread may use every core");
    }
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
