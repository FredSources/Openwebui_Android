"""Validation locale P183-P186 : shells, PATH rootfs, touches et barre Termux.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p183.py

Vérifie :
- P183 : dix sessions shell au lieu d'une, y compris dans le bytecode APK ;
- P184 : le PATH Debian REMPLACE le PATH bionic dans les deux chemins proot ;
- P185 : plus d'echo manuel du tube, filtrage des avertissements bash -i,
  réutilisation d'une session sans rejouer la sortie, route de fermeture ;
- P186 : barre de touches façon Termux, boutons Ouvrir/Réouvrir/Fermer,
  suppression d'Effacer et ascenseur visible.
"""
import ast
import pathlib
import py_compile
import sys
import tempfile

PROJ = pathlib.Path(__file__).resolve().parents[1]
print('=== P183-P186 — shells, PATH et barre de touches ===')

# 1. P183 — dix sessions, pas une.
am = PROJ / 'app/src/main/python/android_main.py'
code = am.read_text(encoding='utf-8')
assert 'os.environ["OPEN_TERMINAL_MAX_SESSIONS"] = "10"' in code, (
    'la limite doit être dix shells')
assert 'OPEN_TERMINAL_MAX_SESSIONS"] = "1"' not in code, 'ancienne limite d un shell'
pyc = pathlib.Path(tempfile.mkdtemp(prefix='p183-', dir='/tmp/opencode')) / 'android_main.pyc'
py_compile.compile(str(am), cfile=str(pyc), doraise=True)
bytecode = pyc.read_bytes()
assert b'OPEN_TERMINAL_MAX_SESSIONS' in bytecode
print('OK  P183 : limite de 10 shells dans la source et le bytecode')

# 2. P184 — le PATH Debian est imposé sous proot dans les deux chemins.
for nom in ('02-android-proot-main.patch', '05-android-pipe-shell.patch'):
    txt = (PROJ / 'patches/open-terminal' / nom).read_text(encoding='utf-8')
    assert 'if os.environ.get("OPENWEBUI_ANDROID_PROOT"):' in txt, nom
    assert 'spawn_env["PATH"] = _chemin_debian' in txt, nom
    assert '/usr/local/sbin:/usr/local/bin:/usr/sbin:' in txt, nom
    assert '/usr/bin:/sbin:/bin' in txt, nom
    assert 'P176 PATH Debian' in txt, nom
main = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
assert main.count('if os.environ.get("OPENWEBUI_ANDROID_PROOT"):') == 2, (
    'PATH forcé attendu dans le chemin PTY et le repli tube')
assert main.count('spawn_env["PATH"] = _chemin_debian') == 2
assert main.count('spawn_env.setdefault(\n            "PATH",') == 0
otpyc = pathlib.Path(tempfile.mkdtemp(prefix='p184-', dir='/tmp/opencode')) / 'main.pyc'
py_compile.compile(str(PROJ / 'src/open_terminal/main.py'), cfile=str(otpyc), doraise=True)
otbyte = otpyc.read_bytes()
assert b'P176 PATH Debian (P184 forc' in otbyte, 'marqueur P184 absent du bytecode'
print('OK  P184 : PATH Debian standard forcé sous proot, PTY et tube')

# 3. P185 — un seul echo, bruit bash filtré, fermeture possible.
assert 'session["output"].extend(data)' in main  # lecteur de sortie conservé
assert 'manual echo' not in main.lower()
# L'ancien echo du tube n'est plus qu'un commentaire explicatif.
assert main.count('session["output"].extend(data)\n                session["output_offset"]') == 1
assert 'cannot set terminal process group' in main
assert 'no job control in this shell' in main
assert main.index('if not data:\n                    break') < main.index(
    'if session["backend"] == "pipe" and b"bash: " in data'), (
    'le filtrage doit être APRÈS le test d EOF')
fm = (PROJ / 'src/open_webui/android_fm.py').read_text(encoding='utf-8')
assert 'P164 : Shell root isol' in fm, (
    'marqueur bytecode P164 exigé par check_apk.py : ne pas remplacer la docstring')
assert "@app.post('/fm/ot/close')" in fm
assert 'fitAddon.fit();' in fm, (
    'marqueur bytecode FitAddon.fit() exigé par check_apk.py : '
    'ne pas renommer la variable en fit')
assert "'/api/terminals/' + sid" in fm
assert "'DELETE'" in fm
assert "'reuse': True" in fm and "'reuse': False" in fm
assert "if(r.reuse===false){off=0;}" in fm, 'rechargement sans relecture du tampon'
assert "else{otCall(\"/fm/ot/output\"" in fm, 'alignement de off sur la session réutilisée'
print('OK  P185 : echo unique, bruit filtré, off aligné, fermeture disponible')

# 4. P186 — barre de touches, boutons et ascenseur.
assert 'id="otkeys"' in fm
for clef in ('ESC', 'CTRL', 'ALT', 'TAB', 'UP', 'DOWN', 'LEFT', 'RIGHT',
             'HOME', 'END', 'PGUP', 'PGDN', 'DEL', 'BS', 'PIPE', 'TILDE'):
    assert f'data-k="{clef}"' in fm, 'touche absente : ' + clef
assert 'x1b[A' in fm and 'x1b[B' in fm and 'x1b[C' in fm and 'x1b[D' in fm
assert 'String.fromCharCode(d.charCodeAt(0)&31)' in fm, 'Ctrl+X manquant'
assert 'id="ot-open"' in fm and 'id="ot-close"' in fm
assert 'ouverte?"Réouvrir":"Ouvrir"' in fm
assert 'onclick="otClear()"' not in fm, 'le bouton Effacer doit avoir disparu'
assert '.xterm-viewport{overflow-y:auto !important' in fm, 'ascenseur absent'
assert 'touch-action:manipulation' in fm, 'doubles touches possibles'
assert 'window.visualViewport' in fm, 'clavier Android non pris en compte'
print('OK  P186 : barre Termux, Ouvrir/Réouvrir/Fermer, ascenseur, anti-double-tap')

# 5. Garde-fou APK : les marqueurs doivent être compilés dans l'APK livrée.
apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'P184 forc\\xc3\\xa9 sous proot' in apk
assert 'marqueur P184 absent' in apk
for noeud in ast.walk(ast.parse(apk)):
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, bytes):
        if noeud.value.startswith(b'P18'):
            noeud.value.decode('utf-8')
print('OK  garde-fou APK P184 présent et UTF-8 valide')

print('=== P183-P186 — TOUS LES TESTS PASSENT ===')
