package com.coco.transfer;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Shader;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaPlayer;
import android.net.Uri;
import android.util.AtomicFile;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** A local profile photo and voice, with Android's open and save pickers. */
final class ProfileMedia {
    private static final int PICK_PHOTO = 31, EXPORT_PHOTO = 32, PICK_VOICE = 33, EXPORT_VOICE = 34;
    private static final int MAX_IMAGE_INPUT = 12 * 1024 * 1024;
    private static final ExecutorService IO = Executors.newSingleThreadExecutor();
    private final Activity activity;
    private final int[] colors;
    private final File photo, voice;
    private MediaPlayer preview;

    ProfileMedia(Activity activity, int theme) {
        this.activity = activity;
        colors = ModSettings.palette(theme);
        photo = new File(activity.getFilesDir(), ProfileMediaData.PHOTO);
        voice = new File(activity.getFilesDir(), ProfileMediaData.VOICE);
    }

    void show() {
        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(colors[0]);
        LinearLayout content = new LinearLayout(activity);
        content.setPadding(dp(14), dp(10), dp(14), dp(10));
        content.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(content);
        TextView title = label("Profile Media", 22);
        title.setTextColor(colors[2]);
        content.addView(title);
        LinearLayout sections = new LinearLayout(activity);
        boolean landscape = activity.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        sections.setOrientation(landscape ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        content.addView(sections);
        LinearLayout picture = section(sections, landscape, "Profile photo");
        LinearLayout audio = section(sections, landscape, "Profile voice");
        if (photo.isFile() && photo.length() <= ProfileMediaData.MAX_PHOTO_BYTES) {
            Bitmap image = BitmapFactory.decodeFile(photo.getPath());
            if (image != null) {
                ImageView previewPhoto = new ImageView(activity);
                previewPhoto.setContentDescription("Current profile photo");
                previewPhoto.setImageBitmap(image);
                picture.addView(previewPhoto, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(74)));
            }
        }
        addButton(picture, "Import Photo", () -> open(false), true);
        addButton(picture, "Export Photo", () -> export(false), photo.isFile());
        addButton(picture, "Remove Photo", () -> confirmRemove(photo, "photo"), photo.isFile());
        TextView note = label("OGG, WAV, MP3, or M4A · up to 5 seconds", 14);
        audio.addView(note);
        addButton(audio, "Import Voice", () -> open(true), true);
        addButton(audio, "Preview Voice", this::playPreview, voice.isFile());
        addButton(audio, "Export Voice", () -> export(true), voice.isFile());
        addButton(audio, "Remove Voice", () -> confirmRemove(voice, "voice"), voice.isFile());
        addButton(content, "Done", activity::finish, true);
        activity.setContentView(scroll);
    }

    private LinearLayout section(LinearLayout parent, boolean landscape, String title) {
        LinearLayout body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setBackgroundColor(colors[1]);
        body.setPadding(dp(10), dp(8), dp(10), dp(8));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(
            landscape ? 0 : ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, landscape ? 1 : 0);
        layout.setMargins(dp(4), dp(8), dp(4), dp(4));
        parent.addView(body, layout);
        body.addView(label(title, 18));
        return body;
    }

    private TextView label(String text, int fontSize) {
        TextView label = new TextView(activity);
        label.setTextColor(Color.WHITE);
        label.setTextSize(fontSize);
        label.setText(text);
        label.setGravity(Gravity.CENTER);
        return label;
    }

    private void addButton(LinearLayout parent, String text, Runnable action, boolean enabled) {
        Button button = new Button(activity);
        button.setText(text);
        button.setEnabled(enabled);
        button.setOnClickListener(view -> action.run());
        parent.addView(button);
    }

    private int dp(int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private void open(boolean audio) {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType(audio ? "audio/*" : "image/*");
        launch(picker, audio ? PICK_VOICE : PICK_PHOTO);
    }

    private void export(boolean audio) {
        try {
            ProfileMediaData.VoiceFormat format = audio ? ProfileMediaData.voiceFormat(voice) : null;
            Intent picker = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType(audio ? format.mime : "image/png")
                .putExtra(Intent.EXTRA_TITLE, audio ? "WOTU-voice." + format.extension : "WOTU-profile.png");
            launch(picker, audio ? EXPORT_VOICE : EXPORT_PHOTO);
        } catch (IOException error) {
            message(error.getMessage());
        }
    }

    private void launch(Intent picker, int request) {
        stop();
        try {
            activity.startActivityForResult(picker, request);
        } catch (RuntimeException error) {
            message("Android could not open the file picker.");
        }
    }

    void result(int request, int result, Intent data) {
        if (result != Activity.RESULT_OK || data == null || data.getData() == null) return;
        if (request < PICK_PHOTO || request > EXPORT_VOICE) return;
        Uri uri = data.getData();
        boolean audio = request == PICK_VOICE || request == EXPORT_VOICE;
        boolean importing = request == PICK_VOICE || request == PICK_PHOTO;
        File file = audio ? voice : photo;
        TextView busy = label(importing ? "Importing…" : "Exporting…", 18);
        busy.setBackgroundColor(colors[0]);
        activity.setContentView(busy);
        IO.execute(() -> {
            try {
                if (importing) importMedia(uri, file, audio);
                else exportMedia(uri, file, audio);
                complete(importing ? (audio ? "Profile voice imported." : "Profile photo applied.") : "File exported.");
            } catch (IOException | RuntimeException error) {
                complete(error instanceof IOException ? error.getMessage() : "Android could not open this file.");
            }
        });
    }

    private void importMedia(Uri uri, File target, boolean audio) throws IOException {
        File temporary = File.createTempFile("profile-media-", ".tmp", activity.getCacheDir());
        try {
            try (InputStream in = activity.getContentResolver().openInputStream(uri);
                 FileOutputStream out = new FileOutputStream(temporary)) {
                copy(in, out, audio ? ProfileMediaData.MAX_VOICE_BYTES : MAX_IMAGE_INPUT);
            }
            if (audio) validateVoice(temporary);
            AtomicFile atomic = new AtomicFile(target);
            FileOutputStream out = atomic.startWrite();
            boolean success = false;
            try {
                if (audio) {
                    try (InputStream in = new FileInputStream(temporary)) {
                        copy(in, out, ProfileMediaData.MAX_VOICE_BYTES);
                    }
                } else {
                    savePhoto(temporary, out);
                }
                out.getFD().sync();
                success = true;
            } finally {
                if (success) atomic.finishWrite(out); else atomic.failWrite(out);
            }
        } finally {
            temporary.delete();
        }
    }

    private static void validateVoice(File file) throws IOException {
        ProfileMediaData.voiceFormat(file);
        MediaExtractor tracks = new MediaExtractor();
        try {
            tracks.setDataSource(file.getPath());
            boolean usable = false;
            for (int i = 0; i < tracks.getTrackCount(); i++) {
                MediaFormat track = tracks.getTrackFormat(i);
                String mime = track.getString(MediaFormat.KEY_MIME);
                if (mime == null || !mime.startsWith("audio/")) continue;
                long length = track.containsKey(MediaFormat.KEY_DURATION) ? track.getLong(MediaFormat.KEY_DURATION) : 0;
                int rate = track.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                int channels = track.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                usable |= length > 0 && length <= 5_000_000 && rate > 0 && rate <= 48_000
                    && channels >= 1 && channels <= 2;
            }
            if (!usable) throw new IOException("Use a voice clip up to 5 seconds at 48 kHz or less, in mono or stereo.");
        } catch (RuntimeException error) {
            throw new IOException("Android could not read this voice clip.", error);
        } finally {
            tracks.release();
        }
    }

    private static void savePhoto(File source, OutputStream out) throws IOException {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(source.getPath(), options);
        if (options.outWidth < 1 || options.outHeight < 1) throw new IOException("Choose a readable image.");
        int size = ProfileMediaData.PHOTO_SIZE;
        options.inJustDecodeBounds = false;
        options.inSampleSize = 1;
        int longest = Math.max(options.outWidth, options.outHeight);
        while (longest / options.inSampleSize > 1024) options.inSampleSize *= 2;
        Bitmap original = BitmapFactory.decodeFile(source.getPath(), options);
        if (original == null) throw new IOException("Android could not decode the image.");
        Bitmap cropped = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        try {
            BitmapShader shader = new BitmapShader(original, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
            float scale = (float) size / Math.min(original.getWidth(), original.getHeight());
            Matrix transform = new Matrix();
            transform.setScale(scale, scale);
            transform.postTranslate((size - original.getWidth() * scale) / 2,
                (size - original.getHeight() * scale) / 2);
            shader.setLocalMatrix(transform);
            Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
            paint.setShader(shader);
            new Canvas(cropped).drawCircle(size / 2f, size / 2f, size / 2f, paint);
            if (!cropped.compress(Bitmap.CompressFormat.PNG, 100, out)) throw new IOException("The photo could not be saved.");
        } finally {
            original.recycle();
            cropped.recycle();
        }
    }

    private void exportMedia(Uri uri, File source, boolean audio) throws IOException {
        try (InputStream in = new FileInputStream(source);
             OutputStream out = activity.getContentResolver().openOutputStream(uri, "wt")) {
            if (out == null) throw new IOException("The selected location could not create a file.");
            copy(in, out, audio ? ProfileMediaData.MAX_VOICE_BYTES : ProfileMediaData.MAX_PHOTO_BYTES);
        }
    }

    private static void copy(InputStream in, OutputStream out, int limit) throws IOException {
        if (in == null) throw new IOException("The selected file could not be opened.");
        byte[] buffer = new byte[8192];
        int total = 0;
        int read;
        while ((read = in.read(buffer)) != -1) {
            total += read;
            if (total > limit) throw new IOException("This file is too large.");
            out.write(buffer, 0, read);
        }
        if (total == 0) throw new IOException("The selected file is empty.");
    }

    private void confirmRemove(File file, String label) {
        new AlertDialog.Builder(activity).setTitle("Remove profile " + label + "?")
            .setNegativeButton("Cancel", null).setPositiveButton("Remove", (dialog, which) -> {
                stop();
                new AtomicFile(file).delete();
                show();
            }).show();
    }

    private void playPreview() {
        stop();
        MediaPlayer player = new MediaPlayer();
        preview = player;
        try (FileInputStream in = new FileInputStream(voice)) {
            player.setDataSource(in.getFD());
            player.setOnPreparedListener(ready -> {
                if (preview == ready) ready.start();
            });
            player.setOnCompletionListener(ready -> stop());
            player.setOnErrorListener((failed, what, extra) -> {
                stop();
                message("Android could not play this clip.");
                return true;
            });
            player.prepareAsync();
        } catch (IOException | RuntimeException error) {
            stop();
            message("Android could not play this clip.");
        }
    }

    void stop() {
        if (preview == null) return;
        preview.release();
        preview = null;
    }

    private void complete(String text) {
        activity.runOnUiThread(() -> {
            if (activity.isFinishing() || activity.isDestroyed()) return;
            show();
            message(text);
        });
    }

    private void message(String text) {
        Toast.makeText(activity, text, Toast.LENGTH_LONG).show();
    }
}
