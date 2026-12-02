package io.github.danieliiisimo22bit.surco;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.view.WindowInsets;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import androidx.webkit.JavaScriptReplyProxy;
import androidx.webkit.WebViewAssetLoader;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.util.Collections;
import java.util.HashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "https://appassets.androidplatform.net";
    private static final String HOME = "/index.html";
    private final ExecutorService requests = Executors.newFixedThreadPool(4);
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            TextView message = new TextView(this);
            message.setText("Actualiza Android System WebView o Google Chrome para abrir Surco.");
            message.setGravity(android.view.Gravity.CENTER);
            setContentView(message);
            return;
        }

        FrameLayout layout = new FrameLayout(this);
        layout.setBackgroundColor(Color.rgb(19, 16, 30));
        layout.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            }
            return insets;
        });

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(19, 16, 30));
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        layout.addView(webView, new FrameLayout.LayoutParams(-1, -1));
        setContentView(layout);

        WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
                .addPathHandler("/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                return !"https".equals(uri.getScheme())
                        || !"appassets.androidplatform.net".equals(uri.getAuthority())
                        || !HOME.equals(uri.getPath());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                WebResourceResponse result = assets.shouldInterceptRequest(uri);
                if (result == null && "appassets.androidplatform.net".equals(uri.getHost())) {
                    return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                            Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
                }
                if (result != null && HOME.equals(uri.getPath())) {
                    HashMap<String, String> headers = new HashMap<>();
                    headers.put("Content-Security-Policy", "default-src 'self'; img-src 'self' https: data: blob:; "
                            + "style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'; frame-src 'none'");
                    headers.put("X-Content-Type-Options", "nosniff");
                    result.setResponseHeaders(headers);
                }
                return result;
            }
        });
        WebViewCompat.addWebMessageListener(webView, "surcoAndroid", Collections.singleton(ORIGIN),
                (view, message, origin, isMainFrame, reply) -> {
                    if (isMainFrame && !requests.isShutdown()) {
                        String data = message.getData();
                        if (data != null && data.length() <= 128_000) {
                            requests.execute(() -> respond(data, reply));
                        }
                    }
                });
        webView.loadUrl(ORIGIN + HOME);
    }

    private void respond(String message, JavaScriptReplyProxy reply) {
        String id = "";
        try {
            JSONObject request = new JSONObject(message);
            id = request.getString("id");
            synchronized (Python.class) {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplicationContext()));
                }
            }
            PyObject app = Python.getInstance().getModule("surco_android");
            File directory = getApplicationContext().getFilesDir();
            String libraries = getApplicationInfo().nativeLibraryDir;
            String json = app.callAttr("request", message, directory.getAbsolutePath(), libraries,
                    new AndroidStorage(getApplicationContext())).toString();
            JSONObject result = new JSONObject(json);
            String folder = result.optString("openFolder", "");
            runOnUiThread(() -> {
                if (webView == null) return;
                if (!folder.isEmpty()) openFolder(folder);
                reply.postMessage(json);
            });
        } catch (Exception error) {
            android.util.Log.e("Surco", "Error al conectar con el motor de Android", error);
            String json = "{\"id\":" + JSONObject.quote(id)
                    + ",\"error\":\"No se pudo abrir el motor de Surco.\"}";
            runOnUiThread(() -> {
                if (webView != null) reply.postMessage(json);
            });
        }
    }

    private void openFolder(String path) {
        Uri folder = DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:" + path);
        Intent view = new Intent(Intent.ACTION_VIEW).setDataAndType(folder, DocumentsContract.Document.MIME_TYPE_DIR);
        try {
            startActivity(view);
        } catch (ActivityNotFoundException | SecurityException error) {
            Intent browse = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("audio/*")
                    .putExtra(DocumentsContract.EXTRA_INITIAL_URI, folder);
            try {
                startActivity(browse);
            } catch (ActivityNotFoundException ignored) {
                android.widget.Toast.makeText(this, "Abre " + path + " en la app Archivos.",
                        android.widget.Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    protected void onDestroy() {
        requests.shutdown();
        if (webView != null) {
            ((FrameLayout) webView.getParent()).removeView(webView);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
