/*
 * The look of an impact frame, made from the pixels of the moment it hits (impact.c captures them).
 *
 * Inputs, all w x h, 4 bytes a pixel in the surface's byte order (p->red_at: 0 = R G B A, 2 = B G R A):
 *   scene    the rendered frame (the stage, the fighters, the hit sparks), shrunk to the camera's size;
 *   att, vic the attacker and the victim drawn alone on a clear surface: their exact silhouettes.
 * Outputs (same size and order): a negative flash and two "ink" frames that differ only in their speed
 * lines, shown alternately so the lines boil.
 *
 * Ink frame, back to front:
 *   the stage reduced to a ghost (black, its lights in two dark greys; a KO turns it into a red glow);
 *   speed lines: one in so many directions around the impact point, a ray from a random radius outwards,
 *     thin near the impact and wide at the edges, denser on the side the victim is thrown to;
 *   the burst: a jagged star at the impact point, white core, accent ring, black edge, its size the
 *     combo's power; a KO adds cracks running out of it;
 *   the victim lit: white, its own dark lines kept black, mid tones dithered into the accent colour
 *     (a KO turns it into a black shape with an accent rim);
 *   the attacker in shadow: black, with a white rim on the side facing the impact and its brightest
 *     pixels (fists, blades, flames) in the accent colour.
 * The flash is that frame's negative with both fighters black.
 *
 * No engine calls and no libc: the same file is built into the game and into the host previews.
 */
#include "impact_art.h"

static inline unsigned hash32(unsigned x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
static inline float hashf(unsigned x) { return (float)(hash32(x) & 0xffffff) / 16777215.0f; }
static inline float clampf(float v, float a, float b) { return v < a ? a : (v > b ? b : v); }
static inline float absf(float v) { return v < 0 ? -v : v; }

/* atan2 in [-pi, pi], ~0.005 rad */
static float fast_atan2(float y, float x) {
    float ax = absf(x), ay = absf(y);
    if (ax < 1e-9f && ay < 1e-9f) return 0;
    float a = ax > ay ? ay / ax : ax / ay, s = a * a;
    float r = ((-0.0464964749f * s + 0.15931422f) * s - 0.327622764f) * s * a + a;
    if (ay > ax) r = 1.57079637f - r;
    if (x < 0) r = 3.14159274f - r;
    return y < 0 ? -r : r;
}

static const unsigned char k_bayer[16] = { 0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5 };

typedef struct { int w, h, R, B; } Img;

static inline int luma(const unsigned char *px, int R, int B) {
    return (px[R] * 77 + px[1] * 150 + px[B] * 29) >> 8;
}
static inline void put(unsigned char *o, const Img *m, int r, int g, int b) {
    o[m->R] = (unsigned char)r; o[1] = (unsigned char)g; o[m->B] = (unsigned char)b; o[3] = 255;
}
static inline int mask_at(const unsigned char *cut, int w, int h, int x, int y) {
    if (x < 0 || y < 0 || x >= w || y >= h) return 0;
    return cut[(y * w + x) * 4 + 3] > 40;
}
static inline int edge_of(const unsigned char *cut, int w, int h, int x, int y) {
    return !mask_at(cut, w, h, x - 1, y) || !mask_at(cut, w, h, x + 1, y) ||
           !mask_at(cut, w, h, x, y - 1) || !mask_at(cut, w, h, x, y + 1);
}

/* the jagged burst's radius in a direction: spikes of random length around a base circle */
static float burst_radius(const ImpactParams *p, float ang, float r0, int variant) {
    int spikes = 11 + (int)(p->power * 9);
    float u = (ang + 3.14159274f) / 6.28318548f * (float)spikes + (variant ? 0.5f : 0.0f) * 0.35f;
    int k = (int)u;
    float f = u - (float)k;
    float len = 0.65f + 0.75f * hashf(p->seed * 31u + (unsigned)(k % spikes) * 7919u);
    float tri = 1.0f - absf(f - 0.5f) * 2.0f;                  /* 0 at the valleys, 1 at the spike */
    return r0 * (0.48f + 0.52f * tri * len);
}

/* focus lines: thin rays from well outside the action to the frame's edge, wider as they go out,
   denser on the side the victim is thrown to (0 or 1 at a pixel, for one of the two variants) */
static int speed_line(const ImpactParams *p, float dx, float dy, float r, float ang, int variant) {
    const int bins = 300;
    float u = (ang + 3.14159274f) / 6.28318548f * (float)bins;
    int b = (int)u;
    if (b >= bins) b = bins - 1;
    unsigned h = hash32(p->seed ^ (unsigned)(b * 2654435761u) ^ (variant ? 0x9e3779b9u : 0));
    float rr = r > 1 ? r : 1;
    float toward = (dx * p->dirx + dy * p->diry) / rr;
    float chance = 0.16f + 0.10f * p->power + 0.16f * clampf(toward, 0, 1);
    if ((float)(h & 0xffff) / 65535.0f > chance) return 0;
    float start = (40.0f + (float)((h >> 16) % 110)) * (1.0f - 0.3f * p->power);
    if (r < start) return 0;
    float centre = 0.2f + 0.6f * (float)((h >> 8) & 0xff) / 255.0f;   /* where in its bin the ray runs */
    float half = 0.06f + 0.22f * clampf((r - start) / 160.0f, 0, 1);  /* half width, in bins: tapers in */
    float off = absf(u - (float)b - centre) * 6.28318548f / (float)bins * r;  /* px from the ray's axis */
    return off <= half * 6.28318548f / (float)bins * r || off < 0.5f;
}

/* a KO's cracks: seven jagged lines out of the burst. Each runs along its own direction and zigzags
   sideways between knots 14 px apart (straight between knots), so it stays one unbroken line. */
static int crack_at(const ImpactParams *p, float ang, float r) {
    for (int k = 0; k < 7; k++) {
        float base = hashf(p->seed + 101u * (unsigned)k) * 6.28318548f - 3.14159274f;
        float d = ang - base;
        if (d > 3.14159274f) d -= 6.28318548f;
        if (d < -3.14159274f) d += 6.28318548f;
        if (d > 0.6f || d < -0.6f) continue;
        float side = r * d;                                  /* px off the crack's direction */
        float u = r / 14.0f;
        int knot = (int)u;
        float f = u - (float)knot;
        float a = (hashf(p->seed + 977u * (unsigned)k + (unsigned)knot) - 0.5f) * 9.0f * (knot ? 1.0f : 0.2f);
        float b = (hashf(p->seed + 977u * (unsigned)k + (unsigned)knot + 1u) - 0.5f) * 9.0f;
        if (absf(side - (a + (b - a) * f)) < 0.9f) return 1;
    }
    return 0;
}

/* where an output pixel samples the capture: the close-up around (cx, cy) */
static inline int src_index(const ImpactParams *p, int x, int y, int *sx, int *sy) {
    float fx = p->cx + ((float)x + 0.5f - (float)p->w * 0.5f) / p->zoom;
    float fy = p->cy + ((float)y + 0.5f - (float)p->h * 0.5f) / p->zoom;
    int ix = (int)fx, iy = (int)fy;
    if (fx < 0 || fy < 0 || ix >= p->w || iy >= p->h) return -1;
    *sx = ix; *sy = iy;
    return (iy * p->w + ix) * 4;
}

static void ink_frame(const unsigned char *scene, const unsigned char *att, const unsigned char *vic,
                      const ImpactParams *p, const Img *m, unsigned char *out, int variant) {
    int ar = p->accent_r, ag = p->accent_g, ab = p->accent_b;
    float r0 = 17.0f + 30.0f * p->power;                       /* the burst's size, in output pixels */
    float diag = (float)(m->w + m->h);
    /* the impact point in the close-up */
    float ox = (p->ix - p->cx) * p->zoom + (float)m->w * 0.5f, oy = (p->iy - p->cy) * p->zoom + (float)m->h * 0.5f;
    for (int y = 0; y < m->h; y++)
        for (int x = 0; x < m->w; x++) {
            unsigned char *o = out + (y * m->w + x) * 4;
            int sx = 0, sy = 0, i = src_index(p, x, y, &sx, &sy);
            float dx = (float)x - ox, dy = (float)y - oy;
            float r = __builtin_sqrtf(dx * dx + dy * dy), ang = fast_atan2(dy, dx);
            int inA = i >= 0 && att[i + 3] > 40, inV = i >= 0 && vic[i + 3] > 40;
            int bay = k_bayer[(sy & 3) * 4 + (sx & 3)];

            /* the attacker in front: black, rim lit towards the impact, its brightest pixels in the accent */
            if (inA) {
                int l = luma(att + i, m->R, m->B);
                /* a white outline all round (black on black would vanish), two pixels deep on the side
                   facing the impact: the rim light of the blow */
                if (edge_of(att, m->w, m->h, sx, sy)) { put(o, m, 255, 255, 255); continue; }
                {
                    float nx = (float)(mask_at(att, m->w, m->h, sx - 2, sy) - mask_at(att, m->w, m->h, sx + 2, sy));
                    float ny = (float)(mask_at(att, m->w, m->h, sx, sy - 2) - mask_at(att, m->w, m->h, sx, sy + 2));
                    if ((nx != 0 || ny != 0) && -(nx * dx + ny * dy) > 0) { put(o, m, 255, 255, 255); continue; }
                }
                if (p->ko) {                                   /* KO: the winner stands white, inked */
                    if (l < 60) put(o, m, 0, 0, 0); else put(o, m, 255, 255, 255);
                    continue;
                }
                /* only the striking limb glows: bright pixels close to the impact */
                if (l > 190 && r < 26.0f + 30.0f * p->power) put(o, m, ar, ag, ab); else put(o, m, 0, 0, 0);
                continue;
            }
            /* the victim: lit white with its own ink, or (KO) a black shape with an accent rim */
            if (inV) {
                int l = luma(vic + i, m->R, m->B);
                if (p->ko) {
                    if (edge_of(vic, m->w, m->h, sx, sy)) put(o, m, ar, ag, ab); else put(o, m, 0, 0, 0);
                    continue;
                }
                if (edge_of(vic, m->w, m->h, sx, sy) || l < 52) { put(o, m, 0, 0, 0); continue; }
                if (l > 118) { put(o, m, 255, 255, 255); continue; }
                if ((float)bay / 16.0f < (float)(l - 52) / 66.0f) put(o, m, 255, 255, 255);
                else put(o, m, ar, ag, ab);
                continue;
            }
            /* the burst (behind the fighters) */
            float rb = burst_radius(p, ang, r0, variant);
            if (r < rb) {
                if (r < rb * 0.55f) put(o, m, 255, 255, 255);
                else if (r > rb - 2.0f) put(o, m, 0, 0, 0);
                else put(o, m, ar, ag, ab);
                continue;
            }
            if (p->ko && r < diag * 0.6f && crack_at(p, ang, r)) { put(o, m, 255, 255, 255); continue; }
            /* the stage's ghost, then the focus lines over it */
            int g = 0;
            if (scene && i >= 0) {
                int l = luma(scene + i, m->R, m->B);
                g = l > 175 ? 44 : (l > 112 ? 20 : 0);
            }
            int cr = g, cg = g, cb = g;
            if (p->ko) {                                        /* red glow fading out from the impact */
                float k = clampf(1.0f - r / (diag * 0.42f), 0, 1);
                cr = (int)(170 * k * k) + g / 2; cg = g / 4; cb = g / 4;
            }
            if (speed_line(p, dx, dy, r, ang, variant)) { cr = 255; cg = 255; cb = 255; }
            put(o, m, cr, cg, cb);
        }
}

static void flash_frame(const unsigned char *ink, const unsigned char *att, const unsigned char *vic,
                        const ImpactParams *p, const Img *m, unsigned char *out) {
    for (int y = 0; y < m->h; y++)
        for (int x = 0; x < m->w; x++) {
            int k = (y * m->w + x) * 4, sx, sy, i = src_index(p, x, y, &sx, &sy);
            if (i >= 0 && (att[i + 3] > 40 || vic[i + 3] > 40)) { out[k] = out[k + 1] = out[k + 2] = 0; out[k + 3] = 255; continue; }
            out[k] = (unsigned char)(255 - ink[k]);
            out[k + 1] = (unsigned char)(255 - ink[k + 1]);
            out[k + 2] = (unsigned char)(255 - ink[k + 2]);
            out[k + 3] = 255;
        }
}

int impact_compose(const unsigned char *scene, const unsigned char *att, const unsigned char *vic,
                   const ImpactParams *p, unsigned char *flash, unsigned char *ink_a, unsigned char *ink_b) {
    if (!att || !vic || !flash || !ink_a || !ink_b || !p) return 0;
    if (p->w < 8 || p->h < 8 || p->w > 2048 || p->h > 2048) return 0;
    ImpactParams q = *p;
    if (!(q.zoom >= 1 && q.zoom <= 4)) q.zoom = 1;
    float hw = (float)q.w * 0.5f / q.zoom, hh = (float)q.h * 0.5f / q.zoom;   /* keep the close-up inside */
    q.cx = clampf(q.cx == q.cx ? q.cx : q.ix, hw, (float)q.w - hw);
    q.cy = clampf(q.cy == q.cy ? q.cy : q.iy, hh, (float)q.h - hh);
    Img m = { q.w, q.h, q.red_at == 2 ? 2 : 0, q.red_at == 2 ? 0 : 2 };
    ink_frame(scene, att, vic, &q, &m, ink_a, 0);
    ink_frame(scene, att, vic, &q, &m, ink_b, 1);
    flash_frame(ink_a, att, vic, &q, &m, flash);
    return 1;
}
