/* mul_beam.c - native beam search of tools/mul_audio_nch.py (the .mul IMA encoder for tru.exe's own decoder).
 *
 * Same result as mul_audio_nch._beam_blocks(X, K, K0, J0, chunk, half) for every half (the window search of the Python
 * code returns the bytes of the full search; this code runs the full search with an exact pruning bound instead):
 *   - key of a candidate = ((cost + err) << 12) + path * 16 + position, all int64; err = clip(diff + base - x,
 *     -32768 - x, 32767 - x)^2; the keep smallest keys, ascending (keys are unique, so the order is fixed)
 *   - base = o1 for j % 4 in (0, 1), o2 + dl for j % 4 in (2, 3); o1' = sat(base + dl'); o2' = o1; idx' = NEXT
 *   - back pointers as uint8 like the numpy arrays
 * Merge: the 16 keys of a path fall into two streams, to the right and to the left of the zero crossing of its errors, both
 * strictly ascending (stream_next); the keep smallest keys of a step are the first keep of the merge of all streams, taken
 * from a tournament tree without data dependent branches (score_step). The samples, steps and diffs fit 32 bits, only
 * costs and keys need 64. SSE2 where the CPU is x86-64 (always there), plain C elsewhere, same result. Integer
 * arithmetic only, no floating point.
 * Three smaller loops around the same encoder, one block at a time instead of numpy over all blocks side by side:
 *   ima_blocks   the plain IMA encoder (wave_convert._enc_step with the warm-up over the block before) of the Wave sounds
 *                and of the blind encode every .mul block is compared with
 *   game_decode  mul_audio_nch.decode_game, tru.exe's own .mul decoder
 *   fsb_decode   audio_parse.ima_decode_fsb, the decoder of the Wave sounds
 * Tables (DIFF [89 * 16], NEXT [89 * 16], ORDER [16]) come from the caller (mul_audio_nch.py), so they are the same.
 * C standard library only (malloc, free, memset). No global state in the default build: thread safe.
 * Build: python tools/native/build_mul_beam.py (MSVC through vswhere on Windows, gcc or Docker debian:12 for Linux), or
 *   Windows: cl /nologo /O2 /LD mul_beam.c /Fe:mul_beam.dll
 *   Linux:   gcc -O2 -fPIC -shared -o mul_beam.so mul_beam.c
 * Check:  python tools/native/test_mul_beam.py   (native = numpy, byte for byte)
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#define MUL_BEAM_API __declspec(dllexport)
#else
#define MUL_BEAM_API __attribute__((visibility("default")))
#endif

#if defined(_M_X64) || defined(__x86_64__)   /* SSE2 is part of every x86-64 CPU: no check at run time */
#include <emmintrin.h>
#define MUL_BEAM_SSE2 1
#if defined(_MSC_VER)
#include <intrin.h>
#endif
#endif

#define MUL_BEAM_ABI 1  /* mul_audio_nch.py loads the library only when mul_beam_version() returns this */

#if defined(MUL_BEAM_STATS)   /* counters (not thread safe, measurement builds only) */
static int64_t g_stats[8];
#define STAT(i) (g_stats[i]++)
#else
#define STAT(i) ((void)0)
#endif

#define NSTEP 89
#define MAX_PATHS 256   /* back pointers are uint8 in the Python code */

typedef struct {           /* one side of a path: its keys in ascending order (see stream_next) */
    const int32_t *drow;
    int64_t pre;
    int32_t tb;
    int32_t pos, dir, end;  /* next position, +1 / -1, the position after the last one */
    int32_t run;            /* left side: so many clipped positions 0 .. run - 1 are still to come, in rising order */
} Stream;

typedef struct {
    Stream stream[2 * MAX_PATHS];      /* 2 p = the right side of path p, 2 p + 1 = its left side */
    int32_t right[MAX_PATHS];          /* first position of path p with diff + tb >= 0 */
    int64_t tree[2 * MAX_PATHS];       /* tournament: [0] the smallest key, [1 ..] the loser of every match */
    int64_t win[4 * MAX_PATHS];
    int64_t cost[MAX_PATHS];
    int32_t o1[MAX_PATHS], o2[MAX_PATHS], dl[MAX_PATHS], idx[MAX_PATHS], base[MAX_PATHS];
    int32_t n_o1[MAX_PATHS], n_o2[MAX_PATHS], n_dl[MAX_PATHS], n_idx[MAX_PATHS];
    int32_t diff[NSTEP * 16], next[NSTEP * 16];      /* the caller's int64 tables, all values fit */
    int64_t heap[MAX_PATHS * 16];
    uint8_t par_h[64][MAX_PATHS];
    uint8_t nib_h[64][MAX_PATHS];
} BeamState;

static int32_t sat16(int32_t v) {
    if (v < -32768) {
        return -32768;
    }
    return v > 32767 ? 32767 : v;
}

static int64_t clip_sq(int32_t v, int32_t lo_b, int32_t hi_b) {
    v = v < lo_b ? lo_b : v;
    v = v > hi_b ? hi_b : v;
    return (int64_t)v * v;                           /* up to 65535^2: more than 31 bits */
}

/* how many of the 16 rising values drow[k] + tb are below limit */
static int count_below(const int32_t *drow, int32_t tb, int32_t limit) {
#if defined(MUL_BEAM_SSE2)
    __m128i edge = _mm_set1_epi32(limit - tb);
    __m128i a = _mm_cmplt_epi32(_mm_loadu_si128((const __m128i *)drow), edge);
    __m128i b = _mm_cmplt_epi32(_mm_loadu_si128((const __m128i *)(drow + 4)), edge);
    __m128i c = _mm_cmplt_epi32(_mm_loadu_si128((const __m128i *)(drow + 8)), edge);
    __m128i d = _mm_cmplt_epi32(_mm_loadu_si128((const __m128i *)(drow + 12)), edge);
    unsigned mask = (unsigned)_mm_movemask_epi8(_mm_packs_epi16(_mm_packs_epi32(a, b), _mm_packs_epi32(c, d)));
    mask = (mask + 1) | 0x10000;                     /* the ones are the low bits: the lowest zero is the count */
#if defined(_MSC_VER)
    unsigned long bit;
    _BitScanForward(&bit, mask & (0u - mask));
    return (int)bit;
#else
    return __builtin_ctz(mask);
#endif
#else
    int count = 0;
    for (int k = 0; k < 16; k++) {
        count += drow[k] + tb < limit;
    }
    return count;
#endif
}

/* The diffs rise strictly over the positions and lo_b <= 0 <= hi_b, so the error clip(diff + tb)^2 of a path falls up to
 * the zero crossing and rises after it: walking right and walking left from the crossing both give non-decreasing
 * errors. Equal errors only come from clipping; to the right they come out in rising position anyway, to the left the
 * clipped prefix (positions 0 .. run - 1, all lo_b^2) is handed out in rising position too. So both streams are strictly
 * ascending, and the keep smallest keys of the step are the first keep of the merge of all streams. */
static int64_t stream_next(Stream *s, int32_t lo_b, int32_t hi_b) {
    if (s->pos == s->end) {
        if (s->run == 0) {
            return INT64_MAX;
        }
        s->pos = 0;
        s->dir = 1;
        s->end = s->run;
        s->run = 0;
    }
    int32_t pos = s->pos;
    s->pos += s->dir;
    return s->pre + (clip_sq(s->drow[pos] + s->tb, lo_b, hi_b) << 12) + pos;
}

static void path_start(BeamState *st, int p, int32_t xj, int32_t lo_b) {
    STAT(0);
    const int32_t *drow = st->diff + st->idx[p] * 16;
    int32_t tb = st->base[p] - xj;
    int64_t pre = (st->cost[p] << 12) + (int64_t)p * 16;
    int right = count_below(drow, tb, 0);
    int run = drow[0] + tb > lo_b ? 0 : count_below(drow, tb, lo_b + 1);
    if (run > right) {
        run = right;                                 /* lo_b = 0: a zero diff + tb is the crossing, not the run */
    }
    Stream r = {drow, pre, tb, right, 1, 16, 0};
    Stream l = {drow, pre, tb, right - 1, -1, run - 1, run};
    st->right[p] = right;
    st->stream[2 * p] = r;
    st->stream[2 * p + 1] = l;
}

/* first matches of all streams; returns the number of leaves (a power of two, >= 2) */
static int tree_build(BeamState *st, int S, int32_t lo_b, int32_t hi_b) {
    int leaves = 2;
    while (leaves < 2 * S) {
        leaves *= 2;
    }
    int64_t *win = st->win;
    for (int i = 0; i < 2 * S; i++) {
        win[leaves + i] = stream_next(&st->stream[i], lo_b, hi_b);
    }
    for (int i = 2 * S; i < leaves; i++) {
        win[leaves + i] = INT64_MAX;
    }
    for (int i = leaves - 1; i > 0; i--) {
        int64_t a = win[2 * i];
        int64_t b = win[2 * i + 1];
        win[i] = a < b ? a : b;
        st->tree[i] = a < b ? b : a;
    }
    st->tree[0] = win[1];
    return leaves;
}

/* The keep smallest keys of the step, ascending, to st->heap; returns how many there are. A key names its stream (path
 * and side), so the tree only holds keys: a new key plays the matches on its way up, the smaller one goes on (no branch
 * depends on the data). */
static int score_step(BeamState *st, int S, int keep, int32_t xj) {
    int32_t lo_b = -32768 - xj;
    int32_t hi_b = 32767 - xj;
    for (int p = 0; p < S; p++) {
        path_start(st, p, xj, lo_b);
    }
    int leaves = tree_build(st, S, lo_b, hi_b);
    int64_t *tree = st->tree;
    int64_t top = tree[0];
    int out = 0;
    while (out < keep && top != INT64_MAX) {
        st->heap[out++] = top;
        STAT(3);
        int sel = (int)(top & 4095);
        int id = 2 * (sel >> 4) + ((sel & 15) < st->right[sel >> 4]);
        top = stream_next(&st->stream[id], lo_b, hi_b);
        for (int i = (leaves + id) >> 1; i > 0; i >>= 1) {
            int64_t other = tree[i];
            tree[i] = other < top ? top : other;
            top = other < top ? other : top;
        }
    }
    return out;
}

/* the kept keys -> state of the next step and back pointers of step j */
static void advance_step(BeamState *st, int j, int keep, const int64_t *order) {
    const int32_t *diff = st->diff;
    const int32_t *next = st->next;
    for (int r = 0; r < keep; r++) {
        int64_t key = st->heap[r];
        int sel = (int)(key & 4095);
        int par = sel >> 4;
        int ps = sel & 15;
        int32_t idxp = st->idx[par];
        int32_t dl = diff[idxp * 16 + ps];
        st->n_dl[r] = dl;
        st->n_o2[r] = st->o1[par];
        st->n_o1[r] = sat16(st->base[par] + dl);
        st->n_idx[r] = next[idxp * 16 + ps];
        st->par_h[j][r] = (uint8_t)par;
        st->nib_h[j][r] = (uint8_t)order[ps];
    }
    for (int r = 0; r < keep; r++) {
        st->cost[r] = st->heap[r] >> 12;
        st->o1[r] = st->n_o1[r];
        st->o2[r] = st->n_o2[r];
        st->dl[r] = st->n_dl[r];
        st->idx[r] = st->n_idx[r];
    }
}

static void pack_block(const BeamState *st, int64_t first, uint8_t *out) {
    uint8_t nibs[64];
    int64_t b = 0;                                   /* the cheapest path is the first one */
    nibs[0] = 0;
    for (int j = 63; j > 0; j--) {
        nibs[j] = st->nib_h[j][b];
        b = st->par_h[j][b];
    }
    uint16_t p16 = (uint16_t)(int16_t)first;
    out[0] = (uint8_t)(p16 & 255);
    out[1] = (uint8_t)(p16 >> 8);
    out[2] = (uint8_t)b;                             /* path of sample 1 = start index */
    out[3] = 0;
    for (int i = 0; i < 32; i++) {
        out[4 + i] = (uint8_t)(nibs[2 * i] | (nibs[2 * i + 1] << 4));
    }
}

static int64_t beam_block(BeamState *st, const int64_t *x, int K, int K0, int J0, const int64_t *order, uint8_t *out) {
    int S = NSTEP;
    STAT(2);
    for (int p = 0; p < NSTEP; p++) {
        st->idx[p] = p;
        st->o1[p] = (int32_t)x[0];
        st->o2[p] = (int32_t)x[0];
        st->dl[p] = 0;
        st->cost[p] = 0;
    }
    for (int j = 1; j < 64; j++) {
        int keep = j < J0 ? K0 : K;
        if (keep > S * 16) {
            keep = S * 16;
        }
        int middle = (j % 4) >= 2;
        for (int p = 0; p < S; p++) {
            st->base[p] = middle ? st->o2[p] + st->dl[p] : st->o1[p];
        }
        score_step(st, S, keep, (int32_t)x[j]);                  /* keys come out ascending */
        advance_step(st, j, keep, order);
        S = keep;
    }
    pack_block(st, x[0], out);
    return st->cost[0];
}

/* X [nblk, 64] int64 samples -> out [nblk, 36] uint8, sse [nblk] int64. Returns 0, or -1 for parameters the fixed
 * buffers do not cover (then nothing is written and the caller falls back to numpy). */
MUL_BEAM_API int mul_beam_blocks(const int64_t *X, int64_t nblk, int K, int K0, int J0, const int64_t *diff,
                                 const int64_t *next, const int64_t *order, uint8_t *out, int64_t *sse) {
    if (K < 1 || K0 < 1 || K > MAX_PATHS || K0 > MAX_PATHS || nblk < 0) {
        return -1;
    }
    BeamState *st = (BeamState *)malloc(sizeof(BeamState));
    if (st == NULL) {
        return -1;
    }
    memset(st, 0, sizeof(BeamState));
    for (int k = 0; k < NSTEP * 16; k++) {
        st->diff[k] = (int32_t)diff[k];
        st->next[k] = (int32_t)next[k];
    }
    for (int64_t b = 0; b < nblk; b++) {
        sse[b] = beam_block(st, X + b * 64, K, K0, J0, order, out + b * 36);
    }
    free(st);
    return 0;
}

#if defined(MUL_BEAM_STATS)
/* counters since the last call (then reset): 0 path_start, 2 blocks, 3 merge pops */
MUL_BEAM_API void mul_beam_stats(int64_t *out) {
    for (int i = 0; i < 8; i++) {
        out[i] = g_stats[i];
        g_stats[i] = 0;
    }
}
#endif

typedef struct {
    int32_t pred, idx;
} ImaState;

/* wave_convert._enc_step for one sample; returns the nibble */
static int ima_step(ImaState *s, int32_t x, const int32_t *step_table, const int32_t *index_table) {
    int32_t step = step_table[s->idx];
    int32_t d = x - s->pred;
    int32_t sign = d >> 31;                          /* 0 or -1: no branch on the data */
    d = (d ^ sign) - sign;
    int32_t vp = step >> 3;
    int32_t m = -(int32_t)(d >= step);
    int nib = m & 4;
    d -= m & step;
    vp += m & step;
    step >>= 1;
    m = -(int32_t)(d >= step);
    nib |= m & 2;
    d -= m & step;
    vp += m & step;
    step >>= 1;
    m = -(int32_t)(d >= step);
    nib |= m & 1;
    vp += m & step;
    s->pred = sat16(s->pred + ((vp ^ sign) - sign));
    int32_t idx = s->idx + index_table[nib];
    idx = idx < 0 ? 0 : idx;
    s->idx = idx > 88 ? 88 : idx;
    return nib | (sign & 8);
}

/* X [nblk, 64] int32 samples -> out [nblk, 36] uint8. A block starts with the index its predecessor ends with when that is
 * encoded from index 0; first[i] != 0 (or i = 0): index 0. shift 1: the nibble of sample j at position j - 1 (FSB, Wave
 * sounds), 0: at position j (.mul). step [89], index [8] from the caller. Returns 0, -1 for a shift it does not know. */
MUL_BEAM_API int ima_blocks(const int32_t *X, int64_t nblk, const uint8_t *first, int shift, const int32_t *step,
                            const int32_t *index, uint8_t *out) {
    if (shift < 0 || shift > 1 || nblk < 0) {
        return -1;
    }
    for (int64_t b = 0; b < nblk; b++) {
        const int32_t *x = X + b * 64;
        ImaState s = {0, 0};
        if (b > 0 && !(first != NULL && first[b])) {
            const int32_t *before = x - 64;
            s.pred = before[0];
            for (int j = 1; j < 64; j++) {
                ima_step(&s, before[j], step, index);
            }
        }
        s.pred = x[0];
        uint16_t p16 = (uint16_t)(int16_t)x[0];
        uint8_t *o = out + b * 36;
        o[0] = (uint8_t)(p16 & 255);
        o[1] = (uint8_t)(p16 >> 8);
        o[2] = (uint8_t)s.idx;
        memset(o + 3, 0, 33);
        for (int j = 1; j < 64; j++) {
            int at = j - shift;
            o[4 + (at >> 1)] |= (uint8_t)(ima_step(&s, x[j], step, index) << (4 * (at & 1)));
        }
    }
    return 0;
}

/* mul_audio_nch.decode_game: blocks [nblk, 36] uint8 -> out [nblk, 64] int16; diff [89 * 16] and next [89 * 16] by step
 * index and nibble from the caller */
MUL_BEAM_API int game_decode(const uint8_t *blocks, int64_t nblk, const int32_t *diff, const int32_t *next, int16_t *out) {
    if (nblk < 0) {
        return -1;
    }
    for (int64_t b = 0; b < nblk; b++) {
        const uint8_t *in = blocks + b * 36;
        int16_t *o = out + b * 64;
        int32_t idx = in[2] > 88 ? 88 : in[2];
        int32_t prev = (int16_t)(uint16_t)(in[0] | in[1] << 8);
        int32_t d[64];
        d[0] = 0;                                    /* nibble 0 is ignored */
        for (int j = 1; j < 64; j++) {
            int nib = (in[4 + (j >> 1)] >> (4 * (j & 1))) & 15;
            d[j] = diff[idx * 16 + nib];
            idx = next[idx * 16 + nib];
        }
        for (int g = 0; g < 64; g += 4) {            /* the four samples of one MMX group */
            int32_t o0 = sat16(d[g] + prev);
            int32_t o1 = sat16(d[g + 1] + o0);
            int32_t w2 = sat16(d[g + 2] + d[g + 1]);
            int32_t w3 = sat16(d[g + 3] + d[g + 2]);
            o[g] = (int16_t)o0;
            o[g + 1] = (int16_t)o1;
            o[g + 2] = (int16_t)sat16(w2 + o0);
            prev = sat16(w3 + o1);
            o[g + 3] = (int16_t)prev;
        }
    }
    return 0;
}

/* audio_parse.ima_decode_fsb: blocks [nblk, 36] uint8 -> out [nblk, 64] int16; the nibble of sample j is at position j - 1.
 * step [89], index [8] from the caller */
MUL_BEAM_API int fsb_decode(const uint8_t *blocks, int64_t nblk, const int32_t *step, const int32_t *index, int16_t *out) {
    if (nblk < 0) {
        return -1;
    }
    for (int64_t b = 0; b < nblk; b++) {
        const uint8_t *in = blocks + b * 36;
        int16_t *o = out + b * 64;
        int32_t idx = in[2] > 88 ? 88 : in[2];
        int32_t pred = (int16_t)(uint16_t)(in[0] | in[1] << 8);
        o[0] = (int16_t)pred;
        for (int i = 0; i < 63; i++) {
            int nib = (in[4 + (i >> 1)] >> (4 * (i & 1))) & 15;
            int32_t s = step[idx];
            int32_t d = (s >> 3) + ((s >> 2) & -(nib & 1)) + ((s >> 1) & -(nib >> 1 & 1)) + (s & -(nib >> 2 & 1));
            pred = sat16(nib & 8 ? pred - d : pred + d);
            idx += index[nib & 7];
            idx = idx < 0 ? 0 : idx > 88 ? 88 : idx;
            o[i + 1] = (int16_t)pred;
        }
    }
    return 0;
}

MUL_BEAM_API int mul_beam_version(void) {
    return MUL_BEAM_ABI;
}
