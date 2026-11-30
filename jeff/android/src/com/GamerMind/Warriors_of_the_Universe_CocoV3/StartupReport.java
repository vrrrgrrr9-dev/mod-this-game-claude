package com.GamerMind.Warriors_of_the_Universe_CocoV3;

import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Process;
import android.util.Log;
import java.io.*;
import java.util.Date;
import java.util.List;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

final class StartupReport {
    private static int VERSION = 2008015;
    static final String PACKAGE = "com.GamerMind.Warriors_of_the_Universe_CocoV3";
    static volatile String report;
    private static Context context;
    private static SharedPreferences prefs;
    private static volatile String phase = "Application setup";
    private static final int LIMIT = 160 * 1024;

    static void prepare(Context base) {
        context = base;
        try {
            VERSION = base.getPackageManager().getPackageInfo(base.getPackageName(), 0).versionCode;
        } catch (android.content.pm.PackageManager.NameNotFoundException ignored) {}
        prefs = base.getSharedPreferences("coco_startup_v1", Context.MODE_PRIVATE);
        boolean sameBuild = prefs.getInt("version", 0) == VERSION;
        boolean retry = prefs.getBoolean("retry", false);
        if (sameBuild && !retry) {
            String saved = prefs.getString("failure", null);
            if (saved != null) report = saved;
            else if (Build.VERSION.SDK_INT >= 30) {
                try { report = ExitHistory.previous(base, prefs); }
                catch (Throwable ignored) {}
            }
        }
        if (report != null) {
            prefs.edit().putString("failure", report).commit();
            return;
        }
        // A new attempt never inherits a trace from an older build or crash.
        new File(base.getFilesDir(), "coco_native_trace.pb").delete();
        new File(base.getFilesDir(), "coco_native_trace.txt").delete();
        new File(base.getFilesDir(), "coco_crash_report.zip").delete();
        prefs.edit().clear().putInt("version", VERSION)
            .putInt("pid", Process.myPid()).putLong("start", System.currentTimeMillis())
            .putString("stage", phase).commit();
        final Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            public void uncaughtException(Thread thread, Throwable error) {
                try { fail("Uncaught Java exception on thread " + thread.getName(), error); }
                catch (Throwable ignored) {}
                if (previous != null) previous.uncaughtException(thread, error);
                Process.killProcess(Process.myPid());
                System.exit(10);
            }
        });
    }

    static void stage(String value) {
        phase = value;
        if (prefs != null) prefs.edit().putString("stage", value).commit();
    }

    static String header(String stage, long started, int pid) {
        return "WOTU Coco startup report — build " + VERSION + "\n\n" +
            "Package: " + PACKAGE + "\n" +
            "Device: " + Build.MANUFACTURER + " " + Build.MODEL + "\n" +
            "Android: " + Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + ")\n" +
            "ABIs: " + java.util.Arrays.toString(Build.SUPPORTED_ABIS) + "\n" +
            "Launch PID: " + pid + "\n" +
            "Launch time: " + new Date(started) + "\n" +
            "Last recorded stage: " + stage + "\n\n";
    }

    static void fail(String message, Throwable error) {
        String text = header(phase, prefs.getLong("start", 0), Process.myPid()) + message;
        if (error != null) text += "\n\n" + Log.getStackTraceString(error);
        if (text.length() > LIMIT) text = text.substring(0, LIMIT);
        report = text;
        prefs.edit().putString("failure", text).commit();
    }

    static String ownLog() {
        java.lang.Process child = null;
        try {
            child = new ProcessBuilder("/system/bin/logcat", "-d", "--pid=" + Process.myPid(),
                "-t", "250", "-v", "threadtime").redirectErrorStream(true).start();
            if (!child.waitFor(2, TimeUnit.SECONDS)) {
                child.destroy();
                return "The runner caught a linker error; logcat collection timed out.";
            }
            return new String(readBounded(child.getInputStream(), LIMIT), "UTF-8");
        } catch (Throwable error) {
            return "The runner caught a linker error. Logcat unavailable: " + error;
        } finally {
            if (child != null) child.destroy();
        }
    }

    static byte[] readBounded(InputStream in, int limit) throws IOException {
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int count;
            while (out.size() < limit && (count = in.read(buffer, 0,
                    Math.min(buffer.length, limit - out.size()))) > 0) {
                out.write(buffer, 0, count);
            }
            return out.toByteArray();
        } finally { in.close(); }
    }

    static File archive() throws IOException {
        File target = new File(context.getFilesDir(), "coco_crash_report.zip");
        try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(target))) {
            zip.putNextEntry(new ZipEntry("startup_report.txt"));
            zip.write((report == null ? "No recorded failure" : report).getBytes("UTF-8"));
            zip.closeEntry();
            for (String name : new String[]{"coco_native_trace.pb", "coco_native_trace.txt"}) {
                File trace = new File(context.getFilesDir(), name);
                if (trace.isFile()) {
                    zip.putNextEntry(new ZipEntry(name));
                    zip.write(readBounded(new FileInputStream(trace), 4 * 1024 * 1024));
                    zip.closeEntry();
                }
            }
        }
        return target;
    }

    static void allowRetry() {
        prefs.edit().putBoolean("retry", true).remove("failure").commit();
    }

    /** Kept separate so Android 6-10 need not resolve API 30 classes. */
    private static final class ExitHistory {
        static String previous(Context base, SharedPreferences prefs) throws IOException {
            int failedPid = prefs.getInt("pid", -1);
            long start = prefs.getLong("start", 0);
            if (failedPid <= 0 || start <= 0) return null;
            ActivityManager manager = (ActivityManager) base.getSystemService(Context.ACTIVITY_SERVICE);
            List<ApplicationExitInfo> exits = manager.getHistoricalProcessExitReasons(
                base.getPackageName(), failedPid, 8);
            for (ApplicationExitInfo exit : exits) {
                int reason = exit.getReason();
                if (exit.getPid() != failedPid || exit.getTimestamp() < start ||
                        (reason != ApplicationExitInfo.REASON_CRASH &&
                         reason != ApplicationExitInfo.REASON_CRASH_NATIVE)) continue;
                String text = header(prefs.getString("stage", "Unknown"), start, failedPid) +
                    "Android exit reason: " + (reason == ApplicationExitInfo.REASON_CRASH_NATIVE ?
                        "NATIVE_CRASH" : "JAVA_CRASH") + " (" + reason + ")\n" +
                    "Signal / exit status: " + exit.getStatus() + "\n" +
                    "Exit time: " + new Date(exit.getTimestamp()) + "\n" +
                    "Description: " + exit.getDescription() + "\n";
                try {
                    InputStream stream = exit.getTraceInputStream();
                    if (stream != null) {
                        // Android 12+ native crash traces use tombstone protobuf format.
                        String name = reason == ApplicationExitInfo.REASON_CRASH_NATIVE ?
                            "coco_native_trace.pb" : "coco_native_trace.txt";
                        byte[] trace = readBounded(stream, 4 * 1024 * 1024);
                        try (OutputStream out = new FileOutputStream(new File(base.getFilesDir(), name))) {
                            out.write(trace);
                        }
                        text += "\nA " + trace.length + "-byte trace is included in Share report.\n";
                    }
                } catch (Throwable error) {
                    text += "\nNative trace unavailable: " + error + "\n";
                }
                return text;
            }
            return null;
        }
    }
}
