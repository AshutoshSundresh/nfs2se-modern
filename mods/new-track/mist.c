/* TrNN.mst: a stretch of the track with mist. Included by scenery.c. The haze changes as the eye goes into it. */

typedef struct {
    float colour[3], from, to, most;    /* as in Head */
    float fade, radius;                 /* full mist up to radius - fade metres from a place, none past radius */
    uint32_t places;
} Mist;

#define MIST_PLACES 256

static Mist mist;
static float mist_place[MIST_PLACES][3];

static void mist_send(int track, const char *folder)
{
    char name[300];
    FILE *f;

    mist.places = 0;
    sprintf(name, "%sTr%02d.mst", folder, track);
    if (!(f = fopen(name, "rb")))
        return;
    if (fread(&mist, sizeof mist, 1, f) != 1 || mist.places > MIST_PLACES
        || fread(mist_place, sizeof *mist_place, mist.places, f) != mist.places)
        mist.places = 0;
    fclose(f);
}

/* The haze seen from `eye`: colour; start, 1 / length and share at the far end */
static void mist_at(const float *eye, float *colour, float *range)
{
    float near = 1e12f, much;
    unsigned i;
    int k;

    for (k = 0; k < 3; ++k)
        colour[k] = head.haze[k];
    range[0] = head.haze_from;
    range[1] = 1 / (head.haze_to - head.haze_from);
    range[2] = head.haze_most;
    for (i = 0; i < mist.places; ++i) {
        float x = eye[0] - mist_place[i][0], y = eye[1] - mist_place[i][1], z = eye[2] - mist_place[i][2];
        float d = x * x + y * y + z * z;
        if (d < near)
            near = d;
    }
    much = mist.places ? (mist.radius - __builtin_sqrtf(near)) / mist.fade : 0;
    if (much <= 0)
        return;
    if (much > 1)
        much = 1;
    much *= much * (3 - 2 * much);
    for (k = 0; k < 3; ++k)
        colour[k] += (mist.colour[k] - colour[k]) * much;
    range[0] += (mist.from - range[0]) * much;
    range[1] += (1 / (mist.to - mist.from) - range[1]) * much;
    range[2] += (mist.most - range[2]) * much;
}
