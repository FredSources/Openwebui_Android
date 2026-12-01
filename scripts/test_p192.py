"""Validation locale P192 : websocket du terminal sur session backend `pipe`.

Usage : .venv313/bin/python3 scripts/test_p192.py

Sur l'appareil, `pty.openpty()` échoue (« out of pty devices ») : toute session
passe en backend `pipe`. Le terminal natif du chat (XTerminal) et le shell /fm
s'attachent alors au websocket `/api/terminals/{session_id}`. Ce websocket ne
gérait que `pty` et `winpty` : le backend `pipe` retombait dans la branche
winpty, lisait `session["pty_process"]` → KeyError immédiat à la connexion →
« Terminal is not connected » / « ne peut pas ouvrir de terminal ».

Ce test simule l'appareil (pty.openpty() en échec), ouvre une session en
backend `pipe`, s'y attache par websocket avec l'authentification par premier
message, envoie un resize puis une frappe, et vérifie que la sortie de la
commande arrive bien — c'est-à-dire que la connexion n'est plus tuée par le
KeyError de la branche winpty.
"""
import asyncio
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

# --- Gardes structurelles (le test fonctionnel ne suffit pas à prouver que
# --- la branche pipe du websocket est compilée dans l'APK livré). ---
print('=== P192 — websocket du terminal sur session backend pipe ===')
_main = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
# La branche pipe doit être distincte du cas winpty : winpty lit
# session["pty_process"], ce qui ferait KeyError sur une session pipe.
_idx_pipe = _main.find('elif backend == "pipe":')
assert _idx_pipe != -1, 'main.py : branche pipe du websocket absente'
assert 'session["pty_process"]' not in _main[_idx_pipe:_idx_pipe + 400], (
    'main.py : la branche pipe lit encore pty_process (KeyError winpty P192)')
assert 'P192 resize websocket ignoré' in _main, \
    'main.py : marqueur de log P192 absent'
print('OK  main.py : branche pipe du websocket présente, sans pty_process')

# 2. Garde-fou APK : vérifie le bytecode open_terminal/main.pyc à la livraison.
_apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'P192 resize websocket ignor' in _apk, \
    'check_apk.py : garde-fou P192 absent'
print('OK  check_apk.py : garde-fou P192 présent')

TMP = Path(tempfile.mkdtemp(prefix='p192-', dir='/tmp/opencode'))
ROOTFS = TMP / 'rootfs'
WORK = TMP / 'work'
WORK.mkdir(parents=True, exist_ok=True)

ROOTFS.mkdir(parents=True, exist_ok=True)
with tarfile.open(PROJ / 'minidebian/rootfs.tar.xz', 'r:xz') as _tar:
    _tar.extractall(ROOTFS, filter='tar')
assert (ROOTFS / 'usr/bin/bash').is_file(), 'rootfs de test incomplet'
sys.path = [str(PROJ / 'src')] + [p for p in sys.path if p not in ('', str(PROJ))]

# Simulateur : aucun /dev/ptmx utilisable, exactement comme sur l'appareil.
import pty  # noqa: E402


def _pas_de_pty():
    raise OSError('P192 simulé : aucun périphérique PTY disponible')


pty.openpty = _pas_de_pty

PORT = 8893
KEY = 'p192-key'
key = TMP / 'open-terminal-api.key'
key.write_text(KEY, encoding='utf-8')
key.chmod(0o600)
os.environ.update(
    OPEN_TERMINAL_API_KEY_FILE=str(key),
    OPEN_TERMINAL_PORT=str(PORT),
    OPEN_TERMINAL_ENABLE_BROWSER='false',
    OPEN_TERMINAL_ENABLE_DESKTOP='false',
    OPEN_TERMINAL_ENABLE_AGENTS='false',
    OPEN_TERMINAL_ENABLE_NOTEBOOKS='false',
    OPEN_TERMINAL_ENABLE_TERMINAL='true',
    OPEN_TERMINAL_MAX_SESSIONS='10',
    OPENWEBUI_ANDROID_PROOT=str(PROJ / 'minidebian/proot'),
    OPENWEBUI_ANDROID_ROOTFS=str(ROOTFS),
    OPENWEBUI_ANDROID_WORK=str(WORK),
    OPENWEBUI_ANDROID_PROOT_LIB=str(PROJ / 'minidebian'),
    WEBUI_SECRET_KEY='p192-local', HOME=str(TMP),
    DATA_DIR=str(TMP / 'data'), UPLOAD_DIR=str(TMP / 'uploads'),
    TMPDIR=str(TMP / 'tmp'), DATABASE_URL=f"sqlite:///{TMP}/db.sqlite3",
)
(TMP / 'data').mkdir(exist_ok=True)
(TMP / 'tmp').mkdir(exist_ok=True)

import uvicorn  # noqa: E402
from open_terminal.main import app  # noqa: E402

config = uvicorn.Config(app, host='127.0.0.1', port=PORT,
                        log_level='warning', access_log=False, ws='auto')
serveur = uvicorn.Server(config)
thread = threading.Thread(target=serveur.run, daemon=True)
thread.start()
for _ in range(100):
    if serveur.started:
        break
    time.sleep(0.1)
assert serveur.started, 'serveur Open Terminal non démarré'

ENTETES = {
    'Authorization': 'Bearer ' + KEY,
    'x-user-id': 'embedded',
    'x-session-id': 'fm',
    'Content-Type': 'application/json',
}


def appeler(chemin, charge=None, methode='GET'):
    donnees = json.dumps(charge).encode() if charge is not None else None
    req = urllib.request.Request(
        f'http://127.0.0.1:{PORT}{chemin}', data=donnees,
        headers=ENTETES, method=methode)
    with urllib.request.urlopen(req, timeout=15) as rep:
        return json.loads(rep.read().decode())


async def _test_websocket_pipe(sid: str) -> None:
    import websockets

    entetes_ws = {
        'x-user-id': 'embedded',
        'x-session-id': 'fm',
    }
    async with websockets.connect(
        f'ws://127.0.0.1:{PORT}/api/terminals/{sid}',
        additional_headers=entetes_ws,
        open_timeout=10,
        ping_interval=None,
    ) as ws:
        # Authentification par premier message (voir _authenticate_websocket).
        await ws.send(json.dumps({'type': 'auth', 'token': KEY}))
        # Le resize est envoyé par xterm.js dès l'ouverture (XTerminal.svelte).
        await ws.send(json.dumps({'type': 'resize', 'cols': 120, 'rows': 40}))
        await ws.send(b'echo P192_WS_OK\n')

        # Tant que la connexion reste ouverte, la commande doit s'exécuter et
        # sa sortie arriver en trames binaires. Un close prématuré (KeyError
        # de l'ancienne branche winpty) fait échouer le test ici.
        buf = bytearray()
        fin = time.monotonic() + 15
        while time.monotonic() < fin:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=2)
            except asyncio.TimeoutError:
                continue
            if isinstance(msg, (bytes, bytearray)):
                buf.extend(msg)
            if b'P192_WS_OK' in buf:
                return
        raise AssertionError(
            'sortie P192_WS_OK jamais reçue — connexion ouverte mais muette. '
            'Dernier tampon : %r' % bytes(buf[-200:]))


try:
    session = appeler('/api/terminals', {}, 'POST')
    assert session.get('id'), session
    assert session.get('backend') == 'pipe', session
    print('OK  PTY absent : session ouverte en backend pipe (déclencheur P192)')

    asyncio.run(_test_websocket_pipe(session['id']))
    print('OK  websocket backend pipe : connexion stable, resize accepté, '
          'commande exécutée et sortie reçue')
finally:
    # Fermer proprement : exit puis DELETE, sinon le proot reste en lecture et
    # bloque l'arrêt de la boucle asyncio (P173/P179).
    try:
        appeler('/api/terminals/user/input', {'input': 'exit\n'}, 'POST')
    except Exception:
        pass
    time.sleep(0.5)
    try:
        sid = locals().get('session', {}).get('id')
        if sid:
            appeler('/api/terminals/' + sid, methode='DELETE')
    except Exception:
        pass
    time.sleep(0.3)
    serveur.should_exit = True
    thread.join(timeout=15)

print('\nTous les cas P192 sont valides.')
