package com.GamerMind.Warriors_of_the_Universe_CocoV3;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;
import android.graphics.Color;
import android.widget.*;

/** Transparent launcher in successful runs; a readable report only after failure. */
public final class CocoLaunchActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        setTheme(android.R.style.Theme_Material_NoActionBar);
        super.onCreate(state);
        if (StartupReport.report == null) {
            StartupReport.stage("Entering RunnerActivity.onCreate");
            try {
                Intent game = new Intent();
                game.setClassName(this, StartupReport.PACKAGE + ".RunnerActivity");
                startActivity(game);
                finish();
                return;
            } catch (Throwable error) {
                StartupReport.fail("Could not open the game activity", error);
            }
        }
        showReport();
    }

    private void showReport() {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setBackgroundColor(Color.rgb(19, 20, 27));
        int padding = (int)(16 * getResources().getDisplayMetrics().density);
        column.setPadding(padding, padding, padding, padding);
        TextView title = new TextView(this);
        title.setText("The game could not finish opening");
        title.setTextSize(20);
        title.setTextColor(Color.WHITE);
        column.addView(title);
        TextView help = new TextView(this);
        help.setText("Copy or share this report so the crash can be diagnosed. Retry closes the app; open it again to try the game.");
        help.setTextColor(Color.LTGRAY);
        help.setPadding(0, padding / 2, 0, padding / 2);
        column.addView(help);
        ScrollView scroll = new ScrollView(this);
        TextView text = new TextView(this);
        text.setText(StartupReport.report);
        text.setTextSize(13);
        text.setTextColor(Color.WHITE);
        text.setTextIsSelectable(true);
        scroll.addView(text);
        column.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout buttons = new LinearLayout(this);
        addButton(buttons, "Copy", new Runnable() {
            public void run() {
                ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(
                    ClipData.newPlainText("WOTU startup report", StartupReport.report));
                Toast.makeText(CocoLaunchActivity.this, "Report copied", Toast.LENGTH_SHORT).show();
            }
        });
        addButton(buttons, "Share report", new Runnable() {
            public void run() {
                try {
                    StartupReport.archive();
                    Uri uri = Uri.parse("content://" + StartupReport.PACKAGE + ".crashreport/coco_crash_report.zip");
                    Intent share = new Intent(Intent.ACTION_SEND);
                    share.setType("application/zip");
                    share.putExtra(Intent.EXTRA_STREAM, uri);
                    share.putExtra(Intent.EXTRA_TEXT, StartupReport.report);
                    share.setClipData(ClipData.newRawUri("WOTU crash report", uri));
                    share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    startActivity(Intent.createChooser(share, "Share startup report"));
                } catch (Throwable error) {
                    Toast.makeText(CocoLaunchActivity.this, "Copy the report instead: " + error,
                        Toast.LENGTH_LONG).show();
                }
            }
        });
        addButton(buttons, "Retry", new Runnable() {
            public void run() {
                StartupReport.allowRetry();
                finishAndRemoveTask();
                Process.killProcess(Process.myPid());
                System.exit(0);
            }
        });
        column.addView(buttons);
        setContentView(column);
    }

    private void addButton(LinearLayout row, String label, final Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setOnClickListener(new android.view.View.OnClickListener() {
            public void onClick(android.view.View view) { action.run(); }
        });
        row.addView(button, new LinearLayout.LayoutParams(0, -2, 1));
    }
}
