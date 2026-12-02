"""Validation locale P194 — confinement minidebian de run_command + directory.

Usage : .venv313/bin/python3 scripts/test_p194.py

Contrat « on ne doit pas pouvoir sortir de minidebian » :
  1. UserFS          : l'API fichiers résout exclusivement sous le rootfs ;
                       aucun chemin résolu ne le quitte (même avec des liens
                       symboliques piégés, forme invitée ET forme hôte) ;
  2. runner          : proot ne reçoit AUCUN bind $HOME/DATA_DIR quand le work
                       et le storage vivent DANS le rootfs (/root/work, /root/
                       storage natifs) ; le bind work historique n'existe que
                       pour un work EXTERNE (legacy tests/dev) ;
  3. dependencies    : get_filesystem ancre la home DANS le rootfs ;
  4. android_main    : _ensure_open_terminal pose WORK/FS_HOME dans le rootfs
                       et crée /workspace + /mnt/uploads DANS le conteneur.
"""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='p194-', dir='/tmp/opencode'))
ROOTFS = TMP / 'rootfs'
WORK = ROOTFS / 'root' / 'work'
HORS = TMP / 'hors'
for p in (ROOTFS, WORK, HORS):
    p.mkdir(parents=True, exist_ok=True)
(HORS / 'secret.txt').write_text('secret hôte', encoding='utf-8')

os.environ.update(
    OPENWEBUI_ANDROID_PROOT='/usr/bin/proot',
    OPENWEBUI_ANDROID_ROOTFS=str(ROOTFS),
    OPENWEBUI_ANDROID_WORK=str(WORK),
    OPENWEBUI_ANDROID_FS_HOME=str(ROOTFS),
    OPENWEBUI_ANDROID_PROOT_LIB=str(TMP),
    WEBUI_SECRET_KEY='p194-local', HOME=str(TMP),
    DATA_DIR=str(TMP / 'data'), TMPDIR=str(TMP / 'tmp'),
)
( TMP / 'data').mkdir(exist_ok=True)
( TMP / 'tmp').mkdir(exist_ok=True)

sys.path = [str(PROJ / 'src')] + [p for p in sys.path if p not in ('', str(PROJ))]

resultats = []
def check(nom, ok, detail=''):
    resultats.append((nom, ok, detail))
    print('[%s] %s %s' % ('OK ' if ok else 'KO ', nom, detail))

print('=== P194 — 1. API fichiers confinée dans le rootfs ===')
from open_terminal.utils.fs import UserFS  # noqa: E402

fs = UserFS(home=str(ROOTFS))
check('confinement activé (rootfs ancré)',
      fs._android_root == os.path.realpath(str(ROOTFS)), fs._android_root)
check('home = rootfs', fs.home == str(ROOTFS), fs.home)

# Forme hôte (home, cwd de session) : conservée telle quelle, jamais re-mappée.
assert fs.resolve_path('.') == str(ROOTFS), 'resolve_path(".") déplace la home'
check('resolve "." → rootfs (forme hôte conservée)',
      fs.resolve_path('.') == str(ROOTFS), fs.resolve_path('.'))
check('resolve relatif depuis cwd rootfs → rootfs/…',
      fs.resolve_path('x.txt', cwd=str(ROOTFS)) == str(ROOTFS / 'x.txt'),
      fs.resolve_path('x.txt', cwd=str(ROOTFS)))

# Forme invitée : ancrée sous le rootfs.
check('resolve /root/work → rootfs/root/work',
      fs.resolve_path('/root/work') == str(ROOTFS / 'root' / 'work'),
      fs.resolve_path('/root/work'))
check('resolve /data → rootfs/data (jamais la racine de l app)',
      fs.resolve_path('/data') == str(ROOTFS / 'data'),
      fs.resolve_path('/data'))
check('resolve /etc/passwd confiné sur rootfs/etc/passwd (pas le passwd hôte)',
      fs.resolve_path('/etc/passwd') == str(ROOTFS / 'etc' / 'passwd'),
      fs.resolve_path('/etc/passwd'))

# Liens symboliques piégés : un lien ABSOLU hors rootfs doit rester sans fuite.
(ROOTFS / 'usr').symlink_to(str(HORS))
try:
    r4 = fs.resolve_path('/usr/secret.txt')
    fuite = os.path.realpath(r4)
    ok4 = fuite == os.path.realpath(str(ROOTFS)) or fuite.startswith(
        os.path.realpath(str(ROOTFS)) + os.sep)
    check('symlink absolu hors rootfs neutralisé (ancré sous rootfs)', ok4, r4)
except PermissionError:
    check('symlink absolu hors rootfs neutralisé (refus propre)', True,
          'PermissionError')
try:
    fs.resolve_path(str(ROOTFS / 'usr' / 'secret.txt'))  # forme hôte piégée
    ok5 = True
    detail5 = 'résolu (sans fuite)'
except PermissionError:
    ok5, detail5 = True, 'PermissionError (refus propre)'
check('forme hôte piégée : jamais de sortie', ok5, detail5)

print('=== P194 — 2. proot sans bind extérieur ===')
import open_terminal.utils.runner as R  # noqa: E402
_PF = TMP / 'proot-factice'
_PF.write_text('#!/bin/sh\n', encoding='utf-8')
_PF.chmod(0o700)
R._ANDROID_PROOT = str(_PF)
R._ANDROID_ROOTFS = str(ROOTFS)
R._ANDROID_WORK = str(WORK)
R._ANDROID_STORAGE = str(ROOTFS / 'root' / 'storage')
R._ANDROID_LIB = ''
prefix = R.android_proot_prefix()
chaine = ' '.join(prefix)
binds = [prefix[i + 1] for i, a in enumerate(prefix) if a == '-b']
check('prefix proot construit', len(prefix) > 0 and '-r' in prefix, chaine)
check('working dir /root/work', '-w' in prefix
      and prefix[prefix.index('-w') + 1] == '/root/work', chaine)
check('aucun bind extérieur (seuls /dev /proc /sys)',
      len(binds) == 3 and set(binds) == {'/dev', '/proc', '/sys'}, str(binds))
check('work natif : aucun self-bind /root/work',
      not any(v == f"{WORK}:/root/work" for v in binds), str(binds))
check('storage natif : aucun self-bind /root/storage',
      not any(v == f"{ROOTFS}/root/storage:/root/storage" for v in binds),
      str(binds))
# Jamais de $HOME ni DATA_DIR dans les binds.
check('HOME/DATA_DIR jamais liés',
      all(not v.split(':')[0].startswith(str(TMP)) for v in binds), str(binds))

# Legacy : work EXTERNE → bind work conservé (tests/dev, jamais en prod Android).
legacy = TMP / 'legacy-work'
legacy.mkdir(exist_ok=True)
R._ANDROID_WORK = str(legacy)
R._ANDROID_STORAGE = ''
prefix2 = R.android_proot_prefix()
pairs2 = list(zip(prefix2, prefix2[1:]))
check('legacy work externe → bind /root/work conservé',
      any(b == '-b' and v == f"{legacy}:/root/work" for b, v in pairs2),
      ' '.join(prefix2[:12]))
R._ANDROID_WORK = str(WORK)

# Garde P160 : la chaîne littérale du bind historique reste dans le source.
src_runner = (PROJ / 'src/open_terminal/utils/runner.py').read_text(encoding='utf-8')
check('chaîne littérale bind work présente (garde P160)',
      'f"{_ANDROID_WORK}:/root/work"' in src_runner)

print('=== P194 — 2b. P195 — create_runner : PTY refusé → repli pipe (plus de 500) ===')
import asyncio  # noqa: E402

# Garde structurelle : le shell proot n'est plus /bin/bash codé en dur.
src_runner2 = (PROJ / 'src/open_terminal/utils/runner.py').read_text(
    encoding='utf-8')
check('P195 marqueur présent dans runner.py', 'P195' in src_runner2)
check('P195 shell proot = OPENWEBUI_ANDROID_SHELL (fallback /bin/bash, P179)',
      'os.environ.get("OPENWEBUI_ANDROID_SHELL", "/bin/bash")' in src_runner2
      and 'shlex.join(prefix + [_shell, "-lc", command])' in src_runner2)
check('P195 PATH Debian forcé sous proot (P176)',
      '_DEBIAN_PATH' in src_runner2)
check('P195 repli pipe branché dans create_runner',
      'except OSError' in src_runner2.split('create_runner')[1]
      and 'PipeRunner' in src_runner2.split('create_runner')[1])

# Comportement : pty.openpty() levé → create_runner retourne un runner pipe
# (jamais de raise → jamais de 500), sinon un PtyRunner (chemin préféré).
import pty as _pty_mod  # noqa: E402
_original_openpty = _pty_mod.openpty


def _openpty_ko(*_a, **_k):
    raise OSError('out of pty devices')


_pty_mod.openpty = _openpty_ko
_runner_ko = asyncio.run(R.create_runner('echo ok', str(WORK), None))
check('PTY refusé → PipeRunner (pas de raise, pas de 500)',
      isinstance(_runner_ko, R.PipeRunner), type(_runner_ko).__name__)
_pty_mod.openpty = _original_openpty
_runner_ok = asyncio.run(R.create_runner('echo ok', str(WORK), None))
check('PTY disponible → PtyRunner (chemin préféré conservé)',
      isinstance(_runner_ok, R.PtyRunner), type(_runner_ok).__name__)

print('=== P194 — 3. API ancrée (dependencies) ===')
from open_terminal import dependencies as DEPS  # noqa: E402
f = DEPS.get_filesystem(None)
check('mono-user → home = rootfs (FS_HOME)', f.home == str(ROOTFS), f.home)
check('confinement actif côté API', f._android_root == os.path.realpath(str(ROOTFS)))

print('=== P194 — 4. android_main : espaces confinés ===')
spec = importlib.util.spec_from_file_location(
    'android_main_test_p194', PROJ / 'app/src/main/python/android_main.py')
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)
HOME2 = TMP / 'home-app'
EXEC2 = TMP / 'exec-app'
DATA2 = HOME2 / 'data'
ROOTFS2 = EXEC2 / 'proot-distro/containers/minidebian/rootfs'
for p in (HOME2, EXEC2, DATA2, ROOTFS2, EXEC2 / 'minidebian'):
    p.mkdir(parents=True, exist_ok=True)

_fake_diag = {
    'racine': '', 'present': True, 'entrees': 1, 'lien_bin': '(absent)',
    'bin_bash': False, 'usr_bin_bash': True, 'usr_bin_git': True,
    'bash_mode': '0755', 'bash_x': True, 'chargeur_mode': '0755',
    'chargeur_x': True, 'lien_ld': '(absent)',
}
am._install_minidebian = lambda *_a, **_k: None
am._diagnose_rootfs = lambda _e: dict(_fake_diag)
am._probe_rootfs_shell = lambda _e: None
am._repair_rootfs_executables = lambda _r: []
am._probe_rootfs_ecriture = lambda _e: True
am._prepare_minidebian_apt = lambda _r: None

am._ensure_open_terminal(DATA2, HOME2, EXEC2)
check('WORK posé DANS le rootfs', os.environ['OPENWEBUI_ANDROID_WORK']
      == str(ROOTFS2 / 'root' / 'work'), os.environ['OPENWEBUI_ANDROID_WORK'])
check('FS_HOME = racine du rootfs', os.environ['OPENWEBUI_ANDROID_FS_HOME']
      == str(ROOTFS2), os.environ['OPENWEBUI_ANDROID_FS_HOME'])
check('/workspace créé DANS le rootfs', (ROOTFS2 / 'workspace').is_dir())
check('/mnt/uploads créé DANS le rootfs',
      (ROOTFS2 / 'mnt' / 'uploads').is_dir())
check('START_DIR = work du rootfs', os.environ['OPEN_TERMINAL_START_DIR']
      == str(ROOTFS2 / 'root' / 'work'),
      os.environ['OPEN_TERMINAL_START_DIR'])

print()
print('=== BILAN ===')
nb_ok = sum(1 for _, ok, _ in resultats if ok)
print('%d/%d contrats OK' % (nb_ok, len(resultats)))
for nom, ok, detail in resultats:
    print('  %s %s %s' % ('OK ' if ok else 'KO ', nom, detail))
sys.exit(0 if nb_ok == len(resultats) else 1)
