"""Validation locale P202/P203 : divergence minimisée, version en source unique.

Usage : .venv313/bin/python3 scripts/test_p202.py

Audit du 2026-12-07 (« minimiser les modifications d'Open WebUI tout en
maintenant les fonctionnalités demandées ») :

- le code PROPRE AU FORK (android_fm.py, android_tools.py, bases vectorielles,
  shims, stubs Alembic, pyodide-files.ts) est livré en fichiers simples
  (patches/complements/, patches/frontend/files/), plus en patchs « nouveau
  fichier » ou en patchs empilés sur un fichier du fork ;
- les patchs restants sont des modifications réelles de l'amont, régénérés
  exactement (aucun hunk appliqué « avec fuzz ») ;
- les valeurs par défaut sont posées par l'environnement (android_main.py) ;
- la version de livraison vit dans le fichier VERSION ;
- les correctifs d'intérêt général sont prêt pour l'amont (upstream/).

Aucun serveur n'est ouvert ; les patchs amont sont appliqués dans un répertoire
temporaire.
"""
import subprocess
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
PATCHES = PROJ / 'patches'
SUB = PROJ / 'vendor/open-webui'
print('=== P202/P203 — divergence minimisée, version en source unique ===')

# 1. Aucun patch « nouveau fichier » : le code du fork est livré en fichiers.
nouveaux = []
for p in sorted(PATCHES.glob('*/*.patch')):
    texte = p.read_text(encoding='utf-8', errors='replace')
    if 'new file mode' in texte[:600] or '\n--- /dev/null\n' in texte:
        nouveaux.append(p.name)
assert not nouveaux, f'patches « nouveau fichier » encore présents : {nouveaux}'
for attendu in ('open_webui/android_fm.py', 'open_webui/android_logs.py',
                'open_webui/android_search.py', 'open_webui/tools/android_tools.py',
                'open_webui/retrieval/vector/dbs/local.py',
                'open_webui/retrieval/vector/dbs/none.py',
                'open_webui/migrations/__init__.py'):
    assert (PATCHES / 'complements' / attendu).exists(), f'complément absent : {attendu}'
assert (PATCHES / 'frontend/files/lib/android/pyodide-files.ts').exists()
# P215 — sélecteur de dossier natif Android (upload d'un répertoire).
assert (PATCHES / 'frontend/files/lib/android/pick-directory.ts').exists()
print('OK  code du fork en fichiers simples (complements/ + frontend/files/)')

# 2. Chaîne de patchs : collision amont refusée, contrôle par reconstruction.
apply = (PROJ / 'scripts/apply_patches.sh').read_text(encoding='utf-8')
assert "COLLISION avec l'amont" in apply, "aucune garde contre une collision de nom avec l’amont"
assert 'comparer' in apply and 'reconstruction' in apply, \
    'le mode --check ne reconstruit plus à neuf'
assert 'poser_version' in apply, 'la version de livraison n’est plus générée'
print('OK  apply_patches.sh : collision refusée, contrôle par reconstruction')

# 3. Patchs backend : appliqués sur la source vierge SANS fuzz (contexte exact).
with tempfile.TemporaryDirectory(dir='/tmp/opencode', prefix='p202-') as tmp:
    racine = Path(tmp) / 'open_webui'
    subprocess.run(['cp', '-a', str(SUB / 'backend/open_webui'), str(racine)],
                   check=True)
    fuzz = []
    for p in sorted((PATCHES / 'backend').glob('*.patch')):
        res = subprocess.run(['patch', '-p1', '--forward', '--batch'],
                             cwd=racine, input=p.read_bytes(),
                             capture_output=True)
        assert res.returncode == 0, f'{p.name} : {res.stdout.decode()[-400:]}'
        if b'fuzz' in res.stdout.lower():
            fuzz.append(p.name)
    assert not fuzz, f'patchs appliqués avec du fuzz (régénérer) : {fuzz}'
print('OK  patchs backend : contexte exact, aucun fuzz')

# 4. Correctifs prêts pour l'amont : ils s'appliquent sur la source vierge.
upstream = PROJ / 'upstream'
patches_amont = sorted(upstream.glob('*.patch'))
assert patches_amont, 'aucun correctif préparé pour l’amont'
with tempfile.TemporaryDirectory(dir='/tmp/opencode', prefix='p202-up-') as tmp:
    racine = Path(tmp)
    (racine / 'backend').mkdir()
    subprocess.run(['cp', '-a', str(SUB / 'backend/open_webui'), str(racine / 'backend')],
                   check=True)
    subprocess.run(['sh', '-c', f'cd "{SUB}" && git archive HEAD src | tar -x -C "{racine}"'],
                   check=True)
    for p in patches_amont:
        res = subprocess.run(['git', 'apply', '--check', '-p1', str(p)],
                             cwd=racine, capture_output=True)
        assert res.returncode == 0, f'{p.name} ne s’applique pas sur l’amont : {res.stderr.decode()[:300]}'
print(f'OK  upstream/ : {len(patches_amont)} correctifs applicables sur la source vierge')

# 5. Version de livraison : source unique, partout cohérente.
version = (PROJ / 'VERSION').read_text(encoding='utf-8').strip()
assert version, 'fichier VERSION vide'
gradle = (PROJ / 'app/build.gradle').read_text(encoding='utf-8')
assert 'file("${rootDir}/VERSION")' in gradle
build = (PROJ / 'scripts/build.sh').read_text(encoding='utf-8')
assert '"$PROJ/VERSION"' in build
gen = (PROJ / 'src/open_webui/_android_version.py').read_text(encoding='utf-8')
assert f'VERSION = "{version}"' in gen
fm = (PATCHES / 'complements/open_webui/android_fm.py').read_text(encoding='utf-8')
assert version not in fm, 'la version est encore écrite en dur dans android_fm.py'
assert '_version_livraison()' in fm
apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'VERSION_APK' in apk and '_android_version.pyc' in apk
print(f'OK  version {version} : source unique, lue partout')

# 6. Les valeurs par défaut viennent de l'environnement, pas de l'amont.
amain = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
for attendu in ('os.environ.setdefault("VECTOR_DB", "local")',
                'os.environ.setdefault("WEBSOCKET_SERVER_PING_TIMEOUT", "300")',
                'os.environ.setdefault("MINERU_API_MODE", "cloud")',
                'os.environ.setdefault("WEB_SEARCH_ENGINE", "embedded-searxng")'):
    assert attendu in amain, attendu
for retire in ('patches/backend/05-env.py.patch',
               'patches/backend/29-tools__knowledge_fs.py.patch',
               'patches/backend/34-config__extraction_defaults.py.patch',
               'patches/frontend/09-WebSearch.svelte.patch'):
    assert not (PROJ / retire).exists(), f'{retire} encore présent'
print('OK  défauts par environnement ; patchs de valeurs supprimés')

print('\nTous les cas P202/P203 sont valides.')
