"""Validation locale P218 : manage_model — méthode delete.

Usage : .venv313/bin/python3 scripts/test_p218.py

Vérifie que l'outil manage_model accepte la méthode `delete` (id requis,
suppression via le routeur delete_model_by_id avec les mêmes contrôles
d'accès), que les méthodes existantes restent présentes et que le patch
backend 28 contient bien le correctif.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P218 — manage_model : suppression d’un modèle ===')

builtin = (PROJ / 'src/open_webui/tools/builtin.py').read_text(encoding='utf-8')
start = builtin.index('async def manage_model(')
end = builtin.index('\n\n\n', start)
body = builtin[start:end]
assert "Literal['view', 'create', 'update', 'delete']" in body, 'méthode delete absente du Literal'
assert 'delete_model_by_id' in body and 'ModelIdForm' in body, 'appel delete_model_by_id absent'
assert "if method == 'delete'" in body, 'branche delete absente'
assert "if method == 'delete' and not id:" in body, 'id requis pour delete absent'
assert 'id is required to delete a model' in body
assert 'delete: remove the model' in body, 'docstring de l’outil sans delete'
for m in ("'view'", "'create'", "'update'"):
    assert m in body, f'méthode existante disparue : {m}'
patch = (PROJ / 'patches/backend/28-tools__builtin.py.patch').read_text(encoding='utf-8')
assert 'delete_model_by_id' in patch and "'delete'" in patch
print('OK  manage_model : méthode delete + garde-fou id requis + patch 28')
print('\nTous les cas P218 sont valides.')
