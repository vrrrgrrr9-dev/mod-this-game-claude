/* Secondary Creator layers and Android-imported sprite strips, by saved form. */
#include "fight.h"

typedef struct {
    short button, create, press, item, equip, buy, draw;
    char title[16];
} AppearanceRow;
#include "creator_appearance.h"

enum { FORM_COUNT = 1024, ART_COUNT = 2, ART_COMMAND = 0x4000 };
enum { BODY_LAYER = 254, PRIMARY_LAYER = 255, MIN_LAYER_SPRITE = 1043 };
enum { ART_PARENT = 421, CACHE_SIZE = 16 };

typedef struct {
    unsigned char pick[SECOND_ROWS];
    unsigned color[SECOND_ROWS];
} Layers;

typedef struct {
    bool loaded;
    Layers layers;
} Appearance;

static Appearance forms[FORM_COUNT];
static struct {
    int editor, form;
    bool dirty;
    Layers layers;
} draft = { .form = -1 };
static int selected_button, extra_rows;

typedef struct {
    int id, frames;
    uint64_t revision;
} ArtSprite;

typedef struct {
    bool in_use;
    int form;
    unsigned touched, next_check;
    ArtSprite image[ART_COUNT];
} ArtCache;

static ArtCache cache[CACHE_SIZE];
static unsigned render_tick;
static struct {
    const Layers *layers;
    int sprite, frame;
    bool drawn;
} scene;

CInstance *coco_prepare_editor(CInstance *);
extern int coco_editor_form, coco_account_action;
void stock_creator_button_start(CInstance *, CInstance *);
RValue *stock_creator_button(CInstance *, CInstance *, RValue *, int, RValue **);
RValue *stock_creator_delete(CInstance *, CInstance *, RValue *, int, int, RValue **);
void creator_stock_event(int code, CInstance *, CInstance *);

static void print_digits(char *dest, int count, uint64_t value) {
    while (count) {
        dest[--count] = '0' + value % 10;
        value /= 10;
    }
}

static int open_numbers(CInstance *s, const char *file, bool write) {
    RValue path = rv_undef(), result = rv_undef();
    YYCreateString(&path, file);
    if (write) F_FileTextOpenWrite(&result, s, s, 1, &path);
    else {
        F_FileExists(&result, s, s, 1, &path);
        bool found = BOOL_RValue(&result);
        rv_free(&result);
        if (found) F_FileTextOpenRead(&result, s, s, 1, &path);
    }
    int id = (result.kind & KIND_MASK) == VALUE_UNDEFINED ? -1 : (int)rv_num(&result);
    rv_free(&path);
    rv_free(&result);
    return id;
}

static double read_number(CInstance *s, int id) {
    RValue handle = rv_real(id), result = rv_undef();
    F_FileTextReadReal(&result, s, s, 1, &handle);
    double value = rv_num(&result);
    rv_free(&result);
    return value;
}

static void write_number(CInstance *s, int id, double value) {
    RValue args[] = {rv_real(id), rv_real(value)};
    RValue result = rv_undef();
    F_FileTextWriteReal(&result, s, s, 2, args);
    rv_free(&result);
}

static void close_numbers(CInstance *s, int id) {
    RValue handle = rv_real(id), result = rv_undef();
    F_FileTextClose(&result, s, s, 1, &handle);
    rv_free(&result);
}

static void send_action(int action) {
    int empty = 0;
    __atomic_compare_exchange_n(&coco_account_action, &empty, action, false,
                                __ATOMIC_RELEASE, __ATOMIC_RELAXED);
}

static void layer_file(char name[24], int form) {
    const char pattern[] = "creator_layers_0000.dat";
    for (unsigned i = 0; i < sizeof(pattern); ++i) name[i] = pattern[i];
    print_digits(name + 15, 4, form);
}

static void art_file(char name[40], int form, int kind, uint64_t revision) {
    const char *prefix = kind == 0 ? "creator_body_0000" : "creator_walk_0000";
    for (int i = 0; i < 17; ++i) name[i] = prefix[i];
    print_digits(name + 13, 4, form);
    if (revision) {
        name[17] = '_';
        print_digits(name + 18, 13, revision);
        name[31] = '.'; name[32] = 'p'; name[33] = 'n'; name[34] = 'g'; name[35] = 0;
    } else {
        name[17] = '.'; name[18] = 'd'; name[19] = 'a'; name[20] = 't'; name[21] = 0;
    }
}

static const unsigned char style_counts[] = {34, 32, 20, 34, 26, 101, 59, 88, 45, 48, 21};

static Layers *saved_layers(CInstance *s, int form) {
    Appearance *data = &forms[form];
    if (data->loaded) return &data->layers;
    data->loaded = true;
    char name[24];
    layer_file(name, form);
    int id = open_numbers(s, name, false);
    for (int i = 0; i < SECOND_ROWS; ++i) {
        double style = id >= 0 ? read_number(s, id) : 0;
        double high = id >= 0 ? read_number(s, id) : 4095;
        double low = id >= 0 ? read_number(s, id) : 4095;
        data->layers.pick[i] = style >= 0 && style < style_counts[i] ? (int)style : 0;
        data->layers.color[i] = high >= 0 && high <= 4095 && low >= 0 && low <= 4095
                               ? ((unsigned)high << 12) | (unsigned)low : 0xffffff;
    }
    if (id >= 0) close_numbers(s, id);
    return &data->layers;
}

static bool save_layers(CInstance *s, int form, const Layers *layers) {
    char name[24];
    layer_file(name, form);
    int id = open_numbers(s, name, true);
    if (id < 0) { send_action(6); return false; }
    for (int i = 0; i < SECOND_ROWS; ++i) {
        write_number(s, id, layers->pick[i]);
        /* The runner writes %g. Two 12-bit values preserve all 24 color bits. */
        write_number(s, id, layers->color[i] >> 12);
        write_number(s, id, layers->color[i] & 4095);
    }
    close_numbers(s, id);
    forms[form].layers = *layers;
    forms[form].loaded = true;
    return true;
}

static CInstance *editor_layers(CInstance *s) {
    CInstance *editor = coco_prepare_editor(s);
    int form = coco_editor_form;
    if (!editor || form < 0 || form >= FORM_COUNT) return 0;
    int id = (int)fight_builtin(editor, &g_VAR_id);
    if (id < 100000) return 0;
    if (draft.form != form || draft.editor != id) {
        if (draft.editor != id) selected_button = 0;
        draft.editor = id;
        draft.form = form;
        draft.dirty = false;
        draft.layers = *saved_layers(s, form);
    }
    return editor;
}

void creator_appearance_save(CInstance *s) {
    if (draft.dirty && editor_layers(s) && draft.dirty && save_layers(s, draft.form, &draft.layers))
        draft.dirty = false;
}

static void unload_sprite(CInstance *s, ArtSprite *sprite) {
    if (sprite->id >= 0) {
        RValue result = rv_undef(), arg = rv_real(sprite->id);
        F_SpriteDelete(&result, s, s, 1, &arg);
        rv_free(&result);
    }
    *sprite = (ArtSprite){.id = -1};
}

RValue *creator_appearance_delete(CInstance *s, CInstance *o, RValue *ret,
                                  int argc, int fn, RValue **args) {
    int form = editor_layers(s) ? draft.form : -1;
    RValue *out = stock_creator_delete(s, o, ret, argc, fn, args);
    if (form < 0) return out;
    if (!creator_reset_moves(s, form)) send_action(6);
    Layers empty = {0};
    for (int i = 0; i < SECOND_ROWS; ++i) empty.color[i] = 0xffffff;
    save_layers(s, form, &empty);
    for (int kind = 0; kind < ART_COUNT; ++kind) {
        char name[40];
        art_file(name, form, kind, 0);
        int id = open_numbers(s, name, true);
        if (id >= 0) {
            write_number(s, id, 0); write_number(s, id, 0);
            close_numbers(s, id);
        }
    }
    for (unsigned i = 0; i < CACHE_SIZE; ++i) {
        if (!cache[i].in_use || cache[i].form != form) continue;
        for (int kind = 0; kind < ART_COUNT; ++kind) unload_sprite(s, &cache[i].image[kind]);
        cache[i].in_use = false;
    }
    draft.form = -1;
    return out;
}

void creator_button_start(CInstance *s, CInstance *o) {
    extra_rows = 0;
    stock_creator_button_start(s, o);
    extra_rows = 0;
}

static unsigned row_count(void) { return sizeof(appearance_rows) / sizeof(appearance_rows[0]); }

static int object_index(const RValue *value) {
    return (value->kind & KIND_MASK) == VALUE_REF ? value->v32 : (int)rv_num(value);
}

RValue *creator_button_spawn(CInstance *s, CInstance *o, RValue *ret, int argc, RValue **args) {
    if (argc != 3 || !args || !args[0] || !args[1] || !args[2])
        return stock_creator_button(s, o, ret, argc, args);
    RValue y = rv_real(rv_num(args[1]) + extra_rows * 34);
    RValue object = *args[2];
    RValue *pos[] = {args[0], &y, &object};
    int source = object_index(&object);
    RValue *out = stock_creator_button(s, o, ret, 3, pos);
    for (unsigned row = 0; row < row_count(); ++row) {
        if (appearance_rows[row].button != source) continue;
        int new_object = CREATOR_FIRST_ROW + row;
        if ((object.kind & KIND_MASK) == VALUE_REF) object.v32 = new_object;
        else object = rv_real(new_object);
        y.val += 34;
        RValue ignored = rv_undef();
        stock_creator_button(s, o, &ignored, 3, pos);
        rv_free(&ignored);
        ++extra_rows;
    }
    return out;
}

static int row_for(CInstance *s) {
    int row = (int)fight_builtin(s, &g_VAR_object_index) - CREATOR_FIRST_ROW;
    return row >= 0 && (unsigned)row < row_count() ? row : -1;
}

static CInstance *find_button(CInstance *s, int object, int index) {
    RValue result = rv_undef(), args[] = {rv_real(object), rv_real(index)};
    F_InstanceFind(&result, s, s, 2, args);
    CInstance *instance = fight_instance(&result);
    rv_free(&result);
    return instance;
}

static void choose_art_row(CInstance *s) {
    RValue object = rv_real(ART_PARENT), result = rv_undef();
    F_InstanceNumber(&result, s, s, 1, &object);
    int count = (int)rv_num(&result);
    rv_free(&result);
    for (int i = 0; i < count && i < 80; ++i) {
        CInstance *item = find_button(s, ART_PARENT, i);
        if (item) fight_set_bool(item, &g_VAR_selected, item == s);
    }
    fight_set_bool(s, &g_VAR_selected, true);
}

void creator_appearance_row_create(CInstance *s, CInstance *o) {
    int row = row_for(s);
    if (row < 0) return;
    creator_stock_event(appearance_rows[row].create, s, o);
    RValue *title = var_slot_w(s, g_VAR_txt.id);
    rv_free(title);
    YYCreateString(title, appearance_rows[row].title);
}

void creator_appearance_row_press(CInstance *s, CInstance *o) {
    int row = row_for(s);
    if (row < 0 || !fight_builtin(s, &g_VAR_visible) || !editor_layers(s)) return;
    if (row < SECOND_ROWS) creator_stock_event(appearance_rows[row].press, s, o);
    else {
        choose_art_row(s);
        send_action(ART_COMMAND + (row - SECOND_ROWS) * FORM_COUNT + draft.form);
    }
    selected_button = (int)fight_builtin(s, &g_VAR_id);
}

static int selected_row(void) {
    CInstance *chosen = selected_button >= 100000 ? YYGML_FindInstance(selected_button) : 0;
    return chosen && fight_get(chosen, &g_VAR_selected) ? row_for(chosen) : -1;
}

static const YYVAR *layer_var(int row, bool color) {
    return (const YYVAR *)((uintptr_t)&g_VAR_temp_back + layer_offsets[row][color]);
}

typedef struct {
    CInstance *editor, *primary;
    int row;
    bool was_selected;
    double pick, color;
} LayerEdit;

static LayerEdit layer_enter(CInstance *s, int row) {
    LayerEdit edit = {0};
    if (row < 0 || row >= SECOND_ROWS || selected_row() != row) return edit;
    CInstance *editor = editor_layers(s);
    if (!editor || selected_row() != row) return edit;
    edit.editor = editor;
    edit.row = row;
    edit.pick = fight_get(editor, layer_var(row, false));
    edit.color = fight_get(editor, layer_var(row, true));
    edit.primary = find_button(s, appearance_rows[row].button, 0);
    if (edit.primary) {
        edit.was_selected = fight_get(edit.primary, &g_VAR_selected) > 0.5;
        fight_set_bool(edit.primary, &g_VAR_selected, true);
    }
    fight_set(editor, layer_var(row, false), draft.layers.pick[row]);
    fight_set(editor, layer_var(row, true), draft.layers.color[row]);
    return edit;
}

static void layer_leave(const LayerEdit *edit, bool commit) {
    if (!edit->editor) return;
    int row = edit->row;
    const YYVAR *value_var = layer_var(row, false), *color_var = layer_var(row, true);
    if (commit) {
        double pick = fight_get(edit->editor, value_var);
        double color = fight_get(edit->editor, color_var);
        if (pick >= 0 && pick < style_counts[row] && color >= 0 && color <= 0xffffff &&
            (pick != draft.layers.pick[row] || color != draft.layers.color[row])) {
            draft.layers.pick[row] = (int)pick;
            draft.layers.color[row] = (unsigned)color;
            draft.dirty = true;
        }
    }
    fight_set(edit->editor, value_var, edit->pick);
    fight_set(edit->editor, color_var, edit->color);
    if (edit->primary) fight_set_bool(edit->primary, &g_VAR_selected, edit->was_selected);
}

RValue *creator_appearance_palette(CInstance *s, CInstance *o, RValue *ret,
                                   int argc, RValue **args, GML_Script original) {
    LayerEdit edit = layer_enter(s, selected_row());
    RValue *out = original(s, o, ret, argc, args);
    layer_leave(&edit, true);
    return out;
}

static void item_event(CInstance *s, CInstance *o, unsigned event) {
    unsigned object = (unsigned)fight_builtin(s, &g_VAR_object_index);
    if (object >= sizeof(item_rows) || item_rows[object] == 0) return;
    int row = item_rows[object] - 1;
    const AppearanceRow *slot = &appearance_rows[row];
    LayerEdit edit = layer_enter(s, row);
    int code = event == 0 ? slot->draw : (event == 1 ? slot->equip : slot->buy);
    creator_stock_event(code, s, o);
    layer_leave(&edit, event != 0);
}

void creator_appearance_item_draw(CInstance *s, CInstance *o) { item_event(s, o, 0); }
void creator_appearance_item_equip(CInstance *s, CInstance *o) { item_event(s, o, 1); }
void creator_appearance_item_buy(CInstance *s, CInstance *o) { item_event(s, o, 2); }

static void sprite_check(CInstance *s, ArtCache *set, int kind) {
    char name[40];
    ArtSprite *sprite = &set->image[kind];
    art_file(name, set->form, kind, 0);
    int id = open_numbers(s, name, false);
    if (id < 0) return;
    double version = read_number(s, id);
    double frames = read_number(s, id);
    close_numbers(s, id);
    if (version == sprite->revision) return;
    if (version == 0 && frames == 0) {
        unload_sprite(s, sprite);
        return;
    }
    if (!(version >= 1000000000000.0 && version <= 9999999999999.0) ||
        !(frames >= (kind == 0 ? 1 : 2) && frames <= (kind == 0 ? 1 : 12))) return;
    art_file(name, set->form, kind, (uint64_t)version);
    RValue result = rv_undef();
    RValue args[] = {rv_undef(), rv_real(frames), rv_bool(false), rv_bool(false), rv_real(32), rv_real(64)};
    YYCreateString(&args[0], name);
    F_FileExists(&result, s, s, 1, args);
    if (BOOL_RValue(&result)) {
        rv_free(&result);
        F_SpriteAdd(&result, s, s, 6, args);
        int new_id = (result.kind & KIND_MASK) == VALUE_UNDEFINED ? -1 : object_index(&result);
        if (new_id >= 0) {
            unload_sprite(s, sprite);
            *sprite = (ArtSprite){ .id = new_id, .frames = (int)frames, .revision = (uint64_t)version };
        }
    }
    rv_free(&args[0]);
    rv_free(&result);
}

static ArtCache *art_sprites(CInstance *s, int form) {
    ArtCache *set = 0, *oldest = &cache[0];
    ++render_tick;
    for (unsigned i = 0; i < CACHE_SIZE; ++i) {
        ArtCache *entry = &cache[i];
        if (entry->in_use && entry->form == form) { set = entry; break; }
        if (!entry->in_use || (oldest->in_use && entry->touched < oldest->touched)) oldest = entry;
    }
    if (!set) {
        set = oldest;
        if (set->in_use)
            for (int kind = 0; kind < ART_COUNT; ++kind) unload_sprite(s, &set->image[kind]);
        for (int kind = 0; kind < ART_COUNT; ++kind) set->image[kind] = (ArtSprite){.id = -1};
        set->in_use = true;
        set->form = form;
        set->next_check = render_tick;
    }
    set->touched = render_tick;
    if ((int)(render_tick - set->next_check) >= 0) {
        for (int kind = 0; kind < ART_COUNT; ++kind) sprite_check(s, set, kind);
        set->next_check = render_tick + 30;
    }
    return set;
}

void creator_appearance_begin(CInstance *s, bool preview, float stride) {
    scene.layers = 0;
    scene.sprite = -1;
    scene.drawn = false;
    if (online_mode()) return;
    int form;
    if (preview) {
        if (!editor_layers(s)) return;
        form = draft.form;
        scene.layers = &draft.layers;
    } else {
        form = creator_fighter_form(s);
        if (form < 0) return;
        scene.layers = saved_layers(s, form);
    }

    ArtCache *set = art_sprites(s, form);
    ArtSprite *chosen = &set->image[0];
    if (preview && selected_row() == SECOND_ROWS + 1)
        stride = ((render_tick / 6) % 60) / 60.0f;
    if (stride >= 0 && stride < 1 && set->image[1].id >= 0) chosen = &set->image[1];
    scene.sprite = chosen->id;
    scene.frame = chosen == &set->image[1] ? (int)(stride * chosen->frames) : 0;
}

void creator_appearance_end(void) {
    scene.layers = 0;
    scene.sprite = -1;
}

void creator_draw_layer(CInstance *s, int sprite, float image, float x, float y,
                        float xs, float ys, float rotation, int color, float alpha) {
    unsigned tag = (unsigned)(sprite - MIN_LAYER_SPRITE);
    unsigned entry = scene.layers && tag < sizeof(appearance_sprites) / sizeof(appearance_sprites[0])
                     ? appearance_sprites[tag] : 0;
    unsigned layer = entry & 255;
    if (layer == BODY_LAYER && scene.sprite >= 0) {
        if (!scene.drawn) {
            YYGML_draw_sprite_ext(s, scene.sprite, scene.frame, x, y, xs, ys, rotation, 0xffffff, alpha);
            scene.drawn = true;
        }
        return;
    }
    if (!layer || scene.sprite < 0)
        YYGML_draw_sprite_ext(s, sprite, image, x, y, xs, ys, rotation, color, alpha);
    if (layer && layer <= SECOND_ROWS && scene.layers->pick[layer - 1] &&
        scene.layers->pick[layer - 1] < (entry >> 8))
        YYGML_draw_sprite_ext(s, sprite, scene.layers->pick[layer - 1], x, y, xs, ys, rotation,
                             scene.layers->color[layer - 1], alpha);
}
