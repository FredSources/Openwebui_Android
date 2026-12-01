"""Validation locale P191 : TMPDIR de l'invité fonctionnel pour les postinst.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p191.py

Le postinst de `ca-certificates` (et de beaucoup d'autres paquets) fait
`mktemp ca-certificates.tmp.XXXXXX` : mktemp place le fichier dans $TMPDIR.
Sur l'appareil, l'invité proot hérite du TMPDIR applicatif (files/tmp, sous
Android/data) — un chemin HÔTE que proot ne bind jamais dans le rootfs. Le
postinst échoue donc en « No such file or directory » et
`dpkg --configure ca-certificates` ne peut pas tourner.

Le correctif rabat TMPDIR/TMP de l'invité proot sur /tmp du rootfs (réel, 1777)
dans open_terminal/env.py::sanitized_environ(), et garantit l'existence de /tmp
avec le bit collant dans android_main._prepare_minidebian_apt().

NB — proot imbriqué : comme pour test_p190.py, exécuter un proot réel depuis ce
conteneur proot est invalide (waitpid non implémenté : le process pend en
tracing stop et résiste même à SIGKILL). Le test ne lance donc AUCUN proot :
il reproduit la sémantique exacte de mktemp au niveau hôte (mktemp refuse un
$TMPDIR inexistant — c'est ce que fait le postinst) et exécute le code réel
de sanitized_environ() par import maîtrisé.
"""
import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

print('=== P191 — TMPDIR de l\'invité fonctionnel pour les postinst ===')

# 1. Marqueurs sources.
_env = (PROJ / 'src/open_terminal/env.py').read_text(encoding='utf-8')
for morceau in ('P191', '_P191_GUEST_TMPDIR', 'env["TMPDIR"]',
                'env["TMP"]', '"OPENWEBUI_ANDROID_PROOT"'):
    assert morceau in _env, 'env.py : marqueur P191 absent — ' + morceau
print('OK  env.py : rebat TMPDIR/TMP sur /tmp de l\'invité (gated proot)')

_am = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'P191 /tmp du rootfs non garanti' in _am, \
    'android_main.py : garde /tmp (1777) absente'
assert '_tmp.chmod(0o1777)' in _am, 'android_main.py : bit collant /tmp absent'
print('OK  android_main.py : /tmp du rootfs garanti (existe, 1777)')

# 2. Source de vérité : le patch du rebat (07-android-sanitized-tmpdir.patch).
patch07 = (PROJ / 'patches/open-terminal/07-android-sanitized-tmpdir.patch') \
    .read_text(encoding='utf-8')
for morceau in ('_P191_GUEST_TMPDIR', 'TMPDIR', 'OPENWEBUI_ANDROID_PROOT'):
    assert morceau in patch07, 'patch 07 : morceau absent — ' + morceau
print('OK  patch 07 : rebat TMPDIR/TMP présent dans les patchs open-terminal')

# 3. L'image embarquée contient bien /tmp à 1777 (membres du tar, extraction
#    complète inutile — on lit l'archive sans la déballer).
found = None
with tarfile.open(PROJ / 'minidebian/rootfs.tar.xz', 'r:xz') as tar:
    for m in tar.getmembers():
        # Les entrées peuvent être préfixées (./tmp/) ; mode 1777 attendu.
        if m.name.rstrip('/') in ('tmp', './tmp'):
            found = m
            break
assert found is not None, 'rootfs embarqué : /tmp absent de l\'archive'
assert found.isdir(), 'rootfs embarqué : /tmp n\'est pas un répertoire'
assert found.mode & 0o7777 == 0o1777, \
    'rootfs embarqué : /tmp n\'est pas collant 1777 (mode=%o)' % found.mode
print('OK  rootfs embarqué : /tmp présent, répertoire collant 1777 '
      '(mode=%o)' % found.mode)

# 4. Sémantique de mktemp reproduite au niveau hôte : mktemp refuse un
#    $TMPDIR inexistant (message exact du postinst) et accepte un répertoire
#    réel. C'est tout ce que fait le postinst — pas besoin de proot pour le
#    prouver, la logique de $TMPDIR est celle de glibc/coreutils partagés.
base = Path(tempfile.mkdtemp(prefix='p191-', dir='/tmp/opencode'))
try:
    hote_tmp = base / 'hote-tmp'
    hote_tmp.mkdir(parents=True, exist_ok=True)
    env_inexistant = dict(os.environ, TMPDIR=str(base / 'n-existe-pas'),
                          TMP=str(base / 'n-existe-pas'))
    rep = subprocess.run(['mktemp', '-d'], env=env_inexistant,
                         capture_output=True, text=True, timeout=15)
    assert rep.returncode != 0, ('mktemp a réussi avec un TMPDIR inexistant — '
                                 'le postinst ne serait pas cassé')
    assert 'No such file or directory' in rep.stderr, rep.stderr[-300:]
    print('OK  reproduction : mktemp échoue en « No such file or directory » '
          'avec un TMPDIR inexistant (message postinst exact)')

    env_corrige = dict(os.environ, TMPDIR='/tmp', TMP='/tmp')
    rep = subprocess.run(['mktemp', '-d'], env=env_corrige,
                         capture_output=True, text=True, timeout=15)
    assert rep.returncode == 0, (rep.stdout[-300:], rep.stderr[-300:])
    assert rep.stdout.startswith('/tmp/'), rep.stdout
    print('OK  correctif : TMPDIR=/tmp -> mktemp réussit dans /tmp '
          '(l\'invité, géré par sanitized_environ)')

    # 5. Code réel : sanitized_environ() par import, sans proot.
    sys.path = [str(PROJ / 'src')] + [p for p in sys.path
                                      if p not in ('', str(PROJ))]
    from open_terminal import env as _ote  # noqa: E402

    _avait_proot = os.environ.get('OPENWEBUI_ANDROID_PROOT')
    try:
        os.environ['OPENWEBUI_ANDROID_PROOT'] = 'oui'
        os.environ['TMPDIR'] = str(hote_tmp)
        os.environ['TMP'] = str(hote_tmp)
        env_proot = _ote.sanitized_environ()
        assert env_proot.get('TMPDIR') == '/tmp', env_proot.get('TMPDIR')
        assert env_proot.get('TMP') == '/tmp', env_proot.get('TMP')
        print('OK  sanitized_environ : TMPDIR/TMP rabattus sur /tmp sous proot')

        os.environ.pop('OPENWEBUI_ANDROID_PROOT', None)
        env_hote_pur = _ote.sanitized_environ()
        assert env_hote_pur.get('TMPDIR') == str(hote_tmp), \
            env_hote_pur.get('TMPDIR')
        assert env_hote_pur.get('TMP') == str(hote_tmp), \
            env_hote_pur.get('TMP')
        print('OK  sanitized_environ : TMPDIR hôte conservé hors proot '
              '(aucun effet de bord)')
    finally:
        if _avait_proot is None:
            os.environ.pop('OPENWEBUI_ANDROID_PROOT', None)
        else:
            os.environ['OPENWEBUI_ANDROID_PROOT'] = _avait_proot

    # 6. Garde-fous APK compilés dans check_apk.py (env.pyc + android_main.pyc).
    apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
    for morceau in ('_P191_GUEST_TMPDIR', 'P191 /tmp du rootfs non garanti'):
        assert morceau in apk, 'check_apk.py : garde-fou P191 absent — ' + morceau
    print('OK  check_apk.py : garde-fous P191 présents (env.pyc + android_main.pyc)')

finally:
    # Nettoyage des éventuels process de test (aucun proot lancé ici).
    import shutil
    shutil.rmtree(base, ignore_errors=True)

print('\nTous les cas P191 sont valides.')
