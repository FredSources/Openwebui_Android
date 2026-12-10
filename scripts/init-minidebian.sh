#!/usr/bin/env bash
# ============================================================================
# init-minidebian.sh — initialisation de l'environnement Open Terminal (mini-Debian)
# ----------------------------------------------------------------------------
# Rend le rootfs Debian trixie (proot) pleinement utilisable : sources apt en
# release, bac à sable apt désactivé (proot), faisceau de certificats, puis
# installation des outils attendus d'un terminal (curl, jq, unzip par défaut).
#
# LANCEMENT :
#   - à l'installation : `android_main.py` l'exécute via proot (--apply) après
#     extraction du rootfs, en meilleur effort et sans bloquer le démarrage ;
#   - à la demande : bouton « Initialiser l'environnement » de /fm (Open
#     Terminal → Service), ou dans le shell : `bash /root/init-environment.sh --apply`.
#
# SÉCURITÉ : sans argument le script est en SIMULATION (aucune écriture) ;
#   `--list` affiche les outils attendus ; `--apply` exécute réellement.
#   RELANÇABLE : chaque exécution fait `apt update` + `apt upgrade` (mise à
#   niveau des outils déjà installés) puis complète les outils manquants.
#   Installation GLOBALE : uniquement via apt (paquets système du rootfs),
#   jamais d'application en espace utilisateur ni de venv.
# Réglages : OT_INIT_TOOLS (paquets, défaut "curl jq unzip"),
#            OT_INIT_SUITE (défaut "trixie").
#
# À exécuter EN ROOT dans le conteneur (proot -0 -r <rootfs>).
# ============================================================================
set -uo pipefail

SUITE="${OT_INIT_SUITE:-trixie}"
TOOLS="${OT_INIT_TOOLS:-curl jq unzip}"

log()  { printf '[mini-debian] %s\n' "$*"; }
warn() { printf '[mini-debian] ATTENTION : %s\n' "$*" >&2; }

# --- modes ----------------------------------------------------------------
MODE="dry-run"
[ "${1:-}" = "--list" ] && MODE="list"
[ "${1:-}" = "--apply" ] && MODE="apply"

if [ "$MODE" = "list" ]; then
  printf 'outils attendus : %s\n' "$TOOLS"
  exit 0
fi

if [ "$MODE" != "apply" ]; then
  log 'SIMULATION — aucune écriture (ajouter --apply pour exécuter).'
  log "outils qui seraient installés : ${TOOLS}"
  log 'étapes : /tmp, /etc/hosts, sources apt (release), apt.conf, CA,'
  log '  apt update, apt upgrade (mise à niveau globale), apt install.'
  exit 1
fi

# --- préambule : uniquement en root (proot -0 le garantit) -----------------
if [ "$(id -u 2>/dev/null || echo 1)" != "0" ]; then
  echo '[mini-debian] ERREUR : à exécuter en root (proot -0)' >&2
  exit 2
fi

# --- 1. répertoires et identité de base --------------------------------------
install -d -m 1777 /tmp
if [ ! -s /etc/hosts ]; then
  printf '127.0.0.1 localhost\n::1 localhost\n' > /etc/hosts
  log 'écrit /etc/hosts (localhost)'
fi

# --- 2. sources apt : release, pas d'instantané daté ------------------------
cat > /etc/apt/sources.list <<EOF
deb https://deb.debian.org/debian ${SUITE} main
deb https://deb.debian.org/debian ${SUITE}-updates main
deb https://security.debian.org/debian-security ${SUITE}-security main
EOF
log "sources apt : release ${SUITE} (deb.debian.org)"

# --- 3. apt sous proot : bac à sable seccomp + sandbox user désactivés ------
install -d /etc/apt/apt.conf.d
cat > /etc/apt/apt.conf.d/99android <<'EOF'
APT::Sandbox::Seccomp "false";
APT::Sandbox::User "root";
Acquire::ForceIPv4 "true";
Acquire::Languages "none";
EOF
log 'apt : bac à sable seccomp désactivé, IPv4 forcé'

# --- 4. faisceau de certificats (si absent ou tronqué) -----------------------
BUNDLE=/etc/ssl/certs/ca-certificates.crt
if [ ! -s "$BUNDLE" ] || [ "$(wc -c < "$BUNDLE")" -lt 100000 ]; then
  if command -v update-ca-certificates >/dev/null 2>&1; then
    update-ca-certificates >/dev/null 2>&1 || warn 'update-ca-certificates a échoué'
  else
    mkdir -p /etc/ssl/certs
    : > "$BUNDLE"
    for c in /usr/share/ca-certificates/mozilla/*.crt; do
      [ -e "$c" ] && cat "$c" >> "$BUNDLE"
    done
  fi
  log "faisceau CA reconstruit ($(wc -c < "$BUNDLE") octets)"
fi

# --- 5. apt update -----------------------------------------------------------
if apt-get update -o Acquire::Retries=3; then
  log 'apt update : OK'
else
  warn 'apt update : ÉCHEC (réseau ?) — installation ignorée'
  exit 1
fi

# --- 6. mise à niveau GLOBALE des outils déjà installés (relançable) --------
if apt-get upgrade -y --no-install-recommends; then
  log 'apt upgrade : OK (mise à niveau globale)'
else
  warn 'apt upgrade : ÉCHEC — on tente malgré tout l’installation'
fi

# --- 7. installation des outils attendus (globale, via apt uniquement) -------
if [ -n "$TOOLS" ]; then
  # shellcheck disable=SC2086
  if apt-get install -y --no-install-recommends $TOOLS; then
    log "outils installés : ${TOOLS}"
  else
    warn "installation partielle ou échouée : ${TOOLS}"
  fi
fi

# --- 8. récapitulatif --------------------------------------------------------
log 'outils disponibles :'
for t in bash apt dpkg git ca-certificates $TOOLS; do
  if command -v "$t" >/dev/null 2>&1; then
    printf '  [OK] %s -> %s\n' "$t" "$(command -v "$t")"
  elif dpkg -s "$t" >/dev/null 2>&1; then
    printf '  [OK] %s (paquet installé)\n' "$t"
  else
    printf '  [MANQUE] %s\n' "$t"
  fi
done
log 'initialisation terminée'
