#!/usr/bin/env bash
# apply_patches.sh — reconstruction de src/ (backend patché) depuis le SUBMODULE
# open-webui (source vierge v0.13.5) + la liste de patchs en diff (patches/).
#
# Remplace l'ancien mode (wheel PyPI + scripts/prepare_src.py en replace_once)
# par : source d'origine (submodule) + diffs lisibles et versionnés.
# R164 : le CHANGELOG amont est COPIÉ (plus de patch de 7 170 lignes à
# régénérer à chaque montée de version) ; cf. bloc « complements ».
# P202 : un patch modifie l'amont ; le code PROPRE AU FORK n'est plus livré
# comme patch (« nouveau fichier » ou patchs empilés) mais comme fichiers
# simples : patches/complements/open_webui/ (copiés vers src/open_webui/) et
# patches/frontend/files/ (copiés vers vendor/open-webui/src/).
#
# Usage : scripts/apply_patches.sh [--check]
#   sans option : reconstruit src/ et applique les patchs frontend au submodule ;
#   --check      : n'écrit rien. La source vierge est copiée dans un répertoire
#                  temporaire, les patchs y sont appliqués pour de vrai, les
#                  fichiers du fork y sont copiés, puis chaque fichier
#                  reconstruit est comparé à l'arbre courant. Le verdict est
#                  exact : il ne dépend plus du diagnostic de `patch --dry-run`.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$PROJ/AGENTS.md" ] || { echo "refus de tourner hors racine projet"; exit 1; }
export GIT_CONFIG_GLOBAL=/dev/null   # pas de dépendance à la config git du système

SUB="$PROJ/vendor/open-webui"
PATCHES="$PROJ/patches"
BACKEND_SRC="$SUB/backend/open_webui"
FRONTEND_SRC="$SUB/src"
CIBLE="$PROJ/src/open_webui"   # paquet Python attendu par Chaquopy (python.srcDirs = src)
COMPLEMENTS="$PATCHES/complements"           # -> src/<chemin relatif>
FICHIERS_FRONTEND="$PATCHES/frontend/files"  # -> vendor/open-webui/src/<chemin relatif>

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

# Applique pour de vrai, dans $1, tous les patchs du motif $2. Sert au mode
# --check (reconstruction à neuf) : un patch qui ne s'applique pas sur la
# source vierge est un vrai échec. Un hunk appliqué « avec fuzz » (contexte
# décalé) est signalé : à régénérer avec scripts/regen_patch.sh.
appliquer_reel() {  # $1 = répertoire cible ; $2 = motif des patchs
  local p out
  for p in $2; do
    [ -f "$p" ] || continue
    out=$( (cd "$1" && patch -p1 --forward --batch < "$p") 2>&1 ) || {
      echo "  ÉCHEC d'application sur la source vierge : ${p##*/}"
      return 1
    }
    if echo "$out" | grep -qi "fuzz"; then
      echo "  ATTENTION contexte décalé (fuzz) : ${p##*/} — régénérer avec scripts/regen_patch.sh"
    fi
  done
  return 0
}

# Pose les fichiers du fork dans $1 (racine « src/ »). Un fichier du fork dont
# l'emplacement existe désormais dans l'amont est refusé : il remplacerait
# silencieusement un fichier d'Open WebUI.
poser_complements() {  # $1 = racine « src/ » de destination
  local f rel
  while IFS= read -r f; do
    f="${f#./}"
    [ -n "$f" ] || continue
    case "$f" in
      open_webui/*)
        rel="${f#open_webui/}"
        if [ -e "$BACKEND_SRC/$rel" ]; then
          echo "  COLLISION avec l'amont : $f existe dans Open WebUI — renommer le fichier du fork"
          return 1
        fi
        ;;
    esac
    mkdir -p "$1/$(dirname "$f")"
    cp -a "$COMPLEMENTS/$f" "$1/$f"
    [ "$CHECK" = "0" ] && echo "  copié : $f"
  done < <(cd "$COMPLEMENTS" && find . -type f | sort)
  return 0
}

# Écrit open_webui/_android_version.py à partir du fichier VERSION à la racine
# du dépôt : la version de livraison vit en UN seul endroit (P203).
poser_version() {  # $1 = racine « src/ »
  local v
  v=$(tr -d ' \t\r\n' < "$PROJ/VERSION")
  [ -n "$v" ] || { echo "  VERSION vide ou absent : $PROJ/VERSION"; return 1; }
  cat > "$1/open_webui/_android_version.py" <<PYEOF
"""Version de livraison de l'APK — FICHIER GÉNÉRÉ, ne pas modifier à la main.

Source unique : le fichier VERSION à la racine du dépôt. Écrit par
scripts/apply_patches.sh ; lu par android_fm.py (pied de page /fm, trace P101)
et vérifié par scripts/check_apk.py dans l'APK livrée.
"""

VERSION = "$v"
PYEOF
  [ "$CHECK" = "0" ] && echo "  écrit : open_webui/_android_version.py (VERSION=$v)"
  return 0
}

# Pose les fichiers du fork destinés au frontend dans $1 (racine src/ du
# submodule Open WebUI), avec la même garantie contre une collision amont.
poser_fichiers_frontend() {  # $1 = racine « src/ » de destination
  local f
  [ -d "$FICHIERS_FRONTEND" ] || return 0
  while IFS= read -r f; do
    f="${f#./}"
    [ -n "$f" ] || continue
    if git -C "$SUB" cat-file -e "HEAD:src/$f" 2>/dev/null; then
      echo "  COLLISION avec l'amont : src/$f existe dans Open WebUI — renommer le fichier du fork"
      return 1
    fi
    mkdir -p "$1/$(dirname "$f")"
    cp -a "$FICHIERS_FRONTEND/$f" "$1/$f"
    [ "$CHECK" = "0" ] && echo "  copié (frontend) : $f"
  done < <(cd "$FICHIERS_FRONTEND" && find . -type f | sort)
  return 0
}

# Compare chaque fichier de l'arbre reconstruit $1 au fichier de même chemin de
# l'arbre courant $2. Les fichiers présents uniquement dans l'arbre courant
# (copiés par ailleurs : xterm, frontend compilé, fichiers d'exécution) ne
# sont pas signalés : ils ne viennent ni des patchs ni des compléments.
comparer() {  # $1 = arbre reconstruit ; $2 = arbre courant ; $3 = étiquette
  local f rel n=0 diffs=0
  while IFS= read -r -d '' f; do
    rel="${f#"$1"/}"
    # *.orig : sauvegarde que `patch` laisse quand un hunk s'applique avec
    # un décalage de contexte ; ce n'est pas un fichier reconstruit.
    case "$rel" in */__pycache__/*|*.pyc|*.orig) continue ;; esac
    if [ ! -e "$2/$rel" ]; then
      [ "$diffs" -lt 15 ] && echo "  MANQUANT dans $3 : $rel"
      diffs=$((diffs+1))
    elif ! cmp -s "$f" "$2/$rel"; then
      [ "$diffs" -lt 15 ] && echo "  DIFFÉRENT dans $3 : $rel"
      diffs=$((diffs+1))
    else
      n=$((n+1))
    fi
  done < <(find "$1" -type f -print0 | sort -z)
  if [ "$diffs" -gt 0 ]; then
    echo "  $3 : $diffs différence(s), $n fichiers identiques"
    return 1
  fi
  echo "  $3 : $n fichiers identiques à l'arbre courant ✓"
  return 0
}

if [ "$CHECK" = "1" ]; then
  T=$(mktemp -d "${TMPDIR:-/tmp}/opencode-patches-check.XXXXXX")
  trap 'rm -rf "$T"' EXIT
  echec=0
  echo "=== contrôle : reconstruction à neuf comparée à l'arbre courant ==="

  # Backend Open WebUI : source vierge + patchs + CHANGELOG copié + fichiers du fork.
  r="$T/src"
  mkdir -p "$r"
  cp -a "$BACKEND_SRC" "$r/open_webui"
  cp "$SUB/CHANGELOG.md" "$r/open_webui/CHANGELOG.md"
  if appliquer_reel "$r/open_webui" "$PATCHES/backend/*.patch" \
     && poser_complements "$r" && poser_version "$r"; then
    comparer "$r/open_webui" "$CIBLE" "backend Open WebUI" || echec=1
  else
    echec=1
  fi

  # Frontend Open WebUI : sources telles que le submodule les versionne.
  mkdir -p "$T/front"
  git -C "$SUB" archive HEAD src | tar -x -C "$T/front"
  if appliquer_reel "$T/front/src" "$PATCHES/frontend/*.patch" \
     && poser_fichiers_frontend "$T/front/src"; then
    comparer "$T/front/src" "$FRONTEND_SRC" "frontend Open WebUI" || echec=1
  else
    echec=1
  fi

  # Open Terminal et proot-distro embarqués.
  for paire in "open-terminal/open_terminal:src/open_terminal" "proot-distro/proot_distro:src/proot_distro"; do
    s="${paire%%:*}"; d="${paire#*:}"; paquet="${s##*/}"
    [ -d "$PROJ/$d" ] || continue
    mkdir -p "$T/$paquet"
    cp -a "$PROJ/vendor/$s" "$T/$paquet/"
    if appliquer_reel "$T/$paquet" "$PATCHES/${s%%/*}/*.patch"; then
      comparer "$T/$paquet/$paquet" "$PROJ/$d" "$paquet" || echec=1
    else
      echec=1
    fi
  done

  # SearXNG embarqué.
  if [ -d "$PROJ/src/searx" ] && [ -d "$PROJ/vendor/searxng/searx" ]; then
    mkdir -p "$T/searx"
    cp -a "$PROJ/vendor/searxng/searx" "$T/searx/searx"
    if appliquer_reel "$T/searx/searx" "$PATCHES/searx/*.patch"; then
      [ -f "$COMPLEMENTS/searx/version_frozen.py" ] \
        && cp "$COMPLEMENTS/searx/version_frozen.py" "$T/searx/searx/version_frozen.py"
      comparer "$T/searx/searx" "$PROJ/src/searx" "SearXNG" || echec=1
    else
      echec=1
    fi
  fi

  if [ "$echec" -eq 0 ]; then
    echo "=== bilan : 0 échec(s) — l'arbre courant est identique à la reconstruction ==="
  else
    echo "=== bilan : différences détectées — lancer « bash scripts/apply_patches.sh » pour régénérer ==="
  fi
  exit "$echec"
fi

echo "=== patchs backend (src/*.patch) ==="
rm -rf "$CIBLE"
mkdir -p "$(dirname "$CIBLE")"
cp -a "$BACKEND_SRC" "$CIBLE"
find "$CIBLE" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null
find "$CIBLE" -name "*.pyc" -delete 2>/dev/null
for p in "$PATCHES"/backend/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$CIBLE"
done
find "$CIBLE" -name "*.orig" -delete 2>/dev/null || true

echo "=== Open Terminal + proot-distro embarqués (v0.18.8 / v5.10.3) ==="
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
find "$PROJ/src/open_terminal" "$PROJ/src/proot_distro" -name "*.orig" -delete 2>/dev/null || true

echo "=== patchs frontend (source Svelte/TS, dans le submodule) ==="
for p in "$PATCHES"/frontend/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$FRONTEND_SRC"
done
poser_fichiers_frontend "$FRONTEND_SRC"
find "$FRONTEND_SRC" -name "*.orig" -not -path "*/node_modules/*" -delete 2>/dev/null || true

echo "=== complements (non issus d'Open WebUI) ==="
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
  # P211 — script d'initialisation de l'environnement (source unique
  # scripts/init-minidebian.sh) embarqué à côté du rootfs pour être lancé à
  # l'installation (via proot) et à la demande (/fm → Open Terminal → Service).
  cp "$PROJ/scripts/init-minidebian.sh" "$PROJ/src-assets/minidebian/init-environment.sh"
  echo "  copié : minidebian -> src-assets/minidebian (+ init-environment.sh)"
fi
# Fichiers du fork (shims tiktoken/re2, searx/version_frozen.py, modules
# open_webui/android_*.py, bases vectorielles locale et nulle, stubs Alembic) —
# chemins relatifs préservés ; refus en cas de collision avec l'amont.
poser_complements "$PROJ/src"
poser_version "$PROJ/src"

echo "=== patchs searx (sources SearXNG embarquées, dans src/searx) ==="
for p in "$PATCHES"/searx/*.patch; do
  [ -f "$p" ] || continue
  appliquer "$p" "$PROJ/src/searx"
done
find "$PROJ/src/searx" -name "*.orig" -delete 2>/dev/null || true

echo "=== bilan : $n_app appliqué(s), $n_deja déjà, $n_ech échec(s) ==="
[ "$n_ech" -gt 0 ] && exit 1
exit 0
