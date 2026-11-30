"""Validation locale P190 : fake root proot-distro et écritures kernel réelles.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p190.py

`apt install` échouait en « Permission denied » sur rename(status -> status-old)
et sur link() des fichiers de secours de dpkg : proot `-0` (legacy) laisse le
NOYAU appliquer ses vrais contrôles avec l'uid RÉEL de l'app, or dpkg écrit
dans des répertoires possédés 0:0. Le correctif (a) aligne le préfixe proot
sur le modèle proot-distro qui fait tourner apt sur le même téléphone
(--change-id=0:0 --link2symlink --sysvipc -L) et (b) sonde RÉELLEMENT
l'écriture depuis l'invité, avec réextraction non-root si elle est refusée
(seule façon de rendre les répertoires possédés par l'uid de l'app).

NB : le proot imbriqué est invalide dans les conteneurs proot (waitpid non
implémenté : le process pend et se laisse arrêter par le noyau). L'étape 6
teste donc la LOGIQUE de la sonde sur le code réel (argv construit, codes de
retour, sentinelles ``True``/``False``/``None``) par une double maîtrisée de
``subprocess.run`` ; seule la sentinelle « conteneur absent » est vérifiée par
exécution réelle (aucun process lancé). La validation des écritures réelles a
lieu sur l'appareil : lignes ``P190 sonde écriture dpkg REFUSÉE…`` et
``P190 sonde écriture dpkg impossible…`` de ``serveur.log``.
"""
import importlib.util
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P190 — fake root proot-distro et écritures kernel réelles ===')

# 1. Source de vérité : le patch du préfixe proot.
patch01 = (PROJ / 'patches/open-terminal/01-android-proot-runner.patch').read_text(encoding='utf-8')
for marqueur in ('--change-id=0:0', '--link2symlink', '--sysvipc', '"-L"'):
    assert marqueur in patch01, 'patch 01 : option absente — ' + marqueur
assert '"-0"' not in patch01, ('patch 01 : le legacy -0 est encore présent — '
                               'dpkg resterait en EACCES')
print('OK  patch 01 : fake root proot-distro, plus de -0 legacy')

# 2. Runner généré (reconstruit par apply_patches.sh).
runner = PROJ / 'src/open_terminal/utils/runner.py'
contenu = runner.read_text(encoding='utf-8')
for marqueur in ('--change-id=0:0', '--link2symlink', '--sysvipc', '"-L",'):
    assert marqueur in contenu, 'runner.py : option absente — ' + marqueur
assert '"-0"' not in contenu, ('runner.py : le legacy -0 est encore présent — '
                               'dpkg reste en EACCES')
print('OK  runner généré : fake root proot-distro, plus de -0 legacy')

# 3. Sonde P190 et réparation dans android_main.py.
am_source = PROJ / 'app/src/main/python/android_main.py'
code = am_source.read_text(encoding='utf-8')
for marqueur in ('def _probe_rootfs_ecriture(',
                 'P190 sonde écriture dpkg REFUSÉE',
                 'P190 réparation : extraction directe',
                 'P190 échec après réextraction',
                 'réextraction pour rétablir la propriété réelle'):
    assert marqueur in code, 'android_main.py : marqueur absent — ' + marqueur
print('OK  sonde P190 et réparation présentes dans android_main.py')

# 4. Garde-fous APK (bytecode package) — même logique que P166/P187.
apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('P190 sonde', '--change-id=0:0',
                 'P190 pty.openpty() indisponible'):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur
print('OK  garde-fous APK P190 présents')

# 5. Journal de bord.
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P190' in journal and 'change-id' in journal
print('OK  journal P190 présent')

# 6. Logique de la sonde sur le code réel, sans proot imbriqué.
base = Path(tempfile.mkdtemp(prefix='p190-', dir='/tmp/opencode'))
try:
    spec = importlib.util.spec_from_file_location('android_main_p190', am_source)
    am = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(am)

    # 6a. Conteneur absent (chemin réel, aucun process lancé) -> None.
    exec_home_absent = base / 'absent'
    assert am._probe_rootfs_ecriture(exec_home_absent) is None
    print('OK  sonde : conteneur absent -> None (pas de réparation intempestive)')

    # 6b. Banc contrôlé : le proot réel est remplacé par une double.
    exec_home = base / 'files'
    mini = exec_home / 'minidebian'
    mini.mkdir(parents=True)
    rootfs = exec_home / 'proot-distro/containers/minidebian/rootfs'
    rootfs.mkdir(parents=True)
    (exec_home / 'tmp').mkdir(parents=True)
    for nom in ('proot', 'libandroid-shmem.so', 'libtalloc.so.2'):
        (mini / nom).symlink_to(PROJ / 'minidebian' / nom)

    appels = []

    class _FauxResultat:
        def __init__(self, returncode, stderr=''):
            self.returncode = returncode
            self.stderr = stderr

    def fake_run(argv, env=None, capture_output=None, timeout=None, text=None):
        appels.append((argv, env))
        f = fake_run.scenario
        if f == 'encore-absent':
            return _FauxResultat(1, 'touch: /var/lib/dpkg/.p190-probe: '
                                      'Permission denied')
        raise AssertionError('scénario fake_run inconnu : %s' % f)

    fake_run.scenario = 'encore-absent'
    original_run = am.subprocess.run
    am.subprocess.run = fake_run
    try:
        assert am._probe_rootfs_ecriture(exec_home) is False
    finally:
        am.subprocess.run = original_run
    print('OK  sonde : écriture refusée par le noyau -> False (réextraction)')

    # L'argv réellement construit par la sonde (préfixe + commande dpread).
    argv, env = appels[0]
    texte = ' '.join(argv)
    for morceau in ('--change-id=0:0', '--link2symlink', '--sysvipc', '-L',
                    '-r', str(rootfs), '/bin/sh', '-c',
                    'touch /var/lib/dpkg/.p190-probe'):
        assert morceau in texte, 'argv sonde : absent — ' + morceau
    assert env['PATH'] == '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
    assert env['LD_LIBRARY_PATH'] == str(mini)
    assert env['PROOT_TMP_DIR'] == str(exec_home / 'tmp')
    print('OK  argv sonde : fake root proot-distro + écriture dpkg exacte')

    # 6c. Succès -> True.
    def fake_run_ok(argv, env=None, capture_output=None, timeout=None, text=None):
        return _FauxResultat(0)

    am.subprocess.run = fake_run_ok
    try:
        assert am._probe_rootfs_ecriture(exec_home) is True
    finally:
        am.subprocess.run = original_run
    print('OK  sonde : écriture autorisée -> True')

    # 6d. Proot/rootfs absents après leur présence -> None (diagnostic distinct).
    shutil.rmtree(rootfs)
    am.subprocess.run = fake_run
    try:
        assert am._probe_rootfs_ecriture(exec_home) is None
    finally:
        am.subprocess.run = original_run
    print('OK  sonde : conteneur disparu -> None (pas de réparation)')

finally:
    shutil.rmtree(base, ignore_errors=True)

print('\nTous les cas P190 sont valides.')
