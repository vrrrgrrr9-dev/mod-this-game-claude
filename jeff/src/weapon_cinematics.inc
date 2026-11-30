/* A close-up using the equipped weapon, followed by an in-world impact. */
enum { WC_BLADE, WC_TWIN, WC_HEAVY, WC_CHAIN, WC_PROJECTILE, WC_MAGIC, WC_SHIELD, WC_LANCE };
enum { WC_SPRITE = 1342, WC_SWING = 38, WC_IMPACT = 52, WC_END = 78 };

typedef struct {
    unsigned char family;
    unsigned color;
    float horizontal, vertical, damage, reach;
} WeaponMove;

static const WeaponMove weapon_moves[] = {
    { WC_BLADE,      0xfcbd6c,  9, -6, 5.6f, 165 },
    { WC_TWIN,       0xff83ec,  6, -4, 3.2f, 140 },
    { WC_HEAVY,      0x49b5ff,  6, -9, 7.2f, 135 },
    { WC_CHAIN,      0xec6eca,  3, -2, 4.8f, 218 },
    { WC_PROJECTILE, 0x70eaff, 11, -3, 5.2f, 560 },
    { WC_MAGIC,      0xe689a2,  5, -8, 6.5f, 330 },
    { WC_SHIELD,     0x90ff86, 12, -4, 5.8f, 158 },
    { WC_LANCE,      0x89fcce, 13, -5, 6.0f, 213 },
};

static const char weapon_move_names[][20] = {
    "Horizon Cleave", "Crosscut Rush", "Faultline Smash", "Spiral Snare",
    "Piercing Volley", "Arcane Descent", "Bulwark Breaker", "Comet Thrust",
};

static const unsigned char weapon_family[65] = {
    [1] = WC_LANCE, [2] = WC_LANCE, [3] = WC_SHIELD, [4] = WC_TWIN, [6] = WC_TWIN,
    [7] = WC_LANCE, [8] = WC_LANCE, [9] = WC_TWIN, [10] = WC_SHIELD, [11] = WC_HEAVY,
    [12] = WC_HEAVY, [13] = WC_TWIN, [15] = WC_TWIN, [16] = WC_TWIN, [17] = WC_TWIN,
    [18] = WC_PROJECTILE, [19] = WC_TWIN, [20] = WC_HEAVY, [21] = WC_PROJECTILE,
    [22] = WC_TWIN, [23] = WC_PROJECTILE, [24] = WC_PROJECTILE, [25] = WC_MAGIC,
    [26] = WC_MAGIC, [27] = WC_TWIN, [29] = WC_CHAIN, [30] = WC_HEAVY, [32] = WC_HEAVY,
    [34] = WC_PROJECTILE, [37] = WC_CHAIN, [38] = WC_CHAIN, [39] = WC_PROJECTILE,
    [41] = WC_SHIELD, [42] = WC_HEAVY, [43] = WC_MAGIC, [44] = WC_HEAVY, [45] = WC_PROJECTILE,
    [47] = WC_TWIN, [49] = WC_LANCE, [50] = WC_LANCE, [51] = WC_MAGIC, [52] = WC_HEAVY,
    [53] = WC_TWIN, [54] = WC_PROJECTILE, [55] = WC_HEAVY, [56] = WC_CHAIN, [57] = WC_CHAIN,
    [58] = WC_LANCE, [60] = WC_HEAVY, [61] = WC_MAGIC, [63] = WC_TWIN, [64] = WC_MAGIC,
};

static struct {
    CInstance *user, *controller;
    int weapon, target, time;
    bool was_attacking, could_be_hurt;
    double depth, image_speed;
    float facing, x, y;
} weapon_cut;

static void weapon_cut_release(CInstance *s) {
    if (fight_parent(s) == weapon_cut.controller) {
        pset_b(s, &g_VAR_is_attacking, weapon_cut.was_attacking);
        pset_b(s, &g_VAR_can_gethurt, weapon_cut.could_be_hurt);
    }
    weapon_cut.user = 0;
}

static void weapon_cut_end(CInstance *s) {
    bset(s, &g_VAR_depth, weapon_cut.depth);
    bset(s, &g_VAR_image_speed, weapon_cut.image_speed);
    weapon_cut_release(s);
}

static bool weapon_cut_start(CInstance *s, bool arrow_busy) {
    if (arrow_busy || weapon_cut.user || !fight_local_active()) return false;
    CInstance *controller = fight_parent(s);
    if (!controller || !fight_local_human(controller) || !special_pressed(s) ||
        pget(s, &g_VAR_is_attacking) > 0.5 || pget(s, &g_VAR_is_transforming) > 0.5) return false;
    double id = sget(s, &g_VAR_img_wp);
    if (!(id >= 1 && id <= 64) || id == CUST_BOW) return false;
    int weapon = (int)id;
    const WeaponMove *move = &weapon_moves[weapon_family[weapon]];
    double energy = pget(s, &g_VAR_plr_energy);
    double max = pget(s, &g_VAR_plr_maxenergy);
    if (!(max > 0 && energy >= max)) return false;
    int target = -1;
    CInstance *enemy = nearest_enemy(s, &target, move->reach, 110);
    if (!enemy) return false;

    grey_load_assets(s);
    weapon_cut.user = s;
    weapon_cut.controller = controller;
    weapon_cut.weapon = weapon;
    weapon_cut.target = target;
    weapon_cut.time = 0;
    weapon_cut.x = sx_(enemy);
    weapon_cut.y = sy_(enemy) - 28;
    weapon_cut.facing = weapon_cut.x >= sx_(s) ? 1 : -1;
    weapon_cut.depth = sget(s, &g_VAR_depth);
    weapon_cut.image_speed = sget(s, &g_VAR_image_speed);
    weapon_cut.was_attacking = pget(s, &g_VAR_is_attacking) > 0.5;
    weapon_cut.could_be_hurt = pget(s, &g_VAR_can_gethurt) > 0.5;
    pset(s, &g_VAR_plr_energy, energy - max);
    pset_b(s, &g_VAR_keyp_special, false);
    pset_b(s, &g_VAR_is_attacking, true);
    pset_b(s, &g_VAR_can_gethurt, false);
    bset(s, &g_VAR_image_xscale, weapon_cut.facing);
    bset(s, &g_VAR_image_speed, 0);
    bset(s, &g_VAR_depth, -15000);
    bset(s, &g_VAR_hspeed, 0);
    bset(s, &g_VAR_vspeed, 0);
    play(s, SND_SUSPENSE, 1);
    return true;
}

static bool weapon_cut_step(CInstance *s) {
    const WeaponMove *move = &weapon_moves[weapon_family[weapon_cut.weapon]];
    if (!fight_local_active() || fight_parent(s) != weapon_cut.controller ||
        pget(s, &g_VAR_is_dead) > 0.5 || pget(s, &g_VAR_is_hurt) > 0.5 ||
        sget(s, &g_VAR_img_wp) != weapon_cut.weapon || ++weapon_cut.time >= WC_END) {
        weapon_cut_end(s);
        return false;
    }
    bset(s, &g_VAR_hspeed, 0);
    bset(s, &g_VAR_vspeed, 0);
    if (weapon_cut.time == WC_SWING) play(s, SND_WOOSH3, 0.9);
    bool second = move->family == WC_TWIN || move->family == WC_PROJECTILE;
    if (weapon_cut.time != WC_IMPACT && !(second && weapon_cut.time == WC_IMPACT + 9)) return true;

    CInstance *enemy = YYGML_FindInstance(weapon_cut.target);
    CInstance *controller = enemy ? fight_parent(enemy) : 0;
    float dx = enemy ? sx_(enemy) - sx_(s) : 0;
    float dy = enemy ? sy_(enemy) - sy_(s) : 0;
    if (!controller || fight_get(controller, &g_VAR_is_dead) ||
        fight_get(controller, &g_VAR_plr_team) == pget(s, &g_VAR_plr_team) ||
        fabsf_(dx) > move->reach + 25 || fabsf_(dy) > 140) return true;

    weapon_cut.x = sx_(enemy);
    weapon_cut.y = sy_(enemy) - 28;
    bool knock = !second || weapon_cut.time > WC_IMPACT;
    float damage = move->damage * (move->family == WC_PROJECTILE && second ? 0.58f : 1);
    Hit hit = { my_dmg(s) * damage, weapon_cut.facing * move->horizontal, move->vertical,
                14, 5, 1.45, 1.35, SPR_MASK64, 1, knock, 1, 0, SPR_HIT_3, (int)move->color, 2 };
    spawn_hit(s, weapon_cut.x, weapon_cut.y, &hit);
    camera_shake(move->family == WC_HEAVY ? 3 : 2);
    play(s, move->family == WC_MAGIC ? SND_MAGIC3 : SND_STRONG2, 0.9);
    return true;
}

static void weapon_cut_world(CInstance *s) {
    int t = weapon_cut.time;
    const WeaponMove *move = &weapon_moves[weapon_family[weapon_cut.weapon]];
    if (t < WC_IMPACT) {
        float scale = 0.6f + t * 0.013f;
        spr(s, GR_GLOW, 0, sx_(s) + weapon_cut.facing * 17, sy_(s) - 28,
            scale, scale, 0, move->color, 0.65f);
        return;
    }
    float fade = 1 - lin01(t, WC_IMPACT, WC_END);
    float size = 0.7f + (t - WC_IMPACT) * 0.064f;
    spr(s, GR_RING, (t - WC_IMPACT) / 3 % 4, weapon_cut.x, weapon_cut.y + 18,
        size * 1.9f, size * 0.72f, 0, move->color, fade);
    if (move->family == WC_MAGIC || move->family == WC_LANCE || move->family == WC_PROJECTILE) {
        glow_streak(s, sx_(s) + 10 * weapon_cut.facing, sy_(s) - 28,
                    weapon_cut.x, weapon_cut.y, 22 * fade, move->color, fade * 0.9f);
    }
    spr(s, GR_STAR, (t - WC_IMPACT) / 3 % 4, weapon_cut.x, weapon_cut.y,
        size * fade, size * fade, t * 3, C_WHITE, fade);
}

static void weapon_cut_gui(CInstance *s) {
    int t = weapon_cut.time;
    if (t >= WC_IMPACT + 4) return;
    float w = (float)legacy0(s, &g_FUNC_display_get_gui_width);
    float h = (float)legacy0(s, &g_FUNC_display_get_gui_height);
    if (!(w >= 16 && h >= 16 && w <= 20000 && h <= 20000)) return;
    const WeaponMove *move = &weapon_moves[weapon_family[weapon_cut.weapon]];
    unsigned family = move->family;
    float u = lin01(t, 0, WC_IMPACT);
    float slash = ease(2, lin01(t, WC_SWING, WC_IMPACT));
    float alpha = lin01(t, 0, 10) * (1 - lin01(t, WC_IMPACT - 3, WC_IMPACT + 4));
    float dir = weapon_cut.facing;
    float focal = w * (0.50f - dir * 0.12f);
    float k = (h / 74) * (0.84f + 0.22f * u);
    float x = focal + dir * w * 0.14f * slash;
    float floor_y = h * 0.93f;
    g_blend_cur = -1;
    rect(0, 0, w, h, RGB(13, 17, 33), alpha * 0.96f);
    spr(s, GR_GLOW, 0, focal, h * 0.56f, h / 19, h / 26, 0, move->color, alpha * 0.40f);
    for (unsigned i = 0; i < 10; ++i) {
        float y = h * (0.18f + i * 0.066f);
        float slide = (float)((t * 11 + i * 213) % 502) / 502;
        float start = w * slide, travel = w * (0.08f + slash * 0.6f);
        glow_streak(s, start, y, start - dir * travel, y + h * 0.02f,
                    h * 0.007f, move->color, alpha * (0.18f + 0.34f * slash));
    }
    cust_draw_big(s, x, floor_y, k, dir, 0);
    float angle = -30 * dir;
    if (family == WC_BLADE || family == WC_TWIN) angle = dir * (105 - 190 * slash);
    if (family == WC_HEAVY) angle = dir * (135 - 185 * slash);
    if (family == WC_CHAIN) angle = dir * (24 + t * 12);
    float wx = x + dir * 12 * k, wy = floor_y - 30 * k;
    if (family == WC_HEAVY) wy -= 15 * k * (1 - slash);
    if (family == WC_SHIELD) wx += dir * (9 + 16 * slash) * k;
    if (family == WC_MAGIC) wy -= 9 * k * sinf_(u * 3.14159f);
    YYGML_draw_sprite_ext(s, WC_SPRITE, weapon_cut.weapon, wx, wy + 31 * k,
                         dir * k, k, angle, C_WHITE, alpha);
    if (family == WC_MAGIC || family == WC_CHAIN) {
        for (int i = 0; i < 5; ++i) {
            float a = t * 0.12f + i * 1.2566f;
            float radius = k * (16 + 32 * (1 - u));
            spr(s, GR_STAR, 0, wx + cosf_(a) * radius, wy + sinf_(a) * radius,
                k * 0.16f, k * 0.16f, t * 4, move->color, alpha);
        }
    }
    if (slash > 0) {
        float end_x = wx + dir * w * slash * (family == WC_PROJECTILE ? 0.67f : 0.32f);
        float end_y = wy;
        if (family == WC_HEAVY) end_y = wy + h * slash * 0.28f;
        if (family == WC_BLADE) end_y = wy - h * slash * 0.27f;
        float width = h * (family == WC_HEAVY ? 0.19f : 0.11f);
        glow_streak(s, wx - 8 * k * dir, wy, end_x, end_y, width, move->color, alpha);
        glow_streak(s, wx, wy, end_x, end_y, width * 0.24f, C_WHITE, alpha * 0.9f);
        if (family == WC_TWIN) glow_streak(s, wx, wy - h * 0.10f, end_x, wy + h * 0.18f,
                                          width * 0.63f, move->color, alpha);
    }
    rect(0, 0, w, h * 0.12f * alpha, 0, alpha);
    rect(0, h * (1 - 0.12f * alpha), w, h, 0, alpha);
    YYGML_draw_text_color(w * 0.055f, h * 0.15f, weapon_move_names[family],
                         C_WHITE, C_WHITE, (int)move->color, (int)move->color, alpha);
    YYGML_draw_set_colour(C_WHITE);
    YYGML_draw_set_alpha(1);
}
