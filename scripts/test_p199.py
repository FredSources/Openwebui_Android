"""Validation P199 : notes de release avec diff depuis la dernière release.

Usage : .venv313/bin/python3 scripts/test_p199.py

Extrait l'étape « Corps de release » du workflow, la rejoue sur de petits
dépôts git temporaires (créés sous .tmp/) et vérifie :

1. release normale : base = dernière release (git describe HEAD^) ;
2. tag déplacé : l'annotation « Remplace: <sha> » impose l'ancien commit de
   la MÊME version comme base du diff (pas la release d'avant) ;
3. même commit : message explicite, aucune section de diff vide.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

PROJ = Path(__file__).resolve().parents[1]
print('=== P199 — notes de release : diff depuis la dernière release ===')

workflow = yaml.safe_load(
    (PROJ / '.github/workflows/build-apk-submodule.yml').read_text(encoding='utf-8'))
steps = workflow['jobs']['build']['steps']

checkout = next(s for s in steps if str(s.get('uses', '')).startswith('actions/checkout'))
assert checkout['with'].get('fetch-depth') == 0, 'fetch-depth 0 requis pour le diff'

publication = next(s for s in steps if s.get('name') == 'Release GitHub (tags v*)')
assert publication['with'].get('generate_release_notes') is False, \
    'notes automatiques GitHub : second changelog contradictoire'

corps = next(s for s in steps if str(s.get('name', '')).startswith('Corps de release'))
run = corps['run']
# Les deux chemins de submodules n'existent pas dans les dépôts de test.
run = run.replace(
    'OW=$(git -C vendor/open-webui describe --tags --exact-match 2>/dev/null || echo "v0.13.5")',
    'OW=v0.13.5')
run = run.replace(
    'SX=$(git -C vendor/searxng rev-parse --short=7 HEAD)', 'SX=abc1234')

RACINE_TMP = PROJ / '.tmp'
RACINE_TMP.mkdir(exist_ok=True)


def git(*args, cwd):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def nouveau_depot():
    return Path(tempfile.mkdtemp(prefix='p199-', dir=RACINE_TMP))


def commit(d, contenu, message):
    (d / 'f.txt').write_text(contenu)
    git('add', '.', cwd=d)
    git('commit', '-qm', message, cwd=d)
    return git('rev-parse', 'HEAD', cwd=d)


def executer(d, tag, sha):
    env = dict(os.environ, TAG=tag, REPO='FredSources/Openwebui_Android',
               GITHUB_SHA=sha, GITHUB_REF_NAME=tag)
    subprocess.run(['bash', '-e', '-c', run], cwd=d, env=env, check=True,
                   stdout=subprocess.DEVNULL)
    return (Path(d) / '.tmp/release-body.md').read_text(encoding='utf-8')


depots = []
try:
    # 1. Release normale : base = tag précédent (v0.0.81).
    d = nouveau_depot()
    depots.append(d)
    git('init', '-q', cwd=d)
    git('config', 'user.email', 'test@example.invalid', cwd=d)
    git('config', 'user.name', 'test', cwd=d)
    commit(d, 'A\n', 'commit A initial')
    git('tag', '-a', 'v0.0.81', '-m', 'v0.0.81', cwd=d)
    sha_b = commit(d, 'A\nB\n', 'commit B correctif')
    sha_c = commit(d, 'A\nB\nC\n', 'commit C P198')
    git('tag', '-a', 'v0.0.82', '-m', 'v0.0.82', cwd=d)
    corps_txt = executer(d, 'v0.0.82', sha_c)
    assert 'Modifications depuis v0.0.81' in corps_txt, corps_txt
    assert 'commit C P198' in corps_txt and 'commit B correctif' in corps_txt
    assert 'commit A initial' not in corps_txt, 'base trop ancienne'
    assert 'compare/v0.0.81...v0.0.82' in corps_txt
    assert '## Commit' in corps_txt and sha_c[:7] in corps_txt
    print('OK  release normale : diff depuis la dernière release (v0.0.81)')

    # 2. Tag déplacé : base = ancien commit de la même version.
    d = nouveau_depot()
    depots.append(d)
    git('init', '-q', cwd=d)
    git('config', 'user.email', 'test@example.invalid', cwd=d)
    git('config', 'user.name', 'test', cwd=d)
    commit(d, 'A\n', 'commit A initial')
    git('tag', '-a', 'v0.0.81', '-m', 'v0.0.81', cwd=d)
    sha_ancien = commit(d, 'A\nB\n', 'commit B correctif')
    git('tag', '-a', 'v0.0.82', '-m', 'v0.0.82', cwd=d)
    sha_nouveau = commit(d, 'A\nB\nC\n', 'commit C P198')
    git('tag', '-d', 'v0.0.82', cwd=d)
    git('tag', '-a', 'v0.0.82', sha_nouveau, '-m', 'v0.0.82 — P198',
        '-m', 'Remplace: ' + sha_ancien, cwd=d)
    corps_txt = executer(d, 'v0.0.82', sha_nouveau)
    assert 'Modifications depuis commit ' + sha_ancien[:7] in corps_txt, corps_txt
    assert 'tag déplacé' in corps_txt
    assert 'commit C P198' in corps_txt and 'commit B correctif' not in corps_txt
    assert 'compare/' + sha_ancien + '...v0.0.82' in corps_txt
    print('OK  tag déplacé : diff ancien commit -> nouveau commit de la même version')

    # 3. Même commit : message explicite, pas de liste vide.
    d = nouveau_depot()
    depots.append(d)
    git('init', '-q', cwd=d)
    git('config', 'user.email', 'test@example.invalid', cwd=d)
    git('config', 'user.name', 'test', cwd=d)
    sha = commit(d, 'A\n', 'seul commit')
    git('tag', '-a', 'v0.0.1', '-m', 'v0.0.1', cwd=d)
    corps_txt = executer(d, 'v0.0.1', sha)
    assert 'Aucun changement de code' in corps_txt, corps_txt
    print('OK  même commit : message explicite, aucun diff vide')
finally:
    for d in depots:
        shutil.rmtree(d, ignore_errors=True)

print('\nTous les cas P199 sont valides.')
