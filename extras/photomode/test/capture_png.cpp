// Offline check of the screenshot path after the back buffer copy: pixel format conversion (RowToRgb), the box
// filter (Downscale) and the PNG writer (SaveShot with stb_image_write), on a synthetic frame. The plugin source is
// compiled in as is; capture_png.py decodes the files and compares them with the pattern computed on its own.
// Usage: capture_png.exe OUTDIR   (writes x8r8g8b8.png, r5g6b5.png, half.png)
#include "../src/TruPhotoMode.cpp"

namespace {

const int kW = 96, kH = 64;

// the same pattern as capture_png.py: B = 3x, G = 5y, R = x + y (bytes)
void Pattern(D3DFORMAT fmt, BYTE *buf, int pitch) {
    for (int y = 0; y < kH; ++y) {
        for (int x = 0; x < kW; ++x) {
            BYTE b = static_cast<BYTE>(3 * x), g = static_cast<BYTE>(5 * y), r = static_cast<BYTE>(x + y);
            if (fmt == D3DFMT_X8R8G8B8) {
                BYTE *p = buf + y * pitch + 4 * x;
                p[0] = b;
                p[1] = g;
                p[2] = r;
                p[3] = 0x5a;  // X byte: must be ignored
            } else {
                WORD v = static_cast<WORD>(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
                reinterpret_cast<WORD *>(buf + y * pitch)[x] = v;
            }
        }
    }
}

bool Run(D3DFORMAT fmt, float scale, const wchar_t *dir, const wchar_t *name) {
    static BYTE buf[kW * kH * 4];
    int pitch = fmt == D3DFMT_X8R8G8B8 ? kW * 4 : kW * 2;
    Pattern(fmt, buf, pitch);
    Shot *shot = new Shot();
    shot->w = kW;
    shot->h = kH;
    shot->rgb = static_cast<unsigned char *>(malloc(kW * kH * 3));
    for (int y = 0; y < kH; ++y)
        if (!RowToRgb(fmt, buf + y * pitch, kW, shot->rgb + y * kW * 3)) return false;
    // a sub-folder per case: SaveShot names the file itself (date and time), the checker reads the only file there
    _snwprintf(g_shotDir, MAX_PATH - 1, L"%ls\\%ls", dir, name);
    g_cfg.shotScale = scale;
    InterlockedIncrement(&g_shotsSaving);
    SaveShot(shot);
    return true;
}

}  // namespace

int wmain(int argc, wchar_t **argv) {
    if (argc < 2) {
        fwprintf(stderr, L"usage: capture_png.exe OUTDIR\n");
        return 2;
    }
    strcpy(g_logPath, "capture_png.log");
    g_cfg.log = 1;
    bool ok = Run(D3DFMT_X8R8G8B8, 1.0f, argv[1], L"x8r8g8b8") && Run(D3DFMT_R5G6B5, 1.0f, argv[1], L"r5g6b5") &&
              Run(D3DFMT_X8R8G8B8, 0.5f, argv[1], L"half");
    // an unsupported format must be refused, not written
    BYTE row[kW * 8] = {};
    unsigned char rgb[kW * 3];
    if (RowToRgb(D3DFMT_A16B16G16R16F, row, kW, rgb)) ok = false;
    wprintf(L"%ls\n", ok ? L"written" : L"FAIL");
    return ok ? 0 : 1;
}
