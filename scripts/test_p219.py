"""Validation locale P219 : search_tools résilient (repli BM25 local).

Usage : .venv313/bin/python3 scripts/test_p219.py

Contexte : `search_tools` renvoyait au modèle `{"error": "…could not be
reached."}` dès que le moteur configuré (decisions API, structured outputs,
embeddings) échouait de façon transitoire (réseau, API indisponible, modèle
non configuré) → le modèle rapportait des « défaillances temporaires ».

Correctif :
- `utils/tool_search.py` : repli automatique sur le classement local BM25
  (déterministe, sans réseau) quand le moteur distant lève ToolSearchError,
  avec trace `logger.warning(... falling back to bm25)` ;
- `tools/builtin.py::search_tools` : accès __metadata__ défensif (plus de
  KeyError en rejeu direct) et message clair si aucun outil différé.

Vérifie la présence du correctif dans l'arbre src/ et dans les patchs
backend 28 (builtin) et 40 (tool_search), et que les moteurs distants restent
utilisés tant qu'ils ne lèvent pas d'erreur.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P219 — search_tools : repli BM25 sur défaillance du moteur distant ===')

tool_search = (PROJ / 'src/open_webui/utils/tool_search.py').read_text(encoding='utf-8')
# logger présent
assert 'logger = logging.getLogger(__name__)' in tool_search, 'logger absent de tool_search.py'
# repli BM25 dans rank_deferred_tools
assert 'falling back to bm25' in tool_search, 'message de repli absent'
assert 'logger.warning' in tool_search, 'trace serveur absente'
start = tool_search.index('async def rank_deferred_tools(')
body = tool_search[start:]  # dernière fonction du module : jusqu'à la fin du fichier
assert 'except ToolSearchError as error:' in body, 'sans except ToolSearchError'
assert 'search_deferred_tools(query, candidates, count)' in body, 'repli bm25 absent'
# les moteurs distants restent bien appelés en premier
assert "'decisions', 'structured_outputs'" in body, 'moteurs distants disparus'
assert 'search_tools_with_embeddings' in body, 'moteur embeddings disparu'
# l'erreur embeddings reste générique avant le repli
assert 'Embedding search failed. Check the Documents embedding settings.' in body
assert "raise ToolSearchError('Unknown tool search engine" in body, 'moteur inconnu non géré'

builtin = (PROJ / 'src/open_webui/tools/builtin.py').read_text(encoding='utf-8')
start = builtin.index('async def search_tools(')
end = builtin.index('\n\n\n', start)
body = builtin[start:end]
assert 'metadata = __metadata__ or {}' in body, 'accès __metadata__ non défensif'
assert 'metadata.get(\'tools\')' in body or 'metadata.get("tools")' in body, 'tools non défensif'
assert 'metadata.get(\'deferred_tools\')' in body or 'metadata.get("deferred_tools")' in body
assert 'No deferred tools are available to search.' in body, 'message candidats vides absent'
assert 'rank_deferred_tools(' in body, 'repli appelé en dernier recours'
assert "except ToolSearchError as error:" in body, 'erreur sûre renvoyée au modèle'

patch40 = (PROJ / 'patches/backend/40-utils__tool_search.py.patch').read_text(encoding='utf-8')
assert 'falling back to bm25' in patch40 and 'logger = logging' in patch40, 'patch 40 incomplet'
patch28 = (PROJ / 'patches/backend/28-tools__builtin.py.patch').read_text(encoding='utf-8')
assert 'No deferred tools are available to search.' in patch28, 'patch 28 sans durcissement search_tools'
assert 'metadata = __metadata__ or {}' in patch28, 'patch 28 sans accès défensif'

print('OK  tool_search : repli BM25 (décisions / structured_outputs / embeddings) + trace serveur')
print('OK  search_tools : __metadata__ défensif + message candidats vides')
print('OK  patchs 28 et 40 à jour')
print('\nTous les cas P219 sont valides.')
