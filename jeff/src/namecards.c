#include "fight.h"

enum { COCO_FIRST_CARD = 1001, ROSTER_CARDS = 10, STOCK_CARD_MASK = 882 };
enum { CHICKEN_FIRST = 1000, CHICKEN_LAST = 1004, CARD_W = 48, BADGE_AMBER = 0x3cc8ff };
static int card_sprite = -1;
static bool tried_cards;

void stock_roster_card(CInstance *s, CInstance *o);

static int load_roster_cards(CInstance *s) {
    if (tried_cards) return card_sprite;
    tried_cards = true;
    RValue file = rv_undef(), result = rv_undef();
    YYCreateString(&file, "roster_cards.png");
    F_FileExists(&result, s, s, 1, &file);
    if (BOOL_RValue(&result)) {
        rv_free(&result);
        RValue args[] = {file, rv_real(ROSTER_CARDS), rv_bool(false), rv_bool(false), rv_real(0), rv_real(0)};
        F_SpriteAdd(&result, s, s, 6, args);
        unsigned kind = result.kind & KIND_MASK;
        if (kind == VALUE_REF) card_sprite = result.v32;
        else if (kind == VALUE_REAL || kind == VALUE_INT32) card_sprite = (int)rv_num(&result);
    }
    rv_free(&result);
    rv_free(&file);
    return card_sprite;
}

static double get_number(void (*getter)(RValue *, CInstance *, CInstance *, int, RValue *), CInstance *s,
                         RValue *arg, double fallback) {
    RValue r = rv_undef();
    getter(&r, s, s, arg ? 1 : 0, arg);
    unsigned kind = r.kind & KIND_MASK;
    double v = kind == VALUE_REAL || kind == VALUE_INT32 || kind == VALUE_INT64 || kind == VALUE_BOOL ? rv_num(&r) : fallback;
    rv_free(&r);
    return v == v ? v : fallback;
}

/* Online, the chickens' cards say MOD ONLY: they come with the Coco mod, and an opponent without it
 * cannot load one (their game can crash). A dark strip along the card's top edge (the name is in the
 * footer of the card art, or under the card), amber text fitted to it. */
static void mod_only_badge(CInstance *s) {
    static const char text[] = "MOD ONLY";
    float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
    float xs = (float)fight_builtin(s, &g_VAR_image_xscale);
    if (!(xs > 0.25f && xs < 4)) xs = 1;
    float w = CARD_W * xs;
    RValue str = rv_undef();
    YYCreateString(&str, text);
    double tw = get_number(F_StringWidth, s, &str, 40), th = get_number(F_StringHeight, s, &str, 10);
    rv_free(&str);
    if (!(tw > 1 && tw < 4000)) tw = 40;
    if (!(th > 1 && th < 400)) th = 10;
    float scale = (float)((w - 6) / tw);
    if (scale > 1) scale = 1;
    float strip = (float)th * scale + 3;
    double colour = get_number(F_DrawGetColor, s, 0, 0xffffff), alpha = get_number(F_DrawGetAlpha, s, 0, 1);
    YYGML_draw_set_colour(0);
    YYGML_draw_set_alpha(0.72f);
    YYGML_draw_rectangle(x + 1, y + 1, x + w - 2, y + 1 + strip, false);
    YYGML_draw_set_alpha(1);
    YYGML_draw_set_halign(0);                         /* fa_left, as the stock card draw leaves it */
    YYGML_draw_text_transformed_color(x + (w - (float)tw * scale) / 2, y + 2.5f, text, scale, scale, 0,
                                      BADGE_AMBER, BADGE_AMBER, BADGE_AMBER, BADGE_AMBER, 1);
    YYGML_draw_set_colour((int)colour);
    YYGML_draw_set_alpha((float)alpha);
}

void draw_roster_card(CInstance *s, CInstance *o) {
    /* o_menu_charsel_control's Create makes each card with charsel_char = the fighter's OBJECT and
       charsel_id = its roster ID (global.charord[i]); the roster ID is what picks the card art. */
    int id = (int)fight_get(s, &g_VAR_charsel_id);
    bool chicken_online = id >= CHICKEN_FIRST && id <= CHICKEN_LAST && online_mode();
    int index = id == 1011 ? 9 : id - COCO_FIRST_CARD;
    if (id == 1010) index = -1;
    if (index < 0 || index >= ROSTER_CARDS ||
        fight_get(s, &g_VAR_charsel_unlocked) <= 0.5 || load_roster_cards(s) < 0) {
        stock_roster_card(s, o);
        if (chicken_online) mod_only_badge(s);
        return;
    }
    /* The stock cards are 48 by 77 with a top-left origin and a full tile mask. */
    if (fight_builtin(s, &g_VAR_mask_index) != STOCK_CARD_MASK)
        fight_set_builtin(s, &g_VAR_mask_index, STOCK_CARD_MASK);
    if (index < 2) index = 1 - index;  /* Reality Slicer has the first of Coco's IDs. */
    float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
    YYGML_draw_sprite_ext(s, card_sprite, index, x, y, 1, 1, 0, 0xffffff, 1);
    if (chicken_online) mod_only_badge(s);
}

__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global stock_roster_card\n"
    "stock_roster_card:\n"
    "    str d8, [sp, #-0x70]!\n"
    "    b stock_roster_card_cont\n"
);
