# todo.md — Tâches du projet OpenWebUI Android

Légende : `[ ]` à faire · `[~]` en cours · `[x]` fait (testé) · `[!]` bloqué

## Phase 0 — Cadrage et environnement

- [x] Créer le répertoire projet `/root/openwebui-android` + `git init`
- [x] Reconnaissance environnement (JDK 21, Python 3.13.5, Node 24, 8 cœurs, 110 Go libres)
- [x] Vérifier l'accès réseau (PyPI, GitHub, dl.google.com) — OK
- [x] Rédiger `AGENTS.md` (objectif), `todo.md`, `journal.md`
- [x] Récupérer les sources Open WebUI dans `vendor/` — wheel `open_webui-0.13.0`
      obtenu via le **python3.12 du projet** (le wheel exige `<3.13`, l'hôte 3.13
      ne pouvait pas le télécharger : cf. journal D6)
- [x] **Isolation (D5)** : `scripts/env.sh` ancre tout le projet dans `$PROJ`
- [x] Supprimer le dossier vide `vendor/wheel/` (reste du `pip download` échoué)
- [x] Installer **Python 3.12 portable** dans `tools/python312/` (copie `/opt/uv-python/`)
- [x] Version cible figée : **Open WebUI 0.13.0** (journal D6) — cible Python 3.13 (D7)

## Phase 1 — Backend « sans RAG »

- [x] Récupérer `open_webui/` (wheel 0.13.0 extrait dans `vendor/unpacked/`)
- [x] Frontend **déjà compilé** dans le wheel (`open_webui/frontend/`) — pas de npm
- [x] Produire `requirements-min.txt` = slim − RAG − natifs absents d'Android (pins repo)
- [x] Stub `NullVectorDB` + shims `tiktoken`/`pycrdt` + patchs P1-P6
      (`scripts/prepare_src.py`, documentés dans `PATCHES.md`)
- [x] Test de fumée locale : `uvicorn` démarre, `/health` répond, signin → JWT ✅

## Phase 2 — Projet Android (Chaquopy)

- [x] Squelette Gradle : `settings.gradle` (AGP 8.7.3), `build.gradle`, `app/build.gradle`
- [x] Plugin Chaquopy 17.2, `python { version '3.13' }`, buildPython = `.venv313`,
      `abiFilters arm64-v8a`, pip `--find-links wheels/`
- [x] `AndroidManifest.xml` : PyApplication, permissions, networkSecurityConfig
- [x] `MainActivity.java` : WebView (JS, DOM, upload, micro/caméra), retry /health
- [x] `android_main.py` : env vars, clé secrète persistée, thread uvicorn idempotent
- [x] `ServerService.java` : foreground service + notification
- [x] Ressources : icônes (générées Pillow), thème, chaînes

## Phase 3 — Build

- [x] Android SDK + Gradle dans le projet (`scripts/setup-sdk.sh`) — OK
- [x] Wheels Rust cross-buildés : pydantic-core, jiter, uuid_utils, orjson, rpds_py
      (`scripts/build-wheels.sh`, tags `android_24_arm64_v8a`)
- [x] JDK portable Temurin 21 (`tools/jdk/`) — le JDK système n'a pas `javac` (D10)
- [x] Outils x86_64 (aapt2, zipalign) exécutés via qemu-user-static + wrappers (D9)
- [x] `scripts/build.sh` : build APK debug de bout en bout
- [x] **APK produit : `dist/app-debug.apk`** — contenu vérifié
      (badging, libs natives, archives Python Chaquopy)
- [x] Wheels Rust : pydantic_core, jiter, uuid_utils, orjson, rpds_py,
      msgspec (setuptools), **typst** — 7 wheels `android_24_arm64_v8a`
- [x] Purge cache WebView par versionCode (D13) — `version_code` auto-incrémenté
- [x] Recherche web `embedded-searxng` validée de bout en bout (HTTP → SearXNG)
- [x] Dictée native (shim SpeechRecognition + relances + arbitrage micro)
- [x] Outil `compile_typst` (.typ → PDF) embarqué (D14) — **révoqué en P196**
      (v0.0.82_ot_beta) : retrait complet du compilateur et des paquets `@preview`

## Phase 4 — Test appareil

- [x] Installation sur téléphone/tablette (`adb install` ou fichier) — v0.0.60 installée et validée
- [x] Premier lancement : compte admin actif, modèle distant (API OpenAI-compatible) connecté
- [~] Vérifier : chat en streaming ✓ (validé ×10), upload de fichier ✓ (API + gestionnaire),
      micro (dictée) ⏳ manuel, coupure réseau ⏳ manuel
- [ ] Tenue en arrière-plan (foreground service), relance après reboot — ⏳ manuel
- [~] Mesurer taille APK (235,7 Mo ✓), RAM ⏳ manuel, temps de démarrage (import serveur ~1 s ;
      1er lancement plus lent : extraction des assets)

## Phase 5 — Finition

- [ ] APK release signé (keystore dédié, consigné au journal)
- [x] `README.md` : prérequis, build, installation, configuration serveur LLM
- [ ] Notice de licence BSD-3 d'Open WebUI incluse dans l'app
- [ ] Nettoyage : `git tag` de la version livrée
- [x] Garde de cohérence version/tag (P93) : `scripts/verifier_tag.py` avant
      chaque tag + contrôle 9 de `scripts/check_apk.py` à la construction
      (testé localement : positif 0.0.44 / négatif 0.0.43 embarrassés au choix
      de la voie `env` ou `git describe`)

## Idées / hors périmètre pour l'instant

- [x] **SearXNG embarqué** — fait : vendor figé `a30b2d4749` (pré-curl_cffi),
      `msgspec` cross-buildé, provider **`embedded-searxng`** (P9/P10), instance
      locale `127.0.0.1:8888`, moteur de recherche web par défaut.
- [ ] SearXNG « voie B » : documenter un SearXNG distant comme alternative
- [ ] Mode « Connecter à un serveur » en plus du mode local (comme SprintGPT)
- [ ] Mise à jour in-app de l'APK via GitHub Releases
- [ ] Widget Android « nouveau chat »
- [x] Journaux d'activité dans /fm (P94) : consultation + téléchargement
      (fichier / zip), journal `execute_code` avec stderr sur échec — testé
      (module 12/12, routes réelles harnais 8090, rendu mobile capturé)
- [x] Audit de divergence amont + minimisation (v0.0.46) : builtin.py 249→223
      lignes (P41/P94 externalisés dans android_tools), script
      `scripts/audit_divergence.py` reproductible — testé (7/7 reprise, 12/12
      journaux, harnais live/désactivation)
- [x] execute_code : reprise « Client session disconnected » branchée (P95) +
      paramètre timeout fonctionnel — testé (3ᵉ essai réussi après 2 déconnexions)
- [x] Sidebar `/fm` responsive (P124) : tiroir hors-canvas ≤600 px + bouton
      `#side-open`, tablette (601-820 px) en colonne d'icônes, desktop inchangé
      — testé (sonde Playwright 3 paliers, ouverture/fermeture au voile,
      aucun débordement)
- [x] Icônes et style des pages `/fm` calqués sur Open WebUI (P125) : 23 entités
      d'émojis → icônes SVG du sprite OWUI (`_fm_deco`), 3 exceptions
      `@@ICO:nom@@`, style boutons/fields/checkbox OWUI, `word-break`, palier
      ≤480 px — testé (sonde 4 pages × 2 thèmes : 0 émoji dans le DOM,
      style conforme, control P125 réactif sur 8 sabotages)
- [x] Toggles des outils web/code respectés (P126) : P18 révoqué (gate amont
      restauré, icône du composeur respectée) + P28 amendé (compile_typst conditionné
      par le toggle « Outils ») — testé (sonde p126_gate_test sur
      get_builtin_tools réel : 6 scénarios conformes, non-régression /fm
      P124+P125 verte)
- [~] Audio local complet (P127-P130) : messages clairs transcription (P127),
      TTS natif Android via shim speechSynthesis (P128), fin de pydub avec
      découpage wave/mp3 pur Python (P129), découpage MediaExtractor/MediaMuxer
      par pont Java (P130) — sondes hôtes P127/P129 et Playwright P128 vertes ;
      EN ATTENTE : test appareil de l'APK 0.0.78 avant commit/push
- [x] P131 : options « Transformers (Local) » et « Whisper (Local) » masquées
      dans Réglages → Audio (disabled + hidden) — validé (chunk régénéré +
      test Playwright du masquage <option>) ; en attente du build final
- [x] P132 : options RAG mortes masquées (embedding/rerank « SentenceTransformers »,
      découpage « Transformers ») — validé (marqueurs + check_patches + tests)
- [x] Release v0.0.78 (tag → CI GitHub) : publiée (run 44186005320),
      release effacée puis RÉGÉNÉRÉE après P133/P134 (tag repris sur 76f9e1d,
      run 44196145477 success, 2 APK)
- [x] P133 : dictée — plus d'erreur « client » (relance ERROR_CLIENT, codes
      explicites, message lisible, langue non forcée) + diagnostic TTS — validé
      (p133_speech_test)
- [x] P134 : mode d'interaction vocale utilisable en STT local (3 refus
      neutralisés, transcription locale, vrai micro) — validé (p134_call_test)
- [x] P135/P136 : lecture à voix haute et réponses d'appel JAMAIS lues — verrou
      d'initialisation du synthétiseur levé (`voicesJson()` initialise +
      file `initDone`, champs `volatile`, voix par défaut) et boucle d'attente
      des voix bornée (lecture forcée > 5 s, garde-fous 15 s) — validé
      (p136_tts_wait_test + non-régression p128/p133/p134/p127_p129) ;
      EN ATTENTE : test appareil de l'APK (Java non compilable localement)
- [x] Régénération v0.0.78 (release effacée, tag repris → CI) : run
      44196145477 success — 2 APK régénérés depuis 76f9e1d (P133/P134)
- [x] Régénération v0.0.78 (2ᵉ cycle, sur demande « crée une version 0.0.78 ») :
      tag repris sur `eb20a20` (P135/P136), run 44257851519 success —
      release publiée avec les 2 APK régénérés
- [x] P137 : mode vocal — la 2ᵉ réponse d'un chat (et tout message après
      interruption) n'était jamais lue : boucle `nt` terminée et non
      relancée par `ct` — marqueur `ntSig` + drapeau `bt` effacé + relance
      à chaque génération — validé (sonde p137 sur le code livré : 4
      scénarios) ; EN ATTENTE : test appareil
- [x] P138 : messages d'erreur distincts — micro refusé (libellé amont
      conservé + `return`) vs init Kokoro en échec (`Kokoro TTS: …` toast +
      console, appel ouvert quand même) ; init de la file de lecture TTS
      interceptée (fin du rejet silencieux) — validé (sonde p138_p139 :
      15 contrôles) ; EN ATTENTE : test appareil
- [x] P139 : « Default » inutilisable → le default devient Kokoro (sonde de
      voix 2 s, forçage `browser-kokoro` + q8 + af_heart, `defaultVoice`
      aligné sur `config.voice`, normalisation synchrone si kokoro déjà
      choisi) dans les deux chargeurs de `$settings` — validé (sonde
      p138_p139 : 14 contrôles × 2 fichiers) ; EN ATTENTE : test appareil
- [x] Régénération v0.0.78 (3ᵉ cycle, validation « regenere 0.0.78 ») :
      tag repris sur `527529d` (P138/P139), run 44410135285 success —
      release publiée avec les 2 APK régénérés (22:21:52Z)
- [x] P140 : Kokoro « no available backend » — P13 supprimait `wasm/`
      (ONNX Runtime Web, 21 Mo) alors que le worker Kokoro force
      `wasmPaths="/wasm/"` → `slim_frontend` ne supprime plus que les source
      maps, garde-fou `check_wasm_ort` — validé (check_patches + sonde
      p138_p139) ; EN ATTENTE : test appareil
- [x] P141 : mode vocal — aucun énoncé dans le chat : le MediaRecorder du
      mode vocal monopolisait le micro (conflit documenté par le shim de
      dictée) pendant la reconnaissance → MediaRecorder déporté sur un flux
      silencieux en STT local (VAD + SpeechRecognizer gardent le micro),
      garde « blob < 100 o » réservée au serveur, repli sur résultats
      partiels, traces `Call STT:` — validé (sonde p141 : 20 contrôles) ;
      test appareil : toast `Call STT: transcription vide` = la chaîne est
      atteinte mais le recognizer reste sourd
- [x] P142 : suite P141 — l'analyseur WebAudio du VAD tient aussi le micro
      (capture concurrente) → micro libéré à l'ouverture de l'énoncé (pistes
      stoppées, `z` réinitialisé), « parole continue » pilotée par l'activité
      du recognizer (`__callVadHit`, < 800 ms), toast avec la dernière erreur
      moteur (`moteur : no-speech`) — validé (sonde p142 : 11 contrôles) ;
      test appareil : `moteur : no-speech` = démarrage froid du recognizer
- [x] P143 : démarrage froid — préchauffage `warm()` à l'ouverture de l'appel,
      grâce d'activité 2,5 s + prêt du moteur, télémétrie du toast (code
      erreur + latence), console JS captée dans `data/logs/exec.log`
      (lisible à distance via `/fm/logs/tail`) — validé (sonde p143 :
      10 contrôles) ; EN ATTENTE : test appareil
- [x] P144 : mode vocal — début de phrase tronqué → écoute PERMANENTE du
      recognizer (`warm()` dès l'ouverture), énoncés découpés par marqueurs
      (`mark()` garde l'hypothèse en cours), micro réel réservé au
      recognizer (VAD + MediaRecorder sur flux silencieux), silenciation TTS
      à chaque image, `stop()` à la fermeture — validé (sonde p144 : 5
      contrôles) ; test appareil : « ok ca fonctionne »
- [ ] P145 : bip de « tiling » (canal notification du service de
      reconnaissance) → mute `STREAM_NOTIFICATION` pendant les cycles
      `start()`/`stop()` (pont Java), dé-mute différé 800 ms annulable +
      garde-fous `onDestroy`/`restartApp` — validé (check_patches, Java
      relu) ; EN ATTENTE : test appareil (aucun `javac` local)
- [ ] P146 : « la conversation continue toute seule » (résultats tardifs du
      recognizer après la lecture TTS) → fenêtre de grâce 2,5 s armée par
      `__callSpeechGate` (branchée à `onresult`/`__callVadHit`/`onstart`/
      `mark`), `stop()` la réinitialise — validé (sonde p146 : 9 scénarios
      device) ; EN ATTENTE : test appareil
- [ ] P147 : toast « aucun son entendu » alors que le silence est normal →
      `no-speech`/`aborted`/`aucun résultat` en console seulement, vraies
      erreurs moteur toujours toastées — validé (check_patches + sonde
      p141 : 4 scénarios P147) ; EN ATTENTE : test appareil
- [ ] Test appareil v0.0.78 (APK du 2026-11-18, avec P135/P136/P137) : dictée
      (plus d'erreur « client »), mode vocal (bouton « Voice mode » visible,
      énoncé transcrit localement → message dans le chat *derrière* l'overlay ;
      l'overlay n'affiche que statuts et avatar), **génération audio** à
      voix haute à chaque réponse (P135/P136/P137) + toast si aucun moteur TTS
- [ ] Test appareil P138/P139 (après régénération validée) : en échec Kokoro
      le toast doit dire `Kokoro TTS: …` (plus jamais « Accès aux appareils
      multimédias refusé »), micro refusé = message amont exact ; sans voix
      système, « Default » doit parler en Kokoro (af_heart, q8) ; journaux
      activés par l'utilisateur = preuve de la bonne traçabilité

## Migration Open WebUI 0.13.0 → 0.13.4 (v0.0.79_beta)

- [x] Bascule de version : `scripts/fetch_src.sh` `OPEN_WEBUI_VERSION=0.13.4`
      (le CI lit la version à cet endroit → bascule locale+CI en un fichier)
- [x] Wheel PyPI 0.13.4 vérifié (200, `py3-none-any`, cap `<3.13` identique)
      + `vendor/unpacked/` réextrait
- [x] Relocalisation des 5 chunks hashés (minification renommée) :
      `BeEbX_lw`→`BnHPywC-`, `DRZDe0Yd`→`AZSCJQb3`, `2.DwSK4ZlF`→`2.Dki0jDRo`,
      `55.s0_1KP7y`→`56.DyQrwVL7`, `wN8N8j40`→`wCZlPA5v`
- [x] `prepare_src.py` : **153 opérations, 0 échec** (fix `Pk` P46c/P107 inclus)
- [x] `check_patches.py` : 25 contrôles réalignés sur les motifs 0.13.4
      (faux positifs — justification au journal 2026-11-20) + P148 — **0 erreur**
- [x] Audit tolérant : 133 patchs appliqués / 0 échec
- [x] `node --check` : polyfills + worker + `BnHPywC-.js` verts
- [x] `javac` 25 (android.jar API 34) : `AndroidSpeech`/`AndroidTTS`/
      `AndroidAudio` **0 erreur** (1ʳᵉ validation locale du Java P145)
- [x] Sonde globale `probe_migration_0134.py` : **74/74 verts**
- [x] P148 : `encode_basic_auth` (aiohttp ≥ 3.11 requis, pin 3.10.10
      `[PIN-REPO]` conservé) → repli `BasicAuth.encode()` RFC 7617 vérifié ;
      découvert par le smoke test 8090 (`ImportError` au chargement)
- [x] Smoke test **8090** : `/`, `/health`, `/api/config`, `/api/version`,
      `/favicon.ico`, SearXNG 8888 → 200, aucun traceback, ports/processus
      libérés
- [x] Doc : `PATCHES.md` (+P148, chunks renommés), `maintenance.typ`
      (procédure de mise à jour réécrite en 11 étapes + P148) et `audio.typ`
      (chunks) — PDFs recompilés 0 warning
- [x] Livrer **0.0.79_beta** : `versionName`, commit `180d183`, push `origin master`,
      tag `v0.0.79_beta` poussé nommément (jamais `--tags`), CI run 44705257612 **success** — release + 2 APK publiés
- [x] **P149 — fournisseur realtime « android »** (boucle vocale locale,
      demandé « au plus proche du code initial ») :
      - [x] `prepare_src.py` : `patch_realtime_android()` — **12 opérations**
        (template `Co` à 3 options, 3ᵉ option `android`, bifurcation
        `provider!=="android"`→`current`, 7 champs cloud désactivés par le
        flag, `Literal` + garde `realtime_call`) — **163 opérations, 0 échec**
      - [x] `check_patches.py` : `check_realtime_android()` (template,
        option, libellé, 4+1+2 champs désactivés, bifurcation, Literal,
        garde) — **0 erreur**
      - [x] `probe_migration_0134.py` : **74/74** (javac inclus)
      - [x] smoke **8090** : serveur vert, frontend servi avec les patchs
      - [x] harnais **CDP Chromium** (profil neuf, cache désactivé) :
        dropdown 3 options + libellés, 7 champs actifs (baseline), 7
        désactivés + Provider actif après « Android », **tout réactivé** au
        retour « OpenAI »
      - [x] backend réel : `Literal` accepte android (autre rejeté),
        persistance `config/update` + relecture, **garde WS** avec message
        clair `handled locally on Android`
      - [x] retours appareil corrigés : template **dédié `CoA`** (le `Co`
        partagé ajoutait une 3ᵉ option vide dans Call mode), **masquage**
        des 7 champs (au lieu de la désactivation), **`provider` exposé par
        `/api/config`** (sinon la bifurcation choisissait « bridge » → WS
        ouvert → garde) — revalidé : clic « Voice mode » sans aucune
        requête WS + overlay Listening ;
      - [x] retour appareil 2 : masquage absent **au montage** (ni labels ni
        inputs au 1ᵉʳ passage de l'effet, aucun retry) → retry borné à 40
        frames tant que 6 conteneurs ne sont pas traités — validé : 7 champs
        masqués + réactivité ;
      - [x] **P150** : la dictée pendant l'appel — pause du recognizer de l'appel
        (`pauseForDictation`) à l'ouverture de la dictée, réécoute en fin
        normale/annulation ; contrôle `check_appel_pause_dictation` ;
      - [x] **même bug de store sur le micro** (P141a/P144b) : les conditions de flux
        silencieux lisaient `$settings` seul → vrai micro pris → recognizer sourd →
        transcriptions `local -> vide` → **rien dans le chat** ; les deux stores partout
        (0 occurrence seule restante) ;
      - [x] **audit de fidélité** aux sources v0.13.4 (clonées) :39 insertions sans
        aucune ligne amont modifiée,8 réécritures nécessaires, stores vérifiés —
        `_w` (P141b) corrigé pour lire `$config || $settings` (style VoiceRecording) ;
      - [x] garde P139 (préexistant, bloquait le banc) : `snap()` sur store non
        prêt + `try/catch` du `tick` (setTimeout hors de l'IIFE) — sans elle,
        `/admin/settings` renvoyait vers `/` ;      - [x] message de transcription en mode appel (Bug B) : la fin d'enregistrement
        de l'appel envoyait l'artefact vers l'API quand la dictée locale était
        absente (moteur `web`) → garde `Call STT: énoncé d'appel ignoré` (chemin
        amont intact hors `web`) ; `patch_realtime_android()` déplacé APRÈS les
        patchs d'appel (motif créé par P141b) — *confirmation appareil en attente* ;
      - [x] piège corrigé en route : template à 2 options →
        `Illegal invocation` au montage (détecté uniquement en Chromium)
      - [x] `PATCHES.md` (+P149, ligne P134 corrigée) et `journal.md`
- [x] Livraison **0.0.79_beta remplaçante** (tag forcé, décision utilisateur) :
      `maintenance.typ` + `audio.typ` (+ PDF, grammaire, 0 warning), commit
      `7c200f1`, `push origin master`, tag `v0.0.79_beta` forcé `75579e4`→`7c200f1`
      + poussé nommément, release remplacée (titre + note P149 + 2 APK), CI
      run 44832951778 **success**
- [ ] Test appareil v0.0.79_beta (avec P149) : choisir « Android » dans
      Réglages → Audio → Voice calls (Realtime), vérifier le désactivage des
      champs, enregistrer, puis appuyer sur le bouton d'appel → la boucle
      locale doit démarrer (dictée + réponses lues, **sans** WebSocket)
- [ ] Test appareil v0.0.79_beta : migration 0.13.4 + P148 (login OAuth si
      configuré) + rétroactions ouvertes P145 (bip tiling), P146 (relance
      conversation), P147 (faux « aucun son »)
- [x] Montée amont v0.13.5 (P152) sous le tag *v0.0.81_beta* conservé :
      5 patchs régénérés, `asyncssh==2.23.0`, repli `aiohttp.ClientHandlerType`,
      45 patchs appliqués / 0 échec, imports et P124/P126/P151 verts,
      `check_apk.py` étendu, journal + `maintenance.typ`/PDF mis à jour
- [x] Correction P153 : `PermissionError` sur `/tmp/open-webui-…` au démarrage
      (amont v0.13.5) — `managed.py` suit désormais `TMPDIR`, sonde dédiée,
      `check_apk.py` étendu, 46 patchs / 0 échec
- [x] Correction P154 : « OpenAI: Network Problem » (amont v0.13.5 :
      `middlewares=` incompatible avec aiohttp 3.10 épinglé) — helper
      `client_session_kwargs()`, 47 patchs / 0 échec, test du provider factice
      sur 8090, P124/P126/P151/P153 verts
- [x] P155 : `/fm` → SearXNG en deux sous-onglets (« Service » = page
      actuelle inchangée, « Moteur de recherche » = iframe de
      `http://127.0.0.1:8888/`), paramètre `sub` avec repli sur `service`,
      rappel dans Service du moteur `searxng` et de l'URL de requête à configurer
      dans Open WebUI, 6 cas de `test_p155.py` verts ; `check_apk.py` étendu ;
      livrés ensemble sous `v0.0.81_beta` (CI #45911506476 verte, tag recréé,
      APK vérifiées, `Latest` = `v0.0.80`)
- [x] P156/P157 : lien « Tester la recherche » corrigé vers le service SearXNG
      (`http://127.0.0.1:8888/search?q=test`, l'ancienne route `/search` était
      un 404) ; sous-onglet Moteur réduit à la seule iframe, tout le reste
      regroupé dans Service
- [x] P158 : `embedded-searxng` restauré dans le dropdown « Moteur de recherche
      web » (patch source `09-WebSearch.svelte.patch`, l'ancien P10 ne patchait
      que les chunks précompilés), `test_p158.py` vert, `check_apk.py` étendu
      (faux positif du run 45914805564 corrigé : recherche dans tous les chunks)
- [x] P159/P160 : barre d'onglets de premier niveau supprimée de `/fm`, points
      d'état vert/rouge déplacés dans la liste Paramètres, version `0.0.81`
      mise à jour (`versionName`, pied de page et trace P101), `test_p159.py`
      vert ; livrés en release **stable** `v0.0.81` (CI #45922343958 verte,
      `Latest` = `v0.0.81`, APK vérifiées, signature inchangée)
- [x] R161/R162 : `NameError: onglets` corrigé (placeholder `@@ONGLETS@@`
      retiré du template Open WebUI), bouton « Tester la recherche (SearXNG) »
      supprimé ; huit routes `/fm` rendues sans erreur, garde-fous APK étendus ;
      `v0.0.81` recréé sur `9369888`, CI #45951379812 verte, `Latest` =
      `v0.0.81`, APK vérifiées (`versionCode=26331033`)
- [x] R163 : surlignement Paramètres aligné sur la page rendue (`tab` transmis
      à `_fm_page`), 3 vues vérifiées ; `v0.0.81` recréé sur `d15d3c7`, CI
      #45954723631 verte, `Latest` = `v0.0.81`, APK vérifiées
      (`versionCode=26331035`, marqueur R163 dans le bytecode)
- [x] R164 : alignement amont vérifié (`v0.13.5` = dernier tag et `HEAD`) ; 4
      patchs retirés (changelog copié + 3 changements de mode seuls), 48 → 44
      patchs, reconstruction 44/0/0, 8 tests verts, PDF sans avertissement,
      références `v0.13.4` corrigées ; `v0.0.81` recréé sur `3a80fcc`, CI
      #46071915201 verte, `Latest` = `v0.0.81`, APK vérifiées
      (`versionCode=26331036`, changelog amont embarqué)
- [x] Dette aiohttp soldée en R165 : recompilation croisée réussie (aiohttp
      3.14.5 + 4 dépendances natives), méthode et empreintes dans
      `docs/aiohttp-android.typ`, script `scripts/build-aiohttp-wheels.sh`
- [x] R165 : pins aiohttp remplacés, 4 patchs de compatibilité retirés
      (44 → 41), reconstruction 32/9/0, 9 tests verts, 3 PDF recompilés,
      version relevée en `v0.0.82_beta`
- [x] R165-bis : RECORD des wheels renormalisé (CI #46076329015)
- [x] R165-ter : contrôle dist-info déplacé dans requirements-common.imy
      (CI #46077668862) ; tag recréé, CI #46078600186 verte, APK vérifiées,
      prerelease `v0.0.82_beta` publiée, `v0.0.81` toujours Latest
- [x] P160/P161 : submodules Open Terminal v0.18.8 et proot-distro v5.10.3
      figés, patchs de compatibilité Chaquopy (grp/pwd, watchfiles, version),
      rootfs trixie embarqué, service local 8889 et extraction Java — tests
      locaux en attente de l'artefact rootfs
- [x] P162 : onglets `/fm` Service / Shell root, xterm.js 6.0.0 réel, relais
      HTTP avec clé côté serveur, endpoint resize — test `test_p162.py` vert
- [x] P163 : deux resets distincts (environment conserve work / wipe-work
      supprime work), marqueur consommé au démarrage — test `test_p163.py`
- [ ] Validation matérielle (build release sur appareil) : `proot` depuis les
      assets, `ptrace` autorisé, `pty.openpty()` + `/bin/bash -l` fonctionnels
- [x] Recréer le tag `v0.0.82_ot_beta`, surveiller la CI, vérifier APK et
      prerelease ; CI #46089763471 verte, `v0.0.81` `Latest` et
      `v0.0.82_beta` inchangée
- [x] P164 : relais de reset syntaxiquement valide, addons xterm 6 résolus via
      `ctor()`, pilotage Service seul, Shell root en iframe autonome, restart
      après libération du port — `test_p164.py` et 13 tests verts
- [x] marqueurs P164 exigés dans `android_fm.pyc` par `check_apk.py`
- [x] P165 : entrée Shell root retirée de la sidebar, iframe sans chargement
      différé, démarrage du service à la demande — `test_p165.py` vert
- [x] P166 : une seule session, réutilisation du shell, repli sans PTY sous
      proot, diagnostic journalisé — `test_p166.py` vert, 15 tests verts
- [x] Recréer le tag `v0.0.82_ot_beta` (P166) sur `c8a59cd`, CI #46094209740
      verte, prerelease republiée, APK release et debug vérifiées
- [x] P161 : test dédié aux replis Chaquopy (`grp`/`pwd`, `watchfiles`, version,
      `LD_LIBRARY_PATH`) — vert
- [x] rootfs trixie vérifié (30,9 Mo, SHA-256 au manifest) et xterm.js versionné
- [x] reset `/fm` : appel serveur puis `AndroidSystem.restartApp()`, FitAddon
      relié à `/fm/ot/resize`
- [x] documentation Typst mise à jour et PDF recompilés
- [x] P167 : déplacer `proot`/libs/rootfs dans `getFilesDir()` (volume interne
      exécutable, effacé à la désinstallation), migrer l'ancienne installation,
      supprimer les relances sur `Errno 13` — `test_p167.py` vert
- [x] P167 : tag `v0.0.82_ot_beta` recréé sur `cb7b29c`, CI #46131420884 verte,
      prerelease republiée, APK release et debug vérifiées
- [x] P168 : réappliquer le bit exécutable de `proot` (chemin rapide Java + runner),
      diagnostic honnête errno/mode/racine, retour visuel des boutons de service
      — `test_p168.py` vert, 17 tests verts
- [x] P168 : tag `v0.0.82_ot_beta` recréé sur `2de40d4`, CI #46139047935 verte
      après correction du marqueur P167, prerelease republiée, APK release et
      debug vérifiées
- [x] P169 : bouton Actualiser du moteur, restauration de la dernière page `/fm`,
      état des services mesuré sur le port, storage `minidebian/storage` monté
      en `/root/storage` et exposé via SAF en P173, chmod Termux `Os.chmod 0700`,
      diagnostic direct dans `serveur.log` — `test_p169.py` vert, 18 tests verts
- [x] P169 : tag `v0.0.82_ot_beta` supprimé puis recréé sur `ab61fa8`, CI
      `46156405804` verte après suppression des doublons de release, prerelease
      republiée le `2026-11-28T15:01:59Z`, APK release et debug vérifiées
- [ ] P169 : confirmer sur appareil le bouton Actualiser, la restauration `/fm`,
      le storage visible et la ligne `P167/P168/P169 exécution refusée` si le
      shell échoue encore
- [x] P170 : run CI réel `46164436022` vert, 0 occurrence de `already_exists`
      / `Too many retries`, draft fantôme supprimée, prerelease publiée
- [x] P174 : désactivation ciblée de la règle lint `ExpiredTargetSdkVersion`
      (release GitHub, pas Play Store) après l'échec du run `46162961173`
- [x] P171/P172/P173 : `v0.0.82_ot_beta` republiée avec `targetSdk 28`, le
      storage exposé via SAF et le service 8889 désactivé au boot puis réactivé
      à l'ouverture du port — validation appareil à confirmer (shell root,
      « openwebui » dans le navigateur, absence de `Connect call failed`)
- [ ] Validation appareil de la release `v0.0.82` (stable) : shell root,
      bouton Actualiser, restauration `/fm`, dossier SAF, absence de
      `Connect call failed`
- [x] P175 : root SAF « openwebui » / « stockage sheel », `/fm/ot/session`
      normalisé (`status: ok`), mort précoce du shell pipe diagnostiquée et
      redémarrage SearXNG fiabilisé (socket libérée + port vérifié) — CI
      `46314193944` verte, prerelease republiée le `2026-11-29T21:55:07Z`,
      `v0.0.81` toujours *Latest*, `v0.0.82_beta` inchangée, hashes et signature
      vérifiés ; validation appareil du shell et du redémarrage à confirmer
- [ ] P176/P177 : `PROOT_TMP_DIR` = `TMPDIR` privé, PATH Debian dans PTY et
      pipe, uvicorn 8889 en `ws="auto"` (fin des 401/404 du relais) —
      `test_p176.py` et garde-fous APK à valider, puis publication
- [x] Rectification `curl_cffi` (C/cffi, wheels Android/Termux existants) dans
      journal, README, PATCHES, requirements, script de bootstrap et PDF ;
      prototype d'intégration du wheel à planifier séparément
- [x] P178 : `proot --kill-on-exit` dans les deux chemins Shell root (PTY et
      pipe), pour éviter la sortie prématurée du shell après une commande —
      24 tests verts, garde-fou APK, CI `46323675043` verte, prerelease
      republiée le `2026-11-29T23:37:12Z`, `v0.0.81` toujours *Latest*,
      `v0.0.82_beta` inchangée, hashes et signature vérifiés
- [x] P179 : rootfs glibc vérifié (`/bin -> usr/bin`, `/usr/bin/bash`, git),
      reconstruction si bash absent (`filter="tar"` au lieu de `data`), shell
      Debian réel, `PROOT_TMP_DIR` dans `getFilesDir()/tmp` au lieu
      d'`Android/data` — mêmes contrôles et publication que P178 ; validation
      appareil du rootfs et du shell à confirmer
- [x] P180 : diagnostic du bit exécutable du chargeur glibc
      (`P180 bash=…(X=…) chargeur=…(X=…)`), réparation des ELF du rootfs et
      pré-vol réel de `proot … /usr/bin/bash` au démarrage — correctif de
      l'`execve(...) Permission denied` observé après la création du rootfs ;
      25 tests verts, garde-fou APK, CI `46326393013` verte, prerelease
      republiée le `2026-11-30T00:07:45Z`, `v0.0.81` toujours *Latest*,
      `v0.0.82_beta` inchangée, hashes et signature vérifiés ; validation
      appareil du pré-vol et du shell à confirmer
- [x] P181 : remplacer le lien `usrmerge` du chargeur glibc (visible sous
      `/lib` et `/usr/lib`, même inode) par un fichier ELF réel en 0755,
      balayage de tout `ld-linux*.so*`, diagnostic depuis le conteneur
      (`toybox`/`ls` de `/system`, chargeur direct, variables LD) — correctif
      de l'EACCES persistant malgré un chargeur déjà exécutable côté hôte ;
      incident CI `46353100479` (marqueur Latin-1) corrigé sans affaiblir le
      contrôle ; 26 tests verts, garde-fou APK UTF-8, CI `46365360411` verte,
      prerelease republiée le `2026-11-30T06:25:55Z`, `v0.0.81` toujours
      *Latest*, `v0.0.82_beta` inchangée, hashes et signature vérifiés ;
      validation appareil du pré-vol et du shell à confirmer
- [x] P182 : cause racine de l'EACCES — le proot Termux embarqué cherche son
      loader sous `/data/data/com.termux/...` (autre app). Couple
      `proot`/`loader` 5.1.107.102 homologue embarqué, `PROOT_LOADER` posé vers
      `filesDir/minidebian/loader`, chmod 0700 à l'extraction, garde-fous APK
      et diagnostic étendus — 27 tests verts, CI `46374866653` verte,
      prerelease republiée le `2026-11-30T07:42:32Z` (confirmation
      utilisateur), `v0.0.81` toujours *Latest*, `v0.0.82_beta` inchangée,
      hashes et signature vérifiés ; validation appareil du pré-vol et du
      shell à confirmer (`P182 PROOT_LOADER=…`, puis
      `P180 preflight bash Debian : OK`)
- [x] P183–P186 : retours après P182 — 10 shells (`OPEN_TERMINAL_MAX_SESSIONS=10`),
      PATH Debian standard **forcé** sous proot dans PTY et tube (`/usr/local/sbin:
      /usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`), echo manuel du tube supprimé,
      avertissements `bash -i` filtrés après EOF, `off` aligné en cas de
      réutilisation, route `/fm/ot/close`, barre de touches façon Termux
      (Esc/Ctrl/Alt/Tab/flèches/Home/End/PgUp/PgDn/Suppr/BS/|/~), boutons
      Ouvrir/Réouvrir/Fermer, *Effacer* retiré, ascenseur xterm visible et
      anti-double-tap — `test_p183.py` et garde-fou APK P184 ; incident CI
      `46383013299` (marqueur bytecode P164 écrasé par la nouvelle docstring)
      puis `46386179543` (`fitAddon.fit()` renommé en `fit`) corrigés sans
      affaiblir les contrôles ; validation appareil demandée après republication
      de la même prerelease
- [x] P187 : `apt update` / `apt install` du mini-Debian — `_prepare_minidebian_apt`
      réécrit `sources.list` en *release* trixie (`deb.debian.org`, `trixie-updates`,
      `security.debian.org trixie-security`), reconstruit le faisceau CA
      (`etc/ssl/certs/ca-certificates.crt`) et écrit `99android`
      (seccomp/`_apt` désactivés, IPv4 forcé) sur les trois chemins d'installation ;
      page *Service* d'Open Terminal : configuration Open WebUI (URL, `Bearer`) et
      clé API masquée avec *Afficher*/*Copier* via `GET /fm/ot/key` —
      `test_p187.py` et garde-fous APK
- [x] P188 : ascenseur tactile — boutons début/page précédente/page suivante/retour
      au prompt dans le Shell root et le terminal natif, barre xterm élargie (14 px),
      `touch-action: pan-y`, `scrollback` natif 10 000 lignes — `test_p188.py`,
      `10-XTerminal.svelte.patch`, `11-android_fm-ot-scroll.patch`
- [x] P189 : « Connection interrupted » du terminal natif — relais WebSocket sans
      délai de lecture (`sock_read=None`) et PING (`heartbeat=30`) —
      `38-routers__machines-ws-idle.patch`
- [x] Livraison P187–P189 : même prerelease `v0.0.82_ot_beta` republiée le
      `2026-11-30T20:54:30Z` (CI `46509829021` verte, tag annoté sur `f1366a4`),
      `v0.0.81` toujours *Latest*, `v0.0.82_beta` inchangée ; debug `324261134`
      octets, release `313196161` octets, `check_apk.py` et `apksigner` OK
- [~] Validation appareil P187–P189 : `apt update` réel, défilement au doigt,
      terminal natif stable sur session longue — en attente des extraits de
      `serveur.log`
- [x] P190 : fake root au modèle proot-distro (`--change-id=0:0 --link2symlink
      --sysvipc -L` au lieu du `-0`), sonde `_probe_rootfs_ecriture()` des
      écritures kernel dpkg depuis l'invité + réextraction non-root
      d'autoréparation, diagnostic `pty.openpty()` journalisé en ERROR,
      patchs 01/05 régénérés par diff ; 31/31 tests verts, build local vert,
      marqueurs P190 vérifiés dans le bytecode, CI `46537078529` vert et
      prerelease `v0.0.82_ot_beta` republiée le 2026-11-30 23:38 UTC
      (check_apk 0 erreur, `CN=OpenWebUI Android`)
- [x] P192 : terminal du chat inutilisable (« ne peut pas ouvrir de
      terminal ») — `ws_terminal` ne gérait le resize que pour pty/winpty ;
      une session backend `pipe` (repli sans `pty.openpty()` sur l'appareil)
      tombait dans la branche winpty et lisait `session["pty_process"]` →
      KeyError immédiate à la connexion websocket. Branche
      `elif backend == "pipe":` (resize = no-op journalisé),
      patch `06-android-ws-pipe.patch` ; `test_p192.py` (websocket pipe sur
      8893, mutant winpty détecté), garde-fou `check_apk.py`
- [x] P191 : postinst ca-certificates — `mktemp` dans $TMPDIR hérité
      (files/tmp, Android/data, chemin hôte non bindé) échoue en « No such
      file or directory » dans l'invité ; `sanitized_environ()` rabat
      TMPDIR/TMP sur `/tmp` du rootfs (gated proot) + `_prepare_minidebian_apt`
      garantit `/tmp` 1777 ; patch `07-android-sanitized-tmpdir.patch`,
      `test_p191.py` vert (marqueurs sources, /tmp 1777 dans l'archive,
      sémantique mktemp hôte, toggle sanitized_environ, sans proot imbriqué
      — écart ptrace_stop documenté), garde-fous `check_apk.py`
- [x] Republier `v0.0.82_ot_beta` avec P191+P192 : tag annoté recréé sur
      `66d7830` (delete-tag `--yes --cleanup-tag`), push
      `origin master v0.0.82_ot_beta`, CI `46605196341` verte,
      `check_apk` **0 erreur** + `apksigner` (`CN=OpenWebUI Android,
      O=FredSources`) sur les assets publiés — fait le 2026-12-01 08:24 UTC
- [x] P193 : terminal sans PTY — *escalier* (`\n` nu sans `\r`) + Entrée
      inopérante (prompts `[Y/n]` invaliables) en backend `pipe` ; émulation
      ONLCR en lecture (`re.sub(rb"(?<!\r)\n", b"\r\n")`, préserve `\r\n`/
      `\r`) et ICRNL en écriture (`\r\n`/`\r` → `\n`), marqueur journalisé au
      spawn ; patch `08-android-pipe-eol.patch`, `test_p193.py` vert
      (sémantique unitaire + intégration bash natif : `\r` exécute, `read`
      valide `y\r`, 0 `\n` nu), garde-fou `check_apk.py` (bytecode P193)
- [x] Analyse `/fm` réelle (`scripts/test_fm.py`, ponctuelle) : rootfs + proot
      embarqués, pty en échec → backend `pipe` ; droits shell vérifiés (uid=0,
      /tmp **1777** après `_prepare_minidebian_apt` P191, bash/apt/dpkg,
      écriture/lecture /tmp), websocket E2E (resize P192, frappe exécutée,
      **0 `\n` nu** → ONLCR prouvée), logs `open_terminal` relus (P166+P193+
      P192) — fait le 2026-12-01 13:30 UTC
- [~] Valider P191/P192/P193 sur appareil : `dpkg --configure
      ca-certificates` après réinstallation, XTerminal et /fm avec PTY
      indisponible (plus d'escalier, Entrée valide, prompts `[Y/n]` d'apt
      répondables) — demande d'extraits de `serveur.log` (marqueur
      « P193 repli pipe : émulation ONLCR/ICRNL active »)
- [x] Republier `v0.0.82_ot_beta` avec P193 : delete release+tag, tag annoté
      sur `6c14c15`, push `origin master v0.0.82_ot_beta` (jamais `--tags`),
      CI `46660103662` verte, `check_apk` **0 erreur** + `apksigner`
      (`CN=OpenWebUI Android, O=FredSources`) sur les assets publiés —
      fait le 2026-12-01 13:55 UTC
- [x] P194 : confinement du Open Terminal dans le rootfs mini-Debian —
      work/storage déplacés DANS le rootfs (`rootfs/root/work`,
      `rootfs/root/storage`), espaces `/workspace` + `/mnt/uploads` (1777),
      `resolv.conf` copié, plus AUCUN bind externe (seuls `/dev` `/proc`
      `/sys`, garde-fou `_dans_rootfs`), API fichiers ancrée sur
      `OPENWEBUI_ANDROID_FS_HOME` (racine rootfs) avec `resolve_path` en
      goulot unique (`_android_confiné` hôte/invité, `/data` → 404), Java SAF
      aligné sur le chemin rootfs (plus de `getExternalFilesDir`), purge
      `environment` conservant `rootfs/root/work`, onglet Service + patchs
      backend 08/10 mis à jour (reconstruction identique prouvée) —
      `test_p194.py` (24 cas), suite complète **36/36**, docs Typst PDF à
      jour — fait le 2026-12-01 19:51 UTC
- [x] Republier `v0.0.82_ot_beta` avec P194 : delete release+tag, tag annoté
      sur `5933fb2`, push `origin master v0.0.82_ot_beta` (jamais `--tags`),
      CI `46733387610` verte, `check_apk` **0 erreur** + `apksigner`
      (`CN=OpenWebUI Android, O=FredSources`) sur les assets publiés
      (debug 324,3 Mo / release 313,2 Mo) — fait le 2026-12-01 20:12 UTC
- [x] P195 : erreur HTTP 500 de `run_command` (/execute) sur appareil —
      `create_runner` ne protégeait pas `pty.openpty()` (simple test
      d'import), tandis que `/api/terminals` retombait en backend pipe
      (P166). Repli pipe à l'exécution + shell `OPENWEBUI_ANDROID_SHELL`
      (P179 usrmerge) + PATH Debian forcé (P176) ; PTY reste le chemin
      préféré. `test_p194.py` 30/30 (dont 6 nouveaux P195),
      `scripts/repro_p500.py` (PTY patché → HTTP 200 au lieu de 500) —
      fait le 2026-12-02 08:00 UTC
- [~] Diagnostiquer la cause du refus PTY sur l'appareil (P190/P195 dans
      `serveur.log` : /dev/ptmx, /dev/pts, errno exact) — repli pipe actif en
      attendant ; demander extraits après l'install de la beta P195
- [x] Republier `v0.0.82_ot_beta` avec P195 : delete release+tag, tag annoté,
      push `origin master v0.0.82_ot_beta` (jamais `--tags`), CI verte
      (`46913308997`), `check_apk` **0 erreur** + `apksigner` EXIT=0 sur les
      assets publiés — **fait le 2026-12-02 15:27 UTC** ; installation sur
      appareil à confirmer
- [x] CI : classification des releases — `*_beta` prerelease, `*_draft`
      draft, sinon release stable (Latest) dans
      `build-apk-submodule.yml` — fait le 2026-12-02 15:25 UTC
- [ ] **v0.0.82 (batch) : suppression du « storage », SAF → `/root`, HOME
      invité = /root (P197) avec garde « terminal réellement activé »**
      (décisions utilisateur : « je ne veux plus de storage » — seul `work`
      reste ; « le saf pointe sur /root » ; « la variable home pour toutes les
      applications dans le terminal sera /root », gated sur l'activation de la
      machine dans la config Open WebUI (P172) et non la simple présence du
      proot armé).
      - [x] Java v0.0.82 : `MiniDebianStorage` → `new File(rootfs, "root")`,
            fallback `MainActivity` → `rootfs/root`,
            `MiniDebianDocumentsProvider` racine `rootfs/root` — fait le
            2026-12-02
      - [x] Patch 07 open-terminal régénéré (E7'') : garde P191/P197 par
            `_android_terminal_actif()` (`OPENWEBUI_ANDROID_MACHINE_ENABLED`
            != "0"), runner.py intact (seul env.py régénéré) — fait le
            2026-12-02
      - [x] Patchs backend 08/09/10/11 régénérés (bannière `/fm` sans
            `/root/storage`, `src == S11p`) — fait le 2026-12-02
      - [x] `check_apk.py` : contrôle storage **inversé** (absence
            d'`OPENWEBUI_ANDROID_STORAGE` dans `android_main.pyc`) + constante
            `_P197_GUEST_HOME` dans `open_terminal/env.pyc` — fait le
            2026-12-02
      - [x] Tests adaptés (test_p171, test_p194, repro_p500) et rejoués sous
            `.venv313` : test_p171 ✓, test_p194 ✓ (24 cas dont « aucun bind
            /root/storage »), test_p154 ✓ (v0.0.82), test_p159 ✓ — fait le
            2026-12-02
      - [x] Docs `maintenance.typ` + `minidebian-android.typ` mises à jour
            (section P197, P194 work seul) et PDF recompilés sans warning —
            fait le 2026-12-02
      - [x] `journal.md` : entrée session v0.0.82 (actions + justifications
            J01) — fait le 2026-12-02 18:45 UTC
      - [x] Commit + push master, re-tag annoté `v0.0.82` sur le nouveau
            commit, CI verte, vérification assets `check_apk` (sans typst,
            storage abs, P197) + `apksigner` + SHA-256, `v0.0.82` Latest,
            `v0.0.81` conservée — fait le 2026-12-02 19:49 UTC (CI
            `46954056274` success ; check_apk 0 erreur ; apksigner
            CN=OpenWebUI Android O=FredSources ; release sans ligne Typst ;
            prereleases 0.0.82 absentes)
- [ ] **P196 : retrait complet de l'outil Typst (D14/R11 révoqué)**, décision
      utilisateur : l'APK ne doit plus embarquer le compilateur `.typ` → PDF.
      Périmètre : patchs backend 27/28/33 régénérés (`compile_typst` retiré de
      `android_tools.py`, import de `builtin.py`, bloc P28 de `utils/tools.py`),
      wheel `typst` retirée (`requirements-min.txt`, `build-wheels.sh`,
      `check_apk.py` MODULES_PIP + docstring), assets `typst/` (9,5 Mo)
      `git rm`, `MainActivity.prepareTypstPackages()` + appel Java, cache
      `TYPST_CACHE_DIR` (env.sh/setup-env.sh/android_main.py), ligne workflow
      + corps release, `scripts/test_p124.py` supprimé (aucun appel). Conservé :
      `countAssets`/`deleteRecursive`, catégorie « Typst » de l'arbre `/fm`
      (P109), docs Typst du projet. Docs `maintenance.typ` réécrites (section
      « Outil Typst retiré ») + PDF recompilé. **Rebuild via CI + republication
      beta** (pas de build local) ; `v0.0.81` reste Latest, `v0.0.82_beta`
      intacte.
      - [x] Patchs 27/28/33 régénérés depuis amont vierge, reconstruits à
            l'identique (`apply_patches.sh --check` 0 échec + arbre de test) —
            fait le 2026-12-02
      - [x] Retraits hors backend appliqués (Gradle, Java, android_main.py,
            env.sh, setup-env.sh, requirements-min, build-wheels, check_apk,
            workflow) — fait le 2026-12-02
      - [x] `git rm -r typst` (9,5 Mo) + `scripts/test_p124.py`
      - [x] `docs/maintenance.typ` réécrites (section retrait) + PDF recompilé
            sans warning
      - [x] `docs/environnement.typ` : aucune référence à ajuster (vérifié)
      - [x] `PATCHES.md` annoté (P11/P126 retrait, dépendances retirées)
      - [x] journal.md (UTC) + todo.md à jour ; commits `abb6482` + `b26cdf1`
            poussés sur master
      - [x] Beta : delete release+tag `v0.0.82_ot_beta`, tag annoté sur
            `b26cdf1`, push, CI `46928554086` verte, assets vérifiés
      - [x] **Promotion release stable `v0.0.82` (décision utilisateur)** : tag
            annoté sur `b26cdf1`, push, CI `46933173783` verte, vérification
            complète (release stable Latest, assets `check_apk` sans typst +
            `apksigner` CN=OpenWebUI Android O=FredSources + SHA-256,
            `v0.0.82` Latest, `v0.0.81` conservé) ; **prereleases
            `v0.0.82_beta` et `v0.0.82_ot_beta` supprimées (releases + tags
            distants + locaux, décision utilisateur)** — puis re-tag `v0.0.82`
            sur `8f0ccd0` (batch storage/SAF/HOME) avec CI `46954056274`
            verte et re-vérification identique — série 0.0.82 = stable unique
            — fait le 2026-12-02 19:49 UTC
      - [x] Vérification finale post-release : `journal.md`/`todo.md` complétés,
            commit de suivi + push master

## Mise à jour v0.0.82 — P198 (fallback machine → code interpreter)

- [x] Diagnostics : exclusion mutuelle machine/code interpreter (frontend) et
      `machine_id` obsolète envoyé quand la machine désactivée disparaît de
      `GET /machines` → 503 « Machine not found », plus aucun outil
- [x] Patch `patches/frontend/11-machine-fallback.svelte.patch` (4 hunks,
      `Chat.svelte`) : purge de la sélection obsolète, repli conditionné par
      `isMachineAvailable()`, anti-réintroduction, garde au payload
- [x] Validation source vierge (`patch -p1` dans `vendor/open-webui/src`) et
      `apply_patches.sh --check` : 58/58 déjà appliqués, 0 échec
- [x] Tests : `test_p154`, `test_p159`, `test_p160` verts (assertion P160
      réalignée sur P179, même intention) ; `py_compile` OK
- [x] Documentation : section P198 dans `docs/maintenance.typ`, PDF recompilé,
      contrôle grammatical ; `journal.md` (UTC) et ce todo à jour
- [x] Commit racine + push master (sans `--tags`) — `c32e89b`
- [x] Re-créer le tag annoté `v0.0.82` sur le nouveau commit (suppression puis
      push nommé), surveiller la CI, vérifier que la release existante est mise
      à jour (assets écrasés) et que `v0.0.81` reste intacte

## Notes de release avec diff (P199)

- [x] Workflow : `fetch-depth: 0` et étape « Corps de release » enrichie
      (commits `git log BASE..HEAD`, `git diff --shortstat`, lien `compare/`,
      SHA publié)
- [x] Base normale (`git describe HEAD^`) et cas du tag déplacé via
      l'annotation `Remplace: <ancien sha>` ; message explicite si même commit
- [x] `scripts/test_p199.py` (3 scénarios sur dépôts temporaires) vert ;
      `scripts/test_p170.py` réaligné sur P195 + contrôles du diff
- [x] `docs/maintenance.typ` (section P199), PDF recompilé, journal à jour
- [x] Mettre à jour les notes de la release `v0.0.82` en cours (diff
      `8f0ccd0..4f4a5ac`) après la CI
- [x] Commit + push master du workflow, des tests et de la doc

## Release v0.0.82 — notes avec diff (tag déplacé annoté)

- [x] Tag `v0.0.82` déplacé sur `4f4a5ac` avec `Remplace: 8f0ccd0…`
      (suppression puis recréation, push nommé)
- [x] CI `46972287638` verte et notes publiées avec la section de diff
      (`8f0ccd0..4f4a5ac`), assets écrasés, `v0.0.81` intacte

## Vérification release v0.0.82 (notes avec diff)

- [x] CI `46972287638` verte ; notes avec diff `8f0ccd0..4f4a5ac`
- [x] Notes automatiques GitHub désactivées (pas de second « Full Changelog »)
      et corps de la release actuelle nettoyé
- [x] Assets : SHA-256 conforme, signature `CN=OpenWebUI Android`,
      `versionName 0.0.82`, patch frontend 11 appliqué ; `v0.0.81` intacte

## Release v0.0.83_beta — P200 (démarrage + embedding) et P201 (journaux)

- [x] P200 — lancement à froid sur Open WebUI : suppression de `last_fm_url`,
      `resume_url` réservé au bouton « Redémarrer l'application »
      (`MainActivity`, test_p169)
- [x] P200 — retrait du mode d'embedding « Default (SentenceTransformers) » et
      du rerank local ; avertissement si aucun moteur ; patch frontend 08
      régénéré (`test_p200`)
- [x] P201 — la console WebView (`journalConsole`) respecte `OWUI_LOGS`
      (défaut off, cache par mtime) ; plus d'écriture quand la journalisation
      est coupée (`test_p201`)
- [x] Tests P169/P200/P201 verts ; `py_compile` des scripts
- [x] `docs/maintenance.typ` : sections P200/P201, PDF recompilé
- [x] Version `0.0.83_beta` : `app/build.gradle`, `_FM_VERSION`, trace P101,
      `check_apk.py`, `test_p154/p159/p160`
- [x] `journal.md` (UTC) et ce todo à jour
- [x] `apply_patches.sh --check` vert (58 déjà appliqués, 0 échec ; patch 08
      régénéré depuis source vierge et rejoué)
- [x] Commit racine + push master (sans `--tags`) — `8cc2a0b`
- [x] Tag annoté `v0.0.83_beta`, push nommé, CI `47513070736` verte
- [x] Prerelease vérifiée : `isPrerelease=true`, jamais `Latest` (`v0.0.82`
      reste Latest), notes avec diff `v0.0.82..v0.0.83_beta`, 2 assets
      (`debug` + `release`)

## Audit de divergence — minimisation des modifications Open WebUI (P202/P203)

- [x] Audit mesuré : 61 patchs (14 du fork), 32 fichiers amont, 112 hunks ;
      tableau de doc périmé relevé (19/57/540)
- [x] Axe 1 — défauts par environnement (`_prepare_env`) : patchs 05, 34,
      frontend 09 et 2 hunks de 04 retirés ; `WEB_SEARCH_ENGINE=searxng` +
      `SEARXNG_QUERY_URL` locale + migration des anciennes valeurs
      (`embedded-searxng`, typo `embeded`) — libellé « SearXNG » accepté
- [x] Axe 2 — code du fork en fichiers (`patches/complements/`,
      `patches/frontend/files/`) : −14 patchs, garde de collision amont,
      `--check` = reconstruction exacte (plus de fausses alertes)
- [x] Axe 3 — traces P99/P104 de `socket/main.py` et journal SearXNG de
      `search_web` retirées ; correctifs P105/P84 conservés
- [x] Axe 4 — patch `knowledge_fs.py` (repli re2) retiré : le shim le rend
      jamais exécuté
- [x] Axe 5 — recherche de fichiers dédoublonnée (`open_webui/android_search.py`,
      diff amont 78 → 38 lignes)
- [x] Axe 6 — `upstream/` : 10 correctifs applicables sur la source vierge +
      titres/descriptions de PR (PR non ouvertes : compte GitHub requis)
- [x] Axe 7 — `--check` exact + fuzz signalé + `scripts/regen_patch.sh` +
      CI : `scripts/run_static_tests.sh` avant le build + version en source
      unique (`VERSION` → gradle, build.sh, `/fm`, check_apk)
- [x] Axe 8 — doc : tableau de divergence réaligné + section d'audit
- [x] Tests réalignés : p151 (défauts par environnement), p154/p159/p160/p200
      (version), p155/p158 (SearXNG), p169/p187/p188 (fichiers du fork),
      p202 (nouveau, rejoue l'audit)
- [x] Garde-fous APK : contrôle `embedded-searxng` remplacé par
      `SEARXNG_QUERY_URL` (marqueur disparu) ; contrôle de version renforcé
      (comparaison au fichier `VERSION`) — justifications au journal
- [x] Suite complète 38/38 verts (`test_fm` compris — épisode de proot figé
      dans la sandbox borné et diagnostiqué, détail au journal) +
      `apply_patches.sh --check` vert + `gradle help` + PDF recompilés
- [x] Piège amont corrigé : les tests importants `open_webui.config` vidaient
      `STATIC_DIR` — `STATIC_DIR` isolé dans les 11 tests concernés
- [x] Commit + push master (sans `--tags`) — `ef4f93e` puis commit de livraison
- [ ] PR amont : ouvrir les 10 pull requests de `upstream/` (compte GitHub)
- [ ] À la prochaine montée amont : retirer de `patches/` les correctifs
      acceptés en amont
- [x] Version `0.0.83_beta_ef4f93e` (id = SHA du commit audité, choix
      utilisateur) posée dans `VERSION`, tests et `--check` verts
- [x] Tag annoté `v0.0.83_beta_ef4f93e`, push nommé, CI `47929612173` verte
      (2 étapes de correction CI : `/tmp/opencode` créé, tolérance d'architecture)
- [x] Prerelease vérifiée : `isPrerelease=true`, jamais « Latest » (`v0.0.82`
      reste Latest), notes avec diff `v0.0.83_beta..v0.0.83_beta_ef4f93e`,
      2 assets, `v0.0.82` et `v0.0.83_beta` intactes
- [x] P204 — `resize_user_terminal` hors des outils du modèle
      (`include_in_schema=False`), tests P204/P178, doc et `--check`
- [x] P205 — versions de tous les produits externes dans les notes de release
      (4 submodules vendor, mini-Debian, proot, Python exact, chaîne Android),
      test `test_p205.py` dans la suite rapide
- [x] v0.0.83_beta_11480f9 — P204/P205 : CI 47942138893 verte, prerelease
      publiée (2 APK, `v0.0.82` toujours Latest), notes avec versions vérifiées
- [x] P206 — dégel SearXNG HEAD 41017942909e : cross-build cffi 2.1.1 (libffi
      statique), curl_cffi 0.17.0 (wheel), msgspec 0.23.0 ; validation
      cryptography 42.0.8 + cffi 2.1.1 OK ; 22 tests verts
- [x] P207 — `update_memory`/`replace` sans `path` ne l'efface plus :
      `model_dump(exclude_unset=True)` + garde `if 'path' in op`,
      `patches/backend/30-utils__memory.py.patch` régénéré,
      `scripts/test_p207.py` (statique + bout en bout SQLite) ; `--check` 0 échec
- [x] v0.0.84_beta — P207 : version `VERSION` = `0.0.84_beta`, doc/journal à jour
- [x] P210 — préférences SearXNG de `/fm` appliquées aux recherches du modèle :
      pont `WebViewCookies` (+ `flush()` sur `onPause`), module
      `android_cookies.py` (liste blanche, blob `preferences=`, priorités),
      surcharges admin (`SEARXNG_SAFESEARCH/CATEGORIES/TIME_RANGE/
      USE_WEBVIEW_PREFERENCES/MODEL_OPTIONS`, vide = auto), alias
      `embedded-searxng` réintroduit (typographie unique), migration unique de
      la langue `all` → `''` ; patchs 04/16/23/28 + frontend 12/13, `test_p210`
      (statique/comportemental), `test_p158`/`test_p155` revus
- [x] P209 — l'outil `search_web` accepte `language`, `safesearch`,
      `time_range`, `categories` ; normalisation des formes proches
      (`int`, casse, liste) dans `android_cookies.normaliser_options()`
- [x] v0.0.84_beta (tag réutilisé) — P209/P210 : `VERSION` = `0.0.84_beta`,
      suite rapide 24 tests verte, `apply_patches.sh --check` 0 échec, doc
      PDF/TXT recompilés ; l'ancienne prerelease du 2026-12-09 (P207 seul) est
      supprimée puis recréée avec P207 + P209/P210
- [x] v0.0.84_beta — publication (tag réutilisé) : CI 48494999911 verte,
      prerelease recréée (2 APK debug 297,1 Mo / release 286,5 Mo),
      `v0.0.83` toujours Latest
- [x] v0.0.84_beta (regénération) — P210 simplifié : `embedded-searxng` par
      défaut, page admin réduite au lien `/fm`, champs safe search / catégories /
      plage / interrupteurs retirés, priorité modèle > cookie > défaut, bascule
      unique d'un `searxng` local ; patchs 04/16/23/28 + 12/13 régénérés,
      test_p158/p202/p210 revus, doc recompilée, tag réutilisé
- [x] v0.0.84_beta (regénération) — publication : CI 48505349286 verte en
      7 min 56 s, prerelease recréée (debug 283,3 Mo / release 273,2 Mo),
      `v0.0.83` toujours Latest
- [x] P211 — script d'initialisation de l'environnement mini-Debian :
      `scripts/init-minidebian.sh` (simulation par défaut, `--apply` ; apt update
      + upgrade global + install `curl jq unzip`, installation globale sans venv),
      embarqué en asset, lancé à l'installation (bg) et à la demande
      (/fm/ot/init), test_p211 + check_apk, docs recompilées, tag réutilisé
- [x] v0.0.84_beta (P211) — publication : CI 48652046727 verte, prerelease
      recréée (debug 283,3 Mo / release 273,2 Mo), `v0.0.83` toujours Latest
- [ ] P206 suite — alignement Open WebUI 0.13.5 : cryptography 48, lxml 6,
      numpy 2, bcrypt 5, argon2 25, pillow 13, regex, psutil, Brotli (cross-build)
- [x] v0.0.84 — promotion stable : `VERSION` = `0.0.84`, tag `v0.0.84` créé,
      prerelease `v0.0.84_beta` (release + tag) supprimée, CI 48669111033 verte,
      `v0.0.84` devient « Latest »
