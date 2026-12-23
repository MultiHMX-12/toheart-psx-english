typedef void *(*memset_fn)(void *, int, int);
#define MEMSET ((memset_fn)0x8002BC68)

static const unsigned char names[4][4] = {
    {0x93, 0xA1, 0x93, 0x63},
    {0x8D, 0x5F, 0x94, 0x56},
    {0x83, 0x71, 0x83, 0x8D},
    {0xD1, 0xEC, 0xE5, 0xAC},
};

void *new_game_names(unsigned char *block, int c, int n)
{
    void *r = MEMSET(block, c, n);
    for (int k = 0; k < 4; k++)
        for (int i = 0; i < 4; i++)
            block[14 * k + i] = names[k][i];
    return r;
}
