package com.GamerMind.Warriors_of_the_Universe_CocoV3;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** Temporary read grants expose exactly one report, never arbitrary private files. */
public final class CocoReportProvider extends ContentProvider {
    public boolean onCreate() { return true; }
    private File file(Uri uri) throws FileNotFoundException {
        if (!(StartupReport.PACKAGE + ".crashreport").equals(uri.getAuthority()) ||
                !"/coco_crash_report.zip".equals(uri.getPath())) throw new FileNotFoundException();
        return new File(getContext().getFilesDir(), "coco_crash_report.zip");
    }
    public String getType(Uri uri) { return "application/zip"; }
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("Read only");
        return ParcelFileDescriptor.open(file(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }
    public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        try {
            File report = file(uri);
            String[] columns = projection == null ? new String[]{OpenableColumns.DISPLAY_NAME,
                OpenableColumns.SIZE} : projection;
            MatrixCursor cursor = new MatrixCursor(columns, 1);
            Object[] row = new Object[columns.length];
            for (int i = 0; i < columns.length; i++) {
                if (OpenableColumns.DISPLAY_NAME.equals(columns[i])) row[i] = report.getName();
                else if (OpenableColumns.SIZE.equals(columns[i])) row[i] = report.length();
            }
            cursor.addRow(row);
            return cursor;
        } catch (FileNotFoundException error) { return null; }
    }
    public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    public int update(Uri uri, ContentValues values, String where, String[] args) { throw new UnsupportedOperationException(); }
    public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
}
