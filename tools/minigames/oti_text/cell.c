#define HALF_ROW0 11
#define HALF_COL0 11
#define HALF_COLS 10

#ifndef GFX_PTR
#define GFX_PTR 0x80079d48
#endif
#ifndef TILE_FN
#define TILE_FN 0x800ac4e8
#endif
#define GFX      (*(unsigned char **)GFX_PTR)
#define PRIM_PTR (*(unsigned char **)(GFX + 0x174))

typedef void (*cell_fn)(int, int, int);
#define TILE ((cell_fn)TILE_FN)

static void half(int k, int x, int y)
{
    unsigned char *p;
    if (k == 0)
        return;
    p = PRIM_PTR;
    TILE((HALF_ROW0 + (k >> 1) / HALF_COLS) * 21 + HALF_COL0 + (k >> 1) % HALF_COLS, x, y);
    p[0xc] += (k & 1) * 6;
    *(short *)(p + 0x10) = 6;
}

void oti_cell(int code, int x, int y)
{
    if (code < 0x4000) {
        TILE(code, x, y);
        return;
    }
    code -= 0x4000;
    half(code >> 7, x, y);
    half(code & 0x7f, x + 6, y);
}
