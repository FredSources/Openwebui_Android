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

# debconf n'a pas de tty sous proot : frontend non-interactif d'emblée.
export DEBIAN_FRONTEND=noninteractive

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
  log '  réparation dpkg, apt update, apt upgrade (mise à niveau globale),'
  log '  apt install.'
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

# --- 5. réparation de l'état dpkg (relançable : un échec précédent ne doit
#       pas laisser un « dpkg was interrupted » bloquant) ---------------------
if command -v dpkg >/dev/null 2>&1; then
  # Verrous et sauvegardes résiduels : dpkg refuse de repartir s'ils traînent.
  rm -f /var/lib/dpkg/lock /var/lib/dpkg/lock-frontend \
        /var/cache/apt/archives/lock 2>/dev/null || true
  rm -f /var/lib/dpkg/status-old /var/lib/dpkg/status-new \
        /var/lib/dpkg/available-old /var/lib/dpkg/available-new \
        /var/lib/dpkg/diversions-old /var/lib/dpkg/diversions-new 2>/dev/null || true
  # Reprend une installation interrompue (message « dpkg was interrupted »).
  dpkg --configure -a 2>/dev/null || true
fi

# --- 6. apt update -----------------------------------------------------------
if apt-get update -o Acquire::Retries=3; then
  log 'apt update : OK'
else
  warn 'apt update : ÉCHEC (réseau ?) — installation ignorée'
  exit 1
fi

# --- 7. mise à niveau GLOBALE des outils déjà installés (relançable) --------
ECHEC=0
if apt-get upgrade -y --no-install-recommends; then
  log 'apt upgrade : OK (mise à niveau globale)'
else
  warn 'apt upgrade : ÉCHEC — on tente malgré tout l’installation'
  ECHEC=1
fi

# --- 8. installation des outils attendus (globale, via apt uniquement) -------
if [ -n "$TOOLS" ]; then
  # shellcheck disable=SC2086
  if apt-get install -y --no-install-recommends $TOOLS; then
    log "outils installés : ${TOOLS}"
  else
    warn "installation partielle ou échouée : ${TOOLS}"
    ECHEC=1
  fi
fi

# --- 9. récapitulatif --------------------------------------------------------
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
if [ "$ECHEC" -ne 0 ]; then
  warn 'initialisation partielle (voir messages ci-dessus)'
  exit 1
fi
log 'initialisation terminée'
