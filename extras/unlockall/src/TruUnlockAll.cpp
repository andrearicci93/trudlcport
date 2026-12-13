// TruUnlockAll.asi 0.1 - every unlockable (outfits; optionally music, movies and image galleries) reads as unlocked,
// without writing anything into the game data, so nothing reaches the save file and removing the plugin restores the
// game exactly. Extra `unlockall` (enhancement), sites in extras/unlockall/extra.json, gate tools/extras_check.py.
//
// The game asks one function whether an unlockable is unlocked: 0x5db8a0(index) (cdecl, bool in al). It reads the
// unlock DTP record (index * 32) and the save block [0xc59264] (game completed bit, reward bits, chapters, collection
// counts). The script natives `unlockable` / `unlockablecostume` / the typed gallery kinds each call it once and
// return or test al. Each of those calls (5 bytes, `call rel32`) becomes `xor eax, eax; inc eax; nop; nop`
// (eax = 1, the caller's `add esp, 4` still pops the pushed argument). Writing the unlock bits instead would be saved
// for good (live block -> snapshot -> save file), so the plugin never touches game data.
// The Legend cheat matcher's call (0x5d3426) is left alone: cheats keep their own gate.
// Patches are applied per group, all sites or none, and only when every site holds the expected bytes.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

namespace {

const char kVersion[] = "0.1";

struct Site {
    DWORD va;
    BYTE orig[5];
    const char *what;
};

const BYTE kNew[5] = {0x31, 0xc0, 0x40, 0x90, 0x90};   // xor eax, eax; inc eax; nop; nop

// Costumes=1: the generic `unlockable` method and `unlockablecostume`
const Site kCostumes[] = {
    {0x00778993, {0xe8, 0x08, 0x2f, 0xe6, 0xff}, "unlockable.IsUnlocked"},
    {0x00778c74, {0xe8, 0x27, 0x2c, 0xe6, 0xff}, "unlockablecostume.IsUnlocked"},
};
// Galleries=1: the typed unlockable kinds (music, movies, cinematics, image galleries)
const Site kGalleries[] = {
    {0x007789c4, {0xe8, 0xd7, 0x2e, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d6790)"},
    {0x00778ab4, {0xe8, 0xe7, 0x2d, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d6670)"},
    {0x00778b84, {0xe8, 0x17, 0x2d, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d6700)"},
    {0x00778cd4, {0xe8, 0xc7, 0x2b, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d6820)"},
    {0x00778dc4, {0xe8, 0xd7, 0x2a, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d68b0)"},
    {0x00778ec6, {0xe8, 0xd5, 0x29, 0xe6, 0xff}, "typed IsUnlocked (record 0x5d6a20)"},
    {0x00779004, {0xe8, 0x97, 0x28, 0xe6, 0xff}, "unlockablemusic.IsUnlocked"},
};
// guards (read only): the reward check the sites bypass, and the cheat matcher call left untouched
const DWORD kCheck = 0x005db8a0;
const BYTE kCheckBytes[10] = {0x51, 0x55, 0x56, 0x57, 0x8b, 0x3d, 0x38, 0xf3, 0xe7, 0x00};
const DWORD kCheatCall = 0x005d3426;
const BYTE kCheatCallBytes[5] = {0xe8, 0x75, 0x84, 0x00, 0x00};

char g_logPath[MAX_PATH];
int g_logLevel = 1;

void Log(int level, const char *fmt, ...) {
    if (level > g_logLevel || !g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

bool Readable(DWORD va, size_t len) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<void *>(va), &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    return va + len <= reinterpret_cast<DWORD>(mbi.BaseAddress) + mbi.RegionSize;
}

bool Holds(DWORD va, const BYTE *bytes, size_t len) {
    return Readable(va, len) && memcmp(reinterpret_cast<const void *>(va), bytes, len) == 0;
}

bool Write(DWORD va, const BYTE *bytes, size_t len) {
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

// all sites of a group or none: every site is checked before the first write
void ApplyGroup(const char *name, const Site *sites, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!Holds(sites[i].va, sites[i].orig, sizeof(sites[i].orig))) {
            Log(0, "%s refused: bytes at 0x%08lx (%s) differ - nothing patched in this group", name, sites[i].va,
                sites[i].what);
            return;
        }
    }
    for (size_t i = 0; i < count; ++i) {
        if (!Write(sites[i].va, kNew, sizeof(kNew))) {
            // a partial group would leave the menus inconsistent: put back what was written
            for (size_t j = 0; j < i; ++j) Write(sites[j].va, sites[j].orig, sizeof(sites[j].orig));
            Log(0, "%s refused: VirtualProtect failed at 0x%08lx (%lu) - group restored", name, sites[i].va,
                GetLastError());
            return;
        }
        Log(1, "patched: 0x%08lx %s -> always unlocked", sites[i].va, sites[i].what);
    }
    Log(0, "%s: %u sites patched", name, static_cast<unsigned>(count));
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    strcpy(g_logPath, ini);
    strcpy(g_logPath + (dot - ini), ".log");
    strcpy(dot, ".ini");

    int enabled = GetPrivateProfileIntA("UnlockAll", "Enabled", 0, ini);
    int costumes = GetPrivateProfileIntA("UnlockAll", "Costumes", 1, ini);
    int galleries = GetPrivateProfileIntA("UnlockAll", "Galleries", 0, ini);
    g_logLevel = GetPrivateProfileIntA("UnlockAll", "LogLevel", 1, ini);
    Log(0, "TruUnlockAll %s - Enabled %d Costumes %d Galleries %d", kVersion, enabled, costumes, galleries);
    if (!enabled) { Log(0, "disabled in the ini - nothing patched"); return; }
    if (!Holds(kCheck, kCheckBytes, sizeof(kCheckBytes)) || !Holds(kCheatCall, kCheatCallBytes, sizeof(kCheatCallBytes))) {
        Log(0, "refused: this is not the expected tru.exe (guards at 0x%08lx / 0x%08lx differ) - nothing patched",
            kCheck, kCheatCall);
        return;
    }
    if (costumes) ApplyGroup("Costumes", kCostumes, sizeof(kCostumes) / sizeof(kCostumes[0]));
    if (galleries) ApplyGroup("Galleries", kGalleries, sizeof(kGalleries) / sizeof(kGalleries[0]));
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
