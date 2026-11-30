#pragma once
#include "yyc.h"

static inline double blink_builtin(CInstance *s, const YYVAR *var) {
    RValue value = rv_undef();
    Variable_GetBuiltIn_Direct(s, var->id, ARRAY_INDEX_NONE, &value);
    const uint32_t kind = value.kind & KIND_MASK;
    /* The getter can return the runner's invalid-value tag. Passing it to
     * REAL_RValue_Ex raises a GameMaker error. */
    const double number = (kind == VALUE_REAL || kind == VALUE_INT32 || kind == VALUE_INT64)
        ? rv_num(&value) : __builtin_nan("");
    rv_free(&value);
    return number;
}

/* Check a horizontal blink using the active room and the fighter's mask.
 * Test the translated mask with a world-space collision query so
 * the runner never has to move the live fighter while probing the destination. */
static inline bool blink_destination_clear(CInstance *s, double x, int solid) {
    RValue room_width = rv_undef();
    GV_RoomWidth(s, ARRAY_INDEX_NONE, &room_width);  /* the runner returns a real, or -1 outside a room */
    const double width = room_width.val;
    if (!(width <= INT32_MAX && x >= 16 && x <= width - 16)) return false;

    const double shift = x - blink_builtin(s, &g_VAR_x);
    const double left = blink_builtin(s, &g_VAR_bbox_left) + shift;
    const double right = blink_builtin(s, &g_VAR_bbox_right) + shift;
    const double top = blink_builtin(s, &g_VAR_bbox_top);
    const double bottom = blink_builtin(s, &g_VAR_bbox_bottom) - 1;  /* allow ground contact */
    if (!(left >= 0 && left < right && right < width &&
          top >= INT32_MIN && top < bottom && bottom <= INT32_MAX)) return false;

    RValue result = rv_undef();
    RValue args[7] = {
        rv_real(left), rv_real(top), rv_real(right), rv_real(bottom),
        rv_real(solid), rv_bool(true), rv_bool(true),
    };
    F_CollisionRectangle(&result, s, s, 7, args);
    const bool clear = (result.kind & KIND_MASK) == VALUE_REF && result.v32 == -4;  /* noone */
    rv_free(&result);
    return clear;
}
