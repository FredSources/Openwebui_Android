#!/usr/bin/env python3
"""check_apk.py — vérifie qu'un APK livré contient bien la chaîne attendue.

Contrôles (chacun correspond à un incident réel du projet) :
  1. Modules Python critiques présents dans les bundles (pycrdt, msgspec,
     pydantic_core, jiter, orjson, rpds, uuid_utils, searx, open_webui).
  2. Shims présents (tiktoken, re2) et STUB pycrdt absent (il masquerait le natif).
  3. SearXNG complet : searx/settings.yml + searx/version_frozen.py (piège git).
  4. Noms de `.so` valides (SOABI Android ou .abi3) — piège pycrdt
     « aarch64-android-android ».
  5. Liaison bionic des natifs (aucun `libc.so.6`/`libm.so.6` = glibc) — piège msgspec.
  6. Frontend : `_app/` complet (piège ignoreAssetsPattern), index.html, pyodide
     (execute_code), et le bouton /fm (navigateur de fichiers).
  7. Routage embarqué : fm_browser (route /fm) présent dans main.
  8. Taille d'APK plausible.
  9. Nom d'APK cohérent avec le tag poussé (P93 : versionName == tag).

Usage : python3 scripts/check_apk.py dist/*.apk   (code retour != 0 si échec)
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

MODULES_PIP = ["pycrdt", "msgspec", "pydantic_core", "jiter", "orjson",
               "rpds", "uuid_utils", "asyncssh", "aiohttp", "multidict", "yarl",
               "frozenlist", "propcache", "aiohappyeyeballs", "pydantic_monty", "snowballstemmer"]  # P152 : asyncssh ; R165 : aiohttp 3.14.5 ; P217 : sandbox Monty ; P220 : v0.14.3 tool_search
MODULES_APP = ["open_webui", "searx", "tiktoken", "re2"]
VERSION_AMONT = b"## [0.13.5]"
# P203 — source unique de la version de livraison : le fichier VERSION
# à la racine du dépôt (écrit dans _android_version.py par apply_patches.sh).
VERSION_APK = (pathlib.Path(__file__).resolve().parents[1] / "VERSION") \
    .read_text(encoding="utf-8").strip()  # P152 : changelog embarqué = version amont réellement livrée
SUFFIXES_VALIDES = (".abi3.so", ".cpython-313-aarch64-linux-android.so", ".so")
GLIBC = re.compile(r"lib(c|m|dl)\.so\.[0-9]")

erreurs: list[str] = []
avertissements: list[str] = []


def err(msg: str) -> None:
    erreurs.append(msg)


def warn(msg: str) -> None:
    avertissements.append(msg)


def lire(archive: zipfile.ZipFile, nom: str) -> bytes | None:
    try:
        return archive.read(nom)
    except KeyError:
        return None


def check_modules(bundle: zipfile.ZipFile, label: str, attendus: list[str]) -> None:
    noms = bundle.namelist()
    for m in attendus:
        if not any(n.startswith(m + "/") or n.startswith(m + ".") for n in noms):
            err(f"{label} : module « {m} » absent")
    if any(n.startswith("pycrdt.") for n in noms):
        err(f"{label} : stub pycrdt présent (masquerait le module natif)")


def check_noms_so(bundle: zipfile.ZipFile, label: str) -> None:
    for n in bundle.namelist():
        if not n.endswith(".so"):
            continue
        base = n.split("/")[-1]
        stem = base.split(".")[0]
        if not any(base == stem + suffix for suffix in SUFFIXES_VALIDES):
            err(f"{label} : nom de .so non importable : {base} "
                f"(attendu : {stem}.cpython-313-aarch64-linux-android.so ou {stem}.abi3.so)")


def check_bionic(fichiers_so: list[pathlib.Path]) -> None:
    for so in fichiers_so:
        try:
            out = subprocess.run(["readelf", "-d", str(so)],
                                 capture_output=True, text=True, timeout=60).stdout
        except Exception as exc:
            warn(f"readelf impossible sur {so.name} : {exc}")
            continue
        for lib in re.findall(r"\[([^\]]+)\]", out):
            if GLIBC.search(lib):
                err(f"{so.name} : lie la glibc ({lib}) — non chargeable sur Android")


def check_apk(apk: pathlib.Path) -> None:
    taille = apk.stat().st_size
    if taille < 100 * 1024 * 1024:
        err(f"{apk.name} : taille suspecte ({taille / 1e6:.0f} Mo < 100 Mo)")
    if taille > 320 * 1024 * 1024:
        warn(f"{apk.name} : taille élevée ({taille / 1e6:.0f} Mo)")

    # P93 — cohérence du nom : chaque APK livré doit porter la version du TAG
    # (incident v0.0.44 : assets « OpenWebUI_Android-0.0.43-release.apk »
    # publiés sous le tag v0.0.44 — le versionName n'avait pas été bumpé).
    # Placé AVANT l'ouverture du zip : le contrôle ne dépend que du nom du
    # fichier livré, zéro risque de couper le bloc with (leçon du run
    # 42702951060 : « ZIP archive that was already closed »).
    ref = os.environ.get("GITHUB_REF") or ""
    if ref.startswith("refs/tags/"):
        tag = ref[len("refs/tags/"):]
    else:
        _des = subprocess.run(['git', 'describe', '--tags', '--exact-match'],
                              capture_output=True, text=True,
                              cwd=pathlib.Path(__file__).resolve().parent.parent)
        tag = _des.stdout.strip() if _des.returncode == 0 else ""
    if tag:
        attendu = tag.lstrip('v')
        if attendu not in apk.name:
            err(f"tag {tag} : {apk.name} ne porte pas la version {attendu} "
                f"— versionName de build.gradle ≠ tag")

    with zipfile.ZipFile(apk) as z:
        noms = z.namelist()

        # 6. frontend
        app_count = sum(1 for n in noms if n.startswith("assets/frontend/_app/"))
        if app_count < 500:
            err(f"{apk.name} : frontend incomplet ({app_count} fichiers _app/ < 500) "
                f"— piège ignoreAssetsPattern")
        for requis in ("assets/frontend/index.html",
                       "assets/frontend/pyodide/pyodide-lock.json"):
            if requis not in noms:
                err(f"{apk.name} : absent — {requis}")
        # P47/P124 : wheels supplémentaires garantis dans l'artefact
        # (statsmodels, pymupdf, patsy, pyyaml — sha256 conformes au lock).
        for motif in ("statsmodels-", "pymupdf-", "patsy-", "pyyaml-"):
            if not any(n.startswith("assets/frontend/pyodide/") and motif in n and n.endswith(".whl")
                       for n in noms):
                err(f"{apk.name} : wheel {motif}* absente de assets/frontend/pyodide/")
        if not any("assets/frontend/index.html" == n and lire(z, n) and b"/fm" in lire(z, n) or False
                   for n in noms):
            contenu_index = lire(z, "assets/frontend/index.html") or b""
            if b"/fm" not in contenu_index:
                err(f"{apk.name} : bouton /fm absent de index.html")
        # P167 — l'extraction Java doit cibler getFilesDir() (volume interne
        # exécutable, effacé à la désinstallation), jamais Android/data.
        dex = b"".join(lire(z, n) or b"" for n in noms if n.startswith("classes")
                       and n.endswith(".dex"))
        if dex and b"getFilesDir" not in dex:
            err(f"{apk.name} : getFilesDir absent des dex — extraction du "
                f"mini-Debian sous Android/data (noexec)")
        # P169 — la page /fm ouverte avant « Redémarrer l'application » doit
        # être restaurée (sinon l'utilisateur croit que le service a disparu).
        if dex and b"last_fm_url" not in dex:
            err(f"{apk.name} : last_fm_url absent des dex — retour au chat "
                f"après redémarrage au lieu de la page /fm")
        # P173 — le home du mini-Debian (rootfs/root) doit être exposé par un
        # DocumentsProvider SAF, comme Termux expose son $HOME. Sans la classe
        # dans les dex, le dossier existe mais n'apparaît pas dans le navigateur
        # de fichiers.
        for marqueur in (b"MiniDebianDocumentsProvider", b"MiniDebianStorage"):
            if dex and marqueur not in dex:
                err(f"{apk.name} : {marqueur.decode()} absent des dex — "
                    f"home mini-Debian invisible (SAF manquant)")
        # P175 — le libellé demandé doit être compilé dans l'APK, pas seulement
        # présent dans les sources Java.
        if dex and b"stockage sheel" not in dex:
            err(f"{apk.name} : commentaire « stockage sheel » absent des dex")
        # P123 : garde-fou contre la regression P121 — le patch 06 avait ete
        # regenere depuis une source vierge et la collecte de fichiers de
        # sortie P120 avait disparu du bundle (fichiers execute_code invisibles
        # au gestionnaire, display_file « introuvable »). Les appels fs:list /
        # fs:read doivent etre dans le noeud principal, pas seulement dans le
        # worker (qui les expose deja).
        noeuds = b"".join(
            lire(z, n) or b"" for n in noms
            if n.startswith("assets/frontend/_app/immutable/nodes/") and n.endswith(".js")
        )
        for marqueur in (b"fs:list", b"fs:read", b"/mnt/uploads"):
            if marqueur not in noeuds:
                err(f"{apk.name} : marqueur {marqueur!r} absent du noeud principal — "
                    f"pont de fichiers P120/P123 perdu")
        # P158 — la recompilation frontend depuis les sources Svelte (v2) a
        # fait disparaitre l'option du dropdown (P10 ne patchait que les chunks
        # JS précompilés). La recherche porte sur TOUS les .js de
        # _app/immutable (faux positif du run 45914805564, qui ne lisait que
        # nodes/). P203 : le moteur de recherche est désormais l'amont
        # « searxng », réglé par android_main.py (voir le contrôle
        # SEARXNG_QUERY_URL plus bas) : plus de marqueur frontend dédié, le
        # bouton de défilement du terminal (P188) prouve à lui seul que les
        # sources Svelte patchées ont bien été recompilées.
        js_immuable = b"".join(
            lire(z, n) or b"" for n in noms
            if n.startswith("assets/frontend/_app/immutable/") and n.endswith(".js")
        )
        # P188 — boutons de défilement local du terminal natif : sans eux,
        # l'historique n'est atteignable qu'à la molette, absente sur mobile.
        if b"Page pr\xc3\xa9c\xc3\xa9dente" not in js_immuable:
            err(f"{apk.name} : boutons de défilement du terminal natif absents "
                f"du frontend compilé (ascenseur P188)")

        # P160 — mini-Debian embarqué (proot + bibliothèques bionic + rootfs).
        # Le rootfs est extrait par MainActivity vers filesDir/minidebian ;
        # son absence rend le « Shell root » inopérant sans message d'erreur.
        # P182 — le proot de termux-packages est compilé avec
        # PROOT_UNBUNDLE_LOADER : son loader statique DOIT être embarqué,
        # sinon il exécute le chemin privé /data/data/com.termux/... d'une
        # autre application et tous les ELF invités échouent en EACCES.
        for requis in ("assets/minidebian/loader",
                       "assets/minidebian/proot",
                       "assets/minidebian/rootfs.tar.xz",
                       "assets/minidebian/manifest.json",
                       "assets/minidebian/libtalloc.so.2",
                       "assets/minidebian/libandroid-shmem.so",
                       "assets/minidebian/init-environment.sh",
                       "assets/minidebian/monty"):
            if requis not in noms:
                err(f"{apk.name} : absent — {requis} (mini-Debian P160/P211)")
        # P182 — proot et loader doivent provenir du MÊME paquet Termux :
        # un loader d'une autre révision peut parler un protocole différent.
        for nom, attendu in (
                ("assets/minidebian/proot",
                 "3621937c1c5a98d0d39ca599af573a6bc15128690606d535e8b05da00cec4f41"),
                ("assets/minidebian/loader",
                 "1da54355333cca3fb6ee10e3b82a24df24fb230c99241ce83809bf9e240609b5")):
            donnees = lire(z, nom)
            if donnees and hashlib.sha256(donnees).hexdigest() != attendu:
                err(f"{apk.name} : {nom} ne correspond pas au couple "
                    f"proot/loader 5.1.107.102 (P182)")
        racine = lire(z, "assets/minidebian/rootfs.tar.xz") or b""
        if racine and len(racine) > 100_000_000:
            err(f"{apk.name} : rootfs trop volumineux ({len(racine)} octets)")

    # 4/5. natifs de lib/

        with tempfile.TemporaryDirectory() as tmp:
            so_lib = []
            for n in noms:
                if n.startswith("lib/") and n.endswith(".so"):
                    p = pathlib.Path(tmp) / n.split("/")[-1]
                    p.write_bytes(z.read(n))
                    so_lib.append(p)
            check_bionic(so_lib)

        # 1/2/3/4. bundles Python
        for bundle_nom in ("assets/chaquopy/app.imy",
                           "assets/chaquopy/requirements-common.imy",
                           "assets/chaquopy/requirements-arm64-v8a.imy"):
            donnees = lire(z, bundle_nom)
            if donnees is None:
                err(f"{apk.name} : bundle absent — {bundle_nom}")
                continue
            with tempfile.TemporaryDirectory() as tmp:
                bpath = pathlib.Path(tmp) / "b.zip"
                bpath.write_bytes(donnees)
                with zipfile.ZipFile(bpath) as bundle:
                    label = pathlib.Path(bundle_nom).name
                    if "app.imy" in bundle_nom:
                        noms_b = bundle.namelist()
                        # P160/P162 — Open Terminal, proot-distro et xterm.js
                        # sont copiés dans src/ puis embarqués dans app.imy.
                        for module in ("open_terminal/main.pyc",
                                       "proot_distro/helpers/rootfs.pyc"):
                            if not any(n.endswith(module) for n in noms_b):
                                err(f"{label} : {module} absent (service P160)")
                        # P166 — Android peut n'exposer aucun périphérique PTY
                        # utilisable (`Out of PTY devices` dès l'ouverture). Le
                        # repli shell sans PTY et sa journalisation doivent être
                        # réellement compilés dans l'APK, pas seulement présents
                        # dans les patchs du dépôt.
                        ot_pyc = [bundle.read(n) for n in noms_b
                                  if n.endswith("open_terminal/main.pyc")]
                        if ot_pyc and not any(b"P166" in o for o in ot_pyc):
                            err(f"{label} : marqueur P166 absent de "
                                f"open_terminal/main.pyc (repli sans PTY non embarqué)")
                        # P167 — Android/data est monté en noexec : sans le
                        # volume exécutable interne, proot échoue avec Errno 13
                        # dès l'ouverture du Shell root. Les trois marqueurs
                        # (Java, Python, service) doivent être compilés dans
                        # l'APK, pas seulement présents dans le dépôt.
                        if ot_pyc and not any(b"P167" in o for o in ot_pyc):
                            err(f"{label} : marqueur P167 absent de "
                                f"open_terminal/main.pyc (diagnostic proot non embarqué)")
                        # P168 — le bit exécutable n'étant pas conservé dans les
                        # assets, il doit être réappliqué côté runner et le
                        # refus d'exécution journalisé avec errno/mode/racine.
                        if ot_pyc and not any(b"P168" in o for o in ot_pyc):
                            err(f"{label} : marqueur P168 absent de "
                                f"open_terminal/main.pyc (diagnostic errno non embarqué)")
                        # P169 — Errno 13 sans ligne de diagnostic sur l'appareil :
                        # le logger open_terminal n'a pas de handler fichier.
                        # Le journal direct et le home /root (racine du rootfs
                        # depuis P194, storage supprimé en v0.0.82) doivent être
                        # compilés dans l'APK, pas seulement dans les patchs.
                        if ot_pyc and not any(b"P169" in o for o in ot_pyc):
                            err(f"{label} : marqueur P169 absent de "
                                f"open_terminal/main.pyc (diagnostic direct absent)")
                        # P176/P184 — Android FOURNIT un PATH bionic. Le
                        # setdefault() de P176 le conservait ; P184 force le
                        # PATH Debian sous proot. Le marqueur de log prouve
                        # que le forcing est dans le bytecode livré.
                        if ot_pyc and not any(b"P176 PATH Debian" in o for o in ot_pyc):
                            err(f"{label} : marqueur P176 absent de "
                                f"open_terminal/main.pyc (PATH du shell perdu)")
                        if ot_pyc and not any(b"P184 forc\xc3\xa9 sous proot" in o
                                              for o in ot_pyc):
                            err(f"{label} : marqueur P184 absent de "
                                f"open_terminal/main.pyc (PATH bionic non remplacé)")
                        # P178 — proot quittait avec le code 1 dès la fin de la
                        # première commande ; le relais croyait le shell mort.
                        if ot_pyc and not any(b"P178 --kill-on-exit" in o for o in ot_pyc):
                            err(f"{label} : marqueur P178 absent de "
                                f"open_terminal/main.pyc (shell prématurément fermé)")
                        # P192 — le websocket `/api/terminals/{id}` ne gérait que
                        # pty/winpty : une session backend `pipe` (repli sans
                        # pty.openpty sur l'appareil) retombait dans la branche
                        # winpty et lisait session["pty_process"] → KeyError à la
                        # connexion → « ne peut pas ouvrir de terminal ». La
                        # branche pipe du resize doit être compilée dans l'APK.
                        if ot_pyc and not any(b"P192 resize websocket ignor\xc3\xa9" in o
                                              for o in ot_pyc):
                            err(f"{label} : branche pipe du websocket absente de "
                                f"open_terminal/main.pyc (KeyError winpty P192)")
                        # P193 — en backend `pipe` sans tty, la ligne de sortie du
                        # shell arrive en `\n` nu (escalier) et la touche Entrée du
                        # client (`\r`) n'est pas un terminateur de ligne pour
                        # bash/apt (échec de validation des prompts [Y/n]). La
                        # constante de repli P193 (émulation ONLCR sur la sortie,
                        # ICRNL sur l'entrée) doit être compilée dans l'APK,
                        # pas seulement présente dans les patchs du dépôt.
                        if ot_pyc and not any(b"P193 repli pipe" in o
                                              for o in ot_pyc):
                            err(f"{label} : marqueur P193 absent de "
                                f"open_terminal/main.pyc (ONLCR/ICRNL pipe non embarqué)")
                        # P191 — le postinst ca-certificates fait mktemp dans
                        # $TMPDIR : l'héritage du TMPDIR applicatif (files/tmp,
                        # Android/data, non bindé dans l'invité) faisait échouer
                        # dpkg --configure en « No such file or directory ».
                        # sanitized_environ rabat TMPDIR/TMP sur /tmp du rootfs :
                        # la constante nommée doit être compilée dans env.pyc.
                        env_pyc = [bundle.read(n) for n in noms_b
                                   if n.endswith("open_terminal/env.pyc")]
                        if env_pyc and not any(
                                b"_P191_GUEST_TMPDIR" in o for o in env_pyc):
                            err(f"{label} : rebat TMPDIR absent de "
                                f"open_terminal/env.pyc (mktemp postinst en erreur P191)")
                        # P197 — HOME de l'invité : l'application lance Open Terminal
                        # avec HOME pointant vers le files_dir (Android/data, FUSE),
                        # jamais bindé dans le rootfs : cd ~, git, ~/.config de
                        # l'invité cassent. Depuis v0.0.82, sanitized_environ rabat
                        # HOME sur /root du rootfs quand le terminal est ACTIF dans
                        # la configuration Open WebUI (machine locale P172) — la
                        # constante nommée doit être compilée dans env.pyc. Le
                        # remplacement de l'ancien entraînement « storage » est
                        # contrôlé par l'absence d'OPENWEBUI_ANDROID_STORAGE plus bas.
                        if env_pyc and not any(
                                b"_P197_GUEST_HOME" in o for o in env_pyc):
                            err(f"{label} : rebat HOME de l'invité absent de "
                                f"open_terminal/env.pyc (cd ~ de l'invité en erreur P197)")
                        # P190 — le handler du logger open_terminal filtre les
                        # WARNING : l'errno exact de pty.openpty() (cause du
                        # repli pipe) n'atteignait jamais serveur.log. Le journal
                        # direct d'Android doit être compilé dans l'APK.
                        if ot_pyc and not any(b"P190 pty.openpty() indisponible" in o
                                              for o in ot_pyc):
                            err(f"{label} : diagnostic openpty absent de "
                                f"open_terminal/main.pyc (errno jamais journalisé P190)")
                        # P190 — fake root proot-distro : le `-0` legacy laisse
                        # le noyau appliquer ses vrais contrôles avec l'uid réel
                        # de l'app et dpkg échoue (« Permission denied » sur
                        # status-old et les liens de secours). Le préfixe
                        # change-id/link2symlink/sysvipc/-L doit être compilé
                        # dans runner.pyc, pas seulement présent dans les patchs.
                        run_pyc = [bundle.read(n) for n in noms_b
                                   if n.endswith("open_terminal/utils/runner.pyc")]
                        if run_pyc and not any(b"--change-id=0:0" in o for o in run_pyc):
                            err(f"{label} : fake root P190 absent de "
                                f"open_terminal/utils/runner.pyc (dpkg en EACCES)")
                        # P195 — run_command (/execute) passait par create_runner,
                        # dont _PTY_AVAILABLE n'est qu'un test d'import : quand
                        # pty.openpty() échoue à l'exécution sur l'appareil (« Out
                        # of PTY devices » P166), l'exception remontait non gérée →
                        # HTTP 500. Depuis P195, create_runner tente PtyRunner,
                        # replie sur PipeRunner à l'OSError, force le shell
                        # OPENWEBUI_ANDROID_SHELL (P179 usrmerge) et le PATH
                        # Debian (P176). Le marqueur de repli doit être dans le
                        # bytecode livré, pas seulement dans les patchs.
                        if run_pyc and not any(b"P195 pty.openpty() indisponible" in o
                                               for o in run_pyc):
                            err(f"{label} : repli pipe P195 absent de "
                                f"open_terminal/utils/runner.pyc (run_command en 500)")
                        if run_pyc and not any(b"OPENWEBUI_ANDROID_SHELL" in o
                                               for o in run_pyc):
                            err(f"{label} : shell P195 absent de "
                                f"open_terminal/utils/runner.pyc (/bin/bash codé en dur)")
                        am_pyc = [bundle.read(n) for n in noms_b
                                  if n.endswith("android_main.pyc")]
                        if am_pyc and not any(
                                b"OPEN_TERMINAL_MAX_SESSIONS" in o for o in am_pyc):
                            err(f"{label} : limite de sessions absente de "
                                f"android_main.pyc (accumulation des PTY possible)")
                        if am_pyc and not any(
                                b"OPENWEBUI_ANDROID_EXEC_HOME" in o for o in am_pyc):
                            err(f"{label} : volume exécutable interne absent de "
                                f"android_main.pyc (proot resterait sous noexec)")
                        # v0.0.82 — suppression du « storage » : le home du
                        # mini-Debian est la racine unique (rootfs/root), seule
                        # la zone de jonction `work` reste partagée (SAF, file
                        # browser open_terminal). Un ancien APK qui embarquerait
                        # encore OPENWEBUI_ANDROID_STORAGE créerait un dossier
                        # /root/storage fantôme : le contrôle vérifie l'ABSENCE
                        # du marqueur (remplace le contrôle de présence P173).
                        if am_pyc and any(
                                b"OPENWEBUI_ANDROID_STORAGE" in o for o in am_pyc):
                            err(f"{label} : marqueur storage présent dans "
                                f"android_main.pyc (v0.0.82 : /root/storage supprimé)")
                        # P203 — recherche web : le moteur amont « searxng »
                        # est pointé sur l'instance locale par android_main.py
                        # (défaut d'environnement + migration des anciennes
                        # valeurs). Sans ce réglage, la recherche web reste
                        # sans URL et le menu « moteur » sans instance.
                        if am_pyc and not any(
                                b"SEARXNG_QUERY_URL" in o for o in am_pyc):
                            err(f"{label} : réglage SEARXNG_QUERY_URL absent de "
                                f"android_main.pyc (recherche web sans instance locale)")
                        # P217 — sandbox Monty : worker `monty` embarqué (asset
                        # minidebian/monty) et MONTY_BIN pointé dans android_main.
                        if am_pyc and not any(b"MONTY_BIN" in o for o in am_pyc):
                            err(f"{label} : MONTY_BIN absent de android_main.pyc "
                                f"(run_program sans worker Monty)")
                        # P210 — préférences de l'iframe /fm : le pont Java
                        # (appelé par reflection depuis Python) et le module
                        # Python doivent être livrés ensemble ; sans eux, la
                        # recherche ignore les réglages de la page embarquée.
                        if dex and b"WebViewCookies" not in dex:
                            err(f"{label} : pont WebViewCookies absent des dex "
                                f"(préférences /fm ignorées)")
                        ac_pyc = [bundle.read(n) for n in noms_b
                                  if n.endswith("android_cookies.pyc")]
                        if not ac_pyc or not any(
                                b"preferences" in o and b"normaliser_options" in o
                                for o in ac_pyc):
                            err(f"{label} : android_cookies.pyc absent ou incomplet "
                                f"(blob preferences= / options du modèle)")
                        # P189 — relais WebSocket du terminal : sans la
                        # désactivation du délai de lecture, une session muette
                        # est fermée au bout de 300 s et le client affiche
                        # « Connection interrupted ».
                        mach_pyc = [bundle.read(n) for n in noms_b
                                    if n.endswith("routers/machines.pyc")]
                        if mach_pyc and not any(b"heartbeat" in o for o in mach_pyc):
                            err(f"{label} : relais terminal sans heartbeat dans "
                                f"routers/machines.pyc (P189)")
                        # P176/P177 — deux régressions observées sur l'appareil :
                        # proot écrivait dans le /tmp de Termux (Permission denied)
                        # et uvicorn ws="none" renvoyait 404/401 au relais /fm.
                        # Les journaux sont des chaînes compilées : leur
                        # présence prouve que le correctif est dans l'APK.
                        # P179 — le rootfs glibc doit être vérifié dans les
                        # journaux et proot ne doit plus écrire sous Android/data.
                        # P180 — un rootfs complet mais avec un chargeur
                        # glibc en 0644 refusait l'execve de bash (EACCES).
                        # Les deux marqueurs prouvent que le correctif est
                        # réellement compilé dans l'APK livrée.
                        for marqueur in (b"P179 PROOT_TMP_DIR",
                                         b"P179 diagnostic rootfs",
                                         b"P179 extraction rootfs filter=tar",
                                         b"P179 shell Debian retenu",
                                         b"P180 preflight bash Debian",
                                         b"P180 chmod loader et ELF du rootfs",
                                         b"P181 chargeur r\xc3\xa9el install\xc3\xa9 dans le rootfs",
                                         b"P181 diagnostic invit\xc3\xa9",
                                         b"P182 PROOT_LOADER=",
                                         b"P187 apt pr\xc3\xa9par\xc3\xa9",
                                         b"APT::Sandbox::Seccomp",
                                         b"deb.debian.org/debian trixie",
                                         b"P190 sonde \xc3\xa9criture dpkg REFUS\xc3\x89E",
                                         b"P190 r\xc3\xa9paration",
                                         b"P191 /tmp du rootfs non garanti",
                                         b"P177 WebSocket 8889"):
                            if am_pyc and not any(marqueur in o for o in am_pyc):
                                err(f"{label} : marqueur "
                                    f"{marqueur.decode('utf-8', 'replace')} absent de "
                                    f"android_main.pyc (correctif shell WebSocket perdu)")
                        for xterm in ("xterm.js", "xterm.css", "addon-fit.js",
                                      "addon-web-links.js"):
                            if not any(n.endswith("static/xterm/" + xterm)
                                       for n in noms_b):
                                err(f"{label} : static/xterm/{xterm} absent "
                                    f"(Shell root P162)")
                        for requis in ("searx/settings.yml", "searx/version_frozen.py"):
                            if requis not in noms_b:
                                err(f"{label} : absent — {requis} (piège git SearXNG)")
                        check_modules(bundle, label, MODULES_APP)
                        # P152 : le changelog sert à l'UI (pkgutil.get_data).
                        # Vérifier la version amont réellement embarquée évite de
                        # livrer une APK v0.13.4 sous une étiquette v0.13.5.
                        changelog = bundle.read("open_webui/CHANGELOG.md") \
                            if "open_webui/CHANGELOG.md" in noms_b else b""
                        if VERSION_AMONT not in changelog:
                            err(f"{label} : changelog embarqué sans {VERSION_AMONT.decode()} "
                                f"(montée amont P152 perdue)")
                        # route /fm : chercher dans les .pyc (le zip est compressé)
                        if not any(b"fm_browser" in bundle.read(n)
                                   for n in noms_b if n.endswith(".pyc")):
                            err(f"{label} : route /fm (fm_browser) absente du code embarqué")
                        # P124/P125 : le correctif doit être présent dans le
                        # .pyc embarqué, pas seulement dans les sources du dépôt.
                        outils = [bundle.read(n) for n in noms_b
                                  if n.endswith("android_tools.pyc")]
                        if not outils:
                            err(f"{label} : android_tools.pyc absent")
                        else:
                            for marqueur in (b"P124/P125 fichiers enregistres",
                                             b"P126 echec enregistrement", b"pyyaml"):
                                if not any(marqueur in o for o in outils):
                                    err(f"{label} : marqueur {marqueur!r} absent de "
                                        f"android_tools.pyc (P124/P126 perdu)")
                        # P151 : le garde-fou OCR PDF doit accompagner le .pyc embarque.
                        pdfs = [bundle.read(n) for n in noms_b if n.endswith("pdf.pyc")]
                        if not pdfs:
                            err(f"{label} : retrieval/loaders/pdf.pyc absent")
                        elif not any(b"P151 OCR PDF ignore" in o for o in pdfs):
                            err(f"{label} : marqueur P151 absent de pdf.pyc "
                                f"(garde-fou OCR PDF perdu)")
                        # P153 : v0.13.5 créait RUN_DIR dans /tmp en dur
                        # (PermissionError au démarrage sur Android). Le
                        # marqueur du docstring doit être dans le .pyc livré.
                        managed = [bundle.read(n) for n in noms_b
                                   if n.endswith("machines/managed.pyc")]
                        if not managed:
                            err(f"{label} : machines/managed.pyc absent")
                        elif not any(b"P153 : RUN_DIR suit TMPDIR" in o for o in managed):
                            err(f"{label} : marqueur P153 absent de managed.pyc "
                                f"(chemin /tmp en dur restauré)")
                        # R165 : les patchs de compatibilité 31/36/38 et le
                        # hunk de 20 ont été retirés : exiger l'absence du
                        # helper de repli P154 dans aws.pyc. Les dist-info des
                        # versions reconstruites sont, elles, dans le bundle
                        # requirements-common.imy (contrôle plus bas).
                        aws = [bundle.read(n) for n in noms_b
                               if n.endswith("utils/aws.pyc")]
                        if not aws:
                            err(f"{label} : utils/aws.pyc absent")
                        elif any(b"client_session_kwargs" in o for o in aws):
                            err(f"{label} : helper P154 encore embarqué "
                                f"(patch 38 non retiré)")
                        # P155 — demande utilisateur : /fm → SearXNG doit
                        # proposer « Service » et « Moteur de recherche ».
                        # Le marqueur du docstring prouve que le patch
                        # android_fm.py n'a pas été écrasé à la reconstruction.
                        # P203 — la version de livraison vient du fichier
                        # VERSION (écrit dans _android_version.py) : le
                        # contrôle la compare à la valeur courante du dépôt,
                        # ce qui remplace l'ancien « nouvelle version présente
                        # ET ancienne absente » (P160/P198).
                        version_pyc = [bundle.read(n) for n in noms_b
                                       if n.endswith("_android_version.pyc")]
                        if not version_pyc:
                            err(f"{label} : _android_version.pyc absent — "
                                f"version de livraison non embarquée (P203)")
                        elif not any(VERSION_APK.encode() in o for o in version_pyc):
                            err(f"{label} : version embarquée ≠ fichier VERSION "
                                f"(attendu {VERSION_APK})")
                        fm = [bundle.read(n) for n in noms_b
                              if n.endswith("android_fm.pyc")]
                        if not fm:
                            err(f"{label} : android_fm.pyc absent")
                        elif not any(b"P155 : /fm SearXNG expose deux sous-onglets" in o for o in fm):
                            err(f"{label} : marqueur P155 absent de android_fm.pyc "
                                f"(sous-onglets SearXNG perdus)")
                        elif not any(b"P159 : premier niveau" in o for o in fm):
                            err(f"{label} : marqueur P159 absent de android_fm.pyc "
                                f"(barre d'onglets redondante revenue)")
                        elif any(b'<div class="tabs">' in o for o in fm):
                            err(f"{label} : barre d'onglets de premier niveau "
                                f"présente dans android_fm.pyc")
                        elif any(b'@@ONGLETS@@' in o for o in fm):
                            err(f"{label} : placeholder @@ONGLETS@@ résiduel — "
                                f"NameError sur la page Open WebUI (R161)")
                        elif any(b'Tester la recherche' in o for o in fm):
                            err(f"{label} : bouton « Tester la recherche » "
                                f"toujours embarqué (R162)")
                        elif not any(b"R163 : surlignement" in o for o in fm):
                            err(f"{label} : marqueur R163 absent de android_fm.pyc "
                                f"(surlignement Paramètres non corrigé)")
                        # P203 : le pied de page /fm ne porte plus la version
                        # en dur — il la lit dans open_webui._android_version.
                        # L'absence de toute référence prouve qu'un APK daté
                        # ne peut plus afficher une version périmée.
                        elif not any(b"_android_version" in o for o in fm):
                            err(f"{label} : android_fm.pyc ne référence plus "
                                f"open_webui._android_version (pied de page /fm sans version)")
                        # P164 — régressions vues sur appareil : ';' avant
                        # .catch (SyntaxError « Unexpected token . » qui cassait
                        # tout le panneau), addons xterm 6 exposés sous forme
                        # d'espace de noms UMD (FitAddon.FitAddon), et boutons
                        # de pilotage restés dans le Shell root. Le Shell root
                        # est désormais une iframe autonome, comme SearXNG.
                        elif not any(b"P164 : Shell root isol" in o for o in fm):
                            err(f"{label} : marqueur P164 absent de android_fm.pyc "
                                f"(correctif iframe/UMD non embarqué)")
                        elif not any(b'src="/fm/ot/terminal"' in o for o in fm):
                            err(f"{label} : iframe /fm/ot/terminal absente — "
                                f"Shell root revenues dans la page /fm")
                        elif not any(b'ctor(window.FitAddon,"FitAddon")' in o
                                     for o in fm):
                            err(f"{label} : résolution UMD de FitAddon absente "
                                f"(TypeError « FitAddon is not a constructor »)")
                        elif not any(b'fitAddon.fit();' in o for o in fm):
                            err(f"{label} : FitAddon.fit() absent — "
                                f"Terminal.fit() n'existe pas, le PTY n'est pas dimensionné")
                        elif any(b'new FitAddon()' in o for o in fm) or any(
                                b'new WebLinksAddon()' in o for o in fm):
                            err(f"{label} : constructeur xterm global utilisé "
                                f"à tort (addons UMD 6)")
                        elif any(b'};.catch' in o for o in fm) or any(
                                b'});.catch' in o for o in fm):
                            err(f"{label} : relais de reset rompu avant .catch "
                                f"(SyntaxError sur /fm)")
                        # P165 — ouverture du shell à la demande : sans ce
                        # démarrage, l'iframe reste sur « service arrêté »
                        # quand le service local n'a pas été lancé au boot.
                        # (`service_control` est présent mais ses arguments
                        # sont marshalisés séparément dans le .pyc : on exige
                        # le marqueur de version P165, lui bien contigu.)
                        elif not any(b"P165" in o for o in fm):
                            err(f"{label} : marqueur P165 absent de android_fm.pyc "
                                f"(démarrage du shell à la demande non embarqué)")
                        # P166 — réutilisation du shell existant et sondage
                        # journalisé : sans ces marqueurs, chaque chargement de
                        # l'iframe ouvre un PTY supplémentaire et l'appareil
                        # renvoie « Out of PTY devices » dès le démarrage.
                        elif not any(b"P166" in o for o in fm):
                            err(f"{label} : marqueur P166 absent de android_fm.pyc "
                                f"(réutilisation du shell non embarquée)")
                        # P167 — une erreur applicative (Errno 13, PTY épuisé)
                        # ne doit pas déclencher 20 relances du service.
                        elif not any(b"P167" in o for o in fm):
                            err(f"{label} : marqueur P167 absent de android_fm.pyc "
                                f"(diagnostic immédiat non embarqué)")
                        # P168 — retour visuel des boutons de service et
                        # diagnostic honnête quand proot est au bon endroit.
                        elif not any(b"P168" in o for o in fm):
                            err(f"{label} : marqueur P168 absent de android_fm.pyc "
                                f"(retour des boutons non embarqué)")
                        # P169 — bouton Actualiser du moteur SearXNG et
                        # restauration de la page /fm après redémarrage de
                        # l'application (marqueur dans android_fm.pyc).
                        elif not any(b"P169" in o for o in fm):
                            err(f"{label} : marqueur P169 absent de android_fm.pyc "
                                f"(bouton Actualiser non embarqué)")
                        # P187 — la page « Service » d'Open Terminal doit
                        # afficher la configuration à reporter dans Open WebUI
                        # (URL + clé API de la machine embarquée), sans écrire
                        # la clé dans le HTML rendu.
                        elif not any(b"/fm/ot/key" in o for o in fm):
                            err(f"{label} : route /fm/ot/key absente de "
                                f"android_fm.pyc (clé API non consultable)")
                        elif not any(b'id="ot-key-show"' in o for o in fm):
                            err(f"{label} : bloc de configuration Open WebUI "
                                f"absent de android_fm.pyc (page Service)")
                        # P188 — l'ascenseur du Shell root doit offrir un
                        # défilement local (début, page précédente/suivante,
                        # retour au prompt) : le geste seul est inutilisable
                        # dans la WebView Android.
                        elif not any(b'id="otnav"' in o for o in fm):
                            err(f"{label} : boutons de défilement absents de "
                                f"android_fm.pyc (ascenseur P188)")
                    elif "requirements-common" in bundle_nom:
                        check_modules(bundle, label, MODULES_PIP)
                        # R165 : aiohttp 3.14.5 remplace le 3.10.10 épinglé par
                        # l'index Chaquopy. Les dist-info ne sont PAS dans
                        # app.imy mais dans requirements-common.imy (piège du
                        # run #46077668862 : 12 faux positifs). Leur présence
                        # prouve que les neuf wheels cross-buildés ont été
                        # installés, et non ceux du dépôt de paquets.
                        dist_infos = {
                            "aiohttp": "3.14.5",
                            "multidict": "7.2.1",
                            "yarl": "1.25.1",
                            "frozenlist": "1.8.0",
                            "propcache": "0.5.4",
                            "aiohappyeyeballs": "2.7.1",
                        }
                        noms_comm = bundle.namelist()
                        for module, version in dist_infos.items():
                            prefixe = f"{module}-{version}.dist-info/"
                            if not any(n.startswith(prefixe) for n in noms_comm):
                                err(f"{label} : {prefixe} absent "
                                    f"(montée aiohttp R165 perdue)")
                    check_noms_so(bundle, label)
                    so_internes = []
                    with tempfile.TemporaryDirectory() as tmp2:
                        for n in bundle.namelist():
                            if n.endswith(".so"):
                                p = pathlib.Path(tmp2) / n.split("/")[-1]
                                p.write_bytes(bundle.read(n))
                                so_internes.append(p)
                        check_bionic(so_internes)




def main() -> int:
    apks = [pathlib.Path(a) for a in sys.argv[1:]]
    if not apks:
        print("usage : check_apk.py <apk>…")
        return 2
    for apk in apks:
        print(f"=== {apk.name} ({apk.stat().st_size / 1e6:.1f} Mo)")
        check_apk(apk)
    for w in avertissements:
        print(f"  AVERTISSEMENT : {w}")
    if erreurs:
        for e in erreurs:
            print(f"  ERREUR : {e}")
        print(f"\nÉCHEC : {len(erreurs)} erreur(s)")
        return 1
    print("\nOK : chaîne APK conforme ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
