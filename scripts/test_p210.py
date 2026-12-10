"""Validation locale P210 : préférences SearXNG de /fm + options du modèle.

Usage : .venv313/bin/python3 scripts/test_p210.py

Couvre, sans dépendance externe (le module ne lit que la stdlib) :
  - le pont cookie WebView et son encodage `preferences=` officiel SearXNG ;
  - la liste blanche (les cookies Open WebUI comme `token` sont ignorés) ;
  - la priorité modèle > config admin > cookie > repli (via les paramètres) ;
  - la portée stricte à l'instance locale (aucun effet sur un SearXNG distant) ;
  - les garde-fous de code (config, routeur, outil, frontend, i18n).
"""
import importlib.util
import json
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P210 — préférences /fm + options de recherche du modèle ===')

spec = importlib.util.spec_from_file_location(
    'android_cookies', PROJ / 'src/open_webui/android_cookies.py')
ac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ac)

# 1. Portée : seule l'instance locale est concernée.
assert ac.est_url_locale('http://127.0.0.1:8888/search?q=<query>')
assert ac.est_url_locale('http://localhost:8888/')
assert ac.est_url_locale('http://[::1]:8888/search')
assert not ac.est_url_locale('https://searx.example.org/search')
assert not ac.est_url_locale('')
print('OK  portée : 127.0.0.1/localhost/[::1] seulement')

# 2. Liste blanche + décodage des cookies (guillemets, octaux, pourcent).
ac._lire_cookie = lambda url='': (
    'categories="general\\054news"; language=fr; safesearch=2; theme=simple; '
    'token=SECRET; owui-session=abc; oauth_id=x'
)
jetons = ac.jetons_cookies()
assert jetons == {
    'categories': 'general,news', 'language': 'fr',
    'safesearch': '2', 'theme': 'simple',
}, jetons
print('OK  cookies SearXNG retenus, cookies Open WebUI ignorés')

# 3. Encodage `preferences=` compatible SearXNG (base64 urlsafe + zlib + urlencode).
blob = ac.preferences_param()
assert blob and '=' not in blob, 'blob non urlsafe'
assert ac.decoder_preferences(blob) == jetons
print('OK  blob preferences= relu à l’identique')

# 4. Priorité : modèle > admin > cookie (vide = auto).
base = {
    'web.search.searxng_language': 'fr',
    'web.search.searxng_safesearch': '1',
    'web.search.searxng_categories': 'general',
    'web.search.searxng_time_range': 'week',
    'web.search.searxng_use_webview_preferences': True,
}
params = ac.parametres_recherche(base)
assert params == {
    'language': 'fr', 'safesearch': '1', 'categories': 'general',
    'time_range': 'week', 'use_webview_preferences': True,
}, params
params = ac.parametres_recherche(base, {'language': 'en', 'safesearch': '2'})
assert params['language'] == 'en' and params['safesearch'] == '2'
assert params['categories'] == 'general' and params['time_range'] == 'week'
print('OK  priorité : option du modèle > réglage admin')

auto = {k: '' for k in base if k != 'web.search.searxng_use_webview_preferences'}
auto['web.search.searxng_use_webview_preferences'] = True
params = ac.parametres_recherche(auto)
assert params['language'] == '' and params['safesearch'] == ''
assert params['categories'] == '' and params['time_range'] == ''
print('OK  valeurs vides = « auto » (le cookie décide)')

# 4 bis. Options du modèle : formes proches tolérées, valeurs invalides ignorées.
assert ac.normaliser_options(safesearch=1) == {'safesearch': '1'}
assert ac.normaliser_options(safesearch=' 2 ') == {'safesearch': '2'}
assert ac.normaliser_options(time_range='WEEK') == {'time_range': 'week'}
assert ac.normaliser_options(categories='news, general') == {'categories': 'news,general'}
assert ac.normaliser_options(categories=['news', ' General ']) == {'categories': 'news,general'}
assert ac.normaliser_options(language='fr') == {'language': 'fr'}
assert ac.normaliser_options(language='auto') == {'language': 'auto'}
assert ac.normaliser_options(
    safesearch=9, time_range='decade', categories='../etc') == {}
print('OK  options du modèle normalisées (entier, casse, liste, invalides)')

# 5. Garde-fous de code : le module lit le cookie, le routeur l'active.
searxng = (PROJ / 'src/open_webui/retrieval/web/searxng.py').read_text(encoding='utf-8')
assert "params['preferences'] = prefs_blob" in searxng
assert "use_webview_preferences" in searxng
assert "est_url_locale(query_url)" in searxng
assert "','.join(kwargs.get('categories', []))" not in searxng
assert "''.join(kwargs.get('categories'" not in searxng, \
    'bug historique de jointure des catégories encore présent'
print('OK  searxng.py : blob conditionnel + jointure des catégories corrigée')

# 6. Config, routeur et outil du modèle.
config = (PROJ / 'src/open_webui/config.py').read_text(encoding='utf-8')
for cle in ('web.search.searxng_safesearch', 'web.search.searxng_categories',
            'web.search.searxng_time_range', 'web.search.searxng_use_webview_preferences',
            'web.search.searxng_model_options'):
    assert f"'{cle}'" in config, f'clé de config absente : {cle}'
retrieval = (PROJ / 'src/open_webui/routers/retrieval.py').read_text(encoding='utf-8')
for champ in ('SEARXNG_SAFESEARCH', 'SEARXNG_CATEGORIES', 'SEARXNG_TIME_RANGE',
              'SEARXNG_USE_WEBVIEW_PREFERENCES', 'SEARXNG_MODEL_OPTIONS'):
    assert f"'{champ}'" in retrieval, f'champ WebConfig/routeur absent : {champ}'
assert 'options' in retrieval and '_searxng_kwargs' in retrieval
builtin = (PROJ / 'src/open_webui/tools/builtin.py').read_text(encoding='utf-8')
for param in ('language', 'safesearch', 'time_range', 'categories'):
    assert f'{param}: Optional[' in builtin, f'option du modèle absente : {param}'
assert 'android_cookies.normaliser_options(' in builtin
print('OK  config, routeur et outil search_web couvrent les options')

# 7. Frontend : champs admin + traductions.
patch = (PROJ / 'patches/frontend/12-WebSearch-searxng-preferences.patch').read_text(encoding='utf-8')
for champ in ('SEARXNG_USE_WEBVIEW_PREFERENCES', 'SEARXNG_SAFESEARCH',
              'SEARXNG_CATEGORIES', 'SEARXNG_TIME_RANGE', 'SEARXNG_MODEL_OPTIONS'):
    assert champ in patch, f'champ frontend absent : {champ}'
for locale in ('en-US', 'fr-FR'):
    data = json.loads((PROJ / f'vendor/open-webui/src/lib/i18n/locales/{locale}/translation.json')
                      .read_text(encoding='utf-8'))
    for cle in ('settings.admin.web.searxngPreferences.label',
                'settings.admin.web.searxngSafesearch.label',
                'settings.admin.web.searxngCategories.label',
                'settings.admin.web.searxngTimeRange.label',
                'settings.admin.web.searxngModelOptions.label'):
        assert cle in data, f'{locale} : clé i18n absente {cle}'
print('OK  frontend et i18n (en-US, fr-FR)')

print('\nTous les cas P210 sont valides.')
