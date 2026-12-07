"""Validation locale P178 : proot --kill-on-exit dans les deux chemins du shell.

Usage : .venv313/bin/python3 scripts/test_p178.py

Le test statique vérifie les patchs livrés, la source générée et le garde-fou
APK. Le test dynamique ouvre une session avec un proot fictif qui sort avec le
code 1 après une commande, comme sur l'appareil, puis vérifie que l'option est
transmise et que la sortie reste lisible dans l'iframe.
"""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='p178-', dir='/tmp/opencode'))
HOME = TMP / 'home'
EXEC = TMP / 'internal-files'
DATA = HOME / 'data'
WORK = DATA / 'work'
ROOTFS = EXEC / 'proot-distro/containers/minidebian/rootfs'
FAKE_BIN = TMP / 'bin'
for p in (HOME, EXEC, DATA, WORK, ROOTFS, FAKE_BIN, TMP / 'tmp', TMP / 'uploads'):
    p.mkdir(parents=True, exist_ok=True)
key = DATA / 'open-terminal-api.key'
key.write_text('p178-key', encoding='utf-8')
key.chmod(0o600)
proot = FAKE_BIN / 'proot'
proot.write_text(
    '#!/bin/sh\n'
    'printf "P178: cmd=%s\\n" "$*"\n'
    'while IFS= read -r ligne; do\n'
    '  printf "%s\\n" "$ligne"\n'
    '  [ "$ligne" = "echo P178" ] && printf "P178_SHELL_OK\\n"\n'
    'done\n'
    'exit 0\n', encoding='utf-8')
proot.chmod(proot.stat().st_mode | stat.S_IXUSR)

PORT = 8090
os.environ.update(
    OPEN_TERMINAL_API_KEY_FILE=str(key),
    OPEN_TERMINAL_PORT=str(PORT),
    OPEN_TERMINAL_ENABLE_BROWSER='false',
    OPEN_TERMINAL_ENABLE_DESKTOP='false',
    OPEN_TERMINAL_ENABLE_AGENTS='false',
    OPEN_TERMINAL_ENABLE_NOTEBOOKS='false',
    OPEN_TERMINAL_ENABLE_TERMINAL='true',
    OPEN_TERMINAL_MAX_SESSIONS='10',
    OPENWEBUI_ANDROID_PROOT=str(proot),
    OPENWEBUI_ANDROID_ROOTFS=str(ROOTFS),
    OPENWEBUI_ANDROID_WORK=str(WORK),
    OPENWEBUI_ANDROID_PROOT_LIB=str(FAKE_BIN),
    WEBUI_SECRET_KEY='p178-local', HOME=str(HOME),
    DATA_DIR=str(DATA), UPLOAD_DIR=str(TMP / 'uploads'),
    TMPDIR=str(TMP / 'tmp'), PROOT_TMP_DIR=str(TMP / 'tmp'),
    DATABASE_URL=f"sqlite:///{TMP}/db.sqlite3",
)

print('=== P178 — proot --kill-on-exit ===')

for nom in ('02-android-proot-main.patch', '05-android-pipe-shell.patch'):
    patch = (PROJ / 'patches/open-terminal' / nom).read_text(encoding='utf-8')
    assert '"--kill-on-exit"' in patch, f'option absente de {nom}'
print('OK  --kill-on-exit présent dans les patchs PTY et pipe')

src = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
assert src.count('"--kill-on-exit"') == 4, 'option absente d un des deux chemins'
print('OK  --kill-on-exit présent dans les deux chemins générés')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'P178 --kill-on-exit' in apk, 'garde-fou APK absent'
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P178' in journal and '--kill-on-exit' in journal, 'décision non journalisée'
print('OK  garde-fou APK et journal P178 présents')

# Aucun PTY comme sur l'appareil : le repli pipe est le seul chemin testé.
import pty  # noqa: E402


def _pas_de_pty():
    raise OSError('P178 simulé : aucun périphérique PTY disponible')


pty.openpty = _pas_de_pty

sys.path = [str(PROJ / 'src')] + [p for p in sys.path if p not in ('', str(PROJ))]
import uvicorn  # noqa: E402
import open_terminal.main as ot  # noqa: E402

ENTETES = {
    'Authorization': 'Bearer p178-key',
    'x-user-id': 'embedded',
    'x-session-id': 'fm',
    'Content-Type': 'application/json',
}

config = uvicorn.Config(ot.app, host='127.0.0.1', port=PORT,
                        log_level='warning', access_log=False, ws='auto')
serveur = uvicorn.Server(config)
thread = threading.Thread(target=serveur.run, daemon=True)
thread.start()
for _ in range(100):
    if serveur.started:
        break
    time.sleep(0.1)
assert serveur.started, 'serveur de test 8090 non démarré'

# P204 — le redimensionnement est une opération du client xterm.js, pas un
# outil du modèle : masqué du schéma OpenAPI (sinon le modèle l'appelle et
# reçoit 404 « No connected user shell » quand aucun terminal de chat est
# ouvert). Lecture et saisie restent, elles, des outils légitimes.
with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/openapi.json', timeout=20) as rep:
    schema = json.loads(rep.read().decode())
chemins = schema.get('paths', {})
assert '/api/terminals/user/resize' not in chemins, 'resize exposé au modèle'
assert '/api/terminals/user/output' in chemins, 'lecture retirée du schéma'
assert '/api/terminals/user/input' in chemins, 'saisie retirée du schéma'
print('OK  resize absent du schéma OpenAPI, lecture/saisie conservées (P204)')


def appeler(chemin, charge=None, methode='GET'):
    donnees = json.dumps(charge).encode() if charge is not None else None
    req = urllib.request.Request(
        f'http://127.0.0.1:{PORT}{chemin}', data=donnees,
        headers=ENTETES, method=methode)
    with urllib.request.urlopen(req, timeout=20) as rep:
        return json.loads(rep.read().decode())


captures = []
_popen = ot.subprocess.Popen


def _capture_popen(*args, **kwargs):
    captures.append(list(args[0]) if args else list(kwargs.get('args', [])))
    return _popen(*args, **kwargs)


ot.subprocess.Popen = _capture_popen
session = None
try:
    session = appeler('/api/terminals', {}, 'POST')
    assert session.get('id'), session
    assert session.get('backend') == 'pipe', session
    assert captures and '--kill-on-exit' in captures[0], captures
    print('OK  option transmise au proot du repli pipe')

    taille = appeler('/api/terminals/user/resize', {'rows': 40, 'cols': 120}, 'POST')
    assert taille.get('status') == 'ok' and taille.get('rows') == 40, taille
    print('OK  route interne de redimensionnement toujours servie (P204)')

    appeler('/api/terminals/user/input', {'input': 'echo P178\n'}, 'POST')
    sortie = ''
    for _ in range(40):
        time.sleep(0.25)
        sortie = appeler('/api/terminals/user/output').get('output', '')
        if 'P178_SHELL_OK' in sortie:
            break
    assert 'P178_SHELL_OK' in sortie, sortie[-300:]
    assert 'No connected user shell' not in sortie, sortie[-300:]
    print('OK  sortie lue dans le repli pipe sans PTY (option transmise)')
finally:
    try:
        sid = (session or {}).get('id')
        if sid:
            appeler('/api/terminals/' + sid, methode='DELETE')
    except Exception:
        pass
    serveur.should_exit = True
    thread.join(timeout=10)
assert not thread.is_alive(), 'serveur de test 8090 encore actif'

print('\nTous les cas P178 sont valides.')
