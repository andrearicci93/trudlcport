// TruCinematics 0.1 - optional enhancement extra for Tomb Raider: Underworld (Steam PC 1.1, x86).
// MIT License (see LICENSE in the repository root).
//
// Makes the orphaned pre-release CINEMATICS gallery in generalbank Script 116 play its entries as the real
// in-game cutscene streams (cinstream\<name>.drm + .mul) instead of doing nothing:
//  - generalbank Script 7 f8 normally selects Script 110 (TRAILERS & CREDITS) in its list entry word
//    0x10000b58. On the first call of Script 7 f8 the plugin changes that word in memory to 0x10000b54
//    (Script 116), without touching generalbank.drm. The word is checked before it is written.
//  - Script 116 f13 is the function that shows the dead-end warning text when an unlocked gallery entry is
//    confirmed. The plugin launches the selected stream and replaces f13's first bytecode word by a
//    return (0x7b000000) so the warning panel is not shown. Script 116's lock checks stay untouched.
//  - The selected gallery index is captured from the native `unlockablecinematic` f0 handler (0x79da00).
//    The runtime record (0x5d6700(index), record + 0xc = name string) gives the stream name.
//  - Playback uses the game's own stream manager: 5b2460(name, 0) opens the stream and 5b2520(handle)
//    activates it. The game's frame tick (0x47afd0 -> 5904d0) and frame draw (0x5da132 -> 454bc0) then
//    update and show the stream; no separate renderer is needed.
//
// The only exe code patched is four guarded jmp detours:
//   0x79da04 (5 bytes, the call to 778b70 inside unlockablecinematic f0) -> F0Stub
//   0x57ad10 (6 bytes, prologue of the VM self/virtual call helper) -> CallFunctionStub
//   0x57af00 (5 bytes, prologue of its leave-loop variant) -> CallLeaveStub
//   0x57b380 (6 bytes, prologue of the C++ -> script callback helper) -> ScriptCallStub
// All sites are compared byte for byte before anything is written; with Enabled=0 nothing is patched.
// Enabled in TruCinematics.ini decides at start.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

namespace {

const char kVersion[] = "0.1";

// exe sites (image base 0x400000)
const DWORD kF0Site = 0x0079da04;   // call 0x778b70 inside unlockablecinematic f0 handler 0x79da00
const BYTE kF0Bytes[5] = {0xe8, 0x67, 0xb1, 0xfd, 0xff};
const DWORD kUnlockableF0 = 0x00778b70;
const DWORD kCallSite = 0x0057ad10; // VM call helper: push ecx; push ebx; push ebp; lea eax,[ecx+0x10]
const BYTE kCallBytes[6] = {0x51, 0x53, 0x55, 0x8d, 0x41, 0x10};
const DWORD kCallLeaveSite = 0x0057af00; // leave-loop variant: push ebx; push ebp; push esi; mov ebx,ecx
const BYTE kCallLeaveBytes[5] = {0x53, 0x55, 0x56, 0x8b, 0xd9};
const DWORD kScriptCallSite = 0x0057b380; // C++ -> script call: push ebp; push esi; mov esi,[esp+0xc]
const BYTE kScriptCallBytes[6] = {0x55, 0x56, 0x8b, 0x74, 0x24, 0x0c};

// engine functions used by the plugin (all cdecl unless noted)
const DWORD kSlotFind = 0x005b2240;    // slot* (handle): scans the 8 stream slots
const DWORD kStreamOf = 0x005b2280;    // stream* (handle)
const DWORD kStreamCreate = 0x005b2460; // handle (name, word)
const DWORD kStreamActivate = 0x005b2520; // void (handle)
const DWORD kUnlockCount = 0x005d66c0; // count of the unlockablecinematic record table
const DWORD kUnlockRecord = 0x005d6700; // record* (index), stride 0x1c, +0xc = name string

// generalbank Script 7 f8: word 0x10000b58 (select member 0xb58, Script 110) -> 0x10000b54 (Script 116)
const DWORD kScript7 = 7;
const WORD kScript7F8Vt = 17;
const DWORD kScript7Word = 0x10000b58;
const DWORD kScript7Redirect = 0x10000b54;

// generalbank Script 116 f13: first two bytecode words (line 0xc5; member_addr 0x1a4)
const DWORD kScript116 = 116;
const WORD kScript116F13Vt = 38;
const DWORD kF13Word0 = 0x000000c5;
const DWORD kF13Word1 = 0x0f0001a4;
const DWORD kReturnWord = 0x7b000000;

typedef DWORD (__cdecl *SlotFindFn)(DWORD handle);
typedef DWORD (__cdecl *StreamOfFn)(DWORD handle);
typedef DWORD (__cdecl *StreamCreateFn)(const char *name, DWORD word);
typedef void (__cdecl *StreamActivateFn)(DWORD handle);
typedef DWORD (__cdecl *UnlockCountFn)();
typedef void *(__cdecl *UnlockRecordFn)(int index);

char g_logPath[MAX_PATH];
bool g_enabled = false;
bool g_f13Suppressed = false;
bool g_script7Logged = false;
int g_selectedIndex = -1;
DWORD g_lastHandle = 0;
volatile LONG g_busy = 0;
DWORD g_f0Tramp = 0;
DWORD g_callTramp = 0;
DWORD g_callLeaveTramp = 0;
DWORD g_scriptCallTramp = 0;

void Log(const char *fmt, ...) {
    if (!g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(f, "[%04u-%02u-%02u %02u:%02u:%02u] ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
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

bool HookJump(DWORD site, const BYTE *orig, size_t len, void *stub, DWORD *tramp) {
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

// ------------------------------------------------------------------ hooks

bool OverwriteWithReturn(DWORD funcEntry) {
    DWORD code = 0;
    if (!ReadDword(funcEntry + 0x18, &code) || !Readable(code, 8)) return false;
    DWORD w0 = 0, w1 = 0;
    ReadDword(code, &w0);
    ReadDword(code + 4, &w1);
    if (w0 == kReturnWord) return true; // already suppressed
    if (w0 != kF13Word0 || w1 != kF13Word1) {
        Log("Script 116 f13: unexpected first words %08lx %08lx - warning not suppressed", (unsigned long)w0, (unsigned long)w1);
        return false;
    }
    DWORD ret = kReturnWord;
    if (!WriteBytes(code, &ret, sizeof(ret))) {
        Log("Script 116 f13: could not write return word at 0x%08lx", (unsigned long)code);
        return false;
    }
    Log("Script 116 f13: first bytecode word 0x%08lx -> 0x7b000000 (warning panel suppressed)", (unsigned long)w0);
    return true;
}

bool StreamIsPlaying() {
    if (!g_lastHandle) return false;
    SlotFindFn slotFind = reinterpret_cast<SlotFindFn>(kSlotFind);
    DWORD slot = slotFind(g_lastHandle);
    if (!slot) {
        g_lastHandle = 0;
        return false;
    }
    DWORD stream = 0;
    if (!ReadDword(slot + 0x10, &stream) || !stream) {
        g_lastHandle = 0;
        return false;
    }
    DWORD state = 0;
    if (!ReadDword(stream + 0x18, &state)) return false;
    if (state >= 1 && state <= 4) return true;
    // finished, stopped or failed: let the game's slot housekeeping (5b22a0) release it
    g_lastHandle = 0;
    return false;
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

bool TryLaunchSelected() {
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
    ReadDword(record + 0x0c, &namePtr);
    char name[96];
    if (!ReadName(namePtr, name, sizeof(name))) {
        Log("gallery confirm: record %d has no usable name pointer (0x%08lx)", index, (unsigned long)namePtr);
        return false;
    }

    StreamCreateFn streamCreate = reinterpret_cast<StreamCreateFn>(kStreamCreate);
    StreamOfFn streamOf = reinterpret_cast<StreamOfFn>(kStreamOf);
    StreamActivateFn streamActivate = reinterpret_cast<StreamActivateFn>(kStreamActivate);
    DWORD handle = streamCreate(name, 0);
    DWORD stream = streamOf(handle);
    if (!stream) {
        Log("gallery confirm: stream '%s' could not be created (handle 0x%lx)", name, (unsigned long)handle);
        return false;
    }
    g_lastHandle = handle;
    Log("gallery confirm: item %d '%s' -> stream 0x%08lx, handle 0x%lx: activating", index, name,
        (unsigned long)stream, (unsigned long)handle);
    streamActivate(handle);
    return true;
}

void HandleGalleryConfirm(DWORD funcEntry) {
    if (!g_f13Suppressed) {
        if (StreamIsPlaying()) {
            // a stream is already on screen; keep suppressing the warning and do not restart it
            g_f13Suppressed = true;
        } else if (TryLaunchSelected()) {
            g_f13Suppressed = true;
        }
    }
    if (g_f13Suppressed) OverwriteWithReturn(funcEntry);
}

void PatchScript7Select(DWORD funcEntry) {
    DWORD code = 0;
    if (!ReadDword(funcEntry + 0x18, &code) || !code) return;
    DWORD count = 0;
    if (!ReadDword(code - 4, &count) || count < 16 || count > 100000) {
        Log("Script 7 f8: code count at 0x%08lx unavailable or wrong", (unsigned long)(code - 4));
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
                Log("Script 7 f8: word %lu already 0x10000b54 (gallery already selected)", (unsigned long)i);
            }
            return;
        }
    }
    Log("Script 7 f8: neither 0x10000b58 nor 0x10000b54 found in %lu code words", (unsigned long)count);
}

void __cdecl OnUnlockableF0(void *object) {
    if (!g_enabled || !object) return;
    DWORD index = 0;
    if (ReadDword(reinterpret_cast<DWORD>(object), &index) && index < 4096) {
        g_selectedIndex = static_cast<int>(index);
    }
}

void __cdecl OnCallFunction(DWORD arg1, DWORD funcEntry) {
    (void)arg1;
    if (!g_enabled) return;
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0) return;
    DWORD proto = 0;
    if (ReadDword(funcEntry, &proto) && Readable(proto, 8)) {
        WORD scriptId = 0, vtIndex = 0;
        if (ReadWord(proto, &scriptId) && ReadWord(proto + 6, &vtIndex)) {
            if (scriptId == kScript7 && vtIndex == kScript7F8Vt) {
                PatchScript7Select(funcEntry);
            } else if (scriptId == kScript116 && vtIndex == kScript116F13Vt) {
                HandleGalleryConfirm(funcEntry);
            }
        }
    }
    InterlockedExchange(&g_busy, 0);
}

// 0x79da04 is the original `call 0x778b70` inside unlockablecinematic f0; its caller has already loaded
// ecx = this at 0x79da00. The handler returns a byte and writes it through [esp+0x10].
__declspec(naked) void F0Stub() {
    __asm {
        pushad
        pushfd
        push ecx
        call OnUnlockableF0
        add esp, 4
        popfd
        popad
        mov eax, 0x00778b70
        call eax
        mov ecx, dword ptr [esp + 0x10]
        mov byte ptr [ecx], al
        ret
    }
}

// 0x57ad10 and 0x57af00 are the two VM call helpers (this/function entry in the first two stack args).
// Each trampoline replays the overwritten prologue and jumps back.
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

// 0x57b380 is called from engine code with (ecx = script object, stack arg1 = function entry).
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

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    strcpy(g_logPath, ini);
    strcpy(g_logPath + (dot - ini), ".log");
    strcpy(dot, ".ini");

    int enabled = GetPrivateProfileIntA("Cinematics", "Enabled", 0, ini);
    Log("TruCinematics %s - Enabled %d", kVersion, enabled);
    if (!enabled) {
        Log("disabled in the ini - nothing patched");
        return;
    }
    if (!Holds(kF0Site, kF0Bytes, sizeof(kF0Bytes)) || !Holds(kCallSite, kCallBytes, sizeof(kCallBytes)) ||
        !Holds(kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes)) ||
        !Holds(kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes))) {
        Log("refused: bytes at 0x%08lx / 0x%08lx / 0x%08lx / 0x%08lx differ - nothing patched",
            (unsigned long)kF0Site, (unsigned long)kCallSite, (unsigned long)kCallLeaveSite,
            (unsigned long)kScriptCallSite);
        return;
    }
    if (!HookJump(kF0Site, kF0Bytes, sizeof(kF0Bytes), reinterpret_cast<void *>(&F0Stub), &g_f0Tramp) ||
        !HookJump(kCallSite, kCallBytes, sizeof(kCallBytes), reinterpret_cast<void *>(&CallFunctionStub), &g_callTramp) ||
        !HookJump(kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes), reinterpret_cast<void *>(&CallLeaveStub),
                  &g_callLeaveTramp) ||
        !HookJump(kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes),
                  reinterpret_cast<void *>(&ScriptCallStub), &g_scriptCallTramp)) {
        Log("refused: hook installation failed (%lu)", GetLastError());
        return;
    }
    g_enabled = true;
    Log("on: unlockablecinematic f0 capture at 0x%08lx, script call hooks at 0x%08lx / 0x%08lx / 0x%08lx",
        (unsigned long)kF0Site, (unsigned long)kCallSite, (unsigned long)kCallLeaveSite,
        (unsigned long)kScriptCallSite);
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
