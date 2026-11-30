package com.coco.transfer;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Runs only the selected Settings action and Android's document picker. */
public final class TransferActivity extends Activity {
    private static final int DOWNLOAD = 1;
    private static final int IMPORT = 2;
    static final int PROFILE_MEDIA = 5;
    private static final String WAITING_FOR_PNG = "waitingForPng";
    private static final ExecutorService IO = Executors.newSingleThreadExecutor();
    private SaveBundle prepared;
    private TextView status;
    private Uri selected;
    private boolean applying;
    private ProfileMedia media;
    private CreatorSpritePicker sprites;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        int operation = getIntent().getIntExtra("operation", 0);
        if (CreatorSpritePicker.handles(operation)) {
            sprites = new CreatorSpritePicker(this, operation);
            sprites.resume(state != null && state.getBoolean(WAITING_FOR_PNG));
            return;
        }
        if (operation == PROFILE_MEDIA) {
            media = new ProfileMedia(this, getIntent().getIntExtra("menuTheme", 0));
            media.show();
            return;
        }
        status = new TextView(this);
        status.setGravity(Gravity.CENTER);
        int[] theme = ModSettings.palette(getIntent().getIntExtra("menuTheme", 0));
        status.setTextColor(theme[2]);
        status.setBackgroundColor(theme[0]);
        status.setPadding(24, 24, 24, 24);
        status.setTextSize(17);
        status.setText("Preparing account data…");
        setContentView(status);
        if (state != null) {
            String saved = state.getString("selected");
            if (saved != null) inspect(Uri.parse(saved));
            return;
        }
        if (operation == DOWNLOAD) prepareDownload();
        else if (operation == IMPORT) chooseImport();
        else finish();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (sprites != null) state.putBoolean(WAITING_FOR_PNG, sprites.waitingForDocument());
        if (selected != null && !applying) state.putString("selected", selected.toString());
    }

    private String gameVersion() throws Exception {
        PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
        return info.versionName;
    }

    private void prepareDownload() {
        IO.execute(new Runnable() {
            @Override public void run() {
                try {
                    final SaveBundle bundle = GameSaveSession.store(TransferActivity.this).exportSave(gameVersion());
                    onUi(new Runnable() {
                        @Override public void run() { prepared = bundle; chooseDownload(); }
                    });
                } catch (Exception error) { fail("Download Account Data", error); }
            }
        });
    }

    private void chooseDownload() {
        String stamp = new SimpleDateFormat("yyyy-MM-dd_HHmmss", Locale.US).format(new Date());
        Intent picker = new Intent(Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain")
            .putExtra(Intent.EXTRA_TITLE, "WOTU-account-" + stamp + ".txt");
        launchPicker(picker, DOWNLOAD);
    }

    private void chooseImport() {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        launchPicker(picker, IMPORT);
    }

    private void launchPicker(Intent picker, int request) {
        try {
            startActivityForResult(picker, request);
        } catch (RuntimeException error) {
            fail("Account data", new IOException("Android could not open its file picker.", error));
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (sprites != null) {
            sprites.result(request, result, data);
            return;
        }
        if (media != null) {
            media.result(request, result, data);
            return;
        }
        if (result != RESULT_OK || data == null || data.getData() == null) {
            finish();
            return;
        }
        if (request == DOWNLOAD) writeDownload(data.getData());
        else if (request == IMPORT) inspect(data.getData());
    }

    @Override protected void onStop() {
        if (media != null) media.stop();
        super.onStop();
    }

    private void writeDownload(final Uri uri) {
        status.setText("Writing account data…");
        IO.execute(new Runnable() {
            @Override public void run() {
                try {
                    SaveBundle bundle = prepared;
                    if (bundle == null) bundle = GameSaveSession.store(TransferActivity.this).exportSave(gameVersion());
                    try (OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                        if (out == null) throw new IOException("The selected location could not create a file.");
                        bundle.write(out);
                    }
                    onUi(new Runnable() {
                        @Override public void run() {
                            Toast.makeText(TransferActivity.this, "Account data TXT saved.", Toast.LENGTH_LONG).show();
                            finish();
                        }
                    });
                } catch (Exception error) { fail("Download Account Data", error); }
            }
        });
    }

    private void inspect(final Uri uri) {
        selected = uri;
        status.setText("Checking account data…");
        IO.execute(new Runnable() {
            @Override public void run() {
                try {
                    final SaveBundle bundle;
                    try (InputStream in = getContentResolver().openInputStream(uri)) {
                        if (in == null) throw new IOException("The selected TXT could not be opened.");
                        bundle = SaveBundle.read(in);
                    }
                    final String preview = bundle.preview();
                    SaveStore store = GameSaveSession.store(TransferActivity.this);
                    final boolean hasSave = store.hasSave();
                    final boolean hasUndo = store.hasUndo();
                    onUi(new Runnable() {
                        @Override public void run() { confirm(bundle, preview, hasSave, hasUndo); }
                    });
                } catch (Exception error) { fail("Import Account Data", error); }
            }
        });
    }

    private void confirm(final SaveBundle bundle, String preview, boolean hasSave, boolean hasUndo) {
        AlertDialog.Builder dialog = new AlertDialog.Builder(this).setTitle("Import Account Data")
            .setMessage(preview + (hasSave ? "\nRestore replaces local progress and keeps a recovery copy." : "")
                + "\nThe game opens with the imported save.")
            .setNegativeButton("Cancel", (d, which) -> finish())
            .setPositiveButton("Restore & open", (d, which) -> apply(bundle, false))
            .setOnCancelListener(d -> finish());
        if (hasUndo) dialog.setNeutralButton("Undo last restore", (d, which) ->
            new AlertDialog.Builder(this).setTitle("Undo last restore?")
                .setMessage("The game will reopen with the previous local save.")
                .setNegativeButton("Cancel", (other, button) -> finish())
                .setPositiveButton("Undo & open", (other, button) -> apply(null, true)).show());
        dialog.show();
    }

    private void apply(final SaveBundle bundle, final boolean undo) {
        applying = true;
        status.setText("Restoring account data…");
        IO.execute(new Runnable() {
            @Override public void run() {
                try {
                    GameSaveSession.restore(TransferActivity.this, bundle, undo);
                    onUi(new Runnable() {
                        @Override public void run() {
                            Toast.makeText(TransferActivity.this, "Account data restored.", Toast.LENGTH_LONG).show();
                            Intent launch = getPackageManager().getLaunchIntentForPackage(getPackageName());
                            if (launch != null) {
                                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                startActivity(launch);
                            }
                            finishAndRemoveTask();
                        }
                    });
                } catch (Exception error) { fail("Import Account Data", error); }
            }
        });
    }

    private void fail(final String title, final Exception error) {
        onUi(new Runnable() {
            @Override public void run() {
                String message = error instanceof IOException ? error.getMessage() : "Could not transfer the account data.";
                new AlertDialog.Builder(TransferActivity.this).setTitle(title)
                    .setMessage(message).setPositiveButton("OK", (d, which) -> finish())
                    .setOnCancelListener(d -> finish()).show();
            }
        });
    }

    private void onUi(final Runnable action) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                if (!isFinishing() && !isDestroyed()) action.run();
            }
        });
    }
}
