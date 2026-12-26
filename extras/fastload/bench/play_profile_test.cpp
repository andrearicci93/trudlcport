// Checks play_profile.h on a real Direct3D 9 device in a small hidden window: known numbers of draw calls, render
// targets and GPU work go in, the log must show them. It does not need the game.
#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <stdio.h>
#include <string>
#include <vector>
#include "play_profile.h"
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "d3d9.lib")

double Ms() { LARGE_INTEGER t, f; QueryPerformanceCounter(&t); QueryPerformanceFrequency(&f); return t.QuadPart * 1000.0 / f.QuadPart; }
DWORD WINAPI Sampler(void *) { for (;;) { Sleep(1); if (play::sampling) play::TakeSample(); } }

int main() {
    HWND w = CreateWindowA("STATIC", "play_profile_test", WS_OVERLAPPED, 0, 0, 512, 512, nullptr, nullptr, nullptr, nullptr);
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    D3DPRESENT_PARAMETERS pp = {};
    pp.Windowed = TRUE; pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.hDeviceWindow = w; pp.BackBufferWidth = pp.BackBufferHeight = 512;
    pp.BackBufferFormat = D3DFMT_X8R8G8B8; pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    IDirect3DDevice9 *d = nullptr;
    if (FAILED(d3d->CreateDevice(0, D3DDEVTYPE_HAL, w, D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_PUREDEVICE, &pp, &d))) return puts("no device"), 2;
    IDirect3DTexture9 *big = nullptr; IDirect3DSurface9 *bs = nullptr, *back = nullptr;
    d->CreateTexture(2048, 2048, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &big, nullptr);
    big->GetSurfaceLevel(0, &bs); d->GetRenderTarget(0, &back);
    play::log = fopen("play_profile_test.log", "w"); play::Now = Ms; play::unitName = "test";
    play::mainThread = OpenThread(THREAD_ALL_ACCESS, FALSE, GetCurrentThreadId());
    play::modes = {"normal", "nodraw", "free", "gpu", "sample"}; play::framesPerMode = 60; play::rounds = 2; play::stacks.reserve(100000);
    const BYTE *image = reinterpret_cast<const BYTE *>(GetModuleHandleA(nullptr));
    const IMAGE_NT_HEADERS *nt = reinterpret_cast<const IMAGE_NT_HEADERS *>(image + *reinterpret_cast<const LONG *>(image + 0x3c));
    play::codeFrom = reinterpret_cast<DWORD>(image) + nt->OptionalHeader.BaseOfCode; play::codeTo = play::codeFrom + nt->OptionalHeader.SizeOfCode;
    CreateThread(nullptr, 0, Sampler, nullptr, 0, nullptr);
    struct V { float x, y, z, w; DWORD c; } q[4] = {{0, 0, 0, 1, 0x20ffffff}, {2048, 0, 0, 1, 0x20ffffff}, {0, 2048, 0, 1, 0x20ffffff}, {2048, 2048, 0, 1, 0x20ffffff}};
    IDirect3DSwapChain9 *sc = nullptr; d->GetSwapChain(0, &sc);
    for (;;) {
        play::BeforeFrame(d);
        d->BeginScene();
        d->SetFVF(D3DFVF_XYZRHW | D3DFVF_DIFFUSE); d->SetRenderState(D3DRS_ALPHABLENDENABLE, TRUE);
        d->SetRenderTarget(0, bs);
        for (int i = 0; i < 40; ++i) d->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, q, sizeof(V));   // the heavy pass
        d->SetRenderTarget(0, back);
        for (int i = 0; i < 3; ++i) d->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, q, sizeof(V));
        d->EndScene();
        sc->Present(nullptr, nullptr, nullptr, nullptr, 0);
        if (play::AfterFrame()) break;
    }
    play::Finish(); fclose(play::log);
    // the log against what was drawn
    FILE *f = fopen("play_profile_test.log", "r");
    char line[1024]; int frames = 0, bad = 0, gpu = 0, samples = 0; double heavy = 0, light = 0;
    while (fgets(line, sizeof(line), f)) {
        char u[64], m[16]; int r; float t, p, up, re, dr, cr, g; unsigned n, pr, tg, c;
        if (sscanf(line, "F %63s %d %15s %f %f %f %f %f %f %f %u %u %u %u", u, &r, m, &t, &p, &up, &re, &dr, &cr, &g, &n, &pr, &tg, &c) == 14) {
            ++frames;
            if (n != 43 || pr != 86 || tg != 2 || c != 0) ++bad;
            if (!strcmp(m, "nodraw") && dr != 0) ++bad;
            if (!strcmp(m, "gpu") && g > 0) ++gpu;
        } else if (line[0] == 'G') {
            char *size = strstr(line, "x"); double ms = 0; unsigned fmt, k;
            if (size && sscanf(size, "x%*u %u %lf %u", &fmt, &ms, &k) == 3) (strstr(line, "2048x") ? heavy : light) += ms;
        }
        else if (line[0] == 'P') ++samples;
    }
    printf("frames %d (600 expected), wrong %d, frames with GPU time %d (120), 40 large quads %.3f ms, the rest %.3f ms, samples %d\n", frames, bad, gpu, heavy, light, samples);
    bool ok = frames == 600 && !bad && gpu > 100 && heavy > 5 * light && samples > 0;
    puts(ok ? "OK" : "FAIL");
    return ok ? 0 : 1;
}
