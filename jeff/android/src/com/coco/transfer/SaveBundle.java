package com.coco.transfer;

import android.util.Base64;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;

/** Streaming, versioned TXT envelope for files in the verified game save layout. */
final class SaveBundle {
    static final String MAIN_SAVE = "wuogamesave.ini";
    private static final String FORMAT = "WOTU ACCOUNT DATA 1";
    private static final String SCHEMA = "wotu-ini-map-v2";
    static final int MAX_FILE_BYTES = 8 * 1024 * 1024;
    static final int MAX_TOTAL_BYTES = 24 * 1024 * 1024;
    static final int MAX_FILES = 256;
    private static final Pattern GAME_VERSION = Pattern.compile("[0-9A-Za-z._+-]{1,40}");
    private static final Pattern MAP = Pattern.compile("v2_custom_map_[0-9]{1,6}\\.dat");
    private static final Pattern AVATAR = Pattern.compile("wotu_avatar[0-9]{0,6}\\.dat");
    private static final Pattern HASH = Pattern.compile("[a-f0-9]{64}");
    private static final Pattern ENCODED = Pattern.compile("[A-Za-z0-9+/]+={0,2}");
    private final Map<String, byte[]> files;
    final String gameVersion;
    final long exportedAt;

    SaveBundle(Map<String, byte[]> files, String gameVersion, long exportedAt) throws IOException {
        validate(files);
        if (!GAME_VERSION.matcher(gameVersion).matches()) throw new IOException("Invalid game version.");
        this.files = new LinkedHashMap<>(files);
        this.gameVersion = gameVersion;
        this.exportedAt = exportedAt;
    }

    Map<String, byte[]> files() { return new LinkedHashMap<>(files); }

    static boolean isGameFile(String name) {
        return name.equals(MAIN_SAVE) || name.equals("wotu_clowntask.ini")
            || name.equals("hiscore.dat") || name.equals("mutedplayers.dat")
            || name.equals("mutedplayersnames.dat") || MAP.matcher(name).matches()
            || AVATAR.matcher(name).matches() || ProfileMediaData.SLOTS.equals(name)
            || ProfileMediaData.PHOTO.equals(name) || ProfileMediaData.VOICE.equals(name)
            || CreatorSaveData.isGameFile(name);
    }

    static boolean isIni(String name) { return name.endsWith(".ini"); }

    static void validate(Map<String, byte[]> files) throws IOException {
        if (files.isEmpty()) throw new IOException("No local game progress is saved yet.");
        if (files.size() > MAX_FILES) throw new IOException("Too many game save files.");
        long size = 0;
        for (Map.Entry<String, byte[]> file : files.entrySet()) {
            if (!isGameFile(file.getKey())) throw new IOException("Unexpected save filename.");
            int length = file.getValue().length;
            size += length;
            if (length > MAX_FILE_BYTES || size > MAX_TOTAL_BYTES) {
                throw new IOException("The saved data is larger than this transfer supports.");
            }
            ProfileMediaData.validate(file.getKey(), file.getValue());
            if (isIni(file.getKey()) && !Arrays.equals(file.getValue(), GameIni.portable(file.getValue()))) {
                throw new IOException("The backup contains a private sign-in field.");
            }
        }
        CreatorSaveData.validate(files);
    }

    void write(OutputStream destination) throws IOException {
        BufferedWriter out = new BufferedWriter(new OutputStreamWriter(destination, StandardCharsets.US_ASCII));
        out.write(FORMAT + "\nSave layout: " + SCHEMA + "\nGame version: " + gameVersion
            + "\nExported: " + exportedAt + "\nFiles: " + files.size() + "\n");
        for (Map.Entry<String, byte[]> file : files.entrySet()) {
            byte[] data = file.getValue();
            out.write("\nFile: " + file.getKey() + "\nBytes: " + data.length + "\nSHA256: "
                + digest(data) + "\n");
            String encoded = Base64.encodeToString(data, Base64.NO_WRAP);
            for (int i = 0; i < encoded.length(); i += 76) {
                out.write(encoded, i, Math.min(76, encoded.length() - i));
                out.newLine();
            }
            out.write("End file\n");
        }
        out.write("End account data\n");
        out.flush();
    }

    static SaveBundle read(InputStream source) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(source, StandardCharsets.UTF_8));
        String heading = line(in);
        if (!FORMAT.equals(heading) && !("\ufeff" + FORMAT).equals(heading)) {
            throw new IOException("Choose an account data TXT exported by this mod.");
        }
        if (!SCHEMA.equals(field(in, "Save layout: "))) {
            throw new IOException("This backup needs a port for its game save layout.");
        }
        String gameVersion = field(in, "Game version: ");
        long exported = number(field(in, "Exported: "), 1, Long.MAX_VALUE);
        int count = (int) number(field(in, "Files: "), 1, MAX_FILES);
        int total = 0;
        Map<String, byte[]> files = new LinkedHashMap<>();
        for (int i = 0; i < count; i++) {
            require("", line(in));
            String name = field(in, "File: ");
            if (!isGameFile(name) || files.containsKey(name)) {
                throw new IOException("The backup has an invalid or duplicate save filename.");
            }
            int length = (int) number(field(in, "Bytes: "), 0, MAX_FILE_BYTES);
            total += length;
            if (total > MAX_TOTAL_BYTES) throw new IOException("The backup is too large.");
            String hash = field(in, "SHA256: ");
            if (!HASH.matcher(hash).matches()) throw new IOException("Invalid file checksum.");
            int encodedLength = 4 * ((length + 2) / 3);
            StringBuilder encoded = new StringBuilder(encodedLength);
            for (int remaining = encodedLength; remaining > 0; ) {
                String slice = line(in);
                int expected = Math.min(76, remaining);
                if (slice == null || slice.length() != expected || !ENCODED.matcher(slice).matches()) {
                    throw new IOException("The TXT file is incomplete or its data was changed.");
                }
                if (remaining > 76 && slice.indexOf('=') >= 0) throw new IOException("Invalid file payload.");
                encoded.append(slice);
                remaining -= expected;
            }
            require("End file", line(in));
            byte[] data;
            try {
                data = Base64.decode(encoded.toString(), Base64.NO_WRAP);
            } catch (IllegalArgumentException error) {
                throw new IOException("Invalid file payload.", error);
            }
            if (data.length != length || !digest(data).equals(hash)) {
                throw new IOException("The TXT file failed its integrity check.");
            }
            files.put(name, data);
        }
        require("End account data", line(in));
        if (line(in) != null) throw new IOException("Extra content after the backup.");
        return new SaveBundle(files, gameVersion, exported);
    }

    /** Avoid allocating an unbounded line when selecting an unrelated document. */
    private static String line(BufferedReader in) throws IOException {
        StringBuilder value = new StringBuilder();
        for (int ch; (ch = in.read()) != -1; ) {
            if (ch == '\n') {
                int last = value.length() - 1;
                if (last >= 0 && value.charAt(last) == '\r') value.setLength(last);
                return value.toString();
            }
            if (value.length() >= 512) throw new IOException("A backup line is too long.");
            value.append((char) ch);
        }
        return value.length() == 0 ? null : value.toString();
    }

    private static String field(BufferedReader in, String prefix) throws IOException {
        String line = line(in);
        if (line == null || !line.startsWith(prefix)) throw new IOException("Invalid or incomplete TXT backup.");
        return line.substring(prefix.length());
    }

    private static void require(String expected, String actual) throws IOException {
        if (!expected.equals(actual)) throw new IOException("Invalid or incomplete TXT backup.");
    }

    private static long number(String value, long min, long max) throws IOException {
        try {
            if (!value.matches("[0-9]{1,19}")) throw new NumberFormatException();
            long number = Long.parseLong(value);
            if (number < min || number > max) throw new NumberFormatException();
            return number;
        } catch (NumberFormatException error) {
            throw new IOException("Invalid value in the TXT backup.", error);
        }
    }

    private static String digest(byte[] data) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(data);
            char[] result = new char[hash.length * 2];
            char[] digits = "0123456789abcdef".toCharArray();
            for (int i = 0; i < hash.length; i++) {
                int value = hash[i] & 255;
                result[i * 2] = digits[value >>> 4];
                result[i * 2 + 1] = digits[value & 15];
            }
            return new String(result);
        } catch (NoSuchAlgorithmException error) {
            throw new AssertionError(error);
        }
    }

    String preview() throws IOException {
        StringBuilder out = new StringBuilder("Game version  ").append(gameVersion)
            .append("\nSaved  ").append(new Date(exportedAt)).append("\n\n");
        out.append(GameIni.profile(files.get(MAIN_SAVE)));
        out.append("\nSave files  ").append(files.size()).append('\n');
        for (String name : files.keySet()) out.append(name).append('\n');
        return out.toString();
    }
}
