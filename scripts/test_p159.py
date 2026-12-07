"""Validation locale P159 : plus de barre d'onglets de premier niveau dans /fm.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p159.py

La liste « Paramètres » de la sidebar porte les points vert/rouge des services
Open WebUI et SearXNG. Le sélecteur d'origine des fichiers (P109) conserve ses
onglets propres, qui ne sont pas la barre redondante supprimée ici.
"""
import asyncio
import os
import sys
import tempfile
import types
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
# P203 : version de livraison = fichier VERSION (source unique)
version = (PROJ / 'VERSION').read_text(encoding='utf-8').strip()
TMP = Path(tempfile.mkdtemp(prefix='p159-', dir='/tmp/opencode'))
os.environ.update(
    # comme android_main._prepare_env (P203) : base vectorielle locale
    VECTOR_DB="local",
    # piège amont : open_webui.config vide STATIC_DIR à l’import et le
    # repopule depuis le build frontend — l’isoler protège src/open_webui/static.
    STATIC_DIR=str(TMP / "static"),
    WEBUI_SECRET_KEY='test-local-p159', HOME=str(TMP),
    DATA_DIR=str(TMP / 'data'), UPLOAD_DIR=str(TMP / 'uploads'),
    TMPDIR=str(TMP / 'tmp'), DATABASE_URL=f"sqlite:///{TMP}/db.sqlite3",
)
(TMP / 'tmp').mkdir(parents=True, exist_ok=True)
for cle in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
    os.environ.pop(cle, None)
sys.path = [str(PROJ / 'src')] + [p for p in sys.path if p not in ('', str(PROJ))]

print('=== P159 — sidebar avec état, sans onglets de premier niveau ===')
src = (PROJ / 'src/open_webui/android_fm.py').read_text(encoding='utf-8')
assert 'P159 : premier niveau' in src
assert '_fm_onglets' not in src.replace(
    "# P159 — l'ancienne barre d'onglets de premier niveau (_fm_onglets) est", '')
assert '<div class="tabs">' not in src, 'barre de premier niveau encore construite'
assert 'P101 version=%s' in src, 'trace P101 sans lecture de la version'
assert '_version_livraison()' in src, 'pied de page /fm sans lecture de la version'
assert '0.0.8' not in src, 'une version est encore écrite en dur dans /fm'
assert 'st.get(\'openwebui\') == \'actif\'' in src
assert 'st.get(\'searxng\') == \'actif\'' in src
print('OK  source : fonction et constructions de la barre supprimées')

etat = {'openwebui': 'actif', 'searxng': 'arrêt'}
am = types.ModuleType('android_main')
am.service_status = lambda: dict(etat)
am.searxng_settings_load = lambda: {'formats': ['json'], 'limiter': False}
am.searxng_settings_save = lambda *_a, **_k: 'ok'
am.env_read = lambda: ''
am.env_save = lambda *_a, **_k: 'ok'
sys.modules['android_main'] = am

from fastapi import FastAPI  # noqa: E402
from open_webui.android_fm import register_fm  # noqa: E402
from open_webui.models.files import Files  # noqa: E402
from starlette.requests import Request  # noqa: E402


class _ListeVide:
    items: list = []


async def _fausse_liste(*_a, **_k):
    return _ListeVide()


Files.get_file_list = _fausse_liste
app = FastAPI()
register_fm(app)
route = next(r for r in app.routes if getattr(r, 'path', None) == '/fm')


class Utilisateur:
    id = 'p159-utilisateur-test'
    role = 'admin'
    email = 'p159@example.invalid'


def rendre(query: bytes) -> str:
    scope = {'type': 'http', 'method': 'GET', 'path': '/fm',
             'query_string': query, 'headers': [], 'scheme': 'http',
             'server': ('testserver', 80)}
    reponse = asyncio.run(route.endpoint(Request(scope), Utilisateur()))
    assert reponse.status_code == 200, reponse.status_code
    return reponse.body.decode('utf-8')


html = rendre(b'folder=settings&tab=searxng&sub=service')
assert f'OpenWebUI Android {version}</footer>' in html, 'pied de page /fm non à jour'
assert '<div class="tabs">' not in html, 'onglets de premier niveau rendus'
assert 'class="subtabs"' in html, 'les sous-onglets SearXNG doivent rester'
assert 'Paramètres &mdash; SearXNG' in html
print(f'OK  /fm Paramètres : pied de page {version}, aucun onglet de premier niveau')

# R161 : la page Open WebUI gardait @@ONGLETS@@ et sa substitution vers une
# variable supprimée -> NameError au rendu. Tester TOUTES les routes /fm, pas
# seulement SearXNG : un placeholder non remplacé ou une variable manquante
# fait échouer le rendu ici, avant l'APK.
for query in (b'folder=settings&tab=owui',
              b'folder=settings&tab=searxng&sub=service',
              b'folder=settings&tab=searxng&sub=engine',
              b'folder=settings', b'folder=logs', b'folder=maintenance',
              b'folder=all', b''):
    page = rendre(query)
    assert '@@' not in page, f'placeholder non substitué dans /fm?{query.decode()}'
    assert 'Tester la recherche' not in page, 'bouton de test SearXNG toujours rendu'
    assert f'OpenWebUI Android {version}</footer>' in page
    if query.startswith(b'folder=settings'):
        assert '<div class="tabs">' not in page, \
            f'onglets de premier niveau dans /fm?{query.decode()}'
print('OK  8 routes /fm rendues sans NameError ni placeholder résiduel')

oui = 'title="Open WebUI"><span class="si">'
assert oui in html, 'entrée Open WebUI absente de la sidebar'
# Les points précèdent le libellé, dans le bon ordre et avec les bonnes couleurs.
pos_oui = html.index('title="Open WebUI"')
pos_sx = html.index('title="SearXNG"')
assert pos_oui < pos_sx < pos_oui + 1500, 'ordre des entrées Paramètres modifié'
assert 'background:#22c55e"></span> Open WebUI' in html, 'point vert Open WebUI manquant'
assert 'background:#ef4444"></span> SearXNG' in html, 'point rouge SearXNG manquant'
print('OK  sidebar : point vert Open WebUI, point rouge SearXNG')


def classe_lien(page: str, titre: str) -> str:
    i = page.index(f'title="{titre}"')
    return page[page.rfind('<a ', 0, i):i]


# R163 — le surlignement de la liste Paramètres doit suivre la page réellement
# rendue. Le GET /fm?tab=searxng oubliait de transmettre `tab` à _fm_page :
# la page SearXNG s'affichait mais Open WebUI restait surligné.
assert 'class="on"' in classe_lien(html, 'SearXNG'), 'SearXNG non surligné'
assert 'class="on"' not in classe_lien(html, 'Open WebUI'), 'Open WebUI surligné à tort'
html_owui = rendre(b'folder=settings&tab=owui')
assert 'class="on"' in classe_lien(html_owui, 'Open WebUI')
assert 'class="on"' not in classe_lien(html_owui, 'SearXNG')
html_engine = rendre(b'folder=settings&tab=searxng&sub=engine')
assert 'class="on"' in classe_lien(html_engine, 'SearXNG')
print('OK  R163 : surlignement aligné sur la page rendue (3 vues vérifiées)')

etat['openwebui'] = 'arrêt'
etat['searxng'] = 'actif'
html2 = rendre(b'folder=settings&tab=searxng&sub=service')
assert 'background:#ef4444"></span> Open WebUI' in html2
assert 'background:#22c55e"></span> SearXNG' in html2
print('OK  les points suivent l’état du service (inversion vérifiée)')

html_fichiers = rendre(b'folder=all')
assert '<div class="tabs" style="margin:0 0 14px">' in html_fichiers
assert 'Les deux' in html_fichiers and 'En base' in html_fichiers
print('OK  sélecteur d’origine des fichiers (P109) intact')

garde = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
assert 'P159 : premier niveau' in garde
assert "js_immuable" in garde and "SEARXNG_QUERY_URL" in garde
print('OK  garde-fous APK P158/P159 présents')

print('\nTous les cas P159 sont valides.')
