#define _FILE_OFFSET_BITS 64
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#ifdef _WIN32
#include <windows.h>
#define fseek64 _fseeki64
#define ftell64 _ftelli64
#else
#define fseek64 fseeko
#define ftell64 ftello
#endif

static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint64_t rd64(const uint8_t *p) { return rd32(p) | (uint64_t)rd32(p + 4) << 32; }

static uint8_t *load(const char *path, size_t *n)
{
    FILE *f = fopen(path, "rb");
    uint8_t *b;
    if (!f) return NULL;
    fseek64(f, 0, SEEK_END);
    *n = (size_t)ftell64(f);
    fseek64(f, 0, SEEK_SET);
    b = malloc(*n ? *n : 1);
    if (b && fread(b, 1, *n, f) != *n) { free(b); b = NULL; }
    fclose(f);
    return b;
}

static uint32_t crc32(const uint8_t *p, size_t n)
{
    uint32_t c = 0xFFFFFFFFu;
    while (n--) {
        c ^= *p++;
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xEDB88320u & -(c & 1));
    }
    return ~c;
}

typedef struct { uint32_t h[5]; uint64_t len; uint8_t buf[64]; size_t used; } sha1_t;
#define ROL(x, n) (((x) << (n)) | ((x) >> (32 - (n))))
static void sha1_block(sha1_t *s, const uint8_t *p)
{
    uint32_t w[80], a = s->h[0], b = s->h[1], c = s->h[2], d = s->h[3], e = s->h[4];
    for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4*i] << 24 | p[4*i+1] << 16 | p[4*i+2] << 8 | p[4*i+3];
    for (int i = 16; i < 80; i++) w[i] = ROL(w[i-3] ^ w[i-8] ^ w[i-14] ^ w[i-16], 1);
    for (int i = 0; i < 80; i++) {
        uint32_t f, k;
        if (i < 20)      { f = (b & c) | (~b & d);          k = 0x5A827999; }
        else if (i < 40) { f = b ^ c ^ d;                   k = 0x6ED9EBA1; }
        else if (i < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDC; }
        else             { f = b ^ c ^ d;                   k = 0xCA62C1D6; }
        uint32_t t = ROL(a, 5) + f + e + k + w[i];
        e = d; d = c; c = ROL(b, 30); b = a; a = t;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e;
}
static void sha1_init(sha1_t *s)
{
    static const uint32_t h0[5] = {0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0};
    memcpy(s->h, h0, sizeof h0); s->len = 0; s->used = 0;
}
static void sha1_add(sha1_t *s, const uint8_t *p, size_t n)
{
    s->len += n;
    if (s->used) {
        size_t k = 64 - s->used < n ? 64 - s->used : n;
        memcpy(s->buf + s->used, p, k); s->used += k; p += k; n -= k;
        if (s->used < 64) return;
        sha1_block(s, s->buf); s->used = 0;
    }
    for (; n >= 64; p += 64, n -= 64) sha1_block(s, p);
    memcpy(s->buf, p, n); s->used = n;
}
static void sha1_end(sha1_t *s, uint8_t out[20])
{
    uint64_t bits = s->len * 8;
    uint8_t pad = 0x80, z = 0, l[8];
    sha1_add(s, &pad, 1);
    while (s->used != 56) sha1_add(s, &z, 1);
    for (int i = 0; i < 8; i++) l[i] = (uint8_t)(bits >> (56 - 8 * i));
    sha1_add(s, l, 8);
    for (int i = 0; i < 5; i++) {
        out[4*i] = s->h[i] >> 24; out[4*i+1] = s->h[i] >> 16; out[4*i+2] = s->h[i] >> 8; out[4*i+3] = s->h[i];
    }
}

typedef struct { uint32_t g, id; const uint8_t *s; size_t n; } entry_t;

static entry_t *ttb_english(const uint8_t *d, size_t size, size_t *count)
{
    if (size < 0xB0 || memcmp(d, "TTB0", 4)) return NULL;
    uint32_t groups = rd32(d + 8), strings = rd32(d + 0x10);
    uint32_t goff = rd32(d + 0x18), idoff = rd32(d + 0x1C), loff = rd32(d + 0x20), pool = rd32(d + 0x24);
    uint32_t slot1 = rd32(d + 0x30 + 4);
    if (!slot1) return NULL;
    const uint8_t *lang = d + loff + slot1 + 4;
    entry_t *e = malloc(sizeof *e * (strings ? strings : 1));
    size_t n = 0;
    for (uint32_t g = 0; g < groups; g++) {
        const uint8_t *gp = d + goff + g * 16;
        uint32_t gh = rd32(gp), cnt = rd32(gp + 8), base = idoff + rd32(gp + 12);
        for (uint32_t k = 0; k < cnt && n < strings; k++) {
            uint32_t id = rd32(d + base + k * 8), idx = rd32(d + base + k * 8 + 4);
            const uint8_t *L = lang + idx * 16;
            uint32_t off = rd32(L), sz = rd32(L + 4);
            if ((size_t)pool + off + sz > size) continue;
            const uint8_t *s = d + pool + off;
            while (sz && s[sz - 1] == 0) sz--;
            e[n].g = gh; e[n].id = id; e[n].s = s; e[n].n = sz; n++;
        }
    }
    *count = n;
    return e;
}

static uint32_t *utf8_cps(const uint8_t *s, size_t n, size_t *out)
{
    uint32_t *c = malloc(sizeof *c * (n + 1));
    size_t k = 0;
    for (size_t i = 0; i < n;) {
        uint32_t x = s[i];
        int extra = x < 0x80 ? 0 : x < 0xE0 ? 1 : x < 0xF0 ? 2 : 3;
        x &= extra == 0 ? 0x7F : extra == 1 ? 0x1F : extra == 2 ? 0x0F : 0x07;
        i++;
        for (int j = 0; j < extra && i < n; j++, i++) x = x << 6 | (s[i] & 0x3F);
        c[k++] = x;
    }
    *out = k;
    return c;
}

int main(int argc, char **argv)
{
    size_t fn, tn;
    if (argc != 4) {
        fprintf(stderr, "usage: ps2fill ISO fill.bin TEXT.TTB\n");
        return 1;
    }
    uint8_t *fill = load(argv[2], &fn), *ttb = load(argv[3], &tn);
    if (!fill || fn < 48 || memcmp(fill, "THF1", 4)) { printf("error: cannot read %s\n", argv[2]); return 1; }
    if (!ttb) { printf("error: cannot read %s\n", argv[3]); return 1; }
    const uint8_t *want = fill + 4;
    uint64_t size = rd64(fill + 24);
    uint32_t ns = rd32(fill + 32), ne = rd32(fill + 36), nsp = rd32(fill + 40);
    const uint8_t *ps = fill + 44, *pe = ps + 12 * (size_t)ns, *pp = pe + 8 * (size_t)ne;
    if ((size_t)(pp - fill) + 20 * (size_t)nsp != fn) { printf("error: %s is damaged\n", argv[2]); return 1; }

    FILE *iso = fopen(argv[1], "r+b");
    if (!iso) { printf("error: cannot open %s\n", argv[1]); return 1; }
    fseek64(iso, 0, SEEK_END);
    if ((uint64_t)ftell64(iso) != size) {
        printf("error: the patched disc should be %llu bytes\n", (unsigned long long)size);
        return 1;
    }

    printf("reading ToHeart (2025)'s text\n"); fflush(stdout);
    size_t nt;
    entry_t *ent = ttb_english(ttb, tn, &nt);
    if (!ent) { printf("error: %s is not a ToHeart (2025) text.ttb\n", argv[3]); return 1; }
    uint32_t **cps = calloc(ns ? ns : 1, sizeof *cps);
    size_t *cpn = calloc(ns ? ns : 1, sizeof *cpn);
    unsigned missing = 0, changed = 0;
    for (uint32_t i = 0; i < ns; i++) {
        uint32_t g = rd32(ps + 12 * i), id = rd32(ps + 12 * i + 4), crc = rd32(ps + 12 * i + 8);
        size_t j;
        for (j = 0; j < nt; j++) if (ent[j].g == g && ent[j].id == id) break;
        if (j == nt) { missing++; continue; }
        if (crc32(ent[j].s, ent[j].n) != crc) changed++;
        cps[i] = utf8_cps(ent[j].s, ent[j].n, &cpn[i]);
    }
    if (missing || changed) printf("warning: %u strings missing and %u changed in this text.ttb\n", missing, changed);

    printf("writing the English into the disc (%u runs)\n", nsp); fflush(stdout);
    unsigned bad = 0;
    uint8_t *buf = malloc(2 * 65536);
    for (uint32_t i = 0; i < nsp; i++) {
        const uint8_t *s = pp + 20 * (size_t)i;
        uint64_t off = rd64(s);
        uint32_t k = rd32(s + 8), a = rd32(s + 12), b = rd32(s + 16), n = b - a;
        int ok = k < ns && cps[k] && b <= cpn[k] && n <= 65536;
        for (uint32_t c = 0; ok && c < n; c++) {
            uint32_t cp = cps[k][a + c], lo = 0, hi = ne, w = 0x10000;
            while (lo < hi) {
                uint32_t mid = (lo + hi) / 2, m = rd32(pe + 8 * mid);
                if (m == cp) { w = rd32(pe + 8 * mid + 4); break; }
                if (m < cp) lo = mid + 1; else hi = mid;
            }
            if (w > 0xFFFF) ok = 0;
            else { buf[2 * c] = w & 0xFF; buf[2 * c + 1] = w >> 8; }
        }
        if (!ok) {
            bad++;
            for (uint32_t c = 0; c < n && c < 65536; c++) { buf[2 * c] = 0x40; buf[2 * c + 1] = 0xF0; }
        }
        fseek64(iso, (int64_t)off, SEEK_SET);
        fwrite(buf, 2, n, iso);
    }
    if (bad) printf("warning: %u runs could not be written from this text.ttb and stay blank\n", bad);
    fflush(iso);

    printf("checking the disc\n"); fflush(stdout);
    sha1_t sh;
    uint8_t got[20];
    sha1_init(&sh);
    fseek64(iso, 0, SEEK_SET);
    uint8_t *chunk = malloc(1 << 22);
    size_t r;
    while ((r = fread(chunk, 1, 1 << 22, iso)) > 0) sha1_add(&sh, chunk, r);
    sha1_end(&sh, got);
    fclose(iso);
    if (!memcmp(got, want, 20)) {
        printf("OK: the disc is identical to the release\n");
        return 0;
    }
    printf("warning: the disc differs from the release\n");
    return 2;
}
