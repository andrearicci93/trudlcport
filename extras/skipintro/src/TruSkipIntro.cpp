// TruSkipIntro.asi 0.1 - skips the start-up intro movie (intro.bik) so the game goes straight to "press start".
// Extra `skipintro` (qol, off by default), sites in extras/skipintro/extra.json, gate tools/extras_check.py.
//
// The front-end script plays the start-up movie through the uigamedata native f21 0x7a0cf0 (binder 0x7af0c0,
// idx 0x15) -> PlayMovie 0x77bc60, its only caller, which calls the blocking video player 0x4a12b0(name, loop 0) at
// 0x77bc7b. The player returns when the movie ends, and the script only learns the end by the native returning; when
// the Bink file cannot be opened the player returns 0 at once (0x4a12df) after three entry writes. The front-end
// state 1 handler 0x5dae86 sets state 2 (press start) by itself. (Static analysis by LukasKurthRocks, TruQoL 0.1.2.)
//
// The plugin rewrites only the rel32 of that one call (0x77bc7b) to MovieHook. While the front-end state 0xfae8da is
// 0 (LegalScreens) or 1 (IntroMovie), the main state 0xe7ed60 is not a level / level load / outfit selection and the
// front end never reached state 2 in this run, MovieHook does what the player does for a file that cannot be opened.
// Otherwise it calls 0x4a12b0 - whatever is there: the player bytes are NOT compared, so a plugin that hooks the
// player entry (TruAspect's movie-open hook at 0x4a12b0) keeps working for every movie that plays. The game's own
// movie calls (attract intro 0x5d5554, menu loop, explode, the movie queue) call 0x4a12b0 directly and are untouched.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

namespace {

const char kVersion[] = "0.1";

struct Guard {
    DWORD va;
    const char *hex;
    const char *what;
};

// read only: the script path from the native to the player call, and the front-end code the skip relies on
const Guard kGuards[] = {
    {0x0077bc60, "568b7424088b0685c0741e50e82f9becffe8aaa7e7ff8b066a0050e83056d2ff83c40c5ee9179becff5ec3",
     "PlayMovie 0x77bc60 (call 0x4a12b0 at +0x1b)"},
    {0x007a0cf0, "8b44240c50e866affdff59c3", "uigamedata native f21 -> PlayMovie"},
    {0x007af1f3, "68f00c7a006a15", "binder 0x7af0c0: push 0x7a0cf0; push 0x15"},
    {0x0077bbe0, "a0dae8fa00c3", "front-end state getter: mov al, [0xfae8da]"},
    {0x005dae86, "51e814a906006a02e82d0d1a00", "front-end state 1 handler: SetFrontEndState(2)"},
};
const DWORD kPlayMovieCall = 0x0077bc7b;    // e8 rel32 -> 0x4a12b0
const DWORD kVideoPlay = 0x004a12b0;        // the player (called through, never compared)
const DWORD kFrontEndState = 0x00fae8da;    // byte: 0 LegalScreens, 1 IntroMovie, 2 PressStart, 3 MainMenu, ...
const DWORD kMainState = 0x00e7ed60;        // dword: 1 level, 2 level load, 9 outfit selection, 10 front end
const DWORD kMovieStop = 0x00a039b8;        // the player's entry writes (0x4a12c0 .. 0x4a12cb)
const DWORD kMovieLoop = 0x00a039dc;
const DWORD kMoviePause = 0x00a039dd;

char g_logPath[MAX_PATH];
int g_logLevel = 1;
volatile LONG g_bootOver = 0;
volatile LONG g_skipped = 0;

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

int Nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

bool HoldsHex(DWORD va, const char *hex) {
    const size_t len = strlen(hex) / 2;
    if (!Readable(va, len)) return false;
    const BYTE *p = reinterpret_cast<const BYTE *>(va);
    for (size_t i = 0; i < len; ++i)
        if (p[i] != static_cast<BYTE>(Nibble(hex[2 * i]) << 4 | Nibble(hex[2 * i + 1]))) return false;
    return true;
}

bool Write(DWORD va, const void *bytes, size_t len) {
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

typedef int(__cdecl *VideoPlayFn)(const char *, int);

// the movie name for the log (script data: copied under SEH, at most 63 characters)
void MovieName(const char *name, char *out, size_t n) {
    out[0] = 0;
    if (!name) { strcpy_s(out, n, "(null)"); return; }
    __try {
        size_t k = 0;
        while (k + 1 < n && name[k]) {
            const char c = name[k];
            out[k] = (c >= 0x20 && c < 0x7f) ? c : '?';
            ++k;
        }
        out[k] = 0;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        strcpy_s(out, n, "(unreadable)");
    }
}

// in place of `call 0x4a12b0` at 0x77bc7b (cdecl; PlayMovie drops eax)
int __cdecl MovieHook(const char *name, int loop) {
    const BYTE frontEnd = *reinterpret_cast<const volatile BYTE *>(kFrontEndState);
    const DWORD mainState = *reinterpret_cast<const volatile DWORD *>(kMainState);
    if (frontEnd >= 2) InterlockedExchange(&g_bootOver, 1);
    char movie[64];
    if (g_bootOver || mainState == 1 || mainState == 2 || mainState == 9) {
        return reinterpret_cast<VideoPlayFn>(kVideoPlay)(name, loop);
    }
    // the player's own entry writes, then its "cannot open" return: the native returns at once, as after the last
    // frame, and the script goes on with its next line
    *reinterpret_cast<volatile BYTE *>(kMovieStop) = 0;
    *reinterpret_cast<volatile BYTE *>(kMovieLoop) = static_cast<BYTE>(loop);
    *reinterpret_cast<volatile BYTE *>(kMoviePause) = 0;
    InterlockedIncrement(&g_skipped);
    MovieName(name, movie, sizeof(movie));
    Log(1, "skipped: movie '%s' (front-end state %u, main state %lu)", movie, frontEnd, mainState);
    return 0;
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

    int enabled = GetPrivateProfileIntA("SkipIntro", "Enabled", 0, ini);
    g_logLevel = GetPrivateProfileIntA("SkipIntro", "LogLevel", 1, ini);
    Log(0, "TruSkipIntro %s - Enabled %d", kVersion, enabled);
    if (!enabled) { Log(0, "disabled in the ini - nothing patched"); return; }
    for (const Guard &g : kGuards) {
        if (!HoldsHex(g.va, g.hex)) {
            Log(0, "refused: bytes at 0x%08lx (%s) differ - nothing patched", g.va, g.what);
            return;
        }
    }
    const LONG rel = static_cast<LONG>(reinterpret_cast<DWORD>(&MovieHook)) - static_cast<LONG>(kPlayMovieCall + 5);
    if (!Write(kPlayMovieCall + 1, &rel, sizeof(rel))) {
        Log(0, "refused: VirtualProtect failed at 0x%08lx (%lu)", kPlayMovieCall, GetLastError());
        return;
    }
    Log(0, "on: the script's PlayMovie call 0x%08lx -> MovieHook; movies are skipped only before press start, "
           "never in a level", kPlayMovieCall);
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
