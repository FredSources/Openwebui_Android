"""Validation P175 : nom du storage, diagnostic shell et redémarrage SearXNG.

Usage : .venv313/bin/python3 scripts/test_p175.py
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P175 — storage openwebui, shell et SearXNG ===')

java = (PROJ / 'app/src/main/java/org/openwebui/android/MiniDebianDocumentsProvider.java').read_text(encoding='utf-8')
assert 'Root.COLUMN_TITLE, "openwebui"' in java, \
    'le root SAF doit s appeler openwebui'
assert 'Root.COLUMN_SUMMARY, "stockage sheel"' in java, \
    'le commentaire du root doit être « stockage sheel »'
assert 'Mini Debian (OpenWebUI)' not in java
print('OK  root SAF « openwebui » / commentaire « stockage sheel »')

fm = (PROJ / 'src/open_webui/android_fm.py').read_text(encoding='utf-8')
assert "if 'id' in resultat and 'status' not in resultat:" in fm, \
    'le relais ne normalise pas le succès attendu par l iframe'
assert "'status': 'ok', 'reuse': False" in fm
assert "'backend': resultat.get('backend', 'pipe')" in fm
print('OK  /fm/ot/session renvoie status=ok (fin de « ouverture impossible »)')

ot = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
assert 'P175 shell pipe terminé immédiatement' in ot, \
    'la mort précoce du shell n est pas diagnostiquée'
assert 'await asyncio.sleep(0.1)' in ot
assert 'P175 repli pipe impossible' in ot
assert '{"status": "error", "detail": _detail}, status_code=503' in ot
print('OK  repli pipe : sortie réelle remontée au lieu d un faux succès')

am = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'global _started, _searx_actif, _searx_httpd, _ot_actif, _ot_server' in am
assert 'server.server_close()' in am, \
    'le socket SearXNG n est pas libéré avant le redémarrage'
assert 'if _port_actif(SEARXNG_PORT):' in am
assert "return 'SearXNG : démarrage impossible (voir serveur.log)'" in am
assert "return 'SearXNG déjà actif'" in am
print('OK  SearXNG : socket libéré, port vérifié, état honnête')

journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
for marqueur in ('P175', 'stockage sheel'):
    assert marqueur in journal, f'{marqueur} non journalisé'

print('Tous les cas P175 sont valides.')
