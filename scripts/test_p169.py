"""Validation locale P169 : bouton Actualiser, reprise de page et storage.

Usage : .venv313/bin/python3 scripts/test_p169.py

Couvre trois points remontés sur appareil après P168 :
- le sous-onglet « Moteur de recherche » n'avait aucun moyen de recharger la
  page après un redémarrage de l'application ;
- « Redémarrer l'application » retombait sur le chat (P200 : la relance
  explicite reprend la page courante via `resume_url`, alors qu'un lancement
  à froid repart désormais sur l'interface Open WebUI) ;
- aucun dossier « storage » n'était créé pour le mini-Debian.

Aucun serveur n'est ouvert : les pages sont rendues directement via ASGI.
"""
import asyncio
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='p169-', dir='/tmp/opencode'))
os.environ.update(
    # comme android_main._prepare_env (P203) : base vectorielle locale
    VECTOR_DB="local",
    # piège amont : open_webui.config vide STATIC_DIR à l’import et le
    # repopule depuis le build frontend — l’isoler protège src/open_webui/static.
    STATIC_DIR=str(TMP / "static"),
    WEBUI_SECRET_KEY='test-local-p169', HOME=str(TMP),
    DATA_DIR=str(TMP / 'data'), UPLOAD_DIR=str(TMP / 'uploads'),
    TMPDIR=str(TMP / 'tmp'), DATABASE_URL=f"sqlite:///{TMP}/db.sqlite3",
)
for sous in ('tmp', 'data'):
    (TMP / sous).mkdir(parents=True, exist_ok=True)
sys.path = [
    str(PROJ / 'src'),
    str(PROJ / 'app/src/main/python'),
] + [p for p in sys.path if p not in ('', str(PROJ))]

print('=== P169 — Actualiser, redémarrage et storage mini-Debian ===')

import android_main as am  # noqa: E402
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


def rendre(query: bytes) -> str:
    route = next(r for r in app.routes if getattr(r, 'path', None) == '/fm')

    class Utilisateur:
        id = 'p169-utilisateur-test'
        role = 'admin'
        email = 'p169@example.invalid'

    scope = {'type': 'http', 'method': 'GET', 'path': '/fm',
             'query_string': query, 'headers': [], 'scheme': 'http',
             'server': ('testserver', 80)}
    reponse = asyncio.run(route.endpoint(Request(scope), Utilisateur()))
    assert reponse.status_code == 200
    return reponse.body.decode('utf-8')


pages = {
    'owui': rendre(b'folder=settings&tab=owui'),
    'searxng': rendre(b'folder=settings&tab=searxng'),
    'engine': rendre(b'folder=settings&tab=searxng&sub=engine'),
    'ot': rendre(b'folder=settings&tab=ot_service'),
}

moteur = pages['engine']
assert 'id="sx-frame"' in moteur, 'iframe du moteur sans identifiant : Actualiser ne peut pas la recharger'
assert 'id="sx-refresh"' in moteur
assert 'onclick="fmRefreshSx()"' in moteur
assert 'function fmRefreshSx()' in moteur
assert 'f.src="http://127.0.0.1:8888/?_="+Date.now();' in moteur, \
    'rechargement sans cache-buster : la page resterait figée'
assert '⏳ Actualisation…' in moteur
assert 'sx-refresh-msg' in moteur, 'aucun retour visuel du rechargement'
assert '<iframe class="sxframe" src=' not in moteur, \
    'ancienne iframe non identifiée encore présente'
print('OK  Moteur de recherche : bouton Actualiser + retour visuel + cache-buster')

assert '/root/work' in pages['ot']
# P194 (contrôle évolué, justification journalisée le 2026-12-01) : l'onglet
# Service documente que work vit DANS le conteneur (aucun dossier externe
# monté) — l'ancien dossier minidebian/storage a été supprimé. P200 : la
# vérification portait encore sur /root/storage, disparu depuis P194.
assert 'aucun dossier externe monté' in pages['ot'] and 'confinement P194' in pages['ot'], \
    'le work n est pas documenté comme vivant dans le rootfs (P194)'
print('OK  Service Open Terminal : chemin du work /root/work dans le rootfs')

node = shutil.which('node')
assert node, 'node requis pour valider la syntaxe JavaScript'
blocs = 0
for nom, html in pages.items():
    for i, bloc in enumerate(re.findall(r'<script(?:\s[^>]*)?>([\s\S]*?)</script>', html)):
        if not bloc.strip():
            continue
        fichier = TMP / f'{nom}-{i}.js'
        fichier.write_text(bloc, encoding='utf-8')
        resultat = subprocess.run([node, '--check', str(fichier)],
                                  capture_output=True, text=True)
        assert resultat.returncode == 0, f'{nom} : JS invalide — {resultat.stderr}'
        blocs += 1
assert blocs >= 3, f'seulement {blocs} blocs JS contrôlés'
print(f'OK  node --check : {blocs} blocs JavaScript valides')

java = (PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java').read_text(
    encoding='utf-8')
# P200 — lancement à froid = interface Open WebUI ; seule la relance explicite
# (« Redémarrer l'application ») reprend la page courante via `resume_url`.
assert 'resume_url' in java, 'aucune reprise de page après redémarrage explicite'
assert '.getString("resume_url", APP_URL)' in java, \
    'le lancement à froid ne repart pas sur Open WebUI'
assert 'putString("resume_url", courant)' in java, \
    '« Redémarrer l’application » ne mémorise pas la page courante'
assert 'putString("last_fm_url"' not in java and 'getString("last_fm_url"' not in java, \
    'la dernière page /fm est encore restaurée au lancement (P200)'
assert '.remove("last_fm_url")' in java, \
    'l’ancienne clé /fm n’est plus purgée au changement de version'
assert 'ensureMiniDebianStorage()' in java
# P194 (contrôle évolué, justification journalisée le 2026-12-01) : le storage
# ne s'appuie plus sur dataHome (dossier externe) ; le fallback Java pointe le
# storage DANS le rootfs, cohérent avec OPENWEBUI_ANDROID_STORAGE côté Python.
assert 'return MiniDebianStorage.get(this)' in java
assert 'proot-distro/containers/minidebian/rootfs/root"' in java, \
    'le fallback Java ne pointe plus le home dans le rootfs (P194)'
assert 'new java.io.File(dataHome, "minidebian")' in java, \
    'la purge de l’ancienne copie externe minidebian (P167) a régressé'
assert 'android.system.Os.chmod(binaire.getAbsolutePath(), 0700)' in java, \
    'les droits ne suivent pas la méthode Termux (Os.chmod 0700)'
assert 'chmodProot(deja)' in java and 'chmodProot(proot)' in java, \
    'le chmod n’est pas réappliqué sur les deux chemins (rapide et extraction)'
print('OK  Java : lancement à froid sur Open WebUI + reprise après redémarrage explicite + storage + chmod Termux 0700 sur les deux chemins')

source = (PROJ / 'app/src/main/python/android_main.py').read_text(encoding='utf-8')
assert 'def _port_actif(' in source
assert "'open_terminal': 'actif' if _port_actif(OPEN_TERMINAL_PORT) else 'arrêt'" in source, \
    'l’état du service affiché ne vient pas du port réel'
assert 'os.environ["OPENWEBUI_ANDROID_STORAGE"] = str(storage)' not in source, \
    'l’ancienne variable de storage externe (P194) est revenue'
# P194 (contrôle évolué, justification journalisée le 2026-12-01) : la zone de
# travail vit DANS le rootfs (rootfs/root/work) ; l'ancien storage séparé a
# disparu. P200 : la vérification portait encore sur rootfs/root/storage.
assert 'work = rootfs / "root" / "work"' in source
assert '_purge_rootfs_sauf_work(rootfs, rootfs / "root" / "work")' in source
assert '_ot_actif = False' in source
print('OK  android_main : état mesuré sur le port, storage et reset du thread')

# Comportement réel du sondage : port ouvert puis fermé.
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as serveur:
    serveur.bind(('127.0.0.1', 0))
    serveur.listen(1)
    port = serveur.getsockname()[1]
    assert am._port_actif(port) is True, 'un port à l’écoute est déclaré arrêté'
assert am._port_actif(port) is False, 'un port fermé est déclaré actif'
print('OK  _port_actif : vrai si le port répond, faux après fermeture')

runner = (PROJ / 'src/open_terminal/utils/runner.py').read_text(encoding='utf-8')
# P194/P200 — la zone partagée est /root/work (le storage séparé a disparu) ;
# le bind extérieur n'est posé que si le work n'est pas déjà dans le rootfs.
assert '_ANDROID_WORK = os.environ.get("OPENWEBUI_ANDROID_WORK", "")' in runner
assert 'prefix[4:4] = ["-b", f"{_ANDROID_WORK}:/root/work"]' in runner
assert '_dans_rootfs(_ANDROID_WORK)' in runner
assert 'P169 proot non exécutable après chmod' in runner
assert '_allog.journal("open_terminal", _detail, "ERROR")' in runner
print('OK  runner : bind /root/work (confinement P194) + journal direct du refus d’exécution')

# P203 : le code /fm n'est plus livré en patchs empilés mais en fichier du
# fork (patches/complements/open_webui/android_fm.py) — même garantie de
# reconstruction, et le texte P194 reste versionné.
fm = (PROJ / 'patches/complements/open_webui/android_fm.py').read_text(encoding='utf-8')
assert 'fmRefreshSx' in fm and 'confinement P194' in fm, \
    'le texte P169/P194 n est pas versionné (reconstruction perdue)'
print('OK  android_fm.py (complément) versionné (texte P169/P194)')

print('Tous les cas P169 sont valides.')
