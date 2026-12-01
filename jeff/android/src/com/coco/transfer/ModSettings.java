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

/** One panel is shared by Settings and the native pause screen. */
final class ModSettings {
    static final int DEFAULT = 31;
    private static final String PREFS = "coco_cheats";
    private static final String MASK = "enabled";
    private static final String[] LABELS = {
        "Infinite Mana", "No Skill Cooldown", "Chicken Characters",
        "Infinite Money", "Everything Unlocked", "Infinite XP",
        "Infinite HP & One-Tap KO", "Absolute Immunity", "Infinite Dash & Jump",
        "Blood", "Impact Frames"
    };
    private static final int VALID_MASK = (1 << LABELS.length) - 1;
    /** Blood and Impact Frames (local fights only) are ON while their bit is clear, so a mask saved
     *  before these switches existed keeps them on. The Coco switches are bits 0..8. */
    private static final int OFF_BITS = (1 << 9) | (1 << 10);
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

    static AlertDialog show(Activity activity, int theme) {
        int[] colors = palette(theme);
        ScrollView scroll = new ScrollView(activity);
        boolean landscape = activity.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        LinearLayout content = new LinearLayout(activity);
        content.setOrientation(LinearLayout.HORIZONTAL);
        content.setPadding(dp(activity, 8), dp(activity, 8), dp(activity, 8), dp(activity, 8));
        content.setBackgroundColor(colors[0]);
        scroll.addView(content);
        LinearLayout[] columns = new LinearLayout[landscape ? 2 : 1];
        int rowsPerColumn = (LABELS.length + columns.length - 1) / columns.length;
        for (int column = 0; column < columns.length; column++) {
            columns[column] = new LinearLayout(activity);
            columns[column].setOrientation(LinearLayout.VERTICAL);
            content.addView(columns[column], new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        }
        int current = mask(activity);
        int[][] states = {{android.R.attr.state_checked}, {}};
        ColorStateList thumbs = new ColorStateList(states, new int[]{colors[2], 0xffb1bbcd});
        ColorStateList tracks = new ColorStateList(states, new int[]{colors[2] & 0xaaffffff, 0xff56617a});
        for (int i = 0; i < LABELS.length; i++) {
            final int bit = 1 << i;
            Switch toggle = new Switch(activity);
            toggle.setText(LABELS[i]);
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
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            size.setMargins(dp(activity, 4), 0, dp(activity, 4), dp(activity, 5));
            columns[i / rowsPerColumn].addView(toggle, size);
            toggle.setOnCheckedChangeListener((view, checked) -> {
                int old = mask(activity);
                int updated = (checked != inverted) ? old | bit : old & ~bit;
                TransferBridge.applyCheats(activity, updated);
            });
        }
        AlertDialog dialog = new AlertDialog.Builder(activity, AlertDialog.THEME_DEVICE_DEFAULT_DARK)
            .setTitle("Cheats").setView(scroll).setPositiveButton("Done", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(colors[2]);
        return dialog;
    }
}
