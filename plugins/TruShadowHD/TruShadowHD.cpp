// 0.19e (2026-12-14, merge of the two project copies): 0.19 + the 0.16e CreatePixelShader fallback (DLC 2
// dlc_yggdrasil_hall02 crash fix, built 2026-12-10 in the other copy) - HookPS, ShaderLen, Dump copied verbatim from
// TruShadowHD_016e.cpp; Patch / Widen are byte-identical in 0.16e and 0.19. Nothing else changed.
// TruShadowHD 0.16 - uniform brute force: every real-time shadow slot at Scale x stock (ini: 1, 2 or 4).
// Stock layout, light selection and budget are kept; there is no per-band, per-light or per-area choosing.
// 1) atlas immediates scaled; 2) the stock packer runs, then its rects are scaled; 3) shadow pixel shaders
// (those declaring s14) get their hard-coded atlas constants rescaled and a 16-sample filter.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>
#include <vector>

namespace {
const DWORD kAtlasW = 0x0050458b, kAtlasH = 0x00504590, kPacker = 0x00504800;
char g_log[MAX_PATH];
unsigned g_scale = 4;
int g_soften = 1;
volatile LONG g_shaders = 0, g_patched = 0, g_wide = 0, g_packs = 0;

void Log(const char *s, long a = 0, long b = 0) {
    FILE *f = fopen(g_log, "a");
    if (!f) return;
    fprintf(f, s, a, b);
    fputc('\n', f);
    fclose(f);
}

bool Write(void *a, const void *src, size_t n) {
    DWORD old;
    if (!VirtualProtect(a, n, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(a, src, n);
    VirtualProtect(a, n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), a, n);
    return true;
}

// Scale for atlas dimensions, 1/Scale for texel offsets, 1 otherwise.
float Factor(float v) {
    const float a = fabsf(v), s = static_cast<float>(g_scale);
    if (a == 4096.0f || a == 3072.0f) return s;
    const float t[] = {1.f / 8192, 1.f / 6144, 1.f / 4096, 1.f / 3072, 3.f / 8192, 2.f / 4096};
    for (float x : t)
        if (fabsf(a - x) < 2e-7f) return 1.0f / s;
    return 1.0f;
}

// Returns a patched copy of a shadow pixel shader, or nullptr if it does not sample the shadow atlas.
DWORD *Patch(const DWORD *code) {
    if ((code[0] >> 16) != 0xffff) return nullptr;
    size_t i = 1;
    bool s14 = false;
    while (code[i] != 0x0000ffff) {
        DWORD t = code[i], op = t & 0xffff;
        if (op == 0xfffe) { i += 1 + ((t >> 16) & 0x7fff); continue; }
        if (op == 0x1f && (code[i + 2] & 0x7ff) == 14) s14 = true;
        i += 1 + ((t >> 24) & 15);
    }
    if (!s14) return nullptr;
    const size_t n = i + 1;
    DWORD *copy = static_cast<DWORD *>(malloc(n * 4));
    if (!copy) return nullptr;
    memcpy(copy, code, n * 4);
    for (i = 1; copy[i] != 0x0000ffff;) {
        DWORD t = copy[i], op = t & 0xffff;
        if (op == 0xfffe) { i += 1 + ((t >> 16) & 0x7fff); continue; }
        if (op == 0x51) {
            for (int k = 0; k < 4; ++k) {
                float v;
                memcpy(&v, &copy[i + 2 + k], 4);
                v *= Factor(v);
                memcpy(&copy[i + 2 + k], &v, 4);
            }
        }
        i += 1 + ((t >> 24) & 15);
    }
    return copy;
}

// Runs each stock 4-sample block four times, one texel diagonally apart, and averages (16 samples).
// A block that does not match the expected shape is left as it is. Same matcher as 0.15.
DWORD *Widen(DWORD *code) {
    const float aw = 4096.0f * g_scale, ah = 3072.0f * g_scale;
    size_t end = 1;
    unsigned maxTemp = 0;
    bool usedC[224] = {};
    int atlas = -1;
    while (code[end] != 0x0000ffff) {
        DWORD t = code[end], op = t & 0xffff;
        if (op == 0xfffe) { end += 1 + ((t >> 16) & 0x7fff); continue; }
        size_t len = (t >> 24) & 15;
        if (op == 0x51) {
            if ((code[end + 1] & 0x7ff) < 224) usedC[code[end + 1] & 0x7ff] = true;
            float x, y;
            memcpy(&x, &code[end + 2], 4);
            memcpy(&y, &code[end + 3], 4);
            if (x == aw && y == ah) atlas = code[end + 1] & 0x7ff;
        }
        if (op != 0x51 && op != 0x30 && op != 0x2f && op != 0x1f)
            for (size_t k = 1; k <= len; ++k) {
                DWORD p = code[end + k];
                unsigned type = ((p >> 28) & 7) | ((p >> 8) & 0x18), num = p & 0x7ff;
                if (type == 0 && num > maxTemp) maxTemp = num;
                if (type == 2 && num < 224) usedC[num] = true;
            }
        end += 1 + len;
    }
    DWORD K[5];
    int nk = 0;
    for (int c = 223; c >= 0 && nk < 5; --c)
        if (!usedC[c]) K[nk++] = c;
    if (maxTemp > 29 || nk < 5) return code;
    const DWORD save = maxTemp + 1, acc = maxTemp + 2;
    std::vector<DWORD> out;
    out.push_back(code[0]);
    for (int k = 0; k < 5; ++k) {
        float v[4] = {(k & 1 ? 1.f : -1.f) / aw, (k & 2 ? 1.f : -1.f) / ah, 0, 0};
        if (k == 4) v[0] = v[1] = v[2] = v[3] = 0.25f;
        out.push_back(0x05000051);
        out.push_back(0xa00f0000 | K[k]);
        DWORD d[4];
        memcpy(d, v, 16);
        out.insert(out.end(), d, d + 4);
    }
    int found = 0;
    for (size_t i = 1; i < end;) {
        DWORD t = code[i], op = t & 0xffff;
        size_t len = op == 0xfffe ? ((t >> 16) & 0x7fff) : ((t >> 24) & 15);
        const bool manual = atlas >= 0 && op == 5 && len == 3 && (code[i + 2] & 0xf0ff1800) == 0x80440000 &&
                            code[i + 3] == (0xa0440000u | atlas);
        const bool hw = op == 2 && len == 3 && i + 7 < end && (code[i + 4] & 0xffff) == 0x5f &&
                        (code[i + 7] & 0x7ff) == 14 && (code[i + 6] & 0x7ff) == (code[i + 1] & 0x7ff) &&
                        (code[i + 2] & 0x70001800) == 0 && (code[i + 3] & 0x70001800) == 0x20000000;
        if (manual || hw) {
            const DWORD uv = code[i + 2] & 0x7ff;
            int taps = 0, dots = 0;
            bool uvWritten = false;
            size_t j = i, stop = 0, last = 0;
            while (j < end) {
                DWORD u = code[j], o = u & 0xffff;
                if (o == 0xfffe || (o >= 0x19 && o <= 0x2d)) break;
                size_t l = (u >> 24) & 15;
                if ((code[j + 1] & 0x70001fff) == uv) uvWritten = true;
                if (o == (hw ? 0x5fu : 0x42u) && (code[j + 3] & 0x7ff) == 14) ++taps;
                if (taps == 4 && o == (hw ? 2u : 9u) && (hw ? (code[j + 1] & 0x7ff) != uv : ++dots == 2)) {
                    last = j;
                    stop = j + 1 + l;
                    break;
                }
                j += 1 + l;
            }
            if (stop) {
                const DWORD dst = code[last + 1];
                auto op2 = [&](DWORD o, DWORD d, DWORD a) { out.insert(out.end(), {o, d, a}); };
                auto op3 = [&](DWORD o, DWORD d, DWORD a, DWORD b) { out.insert(out.end(), {o, d, a, b}); };
                op2(0x02000001, 0x800f0000 | save, 0x80e40000 | uv);
                for (int k = 0; k < 4; ++k) {
                    op3(0x03000002, 0x800f0000 | uv, 0x80e40000 | save, 0xa0e40000 | K[k]);
                    out.insert(out.end(), code + i, code + stop);
                    const DWORD res = 0x80e40000 | (dst & 0x7ff);
                    if (k == 0) op2(0x02000001, 0x800f0000 | acc, res);
                    else op3(0x03000002, 0x800f0000 | acc, 0x80e40000 | acc, res);
                }
                op3(0x03000005, dst, 0x80e40000 | acc, 0xa0e40000 | K[4]);
                if (!uvWritten) op2(0x02000001, 0x800f0000 | uv, 0x80e40000 | save);
                ++found;
                i = stop;
                continue;
            }
        }
        out.insert(out.end(), code + i, code + i + 1 + len);
        i += 1 + len;
    }
    if (!found) return code;
    out.push_back(0x0000ffff);
    DWORD *n = static_cast<DWORD *>(malloc(out.size() * 4));
    if (!n) return code;
    memcpy(n, out.data(), out.size() * 4);
    free(code);
    InterlockedIncrement(&g_wide);
    return n;
}

typedef HRESULT(__stdcall *CreatePS_t)(void *, const DWORD *, void **);
typedef HRESULT(__stdcall *CreateDev_t)(void *, UINT, UINT, HWND, DWORD, void *, void **);
typedef void *(__stdcall *Create9_t)(UINT);
CreatePS_t g_createPS;

// 0.16e: token count of a shader including the end token
size_t ShaderLen(const DWORD *code) {
    size_t i = 1;
    while (code[i] != 0x0000ffff) {
        DWORD t = code[i], op = t & 0xffff;
        i += 1 + (op == 0xfffe ? ((t >> 16) & 0x7fff) : ((t >> 24) & 15));
    }
    return i + 1;
}

// 0.16e: rejected shaders are saved next to the log (TruShadowHD_shaders\rejected_<kind>_<n>.bin), at most 24
volatile LONG g_dumps = 0, g_fallWide = 0, g_fallStock = 0;
void Dump(const char *kind, const DWORD *code) {
    const LONG k = InterlockedIncrement(&g_dumps);
    if (k > 24) return;
    char path[MAX_PATH];
    strcpy_s(path, g_log);
    char *slash = strrchr(path, '\\');
    if (!slash) return;
    _snprintf_s(slash + 1, MAX_PATH - (slash + 1 - path), _TRUNCATE, "TruShadowHD_shaders\\rejected_%s_%02ld.bin", kind, k);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fwrite(code, 4, ShaderLen(code), f);
    fclose(f);
}

// 0.16e: the driver may refuse a patched shader (0.16d, DLC 2 dlc_yggdrasil_hall02: D3DERR_INVALIDCALL - the 16-sample
// filter makes a long port shader too big). The game must never get a failure the stock shader would not give, so:
// widened -> rescaled only -> stock, each refusal logged and dumped once.
HRESULT __stdcall HookPS(void *dev, const DWORD *code, void **out) {
    InterlockedIncrement(&g_shaders);
    DWORD *p = code ? Patch(code) : nullptr;
    if (!p) return g_createPS(dev, code, out);
    const LONG c = InterlockedIncrement(&g_patched);
    HRESULT hr = E_FAIL;
    bool tried = false;
    if (g_soften) {
        const size_t n = ShaderLen(p);
        DWORD *copy = static_cast<DWORD *>(malloc(n * 4));
        if (copy) {
            memcpy(copy, p, n * 4);
            DWORD *w = Widen(copy);              // frees copy and returns a new buffer when it widened
            if (w != copy) {
                tried = true;
                hr = g_createPS(dev, w, out);
                if (FAILED(hr)) {
                    const LONG f = InterlockedIncrement(&g_fallWide);
                    if (f <= 24) Log("widened shader rejected %08lx (%ld tokens) - retrying rescaled only", hr,
                                     static_cast<long>(ShaderLen(w)));
                    Dump("wide", w);
                }
            }
            free(w);
        }
    }
    if (!tried || FAILED(hr)) {
        hr = g_createPS(dev, p, out);
        if (FAILED(hr)) {
            const LONG f = InterlockedIncrement(&g_fallStock);
            if (f <= 24) Log("rescaled shader rejected %08lx - using the stock shader (this one keeps stock shadow res)", hr);
            Dump("scaled", p);
            hr = g_createPS(dev, code, out);
            if (FAILED(hr)) Log("stock shader also rejected %08lx (not caused by this plugin)", hr);
        }
    }
    if (c == 1 || c % 50 == 0)
        Log("shadow shaders rescaled: %ld (wider filter %ld)", c, g_wide);
    free(p);
    return hr;
}

typedef void(__fastcall *Pack_t)(DWORD, DWORD, DWORD *, DWORD *);
Pack_t g_pack;

// ---- sun-first layout (0.18) -----------------------------------------------------------------------------------
// Instead of scaling the game's slot layout uniformly, place every slot ourselves in the atlas: the sun's bands first
// (the last sun gets SunBand, earlier suns SunBandOther), then spot lights at SpotScale x their stock size and the
// flashlight at FlashScale/FlashDiv x. If it does not fit, the other suns shrink first, then spots, then the main
// sun. Anything unexpected falls back to the uniform scaling of 0.16.1.
int g_sunFirst = 1;
unsigned g_sunBand = 4096, g_sunBandOther = 2048, g_spotScale = 2, g_flashScale = 1, g_flashDiv = 1;
DWORD g_lights[32];
int g_types[32], g_sizes[32];
volatile LONG g_asked = 0;
typedef unsigned(__fastcall *Size_t)(DWORD);

unsigned __fastcall HookSize(DWORD inst) {
    const unsigned r = reinterpret_cast<Size_t>(0x0050b5f0)(inst);
    const DWORD light = inst ? *reinterpret_cast<DWORD *>(inst) : 0;
    const LONG k = InterlockedIncrement(&g_asked) - 1;
    if (k < 32) {
        g_lights[k] = light;
        g_types[k] = (light && !IsBadReadPtr(reinterpret_cast<void *>(light), 0xc4)) ? *reinterpret_cast<BYTE *>(light + 0xc0) : -1;
        g_sizes[k] = static_cast<int>(r);
    }
    return r;
}

const BYTE kFlashRecord[0x40] = {
    0x01, 0x00, 0x00, 0x00, 0x00, 0x40, 0x9c, 0x45, 0x00, 0x00, 0x00, 0x40, 0x2e, 0xe7, 0x82, 0x3f,
    0x2a, 0x74, 0xe6, 0x3f, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff, 0xff, 0x00, 0x00, 0x00, 0x80, 0x3f,
    0x39, 0xe1, 0x7f, 0x3f, 0xed, 0xc5, 0x7f, 0x3f, 0x06, 0xae, 0x7f, 0x3f, 0x70, 0x99, 0x7f, 0x3f,
    0x14, 0x88, 0x7f, 0x3f, 0xdc, 0x79, 0x7f, 0x3f, 0xb2, 0x6e, 0x7f, 0x3f, 0x82, 0x66, 0x7f, 0x3f};

bool IsFlashlight(DWORD light) {
    if (!light || IsBadReadPtr(reinterpret_cast<void *>(light), 0xc4) || *reinterpret_cast<DWORD *>(light) != 0x00849594) return false;
    const DWORD res = *reinterpret_cast<DWORD *>(light + 0x1c);
    if (!res || IsBadReadPtr(reinterpret_cast<void *>(res), 0x470) || *reinterpret_cast<DWORD *>(res) != 0x008494ec) return false;
    return memcmp(reinterpret_cast<const void *>(res + 0x42c), kFlashRecord, sizeof(kFlashRecord)) == 0;
}

void ReadArea(char *out) {
    out[0] = 0;
    const char *src = reinterpret_cast<const char *>(0x00e7f0c0);
    if (IsBadReadPtr(src, 40)) return;
    int i = 0;
    for (; i < 39 && src[i] > 32 && src[i] < 127; ++i) out[i] = src[i];
    out[i] = 0;
}

struct Blk { unsigned x, y, s; };

bool PlaceAll(const unsigned *size, const bool *used, unsigned *px, unsigned *py) {
    std::vector<Blk> fr;
    const unsigned W = 4096 * g_scale, H = 3072 * g_scale;
    const unsigned cols = W / 4096, rows = H / 4096;
    for (unsigned r = 0; r < rows; ++r)
        for (unsigned c = 0; c < cols; ++c) fr.push_back({c * 4096, r * 4096, 4096});
    for (unsigned y = rows * 4096; y + 1024 <= H; y += 1024)
        for (unsigned x = 0; x + 1024 <= W; x += 1024) fr.push_back({x, y, 1024});
    for (unsigned x = cols * 4096; x + 1024 <= W; x += 1024)
        for (unsigned y = 0; y + 1024 <= rows * 4096; y += 1024) fr.push_back({x, y, 1024});
    int order[16], cnt = 0;
    for (int i = 0; i < 16; ++i)
        if (used[i]) order[cnt++] = i;
    for (int a = 1; a < cnt; ++a) {
        const int v = order[a];
        int b = a - 1;
        while (b >= 0 && size[order[b]] < size[v]) { order[b + 1] = order[b]; --b; }
        order[b + 1] = v;
    }
    for (int a = 0; a < cnt; ++a) {
        const int i = order[a];
        int best = -1;
        for (size_t f = 0; f < fr.size(); ++f)
            if (fr[f].s >= size[i] && (best < 0 || fr[f].s < fr[best].s)) best = static_cast<int>(f);
        if (best < 0) return false;
        Blk b = fr[best];
        fr.erase(fr.begin() + best);
        while (b.s > size[i]) {
            const unsigned h = b.s / 2;
            fr.push_back({b.x + h, b.y, h});
            fr.push_back({b.x, b.y + h, h});
            fr.push_back({b.x + h, b.y + h, h});
            b.s = h;
        }
        px[i] = b.x;
        py[i] = b.y;
    }
    return true;
}

// ---- isolation keys (0.19) -------------------------------------------------------------------------------------
// F8 selects the next light (never the flashlight) and shows its shadows blocky for a moment. F6 steps the selected
// light's shadow size down (planned, /2, /4). F5 swaps which sun gets SunBand in a two-sun scene. F7 logs the state,
// Ctrl+F7 resets. Overrides and the swap clear when the area changes.
int g_keys = 0, g_sel = 0, g_swap = 0;
DWORD g_flashUntil = 0;
struct Ovr { DWORD light; unsigned div; } g_ovr[16];
char g_area[40];

bool FlashOn() { return static_cast<LONG>(g_flashUntil - GetTickCount()) > 0; }

unsigned DivFor(DWORD light) {
    for (const Ovr &o : g_ovr)
        if (o.light && o.light == light) return o.div;
    return 1;
}

Ovr *OvrFor(DWORD light) {
    for (Ovr &o : g_ovr)
        if (o.light == light) return &o;
    for (Ovr &o : g_ovr)
        if (!o.light) { o.light = light; o.div = 1; return &o; }
    return nullptr;
}

bool Pressed(int vk, bool &held) {
    const bool down = (GetAsyncKeyState(vk) & 0x8000) != 0;
    const bool hit = down && !held;
    held = down;
    return hit;
}

void IsoKeys(int lights, const bool *flash, int suns) {
    static bool h5 = false, h6 = false, h7 = false, h8 = false;
    char area[40];
    ReadArea(area);
    if (area[0] && strcmp(area, g_area)) {
        strcpy(g_area, area);
        memset(g_ovr, 0, sizeof g_ovr);
        g_sel = 0;
        g_swap = 0;
    }
    if (!g_keys) return;
    const bool p5 = Pressed(VK_F5, h5), p6 = Pressed(VK_F6, h6), p7 = Pressed(VK_F7, h7), p8 = Pressed(VK_F8, h8);
    if (g_sel > lights) g_sel = 0;
    if (p8) {
        int s = g_sel;
        for (int step = 0; step <= lights; ++step) {
            s = (s + 1) % (lights + 1);
            if (s == 0 || !flash[s - 1]) break;
        }
        g_sel = s;
        g_flashUntil = GetTickCount() + 1200;
        Beep(g_sel ? 900 : 450, 100);
    }
    if (p6 && g_sel && !flash[g_sel - 1]) {
        if (Ovr *o = OvrFor(g_lights[g_sel - 1])) {
            o->div = o->div >= 4 ? 1 : o->div * 2;
            Beep(o->div == 1 ? 1100 : o->div == 2 ? 700 : 400, 100);
        }
    }
    if (p5 && suns > 1) {
        g_swap = !g_swap;
        Beep(g_swap ? 1300 : 600, 150);
    }
    if (p7 && (GetAsyncKeyState(VK_CONTROL) & 0x8000)) {
        memset(g_ovr, 0, sizeof g_ovr);
        g_sel = 0;
        g_swap = 0;
        Beep(450, 200);
    }
    if (p5 || p6 || p7 || p8) {
        if (FILE *f = fopen(g_log, "a")) {
            fprintf(f, "iso keys: area %s, selected light %d of %d, sun priority %s\n", g_area, g_sel, lights, g_swap ? "FIRST sun" : "last sun (default)");
            for (int k = 0; k < lights && k < 32; ++k)
                fprintf(f, "  light %d type %d asked %d%s divisor %u%s\n", k + 1, g_types[k], g_sizes[k], flash[k] ? " FLASHLIGHT (fixed)" : "", DivFor(g_lights[k]), k + 1 == g_sel ? "  <- selected" : "");
            fclose(f);
        }
    }
}

bool SunFirstLayout(DWORD self, unsigned n, int lights) {
    if (lights <= 0 || lights > 32 || n == 0 || n > 16) return false;
    int owner[16];
    for (int &o : owner) o = -1;
    unsigned firstSlot[32] = {}, cntSlot[32] = {};
    unsigned first = 0;
    int suns = 0, lastSun = -1, firstSun = -1;
    for (int k = 0; k < lights; ++k) {
        const int t = g_types[k];
        unsigned cnt;
        if (t == 2) { cnt = 4; ++suns; lastSun = k; if (firstSun < 0) firstSun = k; }
        else if (t == 1) cnt = 1;
        else return false;
        if (first + cnt > 16) return false;
        firstSlot[k] = first;
        cntSlot[k] = cnt;
        for (unsigned i = 0; i < cnt; ++i) owner[first + i] = k;
        first += cnt;
    }
    if (first != n) return false;
    bool seen[16] = {};
    for (unsigned i = 0; i < n; ++i) {
        const unsigned idx = *reinterpret_cast<DWORD *>(self + 0x40 + i * 4) & 0xffff;
        if (idx >= n || seen[idx]) return false;
        seen[idx] = true;
    }
    bool flash[32] = {};
    for (int k = 0; k < lights; ++k) flash[k] = g_types[k] == 1 && IsFlashlight(g_lights[k]);
    IsoKeys(lights, flash, suns);
    const int prio = (g_swap && suns > 1) ? firstSun : lastSun;
    unsigned size[16] = {};
    bool used[16] = {};
    for (unsigned i = 0; i < n; ++i) {
        const int k = owner[i];
        const unsigned stock = static_cast<unsigned>(g_sizes[k]);
        unsigned s;
        if (g_types[k] == 2) s = (suns == 1 || k == prio) ? g_sunBand : g_sunBandOther;
        else if (flash[k]) s = stock * g_flashScale / (g_flashDiv ? g_flashDiv : 1);
        else s = stock * g_spotScale;
        if (s < 64 || s > 4096 || (s & (s - 1))) return false;
        size[i] = s;
        used[i] = true;
    }
    for (unsigned i = 0; i < n; ++i) {
        const int k = owner[i];
        if (flash[k]) continue;
        const unsigned dv = DivFor(g_lights[k]);
        if (dv > 1) size[i] = size[i] / dv < 128 ? 128 : size[i] / dv;
        if (k + 1 == g_sel && FlashOn()) size[i] = 128;
    }
    unsigned px[16] = {}, py[16] = {};
    bool ok = false;
    for (int attempt = 0; attempt < 24 && !ok; ++attempt) {
        if (PlaceAll(size, used, px, py)) { ok = true; break; }
        int pick = -1;
        unsigned biggest = 0;
        for (int pass = 0; pass < 3 && pick < 0; ++pass)
            for (int k = 0; k < lights; ++k) {
                const bool isSun = g_types[k] == 2;
                const bool inPass = pass == 0 ? (isSun && suns > 1 && k != prio) : pass == 1 ? !isSun : (isSun && (suns == 1 || k == prio));
                const unsigned cur = size[firstSlot[k]];
                if (inPass && cur > (isSun ? 512u : 256u) && cur > biggest) { pick = k; biggest = cur; }
            }
        if (pick < 0) return false;
        for (unsigned i = 0; i < cntSlot[pick]; ++i) size[firstSlot[pick] + i] /= 2;
    }
    if (!ok) return false;
    for (unsigned i = 0; i < n; ++i) {
        *reinterpret_cast<DWORD *>(self + 0x80 + i * 8) = px[i];
        *reinterpret_cast<DWORD *>(self + 0x84 + i * 8) = py[i];
        *reinterpret_cast<DWORD *>(self + 0x100 + i * 4) = size[i];
    }
    static unsigned lastKey = 0;
    static int lines = 0;
    unsigned key = n;
    for (unsigned i = 0; i < n; ++i) key = key * 31 + size[i] + (flash[owner[i]] ? 7 : 0);
    if (key != lastKey && lines < 80) {
        lastKey = key;
        ++lines;
        char area[40];
        ReadArea(area);
        if (FILE *f = fopen(g_log, "a")) {
            fprintf(f, "layout %s: %d suns, %d lights, %u slots:", area, suns, lights, n);
            for (unsigned i = 0; i < n; ++i) fprintf(f, " %u%s", size[i], flash[owner[i]] ? "F" : "");
            fputc('\n', f);
            fclose(f);
        }
    }
    return true;
}

void __fastcall HookPack(DWORD self, DWORD edx, DWORD *outW, DWORD *outH) {
    g_pack(self, edx, outW, outH);
    const LONG asked = InterlockedExchange(&g_asked, 0);
    if (!outW || !outH || *outW != 4096 || *outH != 3072) return;
    const unsigned n = *reinterpret_cast<DWORD *>(self + 0x140);
    bool placed = false;
    if (g_sunFirst) placed = SunFirstLayout(self, n, asked <= 32 ? static_cast<int>(asked) : 0);
    if (!placed) {
        static int fallbacks = 0;
        if (g_sunFirst && fallbacks < 10) {
            ++fallbacks;
            if (FILE *f = fopen(g_log, "a")) { fprintf(f, "layout fallback to uniform: %ld lights, %u slots\n", static_cast<long>(asked), n); fclose(f); }
        }
        for (unsigned i = 0; i < n && i < 16; ++i) {
            const unsigned idx = *reinterpret_cast<DWORD *>(self + 0x40 + i * 4) & 0xffff;
            if (idx >= 16) continue;
            *reinterpret_cast<DWORD *>(self + 0x80 + idx * 8) *= g_scale;
            *reinterpret_cast<DWORD *>(self + 0x84 + idx * 8) *= g_scale;
            *reinterpret_cast<DWORD *>(self + 0x100 + idx * 4) *= g_scale;
        }
    }
    *outW = 4096 * g_scale;
    *outH = 3072 * g_scale;
    if (InterlockedIncrement(&g_packs) == 1) Log("first atlas packed at %ldx (%ld slots)", g_scale, n);
}

// Inline-hooks d3d9's CreatePixelShader, found through a throwaway device.
bool TryHookCreatePixelShader() {
    HMODULE m = LoadLibraryA("d3d9.dll");
    Create9_t create9 = m ? reinterpret_cast<Create9_t>(GetProcAddress(m, "Direct3DCreate9")) : nullptr;
    void *d3d = create9 ? create9(32) : nullptr;
    HWND w = CreateWindowA("STATIC", "", WS_POPUP, 0, 0, 8, 8, nullptr, nullptr, nullptr, nullptr);
    DWORD pp[14] = {8, 8, 0, 1, 0, 0, 1, reinterpret_cast<DWORD>(w), 1};
    void *dev = nullptr;
    if (d3d) {
        auto make = reinterpret_cast<CreateDev_t>((*static_cast<void ***>(d3d))[16]);
        make(d3d, 0, 1, w, 0x40 | 0x2, pp, &dev);
    }
    if (!dev) {
        Log("ERROR: no probe device - shaders NOT rescaled, remove the plugin");
        if (d3d) reinterpret_cast<ULONG(__stdcall *)(void *)>((*static_cast<void ***>(d3d))[2])(d3d);
        if (w) DestroyWindow(w);
        return false;
    }
    BYTE *fn = static_cast<BYTE *>((*static_cast<void ***>(dev))[106]);
    const BYTE hot[5] = {0x8b, 0xff, 0x55, 0x8b, 0xec};
    const int len = !memcmp(fn, hot, 5) ? 5 : (fn[0] == 0x6a && fn[2] == 0xb8) ? 7 : 0;
    BYTE *tr = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    bool hooked = false;
    if (tr && len) {
        memcpy(tr, fn, len);
        tr[len] = 0xe9;
        DWORD rel = reinterpret_cast<DWORD>(fn + len) - reinterpret_cast<DWORD>(tr + len + 5);
        memcpy(tr + len + 1, &rel, 4);
        g_createPS = reinterpret_cast<CreatePS_t>(tr);
        BYTE jmp[5] = {0xe9};
        rel = reinterpret_cast<DWORD>(&HookPS) - reinterpret_cast<DWORD>(fn + 5);
        memcpy(jmp + 1, &rel, 4);
        hooked = Write(fn, jmp, 5);
        Log(hooked ? "CreatePixelShader hooked" : "ERROR: hook write failed - remove the plugin");
    } else {
        Log("ERROR: unexpected CreatePixelShader prologue - remove the plugin");
    }
    typedef ULONG(__stdcall *Rel_t)(void *);
    reinterpret_cast<Rel_t>((*static_cast<void ***>(dev))[2])(dev);
    reinterpret_cast<Rel_t>((*static_cast<void ***>(d3d))[2])(d3d);
    DestroyWindow(w);
    return hooked;
}

DWORD WINAPI HookThread(LPVOID) {
    const BYTE w0[] = {0xbb, 0, 0x10, 0, 0}, h0[] = {0xbd, 0, 0x0c, 0, 0}, p0[] = {0x81, 0xec, 0x0c, 0x08, 0, 0};
    if (memcmp(reinterpret_cast<void *>(kAtlasW), w0, 5) || memcmp(reinterpret_cast<void *>(kAtlasH), h0, 5) ||
        memcmp(reinterpret_cast<void *>(kPacker), p0, 6)) {
        Log("refused: unknown exe or another plugin already patched the atlas");
        return 0;
    }
    if (!TryHookCreatePixelShader()) {
        Log("stock path unchanged: CreatePixelShader hook unavailable");
        return 0;
    }
    BYTE *tr = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!tr) {
        Log("refused: no memory");
        return 0;
    }
    memcpy(tr, p0, 6);
    tr[6] = 0xe9;
    DWORD rel = (kPacker + 6) - reinterpret_cast<DWORD>(tr + 11);
    memcpy(tr + 7, &rel, 4);
    g_pack = reinterpret_cast<Pack_t>(tr);
    BYTE jmp[5] = {0xe9};
    rel = reinterpret_cast<DWORD>(&HookPack) - (kPacker + 5);
    memcpy(jmp + 1, &rel, 4);
    const DWORD w = 4096 * g_scale, h = 3072 * g_scale;
    Write(reinterpret_cast<void *>(kAtlasW + 1), &w, 4);
    Write(reinterpret_cast<void *>(kAtlasH + 1), &h, 4);
    Write(reinterpret_cast<void *>(kPacker), jmp, 5);
    {
        const BYTE call0[] = {0xe8, 0xaf, 0x66, 0, 0};
        if (g_sunFirst && !memcmp(reinterpret_cast<void *>(0x00504f3c), call0, 5)) {
            BYTE call[5] = {0xe8};
            const DWORD r2 = reinterpret_cast<DWORD>(&HookSize) - (0x00504f3c + 5);
            memcpy(call + 1, &r2, 4);
            Write(reinterpret_cast<void *>(0x00504f3c), call, 5);
            Log("size-request hook on (sun-first layout)");
        } else if (g_sunFirst) {
            g_sunFirst = 0;
            Log("size-request site not as expected: uniform scaling only");
        }
    }
    Log("TruShadowHD 0.19e installed: atlas %ldx%ld (0.16e fallback: refused patched shaders -> rescaled only -> stock)", w, h);
    return 0;
}

void Install(HMODULE self) {
    GetModuleFileNameA(self, g_log, MAX_PATH);
    char *dot = strrchr(g_log, '.');
    if (!dot || strlen(dot) < 4) return;
    memcpy(dot, ".ini", 5);
    g_scale = GetPrivateProfileIntA("ShadowHD", "Scale", 4, g_log);
    g_soften = GetPrivateProfileIntA("ShadowHD", "Soften", 1, g_log);
    g_sunFirst = GetPrivateProfileIntA("ShadowHD", "SunFirst", 1, g_log);
    g_sunBand = GetPrivateProfileIntA("ShadowHD", "SunBand", 4096, g_log);
    g_sunBandOther = GetPrivateProfileIntA("ShadowHD", "SunBandOther", 2048, g_log);
    g_spotScale = GetPrivateProfileIntA("ShadowHD", "SpotScale", 2, g_log);
    g_flashScale = GetPrivateProfileIntA("ShadowHD", "FlashScale", 1, g_log);
    g_flashDiv = GetPrivateProfileIntA("ShadowHD", "FlashDiv", 1, g_log);
    g_keys = GetPrivateProfileIntA("ShadowHD", "Keys", 0, g_log);
    memcpy(dot, ".log", 5);
    if (g_scale == 1) {
        Log("Scale=1: stock shadows, nothing patched");
        return;
    }
    if (g_scale != 2 && g_scale != 3) g_scale = 4;
    CreateThread(nullptr, 0, HookThread, nullptr, 0, nullptr);
}
}  // namespace

BOOL APIENTRY DllMain(HMODULE self, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) Install(self);
    return TRUE;
}
