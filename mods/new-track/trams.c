/* Cable cars for the tracks that have a TRnn.TRM file (mods/new-track). Part of scenery.c.
 *
 * Each one rides up and down its stretch of rail. Where it is depends only on the number of physics steps since the
 * start, so it needs no car slot and is the same whether traffic is on or off. A car that runs into one knocks it off
 * the rails: it then falls and slides as a box until it lies still, and goes back to its ride once every car is far away.
 *
 * tram_hit is called for every car and physics step, tram_look when the computer picks a lane for one of its cars (both in
 * walls.asm), trams_draw for every view.
 *
 * File: see TramHead; then the corners, the points along the rails, the rides, and a picture for each part.
 */
enum { TRAM_MAGIC = 0x4D415254, TRAM_SIDES = 0, TRAM_ENDS, TRAM_SHADOW, TRAM_PARTS };
#define TRAM_COUNT 64
#define TRAM_POINTS 20000
#define TRAM_CARS 32

#define TRAM_SPEED 6.0f                 /* m/s */
#define TRAM_START 1.0f                 /* m/s2 */
#define TRAM_WAIT 4.0f                  /* seconds at each end */
#define TRAM_AXLE 2.4f                  /* from the middle to where it follows the rails */
#define TRAM_HALF_WIDTH 1.25f
#define TRAM_HALF_LENGTH 4.2f
#define TRAM_BELOW 1.2f                 /* the balance point, above the rails and below the roof */
#define TRAM_ABOVE 2.75f
#define TRAM_WEIGHT 1.3f                /* in cars */
#define TRAM_KNOCK 4.0f                 /* a car slower than this is only stopped */
#define TRAM_TWIST 2.5f                 /* the fastest it turns a car, radians a second */
#define TRAM_RISE 4.0f                  /* the most a hit throws it up, m/s */
#define TRAM_TUMBLE 3.0f                /* and turns it, radians a second */
#define TRAM_CRAWL 4.0f                 /* a driver behind it keeps moving, to get round it */
#define TRAM_FAR 70.0f                  /* a player this far away does not see it go back */
#define TRAM_ROOM 7.0f                  /* it stays this close to the rails */
#define STEPS_A_SECOND 64

typedef struct { uint32_t magic, version, corners, points, rides; float sun[3]; struct { uint32_t first, count; } part[TRAM_PARTS]; } TramHead;
typedef struct { float place[3], normal[3], u, v; } TramCorner;
typedef struct { float place[3], sun, sky; } RailPoint;
typedef struct { uint32_t first, count; float start, stroke, phase; } Ride;
typedef struct { float at[3], turn[3][3]; } Pose;       /* balance point; right, up and forward */
typedef struct {
    Pose now, before;
    float speed[3], spin[3];
    int loose, still, hit, near;        /* step of the last hit; nearest rail point */
    int node;                           /* nearest road point */
    int since;                          /* step in which it left the rails */
} Tram;

static struct { char mark[12]; float behind; } tram_time = {"TRAM BEHIND", 0};    /* smooth.c: steps behind the latest one */

static TramHead tram_head;
static RailPoint rail[TRAM_POINTS];
static Ride rides[TRAM_COUNT];
static Tram trams[TRAM_COUNT];
static int tram_track = -1, tram_step, tram_steps = 1, tram_count;      /* steps: between the last two moves */
static struct { const char *car; float x, z; } tram_cars[TRAM_CARS];
static GLuint tram_points, tram_pictures[TRAM_PARTS], tram_program;

#define STEP_COUNT (*(const int *)0x1142C14)
#define DOT(a, b) ((a)[0] * (b)[0] + (a)[1] * (b)[1] + (a)[2] * (b)[2])

static void cross(float *to, const float *a, const float *b)
{
    float x = a[1] * b[2] - a[2] * b[1], y = a[2] * b[0] - a[0] * b[2], z = a[0] * b[1] - a[1] * b[0];
    to[0] = x;
    to[1] = y;
    to[2] = z;
}

static void unit(float *v)
{
    float l = __builtin_sqrtf(DOT(v, v));
    int k;
    for (k = 0; k < 3 && l > 1e-6f; ++k)
        v[k] /= l;
}

static FILE *tram_file(int track, const char *folder)
{
    char name[300];
    if (strlen(folder) > 280)
        return NULL;
    sprintf(name, "%sTr%02d.trm", folder, track);
    return fopen(name, "rb");
}

static void trams_load(int track, const char *folder)
{
    FILE *f = tram_file(track, folder);
    const TramHead *h = &tram_head;
    void *corners = NULL;
    tram_track = track;
    tram_count = 0;
    tram_step = -1;
    if (!f)
        return;
    if (fread(&tram_head, sizeof tram_head, 1, f) == 1 && h->magic == TRAM_MAGIC && h->version == 1
        && h->corners < 10000 && h->points <= TRAM_POINTS && h->rides <= TRAM_COUNT
        && (corners = malloc(h->corners * sizeof(TramCorner)))
        && fread(corners, sizeof(TramCorner), h->corners, f) == h->corners
        && fread(rail, sizeof *rail, h->points, f) == h->points && fread(rides, sizeof *rides, h->rides, f) == h->rides)
        tram_count = h->rides;
    free(corners);
    fclose(f);
}

static void rail_at(const Ride *r, float s, float *to)
{
    const RailPoint *p = &rail[r->first];
    int i, k;
    if (s < 0)
        s = 0;
    i = (int)s;
    if (i > (int)r->count - 2)
        i = r->count - 2;
    s -= i;
    if (s > 1)
        s = 1;
    for (k = 0; k < 3; ++k)
        to[k] = p[i].place[k] + (p[i + 1].place[k] - p[i].place[k]) * s;
}

/* Where a ride is after `steps`, and the rail point it is at */
static int ride(const Ride *r, float steps, Pose *p)
{
    static const float above[3] = {0, 1, 0};
    const float ramp = TRAM_SPEED / TRAM_START, travel = r->stroke / TRAM_SPEED + ramp, leg = travel + TRAM_WAIT;
    float t = steps / STEPS_A_SECOND + r->phase, d, a[3], b[3];
    int back, k;

    t -= 2 * leg * (int)(t / (2 * leg));
    back = t >= leg;
    t -= back ? leg + TRAM_WAIT : TRAM_WAIT;
    if (t <= 0)
        d = 0;
    else if (t < ramp)
        d = TRAM_START * t * t / 2;
    else if (t < travel - ramp)
        d = TRAM_SPEED * (t - ramp / 2);
    else
        d = r->stroke - TRAM_START * (travel - t) * (travel - t) / 2;
    d = r->start + (back ? r->stroke - d : d);
    rail_at(r, d - TRAM_AXLE, a);
    rail_at(r, d + TRAM_AXLE, b);
    for (k = 0; k < 3; ++k)
        p->turn[2][k] = b[k] - a[k];
    unit(p->turn[2]);
    cross(p->turn[0], above, p->turn[2]);
    unit(p->turn[0]);
    cross(p->turn[1], p->turn[2], p->turn[0]);
    for (k = 0; k < 3; ++k)
        p->at[k] = (a[k] + b[k]) / 2 + p->turn[1][k] * TRAM_BELOW;
    return (int)d;
}

/* What a push at `r` from the balance point does: 1 / weight there along n */
static float give(const Tram *t, const float *r, const float *n, float *turn)
{
    static const float slow[3] = {1 / 7.2f / TRAM_WEIGHT, 1 / 6.4f / TRAM_WEIGHT, 1 / 1.8f / TRAM_WEIGHT};    /* 1 / inertia of the box */
    float a[3], b[3];
    int i, k;
    cross(a, r, n);
    for (k = 0; k < 3; ++k)
        turn[k] = 0;
    for (i = 0; i < 3; ++i) {
        float d = DOT(a, t->now.turn[i]) * slow[i];
        for (k = 0; k < 3; ++k)
            turn[k] += t->now.turn[i][k] * d;
    }
    cross(b, turn, r);
    return 1 / TRAM_WEIGHT + DOT(b, n);
}

static void push(Tram *t, const float *n, const float *turn, float by)
{
    int k;
    for (k = 0; k < 3; ++k) {
        t->speed[k] += n[k] * by / TRAM_WEIGHT;
        t->spin[k] += turn[k] * by;
    }
}

/* One physics step off the rails: a box on the slope the rails are on */
static void fall(const Ride *ride, Tram *t)
{
    const RailPoint *p = &rail[ride->first];
    const float dt = 1.0f / STEPS_A_SECOND;
    float n[3], along[3], best = 1e9f, deepest = 0, off[3], d;
    int i, k, pass, from = t->near - 8, to = t->near + 8;

    if (t->still > STEPS_A_SECOND)
        return;
    t->speed[1] -= 9.8f * dt;
    for (k = 0; k < 3; ++k)
        t->now.at[k] += t->speed[k] * dt;
    for (i = 1; i < 3; ++i) {
        float c[3];
        cross(c, t->spin, t->now.turn[i]);
        for (k = 0; k < 3; ++k)
            t->now.turn[i][k] += c[k] * dt;
    }
    unit(t->now.turn[2]);
    cross(t->now.turn[0], t->now.turn[1], t->now.turn[2]);
    unit(t->now.turn[0]);
    cross(t->now.turn[1], t->now.turn[2], t->now.turn[0]);

    for (i = from < 1 ? 1 : from; i <= to && i < (int)ride->count - 1; ++i) {
        float x = t->now.at[0] - p[i].place[0], z = t->now.at[2] - p[i].place[2];
        if (x * x + z * z < best) {
            best = x * x + z * z;
            t->near = i;
        }
    }
    p += t->near;
    for (k = 0; k < 3; ++k) {
        along[k] = p[1].place[k] - p[-1].place[k];
        off[k] = k == 1 ? 0 : t->now.at[k] - p->place[k];
    }
    unit(along);
    n[0] = -along[0] * along[1];
    n[1] = along[0] * along[0] + along[2] * along[2];
    n[2] = -along[2] * along[1];
    unit(n);
    if (best > TRAM_ROOM * TRAM_ROOM) {                 /* back towards the rails */
        unit(off);
        d = DOT(off, t->speed);
        for (k = 0; k < 3 && d > 0; ++k)
            t->speed[k] -= 1.3f * d * off[k];
    }
    for (pass = 0; pass < 2; ++pass)
        for (i = 0; i < 8; ++i) {
            float r[3], c[3], s[3], turn[3], down, slide, j, x = i & 1 ? TRAM_HALF_WIDTH : -TRAM_HALF_WIDTH,
                  y = i & 2 ? TRAM_ABOVE : -TRAM_BELOW, z = i & 4 ? TRAM_HALF_LENGTH : -TRAM_HALF_LENGTH;
            for (d = 0, k = 0; k < 3; ++k) {
                r[k] = t->now.turn[0][k] * x + t->now.turn[1][k] * y + t->now.turn[2][k] * z;
                d += (t->now.at[k] + r[k] - p->place[k]) * n[k];
            }
            if (d >= 0)
                continue;
            if (d < deepest)
                deepest = d;
            cross(c, t->spin, r);
            for (k = 0; k < 3; ++k)
                s[k] = t->speed[k] + c[k];
            down = DOT(s, n);
            if (down >= 0)
                continue;
            j = -down * (down < -1.5f ? 1.25f : 1.0f) / give(t, r, n, turn);
            push(t, n, turn, j);
            for (k = 0; k < 3; ++k)
                s[k] -= n[k] * down;
            slide = __builtin_sqrtf(DOT(s, s));
            if (slide > 0.01f) {
                float stop;
                unit(s);
                stop = slide / give(t, r, s, turn);
                push(t, s, turn, -(stop < 0.5f * j ? stop : 0.5f * j));
            }
        }
    for (k = 0; k < 3; ++k) {
        t->now.at[k] -= n[k] * deepest * 0.4f;
        t->spin[k] *= 0.992f;
    }
    d = DOT(t->now.turn[2], n);
    if (d * d > 0.4f) {                                 /* on its end: it topples */
        const float tip = d * DOT(t->now.turn[1], n) < 0 ? -3 * dt : 3 * dt;
        for (k = 0; k < 3; ++k)
            t->spin[k] += t->now.turn[0][k] * tip;
        t->still = 0;
        return;
    }
    t->still = DOT(t->speed, t->speed) < 0.15f && DOT(t->spin, t->spin) < 0.05f ? t->still + 1 : 0;
}

static int cars_near(const float *at, float far, int players)
{
    int i;
    for (i = 0; i < TRAM_CARS && tram_cars[i].car; ++i) {
        float x = tram_cars[i].x - at[0], z = tram_cars[i].z - at[2];
        if (x * x + z * z < far * far && (!players || tram_cars[i].car[0x1F4] & 4))
            return 1;
    }
    return 0;
}

typedef struct { int at[3]; signed char up[3], ahead[3], right[3]; unsigned char rest[11], left_lane, right_lane, more[2]; } Node;
#define NODE_COUNT (*(const int *)0x1113580)
#define ROAD (*(const Node *const *)0x1113584)

/* The road point nearest to a cable car: the next few, or all of them */
static void tram_find(Tram *t, int all)
{
    const int count = NODE_COUNT;
    float best = 1e18f;
    int i, n = all ? count : 13, from = all ? 0 : t->node + count - 6, found = 0;
    for (i = 0; i < n; ++i) {
        const Node *p = &ROAD[(from + i) % count];
        const float x = p->at[0] / 65536.0f - t->now.at[0], y = p->at[1] / 65536.0f - t->now.at[1], z = p->at[2] / 65536.0f - t->now.at[2];
        const float d = x * x + z * z + 4 * y * y;
        if (d < best) {
            best = d;
            found = (from + i) % count;
        }
    }
    t->node = found;
}

static void trams_step(void)
{
    int i, n = STEP_COUNT - tram_step, fresh = 0;

    if (!n)
        return;
    if (tram_step < 0 || n < 0 || n > 640) {            /* a new race */
        memset(trams, 0, sizeof trams);
        memset(tram_cars, 0, sizeof tram_cars);
        n = fresh = 1;
    }
    tram_step = STEP_COUNT;
    tram_steps = n;
    for (i = 0; i < tram_count; ++i) {
        Tram *t = &trams[i];
        int k;
        if (!t->loose) {
            t->before = t->now;
            ride(&rides[i], tram_step, &t->now);
            for (k = 0; k < 3; ++k)
                t->speed[k] = (t->now.at[k] - t->before.at[k]) * STEPS_A_SECOND / n;
        }
        tram_find(t, fresh || tram_step / 4 % tram_count == i);
        if (!t->loose)
            continue;
        t->before = t->now;
        for (k = 0; k < n; ++k)
            fall(&rides[i], t);
        if (tram_step - t->since > 12 * STEPS_A_SECOND && (tram_step + i) / 32 != (tram_step + i - n) / 32) {
            Pose p;
            ride(&rides[i], tram_step, &p);
            if (!cars_near(t->now.at, TRAM_FAR, 1) && !cars_near(p.at, TRAM_FAR, 1) && !cars_near(p.at, 9, 0)) {
                t->loose = 0;
                t->now = p;
            }
        }
    }
}

static float real(const char *p) { return *(const int *)p / 65536.0f; }
static void add(char *p, float v) { *(int *)p += (int)(v * 65536.0f); }

static void tram_meet(char *car, int i)
{
    Tram *t = &trams[i];
    const float half_width = real(car + 0x108), half_length = real(car + 0x110);
    const float at[3] = {real(car + 0x9C), real(car + 0xA0), real(car + 0xA4)};
    const float speed[3] = {real(car + 0xA8), real(car + 0xAC), real(car + 0xB0)};
    float axis[4][2], box[2], car_box[2] = {half_width, half_length}, n[3] = {0}, least = 1e9f, x, z, l, r[3], rc[3], own[3] = {0};
    float turn[3], c[3], closing, mine, j, spin;
    int k, a, side = 0, corners = 0;

    x = at[0] - t->now.at[0];
    z = at[2] - t->now.at[2];
    l = at[1] - t->now.at[1];
    if (x * x + z * z > 81 || l > 4 || l < -4)
        return;
    /* seen from above, both are rectangles; the cable car's as it lies */
    a = __builtin_fabsf(t->now.turn[2][1]) < 0.8f ? 2 : 1;
    axis[0][0] = t->now.turn[a][0];
    axis[0][1] = t->now.turn[a][2];
    l = __builtin_sqrtf(axis[0][0] * axis[0][0] + axis[0][1] * axis[0][1]);
    if (l < 0.1f)
        return;
    axis[0][0] /= l;
    axis[0][1] /= l;
    axis[1][0] = axis[0][1];
    axis[1][1] = -axis[0][0];
    axis[2][0] = real(car + 0xC4);
    axis[2][1] = real(car + 0xCC);
    axis[3][0] = real(car + 0xDC);
    axis[3][1] = real(car + 0xE4);
    for (k = 0; k < 2; ++k) {
        box[k] = 0;
        for (a = 0; a < 3; ++a)
            box[k] += __builtin_fabsf(t->now.turn[a][0] * axis[k][0] + t->now.turn[a][2] * axis[k][1])
                      * (a == 0 ? TRAM_HALF_WIDTH : a == 1 ? (TRAM_ABOVE + TRAM_BELOW) / 2 * 0.8f : TRAM_HALF_LENGTH);
    }
    for (k = 0; k < 4; ++k) {
        const float *q = axis[k];
        float d = x * q[0] + z * q[1], reach, deep;
        reach = __builtin_fabsf(axis[0][0] * q[0] + axis[0][1] * q[1]) * box[0] + __builtin_fabsf(axis[1][0] * q[0] + axis[1][1] * q[1]) * box[1]
                + __builtin_fabsf(axis[2][0] * q[0] + axis[2][1] * q[1]) * car_box[0] + __builtin_fabsf(axis[3][0] * q[0] + axis[3][1] * q[1]) * car_box[1];
        deep = reach - __builtin_fabsf(d);
        if (deep <= 0)
            return;
        if (deep < least) {
            least = deep;
            side = k;
            n[0] = d < 0 ? -q[0] : q[0];                /* towards the car */
            n[2] = d < 0 ? -q[1] : q[1];
        }
    }
    /* where they touch: the corners of one that are deepest in the other */
    for (l = -1e9f, a = 0; a < 2; ++a)
        for (k = 0; k < 4; ++k) {
            const int car_side = side < 2;
            const float *q = axis[car_side ? 2 : 0], *b = car_side ? car_box : box, *w = axis[car_side ? 3 : 1];
            float u = k & 1 ? b[0] : -b[0], v = k & 2 ? b[1] : -b[1], px = q[0] * u + w[0] * v, pz = q[1] * u + w[1] * v;
            float d = (px * n[0] + pz * n[2]) * (car_side ? -1 : 1);
            if (!a) {
                if (d > l)
                    l = d;
            } else if (d > l - 0.15f) {
                own[0] += px;
                own[2] += pz;
                ++corners;
            }
        }
    own[0] = own[0] / corners + (side < 2 ? at[0] : t->now.at[0]);
    own[2] = own[2] / corners + (side < 2 ? at[2] : t->now.at[2]);
    for (k = 0; k < 3; k += 2) {
        r[k] = own[k] - t->now.at[k];
        rc[k] = own[k] - at[k];
    }
    r[1] = at[1] - t->now.at[1];
    rc[1] = 0;

    /* out of each other, up to a little each step */
    l = least > 0.6f ? 0.6f : least;
    add(car + 0x9C, n[0] * l);
    add(car + 0xA4, n[2] * l);

    mine = -(speed[0] * n[0] + speed[2] * n[2]);
    spin = real(car + 0xEC);
    if (!t->loose) {
        Pose p;
        ride(&rides[i], tram_step - 1, &p);
        for (k = 0; k < 3; ++k) {
            t->speed[k] = (t->now.at[k] - p.at[k]) * STEPS_A_SECOND;
            t->spin[k] = 0;
        }
        if (mine < TRAM_KNOCK) {                        /* the car gives way */
            closing = mine + DOT(t->speed, n);
            if (closing > 0) {
                add(car + 0xA8, n[0] * closing);
                add(car + 0xB0, n[2] * closing);
            }
            return;
        }
        t->loose = 1;
        t->since = tram_step;
        t->near = ride(&rides[i], tram_step, &p);
        t->before = t->now;
    }
    cross(c, t->spin, r);
    closing = mine - spin * (rc[2] * n[0] - rc[0] * n[2]) + n[0] * (t->speed[0] + c[0]) + n[2] * (t->speed[2] + c[2]);
    t->still = 0;
    if (closing <= 0)
        return;
    t->hit = tram_step;
    /* the push between them; a car weighs 1 */
    l = rc[2] * n[0] - rc[0] * n[2];
    j = 1.1f * closing / (1 + l * l * 0.4f + give(t, r, n, turn));
    push(t, n, turn, -j);
    t->speed[1] += j * 0.10f;
    if (t->speed[1] > TRAM_RISE)
        t->speed[1] = TRAM_RISE;
    l = __builtin_sqrtf(DOT(t->spin, t->spin));
    for (k = 0; k < 3 && l > TRAM_TUMBLE; ++k)
        t->spin[k] *= TRAM_TUMBLE / l;
    add(car + 0xA8, n[0] * j);
    add(car + 0xB0, n[2] * j);
    l = spin + l * j * 0.4f;                            /* no wilder than this */
    if (!(car[0x1F4] & 4))
        ;                                               /* the computer's drivers cannot catch a spin */
    else if (l * l < TRAM_TWIST * TRAM_TWIST || l * l < spin * spin)
        add(car + 0xEC, l - spin);
    else if (spin * spin < TRAM_TWIST * TRAM_TWIST)
        add(car + 0xEC, (l > 0 ? TRAM_TWIST : -TRAM_TWIST) - spin);
    if (car[0x1F4] & 4) {                               /* a player's: the sound of a crash, as from a wall */
        *(int *)(car + 0x160) = (int)((closing > 60 ? 60 : closing) * 6 * 65536);
        *(int *)(car + 0x164) = 0;
        *(int *)(car + 0x168) = *(const int *)0x4B0E4B | 0x40000;
    }
}

/* A car's physics step */
__attribute__((force_align_arg_pointer)) void tram_hit(char *car, int track, const char *folder)
{
    int i;
    if (track != tram_track)
        trams_load(track, folder);
    if (!tram_count)
        return;
    trams_step();
    for (i = 0; i < TRAM_CARS - 1 && tram_cars[i].car && tram_cars[i].car != car; ++i)
        ;
    tram_cars[i].car = car;
    tram_cars[i].x = real(car + 0x9C);
    tram_cars[i].z = real(car + 0xA4);
    for (i = 0; i < tram_count; ++i)
        tram_meet(car, i);
}

/* Whether a car in the middle of a lane would touch something from low to high beside the road's middle. Lane 7 is the
 * first on the right, 6 the first on the left. */
static int lane_taken(const Node *p, int lane, float low, float high)
{
    const float wide = (lane < 7 ? p->left_lane : p->right_lane) / 2.0f, at = (lane < 7 ? lane - 6 - 0.5f : lane - 7 + 0.5f) * wide;
    return at + 1.1f > low && at - 1.1f < high;
}

/* The computer has scored the lanes for one of its cars: the cable cars ahead count as well. As the game does for a car
 * ahead, the speed it may keep in its own lane falls with the gap, and as for an obstacle on the road, a lane that is taken
 * loses 40 points, and 10 more when it is taken right beside the car. */
__attribute__((force_align_arg_pointer)) void tram_look(const char *car)
{
    static int *const next = (int *)0x110C8C8, *const later = (int *)0x110C8B0;     /* left, own, right: 1 / 65536 points */
    int *const keep = (int *)0x110C64C;                                             /* speed in its own lane */
    const int count = NODE_COUNT, at = *(const int *)(car + 0x14), lane = *(const int *)(car + 0x500);
    const int way = (*(const int *)0x1113F08 != 0) == ((car[0x3A9] & 0x10) != 0) ? 1 : -1;
    const float speed = __builtin_fabsf(real(car + 0x39C));
    int i, k, taken = 0;

    if (!tram_count || tram_step < 0 || at < 0 || at >= count)
        return;
    for (i = 0; i < tram_count; ++i) {
        const Tram *t = &trams[i];
        const Node *p = &ROAD[t->node];
        int gap = (t->node - at) * way;
        float side, fast, reach;
        if (gap > count / 2)
            gap -= count;
        if (gap < -count / 2)
            gap += count;
        if (gap < -2 || gap > 60)
            continue;
        for (side = fast = 0, k = 0; k < 3; ++k) {
            side += (t->now.at[k] - p->at[k] / 65536.0f) * p->right[k] / 127;
            fast += t->loose && t->still > 0 ? 0 : t->speed[k] * p->ahead[k] / 127;
        }
        reach = __builtin_fabsf(t->now.turn[2][0] * p->right[0] + t->now.turn[2][2] * p->right[2]) / 127 * TRAM_HALF_LENGTH
                + TRAM_HALF_WIDTH;
        fast *= way;
        /* in time to change lanes, by how fast it comes closer */
        if (gap * 4.6f > 14 + (speed - fast) * 3.5f)
            continue;
        for (k = -1; k <= 1; ++k) {
            if (!lane_taken(p, lane + k, side - reach, side + reach))
                continue;
            if (gap <= 2)
                next[k + 1] -= 0xA0000;
            if (gap >= 0 && !(taken & 1 << (k + 1))) {
                taken |= 1 << (k + 1);
                later[k + 1] -= 0x280000;
            }
            if (!k && gap >= 0) {
                float most = fast + (gap > 2 ? gap - 2 : 0) * 5.0f;
                int limit;
                most = most < TRAM_CRAWL ? TRAM_CRAWL : most;
                limit = (int)(most * way * 65536);
                if (way > 0 ? limit < *keep : limit > *keep)
                    *keep = limit;
            }
        }
    }
}

static const char tram_vertex[] =
    "#version 110\n"
    "attribute vec3 place, normal; attribute vec2 spot;"
    "uniform mat4 view; uniform vec3 eye, range, at, right, up, ahead, sun, sky, sun_at, share;"
    "varying vec3 light; varying vec2 on; varying float haze;"
    "void main() {"
        "vec3 p = at + right * place.x + up * place.y + ahead * place.z;"
        "vec3 n = right * normal.x + up * normal.y + ahead * normal.z;"
        "light = sun * share.x * max(dot(n, sun_at), 0.0) + sky * share.y * (0.75 + 0.25 * n.y);"
        "on = spot; haze = clamp((distance(p, eye) - range.x) * range.y, 0.0, 1.0) * range.z;"
        "gl_Position = view * vec4(p - eye, 1.0);"
    "}";
static const char tram_fragment[] =
    "#version 110\n"
    "uniform sampler2D picture; uniform vec3 haze_colour; uniform float cut;"
    "varying vec3 light; varying vec2 on; varying float haze;"
    "void main() {"
        "vec4 c = texture2D(picture, on); if (c.a < cut) discard; if (cut > 0.0) c.a = 1.0;"
        "vec3 b = c.rgb * light;"
        "b = mix(b, 0.65 + 0.35 * (1.0 - exp((0.65 - b) / 0.35)), step(0.65, b));"
        "gl_FragColor = vec4(mix(b, haze_colour, haze), c.a * (cut > 0.0 ? 1.0 : 1.0 - haze));"
    "}";

static void trams_send(int track, const char *folder)
{
    FILE *f;
    int i;
    trams_load(track, folder);
    if (!tram_count || !(f = tram_file(track, folder)))
        return;
    if (!tram_program) {
        static const char *const names[3] = {"place", "normal", "spot"};
        tram_program = link_program(tram_vertex, tram_fragment, names, 3);
    }
    i = tram_program && fread(&tram_head, sizeof tram_head, 1, f) == 1
        && send_buffer(f, GL_ARRAY_BUFFER, &tram_points, tram_head.corners * sizeof(TramCorner))
        && fread(rail, sizeof *rail, tram_head.points, f) == tram_head.points
        && fread(rides, sizeof *rides, tram_head.rides, f) == tram_head.rides;
    if (i) {
        pglGenTextures(TRAM_PARTS, tram_pictures);
        for (i = 0; i < TRAM_PARTS; ++i)
            if (!send_picture(f, tram_pictures[i]))
                tram_count = 0;
    } else
        tram_count = 0;
    fclose(f);
}

static void trams_drop(void)
{
    if (tram_points) {
        pglDeleteTextures(TRAM_PARTS, tram_pictures);
        pglDeleteBuffers(1, &tram_points);
    }
    tram_points = 0;
}

/* m: the view's directions; far_x, far_y: its edges, and side_x, side_y the length of the lines across them */
static void trams_draw(const GLfloat *view, const float *eye, const float *m, float far_x, float far_y, float side_x, float side_y)
{
    static GLint at_[12];
    static GLuint known;
    static const char *const names[12] = {"at", "right", "up", "ahead", "share", "cut", "view", "eye", "range", "sun", "sky", "sun_at"};
    float behind = tram_time.behind;
    int i, k, part, begun = 0;

    if (!tram_count || !tram_points)
        return;
    if (tram_step < 0 || STEP_COUNT < tram_step)
        trams_step();
    for (i = 0; i < tram_count; ++i) {
        const Tram *t = &trams[i];
        const RailPoint *p = &rail[rides[i].first];
        Pose q;
        float d[3], x, y, z;
        int point;
        if (!t->loose)
            point = ride(&rides[i], STEP_COUNT - behind, &q);
        else {
            float b = (behind - (STEP_COUNT - tram_step)) / tram_steps;
            const float *from = (const float *)&t->before, *to = (const float *)&t->now;
            b = b > 1 ? 1 : b < -1 ? -1 : b;
            for (k = 0; k < 12; ++k)
                ((float *)&q)[k] = to[k] + (from[k] - to[k]) * b;
            point = t->near;
        }
        for (k = 0; k < 3; ++k)
            d[k] = q.at[k] - eye[k];
        x = d[0] * m[0] + d[1] * m[3] + d[2] * m[6];
        y = d[0] * m[1] + d[1] * m[4] + d[2] * m[7];
        z = d[0] * m[2] + d[1] * m[5] + d[2] * m[8];
        if (z < -5 || __builtin_fabsf(x) > far_x * z + side_x * 5 || __builtin_fabsf(y) > far_y * z + side_y * 5
            || x * x + y * y + z * z > 900.0f * 900.0f)
            continue;
        if (!begun) {
            begun = 1;
            pglUseProgram(tram_program);
            if (known != tram_program)
                for (known = tram_program, k = 0; k < 12; ++k)
                    at_[k] = pglGetUniformLocation(tram_program, names[k]);
            pglUniform1i(pglGetUniformLocation(tram_program, "picture"), 0);
            pglUniformMatrix4fv(at_[6], 1, GL_FALSE, view);
            pglUniform3f(at_[7], eye[0], eye[1], eye[2]);
            pglUniform3f(at_[8], head.haze_from, 1 / (head.haze_to - head.haze_from), head.haze_most);
            pglUniform3f(at_[9], head.sun[0], head.sun[1], head.sun[2]);
            pglUniform3f(at_[10], head.sky[0], head.sky[1], head.sky[2]);
            pglUniform3f(at_[11], tram_head.sun[0], tram_head.sun[1], tram_head.sun[2]);
            pglUniform3f(pglGetUniformLocation(tram_program, "haze_colour"), head.haze[0], head.haze[1], head.haze[2]);
            pglBindBuffer(GL_ARRAY_BUFFER, tram_points);
            pglVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(TramCorner), (void *)0);
            pglVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, sizeof(TramCorner), (void *)12);
            pglVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, sizeof(TramCorner), (void *)24);
            pglDisableVertexAttribArray(3);
            pglDisable(GL_CULL_FACE);
            pglBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        }
        p += point < 1 ? 1 : point > (int)rides[i].count - 2 ? (int)rides[i].count - 2 : point;
        pglUniform3f(at_[4], p->sun, p->sky, 0);
        for (part = TRAM_PARTS - 1; part >= 0; --part) {        /* the shadow first */
            const int shadow = part == TRAM_SHADOW;
            pglUniform1f(at_[5], shadow ? 0 : 0.5f);
            (shadow ? pglEnable : pglDisable)(GL_BLEND);
            pglDepthMask(!shadow);
            (shadow ? pglEnable : pglDisable)(GL_POLYGON_OFFSET_FILL);
            pglPolygonOffset(-6, -12);
            if (shadow) {                                       /* flat on the street */
                Pose s;
                float up[3], l;
                for (k = 0; k < 3; ++k)
                    s.turn[2][k] = p[1].place[k] - p[-1].place[k];
                unit(s.turn[2]);
                up[0] = -s.turn[2][0] * s.turn[2][1];
                up[1] = s.turn[2][0] * s.turn[2][0] + s.turn[2][2] * s.turn[2][2];
                up[2] = -s.turn[2][2] * s.turn[2][1];
                unit(up);
                l = DOT(q.turn[2], up);
                for (k = 0; k < 3; ++k)
                    s.turn[2][k] = q.turn[2][k] - up[k] * l;
                unit(s.turn[2]);
                cross(s.turn[0], up, s.turn[2]);
                for (l = 0, k = 0; k < 3; ++k)
                    l += (q.at[k] - p->place[k]) * up[k];
                pglUniform3f(at_[0], q.at[0] - up[0] * (l - 0.03f), q.at[1] - up[1] * (l - 0.03f), q.at[2] - up[2] * (l - 0.03f));
                pglUniform3f(at_[1], s.turn[0][0], s.turn[0][1], s.turn[0][2]);
                pglUniform3f(at_[2], up[0], up[1], up[2]);
                pglUniform3f(at_[3], s.turn[2][0], s.turn[2][1], s.turn[2][2]);
            } else {
                pglUniform3f(at_[0], q.at[0], q.at[1], q.at[2]);
                pglUniform3f(at_[1], q.turn[0][0], q.turn[0][1], q.turn[0][2]);
                pglUniform3f(at_[2], q.turn[1][0], q.turn[1][1], q.turn[1][2]);
                pglUniform3f(at_[3], q.turn[2][0], q.turn[2][1], q.turn[2][2]);
            }
            pglBindTexture(GL_TEXTURE_2D, tram_pictures[part]);
            pglDrawArrays(GL_TRIANGLES, tram_head.part[part].first, tram_head.part[part].count);
        }
    }
}
