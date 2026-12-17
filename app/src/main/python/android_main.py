"""android_main.py — point d'entrée Python de l'APK (appelé par MainActivity).

Prépare l'environnement (données dans le stockage privé de l'app, clé secrète
persistée, chemins du frontend embarqué) puis lance le serveur Open WebUI dans
un thread daemon sur 127.0.0.1. Idempotent : plusieurs appels ne lancent
qu'un seul serveur.
"""
from __future__ import annotations

import logging
import os
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger("android_main")

_lock = threading.Lock()
_started = False

APP_PORT = 8080
OPEN_TERMINAL_PORT = 8889


_uvicorn_server = None
_searx_httpd = None
_searx_actif = False
# P160/P163 — service Open Terminal embarqué (mini-Debian sous proot).
_ot_server = None
_ot_actif = False


def _port_actif(port: int) -> bool:
    """P169 — état RÉEL d'un service local, indépendant des variables de thread.

    Les boutons peuvent être utilisés juste après un redémarrage de l'app :
    `_ot_actif` est alors faux alors que le service tourne déjà, ou vrai alors
    que le thread uvicorn est mort. Un connect TCP sur 127.0.0.1 ne coûte rien
    et dit la vérité sur le port attendu.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False


def _load_env_file(data_dir: Path, override: bool = False) -> None:
    """Charge `data/openwebui.env` (KEY=VALUE) AVANT l'import d'open_webui.

    Sert à configurer le RAG par services distants sans rebuilder l'APK, ex. :
        VECTOR_DB=qdrant
        QDRANT_URI=https://xxx.cloud.qdrant.io
        QDRANT_API_KEY=...
        RAG_EMBEDDING_ENGINE=openai
        RAG_OPENAI_API_BASE_URL=https://api.openai.com/v1
        RAG_OPENAI_API_KEY=sk-...
    Les valeurs déjà présentes dans l'environnement ne sont pas écrasées.
    """
    env_file = data_dir / "openwebui.env"
    if not env_file.exists():
        return
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key in ("DATA_DIR", "HOME"):
                continue  # pilotés par l'application, jamais par le fichier
            if override:
                os.environ[key] = value.strip()
            else:
                os.environ.setdefault(key, value.strip())
        log.info("variables chargées depuis %s", env_file)
    except Exception as exc:
        log.warning("lecture de %s impossible : %s", env_file, exc)


def _set_status(data_dir: Path, message: str, progress: int | None = None) -> None:
    """Écrit l'étape courante au format « PCT|message » (barre de progression UI)."""
    try:
        (data_dir / 'startup-status.txt').write_text(
            f'{progress if progress is not None else "?"}|{message}', encoding='utf-8'
        )
    except Exception:
        pass


def _prepare_env(files_dir: str | None = None, exec_dir: str | None = None) -> Path:
    """Variables d'environnement Open WebUI pour Android (avant tout import du package).

    Garantie d'isolation : TOUT fichier (base, uploads, cache, temporaires) est
    écrit dans l'espace privé de l'application — <files>/data, <files>/tmp,
    <files>/cache — où <files> est getExternalFilesDir() fourni par MainActivity.

    P167 — deux racines distinctes :
      * ``home`` (stockage externe de l'app) : base, configuration, /root/work ;
      * ``exec_home`` (``getFilesDir()``, mémoire INTERNE) : « volume » à la
        Termux. ``proot``, ses bibliothèques et le rootfs y sont extraits afin
        d'être exécutables — ``Android/data`` est monté en ``noexec`` sur Android.
        Ce volume est aussi **effacé automatiquement à la désinstallation**.
    """
    import open_webui  # noqa: F401  (le paquet doit être localisable)
    pkg_dir = Path(open_webui.__file__).parent

    # files_dir est prioritaire sur HOME : aucune écriture ne doit dépendre
    # d'un HOME implicite du runtime.
    home = Path(files_dir or os.environ.get("HOME") or pkg_dir.parent).resolve()
    home.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = str(home)  # forcé (et non setdefault) pour tous les importeurs

    # P167 — volume exécutable interne. Sur l'hôte (tests), repli sur ``home``
    # pour ne rien changer au comportement des scripts de validation.
    exec_home = Path(
        exec_dir or os.environ.get("OPENWEBUI_ANDROID_EXEC_HOME") or home
    ).resolve()
    exec_home.mkdir(parents=True, exist_ok=True)
    os.environ["OPENWEBUI_ANDROID_EXEC_HOME"] = str(exec_home)
    # proot-distro ancre ses conteneurs (rootfs, cache, locks, sessions) sous
    # XDG_DATA_HOME : le lui faire pointer vers le volume exécable interne.
    os.environ["XDG_DATA_HOME"] = str(exec_home)
    for sub, var in (("tmp", "TMPDIR"), ("cache", "XDG_CACHE_HOME")):
        d = home / sub
        d.mkdir(parents=True, exist_ok=True)
        os.environ[var] = str(d)
    # P179 — `proot` ne peut PAS utiliser le TMPDIR applicatif : il est sous
    # Android/data (FUSE, insensible à la casse, noexec). La build Termux
    # embarquée y créait `proot_f2fsbug_*` et échouait avant même de chercher
    # /bin/bash. Son répertoire temporaire doit être dans getFilesDir(), le
    # volume interne exécutable, comme sous Termux.
    proot_tmp = exec_home / "tmp"
    proot_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["PROOT_TMP_DIR"] = str(proot_tmp)
    # P182 — le binaire proot issu de termux-packages est compilé avec
    # PROOT_UNBUNDLE_LOADER : sans PROOT_LOADER il cherche son propre loader
    # sous /data/data/com.termux/files/usr/libexec/proot/, c'est-à-dire dans
    # l'espace privé d'une AUTRE application. Le noyau refuse alors la
    # traversée du chemin (EACCES) et proot affiche
    # `execve("/usr/bin/bash"): Permission denied` pour TOUS les ELF invités.
    # Le loader statique est embarqué à côté de proot dans getFilesDir().
    proot_loader = exec_home / "minidebian" / "loader"
    try:
        if proot_loader.is_file() and not os.access(proot_loader, os.X_OK):
            os.chmod(proot_loader, 0o700)
    except OSError as exc:
        log.warning("P182 chmod loader proot impossible : %s (%s)",
                    proot_loader, exc)
    if proot_loader.is_file():
        os.environ["PROOT_LOADER"] = str(proot_loader)
    else:
        log.error("P182 loader proot absent : %s", proot_loader)

    # P217 — sandbox Monty (Open WebUI v0.14.0) : le worker `monty` est un
    # binaire Rust embarqué dans les assets minidebian et extrait dans le volume
    # exécutable interne. On le rend exécutable et on pointe MONTY_BIN dessus
    # (résolution `pydantic_monty._binary.find_monty_binary`).
    monty_bin = exec_home / "minidebian" / "monty"
    try:
        if monty_bin.is_file() and not os.access(monty_bin, os.X_OK):
            os.chmod(monty_bin, 0o700)
    except OSError as exc:
        log.warning("P217 chmod monty impossible : %s (%s)", monty_bin, exc)
    if monty_bin.is_file():
        os.environ["MONTY_BIN"] = str(monty_bin)
    else:
        log.warning("P217 binaire monty absent : %s", monty_bin)

    data_dir = home / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # P163 — réinitialisation ciblée de l'environnement Open Terminal.
    _apply_open_terminal_reset(home, data_dir, exec_home)

    # Réinitialisation complète demandée depuis /fm : efface TOUTES les données
    # (base, uploads, vecteurs, cache) puis repart de zéro.
    if (data_dir / "reset-requested").exists():
        import shutil as _sh

        log.warning("réinitialisation complète demandée : effacement des données…")
        for enfant in data_dir.iterdir():
            try:
                if enfant.is_dir():
                    _sh.rmtree(enfant)
                else:
                    enfant.unlink()
            except Exception:
                pass

    # configuration utilisateur (RAG distant, etc.) — avant toute lecture d'env
    _load_env_file(data_dir)

    os.environ.setdefault("DATA_DIR", str(data_dir))
    # P44 — le bac à sable Pyodide DOIT passer par le worker (et non l'iframe
    # par défaut) : seul le worker embarque les paquets scientifiques au boot
    # (P38), la persistance /mnt/uploads (IDBFS) et la remontée des fichiers
    # (P41). Sans ça : ModuleNotFoundError systématiques côté appareil.
    os.environ.setdefault("ENABLE_PYODIDE_FILE_PERSISTENCE", "true")
    log.warning("espace applicatif : HOME=%s DATA_DIR=%s EXEC=%s (effacé à la désinstallation)",
                home, data_dir, exec_home)
    # Frontend : extrait par MainActivity dans $HOME/frontend (assets, versionné) ;
    # repli sur le paquet Python pour les tests hôte.
    extracted = Path(home) / "frontend"
    os.environ.setdefault(
        "FRONTEND_BUILD_DIR",
        str(extracted if extracted.is_dir() else pkg_dir / "frontend"),
    )
    os.environ.setdefault("STATIC_DIR", str(pkg_dir / "static"))
    os.environ.setdefault("USE_CUDA_DOCKER", "false")
    os.environ.setdefault("ENABLE_OTEL", "false")
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
    os.environ.setdefault("DO_NOT_TRACK", "true")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    # Clé secrète : générée une fois, persistée (sessions, chiffrement OAuth)
    secret_file = data_dir / "webui_secret_key"
    if not secret_file.exists() or secret_file.stat().st_size == 0:
        secret_file.write_text(secrets.token_urlsafe(48))
    os.environ.setdefault("WEBUI_SECRET_KEY", secret_file.read_text().strip())

    # Dictée : moteur STT « web » par défaut (→ SpeechRecognition, branché sur le
    # moteur vocal natif Android par le shim JS de MainActivity). L'utilisateur
    # peut basculer sur un STT distant dans Réglages → Audio.
    os.environ.setdefault("AUDIO_STT_ENGINE", "web")
    _force_config_value(data_dir, "audio.stt.engine", "web")

    # Recherche web : alias explicite « embedded-searxng » (P210) — instance
    # locale, page admin sans champ URL/langue : les préférences viennent de
    # l'iframe /fm. Le moteur amont « searxng » reste disponible pour une
    # instance DISTANTE (URL + langue). L'ancienne typo est migrée, et un
    # « searxng » local est basculé une fois vers l'alias.
    os.environ.setdefault("WEB_SEARCH_ENGINE", "embedded-searxng")
    os.environ.setdefault("SEARXNG_QUERY_URL", "http://127.0.0.1:8888/search?q=<query>")
    _force_config_value(
        data_dir, "web.search.engine", "embedded-searxng",
        also_replace=("embeded-searxng",),
    )
    _force_config_value(
        data_dir, "web.search.searxng_query_url",
        "http://127.0.0.1:8888/search?q=<query>",
    )
    _force_embedded_engine(data_dir)
    # P210 — langue « automatique » par défaut : vide = laisser le cookie de
    # l'iframe /fm décider (repli `all`). Migration UNIQUE de l'ancienne valeur
    # `all` ; ensuite l'utilisateur peut la choisir sans être réécrit.
    _force_config_value(
        data_dir, "web.search.searxng_language", "",
        also_replace=("all",), once_key="web.search.searxng_language.auto",
    )

    # P203 — réglages dont l'amont suppose un service local (MinerU/Tika/
    # Docling) ou une ancienne valeur : posés ICI, par l'environnement, au lieu
    # de patcher config.py / env.py. Un simple réglage par défaut ne doit pas
    # modifier le code d'Open WebUI ; la valeur reste surchargeable par
    # data/openwebui.env et par l'interface.
    os.environ.setdefault("WEBSOCKET_SERVER_PING_TIMEOUT", "300")  # P100 : 20 s coupait Pyodide
    os.environ.setdefault("MINERU_API_MODE", "cloud")              # P151 : aucun service local
    os.environ.setdefault("MINERU_API_URL", "")
    os.environ.setdefault("TIKA_SERVER_URL", "")
    os.environ.setdefault("DOCLING_SERVER_URL", "")
    os.environ.setdefault("VECTOR_DB", "local")                    # P1 : base vectorielle locale

    # Outils internet : ENABLE_WEB_SEARCH défaut à 'False' en amont, ce qui masque
    # les outils search_web/fetch_url ET coupe le pipeline de recherche du chat.
    # Forcé à true : la recherche web est une fonctionnalité centrale de l'app.
    os.environ.setdefault("ENABLE_WEB_SEARCH", "true")
    _force_config_value(
        data_dir, "web.search.enable", True,
        also_replace=("false", "False", "0"),
    )

    # Interpréteur de code : Pyodide (WASM) restauré dans le frontend (P23) —
    # execute_code exécute le Python dans le navigateur (analyse CSV/Excel/PDF,
    # calculs, graphiques). Activé par défaut.
    os.environ.setdefault("ENABLE_CODE_INTERPRETER", "true")
    _force_config_value(
        data_dir, "code_interpreter.enable", True,
        also_replace=("false", "False"),
    )

    # SearXNG embarqué : réglages locaux (clé secrète propre à l'appareil)
    _ensure_searxng_settings(data_dir)

    # P160 — Open Terminal embarqué : clé privée, service local, connexion machine.
    _ensure_open_terminal(data_dir, home)
    return data_dir

    # Point d'entrée LLM distant — modifiable via l'appli (Réglages → Connexions)
    os.environ.setdefault("OLLAMA_BASE_URL", os.environ.get("OLLAMA_BASE_URL", ""))
    os.environ.setdefault("ENABLE_OLLAMA_API", os.environ.get("ENABLE_OLLAMA_API", "true"))


def _force_config_value(
    data_dir: Path, key: str, value, also_replace: tuple = (), once_key: str = ''
) -> None:
    """Force une valeur de config en base si la clé est absente, vide, ou obsolète.

    `value` est sérialisé en JSON (`str` → chaîne, `bool` → vrai booléen JSON).
    Les réglages sont stockés dans la table `config` (JSON) : les valeurs déjà
    semées ('') ne sont pas remplacées par la simple variable d'environnement.
    `also_replace` liste les anciennes valeurs à migrer (ex. typo « embeded »).
    `once_key` : migration UNIQUE — si ce marqueur existe déjà, la fonction ne
    touche à rien (l'utilisateur peut ensuite revenir à l'ancienne valeur sans
    qu'elle soit réécrite au démarrage suivant).
    Écrit en SQLite direct, avant le démarrage du serveur (pas de course).
    """
    import json
    import sqlite3
    import time

    db_path = data_dir / "webui.db"
    if not db_path.exists():
        return  # premier lancement : la seed prendra la valeur d'env
    try:
        con = sqlite3.connect(db_path, timeout=5)
        try:
            if once_key and con.execute(
                "SELECT 1 FROM config WHERE key=?", (once_key,)
            ).fetchone():
                return
            row = con.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
            current = None
            if row is not None:
                try:
                    current = json.loads(row[0])
                except Exception:
                    current = row[0]
            if not current or current in also_replace:
                now = int(time.time())
                if row is None:
                    con.execute(
                        "INSERT INTO config (key, value, updated_at) VALUES (?, ?, ?)",
                        (key, json.dumps(value), now),
                    )
                else:
                    con.execute(
                        "UPDATE config SET value=?, updated_at=? WHERE key=?",
                        (json.dumps(value), now, key),
                    )
                con.commit()
                if current in also_replace:
                    log.info("config %s migré : %r → %r", key, current, value)
                else:
                    log.info("config %s forcé à %r", key, value)
            if once_key:
                con.execute(
                    "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES (?, ?, ?)",
                    (once_key, json.dumps(True), int(time.time())),
                )
                con.commit()
        finally:
            con.close()
    except Exception as exc:  # table absente, DB verrouillée… : non bloquant
        log.warning("force config %s impossible : %s", key, exc)


def _force_embedded_engine(data_dir: Path) -> None:
    """P210 — bascule UNE fois « searxng » local vers l'alias embarqué.

    Les installations antérieures ont le moteur amont « searxng » pointé sur
    l'instance locale : on sélectionne « embedded-searxng », dont la page admin
    n'affiche ni URL ni langue (préférences de /fm). Un SearXNG distant garde
    « searxng » et ses champs URL + langue. Marqueur
    `web.search.engine.embedded` : la bascule n'a lieu qu'une fois, l'utilisateur
    reste libre de son choix ensuite.
    """
    import json
    import re
    import sqlite3
    import time

    db_path = data_dir / "webui.db"
    if not db_path.exists():
        return
    marqueur = "web.search.engine.embedded"
    try:
        con = sqlite3.connect(db_path, timeout=5)
        try:
            if con.execute("SELECT 1 FROM config WHERE key=?", (marqueur,)).fetchone():
                return
            ligne = con.execute(
                "SELECT value FROM config WHERE key=?", ("web.search.engine",)
            ).fetchone()
            moteur = json.loads(ligne[0]) if ligne else None
            if moteur != "searxng":
                return
            ligne = con.execute(
                "SELECT value FROM config WHERE key=?",
                ("web.search.searxng_query_url",),
            ).fetchone()
            url = json.loads(ligne[0]) if ligne else ""
            if not re.search(
                r"^(https?://)?(127\.0\.0\.1|localhost|\[::1\])(:|/|$)", str(url)
            ):
                return  # SearXNG distant : ne jamais le convertir
            now = int(time.time())
            con.execute(
                "UPDATE config SET value=?, updated_at=? WHERE key=?",
                (json.dumps("embedded-searxng"), now, "web.search.engine"),
            )
            con.execute(
                "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES (?, ?, ?)",
                (marqueur, json.dumps(True), now),
            )
            con.commit()
            log.info("config web.search.engine : searxng local → embedded-searxng")
        finally:
            con.close()
    except Exception as exc:  # table absente, DB verrouillée… : non bloquant
        log.warning("bascule embedded-searxng impossible : %s", exc)


SEARXNG_PORT = 8888

SEARXNG_SETTINGS_TEMPLATE = """\
# Généré par android_main.py — instance SearXNG embarquée (locale, privée).
use_default_settings: true
server:
  secret_key: "{secret}"
  bind_address: "127.0.0.1"
  port: {port}
  limiter: false
  public_instance: false
search:
  formats:
    - html
    - json
"""


def _ensure_searxng_settings(data_dir: Path) -> Path:
    """Écrit les réglages SearXNG de l'appareil (clé secrète propre à l'app)."""
    import secrets as _secrets

    path = data_dir / "searxng-settings.yml"
    if not path.exists():
        path.write_text(
            SEARXNG_SETTINGS_TEMPLATE.format(secret=_secrets.token_urlsafe(32), port=SEARXNG_PORT),
            encoding="utf-8",
        )
        log.info("réglages SearXNG générés : %s", path)
    os.environ.setdefault("SEARXNG_SETTINGS_PATH", str(path))
    return path


def searxng_settings_load() -> dict:
    """P109 — réglages SearXNG lisibles pour l'écran Paramètres."""
    import re
    path = Path(os.environ.get("SEARXNG_SETTINGS_PATH")
                or (Path(os.environ.get("DATA_DIR", ".")) / "searxng-settings.yml"))
    out = {"formats": ["html", "json"], "limiter": False, "secret": ""}
    try:
        texte = path.read_text(encoding="utf-8")
        out["secret"] = (re.search(r'secret_key:\s*"([^"]*)"', texte) or [None, ""])[1] \
            if re.search(r'secret_key:\s*"([^"]*)"', texte) else ""
        out["limiter"] = bool(re.search(r"limiter:\s*true", texte))
        bloc = re.search(r"formats:\s*\n((\s*-\s*\w+\s*\n)+)", texte)
        if bloc:
            out["formats"] = re.findall(r"-\s*(\w+)", bloc.group(1))
    except Exception as exc:
        log.warning("lecture réglages SearXNG : %s", exc)
    return out


def searxng_settings_save(formats, limiter: bool, rekey: bool = False) -> str:
    """P109 — réécrit les réglages SearXNG (formats, limiter, clé régénérée)."""
    import secrets as _secrets
    path = _ensure_searxng_settings(Path(os.environ.get("DATA_DIR", ".")))
    actuel = searxng_settings_load()
    cle = _secrets.token_urlsafe(32) if (rekey or not actuel.get("secret")) else actuel["secret"]
    formats = [f for f in ("html", "json") if f in (formats or [])]
    if not formats:
        formats = ["html"]
    path.write_text(
        SEARXNG_SETTINGS_TEMPLATE.format(secret=cle, port=SEARXNG_PORT).replace(
            "  formats:\n    - html\n    - json",
            "  formats:\n" + "".join(f"    - {f}\n" for f in formats)).replace(
            "  limiter: false", f"  limiter: {'true' if limiter else 'false'}"),
        encoding="utf-8",
    )
    log.info("réglages SearXNG écrits : %s (formats=%s limiter=%s)", path, formats, limiter)
    return "Réglages SearXNG enregistrés — appliqués au redémarrage du service."


# ---------------------------------------------------------------------------
# P160/P163 — Open Terminal embarqué dans le mini-Debian (proot)
# ---------------------------------------------------------------------------


def _purge_rootfs_sauf_work(rootfs: Path, work: Path) -> None:
    """P194 — efface un rootfs de conteneur en conservant ``work`` (rootfs/root/work).

    Depuis P194, le WORK vit DANS le rootfs : un simple ``rmtree`` du conteneur
    détruirait l'espace de travail utilisateur en mode « environment ». La purge
    supprime tout le rootfs hormis ``root/`` et ``root/work/`` — un proot ne peut
    de toute façon pas fonctionner avec un espace résiduel.
    """
    import shutil as _sh

    root_dir = rootfs / "root"
    try:
        for enfant in list(rootfs.iterdir()):
            if enfant == root_dir:
                if not root_dir.is_dir():
                    continue
                for sub in list(root_dir.iterdir()):
                    if sub == work:
                        continue
                    try:
                        if sub.is_dir() and not sub.is_symlink():
                            _sh.rmtree(sub)
                        else:
                            sub.unlink()
                    except Exception as exc:
                        log.warning(
                            "P194 purge root/work %s impossible : %s", sub.name, exc)
            else:
                try:
                    if enfant.is_dir() and not enfant.is_symlink():
                        _sh.rmtree(enfant)
                    else:
                        enfant.unlink()
                except Exception as exc:
                    log.warning("P194 purge rootfs %s impossible : %s",
                                enfant.name, exc)
    except Exception as exc:
        log.warning("P194 purge rootfs impossible : %s", exc)


def _apply_open_terminal_reset(home: Path, data_dir: Path, exec_home: Path | None = None) -> None:
    """P163/P167 — consomme le marqueur écrit depuis /fm puis reconstruit l'environnement.

    Deux modes : environnement seul (fichiers de /root/work conservés) ou
    `wipe-work` (effacement complet, état de première installation).

    P167 : le conteneur vit désormais dans le volume exécutable interne
    (``exec_home``). Les anciens emplacements externes restent dans la liste
    pour purger une installation issue d'une version antérieure.
    """
    marqueur = data_dir / "open-terminal-reset-requested"
    if not marqueur.exists():
        return
    try:
        mode = marqueur.read_text(encoding="utf-8").strip().lower()
    except Exception:
        mode = ""
    log.warning("P163/P167 réinitialisation Open Terminal demandée (mode=%s)", mode or "standard")
    exec_home = exec_home or Path(os.environ.get("OPENWEBUI_ANDROID_EXEC_HOME", str(home)))
    cibles = [
        data_dir / "open-terminal-api.key",
        data_dir / "open-terminal.log",
        data_dir / "proot-distro" / "containers" / "minidebian",
        data_dir / "proot-distro" / "cache",
        data_dir / "proot-distro" / "locks",
        data_dir / "proot-distro" / "sessions",
        exec_home / "proot-distro" / "cache",
        exec_home / "proot-distro" / "locks",
        exec_home / "proot-distro" / "sessions",
    ]
    if mode == "wipe-work":
        cibles.append(data_dir / "work")
    import shutil as _sh

    for cible in cibles:
        try:
            if cible.is_dir():
                _sh.rmtree(cible)
            elif cible.exists():
                cible.unlink()
        except Exception as exc:
            log.warning("P163 effacement impossible %s : %s", cible.name, exc)

    # P194 — le WORK vit DANS le rootfs (rootfs/root/work) : « environment »
    # reconstruit le conteneur en préservant l'espace de travail ; seul
    # « wipe-work » efface rootfs ET /root/work.
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    if rootfs.is_dir():
        if mode == "wipe-work":
            try:
                _sh.rmtree(rootfs)
            except Exception as exc:
                log.warning("P194 effacement rootfs impossible : %s", exc)
        else:
            _purge_rootfs_sauf_work(rootfs, rootfs / "root" / "work")

    try:
        marqueur.unlink()
    except Exception:
        pass
    try:
        from open_webui import android_logs as _allog

        _allog.journal_exec("P163 open-terminal reset mode=%s" % (mode or "standard"))
    except Exception:
        pass


def _force_machine_connection(data_dir: Path, key: str) -> None:
    """P160 — connexion machine embarquée forcée, sans écraser les autres."""
    import json
    import sqlite3
    import time

    # P172 — la connexion reste désactivée tant que 8889 n'écoute pas : Open
    # WebUI précharge les specs au démarrage et loggerait sinon un
    # `Connect call failed` avant l'ouverture effective du port.
    actif = os.environ.get("OPENWEBUI_ANDROID_MACHINE_ENABLED", "1") != "0"
    entree = {
        "id": "embedded-open-terminal",
        "name": "Mini Debian (local)",
        "enabled": actif,
        "url": f"http://127.0.0.1:{OPEN_TERMINAL_PORT}",
        "path": "/openapi.json",
        "key": key,
        "auth_type": "bearer",
        "forward_cookies": False,
    }
    os.environ["MACHINE_CONNECTIONS"] = json.dumps([entree])
    db = data_dir / "webui.db"
    if not db.exists():
        return
    try:
        con = sqlite3.connect(db, timeout=5)
        try:
            row = con.execute(
                "SELECT value FROM config WHERE key='machines.connections'"
            ).fetchone()
            actuel = []
            if row is not None:
                try:
                    actuel = json.loads(row[0])
                except Exception:
                    actuel = []
            if not isinstance(actuel, list):
                actuel = []
            maj = [c for c in actuel if not (isinstance(c, dict) and c.get("id") == entree["id"])]
            maj.append(entree)
            if maj == actuel:
                return
            maintenant = int(time.time())
            if row is None:
                con.execute(
                    "INSERT INTO config (key, value, updated_at) VALUES (?, ?, ?)",
                    ("machines.connections", json.dumps(maj), maintenant),
                )
            else:
                con.execute(
                    "UPDATE config SET value=?, updated_at=? WHERE key=?",
                    (json.dumps(maj), maintenant, "machines.connections"),
                )
            con.commit()
            log.info("connexion machine embarquée forcée (clé régénérée ou absente)")
        finally:
            con.close()
    except Exception as exc:
        log.warning("force machines.connections impossible : %s", exc)


def _journal_direct(source: str, message: str, niveau: str = "INFO") -> None:
    """Écrit dans serveur.log sans dépendre du logger uvicorn (démarrage)."""
    try:
        from open_webui import android_logs as _allog

        _allog.journal(source, message, niveau)
    except Exception:
        pass


def _diagnose_rootfs(exec_home: Path) -> dict:
    """P179 — état RÉEL du rootfs mini-Debian, journalisé dans serveur.log.

    Le message d'erreur proot (`'/bin/bash' not found`) ne dit pas si le
    conteneur est absent, vide, ou si seul le lien `/bin` manque. Ce contrôle
    distingue les trois cas et donne les chemins exacts à l'utilisateur.
    """
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    archive = exec_home / "minidebian" / "rootfs.tar.xz"
    bash = rootfs / "usr" / "bin" / "bash"
    # P180 — le chargeur glibc est un lien relatif vers ce fichier. C'est lui
    # que le noyau exécute avant bash : sans bit X, `execve("/usr/bin/bash")`
    # renvoie EACCES alors que proot et bash sont eux-mêmes exécutables.
    chargeur = rootfs / "usr" / "lib" / "aarch64-linux-gnu" / "ld-linux-aarch64.so.1"
    etat = {
        "racine": str(rootfs),
        "present": rootfs.is_dir(),
        "entrees": 0,
        "lien_bin": "(absent)",
        "bin_bash": (rootfs / "bin" / "bash").is_file(),
        "usr_bin_bash": bash.is_file(),
        "usr_bin_git": (rootfs / "usr" / "bin" / "git").is_file(),
        "archive": str(archive),
        "archive_presente": archive.is_file(),
        "bash_mode": "absent",
        "bash_x": False,
        "chargeur": str(chargeur),
        "chargeur_mode": "absent",
        "chargeur_x": False,
        "lien_ld": "(absent)",
    }
    try:
        etat["entrees"] = len(list(rootfs.iterdir()))
    except OSError:
        pass
    try:
        etat["lien_bin"] = os.readlink(rootfs / "bin")
    except OSError:
        pass
    try:
        etat["bash_mode"] = oct(bash.stat().st_mode & 0o777)
        etat["bash_x"] = os.access(bash, os.X_OK)
    except OSError:
        pass
    try:
        etat["chargeur_mode"] = oct(chargeur.stat().st_mode & 0o777)
        etat["chargeur_x"] = os.access(chargeur, os.X_OK)
    except OSError:
        pass
    lien_ld = rootfs / "lib" / "ld-linux-aarch64.so.1"
    try:
        etat["lien_ld"] = ("lien->" + os.readlink(lien_ld)) if lien_ld.is_symlink() else (
            "fichier" if lien_ld.is_file() else "(absent)")
    except OSError:
        pass
    message = (
        "P179 diagnostic rootfs : present=%s entrees=%s bin->%s "
        "/bin/bash=%s /usr/bin/bash=%s /usr/bin/git=%s archive=%s(%s) racine=%s "
        "| P180 bash=%s(X=%s) chargeur=%s(X=%s) | P181 /lib/ld=%s"
        % (etat["present"], etat["entrees"], etat["lien_bin"],
           etat["bin_bash"], etat["usr_bin_bash"], etat["usr_bin_git"],
           etat["archive_presente"], etat["archive"], etat["racine"],
           etat["bash_mode"], etat["bash_x"],
           etat["chargeur_mode"], etat["chargeur_x"], etat["lien_ld"])
    )
    log.info(message)
    _journal_direct("android_main", message)
    return etat


def _materialiser_chargeurs(rootfs: Path) -> list[str]:
    """P181 — remplace les liens du chargeur par de vrais fichiers exécutables.

    Le champ PT_INTERP de bash vaut `/lib/ld-linux-aarch64.so.1` et `/lib`
    est un lien `usrmerge`. Sur l'appareil, proot résout ce double lien vers
    un chemin que le noyau refuse d'exécuter (EACCES), alors que le fichier
    réel est bien en 0755. Remplacer le lien par une copie du chargeur rend
    l'interpréteur directement exécutable, sans changer les binds ni le PATH.
    """
    modifiees: list[str] = []
    for rel in ("lib/ld-linux-aarch64.so.1", "usr/lib/ld-linux-aarch64.so.1"):
        lien = rootfs / rel
        try:
            if not lien.is_symlink():
                continue
            cible = (lien.parent / os.readlink(lien)).resolve()
            if not cible.is_file():
                log.warning("P181 cible chargeur absente : %s -> %s", lien, cible)
                continue
            donnees = cible.read_bytes()
            lien.unlink()
            lien.write_bytes(donnees)
            os.chmod(lien, 0o755)
            modifiees.append(rel)
        except OSError as exc:
            log.warning("P181 matérialisation chargeur impossible : %s (%s)", lien, exc)
    return modifiees


def _repair_rootfs_executables(rootfs: Path) -> list[str]:
    """P180/P181 — remet le bit exécutable des ELF du conteneur.

    L'extraction par proot-distro a laissé le chargeur glibc en 0644 sur
    l'appareil, alors que bash était bien en 0755. Le noyau refusait alors
    l'execve de bash avec EACCES, sans que le contenu du rootfs soit en cause.
    Seuls les fichiers ELF réels (pas les liens) sont corrigés.
    """
    reparations: list[str] = _materialiser_chargeurs(rootfs)
    if reparations:
        log.warning("P181 chargeur réel installé dans le rootfs : %s", reparations)
    prioritaires = (
        "usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1",
        "lib/ld-linux-aarch64.so.1",
        "usr/bin/bash",
        "usr/bin/git",
    )
    # Les bibliothèques partagées n'ont pas besoin du bit X : seul le
    # chargeur et les programmes (bin/, usr/bin/, sbin/, usr/sbin/) doivent
    # être exécutables. Balayer usr/lib/ provoquerait des centaines de
    # chmod inutiles (et un journal illisible).
    points = [rootfs / chemin for chemin in prioritaires]
    for rel in ("bin", "sbin", "usr/bin", "usr/sbin", "usr/libexec"):
        dossier = rootfs / rel
        if dossier.is_dir():
            points.extend(p for p in dossier.rglob("*") if p.is_file())
    # P181 — tout chargeur, même déplacé par une extraction précédente.
    for fichier in rootfs.rglob("ld-linux*.so*"):
        if fichier.is_file():
            points.append(fichier)
    vus: set[str] = set()
    for fichier in points:
        try:
            if fichier.is_symlink() or not fichier.is_file():
                continue
            cle = str(fichier)
            if cle in vus:
                continue
            vus.add(cle)
            if os.access(fichier, os.X_OK):
                continue
            with open(fichier, "rb") as flux:
                if flux.read(4) != b"\x7fELF":
                    continue
            os.chmod(fichier, 0o755)
            reparations.append(str(fichier.relative_to(rootfs)))
        except OSError as exc:
            log.warning("P180 chmod impossible : %s (%s)", fichier, exc)
    return reparations


def _diagnose_invite(exec_home: Path) -> str:
    """P181 — état du rootfs vu DEPUIS le conteneur, avec un binaire Android.

    Quand proot refuse l'execve, le diagnostic côté hôte (`os.access`) peut
    être vrai alors que le chemin résolu dans le conteneur est différent. On
    emprunte `toybox`/`ls` de /system (binaire bionic, lié par proot) pour
    lire les liens et tenter le chargeur directement, sans dépendre d'un ELF
    glibc qui précisément ne démarre pas.
    """
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    proot = exec_home / "minidebian" / "proot"
    environ = os.environ.copy()
    environ["LD_LIBRARY_PATH"] = str(exec_home / "minidebian")
    environ["PROOT_TMP_DIR"] = str(exec_home / "tmp")
    resultats: list[str] = []
    for outil, commande in (("/system/bin/ls", ["-l", "/lib/ld-linux-aarch64.so.1"]),
                            ("/system/bin/toybox", ["ls", "-l",
                                                    "/lib/ld-linux-aarch64.so.1"])):
        argv = [str(proot), "-0", "-r", str(rootfs),
                "-b", "/dev", "-b", "/proc", "-b", "/sys", "-b", "/system:/system",
                "-w", "/", outil] + commande
        try:
            res = subprocess.run(argv, env=environ, capture_output=True,
                                 text=True, timeout=15)
            sortie = (res.stdout or "") + (res.stderr or "")
            if res.returncode == 0 and sortie.strip():
                resultats.append("%s: %s" % (outil, sortie.strip()[-400:]))
                break
        except (OSError, subprocess.SubprocessError):
            continue
    # Le chargeur est statique : l'exécuter directement teste le fichier lui-
    # même, indépendamment de la résolution de PT_INTERP depuis bash.
    argv_ld = [str(proot), "-0", "-r", str(rootfs),
               "-b", "/dev", "-b", "/proc", "-b", "/sys",
               "-w", "/", "/lib/ld-linux-aarch64.so.1", "--version"]
    try:
        res = subprocess.run(argv_ld, env=environ, capture_output=True,
                             text=True, timeout=15)
        sortie = (res.stdout or "") + (res.stderr or "")
        resultats.append("chargeur direct: code=%s %s" % (
            res.returncode, sortie.strip()[-300:]))
    except (OSError, subprocess.SubprocessError) as exc:
        resultats.append("chargeur direct: %s" % exc)
    return " | ".join(resultats) or "(aucun outil invité disponible)"


def _probe_rootfs_shell(exec_home: Path) -> bool:
    """P180/P181 — lance réellement bash dans le conteneur avant l'iframe.

    Un diagnostic de présence ne prouve pas qu'un ELF est exécutable. Ce test
    rejoue exactement l'argv du shell (proot, binds, PATH, LD_LIBRARY_PATH,
    PROOT_TMP_DIR) et répare une fois le chargeur si l'execve échoue.
    """
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    mini = exec_home / "minidebian"
    proot = mini / "proot"
    shell = os.environ.get("OPENWEBUI_ANDROID_SHELL", "/usr/bin/bash")
    if not (proot.is_file() and rootfs.is_dir()):
        message = "P180 preflight ignoré : proot ou rootfs absent"
        log.warning(message)
        _journal_direct("android_main", message, "WARNING")
        return False

    def tentative() -> tuple[bool, str]:
        argv = [str(proot), "--kill-on-exit", "-0", "-r", str(rootfs),
                "-b", "/dev", "-b", "/proc", "-b", "/sys",
                "-w", "/root/work", shell, "-c", "echo P180_PREFLIGHT_OK"]
        environ = os.environ.copy()
        environ["PATH"] = ("/usr/local/sbin:/usr/local/bin:/usr/sbin:"
                           "/usr/bin:/sbin:/bin")
        environ["LD_LIBRARY_PATH"] = str(mini)
        environ["PROOT_TMP_DIR"] = str(exec_home / "tmp")
        try:
            resultat = subprocess.run(argv, env=environ, capture_output=True,
                                      text=True, timeout=20)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)
        sortie = (resultat.stdout or "") + (resultat.stderr or "")
        if resultat.returncode == 0 and "P180_PREFLIGHT_OK" in sortie:
            return True, sortie.strip()[-500:]
        return False, "code=%s : %s" % (resultat.returncode, sortie.strip()[-500:])

    reussi, detail = tentative()
    if not reussi:
        corriges = _repair_rootfs_executables(rootfs)
        message = "P180 chmod loader et ELF du rootfs : %s" % (
            ", ".join(corriges) if corriges else "(aucun à corriger)")
        log.warning(message)
        _journal_direct("android_main", message, "WARNING")
        reussi, detail = tentative()
    if not reussi:
        chargeur = exec_home / "minidebian" / "loader"
        env_detail = ("LD_LIBRARY_PATH=%s LD_PRELOAD=%s PATH=%s "
                      "PROOT_LOADER=%s (fichier=%s X_OK=%s)") % (
            os.environ.get("LD_LIBRARY_PATH", "(vide)"),
            os.environ.get("LD_PRELOAD", "(vide)"),
            os.environ.get("PATH", "(vide)"),
            os.environ.get("PROOT_LOADER", "(vide)"),
            chargeur.is_file(),
            os.access(chargeur, os.X_OK) if chargeur.is_file() else False)
        invite = _diagnose_invite(exec_home)
        message = "P181 diagnostic invité : %s — %s" % (env_detail, invite)
        log.error(message)
        _journal_direct("android_main", message, "ERROR")
    message = "P180 preflight bash Debian : %s — %s" % (
        "OK" if reussi else "ECHEC", detail)
    (log.info if reussi else log.error)(message)
    _journal_direct("android_main", message, "INFO" if reussi else "ERROR")
    return reussi


def _prepare_minidebian_apt(rootfs: Path) -> None:
    """P187 — rend `apt update` / `apt install` utilisables dans le rootfs.

    Trois défauts de l'image embarquée empêchaient toute installation :

    * ``etc/apt/sources.list`` visait un instantané daté de
      ``snapshot.debian.org`` : dépôt lent et parfois indisponible. On lui
      préfère une **release** (trixie / trixie-updates / trixie-security),
      servie par ``deb.debian.org`` ;
    * ``etc/ssl/certs/ca-certificates.crt`` n'était pas généré (le paquet est
      installé mais son post-installation n'a pas tourné) : tout accès HTTPS
      échouait, donc les dépôts ``https://`` étaient inutilisables ;
    * apt 3.0 active un bac à sable seccomp pour ses méthodes de téléchargement
      et abandonne les transferts à l'utilisateur ``_apt`` : ces deux
      mécanismes sont incompatibles avec proot (le rootfs n'a pas de vrais
      uid). On les désactive dans un fichier de configuration dédié.

    Idempotent et sans effet si le rootfs est absent : un conteneur déjà
    installé est corrigé au démarrage suivant, sans réinstallation.
    """
    try:
        if not (rootfs / "etc" / "apt").is_dir():
            return
        (rootfs / "etc" / "apt" / "sources.list").write_text(
            "deb https://deb.debian.org/debian trixie main\n"
            "deb https://deb.debian.org/debian trixie-updates main\n"
            "deb https://security.debian.org/debian-security "
            "trixie-security main\n",
            encoding="utf-8",
        )
        # P191 — les postinst (ex. ca-certificates) font mktemp dans $TMPDIR,
        # rabattu sur /tmp de l'invité (voir open_terminal/env.py). Le
        # répertoire doit exister et rester collant (1777) quelle que soit
        # l'extraction. Idempotent : sans effet sur un conteneur déjà sain.
        try:
            _tmp = rootfs / "tmp"
            _tmp.mkdir(parents=True, exist_ok=True)
            _tmp.chmod(0o1777)
        except OSError as exc:
            log.warning("P191 /tmp du rootfs non garanti : %s", exc)
        conf = rootfs / "etc" / "apt" / "apt.conf.d"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "99android").write_text(
            'APT::Sandbox::Seccomp "false";\n'
            'APT::Sandbox::User "root";\n'
            'Acquire::ForceIPv4 "true";\n'
            'Acquire::Languages "none";\n',
            encoding="utf-8",
        )
        # Certains outils (apt, git) échouent sans résolution de « localhost ».
        hosts = rootfs / "etc" / "hosts"
        if not hosts.is_file() or hosts.stat().st_size == 0:
            hosts.write_text("127.0.0.1 localhost\n::1 localhost\n",
                             encoding="utf-8")
        # P187 — reconstruit le faisceau racine comme le ferait
        # `update-ca-certificates` : concaténation des autorités Mozilla.
        bundle = rootfs / "etc" / "ssl" / "certs" / "ca-certificates.crt"
        if not bundle.is_file() or bundle.stat().st_size < 100_000:
            source = rootfs / "usr" / "share" / "ca-certificates" / "mozilla"
            morceaux = [p.read_bytes().rstrip(b"\n") + b"\n"
                        for p in sorted(source.glob("*.crt"))]
            if morceaux:
                bundle.parent.mkdir(parents=True, exist_ok=True)
                bundle.write_bytes(b"".join(morceaux))
                message = "P187 faisceau CA reconstruit (%d autorités, %d octets)" % (
                    len(morceaux), bundle.stat().st_size)
                log.info(message)
                _journal_direct("android_main", message, "INFO")
        log.info("P187 sources apt en release (deb.debian.org, trixie)")
        _journal_direct(
            "android_main",
            "P187 apt préparé : release trixie, bac à sable seccomp désactivé",
            "INFO")
    except Exception as exc:
        log.warning("P187 préparation apt impossible : %s", exc)


def _run_minidebian_init(exec_home: Path, tools: str = "") -> tuple[bool, str]:
    """P211 — exécute le script d'initialisation de l'environnement dans le conteneur.

    Le script `init-environment.sh` (embarqué dans `filesDir/minidebian`) est
    copié dans le rootfs puis lancé via proot avec `--apply` : apt update puis
    installation des outils attendus (`curl jq unzip` par défaut). Le script est
    idempotent et re-lançable ; `--list`/sans argument ne fait que de la
    simulation (aucune écriture).

    Retourne ``(ok, sortie)`` — ``ok`` vaut ``False`` si le rootfs/proot est
    absent ou si l'exécution échoue. N'écrit jamais sur l'hôte.
    """
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    mini = exec_home / "minidebian"
    proot = mini / "proot"
    script = mini / "init-environment.sh"
    if not (proot.is_file() and rootfs.is_dir()):
        return False, "proot ou rootfs absent — initialisation impossible"
    if not script.is_file():
        return False, "script init-environment.sh absent du volume minidebian"

    cible = rootfs / "root" / "init-environment.sh"
    try:
        contenu = script.read_bytes()
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(contenu)
        cible.chmod(0o700)
    except OSError as exc:
        return False, "copie du script dans le rootfs impossible : %s" % exc

    argv = [
        # P190 — fake root au modèle proot-distro, PAS le legacy `-0` : `-0`
        # laisse le NOYAU appliquer ses contrôles avec l'uid RÉEL de l'app, donc
        # dpkg échoue « Permission denied » sur rename(status -> status-old) et
        # link(). Le couple --change-id=0:0 + --link2symlink + --sysvipc + -L
        # est celui qui fait tourner apt sur l'appareil (session proot-distro).
        str(proot), "--change-id=0:0", "--link2symlink", "--sysvipc", "-L",
        "-r", str(rootfs),
        "-b", "/dev", "-b", "/proc", "-b", "/sys",
        "-w", "/root/work", "/usr/bin/bash", "/root/init-environment.sh",
        "--apply",
    ]
    environ = os.environ.copy()
    environ["PATH"] = ("/usr/local/sbin:/usr/local/bin:/usr/sbin:"
                       "/usr/bin:/sbin:/bin")
    environ["LD_LIBRARY_PATH"] = str(mini)
    environ["PROOT_TMP_DIR"] = str(exec_home / "tmp")
    # P211 — frontend non-interactif : debconf n'a pas de tty sous proot (les
    # avertissements « unable to initialize frontend » polluent la sortie).
    environ.setdefault("DEBIAN_FRONTEND", "noninteractive")
    if tools:
        environ["OT_INIT_TOOLS"] = tools
    try:
        resultat = subprocess.run(argv, env=environ, capture_output=True,
                                  text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    sortie = ((resultat.stdout or "") + (resultat.stderr or "")).strip()
    # Un échec d'apt est traité comme tel, même si bash a terminé en 0 (le
    # script garde ses gardes d'erreur mais le résultat doit rester honnête).
    echec = (resultat.returncode != 0
             or "ÉCHEC" in sortie or "échec" in sortie
             or "Permission denied" in sortie)
    return (not echec), sortie[-6000:]


def minidebian_init(tools: str = "") -> str:
    """P211 — initialisation de l'environnement Open Terminal, à la demande.

    Appelé par la route `/fm/ot/init` (bouton de l'onglet Service). Retourne un
    message lisible ; l'exécution est faite dans ce thread (le délai est assumé
    par l'appelant, qui peut l'offloader via ``asyncio.to_thread``).
    """
    try:
        exec_home = Path(os.environ.get(
            "OPENWEBUI_ANDROID_EXEC_HOME",
            os.environ.get("HOME", ".")))
        ok, sortie = _run_minidebian_init(exec_home, tools)
        if ok:
            _journal_direct("android_main", "P211 init mini-Debian : OK", "INFO")
            return "Environnement initialisé :\n%s" % sortie
        _journal_direct("android_main",
                        "P211 init mini-Debian : %s" % sortie[:200], "WARNING")
        return "Initialisation échouée :\n%s" % sortie
    except Exception as exc:
        log.exception("P211 initialisation mini-Debian impossible")
        return "Initialisation impossible : %s" % exc


def _start_minidebian_init_bg(exec_home: Path) -> None:
    """P211 — lance l'initialisation du mini-Debian en arrière-plan.

    Meilleur effort : ne bloque jamais le démarrage de l'application. Le
    résultat est journalisé ; l'utilisateur peut relancer à la demande via
    /fm → Open Terminal → Service → « Initialiser l'environnement ».
    """
    def _travail():
        try:
            ok, sortie = _run_minidebian_init(exec_home)
            message = "P211 init mini-Debian (auto) : %s" % (
                "OK" if ok else "échec — %s" % sortie[:200])
            _journal_direct("android_main", message, "INFO" if ok else "WARNING")
        except Exception as exc:
            log.warning("P211 init mini-Debian (auto) impossible : %s", exc)

    try:
        threading.Thread(target=_travail, name="minidebian-init",
                         daemon=True).start()
    except Exception as exc:
        log.warning("P211 lancement init mini-Debian impossible : %s", exc)


def _probe_rootfs_ecriture(exec_home: Path) -> bool | None:
    """P190 — sonde RÉELLE des écritures kernel de dpkg depuis l'invité.

    proot `-0` / `--change-id` n'altère que l'identité VUE par l'invité : le
    noyau applique ses contrôles avec l'uid RÉEL de l'app. Si /var/lib/dpkg
    n'appartient pas à cet uid, `touch` dans l'invité échoue en EACCES puis
    dpkg échoue sur rename()/link() (« Permission denied » sur status-old et
    sur ses fichiers de secours, vu dans serveur.log). Cette sonde reproduit
    l'écriture exacte depuis l'invité, avec le même préfixe proot que le
    shell (fake root proot-distro) :

    * ``True`` — l'écriture passe : la propriété réelle est correcte ;
    * ``False`` — refusée par le noyau : la réextraction non-root la rétablit ;
    * ``None`` — proot/rootfs indisponibles : diagnostic distinct, on n'entre
      pas en réparation.
    """
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    proot = exec_home / "minidebian" / "proot"
    if not (proot.is_file() and rootfs.is_dir()):
        return None
    try:
        (exec_home / "tmp").mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    env = dict(os.environ)
    env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    env["LD_LIBRARY_PATH"] = str(exec_home / "minidebian")
    env["PROOT_TMP_DIR"] = str(exec_home / "tmp")
    argv = [
        str(proot), "--change-id=0:0", "--link2symlink", "--sysvipc", "-L",
        "-r", str(rootfs), "-b", "/dev", "-b", "/proc", "-b", "/sys",
        "/bin/sh", "-c",
        # P211 — la sonde doit reproduire l'opération RÉELLE de dpkg, pas
        # seulement la création : dpkg échoue sur rename(status -> status-old).
        # On teste donc créer PUIS renommer PUIS supprimer, dans /var/lib/dpkg.
        "touch /var/lib/dpkg/.p190-probe && "
        "mv /var/lib/dpkg/.p190-probe /var/lib/dpkg/.p190-probe2 && "
        "rm -f /var/lib/dpkg/.p190-probe2",
    ]
    try:
        resultat = subprocess.run(argv, env=env, capture_output=True,
                                  timeout=30, text=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        message = "P190 sonde écriture dpkg impossible : %s" % exc
        log.warning(message)
        _journal_direct("android_main", message, "WARNING")
        return None
    if resultat.returncode == 0:
        return True
    message = ("P190 sonde écriture dpkg REFUSÉE (code=%s, stderr=%s)" %
               (resultat.returncode, (resultat.stderr or "")[-200:].strip()))
    log.warning(message)
    _journal_direct("android_main", message, "WARNING")
    return False


def _install_minidebian(data_dir: Path, home: Path, exec_home: Path | None = None) -> None:
    """P160/P167 — installe le rootfs embarqué dans le conteneur proot-distro.

    Passe par le CLI proot-distro (fixups /etc, manifest) avec repli sur une
    extraction tar directe si l'outil est indisponible sur l'appareil.

    P167 : le binaire ``proot``, l'archive et le rootfs extrait résident dans
    ``exec_home`` (``getFilesDir()``), seul emplacement exécutable et effacé
    lors d'une désinstallation.
    """
    exec_home = exec_home or Path(os.environ.get("OPENWEBUI_ANDROID_EXEC_HOME", str(home)))
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    etat = _diagnose_rootfs(exec_home)
    reparer_ownership = False
    if etat["present"] and etat["usr_bin_git"] and etat["usr_bin_bash"]:
        # P187 — corriger les sources/certificats d'un conteneur déjà installé.
        _prepare_minidebian_apt(rootfs)
        # P190 — le fake root ne change pas l'uid RÉEL du noyau : si les
        # répertoires /var/lib/dpkg n'appartiennent pas à l'app, dpkg échoue.
        # La sonde vérifie l'écriture depuis l'invité ; en cas de refus, on
        # réextrait proprement (tarfile non-root ⇒ fichiers possédés par
        # l'uid de l'app) au lieu de laisser un apt cassé sans message.
        if _probe_rootfs_ecriture(exec_home) is False:
            message = ("P190 écritures dpkg REFUSÉES dans le conteneur existant "
                       "— réextraction pour rétablir la propriété réelle")
            log.warning(message)
            _journal_direct("android_main", message, "WARNING")
            reparer_ownership = True
        else:
            return
    archive = exec_home / "minidebian" / "rootfs.tar.xz"
    if not archive.is_file():
        # Installation antérieure : l'archive externe est encore présente.
        # On la COPIE dans le volume interne avant extraction, sinon les
        # exécutables du rootfs resteraient sous un montage noexec.
        ancienne = home / "minidebian" / "rootfs.tar.xz"
        if ancienne.is_file():
            try:
                (exec_home / "minidebian").mkdir(parents=True, exist_ok=True)
                import shutil as _sh

                _sh.copyfile(ancienne, archive)
                log.warning("P167 archive mini-Debian migrée vers le volume exécutable")
            except Exception as exc:
                log.warning("P167 migration archive impossible : %s", exc)
    if not archive.is_file():
        log.warning("mini-Debian absent : %s", archive)
        return
    _set_status(data_dir, "Préparation du mini Debian…", 88)
    proot = exec_home / "minidebian" / "proot"
    if not proot.is_file():
        ancien_proot = home / "minidebian" / "proot"
        if ancien_proot.is_file():
            try:
                (exec_home / "minidebian").mkdir(parents=True, exist_ok=True)
                import shutil as _sh

                _sh.copy2(ancien_proot, proot)
                os.chmod(proot, 0o700)
                log.warning("P167 binaire proot migré vers le volume exécutable")
            except Exception as exc:
                log.warning("P167 migration proot impossible : %s", exc)
    os.environ["PD_PROOT_BIN"] = str(proot)
    os.environ["XDG_DATA_HOME"] = str(exec_home)
    if reparer_ownership:
        # P190 — réparation : on saute le CLI proot-distro, qui recréerait la
        # même propriété fautive ; l'extraction tarfile directe est la seule
        # voie garantissant des fichiers possédés par l'uid de l'app.
        log.warning("P190 réparation : extraction directe (sans CLI proot-distro)")
    else:
        try:
            import sys as _sys

            from proot_distro.cli import main as _pd_main

            argv = _sys.argv
            try:
                _sys.argv = ["proot-distro", "install", "-n", "minidebian", "-q", str(archive)]
                _pd_main()
            finally:
                _sys.argv = argv
            log.info("mini-Debian installé via proot-distro : %s", rootfs)
            etat = _diagnose_rootfs(exec_home)
            if etat["usr_bin_bash"]:
                _prepare_minidebian_apt(rootfs)   # P187
                _start_minidebian_init_bg(exec_home)   # P211
                return
            log.warning("P179 proot-distro a installé un rootfs sans /bin/bash — extraction directe")
        except Exception as exc:
            log.warning("proot-distro install indisponible (%s) — extraction directe", exc)
    try:
        import shutil as _sh
        import tarfile

        # P179 — un conteneur partiel (présent mais sans bash) doit être
        # reconstruit, sinon proot renvoie « '/bin/bash' not found » sans que
        # la cause soit visible dans /fm. P190 — de même pour un conteneur
        # dont les écritures dpkg sont refusées : on repart d'une extraction
        # propre (propriété réelle = uid de l'app).
        if etat["present"] and (not etat["usr_bin_bash"] or reparer_ownership):
            _sh.rmtree(rootfs, ignore_errors=True)
        rootfs.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "r:xz") as tar:
            # P179 — `filter="data"` refuse les liens absolus
            # (/etc/alternatives/awk -> /usr/bin/awk) et lève
            # AbsoluteLinkError : l'extraction s'arrêtait, le rootfs restait
            # vide et proot annonçait « '/bin/bash' not found ». L'archive est
            # embarquée et signée par le projet ; `tar` conserve ces liens
            # internes au rootfs tout en refusant les chemins traversants.
            tar.extractall(rootfs, filter="tar")
        log.info("mini-Debian extrait directement : %s", rootfs)
        log.info("P179 extraction rootfs filter=tar (liens internes conservés)")
        etat = _diagnose_rootfs(exec_home)
        if not etat["usr_bin_bash"]:
            message = (
                "P179 rootfs incomplet : /usr/bin/bash absent après extraction — "
                "vérifier l'archive %s (taille=%s) et l'espace libre" %
                (archive, archive.stat().st_size)
            )
            log.error(message)
            _journal_direct("android_main", message, "ERROR")
        else:
            _prepare_minidebian_apt(rootfs)   # P187
            # P211 — initialisation de l'environnement (outils attendus) en
            # arrière-plan, sans bloquer le démarrage.
            _start_minidebian_init_bg(exec_home)
            # P190 — contrôle final : la propriété réelle doit permettre les
            # écritures dpkg depuis l'invité. Un second refus vient d'une
            # cause différente : la journaliser en clair pour l'appareil.
            if _probe_rootfs_ecriture(exec_home) is False:
                message = ("P190 échec après réextraction : les écritures dpkg "
                           "sont toujours refusées — vérifier la propriété "
                           "réelle du rootfs dans serveur.log")
                log.error(message)
                _journal_direct("android_main", message, "ERROR")
    except Exception as exc:
        log.exception("extraction mini-Debian impossible : %s", exc)


def _ensure_open_terminal(data_dir: Path, home: Path, exec_home: Path | None = None) -> None:
    """P160/P167/P169 — clé privée, environnement proot, stockage et connexion machine."""
    key_path = data_dir / "open-terminal-api.key"
    if not key_path.exists() or key_path.stat().st_size == 0:
        key_path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        os.chmod(key_path, 0o600)
    key = key_path.read_text(encoding="utf-8").strip()
    os.environ["OPEN_TERMINAL_API_KEY_FILE"] = str(key_path)
    os.environ["OPEN_TERMINAL_PORT"] = str(OPEN_TERMINAL_PORT)
    os.environ["OPEN_TERMINAL_ENABLE_BROWSER"] = "false"
    os.environ["OPEN_TERMINAL_ENABLE_DESKTOP"] = "false"
    os.environ["OPEN_TERMINAL_ENABLE_AGENTS"] = "false"
    os.environ["OPEN_TERMINAL_ENABLE_NOTEBOOKS"] = "false"
    os.environ["OPEN_TERMINAL_ENABLE_TERMINAL"] = "true"
    # P166/P183 — dix shells interactifs embarqués au lieu d'un seul. La
    # limite P166 empêchait toute seconde ouverture (« Maximum number of
    # terminal sessions (1) reached ») dès qu'un shell vivait dans /fm.
    # Le repli `backend=pipe` (P166) ne consomme pas de PTY : dix sessions
    # restent soutenables ; /fm/ot/session réutilise toujours le shell vivant
    # et le nouveau bouton Fermer (P185) libère explicitement une session.
    os.environ["OPEN_TERMINAL_MAX_SESSIONS"] = "10"
    os.environ["OPEN_TERMINAL_CORS_ALLOWED_ORIGINS"] = "http://127.0.0.1:8080"

    exec_home = exec_home or Path(os.environ.get("OPENWEBUI_ANDROID_EXEC_HOME", str(home)))
    mini = exec_home / "minidebian"
    # P194 — confinement : le WORK vit DANS le rootfs minidebian
    # (rootfs/root/work). Le proot n'a plus AUCUN bind extérieur (ni $HOME ni
    # DATA_DIR liés) et l'API fichiers ne peut pas sortir du conteneur.
    rootfs = exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs"
    work = rootfs / "root" / "work"
    try:
        work.mkdir(parents=True, exist_ok=True, mode=0o777)
        os.chmod(work, 0o777)
    except OSError as exc:
        log.warning("P194 création %s impossible : %s", work, exc)
    # P176/P179 — le binaire proot embarqué est une build Termux : il n'honore
    # que PROOT_TMP_DIR (messages exacts observés dans serveur.log). La première
    # correction pointait vers TMPDIR, qui est sous Android/data (FUSE
    # insensible à la casse — avertissement `proot_f2fsbug_* : File exists`).
    # Le répertoire temporaire de proot doit être le volume INTERNE
    # (`getFilesDir()`), seul emplacement exécutable et sensible à la casse.
    proot_tmp = Path(
        os.environ.get("PROOT_TMP_DIR") or (exec_home / "tmp")
    )
    proot_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["PROOT_TMP_DIR"] = str(proot_tmp)
    # P182 — même réglage que _configure_environment() : les environnements
    # des shells PTY/pipe passent par sanitized_environ(), qui conserve
    # PROOT_LOADER, mais un démarrage direct du service doit aussi le porter.
    proot_loader = mini / "loader"
    try:
        if proot_loader.is_file() and not os.access(proot_loader, os.X_OK):
            os.chmod(proot_loader, 0o700)
    except OSError as exc:
        log.warning("P182 chmod loader proot (service) impossible : %s (%s)",
                    proot_loader, exc)
    if proot_loader.is_file():
        os.environ["PROOT_LOADER"] = str(proot_loader)
        log.info("P182 PROOT_LOADER=%s", proot_loader)
    else:
        log.error("P182 loader proot absent au démarrage du service : %s",
                  proot_loader)
    log.info("P179 PROOT_TMP_DIR=%s (TMPDIR applicatif=%s)",
             proot_tmp, os.environ.get("TMPDIR"))
    # P194 — le WORK du mini-Debian et les racines du navigateur de fichiers
    # sont posés EN FIN de fonction, DANS le rootfs (rootfs/root/work) :
    # aucune donnée ni bind ne vit plus sous $HOME ni DATA_DIR. Le navigateur
    # de fichiers expose le même répertoire que l'invité via
    # OPEN_TERMINAL_FILE_BROWSER_ROOT.
    os.environ["OPENWEBUI_ANDROID_PROOT"] = str(mini / "proot")
    os.environ["OPENWEBUI_ANDROID_ROOTFS"] = str(rootfs)
    # P179 — état du conteneur au moment où l'iframe ouvre un shell : cette
    # ligne dans serveur.log permet de distinguer rootfs absent, vide ou valide
    # sans attendre le message opaque de proot.
    etat_shell = _diagnose_rootfs(exec_home)
    # P179 — le rootfs Debian est « usrmerge » : /bin est un lien vers usr/bin.
    # Sur l'appareil, proot n'a pas résolu ce lien (`'/bin/bash' not found`).
    # On lui donne le chemin réel quand il existe, sans toucher aux binds.
    shell = "/usr/bin/bash" if etat_shell["usr_bin_bash"] else "/bin/bash"
    os.environ["OPENWEBUI_ANDROID_SHELL"] = shell
    log.info("P179 shell Debian retenu : %s", shell)
    os.environ["OPENWEBUI_ANDROID_PROOT_LIB"] = str(mini)
    os.environ["OPENWEBUI_ANDROID_EXEC_HOME"] = str(exec_home)

    _install_minidebian(data_dir, home, exec_home)
    # P180 — le rootfs est désormais complet, mais un conteneur installé par
    # proot-distro peut avoir un chargeur glibc non exécutable (0644) : le test
    # réel ci-dessous corrige ce cas avant que l'iframe n'ouvre un shell.
    etat_shell = _diagnose_rootfs(exec_home)
    if etat_shell["present"]:
        corriges = _repair_rootfs_executables(
            exec_home / "proot-distro" / "containers" / "minidebian" / "rootfs")
        if corriges:
            log.warning("P181 réparation rootfs au démarrage : %s", corriges)
    _probe_rootfs_shell(exec_home)
    etat_shell = _diagnose_rootfs(exec_home)
    shell = "/usr/bin/bash" if etat_shell["usr_bin_bash"] else "/bin/bash"
    os.environ["OPENWEBUI_ANDROID_SHELL"] = shell
    log.info("P179 shell Debian retenu après vérification : %s", shell)

    # P194 — confinement minidebian : espaces du conteneur DANS le rootfs
    # (le work vit en rootfs/root/work ; workspace et mnt/uploads hors du
    # home invité). L'invité (uid 0 via proot) écrit avec l'uid applicatif
    # hôte : les dossiers sont donc mondialement accessibles. Personne ne peut
    # sortir vers $HOME ni DATA_DIR : le proot ne reçoit aucun bind extérieur
    # et l'API fichiers est ancrée sur OPENWEBUI_ANDROID_FS_HOME (racine
    # rootfs).
    try:
        work.mkdir(parents=True, exist_ok=True, mode=0o777)
        os.chmod(work, 0o777)
        (rootfs / "workspace").mkdir(parents=True, exist_ok=True, mode=0o1777)
        os.chmod(rootfs / "workspace", 0o1777)
        (rootfs / "mnt").mkdir(parents=True, exist_ok=True)
        (rootfs / "mnt" / "uploads").mkdir(
            parents=True, exist_ok=True, mode=0o1777)
        os.chmod(rootfs / "mnt" / "uploads", 0o1777)
        # resolv.conf de l'invité : DANS le rootfs (bind natif), plus jamais
        # sous DATA_DIR (qui n'est plus lié).
        try:
            import shutil as _sh

            resolv_hote = Path("/etc/resolv.conf")
            if resolv_hote.is_file():
                _sh.copyfile(resolv_hote, rootfs / "etc" / "resolv.conf")
        except Exception as exc:
            log.warning("P194 resolv.conf non copié : %s", exc)
    except OSError as exc:
        log.warning("P194 espaces minidebian incomplets : %s", exc)
    os.environ["OPENWEBUI_ANDROID_WORK"] = str(work)
    os.environ["OPEN_TERMINAL_FILE_BROWSER_ROOT"] = str(work)
    os.environ["OPEN_TERMINAL_START_DIR"] = str(work)
    # P194 — l'API fichiers (get_filesystem) est ancrée DANS le rootfs : la
    # « home » du serveur Open Terminal est la racine de l'invité côté hôte.
    os.environ["OPENWEBUI_ANDROID_FS_HOME"] = str(rootfs)
    log.info("P194 espaces confinés : work=%s workspace=%s mnt/uploads=%s fs_home=%s",
             work, rootfs / "workspace", rootfs / "mnt" / "uploads", rootfs)
    # P172 — désactivée au départ, réactivée par _activer_machine_locale()
    # dès que le port 8889 répond (voir _start_open_terminal()).
    os.environ["OPENWEBUI_ANDROID_MACHINE_ENABLED"] = "0"
    _force_machine_connection(data_dir, key)


def _activer_machine_locale() -> None:
    """P172 — réactive `machines.connections` dès que 8889 est à l'écoute."""
    os.environ["OPENWEBUI_ANDROID_MACHINE_ENABLED"] = "1"
    try:
        cle = Path(os.environ["OPEN_TERMINAL_API_KEY_FILE"]).read_text(
            encoding="utf-8").strip()
        _force_machine_connection(Path(os.environ.get("DATA_DIR", ".")), cle)
    except Exception as exc:
        log.warning("réactivation machine locale impossible : %s", exc)


def _start_open_terminal() -> None:
    """Lance Open Terminal sur 127.0.0.1:8889 (thread daemon, façon SearXNG)."""

    def run() -> None:
        global _ot_server, _ot_actif
        try:
            import uvicorn

            from open_terminal.main import app as ot_app

            # P177 — `ws="none"` désactive TOUTES les routes WebSocket
            # d'uvicorn : `/events` répondait 404 et `/execute` retombait
            # sur la route HTTP (401) au lieu du handshake. Le relais
            # OpenWebUI → 8889 a besoin des WebSocket actives.
            log.info("P177 WebSocket 8889 actives pour le relais /fm")
            config = uvicorn.Config(
                ot_app,
                host="127.0.0.1",
                port=OPEN_TERMINAL_PORT,
                log_level="warning",
                access_log=False,
                ws="auto",
            )
            _ot_server = uvicorn.Server(config)
            _ot_actif = True
            log.info("Open Terminal embarqué sur http://127.0.0.1:%s", OPEN_TERMINAL_PORT)
            _ot_server.run()
        except Exception as exc:
            log.exception("Open Terminal indisponible : %s", exc)
            try:
                (Path(os.environ.get("DATA_DIR", ".")) / "open-terminal.log").write_text(
                    str(exc), encoding="utf-8"
                )
            except Exception:
                pass
        finally:
            # P169 — sans ce reset, un arrêt naturel du serveur laissait
            # `_ot_actif` à True et le bouton « Démarrer » répondait
            # « déjà actif » alors que le port était libre.
            _ot_actif = False

    if _port_actif(OPEN_TERMINAL_PORT):
        _ot_actif = True
        _activer_machine_locale()
        return
    threading.Thread(target=run, name="open-terminal", daemon=True).start()
    # P169 — attendre l'écoute effective : le pont Java est bloquant, le
    # message « (re)démarré » doit correspondre à un port réellement ouvert.
    for _ in range(40):
        if _port_actif(OPEN_TERMINAL_PORT):
            _ot_actif = True
            _activer_machine_locale()
            break
        time.sleep(0.1)


def _start_searxng() -> None:
    """Lance l'instance SearXNG embarquée sur 127.0.0.1:8888 (thread daemon)."""

    def run() -> None:
        try:
            from socketserver import ThreadingMixIn
            from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

            class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
                daemon_threads = True

            from searx.webapp import application

            httpd = make_server(
                "127.0.0.1",
                SEARXNG_PORT,
                application,
                server_class=ThreadingWSGIServer,
                handler_class=WSGIRequestHandler,
            )
            log.info("SearXNG embarqué sur http://127.0.0.1:%s", SEARXNG_PORT)
            global _searx_httpd, _searx_actif
            _searx_httpd = httpd
            _searx_actif = True
            httpd.serve_forever()
        except Exception as exc:
            log.exception("SearXNG embarqué indisponible : %s", exc)
            # P22 : la trace complète est conservée dans le journal — l'outil
            # search_web l'annexe à son message d'erreur (diagnostic direct).
            try:
                import traceback as _tb
                _log = Path(os.environ.get("DATA_DIR", ".")) / "searxng.log"
                _log.write_text(_tb.format_exc(), encoding="utf-8")
            except Exception:
                pass

    threading.Thread(target=run, name="searxng", daemon=True).start()


def _warm_up_then_searxng(data_dir: Path, port: int) -> None:
    """Attend qu'Open WebUI réponde, puis lance SearXNG (recherche web).

    SearXNG est lourd à importer (tous ses moteurs) : le démarrer en parallèle
    d'Open WebUI rallongeait l'écran de chargement (contention CPU). On le lance
    donc APRÈS que le serveur principal a répondu — la recherche web est prête
    en quelques secondes, sans bloquer l'ouverture de l'UI.
    """
    import urllib.request

    url = f'http://127.0.0.1:{port}/health'
    for _ in range(120):
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:
                if resp.status == 200:
                    break
        except Exception:
            pass
        time.sleep(1)
    _set_status(data_dir, 'Préparation de la recherche web…', 85)
    try:
        _start_searxng()
        _set_status(data_dir, 'Prêt', 100)
    except Exception as exc:
        log.warning('SearXNG non démarré : %s', exc)
        _set_status(data_dir, 'Prêt (sans recherche web)', 100)


def service_control(name: str, action: str) -> str:
    """P89 — pilotage des services depuis /fm (pont Java → Python).

    name: 'openwebui' | 'searxng' | 'open_terminal' ; action: 'run' | 'stop' | 'restart'.
    Les boutons passent par le pont Java : utilisables même serveur arrêté.
    """
    global _started, _searx_actif, _searx_httpd, _ot_actif, _ot_server
    name = (name or '').lower()
    action = (action or '').lower()
    try:
        if name == 'open_terminal':
            if action in ('stop', 'restart') and (
                    _ot_server is not None or _port_actif(OPEN_TERMINAL_PORT)):
                serveur = _ot_server
                if serveur is not None:
                    try:
                        serveur.should_exit = True
                    except Exception:
                        pass
                # P164/P169 — attendre la libération EFFECTIVE du port 8889 :
                # `started` peut rester vrai et un restart immédiat échoue avec
                # « address already in use » sans jamais redémarrer le service.
                for _ in range(50):
                    if not _port_actif(OPEN_TERMINAL_PORT):
                        break
                    time.sleep(0.1)
                _ot_server = None
                _ot_actif = False
            if action == 'stop':
                return ('Open Terminal arrêté' if not _port_actif(OPEN_TERMINAL_PORT)
                        else 'Open Terminal encore actif (port 8889 occupé)')
            if action in ('run', 'restart'):
                if _port_actif(OPEN_TERMINAL_PORT):
                    _ot_actif = True
                    return 'Open Terminal déjà actif'
                _start_open_terminal()
                if _port_actif(OPEN_TERMINAL_PORT):
                    return 'Open Terminal (re)démarré'
                return 'Open Terminal : démarrage impossible (voir serveur.log)'
            return f'action inconnue : {action}'
        if name == 'searxng':
            if action == 'stop':
                if _searx_httpd is not None:
                    def _arreter_searx(server):
                        try:
                            server.shutdown()
                        finally:
                            server.server_close()
                    threading.Thread(
                        target=_arreter_searx, args=(_searx_httpd,),
                        daemon=True,
                    ).start()
                    for _ in range(50):
                        if not _port_actif(SEARXNG_PORT):
                            break
                        time.sleep(0.1)
                _searx_httpd = None
                _searx_actif = False
                return ('SearXNG arrêté' if not _port_actif(SEARXNG_PORT)
                        else 'SearXNG encore actif (port 8888 occupé)')
            if action in ('run', 'restart'):
                if _searx_httpd is not None:
                    try:
                        _searx_httpd.shutdown()
                    except Exception:
                        pass
                    try:
                        _searx_httpd.server_close()
                    except Exception:
                        pass
                    _searx_httpd = None
                    # P175 — sans libération effective du socket, le nouveau
                    # `make_server` échoue avec « address already in use » et
                    # l'ancien thread reste le seul à écouter.
                    for _ in range(50):
                        if not _port_actif(SEARXNG_PORT):
                            break
                        time.sleep(0.1)
                if _port_actif(SEARXNG_PORT):
                    _searx_actif = True
                    return 'SearXNG déjà actif'
                _start_searxng()
                for _ in range(50):
                    if _port_actif(SEARXNG_PORT):
                        break
                    time.sleep(0.1)
                if _port_actif(SEARXNG_PORT):
                    _searx_actif = True
                    return 'SearXNG (re)démarré'
                return 'SearXNG : démarrage impossible (voir serveur.log)'
            return f'action inconnue : {action}'
        if name == 'openwebui':
            if action == 'stop':
                if _uvicorn_server is not None:
                    _uvicorn_server.should_exit = True
                _started = False
                return 'serveur Open WebUI arrêté'
            if action == 'run':
                if _started:
                    return 'serveur déjà actif'
                threading.Thread(
                    target=start_server,
                    args=(APP_PORT, os.environ.get('HOME')),
                    name='owui-run', daemon=True,
                ).start()
                return 'serveur Open WebUI lancé'
            return f'action inconnue : {action}'
        return f'service inconnu : {name}'
    except Exception as exc:
        log.exception('service_control')
        return f'erreur : {exc}'


def env_read() -> str:
    """Contenu de data/openwebui.env (configuration par variables)."""
    try:
        return (Path(os.environ.get('HOME', '.')) / 'data' / 'openwebui.env').read_text(encoding='utf-8')
    except Exception:
        return ''


def env_save(text: str) -> str:
    """Écrit data/openwebui.env — appliqué au prochain démarrage/redémarrage."""
    try:
        path = Path(os.environ.get('HOME', '.')) / 'data' / 'openwebui.env'
        path.parent.mkdir(parents=True, exist_ok=True)
        lignes = []
        for ligne in (text or '').splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith('#') and '=' in ligne:
                if ligne.partition('=')[0].strip() in ('DATA_DIR', 'HOME'):
                    continue  # pilotés par l'application
            lignes.append(ligne)
        path.write_text('\n'.join(lignes) + '\n', encoding='utf-8')
        return 'enregistré — appliqué au prochain démarrage/redémarrage'
    except Exception as exc:
        return f'erreur : {exc}'


def service_status() -> dict:
    """P89 — état réel des services (pour l'onglet /fm Paramètres)."""
    return {
        'openwebui': 'actif' if _started else 'arrêt',
        'searxng': 'actif' if _searx_actif or _port_actif(SEARXNG_PORT) else 'arrêt',
        # P169 — l'état affiché dans /fm vient du port réel : après un
        # redémarrage de l'app ou un crash du thread, il ne ment plus.
        'open_terminal': 'actif' if _port_actif(OPEN_TERMINAL_PORT) else 'arrêt',
    }


def open_terminal_reset_request(mode: str = 'environment') -> str:
    """P163 — programme la réinitialisation au prochain démarrage de l'app."""
    try:
        home = Path(os.environ.get('HOME', '.'))
        data = home / 'data'
        data.mkdir(parents=True, exist_ok=True)
        (data / 'open-terminal-reset-requested').write_text(
            'wipe-work' if mode == 'wipe-work' else 'environment', encoding='utf-8'
        )
        return 'Réinitialisation programmée — redémarrage de l’application…'
    except Exception as exc:
        return f'erreur : {exc}'


def register_audio_split(fn) -> None:
    """P130 — MainActivity enregistre la fonction Java de découpage audio
    (MediaExtractor/MediaMuxer) ; elle est appelée par `split_audio()` pour
    les formats non couverts par le découpage pur Python (wav/mp3)."""
    try:
        import audio_bridge
        audio_bridge.register_split(fn)
    except Exception:
        logging.getLogger(__name__).warning("pont audio Android non enregistre", exc_info=True)


def start_server(port: int = APP_PORT, files_dir: str | None = None,
                 exec_dir: str | None = None) -> int:
    """Lance uvicorn dans un thread daemon. Retourne le port. Idempotent.

    ``files_dir`` est le stockage utilisateur (externe), ``exec_dir`` le volume
    exécutable interne (``getFilesDir()``) — voir P167.
    """
    global _started
    with _lock:
        if _started:
            return port
        data_dir = _prepare_env(files_dir, exec_dir)
        _set_status(data_dir, "Démarrage du serveur Open WebUI…", 45)

        # P172 — Open Terminal AVANT l'import de `open_webui.main` : au
        # démarrage, Open WebUI précharge les specs des tool servers
        # (`machines.connections` → 127.0.0.1:8889/openapi.json). Le lancer
        # après Open WebUI produisait `Initialized 0 tool server(s)` et un
        # `Connect call failed` dans serveur.log, alors que le service finissait
        # par démarrer quelques secondes plus tard.
        try:
            _start_open_terminal()
        except Exception as exc:
            log.warning("Open Terminal non démarré avant Open WebUI : %s", exc)

        def run() -> None:
            try:
                import uvicorn
                from open_webui.main import app

                # Diagnostic : répertoire(s) réellement monté(s) pour l'UI
                try:
                    import inspect
                    import open_webui.main as _m
                    from starlette.routing import Mount
                    log.warning("main.py chargé depuis : %s", _m.__file__)
                    for route in app.routes:
                        if isinstance(route, Mount) and type(route.app).__name__ == 'SPAStaticFiles':
                            log.warning("SPA configurée (frontend : %s)", dirs)
                    for route in app.routes:
                        if isinstance(route, Mount) and type(route.app).__name__ == 'SPAStaticFiles':
                            dirs = getattr(route.app, 'all_directories', None)
                            log.warning("SPA montée sur %r -> %s", route.path, dirs)
                            for d in dirs or []:
                                p = Path(str(d))
                                log.warning("  %s existe=%s probe=%s nb_fichiers=%s",
                                            p, p.is_dir(), (p / 'probe.txt').exists(),
                                            len(list(p.rglob('*'))) if p.is_dir() else -1)
                                sa = route.app
                                fake = {'type': 'http', 'method': 'GET', 'path': '/probe.txt',
                                        'root_path': '', 'headers': [], 'query_string': b''}
                                gp = sa.get_path(fake)
                                lp = sa.lookup_path(gp)
                                log.warning("  get_path=%r lookup=%s", gp, lp[1] is not None)
                except Exception:
                    pass

                config = uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    log_level="warning",
                    access_log=False,
                )
                global _uvicorn_server
                _uvicorn_server = uvicorn.Server(config)
                _uvicorn_server.run()
            except BaseException as exc:  # visible sur l'écran de démarrage
                log.exception("échec du démarrage du serveur")
                _set_status(data_dir, f"Erreur au démarrage : {type(exc).__name__}: {exc}", 100)

        t = threading.Thread(target=run, name="openwebui-server", daemon=True)
        t.start()
        _started = True

        # Recherche web : démarrée une fois Open WebUI prêt (cf. _warm_up_then_searxng)
        threading.Thread(
            target=_warm_up_then_searxng,
            args=(data_dir, port),
            name="openwebui-warmup",
            daemon=True,
        ).start()

        # P172 — Open Terminal est déjà à l'écoute (voir ci-dessus) ; SearXNG
        # reste démarré après Open WebUI pour éviter la contention au boot.
        log.info("serveur Open WebUI lancé sur 127.0.0.1:%s", port)
        return port
