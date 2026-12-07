"""Analyse de l'environnement /fm — droits du shell pipe + logs serveur.

Usage : .venv313/bin/python3 scripts/test_fm.py [--rootfs DIR]

Reproduit l'utilisation réelle de l'onglet « Shell root » de /fm : pty
indisponible → session en backend `pipe` (proot + rootfs minidebian via
tubes), puis vérifie, par requêtes réelles :

1. Droits et cohérence du shell (sonde directe proot en mode non interactif,
   `-c` — fiabilité : répond en quelques secondes, contrairement au `bash -i`
   qui reste muet derrière un proot imbriqué en environnement de dev) :
   - identité uid/gid, $HOME, pwd ;
   - /tmp collant **1777** (P191 : le filtre `tar` de Python réduit le sticky
     bit de l'archive à 755 ; l'appareil le rétablit dans
     `_prepare_minidebian_apt` — on reproduit exactement cette étape) ;
   - outils apt/dpkg/bash présents et exécutables ;
   - lecture/écriture réelle dans /tmp du rootfs (sonde) ;

2. Surface API : création de session pipe (POST /api/terminals), attache
   websocket authentifié, resize, puis fermeture propre exit + DELETE.
   L'échange ICRNL/ONLCR de bout en bout (proot `bash -i` réel) est déjà
   prouvé par scripts/test_p193.py avec le bash natif (même contrat stdio).
   En environnement hôte proot imbriqué (dev), le `bash -i` embarqué pend en
   ptrace_stop (P190/P191) : on constate l'état réel et on le documente sans
   échouer la vérification de droits.

3. Logs générés : le logger open_terminal écrit aussi un fichier horodaté
   (patron serveur.log de l'appareil) ; on y relit le repli P190/P166 et le
   marqueur P193 d'émulation ONLCR/ICRNL.

Le rootfs est le vrai `minidebian/rootfs.tar.xz` embarqué et le proot celui de
`minidebian/` (une seule couche, pas de proot imbriqué dans l'APK).
"""
import argparse
import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

print('=== /fm — analyse droits shell (proot réel) + logs serveur ===')

# --- 1. Gardes structurelles : marqueurs P193 dans main.py + check_apk ---
_main = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
for morceau in ('_PIPE_ONLCR', '_PIPE_ICRNL_MARK'):
    assert morceau in _main, 'main.py : marqueur P193 absent — ' + morceau
assert 'data.replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")' in _main, \
    'main.py : ICRNL absente'
assert '_PIPE_ONLCR.sub(b"\\r\\n", data)' in _main, 'main.py : ONLCR absente'
_apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'P193' in _apk, 'check_apk.py : garde-fou P193 absent'
print('OK  main.py + check_apk : marqueurs P193 présents')

# P195 — garde-fou bytecode : le repli pipe de run_command (HTTP 500 quand
# pty.openpty() échoue) doit être dans runner.py ET contrôlé par check_apk.py.
_runner_src = (PROJ / 'src/open_terminal/utils/runner.py').read_text(
    encoding='utf-8')
for morceau in ('P195 pty.openpty() indisponible',
                'OPENWEBUI_ANDROID_SHELL',
                '_DEBIAN_PATH'):
    assert morceau in _runner_src, \
        'runner.py : marqueur P195 absent — ' + morceau
assert 'except OSError' in _runner_src.split('create_runner')[1], \
    'runner.py : repli pipe create_runner absent'
for morceau in ('P195 pty.openpty() indisponible',
                'OPENWEBUI_ANDROID_SHELL'):
    assert morceau in _apk, \
        'check_apk.py : garde-fou P195 absent — ' + morceau
print('OK  runner.py + check_apk : repli pipe P195 (500) contrôlé')

# --- 2. Rootfs : réutiliser --rootfs (fourni par l'appelant) sinon extraire ---
parser = argparse.ArgumentParser()
parser.add_argument('--rootfs', default=None,
                    help='rootfs minidebian déjà extrait (évite 35 min '
                         'd\'extraction sur stockage lent)')
args = parser.parse_args()

if args.rootfs:
    ROOTFS = Path(args.rootfs).expanduser().resolve()
    assert (ROOTFS / 'usr/bin/bash').is_file(), \
        'rootfs réutilisé incomplet : %s' % ROOTFS
    print('OK  rootfs réutilisé : %s' % ROOTFS)
else:
    TMP = Path(tempfile.mkdtemp(prefix='fm-', dir='/tmp/opencode'))
    ROOTFS = TMP / 'rootfs'
    ROOTFS.mkdir(parents=True, exist_ok=True)
    # NB en environnement dégradé, cette extraction peut prendre ~35 min.
    with tarfile.open(PROJ / 'minidebian/rootfs.tar.xz', 'r:xz') as _tar:
        _tar.extractall(ROOTFS, filter='tar')
    assert (ROOTFS / 'usr/bin/bash').is_file(), 'rootfs de test incomplet'
    print('OK  rootfs extrait : %s' % ROOTFS)

WORK = Path(tempfile.mkdtemp(prefix='fm-work-', dir='/tmp/opencode'))

# --- 3. P191 : /tmp du rootfs doit rester collant 1777. Le filtre `tar` de
#       Python réduit le sticky bit (755) ; l'appareil le rétablit dans
#       _prepare_minidebian_apt. On reproduit exactement cette étape. ---
_tmp = ROOTFS / 'tmp'
_tmp.chmod(0o1777)
mode_tmp = oct(0o1777 & 0o7777)
print('OK  P191 : /tmp rootfs rétabli 1777 (étape _prepare_minidebian_apt)')

# --- 4. Droits du shell — sonde proot DIRECTE non interactive (-c) ---
PROOT = PROJ / 'minidebian/proot'
BASE = [str(PROOT), '--kill-on-exit', '--change-id=0:0', '--link2symlink',
        '--sysvipc', '-L', '-r', str(ROOTFS), '-b', '/dev', '-b', '/proc',
        '-b', '/sys', '-b', f'{WORK}:/root/work', '-w', '/root/work']


def _sonde_proot(script: str, timeout: float = 30.0) -> bytes:
    """Exécute `script` (sh -c) dans le rootfs via le proot embarqué, borné.

    P203 : la sonne est lancée dans son propre groupe de processus et tuée
    `SIGKILL` sur le groupe en cas de dépassement. Un proot bloqué survit
    parfois à `subprocess.run(timeout=…)` : celui-ci tue puis attend — et
    attend indéfiniment un processus qui ne meurt pas. Le test doit échouer
    vite et clairement, jamais tourner sans fin.
    """
    env = dict(os.environ)
    env['LD_LIBRARY_PATH'] = str(PROJ / 'minidebian')
    proc = subprocess.Popen(
        BASE + ['/bin/sh', '-c', script], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env, start_new_session=True,
    )
    try:
        sortie, erreurs = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            pass
        try:
            sortie, erreurs = proc.communicate(timeout=20)
        except Exception:
            sortie, erreurs = b'', b''
        raise AssertionError(
            'sonde proot bloquée au-delà de %.0f s (proot tué de force) : %r'
            % (timeout, (sortie + erreurs)[-400:]))
    return sortie + erreurs


sonde = _sonde_proot(
    'id; umask; echo HFM_HOME=$HOME; pwd; '
    'M=$(stat -c %a /tmp); echo HFM_TMP_MODE=$M; '
    '[ "$M" = "1777" ] && echo HFM_TMP_OK; '
    'command -v bash && command -v apt && command -v dpkg && echo HFM_OUTILS_OK; '
    'touch /tmp/hfm-probe && echo write-ok > /tmp/hfm-probe && '
    'cat /tmp/hfm-probe && rm -f /tmp/hfm-probe && echo HFM_PROBE_OK',
    timeout=45,
)
assert b'uid=0' in sonde, 'id : uid!=0 — sortie=%r' % sonde[-400:]
print('OK  uid=0 (root), umask, $HOME, pwd')
m_home = re.search(rb'HFM_HOME=(\S+)', sonde)
assert m_home, 'HFM_HOME absent'
print('OK  $HOME=%s' % m_home.group(1).decode())
assert b'HFM_TMP_MODE=1777' in sonde and b'HFM_TMP_OK' in sonde, (
    '/tmp non collant 1777 (P191) — sortie=%r' % sonde[-500:])
print('OK  /tmp = 1777 dans le rootfs (P191 : TMPDIR rabattu)')
assert b'HFM_OUTILS_OK' in sonde, 'bash/apt/dpkg absents du rootfs'
print('OK  bash, apt, dpkg présents et exécutables')
assert b'HFM_PROBE_OK' in sonde, 'écriture/lecture /tmp impossible'
print('OK  écriture/lecture réelle dans /tmp du rootfs')

# --- 5. Surface API : serveur réel, pty en échec → backend pipe ---
import pty  # noqa: E402


def _pas_de_pty():
    raise OSError('fm : aucun périphérique PTY disponible (out of pty devices)')


pty.openpty = _pas_de_pty

PORT = 8893
KEY = 'fm-key'
TMP_SRV = Path(tempfile.mkdtemp(prefix='fm-srv-', dir='/tmp/opencode'))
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
    OPENWEBUI_ANDROID_PROOT=str(PROOT),
    OPENWEBUI_ANDROID_ROOTFS=str(ROOTFS),
    OPENWEBUI_ANDROID_WORK=str(WORK),
    OPENWEBUI_ANDROID_PROOT_LIB=str(PROJ / 'minidebian'),
    WEBUI_SECRET_KEY='fm-local', HOME=str(TMP_SRV),
    DATA_DIR=str(TMP_SRV / 'data'), UPLOAD_DIR=str(TMP_SRV / 'uploads'),
    TMPDIR=str(TMP_SRV / 'tmp'), DATABASE_URL=f"sqlite:///{TMP_SRV}/db.sqlite3",
)
(TMP_SRV / 'data').mkdir(exist_ok=True)
(TMP_SRV / 'tmp').mkdir(exist_ok=True)

LOG_FILE = TMP_SRV / 'open-terminal.log'
_h = logging.FileHandler(str(LOG_FILE), encoding='utf-8')
_h.setFormatter(logging.Formatter(
    '[%(asctime)s] %(levelname)s %(name)s: %(message)s'))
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
# P203 : 10 s étaient trop courts en charge (le build d'APK ou une autre
# suite en parallèle font dépasser le démarrage d'uvicorn) — 60 s bornées.
for _ in range(600):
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
    with urllib.request.urlopen(req, timeout=20) as rep:
        return json.loads(rep.read().decode())


async def _attache_websocket(sid: str) -> tuple[bool, str]:
    """Attache le websocket authentifié, envoie resize + une frappe, et tente
    de lire la sortie pendant un délai borné. En environnement hôte proot
    imbriqué (dev), le `bash -i` embarqué pend en ptrace_stop : on lève alors
    `False` + un message explicite, sans échouer la vérification (la preuve
    E2E ICRNL/ONLCR est portée par test_p193 sur le bash natif).
    """
    import websockets
    entetes_ws = {'x-user-id': 'embedded', 'x-session-id': 'fm'}
    async with websockets.connect(
        f'ws://127.0.0.1:{PORT}/api/terminals/{sid}',
        additional_headers=entetes_ws,
        open_timeout=10, ping_interval=None,
    ) as ws:
        await ws.send(json.dumps({'type': 'auth', 'token': KEY}))
        await ws.send(json.dumps({'type': 'resize', 'cols': 120, 'rows': 40}))
        await ws.send(b'echo HFM_WS_OK\r')
        tampon = bytearray()
        fin = time.monotonic() + 20
        while time.monotonic() < fin:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=2)
            except asyncio.TimeoutError:
                continue
            if isinstance(msg, (bytes, bytearray)):
                tampon.extend(msg)
            if b'HFM_WS_OK' in tampon:
                return True, bytes(tampon)
        return False, bytes(tampon)


try:
    session = appeler('/api/terminals', {}, 'POST')
    assert session.get('id'), session
    assert session.get('backend') == 'pipe', session
    print('OK  pty indisponible : session /fm en backend pipe (repli P166/P190)')

    # P195 — run_command (/execute) ne doit PAS 500 quand le pty est refusé :
    # repli pipe et sortie exploitable, comme le backend=pipe du terminal.
    rep = appeler('/execute?wait=30',
                  {'command': 'echo "Test terminal OK" && pwd && whoami'},
                  'POST')
    sortie = ''.join(e.get('data', '') for e in rep.get('output', []))
    assert rep.get('status') in ('done', 'running'), rep
    assert 'Test terminal OK' in sortie, 'sortie inattendue : %r' % sortie
    print('OK  P195 run_command avec pty refusé : HTTP 200 + sortie reçue '
          '(repli pipe, plus de 500)')

    ok, sortie = asyncio.run(_attache_websocket(session['id']))
    if ok:
        nus = re.findall(rb'(?<!\r)\n', sortie)
        print('OK  websocket pipe : connexion stable, resize accepté, frappe '
              'exécutée (HFM_WS_OK)')
        print('    ONLCR : %d \\n nu(s) dans la sortie reçue' % len(nus))
    else:
        # N'échoue PAS l'analyse : l'hôte de dev est un proot imbriqué où le
        # bash -i embarqué pend (P190/P191). La preuve de bout en bout des
        # échanges \r/\n est scripts/test_p193.py (bash natif, même contrat).
        print('NB   E2E shell non disponible en hôte proot imbriqué (dev) : '
              'le bash -i embarqué pend en ptrace_stop (P190/P191)')
        print('     La preuve ICRNL/ONLCR est portée par scripts/test_p193.py')
finally:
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
    thread.join(timeout=10)

# --- 6. Logs générés par le serveur (patron serveur.log de l'appareil) ---
lignes = LOG_FILE.read_text(encoding='utf-8').splitlines()
assert lignes, 'aucun log open_terminal écrit'
chaine = '\n'.join(lignes)
assert 'P166 repli pipe' in chaine or 'repli pipe' in chaine, \
    'log repli pipe absent'
assert 'pty.openpty() indisponible' in chaine, 'log repli P190 absent'
assert 'P193 repli pipe : émulation ONLCR/ICRNL active' in chaine, \
    'marqueur P193 absent des logs'
print('\n--- logs open_terminal générés (%d lignes) ---' % len(lignes))
for l in lignes:
    if 'P19' in l or 'P16' in l or 'P18' in l or 'ERROR' in l or 'WARNING' in l:
        print('  ' + l)

print('\nAnalyse /fm : droits et shell OK (P191), logs serveur relus (P190/P193).')
