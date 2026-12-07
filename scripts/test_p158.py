"""Validation locale P158 : recherche web SearXNG embarquée (moteur amont).

Usage : .venv313/bin/python3 scripts/test_p158.py

P10 puis P158 ajoutaient un moteur « embedded-searxng » au dropdown du frontend
(patch du composant WebSearch) et l'alias correspondant dans le backend. P203 :
ce moteur inventé disparaît — le moteur amont « searxng » suffit, réglé sur
l'instance locale embarquée par `android_main.py` (défaut d'environnement +
migration des valeurs déjà enregistrées, l'ancienne typo « embeded » comprise).
Aucun patch frontend ni alias backend n'est nécessaire ; la fonctionnalité
recherche reste inchangée (instance locale, aucun réglage requis).
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P158 — moteur SearXNG amont, réglé par l’environnement ===')

# 1. Plus de patch frontend dédié, plus d'alias backend.
assert not (PROJ / 'patches/frontend/09-WebSearch.svelte.patch').exists(), \
    'patch 09-WebSearch.svelte encore présent'
web = (PROJ / 'vendor/open-webui/src/lib/components/admin/Settings/WebSearch.svelte'
       ).read_text(encoding='utf-8')
assert 'embedded-searxng' not in web, 'le composant amont porte encore le moteur inventé'
assert "'searxng'" in web, 'le moteur amont searxng a disparu du dropdown'
retrieval = (PROJ / 'src/open_webui/routers/retrieval.py').read_text(encoding='utf-8')
assert 'embedded-searxng' not in retrieval and 'embeded-searxng' not in retrieval, \
    'alias backend encore présent'
assert "elif engine == 'searxng':" in retrieval, 'branche searxng amont disparue'
print('OK  aucun alias : le moteur amont « searxng » est utilisé tel quel')

# 2. android_main.py règle l'instance locale et migre les anciennes valeurs.
android = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'os.environ.setdefault("WEB_SEARCH_ENGINE", "searxng")' in android
assert 'os.environ.setdefault("SEARXNG_QUERY_URL", "http://127.0.0.1:8888/search?q=<query>")' in android
assert 'also_replace=("embedded-searxng", "embeded-searxng")' in android
print('OK  android_main : défaut searxng + URL locale + migration des anciennes valeurs')

# 3. Comportement : la migration réécrit une base ancienne (typo comprise) et
#    laisse intacte une URL choisie par l'utilisateur.
sys.path = [str(PROJ / 'app/src/main/python')] + [
    p for p in sys.path if p not in ('', str(PROJ))]
import android_main as am  # noqa: E402

URL_LOCALE = "http://127.0.0.1:8888/search?q=<query>"
with tempfile.TemporaryDirectory(dir='/tmp/opencode', prefix='p158-') as tmp:
    base = Path(tmp)
    con = sqlite3.connect(base / 'webui.db')
    con.execute('CREATE TABLE config (key TEXT, value TEXT, updated_at INTEGER)')
    for cle, valeur in (('web.search.engine', '"embedded-searxng"'),
                        ('web.search.searxng_query_url', '""')):
        con.execute('INSERT INTO config (key, value, updated_at) VALUES (?, ?, 0)',
                    (cle, valeur))
    con.commit()
    con.close()

    am._force_config_value(base, 'web.search.engine', 'searxng',
                           also_replace=('embedded-searxng', 'embeded-searxng'))
    am._force_config_value(base, 'web.search.searxng_query_url', URL_LOCALE)

    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    url = con.execute(
        "SELECT value FROM config WHERE key='web.search.searxng_query_url'").fetchone()[0]
    con.close()
    assert moteur == '"searxng"', moteur
    assert url == f'"{URL_LOCALE}"', url
    print('OK  migration : embedded-searxng -> searxng, URL locale remplie')

    # Une URL choisie à la main n'est jamais écrasée.
    con = sqlite3.connect(base / 'webui.db')
    con.execute("UPDATE config SET value='\"http://searxng-distant.example:8888/search?q=<query>\"' "
                "WHERE key='web.search.searxng_query_url'")
    con.commit()
    con.close()
    am._force_config_value(base, 'web.search.searxng_query_url', URL_LOCALE)
    con = sqlite3.connect(base / 'webui.db')
    url = con.execute(
        "SELECT value FROM config WHERE key='web.search.searxng_query_url'").fetchone()[0]
    con.close()
    assert 'searxng-distant.example' in url, 'l’URL choisie par l’utilisateur a été écrasée'
    print('OK  l’URL choisie par l’utilisateur est préservée')

print('\nTous les cas P158 sont valides.')
