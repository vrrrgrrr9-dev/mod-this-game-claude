package com.GamerMind.Warriors_of_the_Universe_CocoV3;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.os.Bundle;
import com.coco.transfer.GameSaveSession;
import com.coco.transfer.TransferBridge;

/** Installs reporting before providers or the native library can fail. */
public final class CocoApplication extends RunnerApplication {
    private boolean transferProcess;

    @Override protected void attachBaseContext(Context base) {
        super.attachBaseContext(base);
        transferProcess = GameSaveSession.isTransferProcess(this);
        if (!transferProcess) StartupReport.prepare(this);
    }

    @Override public void onCreate() {
        if (transferProcess) return;
        try {
            GameSaveSession.openGame(this);
        } catch (Exception error) {
            StartupReport.fail("The local save recovery could not finish.", error);
            return;
        }
        if (StartupReport.report != null) return;
        StartupReport.stage("Loading libyoyo.so and native JNI entry points");
        try {
            super.onCreate();
            Class<?> runner = Class.forName("com.yoyogames.runner.RunnerJNILib");
            if (runner.getField("ms_loadLibraryFailed").getBoolean(null)) {
                StartupReport.fail("The game runner could not load libyoyo.so.\n\n" +
                    StartupReport.ownLog(), null);
                return;
            }
        } catch (Throwable error) {
            StartupReport.fail("Java failure during native library initialization", error);
            return;
        }
        registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
            private boolean game(Activity activity) {
                return activity.getClass().getName().equals(
                    "com.GamerMind.Warriors_of_the_Universe_CocoV3.RunnerActivity");
            }
            public void onActivityCreated(Activity a, Bundle b) {
                if (game(a)) {
                    GameSaveSession.rememberActivity(a);
                    StartupReport.stage("Game activity created; preparing graphics");
                }
            }
            public void onActivityResumed(Activity a) {
                if (game(a)) {
                    StartupReport.stage("Game activity resumed; renderer or game initialization");
                    TransferBridge.resume(a);
                }
            }
            public void onActivityStarted(Activity a) {}
            public void onActivityPaused(Activity a) { if (game(a)) TransferBridge.pause(a); }
            public void onActivityStopped(Activity a) {}
            public void onActivitySaveInstanceState(Activity a, Bundle b) {}
            public void onActivityDestroyed(Activity a) { if (game(a)) TransferBridge.pause(a); }
        });
        StartupReport.stage("Preparing game activity");
    }
}
