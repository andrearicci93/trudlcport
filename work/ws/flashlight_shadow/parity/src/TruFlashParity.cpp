// TruFlashParity.asi: the flashlight's shadow the way the Xbox does it, with one patched site (flash_parity_site.h).
// Test build for work/ws/flashlight_shadow: proof of the finding, meant as input for TruFlashShadow.
// The bytes are checked first; on any difference nothing is patched. In-memory only: removing the .asi undoes it.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "flash_parity_site.h"

namespace {

void Log(const char *ini, const char *text) {
    char path[MAX_PATH];
    strcpy_s(path, ini);
    strcpy_s(strrchr(path, '.'), 5, ".log");
    FILE *f = nullptr;
    if (fopen_s(&f, path, "w") || !f) return;
    fprintf(f, "TruFlashParity 0.1: %s\n", text);
    fclose(f);
}

void Install(HMODULE self) {
    using namespace flash_parity;
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    char *dot = n && n < MAX_PATH ? strrchr(ini, '.') : nullptr;
    if (!dot || strlen(dot) != 4) return;
    strcpy_s(dot, 5, ".ini");
    if (!GetPrivateProfileIntA("FlashParity", "Enabled", 0, ini)) return Log(ini, "off (Enabled=0)");
    bool texture = GetPrivateProfileIntA("FlashParity", "BeamTexture", 0, ini) != 0;
    BYTE *site = reinterpret_cast<BYTE *>(kSite);
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(site, &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) ||
        memcmp(site, kStock, kSize))
        return Log(ini, "0x5c9504 does not hold the expected bytes: nothing patched");
    DWORD old;
    if (!VirtualProtect(site, kSize, PAGE_EXECUTE_READWRITE, &old)) return Log(ini, "VirtualProtect failed: nothing patched");
    memcpy(site, texture ? kShadowTexture : kShadow, kSize);
    VirtualProtect(site, kSize, old, &old);
    FlushInstructionCache(GetCurrentProcess(), site, kSize);
    Log(ini, texture ? "active, beam texture kept" : "active");
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE self, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(self);
        Install(self);
    }
    return TRUE;
}
