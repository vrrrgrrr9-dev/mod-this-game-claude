/* Original, offline moves integrated with the stock Creator item strip. */
#include "fight.h"

#define FORM_COUNT 1024
#define PICKER_TAG 24000

enum { COMBO_1, COMBO_2, SUB_1, SUB_2, SKILL_1, SKILL_2, SLOT_COUNT };
enum { COMBO, SUB_COMBO, SKILL };

typedef struct {
    unsigned char loaded, pick[SLOT_COUNT];
} MoveSettings;

typedef struct {
    unsigned kind, source, action, cost;
} CreatorMove;

static MoveSettings saved[FORM_COUNT];
static struct {
    int form, editor_id;
    unsigned char pick[SLOT_COUNT];
} draft = { .form = -1 };

static const CreatorMove moves[] = {
#include "creator_moves.h"
};
#define MOVE_COUNT (sizeof(moves) / sizeof(moves[0]))
static const short item_objects[SLOT_COUNT] = {98, 99, 115, 116, 117, 118};

CInstance *coco_prepare_editor(CInstance *s);
RValue coco_named_value(CInstance *s, RValue target, const char *name);
extern int coco_editor_form;
RValue *stock_picker_content(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_creator_combos(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_arashi_combos(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_combo_normal(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_combo_uppercut(CInstance *, CInstance *, RValue *, int, RValue **);

static int slot_for_object(int object) {
    for (int i = 0; i < SLOT_COUNT; ++i)
        if (item_objects[i] == object) return i;
    return -1;
}

static int number_or(const RValue *value, int fallback) {
    switch (value->kind & KIND_MASK) {
    case VALUE_REF: case VALUE_INT32: return value->v32;
    case VALUE_INT64: case VALUE_REAL: {
        double number = rv_num(value);
        return number >= -2147483648.0 && number < 2147483648.0 ? (int)number : fallback;
    }
    default: return fallback;
    }
}

static const CreatorMove *picked_move(unsigned pick, int slot) {
    if (!pick || pick > MOVE_COUNT || slot < 0 || slot >= SLOT_COUNT) return 0;
    const CreatorMove *move = &moves[pick - 1];
    return move->kind == (unsigned)(slot / 2) ? move : 0;
}

static CInstance *find_object(CInstance *s, int object, int index) {
    RValue found = rv_undef();
    RValue lookup[] = {rv_real(object), rv_real(index)};
    F_InstanceFind(&found, s, s, 2, lookup);
    CInstance *instance = fight_instance(&found);
    rv_free(&found);
    return instance;
}

static void move_file(char name[24], int form, bool legacy) {
    const char *pattern = legacy ? "creator_combos_0000.dat" : "creator_moves_0000.dat";
    int start = legacy ? 15 : 14;
    unsigned i = 0;
    do { name[i] = pattern[i]; } while (name[i++]);
    for (int digit = start + 3; digit >= start; --digit) {
        name[digit] = '0' + form % 10;
        form /= 10;
    }
}

static int open_moves(CInstance *s, int form, bool write, bool legacy) {
    char name[24];
    move_file(name, form, legacy);
    RValue file = rv_undef(), result = rv_undef();
    YYCreateString(&file, name);
    if (write) {
        F_FileTextOpenWrite(&result, s, s, 1, &file);
    } else {
        F_FileExists(&result, s, s, 1, &file);
        bool exists = BOOL_RValue(&result);
        rv_free(&result);
        if (exists) F_FileTextOpenRead(&result, s, s, 1, &file);
    }
    int handle = number_or(&result, -1);
    rv_free(&file);
    rv_free(&result);
    return handle;
}

static double read_move_number(CInstance *s, int handle) {
    RValue result = rv_undef(), file = rv_real(handle);
    F_FileTextReadReal(&result, s, s, 1, &file);
    double number = rv_num(&result);
    rv_free(&result);
    return number;
}

static void close_moves(CInstance *s, int handle) {
    RValue result = rv_undef(), file = rv_real(handle);
    F_FileTextClose(&result, s, s, 1, &file);
    rv_free(&result);
}

static MoveSettings *settings_for(CInstance *s, int form) {
    MoveSettings *settings = &saved[form];
    if (settings->loaded) return settings;
    settings->loaded = 1;
    int handle = open_moves(s, form, false, false);
    if (handle >= 0) {
        for (int i = 0; i < SLOT_COUNT; ++i) {
            double value = read_move_number(s, handle);
            if (value > 0 && value <= MOVE_COUNT && (unsigned)value == value &&
                picked_move((unsigned)value, i))
                settings->pick[i] = (unsigned char)value;
        }
        close_moves(s, handle);
        return settings;
    }
    handle = open_moves(s, form, false, true);
    if (handle >= 0) {
        static const unsigned char previous[2][3] = {{0, 1, 3}, {0, 2, 4}};
        double read = read_move_number(s, handle);
        close_moves(s, handle);
        if (read >= 0 && read <= 8 && (int)read == read) {
            settings->pick[COMBO_1] = previous[0][(int)read % 3];
            settings->pick[COMBO_2] = previous[1][(int)read / 3];
        }
    }
    return settings;
}

static bool write_moves(CInstance *s, int form, const unsigned char *picks) {
    int handle = open_moves(s, form, true, false);
    if (handle < 0) return false;
    /* The native writer uses %g. Small separate IDs retain every slot exactly. */
    for (int i = 0; i < SLOT_COUNT; ++i) {
        RValue result = rv_undef(), args[] = {rv_real(handle), rv_real(picks[i])};
        F_FileTextWriteReal(&result, s, s, 2, args);
        rv_free(&result);
    }
    close_moves(s, handle);
    return true;
}

static void save_moves(CInstance *s) {
    int form = draft.form;
    if (form < 0 || !write_moves(s, form, draft.pick)) return;
    MoveSettings *settings = &saved[form];
    for (int i = 0; i < SLOT_COUNT; ++i) settings->pick[i] = draft.pick[i];
    settings->loaded = 1;
}

bool creator_reset_moves(CInstance *s, int form) {
    if (form < 0 || form >= FORM_COUNT) return false;
    saved[form] = (MoveSettings){.loaded = 1};
    if (draft.form == form) draft.form = -1;
    /* A saved empty selection also overrides the legacy two-slot preset. */
    return write_moves(s, form, saved[form].pick);
}

static bool prepare_move_editor(CInstance *s) {
    CInstance *editor = coco_prepare_editor(s);
    int form = coco_editor_form;
    if (!editor || form < 0 || form >= FORM_COUNT) {
        draft.form = -1;
        return false;
    }
    int id = (int)fight_builtin(editor, &g_VAR_id);
    if (id < 100000) return false;
    if (draft.form != form || draft.editor_id != id) {
        draft.form = form;
        draft.editor_id = id;
        MoveSettings *settings = settings_for(s, form);
        for (int i = 0; i < SLOT_COUNT; ++i) draft.pick[i] = settings->pick[i];
    }
    return true;
}

static int card_sprite = -1;
static bool tried_cards;

static int load_cards(CInstance *s) {
    if (tried_cards) return card_sprite;
    tried_cards = true;
    RValue path = rv_undef(), result = rv_undef();
    YYCreateString(&path, "creator_original_moves.png");
    F_FileExists(&result, s, s, 1, &path);
    if (BOOL_RValue(&result)) {
        rv_free(&result);
        RValue args[] = {path, rv_real(MOVE_COUNT), rv_bool(false), rv_bool(false), rv_real(23), rv_real(32)};
        F_SpriteAdd(&result, s, s, 6, args);
        card_sprite = number_or(&result, -1);
    }
    rv_free(&result);
    rv_free(&path);
    return card_sprite;
}

RValue *creator_picker_content(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    RValue *out = stock_picker_content(s, o, ret, count, args);
    int object = (int)fight_get(s, &g_VAR_itemobj);
    int slot = slot_for_object(object);
    if (slot < 0 || !prepare_move_editor(s) || load_cards(s) < 0) return out;

    CInstance *last = 0;
    double right_x = -1000000, previous_x = -1000000;
    RValue result = rv_undef(), object_arg = rv_real(object);
    F_InstanceNumber(&result, s, o, 1, &object_arg);
    int items = number_or(&result, 0);
    rv_free(&result);
    for (int i = 0; i < items; ++i) {
        CInstance *item = find_object(s, object, i);
        if (!item) continue;
        if (fight_get(item, &g_VAR_item_id) >= PICKER_TAG) return out;
        double x = fight_builtin(item, &g_VAR_x);
        if (x > right_x) {
            previous_x = right_x;
            right_x = x;
            last = item;
        } else if (x > previous_x) previous_x = x;
    }
    if (!last) return out;
    double step = right_x - previous_x;
    if (!(step >= 32 && step <= 64)) step = 50;
    double y = fight_builtin(last, &g_VAR_y);
    double depth = fight_builtin(last, &g_VAR_depth);
    for (unsigned i = 0; i < MOVE_COUNT; ++i) {
        if (!picked_move(i + 1, slot)) continue;
        right_x += step;
        RValue spawn[] = {rv_real(right_x), rv_real(y), rv_real(depth), rv_real(object)};
        F_InstanceCreateDepth(&result, s, o, 4, spawn);
        CInstance *tile = fight_instance(&result);
        rv_free(&result);
        if (!tile) continue;
        fight_set(tile, &g_VAR_item_id, PICKER_TAG + i + 1);
        fight_set_bool(tile, &g_VAR_bought, true);
        fight_set(tile, &g_VAR_price, 0);
        fight_set_builtin(tile, &g_VAR_image_index, 0);
        fight_set_builtin(tile, &g_VAR_visible, right_x >= 40 && right_x <= 544);
    }
    return out;
}

RValue *creator_save_content(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    bool loaded = prepare_move_editor(s);
    RValue *out = stock_picker_content(s, o, ret, count, args);
    if (loaded) save_moves(s);
    creator_appearance_save(s);
    return out;
}

static unsigned item_pick(CInstance *s, int slot) {
    int pick = (int)fight_get(s, &g_VAR_item_id) - PICKER_TAG;
    return pick > 0 && picked_move((unsigned)pick, slot) ? (unsigned)pick : 0;
}

static const YYVAR *stock_selection(int slot) {
    switch (slot) {
    case COMBO_1: return &g_VAR_temp_combo1;
    case COMBO_2: return &g_VAR_temp_combo2;
    case SUB_1: return &g_VAR_temp_seccombo1;
    case SUB_2: return &g_VAR_temp_seccombo2;
    case SKILL_1: return &g_VAR_temp_skill1;
    default: return &g_VAR_temp_skill2;
    }
}

static void move_click(CInstance *s, CInstance *o, int slot, GML_Event stock) {
    unsigned pick = item_pick(s, slot);
    if (pick) {
        if (fight_builtin(s, &g_VAR_visible) > 0.5 && prepare_move_editor(s))
            draft.pick[slot] = pick;
        return;
    }
    bool chosen = fight_builtin(s, &g_VAR_visible) > 0.5 && fight_get(s, &g_VAR_bought) > 0.5;
    stock(s, o);
    if (chosen && prepare_move_editor(s)) draft.pick[slot] = 0;
}

static void move_draw(CInstance *s, CInstance *o, int slot, GML_Event stock) {
    unsigned pick = item_pick(s, slot);
    if (!pick) {
        /* The stock drawing routines compare the temporary choice for their IN USE label. */
        CInstance *editor = draft.form >= 0 && draft.pick[slot] ?
                            YYGML_FindInstance(draft.editor_id) : 0;
        if (editor) {
            RValue *selection = var_slot_w(editor, stock_selection(slot)->id);
            RValue original = *selection;
            *selection = rv_real(-1);
            stock(s, o);
            *selection = original;
            return;
        }
        stock(s, o);
        return;
    }
    if (card_sprite < 0 || fight_builtin(s, &g_VAR_visible) <= 0.5) return;
    float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
    YYGML_draw_sprite_ext(s, card_sprite, (float)(pick - 1), x, y, 1, 1, 0, 0xffffff, 1);
    if (draft.form >= 0 && draft.pick[slot] == pick) {
        int color = 0xb4fff0;
        YYGML_draw_text_color(x - 16, y + 20, "IN USE", color, color, color, color, 1);
    }
}

#define PICKER_HANDLERS(N) \
    void stock_move_click_##N(CInstance *, CInstance *); \
    void stock_move_draw_##N(CInstance *, CInstance *); \
    void creator_move_click_##N(CInstance *s, CInstance *o) { move_click(s, o, N, stock_move_click_##N); } \
    void creator_move_draw_##N(CInstance *s, CInstance *o) { move_draw(s, o, N, stock_move_draw_##N); }
PICKER_HANDLERS(0)
PICKER_HANDLERS(1)
PICKER_HANDLERS(2)
PICKER_HANDLERS(3)
PICKER_HANDLERS(4)
PICKER_HANDLERS(5)

#define STOCK_DRAW(N, INST) \
    ".global stock_move_draw_" #N "\n" \
    "stock_move_draw_" #N ":\n" \
    INST "\n" \
    "b stock_move_draw_cont_" #N "\n"
__asm__(
    ".text\n"
    ".p2align 2\n"
    STOCK_DRAW(0, "sub sp, sp, #0x110")
    STOCK_DRAW(1, "sub sp, sp, #0x110")
    STOCK_DRAW(2, "sub sp, sp, #0x110")
    STOCK_DRAW(3, "sub sp, sp, #0x110")
    STOCK_DRAW(4, "str d8, [sp, #-0x60]!")
    STOCK_DRAW(5, "str d8, [sp, #-0x60]!")
);

int creator_fighter_form(CInstance *s) {
    RValue form = coco_named_value(s, rv_inst(s), "coco_slots_form");
    int index = number_or(&form, 0);
    rv_free(&form);
    CInstance *parent = fight_parent(s);
    if (index <= 0 && parent) {
        form = coco_named_value(s, rv_inst(parent), "coco_slots_form");
        index = number_or(&form, index);
        rv_free(&form);
    }
    return index > 0 && index <= FORM_COUNT ? index - 1 : -1;
}

bool creator_move_energy(CInstance *s) {
    int form = creator_fighter_form(s);
    if (form < 0) return false;
    MoveSettings *settings = settings_for(s, form);
    const CreatorMove *first = picked_move(settings->pick[SKILL_1], SKILL_1);
    const CreatorMove *second = picked_move(settings->pick[SKILL_2], SKILL_2);
    if (first) fight_set(s, &g_VAR_energy_skill1_cost, first->cost);
    if (second) fight_set(s, &g_VAR_energy_skill2_cost, second->cost);
    return true;
}

static CInstance *preset_user;
static int preset_sprite;
static int preset_tint = -1;

static int move_tint(CInstance *s, int slot) {
    const int ids[] = {
        g_VAR_col_combo1.id, g_VAR_col_combo2.id, g_VAR_col_seccombo1.id,
        g_VAR_col_seccombo2.id, g_VAR_col_skill1.id, g_VAR_col_skill2.id,
    };
    int tint = number_or(var_slot_r(s, ids[slot]), -1);
    return tint >= 0 && tint <= 0xffffff ? tint : -1;
}

void preset_effect_color(const RValue *instance, int var, int index, RValue *value) {
    if (preset_tint >= 0 && index == ARRAY_INDEX_NONE &&
        (var == g_VAR_hit_color.id || var == g_VAR_col.id)) {
        CInstance *target = fight_instance(instance);
        if (target && target != preset_user && target != fight_parent(preset_user)) {
            RValue tint = rv_real(preset_tint);
            YYGML_Variable_SetValue(instance, var, index, &tint);
            return;
        }
    }
    YYGML_Variable_SetValue(instance, var, index, value);
}

RValue *preset_projectile_spawn(CInstance *s, CInstance *o, RValue *ret, int count,
                                 int function, RValue **args) {
    RValue *out = YYGML_CallLegacyFunction(s, o, ret, count, function, args);
    if (preset_tint < 0 || function != g_FUNC_instance_create_depth.id) return out;
    CInstance *projectile = fight_instance(out);
    if (!projectile) return out;

    /* Several stock skills leave the Create event's default color in place.
       Apply the slot color once the projectile has initialized. */
    RValue type = rv_real(fight_builtin(projectile, &g_VAR_object_index));
    RValue ancestor = rv_real(OBJ_PARENT_SKILL);
    RValue lookup[] = {type, ancestor}, result = rv_undef();
    F_ObjectIsAncestor(&result, s, o, 2, lookup);
    if (BOOL_RValue(&result)) fight_set(projectile, &g_VAR_col, preset_tint);
    rv_free(&result);
    return out;
}

static int attack_sprite(CInstance *s, int slot, int step) {
    const YYVAR *sprite;
    if (slot == COMBO_2 || slot == SUB_2)
        sprite = step == 0 ? &g_VAR_spr_kick1 : (step == 1 ? &g_VAR_spr_kick2 : &g_VAR_spr_kick3);
    else if (slot == SKILL_1 || slot == SKILL_2)
        sprite = slot == SKILL_1 ? &g_VAR_spr_skill1 : &g_VAR_spr_skill2;
    else
        sprite = step == 0 ? &g_VAR_spr_punch1 : (step == 1 ? &g_VAR_spr_punch2 : &g_VAR_spr_punch3);
    int chosen = (int)fight_get(s, sprite);
    if (chosen > 0) return chosen;
    if (slot == COMBO_2 || slot == SUB_2) return (int)fight_get(s, &g_VAR_spr_kick1);
    if (slot == SKILL_1 || slot == SKILL_2) return (int)fight_get(s, &g_VAR_spr_charge);
    return 0;
}

static int action_slot(int action) {
    if (action >= 1 && action <= 9) return COMBO_1;
    if (action >= 50 && action <= 59) return COMBO_2;
    if (action >= 10 && action <= 14) return SUB_1;
    if (action >= 60 && action <= 64) return SUB_2;
    if (action >= 100 && action < 110) return SKILL_1;
    if (action >= 110 && action < 120) return SKILL_2;
    return -1;
}

static int first_action(int slot) {
    static const unsigned char actions[] = {1, 50, 10, 60, 100, 110};
    return actions[slot];
}

RValue *creator_combo_dispatch(CInstance *s, CInstance *o, RValue *result, int count, RValue **args) {
    if (!s || count < 1 || count > 20 || !args || !args[0] || !fight_local_active())
        return stock_creator_combos(s, o, result, count, args);
    int action = number_or(args[0], -1);
    int slot = action_slot(action);
    int form = slot >= 0 ? creator_fighter_form(s) : -1;
    if (form < 0) return stock_creator_combos(s, o, result, count, args);
    const CreatorMove *move = picked_move(settings_for(s, form)->pick[slot], slot);
    if (!move) return stock_creator_combos(s, o, result, count, args);
    int offset = action - first_action(slot);
    int sprite = attack_sprite(s, slot, offset);
    if (sprite <= 0) sprite = (int)fight_get(s, &g_VAR_spr_punch1);
    if (sprite <= 0) sprite = 1259;

    int original_action = move->action + offset;
    if (move->kind == SUB_COMBO && offset > 1) original_action = (int)move->action;
    RValue move_id = rv_real(original_action);
    RValue *forwarded[20];
    forwarded[0] = &move_id;
    for (int i = 1; i < count; ++i) forwarded[i] = args[i];
    CInstance *previous_user = preset_user;
    int previous_sprite = preset_sprite;
    int previous_tint = preset_tint;
    preset_user = s;
    preset_sprite = sprite;
    preset_tint = move_tint(s, slot);
    uintptr_t entry = (uintptr_t)stock_arashi_combos + ((intptr_t)move->source - 0x114570c);
    GML_Script combo = (GML_Script)entry;
    RValue *out = combo(s, o, result, count, forwarded);
    preset_user = previous_user;
    preset_sprite = previous_sprite;
    preset_tint = previous_tint;
    int next = (int)fight_get(s, &g_VAR_combo_next);
    if (action_slot(next) == action_slot((int)move->action) && next > (int)move->action)
        fight_set(s, &g_VAR_combo_next, first_action(slot) + next - move->action);
    return out;
}

static RValue *creator_combo_sprite(GML_Script script, CInstance *s, CInstance *o,
                                     RValue *ret, int count, RValue **args) {
    if (s != preset_user || count < 1 || count > 20 || !args)
        return script(s, o, ret, count, args);
    RValue sprite = rv_real(preset_sprite);
    RValue *forwarded[20];
    forwarded[0] = &sprite;
    for (int i = 1; i < count; ++i) forwarded[i] = args[i];
    return script(s, o, ret, count, forwarded);
}

RValue *preset_combo_normal(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    return creator_combo_sprite(stock_combo_normal, s, o, ret, count, args);
}

RValue *preset_combo_uppercut(CInstance *s, CInstance *o, RValue *ret, int count, RValue **args) {
    return creator_combo_sprite(stock_combo_uppercut, s, o, ret, count, args);
}

__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global stock_creator_combos\n"
    "stock_creator_combos:\n"
    "    stp d13, d12, [sp, #-0x90]!\n"
    "    b creator_combos_cont\n"
    ".global stock_combo_normal\n"
    "stock_combo_normal:\n"
    "    stp x29, x30, [sp, #-0x60]!\n"
    "    b stock_combo_normal_cont\n"
    ".global stock_combo_uppercut\n"
    "stock_combo_uppercut:\n"
    "    stp x29, x30, [sp, #-0x60]!\n"
    "    b stock_combo_uppercut_cont\n"
);
