package io.github.danieliiisimo22bit.surco;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.webkit.WebView;
import android.widget.FrameLayout;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public final class AndroidSmokeTest {
    @Test
    public void opensSharedInterfaceAndLoadsAndroidSettings() throws Exception {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            LinkedBlockingQueue<String> result = new LinkedBlockingQueue<>();
            for (int attempt = 0; attempt < 60; attempt++) {
                scenario.onActivity(activity -> {
                    FrameLayout content = activity.findViewById(android.R.id.content);
                    WebView web = (WebView) ((FrameLayout) content.getChildAt(0)).getChildAt(0);
                    web.evaluateJavascript("String(typeof state !== 'undefined' && state.config?.directory)"
                            + " + '|' + document.querySelector('main').innerText", result::offer);
                });
                String value = result.poll(5, TimeUnit.SECONDS);
                if (value != null && value.contains("Music/Surco|")) return;
                if (value != null && value.contains("No se pudo abrir Surco")) throw new AssertionError(value);
                Thread.sleep(500);
            }
            throw new AssertionError("La interfaz no recibió la configuración de Android.");
        }
    }

    @Test
    public void catalogRuntimeAndBothAudioFormatsWorkOffline() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        synchronized (Python.class) {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(context));
        }
        Python python = Python.getInstance();
        assertEquals("YTMusic", python.getModule("catalog").callAttr("client").get("__class__").get("__name__").toString());
        String libraries = context.getApplicationInfo().nativeLibraryDir;
        PyObject quickjs = python.getModule("yt_dlp.utils._jsruntime").get("QuickJsRuntime")
                .call(libraries + "/libsurco_qjs.so").get("info");
        assertTrue(quickjs.get("supported").toBoolean());
        assertTrue(python.getModule("yt_dlp_ejs") != null);

        String ffmpeg = libraries + "/libsurco_ffmpeg.so";
        AndroidStorage storage = new AndroidStorage(context);
        File audio = File.createTempFile("surco-smoke-", ".m4a", context.getCacheDir());
        File mp3 = File.createTempFile("surco-smoke-", ".mp3", context.getCacheDir());
        try {
            run(ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac", audio.getPath());
            run(ffmpeg, "-v", "error", "-y", "-i", audio.getPath(), "-c:a", "libmp3lame", "-b:a", "320k", mp3.getPath());
            run(ffmpeg, "-v", "error", "-xerror", "-i", mp3.getPath(), "-f", "null", "-");
            String uri = storage.stage("Music/Surco", mp3.getName(), "audio/mpeg");
            try {
                storage.write(uri, mp3.getPath());
                assertEquals(mp3.getName(), storage.fileName(uri));
                storage.publish(uri);
                assertTrue(storage.isPublished(uri));
            } finally {
                storage.discard(uri);
            }
        } finally {
            audio.delete();
            mp3.delete();
        }
    }

    private static void run(String... args) throws Exception {
        Process process = new ProcessBuilder(args).redirectErrorStream(true).start();
        if (!process.waitFor(20, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            throw new AssertionError("FFmpeg no terminó.");
        }
        assertEquals(new String(process.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8),
                0, process.exitValue());
    }
}
