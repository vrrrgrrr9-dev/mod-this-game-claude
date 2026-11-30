#pragma once
#include "yyc.h"

enum {
    MOD_PCM_S16 = 4,              /* GameMaker buffer_s16 */
    MOD_PCM_MONO = 0,             /* GameMaker audio_mono */
    MOD_PCM_RATE = 44100,         /* matches build/pcm_audio.py */
};

/* Called once per clip, during the fighter's asset load. Successful buffers stay
 * alive for the game session because the engine plays directly from their memory. */
static inline int load_mod_sound(CInstance *s, const char *file, int fallback) {
    RValue name = rv_undef();
    RValue result = rv_undef();
    RValue buffer = rv_undef();
    YYCreateString(&name, file);
    F_FileExists(&result, s, s, 1, &name);
    if (BOOL_RValue(&result)) {
        F_BufferLoad(&buffer, s, s, 1, &name);
    }
    rv_free(&name);
    rv_free(&result);

    if ((buffer.kind & KIND_MASK) != VALUE_REF || buffer.v32 < 0) {
        rv_free(&buffer);
        return fallback;
    }

    F_BufferGetSize(&result, s, s, 1, &buffer);
    double size = rv_num(&result);
    rv_free(&result);
    if (size >= 2 && size <= INT32_MAX && (int32_t)size == size && !((int32_t)size & 1)) {
        RValue args[6] = {
            buffer, rv_real(MOD_PCM_S16), rv_real(MOD_PCM_RATE),
            rv_real(0), rv_real(size), rv_real(MOD_PCM_MONO),
        };
        F_AudioCreateBufferSound(&result, s, s, 6, args);
        if ((result.kind & KIND_MASK) == VALUE_REF && result.v32 >= 0) {
            return result.v32;
        }
        rv_free(&result);
    }

    F_BufferDelete(&result, s, s, 1, &buffer);
    rv_free(&result);
    rv_free(&buffer);
    return fallback;
}
