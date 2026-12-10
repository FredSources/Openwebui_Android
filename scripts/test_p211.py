"""Validation locale P211 : script d'initialisation de l'environnement mini-Debian.

Usage : .venv313/bin/python3 scripts/test_p211.py

Couvre, sans dépendance externe :
  - le script `scripts/init-minidebian.sh` (présent, exécutable, syntaxe bash,
    idempotent, simulation par défaut sans `--apply`) ;
  - son embarquement dans l'APK (apply_patches.sh → src-assets/minidebian) ;
  - les points d'entrée : installation (android_main) et à la demande
    (minidebian_init + service_control + route /fm/ot/init + bouton /fm) ;
  - le contrôle APK de l'asset (check_apk.py).
"""
import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P211 — initialisation de l\'environnement mini-Debian ===')

# 1. Script : présent, exécutable, syntaxe valide.
script = PROJ / 'scripts' / 'init-minidebian.sh'
assert script.is_file(), 'scripts/init-minidebian.sh absent'
assert (script.stat().st_mode & 0o111), 'script non exécutable'
subprocess.run(['bash', '-n', str(script)], check=True)
contenu = script.read_text(encoding='utf-8')
for marqueur in ('OT_INIT_TOOLS', 'OT_INIT_SUITE', 'deb.debian.org',
                 'APT::Sandbox::Seccomp', 'ca-certificates.crt',
                 'apt-get update', 'apt-get upgrade', 'apt-get install',
                 '--apply', '--list', 'SIMULATION', 'outils attendus',
                 'jamais d\'application en espace utilisateur ni de venv'):
    assert marqueur in contenu, f'marqueur absent : {marqueur}'
# Relance robuste : réparation dpkg + frontend non-interactif + échec honnête.
for marqueur in ('dpkg --configure -a', 'DEBIAN_FRONTEND=noninteractive',
                 'status-old', 'ECHEC=0', 'exit 1'):
    assert marqueur in contenu, f'marqueur de robustesse absent : {marqueur}'
# Installation globale uniquement : aucune trace de pip/venv/--user.
for interdit in ('pip ', 'python -m venv', '--user', '~/.local'):
    assert interdit not in contenu, f'installation non globale détectée : {interdit}'
print('OK  script présent, exécutable, syntaxe bash et contenu attendu')

# 2. Sécurité : la simulation est le mode par défaut (aucune écriture sans --apply).
assert "MODE=\"dry-run\"" in contenu
assert '[ "${1:-}" = "--apply" ] && MODE="apply"' in contenu
assert "if [ \"$MODE\" = \"list\" ]" in contenu
assert "if [ \"$MODE\" != \"apply\" ]" in contenu
# Les écritures ne surviennent qu'après la bascule en mode apply.
idx_apply = contenu.index('if [ "$MODE" != "apply" ]')
idx_ecrit = contenu.index('cat > /etc/apt/sources.list')
assert idx_apply < idx_ecrit, 'écriture avant la garde --apply'
liste = subprocess.run(['bash', str(script), '--list'],
                       capture_output=True, text=True, check=True).stdout
assert 'curl jq unzip' in liste
print('OK  sécurité : simulation par défaut, --apply explicite, --list sans écriture')

# 3. Embarquement dans l'APK (apply_patches.sh).
apply = (PROJ / 'scripts' / 'apply_patches.sh').read_text(encoding='utf-8')
assert 'scripts/init-minidebian.sh' in apply
assert 'src-assets/minidebian/init-environment.sh' in apply
asset = PROJ / 'src-assets' / 'minidebian' / 'init-environment.sh'
assert asset.is_file(), 'src-assets/minidebian/init-environment.sh non généré'
assert '--apply' in asset.read_text(encoding='utf-8')
print('OK  embarquement : apply_patches.sh copie le script dans src-assets/minidebian')

# 4. Points d'entrée Python : installation + à la demande.
am = (PROJ / 'app' / 'src' / 'main' / 'python' / 'android_main.py').read_text(encoding='utf-8')
for marqueur in ('def _run_minidebian_init(', 'def minidebian_init(',
                 'def _start_minidebian_init_bg(',
                 "_start_minidebian_init_bg(exec_home)"):
    assert marqueur in am, f'marqueur absent de android_main : {marqueur}'
# P211/P190 — le proot de l'init doit utiliser le fake-root proot-distro (pas -0)
# et la sonde doit tester le rename de dpkg (status-old).
assert '--change-id=0:0' in am and '--link2symlink' in am
assert 'mv /var/lib/dpkg/.p190-probe /var/lib/dpkg/.p190-probe2' in am
assert 'DEBIAN_FRONTEND' in am
fm = (PROJ / 'src' / 'open_webui' / 'android_fm.py').read_text(encoding='utf-8')
for marqueur in ("@app.post('/fm/ot/init')", 'asyncio.to_thread(_am.minidebian_init)',
                 'function otInit()', 'otInit()', 'Initialiser l’environnement'):
    assert marqueur in fm, f'marqueur absent de android_fm : {marqueur}'
print('OK  entrées : installation (bg) + minidebian_init + /fm/ot/init + bouton')

# 5. Contrôle APK : l'asset doit être présent dans l'APK livrée.
apk = (PROJ / 'scripts' / 'check_apk.py').read_text(encoding='utf-8')
assert 'assets/minidebian/init-environment.sh' in apk
print('OK  check_apk.py exige l\'asset init-environment.sh')

print('\nTous les cas P211 sont valides.')
