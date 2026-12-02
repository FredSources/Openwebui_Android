package org.openwebui.android;

import android.content.Context;

import java.io.File;

/**
 * P173/P194 — emplacement unique des données du mini-Debian : /root du rootfs.
 *
 * P194 (confinement) : les BINAIRES (proot, loader) et le ROOTFS restent dans
 * getFilesDir() (volume interne, seul utilisable pour l'exécution), et les
 * données vivent DANS le rootfs du conteneur. Racine unique depuis la
 * suppression du « storage » (v0.0.82) : `getFilesDir()/proot-distro/
 * containers/minidebian/rootfs/root` — le home de l'invité, vu NATIVEMENT en
 * `/root` par le shell root : aucun dossier externe (`getExternalFilesDir`,
 * $HOME, DATA_DIR) n'est monté dans le conteneur. Le même dossier est exposé
 * aux navigateurs via {@link MiniDebianDocumentsProvider} (Storage Access
 * Framework), exactement comme Termux expose son $HOME ; seul `rootfs/root/
 * work` est la zone de jonction du navigateur de fichiers (open_terminal).
 */
public final class MiniDebianStorage {

    private MiniDebianStorage() {
    }

    public static File get(Context context) {
        // P194 — racine du rootfs posé par Python sous getFilesDir().
        File rootfs = new File(context.getFilesDir(),
                "proot-distro/containers/minidebian/rootfs");
        return new File(rootfs, "root");
    }
}
