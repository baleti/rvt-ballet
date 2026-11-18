/* build: gcc -O2 -march=x86-64-v3 -shared -fPIC -o _rvtframe.so rvtframe.c   (next to fastquery.py; missing .so = Python path) */
/* rvtframe: native helpers for rvt-ballet fastquery (own code, no private data).
   Channel-102 record framing: [u32 length of the previous record][u64 id][u32][u32 L][u16 tag ... L bytes]; a run starts without the prefix
   (the caller's 8-byte zero pad stands in for it); a run ends with a 4-byte prefix or a 24-byte id=-1 terminator. Mirrors fastquery_x.frame_records. */
#include <stdint.h>
#include <string.h>
#include <stddef.h>

typedef int (*ld_fn)(void *, const void *, size_t, void *, size_t, size_t *, size_t *);
typedef uint32_t (*crc_fn)(uint32_t, const void *, size_t);
#define PAGE_STORED 65249
#define PAGE_PAYLOAD 64896

static inline uint32_t u32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static inline uint16_t u16(const uint8_t *p) { uint16_t v; memcpy(&v, p, 2); return v; }
static inline uint64_t u64(const uint8_t *p) { uint64_t v; memcpy(&v, p, 8); return v; }
/* element id of width W (8: 2024+, 4: 2018-2023); all-ones is the run terminator id (-1) */
static inline uint64_t idw(const uint8_t *p, int W) { return W == 8 ? u64(p) : (uint64_t)u32(p); }
#define IDNONE(W) ((W) == 8 ? UINT64_MAX : (uint64_t)0xffffffffu)

/* pread mode (set_fd(fd >= 0), per process): stored bytes come from pread on fd instead of a whole-file mmap, so the file's pages stay in the
   page cache and are never mapped into the process (RSS); contiguous sectors of the chain are read with one pread. set_fd(-1): mmap mode (base). */
#include <unistd.h>
static int g_fd = -1;
int64_t set_fd(int64_t fd) { g_fd = (int)fd; return 0; }
int64_t rvtframe_abi(void) { return 7; }      /* fastquery.py refuses a build with another number */

/* payload bytes [a, a+n) of a CFB stream (sector chain) mapped at base (or read from g_fd) -> dst; 0 ok, -1 out of range */
static int payload(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss, int64_t a, int64_t n, uint8_t *dst) {
    while (n > 0) {
        int64_t pg = a / PAGE_PAYLOAD, po = a % PAGE_PAYLOAD;
        int64_t st = pg * PAGE_STORED + po, k = st / ss, so = st % ss;
        int64_t take = PAGE_PAYLOAD - po; if (take > ss - so) take = ss - so; if (take > n) take = n;
        if (k >= nchain || chain[k] < 0) return -1;
        int64_t fo = ((int64_t)chain[k] + 1) * ss + so;
        if (g_fd >= 0) {      /* extend over following sectors that are contiguous in the file and inside the same page payload */
            int64_t lim = PAGE_PAYLOAD - po; if (lim > n) lim = n;
            while (take < lim && k + 1 < nchain && chain[k + 1] == chain[k] + 1) {
                k++; int64_t more = ss; if (take + more > lim) more = lim - take; take += more;
            }
        }
        if (fo + take > fsize) return -1;
        if (g_fd >= 0) {
            int64_t got = 0;
            while (got < take) { ssize_t r = pread(g_fd, dst + got, take - got, fo + got); if (r <= 0) return -1; got += r; }
        } else memcpy(dst, base + fo, take);
        dst += take; a += take; n -= take;
    }
    return 0;
}

/* inflate_run: segs = nseg x (payload offset, stored len); run starts get an 8-byte zero pad counted in that segment's size.
   tmp: scratch for stored bytes (>= max stored len). -> total bytes, or <0 on any failure (caller uses the Python path) */
int64_t inflate_task(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss,
                     const int64_t *segs, int64_t nseg, uint8_t *out, int64_t cap, int64_t *sizes, uint8_t *tmp, int64_t tmpcap,
                     void *dec, ld_fn fn, crc_fn crc, uint8_t *bad) {
    int64_t o = 0;
    for (int64_t i = 0; i < nseg; i++) {
        int64_t off = segs[2 * i], ln = segs[2 * i + 1], pad = 0;
        if (i == 0 || off != segs[2 * (i - 1)] + segs[2 * (i - 1) + 1] + 24) pad = 8;
        if (ln < 34 || ln > tmpcap) return -2;
        if (payload(base, fsize, chain, nchain, ss, off, ln, tmp)) return -3;
        uint32_t sz = u32(tmp + ln - 12);
        if (o + pad + sz > cap) return -4;
        memset(out + o, 0, pad); o += pad;
        size_t ai = 0, ao = 0;
        int r = fn(dec, tmp + 10, ln - 10, out + o, sz, &ai, &ao);
        if (r != 0 || ao != sz) return -5;
        /* gzip CRC32 (stored at len-16) of the inflated segment: a mismatch flags the segment (bad[i]=1), the caller reports it like the Python path */
        if (crc && bad && crc(0, out + o, sz) != u32(tmp + ln - 16)) bad[i] = 1;
        o += sz; sizes[i] = pad + sz;
    }
    return o;
}

static int chain_ok(const uint8_t *c, int64_t p, int64_t n, int nt, uint64_t top, int hops, int W) {
    int ro = 4 + W + 4;      /* offset of L from the record start (prefix word first): 16 for W=8, 12 for W=4; the tag follows L */
    int good = 0;
    for (int h = 0; h < hops; h++) {
        if (p + ro + 6 > n) return good >= 2;
        uint64_t e = idw(c + p + 4, W); uint32_t L = u32(c + p + ro); uint16_t t = u16(c + p + ro + 4);
        if (!(t >= 12 && t < nt) || e >= top) return 0;
        int64_t E = p + ro + 4 + (int64_t)L;
        if (E + 4 > n) return good >= 2;
        if (u32(c + E) != L) return 0;
        good++; p = E;
    }
    return 1;
}

/* first strongly verified record prefix in [lo, hi); *weak = 1 if an uncheckable candidate (record past the chunk end) was seen. -1 if none */
static int64_t resync(const uint8_t *c, int64_t lo, int64_t hi, int64_t n, int nt, uint64_t top, int *weak, int W) {
    int ro = 4 + W + 4;
    int64_t m = hi < n - 24 ? hi : n - 24;
    for (int64_t p = lo; p < m; p++) {
        uint16_t t = u16(c + p + ro + 4);
        if (!(t >= 12 && t < nt)) continue;
        uint32_t L = u32(c + p + ro); int64_t E = p + ro + 4 + (int64_t)L;
        if (E + 4 > n) { if (idw(c + p + 4, W) < top) *weak = 1; continue; }     /* a real straddling record has a plausible id; random bytes rarely do (2025/2026: nt larger, so far more false uncheckable candidates) */
        if (u32(c + E) != L) continue;
        if (chain_ok(c, p, n, nt, top, 6, W)) return p;
    }
    return -1;
}

/* records (id pos, end, id, tag) whose id lies in the main part -> recs (4 x int64 each). bounds: nseg+1 cumulative sizes.
   -> count, or <0: -1 weak resync, -2 run end, -3 tag/id, -4 chain, -5 past run end, -6 capacity */
int64_t frame102(const uint8_t *c, int64_t n, const int64_t *bounds, int64_t nseg, int64_t nmain, const int64_t *segs,
                 int nt, uint64_t top, int W, int64_t *recs, int64_t cap) {
    int ro = 4 + W + 4, tsz = 4 + W + 12;      /* L offset; terminator size (24 bytes for W=8) */
    int64_t main_end = bounds[nmain], cnt = 0;
    int64_t rs[1 << 12]; int64_t nrs = 0;
    for (int64_t i = 0; i < nseg; i++)
        if (i == 0 || segs[2 * i] != segs[2 * (i - 1)] + segs[2 * (i - 1) + 1] + 24) { if (nrs >= (1 << 12)) return -6; rs[nrs++] = i; }
    for (int64_t k = 0; k < nrs; k++) {
        int64_t i = rs[k];
        if (bounds[i] + 8 >= main_end) break;
        int64_t run_end = k + 1 < nrs ? bounds[rs[k + 1]] : n, p = -1;
        if (i == 0) {
            int64_t j = 0;
            while (p < 0 && j < nmain && (j == 0 || !(k + 1 < nrs && rs[k + 1] == j))) {
                int weak = 0; int64_t lo = bounds[j] > 4 ? bounds[j] : 4;
                p = resync(c, lo, bounds[j + 1], n, nt, top, &weak, W);
                if (p < 0 && weak) return -1;
                j++;
            }
            if (p < 0) continue;
        } else p = bounds[i] + 4;
        while (p + 4 < main_end) {
            if (p + ro + 6 > run_end) {
                if (run_end < n && p + 4 == run_end) break;
                if (run_end == n) break;
                return -2;
            }
            uint64_t e = idw(c + p + 4, W); uint32_t L = u32(c + p + ro); uint16_t t = u16(c + p + ro + 4);
            if (e == IDNONE(W) && p + tsz == run_end && L == 0) break;
            if (!(t >= 12 && t < nt) || (e >= top && e != IDNONE(W))) return -3;
            int64_t E = p + ro + 4 + (int64_t)L;
            if (cnt >= cap) return -6;
            recs[4 * cnt] = p + 4; recs[4 * cnt + 1] = E < n ? E : n; recs[4 * cnt + 2] = (int64_t)e; recs[4 * cnt + 3] = t; cnt++;
            if (E + 4 <= run_end) { if (u32(c + E) != L) return -4; }
            else if (run_end < n) return -5;
            p = E;
        }
    }
    return cnt;
}

/* concatenation of 8 zero bytes + record bytes for records whose tag is set in tagmask (65536 bytes) and, when nonly > 0, whose id is in the
   sorted array only. -> bytes written, -1 capacity */
int64_t gather(const uint8_t *c, const int64_t *recs, int64_t nrec, const uint8_t *tagmask, const uint64_t *only, int64_t nonly, uint8_t *out, int64_t cap) {
    int64_t o = 0;
    for (int64_t r = 0; r < nrec; r++) {
        int64_t a = recs[4 * r], b = recs[4 * r + 1]; uint64_t e = (uint64_t)recs[4 * r + 2]; int t = (int)recs[4 * r + 3];
        if (!tagmask[t]) continue;
        if (nonly > 0) {
            int64_t lo = 0, hi = nonly;
            while (lo < hi) { int64_t md = (lo + hi) >> 1; if (only[md] < e) lo = md + 1; else hi = md; }
            if (lo >= nonly || only[lo] != e) continue;
        }
        if (o + 8 + (b - a) > cap) return -1;
        memset(out + o, 0, 8); o += 8; memcpy(out + o, c + a, b - a); o += b - a;
    }
    return o;
}

/* ElementHeader candidates (== fastquery._eh_candidate_ids): a position q with u16 tag == eh, id at q-(8+W) or q-(4+W) present in the sorted id
   table -> (id, segment index) pairs into out (2 x int64), segment by cumulative bounds. -> count or -1 capacity */
int64_t eh_candidates(const uint8_t *c, int64_t n, int eh, int W, const uint64_t *ids, int64_t nids, const int64_t *bounds, int64_t nseg, int64_t *out, int64_t cap) {
    int64_t cnt = 0, seg = 0;
    if (n < 32) return 0;
    for (int64_t q = 0; q + 2 <= n; q++) {
        if (u16(c + q) != (uint16_t)eh) continue;
        for (int bk = 0; bk < 2; bk++) {
            int64_t p = q - (bk == 0 ? 8 + W : 4 + W);
            if (p < 0 || p + W > n) continue;
            uint64_t v = W == 8 ? u64(c + p) : (uint64_t)u32(c + p);
            int64_t lo = 0, hi = nids;
            while (lo < hi) { int64_t md = (lo + hi) >> 1; if (ids[md] < v) lo = md + 1; else hi = md; }
            if (lo >= nids || ids[lo] != v) continue;
            { int64_t a = 0, b = nseg; while (a < b) { int64_t md = (a + b) >> 1; if (bounds[md + 1] <= p) a = md + 1; else b = md; } seg = a; }
            if (cnt >= cap) return -1;
            out[2 * cnt] = (int64_t)v; out[2 * cnt + 1] = seg; cnt++;
        }
    }
    return cnt;
}

/* segment-header walk (== fastquery Stream.segments inner loop): from payload offset hdr while headers verify; out: 5 x int64 per segment
   (payload offset of the gzip member, stored len, decoded len, channel, w1). Stops at the first header that does not verify (caller resyncs) or at cap.
   *next = header position where it stopped. -> count */
int64_t walk_segments(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss, int64_t hdr, int64_t T,
                      int64_t *out, int64_t cap, int64_t *next) {
    int64_t cnt = 0; uint8_t b[28];
    while (hdr + 24 <= T && cnt < cap) {
        if (hdr + 28 > T) break;
        if (payload(base, fsize, chain, nchain, ss, hdr, 28, b)) break;
        uint32_t w[6]; memcpy(w, b, 24);
        if (!(b[24] == 0x1f && b[25] == 0x8b && b[26] == 8 && b[27] == 0) || !(18 <= w[2]) || !(hdr + 24 + (int64_t)w[2] <= T) || !(w[0] < 16) || !(w[3] > 0)) break;
        out[5 * cnt] = hdr + 24; out[5 * cnt + 1] = w[2]; out[5 * cnt + 2] = w[3]; out[5 * cnt + 3] = w[4]; out[5 * cnt + 4] = w[1]; cnt++;     /* c5: 5th column = w1 (records starting in the segment, + 1 for a run terminator) */
        hdr += 24 + (int64_t)w[2];
    }
    *next = hdr; return cnt;
}

/* == fastquery Stream._resync: next verified segment header at or after a (window doubling from 16 KB to 4 MB), -1 if none. buf: scratch >= 4 MB + 28 */
int64_t resync_segments(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss, int64_t a, int64_t T, uint8_t *buf) {
    int64_t step = 1 << 14;
    while (a < T) {
        int64_t e = a + step + 28; if (e > T) e = T;
        int64_t n = e - a;
        if (payload(base, fsize, chain, nchain, ss, a, n, buf)) return -2;
        for (int64_t i = 0; i + 4 <= n && i <= step; i++) {
            if (!(buf[i] == 0x1f && buf[i + 1] == 0x8b && buf[i + 2] == 8 && buf[i + 3] == 0)) continue;
            int64_t h = a + i - 24;
            if (h < 0) continue;
            uint8_t hb[24];
            if (payload(base, fsize, chain, nchain, ss, h, 24, hb)) return -2;
            uint32_t w[6]; memcpy(w, hb, 24);
            if (w[0] < 16 && 18 <= w[2] && h + 24 + (int64_t)w[2] <= T && w[3] > 0) return h;
        }
        a += step; step = step << 1; if (step > (1 << 22)) step = 1 << 22;
    }
    return -1;
}

/* whole walk: walk_segments, and at every header that does not verify resync_segments from there (== the Python loop). -> count, -1 capacity,
   -2 read error (caller uses the Python walk) */
int64_t walk_all(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss, int64_t hdr, int64_t T,
                 int64_t *out, int64_t cap, uint8_t *buf) {
    int64_t cnt = 0;
    while (hdr >= 0 && hdr + 24 <= T) {
        int64_t nx = hdr;
        int64_t k = walk_segments(base, fsize, chain, nchain, ss, hdr, T, out + 5 * cnt, cap - cnt, &nx);
        cnt += k;
        if (cnt >= cap) return -1;
        hdr = nx;
        if (hdr + 24 > T) break;
        hdr = resync_segments(base, fsize, chain, nchain, ss, hdr, T, buf);
        if (hdr == -2) return -2;
    }
    return cnt;
}

/* walk (with resync) from hdr until a header position >= stop is reached (that position is stored too, as the last row) -> count; -1 cap, -2 read */
int64_t walk_until(const uint8_t *base, int64_t fsize, const int32_t *chain, int64_t nchain, int64_t ss, int64_t hdr, int64_t stop, int64_t T,
                   int64_t *out, int64_t cap, uint8_t *buf) {
    int64_t cnt = 0;
    while (hdr >= 0 && hdr + 24 <= T) {
        if (hdr >= stop) { if (cnt >= cap) return -1; out[5 * cnt] = hdr + 24; out[5 * cnt + 1] = -1; cnt++; return cnt; }
        int64_t nx = hdr;
        int64_t k = walk_segments(base, fsize, chain, nchain, ss, hdr, stop + 1 < T ? T : T, out + 5 * cnt, 1, &nx);
        if (k == 1) { cnt++; if (cnt >= cap) return -1; hdr = nx; continue; }
        if (hdr + 24 > T) break;
        hdr = resync_segments(base, fsize, chain, nchain, ss, hdr, T, buf);
        if (hdr == -2) return -2;
    }
    return cnt;
}

/* c8x-rvtcold5: channel-101 ElementHeader framing with the record class.
   Record: [u32 length of the previous record][id W][u32 L][u16 EH tag][u32 N][N x 22 bytes][...]; L counts from the EH tag; the class tag of the
   element (== the tag of its channel-102 record, m_classDef.m_ref) is the u16 at 62 + 22 * N from the EH tag (W = 8; verified on 7.8M headers of 3 saves).
   For every record whose id lies in the main part -> recs (3 x int64: segment index, id, class tag); cnt[j] (j < nmain) = records whose id lies in
   segment j plus 1 if segment j holds the run terminator, so the caller can compare with the segment header's w1. Same resync and checks as frame102.
   -> count, or <0: -1 weak resync, -2 run end, -3 tag/id, -4 chain, -5 past run end, -6 capacity, -7 class offset past the record */
/* c7: stride 4 adds the header body offset B (EH tag position) as a 4th column; frame101 keeps the 3-column ABI */
static int64_t frame101s(const uint8_t *c, int64_t n, const int64_t *bounds, int64_t nseg, int64_t nmain, const int64_t *segs,
                 int eh, int nt, uint64_t top, int W, int64_t *recs, int64_t cap, int64_t *cnt_out, int stride) {
    int ro = 4 + W, tsz = 4 + W + 8;            /* L offset (12 for W=8); terminator size (20 bytes for W=8: [prefix][id -1][L 0][4]) */
    int64_t main_end = bounds[nmain], cnt = 0, sj = 0;
    int64_t rs[1 << 12]; int64_t nrs = 0;
    for (int64_t j = 0; j < nmain; j++) cnt_out[j] = 0;
    for (int64_t i = 0; i < nseg; i++)
        if (i == 0 || segs[2 * i] != segs[2 * (i - 1)] + segs[2 * (i - 1) + 1] + 24) { if (nrs >= (1 << 12)) return -6; rs[nrs++] = i; }
    for (int64_t k = 0; k < nrs; k++) {
        int64_t i = rs[k];
        if (bounds[i] + 8 >= main_end) break;
        int64_t run_end = k + 1 < nrs ? bounds[rs[k + 1]] : n, p = -1;
        if (i == 0) {
            int64_t j = 0;
            while (p < 0 && j < nmain && (j == 0 || !(k + 1 < nrs && rs[k + 1] == j))) {
                int64_t lo = bounds[j] > 4 ? bounds[j] : 4, m = bounds[j + 1] < n - 24 ? bounds[j + 1] : n - 24;
                for (int64_t q = lo; q < m && p < 0; q++) {          /* first position whose chain verifies 6 hops (or to the chunk end, >= 2) */
                    if (u16(c + q + ro + 4) != eh) continue;
                    int good = 0; int64_t r = q; int ok = 1;
                    for (int h = 0; h < 6; h++) {
                        if (r + ro + 6 > n) break;
                        uint64_t e = idw(c + r + 4, W); uint32_t L = u32(c + r + ro);
                        if (e == IDNONE(W) && L == 0 && good >= 1) { good = 2; break; }    /* run terminator after a verified hop: the chain ends here */
                        if (u16(c + r + ro + 4) != eh || e >= top) { ok = 0; break; }
                        int64_t E = r + ro + 4 + (int64_t)L;
                        if (E + 4 > n) break;
                        if (u32(c + E) != L) { ok = 0; break; }
                        good++; r = E;
                    }
                    if (ok && good >= 2) p = q;
                }
                j++;
            }
            if (p < 0) return -1;              /* every 101 segment starts records (w1 > 0): not finding one is a failure, never skipped */
        } else p = bounds[i] + 4;
        while (p + 4 < main_end) {
            if (p + ro + 6 > run_end) {
                if (run_end < n && p + 4 == run_end) break;
                if (run_end == n) break;
                return -2;
            }
            uint64_t e = idw(c + p + 4, W); uint32_t L = u32(c + p + ro); uint16_t t = u16(c + p + ro + 4);
            while (sj + 1 < nseg && bounds[sj + 1] <= p + 4) sj++;
            if (e == IDNONE(W) && p + tsz == run_end && L == 0) { if (sj < nmain) cnt_out[sj]++; break; }
            if (t != eh || e >= top) return -3;
            int64_t B = p + ro + 4, E = B + (int64_t)L;
            if (E > n) return -2;             /* a header always ends inside the task (overlap) */
            uint32_t N = u32(c + B + 2); int64_t ko = 62 + 22 * (int64_t)N;
            if (N > 100000 || ko + 2 > (int64_t)L) return -7;
            uint16_t cl = u16(c + B + ko);
            if (!(cl >= 12 && cl < nt)) return -3;
            if (cnt >= cap) return -6;
            recs[stride * cnt] = sj; recs[stride * cnt + 1] = (int64_t)e; recs[stride * cnt + 2] = cl; if (stride > 3) recs[stride * cnt + 3] = B; cnt++;
            if (sj < nmain) cnt_out[sj]++;
            if (E + 4 <= run_end) { if (u32(c + E) != L) return -4; }
            else if (run_end < n) return -5;
            p = E;
        }
    }
    return cnt;
}
int64_t frame101(const uint8_t *c, int64_t n, const int64_t *bounds, int64_t nseg, int64_t nmain, const int64_t *segs,
                 int eh, int nt, uint64_t top, int W, int64_t *recs, int64_t cap, int64_t *cnt_out) {
    return frame101s(c, n, bounds, nseg, nmain, segs, eh, nt, top, W, recs, cap, cnt_out, 3);
}
int64_t frame101b(const uint8_t *c, int64_t n, const int64_t *bounds, int64_t nseg, int64_t nmain, const int64_t *segs,
                 int eh, int nt, uint64_t top, int W, int64_t *recs, int64_t cap, int64_t *cnt_out) {
    return frame101s(c, n, bounds, nseg, nmain, segs, eh, nt, top, W, recs, cap, cnt_out, 4);
}
