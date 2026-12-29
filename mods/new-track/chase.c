/* A top speed for the computer's drivers in corners. Part of scenery.c.
 *
 * A driver behind the player goes at up to 2.7 times the speed in the track's file, too fast for a tight corner after a
 * long straight. The file holds two bytes for every two road points and the game reads only the first. On the added
 * tracks the second is the speed, in m/s, that no driver goes over there; below CHASE_LEAST there is no such limit.
 */
#define CHASE_LEAST 12
#define CHASE_SPEEDS (*(const uint8_t *const *)0x4AE93F)

/* What the driver aims for, 16.16 m/s, below 0 in a backward race; `added` has a bit for each added track */
int chase_limit(const char *car, int speed, int track, uint32_t added)
{
    const int at = *(const int *)(car + 0x14);
    int most;
    if ((uint32_t)track > 31 || !(added >> track & 1) || !CHASE_SPEEDS || at < 0 || at >= NODE_COUNT)
        return speed;
    most = CHASE_SPEEDS[at / 2 * 2 + 1];
    if (most < CHASE_LEAST)
        return speed;
    most <<= 16;
    return speed > most ? most : speed < -most ? -most : speed;
}
