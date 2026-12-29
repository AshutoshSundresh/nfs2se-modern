/* Draws more than one frame per physics step (mods/smooth-motion).
 *
 * The race loop steps the physics 64 times a second and draws after each step. Between steps it only waits. Here it draws
 * in that time too, with every car and camera part of the way to the latest step. The physics never
 * sees the blended places: they are put in just for the drawing. What is seen is one step, 16 ms, behind.
 *
 * patch_smooth_motion.py compiles this into its own section of the exe and calls smooth_frame where the loop would draw.
 */
unsigned SDL_GetTicks_wrap(void);
void SDL_Delay_wrap(unsigned);
#define fabsf __builtin_fabsf

#define INT(address) (*(int *)(address))
#define SKIP_DRAW INT(0x1142C1C)        /* no step in this pass of the loop */
#define MENU INT(0x1142C08)
#define STEPS INT(0x1142C14)
#define PLAYERS INT(0x1113EF4)          /* over the network */
#define CAR_COUNT INT(0x1113B1C)
#define CAMERA_LIST 0x4AEE1F
#define CAMERA_SIZE 0x110
#define DRAW 0x46F34D

#define STEP (1000.0f / 64)             /* ms */
#define CARS 32
#define CAMERAS 2
#define FAR (4 << 16)                   /* moved this far in one step: put there */
#define FIELDS 21

/* A car or camera: its place and directions, 16.16 */
typedef struct { const char *what; int v[FIELDS]; } Thing;
typedef struct { short at, count; } Part;
static const Part car_parts[3] = {{0x9C, 3}, {0xC4, 9}, {0x118, 9}};
static const Part camera_parts[3] = {{0x10, 3}, {0x1C, 3}, {0x28, 9}};

static Thing before[CARS + CAMERAS], latest[CARS + CAMERAS], live[CARS + CAMERAS];
static char **car_list;
static int ready, last_step, last_part;     /* ready: number of steps seen in a row, up to 2 */
static int span;                            /* steps from `before` to `latest`: 1, more at low frame rates */
static float step_time;
static unsigned tick_start, clock_start_set;
static unsigned long long clock_start;
static double clock_rate;                   /* counts per ms, 0 until measured */

static float *behind;                       /* for things that find their own place: steps behind the latest one */

static void draw(void)
{
    int a = MENU, c = DRAW;
    __asm__ volatile("call *%1" : "+a"(a), "+c"(c) : : "edx", "cc", "memory",
                     "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)");
}

/* Milliseconds, finer than the timer's. The processor's counter is measured against the timer all along. */
static float now(void)
{
    unsigned ticks = SDL_GetTicks_wrap(), lo, hi;
    unsigned long long count;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    count = (unsigned long long)hi << 32 | lo;
    if (!clock_start_set || ticks < tick_start || count < clock_start) {
        clock_start_set = 1;
        tick_start = ticks;
        clock_start = count;
        clock_rate = 0;
    }
    if (clock_rate == 0 && ticks - tick_start >= 2000)
        clock_rate = (double)(long long)(count - clock_start) / (ticks - tick_start);
    if (clock_rate == 0)
        return ticks - tick_start;
    return (float)((double)(long long)(count - clock_start) / clock_rate);
}

static char *thing(int i, const Part **parts, const char **what)
{
    if (i < CAMERAS) {
        char *camera = (char *)(CAMERA_LIST + CAMERA_SIZE * i);
        *parts = camera_parts;
        *what = *(char **)camera;
        return camera;
    }
    i -= CAMERAS;
    *parts = car_parts;
    *what = i < CAR_COUNT ? car_list[i] : 0;
    return (char *)*what;
}

static void get(Thing *things)
{
    int i, j, k, n;
    for (i = 0; i < CARS + CAMERAS; ++i) {
        const Part *parts;
        char *from = thing(i, &parts, &things[i].what);
        if (!things[i].what)
            continue;
        for (j = n = 0; j < 3; ++j)
            for (k = 0; k < parts[j].count; ++k)
                things[i].v[n++] = *(int *)(from + parts[j].at + 4 * k);
    }
}

static void put(int i, const int *v)
{
    const Part *parts;
    const char *what;
    char *to = thing(i, &parts, &what);
    int j, k, n;
    for (j = n = 0; j < 3; ++j)
        for (k = 0; k < parts[j].count; ++k)
            *(int *)(to + parts[j].at + 4 * k) = v[n++];
}

/* Puts everything `part` of the way from `before` to `latest`. */
static void blend(float part)
{
    int i, j, v[FIELDS];
    for (i = 0; i < CARS + CAMERAS; ++i) {
        const Thing *a = &before[i], *b = &latest[i];
        const int first = i < CAMERAS ? 6 : 3, count = i < CAMERAS ? 15 : FIELDS;
        int same = live[i].what && a->what == live[i].what && b->what == live[i].what;
        for (j = 0; same && j < 3; ++j)
            same = a->v[j] - b->v[j] < FAR && b->v[j] - a->v[j] < FAR;
        for (j = first; same && j < count; ++j)         /* turned by more than about 15 degrees: a cut */
            same = a->v[j] - b->v[j] < 0x4000 && b->v[j] - a->v[j] < 0x4000;
        if (!same)
            continue;
        for (j = 0; j < count; ++j)
            v[j] = a->v[j] + (int)((b->v[j] - a->v[j]) * part);
        put(i, v);
    }
}

void smooth_frame(char **cars, float *tell)
{
    const int steps = STEPS - last_step;
    float time, late, part;
    int i;

    car_list = cars;
    behind = tell;
    if (PLAYERS > 1 || (!steps && !SKIP_DRAW)) {        /* a network race, or paused */
        ready = 0;
        if (!SKIP_DRAW)
            draw();
        return;
    }
    time = now();
    if (steps) {
        last_step = STEPS;
        last_part = 0;
        span = steps;
        for (i = 0; i < CARS + CAMERAS; ++i)
            before[i] = latest[i];
        get(latest);
        if (steps < 0 || steps > 4)
            ready = 0;
        if (ready < 2)
            ++ready;
        /* When the step was due. It is seen late, by up to a frame, so go by the earliest ones. */
        step_time += steps * STEP;
        late = time - step_time;
        if (ready < 2 || late > 60 || late < -60)
            step_time = time;
        else
            step_time += late * (late < 0 ? 0.3f : 0.01f);
    } else if (ready < 2 || last_part) {                /* nothing new to show */
        SDL_Delay_wrap(1);
        return;
    }
    if (ready < 2) {
        draw();
        return;
    }
    part = 1 + ((time - step_time) / STEP - 1) / span;
    if (part < 0)
        part = 0;
    if (part >= 1) {
        part = 1;
        last_part = 1;
    }
    get(live);
    blend(part);
    if (behind)
        *behind = span * (1 - part);
    draw();
    if (behind)
        *behind = 0;
    for (i = 0; i < CARS + CAMERAS; ++i)
        if (live[i].what)
            put(i, live[i].v);
}
