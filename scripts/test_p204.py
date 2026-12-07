"""Validation statique P204 : le redimensionnement du terminal n'est pas un outil du modèle.

Usage : .venv313/bin/python3 scripts/test_p204.py

Contexte : Open WebUI construit les outils d'une machine à partir de son schéma
OpenAPI. La route interne `/api/terminals/user/resize` (ajoutée par le patch
Android pour l'iframe `/fm`) y figurait donc comme outil `resize_user_terminal`.
Quand le modèle l'appelait sans terminal de chat ouvert, Open Terminal répondait
404 « No connected user shell ». L'opération reste servie (l'iframe l'utilise)
mais est masquée du schéma : `include_in_schema=False`.

Le test dynamique du schéma est joué par `scripts/test_p178.py` (serveur réel) ;
ce test-ci est volontairement sans dépendance, pour la suite rapide de la CI.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
PATCH = PROJ / 'patches/open-terminal/02-android-proot-main.patch'
SOURCE = PROJ / 'src/open_terminal/main.py'

print('=== P204 — resize interne, hors des outils du modèle ===')

patch = PATCH.read_text(encoding='utf-8')
assert 'P204' in patch, 'décision absente du patch'
assert ('@app.post("/api/terminals/user/resize", operation_id="resize_user_terminal", '
        'dependencies=[Depends(verify_api_key)], include_in_schema=False)') in patch, \
    'resize exposé dans le schéma par le patch'
print('OK  patch : route de redimensionnement masquée du schéma (include_in_schema=False)')

source = SOURCE.read_text(encoding='utf-8')
assert 'P204' in source, 'source générée non régénérée (lancer scripts/apply_patches.sh)'
assert ('@app.post("/api/terminals/user/resize", operation_id="resize_user_terminal", '
        'dependencies=[Depends(verify_api_key)], include_in_schema=False)') in source, \
    'resize exposé dans le schéma par la source générée'
print('OK  source générée : route présente mais hors schéma')

# Les deux outils légitimes du modèle (lire le terminal de l'utilisateur, lui
# envoyer une saisie) doivent rester dans le schéma, sinon la fonctionnalité
# disparaît des machines.
for operation in ('read_user_terminal', 'send_user_terminal_input'):
    ligne = next((l for l in source.splitlines() if f'operation_id="{operation}"' in l), None)
    assert ligne is not None, f'route absente : {operation}'
    assert 'include_in_schema=False' not in ligne, f'{operation} ne doit pas être masqué'
print('OK  read_user_terminal et send_user_terminal_input restent exposés')

test178 = (PROJ / 'scripts/test_p178.py').read_text(encoding='utf-8')
assert "'/api/terminals/user/resize' not in chemins" in test178, \
    'garde-fou dynamique du schéma absent de test_p178'
docs = (PROJ / 'docs/maintenance.typ').read_text(encoding='utf-8')
assert 'P204' in docs, 'documentation non mise à jour'
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P204' in journal, 'décision non journalisée'
print('OK  garde-fou dynamique, documentation et journal à jour')

print('\nTous les cas P204 sont valides.')
