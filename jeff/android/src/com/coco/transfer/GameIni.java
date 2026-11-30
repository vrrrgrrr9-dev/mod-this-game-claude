package com.coco.transfer;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Keeps the game's saved data as bytes while separating device login fields. */
final class GameIni {
    private static final String UTF8_BOM = "\u00ef\u00bb\u00bf";
    private final List<Line> lines = new ArrayList<>();

    private static final class Line {
        final String original;
        final String section;
        final String key;
        final String value;
        final boolean header;
        final boolean privateData;

        Line(String original, String section, String key, String value, boolean header,
                boolean privateData) {
            this.original = original;
            this.section = section;
            this.key = key;
            this.value = value;
            this.header = header;
            this.privateData = privateData;
        }
    }

    private static String normalized(String name) {
        return name.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]", "");
    }

    private static boolean privateSection(String section) {
        String name = normalized(section);
        return name.equals("account") || name.equals("onlineaccount")
            || name.equals("profileauth") || name.equals("auth") || name.equals("login")
            || name.startsWith("credential") || name.startsWith("session")
            || name.startsWith("googleplay") || name.startsWith("billing")
            || name.startsWith("purchase") || name.startsWith("oauth");
    }

    private static boolean privateKey(String key) {
        String name = normalized(key);
        // The stock game uses tagpwd for its online tag and nameid for online identity.
        return name.equals("nameid") || name.equals("accountid") || name.equals("userid")
            || name.equals("deviceid") || name.equals("tagpwd") || name.equals("pwd")
            || name.contains("password") || name.contains("passwd") || name.endsWith("pwd")
            || name.contains("token") || name.contains("credential") || name.contains("secret")
            || name.contains("cookie") || name.contains("receipt") || name.contains("apikey")
            || name.contains("sessionid") || name.contains("authorization")
            || name.equals("auth") || name.equals("adfree") || name.equals("noads");
    }

    /** The stock GameMaker INI uses ASCII structure and can have UTF-8 values. */
    private GameIni(byte[] bytes) throws IOException {
        String content = new String(bytes, StandardCharsets.ISO_8859_1);
        if (content.indexOf('\0') >= 0) throw new IOException("Unrecognized game save encoding.");
        String section = "";
        boolean privateSection = false;
        int headers = 0;
        for (String original : content.split("(?<=\\n)|(?<=\\r)(?!\\n)")) {
            String line = original.trim();
            if (lines.isEmpty() && line.startsWith(UTF8_BOM)) {
                line = line.substring(UTF8_BOM.length()).trim();
            }
            if (line.isEmpty() || line.startsWith(";") || line.startsWith("#")) {
                lines.add(new Line(original, section, "", "", false, privateSection));
                continue;
            }
            if (line.startsWith("[") && line.endsWith("]") && line.indexOf(']') == line.length() - 1) {
                section = line.substring(1, line.length() - 1).trim();
                if (section.isEmpty()) throw new IOException("A game save section is empty.");
                privateSection = privateSection(section);
                headers++;
                lines.add(new Line(original, section, "", "", true, privateSection));
                continue;
            }
            int equals = line.indexOf('=');
            if (equals <= 0 || section.isEmpty()) {
                throw new IOException("A game save entry has an unsupported format.");
            }
            String key = line.substring(0, equals).trim();
            if (key.isEmpty()) throw new IOException("A game save key is empty.");
            lines.add(new Line(original, section, key, line.substring(equals + 1).trim(),
                false, privateSection || privateKey(key)));
        }
        if (bytes.length > 0 && headers == 0) throw new IOException("No game save sections found.");
    }

    static byte[] portable(byte[] source) throws IOException {
        GameIni ini = new GameIni(source);
        StringBuilder out = new StringBuilder(source.length);
        boolean bom = ini.lines.size() > 0 && ini.lines.get(0).original.startsWith(UTF8_BOM);
        for (Line line : ini.lines) {
            if (!line.privateData) out.append(line.original);
        }
        if (bom && out.length() > 0 && out.indexOf(UTF8_BOM) != 0) out.insert(0, UTF8_BOM);
        return out.toString().getBytes(StandardCharsets.ISO_8859_1);
    }

    static byte[] retainDeviceFields(byte[] portable, byte[] previous) throws IOException {
        if (previous == null) return portable;
        Map<String, List<Line>> privateEntries = new LinkedHashMap<>();
        for (Line line : new GameIni(previous).lines) {
            if (line.privateData && !line.key.isEmpty()) {
                String section = line.section.toLowerCase(Locale.ROOT);
                List<Line> entries = privateEntries.get(section);
                if (entries == null) {
                    entries = new ArrayList<>();
                    privateEntries.put(section, entries);
                }
                entries.add(line);
            }
        }
        if (privateEntries.isEmpty()) return portable;
        GameIni target = new GameIni(portable == null ? new byte[0] : portable);
        StringBuilder out = new StringBuilder();
        for (Line line : target.lines) {
            out.append(line.original);
            if (line.header) {
                List<Line> entries = privateEntries.remove(line.section.toLowerCase(Locale.ROOT));
                if (entries != null) appendEntries(out, entries);
            }
        }
        for (List<Line> entries : privateEntries.values()) {
            newline(out);
            out.append('[').append(entries.get(0).section).append("]\n");
            appendEntries(out, entries);
        }
        return out.toString().getBytes(StandardCharsets.ISO_8859_1);
    }

    private static void newline(StringBuilder out) {
        if (out.length() > 0 && out.charAt(out.length() - 1) != '\n') out.append('\n');
    }

    private static void appendEntries(StringBuilder out, List<Line> entries) {
        newline(out);
        for (Line line : entries) {
            out.append(line.original);
            newline(out);
        }
    }

    static String profile(byte[] data) throws IOException {
        if (data == null) return "";
        Map<String, String> profile = new LinkedHashMap<>();
        StringBuilder custom = new StringBuilder();
        for (Line line : new GameIni(data).lines) {
            if (line.privateData || line.key.isEmpty()) continue;
            String section = normalized(line.section);
            String key = normalized(line.key);
            if (section.equals("player") || section.equals("plrstats")) {
                profile.put(key, display(line.value));
            }
            if (key.matches(".*points(hp|dmg|spd).*") && custom.length() < 3500) {
                custom.append(display(line.section)).append(" / ")
                    .append(display(line.key)).append("  ").append(display(line.value)).append('\n');
            }
        }
        StringBuilder out = new StringBuilder();
        add(out, "Profile", profile.get("name"));
        add(out, "Level", profile.get("level"));
        add(out, "XP", profile.get("exp"));
        add(out, "Money", profile.get("money"));
        add(out, "Matches", profile.get("matches"));
        add(out, "Wins", profile.get("wins"));
        if (custom.length() > 0) out.append("\nCustom character points\n").append(custom);
        return out.toString();
    }

    private static void add(StringBuilder out, String label, String value) {
        if (value != null && !value.isEmpty()) out.append(label).append("  ").append(value).append('\n');
    }

    private static String display(String value) {
        value = new String(value.getBytes(StandardCharsets.ISO_8859_1), StandardCharsets.UTF_8);
        value = value.replaceAll("[\\p{Cc}\\p{Cf}]", "").trim();
        if (value.length() >= 2 && value.startsWith("\"") && value.endsWith("\"")) {
            value = value.substring(1, value.length() - 1);
        }
        return value.length() > 100 ? value.substring(0, 100) : value;
    }
}
