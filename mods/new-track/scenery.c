/* Detailed scenery for tracks that have a TRnn.CTY file (mods/new-track).
 *
 * The game's own track format puts one whole picture on every panel and holds about 1 MB. A .CTY file holds ordinary
 * triangles instead, TRnn.PIC their pictures, which can repeat, and TRnn.LIT one large sheet with the light on every surface: red is the
 * share of the sun, green the share of the sky. Both are drawn by the graphics card. The scenery is
 * drawn after the sky and before the game's own track, with the game's camera and the same depth, so cars and
 * everything else the game draws fit into it. Tracks without the file are not affected.
 *
 * The game puts everything it draws in a view into a list of commands, sorted from far to near, and carries them out
 * afterwards. scenery_view adds one more command to that list, with a copy of the view's camera.
 *
 * patch_track.py compiles this into the exe and calls scenery_view whenever the game lists the track for a view.
 */
typedef unsigned char uint8_t;
typedef unsigned uint32_t;
typedef int GLint, GLsizei, GLsizeiptr;
typedef unsigned GLenum, GLuint;
typedef unsigned char GLboolean;
typedef float GLfloat;
typedef struct FILE FILE;
#define NULL ((void *)0)
#define GLAPI __attribute__((stdcall))

/* already in the exe */
int sprintf(char *, const char *, ...);
unsigned strlen(const char *);
void *malloc(unsigned);
void *calloc(unsigned, unsigned);
void free(void *);
FILE *fopen(const char *, const char *);
unsigned fread(void *, unsigned, unsigned, FILE *);
int fclose(FILE *);
void *memset(void *, int, unsigned);
void *SDL_GL_GetProcAddress(const char *);
void GLAPI grDepthMask(int) __asm__("_grDepthMask");     /* the renderer, Glide2x/OpenGL2.c */

enum {
    GL_FALSE, GL_TRUE, GL_TRIANGLES = 4, GL_SRC_ALPHA = 0x302, GL_ONE_MINUS_SRC_ALPHA = 0x303, GL_CULL_FACE = 0xB44, GL_CULL_FACE_MODE = 0xB45, GL_FRONT = 0x404, GL_BACK = 0x405, GL_VIEWPORT = 0xBA2,
    GL_SCISSOR_BOX = 0xC10, GL_SCISSOR_TEST,
    GL_DEPTH_WRITEMASK = 0xB72, GL_BLEND_DST = 0xBE0, GL_BLEND_SRC = 0xBE1, GL_BLEND = 0xBE2, GL_TEXTURE_2D = 0xDE1,
    GL_UNSIGNED_BYTE = 0x1401, GL_UNSIGNED_INT = 0x1405, GL_FLOAT = 0x1406, GL_RGBA = 0x1908, GL_LINEAR = 0x2601,
    GL_LINEAR_MIPMAP_LINEAR = 0x2703, GL_TEXTURE_MAG_FILTER = 0x2800, GL_TEXTURE_MIN_FILTER = 0x2801,
    GL_TEXTURE_BINDING_2D = 0x8069, GL_POLYGON_OFFSET_FILL = 0x8037, GL_TEXTURE_MAX_LEVEL = 0x813D,
    GL_COMPRESSED_RGBA_S3TC_DXT1_EXT = 0x83F1, GL_COMPRESSED_RGBA_S3TC_DXT5_EXT = 0x83F3,
    GL_UNSIGNED_SHORT = 0x1403, GL_TEXTURE0 = 0x84C0, GL_TEXTURE1, GL_ACTIVE_TEXTURE = 0x84E0,
    GL_COMPRESSED_RG_RGTC2 = 0x8DBD, GL_TEXTURE_MAX_ANISOTROPY_EXT = 0x84FE, GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT = 0x84FF,
    GL_VERTEX_ATTRIB_ARRAY_ENABLED = 0x8622, GL_VERTEX_ATTRIB_ARRAY_SIZE, GL_VERTEX_ATTRIB_ARRAY_STRIDE,
    GL_VERTEX_ATTRIB_ARRAY_TYPE, GL_VERTEX_ATTRIB_ARRAY_POINTER = 0x8645, GL_VERTEX_ATTRIB_ARRAY_NORMALIZED = 0x886A,
    GL_ARRAY_BUFFER = 0x8892, GL_ELEMENT_ARRAY_BUFFER, GL_ARRAY_BUFFER_BINDING, GL_ELEMENT_ARRAY_BUFFER_BINDING,
    GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING = 0x889F, GL_STATIC_DRAW = 0x88E4, GL_FRAGMENT_SHADER = 0x8B30,
    GL_VERTEX_SHADER, GL_LINK_STATUS = 0x8B82, GL_CURRENT_PROGRAM = 0x8B8D
};

#define MAGIC 0x59544943                /* "CITY" */
#define VERSION 2
#define LIGHT_MAGIC 0x5447494C          /* "LIGT" */
#define LIGHT_ROWS 256                  /* rows of the light sheet read at a time */
#define PROBE 0x65                      /* never a track number */

enum { RAW, DXT1, DXT5 };               /* kinds of picture */
enum { SOLID, CUTOUT, BLEND, KIND = 0xFF, ONE_SIDED = 0x100, ON_TOP = 9 };     /* kinds of group, with flags; the file has
                                                                                    them in drawing order */

typedef struct {
    uint32_t magic, version, pictures, points, indices, groups;
    float haze[3], haze_from, haze_to, haze_most;   /* colour; metres; share at the far end */
    float sun[3], sky[3];               /* colour of each at full strength */
} Head;
typedef struct { uint32_t kind, width, height, levels, bytes; } Picture;
typedef struct { uint32_t magic, width, height, levels, bytes; } Sheet;       /* two-channel blocks of 4x4, 16 bytes each */
typedef struct { float place[3]; uint8_t colour[4]; float u, v; unsigned short lit[2]; } Point;
typedef struct { uint32_t picture, kind, first, count; float centre[3], radius, reach; } Group;

/* what the game keeps: see patch_track.py */
typedef struct {
    const float *scale_x, *scale_y, *centre_x, *centre_y, *left, *top, *right, *bottom;      /* on a 640x480 screen */
    const int *track;
    const char *const *folder;
    void *allocate, *insert;            /* its routines for the list: room for a command, and putting it in */
    void **commands;                    /* what carries out each kind of command */
} Game;

#define COMMAND 0x10                    /* the game has no command with this number */
#define FARTHEST 0x4D7

typedef struct View {
    struct View *next;
    int command, place[3], turn[9];     /* the camera's place and directions, 16.16 */
    float scale_x, scale_y, centre_x, centre_y, left, top, right, bottom;
} View;

static Head head;
static Group *groups;
static GLuint *pictures, sheet, points, indices, program;
static int loaded = PROBE, ready;
static void *context;
static GLint at_view, at_eye, at_haze, at_range, at_cut, at_sun, at_sky;

#define GL(result, name, args) typedef result (GLAPI *name##_t) args; static name##_t p##name;
GL(void *, wglGetCurrentContext, (void))
GL(void, glGetIntegerv, (GLenum, GLint *))
GL(void, glGetFloatv, (GLenum, GLfloat *))
GL(void, glGetBooleanv, (GLenum, GLboolean *))
GL(GLboolean, glIsEnabled, (GLenum))
GL(void, glEnable, (GLenum))
GL(void, glDisable, (GLenum))
GL(void, glBlendFunc, (GLenum, GLenum))
GL(void, glDepthMask, (GLboolean))
GL(void, glCullFace, (GLenum))
GL(void, glScissor, (GLint, GLint, GLsizei, GLsizei))
GL(void, glPolygonOffset, (GLfloat, GLfloat))
GL(void, glGenTextures, (GLsizei, GLuint *))
GL(void, glDeleteTextures, (GLsizei, const GLuint *))
GL(void, glBindTexture, (GLenum, GLuint))
GL(void, glTexParameteri, (GLenum, GLenum, GLint))
GL(void, glTexParameterf, (GLenum, GLenum, GLfloat))
GL(void, glTexImage2D, (GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *))
GL(void, glDrawArrays, (GLenum, GLint, GLsizei))
GL(void, glDrawElements, (GLenum, GLsizei, GLenum, const void *))
GL(void, glGenBuffers, (GLsizei, GLuint *))
GL(void, glDeleteBuffers, (GLsizei, const GLuint *))
GL(void, glBindBuffer, (GLenum, GLuint))
GL(void, glBufferData, (GLenum, GLsizeiptr, const void *, GLenum))
GL(void, glBufferSubData, (GLenum, GLsizeiptr, GLsizeiptr, const void *))
GL(GLuint, glCreateShader, (GLenum))
GL(void, glShaderSource, (GLuint, GLsizei, const char *const *, const GLint *))
GL(void, glCompileShader, (GLuint))
GL(GLuint, glCreateProgram, (void))
GL(void, glAttachShader, (GLuint, GLuint))
GL(void, glBindAttribLocation, (GLuint, GLuint, const char *))
GL(void, glLinkProgram, (GLuint))
GL(void, glGetProgramiv, (GLuint, GLenum, GLint *))
GL(void, glUseProgram, (GLuint))
GL(GLint, glGetUniformLocation, (GLuint, const char *))
GL(void, glGetUniformfv, (GLuint, GLint, GLfloat *))
GL(void, glUniformMatrix4fv, (GLint, GLsizei, GLboolean, const GLfloat *))
GL(void, glUniform1f, (GLint, GLfloat))
GL(void, glUniform3f, (GLint, GLfloat, GLfloat, GLfloat))
GL(void, glVertexAttribPointer, (GLuint, GLint, GLenum, GLboolean, GLsizei, const void *))
GL(void, glEnableVertexAttribArray, (GLuint))
GL(void, glDisableVertexAttribArray, (GLuint))
GL(void, glGetVertexAttribiv, (GLuint, GLenum, GLint *))
GL(void, glGetVertexAttribPointerv, (GLuint, GLenum, void **))
GL(void, glCompressedTexImage2D, (GLenum, GLint, GLenum, GLsizei, GLsizei, GLint, GLsizei, const void *))
GL(void, glCompressedTexSubImage2D, (GLenum, GLint, GLint, GLint, GLsizei, GLsizei, GLenum, GLsizei, const void *))
GL(void, glGenerateMipmap, (GLenum))
GL(void, glActiveTexture, (GLenum))
GL(void, glUniform1i, (GLint, GLint))

static int find_functions(void)
{
#define FIND(name) if (!(p##name = (name##_t)SDL_GL_GetProcAddress(#name))) return 0;
    FIND(wglGetCurrentContext) FIND(glGetIntegerv) FIND(glGetFloatv) FIND(glGetBooleanv) FIND(glIsEnabled)
    FIND(glEnable) FIND(glDisable) FIND(glBlendFunc) FIND(glDepthMask) FIND(glCullFace) FIND(glScissor) FIND(glPolygonOffset) FIND(glGenTextures)
    FIND(glDeleteTextures) FIND(glBindTexture) FIND(glTexParameteri) FIND(glTexParameterf) FIND(glTexImage2D)
    FIND(glDrawElements) FIND(glDrawArrays)
    FIND(glGenBuffers) FIND(glDeleteBuffers) FIND(glBindBuffer) FIND(glBufferData) FIND(glBufferSubData) FIND(glCreateShader)
    FIND(glShaderSource) FIND(glCompileShader) FIND(glCreateProgram) FIND(glAttachShader) FIND(glBindAttribLocation)
    FIND(glLinkProgram) FIND(glGetProgramiv) FIND(glUseProgram) FIND(glGetUniformLocation) FIND(glGetUniformfv)
    FIND(glUniformMatrix4fv) FIND(glUniform1f) FIND(glUniform3f) FIND(glVertexAttribPointer)
    FIND(glEnableVertexAttribArray) FIND(glDisableVertexAttribArray) FIND(glGetVertexAttribiv)
    FIND(glGetVertexAttribPointerv)
    FIND(glCompressedTexImage2D) FIND(glCompressedTexSubImage2D) FIND(glGenerateMipmap) FIND(glActiveTexture)
    FIND(glUniform1i)
    return 1;
}

static const char vertex_source[] =
    "#version 110\n"
    "attribute vec3 place; attribute vec4 colour; attribute vec2 spot, lit;"
    "uniform mat4 view; uniform vec3 eye, range;"
    "varying vec4 light; varying vec2 at, on; varying float haze;"
    "void main() {"
        "light = vec4(colour.rgb * 2.0, colour.a); at = spot; on = lit;"
        "haze = clamp((distance(place, eye) - range.x) * range.y, 0.0, 1.0) * range.z;"
        "gl_Position = view * vec4(place - eye, 1.0);"
    "}";
static const char fragment_source[] =
    "#version 110\n"
    "uniform sampler2D picture, sheet; uniform vec3 haze_colour, sun, sky; uniform float cut;"
    "varying vec4 light; varying vec2 at, on; varying float haze;"
    "void main() {"
        "vec4 c = texture2D(picture, at); vec2 l = texture2D(sheet, on).rg;"
        "if (cut > 0.0) { if (c.a < cut) discard; c.a = 1.0; }"
        "else if (cut < 0.0) c.a *= light.a;"
        "else c.a = 1.0;"
        "vec3 b = c.rgb * light.rgb * (sun * l.r + sky * l.g);"
        "b = mix(b, 0.65 + 0.35 * (1.0 - exp((0.65 - b) / 0.35)), step(0.65, b));"      /* bright places level off */
        "gl_FragColor = vec4(mix(b, haze_colour, haze), c.a);"
    "}";

static GLuint link_program(const char *vertex, const char *fragment, const char *const *names, int count)
{
    const char *source[2] = {vertex, fragment};
    GLuint program = pglCreateProgram();
    GLint ok = 0;
    int i;
    for (i = 0; i < 2; ++i) {
        GLuint shader = pglCreateShader(i ? GL_FRAGMENT_SHADER : GL_VERTEX_SHADER);
        pglShaderSource(shader, 1, &source[i], NULL);
        pglCompileShader(shader);
        pglAttachShader(program, shader);
    }
    for (i = 0; i < count; ++i)
        pglBindAttribLocation(program, i, names[i]);
    pglLinkProgram(program);
    pglGetProgramiv(program, GL_LINK_STATUS, &ok);
    return ok ? program : 0;
}

static int make_program(void)
{
    static const char *const names[4] = {"place", "colour", "spot", "lit"};
    if (!(program = link_program(vertex_source, fragment_source, names, 4)))
        return 0;
    at_view = pglGetUniformLocation(program, "view");
    at_eye = pglGetUniformLocation(program, "eye");
    at_haze = pglGetUniformLocation(program, "haze_colour");
    at_range = pglGetUniformLocation(program, "range");
    at_cut = pglGetUniformLocation(program, "cut");
    at_sun = pglGetUniformLocation(program, "sun");
    at_sky = pglGetUniformLocation(program, "sky");
    return 1;
}

static void trams_drop(void);

static void drop(void)
{
    if (ready && context == pwglGetCurrentContext()) {
        pglDeleteTextures(head.pictures, pictures);
        pglDeleteTextures(1, &sheet);
        pglDeleteBuffers(1, &points);
        pglDeleteBuffers(1, &indices);
        trams_drop();
    }
    free(groups);
    free(pictures);
    groups = NULL;
    pictures = NULL;
    ready = 0;
}

static int send_picture(FILE *f, GLuint id)
{
    Picture p;
    uint8_t *data, *from;
    unsigned level, w, h;
    float finest = 1;

    if (fread(&p, sizeof p, 1, f) != 1 || p.bytes > 1 << 26 || p.width > 4096 || p.height > 4096 || !(data = malloc(p.bytes)))
        return 0;
    if (fread(data, 1, p.bytes, f) != p.bytes) {
        free(data);
        return 0;
    }
    pglBindTexture(GL_TEXTURE_2D, id);
    pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    pglGetFloatv(GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT, &finest);
    pglTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAX_ANISOTROPY_EXT, finest < 8 ? finest : 8);
    for (level = 0, from = data, w = p.width, h = p.height; level < p.levels; ++level) {
        unsigned size = p.kind == RAW ? w * h * 4 : ((w + 3) / 4) * ((h + 3) / 4) * (p.kind == DXT1 ? 8 : 16);
        if (from + size > data + p.bytes)
            break;
        if (p.kind == RAW)
            pglTexImage2D(GL_TEXTURE_2D, level, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, from);
        else
            pglCompressedTexImage2D(GL_TEXTURE_2D, level, p.kind == DXT1 ? GL_COMPRESSED_RGBA_S3TC_DXT1_EXT
                                    : GL_COMPRESSED_RGBA_S3TC_DXT5_EXT, w, h, 0, size, from);
        from += size;
        w = w > 1 ? w / 2 : 1;
        h = h > 1 ? h / 2 : 1;
    }
    if (p.levels == 1)
        pglGenerateMipmap(GL_TEXTURE_2D);
    else
        pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, level - 1);
    free(data);
    return level > 0;
}

static int send_sheet(const char *name)
{
    Sheet s;
    unsigned level, w, h, y;
    uint8_t *data;
    int ok;
    FILE *f = fopen(name, "rb");

    if (!f)
        return 0;
    ok = fread(&s, sizeof s, 1, f) == 1 && s.magic == LIGHT_MAGIC && s.width <= 16384 && s.height <= 16384 && s.levels < 15
         && (data = malloc(s.width * LIGHT_ROWS)) != NULL;
    if (ok) {
        pglGenTextures(1, &sheet);
        pglBindTexture(GL_TEXTURE_2D, sheet);
        pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        pglTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, s.levels - 1);
        for (level = 0, w = s.width, h = s.height; ok && level < s.levels; ++level, w /= 2, h /= 2) {
            pglCompressedTexImage2D(GL_TEXTURE_2D, level, GL_COMPRESSED_RG_RGTC2, w, h, 0, w * h, NULL);
            for (y = 0; ok && y < h; y += LIGHT_ROWS) {
                unsigned rows = h - y < LIGHT_ROWS ? h - y : LIGHT_ROWS;
                ok = fread(data, 1, w * rows, f) == w * rows;
                pglCompressedTexSubImage2D(GL_TEXTURE_2D, level, 0, y, w, rows, GL_COMPRESSED_RG_RGTC2, w * rows, data);
            }
        }
        free(data);
    }
    fclose(f);
    return ok;
}

static int send_buffer(FILE *f, GLenum kind, GLuint *id, unsigned bytes)
{
    void *data = malloc(bytes);
    int ok = data && fread(data, 1, bytes, f) == bytes;
    if (ok) {
        pglGenBuffers(1, id);
        pglBindBuffer(kind, *id);
        pglBufferData(kind, bytes, data, GL_STATIC_DRAW);
    }
    free(data);
    return ok;
}

#include "trams.c"
#include "map.c"
#include "shade.c"
#include "chase.c"
#include "signs.c"
#include "mist.c"

static void load(int track, const char *folder)
{
    char name[300];
    unsigned i;
    int ok, more = 0;
    FILE *f;

    drop();
    loaded = track;
    if (context != pwglGetCurrentContext()) {        /* also after a change of window */
        program = tram_program = tram_points = 0;
        context = pwglGetCurrentContext();
    }
    if (strlen(folder) > 280)
        return;
    sprintf(name, "%sTr%02d.cty", folder, track);
    if (!(f = fopen(name, "rb")))
        return;
    ok = fread(&head, sizeof head, 1, f) == 1 && head.magic == MAGIC && head.version == VERSION && head.pictures < 8192
         && head.points < 1 << 23 && head.indices < 1 << 25 && head.groups < 1 << 17
         && (program || make_program());
    if (ok) {
        pictures = calloc(head.pictures, sizeof *pictures);
        groups = malloc(head.groups * sizeof *groups);
        ok = pictures && groups && fread(groups, sizeof *groups, head.groups, f) == head.groups;
    }
    if (ok) {
        pglGenTextures(head.pictures, pictures);
        ok = send_buffer(f, GL_ARRAY_BUFFER, &points, head.points * sizeof(Point))
             && send_buffer(f, GL_ELEMENT_ARRAY_BUFFER, &indices, head.indices * 4);
        fclose(f);
        sprintf(name, "%sTr%02d.pic", folder, track);
        f = fopen(name, "rb");
        ok = ok && f;
        for (i = 0; ok && i < head.pictures; ++i) {
            ok = send_picture(f, pictures[i]);
            if (!ok && !more) {         /* the pictures go on in a second file */
                more = 1;
                fclose(f);
                sprintf(name, "%sTr%02d.pi2", folder, track);
                f = fopen(name, "rb");
                ok = f && send_picture(f, pictures[i]);
            }
        }
        sprintf(name, "%sTr%02d.lit", folder, track);
        ok = ok && send_sheet(name);
        ready = 1;
        if (ok) {
            trams_send(track, folder);
            mist_send(track, folder);
        } else
            drop();
    }
    if (f)
        fclose(f);
}

/* A vertex array of the game's renderer, to put back afterwards */
typedef struct { GLint used, size, kind, normal, stride, buffer; void *at; } Array;

static void keep_array(GLuint i, Array *a)
{
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_ENABLED, &a->used);
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_SIZE, &a->size);
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_TYPE, &a->kind);
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_NORMALIZED, &a->normal);
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_STRIDE, &a->stride);
    pglGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING, &a->buffer);
    pglGetVertexAttribPointerv(i, GL_VERTEX_ATTRIB_ARRAY_POINTER, &a->at);
}

static void put_array(GLuint i, const Array *a)
{
    pglBindBuffer(GL_ARRAY_BUFFER, a->buffer);
    pglVertexAttribPointer(i, a->size, a->kind, a->normal, a->stride, a->at);
    (a->used ? pglEnableVertexAttribArray : pglDisableVertexAttribArray)(i);
}

#define ARRAYS 8

__attribute__((force_align_arg_pointer, used)) void scenery_draw(const View *v)
{
    GLint old_side, old_program, old_buffer, old_indices, old_picture, old_unit, old_sheet, old_blend[2], window[4], old_box[4];
    GLint box[4];
    Array arrays[ARRAYS];
    GLboolean depth_mask, blend, culled, trimmed;
    GLfloat screen[16], view[16] = {0}, eye[3], side[2][3], far_x, far_y, m[9], haze[3], range[3];
    unsigned i;
    unsigned kind = ~0u, bound = ~0u;
    int k, mirrored, lift;

    if (!ready || context != pwglGetCurrentContext())
        return;

    pglGetBooleanv(GL_DEPTH_WRITEMASK, &depth_mask);
    grDepthMask(!depth_mask);           /* makes the renderer draw the triangles it holds back */
    grDepthMask(depth_mask);

    pglGetIntegerv(GL_CURRENT_PROGRAM, &old_program);
    pglGetUniformfv(old_program, pglGetUniformLocation(old_program, "uMatrix"), screen);
    pglGetIntegerv(GL_ARRAY_BUFFER_BINDING, &old_buffer);
    pglGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING, &old_indices);
    pglGetIntegerv(GL_ACTIVE_TEXTURE, &old_unit);
    pglActiveTexture(GL_TEXTURE1);
    pglGetIntegerv(GL_TEXTURE_BINDING_2D, &old_sheet);
    pglBindTexture(GL_TEXTURE_2D, sheet);
    pglActiveTexture(GL_TEXTURE0);
    pglGetIntegerv(GL_TEXTURE_BINDING_2D, &old_picture);
    pglGetIntegerv(GL_BLEND_SRC, &old_blend[0]);
    pglGetIntegerv(GL_BLEND_DST, &old_blend[1]);
    blend = pglIsEnabled(GL_BLEND);
    culled = pglIsEnabled(GL_CULL_FACE);
    pglGetIntegerv(GL_CULL_FACE_MODE, &old_side);
    trimmed = pglIsEnabled(GL_SCISSOR_TEST);
    pglGetIntegerv(GL_SCISSOR_BOX, old_box);

    /* the game trims its triangles to the view itself; the mirror is a small part of the screen */
    pglGetIntegerv(GL_VIEWPORT, window);
    box[0] = window[0] + (int)((screen[0] * v->left + screen[12] + 1) * window[2] / 2 + 0.5f);
    box[2] = window[0] + (int)((screen[0] * v->right + screen[12] + 1) * window[2] / 2 + 0.5f);
    box[1] = window[1] + (int)((screen[5] * v->bottom + screen[13] + 1) * window[3] / 2 + 0.5f);
    box[3] = window[1] + (int)((screen[5] * v->top + screen[13] + 1) * window[3] / 2 + 0.5f);
    pglEnable(GL_SCISSOR_TEST);
    pglScissor(box[0], box[1], box[2] - box[0], box[3] - box[1]);
    for (k = 0; k < ARRAYS; ++k) {
        keep_array(k, &arrays[k]);
        if (k > 3 && arrays[k].used)
            pglDisableVertexAttribArray(k);
    }

    /* The game: x = centre + scale * X / Z on its 640x480 screen, depth 1 / Z, Z forward in metres */
    for (k = 0; k < 9; ++k)
        m[k] = v->turn[k] / 65536.0f;
    for (k = 0; k < 3; ++k) {
        const float *r = &m[k * 3];
        eye[k] = v->place[k] / 65536.0f;
        view[k * 4] = screen[0] * v->scale_x * r[0] + (screen[0] * v->centre_x + screen[12]) * r[2];
        view[k * 4 + 1] = screen[5] * v->scale_y * r[1] + (screen[5] * v->centre_y + screen[13]) * r[2];
        view[k * 4 + 2] = r[2];
        view[k * 4 + 3] = r[2];
    }
    view[14] = -2;

    pglUseProgram(program);
    pglUniformMatrix4fv(at_view, 1, GL_FALSE, view);
    pglUniform3f(at_eye, eye[0], eye[1], eye[2]);
    mist_at(eye, haze, range);
    pglUniform3f(at_haze, haze[0], haze[1], haze[2]);
    pglUniform3f(at_range, range[0], range[1], range[2]);
    pglUniform3f(at_sun, head.sun[0], head.sun[1], head.sun[2]);
    pglUniform3f(at_sky, head.sky[0], head.sky[1], head.sky[2]);
    pglUniform1i(pglGetUniformLocation(program, "picture"), 0);
    pglUniform1i(pglGetUniformLocation(program, "sheet"), 1);
    pglBindBuffer(GL_ARRAY_BUFFER, points);
    pglBindBuffer(GL_ELEMENT_ARRAY_BUFFER, indices);
    pglVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(Point), (void *)0);
    pglVertexAttribPointer(1, 4, GL_UNSIGNED_BYTE, GL_TRUE, sizeof(Point), (void *)12);
    pglVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, sizeof(Point), (void *)16);
    pglVertexAttribPointer(3, 2, GL_UNSIGNED_SHORT, GL_TRUE, sizeof(Point), (void *)24);
    for (k = 0; k < 4; ++k)
        pglEnableVertexAttribArray(k);
    mirrored = view[0] * (view[5] * view[11] - view[9] * view[7]) - view[4] * (view[1] * view[11] - view[9] * view[3])
               + view[8] * (view[1] * view[7] - view[5] * view[3]) < 0;
    pglCullFace(mirrored ? GL_FRONT : GL_BACK);

    /* edges of the view, for leaving out what is beside it: |x| <= far_x * z */
    far_x = (1 + (float)__builtin_fabsf(screen[0] * v->centre_x + screen[12])) / __builtin_fabsf(screen[0] * v->scale_x);
    far_y = (1 + (float)__builtin_fabsf(screen[5] * v->centre_y + screen[13])) / __builtin_fabsf(screen[5] * v->scale_y);
    side[0][0] = __builtin_sqrtf(1 + far_x * far_x);
    side[1][0] = __builtin_sqrtf(1 + far_y * far_y);

    for (i = 0; i < head.groups; ++i) {
        const Group *g = &groups[i];
        float d[3], x, y, z;
        for (k = 0; k < 3; ++k)
            d[k] = g->centre[k] - eye[k];
        x = d[0] * m[0] + d[1] * m[3] + d[2] * m[6];
        y = d[0] * m[1] + d[1] * m[4] + d[2] * m[7];
        z = d[0] * m[2] + d[1] * m[5] + d[2] * m[8];
        if (z < -g->radius || __builtin_fabsf(x) > far_x * z + side[0][0] * g->radius
            || __builtin_fabsf(y) > far_y * z + side[1][0] * g->radius
            || x * x + y * y + z * z > (g->reach + g->radius) * (g->reach + g->radius))
            continue;
        if (g->kind != kind) {
            int blended = (g->kind & KIND) == BLEND;
            kind = g->kind;
            pglUniform1f(at_cut, blended ? -1 : (kind & KIND) == CUTOUT ? 0.5f : 0);
            (blended ? pglEnable : pglDisable)(GL_BLEND);
            pglBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            pglDepthMask(!blended);
            lift = blended ? 8 : kind >> ON_TOP;        /* how many surfaces it lies on */
            (lift ? pglEnable : pglDisable)(GL_POLYGON_OFFSET_FILL);
            pglPolygonOffset(-lift, -2 * lift);
            (kind & ONE_SIDED ? pglEnable : pglDisable)(GL_CULL_FACE);
        }
        if (g->picture != bound)
            pglBindTexture(GL_TEXTURE_2D, pictures[bound = g->picture]);
        pglDrawElements(GL_TRIANGLES, g->count, GL_UNSIGNED_INT, (void *)(g->first * 4));
    }
    trams_draw(view, eye, m, far_x, far_y, side[0][0], side[1][0]);

    pglDisable(GL_POLYGON_OFFSET_FILL);
    for (k = 0; k < ARRAYS; ++k)
        put_array(k, &arrays[k]);
    pglBindBuffer(GL_ELEMENT_ARRAY_BUFFER, old_indices);
    pglBindBuffer(GL_ARRAY_BUFFER, old_buffer);
    pglUseProgram(old_program);
    pglBindTexture(GL_TEXTURE_2D, old_picture);
    pglActiveTexture(GL_TEXTURE1);
    pglBindTexture(GL_TEXTURE_2D, old_sheet);
    pglActiveTexture(old_unit);
    pglDepthMask(depth_mask);
    pglBlendFunc(old_blend[0], old_blend[1]);
    (blend ? pglEnable : pglDisable)(GL_BLEND);
    (culled ? pglEnable : pglDisable)(GL_CULL_FACE);
    pglCullFace(old_side);
    pglScissor(old_box[0], old_box[1], old_box[2], old_box[3]);
    if (!trimmed)
        pglDisable(GL_SCISSOR_TEST);
}

/* The game passes the command in eax and expects every register back. */
void scenery_command(void);
__asm__(".globl _scenery_command\n_scenery_command:\n pusha\n push %eax\n call _scenery_draw\n pop %eax\n popa\n ret\n");

/* `camera`: the game's, with its place at +8 and its directions at +0x44 */
__attribute__((force_align_arg_pointer)) void scenery_view(const char *camera, const Game *game)
{
    View *v;
    int ok, room, k;

    if (!pwglGetCurrentContext && !find_functions())
        return;
    if (*game->track != loaded || context != pwglGetCurrentContext() || (ready && turned != SIGNS_WANTED)) {
        GLint buffer, order, picture;
        pglGetIntegerv(GL_TEXTURE_BINDING_2D, &picture);
        pglGetIntegerv(GL_ARRAY_BUFFER_BINDING, &buffer);
        pglGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING, &order);
        if (*game->track != loaded || context != pwglGetCurrentContext())
            load(*game->track, *game->folder);
        if (ready)
            signs_turn(*game->track, *game->folder);
        pglBindBuffer(GL_ARRAY_BUFFER, buffer);
        pglBindBuffer(GL_ELEMENT_ARRAY_BUFFER, order);
        pglBindTexture(GL_TEXTURE_2D, picture);
    }
    if (!ready)
        return;

    room = sizeof *v;
    __asm__ volatile("call *%3" : "=a"(ok), "+d"(room) : "0"(&v), "r"(game->allocate) : "memory", "cc");
    if (!ok)
        return;
    v->command = COMMAND;
    for (k = 0; k < 3; ++k)
        v->place[k] = ((const int *)(camera + 8))[k];
    for (k = 0; k < 9; ++k)
        v->turn[k] = ((const int *)(camera + 0x44))[k];
    v->scale_x = *game->scale_x;
    v->scale_y = *game->scale_y;
    v->centre_x = *game->centre_x;
    v->centre_y = *game->centre_y;
    v->left = *game->left;
    v->top = *game->top;
    v->right = *game->right;
    v->bottom = *game->bottom;
    game->commands[COMMAND] = scenery_command;
    k = FARTHEST;
    __asm__ volatile("call *%2" : "+a"(k) : "d"(v), "r"(game->insert) : "memory", "cc");
}
