#pragma once
/* impact_art.c: the impact frame's pixels (no engine calls; built for the game and for host previews) */

typedef struct {
    int w, h;                  /* image size (the camera's view, shrunk to at most 640 x 360) */
    float ix, iy;              /* impact point, in pixels */
    float dirx, diry;          /* unit direction the blow throws the victim (y down) */
    int accent_r, accent_g, accent_b;
    float power;               /* 0..1: combo length and damage */
    int ko;                    /* the finisher knocked the victim out */
    int hits;                  /* combo length */
    unsigned seed;             /* per impact: the speed lines and the burst's spikes */
    int red_at;                /* byte of red in a pixel: 0 (RGBA) or 2 (BGRA) */
    float zoom;                /* the close-up: output pixels per captured pixel (>= 1) */
    float cx, cy;              /* captured pixel at the middle of the close-up */
} ImpactParams;

/* scene may be 0 (no capture of the stage): the background is then black / the KO glow.
   Returns 0 when the arguments are unusable (nothing written). */
int impact_compose(const unsigned char *scene, const unsigned char *att, const unsigned char *vic,
                   const ImpactParams *p, unsigned char *flash, unsigned char *ink_a, unsigned char *ink_b);
