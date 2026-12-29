/* Cars in the shade, for the tracks that have a TRnn.SHD file. Part of scenery.c.
 *
 * The game draws a car as bright as the four corners of the road panel under it. On a track with its own scenery those
 * panels are not the visible road, so the brightness comes from this file: a grid along the road, traced at car height.
 *
 * File: see ShadeHead; then a byte per place, point by point and from left to right: 50 to 218, as the game counts it.
 */
enum { SHADE_MAGIC = 0x45444853 };
#define SHADE_LEVELS (*(unsigned short *)0x1164E0C)     /* for flat faces: four corners of 3 bits, then 4 other bits */
#define SHADE_BRIGHTNESS (*(int *)0x1164DEC)            /* for shaded ones */

static struct { uint32_t magic, points, steps, across; } shade_head;
static uint8_t *shade;
static int shade_track = -1;

static void shade_load(int track, const char *folder)
{
    char name[300];
    FILE *f;
    uint32_t bytes;
    shade_track = track;
    free(shade);
    shade = NULL;
    if (strlen(folder) > 280)
        return;
    sprintf(name, "%sTr%02d.shd", folder, track);
    if (!(f = fopen(name, "rb")))
        return;
    if (fread(&shade_head, sizeof shade_head, 1, f) == 1 && shade_head.magic == SHADE_MAGIC && shade_head.points < 10000
        && shade_head.steps - 1 < 16 && shade_head.across - 5 < 100) {
        bytes = shade_head.points * shade_head.steps * shade_head.across;
        shade = malloc(bytes);
        if (shade && fread(shade, 1, bytes, f) != bytes) {
            free(shade);
            shade = NULL;
        }
    }
    fclose(f);
}

/* A car is about to be drawn and the game has set its brightness */
__attribute__((force_align_arg_pointer)) void car_light(const char *car, int track, const char *folder)
{
    const int at = *(const int *)(car + 0x14), count = NODE_COUNT;
    const Node *p, *q;
    float x, z, dx, dz, along, side, sum = 0;
    int i, k, row, column, rows, level;
    if (track != shade_track)
        shade_load(track, folder);
    if (!shade || (uint32_t)count != shade_head.points || at < 0 || at >= count || !ROAD)
        return;
    p = &ROAD[at];
    q = &ROAD[(at + 1) % count];
    x = (*(const int *)(car + 0x9C) - p->at[0]) / 65536.0f;
    z = (*(const int *)(car + 0xA4) - p->at[2]) / 65536.0f;
    dx = (q->at[0] - p->at[0]) / 65536.0f;
    dz = (q->at[2] - p->at[2]) / 65536.0f;
    along = (x * dx + z * dz) / (dx * dx + dz * dz + 0.01f);
    along = along < -2 ? -2 : along > 2 ? 2 : along;
    side = (x * p->right[0] + z * p->right[2]) / 127.0f + shade_head.across / 2;
    side = side < 1 ? 1 : side > shade_head.across - 3 ? shade_head.across - 3 : side;
    rows = count * shade_head.steps;
    along = along * shade_head.steps + at * shade_head.steps + rows - 2;       /* two steps before to two after it */
    row = (int)along;
    column = (int)side;
    along -= row;
    side -= column;
    for (i = 0; i < 6; ++i) {
        const uint8_t *line = shade + (row + i) % rows * shade_head.across + column - 1;
        const float share = i == 0 ? 1 - along : i == 5 ? along : 1;
        for (k = 0; k < 4; ++k)
            sum += line[k] * share * (k == 0 ? 1 - side : k == 3 ? side : 1);
    }
    sum /= 15;
    level = (int)((sum - 50) / 24 + 0.5f);
    level = level < 0 ? 0 : level > 7 ? 7 : level;
    SHADE_LEVELS = (SHADE_LEVELS & 15) | level * 0x2490;
    SHADE_BRIGHTNESS = (int)sum;
}
