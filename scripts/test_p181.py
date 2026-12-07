"""Validation locale P181 : chargeur réel et diagnostic depuis le conteneur.

Usage : .venv313/bin/python3 scripts/test_p181.py

Le rootfs Debian est « usrmerge » : /lib -> usr/lib et les deux entrées
ld-linux-aarch64.so.1 sont des liens. Sur l'appareil, proot n'a pas résolu
ce double lien et le noyau a renvoyé EACCES sur l'execve de bash alors que
le fichier cible était bien en 0755. P181 remplace ces liens par des copies
exécutables et journalise l'état vu depuis le conteneur.
"""
import importlib.util
import os
import shutil
import tarfile
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P181 — chargeur réel et diagnostic invité ===')

am_source = PROJ / 'app/src/main/python/android_main.py'
spec = importlib.util.spec_from_file_location('android_main_p181', am_source)
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

code = am_source.read_text(encoding='utf-8')
for element in ('def _materialiser_chargeurs(', 'def _diagnose_invite(',
                'P181 /lib/ld=%s', 'P181 chargeur réel installé dans le rootfs',
                'P181 diagnostic invité : %s — %s'):
    assert element in code, 'élément P181 absent : ' + element
print('OK  code P181 présent dans android_main.py')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('P181 chargeur r\\xc3\\xa9el',
                 'P181 diagnostic invit\\xc3\\xa9'):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur

# Régression CI 46353100479 : un marqueur encodé en Latin-1 (\xe9) faisait
# échouer .decode() dans check_apk.py au lieu de signaler un marqueur absent.
import ast  # noqa: E402
import py_compile  # noqa: E402
for noeud in ast.walk(ast.parse(apk)):
    if (isinstance(noeud, ast.Constant) and isinstance(noeud.value, bytes)
            and noeud.value.startswith(b'P18')):
        noeud.value.decode('utf-8')
pyc = Path(tempfile.mkdtemp(prefix='p181-pyc-', dir='/tmp/opencode')) / 'android_main.pyc'
py_compile.compile(str(am_source), cfile=str(pyc), doraise=True)
bytecode = pyc.read_bytes()
for marqueur in (b'P181 chargeur r\xc3\xa9el install\xc3\xa9 dans le rootfs',
                 b'P181 diagnostic invit\xc3\xa9'):
    assert marqueur in bytecode, 'marqueur absent du bytecode : ' + repr(marqueur)
print('OK  marqueurs P181 UTF-8 valides et présents dans le bytecode')

journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P181' in journal and 'PT_INTERP' in journal
print('OK  garde-fou APK et journal P181 présents')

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

base = Path(tempfile.mkdtemp(prefix='p181-', dir='/tmp/opencode'))
exec_home = base / 'files'
mini = exec_home / 'minidebian'
mini.mkdir(parents=True)
(exec_home / 'tmp').mkdir(parents=True)
rootfs = exec_home / 'proot-distro/containers/minidebian/rootfs'
rootfs.mkdir(parents=True)
for nom in ('proot', 'libandroid-shmem.so', 'libtalloc.so.2'):
    (mini / nom).symlink_to(PROJ / 'minidebian' / nom)

with tarfile.open(PROJ / 'minidebian/rootfs.tar.xz', 'r:xz') as tar:
    tar.extractall(rootfs, filter='tar')

liens = (rootfs / 'lib/ld-linux-aarch64.so.1',
         rootfs / 'usr/lib/ld-linux-aarch64.so.1')
assert all(p.is_symlink() for p in liens), 'liens usrmerge absents du rootfs'
etat = am._diagnose_rootfs(exec_home)
assert etat['lien_ld'].startswith('lien->'), etat
print('OK  double lien usrmerge détecté par le diagnostic')

modifies = am._materialiser_chargeurs(rootfs)
# /lib -> usr/lib : les deux chemins désignent le même lien, une seule
# matérialisation suffit.
assert len(modifies) == 1, modifies
for p in liens:
    assert p.is_file() and not p.is_symlink()
    assert oct(p.stat().st_mode & 0o777) == '0o755'
    with open(p, 'rb') as flux:
        assert flux.read(4) == b'\x7fELF'
etat = am._diagnose_rootfs(exec_home)
assert etat['lien_ld'] == 'fichier', etat
print('OK  lien du chargeur remplacé par un vrai ELF exécutable (0755)')

assert am._materialiser_chargeurs(rootfs) == [], 'matérialisation non idempotente'
print('OK  matérialisation idempotente')

os.environ['OPENWEBUI_ANDROID_SHELL'] = '/usr/bin/bash'
assert am._probe_rootfs_shell(exec_home) is True
print('OK  pré-vol proot réussi après matérialisation du chargeur')

invite = am._diagnose_invite(exec_home)
assert isinstance(invite, str) and invite, invite
assert 'chargeur direct:' in invite, invite
print('OK  diagnostic depuis le conteneur disponible : %s' % invite[:120])

shutil.rmtree(base, ignore_errors=True)
print('\nTous les cas P181 sont valides.')
