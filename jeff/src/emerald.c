/*
 * Emerald Bot Mk-III "Jade Sentinel" - an emerald war-mech for the WOTU "Coco" mod (offline roster, id 1011).
 *
 * Art: art/emerald (a polygon-plate mech rig rendered as pixel art - every strip twice, normal and OVERDRIVE -
 * its effects and its sounds); the list the code loads, with every frame's fist / cannon tip and chest core,
 * is gen/emerald_assets.h. Same framework as the other fighters: scr_plr_step moves it and reads the buttons,
 * attacks start in alarm[3] and chain in alarm[2], hits are o_mask_hit hitboxes. Each blow lands on its
 * animation's strike frame, not when it starts.
 *
 *  attack A (plasma fists): Plasma Jab -> Piston Cross -> Twin Hammer (both fists into the floor) ->
 *            Rocket Uppercut (thrusters lift it, the opponent is launched)
 *  attack B (forearm blade): Arc Blade -> Reverse Arc (pops the opponent up) -> Saw Spin (three cuts) ->
 *            Meteor Stomp (a thruster jump, the fists come down with a shockwave, knockdown)
 *  running + A: Rocket Charge - a shoulder tackle on full thrust (three hits, the last knocks down)
 *  running + B: Magnetic Grapple - a clawed cable shoots out; a catch reels them in, lifts them overhead and
 *            slams them into the floor (a grab: guarding doesn't stop it)
 *  down + A / B: Plasma Jet (a short beam from the crouch) / Pulse Slam (a ring of force, knockdown)
 *  air A / B: Plasma Orb (a mortar shot at the floor ahead, it splashes) / Thruster Dive (a diving kick)
 *  skill 1: RAIL CANNON - the arm becomes a cannon, charges and fires a beam to the edge of the screen (five
 *           hits, the last knocks down); the recoil slides it back
 *  skill 2: DRONE SWARM - two drones fly out, flank the opponent and shoot three bolts each, come home, and the
 *           core lets off an EMP nova that blows the opponent away
 *  special (shield + skill on a full bar; the CPU too): ORBITAL JUDGMENT - it locks on (the opponent is held),
 *           a cutaway to orbit where its satellite charges over the planet's rim and fires; back down, a pillar of
 *           emerald light comes out of the sky onto the opponent: eight burning hits, then the blow
 *  OVERDRIVE (double-tap shield; the CPU when it is hurt): the core goes critical - a burst that blows away
 *           anyone close, then ten seconds of glowing plates, afterimages and embers: +30% damage, faster blows,
 *           a heavier RAIL CANNON (seven hits), four drones in the swarm, and ORBITAL JUDGMENT: FULL ARRAY (three
 *           satellites, three pillars closing in). Then it vents and cools down for eight seconds.
 *  Its two drones orbit its shoulders and, now and then, shoot at an opponent in reach on their own.
 *  Guarding raises a hex shield. When every opponent is down it raises a fist to the sky.
 */
#include "mod_audio.h"
#include "fight.h"
#include "emerald_assets.h"

#define OBJ_MASK_HIT 224
#define OBJ_CAMERA 9
#define SPR_MASK_STAND 1684
#define SPR_MASK_CROUCH 1682
#define SPR_MASK24 658
#define SPR_MASK32 659
#define SPR_MASK64 660
#define SPR_HIT_1 312
#define SPR_HIT_3 314
#define SPR_HIT_5 317
#define SPR_FALLBACK 2296                  /* the zombie's stand: if the strips failed to load */
#define SND_JUMP 190
#define SND_WOOSH2 466
#define SND_WOOSH3 467
#define SND_STRONG2 163
#define SND_EXPLOSION_MEGA 100
#define SND_SUSPENSE 13
#define RGB(r, g, b) ((int)((r) | ((g) << 8) | ((b) << 16)))
#define C_WHITE 0xffffff
#define C_EMERALD RGB(70, 255, 160)
#define C_HOT RGB(170, 255, 210)
#define BM_NORMAL 0
#define BM_ADD 1
#define IMG_SPEED 0.22
#define N_SLOT 8
#define N_FX 32
#define N_ORB 16
#define N_DRONE 4
#define N_GHOST 4
#define N_PART 160
#define N_BOLT 12
#define N_DECAL 10
#define C_SMOKE RGB(70, 78, 76)
#define C_DUST RGB(150, 140, 118)
#define C_CHAR RGB(14, 22, 18)

enum { MV_NONE, MV_SAW, MV_STOMP, MV_DIVE, MV_RAIL, MV_DRONES, MV_ULT, MV_CHARGE, MV_GRAB, MV_OD, MV_WIN };
/* particles: sparks (streaks, bounce), armour chips (tumble, bounce), smoke, thruster exhaust, dust, plasma motes */
enum { PT_SPARK, PT_CHIP, PT_SMOKE, PT_EXHAUST, PT_DUST, PT_PLASMA };
enum { DC_SCORCH, DC_CRACK };                     /* floor decals: a burn, cracks - both glow, then cool */
enum { ORB_SHOT, ORB_BOLT, ORB_SUPPORT };
/* ORBITAL JUDGMENT: lock-on, the orbit cutaway, the pillar's hits, the blow, the fade */
enum { ULT_ORBIT = 44, ULT_STRIKE = 104, ULT_TICK0 = 108, ULT_BLOW = 172, ULT_FADE = 188, ULT_END = 200 };
enum { RAIL_CHARGE = 12, RAIL_FIRE = 38, RAIL_END = 74 };
enum { DR_OUT = 18, DR_SHOOT_END = 58, DR_EMP = 66, DR_END = 92 };
/* OVERDRIVE: the power-up (its burst at OD_BURST), how long it lasts, the cool-down; the shield double tap */
enum { OD_RISE = 30, OD_BURST = 18, OD_LEN = 600, OD_COOL = 480, TAP_WINDOW = 16 };
/* the grapple's phases */
enum { GR_WIND, GR_FLY, GR_REEL, GR_LIFT, GR_SLAM, GR_MISS };
enum { GR_FIRE_T = 7, GR_FLY_MAX = 16, GR_REEL_T = 8, GR_LIFT_T = 14 };

typedef struct { int on, t, a, tpf, add, col; float x, y, xs, ys, rot, alpha, vx, vy; } BFx;
typedef struct { int on, t, life, kind; float x, y, vx, vy; double dmg; } Orb;
typedef struct { int spr; float img, x, y, xs; } Ghost;
typedef struct { unsigned char on, kind, bounces, pad; short t, life; float x, y, vx, vy, size, rot, vrot; int col; } Part;
typedef struct { unsigned char on, pad; short t, life; float x0, y0, x1, y1, w; unsigned seed; } Bolt;
typedef struct { unsigned char on, kind; short t, life; float x, y, w; } Decal;
typedef struct {
    CInstance *inst;
    int move, t; float dir;
    int clock;                                  /* steps since create: the idle drones, the core's pulse */
    unsigned rng;
    int anim, anim_t; float anim_spd;           /* an attack strip (EM_*) being played once (-1: none) */
    int act_t, act_move;                        /* the blow lands act_t steps from now */
    int lunge_t; float lunge_v;                 /* a step-in: lunge_v px a step for lunge_t steps */
    float ground_y; int ground_ok;              /* where the floor is (the last place it stood) */
    int was_air, land_t;                        /* the Meteor Stomp */
    int rail_hits; float rail_len;
    /* Instant Powers (Cheats panel): the skill comes out at once and goes on without it */
    int instant, fb_on, fb_t, fb_hits; float fb_mx, fb_my, fb_dir, fb_len;   /* the rail beam, fired */
    int dr_free, dr_ft; float dr_dir;                                         /* the drones, sent out */
    float dr_x[N_DRONE], dr_y[N_DRONE]; int dr_shots, dr_n;
    /* who it holds (ORBITAL JUDGMENT) and who it may have to let go of */
    int tgt_id, tgt_ctrl, my_ctrl; float tgt_x, tgt_y, blow_x, blow_y; int ult_hits, ult_od, depth_saved; double old_depth;
    int untouchable;                            /* it turned its controller's can_gethurt off */
    /* OVERDRIVE */
    int od, od_t, od_cool, def_prev, def_t1, notice_t, notice_kind;
    Ghost ghost[N_GHOST]; int ghost_n;
    /* the grapple */
    int gr_id, gr_ctrl, gr_phase, gr_t; float gr_x, gr_y, gr_vx, gr_fx;
    /* support fire, the victory */
    int support_t, win_wait;
    /* the effects engine: particles, lightning, floor decals, a screen flash; what it watches for */
    Part part[N_PART]; int part_head;
    Bolt bolt[N_BOLT]; int bolt_head;
    Decal decal[N_DECAL]; int decal_head;
    float flash; int flash_col;
    int prev_air, air_t, prev_dead, dead_t, step_frame;
    BFx fx[N_FX];
    Orb orb[N_ORB];
} Bot;

static Bot g_bot[N_SLOT];
static int g_espr[EM_SPRITE_COUNT];
static int g_esnd[ES_COUNT];
static bool g_bot_loaded;

/* ---- small helpers ------------------------------------------------------------------------------- */
static bool finite_(float v) { return v == v && v < 1e7f && v > -1e7f; }
static double sget(CInstance *s, YYVAR *v) { return fight_builtin(s, v); }
static void bset(CInstance *s, YYVAR *v, double d) { fight_set_builtin(s, v, d); }
static void bset_i(CInstance *s, YYVAR *v, int idx, double d) { RValue r = rv_real(d); Variable_SetValue_Direct(s, v->id, idx, &r); }
static void iset(CInstance *s, YYVAR *v, double d) { fight_set(s, v, d); }
static void iset_b(CInstance *s, YYVAR *v, bool b) { fight_set_bool(s, v, b); }
static double iget(CInstance *s, YYVAR *v) { return fight_get(s, v); }
static const RValue *parent_of(CInstance *s) { return var_slot_r(s, g_VAR_parent.id); }
static CInstance *ctrl(CInstance *s) { return fight_parent(s); }
static bool parent_ok(CInstance *s) { return ctrl(s) != 0; }
static double pget(CInstance *s, YYVAR *v) { CInstance *c = ctrl(s); return c ? fight_get(c, v) : 0; }
static void pset(CInstance *s, YYVAR *v, double d) { CInstance *c = ctrl(s); if (c) fight_set(c, v, d); }
static void pset_b(CInstance *s, YYVAR *v, bool b) { CInstance *c = ctrl(s); if (c) fight_set_bool(c, v, b); }
static float sx_(CInstance *s) { return (float)sget(s, &g_VAR_x); }
static float sy_(CInstance *s) { return (float)sget(s, &g_VAR_y); }
static float facing(CInstance *s) { return sget(s, &g_VAR_image_xscale) < 0 ? -1.0f : 1.0f; }
static bool is_cpu(CInstance *s) { return pget(s, &g_VAR_plr_controller) == 2; }
static bool in_air(CInstance *s) { return pget(s, &g_VAR_is_onair) > 0.5; }
static bool attacking(CInstance *s) { return pget(s, &g_VAR_is_attacking) > 0.5; }
static bool knocked(CInstance *s) { return pget(s, &g_VAR_is_hurt) > 0.5 || pget(s, &g_VAR_is_fallen) > 0.5 || pget(s, &g_VAR_is_dead) > 0.5; }
static float absf_(float v) { return v < 0 ? -v : v; }
static float sin_(float x) {
    if (!finite_(x)) return 0;
    x -= 6.2831853f * (float)(int)(x / 6.2831853f);
    if (x > 3.1415927f) x -= 6.2831853f;
    if (x < -3.1415927f) x += 6.2831853f;
    float x2 = x * x;
    return x * (1 - x2 / 6 * (1 - x2 / 20 * (1 - x2 / 42 * (1 - x2 / 72))));
}
static float cos_(float x) { return sin_(x + 1.5707963f); }
/* atan2 in degrees, counter-clockwise on screen (y down): a polynomial, within ~0.3 degrees (no libm here) */
static float screen_angle(float dx, float dy) {
    float x = dx, y = -dy, ax = absf_(x), ay = absf_(y);
    if (!(ax > 1e-6f || ay > 1e-6f) || !finite_(ax) || !finite_(ay)) return 0;
    float a = ax > ay ? ay / ax : ax / ay, q = a * a;
    float r = ((-0.0464964749f * q + 0.15931422f) * q - 0.327622764f) * q * a + a;
    if (ay > ax) r = 1.5707963f - r;
    if (x < 0) r = 3.1415927f - r;
    if (y < 0) r = -r;
    return r * 57.29578f;
}
static float frand(Bot *b, float a, float c) {           /* a small per-bot random stream (effects only) */
    b->rng = b->rng * 1664525u + 1013904223u;
    return a + (c - a) * (float)(b->rng >> 8) / 16777216.0f;
}
static double legacy0(CInstance *s, YYVAR *f) {
    RValue r = rv_undef();
    YYGML_CallLegacyFunction(s, s, &r, 0, f->id, 0);
    double d = rv_num(&r);
    rv_free(&r);
    return d;
}
static double fcall1(CInstance *s, void (*fn)(RValue *, CInstance *, CInstance *, int, RValue *), RValue a) {
    RValue r = rv_undef();
    fn(&r, s, s, 1, &a);
    double d = rv_num(&r);
    rv_free(&r);
    return d;
}
/* the camera view in the room (as grey.c's mf_view) */
static void view_rect(CInstance *s, float *vx, float *vy, float *vw, float *vh) {
    double cam = fcall1(s, F_ViewGetCamera, rv_real(0));
    RValue camv = rv_real(cam);
    *vx = (float)fcall1(s, F_CameraGetViewX, camv); *vy = (float)fcall1(s, F_CameraGetViewY, camv);
    *vw = (float)fcall1(s, F_CameraGetViewWidth, camv); *vh = (float)fcall1(s, F_CameraGetViewHeight, camv);
    if (!(*vw > 16) || !(*vh > 16) || *vw > 8000 || *vh > 8000 || !finite_(*vx) || !finite_(*vy)) {
        *vw = 600; *vh = 300; *vx = sx_(s) - 300; *vy = sy_(s) - 200;       /* no camera: around us */
    }
}
static void camera_shake(double amount) {
    if (amount > 3) amount = 3;
    RValue cam = rv_real(OBJ_CAMERA), v = rv_real(amount);
    YYGML_Variable_SetValue(&cam, g_VAR_camera_shake.id, ARRAY_INDEX_NONE, &v);
}
static void blend(CInstance *s, int mode) { RValue r = rv_undef(), a = rv_real(mode); F_GPUSetBlendMode(&r, s, s, 1, &a); rv_free(&r); }
static void play(CInstance *s, int snd) {
    if (snd < 0) return;
    RValue r = rv_undef(), a[3] = { rv_real(snd), rv_real(10), rv_real(0) };
    F_AudioPlaySound(&r, s, s, 3, a);
    rv_free(&r);
}
static void play_mine(CInstance *s, int which) { if (which >= 0 && which < ES_COUNT) play(s, g_esnd[which]); }
static void spr(CInstance *s, int a, float img, float x, float y, float xs, float ys, float rot, int col, float alpha) {
    if (a < 0 || a >= EM_SPRITE_COUNT || g_espr[a] < 0) return;
    if (!finite_(x) || !finite_(y) || !finite_(xs) || !finite_(ys) || !finite_(rot) || !finite_(img)) return;
    YYGML_draw_sprite_ext(s, g_espr[a], img, x, y, xs, ys, rot, col, alpha);
}
/* a body frame's front fist / cannon tip (pt 0) or chest core (pt 1), from the origin, facing right */
static void point_of(int anim, int frame, int pt, float *px, float *py) {
    *px = pt ? 2.0f : 28.0f; *py = pt ? -43.0f : -39.0f;
    if (anim < 0 || anim >= EM_SPRITE_COUNT || k_em_point_first[anim] < 0) return;
    int n = k_emerald_sprites[anim].frames;
    if (frame < 0) frame = 0;
    if (frame >= n) frame = n - 1;
    int i = k_em_point_first[anim] + frame;
    if (i < 0 || i >= EM_POINT_COUNT) return;
    *px = k_em_points[i][pt * 2]; *py = k_em_points[i][pt * 2 + 1];
}
/* which body strip / frame is showing (for the core's glow) */
static int body_anim(CInstance *s, int *frame) {
    double sp = sget(s, &g_VAR_sprite_index);
    double img = sget(s, &g_VAR_image_index);
    for (int a = 0; a < EM_SPRITE_COUNT; a++) {
        if (k_em_point_first[a] < 0 || g_espr[a] < 0 || (double)g_espr[a] != sp) continue;
        int n = k_emerald_sprites[a].frames;
        *frame = finite_((float)img) && img >= 0 ? (int)img % (n > 0 ? n : 1) : 0;
        return a;
    }
    *frame = 0;
    return -1;
}

/* ---- targets --------------------------------------------------------------------------------------- */
static CInstance *nearest_enemy(CInstance *s, int *out_id, float maxdx, float maxdy) {
    *out_id = -1;
    CInstance *me = ctrl(s);
    if (!me) return 0;
    double team = fight_get(me, &g_VAR_plr_team);
    RValue n = rv_undef(), obj = rv_real(OBJ_PARENT_FIGHTER);
    F_InstanceNumber(&n, s, s, 1, &obj);
    int cnt = (int)rv_num(&n);
    rv_free(&n);
    float mx = sx_(s), my = sy_(s), bestd = 1e9f;
    CInstance *best = 0;
    for (int i = 0; i < cnt && i < 32; i++) {
        RValue id = rv_undef(), fa[2] = { obj, rv_real(i) };
        F_InstanceFind(&id, s, s, 2, fa);
        CInstance *c = fight_instance(&id);
        rv_free(&id);
        if (!c || c == s) continue;
        CInstance *pc = fight_parent(c);
        if (!pc || fight_get(pc, &g_VAR_plr_team) == team || fight_get(pc, &g_VAR_is_dead) > 0.5) continue;
        float dx = (float)sget(c, &g_VAR_x) - mx, dy = (float)sget(c, &g_VAR_y) - my;
        float d = absf_(dx) + absf_(dy) * 1.5f;
        if (d < bestd && absf_(dx) < maxdx && absf_(dy) < maxdy) { bestd = d; best = c; *out_id = (int)sget(c, &g_VAR_id); }
    }
    return best;
}
/* every opponent is down (as grey.c): the victory */
static bool enemies_beaten(CInstance *s) {
    CInstance *me = ctrl(s);
    if (!me || fight_get(me, &g_VAR_is_dead) > 0.5) return false;
    double team = fight_get(me, &g_VAR_plr_team);
    RValue n = rv_undef(), obj = rv_real(OBJ_PARENT_FIGHTER);
    F_InstanceNumber(&n, s, s, 1, &obj);
    int cnt = (int)rv_num(&n), foes = 0, down = 0;
    rv_free(&n);
    for (int i = 0; i < cnt && i < 32; i++) {
        RValue id = rv_undef(), fa[2] = { obj, rv_real(i) };
        F_InstanceFind(&id, s, s, 2, fa);
        CInstance *c = fight_instance(&id);
        rv_free(&id);
        if (!c || c == s) continue;
        CInstance *pc = fight_parent(c);
        if (!pc || fight_get(pc, &g_VAR_plr_team) == team) continue;
        foes++;
        if (fight_get(pc, &g_VAR_is_dead) > 0.5) down++;
    }
    return foes > 0 && down == foes;
}
/* hold a fighter where it is put (its controller can't move or attack), or let it go. The controller is found
   through the fighter, or through the remembered controller id if the fighter is gone. */
static void hold_fighter(int fid, int cid, bool on, float x, float y, int pin) {
    CInstance *c = fid >= 100000 ? YYGML_FindInstance(fid) : 0;
    CInstance *pc = c ? fight_parent(c) : 0;
    if (!pc && cid >= 100000) pc = YYGML_FindInstance(cid);
    if (pc) { fight_set_bool(pc, &g_VAR_can_move, !on); fight_set_bool(pc, &g_VAR_can_attack, !on); }
    if (c && on && pin && finite_(x) && finite_(y)) {
        bset(c, &g_VAR_x, x); bset(c, &g_VAR_hspeed, 0);
        if (pin > 1) { bset(c, &g_VAR_y, y); bset(c, &g_VAR_vspeed, 0); }
    }
}
/* its controller - through the link, or the one it remembered if the link broke meanwhile */
static CInstance *own_ctrl(CInstance *s, Bot *b) {
    CInstance *c = ctrl(s);
    if (!c && b->my_ctrl >= 100000) c = YYGML_FindInstance(b->my_ctrl);
    return c;
}
/* it can't be hurt (the strike, the power-up): its controller's can_gethurt, given back even if the link broke */
static void untouchable(CInstance *s, Bot *b, bool on) {
    if (on) {
        CInstance *c = ctrl(s);
        if (!c) return;
        b->my_ctrl = (int)sget(c, &g_VAR_id);
        fight_set_bool(c, &g_VAR_can_gethurt, false);
        b->untouchable = 1;
        return;
    }
    if (!b->untouchable) return;
    CInstance *mc = own_ctrl(s, b);
    if (mc) fight_set_bool(mc, &g_VAR_can_gethurt, true);
    b->untouchable = 0;
}

/* ---- hitboxes -------------------------------------------------------------------------------------- */
typedef struct { double dmg, hforce, vforce, stun, dur, xs, ys; int mask, knock, defend, fallen, hit_spr, follow; float xx, yy; } Hit;
static void spawn_hit(CInstance *s, double x, double y, const Hit *h) {
    if (!parent_ok(s) || !finite_((float)x) || !finite_((float)y)) return;
    RValue id = rv_undef();
    RValue a[4] = { rv_real(x), rv_real(y), rv_real(sget(s, &g_VAR_depth) - 1), rv_real(OBJ_MASK_HIT) };
    F_InstanceCreateDepth(&id, s, s, 4, a);
    CInstance *hb = fight_instance(&id);
    if (!hb) { rv_free(&id); return; }
    bset(hb, &g_VAR_sprite_index, h->mask);
    bset(hb, &g_VAR_mask_index, h->mask);
    bset(hb, &g_VAR_image_xscale, h->xs);
    bset(hb, &g_VAR_image_yscale, h->ys);
    RValue par = *parent_of(s);
    YYGML_Variable_SetValue(&id, g_VAR_obj_parent.id, ARRAY_INDEX_NONE, &par);
    iset_b(hb, &g_VAR_can_follow, h->follow != 0);
    if (h->follow) { iset(hb, &g_VAR_xx, h->xx); iset(hb, &g_VAR_yy, h->yy); }
    iset(hb, &g_VAR_stats_dmg, h->dmg);
    iset(hb, &g_VAR_stats_hits, 1);
    iset(hb, &g_VAR_stats_duration, h->dur);
    iset(hb, &g_VAR_hforce, h->hforce);
    iset(hb, &g_VAR_vforce, h->vforce);
    if (h->knock) iset_b(hb, &g_VAR_can_knock, true);
    else iset(hb, &g_VAR_stuntime, h->stun);
    iset_b(hb, &g_VAR_can_defend, h->defend != 0);
    iset_b(hb, &g_VAR_can_hit_fallen, h->fallen != 0);
    iset(hb, &g_VAR_hit_spr, h->hit_spr);
    iset(hb, &g_VAR_hit_color, C_EMERALD);
    iset(hb, &g_VAR_hit_snd, 1);
    iset_b(hb, &g_VAR_hit_snd_miss, false);
    rv_free(&id);
}

/* ---- assets ------------------------------------------------------------------------------------------ */
static void load_assets(CInstance *s) {
    if (g_bot_loaded) return;
    g_bot_loaded = true;
    for (int i = 0; i < EM_SPRITE_COUNT; i++) {
        RValue args[6] = { rv_undef(), rv_real(k_emerald_sprites[i].frames), rv_bool(false), rv_bool(false),
                           rv_real(k_emerald_sprites[i].ox), rv_real(k_emerald_sprites[i].oy) };
        YYCreateString(&args[0], k_emerald_sprites[i].file);
        RValue r = rv_undef();
        F_SpriteAdd(&r, s, s, 6, args);
        unsigned k = r.kind & KIND_MASK;
        g_espr[i] = k == VALUE_REF ? r.v32 : (k == VALUE_REAL || k == VALUE_INT32 || k == VALUE_INT64) ? (int)rv_num(&r) : -1;
        rv_free(&r);
        rv_free(&args[0]);
    }
    for (int i = 0; i < ES_COUNT; i++) g_esnd[i] = load_mod_sound(s, k_emerald_sounds[i], -1);
    if (g_espr[EM_STAND] >= 0) {                     /* the select screen's preview */
        RValue r = rv_undef(), a[2] = { rv_real(OBJ_EMERALD_BOT), rv_real(g_espr[EM_STAND]) };
        F_ObjectSetSprite(&r, s, s, 2, a);
        rv_free(&r);
    }
}

/* the HUD / roster face (hooks.c jeff_get_char) */
int emerald_bot_face(CInstance *s) {
    load_assets(s);
    return g_espr[EM_FACE] >= 0 ? g_espr[EM_FACE] : 2294;
}

static void bot_reset(Bot *b, CInstance *s) {
    char *p = (char *)b;
    for (unsigned k = 0; k < sizeof(Bot); k++) p[k] = 0;
    b->inst = s; b->dir = 1; b->anim = -1; b->tgt_id = -1; b->tgt_ctrl = -1; b->my_ctrl = -1;
    b->gr_id = -1; b->gr_ctrl = -1; b->dr_n = 2;
    b->rng = 0x9e3779b9u ^ (unsigned)(unsigned long)s;
}
static Bot *slot(CInstance *s, bool create) {
    for (int i = 0; i < N_SLOT; i++) if (g_bot[i].inst == s) return &g_bot[i];
    if (!create) return 0;
    for (int i = 0; i < N_SLOT; i++) if (!g_bot[i].inst) { bot_reset(&g_bot[i], s); return &g_bot[i]; }
    bot_reset(&g_bot[N_SLOT - 1], s);              /* table full (stale slots after rooms): recycle */
    return &g_bot[N_SLOT - 1];
}

/* the strip to show for a body animation: its OVERDRIVE twin while overdriven */
static int body(Bot *b, int a) {
    if (b->od && a >= 0 && a < EM_ANIM_COUNT && g_espr[a + EM_ANIM_COUNT] >= 0) return a + EM_ANIM_COUNT;
    return a;                                             /* (a twin that failed to load: the normal strip) */
}
static double my_dmg(CInstance *s, Bot *b) {
    double d = pget(s, &g_VAR_plr_dmg);
    if (!(d > 0 && d < 1e6)) d = 64;
    return b && b->od ? d * 1.3 : d;
}

/* ---- effects ----------------------------------------------------------------------------------------- */
static BFx *fx(Bot *b, int a, float x, float y, float xs, float ys, float rot, int tpf, int add, int col) {
    if (!finite_(x) || !finite_(y)) return 0;
    int best = 0;
    for (int i = 0; i < N_FX; i++) { if (!b->fx[i].on) { best = i; break; } if (b->fx[i].t > b->fx[best].t) best = i; }
    b->fx[best] = (BFx){ 1, 0, a, tpf < 1 ? 1 : tpf, add, col, x, y, xs, ys, rot, 1, 0, 0 };
    return &b->fx[best];
}
static void fx_step(Bot *b) {
    for (int i = 0; i < N_FX; i++) {
        BFx *f = &b->fx[i];
        if (!f->on) continue;
        f->x += f->vx; f->y += f->vy;
        int n = (f->a >= 0 && f->a < EM_SPRITE_COUNT) ? k_emerald_sprites[f->a].frames : 1;
        if (++f->t >= n * f->tpf) f->on = 0;
    }
}
static void fx_draw(CInstance *s, Bot *b) {
    for (int pass = 0; pass < 2; pass++) {
        if (pass) blend(s, BM_ADD);
        for (int i = 0; i < N_FX; i++) {
            BFx *f = &b->fx[i];
            if (!f->on || f->add != pass) continue;
            spr(s, f->a, (float)(f->t / f->tpf), f->x, f->y, f->xs, f->ys, f->rot, f->col, f->alpha);
        }
        if (pass) blend(s, BM_NORMAL);
    }
}
static void notice(Bot *b, int kind) { b->notice_kind = kind; b->notice_t = 70; }

/* ---- the effects engine ------------------------------------------------------------------------------- */
static Part *part(Bot *b, int kind, float x, float y, float vx, float vy, int life, float size, int col) {
    if (!finite_(x) || !finite_(y) || !finite_(vx) || !finite_(vy)) return 0;
    Part *p = &b->part[b->part_head];
    b->part_head = (b->part_head + 1) % N_PART;
    *p = (Part){ 1, (unsigned char)kind, 0, 0, 0, (short)(life < 1 ? 1 : life), x, y, vx, vy, size, 0, 0, col };
    return p;
}
/* a cone of sparks thrown toward dir (+1 right / -1 left), a little upward */
static void sparks(Bot *b, float x, float y, float dir, int n, float speed, int col) {
    if (n > 40) n = 40;
    for (int i = 0; i < n; i++) {
        float a = frand(b, -0.95f, 0.75f), sp = speed * frand(b, 0.6f, 1.6f);
        part(b, PT_SPARK, x + frand(b, -2, 2), y + frand(b, -3, 3), dir * cos_(a) * sp, sin_(a) * sp - frand(b, 0.3f, 1.8f),
             (int)frand(b, 10, 24), 1, col);
    }
}
static void chips(Bot *b, float x, float y, float dir, int n) {
    for (int i = 0; i < n && i < 12; i++) {
        Part *p = part(b, PT_CHIP, x, y, dir * frand(b, 0.8f, 3.6f), -frand(b, 1.8f, 5.0f), (int)frand(b, 45, 70), 1, C_WHITE);
        if (p) { p->vrot = frand(b, -0.5f, 0.5f); p->rot = frand(b, 0, 4); }
    }
}
static void smoke(Bot *b, float x, float y, int n, float size, int col) {
    for (int i = 0; i < n; i++)
        part(b, PT_SMOKE, x + frand(b, -4, 4), y + frand(b, -3, 3), frand(b, -0.4f, 0.4f), -frand(b, 0.2f, 0.9f),
             (int)frand(b, 36, 64), size * frand(b, 0.7f, 1.2f), col);
}
/* dust thrown along the floor both ways (spread: how far) */
static void dust(Bot *b, float x, float y, int n, float spread) {
    for (int i = 0; i < n; i++) {
        float side = i % 2 ? 1.0f : -1.0f;
        part(b, PT_DUST, x + side * frand(b, 0, 8), y - frand(b, 0, 3), side * frand(b, 0.5f, 2.4f) * spread, -frand(b, 0.05f, 0.6f),
             (int)frand(b, 20, 36), frand(b, 0.45f, 0.8f) * (0.6f + 0.4f * spread), C_DUST);
    }
}
/* the thrusters: a puff of emerald flame out of the nozzle, back and down */
static void exhaust(Bot *b, float x, float y, float dir, float power) {
    part(b, PT_EXHAUST, x + frand(b, -1.5f, 1.5f), y, -dir * frand(b, 0.4f, 1.4f) * power, frand(b, 1.2f, 2.8f) * power,
         (int)frand(b, 9, 15), 0.45f + 0.35f * power, C_EMERALD);
}
static void motes(Bot *b, float x, float y, int n, float rise) {        /* glowing plasma motes */
    for (int i = 0; i < n; i++)
        part(b, PT_PLASMA, x + frand(b, -6, 6), y + frand(b, -4, 4), frand(b, -0.7f, 0.7f), -frand(b, 0.4f, 1.2f) * rise,
             (int)frand(b, 16, 32), frand(b, 0.7f, 1.2f), C_EMERALD);
}
static void bolt(Bot *b, float x0, float y0, float x1, float y1, int life, float w) {
    if (!finite_(x0) || !finite_(y0) || !finite_(x1) || !finite_(y1)) return;
    Bolt *q = &b->bolt[b->bolt_head];
    b->bolt_head = (b->bolt_head + 1) % N_BOLT;
    b->rng = b->rng * 1664525u + 1013904223u;
    *q = (Bolt){ 1, 0, 0, (short)(life < 1 ? 1 : life), x0, y0, x1, y1, w, b->rng };
}
/* lightning out of a point to n points around it (radius r0..r1) */
static void bolts_around(Bot *b, float x, float y, int n, float r0, float r1, int life, float w) {
    for (int i = 0; i < n; i++) {
        float a = frand(b, 0, 6.2831853f), r = frand(b, r0, r1);
        bolt(b, x, y, x + cos_(a) * r, y + sin_(a) * r * 0.8f, life, w);
    }
}
static void decal(Bot *b, int kind, float x, float y, float w, int life) {
    if (!finite_(x) || !finite_(y)) return;
    Decal *q = &b->decal[b->decal_head];
    b->decal_head = (b->decal_head + 1) % N_DECAL;
    *q = (Decal){ 1, (unsigned char)kind, 0, (short)life, x, y, w };
}
static void flash(Bot *b, float a, int col) { if (a > b->flash) { b->flash = a; b->flash_col = col; } }

static void vfx_step(Bot *b) {
    for (int i = 0; i < N_PART; i++) {
        Part *p = &b->part[i];
        if (!p->on) continue;
        if (++p->t >= p->life) { p->on = 0; continue; }
        switch (p->kind) {
        case PT_SPARK: p->vy += 0.22f; p->vx *= 0.97f; break;
        case PT_CHIP: p->vy += 0.3f; p->vx *= 0.99f; p->rot += p->vrot; break;
        case PT_SMOKE: p->vx *= 0.96f; p->vy = p->vy * 0.96f - 0.03f; p->size += 0.025f; break;
        case PT_EXHAUST: p->vx *= 0.88f; p->vy *= 0.88f; p->size *= 0.94f; break;
        case PT_DUST: p->vx *= 0.9f; p->vy = p->vy * 0.9f - 0.01f; p->size += 0.02f; break;
        default: p->vx *= 0.96f; p->vy = p->vy * 0.96f + 0.02f; break;
        }
        p->x += p->vx; p->y += p->vy;
        if (!finite_(p->x) || !finite_(p->y)) { p->on = 0; continue; }
        if ((p->kind == PT_SPARK || p->kind == PT_CHIP) && b->ground_ok && p->vy > 0 && p->y > b->ground_y) {
            p->y = b->ground_y;                              /* off the floor */
            if (p->bounces++ < 2) { p->vy *= -0.35f; p->vx *= 0.6f; p->vrot *= 0.5f; }
            else { p->vy = 0; p->vx *= 0.5f; p->vrot = 0; }
        }
    }
    for (int i = 0; i < N_BOLT; i++) if (b->bolt[i].on && ++b->bolt[i].t >= b->bolt[i].life) b->bolt[i].on = 0;
    for (int i = 0; i < N_DECAL; i++) if (b->decal[i].on && ++b->decal[i].t >= b->decal[i].life) b->decal[i].on = 0;
    b->flash *= 0.72f;
    if (b->flash < 0.02f) b->flash = 0;
}
/* one straight stroke of light (thickness in px) */
static void stroke(CInstance *s, float x0, float y0, float x1, float y1, float px, int col, float a) {
    float dx = x1 - x0, dy = y1 - y0, len = __builtin_sqrtf(dx * dx + dy * dy);
    if (!(len > 0.5f) || len > 2000) return;
    spr(s, EMF_PIXEL, 0, x0, y0, len / 4.0f, px / 4.0f, screen_angle(dx, dy), col, a);
}
static void decals_draw(CInstance *s, Bot *b) {
    for (int pass = 0; pass < 2; pass++) {
        if (pass) blend(s, BM_ADD);
        for (int i = 0; i < N_DECAL; i++) {
            Decal *q = &b->decal[i];
            if (!q->on) continue;
            float u = (float)q->t / q->life, xs = q->w / 96.0f;
            int a = q->kind == DC_CRACK ? EMF_CRACK : EMF_SCORCH;
            float ys = q->kind == DC_CRACK ? 0.7f : 0.55f;
            if (!pass) spr(s, a, 0, q->x, q->y, xs, ys, 0, C_CHAR, 0.75f * (1 - u * u));          /* the char */
            else {
                float g = (1 - u) * (1 - u) * (1 - u);                                              /* glowing, cooling */
                spr(s, a, 0, q->x, q->y, xs, ys, 0, C_EMERALD, 0.9f * g);
                if (u < 0.12f) spr(s, a, 0, q->x, q->y, xs * 0.8f, ys * 0.8f, 0, C_WHITE, 1 - u / 0.12f);
            }
        }
        if (pass) blend(s, BM_NORMAL);
    }
}
static void vfx_draw(CInstance *s, Bot *b) {
    for (int i = 0; i < N_PART; i++) {                     /* smoke, dust, chips */
        Part *p = &b->part[i];
        if (!p->on || !(p->kind == PT_SMOKE || p->kind == PT_DUST || p->kind == PT_CHIP)) continue;
        float u = (float)p->t / p->life;
        if (p->kind == PT_CHIP)
            spr(s, EMF_CHIP, (float)((int)(p->rot * 1.27f) & 3), p->x, p->y, 1, 1, 0, C_WHITE, u > 0.8f ? (1 - u) * 5 : 1);
        else {
            float in = p->t < 4 ? (float)p->t / 4 : 1;
            spr(s, EMF_PUFF, (float)(i & 1), p->x, p->y, p->size, p->size, (float)(i * 47 % 360), p->col,
                (p->kind == PT_SMOKE ? 0.62f : 0.5f) * (1 - u) * in);
        }
    }
    blend(s, BM_ADD);
    for (int i = 0; i < N_PART; i++) {                     /* sparks, exhaust, plasma */
        Part *p = &b->part[i];
        if (!p->on || p->kind == PT_SMOKE || p->kind == PT_DUST || p->kind == PT_CHIP) continue;
        float u = (float)p->t / p->life;
        if (p->kind == PT_SPARK) {
            float sp = __builtin_sqrtf(p->vx * p->vx + p->vy * p->vy);
            int col = u < 0.3f ? C_WHITE : p->col;
            stroke(s, p->x, p->y, p->x - p->vx * 0.9f, p->y - p->vy * 0.9f, 1.4f, col, 1 - u * u);
            if (sp < 0.6f) spr(s, EMF_PIXEL, 0, p->x, p->y, 0.4f, 0.4f, 0, col, 1 - u);
        } else if (p->kind == PT_EXHAUST) {
            spr(s, EMF_GLOW, 0, p->x, p->y, p->size, p->size, 0, u < 0.25f ? C_HOT : p->col, 0.85f * (1 - u));
        } else {
            spr(s, EMF_GLOW, 0, p->x, p->y, 0.32f * p->size, 0.32f * p->size, 0, p->col, 0.7f * (1 - u));
            spr(s, EMF_EMBER, (float)((p->t / 4) & 3), p->x, p->y, 0.8f, 0.8f, 0, C_WHITE, 1 - u);
        }
    }
    for (int i = 0; i < N_BOLT; i++) {                     /* lightning: a jagged line that flickers */
        Bolt *q = &b->bolt[i];
        if (!q->on) continue;
        float dx = q->x1 - q->x0, dy = q->y1 - q->y0, len = __builtin_sqrtf(dx * dx + dy * dy);
        if (!(len > 2) || len > 1500) continue;
        float nx = -dy / len, ny = dx / len, px = q->x0, py = q->y0;
        unsigned h = q->seed ^ (unsigned)(q->t * 0x9e3779b1u);
        int segs = 4 + (int)(len / 14);
        if (segs > 10) segs = 10;
        for (int k = 1; k <= segs; k++) {
            h ^= h << 13; h ^= h >> 17; h ^= h << 5;
            float f = (float)k / segs, j = k == segs ? 0 : ((float)(h % 1000) / 1000.0f - 0.5f) * len * 0.24f;
            float qx = q->x0 + dx * f + nx * j, qy = q->y0 + dy * f + ny * j;
            stroke(s, px, py, qx, qy, q->w * 3.0f, C_EMERALD, 0.4f);
            stroke(s, px, py, qx, qy, q->w, C_WHITE, 0.95f);
            px = qx; py = qy;
        }
    }
    blend(s, BM_NORMAL);
}

/* ---- plasma orbs (the air shot, the drones' bolts): they fly, and burst where they meet the opponent or
   the floor - the hit is made there (the way Grey's projectiles work) ------------------------------------ */
static void orb_fire(Bot *b, float x, float y, float vx, float vy, double dmg, int kind, int life) {
    if (!finite_(x) || !finite_(y)) return;
    int k = 0;
    for (int i = 0; i < N_ORB; i++) { if (!b->orb[i].on) { k = i; break; } if (b->orb[i].t > b->orb[k].t) k = i; }
    b->orb[k] = (Orb){ 1, 0, life, kind, x, y, vx, vy, dmg };
}
static void hit_at(CInstance *s, float x, float y, int mask, float xs, float ys, double dmg, double hf, double vf,
                   bool knock, double stun, bool defend, bool fallen, int dur) {
    Hit h = { dmg, hf, vf, stun, dur, xs, ys, mask, knock, defend, fallen, knock ? SPR_HIT_5 : SPR_HIT_3, 0, 0, 0 };
    spawn_hit(s, x, y, &h);
}
static void orb_step(CInstance *s, Bot *b) {
    int tid = -1;
    CInstance *e = 0;
    for (int i = 0; i < N_ORB; i++) if (b->orb[i].on) { e = nearest_enemy(s, &tid, 2000, 2000); break; }
    float ex = e ? (float)sget(e, &g_VAR_x) : 0, ey = e ? (float)sget(e, &g_VAR_y) - 26 : 0;
    for (int i = 0; i < N_ORB; i++) {
        Orb *o = &b->orb[i];
        if (!o->on) continue;
        o->t++;
        if (o->kind == ORB_SHOT) o->vy += 0.08f;
        o->x += o->vx; o->y += o->vy;
        if (!finite_(o->x) || !finite_(o->y) || o->t > o->life) { o->on = 0; continue; }
        bool met = e && o->t > 1 && absf_(ex - o->x) < 16 && absf_(ey - o->y) < 30;
        bool floor = b->ground_ok && o->vy > 0 && o->y >= b->ground_y - 3;
        if (!met && !floor) continue;
        o->on = 0;
        float hy = met ? o->y : b->ground_y - 12;
        if (o->kind == ORB_SHOT) {                              /* the mortar: splashes */
            hit_at(s, o->x, hy, SPR_MASK32, 1.5f, 1.2f, o->dmg, o->vx > 0 ? 2.5 : -2.5, -2.0, false, 18, true, false, 3);
            fx(b, EMF_BURST, o->x, hy, 1.3f, 1.3f, 0, 2, 1, C_WHITE);
            if (floor) fx(b, EMF_SHOCK, o->x, b->ground_y, 0.5f, 0.5f, 0, 2, 1, C_WHITE);
            camera_shake(0.5);
        } else {                                                /* a drone's bolt (its own fire: a lighter shot) */
            float k = o->kind == ORB_SUPPORT ? 0.9f : 1.0f;
            hit_at(s, o->x, hy, SPR_MASK24, k, k, o->dmg, o->vx > 0 ? 1.5 : -1.5, -1.0, false, 12, true, false, 3);
            fx(b, EMF_SPARK, o->x, hy, 1.2f * k, 1.2f * k, 0, 2, 1, C_WHITE);
        }
    }
}
static void orb_draw(CInstance *s, Bot *b) {
    blend(s, BM_ADD);
    for (int i = 0; i < N_ORB; i++) {
        Orb *o = &b->orb[i];
        if (!o->on) continue;
        float k = o->kind == ORB_SHOT ? 1.0f : 0.7f;
        spr(s, EMF_GLOW, 0, o->x, o->y, 0.9f * k, 0.9f * k, 0, C_EMERALD, 0.6f);
        spr(s, EMF_ORB, (float)((o->t / 3) % 4), o->x, o->y, k, k, 0, C_WHITE, 1);
        spr(s, EMF_ORB, (float)((o->t / 3 + 2) % 4), o->x - o->vx * 1.5f, o->y - o->vy * 1.5f, k * 0.7f, k * 0.7f, 0, C_WHITE, 0.4f);
    }
    blend(s, BM_NORMAL);
}

/* ---- events: create, face, destroy ------------------------------------------------------------------- */
static void state_strip(CInstance *s, Bot *b, YYVAR *v, int a) {
    int sp = g_espr[body(b, a)] >= 0 ? g_espr[body(b, a)] : g_espr[a];
    iset(s, v, sp >= 0 ? sp : SPR_FALLBACK);
}
/* the framework's state strips (stand, walk ...): normal or OVERDRIVE. (No table of variable pointers:
   the blob must not carry absolute relocations.) */
static void state_strips(CInstance *s, Bot *b) {
    state_strip(s, b, &g_VAR_spr_stand, EM_STAND); state_strip(s, b, &g_VAR_spr_crouch, EM_CROUCH);
    state_strip(s, b, &g_VAR_spr_charge, EM_CHARGE); state_strip(s, b, &g_VAR_spr_walk, EM_WALK);
    state_strip(s, b, &g_VAR_spr_run, EM_RUN); state_strip(s, b, &g_VAR_spr_jump, EM_JUMP);
    state_strip(s, b, &g_VAR_spr_fall, EM_FALL); state_strip(s, b, &g_VAR_spr_defend, EM_GUARD);
    state_strip(s, b, &g_VAR_spr_hurt, EM_HURT); state_strip(s, b, &g_VAR_spr_hurtup, EM_HURTUP);
    state_strip(s, b, &g_VAR_spr_hurtdown, EM_HURTDOWN); state_strip(s, b, &g_VAR_spr_fallen, EM_FALLEN);
}
void emerald_create(CInstance *s, CInstance *o) {
    load_assets(s);
    gml_Object_o_parent_character_Create_0(s, o);        /* event_inherited() */
    Bot *b = slot(s, true);
    bot_reset(b, s);                                      /* fresh state even if a stale slot matched */
    iset(s, &g_VAR_parent, 0);
    iset_b(s, &g_VAR_local_runleft, false);
    iset(s, &g_VAR_combo_next, -1);
    iset_b(s, &g_VAR_combo_nextcombo, false);
    iset_b(s, &g_VAR_has_voice, false);
    iset_b(s, &g_VAR_is_speaking, false);
    iset(s, &g_VAR_current_voice_audio, -1);
    iset(s, &g_VAR_img_voice, 0);
    RValue *name = var_slot_w(s, g_VAR_char_name.id);
    rv_free(name);
    YYCreateString(name, "Emerald Bot");
    iset(s, &g_VAR_stats_hp, 3400);
    iset(s, &g_VAR_stats_dmg, 64);
    iset(s, &g_VAR_stats_walkspd, 3.5);
    iset(s, &g_VAR_stats_airdashspd, 9.5);
    iset(s, &g_VAR_stats_runspd, 8.0);
    iset(s, &g_VAR_stats_jumpforce, -7.8);
    iset(s, &g_VAR_snd_jump, SND_JUMP);
    iset(s, &g_VAR_snd_transform, SND_JUMP);
    iset(s, &g_VAR_hp_draw_y, 74);
    iset(s, &g_VAR_hp_width, 44);
    iset(s, &g_VAR_hp_height, 5);
    iset(s, &g_VAR_energy_skill1_cost, 38);
    iset(s, &g_VAR_energy_skill2_cost, 46);
    state_strips(s, b);
    iset(s, &g_VAR_spr_transform, -1);
    iset(s, &g_VAR_spr_mask_stand, SPR_MASK_STAND);
    iset(s, &g_VAR_spr_mask_crouch, SPR_MASK_CROUCH);
    iset(s, &g_VAR_imgindex_aura, 0);
    iset(s, &g_VAR_img_index_aura, 0);
    iset(s, &g_VAR_ef_img_aura, 2);
    bset(s, &g_VAR_sprite_index, g_espr[EM_STAND] >= 0 ? g_espr[EM_STAND] : SPR_FALLBACK);
    bset(s, &g_VAR_mask_index, SPR_MASK_STAND);
    bset(s, &g_VAR_image_speed, IMG_SPEED);
    bset_i(s, &g_VAR_alarm, 0, 1);
}

/* alarm[0]: the controller exists now: its HUD face */
void emerald_face(CInstance *s, CInstance *o) {
    (void)o;
    if (parent_ok(s) && g_espr[EM_FACE] >= 0) pset(s, &g_VAR_spr_face, g_espr[EM_FACE]);
}

/* ---- the moves ---------------------------------------------------------------------------------------- */
/* an attack strip, played once at `speed` frames a step and held on its last frame (faster in OVERDRIVE) */
static void show(CInstance *s, Bot *b, int a, float speed) {
    b->anim = -1;
    if (g_espr[body(b, a)] < 0) return;
    bset(s, &g_VAR_sprite_index, g_espr[body(b, a)]);
    bset(s, &g_VAR_image_index, 0);
    bset(s, &g_VAR_image_speed, 0);
    b->anim = a; b->anim_t = 0; b->anim_spd = b->od ? speed * 1.2f : speed;
}
/* a strip frame chosen by the move itself */
static void pose(CInstance *s, Bot *b, int a, int frame) {
    if (g_espr[body(b, a)] < 0) return;
    bset(s, &g_VAR_sprite_index, g_espr[body(b, a)]);
    bset(s, &g_VAR_image_index, frame);
    bset(s, &g_VAR_image_speed, 0);
}
static void recover(CInstance *s, int frames, int next) {
    bset_i(s, &g_VAR_alarm, 2, frames);
    iset(s, &g_VAR_combo_next, next);
}
static void act(Bot *b, int move, int delay) {
    b->act_move = move;
    b->act_t = b->od && delay > 2 ? delay - 1 : delay;   /* (OVERDRIVE: a step sooner) */
}
static bool running(CInstance *s) {
    if (pget(s, &g_VAR_is_running) > 0.5) return true;
    double hs = sget(s, &g_VAR_hspeed);
    return (hs < 0 ? -hs : hs) > iget(s, &g_VAR_stats_walkspd) + 0.8;
}
/* a small step-in so the blow connects (the CPU swings from ~50 px): only toward an opponent close in front
   (or right behind: it turns), at most 44 px over 6 steps; `extra` is the move's own push when nobody is near */
static void home(CInstance *s, Bot *b, float extra) {
    b->lunge_t = 0;
    int tid = -1;
    float push = extra;
    CInstance *e = nearest_enemy(s, &tid, 110, 60);
    if (e) {
        float dx = (float)sget(e, &g_VAR_x) - sx_(s), adx = absf_(dx);
        if (dx * b->dir < 0) {
            if (adx <= 30) { b->dir = -b->dir; bset(s, &g_VAR_image_xscale, b->dir); }
            else e = 0;
        }
        if (e) { push = adx - 34; if (push > 44) push = 44; if (push < 0) push = 0; }
    }
    if (push <= 0.5f) return;
    b->lunge_t = 6; b->lunge_v = b->dir * push / 6;
}
/* a blow that rides along with the bot (o_mask_hit follows it at xx / yy) */
static void hit(CInstance *s, Bot *b, float hx, float hy, int mask, float xs, float ys, double mul, double hf, double vf,
                bool knock, double stun, int hit_spr) {
    float d = facing(s);
    Hit h = { my_dmg(s, b) * mul, d * hf, vf, stun, 5, xs, ys, mask, knock, 1, 0, hit_spr, 1, d * hx, hy };
    spawn_hit(s, sx_(s) + d * hx, sy_(s) + hy, &h);
    if (b->od) fx(b, EMF_BURST, sx_(s) + d * hx, sy_(s) + hy, 0.7f, 0.7f, 0, 1, 1, C_HOT);   /* every blow flares */
}

static void ult_release(CInstance *s, Bot *b);
static void grab_release(Bot *b) {
    if (b->gr_id >= 0 || b->gr_ctrl >= 0) hold_fighter(b->gr_id, b->gr_ctrl, false, 0, 0, 0);
    b->gr_id = -1; b->gr_ctrl = -1;
}
/* a move ends early (hurt, a new blow, destroyed, the window closed): let go of whatever it holds */
static void end_move(CInstance *s, Bot *b) {
    if (b->move == MV_ULT) { ult_release(s, b); return; }
    if (b->move == MV_GRAB) grab_release(b);
    if (b->move == MV_OD) {
        CInstance *mc = own_ctrl(s, b);
        untouchable(s, b, false);
        if (mc) fight_set_bool(mc, &g_VAR_is_attacking, false);
    }
    b->move = MV_NONE;
}

void emerald_destroy(CInstance *s, CInstance *o) {
    Bot *b = slot(s, false);
    if (b) {
        end_move(s, b);
        untouchable(s, b, false);
        CInstance *mc = own_ctrl(s, b);                   /* (a fighter made for this controller later starts free) */
        if (mc) fight_set_bool(mc, &g_VAR_is_attacking, false);
        b->inst = 0;
    }
    gml_Object_o_parent_character_Destroy_0(s, o);
}

static void start_stomp(CInstance *s, Bot *b);
static void start_dive(CInstance *s, Bot *b);
static void start_rail(CInstance *s, Bot *b);
static void start_drones(CInstance *s, Bot *b);
static void start_charge(CInstance *s, Bot *b);
static void start_grab(CInstance *s, Bot *b);

static void bot_combo(CInstance *s, int move) {
    Bot *b = slot(s, true);
    iset_b(s, &g_VAR_combo_nextcombo, false);
    if (!parent_ok(s) || online_mode()) { recover(s, 1, -1); return; }
    if (b->move == MV_ULT || b->move == MV_OD) return;    /* (they own the bot; see emerald_alarm3) */
    if (b->move != MV_NONE) end_move(s, b);               /* the next blow takes over */
    b->dir = facing(s);
    b->act_t = 0;
    bool air = in_air(s);
    switch (move) {
    /* attack A: plasma fists (running: Rocket Charge) */
    case 1:
        if (!air && running(s)) { start_charge(s, b); break; }
        show(s, b, EM_A1, 0.42f); recover(s, 13, 2); act(b, 1, 4); home(s, b, 8); play_mine(s, ES_SERVO); break;
    case 2: show(s, b, EM_A2, 0.42f); recover(s, 13, 3); act(b, 2, 4); home(s, b, 10); play_mine(s, ES_SERVO); break;
    case 3: show(s, b, EM_A3, 0.36f); recover(s, 18, 4); act(b, 3, 8); home(s, b, 6); play(s, SND_WOOSH2); break;
    case 4: show(s, b, EM_A4, 0.38f); recover(s, 30, -1); act(b, 4, 7); home(s, b, 6); play_mine(s, ES_THRUST); break;
    /* attack B: the forearm blade (running: Magnetic Grapple) */
    case 50:
        if (!air && running(s)) { start_grab(s, b); break; }
        show(s, b, EM_B1, 0.42f); recover(s, 15, 51); act(b, 50, 4); home(s, b, 14); play_mine(s, ES_BLADE); break;
    case 51: show(s, b, EM_B2, 0.42f); recover(s, 16, 52); act(b, 51, 4); home(s, b, 6); play_mine(s, ES_BLADE); break;
    case 52: show(s, b, EM_B3, 0.45f); recover(s, 24, 53); b->move = MV_SAW; b->t = 0; home(s, b, 6); play_mine(s, ES_BLADE); break;
    case 53: start_stomp(s, b); break;
    /* crouching */
    case 10: show(s, b, EM_CA, 0.42f); recover(s, 16, -1); act(b, 10, 4); play_mine(s, ES_SERVO); break;
    case 60: show(s, b, EM_CB, 0.36f); recover(s, 22, -1); act(b, 60, 8); play(s, SND_WOOSH2); break;
    /* in the air */
    case 11: show(s, b, EM_AA, 0.42f); recover(s, 18, -1); act(b, 11, 5); play_mine(s, ES_SERVO); break;
    case 61: start_dive(s, b); break;
    /* skills */
    case 100: start_rail(s, b); break;
    case 110: start_drones(s, b); break;
    default: recover(s, 1, -1); break;                   /* unknown: end the attack cleanly */
    }
}

/* the strike frame of a blow */
static void combo_active(CInstance *s, Bot *b, int move) {
    float d = facing(s), x = sx_(s), y = sy_(s);
    b->dir = d;
    switch (move) {
    case 1:                                              /* Plasma Jab */
        hit(s, b, 28, -40, SPR_MASK32, 1.0f, 1.0f, 0.9, 2.5, -1, false, 19, SPR_HIT_1);
        fx(b, EMF_BURST, x + d * 34, y - 40, 0.8f, 0.8f, 0, 2, 1, C_WHITE);
        break;
    case 2:                                              /* Piston Cross */
        hit(s, b, 26, -38, SPR_MASK32, 1.0f, 1.0f, 1.0, 3, -1.5, false, 19, SPR_HIT_1);
        fx(b, EMF_BURST, x + d * 30, y - 38, 0.9f, 0.9f, 0, 2, 1, C_WHITE);
        break;
    case 3:                                              /* Twin Hammer: both fists into the floor */
        hit(s, b, 30, -24, SPR_MASK32, 1.3f, 1.1f, 1.35, 3.5, -2, false, 24, SPR_HIT_3);
        fx(b, EMF_SHOCK, x + d * 30, y, d * 0.6f, 0.6f, 0, 2, 1, C_WHITE);
        fx(b, EMF_BURST, x + d * 36, y - 22, 1.0f, 1.0f, 0, 2, 1, C_WHITE);
        dust(b, x + d * 30, y, 6, 0.8f); chips(b, x + d * 30, y - 2, d, 3);
        decal(b, DC_CRACK, x + d * 30, y, 44, 180);
        camera_shake(1);
        play(s, SND_STRONG2);
        break;
    case 4:                                              /* Rocket Uppercut: the launcher */
        hit(s, b, 16, -54, SPR_MASK32, 1.2f, 1.6f, 1.9, 2.5, -9.5, true, 0, SPR_HIT_5);
        fx(b, EMF_BURST, x + d * 10, y - 72, 1.3f, 1.3f, 0, 2, 1, C_WHITE);
        if (!in_air(s)) bset(s, &g_VAR_vspeed, -4.5);    /* the thrusters lift it (after the step: it leaves) */
        camera_shake(1.5);
        play(s, SND_STRONG2);
        break;
    case 50:                                             /* Arc Blade */
        hit(s, b, 32, -40, SPR_MASK32, 1.3f, 1.3f, 1.0, 3, -1, false, 21, SPR_HIT_3);
        fx(b, EMF_ARC, x + d * 16, y - 38, d * 0.95f, 0.95f, 0, 2, 1, C_WHITE);
        break;
    case 51:                                             /* Reverse Arc: pops them up */
        hit(s, b, 30, -46, SPR_MASK32, 1.3f, 1.4f, 1.1, 2, -5, false, 22, SPR_HIT_3);
        fx(b, EMF_ARC, x + d * 16, y - 42, d * 0.95f, -0.95f, 0, 2, 1, C_WHITE);
        break;
    case 10:                                             /* Plasma Jet: a short beam from the crouch */
        hit(s, b, 50, -30, SPR_MASK24, 2.2f, 0.8f, 0.9, 2.5, -1.5, false, 22, SPR_HIT_1);
        fx(b, EMF_RAIL_BODY, x + d * 36, y - 31, d * 2.0f, 0.6f, 0, 2, 1, C_WHITE);
        fx(b, EMF_BURST, x + d * 38, y - 31, 0.7f, 0.7f, 0, 2, 1, C_WHITE);
        for (int k = 0; k < 4; k++) motes(b, x + d * (44 + 14 * k), y - 31, 1, 0.6f);
        play_mine(s, ES_PEW);
        break;
    case 60:                                             /* Pulse Slam: a ring of force */
        hit(s, b, 10, -14, SPR_MASK64, 1.8f, 1.0f, 1.2, 5, -5, true, 0, SPR_HIT_5);
        fx(b, EMF_SHOCK, x, y, 1.1f, 0.9f, 0, 2, 1, C_WHITE);
        fx(b, EMF_EMP, x + d * 6, y - 14, 0.45f, 0.35f, 0, 2, 1, C_WHITE);
        dust(b, x, y, 12, 1.2f); decal(b, DC_SCORCH, x, y, 70, 200);
        bolts_around(b, x + d * 6, y - 14, 4, 24, 44, 3, 1.0f);
        camera_shake(1.5);
        play_mine(s, ES_EMP);
        break;
    case 11: {                                           /* Plasma Orb: a mortar shot at the floor ahead */
        float mx, my;
        point_of(EM_AA, 2, 0, &mx, &my);
        orb_fire(b, x + d * mx, y + my, d * 4.6f, 3.4f, my_dmg(s, b) * 0.95, ORB_SHOT, 60);
        fx(b, EMF_BURST, x + d * mx, y + my, 0.7f, 0.7f, 0, 2, 1, C_WHITE);
        play_mine(s, ES_PEW);
        break;
    }
    default: break;
    }
}

/* Saw Spin: three cuts while it turns */
static void saw_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = facing(s), x = sx_(s), y = sy_(s);
    if (t == 3 || t == 9 || t == 15) {
        bool last = t == 15;                             /* the last cut holds them for the stomp */
        hit(s, b, 24, -38, SPR_MASK32, 1.5f, 1.4f, last ? 0.75 : 0.55, last ? 4 : 1.5, last ? -3 : -1, false, last ? 28 : 16, SPR_HIT_3);
        fx(b, EMF_ARC, x + d * 6, y - 34, d * 1.05f, (t / 6) % 2 ? -1.05f : 1.05f, 0, 1, 1, C_WHITE);
        if (!last) play_mine(s, ES_BLADE);
    }
    if (t >= 18) b->move = MV_NONE;
}

/* Meteor Stomp: a crouch, a thruster jump forward, the slam, a shockwave along the floor */
static void start_stomp(CInstance *s, Bot *b) {
    pose(s, b, EM_B4, 0);
    recover(s, 60, -1);
    b->move = MV_STOMP; b->t = 0; b->was_air = 0; b->land_t = 0;
    play(s, SND_WOOSH2);
}
static void stomp_land(CInstance *s, Bot *b) {
    float d = facing(s), x = sx_(s), y = sy_(s);
    hit_at(s, x + d * 12, y - 14, SPR_MASK64, 2.4f, 1.0f, my_dmg(s, b) * 2.0, d * 6, -6, true, 0, true, true, 5);
    fx(b, EMF_SHOCK, x, y, 1.6f, 1.2f, 0, 2, 1, C_WHITE);
    fx(b, EMF_BURST, x + d * 30, y - 6, 2.0f, 1.2f, 0, 2, 1, C_WHITE);
    decal(b, DC_SCORCH, x + d * 12, y, 110, 260); decal(b, DC_CRACK, x + d * 12, y, 90, 260);
    dust(b, x + d * 12, y, 16, 1.6f); chips(b, x + d * 20, y - 4, d, 4); chips(b, x, y - 4, -d, 2);
    sparks(b, x + d * 20, y - 4, d, 10, 3.2f, C_HOT); sparks(b, x, y - 4, -d, 6, 2.6f, C_HOT);
    flash(b, 0.25f, C_EMERALD);
    camera_shake(2.5);
    play(s, SND_STRONG2);
    b->land_t = b->t;
    bset(s, &g_VAR_hspeed, 0);
    bset_i(s, &g_VAR_alarm, 2, 16);
}
static void stomp_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = facing(s);
    bool air = in_air(s);
    int frame;
    if (air) b->was_air = 1;
    if (b->land_t) frame = 6 + (t - b->land_t) / 4;
    else if (t < 6) frame = t / 3;
    else if (t == 6) {                                   /* lift-off (after the step: it leaves the floor) */
        bset(s, &g_VAR_vspeed, -6.2);
        play_mine(s, ES_THRUST);
        frame = 3;
    } else {
        double vs = sget(s, &g_VAR_vspeed);
        frame = vs < -2 ? 3 : (vs < 1.5 ? 4 : 5);
        if (air) {
            bset(s, &g_VAR_hspeed, d * 2.6);             /* carried forward by the thrusters */
            if (t >= 15 && vs < 7.5) bset(s, &g_VAR_vspeed, 7.5);     /* the slam */
            if (t % 3 == 0) fx(b, EMF_SPARK, sx_(s) - d * 8, sy_(s) - 4, 1, 1, 0, 2, 1, C_WHITE);
        } else if (b->was_air || t > 12) {
            stomp_land(s, b);
            frame = 6;
        }
    }
    if (frame > 9) frame = 9;
    pose(s, b, EM_B4, frame);
    if (t > 70 || (b->land_t && t - b->land_t >= 16)) b->move = MV_NONE;
}

/* Thruster Dive: a diving kick from the air */
static void start_dive(CInstance *s, Bot *b) {
    pose(s, b, EM_AB, 0);
    recover(s, 34, -1);
    b->move = MV_DIVE; b->t = 0;
    play_mine(s, ES_THRUST);
}
static void dive_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = facing(s), x = sx_(s), y = sy_(s);
    bool air = in_air(s);
    pose(s, b, EM_AB, t / 3 < 4 ? t / 3 : 4);
    if (air && t >= 3) {
        if (sget(s, &g_VAR_vspeed) < 6.5) bset(s, &g_VAR_vspeed, 6.5);
        bset(s, &g_VAR_hspeed, d * 5.0);
        if ((t - 4) % 5 == 0) hit(s, b, 16, -10, SPR_MASK32, 1.2f, 1.1f, 1.2, 5, -4, true, 0, SPR_HIT_3);
        if (t % 2 == 0) fx(b, EMF_SPARK, x - d * 10, y - 34, 0.8f, 0.8f, 0, 2, 1, C_WHITE);
    }
    if (!air && t > 2) {                                  /* touched down */
        fx(b, EMF_SHOCK, x, y, 0.8f, 0.7f, 0, 2, 1, C_WHITE);
        dust(b, x, y, 8, 1.0f); decal(b, DC_SCORCH, x + d * 8, y, 50, 160);
        bset(s, &g_VAR_hspeed, 0);
        bset_i(s, &g_VAR_alarm, 2, 8);
        b->move = MV_NONE;
    } else if (t > 40) b->move = MV_NONE;
}

/* Rocket Charge (running + A): a shoulder tackle on full thrust - three hits, the last knocks down */
static void start_charge(CInstance *s, Bot *b) {
    b->move = MV_CHARGE; b->t = 0; b->dir = facing(s);
    pose(s, b, EM_DASH, 0);
    recover(s, 32, -1);
    b->lunge_t = 0;
    play_mine(s, ES_THRUST);
}
static void charge_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = b->dir, x = sx_(s), y = sy_(s);
    int frame = t < 5 ? t / 3 : (t < 22 ? 2 + (t - 5) / 6 : 5 + (t - 22) / 4);
    pose(s, b, EM_DASH, frame > 7 ? 7 : frame);
    if (t >= 5 && t < 22) {
        bset(s, &g_VAR_hspeed, d * (b->od ? 10.0 : 8.5));
        if (t % 2 == 0) {
            BFx *f = fx(b, EMF_SPARK, x - d * 20, y - 30 + frand(b, -8, 8), 1, 1, 0, 2, 1, C_WHITE);
            if (f) f->vx = -d * 2.5f;
            part(b, PT_DUST, x - d * 10, y - 1, -d * frand(b, 1.0f, 2.5f), -frand(b, 0.2f, 0.8f), 26, 0.6f, C_DUST);
        }
        if (t == 8 || t == 13 || t == 18) {
            bool last = t == 18;
            hit(s, b, 20, -30, SPR_MASK32, 1.4f, 1.5f, last ? 1.4 : 0.6, last ? 7 : 3, last ? -6 : -1.5, last, 18,
                last ? SPR_HIT_5 : SPR_HIT_3);
            fx(b, EMF_BURST, x + d * 26, y - 32, 1.0f, 1.0f, 0, 2, 1, C_WHITE);
            if (last) { camera_shake(2); play(s, SND_STRONG2); }
        }
    } else bset(s, &g_VAR_hspeed, 0);
    if (t >= 30) b->move = MV_NONE;
}

/* Magnetic Grapple (running + B): the claw flies out on its cable; a catch is reeled in, lifted overhead and
   slammed into the floor. A grab: guarding doesn't stop it; someone who can't be hurt can't be caught. */
static void start_grab(CInstance *s, Bot *b) {
    b->move = MV_GRAB; b->t = 0; b->gr_phase = GR_WIND; b->gr_t = 0; b->gr_id = -1; b->gr_ctrl = -1;
    b->dir = facing(s);
    pose(s, b, EM_GRAB, 0);
    recover(s, 90, -1);                                   /* (it ends itself sooner) */
    bset(s, &g_VAR_hspeed, 0);
    b->lunge_t = 0;
    play(s, SND_WOOSH2);
}
static void grab_hand(CInstance *s, Bot *b, int frame, float *hx, float *hy) {
    float px, py;
    point_of(EM_GRAB, frame, 0, &px, &py);
    *hx = sx_(s) + b->dir * px; *hy = sy_(s) + py;
}
static void grab_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = b->dir, x = sx_(s), y = sy_(s);
    int frame = 1;
    bset(s, &g_VAR_hspeed, 0);
    b->gr_t++;
    switch (b->gr_phase) {
    case GR_WIND:
        frame = t < 4 ? 1 : 2;
        if (t >= GR_FIRE_T) {
            grab_hand(s, b, 3, &b->gr_x, &b->gr_y);
            b->gr_vx = d * 11.0f;
            b->gr_phase = GR_FLY; b->gr_t = 0;
            play_mine(s, ES_CLAW);
        }
        break;
    case GR_FLY: {
        frame = 3;
        b->gr_x += b->gr_vx;
        int tid = -1;
        CInstance *e = nearest_enemy(s, &tid, 260, 120);
        if (e) {
            CInstance *pc = fight_parent(e);
            float ex = (float)sget(e, &g_VAR_x), ey = (float)sget(e, &g_VAR_y) - 30;
            bool open = pc && fight_get(pc, &g_VAR_can_gethurt) > 0.5;
            if (open && absf_(ex - b->gr_x) < 16 && absf_(ey - b->gr_y) < 34) {
                b->gr_id = tid; b->gr_ctrl = (int)sget(pc, &g_VAR_id);
                b->gr_fx = ex;
                b->gr_phase = GR_REEL; b->gr_t = 0;
                hold_fighter(b->gr_id, b->gr_ctrl, true, ex, 0, 1);
                fx(b, EMF_SPARK, b->gr_x, b->gr_y, 1.4f, 1.4f, 0, 2, 1, C_WHITE);
                sparks(b, b->gr_x, b->gr_y, -d, 8, 2.4f, C_HOT);
                play_mine(s, ES_LOCK);
                break;
            }
        }
        if (b->gr_t >= GR_FLY_MAX || absf_(b->gr_x - x) > 190) { b->gr_phase = GR_MISS; b->gr_t = 0; }
        break;
    }
    case GR_REEL: {                                       /* reeled in along the floor */
        frame = 5;
        if (b->gr_t % 3 == 0) part(b, PT_DUST, b->gr_x, y - 1, -d * frand(b, 0.5f, 1.5f), -0.3f, 22, 0.6f, C_DUST);
        float k = (float)b->gr_t / GR_REEL_T, hx = b->gr_fx + (x + d * 26 - b->gr_fx) * (k > 1 ? 1 : k);
        hold_fighter(b->gr_id, b->gr_ctrl, true, hx, y, 2);
        b->gr_x = hx; b->gr_y = y - 30;
        if (b->gr_t >= GR_REEL_T) { b->gr_phase = GR_LIFT; b->gr_t = 0; play(s, SND_WOOSH2); }
        break;
    }
    case GR_LIFT: {                                       /* up overhead */
        frame = b->gr_t < 4 ? 7 : 8;
        float k = b->gr_t < 6 ? (float)b->gr_t / 6 : 1, hx = x + d * (26 - 20 * k), hy = y - 64 * k;
        hold_fighter(b->gr_id, b->gr_ctrl, true, hx, hy, 2);
        b->gr_x = hx; b->gr_y = hy - 30;
        if (b->gr_t >= GR_LIFT_T) { b->gr_phase = GR_SLAM; b->gr_t = 0; }
        break;
    }
    case GR_SLAM:                                         /* down into the floor in front */
        frame = b->gr_t < 3 ? 9 : (b->gr_t < 8 ? 10 : 11);
        if (b->gr_t == 2) {
            float hx = x + d * 30;
            hold_fighter(b->gr_id, b->gr_ctrl, true, hx, y, 2);
            grab_release(b);                              /* let go: the blow carries them off */
            hit_at(s, hx, y - 20, SPR_MASK64, 1.0f, 1.2f, my_dmg(s, b) * 2.4, d * 5, -7, true, 0, false, true, 4);
            fx(b, EMF_SHOCK, hx, y, 1.4f, 1.1f, 0, 2, 1, C_WHITE);
            decal(b, DC_CRACK, hx, y, 80, 240); dust(b, hx, y, 14, 1.4f); chips(b, hx, y - 4, d, 4);
            sparks(b, hx, y - 6, d, 10, 3.0f, C_HOT); flash(b, 0.2f, C_EMERALD);
            fx(b, EMF_BURST, hx, y - 10, 2.2f, 1.4f, 0, 2, 1, C_WHITE);
            camera_shake(2.5);
            play(s, SND_STRONG2);
        }
        if (b->gr_t >= 16) { b->move = MV_NONE; bset_i(s, &g_VAR_alarm, 2, 2); }
        break;
    case GR_MISS: {                                       /* nothing caught: the claw comes home */
        frame = 4;
        float hx, hy;
        grab_hand(s, b, 4, &hx, &hy);
        b->gr_x += (hx - b->gr_x) * 0.35f; b->gr_y += (hy - b->gr_y) * 0.35f;
        if (b->gr_t >= 10) { b->move = MV_NONE; bset_i(s, &g_VAR_alarm, 2, 6); }
        break;
    }
    default: break;
    }
    pose(s, b, EM_GRAB, frame > 11 ? 11 : frame);
}
static void grab_draw(CInstance *s, Bot *b) {
    if (b->gr_phase == GR_WIND || b->gr_phase == GR_SLAM) return;
    float hx, hy;
    grab_hand(s, b, 3, &hx, &hy);
    float dx = b->gr_x - hx, dy = b->gr_y - hy;
    float len = __builtin_sqrtf(dx * dx + dy * dy);
    if (!finite_(len) || len > 400) return;
    int n = (int)(len / 8);
    for (int i = 0; i < n && i < 50; i++) {               /* the cable */
        float k = (float)i / (len > 1 ? len / 8 : 1);
        spr(s, EMF_CABLE, (float)((b->clock + i) % 4), hx + dx * k, hy + dy * k, 1, 1, screen_angle(dx, dy), C_WHITE, 1);
    }
    spr(s, EMF_CLAW, b->gr_phase == GR_FLY || b->gr_phase == GR_MISS ? 0 : 1, b->gr_x, b->gr_y, b->dir * 1.3f, 1.3f, 0, C_WHITE, 1);
    blend(s, BM_ADD);
    spr(s, EMF_GLOW, 0, b->gr_x, b->gr_y, 0.5f, 0.5f, 0, C_EMERALD, 0.6f);
    blend(s, BM_NORMAL);
}

/* ---- skill 1: RAIL CANNON (OVERDRIVE: seven hits, a heavier beam) ------------------------------------ */
static int rail_frame(int t);
static void start_rail(CInstance *s, Bot *b) {
    b->move = MV_RAIL; b->t = 0; b->dir = facing(s); b->rail_hits = 0; b->rail_len = 0;
    b->instant = instant_powers(s);
    if (b->instant) b->t = RAIL_FIRE - 1;                         /* it fires next frame */
    pose(s, b, EM_RAIL, rail_frame(b->t));
    recover(s, RAIL_END + 6, -1);
    bset(s, &g_VAR_hspeed, 0);
    b->lunge_t = 0;
    play_mine(s, ES_SERVO);
}
static int rail_frame(int t) {
    /* the strip: the cannon forms (0-3), charges (4-7, pulsing), fires (8-10), recovers (11-13) */
    int f = t < RAIL_CHARGE ? t / 3 : (t < RAIL_FIRE ? 4 + ((t - RAIL_CHARGE) / 7) % 4
                                     : (t < RAIL_FIRE + 9 ? 8 + (t - RAIL_FIRE) / 3 : 11 + (t - RAIL_FIRE - 9) / 9));
    return f > 13 ? 13 : f;
}
static void rail_muzzle(CInstance *s, Bot *b, float *mx, float *my) {
    float px, py;
    point_of(EM_RAIL, rail_frame(b->t), 0, &px, &py);
    *mx = sx_(s) + b->dir * (px + 2); *my = sy_(s) + py;
}
static void rail_beam(CInstance *s, Bot *b, int t, float mx, float my, float d, float len, int *done);
static void rail_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float d = b->dir, mx, my;
    pose(s, b, EM_RAIL, rail_frame(t));
    rail_muzzle(s, b, &mx, &my);
    if (t == RAIL_CHARGE) play_mine(s, ES_RAILCHARGE);
    if (t > RAIL_CHARGE && t < RAIL_FIRE && t % 3 == 0)        /* sparks drawn into the muzzle */
        fx(b, EMF_SPARK, mx + d * (float)(10 + (t * 7) % 18), my + (float)((t * 13) % 21 - 10), 1, 1, 0, 2, 1, C_WHITE);
    if (t > RAIL_CHARGE + 6 && t < RAIL_FIRE && t % 4 == 0) {   /* ... and lightning */
        float a = frand(b, 0, 6.2831853f), r = frand(b, 22, 36);
        bolt(b, mx + cos_(a) * r, my + sin_(a) * r * 0.7f, mx, my, 3, 1.0f);
    }
    if (t == RAIL_FIRE) {
        float vx, vy, vw, vh;
        view_rect(s, &vx, &vy, &vw, &vh);
        b->rail_len = d > 0 ? vx + vw + 48 - mx : mx - vx + 48;  /* to the edge of the screen */
        if (!(b->rail_len > 120)) b->rail_len = 120;
        if (b->rail_len > 900) b->rail_len = 900;
        play_mine(s, ES_RAILFIRE);
        camera_shake(3);
        b->lunge_t = 8; b->lunge_v = -d * 2.5f;                  /* the recoil */
        fx(b, EMF_RAIL_HEAD, mx, my, 1.3f, 1.3f, 0, 2, 1, C_WHITE);
        flash(b, 0.35f, C_EMERALD);
        sparks(b, mx, my, -d, 10, 2.4f, C_HOT);                  /* blown back out of the breech */
        dust(b, sx_(s), sy_(s), 8, 1.2f);
    }
    rail_beam(s, b, t, mx, my, d, b->rail_len, &b->rail_hits);
    if (t > RAIL_FIRE + 26 && t < RAIL_END && t % 5 == 0) {      /* the barrel cools */
        BFx *f = fx(b, EMF_STEAM, mx - d * 4, my - 2, 0.8f, 0.8f, 0, 3, 0, C_WHITE);
        if (f) f->vy = -0.6f;
    }
    if (t == RAIL_FIRE && b->instant) {                          /* Instant Powers: the beam goes on, the bot is free */
        b->fb_on = 1; b->fb_t = t; b->fb_hits = b->rail_hits;
        b->fb_mx = mx; b->fb_my = my; b->fb_dir = d; b->fb_len = b->rail_len;
        b->instant = 0; b->move = MV_NONE; b->anim = -1;
        bset(s, &g_VAR_image_speed, IMG_SPEED);
        bset_i(s, &g_VAR_alarm, 2, 1);                           /* Alarm_2 ends is_attacking */
        return;
    }
    if (t >= RAIL_END) b->move = MV_NONE;                        /* holds its last frame until alarm[2] */
}
/* the beam once it is out (t from RAIL_FIRE): the far end's sparks, the hits, the second flare */
static void rail_beam(CInstance *s, Bot *b, int t, float mx, float my, float d, float len, int *done) {
    if (t > RAIL_FIRE && t < RAIL_FIRE + 24) {                   /* the far end: sparks and debris; motes off the beam */
        float ex = mx + d * len;
        if (t % 3 == 0) { sparks(b, ex, my, -d, 4, 3.0f, C_HOT); if (t % 6 == 0) chips(b, ex, my, -d, 1); }
        motes(b, mx + d * frand(b, 20, len), my + frand(b, -4, 4), 1, 0.8f);
    }
    int hits = b->od ? 7 : 5, every = b->od ? 4 : 5;
    if (t >= RAIL_FIRE && t < RAIL_FIRE + 30 && (t - RAIL_FIRE) % every == 0 && *done < hits) {
        bool last = *done == hits - 1;
        hit_at(s, mx + d * len * 0.5f, my, SPR_MASK64, len / 64.0f, b->od ? 0.6f : 0.42f, my_dmg(s, b) * (last ? 1.6 : 0.7),
               d * (last ? (b->od ? 9 : 7) : 1.2), last ? -6 : -0.5, last, 14, true, false, 4);
        (*done)++;
    }
    if (t == RAIL_FIRE + 12) fx(b, EMF_RAIL_HEAD, mx, my, 1.1f, 1.1f, 0, 2, 1, C_WHITE);
}
static void rail_beam_draw(CInstance *s, Bot *b, int t, float mx, float my, float d, float len);
static void rail_draw(CInstance *s, Bot *b) {
    int t = b->t;
    float d = b->dir, mx, my;
    rail_muzzle(s, b, &mx, &my);
    if (t > RAIL_CHARGE && t < RAIL_FIRE) {                     /* the charge at the muzzle */
        float k = (float)(t - RAIL_CHARGE) / (RAIL_FIRE - RAIL_CHARGE);
        blend(s, BM_ADD);
        spr(s, EMF_GLOW, 0, mx, my, 0.5f + 1.2f * k, 0.5f + 1.2f * k, 0, C_EMERALD, 0.5f + 0.4f * k);
        spr(s, EMF_ORB, (float)((t / 2) % 4), mx, my, 0.6f + 0.6f * k, 0.6f + 0.6f * k, 0, C_WHITE, 0.9f);
        blend(s, BM_NORMAL);
        return;
    }
    rail_beam_draw(s, b, t, mx, my, d, b->rail_len);
}
static void rail_beam_draw(CInstance *s, Bot *b, int t, float mx, float my, float d, float len) {
    if (t < RAIL_FIRE || t > RAIL_FIRE + 30) return;
    float tail = b->od ? 30.0f : 26.0f, k = t < RAIL_FIRE + tail - 8 ? 1.0f : (float)(RAIL_FIRE + tail - t) / 8.0f;
    if (k < 0) return;
    float wy = (0.75f + 0.25f * (float)((t % 4) < 2)) * k * (b->od ? 1.95f : 1.3f);
    int segs = (int)(len / 32) + 1;
    blend(s, BM_ADD);
    spr(s, EMF_GLOW, 0, mx, my, 2.2f * k, 2.2f * k, 0, C_EMERALD, 0.7f * k);
    for (int i = 0; i < segs && i < 40; i++)
        spr(s, EMF_RAIL_BODY, (float)((t + i) % 4), mx + d * 32 * i, my, d, wy, 0, C_WHITE, k);
    spr(s, EMF_RAIL_HIT, (float)(((t - RAIL_FIRE) / 2) % 6), mx + d * len, my, b->od ? 1.4f : 1, b->od ? 1.4f : 1, 0, C_WHITE, k);
    blend(s, BM_NORMAL);
}

/* ---- skill 2: DRONE SWARM + EMP (OVERDRIVE: four drones, twelve bolts) -------------------------------- */
static void idle_drone(CInstance *s, Bot *b, int k, float *dx, float *dy) {
    float a = (float)b->clock * 0.06f + (float)k * 3.14159f;
    *dx = sx_(s) - facing(s) * 4 + cos_(a) * 20; *dy = sy_(s) - 66 + sin_(a) * 5;
}
static void start_drones(CInstance *s, Bot *b) {
    b->move = MV_DRONES; b->t = 0; b->dir = facing(s); b->dr_shots = 0; b->dr_n = b->od ? 4 : 2;
    b->dr_free = 0; b->dr_dir = b->dir;
    pose(s, b, EM_DRONE, 0);
    recover(s, DR_END + 4, -1);
    bset(s, &g_VAR_hspeed, 0);
    b->lunge_t = 0;
    for (int k = 0; k < N_DRONE; k++) { b->dr_x[k] = sx_(s) - b->dir * 6 + (k % 2 ? 8 : -8); b->dr_y[k] = sy_(s) - 64 - (k / 2) * 6; }
    play_mine(s, ES_SERVO);
    if (instant_powers(s)) {                                     /* Instant Powers: launched - they work on their own */
        b->dr_free = 1; b->dr_ft = 6;
        fx(b, EMF_BURST, sx_(s), sy_(s) - 64, 0.8f, 0.8f, 0, 2, 1, C_WHITE);
        b->move = MV_NONE; b->anim = -1;
        bset(s, &g_VAR_image_speed, IMG_SPEED);
        bset_i(s, &g_VAR_alarm, 2, 1);                           /* Alarm_2 ends is_attacking */
    }
}
static int drone_frame(int t) {
    /* the strip: arms up, the drones launch (0-3); it points them at the target (4-5); the EMP (6-7); done (8-9) */
    if (t < 12) return t / 3;
    if (t < DR_SHOOT_END) return t < 22 ? 4 : 5;
    if (t < DR_EMP) return 6;
    if (t < 80) return 7;
    return 8 + (t - 80) / 6 > 9 ? 9 : 8 + (t - 80) / 6;
}
static void drones_logic(CInstance *s, Bot *b, int t, float d);
static void drones_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    pose(s, b, EM_DRONE, drone_frame(t));
    drones_logic(s, b, t, b->dir);
    if (t >= DR_END) b->move = MV_NONE;
}
/* the drones' flight, shots and the closing EMP, frame t of the skill (the bot posed or not) */
static void drones_logic(CInstance *s, Bot *b, int t, float d) {
    float x = sx_(s), y = sy_(s);
    int tid = -1;
    CInstance *e = nearest_enemy(s, &tid, 420, 220);
    float ex = e ? (float)sget(e, &g_VAR_x) : x + d * 120, ey = e ? (float)sget(e, &g_VAR_y) : y;
    int n = b->dr_n < 1 ? 1 : (b->dr_n > N_DRONE ? N_DRONE : b->dr_n);
    for (int k = 0; k < n; k++) {                               /* fly out to flank the target, then home */
        float side = k % 2 ? 1.0f : -1.0f, tier = (float)(k / 2);
        float gx = t < DR_SHOOT_END ? ex + side * (34 + 26 * tier) : x - d * 4 + side * (18 + 8 * tier);
        float gy = t < DR_SHOOT_END ? ey - 78 + side * 8 - 22 * tier : y - 62 + side * 4 - 8 * tier;
        float rate = t < DR_OUT ? 0.10f : 0.16f;
        b->dr_x[k] += (gx - b->dr_x[k]) * rate;
        b->dr_y[k] += (gy - b->dr_y[k]) * rate;
    }
    if (t == 6) fx(b, EMF_BURST, x, y - 64, 0.8f, 0.8f, 0, 2, 1, C_WHITE);
    if (t > 4 && t % 2 == 0)                                      /* the drones' exhaust trails */
        for (int k = 0; k < n; k++)
            part(b, PT_EXHAUST, b->dr_x[k], b->dr_y[k] + 4, frand(b, -0.3f, 0.3f), frand(b, 0.4f, 1.0f), 10, 0.35f, C_EMERALD);
    int shots = b->od ? 12 : 6, every = b->od ? 3 : 7;
    if (t >= DR_OUT && t < DR_SHOOT_END && (t - DR_OUT) % every == 0 && b->dr_shots < shots) {
        int k = b->dr_shots % n;
        float dx = ex - b->dr_x[k], dy = (ey - 28) - b->dr_y[k];
        float nn = dx * dx + dy * dy;
        float inv = nn > 1 ? 1.0f / __builtin_sqrtf(nn) : 0;
        orb_fire(b, b->dr_x[k], b->dr_y[k], dx * inv * 6.5f, dy * inv * 6.5f, my_dmg(s, b) * 0.4, ORB_BOLT, 40);
        fx(b, EMF_SPARK, b->dr_x[k], b->dr_y[k], 0.8f, 0.8f, 0, 1, 1, C_WHITE);
        play_mine(s, ES_PEW);
        b->dr_shots++;
    }
    if (t == DR_EMP - 8) play_mine(s, ES_RAILCHARGE);
    if (t == DR_EMP) {                                           /* the nova */
        hit_at(s, x, y - 30, SPR_MASK64, 2.4f, 1.7f, my_dmg(s, b) * 1.4, d * 7, -5, true, 0, true, false, 6);
        fx(b, EMF_EMP, x, y - 30, 1.5f, 1.3f, 0, 2, 1, C_WHITE);
        fx(b, EMF_SHOCK, x, y, 1.4f, 1.0f, 0, 2, 1, C_WHITE);
        bolts_around(b, x, y - 30, 8, 50, 90, 5, 1.2f);
        if (e && absf_(ex - x) < 140) bolt(b, x, y - 30, ex, ey - 30, 6, 1.6f);
        dust(b, x, y, 10, 1.3f);
        flash(b, 0.3f, C_EMERALD);
        camera_shake(2);
        play_mine(s, ES_EMP);
    }
}

/* the drones look after it: now and then one shoots at an opponent in reach on its own (more often overdriven) */
static void support_fire(CInstance *s, Bot *b) {
    int every = b->od ? 70 : 150;
    if (b->support_t < every) b->support_t++;
    if (b->support_t < every) return;
    if (b->move != MV_NONE || b->dr_free || attacking(s) || knocked(s) || online_mode()) return;   /* (fires once it can) */
    int tid = -1;
    CInstance *e = nearest_enemy(s, &tid, 220, 120);
    if (!e) return;
    b->support_t = 0;
    float ex = (float)sget(e, &g_VAR_x), ey = (float)sget(e, &g_VAR_y) - 28, best = -1e9f, dx0 = 0, dy0 = 0;
    for (int k = 0; k < 2; k++) {                                /* the drone on the near side */
        float dx, dy;
        idle_drone(s, b, k, &dx, &dy);
        float score = -absf_(ex - dx);
        if (score > best) { best = score; dx0 = dx; dy0 = dy; }
    }
    float vx = ex - dx0, vy = ey - dy0, nn = vx * vx + vy * vy, inv = nn > 1 ? 1.0f / __builtin_sqrtf(nn) : 0;
    orb_fire(b, dx0, dy0, vx * inv * 6.5f, vy * inv * 6.5f, my_dmg(s, b) * (b->od ? 0.3 : 0.2), ORB_SUPPORT, 40);
    fx(b, EMF_SPARK, dx0, dy0, 0.8f, 0.8f, 0, 1, 1, C_WHITE);
    play_mine(s, ES_PEW);
}

/* ---- OVERDRIVE ---------------------------------------------------------------------------------------- */
/* the shield, pressed twice quickly */
static bool shield_double_tap(CInstance *s, Bot *b) {
    bool def = pget(s, &g_VAR_key_defend) > 0.5;
    bool rise = def && !b->def_prev;
    b->def_prev = def;
    if (!rise) return false;
    bool dbl = b->def_t1 > 0 && b->clock - b->def_t1 <= TAP_WINDOW;
    b->def_t1 = dbl ? 0 : b->clock;
    return dbl;
}
static void od_switch(CInstance *s, Bot *b, bool on) {
    if ((b->od != 0) == on) return;
    double sp = sget(s, &g_VAR_sprite_index);
    b->od = on;
    state_strips(s, b);
    for (int a = 0; a < EM_ANIM_COUNT; a++) {                    /* what shows now: its twin */
        int from = on ? a : a + EM_ANIM_COUNT, to = on ? a + EM_ANIM_COUNT : a;
        if (g_espr[from] >= 0 && g_espr[to] >= 0 && sp == (double)g_espr[from]) { bset(s, &g_VAR_sprite_index, g_espr[to]); break; }
    }
}
static bool od_wanted(CInstance *s, Bot *b, bool tapped) {
    if (b->od || b->od_cool > 0 || b->move != MV_NONE || online_mode() || !parent_ok(s)) return false;
    if (knocked(s) || attacking(s)) return false;
    if (!is_cpu(s)) return tapped;
    double hp = pget(s, &g_VAR_plr_hp), mx = pget(s, &g_VAR_plr_maxhp);
    return mx > 0 && hp < mx * 0.6 && b->clock % 90 == 0;   /* the CPU, once it is hurt */
}
static void od_start(CInstance *s, Bot *b) {
    b->move = MV_OD; b->t = 0; b->anim = -1; b->act_t = 0; b->lunge_t = 0;
    pset_b(s, &g_VAR_is_attacking, true);
    iset(s, &g_VAR_combo_next, -1);
    bset_i(s, &g_VAR_alarm, 2, -1);
    bset_i(s, &g_VAR_alarm, 3, -1);
    untouchable(s, b, true);
    bset(s, &g_VAR_hspeed, 0);
    pose(s, b, EM_OD, 0);
    play_mine(s, ES_SERVO);
}
static void od_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    float x = sx_(s), y = sy_(s);
    bset(s, &g_VAR_hspeed, 0);
    if (t < OD_BURST && t % 3 == 0) {                            /* energy pulled into the core */
        float cx, cy;
        point_of(EM_OD, t / 3, 1, &cx, &cy);
        float a = frand(b, 0, 6.2831853f), r = frand(b, 26, 40);
        BFx *f = fx(b, EMF_SPARK, x + cos_(a) * r, y + cy + sin_(a) * r, 1, 1, 0, 2, 1, C_WHITE);
        if (f) { f->vx = -cos_(a) * r / 8; f->vy = -sin_(a) * r / 8; }
    }
    if (t == OD_BURST) {                                         /* the core goes critical */
        od_switch(s, b, true);
        b->od_t = OD_LEN;
        for (int side = -1; side <= 1; side += 2)                /* the burst blows away anyone close */
            hit_at(s, x + side * 30, y - 30, SPR_MASK64, 1.0f, 1.5f, my_dmg(s, b) * 0.5, side * 7, -4, true, 0, true, false, 4);
        fx(b, EMF_ODRING, x, y - 34, 1.4f, 1.2f, 0, 2, 1, C_WHITE);
        fx(b, EMF_EMP, x, y - 34, 1.1f, 1.0f, 0, 2, 1, C_WHITE);
        fx(b, EMF_SHOCK, x, y, 1.5f, 1.1f, 0, 2, 1, C_WHITE);
        bolts_around(b, x, y - 40, 10, 34, 80, 6, 1.4f);
        sparks(b, x, y - 40, 1, 12, 3.4f, C_HOT); sparks(b, x, y - 40, -1, 12, 3.4f, C_HOT);
        dust(b, x, y, 14, 1.6f); decal(b, DC_SCORCH, x, y, 90, 240);
        flash(b, 0.45f, C_EMERALD);
        camera_shake(2.5);
        play_mine(s, ES_OVERDRIVE);
        notice(b, 1);
    }
    int frame = t * 10 / OD_RISE;
    pose(s, b, EM_OD, frame > 9 ? 9 : frame);
    if (t >= OD_RISE) {
        untouchable(s, b, false);
        b->move = MV_NONE;
        pset_b(s, &g_VAR_is_attacking, false);
        bset(s, &g_VAR_image_speed, IMG_SPEED);
    }
}
static void od_end(CInstance *s, Bot *b) {                       /* it vents and cools down */
    od_switch(s, b, false);
    b->od_t = 0; b->od_cool = OD_COOL;
    float x = sx_(s), y = sy_(s), d = facing(s);
    for (int k = 0; k < 4; k++) {
        BFx *f = fx(b, EMF_STEAM, x - d * (8 + 4 * k), y - 44 + 6 * k, 1.2f, 1.2f, 0, 4, 0, C_WHITE);
        if (f) { f->vx = -d * 0.6f; f->vy = -0.7f; }
    }
    smoke(b, x - d * 10, y - 46, 5, 0.9f, C_SMOKE);
    play_mine(s, ES_VENT);
    notice(b, 2);
}
static void od_tick(CInstance *s, Bot *b) {
    if (b->od_cool > 0) b->od_cool--;
    if (!b->od) return;
    if (--b->od_t <= 0 || !parent_ok(s)) { od_end(s, b); return; }
    float x = sx_(s), y = sy_(s);
    if (b->clock % 4 == 0) {                                     /* embers rising off the plates */
        BFx *f = fx(b, EMF_EMBER, x + frand(b, -16, 16), y - frand(b, 8, 60), 1, 1, 0, 5, 1, C_WHITE);
        if (f) { f->vx = frand(b, -0.3f, 0.3f); f->vy = -frand(b, 0.6f, 1.4f); }
    }
    if (b->clock % 3 == 0 && (attacking(s) || absf_((float)sget(s, &g_VAR_hspeed)) > 1.5f)) {   /* afterimages */
        Ghost *g = &b->ghost[b->ghost_n++ % N_GHOST];
        g->spr = (int)sget(s, &g_VAR_sprite_index); g->img = (float)sget(s, &g_VAR_image_index);
        g->x = x; g->y = y; g->xs = facing(s);
    }
}

/* ---- the ultimate: ORBITAL JUDGMENT (OVERDRIVE: FULL ARRAY) -------------------------------------------- */
static double bar_need(CInstance *s) {
    double emax = pget(s, &g_VAR_plr_maxenergy);
    return emax > 0 ? (emax < 100 ? emax : 100) : 100;
}
static bool ult_wanted(CInstance *s, Bot *b) {
    if (!parent_ok(s) || online_mode() || b->move != MV_NONE) return false;
    if (pget(s, &g_VAR_keyp_special) < 0.5) return false;
    if (!is_cpu(s) && pget(s, &g_VAR_key_defend) < 0.5) return false;
    if (knocked(s) || in_air(s) || attacking(s)) return false;
    if (pget(s, &g_VAR_can_attack) < 0.5) return false;          /* held (another strike) or reloading */
    return pget(s, &g_VAR_plr_energy) + 0.001 >= bar_need(s);
}
static CInstance *target(Bot *b) { return b->tgt_id >= 100000 ? YYGML_FindInstance(b->tgt_id) : 0; }
static void target_hold(Bot *b, bool hold) { hold_fighter(b->tgt_id, b->tgt_ctrl, hold, b->tgt_x, 0, 1); }
static void ult_release(CInstance *s, Bot *b) {
    if (b->t < ULT_BLOW) target_hold(b, false);
    CInstance *mc = own_ctrl(s, b);
    untouchable(s, b, false);
    if (mc) fight_set_bool(mc, &g_VAR_is_attacking, false);
    if (b->depth_saved) { bset(s, &g_VAR_depth, b->old_depth); b->depth_saved = 0; }
    bset(s, &g_VAR_image_speed, IMG_SPEED);
    b->move = MV_NONE;
}
static bool ult_start(CInstance *s, Bot *b) {
    int tid = -1;
    CInstance *e = nearest_enemy(s, &tid, 520, 260);
    pset_b(s, &g_VAR_keyp_special, false);               /* the press is ours: no skill from the framework */
    if (!e) { play(s, SND_WOOSH3); return false; }       /* nobody to strike */
    pset(s, &g_VAR_plr_energy, pget(s, &g_VAR_plr_energy) - bar_need(s));
    b->move = MV_ULT; b->t = 0; b->tgt_id = tid; b->ult_hits = 0; b->anim = -1; b->act_t = 0; b->lunge_t = 0;
    b->ult_od = b->od;
    CInstance *ec = fight_parent(e);
    b->tgt_ctrl = ec ? (int)sget(ec, &g_VAR_id) : -1;
    b->tgt_x = (float)sget(e, &g_VAR_x); b->tgt_y = (float)sget(e, &g_VAR_y);
    b->dir = b->tgt_x >= sx_(s) ? 1.0f : -1.0f;
    bset(s, &g_VAR_image_xscale, b->dir);
    bset(s, &g_VAR_hspeed, 0);
    pset_b(s, &g_VAR_is_attacking, true);
    untouchable(s, b, true);                             /* untouchable while it calls the strike */
    iset(s, &g_VAR_combo_next, -1);
    bset_i(s, &g_VAR_alarm, 2, -1);
    bset_i(s, &g_VAR_alarm, 3, -1);                      /* and any attack still queued */
    b->old_depth = sget(s, &g_VAR_depth); b->depth_saved = 1;
    bset(s, &g_VAR_depth, -15000);                       /* its GUI cutaway over the HUD */
    pose(s, b, EM_ULT, 0);
    target_hold(b, true);
    play_mine(s, ES_LOCK);
    return true;
}
static int ult_frame(int t) {
    /* the strip: the arm goes up (0-2), the call holds (3-7, swaying), down again at the end */
    static const int8_t hold[8] = { 3, 4, 5, 6, 7, 6, 5, 4 };
    if (t < 12) return t / 4;
    if (t >= ULT_FADE) { int f = 2 - (t - ULT_FADE) / 4; return f < 0 ? 0 : f; }
    return hold[(t / 5) % 8];
}
/* where the strike falls: on the held opponent; after the blow, where it landed (the opponent flies off) */
static void ult_target_pos(Bot *b, float *tx, float *ty) {
    if (b->t > ULT_BLOW) { *tx = b->blow_x; *ty = b->blow_y; return; }
    CInstance *c = target(b);
    *tx = c ? (float)sget(c, &g_VAR_x) : b->tgt_x;
    *ty = c ? (float)sget(c, &g_VAR_y) : b->tgt_y;
    if (!finite_(*tx) || !finite_(*ty)) { *tx = b->tgt_x; *ty = b->tgt_y; }
}
/* FULL ARRAY: two more pillars that close in on the first */
static float ult_side_off(int t) {
    float u = (float)(t - ULT_STRIKE) / (ULT_BLOW - ULT_STRIKE);
    u = u < 0 ? 0 : (u > 1 ? 1 : u);
    return 90.0f * (1 - u);
}
static void ult_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    if (t < ULT_BLOW) target_hold(b, true);
    bset(s, &g_VAR_hspeed, 0);
    pose(s, b, EM_ULT, ult_frame(t));
    if (t == 20) play_mine(s, ES_LOCK);
    if (t == ULT_ORBIT) { play_mine(s, ES_ORBITAL); play(s, SND_SUSPENSE); }
    if (t == ULT_STRIKE) { camera_shake(3); play(s, SND_EXPLOSION_MEGA); }
    float tx, ty;
    ult_target_pos(b, &tx, &ty);
    if (t == ULT_STRIKE) {                                        /* the ground under it burns */
        decal(b, DC_SCORCH, tx, ty, 130, 380); decal(b, DC_CRACK, tx, ty, 110, 380);
        flash(b, 0.5f, C_WHITE);
    }
    if (t >= ULT_STRIKE && t < ULT_FADE) {                         /* embers off the base, rock thrown out */
        motes(b, tx + frand(b, -22, 22), ty - frand(b, 0, 10), 1, 2.6f);
        if (t % 6 == 0) chips(b, tx, ty - 4, (t / 6) % 2 ? 1.0f : -1.0f, 1);
        if (t % 4 == 0) part(b, PT_DUST, tx + frand(b, -30, 30), ty - 1, frand(b, -1.5f, 1.5f), -0.4f, 30, 0.9f, C_DUST);
    }
    if (t >= ULT_FADE && t % 4 == 0) smoke(b, tx + frand(b, -16, 16), ty - 6, 1, 1.1f, C_SMOKE);
    int every = b->ult_od ? 6 : 8, ticks = b->ult_od ? 10 : 8;
    if (t >= ULT_TICK0 && t < ULT_BLOW && (t - ULT_TICK0) % every == 0 && b->ult_hits < ticks) {   /* the beam burns */
        hit_at(s, tx, ty - 30, SPR_MASK64, 1.2f, 1.6f, my_dmg(s, b) * 0.38, 0, -0.5, false, 12, false, true, 4);
        float off = ult_side_off(t);
        if (b->ult_od && off > 30)                               /* the side pillars burn whoever is there */
            for (int side = -1; side <= 1; side += 2)
                hit_at(s, tx + side * off, ty - 30, SPR_MASK64, 0.8f, 1.6f, my_dmg(s, b) * 0.38, 0, -0.5, false, 12, false, true, 4);
        b->ult_hits++;
        camera_shake(1.5);
        if (b->ult_hits % 2) fx(b, EMF_PILLAR_BASE, tx, ty, 1, 1, 0, 2, 1, C_WHITE);
    }
    if (t == ULT_BLOW) {                                          /* the blow: let go, and strike */
        b->blow_x = tx; b->blow_y = ty;
        target_hold(b, false);
        hit_at(s, tx, ty - 30, SPR_MASK64, 1.6f, 2.0f, my_dmg(s, b) * (b->ult_od ? 14.0 : 12.0), b->dir * 9, -10, true, 0, false, true, 6);
        camera_shake(3);
        play(s, SND_STRONG2);
        play_mine(s, ES_RAILFIRE);
        for (int k = 0; k < 3; k++) fx(b, EMF_PILLAR_BASE, tx, ty, 1.0f + 0.4f * k, 1.0f, 0, 2 + k, 1, C_WHITE);
        fx(b, EMF_EMP, tx, ty - 30, 1.2f, 1.0f, 0, 2, 1, C_WHITE);
        flash(b, 0.6f, C_WHITE);
        chips(b, tx, ty - 6, 1, 5); chips(b, tx, ty - 6, -1, 5);
        sparks(b, tx, ty - 20, 1, 12, 4.0f, C_HOT); sparks(b, tx, ty - 20, -1, 12, 4.0f, C_HOT);
        dust(b, tx, ty, 16, 2.0f);
        bolts_around(b, tx, ty - 30, 6, 40, 90, 5, 1.4f);
        if (b->ult_od) fx(b, EMF_ODRING, tx, ty - 30, 1.6f, 1.3f, 0, 2, 1, C_WHITE);
    }
    if (t >= ULT_END || !parent_ok(s)) ult_release(s, b);
}
static void pillar_column(CInstance *s, int t, float x, float top, float ty, float w, float k) {
    int n = (int)((ty - top) / 32) + 1;
    for (int i = 0; i < n && i < 40; i++)
        spr(s, EMF_PILLAR, (float)((t + i) % 4), x, top + 32 * i, w, 1, 0, C_WHITE, k);
}
static void ult_draw(CInstance *s, Bot *b) {
    int t = b->t;
    float tx, ty;
    ult_target_pos(b, &tx, &ty);
    blend(s, BM_ADD);
    if (t < ULT_STRIKE) {                                         /* the lock */
        float px, py;
        point_of(EM_ULT, ult_frame(t), 0, &px, &py);
        spr(s, EMF_RETICLE, (float)(t < 16 ? t / 4 : 3), tx, ty - 30, 1.2f, 1.2f, (float)(t * 3), C_WHITE, 0.9f);
        spr(s, EMF_GLOW, 0, sx_(s) + b->dir * px, sy_(s) + py, 1.4f, 1.4f, 0, C_EMERALD, 0.5f + 0.3f * sin_((float)t * 0.4f));
    } else if (t < ULT_FADE) {                                    /* the pillar out of the sky */
        float k = t < ULT_BLOW + 4 ? 1.0f : (float)(ULT_FADE - t) / (ULT_FADE - ULT_BLOW - 4);
        float w = (1.0f + 0.25f * sin_((float)t * 0.9f)) * k * (t >= ULT_BLOW && t < ULT_BLOW + 6 ? 1.6f : 1.0f);
        float vx, vy, vw, vh;
        view_rect(s, &vx, &vy, &vw, &vh);
        float top = vy - 40;
        if (!finite_(top) || top > ty - 64) top = ty - 400;
        spr(s, EMF_GLOW, 0, tx, ty - 20, 4.5f * w, 3.0f * w, 0, C_EMERALD, 0.55f * k);
        pillar_column(s, t, tx, top, ty, w, k);
        if (b->ult_od && t < ULT_BLOW) {                          /* FULL ARRAY: the side pillars close in */
            float off = ult_side_off(t);
            for (int side = -1; side <= 1; side += 2) pillar_column(s, t + 2, tx + side * off, top, ty, w * 0.6f, k);
        }
    }
    blend(s, BM_NORMAL);
}
/* the cutaway (Draw GUI): orbit, the satellite(s) charging over the planet's rim, the shot, then the white-out */
static void satellite(CInstance *s, float sx, float sy, float k, float u, int t) {
    blend(s, BM_ADD);
    spr(s, EMF_GLOW, 0, sx, sy + 4 * k, (0.8f + 3.0f * u) * k, (0.8f + 3.0f * u) * k, 0, C_EMERALD, 0.4f + 0.5f * u);
    blend(s, BM_NORMAL);
    spr(s, EMF_SAT, 0, sx, sy, k, k, 0, C_WHITE, 1);
    (void)t;
}
static void gui_flash(CInstance *s, Bot *b, float gw, float gh) {
    if (!(b->flash > 0.02f)) return;
    blend(s, BM_ADD);
    YYGML_draw_set_colour(b->flash_col);
    YYGML_draw_set_alpha(b->flash > 1 ? 1 : b->flash);
    YYGML_draw_rectangle(0, 0, gw, gh, false);
    YYGML_draw_set_colour(C_WHITE);
    YYGML_draw_set_alpha(1);
    blend(s, BM_NORMAL);
}
void emerald_gui(CInstance *s, CInstance *o) {
    (void)o;
    Bot *b = slot(s, false);
    if (!b) return;
    bool cut = b->move == MV_ULT && b->t >= ULT_ORBIT && b->t < ULT_STRIKE + 10;
    if (!cut && !(b->flash > 0.02f)) return;
    int t = b->t;
    float gw = (float)legacy0(s, &g_FUNC_display_get_gui_width), gh = (float)legacy0(s, &g_FUNC_display_get_gui_height);
    if (!(gw >= 16) || !(gh >= 16) || gw > 20000 || gh > 20000) return;
    if (!cut) { gui_flash(s, b, gw, gh); return; }
    if (t < ULT_STRIKE) {
        float u = (float)(t - ULT_ORBIT) / (ULT_STRIKE - ULT_ORBIT), k = gw / 320.0f;
        YYGML_draw_set_alpha(1);
        YYGML_draw_set_colour(RGB(2, 5, 12));
        YYGML_draw_rectangle(0, 0, gw, gh, false);
        unsigned h = 0x9e3779b9u;                                /* the stars (drifting slowly) */
        YYGML_draw_set_colour(C_WHITE);
        for (int i = 0; i < 110; i++) {
            h ^= h << 13; h ^= h >> 17; h ^= h << 5;
            float x = (float)(h % 10000) / 10000.0f * gw - u * gw * 0.03f;
            h ^= h << 13; h ^= h >> 17; h ^= h << 5;
            float y = (float)(h % 10000) / 10000.0f * gh * 0.85f;
            float sz = ((h & 7) == 0 ? 2.0f : 1.0f) * k * 0.5f;
            YYGML_draw_set_alpha(0.35f + 0.65f * (float)((h >> 8) % 100) / 100.0f);
            YYGML_draw_rectangle(x, y, x + sz, y + sz, false);
        }
        /* the planet's rim: a huge disc low on the screen, in rows (atmosphere on the edge, night below) */
        float r = gw * 1.6f, cx = gw * 0.5f, cy = gh + r - gh * 0.24f, row = k > 1 ? k : 1;
        for (float y = cy - r - gh * 0.04f; y < gh; y += row) {
            float dy = y - cy, ra = r + gh * 0.04f, q = ra * ra - dy * dy;
            if (q <= 0) continue;
            float hw = __builtin_sqrtf(q), depth = (y - (cy - r)) / (gh * 0.24f);
            if (y < cy - r) {                                     /* the atmosphere's glow */
                YYGML_draw_set_alpha(0.55f);
                YYGML_draw_set_colour(RGB(60, 200, 170));
            } else {
                float pr = r * r - dy * dy;
                hw = pr > 0 ? __builtin_sqrtf(pr) : 0;
                int g = depth < 0.08f ? 150 : (depth < 0.2f ? 90 : 46);
                YYGML_draw_set_alpha(1);
                YYGML_draw_set_colour(RGB(g / 5, g / 2 + 10, g));
            }
            YYGML_draw_rectangle(cx - hw, y, cx + hw, y + row, false);
        }
        YYGML_draw_set_alpha(1);
        /* the satellite array (FULL ARRAY: three), charging, then firing straight down at the planet */
        float sx = gw * 0.5f, sy = gh * 0.32f;
        satellite(s, sx, sy, k, u, t);
        if (b->ult_od) { satellite(s, sx - gw * 0.24f, sy - gh * 0.07f, k * 0.75f, u, t); satellite(s, sx + gw * 0.24f, sy - gh * 0.07f, k * 0.75f, u, t); }
        if (u > 0.7f) {
            float v = (u - 0.7f) / 0.3f;
            blend(s, BM_ADD);
            for (int n = 0; n < (b->ult_od ? 3 : 1); n++) {
                float bx = n == 0 ? sx : (n == 1 ? sx - gw * 0.24f : sx + gw * 0.24f), by = n == 0 ? sy : sy - gh * 0.07f;
                float bk = n == 0 ? k : k * 0.75f;
                for (float y = by + 10 * bk; y < gh; y += 32 * k)
                    spr(s, EMF_PILLAR, (float)(t % 4), bx, y, 0.4f * bk * (0.4f + v), k, 0, C_WHITE, 1);
            }
            spr(s, EMF_GLOW, 0, sx, gh * 0.8f, 3.0f * k * v, 1.2f * k * v, 0, C_EMERALD, 0.8f);
            blend(s, BM_NORMAL);
        }
    } else {                                                      /* the white-out as it lands */
        YYGML_draw_set_colour(C_WHITE);
        YYGML_draw_set_alpha(1.0f - (float)(t - ULT_STRIKE) / 10.0f);
        YYGML_draw_rectangle(0, 0, gw, gh, false);
    }
    YYGML_draw_set_colour(C_WHITE);
    YYGML_draw_set_alpha(1);
    gui_flash(s, b, gw, gh);
}

/* ---- the victory: once every opponent is down, a fist to the sky (while it stands still) ------------- */
static bool calm(CInstance *s) {
    return !knocked(s) && !in_air(s) && !attacking(s) && absf_((float)sget(s, &g_VAR_hspeed)) < 0.5f;
}
static void win_check(CInstance *s, Bot *b) {
    if (b->move == MV_WIN) {
        if (!calm(s) || !enemies_beaten(s)) b->move = MV_NONE;      /* a new round, or it moved */
        return;
    }
    if (b->move == MV_NONE && calm(s) && enemies_beaten(s)) {
        if (++b->win_wait >= 40) { b->move = MV_WIN; b->t = 0; play_mine(s, ES_LOCK); }
    } else b->win_wait = 0;
}
static void win_step(CInstance *s, Bot *b) {
    int t = ++b->t;
    int frame = t / 4;
    pose(s, b, EM_WIN, frame > 9 ? 9 : frame);
    if (t == 18) {
        float cx, cy;
        point_of(EM_WIN, 9, 1, &cx, &cy);
        fx(b, EMF_EMP, sx_(s) + facing(s) * cx, sy_(s) + cy, 0.6f, 0.5f, 0, 2, 1, C_WHITE);
        play_mine(s, ES_SERVO);
    }
}

/* ---- effects that come with what it is doing ------------------------------------------------------------ */
static bool showing(CInstance *s, Bot *b, int a) {
    double sp = sget(s, &g_VAR_sprite_index);
    return (g_espr[a] >= 0 && sp == g_espr[a]) || (g_espr[body(b, a)] >= 0 && sp == g_espr[body(b, a)]);
}
static void ambient_fx(CInstance *s, Bot *b) {
    float x = sx_(s), y = sy_(s), d = facing(s);
    bool air = in_air(s), hurt = pget(s, &g_VAR_is_hurt) > 0.5, fallen = pget(s, &g_VAR_is_fallen) > 0.5;
    bool dead = pget(s, &g_VAR_is_dead) > 0.5;
    int frame, a = body_anim(s, &frame);
    float zx, zy;
    point_of(a, frame, 2, &zx, &zy);
    float nzx = x + d * zx, nzy = y + zy;                                /* the thruster nozzle */
    /* landing: dust both ways, a thud for a real drop */
    if (air) b->air_t++;
    else {
        if (b->prev_air && b->air_t > 6 && !dead) {
            dust(b, x, y, 8 + (b->air_t > 20 ? 6 : 0), b->air_t > 20 ? 1.3f : 0.8f);
            if (b->air_t > 20) camera_shake(0.4);
        }
        b->air_t = 0;
    }
    b->prev_air = air;
    /* the thrusters: in the air, dashing, the strong moves, overdriven, running */
    float thrust = 0;
    if (air && !hurt && !fallen) thrust = 0.6f;
    if (showing(s, b, EM_RUN) && !air) thrust = 0.5f;
    if (b->move == MV_CHARGE && b->t >= 5 && b->t < 22) thrust = 1.2f;
    if (b->move == MV_DIVE || (b->move == MV_STOMP && air)) thrust = 1.0f;
    if (b->move == MV_OD && b->t > OD_BURST) thrust = 0.8f;
    if (b->od && thrust < 0.35f) thrust = 0.35f;
    if (dead || fallen) thrust = 0;
    if (thrust > 0) {
        exhaust(b, nzx, nzy, d, thrust);
        if (thrust >= 1) exhaust(b, nzx, nzy, d, thrust);
        if (b->clock % 5 == 0) {
            Part *p = part(b, PT_SMOKE, nzx, nzy + 4, -d * 0.4f, 0.4f, 30, 0.45f, C_SMOKE);
            if (p) p->vy = 0.5f;
        }
    }
    /* footsteps: a little dust where a foot comes down */
    if (!air && !hurt && !fallen) {
        int fr = (int)sget(s, &g_VAR_image_index);
        bool walk = showing(s, b, EM_WALK), run = showing(s, b, EM_RUN);
        bool plant = (walk && (fr == 0 || fr == 4)) || (run && (fr == 0 || fr == 3));
        if (plant && fr != b->step_frame) {
            float fx_ = x + (fr == 0 ? 6.0f : -6.0f) * d;
            part(b, PT_DUST, fx_, y - 1, -d * 0.6f, -0.2f, 22, 0.45f, C_DUST);
            part(b, PT_DUST, fx_, y - 1, d * 0.4f, -0.15f, 18, 0.35f, C_DUST);
        }
        b->step_frame = plant ? fr : -1;
    }
    /* worn down (under 30% HP): smoke from its back, a spark off a joint now and then */
    double hp = pget(s, &g_VAR_plr_hp), mx = pget(s, &g_VAR_plr_maxhp);
    if (!dead && mx > 0 && hp > 0 && hp < mx * 0.3) {
        if (b->clock % 5 == 0) smoke(b, nzx - d * 2, nzy - 8, 1, 0.95f, RGB(30, 32, 32));     /* from its back */
        if (b->clock % 17 == 0) smoke(b, x + d * 4, y - 46, 1, 0.7f, RGB(40, 42, 42));       /* and its chest */
        if (b->clock % 45 == 0) {
            float px = x + frand(b, -12, 12), py = y - frand(b, 16, 56);
            sparks(b, px, py, frand(b, -1, 1) < 0 ? -1.0f : 1.0f, 6, 2.2f, C_HOT);
            bolt(b, px, py, px + frand(b, -10, 10), py + frand(b, -10, 10), 2, 0.8f);
        }
    }
    /* knocked out: it blows apart at the seams, then smokes */
    if (dead && !b->prev_dead) {
        float cx = x + d * 2, cy = y - 40;
        fx(b, EMF_BURST, cx, cy, 2.4f, 2.4f, 0, 2, 1, C_WHITE);
        fx(b, EMF_EMP, cx, cy, 1.0f, 0.9f, 0, 2, 1, C_WHITE);
        sparks(b, cx, cy, 1, 14, 3.6f, C_HOT); sparks(b, cx, cy, -1, 14, 3.6f, C_HOT);
        chips(b, cx, cy, 1, 4); chips(b, cx, cy, -1, 4);
        smoke(b, cx, cy, 6, 1.2f, C_SMOKE);
        bolts_around(b, cx, cy, 5, 20, 50, 5, 1.2f);
        flash(b, 0.3f, C_WHITE);
        camera_shake(2);
        play_mine(s, ES_EMP);
    }
    b->prev_dead = dead;
    if (dead) {
        b->dead_t++;
        if (b->dead_t < 240 && b->clock % 5 == 0) smoke(b, x + frand(b, -14, 14), y - frand(b, 4, 14), 1, 0.9f, RGB(40, 44, 44));
        if (b->dead_t < 150 && b->clock % 23 == 0) sparks(b, x + frand(b, -14, 14), y - 8, frand(b, -1, 1) < 0 ? -1.0f : 1.0f, 4, 1.8f, C_HOT);
    } else b->dead_t = 0;
    /* charging its energy: motes rise around it, rings at its feet */
    if (showing(s, b, EM_CHARGE)) {
        if (b->clock % 2 == 0) motes(b, x + frand(b, -22, 22), y - frand(b, 0, 6), 1, 2.0f);
        if (b->clock % 14 == 0) fx(b, EMF_SHOCK, x, y, 0.55f, 0.5f, 0, 2, 1, C_WHITE);
        if (b->clock % 20 == 0) {
            float cx, cy;
            point_of(a, frame, 1, &cx, &cy);
            bolt(b, x + frand(b, -18, 18), y - 2, x + d * cx, y + cy, 3, 1.0f);
        }
    }
    /* overdriven: lightning crawls over its plates */
    if (b->od && !dead && b->clock % 9 == 0) {
        float cx, cy;
        point_of(a, frame, 1, &cx, &cy);
        float ang = frand(b, 0, 6.2831853f), r = frand(b, 16, 30);
        bolt(b, x + d * cx, y + cy, x + d * cx + cos_(ang) * r, y + cy + sin_(ang) * r, 3, 0.9f);
    }
}

/* combat.c: an accepted hit (combat_subtract). If one of its blows landed: plasma sparks where it struck; if
   it was hit: sparks and armour chips off its plates. Purely visual, local fights only. */
void emerald_hit_landed(CInstance *hitbox, CInstance *victim, float damage) {
    if (!hitbox || !victim || online_mode() || !(damage > 0) || damage > 1e9f) return;
    float vx = sx_(victim), vy = sy_(victim);
    if (!finite_(vx) || !finite_(vy)) return;
    CInstance *ac = fight_instance(var_slot_r(hitbox, g_VAR_obj_parent.id));
    CInstance *att = ac ? fight_instance(var_slot_r(ac, g_VAR_plr_child.id)) : 0;
    float hx = (float)sget(hitbox, &g_VAR_x), hy = (float)sget(hitbox, &g_VAR_y);
    if (!finite_(hx) || !finite_(hy)) { hx = vx; hy = vy - 30; }
    hx = hx < vx - 14 ? vx - 14 : (hx > vx + 14 ? vx + 14 : hx);
    hy = hy < vy - 60 ? vy - 60 : (hy > vy - 8 ? vy - 8 : hy);
    float dir = att && sx_(att) > vx ? -1.0f : 1.0f;                     /* away from whoever struck */
    if ((int)sget(victim, &g_VAR_object_index) == OBJ_EMERALD_BOT) {      /* it was hit */
        Bot *vb = slot(victim, false);
        CInstance *vc = fight_parent(victim);
        double mx = vc ? fight_get(vc, &g_VAR_plr_maxhp) : 0;
        float power = mx > 0 && mx < 1e9 ? (float)(damage / mx) * 12 : 0.4f;
        power = power > 1 ? 1 : power;
        if (vb) {
            sparks(vb, hx, hy, dir, 6 + (int)(10 * power), 2.8f, C_HOT);
            chips(vb, hx, hy, dir, 1 + (int)(3 * power));
            if (power > 0.5f) bolt(vb, hx, hy, hx + dir * frand(vb, 10, 24), hy + frand(vb, -12, 12), 3, 1.0f);
        }
    }
    if (att && att != victim && (int)sget(att, &g_VAR_object_index) == OBJ_EMERALD_BOT) {   /* its blow landed */
        Bot *ab = slot(att, false);
        if (ab) {
            float power = damage / (float)my_dmg(att, ab);
            power = power < 0.3f ? 0.3f : (power > 3 ? 3 : power);
            sparks(ab, hx, hy, dir, 6 + (int)(6 * power), 2.4f + 0.4f * power, C_EMERALD);
            fx(ab, EMF_GLOW, hx, hy, 0.6f + 0.3f * power, 0.6f + 0.3f * power, 0, 2, 1, C_EMERALD);
            if (power >= 1.5f) { chips(ab, hx, hy, dir, 2); motes(ab, hx, hy, 3, 1.0f); }
        }
    }
}

/* ---- step / draw / alarms ---------------------------------------------------------------------------- */
static double state_speed(Bot *b, double sp) {
    if (sp == g_espr[body(b, EM_WALK)]) return 0.34;
    if (sp == g_espr[body(b, EM_RUN)]) return 0.36;
    if (sp == g_espr[body(b, EM_STAND)]) return 0.18;
    if (sp == g_espr[body(b, EM_CHARGE)]) return 0.3;
    return IMG_SPEED;
}
void emerald_step(CInstance *s, CInstance *o) {
    Bot *b = slot(s, true);
    b->clock++;
    if (b->notice_t > 0) b->notice_t--;
    bool pok = parent_ok(s);
    if (pok && !in_air(s) && !knocked(s)) { b->ground_y = sy_(s); b->ground_ok = 1; }
    bool tapped = pok ? shield_double_tap(s, b) : false;
    od_tick(s, b);
    vfx_step(b);
    if (b->move == MV_ULT) {                                   /* the strike runs on its own */
        ult_step(s, b);
        fx_step(b); orb_step(s, b);
        return;
    }
    if (ult_wanted(s, b) && ult_start(s, b)) { fx_step(b); return; }
    if (od_wanted(s, b, tapped)) od_start(s, b);
    RValue ret = rv_undef();
    gml_Script_scr_plr_step(s, o, &ret, 0, 0);                  /* the game's movement / input framework */
    rv_free(&ret);
    if (!pok) {
        if (b->move != MV_NONE) end_move(s, b);
        fx_step(b);
        return;
    }
    if (knocked(s)) {                                           /* knocked out of whatever it was doing */
        b->act_t = 0; b->lunge_t = 0; b->anim = -1;
        if (b->move != MV_NONE) end_move(s, b);
    }
    if (b->lunge_t > 0) {                                       /* the step-in of the current blow */
        b->lunge_t--;
        bset(s, &g_VAR_hspeed, sget(s, &g_VAR_hspeed) + b->lunge_v);
    }
    if (b->anim >= 0) {                                         /* the attack strip: once, then hold */
        int a = body(b, b->anim);
        if (g_espr[a] < 0 || sget(s, &g_VAR_sprite_index) != g_espr[a]) {
            b->anim = -1;
            bset(s, &g_VAR_image_speed, IMG_SPEED);
        } else {
            int n = k_emerald_sprites[a].frames;
            float f = (float)(++b->anim_t) * b->anim_spd;
            bset(s, &g_VAR_image_index, f > n - 1 ? n - 1 : f);
        }
    }
    if (b->act_t > 0 && --b->act_t == 0 && attacking(s)) combo_active(s, b, b->act_move);
    win_check(s, b);
    if (b->fb_on) {                                              /* Instant Powers: the beam it fired, its drones (before the
                                                                    move, so the frame they leave it is not run twice) */
        int t = ++b->fb_t;
        rail_beam(s, b, t, b->fb_mx, b->fb_my, b->fb_dir, b->fb_len, &b->fb_hits);
        if (t > RAIL_FIRE + 30) b->fb_on = 0;
    }
    if (b->dr_free) {
        int t = ++b->dr_ft;
        if (b->move != MV_DRONES) drones_logic(s, b, t, b->dr_dir);
        if (t >= DR_END || b->move == MV_DRONES) b->dr_free = 0;
    }
    switch (b->move) {
    case MV_SAW: saw_step(s, b); break;
    case MV_STOMP: stomp_step(s, b); break;
    case MV_DIVE: dive_step(s, b); break;
    case MV_RAIL: rail_step(s, b); break;
    case MV_DRONES: drones_step(s, b); break;
    case MV_CHARGE: charge_step(s, b); break;
    case MV_GRAB: grab_step(s, b); break;
    case MV_OD: od_step(s, b); break;
    case MV_WIN: win_step(s, b); break;
    default: break;
    }
    if (b->anim < 0 && b->move == MV_NONE && !attacking(s))     /* walk / run / breathe */
        bset(s, &g_VAR_image_speed, state_speed(b, sget(s, &g_VAR_sprite_index)));
    if (!online_mode()) ambient_fx(s, b);
    support_fire(s, b);
    fx_step(b);
    orb_step(s, b);
    /* charge sound / effect, same call as the other fighters */
    RValue v[2] = { rv_real(0.6), rv_real(1) };
    RValue *args[2] = { &v[0], &v[1] };
    RValue r2 = rv_undef();
    gml_Script_scr_char_charge_effect(s, o, &r2, 2, args);
    rv_free(&r2);
}

static void drones_draw(CInstance *s, Bot *b, bool front) {
    float d = facing(s);
    bool out = (b->move == MV_DRONES && b->t > 4) || b->dr_free;
    bool win = b->move == MV_WIN;
    int n = out ? (b->dr_n > N_DRONE ? N_DRONE : b->dr_n) : 2;
    for (int k = 0; k < n; k++) {
        float dx, dy;
        if (out) {
            if (!front) continue;
            dx = b->dr_x[k]; dy = b->dr_y[k];
        } else if (win) {                                           /* the victory: they circle high above it */
            if (!front) continue;
            float a = (float)b->clock * 0.09f + (float)k * 3.14159f;
            dx = sx_(s) + cos_(a) * 26; dy = sy_(s) - 96 + sin_(a) * 6;
        } else {                                                    /* idle: orbiting the shoulders */
            float a = (float)b->clock * 0.06f + (float)k * 3.14159f;
            if ((sin_(a) > 0) != front) continue;
            idle_drone(s, b, k, &dx, &dy);
        }
        blend(s, BM_ADD);
        spr(s, EMF_GLOW, 0, dx, dy + 2, 0.5f, 0.5f, 0, C_EMERALD, b->od ? 0.8f : 0.5f);
        blend(s, BM_NORMAL);
        spr(s, EMF_DRONE, (float)((b->clock / 4) % 2), dx, dy, d, 1, 0, C_WHITE, 1);
    }
}

void emerald_draw(CInstance *s, CInstance *o) {
    (void)o;
    Bot *b = slot(s, true);
    float x = sx_(s), y = sy_(s), d = facing(s);
    bool down = pget(s, &g_VAR_is_fallen) > 0.5 || pget(s, &g_VAR_is_dead) > 0.5;
    decals_draw(s, b);
    if (!down) drones_draw(s, b, false);
    if (b->od && !down) {                                       /* OVERDRIVE: the aura, then the afterimages */
        float pulse = 0.5f + 0.5f * sin_((float)b->clock * 0.25f);
        blend(s, BM_ADD);
        spr(s, EMF_GLOW, 0, x, y - 36, 2.4f, 2.8f, 0, C_EMERALD, 0.16f + 0.1f * pulse);
        int have = b->ghost_n < N_GHOST ? b->ghost_n : N_GHOST;
        for (int i = 0; i < have; i++) {
            Ghost *g = &b->ghost[(b->ghost_n - 1 - i) % N_GHOST];
            float age = (float)(i + 1) / (float)(N_GHOST + 1);
            if (g->spr >= 0 && finite_(g->x) && finite_(g->y))
                YYGML_draw_sprite_ext(s, g->spr, g->img, g->x, g->y, g->xs, 1, 0, C_EMERALD, 0.34f * (1 - age));
        }
        blend(s, BM_NORMAL);
    }
    YYGML_draw_self(s);
    if (!down) {                                                /* the core's glow, pulsing (more while it works) */
        int frame, a = body_anim(s, &frame);
        float cx, cy, pulse = 0.5f + 0.5f * sin_((float)b->clock * 0.12f);
        float boost = (b->move == MV_RAIL || b->move == MV_DRONES || b->move == MV_ULT || b->move == MV_OD) ? 1.6f : 1.0f;
        if (b->od) boost *= 1.3f;
        point_of(a, frame, 1, &cx, &cy);
        blend(s, BM_ADD);
        spr(s, EMF_GLOW, 0, x + d * cx, y + cy, 0.45f * boost, 0.45f * boost, 0, C_EMERALD, (0.2f + 0.25f * pulse) * boost);
        blend(s, BM_NORMAL);
    }
    if (b->move == MV_WIN && b->t > 16) {                       /* the victory: the core throws out rays */
        int frame, a = body_anim(s, &frame);
        float cx, cy;
        point_of(a, frame, 1, &cx, &cy);
        float k = b->t < 30 ? (float)(b->t - 16) / 14 : 1;
        blend(s, BM_ADD);
        for (int r = 0; r < 6; r++)
            spr(s, EMF_RAY, 0, x + d * cx, y + cy, 0.9f + 0.25f * sin_((float)b->clock * 0.1f + r), 1.2f,
                (float)(b->clock * 1.5f + r * 60) , C_EMERALD, 0.5f * k);
        blend(s, BM_NORMAL);
    }
    if (pget(s, &g_VAR_is_dead) > 0.5 && b->dead_t < 120 && (b->clock * 7) % 11 < 5) {   /* its core gutters out */
        blend(s, BM_ADD);
        spr(s, EMF_GLOW, 0, x + d * 2, y - 10, 0.5f, 0.5f, 0, C_EMERALD, 0.5f * (1 - b->dead_t / 120.0f));
        blend(s, BM_NORMAL);
    }
    if (pget(s, &g_VAR_is_defending) > 0.5 && !down) {         /* the hex shield */
        blend(s, BM_ADD);
        spr(s, EMF_HEX, (float)((b->clock / 5) % 4), x + d * 20, y - 34, d, 1, 0, C_WHITE, 0.85f);
        blend(s, BM_NORMAL);
    }
    if (!down) drones_draw(s, b, true);
    if (b->move == MV_RAIL) rail_draw(s, b);
    if (b->fb_on) rail_beam_draw(s, b, b->fb_t, b->fb_mx, b->fb_my, b->fb_dir, b->fb_len);
    if (b->move == MV_GRAB) grab_draw(s, b);
    if (b->move == MV_ULT) ult_draw(s, b);
    orb_draw(s, b);
    fx_draw(s, b);
    vfx_draw(s, b);
    if (b->notice_t > 0) {                                      /* OVERDRIVE! / COOLING */
        const char *text = b->notice_kind == 1 ? "OVERDRIVE!" : "COOLING...";
        int col = b->notice_kind == 1 ? C_HOT : RGB(190, 214, 220);
        float a = b->notice_t > 20 ? 1.0f : (float)b->notice_t / 20.0f;
        YYGML_draw_text_color(x - 29, y - 95, text, 0, 0, 0, 0, 0.8f * a);
        YYGML_draw_text_color(x - 30, y - 96, text, col, col, col, col, a);
    }
    int kb = fight_local_feedback(ctrl(s));
    if (kb) fight_draw_notice(s, kb > 0 ? "Knockback OFF" : "Knockback ON", 0xffffff);
}

/* alarm[3]: an attack starts (scr_plr_step put the move in combo_next) */
void emerald_alarm3(CInstance *s, CInstance *o) {
    (void)o;
    Bot *b = slot(s, true);
    if (b->move == MV_ULT || b->move == MV_OD) return;   /* a press queued before the strike / the power-up: dropped */
    if (parent_ok(s)) pset_b(s, &g_VAR_is_attacking, true);
    bot_combo(s, (int)iget(s, &g_VAR_combo_next));
}

/* alarm[2]: the combo window is over: the next blow, or the end (native copy of scr_alarm2_combo) */
void emerald_alarm2(CInstance *s, CInstance *o) {
    (void)o;
    Bot *b = slot(s, true);
    if (b->move == MV_ULT || b->move == MV_OD) return;
    double next = iget(s, &g_VAR_combo_next);
    RValue *nc = var_slot_r(s, g_VAR_combo_nextcombo.id);
    if (nc && BOOL_RValue(nc) && next > 0) {
        bot_combo(s, (int)next);
        return;
    }
    if (b->move == MV_SAW || b->move == MV_STOMP || b->move == MV_DIVE) b->move = MV_NONE;
    if (next == -1) {
        if (b->move != MV_NONE && b->move != MV_WIN) end_move(s, b);
        if (parent_ok(s)) {
            pset_b(s, &g_VAR_is_attacking, false);
            pset_b(s, &g_VAR_is_airattacking, false);
        }
        b->anim = -1; b->act_t = 0;
        bset(s, &g_VAR_image_speed, IMG_SPEED);
    } else {
        bset_i(s, &g_VAR_alarm, 2, iget(s, &g_VAR_leavecombo_penaltytime));
        iset(s, &g_VAR_combo_next, -1);
    }
}
