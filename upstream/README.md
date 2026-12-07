# Correctifs à proposer à Open WebUI amont

Ce dossier regroupe les corrections du fork qui ne sont **pas spécifiques à
Android** : elles corrigent un bug ou une fragilité d'Open WebUI lui-même. Les
proposer en amont (pull request sur `open-webui/open-webui`) les ferait
disparaître de `patches/` à la prochaine montée de version — c'est le principal
levier de réduction de la divergence sur le long terme.

Chaque fichier s'applique sur la source vierge de la version cible
(`v0.13.5`) :

```bash
cd vendor/open-webui
git apply --check -p1 ../../upstream/<correctif>.patch   # vérification
git apply -p1 ../../upstream/<correctif>.patch           # application
```

`scripts/test_p202.py` rejoue cette vérification pour tous les correctifs du
dossier : un correctif qui ne s'applique plus à l'amont fait échouer le test.

## Avant d'ouvrir la PR

- les commentaires des diff sont en français : les traduire en anglais dans la
  PR (le code, lui, est prêt) ;
- une PR par correctif, sur une branche dédiée ;
- ne pas mentionner l'APK ni Android dans la description : le correctif est
  utile indépendamment de notre projet.

## Les correctifs

| Fichier | Cible | Pourquoi c'est générique |
|---|---|---|
| `managed-tmpdir.patch` | `backend/open_webui/utils/machines/managed.py` | `tempfile.mkdtemp(dir='/tmp')` est évalué à l'import : `/tmp` n'existe pas partout (sandbox Android, conteneurs restreints). Utiliser `TMPDIR` quand il est défini. |
| `lazy-import-ldap3.patch` | `backend/open_webui/routers/auths.py` | `ldap3` est importé au démarrage alors qu'il ne sert qu'à l'authentification LDAP : une installation sans LDAP démarre plus lentement et échoue si la dépendance manque. |
| `lazy-import-mcp.patch` | `backend/open_webui/routers/configs.py` | Idem pour `MCPClient` (chaîne `mcp`/`httpx`/`jsonschema`) : import à l'usage. |
| `lazy-import-black.patch` | `backend/open_webui/routers/utils.py` | `black` n'est requis que par `format_code` : import à l'usage. |
| `pdf-ocr-optional.patch` | `backend/open_webui/retrieval/loaders/pdf.py` | `rapidocr` est optionnel : son absence doit ignorer l'OCR des PDF, pas lever une `ImportError` non gérée. |
| `web-search-error-engine.patch` | `backend/open_webui/routers/retrieval.py` | Le message « No search engine API key found » ne dit pas quel moteur est configuré : impossible à diagnostiquer. |
| `web-main-content.patch` | `backend/open_webui/retrieval/web/utils.py` | Extraire le contenu principal (`<main>`, `<article>`) réduit le bruit des pages balisées sémantiquement. |
| `memory-search-tokens.patch` | `backend/open_webui/utils/memory.py` | La recherche mémoire ne trouve rien dès qu'un mot diffère : matching par jetons, repli « la moitié des mots », accents/casse normalisés. |
| `knowledge-file-search-tokens.patch` | `backend/open_webui/models/knowledge.py` | La recherche de fichiers ne trouve pas « rapport-vulnerabilites.json » avec « rapport vulnerabilites » : normalisation des jetons (casse, accents, tirets/espaces), facteurée en trois fonctions de module. |
| `chat-machine-fallback.patch` | `src/lib/components/chat/Chat.svelte` | Une machine retirée de la configuration restait sélectionnée : `machine_id` obsolète envoyé → 503 « Machine not found » et aucun outil d'exécution. Purge de la sélection obsolète + repli sur l'interpréteur de code. |

## Titres et descriptions suggérés

1. `managed-tmpdir.patch`
   - titre : `fix: respect TMPDIR when creating the managed-machine work dir`
   - corps : `tempfile.mkdtemp(prefix='open-webui-', dir='/tmp')' runs at import time and fails with PermissionError on any platform where /tmp is not writable (restricted sandboxes, hardened containers). Use the TMPDIR default when the environment provides one.`

2. `lazy-import-ldap3.patch` / `lazy-import-mcp.patch` / `lazy-import-black.patch`
   - titre : `perf: import ldap3 / MCPClient / black lazily`
   - corps : `These modules are only needed for specific features (LDAP auth, MCP settings, code formatting) but are imported at startup. Importing them on use shortens startup time and lets deployments without those optional dependencies boot normally.`

3. `pdf-ocr-optional.patch`
   - titre : `fix: treat rapidocr as optional in PDFLoader`
   - corps : `PDFLoader raises ImportError at extract_images time when rapidocr is not installed. Treat the OCR backend as optional and skip image OCR cleanly instead.`

4. `web-search-error-engine.patch`
   - titre : `fix: report the configured engine in web-search error message`
   - corps : `"No search engine API key found in environment variables" does not say which engine was configured, which makes misconfiguration hard to diagnose.`

5. `web-main-content.patch`
   - titre : `feat: prefer the main content area when scraping web pages`
   - corps : `When a page is semantically marked up, extract from <main>/<article>/[role=main] when they hold real text. This reduces navigation/chrome noise in search results.`

6. `memory-search-tokens.patch`
   - titre : `fix: token-based matching for memory recall`
   - corps : `The exact-substring match returns [] as soon as one word differs. Match on normalized tokens (case, accents, separators) with an exact pass first and a half-of-tokens fallback.`

7. `knowledge-file-search-tokens.patch`
   - titre : `fix: token-based search in knowledge file listings`
   - corps : `"rapport vulnerabilites" does not find "rapport-vulnerabilites.json". Fold case, accents and space/dash/underscore, then require every token in filename and (optionally) content. The folding helpers are defined once at module level.`

8. `chat-machine-fallback.patch`
   - titre : `fix: drop a vanished machine selection and fall back to the code interpreter`
   - corps : `When a configured machine is removed, the frontend keeps it selected and sends its id; the backend answers 503 "Machine not found" and the assistant ends up without any execution tool. Clear the stale selection and restore codeInterpreterEnabled.`
