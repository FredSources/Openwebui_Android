"""OpenWebUI Android — préférences SearXNG lues dans les cookies de la WebView.

Module AJOUTÉ hors amont (P210). L'instance SearXNG embarquée est réglée via
l'iframe `/fm` (`http://127.0.0.1:8888/`) : ses préférences (langue, safe
search, catégories, moteurs activés/désactivés, plugins, jetons) sont des
cookies posés par SearXNG dans la WebView Android. La recherche web du backend
tourne dans le MÊME processus (Chaquopy) mais avec un client aiohttp séparé :
ce module lit le cookie de l'hôte local par le pont Java
`org.openwebui.android.WebViewCookies`, puis l'encode au format officiel
`preferences=` de SearXNG (base64 zlib d'un `urlencode`). C'est le seul format
qui transporte aussi les moteurs et plugins, non exprimables par de simples
paramètres de requête.

Portée volontairement limitée : `est_url_locale()` refuse tout ce qui n'est
pas `127.0.0.1`/`localhost`/`[::1]`. Un SearXNG distant garde donc le
comportement amont, sans cookie et sans pont Java.

Le cookie de l'hôte `127.0.0.1` est PARTAGÉ entre les ports 8080 (UI Open
WebUI) et 8888 (SearXNG) : seuls les noms connus de SearXNG sont retenus, les
cookies d'authentification Open WebUI sont ignorés.
"""

from __future__ import annotations

import base64
import logging
import re
import time
import zlib
from urllib.parse import parse_qsl, unquote, urlencode

log = logging.getLogger(__name__)

# Racine de l'instance embarquée (l'iframe /fm et le backend pointent ici).
LOCAL_SEARXNG_URL = 'http://127.0.0.1:8888/'
_PREFIXES_LOCALES = ('http://127.0.0.1:', 'http://localhost:', 'http://[::1]:')

# Moteurs SearXNG reconnus : l'amont `searxng` (local ou distant) et
# l'alias explicite de l'instance embarquée. Une seule graphie, avec trait
# d'union.
SEARXNG_ENGINES = ('searxng', 'embedded-searxng')
EMBEDDED_SEARXNG_ENGINE = 'embedded-searxng'

# Cookies SearXNG connus : `Preferences.key_value_settings` + moteurs/plugins/
# jetons (searx/preferences.py). Tout le reste est ignoré.
_COOKIES_SEARXNG = frozenset(
    {
        'categories',
        'language',
        'locale',
        'autocomplete',
        'favicon_resolver',
        'image_proxy',
        'method',
        'safesearch',
        'theme',
        'results_on_new_tab',
        'oscar-style',
        'doi_resolver',
        'map_view',
        'search_on_category_select',
        'query_in_title',
        'url_formatting',
        'disabled_engines',
        'enabled_engines',
        'disabled_plugins',
        'enabled_plugins',
        'tokens',
    }
)

# Octets octaux de Werkzeug (« \054 » = virgule dans un cookie entre guillemets).
_OCTAL = re.compile(r'\\([0-7]{3})')
_CACHE_TTL = 2.0
_cache = {'at': 0.0, 'url': '', 'raw': ''}


def est_url_locale(query_url: str) -> bool:
    """Vrai si l'URL vise l'instance SearXNG embarquée (et elle seule)."""
    if not query_url:
        return False
    return query_url.split('/search')[0].startswith(_PREFIXES_LOCALES)


def _lire_cookie(url: str) -> str:
    """Cookie de l'hôte local, lu par le pont Java (cache court)."""
    maintenant = time.monotonic()
    if _cache['url'] == url and maintenant - _cache['at'] < _CACHE_TTL:
        return _cache['raw']

    brut = ''
    try:
        from java import jclass  # type: ignore  # Chaquopy uniquement

        valeur = jclass('org.openwebui.android.WebViewCookies').get(url)
        brut = str(valeur) if valeur else ''
    except Exception as exc:  # hors Android : tests, CI, serveur de bureau
        log.debug('cookies WebView indisponibles : %s', exc)

    _cache.update(at=maintenant, url=url, raw=brut)
    return brut


def _decoder_valeur(valeur: str) -> str:
    """Décode une valeur de cookie telle que la restitue le CookieManager.

    Selon la version d'Android/Chromium, la valeur revient entre guillemets
    avec des octets octaux (`"general\\054news"`) ou déjà dépliée
    (`general\\054news`). On gère les deux, plus le pourcent-encodage.
    """
    valeur = valeur.strip()
    if len(valeur) >= 2 and valeur[0] == valeur[-1] == '"':
        valeur = valeur[1:-1]
    valeur = _OCTAL.sub(lambda m: chr(int(m.group(1), 8)), valeur)
    return unquote(valeur)


def jetons_cookies(url: str = LOCAL_SEARXNG_URL) -> dict[str, str]:
    """Préférences SearXNG connues, extraites du cookie de la WebView."""
    brut = _lire_cookie(url)
    if not brut:
        return {}

    # `parse_cookie` de Werkzeug déplie les guillemets et les octets octaux
    # exactement comme Flask à la lecture — c'est la référence SearXNG.
    try:
        from werkzeug.http import parse_cookie

        paires = parse_cookie(brut)
    except Exception:
        paires = {}
        for morceau in brut.split(';'):
            nom, sep, valeur = morceau.strip().partition('=')
            if sep:
                paires[nom] = valeur

    jetons = {}
    for nom, valeur in paires.items():
        if nom in _COOKIES_SEARXNG:
            jetons[nom] = _decoder_valeur(valeur)
    return jetons


def preferences_param(url: str = LOCAL_SEARXNG_URL) -> str | None:
    """Paramètre `preferences=` SearXNG (base64 zlib) ou `None`."""
    jetons = jetons_cookies(url)
    if not jetons:
        return None
    try:
        return base64.urlsafe_b64encode(
            zlib.compress(urlencode(jetons).encode('utf-8'))
        ).decode('ascii')
    except Exception as exc:
        log.warning('encodage des préférences SearXNG impossible : %s', exc)
        return None


def decoder_preferences(blob: str) -> dict[str, str]:
    """Inverse de `preferences_param` — utilisé par les tests et le diagnostic."""
    return dict(parse_qsl(zlib.decompressobj().decompress(
        base64.urlsafe_b64decode(blob), 16 * 1024).decode('ascii'),
        keep_blank_values=True))


def invalider_cache() -> None:
    """Force une relecture au prochain appel (ex. après un enregistrement)."""
    _cache.update(at=0.0, url='', raw='')


def normaliser_options(
    language=None, safesearch=None, time_range=None, categories=None
) -> dict:
    """Options ponctuelles du modèle, validées et normalisées (P209/P210).

    Les modèles produisent volontiers des formes proches de la cible (niveau
    entier, plage en majuscules, catégories en liste) : on accepte ces formes
    et on ne transmet que des valeurs sûres. Une valeur invalide est ignorée
    (repli sur le réglage admin ou le cookie).
    """
    options: dict[str, str] = {}
    if language:
        valeur = str(language).strip()
        if valeur in ('all', 'auto') or (
            len(valeur) <= 10 and all(c.isalnum() or c in '-_' for c in valeur)
        ):
            options['language'] = valeur
    if safesearch is not None:
        valeur = str(safesearch).strip()
        if valeur in ('0', '1', '2'):
            options['safesearch'] = valeur
    if time_range:
        valeur = str(time_range).strip().lower()
        if valeur in ('day', 'week', 'month', 'year'):
            options['time_range'] = valeur
    if categories:
        if isinstance(categories, str):
            categories = categories.split(',')
        retenues = []
        for item in categories:
            item = str(item).strip().lower()
            if item and len(item) <= 24 and all(
                c.isalnum() or c in ' -_' for c in item
            ):
                retenues.append(item)
        if retenues:
            options['categories'] = ','.join(retenues)
    return options


def parametres_recherche(config: dict, options: dict | None = None) -> dict:
    """Paramètres SearXNG de l'instance embarquée (P210).

    Priorité : option ponctuelle du modèle > réglage admin > préférence de
    l'iframe `/fm` (cookie, appliqué par ``search_searxng``) > repli amont.
    Une valeur vide ou ``auto`` délègue au cookie / au repli.

    ``config`` est le dictionnaire de configuration d'Open WebUI (clés
    ``web.search.searxng_*``) ; ``options`` les choix ponctuels du modèle.
    """
    kwargs = {
        'language': config['web.search.searxng_language'],
        'safesearch': config['web.search.searxng_safesearch'],
        'categories': config['web.search.searxng_categories'],
        'time_range': config['web.search.searxng_time_range'],
        'use_webview_preferences': config['web.search.searxng_use_webview_preferences'],
    }
    for cle in ('language', 'safesearch', 'categories', 'time_range'):
        valeur = (options or {}).get(cle)
        if valeur not in (None, ''):
            kwargs[cle] = valeur
    return kwargs
