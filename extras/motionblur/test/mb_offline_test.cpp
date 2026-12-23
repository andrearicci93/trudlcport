// Offline harness for TruMotionBlur (no game run, no game data in the repository). Build: build_test.bat. Usage:
//   mb_offline_test install EXE ASI [core|guard]   map EXE at its image base, load ASI with Enabled=1 Render=1 Probe=1,
//                                                   check the log and the patched sites; `core` / `guard` first flips one
//                                                   byte of a core site / a render guard: the plugin must refuse that part
//   mb_offline_test engine EXE                      the plugin's own capture, history and replay on fake engine objects,
//                                                   with the exe mapped, its matrix / palette / extras code run for real
//                                                   and a real D3D9 device (mb_engine_test.cpp)
//   mb_offline_test d3d                             D3D9 pure device (as the engine creates it): state block capture and
//                                                   apply, the plugin's shaders, INTZ depth copy, blur with no motion = copy
// Exit 0 = every check passed.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <string.h>
#include "../src/TruMotionBlurShaders.h"

static int g_fail;
static void Expect(bool ok, const char *what) {
    printf("%-4s %s\n", ok ? "ok" : "FAIL", what);
    if (!ok) ++g_fail;
}

// ---------------------------------------------------------------------------------------------------- install
// The image range of the exe is taken by heaps and stacks once a process runs, so the parent maps the exe into a
// suspended child (before its heaps exist), flips the byte of the chosen mode, and lets the child load the plugin.
static int MapIntoChild(const char *self, const char *exe, const char *asi, const char *mode) {
    HANDLE f = CreateFileA(exe, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (f == INVALID_HANDLE_VALUE) { printf("FAIL cannot open %s\n", exe); return 1; }
    DWORD n = GetFileSize(f, nullptr), got = 0;
    BYTE *file = static_cast<BYTE *>(VirtualAlloc(nullptr, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    ReadFile(f, file, n, &got, nullptr);
    CloseHandle(f);
    IMAGE_NT_HEADERS32 *nt = reinterpret_cast<IMAGE_NT_HEADERS32 *>(file + reinterpret_cast<IMAGE_DOS_HEADER *>(file)->e_lfanew);
    const DWORD base = nt->OptionalHeader.ImageBase, size = nt->OptionalHeader.SizeOfImage;
    BYTE *img = static_cast<BYTE *>(VirtualAlloc(nullptr, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    memcpy(img, file, nt->OptionalHeader.SizeOfHeaders);
    IMAGE_SECTION_HEADER *sec = IMAGE_FIRST_SECTION(nt);
    for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        const DWORD len = sec[i].Misc.VirtualSize && sec[i].Misc.VirtualSize < sec[i].SizeOfRawData ? sec[i].Misc.VirtualSize : sec[i].SizeOfRawData;
        memcpy(img + sec[i].VirtualAddress, file + sec[i].PointerToRawData, len);
    }
    if (!strcmp(mode, "core")) img[0x512f34 - base] ^= 1;          // scene list 0x400 prologue
    if (!strcmp(mode, "guard")) img[0x50efb6 - base] ^= 1;         // DrawIndexedPrimitive arguments
    char cmd[3 * MAX_PATH + 64];
    sprintf_s(cmd, "\"%s\" child \"%s\" %s", self, asi, mode[0] ? mode : "-");
    STARTUPINFOA si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessA(self, cmd, nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) { printf("FAIL child\n"); return 1; }
    void *at = VirtualAllocEx(pi.hProcess, reinterpret_cast<void *>(base), size, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    SIZE_T wrote = 0;
    const bool ok = at == reinterpret_cast<void *>(base) && WriteProcessMemory(pi.hProcess, at, img, size, &wrote) && wrote == size;
    printf("%s %s at %08lx in the child (%lu bytes)\n", ok ? "mapped" : "FAIL could not map", exe, base, size);
    if (!ok) { TerminateProcess(pi.hProcess, 1); return 1; }
    ResumeThread(pi.hThread);
    WaitForSingleObject(pi.hProcess, 60000);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return static_cast<int>(code);
}

// a 5-byte call/jmp at `va` whose target lies inside the plugin
static bool HookedInto(DWORD va, HMODULE m) {
    const BYTE *p = reinterpret_cast<const BYTE *>(va);
    if (p[0] != 0xe8 && p[0] != 0xe9) return false;
    const DWORD to = va + 5 + *reinterpret_cast<const LONG *>(p + 1);
    const IMAGE_NT_HEADERS32 *nt = reinterpret_cast<const IMAGE_NT_HEADERS32 *>(reinterpret_cast<const BYTE *>(m) +
                                                                                 reinterpret_cast<const IMAGE_DOS_HEADER *>(m)->e_lfanew);
    return to >= reinterpret_cast<DWORD>(m) && to < reinterpret_cast<DWORD>(m) + nt->OptionalHeader.SizeOfImage;
}

int EngineTest();                      // mb_engine_test.cpp

static int Install(const char *asi, const char *mode) {
    Expect(*reinterpret_cast<const WORD *>(0x400000) == IMAGE_DOS_SIGNATURE, "exe image present at 0x400000");
    if (g_fail) return 1;
    char dir[MAX_PATH], dll[MAX_PATH], ini[MAX_PATH], log[MAX_PATH];
    GetTempPathA(MAX_PATH, dir);
    sprintf_s(dll, "%smb_offline_test_%lu.asi", dir, GetCurrentProcessId());
    strcpy_s(ini, dll); strcpy_s(strrchr(ini, '.'), 5, ".ini");
    strcpy_s(log, dll); strcpy_s(strrchr(log, '.'), 5, ".log");
    if (!CopyFileA(asi, dll, FALSE)) { printf("FAIL cannot copy %s\n", asi); return 1; }
    WritePrivateProfileStringA("MotionBlur", "Enabled", "1", ini);
    WritePrivateProfileStringA("MotionBlur", "Render", "1", ini);
    WritePrivateProfileStringA("MotionBlur", "Probe", "1", ini);
    DeleteFileA(log);
    HMODULE m = LoadLibraryA(dll);
    Expect(m != nullptr, "plugin loads");
    char text[4096] = {};
    HANDLE f = CreateFileA(log, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
    DWORD got = 0;
    if (f != INVALID_HANDLE_VALUE) { ReadFile(f, text, sizeof(text) - 1, &got, nullptr); CloseHandle(f); }
    printf("--- plugin log\n%s---\n", text);
    const DWORD core[] = {0x5bbbd5, 0x5bbe2a, 0x5bfe00, 0x50f4a0, 0x512f30}, probe = 0x5269b0, render[] = {0x522a10, 0x5223f0};
    if (!strcmp(mode, "core")) {
        Expect(strstr(text, "nothing patched") != nullptr, "core mismatch: log says nothing patched");
        bool none = true;
        for (DWORD va : core) none &= !HookedInto(va, m);
        for (DWORD va : render) none &= !HookedInto(va, m);
        Expect(none && !HookedInto(probe, m), "core mismatch: no site written");
    } else {
        bool all = true;
        for (DWORD va : core) all &= HookedInto(va, m);
        Expect(all, "core sites hooked into the plugin");
        Expect(HookedInto(probe, m), "probe site hooked (Probe=1)");
        const bool armed = !strcmp(mode, "guard") ? false : true;
        bool r = true;
        for (DWORD va : render) r &= HookedInto(va, m) == armed;
        Expect(r, armed ? "reset / release sites hooked" : "guard mismatch: reset / release sites left alone");
        Expect(strstr(text, armed ? "pass armed" : "pass off") != nullptr, armed ? "log: pass armed" : "log: pass off");
        if (!armed) Expect(strstr(text, "render guard 0x0050efb1") != nullptr, "log names the guard that differs");
        if (armed) {
            // run two hooks through their trampolines on fake engine objects (both take the engine's early exits)
            static DWORD dm[0x100], scene[0x200];
            *reinterpret_cast<DWORD *>(0xad75e4) = reinterpret_cast<DWORD>(dm);      // PCDeviceManager*: no renderer
            typedef void(__fastcall *ReleaseFn)(void *, void *, DWORD);
            typedef void(__fastcall *SceneFn)(void *);
            reinterpret_cast<ReleaseFn>(0x5223f0)(dm, nullptr, 0xfffffffcu);         // device +0x20 = 0: stores +0x10, ret 4
            Expect(dm[0x10 / 4] == 0xfffffffcu, "device release hook -> plugin -> trampoline -> original (argument and ret 4 intact)");
            for (int i = 0; i < 600; ++i) reinterpret_cast<SceneFn>(0x512f30)(scene);    // main scene (+0x1c0 = 0), no water
            f = CreateFileA(log, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
            got = 0;
            memset(text, 0, sizeof(text));
            if (f != INVALID_HANDLE_VALUE) { ReadFile(f, text, sizeof(text) - 1, &got, nullptr); CloseHandle(f); }
            const char *r600 = strstr(text, " R 600 frames: batches captured 0 (skinned 0), drawn 0");
            if (r600) printf("     %.*s\n", static_cast<int>(strcspn(r600, "\r\n")), r600 + 1);
            Expect(r600 != nullptr, "600 calls of the list 0x400 hook -> one summary line, nothing captured, nothing drawn");
        }
    }
    if (m) FreeLibrary(m);
    DeleteFileA(dll); DeleteFileA(ini); DeleteFileA(log);
    return g_fail ? 1 : 0;
}

// ---------------------------------------------------------------------------------------------------- d3d
static const UINT W = 64, H = 48;
static const D3DFORMAT INTZ = static_cast<D3DFORMAT>(MAKEFOURCC('I', 'N', 'T', 'Z'));

static bool ReadBack(IDirect3DDevice9 *dev, IDirect3DSurface9 *rt, D3DFORMAT fmt, DWORD *out) {
    IDirect3DSurface9 *sys = nullptr;
    D3DLOCKED_RECT lr = {};
    bool ok = SUCCEEDED(dev->CreateOffscreenPlainSurface(W, H, fmt, D3DPOOL_SYSTEMMEM, &sys, nullptr)) &&
              SUCCEEDED(dev->GetRenderTargetData(rt, sys)) && SUCCEEDED(sys->LockRect(&lr, nullptr, D3DLOCK_READONLY));
    if (ok) {
        for (UINT y = 0; y < H; ++y) memcpy(out + y * W, static_cast<BYTE *>(lr.pBits) + y * lr.Pitch, W * 4);
        sys->UnlockRect();
    }
    if (sys) sys->Release();
    return ok;
}

struct Vtx { float x, y, z; short n[4]; };

static int D3D() {
    HWND wnd = CreateWindowA("STATIC", "mb", WS_POPUP, 0, 0, W, H, nullptr, nullptr, nullptr, nullptr);
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    D3DPRESENT_PARAMETERS pp = {};
    pp.BackBufferWidth = W; pp.BackBufferHeight = H; pp.BackBufferFormat = D3DFMT_X8R8G8B8; pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.hDeviceWindow = wnd; pp.Windowed = TRUE;
    IDirect3DDevice9 *dev = nullptr;
    HRESULT hr = d3d ? d3d->CreateDevice(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, wnd, D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_PUREDEVICE, &pp, &dev) : E_FAIL;
    Expect(SUCCEEDED(hr), "pure HAL device (D3DCREATE_HARDWARE_VERTEXPROCESSING | PUREDEVICE = 0x50, as the engine)");
    if (FAILED(hr)) return 1;
    IDirect3DStateBlock9 *sb = nullptr;
    Expect(SUCCEEDED(dev->CreateStateBlock(D3DSBT_ALL, &sb)), "CreateStateBlock(D3DSBT_ALL) on the pure device");
    IDirect3DVertexShader9 *vsR = nullptr, *vsC = nullptr; IDirect3DPixelShader9 *psB = nullptr, *psC = nullptr, *psP = nullptr;
    IDirect3DVertexShader9 *vsW = nullptr;
    Expect(SUCCEEDED(dev->CreateVertexShader(g_vs_mb_rigid, &vsR)), "runtime accepts vs_mb_rigid");
    Expect(SUCCEEDED(dev->CreateVertexShader(g_vs_mb_w4, &vsW)), "runtime accepts vs_mb_w4 (skinned)");
    if (vsW) { vsW->Release(); vsW = nullptr; }
    Expect(SUCCEEDED(dev->CreateVertexShader(g_vs_mb_w1, &vsW)), "runtime accepts vs_mb_w1 (skinned, 1 weight)");
    if (vsW) vsW->Release();
    if (!vsR) return 1;                                                                   // nothing below can be drawn
    Expect(SUCCEEDED(dev->CreateVertexShader(g_vs_mb_copy, &vsC)), "runtime accepts vs_mb_copy");
    Expect(SUCCEEDED(dev->CreatePixelShader(g_ps_mb_raw, &psB)), "runtime accepts ps_mb_raw");
    Expect(SUCCEEDED(dev->CreatePixelShader(g_ps_mb_copy, &psC)), "runtime accepts ps_mb_copy");
    DWORD broken[8];
    memcpy(broken, g_ps_mb_copy, sizeof(broken)); broken[0] = 0xffff0400;                    // ps_4_0: not D3D9 bytecode
    Expect(FAILED(dev->CreatePixelShader(broken, &psP)), "runtime refuses a broken shader (harness sanity)");
    IDirect3DTexture9 *zt = nullptr, *colour = nullptr, *depth = nullptr, *src = nullptr;
    IDirect3DSurface9 *zs = nullptr, *colourS = nullptr, *depthS = nullptr, *srcS = nullptr, *ztBack = nullptr;
    bool ok = SUCCEEDED(dev->CreateTexture(W, H, 1, D3DUSAGE_DEPTHSTENCIL, INTZ, D3DPOOL_DEFAULT, &zt, nullptr)) &&
              SUCCEEDED(zt->GetSurfaceLevel(0, &zs)) &&
              SUCCEEDED(dev->CreateTexture(W, H, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &colour, nullptr)) &&
              SUCCEEDED(dev->CreateTexture(W, H, 1, D3DUSAGE_RENDERTARGET, D3DFMT_R32F, D3DPOOL_DEFAULT, &depth, nullptr)) &&
              SUCCEEDED(dev->CreateTexture(W, H, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &src, nullptr)) &&
              SUCCEEDED(colour->GetSurfaceLevel(0, &colourS)) && SUCCEEDED(depth->GetSurfaceLevel(0, &depthS)) &&
              SUCCEEDED(src->GetSurfaceLevel(0, &srcS));
    Expect(ok, "INTZ depth texture, A8R8G8B8 and R32F render targets");
    if (!ok) return 1;
    dev->SetRenderTarget(0, srcS);
    dev->SetDepthStencilSurface(zs);
    Expect(SUCCEEDED(zs->GetContainer(IID_IDirect3DTexture9, reinterpret_cast<void **>(&ztBack))) && ztBack == static_cast<void *>(zt),
           "INTZ depth-stencil surface -> its texture (GetContainer)");
    if (ztBack) ztBack->Release();
    dev->BeginScene();
    // scene: a colour pattern and depth 0.25
    dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER, 0x00000000, 0.25f, 0);
    D3DRECT r = {8, 8, 40, 30};
    dev->Clear(1, &r, D3DCLEAR_TARGET, 0xff20a0e0, 0.25f, 0);
    // state block round trip: change states the pass changes, Apply must bring the captured ones back
    dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_GREATER);
    dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_CW);
    Expect(SUCCEEDED(sb->Capture()), "state block Capture");
    // depth copy as the plugin does it (no depth-stencil bound while the INTZ texture is read)
    dev->SetRenderTarget(0, depthS);
    dev->SetDepthStencilSurface(nullptr);
    dev->SetRenderState(D3DRS_ZENABLE, D3DZB_FALSE);
    dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DVertexDeclaration9 *quadDecl = nullptr, *meshDecl = nullptr;
    const D3DVERTEXELEMENT9 qe[] = {{0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0}, D3DDECL_END()};
    const D3DVERTEXELEMENT9 me[] = {{0, 0, D3DDECLTYPE_FLOAT3, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
                                    {0, 12, D3DDECLTYPE_SHORT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_NORMAL, 0}, D3DDECL_END()};
    dev->CreateVertexDeclaration(qe, &quadDecl);
    dev->CreateVertexDeclaration(me, &meshDecl);
    dev->SetVertexDeclaration(quadDecl);
    dev->SetVertexShader(vsC); dev->SetPixelShader(psC);
    const float inv[4] = {1.0f / W, 1.0f / H, 0, 0};
    dev->SetPixelShaderConstantF(0, inv, 1);
    dev->SetTexture(0, zt);
    dev->SetSamplerState(0, D3DSAMP_MINFILTER, D3DTEXF_POINT); dev->SetSamplerState(0, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
    static const float quad[16] = {-1, 1, 0, 1, 1, 1, 0, 1, -1, -1, 0, 1, 1, -1, 0, 1};
    Expect(SUCCEEDED(dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, 16)), "depth copy draw");
    dev->SetTexture(0, nullptr);
    dev->SetRenderTarget(0, srcS);
    dev->SetDepthStencilSurface(zs);
    Expect(SUCCEEDED(sb->Apply()), "state block Apply");
    DWORD zf = 0, cm = 0;
    if (SUCCEEDED(dev->GetRenderState(D3DRS_ZFUNC, &zf)) && SUCCEEDED(dev->GetRenderState(D3DRS_CULLMODE, &cm)))
        Expect(zf == D3DCMP_GREATER && cm == D3DCULL_CW, "Apply restored the captured z func and cull mode");
    else
        printf("     (pure device refuses GetRenderState: restore not observable here)\n");
    // blur with no motion (previous = current): the object's pixels must come back as the copied colour
    Expect(SUCCEEDED(dev->StretchRect(srcS, nullptr, colourS, nullptr, D3DTEXF_POINT)), "StretchRect colour copy");
    dev->SetRenderState(D3DRS_ZENABLE, D3DZB_TRUE); dev->SetRenderState(D3DRS_ZWRITEENABLE, TRUE);
    dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL); dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
    dev->SetVertexDeclaration(meshDecl);
    dev->SetVertexShader(vsR); dev->SetPixelShader(psB);
    dev->SetTexture(0, colour); dev->SetTexture(1, depth);
    for (DWORD s = 0; s < 2; ++s) { dev->SetSamplerState(s, D3DSAMP_MINFILTER, D3DTEXF_POINT); dev->SetSamplerState(s, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
        dev->SetSamplerState(s, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP); dev->SetSamplerState(s, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP); }
    const float id[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1};
    const float s8[4] = {1, 0, 1.0f / 32512.0f, 0};
    dev->SetVertexShaderConstantF(0, id, 4); dev->SetVertexShaderConstantF(4, id, 4); dev->SetVertexShaderConstantF(8, s8, 1);
    dev->SetVertexShaderConstantF(11, id, 4); dev->SetVertexShaderConstantF(15, id, 4);
    const float ps[12] = {1.0f / W, 1.0f / H, 0, 0, W / 32.0f, -(H / 32.0f), 0, 0, 0, 0, 0, 0};
    dev->SetPixelShaderConstantF(0, ps, 3);
    const Vtx tri[6] = {{-0.6f, -0.6f, 0.1f, {0, 0, 32512, 0}}, {0.6f, -0.6f, 0.1f, {0, 0, 32512, 0}}, {-0.6f, 0.6f, 0.1f, {0, 0, 32512, 0}},
                        {0.6f, -0.6f, 0.1f, {0, 0, 32512, 0}}, {0.6f, 0.6f, 0.1f, {0, 0, 32512, 0}}, {-0.6f, 0.6f, 0.1f, {0, 0, 32512, 0}}};
    DWORD before[W * H], after[W * H], moved[W * H];
    dev->EndScene();
    ReadBack(dev, srcS, D3DFMT_A8R8G8B8, before);
    dev->BeginScene();
    Expect(SUCCEEDED(dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, 2, tri, sizeof(Vtx))), "blur draw (no motion)");
    dev->EndScene();
    ReadBack(dev, srcS, D3DFMT_A8R8G8B8, after);
    Expect(memcmp(before, after, sizeof(before)) == 0, "no motion: the blurred object equals the scene copy pixel for pixel");
    // harness sanity: with a different copy bound, the same draw must change the object's pixels (the draw is not a no-op)
    DWORD probe[W * H];
    dev->ColorFill(colourS, nullptr, 0xff00ff00);
    dev->BeginScene();
    dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, 2, tri, sizeof(Vtx));
    dev->EndScene();
    ReadBack(dev, srcS, D3DFMT_A8R8G8B8, probe);
    int green = 0;
    for (UINT i = 0; i < W * H; ++i) green += (probe[i] & 0xffffff) == 0x00ff00;
    printf("     sanity: %d pixels show the substituted copy\n", green);
    Expect(green > 300, "sanity: the blur draw writes the object's pixels from the copy");
    dev->BeginScene();
    dev->ColorFill(srcS, nullptr, 0);
    dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0x00000000, 0.25f, 0);
    dev->Clear(1, &r, D3DCLEAR_TARGET, 0xff20a0e0, 0.25f, 0);
    dev->Clear(0, nullptr, D3DCLEAR_ZBUFFER, 0, 0.25f, 0);
    dev->EndScene();
    ReadBack(dev, srcS, D3DFMT_A8R8G8B8, after);
    // motion: the previous frame one tenth of the screen to the left must change pixels at the pattern edges
    const float prev[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -0.2f, 0, 0, 1};
    dev->SetVertexShaderConstantF(4, prev, 4); dev->SetVertexShaderConstantF(15, prev, 4);
    dev->BeginScene();
    dev->StretchRect(srcS, nullptr, colourS, nullptr, D3DTEXF_POINT);
    dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, 2, tri, sizeof(Vtx));
    dev->EndScene();
    ReadBack(dev, srcS, D3DFMT_A8R8G8B8, moved);
    int changed = 0;
    for (UINT i = 0; i < W * H; ++i) changed += moved[i] != after[i];
    printf("     motion: %d of %u pixels changed\n", changed, W * H);
    Expect(changed > 0, "motion: the blur changes pixels (harness sees the effect)");
    DWORD dcopy[W * H];
    ReadBack(dev, depthS, D3DFMT_R32F, dcopy);
    float d0; memcpy(&d0, &dcopy[5 * W + 5], 4);
    printf("     depth copy texel: %.6f (cleared to 0.25)\n", d0);
    Expect(d0 > 0.2499f && d0 < 0.2501f, "INTZ depth copy reads the cleared depth");
    DWORD zfunc = 0;
    printf("     (pure device: GetRenderState %s)\n", SUCCEEDED(dev->GetRenderState(D3DRS_ZFUNC, &zfunc)) ? "works" : "refused");
    return g_fail ? 1 : 0;
}

int main(int argc, char **argv) {
    if (argc >= 4 && !strcmp(argv[1], "install")) return MapIntoChild(argv[0], argv[2], argv[3], argc > 4 ? argv[4] : "");
    if (argc >= 3 && !strcmp(argv[1], "engine")) return MapIntoChild(argv[0], argv[2], "-", "engine");
    if (argc >= 4 && !strcmp(argv[1], "child") && !strcmp(argv[3], "engine")) return EngineTest();
    if (argc >= 4 && !strcmp(argv[1], "child")) return Install(argv[2], strcmp(argv[3], "-") ? argv[3] : "");
    if (argc >= 2 && !strcmp(argv[1], "d3d")) return D3D();
    printf("usage: mb_offline_test install EXE ASI [core|guard] | engine EXE | d3d\n");
    return 2;
}
