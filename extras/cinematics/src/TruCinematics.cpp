// TruCinematics 0.3 - optional enhancement extra for Tomb Raider: Underworld (Steam PC 1.1, x86).
// MIT License (see LICENSE in the repository root).
//
// Makes the orphaned pre-release CINEMATICS gallery in generalbank Script 116 play its entries as the real
// in-game cutscene streams (cinstream\<name>.drm + .mul) instead of showing the dead-end warning:
//  - Script 7 f8 selects member 0xb58 (Script 110, TRAILERS & CREDITS); the plugin rewrites its select word
//    0x10000b58 to 0x10000b54 (Script 116) in memory when Script 7 f8 is called.
//  - unlockablecinematic f0 is hooked to record the selected gallery index; the record name at +0x14 is the
//    cinstream name.
//  - Script 116 f13 (vtIndex 38) is the warning panel shown on confirm. On confirm the plugin starts the
//    cutscene path: it forces the front-end new-game action 8 with the scene name of the gallery entry, opens
//    the cutscene stream once the scene/player are loaded, waits for the stream audio tracks, activates it,
//    redirects the end-of-cutscene transition (doneType 4) to the front-end (doneType 2), and blocks the
//    level music/ambience stream creators during the gallery session so no level music loop is left behind.
//  - f13's first bytecode word is replaced by a return while the gallery session is active so the warning is
//    not drawn (and restored when the session ends).
//  - Story state snapshots (0.3): when a gallery cinstream name starts during normal gameplay (stream create),
//    the next frame tick calls SAVE_SaveGame(0), writes the snapshot arena (0x140004 bytes) to a sidecar under
//    TruCinematics.states\<name>.sav, and restores both live/snapshot arenas so the player's checkpoint snapshot
//    is unchanged. At gallery launch an existing sidecar is copied into the snapshot arena, SAVE_RestoreGame(1)
//    restores live state, the previous snapshot arena is put back, and the scene is started through the save-load
//    path 0x7743c0 (after stopping the front-end movie loop 0x4a12b0 / 0xa039b8 and setting action byte 4).
//    Entries without a sidecar keep the fresh new-game load path. 040_med_ruin is captured 1.5 s after its
//    cutscene ends because the tomb gate's persistent open state is written by the scene's cutscene-end
//    handler (script 3507 f1), not at cutscene start.
//  - No gameplay glimpse: while a gallery entry has loaded (main state 1) and its cutscene stream is still
//    loading/activating, the state 1 frame handler's render call 0x5da1c0 (at 0x5e000e) is skipped so no
//    gameplay frame is presented; the loading screen stays on screen until the cutscene activates (or a
//    scene-owned cutscene starts), then rendering resumes with the cutscene.
//
// Every exe site is compared byte for byte before anything is written; with Enabled=0 or any differing byte
// nothing is patched. Enabled in TruCinematics.ini decides at start.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

namespace {

const char kVersion[] = "0.3";

// exe sites (image base 0x400000)
const DWORD kF0Site = 0x0079d8f4;       // call 0x778aa0 inside unlockablecinematic f0 handler 0x79d8f0
const BYTE kF0Bytes[5] = {0xe8, 0xa7, 0xb1, 0xfd, 0xff};
const DWORD kCallSite = 0x0057ad10;     // VM call helper: push ecx; push ebx; push ebp; lea eax,[ecx+0x10]
const BYTE kCallBytes[6] = {0x51, 0x53, 0x55, 0x8d, 0x41, 0x10};
const DWORD kCallLeaveSite = 0x0057af00; // leave-loop variant: push ebx; push ebp; push esi; mov ebx,ecx
const BYTE kCallLeaveBytes[5] = {0x53, 0x55, 0x56, 0x8b, 0xd9};
const DWORD kScriptCallSite = 0x0057b380; // C++ -> script call: push ebp; push esi; mov esi,[esp+0xc]
const BYTE kScriptCallBytes[6] = {0x55, 0x56, 0x8b, 0x74, 0x24, 0x0c};
const DWORD kAction8Site = 0x005dae69;  // movzx ecx, byte ptr [0xfae8da] (front-end action dispatch)
const BYTE kAction8Bytes[7] = {0x0f, 0xb6, 0x0d, 0xda, 0xe8, 0xfa, 0x00};
const DWORD kFrameTickSite = 0x0047afd0; // fld dword ptr [esp+4]; push ecx (global frame tick)
const BYTE kFrameTickBytes[5] = {0xd9, 0x44, 0x24, 0x04, 0x51};
const DWORD kStreamCreateSite = 0x005b2460; // xor ecx,ecx; mov eax,0xda5040 (stream create prologue)
const BYTE kStreamCreateBytes[7] = {0x33, 0xc9, 0xb8, 0x40, 0x50, 0xda, 0x00};
const DWORD kDoneTypeSite = 0x005df811; // push ebx; mov ebx,[esp+8] (transition request 0x5df760)
const BYTE kDoneTypeBytes[5] = {0x53, 0x8b, 0x5c, 0x24, 0x08};
const DWORD kMusicASite = 0x0058ac60;   // mov eax,[0xcd9cac] (music stream creator)
const DWORD kMusicBSite = 0x0058ad60;   // mov eax,[0xcd9cac] (ambience stream creator)
const BYTE kMusicBytes[5] = {0xa1, 0xac, 0x9c, 0xcd, 0x00};
const DWORD kRenderCallSite = 0x005e000e; // call 0x5da1c0 inside state 1 frame handler 0x5dffe0
const BYTE kRenderCallBytes[5] = {0xe8, 0xad, 0xa1, 0xff, 0xff};
const DWORD kMovieSite = 0x004a12b0;    // mov ecx,[esp+4]; mov al,[esp+8] (introduction movie start)
const BYTE kMovieOrig[4] = {0x8b, 0x4c, 0x24, 0x04};
const BYTE kMovieStub[4] = {0x31, 0xc0, 0xc3, 0x90}; // xor eax,eax; ret; nop

// 0x855298: global initial-scene string ("L3_main_bedroom", followed by "medsea_loop"). Script names can be
// longer than this 16-byte slot, so the plugin only overwrites the bytes it needs (name + NUL) and restores
// them as soon as the game leaves the front end (the engine copies the C string first).
const DWORD kSceneSite = 0x00855298;
const size_t kSceneLen = 0x1e;
const BYTE kSceneOrig[kSceneLen] = {
    0x4c, 0x33, 0x5f, 0x6d, 0x61, 0x69, 0x6e, 0x5f, 0x62, 0x65, 0x64, 0x72, 0x6f, 0x6f, 0x6d, 0x00,
    0x6d, 0x65, 0x64, 0x73, 0x65, 0x61, 0x5f, 0x6c, 0x6f, 0x6f, 0x70, 0x00, 0x00, 0x00
};

// exe data (BSS) fields written at run time
const DWORD kMovieFlag = 0x00a039b8; // ubyte = 1 stops the front-end movie loop (uigamedata f22 does this)
const DWORD kActionByte = 0x00fae8da; // front-end action; 4 leaves the menu, the hook forces 8 (new game)
// uigamedata f17/f18 byte: set by l3_main_hall script 11568 f0 before its special load to l1_seatop; the
// loading screen (generalbank Script 6 f2) consumes it to open the white Eidos/Crystal "Present" screen instead
// of the normal loading background. Our gallery redirect skips the l1_seatop load, so the flag must be cleared.
const DWORD kSpecialLoadByte = 0x00fae8db;

// engine functions used by the plugin (all cdecl unless noted)
const DWORD kSlotFind = 0x005b2240;    // slot* (handle): scans the 8 stream slots
const DWORD kStreamOf = 0x005b2280;    // stream* (handle)
const DWORD kStreamCreate = 0x005b2460; // handle (name, word)
const DWORD kStreamActivate = 0x005b2520; // void (handle)
const DWORD kStreamClose = 0x005b2550; // void (handle)
const DWORD kRequestTransition = 0x005df760; // void (doneType); 2 -> front-end state 10
const DWORD kUnlockCount = 0x005d6630; // count of the unlockablecinematic record table
const DWORD kUnlockRecord = 0x005d6670; // record* (index), stride 0x1c, +0x14 = name string
const DWORD kCineReady = 0x00454490;   // bool cine->isReady() (scene unit, actor intros, player)
const DWORD kSaveGame = 0x005570f0;    // void (arg): snapshot instances + game block, live arena -> snapshot arena
const DWORD kSaveRestoreGame = 0x00557130; // bool (arg): snapshot arena -> live arena, stickies, game block
const DWORD kStartLevelFromSave = 0x007743c0; // bool (chapter, unitName): restore then start a save-load level load
const DWORD kGlobalInfo = 0x00e7ee50;  // GlobalInfo* (chapter/level table at +0x10, count at +0xc)

// save arenas (0x140000 bytes + 4-byte 0xdeadbeef trailer each)
const DWORD kSaveArenaSnapPtr = 0x00c5925c;
const DWORD kSaveArenaLivePtr = 0x00c59258;
const DWORD kSaveArenaMisc = 0x00c59260;
const DWORD kSaveArenaSize = 0x140000;
const DWORD kSaveArenaTotal = 0x140004;
const size_t kSaveStateHeader = 16;
const char kSaveStateMagic[8] = {'T', 'R', 'U', 'C', 'S', 'T', '0', '1'};

// global state read by the plugin
const DWORD kMainState = 0x00e7ed60;   // 10 front end, 2 load, 1 gameplay
const DWORD kCurLevel = 0x00e7f090;
const DWORD kCurUnit = 0x00e7f148;
const DWORD kPlayer = 0x00e7f094;
const DWORD kGlobalCine = 0x00e7f1c0;

// generalbank Script 7 f8: word 0x10000b58 (select member 0xb58, Script 110) -> 0x10000b54 (Script 116)
const DWORD kScript7Word = 0x10000b58;
const DWORD kScript7Redirect = 0x10000b54;

// generalbank Script 116 f13: first two bytecode words (line 0xc5; member_addr 0x1a4)
const WORD kScript7F8Vt = 17;
const WORD kScript116F13Vt = 38;
const DWORD kF13Word0 = 0x000000c5;
const DWORD kF13Word1 = 0x0f0001a4;
const DWORD kReturnWord = 0x7b000000;

// scene unit of each gallery entry (from the cinstream .mul headers; entries 5 and 37 have no stream)
const char *const kSceneNames[46] = {
    "L3_main_bedroom", "l3_main_hall", "L1_seatop", "L1_kraken_entrance", "L1_Kraken_Room",
    "", "L1_baldrs_tomb", "L1_baldrs_tomb", "L1_CineSeaTop", "L1_ship_upper_hallway",
    "l1_ship_natla_room", "l1_cine_ship_sinking", "L2_cliffclimb", "l2_puzzleroom", "L2_norsehall",
    "L2_maproom", "L2_maproom", "l2_maproom", "L2_Cliffclimb", "L3_caverns_start",
    "L3_secretchamber", "L3_secretchamber", "L3_main_hall", "L3_main_hall", "l3_mansion_exterior_afterburn",
    "L4_trailstart", "l4_ballcourt", "l4_ballcourt", "l4_traprooms", "L4_ragnarok_room",
    "l4_pool", "l4_ballcourt", "L5_StartSnow", "L5_valgrind", "l5_valgrind",
    "L5_valaskjalf", "L5_valaskjalf", "", "L6_ship_natla_room", "L7_thin_ice",
    "L7_helheim01", "L7_helheim01", "L7_yggdrasil", "L7_yggdrasil_end", "L7_yggdrasil_end",
    "L7_yggdrasil_end"
};

typedef DWORD (__cdecl *SlotFindFn)(DWORD handle);
typedef DWORD (__cdecl *StreamOfFn)(DWORD handle);
typedef DWORD (__cdecl *StreamCreateFn)(const char *name, DWORD word);
typedef void (__cdecl *StreamActivateFn)(DWORD handle);
typedef DWORD (__cdecl *StreamCloseFn)(DWORD handle);
typedef DWORD (__cdecl *UnlockCountFn)();
typedef void *(__cdecl *UnlockRecordFn)(int index);
typedef BYTE (__thiscall *CineReadyFn)(void *self);
typedef void (__cdecl *SaveGameFn)(DWORD arg);
typedef BYTE (__cdecl *SaveRestoreGameFn)(DWORD arg);
typedef BYTE (__cdecl *StartLevelFromSaveFn)(int chapter, const char *unitName);

char g_logPath[MAX_PATH];
bool g_enabled = false;
volatile LONG g_busy = 0;

DWORD g_f0Tramp = 0;
DWORD g_callTramp = 0;
DWORD g_callLeaveTramp = 0;
DWORD g_scriptCallTramp = 0;
DWORD g_actionTramp = 0;
DWORD g_frameTramp = 0;
DWORD g_doneTramp = 0;
DWORD g_musicATramp = 0;
DWORD g_musicBTramp = 0;
DWORD g_streamCreateTramp = 0;
DWORD g_renderGateTramp = 0;
volatile LONG g_hideGameplay = 0;
DWORD g_hideStartTick = 0;
volatile LONG g_hideSkips = 0;
bool g_otherBranchLogged = false;
int g_lastState = -1;
int g_lastArmed = -1;

int g_selectedIndex = -1;
bool g_script7Logged = false;

volatile LONG g_actionArmed = 0;
volatile LONG g_sessionActive = 0;
volatile LONG g_musicBlocked = 0;
volatile LONG g_activated = 0;
volatile LONG g_redirectDone = 0;
volatile LONG g_transitionPending = 0;
volatile LONG g_capturePending = 0;
DWORD g_captureTick = 0;
char g_captureName[96];
bool g_captureAtEnd = false;
bool g_captureSeenCine = false;
DWORD g_captureEndTick = 0;
char g_stateDir[MAX_PATH];
bool g_snapshotPendingLaunch = false;
char g_launchScene[64];

char g_streamName[96];
DWORD g_handle = 0;
DWORD g_streamPtr = 0;
bool g_streamCreated = false;
bool g_streamCreateFailed = false;
bool g_cutsceneActive = false;
bool g_otherCutsceneSeen = false;
DWORD g_streamLostTick = 0;

BYTE g_sceneBackup[kSceneLen];
size_t g_sceneBackupLen = 0;
bool g_sceneSaved = false;
bool g_moviePatched = false;
DWORD g_f13Code = 0;
BYTE *g_arenaBakSnap = nullptr;
BYTE *g_arenaBakLive = nullptr;

struct CallCacheEntry {
    DWORD funcEntry;
    DWORD proto;
    BYTE kind; // 0 normal, 1 Script 7 f8 (not patched yet), 2 Script 116 f13, 3 Script 7 f8 patched
};
CallCacheEntry g_callCache[2048];

void Log(const char *fmt, ...) {
    if (!g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(f, "[%04u-%02u-%02u %02u:%02u:%02u.%03u] ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute,
        st.wSecond, st.wMilliseconds);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

bool Readable(DWORD va, size_t len) {
    if (!va || !len) return false;
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<const void *>(va), &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    DWORD base = reinterpret_cast<DWORD>(mbi.BaseAddress);
    return va + len >= va && va + len <= base + mbi.RegionSize;
}

bool Holds(DWORD va, const BYTE *bytes, size_t len) {
    return Readable(va, len) && memcmp(reinterpret_cast<const void *>(va), bytes, len) == 0;
}

bool ReadDword(DWORD va, DWORD *out) {
    if (!Readable(va, sizeof(DWORD))) return false;
    *out = *reinterpret_cast<const DWORD *>(va);
    return true;
}

bool ReadWord(DWORD va, WORD *out) {
    if (!Readable(va, sizeof(WORD))) return false;
    *out = *reinterpret_cast<const WORD *>(va);
    return true;
}

bool FastReadDword(DWORD va, DWORD *out) {
    __try {
        *out = *reinterpret_cast<const volatile DWORD *>(va);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool WriteBytes(DWORD va, const void *bytes, size_t len) {
    if (!Readable(va, len)) return false;
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

bool WriteByte(DWORD va, BYTE value) {
    if (!Readable(va, 1)) return false;
    *reinterpret_cast<volatile BYTE *>(va) = value;
    return true;
}

bool HookJump(DWORD site, const BYTE *orig, size_t len, void *stub, DWORD *tramp) {
    if (!Holds(site, orig, len)) return false;
    BYTE *t = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!t) return false;
    memcpy(t, orig, len);
    t[len] = 0xe9;
    *reinterpret_cast<DWORD *>(t + len + 1) = (site + static_cast<DWORD>(len)) - (reinterpret_cast<DWORD>(t) + static_cast<DWORD>(len) + 5);
    FlushInstructionCache(GetCurrentProcess(), t, 32);
    *tramp = reinterpret_cast<DWORD>(t);
    BYTE jmp[16];
    memset(jmp, 0x90, sizeof(jmp));
    jmp[0] = 0xe9;
    *reinterpret_cast<DWORD *>(jmp + 1) = reinterpret_cast<DWORD>(stub) - (site + 5);
    return WriteBytes(site, jmp, len);
}

// ------------------------------------------------------------------ gallery / playback

void CloseStream() {
    if (!g_handle) return;
    DWORD handle = g_handle;
    DWORD stream = g_streamPtr;
    g_handle = 0;
    g_streamPtr = 0;
    StreamCloseFn closeStream = reinterpret_cast<StreamCloseFn>(kStreamClose);
    Log("play: closing cutscene stream handle=0x%lx stream=0x%08lx", (unsigned long)handle, (unsigned long)stream);
    closeStream(handle);
}

void RestoreSceneLiteral() {
    if (!g_sceneSaved) return;
    if (WriteBytes(kSceneSite, g_sceneBackup, g_sceneBackupLen))
        Log("play: restored initial scene string (%u bytes)", (unsigned)g_sceneBackupLen);
    g_sceneSaved = false;
    g_sceneBackupLen = 0;
}

void RestoreMovieLoop() {
    if (!g_moviePatched) return;
    if (WriteBytes(kMovieSite, kMovieOrig, sizeof(kMovieOrig)))
        Log("play: restored 0x4a12b0 movie start bytes");
    g_moviePatched = false;
}

void RestoreF13Word() {
    if (!g_f13Code) return;
    DWORD w = 0;
    if (ReadDword(g_f13Code, &w) && w == kReturnWord) {
        DWORD orig = kF13Word0;
        if (WriteBytes(g_f13Code, &orig, sizeof(orig)))
            Log("play: restored Script 116 f13 first bytecode word");
    }
    g_f13Code = 0;
}

void CleanupSession(const char *reason) {
    if (!g_sessionActive) return;
    CloseStream();
    RestoreSceneLiteral();
    RestoreMovieLoop();
    RestoreF13Word();
    g_streamName[0] = 0;
    g_streamCreated = false;
    g_streamCreateFailed = false;
    g_cutsceneActive = false;
    g_otherCutsceneSeen = false;
    g_streamLostTick = 0;
    InterlockedExchange(&g_actionArmed, 0);
    InterlockedExchange(&g_musicBlocked, 0);
    InterlockedExchange(&g_hideGameplay, 0);
    g_hideStartTick = 0;
    g_otherBranchLogged = false;
    InterlockedExchange(&g_activated, 0);
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 0);
    g_snapshotPendingLaunch = false;
    g_launchScene[0] = 0;
    InterlockedExchange(&g_sessionActive, 0);
    Log("play: back in front-end state 10 (%s) - cleanup done", reason);
}

bool OverwriteWithReturn(DWORD funcEntry) {
    DWORD code = 0;
    if (!ReadDword(funcEntry + 0x18, &code) || !Readable(code, 8)) return false;
    DWORD w0 = 0, w1 = 0;
    ReadDword(code, &w0);
    ReadDword(code + 4, &w1);
    if (w0 == kReturnWord) {
        g_f13Code = code;
        return true;
    }
    if (w0 != kF13Word0 || w1 != kF13Word1) {
        Log("Script 116 f13: unexpected first words %08lx %08lx - warning not suppressed",
            (unsigned long)w0, (unsigned long)w1);
        return false;
    }
    DWORD ret = kReturnWord;
    if (!WriteBytes(code, &ret, sizeof(ret))) return false;
    g_f13Code = code;
    Log("Script 116 f13: warning panel suppressed (0x000000c5 -> 0x7b000000)");
    return true;
}

bool GetCode(DWORD funcEntry, DWORD *code, DWORD *count) {
    if (!ReadDword(funcEntry + 0x18, code) || !*code) return false;
    if (!ReadDword(*code - 4, count) || *count < 8 || *count > 100000) return false;
    if (*count > (0xffffffffu / 4)) return false;
    return Readable(*code, static_cast<size_t>(*count) * 4);
}

// Script 7 f8 is identified without the loaded prototype's first word (a relocated pointer): the loaded
// function has vtIndex 17 and its code array (4928 words in stock generalbank) holds the select word.
bool IsScript7F8(DWORD funcEntry) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) return false;
    if (count < 4000 || count > 6000) return false;
    for (DWORD i = 0; i < count; ++i) {
        DWORD w = 0;
        if (!ReadDword(code + i * 4, &w)) return false;
        if (w == kScript7Word || w == kScript7Redirect) return true;
    }
    return false;
}

// Script 116 f13 starts with line 0xc5; member_addr 0x1a4 (stock) or, once suppressed, the return word.
bool IsScript116F13(DWORD funcEntry) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) return false;
    DWORD w0 = 0, w1 = 0;
    return ReadDword(code, &w0) && ReadDword(code + 4, &w1) && w1 == kF13Word1 &&
           (w0 == kF13Word0 || w0 == kReturnWord);
}

void PatchScript7Select(DWORD funcEntry) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) {
        Log("Script 7 f8: code array unavailable");
        return;
    }
    for (DWORD i = 0; i < count; ++i) {
        DWORD w = 0;
        if (!ReadDword(code + i * 4, &w)) return;
        if (w == kScript7Word) {
            if (WriteBytes(code + i * 4, &kScript7Redirect, sizeof(DWORD))) {
                Log("Script 7 f8: word %lu of %lu: 0x10000b58 -> 0x10000b54 (CINEMATICS gallery selected)",
                    (unsigned long)i, (unsigned long)count);
                return;
            }
            Log("Script 7 f8: could not write redirect at 0x%08lx", (unsigned long)(code + i * 4));
            return;
        }
        if (w == kScript7Redirect) {
            if (!g_script7Logged) {
                g_script7Logged = true;
                Log("Script 7 f8: gallery already selected (0x10000b54)");
            }
            return;
        }
    }
    Log("Script 7 f8: neither 0x10000b58 nor 0x10000b54 found in %lu code words", (unsigned long)count);
}

bool ReadName(DWORD ptr, char *out, size_t outSize) {
    if (!ptr || !outSize) return false;
    size_t n = 0;
    while (n + 1 < outSize) {
        unsigned char c = 0;
        if (!Readable(ptr + static_cast<DWORD>(n), 1)) return false;
        c = *reinterpret_cast<const unsigned char *>(ptr + n);
        if (c == 0) break;
        if (c < 0x20 || c > 0x7e) return false;
        if (c == '/' || c == '\\' || c == ':') return false;
        out[n++] = static_cast<char>(c);
    }
    out[n] = 0;
    if (!n || n + 1 >= outSize) return false;
    return strstr(out, "..") == nullptr;
}

bool BuildStatePath(const char *name, char *out, size_t outSize) {
    if (!g_stateDir[0] || !name || !name[0]) return false;
    int n = _snprintf(out, outSize, "%s\\%s.sav", g_stateDir, name);
    return n > 0 && static_cast<size_t>(n) < outSize;
}

bool EnsureStateDir() {
    if (!g_stateDir[0]) return false;
    if (CreateDirectoryA(g_stateDir, nullptr)) return true;
    return GetLastError() == ERROR_ALREADY_EXISTS;
}

bool EnsureArenaBackups() {
    if (!g_arenaBakSnap)
        g_arenaBakSnap = static_cast<BYTE *>(VirtualAlloc(nullptr, kSaveArenaTotal, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!g_arenaBakLive)
        g_arenaBakLive = static_cast<BYTE *>(VirtualAlloc(nullptr, kSaveArenaTotal, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    return g_arenaBakSnap != nullptr && g_arenaBakLive != nullptr;
}

bool SnapshotFileValid(const char *name) {
    char path[MAX_PATH];
    if (!BuildStatePath(name, path, sizeof(path))) return false;
    FILE *f = fopen(path, "rb");
    if (!f) return false;
    char magic[8];
    DWORD size = 0, flags = 0, trailer = 0;
    bool ok = false;
    if (fread(magic, 1, sizeof(magic), f) == sizeof(magic) &&
        fread(&size, sizeof(size), 1, f) == 1 &&
        fread(&flags, sizeof(flags), 1, f) == 1 &&
        memcmp(magic, kSaveStateMagic, sizeof(magic)) == 0 && size == kSaveArenaTotal) {
        if (fseek(f, static_cast<long>(kSaveStateHeader + kSaveArenaSize), SEEK_SET) == 0 &&
            fread(&trailer, sizeof(trailer), 1, f) == 1 && trailer == 0xdeadbeef)
            ok = true;
    }
    fclose(f);
    return ok;
}

bool IsGalleryStreamName(const char *name) {
    if (!name || !name[0]) return false;
    UnlockCountFn unlockCount = reinterpret_cast<UnlockCountFn>(kUnlockCount);
    DWORD count = unlockCount();
    if (count == 0 || count > 1024) return false;
    UnlockRecordFn recordAt = reinterpret_cast<UnlockRecordFn>(kUnlockRecord);
    for (DWORD i = 0; i < count; ++i) {
        DWORD record = reinterpret_cast<DWORD>(recordAt(static_cast<int>(i)));
        if (!Readable(record, 0x18)) continue;
        DWORD namePtr = 0;
        if (!ReadDword(record + 0x14, &namePtr)) continue;
        char recordName[96];
        if (!ReadName(namePtr, recordName, sizeof(recordName))) continue;
        if (strcmp(recordName, name) == 0) return true;
    }
    return false;
}

bool TryLaunchSelected() {
    if (g_sessionActive) return true;
    int index = g_selectedIndex;
    if (index < 0) {
        Log("gallery confirm: no selected gallery index captured yet");
        return false;
    }
    UnlockCountFn unlockCount = reinterpret_cast<UnlockCountFn>(kUnlockCount);
    DWORD count = unlockCount();
    if (count == 0 || count > 1024) {
        Log("gallery confirm: unlockablecinematic record count %lu looks wrong", (unsigned long)count);
        return false;
    }
    if (static_cast<DWORD>(index) >= count) {
        Log("gallery confirm: index %d outside record table (count %lu)", index, (unsigned long)count);
        return false;
    }
    UnlockRecordFn recordAt = reinterpret_cast<UnlockRecordFn>(kUnlockRecord);
    DWORD record = reinterpret_cast<DWORD>(recordAt(index));
    if (!Readable(record, 0x10)) {
        Log("gallery confirm: record %d unavailable", index);
        return false;
    }
    DWORD namePtr = 0;
    ReadDword(record + 0x14, &namePtr);
    char name[96];
    if (!ReadName(namePtr, name, sizeof(name))) {
        Log("gallery confirm: record %d has no usable name pointer (0x%08lx)", index, (unsigned long)namePtr);
        return false;
    }
    const char *scene = (static_cast<DWORD>(index) < 46) ? kSceneNames[index] : "";
    if (!scene || !scene[0]) {
        Log("gallery confirm: item %d '%s' has no cutscene stream (missing beta stream) - warning left", index, name);
        return false;
    }
    size_t sceneLen = strlen(scene);
    if (sceneLen + 1 > kSceneLen) {
        Log("gallery confirm: scene name '%s' too long", scene);
        return false;
    }
    strncpy(g_launchScene, scene, sizeof(g_launchScene) - 1);
    g_launchScene[sizeof(g_launchScene) - 1] = 0;
    strncpy(g_streamName, name, sizeof(g_streamName) - 1);
    g_streamName[sizeof(g_streamName) - 1] = 0;
    bool snapshot = SnapshotFileValid(name);
    if (!snapshot) {
        if (!Holds(kSceneSite, kSceneOrig, kSceneLen)) {
            Log("gallery confirm: scene string site differs - nothing started");
            return false;
        }
        if (!Holds(kMovieSite, kMovieOrig, sizeof(kMovieOrig))) {
            Log("gallery confirm: movie start site differs - nothing started");
            return false;
        }
        g_sceneBackupLen = sceneLen + 1;
        memcpy(g_sceneBackup, reinterpret_cast<const void *>(kSceneSite), g_sceneBackupLen);
        if (!WriteBytes(kSceneSite, scene, g_sceneBackupLen)) {
            Log("gallery confirm: could not write scene string");
            g_sceneBackupLen = 0;
            return false;
        }
        g_sceneSaved = true;
        if (!WriteBytes(kMovieSite, kMovieStub, sizeof(kMovieStub))) {
            RestoreSceneLiteral();
            Log("gallery confirm: could not patch movie start site");
            return false;
        }
        g_moviePatched = true;
        if (!WriteByte(kMovieFlag, 1) || !WriteByte(kActionByte, 4) || !WriteByte(kSpecialLoadByte, 0)) {
            RestoreMovieLoop();
            RestoreSceneLiteral();
            Log("gallery confirm: could not set front-end action state");
            return false;
        }
    } else {
        // Stop the front-end movie loop (0x4a12b0) so the main loop can dispatch the new main state.
        // Patch its entry too: the caller can enter another movie loop after the current one returns.
        if (!Holds(kMovieSite, kMovieOrig, sizeof(kMovieOrig))) {
            Log("gallery confirm: movie start site differs - nothing started");
            return false;
        }
        if (!WriteBytes(kMovieSite, kMovieStub, sizeof(kMovieStub))) {
            Log("gallery confirm: could not patch movie start site");
            return false;
        }
        g_moviePatched = true;
        if (!WriteByte(kMovieFlag, 1) || !WriteByte(kActionByte, 4) || !WriteByte(kSpecialLoadByte, 0)) {
            RestoreMovieLoop();
            Log("gallery confirm: could not set front-end action state");
            return false;
        }
    }
    g_handle = 0;
    g_streamPtr = 0;
    g_streamCreated = false;
    g_streamCreateFailed = false;
    g_cutsceneActive = false;
    g_otherCutsceneSeen = false;
    g_streamLostTick = 0;
    InterlockedExchange(&g_capturePending, 0);
    g_captureName[0] = 0;
    InterlockedExchange(&g_activated, 0);
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 0);
    InterlockedExchange(&g_actionArmed, snapshot ? 0 : 1);
    InterlockedExchange(&g_musicBlocked, 1);
    g_hideStartTick = 0;
    InterlockedExchange(&g_hideSkips, 0);
    g_otherBranchLogged = false;
    g_lastState = -1;
    g_lastArmed = -1;
    InterlockedExchange(&g_hideGameplay, 1);
    g_snapshotPendingLaunch = snapshot;
    InterlockedExchange(&g_sessionActive, 1);
    Log("gallery confirm: item %d '%s' scene '%s' - %s", index, name, scene,
        snapshot ? "snapshot found, restoring saved scene state" : "starting fresh cutscene path");
    return true;
}

void HandleGalleryConfirm(DWORD funcEntry) {
    if (!g_sessionActive) {
        if (!TryLaunchSelected()) return; // leave the stock warning in place
    }
    OverwriteWithReturn(funcEntry);
}

void __cdecl OnUnlockableF0(void *object) {
    if (!g_enabled || !object) return;
    DWORD index = 0;
    if (ReadDword(reinterpret_cast<DWORD>(object), &index) && index < 4096)
        g_selectedIndex = static_cast<int>(index);
}

void __cdecl OnCallFunction(DWORD arg1, DWORD funcEntry) {
    (void)arg1;
    if (!g_enabled || !funcEntry) return;
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0) return;
    CallCacheEntry &ce = g_callCache[((funcEntry >> 2) * 2654435761u >> 21) & 2047];
    DWORD proto = 0;
    BYTE kind = 0;
    bool ok = false;
    if (ce.funcEntry == funcEntry && FastReadDword(funcEntry, &proto) && proto == ce.proto) {
        ok = true;
        kind = ce.kind;
    } else {
        DWORD p = 0;
        if (ReadDword(funcEntry, &p) && Readable(p, 8)) {
            WORD scriptId = 0, vtIndex = 0;
            if (ReadWord(p, &scriptId) && ReadWord(p + 6, &vtIndex)) {
                (void)scriptId;
                ok = true;
                if (vtIndex == kScript7F8Vt && IsScript7F8(funcEntry)) kind = 1;
                else if (vtIndex == kScript116F13Vt && IsScript116F13(funcEntry)) kind = 2;
                ce.funcEntry = funcEntry;
                ce.proto = p;
                ce.kind = kind;
            }
        }
    }
    if (ok) {
        if (kind == 1) {
            PatchScript7Select(funcEntry);
            ce.kind = 3;
        } else if (kind == 2) {
            HandleGalleryConfirm(funcEntry);
        }
    }
    InterlockedExchange(&g_busy, 0);
}

void __cdecl OnAction8Forced() {
    InterlockedExchange(&g_actionArmed, 0);
    Log("play: forced front-end action 8 (new game path)");
}

void StartStreamIfLoaded() {
    if (g_streamCreated || !g_streamName[0] || g_streamCreateFailed) return;
    DWORD ms = 0, curLevel = 0, curUnit = 0xffffffff, player = 0;
    ReadDword(kMainState, &ms);
    ReadDword(kCurLevel, &curLevel);
    ReadDword(kCurUnit, &curUnit);
    ReadDword(kPlayer, &player);
    if (!(ms == 1 && curLevel && static_cast<LONG>(curUnit) >= 0 && player)) return;
    g_streamCreated = true;
    StreamCreateFn streamCreate = reinterpret_cast<StreamCreateFn>(kStreamCreate);
    StreamOfFn streamOf = reinterpret_cast<StreamOfFn>(kStreamOf);
    DWORD handle = streamCreate(g_streamName, 0);
    DWORD stream = handle ? streamOf(handle) : 0;
    if (!handle || !stream) {
        g_streamCreateFailed = true;
        Log("play: could not create cutscene stream '%s' (handle=0x%lx stream=0x%08lx)",
            g_streamName, (unsigned long)handle, (unsigned long)stream);
        return;
    }
    g_handle = handle;
    g_streamPtr = stream;
    Log("play: loading finished (state=%lu level=0x%08lx unit=%ld player=0x%08lx) -> create '%s' handle=0x%lx stream=0x%08lx",
        (unsigned long)ms, (unsigned long)curLevel, (long)curUnit, (unsigned long)player,
        g_streamName, (unsigned long)handle, (unsigned long)stream);
}

void ActivateStreamIfReady() {
    if (g_activated || !g_handle || !g_streamPtr) return;
    SlotFindFn slotFind = reinterpret_cast<SlotFindFn>(kSlotFind);
    DWORD slot = slotFind(g_handle);
    DWORD slotStream = 0;
    if (!slot) {
        g_handle = 0;
        g_streamPtr = 0;
        g_streamLostTick = GetTickCount();
        return;
    }
    ReadDword(slot + 0x10, &slotStream);
    if (slotStream != g_streamPtr) {
        g_handle = 0;
        g_streamPtr = 0;
        g_streamLostTick = GetTickCount();
        return;
    }
    DWORD state = 0, cine = 0, audio = 0, acnt = 0, aptr = 0, tc = 0;
    ReadDword(g_streamPtr + 0x18, &state);
    if (state < 2) return;
    ReadDword(g_streamPtr + 0x77c, &cine);
    if (!cine) return;
    CineReadyFn readyFn = reinterpret_cast<CineReadyFn>(kCineReady);
    if (!readyFn(reinterpret_cast<void *>(cine))) return;
    ReadDword(g_streamPtr + 0x778, &audio);
    if (!audio) return;
    ReadDword(audio + 0x18, &acnt);
    ReadDword(audio + 0x14, &aptr);
    if (acnt == 0 || acnt > 64 || aptr == 0) return;
    ReadDword(aptr + 0x0c, &tc);
    if (tc == 0) return;
    DWORD gc = 0;
    ReadDword(kGlobalCine, &gc);
    InterlockedExchange(&g_activated, 1);
    InterlockedExchange(&g_redirectDone, 1);
    StreamActivateFn streamActivate = reinterpret_cast<StreamActivateFn>(kStreamActivate);
    Log("play: activating stream handle=0x%lx stream=0x%08lx cine=0x%08lx globalCine=0x%08lx state=%lu (waiting for state 4 + cine armed)",
        (unsigned long)g_handle, (unsigned long)g_streamPtr, (unsigned long)cine, (unsigned long)gc,
        (unsigned long)state);
    streamActivate(g_handle);
}

void RequestFrontEnd(const char *why) {
    Log("play: %s - returning to front-end", why);
    CloseStream();
    typedef void (__cdecl *TransitionFn)(DWORD doneType);
    TransitionFn request = reinterpret_cast<TransitionFn>(kRequestTransition);
    request(2);
    InterlockedExchange(&g_transitionPending, 1);
}

void CaptureSnapshot(const char *name) {
    DWORD live = 0, snap = 0;
    if (!ReadDword(kSaveArenaLivePtr, &live) || !ReadDword(kSaveArenaSnapPtr, &snap) ||
        !Readable(live, kSaveArenaTotal) || !Readable(snap, kSaveArenaTotal)) {
        Log("capture: save arenas unavailable (live=0x%08lx snap=0x%08lx)", (unsigned long)live, (unsigned long)snap);
        return;
    }
    if (!EnsureArenaBackups()) {
        Log("capture: could not allocate arena backups");
        return;
    }
    memcpy(g_arenaBakLive, reinterpret_cast<const void *>(live), kSaveArenaTotal);
    memcpy(g_arenaBakSnap, reinterpret_cast<const void *>(snap), kSaveArenaTotal);
    DWORD bakMisc = 0;
    ReadDword(kSaveArenaMisc, &bakMisc);

    SaveGameFn saveGame = reinterpret_cast<SaveGameFn>(kSaveGame);
    saveGame(0);

    DWORD trailer = 0;
    ReadDword(snap + kSaveArenaSize, &trailer);
    if (trailer != 0xdeadbeef) {
        Log("capture: snapshot trailer is 0x%08lx (expected 0xdeadbeef) - not saved", (unsigned long)trailer);
    } else if (!EnsureStateDir()) {
        Log("capture: could not create state directory '%s'", g_stateDir);
    } else {
        char path[MAX_PATH];
        if (!BuildStatePath(name, path, sizeof(path))) {
            Log("capture: bad state path for '%s'", name);
        } else {
            FILE *f = fopen(path, "wb");
            DWORD size = kSaveArenaTotal, flags = 0;
            bool ok = false;
            if (f) {
                ok = fwrite(kSaveStateMagic, 1, sizeof(kSaveStateMagic), f) == sizeof(kSaveStateMagic) &&
                     fwrite(&size, sizeof(size), 1, f) == 1 &&
                     fwrite(&flags, sizeof(flags), 1, f) == 1 &&
                     fwrite(reinterpret_cast<const void *>(snap), 1, kSaveArenaTotal, f) == kSaveArenaTotal;
                fclose(f);
            }
            if (ok) Log("capture: snapshot for '%s' saved (%lu-byte arena)", name, (unsigned long)kSaveArenaTotal);
            else Log("capture: could not write snapshot file '%s'", path);
        }
    }
    // Always restore both arenas: SAVE_SaveGame updated live data and copied it over the checkpoint snapshot.
    memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
    memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
    if (Readable(kSaveArenaMisc, sizeof(DWORD)))
        *reinterpret_cast<volatile DWORD *>(kSaveArenaMisc) = bakMisc;
    Log("capture: live/snapshot arenas restored after saving '%s'", name);
}

void ProcessCapture() {
    if (!g_capturePending) return;
    DWORD ms = 0, gc = 0;
    ReadDword(kMainState, &ms);
    ReadDword(kGlobalCine, &gc);
    if (ms != 1) {
        if (g_captureAtEnd ? (g_captureEndTick != 0) : (GetTickCount() - g_captureTick > 5000)) {
            Log("capture: gave up on '%s' (state=%lu globalCine=0x%08lx)", g_captureName, (unsigned long)ms, (unsigned long)gc);
            InterlockedExchange(&g_capturePending, 0);
            g_captureName[0] = 0;
        }
        return;
    }
    if (g_captureAtEnd) {
        // 040_med_ruin: the tomb gate's persistent open state (unit sticky bool, terrain group) is written by
        // the cutscene's end handler, so snapshot after the cutscene has ended and settled.
        if (gc != 0) {
            g_captureSeenCine = true;
            g_captureEndTick = 0;
            return;
        }
        if (!g_captureSeenCine) {
            if (GetTickCount() - g_captureTick > 5000) {
                Log("capture: gave up on '%s' (cutscene never became active)", g_captureName);
                InterlockedExchange(&g_capturePending, 0);
                g_captureName[0] = 0;
            }
            return;
        }
        DWORD now = GetTickCount();
        if (g_captureEndTick == 0) {
            g_captureEndTick = now;
            return;
        }
        if (now - g_captureEndTick < 1500) return;
    } else {
        if (gc == 0) {
            if (GetTickCount() - g_captureTick > 5000) {
                Log("capture: gave up on '%s' (state=%lu globalCine=0x%08lx)", g_captureName, (unsigned long)ms, (unsigned long)gc);
                InterlockedExchange(&g_capturePending, 0);
                g_captureName[0] = 0;
            }
            return;
        }
    }
    char name[96];
    strncpy(name, g_captureName, sizeof(name) - 1);
    name[sizeof(name) - 1] = 0;
    InterlockedExchange(&g_capturePending, 0);
    g_captureName[0] = 0;
    CaptureSnapshot(name);
}

void __cdecl OnStreamCreate(const char *name) {
    if (!g_enabled || g_sessionActive || !name) return;
    DWORD ms = 0;
    ReadDword(kMainState, &ms);
    if (ms != 1) return;
    char tmp[96];
    if (!ReadName(reinterpret_cast<DWORD>(name), tmp, sizeof(tmp))) return;
    if (!IsGalleryStreamName(tmp)) return;
    if (g_capturePending && strcmp(g_captureName, tmp) == 0) return;
    strncpy(g_captureName, tmp, sizeof(g_captureName) - 1);
    g_captureName[sizeof(g_captureName) - 1] = 0;
    g_captureTick = GetTickCount();
    g_captureAtEnd = strcmp(tmp, "040_med_ruin") == 0;
    g_captureSeenCine = false;
    g_captureEndTick = 0;
    InterlockedExchange(&g_capturePending, 1);
    Log("capture: story cutscene stream '%s' started - scene snapshot pending%s", tmp,
        g_captureAtEnd ? " (after cutscene end)" : "");
}

void LaunchFromSnapshot() {
    g_snapshotPendingLaunch = false;
    char path[MAX_PATH];
    if (!BuildStatePath(g_streamName, path, sizeof(path))) {
        Log("play: bad snapshot path for '%s'", g_streamName);
        CleanupSession("snapshot path failed");
        return;
    }
    DWORD live = 0, snap = 0;
    if (!ReadDword(kSaveArenaLivePtr, &live) || !ReadDword(kSaveArenaSnapPtr, &snap) ||
        !Readable(live, kSaveArenaTotal) || !Readable(snap, kSaveArenaTotal) || !EnsureArenaBackups()) {
        Log("play: save arenas unavailable for snapshot restore");
        CleanupSession("snapshot arenas failed");
        return;
    }
    memcpy(g_arenaBakLive, reinterpret_cast<const void *>(live), kSaveArenaTotal);
    memcpy(g_arenaBakSnap, reinterpret_cast<const void *>(snap), kSaveArenaTotal);

    FILE *f = fopen(path, "rb");
    if (!f) {
        Log("play: could not open snapshot '%s'", path);
        CleanupSession("snapshot open failed");
        return;
    }
    char magic[8];
    DWORD size = 0, flags = 0;
    bool ok = fread(magic, 1, sizeof(magic), f) == sizeof(magic) &&
              fread(&size, sizeof(size), 1, f) == 1 &&
              fread(&flags, sizeof(flags), 1, f) == 1 &&
              memcmp(magic, kSaveStateMagic, sizeof(magic)) == 0 && size == kSaveArenaTotal &&
              fread(reinterpret_cast<void *>(snap), 1, kSaveArenaTotal, f) == kSaveArenaTotal;
    fclose(f);
    DWORD trailer = 0;
    if (ok) ReadDword(snap + kSaveArenaSize, &trailer);
    if (!ok || trailer != 0xdeadbeef) {
        if (ok) Log("play: snapshot trailer is 0x%08lx - not restoring", (unsigned long)trailer);
        else Log("play: snapshot file '%s' is invalid", path);
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
        CleanupSession("snapshot invalid");
        return;
    }

    SaveRestoreGameFn restoreGame = reinterpret_cast<SaveRestoreGameFn>(kSaveRestoreGame);
    BYTE restored = restoreGame(1);
    if (!restored) {
        Log("play: SAVE_RestoreGame refused the snapshot");
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
        CleanupSession("snapshot restore failed");
        return;
    }
    // Put the player's previous checkpoint snapshot back; the restored live arena holds our scene state.
    memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);

    DWORD gameBlock = 0;
    int chapter = 0;
    ReadDword(0x00c59264, &gameBlock);
    if (Readable(gameBlock + 0x1f2, 2))
        chapter = static_cast<short>(*reinterpret_cast<const WORD *>(gameBlock + 0x1f2));
    DWORD globalInfo = 0, chapterCount = 0;
    if (ReadDword(kGlobalInfo, &globalInfo)) ReadDword(globalInfo + 0x0c, &chapterCount);
    int useChapter = chapter;
    if (useChapter < 0 || static_cast<DWORD>(useChapter) >= chapterCount) {
        Log("play: snapshot chapter %d outside GlobalInfo count %lu - using chapter 0",
            chapter, (unsigned long)chapterCount);
        useChapter = 0;
    }
    StartLevelFromSaveFn startLevel = reinterpret_cast<StartLevelFromSaveFn>(kStartLevelFromSave);
    Log("play: snapshot restored (saved chapter %d, start chapter %d) - loading scene '%s' via save path",
        chapter, useChapter, g_launchScene);
    BYTE started = startLevel(useChapter, g_launchScene);
    DWORD ms1 = 0;
    ReadDword(kMainState, &ms1);
    Log("play: after save-path start state=%lu", (unsigned long)ms1);
    if (!started) {
        Log("play: save-path level start refused scene '%s'", g_launchScene);
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        CleanupSession("snapshot level start failed");
        return;
    }
    Log("play: snapshot level load requested for '%s'", g_launchScene);
}

void OnFrameTick(DWORD caller) {
    (void)caller;
    if (!g_sessionActive) {
        ProcessCapture();
        return;
    }
    DWORD ms = 0;
    ReadDword(kMainState, &ms);
    if (g_snapshotPendingLaunch) {
        if (ms == 10) {
            LaunchFromSnapshot();
            return;
        }
        g_snapshotPendingLaunch = false;
    }
    if (g_sceneSaved && ms != 10) RestoreSceneLiteral();
    if (ms == 10) {
        if (g_transitionPending) CleanupSession("returned to menu");
        return; // still in the front end before the launch action is served
    }
    if (g_hideGameplay) {
        const char *why = nullptr;
        if (!g_sessionActive || g_transitionPending) why = "session ending";
        else if (g_streamCreateFailed) why = "stream create failed";
        else if (ms == 1) {
            if (!g_hideStartTick) g_hideStartTick = GetTickCount();
            DWORD doneType = 0;
            ReadDword(0xe7f140, &doneType);
            if (doneType != 0 && !g_otherBranchLogged) {
                g_otherBranchLogged = true;
                Log("play: state 1 branch is 5dab40 (doneType byte=0x%lx) - render gate not on this path",
                    (unsigned long)(doneType & 0xff));
            }
            if (GetTickCount() - g_hideStartTick > 10000) why = "timeout";
        }
        if (why) {
            InterlockedExchange(&g_hideGameplay, 0);
            g_hideStartTick = 0;
            Log("play: gameplay render resumed (%s)", why);
        }
    }
    if (g_transitionPending) return;

    DWORD myCine = 0;
    if (g_handle && g_streamPtr) {
        SlotFindFn slotFind = reinterpret_cast<SlotFindFn>(kSlotFind);
        DWORD slot = slotFind(g_handle);
        DWORD slotStream = 0;
        if (!slot || !ReadDword(slot + 0x10, &slotStream) || slotStream != g_streamPtr) {
            Log("play: stream slot lost (handle=0x%lx stream=0x%08lx)",
                (unsigned long)g_handle, (unsigned long)g_streamPtr);
            g_handle = 0;
            g_streamPtr = 0;
            g_streamLostTick = GetTickCount();
        } else {
            ReadDword(slotStream + 0x77c, &myCine);
        }
    }
    if (g_streamPtr) {
        DWORD state = 0, armed = 0, c8 = 0;
        ReadDword(g_streamPtr + 0x18, &state);
        DWORD cine = 0;
        ReadDword(g_streamPtr + 0x77c, &cine);
        if (cine) {
            if (Readable(cine + 0xdd, 1)) armed = *reinterpret_cast<const volatile BYTE *>(cine + 0xdd);
            if (Readable(cine + 0xc8, 1)) c8 = *reinterpret_cast<const volatile BYTE *>(cine + 0xc8);
        }
        if ((int)state != g_lastState || (int)armed != g_lastArmed) {
            g_lastState = (int)state;
            g_lastArmed = (int)armed;
            Log("play: stream state=%lu cine=0x%08lx armed=%lu c8=%lu activated=%ld hidden_frames=%ld",
                (unsigned long)state, (unsigned long)cine, (unsigned long)armed, (unsigned long)c8,
                (long)g_activated, (long)g_hideSkips);
        }
        if (g_hideGameplay && g_activated && (state == 4 || state == 5 || state == 6) && armed) {
            InterlockedExchange(&g_hideGameplay, 0);
            g_hideStartTick = 0;
            Log("play: cutscene playing (state=%lu, cine armed) - render resumed after %ld hidden frame(s)",
                (unsigned long)state, (long)g_hideSkips);
        }
    }

    DWORD gc = 0;
    ReadDword(kGlobalCine, &gc);
    if (gc != 0) {
        g_cutsceneActive = true;
        if (myCine == 0 || gc != myCine) {
            if (!g_otherCutsceneSeen)
                Log("play: scene cutscene active (cine=0x%08lx)", (unsigned long)gc);
            g_otherCutsceneSeen = true;
            if (g_hideGameplay) {
                InterlockedExchange(&g_hideGameplay, 0);
                g_hideStartTick = 0;
                Log("play: gameplay render resumed (scene cutscene active)");
            }
        }
    } else if (g_cutsceneActive) {
        if (g_activated || g_otherCutsceneSeen) {
            RequestFrontEnd("cutscene finished (globalCine=0)");
            return;
        }
        g_cutsceneActive = false; // pending stream was stopped before activation
    }

    if (!g_streamCreated) StartStreamIfLoaded();
    if (!g_activated && g_handle) ActivateStreamIfReady();
    else if (g_streamCreated && !g_handle && !g_cutsceneActive) {
        DWORD now = GetTickCount();
        if (!g_streamLostTick) g_streamLostTick = now;
        else if (now - g_streamLostTick > 5000) RequestFrontEnd("cutscene stream lost");
    }
}

void OnDoneTypeRedirect() {
    Log("play: cutscene ended (transition directed to front-end, doneType 2)");
    BYTE special = 0;
    if (Readable(kSpecialLoadByte, 1)) {
        special = *reinterpret_cast<const volatile BYTE *>(kSpecialLoadByte);
        if (special) {
            WriteByte(kSpecialLoadByte, 0);
            Log("play: cleared special loading-screen byte 0xfae8db (skipped l1_seatop Present screen)");
        }
    }
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 1);
    CloseStream();
}

// ------------------------------------------------------------------ hooks

__declspec(naked) void F0Stub() {
    __asm {
        pushad
        pushfd
        push ecx
        call OnUnlockableF0
        add esp, 4
        popfd
        popad
        mov eax, 0x00778aa0
        call eax
        mov ecx, dword ptr [esp + 0x10]
        mov byte ptr [ecx], al
        ret
    }
}

__declspec(naked) void CallFunctionStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 44]
        push dword ptr [esp + 44]
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_callTramp]
    }
}

__declspec(naked) void CallLeaveStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 44]
        push dword ptr [esp + 44]
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_callLeaveTramp]
    }
}

__declspec(naked) void ScriptCallStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 40]
        push 0
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_scriptCallTramp]
    }
}

__declspec(naked) void Action8Stub() {
    __asm {
        cmp dword ptr [g_actionArmed], 0
        je normal_action
        pushad
        pushfd
        call OnAction8Forced
        popfd
        popad
        mov ecx, 8
        mov eax, 0x005dae70
        jmp eax
    normal_action:
        mov eax, 0x00fae8da
        movzx ecx, byte ptr [eax]
        mov eax, 0x005dae70
        jmp eax
    }
}

__declspec(naked) void FrameTickStub() {
    __asm {
        cmp dword ptr [g_sessionActive], 0
        jne do_tick
        cmp dword ptr [g_capturePending], 0
        je tick_pass
    do_tick:
        pushad
        pushfd
        push dword ptr [esp + 36]
        call OnFrameTick
        add esp, 4
        popfd
        popad
    tick_pass:
        fld dword ptr [esp + 4]
        push ecx
        mov eax, 0x0047afd5
        jmp eax
    }
}

__declspec(naked) void StreamCreateStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 40]
        call OnStreamCreate
        add esp, 4
        popfd
        popad
        jmp dword ptr [g_streamCreateTramp]
    }
}

__declspec(naked) void DoneTypeStub() {
    __asm {
        cmp dword ptr [g_redirectDone], 0
        je done_pass
        pushad
        pushfd
        call OnDoneTypeRedirect
        popfd
        popad
        mov dword ptr [esp + 4], 2
    done_pass:
        jmp dword ptr [g_doneTramp]
    }
}

__declspec(naked) void BlockMusicAStub() {
    __asm {
        cmp dword ptr [g_musicBlocked], 0
        je pass_music_a
        xor eax, eax
        ret
    pass_music_a:
        jmp dword ptr [g_musicATramp]
    }
}

__declspec(naked) void BlockMusicBStub() {
    __asm {
        cmp dword ptr [g_musicBlocked], 0
        je pass_music_b
        xor eax, eax
        ret
    pass_music_b:
        jmp dword ptr [g_musicBTramp]
    }
}

// Replaces the call 0x5da1c0 at 0x5e000e inside the state 1 frame handler 0x5dffe0. While a gallery cutscene is
// still loading its stream, the render/UI-present call is skipped (the last presented loading-screen frame stays
// on screen); once the cutscene is activated the call runs normally. The pushed argument is cleaned by the
// original add esp,4 at 0x5e0018.
__declspec(naked) void RenderGateStub() {
    __asm {
        cmp dword ptr [g_hideGameplay], 0
        jne hide_render
        mov eax, 0x005da1c0
        call eax
        push 0x005e0013
        ret
    hide_render:
        inc dword ptr [g_hideSkips]
        mov eax, 0x005cebc0
        push 0
        call eax
        add esp, 4
        mov eax, 0x005c5a30
        push 1
        call eax
        add esp, 4
        push 0x005e0013
        ret
    }
}

struct GuardSite {
    DWORD va;
    const BYTE *bytes;
    size_t len;
    const char *name;
};

bool ValidateSites() {
    const GuardSite sites[] = {
        {kF0Site, kF0Bytes, sizeof(kF0Bytes), "unlockablecinematic f0"},
        {kCallSite, kCallBytes, sizeof(kCallBytes), "VM call helper"},
        {kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes), "VM leave-loop call helper"},
        {kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes), "C++ script call helper"},
        {kAction8Site, kAction8Bytes, sizeof(kAction8Bytes), "front-end action dispatch"},
        {kFrameTickSite, kFrameTickBytes, sizeof(kFrameTickBytes), "frame tick"},
        {kStreamCreateSite, kStreamCreateBytes, sizeof(kStreamCreateBytes), "stream create"},
        {kDoneTypeSite, kDoneTypeBytes, sizeof(kDoneTypeBytes), "transition request"},
        {kMusicASite, kMusicBytes, sizeof(kMusicBytes), "music stream creator"},
        {kMusicBSite, kMusicBytes, sizeof(kMusicBytes), "ambience stream creator"},
        {kRenderCallSite, kRenderCallBytes, sizeof(kRenderCallBytes), "state 1 render call"},
        {kMovieSite, kMovieOrig, sizeof(kMovieOrig), "movie start"},
        {kSceneSite, kSceneOrig, kSceneLen, "initial scene string"},
    };
    for (size_t i = 0; i < sizeof(sites) / sizeof(sites[0]); ++i) {
        if (!Holds(sites[i].va, sites[i].bytes, sites[i].len)) {
            Log("refused: bytes at 0x%08lx (%s) differ - nothing patched",
                (unsigned long)sites[i].va, sites[i].name);
            return false;
        }
    }
    return true;
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    strcpy(g_logPath, ini);
    strcpy(g_logPath + (dot - ini), ".log");
    strcpy(g_stateDir, g_logPath);
    char *stateDot = strrchr(g_stateDir, '.');
    if (stateDot) strcpy(stateDot, ".states");
    strcpy(dot, ".ini");
    g_enabled = GetPrivateProfileIntA("Cinematics", "Enabled", 0, ini) != 0;
    Log("TruCinematics %s - Enabled %d", kVersion, g_enabled ? 1 : 0);
    if (!g_enabled) {
        Log("disabled in the ini - nothing patched");
        return;
    }
    if (!ValidateSites()) return;
    bool ok = true;
    if (!HookJump(kF0Site, kF0Bytes, sizeof(kF0Bytes), reinterpret_cast<void *>(&F0Stub), &g_f0Tramp)) ok = false;
    if (!HookJump(kCallSite, kCallBytes, sizeof(kCallBytes), reinterpret_cast<void *>(&CallFunctionStub), &g_callTramp)) ok = false;
    if (!HookJump(kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes), reinterpret_cast<void *>(&CallLeaveStub), &g_callLeaveTramp)) ok = false;
    if (!HookJump(kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes), reinterpret_cast<void *>(&ScriptCallStub), &g_scriptCallTramp)) ok = false;
    if (!HookJump(kAction8Site, kAction8Bytes, sizeof(kAction8Bytes), reinterpret_cast<void *>(&Action8Stub), &g_actionTramp)) ok = false;
    if (!HookJump(kFrameTickSite, kFrameTickBytes, sizeof(kFrameTickBytes), reinterpret_cast<void *>(&FrameTickStub), &g_frameTramp)) ok = false;
    if (!HookJump(kStreamCreateSite, kStreamCreateBytes, sizeof(kStreamCreateBytes), reinterpret_cast<void *>(&StreamCreateStub), &g_streamCreateTramp)) ok = false;
    if (!HookJump(kDoneTypeSite, kDoneTypeBytes, sizeof(kDoneTypeBytes), reinterpret_cast<void *>(&DoneTypeStub), &g_doneTramp)) ok = false;
    if (!HookJump(kMusicASite, kMusicBytes, sizeof(kMusicBytes), reinterpret_cast<void *>(&BlockMusicAStub), &g_musicATramp)) ok = false;
    if (!HookJump(kMusicBSite, kMusicBytes, sizeof(kMusicBytes), reinterpret_cast<void *>(&BlockMusicBStub), &g_musicBTramp)) ok = false;
    if (!HookJump(kRenderCallSite, kRenderCallBytes, sizeof(kRenderCallBytes), reinterpret_cast<void *>(&RenderGateStub), &g_renderGateTramp)) ok = false;
    if (!ok) {
        Log("refused: hook installation failed (%lu)", GetLastError());
        return;
    }
    g_enabled = true;
    Log("on: 11 guarded hooks installed (f0, 3 script calls, action8, frame tick, stream create, done type, music A/B, render gate); movie/scene sites guarded");
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
