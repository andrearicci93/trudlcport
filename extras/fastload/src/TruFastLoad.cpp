// TruFastLoad.asi 0.2 - loading without the waits. Extra `fastload` (qol, off by default), sites in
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
// ShaderWarmup=1: for every pixel shader a level brings along, the game draws one tiny triangle per combination of its
// boolean constants (0x524df0: 128 bits, about 10 combinations per shader), so that the driver compiles it before it is
// needed. The driver does compile each combination on its own (about 18 ms on the test PC, one thread), and of 3157
// combinations of two levels only 163 were ever drawn with. The plugin notes which combinations the draw calls really
// use (TruFastLoad.shaders, by the shader id in the game's data) and warms only those. A shader it meets for the first
// time gets the combinations that nearly all shaders use (kCommon); from the second load on only what was drawn. A combination left out is compiled when it is first
// drawn, as the game already does with shaders outside its list, and is known from then on. During a loading screen
// up to 8 shaders are done per frame instead of one. The picture does not depend on any of this.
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

const char kVersion[] = "0.2";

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

// ShaderWarmup=1: the call of the warm-up (ecx = pixel shader) in the render frame, the routine, and the getter of a shader
const DWORD kWarmCall = 0x005097e3;
const BYTE kWarmCallBytes[5] = {0xe8, 0x08, 0xb6, 0x01, 0x00};
const DWORD kWarm = 0x00524df0;
const BYTE kWarmBytes[8] = {0x83, 0xec, 0x18, 0xa1, 0xe4, 0x75, 0xad, 0x00};
const DWORD kVariants = 0x00524da0;
const BYTE kVariantsBytes[8] = {0x56, 0x8b, 0x74, 0x24, 0x0c, 0x8b, 0x06, 0x33};
const DWORD kShader = 0x005260e0;
const BYTE kShaderBytes[8] = {0x56, 0x8b, 0xf1, 0x8b, 0x46, 0x14, 0x57, 0x8b};
// mov reg, [reg + 0x148 or 0x144] (DrawIndexedPrimitive, DrawPrimitive) in front of the draw calls of the scene
const Load kDraws[] = {
    {0x0050375f, {0x8b, 0x88, 0x48, 0x01, 0x00, 0x00}}, {0x00503853, {0x8b, 0x80, 0x48, 0x01, 0x00, 0x00}},
    {0x00503891, {0x8b, 0x8b, 0x44, 0x01, 0x00, 0x00}}, {0x005038e9, {0x8b, 0x8b, 0x44, 0x01, 0x00, 0x00}},
    {0x0050efed, {0x8b, 0x8b, 0x48, 0x01, 0x00, 0x00}}, {0x0050f06e, {0x8b, 0x8b, 0x48, 0x01, 0x00, 0x00}},
    {0x0050f0c8, {0x8b, 0x83, 0x48, 0x01, 0x00, 0x00}}, {0x00511188, {0x8b, 0x88, 0x48, 0x01, 0x00, 0x00}},
    {0x0051120b, {0x8b, 0x88, 0x48, 0x01, 0x00, 0x00}},
};
const DWORD kDeviceManager = 0x00ad75e4, kRenderer = 0x00a1407c;
const int kStateCache = 0x284 / 4;                        // device manager -> state cache
const int kStateShader = 0x20 / 4, kStateBools = 0x4b0 / 4, kStateTable = 0x600;  // in the state cache
const int kPending = 0x11600 / 4, kPendingList = 0x11608 / 4;  // in the renderer: shaders still to be warmed
const DWORD kCommon[4] = {1u << 0x00 | 1u << 0x01 | 1u << 0x08 | 1u << 0x09, 1u << (0x39 - 0x20), 1u << (0x40 - 0x40) | 1u << (0x48 - 0x40), 0};
const int kWarmPerFrame = 8;

const int kStatus = 0x18 / 4, kUpdate = 0x1c / 4;  // file system vtable
const int kBusy = 1;

char g_logPath[MAX_PATH], g_listPath[MAX_PATH];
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
bool g_loading;

// -------- shader combinations in use: shader id -> 128 bits, open addressing, main thread only
struct Used { DWORD id, bits[4]; };
const int kSlots = 16384;
Used g_used[kSlots];
int g_usedCount;
bool g_usedChanged;
const DWORD *g_lastShader;
DWORD g_lastBools;

Used *Find(DWORD id, bool add) {
    if (!id) return nullptr;
    for (DWORD i = id * 2654435761u >> 18, n = 0; n < kSlots; ++n, i = (i + 1) % kSlots) {
        if (g_used[i].id == id) return &g_used[i];
        if (g_used[i].id) continue;
        if (!add || g_usedCount >= kSlots * 3 / 4) return nullptr;
        ++g_usedCount;
        g_used[i].id = id;
        return &g_used[i];
    }
    return nullptr;
}
void ReadUsed() {
    FILE *f = fopen(g_listPath, "r");
    if (!f) return;
    char line[128];
    Used u;
    while (fgets(line, sizeof(line), f))
        if (sscanf(line, "%lx %lx %lx %lx %lx", &u.id, &u.bits[0], &u.bits[1], &u.bits[2], &u.bits[3]) == 5)
            if (Used *e = Find(u.id, true)) for (int i = 0; i < 4; ++i) e->bits[i] |= u.bits[i];
    fclose(f);
}
void WriteUsed() {  // to a new file first: a crash in between cannot damage the list
    if (!g_usedChanged) return;
    g_usedChanged = false;
    char temp[MAX_PATH + 4];
    sprintf_s(temp, "%s.new", g_listPath);
    FILE *f = fopen(temp, "w");
    if (!f) return;
    fputs("; TruFastLoad: shader id and the combinations of its boolean constants seen in use. Delete to start again.\n", f);
    for (const Used &u : g_used)
        if (u.id) fprintf(f, "%08lx %08lx %08lx %08lx %08lx\n", u.id, u.bits[0], u.bits[1], u.bits[2], u.bits[3]);
    if (fclose(f) == 0) MoveFileExA(temp, g_listPath, MOVEFILE_REPLACE_EXISTING);
}

DWORD *StateCache() {
    DWORD *manager = *reinterpret_cast<DWORD **>(kDeviceManager);
    return manager ? reinterpret_cast<DWORD *>(manager[kStateCache]) : nullptr;
}
// In front of every draw call of the scene.
void __cdecl NoteDraw() {
    const DWORD *state = StateCache();
    if (!state) return;
    const DWORD *shader = reinterpret_cast<const DWORD *>(state[kStateShader]);
    const DWORD bools = state[kStateBools];
    if ((shader == g_lastShader && bools == g_lastBools) || !shader || bools > 127) return;
    g_lastShader = shader;
    g_lastBools = bools;
    const DWORD *description = reinterpret_cast<const DWORD *>(shader[0x10 / 4]);
    Used *u = description ? Find(description[0], true) : nullptr;
    if (!u || u->bits[bools >> 5] & 1u << (bools & 31)) return;
    u->bits[bools >> 5] |= 1u << (bools & 31);
    g_usedChanged = true;
}

typedef void(__fastcall *WarmFn)(void *shader, void *edx, void *a, void *b);
void WarmOne(void *shader, void *a, void *b) {
    DWORD *state = StateCache(), *description = shader ? *reinterpret_cast<DWORD **>(static_cast<BYTE *>(shader) + 0x10) : nullptr;
    if (!state || !description) return reinterpret_cast<WarmFn>(kWarm)(shader, nullptr, a, b);
    DWORD key[2] = {description[0], 0}, *found[2] = {};
    typedef void(__fastcall * VariantsFn)(void *table, void *edx, DWORD **out, DWORD *key);
    reinterpret_cast<VariantsFn>(kVariants)(reinterpret_cast<BYTE *>(state) + kStateTable, nullptr, found, key);
    if (!found[0]) return;  // the routine would do nothing
    DWORD *bits = found[0] + 0x10 / 4, all[4], some = 0;
    const Used *known = Find(description[0], false);
    memcpy(all, bits, sizeof(all));
    for (int i = 0; i < 4; ++i) some |= bits[i] = all[i] & (known ? known->bits[i] : kCommon[i]);
    if (!some && !known) memcpy(bits, all, sizeof(all));  // none of the usual ones: all, as the game does
    reinterpret_cast<WarmFn>(kWarm)(shader, nullptr, a, b);
    memcpy(bits, all, sizeof(all));
    if (!known && Find(description[0], true)) g_usedChanged = true;  // met: next time only what was drawn by then
}
// The game warms the last shader of its list here, then takes it off the list.
void __fastcall Warm(void *shader, void *, void *a, void *b) {
    WarmOne(shader, a, b);
    if (!g_loading) return;
    DWORD *renderer = *reinterpret_cast<DWORD **>(kRenderer);
    for (int i = 1; i < kWarmPerFrame && renderer[kPending] > 1; ++i) {
        const DWORD *entry = reinterpret_cast<const DWORD *>(renderer[kPendingList]) + (--renderer[kPending] - 1) * 2;
        typedef void *(__fastcall * ShaderFn)(void *owner, void *edx, DWORD index);
        WarmOne(reinterpret_cast<ShaderFn>(kShader)(reinterpret_cast<void *>(entry[0]), nullptr, entry[1]), a, b);
    }
}

bool Step() {  // one Update; true while there is work
    void *fs = reinterpret_cast<void *(__cdecl *)()>(kFileSystem)();
    if (!fs) return false;
    Method *vtable = *reinterpret_cast<Method **>(fs);
    vtable[kUpdate](fs, nullptr);
    return vtable[kStatus](fs, nullptr) == kBusy;
}

// Hands the work collected so far to the GPU (an event query that is not waited for). The loop below creates in one frame
// what the game spreads over many. Without this, about one start in four hung on the test PC (AMD driver 31.0.21924): the
// next Present waited for a GPU signal that never came.
const double kFlushMs = 5.0;
void Flush() {
    DWORD *manager = *reinterpret_cast<DWORD **>(kDeviceManager);
    void **device = manager && manager[0x10 / 4] == 0 ? reinterpret_cast<void **>(manager[0x20 / 4]) : nullptr;
    if (!device) return;
    typedef HRESULT(__stdcall * CreateQueryFn)(void *, DWORD type, void ***query);
    void **query = nullptr;
    if (FAILED(reinterpret_cast<CreateQueryFn>((*reinterpret_cast<void ***>(device))[118])(device, 8, &query)) || !query) return;  // D3DQUERYTYPE_EVENT
    void **table = *reinterpret_cast<void ***>(query);
    reinterpret_cast<HRESULT(__stdcall *)(void *, DWORD)>(table[6])(query, 1);  // Issue, D3DISSUE_END
    BOOL done;
    reinterpret_cast<HRESULT(__stdcall *)(void *, void *, DWORD, DWORD)>(table[7])(query, &done, sizeof(done), 1);  // GetData, D3DGETDATA_FLUSH
    reinterpret_cast<ULONG(__stdcall *)(void *)>(table[2])(query);
}

void __cdecl LoadingFrame() {
    LONGLONG end = g_lastFrame + static_cast<LONGLONG>(g_frameMs * g_ticksPerMs), now = Ticks();
    if (now >= end) end = now + static_cast<LONGLONG>(g_frameMs * g_ticksPerMs);  // first frame of a loop
    LONGLONG flush = now + static_cast<LONGLONG>(kFlushMs * g_ticksPerMs);
    while (Step() && Ticks() < end) {
        SwitchToThread();
        if (Ticks() > flush) { Flush(); flush = Ticks() + static_cast<LONGLONG>(kFlushMs * g_ticksPerMs); }
    }
    Flush();
    g_loading = true;
    g_lastShader = nullptr;  // shaders come and go during a load: an address may be used again
    reinterpret_cast<void(__cdecl *)()>(kFrame)();
    g_loading = false;
    g_lastFrame = Ticks();
    WriteUsed();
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

// mov reg, [reg + x] (6 bytes) -> call to: pushfd; pushad; call NoteDraw; popad; popfd; the same mov; ret
void HookDraw(BYTE *stub, const Load &site) {
    const BYTE head[] = {0x9c, 0x60, 0xe8}, tail[] = {0x61, 0x9d};
    memcpy(stub, head, 3);
    DWORD to = reinterpret_cast<DWORD>(&NoteDraw) - reinterpret_cast<DWORD>(stub + 7);
    memcpy(stub + 3, &to, 4);
    memcpy(stub + 7, tail, 2);
    memcpy(stub + 9, site.bytes, 6);
    stub[15] = 0xc3;
    BYTE jump[8] = {0xe8, 0, 0, 0, 0, 0x90};
    to = reinterpret_cast<DWORD>(stub) - (site.va + 5);
    memcpy(jump + 1, &to, 4);
    DWORD old = 0, tmp = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(site.va), 6, PAGE_EXECUTE_READWRITE, &old)) return;
    memcpy(reinterpret_cast<void *>(site.va), jump, 6);
    VirtualProtect(reinterpret_cast<void *>(site.va), 6, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(site.va), 6);
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, sizeof(ini));
    if (n < 5 || n >= sizeof(ini)) return;
    memcpy(g_logPath, ini, n + 1);
    memcpy(g_logPath + n - 4, ".log", 5);
    if (n + 4 < sizeof(g_listPath)) { memcpy(g_listPath, ini, n + 1); memcpy(g_listPath + n - 4, ".shaders", 9); }
    memcpy(ini + n - 4, ".ini", 5);
    remove(g_logPath);

    auto option = [&](const char *key, int fallback) { return GetPrivateProfileIntA("FastLoad", key, fallback, ini) != 0; };
    const bool enabled = option("Enabled", 0);
    const bool pump = enabled && option("NoFramePacing", 1), inflate = enabled && option("FastInflate", 1);
    const bool warm = enabled && option("ShaderWarmup", 1);
    const bool noWait = enabled && option("SkipMinimumWait", 0), allCores = enabled && option("AllCores", 0);
    int ms = static_cast<int>(GetPrivateProfileIntA("FastLoad", "FrameMs", 33, ini));
    g_frameMs = ms < 1 ? 1 : (ms > 250 ? 250 : ms);
    Log("TruFastLoad %s - Enabled %d, NoFramePacing %d, FrameMs %d, FastInflate %d, ShaderWarmup %d, SkipMinimumWait %d, AllCores %d",
        kVersion, enabled, pump, static_cast<int>(g_frameMs), inflate, warm, noWait, allCores);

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
    if (warm) {
        if (!Holds(kWarmCall, kWarmCallBytes, sizeof(kWarmCallBytes)) || !Holds(kWarm, kWarmBytes, sizeof(kWarmBytes)) ||
            !Holds(kVariants, kVariantsBytes, sizeof(kVariantsBytes)) || !Holds(kShader, kShaderBytes, sizeof(kShaderBytes))) return;
        for (const Load &l : kDraws) if (!Holds(l.va, l.bytes, sizeof(l.bytes))) return;
    }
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
    BYTE *stubs = warm ? static_cast<BYTE *>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE)) : nullptr;
    if (stubs) {
        ReadUsed();
        for (const Load &l : kDraws) { HookDraw(stubs, l); stubs += 16; }
        Write(kWarmCall + 1, reinterpret_cast<DWORD>(&Warm) - (kWarmCall + 5));
        Log("on: shaders are prepared for the combinations in use, %d shaders known", g_usedCount);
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
    } else if (reason == DLL_PROCESS_DETACH) {
        WriteUsed();
    }
    return TRUE;
}
