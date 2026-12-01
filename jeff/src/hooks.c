/*
 * Integration hooks: how Jeff and Black Holing Scyther get into the game.
 *
 *  1. InitLLVM (YYC startup): the Coco mod already appends its 36 event functions (table grows
 *     0xe41 -> 0xe65). We run after it and append Jeff's event functions at 0xe65.. and Scyther's
 *     at 0xe6d.. and Grey's at 0xe76.., which is what the o_jeff / o_scyther / o_grey objects we add
 *     to game.droid point at.
 *  2. scr_menu_get_char(id): 1005 = Jeff, 1006 = Scyther, 1007 = Grey (name, title, object, face...).
 *  3. character-select list: after the mod rebuilds global.charord we make sure both are in it and
 *     owned. Offline modes only: in online/LAN character select (global.game_gm == 2) they are left
 *     out and a leftover pick is cleared, because the other player's game doesn't have them.
 */
#include "fight.h"
#include "jeff_assets.h"

#define JEFF_CHAR_ID 1005
#define OBJ_JEFF 685
#define SCY_CHAR_ID 1006
#define OBJ_SCYTHER 686
#define GREY_CHAR_ID 1007
#define ZOMBIE_CHAR_ID 1008
#define TOXIC_CHAR_ID 1009
#define EMERALD_BOT_CHAR_ID 1011
#define OBJ_GREY 687
#define SPR_SHOP_BACK_HERO 766
#define MOD_FUNC_COUNT 0xe65        /* table size after the Coco mod's own hook */

typedef struct { const char *name; void *func; void *gscript; } YYCodeFunc;   /* 24 bytes */

/* existing mod functions (absolute addresses, see jeff.ld) */
void mod_initllvm_hook(void *vars);
RValue *mod_get_char_hook(CInstance *s, CInstance *o, RValue *ret, int argc, RValue **args);
void mod_charsel_ext(CInstance *s);

/* Jeff's events (jeff.c) */
void gml_Object_o_jeff_Create_0(CInstance *, CInstance *);
void gml_Object_o_jeff_Step_0(CInstance *, CInstance *);
void gml_Object_o_jeff_Draw_0(CInstance *, CInstance *);
void gml_Object_o_jeff_Draw_64(CInstance *, CInstance *);
void gml_Object_o_jeff_Destroy_0(CInstance *, CInstance *);
void gml_Object_o_jeff_Alarm_0(CInstance *, CInstance *);
void gml_Object_o_jeff_Alarm_2(CInstance *, CInstance *);
void gml_Object_o_jeff_Alarm_3(CInstance *, CInstance *);
void jeff_load_assets(CInstance *s);
extern int g_jeff_spr[A_COUNT];

/* Scyther's events (scyther.c) */
void gml_Object_o_scyther_Create_0(CInstance *, CInstance *);
void gml_Object_o_scyther_Step_0(CInstance *, CInstance *);
void gml_Object_o_scyther_Draw_0(CInstance *, CInstance *);
void gml_Object_o_scyther_Draw_64(CInstance *, CInstance *);
void gml_Object_o_scyther_Draw_72(CInstance *, CInstance *);
void gml_Object_o_scyther_Destroy_0(CInstance *, CInstance *);
void gml_Object_o_scyther_Alarm_0(CInstance *, CInstance *);
void gml_Object_o_scyther_Alarm_2(CInstance *, CInstance *);
void gml_Object_o_scyther_Alarm_3(CInstance *, CInstance *);
void scyther_load_assets(CInstance *s);
extern int g_scy_spr[];
#define SCY_FACE_INDEX scyther_face_index()
int scyther_face_index(void);

/* Grey's events (grey.c) */
void gml_Object_o_grey_Create_0(CInstance *, CInstance *);
void gml_Object_o_grey_Step_0(CInstance *, CInstance *);
void gml_Object_o_grey_Draw_0(CInstance *, CInstance *);
void gml_Object_o_grey_Draw_64(CInstance *, CInstance *);
void gml_Object_o_grey_Draw_72(CInstance *, CInstance *);
void gml_Object_o_grey_Destroy_0(CInstance *, CInstance *);
void gml_Object_o_grey_Alarm_0(CInstance *, CInstance *);
void gml_Object_o_grey_Alarm_2(CInstance *, CInstance *);
void gml_Object_o_grey_Alarm_3(CInstance *, CInstance *);
void cust_step(CInstance *, CInstance *);       /* o_plr_custom (the game's custom characters): the bow */
void cust_draw(CInstance *, CInstance *);
void cust_draw_gui(CInstance *, CInstance *);
void cust_destroy(CInstance *, CInstance *);
void grey_load_assets(CInstance *s);
int grey_face_sprite(void);

void zombie_create(CInstance *, CInstance *);
void zombie_step(CInstance *, CInstance *);
void zombie_draw(CInstance *, CInstance *);
void zombie_face(CInstance *, CInstance *);
void zombie_attack(CInstance *, CInstance *);
void zombie_finish_attack(CInstance *, CInstance *);

/* Emerald Bot Mk-II (emerald.c) */
void emerald_create(CInstance *, CInstance *);
void emerald_step(CInstance *, CInstance *);
void emerald_draw(CInstance *, CInstance *);
void emerald_gui(CInstance *, CInstance *);
void emerald_face(CInstance *, CInstance *);
void emerald_alarm2(CInstance *, CInstance *);
void emerald_alarm3(CInstance *, CInstance *);
void emerald_destroy(CInstance *, CInstance *);
int emerald_bot_face(CInstance *);


void creator_appearance_row_create(CInstance *, CInstance *);
void creator_appearance_row_press(CInstance *, CInstance *);
void creator_appearance_item_equip(CInstance *, CInstance *);
void creator_appearance_item_buy(CInstance *, CInstance *);
void creator_appearance_item_draw(CInstance *, CInstance *);

void blood_draw(CInstance *, CInstance *);
void impact_gui(CInstance *, CInstance *);

static YYCodeFunc g_funcs[MOD_FUNC_COUNT + 51];

void creator_stock_event(int code, CInstance *s, CInstance *o) {
    if (code >= 0 && code < MOD_FUNC_COUNT && g_funcs[code].func)
        ((GML_Event)g_funcs[code].func)(s, o);
}
int g_jeff_func_base = -1;     /* 0xe65 when everything went as planned (for debugging) */

static void add(int *n, const char *name, void *fn) {
    g_funcs[*n].name = name;
    g_funcs[*n].func = fn;
    g_funcs[*n].gscript = 0;
    (*n)++;
}

/* order == CodeId order used by build/droidpatch.py (0xe65 + index) */
void jeff_initllvm(char *vars) {
    mod_initllvm_hook(vars);
    int n = *(int *)(vars + 0x14);
    YYCodeFunc *old = *(YYCodeFunc **)(vars + 0x28);
    if (n != MOD_FUNC_COUNT || !old) return;           /* unexpected: leave the game untouched */
    for (int i = 0; i < n; i++) g_funcs[i] = old[i];
    g_jeff_func_base = n;
    add(&n, "gml_Object_o_jeff_Create_0", (void *)gml_Object_o_jeff_Create_0);       /* 0xe65 */
    add(&n, "gml_Object_o_jeff_Step_0", (void *)gml_Object_o_jeff_Step_0);           /* 0xe66 */
    add(&n, "gml_Object_o_jeff_Draw_0", (void *)gml_Object_o_jeff_Draw_0);           /* 0xe67 */
    add(&n, "gml_Object_o_jeff_Draw_64", (void *)gml_Object_o_jeff_Draw_64);         /* 0xe68 */
    add(&n, "gml_Object_o_jeff_Destroy_0", (void *)gml_Object_o_jeff_Destroy_0);     /* 0xe69 */
    add(&n, "gml_Object_o_jeff_Alarm_0", (void *)gml_Object_o_jeff_Alarm_0);         /* 0xe6a */
    add(&n, "gml_Object_o_jeff_Alarm_2", (void *)gml_Object_o_jeff_Alarm_2);         /* 0xe6b */
    add(&n, "gml_Object_o_jeff_Alarm_3", (void *)gml_Object_o_jeff_Alarm_3);         /* 0xe6c */
    add(&n, "gml_Object_o_scyther_Create_0", (void *)gml_Object_o_scyther_Create_0); /* 0xe6d */
    add(&n, "gml_Object_o_scyther_Step_0", (void *)gml_Object_o_scyther_Step_0);     /* 0xe6e */
    add(&n, "gml_Object_o_scyther_Draw_0", (void *)gml_Object_o_scyther_Draw_0);     /* 0xe6f */
    add(&n, "gml_Object_o_scyther_Draw_64", (void *)gml_Object_o_scyther_Draw_64);   /* 0xe70 */
    add(&n, "gml_Object_o_scyther_Draw_72", (void *)gml_Object_o_scyther_Draw_72);   /* 0xe71 */
    add(&n, "gml_Object_o_scyther_Destroy_0", (void *)gml_Object_o_scyther_Destroy_0); /* 0xe72 */
    add(&n, "gml_Object_o_scyther_Alarm_0", (void *)gml_Object_o_scyther_Alarm_0);   /* 0xe73 */
    add(&n, "gml_Object_o_scyther_Alarm_2", (void *)gml_Object_o_scyther_Alarm_2);   /* 0xe74 */
    add(&n, "gml_Object_o_scyther_Alarm_3", (void *)gml_Object_o_scyther_Alarm_3);   /* 0xe75 */
    add(&n, "gml_Object_o_grey_Create_0", (void *)gml_Object_o_grey_Create_0);       /* 0xe76 */
    add(&n, "gml_Object_o_grey_Step_0", (void *)gml_Object_o_grey_Step_0);           /* 0xe77 */
    add(&n, "gml_Object_o_grey_Draw_0", (void *)gml_Object_o_grey_Draw_0);           /* 0xe78 */
    add(&n, "gml_Object_o_grey_Draw_64", (void *)gml_Object_o_grey_Draw_64);         /* 0xe79 */
    add(&n, "gml_Object_o_grey_Destroy_0", (void *)gml_Object_o_grey_Destroy_0);     /* 0xe7a */
    add(&n, "gml_Object_o_grey_Alarm_0", (void *)gml_Object_o_grey_Alarm_0);         /* 0xe7b */
    add(&n, "gml_Object_o_grey_Alarm_2", (void *)gml_Object_o_grey_Alarm_2);         /* 0xe7c */
    add(&n, "gml_Object_o_grey_Alarm_3", (void *)gml_Object_o_grey_Alarm_3);         /* 0xe7d */
    add(&n, "gml_Object_o_grey_Draw_72", (void *)gml_Object_o_grey_Draw_72);         /* 0xe7e */
    add(&n, "gml_Object_o_plr_custom_Step_mod", (void *)cust_step);                   /* 0xe7f */
    add(&n, "gml_Object_o_plr_custom_Draw_mod", (void *)cust_draw);                   /* 0xe80 */
    add(&n, "gml_Object_o_plr_custom_Draw_64_mod", (void *)cust_draw_gui);            /* 0xe81 */
    add(&n, "gml_Object_o_player_zombie_Create_0", (void *)zombie_create);              /* 0xe82 */
    add(&n, "gml_Object_o_player_zombie_Step_0", (void *)zombie_step);                  /* 0xe83 */
    add(&n, "gml_Object_o_player_zombie_Draw_0", (void *)zombie_draw);                  /* 0xe84 */
    add(&n, "gml_Object_o_player_zombie_Alarm_0", (void *)zombie_face);                 /* 0xe85 */
    add(&n, "gml_Object_o_player_zombie_Alarm_3", (void *)zombie_attack);               /* 0xe86 */
    add(&n, "gml_Object_o_player_zombie_Alarm_2", (void *)zombie_finish_attack);        /* 0xe87 */
    add(&n, "gml_Object_o_plr_custom_Destroy_mod", (void *)cust_destroy);           /* 0xe88 */
    add(&n, "gml_Object_o_creator_layer_Create_0", (void *)creator_appearance_row_create);    /* 0xe89 */
    add(&n, "gml_Object_o_creator_layer_Mouse_7", (void *)creator_appearance_row_press);     /* 0xe8a */
    add(&n, "gml_Object_o_creator_item_Mouse_7", (void *)creator_appearance_item_equip);     /* 0xe8b */
    add(&n, "gml_Object_o_creator_item_Mouse_4", (void *)creator_appearance_item_buy);       /* 0xe8c */
    add(&n, "gml_Object_o_creator_item_Draw_0", (void *)creator_appearance_item_draw);       /* 0xe8d */
    add(&n, "gml_Object_o_control_game_Draw_73", (void *)blood_draw);                       /* 0xe8e */
    add(&n, "gml_Object_o_control_game_Draw_75", (void *)impact_gui);                       /* 0xe8f */
    add(&n, "gml_Object_o_emerald_bot_Create_0", (void *)emerald_create);                   /* 0xe90 */
    add(&n, "gml_Object_o_emerald_bot_Step_0", (void *)emerald_step);                       /* 0xe91 */
    add(&n, "gml_Object_o_emerald_bot_Draw_0", (void *)emerald_draw);                       /* 0xe92 */
    add(&n, "gml_Object_o_emerald_bot_Draw_64", (void *)emerald_gui);                       /* 0xe93 */
    add(&n, "gml_Object_o_emerald_bot_Alarm_0", (void *)emerald_face);                      /* 0xe94 */
    add(&n, "gml_Object_o_emerald_bot_Alarm_2", (void *)emerald_alarm2);                    /* 0xe95 */
    add(&n, "gml_Object_o_emerald_bot_Alarm_3", (void *)emerald_alarm3);                    /* 0xe96 */
    add(&n, "gml_Object_o_emerald_bot_Destroy_0", (void *)emerald_destroy);                 /* 0xe97 */
    *(YYCodeFunc **)(vars + 0x28) = g_funcs;
    *(int *)(vars + 0x14) = n;
}

/* ---- scr_menu_get_char ---------------------------------------------------------------- */
static void put_num(CInstance *s, YYVAR *v, double d) { RValue *r = var_slot_w(s, v->id); rv_free(r); *r = rv_real(d); }
static void put_bool(CInstance *s, YYVAR *v, bool b) { RValue *r = var_slot_w(s, v->id); rv_free(r); *r = rv_bool(b); }
static void put_str(CInstance *s, YYVAR *v, const char *str) { RValue *r = var_slot_w(s, v->id); rv_free(r); YYCreateString(r, str); }

static void put_char(CInstance *s, const char *name, const char *title, int obj, int face,
                     int hp, int dmg, int spd, int pwr, int combat) {
    put_str(s, &g_VAR_char_name, name);
    put_str(s, &g_VAR_char_title, title);
    put_num(s, &g_VAR_char_obj, obj);
    put_num(s, &g_VAR_char_face, face);
    put_num(s, &g_VAR_char_shop_back, SPR_SHOP_BACK_HERO);
    put_bool(s, &g_VAR_char_unlocked, true);
    put_bool(s, &g_VAR_char_bought, true);
    put_num(s, &g_VAR_char_stats_hp, hp);
    put_num(s, &g_VAR_char_stats_dmg, dmg);
    put_num(s, &g_VAR_char_stats_speed, spd);
    put_num(s, &g_VAR_char_stats_pwr, pwr);
    put_num(s, &g_VAR_char_stats_combat, combat);
    put_num(s, &g_VAR_char_shop_price, 0);
    put_num(s, &g_VAR_char_shop_level, 0);
    put_num(s, &g_VAR_char_shop_needchar, -1);
    put_num(s, &g_VAR_char_shop_cond, 0);
    put_num(s, &g_VAR_char_shop_chall, 0);
    put_num(s, &g_VAR_char_price, 0);
}

RValue *jeff_get_char(CInstance *s, CInstance *o, RValue *ret, int argc, RValue **args) {
    int id = (argc >= 1 && args && args[0]) ? (int)rv_num(args[0]) : -1;
    if (s && id == JEFF_CHAR_ID) {
        jeff_load_assets(s);
        put_char(s, "Jeff", "The Bone Breaker", OBJ_JEFF, g_jeff_spr[A_FACE], 2300, 46, 12, 70, 88);
        if (ret) { rv_free(ret); *ret = rv_undef(); }
        return ret;
    }
    if (s && id == SCY_CHAR_ID) {
        scyther_load_assets(s);
        put_char(s, "Black Holing Scyther", "Reaper of Realities", OBJ_SCYTHER, g_scy_spr[SCY_FACE_INDEX], 2250, 48, 13, 86, 94);
        if (ret) { rv_free(ret); *ret = rv_undef(); }
        return ret;
    }
    if (s && id == GREY_CHAR_ID) {
        grey_load_assets(s);
        put_char(s, "Grey", "The Glitch", OBJ_GREY, grey_face_sprite(), 2200, 47, 14, 90, 99);
        if (ret) { rv_free(ret); *ret = rv_undef(); }
        return ret;
    }
    if (s && !online_mode() && id == EMERALD_BOT_CHAR_ID) {
        put_char(s, "Emerald Bot", "Jade Sentinel Mk-III", OBJ_EMERALD_BOT, emerald_bot_face(s),
                 3400, 64, 14, 99, 97);
        if (ret) { rv_free(ret); *ret = rv_undef(); }
        return ret;
    }
    if (s && !online_mode() && (id == ZOMBIE_CHAR_ID || id == TOXIC_CHAR_ID)) {
        if (id == TOXIC_CHAR_ID)
            put_char(s, "Toxic Zombie", "Poison Aura", OBJ_TOXIC_ZOMBIE, 2304, 1850, 38, 8, 28, 58);
        else
            put_char(s, "Zombie", "The Shambler", OBJ_ZOMBIE, 2294, 2100, 43, 9, 19, 63);
        if (ret) { rv_free(ret); *ret = rv_undef(); }
        return ret;
    }
    return mod_get_char_hook(s, o, ret, argc, args);
}

/* ---- character select list ------------------------------------------------------------- */
static double gget_i(YYVAR *v, int idx) {
    RValue g = rv_inst(g_pGlobal), r = rv_undef();
    YYGML_Variable_GetValue(&g, v->id, idx, &r, false, false);
    double d = rv_num(&r);
    rv_free(&r);
    return d;
}
static void gset_i(YYVAR *v, int idx, double d) {
    RValue g = rv_inst(g_pGlobal), r = rv_real(d);
    YYGML_Variable_SetValue(&g, v->id, idx, &r);
}

static void charsel_add(int char_id) {
    if (!g_pGlobal) return;
    RValue *ord = var_slot_r(g_pGlobal, g_VAR_charord.id);
    RValue *num = var_slot_r(g_pGlobal, g_VAR_chars_num.id);
    if (!ord || !num || (ord->kind & KIND_MASK) != VALUE_ARRAY) return;
    int n = (int)rv_num(num);
    if (n < 0 || n > 500) return;
    int found = 0;
    for (int i = 1; i <= n; i++)
        if ((int)gget_i(&g_VAR_charord, i) == char_id) { found = 1; break; }
    if (!found) {
        for (int i = n; i >= 1; i--) gset_i(&g_VAR_charord, i + 1, gget_i(&g_VAR_charord, i));
        gset_i(&g_VAR_charord, 1, char_id);
        RValue *w = var_slot_w(g_pGlobal, g_VAR_chars_num.id);
        rv_free(w);
        *w = rv_real(n + 1);
    }
    RValue *ch = var_slot_r(g_pGlobal, g_VAR_char.id);
    if (ch && (ch->kind & KIND_MASK) == VALUE_ARRAY) gset_i(&g_VAR_char, char_id, 1);
}

#define GM_ONLINE 2              /* global.game_gm set by the main menu's Online button (LAN is under it) */
#define ONLINE_SLOTS 2           /* online is 1v1: game_plrchar[1] = this player, [2] = the opponent */

#define OBJ_CONTROL_ONLINE 36      /* the online match's rollback controller: exists only in online matches */

/* Online = the Online menu's mode (global.game_gm == 2), or an online match running whatever the mode
   says: the rollback controller exists. The second check is a safety net, so the cheats, the added
   fighters' extras and the weapon cinematics can never be active in an online match.
   (instance_number(obj) only touches self/other for -1 / -2, so no instance is needed here.) */
int online_mode(void) {
    RValue *gm = g_pGlobal ? var_slot_r(g_pGlobal, g_VAR_game_gm.id) : 0;
    if (gm && (int)rv_num(gm) == GM_ONLINE) return 1;
    if (!g_pGlobal) return 0;
    RValue n = rv_undef(), a = rv_real(OBJ_CONTROL_ONLINE);
    F_InstanceNumber(&n, 0, 0, 1, &a);
    int c = (int)rv_num(&n);
    rv_free(&n);
    return c > 0;
}

/* A pick of one of our fighters left over from an offline match must not be carried into an online
   match. -1 is "nothing picked", the same value the Coco mod uses to clear an unavailable character. */
static void clear_mod_picks(void) {
    RValue *pc = var_slot_r(g_pGlobal, g_VAR_game_plrchar.id);
    if (!pc || (pc->kind & KIND_MASK) != VALUE_ARRAY) return;
    for (int i = 1; i <= ONLINE_SLOTS; i++) {
        int obj = (int)gget_i(&g_VAR_game_plrchar, i);
        if (obj >= OBJ_JEFF && obj <= OBJ_EMERALD_BOT) gset_i(&g_VAR_game_plrchar, i, -1);
    }
}

/* global.charord lasts the whole session: a local character select puts our fighters in it (charsel_add)
   and nothing took them out again, so an online select opened after a local one listed them - and the
   game knows only Jeff, Scyther and Grey online, so the zombies' and Emerald Bot's cards showed the
   previous card's data (Grey). Online, every ID of ours (1005..1011, the retired 1010 included) is
   taken back out before the cards are made. */
static void charsel_remove_ours(void) {
    RValue *ord = var_slot_r(g_pGlobal, g_VAR_charord.id);
    RValue *num = var_slot_r(g_pGlobal, g_VAR_chars_num.id);
    if (!ord || !num || (ord->kind & KIND_MASK) != VALUE_ARRAY) return;
    int n = (int)rv_num(num);
    if (n < 0 || n > 500) return;
    int kept = 0;
    for (int i = 1; i <= n; i++) {
        double v = gget_i(&g_VAR_charord, i);
        if (v >= JEFF_CHAR_ID && v <= EMERALD_BOT_CHAR_ID) continue;
        if (++kept != i) gset_i(&g_VAR_charord, kept, v);
    }
    if (kept != n) {
        RValue *w = var_slot_w(g_pGlobal, g_VAR_chars_num.id);
        rv_free(w);
        *w = rv_real(kept);
    }
}

/* replaces the two `bl mod_charsel_ext` calls inside the mod's charsel Create hook (the first one runs
   before the stock Create makes the cards from global.charord) */
void jeff_charsel_ext(CInstance *s) {
    mod_charsel_ext(s);
    if (!g_pGlobal) return;
    if (online_mode()) { charsel_remove_ours(); clear_mod_picks(); return; }
    charsel_add(EMERALD_BOT_CHAR_ID);
    charsel_add(TOXIC_CHAR_ID);
    charsel_add(ZOMBIE_CHAR_ID);
    charsel_add(GREY_CHAR_ID);               /* each insert goes to the front: Jeff, Scyther, Grey, ... */
    charsel_add(SCY_CHAR_ID);
    charsel_add(JEFF_CHAR_ID);
}

/* ---------------------------------------------------------------------------------------------
 * Cheats: the fight cheats work in local fights only; the unlock / progression ones online too (v25).
 *
 * The Coco build's Cheats dialog (Java, com.coco.transfer.ModSettings) has nine switches: Infinite
 * Mana, No Skill Cooldown, Chicken Characters, Infinite Money, Everything Unlocked, Infinite XP,
 * Infinite HP & One-Tap KO, Absolute Immunity, Infinite Dash & Jump. They are bits 0..8 of one word
 * in the mod's data (0x3060000, default 0x1f), written only by the JNI method
 * TransferBridge.nativeSetCheats and read by every cheat in the mod's native code.
 *
 * We keep the player's choice ourselves. While in online / LAN play (global.game_gm == 2) the word
 * the game reads keeps only the switches that never touch a fight: Chicken Characters (bit 2),
 * Infinite Money (3), Everything Unlocked (4) and Infinite XP (5). The Coco code reads bit 2 only for
 * the select list and the chickens' unlocked flags (an opponent without the mod can crash on a chicken,
 * which is why their cards say MOD ONLY online - namecards.c); bits 3-5 only in the save writer for
 * player_money / player_level (0x3001a00), the shop / stats / items-unlocked menus (0x30025b0-0x3002970),
 * the owned check of the shop and Creator items (0x3043460), the adventure title (0x3043800) and
 * scr_menu_get_char's unlocked flags (0x3044a70). Online is rollback netcode - each phone runs the whole
 * fight from both players' inputs - so these change nothing the two phones compute. The fight switches
 * (mana, cooldown, HP / one-tap KO, immunity, dash & jump, and our Instant Powers) stay 0 online: they
 * would be cheating against real players, and one phone applying them makes the two phones disagree.
 * In short:
 *  - nativeSetCheats (0x3055e50) branches to jeff_cheats_set. It runs on the Android UI thread, so
 *    it touches no game state: it stores the choice and applies it unless the game thread last saw
 *    online mode;
 *  - every frame, before the game runs it, RunnerJNILib.Process (0xaeb6a4) goes through
 *    jeff_process_hook, which re-applies the choice for the current mode (jeff_frame);
 *  - the pause menu's Cheats button is not drawn while online (jeff_cheat_button_pause). The one in
 *    the settings menu stays: switches flipped there apply in local fights.
 * ------------------------------------------------------------------------------------------- */
#define CHEAT_BITS 0x1ffu                    /* the nine switches (nativeSetCheats masks the same) */
#define ONLINE_SWITCHES 0x3cu                /* Chicken Characters, Infinite Money, Everything Unlocked, Infinite XP:
                                                menus, the shop and the save - never the fight */
#define COCO_CHEATS_DEFAULT 0x1fu            /* the word's value in the Coco build (checked by elfpatch) */
extern unsigned coco_cheat_word;             /* jeff.ld: the mod's cheat word */
static unsigned g_cheats_user = COCO_CHEATS_DEFAULT;   /* what the player picked */
int g_cheats_online;                         /* online as last seen by the game thread (read by the shim below) */

bool local_cheat_enabled(unsigned bit) {
    return !online_mode() && (__atomic_load_n(&coco_cheat_word, __ATOMIC_ACQUIRE) & bit) != 0;
}

/* the switch as the player set it, online included (online_rules.c's shared Infinite Mana asks) */
bool user_cheat_choice(unsigned bit) {
    return (__atomic_load_n(&g_cheats_user, __ATOMIC_ACQUIRE) & bit) != 0;
}

/* The Cheats panel's own switches after the nine Coco ones: Blood (bit 9) and Impact Frames (bit 10),
   sent set when switched OFF (ModSettings.OFF_BITS), so they are on by default. They never reach the
   Coco word (its code knows bits 0..8 only); local fights only, like everything they drive. */
#define FX_BITS (FX_BLOOD_OFF | FX_IMPACT_OFF)
static unsigned g_fx_off;
bool local_fx_enabled(unsigned off_bit) {
    return !online_mode() && (__atomic_load_n(&g_fx_off, __ATOMIC_ACQUIRE) & off_bit) == 0;
}

/* The mod's own cheats after those: Instant Powers (bit 11) and Mana Regen (bit 12), set when switched
   ON (off by default). Like the Coco fight cheats they do nothing online (combat.c also checks for a
   local fight). */
#define MOD_CHEAT_BITS (MOD_CHEAT_INSTANT_POWERS | MOD_CHEAT_MANA_REGEN)
static unsigned g_mod_cheats;
bool local_mod_cheat(unsigned bit) {
    return !online_mode() && (__atomic_load_n(&g_mod_cheats, __ATOMIC_ACQUIRE) & bit) != 0;
}

static void cheats_put(unsigned v) { __atomic_store_n(&coco_cheat_word, v, __ATOMIC_RELEASE); }

/* JNI: void TransferBridge.nativeSetCheats(int) - the dialog's switches */
void jeff_cheats_set(void *env, void *cls, int mask) {
    (void)env; (void)cls;
    __atomic_store_n(&g_fx_off, (unsigned)mask & FX_BITS, __ATOMIC_RELEASE);
    __atomic_store_n(&g_mod_cheats, (unsigned)mask & MOD_CHEAT_BITS, __ATOMIC_RELEASE);
    unsigned m = (unsigned)mask & CHEAT_BITS;
    __atomic_store_n(&g_cheats_user, m, __ATOMIC_RELEASE);
    cheats_put(__atomic_load_n(&g_cheats_online, __ATOMIC_ACQUIRE) ? (m & ONLINE_SWITCHES) : m);
}

/* once a frame, on the game thread, before the frame's events run */
unsigned g_mod_frames;                       /* frames, one per RunnerJNILib.Process (impact.c's clock) */
void jeff_frame(void) {
    g_mod_frames++;
    int on = online_mode();
    __atomic_store_n(&g_cheats_online, on, __ATOMIC_RELEASE);
    unsigned user = __atomic_load_n(&g_cheats_user, __ATOMIC_ACQUIRE);
    cheats_put(on ? (user & ONLINE_SWITCHES) : user);
    online_rules_frame();
}

/* RunnerJNILib.Process entry: its first instruction (str d10, [sp, #-0x80]!) is replaced by a branch
   here. Keep every argument register, run jeff_frame, then do that instruction and carry on. */
__asm__(
    "    .text\n"
    "    .global jeff_process_hook\n"
    "    .type jeff_process_hook, %function\n"
    "    .p2align 2\n"
    "jeff_process_hook:\n"
    "    stp x29, x30, [sp, #-0xa0]!\n"
    "    mov x29, sp\n"
    "    stp x0, x1, [sp, #0x10]\n"
    "    stp x2, x3, [sp, #0x20]\n"
    "    stp x4, x5, [sp, #0x30]\n"
    "    stp x6, x7, [sp, #0x40]\n"
    "    stp d0, d1, [sp, #0x50]\n"
    "    stp d2, d3, [sp, #0x60]\n"
    "    stp d4, d5, [sp, #0x70]\n"
    "    stp d6, d7, [sp, #0x80]\n"
    "    str x8, [sp, #0x90]\n"
    "    bl jeff_frame\n"
    "    ldr x8, [sp, #0x90]\n"
    "    ldp d6, d7, [sp, #0x80]\n"
    "    ldp d4, d5, [sp, #0x70]\n"
    "    ldp d2, d3, [sp, #0x60]\n"
    "    ldp d0, d1, [sp, #0x50]\n"
    "    ldp x6, x7, [sp, #0x40]\n"
    "    ldp x4, x5, [sp, #0x30]\n"
    "    ldp x2, x3, [sp, #0x20]\n"
    "    ldp x0, x1, [sp, #0x10]\n"
    "    ldp x29, x30, [sp], #0xa0\n"
    "    str d10, [sp, #-0x80]!\n"          /* the instruction the branch replaced */
    "    b runner_process_cont\n"           /* Process + 4 */
    "    .size jeff_process_hook, .-jeff_process_hook\n"
    "\n"
    /* the pause menu's Cheats button (a call to the mod's button routine): skipped while online.
       Only x16 (a call-scratch register) is used, so the button's arguments pass through untouched. */
    "    .global jeff_cheat_button_pause\n"
    "    .type jeff_cheat_button_pause, %function\n"
    "    .p2align 2\n"
    "jeff_cheat_button_pause:\n"
    "    adrp x16, g_cheats_online\n"
    "    ldr w16, [x16, :lo12:g_cheats_online]\n"
    "    cbnz w16, 1f\n"
    "    b coco_cheat_button\n"
    "1:  ret\n"
    "    .size jeff_cheat_button_pause, .-jeff_cheat_button_pause\n"
);
