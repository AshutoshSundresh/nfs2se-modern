/* The driver's map draws a lap as 128 straight lines between evenly spaced road points. Past MAP_LONG points that is over
 * 70 m a line, which cuts corners and skips hairpins, so on longer tracks the points go where the road bends most.
 * Included by scenery.c. */
#define MAP_POINTS 128
#define MAP_LONG 2048
#define MAP_X ((int *)0x4B25FB)      /* in units of 8 m, as the game keeps them */
#define MAP_Z ((int *)0x4B27FB)

/* The road point between a and b furthest from the straight line between them, and how far, squared */
static int map_bend(const Node *road, int count, int a, int b, float *far)
{
    const Node *p = &road[a], *q = &road[b % count];
    const float px = p->at[0] / 65536.0f, pz = p->at[2] / 65536.0f, dx = q->at[0] / 65536.0f - px, dz = q->at[2] / 65536.0f - pz;
    const float length = dx * dx + dz * dz;
    int i, found = a;
    *far = 0;
    for (i = a + 1; i < b; ++i) {
        const float x = road[i].at[0] / 65536.0f - px, z = road[i].at[2] / 65536.0f - pz;
        float t = length > 0 ? (x * dx + z * dz) / length : 0, d;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        d = (x - t * dx) * (x - t * dx) + (z - t * dz) * (z - t * dz);
        if (d > *far) {
            *far = d;
            found = i;
        }
    }
    return found;
}

/* Called after the game has filled in its own evenly spaced points; point 0 stays, it carries the start line */
void map_points(void)
{
    const Node *road = ROAD;
    const int count = NODE_COUNT;
    int at[MAP_POINTS + 1], bend[MAP_POINTS], n = 4, i, k;
    float far[MAP_POINTS];
    if (count < MAP_LONG)
        return;
    for (i = 0; i <= n; ++i)
        at[i] = i * count / n;
    for (i = 0; i < n; ++i)
        bend[i] = map_bend(road, count, at[i], at[i + 1], &far[i]);
    while (n < MAP_POINTS) {
        for (k = 0, i = 1; i < n; ++i)
            if (far[i] > far[k])
                k = i;
        if (bend[k] == at[k])         /* every line is straight already */
            break;
        for (i = n; i > k; --i) {
            at[i + 1] = at[i];
            if (i < n) {
                bend[i + 1] = bend[i];
                far[i + 1] = far[i];
            }
        }
        at[k + 1] = bend[k];
        ++n;
        bend[k] = map_bend(road, count, at[k], at[k + 1], &far[k]);
        bend[k + 1] = map_bend(road, count, at[k + 1], at[k + 2], &far[k + 1]);
    }
    for (i = 0; i < MAP_POINTS; ++i) {
        const Node *p = &road[i < n ? at[i] : 0];
        MAP_X[i] = p->at[0] >> 19;
        MAP_Z[i] = p->at[2] >> 19;
    }
}
