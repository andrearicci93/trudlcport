// TruPhotoMode_overlay.h - draws a pmui::Frame (TruPhotoMode_ui.h) with Direct3D 9 on the swap chain's back buffer,
// inside the engine's present (0x524f20) after a requested screenshot has been read, so the panel and the hint bar
// are on screen but never in the PNG. No game asset is used: the font is rendered at run time with GDI (a Windows
// font, `UiFont`) into a texture; the colours and the band position follow the game's own menu widgets (dark band
// colour b2000000, text c0c0c0, prompt band at 84 % of the height: docs/CATALOGS.md, uitext / uibitmap init blocks).
// Every device state the overlay touches is put back: a D3DSBT_ALL state block (created and released per frame, so
// nothing of ours blocks a device Reset) plus the render targets and the depth surface, which state blocks do not
// hold. The font texture is D3DPOOL_MANAGED and is released whenever the UI is not shown and when the device is lost
// (Release()): a texture holds a reference on its device, and the game re-creates its device (on focus restore,
// #165), which must not find the old one kept alive by the overlay.
#pragma once

#include <windows.h>
#include <d3d9.h>

#include "TruPhotoMode_ui.h"

namespace pmui {

struct UiVertex {
    float x, y, z, rhw;
    DWORD color;
    float u, v;
};

const DWORD kUiFvf = D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_TEX1;

// colours (ARGB)
const DWORD kBand = 0xb2000000;      // the game's dark band behind its button prompts
const DWORD kPanel = 0xb2000000;     // the same for the side panel
const DWORD kText = 0xffc0c0c0;      // the game's menu text
const DWORD kTextOn = 0xffffffff;    // the selected row
const DWORD kSelect = 0x30ffffff;    // the selected row's bar
const DWORD kRule = 0x80c0c0c0;      // line under the title
const DWORD kKeyFill = 0x40ffffff;   // key cap
const DWORD kPill = 0xffd0d0d0;      // pad shoulder / trigger / stick / D-pad glyphs
const DWORD kPillText = 0xff141414;

// the rectangles of the last Draw (pixels), for the offline render test
struct Layout {
    float panelX, panelY, panelW, panelH;
    float rowY[kRows], rowH, titleH;
    float bandY, bandH, hintsRight;
    float px;  // font size in pixels
    float noticeX, noticeY, noticeW, noticeH;  // the screenshot message
};

// glyph codes of the atlas besides the Latin-1 text: arrows and a disc
enum { kGlyphUp = 1, kGlyphDown, kGlyphLeft, kGlyphRight, kGlyphDisc };

class Overlay {
public:
    // draws the frame into the back buffer of `chain`; false = nothing drawn (device lost, no font, error)
    bool Draw(IDirect3DSwapChain9 *chain, const Frame &f, float uiScale, const wchar_t *face);
    // releases the font texture (and the reference it holds on the device)
    void Release();
    const Layout &LastLayout() const { return layout_; }
    const char *LastError() const { return error_ ? error_ : ""; }

private:
    struct Glyph {
        float u0, v0, u1, v1;  // texture rectangle
        float w, h;            // cell size in pixels
        float lead;            // left margin of the cell before the pen position
        float adv;             // pen advance
        bool ok;
    };

    bool Atlas(IDirect3DDevice9 *dev, int px, const wchar_t *face);
    bool Render(IDirect3DDevice9 *dev, float w, float h, const Frame &f, float s);
    void Panel(float w, const Frame &f, float s);
    void Notice(float w, const Frame &f, float s);
    void Quad(float x, float y, float w, float h, DWORD c, float u0, float v0, float u1, float v1);
    void Solid(float x, float y, float w, float h, DWORD c) { Quad(x, y, w, h, c, white_[0], white_[1], white_[0], white_[1]); }
    void Disc(float x, float y, float d, DWORD c);
    void Pill(float x, float y, float w, float h, DWORD c);
    void Frame4(float x, float y, float w, float h, float t, DWORD c);
    float TextWidth(const char *t, float scale) const;
    void Text(float x, float y, const char *t, DWORD c, float scale);
    void Icon(int code, float x, float y, float size, DWORD c);
    float GlyphWidth(const char *token, bool pad, float h) const;
    void DrawGlyph(const char *token, bool pad, float x, float y, float h);
    float HintWidth(const Hint &hint, bool pad, float h, float gap) const;

    // no member initialisers: a global Overlay is zero-filled (.bss), so the vertex array does not take room in the
    // plugin file
    IDirect3DDevice9 *dev_;
    IDirect3DTexture9 *tex_;
    int px_;
    float texW_, texH_;
    float ascent_, lineH_;
    Glyph glyph_[256];
    float white_[2];
    static const int kMaxVerts = 6 * 1500;
    UiVertex verts_[kMaxVerts];
    int count_;
    Layout layout_;
    const char *error_;
};

inline void Overlay::Release() {
    if (tex_) tex_->Release();
    tex_ = nullptr;
    dev_ = nullptr;
    px_ = 0;
}

// --------------------------------------------------------------- font atlas (GDI, at run time)

inline int Pow2(int v) {
    int p = 64;
    while (p < v && p < 4096) p *= 2;
    return p;
}

// coverage of an analytic shape at the pixel (x, y) of a size x size cell, 4 x 4 samples; shapes: arrows, disc
inline BYTE ShapeCoverage(int code, int x, int y, int size) {
    int hits = 0;
    for (int sy = 0; sy < 4; ++sy) {
        for (int sx = 0; sx < 4; ++sx) {
            float u = (x + (sx + 0.5f) / 4) / size * 2 - 1;  // -1 .. 1
            float v = (y + (sy + 0.5f) / 4) / size * 2 - 1;
            bool in = false;
            const float m = 0.78f;  // arrows: triangle within m of the centre
            switch (code) {
            case kGlyphUp: in = v >= -m * 0.8f && v <= m * 0.8f && fabsf(u) <= (v + m * 0.8f) / (1.6f * m) * m; break;
            case kGlyphDown: in = v >= -m * 0.8f && v <= m * 0.8f && fabsf(u) <= (m * 0.8f - v) / (1.6f * m) * m; break;
            case kGlyphLeft: in = u >= -m * 0.8f && u <= m * 0.8f && fabsf(v) <= (u + m * 0.8f) / (1.6f * m) * m; break;
            case kGlyphRight: in = u >= -m * 0.8f && u <= m * 0.8f && fabsf(v) <= (m * 0.8f - u) / (1.6f * m) * m; break;
            case kGlyphDisc: in = u * u + v * v <= 1.0f; break;
            }
            hits += in ? 1 : 0;
        }
    }
    return static_cast<BYTE>(hits * 255 / 16);
}

inline bool Overlay::Atlas(IDirect3DDevice9 *dev, int px, const wchar_t *face) {
    if (tex_ && dev == dev_ && px == px_) return true;
    Release();
    const int margin = px / 5 + 2;
    const int disc = px * 2;  // the disc is drawn scaled down, so it gets a large cell
    HDC dc = CreateCompatibleDC(nullptr);
    if (!dc) {
        error_ = "CreateCompatibleDC failed";
        return false;
    }
    HFONT font = CreateFontW(-px, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_TT_PRECIS,
                             CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_SWISS, face);
    HGDIOBJ oldFont = font ? SelectObject(dc, font) : nullptr;
    TEXTMETRICW tm = {};
    GetTextMetricsW(dc, &tm);
    const int cellH = tm.tmHeight + 2;
    ascent_ = static_cast<float>(tm.tmAscent);
    lineH_ = static_cast<float>(tm.tmHeight);

    // pack: the text glyphs (0x20..0x7e, 0xb0), the arrows, the disc, a white block
    int codes[110], n = 0;
    for (int c = 0x20; c <= 0x7e; ++c) codes[n++] = c;
    codes[n++] = 0xb0;
    for (int c = kGlyphUp; c <= kGlyphRight; ++c) codes[n++] = c;
    const int texW = px <= 30 ? 512 : (px <= 64 ? 1024 : 2048);
    int x = 1, y = 1, rowH = cellH;
    int cellX[110], cellY[110], cellW[110];
    for (int i = 0; i < n; ++i) {
        int w;
        if (codes[i] < 0x20) {
            w = cellH;
        } else {
            wchar_t ch = static_cast<wchar_t>(codes[i]);  // Latin-1 = the first 256 code points
            SIZE sz = {};
            GetTextExtentPoint32W(dc, &ch, 1, &sz);
            w = sz.cx + 2 * margin;
        }
        if (x + w + 1 > texW) {
            x = 1;
            y += rowH + 1;
        }
        cellX[i] = x;
        cellY[i] = y;
        cellW[i] = w;
        x += w + 1;
    }
    if (x + disc + 1 > texW) {
        x = 1;
        y += rowH + 1;
    }
    const int discX = x, discY = y;
    const int texH = Pow2(discY + disc + 8);
    const int whiteX = discX + disc + 2 < texW - 4 ? discX + disc + 2 : 1;
    const int whiteY = discX + disc + 2 < texW - 4 ? discY : discY + disc + 2;

    BITMAPINFO bi = {};
    bi.bmiHeader.biSize = sizeof(bi.bmiHeader);
    bi.bmiHeader.biWidth = texW;
    bi.bmiHeader.biHeight = -texH;  // top-down
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    bi.bmiHeader.biCompression = BI_RGB;
    void *bits = nullptr;
    HBITMAP bmp = CreateDIBSection(dc, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
    bool ok = bmp && bits && font && texH <= 4096;
    if (ok) {
        HGDIOBJ oldBmp = SelectObject(dc, bmp);
        memset(bits, 0, static_cast<size_t>(texW) * texH * 4);
        SetTextColor(dc, RGB(255, 255, 255));
        SetBkMode(dc, TRANSPARENT);
        for (int i = 0; i < n; ++i) {
            if (codes[i] < 0x20) continue;
            wchar_t ch = static_cast<wchar_t>(codes[i]);
            TextOutW(dc, cellX[i] + margin, cellY[i] + 1, &ch, 1);
        }
        GdiFlush();
        DWORD *p = static_cast<DWORD *>(bits);
        // GDI wrote grey levels into RGB; the texture keeps white with the coverage as alpha
        for (int i = 0; i < texW * texH; ++i) {
            DWORD v = p[i];
            BYTE r = static_cast<BYTE>(v >> 16), g = static_cast<BYTE>(v >> 8), b = static_cast<BYTE>(v);
            BYTE a = r > g ? (r > b ? r : b) : (g > b ? g : b);
            p[i] = (static_cast<DWORD>(a) << 24) | 0x00ffffff;
        }
        for (int i = 0; i < n; ++i) {
            if (codes[i] >= 0x20) continue;
            for (int yy = 0; yy < cellH; ++yy)
                for (int xx = 0; xx < cellH; ++xx)
                    p[(cellY[i] + yy) * texW + cellX[i] + xx] =
                        (static_cast<DWORD>(ShapeCoverage(codes[i], xx, yy, cellH)) << 24) | 0x00ffffff;
        }
        for (int yy = 0; yy < disc; ++yy)
            for (int xx = 0; xx < disc; ++xx)
                p[(discY + yy) * texW + discX + xx] =
                    (static_cast<DWORD>(ShapeCoverage(kGlyphDisc, xx, yy, disc)) << 24) | 0x00ffffff;
        for (int yy = 0; yy < 4; ++yy)
            for (int xx = 0; xx < 4; ++xx) p[(whiteY + yy) * texW + whiteX + xx] = 0xffffffff;

        IDirect3DTexture9 *tex = nullptr;
        HRESULT hr = dev->CreateTexture(texW, texH, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &tex, nullptr);
        D3DLOCKED_RECT lr = {};
        if (SUCCEEDED(hr)) hr = tex->LockRect(0, &lr, nullptr, 0);
        if (SUCCEEDED(hr)) {
            for (int yy = 0; yy < texH; ++yy)
                memcpy(static_cast<BYTE *>(lr.pBits) + static_cast<size_t>(yy) * lr.Pitch, p + yy * texW,
                       static_cast<size_t>(texW) * 4);
            tex->UnlockRect(0);
            tex_ = tex;
        } else {
            if (tex) tex->Release();
            error_ = "font texture not created";
            ok = false;
        }
        SelectObject(dc, oldBmp);
    } else {
        error_ = "font bitmap not created";
    }
    if (ok) {
        texW_ = static_cast<float>(texW);
        texH_ = static_cast<float>(texH);
        memset(glyph_, 0, sizeof(glyph_));
        for (int i = 0; i < n; ++i) {
            Glyph &g = glyph_[codes[i]];
            float w = static_cast<float>(codes[i] < 0x20 ? cellH : cellW[i]);
            g.u0 = cellX[i] / texW_;
            g.v0 = cellY[i] / texH_;
            g.u1 = (cellX[i] + w) / texW_;
            g.v1 = (cellY[i] + cellH) / texH_;
            g.w = w;
            g.h = static_cast<float>(cellH);
            g.lead = codes[i] < 0x20 ? 0 : static_cast<float>(margin);
            g.adv = codes[i] < 0x20 ? w : w - 2 * margin;
            g.ok = true;
        }
        Glyph &d = glyph_[kGlyphDisc];
        d.u0 = discX / texW_;
        d.v0 = discY / texH_;
        d.u1 = (discX + disc) / texW_;
        d.v1 = (discY + disc) / texH_;
        d.w = d.h = d.adv = static_cast<float>(disc);
        d.ok = true;
        white_[0] = (whiteX + 2) / texW_;
        white_[1] = (whiteY + 2) / texH_;
        dev_ = dev;
        px_ = px;
    }
    if (oldFont) SelectObject(dc, oldFont);
    if (font) DeleteObject(font);
    if (bmp) DeleteObject(bmp);
    DeleteDC(dc);
    return ok;
}

// --------------------------------------------------------------- primitives

inline void Overlay::Quad(float x, float y, float w, float h, DWORD c, float u0, float v0, float u1, float v1) {
    if (count_ + 6 > kMaxVerts) return;
    // pixel centres: D3D9 maps pixel (i, j) to (i - 0.5, j - 0.5)
    x -= 0.5f;
    y -= 0.5f;
    UiVertex a = {x, y, 0, 1, c, u0, v0}, b = {x + w, y, 0, 1, c, u1, v0};
    UiVertex d = {x, y + h, 0, 1, c, u0, v1}, e = {x + w, y + h, 0, 1, c, u1, v1};
    UiVertex *v = verts_ + count_;
    v[0] = a;
    v[1] = b;
    v[2] = d;
    v[3] = b;
    v[4] = e;
    v[5] = d;
    count_ += 6;
}

inline void Overlay::Disc(float x, float y, float d, DWORD c) {
    const Glyph &g = glyph_[kGlyphDisc];
    Quad(x, y, d, d, c, g.u0, g.v0, g.u1, g.v1);
}

// a rounded bar: two half discs and the middle
inline void Overlay::Pill(float x, float y, float w, float h, DWORD c) {
    const Glyph &g = glyph_[kGlyphDisc];
    float um = (g.u0 + g.u1) / 2;
    if (w < h) w = h;
    Quad(x, y, h / 2, h, c, g.u0, g.v0, um, g.v1);
    Solid(x + h / 2, y, w - h, h, c);
    Quad(x + w - h / 2, y, h / 2, h, c, um, g.v0, g.u1, g.v1);
}

inline void Overlay::Frame4(float x, float y, float w, float h, float t, DWORD c) {
    Solid(x, y, w, t, c);
    Solid(x, y + h - t, w, t, c);
    Solid(x, y + t, t, h - 2 * t, c);
    Solid(x + w - t, y + t, t, h - 2 * t, c);
}

inline float Overlay::TextWidth(const char *t, float scale) const {
    float w = 0;
    for (const unsigned char *p = reinterpret_cast<const unsigned char *>(t); *p; ++p)
        if (glyph_[*p].ok) w += glyph_[*p].adv;
    return w * scale;
}

// y = top of the line box
inline void Overlay::Text(float x, float y, const char *t, DWORD c, float scale) {
    x = floorf(x + 0.5f);
    y = floorf(y + 0.5f);
    for (const unsigned char *p = reinterpret_cast<const unsigned char *>(t); *p; ++p) {
        const Glyph &g = glyph_[*p];
        if (!g.ok) continue;
        if (*p != ' ') Quad(x - g.lead * scale, y, g.w * scale, g.h * scale, c, g.u0, g.v0, g.u1, g.v1);
        x += g.adv * scale;
    }
}

inline void Overlay::Icon(int code, float x, float y, float size, DWORD c) {
    const Glyph &g = glyph_[code];
    if (g.ok) Quad(x, y, size, size, c, g.u0, g.v0, g.u1, g.v1);
}

// a pad glyph token: A B X Y = round button in its Xbox colour; DUD / DLR = D-pad pair; others = rounded bar
inline DWORD FaceColour(const char *t) {
    switch (t[0]) {
    case 'A': return 0xff3fa83f;
    case 'B': return 0xffd8362c;
    case 'X': return 0xff2f6fd0;
    case 'Y': return 0xffe8b420;
    }
    return 0;
}

inline bool FaceButton(const char *t) { return t[1] == 0 && FaceColour(t) != 0; }

inline bool ArrowPair(const char *t, bool pad, int *a, int *b) {
    const char *ud = pad ? "DUD" : "UD", *lr = pad ? "DLR" : "LR";
    if (!strcmp(t, ud)) {
        *a = kGlyphUp;
        *b = kGlyphDown;
        return true;
    }
    if (!strcmp(t, lr)) {
        *a = kGlyphLeft;
        *b = kGlyphRight;
        return true;
    }
    return false;
}

inline float Overlay::GlyphWidth(const char *token, bool pad, float h) const {
    int a, b;
    float textScale = 0.72f * h / lineH_;
    if (ArrowPair(token, pad, &a, &b)) return h * 1.5f;
    if (pad && FaceButton(token)) return h;
    float w = TextWidth(token, textScale) + h * (pad ? 0.6f : 0.5f);
    return w < h ? h : w;
}

inline void Overlay::DrawGlyph(const char *token, bool pad, float x, float y, float h) {
    int a, b;
    float w = GlyphWidth(token, pad, h);
    float textScale = 0.72f * h / lineH_;
    float t = h * 0.06f < 1 ? 1 : floorf(h * 0.06f);
    if (pad && FaceButton(token)) {
        Disc(x, y, h, FaceColour(token));
        DWORD ink = token[0] == 'Y' ? kPillText : 0xffffffff;
        float tw = TextWidth(token, textScale);
        Text(x + (h - tw) / 2, y + (h - lineH_ * textScale) / 2, token, ink, textScale);
        return;
    }
    if (pad) Pill(x, y, w, h, kPill);
    else {
        Solid(x + t, y + t, w - 2 * t, h - 2 * t, kKeyFill);
        Frame4(x, y, w, h, t, kText);
    }
    DWORD ink = pad ? kPillText : kTextOn;
    if (ArrowPair(token, pad, &a, &b)) {
        float s = h * 0.62f;
        Icon(a, x + w / 2 - s + h * 0.04f, y + (h - s) / 2, s, ink);
        Icon(b, x + w / 2 - h * 0.04f, y + (h - s) / 2, s, ink);
        return;
    }
    float tw = TextWidth(token, textScale);
    Text(x + (w - tw) / 2, y + (h - lineH_ * textScale) / 2, token, ink, textScale);
}

inline float Overlay::HintWidth(const Hint &hint, bool pad, float h, float gap) const {
    float w = 0, plus = TextWidth(hint.join, 0.8f * h / lineH_);
    for (int i = 0; i < hint.glyphs; ++i) w += GlyphWidth(hint.glyph[i], pad, h) + (i ? plus + gap * 0.5f : 0);
    return w + gap * 0.6f + TextWidth(hint.label, 0.8f * h / lineH_ * 1.1f);
}

// --------------------------------------------------------------- the frame

// a colour with its opacity scaled by a (0 .. 1)
inline DWORD Fade(DWORD c, float a) {
    return (static_cast<DWORD>((c >> 24) * a + 0.5f) << 24) | (c & 0x00ffffff);
}

inline bool Overlay::Render(IDirect3DDevice9 *dev, float w, float h, const Frame &f, float s) {
    count_ = 0;
    layout_.px = static_cast<float>(px_);
    layout_.bandY = floorf(h * 0.8417f - 8 * s);  // the game's prompt band: y = 8.2 of the +-12 UI units
    layout_.bandH = floorf(64 * s);
    if (f.flash > 0) Solid(0, 0, w, h, Fade(0xffffffff, f.flash));  // under the panel, which stays readable
    if (f.visible) Panel(w, f, s);
    if (f.notice > 0) Notice(w, f, s);
    if (!count_) return true;
    return dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, count_ / 3, verts_, sizeof(UiVertex)) == D3D_OK;
}

// the screenshot message: right, above the prompt band (the panel is on the left)
inline void Overlay::Notice(float w, const Frame &f, float s) {
    Layout &L = layout_;
    const float pad = floorf(22 * s), sub = 0.8f;
    const float tw = TextWidth(f.noticeTitle, 1), sw = TextWidth(f.noticeText, sub);
    L.noticeW = floorf((tw > sw ? tw : sw) + 2 * pad);
    L.noticeH = floorf(lineH_ * (1 + sub) + 1.4f * pad);
    L.noticeX = floorf(w - 96 * s - L.noticeW);
    L.noticeY = floorf(L.bandY - 24 * s - L.noticeH);
    Solid(L.noticeX, L.noticeY, L.noticeW, L.noticeH, Fade(kPanel, f.notice));
    Text(L.noticeX + pad, L.noticeY + 0.6f * pad, f.noticeTitle, Fade(kTextOn, f.notice), 1);
    Text(L.noticeX + pad, L.noticeY + 0.8f * pad + lineH_, f.noticeText, Fade(kText, f.notice), sub);
}

inline void Overlay::Panel(float w, const Frame &f, float s) {
    float body = 1.0f;  // the atlas is made at the body size
    const float margin = floorf(96 * s);
    // side panel (left, above the prompt band)
    Layout &L = layout_;
    L.rowH = floorf(46 * s);
    L.titleH = floorf(70 * s);
    const float pad = floorf(26 * s);
    // the rows end above the band; at a large UiScale they get lower and their text smaller
    const float top = floorf(margin * 0.5f), rowMax = floorf((L.bandY - 16 * s - top - L.titleH - pad) / kRows);
    if (rowMax < L.rowH) {
        body = rowMax / L.rowH;
        L.rowH = rowMax;
    }
    L.panelW = floorf(600 * s);
    L.panelH = L.titleH + kRows * L.rowH + pad;
    L.panelX = margin;
    L.panelY = floorf((L.bandY - L.panelH) * 0.55f);
    if (L.panelY < top) L.panelY = top;
    Solid(L.panelX, L.panelY, L.panelW, L.panelH, kPanel);
    Text(L.panelX + pad, L.panelY + (L.titleH - lineH_ * 1.15f) / 2, "PHOTO MODE", kTextOn, 1.15f);
    Solid(L.panelX + pad, L.panelY + L.titleH - floorf(6 * s), L.panelW - 2 * pad, s < 1 ? 1 : floorf(2 * s), kRule);
    const float arrow = floorf(lineH_ * 0.55f * body);
    for (int r = 0; r < kRows; ++r) {
        float y = L.panelY + L.titleH + r * L.rowH;
        L.rowY[r] = y;
        bool on = r == f.sel;
        float ty = y + (L.rowH - lineH_ * body) / 2;
        if (on) Solid(L.panelX + floorf(pad * 0.4f), y + 2, L.panelW - 2 * floorf(pad * 0.4f), L.rowH - 4, kSelect);
        Text(L.panelX + pad, ty, RowLabel(r), on ? kTextOn : kText, body);
        float vw = TextWidth(f.value[r], body);
        float right = L.panelX + L.panelW - pad;
        if (on) {
            Icon(kGlyphRight, right - arrow, y + (L.rowH - arrow) / 2, arrow, kTextOn);
            right -= arrow + floorf(8 * s);
            Text(right - vw, ty, f.value[r], kTextOn, body);
            Icon(kGlyphLeft, right - vw - floorf(8 * s) - arrow, y + (L.rowH - arrow) / 2, arrow, kTextOn);
        } else {
            Text(right - vw, ty, f.value[r], kText, body);
        }
    }
    // hint bar: the game's dark band with its button prompts
    Solid(0, L.bandY, w, L.bandH, kBand);
    const bool padGlyphs = f.device == kPad;
    float gh = floorf(36 * s), gap = floorf(34 * s);
    float total = 0;
    for (int i = 0; i < f.hintCount; ++i) total += HintWidth(f.hints[i], padGlyphs, gh, gap) + (i ? gap : 0);
    if (total > w - 2 * margin) {  // narrow window: tighter
        gap *= 0.5f;
        total = 0;
        for (int i = 0; i < f.hintCount; ++i) total += HintWidth(f.hints[i], padGlyphs, gh, gap) + (i ? gap : 0);
    }
    if (total > w - 2 * margin) {  // still too wide (4:3, large UiScale): smaller, everything scales with gh and gap
        float fit = (w - 2 * margin) / total;
        gh *= fit;
        gap *= fit;
        total *= fit;
    }
    L.hintsRight = margin + total;
    float x = margin, gy = L.bandY + (L.bandH - gh) / 2;
    const float labelScale = 0.8f * gh / lineH_ * 1.1f, plusScale = 0.8f * gh / lineH_;
    for (int i = 0; i < f.hintCount; ++i) {
        const Hint &hint = f.hints[i];
        for (int g = 0; g < hint.glyphs; ++g) {
            if (g) {
                Text(x + gap * 0.25f, gy + (gh - lineH_ * plusScale) / 2, hint.join, kText, plusScale);
                x += TextWidth(hint.join, plusScale) + gap * 0.5f;
            }
            DrawGlyph(hint.glyph[g], padGlyphs, x, gy, gh);
            x += GlyphWidth(hint.glyph[g], padGlyphs, gh);
        }
        x += gap * 0.6f;
        Text(x, gy + (gh - lineH_ * labelScale) / 2, hint.label, kText, labelScale);
        x += TextWidth(hint.label, labelScale) + gap;
    }
}

// what Draw changed, put back on every path (an exception included)
struct UiSaved {
    IDirect3DDevice9 *dev;
    IDirect3DStateBlock9 *block;
    IDirect3DSurface9 *back;
    IDirect3DSurface9 *targets[4];
    IDirect3DSurface9 *depth;
    int targetCount;
    bool began;
};

inline void UiRestore(UiSaved &s) {
    if (!s.dev) return;
    if (s.began) s.dev->EndScene();
#ifndef TRU_UI_BREAK_RESTORE  // harness sanity only (test/render_check.cmd): the state checks must fail
    for (int i = 0; i < s.targetCount; ++i)
        if (i || s.targets[0]) s.dev->SetRenderTarget(i, s.targets[i]);  // target 0 can never be null
    if (s.targetCount) s.dev->SetDepthStencilSurface(s.depth);
    if (s.block) s.block->Apply();  // after the targets: SetRenderTarget resets the viewport
#endif
    for (int i = 0; i < s.targetCount; ++i)
        if (s.targets[i]) s.targets[i]->Release();
    if (s.depth) s.depth->Release();
    if (s.block) s.block->Release();
    if (s.back) s.back->Release();
    s.dev->Release();
    s.dev = nullptr;
}

inline bool Overlay::Draw(IDirect3DSwapChain9 *chain, const Frame &f, float uiScale, const wchar_t *face) {
    UiSaved s = {};
    bool ok = false;
    __try {
        if (FAILED(chain->GetDevice(&s.dev))) {
            s.dev = nullptr;
            error_ = "no device";
            return false;
        }
        if (s.dev->TestCooperativeLevel() != D3D_OK) {
            Release();  // nothing of ours keeps a lost device alive
            error_ = "device lost";
            return false;
        }
        D3DSURFACE_DESC desc = {};
        if (FAILED(chain->GetBackBuffer(0, D3DBACKBUFFER_TYPE_MONO, &s.back)) || FAILED(s.back->GetDesc(&desc))) {
            error_ = "no back buffer";
            return false;
        }
        float scale = uiScale * desc.Height / 1080.0f;
        int px = static_cast<int>(26 * scale + 0.5f);
        if (px < 9) px = 9;
        if (!Atlas(s.dev, px, face)) return false;
        D3DCAPS9 caps = {};
        s.dev->GetDeviceCaps(&caps);
        int targets = static_cast<int>(caps.NumSimultaneousRTs);
        s.targetCount = targets < 1 ? 1 : (targets > 4 ? 4 : targets);
        if (FAILED(s.dev->CreateStateBlock(D3DSBT_ALL, &s.block))) {
            s.block = nullptr;
            error_ = "no state block";
            s.targetCount = 0;
            return false;
        }
        for (int i = 0; i < s.targetCount; ++i)
            if (FAILED(s.dev->GetRenderTarget(i, &s.targets[i]))) s.targets[i] = nullptr;
        if (FAILED(s.dev->GetDepthStencilSurface(&s.depth))) s.depth = nullptr;

        IDirect3DDevice9 *d = s.dev;
        d->SetRenderTarget(0, s.back);
        for (int i = 1; i < s.targetCount; ++i) d->SetRenderTarget(i, nullptr);
        d->SetDepthStencilSurface(nullptr);
        s.began = SUCCEEDED(d->BeginScene());  // inside a scene already: draw in it
        d->SetVertexShader(nullptr);
        d->SetPixelShader(nullptr);
        d->SetFVF(kUiFvf);
        d->SetTexture(0, tex_);
        for (DWORD st = 1; st < 8; ++st) d->SetTexture(st, nullptr);
        d->SetRenderState(D3DRS_ZENABLE, D3DZB_FALSE);
        d->SetRenderState(D3DRS_ZWRITEENABLE, FALSE);
        d->SetRenderState(D3DRS_STENCILENABLE, FALSE);
        d->SetRenderState(D3DRS_ALPHATESTENABLE, FALSE);
        d->SetRenderState(D3DRS_ALPHABLENDENABLE, TRUE);
        d->SetRenderState(D3DRS_SEPARATEALPHABLENDENABLE, FALSE);
        d->SetRenderState(D3DRS_BLENDOP, D3DBLENDOP_ADD);
        d->SetRenderState(D3DRS_SRCBLEND, D3DBLEND_SRCALPHA);
        d->SetRenderState(D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
        d->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
        d->SetRenderState(D3DRS_FILLMODE, D3DFILL_SOLID);
        d->SetRenderState(D3DRS_SHADEMODE, D3DSHADE_GOURAUD);
        d->SetRenderState(D3DRS_LIGHTING, FALSE);
        d->SetRenderState(D3DRS_FOGENABLE, FALSE);
        d->SetRenderState(D3DRS_SCISSORTESTENABLE, FALSE);
        d->SetRenderState(D3DRS_CLIPPLANEENABLE, 0);
        d->SetRenderState(D3DRS_COLORWRITEENABLE, 0xf);
        d->SetRenderState(D3DRS_SRGBWRITEENABLE, FALSE);
        d->SetRenderState(D3DRS_MULTISAMPLEANTIALIAS, FALSE);
        d->SetRenderState(D3DRS_TEXTUREFACTOR, 0xffffffff);
        d->SetTextureStageState(0, D3DTSS_COLOROP, D3DTOP_MODULATE);
        d->SetTextureStageState(0, D3DTSS_COLORARG1, D3DTA_TEXTURE);
        d->SetTextureStageState(0, D3DTSS_COLORARG2, D3DTA_DIFFUSE);
        d->SetTextureStageState(0, D3DTSS_ALPHAOP, D3DTOP_MODULATE);
        d->SetTextureStageState(0, D3DTSS_ALPHAARG1, D3DTA_TEXTURE);
        d->SetTextureStageState(0, D3DTSS_ALPHAARG2, D3DTA_DIFFUSE);
        d->SetTextureStageState(0, D3DTSS_TEXCOORDINDEX, 0);
        d->SetTextureStageState(0, D3DTSS_TEXTURETRANSFORMFLAGS, D3DTTFF_DISABLE);
        d->SetTextureStageState(1, D3DTSS_COLOROP, D3DTOP_DISABLE);
        d->SetTextureStageState(1, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
        d->SetSamplerState(0, D3DSAMP_MINFILTER, D3DTEXF_LINEAR);
        d->SetSamplerState(0, D3DSAMP_MAGFILTER, D3DTEXF_LINEAR);
        d->SetSamplerState(0, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
        d->SetSamplerState(0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
        d->SetSamplerState(0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
        d->SetSamplerState(0, D3DSAMP_SRGBTEXTURE, FALSE);
        D3DVIEWPORT9 vp = {0, 0, desc.Width, desc.Height, 0, 1};
        d->SetViewport(&vp);
        ok = Render(d, static_cast<float>(desc.Width), static_cast<float>(desc.Height), f, scale);
        if (!ok) error_ = "draw failed";
    } __finally {
        UiRestore(s);
    }
    return ok;
}

}  // namespace pmui
