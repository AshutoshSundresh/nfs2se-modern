/* Reflections on the added cars (mods/roster).
 *
 * The game gives every point one surface direction, averaged over the faces of its own part of the car, so
 * reflections break wherever two parts meet. This averages over the whole body instead. Faces that meet at a
 * sharper angle than `crease` stay apart. A point's own faces pick its side of a crease, so the model needs separate points there.
 */
#include <math.h>
#include <stdlib.h>

#define BODY 12                 /* parts 0-11; the rest are wheels */
#define POINTS 128              /* per part, the game's limit is 125 */
#define FACES 75              /* the game's own routine stops at 65 */
#define CARS 16
#define NEAR 256                /* one model unit */
#define PASSES 1                /* of blending with the points around, for an uneven mesh */

typedef struct {
    int points, faces, at[3];
    short (*point)[3];
    unsigned char (*face)[12];  /* flags, 3 unused, 4 points, texture name */
    int (*direction)[3];        /* 16.16 */
} Part;

typedef struct { float n[3], weight[4]; int corner[4][3], corners; } Face;

static int directions[CARS][BODY][POINTS][3];
static Face faces[BODY * FACES];

static float unit(float *v)
{
    float l = sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    int i;
    for (i = 0; i < 3 && l > 0; ++i)
        v[i] /= l;
    return l;
}

static void cross(float *out, const float *a, const float *b)
{
    int i;
    for (i = 0; i < 3; ++i)
        out[i] += a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3];
}

static void add_face(Face *f, const Part *p, const unsigned char *data)
{
    float edge[4][3], c[3];
    int i, k, n = f->corners = data[0] & 2 ? 4 : 3;

    for (k = 0; k < n; ++k)
        for (i = 0; i < 3; ++i)
            f->corner[k][i] = p->at[i] + p->point[data[4 + k]][i] * 256;
    for (k = 0; k < n; ++k) {
        for (i = 0; i < 3; ++i)
            edge[k][i] = f->corner[(k + 1) % n][i] - f->corner[k][i];
        unit(edge[k]);
    }
    f->n[0] = f->n[1] = f->n[2] = 0;
    for (k = 0; k < n; ++k) {   /* weight = sine-based corner angle */
        float dot = 0;
        const float *in = edge[(k + n - 1) % n];
        c[0] = c[1] = c[2] = 0;
        cross(c, in, edge[k]);
        for (i = 0; i < 3; ++i) {
            f->n[i] += c[i];
            dot -= in[i] * edge[k][i];
        }
        f->weight[k] = atan2f(unit(c), dot);
    }
    unit(f->n);
    if (data[0] & 4)            /* mirrored */
        for (i = 0; i < 3; ++i)
            f->n[i] = -f->n[i];
}

/* crease: cosine of the angle, in 1/256 */
void __attribute__((regparm(2))) smooth_reflections(Part **car, int crease)
{
    static float points[2][BODY * POINTS][3];
    static int owner[BODY * FACES][2];      /* part and number in it of each face */
    static int next;
    int (*out)[POINTS][3] = directions[next];
    int count = 0, pass, p, v, f, k, c, i;

    next = (next + 1) % CARS;
    for (p = 0; p < BODY; ++p) {
        const Part *part = car[p + 1];
        for (f = 0; f < part->faces && f < FACES && part->points <= POINTS; ++f) {
            owner[count][0] = p;
            owner[count][1] = f;
            add_face(&faces[count++], part, part->face[f]);
        }
    }

    for (pass = 0; pass <= PASSES; ++pass) {
        float (*from)[3] = points[pass & 1], (*to)[3] = points[~pass & 1];
        for (p = 0; p < BODY; ++p) {
            Part *part = car[p + 1];
            if (!part->faces || part->points > POINTS)
                continue;
            for (v = 0; v < part->points; ++v) {
                float own[3] = {0}, sum[3] = {0};
                float *result = to[p * POINTS + v];
                int at[3];
                for (i = 0; i < 3; ++i)
                    at[i] = part->at[i] + part->point[v][i] * 256;
                for (f = 0; f < count; ++f)
                    for (k = 0; k < faces[f].corners && owner[f][0] == p; ++k)
                        if (part->face[owner[f][1]][4 + k] == v)
                            for (i = 0; i < 3; ++i)
                                own[i] += faces[f].n[i] * faces[f].weight[k];
                unit(own);
                for (f = 0; f < count; ++f) {
                    const Face *face = &faces[f];
                    if (face->n[0] * own[0] + face->n[1] * own[1] + face->n[2] * own[2] < crease / 256.0f)
                        continue;
                    for (k = 0; k < face->corners; ++k) {
                        for (i = 0; i < 3 && abs(face->corner[k][i] - at[i]) <= NEAR; ++i);
                        if (i < 3)
                            continue;
                        for (i = 0; i < 3 && !pass; ++i)
                            sum[i] += face->n[i] * face->weight[k];
                        for (c = 0; c < face->corners && pass; ++c) {   /* blend with the points around it */
                            const Part *part2 = car[owner[f][0] + 1];
                            const float *n = from[owner[f][0] * POINTS + part2->face[owner[f][1]][4 + c]];
                            for (i = 0; i < 3; ++i)
                                sum[i] += n[i] * face->weight[k];
                        }
                    }
                }
                if (!unit(sum))
                    for (i = 0; i < 3; ++i)
                        sum[i] = own[i];
                if (abs(at[0]) <= NEAR) {       /* the middle of the car faces neither side */
                    sum[0] = 0;
                    unit(sum);
                }
                for (i = 0; i < 3; ++i) {
                    result[i] = sum[i];
                    out[p][v][i] = (int)(sum[i] * 65536);
                }
            }
            part->direction = out[p];
        }
    }
}
