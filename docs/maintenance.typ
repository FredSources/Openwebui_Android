#import "@preview/ilm:2.1.0": *
#import "helpers.typ": *
#import "@preview/merman:0.3.0": show-mermaid-blocks

#set text(lang: "fr")
#set heading(numbering: "1.1")
#set par(justify: true)
#show figure.where(kind: table): set block(breakable: true)
#show raw.where(lang: "mermaid"): show-mermaid-blocks(
  width: 100%,
  document-context: true,
)

#show: ilm.with(
  title: [Maintenance de l'application Open WebUI Android],
  authors: "Équipe projet openwebui-android",
  date: datetime.today(),
  date-format: "[day padding:none]/[month padding:none]/[year]",
  abstract: [Guide de maintenance, de portage et de mise à jour de l'APK *Open WebUI Android* : application autonome embarquant le serveur Open WebUI (Python), SearXNG et une base vectorielle locale, affichés dans une WebView. Ce document décrit l'architecture, les actions de portage, les ajouts par rapport au code amont, les patchs appliqués, les procédures de mise à jour d'Open WebUI et des composants, ainsi que le dépannage et la règle d'isolation de l'environnement de build.],
  table-of-contents: outline(title: "Sommaire"),
)

= Objet du document

Ce document s'adresse à la personne chargée de *maintenir* l'application
Open WebUI Android après la livraison initiale. Il couvre trois besoins :

+ *Comprendre* ce que contient l'APK et pourquoi le code diffère d'Open WebUI amont ;
+ *Mettre à jour* Open WebUI lui-même ou l'un de ses composants (Python, wheels
  natifs, SearXNG, chaîne de build) ;
+ *Diagnostiquer* les pannes connues sans refaire l'analyse d'origine.

#note-box[
  Toute intervention doit être tracée dans `journal.md` (horodatage UTC, décisions
  numérotées D1-D15+) et les patchs amont documentés dans `PATCHES.md`.
]

= Architecture de l'application

L'APK est une application Android native minimale (Java) qui héberge deux
serveurs Python dans un interpréteur *Chaquopy*, et affiche le tout dans une
WebView pointant sur `http://127.0.0.1:8080`.

```mermaid
flowchart LR
  subgraph APK["APK - appareil Android"]
    W[WebView] --> OW[open_webui - uvicorn - port 8080]
    W --> SX[SearXNG - wsgiref - port 8888]
    OW --> VDB[(LocalVectorDB SQLite + numpy)]
    OW --> DB[(webui.db SQLite)]
    AS[AndroidSpeech] -.-> W
  end
  subgraph DIST["Services distants"]
    LLM[LLM - Ollama ou API OpenAI]
    EMB[API d'embeddings]
    SRC[Moteurs de recherche web]
  end
  OW --> LLM
  OW --> EMB
  SX --> SRC
```

#table(
  columns: (1.1fr, 2.4fr),
  [*Couche*], [*Contenu*],
  [Application Java],
  [`MainActivity` (WebView, permissions, purge cache), `ServerService` (notification avant-plan), `AndroidSpeech` (reconnaissance vocale native)],

  [Runtime Python],
  [Chaquopy : CPython 3.13 embarqué, ABI `arm64-v8a`, `minSdk 24`],

  [Backend],
  [Open WebUI 0.14.3 *patché* (FastAPI + uvicorn + SQLite) dans `src/open_webui/`],

  [Frontend],
  [UI SvelteKit compilée, livrée dans le wheel amont (`open_webui/frontend/`)],

  [Recherche web],
  [SearXNG à HEAD `24d2ed5` (`src/searx/`), instance locale port 8888],

  [RAG],
  [Embeddings *par API* (obligatoire) + base vectorielle *locale* `LocalVectorDB`],

  [Wheels natifs], [7 wheels cross-buildés dans `wheels/` (cf. @sec-wheels)],
  [Données],
  [Stockage privé Android : `files/data/` (base SQLite, uploads, vecteurs)],
)

= Dépôt de développement

Tout le développement est *auto-portant* : SDK Android, Gradle, Rust, NDK, JDK,
qemu et Python vivent dans le dépôt (règle d'isolation, @sec-iso).

#table(
  columns: (1.6fr, 2.4fr),
  [*Chemin*], [*Rôle*],
  [`AGENTS.md`], [Objectif, périmètre, décisions, règle d'isolation],
  [`journal.md`], [Historique horodaté des actions et décisions (D1-D15)],
  [`PATCHES.md`], [Catalogue des modifications du code Open WebUI amont],
  [`todo.md`], [Suivi des tâches par phase],
  [`requirements-min.txt`],
  [Dépendances Python embarquées, avec justifications de pin],

  [`vendor/open-webui/`], [Submodule Open WebUI v0.14.3 (source vierge des patchs)],
  [`vendor/searxng/`], [Dépôt SearXNG à HEAD `24d2ed5` (2026-12-14)],
  [`patches/`], [Patchs en diff (backend, frontend, complements, searx)],
  [`src/`],
  [Sources embarquées : `open_webui/` patché, `searx/`, shims `tiktoken`/`pycrdt`],

  [`scripts/apply_patches.sh`],
  [Reconstruit `src/` depuis le submodule + `patches/` (idempotent)],

  [`scripts/build-wheels.sh`], [Cross-build Rust des wheels natifs Android],
  [`scripts/build.sh`], [Build complet de l'APK (SDK, wheels, Gradle)],
  [`scripts/smoke.sh`], [Test de fumée hôte : démarrage réel du serveur],
  [`scripts/env.sh`], [Ancrage d'isolation (variables d'environnement)],
  [`app/`], [Module Android (Java, manifeste, Chaquopy, ressources)],
  [`wheels/`], [Wheels Android produits (`*_android_24_arm64_v8a.whl`)],
  [`dist/`], [APK livrés (`app-debug.apk`)],
  [`docs/`], [Ce document (`maintenance.typ`, `maintenance.pdf`)],
)

= Portage Android — actions effectuées

Cette section est le *mémoire du portage*. Chaque item est un problème réel
rencontré et sa solution, dans l'ordre chronologique.

== Phase A — Sources et cadrage

- Récupération des sources Open WebUI 0.13.4 *via le wheel PyPI* (étape
  historique de la chaîne v1 ; la chaîne v2 part du submodule v0.13.5 décrit
  plus bas). Le wheel contient le frontend déjà compilé : aucun build npm
  nécessaire. Piège : le wheel porte `Requires-Python <3.13` — téléchargé avec
  un Python 3.12 portable.
- Cible *Python 3.13* (les wheels Android du dépôt Chaquopy existent en cp313).
  Le blocage `<3.13` amont vient de `pydub`/`audioop` (retiré de la stdlib en
  3.13) : neutralisé par le patch P5.
- SearXNG à HEAD (commit `41017942909e`, 2026-12-06) — voir la section « Dégel
  SearXNG et `cffi` 2.x » : `cffi 2.1.1` cross-buildé (libffi statique),
  `curl_cffi 0.17.0` en wheel Android cp313, `msgspec 0.23.0` cross-buildé.

== Phase B — Patchs du code amont

- Développement de `scripts/apply_patches.sh` : chaque modification du code
  amont est un *diff lisible* versionné dans `patches/` et appliqué par
  `patch -p1 --forward` (idempotent). La chaîne v1 (`scripts/prepare_src.py`,
  remplacements par motifs minifiés) a été supprimée lors du nettoyage
  v0.0.80 (voir `REFONTE.md`). Un diff qui ne s'applique plus *échoue fort*
  (pas de modification silencieuse).
- Shims embarqués : `tiktoken` (comptage approximatif), `pycrdt` (collab
  dégradée), `NullVectorDB`, `LocalVectorDB`.

== Phase C — Chaîne Android

#table(
  columns: (1.2fr, 2.8fr),
  [*Problème*], [*Solution retenue*],
  [JDK système sans `javac` (JRE)],
  [JDK Temurin 21 portable dans `tools/jdk/`, `JAVA_HOME` ancré dans les scripts],

  [Gradle/AGP],
  [Gradle 8.10.2 + AGP 8.7.3 + Chaquopy 17.2 (`python { version '3.13' }`, `buildPython` = venv du projet)],

  [SDK Android],
  [cmdline-tools + platform-34 + build-tools 34, installés dans `android-sdk/`],

  [Packaging AGP incrémental (zipflinger) qui accumule les anciennes copies de `app.imy` (APK de 193 à 303 Mo)],
  [`build.sh` supprime `build/outputs|intermediates/apk` avant chaque packaging],
)

== Phase D — Cross-build des wheels natifs <sec-wheels>

Les paquets Rust/C absents du dépôt de wheels Android sont *cross-buildés* vers
`aarch64-linux-android` avec la recette suivante (`scripts/build-wheels.sh`) :

+ Python Android précompilé (artefact Maven `com.chaquo.python:python`) fournit
  `libpython3.13.so` et les en-têtes (`PYO3_CROSS_LIB_DIR`) ;
+ le NDK officiel ne fournissant que des binaires *x86_64*, le compilateur est le
  *clang hôte* (aarch64) pointé sur le *sysroot du NDK* (wrappers `tools/ndk-cc/`) ;
+ `libunwind.a` copié dans `tools/ndk-cc/lib/` (absent du NDK) pour le link ;
+ suffixe des modules : `-gnu.so` renommé `-android.so` (sinon l'import Android
  ne trouve pas le module) ; version des wheels corrigée quand setuptools-scm
  produit `0.0.0` (`scripts/fix-wheel-version.py`).

#table(
  columns: (1.2fr, 1fr, 1.8fr),
  [*Wheel*], [*Build*], [*Raison de sa présence*],
  [`pydantic_core`], [maturin], [requis par pydantic v2 (cœur d'Open WebUI)],
  [`jiter`], [maturin], [requis par le SDK `openai`],
  [`uuid_utils`], [maturin], [requis par `langchain-core`],
  [`orjson`], [maturin], [requis par `langsmith` (JSON rapide)],
  [`rpds_py`], [maturin], [requis par `jsonschema` (via `mcp`)],
  [`msgspec`],
  [setuptools],
  [requis par SearXNG (`_core.c` compilé avec les en-têtes du Python cible)],
)

== Phase E — Outils Android x86_64

Les outils officiels `aapt2` et `zipalign` sont des ELF *x86-64*. Ils tournent
via *qemu-user-static* (Debian 12) avec un mini-sysroot amd64 (`libc6` +
`libgcc-s1`, liens `lib64`) : wrappers `tools/wrappers/`, branchés par la
propriété Gradle `android.aapt2FromMavenOverride` et le remplacement de
`zipalign` dans les build-tools (original conservé en `zipalign.bin`).

== Phase F — Pièges spécifiques

#table(
  columns: (1.4fr, 2.6fr),
  [*Piège*], [*Correctif*],
  [`primp` (Rust) refuse le cross-build en API 24 : `getentropy` n'existe qu'à partir d'API 28],
  [abandon de `ddgs`/`primp` — remplacé par SearXNG embarqué],

  [Stt local `faster-whisper` (ctranslate2) inembarquable],
  [STT par API ou *dictée native* (shim `SpeechRecognition` → `SpeechRecognizer`)],

  [« no speech » : le `MediaRecorder` de l'UI monopolisait le micro],
  [flux `getUserMedia` remplacé par un flux silencieux en mode STT « web » + relances automatiques de l'écoute],

  [UI périmée après mise à jour (cache WebView)],
  [purge `clearCache(true)` à chaque changement de `versionCode` (D13)],

  [APK parle de « pas d'internet » alors que la recherche fonctionne],
  [cause : ancien serveur de test resté vivant ; message d'erreur enrichi avec le moteur lu (P9b)],

  [Commandes `fuser`/`pkill` inefficaces sous proot (tuent leur propre shell ou ne trouvent rien)],
  [toujours tuer par *PID* ; à ne jamais réutiliser dans les scripts],

  [Lecture SQLite `mode=ro` faussée par le WAL],
  [toujours ouvrir en écriture pour lire l'état à jour],
)

= Ajouts par rapport à Open WebUI amont

#table(
  columns: (1.3fr, 1.2fr, 1.5fr),
  [*Ajout*], [*Composants*], [*Détail*],
  [Base vectorielle locale `LocalVectorDB`],
  [`src/open_webui/retrieval/vector/dbs/local.py`],
  [SQLite + numpy, force brute vectorisée, score cosinus dans [0,1], filtres [\$eq]/[\$in] — `VECTOR_DB=local` par défaut],

  [Provider *embedded-searxng*],
  [P9/P9b/P10 + `src/searx/`],
  [instance SearXNG locale port 8888, réglages générés avec clé secrète propre à l'appareil],

  [Dictée vocale native],
  [`AndroidSpeech.java` + shim JS],
  [API `SpeechRecognition` du web → `SpeechRecognizer` Android (souvent hors-ligne) ; relances anti « no speech » ; arbitrage du micro],

  [Purge cache WebView],
  [`MainActivity`],
  [à chaque `versionCode` (D13), `version_code` incrémenté par `build.sh`],

  [Écran de démarrage avec *barre de progression*],
  [`MainActivity` + `android_main.py`],
  [pourcentage réel (extraction des assets comptée fichier par fichier, étapes Python via `data/startup-status.txt` au format `PCT|message`), commentaires d'étape, compteur de secondes, et *messages d'erreur en rouge* en cas d'échec (import Python fautif, extraction…) — un blocage est visible et diagnostiquable],

  [Foreground service],
  [`ServerService.java`],
  [le serveur survit au passage en arrière-plan],

  [Fichier de configuration `data/openwebui.env`],
  [`android_main.py`],
  [variables `KEY=VALUE` chargées au démarrage, sans rebuild],

  [Notification de permission contextuelle],
  [`MainActivity`],
  [demande micro/caméra à l'appel `getUserMedia`, pas seulement au lancement],

  [Journaux d'activité (P94)],
  [`src/open_webui/android_logs.py`],
  [`data/logs/serveur.log` (logging Python complet, tracebacks compris) + `data/logs/exec.log` (journal des exécutions `execute_code` : moteur, statut, délai, extrait stderr sur échec) ; rotation par taille, noms en liste blanche ; consultation et téléchargement (fichier ou zip) dans `/fm` → Journaux, erreurs surlignées, accès authentifié],
)

= Divergences avec l'amont — audit et minimisation <sec-divergences>

L'arbre `src/` est reconstruit à chaque build depuis le submodule amont
(`vendor/open-webui/`, v0.13.5 — dernier tag et `HEAD` amont vérifiés), puis les patchs en diff (`patches/`) sont
appliqués par `scripts/apply_patches.sh`. L'écart v1/v2 a été audité lors de
la refonte (zéro écart hors `__pycache__` — voir `REFONTE.md`) ; l'audit v1
(`scripts/audit_divergence.py` → `docs/audit-divergence.txt`) a été supprimé
avec la chaîne v1.

#table(
  columns: (1.1fr, 1fr, 1.6fr),
  [*Périmètre*], [*Étendue*], [*Détail*],
  [Fichiers amont modifiés],
  [31 fichiers, 100 hunks, +913/−165 lignes],
  [22 patchs backend + 9 patchs frontend ; un patch par fichier, contexte exact
   (`scripts/regen_patch.sh`) ; corrections de comportement justifiées, une par
   incident réel],

  [Modules ajoutés hors amont],
  [12 fichiers, 3 240 lignes],
  [`patches/complements/` (shims `tiktoken`/`re2`, `android_fm.py`,
   `android_logs.py`, `android_search.py`, `tools/android_tools.py`,
   `retrieval/vector/dbs/{local,none}.py`, stubs Alembic) et
   `patches/frontend/files/` (`lib/android/pyodide-files.ts`)],

  [`tools/builtin.py` (le plus dense)],
  [24 hunks, +225 lignes],
  [la logique d'appoint est externalisée dans `android_tools.py` (reprise P95, journal P94, remontée fichiers P41) — l'amont ne garde que des appels d'une ligne],

  [Valeurs par défaut],
  [0 patch],
  [`android_main._prepare_env()` les pose par environnement (`VECTOR_DB=local`, `MINERU_*`, `WEB_SEARCH_ENGINE=searxng`…) — P203, voir « Audit de divergence »],
)

== Chaîne `execute_code` — divergences comprises <sec-exec-div>

Le rapport utilisateur (« Client session disconnected », exécutions fiables
vers 0.0.25 puis régressions) a été tracé jusqu'à trois causes, toutes
corrigées et validées :

- *la reprise n'était pas branchée* — le helper `appel_avec_reprise`
  (ré-essai après déconnexion de session) était généré dans `android_tools`
  mais jamais appelé par `execute_code` : le correctif existait sans être
  câblé. Corrigé : l'outil ré-essaie jusqu'au retour du client dans la
  fenêtre garantie de 320 s (test : 2 échecs « disconnected » puis succès au
  3ᵉ essai) ;
- *`timeout` en `NameError` silencieux* — le paramètre était absent de la
  signature ; avalé par un `except`, il donnait toujours 120 s. Corrigé :
  `timeout: int = None` exposé à l'appel ;
- *réaper de session (120 s sans heartbeat)* — la session est purgée quand la
  WebView gèle en arrière-plan ; le socket ne ré-essaie pas pour
  `execute:python`. Couvert par la reprise côté outil.

Le reste de la chaîne (bac à sable Pyodide, préchargement, délais bornés
P65/P87) est inchangé et validé par la matrice de tests.

= Patchs du code amont <sec-patches>

Les patchs v1 (P1-P150) sont documentés dans `PATCHES.md` (historique v1,
chaîne `prepare_src.py` supprimée). Depuis la refonte v2, ils sont versionnés
en *diffs lisibles* dans `patches/` et appliqués par `scripts/apply_patches.sh`
sur le submodule `vendor/open-webui`. Résumé opérationnel (intentions) :

#table(
  columns: (0.5fr, 1.5fr, 2fr),
  [*N°*], [*Cible*], [*Rôle*],
  [P1], [`config.py`], [`VECTOR_DB=local` par défaut],
  [P2], [`retrieval/vector/type.py`], [types `NONE` et `LOCAL`],
  [P3],
  [`retrieval/vector/factory.py`],
  [aiguillage `LOCAL`/`NONE` vers les backends embarqués],

  [P4], [`tools/knowledge_fs.py`], [repli `re2` → `re`],
  [P5],
  [`routers/audio/__init__.py`],
  [`pydub` optionnel (`audioop` absent de la stdlib 3.13)],

  [P6],
  [`storage/provider.py`],
  [SDK Azure/GCS optionnels (protobuf/grpcio absents)],

  [P7a-c],
  [`routers/audio/__init__.py`],
  [STT/TTS locaux → erreur 503 explicite],

  [P8], [`config.py`], [moteur STT par défaut « web » (dictée native)],
  [P9/P9b],
  [`routers/retrieval.py`],
  [provider `embedded-searxng` + message d'erreur portant le moteur lu],

  [P10],
  [`frontend/.../nodes/*.js`],
  [ajout de `embedded-searxng` à la liste des providers],

  [P11],
  [`tools/builtin.py` + `utils/tools.py`],
  [outil `compile_typst` et son enregistrement — *retiré* en v0.0.82 (P196) : le compilateur Typst embarqué et son enregistrement sont supprimés (voir § Outil Typst retiré)],

  [P12],
  [`utils/tools.py`],
  [`features.get('web_search', True)` : les outils internet (`search_web` = `embedded-searxng`, `fetch_url`) sont exposés même quand le modèle ne déclare pas la capacité dans ses métadonnées — *supersédé par P18*],

  [P18],
  [`utils/tools.py`],
  [gate des outils web réduit à `web.search.enable` + permission : `search_web`/`fetch_url` exposés quelles que soient les capacités modèle (`capabilities.web_search`, `builtinTools.web_search`) et le toggle `features` de la requête (souvent `false` explicite pour les API tierces ou globe non actionné)],

  [P13],
  [`frontend/` (données)],
  [allègement : suppression des *source maps*, de `pyodide/` et `wasm/` (169 Mo) — ML navigateur et Python-navigateur désactivés, conformes à la règle « pas de calcul local » ; gain majeur de démarrage et de taille APK],

  [P14],
  [`routers/auths.py`, `routers/utils.py`, `routers/configs.py`],
  [imports différés : `ldap3` (1,7 s), `black` (0,9 s), `MCPClient`/`mcp` (~1-2 s) n'exécutent plus au démarrage — importés à l'usage],

  [P15],
  [`src/` → `src-assets/`],
  [le frontend sort des *assets Python* (extrait à l'import par Chaquopy) pour devenir des *assets Android*, extraits une fois par version par `MainActivity` avec progression ; `app.imy` et l'import Python s'effondrent],

  [P16],
  [`open_webui/migrations/`],
  [`migrations/` et `versions/` marqués paquets + `extractPackages` : les `.py` restent sur disque malgré la compilation bytecode — Alembic *lit* `env.py`/`versions/*.py` comme des fichiers (correctif du blocage « … migrations/env.py » sur l'écran de démarrage)],

  [P38/P44b/P102/P103],
  [`workers/pyodide.worker-*.js` + `chunks/*.js`],
  [boot du bac à sable Pyodide — *le piège des deux copies* : le bundle embarque le worker exécuté *et* une copie de repli (iframe/blob) ; P38 préinstallait `numpy/pandas/sympy` au boot (~115 Mo de wasm → OOM Android), P102 n'allégea que la copie de repli, P103 allège enfin le worker (`['micropip','numpy']`, reste à la demande). Toute modification du boot doit viser les *deux* copies — contrôle v1 `check_patches.py` (supprimé avec la chaîne v1 ; en v2 : diffs `patches/frontend/` + sondes)],

  [P104],
  [`socket/main.py` + `android_fm.py`],
  [diagnostic de livraison des appels outils : traçage des paquets EVENT avec id d'ack remis au transport, état réel des participants à l'appel, raisons de déconnexion, échecs d'auth socket, route d'auto-test `/fm/diag/eventcall` — la livraison `sio.call(to=sid)` ne se voit nulle part sans cela (journal v0.0.55)],

  [P105],
  [`socket/main.py`],
  [sanitisation JSON du payload des appels outils : tout octet brut (fichiers récoltés par P51/P77) devient une liste d'entiers — `json.dumps` levait `Object of type bytes is not JSON serializable` à l'envoi, l'exception avalée laissait l'appel muet : *cause racine* des « bac à sable muet » (journal v0.0.56)],

  [P106],
  [`chunks/*.js` (bundle)],
  [la voie *worker* du bac à sable est forcée — la décision iframe/worker était prise au chargement du module, avant la config : la copie iframe (sans ramassage P41 ni persistance IDBFS) était choisie à vie. 3ᵉ occurrence du piège des deux copies (journal v0.0.57)],

  [P70 — *révoqué*],
  [`nodes/0.*.js`],
  [le préchauffage du bac à sable est retiré (v0.0.58) : créer le bac à sable au chargement de la page, avant la config, amorçait le bug des deux copies — il est créé *à la demande*, comme en amont],

  [P107],
  [`nodes/0.*.js`],
  [le paramètre `TO=120` (délai d'exécution) est restauré dans la signature de `Me()` — il était introduit par le même remplacement que P70 et la révocation l'avait emporté (« TO is not defined », journal v0.0.59)],

  [P108],
  [`tools/android_tools.py` + `tools/builtin.py`],
  [les fichiers produits par le bac à sable sont *enregistrés* (stockage + base — visibles au gestionnaire, `display_file`, API) et les avertissements FS bénins ne font plus basculer le statut à `error` (journal v0.0.60)],

  [P109],
  [`android_fm.py` + `android_main.py`],
  [refonte du gestionnaire `/fm` : sidebar permanente (arbre Fichiers : PDF, Images, Typst, Markdown, Autres), filtre d'origine base/disque/les deux, retour fixe en haut à droite, écran Paramètres en 2 onglets (Open WebUI | SearXNG) avec points d'état et champ service (journal v0.0.61)],

  [P110],
  [`android_fm.py` + `index.html`],
  [cohérence des écrans Paramètres (largeur, boutons, cases cochées alignées), plus de clé secrète SearXNG, Maintenance/Journaux en onglets sous Paramètres, bouton bleu de bascule synchronisé entre /fm et Open WebUI (clé `fabPos`) — journal v0.0.62)],

  [P111],
  [`android_fm.py` + `android_logs.py`],
  [journaux fusionnés (comme le flux live), suivi automatique (3 s, calage en bas), *journalisation off par défaut*, évacuation réseau désactivable (`OWUI_LOGS_NET`), bouton Live retiré de l'UI — journal v0.0.63)],

  [P112],
  [`android_fm.py`],
  [l'onglet *Journaux* devient l'unique entrée (activer + visualiser) ; le lien « Consulter les journaux » de l'onglet Open WebUI est retiré — journal v0.0.64)],

  [P113],
  [`android_fm.py`],
  [l'onglet *Journaux* est TOUJOURS visible (sidebar et barre d'onglets) : avec la journalisation off par défaut (P111), il était masqué par `_journaux_actifs()` → impossibilité de la réactiver depuis l'UI — journal v0.0.65)],

  [P114],
  [`android_fm.py`],
  [correction de la bascule de journalisation : `os.environ` → `_osj.environ` (l'alias réel du module) — `NameError` → « Internal Error » à l'activation — journal v0.0.66)],

  [P115],
  [`android_fm.py`],
  [la route `/fm/logs/toggle` utilise `_Redirect` (et non l'alias `_Red` inexistant) — 2ᵉ `NameError` → 500 à chaque basculement — journal v0.0.67)],

  [P116],
  [`android_fm.py`],
  [écran Journaux : boutons ▶ Activer / ⏹ Désactiver (logs et évacuation réseau) avec état vert/rouge, au lieu des cases à cocher — journal v0.0.68)],

  [P117],
  [`android_fm.py`],
  [carte *Journalisation* en deux colonnes (fichier / réseau) séparées verticalement ; « Vider » possible même sans journalisation ; erreurs en modale sans changement de page (`fmPost`/`fmErr`) ; `OWUI_LOGS` et `OWUI_LOGS_NET` invisibles dans les réglages Open WebUI — journal v0.0.69)],

  [P118],
  [`android_fm.py`],
  [colonnes de taille égale (grille `1fr`, filet, `1fr`) et espace marqué sous chaque carte — journal v0.0.70)],

  [P119],
  [`android_fm.py`],
  [sidebar en *tiroir mobile* (bouton ☰ + voile d'assombrissement) au lieu d'être empilée au-dessus du contenu ; barre d'onglets sur une ligne défilante avec auto-centrage de l'onglet actif ; marqueur orphelin `@@OWUI_LOGS@@` supprimé des réglages ; cases à cocher réalignées avec leur libellé — journal v0.0.71)],

  [P120],
  [`android_fm.py`],
  [sidebar et pages /fm alignées sur Open WebUI : bouton de repli `#sidebar-toggle-button`, largeur `--sidebar-width` (245 px, bornes 220-480) pilotée par la poignée `#sidebar-resizer` (drag + flèches), état et largeur persistés (`localStorage.sidebar` / `sidebarWidth`, mobile fermé par défaut), items `rounded-xl` à sélection translucide, palette gray 50-900 et rayons `lg`/`xl`/`2xl` d'Open WebUI sur toutes les pages — journal v0.0.72],

  [P121],
  [`android_fm.py`],
  [rétraction de la sidebar en *icônes seules* + icônes Open WebUI : suppression du bouton ☰ et de `body.sidehide`, état `body.sideicons` (56 px, libellés `.sl` masqués, resizer masqué, groupes forcés ouverts, infobulles `title`), 13 icônes SVG extraites du sprite `wCZlPA5v.js` d'Open WebUI (`folder`, `list`, `pdf-logo`, `image`, `code`, `markdown-logo`, `package`, `settings`, `brain`, `search`, `tools`, `page-text`, `sidebar-expand`), structure `.si`/`.sl`, mobile en colonne d'icônes permanente avec plein en overlay + voile, persistance `localStorage.sidebar` — journal v0.0.73],

  [P122],
  [`android_fm.py`],
  [pied de page `.ver` (« OpenWebUI Android x.y.z ») dégagé de la colonne en mode icônes : `body.sideicons .ver` passe de `left:10px` à `left:66px` (56 + 10 de marge) avec transition `.18s` alignée sur la sidebar — mobile inchangé — journal v0.0.74],

  [P123],
  [`index.html` (patch v2 `frontend/02-app.html.patch`)],
  [icône du bouton flottant `/fm` : le trombone 📎 devient un SVG dessiné *fichier + roue crante* (document à pli et lignes, engrenage 8 dents sur disque `#3b82f6`, viewBox 24, trait 1.5, 22 px dans le disque de 42 px), titre « Fichiers et paramètres de l'application » — le sprite amont ne fournit ni `paperclip` ni `gear` (123 noms relevés) ; contrôle v1 `check_patches.py` (supprimé) : plus d'émoji `&#128206;`, SVG exigé — journal v0.0.75],

  [P124],
  [`android_fm.py`],
  [sidebar `/fm` responsive aux trois paliers : téléphone ≤600 px en tiroir hors-canvas (`translateX(-100%)` + `visibility:hidden`) ouvert par le bouton `#side-open` (icône `sidebar-expand`) via le voile (sélecteur `.sideov.on ~ .wrap .side`, `~` et non `+` — le bouton est inséré entre les deux), toggle et poignée masqués ; tablette 601-820 px inchangée (colonne d'icônes 56 px) ; desktop ≥821 px inchangé (245 px + resizer) — journal v0.0.76],

  [P125],
  [`android_fm.py` (patch v2 `backend/02-android_fm.py.patch`)],
  [icônes et style des pages `/fm` calqués sur Open WebUI : les 23 entités d'émojis (▶ ⏹ ↺ ⚠ ✅ ⚙ 🔌 🔍 💾 🤖 📑 🔒 🔧 📝 📷 📄 🌐 📥 🗅 🛠 📦 💬 + sélecteur de variation supprimé) deviennent les icônes SVG du sprite OWUI par le décorateur `_fm_deco` appliqué une fois sur le document complet (43 entités, 0 dans un attribut/CSS/JS vérifié), 16 icônes ajoutées à `_FM_ICONS` (29 en tout), 3 exceptions par placeholder `@@ICO:nom@@` (Fichiers journaux `folder`, Index des documents `grid`, Nettoyer l'index `refresh`) ; style OWUI : boutons 28 px / 12 px / graisse 400 / `rounded-lg` en `inline-flex`, secondaire blanc + bordure, champs 6×8 px 11 px sans contour + focus blue-400, cases à cocher 14 px avec coche SVG blanche (`appearance:none`, bleu 600 cochée), `html{word-break:break-word}`, palier ≤480 px à 34 px de haut ; contrôle v1 `check_patches.py` étendu (supprimé ; 8 sabotages testés) — journal v0.0.76],

  [P126],
  [`utils/tools.py` (révocation P18 + amendement P28)],
  [toggles des outils web/code à nouveau respectés : *P18 révoqué* (gate amont des outils web restauré tel quel — `is_builtin_tool_enabled('web_search')`, `web.search.enable`, `get_model_capability('web_search')`, `features.get('web_search')` = icône du composeur, permission) et *P28 amendé* (`compile_typst` conditionné par `ENABLE_TOOLS and is_builtin_tool_enabled('tools')` — toggle « Outils » du modèle, indépendant de `workspace.tools`). Audit complet du code généré vs amont (`middleware.py` et gates `execute_code` déjà conformes, frontend sans lien avec les toggles) ; sonde `p126_gate_test.py` sur `get_builtin_tools` réel : fuites confirmées avant correction (web + `compile_typst` dans tous les cas), tous scénarios verts après ; contrôle v1 `check_patches.py` renforcé (supprimé : gate « Outils » exigé, gate forcé P18 interdit) — journal v0.0.77, *amendement sans objet depuis P196* (compile_typst retiré)],

  [P127],
  [`routers/audio/__init__.py` (ajouts seuls)],
  [transcription de fichiers : messages clairs — branche *web* ajoutée (« la dictée native ne transcrit pas les fichiers joints : configurez un moteur STT distant ») et branche « moteur inconnu » après le dispatch amont intact (sinon `TypeError` → HTTP 500) ; garde-fou STT local absent (503) dans `_transcribe_whisper` — journal v0.0.78],

  [P128],
  [`AndroidTTS.java` + `tts_polyfill.js` + `MainActivity.java`],
  [synthèse vocale 100 % locale : pont *speechSynthesis* (API web) → *TextToSpeech* natif Android — shim injecté à chaque page (remplace `window.speechSynthesis` via `Object.defineProperty`, attribut en lecture seule dans Chromium), file d'attente, débit, voix du système, événements start/end/error ; lecture à voix haute et voix des appels hors-ligne, sans clé API (moteur TTS serveur laissé vide) — journal v0.0.78],

  [P129],
  [`routers/audio/__init__.py` (1 ligne + ajouts)],
  [découpage/transcodage locaux sans pydub : une ligne d'appel changée (`split_audio` → `_split_audio_local`, le reste du module amont intact) et fonctions ajoutées — WAV via `wave`, MP3 sur frontières de trames ; `transcode_audio_to_mp3` fonctionnel : PCM brut → WAV (joué même servi en `audio/mpeg`, vérifié), autres formats servis tels quels ; vrai encodage MP3 impossible (ffmpeg absent, aucun encodeur MP3 dans MediaCodec) mais jamais nécessaire — journal v0.0.78],

  [P130],
  [`AndroidAudio.java` + `audio_bridge.py`],
  [découpage des gros fichiers par les API Android : *MediaExtractor* et *MediaMuxer* sans transcodage (m4a/webm), pont Java→Python (`register_audio_split`, fonction à un argument JSON) enregistré au démarrage du serveur, appelé pour les formats hors wav/mp3 — zéro modification amont — journal v0.0.78],

  [P131],
  [`nodes/2.Dki0jDRo.js` (frontend)],
  [UI audio : les options mortes « Transformers (Local) » (TTS) et « Whisper (Local) » (STT) sont masquées (`disabled`+`hidden`, mécanisme slim de l'amont) — restent « Web API » (= voix Android system / dictée native) et les moteurs distants ; une valeur déjà enregistrée reste affichée — journal v0.0.78],

  [P132],
  [`nodes/2.Dki0jDRo.js` (frontend)],
  [UI RAG : les options mortes « Default (SentenceTransformers) » (embedding et rerank) et « Token (Transformers) » (découpage) sont masquées pareillement — torch/sentence-transformers non embarqués ; restent Ollama/OpenAI/Azure, le rerank *External* ou le scoring cosinus, et les découpages Character/Tiktoken — journal v0.0.78],

  [P133],
  [`AndroidSpeech.java` + `MainActivity.java` + `AndroidTTS.java`],
  [dictée : l'erreur « client » disparaît — relance automatique sur `ERROR_CLIENT` (service de reconnaissance qui redémarre, 2 tentatives espacées de 400 ms), codes d'erreur explicités (trop de demandes, service coupé, langue non prise en charge — plus rien ne retombe sur « client »), code Android brut dans le payload (`{error, code}`) et libellé lisible en français dans le shim, langue non forcée quand le réglage est vide (imposer `Locale.toString()` → « fr_FR » provoquait des erreurs client) ; diagnostic TTS : toast explicite si aucun moteur TTS n'est installé sur l'appareil — journal v0.0.78],

  [P134],
  [`chunks/BnHPywC-.js` (frontend) + `assets/call_polyfill.js` + `MainActivity.java`],
  [mode d'interaction vocale utilisable en STT local : les 3 refus amont (`stt.engine === "web"` — bouton, lancement, overlay) neutralisés et 3 micro-patchs branchent la transcription sur `window.__callDictation` (SpeechRecognition natif : écoute ouverte au début d'énoncé par la détection de parole amont, figée après 2 s de silence, garde-fou 30 s) ; vrai micro via `window.__realMic` → `__origGUM` (le shim de dictée substitue un flux silencieux qui clouerait la détection) — cinq micro-remplacements (2 fusionnés dans P141b/P144b par l'audit de minimisation 2026-11-19, livré identique), structure amont intacte — journal v0.0.78],

  [P135],
  [`AndroidTTS.java`],
  [lecture à voix haute : le synthétiseur s'initialise depuis `getVoices()` — cause racine du silence (réponses de l'appel vocal *et* lecture des messages) : `voicesJson()` renvoyait `"[]"` tant que `speak()` n'avait pas été appelé, or `speak()` n'est appelé qu'après que `getVoices()` n'est plus vide (attente amont en boucle à 100 ms) : verrou permanent, aucun son, sans erreur ; `voicesJson()` déclenche l'initialisation, les demandes reçues pendant le démarrage sont mises en file (`initDone`) au lieu de lever une erreur prématurée, `tts`/`ready` sont `volatile` (lus depuis le thread JS), voix par défaut si la liste reste vide — zéro modification amont — journal v0.0.78],

  [P136],
  [`chunks/BnHPywC-.js` (frontend)],
  [lecture à voix haute : la boucle d'attente des voix est bornée — l'amont interroge `speechSynthesis.getVoices()` en boucle (100 ms) jusqu'à une liste non vide, puis lit : sans voix, la boucle ne se termine jamais et `nt()` (file de lecture de l'appel vocal) reste bloqué sur `await Y(st)`, plus rien n'est lu sans erreur ; trois micro-remplacements dans `Y` : horodatage de l'attente, lecture forcée au-delà de 5 s (voix par défaut du moteur), garde-fous 15 s sur la promesse — garde-fou de la cause racine traitée par P135 — journal v0.0.78],

  [P137],
  [`chunks/BnHPywC-.js` (frontend)],
  [mode vocal : chaque réponse est lue à voix haute — la boucle de lecture `nt` se terminait dès la fin d'une réponse (`break` sur `chat:finish`) et `ct` (`chat:start`, dispatché à chaque génération) ne la relançait que si l'identifiant de chat changeait : le deuxième message d'un même chat (et tout message après interruption) était empilé sans lecteur, réponse générée mais aucun son ; marqueur de boucle active `ntSig`, drapeau « réponse finie » effacé à chaque génération, relance de `nt` avec recréation de l'`AbortController` si annulé, état « parle » remis à vrai (sinon le micro capterait l'assistant) — journal v0.0.78],

  [P138],
  [`chunks/BnHPywC-.js` + `chunks/AZSCJQb3.js` (frontend)],
  [messages d'erreur distincts : micro refusé vs init Kokoro en échec — le bouton « Mode vocal » enveloppait `getUserMedia` et l'init du worker Kokoro dans un même `try` : toute erreur Kokoro affichait « Accès aux appareils multimédias refusé » (signalé par l'utilisateur) ; découpe en deux `try` — le micro garde le message amont + `return`, l'init logue `Kokoro TTS: …` (toast + console) et l'appel s'ouvre quand même ; dans la file de lecture TTS (`Be`), l'init `he()‖(…init())` n'était dans aucun `try` : échec = rejet silencieux (aucun son, aucune erreur) — interceptée : journal + états « ne parle pas » redressés puis `return` — sonde `p138_p139_test.py` (15 contrôles) — journal v0.0.78],

  [P139],
  [`nodes/2.Dki0jDRo.js` + `nodes/56.DyQrwVL7.js` (frontend)],
  [« Default » inutilisable → le default devient Kokoro — même IIFE dans les deux chargeurs de `$settings` (`ne` du layout, toutes les routes ; `de` de `/s/[id]`) : engine du compte vide → sonde de voix ≤ 2 s (polling 150 ms, `AndroidTTS.voicesJson()` puis `speechSynthesis.getVoices()`, cache `window.__owuiSysTTS`) ; aucune voix et moteur admin vide → `engine: "browser-kokoro"`, `dtype: "q8"` si absent (sinon `fp32` ≈ 325 Mo), `voice: "af_heart"`, `defaultVoice` aligné sur `config.audio.tts.voice` (la chaîne amont n'utilise `settings.voice` que si `defaultVoice === config.voice` — sinon « alloy » → `Voice "alloy" not found`, d'où « Erreur après avoir choisi Kokoro ») ; engine déjà Kokoro → normalisation synchrone (voix invalide → `af_heart`, dtype manquant → q8) ; aucun forçage si voix système présentes, TTS serveur réglé ou config non chargée ; en mémoire seulement — sonde `p138_p139_test.py` (12 contrôles) ; *garde-fous v0.0.79_beta* : `snap()` refuse un store non prêt et le `tick` (setTimeout +150 ms, donc hors du `try` de l'IIFE) a son propre `try/catch` — sans cela l'exception `x.subscribe is not a function` n'était jamais avalée et cassait le chargement de la page réglages — journal v0.0.78 + v0.0.79_beta],

  [P140],
  [`frontend/wasm/` (données ONNX conservées par la recompilation v2)],
  [ONNX Runtime Web conservé : Kokoro retrouve son backend — P13 supprimait `wasm/` (21 Mo, « ML navigateur inutile ») alors que le worker Kokoro force `wasmPaths: "/wasm/"` et importe dynamiquement `ort-wasm-simd-threaded.jsep.mjs` : sans eux, `browser-kokoro` lève « no available backend found. ERR: [webgpu] TypeError: Failed to fetch dynamically imported module … /wasm/ort-wasm-simd-threaded.jsep.mjs » (rétroaction utilisateur) ; `slim_frontend` ne supprime plus que les source maps ; MIME `.mjs → text/javascript` / `.wasm → application/wasm` vérifiés (table embarquée Python 3.13) ; garde-fou v1 `check_wasm_ort` (supprimé avec la chaîne v1) — journal v0.0.78],

  [P141],
  [`chunks/BnHPywC-.js` + `assets/call_polyfill.js` (frontend)],
  [mode vocal : le SpeechRecognizer entend enfin le micro — le shim de dictée documente le conflit matériel (« le MediaRecorder monopolise le micro et le SpeechRecognizer natif n'entend rien ») ; or `Ge` démarrait le MediaRecorder sur le vrai micro exactement quand `__callDictation.start()` ouvrait la reconnaissance : le natif était sourd, `text()` vide, aucun énoncé dans le chat (rétroaction utilisateur) ; en STT « web » le MediaRecorder enregistre le flux silencieux (`__callSilent`, polyfill) — la détection de parole garde le vrai micro ; garde « blob < 100 o » réservée au chemin serveur ; repli sur les résultats partiels ; traces `Call STT:` + toast si transcription vide — sonde `p141_call_stt_test.py` (20 contrôles) — journal v0.0.78],

  [P142],
  [`chunks/BnHPywC-.js` + `assets/call_polyfill.js` (frontend)],
  [mode vocal : micro libéré à l'ouverture de l'énoncé — l'analyseur WebAudio du VAD tenait lui aussi le micro réel (client AudioRecord actif) et maintenait le SpeechRecognizer natif en silence (comme le MediaRecorder avant P141) ; démultiplexage temporel : à l'ouverture de l'énoncé, pistes du micro stoppées et `z` réinitialisé (`Ge()` reprend un micro frais à la fermeture), le recognizer étant démarré avant la libération ; « la parole continue » est désormais détectée par l'activité du recognizer (`__callVadHit()` : résultat reçu depuis moins de 800 ms) ; le toast de transcription vide porte la dernière erreur moteur (`moteur : no-speech`) — sonde `p142_call_vad_test.py` (11 contrôles) — journal v0.0.78],

  [P143],
  [`chunks/BnHPywC-.js` + `assets/call_polyfill.js` + `MainActivity.java`],
  [mode vocal : préchauffage du recognizer + console JS journalisée — `moteur : no-speech` persistait malgré la libération du micro : le SpeechRecognizer au démarrage froid (liaison du service, 1-2 s) n'écoutait pas encore quand l'énoncé était écoulé ; `__callDictation.warm()` lie le service dès l'ouverture de l'appel, grâce d'activité portée à 2,5 s (le prêt du moteur entretient l'activité), télémétrie du toast (code d'erreur brut + latence de démarrage) ; console JS captée dans `data/logs/exec.log` (`onConsoleMessage`) : traces `[call-dict]` / `Call STT:` consultables dans `/fm` → Journaux et à distance via `/fm/logs/tail` — sonde `p143_call_warm_test.py` (10 contrôles) — journal v0.0.78],

  [P144],
  [`chunks/BnHPywC-.js` + `assets/call_polyfill.js` (frontend)],
  [mode vocal : écoute permanente, fin de la troncature de début — le début de phrase était tronqué (pas en dictée, où le recognizer démarre avant la parole) : en mode vocal il démarrait au début de la parole, les ~300-500 premiers ms (latence de démarrage) étaient perdus ; le recognizer écoute désormais en permanence dès l'ouverture de l'appel et les énoncés sont découpés par marqueurs (`mark()` garde l'hypothèse en cours = la phrase complète, efface l'ambiance) ; micro réel réservé au recognizer (VAD + MediaRecorder sur flux silencieux), libération de micro P142b retirée ; silenciation TTS à chaque image (voix de l'assistant exclue) ; `stop()` à la fermeture — sonde `p144_call_test.py` (5 contrôles) — journal v0.0.78],

  [P145],
  [`AndroidSpeech.java` + `MainActivity.java`],
  [dictée et appel : le bip de « tiling » disparaît — un bip système (canal notification joué par le service de reconnaissance) retentissait au début/fin de chaque dictée et à chaque réactivation du micro ; le canal `STREAM_NOTIFICATION` est muet (`ADJUST_MUTE`) pendant les cycles `start()`/`stop()`/`cancel()` du recognizer (`muteNotif()` avant `startListening`, `scheduleUnmute()` = dé-mute différé de 800 ms, annulé si un nouveau cycle commence) ; garde-fous de fermeture `unmuteNotifNow()` (restaure seulement si muet par nous) dans `onDestroy()` et avant `killProcess` dans `restartApp()` — seul le canal notification est touché ; `MODIFY_AUDIO_SETTINGS` déjà au manifeste — *validation device finale requise* (aucun `javac` local) — journal v0.0.78],

  [P146],
  [`assets/call_polyfill.js` (frontend natif)],
  [mode vocal : « la conversation continue toute seule » — après chaque réponse lue à voix haute, la conversation repartait d'elle-même : le recognizer livre des résultats *tardifs* (émis pendant la lecture, arrivés après l'extinction) ; `__callSpeechGate(muted=true)` arme une *fenêtre de grâce de 2,5 s* (`graceUntil`) ; pendant la grâce : `onresult` ignore les résultats tardifs (trace), `__callVadHit()` renvoie `false`, `onstart` n'entretient pas le VAD, `mark()` refuse d'ouvrir un énoncé (trace) ; `stop()` remet `graceUntil = 0` (réouverture d'appel propre) — sonde `p146_call_grace_test.py` (9 scénarios device) — journal v0.0.78],

  [P147],
  [`frontend/` (sources Svelte du mode vocal — CallPanel/CallOverlay)],
  [mode vocal : le silence normal n'est plus un message d'erreur — « aucun son entendu » s'affichait (`transcription vide (moteur : aucun résultat …)`) alors que le reconnaissant n'avait rien à transcrire (silence de l'utilisateur, cas normal) ; en mode local, `st.error` vide / `no-speech` / `aborted` / `aucun résultat` → trace console seulement (`Call STT: silence normal, ignoré (…)`, journalisée dans `exec.log`), aucun toast ; les vraies erreurs moteur (network, service-not-allowed…, `st=null`) gardent leur toast ; chaîné sur P142c (`patch_appel_silence`) — contrôle v1 P147 dans `check_patches.py` (supprimé) ; 4 scénarios dans la sonde p141 — journal v0.0.78],

  [P148],
  [`routers/auths.py` + `utils/oauth.py`],
  [`encode_basic_auth` : repli RFC 7617 pour aiohttp épinglé — nouveau besoin de 0.13.4 : l'introspection OAuth2 (`auths.py`) et le refresh de token (`oauth.py`) appellent `encode_basic_auth`, absent d'aiohttp 3.10.10 (ajouté en 3.11) ; le pin `aiohttp==3.10.10` est une décision de dépôt (`[PIN-REPO]`) qu'on ne touche pas — repli fidèle `BasicAuth(login, password, encoding).encode()` (RFC 7617, équivalence vérifiée) ; `oauth.py` expose la fonction par garde `hasattr` (les appels amont `aiohttp.encode_basic_auth(...)` restent intacts) — découvert par le smoke test 8090 (`ImportError` au chargement de `main.py`) — contrôle `check_p148_aiohttp` — journal v0.0.79_beta ; repli devenu inutile et retiré en R165 après la montée à aiohttp 3.14.5],

  [P149],
  [`nodes/2.Dki0jDRo.js` + `chunks/BnHPywC-.js` (frontend) + `routers/audio/__init__.py` + `routers/audio/realtime.py`],
  [fournisseur realtime « android » : la boucle vocale locale — l'amont n'offre que `openai`/`azure` (WebSocket distant) alors que l'APK possède déjà la boucle locale (SpeechRecognizer → chat → TTS Android) ; (a) le dropdown Provider passe à 3 `<option>` sur *son propre template `CoA`* — `Co` est partagé avec les autres selects à 2 options : l'élargir ajoutait une 3ᵉ option *vide* dans Call mode et Authentication, et sans 3ᵉ option le positionneur sort du DOM (`Illegal invocation` au montage, visible seulement en navigateur) — puis la 3ᵉ option `android` suit l'idiome exact du TEXT_SPLITTER ; (b) la bifurcation d'appel choisit `current` dès que `provider === "android"` (le WS n'est jamais ouvert) ; (c) les 7 réglages cloud *deviennent invisibles* (masquage du conteneur de chaque `AdminSettingField` — div racine à `<label>` enfant direct, label + champ + description d'un coup ; l'API Key est le frère suivant du champ URL), seul le fournisseur reste visible, et tout se réaffiche au retour sur `openai` — au montage, ni les labels ni les inputs n'existent encore : l'effet retente au prochain frame (borné à 40) tant que les 6 conteneurs ne sont pas traités, sinon le provider ne changeant plus il ne se rejouerait jamais (« à l'ouverture les champs ne sont pas cachés ») ; (d) `'android'` accepté par le `Literal`, garde `realtime_call` (`handled locally on Android`) ; (e) à la fin d'un enregistrement d'appel, un artefact partait vers l'API de transcription en moteur « web » → message P127 « La dictée native ne transcrit pas les fichiers joints » (racine, même classe de bug sur trois patchs : `_w` — P141b — et les conditions de flux silencieux — P141a/P144b — lisaient `$settings` (`i` de `SB`) au lieu de `$config` (`d`) : `_w` toujours faux (trace `Call STT: serveur`) et MediaRecorder sur le *vrai micro* (recognizer sourd, transcriptions `local -> vide`, aucun message dans le chat) ; les deux stores `$config || $settings` partout, 0 occurrence seule restante) — garde : renvoi silencieux + trace `Call STT: énoncé d'appel ignoré`, chemin amont intact hors « web » ; et `audio.realtime.provider` *exposé par `/api/config`* (clé ajoutée au `get_many` + au dict : sans elle la bifurcation lisait `undefined`, choisissait « bridge » et ouvrait le WS) — harnais CDP Chromium (Call mode à 2 options, 3 options Provider, 7 champs masqués, réactivité), clic « Voice mode » *sans aucune requête WS* + overlay `Listening`, persistance API et fermeture WS vérifiées — contrôle `check_realtime_android` — journal v0.0.79_beta],

  [P150],
  [`assets/call_polyfill.js` + `chunks/DLUiU9_Q.js` (frontend)],
  [la dictée pendant l'appel : pause du recognizer — le SpeechRecognizer Android n'accepte qu'une session à la fois : l'écoute permanente de l'appel (P144) et le recognizer de la dictée se le disputaient (trace `[call-dict] erreur moteur : network`, démarrages à 5-22 s, transcription vide) ; à l'ouverture de la dictée l'écoute de l'appel est mise en pause (`pauseForDictation`, service libéré) puis reprend en fin normale (`onend`) ou à l'annulation (`cancelRecording`) — le flag interne rend la double reprise inerte ; dictée sans appel = aucune réécoute, fermeture d'appel = plus de reprise ; langue mémorisée par `start()` — journal v0.0.79_beta],
  [P. vocaux v2],
  [`patches/frontend/03-CallPanel.svelte.patch` + `04-CallOverlay.svelte.patch` + `05-VoiceRecording.svelte.patch`],
  [portage v2 des patchs vocaux sur les *sources Svelte* (le frontend est recompilé depuis le submodule : les micro-patchs minifiés n'ont plus d'effet) — correctif de l'erreur « Realtime calls are handled locally on Android » ; P149b : bifurcation `callMode` neutre dès que `provider === "android"` (le WebSocket n'est plus ouvert) ; P134 : refus d'ouverture en STT « web » neutralisé (`else if(false)`, branche éliminée par le bundler, imports conservés) ; P141a/P144b : MediaRecorder et VAD branchés sur le flux silencieux `__callSilent`, le micro réel réservé au recognizer (`__realMic`) ; P141b : transcription locale `__callDictation.text()` affranchie de la garde `blob < 100` (garde P149-3b, traces `Call STT: local/serveur`, toasts P142c/P147) ; P142a/P144a : la parole continue pilotée par `__callVadHit` (partiel/final < 500 ms) + silenciation TTS `__callSpeechGate` à chaque image ; P143 : préchauffage `warm()` à l'ouverture de l'appel ; P144d : `stop()` à la fermeture ; P150 : pause/reprise de l'écoute autour de la dictée (`pauseForDictation` / `resumeAfterDictation`) ; idempotent (`apply_patches.sh` : 39 patchs, 0 échec) — journal v0.0.80_beta],
)

== Performances de démarrage

Le démarrage combine : extraction des données Python par Chaquopy, l'import
d'Open WebUI, puis le lifespan (migrations, init). Trois optimisations
successives, mesurées sur le CPU de l'appareil (temps jusqu'à `/health`) :

#table(
  columns: (1.2fr, 1fr, 1fr),
  [*Étape*], [*Avant*], [*Après*],
  [Import du serveur (mesuré)], [35,5 s], [≈ 11 s],
  [Taille du paquet Python `src/open_webui`], [264 Mo], [9,9 Mo],
  [Taille APK],
  [245 Mo],
  [≈ 150 Mo — *avec* le bac à sable : 235,7 Mo (le runtime Pyodide restauré par P23 pèse 84,4 Mo ; l'objectif 150 Mo supposait ce runtime retiré par P13)],
)

- P13 : frontend allégé (248 → 85 Mo : source maps, `pyodide/`, `wasm/`) ;
- P14 : imports coûteux différés (`ldap3`, `black`, `MCPClient`) ;
- P15 : le frontend est extrait *par Java, une fois par version* (avec message
  « Préparation de l'interface »), plus par l'import Python à chaque lancement ;
- SearXNG démarre *après* `/health` (pas de contention sur l'écran d'attente) ;
- l'écran de démarrage affiche l'étape réelle + un compteur de secondes
  (`data/startup-status.txt`) ; les *erreurs d'import du serveur y sont
  écrites* — un blocage devient donc lisible, pas silencieux.

Si un démarrage redevient long : lire l'écran (étape + compteur) ; si le texte
mentionne une erreur, c'est l'import Python fautive (manque de dépendance) ;
sinon, vérifier `adb logcat | grep python`.

#tip-box[
  Si un patch échoue (`patch` en erreur), c'est que le code amont a changé à
  cet endroit : ouvrir le fichier concerné dans `vendor/open-webui/`, ajuster
  le diff correspondant dans `patches/`, recompiler. Ne jamais éditer `src/` à
  la main : il est régénéré à chaque appel.
]

= Mise à jour d'Open WebUI

Procédure éprouvée sur la migration *0.13.0 → 0.13.4* (2026-11-19/20,
journal v0.0.79_beta). Chaque étape a un contrôle associé.

#table(
  columns: (0.5fr, 2.5fr),
  [1.],
  [Faire avancer le *submodule* : `git -C vendor/open-webui fetch --tags && git -C vendor/open-webui checkout vX.Y.Z`, puis `git add vendor/open-webui` — le *gitlink* versionné devient la référence exacte, lue telle quelle par le CI (la bascule locale et CI se fait en un seul commit).],

  [2.],
  [Examiner le nouveau `pyproject.toml`/`requirements.txt` : nouvelles dépendances ? natives ? versions Python ?],

  [3.],
  [Rejouer `bash scripts/apply_patches.sh` : chaque diff qui *échoue* (`patch` en erreur) signale un changement amont à cet endroit — ajuster le patch correspondant dans `patches/` (`backend/` sur `backend/open_webui/`, `frontend/` sur les sources Svelte de `vendor/open-webui/src/` — la démarche du portage v1→v2 est décrite dans `REFONTE.md`). Idempotent (`--forward`), relançable sans risque.],

  [4.],
  [*Frontend `_app/`* : la minification renomme les `chunks/*.js` à chaque build — en v2 les patchs front s'appliquent aux *sources* Svelte, les chemins hashés ne sont donc plus à traquer ; seuls `check_apk.py` et les éventuelles sondes mentionnent des chemins du front compilé.],

  [5.],
  [Adapter `requirements-min.txt` : tout nouveau paquet *natif* doit être (a) présent dans le dépôt de wheels Chaquopy (`https://chaquo.com/pypi-13.1/`), ou (b) cross-buildé via `build-wheels.sh` (Cython/NDK : `scripts/build-aiohttp-wheels.sh` pour aiohttp et ses dépendances), ou (c) remplacé par un repli documenté. Vérifier les plafonds connus : `numpy≤1.26.2`, `cryptography≤42.0.8`, `bcrypt≤3.2.2`, `argon2-cffi` = 23.1.0, `authlib≤1.6.4`, `joserfc≤1.5.0`. Depuis R165, `aiohttp==3.14.5` est cross-buildé localement : le plafond `[PIN-REPO]` 3.10.10 a disparu (`docs/aiohttp-android.typ`).],

  [6.],
  [Scan d'imports : vérifier que chaque nom importé de chaque paquet existe bien dans la version épinglée (0.13.4 : `aiohttp.encode_basic_auth`, absent de l'ancien aiohttp 3.10 → repli P148, devenu inutile après la montée R165 à 3.14.5).],

  [7.],
  [Test de fumée hôte : `scripts/smoke.sh` (port *8090*) puis vérifier `/`, `/health`, `/api/config`, la recherche web et SearXNG (`http://127.0.0.1:8888/search?q=test`).],

  [8.],
  [Chaîne de validation : `bash scripts/apply_patches.sh --check` (0 échec —
  reconstruction à neuf comparée à l'arbre courant) → `bash
  scripts/run_static_tests.sh` (garde-fous sans dépendance, exécutés par la CI
  avant le build) → `node --check` des polyfills et sources front patchés →
  `javac` des classes Java autonomes (`AndroidSpeech`/`AndroidTTS`/`AndroidAudio`, classpath `android-sdk/platforms/android-34/android.jar`) → sonde globale de non-régression. Un hunk appliqué « avec fuzz » est signalé : régénérer le patch avec `bash scripts/regen_patch.sh <patch> <fichier>`.],

  [9.],
  [Build : `bash scripts/build.sh` → `dist/app-debug.apk`, contrôle de taille (écart zip < 10 Ko) et du `badging`.],

  [10.],
  [Test appareil (chat, dictée, recherche, upload document avec embeddings) puis mise à jour de `journal.md`, `PATCHES.md`, `todo.md`, des documents Typst (recompilés) et du `versionName`.],
)

#alert-box[
  Ne jamais sauter l'étape 8 : la majorité des régressions (imports supprimés,
  signatures changées, nouvelles dépendances natives) se voient au démarrage du
  serveur bien avant le build Android — et coûtent 45 minutes de build en moins.
  Exemple réel : le smoke test 8090 de la migration 0.13.4 a attrapé
  `ImportError: encode_basic_auth` (P148) qui aurait cassé l'APK au premier
  démarrage.
]

= Mise à jour des composants <sec-composants>

#table(
  columns: (1.2fr, 1.2fr, 1.6fr),
  [*Composant*], [*Emplacement*], [*Procédure*],
  [Wheels Rust/C],
  [`wheels/` via `scripts/build-wheels.sh`],
  [ajouter/modifier la version dans le bloc `for spec` (sdists dans `downloads/sdists/`), relancer le script. `pydantic_core` suit la version exigée par `pydantic` ; `jiter` suit `openai` ; `msgspec` suit SearXNG.],

  [SearXNG],
  [`vendor/searxng/`],
  [avancer le *submodule* : `git -C vendor/searxng fetch && git -C vendor/searxng checkout <commit>`, puis `git add vendor/searxng` — *vérifier avant* que `requirements.txt` n'introduit pas une dépendance non intégrée à la chaîne (`fasttext-predict`, `uvloop`) ni une version de `msgspec` incompatible. `curl_cffi` est désormais intégré (wheel Android cp313 + `cffi 2.1.1` cross-buildé via `scripts/build-cffi-wheel.sh`) ; pour `msgspec`, re-cross-builder la nouvelle version. Rejouer `bash scripts/apply_patches.sh` (diffs `patches/searx/` + compléments) et mettre à jour `patches/complements/searx/version_frozen.py`.],

  [Chaquopy],
  [`build.gradle` (plugin) + `tools/python312`],
  [mettre à jour le plugin et le `python { version }` ; `buildPython` doit avoir le même *major.minor* que la cible.],

  [AGP / Gradle],
  [`build.gradle` / `scripts/setup-sdk.sh`],
  [paire AGP-Gradle compatible ; redécompresser Gradle dans `tools/gradle/`.],

  [SDK Android / NDK],
  [`android-sdk/`, `tools/android-ndk/`],
  [relancer `setup-sdk.sh` (platform/build-tools) ; le NDK ne sert qu'au *sysroot* pour le cross-build Rust.],

  [qemu + sysroot amd64],
  [`tools/qemu/`],
  [à changer seulement si les outils `aapt2`/`zipalign` changent de glibc ; le sysroot vient des `.deb` Debian (`libc6`, `libgcc-s1`).],

  [JDK],
  [`tools/jdk/`],
  [remplacer le contenu ; `JAVA_HOME` est ancré dans `env.sh`/`build.sh`.],

  [Open WebUI],
  [`vendor/open-webui/` (submodule) + `src/`],
  [procédure dédiée : section précédente.],
)

= Construire l'APK

```bash
source scripts/env.sh            # ancrage d'isolation (INDISPENSABLE)
bash scripts/build.sh            # → dist/app-debug.apk (debug)
bash scripts/build.sh assembleRelease   # variante release (keystore requis)
```

Le `versionCode` est incrémenté automatiquement (`fichier version_code`) :
c'est lui qui déclenche la purge du cache WebView au premier lancement de la
nouvelle version. Un build propre ne doit jamais laisser l'APK grossir de plus
d'une dizaine de Mo sans explication : l'écart `taille du fichier − somme des
entrées zip` doit rester de l'ordre de 8 Ko.

= Configuration sur l'appareil

#table(
  columns: (1.6fr, 2.4fr),
  [*Chemin (stockage privé de l'app)*], [*Contenu*],
  [`files/data/webui.db`], [base applicative (utilisateurs, chats, réglages)],
  [`files/data/uploads/`],
  [fichiers téléversés, nommés `{uuid}_{nom d'origine}`],

  [`files/data/vector_db/local_vectors.sqlite3`], [vecteurs RAG locaux],
  [`files/data/searxng-settings.yml`],
  [réglages SearXNG (clé secrète générée) ],

  [`files/data/openwebui.env`],
  [variables d'environnement optionnelles (`KEY=VALUE`) ],

  [`files/tmp/`], [temporaires Python (`TMPDIR`) ],
  [`files/cache/`], [caches diverses (`XDG_CACHE_HOME`) ],
)

Depuis v1.0.1, tous ces chemins découlent explicitement de `getFilesDir()`
transmis par `MainActivity` à `start_server` — `HOME`, `TMPDIR` et
`XDG_CACHE_HOME` sont *forcés* dans l'espace privé
(`/data/data/org.openwebui.android/files/…`) : aucun fichier n'est écrit ailleurs.

Réglages essentiels depuis l'UI : *Admin → Documents* (moteur d'embedding distant
+ clé), *Admin → Audio* (STT « web » pour la dictée), *Admin → Recherche web*
(moteur `embedded-searxng`). Depuis v15, `android_main` force `web.search.enable`
à `true` au démarrage (`ENABLE_WEB_SEARCH`) ; les outils `search_web`/`fetch_url`
suivent le gate amont d'Open WebUI (catégorie `web_search` du modèle, capacités,
icône du composeur, permission utilisateur) — *P18 avait supprimé ces filtres
(v16) et exposait les outils malgré les toggles : révoqué en v0.0.77 (P126)*.
Pour lancer une recherche web : actionner l'icône globe du composeur, la
recherche automatique du pipeline (globe) restant elle aussi conditionnée au
toggle.

= Dépannage rapide

#table(
  columns: (1.4fr, 1.6fr, 1fr),
  [*Symptôme*], [*Cause probable*], [*Correctif*],
  [L'UI affiche une ancienne version],
  [cache WebView],
  [réinstaller + forcer l'arrêt / vider le cache ; normalement automatique via le `versionCode`],

  [« no speech » à la dictée],
  [micro occupé ou permissions],
  [accorder micro/caméra ; l'app relance déjà l'écoute 3 fois],

  [Recherche web vide],
  [moteurs amont bloqués (IP datacenter) ou moteur mal configuré],
  [vérifier `Admin → Recherche web` ; le message d'erreur porte désormais le moteur lu],

  [Pas d'outils web (`search_web`/`fetch_url` absents de l'inventaire)],
  [`web.search.enable` éteint (`ENABLE_WEB_SEARCH` défaut `False` en amont), ou capacités modèle / toggle `features` à `false` explicite],
  [v15 force `web.search.enable` ; v16 (P18) ignore capacités et toggle — si absent malgré tout : `sqlite3 webui.db \"SELECT value FROM config WHERE key='web.search.enable'\"`],

  [RAG inactif au téléversement],
  [pas d'API d'embeddings configurée],
  [configurer *Admin → Documents* (embeddings distants obligatoires)],

  [Build pip : `from versions: none`],
  [paquet natif absent du dépôt Android],
  [cross-build (maturin/setuptools) ou retirer la dépendance — cf. @sec-composants],

  [Build pip : conflit `numpy`/`grpcio-tools`],
  [dépendance exigeant des versions natives supérieures],
  [pinner une version amont antérieure compatible],

  [L'APK grossit anormalement],
  [packaging incrémental],
  [`build.sh` nettoie déjà ; vérifier qu'on ne passe pas par un autre script],

  [« Erreur au démarrage : … migrations/env.py »],
  [Chaquopy retire les `.py` après compilation bytecode, or Alembic lit les fichiers de `migrations/`],
  [patch P16 (`extractPackages`) — vérifier la présence de `open_webui/migrations/__init__.py` dans `src/`],

  [CI : `pip download open-webui` refuse 0.13.0 « from versions: none »],
  [le wheel amont porte `Requires-Python <3.13` (cap pydub/audioop, cf. D7) et la CI télécharge en 3.13],
  [chaîne v1 : `fetch_src.sh` (supprimé) passait `--ignore-requires-python` (wheel `py3-none-any` ; sans objet en v2, submodule git)],

  [Écran de chargement « oi » figé, `/api/config` OK mais `/_app/**` en 404],
  [le motif `ignoreAssetsPattern` par défaut d'Android (`<dir>_*`) supprime les *dossiers* d'assets à underscore : `_app/` (tout le JS de l'UI) disparaissait de l'APK — invisible en build local qui sert le frontend depuis le disque],
  [P20 : `androidResources.ignoreAssetsPattern` sans `<dir>_*` dans `build.gradle` ; garde-fou CI = comptage `_app/` > 500 dans l'APK livré],

  [`search_web` → « Cannot connect to 127.0.0.1:8888 »],
  [`markdown_it` importe `linkify_it` au chargement, absent de l'APK → le thread SearXNG meurt au démarrage],
  [`linkify-it-py` dans `requirements-min.txt` ; vérifier par test à import bloqué sur le code de l'APK],

  [« No time zone found with key UTC »],
  [Android n'a pas `/usr/share/zoneinfo`],
  [`tzdata` dans `requirements-min.txt` (base IANA embarquée) — corrige aussi l'init du worker des automatisations],

  [`execute_code` → « loadPyodide is not defined »],
  [le dossier `pyodide/` (runtime WASM) avait été retiré du frontend par P13],
  [P23 : `pyodide/` restauré (61 Mo, cœur + paquets, offline) et `code_interpreter.enable` réactivé — la règle « pas de calcul local » ne vise que les embeddings],

  [`execute_code` → « curseur sans fin », puis « Client session disconnected »],
  [le worker Pyodide chargeait `numpy/pandas/sympy` au boot (~115 Mo de wasm) → OOM/« thrashing » : le worker se tait, l'UI se fige, la session socket tombe ; la copie de repli `chunks/*.js` avait été allégée (P102) mais *pas le worker exécuté* — le piège des deux copies],
  [P103 (v0.0.54) : boot allégé du worker `['micropip','numpy']`, pandas/sympy à la demande ; contrôle v1 `check_patches.py` exigeait le boot allégé dans les deux copies et rejetait le boot lourd (supprimé) — cf. `PATCHES.md` et journal v0.0.54],

  [`execute_code` muet même avec un bac à sable sain (le pilote-t-on directement, il répond en secondes)],
  [la trame `execute:python` émise par `sio.call(to=sid)` *n'arrive jamais au client* — navigateur et client python testés ; les émissions de *room* arrivent, les ciblées par sid non ; la même chaîne fonctionne hors Android],
  [P104 (v0.0.55) : traçage des envois (`P104 SEND`), état des participants (`P104 ETAT`), raisons de déconnexion (`P104 disconnect`), et route d'auto-test `/fm/diag/eventcall` qui exécute `execute:python` depuis l'app elle-même — journal v0.0.55],

  [« Bac à sable muet » : `execute_code` ne répond jamais (timeout 320 s), pourtant le bac répond quand on le pilote],
  [le payload de l'appel contient des *octets bruts* (petits fichiers du dossier uploads joints par P51/P77) — `json.dumps` lève `Object of type bytes is not JSON serializable`, l'envoi meurt dans une exception avalée et le paquet ne part jamais ; dès qu'un petit fichier traîne dans les uploads, tous les appels meurent silencieusement],
  [P105 (v0.0.56) : tout octet du payload devient une liste d'entiers (`_p105_json_sur`) — forme acceptée par `new Uint8Array()` côté worker ; le traçage `P104 SEND-ERREUR` signale toute récidive],

  [Fichiers écrits dans `/mnt/uploads` jamais remontés (`files: []`), `display_file` « introuvable », écritures non persistées entre exécutions],
  [l'appli exécute le bac à sable dans la copie *iframe* (choisie au chargement du module, avant la config) alors que ramassage P41 et persistance IDBFS ne vivent que dans le *worker* — jamais instancié (3ᵉ occurrence du piège des deux copies)],
  [P106 (v0.0.57) : la voie worker est forcée dans le bundle (`const cp=()=>new hp`) ; contrôle v1 `check_patches.py` vérifiait le forçage et rejetait la décision conditionnelle (supprimé)],

  [Fichiers produits ramassés (`files: [...]`) mais absents du gestionnaire ; `status: error` sur les réussites (warning `FS.syncfs operations in flight`)],
  [le ramassage écrivait le fichier sur disque sans créer de fiche dans la base que le gestionnaire liste — et `echec = bool(stderr)` traitait le moindre warning comme un échec],
  [P108 (v0.0.60) : chaque fichier produit est stocké et enregistré (`Storage.upload_file` + `Files.insert_new_file`) ; les avertissements FS bénins sont filtrés avant le calcul du statut],

  [`add_memory` / `update_memory` → « 'dict' object has no attribute 'id' »],
  [`LocalVectorDB._write` accédait aux champs par attribut alors que le pipeline mémoire passe des dicts bruts],
  [normalisation dict→VectorItem à l'entrée de `_write` (diff v2 `backend/12-retrieval__vector__dbs__local.py.patch`, porté depuis `scripts/local_vector_db.py` v1 — supprimé) ],

  [`search_web` : dlopen msgspec « libm.so.6 not found »],
  [le sysconfig de l'Python hôte injecte `-L/usr/lib/aarch64-linux-gnu` dans la commande de lien setuptools → `-lm` résolvait sur la glibc ; les builds maturin échappaient au piège],
  [les wrappers `ndk-cc` filtrent les `-L/usr/lib*`/`-L/lib*` hôtes ; vérifier `readelf -d` du wheel : `libc.so`/`libm.so` (bionic)],

  [`search_web` : « FileNotFoundError: 'git' » (trace `--- journal SearXNG ---`)],
  [`searx/version.py` exécute `git show` au chargement — binaire `git` absent d'Android ; les tests hôtes passaient car `git` y existe],
  [P24 : `searx/version_frozen.py` généré (mécanisme amont des builds sans git) + `except` élargis à `OSError` ; tester avec `PATH=/nonexistent`],

  [Notes : « Tab is not connected. Reconnect before leaving this tab. » + UI bloquée],
  [le stub `pycrdt` (CRDT) ne synchronise jamais avec le vrai Yjs client : la synchro n'atteint jamais l'état `synced` requis par le `flush()` de l'éditeur],
  [pycrdt 0.14.8 réel cross-buildé (wheel Rust, bionic vérifié) ; le stub n'est plus généré — attention : un `src/pycrdt.py` périmé masque le module natif (nettoyage auto)],

  [« No module named pycrdt » (ou `pycrdt._pycrdt`) au démarrage],
  [maturin nomme le `.so` `cpython-313-aarch64-android-android.so` — aucun suffixe d'import Android ne correspond (SOABI attendu : `cpython-313-aarch64-linux-android.so`) ; le wheel était installé, seul le nom ne matchait pas],
  [`scripts/fix-pycrdt-suffix.py` renomme le `.so` + RECORD (branché dans `build-wheels.sh`) — même famille de piège que le renommage `-gnu → -android` de msgspec ; vérifier les noms de `.so` par `unzip -l`],

  [Workspace : impossible de voir/télécharger les fichiers (PDF générés, téléversements)],
  [le Workspace 0.13 n'a aucune section « Fichiers » (routes : models/tools/knowledge/skills/prompts)],
  [P27 : navigateur `/fm` (dossiers par type, recherche, aperçu `/fm/preview`, suppression `/fm/delete`) + bouton flottant dans `index.html` — toute erreur est rendue lisible dans la page (traceback) ; champs `meta`/dates tolérants aux types hétérogènes],

  [Les téléchargements ne démarrent pas depuis les chats (bouton download)],
  [la WebView Android *ne gère aucun téléchargement* par défaut sans `DownloadListener`],
  [`MainActivity` : `setDownloadListener` → DownloadManager + cookie de session (URL authentifiées) ; fichiers dans Téléchargements + notification ; `WRITE_EXTERNAL_STORAGE` (maxSdkVersion 28) ajouté au manifeste],

  [`grep_knowledge_files` / `grep_skill_files` → « module 're' has no attribute 'Options' »],
  [`knowledge_fs` utilise l'API `re2.Options` avec repli `import re as re2` (google-re2 natif absent)],
  [shim `src/re2.py` (Options/compile/error sur `re`) ],

  [Automatisations → « Error during worker process initialization »],
  [`anyio.to_process.run_sync` (sous-processus interdit sur Android) dans `utils/recurrence.py`],
  [patch P21 : exécution en `to_thread.run_sync` ],

  [`search_web` injoignable malgré les dépendances],
  [la trace du thread SearXNG était perdue (loguru invisible)],
  [patch P22 : trace écrite dans `data/searxng.log` et annexée à l'erreur de `search_web` ; `extractPackages "searx"` pour les fichiers de données],

  [« dlopen failed … .abi3.so » (uuid_utils)],
  [les wheels *abi3* (PyO3) ne lient pas `libpython` : symboles `Py*` indéfinis au chargement — fatal sous Android],
  [`build-wheels.sh` force la liaison via *`PYO3_CONFIG_FILE`* (`suppress_build_script_link_lines=false`) ; vérifier par `readelf -d <module>.so | grep NEEDED` (doit mentionner `libpython3.13.so`), puis rebuild des wheels — plan B : `patchelf --add-needed libpython3.13.so`],

  [Le correctif wheel « ne prend pas » (même erreur après rebuild)],
  [la tâche pip de Chaquopy ne suit que le *fichier* de requirements : un wheel reconstruit (même nom/version) n'est pas réinstallé — l'ancien `.so` reste dans l'APK],
  [`build.sh` vide `app/build/python|generated` + `intermediates/assets` à chaque build ; vérifier le `.so` de `app/build/python/pip/debug/common/` par `readelf` avant livraison],

  [Le serveur ne démarre pas sur l'appareil],
  [exception d'import],
  [lire logcat (`adb logcat | grep python`) ; cause fréquente : nouvelle dépendance non embarquée],
)

= Règle d'isolation de l'environnement <sec-iso>

*Tout* doit rester dans le répertoire du projet : SDK, Gradle, Rust, NDK, JDK,
qemu, caches, venv. Aucune installation globale, aucune écriture dans le
répertoire personnel de l'utilisateur. Les scripts exportent les variables
(`ANDROID_HOME`, `GRADLE_USER_HOME`, `CARGO_HOME`, `RUSTUP_HOME`,
`JAVA_HOME`, `XDG_CACHE_HOME`, `TMPDIR`) ; `scripts/env.sh` est la porte
d'entrée unique.

#alert-box[
  Leçon du projet : `rustup-init` ajoute une ligne dans `~/.profile` *même* avec
  `CARGO_HOME` déplacé — toujours passer par `--no-modify-path`. De même, un
  `cargo` lancé hors `env.sh` recrée `~/.cargo`. Toute commande manuelle Rust,
  pip ou Gradle doit être précédée de `source scripts/env.sh`.
]

#tip-box[
  Pour vérifier l'absence de pollution : `find ~ -maxdepth 1 -newermt <date>` en
  dehors du projet ; et relire `journal.md` qui trace les incidents passés.
]

= Annexes

== Versions verrouillées à la livraison initiale

#table(
  columns: (1.2fr, 1fr),
  [*Composant*], [*Version*],
  [Open WebUI], [0.13.4],
  [Python cible (Chaquopy)], [3.13],
  [Chaquopy / AGP / Gradle], [17.2.0 / 8.7.3 / 8.10.2],
  [SearXNG], [commit `24d2ed5` (2026-12-14)],
  [msgspec], [0.23.0 (cross-buildé)],
  [cffi], [2.1.1 (cross-buildé, libffi statique)],
  [curl_cffi], [0.17.0 (wheel Android cp313)],
  [pydantic / pydantic-core], [2.13.4 / 2.46.4],
  [SDK Android / build-tools], [platform 34 / 34.0.0],
  [NDK (sysroot)], [r27c],
)

== Commandes utiles

#code-box(
  "bash scripts/build.sh          # build complet
bash scripts/build-wheels.sh  # wheels Rust uniquement
git submodule update --init --recursive
bash scripts/apply_patches.sh   # régénérer src/ (patchs)
bash scripts/smoke.sh         # test de fumée hôte
adb install -r dist/app-debug.apk",
)

== Règles de test hôte (serveur de développement)

Le test hôte (`scripts/smoke.sh`) vérifie le code embarqué sans appareil. Deux pièges
invalident tout test s'ils ne sont pas contrôlés :

- _Serveurs zombies_ : `fuser`/`pkill` sont inefficaces sous proot ; un ancien serveur peut
  rester sur le port 8080 et répondre avec du code périmé. Toujours tuer par PID :
  `pgrep -f 'venv313/bin/pyth[o]n'` (classe de caractères pour ne pas tuer la commande de
  kill elle-même), puis vérifier `pgrep -f "$PAT" | wc -l` vaut 0.
- _Démarrage lent_ : le serveur met environ 40 s à être prêt. Attendre `/health` en boucle
  (requête toutes les 3 s) avant tout test — un `sleep` court produit des faux négatifs.

Un seul serveur par test ; ne jamais inférer un bug applicatif d'un test dont l'identité du
serveur n'est pas confirmée.

== Intégration continue (GitHub Actions)

Numérotation : le projet est en étape pré-stable — les versions historiques
`1.0.0`–`1.0.5` ont été renumérotées `0.0.0`–`0.0.5` (mêmes commits, releases et
APK conservés) ; les mentions `1.0.x` de ce document renvoient donc à `0.0.x`.
Depuis `0.0.6`, le `versionName` de l'APK suit la numérotation du tag.

`.github/workflows/build-apk-submodule.yml` (v2, branche `master`) build les
APK _debug_ et _release_ uniquement au push d'un tag `v*`, et publie la Release
GitHub avec les APK attachés (même chaîne APK ; l'amont est reconstruit par
`apply_patches.sh` depuis les submodules — voir `REFONTE.md`).
Le workflow v1 (`build-apk.yml`) a été *supprimé* sur `master` (v2) lors du
nettoyage v0.0.80 ; il reste sur `old` (`workflow_dispatch` uniquement).
Adaptations automatiques du runner x86_64 : retrait de la surcharge
`aapt2FromMavenOverride` (qemu), JDK système accepté si `tools/jdk` (aarch64) est
absent, `.venv313` recréé en CPython 3.13, SearXNG cloné au commit figé. En v1,
le `versionCode` CI vaut `10000 + numéro d'exécution` *du workflow v1* ;
depuis v0.0.80 (v2), il vaut `(année 2 chiffres + jour de l'année) × 1000
+ numéro d'exécution` (`$(date -u +%y%j)`) — schéma strictement croissant entre
releases, indépendant du workflow émetteur, qui garantit l'installation par-dessus
les versions précédentes (le compteur `GITHUB_RUN_NUMBER` est propre à chaque
workflow : v1 ≈ 10122 quand v2 repartait ≈ 10006 → Android refusait la mise à
jour). Signature release : secrets
GitHub `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` — sans
eux, l'APK release est signé avec la clé debug (installable, pour tests).

Gardes-fous de cohérence de version : à la construction, `scripts/check_apk.py`
(contrôle 9) exige que le nom de chaque APK livré contienne la version du tag
poussé — l'incident « 0.0.43 publié sous le tag v0.0.44 » ne peut plus se
reproduire (tag lu depuis `GITHUB_REF` sous Actions, repli
`git describe --tags --exact-match` en local). Le garde-fou v1 (P93,
`scripts/verifier_tag.py` exécuté avant étiquetage) a été supprimé avec la
chaîne v1 : le `versionCode` daté du CI v2 (voir plus haut) assure la
progressivité des builds.

== Inventaire des versions dans les notes de release (P205)

Demande du 2026-12-07 : la liste des composants publiée avec chaque release
doit nommer *chaque produit externe* et sa version exacte, Python compris. Le
tableau « Composants embarqués » du workflow ne se limite donc plus à Open
WebUI, SearXNG et « Python 3.13 » :

#table(
  columns: (1.4fr, 2.6fr),
  [*Composant*], [*Version publiée*],
  [Application], [tag poussé (`v*`)],
  [Open WebUI], [tag du submodule (`v0.14.3` à ce jour)],
  [SearXNG], [`VERSION_STRING` de `version_frozen.py` + commit court],
  [Open Terminal], [tag du submodule (`v0.19.1`)],
  [proot-distro], [tag du submodule (`v5.10.3`)],
  [mini-Debian], [suite, date du rootfs et version de glibc (`manifest.json`)],
  [proot], [version du binaire embarqué (`manifest.json`)],
  [Python], [version exacte du `buildPython` (`3.13.5` sur la chaîne actuelle) et Chaquopy],
  [Chaîne Android], [JDK, Gradle, AGP, SDK, NDK, Node.js],
)

Chaque valeur est *lue à sa source* au moment de la publication — `git describe`
pour les submodules, `pyproject.toml`, `build.gradle`, `minidebian/manifest.json`,
`src/searx/version_frozen.py`, `.venv313/bin/python3 --version` — et non recopiée
à la main : une montée de version ne peut laisser les notes en retard.
Contrôle : `scripts/test_p205.py` (suite rapide de la CI). Première livraison :
prerelease `v0.0.83_beta_11480f9` (CI `47942138893`).

== Outil Typst retiré (P196)

L'outil `compile_typst` (P11) et le compilateur Typst embarqué (wheel `typst`,
décision D14) sont *entièrement retirés* en `v0.0.82` (P196, d'abord livré en
prerelease `v0.0.82_ot_beta` puis stabilisé). Le périmètre
de l'APK ne comprend plus de rendu documentaire local : les paquets `@preview`
ne sont plus embarqués, aucune variable `TYPST_CACHE_DIR` n'est posée, et le
contrôle `check_apk.py` ne liste plus la wheel dans les modules pip attendus.

- *Retraits backend* : `compile_typst` retiré de
  `src/open_webui/tools/android_tools.py` (ex-P11), de l'import de
  `src/open_webui/tools/builtin.py` et du bloc P28 d'enregistrement de
  `src/open_webui/utils/tools.py` — patchs `backend/27-tools__android_tools.py.patch`,
  `backend/28-tools__builtin.py.patch` et `backend/33-utils__tools.py.patch`
  régénérés depuis l'amont vierge (v0.13.5).
- *Retraits hôte* : ligne `typst==0.15.2` de `requirements-min.txt`,
  `build_one 'typst'` de `scripts/build-wheels.sh`, dossier d'assets
  `typst/` (6 paquets `@preview`, 9,5 Mo) et `prepareTypstPackages()` de
  `MainActivity.java`, bloc `TYPST_CACHE_DIR` d'`android_main.py`, `env.sh`
  et `setup-env.sh`, ligne « | Typst | … » du corps de release CI.
- *Conservés* : `countAssets()`/`deleteRecursive()` (utilisés par le frontend),
  la catégorie « Typst » de l'arbre de fichiers `/fm` (P109, générique),
  la documentation Typst du projet (hors APK).

Contrôle de non-régression : depuis P202, `android_tools.py` est un fichier
simple (`patches/complements/open_webui/tools/android_tools.py`), copié tel
quel par `apply_patches.sh` — plus d'en-tête de patch à recalculer, plus de
troncature silencieuse possible. Après modification : `bash
scripts/apply_patches.sh` (22 patchs backend + 9 frontend, 0 échec) et
`/opt/opencode-venv/bin/python3 -m py_compile src/open_webui/tools/android_tools.py`.

== Fichiers du bac à sable et multi-utilisateur <sec-sandbox-multiuser>

Correctif P120 (même version `0.0.81_beta`). Quatre points indissociables :

- *Remontée active* : le patch frontend `06-pyodide-output-files.patch` fait
  renvoyer par `executePythonAsWorker` les fichiers *écrits* dans
  `/mnt/uploads` (comparaison avant/après, lecture `fs:read`, base64, garde de
  2 s). Sans lui, `output['files']` restait vide et aucun identifiant n'était
  créé — c'était le diagnostic du 2026-11-23.
- *Attribution contrôlée* : `remonte_fichiers_sable()` enregistre chaque sortie
  avec `user_id = __user__['id']`, un UUID frais et un nom physique préfixé
  `<uuid>_<nom>`. La réponse `execute_code.files` contient désormais
  `{name, file_id}` : le modèle peut appeler directement
  `display_file(<file_id>)`. Un fichier déjà enregistré pour le même
  utilisateur, de même nom et de même taille, est réutilisé (pas de doublon).
- *ACL préservée* : `display_file` ne renvoie plus `/fm/raw` pour un chemin
  `/mnt/uploads/<nom>` ; il résout le nom vers un `file_id` appartenant à
  l'utilisateur courant (ou à tous les fichiers pour un admin) puis repasse
  par `_has_read_access_to_file`. Le raccourci P30, qui court-circuitait le
  contrôle, a disparu.
- *Périmètre durci* : `_uploads_pour_sable()` n'injecte que les fichiers
  enregistrés au nom de l'utilisateur ; `/fm/raw` et `/fm/delete-raw`
  exigent le propriétaire ou le rôle admin (nouveau helper `_fm_peut_lire`).
- *Paquets Pyodide (P121)* : les 56 wheels sont bien embarqués et enregistrés
  dans `pyodide-lock.json`, mais le frontend reconstruisait sa propre liste
  de détection et *ignorait* `data.packages` envoyé par le backend. Un import
  dynamique (`__import__`, `importlib`, liste de noms) ne chargeait donc rien :
  numpy, pandas, matplotlib, scipy, seaborn, sympy, mpmath, PIL, pymupdf
  (`fitz`), statsmodels et bs4 semblaient absents. Le handler transmet désormais
  `data.packages` à `executePythonAsWorker`, qui fusionne cette liste avec la
  détection locale. Le backend (`_pyodide_packages`) détecte la *présence* du
  nom dans le code, quel que soit le style d'import, et ne propose que des
  wheels présents dans l'APK. Ne jamais rerenvoyer `micropip.install` vers
  PyPI : tout doit rester résolu par le lock local.
- *Couverture des imports (P122)* : la table du backend était limitée à 23
  noms : 16 modules pourtant embarqués (`httpx`, `sniffio`, `anyio`, `distro`,
  `openai`, `typing_inspection`, `annotated_types`, `click`, `pathspec`,
  `platformdirs`, `pytokens`, `mypy_extensions`, `black`, `pydantic`,
  `pydantic_core`, `jiter`) n'étaient jamais demandés à micropip, donc absents
  à l'import. La table est désormais générée depuis les champs `imports` du
  `pyodide-lock.json` livré : 61 alias couvrent les 56 wheels et leurs noms
  d'import (`PIL`, `fitz`, `bs4`, `docx`, `pptx`, `mpl_toolkits`, `pylab`…).
  Toute nouvelle wheel ajoutée à l'APK doit être ajoutée au lock *et* à
  cette table, sinon elle restera invisible de `execute_code`.
- *Pont de fichiers et empreinte des patchs (P123)* : le patch P121 avait été
  régénéré depuis une source amont vierge, ce qui a *effacé* la collecte des
  fichiers de sortie ajoutée par P120 dans `+layout.svelte`. Résultat observé :
  fichiers écrits par `execute_code` visibles dans `/mnt/uploads` mais absents
  du gestionnaire `/fm`, `display_file('/mnt/uploads/…')` en « Fichier
  introuvable ou non autorisé », et `delete_file` sans identifiant utilisable.
  Les 56 wheels et le lock étaient pourtant intacts — le pont manquait.
  Correctif : toute la logique propre au fork est isolée dans le nouveau module
  `src/lib/android/pyodide-files.ts` (`fs:list`/`fs:read` bornés, comparaison
  avant/après, fusion des listes de paquets). Le patch de `+layout.svelte` passe
  d'une centaine de lignes à 7 modifications ciblées (un import + des appels), la regex
  amont de détection n'est plus modifiée. `delete_file` accepte désormais
  `/mnt/uploads/<nom>` et résout vers le `file_id` ACL-vérifié. Un contrôle
  `check_apk.py` vérifie que les marqueurs `fs:list`/`fs:read`/`/mnt/uploads`
  sont présents dans le *nœud principal* du bundle (et pas seulement dans le
  worker), pour interdire toute nouvelle régression silencieuse.
- *Trois correctifs de surface (P124)* :
  - *Fichiers `execute_code`* — le garde-fou « déjà présent sur disque »
    empêchait l'enregistrement d'un fichier réellement produit quand un ancien
    fichier non enregistré portait le même nom. La déduplication s'appuie
    désormais sur la *base* (nom affiché et nom stocké), jamais sur la seule
    présence disque ; un fichier inchangé réutilise son `file_id`, un fichier
    modifié en reçoit un nouveau. Le collecteur du module P123 ne filtre plus
    les noms d'entrée : un fichier existant *écrasé* par le code remonte lui
    aussi au backend. *P125* achève ce point : le worker n'expose que `size`
    dans `fs:list`, donc le module capture les *octets* des fichiers ≤ 4 Mo
    avant l'exécution (`snapshotUploads`) et le collecteur compare les
    contenus ; côté backend, la déduplication lit le fichier stocké et
    compare ses octets à ceux remontés. Deux contenus identiques partagent
    leur `file_id`, un contenu modifié en reçoit un nouveau, même à taille
    constante — sans aucun patch supplémentaire du code amont.
  - *PyYAML* — la wheel `pyyaml-6.0.3-cp314-…wasm32.whl` est ajoutée à
    `wheels-extra/` (sha256 conforme au lock Pyodide), `yaml`/`_yaml` rejoignent
    la table de détection (70 alias) et le prompt du bac à sable l'annonce.
    `check_apk.py` exige désormais sa présence dans l'APK et les marqueurs
    P124/P125 dans `android_tools.pyc`.

- *Périmètre « utilisateur courant » (P126)* — l'utilisateur a précisé que la
  référence est le filesystem vu par `list_files` : les fichiers de
  l'utilisateur courant, pas ceux de tous les comptes. Trois écarts furent
  identifiés : `/fm` et l'outil `list_files` utilisaient `user_id=None` pour un
  administrateur (donc tous les fichiers), l'outil plafonnait à 200 entrées, et
  `/fm` paginait seulement les fiches en base en ajoutant *tous* les orphelins
  à chaque page. Désormais : `uid = user.id` partout (y compris admin),
  `list_files` pagine jusqu'à épuisement (garde-fou 10 000), les orphelins sont
  cherchés récursivement dans `uploads/` et sont paginés avec les fiches dans une
  liste unique triée par date. Le pont P124/P125 journalise enfin chaque échec
  d'enregistrement (`P126 echec enregistrement …`) au lieu de l'avaler : un
  fichier écrit dans le sable mais non enregistré ne peut plus disparaître
  silencieusement de l'explorateur et de `/fm`. `scripts/test_p126.py` vérifie
  les 450 fichiers sur 3 pages, l'absence de contournement admin, la trace
  d'échec et les quatre marqueurs de `/fm`. `check_apk.py` exige le marqueur
  `P126 echec enregistrement` dans `android_tools.pyc`.

- *Extraction sans service local implicite (P151)* — l'écran
  *Admin → Documents → Moteur d'extraction de contenu* offrait encore trois
  pièges : l'interrupteur « PDF Extract Images (OCR) » lançait `rapidocr` +
  ONNX Runtime, absents de l'APK (`ModuleNotFoundError` à l'usage) ; MinerU
  démarrait en mode `local` sur `http://localhost:8000`, port non servi sur
  l'appareil ; Tika et Docling utilisaient les noms Docker `tika:9998` et
  `docling:5001`. Le patch frontend `08-Documents.svelte.patch` masque
  l'interrupteur OCR (les modes *Page* et *Single* de `pypdf` restent disponibles) ;
  `34-config__extraction_defaults.py.patch` neutralise les trois valeurs par
  défaut (MinerU en `cloud` sans URL, Tika et Docling vides — l'UI exige
  désormais une URL explicite) ; `35-loaders__pdf.py.patch` ignore proprement
  l'OCR si `rapidocr` manque, même quand une ancienne configuration avait
  `PDF_EXTRACT_IMAGES=true`, et trace `P151 OCR PDF ignore`. Aucun moteur de
  modèle local ne subsiste dans cette section : les extractions sont soit du
  parsing local (`pypdf`, `python-docx`, BS4), soit des services distants.
  `scripts/test_p151.py` valide les quatre défauts, le masquage Svelte et le
  garde-fou runtime ; `check_apk.py` exige le marqueur P151 dans `pdf.pyc`.
  La chaîne passe à 44 patchs appliqués, 0 échec ; P124 et P126 restent verts.

La régression à surveiller : une exécution qui ne produit aucun fichier doit
toujours répondre `files: []`, et un `display_file` avec le nom d'autrui doit
répondre « Fichier introuvable ou non autorisé ».

= Montée amont v0.13.5 (P152)

Le submodule `vendor/open-webui` passe de *v0.13.4* (`0666e59d2`) à
*v0.13.5* (`926f826ea`) : 786 fichiers, 66 322 insertions et 31 988
suppressions. Le numéro du fork reste *v0.0.81_beta* sur demande explicite :
le tag et la release sont recréés, l'APK précédente étant remplacée ; le
`versionCode` reste croissant (date UTC + numéro d'exécution). La version
stable *Latest* demeure *v0.0.80*.

Ces deux dernières affirmations décrivent l'état du 2026-11-26 et sont
conservées à titre historique. Elles sont depuis remplacées : à la demande de
l'utilisateur, `v0.0.81` est devenue une release *stable* et `Latest` (voir
la section « Navigation `/fm` simplifiée et release stable » plus bas).

Cinq patchs ont dû être régénérés. Le changelog embarqué
(`01-CHANGELOG.md.patch`) contient désormais 7 170 lignes et débute par
`## [0.13.5] - 2026-11-25` : l'UI le lit via
`pkgutil.get_data('open_webui', 'CHANGELOG.md')`. Quatre patchs
(`21-routers__configs.py.patch`, `28-tools__builtin.py.patch`,
`31-utils__oauth.py.patch`, `06-pyodide-output-files.patch`) ont été adaptés
par fusion à trois voies ; dans chaque fichier, le conflit unique a été
résolu en conservant à la fois l'apport amont et le correctif du fork :
`MANAGED_SCHEMES` et import lazy de `MCPClient`, `StarletteOAuth2App` et
repli `encode_basic_auth`, composant `Toaster` amont et module Android
`pyodide-files`, enfin conversion des `\n` littéraux et validation RRULE.

Deux incompatibilités avec l'environnement Android ont été traitées. Le
nouveau `utils/aws.py` annotait `aiohttp.ClientHandlerType`, inexistant dans
l'aiohttp 3.10 épinglé : le patch `36-utils__aws.py.patch` ajoute
`from __future__ import annotations`, ce qui diffère l'évaluation des
annotations sans changer le comportement. Le routeur `machines`, importé au
démarrage par `main.py`, exige `asyncssh` : la version amont 2.24.1 demandant
`cryptography>=48.0.1`, incompatible avec le 42.0.8 épinglé, le fork retient
*asyncssh 2.23.0*, qui expose les mêmes API avec un prérequis plus souple.
`redis` reste verrouillé en 8.0.1, aucun nouveau code n'utilisant les API 8.2.

La reconstruction propre donne *45 patchs appliqués, 0 échec*. Le contrôle
`compileall` est muet et les imports effectifs de `open_webui.main`,
`open_webui.routers.machines`, `open_webui.tools.builtin` et
`open_webui.utils.oauth` réussissent. Les régressions P124, P126 et P151
restent vertes. `check_apk.py` vérifie désormais la présence d'`asyncssh`
dans le bundle des dépendances et l'en-tête `## [0.13.5]` du changelog
embarqué, afin qu'une APK étiquetée v0.13.5 ne puisse pas livrer l'amont
précédent.

= Démarrage Android et répertoire temporaire (P153)

Après la montée en `v0.13.5`, le démarrage affichait
`PermissionError: [Errno 13] Permission denied: '/tmp/open-webui-71ndqf72'`.
La cause est une ligne ajoutée par l'amont dans
`utils/machines/managed.py` : `tempfile.mkdtemp(prefix='open-webui-', dir='/tmp')`
est évaluée dès l'import du module. Or `android_main.py::_prepare_env` pose
`TMPDIR` sur `<files>/tmp` *avant* d'importer `open_webui.main` : toute
écriture directe dans `/tmp` est interdite par le sandbox Android. C'était le
seul chemin `/tmp` en dur du backend.

Le patch `37-utils__machines__managed.py.patch` importe `os` et remplace
`dir='/tmp'` par `dir=os.environ.get('TMPDIR') or None`. Sur l'appareil, le
répertoire est donc créé dans l'espace privé de l'application ; ailleurs,
`None` conserve le comportement standard de `tempfile`. Le docstring du module
porte un marqueur `P153 : RUN_DIR suit TMPDIR`, vérifié dans le `.pyc` livré par
`check_apk.py`, afin qu'une régression ne repasse pas inaperçue.

`scripts/test_p153.py` contrôle la source (aucun `/tmp` en dur) et l'import
réel : `RUN_DIR` doit exister sous le `TMPDIR` simulé. La reconstruction donne
*46 patchs appliqués, 0 échec* et les régressions P124, P126 et P151 restent
vertes.

= Provider OpenAI : erreur réseau et aiohttp (P154)

Après la montée en *v0.13.5*, la liste des modèles configurés via Réglages →
Connexions n'apparaissait plus et le frontend affichait
`OpenAI: Network Problem`, alors que la même configuration fonctionnait avec
la version précédente. L'amont a ajouté le paramètre
`middlewares=(sign_aws_request,)` à quatre constructeurs
`aiohttp.ClientSession` : trois dans `routers/openai.py` pour la liste des
modèles, un dans `utils/session_pool.py` pour le pool partagé. Le fork épingle
*aiohttp 3.10.10* : les middlewares côté client n'existent que depuis la
version 3.11, si bien que la création de session levait une `TypeError` avant
même l'envoi de la requête. Le middleware ajouté ne concerne que Bedrock
(`Authorization: AWS4-HMAC-SHA256`), inutilisé dans l'APK.

Le patch `38-compat-aiohttp-middlewares.patch` ajoute le helper
`client_session_kwargs()` dans `utils/aws.py` : il n'ajoute le middleware que
si la version installée le prend en charge, préservant le comportement amont
sur aiohttp 3.11 et ultérieur. Les quatre appels l'utilisent. Le marqueur
`P154 : aiohttp 3.10` était vérifié dans `utils/aws.pyc`.

`scripts/test_p154.py` démarrait un faux provider sur `127.0.0.1:8090` (jamais
8080) et appelait réellement `get_models_request()` : la liste de modèles
devait revenir. La reconstruction donnait alors *47 patchs appliqués, 0 échec*
; P124, P126, P151 et P153 restaient verts.

*Situation après R165* : cette solution de repli a été retirée. aiohttp 3.14.5
est désormais cross-buildé pour Android, le comportement amont (`middlewares=`)
est restauré et les patchs `31`, `36`, `38` ainsi que le hunk P148 de `20` ont
disparu. `scripts/test_p154.py` a été réécrit pour vérifier ce retrait sans
démarrer de serveur (les extensions Android ne sont pas importables par le
Python hôte) et `check_apk.py` exige les `dist-info` des versions reconstruites
et l'absence de `client_session_kwargs` dans le bytecode livré.

Le libellé `searngx_local` n'a jamais figuré dans la liste des moteurs des APK
P151 et P153 : celle-ci est identique et ne contient que `searxng`. Le moteur
embarqué reste donc disponible sous ce nom, `android_main.py` forçant la valeur
interne `web.search.engine` à `embedded-searxng` au démarrage.

= SearXNG dans /fm : deux sous-onglets (P155)

À la demande de l'utilisateur, la page *Paramètres → SearXNG* de `/fm` est
divisée en deux sous-onglets. « *Service* » conserve la page précédente à
l'identique : état de l'instance, boutons Démarrer/Arrêter/Redémarrer, test de
recherche et réglages des formats de réponse. La carte Service rappelle en plus
les valeurs à reporter dans *Open WebUI → Réglages → Web* : moteur `searxng`
(la valeur interne `embedded-searxng` étant forcée au démarrage) et URL de
requête `http://127.0.0.1:8888/search?q=<query>` pour le champ « SearXNG Query
URL ». Le bouton « *Tester la recherche* » (P156) pointait d'abord sur le
service local `http://127.0.0.1:8888/search?q=test` : l'ancienne cible
`/search?q=test&format=json` n'est une route d'aucun routeur Open WebUI et
renvoyait un 404. Il a ensuite été *supprimé* à la demande de l'utilisateur
(R162) : la carte Service ne conserve que les actions de service.

À la demande suivante de l'utilisateur (P157), le sous-onglet « *Moteur de
recherche* » ne contient *que* l'iframe intégrée de l'instance locale — ni
titre, ni état, ni boutons de service, ni lien d'ouverture, ni messages.
Tous ces éléments sont regroupés dans « *Service* », y compris quand le service
est arrêté. Seules les deux barres d'onglets restent visibles dans la vue
Moteur, afin de pouvoir revenir à Service. Depuis P210, cette iframe ouvre
directement la page de préférences de SearXNG (`http://127.0.0.1:8888/preferences`)
— langue, safe search, catégories, moteurs — car c'est la cible du lien
« Préférences SearXNG (/fm) » de la page admin.

La sélection passe par le paramètre `sub` (`service` ou `engine`). Une valeur
inconnue revient à `service`, si bien qu'un signet ancien continue d'ouvrir la
page historique. Le patch `02-android_fm.py.patch` a été régénéré depuis la
source patchée : la reconstruction complète donne *47 patchs appliqués,
0 échec*. `scripts/test_p155.py` appelle directement la route `/fm` avec un
`android_main` simulé : l'égalité exacte entre la vue par défaut et
`sub=service`, le lien SearXNG corrigé, la présence des actions côté Service,
l'unicité de l'iframe et l'absence de tout autre élément dans la vue Moteur y
sont vérifiés. P124, P126, P151, P153, P154 et P155 restent verts. Le contrôle
`check_apk.py` exige le marqueur P155 dans `android_fm.pyc` afin qu'une
reconstruction ne fasse pas disparaître les sous-onglets.

= Retour du moteur `embedded-searxng` dans le menu web (P158)

L'utilisateur a signalé que `embedded-searxng` n'apparaissait plus dans
*Réglages → Web → Moteur de recherche web*. Le correctif historique P10 ajoutait
cette valeur directement dans les chunks JavaScript précompilés. Depuis que la
CI recompile le frontend depuis les sources Svelte, ce patch de fichiers
compilés n'est plus appliqué : la liste `webSearchEngines` de
`WebSearch.svelte` ne contient que `searxng`. Le nouveau patch
`09-WebSearch.svelte.patch` insère `'embedded-searxng'` juste après `'searxng'`
dans cette source, avec le libellé brut voulu par P10 ; la CI recompilant le
frontend, l'option est de nouveau visible et sélectionnable. Le backend
(`routers/retrieval.py`) et `android_main.py` connaissaient déjà cette valeur :
aucun comportement de recherche n'a été modifié, aucun libellé inventé.

`scripts/test_p158.py` applique le patch sur la source vierge du submodule,
vérifie l'unicité de l'option, sa position et la présence du support côté
backend. `check_apk.py` exige désormais la chaîne `embedded-searxng` dans les
nœuds JavaScript embarqués : une future reconstruction qui perdrait le patch
source serait détectée avant publication.

= Navigation `/fm` simplifiée et release stable (P159/P160)

La barre d'onglets de premier niveau (Open WebUI / SearXNG / Maintenance /
Journaux) est supprimée de `/fm` : elle répétait la liste « Paramètres » déjà
présente dans la sidebar permanente. Les points vert/rouge d'état des services
sont déplacés dans cette liste, devant *Open WebUI* et *SearXNG*. Les
sous-onglets « Service » / « Moteur de recherche » et le sélecteur d'origine
des fichiers (base / disque / les deux) conservent leurs onglets propres.

À la demande explicite de l'utilisateur, la version livrée passe en release
*stable `v0.0.81`* : `versionName` (`app/build.gradle`) et pied de page de
`/fm` (`_FM_VERSION`) valent `0.0.81`. Le tag `v0.0.81` n'est plus une
prerelease et devient `Latest` ; le workflow publie les artefacts avec
`prerelease=false` et `make_latest=true` dès que le tag ne contient pas
`_beta`. Depuis R165, les commits de développement sont publiés sous le tag
*prerelease `v0.0.82_beta`* ; `v0.0.81` demeure la release stable `Latest`.
`scripts/test_p159.py` vérifie l'absence de l'ancienne barre, les
points d'état (y compris leur inversion quand l'état change), la persistance
des sous-onglets et du sélecteur de fichiers, ainsi que la version du pied de
page. `check_apk.py` contrôle le marqueur P159, l'absence de la barre
supprimée, l'absence du placeholder `@@ONGLETS@@` et la version `0.0.81` dans
`android_fm.pyc`. La trace de démarrage
P101 a elle aussi été alignée sur `0.0.81` : elle portait encore `0.0.80_beta`
et a fait échouer le run `#45916306148` alors que le pied de page était déjà
correct. Le contrôle reste strict — ancienne version interdite, nouvelle
exigée — et `test_p159.py` vérifie l'unicité de la version dans la source.

`R161` : la suppression de la barre d'onglets avait laissé, dans le template de
la page *Open WebUI*, le marqueur `@@ONGLETS@@` et sa substitution vers une
variable devenue inexistante, d'où un `NameError` à l'ouverture de `/fm`. Le
marqueur et la substitution sont retirés ; `test_p159.py` rend désormais huit
routes et détecte tout placeholder résiduel, tandis que `check_apk.py` interdit
`@@ONGLETS@@` dans le bytecode livré.

`R162` : le bouton « Tester la recherche (SearXNG) » est retiré de la carte
Service. `test_p155.py` et `test_p159.py` vérifient son absence sur toutes les
vues, et `check_apk.py` interdit la chaîne dans `android_fm.pyc`.

`R163` : le surlignement de la liste « Paramètres » suit désormais la page
réellement affichée. Le rendu GET de `/fm?folder=settings&tab=searxng` ne
transmettait pas `tab` à `_fm_page()`, qui retombait sur sa valeur par défaut
`owui` : la page SearXNG s'affichait mais *Open WebUI* restait surligné. Le
paramètre est maintenant transmis ; `test_p159.py` contrôle la classe active
sur trois vues et `check_apk.py` exige le marqueur correspondant dans le
bytecode livré.

= Alignement de version amont et réduction des patchs (R164)

Le submodule `vendor/open-webui` est figé sur `v0.13.5` (`926f826ea`). Une
vérification par `git ls-remote --tags` et `ls-remote HEAD` confirme qu'il
s'agit du *dernier tag amont et de l'`HEAD` distant* : il n'y a aucune
divergence de version à corriger. Les 48 patchs ont été classés en cinq
catégories : 32 fonctionnalités Android propres, 4 patchs de compatibilité
liés à l'aiohttp `3.10.10` épinglé par Chaquopy (l'amont demande `3.14.5`),
8 contraintes de plateforme natives, un changelog dupliqué et 3 patchs de
simple mode de fichier (`100755` → `100644`, sans aucun contenu). Aucun patch
n'est devenu redondant avec l'amont.

Trois actions sans risque ont été retenues et appliquées :

- références documentaires et de CI périmées (`v0.13.4`, `v0.13.0`,
  « 33 patchs backend », repli de `describe --tags`) alignées sur `v0.13.5` ;
  les passages purement historiques sont explicitement signalés comme tels ;
- suppression des 3 patchs de mode de fichier, sans effet sur l'import Python ;
- suppression du patch du changelog (7 170 lignes) au profit d'une copie de
  `vendor/open-webui/CHANGELOG.md` vers `src/open_webui/CHANGELOG.md` dans
  `apply_patches.sh`. `check_apk.py` continue d'exiger `## [0.13.5]` dans
  l'APK et la CI vérifie désormais le fichier copié avant le build frontend.

La chaîne passe ainsi de *48 à 44 patchs* (34 backend, 9 frontend, 1 searx)
sans retirer aucun garde-fou. Les autres écarts de dépendances (`cryptography`,
`asyncssh`, `redis`, `bcrypt`) restent *structurels* : l'index de wheels
Chaquopy plafonne ces paquets. La dette aiohttp, initialement laissée ouverte,
a été traitée en R165 (section suivante).

= Montée aiohttp 3.14.5 et fin des patchs de compatibilité (R165)

La tentative de recompilation menée dans un répertoire temporaire a réussi :
*aiohttp 3.14.5* — version exacte demandée par `requirements-slim.txt` du
submodule `v0.13.5` — et ses dépendances natives ont été cross-buildées pour
`android_24_arm64_v8a` avec le clang du NDK (API 24), les en-têtes du prefix
PyO3 et `libpython3.13.so`. Deux versions de Cython ont été nécessaires (3.1.4
pour `frozenlist`, 3.3.0 pour `yarl` et `propcache`) ; `aiohttp` et `multidict`
embarquent leurs sources C pré-générées. La méthode complète, les neuf wheels
et leurs empreintes SHA-256 sont consignés dans `docs/aiohttp-android.typ`
(PDF associé) et rejouables via `scripts/build-aiohttp-wheels.sh`, qui travaille
exclusivement dans l'arbre du projet.

Les pins de `requirements-min.txt` remplacent le plafond `[PIN-REPO]` 3.10.10
par `aiohttp==3.14.5`, `multidict==7.2.1`, `yarl==1.25.1`,
`frozenlist==1.8.0`, `propcache==0.5.4`, `aiohappyeyeballs==2.7.1`,
`attrs==26.1.0` et `idna==3.20`. Les quatre patchs liés au non-montage de
version sont retirés : `31-utils__oauth.py.patch`, `36-utils__aws.py.patch`,
`38-compat-aiohttp-middlewares.patch` et le hunk P148 de
`20-routers__auths.py.patch`, régénéré par `diff -u` depuis la source amont.
La chaîne passe de *44 à 41 patchs* (31 backend, 9 frontend, 1 searx) avec
*32 appliqués, 9 déjà, 0 échec*.

Les garde-fous évoluent sans être affaiblis : `check_apk.py` exige désormais
les `dist-info` des six paquets natifs reconstruits et l'absence du helper
`client_session_kwargs` dans `utils/aws.pyc` ; il vérifie en outre le marqueur
de version `0.0.82_beta` et l'absence de `0.0.81` dans `android_fm.pyc`.
`test_p154.py` contrôle les pins, les wheels (tags, suffixes `.so`, cohérence
du `RECORD`), le retrait des patchs et le retour du code amont ; `test_p159.py`
est aligné sur la nouvelle version. Le numéro de version de l'application est
relevé dans `app/build.gradle` (`versionName '0.0.82_beta'`) et dans le pied de
page `/fm` (`_FM_VERSION`, trace P101). Le tag `v0.0.82_beta` est une
*prerelease* : la release stable `v0.0.81` reste `Latest`.

La première CI du tag (`#46076329015`) a échoué à l'installation des paquets
Python : les wheels renommaient les `.so` de `linux-gnu` vers `linux-android`
sans mettre à jour leur `RECORD`, et pip ajoutait une ligne vide pour le vrai
fichier, sur laquelle Chaquopy faisait `int('')`. Les empreintes des cinq wheels
natifs ont été recalculées, `scripts/normalize-aiohttp-wheel.py` figé comme
étape obligatoire de la normalisation, et le contrôle `RECORD` ajouté à
`test_p154.py` (détails dans `docs/aiohttp-android.typ`). Le tag est recréé sur
le commit correctif ; aucun patch ni garde-fou n'est affaibli. La CI suivante
(`#46077668862`) a validé le build mais échoué sur 12 faux positifs de
`check_apk.py` : la recherche des `dist-info` était faite dans `app.imy` alors
que Chaquopy les place dans `requirements-common.imy`. Le contrôle y a été
déplacé (sans être assoupli) : il exige toujours les six versions reconstruites,
et l'absence du helper P154 reste vérifiée dans `aws.pyc` de `app.imy`.

= Intégration d'Open Terminal et du mini-Debian (P160–P163)

La livraison suivante est une *prerelease* `v0.0.82_ot_beta`. La prerelease
`v0.0.82_beta` déjà publiée reste inchangée et `v0.0.81` demeure la release
stable `Latest`. Le numéro de version est relevé dans `app/build.gradle`, le
pied de page `/fm` et les contrôles APK ; les références à `0.0.82_beta` dans
les sections précédentes sont historiques.

Deux submodules sont ajoutés sans toucher à `vendor/open-webui`, figé sur
`v0.13.5` : *Open Terminal* `v0.19.1` (MIT) et *proot-distro* `v5.10.3`
(GPL-3.0-only). proot-distro sert uniquement d'orchestrateur Python ; le binaire
`proot` et deux bibliothèques Android (`libtalloc.so.2`,
`libandroid-shmem.so`) sont embarqués avec un rootfs *Debian trixie* arm64
contenant `bash`, `apt` et `git`. L'ensemble est extrait par
`MainActivity.prepareMiniDebian()` vers `getFilesDir()/minidebian` (mémoire
interne), une fois par version d'APK, avec restauration du bit exécutable —
voir P167 : `Android/data` est monté en `noexec`.

Le service tourne sur `127.0.0.1:8889`, lancé en thread daemon après la
disponibilité d'Open WebUI, comme SearXNG sur `8888`. La clé API est générée
une seule fois dans `data/open-terminal-api.key` (mode `0600`) et la connexion
machine `embedded-open-terminal` est forcée dans `machines.connections`. Les
commandes et le shell interactif : depuis P194, le WORK (`/root/work`) vit DANS
le rootfs ; le « storage » est supprimé en v0.0.82 — seul `/root` reste la
racine des données du mini-Debian (SAF) et `/root/work` la zone de jonction. Le
préfixe proot ne porte que les binds système `/dev`, `/proc`, `/sys`. Les
options `-R`/`-S` sont proscrites car elles lieraient
`$HOME`, donc le répertoire de données et ses secrets. Trois patchs de
compatibilité Chaquopy évitent les imports indisponibles (`grp`, `pwd`,
`watchfiles`) et l'absence de `dist-info` du paquet Open Terminal.

La page `/fm` gagne deux entrées dans « Paramètres », avec point vert ou rouge
selon l'état du service. L'onglet *Shell root* utilise un vrai *xterm.js* 6.0.0
avec `FitAddon` et `WebLinksAddon` ; les entrées et sorties passent par le
relais HTTP local `/fm/ot/*`, qui ajoute la clé côté serveur. Le WebSocket
navigateur n'est pas utilisable (en-têtes d'identification et token de premier
message), ce qui motive ce relais. Deux actions de réinitialisation sont
proposées : reconstruction de l'environnement en conservant `/root/work`, ou
effacement complet de ce répertoire. Les deux consomment un marqueur au
démarrage, recréent le conteneur et la clé, puis redémarrent l'application.

Les contrôles `check_apk.py` exigent désormais les assets mini-Debian, les
modules `open_terminal` et `proot_distro`, les fichiers xterm et l'absence de
clé dans le HTML ; les tests `test_p160.py`, `test_p161.py`, `test_p162.py` et `test_p163.py`
couvrent la reconstruction, le rendu et les deux modes de reset. La procédure
complète, les versions figées et les limites de la validation matérielle sont
décrites dans `docs/minidebian-android.typ`.

= Correctifs de la prerelease `v0.0.82_ot_beta` (P164)

La première publication de la prerelease a livré un Shell root inopérant sur
appareil. La console WebView affichait `Uncaught SyntaxError: Unexpected token '.'`
à la ligne 184 de `/fm?folder=settings&tab=ot_shell` et `ot_service`, puis
`Uncaught TypeError: FitAddon is not a constructor`. Trois causes indépendantes
ont été identifiées et corrigées.

#figure(
  caption: [Trois pannes rapportées, causes et correctifs P164.],
  table(
    columns: (25fr, 37fr, 38fr),
    inset: 6pt,
    table.header([*Symptôme*], [*Cause*], [*Correctif*]),
    [`Unexpected token '.'` sur `/fm`],
      [Point-virgule avant `.catch` dans le relais de reset : tout le bloc `<script>` était rejeté],
      [Chaîne `.then(...).catch(...)` continue],
    [`FitAddon is not a constructor`],
      [Les paquets UMD 6 exposent un espace de noms (`FitAddon.FitAddon`), pas le constructeur],
      [Fonction `ctor(o,n)` acceptant les deux formes ; `fitAddon.fit()` remplace `term.fit()` inexistant],
    [Démarrer / arrêter sans effet],
      [uvicorn relancé avant la libération du port `8889`],
      [Attente de la fin du serveur, puis relance ; refus d'une seconde instance],
  )
)

À la demande utilisateur, le Shell root est désormais une iframe autonome
`/fm/ot/terminal`, comme le « Moteur de recherche » de SearXNG : l'onglet `/fm`
ne porte que l'iframe de classe `sxframe`, et xterm.js avec son relais HTTP vit
dans une page isolée. Les boutons de pilotage du service restent dans l'onglet
*Service*. Le redimensionnement du PTY et la clé API côté serveur sont
inchangés.

Le test `test_p164.py` valide la syntaxe de tous les blocs JavaScript par
`node --check`, la chaîne de reset, la résolution UMD dans un VM Node sur les
fichiers livrés et la répartition des boutons. `test_p162.py` couvre l'iframe,
`test_p163.py` la libération du port. `check_apk.py` exige le marqueur P164 et
les chaînes de l'iframe et de la fonction `ctor()` dans `android_fm.pyc`, et refuse
le retour des constructeurs globaux ou du point-virgule fautif. Les contrôles
précédents ne sont pas assouplis.

La prerelease est republiée sur le commit `45661ba` : tag supprimé puis recréé,
CI `46089763471` *verte*, APK release (`cd4345ff…`) et debug (`4add69de…`)
vérifiées, signature inchangée. `v0.0.81` reste la release stable `Latest`.

= Ajustements P165 (sidebar et démarrage)

Deux retours après la republication : « Shell root ne doit pas apparaître dans
la sidebar sous Paramètres » et « le shell root ne démarre pas ». Les avertissements
`P104 disconnect … reason=transport close` visibles dans `serveur.log`
correspondent à des fermetures de WebSocket Open WebUI lors des rechargements de
`/fm` : le Shell root utilise le relais HTTP et n'est pas concerné.

L'entrée *Shell root* est retirée de la liste *Paramètres* ; l'accès passe par
*Open Terminal* puis son sous-onglet. L'iframe n'est plus en chargement différé.
Quand `/fm/ot/session` ne reçoit pas d'identifiant de session — service arrêté au
démarrage ou depuis *Service*, réponse HTTP 503, erreur de connexion — la route
appelle `service_control('open_terminal', 'run')` puis réessaie pendant cinq
secondes. Aucun bouton de pilotage n'est réintroduit dans le Shell root ; si le
relais reste indisponible, l'iframe indique « service arrêté — démarrez-le dans
l'onglet Service ».

`test_p165.py` valide le démarrage à la demande sur un serveur local isolé et
l'absence de relance inutile ; `test_p164.py` contrôle la sidebar et le
chargement de l'iframe ; `check_apk.py` exige le marqueur P165 dans
`android_fm.pyc`. Republication finalisée en P166.

= PTY indisponible sur appareil (P166)

L'utilisateur a ensuite rapporté « MachineRequestError: Out of PTY devices —
too many active terminals or processes » dès l'ouverture du shell. Le chemin
P165 ouvrait une session à chaque chargement de l'iframe ; quand
`pty.openpty()` échoue sur Android, la réponse HTTP 503 était interprétée comme
un service arrêté et le relais relançait uvicorn vingt fois sans jamais obtenir
de session.

La limite `OPEN_TERMINAL_MAX_SESSIONS=1` est posée dans `android_main.py`. La
route `/fm/ot/session` sonde d'abord la sortie du shell existant et le réutilise
sans consommer de PTY supplémentaire ; le démarrage à la demande de P165 reste
actif si le relais est réellement indisponible. En dernier recours, un échec de
`pty.openpty()` ouvre le shell bash sous proot avec des tubes (`backend=pipe`) :
la saisie est rejouée dans le tampon d'affichage, la lecture vient du tube, le
redimensionnement est ignoré proprement et la session nettoie son groupe de
processus. Les commandes continuent donc de s'exécuter dans le mini-Debian, sans
prompt interactif. Le repli propage également `LD_LIBRARY_PATH` depuis
`OPENWEBUI_ANDROID_PROOT_LIB`, comme le chemin PTY : sans ce réglage, le binaire
`proot` embarqué ne trouve pas ses bibliothèques bionic sur l'appareil, même si
le test réussit sur un hôte Linux.

Des lignes `P166` journalisent l'échec de `openpty`, l'état de `/dev/ptmx` et de
`/dev/pts`, le nombre de sessions, la limite et les chemins proot/rootfs/work.
Elles sont consultables dans `/fm → Journaux → serveur.log` lorsque « Logs
fichier » est activé ; l'iframe mentionne alors « shell sans PTY — détails dans
Journaux ». `check_apk.py` exige les marqueurs `P166` dans
`open_terminal/main.pyc` et `android_fm.pyc`, ainsi que
`OPEN_TERMINAL_MAX_SESSIONS` dans `android_main.pyc` : ce durcissement évite de
livrer une APK contenant l'ancien code limité au seul PTY alors que les patchs
sont bien présents dans le dépôt. Les contrôles antérieurs restent inchangés.

`test_p166.py` simule l'absence de PTY, valide l'exécution d'une commande dans le
mini-Debian en mode tube, l'environnement transmis à `Popen` et la limite d'une
session ; `test_p165.py` confirme la réutilisation du shell. Les quinze tests
passent.

Le tag `v0.0.82_ot_beta` est supprimé puis recréé sur le commit `c8a59cd` ;
le run CI `46094209740` est *vert* en 6 min 17 s. La release est republiée en
*prerelease* le `2026-11-28T01:45:43Z`. `v0.0.81` reste la release stable
*Latest* et `v0.0.82_beta` demeure inchangée.

L'APK release fait 313 151 611 octets, avec un SHA-256 commençant par
`7ec012eab` et se terminant par `929877`. Elle est signée par le certificat
`CN=OpenWebUI Android, O=FredSources`, dont l'empreinte est reportée ci-dessous.
L'APK debug fait 324 216 008 octets (SHA-256 `4f7744cb…71c14b9`, signature
Android Debug). Les deux passent `apksigner verify` et `check_apk.py`, y compris
les marqueurs P164/P165/P166 et la limite d'une session. La validation
matérielle du shell reste à confirmer sur l'appareil grâce aux lignes `P166` de
`serveur.log`.

Empreinte du certificat release :
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`.

= Volume exécutable interne (P167)

Après la livraison P166, l'appareil a renvoyé
`[Errno 13] Permission denied: '/storage/emulated/0/Android/data/org.openwebui.android/files/minidebian/proot'`.
Le bit exécutable était bien posé, mais Android monte `Android/data` en
`noexec` : aucun binaire ne peut y être lancé. Le relais `/fm/ot/session`
interprétait cette erreur applicative comme une panne du service et relançait
uvicorn vingt fois de suite, masquant la vraie cause.

La correction sépare deux racines, sur le modèle de Termux :

- *données utilisateur* — `getExternalFilesDir()` conserve la base, la
  configuration et `/root/work` (les deux modes de réinitialisation gardent
  leur sémantique) ;
- *volume exécutable* — `getFilesDir()` (mémoire interne) reçoit `proot`, ses
  bibliothèques bionic, l'archive et le rootfs extrait, ainsi que l'état
  d'exécution de proot-distro (`XDG_DATA_HOME`). Cet emplacement est
  exécutable et, point demandé explicitement, *effacé automatiquement à la
  désinstallation* de l'APK.

`MainActivity` transmet désormais les deux racines à `start_server(port,
files_dir, exec_dir)` ; l'ancienne copie externe et son marqueur sont supprimés
au premier démarrage pour éviter qu'une mise à jour ne relise le chemin
`noexec`. Une migration copie les binaires et l'archive d'une installation
antérieure vers le volume interne. Le diagnostic `P167` est journalisé dès
qu'`OSError` empêche le lancement de `proot`, et `/fm/ot/session` ne relance le
service que sur une erreur de connexion : un `Errno 13` remonte immédiatement
avec un message invitant à installer une version P167 ou supérieure.

`scripts/test_p167.py` valide les deux racines, les deux modes de
réinitialisation et l'absence de
relance sur `Permission denied`. `check_apk.py` exige désormais `getFilesDir`
dans les `classes.dex`, `OPENWEBUI_ANDROID_EXEC_HOME` dans `android_main.pyc`
et `P167` dans `open_terminal/main.pyc` et `android_fm.pyc` : justification —
sans ces marqueurs, une APK pourrait embarquer l'ancien chemin `noexec` alors
que les patchs sont présents dans le dépôt (piège déjà rencontré aux P164 à
P166). Aucun contrôle existant n'est assoupli.

*Livraison* — le tag `v0.0.82_ot_beta` est recréé sur `cb7b29c` ; le run CI
`46131420884` est vert en 8 min 58 s et la release est republiée en
*prerelease* le `2026-11-28T09:47:11Z`. `v0.0.81` reste `Latest`, `v0.0.82_beta`
est inchangée. L'APK release fait `313 162 371` octets (SHA-256
`6a56166432895fc2eb6998b8f83b46cbfe2b6cced02edb59b65ad9c66b7192f6`) et porte
l'empreinte stable `7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`.

= Retour d'action et exécutabilité du volume (P168)

Après la livraison P167, l'appareil a renvoyé un `Errno 13` sur
`/data/data/org.openwebui.android/files/minidebian/proot`. Ce chemin est
précisément `getFilesDir()`, donc le volume interne attendu : le diagnostic P167
qui parlait encore de `Android/data` était trompeur. La cause la plus probable
est la perte du bit exécutable : les assets Android ne le conservent pas et
`prepareMiniDebian()` ne le repositionnait que lors de l'extraction, avant de
s'arrêter sur le marqueur de version.

Le chmod est désormais réappliqué au démarrage même quand le marqueur correspond
(côté Java) et avant chaque ouverture de shell (`android_proot_prefix()`). Le
journal P168 enregistre l'errno, le mode du fichier, `os.access(X_OK)` et la
racine (`interne` ou `externe(noexec)`) : si le refus persiste, ces éléments
permettront de distinguer une politique SELinux d'un montage `/data` verrouillé,
sans répéter le faux diagnostic.

À la demande explicite de l'utilisateur, les boutons Démarrer, Arrêter et
Redémarrer affichent immédiatement l'action en cours : le pont Java est appelé
dans un `setTimeout`, ce qui laisse le navigateur peindre le message ; la barre
de boutons est désactivée le temps de l'action, puis le résultat réel renvoyé par
`service_control` — le pont Java ne renvoie plus un « ok » muet. « Redémarrer
l'application » affiche une confirmation avant l'extinction. Le patch
`07-android_fm-service-feedback.patch` porte ces changements.

*Livraison* — le tag `v0.0.82_ot_beta` est recréé sur `2de40d4`. Le premier run
CI `46138012479` a échoué : le marqueur `P167` avait disparu des `.pyc` quand le
diagnostic était devenu `P168 …`. Le correctif `2de40d4` conserve les deux
marqueurs dans la chaîne `P167/P168 exécution refusée` ; le run `46139047935`
est vert en 6 min 11 s et la release est republiée en *prerelease* le
`2026-11-28T11:21:46Z`. `v0.0.81` reste `Latest` et `v0.0.82_beta` est
inchangée. L'APK release fait `313 162 979` octets (SHA-256
`aa7c41037c1fba0b0cd8b3d75eb3c91b1dc8ef621d59cdcb7b970f0f701b1273`) et porte
l'empreinte stable
`7fa25845d80017c8cd81669ec2955de6d21b2d7ac4a5a0d5f0fa981866dc34e4`. Les 17
tests passent et `check_apk.py` valide les deux APK téléchargées.

= Actualisation, restauration et stockage (P169)

Trois points remontés après P168 sont corrigés. Le sous-onglet « Moteur de
recherche » dispose d'un bouton *Actualiser* : la fenêtre SearXNG est rechargeable sans quitter `/fm`, avec un cache-buster `?_=` et un retour visuel
(`⏳ Actualisation…`, puis « page rechargée » ou « inaccessible »). La
dernière URL `/fm` est mémorisée dans `SharedPreferences["last_fm_url"]` et
restaurée par `restartApp()` : « Redémarrer l'application » ne renvoie plus sur
le chat. La clé est purgée quand `versionCode` change, pour éviter de rouvrir
une page devenue invalide.

L'état des services dans `/fm` est mesuré par une connexion TCP sur le port
réel (8888 et 8889), et non plus par la seule variable du thread : un service
déjà à l'écoute n'est plus affiché « arrêté » après un redémarrage de
l'application. `service_control("restart")` attend la libération du port puis
son ouverture effective avant d'afficher le résultat, et `_ot_actif` est remis
à `False` dans un `finally` pour ne pas figer l'état après une erreur.

Depuis P194 (confinement), plus aucun dossier externe n'est lié au conteneur :
les données vivent DANS le rootfs mini-Debian
(`getFilesDir()/proot-distro/containers/minidebian/rootfs/root`), le home
`/root` vu nativement par le shell root, exposé au navigateur de fichiers par
le fournisseur SAF ajouté en P173. Depuis v0.0.82, le « storage » est supprimé
et la zone de jonction unique est `/root/work` (la seule que le navigateur de
fichiers open_terminal montre). Les binaires restent dans `getFilesDir()/minidebian`
(internes, exécutables) : le home de données ne doit jamais être confondu avec
le volume d'exécution, sinon `proot`
retomberait sous `noexec`. Suivant Termux (`TermuxInstaller.java`), les droits
des binaires extraits sont posés avec `Os.chmod(..., 0700)` — et non plus
seulement `setExecutable(true, false)` — au premier démarrage et à chaque
redémarrage.

Depuis P168, le logger `open_terminal` n'a pas de handler fichier : le refus
d'exécution est journalisé directement dans `serveur.log` via
`android_logs.journal()` avec le marqueur `P167/P168/P169 exécution refusée`,
l'errno, le mode, `X_OK` et la racine. `check_apk.py` exige désormais
l'*absence* d'`OPENWEBUI_ANDROID_STORAGE` dans `android_main.pyc` (un ancien
APK avec le marqueur créerait un `/root/storage` fantôme) et les constantes
P191/P197 dans `open_terminal/env.pyc` : sans ces marqueurs, une APK pourrait
embarquer l'ancien
comportement alors que les patchs sont présents dans le dépôt. Aucun contrôle
existant n'est assoupli. `scripts/test_p169.py` valide le bouton, la
restauration, le home, la sonde de port et le journal direct ; les 18 tests
passent et `apply_patches.sh --check` reconstruit `src/` à l'identique, 0 échec.

= Exécutabilité Android 10+, SAF et service 8889 au boot (P171/P172/P173)

Le diagnostic de l'appareil a été décisif : `mode=0o700`, `X_OK=True`,
`racine=interne`, mais `errno=13` à l'`execve` de `proot`. Le bit exécutable
était donc bon ; le refus venait de la politique W^X/SELinux d'Android 10+, qui
interdit à une application ciblant SDK 29+ d'exécuter un fichier situé dans son
répertoire de données inscriptible. Termux contourne cela en restant
volontairement en `targetSdkVersion 28` (voir son wiki « Termux and Android
10 »). `app/build.gradle` cible désormais 28, comme Termux, sans changement de
`minSdk` (24) ni du périmètre des binaires. L'APK étant diffusé sur GitHub et
non sur le Play Store, la règle lint `ExpiredTargetSdkVersion` (qui exige 33+)
est désactivée dans le bloc `lint` : sans cela, `lintVitalRelease` fait échouer
la compilation de la release avant toute publication (P174).

La variante `jniLibs/<abi>/lib*.so` + `nativeLibraryDir`, compatible Play
Store, ne suffit pas ici : elle rendrait exécutable `proot` seul, mais pas les
`/bin/bash`, `apt` et `git` du rootfs Debian, qui restent des fichiers de
l'application. Comme l'APK est distribué sur GitHub et non sur le Play Store,
le ciblage 28 est conservé. Le home de données reste distinct du volume
exécutable interne.

À la demande de l'utilisateur, qui voit apparaître un dossier visible quand il
lance Termux ou Acode, le home du mini-Debian est exposé exactement comme
Termux : un `DocumentsProvider` SAF (`MiniDebianDocumentsProvider`, authority
`org.openwebui.android.minidebian.documents`) publie, dans le navigateur de
fichiers, la racine du rootfs :
`getFilesDir()/proot-distro/containers/minidebian/rootfs/root` (P194) — le
`/root` vu nativement par le conteneur. Depuis v0.0.82 le « storage » est
supprimé : seule la zone de jonction `/root/work` est partagée avec le
navigateur de fichiers d'Open Terminal. Aucun dossier public legacy n'est créé
et aucun marqueur de chemin n'est nécessaire : Java et Python utilisent le même
emplacement, qui EST `/root` vu nativement par le conteneur — plus aucun bind
externe.

Enfin, Open WebUI préchargeait les specs des tool servers (`machines.connections`
→ `127.0.0.1:8889/openapi.json`) avant que le service Open Terminal ne soit
lancé : d'où `Initialized 0 tool server(s)` et `Connect call failed` dans
`serveur.log`. `_start_open_terminal()` est désormais appelé avant l'import de
`open_webui.main`, et le thread de warm-up a été supprimé. En complément,
`machines.connections` est écrit avec `enabled=false` au départ, puis réactivé
par `_activer_machine_locale()` dès que 8889 répond : même si l'import du
service dépasse la fenêtre d'attente, le préchargement ne peut plus logger
d'erreur réseau. `scripts/test_p171.py` vérifie le ciblage SDK, le fournisseur
SAF et l'ordre de démarrage ; `scripts/check_apk.py` contrôle que les deux classes SAF sont bien
présentes dans les dex de l'APK, afin qu'un dossier créé mais non enregistré ne
passe pas inaperçu.

= Publication idempotente des tags recréés (P170)

Republier une *prerelease* impose de supprimer puis recréer le tag : GitHub
transforme alors l'ancienne release en brouillon `untagged-*`. L'action
`softprops/action-gh-release@v2` voyait deux objets pour le même tag et
échouait à la finalisation avec `already_exists` puis `Too many retries`,
après avoir pourtant téléchargé les deux APK. Le workflow
`.github/workflows/build-apk-submodule.yml` nettoie désormais, avant toute
publication, la release portant le tag courant et les brouillons orphelins
dont les noms d'assets contiennent ce tag. `overwrite_files: true` est posé
explicitement. Le nettoyage est idempotent et ne touche ni les autres tags ni
les brouillons sans rapport. `scripts/test_p170.py` rejoue le nettoyage sur des
releases factices et vérifie que seules les deux entrées concernées sont
supprimées.

= Notes de release : diff depuis la dernière release (P199)

Toute release (stable ou prerelease) publie dans son corps le *diff entre la
dernière release existante et le commit courant*. L'étape « Corps de release »
du workflow construit :

- les composants embarqués (Open WebUI, SearXNG, Python, chaîne de patchs) ;
- « Modifications depuis \<base\> » : liste des commits
  (`git log --no-merges BASE..HEAD`, 100 au plus), bilan
  `git diff --shortstat` et lien de comparaison GitHub (`compare/`);
- le commit publié (SHA court).

`actions/checkout` passe en `fetch-depth: 0` : un clone superficiel ne permet
ni de calculer la base ni de lister les commits.

*Base normale* : `git describe --tags --abbrev=0 HEAD^`, c'est-à-dire le
dernier tag atteignable avant le commit publié (`v0.0.81` pour `v0.0.82`).

*Cas du tag déplacé* (mise à jour d'une release existante, même version) : la
base n'est pas la release d'avant, mais l'*ancien commit de la même version*.
L'annotation du tag porte une ligne `Remplace: <ancien sha>` :

```bash
git tag -a v0.0.82 <nouveau-sha> -m "v0.0.82 — ..." \
  -m "Remplace: <ancien-sha>"
```

Le SHA est relevé *avant* la suppression du tag. Le workflow lit cette ligne et
calcule `ancien..nouveau` ; le corps l'annonce (« tag déplacé »). Sans cette
annotation, un tag déplacé serait comparé à la release précédente (`v0.0.81`),
ce qui masquerait ou mélangerait les changements propres à la mise à jour.

Les notes automatiques de GitHub (`generate_release_notes`) sont désactivées :
elles ajouteraient un second « Full Changelog » comparant la release précédente
au tag, en contradiction avec la base choisie pour un tag déplacé. Le corps
généré ci-dessus est donc l'unique source du diff.

Si la base et le commit publié sont identiques, le corps affiche « Aucun
changement de code… ». `scripts/test_p199.py` rejoue l'étape sur des dépôts
temporaires (release normale, tag déplacé, même commit).

= Pistes d'évolution

- Mise à jour in-app de l'APK (GitHub Releases) ;
- profils multiples de configuration (`openwebui.env` prêt) ;
- base vectorielle locale : passage à un index ANN (hnswlib) si les volumes
  dépassent 100 000 fragments ;
- signature release et publication (Play Store non visé).

= Diagnostic P175 — faux « ouverture impossible », shell mort et SearXNG (2026-11-29)

L'instance en cours répondait sur `127.0.0.1:8080` (Open WebUI) et
`127.0.0.1:8889` (Open Terminal). Les journaux fournis montraient une création
de session réussie (`pid`, `backend=pipe`) suivie de `No connected user shell`.
Deux défauts se cumulaient : le relais `/fm/ot/session` omettait le champ
`status: 'ok'` attendu par l'iframe, et le processus `proot` mourait après le
`Popen` — sa sortie était donc invisible, le sondage filtrant les sessions
mortes. Le repli pipe capture maintenant son code de retour et sa sortie dans
`serveur.log` et dans le message d'erreur affiché ; `scripts/test_p175.py`
vérifie la normalisation et le diagnostic.

Le redémarrage SearXNG ne libérait pas le socket : `shutdown()` sans
`server_close()` laissait le port 8888 occupé, le nouveau `make_server`
échouait silencieusement et l'interface annonçait un succès. La procédure
attend désormais la libération effective du port puis son ouverture avant de
confirmer le redémarrage.

Le root SAF est affiché sous le nom « openwebui » avec le commentaire
« stockage sheel », comme demandé (P175) ; seul le libellé change, pas le
chemin physique `rootfs/root` (v0.0.82 — l'ancien « storage » a été supprimé).

= Shell pipe : temporaire proot et WebSocket du relais (P176/P177)

Les journaux de la build P175 ont enfin donné la cause de la mort du shell :
`proot warning: can't canonicalize /data/data/com.termux/files/usr/tmp/` puis
`proot error: can't create temporary directory`. Le binaire embarqué est une
build Termux qui utilise ce chemin en dur lorsque `PROOT_TMP_DIR` est absent.
`_prepare_env()` pose déjà `TMPDIR` dans l'espace privé de l'application ;
`_ensure_open_terminal()` le recopie désormais vers `PROOT_TMP_DIR` avant
l'ouverture de la session. Le message `$PATH=(null)` accompagnant l'échec est
traité dans les deux chemins de lancement (PTY et repli pipe) : le PATH Debian
est posé explicitement dans l'environnement du shell.

Le second bloc de journaux montrait
`WSServerHandshakeError: 401` sur `/execute?user_id=…` et `404` sur
`/events?user_id=…`. La cause était `ws="none"` dans la configuration uvicorn
du service 8889 : cela désactive toutes les routes WebSocket. `/events`
n'ayant pas de route HTTP équivalente répondait 404, tandis que `/execute`
retombait sur sa route HTTP protégée par la clé API (401). Le service est
relancé en `ws="auto"` ; le relais OpenWebUI → 8889 retrouve ses connexions
WebSocket.

`scripts/test_p176.py` vérifie les deux correctifs dans les sources et les
patchs, puis rejoue l'établissement d'une connexion WebSocket sur le port
d'essai 8090 pour
`/events` et `/execute`. `scripts/check_apk.py` exige désormais les marqueurs
`P176 PATH Debian` et `P177 WebSocket 8889` dans les `.pyc` embarqués : sans
ces chaînes, la source pouvait être corrigée dans le dépôt alors que l'APK
livrée conservait l'ancien comportement. Aucun contrôle existant n'est assoupli.

Note de rigueur — `curl_cffi` : les formulations précédentes (« natif
inembarquable », « pré-curl_cffi ») étaient inexactes. `curl_cffi` est une
liaison C/cffi vers `curl-impersonate`, et Termux distribue
`python-curl-cffi` ; PyPI fournit des wheels Android cp313. Le vrai verrou
n'était pas `curl_cffi` lui-même mais sa dépendance `cffi >= 2.0` (aucun wheel
Android : Chaquopy plafonne à 1.17.1). `cffi` est en outre une dépendance
partagée d'Open WebUI (`cryptography`, `bcrypt`, `argon2`). Le dégel est décrit
dans la section « Dégel SearXNG et `cffi` 2.x ».

= Shell root : rootfs glibc vérifié et sortie propre (P178/P179)

Le second essai sur l'appareil a montré deux problèmes supplémentaires. D'une
part `proot warning: Looks like there is case-insensitive file system in
/storage/emulated/0/Android/data/…/files/tmp/proot_f2fsbug_*: File exists` :
la build P176 avait positionné `PROOT_TMP_DIR` à partir de `TMPDIR`, donc sous
`Android/data` (FUSE insensible à la casse et `noexec`). Le répertoire
temporaire de `proot` est désormais `getFilesDir()/tmp`, dans le même volume
interne que le binaire et le rootfs. Termux n'est qu'une référence de
fonctionnement pour `proot` ; le système de fichiers reste celui de l'application.

D'autre part `proot error: '/bin/bash' not found (root = …/rootfs, cwd =
/root/work, $PATH=(null))`. Le message ne distinguait pas un rootfs absent, un
rootfs vide et un simple lien `usrmerge` non résolu. La cause a été reproduite
localement : `tarfile.extractall(..., filter="data")` lève `AbsoluteLinkError`
sur `./etc/alternatives/awk -> /usr/bin/awk` et interrompt l'extraction, qui
laisse un conteneur vide. L'archive étant embarquée, l'extraction utilise
`filter="tar"` (liens internes conservés, chemins traversants refusés).
`_diagnose_rootfs()` journalise dans `serveur.log` la présence du conteneur,
son nombre d'entrées, la cible de `/bin`, `/bin/bash`, `/usr/bin/bash`,
`/usr/bin/git` et l'archive. Un conteneur sans bash est reconstruit depuis
`rootfs.tar.xz`, et le shell emploie `/usr/bin/bash` (chemin réel du Debian
trixie glibc) quand il existe. Depuis P194, les binds restent uniquement
systèmes (`-b /dev`, `-b /proc`, `-b /sys`) et l'espace de travail est natif
(`-w /root/work` dans le rootfs, jamais `-R`/`-S`).

Enfin, proot sortait avec le code 1 dès la fin de la première commande, ce qui
faisait croire au relais que le shell était mort. L'option `--kill-on-exit` est
ajoutée dans les deux chemins de lancement (PTY et repli pipe). Les marqueurs
`P178 --kill-on-exit`, `P179 PROOT_TMP_DIR`, `P179 diagnostic rootfs` et
`P179 shell Debian retenu` sont exigés dans les `.pyc` embarqués. Les scripts
`test_p178.py` et `test_p179.py` couvrent ces comportements sans appareil.

= Shell root : chargeur glibc exécutable (P180)

Le troisième essai confirme que le rootfs est désormais créé : la ligne
`P179 diagnostic rootfs` passe de `entrees=5` à `entrees=18`, avec
`/bin -> usr/bin`, `/usr/bin/bash=True` et `/usr/bin/git=True`. Le système de
fichiers utilisé reste celui d'Open WebUI Android ; Termux n'a servi que de
référence pour l'invocation de `proot`.

L'ouverture du shell échoue pourtant avec `execve("/usr/bin/bash"):
Permission denied`. La reproduction locale est exacte : retirer le bit
exécutable de
`usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1` (le chargeur glibc vers
 lequel pointe `/lib/ld-linux-aarch64.so.1`) produit le même message, alors
 que `bash` est en 0755. Le noyau exécute d'abord ce chargeur : un contrôle
 de présence ne suffit donc pas.

`_diagnose_rootfs()` journalise maintenant le mode et le résultat de
`os.access(..., os.X_OK)` pour `bash` et le chargeur.
`_repair_rootfs_executables()` remet le bit exécutable des fichiers ELF réels
du conteneur, liens exclus. `_probe_rootfs_shell()` lance réellement
`proot … /usr/bin/bash -c 'echo P180_PREFLIGHT_OK'` avec l'argv, le `PATH`, le
`LD_LIBRARY_PATH` et le `PROOT_TMP_DIR` du shell avant d'exposer l'iframe ; en
cas d'échec, il répare puis rejoue le test une fois. Le résultat est consigné
dans `serveur.log` sous `P180 preflight bash Debian`, et le marqueur
`P180 chmod loader et ELF du rootfs` est exigé dans le bytecode de l'APK.
`scripts/test_p180.py` reproduit l'erreur, valide la réparation, le pré-vol et
l'idempotence sans appareil.

= Shell root : chargeur réel et diagnostic invité (P181)

La validation appareil de P180 montre que le chargeur est en `0o755(X=True)`
et qu'aucun ELF n'avait de bit à corriger, mais que l'`execve` échoue encore.
Le champ `PT_INTERP` de `bash` vaut `/lib/ld-linux-aarch64.so.1` : dans le
rootfs usrmerge, `/lib` est un lien vers `usr/lib` *et* le chargeur est
lui-même un lien relatif. Sur l'appareil, cette résolution en deux étapes
mène à un chemin que le noyau refuse d'exécuter, alors que le fichier cible
est valide vu de l'hôte.

`_materialiser_chargeurs()` remplace le lien (visible sous `/lib` et
`/usr/lib`, même inode) par une copie réelle du fichier ELF en 0755 ; le
balayage P180 est étendu à tout `ld-linux*.so*` et
appliqué au démarrage avant le pré-vol. Le diagnostic affiche désormais
`P181 /lib/ld=lien->…` ou `fichier`. Si le shell échoue encore,
`_diagnose_invite()` emprunte `toybox`/`ls` depuis `/system` pour lire le lien
depuis le conteneur, exécute le chargeur directement et journalise
`LD_LIBRARY_PATH`, `LD_PRELOAD` et `PATH` sous `P181 diagnostic invité`. Les
marqueurs associés sont exigés dans le bytecode de l'APK et
`scripts/test_p181.py` couvre la matérialisation, l'idempotence, le pré-vol et
le diagnostic sans appareil.

L'exécution CI `46353100479` a révélé un défaut d'encodage dans le nouveau
garde-fou : `invité` avait été écrit en Latin-1 (`\xe9`) au lieu d'UTF-8
(`\xc3\xa9`), ce qui levait une `UnicodeDecodeError` au lieu de signaler un
marqueur absent. L'encodage a été corrigé, le décodage du message d'erreur
rendu tolérant, et le test vérifie désormais que tous les marqueurs `P18*`
du contrôle APK décodent en UTF-8 et figurent dans le bytecode compilé.

= Shell root : loader interne du proot (P182)

La revue croisée (recherche web, lecture du code source `termux/proot`,
analyse du binaire embarqué et revue complète du chemin Shell root) réfute
l'hypothèse d'un chargeur glibc défectueux. Le binaire `proot` livré porte
les chaînes `/data/data/com.termux/files/usr/libexec/proot/loader` et
`PROOT_LOADER` : il s'agit d'un build `PROOT_UNBUNDLE_LOADER`. Tant que
`PROOT_LOADER` n'est pas défini, proot réécrit chaque `execve` vers le loader
de l'application Termux, dont le répertoire privé appartient à un autre UID.
La traversée échoue en `EACCES` et `print_execve_help()` affiche
`execve("/usr/bin/bash"): Permission denied` pour tous les ELF — y compris
les binaires bionic du diagnostic et le chargeur testé directement. Les
correctifs P180 et P181 ne pouvaient donc pas agir.

P182 embarque le couple homologue issu de `proot_5.1.107.102_aarch64.deb` :
`proot` (SHA-256 `3621937c1c5a98d0d39ca599af573a6bc15128690606d535e8b05da00cec4f41`)
et son loader statique aarch64 (SHA-256
`1da54355333cca3fb6ee10e3b82a24df24fb230c99241ce83809bf9e240609b5`).
`PROOT_LOADER` est posé vers `filesDir/minidebian/loader` au démarrage
général et au démarrage du service 8889 ; son bit exécutable est restauré en
0700 à l'extraction Android et à chaque initialisation. Comme
`sanitized_environ()` ne filtre que les variables `OPEN_TERMINAL_*`, la
variable atteint les shells PTY et pipe. Le diagnostic `P181 diagnostic
invité` journalise désormais `PROOT_LOADER`, la présence du fichier et son
accès `X_OK`.

`check_apk.py` exige l'asset `assets/minidebian/loader`, les deux hashes du
couple et le marqueur `P182 PROOT_LOADER=` dans `android_main.pyc`.
`scripts/test_p182.py` valide le couple binaire, la propagation de
l'environnement, le bytecode compilé, le chmod Java et l'absence de tout
chemin loader étranger. La revue a aussi relevé que les sources intermédiaires
Chaquopy `app/build/python/sources` sont périmées ; l'APK P181 vérifiée
contient bien les marqueurs P176/P178/P179/P180/P181, ce qui écarte cette
piste pour la release livrée, mais impose un garde-fou bytecode systématique
avant publication.

= Shell root : PATH du rootfs, touches en double et barre Termux (P183–P186)

La validation appareil de P182 confirme le pré-vol Debian
(`P180 preflight bash Debian : OK`), mais le shell reste inutilisable :
`MachineRequestError: Maximum number of terminal sessions (1) reached`, aucun
binaire du rootfs n'est trouvé et chaque frappe apparaît deux fois dans
xterm.js. Quatre correctifs répondent à ces retours.

*P183 — dix sessions.* La limite `OPEN_TERMINAL_MAX_SESSIONS` passe de 1 à 10.
Une session vivait déjà dans /fm et bloquait toute ouverture ; le repli
`backend=pipe` ne consomme pas de PTY, et le nouveau bouton *Fermer* (P185)
libère explicitement une session.

*P184 — PATH du rootfs.* Sous Android, `PATH` est fourni par bionic
(`/product/bin:/apex/…:/system/bin`). Le `spawn_env.setdefault("PATH", …)` de
P176 le conservait : `which`, `ls` ou `git` du rootfs restaient invisibles. Les
deux chemins de lancement (PTY dans `02-android-proot-main.patch`, tube dans
`05-android-pipe-shell.patch`) remplacent désormais `PATH` quand
`OPENWEBUI_ANDROID_PROOT` est défini. La valeur est le standard Debian root
demandé : `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`.

*P185 — une seule frappe et fermeture.* Le repli tube n'écrit plus lui-même la
saisie dans le tampon : `bash -i` / readline échoent déjà sur stdout. Les deux
avertissements sans terminal de contrôle (`cannot set terminal process group`,
`no job control in this shell`) sont filtrés *après* le test d'EOF du lecteur.
Côté iframe, une session réellement nouvelle repart de `off=0` (`reuse: false`)
tandis qu'une réutilisation aligne `off` sur la longueur courante du tampon :
la sortie passée n'est plus rejouée. La route `/fm/ot/close` liste les sessions
du relais puis les supprime une à une par `DELETE /api/terminals/{id}`, sans
exposer la clé API au navigateur.

*P186 — barre de touches façon Termux.* La page du shell porte une barre fixe
`ESC`, `CTRL`, `Alt`, `Tab`, flèches, `Home`, `End`, `PgUp`, `PgDn`, `Suppr`,
`Retour arrière`, `|` et `~`. Les modificateurs `CTRL`/`Alt` s'arment puis
s'appliquent à la prochaine touche (contrôle = code du caractère masqué par
31, Alt = préfixe `Échap`). Les boutons sont *Ouvrir* (session fermée), *Réouvrir* (session
ouverte) et *Fermer* ; *Effacer* disparaît. Le viewport xterm garde un
ascenseur visible, `touch-action: manipulation` évite le double-tap et le
redimensionnement suit aussi `visualViewport` quand le clavier Android
s'ouvre.

`scripts/test_p183.py` couvre la limite, le PATH forcé dans les deux patchs et
le bytecode, le marqueur P184 dans `open_terminal/main.pyc`, l'echo unique, le
filtrage après EOF, `off` aligné, la route de fermeture et la barre de touches.
`check_apk.py` exige le marqueur `P184 forcé sous proot` dans le bytecode livré.

= `apt`, ascenseur tactile et relais WebSocket (P187–P189)

La validation appareil de P186 confirme la barre de touches, mais laisse trois
défauts : `apt update` et `apt install` échouent dans le mini-Debian, le
défilement de l'historique reste inutilisable au doigt et le terminal natif
d'Open WebUI affiche « Connection interrupted ». Trois correctifs répondent à
ces retours.

*P187 — `apt` opérationnel.* Trois défauts de l'image cassaient `apt` :
un `sources.list` pointé sur un instantané daté (`snapshot.debian.org`), un
faisceau de certificats racine absent (`/etc/ssl/certs/ca-certificates.crt`,
paquet installé mais post-installation jamais exécutée), et le bac à sable
seccomp / utilisateur `_apt` d'apt 3.0, incompatibles avec proot. La fonction
`_prepare_minidebian_apt(rootfs)` réécrit `sources.list` vers la *release*
`https://deb.debian.org/debian trixie` (`trixie`, `trixie-updates`,
`trixie-security`), reconstruit le faisceau en concaténant les autorités de
`usr/share/ca-certificates/mozilla`, écrit `etc/apt/apt.conf.d/99android`
(`APT::Sandbox::Seccomp "false"`, `APT::Sandbox::User "root"`,
`Acquire::ForceIPv4 "true"`, `Acquire::Languages "none"`) et crée `/etc/hosts`.
Elle est appelée sur les trois chemins d'installation (rootfs déjà présent,
installé par proot-distro, extrait par `tarfile`) et reste idempotente. La mise
à jour du `sources.list` est faite en code, sans reconstruire l'archive.

*P188 — ascenseur tactile.* Ni le Shell root ni le terminal natif n'offraient
de défilement local : la molette est absente sur mobile et la barre xterm est
trop fine pour être attrapée dans une WebView. Les deux terminaux reçoivent des
boutons *début de l'historique*, *page précédente*, *page suivante* et *retour
au prompt* qui déplacent la vue sans envoyer de frappe au shell ; la barre
xterm passe à 14 px, `touch-action: pan-y` laisse le geste vertical faire
défiler et le `scrollback` du terminal natif monte à 10 000 lignes. La fonction
du Shell root est exposée sur `window` : les boutons sont du HTML statique,
hors du `IIFE` qui déclare `term`.

*P189 — relais WebSocket stable.* Le relais `_proxy_terminal_websocket`
(`routers/machines.py`) héritait du délai de lecture de 300 s d'aiohttp : une
session silencieuse (prompt inactif, programme en attente) était fermée et le
client affichait « Connection interrupted. Reconnecting… ». La connexion
amont n'a plus de délai de lecture (`sock_read=None`) et entretient la socket
par des PING (`heartbeat=30`).

`scripts/test_p187.py` vérifie les sources en *release* (plus d'instantané
daté), le fichier `99android`, le faisceau CA reconstruit, `/etc/hosts`,
l'idempotence, la tolérance à un rootfs absent et la page Service (URL, clé
masquée, affichage et copie à la demande via `/fm/ot/key`).
`scripts/test_p188.py` vérifie le défilement local du Shell root et du terminal
natif, la barre visible, l'absence de délai de lecture et le PING du relais.
`check_apk.py` exige `id="otnav"`, `/fm/ot/key`, `APT::Sandbox::Seccomp`,
`deb.debian.org/debian trixie` et `heartbeat` dans les fichiers compilés.

= Shell root : fake root proot-distro et écritures réelles (P190)

Après P187, `apt update` passe mais `dpkg` échoue en « Permission denied » sur
`rename(status -> status-old)` et sur `link()` de ses fichiers de secours
(`ANSI_X3.110.so`) : ces écritures vivent dans des répertoires possédés `0:0`
dans l'archive, et le refus vient du *noyau*, qui applique ses contrôles avec
l'uid RÉEL de l'app — le legacy `-0` du préfixe ne changeait que l'identité vue
par l'invité. Le modèle de référence est la session proot-distro qui fait
tourner `apt` sur le même téléphone (`--change-id=0:0 --link2symlink
--sysvipc -L`). P190 met le préfixe du Shell root à ce modèle (patch
`01-android-proot-runner.patch`) : `--link2symlink` transforme les liens durs
de secours de dpkg en symlinks, `--sysvipc` et `-L` complètent le couple
proot/distro embarqué, toujours sans `-R`/`-S` (binds explicites, jamais
`$HOME`/DATA_DIR).

La propriété réelle est traitée par l'auto-réparation (`android_main.py`) : la
sonde `_probe_rootfs_ecriture()` reproduit l'écriture exacte du noyau depuis
l'invité (`touch /var/lib/dpkg/.p190-probe` avec le même préfixe proot). Si le
noyau refuse (`False`), le rootfs est réextrait par `tarfile` non-root — la
seule voie qui rend les répertoires possédés par l'uid de l'app (l'extraction
ne peut pas `chown`) — le CLI proot-distro étant court-circuité pendant la
réparation (il recréerait la même propriété fautive). Un refus persistant
après réextraction est journalisé en clair. Enfin, l'errno exact de
`pty.openpty()` (cause du repli `pipe`) est maintenant journalisé en *ERROR*
via `android_logs.journal` : le handler du logger `open_terminal` filtrait les
WARNING et le diagnostic n'atteignait jamais `serveur.log`.

`scripts/test_p190.py` vérifie le patch et le runner générés sans `-0`, la
sonde et la réparation dans `android_main.py`, les garde-fous de
`check_apk.py`, le journal, puis le cas fonctionnel : sur un rootfs extrait
proprement la sonde répond `True`, et `False` quand l'écriture est rendue
impossible. `check_apk.py` exige le fake root `--change-id=0:0` dans
`runner.pyc`, le diagnostic `P190 pty.openpty() indisponible` dans
`main.pyc` et les marqueurs `P190 sonde écriture dpkg REFUSÉE` /
`P190 réparation` dans `android_main.pyc`.

= Terminal du chat : session backend `pipe` sur le websocket (P192)

Après P190, un `pty.openpty()` disparaît de la session `/fm` (le shell passe en
`pipe` : affichage et saisie par tubes), mais le *terminal natif* du chat
(`XTerminal.svelte`) reste inutilisable : « ne peut pas ouvrir de terminal ».
Le relais `ws_terminal` (`main.py`) ne connaissait que deux backends au moment
du *resize* : `pty` et `winpty`. Une session `pipe` tombait dans
`else:  # winpty`, qui lit `session["pty_process"]` : sur une session `pipe`
cette clé n'existe pas, d'où une `KeyError` immédiate à la connexion du
websocket `/api/terminals/{id}` — le résize envoyé à l'ouverture par le client
tuait la session avant le premier échange. P192 ajoute une branche dédiée
(`elif backend == "pipe":`) : le résize y est un simple no-op journalisé
(`log.warning("P192 resize websocket ignoré (backend pipe)…")`), l'affichage
et la saisie passant déjà par les tubes. `_do_resize` reste le chemin `pty`,
`process_info` est déjà gardé par `backend == "pty"`, et la lecture/écriture
/fermeture de session gèrent `pipe` depuis P166.

`scripts/test_p192.py` reproduit l'appareil (`pty.openpty()` forcé en échec),
ouvre une session en backend `pipe` sur le port 8893, s'y attache par
websocket (headers `x-user-id`/`x-session-id`, premier message
`{"type":"auth"}`), envoie un résize puis une frappe, et vérifie que la sortie
de la commande arrive — la connexion n'est plus tuée par la `KeyError` winpty.
Le mutant (branche winpty restaurée) fait échouer le test en
`ConnectionClosedError`, preuve qu'il détecte bien la régression.
`check_apk.py` exige `P192 resize websocket ignoré` dans `open_terminal/main.pyc`.

= Terminal /fm en backend `pipe` : retour de ligne et Entrée (P193)

Sur l'appareil, toute session passe en backend `pipe` (P166) quand
`pty.openpty()` échoue (P190), et le websocket la porte désormais sans
`KeyError` (P192). Deux symptômes subsistaient *spécifiquement en `pipe`*,
liés à l'absence de tty réel :

- *Sortie en escalier* : le relais repasse la sortie du shell telle quelle ;
  le tube n'applique pas ONLCR, donc chaque `\n` arrive nu au client
  (le terminal de l'appareil utilise `\r\n` comme fin de ligne et l'affiche
  alors comme un simple saut horizontal → les lignes s'empilent en escalier,
  *« même pour les autres lignes de sortie »*).
- *Entrée injoignable* : la touche Entrée du client (xterm.js envoie un
  `\r`) n'est pas un terminateur de ligne pour bash/apt qui lisent le tube
  *ligne à ligne* (mode non canonique du noyau). La frappe n'exécute rien et
  les prompts `[Y/n]` des `apt upgrade`/`install` ne peuvent plus être validés
  (*« je ne peux pas valider »*).

P193 émule les deux transformations de ligne du driver tty au niveau du
relais `pipe` de `open_terminal/main.py` (`_pipe_translate`), sans pty :

- *ONLCR à la lecture* du shell : `_PIPE_ONLCR = re.compile(rb"(?<!\r)\n")`
  remplace chaque `\n` *non précédé* de `\r` par `\r\n` — les `\r\n` déjà
  corrects (lignes de progression ASCII) et les `\r` seuls de progression
  (\r de retour chariot) sont préservés : plus d'escalier, tout ce qui
  nécessitait un retour de ligne affiché correctement.
- *ICRNL à l'écriture* vers le shell : `\r\n` puis `\r` sont convertis en
  `\n` (touches Entrée, complétions, collages multi-lignes), ce qui rétablit
  la *lecture ligne à ligne* de bash/read/apt : la touche Entrée exécute à
  nouveau les commandes et valide les prompts.

La constante `_PIPE_ICRNL_MARK` (« P193 repli pipe : émulation ONLCR/ICRNL
active (pas de PTY) ») est journalisée en `warning` à l'ouverture de chaque
session `pipe`, comme P166/P190 : le serveur.log de l'appareil permet de
confirmer que l'émulation est active pour la session qui affiche en escalier.

`scripts/test_p193.py` vérifie les marqueurs sources, le contenu exact du
patch 08, la sémantique ONLCR (queue `\n` nu → `\r\n`, `\r\n` préservés, `\r`
seul préservé) et ICRNL (toute `\r` → `\n`), puis le cas intégration sur le
vrai proot + rootfs minidebian : par tubes natifs, un `\r` exécute la
commande (`echo P193_OK`) et un prompt `read 'P? [Y/n]'` se valide par `y\r`
(`REP=y`) — précisément le scénario `apt upgrade` — sans aucun `\n` nu dans
la sortie reçue. `check_apk.py` exige le marqueur `P193 repli pipe` dans
`open_terminal/main.pyc`.

Comme pour P190/P191, le patch 08 s'ajoute à une zone déjà modifiée par le
patch 05 (repli pipe) : `patch --forward --dry-run` ne peut plus confirmer
« déjà appliqué » pour ces deux patchs *même quand `src/` est parfait* (le
contexte exact des hunks a changé dans les deux sens). L'oracle
`scripts/apply_patches.sh --check` substitue donc, pour les familles
embarquées open-terminal et proot-distro, une *reconstruction complète* :
vendor vierge + patchs en séquence dans un répertoire temporaire, comparés à
`src/` hors `__pycache__` — exactement ce que produit le mode réel. Un échec
de dry-run couvert par une reconstruction identique est un faux négatif et
est retiré du bilan (l'oracle reste à 0 échec, comme exigé).

= postinst ca-certificates : TMPDIR de l'invité (P191)

Le symptôme « `dpkg --configure ca-certificates` échoue » survient après la
réparation P190 des écritures : `mktemp: cannot create directory
…/files/tmp/ca-certificates.tmp.XXXXXX: No such file or directory`. Le
postinst fait `mktemp` dans `$TMPDIR`, et l'invité proot hérite du `TMPDIR`
applicatif (`files/tmp`, sous Android/data) : un chemin HÔTE qui n'est jamais
bindé dans le rootfs — il n'existe donc pas dans le conteneur au moment où
`mktemp` y écrit. P191 rabat `TMPDIR`/`TMP` de *toutes* les commandes et
shells proot sur `/tmp` du rootfs dans `open_terminal/env.py::sanitized_environ()`
(passage unique des process invités, gated par `OPENWEBUI_ANDROID_PROOT`,
aucun effet hors Android où la variable n'existe pas), et garantit côté
`android_main._prepare_minidebian_apt()` que `/tmp` existe avec le bit collant
(1777, idempotent) sur tout conteneur, existant comme fraîchement extrait.

`scripts/test_p191.py` vérifie (a) les marqueurs sources (env.py,
`android_main.py`, patch 07) et la présence de `/tmp` collant 1777 dans
l'archive embarquée (membres du tar, sans déballage), puis (b) *reproduit la
sémantique exacte du postinst* au niveau hôte : avec un `$TMPDIR` inexistant
— ce que l'invité reçoit tant que le rebat ne s'applique pas — `mktemp`
échoue en « No such file or directory », et `TMPDIR=/tmp` le corrige (fichier
créé dans `/tmp`), et (c) contrôle le toggle de `sanitized_environ()`
(rabat sous proot, TMPDIR hôte conservé hors proot). Comme pour P190, la
validation s'opère *sans proot imbriqué* : lancer un proot réel depuis ce
conteneur proot est invalide (waitpid non implémenté, le process pend en
*tracing stop* et résiste à SIGKILL — écart observé au premier jet du test),
la sémantique de `$TMPDIR` étant celle de glibc/coreutils partagés.
`check_apk.py` exige la constante `_P191_GUEST_TMPDIR` dans
`open_terminal/env.pyc` et le marqueur `P191 /tmp du rootfs non garanti` dans
`android_main.pyc`.

= HOME de l'invité = /root (P197)

L'application lance Open Terminal avec un `HOME` hérité qui pointe vers le
`files_dir` de l'app (`Android/data/.../files`), un chemin HÔTE sous FUSE que
proot ne bind jamais dans le rootfs : un `cd ~`, `git` ou `~/.config` de
l'invité échouerait comme le `mktemp` de P191. P197 rabat `HOME` sur `/root`
du rootfs (le home natif du mini-Debian) dans
`open_terminal/env.py::sanitized_environ()`.

Évolution v0.0.82 : le signal « terminal actif » n'est pas la simple présence
des variables proot (`OPENWEBUI_ANDROID_PROOT`…), posées dès le démarrage de
l'app même si l'utilisateur n'a jamais ouvert Open Terminal : c'est
l'activation de la machine dans la configuration Open WebUI
(`OPENWEBUI_ANDROID_MACHINE_ENABLED`, P172, passé à « 1 » seulement quand le
port 8889 écoute — `_force_machine_connection` n'active `enabled` que là).
P197 et
P191 sont donc gated par `_android_terminal_actif()` (proot armé *et* machine
active), exactement le signal lu pour `enabled` : des réglages d'INVITÉ
uniquement, jamais appliqués sur un environnement simplement armé. Cas limite
du boot : la machine vaut « 0 » tant que 8889 n'écoute pas (aucun rebat), puis
« 1 » dès l'activation du terminal.

`check_apk.py` exige la constante `_P197_GUEST_HOME` dans
`open_terminal/env.pyc` (marqueur de livraison, comme P191) et
`scripts/test_p171.py` vérifie la garde `_android_terminal_actif` et la
présence de la constante dans le source embarqué.

= Configuration de la machine dans Open WebUI (P187)

La connexion `Mini Debian (local)` est déjà écrite automatiquement par
`_force_machine_connection` dans `machines.connections`. La page *Open
Terminal → Service* de `/fm` affiche néanmoins les valeurs à saisir à la main,
comme la carte « À configurer » de SearXNG : URL `http://127.0.0.1:8889`,
authentification `Bearer`, et la clé API. La clé n'est jamais incluse dans le
HTML rendu : la route `GET /fm/ot/key` (utilisateur vérifié) la renvoie à la
demande (`Cache-Control: no-store`) et les boutons *Afficher* / *Copier* la
manipulent côté navigateur. Chemin de saisie : *Open WebUI → Admin → Paramètres
→ Intégrations → Machines → bouton `+`*, nom `Mini Debian (local)`.

= Confinement du terminal dans le rootfs (P194)

Le « Open Terminal » Lambda (canal `POST /execute` + `GET /files/list`) doit
rester à l'intérieur du filesystem du mini-Debian : impossible d'en sortir via
l'API (un dossier hôte répond 404, la racine est la racine du rootfs). Avant
P194, `/root/work` et le dossier de données étaient bindés depuis l'extérieur
(respectivement `data/work` et le stockage externe) :
le conteneur pointait donc vers des données de l'hôte, hors de son rootfs.

Depuis P194, *tout vit DANS le rootfs*, le « storage » ayant été supprimé en
v0.0.82 (une seule zone de données = le home `/root`) :

- `getFilesDir()/proot-distro/containers/minidebian/rootfs/root/work` — le
  WORK, conservé par « Réinitialiser l'environnement », effacé par « Tout
  effacer » (avec le rootfs entier) ;
- `getFilesDir()/proot-distro/containers/minidebian/rootfs/root` — la racine
  unique des données et le home `/root` natif du shell root (racine du root
  SAF `MiniDebianDocumentsProvider`), aussi exposé par `MiniDebianStorage` ;
- espaces supplémentaires du conteneur : `/workspace` et `/mnt/uploads`
  (1777) dans le rootfs ; `resolv.conf` copié dans
  `rootfs/etc/resolv.conf` après installation ;
- le proot ne reçoit *aucun bind extérieur* : uniquement `/dev`, `/proc`,
  `/sys` (le bind `work` n'est posé *que* si le chemin
  est déjà dans le rootfs, garde-fou `_dans_rootfs` du runner ; le bind
  `/root/storage` a disparu avec le storage en v0.0.82) ;
- l'API fichiers est ancrée sur `OPENWEBUI_ANDROID_FS_HOME` (racine du rootfs) :
  `resolve_path` est le goulot unique de confinement, `_android_confiné`
  distingue la forme hôte (symlinks rejetés hors racine) de la forme invitée
  (`/data` → racine → 404) ;
- Java (`MiniDebianStorage`, provider SAF et fallback `MainActivity`) pointe le
  même chemin rootfs (`rootfs/root`) : cohérence Python/Java maintenue, plus
  aucun `getExternalFilesDir`.

Côté tests, `test_p194.py` (24 cas) couvre le confinement API : dossiers hôte
inexistants (404), positions de `..`, symlinks bloqués, workspace 1777, écritures
réelles dans le rootfs, filesystem mono-racine, et l'absence de tout bind
`/root/storage`. La suite complète
`test_p124.py`… `test_p194.py` + `test_fm.py` passe (36 scripts), `check_apk.py`
exige l'absence d'`OPENWEBUI_ANDROID_STORAGE` dans `android_main.pyc`
(contrôle inversé v0.0.82, justification journalisée), et
`apply_patches.sh --check` reconstruit `src/open_webui` à l'identique depuis
les patchs (mécanisme P193 étendu au texte d'onglet Service).

= run_command sans HTTP 500 quand le PTY est refusé (P195)

L'exécution de commande `POST /execute` (Lambda `run_command`) peut lever une
exception non gérée → FastAPI *HTTP 500* quand `pty.openpty()` échoue à
l'exécution sur l'appareil (« Out of PTY devices » P166, SELinux, limite de
sessions). Le terminal interactif (`/api/terminals`) protégeait déjà cet appel
par un repli sans PTY (backend `pipe`, P166) ; `create_runner` ne le faisait
pas : `_PTY_AVAILABLE` n'y est qu'un test d'import, toujours vrai sur Linux,
donc `PtyRunner` était construit sans sonde runtime.

Depuis P195, `create_runner` combine (chemin PTY toujours préféré) :

- #text(weight: "bold")[repli pipe à l'exécution] : `PtyRunner` essayé en
  premier ; sur `OSError` (openpty refusé), repli `PipeRunner` — même contrat
  que le backend `pipe` du terminal — avec journal direct Android en ERROR
  (l'errno exact, que le logger open_terminal filtre sinon, piège P190) ;
- #text(weight: "bold")[shell proot `OPENWEBUI_ANDROID_SHELL`] (fallback
  `/bin/bash`) : depuis P179, le rootfs Debian est usrmerge (`/bin` →
  `usr/bin`), et le proot embarqué ne résout pas ce lien sur l'appareil
  (`'/bin/bash' not found`) ;
- #text(weight: "bold")[PATH Debian forcé] (`_DEBIAN_PATH`) sous proot, comme
  le fait le terminal interactif (P176/P184) : le PATH bionic hérité
  (`/product/bin:/system/bin…`) rend les binaires du rootfs invisibles.

Validation : `test_p194.py` passe *30/30* (24 P194 + 6 P195 : PTY refusé →
`PipeRunner` sans raise, PTY ok → `PtyRunner` conservé, gardes structurelles),
`scripts/repro_p500.py` reproduit le cas appareil (pty patché en échec,
serveur réel + proot/rootfs réels) et reçoit *HTTP 200* au lieu de 500, et
`test_fm.py` (section 5) vérifie `run_command` 200 dans son serveur PTY en
échec. NB : `python3` n'est pas inclus dans le mini-Debian — `python3
--version` renverra un simple « command not found » (exit 127), pas une erreur
serveur ; l'installer via `apt install python3` dans le shell root si besoin.

= Fallback machine → code interpreter quand le terminal est coupé (P198)

*Symptôme (v0.0.82)* : désactiver la machine `embedded-open-terminal` laissait
le chat sans aucun outil d'exécution — `run_command` avait disparu (machine
coupée) et `execute_code` (Pyodide) n'apparaissait pas. Le premier message
renvoyait `503 Machine unavailable: Machine 'embedded-open-terminal' not found`
et le modèle n'avait ni shell ni code interpreter.

*Cause* (deux mécanismes indépendants qui s'empilent) :

- #text(weight: "bold")[exclusion mutuelle machine / code interpreter côté
  frontend] : `Chat.svelte` coupe volontairement le code interpreter dès qu'une
  machine est sélectionnée (`if (defaults.machineId) defaults.codeInterpreterEnabled = false;`)
  — un seul canal d'exécution à la fois, choisi par conception. Avec la machine
  active, le modèle n'a donc *jamais* `execute_code`, ce qui est normal ;
- #text(weight: "bold")[sélection obsolète encore envoyée] : quand la machine
  est désactivée, elle *disparaît* de la liste `GET /machines` (le backend filtre
  `enabled`, `routers/machines.py`), mais le frontend garde `$selectedMachineId`
  en mémoire et l'envoie quand même dans le corps du chat. Le backend refuse
  alors proprement (`find_machine_connection` → `None` →
  `Machine 'embedded-open-terminal' not found`, `tools.py`), d'où le *503*,
  sans bascule sur Pyodide car cette exclusion continue de s'appliquer au
  `machine_id` obsolète.

*Correctif (P198, `patches/frontend/11-machine-fallback.svelte.patch`)* : ne
plus envoyer un `machine_id` obsolète. Trois retouches dans `Chat.svelte` :

1. #text(weight: "bold")[défauts] : le repli de `defaults.machineId` sur
   `$selectedMachineId` n'est conservé que si `isMachineAvailable($selectedMachineId)`
   (ou si la liste des machines n'est pas encore chargée, `$machines === null`) ;
   sinon `null` — cette exclusion ne coupe plus le code interpreter ;
2. #text(weight: "bold")[réaction] : `$:` purge `selectedMachineId` dès que
   `$machines` (chargé) ne contient plus la sélection, rétablit
   `codeInterpreterEnabled` et relance `setDefaults(true)` — le chat bascule
   immédiatement sur Pyodide ;
3. #text(weight: "bold")[envoi] : garde défensive au payload — `machine_id`
   n'est émis que si `$machines` n'est pas chargé ou si
   `isMachineAvailable(requestMachineId)` ; plus aucun 503.

Résultat : machine active → `run_command` + outils FS (inchangé) ; machine
coupée → la sélection obsolète disparaît, `features.code_interpreter` redevient
`true` et le backend injecte le builtin `execute_code` (moteur Pyodide) : le
modèle garde un canal d'exécution Python en guise de shell, au lieu de rester
sans outil. Aucun changement backend (le 503 est légitime ; on ne le déclenche
simplement plus), pas de bascule automatique *vers* la machine quand elle
revient (l'utilisateur la re-sélectionne dans l'UI).

*Livraison* : décision utilisateur, la version reste `0.0.82` — il s'agit d'une
mise à jour de la release stable existante, pas d'une nouvelle version. Le tag
annoté `v0.0.82` est déplacé sur le commit du correctif (suppression puis
recréation, jamais `--tags`) et la CI republie la même release, ses assets
étant écrasés (`overwrite_files`). Aucun nouveau numéro, aucune release
supplémentaire.

= Livraison v0.0.83_beta — démarrage à froid, embedding et journaux muets (P200/P201)

La prerelease `v0.0.83_beta` regroupe deux demandes utilisateur et un
correctif de fuite découvert pendant leur mise au point. `versionName`
(`app/build.gradle`), pied de page `/fm` (`_FM_VERSION`) et trace `P101`
valent `0.0.83_beta`. Le tag contient `_beta` : il est publié en *prerelease*
et ne remplace jamais `Latest` ; la release stable `v0.0.82` reste `Latest`.

== Retour sur Open WebUI après fermeture de l'application (P200)

Une application fermée (balayée des tâches récentes, tuée par le système)
revient désormais *toujours* sur l'interface Open WebUI. Auparavant, P169
mémorisait la dernière page `/fm` visitée (`last_fm_url`) et la restaurait au
lancement suivant, ce qui donnait l'impression de ne plus retrouver le chat.

- #text(weight: "bold")[lancement à froid] : `MainActivity` charge `APP_URL`
  (`http://127.0.0.1:8080`) sans consulter `last_fm_url` ; la clé n'est plus
  écrite par `onPageFinished` et l'ancienne valeur est purgée au changement de
  version ;
- #text(weight: "bold")[relance explicite] : le bouton « Redémarrer
  l'application » conserve le comportement P169 demandé à l'époque — il pose
  `resume_url` juste avant de relancer le processus, puis `MainActivity`
  consomme cette valeur (une seule fois) pour rester sur la page courante ;
- #text(weight: "bold")[garde-fou] : le retour n'est accepté que s'il commence
  par `APP_URL + "/"`, sinon la page retombe sur Open WebUI.

`test_p169.py` vérifie la disparition de `last_fm_url` (ni lecture ni
écriture), la présence de `resume_url` pour la seule relance explicite et son
effacement après usage.

== Plus de moteur d'embedding local par défaut (P200)

Le sélecteur *Admin → Documents → Moteur d'embedding* proposait encore
« Default (SentenceTransformers) ». Or l'APK n'embarque ni `torch` ni
`sentence-transformers` : choisir ce mode promettait une inférence locale
impossible. L'option est retirée de `Documents.svelte` (patch frontend
`08-Documents.svelte.patch`, marqueurs `P200`), et le téléchargement du modèle
local (`embeddingModelUpdateHandler` déclenché par le bouton dédié) n'est plus
exposé. Quand aucun moteur n'est sélectionné, un avertissement invite à
choisir OpenAI, Ollama ou Azure OpenAI.

Le même traitement est appliqué au *rerank* local
« Default (SentenceTransformers) » (moteur `RAG_RERANKING_ENGINE`) : restent
*External* ou le scoring cosinus, conformément à la décision P132 perdue lors
de la reconstruction v2. `test_p200.py` contrôle l'absence des deux options,
l'absence du téléchargement local, la présence des avertissements et les deux
retraits versionnés dans le patch.

== Journaux : plus aucune écriture quand la journalisation est coupée (P201)

*Symptôme* : après avoir désactivé la journalisation dans `/fm → Journaux`,
des lignes continuaient d'apparaître parfois. *Cause* : la capture de la
console JavaScript de la WebView (P135/P143) écrivait directement dans
`data/logs/exec.log` depuis Java (`journalConsole`), sans consulter le réglage
`OWUI_LOGS` que `android_logs._ecrire` respecte côté Python. Les messages
`console.*` (erreurs ponctuelles, traces vocales) échappaient donc à l'arrêt.

*Correctif* : un helper Java `journauxFichierActifs()` relit `OWUI_LOGS` dans
`data/openwebui.env` — le fichier où l'onglet Journaux mémorise le choix — avec
le même défaut (`off`) et les mêmes valeurs d'arrêt que Python
(`off`, `non`, `0`, `false`, `desactive`, `aucun`). Le résultat est mis en
cache par date de modification du fichier : un basculement est pris en compte
au message suivant sans relire le fichier à chaque ligne. `journalConsole`
s'arrête avant toute ouverture de `exec.log`.

Les fichiers déjà écrits restent consultables et effaçables via « Vider » :
la désactivation coupe les *nouvelles* écritures, elle ne supprime pas
l'historique. `test_p201.py` vérifie le défaut, les valeurs d'arrêt, le cache
par `lastModified()` et l'ordre du contrôle (avant `FileOutputStream`).

= Audit de divergence — minimisation des modifications d'Open WebUI (P202/P203)

Demande du 2026-12-07 : auditer le projet, réduire les modifications d'Open
WebUI *tout en maintenant les fonctionnalités demandées*. Mesure avant/après :

#table(
  columns: (1.6fr, 0.9fr, 0.9fr),
  [*Mesure*], [*Avant*], [*Après*],
  [Patchs au total], [61], [43],
  [dont code du fork livré en patchs], [14], [0],
  [Patchs Open WebUI (backend + frontend)], [49], [31],
  [Fichiers amont modifiés], [32], [31],
  [Hunks sur l'amont], [112], [100],
  [Lignes amont remplacées], [168], [165],
  [Patchs appliqués « avec fuzz »], [8], [0],
  [Copies du numéro de version à mettre à jour à la main], [7], [1],
  [Patchs retirés — valeurs par défaut], [—], [4],
  [Traces de diagnostic retirées de l'amont], [—], [4 hunks, ~70 lignes],
  [Correctifs prêts pour l'amont], [—], [10],
)

== Ce qui a changé

- #text(weight: "bold")[Code du fork sorti des patchs (−14 patchs)] —
  `android_fm.py` était livré en *sept patchs empilés* (un patch qui modifie un
  fichier déjà ajouté par un autre patch). Les fichiers propres au fork vivent
  désormais dans `patches/complements/` (copiés vers `src/`) et
  `patches/frontend/files/` (copiés dans le submodule). Un patch modifie
  l'amont ; un fichier du fork ne le modifie pas. `apply_patches.sh` refuse une
  copie qui écraserait un fichier amont (collision de nom à la prochaine montée).
- #text(weight: "bold")[Valeurs par défaut par environnement (−4 patchs)] —
  `VECTOR_DB=local`, `WEBSOCKET_SERVER_PING_TIMEOUT`, `MINERU_API_MODE/URL`,
  `TIKA_SERVER_URL`, `DOCLING_SERVER_URL` et la recherche web sont posés par
  `android_main._prepare_env()` : ces valeurs sont des réglages, pas du code,
  et l'utilisateur peut les surcharger (`data/openwebui.env`, interface).
- #text(weight: "bold")[Recherche web = moteur amont] — plus de moteur
  « embedded-searxng » inventé (patch backend + patch frontend) : le moteur
  amont « searxng » pointé sur l'instance locale pré-remplie suffit. Les bases
  anciennes sont migrées au démarrage (y compris la typo « embeded »).
- #text(weight: "bold")[Traces de diagnostic retirées (−4 hunks)] — les
  traçages P99/P104 de `socket/main.py` et l'ajout du journal SearXNG dans
  `search_web` ont été posés pour résoudre des incidents clos ; les correctifs
  de comportement (conversion des octets P105, reprise de session P84) restent.
- #text(weight: "bold")[Patch mort retiré] — `tools/knowledge_fs.py` ne
  nécessitait pas de patch : le shim `re2` (complément) rendait déjà l'import
  réussi, la branche de repli du patch n'était jamais exécutée.
- #text(weight: "bold")[Recherche de fichiers dédoublonnée] — les fonctions de
  normalisation étaient écrites deux fois dans `models/knowledge.py` ; elles
  sont maintenant écrites une fois dans `open_webui/android_search.py` et
  l'amont n'appelle plus qu'une fonction (diff amont : 78 → 38 lignes).
- #text(weight: "bold")[Patchs régénérés exactement] — cinq patchs backend et
  trois frontend s'appliquaient avec un contexte décalé (« fuzz »), ce qui les
  rend fragiles à la prochaine montée. Tous les patchs sont désormais le diff
  exact entre la source vierge et l'arbre reconstruit
  (`scripts/regen_patch.sh <patch> <fichier>`) ; le mode `--check` signale tout
  nouveau décalage.
- #text(weight: "bold")[Version en source unique (−6 copies)] — le numéro de
  livraison vit dans le fichier `VERSION`, lu par `app/build.gradle` et
  `scripts/build.sh`, écrit dans `open_webui/_android_version.py` par
  `apply_patches.sh`, lu par le pied de page `/fm` et vérifié par
  `check_apk.py` (contre le fichier courant, plus de copie à oublier).
- #text(weight: "bold")[Correctifs prêts pour l'amont] — `upstream/` contient
  dix patchs applicables sur la source vierge d'Open WebUI (imports différés,
  `/tmp` en dur, OCR optionnel, recherche mémoire et de fichiers par jetons,
  repli machine) avec titres et descriptions de PR ; ouvrir ces PR ferait
  disparaître ces diff à la prochaine montée.

== Le noyau conservé

Ces modifications sont nécessaires aux fonctionnalités demandées et restent en
patch : enregistrement de la base vectorielle locale (`type.py`, `factory.py`),
montage de `/fm` (`main.py`), pont audio Android (`routers/audio`), rangement
des fichiers dans le stockage du téléphone (`storage/provider.py`), exécution
de code Pyodide avec remontée de fichiers (`tools/builtin.py`), interface
vocale (4 composants Svelte), terminal tactile (`XTerminal.svelte`), masquage
des moteurs locaux (`Audio.svelte`, `Documents.svelte`), plus les patchs des
autres projets embarqués (Open Terminal, proot-distro, SearXNG).

== Contrôles

`scripts/test_p202.py` rejoue l'audit : aucun patch « nouveau fichier », garde
de collision amont, patchs backend sans fuzz, correctifs `upstream/`
applicables, version en source unique, défauts par environnement.
`scripts/run_static_tests.sh` lance ces garde-fous dans la CI dès la
reconstruction des sources, avant le build (`test_p202` et `test_p204`
compris) ; la suite complète (40 tests) reste locale avec
`.venv313/bin/python3`.

Piège amont découvert pendant l'audit : à l'import, `open_webui.config`
*vide* `STATIC_DIR` puis le repopule depuis le build frontend
(`FRONTEND_BUILD_DIR/static`). Tout test qui importe `open_webui.config`
effaçait donc les fichiers de `src/open_webui/static/`, et `--check` s'arrêtait
dessus ensuite ; les tests concernés pointent désormais `STATIC_DIR` vers leur
répertoire temporaire. Si `--check` signale des fichiers manquants dans
`static/`, relancer simplement `bash scripts/apply_patches.sh`.

= P204 — le redimensionnement du terminal n'est pas un outil du modèle

Signalement du 2026-12-07 : dans une conversation, l'outil
`resize_user_terminal` apparaît puis échoue avec
`404 No connected user shell` — aucun shell utilisateur connecté.

== Cause

Open WebUI construit les outils d'une machine à partir de son schéma OpenAPI
(`/openapi.json`). La route `POST /api/terminals/user/resize`, ajoutée par le
patch Android pour l'iframe `/fm` (« Shell root »), y figurait donc comme
opération `resize_user_terminal` et devenait un outil proposé au modèle. Or un
modèle n'a aucune raison de redimensionner un terminal : la taille vient du
`FitAddon` d'xterm.js. Quand le modèle l'appelait sans terminal de chat ouvert,
Open Terminal répondait légitimement 404 (aucune session pour ce couple
utilisateur/conversation) — mais l'échec s'affichait dans la conversation.

Les deux outils réellement destinés au modèle — `read_user_terminal` et
`send_user_terminal_input` — sont, eux, filtrés par disponibilité à la
construction de la liste d'outils (`filter_user_terminal_tools`).

== Correctif

La route reste servie (iframe `/fm`, appel direct de l'app) mais est masquée du
schéma : `include_in_schema=False` dans
`patches/open-terminal/02-android-proot-main.patch`. Elle disparaît donc des
outils de la machine, sans changement du comportement du terminal. Lecture et
saisie restent exposées : si l'utilisateur ouvre le terminal natif d'Open WebUI
dans une conversation, le modèle peut toujours lire le shell et y écrire.

== Contrôles

- `scripts/test_p204.py` (suite rapide, sans dépendance) : le patch et la source
  générée masquent `resize`, les deux outils du modèle restent exposés, la
  documentation et le journal sont à jour.
- `scripts/test_p178.py` (serveur réel) : `/openapi.json` ne contient plus
  `/api/terminals/user/resize`, contient toujours `output` et `input`, et la
  route masquée répond encore `200` sur une session vivante.

Livraison : prerelease `v0.0.83_beta_11480f9` (CI `47942138893`).

= Dégel SearXNG et `cffi` 2.x (P206)

== Pourquoi SearXNG était figé

SearXNG était épinglé sur `a30b2d4749` (2026-08-28), dernier état *avant*
l'adoption amont de `curl_cffi` (nouveau client HTTP). La cause n'était pas
`curl_cffi` lui-même — un wheel Android `cp313/arm64` existe sur PyPI — mais sa
dépendance : `curl_cffi 0.15+` exige `cffi >= 2.0`. Or :

#table(
  columns: (2.4fr, 1.4fr, 2.2fr),
  [*Paquet*], [*Exigence*], [*Dispo Android cp313/arm64*],
  [`cffi`], [≥ 2.0 (curl_cffi) ; ≥ 2.0 via `cryptography 48`], [Chaquopy plafonne à `1.17.1` ; aucun wheel PyPI],
  [`curl_cffi`], [`0.17.0`], [wheel PyPI *existe*],
  [`msgspec`], [`0.23.0`], [cross-buildé (setuptools + clang)],
)

`cffi` est de surcroît une dépendance *partagée* : Open WebUI 0.13.5 l'exige
aussi en 2.x via `cryptography 48.0.1` (notre `requirements-min.txt`, basé sur
0.13.0, l'épinglait à 1.17.1 pour suivre le repo Chaquopy). Le dégel de
SearXNG et l'alignement sur Open WebUI 0.13.5 partagent donc le même verrou :
`cffi` 2.x.

== Décision de cohérence des versions

Un seul `requirements-min.txt` sert Open WebUI *et* SearXNG (le
`requirements.txt` amont de SearXNG n'est pas installé). Règle appliquée : les
pins *partagées* restent celles d'Open WebUI (`typer 0.25.1`, `lxml 5.3.0`,
`python-dateutil 2.9.0.post0`, `PyYAML 6.0.3`) — SearXNG HEAD tourne avec ces
versions, vérifié au smoke test. Les paquets *propres à SearXNG* suivent HEAD
(`babel 2.19.0`, `markdown-it-py 4.3.0`, `certifi 2026.11.20`, `msgspec
0.23.0`). Seule exception : `cffi`, monté à 2.1.1 car exigé par les deux.

== Cross-build de `cffi` 2.1.1

Le sdist de `cffi` n'embarque qu'un libffi *Windows* (`ffi.lib` COFF) :
inutilisable. `scripts/build-cffi-wheel.sh` :

1. cross-compile `libffi 3.8.0` en statique (`tools/libffi`) avec le wrapper
   clang (`--target aarch64-linux-android24` + sysroot NDK) ;
2. compile `_cffi_backend.c` et le lie *statiquement* à libffi — le `.so` final
   ne dépend que de `libpython3.13` + bionic ;
3. re-tague le wheel `cp313-cp313-android_24_arm64_v8a` (nouveau
   `scripts/fix-android-wheel.py` : renommage du `.so` `-linux-gnu` →
   `-android`, réécriture du tag WHEEL et régénération du RECORD).

== Validation

- `cryptography 42.0.8` (wheel Chaquopy, compilé contre cffi 1.x) *importe et
  fonctionne* avec `cffi 2.1.1` — l'ABI `_cffi_backend` est stable : le hash
  `bcrypt`/`argon2` et `_openssl` passent. Le montage de `cffi` ne casse pas la
  stack auth d'Open WebUI.
- `curl_cffi 0.17.0` : requête réelle `impersonate="chrome"` → `200`.
- SearXNG HEAD : `import searx.webapp` OK ; smoke test `/healthz` `200`,
  `/` `200`, `/config` `200` (le `403` sur `/search` sans en-tête
  `X-Forwarded-For` est le botdetection attendu, neutralisé par notre proxy).
- Suite rapide : 22 tests verts (dont `test_p205`, versions lues à la source).

== Fichiers touchés

- `vendor/searxng` : `a30b2d4749` → `41017942909e` (HEAD 2026-12-06) ;
- `scripts/setup-env.sh` : `VENDOR_COMMIT` ;
- `patches/complements/searx/version_frozen.py` : version `1.0.0+4101794` ;
- `requirements-min.txt` : `cffi 2.1.1`, `curl_cffi 0.17.0`, `msgspec 0.23.0`,
  `babel 2.19.0`, `markdown-it-py 4.3.0`, `certifi 2026.11.20` ;
- `wheels/` : `cffi-2.1.1`, `curl_cffi-0.17.0`, `msgspec-0.23.0` (android) ;
- nouveaux scripts : `scripts/build-cffi-wheel.sh`, `scripts/fix-android-wheel.py`.

Le reste de l'alignement Open WebUI 0.13.5 (`cryptography 48`, `lxml 6`,
`numpy 2`, `bcrypt 5`, `argon2 25`, `pillow 13`, `regex`, `psutil`, `Brotli`)
reste à cross-builder : `cffi` était le prérequis commun, désormais levé.


= `update_memory` : un `replace` sans `path` effaçait le chemin (P207)

== Symptôme observé

Constaté sur appareil lors des campagnes de test des outils des 2026-12-08 et
2026-12-09 : après un `update_memory` en action `replace` *sans* champ `path`,
la mémoire conservait son contenu mais perdait son adresse. Elle restait
visible dans `list_memories` (par identifiant) tout en devenant introuvable
via `read_memory_path` et absente de `list_memory_paths` : une mémoire
orpheline, « à demi supprimée ». Le contournement manuel consistait à toujours
fournir `path` (et `type`) dans un `replace`.

== Cause racine

La validation des opérations (`validate_memory_operations`, dans
`utils/memory.py`) faisait `operation.model_dump()`. Pydantic matérialise alors
*tous* les champs du modèle, y compris ceux non fournis par le client : `path`
devenait `None` même quand la clé était absente de la requête. Plus loin,
`Memories.apply_memory_operations` teste `if 'path' in operation` — la clé
étant désormais toujours présente, le chemin existant était écrasé par `None`.

Le défaut tenait donc à une confusion entre « champ absent » et « champ
explicitement vide », pas à la couche de stockage.

== Correctif

`validate_memory_operations` utilise désormais
`model_dump(exclude_unset=True)`, qui ne conserve que les champs réellement
transmis. La normalisation du chemin est en outre conditionnée à sa présence :

```python
op = operation.model_dump(exclude_unset=True)
...
if 'path' in op:
    op['path'] = clean_memory_path(op.get('path'))
```

Sémantique obtenue, pour `replace` comme pour `add` :

#table(
  columns: (1.6fr, 2.4fr),
  [*Requête*], [*Effet sur le chemin*],
  [`replace` sans `path`], [chemin existant *conservé*],
  [`replace` avec `path: ""`], [chemin *effacé* (NULL) — effacement explicite],
  [`replace` avec `path: "projets/alpha"`], [chemin normalisé et appliqué (déplacement)],
  [`move` sans `path`], [comportement inchangé : détachement à la racine],
)

Aucune migration de données n'est nécessaire : le correctif empêche seulement
la perte future du chemin. Les mémoires déjà orphelines restent récupérables
par identifiant (une opération `move` avec un `path` explicite les ré-adresse).

== Validation

`scripts/test_p207.py` couvre les deux niveaux :

- *statique* : le patch `patches/backend/30-utils__memory.py.patch` et l'arbre
  `src/` contiennent `exclude_unset=True` et la garde `if 'path' in op:` ;
- *bout en bout* : sur une base SQLite temporaire, une mémoire créée avec
  `path = "projets/alpha"` conserve ce chemin après un `replace` sans `path`,
  le perd sur `path: ""` et le déplace sur un nouveau `path`.

La reconstruction `scripts/apply_patches.sh --check` reste identique à l'arbre
courant (0 échec), et la suite rapide exécute le garde-fou statique même sans
les dépendances d'Open WebUI.

== Fichiers touchés

- `patches/backend/30-utils__memory.py.patch` : hunks P207 ;
- `src/open_webui/utils/memory.py` (généré) : `validate_memory_operations` ;
- `scripts/test_p207.py` : garde-fou statique + test comportemental ;
- `VERSION` : `0.0.84`.


= Préférences SearXNG de `/fm` et options de recherche du modèle (P210)

== Demande et constat

Les préférences réglées dans la page SearXNG embarquée (`/fm`, iframe sur
`http://127.0.0.1:8888`) — langue, safe search, catégories, moteurs activés ou
désactivés — n'avaient aucun effet sur les recherches web déclenchées par le
modèle. La recherche du backend tourne dans le même processus (Chaquopy) mais
avec un client `aiohttp` distinct : elle ne partage pas la session de la
WebView. Les préférences n'existaient donc que dans des cookies que le backend
ignorait.

Trois attentes ont été regroupées dans ce chantier :

- appliquer les préférences de `/fm` aux requêtes du modèle (instance
  embarquée uniquement) ;
- ne plus exposer de doublon dans la page admin : pour l'instance embarquée,
  un lien vers `/fm` remplace les champs URL, langue, safe search, catégories
  et plage temporelle ;
- permettre au modèle de choisir ponctuellement ses options (P209), sans
  interrupteur à couper.

La portée est strictement limitée à l'instance embarquée : un SearXNG distant
(`searxng` avec une URL non locale) garde le comportement amont, avec son URL
et sa langue configurables, sans lecture de cookie ni pont Java.

== Trois briques

#table(
  columns: (1.2fr, 2.8fr),
  [*Brique*], [*Rôle*],
  [`WebViewCookies.java`],
  [lit le `CookieManager` de la WebView (thread principal, verrou court) et
   force son écriture sur disque à la mise en pause de l'application],
  [`android_cookies.py`],
  [filtre les cookies SearXNG, les encode au format officiel
   `preferences=` (base64 urlsafe + zlib d'un `urlencode`) et normalise les
   options du modèle],
  [`searxng.py` / `retrieval.py`],
  [joignent le blob `preferences=` aux requêtes de l'instance locale et
   appliquent la priorité (modèle > cookie > défaut)],
)

Le cookie de l'hôte `127.0.0.1` est partagé entre les ports 8080 (Open WebUI)
et 8888 (SearXNG) : seuls les noms connus de SearXNG (`language`, `categories`,
`safesearch`, `disabled_engines`, `enabled_plugins`, `tokens`…) sont retenus.
Les cookies d'authentification Open WebUI (`token`, `owui-session`,
`oauth_id`…) sont ignorés.

== Priorité retenue

#table(
  columns: (1.6fr, 1fr, 2.2fr),
  [*Source*], [*Priorité*], [*Remarque*],
  [Option ponctuelle du modèle (P209)], [1 — la plus forte],
  [validée et normalisée, toujours active],
  [Cookie de `/fm`], [2], [appliqué via le blob `preferences=`],
  [Repli amont], [3],
  [langue `all`, safe search `1`, catégories par défaut],
)

Une valeur explicite est toujours envoyée comme paramètre de requête ; SearXNG
applique les paramètres de requête après le blob, ce qui garantit la priorité.
Sans cookie SearXNG, le comportement antérieur est intégralement conservé. Pour
l'instance embarquée, l'admin n'expose aucune valeur concurrente : un champ
saisi ne pourrait que contredire `/fm`.

== Moteurs et portée locale

`embedded-searxng` est le moteur par défaut de l'application : instance locale,
page admin réduite à un lien vers `/fm`. Le moteur amont `searxng` reste proposé
pour une instance DISTANTE, avec son URL et sa langue. Un `searxng` pointé sur
`127.0.0.1`, `localhost` ou `[::1]` est de toute façon reconnu comme embarqué
(`est_url_locale()`) : les préférences de `/fm` s'y appliquent aussi.

La typo historique `embeded-searxng` est migrée une seule fois vers l'alias. Un
`searxng` local des installations antérieures est basculé une fois vers
`embedded-searxng` (marqueur `web.search.engine.embedded`) ; un SearXNG distant
n'est jamais converti et le choix ultérieur de l'utilisateur est respecté.

== Page admin de l'instance embarquée

Aucun champ pour l'embarqué : ni URL (connue, `127.0.0.1:8888`), ni langue, ni
safe search, ni catégories, ni plage temporelle. Ces réglages vivent dans `/fm`
et un lien « Préférences SearXNG (/fm) » y mène — cible
`/fm?folder=settings&tab=searxng&sub=engine` : l'onglet SearXNG est sélectionné,
le sous-onglet « Moteur de recherche » ouvre l'iframe sur la page de préférences
de SearXNG. Le tableau ci-dessous récapitule les champs retirés et leur raison.

#table(
  columns: (2.2fr, 2.8fr),
  [*Champ retiré (embarqué)*], [*Raison*],
  [URL de recherche SearXNG], [connue et fixe (`127.0.0.1:8888`)],
  [Langue de recherche SearXNG], [réglée dans `/fm`],
  [Safe search], [réglé dans `/fm`],
  [Catégories], [réglées dans `/fm`],
  [Plage temporelle], [réglée dans `/fm`],
  [Utiliser les préférences de l’instance], [toujours vrai pour l’embarqué],
  [Laisser le modèle choisir les options], [toujours actif (P209)],
)

Pour un SearXNG DISTANT, seuls l'URL et la langue subsistent ; une langue vide
équivaut à `auto` (défaut amont).

== Outil du modèle (P209)

L'outil `search_web` accepte quatre options facultatives : `language`,
`safesearch` (niveau), `time_range` et `categories`. Les formes proches sont
tolérées puis normalisées : niveau entier (`1` → `'1'`), plage en majuscules
(`WEEK` → `week`), catégories en liste ou séparées par des virgules. Une valeur
invalide est ignorée (repli sur le cookie de `/fm`, puis sur le défaut amont).
Les options ne sont transmises qu'aux moteurs SearXNG ; elles sont toujours
actives, sans interrupteur admin.

== Validation

- `scripts/test_p210.py` : portée locale, liste blanche des cookies, encodage et
  décodage du blob, options du modèle seules, normalisation, garde-fous de code
  et traductions ;
- `scripts/test_p158.py` : présence des deux moteurs, branches backend, défaut
  d'environnement, migration de la typo et bascule UNIQUE d'un `searxng` local ;
- `scripts/test_p155.py` : la page `/fm` annonce les deux valeurs de moteur ;
- `scripts/apply_patches.sh --check` : reconstruction identique à l'arbre
  courant (0 échec) ; suite rapide verte.

== Fichiers touchés

- `patches/complements/open_webui/android_cookies.py` : module ajouté (pont,
  encodage, normalisation, options du modèle) ;
- `patches/backend/16-retrieval__web__searxng.py.patch` : blob `preferences=`,
  options du modèle appliquées après le blob, jointure des catégories corrigée ;
- `patches/backend/23-routers__retrieval.py.patch` : `_searxng_kwargs(options)`,
  alias `embedded-searxng`, `WebConfig` sans champs embarqués ;
- `patches/backend/28-tools__builtin.py.patch` : options P209 de `search_web` ;
- `patches/backend/04-config.py.patch` : `SEARXNG_LANGUAGE` (distant) seule ;
- `patches/frontend/12-WebSearch-searxng-preferences.patch` : bloc embarqué
  réduit au lien `/fm`, distant avec URL + langue ;
- `patches/frontend/13-i18n-searxng-preferences.patch` : traductions en-US et
  fr-FR (libellé de l'alias, lien `/fm`) ;
- `app/src/main/java/org/openwebui/android/WebViewCookies.java` : pont Java ;
- `app/src/main/java/org/openwebui/android/MainActivity.java` : `onPause()`
  force l'écriture des cookies ;
- `app/src/main/python/android_main.py` : migration unique de la langue,
  bascule UNIQUE d'un `searxng` local vers `embedded-searxng` ;
- `scripts/check_apk.py` : contrôles P210 (pont `WebViewCookies` dans les dex,
  module `android_cookies.pyc` complet) ;
- `scripts/test_p155.py`, `scripts/test_p158.py`, `scripts/test_p202.py`,
  `scripts/test_p210.py` ;
- `VERSION` : `0.0.84` (stable — la beta `0.0.84_beta` a été promue et
  supprimée).


= Initialisation de l'environnement mini-Debian (P211)

== Demande et constat

Le rootfs embarqué est volontairement minimal (`bash`, `apt`/`dpkg`, `git`,
`ca-certificates`) : il manque les outils usuels d'un terminal (`curl`, `jq`,
`unzip`…). L'utilisateur demande un script d'initialisation de l'environnement,
lancé à l'installation du rootfs et relançable à la demande. La relance doit
*monter en version* les outils (`apt upgrade`) ; l'installation est *globale*
(paquets système via `apt`), jamais en espace utilisateur ni en `venv`.

== Script et déclencheurs

Le script `scripts/init-minidebian.sh` (source unique) est embarqué dans l'APK
sous `assets/minidebian/init-environment.sh` par `apply_patches.sh`. Par
sécurité, il est en *simulation* sans argument (`--list` affiche les outils,
`--apply` exécute) : il ne peut rien écrire sur l'hôte par accident.

#table(
  columns: (1.2fr, 2.8fr),
  [*Déclencheur*], [*Comportement*],
  [À l'installation],
  [après extraction du rootfs, `_start_minidebian_init_bg()` exécute le script
   via proot en arrière-plan (meilleur effort, non bloquant)],
  [À la demande],
  [bouton « Initialiser l'environnement » de `/fm` → Open Terminal → Service,
   route `POST /fm/ot/init` → `android_main.minidebian_init()`
   (`asyncio.to_thread`), ou `bash /root/init-environment.sh --apply`],
)

Chaque exécution fait `apt update`, puis `apt upgrade -y` (mise à niveau
globale), puis `apt-get install -y --no-install-recommends $OT_INIT_TOOLS`
(défaut `curl jq unzip`). Idempotent et relançable à volonté. Avant `apt`, le
script répare l'état dpkg (verrous/sauvegardes résiduels puis
`dpkg --configure -a`) et pose `DEBIAN_FRONTEND=noninteractive`. L'exécution
passe par le fake-root proot-distro (`--change-id=0:0 --link2symlink --sysvipc
-L`) — pas le `-0` qui laisse dpkg échouer sur `rename(status -> status-old)` ;
la sonde `_probe_rootfs_ecriture` teste désormais créer *puis* renommer. Un
échec d'`apt` est répercuté au code de sortie (et donc affiché « Échouée »).

== Validation

- `scripts/test_p211.py` : contenu et syntaxe du script, garde de simulation,
  embarquement (`src-assets/minidebian/init-environment.sh`), points d'entrée
  Python et `/fm`, contrôle d'asset dans `check_apk.py` ;
- `scripts/apply_patches.sh --check` : reconstruction identique (0 échec) ;
- suite rapide (25 tests) verte.

== Fichiers touchés

- `scripts/init-minidebian.sh` : script d'initialisation (nouveau) ;
- `scripts/apply_patches.sh` : copie du script dans `src-assets/minidebian` ;
- `app/src/main/python/android_main.py` : `_run_minidebian_init()`,
  `minidebian_init()`, `_start_minidebian_init_bg()`, accroches d'installation ;
- `patches/complements/open_webui/android_fm.py` : bouton et route
  `POST /fm/ot/init` ;
- `scripts/check_apk.py` : contrôle de l'asset `init-environment.sh` ;
- `scripts/test_p211.py` + `scripts/run_static_tests.sh` ;
- `docs/minidebian-android.typ` : section dédiée.


= Promotion stable v0.0.84

La prerelease `v0.0.84_beta` (P207 + P209/P210 + P211) est promue en stable
`v0.0.84` : le fichier `VERSION` passe à `0.0.84`, le tag `v0.0.84` est créé
sur le commit de livraison et l'ancienne prerelease `v0.0.84_beta` (release +
tag) est supprimée. Le workflow CI traite un tag sans `_beta` comme une stable :
`prerelease=false`, `make_latest=true` — `v0.0.84` devient donc « Latest » à la
place de `v0.0.83`.


= Montée amont v0.14.0 (P212)

*Demande utilisateur* : pour v0.0.85, mettre à jour Open Terminal, SearXNG et
Open WebUI « si possible ».

== Bilan des montées

#table(
  columns: (1.4fr, 2.2fr, 2.4fr),
  [*Composant*], [*Ancien*], [*Nouveau*],
  [Open WebUI], [`v0.13.5` (`926f826ea`)], [`v0.14.0` (`f8e9e6c`)],
  [SearXNG], [`4101794` (2026-12-06)], [`24d2ed5` (2026-12-14)],
  [Open Terminal], [`v0.18.8`], [`v0.19.1` (`9b47074`)],
)

== Open WebUI v0.14.0

Diff amont massif : 783 fichiers frontend (~110 k lignes) et 156 fichiers
backend (~16 k lignes). Nouveautés notables : `runs.py`, `tool_sandbox.py`,
`utils/machines/tunnel.py`, refonte de `socket/main.py`, `tools/builtin.py`
(+2637 lignes), fusion des outils notes (`manage_note`), des automatisations
(`manage_automation`) et du calendrier (`manage_calendar_event`).

Dépendances : `fastapi 0.136.3 → 0.163.2` (bond majeur, dépendance dure
`opentelemetry-api>=1.44.0`), ajouts purs Python `pydantic-monty`, `icalendar`,
`olefile` ; `opentelemetry-*` instrumenté toujours supprimé (`ENABLE_OTEL=false`).

Patchs re-portés en suivant la ligne amont :

- `28-tools__builtin.py.patch` : re-porté hunk par hunk (imports `android_*`,
  `search_web` P209, `fetch_url` P33, `execute_code` P52/P65/P87/P94/P95/P97/
  P41/P108/P34, notes P42/P57 re-ciblées sur `manage_note`, KB P48/P54/P39b,
  `display_file` P120, automatisation P45 re-ciblée sur `manage_automation`) ;
  les hunks obsolètes (fonctions fusionnées/renommées) sont abandonnés ;
- `33-utils__tools.py.patch` : imports + enregistrement des outils Android ;
- `18-routers__audio____init__.py.patch` : pydub/transformers/faster-whisper
  optionnels, découpage local WAV/MP3, moteur STT `android` ;
- `25-socket__main.py.patch` : seul P105 conservé — P84 (repli de session) est
  repris en amont (`get_user_chat_session_id` dans `__event_caller__`) ;
- `08-Documents.svelte.patch` / `06-pyodide-output-files.patch` (frontend) :
  re-portés (retrait des embeddings locaux, collecte des fichiers Pyodide) ;
- patchs open-terminal : 02/04/05/06/08 consolidés en un seul
  `02-android-proot-main.patch` (contextes interdépendants).

== Validation

- `apply_patches.sh --check` : 0 échec, 0 fuzz (backend 395, frontend 1146,
  open_terminal 66, proot_distro 80, SearXNG 617 fichiers identiques) ;
- suite rapide 25 tests verts ;
- correctifs `upstream/` régénérés (constante `FILE_CONTENT_SEARCH_MAX_CHARS`,
  `managed-tmpdir`, `chat-machine-fallback`).


= Sélecteur de dossier natif Android (P215)

*Demande utilisateur* : « je n'arrive pas à charger un répertoire complet
depuis des connaissances et autre ». Cause : la WebView Android ne gère ni
`showDirectoryPicker()` (File System Access API) ni `<input webkitdirectory>`
(`onShowFileChooser` n'expose pas le mode dossier). Le repli ouvre un sélecteur
de fichiers, sans arborescence.

*Correctif* : pont natif `AndroidSystem.pickDirectory()` qui ouvre le sélecteur
de dossier SAF (`ACTION_OPEN_DOCUMENT_TREE`), parcourt l'arbre
(`DocumentsContract`, plafond 200 Mo, dossiers cachés ignorés) et renvoie
`{path, name, mime, data}` (base64) à la page via
`window.__androidPickDirectory`. Côté frontend, l'utilitaire
`lib/android/pick-directory.ts` reconstruit des `File` avec
`webkitRelativePath`, utilisé par Connaissances (`KnowledgeBase.svelte`),
`FileNav.svelte`, `Skills.svelte` et `SkillFiles.svelte` (patchs frontend 14 à
17). `test_p160` / `test_p202` couvrent les garde-fous.


= Sandbox Monty cross-buildé pour Android (P217)

Open WebUI v0.14.0 utilise le sandbox *Monty* (`pydantic-monty`) pour
`run_program` (appels d'outils par programme) et l'exécution des outils de
workspace. `pip` échouait faute de wheel Android.

*Cross-build* (`scripts/build-monty-wheels.sh`, même outillage que
`build-wheels.sh` : NDK r27c, rustup `aarch64-linux-android`, Python Android
PyO3, maturin) :

- `pydantic-monty-client==1.6.0` (extension PyO3 `_monty`, SOABI Chaquopy
  `cpython-313-aarch64-linux-android`) → `wheels/` ;
- `pydantic-monty-runtime==1.6.0` (`--no-default-features`, binaire worker
  `monty`, ~28 Mo) → extrait dans `minidebian/monty` (asset embarqué).

Intégration Android :
- `MainActivity.prepareMiniDebian()` rend `monty` exécutable (comme
  `proot`/`loader`) ;
- `android_main._prepare_env()` pointe `MONTY_BIN` vers `filesDir/minidebian/monty`
  (résolu par `pydantic_monty._binary.find_monty_binary`) ;
- le shim `pydantic_monty.py` (P212) est retiré ; `run_program` retrouve le vrai
  sandbox Monty (le repli local restreint de P216 reste en filet de sécurité).


= `manage_model` : méthode `delete` (P218)

L'outil `manage_model` (Open WebUI v0.14.0) ne proposait que `view`,
`create` et `update` : impossible de supprimer un modèle du workspace depuis
le chat. Ajout de la méthode `delete` (id du modèle requis) dans
`tools/builtin.py` : mêmes contrôles d'accès (`get_model_by_id` +
`write_access`) puis appel au routeur `delete_model_by_id` (purge de l'index
et événement `MODEL_DELETED`). Docstring de l'outil mise à jour ; garde-fou
`scripts/test_p218.py` (suite rapide, 26 tests).


= `search_tools` résilient : repli BM25 sur défaillance du moteur distant (P219)

`search_tools` (discovery des outils différés) renvoyait au modèle
`{"error": "…could not be reached."}` dès que le moteur configuré échouait de
façon transitoire (API Decisions injoignable ou lente, modèle Structured
Outputs absent, embeddings non configurés ou instables) — le modèle rapportait
alors des « défaillances temporaires » de l'outil.

Correctif (fork, `patches/backend/40-utils__tool_search.py.patch` + patch 28) :

- `rank_deferred_tools` : les moteurs distants (`decisions`,
  `structured_outputs`, `embeddings`) restent utilisés en priorité, mais toute
  `ToolSearchError` est journalisée (`logger.warning(… falling back to bm25)`)
  et le classement local *BM25* (déterministe, sans réseau) prend le relais —
  la recherche d'outils ne bloque plus jamais sur un service externe ;
- `tools/builtin.py::search_tools` : accès `__metadata__` défensif (`or {}`,
  `.get` — plus de `KeyError` en rejeu d'historique ou en test direct) et
  message clair `No deferred tools are available to search.` quand la liste des
  outils différés est vide.

Validé : suite rapide 27/27 ; repli vérifié pour les trois moteurs distants.


= Montée amont v0.14.3 (P220)

Montée Open WebUI `v0.14.0 → v0.14.3` (`dd63cdd5ee`, 3 versions : v0.14.1,
v0.14.2, v0.14.3) pour la release `v0.0.86`. Dépendances amont inchangées
(`requirements*.txt`/`pyproject.toml` figés entre 0.14.0 et 0.14.3), à une
exception : `snowballstemmer==3.2.1`, importé au chargement par
`utils/tool_search.py` (stemming BM25) — ajouté à `requirements-min.txt` et à
`check_apk.py` (`MODULES_PIP`).

Re-port des patchs (reconstruction `--check` à 0 échec, 0 fuzz) :

#table(
  columns: (0.9fr, 2.1fr),
  [*Patch*], [*Adaptation*],
  [`09` knowledge], [`icontains(… autoescape=True)` amont → `_filtre_jetons` (P48/P55) inchangé dans l'intention],
  [`17` web utils], [bloc P74 (contenu principal) replacé après les traitements `td/th/tr` ajoutés par l'amont],
  [`18` audio], [pydub supprimé en amont (ffmpeg/ffprobe) : blocs P5/P129 conservés (WAV pur Python sans ffmpeg), conflits résolus ; P127/P129/P130 intacts],
  [`20` auths], [imports `ldap3` lazy déplacés dans `authenticate_ldap` (+ `escape_rdn`), `parse_dn` lazy dans `extract_group_cn_from_dn`],
  [`21` configs], [en-tête `Accept-Encoding: gzip, deflate` conservé sur `CATALOG_URL` ; `MCPClient` lazy inchangé],
  [`24` utils], [*supprimé* : l'amont a retiré `import black` ET l'endpoint `/code/format` — correctif P14 devenu sans objet],
  [`28` builtin], [re-port via `manage_note` réécrit (P42 + P57 sur `create`), `create_tool` retiré en amont (remplacé par `manage_tool`), reste intact (P33/P34/P41/P45/P48/P54/P87/P94/P108/P120/P213/P218/P219…). `delete_*/list_*` restent importés de `android_tools`],
  [`30` memory], [P39a/P43/P207 re-portés (l'amont a introduit sa propre variante `path is None` dans `replace` — notre `exclude_unset=True` + `if 'path' in op` est conservé, test P207 vert)],
  [`33` tools], [note_functions = `[search_notes, manage_note, delete_note, delete_file, list_files]` ; `manage_tool` + `delete_tool`/`list_tools` ; `delete_skill`],
  [`39` session_pool], [en-tête gzip conservé (amont : +41 lignes)],
  [`40` tool_search], [P219 (repli BM25) re-porté sur le `search_deferred_tools`/`stemmer` amont ; le correctif `call_tool` imbriqué amont est conservé],
  [frontend `03`/`04`], [`CallPanel.svelte`/`CallOverlay.svelte` re-portés (P134/P141–P149/P142–P144/P143) sur le frontend v0.14.3 (`getAccessToken()` en remplacement de `localStorage.token`, `chatStreaming` exporté) ; `06`/`10`/`16` régénérés sans fuzz],
)

Nouveautés amont notables : outils `canvas`/`artifacts` (exposés par `utils/tools.py`, sans dépendance Android), routeur SAML importé uniquement si `SAML_IDP_METADATA_URL` est configuré (aucun paquet requis par défaut), `pydub` remplacé par `ffmpeg`/`ffprobe` externes (absents sur Android — mêmes replis qu'avant via P127/P129/P130), écritures de notes multi-pages, mode « keyboardShortcuts » du déplacement de chat.

`upstream/` : `knowledge-file-search-tokens`, `lazy-import-ldap3`,
`web-main-content` régénérés sur v0.14.3 ; `lazy-import-black` supprimé
(l'amont a retiré `black` et `format_code`).

`VERSION` = `0.0.86`. Suite rapide 27/27 verte ; `apply_patches.sh --check`
0 échec/0 fuzz.
