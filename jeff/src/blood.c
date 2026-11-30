/*
 * Blood on every hit that lands (local fights).
 *
 * combat_subtract (combat.c) runs at the moment an accepted hit takes HP off a fighter; it calls
 * blood_hit with the victim's controller and the damage. The droplets live in one pool here and are
 * simulated and drawn by the match controller's Draw End event (o_control_game has no Draw events of
 * its own; build/droidpatch.py adds Draw End -> blood_draw), i.e. after every fighter and effect.
 *
 * Every fight has the fighters' controllers (o_player_control), not every mode has o_control_game, so
 * the controllers carry the same Draw End: the match controller draws when there is one, otherwise
 * the first controller does; everyone else returns at once (one simulation step per frame).
 *
 * Pixel-art scale (the fighters are 64 px sprites): droplets are 1-3 px, sprayed away from the
 * attacker in a cone, more and faster on heavier hits (damage relative to max HP). They fly under
 * gravity with a little air drag, fast ones leave a short streak, and on reaching the floor (the
 * victim's feet line) they splat into a flat stain that darkens and fades. A fine mist hangs for a
 * moment at the wound; heavy hits add a few heavier gobs.
 *
 * Purely visual and offline only: nothing here touches the match, and online it does nothing at all.
 */
#include "fight.h"

#define N_DROP 640
#define OBJ_CONTROL_GAME 28
#define OBJ_PLAYER_CONTROL 431
enum { DR_SPRAY, DR_MIST, DR_GOB, DR_STAIN };
typedef struct {
    float x, y, vx, vy, floor_y, w;
    short t, life;
    unsigned char on, kind, size, tone;
} Drop;

static Drop g_drop[N_DROP];
static int g_drop_head;
static int g_blood_room = -1000;
static unsigned g_brng = 0x6b8b4567u;

static unsigned brnd(void) { g_brng ^= g_brng << 13; g_brng ^= g_brng >> 17; g_brng ^= g_brng << 5; return g_brng; }
static float bfrand(float a, float b) { return a + (b - a) * (float)(brnd() & 0xffff) / 65535.0f; }
static float bclamp(float v, float a, float b) { return v < a ? a : (v > b ? b : v); }
static float bsin(float x) {                          /* small bounded sine, |x| < ~4 */
    while (x > 3.14159265f) x -= 6.2831853f;
    while (x < -3.14159265f) x += 6.2831853f;
    float x2 = x * x;
    return x * (1 - x2 / 6 * (1 - x2 / 20 * (1 - x2 / 42)));
}
static float bcos(float x) { return bsin(x + 1.5707963f); }
static bool bfinite(float v) { return v == v && v < 1e7f && v > -1e7f; }

static Drop *drop_new(int kind) {
    Drop *d = &g_drop[g_drop_head];
    g_drop_head = (g_drop_head + 1) % N_DROP;
    *d = (Drop){0};
    d->on = 1; d->kind = (unsigned char)kind;
    return d;
}

/* the attacker: the nearest fighter of another team (the hit came from that side) */
static int attacker_side(CInstance *victim, CInstance *controller, float vx) {
    double team = fight_get(controller, &g_VAR_plr_team);
    RValue n = rv_undef(), a = rv_real(OBJ_PARENT_FIGHTER);
    F_InstanceNumber(&n, victim, victim, 1, &a);
    int cnt = (int)rv_num(&n);
    rv_free(&n);
    float best = 1e9f; int side = 0;
    for (int i = 0; i < cnt && i < 16; i++) {
        RValue id = rv_undef(), fa[2] = { rv_real(OBJ_PARENT_FIGHTER), rv_real(i) };
        F_InstanceFind(&id, victim, victim, 2, fa);
        CInstance *c = fight_instance(&id);
        rv_free(&id);
        if (!c || c == victim) continue;
        CInstance *pc = fight_parent(c);
        if (pc && fight_get(pc, &g_VAR_plr_team) == team) continue;
        float cx = (float)fight_builtin(c, &g_VAR_x), dx = vx - cx, ad = dx < 0 ? -dx : dx;
        if (ad < best) { best = ad; side = dx >= 0 ? 1 : -1; }
    }
    return side;
}

void blood_hit(const RValue *victim_ref, double damage) {
    if (online_mode() || !(damage > 0) || damage > 1e12) return;
    CInstance *controller = fight_instance(victim_ref);
    if (!controller) return;
    CInstance *f = fight_instance(var_slot_r(controller, g_VAR_plr_child.id));
    if (!f) return;
    float x = (float)fight_builtin(f, &g_VAR_x), y = (float)fight_builtin(f, &g_VAR_y);
    if (!bfinite(x) || !bfinite(y)) return;
    /* spray away from whoever hit them; if nobody is near, opposite their facing */
    int dir = attacker_side(f, controller, x);
    if (!dir) dir = fight_builtin(f, &g_VAR_image_xscale) < 0 ? 1 : -1;
    double maxhp = fight_get(controller, &g_VAR_plr_maxhp);
    float frac = maxhp > 0 && maxhp < 1e12 ? (float)(damage / maxhp) : 0.03f;
    float heavy = bclamp(frac * 12, 0, 1);              /* ~8 % of the bar or more = a heavy hit */
    int n = 4 + (int)(heavy * 40);                      /* a poison tick spits a few, a heavy blow sprays */
    float cy = y - bfrand(20, 32), cx = x + dir * bfrand(1, 5);
    for (int i = 0; i < n; i++) {                        /* the spray: a cone, mostly away and up */
        Drop *d = drop_new(DR_SPRAY);
        float a = bfrand(-0.35f, 1.15f), sp = bfrand(1.2f, 3.6f + 2.6f * heavy);
        d->x = cx + bfrand(-2, 2); d->y = cy + bfrand(-5, 5);
        d->vx = dir * sp * bcos(a); d->vy = -sp * bsin(a);
        d->floor_y = y + bfrand(-1, 3);
        d->size = (brnd() % 4 == 0) ? 2 : 1;
        d->tone = (unsigned char)(brnd() % 3);
        d->life = 400;
    }
    for (int i = 0; i < 3 + (int)(heavy * 8); i++) {    /* mist at the wound */
        Drop *d = drop_new(DR_MIST);
        d->x = cx + bfrand(-3, 3); d->y = cy + bfrand(-4, 4);
        d->vx = dir * bfrand(0.2f, 1.2f); d->vy = -bfrand(0, 0.6f);
        d->size = (unsigned char)(1 + brnd() % 2);
        d->life = (short)(10 + brnd() % 8);
    }
    for (int i = 0; i < (int)(heavy * 4); i++) {        /* heavy hits: a few gobs */
        Drop *d = drop_new(DR_GOB);
        d->x = cx; d->y = cy + bfrand(-3, 3);
        d->vx = dir * bfrand(0.6f, 2.2f); d->vy = -bfrand(0.5f, 2.4f);
        d->floor_y = y + bfrand(0, 3);
        d->size = 3; d->tone = 2; d->life = 400;
    }
}

static int blood_colour(const Drop *d, float *alpha) {
    int r, g, b;
    if (d->kind == DR_STAIN) {                           /* drying: darker and browner as it fades */
        float u = bclamp((float)d->t / d->life, 0, 1);
        r = (int)(104 - 30 * u); g = (int)(10 + 4 * u); b = (int)(12 + 2 * u);
        *alpha = 0.85f * (1 - u * u);
    } else if (d->kind == DR_MIST) {
        float u = bclamp((float)d->t / d->life, 0, 1);
        r = 196; g = 34; b = 36;
        *alpha = 0.42f * (1 - u) * (1 - u);
    } else {                                             /* fresh: bright arterial red, darkening in the air */
        static const unsigned char base[3][3] = { { 186, 18, 24 }, { 160, 12, 18 }, { 132, 8, 12 } };
        float u = bclamp(d->t / 40.0f, 0, 1);
        r = (int)(base[d->tone][0] - 30 * u); g = base[d->tone][1]; b = base[d->tone][2];
        *alpha = 1;
    }
    return r | (g << 8) | (b << 16);                    /* GameMaker colours are BGR */
}

static void blood_step(void) {
    for (int i = 0; i < N_DROP; i++) {
        Drop *d = &g_drop[i];
        if (!d->on) continue;
        if (++d->t >= d->life) { d->on = 0; continue; }
        if (d->kind == DR_STAIN) continue;
        if (d->kind == DR_MIST) { d->x += d->vx; d->y += d->vy; d->vx *= 0.9f; d->vy = d->vy * 0.9f + 0.02f; continue; }
        d->vy += d->kind == DR_GOB ? 0.24f : 0.2f;
        d->vx *= 0.985f; d->vy *= 0.995f;
        d->x += d->vx; d->y += d->vy;
        if (!bfinite(d->x) || !bfinite(d->y)) { d->on = 0; continue; }
        if (d->vy > 0 && d->y >= d->floor_y) {           /* splat: a flat stain, smeared along the motion */
            float sp = d->vx < 0 ? -d->vx : d->vx;
            d->kind = DR_STAIN;
            d->y = d->floor_y;
            d->w = d->size + 1 + bclamp(sp * 1.2f, 0, 4);
            d->x -= d->vx > 0 ? 0 : d->w - d->size;
            d->t = 0; d->life = (short)(150 + brnd() % 90);
        }
    }
}

static int count_of(CInstance *s, int obj) {
    RValue n = rv_undef(), a = rv_real(obj);
    F_InstanceNumber(&n, s, s, 1, &a);
    int c = (int)rv_num(&n);
    rv_free(&n);
    return c;
}

static CInstance *first_of(CInstance *s, int obj) {
    RValue id = rv_undef(), a[2] = { rv_real(obj), rv_real(0) };
    F_InstanceFind(&id, s, s, 2, a);
    CInstance *c = fight_instance(&id);
    rv_free(&id);
    return c;
}

/* Draw End of the match controller (o_control_game) and of the fighters' controllers */
void blood_draw(CInstance *s, CInstance *o) {
    (void)o;
    if (online_mode()) { if (g_blood_room != -1000) { for (int i = 0; i < N_DROP; i++) g_drop[i].on = 0; g_blood_room = -1000; } return; }
    if ((int)fight_builtin(s, &g_VAR_object_index) != OBJ_CONTROL_GAME &&
        (count_of(s, OBJ_CONTROL_GAME) > 0 || first_of(s, OBJ_PLAYER_CONTROL) != s)) return;
    RValue room = rv_undef();
    GV_Room(s, ARRAY_INDEX_NONE, &room);
    int kind = room.kind & KIND_MASK;                    /* this runner hands rooms out as typed refs */
    int rm = kind == VALUE_REF ? room.v32 :
             (kind == VALUE_REAL || kind == VALUE_INT32 || kind == VALUE_INT64 || kind == VALUE_BOOL) ? (int)rv_num(&room) : -1;
    rv_free(&room);
    if (rm != g_blood_room) {                            /* a new fight: start clean */
        for (int i = 0; i < N_DROP; i++) g_drop[i].on = 0;
        g_blood_room = rm;
    }
    if (!(g_pGlobal && fight_get(g_pGlobal, &g_VAR_game_freeze) > 0.5)) blood_step();   /* paused: hold still */
    int drawn = 0;
    for (int pass = 0; pass < 2; pass++)                 /* stains under the flying drops */
        for (int i = 0; i < N_DROP; i++) {
            Drop *d = &g_drop[i];
            if (!d->on || (d->kind == DR_STAIN) != (pass == 0)) continue;
            float al;
            int col = blood_colour(d, &al);
            if (al <= 0.02f) continue;
            YYGML_draw_set_colour(col);
            YYGML_draw_set_alpha(al);
            float sz = d->size;
            if (d->kind == DR_STAIN) {
                YYGML_draw_rectangle(d->x, d->y - 1, d->x + d->w - 1, d->y - 1, false);
            } else if (d->kind == DR_MIST) {
                float g = sz + d->t * 0.12f;
                YYGML_draw_rectangle(d->x - g * 0.5f, d->y - g * 0.5f, d->x + g * 0.5f, d->y + g * 0.5f, false);
            } else {
                YYGML_draw_rectangle(d->x, d->y, d->x + sz - 1, d->y + sz - 1, false);
                float sp2 = d->vx * d->vx + d->vy * d->vy;
                if (sp2 > 6.0f) {                        /* fast: a trailing pixel (a motion streak) */
                    YYGML_draw_set_alpha(0.55f);
                    float tx = d->x - d->vx * 0.6f, ty = d->y - d->vy * 0.6f;
                    YYGML_draw_rectangle(tx, ty, tx + sz - 1, ty + sz - 1, false);
                }
            }
            drawn++;
        }
    if (drawn) { YYGML_draw_set_colour(0xFFFFFF); YYGML_draw_set_alpha(1); }
}
