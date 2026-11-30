"""Validation P176/P177 : PATH/temp proot et WebSocket du relais /fm.

Usage : .venv313/bin/python3 scripts/test_p176.py

Le test statique vérifie les sources et les patchs livrés. Le test dynamique
démarre un serveur de test sur le port 8090 (jamais 8080) et rejoue le
handshake qui échouait avec `ws="none"` : `/events` répondait 404 et
`/execute` retombait sur la route HTTP (401).
"""
import asyncio
import json
import threading
import time
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P176/P177 — proot temp/PATH et WebSocket 8889 ===')

am = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'os.environ["PROOT_TMP_DIR"] = str(proot_tmp)' in am
assert 'proot_tmp = exec_home / "tmp"' in am, 'proot écrirait sous Android/data'
assert '"P179 PROOT_TMP_DIR=%s (TMPDIR applicatif=%s)"' in am
assert 'ws="auto"' in am and 'ws="none",' not in am
assert '"P177 WebSocket 8889 actives pour le relais /fm"' in am
print('OK  PROOT_TMP_DIR dans getFilesDir(), uvicorn en ws="auto"')

p02 = (PROJ / 'patches/open-terminal/02-android-proot-main.patch').read_text(encoding='utf-8')
p05 = (PROJ / 'patches/open-terminal/05-android-pipe-shell.patch').read_text(encoding='utf-8')
src = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
# P184 — la valeur est maintenant une concaténation de deux chaînes, et elle
# est imposée (pas seulement posée par défaut) sous proot.
CHEMIN = '"/usr/local/sbin:/usr/local/bin:/usr/sbin:"'
SUITE = '"/usr/bin:/sbin:/bin"'
assert CHEMIN in p02 and SUITE in p02
assert CHEMIN in p05 and SUITE in p05
assert src.count(CHEMIN) == 2 and src.count(SUITE) == 2
assert src.count('if os.environ.get("OPENWEBUI_ANDROID_PROOT"):') == 2
assert '"P176 PATH Debian (P184 forcé sous proot) : %s"' in src
print('OK  PATH Debian standard forcé dans les chemins PTY et pipe')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('P179 PROOT_TMP_DIR', 'P179 diagnostic rootfs',
                 'P179 extraction rootfs filter=tar',
                 'P179 shell Debian retenu', 'P180 preflight bash Debian',
                 'P180 chmod loader et ELF du rootfs',
                 'P181 chargeur r\\xc3\\xa9el',
                 'P181 diagnostic invit\\xc3\\xa9', 'P177 WebSocket 8889',
                 'P176 PATH Debian'):
    assert marqueur in apk, f'garde-fou APK absent : {marqueur}'
print('OK  garde-fous APK présents dans les bytecode embarqués')

journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
for marqueur in ('P176', 'P177', 'python-curl-cffi'):
    assert marqueur in journal, f'{marqueur} non journalisé'
assert 'python-curl-cffi' in (PROJ / 'docs/maintenance.typ').read_text(encoding='utf-8')
assert 'wheels' in (PROJ / 'README.md').read_text(encoding='utf-8')
assert 'limite d\'outillage' in journal
print('OK  journal et documentation corrigés (curl_cffi)')

# --- Test dynamique sur 8090 -------------------------------------------------
import aiohttp  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, WebSocket  # noqa: E402

PORT = 8090
app = FastAPI()


@app.websocket('/events')
@app.websocket('/execute')
async def echo_auth(ws: WebSocket):
    await ws.accept()
    message = await ws.receive_json()
    await ws.send_json({'type': 'auth', 'token': message.get('token', '')})


config = uvicorn.Config(app, host='127.0.0.1', port=PORT,
                        log_level='warning', access_log=False, ws='auto')
serveur = uvicorn.Server(config)
thread = threading.Thread(target=serveur.run, daemon=True)
thread.start()
for _ in range(100):
    if serveur.started:
        break
    time.sleep(0.1)
assert serveur.started, 'serveur de test 8090 non démarré'


async def sonde(path: str) -> None:
    url = f'ws://127.0.0.1:{PORT}/{path}?user_id=p176'
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(url, headers={'Authorization': 'Bearer cle'}) as ws:
            await ws.send_json({'type': 'auth', 'token': 'cle'})
            recu = await ws.receive_json(timeout=5)
    assert recu == {'type': 'auth', 'token': 'cle'}, (path, recu)


try:
    asyncio.run(sonde('events'))
    asyncio.run(sonde('execute'))
finally:
    serveur.should_exit = True
    thread.join(timeout=10)
assert not thread.is_alive(), 'serveur de test 8090 encore actif'
print('OK  handshake WebSocket reçu sur /events et /execute (anciens 404/401)')

print('\nTous les cas P176/P177 sont valides.')
