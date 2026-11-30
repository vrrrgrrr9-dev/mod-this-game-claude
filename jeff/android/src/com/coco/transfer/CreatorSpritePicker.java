package com.coco.transfer;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.util.AtomicFile;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class CreatorSpritePicker {
    private static final int FIRST_ACTION = 0x4000;
    private static final int FORM_COUNT = 1024;
    private static final int REQUEST = 53;
    private static final int TILE = 64;
    private static final int MAX_BYTES = 8 * 1024 * 1024;
    private static final ExecutorService WORK = Executors.newSingleThreadExecutor();
    private static final byte[] PNG = {(byte) 137, 80, 78, 71, 13, 10, 26, 10};

    private final Activity activity;
    private final boolean walk;
    private final String prefix;
    private final AtomicFile index;
    private boolean waitingForDocument;

    boolean waitingForDocument() {
        return waitingForDocument;
    }

    void resume(boolean waiting) {
        waitingForDocument = waiting;
        if (!waiting) show();
    }

    static boolean handles(int action) {
        return action >= FIRST_ACTION && action < FIRST_ACTION + FORM_COUNT * 2;
    }

    CreatorSpritePicker(Activity activity, int action) {
        this.activity = activity;
        int slot = action - FIRST_ACTION;
        walk = slot >= FORM_COUNT;
        prefix = String.format(Locale.ROOT, "creator_%s_%04d", walk ? "walk" : "body", slot % FORM_COUNT);
        index = new AtomicFile(new File(activity.getFilesDir(), prefix + ".dat"));
    }

    void show() {
        new AlertDialog.Builder(activity)
            .setTitle(walk ? "Walk PNG" : "Body PNG")
            .setMessage(walk
                ? "Pick a transparent PNG strip with 2–12 square frames in one row. Each cell is scaled to 64 × 64."
                : "Pick a transparent character PNG. It is fitted to a 64 × 64 cell with the feet at the bottom.")
            .setPositiveButton("Choose PNG", (dialog, button) -> open())
            .setNeutralButton("Use default", (dialog, button) -> run(() -> {
                writeIndex(0, 0);
                cleanImages(null);
            }, walk ? "Default walk restored." : "Default body restored."))
            .setNegativeButton("Cancel", (dialog, button) -> activity.finish())
            .setOnCancelListener(dialog -> activity.finish())
            .show();
    }

    private void open() {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType("image/png")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            waitingForDocument = true;
            activity.startActivityForResult(picker, REQUEST);
        } catch (RuntimeException error) {
            waitingForDocument = false;
            showError("Android could not open the PNG picker.");
        }
    }

    void result(int request, int code, Intent result) {
        if (request != REQUEST) return;
        waitingForDocument = false;
        if (code != Activity.RESULT_OK || result == null || result.getData() == null) {
            activity.finish();
            return;
        }
        run(() -> importImage(result.getData()), walk ? "Walk animation imported." : "Body sprite imported.");
    }

    private interface Operation { void perform() throws IOException; }

    private void run(Operation operation, String success) {
        WORK.execute(() -> {
            try {
                operation.perform();
                activity.runOnUiThread(() -> {
                    Toast.makeText(activity, success, Toast.LENGTH_SHORT).show();
                    activity.finish();
                });
            } catch (IOException | RuntimeException error) {
                String details = error instanceof IOException ? error.getMessage() : "The PNG could not be saved.";
                activity.runOnUiThread(() -> showError(details));
            }
        });
    }

    private void showError(String detail) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        new AlertDialog.Builder(activity).setTitle("Could not import sprite").setMessage(detail)
            .setPositiveButton("Try again", (dialog, button) -> show())
            .setNegativeButton("Cancel", (dialog, button) -> activity.finish())
            .setOnCancelListener(dialog -> activity.finish()).show();
    }

    private void importImage(Uri uri) throws IOException {
        File temp = File.createTempFile("sprite-", ".png", activity.getCacheDir());
        Bitmap source = null;
        try {
            try (InputStream in = activity.getContentResolver().openInputStream(uri);
                    FileOutputStream out = new FileOutputStream(temp)) {
                if (in == null) throw new IOException("The selected file could not be opened.");
                byte[] header = new byte[PNG.length];
                for (int i = 0; i < header.length; i++) {
                    int value = in.read();
                    if (value < 0 || (byte) value != PNG[i]) throw new IOException("Choose a PNG image.");
                    header[i] = (byte) value;
                }
                out.write(header);
                byte[] buffer = new byte[16384];
                int used = header.length;
                for (int read; (read = in.read(buffer)) != -1;) {
                    used += read;
                    if (used > MAX_BYTES) throw new IOException("Choose a PNG under 8 MB.");
                    out.write(buffer, 0, read);
                }
            }
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(temp.getPath(), options);
            int w = options.outWidth, h = options.outHeight;
            if (w <= 0 || h <= 0 || h > 512 || w > (walk ? 6144 : 512))
                throw new IOException("Use an image up to 512 pixels per frame.");
            int frames = walk ? w / h : 1;
            if (walk && (w % h != 0 || frames < 2 || frames > 12))
                throw new IOException("The walk sheet needs 2–12 square frames side by side.");
            source = BitmapFactory.decodeFile(temp.getPath());
            if (source == null) throw new IOException("Android could not decode that PNG.");
            long stamp = System.currentTimeMillis();
            File output = image(stamp);
            while (output.exists()) output = image(++stamp);
            Bitmap sheet = Bitmap.createBitmap(TILE * frames, TILE, Bitmap.Config.ARGB_8888);
            try {
                android.graphics.Canvas canvas = new android.graphics.Canvas(sheet);
                int cellW = w / frames;
                float factor = Math.min(TILE / (float) cellW, TILE / (float) h);
                int width = Math.max(1, Math.round(cellW * factor));
                int height = Math.max(1, Math.round(h * factor));
                for (int frame = 0; frame < frames; frame++) {
                    android.graphics.Rect src = new android.graphics.Rect(frame * cellW, 0, (frame + 1) * cellW, h);
                    int left = frame * TILE + (TILE - width) / 2;
                    android.graphics.Rect dst = new android.graphics.Rect(left, TILE - height, left + width, TILE);
                    canvas.drawBitmap(source, src, dst, null);
                }
                try (FileOutputStream out = new FileOutputStream(output)) {
                    if (!sheet.compress(Bitmap.CompressFormat.PNG, 100, out)) throw new IOException("Could not write the PNG.");
                    out.getFD().sync();
                }
                writeIndex(stamp, frames);
            } catch (IOException | RuntimeException error) {
                output.delete();
                throw error;
            } finally {
                sheet.recycle();
            }
            cleanImages(output);
        } finally {
            if (source != null) source.recycle();
            temp.delete();
        }
    }

    private File image(long stamp) {
        return new File(activity.getFilesDir(), prefix + "_" + stamp + ".png");
    }

    private void writeIndex(long stamp, int frames) throws IOException {
        FileOutputStream out = index.startWrite();
        try {
            out.write((stamp + "\n" + frames + "\n").getBytes(StandardCharsets.US_ASCII));
            index.finishWrite(out);
        } catch (IOException | RuntimeException error) {
            index.failWrite(out);
            throw error;
        }
    }

    private void cleanImages(File keep) {
        File[] entries = activity.getFilesDir().listFiles();
        if (entries == null) return;
        for (File entry : entries) {
            String name = entry.getName();
            if (name.startsWith(prefix + "_") && name.endsWith(".png") && !entry.equals(keep)) entry.delete();
        }
    }
}
