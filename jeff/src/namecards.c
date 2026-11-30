#include "fight.h"

enum { COCO_FIRST_CARD = 1001, ROSTER_CARDS = 10, STOCK_CARD_MASK = 882 };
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

void draw_roster_card(CInstance *s, CInstance *o) {
    int id = (int)fight_get(s, &g_VAR_charsel_char);
    int index = id == 1011 ? 9 : id - COCO_FIRST_CARD;
    if (id == 1010) index = -1;
    if (index < 0 || index >= ROSTER_CARDS ||
        fight_get(s, &g_VAR_charsel_unlocked) <= 0.5 || load_roster_cards(s) < 0) {
        stock_roster_card(s, o);
        return;
    }
    /* The stock cards are 48 by 77 with a top-left origin and a full tile mask. */
    if (fight_builtin(s, &g_VAR_mask_index) != STOCK_CARD_MASK)
        fight_set_builtin(s, &g_VAR_mask_index, STOCK_CARD_MASK);
    if (index < 2) index = 1 - index;  /* Reality Slicer has the first of Coco's IDs. */
    float x = (float)fight_builtin(s, &g_VAR_x), y = (float)fight_builtin(s, &g_VAR_y);
    YYGML_draw_sprite_ext(s, card_sprite, index, x, y, 1, 1, 0, 0xffffff, 1);
}

__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global stock_roster_card\n"
    "stock_roster_card:\n"
    "    str d8, [sp, #-0x70]!\n"
    "    b stock_roster_card_cont\n"
);
