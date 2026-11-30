package com.coco.transfer;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.SoundPool;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.widget.Toast;
import java.io.File;
import java.lang.ref.WeakReference;

/** Receives button taps from the game's Settings room on the Android main thread. */
public final class TransferBridge {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static WeakReference<Activity> current = new WeakReference<>(null);
    private static boolean registered;
    private static boolean refreshMedia;
    private static AlertDialog cheats;
    private static SoundPool speaker;
    private static int voiceSample;
    private static long lastVoice;
    private static native int nativeTakeAction();
    private static native void nativeSetCheats(int flags);
    private static native int nativeGetTheme();
    private static native void nativeFilesReady(String directory);
    private static native void nativeRefreshPhoto(boolean present);
    private static native void nativeVoiceReady(boolean ready);
    private static native int nativeTakeVoice();

    private static final Runnable POLL = new Runnable() {
        @Override public void run() {
            Activity activity = current.get();
            if (activity == null || activity.isDestroyed() || activity.isFinishing()) return;
            int operation = 0;
            try {
                if (!registered) {
                    Class<?> runner = Class.forName("com.yoyogames.runner.RunnerJNILib");
                    runner.getMethod("SetKeyValue", int.class, int.class, String.class)
                        .invoke(null, 0x574f5455, 0, null);
                    nativeSetCheats(ModSettings.mask(activity));
                    nativeFilesReady(activity.getFilesDir().getAbsolutePath());
                }
                operation = nativeTakeAction();
                registered = true;
                if (refreshMedia) {
                    refreshMedia = false;
                    refreshProfileMedia(activity);
                }
                if (speaker != null) playVoice(nativeTakeVoice());
            } catch (Exception | LinkageError error) {
                registered = false;
            }
            if (operation == 1 || operation == 2 || operation == TransferActivity.PROFILE_MEDIA ||
                CreatorSpritePicker.handles(operation)) {
                try {
                    Intent transfer = new Intent(activity, TransferActivity.class);
                    transfer.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    transfer.putExtra("operation", operation);
                    transfer.putExtra("menuTheme", nativeGetTheme());
                    activity.startActivity(transfer);
                } catch (RuntimeException error) {
                    Toast.makeText(activity, operation == TransferActivity.PROFILE_MEDIA
                        ? "Could not open Profile Media." : "Could not open account transfer.", Toast.LENGTH_SHORT).show();
                }
            } else if (operation == 3 && (cheats == null || !cheats.isShowing())) {
                cheats = ModSettings.show(activity, nativeGetTheme());
                cheats.setOnDismissListener(dialog -> cheats = null);
            } else if (operation == 6) {
                Toast.makeText(activity, "Could not save the extra character slots.", Toast.LENGTH_LONG).show();
            }
            MAIN.postDelayed(this, registered ? (speaker == null ? 100 : 45) : 800);
        }
    };

    private TransferBridge() {}

    private static void refreshProfileMedia(Activity activity) {
        File photo = new File(activity.getFilesDir(), ProfileMediaData.PHOTO);
        nativeRefreshPhoto(photo.isFile() && photo.length() <= ProfileMediaData.MAX_PHOTO_BYTES);
        stopVoice();
        File clip = new File(activity.getFilesDir(), ProfileMediaData.VOICE);
        if (!clip.isFile() || clip.length() > ProfileMediaData.MAX_VOICE_BYTES) return;
        try {
            AudioAttributes attributes = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build();
            speaker = new SoundPool.Builder().setAudioAttributes(attributes).setMaxStreams(1).build();
            speaker.setOnLoadCompleteListener((pool, sample, status) -> {
                if (speaker == pool && voiceSample == sample) {
                    if (status == 0) nativeVoiceReady(true);
                    else stopVoice();
                }
            });
            voiceSample = speaker.load(clip.getAbsolutePath(), 1);
            if (voiceSample == 0) stopVoice();
        } catch (RuntimeException error) {
            stopVoice();
        }
    }

    private static void playVoice(int request) {
        if (request <= 0 || voiceSample == 0) return;
        long now = SystemClock.uptimeMillis();
        if (now - lastVoice < 350) return;
        float volume = Math.min(1f, (request - 1) / 1000f);
        if (speaker.play(voiceSample, volume, volume, 1, 0, 1f) != 0) lastVoice = now;
    }

    private static void stopVoice() {
        if (registered) nativeVoiceReady(false);
        if (speaker != null) speaker.release();
        speaker = null;
        voiceSample = 0;
        lastVoice = 0;
    }

    static void applyCheats(Activity game, int flags) {
        nativeSetCheats(flags);
        ModSettings.save(game, flags);
    }

    public static void resume(Activity game) {
        current = new WeakReference<>(game);
        refreshMedia = true;
        MAIN.removeCallbacks(POLL);
        MAIN.post(POLL);
    }

    public static void pause(Activity game) {
        if (current.get() != game) return;
        MAIN.removeCallbacks(POLL);
        if (cheats != null) cheats.dismiss();
        stopVoice();
        current.clear();
    }
}
