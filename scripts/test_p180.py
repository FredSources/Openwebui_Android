"""Validation locale P180 : chargeur glibc exécutable dans le rootfs.

Usage : .venv313/bin/python3 scripts/test_p180.py

Reproduit l'erreur appareil `execve("/usr/bin/bash"): Permission denied` en
retirant le bit exécutable du chargeur glibc, puis vérifie que la réparation
automatique et le pré-vol proot rétablissent un shell Debian fonctionnel.
"""
import importlib.util
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P180 — chargeur glibc exécutable et pré-vol du shell ===')

am_source = PROJ / 'app/src/main/python/android_main.py'
spec = importlib.util.spec_from_file_location('android_main_p180', am_source)
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

code = am_source.read_text(encoding='utf-8')
assert 'def _repair_rootfs_executables(' in code
assert 'def _probe_rootfs_shell(' in code
assert 'chargeur_x' in code and 'ld-linux-aarch64.so.1' in code
assert '"P180 preflight bash Debian' in code
assert '"P180 chmod loader et ELF du rootfs' in code
print('OK  diagnostic, réparation et pré-vol P180 présents dans android_main.py')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('P180 preflight bash Debian',
                 'P180 chmod loader et ELF du rootfs'):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P180' in journal and 'ld-linux-aarch64.so.1' in journal
print('OK  garde-fou APK et journal P180 présents')

# Environnement isolé : getFilesDir() simulé, avec proot et ses libs bionic.
# P203 : le proot embarqué est un binaire Android (arm64). La CI (x86_64) ne
# peut pas l'exécuter — la partie dynamique ci-dessous n'est jouée que sur une
# machine cible ; les contrôles statiques ci-dessus le sont partout.
import subprocess  # noqa: E402
try:
    subprocess.run([str(PROJ / 'minidebian' / 'proot'), '--help'],
                   capture_output=True, timeout=20)
except OSError as _e:
    print('IGNORÉ : proot arm64 non exécutable ici (%s) — partie dynamique non jouée'
          % (_e.strerror or _e))
    raise SystemExit(0)

base = Path(tempfile.mkdtemp(prefix='p180-', dir='/tmp/opencode'))
exec_home = base / 'files'
mini = exec_home / 'minidebian'
mini.mkdir(parents=True)
rootfs = exec_home / 'proot-distro/containers/minidebian/rootfs'
rootfs.mkdir(parents=True)
(exec_home / 'tmp').mkdir(parents=True)
for nom in ('proot', 'libandroid-shmem.so', 'libtalloc.so.2'):
    (mini / nom).symlink_to(PROJ / 'minidebian' / nom)

with tarfile.open(PROJ / 'minidebian/rootfs.tar.xz', 'r:xz') as tar:
    tar.extractall(rootfs, filter='tar')
chargeur = rootfs / 'usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1'
assert chargeur.is_file() and os.access(chargeur, os.X_OK)
print('OK  rootfs extrait avec un chargeur glibc exécutable')

# Reproduction exacte du journal appareil.
os.chmod(chargeur, 0o644)
assert not os.access(chargeur, os.X_OK)
os.environ['OPENWEBUI_ANDROID_SHELL'] = '/usr/bin/bash'
argv = [str(mini / 'proot'), '--kill-on-exit', '-0', '-r', str(rootfs),
        '-b', '/dev', '-b', '/proc', '-b', '/sys', '-w', '/root/work',
        '/usr/bin/bash', '-c', 'echo P180_PREFLIGHT_OK']
environ = os.environ.copy()
environ['PATH'] = '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
environ['LD_LIBRARY_PATH'] = str(mini)
environ['PROOT_TMP_DIR'] = str(exec_home / 'tmp')
avant = subprocess.run(argv, env=environ, capture_output=True, text=True,
                       timeout=30)
assert avant.returncode == 1, avant
assert 'execve("/usr/bin/bash"): Permission denied' in avant.stderr, avant.stderr
print('OK  erreur appareil reproduite : execve("/usr/bin/bash") EACCES')

# Le pré-vol doit réparer le chargeur puis relancer proot avec succès.
assert am._probe_rootfs_shell(exec_home) is True
assert os.access(chargeur, os.X_OK), oct(chargeur.stat().st_mode & 0o777)
etat = am._diagnose_rootfs(exec_home)
assert etat['chargeur_x'] is True and etat['bash_x'] is True, etat
print('OK  pré-vol réussi après chmod du chargeur (diagnostic X=True)')

# Un second appel ne doit rien réparer : l'opération est idempotente.
corriges = am._repair_rootfs_executables(rootfs)
assert corriges == [], corriges
print('OK  réparation idempotente')

shutil.rmtree(base, ignore_errors=True)
print('\nTous les cas P180 sont valides.')
