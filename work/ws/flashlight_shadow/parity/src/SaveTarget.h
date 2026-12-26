// Test pictures: a render target of the scene as a 24-bit BMP. Slow (one frame stutters), so only for a few pictures.
// No game types, shared by the test builds that need a before / after pair.
#pragma once
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <vector>

inline bool SaveTarget(IDirect3DDevice9 *dev, IDirect3DSurface9 *rt, const char *path) {
    D3DSURFACE_DESC d = {};
    if (FAILED(rt->GetDesc(&d)) || (d.Format != D3DFMT_A8R8G8B8 && d.Format != D3DFMT_X8R8G8B8)) return false;
    IDirect3DSurface9 *sys = nullptr;
    if (FAILED(dev->CreateOffscreenPlainSurface(d.Width, d.Height, d.Format, D3DPOOL_SYSTEMMEM, &sys, nullptr))) return false;
    D3DLOCKED_RECT lr = {};
    bool ok = SUCCEEDED(dev->GetRenderTargetData(rt, sys)) && SUCCEEDED(sys->LockRect(&lr, nullptr, D3DLOCK_READONLY));
    if (ok) {
        const DWORD row = (d.Width * 3 + 3) & ~3u, size = row * d.Height;
        std::vector<BYTE> out(54 + size);
        BYTE *h = out.data();
        const DWORD head[13] = {54 + size, 0, 54, 40, d.Width, d.Height, 1 | 24 << 16, 0, size, 2835, 2835, 0, 0};
        h[0] = 'B'; h[1] = 'M';
        memcpy(h + 2, head, sizeof(head));
        for (UINT y = 0; y < d.Height; ++y) {               // BMP rows run bottom-up
            const BYTE *s = static_cast<const BYTE *>(lr.pBits) + (d.Height - 1 - y) * lr.Pitch;
            BYTE *t = h + 54 + y * row;
            for (UINT x = 0; x < d.Width; ++x) { t[3 * x] = s[4 * x]; t[3 * x + 1] = s[4 * x + 1]; t[3 * x + 2] = s[4 * x + 2]; }
        }
        sys->UnlockRect();
        FILE *f = nullptr;
        ok = !fopen_s(&f, path, "wb") && f;
        if (ok) { ok = fwrite(out.data(), 1, out.size(), f) == out.size(); fclose(f); }
    }
    sys->Release();
    return ok;
}
