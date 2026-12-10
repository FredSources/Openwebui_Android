"""Validation locale P158/P210 : recherche web SearXNG embarquée.

Usage : .venv313/bin/python3 scripts/test_p158.py

P158 avait retiré le moteur inventé « embedded-searxng » (P203 : le moteur
amont « searxng », réglé sur l'URL locale, suffit). P210 le RÉINTRODUIT comme
moteur explicite de l'instance embarquée : sa page admin n'affiche aucun
champ (URL et langue fixes, préférences de /fm), tandis qu'un « searxng »
distant garde l'URL, la langue et le comportement amont.

Ce test couvre : la présence des deux moteurs dans le menu, les branches
backend, le défaut d'environnement, la migration de la typo et la bascule
UNIQUE d'un « searxng » local vers l'alias embarqué.
"""
import sqlite3
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P158/P210 — moteur SearXNG embarqué ===')

# 1. Menu : les deux moteurs, un seul libellé convivial pour l'alias.
assert not (PROJ / 'patches/frontend/09-WebSearch.svelte.patch').exists(), \
    'patch 09 historique encore présent'
assert (PROJ / 'patches/frontend/12-WebSearch-searxng-preferences.patch').exists(), \
    'patch frontend P210 absent'
web = (PROJ / 'vendor/open-webui/src/lib/components/admin/Settings/WebSearch.svelte'
       ).read_text(encoding='utf-8')
assert "'searxng'" in web and "'embedded-searxng'" in web, \
    'les moteurs searxng / embedded-searxng doivent figurer au menu'
assert 'searxngEmbedded.label' in web, 'libellé convivial de l’alias absent'
print('OK  menu : searxng + embedded-searxng (libellé dédié)')

# 2. Backend : branche amont + alias explicite, une seule graphie.
retrieval = (PROJ / 'src/open_webui/routers/retrieval.py').read_text(encoding='utf-8')
assert "elif engine == 'searxng':" in retrieval, 'branche searxng amont disparue'
assert 'EMBEDDED_SEARXNG_ENGINE' in retrieval, 'alias embedded-searxng absent'
assert 'embedded_searxng' not in retrieval, 'graphie à souligné interdite (cohérence : « - »)'
print('OK  backend : searxng amont + alias embedded-searxng')

# 3. android_main : défaut embarqué, URL locale, migration de la seule typo,
#    bascule conditionnelle des anciennes installations locales.
android = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'os.environ.setdefault("WEB_SEARCH_ENGINE", "embedded-searxng")' in android
assert 'os.environ.setdefault("SEARXNG_QUERY_URL", "http://127.0.0.1:8888/search?q=<query>")' in android
assert 'also_replace=("embeded-searxng",)' in android
assert 'also_replace=("embedded-searxng", "embeded-searxng")' not in android, \
    'l’alias valide ne doit pas être écrasé au démarrage'
assert '_force_embedded_engine(data_dir)' in android
print('OK  android_main : défaut embarqué + URL locale + bascule conditionnelle')

# 4. Comportement des migrations sur une base ancienne.
sys.path = [str(PROJ / 'app/src/main/python')] + [
    p for p in sys.path if p not in ('', str(PROJ))]
import android_main as am  # noqa: E402

URL_LOCALE = "http://127.0.0.1:8888/search?q=<query>"
with tempfile.TemporaryDirectory(dir='/tmp/opencode', prefix='p158-') as tmp:
    base = Path(tmp)
    con = sqlite3.connect(base / 'webui.db')
    con.execute('CREATE TABLE config (key TEXT, value TEXT, updated_at INTEGER)')
    for cle, valeur in (('web.search.engine', '"embeded-searxng"'),
                        ('web.search.searxng_query_url', '""')):
        con.execute('INSERT INTO config (key, value, updated_at) VALUES (?, ?, 0)',
                    (cle, valeur))
    con.commit()
    con.close()

    am._force_config_value(base, 'web.search.engine', 'embedded-searxng',
                           also_replace=('embeded-searxng',))
    am._force_config_value(base, 'web.search.searxng_query_url', URL_LOCALE)

    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    url = con.execute(
        "SELECT value FROM config WHERE key='web.search.searxng_query_url'").fetchone()[0]
    con.close()
    assert moteur == '"embedded-searxng"', moteur
    assert url == f'"{URL_LOCALE}"', url
    print('OK  migration : embeded-searxng (typo) -> embedded-searxng, URL locale remplie')

    # L'alias valide est conservé (plus de réécriture forcée).
    con = sqlite3.connect(base / 'webui.db')
    con.execute("UPDATE config SET value='\"embedded-searxng\"' WHERE key='web.search.engine'")
    con.commit()
    con.close()
    am._force_config_value(base, 'web.search.engine', 'embedded-searxng',
                           also_replace=('embeded-searxng',))
    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    con.close()
    assert moteur == '"embedded-searxng"', 'l’alias embedded-searxng a été écrasé'
    print('OK  l’alias embedded-searxng choisi par l’utilisateur est préservé')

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

    # Bascule P210 : « searxng » local -> « embedded-searxng » (une seule fois).
    con = sqlite3.connect(base / 'webui.db')
    con.execute("UPDATE config SET value='\"searxng\"' WHERE key='web.search.engine'")
    con.execute("UPDATE config SET value=? WHERE key='web.search.searxng_query_url'",
                (f'"{URL_LOCALE}"',))
    con.execute("DELETE FROM config WHERE key='web.search.engine.embedded'")
    con.commit()
    con.close()
    am._force_embedded_engine(base)
    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    marqueur = con.execute(
        "SELECT value FROM config WHERE key='web.search.engine.embedded'").fetchone()
    con.close()
    assert moteur == '"embedded-searxng"', moteur
    assert marqueur is not None, 'marqueur de bascule unique absent'
    print('OK  bascule : searxng local -> embedded-searxng (marqueur posé)')

    # Le marqueur rend la bascule UNIQUE : un retour à « searxng » est respecté.
    con = sqlite3.connect(base / 'webui.db')
    con.execute("UPDATE config SET value='\"searxng\"' WHERE key='web.search.engine'")
    con.commit()
    con.close()
    am._force_embedded_engine(base)
    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    con.close()
    assert moteur == '"searxng"', 'la bascule a été rejouée malgré le marqueur'
    print('OK  bascule UNIQUE : le retour à « searxng » est respecté')

    # Un SearXNG distant n'est jamais converti.
    con = sqlite3.connect(base / 'webui.db')
    con.execute("UPDATE config SET value='\"http://searxng-distant.example:8888/search?q=<query>\"' "
                "WHERE key='web.search.searxng_query_url'")
    con.execute("DELETE FROM config WHERE key='web.search.engine.embedded'")
    con.commit()
    con.close()
    am._force_embedded_engine(base)
    con = sqlite3.connect(base / 'webui.db')
    moteur = con.execute("SELECT value FROM config WHERE key='web.search.engine'").fetchone()[0]
    con.close()
    assert moteur == '"searxng"', 'un SearXNG distant a été converti en embarqué'
    print('OK  SearXNG distant : moteur « searxng » conservé')

print('\nTous les cas P158/P210 sont valides.')
