"""Validation locale P179 : rootfs glibc vérifié, shell Debian et tmp interne.

Usage : .venv313/bin/python3 scripts/test_p179.py

Contrôles sans appareil : archive/rootfs, lien usrmerge, environnement proot
interne, marqueurs APK et journal. Le test dynamique du shell est couvert par
scripts/test_p178.py, qui vérifie l'option --kill-on-exit transmise à proot.
"""
import hashlib
import json
import tarfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P179 — rootfs glibc et temporaire proot interne ===')

man = json.loads((PROJ / 'minidebian/manifest.json').read_text(encoding='utf-8'))
archive = PROJ / 'minidebian/rootfs.tar.xz'
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
assert digest == man['sha256'], 'sha256 rootfs ≠ manifeste'
assert archive.stat().st_size == man['taille_octets'], 'taille rootfs ≠ manifeste'
print('OK  archive rootfs conforme au manifeste (sha256 et taille)')

with tarfile.open(archive, 'r:xz') as tar:
    membres = {m.name: m for m in tar.getmembers()}
lien = membres.get('./bin')
bash = membres.get('./usr/bin/bash')
git = membres.get('./usr/bin/git')
assert lien is not None and lien.issym() and lien.linkname == 'usr/bin', \
    'lien usrmerge /bin -> usr/bin absent du rootfs'
assert bash is not None and bash.isfile() and bash.mode & 0o111, \
    '/usr/bin/bash absent ou non exécutable dans le rootfs'
assert git is not None and git.isfile(), '/usr/bin/git absent du rootfs'
assert membres.get('./bin/bash') is None, 'le rootfs ne doit pas dupliquer /bin/bash'
print('OK  rootfs Debian glibc : /bin -> usr/bin, /usr/bin/bash exécutable, git présent')

# Reproduction du bogue observé : `filter="data"` levait AbsoluteLinkError sur
# /etc/alternatives/* et abandonnait l'extraction ; `filter="tar"` doit réussir.
import shutil  # noqa: E402
import tempfile  # noqa: E402

dest = Path(tempfile.mkdtemp(prefix='p179-extract-', dir='/tmp/opencode')) / 'rootfs'
dest.mkdir(parents=True)
with tarfile.open(archive, 'r:xz') as tar:
    try:
        tar.extractall(dest, filter='data')
    except tarfile.AbsoluteLinkError:
        pass
    else:
        raise AssertionError('data filter aurait dû refuser les liens absolus')
shutil.rmtree(dest)
dest.mkdir(parents=True)
with tarfile.open(archive, 'r:xz') as tar:
    tar.extractall(dest, filter='tar')
assert (dest / 'bin/bash').is_file() and (dest / 'usr/bin/bash').is_file()
print('OK  extraction filter="tar" : /bin/bash résolu malgré /etc/alternatives/*')

am = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'proot_tmp = exec_home / "tmp"' in am, 'PROOT_TMP_DIR encore sous Android/data'
assert 'os.environ["PROOT_TMP_DIR"] = str(proot_tmp)' in am
assert 'def _diagnose_rootfs(' in am
assert 'tar.extractall(rootfs, filter="tar")' in am, \
    'AbsoluteLinkError laisserait le rootfs vide'
assert 'OPENWEBUI_ANDROID_SHELL' in am
assert 'shell = "/usr/bin/bash" if etat_shell["usr_bin_bash"] else "/bin/bash"' in am
print('OK  PROOT_TMP_DIR interne, diagnostic rootfs et shell Debian réel')

for nom in ('02-android-proot-main.patch', '05-android-pipe-shell.patch'):
    patch = (PROJ / 'patches/open-terminal' / nom).read_text(encoding='utf-8')
    assert 'OPENWEBUI_ANDROID_SHELL' in patch, f'shell Debian absent de {nom}'
src = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
assert src.count('os.environ.get("OPENWEBUI_ANDROID_SHELL", "/bin/bash")') == 2
print('OK  les deux chemins PTY/pipe utilisent le shell du rootfs')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('P179 PROOT_TMP_DIR', 'P179 diagnostic rootfs',
                 'P179 extraction rootfs filter=tar',
                 'P179 shell Debian retenu'):
    assert marqueur in apk, f'garde-fou APK absent : {marqueur}'
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P179' in journal and 'usrmerge' in journal, 'décision P179 non journalisée'
print('OK  garde-fous APK et journal P179 présents')

java = (PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java').read_text(encoding='utf-8')
assert 'getFilesDir().getAbsolutePath()' in java, 'exec_dir interne non transmis'
print('OK  MainActivity transmet bien getFilesDir() comme volume exécutable')

print('\nTous les cas P179 sont valides.')
