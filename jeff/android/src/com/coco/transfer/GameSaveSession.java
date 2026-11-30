package com.coco.transfer;

import android.app.Activity;
import android.app.Application;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.lang.ref.WeakReference;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** A separate activity process can commit files only after the game lets go. */
public final class GameSaveSession {
    private static final String TOOL_PROCESS = ":save_transfer";
    private static final String NONCE = "request";
    private static final String REQUEST = "restore.request";
    private static SaveStore.Lease runningGame;
    private static WeakReference<Activity> gameActivity = new WeakReference<>(null);

    private GameSaveSession() {}

    public static boolean isTransferProcess(Context context) {
        String processName = null;
        if (Build.VERSION.SDK_INT >= 28) {
            processName = Application.getProcessName();
        } else {
            try (FileInputStream in = new FileInputStream("/proc/self/cmdline")) {
                byte[] data = new byte[256];
                int count = in.read(data);
                int end = 0;
                while (end < count && data[end] != 0) end++;
                processName = new String(data, 0, end, StandardCharsets.UTF_8);
            } catch (IOException ignored) {}
        }
        return (context.getPackageName() + TOOL_PROCESS).equals(processName);
    }

    static SaveStore store(Context context) throws IOException {
        return new SaveStore(context.getFilesDir(), new File(context.getNoBackupFilesDir(), "account-transfer"));
    }

    private static String action(Context context) {
        return context.getPackageName() + ".CLOSE_FOR_ACCOUNT_TRANSFER";
    }

    public static void openGame(Context context) throws IOException {
        final SaveStore store = store(context);
        runningGame = store.acquire(true);
        store.recover();
        BroadcastReceiver closeReceiver = new BroadcastReceiver() {
            @Override public void onReceive(Context receiverContext, Intent intent) {
                if (!action(receiverContext).equals(intent.getAction())) return;
                try {
                    File request = store.workspaceFile(REQUEST);
                    if (!request.isFile()) return;
                    String expected = new String(SaveStore.readFile(request, 64), StandardCharsets.US_ASCII);
                    if (!expected.equals(intent.getStringExtra(NONCE))) return;
                } catch (IOException error) { return; }
                Activity game = gameActivity.get();
                if (game != null && !game.isFinishing()) game.finishAndRemoveTask();
                new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
                    @Override public void run() { Process.killProcess(Process.myPid()); }
                }, 400);
            }
        };
        IntentFilter filter = new IntentFilter(action(context));
        if (Build.VERSION.SDK_INT >= 33) {
            context.registerReceiver(closeReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            context.registerReceiver(closeReceiver, filter,
                context.getPackageName() + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION", null);
        }
    }

    public static void rememberActivity(Activity activity) {
        gameActivity = new WeakReference<>(activity);
    }

    static void restore(Context context, SaveBundle bundle, boolean undo) throws IOException {
        SaveStore store = store(context);
        SaveStore.Lease lease = store.acquire(false);
        if (lease != null) {
            try (SaveStore.Lease acquired = lease) {
                if (undo) store.undo(); else store.restore(bundle);
            }
            return;
        }

        File request = store.workspaceFile(REQUEST);
        String nonce = UUID.randomUUID().toString();
        SaveStore.writeFile(request, nonce.getBytes(StandardCharsets.US_ASCII));
        try {
            Intent close = new Intent(action(context)).setPackage(context.getPackageName()).putExtra(NONCE, nonce);
            for (int attempt = 0; attempt < 70; attempt++) {
                if (attempt % 10 == 0) context.sendBroadcast(close);
                try {
                    Thread.sleep(75);
                } catch (InterruptedException error) {
                    Thread.currentThread().interrupt();
                    throw new IOException("The account restore was interrupted.", error);
                }
                lease = store.acquire(false);
                if (lease != null) {
                    try (SaveStore.Lease acquired = lease) {
                        if (undo) store.undo(); else store.restore(bundle);
                    }
                    return;
                }
            }
            throw new IOException("The game did not close for the restore. Open Settings and try again.");
        } finally {
            request.delete();
        }
    }
}
