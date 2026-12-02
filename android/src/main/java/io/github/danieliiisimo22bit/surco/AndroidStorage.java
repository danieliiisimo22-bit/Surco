package io.github.danieliiisimo22bit.surco;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.provider.MediaStore;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Paths;

public final class AndroidStorage {
    private final ContentResolver resolver;

    public AndroidStorage(Context context) {
        resolver = context.getContentResolver();
    }

    public String stage(String folder, String name, String mime) throws IOException {
        Uri collection = folder.startsWith("Download/")
                ? MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                : MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, folder + "/");
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        values.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri item = resolver.insert(collection, values);
        if (item == null) throw new IOException("Android no pudo crear el archivo.");
        return item.toString();
    }

    public void write(String item, String file) throws IOException {
        try (OutputStream output = resolver.openOutputStream(Uri.parse(item), "w")) {
            if (output == null) throw new IOException("Android no pudo abrir el archivo.");
            Files.copy(Paths.get(file), output);
        }
    }

    public String fileName(String item) throws IOException {
        try (Cursor cursor = resolver.query(Uri.parse(item),
                new String[]{MediaStore.MediaColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) return cursor.getString(0);
            throw new IOException("Android no devolvió el nombre del archivo.");
        }
    }

    public void publish(String item) throws IOException {
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.IS_PENDING, 0);
        if (resolver.update(Uri.parse(item), values, null, null) != 1) {
            throw new IOException("Android no pudo publicar el archivo.");
        }
    }

    public boolean isPublished(String item) {
        try (Cursor cursor = resolver.query(Uri.parse(item),
                new String[]{MediaStore.MediaColumns.IS_PENDING}, null, null, null)) {
            return cursor != null && cursor.moveToFirst() && cursor.getInt(0) == 0;
        }
    }

    public void discard(String item) {
        resolver.delete(Uri.parse(item), null, null);
    }

    public void jpeg(String input, String output) throws IOException {
        Bitmap bitmap = BitmapFactory.decodeFile(input);
        if (bitmap == null) throw new IOException("No se pudo leer la portada.");
        try (FileOutputStream destination = new FileOutputStream(output)) {
            if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 92, destination)) {
                throw new IOException("No se pudo guardar la portada.");
            }
        } finally {
            bitmap.recycle();
        }
    }
}
