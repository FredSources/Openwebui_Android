"""Validation locale P182 : loader interne du proot Termux.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p182.py

Le `proot` embarqué est compilé avec PROOT_UNBUNDLE_LOADER : sans la
variable PROOT_LOADER il cherche `/data/data/com.termux/files/usr/libexec/
proot/loader`, qui appartient à une autre application. Le noyau renvoie
alors EACCES sur la traversée du chemin et proot affiche
`execve("/usr/bin/bash"): Permission denied` pour TOUS les ELF invités,
même après chmod et matérialisation du chargeur glibc du rootfs.
"""
import ast
import hashlib
import importlib.util
import os
import py_compile
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ / 'src'))
print('=== P182 — loader interne du proot Termux ===')

# 1. Couple proot/loader homologue, issu du même paquet termux-packages.
HASHES = {
    'proot': '3621937c1c5a98d0d39ca599af573a6bc15128690606d535e8b05da00cec4f41',
    'loader': '1da54355333cca3fb6ee10e3b82a24df24fb230c99241ce83809bf9e240609b5',
}
for dossier in ('minidebian', 'src-assets/minidebian'):
    for nom, attendu in HASHES.items():
        fichier = PROJ / dossier / nom
        assert fichier.is_file(), 'binaire absent : ' + str(fichier)
        digest = hashlib.sha256(fichier.read_bytes()).hexdigest()
        assert digest == attendu, (str(fichier), digest, attendu)
        assert os.access(fichier, os.X_OK), 'bit X absent : ' + str(fichier)
        if nom == 'loader':
            assert b'\x7fELF' + b'\x02\x01\x01' in fichier.read_bytes()[:16], (
                'loader doit être un ELF aarch64 64 bits')
print('OK  couple proot/loader 5.1.107.102 présent et exécutable (2 copies)')

proot = (PROJ / 'src-assets/minidebian/proot').read_bytes()
assert b'/data/data/com.termux/files/usr/libexec/proot/loader' in proot, (
    'le binaire doit bien être un build à loader non embarqué')
assert b'PROOT_LOADER' in proot
print('OK  build PROOT_UNBUNDLE_LOADER confirmé dans le binaire')

# 2. Le code pose PROOT_LOADER dans les deux chemins de démarrage.
am_source = PROJ / 'app/src/main/python/android_main.py'
code = am_source.read_text(encoding='utf-8')
assert code.count('os.environ["PROOT_LOADER"] = str(proot_loader)') == 2, (
    'PROOT_LOADER doit être posé au démarrage ET au service')
assert code.count('P182 chmod loader proot') == 2
assert 'P182 PROOT_LOADER=%s' in code
assert 'PROOT_LOADER=%s (fichier=%s X_OK=%s)' in code
print('OK  PROOT_LOADER posé dans les deux chemins et journalisé')

# 3. Le marqueur est réellement compilé dans le bytecode (piège des sources
#    intermédiaires Chaquopy périmées, cf. revue de code P182).
pyc = Path(tempfile.mkdtemp(prefix='p182-pyc-', dir='/tmp/opencode')) / 'android_main.pyc'
py_compile.compile(str(am_source), cfile=str(pyc), doraise=True)
bytecode = pyc.read_bytes()
for marqueur in (b'P182 PROOT_LOADER=', b'P182 loader proot absent'):
    assert marqueur in bytecode, 'marqueur absent du bytecode : ' + repr(marqueur)
print('OK  marqueurs P182 compilés dans android_main.pyc')

# 4. Les shells PTY/pipe utilisent sanitized_environ(), qui ne filtre que
#    OPEN_TERMINAL_* : PROOT_LOADER doit donc traverser le filtre.
env_source = (PROJ / 'src/open_terminal/env.py').read_text(encoding='utf-8')
assert 'not key.startswith("OPEN_TERMINAL_")' in env_source
os.environ['PROOT_LOADER'] = '/data/user/0/test/files/minidebian/loader'
os.environ['OPEN_TERMINAL_DO_NOT_KEEP'] = 'a'
spec = importlib.util.spec_from_file_location(
    'open_terminal_env_p182', PROJ / 'src/open_terminal/env.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
spawn_env = mod.sanitized_environ()
assert spawn_env['PROOT_LOADER'] == os.environ['PROOT_LOADER']
assert 'OPEN_TERMINAL_DO_NOT_KEEP' not in spawn_env
print('OK  PROOT_LOADER survit à sanitized_environ() des shells')

# 5. L'extraction Android remet le bit exécutable après mise à jour.
java = (PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java').read_text(
    encoding='utf-8')
assert java.count('new java.io.File(target, "loader")') == 2
assert java.count('chmodProot(chargeur)') == 2
print('OK  loader chmodé en 0700 dans les deux branches d\'extraction')

# 6. Garde-fous APK : asset + hash + marqueur bytecode.
apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('assets/minidebian/loader', 'P182 PROOT_LOADER=',
                 HASHES['loader']):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur
for noeud in ast.walk(ast.parse(apk)):
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, bytes):
        if noeud.value.startswith(b'P18'):
            noeud.value.decode('utf-8')
print('OK  garde-fous APK P182 présents et UTF-8 valides')

# 7. Aucun chemin Termux étranger ne doit rester dans la configuration.
for fichier in (am_source,
                PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java'):
    contenu = fichier.read_text(encoding='utf-8')
    assert 'libexec/proot/loader' not in contenu, (
        'un chemin Termux étranger est resté dans ' + str(fichier))
print('OK  aucun chemin loader Termux étranger dans la configuration')

print('=== P182 — TOUS LES TESTS PASSENT ===')
