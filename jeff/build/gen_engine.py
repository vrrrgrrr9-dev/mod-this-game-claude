"""Resolve the engine symbols the mod's code (Jeff, Scyther) uses to absolute addresses inside libyoyo.so.

usage: gen_engine.py <libyoyo.so> <out engine.ld> <out engine_vars.h>
The injected blob is linked at a fixed VA inside the same .so, so a branch or ADRP from the
blob to these addresses stays correct whatever base Android loads the library at.
"""
import re, subprocess, sys

FUNCS = {  # C name -> mangled engine symbol
    'BOOL_RValue': '_Z11BOOL_RValuePK6RValue',
    'REAL_RValue_Ex': '_Z14REAL_RValue_ExPK6RValue',
    'INT32_RValue': '_Z12INT32_RValuePK6RValue',
    'FREE_RValue__Pre': '_Z16FREE_RValue__PreP6RValue',
    'YYCreateString': '_Z14YYCreateStringP6RValuePKc',
    'YYGML_Variable_GetValue': '_Z23YYGML_Variable_GetValueRK8YYRValueiiP6RValuebb',
    'YYGML_Variable_SetValue': '_Z23YYGML_Variable_SetValueRK8YYRValueiiP6RValue',
    'GV_Room': '_Z7GV_RoomP9CInstanceiP6RValue',
    'GV_RoomWidth': '_Z12GV_RoomWidthP9CInstanceiP6RValue',
    'Variable_GetBuiltIn_Direct': '_Z26Variable_GetBuiltIn_DirectP12YYObjectBaseiiP6RValue',
    'Variable_GetValue_Direct': '_Z24Variable_GetValue_DirectP12YYObjectBaseiiP6RValuebb',
    'Variable_SetValue_Direct': '_Z24Variable_SetValue_DirectP12YYObjectBaseiiP6RValue',
    'YYGML_FindInstance': '_Z18YYGML_FindInstancei',
    'YYGML_CallLegacyFunction': '_Z24YYGML_CallLegacyFunctionP9CInstanceS0_R8YYRValueiiPPS1_',
    'YYGML_draw_sprite_ext': '_Z21YYGML_draw_sprite_extP9CInstanceiffffffif',
    'YYGML_draw_text_color': '_Z21YYGML_draw_text_colorffPKciiiif',
    'YYGML_draw_self': '_Z15YYGML_draw_selfP9CInstance',
    'YYGML_shader_reset': '_Z18YYGML_shader_resetv',
    'YYGML_draw_set_alpha': '_Z20YYGML_draw_set_alphaf',
    'YYGML_draw_set_font': '_Z19YYGML_draw_set_fonti',
    'YYGML_draw_set_colour': '_Z21YYGML_draw_set_colouri',
    'YYGML_draw_rectangle': '_Z20YYGML_draw_rectangleffffb',
    'YYGML_draw_text_transformed_color': '_Z33YYGML_draw_text_transformed_colorffPKcfffiiiif',
    'YYGML_draw_set_halign': '_Z21YYGML_draw_set_haligni',
    'F_AppSurfaceEnable': '_Z18F_AppSurfaceEnableR6RValueP9CInstanceS2_iPS_',
    'F_AppSurfaceIsEnabled': '_Z21F_AppSurfaceIsEnabledR6RValueP9CInstanceS2_iPS_',
    'F_SurfaceCreate': '_Z15F_SurfaceCreateR6RValueP9CInstanceS2_iPS_',
    'F_SurfaceExists': '_Z15F_SurfaceExistsR6RValueP9CInstanceS2_iPS_',
    'F_SurfaceFree': '_Z13F_SurfaceFreeR6RValueP9CInstanceS2_iPS_',
    'F_SurfaceSetTarget': '_Z18F_SurfaceSetTargetR6RValueP9CInstanceS2_iPS_',
    'F_SurfaceResetTarget': '_Z20F_SurfaceResetTargetR6RValueP9CInstanceS2_iPS_',
    'F_DrawSurfaceStretched': '_Z22F_DrawSurfaceStretchedR6RValueP9CInstanceS2_iPS_',
    'F_DrawSurfaceExt': '_Z16F_DrawSurfaceExtR6RValueP9CInstanceS2_iPS_',
    'F_DrawClearAlpha': '_Z16F_DrawClearAlphaR6RValueP9CInstanceS2_iPS_',
    'F_CameraApply': '_Z13F_CameraApplyR6RValueP9CInstanceS2_iPS_',
    'F_EventPerform': '_Z14F_EventPerformR6RValueP9CInstanceS2_iPS_',
    'F_GPUPushState': '_Z14F_GPUPushStateR6RValueP9CInstanceS2_iPS_',
    'F_GPUPopState': '_Z13F_GPUPopStateR6RValueP9CInstanceS2_iPS_',
    'F_GPUSetTexFilter': '_Z17F_GPUSetTexFilterR6RValueP9CInstanceS2_iPS_',
    'F_BufferCreate': '_Z15F_BUFFER_CreateR6RValueP9CInstanceS2_iPS_',
    'F_BufferGetAddress': '_Z19F_BUFFER_GetAddressR6RValueP9CInstanceS2_iPS_',
    'F_BufferGetSurface': '_Z19F_BUFFER_GetSurfaceR6RValueP9CInstanceS2_iPS_',
    'F_BufferSetSurface': '_Z19F_BUFFER_SetSurfaceR6RValueP9CInstanceS2_iPS_',
    'GV_ApplicationSurface': '_Z21GV_ApplicationSurfaceP9CInstanceiP6RValue',
    'F_StringWidth': '_Z13F_StringWidthR6RValueP9CInstanceS2_iPS_',
    'F_StringHeight': '_Z14F_StringHeightR6RValueP9CInstanceS2_iPS_',
    'F_DrawGetColor': '_Z14F_DrawGetColorR6RValueP9CInstanceS2_iPS_',
    'F_DrawGetAlpha': '_Z14F_DrawGetAlphaR6RValueP9CInstanceS2_iPS_',
    'F_SpriteAdd': '_Z11F_SpriteAddR6RValueP9CInstanceS2_iPS_',
    'F_SpriteDelete': '_Z14F_SpriteDeleteR6RValueP9CInstanceS2_iPS_',
    'F_SpriteExists': '_Z14F_SpriteExistsR6RValueP9CInstanceS2_iPS_',
    'F_FileExists': '_Z12F_FileExistsR6RValueP9CInstanceS2_iPS_',
    'F_BufferLoad': '_Z13F_BUFFER_LoadR6RValueP9CInstanceS2_iPS_',
    'F_BufferGetSize': '_Z17F_BUFFER_Get_SizeR6RValueP9CInstanceS2_iPS_',
    'F_BufferDelete': '_Z15F_BUFFER_DeleteR6RValueP9CInstanceS2_iPS_',
    'F_DsMapFindValue': '_Z16F_DsMapFindValueR6RValueP9CInstanceS2_iPS_',
    'F_NetworkSendUDP': '_Z18F_NETWORK_Send_UDPR6RValueP9CInstanceS2_iPS_',
    'F_AudioCreateBufferSound': '_Z25F_Audio_CreateBufferSoundR6RValueP9CInstanceS2_iPS_',
    # The emulator harness traps accidental use of the old streaming path.
    'F_AudioCreateStream': '_Z19F_AudioCreateStreamR6RValueP9CInstanceS2_iPS_',
    'F_AudioPlaySound': '_Z16F_AudioPlaySoundR6RValueP9CInstanceS2_iPS_',
    'F_AudioStopSound': '_Z16F_AudioStopSoundR6RValueP9CInstanceS2_iPS_',
    'F_AudioIsPlaying': '_Z16F_AudioIsPlayingR6RValueP9CInstanceS2_iPS_',
    'F_AudioSoundPitch': '_Z17F_AudioSoundPitchR6RValueP9CInstanceS2_iPS_',
    'F_GPUSetBlendMode': '_Z17F_GPUSetBlendModeR6RValueP9CInstanceS2_iPS_',
    'F_InstanceCreateDepth': '_Z21F_InstanceCreateDepthR6RValueP9CInstanceS2_iPS_',
    'F_InstanceNumber': '_Z16F_InstanceNumberR6RValueP9CInstanceS2_iPS_',
    'F_InstanceFind': '_Z14F_InstanceFindR6RValueP9CInstanceS2_iPS_',
    'F_InstanceExists': '_Z16F_InstanceExistsR6RValueP9CInstanceS2_iPS_',
    'F_ObjectSetSprite': '_Z17F_ObjectSetSpriteR6RValueP9CInstanceS2_iPS_',
    'F_ObjectIsAncestor': '_Z18F_ObjectIsAncestorR6RValueP9CInstanceS2_iPS_',
    'F_DrawRectangleExt': '_Z18F_DrawRectangleExtR6RValueP9CInstanceS2_iPS_',
    'F_FileTextOpenRead': '_Z18F_FileTextOpenReadR6RValueP9CInstanceS2_iPS_',
    'F_FileTextOpenWrite': '_Z19F_FileTextOpenWriteR6RValueP9CInstanceS2_iPS_',
    'F_FileTextReadReal': '_Z18F_FileTextReadRealR6RValueP9CInstanceS2_iPS_',
    'F_FileTextWriteReal': '_Z19F_FileTextWriteRealR6RValueP9CInstanceS2_iPS_',
    'F_FileTextClose': '_Z15F_FileTextCloseR6RValueP9CInstanceS2_iPS_',
    'F_DrawCircle': '_Z12F_DrawCircleR6RValueP9CInstanceS2_iPS_',
    'F_DrawLineWidth': '_Z15F_DrawLineWidthR6RValueP9CInstanceS2_iPS_',
    # Scyther: camera / layers (the void stage), collisions (teleport), stretched sprites
    'F_ViewGetCamera': '_Z15F_ViewGetCameraR6RValueP9CInstanceS2_iPS_',
    'F_CameraGetViewX': '_Z16F_CameraGetViewXR6RValueP9CInstanceS2_iPS_',
    'F_CameraGetViewY': '_Z16F_CameraGetViewYR6RValueP9CInstanceS2_iPS_',
    'F_CameraGetViewWidth': '_Z20F_CameraGetViewWidthR6RValueP9CInstanceS2_iPS_',
    'F_CameraGetViewHeight': '_Z21F_CameraGetViewHeightR6RValueP9CInstanceS2_iPS_',
    'F_LayerGetAll': '_Z13F_LayerGetAllR6RValueP9CInstanceS2_iPS_',
    'F_LayerGetAllElements': '_Z21F_LayerGetAllElementsR6RValueP9CInstanceS2_iPS_',
    'F_LayerGetElementType': '_Z21F_LayerGetElementTypeR6RValueP9CInstanceS2_iPS_',
    'F_LayerSetVisible': '_Z17F_LayerSetVisibleR6RValueP9CInstanceS2_iPS_',
    'F_PlaceMeeting': '_Z14F_PlaceMeetingR6RValueP9CInstanceS2_iPS_',
    'F_CollisionPoint': '_Z16F_CollisionPointR6RValueP9CInstanceS2_iPS_',
    'F_CollisionRectangle': '_Z20F_CollisionRectangleR6RValueP9CInstanceS2_iPS_',
    'F_DrawSpriteStretchedExt': '_Z24F_DrawSpriteStretchedExtR6RValueP9CInstanceS2_iPS_',
    # Scyther: the void stage's perspective floor, real-time 3D effects (blade trails, rings)
    'F_LayerGetDepth': '_Z15F_LayerGetDepthR6RValueP9CInstanceS2_iPS_',
    'F_DrawSpritePartExt': '_Z19F_DrawSpritePartExtR6RValueP9CInstanceS2_iPS_',
    'F_DrawSpritePos': '_Z15F_DrawSpritePosR6RValueP9CInstanceS2_iPS_',
    'F_DrawPrimitiveBegin': '_Z20F_DrawPrimitiveBeginR6RValueP9CInstanceS2_iPS_',
    'F_DrawVertexColor': '_Z17F_DrawVertexColorR6RValueP9CInstanceS2_iPS_',
    'F_DrawPrimitiveEnd': '_Z18F_DrawPrimitiveEndR6RValueP9CInstanceS2_iPS_',
    'gml_Script_scr_plr_step': '_Z23gml_Script_scr_plr_stepP9CInstanceS0_R8YYRValueiPPS1_',
    'gml_Script_scr_combo_normal': '_Z27gml_Script_scr_combo_normalP9CInstanceS0_R8YYRValueiPPS1_',
    'gml_Script_scr_char_charge_effect': '_Z33gml_Script_scr_char_charge_effectP9CInstanceS0_R8YYRValueiPPS1_',
    'gml_Object_o_parent_character_Create_0': '_Z38gml_Object_o_parent_character_Create_0P9CInstanceS0_',
    'gml_Object_o_parent_character_Destroy_0': '_Z39gml_Object_o_parent_character_Destroy_0P9CInstanceS0_',
    'gml_Object_o_plr_custom_Step_0': '_Z30gml_Object_o_plr_custom_Step_0P9CInstanceS0_',
    'gml_Object_o_plr_custom_Draw_0': '_Z30gml_Object_o_plr_custom_Draw_0P9CInstanceS0_',
}
DATA = ['g_pGlobal', 'g_undefinedRV']
VARS = '''parent plr_child plr_hp plr_maxhp plr_energy plr_maxenergy plr_dmg plr_team plr_controller
is_dead is_hurt is_fallen is_onair is_attacking is_airattacking is_defending is_crouching is_charging
is_transforming can_move can_attack can_attack_reload can_gethurt can_loopspr can_use_skill
key_defend key_down key_up key_left key_right keyp_special keyp_action1 keyp_action2
combo_next combo_nextcombo leavecombo_penaltytime last_action local_runleft has_voice is_speaking
current_voice_audio img_voice char_name stats_hp stats_dmg stats_walkspd stats_airdashspd
stats_runspd stats_jumpforce snd_jump snd_transform hp_draw_y hp_width hp_height
energy_skill1_cost energy_skill2_cost spr_stand spr_crouch spr_charge spr_run spr_walk spr_jump
spr_fall spr_defend spr_fallen spr_hurt spr_hurtup spr_hurtdown spr_transform spr_mask_stand
spr_mask_crouch spr_face imgindex_aura img_index_aura ef_img_aura points_spd use_old_combos stamina
character_shadows x y sprite_index image_index image_speed image_xscale image_yscale image_alpha
hspeed vspeed alarm depth visible object_index id mask_index obj_parent xx yy hit_snd hit_color
hit_spr hforce vforce stats_duration stats_hits stuntime can_knock can_follow can_defend
can_hit_fallen can_hurt delay_hit hit_effect hit_snd_miss charord char chars_num char_title
char_obj char_face char_shop_back char_unlocked char_bought char_stats_hp char_stats_dmg
char_stats_speed char_stats_pwr char_stats_combat char_shop_price char_shop_level
char_shop_needchar char_shop_cond char_shop_chall char_price camera_shake cd_immunity
game_gm game_plrchar image_angle room_width
bbox_left bbox_right bbox_top bbox_bottom is_running
img_wp img_back col_back col_body img_head col_head img_feet col_feet img_bottom col_bottom img_top col_top
img_design col_design img_overtop col_overtop img_belt col_belt img_arms col_arms img_arms2 col_arms2
img_overall col_overall img_face col_face col_pup img_mask col_mask img_hair col_hair img_hat col_hat
game_freeze match_over keyp_down breakcombo_charge img_pose spr_punch1 col col_effect temp_effect2 temp_effect2col
img_effect img_effect2 col_combo1 col_combo2 col_seccombo1 col_seccombo2 col_skill1 col_skill2
selected mouse_x mouse_y spr_punch2 spr_punch3 spr_kick1 spr_kick2 spr_kick3
itemobj item_id bought price spr_skill1 spr_skill2 charsel_char charsel_unlocked
temp_combo1 temp_combo2 temp_seccombo1 temp_seccombo2 temp_skill1 temp_back temp_backcol temp_bottom temp_bottomcol temp_design temp_designcol temp_face temp_facecol temp_feet temp_feetcol temp_hair temp_haircol temp_hat temp_hatcol temp_mask temp_maskcol temp_overall temp_overallcol temp_overtop temp_overtopcol temp_top temp_topcol temp_skill2 txt
atk atk_hit cd_toxic_dmg audio_voice_cd blend appear dissapear charsel_id deltatime
async_load socket tick otherplrip otherplrport
custom_difficulty col_buttons defend_charge key_charge'''.split()
FUNCIDS = ['display_get_gui_width', 'display_get_gui_height', 'instance_exists', 'array_length_1d',
           'instance_create_depth', 'draw_text_colour']

def main():
    so, ld_out, h_out = sys.argv[1:4]
    nm = subprocess.run(['nm', '-D', '--defined-only', so], capture_output=True, text=True).stdout
    addr = {}
    for l in nm.splitlines():
        p = l.split()
        if len(p) == 3:
            addr[p[2]] = int(p[0], 16)
    lines, missing = [], []
    for c, m in FUNCS.items():
        if m in addr: lines.append(f'{c} = 0x{addr[m]:x};')
        else: missing.append(m)
    for s in DATA:
        if s in addr: lines.append(f'{s} = 0x{addr[s]:x};')
        else: missing.append(s)
    hdr = ['/* generated by gen_engine.py - engine variable / function-id structs */', '#pragma once']
    for v in VARS:
        s = 'g_VAR_' + v
        if s in addr:
            lines.append(f'{s} = 0x{addr[s]:x};'); hdr.append(f'extern YYVAR {s};')
        else: missing.append(s)
    for f in FUNCIDS:
        s = 'g_FUNC_' + f
        if s in addr:
            lines.append(f'{s} = 0x{addr[s]:x};'); hdr.append(f'extern YYVAR {s};')
        else: missing.append(s)
    if missing:
        print('MISSING:', missing); sys.exit(1)
    open(ld_out, 'w').write('/* generated */\n' + '\n'.join(lines) + '\n')
    open(h_out, 'w').write('\n'.join(hdr) + '\n')
    print('resolved', len(lines), 'symbols')

if __name__ == '__main__':
    main()
