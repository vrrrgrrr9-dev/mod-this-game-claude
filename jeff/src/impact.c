/*
 * Impact frames: the blow that finishes a full combo freezes into a stylized picture of that very moment.
 *
 * WHEN (local fights, the Cheats panel's Impact Frames switch on). Every hit that lands goes through
 * scr_collision_hitmask (combat_collision wraps it and tells us the hitbox and the victim) and, when it takes
 * HP, through combat_subtract. A combo is a run of hits by one attacker on one victim, each landing while the
 * victim still reels from the one before (hurt, airborne or down; under 1.25 s apart). The stock combos are
 * plain hits closed by a knockdown (scr_combos_erbitobkr: knock false, false, true), so a FINISHER is a hit
 * that knocks down or launches (can_knock, vforce <= -6 or |hforce| >= 9) as the third or later hit of a run,
 * or a KO that ends a run of two or more. Every finisher gets its impact frame (one at a time).
 *
 * HOW (Draw GUI End of o_control_game, or of the first o_player_control where there is no match controller):
 *   the hit's frame: a white flash covers the screen and application_surface is switched on - this game draws
 *     straight to the screen (o_init turns the surface off), so the next frame has to be kept to be read;
 *   the next frame: that frame is copied, shrunk to the camera's size (at most 640 x 360), and the attacker
 *     and the victim are drawn again on their own (their own Draw events, through the camera) for their
 *     exact silhouettes; application_surface goes back to how it was. impact_art.c turns the three pictures
 *     into a negative and two "ink" frames: a close-up on the impact (1.7-2.3x), focus lines thrown the way
 *     the victim flies, a burst in the attacker's hit colour, the victim lit and the attacker in shadow, and
 *     for a KO a red glow and cracks;
 *   then it plays over everything, HUD included: the negative for two frames, the ink frames alternating
 *     (the lines boil) with a slow push in and a dying shake, the combo's hit count in the corner, and a zoom
 *     back out into the fight as it fades. The fight goes on underneath - the game paces everything by delta
 *     time and has no safe global pause - so the picture is what holds the moment.
 * Online or switched off nothing is tracked or drawn. A lost surface, a room change or a failed step cancels
 * it, always putting application_surface back the way it was.
 */
#include "fight.h"
#include "impact_art.h"

void *memcpy(void *d, const void *s, size_t n);   /* libc.c */

enum { EV_DRAW = 8, BUFFER_FIXED = 0 };
enum { SND_SUSPENSE = 13, SND_STRONG_1 = 162, SND_STRONG_2 = 163, SND_KO = 464 };
enum { IMP_IDLE, IMP_ARMED, IMP_CAPTURE, IMP_SHOWING };
enum { FADE_FRAMES = 7, N_STREAK = 8, STREAK_GAP = 75 };
#define MAX_W 640
#define MAX_H 360

extern unsigned g_mod_frames;                /* hooks.c: one per frame (RunnerJNILib.Process) */

typedef struct { int victim, attacker, hits; unsigned frame; double dmg; } Streak;
static Streak g_streak[N_STREAK];

/* the hit scr_collision_hitmask is resolving (combat_collision sets it around the stock routine) */
static CInstance *g_cur_hitbox, *g_cur_fighter;
static bool g_cur_reeling;

typedef struct {
    int state, t, dur, room;
    int att_id, vic_id;                      /* the fighters (instance ids) */
    float rx, ry;                            /* impact point, room coordinates */
    float dirx, diry;
    int accent;                              /* BGR */
    float power;
    bool ko;
    int hits;
    unsigned seed;
    bool we_enabled;                         /* we switched application_surface on */
    int w, h;                                /* the capture */
    float zoom, cx, cy;                      /* the close-up, in captured pixels */
    unsigned rng;
} Impact;
static Impact g_imp;

static RValue g_surf[3];                     /* captures, then the frames: scene->negative, att->ink A, vic->ink B */
static RValue g_buf[6];                      /* scene, att, vic | negative, ink A, ink B */
static int g_sw, g_sh, g_bw, g_bh;           /* their sizes */
static bool g_handles_ready;                 /* the handles above start undefined, never 0 (a real id) */
static int g_red_at = -1, g_bottom_up = -1;  /* how a surface's pixels come out of a buffer, measured once */
static unsigned char g_row[MAX_W * 4];

/* ---- engine helpers ------------------------------------------------------------------------------ */
typedef void (*GmlFn)(RValue *, CInstance *, CInstance *, int, RValue *);

static RValue gml(GmlFn fn, CInstance *s, int n, RValue *a) {
    RValue r = rv_undef();
    fn(&r, s, s, n, a);
    return r;
}
static double gml_num(GmlFn fn, CInstance *s, int n, RValue *a, double fallback) {
    RValue r = gml(fn, s, n, a);
    unsigned k = r.kind & KIND_MASK;
    double v = k == VALUE_REF ? (double)r.v32 :
               (k == VALUE_REAL || k == VALUE_INT32 || k == VALUE_INT64 || k == VALUE_BOOL) ? rv_num(&r) : fallback;
    rv_free(&r);
    return v == v ? v : fallback;
}
static bool rv_set(const RValue *v) {
    unsigned k = v->kind & KIND_MASK;
    return k == VALUE_REF || k == VALUE_REAL || k == VALUE_INT32 || k == VALUE_INT64;
}
static bool surf_ok(CInstance *s, RValue *sf) {
    if (!rv_set(sf)) return false;
    return gml_num(F_SurfaceExists, s, 1, sf, 0) > 0.5;
}
static void surf_free(CInstance *s, RValue *sf) {
    if (surf_ok(s, sf)) { RValue r = gml(F_SurfaceFree, s, 1, sf); rv_free(&r); }
    *sf = rv_undef();
}
static void buf_free(CInstance *s, RValue *b) {
    if (rv_set(b)) { RValue r = gml(F_BufferDelete, s, 1, b); rv_free(&r); }
    *b = rv_undef();
}
static unsigned char *buf_ptr(CInstance *s, RValue *b) {
    RValue r = gml(F_BufferGetAddress, s, 1, b);
    unsigned k = r.kind & KIND_MASK;
    unsigned char *p = k == VALUE_PTR ? (unsigned char *)r.ptr :
                       k == VALUE_INT64 ? (unsigned char *)(uintptr_t)r.v64 : 0;
    rv_free(&r);
    return p;
}
static bool buf_from_surface(CInstance *s, RValue *b, RValue *sf) {
    RValue a[3] = { *b, *sf, rv_real(0) };
    RValue r = gml(F_BufferGetSurface, s, 3, a);
    rv_free(&r);
    return true;
}
static void buf_to_surface(CInstance *s, RValue *b, RValue *sf) {
    RValue a[3] = { *b, *sf, rv_real(0) };
    RValue r = gml(F_BufferSetSurface, s, 3, a);
    rv_free(&r);
}
static bool target(CInstance *s, RValue *sf) {
    RValue r = gml(F_SurfaceSetTarget, s, 1, sf);
    bool ok = rv_num(&r) > 0.5 || (r.kind & KIND_MASK) == VALUE_UNDEFINED;
    rv_free(&r);
    return ok;
}
static void untarget(CInstance *s) { RValue r = gml(F_SurfaceResetTarget, s, 0, 0); rv_free(&r); }
static void clear_to(CInstance *s, int colour, double alpha) {
    RValue a[2] = { rv_real(colour), rv_real(alpha) };
    RValue r = gml(F_DrawClearAlpha, s, 2, a);
    rv_free(&r);
}
static void gpu_push(CInstance *s) { RValue r = gml(F_GPUPushState, s, 0, 0); rv_free(&r); }
static void gpu_pop(CInstance *s) { RValue r = gml(F_GPUPopState, s, 0, 0); rv_free(&r); }
static void texfilter(CInstance *s, bool on) { RValue a = rv_bool(on), r = gml(F_GPUSetTexFilter, s, 1, &a); rv_free(&r); }
static void app_surface(CInstance *s, bool on) { RValue a = rv_bool(on), r = gml(F_AppSurfaceEnable, s, 1, &a); rv_free(&r); }

static double legacy0(CInstance *s, YYVAR *f) {
    RValue r = rv_undef();
    YYGML_CallLegacyFunction(s, s, &r, 0, f->id, 0);
    double v = rv_num(&r);
    rv_free(&r);
    return v;
}

static int room_of(CInstance *s) {
    RValue room = rv_undef();
    GV_Room(s, ARRAY_INDEX_NONE, &room);
    int k = room.kind & KIND_MASK;
    int rm = k == VALUE_REF ? room.v32 : (k == VALUE_REAL || k == VALUE_INT32 || k == VALUE_INT64) ? (int)rv_num(&room) : -1;
    rv_free(&room);
    return rm;
}

static unsigned imp_rand(void) {
    g_imp.rng ^= g_imp.rng << 13; g_imp.rng ^= g_imp.rng >> 17; g_imp.rng ^= g_imp.rng << 5;
    return g_imp.rng;
}
static float clampf(float v, float a, float b) { return v < a ? a : (v > b ? b : v); }
static bool finitef(float v) { return v == v && v < 1e7f && v > -1e7f; }

/* ---- the combo: which hits finish one ------------------------------------------------------------- */
void impact_hit_begin(CInstance *hitbox, CInstance *victim_fighter) {
    g_cur_hitbox = hitbox;
    g_cur_fighter = victim_fighter;
    CInstance *v = fight_parent(victim_fighter);
    g_cur_reeling = v && (fight_get(v, &g_VAR_is_hurt) > 0.5 || fight_get(v, &g_VAR_is_onair) > 0.5 ||
                          fight_get(v, &g_VAR_is_fallen) > 0.5);
}

void impact_hit_end(void) {
    g_cur_hitbox = 0;
    g_cur_fighter = 0;
    g_cur_reeling = false;
}
CInstance *impact_current_hitbox(void) { return g_cur_hitbox; }
CInstance *impact_current_victim(void) { return g_cur_fighter; }

static Streak *streak_for(int victim) {
    Streak *oldest = &g_streak[0];
    for (int i = 0; i < N_STREAK; i++) {
        if (g_streak[i].victim == victim) return &g_streak[i];
        if (g_streak[i].frame < oldest->frame) oldest = &g_streak[i];
    }
    *oldest = (Streak){ .victim = victim };
    return oldest;
}

static int accent_of(CInstance *hitbox) {
    double c = hitbox ? fight_get(hitbox, &g_VAR_hit_color) : -1;
    if (c > 0 && c < 16777216) {
        int bgr = (int)c, r = bgr & 255, g = (bgr >> 8) & 255, b = (bgr >> 16) & 255;
        int mx = r > g ? (r > b ? r : b) : (g > b ? g : b), mn = r < g ? (r < b ? r : b) : (g < b ? g : b);
        if (mx - mn >= 70) {                         /* a real colour: brighten it to full */
            r = r * 255 / mx; g = g * 255 / mx; b = b * 255 / mx;
            return r | (g << 8) | (b << 16);
        }
    }
    return 220 | (24 << 8) | (40 << 16);             /* crimson */
}

static void trigger(CInstance *hitbox, CInstance *att_ctrl, CInstance *vic_ctrl, const Streak *st, bool ko) {
    CInstance *af = fight_instance(var_slot_r(att_ctrl, g_VAR_plr_child.id));
    CInstance *vf = g_cur_fighter;
    if (!af || !vf) return;
    float vx = (float)fight_builtin(vf, &g_VAR_x), vy = (float)fight_builtin(vf, &g_VAR_y);
    float ax = (float)fight_builtin(af, &g_VAR_x);
    float hx = hitbox ? (float)fight_builtin(hitbox, &g_VAR_x) : vx, hy = hitbox ? (float)fight_builtin(hitbox, &g_VAR_y) : vy - 28;
    if (!finitef(vx) || !finitef(vy) || !finitef(ax)) return;
    if (!finitef(hx) || !finitef(hy) || hx - vx > 80 || vx - hx > 80 || hy - vy > 40 || vy - hy > 120) { hx = vx; hy = vy - 28; }
    double vf_force = hitbox ? fight_get(hitbox, &g_VAR_vforce) : 0, hf = hitbox ? fight_get(hitbox, &g_VAR_hforce) : 0;
    float dx = vx > ax ? 1.0f : (vx < ax ? -1.0f : (hf < 0 ? -1.0f : 1.0f)), dy = vf_force < -3 ? -0.75f : 0.0f;
    float n = __builtin_sqrtf(dx * dx + dy * dy);
    double maxhp = fight_get(vic_ctrl, &g_VAR_plr_maxhp);
    float frac = maxhp > 0 && maxhp < 1e12 ? (float)(st->dmg / maxhp) : 0.1f;
    g_imp = (Impact){0};
    g_imp.state = IMP_ARMED;
    g_imp.att_id = (int)fight_builtin(af, &g_VAR_id);
    g_imp.vic_id = (int)fight_builtin(vf, &g_VAR_id);
    g_imp.rx = hx; g_imp.ry = hy;
    g_imp.dirx = dx / n; g_imp.diry = dy / n;
    g_imp.accent = accent_of(hitbox);
    g_imp.ko = ko;
    g_imp.hits = st->hits;
    g_imp.power = ko ? 1.0f : clampf(0.3f + 0.08f * (float)(st->hits - 3) + frac * 2.2f, 0.25f, 1.0f);
    g_imp.dur = (int)(18 + 12 * g_imp.power) + (ko ? 14 : 0);
    g_imp.seed = 0x9e3779b9u * (g_mod_frames + 1) ^ (unsigned)g_imp.vic_id * 2654435761u;
    g_imp.rng = g_imp.seed | 1;
    g_imp.room = room_of(vf);
}

/* combat_subtract: a hit that took HP from the victim (its controller) */
void impact_hit_landed(CInstance *vic_ctrl, double damage, bool ko) {
    if (!vic_ctrl || !(damage > 0) || damage > 1e12 || !g_cur_hitbox || !local_fx_enabled(FX_IMPACT_OFF)) return;
    CInstance *hb = g_cur_hitbox;
    CInstance *att = fight_instance(var_slot_r(hb, g_VAR_obj_parent.id));
    if (!att || att == vic_ctrl) return;
    int vid = (int)fight_builtin(vic_ctrl, &g_VAR_id), aid = (int)fight_builtin(att, &g_VAR_id);
    Streak *st = streak_for(vid);
    bool more = st->hits > 0 && st->attacker == aid && g_cur_reeling && g_mod_frames - st->frame <= STREAK_GAP;
    st->hits = more ? st->hits + 1 : 1;
    st->dmg = more ? st->dmg + damage : damage;
    st->attacker = aid;
    st->frame = g_mod_frames;
    bool knock = fight_get(hb, &g_VAR_can_knock) > 0.5;
    double vforce = fight_get(hb, &g_VAR_vforce), hforce = fight_get(hb, &g_VAR_hforce);
    bool launch = vforce <= -6 || hforce >= 9 || hforce <= -9;
    if ((st->hits >= 3 && (knock || launch || ko)) || (ko && st->hits >= 2)) {
        if (g_imp.state == IMP_IDLE) trigger(hb, att, vic_ctrl, st, ko);
        st->hits = 0;                                   /* the next run starts fresh */
    }
}

/* ---- capture -------------------------------------------------------------------------------------- */
static bool ensure(CInstance *s, int w, int h) {
    if (!g_handles_ready) {
        for (int i = 0; i < 3; i++) g_surf[i] = rv_undef();
        for (int i = 0; i < 6; i++) g_buf[i] = rv_undef();
        g_handles_ready = true;
    }
    if (w != g_sw || h != g_sh) {
        for (int i = 0; i < 3; i++) surf_free(s, &g_surf[i]);
        g_sw = w; g_sh = h;
    }
    for (int i = 0; i < 3; i++)
        if (!surf_ok(s, &g_surf[i])) {
            RValue a[2] = { rv_real(w), rv_real(h) };
            g_surf[i] = gml(F_SurfaceCreate, s, 2, a);
            if (!surf_ok(s, &g_surf[i])) return false;
        }
    if (w != g_bw || h != g_bh) {
        for (int i = 0; i < 6; i++) buf_free(s, &g_buf[i]);
        g_bw = w; g_bh = h;
    }
    for (int i = 0; i < 6; i++)
        if (!rv_set(&g_buf[i])) {
            RValue a[3] = { rv_real((double)w * h * 4), rv_real(BUFFER_FIXED), rv_real(1) };
            g_buf[i] = gml(F_BufferCreate, s, 3, a);
            if (!rv_set(&g_buf[i]) || !buf_ptr(s, &g_buf[i])) return false;
        }
    return true;
}

/* which byte is red and whether rows come out bottom first: a red top row on a black surface */
static void calibrate(CInstance *s) {
    if (g_red_at >= 0) return;
    if (!target(s, &g_surf[0])) return;
    clear_to(s, 0, 1);
    YYGML_draw_set_colour(255);
    YYGML_draw_set_alpha(1);
    YYGML_draw_rectangle(0, 0, (float)g_sw, 0.5f, false);
    YYGML_draw_set_colour(0xffffff);
    untarget(s);
    buf_from_surface(s, &g_buf[0], &g_surf[0]);
    unsigned char *p = buf_ptr(s, &g_buf[0]);
    if (!p) return;
    unsigned char *top = p, *bottom = p + (size_t)(g_sh - 1) * g_sw * 4;
    int top_red = top[0] > 200 || top[2] > 200, bottom_red = bottom[0] > 200 || bottom[2] > 200;
    unsigned char *row = top_red ? top : bottom;
    g_red_at = row[2] > 200 && row[0] < 60 ? 2 : 0;
    g_bottom_up = bottom_red && !top_red;
}

static void flip_rows(unsigned char *p, int w, int h) {
    size_t n = (size_t)w * 4;
    for (int y = 0; y < h / 2; y++) {
        unsigned char *a = p + (size_t)y * n, *b = p + (size_t)(h - 1 - y) * n;
        memcpy(g_row, a, n); memcpy(a, b, n); memcpy(b, g_row, n);
    }
}

static bool capture(CInstance *s) {
    RValue view = rv_real(0);
    RValue cam = gml(F_ViewGetCamera, s, 1, &view);
    double camx = gml_num(F_CameraGetViewX, s, 1, &cam, 0), camy = gml_num(F_CameraGetViewY, s, 1, &cam, 0);
    double camw = gml_num(F_CameraGetViewWidth, s, 1, &cam, 0), camh = gml_num(F_CameraGetViewHeight, s, 1, &cam, 0);
    if (!(camw >= 32 && camh >= 32 && camw < 20000 && camh < 20000)) { rv_free(&cam); return false; }
    double f = 1;
    if (camw * f > MAX_W) f = MAX_W / camw;
    if (camh * f > MAX_H) f = MAX_H / camh;
    int w = (int)(camw * f), h = (int)(camh * f);
    if (w < 32 || h < 32 || !ensure(s, w, h)) { rv_free(&cam); return false; }
    gpu_push(s);
    texfilter(s, false);
    calibrate(s);
    /* the stage: the frame application_surface kept */
    bool scene = false;
    RValue app = rv_undef();
    GV_ApplicationSurface(s, ARRAY_INDEX_NONE, &app);
    if (surf_ok(s, &app) && target(s, &g_surf[0])) {
        clear_to(s, 0, 1);
        RValue a[5] = { app, rv_real(0), rv_real(0), rv_real(w), rv_real(h) };
        RValue r = gml(F_DrawSurfaceStretched, s, 5, a);
        rv_free(&r);
        untarget(s);
        buf_from_surface(s, &g_buf[0], &g_surf[0]);
        scene = true;
    }
    rv_free(&app);
    /* the two fighters alone: their own Draw events through the camera, on clear surfaces */
    int ids[2] = { g_imp.att_id, g_imp.vic_id };
    for (int k = 0; k < 2; k++) {
        if (!target(s, &g_surf[1 + k])) { gpu_pop(s); rv_free(&cam); return false; }
        clear_to(s, 0, 0);
        RValue r = gml(F_CameraApply, s, 1, &cam);
        rv_free(&r);
        CInstance *who = ids[k] >= 100000 ? YYGML_FindInstance(ids[k]) : 0;
        if (who) {
            RValue ev[2] = { rv_real(EV_DRAW), rv_real(0) };
            RValue e = rv_undef();
            F_EventPerform(&e, who, who, 2, ev);
            rv_free(&e);
        }
        untarget(s);
        buf_from_surface(s, &g_buf[1 + k], &g_surf[1 + k]);
    }
    gpu_pop(s);
    rv_free(&cam);

    unsigned char *px[6];
    for (int i = 0; i < 6; i++) if (!(px[i] = buf_ptr(s, &g_buf[i]))) return false;
    if (g_bottom_up == 1) for (int i = 0; i < 3; i++) flip_rows(px[i], w, h);

    /* the close-up: between the impact and both fighters, kept inside the picture */
    float kx = (float)(w / camw), ky = (float)(h / camh);
    CInstance *af = YYGML_FindInstance(g_imp.att_id), *vf = YYGML_FindInstance(g_imp.vic_id);
    float ix = (g_imp.rx - (float)camx) * kx, iy = (g_imp.ry - (float)camy) * ky;
    float axp = af ? ((float)fight_builtin(af, &g_VAR_x) - (float)camx) * kx : ix;
    float vxp = vf ? ((float)fight_builtin(vf, &g_VAR_x) - (float)camx) * kx : ix;
    float fy = vf ? ((float)fight_builtin(vf, &g_VAR_y) - 30 - (float)camy) * ky : iy;
    if (!finitef(axp)) axp = ix;
    if (!finitef(vxp)) vxp = ix;
    if (!finitef(fy)) fy = iy;
    float zoom = g_imp.ko ? 2.3f : 1.7f + 0.5f * g_imp.power;
    float hw = (float)w * 0.5f / zoom, hh = (float)h * 0.5f / zoom;
    float cx = clampf(0.5f * ix + 0.25f * axp + 0.25f * vxp, hw, (float)w - hw);
    float cy = clampf(0.5f * iy + 0.5f * fy, hh, (float)h - hh);
    ImpactParams p = {
        .w = w, .h = h, .ix = ix, .iy = iy, .dirx = g_imp.dirx, .diry = g_imp.diry,
        .accent_r = g_imp.accent & 255, .accent_g = (g_imp.accent >> 8) & 255, .accent_b = (g_imp.accent >> 16) & 255,
        .power = g_imp.power, .ko = g_imp.ko, .hits = g_imp.hits, .seed = g_imp.seed,
        .red_at = g_red_at == 2 ? 2 : 0, .zoom = zoom, .cx = cx, .cy = cy,
    };
    if (!impact_compose(scene ? px[0] : 0, px[1], px[2], &p, px[3], px[4], px[5])) return false;
    if (g_bottom_up == 1) for (int i = 3; i < 6; i++) flip_rows(px[i], w, h);
    for (int i = 0; i < 3; i++) buf_to_surface(s, &g_buf[3 + i], &g_surf[i]);
    g_imp.w = w; g_imp.h = h; g_imp.zoom = zoom; g_imp.cx = cx; g_imp.cy = cy;
    return true;
}

/* ---- playback ------------------------------------------------------------------------------------- */
static void itoa_(int v, char *out) {
    char tmp[12]; int n = 0;
    if (v <= 0) { out[0] = '0'; out[1] = 0; return; }
    while (v && n < 11) { tmp[n++] = (char)('0' + v % 10); v /= 10; }
    for (int i = 0; i < n; i++) out[i] = tmp[n - 1 - i];
    out[n] = 0;
}

static void caption(CInstance *s, const char *text, float x_right, float y, float height, int colour) {
    RValue str = rv_undef();
    YYCreateString(&str, text);
    double tw = gml_num(F_StringWidth, s, 1, &str, 40), th = gml_num(F_StringHeight, s, 1, &str, 12);
    rv_free(&str);
    if (!(tw > 1 && tw < 4000)) tw = 40;
    if (!(th > 1 && th < 400)) th = 12;
    float sc = height / (float)th, x = x_right - (float)tw * sc;
    YYGML_draw_set_halign(0);
    for (int k = 0; k < 4; k++) {                    /* black outline */
        float ox = (k & 1 ? 1 : -1) * sc, oy = (k & 2 ? 1 : -1) * sc;
        YYGML_draw_text_transformed_color(x + ox * 1.5f, y + oy * 1.5f, text, sc, sc, 0, 0, 0, 0, 0, 1);
    }
    YYGML_draw_text_transformed_color(x, y, text, sc, sc, 0, colour, colour, colour, colour, 1);
}

static void draw_frame(CInstance *s) {
    float gw = (float)legacy0(s, &g_FUNC_display_get_gui_width), gh = (float)legacy0(s, &g_FUNC_display_get_gui_height);
    if (!(gw > 16 && gh > 16)) return;
    int t = g_imp.t, dur = g_imp.dur;
    int which = t < 2 ? 0 : 1 + ((t - 2) / 2) % 2;
    RValue *sf = &g_surf[which];
    if (!g_handles_ready || !surf_ok(s, sf)) { g_imp.t = dur; return; }
    float kx = gw / (float)g_imp.w, ky = gh / (float)g_imp.h, x, y, xs, ys, alpha;
    if (t < dur - FADE_FRAMES) {                     /* the picture: push in, shake dying away */
        float z = t < 2 ? 1.0f : 1.02f + 0.05f * clampf((float)(t - 2) / (float)(dur - FADE_FRAMES - 2), 0, 1);
        float shake = clampf(1.0f - (float)t / 10.0f, 0, 1) * 0.0065f * gw;
        float sx = shake * ((float)(imp_rand() % 2001) / 1000.0f - 1), sy = shake * ((float)(imp_rand() % 2001) / 1000.0f - 1);
        x = gw * 0.5f - gw * z * 0.5f + sx; y = gh * 0.5f - gh * z * 0.5f + sy;
        xs = kx * z; ys = ky * z; alpha = 1;
    } else {                                         /* back out into the fight, fading */
        float u = (float)(t - (dur - FADE_FRAMES) + 1) / FADE_FRAMES, e = 1 - (1 - u) * (1 - u);
        float zf = 1.07f + (1.0f / g_imp.zoom - 1.07f) * e;
        float lx = (g_imp.cx - (float)g_imp.w * 0.5f / g_imp.zoom) * kx, ly = (g_imp.cy - (float)g_imp.h * 0.5f / g_imp.zoom) * ky;
        x = (1 - e) * (gw * 0.5f - gw * 1.07f * 0.5f) + e * lx;
        y = (1 - e) * (gh * 0.5f - gh * 1.07f * 0.5f) + e * ly;
        xs = kx * zf; ys = ky * zf;
        alpha = (1 - u) * (1 - u) * (1 - u * 0.5f);
    }
    gpu_push(s);
    texfilter(s, false);
    RValue a[8] = { *sf, rv_real(x), rv_real(y), rv_real(xs), rv_real(ys), rv_real(0), rv_real(0xffffff), rv_real(alpha) };
    RValue r = gml(F_DrawSurfaceExt, s, 8, a);
    rv_free(&r);
    gpu_pop(s);
    if (t >= 2 && t < dur - FADE_FRAMES) {           /* the combo's count; a KO says so */
        char num[16], text[24];
        itoa_(g_imp.hits, num);
        int n = 0;
        for (const char *c = num; *c && n < 12; c++) text[n++] = *c;
        for (const char *c = " HITS"; *c; c++) text[n++] = *c;
        text[n] = 0;
        caption(s, text, gw * 0.965f, gh * 0.06f, gh * 0.075f, 0xffffff);
        if (g_imp.ko) caption(s, "K.O.", gw * 0.965f, gh * 0.15f, gh * 0.11f, g_imp.accent);
    }
}

static void stop(CInstance *s) {
    if (g_imp.we_enabled) app_surface(s, false);
    g_imp.we_enabled = false;
    g_imp.state = IMP_IDLE;
}

static void play(CInstance *s, int snd) {
    RValue r = rv_undef(), a[3] = { rv_real(snd), rv_real(12), rv_real(0) };
    F_AudioPlaySound(&r, s, s, 3, a);
    rv_free(&r);
}

/* Draw GUI End of o_control_game / o_player_control (one of them acts each frame) */
void impact_gui(CInstance *s, CInstance *o) {
    (void)o;
    if (g_imp.state == IMP_IDLE || !fx_frame_host(s)) return;
    if (!local_fx_enabled(FX_IMPACT_OFF) || room_of(s) != g_imp.room) { stop(s); return; }
    double colour = 0xffffff, alpha = 1;
    switch (g_imp.state) {
    case IMP_ARMED: {                                /* the hit's frame: a white flash; keep the next frame */
        float gw = (float)legacy0(s, &g_FUNC_display_get_gui_width), gh = (float)legacy0(s, &g_FUNC_display_get_gui_height);
        RValue r = gml(F_DrawGetColor, s, 0, 0); colour = rv_num(&r); rv_free(&r);
        r = gml(F_DrawGetAlpha, s, 0, 0); alpha = rv_num(&r); rv_free(&r);
        YYGML_draw_set_colour(0xffffff);
        YYGML_draw_set_alpha(0.88f);
        YYGML_draw_rectangle(0, 0, gw, gh, false);
        YYGML_draw_set_colour((int)colour);
        YYGML_draw_set_alpha((float)(alpha == alpha ? alpha : 1));
        if (gml_num(F_AppSurfaceIsEnabled, s, 0, 0, 0) <= 0.5) { app_surface(s, true); g_imp.we_enabled = true; }
        play(s, g_imp.ko ? SND_KO : (g_imp.hits & 1 ? SND_STRONG_1 : SND_STRONG_2));
        play(s, SND_SUSPENSE);
        g_imp.state = IMP_CAPTURE;
        return;
    }
    case IMP_CAPTURE: {
        bool ok = capture(s);
        if (g_imp.we_enabled) { app_surface(s, false); g_imp.we_enabled = false; }
        if (!ok) { stop(s); return; }
        g_imp.state = IMP_SHOWING;
        g_imp.t = 0;
    }   /* fall through: show the first frame now */
    case IMP_SHOWING:
        draw_frame(s);
        if (++g_imp.t >= g_imp.dur) stop(s);
        return;
    default:
        stop(s);
    }
}
