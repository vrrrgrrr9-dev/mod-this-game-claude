package com.coco.transfer;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.regex.Pattern;

/** Sidecars belonging to the custom forms in the native save. */
final class CreatorSaveData {
    private static final Pattern NUMBERS =
        Pattern.compile("creator_(layers|moves|combos|body|walk)_[0-9]{4}\\.dat");
    private static final Pattern PNG =
        Pattern.compile("creator_(body|walk)_[0-9]{4}_[0-9]{13}\\.png");
    private static final int[] LAYER_STYLES = {34, 32, 20, 34, 26, 101, 59, 88, 45, 48, 21};
    private static final int FRAME_SIZE = 64;

    static boolean isGameFile(String name) {
        return NUMBERS.matcher(name).matches() || PNG.matcher(name).matches();
    }

    static void validate(Map<String, byte[]> files) throws IOException {
        for (Map.Entry<String, byte[]> entry : files.entrySet()) {
            String name = entry.getKey();
            byte[] data = entry.getValue();
            if (NUMBERS.matcher(name).matches()) {
                if (name.startsWith("creator_layers_")) {
                    long[] layers = read(data, LAYER_STYLES.length * 3);
                    for (int i = 0; i < LAYER_STYLES.length; i++) {
                        if (layers[3 * i] >= LAYER_STYLES[i] ||
                            layers[3 * i + 1] > 4095 || layers[3 * i + 2] > 4095)
                            throw invalid();
                    }
                } else if (name.startsWith("creator_moves_")) {
                    for (long pick : read(data, 6)) {
                        if (pick > 255) throw invalid();
                    }
                } else if (name.startsWith("creator_combos_")) {
                    if (read(data, 1)[0] > 8) throw invalid();
                } else {
                    long[] index = read(data, 2);
                    if (index[0] == 0 && index[1] == 0) continue;
                    boolean body = name.startsWith("creator_body_");
                    if (index[0] < 1000000000000L || index[0] > 9999999999999L ||
                        (body ? index[1] != 1 : index[1] < 2 || index[1] > 12))
                        throw invalid();
                    String image = name.substring(0, name.length() - 4) + "_" + index[0] + ".png";
                    byte[] png = files.get(image);
                    if (png == null || !ProfileMediaData.isPngSize(png, (int) index[1] * FRAME_SIZE, FRAME_SIZE))
                        throw new IOException("The backup is missing a Creator sprite or its frame sizes changed.");
                }
            } else if (PNG.matcher(name).matches()) {
                int first = name.startsWith("creator_body_") ? 1 : 2;
                int last = first == 1 ? 1 : 12;
                boolean valid = false;
                for (int frames = first; frames <= last; frames++) {
                    if (ProfileMediaData.isPngSize(data, frames * FRAME_SIZE, FRAME_SIZE)) {
                        valid = true;
                        break;
                    }
                }
                if (!valid || data.length > 1024 * 1024) throw invalid();
            }
        }
    }

    private static long[] read(byte[] data, int count) throws IOException {
        if (data.length > 512) throw invalid();
        String[] parts = new String(data, StandardCharsets.US_ASCII).trim().split("\\s+");
        if (parts.length != count) throw invalid();
        long[] result = new long[count];
        for (int i = 0; i < count; i++) {
            if (!parts[i].matches("[0-9]{1,13}")) throw invalid();
            result[i] = Long.parseLong(parts[i]);
        }
        return result;
    }

    private static IOException invalid() {
        return new IOException("The backup contains invalid Creator data.");
    }

    private CreatorSaveData() {}
}
