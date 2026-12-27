/* Exact walls for the tracks that have a TRnn.WAL file (mods/new-track).
 *
 * The game keeps one left and one right wall distance per road point, and pushes a car sideways off the road's
 * direction. That cannot describe an island or a side road, and it steps from point to point. A .WAL file lists the
 * walls as lines instead. For each check this finds the line the car is touching and hands the game a road point
 * lying on it, so that the game's own code does the rest. Tracks without the file are not affected.
 *
 * patch_track.py compiles this into its own section of the exe and walls.asm connects it.
 *
 * File: "WALL", number of lines, then x and z of both ends in 1/256 m. The road is on the left going from the first
 * end to the second, seen from above with x to the right and z up.
 */
/* the game's own copies; patch_track.py passes their addresses */
int sprintf(char *, const char *, ...);
void *memset(void *, int, unsigned);
void *memcpy(void *, const void *, unsigned);
unsigned strlen(const char *);
void *fopen(const char *, const char *);
unsigned fread(void *, unsigned, unsigned, void *);
int fclose(void *);
#define fabsf __builtin_fabsf
#define sqrtf __builtin_sqrtf

#define WALLS 4096
#define CARS 32
#define GAP 0.25f               /* the game keeps cars this far off a wall */
#define SHALLOW 0.4f
#define JUMP 15.0f              /* a car that moved further than this was put there */

typedef struct { float x, z, dx, dz, length; } Wall;     /* start, direction */
typedef struct { const char *car; float x, z; } Place;

int wall_frame[9];              /* right, up and forward along the wall, 16.16 */
int wall_road_offset;           /* what the game would have stored as the distance from the middle of the road */

static Wall walls[WALLS];
static int count, loaded = -1;

/* Walls by place, so that a check looks only at those nearby: squares of 32 m, repeating every 64 squares. A square
 * lists, in order, every wall within NEAR of it. */
#define SQUARE 32.0f
#define SQUARES 64
#define NEAR 22.0f              /* more than JUMP both ways */
#define ENTRIES 40000
static unsigned short entry[ENTRIES], all[WALLS];
static int first[SQUARES * SQUARES + 1], sorted;
static Place places[CARS];
static unsigned char point[36];

static signed char byte(float v) { return (signed char)(int)(v * 127 + (v > 0 ? 0.5f : -0.5f)); }
static float fixed(const char *p) { return *(const int *)p / 65536.0f; }

static float car_y(const char *car) { return fixed(car + 0xA0) + fixed(car + 0xAC) / 32; }

static int square(float v) { return (int)(v / SQUARE + 4096.0f); }

static void sort_walls(void)
{
    int i, pass, n, a, b, x0, x1, z0, z1;

    sorted = 0;
    memset(first, 0, sizeof first);
    for (pass = 0; pass < 2; ++pass) {          /* count, then fill from the back */
        for (i = count - 1; i >= 0; --i) {
            const Wall *w = &walls[i];
            float ex = w->x + w->dx * w->length, ez = w->z + w->dz * w->length;
            all[i] = i;
            x0 = square((w->x < ex ? w->x : ex) - NEAR);
            x1 = square((w->x < ex ? ex : w->x) + NEAR);
            z0 = square((w->z < ez ? w->z : ez) - NEAR);
            z1 = square((w->z < ez ? ez : w->z) + NEAR);
            if (x1 - x0 >= SQUARES || z1 - z0 >= SQUARES)
                return;
            for (a = z0; a <= z1; ++a)
                for (b = x0; b <= x1; ++b) {
                    int *f = &first[(a & (SQUARES - 1)) * SQUARES + (b & (SQUARES - 1))];
                    if (pass)
                        entry[--*f] = i;
                    else
                        ++*f;
                }
        }
        if (!pass) {
            for (i = n = 0; i <= SQUARES * SQUARES; ++i)
                first[i] = n += first[i];
            if (n > ENTRIES)
                return;
        }
    }
    sorted = 1;
}

/* The walls within NEAR of a place, or all of them. */
static const unsigned short *near_walls(float x, float z, int *n)
{
    int k;
    if (!sorted) {
        *n = count;
        return all;
    }
    k = (square(z) & (SQUARES - 1)) * SQUARES + (square(x) & (SQUARES - 1));
    *n = first[k + 1] - first[k];
    return &entry[first[k]];
}

static void load(int track, const char *folder)
{
    char name[300];
    int head[2], i, line[4];
    void *f;

    loaded = track;
    count = 0;
    memset(places, 0, sizeof places);
    if (strlen(folder) > 280)
        return;
    sprintf(name, "%sTr%02d.wal", folder, track);
    if (!(f = fopen(name, "rb")))
        return;
    if (fread(head, 4, 2, f) == 2 && head[0] == 0x4C4C4157 && head[1] > 0 && head[1] <= WALLS) {
        for (i = 0; i < head[1] && fread(line, 4, 4, f) == 4; ++i) {
            Wall *w = &walls[i];
            w->x = line[0] / 256.0f;
            w->z = line[1] / 256.0f;
            w->dx = line[2] / 256.0f - w->x;
            w->dz = line[3] / 256.0f - w->z;
            w->length = sqrtf(w->dx * w->dx + w->dz * w->dz);
            w->dx /= w->length;
            w->dz /= w->length;
        }
        if (i == head[1])
            count = i;
    }
    fclose(f);
    sort_walls();
}

/* Does the way from (x0, z0) to (x1, z1) go through the wall from the road side? */
static int crosses(const Wall *w, float x0, float z0, float x1, float z1)
{
    float a = (z0 - w->z) * w->dx - (x0 - w->x) * w->dz, b = (z1 - w->z) * w->dx - (x1 - w->x) * w->dz, t;
    if (a < 0 || b >= 0)
        return 0;
    a /= a - b;
    t = (x0 + (x1 - x0) * a - w->x) * w->dx + (z0 + (z1 - z0) * a - w->z) * w->dz;
    return t > -0.05f && t < w->length + 0.05f;
}

#define CAMERA_GAP 1.0f

/* Can (x1, z1) be reached from (x0, z0) without going through a wall? */
static int open_way(float x0, float z0, float x1, float z1)
{
    const float dx = x1 - x0, dz = z1 - z0;
    const unsigned short *list = all;
    int i, n = count;
    if (dx * dx + dz * dz < 4 * NEAR * NEAR)
        list = near_walls((x0 + x1) / 2, (z0 + z1) / 2, &n);
    for (i = 0; i < n; ++i)
        if (crosses(&walls[list[i]], x0, z0, x1, z1))
            return 0;
    return 1;
}

/* The camera's place, 16.16, moved out of the walls. The game's own rule goes by the road point's two distances and
 * lifts and turns the camera wherever a car is beyond them, such as on a side road. 0 if the track has no .WAL file. */
const int *camera_place(const char *car, const int *camera, int track, const char *folder)
{
    static int place[3];
    const float cx = fixed(car + 0x9C), cz = fixed(car + 0xA4);
    float x = camera[0] / 65536.0f, z = camera[2] / 65536.0f, x0 = x, z0 = z, moved;
    const unsigned short *list;
    int i, n, turn;

    if (track != loaded)
        load(track, folder);
    if (!count)
        return 0;
    for (turn = 0; turn < 4; ++turn) {
        const Wall *hit = 0;
        float most = 0.01f, px = 0, pz = 0;
        list = near_walls(x, z, &n);
        for (i = 0; i < n; ++i) {
            const Wall *w = &walls[list[i]];
            float t = (x - w->x) * w->dx + (z - w->z) * w->dz, s = (z - w->z) * w->dx - (x - w->x) * w->dz, d, push;
            if (t < -JUMP || t > w->length + JUMP || s >= CAMERA_GAP || s < -JUMP)
                continue;
            if (crosses(w, cx, cz, x, z) || (s >= 0 && t >= 0 && t <= w->length)) {
                push = CAMERA_GAP - s;
                if (push > most) {
                    most = push;
                    hit = w;
                    px = -w->dz * push;
                    pz = w->dx * push;
                }
            } else if (s >= 0) {                /* near a corner that sticks out */
                float ex = x - w->x - (t < 0 ? 0 : w->dx * w->length), ez = z - w->z - (t < 0 ? 0 : w->dz * w->length);
                d = sqrtf(ex * ex + ez * ez);
                push = CAMERA_GAP - d;
                if (d > 0.01f && push > most) {
                    most = push;
                    hit = w;
                    px = ex / d * push;
                    pz = ez / d * push;
                }
            }
        }
        if (!hit)
            break;
        x += px;
        z += pz;
    }
    if (!open_way(cx, cz, x, z)) {              /* still behind something: the furthest clear place towards the car */
        float a = 0, b = 1, m;
        for (i = 0; i < 8; ++i) {
            m = (a + b) / 2;
            if (open_way(cx, cz, cx + (x - cx) * m, cz + (z - cz) * m))
                a = m;
            else
                b = m;
        }
        x = cx + (x - cx) * a * 0.9f;
        z = cz + (z - cz) * a * 0.9f;
    }
    moved = sqrtf((x - x0) * (x - x0) + (z - z0) * (z - z0)) * 0.2f;
    place[0] = (int)(x * 65536.0f);
    place[1] = camera[1] + (int)((moved > 1.0f ? 1.0f : moved) * 65536.0f);
    place[2] = (int)(z * 65536.0f);
    return place;
}

/* The flight to the grid (see make_start_camera.py) is stored as distances from the third road point behind the line. The
 * game adds them to the place of the player's car, which can be further on and to one side, and the flight then misses the
 * road. This holds it to the road far away and leads it over to the car on the way. offset: 16.16, changed in place. */
#define FLIGHT_CAR 6.0f
#define FLIGHT_ROAD 96.0f

void flight_place(const char *car, int *offset, const char *points, int point_count, int backward, int track, const char *folder)
{
    const float x = offset[0] / 65536.0f, z = offset[2] / 65536.0f;
    const int *point = (const int *)(points + 36 * (backward ? 3 : point_count - 3)), *place = (const int *)(car + 0x9C);
    float a = (sqrtf(x * x + z * z) - FLIGHT_CAR) / (FLIGHT_ROAD - FLIGHT_CAR);
    int i;

    if (track != loaded)
        load(track, folder);
    if (!count || a <= 0)
        return;
    a = a > 1 ? 1 : a * a * (3 - 2 * a);
    for (i = 0; i < 3; ++i)
        offset[i] += (int)((point[i] - place[i]) * a);
}

/* Returns a stand-in for the road point `node`: on the wall the car is touching, or with its walls out of reach.
 * 0 if the track has no .WAL file. */
const unsigned char *car_wall(const char *car, const unsigned char *node, int track, const char *folder)
{
    const float half_width = fixed(car + 0x108), half_length = fixed(car + 0x110);
    const float rx = fixed(car + 0xC4), rz = fixed(car + 0xCC), fx = fixed(car + 0xDC), fz = fixed(car + 0xE4);
    float x0 = fixed(car + 0x9C), z0 = fixed(car + 0xA4), x, z, best = 0, s_best = 0;
    const float reach = sqrtf(half_width * half_width + half_length * half_length) + GAP;
    const Wall *hit = 0;
    Place *place = 0;
    const unsigned short *list;
    int i, n, k, kind = 0, behind = 0;

    if (track != loaded)
        load(track, folder);
    if (!count)
        return 0;
    x = x0 + fixed(car + 0xA8) / 32;
    z = z0 + fixed(car + 0xB0) / 32;
    for (i = 0; i < CARS && !place; ++i)
        if (places[i].car == car || !places[i].car)
            place = &places[i];
    if (!place)
        place = &places[0];
    if (place->car != car || fabsf(place->x - x0) > JUMP || fabsf(place->z - z0) > JUMP) {
        place->car = car;
        place->x = x0;
        place->z = z0;
    }

    list = near_walls(x, z, &n);
    for (i = 0; i < n; ++i) {
        const Wall *w = &walls[list[i]];
        float t = (x - w->x) * w->dx + (z - w->z) * w->dz, s = (z - w->z) * w->dx - (x - w->x) * w->dz;
        float across, along, deep, lo[2], hi[2];
        int now;

        if (t < -JUMP || t > w->length + JUMP || s > reach || s < -JUMP)
            continue;
        now = crosses(w, place->x, place->z, x0, z0);
        behind |= now;
        across = fabsf(fz * w->dx - fx * w->dz) * half_length + fabsf(rz * w->dx - rx * w->dz) * half_width + GAP;
        along = fabsf(fx * w->dx + fz * w->dz) * half_length + fabsf(rx * w->dx + rz * w->dz) * half_width;
        deep = across - s;
        if (now || crosses(w, place->x, place->z, x, z))
            k = 3;                          /* went through it */
        else {
            if (s < 0 || deep <= 0 || t < -along || t > w->length + along)
                continue;
            for (k = 0; k < 2; ++k) {       /* the wall in the car's own directions: beside it, ahead of it */
                float ax = k ? fx : rx, az = k ? fz : rz, a = (w->x - x) * ax + (w->z - z) * az, b = a + (w->dx * ax + w->dz * az) * w->length;
                lo[k] = a < b ? a : b;
                hi[k] = a < b ? b : a;
            }
            if (lo[0] > half_width + GAP || hi[0] < -half_width - GAP || lo[1] > half_length + GAP || hi[1] < -half_length - GAP)
                continue;
            k = t >= 0 && t <= w->length ? 2 : 1;           /* beside the wall, or past its end */
        }
        /* the deepest contact; at a corner sticking out, the one that is quickest to get clear of */
        if (k > kind || (k == kind && (k == 1 ? deep < best : deep > best))) {
            kind = k;
            best = deep;
            /* the game moves the car by twice the depth, which is too far for a deep hit */
            s_best = deep > SHALLOW ? s + (deep - SHALLOW) / 2 : s;
            hit = w;
        }
    }
    if (!behind) {
        place->x = x0;
        place->z = z0;
    }
    memcpy(point, node, 36);
    {
        const signed char *v = (const signed char *)node;
        wall_road_offset = (int)(((x - fixed((const char *)node)) * v[0x12]
                                  + (car_y(car) - fixed((const char *)node + 4)) * v[0x13]
                                  + (z - fixed((const char *)node + 8)) * v[0x14]) * 512.0f);
    }
    if (!hit) {
        *(unsigned short *)&point[0x1A] = *(unsigned short *)&point[0x1C] = 0xFFFF;
        memcpy(wall_frame, car + 0x118, sizeof wall_frame);
        return point;
    }
    {
        const signed char *v = (const signed char *)node;
        float nx = -hit->dz, nz = hit->dx;      /* off the wall, towards the road */
        float side = v[0x12] * nx + v[0x14] * nz > 0 ? 1.0f : -1.0f;    /* 1: wall on the left */
        float ux = nx * side, uz = nz * side;

        *(int *)&point[0] = (int)((x - nx * s_best) * 65536.0f);
        *(int *)&point[4] = (int)(car_y(car) * 65536.0f);
        *(int *)&point[8] = (int)((z - nz * s_best) * 65536.0f);
        point[0x0C] = point[0x0E] = point[0x10] = point[0x13] = 0;
        point[0x0D] = 127;
        point[0x0F] = byte(-uz);
        point[0x11] = byte(ux);
        point[0x12] = byte(ux);
        point[0x14] = byte(uz);
        *(unsigned short *)&point[0x1A] = side > 0 ? 0 : 0xFFFF;
        *(unsigned short *)&point[0x1C] = side > 0 ? 0xFFFF : 0;
        point[0x1E] = 0x11;
        memset(wall_frame, 0, sizeof wall_frame);
        wall_frame[0] = wall_frame[8] = (int)(ux * 65536);
        wall_frame[2] = (int)(uz * 65536);
        wall_frame[4] = 65536;
        wall_frame[6] = (int)(-uz * 65536);
    }
    return point;
}
