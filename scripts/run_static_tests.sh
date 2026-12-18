#!/usr/bin/env bash
# run_static_tests.sh — suite « rapide » des tests de garde-fous.
#
# Ce sont les tests qui n'ont besoin d'aucune dépendance Python externe
# (PyYAML excepté, installée par le lanceur) : ils vérifient la chaîne de
# patchs, les fichiers du fork, les contrôles de l'APK et la source unique de
# version. Ils tournent donc dans la CI juste après `apply_patches.sh`, avant
# le build — un patch cassé ou une version oubliée s'arrête là.
#
# La suite COMPLÈTE (40 tests, environ 13 min) exige en plus les dépendances
# d'Open WebUI (fastapi, sqlalchemy, PIL…) et parfois un serveur local ; elle
# reste locale : `.venv313/bin/python3 scripts/test_*.py`.
#
# Usage : scripts/run_static_tests.sh
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$PROJ/AGENTS.md" ] || { echo "refus de tourner hors racine projet"; exit 1; }
cd "$PROJ"

PYTHON="${PYTHON:-}"
[ -n "$PYTHON" ] || PYTHON="$PROJ/.venv313/bin/python3"
[ -x "$PYTHON" ] || PYTHON="$(command -v python3)" || { echo "python3 requis"; exit 1; }
"$PYTHON" -c 'import yaml' 2>/dev/null || "$PYTHON" -m pip install -q pyyaml
# Les tests y écrivent leurs répertoires temporaires (choix du projet, voir la
# règle d'isolation) : le dossier doit exister — absent d'un runner de CI neuf.
mkdir -p /tmp/opencode

TESTS="
test_p154
test_p158
test_p163
test_p170
test_p171
test_p175
test_p179
test_p180
test_p181
test_p182
test_p183
test_p187
test_p188
test_p190
test_p191
test_p193
test_p199
test_p200
test_p201
test_p202
test_p204
test_p205
test_p207
test_p210
test_p211
test_p218
test_p219
"

echec=0
for t in $TESTS; do
  if "$PYTHON" "scripts/$t.py" > "/tmp/$t.out" 2>&1; then
    echo "OK      $t"
  else
    echo "ÉCHEC   $t (voir /tmp/$t.out)"
    tail -12 "/tmp/$t.out"
    echec=$((echec+1))
  fi
done

echo "---"
if [ "$echec" -gt 0 ]; then
  echo "bilan : $echec test(s) en échec sur $(echo $TESTS | wc -w)"
  exit 1
fi
echo "bilan : $(echo $TESTS | wc -w) tests verts"
