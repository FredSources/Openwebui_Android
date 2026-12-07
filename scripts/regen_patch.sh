#!/usr/bin/env bash
# regen_patch.sh — régénère un patch backend à l'identique de l'arbre src/ courant.
#
# Usage : scripts/regen_patch.sh <fichier.patch> <chemins dans open_webui>...
#   ex. : scripts/regen_patch.sh patches/backend/25-socket__main.py.patch socket/main.py
#
# Le patch produit est le diff exact entre la source vierge du submodule
# (vendor/open-webui/backend/open_webui) et l'arbre reconstruit src/open_webui.
# Il s'applique donc sans décalage de contexte (« fuzz ») : un patch reporté à
# la main d'une version amont à l'autre finit par s'appliquer avec du fuzz, ce
# que `patch` signale en laissant des fichiers .orig à côté de la cible.
#
# garde-fous :
#   - le fichier ciblé par le patch existant doit être celui qu'on régénère ;
#   - un fichier redevenu identique à l'amont n'est pas écrit : le patch n'a
#     plus de raison d'exister, le script le signale et sort en erreur.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$PROJ/AGENTS.md" ] || { echo "refus de tourner hors racine projet"; exit 1; }
export GIT_CONFIG_GLOBAL=/dev/null

[ $# -ge 2 ] || { echo "usage : $0 <fichier.patch> <chemins dans open_webui>..."; exit 2; }
PATCH="$1"; shift
[ -f "$PATCH" ] || { echo "patch absent : $PATCH"; exit 1; }
AMONT="$PROJ/vendor/open-webui/backend/open_webui"
FORK="$PROJ/src/open_webui"

T=$(mktemp -d "${TMPDIR:-/tmp}/opencode-regen-patch.XXXXXX")
trap 'rm -rf "$T"' EXIT

# Les chemins des patchs sont relatifs à open_webui/ (apply_patches.sh les
# applique avec `-p1` depuis src/open_webui) : l'arbre temporaire reproduit
# cette racine, sans niveau open_webui/ supplémentaire.
for rel in "$@"; do
  [ -f "$AMONT/$rel" ] || { echo " absent de l'amont : $rel"; exit 1; }
  [ -f "$FORK/$rel" ] || { echo " absent de src/open_webui (régénérer d'abord) : $rel"; exit 1; }
  mkdir -p "$T/a/$(dirname "$rel")" "$T/b/$(dirname "$rel")"
  cp "$AMONT/$rel" "$T/a/$rel"
  cp "$FORK/$rel" "$T/b/$rel"
done

cibles_patch=$(grep -E '^\+\+\+ b/' "$PATCH" | sed 's#^+++ b/##' | sort)
cibles_new=$(cd "$T/b" && find . -type f | sed 's#^\./##' | sort)
if [ "$cibles_patch" != "$cibles_new" ]; then
  echo "cible du patch et fichier à régénérer différents :"
  echo "  patch : $cibles_patch"
  echo "  demandé : $cibles_new"
  exit 1
fi

# Un fichier redevenu identique à l'amont n'est pas décrit ; si plus aucun
# fichier ne diffère, le patch n'a plus d'objet.
: > "$T/nouveau.patch"
for rel in "$@"; do
  if cmp -s "$T/a/$rel" "$T/b/$rel"; then
    echo " identique à l'amont : $rel"
    continue
  fi
  {
    echo "diff --git a/$rel b/$rel"
    echo "--- a/$rel"
    echo "+++ b/$rel"
    diff -u "$T/a/$rel" "$T/b/$rel" | tail -n +3 || true
  } >> "$T/nouveau.patch"
done

if [ ! -s "$T/nouveau.patch" ]; then
  echo "identique à l'amont : $cibles_new — le patch $PATCH n'a plus d'objet, à supprimer"
  exit 1
fi
cp "$T/nouveau.patch" "$PATCH"
echo "régénéré : $PATCH ($(grep -c '^@@' "$PATCH") hunk(s), $cibles_new)"
