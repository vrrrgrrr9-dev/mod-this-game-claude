/* Jeff's code is linked at a fixed VA inside libyoyo.so (two new PT_LOAD segments added by
 * build/elfpatch.py). Engine symbols come from the generated engine.ld. */
ENTRY(jeff_initllvm)
INCLUDE engine.ld

/* functions of the existing Coco mod we chain to */
mod_initllvm_hook = 0x3000000;
mod_get_char_hook = 0x3044a70;
mod_charsel_ext   = 0x3043880;
coco_cheat_button = 0x303c3d0;      /* the mod's button routine (Cheats buttons) */
coco_cheat_word   = 0x3060000;      /* the mod's cheat switches (bits 0..8) */
stock_collision = 0x3002970;
subtract_rvalue = 0x1b8a3c0;
plr_step_cont = 0x13d1ed8;
coco_extra_edit = 0x303d9c0;
coco_finish_extra_edit = 0x303dda0;
stock_custom_effect = 0x303e740;
stock_effect_dispatch = 0x3040550;
stock_custom_content = 0x303e750;
stock_extra_preview = 0x303e020;
coco_named_value = 0x3002b50;
coco_prepare_editor = 0x303e880;
coco_editor_form = 0x3060014;
stock_creator_button_start = 0x303e1d0;
stock_creator_button = 0x303e210;
stock_creator_delete = 0x303f290;
coco_account_action = 0x30f82ac;
creator_combos_cont = 0x11708c4;
stock_arashi_combos = 0x114570c;
stock_combo_normal_cont = 0x1142b18;
stock_combo_uppercut_cont = 0x1144df8;
stock_add_integer = 0x1b8a7b0;
stock_picker_content = 0x1b8b250;
stock_move_click_0 = 0x3001fc0;
stock_move_click_1 = 0x3001ff0;
stock_move_click_2 = 0x3002260;
stock_move_click_3 = 0x3002290;
stock_move_click_4 = 0x30022c0;
stock_move_click_5 = 0x30022f0;
stock_move_draw_cont_0 = 0x1577260;
stock_move_draw_cont_1 = 0x15788dc;
stock_move_draw_cont_2 = 0x1591b84;
stock_move_draw_cont_3 = 0x1593200;
stock_move_draw_cont_4 = 0x159487c;
stock_move_draw_cont_5 = 0x15964e0;
stock_roster_card_cont = 0x16e486c;
runner_process_cont = 0xaeb6a8;     /* RunnerJNILib_Process + 4 */
online_net_cont = 0x14e0bc8;        /* gml_Object_o_control_online_Other_68 + 4 */
difficulty_click_cont = 0x1704040;  /* gml_Object_o_menu_config_difficulty_Mouse_7 + 4 */
difficulty_draw_cont = 0x1704560;   /* gml_Object_o_menu_config_difficulty_Draw_0 + 4 */
ai_veryhard_cont = 0x111c9f4;       /* gml_Script_scr_ai_veryhard + 4 */

PHDRS {
    text PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}

SECTIONS {
    . = 0x3600000;
    /* room for the relocated program header table (written by elfpatch.py) */
    .phdrs : { BYTE(0); . += 0x3ff; } :text
    .text : { *(.text .text.*) } :text
    .rodata : { *(.rodata .rodata.* .srodata*) } :text
    . = 0x3700000;
    .data : { *(.data .data.*) } :data
    .bss : { *(.bss .bss.* COMMON) } :data
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.*) }
}
