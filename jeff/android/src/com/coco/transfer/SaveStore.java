package com.coco.transfer;

import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;

/** Installs a complete set of saved files with a private rollback journal. */
final class SaveStore {
    private final File files;
    private final File privateDir;

    SaveStore(File files, File privateDir) throws IOException {
        this.files = files.getCanonicalFile();
        this.privateDir = privateDir.getCanonicalFile();
        directory(this.files);
        directory(this.privateDir);
    }

    File workspaceFile(String name) throws IOException { return child(privateDir, name); }

    static final class Lease implements Closeable {
        private final RandomAccessFile file;
        private final FileLock lock;
        Lease(RandomAccessFile file, FileLock lock) { this.file = file; this.lock = lock; }
        @Override public void close() throws IOException {
            try { lock.release(); } finally { file.close(); }
        }
    }

    Lease acquire(boolean wait) throws IOException {
        RandomAccessFile file = new RandomAccessFile(workspaceFile("game.lock"), "rw");
        try {
            FileLock lock = wait ? file.getChannel().lock() : file.getChannel().tryLock();
            if (lock != null) return new Lease(file, lock);
            file.close();
            return null;
        } catch (IOException | RuntimeException error) {
            file.close();
            throw error;
        }
    }

    SaveBundle exportSave(String gameVersion) throws IOException {
        if (workspaceFile("active").exists()) throw new IOException("Wait until the save restore finishes.");
        Map<String, byte[]> snapshot = readSet(files);
        // The game is paused while the picker is open. Verify the set again in
        // case a last save finished in the background during the first read.
        File[] again = gameFiles(files);
        if (again.length != snapshot.size()) throw changed();
        for (File file : again) {
            if (!Arrays.equals(snapshot.get(file.getName()), readFile(file, SaveBundle.MAX_FILE_BYTES))) {
                throw changed();
            }
        }
        if (workspaceFile("active").exists()) throw changed();
        for (Map.Entry<String, byte[]> entry : snapshot.entrySet()) {
            if (SaveBundle.isIni(entry.getKey())) entry.setValue(GameIni.portable(entry.getValue()));
        }
        return new SaveBundle(snapshot, gameVersion, System.currentTimeMillis());
    }

    private static IOException changed() {
        return new IOException("The game is still writing a save. Wait a moment and try exporting again.");
    }

    boolean hasSave() throws IOException { return gameFiles(files).length > 0; }

    boolean hasUndo() throws IOException { return child(workspaceFile("undo"), "before").isDirectory(); }

    void restore(SaveBundle bundle) throws IOException {
        recover();
        Map<String, byte[]> before = readSet(files);
        Map<String, byte[]> imported = bundle.files();
        for (Map.Entry<String, byte[]> old : before.entrySet()) {
            String name = old.getKey();
            if (SaveBundle.isIni(name)) {
                byte[] retained = GameIni.retainDeviceFields(imported.get(name), old.getValue());
                if (retained != null) imported.put(name, retained);
            }
        }
        checkSizes(imported);
        replace(before, imported);
    }

    void undo() throws IOException {
        recover();
        if (!hasUndo()) throw new IOException("There is no previous local save to restore.");
        Map<String, byte[]> previous = readSet(child(workspaceFile("undo"), "before"));
        replace(readSet(files), previous);
    }

    /** Must be called while holding the game lease, before the runner can read saves. */
    void recover() throws IOException {
        File active = workspaceFile("active");
        if (active.exists()) {
            File before = child(active, "before");
            if (!before.isDirectory()) {
                removeTree(active);
            } else if (child(active, "committed").isFile()) {
                finishCommit(active);
            } else {
                writeSet(readSet(before), active);
                removeTree(active);
            }
        }
        removeTree(workspaceFile("staging"));
        removeTree(workspaceFile("retired"));
    }

    private void replace(Map<String, byte[]> before, Map<String, byte[]> imported) throws IOException {
        File staging = workspaceFile("staging");
        File active = workspaceFile("active");
        File original = child(staging, "before");
        directory(original);
        for (Map.Entry<String, byte[]> save : before.entrySet()) {
            writeFile(child(original, save.getKey()), save.getValue());
        }
        move(staging, active);
        try {
            writeSet(imported, active);
            File complete = child(active, "complete.tmp");
            writeFile(complete, new byte[]{1});
            move(complete, child(active, "committed"));
        } catch (IOException error) {
            try { recover(); } catch (IOException rollbackError) { error.addSuppressed(rollbackError); }
            throw error;
        }
        finishCommit(active);
    }

    private void finishCommit(File active) throws IOException {
        File undo = workspaceFile("undo");
        File retired = workspaceFile("retired");
        removeTree(retired);
        if (undo.exists()) move(undo, retired);
        move(active, undo);
        removeTree(retired);
    }

    private void writeSet(Map<String, byte[]> desired, File journal) throws IOException {
        checkSizes(desired);
        for (Map.Entry<String, byte[]> save : desired.entrySet()) {
            File temp = child(journal, "install.tmp");
            writeFile(temp, save.getValue());
            move(temp, child(files, save.getKey()));
        }
        for (File file : gameFiles(files)) {
            if (!desired.containsKey(file.getName()) && !file.delete()) {
                throw new IOException("Could not replace the local save set.");
            }
        }
    }

    private static void checkSizes(Map<String, byte[]> entries) throws IOException {
        int total = 0;
        if (entries.size() > SaveBundle.MAX_FILES) throw new IOException("Too many save files.");
        for (Map.Entry<String, byte[]> entry : entries.entrySet()) {
            int size = entry.getValue().length;
            total += size;
            if (!SaveBundle.isGameFile(entry.getKey()) || size > SaveBundle.MAX_FILE_BYTES
                    || total > SaveBundle.MAX_TOTAL_BYTES) {
                throw new IOException("The saved data exceeds the supported layout or size.");
            }
        }
    }

    private static Map<String, byte[]> readSet(File root) throws IOException {
        Map<String, byte[]> result = new TreeMap<>();
        int total = 0;
        for (File file : gameFiles(root)) {
            if (result.size() >= SaveBundle.MAX_FILES) throw new IOException("Too many save files.");
            byte[] data = readFile(file, Math.min(SaveBundle.MAX_FILE_BYTES, SaveBundle.MAX_TOTAL_BYTES - total));
            total += data.length;
            result.put(file.getName(), data);
        }
        return new LinkedHashMap<>(result);
    }

    private static File[] gameFiles(File root) throws IOException {
        File[] files = root.listFiles((directory, name) -> SaveBundle.isGameFile(name));
        if (files == null) throw new IOException("Could not read the game save folder.");
        for (File file : files) {
            if (!file.equals(file.getCanonicalFile()) || !file.isFile()) {
                throw new IOException("A game save path is not a regular file.");
            }
        }
        return files;
    }

    static byte[] readFile(File file, int limit) throws IOException {
        try (FileInputStream input = new FileInputStream(file);
                ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int count; (count = input.read(buffer)) != -1; ) {
                if (output.size() + count > limit) throw new IOException("A game save file is too large.");
                output.write(buffer, 0, count);
            }
            return output.toByteArray();
        }
    }

    static void writeFile(File file, byte[] bytes) throws IOException {
        try (FileOutputStream stream = new FileOutputStream(file)) {
            stream.write(bytes);
            stream.getFD().sync();
        }
    }

    private static File child(File directory, String name) throws IOException {
        File file = new File(directory, name);
        if (!file.getCanonicalFile().equals(file)) throw new IOException("Invalid save path.");
        return file;
    }

    private static void directory(File path) throws IOException {
        if (!path.isDirectory() && !path.mkdirs() && !path.isDirectory()) {
            throw new IOException("Could not prepare the save transfer folder.");
        }
    }

    private static void move(File from, File to) throws IOException {
        if (!from.renameTo(to)) throw new IOException("Could not commit a game save file.");
    }

    private static void removeTree(File path) throws IOException {
        if (!path.exists()) return;
        if (!path.equals(path.getCanonicalFile())) throw new IOException("Invalid recovery path.");
        if (path.isDirectory()) {
            File[] children = path.listFiles();
            if (children == null) throw new IOException("Could not read the save recovery copy.");
            for (File child : children) removeTree(child);
        }
        if (!path.delete()) throw new IOException("Could not clean up the save restore.");
    }
}
