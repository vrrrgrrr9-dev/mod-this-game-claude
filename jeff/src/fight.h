#pragma once
#include "yyc.h"

enum {
    OBJ_PARENT_FIGHTER = 420,
    OBJ_PARENT_SKILL = 428,
    OBJ_CUSTOM_FIGHTER = 491,
    OBJ_ZOMBIE = 688,
    OBJ_TOXIC_ZOMBIE = 689,
    OBJ_EMERALD_BOT = 690,
};

enum {
    CHEAT_INFINITE_MANA = 1u << 0,
    CHEAT_INFINITE_HP = 1u << 6,
    CHEAT_IMMUNITY = 1u << 7,
};

int online_mode(void);
bool local_cheat_enabled(unsigned bit);
enum { FX_BLOOD_OFF = 1u << 9, FX_IMPACT_OFF = 1u << 10 };   /* Cheats panel: set = switched off */
bool local_fx_enabled(unsigned off_bit);                     /* local fight and that switch on */
enum { MOD_CHEAT_INSTANT_POWERS = 1u << 11, MOD_CHEAT_MANA_REGEN = 1u << 12 };   /* Cheats panel: set = switched on */
bool local_mod_cheat(unsigned bit);                          /* not online and that switch on */
float fight_delta(void);                   /* combat.c: global.deltatime (1 a frame at 60 fps, 2 at 30), clamped */
void online_rules_frame(void);             /* online_rules.c: once a frame - the shared Infinite Mana talk */
bool shared_mana_now(void);                /* online_rules.c: agreed with the other phone and this tick is past the start */
void online_rules_gui(CInstance *s);       /* online_rules.c: the notice when it starts */
bool impossible_poo(void);                 /* impossible.c: the chosen CPU difficulty is Impossible poo */
double impossible_damage_scale(CInstance *victim);   /* impossible.c: the hit in progress, x1 unless it applies */
bool instant_powers(CInstance *fighter);   /* combat.c: Instant Powers is on for this fighter (its local player, a local fight) */
void instant_powers_step(CInstance *fighter, CInstance *controller);   /* combat.c: stock and Creator fighters */
CInstance *fight_instance(const RValue *value);
CInstance *fight_parent(CInstance *fighter);
bool fight_local_human(CInstance *controller);
bool fight_local_active(void);
void fight_set(CInstance *instance, const YYVAR *var, double number);
void fight_set_bool(CInstance *instance, const YYVAR *var, bool value);
double fight_get(CInstance *instance, const YYVAR *var);
double fight_builtin(CInstance *instance, const YYVAR *var);
void fight_set_builtin(CInstance *instance, const YYVAR *var, double number);
int fight_local_feedback(CInstance *controller);
void blood_hit(const RValue *victim_ref, double damage);      /* blood.c: a hit landed (local fights) */
bool fx_frame_host(CInstance *s);      /* blood.c: o_control_game, or the first o_player_control without one */
void impact_hit_begin(CInstance *hitbox, CInstance *victim_fighter);  /* impact.c: scr_collision_hitmask starts */
void impact_hit_end(void);
void impact_hit_landed(CInstance *victim_controller, double damage, bool ko);   /* combat_subtract */
CInstance *impact_current_hitbox(void);         /* the hitbox / fighter of the collision in progress (else 0) */
CInstance *impact_current_victim(void);
void emerald_hit_landed(CInstance *hitbox, CInstance *victim_fighter, float damage);   /* emerald.c: effects */

void creator_step_before(CInstance *s);
void creator_step_after(CInstance *s);
void creator_draw_fighter(CInstance *s, CInstance *o);
void creator_destroy(CInstance *s, CInstance *o);
bool creator_move_energy(CInstance *s);
bool creator_reset_moves(CInstance *s, int form);
int creator_fighter_form(CInstance *s);
void creator_appearance_save(CInstance *s);
void creator_appearance_begin(CInstance *s, bool preview, float stride);
void creator_appearance_end(void);
void creator_draw_layer(CInstance *s, int sprite, float image, float x, float y,
                        float xs, float ys, float rotation, int color, float alpha);
RValue *creator_appearance_palette(CInstance *, CInstance *, RValue *, int, RValue **, GML_Script);
void fight_draw_notice(CInstance *s, const char *text, int color);
void poison_pulse(CInstance *s, CInstance *controller, double damage);
void poison_draw(CInstance *s, unsigned frame, float opacity);
void fight_melee(CInstance *s, CInstance *o, int sprite, double reach, double y,
                 double damage, bool heavy, int color);
