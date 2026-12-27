/* trudev.c - native kernels for the developer tools (never part of the installer). Optional: tools/trudev.py falls back to
 * the Python package when the library is missing; the bytes are the same.
 *
 * td_bsdiff: the matching of bsdiff4 1.4.2 (core.diff), same triples, same diff and extra bytes. What differs:
 *   - the suffix array (unique for a text, whatever sorts it) comes from libsais: linear time and 4 bytes per position
 *     instead of a quicksort with 16;
 *   - the binary search walks the same midpoints from (0, n), so it ends at the same pair, but a midpoint outside the
 *     range of suffixes that share the first three bytes with the pattern is decided from the range alone. Suffixes shorter
 *     than three bytes are always compared: bsdiff4 compares only their length, which is not the sort order.
 * No global state; called through ctypes, which releases the GIL. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <xmmintrin.h>
#include "libsais/libsais.h"
#if defined(_MSC_VER)
#include <intrin.h>
#define API __declspec(dllexport)
static inline unsigned low_bit(uint64_t x) { unsigned long k; _BitScanForward64(&k, x); return k; }
#else
#define API __attribute__((visibility("default")))
static inline unsigned low_bit(uint64_t x) { return (unsigned)__builtin_ctzll(x); }
#endif
typedef int64_t i64;
typedef int32_t i32;
typedef uint8_t u8;

API i32 td_abi(void) { return 1; }
API void td_free(void *p) { free(p); }

static inline i64 matchlen(const u8 *a, i64 an, const u8 *b, i64 bn) {
    i64 i = 0, n = an < bn ? an : bn;
    for (; i + 8 <= n; i += 8) {
        uint64_t x, y; memcpy(&x, a + i, 8); memcpy(&y, b + i, 8);
        if (x != y) return i + (low_bit(x ^ y) >> 3);
    }
    while (i < n && a[i] == b[i]) i++;
    return i;
}

typedef struct { const u8 *src; i64 n; i32 *sa; i32 *lo; i64 r1, r2; } Index;   /* lo[k]..lo[k]+cnt: suffixes with prefix k */
#define KEY(p) ((i32)(p)[0] << 16 | (i32)(p)[1] << 8 | (p)[2])

/* One search for each of dst + at .. at + k: the queries take turns, each waiting for memory that is already on its way (the
 * array and the text are far larger than the caches, so a search on its own is mostly waiting). */
#define BATCH 32
typedef struct { i64 len, pos; } Hit;
static void search(const Index *X, const u8 *dst, i64 m, i64 at, int k, Hit *hit) {
    const u8 *a = X->src; const i32 *sa = X->sa; i64 n = X->n, lo[BATCH], hi[BATCH], bl[BATCH], bh[BATCH], mid[BATCH]; int act[BATCH], na = 0, i, j;
    for (i = 0; i < k; i++) if (X->lo && m - (at + i) >= 3) _mm_prefetch((const char *)(X->lo + 2 * (i64)KEY(dst + at + i)), _MM_HINT_T0);
    for (i = 0; i < k; i++) {
        lo[i] = 0; hi[i] = n; bl[i] = 0; bh[i] = n + 1; act[na++] = i;
        if (X->lo && m - (at + i) >= 3) { i32 c = KEY(dst + at + i); bl[i] = X->lo[2 * (i64)c]; bh[i] = X->lo[2 * (i64)c + 1]; }
    }
    while (na) {
        int nb = 0;
        for (j = 0; j < na; j++) {                      /* on to the next midpoint that has to be compared */
            i = act[j];
            while (hi[i] - lo[i] >= 2) {
                i64 q = lo[i] + (hi[i] - lo[i]) / 2;
                if (q != X->r1 && q != X->r2) {
                    if (q < bl[i]) { lo[i] = q; continue; }            /* q > 0 here: never the empty suffix */
                    if (q >= bh[i]) { hi[i] = q; continue; }
                }
                mid[i] = q; _mm_prefetch((const char *)(sa + q), _MM_HINT_T0); act[nb++] = i; break;
            }
        }
        na = nb;
        for (j = 0; j < na; j++) _mm_prefetch((const char *)(a + sa[mid[act[j]]]), _MM_HINT_T0);
        for (j = 0; j < na; j++) {
            i64 s, l, bn; i = act[j]; bn = m - (at + i); s = sa[mid[i]]; l = n - s < bn ? n - s : bn;
            if (memcmp(a + s, dst + at + i, (size_t)l) < 0) lo[i] = mid[i]; else hi[i] = mid[i];
        }
    }
    for (i = 0; i < k; i++) { _mm_prefetch((const char *)(sa + lo[i]), _MM_HINT_T0); _mm_prefetch((const char *)(sa + hi[i]), _MM_HINT_T0); }
    for (i = 0; i < k; i++) {
        i64 p = sa[lo[i]], q = sa[hi[i]], bn = m - (at + i), x = matchlen(a + p, n - p, dst + at + i, bn), y = matchlen(a + q, n - q, dst + at + i, bn);
        hit[i].len = x > y ? x : y; hit[i].pos = x > y ? p : q;
    }
}

static int build(Index *X, const u8 *src, i64 n) {
    i64 i, at = 1; u8 t[4] = {0}; i32 k1 = -1, k2 = -1;
    X->src = src; X->n = n; X->r1 = X->r2 = -1; X->lo = NULL;
    X->sa = (i32 *)malloc((size_t)(n + 1) * 4); if (!X->sa) return -1;
    X->sa[0] = (i32)n;
    if (n && libsais(src, X->sa + 1, (i32)n, 0, NULL)) return -1;
    if (n < 3) return 0;
    X->lo = (i32 *)calloc((size_t)2 << 24, 4); if (!X->lo) return -1;
    for (i = 0; i + 3 <= n; i++) X->lo[2 * (i64)KEY(src + i) + 1]++;
    t[0] = src[n - 1]; k1 = KEY(t); t[0] = src[n - 2]; t[1] = src[n - 1]; k2 = KEY(t);
    for (i = 0; i < 1 << 24; i++) {                    /* a short suffix sorts just before the prefix it gives with zeros */
        i32 c = X->lo[2 * i + 1]; at += (i == k1) + (i == k2);
        X->lo[2 * i] = (i32)at; at += c; X->lo[2 * i + 1] = (i32)at;
    }
    for (i = 1; i <= n; i++) { if (X->sa[i] == n - 1) X->r1 = i; else if (X->sa[i] == n - 2) X->r2 = i; }
    return at == n + 1 ? 0 : -2;
}

/* diff, extra: m bytes each; *ctl: malloc'd triples (td_free); out: number of triples, diff length, extra length */
API i32 td_bsdiff(const u8 *src, i64 n, const u8 *dst, i64 m, u8 *diff, u8 *extra, i64 **ctl, i64 *out) {
    Index X; i64 len = 0, scan = 0, lastscan = 0, lastpos = 0, lastoff = 0, pos = 0, nc = 0, cap = 1024, nd = 0, ne = 0; i32 rc;
    i64 *C = NULL, have = 0, base = 0; Hit H[BATCH]; int step = 1; *ctl = NULL;
    if (n < 0 || m < 0 || n > 0x7ffffff0) return -3;
    rc = build(&X, src, n); if (rc) goto end;
    rc = -1; C = (i64 *)malloc((size_t)cap * 24); if (!C) goto end;
    while (scan < m) {
        i64 old = 0, sc;
        scan += len;
        for (sc = scan; scan < m; scan++) {
            if (scan >= base + have) {                 /* ahead by 1, 2, 4 .. positions while the loop goes on without a match */
                base = scan; have = m - scan < step ? m - scan : step; search(&X, dst, m, base, (int)have, H);
                if (step < BATCH) step *= 2;
            }
            len = H[scan - base].len; pos = H[scan - base].pos;
            for (; sc < scan + len; sc++) if (sc + lastoff < n && src[sc + lastoff] == dst[sc]) old++;
            if ((len == old && len != 0) || len > old + 8) { step = len > 1 ? 1 : step; break; }
            if (scan + lastoff < n && src[scan + lastoff] == dst[scan]) old--;
        }
        if (len != old || scan == m) {
            i64 lenb = 0, lenf = 0, i, s, best, el;
            for (i = 0, s = 0, best = 0; lastscan + i < scan && lastpos + i < n;) {
                if (src[lastpos + i] == dst[lastscan + i]) s++;
                i++;
                if (2 * s - i > 2 * best - lenf) { best = s; lenf = i; }
            }
            if (scan < m) for (i = 1, s = 0, best = 0; scan >= lastscan + i && pos >= i; i++) {
                if (src[pos - i] == dst[scan - i]) s++;
                if (2 * s - i > 2 * best - lenb) { best = s; lenb = i; }
            }
            if (lastscan + lenf > scan - lenb) {
                i64 ov = (lastscan + lenf) - (scan - lenb), bl = 0;
                for (i = 0, s = 0, best = 0; i < ov; i++) {
                    if (dst[lastscan + lenf - ov + i] == src[lastpos + lenf - ov + i]) s++;
                    if (dst[scan - lenb + i] == src[pos - lenb + i]) s--;
                    if (s > best) { best = s; bl = i + 1; }
                }
                lenf += bl - ov; lenb -= bl;
            }
            for (i = 0; i < lenf; i++) diff[nd + i] = (u8)(dst[lastscan + i] - src[lastpos + i]);
            el = (scan - lenb) - (lastscan + lenf); memcpy(extra + ne, dst + lastscan + lenf, (size_t)el);
            nd += lenf; ne += el;
            if (nc == cap) { i64 *q = (i64 *)realloc(C, (size_t)(cap *= 2) * 24); if (!q) goto end; C = q; }
            C[3 * nc] = lenf; C[3 * nc + 1] = el; C[3 * nc + 2] = (pos - lenb) - (lastpos + lenf); nc++;
            lastscan = scan - lenb; lastpos = pos - lenb; lastoff = pos - scan;
        }
    }
    out[0] = nc; out[1] = nd; out[2] = ne; *ctl = C; C = NULL; rc = 0;
end:
    free(C); free(X.sa); free(X.lo); return rc;
}
