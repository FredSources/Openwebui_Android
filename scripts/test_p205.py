"""Validation statique P205 : versions de tous les produits externes dans les notes.

Usage : .venv313/bin/python3 scripts/test_p205.py

Contexte : les notes de release GitHub ne citaient que trois lignes (Open WebUI,
SearXNG, « Python 3.13 »). Demande du 2026-12-07 : y faire figurer la version de
CHAQUE produit externe, Python compris. Le tableau « Composants embarqués » est
donc complété avec les quatre submodules vendor, le rootfs mini-Debian, proot,
le Python de build (version exacte, pas seulement `3.13`) et la chaîne Android.

Les valeurs sont lues à leur source dans le workflow (git, pyproject,
`build.gradle`, `minidebian/manifest.json`, `src/searx/version_frozen.py`) : ce
test vérifie que la lecture dynamique est bien en place et que les fichiers
sources sont cohérents entre eux.
"""
import json
import re
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

print('=== P205 — inventaire des versions dans les notes de release ===')

workflow = (PROJ / '.github/workflows/build-apk-submodule.yml').read_text(encoding='utf-8')

# 1. Le tableau des composants couvre tous les produits externes.
composants = (
    '| Application |',
    '| Open WebUI |',
    '| SearXNG |',
    '| Open Terminal |',
    '| proot-distro |',
    '| mini-Debian |',
    '| proot (rootfs) |',
    '| Python |',
    '| Chaîne Android |',
)
for ligne in composants:
    assert ligne in workflow, 'composant absent du tableau de release : ' + ligne
print('OK  tableau : application, 4 submodules vendor, mini-Debian, proot, Python, chaîne Android')

# 2. Chaque version est lue à sa source, jamais recopiée à la main.
sources = (
    'OW=$(git -C vendor/open-webui describe --tags --exact-match',
    'OT=$(git -C vendor/open-terminal describe --tags --exact-match',
    'PD=$(git -C vendor/proot-distro describe --tags --exact-match',
    'SXVER=$(sed -nE',
    'src/searx/version_frozen.py',
    'PY=$(.venv313/bin/python3 --version',
    'CHAQ=$(sed -nE',
    'AGP=$(sed -nE',
    'GRADLE=$(basename',
    'SDK=$(sed -nE',
    'NDK=$(sed -nE',
    'JAVA=$(java -version',
    'NODE=$(node --version',
    'minidebian/manifest.json',
)
for extrait in sources:
    assert extrait in workflow, 'lecture dynamique absente : ' + extrait
print('OK  versions lues à la source (git, pyproject, build.gradle, manifeste, version_frozen)')

# 3. La version de Python n'est plus figée en dur.
assert '| Python | 3.13 (Chaquopy 17.2) |' not in workflow, \
    'ancienne ligne Python figée toujours présente'
assert '| Python | \\`$PY\\` (Chaquopy \\`$CHAQ\\`) |' in workflow, \
    'ligne Python non reliée aux versions lues'
print('OK  Python et Chaquopy affichent leur version exacte')

# 4. Les fichiers sources concordent avec ce que le workflow publiera.
def version_pyproject(rel):
    texte = (PROJ / rel).read_text(encoding='utf-8')
    trouve = re.search(r'^version = "([^"]+)"', texte, re.M)
    assert trouve, 'version introuvable dans ' + rel
    return trouve.group(1)

ow = json.loads((PROJ / 'vendor/open-webui/package.json').read_text(encoding='utf-8'))['version']
assert 'echo "v0.13.5"' in workflow and ow == '0.13.5', (ow,)
ot = version_pyproject('vendor/open-terminal/pyproject.toml')
assert ot == '0.18.8', ot
fallback = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
assert 'return "%s"' % ot in fallback, 'repli de version Open Terminal divergent de pyproject'
pd = version_pyproject('vendor/proot-distro/pyproject.toml')
assert re.fullmatch(r'\d+\.\d+\.\d+', pd), pd
print('OK  Open WebUI %s, Open Terminal %s, proot-distro %s' % (ow, ot, pd))

searx = (PROJ / 'src/searx/version_frozen.py').read_text(encoding='utf-8')
version_string = re.search(r'^VERSION_STRING = "([^"]+)"', searx, re.M).group(1)
branche = re.search(r'^GIT_BRANCH = "([^"]+)"', searx, re.M).group(1)
assert version_string == '1.0.0+' + branche[:7], (version_string, branche)
print('OK  SearXNG %s (commit %s)' % (version_string, branche[:7]))

manifest = json.loads((PROJ / 'minidebian/manifest.json').read_text(encoding='utf-8'))
assert manifest.get('suite') and manifest.get('date'), manifest
proot = manifest.get('binaires', {}).get('proot', {}).get('version')
assert proot, 'version de proot absente du manifeste mini-Debian'
print('OK  mini-Debian %s (%s), proot %s' % (manifest['suite'], manifest['date'], proot))

version = (PROJ / 'VERSION').read_text(encoding='utf-8').strip()
assert re.fullmatch(r'\d+\.\d+\.\d+[0-9A-Za-z._-]*', version), version
print('OK  application %s' % version)

# 5. Documentation et journal à jour (règle projet : changement documenté).
assert 'P205' in (PROJ / 'docs/maintenance.typ').read_text(encoding='utf-8'), \
    'documentation non mise à jour'
assert 'P205' in (PROJ / 'journal.md').read_text(encoding='utf-8'), \
    'décision non journalisée'
print('OK  documentation et journal à jour')

print('\nTous les cas P205 sont valides.')
