"""Validation locale P210 : préférences SearXNG de /fm + options du modèle.

Usage : .venv313/bin/python3 scripts/test_p210.py

Couvre, sans dépendance externe (le module ne lit que la stdlib) :
  - le pont cookie WebView et son encodage `preferences=` officiel SearXNG ;
  - la liste blanche (les cookies Open WebUI comme `token` sont ignorés) ;
  - la portée stricte à l'instance locale (aucun effet sur un SearXNG distant) ;
  - l'absence totale de réglages admin pour l'instance embarquée (un lien /fm
    remplace les champs URL, langue, safe search, catégories, plage) ;
  - les options ponctuelles du modèle (P209), toujours actives, normalisées ;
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

# 4. Aucun réglage admin : les paramètres ne viennent que du modèle (P209).
assert ac.parametres_recherche() == {}
assert ac.parametres_recherche({'language': 'en', 'safesearch': '2'}) == {
    'language': 'en', 'safesearch': '2',
}, ac.parametres_recherche({'language': 'en', 'safesearch': '2'})
assert 'config' not in ac.parametres_recherche.__code__.co_varnames, \
    'un réglage admin est encore lu par parametres_recherche'
print('OK  instance embarquée : aucun réglage admin, options du modèle seules')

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

# 5. searxng.py : cookie uniquement pour l'URL locale, aucune bascule admin.
searxng = (PROJ / 'src/open_webui/retrieval/web/searxng.py').read_text(encoding='utf-8')
assert "params['preferences'] = prefs_blob" in searxng
assert 'utiliser_preferences = android_cookies.est_url_locale(query_url)' in searxng
assert 'use_webview_preferences' not in searxng, \
    'ancien interrupteur admin encore présent dans searxng.py'
assert "','.join(kwargs.get('categories', []))" not in searxng
assert "''.join(kwargs.get('categories'" not in searxng, \
    'bug historique de jointure des catégories encore présent'
print('OK  searxng.py : blob conditionnel + jointure des catégories corrigée')

# 6. Config, routeur et outil : plus aucun champ SearXNG embarqué dans l'admin.
config = (PROJ / 'src/open_webui/config.py').read_text(encoding='utf-8')
for cle in ('searxng_safesearch', 'searxng_categories', 'searxng_time_range',
            'searxng_use_webview_preferences', 'searxng_model_options'):
    assert cle not in config, f'clé de config admin encore présente : {cle}'
retrieval = (PROJ / 'src/open_webui/routers/retrieval.py').read_text(encoding='utf-8')
for champ in ('SEARXNG_SAFESEARCH', 'SEARXNG_CATEGORIES', 'SEARXNG_TIME_RANGE',
              'SEARXNG_USE_WEBVIEW_PREFERENCES', 'SEARXNG_MODEL_OPTIONS'):
    assert champ not in retrieval, f'champ WebConfig/routeur encore présent : {champ}'
assert '_searxng_kwargs(options)' in retrieval
builtin = (PROJ / 'src/open_webui/tools/builtin.py').read_text(encoding='utf-8')
for param in ('language', 'safesearch', 'time_range', 'categories'):
    assert f'{param}: Optional[' in builtin, f'option du modèle absente : {param}'
assert 'android_cookies.normaliser_options(' in builtin
assert 'searxng_model_options' not in builtin, \
    'interrupteur admin des options du modèle encore présent'
print('OK  config, routeur et outil : options du modèle toujours actives')

# 7. Frontend : bloc embarqué sans champ + lien /fm, distant avec URL + langue.
patch = (PROJ / 'patches/frontend/12-WebSearch-searxng-preferences.patch').read_text(encoding='utf-8')
assert 'searxngPreferencesLink.label' in patch, 'lien vers /fm absent'
assert ('href="/fm?folder=settings&tab=searxng&sub=engine"' in patch), \
    'lien /fm absent ou sans cible moteur de recherche'
assert "WEB_SEARCH_ENGINE === 'embedded-searxng'" in patch
assert "WEB_SEARCH_ENGINE === 'searxng'" in patch
for champ in ('SEARXNG_SAFESEARCH', 'SEARXNG_CATEGORIES', 'SEARXNG_TIME_RANGE',
              'SEARXNG_USE_WEBVIEW_PREFERENCES', 'SEARXNG_MODEL_OPTIONS'):
    assert champ not in patch, f'champ admin encore proposé pour l’embarqué : {champ}'
web = (PROJ / 'vendor/open-webui/src/lib/components/admin/Settings/WebSearch.svelte'
       ).read_text(encoding='utf-8')
assert 'settings.admin.web.searxngQueryUrl.label' in web, 'champ URL distant absent'
assert 'settings.admin.web.searxngSearchLanguageAllEnEsDeFrEtc.label' in web, \
    'champ langue distant absent'
print('OK  frontend : embarqué = lien /fm, distant = URL + langue')

# 8. i18n : lien /fm présent, anciennes clés des champs supprimées.
for locale in ('en-US', 'fr-FR'):
    data = json.loads((PROJ / f'vendor/open-webui/src/lib/i18n/locales/{locale}/translation.json')
                      .read_text(encoding='utf-8'))
    assert 'settings.admin.web.searxngPreferencesLink.label' in data, \
        f'{locale} : lien /fm non traduit'
    for cle in ('settings.admin.web.searxngPreferences.label',
                'settings.admin.web.searxngPreferences.description',
                'settings.admin.web.searxngSafesearch.label',
                'settings.admin.web.searxngCategories.label',
                'settings.admin.web.searxngTimeRange.label',
                'settings.admin.web.searxngModelOptions.label'):
        assert cle not in data, f'{locale} : clé i18n obsolète encore présente {cle}'
print('OK  i18n (en-US, fr-FR) : lien /fm, clés obsolètes retirées')

print('\nTous les cas P210 sont valides.')
