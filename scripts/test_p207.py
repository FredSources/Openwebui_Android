"""Validation P207 : `update_memory`/replace ne doit plus effacer le `path`.

Usage : .venv313/bin/python3 scripts/test_p207.py

Bug constaté sur appareil (campagnes des 2026-12-08 et 2026-12-09) :
`update_memory` avec une opération `replace` SANS `path` réécrivait
`path = NULL`. La mémoire restait visible dans `list_memories` mais devenait
introuvable via `read_memory_path` / `list_memory_paths` : une mémoire
orpheline, « à demi supprimée ».

Cause racine : `validate_memory_operations` faisait `operation.model_dump()`,
qui matérialise TOUS les champs du modèle Pydantic — donc `path: None` même
quand le client ne l'a pas fourni. `apply_memory_operations` teste ensuite
`if 'path' in operation` et écrasait le chemin existant.

Correctif : `model_dump(exclude_unset=True)` distingue enfin « path absent »
(conserver le chemin) de « path: "" / null » (effacer le chemin). Le
comportement est vérifié de bout en bout sur une base SQLite temporaire.

Le test est aussi un garde-fou statique : la suite rapide
(`run_static_tests.sh`) exécute les contrôles de patch même si les dépendances
d'Open WebUI ne sont pas installées ; le test comportemental est alors ignoré.
"""
import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

print('=== P207 — update_memory/replace conserve le path ===')

# ---------------------------------------------------------------------------
# 1. Garde-fous statiques (toujours exécutés, sans dépendance)
# ---------------------------------------------------------------------------
patch = (PROJ / 'patches/backend/30-utils__memory.py.patch').read_text(encoding='utf-8')
source = (PROJ / 'src/open_webui/utils/memory.py').read_text(encoding='utf-8')

assert 'exclude_unset=True' in patch, 'patch : exclude_unset absent'
assert 'exclude_unset=True' in source, 'src : exclude_unset absent'
assert "if 'path' in op:" in source, 'src : garde « path fourni » absente'
assert 'P207' in patch, 'patch : référence P207 absente'
assert 'model_dump()' not in source.split('def validate_memory_operations', 1)[1].split('\ndef ', 1)[0], \
    'src : un model_dump() complet subsiste dans validate_memory_operations'
print('OK  correctif présent dans le patch et dans src/ (exclude_unset + garde path)')

# ---------------------------------------------------------------------------
# 2. Test comportemental (nécessite les dépendances d'Open WebUI)
# ---------------------------------------------------------------------------
TMP = Path(tempfile.mkdtemp(prefix='p207-', dir='/tmp/opencode'))
os.environ.update(
    VECTOR_DB='local',
    STATIC_DIR=str(TMP / 'static'),
    WEBUI_SECRET_KEY='test-local-p207',
    HOME=str(TMP),
    DATA_DIR=str(TMP / 'data'),
    UPLOAD_DIR=str(TMP / 'uploads'),
    TMPDIR=str(TMP / 'tmp'),
    DATABASE_URL=f'sqlite:///{TMP}/db.sqlite3',
)
for _d in ('tmp', 'data', 'uploads', 'static'):
    (TMP / _d).mkdir(parents=True, exist_ok=True)
sys.path = [str(PROJ / 'src')] + [p for p in sys.path if p not in ('', str(PROJ))]

try:
    from open_webui.routers.memories import UpdateMemoriesForm
    from open_webui.utils.memory import validate_memory_operations
    from open_webui.internal.db import Base, engine
    from open_webui.models.memories import Memories  # noqa: F401 — enregistre la table

    DEPENDANCES = True
except Exception as e:  # dépendances absentes : la CI rapide s'arrête au statique
    print(f'IGNORÉ  test comportemental (dépendances Open WebUI indisponibles : {type(e).__name__})')
    DEPENDANCES = False

if DEPENDANCES:

    def valider(operations):
        return validate_memory_operations(UpdateMemoriesForm(operations=operations))

    # 2a — validation : « path absent » ne doit pas devenir « path: None ».
    sans_path = valider([{'action': 'replace', 'id': 'id-x', 'content': 'contenu'}])
    assert 'path' not in sans_path[0], f"path injecté à tort : {sans_path[0]}"

    path_vide = valider([{'action': 'replace', 'id': 'id-x', 'content': 'contenu', 'path': ''}])
    assert 'path' in path_vide[0] and path_vide[0]['path'] is None, \
        f'path: "" doit produire path=None (effacement explicite) : {path_vide[0]}'

    path_plein = valider(
        [{'action': 'replace', 'id': 'id-x', 'content': 'contenu', 'path': '/projets//alpha/'}]
    )
    assert path_plein[0]['path'] == 'projets/alpha', f'path non normalisé : {path_plein[0]}'

    add_sans_path = valider([{'action': 'add', 'content': 'contenu'}])
    assert add_sans_path[0].get('path') is None, f'add sans path altéré : {add_sans_path[0]}'
    print('OK  validation : path absent conservé, path vide effacé, path normalisé')

    # 2b — bout en bout : une vraie mémoire, un vrai replace sans path.
    Base.metadata.create_all(engine)

    async def scenario():
        memoire = await Memories.insert_new_memory(
            'user-p207', 'ancien contenu', memory_type='user', path='projets/alpha'
        )
        assert memoire is not None and memoire.path == 'projets/alpha'

        # replace SANS path : le chemin existant doit survivre (le bug).
        ops = valider([{'action': 'replace', 'id': memoire.id, 'content': 'nouveau contenu'}])
        resultat = await Memories.apply_memory_operations('user-p207', ops)
        apres = resultat[0]['memory']
        assert apres.path == 'projets/alpha', f'path perdu après replace : {apres.path!r}'
        assert apres.content == 'nouveau contenu'

        # replace avec path: "" : effacement explicite, toujours possible.
        ops = valider([{'action': 'replace', 'id': memoire.id, 'content': 'contenu 2', 'path': ''}])
        resultat = await Memories.apply_memory_operations('user-p207', ops)
        assert resultat[0]['memory'].path is None, 'path: "" doit effacer le chemin'

        # replace avec un nouveau path : déplacement explicite.
        ops = valider(
            [{'action': 'replace', 'id': memoire.id, 'content': 'contenu 3', 'path': 'projets/beta'}]
        )
        resultat = await Memories.apply_memory_operations('user-p207', ops)
        assert resultat[0]['memory'].path == 'projets/beta', 'path fourni non appliqué'

    asyncio.run(scenario())
    print('OK  bout en bout : replace sans path conserve, path vide efface, path fourni déplace')

shutil.rmtree(TMP, ignore_errors=True)

# ---------------------------------------------------------------------------
# 3. Traçabilité (documentation et journal)
# ---------------------------------------------------------------------------
docs = (PROJ / 'docs/maintenance.typ').read_text(encoding='utf-8')
journal = (PROJ / 'journal.md').read_text(encoding='utf-8')
assert 'P207' in docs, 'documentation non mise à jour (docs/maintenance.typ)'
assert 'P207' in journal, 'décision non journalisée (journal.md)'
print('OK  documentation et journal à jour')

print('\nTous les cas P207 sont valides.')
