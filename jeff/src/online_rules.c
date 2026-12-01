/*
 * Shared Infinite Mana online.
 *
 * Online play is rollback netcode: each phone runs the whole fight from both players' inputs, rewinds and
 * replays a few ticks when an input arrives late, and o_control_online compares per-tick checksums of the two
 * players. A cheat only one phone applies makes the phones disagree (and on a real opponent it would be
 * cheating), so the Cheats panel's fight cheats stay off online. Infinite Mana is the one exception, as a
 * SHARED rule: both fighters get it, on both phones, from the same tick - and only once the two phones have
 * agreed on it over the game's own connection, which needs this mod with the switch on at both ends.
 *
 *  - Every few frames of an online match, a phone whose Infinite Mana switch is on sends a 20-byte packet with
 *    message id 201 through the match's socket to global.otherplrip:otherplrport. o_control_online's receive
 *    event (Other_68, decompiled 0x14e0bc4) reads a buffer_u8 id first and acts only on ids 66-70 and 96-118,
 *    so a phone without this mod ignores the packet. The packet carries a random match nonce, the nonce seen
 *    from the other phone, the switch, a phase and a tick.
 *  - The phone with the smaller nonce leads. Once both switches are on and each phone has seen the other's
 *    nonce, it proposes a start tick T = now + 300 (5 s). The other phone takes a proposal that arrives with at
 *    least 120 ticks to spare and acknowledges it in every packet. 90 ticks before T the leader commits if it
 *    has the acknowledgement (else it drops T and proposes again) and then repeats the commit; the follower
 *    takes the commit if it arrives before T. A follower that reaches T without one drops T.
 *  - From tick T to the end of the match, combat_plr_step keeps every fighter's controller at full mana.
 *    T is a simulation tick (o_control_online.tick), so ticks that are rewound and replayed get the rule exactly
 *    as the first time, and the two phones' checksums still agree.
 * After the rule is agreed the switch no longer matters for that match. A phone without the mod, or with the
 * switch off, never answers, and nothing changes. A new match (a new o_control_online) starts over.
 */
#include "fight.h"

void *memset(void *d, int c, size_t n);   /* libc.c */

enum { OBJ_CONTROL_ONLINE = 36, MSG_ID = 201, MSG_LEN = 20, MSG_VERSION = 1, NETWORK_TYPE_DATA = 3 };
enum { PH_HELLO, PH_PROPOSE, PH_ACK, PH_COMMIT };
enum { LEAD_TIME = 300, ACCEPT_MARGIN = 120, COMMIT_AHEAD = 90, SEND_EVERY = 3, SEND_AFTER = 60,
       BANNER_FRAMES = 200 };
#define SHARED_MANA_FLAG 1u

extern unsigned g_mod_frames;                /* hooks.c: one per frame */
bool user_cheat_choice(unsigned bit);        /* hooks.c: the switch as the player set it, online or not */

typedef struct {
    int ctl_id;                              /* the o_control_online this belongs to (a new match: a new one) */
    unsigned nonce, peer_nonce, peer_seen;   /* peer_seen: the nonce the other phone says it has seen from us */
    bool peer_on;
    unsigned T;                              /* the start tick: proposed (leader) or accepted (follower); 0: none */
    bool acked, committed;
    unsigned last_send, banner;
    unsigned seed;
} Shared;
static Shared sh;

/* ---- helpers ------------------------------------------------------------------------------------- */
static double rv_number(const RValue *v) {
    if (!v) return -1;
    switch (v->kind & KIND_MASK) {
    case VALUE_REF: case VALUE_INT32: return v->v32;
    case VALUE_REAL: case VALUE_INT64: case VALUE_BOOL: return rv_num(v);
    default: return -1;
    }
}

static unsigned next_rand(void) {
    unsigned x = sh.seed ? sh.seed : 0x9e3779b9u ^ (g_mod_frames * 2654435761u);
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    sh.seed = x;
    return x;
}

static void put32(unsigned char *p, unsigned v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }
static unsigned get32(const unsigned char *p) {
    return p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24;
}

static CInstance *online_controller(void) {
    if (!g_pGlobal) return 0;
    RValue lookup[] = {rv_real(OBJ_CONTROL_ONLINE), rv_real(0)};
    RValue found = rv_undef();
    F_InstanceFind(&found, g_pGlobal, g_pGlobal, 2, lookup);
    CInstance *c = fight_instance(&found);
    rv_free(&found);
    return c;
}

static unsigned tick_of(CInstance *ctl) {
    double t = ctl ? fight_get(ctl, &g_VAR_tick) : -1;
    return t >= 0 && t < 4e9 ? (unsigned)t : 0;
}

static void reset(int ctl_id) {
    unsigned seed = sh.seed ^ (unsigned)ctl_id * 2246822519u ^ g_mod_frames;
    memset(&sh, 0, sizeof sh);
    sh.ctl_id = ctl_id;
    sh.seed = seed ? seed : 1;
    do sh.nonce = next_rand() & 0x7fffffffu; while (!sh.nonce);
}

static bool leader(void) { return sh.peer_nonce && sh.nonce < sh.peer_nonce; }

/* ---- sending -------------------------------------------------------------------------------------- */
static void send_packet(CInstance *ctl, bool on, int phase, unsigned T) {
    const RValue *sock = var_slot_r(ctl, g_VAR_socket.id);
    const RValue *ip = g_pGlobal ? var_slot_r(g_pGlobal, g_VAR_otherplrip.id) : 0;
    const RValue *port = g_pGlobal ? var_slot_r(g_pGlobal, g_VAR_otherplrport.id) : 0;
    if (!sock || !ip || !port || rv_number(sock) < 0 || (ip->kind & KIND_MASK) != VALUE_STRING || rv_number(port) <= 0)
        return;
    RValue r = rv_undef(), make[3] = {rv_real(MSG_LEN), rv_real(0), rv_real(1)};   /* buffer_fixed, alignment 1 */
    F_BufferCreate(&r, ctl, ctl, 3, make);
    RValue buf = r;
    if (rv_number(&buf) < 0) { rv_free(&buf); return; }
    r = rv_undef();
    F_BufferGetAddress(&r, ctl, ctl, 1, &buf);
    unsigned k = r.kind & KIND_MASK;
    unsigned char *p = k == VALUE_PTR ? (unsigned char *)r.ptr : k == VALUE_INT64 ? (unsigned char *)(uintptr_t)r.v64 : 0;
    rv_free(&r);
    if (p) {
        memset(p, 0, MSG_LEN);
        p[0] = MSG_ID; p[1] = 'W'; p[2] = 'M'; p[3] = MSG_VERSION;
        put32(p + 4, sh.nonce);
        put32(p + 8, sh.peer_nonce);
        p[12] = on ? SHARED_MANA_FLAG : 0;
        p[13] = (unsigned char)phase;
        put32(p + 16, T);
        RValue send[5] = {*sock, *ip, *port, buf, rv_real(MSG_LEN)};
        r = rv_undef();
        F_NetworkSendUDP(&r, ctl, ctl, 5, send);
        rv_free(&r);
    }
    r = rv_undef();
    F_BufferDelete(&r, ctl, ctl, 1, &buf);
    rv_free(&r);
    rv_free(&buf);
}

/* ---- once a frame (jeff_frame, before the frame's events) ------------------------------------------- */
void online_rules_frame(void) {
    if (!online_mode()) { sh.ctl_id = 0; return; }
    CInstance *ctl = online_controller();
    if (!ctl) { sh.ctl_id = 0; return; }
    int id = (int)fight_builtin(ctl, &g_VAR_id);
    if (id != sh.ctl_id) reset(id);
    unsigned now = tick_of(ctl);
    bool on = user_cheat_choice(CHEAT_INFINITE_MANA);
    if (sh.banner) sh.banner++;
    if (sh.committed && !sh.banner && now >= sh.T) sh.banner = 1;     /* the rule has just started: say so */
    int phase = PH_HELLO;
    if (sh.committed) {
        if (now > sh.T + SEND_AFTER) return;                           /* agreed and well under way: quiet */
        phase = leader() ? PH_COMMIT : PH_ACK;
    } else if (leader()) {
        bool ready = on && sh.peer_on && sh.peer_seen == sh.nonce;
        if (!ready) sh.T = 0;
        else if (!sh.T) { sh.T = now + LEAD_TIME; sh.acked = false; }
        else if (now + COMMIT_AHEAD >= sh.T) {
            if (sh.acked && now < sh.T) sh.committed = true;           /* both sides have it: from T on */
            else sh.T = 0;                                             /* no answer in time: propose again */
        }
        phase = sh.committed ? PH_COMMIT : (sh.T ? PH_PROPOSE : PH_HELLO);
    } else {
        if (sh.T && now >= sh.T) sh.T = 0;                             /* no commit came: wait for another */
        if (!on) sh.T = 0;
        phase = sh.T ? PH_ACK : PH_HELLO;
    }
    if (!on && !sh.committed) return;                                  /* switched off: say nothing */
    if (g_mod_frames - sh.last_send < SEND_EVERY) return;
    sh.last_send = g_mod_frames;
    send_packet(ctl, on, phase, sh.T);
}

/* ---- o_control_online's receive event: ours are read here, every packet still goes on to the game's code - */
static RValue map_value(CInstance *s, const RValue *map, const char *key) {
    RValue k = rv_undef(), r = rv_undef();
    YYCreateString(&k, key);
    RValue a[2] = {*map, k};
    F_DsMapFindValue(&r, s, s, 2, a);
    rv_free(&k);
    return r;
}

static void take_packet(CInstance *ctl, const unsigned char *p) {
    unsigned nonce = get32(p + 4), seen = get32(p + 8), T = get32(p + 16);
    bool on = (p[12] & SHARED_MANA_FLAG) != 0;
    int phase = p[13];
    if (!nonce) return;
    if (sh.committed && nonce != sh.peer_nonce) return;               /* a stray from another match */
    if (nonce != sh.peer_nonce) {                                      /* a new other side: start the talk over */
        sh.peer_nonce = nonce; sh.T = 0; sh.acked = false;
    }
    if (nonce == sh.nonce) {                                           /* the same number twice: draw again */
        do sh.nonce = next_rand() & 0x7fffffffu; while (!sh.nonce || sh.nonce == nonce);
        return;
    }
    sh.peer_on = on;
    sh.peer_seen = seen;
    if (sh.committed) return;
    unsigned now = tick_of(ctl);
    if (leader()) {
        if (phase == PH_ACK && T && T == sh.T && seen == sh.nonce) sh.acked = true;
    } else if (seen == sh.nonce && user_cheat_choice(CHEAT_INFINITE_MANA)) {
        if (phase == PH_PROPOSE && T && now + ACCEPT_MARGIN <= T) sh.T = T;
        else if (phase == PH_COMMIT && T && T == sh.T && now < T) sh.committed = true;
    }
}

void online_rules_receive(CInstance *s) {
    if (!s || !online_mode()) return;
    int id = (int)fight_builtin(s, &g_VAR_id);
    if (id != sh.ctl_id) reset(id);
    RValue map = rv_undef();
    Variable_GetBuiltIn_Direct(s, g_VAR_async_load.id, ARRAY_INDEX_NONE, &map);
    RValue type = map_value(s, &map, "type");
    bool data = rv_number(&type) == NETWORK_TYPE_DATA;
    rv_free(&type);
    if (data) {
        RValue buf = map_value(s, &map, "buffer"), size = map_value(s, &map, "size");
        double n = rv_number(&size);
        if (n >= MSG_LEN && n <= 65536 && rv_number(&buf) >= 0) {
            RValue r = rv_undef();
            F_BufferGetAddress(&r, s, s, 1, &buf);
            unsigned k = r.kind & KIND_MASK;
            const unsigned char *p = k == VALUE_PTR ? (const unsigned char *)r.ptr :
                                     k == VALUE_INT64 ? (const unsigned char *)(uintptr_t)r.v64 : 0;
            rv_free(&r);
            if (p && p[0] == MSG_ID && p[1] == 'W' && p[2] == 'M' && p[3] == MSG_VERSION) take_packet(s, p);
        }
        rv_free(&buf);
        rv_free(&size);
    }
    rv_free(&map);
}

void stock_online_net(CInstance *s, CInstance *o);
void online_net_event(CInstance *s, CInstance *o) {
    online_rules_receive(s);
    stock_online_net(s, o);
}

/* ---- the rule, inside the simulation (combat_plr_step, replayed ticks included) ---------------------- */
bool shared_mana_now(void) {
    if (!sh.committed || !online_mode()) return false;
    CInstance *ctl = YYGML_FindInstance(sh.ctl_id);
    return ctl && tick_of(ctl) >= sh.T;
}

/* ---- the notice (Draw GUI End of the match's host object, with the impact frames) -------------------- */
void online_rules_gui(CInstance *s) {
    if (!sh.banner || sh.banner > BANNER_FRAMES || !online_mode() || !fx_frame_host(s)) return;
    RValue r = rv_undef();
    YYGML_CallLegacyFunction(s, s, &r, 0, g_FUNC_display_get_gui_width.id, 0);
    double gw = rv_number(&r);
    rv_free(&r);
    if (!(gw > 16 && gw < 100000)) return;
    float t = (float)sh.banner, a = t < 12 ? t / 12.0f : (t > BANNER_FRAMES - 30 ? (BANNER_FRAMES - t) / 30.0f : 1.0f);
    const char *text = "INFINITE MANA - BOTH PLAYERS";
    float x = (float)gw * 0.5f, y = 34, sc = 1.2f;
    YYGML_draw_set_halign(1);
    for (int k = 0; k < 4; k++) {
        float ox = (k & 1 ? 1.5f : -1.5f), oy = (k & 2 ? 1.5f : -1.5f);
        YYGML_draw_text_transformed_color(x + ox, y + oy, text, sc, sc, 0, 0, 0, 0, 0, a);
    }
    int col = 0xffd37a;
    YYGML_draw_text_transformed_color(x, y, text, sc, sc, 0, col, col, col, col, a);
    YYGML_draw_set_halign(0);
}

#ifndef HOST_TEST
__asm__(
    ".text\n"
    ".p2align 2\n"
    ".global stock_online_net\n"
    "stock_online_net:\n"
    "    str d10, [sp, #-0x80]!\n"
    "    b online_net_cont\n"
);
#endif
