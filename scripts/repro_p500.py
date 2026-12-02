"""Reproduction locale de l'erreur HTTP 500 de run_command (/execute).

Hypothèse P195 — sur l'appareil, `create_runner` (chemin /execute) construit
toujours un `PtyRunner` (simple test d'import de `pty`), alors que
`pty.openpty()` peut lever à l'exécution (P166 : « Out of PTY devices »,
SELinux, limite de sessions). /api/terminals protège cet appel par un repli
pipe ; /execute ne le fait pas → exception non gérée → FastAPI 500.

Reproduce exactement la situation : pty.openpty() patched pour lever OSError,
serveur réel avec l'environnement P194 (work/storage/FS_HOME dans le rootfs),
puis POST /execute sur la commande de l'utilisateur. Affiche le statut HTTP
et la trace du log serveur (patron serveur.log de l'appareil).

Usage : .venv313/bin/python3 scripts/repro_p500.py [--rootfs DIR]
"""
import argparse
import json
import logging
import os
import pty  # noqa: E402
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

# --- 1. Rootfs réel (réutiliser un extrait P192 sinon extraire) ---
parser = argparse.ArgumentParser()
parser.add_argument('--rootfs', default='/tmp/opencode/p192-ch0ec4ph/rootfs',
                    help='rootfs minidebian déjà extrait')
args = parser.parse_args()
ROOTFS = Path(args.rootfs).expanduser().resolve()
assert (ROOTFS / 'usr/bin/bash').is_file(), 'rootfs incomplet : %s' % ROOTFS
WORK = ROOTFS / 'root' / 'work'
WORK.mkdir(parents=True, exist_ok=True, mode=0o777)
(ROOTFS / 'root' / 'storage').mkdir(parents=True, exist_ok=True, mode=0o777)

# --- 2. PTY en échec : exactement le cas appareil (P166) ---
_PTY_MSG = 'out of pty devices'


def _pas_de_pty():
    raise OSError(_PTY_MSG)


pty.openpty = _pas_de_pty

PORT = 8897
KEY = 'p500-key'
TMP_SRV = Path(tempfile.mkdtemp(prefix='p500-', dir='/tmp/opencode'))
key = TMP_SRV / 'open-terminal-api.key'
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
    OPEN_TERMINAL_START_DIR=str(WORK),
    OPEN_TERMINAL_FILE_BROWSER_ROOT=str(WORK),
    OPENWEBUI_ANDROID_PROOT=str(Path(PROJ) / 'minidebian' / 'proot'),
    OPENWEBUI_ANDROID_ROOTFS=str(ROOTFS),
    OPENWEBUI_ANDROID_WORK=str(WORK),
    OPENWEBUI_ANDROID_STORAGE=str(ROOTFS / 'root' / 'storage'),
    OPENWEBUI_ANDROID_FS_HOME=str(ROOTFS),
    OPENWEBUI_ANDROID_PROOT_LIB=str(PROJ / 'minidebian'),
    OPENWEBUI_ANDROID_SHELL='/usr/bin/bash',
    WEBUI_SECRET_KEY='p500-local', HOME=str(TMP_SRV),
    DATA_DIR=str(TMP_SRV / 'data'), UPLOAD_DIR=str(TMP_SRV / 'uploads'),
    TMPDIR=str(TMP_SRV / 'tmp'),
    DATABASE_URL=f"sqlite:///{TMP_SRV}/db.sqlite3",
)
(TMP_SRV / 'data').mkdir(exist_ok=True)
(TMP_SRV / 'tmp').mkdir(exist_ok=True)

LOG_FILE = TMP_SRV / 'serveur.log'
_h = logging.FileHandler(str(LOG_FILE), encoding='utf-8')
_h.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s %(name)s: '
                                  '%(message)s'))
logging.getLogger('open_terminal').addHandler(_h)

sys.path = [str(PROJ / 'src')] + [p for p in sys.path
                                  if p not in ('', str(PROJ))]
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
    'x-session-id': 'p500',
    'Content-Type': 'application/json',
}

COMMANDE = 'echo "Test terminal OK" && pwd && whoami && python3 --version'


def poster():
    charge = json.dumps({'command': COMMANDE}).encode()
    req = urllib.request.Request(
        f'http://127.0.0.1:{PORT}/execute?wait=15', data=charge,
        headers=ENTETES, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=25) as rep:
            return rep.status, rep.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


print('=== P195 — PTY en échec → POST /execute (run_command) ===')
statut, corps = poster()
print('HTTP %s' % statut)
print('corps : %s' % corps[:300])
attente = 2.0
time.sleep(attente)
if statut == 500:
    print('\n--- serveur.log (queues de la trace) ---')
    lignes = LOG_FILE.read_text(encoding='utf-8').splitlines()
    for i, ligne in enumerate(lignes):
        if 'Traceback' in ligne or 'raise' in ligne.lower():
            print('\n'.join(lignes[max(0, i - 2):i + 8]))
            break
    else:
        for ligne in lignes[-12:]:
            print(ligne)
else:
    print('\nPAS de 500 — sortie attendue OK :')
    print(corps[:400])
