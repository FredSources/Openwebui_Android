package org.openwebui.android;

import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Pont Java minimal vers le CookieManager de la WebView (P210).
 *
 * <p>Les préférences de l'iframe SearXNG {@code /fm} (langue, safe search,
 * catégories, moteurs) sont des cookies posés par l'instance embarquée dans la
 * WebView. Le backend Python tourne dans le même processus (Chaquopy) mais
 * utilise un client HTTP séparé : il lit ces cookies par {@link #get(String)}
 * pour les relayer à SearXNG au format {@code preferences=}.
 *
 * <p>Les méthodes du CookieManager sont invoquées sur le thread principal
 * (obligatoire pour WebView), avec un verrou court ; si l'appel a déjà lieu
 * sur ce thread, il est exécuté directement pour éviter tout interblocage.
 */
public final class WebViewCookies {

    private WebViewCookies() {}

    /** Cookie de l'hôte de {@code url} (chaîne vide si indisponible). */
    public static String get(final String url) {
        final String[] result = new String[] {""};
        runBlocking(() -> {
            try {
                String value = CookieManager.getInstance().getCookie(url);
                result[0] = value == null ? "" : value;
            } catch (Throwable ignored) {
                result[0] = "";
            }
        });
        return result[0];
    }

    /** Force l'écriture des cookies en mémoire sur le disque. */
    public static void flush() {
        runBlocking(() -> {
            try {
                CookieManager.getInstance().flush();
            } catch (Throwable ignored) {
                // CookieManager absent (WebView non initialisée) : rien à faire.
            }
        });
    }

    private static void runBlocking(final Runnable task) {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            task.run();
            return;
        }
        final CountDownLatch latch = new CountDownLatch(1);
        new Handler(Looper.getMainLooper()).post(() -> {
            try {
                task.run();
            } finally {
                latch.countDown();
            }
        });
        try {
            latch.await(2, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
