package com.coco.transfer;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

/** One panel is shared by Settings and the native pause screen. */
final class ModSettings {
    static final int DEFAULT = 31;
    private static final String PREFS = "coco_cheats";
    private static final String MASK = "enabled";
    /** A switch's index here is its bit in the mask (saved and sent to the native code). */
    private static final String[] LABELS = {
        "Infinite Mana", "No Skill Cooldown", "Chicken Characters",
        "Infinite Money", "Everything Unlocked", "Infinite XP",
        "Infinite HP & One-Tap KO", "Absolute Immunity", "Infinite Dash & Jump",
        "Blood", "Impact Frames", "Instant Powers", "Mana Regen"
    };
    private static final int VALID_MASK = (1 << LABELS.length) - 1;
    /** Blood and Impact Frames (local fights only) are ON while their bit is clear, so a mask saved
     *  before these switches existed keeps them on. The Coco switches are bits 0..8; Instant Powers
     *  (bit 11, a power fires at once and the fighter is free while it flies) and Mana Regen (bit 12,
     *  the bar refills by itself after mana is spent) are off by default. */
    private static final int OFF_BITS = (1 << 9) | (1 << 10);
    /** What the panel shows, in order: the effects first, then the fight cheats (local fights only:
     *  online the native code keeps them off), then the unlocks (they work online too). */
    private static final String[] SECTION_TITLES = {
        "EFFECTS", "FIGHT CHEATS  \u00b7  local fights", "UNLOCKS  \u00b7  online too"
    };
    private static final int[][] SECTIONS = {
        {9, 10},
        {0, 12, 1, 11, 6, 7, 8},
        {2, 4, 3, 5},
    };
    /** A line under a section, or null. */
    private static final String[] SECTION_NOTES = {
        null,
        "Online, Infinite Mana works for BOTH players when you both have this mod with it on.",
        null,
    };
    private static final int[][] PALETTES = {
        {0xff12204b, 0xff202f62, 0xff87bfff},
        {0xff091d24, 0xff12313a, 0xff76ebdc},
        {0xff211747, 0xff35265b, 0xffb5a3ff},
        {0xff431634, 0xff58234a, 0xffffa9d6},
        {0xff1e2024, 0xff30343b, 0xffd4dbe6},
    };

    private ModSettings() {}

    static int mask(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getInt(MASK, DEFAULT) & VALID_MASK;
    }

    static void save(Context context, int mask) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putInt(MASK, mask & VALID_MASK).apply();
    }

    static int[] palette(int theme) {
        return PALETTES[theme >= 0 && theme < PALETTES.length ? theme : 0];
    }

    private static int dp(Context context, int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    private static LinearLayout.LayoutParams cell(Context context) {
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        size.setMargins(dp(context, 4), 0, dp(context, 4), dp(context, 5));
        return size;
    }

    private static Switch toggle(Activity activity, int index, int current, int[] colors,
                                 ColorStateList thumbs, ColorStateList tracks) {
        final int bit = 1 << index;
        Switch toggle = new Switch(activity);
        toggle.setText(LABELS[index]);
        toggle.setTextColor(Color.WHITE);
        toggle.setTextSize(15);
        toggle.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        toggle.setPadding(dp(activity, 12), 0, dp(activity, 12), 0);
        toggle.setMinHeight(dp(activity, 48));
        toggle.setThumbTintList(thumbs);
        toggle.setTrackTintList(tracks);
        final boolean inverted = (OFF_BITS & bit) != 0;
        toggle.setChecked(((current & bit) != 0) != inverted);
        GradientDrawable backdrop = new GradientDrawable();
        backdrop.setColor(colors[1]);
        backdrop.setCornerRadius(dp(activity, 7));
        toggle.setBackground(backdrop);
        toggle.setOnCheckedChangeListener((view, checked) -> {
            int old = mask(activity);
            int updated = (checked != inverted) ? old | bit : old & ~bit;
            TransferBridge.applyCheats(activity, updated);
        });
        return toggle;
    }

    static AlertDialog show(Activity activity, int theme) {
        int[] colors = palette(theme);
        ScrollView scroll = new ScrollView(activity);
        boolean landscape = activity.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        int perRow = landscape ? 2 : 1;
        LinearLayout content = new LinearLayout(activity);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(activity, 8), dp(activity, 4), dp(activity, 8), dp(activity, 8));
        content.setBackgroundColor(colors[0]);
        scroll.addView(content);
        int current = mask(activity);
        int[][] states = {{android.R.attr.state_checked}, {}};
        ColorStateList thumbs = new ColorStateList(states, new int[]{colors[2], 0xffb1bbcd});
        ColorStateList tracks = new ColorStateList(states, new int[]{colors[2] & 0xaaffffff, 0xff56617a});
        for (int section = 0; section < SECTIONS.length; section++) {
            TextView title = new TextView(activity);
            title.setText(SECTION_TITLES[section]);
            title.setTextColor(colors[2]);
            title.setTextSize(12);
            title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            title.setLetterSpacing(0.08f);
            title.setPadding(dp(activity, 6), dp(activity, section == 0 ? 6 : 12), dp(activity, 6), dp(activity, 6));
            content.addView(title);
            LinearLayout row = null;
            int[] items = SECTIONS[section];
            for (int k = 0; k < items.length; k++) {
                if (k % perRow == 0) {
                    row = new LinearLayout(activity);
                    row.setOrientation(LinearLayout.HORIZONTAL);
                    content.addView(row);
                }
                row.addView(toggle(activity, items[k], current, colors, thumbs, tracks), cell(activity));
            }
            if (items.length % perRow != 0) row.addView(new LinearLayout(activity), cell(activity));   /* keep the grid */
            if (SECTION_NOTES[section] != null) {
                TextView note = new TextView(activity);
                note.setText(SECTION_NOTES[section]);
                note.setTextColor(0xffb1bbcd);
                note.setTextSize(12);
                note.setPadding(dp(activity, 8), dp(activity, 2), dp(activity, 8), dp(activity, 2));
                content.addView(note);
            }
        }
        AlertDialog dialog = new AlertDialog.Builder(activity, AlertDialog.THEME_DEVICE_DEFAULT_DARK)
            .setTitle("Cheats").setView(scroll).setPositiveButton("Done", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(colors[2]);
        return dialog;
    }
}
