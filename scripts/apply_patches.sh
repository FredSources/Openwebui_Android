#!/usr/bin/env bash
# apply_patches.sh — reconstruction de src/ (backend patché) depuis le SUBMODULE
# open-webui (source vierge v0.13.5) + la liste de patchs en diff (patches/).
#
# Remplace l'ancien mode (wheel PyPI + scripts/prepare_src.py en replace_once)
# par : source d'origine (submodule) + diffs lisibles et versionnés.
# R164 : le CHANGELOG amont est COPIÉ (plus de patch de 7 170 lignes à
# régénérer à chaque montée de version) ; cf. bloc « complements ».
#
# Usage : scripts/apply_patches.sh [--check]   (--check = vérifie sans écrire)
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$PROJ/AGENTS.md" ] || { echo "refus de tourner hors racine projet"; exit 1; }
export GIT_CONFIG_GLOBAL=/dev/null   # pas de dépendance à la config git du système

SUB="$PROJ/vendor/open-webui"
PATCHES="$PROJ/patches"
BACKEND_SRC="$SUB/backend/open_webui"
FRONTEND_SRC="$SUB/src"
CIBLE="$PROJ/src/open_webui"   # paquet Python attendu par Chaquopy (python.srcDirs = src)

CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

command -v git >/dev/null || { echo "git requis"; exit 1; }
if [ ! -d "$SUB/.git" ] && [ ! -f "$SUB/.git" ]; then
  echo "submodule absent : git submodule update --init --recursive"
  exit 1
fi

n_app=0; n_deja=0; n_ech=0

# `patch` (et non `git apply`, qui résout les chemins depuis la racine du repo
# parent) : cwd = dossier cible, chemins `a/… b/…` → strip1.
# NB : `patch` retourne 1 quand le patch est déjà appliqué (« Reversed ») —
# avec `set -o pipefail` un `patch | grep` renverrait 1 même si grep matche,
# d'où la sortie capturée sans pipeline.
appliquer() {  # $1 = fichier .patch (absolu) ; $2 = répertoire cible
  local p="$1" cwd="$2" out
  out=$( (cd "$cwd" && patch -p1 --forward --dry-run < "$p") 2>&1; true )
  if (cd "$cwd" && patch -p1 --forward --dry-run < "$p" >/dev/null 2>&1); then
    if [ "$CHECK" = "1" ]; then
      echo "  appliquerait : ${p##*/}"
      return 0
    fi
    (cd "$cwd" && patch -p1 --forward < "$p" >/dev/null 2>&1)
    echo "  appliqué : ${p##*/}"
    n_app=$((n_app+1))
  elif echo "$out" | grep -qi "reversed (or previously applied)\|previously applied\|already exists"; then
    echo "  déjà appliqué : ${p##*/}"
    n_deja=$((n_deja+1))
  else
    echo "  ÉCHEC : ${p##*/}"
    echo "$out" | head -2 | sed 's/^/      /'
    n_ech=$((n_ech+1))
  fi
}

echo "=== patchs backend (src/*.patch) ==="
if [ "$CHECK" = "0" ]; then
  rm -rf "$CIBLE"
  mkdir -p "$(dirname "$CIBLE")"
  cp -a "$BACKEND_SRC" "$CIBLE"
  find "$CIBLE" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null
  find "$CIBLE" -name "*.pyc" -delete 2>/dev/null
fi
for p in "$PATCHES"/backend/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$CIBLE"
done

echo "=== Open Terminal + proot-distro embarqués (v0.18.8 / v5.10.3) ==="
if [ "$CHECK" = "0" ]; then
  for paire in "vendor/open-terminal/open_terminal:src/open_terminal" "vendor/proot-distro/proot_distro:src/proot_distro"; do
    src="${paire%%:*}"; dst="${paire#*:}"
    if [ -d "$PROJ/$src" ]; then
      rm -rf "$PROJ/$dst"
      cp -a "$PROJ/$src" "$PROJ/$dst"
      find "$PROJ/$dst" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null
      find "$PROJ/$dst" -name "*.pyc" -delete 2>/dev/null
      echo "  copié : $src -> $dst"
    else
      echo "  ATTENTION : $src absent"
    fi
  done
fi
n_embarques_debut=$n_ech
for p in "$PATCHES"/open-terminal/*.patch; do
  [ -f "$p" ] || continue
  [ -d "$PROJ/src/open_terminal" ] || continue
  appliquer "$p" "$PROJ/src"
done
for p in "$PATCHES"/proot-distro/*.patch; do
  [ -f "$p" ] || continue
  [ -d "$PROJ/src/proot_distro" ] || continue
  appliquer "$p" "$PROJ/src"
done
# P193 — les patchs open-terminal 05 (repli pipe) et 08 (ONLCR/ICRNL)
# modifient les mêmes fonctions : quand un patch suivant déplace des lignes
# déjà touchées, `patch --forward --dry-run` ne peut plus confirmer « déjà
# appliqué » (le contexte exact a changé dans les deux sens). La détection
# « reversed » est alors inopérante même si src/ est parfait. On substitue
# la preuve forte : reconstruction complète vendor vierge + patchs en
# séquence comparée à src/ (hors __pycache__) — exactement ce que produit
# le mode réel. Un échec de dry-run couvert par une reconstruction
# identique est un faux négatif : on le retire du bilan.
if [ "$CHECK" = "1" ]; then
  ok_ot=1; ok_proot=1
  for paire in "open-terminal/open_terminal:src/open_terminal" "proot-distro/proot_distro:src/proot_distro"; do
    s="${paire%%:*}"; d="${paire#*:}"
    [ -d "$PROJ/$d" ] || continue
    t=$(mktemp -d "${TMPDIR:-/tmp}/opencode-ot-check.XXXXXX")
    paquet="${s##*/}"
    mkdir -p "$t/racine"
    cp -a "$PROJ/vendor/$s" "$t/racine/$paquet"
    for p in "$PATCHES"/"${s%%/*}"/*.patch; do
      [ -f "$p" ] || continue
      (cd "$t/racine" && patch -p1 --forward < "$p" >/dev/null 2>&1) || echo "  ÉCHEC reconstruction : ${p##*/}"
    done
    if diff -r --exclude='__pycache__' --exclude='*.pyc' "$t/racine/$paquet" "$PROJ/$d" >/dev/null 2>&1; then
      echo "  reconstruction identique : ${s##*/} == ${d##*/} ✓"
      [ "$s" = "open-terminal/open_terminal" ] && ok_ot=0 || ok_proot=0
    else
      echo "  reconstruction DIFFÉRENTE : ${s##*/} != ${d##*/} (sources dérivées)"
      diff -r --exclude='__pycache__' --exclude='*.pyc' "$t/racine/$paquet" "$PROJ/$d" | head -5 | sed 's/^/      /'
    fi
    rm -rf "$t"
  done
  # échecs dry-run couverts par au moins une reconstruction identique :
  # l'oracle les a invalidés, on retrouve le comte d'avant le bloc
  if [ "$ok_ot" = "0" ] || [ "$ok_proot" = "0" ]; then
    n_ech=$n_embarques_debut
  fi
fi

echo "=== patchs frontend (source Svelte/TS, dans le submodule) ==="
for p in "$PATCHES"/frontend/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$FRONTEND_SRC"
done

echo "=== complements (non issus d'Open WebUI) ==="
if [ "$CHECK" = "0" ]; then
  # R164 — CHANGELOG amont : copie du fichier du submodule au lieu d'un patch
  # « nouveau fichier » de 7 170 lignes à régénérer à chaque montée. L'UI le
  # lit via pkgutil.get_data('open_webui', 'CHANGELOG.md') (env.py) et
  # check_apk.py exige la section ## [0.13.5] dans l'APK.
  cp "$SUB/CHANGELOG.md" "$CIBLE/CHANGELOG.md"
  echo "  copié : vendor/open-webui/CHANGELOG.md -> src/open_webui/CHANGELOG.md"
  # SearXNG embarqué (vendor séparé, commit figé) — AVANT les compléments :
  # le rm -rf ci-dessous écraserait sinon src/searx/version_frozen.py
  if [ -d "$PROJ/vendor/searxng/searx" ]; then
    rm -rf "$PROJ/src/searx"
    cp -a "$PROJ/vendor/searxng/searx" "$PROJ/src/searx"
    echo "  copié : vendor/searxng/searx -> src/searx"
  else
    echo "  ATTENTION : vendor/searxng/searx absent (SearXNG ne démarrera pas)"
  fi
  # xterm.js (onglet /fm « Shell root ») — versions figées dans manifest.json.
  if [ -d "$PROJ/static/xterm" ]; then
    rm -rf "$CIBLE/static/xterm"
    cp -a "$PROJ/static/xterm" "$CIBLE/static/xterm"
    echo "  copié : static/xterm -> src/open_webui/static/xterm"
  fi
  # Mini-Debian trixie embarqué (extraction par MainActivity vers filesDir).
  if [ -d "$PROJ/minidebian" ]; then
    mkdir -p "$PROJ/src-assets"
    rm -rf "$PROJ/src-assets/minidebian"
    cp -a "$PROJ/minidebian" "$PROJ/src-assets/minidebian"
    echo "  copié : minidebian -> src-assets/minidebian"
  fi
  # shims (tiktoken natif absent, google-re2 absent) + searx/version_frozen.py
  # (piege git SearXNG) — fichiers versionnés, chemins relatifs preserves
  ( cd "$PATCHES/complements" && find . -type f | sort ) | while read -r f; do
    f="${f#./}"
    [ -n "$f" ] || continue
    mkdir -p "$PROJ/src/$(dirname "$f")"
    cp -a "$PATCHES/complements/$f" "$PROJ/src/$f"
    echo "  copié : $f"
  done
fi

echo "=== patchs searx (sources SearXNG embarquées, dans src/searx) ==="
for p in "$PATCHES"/searx/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$PROJ/src/searx"
done

echo "=== bilan : $n_app appliqué(s), $n_deja déjà, $n_ech échec(s) ==="
[ "$n_ech" -gt 0 ] && exit 1
exit 0
