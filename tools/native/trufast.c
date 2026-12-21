/* trufast.c - native kernels for the installer's slow loops. Optional: every function has a numpy / Python twin that gives
 * the same bytes (tools/trufast.py --selftest), used when the library is missing (tf_deflate: the same content, other zlib bytes).
 *
 * All arithmetic is integer, so the results do not depend on compiler, CPU or SIMD level. No global state after tf_init:
 * the functions are thread-safe and are called through ctypes, which releases the GIL. */
#include <stdint.h>
#include <string.h>
#include <stdlib.h>

#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

typedef int64_t i64;
typedef int32_t i32;
typedef uint8_t u8;

#define TF_ABI 1
API i32 tf_abi(void) { return TF_ABI; }

/* ---- IMA tables (audio_parse.IMA_STEP / IMA_IDX; mul_audio_nch: the game's decoder caps the step at 8191) --------- */
static const i32 STEP[89] = {7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
    107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166,
    1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493,
    10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767};
static const i32 IDX[8] = {-1, -1, -1, -1, 2, 4, 6, 8};
static const u8 ORDER[16] = {15, 14, 13, 12, 11, 10, 9, 8, 0, 1, 2, 3, 4, 5, 6, 7};  /* nibble at position p (rising diffs) */

static i32 GDIFF[89][16];   /* game decoder: diff by nibble */
static i32 PDIFF[89][16];   /* the same by position */
static u8 NEXTI[89][16];    /* next step index by nibble */
static u8 PNEXT[89][16];    /* the same by position */

static inline i32 clip(i32 x, i32 lo, i32 hi) { return x < lo ? lo : x > hi ? hi : x; }
static inline i32 sat(i32 x) { return clip(x, -32768, 32767); }

static void avx2_init(void);
/* fills the tables; call once before anything else (idempotent) */
API void tf_init(void) {
    for (i32 i = 0; i < 89; ++i) {
        i32 step = STEP[i] < 8191 ? STEP[i] : 8191;
        for (i32 n = 0; n < 16; ++n) {
            i32 mult = 2048 * (2 * (n & 7) + 1);
            GDIFF[i][n] = (i32)(((i64)(n & 8 ? -mult : mult) * (4 * step)) >> 16);
            NEXTI[i][n] = (u8)clip(i + IDX[n & 7], 0, 88);
        }
        for (i32 p = 0; p < 16; ++p) { PDIFF[i][p] = GDIFF[i][ORDER[p]]; PNEXT[i][p] = NEXTI[i][ORDER[p]]; }
    }
    avx2_init();
}

/* ---- decoders ----------------------------------------------------------------------------------------------------- */
/* tru.exe 0x5957a0 (mul_audio_nch.decode_game): nb blocks of 36 bytes -> 64 samples each */
API void tf_decode_game(const u8 *b, i64 nb, int16_t *out) {
    for (i64 k = 0; k < nb; ++k, b += 36, out += 64) {
        i32 d[64], idx = clip(b[2], 0, 88), prev = (int16_t)(b[0] | b[1] << 8);
        d[0] = 0;
        for (i32 j = 1; j < 64; ++j) {
            i32 n = b[4 + (j >> 1)] >> (4 * (j & 1)) & 15;
            d[j] = GDIFF[idx][n]; idx = NEXTI[idx][n];
        }
        for (i32 j = 0; j < 64; j += 4) {
            i32 o0 = sat(prev + d[j]), o1 = sat(o0 + d[j + 1]);
            i32 o2 = sat(o0 + sat(d[j + 1] + d[j + 2])), o3 = sat(o1 + sat(d[j + 2] + d[j + 3]));
            out[j] = (int16_t)o0; out[j + 1] = (int16_t)o1; out[j + 2] = (int16_t)o2; out[j + 3] = (int16_t)o3; prev = o3;
        }
    }
}

/* audio_parse.ima_decode_fsb: header sample, then 63 nibbles (nibble 0 = sample 1) */
API void tf_decode_fsb(const u8 *b, i64 nb, int16_t *out) {
    for (i64 k = 0; k < nb; ++k, b += 36, out += 64) {
        i32 pred = (int16_t)(b[0] | b[1] << 8), idx = clip(b[2], 0, 88);
        out[0] = (int16_t)pred;
        for (i32 j = 0; j < 63; ++j) {
            i32 n = b[4 + (j >> 1)] >> (4 * (j & 1)) & 15, step = STEP[idx], diff = step >> 3;
            if (n & 1) diff += step >> 2;
            if (n & 2) diff += step >> 1;
            if (n & 4) diff += step;
            pred = sat(pred + (n & 8 ? -diff : diff)); idx = NEXTI[idx][n];
            out[j + 1] = (int16_t)pred;
        }
    }
}

/* ---- standard IMA encoder (wave_convert._enc_step) ------------------------------------------------------------------ */
static inline i32 enc_step(i32 s, i32 *pred, i32 *idx) {
    i32 step = STEP[*idx], d = s - *pred, sign = d < 0, nib = 0, vp = step >> 3, m;
    if (sign) d = -d;
    m = -(d >= step); nib |= m & 4; d -= m & step; vp += m & step; step >>= 1;
    m = -(d >= step); nib |= m & 2; d -= m & step; vp += m & step; step >>= 1;
    m = -(d >= step); nib |= m & 1; vp += m & step;
    *pred = sat(*pred + (sign ? -vp : vp)); *idx = NEXTI[*idx][nib];
    return nib | sign << 3;
}

static i32 warm_index(const int16_t *x) {   /* start index of the block after x: encode x from index 0 */
    i32 pred = x[0], idx = 0;
    for (i32 j = 1; j < 64; ++j) enc_step(x[j], &pred, &idx);
    return idx;
}

static void header(u8 *o, i32 sample, i32 idx) { o[0] = (u8)sample; o[1] = (u8)(sample >> 8); o[2] = (u8)idx; memset(o + 3, 0, 33); }

/* wave_convert.ima_encode_fsb: x = nb whole blocks (already padded) */
API void tf_encode_fsb(const int16_t *x, i64 nb, u8 *out) {
    for (i64 k = 0; k < nb; ++k, x += 64, out += 36) {
        i32 pred = x[0], idx = k ? warm_index(x - 64) : 0;
        header(out, pred, idx);
        for (i32 j = 0; j < 63; ++j) out[4 + (j >> 1)] |= (u8)(enc_step(x[j + 1], &pred, &idx) << (4 * (j & 1)));
    }
}

/* mul_audio_nch.ima_encode_blind, one block with the given start index */
static void blind_block(const int16_t *x, i32 idx, u8 *out) {
    i32 pred = x[0];
    header(out, pred, idx);
    for (i32 j = 1; j < 64; ++j) out[4 + (j >> 1)] |= (u8)(enc_step(x[j], &pred, &idx) << (4 * (j & 1)));
}

static i64 block_sse(const u8 *b, const int16_t *x) {   /* squared error under the game's decoder */
    int16_t y[64]; i64 e = 0;
    tf_decode_game(b, 1, y);
    for (i32 j = 0; j < 64; ++j) { i64 d = (i64)x[j] - y[j]; e += d * d; }
    return e;
}

/* ---- beam search (mul_audio_nch._beam_rows) -------------------------------------------------------------------------- */
#define WIDE 128                /* paths kept for samples 1..7 */
#define NARROW 16               /* and after */
#define JWIDE 8
typedef struct { i32 o1, o2, dl, idx; i64 cost; } Path;

static void insertion(i64 *k, i32 n) {
    for (i32 i = 1; i < n; ++i) {
        i64 v = k[i]; i32 j = i;
        while (j > 0 && k[j - 1] > v) { k[j] = k[j - 1]; --j; }
        k[j] = v;
    }
}

static void sort_keys(i64 *k, i32 n) {
    while (n > 24) {            /* quicksort, median of three; the keys are unique */
        i64 a = k[0], b = k[n >> 1], c = k[n - 1], p = a < b ? (b < c ? b : a < c ? c : a) : (a < c ? a : b < c ? c : b);
        i32 i = 0, j = n - 1;
        for (;;) {
            while (k[i] < p) ++i;
            while (k[j] > p) --j;
            if (i >= j) break;
            i64 t = k[i]; k[i] = k[j]; k[j] = t; ++i; --j;
        }
        if (i < n - i) { sort_keys(k, i); k += i; n -= i; } else { sort_keys(k + i, n - i); n = i; }
    }
    insertion(k, n);
}

/* the keep smallest keys to the front, in any order (quickselect) */
static void select_keys(i64 *k, i32 n, i32 keep) {
    i32 lo = 0, hi = n - 1;
    while (hi > lo) {
        i64 a = k[lo], b = k[(lo + hi) >> 1], c = k[hi], p = a < b ? (b < c ? b : a < c ? c : a) : (a < c ? a : b < c ? c : b);
        i32 i = lo, j = hi;
        while (i <= j) {
            while (k[i] < p) ++i;
            while (k[j] > p) --j;
            if (i <= j) { i64 t = k[i]; k[i] = k[j]; k[j] = t; ++i; --j; }
        }
        if (keep - 1 <= j) hi = j; else if (keep - 1 >= i) lo = i; else return;
    }
}

/* Keys (cost << 12) | (path * 16 + position), as in the numpy version: unique, so the kept set and its order are too.
 * The error of a path over the rising positions falls to its best position and rises after it (also where the sum
 * saturates: it stays level there), so a walk outwards from the best position may stop at the first cost above a bound
 * that at least `keep` candidates meet. Returns the squared error of the best path. */
static i64 beam_block(const int16_t *x, u8 *out) {
    Path P[WIDE], Q[WIDE];
    u8 par[64][WIDE], nib[64][WIDE];
    i64 key[WIDE * 16];
    i32 S = 89;
    for (i32 s = 0; s < 89; ++s) { P[s].o1 = P[s].o2 = x[0]; P[s].dl = 0; P[s].idx = s; P[s].cost = 0; }
    for (i32 j = 1; j < 64; ++j) {
        i32 keep = j < JWIDE ? WIDE : NARROW, xj = x[j], n = 0, chain = (j & 3) >= 2;
        i32 base[WIDE], best[WIDE]; i64 bc[WIDE], bound = 0;
        /* best position of every path, by its diff table */
        for (i32 s = 0; s < S; ++s) {
            const Path *p = &P[s]; const i32 *D = PDIFF[p->idx];
            i32 b = chain ? p->o2 + p->dl : p->o1, t = xj - b, k;
            /* first position with diff >= t, then the nearer neighbour; equal errors (saturation) are walked below */
            k = (D[8] < t) ? 8 : 0;
            k += (D[k + 4] < t) ? 4 : 0; k += (D[k + 2] < t) ? 2 : 0; k += (D[k + 1] < t) ? 1 : 0; k += D[k] < t;
            if (k > 15) k = 15;
            i64 e = sat(b + D[k]) - xj; e *= e;
            if (k) { i64 f = sat(b + D[k - 1]) - xj; f *= f; if (f <= e) { e = f; --k; } }
            base[s] = b; best[s] = k; bc[s] = p->cost + e;
        }
        if (S >= keep) {                       /* every path has one candidate at most this expensive */
            if (S == keep) { for (i32 s = 0; s < S; ++s) if (bc[s] > bound) bound = bc[s]; }
            else { memcpy(key, bc, sizeof(i64) * S); select_keys(key, S, keep); for (i32 s = 0; s < keep; ++s) if (key[s] > bound) bound = key[s]; }
        } else {                               /* fewer paths than places: two candidates of every path */
            for (i32 s = 0; s < S; ++s) {
                const i32 *D = PDIFF[P[s].idx]; i32 q = best[s] ? best[s] - 1 : 1; i64 e = sat(base[s] + D[q]) - xj;
                e = P[s].cost + e * e; if (e > bound) bound = e;
                if (bc[s] > bound) bound = bc[s];
            }
        }
        for (i32 s = 0; s < S; ++s) {
            const i32 *D = PDIFF[P[s].idx]; i64 c = P[s].cost;
            for (i32 k = best[s]; k >= 0; --k) {
                i64 e = sat(base[s] + D[k]) - xj; e = c + e * e;
                if (e > bound) break;
                key[n++] = e << 12 | (s << 4 | k);
            }
            for (i32 k = best[s] + 1; k < 16; ++k) {
                i64 e = sat(base[s] + D[k]) - xj; e = c + e * e;
                if (e > bound) break;
                key[n++] = e << 12 | (s << 4 | k);
            }
        }
        if (n > keep) select_keys(key, n, keep);
        sort_keys(key, keep);
        for (i32 q = 0; q < keep; ++q) {
            i32 s = (i32)(key[q] >> 4 & 255), k = (i32)(key[q] & 15), dl = PDIFF[P[s].idx][k];
            Q[q].cost = key[q] >> 12; Q[q].dl = dl; Q[q].o2 = P[s].o1; Q[q].o1 = sat(base[s] + dl); Q[q].idx = PNEXT[P[s].idx][k];
            par[j][q] = (u8)s; nib[j][q] = ORDER[k];
        }
        memcpy(P, Q, sizeof(Path) * keep); S = keep;
    }
    u8 n[64]; i32 b = 0;
    for (i32 j = 63; j > 0; --j) { n[j] = nib[j][b]; b = par[j][b]; }
    n[0] = 0; header(out, x[0], b);
    for (i32 j = 0; j < 32; ++j) out[4 + j] = (u8)(n[2 * j] | n[2 * j + 1] << 4);
    return P[0].cost;
}

/* ---- the same search with AVX2 (picked at run time; 32-bit costs relative to the cheapest path) ------------------------ */
#if defined(_M_X64) || defined(__x86_64__)
#define HAVE_AVX2_PATH 1
#include <immintrin.h>
#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
#define TGT
#define ALIGN32 __declspec(align(32))
static i32 cpu_avx2(void) {
    int r[4];
    __cpuid(r, 0); if (r[0] < 7) return 0;
    __cpuid(r, 1); if ((r[2] & 0x18000000) != 0x18000000 || (_xgetbv(0) & 6) != 6) return 0;
    __cpuidex(r, 7, 0); return (r[1] & 0x120) == 0x120;             /* AVX2 and BMI2 */
}
#define CTZ_POPCNT(m) ((i32)__popcnt(m))
#else
#define TGT __attribute__((target("avx2,popcnt")))
#define ALIGN32 __attribute__((aligned(32)))
static i32 cpu_avx2(void) { return __builtin_cpu_supports("avx2") && __builtin_cpu_supports("popcnt"); }
#define CTZ_POPCNT(m) (__builtin_popcount(m))
#endif

static ALIGN32 i32 VDIFF[89][16];
static u8 SQUEEZE[256][8];      /* lanes of the set bits of a mask, in order */
static i32 TAILS[16];           /* sliding mask: 8 x -1, 8 x 0 */
static i32 use_avx2;

static void avx2_init(void) {
    use_avx2 = cpu_avx2();
    memcpy(VDIFF, PDIFF, sizeof(VDIFF));
    for (i32 m = 0; m < 256; ++m) { i32 n = 0; for (i32 b = 0; b < 8; ++b) if (m >> b & 1) SQUEEZE[m][n++] = (u8)b; }
    for (i32 k = 0; k < 16; ++k) TAILS[k] = k < 8 ? -1 : 0;
}

typedef uint32_t u32;

TGT static i32 count_le(const u32 *c, i32 n, u32 T) {
    __m256i t = _mm256_set1_epi32((i32)T), a = _mm256_setzero_si256();
    for (i32 i = 0; i < n; i += 8) {
        __m256i v = _mm256_load_si256((const __m256i *)(c + i));
        a = _mm256_sub_epi32(a, _mm256_cmpeq_epi32(_mm256_min_epu32(v, t), v));
    }
    __m128i h = _mm_add_epi32(_mm256_castsi256_si128(a), _mm256_extracti128_si256(a, 1));
    h = _mm_add_epi32(h, _mm_shuffle_epi32(h, 0x4e)); h = _mm_add_epi32(h, _mm_shuffle_epi32(h, 0xb1));
    return _mm_cvtsi128_si32(h);
}

/* order[r] = index of the r-th smallest of v[0..n-1], equal values in index order: all pairs, no branches on the data */
TGT static void rank_order(const u32 *v, i32 n, i32 *order) {
    ALIGN32 i32 c[72], rank[72];
    const __m256i flip = _mm256_set1_epi32((i32)0x80000000);
    for (i32 i = 0; i < n; i += 8) {
        _mm256_store_si256((__m256i *)(c + i), _mm256_xor_si256(_mm256_loadu_si256((const __m256i *)(v + i)), flip));
        _mm256_store_si256((__m256i *)(rank + i), _mm256_setzero_si256());
    }
    for (i32 i = 1; i < n; ++i) {
        __m256i ci = _mm256_set1_epi32(c[i]), a = _mm256_setzero_si256();
        for (i32 j = 0; j < i; j += 8) {
            __m256i gt = _mm256_cmpgt_epi32(_mm256_load_si256((__m256i *)(c + j)), ci);
            if (i - j < 8) gt = _mm256_and_si256(gt, _mm256_loadu_si256((__m256i *)(TAILS + 8 - (i - j))));
            _mm256_store_si256((__m256i *)(rank + j), _mm256_sub_epi32(_mm256_load_si256((__m256i *)(rank + j)), gt));
            a = _mm256_add_epi32(a, gt);
        }
        __m128i h = _mm_add_epi32(_mm256_castsi256_si128(a), _mm256_extracti128_si256(a, 1));
        h = _mm_add_epi32(h, _mm_shuffle_epi32(h, 0x4e)); h = _mm_add_epi32(h, _mm_shuffle_epi32(h, 0xb1));
        rank[i] = i + _mm_cvtsi128_si32(h);
    }
    for (i32 i = 0; i < n; ++i) order[rank[i]] = i;
}

/* the same for many values: stable radix sort of v - base */
static void radix_order(const u32 *v, i32 n, u32 base, u32 top, i32 *order, i32 *tmp) {
    for (i32 i = 0; i < n; ++i) order[i] = i;
    for (i32 sh = 0; sh < 32 && (top - base) >> sh; sh += 8) {
        i32 h[256] = {0}, a = 0;
        for (i32 i = 0; i < n; ++i) ++h[(v[i] - base) >> sh & 255];
        for (i32 b = 0; b < 256; ++b) { i32 t = h[b]; h[b] = a; a += t; }
        for (i32 i = 0; i < n; ++i) { i32 q = order[i]; tmp[h[(v[q] - base) >> sh & 255]++] = q; }
        memcpy(order, tmp, sizeof(i32) * n);
    }
}

/* beam_block; returns -1 when a cost does not fit in 32 bits (very loud noise): then beam_block does the block */
TGT static i64 beam_block_avx2(const int16_t *x, u8 *out) {
    ALIGN32 u32 c[WIDE * 16];
    u32 cv[WIDE * 16 + 8]; i32 ci[WIDE * 16 + 8], order[WIDE * 16 + 8], tmp[WIDE * 16];
    i32 o1[WIDE], o2[WIDE], dl[WIDE], ix[WIDE], b1[WIDE], b2[WIDE], bd[WIDE], bi[WIDE], base[WIDE]; u32 rc[WIDE], br[WIDE];
    u8 par[64][WIDE], nib[64][WIDE];
    const __m256i lo = _mm256_set1_epi32(-32768), hi = _mm256_set1_epi32(32767), ones = _mm256_set1_epi32(-1);
    const __m256i step8 = _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7);
    i64 total = 0; i32 S = 89;
    for (i32 s = 0; s < 89; ++s) { o1[s] = o2[s] = x[0]; dl[s] = 0; ix[s] = s; rc[s] = 0; }
    for (i32 j = 1; j < 64; ++j) {
        i32 keep = j < JWIDE ? WIDE : NARROW, chain = (j & 3) >= 2, n = 0, m = S * 16;
        const __m256i vx = _mm256_set1_epi32(x[j]);
        __m128i tmax = _mm_setzero_si128(), tmin = _mm_set1_epi32(-1), h[4];
        for (i32 s = 0; s < S; ++s) {
            i32 b = chain ? o2[s] + dl[s] : o1[s]; base[s] = b;
            __m256i vb = _mm256_set1_epi32(b), vr = _mm256_set1_epi32((i32)rc[s]), e0, e1;
            const i32 *D = VDIFF[ix[s]];
            e0 = _mm256_add_epi32(vb, _mm256_load_si256((const __m256i *)D)); e1 = _mm256_add_epi32(vb, _mm256_load_si256((const __m256i *)(D + 8)));
            e0 = _mm256_sub_epi32(_mm256_max_epi32(_mm256_min_epi32(e0, hi), lo), vx); e1 = _mm256_sub_epi32(_mm256_max_epi32(_mm256_min_epi32(e1, hi), lo), vx);
            e0 = _mm256_add_epi32(_mm256_mullo_epi32(e0, e0), vr); e1 = _mm256_add_epi32(_mm256_mullo_epi32(e1, e1), vr);
            e0 = _mm256_or_si256(e0, _mm256_xor_si256(_mm256_cmpeq_epi32(_mm256_max_epu32(e0, vr), e0), ones));   /* overflow: all ones */
            e1 = _mm256_or_si256(e1, _mm256_xor_si256(_mm256_cmpeq_epi32(_mm256_max_epu32(e1, vr), e1), ones));
            _mm256_store_si256((__m256i *)(c + 16 * s), e0); _mm256_store_si256((__m256i *)(c + 16 * s + 8), e1);
            e0 = _mm256_min_epu32(e0, e1);
            h[s & 3] = _mm_min_epu32(_mm256_castsi256_si128(e0), _mm256_extracti128_si256(e0, 1));
            if (s == S - 1) for (i32 k = (s & 3) + 1; k < 4; ++k) h[k] = h[s & 3];
            if ((s & 3) == 3 || s == S - 1) {                       /* cheapest candidate of each of four paths */
                __m128i a = _mm_min_epu32(_mm_unpacklo_epi32(h[0], h[1]), _mm_unpackhi_epi32(h[0], h[1]));
                __m128i b4 = _mm_min_epu32(_mm_unpacklo_epi32(h[2], h[3]), _mm_unpackhi_epi32(h[2], h[3]));
                a = _mm_min_epu32(_mm_unpacklo_epi64(a, b4), _mm_unpackhi_epi64(a, b4));
                tmax = _mm_max_epu32(tmax, a); tmin = _mm_min_epu32(tmin, a);
            }
        }
        tmax = _mm_max_epu32(tmax, _mm_shuffle_epi32(tmax, 0x4e)); tmax = _mm_max_epu32(tmax, _mm_shuffle_epi32(tmax, 0xb1));
        tmin = _mm_min_epu32(tmin, _mm_shuffle_epi32(tmin, 0x4e)); tmin = _mm_min_epu32(tmin, _mm_shuffle_epi32(tmin, 0xb1));
        u32 T = (u32)_mm_cvtsi128_si32(tmax), mn = (u32)_mm_cvtsi128_si32(tmin);     /* `S` candidates cost at most T */
        i32 have;
        if (S < keep) T = 0xfffffffe;
        if (T == 0xffffffff) return -1;
        have = count_le(c, m, T);
        if (have < keep) return -1;
        if (have > keep + (keep >> 2) + 8) {                        /* lower T while at least keep candidates meet it */
            u32 bad = mn - 1, good = T;                             /* counts below / not below keep (mn = 0: wraps, see mid) */
            for (;;) {
                double a = (double)(u32)(bad - mn + 1) + 1.0, b = (double)(good - mn) + 1.0;
                u32 mid = mn + (u32)_mm_cvtsd_f64(_mm_sqrt_sd(_mm_setzero_pd(), _mm_set_sd(a * b))) - 1;
                if (mid - mn >= good - mn) mid = good - 1;
                if ((u32)(good - mn) == 0 || (bad != mn - 1 && mid - mn <= bad - mn)) { if (good - bad <= 1) break; mid = bad + (good - bad) / 2; }
                i32 k = count_le(c, m, mid);
                if (k < keep) bad = mid; else { good = mid; have = k; if (k <= keep + (keep >> 2) + 8) break; }
                if (good - bad == 1) break;
            }
            T = good;
        }
        const __m256i vT = _mm256_set1_epi32((i32)T);
        for (i32 i = 0; i < m; i += 8) {
            __m256i v = _mm256_load_si256((__m256i *)(c + i));
            u32 k = (u32)_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(_mm256_min_epu32(v, vT), v)));
            __m256i sq = _mm256_cvtepu8_epi32(_mm_loadl_epi64((const __m128i *)SQUEEZE[k]));
            _mm256_storeu_si256((__m256i *)(cv + n), _mm256_permutevar8x32_epi32(v, sq));
            _mm256_storeu_si256((__m256i *)(ci + n), _mm256_add_epi32(_mm256_permutevar8x32_epi32(step8, sq), _mm256_set1_epi32(i)));
            n += CTZ_POPCNT(k);
        }
        if (n <= 64) rank_order(cv, n, order); else radix_order(cv, n, mn, T, order, tmp);
        for (i32 q = 0; q < keep; ++q) {
            i32 o = order[q], s = ci[o] >> 4, k = ci[o] & 15, d = PDIFF[ix[s]][k];
            br[q] = cv[o] - mn; bd[q] = d; b2[q] = o1[s]; b1[q] = sat(base[s] + d); bi[q] = PNEXT[ix[s]][k];
            par[j][q] = (u8)s; nib[j][q] = ORDER[k];
        }
        total += mn; S = keep;
        memcpy(o1, b1, sizeof(i32) * keep); memcpy(o2, b2, sizeof(i32) * keep); memcpy(dl, bd, sizeof(i32) * keep);
        memcpy(ix, bi, sizeof(i32) * keep); memcpy(rc, br, sizeof(i32) * keep);
    }
    _mm256_zeroupper();
    u8 nb[64]; i32 b = 0;
    for (i32 j = 63; j > 0; --j) { nb[j] = nib[j][b]; b = par[j][b]; }
    nb[0] = 0; header(out, x[0], b);
    for (i32 j = 0; j < 32; ++j) out[4 + j] = (u8)(nb[2 * j] | nb[2 * j + 1] << 4);
    return total;
}
#else
static void avx2_init(void) {}
#endif

static i64 search_block(const int16_t *x, u8 *out) {
#ifdef HAVE_AVX2_PATH
    if (use_avx2) { i64 c = beam_block_avx2(x, out); if (c >= 0) return c; }
#endif
    return beam_block(x, out);
}

/* 1: the AVX2 search is in use; on = 0 / 1 switches it (for the tests), -1 only asks */
API i32 tf_avx2(i32 on) {
#ifdef HAVE_AVX2_PATH
    if (on >= 0) use_avx2 = on && cpu_avx2();
    return use_avx2;
#else
    (void)on; return 0;
#endif
}

/* mul_audio_nch.encode_game: x = nb whole blocks; first = 0: x[-64..-1] is the block before (warm-up of the blind
 * encoder), 1: the channel starts here. Per block the better of the beam search and the blind encode. */
API void tf_encode_game(const int16_t *x, i64 nb, i32 first, u8 *out) {
    i64 cost = 0; i32 have = 0; u8 last[36] = {0};           /* equal neighbour blocks (silence): searched once */
    for (i64 k = 0; k < nb; ++k, x += 64, out += 36) {
        i32 same = have && !memcmp(x, x - 64, 128);
        u8 beam[36], blind[36];
        if (same) memcpy(beam, last, 36); else { cost = search_block(x, beam); memcpy(last, beam, 36); have = 1; }
        blind_block(x, (k == 0 && first) ? 0 : warm_index(x - 64), blind);
        memcpy(out, block_sse(blind, x) < cost ? blind : beam, 36);
    }
}

/* sums for the SNR: signal and squared error of n samples */
API void tf_sums(const int16_t *ref, const int16_t *got, i64 n, i64 *sig, i64 *err) {
    i64 a = 0, b = 0;
    for (i64 i = 0; i < n; ++i) { i32 r = ref[i], d = r - got[i]; a += (i64)r * r; b += (i64)d * d; }
    *sig = a; *err = b;
}

/* ---- textures (scripts/tex_convert.py) ------------------------------------------------------------------------------ */
static i64 tiled_index(i64 x, i64 y, i64 aw, i32 lb) {
    i64 macro = ((x >> 5) + (y >> 5) * (aw >> 5)) << (lb + 7), micro = ((x & 7) + ((y & 6) << 2)) << lb;
    i64 off = macro + ((micro & ~(i64)15) << 1) + (micro & 15) + ((y & 8) << (3 + lb)) + ((y & 1) << 4);
    return (((off & ~(i64)511) << 3) + ((off & 448) << 2) + (off & 63) + ((y & 16) << 7) + (((((y & 8) >> 2) + (x >> 3)) & 3) << 6)) >> lb;
}

/* tex_convert.swap_endian of the two 32-bit words in v */
static inline uint64_t swap_words(uint64_t v, i32 endian) {
    const uint64_t m8 = 0x00ff00ff00ff00ffull, m16 = 0x0000ffff0000ffffull;
    if (endian == 1 || endian == 2) v = (v & m8) << 8 | (v >> 8 & m8);
    if (endian == 2 || endian == 3) v = (v & m16) << 16 | (v >> 16 & m16);
    return v;
}

/* untile_level of the endian-swapped data: src = nblk blocks of bpb (4, 8, 16) bytes as they are in the Xbox file.
 * The index of a block is 1024 * (its 32x32 tile) + a value of (x & 31, y & 31). 0 = done, -1 = an index is out of range. */
API i32 tf_untile(const u8 *src, i64 nblk, i64 goff, i64 aw, i64 ox, i64 oy, i64 wb, i64 hb, i32 bpb, i32 endian, u8 *out) {
    i32 lb = bpb == 4 ? 2 : bpb == 8 ? 3 : 4; int16_t tab[32][32];
    for (i32 y = 0; y < 32; ++y) for (i32 x = 0; x < 32; ++x) tab[y][x] = (int16_t)tiled_index(x, y, 32, lb);
    for (i64 yy = oy; yy < oy + hb; ++yy) {
        const int16_t *t = tab[yy & 31]; i64 row = (yy >> 5) * (aw >> 5);
        for (i64 xx = ox; xx < ox + wb; ++xx, out += bpb) {
            i64 i = ((row + (xx >> 5)) << 10) + t[xx & 31] + goff;
            if (i < 0 || i >= nblk) return -1;
            const u8 *p = src + i * bpb;
            if (bpb == 4) { uint32_t v; memcpy(&v, p, 4); v = (uint32_t)swap_words(v, endian); memcpy(out, &v, 4); }
            else for (i32 k = 0; k < bpb; k += 8) { uint64_t v; memcpy(&v, p + k, 8); v = swap_words(v, endian); memcpy(out + k, &v, 8); }
        }
    }
    return 0;
}

/* encode_red_color_block(decode_bc4(b)): the colour block whose red follows a BC4 block (G = 63, B = 0) */
static void red_block(const u8 *b, u8 *o) {
    i32 pal[8], cnt[8] = {0}, a0 = b[0], a1 = b[1], mn = 255, mx = 0, n = 0, val[8], num[8], slot[8];
    uint64_t bits = 0; u8 ix[16];
    pal[0] = a0; pal[1] = a1;
    if (a0 > a1) for (i32 i = 1; i < 7; ++i) pal[i + 1] = ((7 - i) * a0 + i * a1) / 7;
    else { for (i32 i = 1; i < 5; ++i) pal[i + 1] = ((5 - i) * a0 + i * a1) / 5; pal[6] = 0; pal[7] = 255; }
    for (i32 i = 0; i < 6; ++i) bits |= (uint64_t)b[2 + i] << (8 * i);
    for (i32 i = 0; i < 16; ++i) { ix[i] = (u8)(bits >> (3 * i) & 7); ++cnt[ix[i]]; }
    for (i32 k = 0; k < 8; ++k) if (cnt[k]) {
        slot[k] = n; val[n] = pal[k]; num[n++] = cnt[k];
        if (pal[k] < mn) mn = pal[k];
        if (pal[k] > mx) mx = pal[k];
    }
    i32 lo5 = mn * 31 / 255, hi5 = (mx * 31 + 254) / 255, best = 0x7fffffff, ba = 0, bb = 0; u8 bix[8] = {0};
    for (i32 dl = -1; dl <= 2; ++dl) for (i32 dh = 1; dh >= -2; --dh) {
        i32 p = clip(hi5 + dh, 0, 31), q = clip(lo5 + dl, 0, 31), a5 = p > q ? p : q, b5 = p > q ? q : p;
        i32 ia = a5 << 3 | a5 >> 2, ib = b5 << 3 | b5 >> 2, c[4], err = 0; u8 t[8];
        c[0] = ia; c[1] = ib; c[2] = (2 * ia + ib) / 3; c[3] = (ia + 2 * ib) / 3;
        for (i32 k = 0; k < n && err < best; ++k) {
            i32 m = 0, d = abs(val[k] - c[0]);
            for (i32 z = 1; z < 4; ++z) { i32 e = abs(val[k] - c[z]); if (e < d) { d = e; m = z; } }
            t[k] = (u8)m; err += num[k] * d * d;
        }
        if (err < best) { best = err; ba = a5; bb = b5; memcpy(bix, t, 8); }
    }
    i32 c0 = ba << 11 | 63 << 5, c1 = bb << 11 | 63 << 5; uint32_t w = 0;
    if (ba != bb) for (i32 i = 0; i < 16; ++i) w |= (uint32_t)bix[slot[ix[i]]] << (2 * i);
    o[0] = (u8)c0; o[1] = (u8)(c0 >> 8); o[2] = (u8)c1; o[3] = (u8)(c1 >> 8);
    for (i32 i = 0; i < 4; ++i) o[4 + i] = (u8)(w >> (8 * i));
}

/* dxn_to_dxt5 in place: n blocks of 16 bytes */
API void tf_dxn_to_dxt5(u8 *b, i64 n) {
    u8 last[8] = {0}, enc[8];
    red_block(last, enc);
    for (; n > 0; --n, b += 16) {
        if (memcmp(last, b, 8)) { memcpy(last, b, 8); red_block(last, enc); }
        memcpy(b, b + 8, 8); memcpy(b + 8, enc, 8);
    }
}

/* ---- zlib streams (libdeflate, MIT licence, tools/native/libdeflate) ------------------------------------------------- */
#include "libdeflate/libdeflate.h"

/* bytes written, or -1 (broken stream, or out does not have exactly the room) */
API i64 tf_inflate(const u8 *in, i64 n, u8 *out, i64 cap) {
    struct libdeflate_decompressor *d = libdeflate_alloc_decompressor();
    size_t got = 0, used = 0;
    if (!d) return -1;
    enum libdeflate_result r = libdeflate_zlib_decompress_ex(d, in, (size_t)n, out, (size_t)cap, &used, &got);
    libdeflate_free_decompressor(d);
    return r == LIBDEFLATE_SUCCESS ? (i64)got : -1;
}

API i64 tf_deflate_bound(i64 n) { return (i64)libdeflate_zlib_compress_bound(NULL, (size_t)n); }

API i64 tf_deflate(const u8 *in, i64 n, i32 level, u8 *out, i64 cap) {
    struct libdeflate_compressor *c = libdeflate_alloc_compressor(level);
    if (!c) return -1;
    size_t got = libdeflate_zlib_compress(c, in, (size_t)n, out, (size_t)cap);
    libdeflate_free_compressor(c);
    return got ? (i64)got : -1;
}
