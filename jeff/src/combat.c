/* Combat changes use the live controller, including when the fighter changes form. */
#include "fight.h"

RValue *stock_collision(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_plr_step(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *subtract_rvalue(RValue *, const RValue *);
RValue *stock_add_integer(RValue *, int);

enum { OBJ_MATCH_CONTROLLER = 28 };

static bool no_knockback;
static unsigned feedback_remaining;
static CInstance *feedback_controller;

static bool numeric(const RValue *value) {
    if (!value) return false;
    switch (value->kind & KIND_MASK) {
    case VALUE_REAL: case VALUE_BOOL: case VALUE_INT32: case VALUE_INT64: return true;
    default: return false;
    }
}

static double value_number(const RValue *value) {
    /* The runner stores a typed resource or instance ID in the low word. */
    if (value && (value->kind & KIND_MASK) == VALUE_REF) return value->v32;
    return numeric(value) ? rv_num(value) : 0;
}

CInstance *fight_instance(const RValue *value) {
    if (!value) return 0;
    int kind = value->kind & KIND_MASK;
    if (kind == VALUE_OBJECT) return value->ptr;
    if (kind != VALUE_REF && !numeric(value)) return 0;
    int id = INT32_RValue(value);
    return id >= 100000 ? YYGML_FindInstance(id) : 0;
}

CInstance *fight_parent(CInstance *fighter) {
    return fighter ? fight_instance(var_slot_r(fighter, g_VAR_parent.id)) : 0;
}

double fight_get(CInstance *instance, const YYVAR *var) {
    const RValue *value = instance ? var_slot_r(instance, var->id) : 0;
    return value_number(value);
}

void fight_set(CInstance *instance, const YYVAR *var, double number) {
    RValue *value = var_slot_w(instance, var->id);
    rv_free(value);
    *value = rv_real(number);
}

void fight_set_bool(CInstance *instance, const YYVAR *var, bool enabled) {
    RValue *value = var_slot_w(instance, var->id);
    rv_free(value);
    *value = rv_bool(enabled);
}

double fight_builtin(CInstance *instance, const YYVAR *var) {
    RValue value = rv_undef();
    Variable_GetBuiltIn_Direct(instance, var->id, ARRAY_INDEX_NONE, &value);
    double number = value_number(&value);
    rv_free(&value);
    return number;
}

void fight_set_builtin(CInstance *instance, const YYVAR *var, double number) {
    RValue value = rv_real(number);
    Variable_SetValue_Direct(instance, var->id, ARRAY_INDEX_NONE, &value);
}

bool fight_local_human(CInstance *controller) {
    double role = fight_get(controller, &g_VAR_plr_controller);
    return role == 1 || role == 3;
}

bool fight_local_active(void) {
    if (online_mode() || !g_pGlobal || fight_get(g_pGlobal, &g_VAR_game_freeze) > 0.5) return false;

    /* The match controller owns match_over. game_freeze is global. */
    RValue lookup[] = {rv_real(OBJ_MATCH_CONTROLLER), rv_real(0)};
    RValue result = rv_undef();
    F_InstanceFind(&result, g_pGlobal, g_pGlobal, 2, lookup);
    CInstance *match = fight_instance(&result);
    rv_free(&result);
    return !match || fight_get(match, &g_VAR_match_over) <= 0.5;
}

/* An overflowing training dummy cannot show or subtract ordinary hit values. */
static void normalize_training_hp(CInstance *fighter, CInstance *controller) {
    if (fight_get(controller, &g_VAR_plr_controller) != 2 ||
        !(fight_get(controller, &g_VAR_plr_hp) >= 0x1p63 ||
          fight_get(controller, &g_VAR_plr_maxhp) >= 0x1p63)) return;
    RValue room = rv_undef();
    GV_Room(fighter, ARRAY_INDEX_NONE, &room);
    int id = (int)value_number(&room);
    rv_free(&room);
    if (id != 92) return;                            /* rm_training */
    double hp = fight_get(controller, &g_VAR_plr_hp);
    double max = fight_get(controller, &g_VAR_plr_maxhp);
    if (max >= 0x1p63 || !(max > 0)) {
        max = fight_get(fighter, &g_VAR_stats_hp);
        if (!(max > 0 && max <= 1000000)) max = 100000;
        fight_set(controller, &g_VAR_plr_maxhp, max);
    }
    if (hp > max) fight_set(controller, &g_VAR_plr_hp, max);
}

static void refill_mana(CInstance *controller) {
    double max = fight_get(controller, &g_VAR_plr_maxenergy);
    if (max > 0 && fight_get(controller, &g_VAR_plr_energy) < max)
        fight_set(controller, &g_VAR_plr_energy, max);
}

/* the game's own pacing (scr_set_deltatime): 1 a frame at 60 fps, 2 at 30, clamped as the game does */
float fight_delta(void) {
    double d = g_pGlobal ? fight_get(g_pGlobal, &g_VAR_deltatime) : 1;
    return d >= 0.25 && d <= 3 ? (float)d : 1.0f;
}

/* ---- Mana Regen (Cheats panel bit 12; the local player in a local fight) -------------------------
   The bar refills by itself, for ever: half a second after mana was last spent it comes back at the
   game's own charging speed (scr_plr_step adds 0.5 x global.deltatime a frame while the charge key is
   held: 30 a second, a bar of 100 in 3.3 s), and charging still adds its own on top. Infinite Mana, if it
   is on too, simply keeps the bar full. Once a frame per controller (g_mod_frames), however many
   fighters' steps name it. */
enum { REGEN_DELAY = 30, REGEN_SLOTS = 8 };
#define REGEN_RATE 0.5
extern unsigned g_mod_frames;                /* hooks.c: one per frame */
typedef struct { int id; unsigned frame; double last; float wait; } Regen;   /* a controller's regen state */
static Regen regen[REGEN_SLOTS];

static void regen_mana(CInstance *controller) {
    double max = fight_get(controller, &g_VAR_plr_maxenergy), now = fight_get(controller, &g_VAR_plr_energy);
    if (!(max > 0 && max < 1e9) || !(now == now) || now < -1e9) return;
    int id = (int)fight_builtin(controller, &g_VAR_id), pick = 0;
    for (int i = 0; i < REGEN_SLOTS; ++i) {
        if (regen[i].id == id) { pick = i; break; }
        if (g_mod_frames - regen[i].frame > g_mod_frames - regen[pick].frame) pick = i;   /* else the stalest */
    }
    if (regen[pick].id != id) regen[pick] = (Regen){ .id = id, .frame = g_mod_frames - 1, .last = now };
    if (regen[pick].frame == g_mod_frames) return;              /* this frame's share is done */
    regen[pick].frame = g_mod_frames;
    float dt = fight_delta();
    if (now < regen[pick].last - 1e-9) {                        /* just spent: wait a moment */
        regen[pick].last = now; regen[pick].wait = REGEN_DELAY;
        return;
    }
    regen[pick].last = now;
    if (regen[pick].wait > 0) { regen[pick].wait -= dt; return; }
    if (now >= max) return;
    double next = now + REGEN_RATE * dt;
    if (next > max) next = max;
    fight_set(controller, &g_VAR_plr_energy, next);
    regen[pick].last = next;
}

int fight_local_feedback(CInstance *controller) {
    if (!online_mode() && feedback_remaining && feedback_controller == controller)
        return no_knockback ? 1 : -1;
    return 0;
}

/* ---- Instant Powers (Cheats panel; the local player's fighter in a local fight) -------------------
   A stock power is a run of combo steps on the fighter's alarms. The skill button sets combo_next to
   100 (110 for the second power), parent.last_action to 3 and alarm[3]. Alarm_3 sets is_attacking and
   runs step 100 of the fighter's combo script, which usually charges: combo_next 101 (111),
   combo_nextcombo on, alarm[2] = the charge time (Erbito Black Rose: 40 frames). Alarm_2
   (scr_alarm2_combo) runs that next step, which releases the power - its own objects, which fly and
   hit by themselves - then sets combo_next -1 and alarm[2] = the time the fighter holds the throw
   pose (90). When alarm[2] runs out with combo_next -1, scr_alarm2_combo clears is_attacking.
   With the switch on, both waits are cut to one frame: the power comes out the frame after the
   button, and the fighter can move and attack again the frame after that while the power goes on.
   Hitboxes that follow the fighter (o_mask_hit with can_follow) are destroyed by their Step the
   moment is_attacking goes off, so while one is live the throw pose is left alone: a power made of
   them (a rush, a held beam) plays out as made. The Creator's fighters run the same steps. Our own
   fighters (Jeff .. Emerald Bot) have their own moves and ask instant_powers() themselves. */
enum { OBJ_MASK_HIT = 224, LAST_ACTION_SKILL = 3, OBJ_FIRST_MOD_FIGHTER = 685 };

bool instant_powers(CInstance *fighter) {
    if (!fighter || !local_mod_cheat(MOD_CHEAT_INSTANT_POWERS) || !fight_local_active()) return false;
    CInstance *controller = fight_parent(fighter);
    return controller && fight_local_human(controller) && !(fight_get(controller, &g_VAR_is_dead) > 0.5);
}

static double alarm_get(CInstance *s, int index) {
    RValue value = rv_undef();
    Variable_GetBuiltIn_Direct(s, g_VAR_alarm.id, index, &value);
    double number = value_number(&value);
    rv_free(&value);
    return number;
}

static void alarm_set(CInstance *s, int index, double frames) {
    RValue value = rv_real(frames);
    Variable_SetValue_Direct(s, g_VAR_alarm.id, index, &value);
}

/* a live hitbox of this controller's that follows its fighter */
static bool following_hitbox(CInstance *s, CInstance *controller) {
    RValue count = rv_undef(), object = rv_real(OBJ_MASK_HIT);
    F_InstanceNumber(&count, s, s, 1, &object);
    int n = (int)value_number(&count);
    rv_free(&count);
    for (int i = 0; i < n && i < 512; ++i) {
        RValue found = rv_undef(), lookup[] = {object, rv_real(i)};
        F_InstanceFind(&found, s, s, 2, lookup);
        CInstance *hitbox = fight_instance(&found);
        rv_free(&found);
        if (hitbox && fight_instance(var_slot_r(hitbox, g_VAR_obj_parent.id)) == controller &&
            fight_get(hitbox, &g_VAR_can_follow) > 0.5) return true;
    }
    return false;
}

/* after scr_plr_step, for the local player's live fighter, with the switch on */
void instant_powers_step(CInstance *s, CInstance *controller) {
    int object = (int)fight_builtin(s, &g_VAR_object_index);
    if (object >= OBJ_FIRST_MOD_FIGHTER && object <= OBJ_EMERALD_BOT) return;   /* their own moves */
    if (fight_get(controller, &g_VAR_last_action) != LAST_ACTION_SKILL ||
        !(fight_get(controller, &g_VAR_is_attacking) > 0.5) || fight_get(controller, &g_VAR_is_hurt) > 0.5)
        return;
    if (!(alarm_get(s, 2) > 1)) return;
    int next = (int)fight_get(s, &g_VAR_combo_next);
    bool chained = fight_get(s, &g_VAR_combo_nextcombo) > 0.5;
    if (chained ? (next == 101 || next == 111)                       /* the charge */
                : (next == -1 && !following_hitbox(s, controller)))  /* the throw pose, the power out */
        alarm_set(s, 2, 1);
}

RValue *combat_plr_step(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    CInstance *controller = 0;
    bool mana = false;
    if (fight_local_active()) {
        CInstance *parent = fight_parent(s);
        normalize_training_hp(s, parent);
        if (fight_local_human(parent) && !fight_get(parent, &g_VAR_is_dead)) controller = parent;
    }
    if (controller) {
        mana = local_cheat_enabled(CHEAT_INFINITE_MANA);
        if (mana) refill_mana(controller);
        if (feedback_controller == controller && feedback_remaining) --feedback_remaining;
        if (fight_get(controller, &g_VAR_key_defend) && fight_get(controller, &g_VAR_key_down) &&
            fight_get(controller, &g_VAR_keyp_action2)) {
            fight_set_bool(controller, &g_VAR_keyp_action2, false);
            no_knockback = !no_knockback;
            feedback_controller = controller;
            feedback_remaining = 100;
        }
    }
    /* online: the shared Infinite Mana both phones agreed on (online_rules.c) - every fighter, from its tick */
    CInstance *shared = !controller && shared_mana_now() ? fight_parent(s) : 0;
    if (shared) refill_mana(shared);
    RValue *result = stock_plr_step(s, o, ret, count, args);
    if (mana && fight_parent(s) == controller) refill_mana(controller);
    if (shared && fight_parent(s) == shared) refill_mana(shared);
    if (controller && fight_parent(s) == controller && local_mod_cheat(MOD_CHEAT_INSTANT_POWERS))
        instant_powers_step(s, controller);
    if (controller && !mana && fight_parent(s) == controller && local_mod_cheat(MOD_CHEAT_MANA_REGEN))
        regen_mana(controller);
    return result;
}

/* The original collision routine checks position, teams, guard and hit immunity timers. */
static RValue *collision_body(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    if (!s || count < 2 || !args || online_mode()) return stock_collision(s, o, ret, count, args);

    CInstance *fighter = fight_instance(args[1]);
    CInstance *victim = fight_parent(fighter);
    if (fighter) normalize_training_hp(fighter, victim);
    if (!fight_local_human(victim)) return stock_collision(s, o, ret, count, args);

    if (local_cheat_enabled(CHEAT_IMMUNITY)) {
        rv_free(ret);
        *ret = rv_real(0);
        return ret;
    }
    if (!no_knockback) return stock_collision(s, o, ret, count, args);

    int instance_id = (int)fight_builtin(fighter, &g_VAR_id);
    double speed_x = fight_builtin(fighter, &g_VAR_hspeed);
    double speed_y = fight_builtin(fighter, &g_VAR_vspeed);
    RValue *result = stock_collision(s, o, ret, count, args);
    if (YYGML_FindInstance(instance_id) != fighter || fight_parent(fighter) != victim) return result;

    if (fight_builtin(fighter, &g_VAR_hspeed) != speed_x)
        fight_set_builtin(fighter, &g_VAR_hspeed, speed_x);
    if (fight_builtin(fighter, &g_VAR_vspeed) != speed_y)
        fight_set_builtin(fighter, &g_VAR_vspeed, speed_y);
    return result;
}

/* scr_collision_hitmask(hitbox, fighter): every landed hit passes here (impact.c watches for combo finishers) */
RValue *combat_collision(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    bool watch = s && count >= 2 && args && !online_mode();
    if (watch) impact_hit_begin(fight_instance(args[0]), fight_instance(args[1]));
    RValue *result = collision_body(s, o, ret, count, args);
    if (watch) impact_hit_end();
    return result;
}

/* These subtraction sites run after the stock collision checks accept the hit. */
RValue *combat_subtract(RValue *hp, const RValue *damage, const RValue *victim_ref) {
    RValue scaled;
    if (numeric(damage) && rv_num(damage) > 0) {   /* Impossible poo: its CPU hits harder and takes less */
        double k = impossible_damage_scale(fight_instance(victim_ref));
        if (k != 1) {
            double d = rv_num(damage), v = d * k;
            if (d == (double)(long long)d && d < 1e15) {          /* whole damage stays whole */
                v = (double)(long long)(v + 0.5);
                if (v < 1) v = 1;
            }
            scaled = rv_real(v);
            damage = &scaled;
        }
    }
    if (numeric(damage) && rv_num(damage) > 0) blood_hit(victim_ref, rv_num(damage));
    bool protect = false;
    if (numeric(damage) && rv_num(damage) > 0 && local_cheat_enabled(CHEAT_INFINITE_HP)) {
        CInstance *victim = fight_instance(victim_ref);
        protect = fight_local_human(victim);
    }
    if (numeric(damage) && rv_num(damage) > 0) {
        double before = numeric(hp) ? rv_num(hp) : 1;
        impact_hit_landed(fight_instance(victim_ref), rv_num(damage), !protect && before > 0 && before - rv_num(damage) <= 0);
        emerald_hit_landed(impact_current_hitbox(), impact_current_victim(), (float)rv_num(damage));   /* sparks */
    }
    if (protect) return hp;
    return subtract_rvalue(hp, damage);
}

RValue *practice_recover_hp(RValue *hp, int amount, CInstance *controller) {
    if (fight_get(controller, &g_VAR_plr_controller) == 2 && !online_mode()) return hp;
    return stock_add_integer(hp, amount);
}

void fight_melee(CInstance *s, CInstance *o, int sprite, double reach, double y,
                 double damage, bool heavy, int color) {
    RValue v[] = {
        rv_real(sprite), rv_real(659), rv_real(reach), rv_real(y), rv_real(3),
        rv_real(heavy ? 5 : 3), rv_real(heavy ? -4 : -1), rv_real(damage),
        rv_real(6), rv_real(35), rv_bool(heavy), rv_real(heavy ? 23 : 15),
        rv_real(1), rv_real(312), rv_real(color)
    };
    RValue *args[15];
    for (int i = 0; i < 15; ++i) args[i] = &v[i];
    RValue result = rv_undef();
    gml_Script_scr_combo_normal(s, o, &result, 15, args);
    rv_free(&result);
}

#ifndef HOST_TEST
__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global practice_recover_bridge\n"
    "practice_recover_bridge:\n"
    "    ldur x2, [x29, #-0xb0]\n"
    "    b practice_recover_hp\n"
    ".global stock_plr_step\n"
    "stock_plr_step:\n"
    "    str d8, [sp, #-0x70]!\n"
    "    b plr_step_cont\n"
    ".global combat_subtract_bridge\n"
    "combat_subtract_bridge:\n"
    "    add x2, sp, #0x700\n"
    "    b combat_subtract\n"
);
#endif
