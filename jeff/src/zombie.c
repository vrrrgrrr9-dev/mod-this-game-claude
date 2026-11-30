/* Zombie fighters and Emerald Bot share the stock fighter controller. */
#include "fight.h"

enum {
    Z_ATTACK, Z_DEAD, Z_FACE, Z_HURT, Z_STAND, Z_WALK, Z_RUN, Z_CROUCH,
    Z_CHARGE, Z_GUARD, Z_JUMP, Z_RAIL, Z_SHOCK, Z_SPRITE_COUNT,
};
static const int zombie_sprites[][Z_SPRITE_COUNT] = {
    {2292, 2293, 2294, 2295, 2296, 2300, 2301, 2297, 2298, 2295, 2297},
    {2302, 2303, 2304, 2305, 2306, 2307, 2307, 2306, 2306, 2305, 2305},
};

static int bot_sprites[Z_SPRITE_COUNT];
static bool bot_loaded;

static int load_bot_sprite(CInstance *s, const char *file, int frames, int x, int y, int fallback) {
    RValue args[] = {rv_undef(), rv_real(frames), rv_bool(false), rv_bool(false), rv_real(x), rv_real(y)};
    YYCreateString(&args[0], file);
    RValue result = rv_undef();
    F_SpriteAdd(&result, s, s, 6, args);
    int kind = result.kind & KIND_MASK;
    int index = kind == VALUE_REF ? result.v32 :
                (kind == VALUE_REAL || kind == VALUE_INT32 || kind == VALUE_INT64 ? (int)rv_num(&result) : -1);
    rv_free(&result);
    rv_free(&args[0]);
    return index >= 0 ? index : fallback;
}

int emerald_bot_face(CInstance *s) {
    if (!bot_loaded) {
        bot_loaded = true;
        bot_sprites[Z_ATTACK] = load_bot_sprite(s, "emerald_bot_strike.png", 6, 48, 74, 2292);
        bot_sprites[Z_HURT] = load_bot_sprite(s, "emerald_bot_hurt.png", 2, 48, 74, 2295);
        bot_sprites[Z_DEAD] = bot_sprites[Z_HURT];
        bot_sprites[Z_STAND] = load_bot_sprite(s, "emerald_bot_idle.png", 4, 48, 74, 2296);
        bot_sprites[Z_WALK] = load_bot_sprite(s, "emerald_bot_walk.png", 6, 48, 74, 2300);
        bot_sprites[Z_RUN] = bot_sprites[Z_WALK];
        bot_sprites[Z_CROUCH] = load_bot_sprite(s, "emerald_bot_crouch.png", 2, 48, 74, bot_sprites[Z_STAND]);
        bot_sprites[Z_CHARGE] = load_bot_sprite(s, "emerald_bot_charge.png", 4, 48, 74, bot_sprites[Z_STAND]);
        bot_sprites[Z_GUARD] = load_bot_sprite(s, "emerald_bot_guard.png", 2, 48, 74, bot_sprites[Z_HURT]);
        bot_sprites[Z_JUMP] = load_bot_sprite(s, "emerald_bot_jump.png", 3, 48, 74, bot_sprites[Z_WALK]);
        bot_sprites[Z_RAIL] = load_bot_sprite(s, "emerald_bot_rail.png", 8, 48, 74, bot_sprites[Z_ATTACK]);
        bot_sprites[Z_SHOCK] = load_bot_sprite(s, "emerald_bot_shock.png", 8, 48, 74, bot_sprites[Z_ATTACK]);
        bot_sprites[Z_FACE] = load_bot_sprite(s, "emerald_bot_face.png", 1, 0, 0, 2294);
        RValue ret = rv_undef();
        RValue args[] = {rv_real(OBJ_EMERALD_BOT), rv_real(bot_sprites[Z_STAND])};
        F_ObjectSetSprite(&ret, s, s, 2, args);
        rv_free(&ret);
    }
    return bot_sprites[Z_FACE];
}

static bool emerald_bot(CInstance *s) {
    return fight_builtin(s, &g_VAR_object_index) == OBJ_EMERALD_BOT;
}

static bool toxic(CInstance *s) {
    return fight_builtin(s, &g_VAR_object_index) == OBJ_TOXIC_ZOMBIE;
}

static const int *fighter_sprites(CInstance *s) {
    if (!emerald_bot(s)) return zombie_sprites[toxic(s)];
    emerald_bot_face(s);
    return bot_sprites;
}

static void set_alarm(CInstance *s, int alarm, double frame) {
    RValue value = rv_real(frame);
    Variable_SetValue_Direct(s, g_VAR_alarm.id, alarm, &value);
}

/* ------------------------------------------------------------------------------------------
 * The enemy zombies' own attack (o_mob_zombie / o_mob_ztoxic Step_0), for the playable ones.
 *
 * The enemies have one attack: the strike animation (s_zombie_atk / s_zombietoxic_atk, 5 frames
 * at 10 fps played at image_speed 1, so 24 steps) with the bite on frame 2 (step 12): a small
 * step forward (hspeed 2 x facing) and an o_mask_hit (s_mask_hit_16) 21 px ahead and 21 px up
 * that follows the zombie for 5 steps, knocks down, launches (vforce -4) and pushes 8 px/step,
 * for the zombie's damage. The toxic zombie keeps green dust around itself (an o_ef_particle
 * one step in three) and every 15 steps lets off a wide poison hit (s_mask_hit_32 at x3) for a
 * sixth of its damage with 3 steps of stun. Both groan now and then (sn_zomb_1..6) and snarl as
 * they strike (sn_zomb_atk1..3). The skills are the same bite, harder: a lunging bite, and a
 * savage bite (the toxic zombie's lets the whole cloud off at once).
 * ------------------------------------------------------------------------------------------ */
enum {
    OBJ_MASK_HIT = 224, OBJ_EF_PARTICLE = 163,
    SPR_MASK_HIT_16 = 656, SPR_MASK_HIT_32 = 659, SPR_EF_WHITE_DUST = 483,
    SND_ZOMB_GROAN = 474, SND_ZOMB_ATK = 480,
    BITE_STEPS = 24, TOXIC_EVERY = 15, TOXIC_GREEN = 65280,
};
#define BITE_FRAME 2.0

static unsigned g_zrng = 0x2545f491u;
static unsigned zrand(unsigned n) {
    g_zrng ^= g_zrng << 13; g_zrng ^= g_zrng >> 17; g_zrng ^= g_zrng << 5;
    return n ? g_zrng % n : 0;
}
static double zrange(double a, double b) { return a + (b - a) * (double)zrand(10001) / 10000.0; }

static double zombie_damage(CInstance *s, CInstance *controller) {
    double damage = fight_get(controller, &g_VAR_plr_dmg);
    return damage > 0 && damage < 1e9 ? damage : fight_get(s, &g_VAR_stats_dmg);
}

/* an o_mask_hit owned by this fighter's controller, as the enemy zombies make them */
static CInstance *zombie_mask_hit(CInstance *s, double x, double y, int mask) {
    RValue id = rv_undef();
    RValue a[4] = { rv_real(x), rv_real(y), rv_real(fight_builtin(s, &g_VAR_depth) - 1), rv_real(OBJ_MASK_HIT) };
    F_InstanceCreateDepth(&id, s, s, 4, a);
    CInstance *hit = fight_instance(&id);
    if (hit) {
        fight_set_builtin(hit, &g_VAR_sprite_index, mask);
        const RValue *parent = var_slot_r(s, g_VAR_parent.id);
        if (parent) {
            RValue owner = *parent;                       /* an instance reference: no refcount */
            YYGML_Variable_SetValue(&id, g_VAR_obj_parent.id, ARRAY_INDEX_NONE, &owner);
        }
    }
    rv_free(&id);
    return hit;
}

static void zombie_voice(CInstance *s, int first, int count) {
    RValue r = rv_undef();
    RValue a[3] = { rv_real(first + (int)zrand(count)), rv_real(10), rv_real(0) };
    F_AudioPlaySound(&r, s, s, 3, a);
    rv_free(&r);
    fight_set(s, &g_VAR_audio_voice_cd, 150);
}

/* the toxic zombie's green dust (o_ef_particle, s_ef_white_dust tinted green) */
static void toxic_dust(CInstance *s, double spread, int count) {
    double x = fight_builtin(s, &g_VAR_x), y = fight_builtin(s, &g_VAR_y), depth = fight_builtin(s, &g_VAR_depth);
    for (int i = 0; i < count; ++i) {
        RValue id = rv_undef();
        RValue a[4] = { rv_real(x + zrange(-spread, spread)), rv_real(y + zrange(-30, -6)),
                        rv_real(depth + (zrand(5) == 4 ? 1 : -1)), rv_real(OBJ_EF_PARTICLE) };
        F_InstanceCreateDepth(&id, s, s, 4, a);
        CInstance *p = fight_instance(&id);
        rv_free(&id);
        if (!p) continue;
        fight_set_builtin(p, &g_VAR_sprite_index, SPR_EF_WHITE_DUST);
        fight_set_builtin(p, &g_VAR_image_alpha, 0.1);
        fight_set_builtin(p, &g_VAR_image_speed, 0);
        fight_set_builtin(p, &g_VAR_image_index, zrand(6));
        fight_set_builtin(p, &g_VAR_image_xscale, zrange(1, 1.2));
        fight_set_builtin(p, &g_VAR_image_yscale, zrange(1, 1.2));
        fight_set_bool(p, &g_VAR_blend, zrand(2) == 0);
        fight_set(p, &g_VAR_col, TOXIC_GREEN);
        fight_set(p, &g_VAR_appear, 0.2);
        fight_set(p, &g_VAR_dissapear, 0.05);
    }
}

/* the poison hit: wide, weak, a short stun; it does not follow (it lands where the zombie stood) */
static void toxic_hit(CInstance *s, double damage, double width, double stun) {
    CInstance *hit = zombie_mask_hit(s, fight_builtin(s, &g_VAR_x), fight_builtin(s, &g_VAR_y) - 21, SPR_MASK_HIT_32);
    if (!hit) return;
    fight_set(hit, &g_VAR_stats_dmg, damage);
    fight_set(hit, &g_VAR_can_follow, 0);
    fight_set_builtin(hit, &g_VAR_image_xscale, width);
    fight_set(hit, &g_VAR_stuntime, stun);
    fight_set(hit, &g_VAR_stats_duration, 2);
    fight_set(hit, &g_VAR_hit_snd, 1);
    fight_set(hit, &g_VAR_hit_snd_miss, 0);
}

typedef struct { double mul, push, xx, yy, hforce, vforce, dur; } Bite;
static Bite zombie_bite(int move) {
    Bite b = { 1.0, 2, 21, -21, 8, -4, 5 };                /* the enemy zombie's bite, as it is */
    if (move == 10 || move == 60) b.yy = -13;              /* crouching: the bite comes in low */
    else if (move == 100) { b.mul = 1.8; b.push = 6; b.xx = 25; b.hforce = 10; b.vforce = -5; b.dur = 6; }
    else if (move == 110) { b.mul = 2.2; b.push = 3; b.hforce = 9; b.vforce = -6; b.dur = 6; }
    return b;
}

/* alarm[3] (and chained attacks): the strike starts; the bite lands on frame 2 (bite_step) */
static void bite_start(CInstance *s, CInstance *controller, int move) {
    fight_set_builtin(s, &g_VAR_sprite_index, fighter_sprites(s)[Z_ATTACK]);
    fight_set_builtin(s, &g_VAR_image_index, 0);
    fight_set_builtin(s, &g_VAR_image_speed, 1);
    if (!fight_get(controller, &g_VAR_is_onair)) fight_set_builtin(s, &g_VAR_hspeed, 0);
    fight_set(s, &g_VAR_atk, move);
    fight_set(s, &g_VAR_atk_hit, 1);
    set_alarm(s, 2, BITE_STEPS);                           /* the strike's last frame: the attack ends */
    if (zrand(2) == 0 && fight_get(s, &g_VAR_audio_voice_cd) < 120) zombie_voice(s, SND_ZOMB_ATK, 3);
}

static void bite_step(CInstance *s, CInstance *controller) {
    if (!(fight_get(s, &g_VAR_atk_hit) > 0)) return;
    if (!fight_get(controller, &g_VAR_is_attacking) || fight_get(controller, &g_VAR_is_hurt) ||
        (int)fight_builtin(s, &g_VAR_sprite_index) != fighter_sprites(s)[Z_ATTACK]) {
        fight_set(s, &g_VAR_atk_hit, 0);                   /* interrupted before the bite */
        return;
    }
    if (fight_builtin(s, &g_VAR_image_index) < BITE_FRAME - 0.001) return;
    fight_set(s, &g_VAR_atk_hit, 0);
    int move = (int)fight_get(s, &g_VAR_atk);
    Bite b = zombie_bite(move);
    double face = fight_builtin(s, &g_VAR_image_xscale) < 0 ? -1 : 1;
    double damage = zombie_damage(s, controller);
    if (!fight_get(controller, &g_VAR_is_onair)) fight_set_builtin(s, &g_VAR_hspeed, face * b.push);
    CInstance *hit = zombie_mask_hit(s, fight_builtin(s, &g_VAR_x) + face * b.xx,
                                     fight_builtin(s, &g_VAR_y) + b.yy, SPR_MASK_HIT_16);
    if (hit) {
        fight_set(hit, &g_VAR_stats_dmg, damage * b.mul);
        fight_set(hit, &g_VAR_can_follow, 1);
        fight_set(hit, &g_VAR_xx, face * b.xx);
        fight_set(hit, &g_VAR_yy, b.yy);
        fight_set(hit, &g_VAR_stats_duration, b.dur);
        fight_set(hit, &g_VAR_can_knock, 1);
        fight_set(hit, &g_VAR_vforce, b.vforce);
        fight_set(hit, &g_VAR_hforce, face * b.hforce);
        fight_set(hit, &g_VAR_hit_snd, 1);
    }
    if (move == 110 && toxic(s)) {                         /* the whole cloud at once */
        toxic_hit(s, damage * 0.9, 4.5, 24);
        toxic_dust(s, 54, 14);
        fight_set(s, &g_VAR_cd_toxic_dmg, TOXIC_EVERY);
    }
}

/* the toxic zombie's cloud, every step while it is standing (o_mob_ztoxic Step_0) */
static void toxic_step(CInstance *s, CInstance *controller) {
    if (zrand(3) == 0) toxic_dust(s, 36, 1);
    double cd = fight_get(s, &g_VAR_cd_toxic_dmg) - 1;
    if (!(cd > 0)) {
        cd = TOXIC_EVERY;
        toxic_hit(s, zombie_damage(s, controller) / 6, 3, 3);
    }
    fight_set(s, &g_VAR_cd_toxic_dmg, cd);
}

static void groan_step(CInstance *s) {
    double cd = fight_get(s, &g_VAR_audio_voice_cd);
    if (cd > 0) fight_set(s, &g_VAR_audio_voice_cd, cd - 1);
    else if (zrand(300) == 0) zombie_voice(s, SND_ZOMB_GROAN, 6);
}

void zombie_create(CInstance *s, CInstance *o) {
    gml_Object_o_parent_character_Create_0(s, o);
    bool has_poison = toxic(s);
    bool bot = emerald_bot(s);
    const int *spr = fighter_sprites(s);
    RValue *name = var_slot_w(s, g_VAR_char_name.id);
    rv_free(name);
    YYCreateString(name, bot ? "Emerald Bot" : (has_poison ? "Toxic Zombie" : "Zombie"));

    fight_set(s, &g_VAR_parent, 0);
    fight_set(s, &g_VAR_combo_next, -1);
    fight_set_bool(s, &g_VAR_combo_nextcombo, false);
    fight_set_bool(s, &g_VAR_local_runleft, false);
    fight_set_bool(s, &g_VAR_has_voice, false);
    fight_set_bool(s, &g_VAR_is_speaking, false);
    fight_set(s, &g_VAR_current_voice_audio, -1);
    fight_set(s, &g_VAR_img_voice, 0);
    fight_set(s, &g_VAR_stats_hp, bot ? 3200 : (has_poison ? 1850 : 2100));
    fight_set(s, &g_VAR_stats_dmg, bot ? 68 : (has_poison ? 38 : 43));
    fight_set(s, &g_VAR_stats_walkspd, bot ? 4.0 : (has_poison ? 2.45 : 2.85));
    fight_set(s, &g_VAR_stats_runspd, bot ? 8.1 : 5.6);
    fight_set(s, &g_VAR_stats_airdashspd, bot ? 10.5 : 6.5);
    fight_set(s, &g_VAR_stats_jumpforce, bot ? -8.2 : -6.1);
    fight_set(s, &g_VAR_snd_jump, 190);
    fight_set(s, &g_VAR_snd_transform, 190);
    fight_set(s, &g_VAR_hp_draw_y, 58);
    fight_set(s, &g_VAR_hp_width, 40);
    fight_set(s, &g_VAR_hp_height, 5);
    fight_set(s, &g_VAR_energy_skill1_cost, bot ? 30 : 26);
    fight_set(s, &g_VAR_energy_skill2_cost, bot ? 48 : 38);

    fight_set(s, &g_VAR_spr_stand, spr[Z_STAND]);
    fight_set(s, &g_VAR_spr_crouch, spr[Z_CROUCH]);
    fight_set(s, &g_VAR_spr_charge, spr[Z_CHARGE]);
    fight_set(s, &g_VAR_spr_walk, spr[Z_WALK]);
    fight_set(s, &g_VAR_spr_run, spr[Z_RUN]);
    fight_set(s, &g_VAR_spr_jump, spr[Z_JUMP]);
    fight_set(s, &g_VAR_spr_fall, spr[Z_JUMP]);
    fight_set(s, &g_VAR_spr_defend, spr[Z_GUARD]);
    fight_set(s, &g_VAR_spr_hurt, spr[Z_HURT]);
    fight_set(s, &g_VAR_spr_hurtup, spr[Z_HURT]);
    fight_set(s, &g_VAR_spr_hurtdown, spr[Z_HURT]);
    fight_set(s, &g_VAR_spr_fallen, spr[Z_DEAD]);
    fight_set(s, &g_VAR_spr_transform, -1);
    fight_set(s, &g_VAR_spr_face, spr[Z_FACE]);
    fight_set(s, &g_VAR_spr_mask_stand, 1684);
    fight_set(s, &g_VAR_spr_mask_crouch, 1682);
    fight_set(s, &g_VAR_img_index_aura, 0);
    fight_set(s, &g_VAR_imgindex_aura, 0);
    fight_set(s, &g_VAR_ef_img_aura, 2);
    fight_set_builtin(s, &g_VAR_sprite_index, spr[Z_STAND]);
    fight_set_builtin(s, &g_VAR_mask_index, 1684);
    /* The zombie sprites are timed in frames per second (8-15 fps), like the enemy zombies that
     * play them at image_speed 1; the stock fighters' 0.23 is for per-step sprites and left the
     * zombies at a quarter speed (the strike ended before its bite frame was ever shown). */
    fight_set_builtin(s, &g_VAR_image_speed, bot ? 0.23 : 1.0);
    fight_set(s, &g_VAR_atk, 0);
    fight_set(s, &g_VAR_atk_hit, 0);
    fight_set(s, &g_VAR_cd_toxic_dmg, TOXIC_EVERY);
    fight_set(s, &g_VAR_audio_voice_cd, 60 + zrand(120));
    set_alarm(s, 0, 1);
}

void zombie_face(CInstance *s, CInstance *o) {
    (void)o;
    CInstance *controller = fight_parent(s);
    if (controller) fight_set(controller, &g_VAR_spr_face, fighter_sprites(s)[Z_FACE]);
}

void zombie_step(CInstance *s, CInstance *o) {
    /* Let the stock fighter step handle readiness and input for every variant. */
    RValue ret = rv_undef();
    gml_Script_scr_plr_step(s, o, &ret, 0, 0);
    rv_free(&ret);

    if (emerald_bot(s) || !fight_local_active()) return;
    CInstance *controller = fight_parent(s);
    if (!controller || fight_get(controller, &g_VAR_is_dead) || !(fight_get(controller, &g_VAR_plr_hp) > 0)) {
        fight_set(s, &g_VAR_atk_hit, 0);
        return;
    }
    bite_step(s, controller);
    if (toxic(s)) toxic_step(s, controller);
    groan_step(s);
}

static void bot_attack(CInstance *s, CInstance *o, CInstance *controller, int move, double damage) {
    const int *spr = fighter_sprites(s);
    if (move == 100) {
        fight_set_builtin(s, &g_VAR_image_speed, 0.34);
        fight_melee(s, o, spr[Z_RAIL], 66, -25, damage * 2.8, true, 0xb5ff6e);
        return;
    }
    if (move == 110) {
        fight_set_builtin(s, &g_VAR_image_speed, 0.29);
        fight_melee(s, o, spr[Z_SHOCK], 31, -22, damage * 3.4, true, 0x79ffc1);
        return;
    }
    bool heavy = move == 4 || move >= 52;
    if ((move >= 1 && move < 4) || move == 50 || move == 51)
        fight_set(s, &g_VAR_combo_next, move + 1);
    if (heavy && !fight_get(controller, &g_VAR_is_onair)) {
        double direction = fight_builtin(s, &g_VAR_image_xscale) < 0 ? -1 : 1;
        fight_set_builtin(s, &g_VAR_hspeed, 4.5 * direction);
    }
    fight_melee(s, o, spr[Z_ATTACK], heavy ? 39 : 27, move == 10 ? -16 : -24,
                damage * (heavy ? 1.75 : 1.05), heavy, 0x79ffc1);
}

static void zombie_combo(CInstance *s, CInstance *o, int move) {
    CInstance *controller = fight_parent(s);
    if (!controller || online_mode() || fight_get(controller, &g_VAR_is_dead)) return;
    fight_set(s, &g_VAR_combo_next, -1);
    fight_set_bool(s, &g_VAR_combo_nextcombo, false);
    fight_set_bool(controller, &g_VAR_is_attacking, true);
    if (!emerald_bot(s)) {
        bite_start(s, controller, move);
        return;
    }
    bool special = move == 100 || move == 110;
    double damage = fight_get(controller, &g_VAR_plr_dmg);
    if (!(damage > 0)) damage = fight_get(s, &g_VAR_stats_dmg);
    fight_set_builtin(s, &g_VAR_image_speed, special ? 0.23 : 0.32);
    bot_attack(s, o, controller, move, damage);
}

void zombie_attack(CInstance *s, CInstance *o) {
    int move = (int)fight_get(s, &g_VAR_combo_next);
    if (move > 0) zombie_combo(s, o, move);
}

void zombie_finish_attack(CInstance *s, CInstance *o) {
    CInstance *controller = fight_parent(s);
    if (!controller) return;
    int next = (int)fight_get(s, &g_VAR_combo_next);
    if (next > 0 && fight_get(s, &g_VAR_combo_nextcombo) && !fight_get(controller, &g_VAR_is_hurt)) {
        zombie_combo(s, o, next);
        return;
    }
    fight_set(s, &g_VAR_combo_next, -1);
    fight_set_bool(s, &g_VAR_combo_nextcombo, false);
    fight_set(s, &g_VAR_atk_hit, 0);
    fight_set_bool(controller, &g_VAR_is_attacking, false);
    fight_set_bool(controller, &g_VAR_is_airattacking, false);
}

void zombie_draw(CInstance *s, CInstance *o) {
    (void)o;
    CInstance *controller = fight_parent(s);
    if (controller && emerald_bot(s) && !fight_get(controller, &g_VAR_is_dead)) {
        float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
        bool attack = fight_get(controller, &g_VAR_is_attacking) > 0.5;
        YYGML_draw_sprite_ext(s, 301, 0, x, y - 20, attack ? 2.8f : 1.8f, 1.35f,
                              0, 0x74ff74, attack ? 0.45f : 0.28f);
    }
    YYGML_draw_self(s);
    int kb = fight_local_feedback(controller);
    if (kb) fight_draw_notice(s, kb > 0 ? "Knockback OFF" : "Knockback ON", 0xffffff);
}
