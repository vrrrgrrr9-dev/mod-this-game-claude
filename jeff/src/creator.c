/* Character Creator walk cycles, local items, and the two saved extra effect slots. */
#include "fight.h"

#define EFFECT_GLOW 301
#define POISON_BUBBLE 245
#define POISON_GREEN 0x4cf444
#define POISON_RADIUS 86.0
#define CREATOR_ATTACK 1259

typedef struct {
    CInstance *fighter;
    double previous_x, stride;
    float walk_phase;
    unsigned poison_time, poison_lock, item_cooldown, notice_time;
    unsigned item, walk_frame;
    bool walking, move_energy_ready;
} CreatorFighter;

static CreatorFighter fighters[16];
static int item_sprite = -1;
static bool tried_items;
static CInstance *effect_shader_owner;

static CreatorFighter *fighter_state(CInstance *s, bool create) {
    CreatorFighter *free_slot = 0;
    for (unsigned i = 0; i < sizeof(fighters) / sizeof(fighters[0]); ++i) {
        if (fighters[i].fighter == s) return &fighters[i];
        if (!fighters[i].fighter && !free_slot) free_slot = &fighters[i];
    }
    if (!create || !free_slot) return 0;
    *free_slot = (CreatorFighter){ .fighter = s, .previous_x = fight_builtin(s, &g_VAR_x) };
    return free_slot;
}

void creator_destroy(CInstance *s, CInstance *o) {
    CreatorFighter *fighter = fighter_state(s, false);
    if (fighter) fighter->fighter = 0;
    gml_Object_o_parent_character_Destroy_0(s, o);
}

void fight_draw_notice(CInstance *s, const char *text, int color) {
    float x = (float)fight_builtin(s, &g_VAR_x) - 28;
    float y = (float)fight_builtin(s, &g_VAR_y) - 68;
    YYGML_draw_text_color(x + 1, y + 1, text, 0, 0, 0, 0, 0.9f);
    YYGML_draw_text_color(x, y, text, color, color, color, color, 1);
}

void poison_pulse(CInstance *s, CInstance *controller, double damage) {
    if (!fight_local_active() || !controller || !(damage > 0)) return;
    double x = fight_builtin(s, &g_VAR_x);
    double y = fight_builtin(s, &g_VAR_y);
    double team = fight_get(controller, &g_VAR_plr_team);

    RValue result = rv_undef();
    RValue object = rv_real(OBJ_PARENT_FIGHTER);
    F_InstanceNumber(&result, s, s, 1, &object);
    int count = (int)rv_num(&result);
    rv_free(&result);
    for (int i = 0; i < count && i < 32; ++i) {
        RValue lookup[] = { object, rv_real(i) };
        F_InstanceFind(&result, s, s, 2, lookup);
        CInstance *other = fight_instance(&result);
        rv_free(&result);
        if (!other || other == s) continue;

        double dx = fight_builtin(other, &g_VAR_x) - x;
        double dy = (fight_builtin(other, &g_VAR_y) - y) * 1.45;
        if (!(dx * dx + dy * dy < POISON_RADIUS * POISON_RADIUS)) continue;
        CInstance *target = fight_parent(other);
        if (!target || fight_get(target, &g_VAR_plr_team) == team ||
            fight_get(target, &g_VAR_is_dead) || !fight_get(target, &g_VAR_can_gethurt) ||
            fight_get(target, &g_VAR_cd_immunity) > 0) continue;
        if (fight_local_human(target) &&
            (local_cheat_enabled(CHEAT_IMMUNITY) || local_cheat_enabled(CHEAT_INFINITE_HP))) continue;
        double hp = fight_get(target, &g_VAR_plr_hp);
        if (hp > 0) fight_set(target, &g_VAR_plr_hp, hp > damage ? hp - damage : 0);
    }
}

void poison_draw(CInstance *s, unsigned frame, float opacity) {
    float x = (float)fight_builtin(s, &g_VAR_x);
    float y = (float)fight_builtin(s, &g_VAR_y) - 19;
    float beat = (float)(frame % 48);
    if (beat > 24) beat = 48 - beat;
    YYGML_draw_sprite_ext(s, EFFECT_GLOW, 0, x, y, 5.38f, 3.7f, 0, POISON_GREEN, opacity * 0.22f);
    YYGML_draw_sprite_ext(s, EFFECT_GLOW, 0, x, y - 8, 1.6f + beat * 0.024f, 1.9f, 0,
                           POISON_GREEN, opacity * 0.48f);
    for (unsigned i = 0; i < 7; ++i) {
        int phase = (int)((frame * 2 + i * 13) % 64);
        float px = x + (float)((int)((i * 37) % 145) - 72);
        float py = y + 18 - (float)phase * 0.76f;
        float scale = 0.20f + (float)(i % 3) * 0.12f;
        YYGML_draw_sprite_ext(s, POISON_BUBBLE, (float)(phase / 10), px, py, scale, scale, 0,
                              POISON_GREEN, opacity * (64 - phase) * 0.010f);
    }
}

static bool fighter_can_act(CInstance *controller) {
    return fight_get(controller, &g_VAR_can_attack) && !fight_get(controller, &g_VAR_is_attacking) &&
           !fight_get(controller, &g_VAR_is_hurt) && !fight_get(controller, &g_VAR_is_fallen) &&
           !fight_get(controller, &g_VAR_is_charging);
}

static bool toxic_break(CInstance *s, CInstance *controller, CreatorFighter *state) {
    if (!fight_get(controller, &g_VAR_keyp_down) || state->poison_lock ||
        fight_get(controller, &g_VAR_breakcombo_charge) < 10 ||
        !(fight_get(controller, &g_VAR_is_hurt) || fight_get(controller, &g_VAR_is_fallen))) return false;

    fight_set(controller, &g_VAR_breakcombo_charge, 0);
    fight_set_bool(controller, &g_VAR_is_hurt, false);
    fight_set_bool(controller, &g_VAR_is_fallen, false);
    fight_set_bool(controller, &g_VAR_is_attacking, false);
    fight_set_bool(controller, &g_VAR_can_move, true);
    fight_set_bool(controller, &g_VAR_can_attack, true);
    fight_set_builtin(s, &g_VAR_hspeed, 0);
    fight_set_builtin(s, &g_VAR_vspeed, 0);
    state->poison_time = 144;
    state->poison_lock = 330;
    return true;
}

void creator_step_before(CInstance *s) {
    CInstance *controller = fight_parent(s);
    if (!fight_local_active() || !controller || fight_get(controller, &g_VAR_is_dead)) return;
    CreatorFighter *state = fighter_state(s, true);
    if (!state) return;
    if (!state->move_energy_ready) state->move_energy_ready = creator_move_energy(s);

    if (state->poison_lock) --state->poison_lock;
    if (state->item_cooldown) --state->item_cooldown;
    if (state->notice_time) --state->notice_time;
    if (state->poison_time) {
        if (state->poison_time % 24 == 0) {
            double damage = fight_get(controller, &g_VAR_plr_dmg) * 0.35;
            poison_pulse(s, controller, damage >= 12 ? damage : 12);
        }
        --state->poison_time;
    }
    if (!fight_local_human(controller) || !fight_get(controller, &g_VAR_key_defend)) return;
    if (toxic_break(s, controller, state) || !fight_get(controller, &g_VAR_keyp_action1)) return;

    if (fight_get(controller, &g_VAR_key_down)) {
        fight_set_bool(controller, &g_VAR_keyp_action1, false);
        state->item = (state->item + 1) % 3;
        state->notice_time = 90;
        return;
    }
    if (!state->item || state->item_cooldown || !fighter_can_act(controller)) return;

    fight_set_bool(controller, &g_VAR_keyp_action1, false);
    fight_set_bool(controller, &g_VAR_is_attacking, true);
    fight_set_bool(s, &g_VAR_combo_nextcombo, false);
    fight_set(s, &g_VAR_combo_next, -1);
    fight_set_builtin(s, &g_VAR_image_speed, 0.29);
    double damage = fight_get(controller, &g_VAR_plr_dmg);
    int sprite = (int)fight_get(s, &g_VAR_spr_punch1);
    if (sprite <= 0) sprite = CREATOR_ATTACK;
    if (state->item == 1) {
        fight_melee(s, s, sprite, 31, -29, damage * 1.55, true, 0xdec09a);
        state->item_cooldown = 42;
    } else {
        fight_melee(s, s, sprite, 26, -24, damage * 0.62, false, POISON_GREEN);
        if (state->poison_time < 72) state->poison_time = 72;
        state->item_cooldown = 120;
    }
}

void creator_step_after(CInstance *s) {
    CInstance *controller = fight_parent(s);
    if (!controller) return;
    CreatorFighter *state = fighter_state(s, true);
    if (!state) return;

    double x = fight_builtin(s, &g_VAR_x);
    double delta = x - state->previous_x;
    if (delta < 0) delta = -delta;
    state->previous_x = x;
    double sprite = fight_get(s, &g_VAR_spr_walk);
    state->walking = sprite > 0 && fight_builtin(s, &g_VAR_sprite_index) == sprite &&
                     !fight_get(controller, &g_VAR_is_onair) && !fight_get(controller, &g_VAR_is_hurt) &&
                     (delta > 0.04 || fight_builtin(s, &g_VAR_hspeed) != 0);
    if (!state->walking) { state->stride = 0; return; }
    int pose = (int)fight_get(s, &g_VAR_img_pose);
    int style = pose >= 0 ? pose % 3 : 0;
    double stride_length = style == 1 ? 51 : (style == 2 ? 31 : 41);
    state->stride += delta < 16 ? delta : 0;
    while (state->stride >= stride_length) state->stride -= stride_length;
    double phase = state->stride / stride_length;
    state->walk_phase = (float)phase;
    if (style == 1) {
        static const unsigned shamble[] = {0, 0, 1, 2, 1, 1};
        state->walk_frame = shamble[(unsigned)(phase * 6)];
    } else {
        static const unsigned walk[] = {0, 1, 2, 1};
        state->walk_frame = walk[(unsigned)(phase * 4)];
    }
}

static int creator_item_sprite(CInstance *s) {
    if (tried_items) return item_sprite;
    tried_items = true;
    RValue args[] = {rv_undef(), rv_real(2), rv_bool(false), rv_bool(false), rv_real(12), rv_real(12)};
    YYCreateString(&args[0], "creator_items.png");
    RValue ret = rv_undef();
    F_FileExists(&ret, s, s, 1, args);
    if (BOOL_RValue(&ret)) {
        rv_free(&ret);
        F_SpriteAdd(&ret, s, s, 6, args);
        if ((ret.kind & KIND_MASK) != VALUE_UNDEFINED) item_sprite = (int)rv_num(&ret);
    }
    rv_free(&ret);
    rv_free(&args[0]);
    return item_sprite;
}

void creator_draw_fighter(CInstance *s, CInstance *o) {
    CreatorFighter *state = fighter_state(s, false);
    bool use_walk = state && state->walking &&
                    fight_builtin(s, &g_VAR_sprite_index) == fight_get(s, &g_VAR_spr_walk);
    double previous_frame = 0;
    if (use_walk) {
        previous_frame = fight_builtin(s, &g_VAR_image_index);
        fight_set_builtin(s, &g_VAR_image_index, state->walk_frame);
    }
    bool local = state && !online_mode();
    if (local && state->poison_time) poison_draw(s, state->poison_time, 0.9f);
    creator_appearance_begin(s, false, use_walk ? state->walk_phase : -1);
    gml_Object_o_plr_custom_Draw_0(s, o);
    if (effect_shader_owner == s) {
        YYGML_shader_reset();
        effect_shader_owner = 0;
    }
    creator_appearance_end();
    if (use_walk) fight_set_builtin(s, &g_VAR_image_index, previous_frame);
    if (!local) return;

    if (state->item && !fight_get(fight_parent(s), &g_VAR_is_dead)) {
        int spr = creator_item_sprite(s);
        if (spr >= 0) {
            float direction = fight_builtin(s, &g_VAR_image_xscale) < 0 ? -1 : 1;
            float x = (float)fight_builtin(s, &g_VAR_x) + direction * 15;
            float y = (float)fight_builtin(s, &g_VAR_y) - 27;
            YYGML_draw_sprite_ext(s, spr, (float)(state->item - 1), x, y, direction, 1, 0, 0xffffff, 1);
        }
    }
    int kb = fight_local_feedback(fight_parent(s));
    if (state->notice_time)
        fight_draw_notice(s, state->item == 1 ? "Grave Claw" :
                             (state->item == 2 ? "Toxic Flask" : "Item unequipped"), 0x99ffc0);
    else if (kb)
        fight_draw_notice(s, kb > 0 ? "Knockback OFF" : "Knockback ON", 0xffffff);
}

typedef struct {
    CInstance *editor;
    RValue old_effect;
    RValue old_color;
    int slot;
    int padding;
} ExtraEdit;
_Static_assert(sizeof(ExtraEdit) == 48 && offsetof(ExtraEdit, slot) == 40, "Coco extra effect ABI");

ExtraEdit coco_extra_edit(CInstance *);
void coco_finish_extra_edit(ExtraEdit *, int);
RValue *stock_custom_content(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_custom_effect(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_effect_dispatch(CInstance *, CInstance *, RValue *, int, RValue **);
void stock_extra_preview(CInstance *, CInstance *);

static unsigned extra_palette;
static int effect_tint = -1;
static bool effect_needs_glow;
static int *pending_outline;
enum { OUTLINE_EFFECT = 10 };

RValue *extra_palette_click(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    ExtraEdit edit = coco_extra_edit(s);
    if (edit.editor) ++extra_palette;
    RValue *result = creator_appearance_palette(s, o, ret, count, args, stock_custom_content);
    if (edit.editor) --extra_palette;
    coco_finish_extra_edit(&edit, 1);
    return result;
}

/* The stock palette writes to temp_effect2col only with Effect 2 selected. */
bool extra_palette_selected(const RValue *selected) {
    return extra_palette || BOOL_RValue(selected);
}

void extra_effect_set(const RValue *instance, int var, int index, RValue *value) {
    if (effect_tint >= 0 && var == g_VAR_col.id && index == ARRAY_INDEX_NONE) {
        RValue color = rv_real(effect_tint);
        YYGML_Variable_SetValue(instance, var, index, &color);
        return;
    }
    YYGML_Variable_SetValue(instance, var, index, value);
}

bool extra_effect_shader_ok(const RValue *available) {
    if (effect_tint < 0) return BOOL_RValue(available);
    if (pending_outline && *pending_outline < 0 && BOOL_RValue(available))
        *pending_outline = effect_tint;
    else effect_needs_glow = true;
    return false;
}

static int effect_color(CInstance *s, const YYVAR *var) {
    double value = fight_get(s, var);
    return value >= 0 && value <= 0xffffff ? (int)value : 0xffffff;
}

static void draw_tinted_glow(CInstance *s, int color, bool preview) {
    float x = (float)fight_builtin(s, &g_VAR_x);
    float y = (float)fight_builtin(s, &g_VAR_y);
    YYGML_draw_sprite_ext(s, EFFECT_GLOW, 0, x, y - (preview ? 17 : 29),
                           preview ? 2.0f : 2.3f, 2.2f, 0, color, preview ? 0.55f : 0.68f);
}

RValue *extra_effect_draw(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    int previous_color = effect_tint;
    bool previous_glow = effect_needs_glow;
    effect_tint = effect_color(s, &g_VAR_col_effect);
    effect_needs_glow = false;
    RValue *result = stock_custom_effect(s, o, ret, count, args);
    if (effect_needs_glow) draw_tinted_glow(s, effect_tint, false);
    effect_needs_glow = previous_glow;
    effect_tint = previous_color;
    return result;
}

RValue *extra_effect_body(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    int tint = -1;
    int *previous_outline = pending_outline;
    pending_outline = 0;
    if (fight_get(s, &g_VAR_img_effect) != OUTLINE_EFFECT &&
        fight_get(s, &g_VAR_img_effect2) != OUTLINE_EFFECT)
        pending_outline = &tint;
    RValue *out = stock_effect_dispatch(s, o, ret, count, args);
    pending_outline = previous_outline;
    if (tint < 0) return out;

    /* Apply the extra outline after the other effects have drawn and before the
       first clothing layer. The game resets its own outlines separately. */
    RValue *style = var_slot_w(s, g_VAR_img_effect.id);
    RValue *second = var_slot_w(s, g_VAR_img_effect2.id);
    RValue *color = var_slot_w(s, g_VAR_col_effect.id);
    RValue old_style = *style, old_second = *second, old_color = *color;
    *style = rv_real(OUTLINE_EFFECT);
    *second = rv_real(0);
    *color = rv_real(tint);
    RValue ignored = rv_undef();
    stock_custom_effect(s, o, &ignored, count, args);
    rv_free(&ignored);
    *style = old_style;
    *second = old_second;
    *color = old_color;
    effect_shader_owner = s;
    return out;
}

RValue *extra_effect_foreground(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    if (effect_shader_owner == s) {
        YYGML_shader_reset();
        effect_shader_owner = 0;
    }
    return stock_effect_dispatch(s, o, ret, count, args);
}

void extra_effect_preview(CInstance *s, CInstance *o) {
    ExtraEdit edit = coco_extra_edit(s);
    int previous_color = effect_tint;
    bool previous_glow = effect_needs_glow;
    effect_needs_glow = false;
    if (edit.editor && fight_get(edit.editor, &g_VAR_temp_effect2) > 0)
        effect_tint = effect_color(edit.editor, &g_VAR_temp_effect2col);
    creator_appearance_begin(s, true, -1);
    stock_extra_preview(s, o);
    creator_appearance_end();
    if (edit.editor && effect_tint >= 0) draw_tinted_glow(s, effect_tint, true);
    effect_needs_glow = previous_glow;
    effect_tint = previous_color;
    coco_finish_extra_edit(&edit, 0);
}
