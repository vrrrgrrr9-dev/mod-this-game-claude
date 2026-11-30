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
    fight_set_builtin(s, &g_VAR_image_speed, 0.23);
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

    if (!toxic(s) || !fight_local_active()) return;
    CInstance *controller = fight_parent(s);
    if (!controller || fight_get(controller, &g_VAR_is_dead)) return;

    unsigned frame = (unsigned)fight_get(s, &g_VAR_img_index_aura) + 1;
    if (frame >= 96) frame = 0;
    fight_set(s, &g_VAR_img_index_aura, frame);
    if (frame % 24 == 0) poison_pulse(s, controller, 14);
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
    bool has_poison = toxic(s);
    bool bot = emerald_bot(s);
    bool special = move == 100 || move == 110;
    bool heavy = move >= 50 || move == 3;
    double damage = fight_get(controller, &g_VAR_plr_dmg);
    if (!(damage > 0)) damage = fight_get(s, &g_VAR_stats_dmg);
    double height = move == 10 || move == 60 ? -14 : -25;
    fight_set(s, &g_VAR_combo_next, -1);
    fight_set_bool(s, &g_VAR_combo_nextcombo, false);
    fight_set_bool(controller, &g_VAR_is_attacking, true);
    fight_set_builtin(s, &g_VAR_image_speed, special ? 0.23 : 0.32);
    if (bot) {
        bot_attack(s, o, controller, move, damage);
        return;
    }
    if (move == 1 || move == 2 || move == 50) fight_set(s, &g_VAR_combo_next, move + 1);
    double reach = special ? 38 : 26;
    fight_melee(s, o, fighter_sprites(s)[Z_ATTACK], reach, height,
                damage * (special ? 1.8 : (heavy ? 1.27 : 1.0)), heavy,
                has_poison ? 0x65ef47 : 0xcab2a9);
    if (has_poison && special) poison_pulse(s, controller, 24);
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
    fight_set_bool(controller, &g_VAR_is_attacking, false);
    fight_set_bool(controller, &g_VAR_is_airattacking, false);
}

void zombie_draw(CInstance *s, CInstance *o) {
    (void)o;
    CInstance *controller = fight_parent(s);
    if (controller && toxic(s) && !fight_get(controller, &g_VAR_is_dead))
        poison_draw(s, (unsigned)fight_get(s, &g_VAR_img_index_aura), 0.74f);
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
