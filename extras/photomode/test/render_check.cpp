// Offline check of the photo-mode UI drawing (0.3) through the plugin's own present hook: a Direct3D 9 device on a
// hidden window stands in for the game's, the plugin source is compiled in as is, and PresentDetour runs with a fake
// render context whose swap chain (+0x40) is the test device's. The engine globals the hook reads (the device manager
// 0xad75e4, the photo-mode state) lie in zeroed memory of the test image, linked at 0x400000 like state_check.
//   1. keyboard frame: the panel and the hint band darken the scene by the game's band alpha (0xb2), the selected row
//      is lighter, text is drawn, pixels outside stay untouched; every device state the overlay changes is back
//      (render target, depth surface, viewport, render / texture-stage / sampler states, texture, FVF);
//   2. pad frame: the hint bar changes, the A glyph is green;
//   3. screenshot requested: the screen gets the UI, the PNG written by the plugin's worker does not (checked by
//      render_check.py against the scene);
//   4. UI hidden (UiKey), 5. photo mode left, 6. game window in the background: nothing drawn, and the font texture
//      is released (device refcount); 7. the engine skips the present: nothing drawn.
// Usage: render_check.exe OUTDIR   (exit 0 = PASS; writes PNG files into OUTDIR). /DTRU_UI_BREAK_RESTORE builds a
// variant whose overlay does not put the device state back: it must FAIL (render_check.cmd).
#include "../src/TruPhotoMode.cpp"

#pragma comment(lib, "d3d9.lib")

namespace {

int g_fails;

void Expect(bool ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++g_fails;
}

// the engine globals (see state_check.cpp): the image is linked at 0x400000, this block lands on the addresses
unsigned char g_engine[0xc00000];
BYTE g_dm[0x200];  // the device manager: [+0x10] == 0 and byte [+0x15a] == 0 = the engine presents

bool Covered(DWORD va, DWORD size) {
    DWORD lo = reinterpret_cast<DWORD>(g_engine), hi = lo + sizeof(g_engine);
    if (va >= lo && va + size <= hi) return true;
    printf("%08lx is outside the test block %08lx..%08lx\n", va, lo, hi);
    return false;
}

const UINT kW = 1920, kH = 1080;
const DWORD kScene = 0xff648cb4;   // R 100, G 140, B 180
const DWORD kBlock = 0xffc83c28;   // a second colour, top right
IDirect3DDevice9 *g_dev;
DWORD g_screen[kW * kH];           // what the stub present "shows"
int g_presents;

bool ReadBack(DWORD *out) {
    IDirect3DSurface9 *back = nullptr, *sys = nullptr;
    D3DLOCKED_RECT lr = {};
    bool ok = SUCCEEDED(g_dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back)) &&
              SUCCEEDED(g_dev->CreateOffscreenPlainSurface(kW, kH, D3DFMT_X8R8G8B8, D3DPOOL_SYSTEMMEM, &sys, nullptr)) &&
              SUCCEEDED(g_dev->GetRenderTargetData(back, sys)) && SUCCEEDED(sys->LockRect(&lr, nullptr, D3DLOCK_READONLY));
    if (ok) {
        for (UINT y = 0; y < kH; ++y) memcpy(out + y * kW, static_cast<BYTE *>(lr.pBits) + y * lr.Pitch, kW * 4);
        sys->UnlockRect();
    }
    if (sys) sys->Release();
    if (back) back->Release();
    return ok;
}

int __fastcall StubPresent(void *, void *, RECT *, RECT *, HWND) {
    ++g_presents;
    if (!ReadBack(g_screen)) printf("read back failed\n");
    return 1;
}

void Scene() {
    IDirect3DSurface9 *back = nullptr;
    g_dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back);
    g_dev->SetRenderTarget(0, back);  // also resets the viewport to the whole back buffer
    back->Release();
    g_dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER, kScene, 1.0f, 0);
    D3DRECT r = {1700, 0, 1920, 120};
    g_dev->Clear(1, &r, D3DCLEAR_TARGET, kBlock, 1.0f, 0);
}

int Channel(DWORD c, int i) { return static_cast<int>((c >> (16 - 8 * i)) & 0xff); }  // 0 R, 1 G, 2 B
DWORD At2(int x, int y) { return g_screen[y * kW + x] | 0xff000000; }

// the scene behind a 0xb2 black layer: c * (1 - 178 / 255)
bool Darkened(DWORD got, DWORD scene, int tolerance) {
    for (int i = 0; i < 3; ++i) {
        int want = Channel(scene, i) * (255 - 0xb2) / 255;
        if (abs(Channel(got, i) - want) > tolerance) return false;
    }
    return true;
}

int Bright(int x0, int y0, int x1, int y1, int level) {
    int n = 0;
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x) {
            DWORD c = At2(x, y);
            if (Channel(c, 0) > level && Channel(c, 1) > level && Channel(c, 2) > level) ++n;
        }
    return n;
}

void WriteFn(void *ctx, void *data, int size) { fwrite(data, 1, size, static_cast<FILE *>(ctx)); }

void Save(const char *dir, const char *name, const DWORD *px) {
    char path[MAX_PATH];
    snprintf(path, sizeof(path), "%s\\%s", dir, name);
    unsigned char *rgb = static_cast<unsigned char *>(malloc(kW * kH * 3));
    for (UINT i = 0; i < kW * kH; ++i) {
        rgb[3 * i] = static_cast<unsigned char>(px[i] >> 16);
        rgb[3 * i + 1] = static_cast<unsigned char>(px[i] >> 8);
        rgb[3 * i + 2] = static_cast<unsigned char>(px[i]);
    }
    FILE *f = fopen(path, "wb");
    if (f) {
        stbi_write_png_to_func(WriteFn, f, kW, kH, 3, rgb, kW * 3);
        fclose(f);
    }
    free(rgb);
}

// sentinel device state, as a game could leave it before its present
IDirect3DSurface9 *g_otherTarget, *g_depth;
IDirect3DTexture9 *g_dummyTex;
const D3DVIEWPORT9 kViewport = {10, 20, 300, 200, 0.1f, 0.9f};

void Sentinels() {
    g_dev->SetRenderTarget(0, g_otherTarget);
    g_dev->SetDepthStencilSurface(g_depth);
    g_dev->SetViewport(&kViewport);
    g_dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
    g_dev->SetRenderState(D3DRS_ZENABLE, D3DZB_TRUE);
    g_dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_CW);
    g_dev->SetRenderState(D3DRS_SRCBLEND, D3DBLEND_ONE);
    g_dev->SetRenderState(D3DRS_SRGBWRITEENABLE, FALSE);
    g_dev->SetTextureStageState(0, D3DTSS_COLOROP, D3DTOP_SELECTARG2);
    g_dev->SetSamplerState(0, D3DSAMP_ADDRESSU, D3DTADDRESS_WRAP);
    g_dev->SetTexture(0, g_dummyTex);
    g_dev->SetFVF(D3DFVF_XYZ | D3DFVF_NORMAL);
}

bool SentinelsKept() {
    bool ok = true;
    IDirect3DSurface9 *rt = nullptr, *ds = nullptr;
    IDirect3DBaseTexture9 *tex = nullptr;
    g_dev->GetRenderTarget(0, &rt);
    g_dev->GetDepthStencilSurface(&ds);
    g_dev->GetTexture(0, &tex);
    ok = ok && rt == g_otherTarget && ds == g_depth && tex == g_dummyTex;
    if (rt) rt->Release();
    if (ds) ds->Release();
    if (tex) tex->Release();
    D3DVIEWPORT9 vp = {};
    g_dev->GetViewport(&vp);
    ok = ok && vp.X == kViewport.X && vp.Y == kViewport.Y && vp.Width == kViewport.Width && vp.Height == kViewport.Height;
    DWORD v = 0;
    g_dev->GetRenderState(D3DRS_ALPHABLENDENABLE, &v);
    ok = ok && v == FALSE;
    g_dev->GetRenderState(D3DRS_ZENABLE, &v);
    ok = ok && v == D3DZB_TRUE;
    g_dev->GetRenderState(D3DRS_CULLMODE, &v);
    ok = ok && v == D3DCULL_CW;
    g_dev->GetRenderState(D3DRS_SRCBLEND, &v);
    ok = ok && v == D3DBLEND_ONE;
    g_dev->GetTextureStageState(0, D3DTSS_COLOROP, &v);
    ok = ok && v == D3DTOP_SELECTARG2;
    g_dev->GetSamplerState(0, D3DSAMP_ADDRESSU, &v);
    ok = ok && v == D3DTADDRESS_WRAP;
    g_dev->GetFVF(&v);
    ok = ok && v == (D3DFVF_XYZ | D3DFVF_NORMAL);
    return ok;
}

ULONG Refs() {
    g_dev->AddRef();
    return g_dev->Release();
}

ULONGLONG g_clock = 1000;
ULONGLONG WINAPI Clock() { return g_clock; }

bool g_focus = true;
bool Focus() { return g_focus; }

// one engine present with the plugin's hook in front, the scene drawn first
void Present(BYTE *context) {
    Scene();
    Sentinels();
    PresentDetour(context, nullptr, nullptr, nullptr, nullptr);
}

}  // namespace

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: render_check.exe OUTDIR\n");
        return 2;
    }
    const char *dir = argv[1];
    CreateDirectoryA(dir, nullptr);
    strcpy(g_logPath, "render_check.log");
    g_cfg.log = 1;
    g_cfg.pad = 0;
    g_cfg.ui = 1;
    g_cfg.screenshot = 1;
    if (!Covered(kDeviceManager, 4) || !Covered(0x008ab000, 0x1000) || !Covered(0x00e7e000, 0x3000)) return 2;
    At<BYTE *>(kDeviceManager) = g_dm;

    HWND wnd = CreateWindowExW(0, L"STATIC", L"render_check", WS_POPUP, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    D3DPRESENT_PARAMETERS pp = {};
    pp.BackBufferWidth = kW;
    pp.BackBufferHeight = kH;
    pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    pp.BackBufferCount = 1;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.hDeviceWindow = wnd;
    pp.Windowed = TRUE;
    pp.EnableAutoDepthStencil = TRUE;
    pp.AutoDepthStencilFormat = D3DFMT_D24S8;
    if (!wnd || !d3d ||
        FAILED(d3d->CreateDevice(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, wnd,
                                 D3DCREATE_SOFTWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE, &pp, &g_dev))) {
        printf("FAIL no Direct3D 9 device (window %p, d3d %p)\n", wnd, d3d);
        return 2;
    }
    IDirect3DSwapChain9 *chain = nullptr;
    g_dev->GetSwapChain(0, &chain);
    g_dev->CreateRenderTarget(256, 256, D3DFMT_A8R8G8B8, D3DMULTISAMPLE_NONE, 0, FALSE, &g_otherTarget, nullptr);
    g_dev->GetDepthStencilSurface(&g_depth);
    g_dev->CreateTexture(16, 16, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &g_dummyTex, nullptr);
    BYTE context[0x80] = {};
    *reinterpret_cast<IDirect3DSwapChain9 **>(context + kSwapChain) = chain;
    g_present = &StubPresent;
    g_uiClock = &Clock;
    g_uiFocus = &Focus;  // the hidden test window is never in front

    // the scene alone, as the reference for render_check.py
    static DWORD scene[kW * kH];
    Scene();
    ReadBack(scene);
    Save(dir, "scene.png", scene);
    const ULONG baseRefs = Refs();

    // 1. keyboard frame, row 3 (field of view) selected
    g_pm.uiShown = true;
    g_pm.menu.sel = pmui::kFov;
    g_pm.device = pmui::kKeyboard;
    g_pm.fov = 0.785398f;
    UpdateUi();
    Present(context);
    Save(dir, "ui_keyboard.png", g_screen);
    const pmui::Layout L = g_overlay.LastLayout();
    printf("layout: panel %.0f,%.0f %.0fx%.0f, rows %.0f px, band y %.0f h %.0f, font %.0f px\n", L.panelX, L.panelY,
           L.panelW, L.panelH, L.rowH, L.bandY, L.bandH, L.px);
    Expect(g_presents == 1, "1 the engine present ran once after the hook");
    Expect(SentinelsKept(), "1 device state put back (target, depth, viewport, render / stage / sampler states, texture, FVF)");
    Expect(At2(1900, 10) == kBlock && At2(1200, 300) == kScene, "1 pixels outside the panel and the band untouched");
    int px = static_cast<int>(L.panelX), py = static_cast<int>(L.panelY);
    Expect(Darkened(At2(px + 3, py + 3), kScene, 2), "1 panel = scene under the game's band alpha 0xb2");
    Expect(Darkened(At2(kW - 3, static_cast<int>(L.bandY) + 2), kScene, 2), "1 hint band = scene under alpha 0xb2");
    Expect(At2(px + 3, static_cast<int>(L.bandY) - 3) == kScene || L.bandY > L.panelY + L.panelH + 3,
           "1 panel ends above the band");
    int rowX = px + static_cast<int>(L.panelW) / 2;
    DWORD selRow = At2(rowX, static_cast<int>(L.rowY[pmui::kFov]) + 4);
    DWORD otherRow = At2(rowX, static_cast<int>(L.rowY[pmui::kTime]) + 4);
    Expect(Channel(selRow, 1) > Channel(otherRow, 1) + 15, "1 selected row lighter than the others");
    int title = Bright(px, py, px + static_cast<int>(L.panelW), py + static_cast<int>(L.titleH), 200);
    int band = Bright(0, static_cast<int>(L.bandY), kW, static_cast<int>(L.bandY + L.bandH), 150);
    printf("bright pixels: title %d, band %d\n", title, band);
    Expect(title > 300, "1 title text drawn");
    Expect(band > 1000, "1 hint text and key caps drawn");
    static DWORD keyboard[kW * kH];
    memcpy(keyboard, g_screen, sizeof(keyboard));
    Expect(Refs() == baseRefs + 1, "1 the font texture holds one device reference while the UI is shown");

    // 2. pad frame
    g_pm.device = pmui::kPad;
    UpdateUi();
    Present(context);
    Save(dir, "ui_pad.png", g_screen);
    int changed = 0, green = 0;
    for (int y = static_cast<int>(L.bandY); y < static_cast<int>(L.bandY + L.bandH); ++y)
        for (UINT x = 0; x < kW; ++x) {
            DWORD a = g_screen[y * kW + x], b = keyboard[y * kW + x];
            if ((a & 0xffffff) != (b & 0xffffff)) ++changed;
            if (Channel(a, 1) > Channel(a, 0) + 60 && Channel(a, 1) > Channel(a, 2) + 30) ++green;
        }
    printf("pad band: %d pixels differ from the keyboard band, %d green\n", changed, green);
    Expect(changed > 2000, "2 pad glyphs replace the key caps");
    Expect(green > 200, "2 the A glyph is green");
    Expect(SentinelsKept(), "2 device state put back");

    const pmui::Layout P = g_overlay.LastLayout();
    printf("hints end at: keyboard %.0f, pad %.0f of %u\n", L.hintsRight, P.hintsRight, kW);
    Expect(L.hintsRight < kW - 90 && P.hintsRight < kW - 90, "2 both hint bars fit");
    g_cfg.uiScale = 1.6f;  // as narrow as 4:3 and more: the bar shrinks to fit
    Present(context);
    Save(dir, "ui_large.png", g_screen);
    const pmui::Layout W = g_overlay.LastLayout();
    Expect(W.hintsRight < kW - 100, "2 a bar too wide for the window is scaled down");
    Expect(W.panelY > 0 && W.panelY + W.panelH < W.bandY, "2 a panel too high for the window is scaled down");
    g_cfg.uiScale = 1.0f;

    // 3. screenshot requested: the PNG is read before the UI is drawn
    g_pm.device = pmui::kKeyboard;
    UpdateUi();
    char shots[MAX_PATH];
    snprintf(shots, sizeof(shots), "%s\\shots", dir);
    MultiByteToWideChar(CP_ACP, 0, shots, -1, g_shotDir, MAX_PATH);
    g_cfg.shotScale = 1.0f;
    NoticeOn(true);  // as Enter does
    RequestShot();
    Expect(g_shotPending == 1, "3 screenshot requested");
    Present(context);
    for (int i = 0; i < 500 && (g_shotsSaving || g_shotPending); ++i) Sleep(10);
    Expect(!g_shotPending && !g_shotsSaving, "3 the screenshot was taken and saved");
    Expect(At2(rowX, static_cast<int>(L.rowY[pmui::kTime]) + 4) != At2(1200, 300), "3 the screen of that frame has the panel");
    int flashed = Channel(At2(1200, 300), 1), plain = Channel(kScene, 1);
    int want = static_cast<int>(plain + (255 - plain) * pmui::kFlashPeak + 0.5f);
    Expect(abs(flashed - want) <= 2, "3 the screen of that frame flashes (white at the peak opacity)");
    Save(dir, "ui_flash.png", g_screen);
    Expect(SentinelsKept(), "3 device state put back");
    g_clock += pmui::kFlashMs;
    Present(context);
    Save(dir, "ui_saved.png", g_screen);
    Expect(At2(1200, 300) == kScene && Darkened(At2(px + 3, py + 3), kScene, 2), "3 the flash is over, the panel as before");
    const pmui::Layout N = g_overlay.LastLayout();
    auto message = [&N]() {
        return Bright(static_cast<int>(N.noticeX), static_cast<int>(N.noticeY), static_cast<int>(N.noticeX + N.noticeW),
                      static_cast<int>(N.noticeY + N.noticeH), 170);
    };
    printf("message: %.0f,%.0f %.0fx%.0f '%s' '%s', %d bright pixels\n", N.noticeX, N.noticeY, N.noticeW, N.noticeH,
           g_notice.title, g_notice.text, message());
    Expect(!strcmp(g_notice.title, "PHOTO SAVED") && !strncmp(g_notice.text, "TRU_", 4) && message() > 500,
           "3 the message names the saved file");
    Expect(N.noticeX > L.panelX + L.panelW && N.noticeX + N.noticeW <= kW && N.noticeY + N.noticeH < L.bandY,
           "3 the message is clear of the panel and the band");
    g_pm.uiShown = false;
    UpdateUi();
    Present(context);
    Expect(message() > 500 && At2(px + 3, py + 3) == kScene, "3 panel hidden: the message still shows");
    g_cfg.shotNotice = 0;
    Present(context);
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "3 ShotNotice=0: nothing drawn");
    g_cfg.shotNotice = 1;
    g_clock += pmui::kNoticeMs;
    Present(context);
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "3 the message ends by itself");
    g_shotsSaving = 3;
    RequestShot();
    g_shotsSaving = 0;
    Present(context);
    Expect(!strcmp(g_notice.title, kNotSaved) && !g_shotPending && message() > 500, "3 a refused shot says so");
    g_clock += pmui::kNoticeMs;

    // 4. UI hidden: nothing drawn, font texture released
    g_pm.uiShown = false;
    UpdateUi();
    Present(context);
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "4 UI hidden: the screen is the scene");
    Expect(Refs() == baseRefs, "4 UI hidden: the font texture is released");

    // 5. shown again, then the photo mode is left (values only, no engine call): nothing drawn
    g_pm.uiShown = true;
    UpdateUi();
    Present(context);
    Expect(memcmp(g_screen, scene, sizeof(scene)) != 0, "5 shown again: drawn");
    At<int>(kMainState) = 1;
    g_pm.active = true;
    NoticeText("PHOTO SAVED", "x");
    Leave("test", false);
    NoticeText("PHOTO SAVED", "late");  // a PNG finished after leaving
    Present(context);
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "5 photo mode left: the screen is the scene");
    Expect(Refs() == baseRefs, "5 photo mode left: the font texture is released");

    // 6. the game window in the background (alt-tab): nothing drawn, font texture released
    g_pm.active = true;
    UpdateUi();
    Present(context);
    Expect(Refs() == baseRefs + 1, "6 shown: the font texture is back");
    g_focus = false;
    Present(context);
    g_focus = true;
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "6 game in the background: nothing drawn");
    Expect(Refs() == baseRefs, "6 game in the background: the font texture is released");

    // 7. the engine would not present (device manager busy): nothing drawn
    g_dm[0x15a] = 1;
    Present(context);
    g_dm[0x15a] = 0;
    Expect(!memcmp(g_screen, scene, sizeof(scene)), "7 the engine skips the present: nothing drawn");

    g_dummyTex->Release();
    g_depth->Release();
    g_otherTarget->Release();
    chain->Release();
    g_dev->Release();
    d3d->Release();
    DestroyWindow(wnd);
    printf("%s\n", g_fails ? "FAIL" : "PASS");
    return g_fails ? 1 : 0;
}
