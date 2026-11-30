package com.coco.transfer;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;

final class ProfileMediaData {
    static final String PHOTO = "coco_profile_photo.png";
    static final String VOICE = "coco_profile_voice.dat";
    static final String SLOTS = "coco_creator_slots.dat";
    static final int PHOTO_SIZE = 256;
    static final int MAX_PHOTO_BYTES = 512 * 1024;
    static final int MAX_VOICE_BYTES = 2 * 1024 * 1024;
    static final int SLOT_LIMIT = 12;
    static final int EXTRA_EFFECTS = SLOT_LIMIT - 2;
    static final int EXTRA_AURAS = SLOT_LIMIT - 1;
    static final int NUMBERED_SLOTS = EXTRA_EFFECTS + EXTRA_AURAS;
    private static final int LEGACY_SLOTS = 12;
    static final int TOTAL_SLOTS = NUMBERED_SLOTS + LEGACY_SLOTS - EXTRA_EFFECTS;
    static final int LEGACY_SLOT_FILE_BYTES = 4 + 1024 * LEGACY_SLOTS * 4;
    static final int SLOT_FILE_BYTES = 4 + 1024 * TOTAL_SLOTS * 4;

    enum VoiceFormat {
        OGG("ogg", "audio/ogg"), WAV("wav", "audio/wav"),
        MP3("mp3", "audio/mpeg"), M4A("m4a", "audio/mp4");

        final String extension, mime;
        VoiceFormat(String extension, String mime) {
            this.extension = extension;
            this.mime = mime;
        }
    }

    private ProfileMediaData() {}

    static VoiceFormat voiceFormat(File file) throws IOException {
        byte[] header = new byte[12];
        try (InputStream in = new FileInputStream(file)) {
            int read = 0;
            while (read < header.length) {
                int count = in.read(header, read, header.length - read);
                if (count < 0) throw new IOException("This voice file is empty or incomplete.");
                read += count;
            }
        }
        return voiceFormat(header);
    }

    static VoiceFormat voiceFormat(byte[] data) throws IOException {
        if (data.length >= 12) {
            if (header(data, 0, "OggS")) return VoiceFormat.OGG;
            if (header(data, 0, "RIFF") && header(data, 8, "WAVE")) return VoiceFormat.WAV;
            if (header(data, 0, "ID3") || ((data[0] & 255) == 255 && (data[1] & 224) == 224))
                return VoiceFormat.MP3;
            if (header(data, 4, "ftyp")) return VoiceFormat.M4A;
        }
        throw new IOException("Choose an OGG, WAV, MP3, or M4A voice clip.");
    }

    private static boolean header(byte[] data, int from, String text) {
        for (int i = 0; i < text.length(); i++) {
            if (data[from + i] != text.charAt(i)) return false;
        }
        return true;
    }

    private static int bigEndian(byte[] data, int from) {
        return (data[from] & 255) << 24 | (data[from + 1] & 255) << 16
            | (data[from + 2] & 255) << 8 | (data[from + 3] & 255);
    }

    static boolean isPngSize(byte[] data, int width, int height) {
        return data.length >= 33 && bigEndian(data, 0) == 0x89504e47
            && bigEndian(data, 4) == 0x0d0a1a0a && bigEndian(data, 8) == 13
            && header(data, 12, "IHDR") && bigEndian(data, 16) == width
            && bigEndian(data, 20) == height;
    }

    static void validate(String name, byte[] data) throws IOException {
        if (PHOTO.equals(name)) {
            if (data.length > MAX_PHOTO_BYTES || !isPngSize(data, PHOTO_SIZE, PHOTO_SIZE)) {
                throw new IOException("The backup's profile photo is invalid.");
            }
        }
        if (VOICE.equals(name)) {
            if (data.length > MAX_VOICE_BYTES) throw new IOException("The backup's voice clip is too large.");
            voiceFormat(data);
        }
        if (SLOTS.equals(name)) {
            boolean legacy = data.length == LEGACY_SLOT_FILE_BYTES && header(data, 0, "CLS1");
            boolean current = data.length == SLOT_FILE_BYTES && header(data, 0, "CLS2");
            if (!legacy && !current) throw new IOException("The backup's extra character slots are invalid.");
        }
    }
}
