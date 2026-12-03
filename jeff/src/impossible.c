/*
 * "Impossible poo": a CPU difficulty after Very hard.
 *
 * The game keeps the difficulty in global.custom_difficulty (1 Easy, 2 Normal, 3 Hard, 4 Very Hard), saved in
 * its ini, and every part of the game reads that number: scr_plr_controls picks scr_ai_easy .. scr_ai_veryhard
 * for each CPU fighter, and the game modes and rewards use it too. Impossible poo leaves the number at 4, so
 * all of that stays as for Very Hard, and keeps one more switch of its own in a small file of ours
 * (impossible_poo.txt in the game's save folder). Impossible poo is on while the number is 4 and the switch
 * is on.
 *
 *  - The difficulty button (o_menu_config_difficulty). A click (Mouse_7, decompiled 0x170403c) steps 1 > 2 > 3 >
 *    4 > 1 and writes the number to the ini. Now Very Hard steps to Impossible poo (the switch goes on, the
 *    number stays 4), and Impossible poo steps on to Easy (the switch goes off, then the stock click). The
 *    button's Draw (0x170455c) is drawn here while Impossible poo is on, the stock way with our label: the
 *    button, the title above it in the settings (room 13), the label ("Bots: " in front of it in room 2), and in
 *    the match setup (room 36) five red marks where Very Hard has four.
 *  - The CPU. scr_ai_veryhard (0x111c9f0) runs for each CPU fighter's controller every step and writes its
 *    keys (key_left .. key_charge, keyp_action1 / keyp_action2 / keyp_special) with a lot of random choice in
 *    between. With Impossible poo on (and not online), the stock script still runs, then the brain below sets
 *    the keys again: it guards (97 times in 100, at once) the moment the other fighter presses an attack
 *    in reach, or a hitbox or projectile of theirs is about to touch it, jumps or backs off from what cannot
 *    be guarded, answers a finished attack with its own, hits fighters that are hurt or guarding until the
 *    guard breaks, waits over a knocked-down fighter to hit it as it gets up, fires its powers at range,
 *    finishes combos with the second power, and charges its mana when it is safe. It uses the same keys a
 *    player has, so it works with every fighter, the stock ones, the Creator's and ours.
 *  - It cheats a little more: its mana comes back by itself (30 a second, Mana Regen's rate) up to one short of
 *    a full bar (our fighters' CPUs fire their ultimate on any power press with a full bar; that may happen
 *    at most every 30 s), and its guard points (7, one used up by each guarded hit) come back four times as
 *    fast as the game's.
 *  - It doesn't get stuck: a power that isn't flying (a turret, a minion, a wall) counts only while it
 *    touches; guarding 40 frames with nothing landing on the guard (a long wind-up that never comes) it
 *    stops guarding for a while and attacks; it waits at most 45 frames for an attack in front to end; it
 *    jumps away from an unguardable hit once, not every frame; it doesn't turn back and forth over a fighter
 *    right above it.
 *  - Its hits take twice the HP and the hits it takes half (combat_subtract asks impossible_damage_scale),
 *    only between a CPU running this brain and a local player.
 * Online nothing changes: no CPU brain, no damage change (the shared rules of online play stay the game's).
 */
#include "fight.h"

enum {
    OBJ_PLAYER_CONTROL = 431, OBJ_MASK_HIT = 224,
    ROOM_BOTS = 2, ROOM_SETTINGS = 13, ROOM_MATCH_SETUP = 36,
    SPR_DIFFICULTY_MARK = 770, FONT_TITLE = 6, FONT_LABEL = 0,
    VERY_HARD = 4, ROLE_CPU = 2,
};

/* the brain's numbers, in the game's pixels and frames (at 60 fps) */
enum {
    MELEE_X = 56, MELEE_Y = 40,            /* close enough to attack */
    THREAT_X = 92, THREAT_Y = 60,          /* an attack starting this close is guarded */
    HIT_MARGIN = 14, HIT_LOOK = 3, SHOT_LOOK = 18,
    SKILL_MIN = 70, SKILL_MAX = 380, SKILL_Y = 44,
    CHARGE_FAR = 230, CHARGE_NEAR = 170,
    NEAR_X = 150, LEVEL_Y = 70,            /* nearer than this (and level): the brain also steers */
    WAKE_X = 44,
    GUARD_PERCENT = 97, GUARD_TAIL = 8, PUNISH_FRAMES = 24, SKILL_COOLDOWN = 40, SKILL_WHIM = 6,
    FINISH_PRESSES = 4,
    GUARD_PATIENCE = 40, IGNORE_FRAMES = 45,   /* guarding this long with nothing landing on the guard: it's no attack */
    WAIT_PATIENCE = 45,                    /* waiting this long for their attack to end: go in anyway */
    ULT_COOLDOWN = 1800,                   /* our fighters' CPU ultimate (a power pressed on a full bar): 30 s apart */
    OBJ_JEFF = 685, OBJ_SCYTHER = 686, OBJ_GREY = 687, OBJ_EMERALD = 690,   /* CPUs with a full-bar ultimate */
    STILL_MARGIN = 4,                      /* a power that isn't moving counts only when it touches */
    GUARD_MAX = 7, GUARD_REFILL = 10,      /* its guard: +1 every 10 frames (the game's own: every 40) */
    BRAIN_SLOTS = 8, BRAIN_RECENT = 120, SCAN_LIMIT = 256,
};
#define DAMAGE_DEALT 2.0
#define DAMAGE_TAKEN 0.5
#define MANA_REFILL 0.5                    /* a frame (x global.deltatime): 30 a second, Mana Regen's rate */
#define LABEL "Impossible poo"
#define LABEL_BOTS "Bots: Impossible poo"
#define POO_FILE "impossible_poo.txt"

extern unsigned g_mod_frames;            /* hooks.c: one per frame */

void stock_difficulty_click(CInstance *s, CInstance *o);
void stock_difficulty_draw(CInstance *s, CInstance *o);
RValue *stock_ai_veryhard(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args);

/* ---- the switch (our file) ---------------------------------------------------------------------- */
static int poo_state = -1;               /* -1: the file not read yet */

static double file_handle(RValue *result) {
    int kind = result->kind & KIND_MASK;
    double id = kind == VALUE_UNDEFINED ? -1 : rv_num(result);
    rv_free(result);
    return id == id ? id : -1;
}

static bool poo_switch(void) {
    if (poo_state >= 0 || !g_pGlobal) return poo_state == 1;
    CInstance *g = g_pGlobal;
    poo_state = 0;
    RValue path = rv_undef(), result = rv_undef();
    YYCreateString(&path, POO_FILE);
    F_FileExists(&result, g, g, 1, &path);
    bool found = BOOL_RValue(&result);
    rv_free(&result);
    if (found) {
        F_FileTextOpenRead(&result, g, g, 1, &path);
        double id = file_handle(&result);
        if (id >= 0) {
            RValue handle = rv_real(id);
            F_FileTextReadReal(&result, g, g, 1, &handle);
            poo_state = rv_num(&result) == 1;
            rv_free(&result);
            F_FileTextClose(&result, g, g, 1, &handle);
            rv_free(&result);
        }
    }
    rv_free(&path);
    return poo_state == 1;
}

static void poo_save(bool on) {
    poo_state = on;
    if (!g_pGlobal) return;
    CInstance *g = g_pGlobal;
    RValue path = rv_undef(), result = rv_undef();
    YYCreateString(&path, POO_FILE);
    F_FileTextOpenWrite(&result, g, g, 1, &path);
    double id = file_handle(&result);
    rv_free(&path);
    if (id < 0) return;
    RValue args[2] = {rv_real(id), rv_real(on ? 1 : 0)};
    F_FileTextWriteReal(&result, g, g, 2, args);
    rv_free(&result);
    F_FileTextClose(&result, g, g, 1, &args[0]);
    rv_free(&result);
}

static double difficulty(void) {
    return g_pGlobal ? fight_get(g_pGlobal, &g_VAR_custom_difficulty) : 0;
}

/* Impossible poo is the chosen difficulty */
bool impossible_poo(void) { return difficulty() == VERY_HARD && poo_switch(); }

/* ---- the difficulty button ----------------------------------------------------------------------- */
void difficulty_click(CInstance *s, CInstance *o) {
    bool on = poo_switch();
    if (difficulty() == VERY_HARD && !on) { poo_save(true); return; }   /* Very Hard > Impossible poo */
    if (on) poo_save(false);                                           /* Impossible poo > Easy */
    stock_difficulty_click(s, o);
}

static int room_of(CInstance *s) {
    RValue room = rv_undef();
    GV_Room(s, ARRAY_INDEX_NONE, &room);
    int k = room.kind & KIND_MASK;
    int rm = k == VALUE_REF || k == VALUE_INT32 ? room.v32
           : (k == VALUE_REAL || k == VALUE_INT64) ? (int)rv_num(&room) : -1;
    rv_free(&room);
    return rm;
}

static float text_width(CInstance *s, RValue *text) {
    RValue result = rv_undef();
    F_StringWidth(&result, s, s, 1, text);
    double w = rv_num(&result);
    rv_free(&result);
    return w == w && w >= 0 && w < 4096 ? (float)w : 0;
}

/* draw_text_colour(x, y, text, col x4, alpha) - the stock draw, which takes the string as it is */
static void draw_text(CInstance *s, float x, float y, const RValue *text, int col, float alpha) {
    RValue v[8] = {rv_real(x), rv_real(y), *text, rv_real(col), rv_real(col), rv_real(col), rv_real(col),
                   rv_real(alpha)};
    RValue *args[8];
    for (int i = 0; i < 8; ++i) args[i] = &v[i];
    RValue result = rv_undef();
    YYGML_CallLegacyFunction(s, s, &result, 8, g_FUNC_draw_text_colour.id, args);
    rv_free(&result);
}

/* text centred on x like the stock button: a black shadow one pixel left and down, then the colour */
static void draw_centred(CInstance *s, float x, float y, const RValue *text, int col, float alpha) {
    float half = text_width(s, (RValue *)text) / 2;
    draw_text(s, x - half - 1, y + 1, text, 0, alpha);
    draw_text(s, x - half, y, text, col, alpha);
}

static int poo_red(void) {                     /* a slow pulse between two reds (BGR) */
    unsigned t = g_mod_frames % 60;
    unsigned k = t < 30 ? t : 60 - t;          /* 0..30..0 */
    unsigned gb = 24 + k * 2;
    return (int)(gb << 16 | gb << 8 | 0xff);
}

void difficulty_draw(CInstance *s, CInstance *o) {
    if (!impossible_poo()) { stock_difficulty_draw(s, o); return; }
    float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
    float alpha = (float)fight_builtin(s, &g_VAR_image_alpha);
    YYGML_draw_sprite_ext(s, (int)fight_builtin(s, &g_VAR_sprite_index), (float)fight_builtin(s, &g_VAR_image_index),
                          x, y, 1, 1, 0, 0xffffff, alpha);
    int room = room_of(s);
    if (room == ROOM_SETTINGS) {                /* the title above the button, white */
        YYGML_draw_set_font(FONT_TITLE);
        fight_set(s, &g_VAR_col, 0xffffff);
        RValue *title = var_slot_r(s, g_VAR_txt.id);
        if (title && (title->kind & KIND_MASK) == VALUE_STRING) draw_centred(s, x, y - 34, title, 0xffffff, alpha);
    }
    YYGML_draw_set_font(FONT_LABEL);
    fight_set(s, &g_VAR_col, fight_get(g_pGlobal, &g_VAR_col_buttons));   /* as the stock draw leaves it */
    RValue label = rv_undef();
    YYCreateString(&label, room == ROOM_BOTS ? LABEL_BOTS : LABEL);
    draw_centred(s, x, y - 10, &label, poo_red(), alpha);
    rv_free(&label);
    if (room == ROOM_MATCH_SETUP)               /* Very Hard: four white marks. Five, red. */
        for (int i = 0; i < 5; ++i)
            YYGML_draw_sprite_ext(s, SPR_DIFFICULTY_MARK, 0, x - 50 + 25 * i, y + 18, 1, 1, 0, 0x2020ff, 1);
}

/* ---- the brain ------------------------------------------------------------------------------------ */
typedef struct {
    bool left, right, up, down, defend, charge, action1, action2, special;
} Keys;

typedef struct {
    int id;                    /* the CPU controller's instance id (0: free) */
    unsigned frame;            /* g_mod_frames of its last think */
    unsigned rng;
    Keys keys;                 /* what it chose this frame (a second call in the same frame repeats it) */
    bool chose;                /* it chose keys this frame (else the stock ones stay) */
    int guard_tail;            /* frames it keeps guarding after the threat */
    bool threat_before, guard_this;
    float guard_clock;         /* frames towards its next point of guard */
    bool enemy_attacked;       /* the other fighter was attacking last frame */
    int punish;                /* frames left to answer a finished attack */
    int skill_wait;
    int presses;               /* attack presses in this exchange */
    int guard_quiet;           /* frames guarded in a row with no guard point lost (nothing landing) */
    double guard_before;       /* its guard points last frame */
    int ignore;                /* frames it ignores threats (a turret, a wall, a long wind-up that never comes) */
    int waited;                /* frames spent waiting for their attack to end */
    int ult_wait;              /* frames before our fighters may use their ultimate again */
    bool jumped;               /* it already jumped away from this threat */
    int roll_age;              /* frames since it decided whether to guard this threat */
    bool kicks;                /* this exchange: kicks (action2) instead of punches */
    bool engaged;              /* the attack under way is one of the brain's */
    bool finish;               /* end this string with the second power */
} Brain;
static Brain brains[BRAIN_SLOTS];

static unsigned brain_rand(Brain *b) {
    unsigned x = b->rng ? b->rng : 0x2545f491u ^ (unsigned)b->id * 2654435761u ^ g_mod_frames * 0x9e3779b9u;
    if (!x) x = 1;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return b->rng = x;
}

static Brain *brain_for(int id, bool make) {
    if (!id) return 0;                                                 /* (instance ids start at 100000) */
    int pick = -1;
    for (int i = 0; i < BRAIN_SLOTS; ++i) {
        if (brains[i].id == id) return &brains[i];
        if (pick >= 0 && !brains[pick].id) continue;                   /* a free slot first */
        if (pick < 0 || !brains[i].id || g_mod_frames - brains[i].frame > g_mod_frames - brains[pick].frame)
            pick = i;                                                  /* else the stalest */
    }
    if (!make) return 0;
    Brain *b = &brains[pick];
    for (unsigned char *p = (unsigned char *)b, *e = p + sizeof *b; p < e; ++p) *p = 0;
    b->id = id;
    b->frame = g_mod_frames - 1;
    return b;
}

static bool flag(CInstance *i, const YYVAR *v) { return fight_get(i, v) > 0.5; }

/* -1: the variable was never set on that instance */
static int flag_or_unset(CInstance *i, const YYVAR *v) {
    const RValue *value = var_slot_r(i, v->id);
    if (!value || (value->kind & KIND_MASK) == VALUE_UNDEFINED) return -1;
    return fight_get(i, v) > 0.5;
}

typedef struct { float l, t, r, b; } Box;

static Box box_of(CInstance *i) {
    Box k = {(float)fight_builtin(i, &g_VAR_bbox_left), (float)fight_builtin(i, &g_VAR_bbox_top),
             (float)fight_builtin(i, &g_VAR_bbox_right), (float)fight_builtin(i, &g_VAR_bbox_bottom)};
    if (!(k.r >= k.l && k.b >= k.t && k.r - k.l < 4096 && k.b - k.t < 4096)) {
        float x = (float)fight_builtin(i, &g_VAR_x), y = (float)fight_builtin(i, &g_VAR_y);
        k = (Box){x - 4, y - 4, x + 4, y + 4};
    }
    return k;
}

typedef struct { bool on, unguardable, shot; } Threat;

/* the other fighter's hitboxes (o_mask_hit) and powers (children of the skill parent) about to touch ours */
static void scan_hits(CInstance *mf, CInstance *enemy, int object, int look, Threat *t) {
    RValue count = rv_undef(), obj = rv_real(object);
    F_InstanceNumber(&count, mf, mf, 1, &obj);
    int n = (int)rv_num(&count);
    rv_free(&count);
    if (n <= 0) return;
    Box me = box_of(mf);
    for (int i = 0; i < n && i < SCAN_LIMIT; ++i) {
        RValue found = rv_undef(), lookup[] = {obj, rv_real(i)};
        F_InstanceFind(&found, mf, mf, 2, lookup);
        CInstance *hit = fight_instance(&found);
        rv_free(&found);
        if (!hit || fight_instance(var_slot_r(hit, g_VAR_obj_parent.id)) != enemy) continue;
        Box h = box_of(hit);
        float hs = (float)fight_builtin(hit, &g_VAR_hspeed), vs = (float)fight_builtin(hit, &g_VAR_vspeed);
        if (!(hs == hs) || hs > 64 || hs < -64) hs = 0;
        if (!(vs == vs) || vs > 64 || vs < -64) vs = 0;
        /* a power that isn't flying (a turret, a minion, a wall, a tree ...) counts only while it touches */
        bool still = object != OBJ_MASK_HIT && __builtin_fabsf(hs) + __builtin_fabsf(vs) < 1;
        int frames = still ? 0 : look;
        float margin = still ? STILL_MARGIN : HIT_MARGIN;
        for (int f = 0; f <= frames; ++f) {
            float ox = hs * f, oy = vs * f;
            if (h.l + ox <= me.r + margin && h.r + ox >= me.l - margin &&
                h.t + oy <= me.b + margin && h.b + oy >= me.t - margin) {
                t->on = true;
                if (flag_or_unset(hit, &g_VAR_can_defend) == 0) t->unguardable = true;
                if (object != OBJ_MASK_HIT) t->shot = true;
                break;
            }
        }
    }
}

typedef struct { CInstance *ctl, *fighter; float dx, dy; } Enemy;

/* the nearest live controller of another team, with its fighter */
static bool nearest_enemy(CInstance *s, CInstance *mf, Enemy *out) {
    double team = fight_get(s, &g_VAR_plr_team);
    float mx = (float)fight_builtin(mf, &g_VAR_x), my = (float)fight_builtin(mf, &g_VAR_y);
    RValue count = rv_undef(), obj = rv_real(OBJ_PLAYER_CONTROL);
    F_InstanceNumber(&count, s, s, 1, &obj);
    int n = (int)rv_num(&count);
    rv_free(&count);
    float best = 1e30f;
    out->ctl = 0;
    for (int i = 0; i < n && i < 32; ++i) {
        RValue found = rv_undef(), lookup[] = {obj, rv_real(i)};
        F_InstanceFind(&found, s, s, 2, lookup);
        CInstance *c = fight_instance(&found);
        rv_free(&found);
        if (!c || c == s || fight_get(c, &g_VAR_plr_team) == team || flag(c, &g_VAR_is_dead)) continue;
        CInstance *f = fight_instance(var_slot_r(c, g_VAR_plr_child.id));
        if (!f || fight_parent(f) != c) continue;
        float dx = (float)fight_builtin(f, &g_VAR_x) - mx, dy = (float)fight_builtin(f, &g_VAR_y) - my;
        if (!(dx == dx && dy == dy)) continue;
        float d = __builtin_fabsf(dx) + 2 * __builtin_fabsf(dy);
        if (d < best) { best = d; *out = (Enemy){c, f, dx, dy}; }
    }
    return out->ctl != 0;
}

static void write_keys(CInstance *s, const Keys *k) {
    fight_set_bool(s, &g_VAR_key_left, k->left);
    fight_set_bool(s, &g_VAR_key_right, k->right);
    fight_set_bool(s, &g_VAR_key_up, k->up);
    fight_set_bool(s, &g_VAR_key_down, k->down);
    fight_set_bool(s, &g_VAR_key_defend, k->defend);
    fight_set_bool(s, &g_VAR_key_charge, k->charge);
    fight_set_bool(s, &g_VAR_keyp_action1, k->action1);
    fight_set_bool(s, &g_VAR_keyp_action2, k->action2);
    fight_set_bool(s, &g_VAR_keyp_special, k->special);
}

static void toward(Keys *k, int dir) { k->left = dir < 0; k->right = dir > 0; }

static void think(CInstance *s, Brain *b) {
    CInstance *mf = fight_instance(var_slot_r(s, g_VAR_plr_child.id));
    Enemy e;
    b->chose = false;
    if (!mf || fight_parent(mf) != s || !nearest_enemy(s, mf, &e)) return;   /* the stock keys stay */

    Keys k = {0};
    /* what the stock script chose to move with (it knows the walls and platforms) */
    Keys stock = {.left = flag(s, &g_VAR_key_left), .right = flag(s, &g_VAR_key_right), .up = flag(s, &g_VAR_key_up)};
    if (stock.left && stock.right) stock.left = stock.right = false;
    float adx = __builtin_fabsf(e.dx), ady = __builtin_fabsf(e.dy);
    int dir = e.dx >= 0 ? 1 : -1;
    int facing = fight_builtin(mf, &g_VAR_image_xscale) >= 0 ? 1 : -1;
    int enemy_facing = fight_builtin(e.fighter, &g_VAR_image_xscale) >= 0 ? 1 : -1;

    bool air = flag(s, &g_VAR_is_onair), attacking = flag(s, &g_VAR_is_attacking);
    bool hurt = flag(s, &g_VAR_is_hurt) || flag(s, &g_VAR_is_fallen), can_move = flag(s, &g_VAR_can_move);
    bool e_attacking = flag(e.ctl, &g_VAR_is_attacking), e_hurt = flag(e.ctl, &g_VAR_is_hurt);
    bool e_down = flag(e.ctl, &g_VAR_is_fallen), e_guard = flag(e.ctl, &g_VAR_is_defending);
    bool e_charging = flag(e.ctl, &g_VAR_is_charging);
    double mana = fight_get(s, &g_VAR_plr_energy), mana_max = fight_get(s, &g_VAR_plr_maxenergy);
    double cost1 = fight_get(mf, &g_VAR_energy_skill1_cost), cost2 = fight_get(mf, &g_VAR_energy_skill2_cost);
    double guard_left = fight_get(s, &g_VAR_defend_charge);
    bool power1 = cost1 > 0 && mana >= cost1, power2 = cost2 > 0 && mana >= cost2;

    if (b->skill_wait > 0) --b->skill_wait;
    if (b->punish > 0) --b->punish;
    if (b->ult_wait > 0) --b->ult_wait;
    if (guard_left < b->guard_before) b->guard_quiet = 0;          /* a hit landed on its guard: a real attack */
    b->guard_before = guard_left;
    /* a power press on a full bar is our fighters' CPU ultimate: not more often than every 30 s */
    int body = (int)fight_builtin(mf, &g_VAR_object_index);
    bool ult_body = body == OBJ_JEFF || body == OBJ_SCYTHER || body == OBJ_GREY || body == OBJ_EMERALD;
    double bar = mana_max > 0 && mana_max < 100 ? mana_max : 100;
    if (ult_body && mana + 0.001 >= bar && b->ult_wait) power1 = power2 = false;
    /* no turning back and forth over a fighter right above or below it */
    if (adx < 6) dir = facing;
    if (b->enemy_attacked && !e_attacking) b->punish = PUNISH_FRAMES;   /* their attack just ended */
    b->enemy_attacked = e_attacking;
    if (!e_hurt && !e_down) b->finish = false;

    if (hurt) {                                  /* nothing to do until it can move again */
        b->guard_tail = 0; b->presses = 0; b->engaged = false; b->finish = false;
        goto done;
    }

    /* 1. guard - or get away from what cannot be guarded */
    Threat t = {0};
    scan_hits(mf, e.ctl, OBJ_MASK_HIT, HIT_LOOK, &t);
    scan_hits(mf, e.ctl, OBJ_PARENT_SKILL, SHOT_LOOK, &t);
    /* it reads the buttons: an attack or power pressed in reach is guarded before it even starts */
    bool e_press = flag(e.ctl, &g_VAR_keyp_action1) || flag(e.ctl, &g_VAR_keyp_action2) ||
                   flag(e.ctl, &g_VAR_keyp_special);
    bool melee = (e_attacking || e_press) && adx <= THREAT_X && ady <= THREAT_Y && (enemy_facing == -dir || adx < 24);
    bool threat = t.on || melee;
    if (b->ignore > 0) { --b->ignore; threat = false; }
    bool can_guard = !air && can_move && !attacking && guard_left >= 1;
    if (threat) {
        if (!b->threat_before) b->jumped = false;
        /* a new threat: guarded 97 times in 100, at once. A miss is a moment's lapse: 12 frames, then it decides again */
        if (!b->threat_before || (!b->guard_this && b->roll_age >= 12)) {
            b->guard_this = brain_rand(b) % 100 < GUARD_PERCENT;
            b->roll_age = 0;
        }
        ++b->roll_age;
        b->threat_before = true;
        if (b->guard_this && !attacking) {
            if (t.unguardable || guard_left < 1) {
                toward(&k, -dir);                                 /* back off; jump what flies at it, once */
                k.up = !air && !b->jumped && (t.shot || t.unguardable);
                if (k.up) b->jumped = true;
                goto done;
            }
            if (can_guard) {
                /* guarding on and on with nothing landing (a turret or wall by it, a long wind-up): not an
                   attack after all - it stops guarding for a while and goes in */
                if (++b->guard_quiet >= GUARD_PATIENCE) {
                    b->guard_quiet = 0; b->guard_tail = 0; b->ignore = IGNORE_FRAMES;
                    goto think_on;
                }
                k.defend = true;
                b->guard_tail = GUARD_TAIL;
                goto done;
            }
        }
    } else {
        b->threat_before = false;
        if (!e_attacking) b->guard_tail = 0;     /* their string is over */
        if (!b->guard_tail) b->guard_quiet = 0;
        if (b->guard_tail > 0) {                 /* between the hits of a string */
            --b->guard_tail;
            if (can_guard) { k.defend = true; goto done; }
        }
    }

think_on:
    if (attacking) {                             /* keep the string going */
        if (b->engaged && adx <= MELEE_X + 24 && ady <= MELEE_Y) {
            if (b->kicks) k.action2 = true; else k.action1 = true;
            if (++b->presses >= FINISH_PRESSES && power2 && (e_hurt || e_down)) b->finish = true;
        }
        goto done;
    }
    b->engaged = false;

    /* the string is over: the second power to end it while they still reel */
    if (b->finish && e_hurt && !b->skill_wait && power2 && adx <= SKILL_MAX && ady <= SKILL_Y) {
        if (facing != dir) { toward(&k, dir); goto done; }
        k.down = true; k.special = true;
        b->finish = false;
        b->skill_wait = SKILL_COOLDOWN;
        goto done;
    }

    if (ady > LEVEL_Y) {                          /* another floor: the stock script finds the way */
        k.left = stock.left; k.right = stock.right; k.up = stock.up;
        goto done;
    }

    /* 2. close: hit (turn first) - not a knocked-down fighter: stand over it and hit it as it gets up */
    if (adx <= MELEE_X && ady <= MELEE_Y) {
        if (e_down) {
            if (adx < 20) toward(&k, -dir);
            goto done;
        }
        if (facing != dir) { toward(&k, dir); goto done; }
        b->engaged = true;
        b->kicks = brain_rand(b) % 100 < 40;
        if (b->kicks) k.action2 = true; else k.action1 = true;
        b->presses = 1;
        goto done;
    }

    /* 3. at range: a power (at a charging or open fighter, or into the gap after its attack) */
    if (adx >= SKILL_MIN && adx <= SKILL_MAX && ady <= SKILL_Y && !b->skill_wait && !e_guard && !e_down &&
        (power1 || power2) && (e_charging || b->punish || e_hurt || brain_rand(b) % 100 < SKILL_WHIM)) {
        if (facing != dir) { toward(&k, dir); goto done; }
        k.special = true;
        k.down = power2 && (!power1 || mana >= cost1 + cost2);   /* the second power when there is plenty */
        b->skill_wait = SKILL_COOLDOWN;
        goto done;
    }

    /* 4. far and safe: charge mana */
    double want = cost2 > 0 && cost2 <= mana_max ? cost2 : mana_max * 0.6;
    bool charging = flag(s, &g_VAR_is_charging);
    if (!air && mana_max > 0 && mana < want && !e_attacking &&
        (adx > CHARGE_FAR || (charging && adx > CHARGE_NEAR))) {
        k.charge = true;
        goto done;
    }

    /* 5. its attack is still out in front: wait for the gap, then go in */
    if (e_attacking && !b->punish && adx <= THREAT_X + 60 && ady <= THREAT_Y && b->waited < WAIT_PATIENCE) {
        ++b->waited;
        goto done;
    }
    if (!e_attacking) b->waited = 0;

    /* 6. go to it: near, straight at it (to wake-up range over a knocked-down one); far, the stock way */
    if (e_down && adx <= WAKE_X + 10) goto done;
    if (adx <= NEAR_X) toward(&k, dir);
    else { k.left = stock.left; k.right = stock.right; }
    k.up = stock.up && !(adx <= NEAR_X && ady <= MELEE_Y);
    if (!k.left && !k.right) toward(&k, dir);

done:
    if (k.special && ult_body && mana + 0.001 >= bar) b->ult_wait = ULT_COOLDOWN;
    b->keys = k;
    b->chose = true;
    write_keys(s, &k);
}

/* its mana comes back by itself (30 a second) and its guard four times as fast as the game's */
static void refill(CInstance *s, Brain *b) {
    float dt = fight_delta();
    double mana = fight_get(s, &g_VAR_plr_energy), mana_max = fight_get(s, &g_VAR_plr_maxenergy);
    double top = (mana_max < 100 ? mana_max : 100) - 1;      /* one short of a full bar: no free ultimates */
    if (mana_max > 0 && mana_max < 1e9 && mana == mana && mana < top && mana > -1e9)
        fight_set(s, &g_VAR_plr_energy, mana + MANA_REFILL * dt < top ? mana + MANA_REFILL * dt : top);
    double guard = fight_get(s, &g_VAR_defend_charge);
    if (!(guard == guard) || guard >= GUARD_MAX || guard < -1e9) { b->guard_clock = 0; return; }
    b->guard_clock += dt;
    if (b->guard_clock >= GUARD_REFILL) {
        b->guard_clock = 0;
        double next = (double)(long long)guard + 1;
        fight_set(s, &g_VAR_defend_charge, next < GUARD_MAX ? next : GUARD_MAX);
    }
}

static bool brain_allowed(CInstance *s) {
    return s && impossible_poo() && fight_local_active() && fight_get(s, &g_VAR_plr_controller) == ROLE_CPU &&
           !flag(s, &g_VAR_is_dead);
}

RValue *ai_veryhard(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    RValue *result = stock_ai_veryhard(s, o, ret, count, args);
    if (!brain_allowed(s)) return result;
    Brain *b = brain_for((int)fight_builtin(s, &g_VAR_id), true);
    if (!b) return result;
    if (b->frame == g_mod_frames) {                                  /* twice in one frame: the same keys */
        if (b->chose) write_keys(s, &b->keys);
        return result;
    }
    b->frame = g_mod_frames;
    refill(s, b);
    think(s, b);
    return result;
}

/* combat_subtract: the damage of the hit in progress (the hitbox's owner against the victim's controller) */
double impossible_damage_scale(CInstance *victim) {
    if (!victim || !impossible_poo() || !fight_local_active()) return 1;
    CInstance *hit = impact_current_hitbox();
    CInstance *attacker = hit ? fight_instance(var_slot_r(hit, g_VAR_obj_parent.id)) : 0;
    if (!attacker || attacker == victim) return 1;
    Brain *a = brain_for((int)fight_builtin(attacker, &g_VAR_id), false);
    Brain *v = brain_for((int)fight_builtin(victim, &g_VAR_id), false);
    bool a_cpu = a && g_mod_frames - a->frame <= BRAIN_RECENT;
    bool v_cpu = v && g_mod_frames - v->frame <= BRAIN_RECENT;
    if (a_cpu && fight_local_human(victim)) return DAMAGE_DEALT;
    if (v_cpu && fight_local_human(attacker)) return DAMAGE_TAKEN;
    return 1;
}

#ifndef HOST_TEST
__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global stock_difficulty_click\n"
    "stock_difficulty_click:\n"
    "    sub sp, sp, #0xa0\n"
    "    b difficulty_click_cont\n"
    ".global stock_difficulty_draw\n"
    "stock_difficulty_draw:\n"
    "    stp d11, d10, [sp, #-0x80]!\n"
    "    b difficulty_draw_cont\n"
    ".global stock_ai_veryhard\n"
    "stock_ai_veryhard:\n"
    "    stp d9, d8, [sp, #-0x70]!\n"
    "    b ai_veryhard_cont\n"
);
#endif
