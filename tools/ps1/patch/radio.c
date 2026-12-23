#define CTX        ((unsigned char *)0x801DCB20)
#define U16(o)     (*(volatile unsigned short *)(CTX + (o)))
#define CLIP       ((volatile unsigned *)0x8006BDA8)
#define FED        (*(volatile unsigned *)0x8006C378)
#define BLOCK      (*(unsigned char *volatile *)0x8007C508)
#define SCENE_BUF  0x80010000u
#define SCENE_END  0x8001A000u
#define VSYNC      ((int (*)(int))0x80036358)
#define LOOP_FLAGS (*(volatile unsigned *)0x8007BCAC)
#define TEXT_ON    0xC000u
#define FRAME_US   16715
#define STEP_MS    56

struct rsub_line { unsigned ms; unsigned short text, pad; };
struct rsub { unsigned magic; unsigned short n, pad; unsigned length; struct rsub_line line[]; };

__attribute__((section(".rvars"))) void (*radio_next)(void) = 0;
__attribute__((section(".rvars"))) void *(*radio_layout)(void *, int, int, const unsigned char *, int, int) = 0;

__attribute__((section(".rvars"))) static struct rsub *cur = 0;
__attribute__((section(".rvars"))) static int t0 = 0, shown = -1, ours = 0;
__attribute__((section(".rvars"))) static unsigned fed = 0;
__attribute__((section(".rvars"))) static unsigned short saved[6] = {0};
__attribute__((section(".rvars"))) static unsigned saved_flags = 0;

#define MAGIC 0x42555352u

static struct rsub *find(unsigned length)
{
    unsigned a = (unsigned)BLOCK;
    if (a < SCENE_BUF || a >= SCENE_END)
        return 0;
    for (a = (a + 2048) & ~2047u; a < SCENE_END; a += 2048) {
        struct rsub *r = (struct rsub *)a;
        if (r->magic == MAGIC)
            return r->length == length ? r : 0;
    }
    return 0;
}

static void save(void)
{
    saved[0] = U16(0x5C);
    saved[1] = U16(0x5E);
    saved[2] = U16(0x60);
    saved[3] = U16(0x62);
    saved[4] = U16(0x70);
    saved[5] = U16(0x72);
    saved_flags = LOOP_FLAGS & TEXT_ON;
}

static void restore(void)
{
    LOOP_FLAGS = (LOOP_FLAGS & ~TEXT_ON) | saved_flags;
    U16(0x5C) = saved[0];
    U16(0x5E) = saved[1];
    U16(0x60) = saved[2];
    U16(0x62) = saved[3];
    U16(0x70) = saved[4];
    U16(0x72) = saved[5];
}

static void show(int k)
{
    const unsigned char *s = (const unsigned char *)cur + cur->line[k].text;
    if (shown >= 0 && U16(0x5C) == ours)
        restore();
    shown = k;
    if (!*s)
        return;
    radio_layout(CTX, U16(0x74), U16(0x76), s, CTX[0x6B], 0);
    ours = U16(0x5C);
    LOOP_FLAGS |= TEXT_ON;
}

void radio_frame(void)
{
    unsigned length = CLIP[1];
    struct rsub *r = length && FED < length ? find(length) : 0;
    int k, ms;

    if (r != cur) {
        if (cur && shown >= 0 && U16(0x5C) == ours)
            restore();
        cur = r;
        shown = -1;
        if (r) {
            save();
            fed = ~0u;
        }
    }
    if (cur) {
        if (FED != fed) {
            fed = FED;
            t0 = VSYNC(-1);
        }
        ms = (VSYNC(-1) - t0) * FRAME_US / 1000;
        if (ms > STEP_MS)
            ms = STEP_MS;
        ms += (int)(fed * 7 / 128);
        for (k = -1; k + 1 < cur->n && (int)cur->line[k + 1].ms <= ms; k++)
            ;
        if (k != shown && k >= 0 && shown != cur->n - 1)
            show(k);
    }
    radio_next();
}
