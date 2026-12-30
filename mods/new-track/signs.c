/* Signs in mirrored and backward races. Part of scenery.c.
 *
 * A mirrored race shows the whole track back to front. TRnn.MIR holds the points of every sign twice, for a normal and for a
 * mirrored race, where the lettering is back to front so that it reads right. The arrows on walls and barriers follow, also
 * twice, for driving forward and backward. All are among the last points of the .CTY file. The cable cars are mirrored as
 * a whole, so they look the same in both.
 *
 * File: two parts, each with the number of the first point, how many there are, the points as they are and the turned ones.
 * The second part is only there on tracks with arrows.
 */
#define MIRRORED (*(const int *)0x1113F0C != 0)
#define SIGNS_WANTED (MIRRORED | (*(const int *)0x1113F08 != 0) << 1)

static int turned;                      /* what the graphics card has now: 1 mirrored, 2 backward */

static void signs_turn(int track, const char *folder)
{
    char name[300];
    unsigned size, i;
    uint32_t h[2];
    Point *p;
    FILE *f;

    turned = SIGNS_WANTED;
    sprintf(name, "%sTr%02d.mir", folder, track);
    if ((f = fopen(name, "rb"))) {
        for (i = 0; i < 2 && fread(h, sizeof h, 1, f) == 1; ++i) {
            if (h[0] > head.points || h[1] > head.points - h[0] || !(p = malloc(2 * (size = h[1] * sizeof *p))))
                break;
            if (fread(p, 1, 2 * size, f) == 2 * size) {
                pglBindBuffer(GL_ARRAY_BUFFER, points);
                pglBufferSubData(GL_ARRAY_BUFFER, h[0] * sizeof *p, size, p + (turned >> i & 1) * h[1]);
            }
            free(p);
        }
        fclose(f);
    }
    if (tram_points && (f = tram_file(track, folder))) {
        TramCorner *c = malloc(size = tram_head.corners * sizeof *c);
        if (c && fread(&tram_head, sizeof tram_head, 1, f) == 1 && fread(c, 1, size, f) == size) {
            for (i = 0; MIRRORED && i < tram_head.corners; ++i) {
                c[i].place[0] = -c[i].place[0];
                c[i].normal[0] = -c[i].normal[0];
            }
            pglBindBuffer(GL_ARRAY_BUFFER, tram_points);
            pglBufferSubData(GL_ARRAY_BUFFER, 0, size, c);
        }
        free(c);
        fclose(f);
    }
}
