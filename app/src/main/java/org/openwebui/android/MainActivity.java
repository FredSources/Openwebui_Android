package org.openwebui.android;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.Manifest;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import android.view.View;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * MainActivity — héberge le serveur Open WebUI (Python/Chaquopy) et affiche
 * son interface dans une WebView pointant sur http://127.0.0.1:8080.
 */
public class MainActivity extends Activity {

    private static final String APP_URL = "http://127.0.0.1:8080";
    private static final int FILE_CHOOSER_REQUEST = 1001;
    private static final int PERMISSION_REQUEST_CODE = 1002;
    // P215 — sélecteur de dossier SAF (upload d'un répertoire complet).
    private static final int DIR_PICKER_REQUEST = 1003;
    // Plafond de taille totale lu depuis l'arbre SAF (base64 en mémoire).
    private static final long DIR_PICKER_MAX_BYTES = 200L * 1024 * 1024;

    // P214 — User-Agent « navigateur » : Google/Microsoft refusent l'OAuth dans
    // une WebView (disallowed_useragent) quand l'UA porte le marqueur WebView
    // (Version/4.0, wv). Un UA Chrome mobile neutre contourne ce blocage.
    private static final String BROWSER_USER_AGENT =
            "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";

    /**
     * Shim SpeechRecognition → moteur vocal natif Android (AndroidSpeech).
     * Injecté à chaque chargement de page : reproduit l'API web utilisée par le
     * mode STT « web » d'Open WebUI (onresult / onend / onerror).
     */
    private static final String SPEECH_POLYFILL =
            "(function(){" +
            "if(window.__androidSpeechPolyfill)return;" +
            "window.__androidSpeechPolyfill=true;" +
            "var seq=0,registry={};" +
            // Mode STT « web » : l'UI enregistre (MediaRecorder) ET lance la
            // reconnaissance en même temps. Le MediaRecorder monopolise le micro
            // et le SpeechRecognizer natif n'entend rien (« no-speech »). En mode
            // « web » le blob enregistré est de toute façon ignoré par l'UI : on
            // remplace donc le flux audio par un flux silencieux et le micro réel
            // reste libre pour le moteur vocal natif.
            "var sttWeb=true;" +
            "try{fetch('/api/v1/audio/config').then(function(r){return r.ok?r.json():null}).then(function(c){" +
            "  if(c&&c.stt&&typeof c.stt.engine==='string')sttWeb=(c.stt.engine==='web');" +
            "}).catch(function(){})}catch(e){}" +
            "if(navigator.mediaDevices&&navigator.mediaDevices.getUserMedia){" +
            "  var origGUM=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);" +
            // P134 : le mode vocal a besoin du VRAI micro (le flux silencieux
            // ci-dessous clouerait sa détection de parole) — accès direct au
            // getUserMedia d'origine, contournant ce substitut.
            "  window.__origGUM=origGUM;" +
            "  navigator.mediaDevices.getUserMedia=async function(c){" +
            "    if(!sttWeb||!c||!c.audio)return origGUM(c);" +
            "    try{" +
            "      var AC=window.AudioContext||window.webkitAudioContext;" +
            "      var ctx=new AC();" +
            "      var stream=ctx.createMediaStreamDestination().stream;" +
            "      if(c.video){var vs=await origGUM({video:c.video});vs.getVideoTracks().forEach(function(t){stream.addTrack(t)})}" +
            "      return stream;" +
            "    }catch(e){return origGUM(c)}" +
            "  };" +
            "}" +
            // P133 — libellés lisibles pour les codes renvoyés par AndroidSpeech
            // (le toast amont affiche « Speech recognition error: {{error}} »).
            "var ERR_FR={client:'service de reconnaissance indisponible (réessayez)'," +
            "language:'langue non prise en charge par le moteur de reconnaissance'};" +
            "window.__androidSpeechEvent=function(id,type,payload){" +
            "  var inst=registry[id];if(!inst)return;" +
            "  if(type==='result'){" +
            "    var ev={resultIndex:0,results:[]};" +
            "    (payload.results||[]).forEach(function(r){" +
            "      var row=(r.alts||[]).map(function(a){return {transcript:a.transcript,confidence:a.confidence};});" +
            "      row.isFinal=!!r.isFinal;ev.results.push(row);" +
            "    });" +
            "    if(inst.onresult)try{inst.onresult(ev);}catch(e){}" +
            "  }else if(type==='error'){" +
            "    var raw=(payload&&payload.error)||'client';" +
            "    var msg=ERR_FR[raw]||raw;" +
            "    if(msg!==raw&&payload&&payload.code>=0)msg+=' (code '+payload.code+')';" +
            "    if(inst.onerror)try{inst.onerror({error:msg,code:raw});}catch(e){}" +
            "  }else if(type==='start'){" +
            "    if(inst.onstart)try{inst.onstart();}catch(e){}" +
            "  }else if(type==='end'){" +
            "    delete registry[id];" +
            "    if(inst.onend)try{inst.onend();}catch(e){}" +
            "  }" +
            "};" +
            "function SpeechRecognition(){this.continuous=false;this.interimResults=false;" +
            "this.lang='';this.onresult=null;this.onend=null;this.onerror=null;this.onstart=null;}" +
            "SpeechRecognition.prototype.start=function(){" +
            "  var id='r'+(++seq);registry[id]=this;this._id=id;" +
            "  if(window.AndroidSpeech){AndroidSpeech.start(id,this.lang||'');}" +
            "  else{delete registry[id];if(this.onerror)this.onerror({error:'not-allowed'});if(this.onend)this.onend();}" +
            "};" +
            "SpeechRecognition.prototype.stop=function(){if(window.AndroidSpeech)AndroidSpeech.stop();else if(this.onend)this.onend();};" +
            "SpeechRecognition.prototype.abort=function(){if(window.AndroidSpeech)AndroidSpeech.cancel();else if(this.onend)this.onend();};" +
            "window.SpeechRecognition=SpeechRecognition;" +
            "window.webkitSpeechRecognition=SpeechRecognition;" +
            "})();";
    private static final long RETRY_DELAY_MS = 1000;
    private static final int MAX_RETRIES = 900; // ~15 min : le 1er lancement extrait les ressources

    private WebView webView;
    // P145 — référence pour dé-muter le canal notification à la fermeture
    private AndroidSpeech androidSpeech;
    private TextView loadingText;
    private TextView progressLabel;
    private TextView errorText;
    private View loadingPanel;
    private android.widget.ProgressBar progressBar;
    private ValueCallback<Uri[]> filePathCallback;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        dataHome = resolveDataHome();
        loadingText = findViewById(R.id.loading_text);
        progressBar = findViewById(R.id.progress_bar);
        progressLabel = findViewById(R.id.progress_label);
        errorText = findViewById(R.id.error_text);
        loadingPanel = findViewById(R.id.loading_panel);
        webView = findViewById(R.id.webview);
        setupWebView();

        // Service avant-plan : garde le serveur vivant quand l'app passe en arrière-plan
        startForegroundService(new Intent(this, ServerService.class));

        // Purge du cache WebView quand la version de l'APK change : l'UI (JS)
        // a changé et la WebView servirait sinon les anciens chunks depuis son
        // cache HTTP (l'utilisateur verrait des listes/menus périmés).
        try {
            SharedPreferences prefs = getSharedPreferences("openwebui_state", MODE_PRIVATE);
            PackageManager pm = getPackageManager();
            long current = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                    ? pm.getPackageInfo(getPackageName(), 0).getLongVersionCode()
                    : pm.getPackageInfo(getPackageName(), 0).versionCode;
            long last = prefs.getLong("last_version_code", -1);
            if (last != current) {
                webView.clearCache(true);
                // P169/P200 — purge de l'ancienne clé de restauration /fm :
                // un lancement à froid repart désormais sur Open WebUI, et
                // les onglets /fm ont changé (bouton Actualiser, stockage).
                prefs.edit().putLong("last_version_code", current)
                        .remove("last_fm_url").apply();
            }
        } catch (Exception ignored) {
        }

        // Permissions système (micro/caméra/notification) : la WebView exige que
        // l'app les détienne AVANT de pouvoir accorder les accès web (getUserMedia)
        requestAppPermissions();

        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(this));
        }
        executor.execute(this::startPythonServer);
    }

    private void startPythonServer() {
        try {
            writeStatus(3, "Préparation de l'interface…");
            prepareFrontend();
            prepareMiniDebian();     // P160 — proot + rootfs Debian trixie embarqués
            writeStatus(45, "Démarrage du serveur Open WebUI…");
            Python py = Python.getInstance();
            // P130 — pont de découpage audio (MediaExtractor/MediaMuxer) pour
            // split_audio() : formats non couverts par le découpage pur Python.
            AndroidAudio audioBridge = new AndroidAudio();
            py.getModule("android_main").callAttr("register_audio_split",
                    (java.util.function.Function<String, String>) audioBridge::apply);
            // P167 — deux racines distinctes : dataHome reste le stockage
            // externe (base, configuration, /root/work) ; getFilesDir() est
            // le « volume » exécutable à la Termux (proot, libs, rootfs).
            py.getModule("android_main").callAttr("start_server", 8080,
                    dataHome.getAbsolutePath(), getFilesDir().getAbsolutePath());
        } catch (Exception e) {
            writeStatus(100, "Erreur : " + e);
            mainHandler.post(() -> showError("Erreur Python : " + e.getMessage()));
            return;
        }
        mainHandler.post(() -> loadWhenReady(0));
    }

    /** P128/P134 — shims JS lus dans les assets, en cache par nom de fichier. */
    private final java.util.Map<String, String> assetJsCache = new java.util.HashMap<>();

    private String assetJs(String name) {
        String cached = assetJsCache.get(name);
        if (cached != null) {
            return cached;
        }
        StringBuilder sb = new StringBuilder();
        try (java.io.BufferedReader r = new java.io.BufferedReader(
                new java.io.InputStreamReader(getAssets().open(name), "UTF-8"))) {
            String line;
            while ((line = r.readLine()) != null) {
                sb.append(line).append('\n');
            }
        } catch (Exception e) {
            return "";
        }
        String js = sb.toString();
        assetJsCache.put(name, js);
        return js;
    }

    /** Affiche une erreur bloquante sur l'écran de démarrage. */
    private void showError(String message) {
        errorText.setText(message);
        errorText.setVisibility(View.VISIBLE);
    }

    /**
     * Écrit l'étape courante au format « PCT|message » (fichier lu par
     * MainActivity et par android_main.py — diagnostic intégré).
     */
    private void writeStatus(int percent, String message) {
        try {
            java.io.File f = new java.io.File(dataHome, "data/startup-status.txt");
            f.getParentFile().mkdirs();
            java.io.FileWriter w = new java.io.FileWriter(f);
            w.write(percent + "|" + message);
            w.close();
        } catch (Exception ignored) {
        }
        mainHandler.post(() -> {
            progressBar.setProgress(percent);
            loadingText.setText(message);
            progressLabel.setText(percent + " %");
        });
    }

    /**
     * Extrait les assets du frontend (src-assets → assets/) dans filesDir/frontend,
     * une fois par versionCode. Le frontend est trop volumineux pour rester dans
     * les assets Python (extrait à l'import, pendant le démarrage du serveur).
     */
    private void prepareFrontend() {
        java.io.File target = new java.io.File(dataHome, "frontend");
        java.io.File marker = new java.io.File(dataHome, "frontend.version");
        long current;
        try {
            android.content.pm.PackageManager pm = getPackageManager();
            current = android.os.Build.VERSION.SDK_INT >= 28
                    ? pm.getPackageInfo(getPackageName(), 0).getLongVersionCode()
                    : pm.getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception e) {
            current = -1;
        }
        try {
            if (target.isDirectory() && marker.exists()) {
                java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(marker));
                String v = r.readLine();
                r.close();
                if (v != null && v.equals(String.valueOf(current))) {
                    return; // déjà extrait pour cette version
                }
            }
            deleteRecursive(target);
            final int total = Math.max(1, countAssets("frontend"));
            final int[] done = {0};
            copyAssetFolder(getAssets(), "frontend", target, done, total);
            java.io.FileWriter w = new java.io.FileWriter(marker);
            w.write(String.valueOf(current));
            w.close();
        } catch (Exception e) {
            writeStatus(100, "Erreur d'extraction de l'interface : " + e);
        }
    }

    /**
     * P160/P167 — extrait le mini-Debian (binaire proot, bibliothèques Android
     * et rootfs trixie) depuis les assets vers filesDir/minidebian (MÉMOIRE
     * INTERNE). P167 : Android/data est monté en noexec — `proot` et les
     * exécutables du rootfs ne peuvent pas être lancés depuis cet emplacement,
     * même avec le bit exécutable posé. Marqueur de version : l'extraction n'a
     * lieu qu'une fois par version d'APK. Le bit exécutable de proot est
     * restauré (les assets Android ne le conservent pas).
     *
     * P169/P173/P194 — crée en plus un « home » de données DANS le rootfs
     * du mini-Debian (getFilesDir()/proot-distro/.../rootfs/root) : exposé au
     * navigateur de fichiers par un DocumentsProvider SAF et vu NATIVEMENT
     * par le conteneur en /root (aucun dossier externe monté, confinement
     * P194). La zone de jonction partagée est `rootfs/root/work`. Les
     * binaires restent seuls dans getFilesDir().
     *
     * P169 — mêmes droits que Termux pour les binaires extraits des assets :
     * `Os.chmod(..., 0700)` (TermuxInstaller.java applique 0700 aux entrées
     * `bin/`, `libexec/` et `lib/apt/` de son bootstrap). `setExecutable()` seul
     * laissait 0744 et n'a pas suffi sur l'appareil de l'utilisateur.
     */
    private void chmodProot(java.io.File binaire) {
        try {
            android.system.Os.chmod(binaire.getAbsolutePath(), 0700);
        } catch (Exception e) {
            writeStatus(100, "proot non exécutable : " + binaire.getAbsolutePath()
                    + " — " + e);
        }
    }

    private java.io.File ensureMiniDebianStorage() {
        // P173/P194 — même logique que Termux : le dossier n'est pas copié dans
        // un répertoire public legacy, il est exposé par MiniDebianDocumentsProvider
        // (SAF). Binaires et rootfs restent dans getFilesDir() : le home de
        // données vit DANS le rootfs (rootfs/root), jamais à l'extérieur du
        // conteneur.
        try {
            return MiniDebianStorage.get(this);
        } catch (Exception e) {
            writeStatus(100, "stockage mini-Debian : " + e);
            return new java.io.File(getFilesDir(),
                    "proot-distro/containers/minidebian/rootfs/root");
        }
    }

    private void prepareMiniDebian() {
        ensureMiniDebianStorage();

        java.io.File target = new java.io.File(getFilesDir(), "minidebian");
        java.io.File marker = new java.io.File(getFilesDir(), "minidebian.version");
        long current;
        try {
            android.content.pm.PackageManager pm = getPackageManager();
            current = android.os.Build.VERSION.SDK_INT >= 28
                    ? pm.getPackageInfo(getPackageName(), 0).getLongVersionCode()
                    : pm.getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception e) {
            current = -1;
        }
        try {
            if (target.isDirectory() && marker.exists()) {
                java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(marker));
                String v = r.readLine();
                r.close();
                if (v != null && v.equals(String.valueOf(current))) {
                    // P168 — les assets Android ne conservent pas le bit
                    // exécutable. Une première extraction peut l'avoir manqué ;
                    // le marqueur de version ne doit pas empêcher de le
                    // réappliquer au démarrage suivant.
                    java.io.File deja = new java.io.File(target, "proot");
                    if (deja.exists()) {
                        chmodProot(deja);
                    }
                    // P182 — le loader interne est un fichier distinct : sans
                    // lui, proot tente d'exécuter le chemin d'une autre app.
                    java.io.File chargeur = new java.io.File(target, "loader");
                    if (chargeur.exists()) {
                        chmodProot(chargeur);
                    }
                    // P217 — worker Monty (binaire Rust du sandbox).
                    java.io.File monty = new java.io.File(target, "monty");
                    if (monty.exists()) {
                        chmodProot(monty);
                    }
                    return;
                }
            }
            deleteRecursive(target);
            final int total = Math.max(1, countAssets("minidebian"));
            final int[] done = {0};
            copyAssetFolder(getAssets(), "minidebian", target, done, total);
            java.io.File proot = new java.io.File(target, "proot");
            if (proot.exists()) {
                chmodProot(proot);
            }
            java.io.File chargeur = new java.io.File(target, "loader");
            if (chargeur.exists()) {
                chmodProot(chargeur);
            }
            // P217 — worker Monty (binaire Rust du sandbox).
            java.io.File monty = new java.io.File(target, "monty");
            if (monty.exists()) {
                chmodProot(monty);
            }
            // P167 — supprime l'ancienne copie externe (montée en noexec) et
            // son marqueur : sinon une mise à jour conserverait les deux
            // installations et le service pourrait reprendre la mauvaise.
            try {
                deleteRecursive(new java.io.File(dataHome, "minidebian"));
                new java.io.File(dataHome, "minidebian.version").delete();
            } catch (Exception ignored) {
            }
            java.io.FileWriter w = new java.io.FileWriter(marker);
            w.write(String.valueOf(current));
            w.close();
        } catch (Exception e) {
            writeStatus(100, "Erreur d'extraction du mini Debian : " + e);
        }
    }

    /** Nombre de fichiers d'un dossier d'assets (pour la barre de progression). */
    private int countAssets(String path) throws java.io.IOException {
        String[] list = getAssets().list(path);
        if (list == null || list.length == 0) {
            return 1;
        }
        int n = 0;
        for (String child : list) {
            n += countAssets(path + "/" + child);
        }
        return n;
    }

    private void copyAssetFolder(android.content.res.AssetManager am, String path,
                                 java.io.File out, int[] done, int total)
            throws java.io.IOException {
        String[] list = am.list(path);
        if (list == null || list.length == 0) {
            java.io.InputStream in = am.open(path);
            out.getParentFile().mkdirs();
            java.io.OutputStream os = new java.io.FileOutputStream(out);
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) {
                os.write(buf, 0, n);
            }
            os.close();
            in.close();
            done[0]++;
            if (done[0] % 100 == 0 || done[0] == total) {
                int pct = 3 + (int) (37.0 * done[0] / total);
                writeStatus(pct, "Extraction de l'interface… (" + done[0] + "/" + total + " fichiers)");
            }
            return;
        }
        out.mkdirs();
        for (String child : list) {
            copyAssetFolder(am, path + "/" + child, new java.io.File(out, child), done, total);
        }
    }

    private void deleteRecursive(java.io.File f) {
        if (f.isDirectory()) {
            for (java.io.File c : f.listFiles()) {
                deleteRecursive(c);
            }
        }
        f.delete();
    }

    private void loadWhenReady(int attempt) {
        if (attempt > MAX_RETRIES) {
            showError("Le serveur ne démarre pas après " + (MAX_RETRIES) + " s. Redémarrez l'application.");
            return;
        }
        executor.execute(() -> {
            boolean up = isServerUp();
            mainHandler.post(() -> {
                if (up) {
                    progressBar.setProgress(100);
                    progressLabel.setText("100 %");
                    // P200 — une application fermée (balayée, tuée par le
                    // système) revient TOUJOURS sur l'interface Open WebUI,
                    // jamais sur la dernière page /fm consultée. Seul le
                    // bouton « Redémarrer l'application » pose `resume_url`
                    // juste avant de relancer le process, pour rester sur la
                    // page courante (comportement demandé en P169).
                    SharedPreferences prefs = getSharedPreferences("openwebui_state", MODE_PRIVATE);
                    String retour = prefs.getString("resume_url", APP_URL);
                    prefs.edit().remove("resume_url").apply();
                    if (retour == null || !retour.startsWith(APP_URL + "/")) {
                        retour = APP_URL;
                    }
                    webView.loadUrl(retour);
                } else {
                    updateProgressFromStatus(attempt);
                    mainHandler.postDelayed(() -> loadWhenReady(attempt + 1), RETRY_DELAY_MS);
                }
            });
        });
    }

    /**
     * Lit data/startup-status.txt (format « PCT|message », écrit par MainActivity
     * et par android_main.py) et met à jour la barre, le commentaire et la zone
     * d'erreur. Le PCT vient du serveur (étapes Python) ou, à défaut, d'une
     * progression assistée par le temps pendant l'import.
     */
    private void updateProgressFromStatus(int attempt) {
        int pct = -1;
        String msg = null;
        try {
            java.io.File f = new java.io.File(dataHome, "data/startup-status.txt");
            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(f));
            String line = r.readLine();
            r.close();
            if (line != null && !line.isEmpty()) {
                int sep = line.indexOf('|');
                if (sep > 0) {
                    try {
                        pct = Integer.parseInt(line.substring(0, sep).trim());
                    } catch (NumberFormatException ignored) {
                    }
                    msg = line.substring(sep + 1);
                } else {
                    msg = line;
                }
            }
        } catch (Exception ignored) {
        }
        if (msg == null || msg.isEmpty()) {
            msg = getString(R.string.loading);
        }
        boolean failed = msg.startsWith("Erreur");
        int shown = pct >= 0 ? pct : Math.min(45 + attempt / 2, 92);
        progressBar.setProgress(shown);
        loadingText.setText(failed ? getString(R.string.loading) : msg);
        progressLabel.setText(shown + " % · " + attempt + " s");
        if (failed) {
            showError(msg);
        }
    }

    private boolean isServerUp() {
        try {
            java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                    new java.net.URL(APP_URL + "/health").openConnection();
            c.setConnectTimeout(700);
            c.setReadTimeout(700);
            boolean ok = c.getResponseCode() == 200;
            c.disconnect();
            return ok;
        } catch (Exception e) {
            return false;
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    /** Demande les permissions dangereuses non encore accordées (prompt système). */
    /** P35 — canal de notification Android (obligatoire depuis API 26). */
    private void ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            android.app.NotificationChannel ch = new android.app.NotificationChannel(
                    "openwebui", "Open WebUI", android.app.NotificationManager.IMPORTANCE_DEFAULT);
            ch.setDescription("Réponses et événements Open WebUI");
            android.app.NotificationManager nm = getSystemService(android.app.NotificationManager.class);
            if (nm != null) {
                nm.createNotificationChannel(ch);
            }
        }
    }

    private void requestAppPermissions() {
        List<String> needed = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.RECORD_AUDIO);
        }
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.CAMERA);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS);
            getSharedPreferences("owui", MODE_PRIVATE).edit().putBoolean("notif_asked", true).apply();
        }
        if (!needed.isEmpty()) {
            requestPermissions(needed.toArray(new String[0]), PERMISSION_REQUEST_CODE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        // relance le chargement au cas où il attendait quelque chose
        if (requestCode == PERMISSION_REQUEST_CODE) {
            // P35 : résoudre la promesse Notification.requestPermission() côté JS
            boolean accorde = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU;
            for (int i = 0; i < permissions.length; i++) {
                if (Manifest.permission.POST_NOTIFICATIONS.equals(permissions[i])) {
                    accorde = grantResults[i] == PackageManager.PERMISSION_GRANTED;
                }
            }
            final String res = accorde ? "granted" : "denied";
            mainHandler.post(() -> {
                if (webView != null) {
                    webView.evaluateJavascript(
                            "window.__notifPermResolve && window.__notifPermResolve('" + res + "')", null);
                }
                loadWhenReady(0);
            });
        }
    }

    /** Répertoire de données : de préférence l'espace EXTERNE de l'app
     *  (/sdcard/Android/data/org.openwebui.android/files) — visible dans les
     *  gestionnaires de fichiers, donc consultable et effaçable par l'utilisateur. */
    private java.io.File dataHome;

    /** P201 — état du réglage OWUI_LOGS, relu depuis data/openwebui.env.
     *  Cache par date de modification : un basculement dans /fm → Journaux est
     *  pris en compte au message suivant, sans relire le fichier à chaque fois. */
    private long envLogsMtime = -1L;
    private boolean envLogsActifs = false;

    private boolean journauxFichierActifs() {
        try {
            java.io.File env = new java.io.File(dataHome, "data/openwebui.env");
            long mtime = env.exists() ? env.lastModified() : 0L;
            if (mtime != envLogsMtime) {
                envLogsMtime = mtime;
                envLogsActifs = false; // défaut « off », comme android_logs
                if (env.exists()) {
                    java.io.BufferedReader r = new java.io.BufferedReader(
                            new java.io.InputStreamReader(
                                    new java.io.FileInputStream(env), "UTF-8"));
                    try {
                        String l;
                        while ((l = r.readLine()) != null) {
                            l = l.trim();
                            if (l.startsWith("OWUI_LOGS=")) {
                                String v = l.substring("OWUI_LOGS=".length()).trim()
                                        .toLowerCase(java.util.Locale.US);
                                envLogsActifs = !(v.equals("off") || v.equals("non")
                                        || v.equals("0") || v.equals("false")
                                        || v.equals("desactive") || v.equals("aucun"));
                            }
                        }
                    } finally {
                        r.close();
                    }
                }
            }
            return envLogsActifs;
        } catch (Exception e) {
            return false;
        }
    }

    /** P143 — append d'une ligne de console JS dans data/logs/exec.log
     *  (même fichier que les journaux Python : rotation gérée par android_logs).
     *  P201 — rien n'est écrit quand la journalisation est désactivée : la
     *  console JS respecte le même réglage OWUI_LOGS que le côté Python. */
    private void journalConsole(String ligne) {
        if (!journauxFichierActifs()) {
            return;
        }
        try {
            java.io.File f = new java.io.File(dataHome, "data/logs/exec.log");
            java.io.File parent = f.getParentFile();
            if (parent != null && !parent.exists()) {
                parent.mkdirs();
            }
            if (f.exists() && f.length() > 1_500_000) {
                return; // android_logs rotate ; on n'empile pas indéfiniment
            }
            java.io.FileOutputStream out = new java.io.FileOutputStream(f, true);
            try {
                out.write(ligne.getBytes("UTF-8"));
            } finally {
                out.close();
            }
        } catch (Exception ignored) {
        }
    }

    private java.io.File resolveDataHome() {
        java.io.File ext = null;
        try {
            ext = getExternalFilesDir(null);
        } catch (Exception ignored) {
        }
        java.io.File home = (ext != null) ? ext : getFilesDir();
        // Purge au démarrage des ANCIENS fichiers (mémoire interne, jamais plus
        // utilisée) : efface les restes de versions antérieures, y compris la
        // configuration restaurée par la sauvegarde Android (demande utilisateur :
        // « effacer les données invisibles »). Ne touche qu'aux entrées de l'app —
        // jamais au runtime Chaquopy (files/chaquopy).
        try {
            deleteRecursive(new java.io.File(getFilesDir(), "data"));
            deleteRecursive(new java.io.File(getFilesDir(), "frontend"));
            deleteRecursive(new java.io.File(getFilesDir(), "frontend.version"));
        } catch (Exception ignored) {
        }
        return home;
    }


    private static void copyRecursive(java.io.File src, java.io.File dst) throws java.io.IOException {
        if (src.isDirectory()) {
            dst.mkdirs();
            String[] kids = src.list();
            if (kids != null) {
                for (String k : kids) {
                    copyRecursive(new java.io.File(src, k), new java.io.File(dst, k));
                }
            }
            return;
        }
        dst.getParentFile().mkdirs();
        try (java.io.InputStream in = new java.io.FileInputStream(src);
             java.io.OutputStream out = new java.io.FileOutputStream(dst)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
    }

    private void setupWebView() {
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);            // requis par l'UI SvelteKit
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        // P214 — OAuth Google Drive / OneDrive : les popups (initTokenClient,
        // loginPopup, picker OneDrive window.open) requièrent le support
        // multi-fenêtres ; sinon window.open échoue et l'autorisation ne part
        // jamais. User-Agent navigateur pour ne pas être bloqué par Google.
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        s.setSupportMultipleWindows(true);
        s.setUserAgentString(BROWSER_USER_AGENT);
        webView.setKeepScreenOn(true);

        // Téléchargements : la WebView n'en gère aucun par défaut — DownloadManager
        // + session cookie pour les URL authentifiées (/api/v1/files/…/content).
        // Les URL « blob: » (exports JS de l'interface) sont récupérées par le
        // bridge JavaScript puis écrites dans Téléchargements.
        webView.setDownloadListener((url, agent, disposition, mime, length) -> {
            try {
                String name = android.webkit.URLUtil.guessFileName(url, disposition, mime);
                if (url != null && url.startsWith("blob:")) {
                    String safeName = name.replace("'", "\\'");
                    webView.evaluateJavascript(
                        "(async()=>{try{"
                                + "var b=window.__dlBlob;var fr=new FileReader();"
                                + "fr.onload=()=>AndroidDownload.save(fr.result.split(',')[1],'" + safeName + "');"
                                + "if(b){fr.readAsDataURL(b);return;}"
                                + "const r=await fetch('" + url.replace("'", "") + "');"
                                + "fr.readAsDataURL(await r.blob());"
                                + "}catch(e){AndroidDownload.save('', 'ERREUR:'+e);}})()",
                        null);
                    android.widget.Toast.makeText(this, "Préparation : " + name,
                            android.widget.Toast.LENGTH_SHORT).show();
                    return;
                }
                android.app.DownloadManager dm =
                        (android.app.DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                android.net.Uri uri = android.net.Uri.parse(url);
                android.app.DownloadManager.Request req =
                        new android.app.DownloadManager.Request(uri);
                String cookie = android.webkit.CookieManager.getInstance().getCookie(url);
                if (cookie != null) req.addRequestHeader("Cookie", cookie);
                if (mime != null) req.setMimeType(mime);
                req.setTitle(name);
                req.setNotificationVisibility(
                        android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                try {
                    req.setDestinationInExternalPublicDir(
                            android.os.Environment.DIRECTORY_DOWNLOADS, name);
                } catch (Exception ignored) {
                }
                dm.enqueue(req);
                android.widget.Toast.makeText(this, "Téléchargement : " + name,
                        android.widget.Toast.LENGTH_LONG).show();
            } catch (Exception e) {
                android.widget.Toast.makeText(this, "Téléchargement impossible : " + e,
                        android.widget.Toast.LENGTH_LONG).show();
            }
        });

        // Bridge de réception des blob: → écriture dans Téléchargements
        webView.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public void save(String base64, String name) {
                try {
                    if (base64 == null || base64.isEmpty() || name.startsWith("ERREUR")) {
                        android.widget.Toast.makeText(getApplicationContext(),
                                "Échec du téléchargement : " + name,
                                android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    byte[] bytes = android.util.Base64.decode(base64, android.util.Base64.DEFAULT);
                    java.io.File dir = android.os.Environment.getExternalStoragePublicDirectory(
                            android.os.Environment.DIRECTORY_DOWNLOADS);
                    dir.mkdirs();
                    java.io.File out = new java.io.File(dir, name);
                    try (java.io.FileOutputStream fos = new java.io.FileOutputStream(out)) {
                        fos.write(bytes);
                    }
                    android.widget.Toast.makeText(getApplicationContext(),
                            "Enregistré : " + name + " (" + bytes.length + " o)",
                            android.widget.Toast.LENGTH_LONG).show();
                } catch (Exception e) {
                    android.widget.Toast.makeText(getApplicationContext(),
                            "Sauvegarde impossible : " + e,
                            android.widget.Toast.LENGTH_LONG).show();
                }
            }
        }, "AndroidDownload");

        // P35 — pont Notifications : l'API web Notification n'existe pas dans
        // une WebView Android ; ce pont la shim vers les notifications natives.
        ensureNotificationChannel();
        webView.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public String permissionState() {
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
                    return "granted";
                }
                if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                        == PackageManager.PERMISSION_GRANTED) {
                    return "granted";
                }
                boolean demande = getSharedPreferences("owui", MODE_PRIVATE)
                        .getBoolean("notif_asked", false);
                if (demande && !shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)) {
                    return "denied";  // refus définitif → réglage système requis
                }
                return "default";     // pas encore demandé : on peut demander
            }

            @android.webkit.JavascriptInterface
            public void requestPermission() {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                        && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                                != PackageManager.PERMISSION_GRANTED) {
                    getSharedPreferences("owui", MODE_PRIVATE).edit().putBoolean("notif_asked", true).apply();
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},
                            PERMISSION_REQUEST_CODE);
                }
            }

            @android.webkit.JavascriptInterface
            public void show(String title, String body) {
                try {
                    ensureNotificationChannel();
                    android.app.NotificationManager nm =
                            getSystemService(android.app.NotificationManager.class);
                    Intent intent = new Intent(getApplicationContext(), MainActivity.class);
                    intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                    android.app.PendingIntent pi = android.app.PendingIntent.getActivity(
                            getApplicationContext(),
                            (int) (System.currentTimeMillis() & 0x7FFFFFFF), intent,
                            android.app.PendingIntent.FLAG_IMMUTABLE);
                    android.app.Notification.Builder b =
                            (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                                    ? new android.app.Notification.Builder(
                                            getApplicationContext(), "openwebui")
                                    : new android.app.Notification.Builder(getApplicationContext()))
                            .setSmallIcon(R.drawable.ic_notification)
                            .setContentTitle(title != null && !title.isEmpty() ? title : "Open WebUI")
                            .setContentText(body != null ? body : "")
                            .setStyle(new android.app.Notification.BigTextStyle()
                                    .bigText(body != null ? body : ""))
                            .setAutoCancel(true)
                            .setContentIntent(pi);
                    nm.notify((int) (System.nanoTime() & 0x7FFFFFFF), b.build());
                } catch (Exception e) {
                    mainHandler.post(() -> android.widget.Toast.makeText(
                            getApplicationContext(), "Notification impossible : " + e,
                            android.widget.Toast.LENGTH_SHORT).show());
                }
            }
        }, "AndroidNotify");

        // P89 — pont système : pilotage des services (utilisable même serveur
        // arrêté) et redémarrage complet de l'app — les variables
        // d'environnement sont réappliquées à chaque démarrage.
        webView.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public String serverAction(final String name, final String action) {
                try {
                    // P168 — renvoyer le résultat réel de service_control
                    // (ex. « SearXNG (re)démarré ») au lieu d'un « ok » muet :
                    // l'UI affiche ainsi ce qui s'est vraiment passé.
                    return Python.getInstance().getModule("android_main")
                            .callAttr("service_control", name, action).toString();
                } catch (Exception e) {
                    return "erreur : " + e;
                }
            }

            @android.webkit.JavascriptInterface
            public void restartApp() {
                try {
                    // P200 — seul ce redémarrage explicite conserve la page
                    // courante ; un lancement à froid repart sur Open WebUI.
                    String courant = webView != null ? webView.getUrl() : null;
                    if (courant != null && courant.startsWith(APP_URL + "/")) {
                        getSharedPreferences("openwebui_state", MODE_PRIVATE).edit()
                                .putString("resume_url", courant).apply();
                    }
                    Intent intent = new Intent(getApplicationContext(), MainActivity.class);
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
                    android.app.PendingIntent pi = android.app.PendingIntent.getActivity(
                            getApplicationContext(), 1001, intent,
                            android.app.PendingIntent.FLAG_IMMUTABLE
                                    | android.app.PendingIntent.FLAG_CANCEL_CURRENT);
                    android.app.AlarmManager am =
                            (android.app.AlarmManager) getSystemService(ALARM_SERVICE);
                    am.set(android.app.AlarmManager.RTC, System.currentTimeMillis() + 500, pi);
                } catch (Exception ignored) {
                }
                // P145 — le mute du canal notification survit à la mort du
                // process (état système) : restauration avant extinction.
                if (androidSpeech != null) {
                    androidSpeech.unmuteNotifNow();
                }
                android.os.Process.killProcess(android.os.Process.myPid());
            }

            // P215 — « Upload directory » : la WebView ne gère ni
            // showDirectoryPicker() ni <input webkitdirectory>. On ouvre le
            // sélecteur de dossier SAF (ACTION_OPEN_DOCUMENT_TREE), on parcourt
            // l'arbre et on renvoie {path, name, mime, base64} à la page via
            // window.__androidPickDirectory.
            @android.webkit.JavascriptInterface
            public void pickDirectory() {
                runOnUiThread(() -> {
                    try {
                        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                        startActivityForResult(intent, DIR_PICKER_REQUEST);
                    } catch (Exception e) {
                        deliverDirectoryResult("{\"error\":\"" + escapeJson(String.valueOf(e)) + "\"}");
                    }
                });
            }
        }, "AndroidSystem");

        // moteur vocal natif (dictée STT mode « web »)
        androidSpeech = new AndroidSpeech(webView);
        webView.addJavascriptInterface(androidSpeech, "AndroidSpeech");
        // P128 — synthèse vocale native (lecture à voix haute, appels)
        webView.addJavascriptInterface(new AndroidTTS(webView), "AndroidTTS");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri uri = r.getUrl();
                // rester dans l'app pour le serveur local ; ouvrir le navigateur sinon
                if (uri.getHost() != null
                        && (uri.getHost().equals("127.0.0.1") || uri.getHost().equals("localhost"))) {
                    return false;
                }
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                // P200 — plus de mémorisation de la dernière page /fm : un
                // lancement à froid repart sur l'interface Open WebUI.
                v.evaluateJavascript(SPEECH_POLYFILL, null);
                // P128 — shim speechSynthesis → AndroidTTS (voix locale)
                v.evaluateJavascript(assetJs("tts_polyfill.js"), null);
                // P134 — mode vocal : micro réel + transcription locale
                v.evaluateJavascript(assetJs("call_polyfill.js"), null);
                loadingPanel.setVisibility(View.GONE);
                webView.setVisibility(View.VISIBLE);
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            // P135/P143 — console JS captée dans data/logs/exec.log : les
            // traces ([call-dict], Call STT:, Kokoro TTS:) n'existaient que
            // dans logcat (inaccessible depuis l'appareil). Consultables dans
            // /fm → Journaux, et lisibles à distance via /fm/logs/tail.
            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage cm) {
                try {
                    String ts = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss",
                            java.util.Locale.US).format(new java.util.Date());
                    String ligne = "[" + ts + "] console." + cm.messageLevel().name()
                            .toLowerCase(java.util.Locale.US) + ": " + cm.message()
                            + " (" + cm.sourceId() + ":" + cm.lineNumber() + ")\n";
                    journalConsole(ligne);
                } catch (Exception ignored) {
                }
                return true;
            }

            // micro / caméra (dictée, vision) : on n'accorde QUE les ressources de
            // capture prévues, et seulement si l'app détient la permission système
            // correspondante (recommandation Android). Sinon : prompt système puis
            // refus de cette requête — l'utilisateur réessaie et ça passe.
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                mainHandler.post(() -> {
                    List<String> granted = new ArrayList<>();
                    List<String> needed = new ArrayList<>();
                    for (String r : request.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) {
                            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                                    == PackageManager.PERMISSION_GRANTED) {
                                granted.add(r);
                            } else {
                                needed.add(Manifest.permission.RECORD_AUDIO);
                            }
                        } else if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) {
                            if (checkSelfPermission(Manifest.permission.CAMERA)
                                    == PackageManager.PERMISSION_GRANTED) {
                                granted.add(r);
                            } else {
                                needed.add(Manifest.permission.CAMERA);
                            }
                        }
                    }
                    if (!needed.isEmpty()) {
                        requestPermissions(needed.toArray(new String[0]), PERMISSION_REQUEST_CODE);
                    }
                    if (granted.isEmpty()) {
                        request.deny();
                    } else {
                        request.grant(granted.toArray(new String[0]));
                    }
                });
            }

            @Override
            public void onPermissionRequestCanceled(PermissionRequest request) {
                // rien à libérer : les flux sont gérés par la page web
            }

            // upload de fichiers depuis le téléphone
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent = params != null && params.createIntent() != null
                        ? params.createIntent()
                        : new Intent(Intent.ACTION_GET_CONTENT).setType("*/*");
                try {
                    startActivityForResult(intent, FILE_CHOOSER_REQUEST);
                } catch (Exception e) {
                    startActivityForResult(
                            new Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
                                    .addCategory(Intent.CATEGORY_OPENABLE),
                            FILE_CHOOSER_REQUEST);
                }
                return true;
            }

            // P214 — popup OAuth (Google Drive / OneDrive) : ouverture dans une
            // WebView dédiée (dialogue plein écran), partageant cookies et
            // User-Agent navigateur. Le retour du jeton passe par postMessage
            // puis la popup se ferme (window.close → onCloseWindow).
            @Override
            public boolean onCreateWindow(WebView view, boolean isDialog,
                                          boolean isUserGesture, Message resultMsg) {
                WebView popup = new WebView(MainActivity.this);
                WebSettings ps = popup.getSettings();
                ps.setJavaScriptEnabled(true);
                ps.setDomStorageEnabled(true);
                ps.setJavaScriptCanOpenWindowsAutomatically(true);
                ps.setSupportMultipleWindows(true);
                ps.setUserAgentString(BROWSER_USER_AGENT);
                popup.setWebChromeClient(this);  // popups imbriquées + fermeture

                popup.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                        // L'OAuth navigue dans la popup (accounts.google.com,
                        // login.microsoftonline.com…) : on reste DANS la popup,
                        // jamais de bascule vers le navigateur système.
                        return false;
                    }
                });

                Dialog dlg = new Dialog(MainActivity.this,
                        android.R.style.Theme_Black_NoTitleBar_Fullscreen);
                dlg.setContentView(popup);
                dlg.setOnDismissListener(d -> {
                    try {
                        popup.stopLoading();
                        popup.destroy();
                    } catch (Exception ignored) {
                    }
                });
                dlg.show();
                popup.setTag(dlg);

                WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
                transport.setWebView(popup);
                resultMsg.sendToTarget();
                return true;
            }

            @Override
            public void onCloseWindow(WebView window) {
                Object tag = window.getTag();
                if (tag instanceof Dialog) {
                    ((Dialog) tag).dismiss();
                }
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        // P215 — sélecteur de dossier SAF : lire l'arbre en arrière-plan puis
        // renvoyer les fichiers à la page.
        if (requestCode == DIR_PICKER_REQUEST) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                final Uri tree = data.getData();
                new Thread(() -> {
                    final String json = buildDirectoryJson(tree);
                    runOnUiThread(() -> deliverDirectoryResult(json));
                }).start();
            } else {
                deliverDirectoryResult("{\"cancelled\":true}");
            }
            return;
        }
        if (requestCode == FILE_CHOOSER_REQUEST && filePathCallback != null) {
            Uri[] results = null;
            if (resultCode == RESULT_OK && data != null) {
                Uri uri = data.getData();
                if (uri != null) {
                    results = new Uri[]{uri};
                } else if (data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    results = new Uri[n];
                    for (int i = 0; i < n; i++) {
                        results[i] = data.getClipData().getItemAt(i).getUri();
                    }
                }
            }
            filePathCallback.onReceiveValue(results);
            filePathCallback = null;
        } else {
            super.onActivityResult(requestCode, resultCode, data);
        }
    }

    // P215 — renvoie le résultat du sélecteur de dossier à la page.
    private void deliverDirectoryResult(final String json) {
        if (webView != null) {
            webView.evaluateJavascript(
                    "window.__androidPickDirectory && window.__androidPickDirectory(" + json + ")",
                    null);
        }
    }

    private static String escapeJson(String s) {
        return (s == null ? "" : s).replace("\\", "\\\\")
                .replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r");
    }

    private String buildDirectoryJson(Uri treeUri) {
        org.json.JSONObject out = new org.json.JSONObject();
        org.json.JSONArray files = new org.json.JSONArray();
        long[] total = {0L};
        try {
            String rootId = android.provider.DocumentsContract.getTreeDocumentId(treeUri);
            collectDirectoryFiles(treeUri, rootId, "", files, total);
            out.put("files", files);
        } catch (Exception e) {
            return "{\"error\":\"" + escapeJson(String.valueOf(e)) + "\"}";
        }
        return out.toString();
    }

    private void collectDirectoryFiles(Uri treeUri, String dirId, String basePath,
                                       org.json.JSONArray files, long[] total) throws Exception {
        Uri children = android.provider.DocumentsContract
                .buildChildDocumentsUriUsingTree(treeUri, dirId);
        android.database.Cursor c = getContentResolver().query(children, new String[]{
                android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE}, null, null, null);
        if (c == null) {
            return;
        }
        try {
            while (c.moveToNext()) {
                String docId = c.getString(0);
                String name = c.getString(1);
                String mime = c.getString(2);
                if (name == null || name.startsWith(".")) {
                    continue;
                }
                if (android.provider.DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                    collectDirectoryFiles(treeUri, docId,
                            basePath.isEmpty() ? name : basePath + "/" + name, files, total);
                } else {
                    byte[] bytes = readDocument(treeUri, docId);
                    total[0] += bytes.length;
                    if (total[0] > DIR_PICKER_MAX_BYTES) {
                        throw new Exception("Le dossier dépasse la limite de 200 Mo");
                    }
                    org.json.JSONObject f = new org.json.JSONObject();
                    f.put("path", basePath);
                    f.put("name", name);
                    f.put("mime", mime == null ? "" : mime);
                    f.put("data", android.util.Base64.encodeToString(
                            bytes, android.util.Base64.NO_WRAP));
                    files.put(f);
                }
            }
        } finally {
            c.close();
        }
    }

    private byte[] readDocument(Uri treeUri, String docId) throws Exception {
        Uri docUri = android.provider.DocumentsContract.buildDocumentUriUsingTree(treeUri, docId);
        try (java.io.InputStream in = getContentResolver().openInputStream(docUri);
             java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream()) {
            if (in == null) {
                return new byte[0];
            }
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) {
                bos.write(buf, 0, n);
            }
            return bos.toByteArray();
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        // P210 — les préférences SearXNG de l'iframe /fm vivent dans les
        // cookies de la WebView : on force leur écriture sur disque pour que
        // la recherche web du modèle les voie même après mise en arrière-plan.
        WebViewCookies.flush();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        // P145 — garde-fou : jamais de canal notification bloqué en muet
        // si l'activité meurt pendant une session de reconnaissance.
        if (androidSpeech != null) {
            androidSpeech.unmuteNotifNow();
        }
        if (webView != null) {
            webView.destroy();
        }
        super.onDestroy();
    }
}
