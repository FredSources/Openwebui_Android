package org.openwebui.android;

import android.content.Context;

import java.io.File;
import java.io.FileWriter;

/**
 * P173/P194 — emplacement unique du « storage » du mini-Debian.
 *
 * P194 (confinement) : les BINAIRES (proot, loader) et le ROOTFS restent dans
 * getFilesDir() (volume interne, seul utilisable pour l'exécution), mais le
 * stockage de DONNÉES vit lui aussi DANS le rootfs du conteneur :
 * getFilesDir()/proot-distro/containers/minidebian/rootfs/root/storage.
 * C'est le fichier `/root/storage` vu NATIVEMENT par le shell root : aucun
 * dossier externe (`getExternalFilesDir`, $HOME, DATA_DIR) n'est monté dans
 * le conteneur. Le même dossier est exposé au navigateur de fichiers via
 * {@link MiniDebianDocumentsProvider} (Storage Access Framework), exactement
 * comme Termux expose son $HOME.
 */
public final class MiniDebianStorage {

    private MiniDebianStorage() {
    }

    public static File get(Context context) {
        // P194 — racine du rootfs posé par Python sous getFilesDir().
        File rootfs = new File(context.getFilesDir(),
                "proot-distro/containers/minidebian/rootfs");
        File storage = new File(new File(rootfs, "root"), "storage");
        try {
            storage.mkdirs();
        } catch (Exception ignore) {
            // le storage reste utilisable si un parent ne peut pas être créé
        }

        File notice = new File(storage, "LISEZ-MOI.txt");
        if (!notice.exists()) {
            try (FileWriter writer = new FileWriter(notice)) {
                writer.write("Stockage du mini-Debian OpenWebUI Android\n"
                        + "\n"
                        + "Ce dossier est exposé dans le navigateur de fichiers via\n"
                        + "OpenWebUI Android > Mini Debian (Storage Access Framework).\n"
                        + "Dans le shell root, il EST /root/storage (natif dans le\n"
                        + "conteneur mini-Debian, aucun dossier externe monté).\n"
                        + "Les fichiers déposés ici sont visibles des deux côtés.\n"
                        + "\n"
                        + "Binaires et rootfs (non modifiables ici) :\n"
                        + new File(context.getFilesDir(), "minidebian").getAbsolutePath() + "\n");
            } catch (Exception ignore) {
                // le storage reste utilisable même si la notice ne peut pas être écrite
            }
        }
        return storage;
    }
}
