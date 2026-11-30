"""Validation locale P188/P189 : ascenseur tactile et relais WebSocket stable.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p188.py

P188 — le Shell root et le terminal natif n'offraient aucun défilement local :
la molette est absente sur mobile et la barre xterm est trop fine pour être
attrapée. Les deux terminaux reçoivent des boutons début / page précédente /
page suivante / retour au prompt, une barre plus large et `touch-action`.

P189 — le relais WebSocket (`routers/machines.py`) héritait du délai de lecture
de 300 s d'aiohttp : une session silencieuse était fermée et le client
affichait « Connection interrupted ». Le relais n'a plus de délai de lecture et
entretient la socket par des PING.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P188/P189 — ascenseur tactile et relais WebSocket ===')

fm = (PROJ / 'src/open_webui/android_fm.py').read_text(encoding='utf-8')
for marqueur in ('id="otnav"', 'window.otScroll', 'term.scrollPages',
                 'term.scrollToTop', 'term.scrollToBottom',
                 'touch-action:pan-y', 'width:14px'):
    assert marqueur in fm, 'Shell root : marqueur absent — ' + marqueur
# Les boutons sont du HTML statique : la fonction doit être globale, sinon
# l'attribut onclick ne la voit pas (elle vivrait dans le IIFE).
assert 'function otScroll' not in fm, (
    'otScroll doit être exposé sur window, pas déclaré dans le IIFE')
print('OK  Shell root : défilement local, barre large et geste vertical')

machines = (PROJ / 'src/open_webui/routers/machines.py').read_text(encoding='utf-8')
assert 'heartbeat=30' in machines, 'PING WebSocket absent du relais terminal'
assert 'sock_read=None' in machines, 'délai de lecture encore actif (300 s)'
assert 'total=None, sock_connect=15, sock_read=None' in machines
print('OK  relais terminal : aucun délai de lecture, heartbeat actif')

front = (PROJ / 'patches/frontend/10-XTerminal.svelte.patch').read_text(encoding='utf-8')
for marqueur in ('scrollActions', 'scrollPages(-1)', 'scrollPages(1)',
                 'scrollToTop', 'scrollToBottom', "Début de l'historique",
                 'scrollback: 10000'):
    assert marqueur in front, 'terminal natif : marqueur absent — ' + marqueur
assert '::-webkit-scrollbar' in front
print('OK  terminal natif : boutons de défilement et barre visible')

for patch, marqueur in (
        ('patches/backend/11-android_fm-ot-scroll.patch', 'otScroll'),
        ('patches/backend/38-routers__machines-ws-idle.patch', 'heartbeat=30')):
    contenu = (PROJ / patch).read_text(encoding='utf-8')
    assert marqueur in contenu, '%s : marqueur absent' % patch
print('OK  patchs 11 et 38 présents (source de vérité)')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('id="otnav"', 'heartbeat', 'Page pr'):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur
print('OK  garde-fous APK P188/P189 présents')

print('=== P188/P189 OK ===')
