#define main ps2fill_main
#include "fill_core.c"
#undef main

#define RAW 2352
#define USER 2048
#define HDR 24

static uint8_t ecc_f[256], ecc_b[256];
static uint32_t edc_t[256];

static void ecc_init(void)
{
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t j = ((i << 1) ^ (i & 0x80 ? 0x11D : 0)) & 0xFF, e = i;
        ecc_f[i] = j;
        ecc_b[i ^ j] = i;
        for (int k = 0; k < 8; k++) e = (e >> 1) ^ (e & 1 ? 0xD8018001u : 0);
        edc_t[i] = e;
    }
}

static void ecc_block(const uint8_t *src, uint32_t major_count, uint32_t minor_count,
                      uint32_t major_mult, uint32_t minor_inc, uint8_t *dest)
{
    uint32_t size = major_count * minor_count;
    for (uint32_t major = 0; major < major_count; major++) {
        uint32_t index = (major >> 1) * major_mult + (major & 1);
        uint8_t a = 0, b = 0;
        for (uint32_t minor = 0; minor < minor_count; minor++) {
            uint8_t t = src[index];
            index += minor_inc;
            if (index >= size) index -= size;
            a ^= t; b ^= t; a = ecc_f[a];
        }
        a = ecc_b[ecc_f[a] ^ b];
        dest[major] = a;
        dest[major + major_count] = a ^ b;
    }
}

static void fix_sector(uint8_t *s)
{
    uint32_t e = 0;
    for (int i = 0x10; i < 0x818; i++) e = (e >> 8) ^ edc_t[(e ^ s[i]) & 0xFF];
    s[0x818] = e; s[0x819] = e >> 8; s[0x81A] = e >> 16; s[0x81B] = e >> 24;
    uint8_t addr[4];
    memcpy(addr, s + 12, 4);
    memset(s + 12, 0, 4);
    ecc_block(s + 0xC, 86, 24, 2, 86, s + 0x81C);
    ecc_block(s + 0xC, 52, 43, 86, 88, s + 0x8C8);
    memcpy(s + 12, addr, 4);
}

static int copy_bytes(FILE *in, FILE *out, uint64_t n)
{
    static uint8_t buf[1 << 20];
    while (n) {
        size_t k = n < sizeof buf ? (size_t)n : sizeof buf;
        if (fread(buf, 1, k, in) != k || fwrite(buf, 1, k, out) != k) return 0;
        n -= k;
    }
    return 1;
}

static int cut_splice(int argc, char **argv)
{
    int cut = !strcmp(argv[1], "cut");
    if (argc != (cut ? 6 : 5)) { fprintf(stderr, "usage: ps1fill cut BIN OFFSET LENGTH OUT | splice BIN OFFSET FILE\n"); return 1; }
    uint64_t off = strtoull(argv[3], NULL, 10);
    FILE *bin = fopen(argv[2], cut ? "rb" : "r+b");
    FILE *f = fopen(argv[cut ? 5 : 4], cut ? "wb" : "rb");
    if (!bin || !f) { printf("error: cannot open %s\n", !bin ? argv[2] : argv[cut ? 5 : 4]); return 1; }
    uint64_t n;
    if (cut) n = strtoull(argv[4], NULL, 10);
    else { fseek64(f, 0, SEEK_END); n = (uint64_t)ftell64(f); fseek64(f, 0, SEEK_SET); }
    fseek64(bin, (int64_t)off, SEEK_SET);
    int ok = cut ? copy_bytes(bin, f, n) : copy_bytes(f, bin, n);
    if (fclose(f) | fclose(bin) || !ok) { printf("error: cannot %s %s\n", argv[1], argv[2]); return 1; }
    return 0;
}

int main(int argc, char **argv)
{
    size_t fn, tn;
    if (argc >= 2 && (!strcmp(argv[1], "cut") || !strcmp(argv[1], "splice"))) return cut_splice(argc, argv);
    if (argc != 4) {
        fprintf(stderr, "usage: ps1fill BIN fill.bin TEXT.TTB\n");
        return 1;
    }
    ecc_init();
    uint8_t *fill = load(argv[2], &fn), *ttb = load(argv[3], &tn);
    if (!fill || fn < 48 || memcmp(fill, "THS1", 4)) { printf("error: cannot read %s\n", argv[2]); return 1; }
    if (!ttb) { printf("error: cannot read %s\n", argv[3]); return 1; }
    const uint8_t *want = fill + 4;
    uint64_t size = rd64(fill + 24);
    uint32_t ns = rd32(fill + 32), ne = rd32(fill + 36), nsp = rd32(fill + 40);
    const uint8_t *ps = fill + 44, *pe = ps + 12 * (size_t)ns, *pp = pe + 8 * (size_t)ne;
    if ((size_t)(pp - fill) + 20 * (size_t)nsp != fn) { printf("error: %s is damaged\n", argv[2]); return 1; }

    FILE *bin = fopen(argv[1], "r+b");
    if (!bin) { printf("error: cannot open %s\n", argv[1]); return 1; }
    fseek64(bin, 0, SEEK_END);
    if ((uint64_t)ftell64(bin) != size || size % RAW) {
        printf("error: the patched disc should be %llu bytes\n", (unsigned long long)size);
        return 1;
    }
    uint32_t nsec = (uint32_t)(size / RAW);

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
    uint8_t sec[RAW];
    int64_t cur = -1;
#define FLUSH() do { if (cur >= 0) { fix_sector(sec); fseek64(bin, cur * RAW, SEEK_SET); \
                     if (fwrite(sec, 1, RAW, bin) != RAW) { printf("error: cannot write %s\n", argv[1]); return 1; } } } while (0)
    for (uint32_t i = 0; i < nsp; i++) {
        const uint8_t *s = pp + 20 * (size_t)i;
        uint64_t off = rd64(s);
        uint32_t k = rd32(s + 8), a = rd32(s + 12), b = rd32(s + 16), n = b - a;
        if (b < a || off / USER + (n + USER - 1) / USER + 1 > nsec) { bad++; continue; }
        int ok = k < ns && cps[k] && b <= cpn[k];
        for (uint32_t c = 0; c < n; c++) {
            uint32_t w = 0x20;
            if (ok) {
                uint32_t cp = cps[k][a + c], lo = 0, hi = ne;
                w = 0x100;
                while (lo < hi) {
                    uint32_t mid = (lo + hi) / 2, m = rd32(pe + 8 * mid);
                    if (m == cp) { w = rd32(pe + 8 * mid + 4); break; }
                    if (m < cp) lo = mid + 1; else hi = mid;
                }
                if (w > 0xFF) { ok = 0; bad++; w = 0x20; }
            }
            uint64_t x = off + c;
            int64_t sn = (int64_t)(x / USER);
            if (sn != cur) {
                FLUSH();
                cur = sn;
                fseek64(bin, cur * RAW, SEEK_SET);
                if (fread(sec, 1, RAW, bin) != RAW) { printf("error: cannot read %s\n", argv[1]); return 1; }
            }
            sec[HDR + x % USER] = (uint8_t)w;
        }
        if (!(k < ns && cps[k] && b <= cpn[k])) bad++;
    }
    FLUSH();
    if (bad) printf("warning: %u runs could not be written from this text.ttb and stay blank\n", bad);
    fflush(bin);

    printf("checking the disc\n"); fflush(stdout);
    sha1_t sh;
    uint8_t got[20];
    sha1_init(&sh);
    fseek64(bin, 0, SEEK_SET);
    uint8_t *chunk = malloc(1 << 22);
    size_t r;
    while ((r = fread(chunk, 1, 1 << 22, bin)) > 0) sha1_add(&sh, chunk, r);
    sha1_end(&sh, got);
    fclose(bin);
    if (!memcmp(got, want, 20)) {
        printf("OK: the disc is identical to the release\n");
        return 0;
    }
    printf("warning: the disc differs from the release\n");
    return 2;
}
