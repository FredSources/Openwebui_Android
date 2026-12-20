# journal.md — Journal des actions (horodatage UTC)

Format : `AAAA-MM-JJ HH:MM — action — résultat — décision/lien`.
Lire ce fichier avant chaque session ; y ajouter chaque action.

---

## 2026-11-03 — Session 1 (cadrage)

- **23:20 — Création du projet** `/root/openwebui-android` + `git init` — OK.
  Répertoire de travail : `/root` (environnement PRoot-Distro sur Termux, aarch64).

- **23:21 — Reconnaissance de l'environnement** — résultats :
  - OS : `Linux 6.17.0-PRoot-Distro aarch64` (Debian 13, conteneur proot sur téléphone)
  - JDK : OpenJDK **21.0.13** (`/usr/bin/java`) — compatible AGP récent
  - Python hôte : **3.13.5** ; Node **v24.22.2** ; git, curl, unzip présents
  - **Absents** : `javac` dans le PATH(?), `gradle`, **Android SDK** (aucun
    `$ANDROID_HOME`) → à installer
  - Ressources : 8 cœurs, 11 Go RAM (≈3,5 Go dispo), **110 Go libres** sur `/`
  - `/opt/opencode-venv` (Python outils) présent, conforme aux règles globales

- **23:22 — Vérification réseau** — `pypi.org:200`, `github.com:200`,
  `dl.google.com:200` → téléchargements SDK/Gradle/sources possibles.

- **23:25 — Tentative `pip download open-webui --no-deps`** — **ÉCHEC** :
  `open-webui` exige `Requires-Python >=3.11,<3.13` (dernières versions 0.13.x
  exclues par l'hôte 3.13.5). Aucun wheel téléchargeable avec Python 3.13.
  → **Décision D1** : obtenir le code via `git clone` du dépôt GitHub
    (ou via un python3.12 pour le wheel). Le frontend sera soit récupéré
    compilé depuis une release, soit buildé avec npm (Node 24 disponible).
  → **Décision D2** : installer **Python 3.12** sur la machine de build,
    indispensable aussi comme `buildPython` de Chaquopy (open-webui ne
    s'installera pas sous 3.13).

- **23:30 — Rédaction des fichiers de pilotage** : `AGENTS.md` (objectif,
  périmètre, décisions), `todo.md` (5 phases), `journal.md` (ce fichier) — OK.

- **23:32 — Contrainte utilisateur : « ne pas polluer l'environnement,
  tout doit être contenu dans le répertoire de travail »** —
  → **Décision D5 (isolation)** : aucune installation globale ; Android SDK dans
    `android-sdk/`, Gradle + caches dans `tools/` et `.gradle-cache/`, Python 3.12
    portable dans `tools/python312/`, venv dans `.venv/`, caches npm dans
    `.npm-cache/` — le tout sous `/root/openwebui-android/`. Les scripts
    `scripts/*.sh` exporteront `ANDROID_HOME`, `GRADLE_USER_HOME`,
    `UV_PYTHON_INSTALL_DIR`, `npm_config_cache` en conséquence.
  — **Audit de non-pollution** : `/root` vérifié, seul `openwebui-android/`
    a été créé par cette session ; rien écrit dans `~/.config`, `/opt`, `/usr`,
    `/tmp` (`pip download` échoué n'a rien produit, dossier `vendor/wheel/` vide
    → à supprimer).

- **23:33 — Mise à jour `AGENTS.md`** avec la section « Règle d'isolation » — OK.

## 2026-11-04 — Session 2 (exécution Phase 0 → 3)

- **15:50 — Python 3.12.16 portable** copié de `/opt/uv-python/` (lecture seule)
  vers `tools/python312/` — OK (D5 respectée).
- **15:55 — Wheel `open_webui-0.13.0-py3-none-any.whl`** (108 Mo) récupéré avec le
  python3.12 du projet ; extraction dans `vendor/unpacked/` :
  `open_webui/` (255 Mo dont `frontend/` **déjà compilé** — pas de build npm)
  + `requirements-slim.txt` officiel (base sans torch/onnx/chromadb).
  → **Version cible figée : Open WebUI 0.13.0** (décision D6).
- **16:05 — Analyse des imports** : torch/sentence_transformers/chromadb/
  faster_whisper sont **lazy** (dans des fonctions) ; seuls 4 imports bloquants :
  `pycrdt` (socket), `tiktoken` (retrieval), `re2` (knowledge_fs), `pydub`
  (audio — exige `audioop`, retiré de la stdlib en Python 3.13 → **cause
  réelle du cap `Requires-Python <3.13`** d'open-webui).
- **16:10 — Index de wheels Android de Chaquopy** (`https://chaquo.com/pypi-13.1/`,
  134 paquets natifs) inventorié. Disponibles en **cp313** : numpy 1.26.2,
  aiohttp 3.10.10, cryptography 42.0.8, bcrypt 3.2.2, lxml 5.3.0, Pillow 11.0.0,
  regex, psutil, cffi, greenlet, pyyaml, markupsafe, multidict, yarl, frozenlist…
  Absents (→ shim/stub/repli) : pydantic-core, jiter, tiktoken, orjson,
  pycrdt, google-re2, hiredis, protobuf…
  → **Décision D7 : cible Python 3.13** (wheels repo dispo + pydantic-core
    cross-buildable via maturin + artefact Maven `com.chaquo.python:python`
    — technique pax0r, chaquo/chaquopy#1017). Contrainte `Requires-Python <3.13`
    contournée légitimement : son motif (pydub/audioop) est neutralisé par patch P5.
- **16:20 — `requirements-min.txt`** écrit (slim − RAG − natifs absents,
  pins calés sur le dépôt Android). Conflits résolus : `joserfc` 1.7.4→1.5.0 et
  `authlib` 1.7.2→1.6.4 (chaîne joserfc≥1.6 → cryptography≥45 > plafond 42.0.8).
- **16:30 — `scripts/prepare_src.py`** : copie `src/open_webui` + 6 patchs
  (P1-P6) + `NullVectorDB` + shims `tiktoken`/`pycrdt` — voir `PATCHES.md`.
- **16:43 — ✅ TEST DE FUMÉE HÔTE RÉUSSI** (venv `.venv313`, Python 3.13.5) :
  serveur démarré, `GET /health` → `{"status":true}`, frontend servi (`/`),
  `POST /api/v1/auths/signin` → 200 + JWT. Erreur non bloquante unique :
  `No module named 'sentence_transformers'` à l'init des modèles (attendu, RAG off).
- **16:45 — Projet Android écrit** : `settings.gradle` (AGP 8.7.3),
  `app/build.gradle` (Chaquopy 17.2, `version '3.13'`, buildPython = `.venv313`,
  abiFilters arm64-v8a, `--find-links wheels/`), `AndroidManifest.xml`
  (PyApplication, permissions mic/caméra/notification/FGS, cleartext 127.0.0.1),
  `MainActivity.java` (WebView + upload + micro/caméra + retry /health),
  `ServerService.java` (foreground service), `android_main.py` (env + clé
  secrète persistée + uvicorn thread), icônes générées (Pillow).
- **16:50 — Gros téléchargements** (arrière-plan) : cmdline-tools 154 Mo,
  Gradle 8.10.2 137 Mo, NDK r27c 664 Mo — terminés.
- **16:55 — `scripts/setup-sdk.sh`** (SDK dans `android-sdk/`) et
  **`scripts/build-wheels.sh`** (rustup + cross-build pydantic-core 2.46.4 +
  jiter 0.10.0 vers `wheels/`, tags normalisés `android_24_arm64_v8a`)
  lancés en parallèle.

- **17:05 — Échec de link du cross-build** : le NDK officiel ne fournit que des
  binaires **x86_64** (`prebuilt/linux-x86_64`), non exécutables sur cette machine
  **aarch64** (exit 127).
  → **Décision D8** : wrappers `tools/ndk-cc/` = **clang/lld hôte (Termux, pré-existants,
    en lecture seule)** + **sysroot du NDK** (headers + libs bionic, archi-indépendants).
    Équivalent exact du driver `aarch64-linux-android24-clang` du NDK. llvm-ar (hôte)
    pour les archives. Relance du build.

- **18:20 — Cross-build des wheels Rust réussi** ✅ : `pydantic_core-2.46.4`,
  `jiter-0.10.0`, `uuid_utils-0.12.0` (abi3), `orjson-3.11.9`, `rpds_py-2026.9.1`
  — tous en `android_24_arm64_v8a`, générés par `scripts/build-wheels.sh`.
- **18:30 — Itérations de résolution pip Chaquopy** (corrections `requirements-min.txt`) :
  `argon2-cffi` 20.1.0→23.1.0 (versions Android dispo) ; `uuid-utils` (Rust,
  requis par langchain-core) et `orjson`/`rpds-py` (requis par langsmith/
  jsonschema) ajoutés au cross-build. **Tâche `installDebugPythonRequirements`
  réussie** (toutes les dépendances Android résolues).
- **18:35 — JDK portable** : le JDK système est un **JRE sans javac** →
  **Décision D10** : JDK Temurin 21 téléchargé dans `tools/jdk/`, `JAVA_HOME`
  ancré dans `env.sh`/`build.sh`.
- **18:45 — aapt2/zipalign x86_64** : les outils Android officiels sont des
  ELF x86-64, inécutables sur la machine aarch64 (« Daemon startup failed »).
  → **Décision D9** : `qemu-user-static` (Debian 12, extrait dans `tools/qemu/`)
    + mini-sysroot x86_64 (`libc6`+`libgcc-s1` Debian 13, avec liens `lib64`).
    Wrappers `tools/wrappers/aapt2` (branché par `android.aapt2FromMavenOverride`)
    et `tools/wrappers/zipalign` (remplace celui des build-tools, original en
    `.bin`). Tests : `aapt2 version` et `zipalign` OK sous qemu.
- **20:02 — 🎉 BUILD SUCCESSFUL** — `dist/app-debug.apk` (193 Mo,
  `org.openwebui.android` v0.1.0, minSdk 24, arm64-v8a). Contenu vérifié :
  `libpython3.13.so` + runtime Chaquopy en libs natives, `app.imy` 110 Mo
  (open_webui patché + frontend), `requirements-common.imy` 71 Mo (dépendances).

## 2026-11-06 — Session 3 (retour de test appareil)

- **Test appareil (Phase 4)** : « accès microphone refusé et accès aux appareils
  multimédia refusé » dans l'UI (dictée/vidéo).
  → **Cause** : `MainActivity` n'avait pas les **permissions Android au runtime**
    (RECORD_AUDIO / CAMERA) — la WebView exige que l'app les détienne avant
    d'accorder les accès web (`getUserMedia`). Deux manques identifiés via la
    doc (Zoom SDK WebView, Microsoft ACS, Hotwire Android) :
    1. pas de `requestPermissions()` au lancement ;
    2. `MODIFY_AUDIO_SETTINGS` absent du manifeste (la chaîne audio Chromium
       échoue « Unable to select communication device » même avec RECORD_AUDIO) ;
    3. `onPermissionRequest` accordait `getResources()` en bloc (contre la
       recommandation Android).
  → **Correctifs** : manifeste + `MODIFY_AUDIO_SETTINGS` + `uses-feature`
    camera/microphone `required=false` ; `MainActivity` demande micro/caméra/
    notifications au lancement, et `onPermissionRequest` n'accorde que
    `RESOURCE_AUDIO_CAPTURE`/`RESOURCE_VIDEO_CAPTURE` si la permission système
    correspondante est détenue (sinon prompt système + refus propre, l'utilisateur
    réessaie). `onRequestPermissionsResult` relance le chargement.
  → Rebuild `dist/app-debug.apk` (installation en surimpression possible,
    même signature debug).

- **Suite du test : « No module named 'faster_whisper' »** — la dictée tombait
  sur le STT local (retiré : chaîne C++ ctranslate2 inembarquable).
  → **Décision D11 : dictée native**. Le mode STT « web » d'Open WebUI utilise
    l'API `SpeechRecognition` du navigateur ; un **shim JS** injecté dans la
    WebView (`SPEECH_POLYFILL`, `MainActivity`) la délègue au **SpeechRecognizer
    d'Android** via `AndroidSpeech.java` (`addJavascriptInterface`), souvent
    disponible **hors-ligne**. Contrat frontend respecté : `onresult` (résultats
    avec `isFinal` + `[0].transcript`), `onend`, `onerror` (codes standard).
  → Correctifs : `AndroidSpeech.java` + polyfill JS + `AUDIO_STT_ENGINE=web`
    (P8 config.py) + forçage en base si déjà semée à vide
    (`_force_web_stt()` dans `android_main.py`, SQLite direct avant démarrage).
  → **P7a-c** : `faster-whisper`/`transformers`/`soundfile+torch` en try/except
    → HTTP 503 explicite (fini les `ModuleNotFoundError` bruts).
  → Test de fumée hôte revalidé (`/health` OK), rebuild APK lancé.

## 2026-11-07 — Session 4 (SearXNG embarqué + taille APK)

- **Anomalie de taille APK** (193 → 303 Mo) : la packaging **incrémentale** d'AGP
  (zipflinger) réutilise l'APK précédent et append les entrées modifiées —
  `app.imy` (110 Mo) étant réécrit à chaque patch, ses anciennes copies
  s'accumulaient (7 EOCD, ~110 Mo d'entrées orphelines). **Correctif** :
  `build.sh` supprime `app/build/{outputs,intermediates}/apk` avant packaging.
  → APK vérifié (signature OK), retour à **193 Mo**.
- **Recherche web** : `ddgs` ajouté puis **retiré** — sa dépendance `primp`
  (Rust) tire `aws-lc-sys` qui refuse le cross-build en API 24
  (`getentropy` = API 28+). Remplacé par SearXNG embarqué (demande utilisateur).
- **Décision D12 : SearXNG embarqué**, vendor **figé sur `a30b2d4749`**
  (2026-08-28, dernier état avant l'adoption amont de `curl_cffi`). Correction
  de l'utilisateur (2026-11-29) : `curl_cffi` est du **C** (liaison cffi vers
  `curl-impersonate`), pas du Rust, et il est compilable pour Android — Termux
  fournit `python-curl-cffi`, des wheels cp313 existent sur PyPI. Notre gel
  venait d'une limite d'outillage (`cffi==1.17.1` sans wheel Android intégré,
  wheels `curl_cffi` non ajoutés à la chaîne), pas d'une impossibilité technique.
  Les dépendances natives alors évitées étaient `fasttext-predict` et `uvloop` ;
  seul `msgspec` (C, setuptools) reste à cross-builder :
  wrapper clang + en-têtes du **Python Android cible** (`--include-dirs`),
  `libunwind.a` (copie locale) pour le link, suffixe `.so` `-gnu` → `-android`
  (sinon le module n'est pas trouvé par l'import Android), et version
  `0.0.0` → `0.21.1` corrigée (`scripts/fix-wheel-version.py`, setuptools_scm
  sans git). → wheel `msgspec-0.21.1-cp313-android_24_arm64_v8a` ✅.
- **Provider « embedded-searxng »** : P9 (dispatch `search_web()` →
  `http://127.0.0.1:8888/search?q=<query>`) + P10 (ajout à la liste du dropdown,
  libellé = valeur brute) + SearXNG servi sur `127.0.0.1:8888` (thread wsgiref,
  réglages générés avec clé secrète propre à l'appareil, JSON activé).
  Moteur par défaut : `web.search.engine = 'embedded-searxng'` (forcé en base si vide).
- **Test de fumée hôte (via `android_main`)** ✅ : `/health` OK +
  `http://127.0.0.1:8888/search?format=json` répond en JSON (résultats vides
  derrière une IP de datacenter : CAPTCHA/timeouts des moteurs amont — attendu,
  bien meilleur depuis l'IP résidentielle du téléphone).

- **Correctif nom** : la coquille « embeded » → **`embedded-searxng`** corrigée
  partout (P9/P10, android_main, docs). Migration de l'ancienne valeur en base
  (`_force_config_value(..., also_replace=('embeded-searxng',))`) pour les
  appareils ayant déjà l'ancien nom forcé.
- **« Je ne le vois pas dans la liste »** : la liste des providers n'existe
  qu'**en un seul exemplaire** dans le bundle (`nodes/2.DwSK4ZlF.js`) et le patch
  y est bien présent → cause = **ancien APK installé ou cache WebView périmé**.
  Consigne : installer le nouvel APK, puis forcer l'arrêt de l'app et vider son
  cache avant de rouvrir les réglages.
- **Décision D13 : purge auto du cache WebView à chaque version d'APK** (reprise
  de la suggestion utilisateur) : `MainActivity` compare le `versionCode` courant
  à celui mémorisé (SharedPreferences) et appelle `webView.clearCache(true)` au
  changement ; `build.sh` incrémente `version_code` à chaque build et le passe
  via `-Pvcode` (fini les listes/menus périmés après mise à jour).
  `versionName` → 0.2.0.

## 2026-11-07 — Session 5 (recherche web, voix, diagnostic « pas d'internet »)

- **« L'IA dit qu'elle n'a pas d'accès internet » + aucun outil web** : deux
  causes distinctes. (a) Les outils `search_web`/`fetch_url` d'Open WebUI ne sont
  pas attachés à l'assistant par défaut (à activer dans Espace de travail →
  Outils) ; (b) le endpoint `/process/web/search` échouait dans mes tests.
- **Diagnostic « Something went wrong »** : un **ancien serveur de fumée
  (09:39) resté vivant** servait encore l'API avec le code pré-patch (mon
  `fuser -k` échoue silencieusement sous proot : le mapping socket→PID casse).
  Les deux processus écrivaient dans le même log — d'où les traces « anciennes »
  (message sans le nom du moteur, n° de ligne décalés). Nettoyage par PID
  explicite. **Le code neuf fonctionne** : `POST /process/web/search` →
  vrais résultats via `embedded-searxng` (futura-sciences, frandroid…).
  → Durcissements : P9b (le message d'erreur porte désormais le moteur lu),
    alias `embeded-searxng` accepté dans le dispatch, et leçon consignée :
    **toujours tuer par PID, jamais par fuser/pkill sous proot**.
- **Reconnaissance vocale « no speech »** : deux correctifs cumulés —
  (a) `AndroidSpeech` relance silencieusement l'écoute sur NO_MATCH/TIMEOUT
  (3 essais max) avant de conclure ; (b) le shim JS remplace désormais le flux
  `getUserMedia` audio par un **flux silencieux** quand le STT est en mode « web »
  (le `MediaRecorder` de l'UI monopolisait le micro au détriment du
  SpeechRecognizer natif ; le blob enregistré est de toute façon ignoré dans ce
  mode). Mode STT distant : le flux réel est conservé.
- **Question utilisateur : outil Typst pour compiler du PDF** → voir décision D14.
- **⚠️ Violation d'isolation (D5) signalée par l'utilisateur** : `rustup-init`
  avait ajouté une ligne `. "$CARGO_HOME/env"` dans `~/.profile` (utilisateur :
  ligne commentée à la main), et un `~/.cargo` parasite s'était créé (00:04) —
  cache cargo de mon `pip download` manuel de `primp` lancé **sans** `CARGO_HOME`
  (build de dépendances de maturin). → **Nettoyage** : ligne supprimée de
  `~/.profile` (fichier restauré), `~/.cargo` supprimé, audit maison revérifié
  (rien d'autre modifié hors projet). → **Garde-fous** : `--no-modify-path`
  ajouté au rustup-init de `build-wheels.sh`, et `env.sh` exporte désormais
  `CARGO_HOME`/`RUSTUP_HOME` dans le projet. Règle rappelée : toute commande
  manuelle Rust/cargo/pip doit passer par `source scripts/env.sh` d'abord.
- **Outil Typst (D14) implémenté** : `typst-0.15.2` cross-buildé
  (`cp39-abi3-android_24_arm64_v8a`, 7e wheel), outil `compile_typst` ajouté à
  `tools/builtin.py` (P11) + registration dans `utils/tools.py` (P11a/P11b) :
  compile `.typ` → PDF, l'enregistre dans les fichiers de l'utilisateur
  (FileModel/Storage) et retourne un `file_id` affichable via `display_file`.
  20 opérations de préparation, syntaxe validée.

## 2026-11-07 — Session 6 (RAG : clarifications produit → architecture finale)

- **Clarifications utilisateur successives** (les deux font foi) :
  1. « le RAG est possible mais pas de moteur de RAG local ; un service tiers est
     possible » ;
  2. « la base de RAG peut être locale, seul le calcul d'embedding est distant,
     la plateforme ne le permet pas ».
  → **Architecture retenue (D15)** : embeddings **obligatoirement distants**
    (API openai/ollama/azure — configurables dans Admin → Documents) +
    **base vectorielle LOCALE** embarquée.
- **Décision D15 : `LocalVectorDB`** — nouveau backend maison
  (`retrieval/vector/dbs/local.py`) : **SQLite + numpy**, force brute vectorisée
  (exacte, confortable jusqu'à ~10⁵ fragments), score cosinus ramené dans [0,1]
  (convention chroma), filtres `$eq`/`$in` via `metadata_matches_filter` amont.
  `VECTOR_DB=local` par défaut (P1/P2/P3 mis à jour), `VECTOR_DB=none` = off.
  Zéro nouvelle dépendance native. **Tests unitaires verts** (search, filtres,
  query/get, upsert, delete, reset) + création de la base au démarrage ✔.
- **Clients de bases distantes retirés** (qdrant/elasticsearch/opensearch/
  weaviate) : inutiles avec la base locale, et sources de blocages Android
  (qdrant-client 1.13+ exige numpy≥2.1 — plafond 1.26.2 ; 1.12.1 exige
  `grpcio-tools` introuvable ; weaviate tire protobuf). Le code amont reste
  compatible si on les réactive plus tard.
- **Mécanisme `data/openwebui.env`** (android_main) : variables `KEY=VALUE`
  chargées au démarrage (override possible sans rebuild) — utile pour
  `VECTOR_DB`, `RAG_*`, etc.

## 2026-11-07 — Session 7 (documentation Typst + reproductibilité + git)

- **`docs/maintenance.typ` / `.pdf`** (18 p.) : guide de maintenance complet —
  architecture, portage (actions effectuées, cross-build, pièges), ajouts,
  patchs P1-P11, **procédures de mise à jour d'Open WebUI et des composants**,
  build, configuration appareil, dépannage, isolation. Thème `ilm 2.1.0` +
  helpers canoniques + diagrammes `merman` ; cache de paquets Typst ancré dans
  le projet (isolation). Format de date corrigé (JJ/MM/AAAA, `date-format`).
- **Décision D16 : reproductibilité totale** — `scripts/setup-env.sh` reconstruit
  l'environnement complet à partir du dépôt seul (10 étapes idempotentes :
  Python 3.12, venv 3.13, JDK, SDK, Gradle, NDK, Rust `--no-modify-path`, qemu +
  sysroot, sources vendor avec pins, wheels cross-buildés) + `--check` (audit)
  et `--build`. Doc associée `docs/environnement.typ` / `.pdf` (9 p.).
  Vérifié : audit 14/14 OK sur l'environnement courant.
- **Dépôt git** : import initial complet — sources, scripts, docs, wheels natifs,
  wrappers de compilation (`tools/ndk-cc`, `tools/wrappers` avec `libunwind.a`),
  APK non versionné (rebuildable ; `git add -f` possible) ; SDK/JDK/NDK/Rust/
  qemu/caches exclus car **reconstruits par `setup-env.sh`**.

## 2026-11-07 — Session 8 (outils internet de l'assistant)

- **Retour appareil** : l'inventaire d'outils de l'assistant (DeepSeek) contient
  `compile_typst` ✔ (outil Typst opérationnel sur l'appareil) mais **aucun outil
  internet** (`search_web`/`fetch_url` absents). Diagnostic : le filtre
  `features.get('web_search')` dans `get_builtin_tools` est le **seul sans défaut
  True** — un modèle dont les métadonnées ne déclarent pas la capacité est
  évalué falsy et perd les outils web, alors que `web.search.enable` est actif.
- **Décision D17 / patch P12** : `features.get('web_search', True)` — les outils
  internet sont exposés dès que la recherche web est activée globalement (et la
  permission utilisateur satisfaite). Un refus *explicite* par le modèle reste
  respecté. `search_web` utilise le moteur `embedded-searxng` ; `fetch_url` est
  l'équivalent « webfetch » (lecture de page) — aucun nouvel outil à ajouter.
- Smoke OK, rebuild APK, commit.
- **Règle ajoutée aux règles de travail (AGENTS.md)** : la *documentation Typst
  doit être toujours maintenue* — tout changement du projet y est répercuté,
  suivi de la recompilation des PDF ; c'est un livrable au même titre que l'APK.
  Appliquée immédiatement : `docs/maintenance.typ` complété avec P12.

## 2026-11-07 — Session 9 (performance de démarrage)

- **Retour utilisateur** : « le démarrage est maintenant très long », puis
  « ça bloque sur démarrage du serveur Open WebUI » — et « avant tes dernières
  modifications le temps était correct » → régression introduite par les
  dernières livraisons, pas par le code amont.
- **Mesures** (import de `open_webui.main` profilé avec `-X importtime`, sur le
  CPU de l'appareil) : **35,5 s** à l'import ; centres de coût : `env` 2,2 s,
  `ldap3` 1,7 s, `boto3` 1,4 s, `black` 0,9 s, `mcp_types` ~0,9 s. + contention
  CPU : SearXNG importait **en parallèle** du démarrage d'Open WebUI.
  + le frontend embarqué (248 Mo) alourdissait l'extraction à chaque MAJ.
- **Correctifs** :
  - P13 : frontend allégé de **169 Mo** (source maps, `pyodide/`, `wasm/` —
    ML navigateur interdit par la règle « pas de calcul local »). 248 → 85 Mo ;
  - P14 : imports différés (`ldap3` dans les fonctions LDAP, `black` dans
    `format_code`, `MCPClient` dans sa branche) : import **35,5 → 32,1 s** ;
  - `android_main` : `_warm_up_then_searxng` démarre SearXNG **après** la
    réponse de `/health` (fin de contention) ;
  - `MainActivity` + `android_main._set_status` : l'écran de chargement affiche
    l'étape réelle (`data/startup-status.txt`) — diagnostic intégré.
- **Résultat mesuré** : `/health` en **29 s** (vs ~35 s + contention avant),
  SearXNG se réchauffe en arrière-plan, APK attendu ≈ 130 Mo.
- **Suite (retour appareil)** : blocage persistant sur « Démarrage du serveur
  Open WebUI… ». Cause racine : le frontend (85 Mo, des milliers de fichiers)
  vit dans le paquet Python → **extraction Chaquopy pendant l'import du
  serveur**, invisible et sans retour.
- **Décision D18 / patch P15** : le frontend sort des assets Python
  (`src-assets/frontend/` = *assets Android*) — `MainActivity` l'extrait
  **une fois par versionCode** dans `filesDir/frontend` (avec message
  « Préparation de l'interface »), `FRONTEND_BUILD_DIR` y pointe.
  Compléments : compteur de secondes sur l'écran de démarrage, **erreurs
  d'import écrites dans `startup-status.txt`** (un blocage devient lisible),
  retries portés à 15 min, et premier lancement documenté.
- **Résultat** : import serveur **35,5 s → 11 s** mesuré, `src/open_webui`
  264 Mo → 9,9 Mo, APK en cours de build (assets compressés).
- **Suite (demande utilisateur)** : « je voudrais une barre de progression du
  démarrage avec commentaire et message d'erreur au cas où ».
  → **Écran de démarrage complet** : `ProgressBar` horizontale (0-100),
    pourcentage **réel** pendant l'extraction des assets (fichiers comptés puis
    copiés avec mise à jour tous les 100), étapes Python transmises au format
    `PCT|message` via `data/startup-status.txt` (45 % démarrage serveur,
    85 % recherche web, 100 % prêt), commentaires d'étape + compteur de
    secondes, et **zone d'erreur rouge** (`Erreur au démarrage : …`) dès qu'une
    étape échoue — un blocage devient visible et lisible, jamais silencieux.
    Reprises : retry porté à 15 min, échec d'extraction signalé lui aussi.
- **Retour appareil (la barre d'erreur fonctionne)** : « erreur import
  migration/env.py » affichée en rouge à l'écran de démarrage.
  → **Cause** : Chaquopy compile les `.py` en `.pyc` et **retire les sources**
    de l'APK ; or Alembic *charge* `migrations/env.py` et `versions/*.py` depuis
    le disque (`load_python_file`). Les smoke tests hôte ne le voyaient pas
    (sources présentes).
  → **Correctif P16** : `open_webui/migrations` et `migrations/versions` marqués
    paquets (`__init__.py`) + `extractPackages` dans `build.gradle` — Chaquopy
    conserve alors les `.py` pour ces paquets. Symptôme ajouté au
    dépannage de `maintenance.pdf`.
- **Retour appareil** : « dlopen failed `_uuid_utils.abi3.so` ».
  → **Cause** (prouvée par `readelf`/`nm`) : les wheels **abi3** (PyO3) ne lient
    PAS `libpython` — 95 symboles `Py*` indéfinis, aucune `DT_NEEDED` sur
    libpython → dlopen impossible sur Android (sur desktop, les symboles se
    résolvent à l'exécution). `pydantic_core` (non-abi3) liait libpython et
    chargeait bien. `typst` (abi3 aussi) était concerné au même titre.
  → **Correctif** : `build-wheels.sh` génère un **`PYO3_CONFIG_FILE`** avec
    `suppress_build_script_link_lines=false` (mécanisme officiel PyO3) +
    `CARGO_TARGET_..._RUSTFLAGS` en renfort. Les deux wheels ont été
    rebâtis : `readelf -d` confirme `NEEDED libpython3.13.so` ✅.
    Plan B documenté : `patchelf --add-needed` (installé dans le venv hôte).
    Vérification systématique ajoutée au dépannage (`readelf | grep NEEDED`).
- **Suite : « toujours la même erreur »** après le build précédent.
  → **Cause** (prouvée) : la tâche pip de Chaquopy ne suit que le *fichier*
    de requirements — un wheel **reconstruit sous le même nom/version**
    n'est jamais réinstallé. Les tâches Python étaient `UP-TO-DATE` et l'APK
    contenait l'ancien `_uuid_utils.abi3.so` (sans libpython). 
  → **Correctif** : `build.sh` supprime désormais `app/build/python`,
    `app/build/generated` et `intermediates/assets` avant chaque build
    (réinstallation pip + régénération des assets forcées), et le `.so`
    empaqueté est vérifié par `readelf` avant livraison.

## Décisions cumulées (suite)

| # | Décision | Motif |
|---|----------|-------|
| D1 | Sources Open WebUI via `git clone` (pas le wheel PyPI) | hôte Python 3.13 incompatible avec `Requires-Python <3.13` |
| D2 | Installer Python 3.12 (buildPython Chaquopy) | open-webui `>=3.11,<3.13` |
| D3 | Chaquopy 17.x, ABI arm64-v8a seul | voir AGENTS.md §Décisions techniques |
| D4 | Suppression RAG = stub `open_webui.retrieval` no-RAG + retrait des dépendances lourdes | demande explicite : « enlevant juste le RAG » |
| D5 | **Isolation totale** : tout sous `openwebui-android/` (SDK, Gradle, Python 3.12, caches, venv), aucune installation globale | contrainte utilisateur : ne pas polluer l'environnement |
| D6 | Version cible : **Open WebUI 0.13.0** (wheel PyPI, frontend déjà compilé dedans) | évite un build npm ; `requirements-slim.txt` officiel comme base |
| D7 | Cible Android : **Python 3.13** + Chaquopy 17.2 ; `pydantic-core`/`jiter` cross-buildés (maturin + NDK + Python Maven) | wheels repo cp313 dispo ; cap `<3.13` d'open-webui dû à pydub/audioop, neutralisé (P5) |
| D8 | Cross-compilation Rust : **clang/lld hôte (Termux, lecture seule) + sysroot du NDK** via wrappers `tools/ndk-cc/` | NDK officiel = binaires x86_64 inécutables sur aarch64 |
| D9 | Outils Android x86_64 (aapt2, zipalign) exécutés via **qemu-user-static** + mini-sysroot (`tools/qemu/`), wrappers branchés par `aapt2FromMavenOverride` | idem : build-tools/maven = x86_64 |
| D10 | **JDK Temurin 21 portable** dans `tools/jdk/` (`JAVA_HOME` dans les scripts) | le JDK système est un JRE sans `javac` |
| D11 | Dictée native via shim `SpeechRecognition` → `SpeechRecognizer` Android + arbitrage micro (flux silencieux en mode web) | STT local inembarquable ; « no speech » causé par le conflit MediaRecorder/reconnaissance |
| D12 | SearXNG embarqué (commit `a30b2d4749`, avant `curl_cffi` amont ; wheels Android existants non encore intégrés), provider `embedded-searxng` | demande utilisateur ; seul `msgspec` à cross-builder à ce stade |
| D13 | Purge auto du cache WebView à chaque `versionCode` | fini les UI périmées après mise à jour |
| D14 | **Outil Typst** : `typst-py` (compilateur Typst en lib Rust, maturin) cross-buildé + outil Open WebUI `compile_typst` (`.typ` → PDF) via un patch `tools/builtin.py` — **RÉVOQUÉE en P196 (2026-12-02)** : retrait complet du compilateur embarqué et des paquets `@preview` (décision utilisateur, APK allégé) | demande utilisateur ; pipeline Rust déjà rodé (msgspec) |
| D15 | **RAG final** : embeddings distants (API) + `LocalVectorDB` (SQLite + numpy, force brute) en stockage local — `VECTOR_DB=local` par défaut | plateforme = pas de calcul d'embedding local ; la base vectorielle peut être locale ; clients distants (qdrant…) retirés (blocages numpy/grpcio-tools/protobuf) |
| D16 | **Reproductibilité** : `scripts/setup-env.sh` (+ `docs/environnement.pdf`) reconstruit l'environnement complet depuis le dépôt git seul ; ne versionner que sources/scripts/docs/wheels/wrappers | reprendre le projet sur machine neuve sans doc perdue ni environnement fantôme |

## 2026-11-07 — Leçon majeure : serveurs zombies et tests faussés (incidents #7-#8)

**Ce qui s'est passé** : lors du diagnostic « écran blanc après la barre 100 % », toute une
série de tests (404 sur `/_app/**.js`, traces invisibles, fichiers introuvables) ont fait
croire à un bug de `SPAStaticFiles`. Vraie cause : `fuser`/`pkill` ne marchent pas sous proot
et les motifs `ps aux | grep '[.]venv313/bin/python'` se tuaient parfois eux-mêmes → **des
serveurs périmés restaient vivants sur 8080** et répondaient aux tests avec l'ancien code.
L'appareil Android, lui, tournait avec le code courant.

**Règles de test désormais obligatoires** :
1. Tuer par PID avec motif insécable : `pgrep -f 'venv313/bin/pyth[o]n'` (classe de
   caractères : ne matche pas la commande de kill elle-même) ; jamais `pkill`/`fuser`.
2. Vérifier l'extinction : `pgrep -f "$PAT" | wc -l` doit valoir 0.
3. Un seul serveur par test ; attendre `/health` en boucle (3 s, ~40 s de démarrage) avant
   tout test — jamais de `sleep` fixe trop court.
4. Ne jamais inférer un bug applicatif d'un test sans identité de serveur confirmée.

**Validé sur serveur propre** : `/_app/immutable/entry/start.BHzHmkW5.js` → 200
(`text/javascript`), `/assets/welcome.mp4` → 200, `/favicon.png` → 200. Le service du
frontend est sain ; l'écran blanc est un phénomène propre à la WebView de l'appareil.

**Correctifs embarqués (v14)** pour le rendre visible et le résoudre :
- `MainActivity` : `onReceivedError` + `checkLogs()` → toute erreur de chargement ou console
  JS s'affiche dans un écran de diagnostic au lieu d'un blanc.
- Barre de progression temps réel (estimation 90 × 3 s) : ne reste plus figée.
- P15 : premier lancement migre les données créées dans la mauvaise arborescence.
- P16 : purge des services/pids orphelins et `System.exit` en `onDestroy` (sécurité).

## 2026-11-07 — Recherche web absente de l'inventaire d'outils (v15)

**Symptôme** : l'UI fonctionne (v14 OK) mais le modèle déclare n'avoir aucun outil de
recherche web ; `search_web`/`fetch_url` absents de la liste function-calling.

**Cause** : `ENABLE_WEB_SEARCH` défaut à `'False'` en amont → la clé `web.search.enable`
est éteinte, ce qui coupe `get_builtin_tools` (outils) *et* `chat_web_search_handler`
(pipeline du chat, middleware ligne 2412). P12 n'avait débloqué qu'une des cinq
conditions du gate ; les autres (capacités modèle, permissions) défautent à `True`.

**Correctif (android_main, v15)** : `os.environ.setdefault('ENABLE_WEB_SEARCH', 'true')`
+ `_force_config_value(data_dir, 'web.search.enable', True)` (migration des DB existantes
où la clé est stockée à `false`). Effet de bord assumé : une désactivation manuelle dans
l'admin est réactivée au redémarrage — la recherche web est une fonctionnalité centrale.

**Validé hôte** : `get_builtin_tools` avec un modèle sans métadonnées (cas DeepSeek via
API) retourne 31 outils dont `search_web` et `fetch_url`.

## 2026-11-07 — Recherche web : toujours absente après v15 (v16, P18)

**Symptôme** : malgré `web.search.enable=true` (v15), le modèle déclare toujours
n'avoir aucun outil web.

**Cause** : deux autres filtres du gate de `get_builtin_tools` valent *false explicite* :
- `model.info.meta.capabilities.web_search` et `builtinTools.web_search` — l'UI
  *Admin → Modèles* écrit ces valeurs dans la fiche modèle, souvent à `false` pour
  les API tierces (DeepSeek) ;
- `features.web_search` — le frontend envoie `false` dans la requête de chat quand
  le globe n'est pas actionné. P12 ne traitait que la clé *absente* (`.get(..., True)`).

**Correctif P18** (`utils/tools.py` via `prepare_src.py`) : gate réduit à
`web.search.enable` + permission utilisateur — `search_web`/`fetch_url` sont exposés
sans condition de modèle ni de toggle. Rationale : la recherche web est une
fonctionnalité centrale de l'app ; c'est au modèle de décider d'appeler l'outil.
Le pipeline automatique (globe) reste conditionné au toggle (comportement amont).

**Validé hôte** : scénario hostile (`capabilities.web_search=false`,
`builtinTools.web_search=false`, `features={web_search: false}`) → 31 outils,
`search_web` et `fetch_url` présents.

## 2026-11-07 — Publication GitHub (FredSources/Openwebui_Android)

- Dépôt public `git@github.com:FredSources/Openwebui_Android.git`, clé RSA 4096
  dans `~/.ssh/id_rsa` (publique ajoutée au compte GitHub par l'utilisateur).
- **Purge de l'historique** : les APK (`dist/`, ~148 Mo × 6 versions) étaient
  committés en force — GitHub refuse > 100 Mo/fichier. `git filter-branch
  --index-filter 'git rm -r --cached --ignore-unmatch dist'` + gc :
  dépôt 1,6 Go → 93 Mo. Convention changée : l'APK n'est *jamais* versionné
  (il est rebuildable par `build.sh`) — docs/environnement.typ à jour.

## 2026-11-07 — CI/CD GitHub Actions + correction de nommage

**Nommage** : le projet était décrit « sans RAG » (README, AGENTS.md) — faux depuis
D15 : le RAG est actif avec `LocalVectorDB` (vecteurs locaux SQLite+numpy) et des
**embeddings distants par API** (la plateforme interdit le calcul d'embedding local).
Corrigé : « APK autonome avec RAG » dans README, diagramme AGENTS.md, PATCHES.md.

**CI/CD** (`.github/workflows/build-apk.yml`) : build debug + release
**uniquement au push d'un tag `v*`** (souhait utilisateur — pas de build à chaque
commit), Release GitHub avec les APK attachés :
- runner x86_64 : la surcharge aapt2/qemu est retirée (`sed` sur gradle.properties)
  et `build.sh`/`env.sh` acceptent un JDK système si `tools/jdk` (aarch64) est absent ;
- `.venv313` recréé avec CPython 3.13 (chemin attendu par `buildPython`) ;
- SearXNG cloné au commit figé ; wheels Rust déjà committés ;
- `build.sh` accepte plusieurs tâches Gradle (debug+release, même versionCode) ;
- versionCode CI = 10000 + run number ; signature release via secrets GitHub
  (`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`), repli
  clé debug si absents.

**Keystore release** : générée dans `~/.openwebui-release/` (PKCS12, RSA 4096,
alias `openwebui-release`, 10 000 jours) — **hors du dépôt**, `chmod 600`, avec
`CREDENTIALS.txt` (mots de passe + procédure de sauvegarde). Empreinte certificat
SHA-256 `7F:A2:58:45:…:66:DC:34:E4`. À injecter en secrets GitHub pour la CI.

## 2026-11-07 — Version 1.0.0 (tag v1.0.0)

`versionName` passé à `1.0.0` (build.gradle). Tag `v1.0.0` poussé : première
exécution de la CI « build sur tag » → Release GitHub avec APK debug + release.
Les secrets de signature (`KEYSTORE_*`) n'étant pas encore posés, l'APK release
est signé avec la clé debug (re-signable dès que les secrets sont injectés).

## 2026-11-07 — CI : échec v1.0.0 diagnostiqué et corrigé

**Échec du premier build tag `v1.0.0`** : `prepare_src.py` exigeait
`vendor/unpacked/open_webui` (wheel amont) — or `vendor/` n'est pas versionné et
aucun script ne le reconstruisait en CI (`fetch_src.sh` était référencé mais
n'existait pas). Correctifs :
- `scripts/fetch_src.sh` créé (télécharge le wheel `open-webui==0.13.0` depuis
  PyPI et l'extrait dans `vendor/unpacked/`) ;
- workflow : étape « Sources Open WebUI amont » ajoutée ;
- `build.sh` : création de `.tmp`/`.pip-cache` absents d'un checkout neuf.

**Signature cohérente dès la 1.0.0** : les secrets `KEYSTORE_*` sont injectés AVANT
le re-tag, pour que la première release publique sorte déjà signée avec la clé de
release définitive (jamais la clé debug) — sinon Android refuserait les mises à jour
ultérieures (signature différente).

**Résultat** : la run `v1.0.0` aboutit (4 min 39 s) après un second correctif —
`fetch_src.sh` doit passer `--ignore-requires-python` (le wheel amont porte
`Requires-Python <3.13`, cap pydub/audioop de D7). Release `v1.0.0` publiée avec
`app-debug.apk` + `app-release.apk`, ce dernier signé avec la clé de release
(branche keystore prise, sans repli debug).

## 2026-11-07 — APK renommés `OpenWebUI_Android-<version>-<variante>.apk`

`build.sh` nomme désormais les livrables de façon explicite
(`OpenWebUI_Android-1.0.0-release.apk`) au lieu de `app-release.apk` — build local
et CI identiques ; vérification CI ajustée. La release `v1.0.0` est re-publée
(mêmes sources taggées, nommage explicite) — personne n'avait encore téléchargé.

## 2026-11-07 — v1.0.1 : isolation stricte de l'espace applicatif

Demande utilisateur : vérifier que TOUS les fichiers sont écrits dans
`/data/data/org.openwebui.android`. Audit : Java utilisait déjà `getFilesDir()`,
mais Python dépendait d'un `HOME` implicite (Chaquopy) et `TMPDIR`/caches n'étaient
pas garantis. Correctif : `MainActivity` passe `getFilesDir()` à `start_server` ;
`_prepare_env` force `HOME`, `TMPDIR`, `XDG_CACHE_HOME` dans l'espace privé
(`<files>/data`, `<files>/tmp`, `<files>/cache`) — validé par test. Documenté dans
`docs/maintenance.typ` (table des fichiers).

À suivre : le bug de démarrage de l'appli signalé par l'utilisateur (le serveur de
test masquait le vrai démarrage) reste à observer sur v1.0.1 — l'écran d'erreur
affiche désormais la cause exacte.

## 2026-11-07 — v1.0.2 : LE bug de l'écran figé — dossier `_app/` supprimé du packaging

**Symptôme réel** (capturé en direct par sondage réseau, l'appli partage le réseau
avec Termux) : serveur OK (`/health`, `/api/config`, index.html → 200) mais **tout
`/_app/**` en 404** → les JS de l'UI ne chargent pas → écran de chargement « oi »
figé. Le serveur de test masquait le bug (il servait le frontend depuis le disque).

**Cause racine (P20)** : le motif `ignoreAssetsPattern` PAR DÉFAUT d'Android
(AAPT/AGP) contient `<dir>_*` — tout *dossier* d'assets dont le nom commence par
`_` est **supprimé silencieusement** du packaging. Le frontend SvelteKit stocke
tous ses `.js` dans `_app/` → les 927 fichiers disparaissaient de l'APK (vérifié :
l'APK v1.0.1 contient 3880 fichiers frontend, zéro `_app/`). Les *fichiers* à
underscore (`_bz2.so`) survivent — d'où la subtilité.

**Correctif** : `androidResources { ignoreAssetsPattern }` personnalisé dans
`build.gradle`, identique au défaut SANS `<dir>_*`. Validé : les 927 fichiers
sont de retour dans les assets fusionnés. **Garde-fou CI** : l'étape de vérification
compte les `assets/frontend/_app/` dans l'APK et rejette tout APK < 500 fichiers.

Leçons : (1) vérifier le CONTENU de l'APK livré, pas seulement son build ;
(2) tester avec l'environnement réel de l'appli, jamais un serveur parallèle.

## 2026-11-07 — v1.0.3 : check complet de l'UI → 4 correctifs

Check utilisateur des outils dans l'appli (v1.0.2) : 4 pannes, 4 causes, 4 fixes —

1. **compile_typst** « os error 2 » : `typst.compile(str)` interprète la chaîne
   comme un CHEMIN de fichier (preuve hôte : identique). Fix : `source` passe en
   **octets** (une ligne de texte compile), `file_path` passe par son **vrai
   chemin** (contexte `#include`/images relatifs) — les deux cas demandés.
2. **search_web** (8888 injoignable) : `markdown_it` importe `linkify_it` au
   chargement — module **absent de l'APK** → le thread SearXNG meurt silencieusement.
   Fix : `linkify-it-py` ajouté à requirements-min (débusqué par test à import
   bloqué sur le code exact de l'APK).
3. **Fuseau horaire** « No time zone found with key UTC » (et worker des
   automatisations) : Android n'a pas `/usr/share/zoneinfo`. Fix : `tzdata`
   (base IANA embarquée) ajouté à requirements-min.
4. **execute_code** « loadPyodide is not defined » : Pyodide a été retiré du
   frontend (P13) — l'outil ne peut pas marcher. Fix : `code_interpreter.enable`
   forcé à false (outil masqué, réactivable en admin).

**Embeddings** : testé le relay LLM de l'utilisateur (`/embeddings` → 404) :
pas d'API d'embedding disponible. Options documentées : Ollama sur le PC
(`nomic-embed-text` via OLLAMA_BASE_URL) ou toute API compatible OpenAI
(Admin → Documents). Les outils sémantiques (query_knowledge_*, add_memory)
restent en erreur propre tant qu'aucune n'est configurée.

## 2026-11-07 — v1.0.4 : re-test complet (40 outils) → 4 causes profondes

Re-test utilisateur sans réutiliser les résultats : 24 OK, 2 dégradés, 12 en panne
regroupés en 6 causes. Corrections —

1. **compile_typst** « 'FilesTable' object has no attribute 'insert' » : l'outil
   appelait `Files.insert(...)` — l'API réelle est `Files.insert_new_file(user_id,
   FileForm(...))`. Corrigé (le compilateur, lui, fonctionnait déjà).
2. **grep_knowledge_files / grep_skill_files** « module 're' has no attribute
   'Options' » : `knowledge_fs` utilise l'API `re2.Options` (google-re2, natif
   absent) avec repli `import re as re2` — `re` n'a pas `Options`. Fix : shim
   `src/re2.py` (Options/compile/error sur `re`, littéral + case-insensitive
   testés).
3. **Automatisations** « Error during worker process initialization » : la source
   est `anyio.to_process.run_sync` (sous-processus impossible sur Android) dans
   `utils/recurrence.py`. Fix P21 : `to_thread.run_sync`.
4. **search_web** toujours injoignable malgré linkify-it-py : la trace du thread
   SearXNG était perdue. Maintenant écrite dans `data_dir/searxng.log` (P22) et
   **annexée au message d'erreur de search_web** — le prochain test porte la
   cause exacte. + `extractPackages "searx"` (settings.yml/locales/static sur
   disque, par sécurité).

Embeddings : le relay de l'utilisateur ne sert pas /embeddings (404) — attendons
l'URL + le modèle configurés côté appareil pour corriger (soupçon : nom de modèle).

## 2026-11-08 — v1.0.5 : Pyodide restauré (execute_code) + fix mémoire

**execute_code** : l'utilisateur veut l'exécution Python (analyse CSV/Excel/PDF,
calculs, graphiques). P23 restaure `pyodide/` (61 Mo : cœur + paquets) dans les
assets frontend — parti de `pyodide.worker` qui charge le runtime depuis
`/pyodide/` (local ; le CDN jsdelivr ne sert qu'aux paquets). Contrepartie
explicite de P13, la règle « pas de calcul local » ne vise que les embeddings
(D15). `code_interpreter.enable` est réactivé (env + force config) — la
désactivation de v1.0.3 n'avait de toute façon jamais remplacé la valeur `true`
déjà en base (le helper ne force que les valeurs falsy).

**add_memory / update_memory** « 'dict' object has no attribute 'id' » : notre
`LocalVectorDB._write` consommait `item.id` (attributs) alors que le pipeline
mémoire passe des **dicts bruts** — normalisation dict→VectorItem à l'entrée.
Validé hôte : dicts + modèles acceptés, query OK.

Reste ouvert : msgspec (recherche web) lie `libc.so.6`/`libm.so.6` (glibc) au
lieu du bionic — le wrapper ndk-cc est correct isolément, la commande de lien
réelle de setuptools reste à profiler (logging wrapper en place).

## 2026-11-08 — Renumérotation 1.0.N → 0.0.N + v0.0.6 (recherche web réparée)

**Renumérotation** (souhait utilisateur : le projet est en étape pré-stable) :
toutes les versions `1.0.N` deviennent `0.0.N`. Tags `v0.0.0`–`v0.0.5` recréés
aux **mêmes commits**, releases renommées via l'API GitHub (APK intacts,
Actions désactivés pendant l'opération pour éviter des rebuilds), anciens tags
`v1.0.N` supprimés. Les APK historiques gardent leur `versionName` interne
(1.0.N) ; à partir de v0.0.6, `versionName` suit la numérotation 0.0.N.

**Recherche web (msgspec) — cause racine et fix définitif** : la commande de lien
de setuptools révélait `-L/usr/lib/aarch64-linux-gnu` injecté par le sysconfig
de l'Python HÔTE → `-lm` résolvait sur la glibc (`libm.so.6`) au lieu du bionic
du sysroot NDK. Les builds maturin échappaient au piège (d'où « msgspec seul
cassé »). Fix : les wrappers `ndk-cc` filtrent les `-L/usr/lib*` et `-L/lib*`
hôtes. Vérifié `readelf -d` : `libm.so`, `libc.so`, `libdl.so` (bionic) — SearXNG
peut enfin importer msgspec sur l'appareil.

## 2026-11-08 — v0.0.7 : la VRAIE cause de la mort de SearXNG (git absent)

La trace P22 (annexée à l'erreur de search_web) a livré la cause exacte :
`searx/version.py` exécute `git show …` au chargement — **`git` n'existe pas sur
Android** → `FileNotFoundError` → le thread SearXNG meurt avant d'ouvrir le
port 8888. Les tests hôtes passaient car `git` y est présent (divergence
hôte/appareil) — ni msgspec, ni les dépendances.

Corrections (P24) :
- `searx/version_frozen.py` généré (mécanisme amont prévu pour les builds sans
  git) — les appels `git` sont court-circuités ;
- garde-fou P24b : les `except` de `version.py` élargis à `OSError` (dégradation
  propre si le module figé manque).

Validé avec `PATH=/nonexistent` (condition appareil) : `searx.version` charge la
version figée. À suivre : résidu cosmétique `_core…-gnu.so` dans le wheel msgspec
(jamais chargé sur Android) à nettoyer lors d'un prochain rebuild de wheels.

## 2026-11-08 — Confidentialité + jeu de test RAG neutre

**Règle utilisateur** : ne jamais commiter de donnée personnelle (IP même
locale, identifiants, chemins). Un fichier de test contenait l'IP LAN de
l'appareil — supprimé avant tout commit ; historique git vérifié propre.
Règle ajoutée à AGENTS.md (section Confidentialité) + balayage `grep` avant
tout commit de livrable.

**Jeu de test RAG** (`output/2026-11-08/jeu-test-rag/`) : 3 documents neutres
(cycle de l'eau, imprimerie, nutrition) + 10 questions calibrées (réponse
attendue + source) + 3 requêtes hors sujet pour calibrer le seuil de pertinence.
Zéro information liée à l'utilisateur ou au système.

**Releases** : l'utilisateur a lui-même nettoyé les releases problématiques —
seule v0.0.7 subsiste (mystère des « releases disparues » résolu : pas de bug
GitHub). La note de v0.0.7 inclut désormais la version Typst embarquée (ajoutée
aussi automatiquement aux futures releases).

## 2026-11-08 — v0.0.8 : notes réparées (pycrdt réel) + gestionnaire de fichiers

**Notes — « Tab is not connected. Reconnect before leaving this tab. »** :
l'éditeur collaboratif attend que la synchro CRDT soit `synced` avant tout
`flush()` ; notre stub `pycrdt` (accumulation d'octets sans fusion) ne
synchronise jamais avec le vrai Yjs client → erreur + blocage de l'UI
(reconnexion obligatoire). Fix : **pycrdt 0.14.8 réel cross-buildé** (wheel
Rust #8, yrs — même pipeline que msgspec/typst ; `readelf` = bionic ✓), le
stub n'est plus écrit. Piège corrigé au passage : le stub périmé survivait
dans `src/` (pas de rmtree) et aurait masqué le module natif — `write_stubs`
le supprime désormais.

**Gestionnaire de fichiers (P26)** : le Workspace 0.13 n'a aucune section
« Fichiers » (routes : models/tools/knowledge/skills/prompts uniquement) — ni
les PDF générés ni les téléversements n'étaient consultables. Ajout :
- route `/fm` : page HTML autonome (auth session) listant les fichiers avec
  liens de téléchargement `/api/v1/files/{id}/content` + pagination ;
- bouton flottant « Fichiers » injecté dans `index.html` (découvrable partout,
  sans chirurgie sur le JS minifié).

Validé hôte : serveur neuf, marqueur bouton présent, `/fm` → 401 (protégé).

## 2026-11-08 — v0.0.9 : correctif urgent — le .so de pycrdt mal nommé

« No module named pycrdt » au démarrage de v0.0.8 : maturin nomme le natif
`_pycrdt.cpython-313-aarch64-android-android.so`, alors que l'import Android
cherche `_pycrdt.cpython-313-aarch64-linux-android.so` (SOABI de Chaquopy —
le même piège de suffixe que msgspec, en plus subtil : le wheel était
correctement *installé*, seul le nom du `.so` ne correspondait à aucun suffixe
d'import). Fix : `scripts/fix-pycrdt-suffix.py` renomme le `.so` dans le wheel
(et met à jour le RECORD) ; branché dans `build-wheels.sh` pour tout rebuild.

## 2026-11-08 — v0.0.10 : vrai navigateur de fichiers + téléchargements WebView

**Navigation de fichiers (P27)** : le bouton 📂 ouvre désormais un vrai
navigateur : dossiers par type (Tous/PDF/Images/Documents/Autres), recherche
par nom, tri par date, aperçu intégré (`/fm/preview` : image, PDF, texte),
téléchargement et **suppression**. Robustesse : champs `meta`/dates tolérants
(types hétérogènes selon les fichiers — cause probable du « internal error »
de v0.0.9) et toute erreur rendue **lisible dans la page** (traceback affiché).
Validé hôte sur serveur neuf : upload → liste → aperçu ✓.

**Téléchargements dans les chats** : la WebView Android **ne gère aucun
téléchargement** par défaut — ajout d'un `DownloadListener` (DownloadManager +
cookie de session pour les URL authentifiées `/api/v1/files/…/content`), les
fichiers arrivent dans Téléchargements avec notification.

## Points ouverts

- Version Open WebUI cible à figer (release stable recommandée).
- Paquets pip natifs indisponibles dans l'index Chaquopy → à inventorier dès la
  Phase 1 (risque principal du projet).
- `javac` absent du PATH : vérifier que le JDK 21 est complet (`-jdk` pas `-jre`).

## 2026-11-08 — v0.0.11 : compile_typst libéré + retour navigateur

**compile_typst disparu de l'inventaire** : l'outil était enregistré *dans le
bloc `create_tool`/`workspace.tools`* (création d'outils) — il héritait donc de
ses permissions et pouvait disparaître (hypothèse utilisateur : lié à une
autorisation — exact, celle de création d'outils). Fix P28 : enregistrement
*indépendant et inconditionnel* (outil documentaire).

**Navigateur de fichiers** : bouton de retour « ← Open WebUI » fixe et visible
sur toutes les pages /fm (et aperçu).

**Conversations conservées à la mise à jour** : comportement normal — une mise
à jour Android conserve les données de l'appli ; seul « Effacer les données »
(Réglages → Apps) ou une désinstallation-suppression remet à zéro.

## 2026-11-08 — v0.0.12 : tailles du navigateur corrigées (cause racine FileMeta)

« La taille du fichier est fausse » dans /fm : la colonne montrait « — » et la
valeur brute était ambiguë (virgule de milliers à la française). Cause racine
découverte : l'API renvoie `meta` sous forme d'objet **`FileMeta`** (modèle
Pydantic : name/content_type/size), pas d'un dict — l'ancien `meta.get(...)`
levait une AttributeError (**= le « internal error » de v0.0.9**) et mon
`isinstance(meta, dict)` vidait les champs (taille, type). Fix : accès unifié
`_fm_get()` (dict ou objet) + affichage **humain français** (« 7,6 Ko ») prenant
la taille réelle du fichier sur disque en priorité, « — » si inconnue.
Validé hôte : 7 638 o affiché « 7,6 Ko », colonne Type rétablie.

## 2026-11-08 — v0.0.13 : contrôle automatique de la chaîne APK (check_apk.py)

Demande utilisateur : vérifier en fin de build que l'APK contient bien ce qui
est attendu. `scripts/check_apk.py` (exécuté en CI avant publication, rejet du
build si échec) contrôle les PIEGES RENCONTRES en production :
- modules pip critiques présents (typst, pycrdt, msgspec, pydantic_core…) ;
- code applicatif présent (open_webui, searx + settings.yml + version_frozen,
  shims tiktoken/re2, stub pycrdt absent) ;
- noms de `.so` importables (SOABI Android ou .abi3) — piège pycrdt ;
- liaison bionic des natifs (aucun libc.so.6 = glibc) — piège msgspec ;
- frontend complet (`_app/` ≥ 500, index + bouton /fm, pyodide) ;
- route /fm présente dans le code embarqué (recherche dans les .pyc) ;
- taille d'APK plausible.

Premier passage du contrôle sur la v0.0.11 : il a déniché le `.so` résiduel
`_core…-gnu.so` de msgspec (lié à la glibc !) — retiré du wheel par le nettoyeur
étendu (`fix-pycrdt-suffix.py` strip désormais tout `.so` parasite). Le message
d'erreur de `compile_typst` est aussi devenu auto-diagnostiquant (python, HOME,
sys.path) pour trancher le « No module named 'typst' » restant côté appareil.

## 2026-11-08 — v0.0.14 : le problème de FICHIERS réglé + check_patches.py

**Racine du problème de fichiers** : le prompt système promet au modèle d'écrire
dans `/mnt/uploads/` (« l'utilisateur pourra télécharger depuis le navigateur de
fichiers ») — chemin Docker qui n'existe pas sur Android. Conséquences : outils
en échec, fichiers invisibles au navigateur, tailles fausses. Correctifs (P30) :
- alias `/mnt/uploads/` → dossier uploads réel (Storage.get_file + display_file) ;
- le navigateur liste désormais AUSSI les **fichiers orphelins** (écrits hors
  base par les outils/skills) avec téléchargement `/fm/raw` et suppression ;
- tailles justes (taille réelle du disque en priorité) ;
- display_file oriente vers view_note pour les notes (au lieu de « File not found »).

**check_patches.py** (demande utilisateur) : vérifie l'application réelle des
patchs P1–P30 dans le code généré (motifs, placement de compile_typst hors des
blocs de permission, shims, SearXNG, frontend, build.gradle, syntaxe de tous les
.py, typos courantes) — exécuté en fin de prepare_src : un build s'arrête si un
patch est mal appliqué.

**Évolution des fichiers de diagnostic — justification** (règle ajoutée à
AGENTS.md) : `check_patches.py` a été calibré 3 fois à sa création, pour des
faux positifs avérés : (1) le frontend est déplacé par P15 → contrôle dans
src-assets/ ; (2) `<dir>_*` apparaît dans un commentaire → contrôle de la ligne
d'affectation uniquement ; (3) P5 cible `routers/audio/__init__.py` (et non
`audio/__init__.py`). Le `_os2.sub` (os au lieu de re) trouvé par la page
d'erreur auto-diagnostiquante est aussi ajouté à la liste des typos proscrites.

## 2026-11-08 — v0.0.15 : données visibles dans Android/data + purge au démarrage

**Demande utilisateur** : les fichiers doivent être dans
`/sdcard/Android/data/org.openwebui.android/` (comme les autres applis) et les
anciens fichiers sont à effacer au démarrage.

- Les données (base, uploads, frontend, statuts) migrent vers l'espace EXTERNE
  de l'app (`getExternalFilesDir`) — visible et effaçable depuis un gestionnaire
  de fichiers, donc consultable par l'utilisateur (l'espace interne
  `/data/data/…` est invisible par conception Android).
- **Purge au démarrage** des anciens fichiers de la mémoire interne (data/,
  frontend/, marqueurs) : efface les restes de versions antérieures — et la
  configuration « fantôme » restaurée par la sauvegarde Android, que
  l'utilisateur ne parvenait pas à supprimer. Ne touche pas au runtime Chaquopy.
- Manifeste : `allowBackup=false`, `fullBackupContent=false`,
  `dataExtractionRules` (aucun transfert), `hasFragileUserData=true` (Android
  propose de conserver les données à la désinstallation) — la persistance
  invisible est désormais impossible par conception.
- Tailles du navigateur : calcul robuste (max disque / métadonnées / contenu en
  base) — un 0 n'apparaît plus si une source connaît la vraie taille.

## 2026-11-08 — v0.0.16 : téléchargements blob + panneau de maintenance

**Téléchargements blob** (demande utilisateur) : les exports de l'interface
(export de base de données, etc.) passent par des URL `blob:` que le
DownloadManager refuse. Pont JavaScript ajouté dans la WebView : le blob est lu
en JS, transmis en base64 au bridge `AndroidDownload`, puis écrit dans
Téléchargements avec notification. Les URL http/https gardent le DownloadManager.

**Panneau de maintenance** (📂 → ⚙ Maintenance) : chemin exact des données,
taille de la base, sauvegarde `webui.db`, et bouton *Tout effacer* — la
réinitialisation (`data/reset-requested`) efface toutes les données au prochain
démarrage. La page explique aussi la persistance : la configuration ne provient
jamais de l'APK (vérifié : aucune base dans le paquet) — elle « survit » par la
sauvegarde Android (désactivée depuis v0.0.15) ou parce qu'une mise à jour
conserve les données ; l'effacement interne donne le contrôle total.

**check_patches en action** : le gardien a bloqué la génération sur une erreur
de syntaxe du code injecté (guillemets imbriqués dans un onsubmit) — preuve
en direct de son utilité.

## 2026-11-08 — v0.0.17 : cohérence index/fichiers + outils de suppression

Audit 48 outils (37 OK, 5 en échec) — cause racine de l'incohérence
`query_knowledge_files` vs `view_knowledge_file` : **ma route `/fm/delete`
supprimait la ligne en base sans purger l'index vectoriel** (l'API officielle
le fait : `ASYNC_VECTOR_DB_CLIENT.delete(file-<id>)`) → chunks orphelins citant
des fichiers disparus. Correctifs :

- P31 : `/fm/delete` purge aussi l'index vectoriel ; bouton *Nettoyer l'index
  des documents disparus* dans ⚙ Maintenance (`/fm/fix-index`) — soigne les
  orphelins déjà accumulés (l'état de l'appareil utilisateur).
- P29 : outils `delete_note`, `delete_skill`, `delete_tool` (aucun n'existait :
  toute sonde d'écriture était définitive — demande utilisateur).
- compile_typst : diagnostic enrichi (paquet typst présent sur chaque chemin ?
  espace disque libre ?) — pour trancher « module absent » vs « extraction
  ratée » sur l'appareil.

Incident de méthode : une découpe automatisée a tronqué `prepare_src.py`
(1074 lignes perdues) — restauré par `git checkout` + ré-application des ajouts
non committés. Leçons : toujours un commit avant manipulation lourde, et
préférer l'édition ciblée aux découpages regex.

Rappel de l'audit : execute_code fonctionne (Python 3.14, /mnt/uploads OK) ;
restent à traiter : compile_typst (infra), search_memories/search_knowledge_files
(sémantique), create_tool (méthodes non exposées).

## 2026-11-08 — v0.0.18 : version affichée dans l'app + leçon de diagnostic

« Config persistante » sur v0.0.17… mais le sondage par routes a prouvé que le
serveur qui répondait n'avait PAS les routes v0.0.17 (`POST /fm/fix-index` →
405) : le processus de l'appli n'avait pas été redémarré après la mise à jour
et servait l'ancien code. Leçon : la version *installée* ≠ version *en
exécution* — toujours forcer l'arrêt/relancer après mise à jour.

Correctif de diagnostic : le pied de page du navigateur 📂 affiche la
**version du code exécuté** (lue dans build.gradle à la génération), pour
distinguer instantanément les deux.

## 2026-11-08 — Bis du piège du zombie (et régulation)

La « config persistante » de l'utilisateur : mon serveur de test (smoke) tournait
**toujours sur 8080** — l'appli Android ne pouvait pas démarrer son propre
serveur, et toutes les interactions (utilisateur ET mes sondes) parlaient à la
base de test. D'où une config « indestructible » et des panneaux absents.
Régulation : `smoke.sh` sert désormais sur **8090** (règle AGENTS.md), et un
`pgrep` de vérification est exigé après chaque test.

## 2026-11-08 — v0.0.19 : téléchargement des blob réparé (« TypeError: Failed to fetch »)

Le pont de téléchargement fetchait l'URL `blob:` — échec systématique (le blob
n'est pas fetchable depuis le contexte natif). Correctif P32 : monkey-patch de
`URL.createObjectURL` dans `index.html` — l'objet Blob est capturé
(`window.__dlBlob`) et transmis **directement** en base64 au pont natif, sans
aucun fetch. Le fetch sur l'URL blob n'est plus qu'un repli.

## 2026-11-08 — v0.0.20 : honnêteté des outils fetch_url / execute_code (audit DeepSeek)

Audit externe (52 outils) : « un seul outil est réellement problématique
(fetch_url), un second est fragile (execute_code) ». Confirmé au code :

- fetch_url ne recevait AUCUN statut HTTP de `get_content_from_url` → un 404
  renvoyait la page d'accueil ou du vide **sans erreur**, un 302 renvoyait le
  corps de la redirection, une page anti-bot « Just a moment... » passait pour
  du contenu. P33 : sonde HTTP préalable `_probe_fetch_url` — statut réel,
  redirections suivies saut par saut **avec ré-validation SSRF** (validate_url
  à chaque hop), échec réseau/HTTP renvoyé en erreur JSON avec `status_code` +
  chaîne de redirections, en-tête `[HTTP xxx — url]` sur tout contenu,
  détection des interstitiels anti-bot (Cloudflare & co).
- execute_code renvoyait `'status': 'success'` **codé en dur**, même quand une
  exception restait dans stderr → l'agent croyait à une réussite. P34 :
  `status: error` dès que stderr est non vide (inclut « session disconnected »).
- Mesures locales (venv313) : 404 → statut 404 ; /redirect/2 → 2 sauts suivis →
  200 final avec chaîne ; page normale → 200. ✓

Reste à traiter (suite audit) : display_file (recherche du fichier écrit par le
bac à sable hors UPLOAD_DIR, message d'erreur trompeur), query_knowledge_bases
([] alors que search_knowledge_bases trouve), search_memories (requête vide →
[] au lieu d'énumérer), ask_user (doit rester seul dans l'appel — à documenter).

## 2026-11-08 — v0.0.21 : notifications natives (le réglage ne pouvait pas s'activer)

Cause : le bouton « Notifications » du frontend fait
`"Notification" in window ? await Notification.requestPermission() : "denied"`
— or l'API web Notification **n'existe pas dans une WebView Android** → le
tombait toujours sur `denied` → « Response notifications cannot be activ… ».

Correctif P35 :
- pont natif `AndroidNotify` (permissionState / requestPermission / show) →
  vraies notifications Android (canal « openwebui », BigTextStyle, icône
  vectorielle dédiée `ic_notification.xml`, tap → ouvre l'appli) ;
- shim `window.Notification` injecté dans `index.html` (P35) : le frontend croit
  manipuler l'API web standard, tout passe par le pont natif ;
- permission POST_NOTIFICATIONS : déjà demandée au démarrage
  (`requestAppPermissions`) ; le retour du dialogue système résout la promesse
  JS `Notification.requestPermission()` (via `window.__notifPermResolve`) —
  refus définitif → `denied` honnête + toast vers les réglages.

Note : `minifyEnabled false` → aucun risque de strip des @JavascriptInterface.

## 2026-11-08 — v0.0.22 : « no attribute get_collections » sur le nettoyage d'index

Le bouton ⚙ « Nettoyer l'index des documents disparus » levait AttributeError.
Cause : la route /fm/fix-index (P31) appelait
`ASYNC_VECTOR_DB_CLIENT.get_collections()` — méthode qui n'existait **ni** sur
le wrapper async **ni** sur LocalVectorDB (elle n'appartient à aucune interface
VectorDBBase : seuls les backends qdrant l'ont en interne).

Correctif P36 :
- `LocalVectorDB.get_collections()` implémenté (SELECT DISTINCT collection) —
  la base locale sait désormais s'énumérer ;
- route corrigée : énumération via le client **synchrone** (`ASYNC_VECTOR_DB_CLIENT.sync`,
  propriété) avec `hasattr` + repli → message « Index non inspectable » si le
  backend ne l'implémente pas ; index vide = « Aucune orphelin » (pas d'erreur).
- Test fonctionnel local : insertion 2 collections → liste correcte → suppression
  → liste mise à jour. ✓

Leçon de méthode : ma route P31 avait été testée par sonde HTTP (400/405) mais
jamais **exécutée** — un appel à une méthode inexistante ne se voit pas dans un
test de présence de route. Toute nouvelle route de maintenance doit être
*exécutée* au moins une fois (serveur de test sur 8090).

## 2026-11-08 — v0.0.23 : /fm à l'identique visuelle d'Open WebUI (P37)

Demande utilisateur : retirer le bouton « retour assistant » (doublon avec la
navigation Open WebUI/Android) et aligner le visuel du navigateur de fichiers.

- P37 : refonte `_FM_STYLE` — police Inter (pile officielle Open WebUI),
  palettes exactes du frontend (#fff/#000 clair, #171717/#eee sombre,
  noir pur oled-dark), thème lu dans localStorage["theme"] comme Open WebUI
  (dark/light/oled-dark + prefers-color-scheme en repli), coins arrondis,
  table survol, boutons secondaires, en-têtes de colonnes discrets.
- Boutons supprimés : pilule flottante « ← Open WebUI », liens « ← assistant »
  (page d'erreur + barre du navigateur), bouton « Voir » (×2) — le nom du
  fichier est déjà le lien vers l'aperçu ; il restait Télécharger + Suppr.
- Version conservée en pied de page discret (outil de diagnostic v0.0.18).

## 2026-11-08 — v0.0.24 : Pyodide pandas/sympy + comportements outils corrigés (P38–P40)

Contexte : l'appli de l'utilisateur tourne sur 8080 (tests maintenus sur 8090,
règle respectée — aucun contact avec l'instance utilisateur).

- P38 — bac à sable Pyodide : le worker ne préinstallait que micropip ;
  numpy/pandas/sympy (wheels déjà embarqués + pyodide-lock.json offline,
  364 paquets) n'étaient disponibles que via la détection regex d'import.
  Ils sont désormais chargés au boot : `packages:["micropip","numpy","pandas","sympy"]`.
- P39a — search_memories (« corriger le comportement », choix utilisateur) :
  la recherche de contenu cassait en français. Exécuté avant/après :
  | requête | avant | après |
  |---|---|---|
  | « sonde d'audit » (apostrophe droite) vs contenu « Sonde d'audit » | [] | [1] |
  | « sonde audit » (mots séparés) | [] | [1] |
  | apostrophe typographique | [1] | [1] |
  | requête vide (parcours) | [1,2] | [1,2] (inchangé) |
  | hors sujet | [] | [] (pas de faux positif) |
  Normalisation apostrophes/quotes + casefold + tous les mots requis.
- P39b — query_knowledge_bases : l'index sémantique des bases n'est rempli
  qu'à la création/édition ; toute base créée pendant la panne d'embeddings
  (audit passes 1-2) restait invisible. Auto-réparation : les bases accessibles
  non indexées sont réindexées (embed_knowledge_base_metadata) avant la
  recherche — la description de l'outil (sémantique sur nom+description)
  devient enfin vraie.
- P40 — FAB retour vers Open WebUI sur TOUTES les pages /fm : jumeau du bouton
  📂 du SPA (même style, icône 💬), navigable depuis chaque page.

Justification de l'évolution de scripts/check_patches.py (règle diagnostic) :
contrôle ÉTENDU aux patchs P31/P33/P36/P38/P39 (aucun affaiblissement). Le
contrôle P38 cible la destination FINALE du frontend (src-assets/ après le
déplacement P15) avec repli sur le chemin pré-déplacement — leçon : vérifier
les chemins APRÈS la chaîne complète de génération.

## 2026-11-08 — v0.0.25 : contrat /mnt/uploads tenu (P41) + audit 22:20 (P42, P43)

Audit 22:20 (3 anomalies + demande de vérification du mapping /mnt/uploads).
Tests menés sur ports de test uniquement (8090/8091/8092) ; instance utilisateur
sur 8080 jamais touchée (sondage lecture-seule) ; tout le banc a été tué après
usage (0 survivant vérifié).

- Mapping /mnt/uploads VÉRIFIÉ : dataHome = getExternalFilesDir() →
  files/ ; DATA_DIR = files/data ; UPLOAD_DIR = files/data/uploads — exactement
  le chemin attendu. Mais le /mnt/uploads de Pyodide vivait dans l'IndexedDB du
  navigateur : les fichiers écrits n'atteignaient JAMAIS ce dossier. P41
  (contrat du prompt système « écrivez dans /mnt/uploads pour les retrouver
  dans le navigateur ») : le worker renvoie les fichiers produits → le frontend
  les transmet → execute_code les enregistre dans UPLOAD_DIR (dédup par taille)
  et les signale au modèle. Test E2E chromium : fichier écrit dans /mnt/uploads
  renvoyé (rapport-test.txt, 35 o) ✓. Entrées déjà présentes ignorées.

- Anomalie 1 (paquets scientifiques) : PROUVÉE comme couverte par P38
  (v0.0.24). Matrice exécutée dans chromium réel avec les octets STRICTEMENT
  identiques à ceux servis par l'appareil (worker appareil == worker local,
  wheels servies en 200, lock 200) :
  | chemin | test | résultat |
  |---|---|---|
  | boot (P38, sans packages dans le message) | import numpy/pandas/sympy | numpy=2.4.3 pandas=3.0.2 sympy=1.14.0 ✓ |
  | message (regex → micropip) | import scipy/matplotlib | scipy=1.18.0 matplotlib=3.10.8 ✓ |
  L'audit a dû être tourné sur l'état antérieur à P38 — à retester sur v0.0.25
  après force-stop.

- Anomalie 2 (rappel mémoire irrégulier) — P43 : recherche à deux paliers
  (tous les mots → au moins la moitié). Testé : « préférence de présentation
  des rapports » → trouvé (avant : []) ; « rapports de diagnostic avec
  tableaux » → trouvé ; hors sujet → [] (pas de faux positif).

- Anomalie 3 (\n littéraux) — P42 : write_note et replace_note_content
  convertissent les \n/\t littéraux en vrais sauts, UNIQUEMENT si le texte ne
  contient aucun saut réel (jamais de mélange contenu/échappements). Testé.

Justification de l'évolution de scripts/check_patches.py (règle diagnostic) :
contrôle ÉTENDU aux chaînes P41 (worker→frontend→execute_code, 3 maillons dont
2 à nom haché → glob) et P42 (marqueurs write_note/replace_note_content) —
aucun affaiblissement.

## 2026-11-08 — v0.0.26 : cause racine de la régression Pyodide (P44/P44b) + rrule (P45)

Audit 22:59 : 4 corrections confirmées, 2 anomalies restantes. Investigation
poussée sur la régression scientifique (qui résistait à la preuve chromium) :

CAUSE RACINE (P44) — `ENABLE_PYODIDE_FILE_PERSISTENCE` vaut `false` par défaut
(env.py amont) : le SPA choisit alors l'exécuteur IFRAME (`class ap`) et non le
WORKER (`hp`). Or TOUTES mes corrections Pyodide (P38 boot, P41a remontée de
fichiers) vivaient dans le worker — l'iframe ne chargeait que `micropip` au
boot et ne comptait que sur la détection regex littérale d'imports. Mes tests
chromium validaient le worker — la bonne voie — mais l'appareil ne la prenait
pas. Fix : `ENABLE_PYODIDE_FILE_PERSISTENCE=true` dans android_main
(_prepare_env) → le worker sert désormais, avec boot numpy/pandas/sympy,
persistance IDBFS de /mnt/uploads et remontée des fichiers (P41).
P44b (filet) : le boot de l'iframe embarque aussi numpy/pandas/sympy.

Anomalie N°2 (rrule) — P45 : la cause est la docstring d'OUTIL elle-même, qui
montre « DTSTART:...\nRRULE:... » avec \n littéral ; les LLM la copient telle
quelle et le parseur RRULE refuse (« Unknown string format »). Normalisation
inconditionnelle dans create_automation/update_automation (un \n littéral n'a
aucun sens en RRULE). Testé : « DTSTART:20250101T090000\nRRULE:FREQ=DAILY »
littéral → vraie ligne ✓.

Justification de l'évolution de scripts/check_patches.py (règle diagnostic) :
contrôle ÉTENDU (P44 activation de la voie worker, P44b boot iframe, P45 rrule)
— aucun affaiblissement. Leçon méthodologique : une preuve sur banc doit
reproduire le SÉLECTEUR de chemin de l'appareil (flag/feature), pas seulement
le composant cible.

## 2026-11-08 — v0.0.27 : paquets Pyodide à la demande, insensibles au style d'import (P46)

Rapport utilisateur : numpy/pandas/sympy OK (le boot P38 tourne enfin — la
voie worker est bien active), mais matplotlib/scipy/sklearn/PIL/bs4/requests/
lxml/docx/pptx/openpyxl/seaborn absents. Cause : l'installation à la demande
reposait sur la détection regex d'IMPORTS LITTÉRAUX côté frontend ; un code
qui teste par boucle ou importlib ne déclenche rien — et l'audit testait
précisément ainsi (matrice « disponibles = exactement le boot »).

- P46a : `_pyodide_packages(code)` côté SERVEUR — détection par simple
  PRÉSENCE du nom de module dans le code (import littéral, boucle, importlib,
  chaîne). Testé : littéral → [matplotlib, scipy] ; boucle/importlib →
  [beautifulsoup4, matplotlib, pillow, scikit-learn] ; rien → [].
- P46b–e : la liste est transmise dans le message et fusionnée avec la détection
  regex frontend (filet de sécurité double).
- P46f : le prompt système du bac à sable documente la liste RÉELLE des
  bibliothèques embarquées (et signale l'absence volontaire de pymupdf,
  statsmodels, plotly — pas de wheels dans l'APK).

Justification de l'évolution de scripts/check_patches.py : contrôle ÉTENDU
(P46a backend, P46c transit frontend) — aucun affaiblissement.

## 2026-11-08 — v0.0.28 : statsmodels et pymupdf embarqués (P47)

Question utilisateur : « pourquoi les wheels ne sont pas embarqués ? » → la
sélection des 53 wheels est celle de l'amont (APK léger) ; le lock Pyodide en
connaît 364, le reste suppose un CDN à l'exécution (impossible hors ligne).
MAIS statsmodels et pymupdf existent en wasm dans la distribution :

- téléchargés depuis le CDN officiel (pyodide v314.0.3), sha256 CONFORMES au
  pyodide-lock.json de l'APK (vérifié) : pymupdf 17,5 Mo, statsmodels 8,1 Mo ;
- stockés dans vendor/wheels-extra/ (règle D5 : tout dans le projet) puis copiés
  dans pyodide/ à chaque génération (P47) — installables hors ligne via la
  détection P46 (fitz → pymupdf, statsmodels → statsmodels) ;
- prompt du bac à sable mis à jour : pymupdf/statsmodels disponibles ;
  plotly/pypdf/pdfplumber INEXISTANTS pour ce runtime wasm (pas dans le lock).

Justification de l'évolution de scripts/check_apk.py (règle diagnostic) :
contrôle ÉTENDU — les wheels statsmodels/pymupdf doivent figurer dans l'APK
(aucun affaiblissement). Gain : extraction/lecture PDF native (pymupdf) et
régressions/stats (statsmodels) dans execute_code.

## 2026-11-08 — v0.0.28 (suite) : build bloqué par check_apk — wheels non versionnés

Le build CI a échoué à « Vérification de la chaîne APK » (check_apk, contrôle
P47 ajouté) : les wheels statsmodels/pymupdf étaient absents de l'artefact.
Cause : `vendor/wheels-extra/` est couvert par la règle `.gitignore:/vendor/`
— les wheels n'avaient jamais été committés, la CI les cherchait en vain et
P47 sautait silencieusement.

Correctif : wheels déplacés vers `wheels-extra/` (racine, VERSIONNÉS comme les
53 wheels amont de src-assets/frontend/pyodide/) ; patch_extra_wheels lit ce
dossier. Le contrôle check_apk a donc fait son travail : un garde-fou qui
échoue est un garde-fou qui fonctionne.

## 2026-11-08 — v0.0.29 : rapport 22:59 traité en 5 points (P48–P52)

1. Deux magasins de fichiers (P51) : compile_typst écrit dans le dossier
   uploads, le bac à sable vivait dans son IndexedDB — deux espaces disjoints.
   Les uploads (8 Mo/fichier, 24 Mo total) sont injectés dans /mnt/uploads
   avant chaque exécution ; la remontée P41 fait le chemin inverse. Un seul
   espace de fichiers désormais.

2. Réseau incohérent (P52) : socket.create_connection mentait (« ouvert »)
   alors que le HTTP sortant est soumis à CORS. Les sockets wasm échouent
   désormais proprement (OSError explicite) et un flag `network_available`
   (vraie sonde HTTP, mémoire entre exécutions) documente la réalité.

3. search_knowledge_files (P48) : le matching était un ILIKE SQL brut —
   « rapport vulnerabilites » ne trouvait jamais « rapport-vulnerabilites.json ».
   Normalisation espace/tiret/underscore + tous les jetons requis + recherche
   du nom de la base. TESTÉ de bout en bout sur la base de test (5 cas) :
   espace ✓, ordre inversé ✓, underscore ✓, json ✓, hors sujet → [] ✓.

4. Noyau non récupérable (P49) : un OOM/kill condamnait toute la session
   (5 tentatives en échec). Le worker réinitialise son init en cas d'échec
   (L.catch → L=null) et le frontend remplace le worker mort sur erreur fatale
   (onerror OU stderr mémoire/RuntimeError/disconnected) — la conversation
   survit à un dépassement de mémoire.

5. tiktoken (P50) : retiré de la liste (tables BPE non embarquées → tentative
   de téléchargement réseau). Le prompt documente la liste RÉELLE + le
   comportement réseau.

Note sécurité (règle confidentialité) : un fichier contenant une clé a été
trouvé dans /mnt/uploads de l'appareil — suppression faite et clé révoquée
côté Albert/etalab (le seul geste efficace, correctement effectué). Rien de
tout cela n'a touché le dépôt. Rappel : P51 rend les uploads VISIBLES dans le
bac à sable — ne jamais y déposer de secrets.

Justification de l'évolution de scripts/check_patches.py : contrôle ÉTENDU
(P48/P51/P52 backend, P49a worker) — aucun affaiblissement.

## 2026-11-08 — v0.0.30 : rapport outils/execute_code traité (P53–P61)

- P53 : statsmodels « absent » → sa dépendance patsy n'était pas embarquée
  (statsmodels dépend de numpy/scipy/pandas/patsy/packaging ; seule patsy
  manquait). Wheel officielle récupérée (sha256 conforme au lock) dans
  wheels-extra/.

- P54 (sévérité haute) : query/search_knowledge_bases ne cherchaient que le
  nom/description — une KB mal nommée était invisible. Fallback par le
  CONTENU des fichiers (nom + contenu, moteur normalisé P48/P55) quand la
  recherche nominative reste muette. TESTÉ : « securite ia open source » et
  « systemes embarques » trouvent par le contenu ; hors sujet → [].

- P55 : search_knowledge_files cherchait par nom alors que son nom promet le
  plein texte (« test » → 0 malgré 97 occurrences). Le contenu est désormais
  cherché (include_content) avec le moteur normalisé, dans les 3 chemins
  d'appel. TESTÉ (3 cas, base de test).

- P57 : write_note enregistre la lecture de la page créée — le workflow
  « créer puis ajuster » ne subit plus le garde-fou read_required.

- P58/P59 : list_tools (vérifie créations/suppressions de tools) et
  delete_file (efface uploads/fichiers de chat/KB avec purge de l'index).
  Les artefacts de test du rapport deviennent supprimables par l'utilisateur.

- P60 : le prompt du bac à sable documente la réalité réseau (CORS — un
  ConnectionError ne signifie pas qu'un site est mort) et la règle de
  redondance fetch_url ↔ requests (egress différents).

- P61 : fetch_url comprime les lignes vides (pages brutes noyées dans du vide).

Reste ouvert (prochain tour) : A3 seuil de pertinence de query_knowledge_files
(scores permissifs), invocation des tools créés dans la même session.

Justification scripts/check_patches.py et check_apk.py : contrôles ÉTENDUS
(P53–P59) — aucun affaiblissement.

## 2026-11-09 — v0.0.31 : correctif des 3 RÉGRESSIONS de v0.0.30 (bloquant)

Audit 01:04 : execute_code, list_tools et list_knowledge_bases étaient
inutilisables — les trois bugs sont de la v0.0.30. Causes racines :

1. execute_code — `None + liste` : mon P51 additionnait les fichiers du
   message à _uploads_pour_sable() ; quand `__metadata__['files']` existe
   mais vaut None, `.get('files', [])` renvoie None → TypeError avant même le
   bac à sable. Corrigé en `(.get('files') or [])`. TESTÉ avec files=None.

2. list_tools — `Tools.get_tools()` est ASYNC : il manquait un `await`
   (coroutine non itérable). Corrigé. TESTÉ : la liste remonte avec les
   fonctions exposées.

3. list_knowledge_bases — « name 'query' is not defined » : le fallback P54a
   visait search_knowledge_bases, mais la queue de list_knowledge_bases est
   IDENTIQUE et replace_once frappe la PREMIÈRE occurrence → le fallback a été
   injecté dans le mauvais outil (crash) et l'outil cible n'a jamais été corrigé
   (d'où le défaut de découverte « persistant » de l'audit). Corrigé par
   remplacement CIBLÉ dans la fonction (découpe par signatures). TESTÉ
   en appelant réellement search_knowledge_bases : « securite ia open source »
   trouve la KB par son contenu (source: content) ✓ ; list_knowledge_bases
   propre ✓.

LEÇON (consignée) : un replace_once sur un motif dupliqué entre outils frappe
en silence la première occurrence. Règle ajoutée : pour les motifs partagés,
cibler par découpe de fonction, et le gardien check_p54_ciblage() vérifie le
positionnement exact (présent dans la bonne fonction, absent de l'autre).

Note : la recommandation de renommer la KB « Test » avec une description
métier est côté utilisateur (les outils cherchent désormais le contenu, mais
un nom explicite reste le meilleur levier de découverte).

## 2026-11-09 — v0.0.32 : « Génération en cours… » qui ne s'arrête jamais

Rapport utilisateur : pendant un audit multi-outils parallèles, la génération
restait suspendue indéfiniment. Cause : execute_code attend le bac à sable via
un appel d'événement SANS DÉLAI — si le noyau ne répond jamais (session
perdue, événement ignoré, démarrage interminable), l'outil ne rend jamais la
main et toute la conversation reste suspendue.

- P65 : délai garanti côté serveur — `asyncio.wait_for(..., timeout=200)` sur
  l'appel d'événement d'execute_code ; passé ce délai, l'outil REND une erreur
  explicite (« Délai dépassé (200 s)… le noyau se relance ») et la génération
  reprend. Aucun outil ne peut plus suspendre une conversation indéfiniment.
- P66 : le délai frontend d'exécution passait de 60 s à 180 s — le premier
  démarrage charge numpy/pandas/sympy (wasm) et tuait les appels légitimes.

Rappel : ask_user bloque volontairement (borné par timeout_ms) — inchangé.
Justification check_patches : contrôle ÉTENDU (P65) — aucun affaiblissement.

## 2026-11-09 — v0.0.33 : audit de divergence — le drift divisé par 3

Directive utilisateur : rester proche de l'origine Open WebUI, ne modifier que
le nécessaire. Audit mesuré puis RÉDUCTION exécutée (phases 1+2) :

AVANT : 16 fichiers amont modifiés, +1248/-52 lignes (83 % concentrés dans
builtin.py +549 et main.py +491).
APRÈS : 16 fichiers, +427/-52 lignes — main.py retrouve +3 lignes (montage),
builtin.py descend à +215 (uniquement les corrections de COMPORTEMENT).

- Phase 1 : tout le bloc navigateur 📂/maintenance quitte main.py pour le
  module AJOUTÉ android_fm.py (register_fm(app), montage à 2 lignes).
- Phase 2 : tout le code AJOUTÉ quitte tools/builtin.py pour le module AJOUTÉ
  tools/android_tools.py (compile_typst, delete_*/list_tools, _probe_fetch_url,
  _pyodide_packages, _uploads_pour_sable, SANDBOX_NET_BOOTSTRAP) ; builtin.py
  importe ces symboles (ré-export : les enregistrements utils/tools.py sont
  inchangés).

Classification maintenue : portage Android / exigences produit / corrections
de contrats (trace des audits) — rien de superflu détecté ; le problème était
la DISPERSION dans l'amont, désormais corrigée.

VÉRIFIÉ avant livraison : compilation des 4 fichiers ; ré-export 10/10 ;
_pyodide_packages identique ; list_tools ✓ ; découverte KB par contenu ✓ ;
DÉMARRAGE RÉEL du serveur (health 200, /fm montée en 401, 0 traceback).
Incident détecté par ce test : les routes empruntaient Depends/Request/
get_verified_user au namespace de main.py — imports ajoutés au module.

Justification check_patches : marqueurs suivis vers android_fm.py/
android_tools.py + nouveau garde-fou P0 (import de montage dans builtin).

## 2026-11-09 — v0.0.34 : « les outils semblent bloqués » — trois bugs autour des await

Rapport utilisateur (audit systématique) : un lot d'outils reste en « Exécution
de… » sans fin. Indice de l'utilisateur : « peut-être autour d'un await ».
Investigation du diff vs amont — TROIS bugs trouvés :

1. P68 (LE blocage) : `search_searxng` interrogeait l'instance SearXNG
   embarquée via `session.get(...)` SANS TIMEOUT — quand ses moteurs traînent
   (Google/DDG lents ou bloqués), search_web attendait le défaut d'aiohttp
   (5 min) voire indéfiniment. Délai explicite : 30 s.

2. P69 (silencieux depuis P31) : `await Storage.delete_file(...)` sur une
   méthode SYNCHRONE → await None → TypeError AVALÉE par un except → la
   ligne en base était supprimée mais le FICHIER PHYSIQUE RESTAIT. Explique
   les fichiers résiduels signalés par les audits. Corrigé en
   `asyncio.to_thread(Storage.delete_file, ...)` (comme l'amont) dans
   delete_file ET /fm/delete. TESTÉ : suppression physique effective.

3. P69 bis (latent depuis le refactor v0.0.33) : android_tools.py utilisait
   `asyncio.to_thread` sans `import asyncio` — compile_typst aurait levé un
   NameError à l'appel (la compilation ne détecte pas les noms manquant).

Sur la remarque « v0.0.30 ne bloquait pas » : cette version-là crashait
instantanément sur execute_code (None+liste) — la ronde finissait vite, en
échec. Le blocage apparent date de la réparation du crash (le bac à sable
tourne pour de vrai) et du timeout SearXNG absent.

Garde-fous : P68/P69 dans check_patches + NOUVELLE règle générale — tout
module open_webui/ utilisant asyncio doit l'importer (leçon : un NameError
n'apparaît qu'à l'exécution ; il faut donc APPELER les outils, pas seulement
compiler).

## 2026-11-09 — v0.0.35 : execute_code ne « bloque » plus (P70/P71)

Confirmé par l'utilisateur : c'est execute_code qui traînait. Cause : le
PREMIER appel monte le runtime wasm (boot numpy/pandas/sympy) et paie les
transferts de fichiers — chaque appel d'un audit en subissait le prix.

- P70 (préchauffage) : le worker est créé et booté AU CHARGEMENT DE LA PAGE
  (message fs:sync qui déclenche l'init en tâche de fond). Au moment d'un
  execute_code, le bac à sable est déjà chaud.
- P71 (charges utiles) : le worker ne renvoie plus les fichiers d'ENTRÉE
  (déjà côté serveur — ils n'avaient rien à faire dans le message retour) et
  plafonne la remontée (8 Mo/fichier, 16 Mo total) ; l'injection des uploads
  n'envoie plus que les fichiers CITÉS dans le code + les petits (budget 2 Mo).
  TESTÉ : fichier cité ✓, petit non cité ✓, gros non cité exclu ✓.

Incident de méthode : mes éditions successives de check_patches avaient
coupé la liste CHECKS en deux (IndentationError) — réparé, et le garde-fou
valide désormais la syntaxe de son propre script à l'exécution.

## 2026-11-09 — v0.0.36 : hotfix « 500 au lancement » (régression v0.0.35)

La v0.0.35 affichait « 500 : Internal Server Error » au lancement — en fait la
page d'erreur du SPA quand le chunk racine ne se charge pas. Cause : mon
insertion P70 (préchauffage) était une IIFE NUE dans une liste de déclarations
`const` du bundle minifié → erreur de syntaxe JS → toute l'interface morte.

Correctifs :
- l'insertion devient un déclarateur valide (`__prewarm=(()=>{...})()`) ;
- NOUVEAU garde-fou permanent : check_js_syntax() — node --check sur tous les
  fichiers JS patchés (un chunk cassé est invisible à toute la chaîne Python) ;
- vérifié : syntaxe JS ✓✓, DÉMARRAGE RÉEL (health 200, SPA en 200, 0 traceback).

LEÇON MAJEURE (double) : (1) patcher du JS minifié exige une validation de
SYNTAXE JS — la présence du texte ne prouve rien ; (2) « compiler et checker »
ne remplace pas « DÉMARRER » — le smoke boot devient obligatoire avant chaque
livraison, comme les vrais appels d'outils.

## 2026-11-09 — v0.0.37 : audit 49 outils traité MÉTHODIQUEMENT (P73-P76)

Méthode imposée par l'utilisateur : cause prouvée → plan → validation de
chaque étape → intégration. Résultats :

- Toggle exécution/recherche : CONFIRMÉ fonctionnel par l'utilisateur
  (activé → outils visibles). P72 (exposition forcée) RÉVOQUÉE — le mécanisme
  amont est le comportement voulu. Validé dans les deux sens : OFF → absent,
  ON → présent.

- P73 (A2, prouvé par reproductibilité : `securite` → [] vs « sécurité ») :
  repli des diacritiques français (SQL + requête) dans les deux moteurs de
  recherche. Validé : `securite informatique` → trouvé.

- P74 (A3) : fetch_url extrait le CONTENU PRINCIPAL quand la page est balisée
  sémantiquement (<main>/<article>/[role=main]) — la nav n'est plus servie.
  Validé par test de `_document_from_html`. Seuil calibré à 50 car. (200
  rejetait les pages fines — trouvé par la validation, pas par la lecture).

- P75 (recommandation audit) : nouvel outil `list_files` — delete_file est
  enfin exploitable (les fichiers résiduels étaient invisibles sans
  identifiants). Bug trouvé en le testant : FileMeta n'est pas un dict
  (getattr, pas .get).

- P76 (A4) : create_tool documente que l'invocation exige l'ATTACHEMENT à la
  conversation (tool_ids envoyé par le client à chaque complétion) —
  comportement amont assumé, désormais explicite.

- Étape 6 (read_required) : validée — create → edit immédiat passe (P57).

Leçons de banc : (1) les harnais de test doivent créer un VRAI user et un
request avec .app/.state ; (2) un critère de test naïf (« 'read_required' in
réponse ») peut mordre sur un nom de champ — parser le JSON.

## 2026-11-09 — v0.0.38 : execute_code rapide — print('hello') en 10 ms (P77)

Critère utilisateur : « il fonctionnait sur des anciennes versions sans
preload et rapidement — print('hello') doit prendre 1 s max ». Donc un coût
était payé À CHAQUE APPEL. Relue de ma propre chaîne — trois coupables :

- P77a : P51 expédiait TOUS les petits uploads (budget 2 Mo) à chaque appel →
  transferts de mégaoctets. Désormais : seuls les fichiers CITÉS partent
  toujours + les très petits (≤ 64 Ko, budget 256 Ko) pour la découvrabilité.
- P77b : P41 renvoyait tout /mnt/uploads à chaque exécution (les fichiers
  persistés revenaient sans cesse). Désormais : instantané avant exécution,
  seuls les fichiers NOUVEAUX/MODIFIÉS remontent (fichiers d'entrée exclus).
- P77c : micropip ré-installait les paquets déjà chargés → filtre sur
  loadedPackages.

VALIDATION D'ACCEPTATION (chromium, vrai worker, préchauffé comme sur
l'appareil) : `x=2+2; print('hello'); x` →
{"result":4,"stdout":"hello\n","files":[]} en 10 ms. Le critère 1 s est tenu
avec 100× de marge (en host ; téléphone attendu 50-300 ms).

Incident de méthode : une ancre de patch avait été écrite avec la version
DÉJÀ patchée (la régénération ne voit que l'amont) — détecté par l'échec du
générateur, corrigé. Les pgrep/pkill de banc se tuent eux-mêmes si le motif
apparaît dans leur propre commande : les scripts de test sont renommés et
arrêtés par PID.

## 2026-11-09 — v0.0.39 : « execute ne s'arrête jamais » démonté (P82/P83) + /fm responsive et identité Open WebUI (P80/P81)

Le problème persistait sur le téléphone — donc pas un résidu local. Relue de
la chaîne avec cet indice : mon P49c (« récupération du noyau ») tuait le
worker sur TOUT stderr contenant RuntimeError — or les codes de test lèvent
des exceptions courantes → chaque erreur forçait un REDÉMARRAGE COMPLET du
runtime wasm (10-60 s sur téléphone). C'est exactement un « ça ne s'arrête
jamais ». En plus, la sonde réseau (P52) se payait au premier appel.

- P83 : on ne tue le worker que sur un vrai CRASH wasm (memory access/out of
  memory/unreachable…) et tout remplaçant est re-préchauffé. VALIDÉ :
  1er appel 8 ms → RuntimeError (worker vivant) → appel suivant 19 ms.
- P82 : le bootstrap réseau/socket s'exécute AU BOOT (préchauffage) — le
  prepend par appel devient un no-op.
- P80 : /fm responsive — media queries portrait/paysage/mobile/tablette.
  VALIDÉ VISUELLEMENT (captures 390x844, 844x390, 820x1180 lues).
- P81 : identité Open WebUI — boutons noirs/blancs (pas bleus), onglet actif
  gris, liens sombres soulignés au survol, suppression rouge discrète.

Note Typst : la chaîne de persistance est VALIDÉE (écriture disque ✓,
list_files ✓, display_file ✓) — le PDF vit dans files/data/uploads sous
<uuid>_<nom>.pdf, affiché <nom>.pdf dans 📂.

## 2026-11-09 — v0.0.40 : execute_code « Client session disconnected » — le réaper démasqué (P84)

Audit : 40 outils OK, mais execute_code hors service — toute tentative
(la plus triviale comprise) renvoie {"status":"error","stderr":"Client session
disconnected."}, sans traceback. L'audit situait la panne « depuis une session
de sous-agent » et demandait un rechargement de page.

CAUSE RACINE (trouvée dans socket/main.py) : le SESSION_POOL est nettoyé par
un RÉAPER après 120 s sans heartbeat (SESSION_POOL_TIMEOUT). Or les timers du
WebView se FIGENT en arrière-plan — exactement pendant un sous-agent long —
les heartbeat s'arrêtent, la session du navigateur est supprimée, et tout
appel d'événement (execute_code !) échoue avec « Client session disconnected »
jusqu'au rechargement. Le symptôme « un nouveau message ne suffit pas » colle.

- P84 : repli automatique — quand la session demandée est absente/expirée/
  synthétique (subagent:<chat>), on vise la session VIVANTE de l'utilisateur
  (même mécanisme que la reprise) et on réécrit l'identifiant porté par
  l'événement (exigé par le frontend). TESTÉ : session périmée → délivré à la
  session vivante → réponse reçue.

Réerves de l'audit actées : create_tool invocable seulement dans un chat
attaché (documenté en P76) ; timer auto-annulable (mécanisme voulu) ;
ask_user non testé (bloquant par nature).

## 2026-11-09 — v0.0.41 : « Délai dépassé » sur les appels lourds — le vrai trou : un ack manquant (P85/P86)

Test utilisateur : un execute_code lourd (numpy+pandas+matplotlib + graphe)
renvoyait « Délai dépassé (200 s) ». Investigation : le `disconnect` retire
bien les sessions du pool (vérifié) — donc le sid mort n'était pas en cause.
Le vrai trou : quand le frontend NE RÉPOND PAS (échec silencieux de Me —
worker qui refuse de se créer — ou événement écarté car conversation non
active dans l'onglet), `sio.call(..., timeout=None)` attend indéfiniment ;
seul mon plafond backend (200 s) bornait, d'où son message.

- P85 : le frontend acquitte TOUJOURS — succès, ou erreur explicite
  (« execute_code frontend: … » / « event dropped : conversation non active
  dans cet onglet »). Plus jamais d'attente muette.
- P86 : plafonds relevés pour le travail lourd (premier appel matplotlib
  = installation wasm) : frontend 180→300 s, backend 200→320 s. Les appels
  légers restent instantanés (8-19 ms mesurés).

Marqueur check_patches P65 mis à jour (200→320) — justifié ci-dessus.

## 2026-11-09 — v0.0.42 : noyau réparé + Paramètres/services dans /fm + bouton déplaçable (P87-P90)

P88 (« le noyau Python ne démarre pas ») : le bootstrap réseau (P82) exécutait
une sonde `urlopen` AU BOOT — le `timeout=3` d'urllib n'arrête pas un fetch
wasm : le boot RESTAIT SUSPENDU, donc plus jamais de noyau. La sonde passe
désormais en JS avec AbortSignal (borné 3 s) et injecte `network_available` ;
le bootstrap Python ne sonde plus rien. VALIDÉ : boot OK + premier appel 5-10 ms.

P87 (« timeout par défaut 2 min modifiable à l'appel ») : paramètre `timeout`
de execute_code (défaut 120 s, max 600, min 5). Leçon technique : un timer
INTERNÉ au worker ne peut pas se déclencher pendant une boucle Python serrée
(le thread est bloqué) — le chronomètre doit vivre dans le FRONTEND, qui peut
tuer le worker. VALIDÉ : `while True: pass` avec timeout=5 → arrêt à 5 s.

P89 (demande utilisateur) : onglet « ⚙ Paramètres » dans /fm — éditeur de
data/openwebui.env (KEY=VALUE) avec garde-fous (DATA_DIR/HOME interdits),
appliqué à chaque démarrage/redémarrage ; boutons de service ▶/⏸/↻ pour
Open WebUI et SearXNG passant par le PONT JAVA (fonctionnent même serveur
arrêté) ; « Redémarrer l'application » (AlarmManager + kill) qui réapplique
vraiment les variables (processus neuf).

P90 (demande utilisateur) : les boutons flottants (📂 SPA et 💬 /fm) sont
DÉPLAÇABLES au glisser-déposer (pointer events), position mémorisée dans
localStorage ; un clic reste un clic (seuil de 6 px).

Vérifié : gardien vert, compilation 4 modules, syntaxe JS (worker + chunk),
démarrage réel (health 200, /fm?folder=settings et POST /fm/settings en 401 =
routes montées), test noyau chromium (boot + latence + timeout 5 s).

## 2026-11-09 — v0.0.43 : l'onglet Paramètres passe au style Open WebUI (P91)

Demande utilisateur : « quelque chose de plus esthétique ». L'onglet n'était
qu'une textarea brute — il devient une vraie page de réglages :

- cartes arrondies par section (🤖 Modèles LLM, 📚 Recherche & RAG,
  🔒 Sécurité & préférences, 🛠 Variables avancées) ;
- champs étiquetés (micro-capitales grises), inputs arrondis, type password
  pour les clés, aide contextuelle en placeholder ;
- boutons hiérarchisés (primaire noir/blanc, fantôme, danger) ;
- mise en page fluide mobile/desktop (max-width 780 px centré).
- le POST fusionne les champs + la zone avancée (garde-fous DATA_DIR/HOME
  conservés) — la lecture réinjecte les valeurs existantes.

VALIDÉ VISUELLEMENT : captures 900×1000 et 390×844 lues — rendu conforme
aux deux formats. Leçon : un ast.parse du générateur ne valide pas le code
PRODUIT — seul py_compile du module généré tranchait (et il a attrapé deux
syntaxes fautives avant livraison).

## 2026-11-09 — v0.0.44 (en préparation, NON publiée) : execute_code pour de bon (P88 disponible)

Le mystère « le noyau Python ne démarre pas » — ÉTABLI ET CORRIGÉ :
le correctif P88 (sonde réseau bornée en JS) s'était PERDU. Mon script de
cette séance avait planté (erreur de syntaxe dans un heredoc) et NE RIEN
appliquait — P88 n'avait donc jamais quitté la planche à dessin. Le worker
embarquait l'ANCIENNE sonde urlopen au boot : son timeout=3 n'arrête pas un
fetch wasm qui pend — httpbin.org inaccessible/lent → LE BOOT RESTAIT
SUSPENDU indéfiniment. Mon banc passait (réseau rapide) — preuve à tromperie.

- P88 v2 DISPONIBLE : la sonde Python urlopen est SUPPRIMÉE du bootstrap —
  la sonde vit en JS avec AbortSignal.timeout(3000), borné par le navigateur
  lui-même : IMPOSSIBLE à court-circuiter. network_available est injecté au
  boot depuis le résultat JS. VALIDÉ : boot OK, 2+2 en 10 ms, print('hello')
  en 6 ms sur le worker réparé.
- GARDE-FOUS NOUVEAUX : (1) check_patches vérifie l'ABSENCE d'urlopen et la
  présence du marqueur du bootstrap ; (2) node --check + smoke boot déjà en
  place. Une perte de patch ne peut plus passer inaperçue.
- État : sur master, PAS DE TAG — la publication attend le signal de
  l'utilisateur (liste de demandes en cours).

## 2026-11-09 — v0.0.44 (préparation, NON publiée) : 3 demandes de l'utilisateur servies

1. P88 disponible (sonde JS bornée, plus d'urlopen au boot) — le noyau démarre
   (validé chromium : boot OK, 2+2 = 10 ms, print('hello') = 6 ms).
2. Retour au navigateur pour l'onglet Paramètres (demande #1).
3. Statut clair et utilisable des services dans /fm (demande #2) : puces
   ● actif (vert) / ○ arrêté (gris) alimentées par le service_status() réel
   (valide visuellement, mobile).
En attente du signal utilisateur pour taguer et publier.

## 2026-11-09 — v0.0.44 retag : les APK publiés portaient 0.0.43

Incident : la release v0.0.44 embarquait des APK nommés « 0.0.43 » — le bump
versionName (sed) n'avait jamais tourné avant le tag. Mes éditions lambda
chaîonnaient le bump avec d'autres opérations sans VÉRIFICATION fin-de-chaîne ;
la même faute que v0.0.23 (leçon non appliquée — récidive assumée).

Garde-fou double, « une bonne fois pour toute » :
1. scripts/verifier_tag.py — exécuté AVANT chaque tag : versionName == tag
   (sinon échec) ;
2. check_apk (CI, à la construction) : les noms d'APK produits doivent
   contenir la version du TAG — un mismatch BLOQUE la publication.

Replay : versionName → 0.0.44, release erronée supprimée, tag retiré puis
re-pointé sur le commit corrigé, build relancé.

## 2026-11-09 — v0.0.44, run 42702951060 en échec : gardes tout réélevés (P93 réparé, cause prouvée)

Traceback CI : `lire()` (ligne 143) → « Attempt to use ZIP archive that was
already closed ». Trois pannes enchaînées dans ma première mouture du garde :
1. posé hors du bloc `with zipfile` (indentation 4) — les lignes suivantes
   sortaient du contexte, `z` fermé → crash au contrôle des bundles ;
2. il écrasait `noms` (les entrées de l'APK), privant la suite des contrôles
   (.so, bundles) ;
3. Surtout, faux négatif structurel : il filtrait `noms` sur `.endswith('.apk')`
   — or un APK ne contient JAMAIS d'entrée `.apk` ; le contrôle visait la
   mauvaise donnée. La bonne : le NOM DU FICHIER livré.

Correctif (une bonne fois pour toute) :
- contrôle 9 déplacé AVANT l'ouverture du zip — porte sur `apk.name`, zéro
  risque de couper le bloc `with` ;
- tag lu via `GITHUB_REF` (déterministe sous Actions), repli
  `git describe --tags --exact-match` en local ;
- validation locale (APK factices stub identiques) : 0.0.44 → aucune erreur
  P93 ; 0.0.43 → exactement une, voie `env` comme voie `describe` ; les
  erreurs « contenu stub » restent en nombre identique.
Documentation : docs/maintenance.typ (§ CI) mis à jour + PDF recompilés ;
todo.md Phase 5 cochée. verifier_tag.py et check_patches.py restent verts.

## 2026-11-09 — v0.0.44 PUBLIÉE : garde P93 franchi, assets conformes

Run 42705082443 vert (4 min 14) : « Vérification de la chaîne APK » passe
avec le contrôle 9 (le nom des APK contient la version du tag). Release
verrouillée : OpenWebUI_Android-0.0.44-debug.apk (239 Mo) et
OpenWebUI_Android-0.0.44-release.apk (235 Mo) sous le tag v0.0.44.
Le bout de chaîne tag→versionName→noms d'APK→assets est désormais gardé aux
deux extrémités (verifier_tag.py avant, check_apk.py à la construction).
Contenu de la version : noyau fiable (P88 v2, sonde JS bornée), Paramètres
avec retour au navigateur (P91) + puces de statut réelles (P92), boutons
flottants déplaçables (P90), timeout execute_code borné et réglable
(P65/P66/P87), accusé d'exécution (P85).

## 2026-11-09 — P94 : journaux d'activité consultables/téléchargeables dans /fm (demande utilisateur)

Demande : « ajouter dans les paramètres une possibilité de voir les log de ce
qui se passe et de les télécharger pour analyser l'erreur execute_code et autre ».

Implémentation (ajouts hors amont, tout pilote depuis prepare_src.py) :
1. Module dédié android_logs.py : capture le logging Python complet (uvicorn,
   open_webui, android_main — tracebacks compris) dans data/logs/serveur.log
   et les exécutions dans data/logs/exec.log ; rotation par taille (1,2 Mo ×3),
   noms de fichiers en liste blanche (traversal impossible), stdlib seule.
2. Patch amont minimal et justifié (builtin.py, P94) : chaque execute_code
   écrit une ligne exec.log (moteur, statut réel P34, délai, tailles, extrait
   stderr 1500 car. sur échec) ; les exceptions y sont journalisées ; le tout
   enveloppé try/except — l'outil ne peut jamais échouer à cause du journal.
3. UI /fm : entrée « Journaux » dans la barre latérale, carte Journaux dans
   Paramètres (demande « dans les paramètres »), page d'aperçu (dernières
   lignes, erreurs surlignées), téléchargement par fichier ou tout en zip
   (auth requise), bouton Rafraîchir.
4. Garde attitré : 9 marqueurs P94 ajoutés à check_patches.py (module,
   handler, rotation, journal builtin, install, page, téléchargement, bouton).

Validation en réel :
- module : 12/12 (écriture/lecture, traceback capturé, traversal/noms abs
  refusés, rotation, suppression) ;
- routes sur serveur réel (harnais FastAPI + android_fm généré, port 8090,
  jamais 8080) : page journaux ✓, bouton Paramètres ✓, téléchargement
  attachment ✓, traversal 404 ✓, zip complet ✓ ;
- rendu mobile 390×760 capturé et lu : la CSS responsive du navigateur
  masquait la colonne Actions — override .logtable ajouté (bouton
  Télécharger par journal désormais visible sur téléphone).

Pièges du harnais (à rejouer si re-test) : WEBUI_SECRET_KEY, DATA_DIR et
DATABASE_URL doivent être posés (sinon SystemExit d'env.py ou SQLite
introuvable), le stub open_webui.utils doit pointer vers le vrai répertoire
(sinon json_codec « introuvable »), et les tables sont créées par
Base.metadata.create_all (migrations alembic non rejouées).

## 2026-11-09 — v0.0.45 : P94 publiée sur signal utilisateur

versionName → 0.0.45 (vérifié : verifier_tag ✓, pied de page /fm régénéré à
0.0.45, check_patches ✓). Tag v0.0.45 → build CI. Contenu : journaux
d'activité dans /fm (P94) — consultation, aperçu erreurs surlignées,
téléchargement fichier/zip, journal execute_code.

## 2026-11-09 — v0.0.45 PUBLIÉE : journaux /fm (P94) livrés

Run 42711393292 vert (4 min 47) — chaîne complète gardée : verifier_tag ✓
avant le tag, check_apk contrôle 9 ✓ à la construction, assets nommés
0.0.45 (debug 239 Mo / release 235 Mo) sous le tag v0.0.45.

## 2026-11-10 — Audit de divergence + fiabilité execute_code (v0.0.46)

Demande : comprendre les divergences avec l'amont (surtout execute_code), où
est le problème, et minimiser sans rien enlever.

**Cause racine du « Client session disconnected »** (trouvée en relisant les
divergences) : le helper de reprise `appel_avec_reprise` (P95) était GÉNÉRÉ
dans android_tools mais **jamais branché** dans builtin.py — le correctif
existait sans être câblé (exactement la classe « patch perdu silencieux »).
Deux avaries compagnes : le paramètre `timeout` (P87) n'était pas dans la
signature (NameError avalé → toujours 120 s) ; le socket ne ré-essaye pas
pour execute:python quand le réaper purge la session (120 s sans heartbeat,
WebView en arrière-plan).

Corrections (validées) :
- execute_code appelle désormais `_appel_reprise` (ré-essais bornés dans la
  fenêtre 320 s) — test unitaire : 2 échecs disconnected puis succès au 3ᵉ ;
- `timeout: int = None` ajouté à la signature (le réglage annoncé marche) ;
- gardes check_patches P95 désormais verts (ils attrapent justement le
  branchement manquant : ils étaient ROUGES et c'est eux qui ont livré la
  preuve).

**Minimisation de l'amont** (sans enlever de fonctionnalité) : la logique
d'appoint de builtin.py a été externalisée dans android_tools.py —
`remonte_fichiers_sable` (P41) et `journal_exec_appel/exception` (P94).
builtin.py passe de 249 à 223 lignes modifiées (−26) ; total amont
566 → 540 lignes. Audit reproductible : scripts/audit_divergence.py +
docs/audit-divergence.txt.

**Journaux** : désactivables à l'exécution (réglage OWUI_LOGS dans les
Paramètres, défaut on) — menu retiré + routes 404 quand off ; flux EN DIRECT
/fm/logs/live (limité à 127.0.0.1) pour lire les logs applicatifs en
continu (validé : lignes streamées en temps réel). Le \n littéral du gabarit
(PIÈGE P42) a été remplacé par chr(10) pour ne pas casser le littéral.

## 2026-11-10 — v0.0.46 PUBLIÉE : execute_code fiable + amont minimisé

Run 42719776998 vert (4 min 7) — chaîne gardée : verifier_tag ✓ + check_apk
contrôle 9 ✓ (assets nommés 0.0.46 sous le tag v0.0.46). Contenu : reprise
« Client session disconnected » branchée (P95), timeout fonctionnel (P87),
P41/P94 externalisés dans android_tools (builtin 249→223 lignes), journaux
avec flux live + désactivation OWUI_LOGS.

## 2026-11-10 — v0.0.47 : anomalies outils corrigées + traçabilité execute_code

Rapport d'anomalies utilisateur traité :
1. create_tool : la contrainte d'id (alphanumérique + underscores, pas de
   tiret) est maintenant annoncée dans la description — « diag-test-tool »
   était rejeté sans explication (source d'échec silencieux).
2. list_tools : __init__ et les fonctions _privées ne sont plus exposées
   comme « fonctions appelables » (inventaire trompeur).
3. update_calendar_event : documenté « passer start ET end ensemble » (le
   comportement « champs partiels appliqués tels quels » est confirmé, pas un
   bug — réserve levée).

Traçabilité execute_code (diagnostic du « curseur sans fin ») : trace
d'ENTRÉE (DEBUT execute_code delai=…) + trace TIMEOUT 320s. Auparavant le
journal n'était écrit qu'à la SORTIE : un blocage laissait un log vide.
Désormais, au prochain test : « DEBUT » sans sortie = blocage dans l'outil ;
rien = l'outil n'est pas invoqué (le blocage est en amont).

## 2026-11-10 — v0.0.47 PUBLIÉE

Run 42723187571 vert (5 min 54) — assets 0.0.47 conformes sous le tag
v0.0.47 (verifier_tag ✓, check_apk ✓, gardes P96 ✓).

## 2026-11-10 — v0.0.48 : diagnostic fin du blocage execute_code

Le « curseur sans fin » est tracé par logs : execute_code EST appelé (trace
DEBUT) mais ne sort jamais, sans TIMEOUT 320 s — donc il se bloque APRÈS
l'entrée et AVANT le wait_for. Le seul await entre les deux est
`Config.get('code_interpreter.engine')`. Pour trancher définitivement entre
Config.get et le premier event_call, ajouts P97 :
- `P97 engine=…` juste après Config.get ;
- `P97 event_call essai k/N` avant + `P97 essai k -> …` après chaque tentative.
Au prochain test, le journal dira exactement : « engine= » absent → Config.get
bloque ; « essai 1/16 » sans « -> » → event_call bloque ; « -> » répétés → la
reprise tourne. Aucun avertissement socket dans serveur.log → __event_call__
non atteint jusqu'ici.

## 2026-11-10 — v0.0.49 : CAUSE RACINE du blocage execute_code trouvée et corrigée

Diagnostic P97 (log réel) : `engine=pyodide` instantané (Config.get innocent),
puis `event_call essai 1 -> Client session disconnected.` après 30 s. Donc une
session EST trouvée, sio.call est lancé, mais le frontend NE RÉPOND JAMAIS.

Cause racine (frontend, bundle minifié) : le gestionnaire « events »
n'exécutait execute:python que si `u.session_id === n().id`. Or après
reconnexion, `n().id` change (nouvelle session socket) mais
`metadata['session_id']` (porté par l'appel outil) reste l'ancien → mismatch
→ le frontend IGNORAIT l'appel sans répondre → sio.call attendait 30 s →
« Client session disconnected ». C'est pour ça que la reprise (P95) ne
servait à rien : la session était bonne mais le filtre frontend rejetait.

Correctif P98 : accepter execute:python même si l'id porté est périmé (la
livraison sio.call(to=session_id) est déjà ciblée sur le bon client). Le
gestionnaire répond via l'ack `i(...)` → sio.call se résout.

## 2026-11-10 — v0.0.49 PUBLIÉE : cause racine execute_code corrigée

Assets 0.0.49 conformes. Correctif P98 (filtre session_id frontend).

## 2026-11-10 — v0.0.50 : diagnostic de session (P99) + logging élargi

0.0.49 n'a pas suffi : la trace montre DEUX modes d'échec — parfois la session
n'est pas trouvée (disconnect rapide ~2 s), parfois trouvée mais le worker ne
répond pas (~28 s). Or serveur.log était VIDE d'avertissement socket : la
capture de logging ne capte pas les loggeurs open_webui.* (les traces P97
apparaissent car elles écrivent directement dans le fichier).

Ajouts pour trancher définitivement :
- P99 : dans __event_caller__, journalise dans exec.log l'état réel du
  SESSION_POOL (sid, uid, clés) à chaque appel — on verra si la session y est ;
- capture de logging élargie (open_webui, socketio, engineio) → serveur.log
  recevra enfin les avertissements socket.

## 2026-11-10 — v0.0.51 : le worker répond enfin TOUJOURS (P99b)

Trace P99 (définitive) : session présente et correspondante (sid=QmLx_z-8Wr,
pool=['QmLx_z-8Wr']) → le serveur livre bien l'appel. Mais le frontend ne
répond jamais, puis la session tombe (pool=[]). DONC la gestion de session est
saine ; le bug est dans le WORKER Pyodide.

Cause : le onmessage du worker fait `await j(self.packages), await He(r,n,o)`
SANS try/catch. Si le chargement Pyodide (j) échoue ou rame, He n'est jamais
atteint → AUCUN postMessage de résultat → le frontend attend indéfiniment →
« Client session disconnected ». Le seul postMessage de résultat est en fin
de He, jamais atteint en cas d'échec amont.

Correctif P99b : le worker répond TOUJOURS — try/catch + bornage du chargement
Pyodide (90 s). Une erreur devient une réponse visible (stderr « ERREUR
WORKER: … ») au lieu d'un blocage silencieux.

## 2026-11-10 — v0.0.52 : ping_timeout — la session survit au chargement Pyodide

Trace P99 (v0.0.51) : la session est présente, l'appel livré, mais la session
TOMBE à ~42 s (« disconnected ») avant que le worker ne réponde. 42 s ≈
ping_interval(25) + ping_timeout(20) : le client, occupé à charger Pyodide,
ne répond plus aux pings socket.io → le serveur déconnecte → session
supprimée → « Client session disconnected ».

C'EST LA CAUSE des décrochages répétés : le keepalive socket.io (20 s) tue la
session pendant que le bac à sable démarre. Les correctifs précédents
(reprise, filtre session_id, worker-respond) étaient justes mais insuffisants
car la session était coupée avant.

Correctif P100 : WEBSOCKET_SERVER_PING_TIMEOUT 20 → 300 s. Le client occupé
a le temps de charger Pyodide sans être déconnecté ; le worker (P99b) répond
dans la foulée.

## 2026-11-10 — v0.0.53 : boot allégé (mémoire) + vidage des journaux

Hypothèse utilisateur (la bonne) : le worker est TUÉ pour mémoire. P44b forçait
['micropip','numpy','pandas','sympy'] au boot = ~115 Mo de wasm d'un coup → le
lowmemorykiller Android (ou la limite du worker) tuait le bac à sable → plus
jamais de réponse → « disconnected before answering ». C'est pourquoi TOUS les
correctifs socket tombaient : on réparait la communication pendant que le
correspondant était mort.

Correctifs :
- P102 : boot allégé ['micropip','numpy'] — pandas/sympy en chargement à la
  demande (le lazy j(self.packages) les charge si le code les importe).
- P101 : vidage des journaux (bouton 🗑 Vider dans /fm → Journaux, route
  /fm/logs/clear) — demande utilisateur.
- P101 : indicateur de démarrage (version + ping_timeout) pour vérifier le
  déploiement.

## 2026-11-10 — revue d'état : v0.0.53 publiée, chaîne verte

Revue de session (lecture seule, aucune modification de code) :
- run CI 42880590199 **vert** (4 min 48 s) sur le tag `v0.0.53` ;
- release GitHub `v0.0.53` créée avec assets nommés `OpenWebUI_Android-0.0.53-{debug,release}.apk` ;
- arbre git propre, `version_code` = 16.
Reste à faire inchangé : Phase 4 (test appareil réel — l'élément clé pour
valider les correctifs mémoire P102 / ping_timeout P100 sur `execute_code`),
Phase 5 (APK release signé, notice BSD-3), et les idées en attente
(connect-to-server, mise à jour in-app, widget).

## 2026-11-10 — v0.0.54 : P103 — boot allégé du VRAI worker (cause racine des décrochages)

Test utilisateur du 0.0.53 : « même problème » (curseur sans fin sur
execute_code). Diagnostic en deux temps.

**1. Traces temps réel** (récupérées via `/fm/logs/live` — accessible en
boucle locale sans auth — puis `/fm/logs/download` avec compte admin) :
- 20:35:23 `DEBUT execute_code delai=120s` → `engine=pyodide` → `essai 1/16`
  → `P99 pool=['HOwlfP4ERv']` : l'appel EST livré à la session ;
- AUCUNE réponse du worker — ni résultat, ni l'erreur « ERREUR WORKER » du
  bornage P99b (90 s) ;
- 20:37:49 (+146 s) : `essai 1 -> Client session disconnected` +
  « disconnected before answering » — la session socket meurt ;
- ensuite `pool=[]` DÉFINITIF (essais 2→12 « not owned … or disconnected ») :
  le frontend ne se **reconnecte jamais**. Or MainActivity ne gère pas
  `onRenderProcessGone` → un tuage du processus rendu ferait crasher l'appli
  entière (serveur compris). Le serveur répondait toujours : la WebView est
  **gelée**, pas morte. Timing cohérent avec un client silencieux dès ~+120 s
  (ping 25 + timeout 20 ≈ 145 s).

**2. Forensique de l'APK réellement installé**
(`Download/OpenWebUI_Android-0.0.53-release.apk` — version confirmée par la
page /fm : `_FM_VERSION=0.0.53`). LE PIÈGE DES DEUX COPIES : le bundle
embarque la logique du bac à sable Pyodide en deux exemplaires —
- `workers/pyodide.worker-*.js` : worker persistant, instancié par
  `new Worker(new URL(…))` — **c'est lui qui s'exécute**
  (`ENABLE_PYODIDE_FILE_PERSISTENCE` forcé à true) ;
- `chunks/wN8N8j40.js` : copie de repli « universel » (iframe/blob), jamais
  atteinte dans notre configuration.
Constat : le worker embarqué chargeait ENCORE
`packages:["micropip","numpy","pandas","sympy"]` (~115 Mo de wasm) —
**P102 (v0.0.53) n'avait allégé que la copie de repli** (le patch ciblait
`patch_pyodide_universel` = les chunks). Le worker s'étouffait au boot
(OOM/thrashing), son thread bloqué ne pouvait même pas exécuter le timer de
secours P99b (setTimeout inatteignable) → silence total → gel UI → session
tuée. Tous les correctifs socket des versions précédentes réparaient la
communication pendant que le correspondant était asphyxié.

Cause racine UNIQUE de tous les « disconnected before answering » : boot
lourd du worker.

Correctifs :
- **P103** : boot allégé du worker `packages:["micropip","numpy"]`
  (pandas/sympy en chargement à la demande via `j(self.packages)` — la
  détection de paquets P46 côté frontend les installe si le code les importe).
  Appliqué dans `src-assets/` (asset embarqué) ET dans `scripts/prepare_src.py`
  (`patch_pyodide_worker_boot`, juste après P38 qui rejoue le boot lourd).
- **Contrôle `check_patches.py`** (évolution justifiée — règle du 2026-11-08) :
  l'ancien contrôle P38 EXIGEAIT le boot lourd dans le worker — il validait
  l'état défectueux et aurait bloqué P103 (faux négatif avéré). Désormais :
  boot allégé exigé dans les DEUX copies (worker + chunks), boot lourd rejeté
  partout.
- `versionName` 0.0.53 → 0.0.54.
- Docs : `PATCHES.md` (section « le piège des deux copies » + tableau
  P38/P44b/P102/P103), `docs/maintenance.typ` (dépannage + table des patchs,
  PDF recompilé).

## 2026-11-10 — v0.0.54 PUBLIÉE : boot allégé du worker confirmé dans l'APK livré

Run 42891888099 **vert** (conclusion success) sur le tag `v0.0.54` — chaîne
gardée : verifier_tag ✓ + check_apk (contrôle 9) ✓. Release `v0.0.54` avec
assets nommés `OpenWebUI_Android-0.0.54-{debug,release}.apk`.

Contrôle de contenu de l'asset release téléchargé (au-delà des noms) :
`packages:["micropip","numpy"]` dans le worker **et** dans la copie de repli —
le boot lourd a disparu de l'artefact livré. Attendu au prochain test
appareil : `execute_code` répond (numpy disponible, pandas/sympy chargés à la
demande), session socket stable, plus de « disconnected before answering ».

## 2026-11-10 — v0.0.55 : P104 — la livraison ciblée par sid ne livre JAMAIS (diagnostic)

Suite du test « même problème » (v0.0.54) : le bac à sable répond parfaitement
quand on le pilote directement (sonde navigateur : `print(2+3)` → `stdout:"5\n"`
en 3,5 s — worker ET iframe testés), la chaîne frontend complète aussi
(injection d'une trame `execute:python` dans le client socket.io réel : handler
→ `Me()` → sable → réponse), mais **la trame envoyée par le serveur n'arrive
jamais au client**.

Faits établis (sondes Playwright + client python-socketio, trames WebSocket
capturées) :
1. `execute_code` EST appelé (trace DEBUT), la session est dans le pool, et
   `sio.call('events', …, to=sid)` est lancé vers le bon sid ;
2. le client ne reçoit **jamais** la trame `execute:python` — même un client
   python-socketio pur, connecté, en heartbeats, pendant 4 minutes ;
3. les émissions de *room* (streaming des chats, acks `43x`) arrivent
   normalement — seules les émissions **ciblées par sid** sont perdues ;
4. la même chaîne (module `socket.main` réel de l'app, même `JSONOnlyPacket`,
   même codec orjson, mêmes options, mêmes versions libs) **fonctionne hors
   Android** — livraison et ack en moins d'une seconde ;
5. aucun « Cannot send to sid » (engineio) dans les journaux : le paquet est
   remis à `socket.send()` sans erreur signalée ;
6. les sessions meurent ensuite (disconnect) ou passent au timeout 320 s —
   d'où les « Client session disconnected » et le « bac à sable muet ».

Le piège des deux copies (P102/P103) était réel mais n'était donc pas la seule
cause : malgré le boot allégé, la commande n'est jamais délivrée.

**P104 — instrumentation de la livraison** (ce commit) :
- `sio._send_packet` est enveloppé : tout paquet EVENT avec id d'ack remis au
  transport est journalisé (`P104 SEND eio=… id=…`) avec ses erreurs ;
- `P104 ETAT` : les participants RÉELS du manager au moment de l'appel ;
- `P104 disconnect` : la raison de chaque déconnexion socket ;
- `P104 auth socket` : les échecs d'authentification qui déconnectent la session ;
- route d'auto-test **`/fm/diag/eventcall`** (admin, boucle locale) : l'app
  s'envoie `execute:python` à elle-même et renvoie la réponse + l'état interne —
  test de la chaîne complète à la demande, sans intervention sur l'écran.

`versionName` 0.0.55 ; `check_patches.py` contrôle les 4 marqueurs P104
(évolution justifiée : sans ces traces, tout test appareil reste muet).

## 2026-11-10 — v0.0.55 PUBLIÉE : instrumentation P104 disponible

Run 42918112871 **vert** (conclusion success) sur le tag `v0.0.55` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.55-{debug,release}.apk`.
Attendu au prochain test : `/fm/diag/eventcall` répond (auto-test) et les
traces `P104 SEND/ETAT/disconnect` localisent la perte du paquet ciblé.

## 2026-11-11 — v0.0.56 : P105 — CAUSE RACINE DÉFINITIVE des « bac à sable muet »

Les traces P104 (v0.0.55) ont tranché immédiatement : à l'appel réel,
`P104 SEND` suivi de **`P104 SEND-ERREUR : Object of type bytes is not JSON
serializable`**. Le paquet d'appel outil contient des **octets bruts** —
`_uploads_pour_sable` (P51/P77) joint les petits fichiers du dossier uploads
(≤ 64 Ko) en `{'name': …, 'data': ent.read_bytes()}` — et `Packet.encode()` ne
sait pas sérialiser les octets : `json.dumps` lève une exception, la tâche
d'envoi meurt dans `asyncio.wait(tasks)` qui avale l'erreur, et **le paquet ne
part jamais** → l'appel pend jusqu'au timeout 320 s (« bac à sable muet ») ou
à la mort de la session.

C'EST la cause unique de TOUS les échecs depuis le début : tant que le dossier
uploads est vide, execute_code marche (d'où les tests « simples » qui
passaient parfois et l'auto-test v0.0.55, `files: []`, en 0,0 s) ; dès qu'un
petit fichier s'y trouve (CSV, image…), TOUS les appels meurent silencieusement.
Les correctifs socket/mémoire précédents (P95-P103) traitaient des conséquences.

**P105** : dans `__event_caller__`, tout octet du payload est converti en
liste d'entiers (`_p105_json_sur`, récursif) — forme JSON, acceptée telle
quelle par le frontend (`new Uint8Array(r.data)` dans le worker). Le
diagnostic reste actif : `P104 SEND-ERREUR` signalerait toute récidive.
`check_patches.py` vérifie le marqueur `_p105_json_sur`. `versionName` 0.0.56.

## 2026-11-11 — v0.0.56 PUBLIÉE : le payload des appels outils est JSON-sûr

Run 42921767989 **vert** (conclusion success) sur le tag `v0.0.56` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.56-{debug,release}.apk`.
Attendu au test appareil : `execute_code` répond même avec des fichiers dans le
dossier uploads et du code pandas/matplotlib ; `P104 SEND` sans `SEND-ERREUR`.

## 2026-11-11 — v0.0.56 VALIDÉE sur appareil + cause racine expliquée

**Validation utilisateur** (transcription de session conservée par l'utilisateur) :
execute_code répond systématiquement — `status: success` sur tous les tests :
- contrôles numpy/pandas/matplotlib (Python 3.14.2, Emscripten-5.0.3-wasm32) ✓ ;
- pandas DataFrame + calculs (somme des carrés = 285) ✓ ;
- matplotlib : PNG écrit (43,7 Ko) + CSV relu ✓ ;
- liste de /mnt/uploads, réseau bloqué (OSError attendu) ✓ ;
- écriture fichier persist_test.txt ✓.
Aucun « bac à sable muet », aucun timeout 320 s. **Le bug historique est clos.**

### Le bug corrigé (P105) — explication de référence

Le serveur envoyait au bac à sable une commande d'exécution qui embarquait les
petits fichiers du dossier uploads (P51/P77 : « découvrabilité », ≤ 64 Ko)
sous forme d'**octets bruts** (`data: ent.read_bytes()`). Cette commande doit
être encodée en JSON pour partir sur le WebSocket ; or `json.dumps` refuse les
octets (`Object of type bytes is not JSON serializable`). L'exception tuait la
tâche d'envoi, **avalée par `asyncio.wait(tasks)`** (aucune trace, aucun
journal) : le paquet ne partait jamais, l'appel restait suspendu jusqu'au
timeout 320 s (« bac à sable muet ») ou à la mort de la session.

Effet « parfois ça marche » : dossier uploads vide → aucun octet → succès ;
un seul petit fichier présent → échec systématique. Tous les correctifs
précédents (P95-P103 : reprise, sessions, mémoire, ping) traitaient des
**conséquences** de paquets jamais envoyés — d'où leur inefficacité.

Correctif : `_p105_json_sur` (dans `__event_caller__`) convertit récursivement
tout octet du payload en liste d'entiers — forme JSON reconstruite côté client
par `new Uint8Array(r.data)`. Le traçage `P104 SEND-ERREUR` (v0.0.55) arme la
détection de toute récidive.

### Suite ouverte — remontée des fichiers (P41) : à traiter

La transcription de test montre que les fichiers écrits dans `/mnt/uploads` par
le code Python **ne sont pas remontés** : `files: []` dans toutes les réponses,
`display_file` répond « Fichier introuvable », et les écritures ne semblent pas
persistées entre deux exécutions (le PNG du run n'apparaît plus au run suivant ;
seuls les fichiers d'entrée injectés y figurent). Pistes : le ramassage du
worker (`__inNames`/`__snap` qui sautent les fichiers d'entrée ou inchangés),
la persistance IDBFS (`A()`/syncfs), et le format des données (base64 côté
worker vs listes depuis P105). À investiguer au prochain tour — le périmètre
reste le bac à sable, l'outil répondant désormais correctement.

## 2026-11-11 — v0.0.57 : P106 — la voie worker du bac à sable n'avait JAMAIS tourné

Suite de la validation v0.0.56 (execute_code répond ✓) : les fichiers écrits
dans `/mnt/uploads` ne remontent pas (`files: []`), `display_file` répond
« Fichier introuvable », et les écritures ne survivent pas à l'exécution
suivante (seuls les fichiers d'entrée sont présents).

**Diagnostic (piège des deux copies — 3ᵉ occurrence)** : l'appli exécute le
bac à sable dans la copie **iframe** (`chunks/*.js`) — qui ne contient NI le
ramassage des fichiers produits (P41), NI la persistance IDBFS (P51), NI le
bornage d'erreur (P99b). Ces patchs vivent uniquement dans le **worker**
(`workers/pyodide.worker-*.js`)… qui n'est JAMAIS instancié. Pourquoi : le
bundle crée le bac à sable au chargement du module (`__prewarm` → `cp()`), or
`cp()` lit `features.enable_pyodide_file_persistence` dans la config — pas
encore chargée à cet instant → `undefined` → la copie iframe est choisie puis
mise en cache pour toute la vie de la page. L'API renvoie pourtant bien
`enable_pyodide_file_persistence: True` (vérifié sur `/api/config`), et
`android_main` force l'environnement (P44) — mais la décision est prise trop
tôt. Constat d'écoute : aucune des traces « ERREUR WORKER » (P99b) n'a jamais
apparu — cohérent : le code P99b n'était pas exécuté.

**P106** : la voie worker est forcée dans le bundle (`const cp=()=>new hp`) —
la seule voie complète (ramassage, persistance, bornage, boot allégé P103).
`check_patches.py` vérifie le forçage et rejette la décision conditionnelle
(évolution justifiée : le contrôle P44 ne vérifiait que la variable
d'environnement, jamais la décision réelle du bundle).

### Leçon d'architecture (question utilisateur, 2026-11-11) — pourquoi deux copies ?

Open WebUI d'origine embarque la logique du bac à sable en DEUX MODES : le
*worker* (persistant, IndexedDB) et le *repli universel* (iframe/blob, éphémère)
pour les navigateurs sans IndexedDB. Le bundleur les empaquette différemment
(entrée worker minifiée vs texte brut dans un chunk), mais ils sortent de la
MÊME source au build : identiques par construction, et le choix se fait « à la
demande » au premier execute_code, quand la config est chargée — donc jamais
faussé en amont.

Le bug du projet n'est pas amont : il est venu de NOS patchs.
(1) P70/P71 (préchauffage) crée le bac à sable AU CHARGEMENT DE LA PAGE, avant
la config → le drapeau enable_pyodide_file_persistence est undefined → la
copie de repli est choisie et cachée à vie. (2) Nos correctifs furent posés par
remplacement de chaînes sur un exemplaire à la fois : les bons patchs (P41
ramassage, P51 persistance, P99b bornage) allèrent dans le worker, jamais
exécuté. (3) Les contrôles validaient le fichier patché, pas la copie exécutée.

Règles qui découlent : ne jamais créer un ressort avant que sa configuration
soit disponible ; tout patch de la logique du bac à sable doit viser la copie
exécutée (worker forcé par P106) et le contrôle doit porter sur la décision
effective du bundle.

## 2026-11-11 — v0.0.58 : P70 révoqué — le préchauffage retiré (décision utilisateur)

Demande utilisateur : « on peut enlever le préchauffage ». Oui — et c'est
mieux : avec P106 (voie worker forcée) le préchauffage n'apportait plus qu'environ
3 s sur le premier appel, au prix d'un écart avec l'amont et de mémoire wasm
résidente en continu. Surtout, il était l'AMORCE du bug des deux copies (créer
le bac à sable avant la config). Retiré : le bac à sable est créé à la demande,
au premier execute_code, comme en amont — la config est chargée à ce moment-là,
toute la classe de bugs « décision avant config » disparaît. P71a (instantané
des fichiers d'entrée, plafonds de remontée) est conservé. `versionName` 0.0.58.

## 2026-11-11 — v0.0.58 PUBLIÉE : préchauffage retiré, voie worker forcée

Run 42927630348 **vert** (conclusion success) sur le tag `v0.0.58` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.58-{debug,release}.apk`.
Contenu : P106 (voie worker forcée — ramassage P41 + persistance IDBFS enfin
exécutés) + P70 révoqué (bac à sable créé à la demande, comme en amont).
Attendu au test appareil : fichiers écrits dans /mnt/uploads visibles dans le
gestionnaire et retrouvés par display_file, écritures persistantes entre
exécutions ; premier appel plus lent de 3-5 s (montage wasm à la demande).

## 2026-11-11 — v0.0.59 : P107 — le paramètre TO restauré (régression de la v0.0.58)

Test appareil v0.0.58 : « execute_code frontend: TO is not defined » —
régression de MA révocation de P70 : le paramètre `TO=120` (délai
d'exécution) était introduit par le MÊME remplacement que le préchauffage ;
retirer le bloc en entier a laissé un corps de fonction qui référence TO sans
le déclarer (transmission `exec_timeout: TO` + minuteur « Execution timeout
apres … »). Correctif P107 : le paramètre est restauré, le préchauffage reste
révoqué. `check_patches.py` vérifie désormais la signature complète de `Me()`
(évolution justifiée : un contrôle par marqueur ne voyait pas qu'une révocation
emportait un fragment utile). `versionName` 0.0.59.

Note positive : l'erreur est remontée IMMÉDIATEMENT à l'écran et dans les
traces — la chaîne de diagnostic (P104/P105) fonctionne comme prévu.

## 2026-11-11 — v0.0.59 PUBLIÉe : signature Me() complète, test fichiers attendu

Run 42929234033 **vert** (conclusion success) sur le tag `v0.0.59` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.59-{debug,release}.apk`.
Contenu cumulé depuis la v0.0.56 validée : P106 (voie worker forcée), P70
révoqué (création à la demande), P107 (paramètre TO restauré). Attendu au
test appareil : exécutions OK + fichiers écrits dans /mnt/uploads visibles au
gestionnaire, retrouvés par display_file, persistants entre exécutions.

## 2026-11-11 — v0.0.60 : P108 — fichiers produits enregistrés + statut juste

Tests v0.0.59 (transcription utilisateur) : execute_code fonctionne, et le
ramassage marche (`files: ["test_plot.png"]`, PNG 29 124 octets) — P106 validé.
Deux défauts restants, corrigés ici :

1. **Le fichier produit reste invisible** : `remonte_fichiers_sable` écrivait
   le fichier sur disque (UPLOAD_DIR) mais ne créait AUCUNE fiche dans la base —
   or le gestionnaire /fm, display_file et l'API fichiers listent la base.
   D'où le « pas visible et accessible » d'origine. Correctif : chaque fichier
   produit est stocké via `Storage.upload_file` et enregistré par
   `Files.insert_new_file` (même patron que compile_typst), avec nom affichable,
   type MIME et taille — et l'appel devient `await remonte_fichiers_sable(...,
   user_id)`.
2. **`status: error` sur les réussites** : `echec = bool(stderr)` — le warning
   bénin Emscripten « FS.syncfs operations in flight at once » (deux écritures
   de persistance lancées en même temps — la voie worker, nouvellement
   exercée, est la première à faire tourner la persistance) atterrissait dans
   stderr et faussait le verdict. Correctif : ces avertissements sont filtrés
   avant le calcul du statut.

`check_patches.py` vérifie les trois marqueurs (enregistrement, filtre, appel
async). `versionName` 0.0.60.

## 2026-11-11 — v0.0.60 PUBLIÉE : fichiers enregistrés, statut juste

Run 42932395264 **vert** (conclusion success) sur le tag `v0.0.60` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.60-{debug,release}.apk`.
Attendu au test appareil : `status: success` sur les réussites (plus de warning
FS.syncfs filtré), fichiers produits visibles au gestionnaire /fm, retrouvés par
display_file, persistants entre exécutions.

## 2026-11-11 — v0.0.60 VALIDÉE — objectifs de la session atteints

Validation utilisateur : « c'est bon » — execute_code fonctionne, les fichiers
sont visibles, le statut est juste. Le seul message restant
(« The inference service is overloaded ») vient du SERVICE D'INFÉRENCE DISTANT
(HTTP 429 rate_limited sur opencode.ai/DeepSeek — vu aussi dans serveur.log) :
hors périmètre de l'appli, correctif = réessayer plus tard ou changer de
modèle. L'appli remonte l'erreur proprement.

Bilan de la session du 2026-11-10/11 — six correctifs, tous validés :
- P103 (v0.0.54) : boot allégé du worker (mémoire) ;
- P104 (v0.0.55) : instrumentation de la livraison (SEND/ETAT/disconnect,
  route /fm/diag/eventcall) — c'est elle qui a fait sortir l'erreur cachée ;
- P105 (v0.0.56) : CAUSE RACINE des « bac à sable muet » — octets bruts non
  JSON-sérialisables dans le payload → l'envoi mourait silencieusement ;
- P106 (v0.0.57) : voie worker forcée — 3ᵉ occurrence du piège des deux copies
  (ramassage P41 + persistance IDBFS enfin exécutés) ;
- P70 révoqué (v0.0.58) : préchauffage retiré (il amorçait le bug des copies) ;
- P107 (v0.0.59) : paramètre TO restauré (régression de la révocation) ;
- P108 (v0.0.60) : fichiers produits ENREGISTRÉS (base + stockage) et statut
  débarrassé des avertissements FS bénins.

Prochaine étape naturelle : Phase 4 du plan initial — campagne de tests
appareil complets (chat, dictée, recherche, upload+RAG, Typst, tenue en
arrière-plan), puis Phase 5 (APK release signé, notice BSD-3, tag de livraison).

## 2026-11-11 — Phase 4 : campagne de tests appareil (partie automatisée)

Batterie exécutée depuis Termux contre l'appareil réel (appli v0.0.60 installée) :

| Test | Résultat |
|---|---|
| Installation / version servie | ✅ v0.0.60 (marqueur P101 au démarrage) |
| Santé serveur (`/health`) | ✅ `{"status":true}` |
| Taille APK release | ✅ 235,7 Mo |
| Démarrage (import → scheduler) | ✅ ~1 s (P101 01:40:14 → scheduler 01:40:15) |
| Chat en streaming (modèle distant OpenAI-compatible) | ✅ validé ×10 (sondes de session) |
| `execute_code` (21 réussites cumulées) + persistance fichiers | ✅ |
| Fichiers produits → gestionnaire (`test_matplotlib.png`, `diagnostic_typst_test.pdf`) | ✅ enregistrés, listés, téléchargeables |
| Upload de fichier (API + visibilité `/fm`) | ✅ `p4-test.txt` listé |
| Recherche web SearXNG embarquée (`/search?q=test&format=json`) | ✅ résultats réels |

Reste au MANUEL (l'utilisateur) : dictée (micro + permissions), coupure réseau
(mode avion), tenue en arrière-plan (foreground service), relance après reboot,
ressenti de fluidité/RAM. Consignés dans todo.md (Phase 4 en cours).

## 2026-11-11 — Verdict utilisateur Phase 4 : « pas exactement le résultat attendu mais me convient »

Réserve utilisateur notée sans objection — analyse de l'écart principal,
la TAILLE DE L'APK : l'objectif documenté (« ≈ 150 Mo ») date de l'époque P13
où le runtime Pyodide avait été RETIRÉ du frontend ; P23 l'a restauré
(61 Mo annoncés, 84,4 Mo réels aujourd'hui dans `assets/frontend/pyodide/`
avec les paquets scientifiques) pour rendre `execute_code` possible — d'où un
APK à 235,7 Mo. L'écart est donc le COÛT DU BAC À SABLE fonctionnel, non une
régression. Ajustement de la documentation : la table des performances devra
mentionner cette composante. Leviers futurs si la taille devient un sujet :
alléger le dépôt de paquets Pyodide embarqués (scipy/sklearn/statsmodels non
utilisés par l'utilisateur), ou proposer un APK « léger » sans bac à sable.

Décision : la taille actuelle est acceptée (« elle me convient ») ; on avance.

## 2026-11-11 — v0.0.61 : P109 — refonte du gestionnaire /fm et de l'écran Paramètres

Demande utilisateur — le gestionnaire de fichiers est refondu :

1. **Sidebar PERMANENTE** (toutes les pages, aperçu compris) avec arbre
   « Fichiers » au même niveau que Paramètres, s'ouvrant sur : Tous, PDF,
   Images, **Typst**, **Markdown**, Autres (catégories `_fm_kind` élargies,
   Typst et Markdown sortis de « documents »).
2. **Filtre d'origine** des fichiers : *Les deux* / *En base* (fiches) /
   *Sur disque* (orphelins) — paramètre `src=`, conservé par la recherche et
   la pagination.
3. **Bouton de retour fixe en HAUT à droite** (toujours présent, déplaçable),
   et suppression des liens « ← retour/navigateur/paramètres/maintenance »
   redondants (la sidebar suffit) — seuls restent la pagination et « réessayer ».
4. **Écran Paramètres en 2 onglets** : `Open WebUI` et `SearXNG`, chacun avec un
   **point vert/rouge d'état** à côté du nom, puis un **champ service**
   (démarrer / arrêter / redémarrer) et plus bas les **réglages utiles** —
   SearXNG : formats (html/json), limiter, clé secrète (empreinte +
   régénération) ; Open WebUI : modèles, RAG, sécurité, variables avancées,
   journaux. Le POST `/fm/settings` gère les deux onglets
   (`searxng_settings_load/save` ajoutés dans `android_main.py`).
   `versionName` 0.0.61.

## 2026-11-11 — v0.0.61 PUBLIÉE : refonte /fm + Paramètres à 2 onglets

Run 43011249950 **vert** (conclusion success) sur le tag `v0.0.61` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.61-{debug,release}.apk`.
À valider à l'écran : arbre Fichiers (PDF/Images/Typst/Markdown/Autres), filtre
base/disque/les deux, sidebar permanente, retour en haut à droite, onglets
Paramètres Open WebUI/SearXNG avec points d'état et champ service.

## 2026-11-11 — v0.0.62 : P110 — cohérence des écrans /fm, onglets étendus, FAB synchronisé

Retours utilisateur sur la refonte v0.0.61, tous traités :

1. **Cohérence Open WebUI / SearXNG** : même conteneur `.settings` (largeur
   identique), mêmes classes de boutons par rôle, cases à cocher alignées
   (classe `.chk`, une par ligne).
2. **Plus de clé secrète** pour l'instance SearXNG locale : la section (affichage
   + génération) est retirée de l'écran, et le POST ne peut plus régénérer la
   clé — elle reste interne au fichier de réglages, jamais exposée.
3. **Maintenance et Journaux en onglets sous Paramètres** : barre commune
   `Open WebUI | SearXNG | Maintenance | Journaux` sur les quatre écrans,
   avec points vert/rouge d'état sur les deux services ; la sidebar porte les
   deux arbres (Fichiers + Paramètres).
4. **Bouton bleu de bascule /fm ↔ Open WebUI** : même position par défaut
   (haut à droite) sur les deux écrans, déplaçable, et **synchronisé** — les
   deux lisent/écrivent la même clé `fabPos` (fini `fabPosFm`/`fabPosSpa`).
   `versionName` 0.0.62.

## 2026-11-11 — v0.0.62 PUBLIÉE : écrans cohérents, onglets étendus, FAB synchronisé

Run 43015709291 **vert** (conclusion success) sur le tag `v0.0.62` — chaîne
gardée : verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.62-{debug,release}.apk`.
À valider à l'écran : largeurs/boutons/cases cohérents entre Open WebUI et
SearXNG, absence de clé secrète, onglets Maintenance/Journaux sous Paramètres,
bouton bleu au même endroit et synchronisé entre /fm et Open WebUI.

## 2026-11-11 — v0.0.63 : P111 — journaux unifiés, suivi automatique, journalisation off par défaut

Retours utilisateur, tous traités :

1. **Mêmes logs partout** : l'écran Journaux ne montrait qu'un fichier (300
   lignes) quand le flux live montrait tous les journaux fusionnés —
   l'écran affiche désormais la **fusion** (notation « fichier | ligne », limite
   la plus généreuse : 300 lignes par fichier), le bouton **Live** est retiré de
   l'interface (la route reste pour les diagnostics).
2. **Suivi automatique** : la vue se rafraîchit toutes les 3 s et se cale sur
   les **dernières lignes** (barre de défilement en bas) — endpoint
   `/fm/logs/tail` (texte brut).
3. **Journalisation DÉSACTIVÉE par défaut** (accord utilisateur) : la case
   « désactiver la journalisation » est pré-cochée au premier affichage ; les
   écritures sont réellement coupées (garde dans `_ecrire`), effet immédiat +
   mémorisé (`OWUI_LOGS=on/off` dans `data/openwebui.env`).
4. **Évacuation réseau des journaux désactivable** : case dédiée
   (`OWUI_LOGS_NET`, active par défaut) — quand elle est cochée, les routes de
   téléchargement/zip/flux live répondent 404. `versionName` 0.0.63.

## 2026-11-11 — v0.0.63 PUBLIÉE : journaux unifiés, suivi automatique, journalisation off par défaut

Run 43020910431 **success** (4 min 36 s) sur le tag `v0.0.63` — chaîne gardée :
verifier_tag ✓ + check_apk ✓. Assets `OpenWebUI_Android-0.0.63-{debug,release}.apk`
(publiés ; incident mineur de suivi CI — EOF réseau — sans effet sur le build).
À valider à l'écran : fusion des journaux, suivi automatique calé en bas,
journalisation désactivée par défaut (case pré-cochée), évacuation réseau
désactivable.

## 2026-11-11 — v0.0.64 : P112 — l'onglet Journaux est l'unique entrée

Demande utilisateur : « il faut la tab log pour pouvoir les activer et les
visualiser ; dans le tab openwebui enlève le lien vers les journaux ».
L'onglet **Journaux** centralise donc : la bascule d'activation (et
l'évacuation réseau) et la visualisation ; la carte « Journaux » de l'onglet
Open WebUI est retirée (redondante). Le contrôle P94 est recentré sur
l'onglet (`folder=logs`) au lieu de l'ancien bouton — évolution justifiée :
le point d'entrée s'est déplacé, pas disparu. `versionName` 0.0.64.

## 2026-11-11 — v0.0.64 PUBLIÉE : l'onglet Journaux est l'unique entrée

Run 43024354592 **success** sur le tag `v0.0.64` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.64-{debug,release}.apk`.
À valider : l'onglet Journaux active + affiche les journaux ; l'onglet Open
WebUI ne contient plus de lien vers les journaux.

## 2026-11-11 — v0.0.65 : P113 — l'onglet Journaux n'était pas visible (œuf et poule)

Bug vu à l'écran (sonde Playwright sur l'appareil) : la barre d'onglets
n'en montrait que trois (Open WebUI, SearXNG, Maintenance) — l'onglet
**Journaux avait disparu**. Cause : P111 rend la journalisation
DÉSACTIVÉE par défaut, or le code masquait l'onglet Journaux quand
`_journaux_actifs()` est faux → la réactivation depuis l'UI était
impossible (cul-de-sac : l'écran « Journaux désactivés » n'offrait aucune
bascule). Correctif : l'onglet (sidebar + barre) est désormais TOUJOURS
présent, et l'écran Journaux s'affiche même sans journalisation — les
bascules d'activation y sont, c'est leur place. `versionName` 0.0.65.

Note de méthode : la capture d'écran de la version installée a permis de
VOIR le bug que la lecture de code n'avait pas vu — à refaire après chaque
refonte d'UI.

## 2026-11-11 — v0.0.65 PUBLIÉE : onglet Journaux permanent

Run 43027272430 **success** sur le tag `v0.0.65` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.65-{debug,release}.apk`.
Attendu : 4 onglets visibles (Open WebUI, SearXNG, Maintenance, Journaux) même
sans journalisation ; bascules d'activation présentes sur l'écran Journaux.
Vérification par capture d'écran après installation de l'utilisateur.

## 2026-11-11 — v0.0.66 : P114 — « Internal Error » à l'activation des journaux

Retour utilisateur : activer la journalisation provoque une erreur interne.
Cause : la route `/fm/logs/toggle` (P111) utilisait `os.environ` alors que
`android_fm.py` n'importe `os` que sous l'alias `_osj` → `NameError` → 500.
Corrigé (`_osj.environ`), vérifié dans le module généré (plus aucune
référence à `os.`), contrôles verts. `versionName` 0.0.66.

## 2026-11-11 — v0.0.66 PUBLIÉE : bascule de journalisation fonctionnelle

Run 43029835799 **success** sur le tag `v0.0.66` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.66-{debug,release}.apk`.
Attendu : activation/désactivation des journaux sans erreur interne, effet
immédiat, vue fusionnée qui se remplit. Vérification par capture après
installation.

## 2026-11-11 — v0.0.67 : P115 — 2ᵉ cause du « Internal Error » de la bascule

Toujours en erreur après la v0.0.66 (vérifié par appel direct : POST
`/fm/logs/toggle` → 500, version 0.0.66 servie). Analyse du module généré :
la route appelait `_Red(...)`, alias LOCAL de la route « Vider » — le module
importe `RedirectResponse as _Redirect` : `NameError` → 500. Corrigé et
vérifié dans le module généré (0 occurrence de `_Red(` dans la route,
`_Redirect` présent). Le journal serveur n'était pas consultable pendant le
défaut (journalisation off par défaut — paradoxe de diagnostic) ; les
prochains défauts de route devraient être habillés d'une trace visible.
`versionName` 0.0.67.

## 2026-11-11 — v0.0.68 : P116 — boutons Activer/Désactiver pour les journaux

Préférence utilisateur : « je préfère des boutons activer les logs que
désactiver les logs ». Les cases à cocher de l'écran Journaux sont remplacées
par quatre boutons (▶ Activer les logs / ⏹ Désactiver les logs / ▶ Activer
l'évacuation réseau / ⏹ Désactiver l'évacuation réseau), même style que le
champ Service, avec l'état visible (points vert/rouge : Logs actifs /
désactivés, Évacuation réseau active / désactivée). La route
`/fm/logs/toggle` reçoit désormais `action=logs_on|logs_off|net_on|net_off`.
`versionName` 0.0.68.

## 2026-11-11 — v0.0.68 PUBLIÉE : boutons Activer/Désactiver pour les journaux

Run 43033249652 terminé (exit 0) sur le tag `v0.0.68` — assets
`OpenWebUI_Android-0.0.68-{debug,release}.apk` publiés. Attendu à l'écran :
état vert/rouge visible + quatre boutons ▶/⏹ (logs, évacuation réseau),
aucune case à cocher, effet immédiat.

## 2026-11-11 — v0.0.69 : P117 — Journalisation en deux colonnes, erreurs en modale

Demandes utilisateur, toutes traitées :

1. **Séparation verticale** dans la carte Journalisation : colonne « Logs
   fichier » (activer/désactiver l'écriture) | colonne « Logs réseau »
   (activer/désactiver l'évacuation), filet vertical entre les deux.
2. **« Vider » toujours possible** : la route `/fm/logs/clear` ne dépend plus
   de la journalisation — on nettoie les journaux même quand l'écriture est
   désactivée (bouton dédié sur l'écran Journaux).
3. **Erreurs en MODALE** : les actions (basculer, vider) passent par `fmPost`
   (fetch) et toute erreur s'affiche dans une popup `fmErr` **sans changement
   de page** — succès = rechargement de la page en place.
4. **Transparence de la config** : `OWUI_LOGS` et `OWUI_LOGS_NET` disparaissent
   des réglages Open WebUI (champs et « Variables avancées ») — ils sont gérés
   uniquement par l'onglet Journaux, cohérents avec l'activation des logs.

Note de fabrication : plusieurs régressions d'échappement de guillemets dans
le gabarit généré (« Perhaps you forgot a comma ») — la chaîne FM_CODE exige
des doubles antislashs ; consolidé et vérifié par compilation du module
généré. `versionName` 0.0.69.

## 2026-11-11 — v0.0.69 PUBLIÉE : Journalisation en deux colonnes, erreurs en modale

Run 43038776353 **success** sur le tag `v0.0.69` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.69-{debug,release}.apk`.
Attendu : carte Journalisation en deux colonnes (fichier | réseau) séparées
verticalement, « Vider » actif même sans journalisation, erreurs en modale
sans changement de page, OWUI_LOGS/OWUI_LOGS_NET invisibles dans les réglages
Open WebUI. Contrôle visuel des écrans après installation.

## 2026-11-11 — v0.0.70 : P118 — colonnes égales et espacement des cartes

Retours de mise en page : les deux colonnes de la carte Journalisation
(« Logs fichier » / « Logs réseau ») doivent être de la même taille — la
grille CSS (`1fr | filet | 1fr`) garantit l'égalité stricte (le flex laissait
les contenus déformer les largeurs). Un espace plus marqué sépare chaque
carte de ce qui la suit (marge basse 28 px). `versionName` 0.0.70.

## 2026-11-11 — v0.0.70 PUBLIÉE : colonnes égales, espacement des cartes

Run 43040424158 **success** sur le tag `v0.0.70` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.70-{debug,release}.apk`.
Attendu : deux colonnes de même largeur dans la carte Journalisation, espace
marqué sous chaque carte. Contrôle visuel des écrans après installation.

## 2026-11-11 — v0.0.71 : P119 — tiroir ☰ mobile, onglets, corrections de rendu

Contrôle visuel complet des 5 écrans /fm (sonde Playwright, viewport 412×915,
harnais 8090) — retours utilisateur : « le rendu n'est pas top sur un tel,
il faudrait comme Open WebUI pouvoir collapse le sidebar plutôt que de le
remonter au dessus ».

Corrections appliquées :

1. **Sidebar en tiroir mobile (P119)** : sous 820 px, la barre latérale n'est
   plus empilée au-dessus du contenu — elle devient un panneau hors-canvas
   (250 px, glissement 0,22 s) piloté par un bouton ☰ fixe en haut à gauche,
   avec voile d'assombrissement (rgba(0,0,0,.45)) et fermeture au clic.
   Vérifié par sonde : tiroir fermé x=-255 → ouvert x=0 → fermé au voile.
2. **Onglets sur une ligne** : la règle mobile `.tabs` était écrasée par la
   règle de base placée plus tard dans `_FM_STYLE` (cascade) — déplacée après ;
   auto-centrage de l'onglet ACTIF au chargement (sinon « Journaux » restait
   hors écran quand on était justement sur cette page).
3. **Marqueur orphelin `@@OWUI_LOGS@@`** : P117 avait retiré la clé du
   dictionnaire des champs mais pas le placeholder du template → le texte
   `@@OWUI_LOGS@@` s'affichait dans « Sécurité & préférences ». Supprimé
   (audit : seul placeholder orphelin du template).
4. **Cases à cocher réalignées** : `.card label` (text-transform, display
   block) et `.card input` (width 100 %) écrasaient `.chk` → case sur sa
   propre ligne, décalée du libellé sur l'écran SearXNG. Exclues via
   `.card label.chk` / `.card .chk input`.

Bugs de fabrication de la passe (corrigés dans la foulée) : variable `o`
locale à `fmSide` puis `ov` toujours hors portée → l'écouteur du voile n'était
jamais attaché (« ov is not defined ») ; variable top-level `sv` dédiée.
Vérifications : 4 pages /fm en 200, tiroir/onglets/marqueur validés par
sonde, `check_patches.py` vert, `py_compile` OK. Harnais 8090 complété
(stubs `searxng_settings_load/save` — le 500 observé venait du harnais, pas
de l'appli). `versionName` 0.0.71.

## 2026-11-11 — v0.0.71 PUBLIÉE : tiroir ☰ mobile, onglets, corrections de rendu

Run 43086150047 **success** sur le tag `v0.0.71` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.71-{debug,release}.apk`.
Attendu sur l'appareil : ☰ qui ouvre/ferme la sidebar en tiroir (voile,
fermeture au clic), onglets sur une ligne avec onglet actif centré, plus de
`@@OWUI_LOGS@@` dans les réglages Open WebUI, cases à cocher SearXNG
alignées. Contrôle visuel hôte fait (5 écrans, harnais 8090, arrêté après
test — conforme à la règle AGENTS.md).

## 2026-11-11 — v0.0.72 : P120 — sidebar et pages /fm alignées sur Open WebUI

Demande : « je voudrais le même visuel et la même façon de se replier ou de
se déplier, la même façon pour l'interaction, seul le contenu change » +
« profite en pour avoir un rendu cohérent avec Open WebUI sur le reste des
pages /fm ».

Relevé dans le frontend compilé (`src-assets/frontend/_app/immutable/`) :

1. **Mécanique sidebar** : largeur `--sidebar-width` défaut **245 px**,
   bornes **220/480** (`ee`/`at`), poignée `#sidebar-resizer`
   (`cursor-col-resize`, `touch-action:none`, pointer capture, flèches
   ←/→ ±10 px), persistance `localStorage.sidebarWidth` posée sur
   `document.documentElement` ; état visible persisté `localStorage.sidebar`
   (mobile fermé par défaut) ; bouton `#sidebar-toggle-button`
   (`rounded-lg`, `hover:bg-gray-100 dark:hover:bg-gray-850`, icône `size-4`,
   aria-label « Open/Close Sidebar ») ; items `rounded-xl px-2 py-1.5` avec
   sélection `bg-black/[0.035] dark:bg-white/[0.045]` ; bordure
   `border-e gray-50 / gray-850/30`.
2. **Thème** : corps light `#000/#fff`, dark `#eee/#171717` (le nôtre était
   déjà aligné) ; palette gray oklch neutre convertie en hexa
   (50 `#fafafa` … 900 `#171717`) ; rayons `lg .5rem · xl .75rem · 2xl 1rem` ;
   placeholder `#b4b4b4`.

Implémentation (P120) :

- sidebar : `width: var(--sidebar-width)` (220–480), head avec bouton de repli
  (SVG panneau), poignée `#sidebar-resizer` (`role="separator"`, `tabindex=0`),
  items en flex `rounded-xl` ;
- état unifié `body.sidehide` : desktop ouvert par défaut, mobile **fermé**,
  mémorisé (`localStorage.sidebar`) ; le ☰ s'affiche sur mobile **et** en
  desktop replié ; le voile ne sert qu'au tiroir mobile ;
- persistance : `localStorage.sidebarWidth` à chaque fin de drag et au clavier,
  relue au chargement ;
- harmonisation des pages : rayons OWUI sur boutons, cartes, champs de saisie
  et recherche, placeholder `#b4b4b4`, palette gray (fond sidebar `#fafafa`,
  bordures `#e7e7e7`).

Contrôle (sonde Playwright, harnais 8090) — tout est vert :

| Test | Résultat |
|---|---|
| Desktop défaut | visible, 245 px, ☰ masqué |
| Repli / réouverture | `sidehide` posé/enlevé, ☰ visible au repli |
| Persistance repli | conservé après rechargement |
| Drag poignée | 245 → 345 px, `sidebarWidth=345` persisté |
| Flèche → | 345 → 355 px |
| Mobile défaut | caché, ☰ visible ; ouverture tiroir + voile ; fermeture au voile |
| Mesures pixels | sidebar `#fafafa` sur 245 px, bordure `#e7e7e7` (gray-200) |

`versionName` 0.0.72.

## 2026-11-11 — v0.0.72 PUBLIÉE : sidebar et pages /fm alignées sur Open WebUI

Run 43116659902 **success** sur le tag `v0.0.72` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.72-{debug,release}.apk`.

Vérification mobile demandée (sonde 412×915, 5 écrans) : **0 px de
débordement horizontal** partout, tiroir ☰ fermé par défaut sur chaque écran,
tiroir ouvert conforme (fond `#fafafa`, bordure `#e7e7e7`, voile assombrissant),
onglets sur une ligne avec actif auto-centré, thème sombre `#171717` mesuré.
Contrôle desktop (1280×900) : sidebar inline 245 px, ☰ masqué, toggle en tête,
mesures pixels conformes. Fonctionnel : repli/réouverture, persistance de
l'état et de la largeur (drag 245→345 persisté, flèche → ±10 px).

## 2026-11-11 — v0.0.73 : P121 — rétraction en icônes seules + icônes Open WebUI

Demandes : « il manque la rétraction avec juste les icônes, le gros bouton est
moche et inutile si il y a la rétraction avec juste les icônes » +
« reprend la façon de faire les icônes ou reprends même ceux de OpenWebUI ».

Relevé dans le sprite du frontend Open WebUI
(`src-assets/frontend/_app/immutable/chunks/wN8N8j40.js`, 127 icônes) :

1. **Icônes** : extraction programmatique des 13 SVG utilisés par la sidebar
   (`folder, list, pdf-logo, image, code, markdown-logo, package, settings,
   brain, search, tools, page-text, sidebar-expand`) — même `viewBox 0 0 24 24`,
   `stroke="currentColor"` `stroke-width 1.5`, `stroke-linecap/linejoin round`
   que le composant `Icon` d'Open WebUI ; les émojis des entrées sont retirés.
2. **Structure** : chaque lien/groupe devient
   `<span class="si">icône</span><span class="sl">libellé</span>` avec
   `title="<libellé>"` (infobulle native en mode icônes).

Implémentation (P121) :

- **Suppression du ☰** : règles CSS `.sidebtn`, bouton HTML `#sidebtn` et
  écouteur JS supprimés ; `body.sidehide` disparaît au profit de
  `body.sideicons` ;
- **Mode icônes seules** (`body.sideicons`) : `width/min-width/max-width`
  56 px, `.sl` masqué, liens et titres centrés, `#sidebar-resizer` masqué,
  groupes `details` forcés ouverts (clic sur `<summary>` neutralisé pour ne
  pas replier l'arbre), bouton de repli qui met à jour son `title` ;
- **Bouton de repli** : icône `sidebar-expand` d'Open WebUI (l'ancien SVG
  maison rect+barre est remplacé) ; il bascule `icons ↔ full` et persiste
  `localStorage.sidebar` ;
- **Mobile** : la sidebar n'est plus un tiroir caché — c'est une **colonne
  d'icônes permanente de 56 px** (contenu décalé `padding-left: 68px`,
  `.ver` décalé à 66 px) ; le mode plein s'ouvre en **overlay avec voile**
  (`body:not(.sideicons) .side` + `.sideov.on`) et un clic sur le voile
  revient aux icônes ; mobile démarre toujours en icônes ;
- **Padding haut mobile** : maintenu à 58 px (le FAB P40 reste fixé en haut
  à droite — un passage à 14 px a fait chevaucher le FAB, corrigé après
  mesure `tab_y=62 > fab_bottom=52`) ;
- **Transition** : `width/min/max .18s ease` (desktop) et `.2s ease` (mobile)
  pour un repli progressif.

Contrôle (sonde Playwright `ui_probe6.py`, harnais 8090) — tout est vert :

| Test | Résultat |
|---|---|
| Desktop défaut | déployé 245 px, titre « Réduire en icônes », 12 icônes |
| Clic repli | 56 px, `.sl` masqué, resizer masqué, groupes ouverts, titre basculé |
| Infobulle | `title="Journaux"` présente |
| Persistance | icônes conservé après rechargement ; retour plein 245 px conservé |
| ☰ | `#sidebtn` absent (0 occurrence) |
| Mobile défaut | colonne 56 px, 0 px de débordement |
| Mobile plein | overlay 245 px + voile `sideov on` |
| Voile | retour aux icônes (56 px) |
| Débordement | 0 px sur les 5 écrans |
| Chevauchement FAB/onglets | False (`tab_y=62`, `fab_bottom=52`) |

`versionName` 0.0.73.

## 2026-11-12 — v0.0.73 PUBLIÉE : rétraction en icônes seules + icônes Open WebUI

Run 43123876070 **success** sur le tag `v0.0.73` — chaîne gardée : verifier_tag ✓
+ check_apk ✓. Assets `OpenWebUI_Android-0.0.73-{debug,release}.apk`.

Revalidations supplémentaires : thème sombre en mode icônes (desktop 56 px +
fond `#171717` mesuré, mobile colonne 56 px sans débordement), chevauchement
FAB/onglets corrigé (`tab_y=62 > fab_bottom=52`), harnais 8090 arrêté après
les tests (0 processus survivant).

## 2026-11-12 — v0.0.74 : P122 — pied de page dégagé de la colonne en mode icônes

Demande : « openwebui android version depasse dans fm quand la side barre est
retracte ».

Diagnostic : le pied de page `.ver` (« OpenWebUI Android 0.0.73 ») est
`position:fixed; left:10px` — en mode icônes la colonne ne fait que 56 px, le
texte (~130 px) débordait donc sur le contenu principal (et chevauchait la
bordure de la colonne).

Correctif (P122) :

- `body.sideicons .ver { left: 66px; }` — le texte démarre à droite de la
  colonne (56 + 10 de marge) ;
- transition `left .18s ease` sur `.ver`, alignée sur celle de la sidebar
  (dépliement sans saut) ;
- mobile : inchangé (règle média déjà à `66px`, affichage masqué ≤480 px).

Contrôle (sonde, harnais 8090) :

| État | `.ver` x | Colonne droite | Conforme |
|---|---|---|---|
| Plein (245 px) | 10 | 245 | ✓ (sur la sidebar, comme depuis P120) |
| Icônes (56 px) | **66** | 56 | ✓ hors colonne |
| Mobile 412 px | masqué (`display:none`) | 56 | ✓ |

`versionName` 0.0.74.

## 2026-11-12 — v0.0.74 PUBLIÉE : pied de page dégagé en mode icônes

Run 43140337496 (tag `v0.0.74`) **success** — assets
`OpenWebUI_Android-0.0.74-{debug,release}.apk`, release publiée à
02:21:35Z. Note : deux échecs transitoires de `gh` en cours de surveillance
(EOF sur l'API GitHub) — le build n'a pas été en cause, relancé à l'identique
avec succès.

## 2026-11-12 — v0.0.75 : P123 — icône « fichier + roue crante » du bouton flottant /fm

Demande : remplacer l'icône trombone 📎 du bouton flottant vers `/fm` par
« une icône trombone avec roue crante ou quelque chose de similaire afin de
montrer que c'est fichier et paramètre de l'application ».

Diagnostic :

- cible unique : `&#128206;` (📎) = `#fab-spa`, injecté par
  `patch_files_button()` (`prepare_src.py`), un seul `</body>` et un seul
  `fab-spa` dans `index.html` ;
- le sprite d'Open WebUI (`immutable/chunks/wN8N8j40.js`) ne contient **ni
  `paperclip` ni `gear`** (123 noms relevés) : l'icône est **dessinée**, au
  trait d'Open WebUI (viewBox 24, `stroke-width` 1.5, `currentColor`).

Correctif (P123) :

- constante `_FAB_SVG` dans `prepare_src.py` : document à pli + 3 lignes,
  engrenage **8 dents** en bas à droite (rayons 4.9 / 3.55, trou 1.65),
  disque de fond `#3b82f6` (couleur du FAB) pour détourer la roue du
  document — 22 px dans le disque de 42 px ;
- `title` du bouton : « Fichiers et paramètres de l'application — glisser
  pour déplacer » (l'ancien parlait seulement des PDF/téléversements) ;
- `check_patches.py` (contrôle renforcé, justifié : nouveau patch, un
  retour d'émoji ou un `index.html` régénéré sans patch ne doit plus passer) :
  `#fab-spa` exigé, `&#128206;`/📎 interdit, `<svg stroke-width="1.5">` exigé.

Validation :

- constante Python **identique octet à octet** au SVG de l'prototype validé
  visuellement (comparaison avec `/tmp/opencode/fab_iconB.py`) ;
- `prepare_src.py` régénéré (117 opérations, 2 min 17) — régénération
  déterministe : mêmes 3 fichiers `src-assets` modifiés qu'avant (P106/P70)
  + l'icône ;
- `py_compile` + `check_patches.py` : **OK** ;
- sonde Playwright (serveur statique 8090, arrêté après test, 0 survivant) :
  FAB 42×42, SVG 22×22 **contenu dans le disque**, `title`/`href=/fm`
  conformes, aucun émoji, aucun débordement horizontal — thème clair **et**
  sombre (captures `fab_light.png` / `fab_dark.png`, lisibilité confirmée à
  taille réelle).

`versionName` 0.0.75.

## 2026-11-12 — v0.0.75 PUBLIÉE : icône « fichier + roue crante » du FAB /fm

Run 43187163673 (tag `v0.0.75`) **success** — build 5 min 04 s, assets
`OpenWebUI_Android-0.0.75-{debug,release}.apk`, release publiée à
09:01:38Z.

Note d'incident maîtrisé : le `git push --tags` a aussi publié une ancienne
balise locale `v0.0.50` jamais poussée, ce qui a déclenché une build non
voulue (run 43187165219) — **annulée** (`gh run cancel`) et balise retirée du
remote (`git push --delete refs/tags/v0.0.50`) avant toute release ; la liste
des releases est inchangée (v0.0.50 absente). À l'avenir : pousser le tag
nommé (`git push origin v0.0.75`), pas `--tags`.

## 2026-11-12 — v0.0.76 : sidebar responsive (P124) + icônes/style OWUI des pages /fm (P125)

P124 — responsive de la sidebar /fm (règle utilisateur demandée) :

- téléphone **≤600 px** : plus de colonne permanente — la sidebar devient un
  tiroir hors-canvas (`transform: translateX(-100%)` + `visibility: hidden`),
  ouvert par le nouveau bouton `#side-open` (icône `sidebar-expand` du sprite
  OWUI, haut à gauche, `display:flex` uniquement ≤600 px) ;
- le voile `.sideov.on` pilote l'affichage par le sélecteur
  `.sideov.on ~ .wrap .side` (**`~` et pas `+`** : le bouton `#side-open` est
  inséré entre `.sideov` et `.wrap` dans le gabarit) ; fermeture au clic
  sur le voile (hors tiroir) ;
- toggle de repli et poignée de redimensionnement masqués ≤600 px
  (inutiles dans un tiroir) ; `.main{padding:58px 12px 12px 12px}`,
  `.ver{left:10px}` ;
- tablette **601–820 px** inchangée (colonne d'icônes 56 px, padding 68 px,
  pas de `#side-open`) ; desktop **≥821 px** inchangé (245 px + resizer).

P125 — icônes et style des pages /fm calqués sur Open WebUI (seul le
contenu change) :

- extraction des icônes du sprite OWUI (`wN8N8j40.js` : `e.name==="…"` →
  variable → `FN=k('…')`), **17 icônes** extraites puis validées visuellement
  (planche `/tmp/opencode/icons_preview.png`), 16 ajoutées à `_FM_ICONS`
  (29 en tout, `code` déjà présent) ;
- table `_FM_EMO_ICO` : les **23 entités d'émojis** des pages (`&#9654;` ▶,
  `&#9208;` ⏹, `&#8635;` ↺, `&#9888;` ⚠, `&#9989;` ✅, `&#9881;` ⚙, 🔌 🔍 💾
  🤖 📑 🔒 🔧 📝 📷 📄 🌐 📥 🗅 🛠 📦 💬) → icônes (`play, stop, refresh,
  info, check, settings, plug, search, save, spark, database-script, lock,
  code, page-text, clock, list, globe, download, trash, tools, package,
  chat-bubble`) ; le sélecteur de variation `&#65039;` (toujours accolé à
  🛠/⚠) est **supprimé** ;
- décorateur `_fm_deco()` : appliqué **une fois sur le document complet**
  retourné par `_fm_page` (contrôle préalable : 43 entités, **0 dans un
  attribut**, 0 dans le CSS, 0 dans le JS → le remplacement ne peut pas
  casser le gabarit) ; substitution `@@VAR@@` faite AVANT `_fm_page`, donc
  sans conflit avec les placeholders `@@ICO:` ;
- **3 exceptions** ciblées par placeholder `@@ICO:nom@@` : Fichiers journaux
  → `folder`, Index des documents → `grid`, Nettoyer l'index → `refresh`
  (la table générique donnerait `list`/`trash`/`trash`) ;
- **style OWUI** relevé dans `0.D7xLj0AB.css` et appliqué à `_FM_STYLE` :
  boutons `h-7 px-2.5 text-xs font-normal rounded-lg` → 28 px, padding
  0 10 px, 12 px, graisse 400, radius .5rem, `inline-flex` (icône + libellé
  alignés, `vertical-align: middle` pour les boutons dans le texte) ;
  primaire `bg-gray-900`/dark `gray-100` (déjà en place), secondaire
  **blanc + bordure** (`.ghost`, `.btn2` → `--btn2:#ffffff`/dark `#1f1f1f`
  + `border:1px solid var(--border)`) ; champs `px-2 py-1.5 text-[0.6875rem]`
  → 6×8 px, 11 px, `outline:none`, focus **blue-400** (`#60a5fa`) ;
  `textarea` idem ; cases à cocher = **règle OWUI reprise telle quelle**
  (14 px, `appearance:none`, radius .25rem, bleu 600 cochée, coche SVG
  blanche en `:after`, placée APRÈS `.card input` pour lui primer dessus) ;
  `html{word-break:break-word}` ; palier **≤480 px** : boutons à 34 px
  de haut (cible tactile).

`check_patches.py` (contrôle **ajouté**, aucun contrôle affaibli —
justification : nouveau patch, un module régénéré sans décorateur ou un
CSS écrasé ne doit plus passer) : nouvelle fonction `check_p125_fm()` —
`_fm_deco` défini et appelé dans `_fm_page` (prepare_src ET module généré),
table `_FM_EMO_ICO` complète (23 entrées), **toutes les entités du module
couvertes** par le décorateur, placeholders `@@ICO:folder/grid/refresh`
présents et sans orphelin, motifs de style OWUI exigés (coche checkbox,
word-break, 28 px, 11 px, secondaire bordé). Contrôle **réactif vérifié** :
8 sabotages détectés (décorateur retiré, clé de couverture retirée, entité
neuve non couverte, CSS 28 px cassé, checkbox cassée, word-break disparu,
secondaire débordé, placeholder orphelin) + arbre réel vert.

Validation :

- `py_compile` prepare_src + android_fm : **OK** ; `check_patches.py` : **OK** ;
- sonde `p125_probe.py` (harnais 8090, **arrêté après test, 0 survivant**) :
  4 pages (accueil, réglages, journaux, maintenance) × 2 thèmes — **0 entité
  d'icône dans le DOM**, **0 émoji littéral**, icônes SVG rendues dans les
  titres et boutons, boutons 28 px/8 px radius/12 px/400, champs 11 px sans
  contour + focus blue-400, cases 14 px avec coche, `html word-break:
  break-word`, secondaire blanc bordé, aucun débordement horizontal ;
- sonde `p124_probe.py` rejouée (non-régression) : tél fermé `side_x=-56`
  hidden / `#side-open:flex` / pad 12 px ; tél ouvert `x=0 w=245` visible +
  voile + libellés ; refermé ; tablette colonne 56 px pad 68 px sans
  `#side-open` ; desktop 245 px + resizer pad 20 px — **tous verts** ;
- validation visuelle des captures (`p125_*.png`) : rendu conforme OWUI
  en clair **et** sombre (labels des cartes, boutons, champs, icônes).

`versionName` 0.0.76.

## 2026-11-12 — v0.0.76 PUBLIÉE : sidebar responsive + icônes/style OWUI

Run 43303454033 (tag `v0.0.76`) **success** — release publiée à 20:49:25Z
avec les 2 APK (`OpenWebUI_Android-0.0.76-{debug,release}.apk`). Push du
tag nommé (`git push origin master v0.0.76`), aucun `--tags`.

Captures de validation rangées dans le projet sous `home/tmp/`
(16 fichiers : `p125_*` 4 pages × 2 thèmes + secondaire, `p124_*` responsive
+ planche, `icons_preview` — données de test neutres, aucun secret).

Correction (2026-11-12) : les captures de validation ne sont pas dans le
projet — elles sont rangées sous `~/tmp` (`/data/data/com.termux/files/home/tmp`),
emplacement voulu par l'utilisateur (demande explicite, en dehors de la règle
d'isolation). Le sous-dossier `home/tmp/` provisoirement créé dans le projet
a été retiré.

## 2026-11-15 — v0.0.77 : toggles des outils web/code respectés (P126)

**Signalement utilisateur** : les outils web et code restaient *visibles et
actifs même avec le toggle désactivé* (icônes du composeur). Demande : vérifier
un éventuel effet de bord de nos patchs (« normalement ça fonctionne bien sans
tes patch »).

**Audit (code généré vs sources vierges du wheel amont)** :

- `utils/tools.py` : 2 écarts de gate — **P18** (outils web exposés sans
  condition : `is_builtin_tool_enabled`, `get_model_capability` ET
  `features.get('web_search')` supprimés) et **P28** (`compile_typst` ajouté
  en fin de fonction, hors de tout gate) ;
- `utils/middleware.py` : **0 diff** (gates `execute_code` et DETECT_CODE
  conformes à l'amont) ; `routers/utils.py` : 3 lignes (P14, import black
  lazy — sans rapport) ; `tools/builtin.py` : nos patchs documentés
  (fetch_url, journaux, fichiers) — aucun gate touché ;
- frontend : 5 fichiers modifiés, tous documentés (worker pyodide P38/P103/
  P49a, `nodes/0` P106/P107, `nodes/2` P10, `index.html` P123) — aucun lien
  avec la visibilité des toggles.

**Sonde unitaire `p126_gate_test.py`** (appel réel de `get_builtin_tools`
sur la base SQLite de test, stubs ciblés pour les wheels natifs Android non
chargeables sur l'hôte) : les fuites sont confirmées **avant** correction —
`search_web`/`fetch_url` exposés avec l'icône du composeur désactivée, avec
`builtinTools.web_search` désactivé, avec `capabilities.web_search`
désactivé, et « tout OFF » ; `compile_typst` exposé dans TOUS les cas ;
`execute_code` correctement filtré partout (aucune fuite).

**Décisions utilisateur (2026-11-15)** : le toggle concerné est celui des
**icônes du composeur** ; `compile_typst` doit suivre le toggle **« Outils »**
du modèle.

**Correctif P126** :

- **P18 révoqué** : le patch est retiré (`prepare_src.py`), le gate amont des
  outils web est rétabli tel quel — il respecte donc `features.get('web_search')`
  (icône du composeur), `builtinTools.web_search`, `capabilities.web_search`,
  `web.search.enable` et la permission utilisateur. Pour activer la recherche
  web : actionner l'icône (globe) du composeur ;
- **P28 amendé** : `compile_typst` est conditionné par
  `if ENABLE_TOOLS and is_builtin_tool_enabled('tools'):` (toggle « Outils »
  du modèle) et reste indépendant de la permission de CRÉATION d'outils
  (`workspace.tools`) qui le faisait disparaître à tort (v0.0.11).

**`check_patches.py` (contrôles modifiés, JUSTIFICATION — règle du
2026-11-08)** : le contrôle P28 évolue parce que le patch P28 évolue — il
exige désormais le gate « Outils » (avant : il exigeait l'enregistrement
*inconditionnel*). Le contrôle se **RENFORCE** : (1) `compile_typst` sans gate
= erreur, (2) gate autre que `is_builtin_tool_enabled('tools')` = erreur,
(3) le retour du gate forcé P18 = erreur, (4) l'absence du gate amont
(`is_builtin_tool_enabled('web_search')`, `features.get('web_search')`) =
erreur. L'entrée CHECKS « P18 gate outils web » (motif du gate forcé) est
retirée et couverte par ces contrôles de révocation.

**Validation** :

- sonde `p126_gate_test.py` **verte après correction** : icônes du composeur
  OFF → ni web ni `execute_code` (`compile_typst` reste, gate « Outils » actif
  par défaut — choix utilisateur) ; toggle « Outils » OFF → `compile_typst`
  caché ; toggles modèle web/code OFF (builtinTools et capabilities) → ni web
  ni `execute_code` ; tout OFF → aucun des 4 ; tout ON (référence) → les
  4 outils présents ;
- `py_compile` prepare_src + check_patches + android_fm : OK ;
- `check_patches.py` : OK (116 opérations de préparation, le patch P18 n'est
  plus appliqué) ;
- non-régression `/fm` : sondes P124 + P125 rejouées sur le harnais 8090
  (arrêté après test, 0 survivant).

`versionName` 0.0.77.

## 2026-11-15 — v0.0.77 PUBLIÉE : toggles des outils web/code respectés

Run 43772199254 (tag `v0.0.77`) **success** — release publiée à 23:02:12Z
avec les 2 APK (`OpenWebUI_Android-0.0.77-{debug,release}.apk`). Push du
tag nommé (`git push origin master v0.0.77`), aucun `--tags`.

## 2026-11-17 — Compte rendu audio (`docs/audio.typ` + PDF)

Document demandé : état de la chaîne audio (dictée, transcription de
fichiers, génération de parole TTS, appels vocaux) *avec patch* et
*sans patch*. Faits relevés dans le code généré, `PATCHES.md`, `journal.md`,
et vérifiés par test direct de `transcribe()` (harnais hôte, stubs ciblés).

Nouveau fait vérifié (limite) : avec le moteur STT par défaut `web`, la
transcription d'un fichier audio joint renvoie HTTP 500 (`TypeError`) —
`transcription_handler()` n'a pas de branche `web` (mode dictée client).
Le correctif P127 est proposé au document (message d'erreur clair).
Validé aussi : les petits fichiers (≤ 20 Mo) sont transcrits sans pydub
(la vérification de format échoue silencieusement, `split_audio` rend le
fichier tel quel).

Livrable : `docs/audio.typ` + `docs/audio.pdf` (schéma merman du pipeline,
tableau récapitulatif avec/sans patch, points de vigilance, références
code). Aucun changement de code — aucun bump de version.

## 2026-11-17 — P127-P130 : audio local complet (dictée, voix, fichiers)

Demande : implémenter P127, P128, P129, P130, *valider chaque élément*,
l'audio devant être complètement fonctionnel en local via les API Android et
les méthodes citées. **Aucun commit/push GitHub** — l'utilisateur teste l'APK
avant publication.

**P127 — messages clairs (transcription de fichiers)** : `transcription_handler`
reçoit les branches `web` (« la dictée native ne transcrit pas les fichiers
joints : configurez un moteur STT distant ») et « moteur inconnu » → HTTP 400
au lieu d'une `TypeError` (HTTP 500) quand la fonction retournait `None` ;
garde-fou équivalent dans `_transcribe_whisper` (STT local absent → 503).

**P128 — synthèse vocale locale (API Android)** : pont `AndroidTTS.java`
(`TextToSpeech` natif : `speak`/`stop`/`voicesJson`, événements
`window.__androidTtsEvent`) + shim `app/src/main/assets/tts_polyfill.js`
remplaçant `window.speechSynthesis`/`SpeechSynthesisUtterance`, injecté par
`MainActivity.onPageFinished`. Piège découvert par le test : dans Chromium,
`window.speechSynthesis` est un attribut EN LECTURE SEULE — l'affectation
échoue silencieusement et l'API native (muette dans la WebView) restait en
place ; corrigé par `Object.defineProperty`. Résultat : lecture à voix haute
et voix des appels produites par la voix du téléphone (hors-ligne, sans clé).

**P129 — fin de pydub** (audioop retiré de Python 3.13) : passage en l'état
sans `mediainfo`, compression/conversion locales supprimées, repli octets
d'origine pour le transcodage TTS ; `split_audio` en pur Python : WAV (module
`wave`) et MP3 (frontières de trames MPEG, parseur maison).

**P130 — découpage par les API Android** : `AndroidAudio.java`
(MediaExtractor/MediaMuxer sans transcodage, sorties m4a/webm) pour les
fichiers > 20 Mo hors wav/mp3 ; pont Java→Python `register_audio_split`
(fonction à un argument JSON, `audio_bridge.py`) enregistré par `MainActivity`
au démarrage ; repli : message clair hors appareil.

**Validation (chaque élément)** :

- P127 + P129 + P130-Python : sonde hôte `p127_p129_test.py` **verte** —
  branches `web`/inconnu → 400 avec les bons messages, whisper local → 503 ;
  WAV découpé en morceaux ≤ plafond avec **reconstitution bit-à-bit** du
  contenu d'origine, MP3 découpé sur frontières de trames (entêtes vérifiés),
  petit fichier rendu tel quel, format inconnu sans pont → message clair,
  pont Android simulé → délégation avec les bons arguments ;
- P128 : sonde Playwright `p128_tts_test.py` **verte** (9 scénarios sur le
  JS réellement livré) — délégation speak (id/texte/débit/voix), événements
  start/end/error, file d'attente (ordre strict), cancel → stop + état remis
  à zéro, pause/resume, inertie du shim sans le pont ;
- `check_patches.py` : contrôle `check_audio_locale()` **ajouté** (renforce :
  exige les messages P127, l'absence de pydub dans la chaîne de transcription,
  les splitteurs wave/mp3, le pont P130 Python+Java, le shim P128 et son
  câblage MainActivity) — contrôles verts ;
- Java : compilation validée par le build Gradle (`scripts/build.sh`) ;
  test appareil requis pour le comportement runtime des ponts.

`versionName` 0.0.78 (arbre local). APK de test : `dist/OpenWebUI_Android-0.0.78-debug.apk`.

## 2026-11-17 — Minimalisation de l'empreinte amont + transcode fonctionnel

Demande : « je veux minimiser les modifications du code d'origine ».

**Révision de l'empreinte** (routers/audio/__init__.py) : 4 remplacements
devenus inutiles sont **retirés** — le code amont gère déjà pydub absent par
ses propres try/except (`is_audio_conversion_required` → False, morte
chemin `convert_audio_to_mp3`, `compress_audio` avalée par son try/except).
`transcription_handler` n'est plus réécrit : ses branches `web`/« inconnu »
sont des **ajouts purs** après la chaîne amont intacte. Le découpage ne
remplace plus le corps de `split_audio` : **une ligne d'appel** changée dans
`transcribe()` (`_split_audio_local`) + fonctions ajoutées en fin de module.

**Bilan final de l'empreinte amont** : 19 lignes touchées au total, dont
6 antérieures (P5/P7a-c : try/except d'import) et 13 nouvelles (12 pour
`transcode_audio_to_mp3` + 1 ligne d'appel de découpage) ; le reste du diff
sont des **ajouts** (239 lignes) sans rien modifier. Les volets Java/JS
(P128/P130) : **zéro** modification amont (fichiers neufs + accroches dans
nos fichiers).

**transcode_audio_to_mp3 rendu fonctionnel** (question utilisateur) : le vrai
encodage MP3 est impossible ici (pydub exporte via ffmpeg absent ; MediaCodec
Android ne fournit aucun encodeur MP3 ; encodeur pur Python inutilisable).
Mais inutile : le PCM brut est **enveloppé en WAV** (module `wave`, pur
Python) et les autres formats sont servis tels quels — testé : Chromium joue
un WAV même servi en `audio/mpeg` (`canplay`, durée correcte), et les API STT
acceptent wav/m4a/flac/webm/ogg directement.

**Validations rejouées après révision** : sonde hôte P127/P129/P130 verte
(transcode PCM → WAV vérifié trames/taux/canaux), shim P128 (9 scénarios),
`check_patches.py` avec nouveau contrôle de **minimalité** (les fonctions
amont doivent rester intactes — toute altération future échoue le contrôle).
Build APK relancé.

## 2026-11-17 — P131 : les moteurs locaux morts sortent de l'UI

Demande : « enlever les choix transformers et whisper dans l'UI, est-ce que
c'est simple ? » — oui : l'amont désactive déjà ces options en mode « slim »
quand les moteurs lourds manquent (`features.slim` sur les `<option>`).
P131 transforme cette désactivation en masquage définitif
(`disabled` + `hidden`) par deux micro-remplacements dans le chunk des
réglages audio (`nodes/2.DwSK4ZlF.js`) — structure Svelte amont intacte.

Résultat dans *Réglages → Audio* : les listes ne proposent plus
« Transformers (Local) » (TTS) ni « Whisper (Local) » (STT) ; restent
« Web API » (= voix Android system depuis P128 pour le TTS, dictée native
pour le STT) et les moteurs distants. Une valeur déjà enregistrée reste
affichée (pas de casse de configuration).

Validé : marqueurs présents dans le chunk régénéré, `check_patches` (contrôle
P131), test Playwright du comportement `hidden` sur `<option>` (disparaît de
la liste déroulante, sélection existante conservée).

## 2026-11-17 — P132 : les options RAG mortes sortent de l'UI + release v0.0.78

**P132** (demande « pour le RAG y a-t-il des options non utilisables ? » →
oui, 3 ; puis « oui » pour les masquer) : même technique que P131 (mécanisme
« slim » de l'amont, `disabled`+`hidden` sur les `<option>`) —
« Default (SentenceTransformers) » pour l'embedding et pour le rerank, et
« Token (Transformers) » pour le découpage. Rationale : torch/
sentence-transformers ne sont pas embarqués (embeddings distants par
conception, `RAG_EMBEDDING_ENGINE=openai` forcé par android_main) ; restent
Ollama/OpenAI/Azure, le rerank « External » ou le scoring cosinus, les
découpages Character/Tiktoken (shim embarqué), et les extracteurs embarqués
(pypdf/python-docx/docx2txt/bs4).

Validé : 5 marqueurs P131/P132 présents dans le chunk régénéré,
`check_patches` (contrôles P132), tests P127/P129/P130 et P128 rejoués verts,
doc Typst `maintenance.typ` complétée (P127→P132) et recompilée sans
avertissement.

**Release v0.0.78 lancée sur demande** : vérification complète → commit →
push → tag `v0.0.78` → build CI GitHub (le push de tag déclenche le workflow).

## 2026-11-17 — v0.0.78 PUBLIÉE : audio local + UI assainie (P127-P132)

Run 44186005320 (tag `v0.0.78`) **success** — release publiée à 22:07:22Z
avec les 2 APK (`OpenWebUI_Android-0.0.78-{debug,release}.apk`). Push du
tag nommé (`git push origin master v0.0.78`), aucun `--tags`.

**Purge des releases GitHub** (demande utilisateur) : les 52 releases
antérieures à `0.0.70` (`v0.0.7` → `v0.0.59`) ont été **supprimées avec
leurs APK** ; conservées : `v0.0.70` à `v0.0.78`. Les tags git, eux, sont
conservés (repères d'historique) — suppression possible sur demande.

## 2026-11-17 — P133 (dictée « client ») + P134 (mode vocal local)

**Retour utilisateur** : « Erreur de reconnaissance vocale : client » à l'appui
sur le micro, et « je n'ai pas le mode d'interaction vocale d'actif ».

**Diagnostic dictée (P133)** — la chaîne `AndroidSpeech` retombait sur
`default: "client"` pour tout code non mappé : `ERROR_CLIENT` (5, service qui
redémarre — fréquent au 1er appel ou à une relance immédiate),
`ERROR_TOO_MANY_REQUESTS` (10), `ERROR_SERVER_DISCONNECTED` (11),
`ERROR_LANGUAGE_NOT_SUPPORTED` (12) / `ERROR_LANGUAGE_UNAVAILABLE` (13).
De plus `buildIntent` imposait `Locale.getDefault().toString()` (« fr_FR »)
alors que les moteurs attendent un tag BCP-47 — source d'erreur côté client.
Corrections : relance espacée de 400 ms sur `ERROR_CLIENT` (2 tentatives),
nouveaux cas dans `mapError`, payload `{error, code}` (code Android brut),
libellé français affiché par le shim (le toast amont est
« Speech recognition error: {{error}} »), langue non forcée si le réglage est
vide. Constantes vérifiées dans `android-sdk/platforms/android-34/android.jar`
(parseur de pool de constantes — `javap` absent) : toutes existent en API 34.
Diagnostic TTS associé : `AndroidTTS` affiche un toast explicite quand
`TextToSpeech` échoue à l'init (aucun moteur TTS installé) — cas qui produisait
exactement le symptôme « pas de synthèse vocale » sans la moindre trace.

**Diagnostic mode vocal (P134)** — l'amont n'affiche le bouton « Voice mode »
que si `audio.realtime.enabled` **ou** `audio.stt.engine !== "web"`, puis
refuse l'ouverture de l'overlay avec « Call feature is not supported when using
Web STT engine » (2 autres occurrences) : notre build force `AUDIO_STT_ENGINE=web`
(dictée native) → le mode était inaccessible. La transcription de l'appel passe
par `rb()` → `/api/v1/audio/transcriptions`, qui renvoie 400 en moteur « web ».
Corrections (7 micro-remplacements dans `chunks/BeEbX_lw.js`) : les 3 refus
neutralisés, l'écoute locale ouverte/fermée par la détection de parole amont
(`__callDictation.start/hold`), transcription lue en local
(`__callDictation.text()` remplace `rb()`), et **vrai micro** via
`window.__realMic` → `__origGUM` (le shim de dictée substitue un flux silencieux
au `getUserMedia`, ce qui aurait cloué la détection de parole de l'appel).
Nouveau `app/src/main/assets/call_polyfill.js` (garde-fou 30 s : jamais
d'écoute en boucle qui finirait par transcrire la voix de l'assistant), injecté
par `MainActivity` — le lecteur d'assets est passé en cache générique
(`assetJs(nom)`).

**Validation** : `check_patches` vert (nouveau contrôle `check_mode_vocal` +
`check_js_syntax` étendu au chunk d'appel et aux polyfills d'assets —
justification : un chunk cassé affiche « 500 » au lancement et aucun contrôle
Python ne le voit) ; sondes rejouées vertes : `p127_p129_test`,
`p128_tts_test`, **`p133_speech_test`** (extraction + `node --check` du string
Java, libellés, `__origGUM`), **`p134_call_test`** (micro réel, résultats
finaux, relance, hold, transcription, garde-fou) ; 133 opérations de préparation.

**Publication** : commit → suppression de la release `v0.0.78` → tag `v0.0.78`
repris sur le nouveau commit → CI (régénération des APK) — sur demande.

## 2026-11-17 (suite) — v0.0.78 : reprise du tag et régénération (sur demande)

Demande explicite de l'utilisateur : « corrige, committe, reprends le tag avec
la 0.0.78 et efface la release 0.0.78, puis régénère ».

- **Doc Typst à jour** : `docs/maintenance.typ` (lignes P133 et P134 ajoutées au
  tableau des patchs, après P132) et `docs/audio.typ` (dictée : relance
  `ERROR_CLIENT`, codes mappés, libellés FR, langue non forcée ; nouvelle
  section « Mode d'interaction vocale — fonctionnel en STT local (P134) »
  distinguée des appels *temps réel* `audio.realtime` toujours désactivés ;
  tableau récap et références enrichis ; abstract porté à 0.0.78) — les deux
  PDF recompilés sans warning (0 tableau Markdown, 0 gras Markdown, 0 `*/`).
- **Vérifications** : `check_patches.py` vert, `verifier_tag.py`
  (tag v0.0.78 == versionName 0.0.78), secret-scan (IP/clés) propre.
- **Commit** `76f9e1d` « P133/P134 : dictée sans erreur « client » + mode vocal
  utilisable en STT local » (14 fichiers).
- **Release supprimée** : `gh release delete v0.0.78 --yes` (les 2 APK du run
  44186005320 sont retirés — ils portaient les versions antérieures à P133).
- **Tag repris** : `git tag -d v0.0.78` (était sur `f9afd99`) +
  `git push origin :refs/tags/v0.0.78` + `git tag v0.0.78 76f9e1d` +
  `git push origin master` puis `git push origin master v0.0.78`
  (jamais `git push --tags`) — le tag remote pointe désormais sur `76f9e1d`.
- **CI déclenchée** : run `44196145477` (Build APK, ref v0.0.78) — suivi en
  arrière-plan, verdict à consigner ci-dessous.

## 2026-11-17 (final) — v0.0.78 RÉGÉNÉRÉE

- Run CI `44196145477` (Build APK, ref `v0.0.78` → `76f9e1d`) : **success**
  (2026-11-17T23:05:03Z → 23:08:59Z, ~4 min).
- Release `v0.0.78` republiée avec les 2 APK **regénérés à partir de
  `76f9e1d`** (donc avec P133 et P134) :
  - `OpenWebUI_Android-0.0.78-debug.apk` (251 848 305 o)
  - `OpenWebUI_Android-0.0.78-release.apk` (247 324 000 o)
- Cycle complet conforme à la demande : correction → commit → effacement de
  l'ancienne release → reprise du tag `v0.0.78` (local + remote, jamais
  `git push --tags`) → régénération par la CI.
- Reste : test sur appareil (dictée, mode vocal, lecture à voix haute).

## 2026-11-18 — P135/P136 : verrou d'initialisation du synthétiseur (aucune génération audio)

Symptôme remonté : le mode d'interaction vocale capte et transcrit l'énoncé,
mais **aucun son n'est jamais émis** (ni dans l'appel, ni à la lecture d'un
message), sans erreur ni toast.

**Cause racine (P135, `app/src/main/java/.../AndroidTTS.java`)** : l'initialisation
du `TextToSpeech` n'était déclenchée que par `speak()`, alors que `speak()` n'est
atteint qu'après que `getVoices()` renvoie une liste non vide — or `voicesJson()`
renvoyait `"[]"` tant que le moteur n'avait pas été créé. La boucle d'attente
amont (100 ms) tournait donc *indéfiniment* : verrou silencieux, aucune voix,
aucun son. Correctifs : `voicesJson()` déclenche l'initialisation
(`ensureTts(() -> { })`), les demandes reçues pendant le démarrage sont mises en
file et purgées à la fin de l'init (`initDone`, distinct de `ready` — sinon un
`speak()` prématuré lèverait une erreur), `tts`/`ready`/`initDone` deviennent
`volatile` (lus depuis le thread JavaScript), voix par défaut si la liste reste
vide après `ready`, javadoc mis à jour.

**Garde-fou amont (P136, `scripts/prepare_src.py::patch_tts_lecture()`)** : la
boucle d'attente des voix de l'amont (`Y` dans `chunks/BeEbX_lw.js`) n'avait
aucune borne : sans voix, `nt()` — file de lecture des réponses de l'appel —
restait bloqué sur `await Y(st)`. Trois micro-remplacements (structure amont
intacte) : horodatage de l'attente, lecture forcée au-delà de 5 s sans voix
(voix par défaut du moteur), garde-fous 15 s sur la promesse (`Promise.race` —
un `speak()` sans retour d'événement ne peut plus figer la file). Branché dans
`main()` après `patch_mode_vocal()`.

**Justification du contrôle ajouté à `scripts/check_patches.py`
(`check_tts_lecture()`, branché dans `main()`)** : ces deux patchs sont *silencieux*
— un retour en arrière ne produit aucun symptôme au lancement, seulement un
appareil muet ; aucun contrôle existant ne les couvre. Le contrôle vérifie les
marqueurs Java (`ensureTts(() -> { })`, `initDone`, `ready` volatile) et les trois
motifs JS, plus l'*absence* de l'ancienne boucle non bornée (rétrogradation). Portée
étendue, rien n'est affaibli.

**Deux erreurs de parenthésage corrigées** en cours de route (dumps `})}` mal
décomptés dans le `Promise.race`) — validées par `node --check` sur l'extrait de
`Y` *et* sur le chunk complet avant de relancer `prepare_src.py` (136 opérations,
aucun `ERREUR`/`ÉCHEC`).

**Validation** : `py_compile` + `check_patches.py` vert ; sondes rejouées vertes —
`p128_tts_test` (9 scénarios), `p133_speech_test`, `p134_call_test`,
`p127_p129_test`, et **nouvelle `p136_tts_wait_test`** (4 scénarios sur la fonction
`Y` réellement livrée : voix immédiates → lecture immédiate ; jamais de voix →
lecture forcée ~5 s ; `speak` muet → résolution ~15 s ; voix tardives ~1,2 s ;
piege `speechSynthesis` en lecture seule contourné par `Object.defineProperty`).

**Doc** : `PATCHES.md` (lignes P135/P136), `docs/maintenance.typ` (lignes
P135/P136 au tableau des patchs), `docs/audio.typ` (abstract porté au 18/11/2026,
section « Verrou d'initialisation du synthétiseur — corrigé (P135/P136) »,
tableau récap et références enrichis) — les deux PDF recompilés sans warning
(0 tableau Markdown, 0 gras Markdown, 0 `inline-cite` sans `url`).

**Limite** : `AndroidTTS.java` n'a pas pu être compilé localement (aucun `javac`
sur l'hôte — JDK portable du projet non monté dans cette session, seul le JRE
21 est présent) ; le fichier est validé par relecture et par les contrôles de
marqueurs, la compilation aura lieu au prochain build APK.

**Non committé à ce stade** ; la version reste **v0.0.78** — aucun nouveau tag,
aucune suppression de release, aucune régénération CI sans validation explicite
(règle utilisateur). Piste restée ouverte (non écrite) : **P137**, sérialisation
de la dictée.

## 2026-11-18 — v0.0.78 RÉGÉNÉRÉE (validation utilisateur) : P135/P136 livrés

Demande explicite de l'utilisateur : « crée une version 0.0.78 » — validation
donnée pour le cycle complet de régénération (la version reste v0.0.78, aucun
nouveau numéro).

- **Pré-requis** : `check_patches.py` vert + `TAG=v0.0.78 verifier_tag.py` ✓
  (versionName 0.0.78 == tag) + arbre de travail propre (`eb20a20`).
- **Release précédente déjà absente** : `gh release delete v0.0.78 --yes` a
  répondu « release not found » (et `gh release view` idem) — rien à effacer ;
  à noter que `gh release list` ne montrait que v0.0.77 et antérieures. La
  release créée par la CI porte `created_at` 2026-11-18T00:07:35Z (brouillon
  probable créé entre-temps) et `published_at` 07:23:15Z.
- **Tag repris** : `git tag -d v0.0.78` (était sur `76f9e1d`) →
  `git push origin :refs/tags/v0.0.78` → `git tag v0.0.78 eb20a20` →
  `git push origin master` puis `git push origin master v0.0.78`
  (jamais `git push --tags`) — tag local **et** remote sur `eb20a20`,
  `git describe --tags` = `v0.0.78`.
- **CI** : run `44257851519` (Build APK, ref `v0.0.78`, push sur `eb20a20`) —
  **success** (07:18:30Z → 07:23:20Z, ~4 min 50).
- **Release `v0.0.78` publiée** avec les 2 APK **régénérés depuis `eb20a20`
  (donc avec P135 et P136)** :
  - `OpenWebUI_Android-0.0.78-debug.apk` (251 856 413 o)
  - `OpenWebUI_Android-0.0.78-release.apk` (247 319 128 o)
  (tailles différentes des APK de `76f9e1d` : 251 848 305 / 247 324 000 —
  preuve que les binaires ont bien été reconstruits.)

**Reste** : test appareil — dictée, mode vocal (transcription soumise au chat
*derrière* l'overlay : l'overlay lui-même n'affiche que l'avatar, le micro et
les statuts « Listening… »/« Thinking… », vérifié dans le code amont), et
surtout **génération audio** (P135/P136).

## 2026-11-18 — P137 : en mode vocal, chaque réponse est enfin lue

Retour utilisateur après l'APK régénéré (P135/P136) : « tout semble marcher,
mais en mode vocal je n'ai pas de retour audio, et aucun retour écrit ; les
trois points bougent » — donc la réponse *est générée* (transcription bien
soumise au `submitPrompt` du composeur) mais jamais lue.

**Diagnostic** : le texte n'apparaît nulle part *par conception amont* —
l'overlay n'affiche que l'avatar, le niveau du micro et les statuts
(« Listening… »/« Thinking… ») ; le sous-titre `V` ne porte que l'emoji
(`showEmojiInCall`). La transcription et la réponse vont donc dans le chat
*derrière* l'overlay. Restait l'absence de lecture.

**Cause racine (prouvée par sonde, pas supposée)** : sonde nouvelle
`/tmp/opencode/p137_call_playback_test.py`, qui extrait du chunk la chaîne
RÉELLE (`ct`/`pt`/`wt`/`nt`/`Ue`/`Y`) et la rejoue avec `speechSynthesis`
contrôlé. Résultat *avant* correctif :
- 1ᵉʳ message d'un chat neuf → **lu** ;
- 2ᵉ message du même chat après `chat:finish` → **jamais lu** ;
- changement de chat → lu.

La boucle `nt` se *terminait* (`break`) dès que la réponse était finie et la
file vide, alors que `ct` (`chat:start`, dispatché à **chaque** génération par
la fonction `cl`) ne la relançait que si l'identifiant de chat *changeait*
(`Le!==at`) : les segments suivants s'empilaient dans `rt` sans aucun
lecteur. Comportement amont (nos patchs ne touchaient ni `ct`, ni `pt`,
ni `wt`, ni `nt`).

**Correctif (P137, `scripts/prepare_src.py::patch_appel_lecture()`, 3
micro-remplacements, `break` conservé — aucune boucle orpheline)** :
1. déclaration d'un marqueur de boucle active `ntSig` ;
2. à la fin du tour, `ntSig=null` (elle devra être relancée) ;
3. dans `ct` : `bt[at]=!1` (sinon la boucle relancée se re-arrêtait
   aussitôt — débloqué au 2ᵉ essai de la sonde), relance de `nt` si aucun
   tour n'est associé au signal courant, recréation de l'`AbortController`
   si l'ancien a été annulé (interruption), et `a(q,!0)` remis hors de la
   garde `Le!==at` — sans l'état « parle », la détection de parole resterait
   active pendant la lecture et le micro capterait la voix de l'assistant.

**Justification du contrôle ajouté à `check_patches.py`
(`check_appel_lecture()`, branché dans `main()`)** : ce défaut est
*discret* — l'appel semble fonctionner (micro, transcription, génération) et
seul le 2ᵉ message révèle le silence ; aucun contrôle existant ne couvre la
chaîne de lecture de l'appel. Le contrôle vérifie la présence du marqueur, son
effacement à la fin du tour, la relance + l'effacement du drapeau « réponse
finie », la recréation du signal annulé, l'état « parle » — et deux motifs de
*rétrogradation* (la boucle amont non relançable et le `ct` d'origine).
Portée étendue, rien n'est affaibli.

**Validation** : `prepare_src.py` → 139 opérations, aucun `ERREUR`/`ÉCHEC` ;
`py_compile` + `check_patches.py` verts ; **sonde P137 verte sur les 4
scénarios** (chat neuf, 2ᵉ message du même chat, changement de chat,
reprise après interruption) ; non-régression vertes : `p136_tts_wait_test`,
`p128_tts_test` (9 scénarios), `p133_speech_test`, `p134_call_test`,
`p127_p129_test`.

**Doc** : `PATCHES.md` (ligne P137), `docs/maintenance.typ` (ligne P137 au
tableau des patchs), `docs/audio.typ` (nouvelle section « Réponses de
l'appel : file de lecture — corrigé (P137) » — dont la note que l'overlay
n'affiche aucun texte par conception —, tableau récap et références
enrichis) ; 2 PDF recompilés **sans warning** (0 tableau Markdown, 0 gras
Markdown, 0 `inline-cite` sans `url`).

**Publication** : commit sur `master` puis régénération de **v0.0.78** (tag
repris sur le nouveau commit + CI) — sur demande explicite de l'utilisateur.

## 2026-11-18 — v0.0.78 RÉGÉNÉRÉE (P137 livré)

Demande explicite : « une fois terminé, régénère la version 0.0.78 ».

- **Pré-requis** : `check_patches.py` vert (nouveau `check_appel_lecture`),
  `TAG=v0.0.78 verifier_tag.py` ✓, 6 sondes vertes, 2 PDF recompilés sans
  warning, arbre propre (`5f47747`).
- **Release supprimée** : `gh release delete v0.0.78 --yes` (les 2 APK de
  `eb20a20` sont retirés).
- **Tag repris** : `git tag -d v0.0.78` (était sur `eb20a20`) →
  `git push origin :refs/tags/v0.0.78` → `git tag v0.0.78 5f47747` →
  `git push origin master v0.0.78` (jamais `git push --tags`) — tag local et
  remote sur `5f47747`, `git describe --tags` = `v0.0.78`.
- **CI** : run `44264202171` (Build APK, ref `v0.0.78`) — **success**
  (08:06:49Z → 08:11:12Z, ~4 min 23).
- **Release `v0.0.78` publiée** à 08:11:09Z avec les 2 APK régénérés depuis
  `5f47747` (donc avec **P135, P136 et P137**) :
  - `OpenWebUI_Android-0.0.78-debug.apk` (251 849 321 o)
  - `OpenWebUI_Android-0.0.78-release.apk` (247 322 224 o)
- Lien vérifié (HTTP 200) : `https://github.com/FredSources/Openwebui_Android/releases/tag/v0.0.78`
- Commit journal ci-dessous poussé sur `master` **sans toucher au tag**.

## 2026-11-18 — P138/P139 : messages d'erreur distincts + « Default » → Kokoro

Deux demandes utilisateur le jour même :
(1) message exact « Accès aux appareils multimédias refusé » affiché à tort ;
(2) « de plus si default ne fonctionne pas il faudrait que le default soit
Kokoro.js ».

- **P138 — messages distincts** (`chunks/BeEbX_lw.js` + `chunks/DRZDe0Yd.js`) :
  le bouton « Mode vocal » enveloppait `getUserMedia` ET l'init du worker
  Kokoro dans un *même* `try` — toute erreur Kokoro (modèle injoignable,
  `Voice "alloy" not found`…) affichait « Accès aux appareils multimédias
  refusé ». Découpe en deux `try` : le micro garde le message amont exact +
  `return` (pas d'appel sans micro) ; l'init Kokoro logue
  `Kokoro TTS: …` (toast + `console.warn`) et l'appel s'ouvre quand même.
  (b) dans la file de lecture TTS (`Be`), l'init `he()||(…init())` n'était
  dans aucun `try` : échec = rejet silencieux (aucun son, aucune erreur) —
  interceptée : journal `Kokoro TTS: …`, états « ne parle pas » redressés
  (`p(Me,!1),p(Se,!1)`) puis `return`.
- **P139 — « Default » inutilisable → le default devient Kokoro**
  (`nodes/2.DwSK4ZlF.js` + `nodes/55.s0_1KP7y.js`) : même IIFE dans les
  DEUX chargeurs de `$settings` (`ne` du layout après chargement serveur,
  toutes les routes ; `de` de `/s/[id]`, entrées directes). engine du compte
  vide → sonde de voix ≤ 2 s (polling 150 ms, `AndroidTTS.voicesJson()` puis
  `speechSynthesis.getVoices()`, cache `window.__owuiSysTTS`) ; aucune voix
  ET moteur admin vide → `engine:"browser-kokoro"`, `dtype:"q8"` si absent
  (sinon fp32 ≈ 325 Mo), `voice:"af_heart"`, `defaultVoice` aligné sur
  `config.audio.tts.voice` (la chaîne amont `je()`/`Ce()` n'utilise
  `settings.voice` QUE si `defaultVoice === config.voice` — sinon « alloy »
  → `Voice "alloy" not found`, d'où « Erreur après avoir choisi Kokoro »).
  engine déjà kokoro → normalisation synchrone (voix hors af_/am_/bf_/bm_ →
  af_heart, dtype manquant → q8). Aucun forçage si voix système présentes,
  TTS serveur réglé ou config non chargée ; en mémoire seulement.
- **Validation** : sonde `/tmp/opencode/p138_p139_test.py` — **TOUT VERT**
  (10 contrôles P138a / 4 scénarios, 5 P138b, 14 P139 × 2 fichiers /
  S1-S6, 6 non-régressions : p127_p129, p128, p133, p134, p136, p137).
  `prepare_src.py` → 143 opérations ; `check_patches.py` vert
  (`check_erreur_tts`, `check_default_kokoro`, `check_js_syntax` étendu aux
  nodes 2/55) ; `node --check` vert sur les 4 fichiers transformés ; cibles
  `old` uniques dans le pristine.
- **Docs** : `PATCHES.md` (P138/P139), `docs/maintenance.typ` (tableau),
  `docs/audio.typ` (sections P138, P139 + limitation « phonémisation
  toujours anglaise des 28 voix Kokoro ») — 2 PDF recompilés sans warning,
  contrôle grammatical passé.
- **Limitation documentée** : le worker Kokoro embarqué = 28 voix
  (af_/am_/bf_/bm_), phonémisation forcée en anglais
  (`_validate_voice` → en-us/en) — pour du français : « Web API » (voix du
  téléphone) ou moteur distant.
- **EN ATTENTE** : validation utilisateur puis régénération v0.0.78
  (interdit sans validation explicite). Les logs activés côté appareil
  doivent montrer P135/P137 ; P138/P139 exigent une reconstruction de l'APK.

## 2026-11-18 — v0.0.78 RÉGÉNÉRÉE (P138/P139 livrés)

Validation utilisateur : « regenere 0.0.78 ».

- **Pré-requis** : `check_patches.py` vert (`check_erreur_tts`,
  `check_default_kokoro`), `TAG=v0.0.78 verifier_tag.py` ✓, sonde
  `p138_p139_test.py` verte (43 contrôles + 6 non-régressions), 2 PDF
  recompilés sans warning, arbre propre (`527529d`).
- **Release supprimée** : `gh release delete v0.0.78 --yes` (les 2 APK de
  `5f47747` sont retirés).
- **Tag repris** : `git tag -d v0.0.78` (était sur `5f47747`) →
  `git push origin :refs/tags/v0.0.78` → `git tag v0.0.78 527529d` →
  `git push origin master v0.0.78` (jamais `git push --tags`) — tag local et
  remote sur `527529d`, `git describe --tags` = `v0.0.78`.
- **CI** : run `44410135285` (Build APK, ref `v0.0.78`) — **success**
  (22:17:30Z → 22:21:58Z, ~4 min 28).
- **Release `v0.0.78` publiée** à 22:21:52Z avec les 2 APK régénérés depuis
  `527529d` (donc avec **P135 à P139**) :
  - `OpenWebUI_Android-0.0.78-debug.apk` (251 856 313 o)
  - `OpenWebUI_Android-0.0.78-release.apk` (247 335 492 o)
- Lien vérifié (HTTP 200) : `https://github.com/FredSources/Openwebui_Android/releases/tag/v0.0.78`
- Commit journal ci-dessous poussé sur `master` **sans toucher au tag**.

## 2026-11-18 — P140 : Kokoro retrouve son backend (ONNX Runtime Web conservé)

Rétroaction utilisateur sur l'APK régénéré (P138 fonctionne — l'erreur est
enfin visible, non masquée) :
`Kokoro TTS: Error: no available backend found. ERR: [webgpu] TypeError:
Failed to fetch dynamically imported module:
http://127.0.0.1:8080/wasm/ort-wasm-simd-threaded.jsep.mjs`

- **Cause racine** : P13 (`slim_frontend`) supprimait le dossier
  `frontend/wasm/` entier (21 Mo) au titre d'un « ONNX Runtime Web = ML
  navigateur, inutile ici » — mais le worker Kokoro force
  `wasmPaths="/wasm/"` et importe dynamiquement
  `ort-wasm-simd-threaded.jsep.mjs` (44 Ko) + `.jsep.wasm` (21,6 Mo).
  Sans eux, aucun backend (webgpu/wasm) ne peut s'initialiser.
- **Correctif (P140)** : `slim_frontend` ne supprime plus que les source
  maps ; `wasm/` est conservé. MIME vérifiés sur la table embarquée
  Python 3.13 (indépendante de `/etc/mime.types`) : `.mjs → text/javascript`
  (requis pour l'import dynamique), `.wasm → application/wasm`. Le frontend
  extrait est servi à la racine (SPAStaticFiles) : `/wasm/…` résolu.
- **Garde-fou** : `check_wasm_ort` dans `check_patches.py` — présence des 2
  fichiers dans `src-assets/frontend/wasm/` avec tailles minimales (40 Ko /
  20 Mo, anti-troncature) + `wasmPaths="/wasm/"` intact dans
  `kokoro.worker-*.js` (rétrogradation détectée).
- **Validation** : `prepare_src.py` 143 opérations, `check_patches.py` vert,
  sonde `p138_p139_test.py` verte (43 contrôles + 6 non-régressions).
- **Docs** : `PATCHES.md` (ligne P13 annotée + P140), `maintenance.typ`
  (P140), `audio.typ` (prérequis `/wasm/` dans la section P139) — PDF
  recompilés sans warning, contrôle grammatical OK.
- **Régénération v0.0.78** : chaîne ci-dessous (validation utilisateur
  « regenere 0.0.78 » toujours en cours sur cette même release).

## 2026-11-18 — v0.0.78 RÉGÉNÉRÉE (P140 livré)

Suite du « regenere 0.0.78 » utilisateur, après la rétroaction du jour.

- **Pré-requis** : `check_patches.py` vert (avec `check_wasm_ort`),
  `TAG=v0.0.78 verifier_tag.py` ✓, sonde `p138_p139_test.py` verte
  (43 contrôles + 6 non-régressions), 2 PDF recompilés sans warning, arbre
  propre (`e3aceab`).
- **Release supprimée** : `gh release delete v0.0.78 --yes` (les 2 APK de
  `527529d` sont retirés).
- **Tag repris** : `git tag -d v0.0.78` (était sur `527529d`) →
  `git push origin :refs/tags/v0.0.78` → `git tag v0.0.78 e3aceab` →
  `git push origin master v0.0.78` (jamais `git push --tags`) — tag local et
  remote sur `e3aceab`, `git describe --tags` = `v0.0.78`.
- **CI** : run `44413777676` (Build APK, ref `v0.0.78`) — **success**
  (22:40:16Z → 22:45:10Z, ~4 min 54).
- **Release `v0.0.78` publiée** à 22:44:58Z avec les 2 APK régénérés depuis
  `e3aceab` (donc **P135 à P140**, `wasm/` ONNX Runtime inclus) :
  - `OpenWebUI_Android-0.0.78-debug.apk` (258 120 430 o)
  - `OpenWebUI_Android-0.0.78-release.apk` (252 409 897 o)
- Lien vérifié (HTTP 200) : `https://github.com/FredSources/Openwebui_Android/releases/tag/v0.0.78`
- Commit journal ci-dessous poussé sur `master` **sans toucher au tag**.

## 2026-11-18 — P141 : mode vocal, la transcription locale n'arrivait jamais

Résumé utilisateur : « la dictée fonctionne, la lecture automatique de
réponse en audio fonctionne. le mode vocal ne fonctionne pas » — en mode
vocal, « aucun texte n'arrive sur le chat ».

- **Cause racine (conflit matériel)** : le shim de dictée documente déjà le
  conflit : « le MediaRecorder monopolise le micro et le SpeechRecognizer
  natif n'entend rien (no-speech) » — d'où son flux silencieux de
  substitution. Or `Ge` (mode vocal) démarrait le MediaRecorder sur le VRAI
  micro (`__realMic`, P134) exactement quand `__callDictation.start()`
  ouvrait la reconnaissance : le natif était sourd → `text()` vide → aucune
  soumission → rien dans le chat. Étouffement cumulé : la garde amont
  `blob < 100 o` bloquait aussi la transcription locale (le blob est ignoré
  en STT « web »).
- **Correctif (P141)** :
  (a) `Ge` : en STT « web », le MediaRecorder enregistre le flux SILENCIEUX
  (`window.__callSilent()`, polyfill) — il ne sert qu'à déclencher
  `onstop → Qe → De` ; la détection de parole (VAD) et le SpeechRecognizer
  gardent le vrai micro. En STT serveur, le vrai micro reste (blob téléversé).
  (b) `De` : garde `blob < 100 o` réservée au chemin serveur.
  (c) polyfill : repli sur les résultats partiels si le final n'arrive pas,
  fenêtre d'attente `text()` 3 s → 5 s.
  (d) traçabilité device : `console.warn("Call STT: local -> N car.")` +
  toast `Call STT: transcription vide (micro non entendu ?)` si vide.
- **Validation** : sonde `/tmp/opencode/p141_call_stt_test.py` — **TOUT VERT**
  (4 polyfill, 4 Ge, 12 De, 7 non-régressions : p127_p129, p128, p133,
  p134, p136, p137, p138_p139). `prepare_src.py` 145 opérations,
  `check_patches.py` vert (`check_appel_stt_local`).
- **Docs** : `PATCHES.md` (P141), `maintenance.typ` (P141), `audio.typ`
  (section P141) — PDF recompilés sans warning, contrôle grammatical OK.
- **Régénération v0.0.78** : chaîne ci-dessous (itération active sur cette
  release, validation utilisateur « regenere 0.0.78 »).

## 2026-11-18 — v0.0.78 RÉGÉNÉRÉE (P141 livré)

- **CI** : run `44422882568` (Build APK, ref `v0.0.78` → `25a0028`) —
  **success** ; release publiée à 23:45:38Z :
  `OpenWebUI_Android-0.0.78-debug.apk` (258 114 030 o),
  `OpenWebUI_Android-0.0.78-release.apk` (252 409 561 o).
- **Test appareil** : la chaîne P141 est atteinte jusqu'à `De` (toast
  `Call STT: transcription vide (micro non entendu ?)` visible = VAD, fermeture
  d'énoncé, `Qe`, `De` et le toast fonctionnent) MAIS le SpeechRecognizer
  n'a rien entendu : `text()` ressort vide.
- **Cause restante (P142)** : l'analyseur WebAudio (`xt(z)`) tient lui aussi
  le micro réel (client AudioRecord actif) — même effet de silence du
  recognizer natif que le MediaRecorder avant P141.

## 2026-11-19 — P142 : mode vocal, libérer le micro à l'ouverture de l'énoncé

Test appareil P141 : le toast `Call STT: transcription vide (micro non
entendu ?)` s'affiche — la chaîne P141 fonctionne jusqu'à `De` (VAD,
fermeture, `Qe`, `De`, toast) mais le SpeechRecognizer n'a rien entendu.

- **Cause restante** : l'analyseur WebAudio du VAD (`xt(z)`) tient lui aussi
  le micro réel (client AudioRecord actif) — même silence imposé au
  recognizer natif que le MediaRecorder avant P141. Capture concurrente :
  toute capture « MIC » côté web assourdit le SpeechRecognizer (comportement
  documenté par le shim de dictée).
- **Correctif (P142) — démultiplexage temporel du micro** :
  (a) à l'ouverture de l'énoncé, les pistes du micro sont stoppées et
  `z=null` (Ge() en reprendra un frais à la fermeture) ; le recognizer est
  démarré AVANT la libération (ordre garanti) ;
  (b) « la parole continue » = l'activité du recognizer lui-même
  (`window.__callVadHit()` : résultat partiel/final reçu depuis < 800 ms) —
  le VAD muet ne peut plus entretenir `Mt` ; la fermeture survient 2 s après
  le dernier résultat (ou 2,8 s après l'ouverture si le recognizer reste
  muet) ;
  (c) le toast de transcription vide porte la dernière erreur moteur :
  `Call STT: transcription vide (moteur : no-speech)` — diagnostic device
  explicite (« micro tenu » vs « moteur en échec »).
- **Validation** : sonde `/tmp/opencode/p142_call_vad_test.py` — **TOUT VERT**
  (7 polyfill : `__callVadHit` graine/activité/silence/hold + champ `error`
  de `text()` ; 4 ouverture : ordre start→libération, `z` réinitialisé, micro
  conservé en STT serveur ; 8 non-régressions dont p141).
  `prepare_src.py` 148 opérations, `check_patches.py` vert
  (`check_appel_vad`).
- **Docs** : `PATCHES.md` (P142), `maintenance.typ` (P142), `audio.typ`
  (suite P142) — PDF recompilés sans warning.
- **Régénération v0.0.78** : chaîne ci-dessous.

## 2026-11-19 — P143 : préchauffage du recognizer + console JS journalisée

Test appareil P142 : `Call STT: transcription vide (moteur : no-speech)` —
le micro est bien libéré mais le recognizer n'a rien entendu : démarrage
froid (liaison du service, 1-2 s) — l'énoncé est écoulé avant que le moteur
n'écoute, et la fermeture le coupe.

- **(a) Préchauffage** : `__callDictation.warm()` appelé dès l'ouverture de
  l'appel (chunk) — session créée puis annulée (400 ms) : seul le lien de
  service compte ; `start()` annule un préchauffage en cours et le minuteur
  du warm ne cible jamais la session réelle.
- **(b) Grâce d'activité** portée à 2,5 s ; le prêt du moteur (`onstart`)
  entretient l'activité (mesure de la latence de démarrage).
- **(c) Télémétrie device** : le toast de transcription vide embarque code
  d'erreur brut + latence : `Call STT: transcription vide (moteur :
  no-speech #7 (prêt à 812 ms))` — distingue « micro tenu » / « moteur
  froid » / « moteur en échec » ; suffixe `(jamais prêt)` si le moteur n'a
  jamais démarré.
- **(d) Console JS captée dans data/logs/exec.log** (`onConsoleMessage` +
  `journalConsole`, même fichier que les journaux Python) : traces
  `[call-dict]`, `Call STT:`, `Kokoro TTS:` consultables dans `/fm` →
  Journaux **et lisibles à distance** via `/fm/logs/tail` (diagnostic
  direct depuis l'hôte, sans logcat — verrouillé par Android).
- **Validation** : sonde `/tmp/opencode/p143_call_warm_test.py` — TOUT VERT
  (7 polyfill, 3 diagnostic). `prepare_src.py` 149 opérations,
  `check_patches.py` vert (`check_appel_diag`). Java non compilable
  localement : validation par les marqueurs + test appareil.
- **Docs** : `PATCHES.md` (P143), `maintenance.typ` (P143), `audio.typ`
  (suite P143) — PDF recompilés.
- **Accès diagnostic** : serveur de l'appareil sur `localhost:8080`
  (réseau partagé Termux), `/fm/logs/tail` avec le token admin — les
  prochains tests sont lisibles en direct depuis l'hôte.

## 2026-11-19 — v0.0.78 RÉGÉNÉRÉE (P143 livré)

- **CI** : run `44476750726` (Build APK, ref `v0.0.78` → `5daa530`) —
  **success** ; release publiée à 07:09:33Z :
  `OpenWebUI_Android-0.0.78-debug.apk` (258 115 130 o),
  `OpenWebUI_Android-0.0.78-release.apk` (252 414 013 o).
- **Validation** : sonde p143 (10 contrôles) + p142 (11 contrôles + 8 non-
  régressions) vertes avant build ; `check_patches.py` vert.
- **Attendu au test appareil** : mode vocal transcrit les énoncés dans le
  chat ; en cas d'échec, le toast porte code erreur + latence
  (`no-speech #7 (prêt à …)`) et les traces `[call-dict]` / `Call STT:` sont
  lisibles dans `/fm` → Journaux et via `/fm/logs/tail`.
- Commit journal ci-dessous poussé sur `master` **sans toucher au tag**.

## 2026-11-19 — P144 : écoute permanente, fin de la troncature de début

Constat utilisateur : « toute la chaîne est fonctionnelle, mais le début de
ma phrase est tronqué » — et « ce problème n'apparait pas en mode dictée ».
Clé : en dictée, le recognizer démarre AVANT la parole (le tap précède la
phrase) ; en mode vocal, il démarrait AU début de la parole (déclenché par la
détection) : les ~300-500 premiers ms (latence de démarrage) étaient perdus.

- **(a) Écoute permanente** : `warm()` = `start()` — le recognizer écoute
  dès l'ouverture de l'appel ; les énoncés sont découpés par MARQUEURS :
  `mark()` garde l'hypothèse partielle en cours (la phrase dès son premier
  mot — c'était la troncature) et efface l'ambiance (fenêtre de déclenchement
  100 ms) ; relance de session 250 → 150 ms, compteur remis à chaque session
  aboutie ; `stop()` à la fermeture de l'appel (`Ke`).
- **(b) Micro réel réservé au recognizer** : `Ge` branche VAD (analyseur) et
  MediaRecorder sur le flux SILENCIEUX en STT local — plus aucune capture web
  concurrente (conflit documenté par le shim de dictée) ; la libération de
  micro P142b est retirée (arrêter le flux déclencherait l'arrêt anticipé du
  MediaRecorder → `Qe` en plein énoncé).
- **(c) Silenciation TTS** : `__callSpeechGate` vide les tampons à chaque
  image pendant la lecture — la voix de l'assistant n'entre jamais dans la
  transcription, et aucune activité résiduelle ne déclenche un faux énoncé.
- **Validation** : sonde `/tmp/opencode/p144_call_test.py` — **TOUT VERT**
  (5 contrôles : tête de phrase conservée, historique effacé, silenciation
  TTS, segments concaténés + p141/p142/p143 vertes). `prepare_src.py` 153
  opérations, `check_patches.py` vert (`check_appel_permanente`).
- **Docs** : PATCHES.md, maintenance.typ, audio.typ — PDF recompilés.

## 2026-11-19 — v0.0.78 RÉGÉNÉRÉE (P144 livré)

- **CI** : run `44481344297` (Build APK, ref `v0.0.78` → `0b6717b`) —
  conclusion et assets ci-dessous ; tag local/remote sur `0b6717b`.
- **Attendu au test** : le début de phrase n'est plus tronqué (le recognizer
  écoute avant la parole, comme en dictée) ; en cas d'écart, les traces
  `[call-dict]` restent lisibles via `/fm/logs/tail`.

## 2026-11-19 — P145/P146/P147 : tiling, écho IA, faux « aucun son »

Trois retours appareil suite à la validation de P144 (« ok ca fonctionne »),
traités ensemble (2026-11-19T13:17Z).

- **P145 — bip de « tiling » au début/fin de dictée et à chaque réactivation
  du micro** : cause = le canal `STREAM_NOTIFICATION` joué par le service de
  reconnaissance. `AndroidSpeech.java` : mute ciblé (`ADJUST_MUTE`) avant
  `startListening()`, dé-mute différé 800 ms après `stop()`/`cancel()`
  (`scheduleUnmute`, annulé si un nouveau cycle commence), restauration
  `unmuteNotifNow()` (seulement si muet par nous — l'état muet de
  l'utilisateur est respecté). `MainActivity.java` : champ `androidSpeech`,
  dé-mute garde-fou dans `onDestroy()` et avant `Process.killProcess` dans
  `restartApp()` (le mute est un état système persistant qui survivrait à la
  mort du process). Seul le canal notification est touché ;
  `MODIFY_AUDIO_SETTINGS` déjà au manifeste. **Non compilable en local**
  (aucun `javac`) → validation device finale à faire.
- **P146 — « la conversation continue toute seule »** : le recognizer
  (écoute permanente P144) livre des résultats TARDIFS après l'extinction du
  TTS ; l'activité résiduelle entretenait le VAD et rouvrait des énoncés sur
  la voix de l'assistant. `call_polyfill.js` : `__callSpeechGate(muted=true)`
  arme `graceUntil = now + 2500 ms` ; pendant la grâce, `onresult` ignore
  les résultats tardifs (trace `résultat ignoré (grâce post-TTS)`),
  `__callVadHit()` renvoie `false`, `onstart` n'entretient pas l'activité,
  `mark()` refuse l'énoncé (trace `énoncé refusé (grâce post-TTS)`) ;
  `stop()` remet `graceUntil = 0` (réouverture propre).
- **P147 — « aucun son entendu » affiché alors que le silence est normal** :
  `prepare_src.py` : nouvelle fonction `patch_appel_silence()` chaînée sur
  la sortie P142c — `st.error` vide / `no-speech` / `aborted` /
  « aucun résultat » → trace console seulement
  (`Call STT: silence normal, ignoré (…)`, déjà journalisée dans
  `exec.log`) ; vraies erreurs moteur et `st=null` (erreur serveur) gardent
  leur toast. Le contrôle P142c de `check_patches.py` est aligné (motif
  template literal `${ce}`, libellé « moteur : » conservé) — justification :
  P147 reformule le toast, le contrôle enchaîne sans s'affaibrir.
- **Contrôles ajoutés** (`check_patches.py`, `check_appel_silence_grace_tiling`)
  : P145 (canal `STREAM_NOTIFICATION`/`ADJUST_MUTE`, dé-mute différé,
  restauration ≥ 2 endroits, champ `androidSpeech`), P146 (6 motifs du
  polyfill : armement, 4 points de branchement, réinit `stop()`), P147
  (trace « silence normal » présente, toast bloquant amont absent).
- **Sondes** : `p146_call_grace_test.py` (nouveau — 9 scénarios device joués
  dans `node` contre le polyfill réel : VAD hors/grâce, onstart silencieux,
  mark refusé, résultat tardif ignoré, tampons vides, stop réinitialise) ;
  `p141_call_stt_test.py` étendue (4 scénarios P147 : silence normal sans
  toast, `no-speech` sans toast, erreur réseau toastée, `st=null` toastée ;
  extraction du segment `De` réalignée sur la fin reformulée).
- **Chaîne complète : TOUT VERT** — `py_compile` (2 scripts),
  `prepare_src.py` **154 opérations** (+ P147), `check_patches.py` vert,
  `node --check` polyfill, sondes p141 (24 De + non-régressions) / p142 /
  p143 / p144 / p146 (9) toutes vertes.
- **Docs** : PATCHES.md (+P145/P146/P147), todo.md (P144 coché validé
  device ; P145-P147 en attente test appareil), maintenance.typ (+3
  entrées), audio.typ (+section « Retours appareil P145-P147 ») — PDFs
  recompilés (avertissement `**` Markdown corrigé).

## 2026-11-19 — P145 : correctif CI (isStreamMuted → isStreamMute)

- **CI** : run `44532336357` **échec** à l'étape « Build APK » —
  `AndroidSpeech.java:80: error: cannot find symbol / method
  isStreamMuted(int)` : la méthode `AudioManager.isStreamMuted` **n'existe
  pas** dans l'API publique 34 (vérifié : `unzip -p android.jar
  android/media/AudioManager.class | strings` ne montre que `isStreamMute`).
- **Correctif** : orthographe réelle `isStreamMute(int)` (API 23+, minSdk 24
  — conforme) ; aucun autre symbole P145 incriminable (Handler
  `post`/`postDelayed`/`removeCallbacks`, `ADJUST_MUTE`/`ADJUST_UNMUTE`,
  `Context.AUDIO_SERVICE` — tous présents de l'API 1).
- **Contrôle renforcé** (justifié : piège CI avéré) : `check_patches.py`
  P145 exige désormais `isStreamMute(` avec libellé rappelant que
  `isStreamMuted` casse la compilation — une régression d'orthographe ne
  pourra plus passer en local.
- `check_patches.py` vert ; relance de la régénération ci-dessous.

## 2026-11-19 — v0.0.78 RÉGÉNÉRÉE (P145/P146/P147 livrés)

- **CI** : run `44533293871` (Build APK, ref `v0.0.78` → `be206b2`) —
  **success** (4m15s) ; tag local/remote `v0.0.78` forcé sur `be206b2`
  (release supprimée puis recréée, 2 APK : debug + release).
- **Retours attendus au test appareil** : (1) plus de bip de tiling au
  début/fin de dictée (P145 — mute du canal notification) ; (2) la
  conversation ne repart plus toute seule après la réponse (P146 — grâce
  post-TTS 2,5 s) ; (3) plus de message « aucun son entendu » sur un
  silence normal (P147 — trace console à la place).
- **Diagnostic à distance** : traces `[call-dict]`, `Call STT: silence
  normal…`, `résultat ignoré (grâce post-TTS)` dans `/fm/logs/tail`.
- **Audit de minimisation** en cours (demande utilisateur) : 56+ fonctions
  `patch_*` ; la chaîne vocale P134→P147 reste la zone la plus patchée du
  chunk `BeEbX_lw.js`.

## 2026-11-19 — audit de minimisation des patchs (−4 opérations)

Demande utilisateur : « minimiser le nombre de patchs ». Inventaire des
56+ fonctions `patch_*`, focalisation sur la chaîne vocale P134→P147 (zone
la plus patchée : 8 fonctions sur le chunk `BeEbX_lw.js`).

- **P142b + P144c supprimés (−2)** : P142b *insérait* la libération du
  micro à l'ouverture de l'énoncé, P144c la *retirait* — deux opérations
  qui s'annulaient (livré net identique depuis P144). Les deux sont
  supprimées ; un commentaire de fusion documente le retrait. Le contrôle
  `check_patches` « libération rétablie interdite » reste en place (garde
  contre réintroduction future).
- **P134#6 fusionné dans P141b (−1)** : le remplacement « transcription
  locale » était *réécrit* intégralement par P141b (garde blob + trace) ;
  P141b prend désormais le **code amont brut** en entrée et régénère la
  même sortie.
- **P134#7 fusionné dans P144b (−1)** : idem — le remplacement « vrai
  micro » (`__realMic`) est réécrit par P144b (choix du flux silencieux) ;
  P144b prend le motif amont brut en entrée.
- **Résultat** : `prepare_src.py` **154 → 150 opérations** ; P134 passe de
  7 à 5 micro-remplacements (docstrings PATCHES.md/maintenance.typ
  alignées).
- **Preuve d'identité du livré** : après régénération, `git status
  src-assets/` = **0 fichier modifié** (le code produit est strictement
  identique à `be206b2`) — zéro risque fonctionnel, aucune régénération
  d'APK nécessaire au-delà du commit de scripts.
- **Sondes : TOUT VERT** — p134, p138_p139, p141 (24 De + 7 non-rég.),
  p142 (8 non-rég.), p143 (9 non-rég. — 1ᵉʳ passage : 1 échec
  transitoire non reproduit, 2ᵉ passage complet vert), p144, p146 (9) ;
  `check_patches.py` vert.
- **Sonde p134 alignée sur le contrat P144** (mise à jour justifiée, pas
  un affaiblissement) : elle validait l'ancien comportement *remplacé
  délibérément* par P144 et validé device (« ok ca fonctionne ») —
  (1) `hold()` ne stoppe **plus** l'écoute (écoute permanente : la
  fermeture est par `stop()`) ; (2) après `hold()`, `onend` **relance**
  la session (plus de trou d'écoute) ; (3) `mark()` efface l'historique à
  l'ouverture d'un nouvel énoncé (le résultat « après hold » n'est plus
  concaténé à l'ancien contenu). Preuve de préexistence : les 3 échecs
  étaient identiques avec le polyfill d'`a2fd676` (avant P145-P147),
  rejoué explicitement.
- **Reste à faire** : régénération v0.0.78 (commit scripts, livré
  identique) pour garder tag/HEAD alignés.

## 2026-11-19 — v0.0.78 RÉGÉNÉRÉE (audit de minimisation livré)

- **CI** : run `44548137095` (Build APK, ref `v0.0.78` → `d190742`) —
  **success** ; tag local/remote forcé sur `d190742`, release recréée
  (2 APK). Livré identique à `be206b2` (0 diff `src-assets/`) : la
  régénération ne sert qu'à garder tag/HEAD alignés.
- **Bilan de la session** : P145 (bip de tiling), P146 (grâce post-TTS),
  P147 (silence sans toast) livrés + audit −4 opérations ; 7 sondes
  vertes ; `check_patches.py` vert (150 opérations `prepare_src.py`).
- **En attente utilisateur** : validation device P145 (aucun `javac`
  local), P146 et P147 (traces lisibles via `/fm/logs/tail`).

## 2026-11-19 — migration Open WebUI 0.13.0 → 0.13.4 (en cours)

Demande utilisateur : « se maintenir sur la last release » de
github.com/open-webui/open-webui. Dernière release = **v0.13.4** (17 nov
2026) ; projet épinglé sur 0.13.0 (décision D6).

- **Bascule de version** : `scripts/fetch_src.sh` `OPEN_WEBUI_VERSION` →
  0.13.4 ; `vendor/unpacked` réextrait (wheel PyPI 0.13.4 vérifié : 200,
  `py3-none-any`, cap Python `<3.13` identique — neutralisé par P5).
  Le CI lit la version à cet endroit exact → bascule locale+CI ensemble.
- **Relocalisation des 5 fichiers frontend hashés** (minification
  entièrement renommée en 0.13.4) :
  | ancien | nouveau |
  |---|---|
  | `chunks/BeEbX_lw.js` | `chunks/BnHPywC-.js` |
  | `chunks/DRZDe0Yd.js` (TTS) | `chunks/AZSCJQb3.js` |
  | `nodes/2.DwSK4ZlF.js` | `nodes/2.Dki0jDRo.js` |
  | `nodes/55.s0_1KP7y.js` | `nodes/56.DyQrwVL7.js` |
  | `chunks/wN8N8j40.js` (sprite) | `chunks/wCZlPA5v.js` |
- **Audit d'échecs** (`/tmp/opencode/mig_audit.py`, `replace_once`
  tolérant) : **44 patchs appliqués, 28 en échec** — backend Python
  100 % vert (0 échec), tous les échecs sont frontend :
  - `BnHPywC-.js` : 18 (P134 #3/#4/#5, P136 ×3, P137 ×3, P141a/b,
    P142a/c, P143, P144a/b/d, P147, P138a) ;
  - `2.Dki0jDRo.js` : 7 (P131 ×2, P132 ×3, P139a, P10) ;
  - `AZSCJQb3.js` : 1 (P138b) ; `56.DyQrwVL7.js` : 1 (P139b).
- **Correspondances du chunk d'appel** relevées : `De`→`ot` (STT fin
  d'énoncé), `Qe`→`et`, `Ge`→`lt` (stream+MediaRecorder), `Ke`→`Ae`
  (fermeture), boucle VAD `cr`→`Wt`, `V0`→`Zk` (blob), `rb`→`Px` (API
  STT), `jt`→`xr`, `n()`→`i()` (settings), `e(P)`→`e(O)` (énoncé),
  `e(Q)`→`e(N)` (mute), `e(q)`→`e(Z)` (parle), `J`→`X` (MediaRecorder),
  `z`→`W` (stream), `ee`→`de` (chunks), `G`→`ce` (fin d'énoncé),
  `Mt`→`Tt`.

## 2026-11-20 — migration 0.13.0 → 0.13.4 validée + P148 (nouveau besoin)

Suite du 2026-11-19. Chaîne de validation complète, puis livraison
0.0.79_beta.

### P148 — `encode_basic_auth` (repli RFC 7617, aiohttp épinglé)

- **Découverte par le smoke test 8090** (étape jamais sautée, comme
  l'alerte du doc l'impose) : `ImportError: cannot import name
  'encode_basic_auth' from 'aiohttp'` au chargement de `open_webui.main`
  → `routers/auths.py` (introspection OAuth2) et `utils/oauth.py`
  (refresh de token, 2 sites) l'utilisent.
- **Cause** : la fonction n'existe que depuis aiohttp **3.11** ; le
  dépôt épinglle `aiohttp==3.10.10` (`[PIN-REPO] slim: 3.14.5 — « do not
  update to 3.13.3 »`) — **le pin n'est pas bougé**.
- **Repli fidèle** : `BasicAuth(login, password, encoding).encode()`
  (déjà présent en 3.10.10) — équivalence RFC 7617 **vérifiée en
  exécution** : `BasicAuth('id','secret',encoding='latin1').encode()` →
  `'Basic aWQ6c2VjcmV0'`, identique au format attendu.
- **Implémentation** (2 sites, `prepare_src.py` → 153 opérations) :
  (a) `auths.py` : import en `try/except ImportError` + définition de
  repli ; (b) `oauth.py` : garde `if not hasattr(aiohttp,
  "encode_basic_auth")` qui expose la fonction sur le module — les 2
  appels amont `aiohttp.encode_basic_auth(...)` restent **intacts**
  (aucune signature amont modifiée).
- **Contrôle** : `check_p148_aiohttp` dans `check_patches.py` — échec
  si l'import direct est rétabli, si le repli manque, ou si
  l'équivalence `BasicAuth.encode` disparaît.
- **Justification charte** : ajout d'un contrôle dans
  `check_patches.py` → motivé ici (nouveau patch P148, aucun contrôle
  existant affaibli).

### Réalignement des 25 contrôles de `check_patches.py` (motifs 0.13.4)

- **Justification (charte)** : les 25 motifs réalignés (P131/P132,
  P136, P137, P138a/b, P139, P141a/b, P142a, P143, P144b/c, P41b,
  P46c, P106, P107 + marqueurs `node --check`) pointaient sur les
  **noms minifiés de 0.13.0** ; la minification de 0.13.4 renomme les
  identifiants, ce qui produisait de **faux positifs** (« patch mal
  appliqué » alors que le patch est bien présent). Aucun contrôle n'a été
  supprimé ni affaibli : chaque motif a été **relocalisé** sur la
  variable/fonction correspondante de 0.13.4 (cartographie détaillée
  dans l'entrée du 2026-11-19), et la structure logique contrôlée est
  identique.
- **Bug réel trouvé au passage** (P46c/P107) : le 5e paramètre ajouté
  `X=[]` entrait en collision avec le handler `onerror` `X` de `rt()` en
  0.13.4 → `SyntaxError: Identifier 'X' has already been declared` ;
  paramètre renommé **`Pk=[]`** (3 sites : signature, fusion
  `[..._e,...Pk]`, contrôle P46d) — sans ce fix, le bac à sable
  `execute_code` aurait cassé au premier appel.
- **P41b** : seuls les callbacks *message* portent les fichiers
  (`files:W.files||[]`, `W` = données du message, `ge` = worker) ;
  callbacks timeout/erreur sans `files:` (comportement amont préservé).
- **P87** : ancrage court `'6e4);const ce=se=>{'` remplacé par
  `'Math.max(5,TO||120)*1e3);const ce=se=>{'` (le motif à parenthèses
  était trop fragile).

### Validation complète — chaîne VERT

- `prepare_src.py` : **153 opérations, 0 échec** ;
  `check_patches.py` : **0 erreur** (« tous les patchs sont
  correctement appliqués ✓ ») ;
  audit tolérant `mig_audit.py` : **133 appliqués / 0 échec**.
- **`node --check`** : `call_polyfill.js`, `tts_polyfill.js`,
  `pyodide.worker-*.js`, `chunks/BnHPywC-.js` — tous verts.
- **`javac` 25 (OpenJDK 25, classpath `android-sdk/platforms/
  android-34/android.jar`)** : `AndroidSpeech.java`, `AndroidTTS.java`,
  `AndroidAudio.java` compilent **0 erreur** — première validation
  locale du code Java P145/P128/P130 (jusqu'ici « aucun javac local ») ;
  `MainActivity.java` exige Chaquopy + `R` générés (jar Chaquopy 17.2.0
  repéré dans `.gradle-cache`) — non compilable seule, hors périmètre du
  patch.
- **Sonde globale de non-régression** `/tmp/opencode/
  probe_migration_0134.py` (consolide les 7 sondes purgées) :
  **74/74 contrôles verts** — chunks 0.13.4, P131-P147, bac à sable,
  worker, motifs amont interdits (non-régressions), Java, javac.
- **Smoke test 8090** (jamais 8080) après P148 : `/` 200, `/health`
  200, `/api/config` 200, `/api/version` 200, `/favicon.ico` 200,
  SearXNG 8888 → 200 ; erreurs searx bénignes (engines `ahmia`/`torch`
  absents du slim, wikidata 403 externe) ; **aucun traceback
  applicatif** ; processus et ports libérés proprement après test
  (`pgrep` vide, 8080/8090/8888 libres).
- **Version backend `0.0.0`** : non-régression — `env.py` lit
  `package.json` (absent du wheel → repli `{'version': '0.0.0'}`),
  mécanisme identique en 0.13.0.

### Documentation

- `PATCHES.md` : titre → 0.13.4, 5 chunks renommés, **P148** ajouté.
- `docs/maintenance.typ` : version → 0.13.4 (architecture, sources,
  annexe), section « Mise à jour d'Open WebUI » **réécrite en 11
  étapes** avec la leçon de cette migration (bascule via `fetch_src.sh`,
  relocalisation des chunks hashés, réalignement justifié des contrôles,
  scan d'imports contre les pins, smoke test qui a attrapé P148),
  ligne **P148** au tableau des patchs — `maintenance.pdf` recompilé
  (0 warning).
- `docs/audio.typ` : 5 chunks renommés — `audio.pdf` recompilé (0
  warning).

### Livraison 0.0.79_beta

- **Commit** `180d183` (850 fichiers : scripts + doc + `src-assets/` régénéré
  0.13.4) poussé sur `origin master` (`95b2e6e..180d183`) — arbre propre
  (`git status` vide).
- **Garde-fou P93** : `verifier_tag.py` avec `TAG=v0.0.79_beta` →
  `✓ tag v0.0.79_beta == versionName 0.0.79_beta`.
- **Tag** `v0.0.79_beta` créé sur `180d183` et poussé **nommément**
  (`git push -f origin v0.0.79_beta` — jamais `--tags`).
- **CI** : run `44705257612` **success** (5 min 19) — seules annotations :
  dépréciations d'actions GitHub (Node 20, `setup-java@v4`), sans impact.
- **Release** publiée par `github-actions` :
  `https://github.com/FredSources/Openwebui_Android/releases/tag/v0.0.79_beta`
  avec `OpenWebUI_Android-0.0.79_beta-debug.apk` et `-release.apk`.
- **En attente utilisateur** : test appareil de la migration 0.13.4 (login,
  chat, dictée, mode vocal, TTS) + rétroactions ouvertes P145/P146/P147.

## 2026-11-20 17:34 UTC — audit de cohérence P134 (rétroaction device) + évaluation fournisseur realtime « local »

Rétroaction utilisateur sur v0.0.79_beta : « Le mode vocal n'est pas
disponible. La synthèse vocale et le mode dictée sont opérationnels » —
config précisée : **pas de realtime, engine `web`**. Puis : « Ce
comportement me va » (le refus amont en web non-realtime est **voulu**) et
demande d'**évaluer** l'ajout d'un fournisseur realtime « système vocal
local Android » (sans implémenter tout de suite).

### A) Audit de cohérence P134 — 2 patchs MORTS + 3 contrôles morts (faux verts)

Diagnostic factuel (pristine 0.13.4 vs livré, motifs exacts) :

| élément | état | preuve |
|---|---|---|
| P134 #1 (bouton affiché en web) | **MORT** | motif vars 0.13.0 `o()?…engine!=="web"&&(n()?…` → **0 occurrence** dans le pristine 0.13.4 ; « déjà appliqué » est un **faux positif** : son `new` = `"!0"` est présent partout |
| P134 #2 (refus `lo` neutralisé) | **MORT** | motif vars 0.13.0 (`nr`, `o()`, `$t.error`, `f().t`) → **0 occurrence** ; faux « déjà appliqué » car son `new` `"!1){}"` est **partagé avec #3** (`else if(!1){}` le contient) |
| P134 #3 (refus overlay neutralisé) | **VIVANT** | motif vars 0.13.4 `else if(r()?…==="web"){Mt.error(a().t(…))` : 1 dans le pristine → **0 dans le livré** (neutralisé) |
| refus clic (handler `on`) | **actif, voulu** | `engine==="web"){Mt.error(_().t("Call feature…` présent dans le livré — comportement amont conservé (« ce comportement me va ») |
| `check_mode_vocal` : 3 contrôles « refus revenu » | **TOUS MORTS** | motifs vars 0.13.0 (`n()`, `s()`, `$t/f()`) → **0 occurrence** dans le livré : faux verts, ils ne détecteraient aucune régression |

Conséquences fonctionnelles (expliquent la rétroaction) :
- #1 mort → le bouton « Call » du bandeau suit la condition amont
  (`realtime.enabled || engine !== "web"`) → **masqué** en web non-realtime
  = « mode vocal pas disponible » — comportement **confirmé voulu** ;
- #2 mort → le refus clic (`on`) est intact (inatteignable tant que le
  bouton est masqué) ;
- #3 vivant mais **inatteignable en l'état** (branche `current` de `bi`
  jamais prise sans realtime) → devient **essentiel** dès que le mode
  local forcera `current`.

Décisions (au feu vert) :
1. **Retirer P134 #1 et #2** de `prepare_src.py` : patchs morts =
   ajouts inutiles, faux « déjà appliqués » trompeurs (le retrait ne
   change **rien au livré** : leurs motifs sont introuvables).
2. **Garder P134 #3** : nécessaire au mode local (overlay ouvert en
   `current` avec engine `web`).
3. **Réaligner les 3 contrôles « refus revenu »** de `check_mode_vocal`
   sur les motifs 0.13.4 : (a) refus overlay `else if(r()?…` **absent**
   (neutralisé par #3), (b) refus clic `engine==="web"){Mt.error(_().t(…`
   **présent** (comportement amont voulu — contrôle inversé), (c) la
   condition bouton amont reste **présente** (elle doit l'être : le
   bouton est censé être masqué hors realtime). Justification charte :
   les anciens motifs ne compilent plus depuis la minification 0.13.4.

### B) Évaluation — fournisseur realtime « local » (système vocal Android)

Architecture existante cartographiée :
- **serveur** : `realtime.py` = proxy WS `client ↔ bridge ↔ provider`
  (OpenAI/Azure, protocole Realtime PCM 24 k + messages `bridge.*`) ;
  validation `provider not in {'openai','azure'}` (L314) ;
  schéma config `PROVIDER: Literal['openai','azure']`
  (`routers/audio/__init__.py:334`) ;
  handshake exige `model`+`voice`+`transcription_model` (L446).
- **client** (`BnHPywC-.js`) : clic bandeau → si `realtime.enabled` →
  overlay ; **bifurcation unique** dans l'effet d'ouverture `bi` :
  `m(connected||connecting||realtime.enabled ? "bridge" : "current")` ;
  `bridge` → `h().connect()` (WS) ; `current` → boucle existante
  (STT natif `__callDictation` + chat + TTS) — **qui est précisément le
  système vocal Android**.
- **réglages** (`nodes/2.Dki0jDRo.js`) : dropdown provider à **2 options**
  (`openai`, `azure`), champs URL/Key/Model/Voice affichés selon provider.

Modifications nécessaires (évaluation, pas encore appliquées) :

| # | Fichier | Modification | Nature |
|---|---|---|---|
| 1 | `nodes/2.Dki0jDRo.js` | 3ᵉ `<option value="local">` + libellé dans le dropdown Provider | requis |
| 2 | `nodes/2.Dki0jDRo.js` | masquer URL/Key/Model/Voice/Transcription si `PROVIDER==="local"` (aucun `required` ne doit bloquer) | requis |
| 3 | `chunks/BnHPywC-.js` | bifurcation `bi` : `…&&provider!=="local" ? "bridge" : "current"` (le WS n'est **jamais** ouvert en local) | requis — **cœur du patch** |
| 4 | `routers/audio/__init__.py:334` | `Literal['openai','azure']` → + `'local'` (sinon 422 à l'enregistrement) | requis |
| 5 | `routers/audio/realtime.py` | garde propre : si `local`, pas d'exigence model/voice/transcription (L446) + message explicite si un WS arrive quand même (L314) | robustesse |
| 6 | `prepare_src.py` + `check_patches.py` | patchs **P149** (réglages + bifurcation + backend) + contrôles ; nettoyage #1/#2 + réalignement `check_mode_vocal` | process projet |
| 7 | doc | `PATCHES.md`, `maintenance.typ`, `audio.typ` (PDF), `todo.md`, `journal.md` | livrable |

Aucune modification de : refus clic `on` (voulu), boucle `current`
existante (P134/P141-P147), TTS/dictée (confirmés opérationnels).

Points de vigilance à valider **à l'implémentation** :
1. la boucle `current` démarre-t-elle quand l'overlay est ouvert par le
   chemin realtime (`ic.set(!0), Mn.set(!0)`) ? — en 0.0.78 le mode
   `current` était atteint via le test `getUserMedia` du clic ;
2. `required` des champs réglages masqués en local ;
3. libellé i18n de l'option (fallback si clé absente) ;
4. `check_auth`/retry bridge : `m()==="current"` ⇒ jamais de reconnexion
   (vérifié : le `ve(...)` de retry teste `m()==="bridge"`).

## 2026-11-20 22:46 UTC — P149 livré : fournisseur realtime « android » (boucle vocale locale)

Décisions utilisateur de la séance :
- **UI identique au standard** — pas de masquage : « un flag pour désactiver
  l'ensemble », seul le fournisseur reste éditable ;
- **tag `v0.0.79_beta` forcé** (le tag/release existants 0.13.4+P148 sont
  remplacés — choix explicite « recrée 0.0.79_beta »).

### Implémentation — `patch_realtime_android()` (P149, 12 opérations)

1. **template** `nodes/2` : `Co=v("<option> </option> <option> </option>",1)`
   → 3 `<option>` — **piège découvert en Chromium** : le positionneur
   `n(ut,2)` de la 3ᵉ option sortait du template à 2 options →
   `TypeError: Illegal invocation` au montage du select (aucun contrôle
   Python ne le voit : `node --check` passe) ;
2. **dropdown** : 3ᵉ option `android` (idiome exact du TEXT_SPLITTER à
   3 options, variables `xY`/`xZ`/`zB` — `xA`/`xB`/`xT` du plan initial
   **existaient déjà**, collision évitée) ;
3. **bifurcation** `chunks/BnHPywC-.js` : `…realtime.enabled &&
   realtime.provider!=="android" ? "bridge" : "current"` → le WS n'est
   jamais ouvert pour android ;
4. **flag** : 7 champs cloud désactivés quand `PROVIDER==="android"`
   (URL, Voice Model, Voice, Transcription en `X.disabled=(e(u),a(…))`
   dans un `g()` ; API Key en prop `readOnly` — SensitiveInput n'expose
   pas `disabled` ; Input Params et Prompt en prop `disabled` — Textarea
   l'expose) ; Provider jamais touché ;
5. **backend** : `Literal['openai','azure','android']` +
   garde `realtime_call` → `Realtime calls are handled locally on Android`.

### Correctifs de séance (au fil des tests)

- chemins `DST/"open_webui"/routers` → `DST/"routers"` (double `open_webui`)
  — `FileNotFoundError` au 1er lancement ;
- payload `config/update` : `tts`/`stt` ont **tous leurs champs requis** →
  reconstruit depuis le `GET` (sinon 422) ;
- harnais CDP : sélecteur API Key corrigé (`type="text"`, id
  `password-input-*`, placeholder « API Key ») + `Network.setCacheDisabled`
  (nom de fichier immutable = cache navigateur) ;
- bisect pristine/patché : prouve que l'erreur `Illegal invocation` venait
  bien du template à 2 options (0 erreur sur pristine, 1 sur patché).

### Validations (toutes vertes)

| contrôle | résultat |
|---|---|
| `prepare_src.py` | **163 opérations, 0 échec** (151 nets + 12 P149) |
| `check_patches.py` (dont `check_realtime_android`) | OK |
| `probe_migration_0134.py` (javac API 34 inclus) | **74/74** |
| `node --check` (via `check_js_syntax`) | OK |
| smoke 8090 (`/health`, `/`, frontend servi patché) | OK |
| harnais CDP Chromium : dropdown | 3 options `openai/azure/android`, labels OK |
| harnais CDP : avant android | 7 champs **actifs** (baseline) |
| harnais CDP : après android | 7 champs **désactivés**, Provider **actif** |
| harnais CDP : retour openai | tout **réactivé** (flag réactif) |
| persistance API (`POST /config/update` + `GET`) | `PROVIDER=android` enregistré et relu |
| garde WS | `bridge.error: Realtime calls are handled locally on Android` |
| `Literal` (import réel) | openai/azure/android acceptés, autre rejeté (422) |

Nettoyage P134 également en place (non commité précédemment) : retrait des
2 patchs **morts** #1/#2 de `prepare_src.py` (motifs 0.13.0 introuvables),
`check_mode_vocal` réaligné sur 0.13.4 (refus bouton/clic = présence
requise, overlay neutralisé) — livré identique.

### Suite

`PATCHES.md` (P149 + ligne P134 corrigée) ; `maintenance.typ`,
`audio.typ` (+ PDF, grammaire) ; `todo.md` ; commit, push, tag
`v0.0.79_beta` **forcé**, release remplacée, CI.

## 2026-11-20 23:02 UTC — v0.0.79_beta livrée (P149 + nettoyage P134)

- `versionName '0.0.79_beta'` inchangé (déjà en place) ;
- commit `7c200f1` (11 fichiers : patchs + scripts + doc Typst/PDF + journal)
  poussé sur `origin master` ;
- tag `v0.0.79_beta` **forcé** de `75579e4` → `7c200f1` (décision
  utilisateur : remplacer la release 0.13.4+P148) puis poussé **nommément**
  (jamais `--tags`) — `origin master` et le tag sont alignés sur `7c200f1` ;
- CI **run 44832951778 → success** (5 min : build debug+release, APK
  vérifiés, release mise à jour) ;
- release `v0.0.79_beta` : titre « fournisseur realtime Android (P149) +
  nettoyage P134 », note P149 ajoutée, 2 APK (`debug` + `release`)
  remplacés ;
- annotations CI : dépréciations Node.js 20 / setup-java v4 (préexistantes,
  non bloquantes).

Reste ouvert : **test appareil** (choisir « Android » → champs désactivés →
Enregistrer → appel qui doit démarrer la boucle locale sans WS) —
`todo.md`.

## 2026-11-20 23:40 UTC — P149 corrigé au retour appareil (3 points)

Rétroaction utilisateur sur l'APK v0.0.79_beta :
1. « le menu Call mode a un champ vide comme 3ᵉ choix » ;
2. « je préfère que les champs soient invisibles plutôt que désactivés » ;
3. « lors de l'activation du call j'ai *Realtime calls are handled locally on
   Android* » (ma garde backend, donc le WS s'ouvrait quand même).

### Causes et correctifs

| # | Cause | Correctif |
|---|-------|-----------|
| 1 | `Co` (template `<option>` à 2) est **partagé** avec Call mode et Authentication : l'élargir ajoutait une 3ᵉ option vide **partout** | template **dédié `CoA`** à 3 options, déclaré à côté de `Co` (intact) et branché **uniquement** sur le select Provider (`var Oe=CoA()`) |
| 2 | demande : masquer, pas griser | **un seul effet** remplace les 7 désactivations : il remonte au conteneur de chaque `AdminSettingField` (div racine — template `rk=<div><label> <div>input</div> <desc></div>`) et pose `display:none` (label + champ + description d'un coup) ; l'API Key (SensitiveInput, id généré) est le **frère suivant** du champ URL ; réactivation au retour `openai` |
| 3 | `/api/config` n'exposait que `enabled/model/voice` pour realtime → `provider` = `undefined` → `undefined !== "android"` **toujours vrai** → « bridge » → `h().connect()` → garde | deux ajouts dans `main.py` : la clé `audio.realtime.provider` **dans le `get_many`** (sinon `config.get(...)` = `None`) puis `'provider': ...` **dans le dict** |

### Validations (toutes vertes, après correction)

- `prepare_src.py` : **160 opérations, 0 échec** (8 P149) · `check_patches.py`
  : OK (contrôles P149 réécrits : `CoA` présent, `Co` intact, Provider branché,
  masquage, config) ;
- `probe_migration_0134.py` : **74/74** (javac) ;
- harnais CDP Chromium : Call mode à **2 options** (3ᵉ vide disparue),
  dropdown 3 options, 7 champs **visibles → masqués → réaffichés**,
  Provider actif ;
- test d'appel décisif : config `{enabled:true, provider:"android"}` → clic
  **« Voice mode »** → **aucune requête WS/realtime** dans le réseau CDP et
  overlay **« Listening... »** (la boucle locale `current` démarre) ;
- persistance API + garde WS inchangées (message déjà servi si un client
  tente quand même).

### Suite

`PATCHES.md` (ligne P149 réécrite), `maintenance.typ`/`audio.typ` (PDF),
`todo.md`, commit, push, tag `v0.0.79_beta` **re-forcé**, CI.

## 2026-11-21 00:05 UTC — v0.0.79_beta re-livrée (3 corrections appareil)

- commit `faf6f60` (10 fichiers) poussé sur `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `7c200f1` → `faf6f60` (poussé nommément,
  jamais `--tags`) — `origin master` et le tag alignés ;
- CI **run 44840579175 → success** (build debug + release, release mise à
  jour) ;
- release : titre « fournisseur realtime Android (P149) + retours appareil »,
  note P149 réécrite, 2 APK remplacés, `prerelease` remis à `false`
  (l'action l'avait basculé en suivant le tag « _beta »).

Corrections livrées (détail au 23:40) : template dédié `CoA` (plus d'option
vide dans Call mode), masquage des 7 champs (au lieu de la désactivation),
`audio.realtime.provider` exposé par `/api/config` (fin du WebSocket
inopiné). Reste ouvert : test appareil de cette version.

## 2026-11-21 10:20 UTC — P149 v2 : masquage au montage + garde du chargement réglages

Retour appareil (suite) :
1. « à l'ouverture, avec android déjà sélectionné, les champs qui devraient
   être cachés ne le sont pas ; quand on sélectionne android ils disparaissent » ;
2. message de transcription au moment de l'appel (« la dictée native (moteur
   « web ») ne transcrit pas les fichiers joints… ») — l'utilisateur précise :
   le bug avait lieu **car le voice call était activé**, sinon la dictée
   fonctionnait, et « avec ta correction du voice, tout sera peut-être
   fonctionnel » → à confirmer par un test de cette version.

### 1) Bug A — masquage absent au montage (corrigé)

Diagnostic au banc (trace ajoutée dans l'effet) :
`P149 mount droid=true conteneurs=0/6` — au premier passage de l'effet, ni les
`<label>` ni les inputs n'existent encore (les champs sont montés par des
brances `y()` postérieures) → aucun conteneur trouvé ET `reste=false` (les
éléments étaient absents, pas seulement les conteneurs) → **aucun retry**, et
comme `PROVIDER` ne change plus ensuite, l'effet ne se rejouait jamais.
Correctif : la condition de retry est désormais « tant que moins de 6
conteneurs sont traités » (borné à 40 frames), avec trace `P149 mount` au
montage (diagnostic device). Validé au banc : `conteneurs=0/6` puis **7 champs
masqués**, réactivité openai → visible → android → masqué.

### 2) Garde du chargement des réglages (préexistant, bloquant)

Pendant les tests, `/admin/settings` (et `/admin/settings/audio`) renvoyait
vers `/` : le patch **P139** lançait `TypeError: x.subscribe is not a function`
dans son `tick` — exécuté via `setTimeout(+150 ms)`, donc **hors** du `try` de
l'IIFE : l'exception n'était jamais avalée et cassait le chargement de la page.
Le pristine ne la déclenchait pas (0/4 contre 3/4 pour le livré, puis
« base avant P149 » également touchée → bug préexistant, pas de P149).
Correctifs dans `patch_default_kokoro` : `snap()` refuse un store non prêt
(`subscribe` absent → `null`) et le corps de `tick` est enveloppé dans son
propre `try/catch`. Le contrôle P139 de `check_patches.py` est aligné (motif
`fix(!0)}catch(e){}};` + exigences des deux nouvelles gardes).

### 3) Note de banc — routage admin

La bonne URL de test est `/admin/settings/audio` (l'overlay s'ouvre ensuite
sur `/` mais la section Audio — et le select Call mode — est bien affichée) ;
`/admin/settings` nu affiche une autre section (sans Call mode), ce qui a fait
perdre du temps en diagnostics. `__callDictation` n'existe **jamais** sur un
banc hôte (c'est `MainActivity` qui injecte `call_polyfill.js`) : les tests
d'appel doivent injecter le polyfill (`Page.addScriptToEvaluateOnNewDocument`)
pour se rapprocher de l'appareil.

### Validations

`prepare_src` **160 opérations / 0 échec** · `check_patches` OK (contrôles
P149 + P139 réalignés) · smoke 8090 (health/racine/signin 200, frontend servi
avec la trace) · harnais Bug A **VERT** (7 champs masqués au montage,
réactivité).

### Livraison

Régénération de **0.0.79_beta** demandée par l'utilisateur pour confirmer sur
l'appareil si la correction du voice call suffit à faire disparaître le message
de transcription (Bug B non corrigé en attente de ce retour).

## 2026-11-21 10:45 UTC — v0.0.79_beta régénérée (v2, P149 + gardes P139)

- commits `0e4773d` (P149 v2 + P139) et `130a48e` (gardes P139 dans le
  chargeur `/s/[id]`, `nodes/56` — oublié du premier add) poussés sur
  `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `faf6f60` → `130a48e` (poussé nommément) —
  tag et master alignés ;
- CI **run 44912321275 → success** (build debug + release, release mise à
  jour) ;
- release : titre « fournisseur realtime Android (P149) — v2 », note listant
  les deux corrections + la procédure de test appareil, 2 APK remplacés,
  `prerelease=false`.

À vérifier sur appareil : (1) champs masqués à l'ouverture avec Android déjà
sélectionné ; (2) disparition éventuelle du message de transcription à la
dictée quand l'appel est activé (Bug B — non corrigé, hypothèse : il venait
du mode bridge/WS désormais abandonné).

## 2026-11-21 11:30 UTC — P149 : message de transcription en mode appel (Bug B)

Retour appareil : le masquage est OK, mais le message « La dictée native
(moteur « web ») ne transcrit pas les fichiers joints… » persiste — seulement
avec le voice call activé (la dictée marche sinon).

### Analyse (code + banc)

- le message est la réponse **HTTP 400 du serveur** (P127) à un
  `POST /api/v1/audio/transcriptions` avec un **fichier**, moteur `web` ;
- recensement des chemins frontend vers cette API :
  1. `De` (composant de dictée `DLUiU9_Q.js`) : **déjà protégé**
     (`if (engine === "web") return;`) → jamais source ;
  2. `ye` (bouton « Transcribe » d'une pièce jointe) : message *voulu* (P127) ;
  3. **`ot` (fin d'enregistrement de l'APPEL, chunk `BnHPywC-.js`)** :
     `_w = __callDictation && engine==="web"` — si la dictée locale est
     **absente**, l'artefact d'enregistrement part vers `Px(fichier)` → le
     serveur rejette avec le message. **C'est ce chemin** (cohérent avec
     « seulement avec le voice call activé ») ;
- banc : non reproductible (pas de micro → pas d'enregistrement d'appel ;
  avec le polyfill injecté, `_w` est vrai et le chemin local est pris —
  preuve indirecte que l'absence de `__callDictation` est bien le
  déclencheur) ;
- note de banc : `SpeechRecognition` vient de la constante Java
  `SPEECH_POLYFILL` (injectée avant) alors que `__callDictation` vient de
  `call_polyfill.js` — les deux peuvent donc être désynchronisés si ce
  dernier échoue à l'init.

### Correctif (dans P149)

Garde dans `ot` : si le moteur est `web` **et** que la dictée locale est
absente, renvoyer silencieusement avec une trace
`Call STT: énoncé d'appel ignoré (moteur web, dictée locale absente)` au lieu
d'envoyer un artefact au serveur ; le chemin amont (`Px`) reste intact dès
que le moteur n'est pas `web`. Contrôle ajouté à `check_realtime_android`.

### Ordre de `main()` corrigé

`patch_realtime_android()` a été déplacé **après** les patchs d'appel : sa
garde cible le motif `const _w=window.__callDictation…` créé par P141b
(`patch_appel_stt_local`) — l'ancien ordre levait « motif introuvable » et
interrompait `prepare_src` en milieu de parcours (laissait `src/` incomplet).

### Validations

`prepare_src` **161 opérations / 0 échec** · `check_patches` OK · smoke 8090
(health/racine 200, chunk servi avec la garde) · maintenance.typ recompilé.

Reste ouvert : confirmation appareil (le message doit disparaître) ; si le
message persiste, capturer la trace `Call STT:` dans `/fm` → Journaux — elle
dira si le chemin est `local` ou `serveur`.

## 2026-11-21 11:55 UTC — v0.0.79_beta régénérée (v3, garde Bug B)

- commit `777fdf1` (8 fichiers : garde `ot` + ordre de `main()` + docs)
  poussé sur `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `130a48e` → `777fdf1` (poussé nommément) ;
- CI **run 44924089637 → success** (build debug + release, release mise à
  jour) ;
- release : titre « … — v3 », note listant la suppression du message de
  transcription en mode appel + procédure de vérification (`/fm` → Journaux →
  `Call STT:`), 2 APK remplacés, `prerelease=false`.

À confirmer sur appareil : le message « La dictée native (moteur « web ») ne
transcrit pas les fichiers joints… » doit avoir disparu avec le voice call
activé. S'il persiste, la trace `Call STT:` (`local`/`serveur`) dira quel
chemin reste emprunté.

## 2026-11-21 17:40 UTC — Bug B : cause racine trouvée via la trace device

L'utilisateur fournit la trace `exec.log` :
`[call-dict] énoncé ouvert…` (polyfill actif) puis **`Call STT: serveur -> vide`**
et côté serveur `pydub indisponible` sur le POST — donc `_w` était faux alors
que `__callDictation` tournait.

**Racine** : dans le composant d'appel `SB` (chunk `BnHPywC-.js`), le store
minifié `i` est **`$settings`** (réglages utilisateur) et non `$config` :
```js
i=()=>He(Gn,"$settings",m),  // utilisé par _w (P141b) et ma garde
d=()=>He(ko,"$config",m),    // le vrai store config
```
`i().audio?.stt?.engine` n'est jamais `web` → `_w` toujours faux → la
transcription partait vers le serveur malgré le polyfill ; ma garde P149,
lisant le même mauvais store, ne se déclenchait jamais (d'où `Call STT:
serveur` et pas `énoncé d'appel ignoré`). **Bug d'origine dans P141b** (mauvaise
variable minifiée retenue lors du port 0.13.4).

**Correctifs** :
- P141b : `_w` lit désormais `d().audio?.stt?.engine` ($config) ;
- P149 : la garde lit aussi `d()` (elle reste utile si le polyfill est
  réellement absent) ;
- contrôle `check_realtime_android` : exige `_w=window.__callDictation&&d()`.

Validations : `prepare_src` **161 op / 0 échec**, `check_patches` OK, chunk
servi avec `d().audio?.stt?.engine`. Attente : re-test appareil (la trace
doit passer à `Call STT: local -> N car.`).

## 2026-11-21 17:55 UTC — v0.0.79_beta régénérée (v4, racine Bug B)

- commit `020d7f7` (7 fichiers) poussé sur `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `777fdf1` → `020d7f7` (poussé nommément) ;
- CI **run 44925830124 → success** ;
- release : titre « … — v4 », note expliquant la cause racine ($settings vs
  $config) et la procédure de vérification (trace `Call STT: local -> N car.`),
  2 APK remplacés, `prerelease=false`.

Re-test appareil attendu : la trace doit passer de `Call STT: serveur -> vide`
à `Call STT: local -> N car.` et le message doit disparaître.

## 2026-11-21 19:10 UTC — P150 (dictée pendant l'appel) + audit de fidélité aux sources

### Contexte — accès direct aux logs de l'app

L'app tourne sur l'appareil de test (127.0.0.1:8080) : les journaux sont
lisibles en direct via `/fm/logs/tail`. Dernière trace reçue :
`Call STT: local -> vide` (**le message P127 a disparu** — v3/v4 confirmées),
mais `[call-dict] erreur moteur : network` en boucle et démarrages à
5-22 s : le SpeechRecognizer Android n'acceptant qu'une **session à la
 fois**, l'écoute permanente de l'appel (P144) et le recognizer de la dictée
se le disputent.

### P150 — la dictée pendant l'appel

- `call_polyfill.js` : état `pausedForDictation` + `lastLang` mémorisé par
  `start()`, `stop()` réinitialise l'état (fermeture d'appel = jamais de
  réécoute orpheline), deux méthodes `pauseForDictation()` /
  `resumeAfterDictation()` ;
- `chunks/DLUiU9_Q.js` (VoiceRecording) : pause avant `c.start()` de la
  dictée, réécoute dans `onend` (fin normale) et dans `cancelRecording`
  (couvre `onerror` + annulation — le flag rend la double reprise inerte) ;
- dictée sans appel : le flag ne se lève pas → aucune réécoute ;
- contrôle `check_appel_pause_dictation` (5 motifs polyfill + 3 chunk).

### Audit de fidélité aux sources (demande utilisateur)

Source OpenWebUI **v0.13.4 clonée** (`/tmp/opencode/owui-src`) et comparée à
l'ensemble des remplacements de `prepare_src.py` :

| catégorie | n | verdict |
|---|---|---|
| insertions pures | 39 | **0 ligne amont modifiée** |
| réécritures légères | 70 | code amont conservé |
| réécritures | 8 | toutes nécessaires (cœur P39a/P48b/P141b, contraintes P1/P21/P96, lazy-import P14e, P134) |

Lectures de store vérifiées une à une contre le source : langue d'appel et
`transcribeHandler` → `$settings` (conforme) ; bifurcation et refus →
`$config` (conforme à `CallPanel.svelte`). **Anomalie trouvée puis
corrigée** : `_w` (P141b) ne lisait qu'un store — désormais les deux
(`$config || $settings`), le style exact de `VoiceRecording.svelte` ; la
garde P149 suit la même condition. P134 (corps du refus remplacé par `{}`) :
choix assumé et livré, non modifié (risque > gain).

`prepare_src` : **168 opérations / 0 échec** · `check_patches` OK (nouveau
contrôle P150).

### Livraison

Régénération de 0.0.79_beta (v5) demandée pour tester la dictée pendant
l'appel.

## 2026-11-21 19:35 UTC — v0.0.79_beta régénérée (v5, P150 + audit)

- commit `eb71cc8` (10 fichiers) poussé sur `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `020d7f7` → `eb71cc8` (poussé nommément) ;
- CI **run 44930608281 → success** ;
- release : titre « … (P149+P150) — v5 », note P150 + audit, 2 APK
  remplacés, `prerelease=false`.

Re-test appareil attendu : avec l'appel (Android) ouvert, dicter → le texte
doit entrer dans le champ, l'écoute de l'appel doit se mettre en pause puis
reprendre (traces `[call-dict] écoute mise en pause (dictée)` puis
`écoute reprise (fin dictée)`).

## 2026-11-21 20:05 UTC — même bug de store sur le flux silencieux (P141a/P144b)

Retour utilisateur : « pas le rendu de ce que je dis dans le chat » (synthèse
et dictée pourtant fonctionnelles). Diagnostic par les logs en direct :
**toutes** les transcriptions d'appel sont `local -> vide` (8/8) — jamais un
caractère → `R()` (submitPrompt) n'est jamais appelé → rien n'arrive au chat.

**Racine (même classe que `_w`)** : les conditions du choix du micro dans
`SB` lisaient `i()` = **$settings** :
- P141a : `X=new MediaRecorder(window.__callDictation && i()… === "web" && __callSilent …)`
- P144b : `W = … ? __callSilent() : getUserMedia(…)` (la même `i()`)

Or `$settings.audio.stt.engine` n'est jamais `web` → condition **toujours
fausse** → le MediaRecorder de l'appel prenait le **vrai micro** → le
SpeechRecognizer natif restait sourd (`no-speech` / `jamais prêt`) →
transcription vide. Correctif : les **deux stores** (`$config || $settings`,
style `VoiceRecording.svelte`) dans les deux patchs + contrôles
`check_appel_stt_local` / `check_appel_permanente` réalignés. Inventaire
final : **0 occurrence de `i().audio?.stt?.engine` seule** dans le chunk
(les4 conditions `__callSilent` sont en deux stores).

`prepare_src` **168 op / 0 échec** · `check_patches` OK.

### Fonctionnement rappelé à l'utilisateur

- **Appel** (sans bouton) : ce que tu dis est transcrit **et envoyé
  automatiquement** comme message — mais seulement si la transcription est non
  vide (le silence reste ignoré, P147) ;
- **Bouton micro (dictée)** : le texte va dans le **champ de saisie** → il
  faut envoyer (comportement normal d'une dictée).

## 2026-11-21 20:30 UTC — v0.0.79_beta régénérée (v6, micro de l'appel)

- commit `5cf60a8` (9 fichiers) poussé sur `origin master` ;
- tag `v0.0.79_beta` **re-forcé** `eb71cc8` → `5cf60a8` (poussé nommément) ;
- CI **run 44934845243 → success** ;
- release : titre « … (P149+P150) — v6 », note avec la cause + le rappel de
  fonctionnement (appel = envoi automatique si non vide ; bouton micro =
  champ puis envoi manuel), 2 APK, `prerelease=false`.

Re-test : parler dans l'appel → `Call STT: local -> N car.` (N > 0) dans les
journaux puis le message dans le chat.

## 2026-11-21 18:50 UTC — v0.0.79 : sortie de bêta, bêta supprimée

Demande : « pass en release 0.0.79 » + « efface la beta ».

- `verifier_tag.py` (P93) : `✓ tag v0.0.79 == versionName 0.0.79` ;
- `versionName '0.0.79_beta'` → `'0.0.79'` (commit `bb3b3b0`) ;
- tag **`v0.0.79`** créé sur `bb3b3b0` et poussé **nommément** (jamais
  `--tags`) ;
- **bêta effacée** : release GitHub `v0.0.79_beta` supprimée
  (`gh release delete --yes`), tag distant supprimé
  (`git push origin --delete`), tag local supprimé (`git tag -d`) — aucun
  `v0.0.79*` résiduel vérifié ;
- CI **run 44937062867 → success** (build debug + release) ;
- release **`0.0.79` marquée Latest** : titre « fournisseur realtime Android
  (P149+P150) », note complète (P149, P150, corrections, audit de fidélité,
  base 0.13.4), 2 APK (`-debug` + `-release`), `prerelease=false`.

Les mentions `0.0.79_beta` du journal et de `todo.md` sont des références
historiques (récit des livraisons) : volontairement inchangées.

## 2026-11-22 10:29 UTC — v2 : premier build CI (tag bêta v0.0.80_beta)

Demande : « essai de faire un build sur cette nouvelle version tag
v0.0.80_beta, retry et corrige jusqu'à ce que le build soit ok ».

- **Workflow v2 réécrit** (`build-apk-submodule.yml`, 19 étapes) : il reprend
  la chaîne APK v1 réelle (setup-java/python, SDK+Gradle dans le projet,
  versionCode, keystore, `build.sh`, vérification `_app/` > 500, `check_apk.py`,
  release) — l'amont seul change : `submodules: recursive` +
  `apply_patches.sh` + frontend recompilé (`npm ci` + `npm run build` avec
  **swap 8 Go** : le build impose `--max-old-space-size=12288` pour 7 Go de
  RAM sur le runner) ;
  gardes-fous : `src/open_webui` + `searx` + shims présents, patch
  `Audio.svelte` appliqué dans le submodule ;
  corps de release : version OW lue via `git describe` du submodule (plus de
  `fetch_src.sh`) ;
- **`build-apk.yml` (v1) neutralisé sur cette branche** (`workflow_dispatch`
  uniquement) : sinon les deux workflows se déclencheraient sur le même tag et
  se disputeraient la release — sur `master`, son déclencheur `push: tags`
  reste intact ;
- `versionName '0.0.79'` → `'0.0.80_beta'` — `verifier_tag.py` ✓
  (`tag v0.0.80_beta == versionName 0.0.80_beta`) ;
- `build.sh` : le repli « sources absentes » appelle désormais
  `apply_patches.sh` si `patches/` existe (repli `prepare_src.py` réservé à
  master) — évite une régénération silencieuse en chaîne v1 ;
- commit `1765b23` poussé sur `origin v2/submodule-patches`, tag
  **`v0.0.80_beta`** créé et poussé **nommément** (jamais `--tags`) ;
- CI **run 45012666158** lancé — premier échec (`fallocate: Text file busy` :
  swap déjà actif sur `/swapfile-openwebui`) → `build.sh` corrigé : swap
  seulement si `SwapTotal < 8 Go` ; **run 45012886148** → échec `npm ci`
  (postinstall `onnxruntime-node` télécharge des binaires CUDA, 404 GitHub)
  → `ONNXRUNTIME_NODE_INSTALL_CUDA=skip` (variable vérifiée dans
  `install.js` du tarball npm) ; **run 45013208945** → échec tardif :
  frontend buildé, **2 APK produits** (259.5 / 249.0 Mo), mais `check_apk.py`
  10 erreurs sur 3 familles : wheels pyodide `statsmodels-`/`pymupdf-`/
  `patsy-` absentes (P47 → `wheels-extra/`), bouton `/fm` absent de
  `index.html` (P26b), `app.imy` sans `searx/version_frozen.py` (piège git
  SearXNG).
- **Correctifs v2 (3 familles)**, tous validés localement :
  1. **P47 wheels** — CI : copie `wheels-extra/*.whl` dans
     `src-assets/frontend/pyodide/` après `npm run build` ;
  2. **P26b FAB /fm** — nouveau `patches/frontend/02-app.html.patch`
     (généré depuis la chaîne v1 elle-même) : FAB + shim Notification +
     capture Blob, libellés `a/app.html`/`b/app.html` relatifs à
     `vendor/open-webui/src` ;
  3. **P24b + piège git SearXNG** — nouvelle famille
     `patches/searx/01-version.py.patch` (`searx/version.py` : gestion
     OSError quand `git` est absent d'Android) appliquée dans `src/searx`
     APRÈS la copie du vendor (la boucle `searx/` est ajoutée à
     `apply_patches.sh`), et `patches/complements/searx/version_frozen.py`
     (copie récursive des compléments, chemins relatifs préservés).
- **Convergence v1/v2 : ZÉRO écart** sur `src/` régénéré (hors
  `__pycache__`) après reconstruction `apply_patches.sh` : 34 appliqués /
  2 déjà / 0 échec. Le patch `02-android_fm.py.patch` (module AJOUTÉ hors
  amont, new-file mode) porte désormais `version 0.0.80_beta` et
  `_FM_VERSION = "0.0.80_beta"` (la v1 lisait dynamiquement le
  `versionName` dans `build.gradle` ; en v2 la valeur est figée par le
  patch).
- Constat : `app/src/main/assets/call_polyfill.js` porte en v1 (master) un
  doublon P150 (2 blocs identiques, sans effet runtime) ; le HEAD v2 en a 3.
  Un diff non commité en ajoutait un 4ᵉ (écarté — ne doit pas entrer dans
  l'APK : le CI embarque l'état commité) ; sauvegarde
  `/tmp/opencode/call_polyfill_worktree.diff`. À nettoyer plus tard (1 bloc
  seulement) hors de la course au build.

## 2026-11-22 11:25 UTC — v2 : run 45016312150 VERT — build 0.0.80_beta OK

- **Run 4 `45016312150` réussi en 7m42s** (workflow `build-apk-submodule.yml`)
  sur le tag `v0.0.80_beta` (commit `84aa9d7` — convergence v1/v2 zéro écart,
  patchs P26b/P24b/P47 + version figée 0.0.80_beta) : frontend buildé (swap +
  skip CUDA), APK debug + release produits, `_app/` > 500, **`check_apk.py`
  vert**, artifacts uploadés, **release `v0.0.80_beta` créée** (nommément, pas
  de `--tags`) avec les 2 APK et le corps « composants embarqués » (Open WebUI
  v0.13.4 submodule, SearXNG a30b2d4, chaîne v2).
- **Dette technique CI signalée par GitHub** (non bloquant, à migrer plus
  tard) : Node 20 déprécié sur les actions (`actions/checkout@v4`,
  `setup-java@v4`, `setup-node@v4`, `setup-python@v5`, `upload-artifact@v4`,
  `cache@v4` forcés sur Node 24) et `actions/setup-java@v4` déprécié
  (migrer vers v5).
- Convergence v1/v2 : `diff -r` v1 vs v2 → **zéro écart** hors `__pycache__`
  (les 2 derniers écarts — `android_fm.py` version figée et P24b
  `searx/version.py` — corrigés, voir entrée 10:29 UTC).
- Docs : `REFONTE.md` mis à jour (architecture avec `patches/searx/`, tableau
  des correctifs CI par run, reste-à-faire). `PATCHES.md` inchangé (catalogue
  P1-P150, la chaîne v2 est documentée dans REFONTE.md).
- Le build 0.0.80_beta v2 livre le **même résultat fonctionnel que la v1**
  (mêmes sources régénérées à l'identique, même chaîne APK) — objectif de la
  refonte atteint pour cette release.

## 2026-11-22 11:40 UTC — versionCode : régression v2 (10006) vs v1 (10122)

- **Signalement utilisateur** : « il v1 est en 10122 et v2 en 10006, je ne
  peux pas installer la v2 sur la v1 ». Cause : les deux workflows dérivaient
  le versionCode de leur **propre** `GITHUB_RUN_NUMBER`
  (`10000 + run_number`) — compteur **indépendant par workflow** : v1
  (`build-apk.yml`) en est à ~122 (→ 10122), v2 (`build-apk-submodule.yml`)
  à ~6 (→ 10006). Android refuse d'installer un APK dont le versionCode est
  inférieur à celui de la version installée (moins, pas de mise à jour).
- **Correctif** (workflow v2 uniquement) : versionCode = **année sur 2
  chiffres + jour de l'année, × 1000, + numéro d'exécution**
  (`$(( $(date -u +%y%j) * 1000 + GITHUB_RUN_NUMBER ))`) — base datée
  strictement croissante entre releases (26 326 000 aujourd'hui + run),
  indépendante du workflow émetteur, < 2 100 000 000 ; `build.sh` fait déjà
  `+1` par build ; master (v1) garde son schéma `10000 + run_number`
  (intact sur `master`, neutralisé ici).
- Procédure : commit + déplacement du tag `v0.0.80_beta` sur le nouveau
  commit + suppression de la release existante (elle embarque les APK au
  mauvais versionCode ; le tag reste) + relance du workflow + re-vérification
  du versionCode des nouveaux APK.

## 2026-11-22 13:47 UTC — patchs vocaux portés sur les sources Svelte (v2)

- **Signalement utilisateur** (v2, build 0.0.80_beta initial) : « Realtime
  calls are handled locally on Android » — le frontend recompilé depuis les
  sources **vierges** du submodule ouvrait le WebSocket réel (garde backend
  P149d `src/open_webui/routers/audio/realtime.py:395` levée), car
  `CallPanel.svelte` n'avait pas la bifurcation `provider !== "android"` que
  la v1 portait sur le chunk minifié `BnHPywC-.js`.
- **Correctif** : les micro-patchs v1 de la boucle vocale locale sont portés
  sur les sources Svelte lisibles sous forme de diffs `patches/frontend/`
  (convention de la chaîne v2, appliqués par `apply_patches.sh` sur
  `vendor/open-webui/src/`, jamais sur le minifié) :
  - `03-CallPanel.svelte.patch` : P149b (bifurcation `callMode` → `'current'`
    dès que `$config?.audio?.realtime?.provider === 'android'` : le WS n'est
    plus ouvert — correctif de l'erreur) + P134 (refus d'ouverture en STT
    « web » neutralisé via `else if(false)`, branche éliminée par le bundler,
    imports toast/i18n conservés) ;
  - `04-CallOverlay.svelte.patch` : P141a/P144b (`startRecording` : en STT
    « web », MediaRecorder et VAD sur le flux SILENCIEUX `__callSilent`, le
    micro réel restant réservé au recognizer via `__realMic`) ; P141b
    (`transcribeHandler` : transcription locale `__callDictation.text()`
    affranchie de la garde `blob < 100`, garde P149-3b sans polyfill, traces
    `Call STT: local/serveur`, toasts P142c/P147 — silence normal =
    console.warn seul) ; P142a/P144a (`analyseAudio` : `hasSound` OR
    `__callVadHit()` + `__callSpeechGate` à chaque image pendant TTS) ;
    P143 (`onMount` : `warm()` = écoute permanente dès l'ouverture) ;
    P144d (`stopAudioStream` : `__callDictation.stop()` à la fermeture) ;
  - `05-VoiceRecording.svelte.patch` : P150 (pause de l'écoute de l'appel
    `pauseForDictation()` avant `speechRecognition.start()`, reprise
    `resumeAfterDictation()` en fin normale `onend` et à l'annulation
    `cancelRecording`).
- Compatibilité : les deux stores `$config || $settings` pour le moteur STT
  (fiabilité — bug racine `_w`/flux silencieux documenté en v1) ; accès aux
  shims via `(window as any)` (le build vite ne type-check pas ; le polyfill
  est embarqué dans `app/src/main/assets/call_polyfill.js`, hors submodule).
- Validation : `bash scripts/apply_patches.sh --check` → 5 patchs frontend
  « appliquerait », 0 échec ; puis application réelle → **bilan 39 appliqués,
  0 déjà, 0 échec** ; submodule restauré à la source vierge avant application
  (équivalent CI) ; les 3 fichiers modifiés vérifiés (équilibre des
  accolades, motifs clés `provider !== 'android'`, `__callSilent`,
  `__callVadHit`, `pauseForDictation`… présents).
  compilation Typst de `docs/maintenance.typ` : rc=0 (PDF 690 970 octets,
  entrée de tableau « P. vocaux v2 » ajoutée) ; `REFONTE.md` : reste-à-faire
  point 1 « porter les patchs front au source » marqué FAIT.
- **Rebuild CI vert et release recréée** (14:02 UTC) : branche poussée
  (`ac9e838..5e33a5f`), release `v0.0.80_beta` ancienne supprimée (APK au
  mauvais versionCode), tag déplacé nommément sur `5e33a5f` et poussé en
  force (jamais `--tags`) → workflow déclenché : **run 45029469731 VERT en
  7m7s**, dont l'étape critique « Frontend (npm ci + build dans le submodule) »
  → **les sources Svelte patchées compilent** (validation réelle du portage).
- **Vérification du livrable** : `versionCode=26326009` (log CI de l'étape
  « versionCode » : base `$(date -u +%y%j)` = 26 326 × 1000 + 9 → strictement
  > 26 326 008 du run précédent, pas de régression) ; marqueurs des patchs
  retrouvés dans le **JS compilé de l'APK de release téléchargé** (274 Mo) :
  `__callDictation` (×4), `__callVadHit` (×2), `__callSpeechGate` (×2),
  `__callSilent` (×2), `pauseForDictation`/`resumeAfterDictation` (×2),
  `provider!=="android"` (×1), traces `Call STT` (×2) → le correctif est bien
  embarqué dans l'APK livré ; `check_apk.py` vert en CI (`_app/` > 500).
- Release `v0.0.80_beta` recréée par le workflow (2 APK debug + release du
  build corrigé, commit `5e33a5f`). Le correctif sera vérifié fonctionnellement
  sur appareil (appel vocal réel : plus d'erreur « Realtime calls are handled
  locally on Android », dictée/TTS pendant l'appel).

## 2026-11-22 22:03 UTC — purge de la chaîne v1 (refonte v2, point 4 de REFONTE.md FAIT)

- **Contexte** : après le portage vocal v1→v2 (submodule `vendor/open-webui` +
  patchs), purge des résidus de la chaîne v1 (wheel PyPI + `prepare_src.py` +
  frontend pré-compilé).
- **Supprimés (7 fichiers + frontend + rapport)** : `scripts/prepare_src.py`,
  `scripts/check_patches.py`, `scripts/fetch_src.sh`, `scripts/local_vector_db.py`
  (doublon patchs 12/14), `scripts/audit_divergence.py`, `scripts/verifier_tag.py`,
  `.github/workflows/build-apk.yml`, `src-assets/` **entier** (181,5 Mo, ~4 900
  fichiers dont frontend Svelte pré-compilé, pyodide, wasm, emojis) et le rapport
  mort `docs/audit-divergence.txt` (ignoré, supprimé du disque). Bilan `git rm` :
  4 924 suppressions, 15 modifs, 1 modif de sous-module.
- **Scripts vivants adaptés** : `setup-env.sh` (1/10 — buildPython Chaquopy ;
  étape 9/10 — `git submodule update --init --recursive` + repli clones ¬git ;
  étape patchs — `bash scripts/apply_patches.sh`), `build.sh` (repli v1 retiré,
  `apply_patches.sh` seul), `smoke.sh` (commentaires frontend). Docstrings
  `version_frozen.py` réécrites : « généré par prepare_src.py » → « complément
  v2 déposé par scripts/apply_patches.sh » (fichier tracké
  `patches/complements/searx/version_frozen.py` + 2 artefacts de build ignorés).
- **Docs maintenues** : `README.md` (badge → `build-apk-submodule.yml`, tableau
  vendor/open-webui + patches), `REFONTE.md` (branches main/master, `build-apk.yml`
  supprimé historié, point 4 → FAIT), `AGENTS.md` (l.107), `PATCHES.md` (bandeau
  « document historique de la chaîne v1 »). `docs/maintenance.typ` : refs v1
  retirées en batch (16 cellules : colonnes `chunks/*.js` → `frontend/` sources
  Svelte, P123/P125/P140), procédures réécrites (mise à jour d'Open WebUI =
  submodule + diffs ; SearXNG = avance de submodule + `apply_patches.sh` ;
  commandes utiles submodule), mention « contrôle v1 (supprimé) » pour
  `check_patches.py` ; `docs/environnement.typ` (submodule v0.13.4 + patchs),
  `docs/audio.typ` ; **3 PDF recompilés OK** (maintenance 695 Ko, environnement
  114 Ko, audio 299 Ko).
- **Contrôles** : `bash -n` sur les 3 scripts OK ; grep résidus v1 dans le CI v2 :
  **zéro** ; dans les fichiers vivants, seules restent des mentions historiques
  explicites (REFONTE.md, PATCHES.md bandeau, maintenance.typ l.143/284/328/979/999).
  La chaîne v2 (`apply_patches.sh` 33+5 patchs, `build-apk-submodule.yml`,
  `check_apk.py`) est intacte.
- **Suite** : renommage des branches (`master`→`main`, `v2/submodule-patches`→`master`),
  déplacement du tag `v0.0.80_beta` sur le commit de nettoyage, CI verte + versionCode
  daté, vérification des marqueurs vocaux dans l'APK.

## 2026-11-22 22:22 UTC — purge v1 finalisée : branches renommées, tag déplacé, CI vert

- **Renommage des branches** (demande utilisateur) : l'ancienne branche v1 `master`
  (`fd36a3f`, journal v0.0.79) → **`main`** ; la branche v2 `v2/submodule-patches`
  (`9df0b44`, purge) → **`master`**. Séquence sûre : push de `main` (v1) → branche
  par défaut GitHub pointée sur `main` → suppression d'`origin/master` (v1) →
  `git push -u origin master` (v2) → branche par défaut re-pointée sur `master` →
  suppression d'`origin/v2/submodule-patches`. Suivi local de `main` recalé sur
  `origin/main`. Distant final : `main` (v1, historique) + `master` (v2, active,
  par défaut). Aucune protection de branche n'entravait le renommage.
- **Tag `v0.0.80_beta` déplacé** : release supprimée (`gh release delete --yes`),
  tag re-créé sur le commit de nettoyage `9df0b44` (`git tag -f` + push force du
  tag seul, jamais `--tags`) → workflow Actions déclenché (push tag).
- **CI vert** : run **45076541107 VERT** (~7 min, job `build` success, headSha
  `9df0b44` = commit taggé) ; `versionCode=26326010` (base `$(date -u +%y%j)`
  26 326 × 1000 + run #10 > 26 326 009 précédent → pas de régression,
  installable par-dessus). Dette CI notée : `actions/setup-java@v4` déprécié
  (migrer vers v5, idem Node 20).
- **Livrable vérifié** : release recréée (debug 284,8 Mo + release 274,3 Mo) ;
  marqueurs vocaux présents dans le JS compilé de l'APK de release téléchargé
  (870 fichiers JS) : `__callDictation` ×15, `__callSilent` ×7, `Call STT` ×5,
  `resumeAfterDictation` ×5, `pauseForDictation` ×4, `__callVadHit` ×3,
  `__callSpeechGate` ×3, `provider!=="android"` ×1 → le portage vocal est bien
  embarqué dans l'APK taggé. Le tag pointe sur `9df0b44` (le code exact compilé
  et vérifié) ; la présente ligne de journal est documentaire, postérieure au tag.

## 2026-11-22 22:32 UTC — branche v1 `main` → `old` (demande utilisateur)

- La branche v1 (ex-`master`, conservée sous `main`) est renommée **`old`**
  (locale + distante + suivi) : `git branch -m main old`, `git push origin old`,
  `git push origin :main`, puis suivi `old` → `origin/old`. La branche par défaut
  GitHub reste **`master`** (v2) — aucune bascule de défaut nécessaire.
- Alignement des docs vivantes : `REFONTE.md` (l.4 « conservée sous le nom `old` »
  et l.52 « il reste intact sur `old` »), `PATCHES.md` (bandeau), `docs/maintenance.typ`
  (l.980) → `old` ; `maintenance.pdf` recompilé (695 219 octets). Les lignes de
  journal décrivant le renommage initial main/master restent historiques.
- Branches finales : **`master`** (v2, active, par défaut GitHub) + **`old`**
  (v1, historique).

## 2026-11-22 22:39 UTC — CI : `actions/setup-java@v5` + Node 22, validation verte

- **Mise à jour** (demande utilisateur, dette dépréciations GitHub) dans
  `.github/workflows/build-apk-submodule.yml` : `actions/setup-java@v4` → **`@v5`**
  (temurin 21 inchangé) et `node-version: '20'` → **`'22'`** (Node 20 EOL depuis
  avril 2026 ; 22 = LTS stable, compat max avec le build SvelteKit/Vite
  d'OWUI 0.13.4, `npm ci` sur le package-lock inchangé). YAML validé — commit
  `d88c7dc`, poussé sur `master`.
- **Validation réelle** : `workflow_dispatch` sur `master` → run **45078175686
  VERT** (headSha `d88c7dc`), toutes les étapes passées (dont Frontend npm ci +
  build dans le submodule et `check_apk.py`) ; `versionCode=26326011` (base datée +
  run #11). Pas de release créée (run hors tag).
- **Annotation Node 20 restante** : les actions runtime elles-mêmes ciblent Node 20
  et sont forcées sur les runners Node 24 — `actions/checkout@v4`,
  `setup-node@v4`, `setup-python@v5`, `upload-artifact@v4`, `cache@v4`.
  Dernières versions dispo (gh api) : checkout `v7.0.1`, setup-node `v7.1.0`,
  setup-python `v7.1.0`, upload-artifact `v7.0.2`, cache `v6.1.0` — mise à jour
  possible en saut minimal d'une major ou vers les dernières (décision
  utilisateur, non appliquée ce jour).

## 2026-11-22 23:04 UTC — actions runtime : dernières versions, annotation Node 20 levée

- **Décision utilisateur « dernières versions »** → `.github/workflows/build-apk-submodule.yml` :
  `actions/checkout@v4`→**`v7`**, `actions/setup-node@v4`→**`v7`**,
  `actions/setup-python@v5`→**`v7`**, `actions/upload-artifact@v4`→**`v7`**,
  `actions/cache@v4`→**`v6`** (checkout v7.0.1, setup-node v7.1.0,
  setup-python v7.1.0, upload-artifact v7.0.2, cache v6.1.0). Paramètres
  inchangés (submodules, python-version 3.13, cache npm...) — commit `b5b3a35`.
- **Validation** : `workflow_dispatch` run **45080528838 VERT** (headSha
  `b5b3a35`), étapes clés passées (Frontend npm ci + build, `_app/` = 1 813
  fichiers, `check_apk.py`), `versionCode=26326012` ; **plus aucune annotation
  « Node.js 20 is deprecated »** dans les logs (seuls restent des `npm warn
  deprecated` de dépendances npm amont du frontend — hors de notre contrôle).
- Dette CI d'outillage soldée : setup-java v5 + Node 22 + 5 actions runtime
  actualisées. Le prochain build de tag (release) utilisera cet outillage ;
  le tag `v0.0.80_beta` livré reste sur `9df0b44` (inchangé).

## 2026-11-23 07:50 UTC — v0.0.80 en release (fin du suffixe _beta)

- **Contexte** : l'utilisateur confirme que la version validée est fonctionnelle et
  demande sa sortie en release. Le suffixe `_beta` cesse d'être porté.
- **`app/build.gradle`** : `versionName '0.0.80_beta'` → **`'0.0.80'`** (le nom d'APK
  en découle : `OpenWebUI_Android-0.0.80-{debug,release}.apk`). Docs vivantes
  alignées : bandeau `PATCHES.md`, `docs/maintenance.typ` (vérifs du diff, branche
  `old`, formule du versionCode), commentaire du workflow (ex. de tag) —
  `maintenance.pdf` recompilé (695 173 octets) ; les mentions historiques
  (`REFONTE.md`, lignes de journal, `v0.0.79_beta`) restent telles quelles.
  Commit `d9f76d8` poussé sur `master`.
- **Bascule du tag** : release GitHub `v0.0.80_beta` supprimée (`gh release delete
  --cleanup-tag` → tag distant retiré), tag local `v0.0.80_beta` (9df0b44) supprimé,
  tag **`v0.0.80`** posé sur `d9f76d8` (dernier commit : `master` = `6e7f745` +
  versionName release) et poussé.
- **Build + release (run push 45132939823 VERT)** : `versionCode=26327013`
  (base datée 26327 du 23/11 + run #13 — installable par-dessus 26326012 ✓) ;
  **release `v0.0.80` = Latest**, prerelease=false, 2 APK attachés
  (`OpenWebUI_Android-0.0.80-debug.apk` / `-release.apk`, 262 Mo).
- **Vérification APK release téléchargé** (880 fichiers scannés) : tous les
  marqueurs vocaux présents — `__callDictation` ×15, `__callSilent` ×7,
  `Call STT` ×5, `resumeAfterDictation` ×5, `pauseForDictation` ×4,
  `__callVadHit`/`__callSpeechGate` ×6, `provider!=="android"` ×1.
- **Dette CI notée** : `softprops/action-gh-release@v2` reste la dernière action
  Node 20 (annotation GitHub, forcée sur Node 24) — la v3.0.4 existe (Node 24,
  maintenance release) mais ne peut être validée réellement que sur un build de
  tag (l'étape Release est conditionnelle `refs/tags/v*`) : montage réservé au
  prochain cycle de version, sans rien changer à la release 0.0.80 livrée.

## 2026-11-23 18:10 UTC — correctif Typst intégré : gestion des fichiers (D14)

- **Contexte** : l'utilisateur signale des erreurs d'accès fichier intermittentes
  lors de l'usage de l'outil Typst intégré. Analyse d'abord par observation
  (artefacts APK, répertoires de données, tests du moteur) puis corrections.
  Les causes identifiées : (1) `compile_typst` compilait des *octets*
  (`compile(source.encode(...))` / `compile(Storage.get_file(...))`) — sans chemin
  de base, les `#include` et images relatives échouaient (`file not found`,
  `os error 2`) ; (2) le cache Typst était déduit de `HOME`/`XDG_CACHE_HOME`
  selon le contexte (trois caches observés) → retéléchargement des paquets
  `@preview` et échecs hors ligne ; (3) ni répertoire de travail ni diagnostic.
- **Corrections** :
  - `android_main.py` : `TYPST_CACHE_DIR = <HOME>/cache/typst` ancré et créé ;
    `scripts/env.sh` / `setup-env.sh` : même variable sur le poste
    (`$XDG_CACHE_HOME/typst`) ;
  - `patches/backend/27-tools__android_tools.py.patch` (P11) : le `.typ` est
    toujours écrit dans `<HOME>/typst-work/<uuid>.typ` puis compilé **par chemin**
    et supprimé en `finally` ; paquets embarqués copiés dans le cache ancré ;
    champ `diagnostic` (cache/bundle/espace libre) sur erreur. L'en-tête du diff
    a dû être recalculé (`+1,563`) : un en-tête obsolète tronquait 54 lignes du
    fichier généré (SyntaxError détectée puis corrigée) ;
  - `typst/preview/` : 6 paquets `@preview` (cetz, fletcher, h-graph, ilm,
    merman, oxifmt — 116 fichiers, 9,5 Mo) ajoutés aux assets via
    `app/build.gradle` ; `MainActivity.prepareTypstPackages()` les extrait dans
    `<filesDir>/typst` (marqueur versionné, échec non bloquant) ;
  - `docs/helpers.typ` 600 → 644 ; `**supprimé**` → `*supprimé*` (l.979) => plus
    de warning Typst ; `docs/maintenance.typ` + section `sec-typst-fichiers`,
    `maintenance.pdf` recompilé (710 046 octets).
- **Validations** : `apply_patches.sh` 39 patchs / 0 échec, `py_compile` du
  fichier généré OK (563 lignes), test moteur `#include` compilé par chemin → PDF
  produit (l'ancien chemin par octets échouait) ; submodule restauré vierge.
  **Ces correctifs ne sont PAS dans la release `v0.0.80` déjà livrée** : une
  validation CI puis un nouveau cycle de version seront nécessaires pour les
  embarquer.

## 2026-11-23 18:17 UTC — préparation prerelease `v0.0.81_beta`

- `app/build.gradle` : `versionName '0.0.80'` → `'0.0.81_beta'` (le `versionCode`
  reste calculé à la construction : base datée du jour du tag + numéro de run).
- `.github/workflows/build-apk-submodule.yml` : l'étape Release porte désormais
  `prerelease: ${{ contains(github.ref_name, '_beta') }}` et
  `make_latest: ${{ !contains(github.ref_name, '_beta') }}` — un tag `*_beta`
  est publié en prerelease et ne remplace jamais `v0.0.80` comme *Latest*.
  Le commentaire d'en-tête cite le nouveau tag d'exemple.
- Les mentions `v0.0.80` / `v0.0.80_beta` dans `maintenance.typ`, `PATCHES.md` et
  `REFONTE.md` sont **historiques** et restent telles quelles.
- Run de validation du correctif Typst `#45235746358` (sur `0e7ba5d`) encore en
  cours au moment de cette écriture ; le build du tag `v0.0.81_beta` servira de
  validation finale (même arborescence, avec le suffixe de version en plus).

→ suite et résultat final dans l'entrée 18:33 ci-dessous.

## 2026-11-23 18:33 UTC — prerelease `0.0.81_beta` livrée puis corrigée

- Run de tag `#45236918610` **vert** (commit `4ba246e`, `versionCode=26327015`).
  Release `v0.0.81_beta` créée à 18:25 UTC : **prerelease=true**, 2 APK
  (289 325 699 o debug / 278 399 694 o release). `v0.0.80` reste *Latest*
  (`prerelease=false`) : le nouveau mécanisme `prerelease`/`make_latest` du
  workflow fonctionne.
- **Bug détecté à la vérification de l'APK livré** : Gradle copie le *contenu*
  du répertoire `typst/` dans les assets → les paquets arrivent sous
  `assets/preview/...` et non `assets/typst/...`. `prepareTypstPackages()`
  cherchant `assets/typst` levait `FileNotFoundException` à chaque démarrage
  (extraction non bloquante, donc invisible sauf dans le log) : le rendu hors
  ligne n'était donc pas effectif dans cette première `0.0.81_beta`.
- **Correction** : `MainActivity.prepareTypstPackages()` lit désormais l'asset
  `preview` et extrait vers `<filesDir>/typst/preview` (attendu par
  `compile_typst()`) ; `maintenance.typ` documente le piège Gradle (section
  `sec-typst-fichiers`), `maintenance.pdf` recompilé (711 309 octets).
  Le patch Python D14 était bien présent dans l'APK (`TYPST_CACHE_DIR`,
  `typst-work` relevés dans `android_tools.pyc`) : seule l'extraction des
  assets était en défaut.
- La release et le tag `v0.0.81_beta` ont été **supprimés puis recréés** sur le
  commit corrigé `4ec1296` (`gh release delete --cleanup-tag`, tag local supprimé,
  repoussé explicitement — jamais `git push --tags`). Aucune release antérieure
  n'a été touchée.

## 2026-11-23 18:43 UTC — prerelease `v0.0.81_beta` finalisée

- Run de tag `#45239831454` **vert** (commit `4ec1296`, `versionCode=26327016`).
- Release `v0.0.81_beta` publiée à 18:41:47 UTC : **prerelease=true**, 2 APK
  (`OpenWebUI_Android-0.0.81_beta-debug.apk` et `-release.apk`, 278 399 694 o).
  `v0.0.80` reste la release **Latest** (`prerelease=false`) : le mécanisme
  `prerelease`/`make_latest` du workflow est validé en conditions réelles.
- **Vérification de l'APK release téléchargé** : `assets/preview/` contient bien
  116 fichiers / 6 paquets (cetz 0.3.4, fletcher 0.5.8, h-graph 0.1.0, ilm 2.1.0,
  merman 0.3.0, oxifmt 0.2.1), plus aucun `assets/typst/` erroné ; le patch D14
  est présent dans `android_tools.pyc` (`TYPST_CACHE_DIR`, `typst-work`,
  `paquets Typst embarqués`). La prerelease livrée est donc fonctionnelle hors
  ligne.
- État du dépôt : `master` = `4ec1296`, tag `v0.0.81_beta` → `4ec1296`,
  `v0.0.80` → `d9f76d8`. Pour diffuser en stable, il faudra un nouveau tag
  `v0.0.81` (non bêta) — non fait à ce stade.

## 2026-11-23 18:47 UTC — diagnostic (sans modification) : display_file et fichiers execute_code

- Question utilisateur : pourquoi `display_file` n'affiche pas les fichiers écrits
  par `execute_code` dans `/mnt/uploads` (pas d'identifiant applicatif) ?
- **Constat** : le comportement observé est celui de la version livrée, mais il
  vient d'un pont incomplet, pas d'une règle de conception.
  - `display_file` (amont) accepte un `file_id`, une URL
    `/api/v1/files/<id>/content` ou un chemin de terminal ; le patch P30 ajoute
    `/mnt/uploads/<nom>` **uniquement si** le fichier existe physiquement dans
    le vrai `UPLOAD_DIR` de l'app. Les fichiers Pyodide vivent dans un système
    de fichiers virtuel (IndexedDB) côté WebView : P30 ne les voit pas.
  - `remonte_fichiers_sable` (P41/P108) a précisément pour rôle d'enregistrer
    ces fichiers de sortie et de leur attribuer un `file_id`, mais il lit
    `output['files']`. Or le callback `executePythonAsWorker` de
    `vendor/open-webui/src/routes/+layout.svelte` ne renvoie que
    `{stdout, stderr, result}` — jamais `files`. Le mécanisme P41/P108 est donc
    inerte dans l'APK : aucun ID créé.
  - `compile_typst` ne dépend pas de ce pont : il tourne côté serveur dans
    l'APK et appelle lui-même `Storage.upload_file` + `Files.insert_new_file`,
    d'où son `file_id` fonctionnel.
- **Contournement actuel** : navigateur de fichiers du bloc de code
  (`PyodideFileNav`, bouton Télécharger) puis ré-upload dans l'app, qui crée
  alors un `file_id`. Correctif possible (non appliqué) : patcher `+layout.svelte`
  pour renvoyer les fichiers écrits au backend, afin que P41/P108 les enregistre.

## 2026-11-23 20:21 UTC — diagnostic multi-user (sans modification)

- Question : les `file_id` distinguent-ils les fichiers par utilisateur dans la
  base, et comment concilier le correctif envisagé avec le multi-utilisateur ?
- **Réponse** : l'ID est un UUID global ; l'appartenance est portée par
  `FileModel.user_id`, renseignée par `Files.insert_new_file(user_id, …)`, et
  vérifiée par `_has_read_access_to_file` (propriétaire, admin, `access_grants`,
  pièce jointe au modèle). Le contrôle par ID est donc bien réel — **sauf**
  contours :
  - P30 dans `display_file` (`/mnt/uploads/<nom>`) court-circuite ce contrôle et
    renvoie `/fm/raw?name=…` ; or `/fm/raw` et `/fm/delete-raw` n'exigent que
    `get_verified_user` (tout utilisateur connecté) et agissent sur n'importe
    quel nom du dossier uploads. Fuite inter-comptes potentielle, préexistante.
  - `_uploads_pour_sable()` injecte dans le bac à sable les fichiers du dossier
    uploads dont le nom figure dans le code, **sans filtre `user_id`** : un
    utilisateur connaissant un nom peut le faire charger dans son propre sandbox.
  - Le navigateur `/fm`, lui, filtre bien via `Files.get_file_list(user_id=uid)`.
- **Compatibilité du correctif Typst D14** : `compile_typst` utilise
  `user_id = __user__['id']`, un UUID frais et un nom physique préfixé
  `<uuid>_<base>` → conforme au modèle multi-user ; seul le pont P41/P108 reste
  à activer proprement.
- **Ordre recommandé avant activation de P41/P108** : (1) neutraliser le
  raccourci P30 ou le faire résoudre vers un `file_id` ACL-vérifié ; (2) filtrer
  `_uploads_pour_sable` par utilisateur ; (3) durcir `/fm/raw` et
  `/fm/delete-raw` (propriétaire ou admin) ; (4) seulement alors patcher
  `+layout.svelte` pour remonter les fichiers de sortie. Non appliqué : demande
  d'un cycle de version dédié et de tests multi-comptes.

## 2026-11-23 20:54 UTC — P120 appliqué, toujours sur `v0.0.81_beta`

- Demande utilisateur : appliquer les quatre points **sans changer de version**.
- Patchs source de vérité modifiés :
  - `patches/frontend/06-pyodide-output-files.patch` (nouveau) :
    `executePythonAsWorker` compare `/mnt/uploads` avant/après, lit les fichiers
    créés via `fs:read` et les renvoie en base64 dans `output['files']` ;
    garde de 2 s sur chaque requête FS pour ne jamais bloquer `sio.call`.
  - `patches/backend/27-tools__android_tools.py.patch` : `_uploads_pour_sable`
    est `async`, filtré par `user_id` ; `remonte_fichiers_sable` réutilise un
    fichier existant (même nom/taille) et renvoie `{name, file_id}`.
  - `patches/backend/28-tools__builtin.py.patch` : appel await filtré ;
    `display_file('/mnt/uploads/<nom>')` résout vers un `file_id` détenu par
    l'utilisateur (tous pour un admin) puis passe par `_has_read_access_to_file`.
    Le raccourci `/fm/raw` de P30 est supprimé.
  - `patches/backend/02-android_fm.py.patch` : `_fm_peut_lire()` impose
    propriétaire ou admin sur `/fm/raw` et `/fm/delete-raw`.
- Recalcul des en-têtes : patch 27 `@@ -0,0 +1,592 @@`, patch 02 `+1,1374`.
- `bash scripts/apply_patches.sh` : 40 appliqués, 0 échec ; `--check` :
  36 déjà appliqués, 0 échec. `py_compile` OK sur les trois modules Python.
- `docs/maintenance.typ` : nouvelle section 14.6 « Fichiers du bac à sable et
  multi-utilisateur » ; `docs/maintenance.pdf` recompilé (722 808 octets).
- Version inchangée : `build.gradle` reste en `0.0.81_beta`. Le tag et la
  release `v0.0.81_beta` ont été recréés sur le nouveau commit (comme pour le
  correctif d'assets), sans toucher à `v0.0.80` (Latest).

## 2026-11-23 21:05 UTC — release P120 livrée (même tag)

- Ancienne release/tag `v0.0.81_beta` supprimés (`gh release delete
  --cleanup-tag`), puis tag recréé sur `84f4cc3`. Run CI `#45264372959` vert
  (21:04 UTC). Release publiée 21:03:42 UTC : `prerelease=true`, 2 APK.
  `Latest` reste `v0.0.80`.
- APK release vérifié (278 389 762 octets) :
  - `assets/frontend/_app/` : 1 813 fichiers (garde-fou P20 > 500) ;
  - `assets/preview/` : 116 fichiers / 6 paquets Typst, aucun `assets/typst/` ;
  - backend embarqué (`app.imy`) : marqueurs `Fichier introuvable ou non
    autorisé` (builtin.pyc), `_fm_peut_lire` (android_fm.pyc),
    `get_files_by_user_id` (les trois modules) ;
  - frontend minifié : `clearTimeout(…)/2e3`, `fs:list` sur `/mnt/uploads`,
    `fs:read` puis `files:ye` dans le callback — P120 bien présent dans le JS
    livré.
- État final : `master` = `84f4cc3`, tag `v0.0.81_beta` → `84f4cc3`,
  `v0.0.80` → `d9f76d8`, `Latest` = `v0.0.80`.

## 2026-11-23 21:24 UTC — P121 : modules Pyodide « absents » (diagnostic + correctif)

- Signalement : dans Pyodide manqueraient numpy, pandas, matplotlib, scipy,
  seaborn, sympy, mpmath, PIL, pymupdf/fitz, statsmodels, bs4.
- **Constat** : les 56 wheels sont bien dans l'APK release vérifié et tous
  enregistrés dans `assets/frontend/pyodide/pyodide-lock.json` (364 paquets).
  Les 22 noms proposés par `_pyodide_packages()` sont tous présents dans le
  lock. Rien ne manque côté artefact.
- **Cause** : `+layout.svelte` reconstruisait sa propre liste par regex
  (`import X` / `from X`) et n'utilisait pas `data.packages` envoyé par le
  backend (`builtin.py` l.899). Un import dynamique (`__import__`, `importlib`,
  liste de noms) ne chargeait aucun wheel → ModuleNotFoundError pour tous les
  modules, y compris ceux détectés en apparence par la regex locale.
  La regex locale omettait en outre mpmath, PIL, fitz/pymupdf, statsmodels.
- **Correctif** dans `06-pyodide-output-files.patch` (P121) : le handler passe
  `data.packages` à `executePythonAsWorker`, la liste backend fait foi et est
  fusionnée avec la détection locale complétée des alias. `apply_patches.sh` :
  40 appliqués, 0 échec ; `py_compile` OK.
- `docs/maintenance.typ` : paragraphe P121 ajouté à la section 14.6 ; PDF
  recompilé (726 316 octets).

## 2026-11-23 21:33 UTC — P121 livré (même tag)

- Release/tag `v0.0.81_beta` recréés sur `1f85ca2`. Run CI `#45269484440`
  vert (21:32 UTC), 2 APK, `prerelease=true`, `Latest` toujours `v0.0.80`.
- APK release vérifié (278 400 778 octets) : `_app/` 1 813 fichiers,
  `preview/` 116 fichiers ; dans le JS minifié livré, la chaîne
  `execute:python` appelle bien le worker avec `L.packages||[]` et la liste
  fusionnée `[...new Set([...M||[],...Ie])]` inclut mpmath, PIL→pillow,
  fitz→pymupdf et statsmodels. Le correctif P120 (fichiers de sortie) reste
  présent dans le même bundle.
- État final : `master` = `1f85ca2`, tag `v0.0.81_beta` → `1f85ca2`.

## 2026-11-23 21:52 UTC — P122 : 16 modules embarqués invisibles de execute_code

- Signalement : 18 modules « absents » vérifiés par import (liste effective :
  httpx, sniffio, anyio, distro, openai, typing-inspection, annotated-types,
  click, pathspec, platformdirs, pytokens, mypy-extensions, black, pydantic,
  pydantic-core, jiter).
- **Constat** : wheels réelles et valides dans l'APK (tailles et modules
  vérifiées), entrées de lock correctes avec `depends`/`imports`. Cause : la
  table `_pyodide_packages()` ne couvrait que 23 noms — aucun de ces 16
  n'était transmis à micropip, donc jamais installé.
- **Correctif** : table régénérée depuis les `imports` du lock livré (61 alias,
  56 wheels) ; ajout de `docx`, `pptx` et des variantes hyphen/underscore.
  Vérifié par exécution de la fonction seule :
  `import httpx` → `['httpx']`, `from openai import OpenAI` → `['openai']`,
  `__import__('anyio')` → `['anyio']`, `from typing_inspection import …`
  → `['typing-inspection']`.
- `docs/maintenance.typ` : paragraphe P122 ajouté ; PDF recompilé (733 193
  octets).

## 2026-11-23 22:00 UTC — P122 livré (même tag)

- Release/tag `v0.0.81_beta` recréés sur `df000d7`. Run CI `#45274229883`
  vert (22:00 UTC), 2 APK, `prerelease=true`, `Latest` toujours `v0.0.80`.
- APK release vérifié (278 417 678 octets) : `_app/` 1 813 fichiers,
  marqueur `typing-inspection` présent dans `android_tools.pyc` livré.
- État final : `master` = `df000d7`, tag `v0.0.81_beta` → `df000d7`.

## 2026-11-23 22:41 UTC — P123 : pont de fichiers restauré + patchs allégés

- Signalement (tableau utilisateur) : fichiers créés par `execute_code`
  visibles dans `/mnt/uploads` mais **invisibles** dans l'API fichiers ;
  `display_file` sur ces chemins répondait « Fichier introuvable ou non
  autorisé » ; `delete_file` demandait un ID indisponible. `compile_typst`
  et les uploads utilisateur fonctionnaient.
- **Cause** : le patch `06-pyodide-output-files.patch` régénéré pour P121
  depuis une source amont vierge avait **effacé** la collecte de fichiers de
  sortie introduite par P120. Vérifié sur l'APK livrée : `fs:list`, `fs:read`
  et `/mnt/uploads` absents du nœud principal du bundle (présents seulement
  dans le worker). Le backend (`remonte_fichiers_sable`) était intact mais ne
  recevait jamais `output['files']`.
- **Correctif P123** :
  - nouveau module `vendor/open-webui/src/lib/android/pyodide-files.ts`
    (patch `frontend/07-pyodide-files-module.patch`) : requêtes FS bornées à
    2 s, `listUploads`, `collectOutputFiles` (comparaison avant/après,
    plafond 4 Mo), `mergePackages` ;
  - `06-pyodide-output-files.patch` réécrit : 78 lignes au lieu de 101+39,
    7 hunk (1 import, signature, fusion backend, instantané avant exécution,
    handler async, collecte + `files:`, transmission `data.packages`). La
    regex amont de détection n'est plus du tout modifiée (P122 couvre les 61
    alias côté backend) ;
  - `delete_file` accepte `/mnt/uploads/<nom>` et résout vers le `file_id`
    ACL-vérifié (patch `backend/27`) ;
  - `check_apk.py` : garde-fou sur les marqueurs du nœud principal — il
    signale bien 3 erreurs sur l'APK P122.
- `apply_patches.sh` : 41 appliqués, 0 déjà, 0 échec ; `py_compile` OK.
  `docs/maintenance.typ` : paragraphe P123 ; PDF recompilé (738 766 octets).

## 2026-11-23 22:53 UTC — P123 livré (même tag)

- Release/tag `v0.0.81_beta` recréés sur `61e9bfb`. Run CI `#45282591933`
  vert (22:52 UTC), 2 APK, `prerelease=true`, `Latest` toujours `v0.0.80`.
- APK release vérifié (278 422 814 octets) : `check_apk.py` vert, y compris
  le nouveau garde-fou (marqueurs `fs:list`, `fs:read`, `/mnt/uploads` dans
  le nœud principal `0.CSa73TZt.js`). Le minifié montre la séquence
  `[...new Set(...)]`, l'instantané `await Dn(...)` avant `postMessage`,
  et le callback `{stdout, stderr, result, files: Me}` ; le handler
  `execute:python` transmet `R.packages||[]`. Dans `android_tools.pyc`,
  `delete_file` contient bien `/mnt/uploads/` et le message ACL.
- État final : `master` = `61e9bfb`, tag `v0.0.81_beta` → `61e9bfb`.

## 2026-11-23 23:25 UTC — P124 (en cours de livraison)

Trois points signalés, trois causes distinctes :

1. **Fichiers `execute_code` absents de `list_files`** — le pont P123 remontait
   bien les fichiers, mais deux filtres pouvaient encore les écarter :
   - backend (`27-tools__android_tools.py.patch`, `remonte_fichiers_sable`) :
     le garde-fou « déjà présent sur disque » sautait l'enregistrement dès
     qu'un ancien fichier non enregistré portait le même nom. La déduplication
     porte désormais sur la base, en indexant le **nom affiché** et le **nom
     stocké** `<uuid>_<nom>` ; un contenu inchangé réutilise son `file_id`,
     un contenu modifié en reçoit un nouveau. Trace journalisée
     `P124 fichiers sortie recus=…` / `P124 fichiers enregistres=…` ;
   - frontend (`pyodide-files.ts`, module propre au fork) : le collecteur
     excluait tous les noms présents dans les fichiers d'entrée, donc un
     fichier existant **écrasé** par le code n'était jamais remonté. Le filtre
     par nom est retiré ; seule la comparaison avant/après fait foi. Le patch
     `06-pyodide-output-files.patch` passe de 78 à 76 lignes.
2. **Typst `file_path` : « a bytes-like object is required »** —
   `Storage.get_file()` renvoie un **chemin** (`str`), pas des octets :
   `fh.write(str)` levait l'erreur. `_read_and_compile()` compile désormais le
   vrai chemin pour `file_path` (contexte `#include`/images relatif conservé)
   et n'écrit un temporaire que pour `source`. La résolution async accepte
   chemin disque, `/mnt/uploads/<nom>` (résolu vers `<uuid>_<nom>` en base),
   `file_id`, nom affiché et URL `/api/v1/files/<id>/content`. Le mode `source`
   reste inchangé (contournement confirmé).
3. **PyYAML absent** — wheel officielle `pyyaml-6.0.3-cp314-…wasm32.whl`
   téléchargée depuis le CDN Pyodide v314.0.3 (URL vérifiée 200), sha256
   `2d30008b…630086b` **conforme** au `pyodide-lock.json`. Ajoutée à
   `wheels-extra/` (4 wheel versionnées), `pyyaml`/`yaml`/`_yaml` ajoutés à la
   table de détection (70 alias), prompt du bac à sable mis à jour.

- `check_apk.py` : la liste des wheels garanties inclut `pyyaml-`, et le `.pyc`
  embarqué doit contenir `P124 fichiers enregistres` et `pyyaml` (justification
  : éviter qu'un correctif présent seulement dans les sources du dépôt soit
  livré sans l'être dans l'APK — même piège que P121/P123).
- `scripts/test_p124.py` (nouveau) : 8 contrôles locaux — 5 formes de
  `file_path`, non-régression `source`, enregistrement d'une sortie malgré un
  fichier homonyme sur disque, déduplication sans doublon. Tous verts avec
  `.venv313/bin/python3`.
- `apply_patches.sh` : 41 appliqués / 0 déjà / 0 échec (source amont restaurée
  puis reconstruction complète) ; `py_compile` OK ; `docs/maintenance.typ`
  mis à jour, PDF recompilé (747 009 octets, 0 avertissement).

### 23:27 UTC — correctif de livraison

- Premier run `#45288655732` **échoué** à l'étape frontend : l'en-tête du
  patch 07 annonçait 85 lignes alors que le module en contient 87 ; `patch`
  a donc tronqué `pyodide-files.ts` juste avant la fin de `mergePackages`
  (`Unexpected end of file` d'esbuild). Cause : erreur de comptage humaine
  lors de l'ajout des 2 lignes de commentaire P124.
- Tous les en-têtes `@@ -a,b +c,d @@` des 41 patchs ont été revérifiés par
  script (0 divergence) ; en-tête 07 corrigé à 87, reconstruction complète
  (41/0/0), module complet (87 lignes) et `scripts/test_p124.py` revérifié.
- Publication reprise sur le même commit `7544dbf` : le tag pointant sur le
  run échoué est supprimé puis recréé (aucune release n'avait été créée).

## 2026-11-23 23:38 UTC — P124 livré (même tag)

- Correctif de l'en-tête du patch 07 commité en `0b0f3ac`. Tag
  `v0.0.81_beta` recréé dessus. Run CI `#45289260291` **vert** (23:37 UTC),
  2 APK, `prerelease=true`, `Latest` toujours `v0.0.80`.
- APK release vérifiée : 278 535 127 octets, `check_apk.py` vert — y compris
  les nouveaux contrôles P124 (wheel `pyyaml-` dans `assets/frontend/pyodide/`
  et marqueurs `P124 fichiers enregistres` + `pyyaml` dans
  `android_tools.pyc`). Nœud principal `0.D3UkNt07.js` : `fs:list`, `fs:read`,
  `/mnt/uploads` présents ; le collecteur minifié ne contient plus le filtre
  par noms d'entrée (`h.get(g.name)===g.size` fait seul la distinction), et
  `mergePackages` est complet en fin de module.
- État final : `master` = `0b0f3ac`, tag `v0.0.81_beta` → `0b0f3ac`.

## 2026-11-23 23:44 UTC — P125 (en cours de livraison)

Suite directe de la limite annoncée après P124 : un fichier écrasé avec
**exactement la même taille** échappait encore au pont (le worker n'expose que
`size` dans `fs:list`, et le backend comparait la taille méta).

- *Frontend* (`pyodide-files.ts`, module propre au fork, **zéro patch amont
  supplémentaire**) : nouveau `snapshotUploads()` qui capture les octets des
  fichiers ≤ 4 Mo avant l'exécution ; `collectOutputFiles()` compare désormais
  les contenus octet par octet (`memeContenu`) au lieu des tailles. Le patch
  `06-pyodide-output-files.patch` importe/appelle `snapshotUploads` (76 lignes,
  empreinte inchangée sur `+layout.svelte`).
- *Backend* (`27-tools__android_tools.py.patch`) : la déduplication de
  `remonte_fichiers_sable()` lit le fichier stocké via `Storage.get_file()` et
  compare ses octets à ceux remontés ; la taille méta n'est plus utilisée.
  Deux contenus identiques gardent le même `file_id`, un contenu modifié en
  reçoit un nouveau — y compris à taille constante. Trace journalisée passée
  à `P124/P125 fichiers enregistres=…`.
- *Contrôles* : `scripts/test_p124.py` passe à 9 scénarios (ajout de
  l'écrasement à taille égale), tous verts ; `check_apk.py` exige le marqueur
  `P124/P125` dans le `.pyc` (il échoue bien sur l'APK P124, échec attendu
  vérifié) ; tous les en-têtes de patchs revérifiés (0 divergence) ;
  `apply_patches.sh` 41/0/0 ; `py_compile` OK.
- `docs/maintenance.typ` complété, PDF recompilé (748 619 octets, 0
  avertissement).

## 2026-11-23 23:53 UTC — P125 livré (même tag)

- Commit `217a9e7`, tag `v0.0.81_beta` recréé dessus. Run CI
  `#45291459951` **vert** (23:53 UTC), 2 APK, `prerelease=true`, `Latest`
  toujours `v0.0.80`.
- APK release vérifiée (278 521 915 octets) : `check_apk.py` vert, marqueur
  `P124/P125 fichiers enregistres` et `pyyaml` présents dans
  `android_tools.pyc`. Le nœud principal (`0.BhTwFzIv.js`) contient **deux**
  `fs:read` : l'instantané avant exécution (`contenus.set(...)`) et la
  comparaison après (`Ro(n.contenus.get(...), L)`), puis `mergePackages`
  complet en fin de module.
- État final : `master` = `217a9e7`, tag `v0.0.81_beta` → `217a9e7`.

## 2026-11-24 00:19 UTC — P126 (en cours de livraison)

Signalement : l'explorateur Open WebUI et `/fm` ne montrent pas l'ensemble des
fichiers de l'utilisateur. L'utilisateur a précisé le périmètre attendu :
**le filesystem affiche les fichiers de l'utilisateur courant** — `list_files`
est la référence.

Diagnostic (quatre causes distinctes) :

1. `/fm` (`02-android_fm.py.patch`) et l'outil `list_files`
   (`27-tools__android_tools.py.patch`) posaient `user_id=None` pour un
   administrateur, donc tous les comptes — contrairement à l'explorateur
   (`/files/user/search`, toujours `user.id`). Quatre écrans, quatre ensembles.
2. `list_files` plafonnait à 200 fichiers sans pagination.
3. `/fm` paginait les 50 fiches de base par page mais ajoutait **tous** les
   orphelins disque à chaque page ; le compteur `Nom ({total})` ne
   correspondait pas au contenu affiché. De plus `_fm_orphelins` ne scannait
   que le premier niveau de `uploads/`.
4. Le pont P124/P125 avalait les exceptions d'enregistrement (`except: pass`) :
   un fichier écrit dans le sable mais non enregistré disparaissait sans trace
   de l'explorateur **et** de `/fm`.

Correctifs :

- `uid = user.id` dans `/fm` (y compris admin) ; `list_files` utilise
  `user.get('id')`, rend `[]` sans identifiant et pagine par 200 jusqu'à
  épuisement (garde-fou 10 000), en exposant aussi `meta.name`.
- `/fm` : `_UP.rglob('*')` (orphelins récursifs), union base + orphelins dans
  une seule liste triée par date, pagination sur l'union (le `total` et les
  liens précédent/suivant reflètent enfin le contenu).
- Pont : `journal_exec_ligne("P126 echec enregistrement …")` sur chaque échec,
  nom du fichier et exception inclus.
- `scripts/test_p126.py` (nouveau) : 6 contrôles verts — 450 fichiers sur 3
  pages, aucun appel avec un autre `user_id` malgré `role=admin`, absence du
  fichier d'autrui, trace d'échec d'enregistrement, 4 marqueurs `/fm`.
- `check_apk.py` exige le marqueur `P126 echec enregistrement` dans
  `android_tools.pyc` (justification : éviter qu'un correctif livré seulement
  dans les sources du dépôt soit absent de l'APK — même piège que P121/P123).
- `apply_patches.sh` : 41 appliqués / 0 déjà / 0 échec ; en-têtes de patchs
  revérifiés (0 divergence) ; `py_compile` OK ; `docs/maintenance.typ` complété
  et PDF recompilé (755 562 octets, 0 avertissement).

## 2026-11-24 00:28 UTC — P126 livré (même tag)

- Commit `e5e0047`, tag `v0.0.81_beta` recréé dessus. Run CI `#45296268540`
  **vert** (00:27 UTC), 2 APK, `prerelease=true`, `Latest` toujours `v0.0.80`.
- APK release vérifiée (278 529 579 octets) : `check_apk.py` vert. Dans
  `android_tools.pyc` : `P126 echec enregistrement`, `P124/P125 fichiers
  enregistres` et `pyyaml` présents ; dans `android_fm.pyc` : `rglob` et
  `get_file_list` présents. Nœud principal du frontend : `fs:list`, `fs:read`,
  `/mnt/uploads` intacts.
- État final : `master` = `e5e0047`, tag `v0.0.81_beta` → `e5e0047`.

## 2026-11-26 21:22 UTC — P151 (en cours de livraison)

Demande : détailler puis corriger les éléments de *Admin → Documents →
extraction* qui supposent un service ou un moteur local.

Diagnostic :

1. « PDF Extract Images (OCR) » (`PDF_EXTRACT_IMAGES`, visible car
   `USE_SLIM_DOCKER` n'est jamais posé → `features.slim=false`) appelait
   `rapidocr.RapidOCR` + ONNX Runtime, absents de l'APK : `ModuleNotFoundError`
   au premier PDF contenant des images. Les modes *Page*/*Single* de `pypdf`
   n'ont, eux, aucun problème.
2. MinerU démarrait avec `MINERU_API_MODE=local` et
   `MINERU_API_URL=http://localhost:8000` : port non servi sur l'appareil
   (8080 = WebUI, 8888 = SearXNG), et l'UI n'exige de clé qu'en mode `cloud`
   → configuration invalide enregistrable sans erreur.
3. Tika (`http://tika:9998`) et Docling (`http://docling:5001`) utilisaient
   des noms d'hôte Docker, non résolus dans l'APK.

Correctifs (3 patchs, aucun fichier amont réécrit à la main) :

- `patches/frontend/08-Documents.svelte.patch` : masque l'interrupteur OCR
  (`{#if false && …}`), laisse le sélecteur de mode PDF intact.
- `patches/backend/34-config__extraction_defaults.py.patch` : MinerU passe en
  `cloud` avec URL vide, Tika et Docling ont une URL vide (l'UI exige une URL
  explicite à la sauvegarde).
- `patches/backend/35-loaders__pdf.py.patch` : `PDFLoader._extract_images()`
  intercepte l'`ImportError` de `rapidocr`, trace `P151 OCR PDF ignore` et
  ignore l'OCR — y compris quand une ancienne configuration avait
  `PDF_EXTRACT_IMAGES=true`.

Validation locale : reconstruction propre (`git -C vendor/open-webui checkout
-- src` + `apply_patches.sh`) → **44 appliqués / 0 déjà / 0 échec** ; 0
divergence d'en-tête ; `py_compile` OK ; `scripts/test_p151.py` vert (4 défauts,
masquage Svelte, garde-fou runtime, marqueur) ; régressions `test_p124.py` et
`test_p126.py` vertes. `check_apk.py` exige désormais le marqueur P151 dans
`pdf.pyc` (justification : comme P124/P126, éviter un correctif livré seulement
dans les sources du dépôt). `docs/maintenance.typ` complété et PDF recompilé
(761 996 octets, 0 avertissement, contrôle grammatical OK).

## 2026-11-26 21:48 UTC — P151 livrée

Secret GitHub réparé : le mot de passe réel du keystore est celui de
`~/.openwebui-release/.password` (identique pour le store et la clé), alors que
les secrets contenaient la valeur différente des lignes `export` de
`CREDENTIALS.txt`. Les 4 secrets ont été reposés depuis le keystore local
(empreinte SHA-256 `7fa258…dc34e4`, identique à l'APK P126 connue) sans rien
afficher ni demander de renvoi. CI `#45897766408` **verte** au 3e essai,
release `v0.0.81_beta` recréée en prerelease, 2 APK, `check_apk.py` vert sur
l'APK release (278 540 459 octets), signature inchangée, `Latest` = `v0.0.80`.

## 2026-11-26 22:01 UTC — P152 : montée amont v0.13.5 (tag v0.0.81_beta conservé)

Demande : « upgrade openwebui à la dernière version, applique les patchs et
mets-les à jour si nécessaire ». Après question, l'utilisateur a choisi de
**conserver le numéro `v0.0.81_beta`** plutôt que d'ouvrir une v0.0.82_beta :
le tag et la release existants sont donc recréés (les APK P151 sont remplacées,
le `versionCode` restant strictement croissant via date + numéro de run).

Amont : `v0.13.4` (`0666e59d2`) → **`v0.13.5` (`926f826ea`)**, 786 fichiers,
66 322 insertions / 31 988 suppressions. Cinq patchs étaient à régénérer :

- `01-CHANGELOG.md.patch` : nouveau changelog embarqué (7 170 lignes, blob
  `dabfc0a`, première entrée `## [0.13.5] - 2026-11-25`) — il est lu par
  l'UI via `pkgutil.get_data('open_webui', 'CHANGELOG.md')` ;
- `21-routers__configs.py.patch`, `28-tools__builtin.py.patch`,
  `31-utils__oauth.py.patch`, `06-pyodide-output-files.patch` : fusion à trois
  voies (base v0.13.4 / correctif fork / amont v0.13.5) ; un conflit par
  fichier, résolu en conservant **l'import amont et le correctif fork**
  (`MANAGED_SCHEMES` + import lazy MCPClient, `StarletteOAuth2App` + repli
  `encode_basic_auth`, `Toaster` local + module Android, P45 + validation
  RRULE amont).

Deux incompatibilités nouvelles avec l'environnement Android :

1. `utils/aws.py` annotait `aiohttp.ClientHandlerType`, absent de l'aiohttp
   3.10 épinglé → nouveau patch `36-utils__aws.py.patch` ajoutant
   `from __future__ import annotations` (annotations différées, aucun changement
   de comportement).
2. `routers/machines.py` importe `asyncssh` au démarrage ; l'amont demande
   2.24.1, qui exige `cryptography>=48.0.1` alors que le fork épingle 42.0.8.
   `requirements-min.txt` ajoute donc **`asyncssh==2.23.0`** (mêmes API
   utilisées, prérequis `cryptography>=39`). `redis` reste à 8.0.1 : aucun
   nouveau code n'utilise les API 8.2.

Validation locale : reconstruction propre → **45 appliqués / 0 déjà / 0 échec** ;
`compileall` muet ; import effectif de `open_webui.main`, `routers.machines`,
`tools.builtin`, `utils.oauth` OK ; régressions P124, P126, P151 vertes.
`check_apk.py` exige désormais `asyncssh` dans le bundle pip et
`## [0.13.5]` dans le changelog embarqué. `docs/maintenance.typ` complété et
PDF recompilé (776 240 octets, 0 avertissement, contrôle grammatical OK).

Livraison : commit `d498691`, tag `v0.0.81_beta` recréé dessus, CI
`#45902427541` **verte** (22:11 UTC), release prerelease recréée à 22:10 UTC
avec 2 APK, `Latest` toujours `v0.0.80`. APK release vérifiée (280 470 200
octets, SHA-256 `b72362b8…8970`) : `check_apk.py` vert, signature
`CN=OpenWebUI Android, O=FredSources` / `7fa258…dc34e4` identique aux versions
précédentes, changelog `## [0.13.5]` et module `asyncssh` bien embarqués.
`versionCode` calculé sur le même jour UTC avec les runs 24 → 25 : il est donc
strictement supérieur à celui de l'APK remplacée (`#45897766408`, run 24), ce
qui garantit l'installation par-dessus sans désinstallation.

## 2026-11-26 22:24 UTC — P153 : PermissionError `/tmp/open-webui-…` au démarrage

Signalement utilisateur : « Erreur au démarrage: PermissionError: [Errno 13]
Permission denied: '/tmp/open-webui-71ndqf72' ».

Cause : le nouvel amont `v0.13.5` contient, dans
`utils/machines/managed.py:48`, une création au chargement du module :
`RUN_DIR = Path(tempfile.mkdtemp(prefix='open-webui-', dir='/tmp'))`. Ce chemin
est écrit en dur et contourne `TMPDIR`, alors qu'`android_main.py::_prepare_env`
place explicitement tous les temporaires dans `<files>/tmp` (variable `TMPDIR`)
avant même d'importer `open_webui.main`. Le répertoire `/tmp` du sandbox Android
n'étant pas accessible en écriture, l'import échoue avant le serveur. C'est le
seul `/tmp` en dur du backend (`grep` exhaustif).

Correctif : `patches/backend/37-utils__machines__managed.py.patch` importe `os`
et utilise `dir=os.environ.get('TMPDIR') or None` — `None` conservant le
comportement standard hors Android. Un marqueur `P153 : RUN_DIR suit TMPDIR`
est ajouté au docstring du module (donc présent dans le `.pyc` embarqué).

Validation : reconstruction propre → **46 appliqués / 0 échec** ; `py_compile`
OK ; `scripts/test_p153.py` vert (aucun `/tmp` en dur, `RUN_DIR` effectivement
créé sous le `TMPDIR` simulé) ; P124, P126 et P151 toujours verts.
`check_apk.py` exige désormais le marqueur P153 dans `machines/managed.pyc`,
pour interdire la réapparition du chemin en dur. `docs/maintenance.typ` complété
et PDF recompilé (785 886 octets, 0 avertissement, contrôle grammatical OK).

Livraison : commit `b593f85`, tag `v0.0.81_beta` recréé dessus, CI
`#45904782842` **verte** (22:33 UTC), release prerelease recréée à 22:32 UTC
avec 2 APK, `Latest` toujours `v0.0.80`. APK release vérifiée (280 470 496
octets, SHA-256 `b3cf5a3c…dff5`) : `check_apk.py` vert, signature
`CN=OpenWebUI Android, O=FredSources` / `7fa258…dc34e4` identique aux versions
précédentes. Contrôle direct du bytecode embarqué : marqueur P153 présent dans
`open_webui/utils/machines/managed.pyc` et chaîne `dir='/tmp'` absente. Le
`versionCode` passe du run 25 au run 26 (même jour UTC) : l'APK reste
installable par-dessus la version précédente sans désinstallation.

## 2026-11-26 23:18 UTC — P154 : « OpenAI: Network Problem » (aiohttp 3.10 vs middlewares)

Signalement utilisateur après P153 : « le moteur de recherche web n'a plus le
local searngx_local, openwebui ne voit plus mes modèles configurés, erreur de
connexion vers mon provider — ça fonctionnait sur la version précédente ».
Précisions obtenues : le message exact est `OpenAI: Network Problem`, le provider
est configuré en `127.0.0.1`, et la liste des moteurs contient toujours
`searxng`.

Cause première (déterminée par comparaison des APK P151 et P153 et par
reproduction locale) : l'amont `v0.13.5` a ajouté le paramètre
`middlewares=(sign_aws_request,)` à quatre constructeurs
`aiohttp.ClientSession` (`routers/openai.py` ×3 pour la liste des modèles,
`utils/session_pool.py` ×1 pour le pool partagé). Or le fork épingle
**aiohttp 3.10.10**, et le support des middlewares côté client n'existe que
depuis aiohttp 3.11. La création de session levait donc
`TypeError: ClientSession.__init__() got an unexpected keyword argument
'middlewares'` **avant même la requête réseau** ; le frontend affichait
« OpenAI: Network Problem ». Reproduit localement sur `.venv313` :
`inspect.signature(aiohttp.ClientSession.__init__)` ne contient pas
`middlewares`. Ce correctif amont est absent de v0.13.4, ce qui explique
que la même configuration fonctionnait avant la montée de version.

Correctif : `patches/backend/38-compat-aiohttp-middlewares.patch` ajoute
`client_session_kwargs(**kwargs)` dans `utils/aws.py`. Ce helper n'ajoute le
middleware AWS que si l'aiohttp installé le prend en charge (comportement amont
préservé sur 3.11+) ; avec 3.10.10 il omet simplement le paramètre. Le middleware
ne concernait de toute façon que Bedrock (`Authorization: AWS4-HMAC-SHA256`),
non utilisé dans l'APK. Les quatre appels passent par le helper. Un marqueur
`P154 : aiohttp 3.10` dans sa docstring permet de vérifier le `.pyc` embarqué.

Validation : reconstruction propre → **47 appliqués / 0 échec** ; `compileall`
muet ; imports de `open_webui.main`, `routers.openai`, `utils.session_pool`,
`routers.configs`, `tools.builtin` OK. `scripts/test_p154.py` va plus loin que
la simple sonde de source : il démarre un faux provider sur `127.0.0.1:8090`
(jamais 8080) et appelle réellement `get_models_request()` — la liste de modèles
revient, là où l'ancien code renvoyait `None`. P124, P126, P151 et P153 restent
verts. `check_apk.py` exige désormais le marqueur P154 dans `utils/aws.pyc`.

À propos de `searngx_local` : ni la v0.13.4 ni la v0.13.5 ne contenaient ce nom
dans la liste des moteurs (comparaison des chunks des deux APK : 863 et 988
fichiers, zéro occurrence ; la liste est identique et ne contient que
`searxng`). Il s'agissait donc d'un libellé/configuration locale. Le moteur
embarqué reste disponible sous `searxng`, et `android_main.py` force la valeur
interne `web.search.engine` à `embedded-searxng` au démarrage : aucun réglage
de recherche n'a été perdu par la montée de version. Si les recherches échouent
encore après P154, il faudra vérifier le champ `SEARXNG_QUERY_URL` dans
Réglages → Web (doit pointer sur `http://127.0.0.1:8888/search?q=<query>`).

## 2026-11-26 23:27 UTC — P155 : deux sous-onglets SearXNG dans `/fm`

Demande utilisateur : « dans /fm dans searngx, j'aimerais 2 sous onglet, 1
service qui est la page actuel et un autre moteur de recherche qui est une
webview sur la page du navigateur ». Précisions obtenues : la webview doit être
*intégrée dans `/fm`* (iframe, sans ouvrir le navigateur système), l'onglet
Service doit rester *la page actuelle à l'identique*, et la nouveauté doit être
livrée dans la même release `v0.0.81_beta` que P154.

Implémentation dans `src/open_webui/android_fm.py` : nouvelle fonction
`_fm_sx_sous_onglets()` (barre « Service » / « Moteur de recherche » avec point
d'état), CSS `.subtabs` et `.sxframe`, lecture du paramètre `sub` dans la route
`/fm` (valeur par défaut `service`, toute valeur inconnue ramenée à `service`).
La vue Service garde son contenu historique ; la vue Moteur de recherche
intègre `<iframe src="http://127.0.0.1:8888/">` quand l'instance est active et
affiche un bouton « Démarrer le service » sinon. Les boutons de service et le
lien d'ouverture dans un nouvel onglet sont communs aux deux vues. Le patch
`02-android_fm.py.patch` (fichier entier) a été régénéré et vérifié : appliqué
sur un répertoire vide, il reproduit `src/open_webui/android_fm.py` à l'identique.

Le garde-fou `check_apk.py` est étendu : il exige le marqueur de docstring P155
dans `android_fm.pyc` embarqué. Justification (règle utilisateur du
2026-11-08) : il s'agit d'une *extension* de contrôle, causée par une nouvelle
fonctionnalité demandée et par le risque concret qu'une reconstruction écrase
le patch du module `/fm` ; aucun contrôle existant n'est affaibli.

Validation : reconstruction propre → **47 appliqués / 0 échec** ; `compileall`
muet ; marqueur P155 effectivement présent dans le `.pyc` compilé ; imports de
`open_webui.main`, `android_fm`, `routers.openai`, `utils.session_pool`,
`routers.configs` et `tools.builtin` OK. `scripts/test_p155.py` appelle la route
`/fm` sans serveur réseau (android_main simulé) : six cas verts, dont l'égalité
exacte défaut ↔ `sub=service`, l'iframe présente seulement si le service est
actif, et le repli sur Service pour une valeur `sub` inconnue. P124, P126,
P151, P153 et P154 restent verts. `docs/maintenance.typ` complété et PDF
recompilé (0 avertissement, contrôle grammatical OK).

Complément demandé en cours de livraison : la carte Service affiche désormais
les valeurs exactes à saisir dans *Open WebUI → Réglages → Web* — moteur
`searxng` (avec la note que la valeur interne `embedded-searxng` est forcée au
démarrage par `android_main.py`) et URL de requête
`http://127.0.0.1:8888/search?q=<query>` pour le champ « SearXNG Query URL ».
Ces deux valeurs sont relues depuis `routers/retrieval.py` et `android_main.py`
(aucune URL inventée). La sonde P155 vérifie leur présence dans le HTML rendu.

Livraison groupée avec P154 : un seul commit, un seul tag `v0.0.81_beta`
écrasé, une seule release prerelease régénérée — détail ci-dessous.

## 2026-11-26 23:40 UTC — livraison groupée P154/P155 sous `v0.0.81_beta`

Un seul commit de code (`e2b6814`, message « P154/P155 — OpenAI aiohttp 3.10
et sous-onglets SearXNG dans /fm ») a été poussé sur `master`, puis l'ancien tag
et l'ancienne release `v0.0.81_beta` ont été supprimés (`gh release delete
--yes --cleanup-tag`) et recréés sur ce commit : le tag annoté pointe bien sur
`e2b68146a0b2e27c814f8b5cd3f07cd8817e7c2f`. CI `#45911506476` **verte** à
23:39 UTC (47 patchs appliqués / 0 échec dans le run, APK debug + release,
vérification de la chaîne). Release publiée à 23:38:51 UTC avec
`isPrerelease=true` ; `Latest` reste `v0.0.80` (vérifié via l'API GitHub
`/releases/latest`), aucune release `v0.0.81` stable ni `v0.0.82_beta`.

APK release : 280 477 840 octets, SHA-256
`d8f27652d882ebe8b01476f2c4501ada3bc0dd51517be5783a0a2c50a9bcde2d`.
APK debug : 291 529 433 octets, SHA-256
`cea405c0c23785cde78fcdf69f108f1d97b8fa539a9a2d9f9ea04650d818e520`.
`check_apk.py` vert sur les deux ; signature `CN=OpenWebUI Android,
O=FredSources`, empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
identique aux livraisons précédentes (mise à jour sans désinstallation).
`versionCode=26330028` (run 28, contre 26330026 en P153) : toujours croissant
sur le même jour UTC.

Contrôle direct du bytecode embarqué (archive `assets/chaquopy/app.imy`, 704
`.pyc`) sur **les deux APK** : marqueur P154 dans `utils/aws.pyc`, marqueur P153
dans `machines/managed.pyc`, et dans `android_fm.pyc` les marqueurs P155,
`class="subtabs"`, `class="sxcfg"`, `http://127.0.0.1:8888/`, la valeur interne
`embedded-searxng` et l'URL de requête `http://127.0.0.1:8888/search?q=<query>`
— le rappel demandé dans la carte Service est donc bien dans l'APK livré.
Aucun serveur de test résiduel (`pgrep -f 'venv313/bin/pyth[o]n'` vide) ; le
port 8080 de l'appli n'a jamais été utilisé par un harnais.

## 2026-11-26 23:47 UTC — P156/P157 : lien de test corrigé et vue Moteur épurée

Deux retours utilisateur après la livraison groupée :

1. « dans parametre searngx le lien est casse , il doit aller ver searngx
   services » : le bouton « Tester la recherche » de la carte Service pointait
   sur `/search?q=test&format=json`. Vérification par énumération des routes de
   `open_webui.main` : `/search` n'existe pas (seules les routes
   `/api/v1/.../search` existent) — le lien renvoyait donc un 404. Corrigé pour
   viser le service SearXNG embarqué `http://127.0.0.1:8888/search?q=test`
   (`target="_blank" rel="noopener"`), libellé « Tester la recherche
   (SearXNG) ». La même URL erronée figurait dans la procédure de test de fumée
   de `docs/maintenance.typ` : elle est corrigée aussi.
2. « dans moteur de recherche je ne veux que l'iframe le reste est du côté
   service » : la vue `sub=engine` ne contient plus que les barres d'onglets
   (indispensables pour revenir en arrière) et l'unique iframe. État, boutons
   Démarrer/Arrêter/Redémarrer, lien de test, rappel de configuration et
   messages `svcmsg` restent exclusivement dans `sub=service`, y compris quand
   le service est arrêté (plus de bouton « Démarrer le service » dans Moteur).

`src/open_webui/android_fm.py` porte les marqueurs P156 et P157 dans son
docstring ; `scripts/test_p155.py` vérifie la cible du lien, la présence des
actions côté Service, l'unicité de l'iframe et l'absence de tout élément de
Service dans la vue Moteur. Le patch « fichier entier »
`02-android_fm.py.patch` est régénéré. `docs/maintenance.typ` complété, PDF
recompilé. Ces deux corrections sont livrées en écrasant une nouvelle fois le
tag et la release `v0.0.81_beta` (détail de livraison ajouté après la CI).

## 2026-11-27 00:02 UTC — P158 : `embedded-searxng` de retour dans le menu web

Signalement utilisateur : « la configuration embedded-searxng n'apparit plus
dans le menu "moteur de recherche web" ». Cause : le correctif historique **P10**
ajoutait la valeur directement dans les chunks JS *précompilés*
(`frontend/_app/immutable/nodes/*.js`). Or la chaîne actuelle (CI v2) recompile
le frontend depuis les sources Svelte du submodule : le patch P10 n'est plus
appliqué et la liste `webSearchEngines` de
`src/lib/components/admin/Settings/WebSearch.svelte` ne contient que `searxng`.
L'option est donc absente du dropdown, alors que `routers/retrieval.py` gère
bien `embedded-searxng` et que `android_main.py` force cette valeur au
démarrage.

Correctif : nouveau patch source `patches/frontend/09-WebSearch.svelte.patch`
qui insère `'embedded-searxng'` juste après `'searxng'` — libellé brut, comme
dans P10, sans inventer de `searngx_local`. `PATCHES.md` est mis à jour pour
relier P10 à P158. `scripts/test_p158.py` applique le patch à la source vierge
du submodule et vérifie l'unicité, la position dans la liste et le support
backend. Extension justifiée du garde-fou `check_apk.py` (règle utilisateur du
2026-11-08) : la chaîne `embedded-searxng` doit désormais figurer dans les
nœuds JavaScript de l'APK, faute de quoi la recompilation frontend pourrait
refaire disparaître l'option sans être détectée ; aucun contrôle existant
n'est affaibli. `docs/maintenance.typ` complété, PDF recompilé.

Premier essai de livraison : CI `#45914805564` **échouée** sur ce seul
contrôle. Le patch était bien appliqué (48 patchs / 0 échec dans le log) et le
frontend recompilé (2 067 fichiers `_app/`), mais `check_apk.py` ne cherchait
`embedded-searxng` que dans `_app/immutable/nodes/*.js` : or `WebSearch.svelte`
est compilé dans un *chunk* partagé (`chunks/SettingsModal.js`). Faux positif
du garde-fou, corrigé en parcourant tous les `.js` de `_app/immutable/`. Ce
contrôle n'est pas affaibli : il couvre désormais noeuds **et** chunks.
`scripts/test_p158.py` vérifie la présence du garde-fou étendu.

## 2026-11-27 00:18 UTC — P159/P160 : sidebar avec état, version `v0.0.81` stable

Demande utilisateur : « dans /fm parametre tu vas enlever le premier niveau de
tab qui est redondant avec la liste dans parametre. dans la liste de parametre
devant openwebui et searngx tu vas reporter le point vert ou rouge en fonction
de l'etat du service », puis « dans /fm n'oubli pas de mettre a jour la versik »,
et enfin « la prochaine version sera une release en v0.0.81 ».

Implémentation : suppression de `_fm_onglets()` et de ses quatre appels
(Paramètres, Journaux, Maintenance, confirmation de réglages) dans
`src/open_webui/android_fm.py` ; les styles `.tabs` sont conservés car le
sélecteur d'origine des fichiers (P109) les utilise encore. `_fm_side()` lit
`android_main.service_status()` et place un point vert (`#22c55e`) ou rouge
(`#ef4444`) devant *Open WebUI* et *SearXNG*. Les sous-onglets SearXNG ne sont
pas touchés. `_FM_VERSION` passe de `0.0.80_beta` à `0.0.81` (pied de page de
chaque page `/fm`), et `versionName` de `app/build.gradle` passe de
`0.0.81_beta` à `0.0.81`.

Décision utilisateur qui l'emporte sur la consigne antérieure (« ne jamais
créer v0.0.81 stable ») : la prochaine release est **stable**, tag `v0.0.81`,
`prerelease=false`, `make_latest=true` (déduit par le workflow de l'absence de
`_beta` dans le nom du tag). Le tag `v0.0.81_beta` reste en place
historiquement mais aucune release n'y est attachée ; `Latest` deviendra
`v0.0.81`. Le commentaire d'en-tête du workflow est mis à jour.

Extension justifiée des garde-fous (règle utilisateur du 2026-11-08) :
`check_apk.py` exige le marqueur P159, interdit la chaîne du composant supprimé
`<div class="tabs">` dans `android_fm.pyc`, et exige la version `0.0.81` sans
la vieille valeur `0.0.80_beta`. Aucun contrôle existant n'est affaibli.
`scripts/test_p159.py` vérifie les six points ci-dessus par rendu direct des
routes. `docs/maintenance.typ` complété, PDF recompilé. Livraison détaillée
après la CI.

## 2026-11-27 00:30 UTC — second échec de CI `#45916306148` : trace P101 obsolète

Le tag stable `v0.0.81` a été poussé sur `2d82f84` et la CI `#45916306148`
s'est terminée en échec sur un seul contrôle : « version du pied de page /fm
non à jour (attendu 0.0.81) », pour les deux APK. Cause : `android_fm.py`
portait encore, dans sa trace de démarrage,
`P101 version=0.0.80_beta ping_timeout=…` alors que `_FM_VERSION` valait bien
`0.0.81`. Les deux constantes coexistaient dans `android_fm.pyc`, et le
garde-fou exigeait l'absence de l'ancienne valeur : échec légitime du contrôle,
mais dû à une chaîne de diagnostic oubliée, non au pied de page.

Correction retenue : mettre la trace P101 à jour (`P101 version=0.0.81`) **à la
source**, puis régénérer `patches/backend/02-android_fm.py.patch`. Le
garde-fou n'est pas assoupli : il continue d'exiger `0.0.81` *et* l'absence de
`0.0.80_beta` dans le `.pyc` livré. `scripts/test_p159.py` vérifie
désormais l'unicité de la version dans `android_fm.py`. Aucune release
`v0.0.81` n'avait été créée par la CI en échec ; `Latest` reste `v0.0.80`
jusqu'à la prochaine CI verte. Nouvelle livraison par recréation du tag
`v0.0.81` sur le commit corrigé (détail après la CI).

### Livraison — 2026-11-27 01:32 UTC

Tag stable `v0.0.81` recréé sur `04bb0d1`, CI `#45922343958` **verte**
(`conclusion: success`, `headSha: 04bb0d1…`). Release publiée le
`2026-11-27T01:31:59Z`, `prerelease=false`, `isDraft=false`, `Latest` =
`v0.0.81` (remplace `v0.0.80`). Aucune prerelease `v0.0.81_beta` n'a été
ressuscitée : seul le tag historique subsiste, sans release attachée.

- APK release : 280 467 932 octets, SHA-256
  `5a21f9577ce5356c6479890e1e312eb28b094bdb1a8d8debd7a8f2fcd172b8e0` ;
- APK debug : 291 525 541 octets, SHA-256
  `4c63b45f1537a490da9304207f243a2f5e30ec508789daf96395c876c87db3ba` ;
- `versionCode=26331032` (log CI, `(date -u +%y%j) * 1000 + run`) :
  installation par-dessus sans désinstallation ;
- signature v2 de l'APK release : `CN=OpenWebUI Android, O=FredSources`,
  empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`,
  identique aux livraisons précédentes ;
- `check_apk.py` vert sur les deux APK (48 patchs appliqués en CI, 0 échec).

Contrôle direct du bytecode embarqué (`assets/chaquopy/app.imy`) sur les deux
APK : marqueurs P153, P154, P155, P156, P157, P159, URL
`http://127.0.0.1:8888/search?q=test`, lien `sub=engine`, version `0.0.81`,
absence de `0.0.80_beta`. Le frontend recompilé contient bien
`embedded-searxng` dans les chunks `_app/immutable/` (contrôle P158 corrigé).
Aucun processus de test résiduel, aucun serveur sur 8080/8090.

## 2026-11-27 06:14 UTC — R161 : `NameError: onglets` sur la page Open WebUI

L'utilisateur a ouvert `/fm` sur l'onglet **Open WebUI** et obtenu :
`NameError: name 'onglets' is not defined` (
`open_webui/android_fm.py`, ligne 968 de l'APK `v0.0.81`). Cause : P159 a
supprimé `_fm_onglets()` et ses appels, mais le template de la page Open
WebUI conservait le marqueur `@@ONGLETS@@` et sa substitution
`page.replace('@@ONGLETS@@', onglets)` : la variable n'existait plus. La page
SearXNG, seule rendue par `test_p159.py`, passait encore — d'où la non-détection
avant publication.

Correctif : retrait du marqueur `@@ONGLETS@@` du template et de la ligne de
substitution. `test_p159.py` rend désormais **huit routes** `/fm` (Open WebUI,
SearXNG service/engine, réglages génériques, Journaux, Maintenance, fichiers et
racine) et échoue sur tout `@@` résiduel ou variables non définies. `check_apk.py`
interdit la chaîne `@@ONGLETS@@` dans `android_fm.pyc` : aucun contrôle existant
n'est affaibli. Le patch `02-android_fm.py.patch` est régénéré. Version
conservée à `0.0.81` ; le tag stable est recréé sur le commit corrigé (détail
après la CI).

## 2026-11-27 06:20 UTC — R162 : retrait du bouton « Tester la recherche »

Demande utilisateur : « enlever le bouton tester la recherche (searxng) ». Le
lien créé en P156 est supprimé de la carte Service de `/fm` ; les actions de
service (Démarrer / Arrêter / Redémarrer) restent. Les URL de requête à reporter
dans Open WebUI (`http://127.0.0.1:8888/search?q=<query>`) et l'iframe du
sous-onglet Moteur ne sont pas modifiées.

`test_p155.py` n'exige plus le lien et vérifie l'absence de `search?q=test` ;
`test_p159.py` contrôle l'absence du libellé sur huit routes ; `check_apk.py`
interdit la chaîne `Tester la recherche` dans `android_fm.pyc`. Aucun contrôle
existant n'est affaibli (le contrôle du lien P156 est remplacé par son contraire,
conformément à la demande). `docs/maintenance.typ` corrigé en conséquence — la
section P156 décrit désormais l'historique du bouton puis son retrait. Version
toujours `0.0.81` ; tag recréé avec R161.

### Livraison — 2026-11-27 06:30 UTC (remplace la livraison 01:32)

Release `v0.0.81` supprimée puis recréée sur `9369888` ; CI `#45951379812`
**verte** (`conclusion: success`), `prerelease=false`, `Latest = v0.0.81`,
publiée le `2026-11-27T06:29:45Z`. Les hashes de la livraison 01:32 sont
obsolètes ; valeurs retenues :

- release : 280 462 572 octets, SHA-256
  `0460eb1783f5b07dd2aea710184153907b564d81d2b9043d7ea55b8b82c27f3f` ;
- debug : 291 520 981 octets, SHA-256
  `24a2aa8eabfb8e5e4e42c62ca7f17ccad99573ee0ab8944b2782fe885d732add` ;
- `versionCode=26331033` (contre 26331032 précédemment) ;
- signature release inchangée :
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`.

`check_apk.py` vert sur les deux APK. Contrôle direct de `app.imy` : présence
de P155/P156/P157/P159 et de `0.0.81`, absence de `Tester la recherche`,
`@@ONGLETS@@`, `0.0.80_beta`, `search?q=test` et de la barre d'onglets de
premier niveau ; `embedded-searxng` présent dans les chunks frontend. Les huit
routes `/fm` sont rendues sans `NameError` par `test_p159.py`.

## 2026-11-27 06:36 UTC — R163 : surlignement Paramètres aligné sur la page

Signalement utilisateur : « la selection se searxng pass sur un surlignement
de openwebui mais avec le bonne page ». La page SearXNG s'affichait bien, mais
la liste « Paramètres » de la sidebar surlignait *Open WebUI*. Cause : le GET
`/?folder=settings&tab=searxng` construisait sa réponse avec
`_fm_page(page, 'Paramètres', folder='settings', src=src)` sans transmettre
`tab` ; `_fm_page()` recevait donc sa valeur par défaut `owui` et `_fm_side()`
calculait l'état actif sur cette valeur. La branche de rendu, elle, lisait bien
le `tab` de la requête — d'où la page correcte avec le mauvais surlignement.

Correctif : `tab=tab` transmis à `_fm_page()`. `test_p159.py` vérifie désormais
la classe `on` des deux entrées sur trois vues (SearXNG service, SearXNG Moteur,
Open WebUI). `check_apk.py` exige le marqueur `R163 : surlignement` dans
`android_fm.pyc` pour garantir que le patch n'est pas perdu à la reconstruction.
Premier essai : CI `#45953423678` échouée sur le garde-fou R162 : le nouveau
docstring contenait le libellé interdit « Tester la recherche », or les
docstrings sont compilés dans le `.pyc`. Reformulé en « bouton de test SearXNG
retiré » (le commentaire source, lui, n'est pas compilé). Aucun contrôle n'est
affaibli. Version conservée à `0.0.81` ; tag stable recréé (détail après la
CI).

### Livraison — 2026-11-27 07:00 UTC (remplace la livraison 06:30)

Tag `v0.0.81` recréé sur `d15d3c7` ; CI `#45954723631` **verte**, release
stable `prerelease=false`, `Latest = v0.0.81`, publiée le
`2026-11-27T07:00:08Z`. Les hashes précédents sont obsolètes ; valeurs retenues :

- release : 280 465 940 octets, SHA-256
  `bb3a6cccd51b9aece4610929ce40bcb286671295251cd96b7d94b37a257d7f6e` ;
- debug : 291 511 241 octets, SHA-256
  `afb5d99d8faec10bf3f4681a1d5a537d1517108410929635e68093d02105af98` ;
- `versionCode=26331035` ;
- signature release inchangée :
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`.

`check_apk.py` vert sur les deux APK. Contrôle de `app.imy` : marqueur R163
présent (surlignement corrigé dans le bytecode livré), version `0.0.81`,
P155/P157/P159 présents ; `Tester la recherche`, `@@ONGLETS@@`,
`0.0.80_beta`, `search?q=test` et la barre d'onglets supprimée absents.
`embedded-searxng` présent dans les chunks frontend. `test_p159.py` vérifie la
classe active sur trois vues.

## 2026-11-27 07:05 UTC — R164 : alignement de version amont et réduction des patchs

Demande : « analyse afin de pouvoir être conforme en terme de version des sous
modules avec openwebui d'origin … réduire les patch liée au différence de
version et de ne pas diverger en version ». Deux analyses en lecture seule ont
été menées (classification des patchs ; état amont et contraintes Chaquopy).

Constat : le submodule est déjà sur le dernier tag amont, `v0.13.5`
(`926f826ea`) — vérifié par `git ls-remote --tags` et `ls-remote HEAD` : aucun
tag plus récent et `HEAD` distant = commit du submodule. Il n'y a donc **aucune
divergence de version amont** ; seules les dépendances épinglées pour Android
et les patchs créent un écart. Aucun patch n'était devenu redondant avec
l'amont (`patch --forward` : 0 « déjà » lors de la montée P152).

Classification des 48 patchs : 32 de fonctionnalité Android (A), 4 de
compatibilité aiohttp (B1 : 20 partiel, 31, 36, 38), 8 de contrainte
plateforme (B2), 1 donnée dupliquée (D : changelog) et 3 changements de mode
de fichier seuls (D′ : 10, 11, 22 — `old mode 100755` / `new mode 100644`,
sans contenu). Aucun patch de classe C.

Méthodes évaluées : M0 correction des références `v0.13.4` périmées ; M1
suppression des 3 patchs D′ ; M2 remplacement du patch changelog (7 170
lignes) par une copie depuis le submodule ; M3 recompilation d'aiohttp ≥ 3.11
pour supprimer 3 patchs B1 ; M4 montée amont (aucune version disponible).
M3 est écarté pour l'instant : l'index Chaquopy plafonne aiohttp à 3.10.10,
aiohttp ≥ 3.11 exige des extensions Cython et de nouvelles dépendances natives
(`aiohappyeyeballs`, `propcache`, `multidict`, `yarl`, `frozenlist`) à
cross-compiler, avec risque de réintroduire P154. Alignier `asyncssh`, `redis`
ou `cryptography` sur l'amont ne supprime aucun patch et casse les plafonds
Android : écart structurel, non erreur de version.

L'utilisateur a retenu **M0 + M1 + M2** : références corrigées, 4 patchs
supprimés (48 → 44) et changelog copié depuis `vendor/open-webui/CHANGELOG.md`
lors de la reconstruction. La question complémentaire sur aiohttp a conduit à
chiffrer la dette restante — 3 patchs complets (`31`, `36`, `38`) et 1 hunk de
`20`, soit un gain maximal de 3 patchs + 1 hunk — et à documenter les risques
de rebasing. L'utilisateur a choisi de livrer sans ajouter le garde-fou de
détection ni tenter la recompilation ; aucun patch aiohttp n'a été retiré.

### Livraison — 2026-11-27 21:49 UTC

Tag `v0.0.81` recréé sur `3a80fcc` ; CI `#46071915201` **verte**, release
stable `prerelease=false`, `Latest = v0.0.81`, publiée le
`2026-11-27T21:49:18Z`. La CI rapporte *44 appliqués, 0 déjà, 0 échec* et
`versionCode=26331036`. Les hashes précédents sont obsolètes ; valeurs retenues :

- release : 280 473 736 octets, SHA-256
  `4603651db518784552b21dc58734cdca4cf2667d72b76596a421826a79a49886` ;
- debug : 291 521 605 octets, SHA-256
  `bc09ca0a56956476c33fbb5a31e98a6491748f17b53b621bfb68d2109782dd7b` ;
- signature release inchangée :
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`.

`check_apk.py` vert sur les deux APK. Le corps de release annonce désormais
`Open WebUI v0.13.5` (repli `describe --tags` corrigé). Contrôle direct des APK :
marqueurs R163, P155, P157, P159 et `0.0.81` présents dans `android_fm.pyc` ;
`Tester la recherche`, `@@ONGLETS@@`, `0.0.80_beta`, `search?q=test` et la
barre d'onglets supprimée absents ; `## [0.13.5]` présent dans le changelog
embarqué (1 754 301 octets, copié depuis l'amont) ; `embedded-searxng` présent
dans les chunks frontend.

Le compte rendu de livraison est commité à part, sans toucher au tag.

## R165 — montée aiohttp 3.14.5, retrait des patchs de compatibilité et prerelease `v0.0.82_beta` — 2026-11-27 22:22 UTC

À la demande de l'utilisateur, une tentative de recompilation a été menée dans
`/tmp/opencode/aiohttp-rebuild`, sans toucher au dépôt. Cible : *aiohttp 3.14.5*,
version exacte de `requirements-slim.txt` au tag `v0.13.5`, contre le plafond
`aiohttp==3.10.10` imposé par l'index Chaquopy. Chaîne employée : venv Python
3.13 isolé, Cython 3.1.4 (`frozenlist`) puis 3.3.0 (`yarl`, `propcache`), sources
C pré-générées pour `aiohttp` et `multidict`, wrapper NDK
`tools/ndk-cc/aarch64-linux-android24-clang` (API 24), en-têtes et
`libpython3.13.so` du prefix PyO3. Résultat : cinq wheels natifs (`aiohttp`,
`multidict`, `yarl`, `frozenlist`, `propcache`) et quatre wheels purs
(`aiohappyeyeballs`, `aiosignal`, `attrs`, `idna`). Résolution hors ligne
`pip --platform android_24_arm64_v8a --python-version 3.13` des neuf paquets,
`readelf -h` = AArch64, `readelf -d` = `libpython3.13.so` + bionic, aucune
chaîne `GLIBC`. Limite : pas d'exécution sur appareil.

L'utilisateur a ensuite demandé de *sauvegarder la méthode et les résultats dans
l'arbre du projet*, puis d'intégrer et livrer sous **`v0.0.82_beta`** en
rappelant de retirer les patchs liés au non-montage des paquets. Sont donc
versionnés : `scripts/build-aiohttp-wheels.sh` (méthode idempotente, tous les
chemins dans le projet), `docs/aiohttp-android.typ` + PDF (procédure, neuf
empreintes SHA-256, vérifications, limites) et les 9 wheels dans `wheels/`.

Intégration appliquée :

- `requirements-min.txt` : `aiohttp==3.14.5`, `multidict==7.2.1`,
  `yarl==1.25.1`, `frozenlist==1.8.0`, `propcache==0.5.4`,
  `aiohappyeyeballs==2.7.1`, `attrs==26.1.0`, `idna==3.20` ; plus de pin
  `[PIN-REPO]` 3.10.10 ;
- suppression de `31-utils__oauth.py.patch`, `36-utils__aws.py.patch` et
  `38-compat-aiohttp-middlewares.patch` ; retrait du hunk P148 de
  `20-routers__auths.py.patch`, régénéré par `diff -u` depuis la source amont
  (la première réécriture manuelle avait produit un hunk invalide, détecté par
  `apply_patches.sh` puis corrigé) ; **44 → 41 patchs** ;
- `check_apk.py` : au lieu d'exiger le marqueur P154, exiger les `dist-info`
  `aiohttp-3.14.5`, `multidict-7.2.1`, `yarl-1.25.1`, `frozenlist-1.8.0`,
  `propcache-0.5.4`, `aiohappyeyeballs-2.7.1` et l'absence de
  `client_session_kwargs` dans `utils/aws.pyc` ; module `aiohttp` et ses
  dépendances ajoutés à `MODULES_PIP` ; garde-fou de version durci à
  `0.0.82_beta` présent / `0.0.81` absent ;
- `scripts/test_p154.py` réécrit (pins, wheels, retrait des patchs, code amont
  restauré, version) et `scripts/test_p159.py` aligné sur `0.0.82_beta` ;
- version d'application : `versionName '0.0.82_beta'` dans `app/build.gradle`,
  `_FM_VERSION` et trace P101 à `0.0.82_beta` dans `02-android_fm.py.patch` ;
- documentation : `docs/maintenance.typ` (chapitre R165, états corrigés),
  `docs/environnement.typ` (13 wheels natifs + 4 purs, submodule v0.13.5),
  `README.md` ; trois PDF recompilés sans avertissement.

Reconstruction : *32 appliqués, 9 déjà, 0 échec* (41 patchs). Tests verts :
`compileall`, `test_p124`, `test_p126`, `test_p151`, `test_p153`, `test_p154`,
`test_p155`, `test_p158`, `test_p159`, `bash -n scripts/*.sh`. Le venv hôte
`.venv313` a été aligné sur aiohttp 3.14.5 pour que `test_p153` puisse importer
l'annotation amont `aiohttp.ClientHandlerType` (le Python hôte ne charge pas les
extensions Android). Voir la livraison finale ci-dessous.

### Livraison — à compléter

### Correctif CI — R165-bis — 2026-11-27 22:38 UTC

CI `#46076329015` échoue à `:app:installDebugPythonRequirements` :
`ValueError: invalid literal for int() with base 10: ''` sur
`yarl-1.25.1.dist-info`. Reproduction locale avec le pip de Chaquopy : les
wheels cross-buildés renomment les extensions de `cpython-313-aarch64-linux-gnu.so`
vers `cpython-313-aarch64-linux-android.so` mais conservent l'ancien chemin dans
leur `RECORD`. Pip ajoute alors une ligne vide (hash et taille) pour le vrai
`.so`, et `pip_install.py` appelle `int('')` sur cette taille.

Correctif : `scripts/normalize-aiohttp-wheel.py` régénère intégralement le
`RECORD` (empreinte et taille de chaque entrée du zip) et est appelé par
`build-aiohttp-wheels.sh` à l'étape de normalisation. Les 13 wheels Android
versionnés sont renormalisés ; les cinq empreintes du rapport
`docs/aiohttp-android.typ` sont mises à jour. `test_p154.py` vérifie désormais
que chaque `.so` figure dans le `RECORD` et qu'aucune taille n'est vide. Après
correction, une installation pip locale (`--no-compile --platform
android_24_arm64_v8a`) ne produit aucune ligne vide hors le `RECORD` lui-même.
Le tag `v0.0.82_beta` sera recréé sur le commit correctif (aucune release
n'avait été publiée). Voir la livraison finale ci-dessous.

### Correctif garde-fou — R165-ter — 2026-11-27 22:47 UTC

CI `#46077668862` : build APK vert, mais `check_apk.py` signale 12 erreurs
`aiohttp-3.14.5.dist-info/ absent (montée aiohttp R165 perdue)` dans `app.imy`.
Erreur de placement du contrôle, pas de l'APK : Chaquopy range les `dist-info`
des requirements dans `requirements-common.imy` (vérifié sur l'APK locale
v0.0.78 : `aiohttp-3.10.10.dist-info/`, `multidict-6.1.0.dist-info/`…). Le
contrôle des six versions reconstruites est déplacé dans la branche
`requirements-common`, tandis que l'absence de `client_session_kwargs` dans
`utils/aws.pyc` reste exigée dans `app.imy`. Aucun contrôle n'est supprimé ni
affaibli. Tag `v0.0.82_beta` à recréer une nouvelle fois.

### Livraison — 2026-11-27 22:52 UTC

Tag `v0.0.82_beta` recréé trois fois sur `216898f5` (commits `a6e3e51`,
`878ddc6`, `216898f`) conformément à la procédure : `gh release delete
--cleanup-tag`, `git tag -d`, `git push origin :refs/tags/…`, `git tag -a`,
`git push origin <tag>` — jamais `git push --tags`. CI `#46078600186` **verte**
(build, vérification APK, upload d'artefacts, corps de release et publication).
Release **`v0.0.82_beta` = prerelease** publiée le `2026-11-27T22:52:22Z` ;
`v0.0.81` reste la release stable `Latest` (publiée le
`2026-11-27T21:49:18Z`, inchangée). `versionCode=26331038`.

APK vérifiées depuis les assets publiés avec `check_apk.py` (`GITHUB_REF` forcé
au tag) : **OK, chaîne APK conforme** pour les deux fichiers.

- release : 280 944 984 octets, SHA-256
  `3a897e1390dd461c0f1ea9dd1e85b0cf9eb360c28a5ca1b3ab00dcfa79e37e6f` ;
- debug : 291 996 633 octets, SHA-256
  `99d4924a4be72aab418521570e860538f2035e86946b0fb4a60c2add8a78f0eb`.

Contrôles complémentaires sur les deux APK : `apksigner verify --print-certs`
→ `CN=OpenWebUI Android, O=FredSources`, empreinte SHA-256
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée) ; `requirements-common.imy` contient bien les six `dist-info`
`aiohttp-3.14.5`, `multidict-7.2.1`, `yarl-1.25.1`, `frozenlist-1.8.0`,
`propcache-0.5.4`, `aiohappyeyeballs-2.7.1` ; `android_fm.pyc` porte
`0.0.82_beta` sans `0.0.81` ; `aws.pyc` ne contient plus
`client_session_kwargs`. Aucun processus de test résiduel (port 8090
uniquement, jamais 8080). `vendor/open-webui` reste figé sur `v0.13.5`
(`926f826ea`).

### Intégration Open Terminal — P160/P161/P162/P163 — 2026-11-27 23:54 UTC

Demande : intégrer Open Terminal « à la façon de SearXNG », avec un mini-Debian
embarqué sous proot, un vrai émulateur xterm.js dans `/fm`, et deux actions de
réinitialisation distinctes. Décisions appliquées sans rouvrir le périmètre
R164 (M0+M1+M2) : aucun embedding local, LLM distant, `LocalVectorDB` locale.

- *Sources figées* : `vendor/open-terminal` sur `v0.18.8`
  (`1413e9be11677266a400744480dc2e8c0de69916`, MIT) et `vendor/proot-distro`
  sur `v5.10.3` (`737306f53fc86213db0ce0ac3e76aa3fda8dcb90`, GPL-3.0-only),
  ajoutés comme submodules ; `vendor/open-webui` reste à `926f826ea` (v0.13.5).
  `proot-distro` n'est utilisé que comme orchestrateur Python : le binaire
  `proot` et deux bibliothèques bionic sont embarqués dans `assets/minidebian`.
- *P161* — compatibilité Chaquopy : import `grp` et `pwd` optionnels dans
  `helpers/rootfs.py`, `watchfiles` optionnel dans `utils/events.py` (le
  service WebSocket n'est pas utilisé), repli de version `0.18.8` quand le
  `dist-info` d'Open Terminal n'existe pas dans l'APK. Aucun faux module
  global `grp.py` n'est créé.
- *P160* — service local : `android_main.py` génère une clé API privée dans
  `data/open-terminal-api.key` (mode 0600), force l'entrée
  `machines.connections` `embedded-open-terminal` vers `127.0.0.1:8889`,
  désactive browser/desktop/agents/notebooks, installe le rootfs trixie dans
  `data/proot-distro/containers/minidebian/rootfs`, puis lance uvicorn en
  thread daemon avec `ws="none"` après la disponibilité d'Open WebUI. Les
  commandes et le shell passent par `proot -0 -r <rootfs> -b /dev -b /proc
  -b /sys -b <work>:/root/work -w /root/work /bin/bash` : **jamais** `-R`/`-S`,
  qui lieraient `$HOME` et exposeraient la base et les secrets à l'intérieur
  du conteneur. `MainActivity.prepareMiniDebian()` extrait les assets une fois
  par version et restaure le bit exécutable de `proot`.
- *P162* — `/fm` gagne « Open Terminal → Service » et « Shell root » dans la
  sidebar Paramètres, chacun avec point vert `#22c55e` / rouge `#ef4444`.
  Le shell est un *vrai* xterm.js 6.0.0 (`@xterm/addon-fit` 0.11.0 et
  `@xterm/addon-web-links` 0.12.0, versions et SHA-256 dans
  `static/xterm/manifest.json`). Les entrées/sorties passent par le relais HTTP
  local `/fm/ot/{session,output,input,resize}` : le navigateur ne voit jamais
  la clé API (ajoutée côté serveur dans l'en-tête `Authorization: Bearer`).
  Un WebSocket navigateur est impossible ici (en-têtes `x-user-id` /
  `x-session-id` et token de premier message) ; il est donc écarté.
- *P163* — deux resets distincts : marqueur `data/open-terminal-reset-requested`
  avec contenu `environment` (clé, rootfs, log et connexion recréés,
  `/root/work` conservé) ou `wipe-work` (plus suppression de `data/work`),
  consommés avant le démarrage des services puis redémarrage via
  `AndroidSystem.restartApp()`. Le marqueur `minidebian.version` n'est pas
  touché : les assets ne changent pas, seul le conteneur est reconstruit.

Le numéro de version passe en `v0.0.82_ot_beta` (prerelease) dans
`build.gradle`, `/fm` et les tests/contrôles APK. `v0.0.82_beta` reste publiée
inchangée et `v0.0.81` reste la release stable `Latest`. Les tests
`test_p160.py`, `test_p161.py`, `test_p162.py` et `test_p163.py` sont ajoutés ; `check_apk.py`
exige désormais les assets mini-Debian, les modules `open_terminal` /
`proot_distro`, les fichiers xterm et l'absence de clé dans le HTML.
*Phase matérielle encore à valider* : exécution de `proot` depuis les assets
d'une build release, autorisation `ptrace` et `pty.openpty()` sur l'appareil.
Sans `ptrace`, repli annoncé : commandes sans PTY, pas de shell interactif.

### Finalisation intégration Open Terminal — 2026-11-28 00:15 UTC

Rootfs livré et vérifié : `minidebian/rootfs.tar.xz`, 30 885 448 octets,
SHA-256 `e64977f8981f2e0be70661abe6af3204480aaa5a968c6c57e79597024b3d92b5`,
Debian 13.7 trixie arm64, glibc 2.41, instantané Debian figé au
`20261027T000000Z`, 105 paquets dont `git 2.47.3` et `apt 3.0.3`. Le manifest
consigne les empreintes de `proot` (`bc3e5416…`), de `libtalloc.so.2`
(`742b438c…`) et de `libandroid-shmem.so` (`84475798…`). Vérification locale
`proot -r <rootfs> /bin/bash -lc …` réussie (root, git et apt présents). La
limite de 100 Mo par fichier imposée par GitHub est respectée.

Deux corrections apportées à l'interface `/fm` : les boutons de reset appellent
désormais `fetch('/fm/ot/reset')` puis `AndroidSystem.restartApp()` (le redémarrage
n'était auparavant pas déclenché), et `FitAddon.onResize` relaisse la taille du
PTY vers `/fm/ot/resize`. Le test `test_p161.py` est ajouté pour les replis
Chaquopy. `test_p160.py`, `test_p161.py`, `test_p162.py`, `test_p163.py` et
`test_p154.py` / `test_p159.py` passent ; rejeu de `apply_patches.sh` :
38 appliqués, 9 déjà, 0 échec. Aucun résidu sur le port 8090.

### Livraison — 2026-11-28 00:18 UTC

Tag `v0.0.82_ot_beta` créé sur `5add4a8` et poussé une seule fois (aucune
release préexistante à supprimer). CI `46086101046` *verte* : sources patchées,
frontend compilé, versionCode, build APK debug + release, `check_apk.py`,
chaîne APK et release GitHub tous validés.

Release `v0.0.82_ot_beta` : **prerelease** (`prerelease: true`), publiée le
`2026-11-28T00:14:43Z`. `v0.0.81` reste la release stable `Latest`
(`prerelease: false`, publiée le `2026-11-27T21:49:18Z`) et `v0.0.82_beta`
reste inchangée (`prerelease: true`, publiée le `2026-11-27T22:52:22Z`).

APK vérifiées après téléchargement :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 126 435` octets,
  SHA-256 `2ac804b08e0604e5787772810714cd9045ebfe8e225c2f5f07845f7867822165`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 181 948` octets,
  SHA-256 `6fe2116acf3c6946025ed33eca4ea99bcb64af5f09d14401f2ddf132ec116780`.

`scripts/check_apk.py` valide les deux APK sans erreur : assets
`minidebian/*`, modules `open_terminal` / `proot_distro`, xterm.js, clé absente
du HTML, chaîne de signature et versions embarquées. La phase matérielle
(`proot` depuis les assets, `ptrace`, PTY interactif) reste à confirmer sur un
appareil ; le repli sans PTY est documenté dans `docs/minidebian-android.typ`.

## P164 — Shell root inopérant sur appareil — 2026-11-28 01:25 UTC

Rétroaction utilisateur sur la prerelease `v0.0.82_ot_beta` :
`Uncaught SyntaxError: Unexpected token '.'` puis
`Uncaught TypeError: FitAddon is not a constructor` à la ligne 184 de
`/fm?folder=settings&tab=ot_shell` et `ot_service`, aucun shell ni ligne de
commande, et `Démarrer` / `Arrêter` / `Redémarrer` sans effet.

Trois causes distinctes sont corrigées :

- **relais de reset** — un `;` avant `.catch` (`...});.catch(...)`) faisait
  rejeter tout le bloc `<script>` par le moteur JavaScript, y compris les
  gestionnaires de l'onglet *Service*. La chaîne est devenue
  `.then(function(){...}).catch(function(){...})` ;
- **addons xterm 6** — les bundles UMD exposent `window.FitAddon.FitAddon` et
  `window.WebLinksAddon.WebLinksAddon` (espace de noms), pas le constructeur
  directement. La fonction `ctor(o,n)` accepte les deux formes et `fitAddon.fit()` remplace `term.fit()`, qui n'existe pas sur `Terminal` ;
- **redémarrage du service** — `_ot_server = None` puis relance immédiate
  d'uvicorn avant la libération du port `8889` provoquait
  `address already in use` : le service restait arrêté. `service_control()`
  attend désormais la fin effective du serveur (5 s maximum) avant de relancer
  et refuse une seconde instance quand le service est déjà actif.

À la demande utilisateur, le **Shell root est une iframe autonome**
`/fm/ot/terminal`, exactement comme le « Moteur de recherche » de SearXNG :
l'onglet `/fm` ne contient que l'iframe (classe `sxframe`) et tout xterm.js vit
dans une page isolée. Les boutons de pilotage du service restent exclusivement
dans l'onglet *Service*.

`test_p164.py` (nouveau) soumet les blocs JavaScript à `node --check`, valide
la chaîne `.then().catch()`, la résolution UMD réelle dans un VM Node sur les
fichiers livrés et la répartition des boutons ; `test_p162.py` couvre l'iframe
et la route dédiée, `test_p163.py` le restart après libération du port.
`check_apk.py` exige les marqueurs P164 dans `android_fm.pyc` (docstring,
iframe, `ctor`) et interdit le retour des constructeurs globaux et du `;` avant
`.catch`. Les 13 tests passent ; rejeu de `apply_patches.sh` : 38 appliqués,
9 déjà, 0 échec.

### Livraison — 2026-11-28 00:53 UTC (remplace la livraison 00:18 UTC)

Tag `v0.0.82_ot_beta` supprimé puis recréé sur `45661ba` : ancienne release et
tag effacés avec `gh release delete --yes --cleanup-tag`, puis `git tag -a` et
`git push origin v0.0.82_ot_beta` (jamais `git push --tags`). CI `46089763471` :
*verte* — patchs, frontend, versionCode, APK debug + release, `check_apk.py`,
chaîne APK et publication GitHub validés.

Release republiée en **prerelease** le `2026-11-28T00:53:23Z`. `v0.0.81` reste
la release stable `Latest` et `v0.0.82_beta` demeure inchangée
(`2026-11-27T22:52:22Z`).

APK vérifiées après téléchargement :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 123 207` octets,
  SHA-256 `cd4345ff69f40ac38a831622c9650b8f78c88ad4225a3cc68570ce22020d5faf`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 184 756` octets,
  SHA-256 `4add69debd7a43c3a93a02f2645d3e52c5219ed842483206ff1af10d3eb2b3d3`.

`scripts/check_apk.py` valide les deux APK, y compris les marqueurs P164. La
validation matérielle (`proot`, `ptrace`, PTY interactif) reste à confirmer sur
l'appareil ; le repli sans PTY est documenté dans `docs/minidebian-android.typ`.

## P165 — Shell root ne démarre pas / entrée sidebar — 2026-11-28 02:20 UTC

Rétroaction utilisateur sur la build `45661ba` : « shell root ne doit pas
apparaître dans la sidebar sous Paramètres » puis « le shell root ne démarre
pas ». Les logs `P104 disconnect sid=… reason=transport close` rapportés dans
`serveur.log` sont des fermetures de WebSocket Open WebUI lors des rechargements
de `/fm` ; le Shell root utilise le relais HTTP et n'est pas concerné.

Deux corrections :

- **sidebar** — l'entrée `/fm?folder=settings&tab=ot_shell` (« Shell root ») est
  retirée de la liste *Paramètres*. L'accès passe uniquement par l'entrée
  *Open Terminal* puis son sous-onglet *Shell root*, comme pour SearXNG ;
- **démarrage à la demande** — l'iframe charge immédiatement (plus de
  `loading="lazy"`). La route `/fm/ot/session` détecte l'absence d'identifiant
  de session (service arrêté au boot ou depuis *Service*, HTTP 503, erreur de
  connexion), appelle `service_control('open_terminal', 'run')` puis réessaie
  pendant 5 secondes. Aucun bouton de pilotage n'est réintroduit dans le
  Shell root ; l'iframe affiche « service arrêté — démarrez-le dans l'onglet
  Service » si le relais reste indisponible.

`scripts/test_p165.py` (nouveau) valide le démarrage à la demande sur un serveur
local isolé, y compris l'absence de relance quand le service est déjà actif.
`test_p164.py` vérifie la disparition de l'entrée sidebar, le chargement
immédiat de l'iframe et le message d'état. `check_apk.py` exige le marqueur
P165 dans `android_fm.pyc`.

*Livraison remplacée par la republication P166 (le tag P165 a été supprimé).*

## P166 — Plus de PTY disponible dès l'ouverture — 2026-11-28 01:35 UTC

L'utilisateur rapporte successivement « MachineRequestError: Out of PTY devices
— too many active terminals or processes » puis « dès le démarrage j'ai cette
erreur ». La cause est confirmée dans `open_terminal/main.py` : avec P165, la
première ouverture de l'iframe appelle `POST /api/terminals`, qui échoue sur
`pty.openpty()` ; la route `/fm/ot/session` interprète la réponse HTTP 503 comme
un service arrêté, relance uvicorn vingt fois et réessaie — sans jamais obtenir de
session. Les avertissements `P104 disconnect … reason=transport close` restent
sans lien avec ce chemin.

Quatre corrections :

- **une seule session** — `OPEN_TERMINAL_MAX_SESSIONS=1` dans `android_main.py` :
  chaque ouverture consommait un PTY et les rechargements de l'iframe les
  accumulaient ;
- **réutilisation** — `/fm/ot/session` sonde d'abord
  `GET /api/terminals/user/output` ; si un shell vivant existe, il est réutilisé
  et aucun nouveau PTY n'est demandé. Le démarrage à la demande de P165 reste
  actif quand le relais est réellement indisponible ;
- **repli sans PTY** — quand `pty.openpty()` lève `OSError`, Open Terminal crée
  un shell bash sous proot avec des tubes (`backend=pipe`) au lieu de répondre
  503. La saisie est rejouée dans le tampon (pas d'echo noyau sans PTY), la
  sortie est lue depuis le tube, le `resize` devient un no-op journalisé et le
  nettoyage de session termine le groupe de processus ;
- **diagnostic** — les lignes `P166` journalisent l'échec de `openpty`, la
  présence de `/dev/ptmx` et de `/dev/pts`, le nombre de sessions, la limite,
  les chemins proot/rootfs/work, puis la création PTY ou pipe. Elles arrivent
  dans `/fm → Journaux → serveur.log` quand « Logs fichier » est activé ;
  l'iframe indique « shell sans PTY — détails dans Journaux ».
  Un contrôle `check_apk.py` exige désormais `P166` dans `open_terminal/main.pyc`
  et `android_fm.pyc`, et `OPEN_TERMINAL_MAX_SESSIONS` dans `android_main.pyc` :
  justification — sans ces marqueurs, une APK pourrait embarquer l'ancien code
  PTY-only alors que les patchs sont présents dans le dépôt (piège déjà rencontré
  aux P164/P165). Aucun contrôle existant n'est assoupli.

`scripts/test_p166.py` (nouveau) simule un appareil sans PTY, vérifie l'ouverture
en `backend=pipe`, l'exécution de `echo P166_SHELL_OK` dans le mini-Debian via
proot et le refus d'une seconde session (HTTP 429). `test_p165.py` vérifie que le
shell existant est réutilisé sans ouvrir de PTY supplémentaire. Les 15 tests
`test_p124.py` à `test_p166.py` passent ; `apply_patches.sh --check` indique
47 patchs déjà appliqués et 0 échec. Aucun port de test ni processus résiduel.

**Complément du 2026-11-28 01:40 UTC** — le repli `pipe` devait propager
`LD_LIBRARY_PATH` depuis `OPENWEBUI_ANDROID_PROOT_LIB`, exactement comme le
chemin PTY (patch 02). Sans ce réglage, le shell fonctionnait sur un hôte Linux
mais le binaire `proot` embarqué ne trouvait pas ses bibliothèques bionic sur
l'appareil. `test_p166.py` capture désormais l'environnement transmis à
`Popen` et exige cette variable ; le patch `05-android-pipe-shell.patch` et le
journalisateur ont été régénérés en conséquence. Le run CI `46093880424`, lancé
avant ce complément, a été annulé.

**Livraison — 2026-11-28 01:47 UTC**

Le tag `v0.0.82_ot_beta` est supprimé puis recréé sur le commit `c8a59cd` ; le
run CI `46094209740` est *vert* en 6 min 17 s (le run `46093880424`, lancé avant
le complément `LD_LIBRARY_PATH`, a été annulé). La release est republiée en
**prerelease** le `2026-11-28T01:45:43Z`. `v0.0.81` reste la release stable
`Latest` et `v0.0.82_beta` demeure inchangée (`2026-11-27T22:52:22Z`).

APK vérifiées après téléchargement :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 151 611` octets,
  SHA-256 `7ec012eab2ae5ac90d6800a73a88c676c5afa51bf705dfcfe3cc202995929877`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 216 008` octets,
  SHA-256 `4f7744cb1543498880c491b1157e395aef4ac7139363639b03f0a171e71c14b9`,
  signature Android Debug, `Verifies` OK.

`scripts/check_apk.py` valide les deux APK, y compris les marqueurs P164/P165/P166
et la limite d'une session dans `android_main.pyc`. Les 15 tests passent,
`apply_patches.sh --check` indique 47 patchs déjà appliqués et 0 échec. La
validation matérielle du shell (proot, ptrace, bascule `backend=pipe`) reste à
confirmer sur l'appareil ; les lignes `P166` de `serveur.log` permettront de la
suivre.

**P167 — 2026-11-28 09:24 UTC — diagnostic de la panne signalée sur appareil**

L'utilisateur a fourni les lignes `serveur.log` suivantes, à `10:13:38` et
`10:13:39` : `P166 ot/session : nouvel essai = {'detail': "[Errno 13] Permission
denied: '/storage/emulated/0/Android/data/org.openwebui.android/files/minidebian/proot'"}`
puis `P166 ot/session : résultat final = …`. Cause identifiée : Android monte
`Android/data/...` en **`noexec`**. Le bit exécutable restauré par
`prepareMiniDebian()` ne suffit pas : le noyau refuse l'exécution du binaire.
Le rootfs extrait au même endroit aurait posé le même problème pour
`/bin/bash`. Second défaut : `/fm/ot/session` interprétait n'importe quelle
absence d'identifiant de session comme un service arrêté et relançait uvicorn
vingt fois de suite, masquant l'erreur applicative.

Correction retenue (suggestion de l'utilisateur : « peut-être créer un volume
comme Termux le fait ») : deux racines distinctes.

- `getExternalFilesDir()` reste le stockage utilisateur — base, configuration
  et `/root/work` — avec les deux modes de reset P163 inchangés ;
- `getFilesDir()` (mémoire interne) devient le **volume exécutable** : `proot`,
  les bibliothèques bionic, l'archive et le rootfs extrait, ainsi que l'état
  d'exécution de proot-distro (`XDG_DATA_HOME`). C'est le modèle Termux
  (`/data/data/<paquet>/files`) et ce répertoire est **effacé automatiquement
  lors de la désinstallation**, comme demandé.

`MainActivity.prepareMiniDebian()` extrait désormais dans `getFilesDir()`,
supprime l'ancienne copie externe et transmet les deux racines à
`start_server(port, files_dir, exec_dir)`. `android_main.py` migre depuis une
installation antérieure les binaires et l'archive, pose
`OPENWEBUI_ANDROID_EXEC_HOME`, ancre `XDG_DATA_HOME` sur le volume interne et
reconstruit le conteneur interne lors des resets. Le patch
`05-android-pipe-shell.patch` journalise `P167` dès qu'un `OSError` empêche le
lancement de `proot` ; le patch `06-android_fm-open-terminal.patch` ne relance
le service que sur une erreur de connexion et renvoie immédiatement un
diagnostic explicite sur un `Errno 13`.

`scripts/test_p167.py` (nouveau) vérifie les deux racines, les deux resets et
l'absence de relance sur `Permission denied`. `check_apk.py` exige désormais
`getFilesDir` dans les `classes.dex`, `OPENWEBUI_ANDROID_EXEC_HOME` dans
`android_main.pyc` et `P167` dans `open_terminal/main.pyc` et
`android_fm.pyc` : justification — sans ces marqueurs, une APK pourrait
embarquer l'ancien chemin `noexec` alors que les patchs sont présents dans le
dépôt (piège déjà rencontré aux P164/P165/P166). Aucun contrôle existant
n'est assoupli. Lors de la reconstruction, la copie du patch P166 laissée par
inadvertance dans le submodule `vendor/open-terminal` a été restaurée à
`HEAD` ; les patchs sont la source de vérité, la reconstruction donne
39 appliqués / 9 déjà / 0 échec. Publication en prerelease à effectuer après
validation complète des tests et de la CI.

**Livraison — 2026-11-28 09:47 UTC**

Le tag `v0.0.82_ot_beta` est supprimé puis recréé sur le commit `cb7b29c`
(objet tag annoté `ed7b4ca8b81f499b629560f68e780be97e4b43e3`). Le run CI
`46131420884` est *vert* en 8 min 58 s ; l'étape « Vérification de la chaîne
APK » exécute `check_apk.py` avec les nouveaux marqueurs P167. La release est
republiée en **prerelease** le `2026-11-28T09:47:11Z`. `v0.0.81` reste la
release stable `Latest` (`2026-11-27T21:49:18Z`) et `v0.0.82_beta` demeure
inchangée (`2026-11-27T22:52:22Z`).

APK vérifiées après téléchargement :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 162 371` octets,
  SHA-256 `6a56166432895fc2eb6998b8f83b46cbfe2b6cced02edb59b65ad9c66b7192f6`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 218 940` octets,
  SHA-256 `e4459ba380e83121dc39c7a7224c047cb38269fd937b118659a2e639f9e7e944`,
  signature Android Debug, `Verifies` OK.

Les 16 tests `test_p124.py` à `test_p167.py` passent (le classifier de
`/fm/ot/session` a été ajusté en cours de validation : un `503` sans champ
`status` déclenche bien la relance du service, tandis qu'un `Errno 13` remonte
immédiatement sans relance). `apply_patches.sh --check` indique 47 patchs déjà
appliqués et 0 échec. Il reste à confirmer sur l'appareil que `proot` s'exécute
depuis `getFilesDir()` et que `ptrace` est autorisé ; les lignes `P167` de
`serveur.log` permettront de suivre le diagnostic.

**P168 — 2026-11-28 10:46 UTC — `Errno 13` sur le volume interne et retour des boutons**

L'utilisateur a confirmé avoir installé la *release* P167 et a fourni le détail
du relais : `[Errno 13] Permission denied:
'/data/data/org.openwebui.android/files/minidebian/proot'`. Ce chemin est
précisément `getFilesDir()`, c'est-à-dire le volume interne équivalent au
`$PREFIX` de Termux — et non le `Android/data` externe (`noexec`) corrigé en
P167. Le diagnostic renvoyé par `/fm/ot/session` était donc **trompeur** : il
invitait à installer P167 alors que P167 était installé et que le volume était
au bon endroit. La confusion de l'utilisateur (« vous l'avez remis dans
`/data/android` ») était légitime.

Deux corrections :

1. *exécutabilité* — les assets Android ne conservent pas le bit exécutable.
   `prepareMiniDebian()` ne repositionnait ce bit que lors de l'extraction, puis
   s'arrêtait sur le marqueur de version : si le premier `chmod` avait échoué,
   aucun démarrage ultérieur ne le réparait. Le chmod est désormais réappliqué
   sur le chemin rapide (Java) et `android_proot_prefix()` vérifie
   `os.access(X_OK)` et relance `os.chmod(0o700)` avant chaque ouverture de
   shell (patch `01-android-proot-runner.patch`). Le message d'erreur P168
   journalise désormais l'errno, le mode, le résultat de `os.access` et la
   racine (`interne` / `externe(noexec)`) : si le refus persiste malgré le bit
   exécutable, la ligne `P168` de `serveur.log` dira s'il s'agit d'une politique
   SELinux ou d'un montage `/data` verrouillé, au lieu de répéter le faux
   diagnostic `noexec`.
2. *retour d'interface* — à la demande explicite de l'utilisateur, les boutons
   Démarrer / Arrêter / Redémarrer affichent immédiatement « ⏳ … en cours »
   (avant l'appel au pont Java, bloquant, via `setTimeout`), désactivent la
   barre de boutons pendant l'action, puis affichent le résultat
   réel renvoyé par `service_control` (le pont Java ne renvoie plus un « ok »
   muet). « Redémarrer l'application » affiche une confirmation avant
   l'extinction. Nouveau patch `07-android_fm-service-feedback.patch`.

`scripts/test_p168.py` (nouveau) valide les trois onglets, le JS par
`node --check`, le résultat renvoyé par le pont Java, la réparation automatique du bit
exécutable et le diagnostic distinguant les deux racines. Les 17 tests passent,
`apply_patches.sh --check` indique 48 patchs déjà appliqués et 0 échec.
`check_apk.py` exige désormais le marqueur P168 dans `android_fm.pyc` et
`open_terminal/main.pyc`, sans assouplir les contrôles P164 à P167.

**P168 — 2026-11-28 11:22 UTC — livraison de la prerelease**

Le tag `v0.0.82_ot_beta` a été supprimé puis recréé sur `2de40d4` (jamais de
`git push --tags`). Le premier run CI `46138012479` a échoué sur
`check_apk.py` : le marqueur `P167`, auparavant porté par une chaîne de journal,
avait disparu des `.pyc` quand le message était devenu `P168 …`. Le commit
`2de40d4` conserve les deux marqueurs dans la chaîne
`P167/P168 exécution refusée`, sans assouplir le garde-fou. Le second run
`46139047935` est vert en 6 min 11 s ; la release est republiée en
*prerelease* le `2026-11-28T11:21:46Z`. `v0.0.81` reste `Latest` et
`v0.0.82_beta` est inchangée (`2026-11-27T22:52:22Z`).

APK téléchargées depuis la release puis vérifiées :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 162 979` octets,
  SHA-256 `aa7c41037c1fba0b0cd8b3d75eb3c91b1dc8ef621d59cdcb7b970f0f701b1273`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 225 016` octets,
  SHA-256 `f64c7468c7397e36f171e65ade64d65341ec0ba57dd0baf558908cdb7c56c2c6`,
  signature Android Debug, `apksigner verify` OK.

Les 17 tests passent, `apply_patches.sh --check` indique 48 patchs déjà
appliqués et 0 échec, et `check_apk.py` valide les deux APK. Il reste à
confirmer sur l'appareil que le chmod P168 suffit et que `ptrace` est autorisé ;
la ligne `P167/P168` de `serveur.log` donnera errno, mode et racine si le refus
persiste.

**P169 — 2026-11-28 (UTC) — Actualiser, restauration /fm et storage mini-Debian**

À la demande explicite de l'utilisateur : « dans l'onglet moteur de recherche,
ajouter un bouton refresh pour la page. quand je redemarre, la page ne
reapparait pas. et je pense que le service ne redmarre pas. pour shell root
.service arrêté — démarrez-le dans l'onglet Service. de plus toujours pas de
storage cree pour le mini system debain. je veux un storage. »

Décisions retenues :

- le bouton `id="sx-refresh"` appelle `fmRefreshSx()` qui recharge l'iframe
  `id="sx-frame"` avec `?_=Date.now()` et un message d'état ;
- `SharedPreferences["last_fm_url"]` mémorise la dernière page `/fm` et est
  restaurée par `restartApp()`, avec purge sur changement de `versionCode` ;
- l'état des services est mesuré par `_port_actif()` (connexion TCP sur 8888
  et 8889), et `service_control("restart")` attend la libération puis
  l'ouverture effective du port ; `_ot_actif` est remis à `False` en `finally` ;
- `dataHome/minidebian/storage` est créé, exposé via
  `OPENWEBUI_ANDROID_STORAGE` et monté en `/root/storage` par un bind explicite
  dans `android_proot_prefix()`. Les deux resets gardent leur sémantique
  (`environment` garde `/root/work`, `wipe-work` le supprime) ;
- `chmodProot()` applique `android.system.Os.chmod(..., 0700)` comme
  `TermuxInstaller.java` de Termux, sur les deux chemins (marqueur présent et
  extraction) — `setExecutable(true, false)` seul laissait 0744 ;
- le refus d'exécution est journalisé directement dans `serveur.log` via
  `android_logs.journal("open_terminal", ...)`, car le logger n'a pas de
  handler fichier : marqueur `P167/P168/P169 exécution refusée` avec errno,
  mode, `X_OK` et racine interne/externe.

Validation locale : 18 tests verts (`test_p124` à `test_p169`, dont le nouveau
`scripts/test_p169.py`), `node --check` sur les blocs JavaScript rendus,
`py_compile` sur les modules modifiés, compilation Java `:app:compileDebugJavaWithJavac`
avec le JDK 21 portable (le JDK 25 système casse Gradle 8.10.2), et
`apply_patches.sh --check` à 49 patchs déjà appliqués / 0 échec. Aucun
processus ni port 8080 résiduel. La livraison (commit, tag recréé, CI, release)
est journalisée dans l'entrée suivante.

**P169 — 2026-11-28 15:02 UTC — livraison de la prerelease**

`master` est poussée sur `ab61fa8` ; le tag `v0.0.82_ot_beta` est supprimé puis
recréé sur ce commit (`90acf4e`) et poussé seul. Le premier run CI
`46156405804` a échoué à l'étape « Release GitHub » : la suppression du tag
avait laissé un brouillon orphelin (`461504946`) en plus de la release publiée
(`461632443`), et `softprops/action-gh-release` a tenté de finaliser une
release dont le `tag_name` existait déjà (`already_exists`). Les deux objets
ont été supprimés via l'API, puis `gh run rerun --failed` a terminé vert.

La release `461638077` est publiée le `2026-11-28T15:01:59Z` en *prerelease*,
`make_latest: false` : `v0.0.81` reste `Latest` et `v0.0.82_beta` est
inchangée. Les deux APK téléchargées passent `check_apk.py` et `apksigner
verify` :

- `OpenWebUI_Android-0.0.82_ot_beta-release.apk` — `313 174 671` octets,
  SHA-256 `ae656529d051156e0827f8af590272d88a7c882f8eb099c0ee939bef9328a746`,
  signature `CN=OpenWebUI Android, O=FredSources`, empreinte
  `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4` ;
- `OpenWebUI_Android-0.0.82_ot_beta-debug.apk` — `324 228 184` octets,
  SHA-256 `a1ca2c1ec075fe2f46d1cc8cd43e7c617d169a9bf2792dff67d5dee78ab69254`,
  signature Android Debug.

Les 18 tests passent, `apply_patches.sh --check` indique 49 patchs déjà
appliqués et 0 échec. Il reste à confirmer sur appareil : le bouton Actualiser,
la restauration de la page `/fm`, l'état réel du service et la présence de
`Android/data/org.openwebui.android/files/minidebian/storage` monté dans
`/root/storage`. Si le shell échoue encore, la ligne
`P167/P168/P169 exécution refusée` de `serveur.log` précisera errno, mode,
`X_OK` et racine.

**P170 — 2026-11-28 (UTC) — publication idempotente des tags recréés**

Demande : « fait en sorte de ne plus avoir ce message sur le build git error
finalizing release: HttpError: Validation Failed: ... already_exists ... Too
many retries ». Cause identifiée dans le run `46156405804` : la suppression du
tag `v0.0.82_ot_beta` avait transformé la release publiée en brouillon
`untagged-bf31e5d751dcbf2f7799` ; la recréation du tag a fait apparaître un
second objet release, et `softprops/action-gh-release@v2` a tenté de finaliser
le brouillon avec un `tag_name` déjà utilisé.

Correctif dans `.github/workflows/build-apk-submodule.yml` : une étape
« Nettoyage des releases fantômes (tags recréés) », exécutée avant la
publication, supprime via l'API GitHub la release portant le tag courant et
les brouillons `untagged-*` dont les assets portent le même tag. Ajout de
`overwrite_files: true` sur l'action de release. Les expressions `prerelease`
et `make_latest` restent inchangées : `_beta` n'est jamais `Latest`.
`scripts/test_p170.py` valide la structure du workflow et rejoue le nettoyage
sur quatre releases factices : seules la release du tag et la doublon sont
supprimées, pas `v0.0.81` ni un brouillon sans rapport.

**P171/P172 — 2026-11-28 (UTC) — exécutabilité Android 10+, storage visible, 8889 au boot**

L'utilisateur a fourni la ligne décisive de `serveur.log` :
`P167/P168/P169 exécution refusée : .../minidebian/proot (errno=13, mode=0o700, X_OK=True, racine=interne)`.
Le bit exécutable était donc correct : le refus venait de la politique W^X/SELinux
d'Android 10+, qui interdit à une application ciblant SDK 29+ d'exécuter un
fichier dans son répertoire de données inscriptible. Comme Termux (wiki « Termux
and Android 10 »), `app/build.gradle` cible désormais `targetSdk 28` ; le
`chmod 0700` P169 reste nécessaire mais n'était pas suffisant. Le storage de
données n'est pas une solution à l'`execve` : il reste séparé du volume
exécutable interne.

À la demande de l'utilisateur (« dans termux ou acode j'ai un nouveau storage
dans mon navigateur de fichier »), `ensureMiniDebianStorage()` crée maintenant
`/storage/emulated/0/minidebian` à la racine du stockage partagé, visible dans
le navigateur, et y écrit `LISEZ-MOI.txt`. Son chemin est transmis au Python par
`minidebian-storage.path` (placé hors du dossier `minidebian/` purgé à chaque
montée de version) et monté dans le conteneur en `/root/storage` ; le repli
`dataHome/minidebian/storage` est conservé si le stockage partagé n'est pas
accessible. Le manifest conserve `WRITE_EXTERNAL_STORAGE` pour ce dossier
legacy.

Le second problème du log — `Initialized 0 tool server(s)` et
`Connect call failed ('127.0.0.1', 8889)` au démarrage — venait de l'ordre de
démarrage : Open WebUI préchargeait les specs de `machines.connections` avant
que le thread de warm-up ne lance Open Terminal. `_start_open_terminal()` est
désormais appelé avant l'import de `open_webui.main` ; le warm-up a été
supprimé, SearXNG restant démarré après Open WebUI. `scripts/test_p171.py`
valide le SDK, le storage visible et l'ordre de démarrage.

**P173 — 2026-11-28 (UTC) — storage exposé via SAF, pas via un dossier public**

L'utilisateur a précisé que Termux « partage via le Storage Access Framework
(SAF) d'Android ». La tentative P171 d'écrire `/storage/emulated/0/minidebian`
était donc fausse sur le principe : ce n'est pas ainsi que Termux ou Acode
rendent leurs données visibles, et sur Android 11+ les chemins publics legacy
sont inefficaces. Termux déclare `TermuxDocumentsProvider` (autorité
`com.termux.documents`, action `android.content.action.DOCUMENTS_PROVIDER`,
permission `MANAGE_DOCUMENTS`) qui expose son `$HOME`.

Nous reprenons exactement ce modèle : `MiniDebianStorage.java` centralise
`getExternalFilesDir(null)/minidebian/storage`, et
`MiniDebianDocumentsProvider.java` le publie dans le navigateur sous le nom
« Mini Debian (OpenWebUI) » avec l'autorité
`org.openwebui.android.minidebian.documents`. Le fournisseur valide que chaque
identifiant de document reste dans le storage (canonical path), interdit la
suppression de la racine, et gère création, lecture, écriture, recherche et
suppression. Java et Python utilisent désormais le MÊME chemin : le marqueur
`minidebian-storage.path` et la lecture de `getExternalStorageDirectory()` sont
supprimés, `OPENWEBUI_ANDROID_STORAGE` reste le bind `/root/storage`.

L'utilisateur a aussi rappelé les quatre pièges Termux. Le nôtre est bien le
premier (W^X, `targetSdk 34`) et reste réglé par `targetSdk 28`. La variante
`jniLibs/<abi>/lib*.so` + `nativeLibraryDir`, compatible Play Store, ne suffit
pas ici : elle ne rendrait exécutable que `proot`, alors que nous exécutons
aussi `/bin/bash`, `apt` et `git` depuis le rootfs Debian, tous dans l'espace
de données de l'application. Le projet étant distribué sur GitHub (pas sur le
Play Store), le ciblage 28 est conservé et journalisé comme choix explicite.
Les points 2 à 4 sont déjà traités : archive **tar** (symlinks conservés),
`Os.chmod(..., 0700)`, binds proot `-b`/`-r` sans chemins codés en dur dans les
binaires, et proot fournit le loader du rootfs.

`scripts/test_p171.py` vérifie désormais le fournisseur SAF, l'absence de
dossier public et de marqueur, l'ordre de démarrage de 8889 et le ciblage SDK.

Justification du garde-fou `scripts/check_apk.py` (P173) : la présence du
fournisseur SAF dans l'APK n'était contrôlée que par `test_p171.py` sur les
sources. Un oubli d'enregistrement du `DocumentsProvider` à la compilation
laisserait le dossier créé mais invisible dans le navigateur, exactement le
symptôme signalé par l'utilisateur. Le contrôle vérifie donc que
`MiniDebianDocumentsProvider` et `MiniDebianStorage` sont bien compilés dans
les dex. Aucun contrôle existant n'est assoupli.

Correctif de harnais (P173) : `scripts/test_p166.py` passait ses assertions mais
restait bloqué après `serveur.should_exit = True` — le lifespan appelait
`process.wait()` alors que l'executor asyncio était déjà éteint (`cannot
schedule new futures after shutdown`), puis 300 s de jointure. Le test ferme
maintenant explicitement la session via `DELETE /api/terminals/{id}` avant
d'arrêter uvicorn. Aucune assertion ni aucun contrôle applicatif n'est modifié.

Renforcement P172 — 2026-11-28 (UTC) : en plus du démarrage de 8889 avant
l'import de `open_webui.main`, la connexion `machines.connections` est écrite
avec `enabled=false` au boot (`OPENWEBUI_ANDROID_MACHINE_ENABLED=0`) et
réactivée par `_activer_machine_locale()` dès que `_port_actif(8889)` est vrai
(au démarrage comme au redémarrage du service). Ainsi, même si l'import
d'Open Terminal dépasse la fenêtre d'attente de 4 s, le préchargement des specs
ne produit aucun `Connect call failed`. Le chargement paresseux
`get_machines()` recharge la spec à la première utilisation.

P174 — 2026-11-28 (UTC) : le run CI `46162961173` a échoué à
`:app:lintVitalRelease` avec `ExpiredTargetSdkVersion` (« Google Play requires
apps to target API level 33 or higher »). L'APK n'étant distribué que sur
GitHub, et `targetSdk 28` étant indispensable pour `execve(proot)` sous
Android 10+, seule cette règle de distribution est désactivée dans le bloc
`lint` de `app/build.gradle`. Les autres contrôles lint restent actifs et
`test_p171.py` vérifie la présence de la désactivation.

Livraison P170-P174 — 2026-11-28 16:26 UTC : run CI `46164436022` vert en
8m45s. `already_exists` / `Too many retries` : 0 occurrence dans le log. La
release fantôme draft `461638077` a été supprimée avant publication, puis la
prerelease `v0.0.82_ot_beta` publiée avec `prerelease: true` et
`make_latest: false` ; `v0.0.81` reste `Latest` et `v0.0.82_beta` inchangée.
Assets : release `313158811` octets, SHA-256
`f30b508ebd759e4866e09e50dee360056d2cd1f931b4cec5d9cd75ad5dc8858b` ;
debug `324219888` octets, SHA-256
`bacd698e8877df61f4147d46a25ee19999d898977753ca9e967cc4b0b0d76ba4`.
`apksigner` valide la release (v2), DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK localement.

P175 — 2026-11-29 (UTC) : analyse de l'instance en cours (8080 / 8889) et des
journaux fournis par l'utilisateur. Trois constats :
1. Le relais `/fm/ot/session` renvoyait le dict brut d'Open Terminal
   (`{'id', 'created_at', 'pid'}`) sans `status: 'ok'`, alors que l'iframe teste
   `r.status === "ok"`. L'UI affichait donc « ouverture impossible » *même quand
   la session était créée*. Le relais normalise maintenant la réponse.
2. La session `backend=pipe` est créée puis meurt immédiatement : le sondage
   `/api/terminals/user/output` filtre les sessions mortes et répond
   `No connected user shell`. Le repli attend désormais 1 s, capture la sortie
   réelle du processus (code de retour + stderr) et la remonte dans
   `serveur.log` et dans le message affiché, au lieu d'un faux succès.
3. Le redémarrage de SearXNG appelait `shutdown()` sans `server_close()` ni
   attente de libération du port 8888 : le nouveau `make_server` échouait avec
   `address already in use` tout en affichant « (re)démarré ». Le socket est
   maintenant fermé, la libération du port attendue, et l'état réel vérifié.

À la demande de l'utilisateur, le root SAF s'appelle désormais « openwebui »
avec le commentaire « stockage sheel » ; le chemin physique
`getExternalFilesDir(null)/minidebian/storage` reste inchangé (aucune donnée
déplacée).

Livraison P175 — CI `46314193944` verte (tous les jobs, y compris
« Nettoyage des releases fantômes » et « Release GitHub »). Le tag
`v0.0.82_ot_beta` a été supprimé puis recréé en tag annoté sur le commit
`0dff927` (jamais `push --tags`). Release publiée le
`2026-11-29T21:55:07Z` avec `prerelease: true` et `make_latest: false` :
`v0.0.81` reste *Latest*, `v0.0.82_beta` inchangée (même date, mêmes
assets). Assets :

- release `313170523` octets, SHA-256
  `05330714302f924e1b0f28aaac5e78119221205e4398c3582024de9fd1af7a53` ;
- debug `324246656` octets, SHA-256
  `8a0960f6c41697be4b51b7d5272d97ff8151870c508c763e7ba72fa687431b48`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés, y compris
la présence du libellé « stockage sheel » dans les dex.

P176/P177 — 2026-11-29 (UTC) — `PROOT_TMP_DIR`, PATH Debian et WebSocket du relais

L'utilisateur a fourni le diagnostic P175 : `proot warning: can't canonicalize
/data/data/com.termux/files/usr/tmp/: Permission denied`, puis
`proot error: can't create temporary directory` et `$PATH=(null)`. Le binaire
`proot` embarqué est une build Termux : à défaut de `PROOT_TMP_DIR`, il tente
d'écrire dans le répertoire temporaire de Termux, inaccessible à notre
application. `_ensure_open_terminal()` recopie donc explicitement le `TMPDIR`
privé (déjà posé par `_prepare_env()`) vers `PROOT_TMP_DIR`. Le PATH Debian est
posé dans l'environnement des deux chemins de lancement (PTY et repli pipe)
afin que `/bin/bash -l` et les commandes qu'il lance ne dépendent pas d'un
`PATH` du runtime Android vide.

Le même journal montrait `WSServerHandshakeError: 401` sur
`/execute?user_id=…` et `404` sur `/events?user_id=…`. La cause était
`ws="none"` dans la configuration uvicorn de 8889 : uvicorn désactive alors
les routes WebSocket. `/events` n'a pas de route HTTP de repli (404), et
`/execute` retombe sur sa route HTTP protégée (401). Le service est désormais
lancé avec `ws="auto"` ; les tests P160/P161 et le diagramme de séquence
`docs/minidebian-android.typ` sont corrigés en conséquence.

Justification du garde-fou `scripts/check_apk.py` (P176/P177) : les journaux
appareil montraient un comportement absent des sources versionnées. Les
marqueurs de journal (`P176 PROOT_TMP_DIR`, `P176 PATH Debian`,
`P177 WebSocket 8889`) sont des chaînes compilées dans les `.pyc` ; les exiger
dans l'APK garantit que la build livrée contient bien les correctifs. Aucun
contrôle existant n'est assoupli. `scripts/test_p176.py` valide les sources,
les patchs et rejoue le handshake `/events`/`/execute` sur le port d'essai 8090.

Rectification `curl_cffi` (demande explicite de l'utilisateur) : les mentions
« natif inembarquable » et « pré-curl_cffi » étaient fausses. `curl_cffi` est
une liaison C/cffi vers `curl-impersonate`, Termux fournit le paquet
`python-curl-cffi` et PyPI propose des wheels Android `cp313`. Le commit SearXNG
reste figé parce que notre chaîne épingle `cffi==1.17.1` et n'a pas encore
intégré ces wheels — une limite d'outillage, pas une impossibilité technique.
`journal.md`, `README.md`, `PATCHES.md`, `requirements-min.txt`,
`scripts/setup-env.sh`, `docs/maintenance.typ` et `docs/environnement.typ`
sont corrigés ; les PDF sont recompilés. Aucune dépendance n'est ajoutée dans
cette livraison : l'intégration du wheel reste à prototyper et à valider sur
l'appareil avant de faire avancer le submodule SearXNG.

Livraison P176/P177 — 2026-11-29 22:32 UTC : CI `46317690985` verte en 7m40s
(tous les jobs, y compris « Nettoyage des releases fantômes » et
« Release GitHub »). Le tag `v0.0.82_ot_beta` a été supprimé puis recréé en tag
annoté sur `27ce4d3` (jamais `push --tags`). La release est publiée le
`2026-11-29T22:32:46Z` avec `prerelease: true` et `make_latest: false` :
`v0.0.81` reste *Latest* et `v0.0.82_beta` inchangée (même publication et mêmes
assets qu'au `2026-11-27T22:52:22Z`). Assets :

- debug `324242124` octets, SHA-256
  `a23957cef64f815b08eb5abde0ef73a53a2f7f9129d0852d3dc0cc0639d7eccf` ;
- release `313183779` octets, SHA-256
  `5623732f46d37fdaabc1fda1910a3a9b7e6678a1be11463e590bd3d597b50d6c`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés, y compris
les trois nouveaux marqueurs `P176`/`P177` dans les bytecode. Les 22 tests
locaux sont verts et `apply_patches.sh --check` ne signale aucun échec.
Validation appareil à confirmer : ouverture du Shell root sans erreur proot,
plus de `401`/`404` WebSocket dans `serveur.log`, puis redémarrage SearXNG.

P179 — 2026-11-29 (UTC) — rootfs glibc vérifié et temporaire proot interne

Le nouvel essai sur l'appareil (P175) a montré
`proot warning: Looks like there is case-insensitive file system in
/storage/emulated/0/Android/data/org.openwebui.android/files/tmp/proot_f2fsbug_*:
File exists`, puis `proot error: '/bin/bash' not found (root =
/data/user/0/org.openwebui.android/files/proot-distro/containers/minidebian/rootfs,
cwd = /root/work, $PATH=(null))`. Deux causes distinctes :

1. La build P176 posait `PROOT_TMP_DIR` à partir de `TMPDIR`, qui est sous
   `Android/data` (FUSE insensible à la casse et `noexec`). Le test de proot
   `proot_f2fsbug_*` y échoue. `PROOT_TMP_DIR` est désormais posé dans
   `getFilesDir()/tmp` dès `_prepare_env()`, c'est-à-dire dans le même volume
   interne que le rootfs glibc et le binaire proot. Termux ne sert ici que de
   référence de fonctionnement ; le système de fichiers de l'émulation reste
   celui d'Open WebUI Android, pas celui de Termux.
2. Le message `/bin/bash not found` ne permettait pas de savoir si le
   conteneur était absent, vide ou seulement privé de son lien `usrmerge`.
   La cause a été reproduite localement : `tarfile.extractall(..., filter="data")`
   lève `tarfile.AbsoluteLinkError` sur `./etc/alternatives/awk` (lien vers
   `/usr/bin/awk`) et abandonne l'extraction ; le rootfs reste vide. L'archive
   étant embarquée et maîtrisée, l'extraction passe désormais en `filter="tar"`
   (chemins traversants toujours refusés, liens absolus internes conservés).
   `_diagnose_rootfs()` journalise dans `serveur.log` la présence du rootfs,
   son nombre d'entrées, la cible de `/bin`, `/bin/bash`, `/usr/bin/bash`,
   `/usr/bin/git` et l'archive. Un rootfs sans bash est reconstruit depuis
   `rootfs.tar.xz`. Le shell utilise `/usr/bin/bash` (chemin réel du rootfs
   Debian trixie glibc) quand il existe, sans modifier les binds explicites
   (`-b …:/root/work`, `-w /root/work`, jamais `-R`/`-S`).

`scripts/check_apk.py` exige les marqueurs `P179 PROOT_TMP_DIR`,
`P179 diagnostic rootfs` et `P179 shell Debian retenu` dans `android_main.pyc`
: un rootfs non vérifié ou un temporaire sous `Android/data` ne peut plus
passer le contrôle de build. `scripts/test_p179.py` valide le rootfs embarqué
(lien `usrmerge`, bash/glibc, sha256 du manifeste) et les deux chemins de
lancement du shell.

Contrôles locaux avant publication : 24 tests `scripts/test_p*.py` verts,
`apply_patches.sh --check` à `0 appliqué(s), 49 déjà, 0 échec(s)`, Java/Python
compilés, `docs/maintenance.pdf` recompilé et relu côté français. Le garde-fou
APK exige désormais `P178 --kill-on-exit`, `P179 PROOT_TMP_DIR`,
`P179 diagnostic rootfs`, `P179 extraction rootfs filter=tar` et
`P179 shell Debian retenu` dans les bytecode embarqués : ces marqueurs
distinguent une source corrigée d'une APK réellement reconstruite.

Livraison P178/P179 — 2026-11-29 23:37 UTC : CI `46323675043` verte en 7m02s
(tous les jobs, y compris « Nettoyage des releases fantômes » et
« Release GitHub »). Le tag `v0.0.82_ot_beta` a été supprimé puis recréé en tag
annoté sur `e38912a` (jamais `push --tags`). La release est publiée le
`2026-11-29T23:37:12Z` avec `prerelease: true` et `make_latest: false` :
`v0.0.81` reste *Latest* et `v0.0.82_beta` inchangée. Assets :

- debug `324252772` octets, SHA-256
  `5366a283594f65a1c83d3b24ae42a55e0e03619bd8dcaae648cc3ca3d3bcde73` ;
- release `313193175` octets, SHA-256
  `fbd5749656e59a67bc0a5c846ac38ac816b21e63f57d535ebefba25f13fd99f7`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés, y compris
les cinq nouveaux marqueurs `P178`/`P179` dans les bytecode. Validation
appareil attendue : la ligne `P179 diagnostic rootfs` doit montrer
`present=True`, `/bin -> usr/bin` et `/usr/bin/bash=True` ; le Shell root doit
alors s'ouvrir sans `case-insensitive file system`, sans `'/bin/bash' not found`
et sans `401`/`404` WebSocket dans `serveur.log`.

P178 — 2026-11-29 (UTC) — `proot --kill-on-exit` ajouté au mini-Debian

Le journal de la session Shell root montrait que le shell se terminait après
une seule commande : `proot` sortait avec le code 1 dès la fin de la commande
`echo`, sans message, puis le relais renvoyait `No connected user shell` et
l'WebSocket 8889 se fermait avec `1000`. Le binaire Termux embarqué applique en
effet un nettoyage agressif des processus traced à la sortie du premier
processus fils. L'option `--kill-on-exit` force un comportement déterministe
(le PID 1 du rootfs meurt et `proot` se termine proprement avec son code de
retour), ce qui permet à `_pipe_session()` de capturer la sortie et à
l'iframe de rester ouverte assez longtemps pour lire le résultat. Ajoutée dans
les deux chemins de lancement (PTY et repli pipe), la même option est vérifiée
par `scripts/test_p178.py` et par un garde-fou supplémentaire dans
`scripts/check_apk.py`. Aucun autre mécanisme de subprocess n'est modifié.

P180 — 2026-11-30 (UTC) — chargeur glibc non exécutable : rootfs vérifié par un vrai lancement de bash

Le journal appareil confirme d'abord que P179 a fonctionné : la ligne
`P179 diagnostic rootfs` passe de `entrees=5 /bin/bash=False` à
`entrees=18 /bin -> usr/bin /bin/bash=True /usr/bin/bash=True /usr/bin/git=True`.
Le rootfs est donc bien créé dans le stockage interne d'Open WebUI Android.

L'ouverture du shell échoue ensuite avec
`proot error: execve("/usr/bin/bash"): Permission denied` et la liste des
causes possibles du chargeur (`ld-linux.so`). Reproduction locale exacte :
en retirant le bit exécutable de
`usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1`, proot renvoie mot pour mot
le même message, alors que `bash` lui-même reste en 0755. C'est le chargeur
glibc — lié depuis `/lib/ld-linux-aarch64.so.1` — que le noyau exécute avant
`bash` ; l'installation par `proot-distro` l'avait laissé en 0644 sur
l'appareil. Un contrôle de simple présence ne pouvait donc pas détecter le
problème.

`_diagnose_rootfs()` journalise désormais le mode et le résultat de
`os.access(..., X_OK)` pour `bash` et le chargeur. `_repair_rootfs_executables()`
remet le bit exécutable des fichiers ELF réels (liens exclus) du rootfs, et
`_probe_rootfs_shell()` lance réellement `proot … /usr/bin/bash -c 'echo
P180_PREFLIGHT_OK'` avec l'argv, le `PATH`, le `LD_LIBRARY_PATH` et le
`PROOT_TMP_DIR` du shell avant d'exposer l'iframe. En cas d'échec, la
réparation est appliquée puis le test est rejoué une fois ; le résultat est
écrit dans `serveur.log` sous `P180 preflight bash Debian`. Le marqueur
`P180 chmod loader et ELF du rootfs` est exigé dans le bytecode de l'APK par
`scripts/check_apk.py`. `scripts/test_p180.py` reproduit l'EACCES, vérifie la
réparation, le pré-vol et l'idempotence sans appareil.

Livraison P180 — 2026-11-30 00:07 UTC : CI `46326393013` verte en 6m55s
(tous les jobs, y compris « Nettoyage des releases fantômes » et
« Release GitHub »). Le tag `v0.0.82_ot_beta` a été supprimé puis recréé en tag
annoté sur `0825dbf` (jamais `push --tags`). La release est publiée le
`2026-11-30T00:07:45Z` avec `prerelease: true` et `make_latest: false` :
`v0.0.81` reste *Latest* et `v0.0.82_beta` inchangée. Assets :

- debug `324254560` octets, SHA-256
  `5679bfb956ce56bafb6abf0184d34fab4c6011f878dd357c85dd1e9b2e246dae` ;
- release `313190111` octets, SHA-256
  `bcc3d0be15f063d43ad38d74147b0b813ff33495e34e7c77f7c2cd2f03aba842`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés, y compris
les marqueurs `P180` dans les bytecode. Les 25 tests `scripts/test_p*.py` sont
verts et `apply_patches.sh --check` reste à `0 appliqué(s), 49 déjà,
0 échec(s)`. Validation appareil attendue : la ligne
`P180 preflight bash Debian : OK` dans `serveur.log`, puis un Shell root qui
s'ouvre sans `execve("/usr/bin/bash"): Permission denied`.

P181 — 2026-11-30 (UTC) — double lien du chargeur : matérialisation et diagnostic depuis le conteneur

La validation appareil de P180 montre que le chargeur est désormais bien en
`0o755(X=True)` et qu'aucun ELF n'avait de bit à corriger, mais que l'execve
échoue toujours. Le champ `PT_INTERP` de `bash` vaut
`/lib/ld-linux-aarch64.so.1` ; dans le rootfs usrmerge, `/lib` est un lien
vers `usr/lib` **et** `ld-linux-aarch64.so.1` est lui-même un lien relatif.
Sur l'appareil, cette résolution en deux étapes aboutit à un chemin que le
noyau refuse d'exécuter (EACCES), alors que le fichier cible vu depuis
l'hôte est exécutable. Le contrôle `os.access(..., X_OK)` ne peut donc pas
voir le problème.

P181 remplace le lien du chargeur (visible sous `/lib` et `/usr/lib`, même
inode) par une **copie réelle** du fichier
ELF en 0755 (`_materialiser_chargeurs()`), applique cette réparation au
démarrage avant le pré-vol, et étend le balayage à tout `ld-linux*.so*` du
rootfs. Le diagnostic `P179 diagnostic rootfs` indique désormais
`P181 /lib/ld=lien->…` ou `fichier`. Si le second essai du pré-vol échoue
encore, `_diagnose_invite()` emprunte `toybox`/`ls` depuis `/system` (binaire
bionic accepté par proot) pour lire le lien **depuis le conteneur**, exécute
le chargeur directement (`--version`) et journalise `LD_LIBRARY_PATH`,
`LD_PRELOAD` et `PATH` sous `P181 diagnostic invité`. Ces informations
permettront de trancher sans nouvel aller-retour si un autre mécanisme
Android est en cause.

`scripts/test_p181.py` vérifie la matérialisation du lien (ainsi visible sous
`/lib` et `/usr/lib`), l'idempotence, le pré-vol et le diagnostic invité ; les
garde-fous `P181 chargeur réel installé dans le rootfs` et
`P181 diagnostic invité` sont exigés dans le bytecode de l'APK.

Incident CI `46353100479` — 2026-11-30 04:31 UTC : l'étape « Vérification de la
chaîne APK » a échoué avant la publication. Le nouveau garde-fou
`P181 diagnostic invité` avait été écrit en bytes avec l'échappement Latin-1
`\xe9` au lieu de l'UTF-8 `\xc3\xa9`. Le contrôle ne s'est pas affaibli : le
marqueur attendu reste strict, seul son encodage a été corrigé, et
`marqueur.decode()` utilise désormais `errors="replace"` pour qu'un futur
marqueur mal encodé signale clairement son absence au lieu de masquer la
raison par une `UnicodeDecodeError`. `scripts/test_p181.py` vérifie maintenant
que tous les marqueurs `P18*` de `check_apk.py` décodent en UTF-8 et sont
présents dans le bytecode de `android_main.py`. Aucun APK ni release n'a été
produit par cette exécution ; le tag sera recréé après validation locale.

Livraison P181 — 2026-11-30 06:25 UTC : CI `46365360411` verte en 7m57s (tous
les jobs, y compris « Vérification de la chaîne APK », « Nettoyage des releases
fantômes » et « Release GitHub »). Le tag `v0.0.82_ot_beta` a été supprimé puis
recréé en tag annoté sur `310752c` (jamais `push --tags`). La release est
publiée le `2026-11-30T06:25:55Z` avec `prerelease: true` et
`make_latest: false` : `v0.0.81` reste *Latest* et `v0.0.82_beta` inchangée.
Assets :

- debug `324242760` octets, SHA-256
  `d69f61afe91c288ccf958fd1b3bda9e93f5173c7f31d57ad4a516cfb3598735d` ;
- release `313186595` octets, SHA-256
  `da0c4a64269860282615f4c64502ae8177be66bf70f90fe51996edc7690aed0f`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés avec les
marqueurs P181 ; les 26 tests `scripts/test_p*.py` sont verts et
`apply_patches.sh --check` reste à `0 appliqué(s), 49 déjà, 0 échec(s)`.
Validation appareil attendue : `P181 /lib/ld=fichier` dans
`P179 diagnostic rootfs`, puis `P180 preflight bash Debian : OK` et un Shell
root qui s'ouvre. En cas d'échec, la ligne `P181 diagnostic invité` donne
l'état du lien et du chargeur vus depuis le conteneur.

**P182 — 2026-11-30 (UTC) — cause racine : le loader interne de proot pointait
sur une autre application.** L'analyse croisée (recherche web, revue de code
complète, lecture du source `termux/proot` et du binaire embarqué) a réfuté les
hypothèses P180/P181 : `stat`, `os.access(X_OK)` et la matérialisation du
`ld-linux` glibc sont confirmés bons sur l'appareil. Le binaire
`minidebian/proot` (`5.1.107.101`, SHA `bc3e5416…`) contient en revanche les
chaînes `/data/data/com.termux/files/usr/libexec/proot/loader` et
`PROOT_LOADER` : c'est un build `PROOT_UNBUNDLE_LOADER`. `PROOT_LOADER` n'était
jamais défini par l'app. À chaque `execve`, proot réécrivait donc la cible vers
le loader de l'app Termux, dont le répertoire privé n'est pas traversable par
notre UID : le noyau renvoyait `EACCES` et `print_execve_help()` affichait
`execve("/usr/bin/bash"): Permission denied` pour **tous** les ELF, y compris
les binaires bionic de `/system` du diagnostic P181 et le chargeur direct.
Cela explique l'inefficacité totale des correctifs précédents.

P182 embarque le couple homologue extrait de
`proot_5.1.107.102_aarch64.deb` (proot `3621937c…`, loader statique aarch64
`1da54355…`), pose `PROOT_LOADER=<filesDir>/minidebian/loader` dans les deux
chemins de démarrage (général et service 8889), restaure son bit exécutable en
0700 lors de l'extraction Android et dans `_configure_environment()`, et
ajoute son état au diagnostic `P181 diagnostic invité`. `sanitized_environ()`
ne filtrant que `OPEN_TERMINAL_*`, la variable traverse les chemins PTY et
pipe. `check_apk.py` exige désormais l'asset `assets/minidebian/loader`, les
deux hashes et le marqueur `P182 PROOT_LOADER=` dans `android_main.pyc` ;
`scripts/test_p182.py` couvre le couple binaire, l'environnement, le bytecode,
le filtre des shells, le chmod Java et l'absence de chemin Termux étranger.

La revue de code a par ailleurs signalé que les sources intermédiaires
Chaquopy `app/build/python/sources/{debug,release}` sont périmées (elles
codent encore `/bin/bash` et ignorent P178/P179/P180/P181). Ce n'est **pas**
la cause de l'échec : l'APK P181 téléchargée contient bien
`OPENWEBUI_ANDROID_SHELL`, `P178 --kill-on-exit`, `P176 PATH Debian` et les
marqueurs P179-P181 dans ses `.pyc` — la CI régénère bien depuis `src/`.
Reste un risque d'hygiène : un build incrémental local non propre pourrait
embarquer ces sources obsolètes, d'où le garde-fou bytecode renforcé.

Livraison P182 — 2026-11-30 07:42 UTC : CI `46374866653` verte en 7m26s (tous
les jobs, y compris « Vérification de la chaîne APK », « Nettoyage des releases
fantômes » et « Release GitHub »). Le tag `v0.0.82_ot_beta` a été supprimé puis
recréé en tag annoté sur `ac3e9f3` (jamais `push --tags`). La release est
publiée le `2026-11-30T07:42:32Z` avec `prerelease: true` et
`make_latest: false` (confirmation utilisateur du 2026-11-30) : `v0.0.81`
reste *Latest* et `v0.0.82_beta` inchangée. Assets :

- debug `324247094` octets, SHA-256
  `eb41a475f408b4bc3e81a39727f8634f53005f01d9a5615194827b5f8b1046e7` ;
- release `313191513` octets, SHA-256
  `5243c421e02146760d6d6b6018dfd9f614e3a095c30e064ff1ae77ce28a3ab1a`.

`apksigner` valide la release en v2, DN `CN=OpenWebUI Android, O=FredSources`,
empreinte `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). `scripts/check_apk.py` valide les deux APK téléchargés : l'asset
`assets/minidebian/loader` (18 136 octets) est présent, les hashes du couple
sont conformes et `android_main.pyc` contient `P182 PROOT_LOADER=`. Les 27
tests `scripts/test_p*.py` sont verts avec `.venv313/bin/python3` ; la suite
lancée avec l'interpréteur système échoue sur des dépendances absentes
(`engineio`, `bcrypt`, `jwt`, `langchain_core`) et non sur P182.
`apply_patches.sh --check` reste à `0 appliqué(s), 49 déjà, 0 échec(s)`.

Validation appareil attendue : `P182 PROOT_LOADER=/data/user/0/org.openwebui.android/files/minidebian/loader`
dans `serveur.log`, puis `P180 preflight bash Debian : OK` et un Shell root qui
s'ouvre. En cas d'échec persistant, la ligne `P181 diagnostic invité` donne
désormais `PROOT_LOADER=… (fichier=True X_OK=True)` ; demander alors
`grep noexec /proc/mounts`, `ls -Z <rootfs>/usr/bin/bash` et
`cat /proc/self/attr/current` pour trancher entre un durcissement SELinux OEM
résiduel et un montage `noexec`.

**P183–P186 — 2026-11-30 08:20 UTC — retours appareil après P182 : PATH,
dix shells, doubles touches et barre de touches Termux.** Le pré-vol P182 est
confirmé sur l'appareil (`P180 preflight bash Debian : OK` à `08:44:52`), mais
l'ouverture du Shell root échoue encore avec
`MachineRequestError: Maximum number of terminal sessions (1) reached` : une
session vivante dans /fm empêche toute nouvelle ouverture. L'utilisateur
précise : « j'ai des binaires peut être path n'est pas bon », puis « c'est le
path qui n'est pas set dans le rootfs ». Les journaux `08:45:04` et
`08:45:55` confirment : `P166 ot/session : création = … backend='pipe'`, puis
`bash: cannot set terminal process group (…): Permission denied` et
`no job control in this shell`. Enfin : « dans fm terminal les touch apparaisse
en double », « sur la session fm ajouter un bouton fermer. enlever le bouton
effacer, mettre un bouton ouvrir au lieu de reouvrir lorsque c'est fermer »,
« mettre un assensuer sur le terminal de fm » et « à la façon de Termux ajouter
au dessus du clavier les touche esc ctrl alt haut bas droite gauche … ».

*P183.* `OPEN_TERMINAL_MAX_SESSIONS` passe de 1 à 10 dans `android_main.py`.
Le repli `backend=pipe` ne consommant pas de PTY, dix sessions restent
soutenables ; `/fm/ot/session` continue de réutiliser le shell vivant et le
nouveau bouton *Fermer* libère explicitement une session.

*P184.* Android fournit bien un `PATH` bionic
(`/product/bin:/apex/…:/system/bin`). Le `spawn_env.setdefault("PATH", …)`
introduit en P176 le conservait : aucun binaire du rootfs n'était trouvé. Les
deux chemins — PTY (`02-android-proot-main.patch`) et repli tube
(`05-android-pipe-shell.patch`) — remplacent désormais `PATH` quand
`OPENWEBUI_ANDROID_PROOT` est défini. La valeur demandée est le standard Debian
root, conservé à l'identique :
`/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`. Le marqueur de
journal devient `P176 PATH Debian (P184 forcé sous proot)` et `check_apk.py`
exige `P184 forcé sous proot` dans `open_terminal/main.pyc` : le contrôle est
**renforcé**, jamais affaibli (règle utilisateur du 2026-11-08).

*P185.* Trois causes additionnaient les frappes : (a) le repli tube écrivait
lui-même la saisie dans `session["output"]` alors que `bash -i`/readline
l'échoe déjà sur stdout ; (b) `off` était remis à zéro à chaque appel de
`otSession()`, ce qui rejouait tout le tampon à chaque réutilisation ; (c) les
avertissements `bash: cannot set terminal process group (…)` et
`bash: no job control in this shell` polluaient la sortie. L'echo manuel est
retiré, le filtrage des deux avertissements est placé **après** le test d'EOF
du lecteur (un bloc entièrement filtré ne doit jamais être pris pour une fin
de flux), et une session réellement nouvelle (`reuse: false`) repart de
`off=0` tandis qu'une réutilisation aligne `off` sur la longueur courante de
`/fm/ot/output`. La nouvelle route `/fm/ot/close` liste `GET /api/terminals`
puis supprime chaque session par `DELETE /api/terminals/{id}` via
`_fm_ot_call` : la clé API reste côté serveur.

*P186.* La page autonome du shell reçoit une barre fixe façon Termux :
`ESC`, `CTRL`, `ALT`, `TAB`, flèches haut/bas/gauche/droite, `HOME`, `END`,
`PGUP`, `PGDN`, `DEL`, `BS`, `PIPE` et `TILDE`. `CTRL` et `ALT` sont des
modificateurs à bascule qui s'appliquent à la prochaine donnée clavier
(masque binaire pour Ctrl, préfixe `Échap` pour Alt). Les boutons sont désormais
*Ouvrir* quand la session est fermée, *Réouvrir* quand elle est ouverte et
*Fermer* pour libérer la session ; *Effacer* est supprimé. Le viewport xterm
garde un ascenseur visible (`xterm-viewport`), `touch-action: manipulation`
réduit les doubles touches et `visualViewport` recale `FitAddon` à l'ouverture
du clavier Android. Aucun bouton de pilotage du service n'est réintroduit dans
l'iframe (P164 conservé).

Les patchs source de vérité sont `02-android-proot-main.patch`,
`05-android-pipe-shell.patch` et le nouveau `09-android_fm-shell-controls.patch`
(la génération de `src/` par `scripts/apply_patches.sh` est vérifiée identique
au travail attendu, `0 échec` en mode `--check`). `scripts/test_p183.py` couvre
la limite à dix, le PATH forcé dans les deux patchs et le bytecode, l'echo
unique, le filtrage après EOF, `off` aligné, la route de fermeture et la barre
de touches. Les assertions de `test_p162.py`, `test_p164.py`, `test_p166.py` et
`test_p176.py` qui fixaient l'ancien libellé du bouton, l'ancien
`var fitAddon` ou l'ancienne limite ont été mises à jour sans affaiblir les
contrôles (xterm réel, addons UMD, absence de clé et de WebSocket navigateur
inchangés). `docs/maintenance.typ` (section 39) et son PDF sont recompilés,
`PATCHES.md` est étendu de P169 à P186. Les 28 tests `scripts/test_p*.py` sont
verts avec `.venv313/bin/python3`, `apply_patches.sh --check` reste à
`0 appliqué(s), 50 déjà, 0 échec(s)` et `py_compile` passe sur tous les fichiers
modifiés. Le contrôle grammatical du livrable Typst ne relève aucune faute de
français dans la nouvelle section (seuls des termes techniques sont signalés).

**Incident CI P183–P186 — 2026-11-30 08:53 UTC — marqueur bytecode P164 écrasé.**
Le run CI `46383013299` a échoué en 6m20s au seul job « Vérification de la
chaîne APK », sur les deux APK :
`marqueur P164 absent de android_fm.pyc (correctif iframe/UMD non embarqué)`.
La cause est une régression de notre documentation dans le code : la docstring
de `fm_ot_terminal` était passée de `P164 : Shell root isolé dans une iframe ;
ctor UMD pour xterm 6.` à `P164/P185 : Shell root en iframe, barre de touches
façon Termux.`, ce qui supprimait la sous-chaîne exacte `P164 : Shell root isol`
exigée par `check_apk.py`. Le contrôle a donc joué son rôle : il a détecté qu'un
correctif historique n'était plus prouvable dans le bytecode livré, avant toute
publication de release.

Le libellé est restauré dans la source **et** dans
`09-android_fm-shell-controls.patch` sous la forme
`P164 : Shell root isolé dans une iframe ; P185 : barre Termux.` : le marqueur
P164 est conservé à l'identique et la nouvelle finalité est documentée.
`scripts/test_p183.py` exige désormais explicitement `P164 : Shell root isol`
dans `android_fm.py`, et une compilation locale confirme que
`P164 : Shell root isol`, `src="/fm/ot/terminal"` et
`ctor(window.FitAddon,"FitAddon")` sont bien dans `android_fm.pyc`. Aucun
contrôle n'est affaibli (règle utilisateur du 2026-11-08). La publication sera
relancée sur un nouveau commit, avec le même tag `v0.0.82_ot_beta` recréé en
prerelease.

**Incident CI P183–P186 (2) — 2026-11-30 09:05 UTC — marqueur bytecode
`fitAddon.fit()` perdu.** Le run `46386179543` a lui aussi échoué uniquement
au contrôle APK, sur les deux APK :
`FitAddon.fit() absent — Terminal.fit() n'existe pas, le PTY n'est pas
dimensionné`. En renommant la variable JS `fitAddon` en `fit` pour P186, nous
avions supprimé la sous-chaîne exacte `fitAddon.fit();` exigée par
`check_apk.py`. Là encore le garde-fou a rempli son rôle avant publication.

Plutôt que d'assouplir le contrôle (interdit sans justification écrite), la
variable est revenue à `fitAddon` dans
`09-android_fm-shell-controls.patch` et dans le `src/` régénéré ; la fonction
`ajuste()` factorye toujours `fitAddon.fit()` pour `resize` et
`visualViewport`. `scripts/test_p162.py`, `test_p164.py` et `test_p183.py`
exigent de nouveau le libellé d'origine. Une compilation locale confirme que
`fitAddon.fit();`, `P164 : Shell root isol` et `src="/fm/ot/terminal"` sont
présents dans `android_fm.pyc`. `apply_patches.sh --check` reste à
`0 appliqué(s), 50 déjà, 0 échec(s)`.

*Leçon conservée :* les contrôles `check_apk.py` portent sur des sous-chaînes
de bytecode ; tout libellé ou nom de variable historique doit être traité
comme une interface stable, vérifiée par un test local avant publication.

**Livraison P183–P186 — 2026-11-30 09:29 UTC — même prerelease publiée.**
Après deux incidents de garde-fou bytecode (docstring P164 puis nom de
variable `fitAddon`), le run CI `46389523925` est **vert en 8m07s** : tous les
jobs, y compris « Vérification de la chaîne APK », « Nettoyage des releases
fantômes » et « Release GitHub ». Le tag `v0.0.82_ot_beta` a été supprimé puis
recréé en tag annoté sur `0437ea3` (jamais `push --tags`). La release est
publiée le `2026-11-30T09:27:57Z` avec `prerelease: true` et
`make_latest: false` (demande explicite de l'utilisateur : « une fois terminé
regénère la même version en prerelease ») : `v0.0.81` reste *Latest* et
`v0.0.82_beta` est inchangée (même date `2026-11-27T22:52:22Z`, mêmes assets).

Assets téléchargés puis vérifiés :

- debug `324255566` octets, SHA-256
  `e5de22779d535804984a6100d07dd56bce15ecc793c9a3e436d8ef1e0e8397c8` ;
- release `313186621` octets, SHA-256
  `dc11001cc3c317eb0f7e8ec789648fc3c5e56423f9ae384a6655fd6ad5c40321`.

`scripts/check_apk.py` valide les deux APK téléchargés (`OK : chaîne APK
conforme`) : les marqueurs P164, `fitAddon.fit();`, P176/P184, P178, P179–P182
et P177 sont bien dans le bytecode livré. `apksigner v2` valide la release,
DN `CN=OpenWebUI Android, O=FredSources`, empreinte
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
(inchangée). Les 28 tests `scripts/test_p*.py` sont verts avec
`.venv313/bin/python3` sur le commit final, `apply_patches.sh --check` reste à
`0 appliqué(s), 50 déjà, 0 échec(s)`, la documentation Typst et son PDF sont
recompilés et le contrôle grammatical ne relève aucune faute de français.

Validation appareil demandée : réinstaller l'APK de cette même prerelease,
puis confirmer dans `/fm → Journaux → serveur.log` la ligne
`P176 PATH Debian (P184 forcé sous proot) : /usr/local/sbin:/usr/local/bin:
/usr/sbin:/usr/bin:/sbin:/bin`, l'absence de
`Maximum number of terminal sessions (1) reached`, une seule occurrence de
chaque frappe dans le shell, la présence de la barre de touches au-dessus du
clavier, l'ascenseur visible et le comportement des boutons *Ouvrir* /
*Réouvrir* / *Fermer*.

**P187–P189 — `apt`, ascenseur tactile et « connection interrupted » — 2026-11-30.**

La validation appareil de P186 confirme la barre de touches et les boutons,
mais trois défauts subsistent : `apt update` / `apt install` échouent dans le
mini-Debian, l'ascenseur du terminal reste inutilisable au doigt et le
terminal natif d'Open WebUI affiche par intermittence « Connection
interrupted ».

*Diagnostic `apt`.* Le rootfs n'a ni `etc/ssl/certs/ca-certificates.crt`
(le paquet `ca-certificates` est installé, mais sa post-installation n'a jamais
été exécutée dans l'image : tout HTTPS échoue), ni liste de dépôts en
*release* : `sources.list` pointe sur `snapshot.debian.org/archive/debian/
20261027T000000Z`, un instantané daté. S'y ajoute apt 3.0, qui active le bac
à sable seccomp et abandonne à l'utilisateur `_apt` — deux mécanismes
incompatibles avec proot. La validation réseau a été faite avec l'apt de
l'hôte (3.0.3) sur les mêmes sources (`Dir::State::lists` et
`Dir::Etc::sourcelist` pointés sur un dossier temporaire) : `apt-get update`
réussit en ~2 s, en HTTP comme en HTTPS (10,2 Mo de listes).

*P187 — `_prepare_minidebian_apt`.* La correction est faite en code, sans
reconstruire l'archive (aucun script de build du `rootfs.tar.xz` dans le
dépôt). La fonction réécrit `etc/apt/sources.list` vers la *release*
`https://deb.debian.org/debian trixie` (`trixie`, `trixie-updates`) et
`https://security.debian.org/debian-security trixie-security`, reconstruit le
faisceau CA par concaténation des 150 autorités de
`usr/share/ca-certificates/mozilla` (~224 Ko, cohérent avec le fichier Debian
natif de 222 073 octets), écrit `etc/apt/apt.conf.d/99android`
(`APT::Sandbox::Seccomp "false"`, `APT::Sandbox::User "root"`,
`Acquire::ForceIPv4 "true"`, `Acquire::Languages "none"`) et crée
`/etc/hosts`. Elle est branchée sur les trois chemins d'installation :
conteneur déjà présent (chemin rapide), `proot-distro install` réussi et
extraction `tarfile` directe. Idempotente : un redémarrage ne duplique rien.

*P187 — configuration dans `/fm`.* Le sous-onglet *Service* d'Open Terminal
affiche désormais, comme la carte « À configurer » de SearXNG, les valeurs à
saisir dans l'admin : URL `http://127.0.0.1:8889`, authentification `Bearer`,
et la clé API masquée avec les boutons *Afficher* / *Copier* (presse-papiers
moderne puis repli `execCommand`). La clé n'est jamais écrite dans le HTML
rendu : la route `GET /fm/ot/key` (utilisateur vérifié, `Cache-Control:
no-store`) la renvoie à la demande. La connexion `Mini Debian (local)` reste
écrite automatiquement par `_force_machine_connection` ; le bloc ne sert qu'à
la saisie manuelle de secours. Chemin : *Open WebUI → Admin → Paramètres →
Intégrations → Machines → `+`*.

*P188 — ascenseur tactile.* La molette est absente sur mobile et la barre
xterm est trop fine pour être attrapée dans une WebView. Le Shell root reçoit
quatre boutons (début de l'historique, page précédente, page suivante, retour
au prompt) qui appellent `term.scrollToTop()` / `scrollPages()` /
`scrollToBottom()` — la vue bouge, aucune frappe n'est envoyée au shell.
Comme le HTML de la barre est statique et hors du `IIFE` qui détient `term`,
la fonction est exposée sur `window`. La barre xterm passe à 14 px,
`touch-action: pan-y` laisse le geste vertical faire défiler. Même traitement
pour le terminal natif (`XTerminal.svelte`) avec un séparateur visuel, la
barre visible et `scrollback: 10000`. Un premier jet déclarait `otScroll` dans
le `IIFE` : les boutons n'auraient rien fait, corrigé avant test.

*P189 — « connection interrupted ».* Le message vient du relais
`_proxy_terminal_websocket` (`routers/machines.py`, `RelayInterrupted`) : la
connexion amont aiohttp conservait `sock_read=300 s`. Une session silencieuse
(prompt inactif, programme en attente) était donc fermée au bout de cinq
minutes et le client affichait « Connection interrupted. Reconnecting… ». La
connexion passe à `sock_read=None` (`total=None, sock_connect=15`) et
entretient la socket par des PING (`heartbeat=30`).

*Sources de vérité.* Les modifications de `/fm` ont été éditées dans les
sources, puis régénérées en patchs (`10-android_fm-ot-config.patch`,
`11-android_fm-ot-scroll.patch`, `38-routers__machines-ws-idle.patch`,
`10-XTerminal.svelte.patch`) et `apply_patches.sh` reproduit exactement les
sources (`cmp` identique). Tests `test_p187.py` et `test_p188.py` verts ;
`check_apk.py` vérifie `/fm/ot/key`, `id="otnav"`, `id="ot-key-show"`,
`APT::Sandbox::Seccomp`, `deb.debian.org/debian trixie`, `heartbeat` et les
boutons de défilement du frontend compilé.

**Livraison P187–P189 — 2026-11-30 20:54 UTC — même prerelease republiée.**
Le run CI `46509829021` est **vert** (≈ 6 min 30 s) : build frontend, APK debug +
release, « Vérification de la chaîne APK » et « Release GitHub » compris. Le tag
`v0.0.82_ot_beta` a été supprimé (`gh release delete --yes --cleanup-tag`) puis
recréé en tag annoté sur `f1366a4` et poussé seul (`git push origin master
v0.0.82_ot_beta` — jamais `--tags`). La release est publiée en `prerelease: true`
le `2026-11-30T20:54:30Z` : `v0.0.81` reste *Latest* et `v0.0.82_beta` est
inchangée (même date `2026-11-27T22:52:22Z`, mêmes assets).

Assets téléchargés puis vérifiés :

- debug `324261134` octets, SHA-256
  `c993af497d7f5d6026ae3f15807328c2aac4b4b6b4ad89636f62c450901ec4e5` ;
- release `313196161` octets, SHA-256
  `57427762fa055ac7de630164460b05bc34fb5ddc9e850744956edf0e4bf184a2`.

`scripts/check_apk.py` valide les deux APK (dont `id="otnav"`, `/fm/ot/key`,
`APT::Sandbox::Seccomp`, `deb.debian.org/debian trixie` et `heartbeat`) ;
`apksigner verify` confirme `CN=OpenWebUI Android, O=FredSources`. Les 30 tests
`scripts/test_p*.py` et `apply_patches.sh --check` (54 déjà appliqués, 0 échec)
passent.

*À confirmer sur appareil* : `apt update` réel, défilement au doigt des deux
terminaux, et stabilité du terminal natif sur une session longue. Utile en cas
d'échec : les lignes `P187` de `serveur.log` (`P187 apt préparé`, `P187 faisceau
CA reconstruit`), la sortie d'`apt update`, et le message exact du terminal natif.

## P190 — fake root proot-distro + écritures kernel réelles (remède dpkg EACCES)

*Contexte, 2026-11-30.* Après P187, `apt update` passe mais **dpkg échoue en
« Permission denied »** sur `rename(status -> status-old)` et sur `link()` de
ses fichiers de secours (ex. `ANSI_X3.110.so`) : ces chemins vivent dans des
répertoires possédés `0:0` dans l'archive, et l'écriture réelle est refusée par
le **noyau**, pas par l'invité.

*Décision (modèle de référence).* La session `proot-distro` qui fait tourner
`apt` sur le même téléphone a été **capturée** : elle passe
`--change-id=0:0 --link2symlink --sysvipc -L`. Le legacy `-0` du préfixe
embarqué (et `--change-id` seul) ne change que l'identité VUE par l'invité :
le noyau applique ses vrais contrôles avec l'uid RÉEL de l'app. P190 aligne
`android_proot_prefix()` sur le modèle proot-distro (patch `01-android-proot-runner.patch`) :

- `--change-id=0:0` : l'invité se voit root ;
- `--link2symlink` : les liens durs de secours de dpkg deviennent des symlinks ;
- `--sysvipc` et `-L` : compatibilité du couple proot/distro embarqué ;
- toujours sans `-R`/`-S` : les binds restent explicites (jamais `$HOME`/DATA_DIR
  ni le stockage lié dans le conteneur).

*Auto-réparation de la propriété (android_main.py).* Une sonde
`_probe_rootfs_ecriture(exec_home)` reproduit **l'écriture exacte du noyau**
depuis l'invité (`touch /var/lib/dpkg/.p190-probe` via le même préfixe proot).
Résultats : `True` = écriture OK ; `False` = refus du noyau → réextraction
`tarfile` non-root (seule voie qui rend les répertoires possédés par l'uid de
l'app, l'extraction ne pouvant pas chown) ; `None` = proot/rootfs absents
(diagnostic distinct, pas de réparation). Appelée sur le chemin rapide du
conteneur existant ET en contrôle final après extraction ; le CLI
proot-distro est court-circuité pendant la réparation (il recréerait la même
propriété fautive).

*Diagnostic openpty remonté (main.py).* Le handler du logger `open_terminal`
filtre les WARNING : l'errno exact de `pty.openpty()` (cause du repli `pipe`)
n'atteignait jamais `serveur.log`. P190 le journalise en **ERROR** via
`android_logs.journal` (`P190 pty.openpty() indisponible … /dev/ptmx=… /dev/pts=…`).

*Régénération des patchs 01 et 05.* L'insertion à la main avait cassé les
compteurs de hunk (« malformed patch at line 80 »). Les deux patchs ont été
**régénérés par diff** (régressions écartées par comparaison normalisée hors
blocs P190), puis `apply_patches.sh` reconstruit `src/` : 45 appliqués /
10 déjà / **0 échec**, et `runner.py`/`main.py` comparés **octet à octet**
aux copies de travail contenant P190.

*Tests.* `scripts/test_p190.py` (nouveau) : patch 01 sans `-0`, runner généré
avec `--change-id=0:0 --link2symlink --sysvipc -L`, sonde et réparation dans
`android_main.py`, garde-fous `check_apk.py`, journal ; puis cas fonctionnel
récupérant le proot embarqué (v5.1.107.102, `rc=0` ici) : sonde = `True` sur
un rootfs extrait proprement et `False` quand l'écriture est rendue impossible.

**Livraison P190 — 2026-11-30 23:38 UTC — prerelease `v0.0.82_ot_beta` republiée.**
Le run CI `46537078529` est **vert** (~9 min), déclenché par le push du tag
annoté recréé sur `712df12` (l'ancien tag, pointé par P187–P189, a été supprimé
avec `gh release delete --yes --cleanup-tag` ; push `origin master
v0.0.82_ot_beta`, jamais `--tags`). Pré-vol local vert avant la publication :
build debug+release OK, marqueurs P190 vérifiés dans le bytecode compilé
(`--change-id=0:0`/`--link2symlink`/`--sysvipc` dans `runner.pyc`,
`P190 pty.openpty() indisponible` dans `main.pyc`, sonde/réparation/échec dans
`android_main.pyc`), `version_code` laissé à sa valeur committée (le CI le
régénère). Les 13 erreurs du `check_apk.py` local n'étaient que frontend
(bundle non reconstruit en local, c'est l'étape CI `npm run build`) — aucun
échec côté Python/P190.

La release est publiée en `prerelease: true` le `2026-11-30T23:38:15Z` :
`v0.0.81` reste *Latest* et `v0.0.82_beta` est inchangée (même date
`2026-11-27T22:52:22Z`, mêmes assets). Assets téléchargés puis vérifiés :

- debug `324228326` octets, SHA-256
  `47208a716fe8dcd98963da4edc9c0572181ac0c0690cc6529b9df60025f6ac9c` ;
- release `313169873` octets, SHA-256
  `dc606ece79b7539d2a262ef1a23f9ef5e90ccf86cb72ef3c16c4b3d5ba5b7cd8`.

`scripts/check_apk.py` valide les deux APK (0 erreur, « chaîne APK conforme ») ;
`apksigner verify` confirme la release signée
`CN=OpenWebUI Android, O=FredSources` (SHA-256 `7fa25845…e34e4`). Les 31 tests
`scripts/test_p*.py` (avec `.venv313/bin/python3`) et `apply_patches.sh --check`
(54 déjà appliqués, 0 échec) passent.

*À confirmer sur appareil* : `apt install` d'un paquet réel (écritures dpkg
dans `status`, `status-old` et les liens de secours), et le comportement de la
sonde en cas de refus (`P190 sonde écriture dpkg REFUSÉE…` puis réextraction
dans `serveur.log`).

## P192 — terminal du chat : branche `pipe` dans ws_terminal (KeyError winpty)

*Contexte, 2026-12-01.* Le terminal natif du chat (`XTerminal.svelte`) affiche
« ne peut pas ouvrir de terminal » alors que le shell `/fm` fonctionne. La
sonde `_probe_rootfs_ecriture` et les journaux P190 montrent que sur l'appareil
`pty.openpty()` échoue (« out of pty devices », épuisement réel du pool hôte) :
le shell `/fm` fonctionne en repli `pipe` (P166). Preuve serveur.log (07:27) :
« P190 pty.openpty() indisponible … — repli pipe », session `b3420dba` backend
`pipe` pid 22090, puis « P104 disconnect sid=vLAAAB reason=transport close »
07:27:21. L'erreur openpty de 07:27:12 sans sondage préalable = POST
`/api/terminals` du terminal natif.

*Cause racine.* `ws_terminal` (`main.py` l.2747) ne gérait le *resize* que pour
`pty`/`winpty` ; le backend `pipe` tombait dans `else:  # winpty`, qui lit
`session["pty_process"]` → **KeyError immédiate** à la connexion websocket du
terminal natif (le client envoie un resize à l'ouverture), tuant la session. Le
repli HTTP `/fm` (polling) restait sain ; `bash -i` sans tty émet bien le prompt.

*Correctif.* Branche `elif backend == "pipe":` dans le bloc `_do_resize` :
resize = **no-op journalisé** `log.warning("P192 resize websocket ignoré
(backend pipe) : %sx%s", rows, cols)`. `process_info` est déjà gardé par
`backend == "pty"` ; `_read_terminal_output`/`_write_terminal`/
`_cleanup_session` gèrent `pipe` depuis P166. Patch
`06-android-ws-pipe.patch` (main.py).

*Tests.* `scripts/test_p192.py` (nouveau, modèle `test_p166.py` ; port **8893**) :
`pty.openpty()` simulé en échec, serveur open_terminal réel, websocket
`websockets.connect(..., additional_headers={'x-user-id':'embedded',
'x-session-id':'fm'})`, auth `{"type":"auth","token":KEY}`, puis resize 40x120
et `echo P192_WS_OK\n` → sortie reçue, connexion stable
(log « P192 resize websocket ignoré (backend pipe) : 40x120 »). **Mutant vérifié** :
branche winpty restaurée → échec attendu `ConnectionClosedError: no close frame
received or sent` → le test détecte bien la régression ; correctif réappliqué.
`check_apk.py` exige `P192 resize websocket ignoré` dans `open_terminal/main.pyc`
et `test_p192.py` exige la branche `elif backend == "pipe":` **sans**
`session["pty_process"]` dans les 400 caractères suivants.

*Reste à finaliser* : validation appareil (ouvrir XTerminal et /fm avec un
PTY indisponible), puis republication `v0.0.82_ot_beta` avec P191.

## P191 — postinst ca-certificates : TMPDIR de l'invité (mktemp No such file)

*Contexte, 2026-12-01.* Les écritures dpkg passent (P190) mais
`dpkg --configure ca-certificates` échoue reproductiblement :
`mktemp: cannot create directory …/files/tmp/ca-certificates.tmp.XXXXXX:
No such file or directory`. Le postinst fait `mktemp` dans `$TMPDIR` : l'invité
proot hérite du `TMPDIR` applicatif (`files/tmp`, sous Android/data) — chemin
HÔTE jamais bindé dans le rootfs → inexistant dans le conteneur au moment où
mktemp y écrit.

*Correctif (deux volets).* `open_terminal/env.py::sanitized_environ()` rabat
`TMPDIR`/`TMP` de *toutes* les commandes et shells proot sur `/tmp` du rootfs
(passage unique des process invités ; gated par `OPENWEBUI_ANDROID_PROOT`,
aucun effet hors Android où la variable n'existe pas) — constantes
`_P191_GUEST_TMPDIR` (marqueur bytecode) ; `android_main._prepare_minidebian_apt()`
garantit l'existence de `/tmp` avec le bit collant 1777, idempotent, sur tout
conteneur (existant comme extrait). Patch `07-android-sanitized-tmpdir.patch`
(env.py). Garde-fous `check_apk.py` : `_P191_GUEST_TMPDIR` dans `env.pyc` et
`P191 /tmp du rootfs non garanti` dans `android_main.pyc`.

*Premier jet du test : écart « proot imbriqué ».* Le premier `test_p191.py`
reproduisait l'échec en lançant un **proot réel** depuis ce conteneur (déjà un
proot) : le process s'est figé en `t (tracing stop)` (ptrace du proot parent),
a résisté à `kill -9` et a gelé le test à l'étape « correctif » (proots
résiduels `7344`/`26279` observés en `ptrace_stop`). C'est l'écueil déjà
documenté par P190 (« le proot imbriqué est invalide dans les conteneurs
proot — waitpid non implémenté »). Le test final **ne lance aucun proot** :
(1) marqueurs sources, (2) présence de `/tmp` collant 1777 dans l'archive
embarquée via `tarfile.getmembers()`, (3) sémantique de `mktemp` reproduite au
niveau hôte (TMPDIR inexistant → « No such file or directory », message exact
du postinst ; `TMPDIR=/tmp` → réussite dans `/tmp`), (4) toggle réel de
`sanitized_environ()` (rabat sous proot, TMPDIR hôte conservé hors proot) —
sémantique de `$TMPDIR` portée par glibc/coreutils partagés. **Vert** avec
`/opt/opencode-venv/bin/python3`. La validation définitive (dpkg --configure
ca-certificates) reste sur appareil.

## Suivi P191/P192 — chaîne de validation complète (2026-12-01 07:12 UTC)

- **Reconstruction de contrôle (patchs)** : les 7 patchs `open-terminal/01→07`
  appliqués dans l'ordre sur une copie propre de `vendor/open-terminal` (dans
  `/tmp/opencode/ot-rebuild`) donnent un arbre **identique** à
  `src/open_terminal` (seuls `__pycache__` diffèrent, purgés par
  `apply_patches.sh`). Preuve que les patchs 06/07 reflètent exactement les
  versions finales de `main.py` (P192) et `env.py` (P191) — y compris la
  ré-édition `_P191_GUEST_TMPDIR`.
- `scripts/apply_patches.sh --check` : **0 appliqué(s), 56 déjà, 0 échec(s)**.
- `pgrep -f 'venv313/bin/pyth[o]n'` post-tests : **aucun processus survivant**
  (règle d'hygiène respectée). Les deux proots figés en `t (ptrace_stop)`
  (`7344` résidu P190, `26279` premier jet P191) sont des artefacts de
  l'écueil « proot imbriqué » tracés par le proot parent du conteneur — ils
  mourront avec lui, sorties propres jusqu'aux enfants.
- Docs recompilées **sans warning** (`maintenance.pdf`, `minidebian-android.pdf`)
  après suppression du gras Markdown `**sans proot imbriqué**` (→ italique).
- **Build local `assembleDebug assembleRelease` réussi** (31 min 50 s ;
  versionCode final **21** — le premier essai a été interrompu par le timeout
  de 600 s après l'incrément 19→20, le relancement a porté à 21) ;
  `check_apk.py` local : 13 erreurs frontend par APK uniquement (**attendu**,
  bundle reconstruit par la CI via `npm run build`), aucun échec backend ;
  batterie complète `test_p*.py` : **33/33 verts avec `.venv313/bin/python3`**.

## Livraison P191/P192 — 2026-12-01 08:24 UTC — prerelease `v0.0.82_ot_beta` republiée

Commit `66d7830`, tag annoté recréé sur celui-ci (ancien tag supprimé par
`gh release delete v0.0.82_ot_beta --yes --cleanup-tag` ; push `origin master
v0.0.82_ot_beta`, jamais `--tags`). Run CI `46605196341` **vert** sur le push
du tag (8:14→8:21 UTC). `v0.0.81` reste *Latest*, `v0.0.82_beta` inchangée
(même date 2026-11-27T22:52:22Z).

Assets téléchargés puis vérifiés (`/tmp/opencode/p192-release`) :

- debug `324234606` octets, SHA-256
  `acbca32c2eeb32f3720efa8e9d88bac93a2979ede324988d049b6dc1e6f52e30` ;
- release `313173361` octets, SHA-256
  `86d7d2de8003f40f60083714f58a3614d94c83dfa1ee9c3503af4d67d338b7d8`.

`scripts/check_apk.py` valide les deux APK (**0 erreur**,
« chaîne APK conforme ») ; `apksigner verify --print-certs` confirme la
release signée `CN=OpenWebUI Android, O=FredSources` (SHA-256
`7fa25845…e34e4`, identique à P190). 33/33 tests verts,
`apply_patches.sh --check` 0 échec, reconstruction vendor+patchs identique.

*À confirmer sur appareil* : XTerminal et /fm avec `pty.openpty()`
indisponible (le websocket ne doit plus être tué par le KeyError winpty), et
`dpkg --configure ca-certificates` après réinstallation (postinst `mktemp`
dans `/tmp` du rootfs, géré par `sanitized_environ`).

## P193 (+ analyse /fm) — 2026-12-01 13:30 UTC — émulation ONLCR/ICRNL du repli pipe

Symptômes appareil (post P191/P192) : en backend `pipe` (pty indisponible), la
sortie affiche un *escalier* (`\n` nu sans `\r`) et la touche Entrée n'agit
pas (« je ne peux pas valider », y compris les prompts `[Y/n]` d'apt).

Cause : sans PTY il n'y a plus de discipline de terminal. Le client xterm.js
envoie `\r` sur Entrée — sans ICRNL (`\r` -> `\n`) bash/apt (lecture ligne à
ligne sur le tube) ne valident rien ; et la sortie du tube garde des `\n`
nus — sans ONLCR (`\n` -> `\r\n`) chaque ligne repart de la colonne courante.

Correctif `src/open_terminal/main.py` (patch
`patches/open-terminal/08-android-pipe-eol.patch`, 54 lignes) :

- **ONLCR en lecture** : `_PIPE_ONLCR = re.compile(rb"(?<!\r)\n")`,
  `_PIPE_ONLCR.sub(b"\r\n", data)` — ne double pas les `\r\n` déjà présents,
  préserve les `\r` de progression (barres apt/wget).
- **ICRNL en écriture** :
  `data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")` avant écriture sur le
  tube (normalise tous les retours à la ligne en `\n`).
- Marqueur journalisé au spawn : `P193 repli pipe : émulation ONLCR/ICRNL
  active (pas de PTY)` — visible dans serveur.log de l'appareil.

### Changements de contrôle (justification écrite) — `scripts/apply_patches.sh`

L'oracle `--check` vérifiait open-terminal/proot-distro par **reconstruction
complète** : vendor vierge + patchs séquentiels puis `diff -r` vs `src/`
(hors `__pycache__`). Un échec de *dry-run* était compté faux négatif quand
la reconstruction identique passait → retiré du bilan (la reconstruction EST
la vérité, le dry-run n'apporte rien). Mode réel rejoué : **48 appliqués, 0
échec**.

### Test /fm — analyse réelle de l'environnement du shell root

`scripts/test_fm.py` (analyse ponctuelle, pas un test de batterie) reproduit
l'appareil (pty en échec → backend pipe) puis vérifie par requêtes réelles à
la fois les **droits** (sonde proot non interactif) et les **logs générés** :

- `id`: uid=0 (root), $HOME=/root ;
- `/tmp` = **1777** après l'étape `_prepare_minidebian_apt` (P191) — le
  filtre `tar` de Python réduit le sticky bit de l'archive (1777 -> 755) ;
  l'appareil le rétablit déjà à 1777 (comportement reproduit et confirmé) ;
- bash/apt/dpkg présents et exécutables, écriture/lecture réelle dans /tmp ;
- session POST /api/terminals -> backend `pipe` ; websocket authentifié :
  resize accepté (P192), frappe exécutée **E2E** (`HFM_WS_OK` reçu, **0 \n
  nu** dans la sortie -> ONLCR prouvée de bout en bout, plus d'escalier) ;
- logs `open_terminal` relus : P166 repli pipe, P193 marqueur, P192 resize.

### Incident de test (cause racine)

Le premier jet de `test_fm.py` restait bloqué ~1 h 48 : `asyncio.wait_for(
ws.recv(), ...)` **sans `await`** (le message n'était jamais lu, `tampon=b''`
puis AssertionError) et session non fermée (exit+DELETE absents) → l'exécuteur
uvicorn ne joignait pas ses threads (« executor did not finish joining »).
Corrigé : `await`, fermeture propre exit+DELETE, sonde proot en `-c` (le
`bash -i` embarqué pend en ptrace_stop derrière un hôte proot — artefact
P190/P191, `timeout`/`SIGKILL` sans effet ; la preuve E2E des échanges
`\r`/`\n` reste portée par `test_p193.py` sur le bash natif, même contrat).

### Validation

- Batterie : **34/34 `test_p*.py` verts** (`test_p124`->`test_p193`, dont le
  nouveau `test_p193.py`) **+ `scripts/test_fm.py` vert** (analyse /fm
  ponctuelle, avec rootfs réel) ; `py_compile` OK ;
  `pgrep -f 'venv313/bin/pyth[o]n'` post-tests : **aucun survivant** ;
- oracle `--check` : **0 échec** ; mode réel : **48 appliqués, 0 échec** ;
- `check_apk.py` : garde-fou P193 ajouté (exige `b"P193 repli pipe"` dans
  `open_terminal/main.pyc`), `py_compile` OK ;
- docs `maintenance.typ` : section P193 insérée après P192, compile sans
  warning, `maintenance.pdf` + `maintenance.txt` régénérés ;
- artefacts `*.orig` nettoyés dans `vendor/open-webui` ; pointeur submodule
  inchangé (926f826e).

## Livraison P193 — 2026-12-01 13:55 UTC — prerelease `v0.0.82_ot_beta` republiée

Commit `6c14c15`, tag annoté recréé sur celui-ci (ancien tag+release supprimés
par `gh release delete v0.0.82_ot_beta --yes --cleanup-tag`, push
`origin master v0.0.82_ot_beta` sans `--tags`), CI push-tag `46660103662`
verte (versionCode **26335063**, debug 324,2 Mo / release 313,2 Mo,
`check_apk` « chaîne APK conforme ✓ » avec le garde-fou P193). Assets
re-téléchargés et **vérifiés** : `check_apk.py` 0 erreur + `apksigner`
(`CN=OpenWebUI Android, O=FredSources` sur la release). `v0.0.82_beta`
jamais touchée ; `v0.0.81` reste *Latest*.

## P194 — confinement du Open Terminal dans le rootfs mini-Debian — 2026-12-01 19:51 UTC

### Problème et décision

Le fb « Open Terminal » (canal `POST /execute` + `GET /files/list`) devait
rester confiné au filesystem du mini-Debian (proot `-r` rootfs, binds système
`/dev` `/proc` `/sys` uniquement, jamais `$HOME`/`DATA_DIR`, jamais
`-R`/`-S`). Avant P194, `/root/work` et `/root/storage` étaient bindés depuis
l'extérieur du rootfs : l'espace de travail et le storage du conteneur
pointaient vers des dossiers HÔTE (`data/work`, stockage SAF sous
`/storage/emulated/0`).

**Décision** : work et storage vivent DANS le rootfs
(`rootfs/root/work`, `rootfs/root/storage`, 777), espaces `/workspace` et
`/mnt/uploads` (1777) dans le rootfs, `resolv.conf` copié dans
`rootfs/etc/resolv.conf` (post-install). Le proot ne reçoit plus aucun bind
extérieur ; l'API fichiers est ancrée sur `OPENWEBUI_ANDROID_FS_HOME` (racine
rootfs) et `resolve_path` est le goulot unique de confinement. Java SAF
(`MiniDebianStorage`, provider, fallback `MainActivity`) aligné sur le même
chemin rootfs (plus de `getExternalFilesDir`).

### Exécution

- `runner.py` : `_dans_rootfs()` ; binds work/storage/resolv posés **seulement
  si le chemin est déjà dans le rootfs** (garde-fou) ; chaîne littérale
  `["-b", f"{_ANDROID_STORAGE}:/root/storage"]` conservée pour la cohérence
  test/APK.
- `fs.py` : `_android_confiné` (forme hôte : symlinks rejetés hors racine ;
  forme invitée : `/data` → racine → 404), `resolve_path`, `is_path_allowed`.
- `dependencies.py` : `get_filesystem` mono-user → `UserFS(home=FS_HOME)`.
- `android_main.py` : `_purge_rootfs_sauf_work` (purge `environment`
  conservant `rootfs/root/work` ; `wipe-work` efface le rootfs entier),
  reset sélectif, `_ensure_open_terminal` ancré (work/storage/workspace/
  uploads/resolv dans le rootfs, env vars `WORK`/`STORAGE`/`FS_HOME`).
- Patch `patches/open-terminal/09-android-p194-confinement.patch`
  (incrémental, non commité), `apply_patches.sh --check` = 0 échec,
  reconstruction identique (mécanisme P193), py_compile OK.
- **Java** (P194) : `MiniDebianStorage.get()` → storage racine rootfs
  (`getFilesDir()/proot-distro/containers/minidebian/rootfs/root/storage`),
  `MainActivity.ensureMiniDebianStorage()` fallback même chemin,
  `MiniDebianDocumentsProvider` javadoc mis à jour.
- **Onglet Service** (`src/open_webui/android_fm.py` + patches backend
  08/10) : le texte documente désormais work+storage DANS le conteneur
  (aucun dossier externe monté) ; reconstruction backend vérifiée à
  l'identique (compare la copie reconstruite depuis les patchs à la source
  éditée).

### Changements de contrôle (justification écrite, règle 2026-11-08)

- `test_p171.py` : Java n'utilise plus `getExternalFilesDir(null)` ; le
  contrôle vérifie désormais l'absence d'appel externe et la présence du
  chemin rootfs dans l'utilitaire SAF ; Python vise `storage = rootfs /
  "root" / "storage"`. Contrôle **évolué, pas affaibli** (même propriété —
  cohérence Python/Java — sur le nouveau chemin P194).
- `test_p169.py` : onglet Service testé sur « aucun dossier externe monté »
  + « confinement P194 » (au lieu de l'ancien mapping `minidebian/storage`) ;
  fallback Java testé sur le chemin rootfs ; patch 08 testé sur
  « confinement P194 ». Contrôle **évolué, pas affaibli** (même propriété — le
  storage documenté et versionné — sur le design P194).
- `check_apk.py` : messages/commentaires « bind /root/storage » →
  « storage natif dans le rootfs » ; contrôles bytecode inchangés.

### Validation

- Preuve d'intégration réelle (serveur racine rootfs, port 8894,
  `fm-test-runcommand.py`) : prefix proot `-r rootfs -b /dev -b /proc -b /sys
  -w /root/work`, pwd=/root/work, uid=0, `/data`/`/sdcard`/`/system`
  inexistants, workspace/mnt 1777, écritures physiques dans le rootfs,
  `/files/list` 200 pour rootfs, 404 pour `/data`. Rootfs de test supprimé
  après usage.
- Suite complète **36 scripts verts** : `test_p124.py`…`test_p194.py` +
  `test_fm.py` (dont 24/24 `test_p194.py`). `apply_patches.sh --check` :
  0 échec, reconstruction identique. Process de test purgés après chaque
  test, aucun artefact `fm-*` résiduel dans `/tmp/opencode`.
- `v0.0.82_beta` intacte, `v0.0.81` reste *Latest* (aucune publication
  effectuée pendant le fix).

### Livraison P194 — 2026-12-01 20:12 UTC — prerelease `v0.0.82_ot_beta` republiée

Commit `5933fb2`, tag annoté recréé sur celui-ci (ancien tag+release
supprimés par `gh release delete v0.0.82_ot_beta --yes --cleanup-tag`, push
`origin master v0.0.82_ot_beta` sans `--tags`), CI push-tag `46733387610`
verte (debug 324,3 Mo / release 313,2 Mo, `check_apk` « chaîne APK conforme ✓
» avec le garde-fou P193). Assets re-téléchargés et **vérifiés** :
`check_apk.py` 0 erreur sur les deux APK + `apksigner`
(`CN=OpenWebUI Android, O=FredSources`, SHA-256
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`).
`v0.0.82_beta` jamais touchée ; `v0.0.81` reste *Latest*.

### P195 — 2026-12-02 08:00 UTC — erreur HTTP 500 de run_command (/execute) sur appareil

Reproduction après republication P194 de la beta : l'utilisateur signale
« reste l'erreur 500 sur l'exécution de commande » : `run_command` poste
`POST /execute` et reçoit `{"error": "HTTP error 500: Internal Server Error"}`.

Reproduction locale fidèle (`scripts/repro_p500.py`, serveur réel uvicorn +
rootfs Debian réel `p192-ch0ec4ph` + proot embarqué, `pty.openpty` patché en
échec comme le cas appareil P166) : **HTTP 500, trace** `main.py:1884 execute
→ create_runner → runner.py:220 PtyRunner.__init__ → pty.openpty() OSError:
out of pty devices`.

Cause racine — asymétrie PTY entre le terminal et run_command :
`/api/terminals` protège `pty.openpty()` par `try/except OSError → repli
sans PTY` (backend=pipe, P166, l.2389-2438 main.py) ; `/execute` passait par
`create_runner` dont `_PTY_AVAILABLE` n'est qu'un test d'import (toujours
True sur Linux) → `PtyRunner` construit sans sonde runtime → sur l'appareil
(« Out of PTY devices » P166, SELinux, limite de sessions) l'exception
remontait non gérée → FastAPI 500. `test_p194.py` ne mentionnait `run_command`
que dans sa docstring : le chemin `/execute` n'était jamais exercé par la
suite 36/36, d'où la régression invisible.

Correctif (`src/open_terminal/utils/runner.py`, `create_runner`) —
le PTY reste le chemin PRÉFÉRÉ :
1. **Repli pipe à l'exécution** : `PtyRunner` essayé en premier ; sur
   `OSError` (openpty refusé), repli `PipeRunner` — même contrat que le
   backend=pipe du terminal (P166) — avec journal direct Android en ERROR
   (piège P190 : le logger open_terminal filtre les WARNINGs) ;
2. **Shell proot = `OPENWEBUI_ANDROID_SHELL`** au lieu de `/bin/bash` codé en
   dur (fallback `/bin/bash`) : P179 — le rootfs Debian est usrmerge
   (`/bin` → `usr/bin`) et le proot embarqué ne résout pas ce lien sur
   l'appareil ;
3. **PATH Debian forcé** (`_DEBIAN_PATH`) sous proot comme le fait le
   terminal interactif (P176/P184) : le PATH bionic hérité
   (`/product/bin:/system/bin…`) rend les binaires du rootfs invisibles.

Tests passés :
- `test_p194.py` **30/30** (24 P194 + 6 nouveaux P195 : marqueurs
  structurels, « PTY refusé → PipeRunner (pas de raise) », « PTY disponible
  → PtyRunner conservé ») ;
- `scripts/repro_p500.py` : PTY en échec → **HTTP 200** (avant : 500) avec
  sortie « Test terminal OK » via le repli pipe (statut `running` au bout de
  20 s sur hôte proot imbriqué lent = artefact d'environnement, le polling
  `/execute/{id}/status` suit) ;
- `scripts/test_fm.py` : ajout d'un assert E2E `run_command` 200 dans la
  section 5 (pty patché) ;
- proot réel + rootfs réel : `whoami`→root, `pwd`→/root/work, exit 127 si
  binaire absent (python3 non inclus dans le mini-Debian : `python3 --version`
  renverra normalement « command not found », pas une erreur serveur).

À faire — cause du refus PTY sur l'appareil : lire les marqueurs P190/P195
(`serveur.log`) : existence de `/dev/ptmx` / `/dev/pts`, errno exact du
repli. Selon la cause (devpts absent, SELinux, EMFILE), tenter de rendre le
PTY réellement disponible ; le repli pipe reste le filet en attendant.

### Règle de classification des releases CI (P195/CI) — 2026-12-02 15:25 UTC

`build-apk-submodule.yml` : la release créée par `softprops/action-gh-release`
est désormais classée selon trois classes exclusives du nom de tag :

- `*_beta` → **prerelease** (jamais « Latest ») — comportement antérieur ;
- `*_draft` → **draft** (jamais publié, jamais « Latest ») — nouveau ;
- sinon (ex. `v0.0.81`) → **release stable** définie « Latest ».

Détail d'implémentation : `draft: contains(github.ref_name, '_draft')` ;
`prerelease` porte une garde `&& !contains('_draft')` car GitHub interdit
draft ET prerelease simultanés (si un tag contenait les deux motifs, draft
l'emporte) ; `make_latest` est réservé aux tags sans `_beta` ni `_draft`
(GitHub : drafts et prereleases ne peuvent pas être Latest).
Ce changement ne s'applique qu'aux runs suivants : le run `46913308997`
(republication P195, workflow chargé avant l'édition) publie la release en
prerelease comme attendu.

### Livraison P195 — 2026-12-02 15:27 UTC — prerelease `v0.0.82_ot_beta` republiée

Commit `8578f9d`, tag annoté recréé sur celui-ci (ancien tag release P194
supprimés par `gh release delete v0.0.82_ot_beta --yes --cleanup-tag`, push
`origin master v0.0.82_ot_beta` sans `--tags`), CI push-tag `46913308997`
verte (debug 324,3 Mo / release 313,2 Mo, `check_apk` « chaîne APK conforme ✓
» avec garde-fous P193 + P195 bytecode). Assets re-téléchargés et **vérifiés** :
`check_apk.py` 0 erreur sur les deux APK + `apksigner verify` EXIT=0
(release : `CN=OpenWebUI Android, O=FredSources`, SHA-256
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`
identique à P194). Empreintes des APK livrés :
debug `001b2b352f092a0eea46c7065be515bcc0ab506353e41f18b853e00c9c366372`,
release `284da96e9a834cad05fc89b4187bd60dcabb0b6f4b01c5e3cb56d60ee33bf2d9`.
`v0.0.82_beta` jamais touchée ; `v0.0.81` reste *Latest*.

Note : le run CI ayant chargé le workflow avant l'édition (cf. § P195/CI),
la release P195 suivait l'ancienne règle (prerelease) — comportement attendu.

À confirmer sur appareil : installer la beta P195, reproduire l'erreur
`run_command` (HTTP 500 précédent) → doit renvoyer HTTP 200 via le repli
pipe, puis lire les marqueurs P190/P195 dans `serveur.log` (existence de
`/dev/ptmx` / `/dev/pts`, errno exact du repli) pour statuer sur la cause
racine du refus PTY (devpts absent, SELinux, EMFILE) et tenter de rendre le
PTY réellement disponible ; le repli pipe reste le filet en attendant.


## 2026-12-02 16:30 UTC — P196 : retrait complet de l'outil Typst (D14 révoquée)

**Décision utilisateur** : l'APK ne doit plus embarquer le compilateur Typst
(`compile_typst`, `.typ` → PDF) ni les paquets `@preview` (9,5 Mo). Rebuild via
**CI + republication beta** uniquement (pas de build local) ; `v0.0.81` reste
Latest et `v0.0.82_beta` demeure inchangée.

**Périmètre retiré** (justification de chaque changement) :

- Backend — patchs régénérés depuis l'amont vierge (submodule v0.13.5),
  reconstruits à l'identique (`apply_patches.sh --check` 0 échec, arbre de
  test vierge identique à `src/`) :
  - `27-tools__android_tools.py.patch` : `compile_typst` retiré du module
    (694 → 500 lignes), docstring ajustée ; `delete_note`/`list_tools`… conservés ;
  - `28-tools__builtin.py.patch` : `compile_typst` retiré de l'import ;
  - `33-utils__tools.py.patch` : import + bloc P28 d'enregistrement
    (`ENABLE_TOOLS and is_builtin_tool_enabled('tools')`) retirés.
- Wheel `typst` : `requirements-min.txt` (l.105), `build-wheels.sh`
  (commentaire ABI3 + `build_one 'typst'`), `check_apk.py` (MODULES_PIP +
  docstring) — objet de contrôle supprimé car la wheel n'est plus embarquée
  (contrôle affaibli justifié : vérifier à l'inverse l'absence de la wheel).
- Assets : dossier `typst/` (6 paquets `@preview` : cetz, fletcher, h-graph,
  ilm, merman, oxifmt) supprimé du dépôt (`git rm -r`, −9,5 Mo) et de
  `app/build.gradle` (`assets.srcDirs`).
- Java : `MainActivity.prepareTypstPackages()` (Javadoc D14 incluse) + son
  appel dans `startPythonServer()` retirés ; `countAssets()`/`deleteRecursive()`
  CONSERVÉS (utilisés par frontend / mini-Debian / données).
- Cache : variable `TYPST_CACHE_DIR` retirée de `android_main.py`,
  `scripts/env.sh`, `scripts/setup-env.sh` (correctif D14 devenu sans objet).
- Tests : `scripts/test_p124.py` supprimé (aucun appel dans .sh/.yml/.py).
- CI : ligne `TY=…` + ligne « | Typst | … » du corps de release retirées du
  workflow `build-apk-submodule.yml`.
- CONSERVÉ à dessein : la catégorie « Typst » de l'arbre de fichiers `/fm`
  (P109, générique), la documentation Typst du projet (hors APK).

**Documentation** : `docs/maintenance.typ` réécrite — section « Outil Typst
intégré — gestion des fichiers » remplacée par « Outil Typst retiré (P196) »,
lignes P11/P126 annotées du retrait, tables (wheels, fonctions, pièges,
versions) nettoyées, contrôle de non-régression du patch 27 conservé ; PDF
recompilé sans warning. `environnement.typ` : aucune référence à ajuster.
`PATCHES.md` : lignes P11/P126 annotées du retrait, entrée « Dépendances
retirées » complétée (wheel `typst`). `todo.md` : tâche P196 ajoutée,
ligne D14 annotée de la révocation.

**Livraison** : commit + push master, recréation du tag `v0.0.82_ot_beta`
(delete release+tag d'abord, jamais `--tags`), CI verte, vérification des
assets publiés (`check_apk` sans typst, `apksigner`
CN=OpenWebUI Android O=FredSources, SHA-256), `v0.0.81` reste Latest,
`v0.0.82_beta` intacte.

## 2026-12-02 17:27 UTC — Promotion `v0.0.82` en release STABLE (P196, décision utilisateur) — betas de la série retirées

**Contexte** : le retrait Typst (P196) avait été livré en prerelease
`v0.0.82_ot_beta` (re-tag sur `b26cdf1`, CI `46928554086` verte, assets
vérifiés, corps de release sans ligne Typst). Décision utilisateur
(17:2X UTC) : passer cette version en **release stable `v0.0.82`** puis
**retirer les prereleases de la série 0.0.82**.

**Actions** :

- Tag annoté `v0.0.82` créé sur `b26cdf1` (`5680628035e9072cf5aeb19f4bbfdbe88613f454`),
  poussé — CI `46933173783` déclenchée (push tag `v*`).
- Regex de la CI (2db931e) : tag sans `*_beta` → release **stable**, mise à
  jour du **Latest** (v0.0.81 → v0.0.82).
- Prereleases supprimées (releases GitHub + tags distants + tags locaux) :
  `v0.0.82_beta` (était sur `22f9b96`) et `v0.0.82_ot_beta` (était sur
  `8124e82`). La série 0.0.82 ne porte plus qu'un seul tag : `v0.0.82`.
- Documentation : `docs/maintenance.typ` (ligne P11 + section « Outil Typst
  retiré ») actualisée de `v0.0.82_ot_beta` → `v0.0.82` (mention de la
  prerelease et de la stabilisation), PDF recompilé sans warning
  (1 174 393 o). `todo.md` : case promotion actualisée (betas supprimées),
  validation appareil rebaptisée sur la stable.

**En attente** : CI `46933173783` (stable) → vérifier : release stable
(Latest), assets `check_apk` sans typst + `apksigner`
CN=OpenWebUI Android O=FredSources + SHA-256, body de release sans ligne
Typst. Puis commit de suivi + push master.

## 2026-12-02 18:45 UTC — v0.0.82 stable : suppression du « storage », SAF → /root, HOME invité = /root (P197), garde machine réelle

**Contexte (décisions utilisateur)** :
- « Je ne veux plus de storage » dans `rootfs/root` : seul `work` reste.
- « le saf pointe sur /root » : la racine SAF = `rootfs/root` (home du
  mini-Debian) dans tous les cas.
- « la variable home pour toutes les applications dans le terminal sera
  /root » (P197) — mais uniquement quand le terminal est réellement ACTIVÉ
  dans la configuration Open WebUI (P172) : « attention il peut y avoir un
  environnement proot mais pas activer… no juste pas active dans la
  configuration openwebui ». Le signal « terminal actif » = activation réelle
  (`OPENWEBUI_ANDROID_MACHINE_ENABLED != "0"`, passé à « 1 » seulement quand le
  port 8889 écoute), et non la simple présence d'`OPENWEBUI_ANDROID_PROOT`
  posée au démarrage même si le terminal n'est jamais ouvert.

**Actions** :
- **Cohérence répertoires v0.0.82** : une seule zone de jonction = `work`
  (`rootfs/root/work`) ; `storage` disparaît partout — création, bind, SAF,
  variables d'environnement, textes des deux docs. Racine SAF =
  `rootfs/root` (home invité) dans tous les cas.
- **Java v0.0.82** : `MiniDebianStorage.java` réécrit (`return new File(rootfs,
  "root")`, notice LISEZ-MOI supprimée, plus de `FileWriter`) ; `MainActivity`
  fallback `ensureMiniDebianStorage` → `rootfs/root` ; `MiniDebianDocuments
  Provider` : racine `rootfs/root`, messages « racine du mini-Debian non
  supprimable » / « hors du home mini-Debian ».
- **Patch 07 open-terminal régénéré (E7'')** : `env.py` — garde P191/P197
  calquée sur l'activation machine : nouvelle fonction
  `_android_terminal_actif()` lit `OPENWEBUI_ANDROID_MACHINE_ENABLED` (P172)
  comme `_force_machine_connection` (`get(..., "1") != "0"`) ; les réglages
  invité (TMPDIR=/tmp, HOME=/root) ne s'appliquent QUE si proot est armé ET la
  machine active. Cas limite boot : « 0 » posé dans `android_main.py` tant que
  8889 ne répond pas, « 1 » par `_activer_machine_locale()`.
- **runner.py intact (seul env.py régénéré par le patch 07)** : toujours
  `_ANDROID_WORK`, plus aucune référence `_ANDROID_STORAGE` ; le bind work
  historique n'existe que pour un work EXTERNE (`_dans_rootfs`).
- **Patchs backend 08/09/10/11 régénérés** (bannière `/fm` + textes sans
  `/root/storage`) : la bannière était introduite par le patch 08 (pas S07) —
  régénération par diff réel, `apply_patches.sh` reconstruit `src == S11p`.
- **check_apk.py — contrôle inversé (évolution justifiée, règle « évolution
  justifiée »)** : l'ancien contrôle exigeait la PRÉSENCE
  d'`OPENWEBUI_ANDROID_STORAGE` dans `android_main.pyc` ; il exige désormais
  son ABSENCE (un ancien APK avec le marqueur créerait un `/root/storage`
  fantôme alors que les patchs du dépôt l'ont supprimé) + nouvelle constante
  `_P197_GUEST_HOME` dans `open_terminal/env.pyc`. Aucun contrôle existant
  assoupli.
- **Tests adaptés et repo** : `scripts/test_p171.py` (SAF `new File(rootfs,
  "root")`, messages home, absence `OPENWEBUI_ANDROID_STORAGE`, garde
  `_android_terminal_actif`), `scripts/test_p194.py` (docstring sans storage,
  suppression `_ANDROID_STORAGE`, nouveau check « aucun bind /root/storage »),
  `scripts/repro_p500.py` (plus de mkdir storage ni de variable storage,
  ajout `OPENWEBUI_ANDROID_MACHINE_ENABLED='1'`). Rejoués sous `.venv313` :
  `test_p171` ✓, `test_p194` ✓ (24 cas), `test_p154` ✓ (v0.0.82),
  `test_p159` ✓ (8 routes /fm + garde-fous APK). Aucun process python restant
  après coup.
- **Docs** : `docs/maintenance.typ` — sections P167 (volume exécutable),
  P194 (confinement : work seul, storage supprimé), P171/P173 (SAF home),
  P175 (libellé conservé, chemin `rootfs/root`), + nouvelle section
  « HOME de l'invité = /root (P197) » (garde machine, cas limite boot) ;
  `docs/minidebian-android.typ` — schéma mermaid (work seul), sections
  données/binds/SAF/home, liste des contrôles check_apk. PDF recompilés sans
  warning, `.txt` (hors git) régénérés pour la vérification grammaire.

**Vérifications** : `apply_patches.sh --check` : 0 appliqué(0), 57 déjà,
0 échec ; reconstruction vierge == src ✓ ; `grep /root/storage` : plus aucune
occurrence dans `src/` ; py_compile de tous les scripts touchés OK.

**En attente** : build local APK v0.0.82 (optionnel, sinon CI), validation
appareil, commit + push master, re-tag annoté `v0.0.82` sur le nouveau commit,
CI verte, vérification assets `check_apk` (sans typst, contrôle storage
inversé, P197) + apksigner + SHA-256, `v0.0.82` Latest, `v0.0.81` conservée.

## 2026-12-02 19:49 UTC — v0.0.82 stable republiée avec le batch storage/SAF/HOME : CI verte, vérifications complètes

- Commit `8f0ccd0` poussé sur master (retrait storage, SAF → `/root`, HOME
  invité P197, patchs régénérés, check_apk inversé, tests et docs).
- Tag annoté `v0.0.82` recréé sur `8f0ccd0` après suppression du tag distant
  (jamais `--tags`), push `origin master v0.0.82` → CI `46954056274`
  **success** (2026-12-02T19:44:45Z).
- Vérifications post-CI :
  - release `v0.0.82` **Latest** ; `v0.0.81` conservée ; aucune prerelease
    0.0.82 résiduelle (série 0.0.82 = stable unique) ;
  - assets `OpenWebUI_Android-0.0.82-debug.apk` (286 424 806 o) et
    `OpenWebUI_Android-0.0.82-release.apk` (275 779 469 o) ;
  - `scripts/check_apk.py` sur la release : **0 erreur** (fin : « OK : chaîne
    APK conforme ✓ ») — sans typst (P196), storage absent (contrôle inversé),
    constantes P191/P197 présentes dans `open_terminal/env.pyc` ;
  - `apksigner verify --print-certs` : `Signer #1 certificate DN:
    CN=OpenWebUI Android, O=FredSources`, EXIT=0 ;
  - SHA-256 : debug `ef664af7…afbb8`, release `951bfa7a…b25310b` ;
  - corps de release sans ligne « Typst ».
- `todo.md` : tâche batch v0.0.82 complétée, promotion P196 finalisée,
  vérification post-release cochée. Commit de suivi + push master à faire.

## 2026-12-02 21:03 UTC — P198 : fallback machine → code interpreter, mise à jour de la release v0.0.82

- Diagnostic : quand la machine `embedded-open-terminal` est désactivée, elle
  disparaît de `GET /machines` (filtrage `enabled` côté backend), mais le
  frontend conserve `$selectedMachineId` et l'envoie encore (`machine_id`) →
  `find_machine_connection` renvoie `None` → 503 « Machine … not found ».
  L'exclusion mutuelle de conception (`if (defaults.machineId)
  defaults.codeInterpreterEnabled = false`) empêchait alors `execute_code`
  (Pyodide) d'être injecté : plus aucun outil d'exécution.
- Correctif **frontend uniquement**, `patches/frontend/11-machine-fallback.svelte.patch`
  (4 hunks dans `Chat.svelte`) : purge de `selectedMachineId` quand la machine
  n'est plus dans la liste chargée, repli de `defaults.machineId` uniquement si
  `isMachineAvailable()`, anti-réintroduction au changement de modèle, garde
  défensive au payload (`machine_id` émis seulement si `$machines` est encore
  `null` ou si la machine est disponible). Machine active : comportement amont
  inchangé (code interpreter coupé, `run_command`/FS) ; machine coupée :
  bascule sur `features.code_interpreter = true` → builtin `execute_code`
  (Pyodide). Aucun changement backend, le 503 n'est simplement plus déclenché.
- Patch validé sur source vierge (`git checkout` du fichier puis `patch -p1`
  depuis `vendor/open-webui/src`, 19 insertions / 3 suppressions),
  `apply_patches.sh --check` : **58/58 déjà appliqués, 0 échec**.
- **Version maintenue à 0.0.82** (décision utilisateur : mise à jour de la
  release existante, pas de nouvelle version). Aucune modification de
  `app/build.gradle`, du pied de page `/fm` ni des garde-fous de version ;
  `check_apk.py` reste sur « 0.0.82 présent, 0.0.81 absent ».
- `scripts/test_p160.py` : assertion obsolète corrigée (`"/bin/bash", "-lc"` →
  `[_shell, "-lc"]`), alignée sur P179 (`OPENWEBUI_ANDROID_SHELL`) — même
  intention de contrôle, aucun affaiblissement.
- Vérifications : `py_compile` OK ; `test_p154`, `test_p159`, `test_p160`
  verts ; `docs/maintenance.typ` section P198 + PDF recompilé, contrôle
  grammatical (hunspell/Grammalecte et relecture) sans correction nécessaire.
- Livraison : commit racine + push master, tag annoté `v0.0.82` déplacé sur le
  nouveau commit (suppression puis recréation, jamais `--tags`), CI republie la
  même release avec assets écrasés (`overwrite_files`), `v0.0.81` conservée.

## 2026-12-02 21:25 UTC — P199 : notes de release avec diff depuis la dernière release

- Exigence utilisateur : toute release doit publier dans ses notes le **diff
  entre la dernière release existante et la version courante** ; si une release
  est effacée pour déplacer le tag, la même règle s'applique (base = ancien
  commit de la même version).
- Workflow : `actions/checkout` passe en `fetch-depth: 0` (nécessaire pour
  `git describe` et `git log BASE..HEAD`). L'étape « Corps de release »
  produit désormais : composants embarqués, **« Modifications depuis <base> »**
  (`git log --no-merges`, 100 commits max), bilan `git diff --shortstat`,
  lien GitHub `compare/<base>...<tag>` et SHA du commit publié.
- Base normale : `git describe --tags --abbrev=0 HEAD^` (dernier tag
  atteignable avant le commit publié). Tag déplacé : annotation
  `Remplace: <ancien sha>` (le SHA est relevé avant la suppression du tag),
  parsée par le workflow ; la base devient cet ancien commit, le corps annonce
  « tag déplacé ». Même commit : message explicite « Aucun changement de
  code… » au lieu d'une liste vide.
- `scripts/test_p199.py` : rejoue l'étape extraite du YAML sur trois dépôts
  git temporaires (release normale, tag déplacé, même commit) — vert.
- `scripts/test_p170.py` : assertions de classification périmées depuis P195
  (`_draft`) corrigées, plus contrôles `fetch-depth: 0` et présence de la
  section de diff ; même intention, aucun affaiblissement.
- Documentation : section « Notes de release : diff depuis la dernière release
  (P199) » dans `docs/maintenance.typ` (convention `Remplace:`, commande de
  tag), PDF recompilé et relu.
- Release courante `v0.0.82` (tag déplacé) : après la CI, les notes publiées
  seront complétées manuellement avec le diff `8f0ccd0..c32e89b` (ancien tag
  → nouveau), faute d'annotation `Remplace:` sur le tag déjà poussé.

## 2026-12-02 21:40 UTC — v0.0.82 : tag déplacé avec annotation `Remplace:` (notes avec diff)

- La release publiée à 21:13 (commit `c32e89b`) portait encore les notes
  générées par l'ancien workflow : pas de section de diff.
- Le tag `v0.0.82` est déplacé sur `4f4a5ac` (P199, workflow + tests + doc)
  avec l'annotation `Remplace: 8f0ccd0…` : la base du diff est le commit de la
  dernière release réellement diffusée pour cette version (P197), pas la
  release d'avant (`v0.0.81`) ni la reconstruction intermédiaire.
- La CI `46972287638` republie la même release : le nouveau workflow
  (`fetch-depth: 0`) génère automatiquement « Modifications depuis commit
  8f0ccd0 (release précédente v0.0.82, tag déplacé) » avec les commits
  P198 + P199, le bilan `git diff --shortstat` et le lien `compare/`.
  Aucune édition manuelle des notes n'est donc nécessaire.
- `v0.0.81` reste intacte ; aucun `git push --tags`.

## 2026-12-02 21:50 UTC — v0.0.82 : vérification de la release republiée

- CI `46972287638` (tag `v0.0.82` sur `4f4a5ac`) : **verte** en 7 min.
- Notes publiées : section « Modifications depuis commit `8f0ccd0` (release
  précédente `v0.0.82`, tag déplacé) » avec les commits `18944cd`, `c32e89b`,
  `4f4a5ac`, le bilan `11 files changed` et le lien
  `compare/8f0ccd0…v0.0.82`. La règle demandée est donc appliquée à la
  release en cours sans édition manuelle.
- Notes automatiques GitHub (`generate_release_notes`) désactivées : elles
  ajoutaient un second « Full Changelog » (`v0.0.81…v0.0.82`) contredisant la
  base du tag déplacé. Le corps actuel a été nettoyé en conséquence
  (`gh release edit`), et le workflow ne les génère plus pour les tags futurs.
- Assets vérifiés : `sha256` du release APK conforme au digest publié
  (`8d32ea8e…`), signature `CN=OpenWebUI Android, O=FredSources`, `versionName
  = 0.0.82` (manifeste), patch `11-machine-fallback.svelte.patch` appliqué
  pendant le build (log CI). `v0.0.82` reste « Latest », `v0.0.81` intacte.

## 2026-12-05 11:06 UTC — v0.0.83_beta : démarrage, embedding, journaux (P200/P201)

Demande utilisateur : « au redémarrage après fermeture de l'app, revenir sur
l'interface Open WebUI (et non /fm) ; retirer du choix du moteur d'embedding le
mode par défaut (Default SentenceTransformers) » ; puis, en cours de route :
« parfois je vois des logs malgré le fait qu'il soit désactivé, vérifie ».
Décision : nouvelle prerelease **v0.0.83_beta** (la stable `v0.0.82` reste
« Latest »). Aucun garde-fou affaibli, `apply_patches.sh` doit rester vert.

### P200a — retour sur Open WebUI après fermeture

- `MainActivity` ne persiste plus `last_fm_url` (`onPageFinished` n'écrit
  rien) ; le lancement à froid charge toujours `APP_URL`. L'ancienne clé est
  purgée au changement de versionCode.
- Le bouton « Redémarrer l'application » conserve le comportement P169 : il
  pose `resume_url` juste avant de relancer le processus ; `MainActivity`
  consomme cette valeur une seule fois (`.remove("resume_url")`) et la valide
  (`startsWith(APP_URL + "/")`), sinon retour au chat.
- `test_p169` vérifie l'absence de toute lecture/écriture de `last_fm_url`, la
  présence de `resume_url` pour la seule relance explicite et son effacement.

### P200b — plus d'embedding local dans l'UI

- `patches/frontend/08-Documents.svelte.patch` régénéré depuis la source
  vierge (5 hunks) : retrait de l'option `value=""`
  « Default (SentenceTransformers) » du moteur d'embedding, retrait du bouton
  de téléchargement local (`updateEmbeddingModel.label`) et du traitement
  `e.target.value === ''` ; un avertissement invite à choisir OpenAI, Ollama
  ou Azure OpenAI. Même retrait pour le rerank local (décision P132 perdue à
  la reconstruction v2), avec avertissement.
- Aucun backend modifié (le mode `USE_SLIM` n'est pas forcé) : seules les
  options impossibles disparaissent de l'UI.
- `test_p200` contrôle l'absence des options, des modèles locaux et du
  téléchargement, la présence des avertissements et les 2 retraits versionnés.

### P201 — journaux réellement coupés

- Cause de la fuite : `MainActivity.journalConsole` (capture de la console
  WebView, P135/P143) écrivait directement dans `data/logs/exec.log` sans
  consulter `OWUI_LOGS` ; seul le Python (`android_logs._ecrire`) respectait
  le réglage. D'où des lignes `console.*` résiduelles après désactivation.
- Correctif : helper `journauxFichierActifs()` qui relit `data/openwebui.env`
  (même défaut `off`, mêmes valeurs d'arrêt que Python), avec cache par
  `lastModified()` pour un basculement immédiat sans I/O par ligne ;
  `journalConsole` s'arrête avant d'ouvrir le fichier.
- L'historique déjà écrit reste consultable/effaçable (« Vider ») : la
  désactivation coupe les nouvelles écritures, pas l'archive. `test_p201`
  vérifie le défaut, les valeurs, le cache et l'ordre du contrôle.

### Version et tests

- `versionName '0.0.83_beta'`, `_FM_VERSION` et trace P101 alignés,
  `check_apk.py` exige `0.0.83_beta` et l'absence de `0.0.82` ;
  `test_p154/p159/p160` réalignés.
- `test_p169` : plusieurs assertions étaient périmées depuis P194 (storage
  supprimé) — réalignées sur `/root/work`, `OPENWEBUI_ANDROID_WORK`, le
  fallback `rootfs/root` et `_purge_rootfs_sauf_work` (justification écrite
  dans le test). Aucun contrôle affaibli.
- `docs/maintenance.typ` : section P200/P201, PDF recompilé.

## 2026-12-05 11:18 UTC — v0.0.83_beta publiée et vérifiée

- Commit `8cc2a0b`, tag annoté `v0.0.83_beta` poussé **nommément** (jamais
  `--tags`). CI `47513070736` : **verte**.
- Release `v0.0.83_beta` : `isPrerelease=true`, `isDraft=false`, **jamais
  `Latest`** ; `v0.0.82` reste la release stable `Latest`.
- Notes : section « Modifications depuis v0.0.82 » (commits `e72c299`,
  `f4ac794`, `8cc2a0b`), bilan `git diff --shortstat` et lien
  `compare/v0.0.82...v0.0.83_beta` — la règle P199 s'applique sans édition
  manuelle (pas de second « Full Changelog »).
- Assets : `OpenWebUI_Android-0.0.83_beta-debug.apk` et
  `…-release.apk` publiés ; `check_apk.py` a validé l'APK en CI
  (version `0.0.83_beta` dans `android_fm.pyc`, absence de `0.0.82`).
- `v0.0.81` et `v0.0.82` intactes ; aucun tag déplacé.

## 2026-12-07 — Audit de divergence : les modifications d'Open WebUI minimisées (P202/P203)

Demande : « Fait un audit du projet. Donne moi les axe d'amélioration,
minimiser les modification d'openwebui tout en maintenant l'ensemble des
éléments demandés », puis « Fait tous les axes, puis effectue les tests, ok
pour SearXNG ». Audit mesuré, puis réduction exécutée en un seul lot.

### Mesures (avant → après)

| | avant | après |
|---|---|---|
| patchs au total | 61 | 43 |
| patchs « nouveau fichier » (code du fork) | 14 | 0 |
| fichiers amont modifiés / hunks | 32 / 112 | 31 / 100 |
| lignes amont remplacées | 168 | 165 |
| patchs avec fuzz de contexte | 5 | 0 |
| copies de la version à mettre à jour | 7 | 1 |
| correctifs prêts pour l'amont | — | 10 |

Le tableau de la doc (`§ Divergences avec l'amont`) annonçait 19 fichiers /
57 hunks / 540 lignes : il était périmé, réaligné.

### P202 — le code du fork sort des patchs (−14 patchs)

`android_fm.py` était livré en SEPT patchs empilés (02 + 06, 07, 08, 09, 10,
11 — un patch modifiant un fichier créé par un autre). Les fichiers propres au
fork sont maintenant de simples fichiers : `patches/complements/open_webui/`
(`android_fm.py`, `android_logs.py`, `android_search.py`,
`tools/android_tools.py`, `retrieval/vector/dbs/{local,none}.py`, stubs Alembic)
et `patches/frontend/files/lib/android/pyodide-files.ts`, copiés par
`apply_patches.sh`. Principe : un patch modifie l'amont, un fichier du fork ne
le modifie pas.

- garde-fou ajouté : `poser_complements` refuse une copie qui écraserait un
  fichier existant dans l'amont (collision de nom à la prochaine montée,
  ex. `migrations/__init__.py` qu'Open WebUI créerait un jour) ;
- `--check` devient un contrôle EXACT : reconstruction à neuf (source vierge +
  patchs + compléments) comparée fichier par fichier à l'arbre courant. Les
  trois fausses alertes de `patch --dry-run` (« appliquerait : 02… », deux
  « ÉCHEC » annulés par la reconstruction P193) disparaissent avec le
  diagnostic qu'elles occasionnaient ;
- `scripts/regen_patch.sh <patch> <fichier>` régénère un patch comme diff exact
  entre source vierge et `src/` : les 5 patchs backend et 3 frontend qui
  s'appliquaient avec un contexte décalé (fuzz) sont régénérés, plus aucun
  `.orig` n'est produit.

### P203a — valeurs par défaut par environnement (−4 patchs)

`config.py` (2 défauts), `env.py`, `config/extraction_defaults.py` et le patch
frontend `09-WebSearch.svelte` ne modifiaient que des VALEURS par défaut. Ces
valeurs sont posées par `android_main._prepare_env()` (comme `DATA_DIR`,
`AUDIO_STT_ENGINE`, etc.) : `VECTOR_DB=local`, `WEBSOCKET_SERVER_PING_TIMEOUT`,
`MINERU_API_MODE/URL`, `TIKA_SERVER_URL`, `DOCLING_SERVER_URL`, plus
`WEB_SEARCH_ENGINE=searxng` + `SEARXNG_QUERY_URL` locale. Surchargeables par
`data/openwebui.env` et par l'interface, comme avant.

Effet visible accepté par l'utilisateur (« ok pour SearXNG ») : le moteur de
recherche s'appelle « SearXNG » (moteur amont) au lieu de
« embedded-searxng » (moteur inventé + alias backend + patch frontend). La
migration `_force_config_value` réécrit les bases anciennes
(`embedded-searxng`, typo `embeded-searxng`) et ne touche jamais à une URL
choisie à la main — testé (`test_p158`).

Constat de suite de tests : les tests qui importent `open_webui.config`
héritaient du défaut « local » du patch retiré ; ils déclarent désormais
`VECTOR_DB="local"` (ce que fait `_prepare_env` sur l'appareil) — même
mécanisme que l'application, aucun garde-fou affaibli.

### P203b — traces de diagnostic retirées de l'amont (−4 hunks, ~70 lignes)

`socket/main.py` : le wrapper `_p104_send_packet`, les logs P104 d'auth/disconnect
et les blocs P99/P104 de `get_event_call` ont été posés pour résoudre des
incidents clos (P99/P104/P105). Les correctifs de comportement restent :
conversion octets → liste (P105) et reprise de session (P84).
`tools/builtin.py` : l'ajout du journal SearXNG dans le message d'erreur de
`search_web` sort aussi (l'onglet SearXNG de /fm montre déjà ce journal).

### P203c — patch mort et doublon

- `tools/knowledge_fs.py` : le patch de repli `re2` → `re` ne s'exécutait JAMAIS
  (le shim `patches/complements/re2.py` rend l'import `re2` réussi) — retiré ;
- `models/knowledge.py` : `_norm` et `_fold_sql` étaient écrites deux fois
  (P48/P55) ; elles sont dans `open_webui/android_search.py` et l'amont appelle
  `filtre_jetons` (diff amont 78 → 38 lignes). Test de comportement inchangé
  (jetons, accents, tirets/espaces) dans `test_p202` (structure) et
  `test_p158` (migration).

### P203d — version en source unique

Le numéro de livraison vivait dans 7 fichiers (P160 : trace P101 oubliée →
run 45916306148 rouge). Source unique : fichier `VERSION` à la racine, lu par
`app/build.gradle` (`file("${rootDir}/VERSION")`), par `scripts/build.sh`,
écrit dans `open_webui/_android_version.py` par `apply_patches.sh`, lu par le
pied de page `/fm` et vérifié par `check_apk.py` contre le fichier courant
(aucune copie à oublier ; `gradle help` valide l'expression).

### Garde-fous APK réalignés (justification écrite, règle du 2026-11-08)

- `embedded-searxng` dans le JS compilé : contrôle RETIRÉ parce que le marqueur
  n'existe plus (moteur amont utilisé). Remplacé par un contrôle backend
  (`SEARXNG_QUERY_URL` présent dans `android_main.pyc`) ; le marqueur P188
  prouve toujours que les sources Svelte patchées ont été recompilées ;
- version du pied de page : le contrôle « nouvelle présente ET ancienne absente »
  est remplacé par la comparaison de `_android_version.pyc` avec le fichier
  `VERSION` — plus strict (un artefact daté ne passe plus), pas plus faible ;
- aucun autre contrôle n'est touché.

### Axes suivants livrés

- `upstream/` : 10 correctifs d'intérêt général applicables sur la source
  vierge (imports différés ldap3/MCP/black, `/tmp` en dur, OCR PDF optionnel,
  message d'erreur de recherche web, contenu principal d'une page, recherche
  mémoire et de fichiers par jetons, repli machine) + `README.md` avec titres
  et descriptions de PR. Les PR ne sont pas ouvertes (compte GitHub requis) ;
- CI : `scripts/run_static_tests.sh` lancé dès la reconstruction des sources,
  avant le build (19 tests sans dépendance, PyYAML installée par le lanceur) ;
- `scripts/test_p202.py` rejoue tout l'audit ; `test_p151/p154/p155/p158/p159/
  p160/p169/p187/p188/p200` réalignés (références aux patchs déplacées vers les
  fichiers du fork, version lue dans `VERSION`, défauts par environnement).

### Validations

`test_p202` vert (patchs sans fuzz, upstream applicables, version unique),
`test_p154/p155/p158/p160/p200` verts, `gradle help` OK, `apply_patches.sh`
réel + `--check` : arbre identique à la référence (493 fichiers backend,
1 078 fichiers frontend). Suite complète et documentation recompilée ci-après.

### Piège amont trouvé pendant l'audit : STATIC_DIR vidé à l'import

À l'import de `open_webui.config`, l'amont *vide* `STATIC_DIR` (tous les
fichiers de premier niveau) puis le repopule depuis `FRONTEND_BUILD_DIR/static`
— mécanisme Docker de rafraîchissement des assets. Les tests qui importent
`open_webui.config` effaçaient donc `src/open_webui/static/*.png` (et autres
fichiers générés), et `apply_patches.sh --check` signalait ensuite 15 fichiers
manquants. Correctif : les 11 tests concernés posent `STATIC_DIR` sur leur
répertoire temporaire (`TMP/static`) ; le contrôle `--check` reste exact et
l'arbre n'est plus dégradé par une suite de tests. Aucun comportement
d'application n'est touché (sur appareil, le rafraîchissement est celui de
l'amont, les sous-dossiers `static/xterm` et `static/swagger-ui` étant
préservés).

### Test `test_fm` : proot figé dans cette sandbox (pas une régression)

Environnement de travail : agent exécuté lui-même dans un conteneur proot
(Termux `proot-distro`). Les enfants `minidebian/proot` lancés par les tests
peuvent rester figés en « tracing stop » (`State: t`, survivent à `kill -9`),
et la sonde de `test_fm` bloque alors au dernier `rm` du fichier de test dans
le rootfs — alors que `uid=0`, `/tmp` collant 1777, `bash/apt/dpkg` et
l'écriture/lecture ont déjà réussi. Observé deux fois de suite, reproductible
après coup, impossible avant (la suite était passée deux fois, 84 s).

Traçage : `test_fm` est désormais borné par groupe de processus
(`start_new_session` + `killpg(SIGKILL)`) avec message explicite au lieu de
tourner indéfiniment — `subprocess.run(timeout=…)` tue puis attend, et attend
pour toujours un processus qui ne meurt pas. Le délai de démarrage du serveur
de test passe de 10 s à 60 s (trop court en charge). Aucune modification de
proot, du runner ni d'Open Terminal.

*Suite finale après ces deux durcissements : 38/38 tests verts, `test_fm`
compris* (la flotte de proot figés ayant fini par être purgée) et
`apply_patches.sh --check` vert.

### Confidentialité

Exemple d'aide `/fm` portant une adresse IP (`OLLAMA_BASE_URL : ex.
http://100.64.0.2:11434`) remplacé par un nom d'hôte neutre
(`http://ollama.lan:11434`), idem dans `test_p158` (`searxng-distant.example`) —
règle « aucune adresse IP, même locale, dans le dépôt ». Contrôle : aucune IP
privée dans les fichiers suivis ni dans les lignes ajoutées du diff.

## 2026-12-07 — Livraison v0.0.83_beta_ef4f93e

Demande : « version v0.0.83_beta_(id) ». L'identifiant retenu (choix
utilisateur) est le SHA du commit de l'audit, `ef4f93e` — la version porte donc
`0.0.83_beta_ef4f93e` : même base que `v0.0.83_beta` (déjà publiée le 2026-12-05,
qu'on ne déplace pas), suffixe de traçabilité. Le tag est posé sur le commit de
livraison (qui porte la mise à jour de `VERSION`) ; l'identifiant désigne
explicement le code audité `ef4f93e`.

- `VERSION` = `0.0.83_beta_ef4f93e` (source unique), `_android_version.py`
  régénéré, pied de page `/fm`, trace P101 et contrôles `check_apk`/tests
  suivent automatiquement ;
- classification de release inchangée : `_beta` → prerelease, jamais « Latest »
  (c'est `v0.0.82` qui reste « Latest ») ;
- validations : tests p154/p158/p159/p200/p201/p202 verts avec la nouvelle
  version, `apply_patches.sh --check` vert (reconstruction identique).

### CI `47926617918` : la nouvelle étape de tests a fait son travail

Première exécution de l'étape « Tests locaux » : **11 tests sur 20 en échec**,
tous pour la même cause environnementale — les tests créent leurs répertoires
temporaires dans `/tmp/opencode`, absent d'un runner GitHub neuf (choix du
projet : règle d'isolation, « hors /tmp/opencode transitoire »). Ce type
d'échec au démarrage de l'étape est exactement ce qu'on lui demandait de
détecter avant de builder. Correctif : `run_static_tests.sh` crée le dossier
avant de lancer les tests (aucune modification de test, aucun garde-fou
affaibli). Le tag `v0.0.83_beta_ef4f93e` est donc supprimé puis recréé sur le
commit corrigé (jamais `--tags`) — aucune release n'avait encore été publiée
pour ce tag.

### CI `47928365754` : 18/20 — deux tests exécutaient le proot arm64

L'étape de tests progresse : `/tmp/opencode` créé, 18 tests verts. Restaient
`test_p180` et `test_p181`, qui *exécutent* le binaire `proot` embarqué
(arm64 Android) — le runner GitHub est x86_64 : « Exec format error ».
Les deux tests jouent désormais leur partie statique partout et leur partie
dynamique seulement là où le binaire s'exécute (message « IGNORÉ » explicite,
sortie 0). Vérifiés ici en exécution complète (machine arm64) : verts.

## 2026-12-07 22:20 UTC — v0.0.83_beta_ef4f93e publiée et vérifiée

- CI `47929612173` (tag sur `bf5d3f0`) : **verte**. L'étape « Tests locaux »
  affiche *20 tests verts* sur le runner x86_64 (p180/p181 en partie
  dynamique ignorée avec message, comme prévu).
- Release `v0.0.83_beta_ef4f93e` : `isPrerelease=true`, `isDraft=false` —
  **jamais « Latest »** ; `v0.0.82` reste la release stable « Latest ».
- Notes : section « Modifications depuis v0.0.83_beta » (commits `f88a8b7`,
  `ef4f93e`, `9721dba`, `1a7d0c3`, `bf5d3f0`), bilan `git diff --shortstat` et
  lien `compare/v0.0.83_beta…v0.0.83_beta_ef4f93e` — règle P199, base = dernière
  release existante (le tag a été posé avant toute publication de cette version).
- Assets : `OpenWebUI_Android-0.0.83_beta_ef4f93e-debug.apk` (273 Mo) et
  `…-release.apk` (262 Mo) ; `check_apk.py` a validé l'APK en CI (version
  `0.0.83_beta_ef4f93e` = fichier `VERSION`, patchs et contrôles OK).
- `v0.0.82` et `v0.0.83_beta` intactes.

## 2026-12-07 — P204 : `resize_user_terminal` retiré des outils du modèle

Signalement : dans une conversation, l'outil `resize_user_terminal` échoue en
`404 No connected user shell`. Cause : Open WebUI construit les outils d'une
machine à partir de son schéma OpenAPI ; notre route interne
`POST /api/terminals/user/resize` (ajoutée pour l'iframe `/fm`) y figurait donc
comme outil. Un modèle n'a rien à redimensionner (la taille vient du `FitAddon`
d'xterm.js), et sans terminal de chat ouvert la route répond 404 — à raison.

Correctif : `include_in_schema=False` sur la route, dans
`patches/open-terminal/02-android-proot-main.patch` (régénération de
`src/open_terminal/main.py`). La route reste servie à l'iframe et à l'app ;
`read_user_terminal` et `send_user_terminal_input` restent exposés (filtrés par
disponibilité à la construction de la liste d'outils), donc le terminal natif
d'Open WebUI garde ses outils de lecture/saisie.

Contrôles : nouveau `scripts/test_p204.py` (statique, ajouté à
`run_static_tests.sh` — la CI le joue) et `scripts/test_p178.py` étendu
(`/openapi.json` sans l'opération, avec `output`/`input`, route masquée toujours
`200` sur session vivante). Suite complète : 39 tests.

## 2026-12-07 — P205 : toutes les versions externes dans les notes de release

Demande : « dans la liste des outils, mettre les versions de tous les projets
vendor, et Python aussi ; chaque produit externe doit avoir sa version notée ».
Le tableau « Composants embarqués » des notes de release ne citait qu'Open
WebUI, SearXNG et « Python 3.13 » (imprécis, sans Open Terminal ni
proot-distro).

Correction du workflow `.github/workflows/build-apk-submodule.yml` : le tableau
liste désormais l'application (tag), les quatre submodules vendor (Open WebUI
`v0.13.5`, SearXNG `1.0.0+a30b2d4` au commit `a30b2d4`, Open Terminal
`v0.18.8`, proot-distro `v5.10.3`), le rootfs mini-Debian (Debian 13 « trixie »,
date et glibc), le binaire proot, Python (version exacte du `buildPython` lue
sur `.venv313/bin/python3`, p. ex. `3.13.5`) et Chaquopy, puis la chaîne Android
(JDK, Gradle, AGP, SDK, NDK, Node.js).

Toutes les valeurs sont lues à leur source (git describe, `version_frozen.py`,
`build.gradle`, `minidebian/manifest.json`, `--version`) : aucune recopie
manuelle. Contrôle : nouveau `scripts/test_p205.py`, inscrit dans
`scripts/run_static_tests.sh` (la CI le joue avant le build) ; documentation
`docs/maintenance.typ` complétée et PDF recompilé.

## 2026-12-07 — v0.0.83_beta_11480f9 PUBLIÉE : P204/P205

Tag annoté `v0.0.83_beta_11480f9` posé sur le commit de livraison `c86b760`
(version = SHA du commit audité P204/P205 `11480f9`). CI
[`47942138893`](https://github.com/FredSources/Openwebui_Android/actions/runs/47942138893)
verte : sources patchées, suite rapide (22 tests), frontend, build, contrôle
`check_apk.py`, notes et release.

Vérifications post-publication : `isPrerelease=true`, `draft=false`, deux
assets (`OpenWebUI_Android-0.0.83_beta_11480f9-debug.apk` 273,1 Mo ;
`…-release.apk` 263,0 Mo), `v0.0.82` reste « Latest ». Les notes publient le
tableau P205 complet ; Python y vaut `3.13.18` (version exacte du
`buildPython` du runner, lue dynamiquement) et la chaîne Android JDK
`21.0.13.1`, Node.js `22.23.5`.

## 2026-12-08 — P206 : dégel SearXNG (HEAD) + cross-build cffi 2.1.1

Demande : « vas y » (dégeler SearXNG), puis « monte les versions au niveau min
d'Open WebUI » et « oui cross compile ». Verrou identifié précisément : le
dégel de SearXNG et l'alignement sur Open WebUI 0.13.5 partagent le même
prérequis — `cffi` 2.x, dont aucun wheel Android n'existe (Chaquopy pypi-13.1
plafonne à 1.17.1, PyPI n'en publie pas). `curl_cffi 0.15+` exige `cffi>=2.0` ;
`cryptography 48.0.1` (vraie pin Open WebUI 0.13.5) exige `cffi>=2.0`.

Cross-builds réalisés :
- `libffi 3.8.0` statique (tools/libffi) — le sdist de cffi n'embarque qu'un
  libffi Windows (ffi.lib COFF). Configure `--host=aarch64-linux-android` +
  wrapper clang (`-L tools/ndk-cc/lib` pour libunwind).
- `cffi 2.1.1` : `_cffi_backend.c` compilé et lié statiquement à libffi →
  wheel `cffi-2.1.1-cp313-cp313-android_24_arm64_v8a.whl` (NEEDED =
  libpython3.13/libdl/libc seulement). Nouveau `scripts/build-cffi-wheel.sh`.
- `msgspec 0.23.0` (SearXNG HEAD) : même recette setuptools+clang que 0.21.1.
- `curl_cffi 0.17.0` : wheel Android cp313/arm64 téléchargé (PyPI), bundle
  libcurl-impersonate statique + libc++.

Nouveau `scripts/fix-android-wheel.py` : renomme le `.so` `-linux-gnu` →
`-android`, réécrit le tag WHEEL et régénère le RECORD (hashes recalculés) —
plus robuste que la normalisation inline de build-wheels.sh (qui ne touchait
pas le RECORD). `cffi` et `msgspec` passent par lui.

SearXNG avancé : `a30b2d4749` → `41017942909e` (HEAD 2026-12-06, 262 commits,
516 fichiers). `01-version.py.patch` s'applique sans fuzz ; `version_frozen.py`
→ `1.0.0+4101794`. `requirements-min.txt` : `cffi 2.1.1`, `curl_cffi 0.17.0`,
`msgspec 0.23.0`, `babel 2.19.0`, `markdown-it-py 4.3.0`, `certifi 2026.11.20`.
Les pins partagées restent Open WebUI (`typer 0.25.1`, `lxml 5.3.0`,
`python-dateutil 2.9.0.post0`, `PyYAML 6.0.3`).

Validation : `cryptography 42.0.8` (wheel Chaquopy compilé contre cffi 1.x)
importe et fonctionne avec cffi 2.1.1 (ABI `_cffi_backend` stable) — hash
bcrypt/argon2 et `_openssl` OK. `curl_cffi` requête réelle 200. SearXNG smoke
test : /healthz 200, / 200, /config 200. Suite rapide : 22 tests verts.

Reste (alignement complet Open WebUI 0.13.5) : `cryptography 48`, `lxml 6`,
`numpy 2`, `bcrypt 5`, `argon2 25`, `pillow 13`, `regex`, `psutil`, `Brotli` —
`cffi` était le prérequis commun, désormais levé.

## 2026-12-08 (suite) — correction RECORD + version 0.0.83

Premier build `v0.0.84_beta_6f92e70` (CI 48173596292) : ÉCHEC au build APK.
Chaquopy `pip_install.py` (post-traitement des dist-info) → `ValueError:
int('')` sur `msgspec-0.23.0.dist-info`. Cause : `fix-android-wheel.py`
dérivait `dist_info` d'une entrée de répertoire `*.dist-info/` — or les wheels
n'en contiennent pas → RECORD écrivait `None/RECORD,,`, dont la taille vide
faisait planter `int(size_str)` (chaquopy/pip_install.py, ~l.195).

Correction : `dist_info` dérivé d'un fichier `*.dist-info/METADATA`. Wheel
`msgspec 0.23.0` régénéré. Version ramenée à `0.0.83_beta_6f92e70`
(demande : beta reste 0.0.83, pas 0.0.84 ; la release seule bump). Tag cassé
`v0.0.84_beta_6f92e70` supprimé (local + distant), jamais publié (build
échoué, aucune release). Commit `191b6cd`, tag `v0.0.83_beta_6f92e70` poussé.

## 2026-12-08 (fin) — v0.0.83_beta_6f92e70 PUBLIÉE

CI 48176320852 verte (9m13s) : suite rapide, build, check_apk, notes, release.
Release prerelease `v0.0.83_beta_6f92e70` (isPrerelease=true, jamais Latest :
`v0.0.82` reste Latest). Deux APK (debug 283,3 Mo, release 273,2 Mo). Notes
avec le tableau P205 complet ; SearXNG y vaut `1.0.0+4101794` (lecture
dynamique). Aucune release fantôme `v0.0.84` (le 1er build avait échoué avant
l'étape release).

## 2026-12-08 (stable) — promotion v0.0.83 + nettoyage des beta

Validation sur appareil OK → promotion en release stable. VERSION = `0.0.83`
(sans suffixe `_beta` ni SHA : la release stable seule porte un numéro nu).
Commit `aa1607f`, tag annoté `v0.0.83` poussé → CI `48179417063` (release
stable, `isPrerelease=false` → devient « Latest », `v0.0.82` rétrogradé).

Nettoyage des beta 0.0.83 (demande utilisateur) : release GitHub
`v0.0.83_beta_6f92e70` supprimée ; tags git `v0.0.83_beta`,
`v0.0.83_beta_11480f9`, `v0.0.83_beta_6f92e70`, `v0.0.83_beta_ef4f93e`
supprimés (distant + local). Il ne reste que le tag stable `v0.0.83`.

## 2026-12-08 (stable, suite) — v0.0.83 verte et « Latest »

CI 48179417063 verte. Release `v0.0.83` (isPrerelease=false, jamais draft) avec
2 APK (debug 283,3 Mo, release 273,2 Mo). `v0.0.83` est désormais « Latest » ;
`v0.0.82` rétrogradé. Plus aucune beta 0.0.83 (releases + tags).

## 2026-12-09 — P207 : `update_memory`/replace ne perd plus le `path`

Demande : « corrige en v0.0.84_beta update_memory path:null ». Le bug avait été
relevé aux campagnes d'outils des 2026-12-08 et 2026-12-09 : un `replace` sans
`path` réécrivait `path = NULL`, rendant la mémoire orpheline (visible par
identifiant, absente de `list_memory_paths`/`read_memory_path`).

Cause : `validate_memory_operations` (`utils/memory.py`) appelait
`operation.model_dump()` ; Pydantic y matérialise `path: None` même absent.
Comme `apply_memory_operations` teste `if 'path' in operation`, le chemin
existant était écrasé.

Correctif (P207) : `model_dump(exclude_unset=True)` + normalisation
conditionnée à `if 'path' in op`. Sémantique : `path` absent → conservé ;
`path: ""` → effacé (NULL) ; `path` fourni → déplacé. `move` inchangé.
Patch régénéré : `patches/backend/30-utils__memory.py.patch` (3 hunks).
`scripts/test_p207.py` : garde-fou statique + test bout en bout SQLite
(conservation, effacement explicite, déplacement). `apply_patches.sh --check`
= 0 échec. `VERSION` = `0.0.84_beta` (nouvelle beta après la stable `0.0.83`).

## 2026-12-09 (suite) — v0.0.84_beta verte et publiée

CI 48351104028 verte en 7 min 41 s (suite rapide 23 tests, build, check_apk,
notes, release). Release `v0.0.84_beta` : `isPrerelease=true`, `isDraft=false`,
2 APK (debug 283,3 Mo, release 273,2 Mo). Notes : composants lus à la source
(Open WebUI `v0.13.5`, SearXNG `1.0.0+4101794`, commit `4101794`) et diff
`v0.0.83 → v0.0.84_beta` contenant le commit P207 `f72cb5d`.
« Latest » reste `v0.0.83` (une beta ne peut jamais le devenir).

## 2026-12-10 — P209/P210 : préférences SearXNG de /fm et options du modèle

Demandes : « les recherches web du modèle doivent appliquer les préférences
réglées dans l'iframe /fm », « les options de la page admin Web Search sont
prioritaires », « P209 : le modèle peut choisir ponctuellement des options ».
Contrainte : ne rien changer pour un SearXNG non local.

Constat : la WebView conserve bien les cookies SearXNG posés par `/fm`, mais
`search_searxng` utilise un `CookieJar` aiohttp séparé — les préférences
(langue, safe search, catégories, moteurs, plugins) n'atteignaient jamais la
recherche du backend. `search_web(query, count)` n'offrait en outre aucun choix
d'option au modèle.

Solution en trois briques :

- `WebViewCookies.java` (nouveau) : lecture du `CookieManager` sur le thread
  principal avec verrou court, `flush()` sur `onPause()` de `MainActivity` ;
- `patches/complements/open_webui/android_cookies.py` (nouveau) : détection de
  l'URL locale, liste blanche des cookies SearXNG (`token`, `owui-session`,
  `oauth_id`… ignorés — le cookie de l'hôte 127.0.0.1 est partagé avec le port
  8080), encodage officiel `preferences=` (base64 urlsafe + zlib + `urlencode`),
  normalisation des options du modèle ;
- `searxng.py` / `routers/retrieval.py` : blob conditionnel et surcharges.

Priorité : option du modèle (P209) > réglage admin > cookie `/fm` > repli amont
(`all`, `1`, catégories par défaut). Une valeur admin vide = « auto » (le cookie
décide). `embedded-searxng` est réintroduit comme alias explicite (graphie unique
avec trait d'union), tandis qu'un `searxng` pointé sur une URL locale détecte
aussi le mode embarqué ; un SearXNG distant garde le comportement amont strict.
La typo `embeded-searxng` est migrée seule ; l'alias valide n'est plus écrasé.
La langue passe à `''` par défaut avec migration UNIQUE de `'all'`
(`web.search.searxng_language.auto`).

Réglages admin ajoutés (`DEFAULT_CONFIG`) : `SEARXNG_SAFESEARCH`,
`SEARXNG_CATEGORIES`, `SEARXNG_TIME_RANGE`, `SEARXNG_USE_WEBVIEW_PREFERENCES`,
`SEARXNG_MODEL_OPTIONS` ; champs correspondants dans `WebConfig`, les réponses
get/update et `WebSearch.svelte` (patchs frontend 12 et 13, i18n en-US/fr-FR).

P209 : l'outil `search_web` accepte `language`, `safesearch`, `time_range` et
`categories`, avec validation puis normalisation (`1` → `'1'`, `WEEK` → `week`,
liste ou virgules pour les catégories, valeurs invalides ignorées). Un premier
essai en `Literal['0','1','2']` rejetait l'entier `1` émis par les modèles :
corrigé en `int | str` et déplacé dans `android_cookies.normaliser_options()`.
L'interrupteur admin `SEARXNG_MODEL_OPTIONS` coupe la fonctionnalité.

Corrigé au passage : `''.join(categories)` → `','.join(...)` (bug de jointure
historique) et la page `/fm` annonce désormais `searxng` ou `embedded-searxng`.

Tests : `scripts/test_p210.py` (nouveau : portée, liste blanche, blob,
priorités, normalisation, garde-fous, i18n) ; `test_p158.py` réécrit (menu,
branches, migration, alias préservé) ; `test_p155.py` aligné sur les deux
valeurs de moteur ; `check_apk.py` vérifie désormais le pont `WebViewCookies`
dans les dex et le module `android_cookies.pyc` ; suite rapide 24 tests verts.
Patches backend 04, 16, 23 et 28 régénérés ; `docs/maintenance.typ` complété
(section P210) et PDF/TXT recompilés. Décision utilisateur : le tag
`v0.0.84_beta` est RÉUTILISÉ — l'ancienne prerelease (P207 seul, publiée le
2026-12-09) est supprimée puis recréée sur ce commit, avec P207 + P209/P210.
`VERSION` = `0.0.84_beta`.

## 2026-12-10 (suite) — v0.0.84_beta verte et publiée (tag réutilisé)

CI 48494999911 verte en 7 min 57 s (suite rapide 24 tests, build, check_apk,
notes, release). Release `v0.0.84_beta` recréée : `isPrerelease=true`,
`isDraft=false`, 2 APK (debug 297,1 Mo, release 286,5 Mo). Notes : composants
lus à la source (Open WebUI `v0.13.5`, SearXNG `1.0.0+4101794`, commit
`4101794`) et diff `v0.0.83 → v0.0.84_beta` contenant P207 `f72cb5d` puis
P209/P210 `222ec7a`. « Latest » reste `v0.0.83` (une beta ne peut jamais le
devenir).

## 2026-12-10 (suite) — simplification : l'instance embarquée ne règle rien dans l'admin

Retour utilisateur : « entre searxng embarqué et l'autre il n'y a pas de
différence » et chaque champ ajouté (safe search, catégories, plage, « utiliser
les préférences », « laisser le modèle choisir ») doit disparaître pour
l'embarqué. Seul un lien vers `/fm` reste.

Décisions appliquées :

- `embedded-searxng` devient le moteur PAR DÉFAUT (`WEB_SEARCH_ENGINE`) ; sa
  page admin ne montre qu'un lien « Préférences SearXNG (/fm) ». Ni URL
  (connue : `127.0.0.1:8888`), ni langue, ni safe search, ni catégories, ni
  plage temporelle.
- `searxng` reste le moteur d'une instance DISTANTE : URL + langue seulement
  (langue vide = `auto`). Un `searxng` local est malgré tout traité comme
  embarqué (`est_url_locale()`), donc sans champ superflu côté admin.
- Suppression de `SEARXNG_SAFESEARCH`, `SEARXNG_CATEGORIES`,
  `SEARXNG_TIME_RANGE`, `SEARXNG_USE_WEBVIEW_PREFERENCES` et
  `SEARXNG_MODEL_OPTIONS` : plus de clés `DEFAULT_CONFIG`, plus de champs
  `WebConfig`, plus de lecture de config dans `parametres_recherche`. Il ne
  reste que `SEARXNG_LANGUAGE` (distant).
- Priorité : option du modèle (P209, toujours active) > cookie de `/fm` > repli
  amont (`all`, `1`, catégories par défaut).
- Migration UNIQUE `web.search.engine.embedded` : un `searxng` pointé sur une
  URL locale passe à `embedded-searxng` au démarrage ; un SearXNG distant
  n'est jamais converti et le choix ultérieur de l'utilisateur est respecté.
- Frontend : bloc `embedded-searxng` = lien `/fm` ; bloc `searxng` = URL +
  langue (placeholder `Auto`, plus de `required`). Traductions réduites aux
  libellés utiles (`searxngEmbedded.label`, `searxngPreferencesLink.label`).

Patchs backend 04/16/23/28 et frontend 12/13 régénérés depuis l'arbre ;
`test_p210`/`test_p158`/`test_p202` revus ; `docs/maintenance.typ` section P210
réécrite (tableau des champs retirés). `VERSION` inchangé (`0.0.84_beta`) : le
tag est de nouveau réutilisé (« regenere la meme version »).

## 2026-12-10 (suite) — regénération du tag v0.0.84_beta

Commit de livraison `6e35734` (« P210 — instance embarquée réglée par /fm
seule »). Contrôles locaux : suite rapide 24/24 verte, `test_p155` vert,
`apply_patches.sh --check` 0 échec (backend 376, frontend 1078, open_terminal
61, proot_distro 80, SearXNG 617 fichiers identiques). Doc recompilée.

Ancienne prerelease et tag supprimés (`gh release delete --cleanup-tag`), tag
`v0.0.84_beta` recréé sur `6e35734` puis poussé. CI 48505349286 verte en
7 min 56 s. Release recréée : `isPrerelease=true`, `isDraft=false`, 2 APK
(debug 283,3 Mo, release 273,2 Mo), notes avec composants et diff
`v0.0.83 → v0.0.84_beta` (P207 `f72cb5d`, P209/P210 `222ec7a`, simplification
`6e35734`). « Latest » reste `v0.0.83`.

## 2026-12-10 (suite) — lien /fm des préférences SearXNG

Le lien « Préférences SearXNG (/fm) » de la page admin pointe désormais sur
`/fm?folder=settings&tab=searxng&sub=engine` : l'onglet SearXNG est sélectionné,
et le sous-onglet « Moteur de recherche » ouvre l'iframe sur la page de
préférences de SearXNG (`http://127.0.0.1:8888/preferences`, langue, safe
search, catégories, moteurs). `android_fm.py` (complement) : iframe et bouton
Actualiser passent sur `/preferences`. `test_p155`/`test_p210` alignés.

## 2026-12-10 (suite) — P211 : script d'initialisation de l'environnement mini-Debian

Nouveau script `scripts/init-minidebian.sh` (source unique) : prépare le rootfs
trixie (sources apt en release, bac à sable apt désactivé, CA, hosts, /tmp) puis
`apt update` + `apt upgrade -y` (mise à niveau globale, relançable) + `apt
install -y --no-install-recommends $OT_INIT_TOOLS` (défaut `curl jq unzip`).
Installation GLOBALE uniquement via apt (paquets système du rootfs) — aucune
application en espace utilisateur ni venv. Sécurité : sans argument le script
est en SIMULATION (aucune écriture) ; `--list` affiche les outils, `--apply`
exécute (garde anti-écriture sur l'hôte).

Déclencheurs :
- à l'installation : `_start_minidebian_init_bg()` après extraction du rootfs
  (proot, arrière-plan, non bloquant) ;
- à la demande : bouton « Initialiser l'environnement » de /fm → Open Terminal →
  Service, route `POST /fm/ot/init` → `android_main.minidebian_init()`
  (`asyncio.to_thread`), ou `bash /root/init-environment.sh --apply`.

Embarquement : `apply_patches.sh` copie le script dans
`src-assets/minidebian/init-environment.sh` (asset de l'APK). `check_apk.py`
exige l'asset. Test `scripts/test_p211.py` (contenu, garde de simulation,
embarquement, entrées, contrôle APK) ajouté à la suite rapide (25 tests).
Docs `maintenance.typ` (section P211) et `minidebian-android.typ` recompilées.

## 2026-12-10 (suite) — P211 publiée (tag réutilisé)

Commit de livraison `a1be273`. Contrôles locaux : suite rapide 25/25 verte,
`apply_patches.sh --check` 0 échec (backend 376, frontend 1078, open_terminal
61, proot_distro 80, SearXNG 617 fichiers identiques), `py_compile` de
`android_main.py` et `android_fm.py` OK. Docs `maintenance.pdf` et
`minidebian-android.pdf` recompilées.

Ancienne prerelease/tag supprimés, tag `v0.0.84_beta` recréé sur `a1be273` puis
poussé. CI 48652046727 verte en 7 min 47 s. Release recréée :
`isPrerelease=true`, `isDraft=false`, 2 APK (debug 283,3 Mo, release 273,2 Mo).
« Latest » reste `v0.0.83`.

## 2026-12-10 (suite) — P211 : correction dpkg status-old (fake-root proot)

Retour appareil : « Environnement initialisé » puis
`dpkg: error creating new backup file '/var/lib/dpkg/status-old': Permission
denied` → `apt upgrade` échoue → « dpkg was interrupted ».

Cause : `_run_minidebian_init()` lançait le script avec le legacy `-0`
(`--kill-on-exit -0`), qui laisse le NOYAU appliquer ses contrôles avec l'uid
RÉEL de l'app — exactement le piège P190 documenté dans
`open_terminal/utils/runner.py` (`rename(status -> status-old)` et `link()`
refusés). Le shell Open Terminal, lui, utilise déjà le bon préfixe
`--change-id=0:0 --link2symlink --sysvipc -L`.

Correctifs :
- `_run_minidebian_init` : préfixe proot aligné sur `android_proot_prefix()`
  (`--change-id=0:0 --link2symlink --sysvipc -L`) ; `DEBIAN_FRONTEND=
  noninteractive` ; échec détecté aussi dans la sortie (pas seulement le code
  de retour) → /fm affiche « Échouée » au lieu de « Initialisé ».
- `_probe_rootfs_ecriture` : sonde renforcée (créer PUIS renommer PUIS
  supprimer), pour déclencher la réextraction non-root quand rename échoue.
- `scripts/init-minidebian.sh` : réparation dpkg avant apt (verrous +
  sauvegardes résiduels + `dpkg --configure -a`), `DEBIAN_FRONTEND=
  noninteractive`, code de sortie ≠ 0 si upgrade/install échouent.

Tests : `test_p211` étendu (préfixe fake-root, sonde rename, robustesse).
Suite rapide 25/25, `--check` 0 échec. Docs recompilées.

## 2026-12-10 (suite) — P211 (correction dpkg) publiée

Commit `ec3df5f`. CI 48659193737 verte en 8 min 59 s. Release `v0.0.84_beta`
recréée : `isPrerelease=true`, `isDraft=false`, 2 APK (debug 283,3 Mo, release
273,2 Mo). « Latest » reste `v0.0.83`.

## 2026-12-10 (suite) — P211 : retour à la ligne du résultat + texte /fm

- `/fm` Open Terminal → Service : retiré « — confinement P194 » du texte du
  Shell root (le confinement reste documenté dans les docs).
- Résultat de l'initialisation : le message affiché garde désormais ses retours
  à la ligne (`white-space: pre-line` sur `#svcmsg` dans `otInit`) ; le contenu
  renvoyé passe de `sortie[-1200:]` à `sortie[-6000:]` pour ne pas tronquer le
  début d'un run normal.

## 2026-12-10 (suite) — P211 (affichage) publiée

Commit `97d7eb6`. CI 48663812496 verte en 7 min 15 s. Release `v0.0.84_beta`
recréée (2 APK debug 283,3 Mo / release 273,2 Mo). « Latest » reste `v0.0.83`.

## 2026-12-10 (suite) — promotion stable v0.0.84

Demande utilisateur : « passe cette version en v0.0.84 et supprime la version
beta ». `VERSION` passe de `0.0.84_beta` à `0.0.84` ; `_android_version.py`
régénéré. La prerelease `v0.0.84_beta` (release + tag) sera supprimée, le tag
`v0.0.84` créé sur le commit de livraison. Workflow CI : sans `_beta` →
`prerelease=false`, `make_latest=true` → `v0.0.84` devient « Latest ».
Docs `maintenance.typ` mises à jour (références `0.0.84`, section promotion).

## 2026-12-10 (suite) — v0.0.84 stable publiée (Latest)

CI 48669111033 verte en 8 min 12 s. Release `v0.0.84` : `isPrerelease=false`,
`isDraft=false`, 2 APK (debug 283,3 Mo, release 273,2 Mo), `make_latest=true` →
**`v0.0.84` est désormais « Latest »** (remplace `v0.0.83`). La prerelease
`v0.0.84_beta` (release + tag) a été supprimée.

## 2026-12-14 — v0.0.85 : montée de version SearXNG + Open Terminal

Demande utilisateur : pour v0.0.85, mettre à jour Open Terminal (si possible),
SearXNG (si possible) et Open WebUI.

- SearXNG : commit `4101794` → `24d2ed5` (HEAD master 2026-12-14). Diff amont
  minime (granian 2.8.9→2.8.10, wlc, yandex) ; `version.py` inchangé, wheels
  cffi/curl_cffi/msgspec toujours valides. `version_frozen.py` → `1.0.0+24d2ed5`,
  `setup-env.sh` VENDOR_COMMIT mis à jour.
- Open Terminal : `v0.18.8` → `v0.19.1` (`9b47074`). Diff amont ~2 100 lignes
  (nouveaux `cloudflare.py`, `owui.py`, `utils/gitea.py`, `utils/gitlab.py`,
  `skills/owui/SKILL.md`, refonte tunnel/git). `runner.py` et `main.py` changés :
  les patchs 02/04/05/06/08 de `main.py`, trop intriqués (contextes
  interdépendants), sont CONSOLIDÉS en un seul `02-android-proot-main.patch`
  (14 hunks) ; les 4 anciens sont supprimés. `apply_patches.sh --check` 0 échec
  (open_terminal 61 → 66 fichiers). Version repli `0.19.1` (test_p160/p161/p205).

## 2026-12-14 (suite) — Open WebUI v0.14.0 + dépendances + release v0.0.85

Montée Open WebUI `v0.13.5 → v0.14.0` (`f8e9e6c`). Diff massif (frontend 783
fichiers, backend 156). Re-port des patchs en suivant la ligne amont :

- backend : 09 (knowledge), 32 (recurrence), 37 (managed), 28 (builtin,
  re-port hunk par hunk), 33 (tools), 18 (audio), 25 (socket — P84 abandonné,
  repris en amont) ;
- frontend : 08 (Documents.svelte), 06 (pyodide, régénéré) ;
- open-terminal : 02/04/05/06/08 consolidés (02-android-proot-main.patch) ;
- upstream/ : knowledge-file-search-tokens (constante FILE_CONTENT_…),
  managed-tmpdir, chat-machine-fallback régénérés ;
- tests : p154 (middlewares déplacé session_pool), p179/p183/p193 (patchs
  open-terminal consolidés), p202, p205 (v0.14.0) alignés.

Dépendances (`requirements-min.txt`) : `fastapi 0.136.3 → 0.163.2` (dépendance
dure `opentelemetry-api==1.44.0`), ajouts purs Python `pydantic-monty==1.6.0`,
`icalendar==7.3.0`, `olefile==0.47`.

`VERSION` = `0.0.85`. `apply_patches.sh --check` 0 échec/0 fuzz (backend 395,
frontend 1146, open_terminal 66, proot_distro 80, SearXNG 617). Suite rapide
25/25 verte. Docs recompilées (section P212).

## 2026-12-14 (suite) — pydantic-monty (Monty sandbox) : shim Android

Build CI 49397749101 échoué : `pydantic-monty==1.6.0` tire deux binaires Rust
(`pydantic-monty-client` cp313, `pydantic-monty-runtime` manylinux) sans wheel
Android. C'est le sandbox « Monty » introduit par v0.14.0 (exécution des outils
de workspace et des « actions code » d'automatisation dans un worker Rust).
Importé au niveau module par `utils/automations.py` et `utils/tool_sandbox.py`.

Solution : shim `patches/complements/pydantic_monty.py` (classes `AsyncMonty` +
`MontyError` importables, instanciation = erreur claire) ; `pydantic-monty`
retiré de `requirements-min.txt`. Le sandbox reste désactivé par défaut
(`ENABLE_TOOL_SANDBOX=false`) : seules les fonctions réellement liées à Monty
(`run_program`, actions code) échouent avec un message explicite.

## 2026-12-14 (suite) — P213 : suppression multiple de fichiers dans /fm

Demande : pouvoir effacer plusieurs fichiers en une fois dans le navigateur de
fichiers `/fm`. Ajout d'une case à cocher par ligne (fiches de la base +
orphelins du disque), d'une case « tout sélectionner » dans l'en-tête, d'un
bouton « Supprimer la sélection » avec compteur, et d'une route
`POST /fm/delete-many` (mêmes garde-fous que `/fm/delete` et `/fm/delete-raw` :
propriétaire/admin + purge vectorielle + vérification de lecture des orphelins).
`test_p155` étendu (marqueurs P213).

## 2026-12-14 (suite) — v0.0.85_beta (P213) publiée

Commit `51fa91f`. CI 49408868680 verte. Release `v0.0.85_beta` recréée :
`isPrerelease=true`, `isDraft=false`, 2 APK (debug 286,8 Mo, release 276,2 Mo).
« Latest » reste `v0.0.84`.

## 2026-12-14 (suite) — P214 : catalogue (fournisseurs) en gzip forcé

Retour appareil : « Could not load the catalog: 400, message: Can not decode
content-encoding: br ». Cause : `catalog.openwebui.com` (Cloudflare) répond en
Brotli (`br`) ; aiohttp sur Android échoue à décompresser (paquet natif Brotli
défaillant/conflictuel). Correctif : `get_catalog` n'annonce plus que
`Accept-Encoding: gzip, deflate` — le serveur renvoie alors du gzip, décodé
nativement par zlib. `21-routers__configs.py.patch` régénéré.

Google Drive / OneDrive : non pas un bug — `GOOGLE_DRIVE_CLIENT_ID` /
`GOOGLE_DRIVE_API_KEY` / `ONEDRIVE_CLIENT_ID` ne sont pas renseignés (prérequis
OAuth). OneDrive n'apparaît dans le sélecteur que si son client ID est présent
(`enable_onedrive_personal`/`_business` dépendent du client ID) ; Google Drive
s'affiche dès l'activation mais échoue à l'autorisation sans client ID.

## 2026-12-15 — P214 : popups OAuth + User-Agent navigateur (Google Drive / OneDrive)

Retour : l'OAuth Google Drive / OneDrive ne fonctionne pas dans la WebView. Cause :
la WebView n'a pas de support multi-fenêtres (`window.open`/popups échouent :
`initTokenClient`, `loginPopup`, picker OneDrive) et son User-Agent porte le
marqueur WebView (`Version/4.0`, `wv`) que Google refuse (`disallowed_useragent`).

Correctif `MainActivity.java` :
- `setJavaScriptCanOpenWindowsAutomatically(true)` + `setSupportMultipleWindows(true)` ;
- `onCreateWindow` : popup OAuth dans une WebView dédiée (dialogue plein écran),
  cookies partagés, `shouldOverrideUrlLoading` reste dans la popup ;
- `onCloseWindow` : fermeture du dialogue ;
- `setUserAgentString(BROWSER_USER_AGENT)` (UA Chrome mobile neutre) sur les deux.

`test_p160` : garde-fous P214 + montée open-webui v0.14.0 (assertion `f8e9e6c`).

## 2026-12-15 (suite) — v0.0.85_beta (P214) publiée

Commit `3649441`. CI 49490189288 verte (Java compilé, check_apk OK). Release
`v0.0.85_beta` recréée : prerelease, 2 APK (debug 286,8 Mo, release 276,2 Mo).
« Latest » reste `v0.0.84`.

## 2026-12-15 (suite) — identifiants Google Drive / OneDrive dans les Paramètres /fm

Les deux symptômes (Google Drive « credentials not configured », OneDrive absent
du menu pièce jointe) viennent du même prérequis : les identifiants OAuth ne
sont pas renseignés. Champs ajoutés à `/fm → Paramètres` (`connus`) :
`GOOGLE_DRIVE_CLIENT_ID`, `GOOGLE_DRIVE_API_KEY`, `ONEDRIVE_CLIENT_ID`
(l'API key est masquée). OneDrive n'apparaît dans le menu qu'une fois son
client ID défini (variantes personal/business) ; l'activation se fait par les
interrupteurs Admin → Documents → Intégration.

## 2026-12-15 (suite) — carte « Intégrations cloud » dans /fm Paramètres

Correction : les champs ajoutés au tuple `connus` n'étaient pas rendus — le
template HTML n'avait pas les placeholders `@@GOOGLE_DRIVE_CLIENT_ID@@` etc.
Ajout d'une carte « Intégrations cloud (Google Drive / OneDrive) » dans
l'éditeur d'environnement de `/fm → Paramètres`.

## 2026-12-15 (suite) — v0.0.85_beta (Intégrations cloud) publiée

Commit `fc33aad`. CI 49669036182 verte. Release `v0.0.85_beta` recréée
(2 APK). « Latest » reste `v0.0.84`.

## 2026-12-15 (suite) — icône 📂 → sprite Open WebUI (charte graphique)

L'émoji 📂 (`&#128194;`) de la carte « Intégrations cloud » était rendu brut.
Ajout du mapping `'&#128194;': 'folder'` dans `_FM_EMO_ICO` : il est désormais
remplacé par l'icône SVG « folder » du sprite Open WebUI (P125).

## 2026-12-15 (suite) — v0.0.85_beta (icône charte) publiée

Commit `d9fca27`. CI 49671625208 verte. « Latest » reste `v0.0.84`.

## 2026-12-16 — P214 : session aiohttp partagée en gzip/deflate (Mistral)

Retour : `curl` obtient la liste des modèles Mistral, mais pas Open WebUI. La
clé est donc valide ; c'est le décodage Brotli (br) d'aiohttp qui échoue sur
Android, comme pour le catalogue. Correctif GLOBAL : la session aiohttp
partagée (`utils/session_pool.py`) n'annonce plus que
`Accept-Encoding: gzip, deflate` — couvre `/models` (Mistral, etc.) et tous les
appels OpenAI-compatibles (chat inclus). Nouveau patch
`39-utils__session_pool.py.patch` ; garde-fou dans `test_p154`.

## 2026-12-16 (suite) — v0.0.85_beta (session gzip) publiée

Commit `80403d7`. CI 49716079652 verte. Release `v0.0.85_beta` recréée
(2 APK). « Latest » reste `v0.0.84`.

## 2026-12-16 (suite) — P215 : sélecteur de dossier natif Android (upload répertoire)

La WebView ne gère ni `showDirectoryPicker()` ni `<input webkitdirectory>` :
l'upload d'un répertoire complet (Connaissances, Skills, FileNav) ne marchait
pas. Ajout d'un pont natif :
- `MainActivity.java` : `AndroidSystem.pickDirectory()` ouvre
  `ACTION_OPEN_DOCUMENT_TREE`, parcourt l'arbre via `DocumentsContract`
  (plafond 200 Mo, dossiers cachés ignorés) et renvoie `{path, name, mime,
  data}` (base64) via `window.__androidPickDirectory`.
- `patches/frontend/files/lib/android/pick-directory.ts` : utilitaire qui
  reconstruit des `File` avec `webkitRelativePath`.
- Patchs frontend 14 (KnowledgeBase), 15 (FileNav), 16 (Skills),
  17 (SkillFiles) : utilisent le pont s'il existe, sinon repli inchangé.
- Garde-fous `test_p160` / `test_p202` ; doc maintenance complétée.

## 2026-12-16 (suite) — v0.0.85_beta (P215) publiée

Commit `4e06a1a`. CI 50165800162 verte (Java compilé). Release `v0.0.85_beta`
recréée (2 APK). « Latest » reste `v0.0.84`.

## 2026-12-17 — P217 : sandbox Monty cross-buildé pour Android

`pydantic-monty` (sandbox Rust d'Open WebUI 0.14.0) n'avait pas de wheel Android
→ shim P212 puis repli local P216. Demande utilisateur : « on peut la
recompiler ». Fait :
- `pydantic-monty-client==1.6.0` cross-buildé (maturin/PyO3, PyO3_CONFIG_FILE
  + NDK wrappers comme pydantic-core) → `wheels/pydantic_monty_client-1.6.0-cp313-cp313-android_24_arm64_v8a.whl`
  (.so renommé `cpython-313-aarch64-linux-android.so`, SOABI Chaquopy).
- `pydantic-monty-runtime==1.6.0` (`--no-default-features`, worker `monty`)
  cross-buildé → `minidebian/monty` (26,4 Mo, ELF aarch64 Android, linker64),
  entrée `monty` ajoutée à `minidebian/manifest.json`.
- `MainActivity.prepareMiniDebian()` : chmod 700 de `monty` (comme proot/loader).
- `android_main._prepare_env()` : `MONTY_BIN` → `filesDir/minidebian/monty`.
- Shim `pydantic_monty.py` supprimé ; `requirements-min.txt` :
  `pydantic-monty-client==1.6.0` ([WHEEL-LOCAL]).
- `scripts/build-monty-wheels.sh` (reproductible) ; `check_apk.py` exige
  `assets/minidebian/monty`, module pip `pydantic_monty` et `MONTY_BIN` dans
  `android_main.pyc` ; `test_p161` mis à jour ; doc section P217.

Binaire testé sur l'hôte Android (Termux) : `monty --version` → `monty-runtime 1.6.0`,
et `monty -c` indique « cette build ne fournit que `monty subprocess` » (attendu,
`--no-default-features`).

## 2026-12-17 (suite) — v0.0.85_beta (P217 Monty) publiée

Commit `1624d28`. CI 50179019547 verte (check_apk : pydantic_monty + monty +
MONTY_BIN). Release `v0.0.85_beta` recréée (2 APK). « Latest » reste `v0.0.84`.

## 2026-12-17 (suite) — P218 : manage_model accepte `delete`

Open WebUI v0.14.0 `manage_model` : `view/create/update` seulement — suppression
impossible depuis le chat. Ajout de `method='delete'` (id requis) : mêmes
contrôles que l'API (`get_model_by_id` + `write_access`) puis
`delete_model_by_id(request, ModelIdForm(id=...), user, None)` (suppression +
événement `MODEL_DELETED`). Docstring de l'outil mise à jour (méthode + « id
required »). `patches/backend/28-tools__builtin.py.patch` régénéré ;
`scripts/test_p218.py` (suite rapide 26 tests) ; doc section P218.

## 2026-12-18 — v0.0.85_beta (P218) publiée

Commit `a315938`. CI 50187637407 verte. Release `v0.0.85_beta` recréée (debug
303,2 Mo / release 291,9 Mo). « Latest » reste `v0.0.84`.

## 2026-12-18 — P219 : search_tools résilient (repli BM25 local)

Utilisateur : « search_tools a été noté avec des défaillances temporaires —
investigue et corrige ». Reproduction : avec le moteur configuré à
decisions/structured_outputs/embeddings, search_tools renvoyait au modèle
`{"error": "Decisions API returned an invalid response or could not be
reached."}` dès qu'une API distante était injoignable → le modèle parlait de
« défaillances temporaires » (le moteur par défaut `bm25` est local et ne peut
pas échouer ainsi).

Correctif (fork) :
- `utils/tool_search.py::rank_deferred_tools` : repli sur le classement local
  BM25 (déterministe, sans réseau) + `logger.warning(... falling back to bm25)`
  quand un moteur distant lève ToolSearchError — les moteurs distants restent
  prioritaires tant qu'ils répondent. Nouveau patch
  `patches/backend/40-utils__tool_search.py.patch` (32 patchs au total).
- `tools/builtin.py::search_tools` : accès __metadata__ défensif (plus de
  KeyError en rejeu direct) + message « No deferred tools are available to
  search. » si liste vide (patch 28 régénéré).

Validation : reproduction locale des 3 moteurs distants en échec → repli BM25
vérifié ; `search_tools` sans metadata → message clair ; suite rapide 27/27 ;
`apply_patches.sh --check` 0 échec. Garde-fou `scripts/test_p219.py`.

## 2026-12-18 (suite) — v0.0.85_beta (P219) publiée

Commit `01a8149`. CI 50349954050 verte. Release `v0.0.85_beta` recréée (2 APK).
« Latest » reste `v0.0.84`.

## 2026-12-18 — Promotion : v0.0.85_stable (fin de la chaîne _beta)

L'utilisateur demande de passer la version en release stable `v0.0.85` et
d'effacer les beta. La classification des releases est automatique dans CI
(P195) : tag `v*` sans motif → stable « Latest » ; `*_beta` → prerelease.

- `VERSION` : `0.0.85_beta` → `0.0.85` (P203, source unique de la version
  embarquée dans l'APK — `_android_version.py` régénéré par apply_patches).
- Suite rapide 27/27 verte.
- Suppression de la release + tag `v0.0.85_beta` (effacement de la beta).
- Tag `v0.0.85` créé sur master → CI publie la stable avec les 2 APK.

## 2026-12-18 (suite) — v0.0.85 stable publiée, beta effacée

CI 50356677601 verte. Release `v0.0.85` créée par le workflow (classification
stable → « Latest ») : debug 303,2 Mo / release 291,9 Mo, APK nommés
`OpenWebUI_Android-0.0.85-*.apk` (VERSION appliquée). `v0.0.85_beta` supprimée
(release + tag). « Latest » = `v0.0.85`.

## 2026-12-20 — P220 : montée Open WebUI v0.14.3 + release v0.0.86

Demande : « mets à jour openwebui dans l'APK et publie une version v0.0.86 ».
Montée `v0.14.0 → v0.14.3` (`dd63cdd5ee`, 3 versions : v0.14.1→v0.14.3).
Dépendances amont inchangées sauf `snowballstemmer==3.2.1` (stemmer importé
par `utils/tool_search.py` v0.14.3) → ajouté à `requirements-min.txt` et
`MODULES_PIP` de `check_apk.py`.

Re-port des patchs (11 échecs au replay initial) : 09 (knowledge), 17 (web
utils), 18 (audio — pydub supprimé en amont au profit d'ffmpeg/ffprobe
externes ; P5/P129 conservés), 20 (auths — lazy ldap3 dans
`authenticate_ldap`), 21 (configs), 28 (builtin — `manage_note` réécrit,
`create_tool`→`manage_tool`), 30 (memory), 33 (tools), 39/40 (fuzz),
frontend 03/04 (CallPanel/CallOverlay re-portés sur `getAccessToken()`),
06/10/16 régénérés sans fuzz. Patch 24 supprimé (l'amont a retiré `black` et
`/code/format`). `upstream/` : knowledge/lazy-ldap3/web-main-content
régénérés, lazy-import-black supprimé. `VERSION` = `0.0.86` ;
test_p160/p205 et workflow alignés sur v0.14.3. `apply_patches.sh --check`
0 échec/0 fuzz ; suite rapide 27/27 verte ; test_p207 (bout en bout),
test_p218/p219/p210/p161 verts. Doc maintenance.typ : section P220.

## 2026-12-20 (suite) — v0.0.86 publiée

Commit `c4f4b59`. CI 50688901380 verte (suite rapide 27/27, check_apk avec
snowballstemmer, 2 APK). Release `v0.0.86` : stable « Latest », prerelease=false,
debug 303,4 Mo / release 292,1 Mo.
