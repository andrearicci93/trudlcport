/* tex_dxn.c - native DXN -> DXT5 colour block encoder of tex_convert.py (scripts/ and tools/, the same file).
 *
 * Xenos DXN (BC5) normal maps become DXT5 on PC: the DXN channel 1 block is copied as the DXT5 alpha block, channel 0 is
 * decoded (BC4) and re-encoded as a DXT colour block with R only (G = 63, B = 0). This file gives the bytes of the numpy
 * code (tex_convert._encode_red_numpy, tex_convert._dxn_to_dxt5_numpy) for every input:
 *   decode (BC4): a0 > a1: 8 values a0, a1, ((7 - i) a0 + i a1) / 7 for i = 1..6; else 6 values a0, a1,
 *     ((5 - i) a0 + i a1) / 5 for i = 1..4, then 0 and 255; 3 bits per texel from the 48-bit little-endian bytes 2..7
 *   encode: lo5 = floor(min * 31 / 255), hi5 = ceil(max * 31 / 255) (float32 in numpy: min * 31 is exact and the
 *     quotient n / 255 is never within an ulp of an integer unless it is one, so the integer floor / ceil are the same);
 *     16 candidates, dl in (-1, 0, 1, 2) outer, dh in (1, 0, -1, -2) inner; a5 = clip(hi5 + dh), b5 = clip(lo5 + dl),
 *     swapped so a5 >= b5; palette ia, ib, (2 ia + ib) / 3, (ia + 2 ib) / 3 with ia = a5 << 3 | a5 >> 2; per texel the
 *     first palette entry with the smallest |r - p| (numpy argmin), err = sum of the squared distances (float32 in
 *     numpy: every value is an integer below 2^24, so exact); a candidate replaces the best one only with a strictly
 *     smaller error; c0 = a5 << 11 | 63 << 5, c1 = b5 << 11 | 63 << 5; all indices 0 when a5 == b5; 2 bits per texel,
 *     texel 0 lowest, little-endian
 * Integer arithmetic only (no floating point), C99 with stdint.h, no global state (thread safe; ctypes releases the GIL
 * during the call).
 * Build: python tools/native/build_tex_dxn.py (MSVC through vswhere on Windows, gcc or Docker debian:12 for Linux), or
 *   Windows: cl /nologo /O2 /LD /Brepro tex_dxn.c /Fe:tex_dxn.dll /link /Brepro
 *   Linux:   gcc -O2 -fPIC -shared -o tex_dxn.so tex_dxn.c
 *   macOS:   clang -O2 -fPIC -dynamiclib -arch x86_64 -arch arm64 -o tex_dxn.dylib tex_dxn.c
 * Check:  python tools/native/test_tex_dxn.py   (native = numpy, byte for byte)
 */
#include <stdint.h>

#if defined(_WIN32)
#define TEX_DXN_API __declspec(dllexport)
#else
#define TEX_DXN_API __attribute__((visibility("default")))
#endif

#ifndef TEX_DXN_ABI    /* -DTEX_DXN_ABI=2 only for the fallback test of build_tex_dxn.py --test */
#define TEX_DXN_ABI 1  /* tex_convert.py loads the library only when tex_dxn_version() returns this */
#endif

static const int DL[4] = {-1, 0, 1, 2};
static const int DH[4] = {1, 0, -1, -2};

static int clip31(int v) {
    if (v < 0) {
        return 0;
    }
    return v > 31 ? 31 : v;
}

static int absdiff(int a, int b) {
    return a > b ? a - b : b - a;
}

static int expand5(int v) {
    return (v << 3) | (v >> 2);
}

/* squared error of the 16 texels against a 4-entry palette; ix = the first nearest entry per texel */
static int64_t score(const uint8_t *r, const int *pal, uint8_t *ix) {
    int64_t err = 0;
    for (int t = 0; t < 16; t++) {
        int best = 0;
        int bd = absdiff(r[t], pal[0]);
        for (int k = 1; k < 4; k++) {
            int d = absdiff(r[t], pal[k]);
            if (d < bd) {
                bd = d;
                best = k;
            }
        }
        ix[t] = (uint8_t)best;
        err += (int64_t)bd * bd;
    }
    return err;
}

static void min_max16(const uint8_t *r, int *mn, int *mx) {
    *mn = 255;
    *mx = 0;
    for (int t = 0; t < 16; t++) {
        *mn = r[t] < *mn ? r[t] : *mn;
        *mx = r[t] > *mx ? r[t] : *mx;
    }
}

static void write_color_block(int a5, int b5, const uint8_t *ix, uint8_t *out) {
    uint32_t c0 = ((uint32_t)a5 << 11) | (63u << 5);
    uint32_t c1 = ((uint32_t)b5 << 11) | (63u << 5);
    uint32_t bits = 0;
    if (a5 != b5) {
        for (int t = 0; t < 16; t++) {
            bits |= (uint32_t)ix[t] << (2 * t);
        }
    }
    out[0] = (uint8_t)(c0 & 255u);
    out[1] = (uint8_t)(c0 >> 8);
    out[2] = (uint8_t)(c1 & 255u);
    out[3] = (uint8_t)(c1 >> 8);
    for (int i = 0; i < 4; i++) {
        out[4 + i] = (uint8_t)((bits >> (8 * i)) & 255u);
    }
}

/* 16 red values -> one 8-byte DXT colour block */
static void encode_red_block(const uint8_t *r, uint8_t *out) {
    int mn, mx;
    min_max16(r, &mn, &mx);
    int lo5 = mn * 31 / 255;
    int hi5 = (mx * 31 + 254) / 255;
    int64_t best_err = INT64_MAX;
    int best_a = 0;
    int best_b = 0;
    uint8_t best_ix[16] = {0};
    uint8_t ix[16];
    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 4; j++) {
            int a5 = clip31(hi5 + DH[j]);
            int b5 = clip31(lo5 + DL[i]);
            if (a5 < b5) {
                int t = a5;
                a5 = b5;
                b5 = t;
            }
            int ia = expand5(a5);
            int ib = expand5(b5);
            int pal[4] = {ia, ib, (2 * ia + ib) / 3, (ia + 2 * ib) / 3};
            int64_t err = score(r, pal, ix);
            if (err >= best_err) {
                continue;
            }
            best_err = err;
            best_a = a5;
            best_b = b5;
            for (int t = 0; t < 16; t++) {
                best_ix[t] = ix[t];
            }
        }
    }
    write_color_block(best_a, best_b, best_ix, out);
}

/* one 8-byte BC4 block -> 16 values */
static void decode_bc4_block(const uint8_t *blk, uint8_t *out) {
    int a0 = blk[0];
    int a1 = blk[1];
    int pal[8] = {a0, a1, 0, 0, 0, 0, 0, 255};
    if (a0 > a1) {
        for (int i = 1; i < 7; i++) {
            pal[i + 1] = ((7 - i) * a0 + i * a1) / 7;
        }
    } else {
        for (int i = 1; i < 5; i++) {
            pal[i + 1] = ((5 - i) * a0 + i * a1) / 5;
        }
    }
    uint64_t bits = 0;
    for (int i = 0; i < 6; i++) {
        bits |= (uint64_t)blk[2 + i] << (8 * i);
    }
    for (int t = 0; t < 16; t++) {
        out[t] = (uint8_t)pal[(bits >> (3 * t)) & 7u];
    }
}

/* r [n, 16] red values -> out [n, 8] DXT colour blocks; returns 0, -1 for a negative n */
TEX_DXN_API int tex_red_blocks(const uint8_t *r, int64_t n, uint8_t *out) {
    if (n < 0) {
        return -1;
    }
    for (int64_t b = 0; b < n; b++) {
        encode_red_block(r + b * 16, out + b * 8);
    }
    return 0;
}

/* blk [n, 16] DXN blocks (after the 8in16 swap) -> out [n, 16] DXT5 blocks (alpha = channel 1 verbatim, colour from
 * channel 0); returns 0, -1 for a negative n. blk and out must not overlap. */
TEX_DXN_API int tex_dxn_blocks(const uint8_t *blk, int64_t n, uint8_t *out) {
    if (n < 0) {
        return -1;
    }
    uint8_t red[16];
    for (int64_t b = 0; b < n; b++) {
        const uint8_t *src = blk + b * 16;
        uint8_t *dst = out + b * 16;
        for (int i = 0; i < 8; i++) {
            dst[i] = src[8 + i];
        }
        decode_bc4_block(src, red);
        encode_red_block(red, dst + 8);
    }
    return 0;
}

TEX_DXN_API int tex_dxn_version(void) {
    return TEX_DXN_ABI;
}
