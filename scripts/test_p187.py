"""Validation locale P187 : `apt` utilisable dans le mini-Debian embarqué.

Usage : /opt/opencode-venv/bin/python3 scripts/test_p187.py

Trois défauts de l'image cassaient `apt update` / `apt install` sur l'appareil :
un `sources.list` pointé sur un instantané daté (`snapshot.debian.org`), un
faisceau de certificats racine absent (`/etc/ssl/certs/ca-certificates.crt`),
et le bac à sable seccomp / utilisateur `_apt` d'apt 3.0, incompatibles avec
proot. Le test vérifie que la préparation réécrit ces trois points et qu'elle
est idempotente.
"""
import importlib.util
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P187 — apt opérationnel dans le rootfs mini-Debian ===')

am_source = PROJ / 'app/src/main/python/android_main.py'
spec = importlib.util.spec_from_file_location('android_main_p187', am_source)
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

code = am_source.read_text(encoding='utf-8')
assert 'def _prepare_minidebian_apt(' in code, 'préparation apt absente'
# Appelée sur les TROIS chemins d'installation : conteneur déjà présent,
# installé par proot-distro, extrait directement par tarfile.
assert code.count('_prepare_minidebian_apt(rootfs)') == 3, (
    'la préparation apt doit couvrir les trois chemins d’installation')
print('OK  préparation apt branchée sur les trois chemins')

base = Path(tempfile.mkdtemp(prefix='p187-', dir='/tmp/opencode'))
rootfs = base / 'rootfs'
(rootfs / 'etc/apt/apt.conf.d').mkdir(parents=True)
(rootfs / 'usr/share/ca-certificates/mozilla').mkdir(parents=True)
(rootfs / 'etc/ssl/certs').mkdir(parents=True)
(rootfs / 'etc/apt/sources.list').write_text(
    'deb [signed-by=/usr/share/keyrings/debian-archive-keyring.pgp] '
    'https://snapshot.debian.org/archive/debian/20261027T000000Z/ trixie main\n',
    encoding='utf-8')
for i in range(3):
    (rootfs / 'usr/share/ca-certificates/mozilla' /
     ('Fake_CA_%d.crt' % i)).write_text(
        '-----BEGIN CERTIFICATE-----\nFAKE%d\n-----END CERTIFICATE-----\n' % i,
        encoding='utf-8')

am._prepare_minidebian_apt(rootfs)

sources = (rootfs / 'etc/apt/sources.list').read_text(encoding='utf-8')
assert 'deb https://deb.debian.org/debian trixie main' in sources
assert 'trixie-updates' in sources and 'trixie-security' in sources
assert 'snapshot.debian.org' not in sources, 'instantané daté toujours présent'
print('OK  sources en release trixie (plus de snapshot daté)')

conf = (rootfs / 'etc/apt/apt.conf.d/99android').read_text(encoding='utf-8')
assert 'APT::Sandbox::Seccomp "false";' in conf, 'bac à sable seccomp encore actif'
assert 'APT::Sandbox::User "root";' in conf, 'abandon à _apt encore actif'
assert 'Acquire::ForceIPv4 "true";' in conf, 'IPv6 seul ferait échouer apt'
print('OK  bac à sable apt compatible proot (seccomp et _apt désactivés)')

bundle = rootfs / 'etc/ssl/certs/ca-certificates.crt'
assert bundle.is_file(), 'faisceau CA non généré — HTTPS impossible'
contenu = bundle.read_text(encoding='utf-8')
assert contenu.count('BEGIN CERTIFICATE') == 3, 'autorités manquantes'
assert contenu.startswith('-----BEGIN CERTIFICATE-----')
print('OK  faisceau CA reconstruit (%d autorités)' % contenu.count('BEGIN CERTIFICATE'))

hosts = rootfs / 'etc/hosts'
assert hosts.is_file() and '127.0.0.1 localhost' in hosts.read_text(encoding='utf-8')
print('OK  /etc/hosts présent')

# Idempotence : un second passage ne duplique ni n'altère rien.
avant = (sources, conf, bundle.read_bytes())
am._prepare_minidebian_apt(rootfs)
assert (rootfs / 'etc/apt/sources.list').read_text(encoding='utf-8') == avant[0]
assert (rootfs / 'etc/apt/apt.conf.d/99android').read_text(encoding='utf-8') == avant[1]
assert bundle.read_bytes() == avant[2]
print('OK  idempotent (aucun doublon au redémarrage)')

# Un rootfs absent ne doit pas interrompre le démarrage de l'application.
am._prepare_minidebian_apt(base / 'absent')
print('OK  rootfs absent toléré')

# /fm : la page Service expose la configuration Open WebUI et la clé à la
# demande, sans jamais écrire le secret dans le HTML rendu.
patch10 = (PROJ / 'patches/backend/10-android_fm-ot-config.patch').read_text(
    encoding='utf-8')
assert "@app.get('/fm/ot/key')" in patch10, 'route de consultation absente'
assert "id=\"ot-key\"" in patch10 and 'ot-key-show' in patch10
assert '&bull;&bull;&bull;' in patch10, 'la clé doit être masquée par défaut'
assert 'http://127.0.0.1:8889' in patch10
assert 'Intégrations' in patch10 and 'Machines' in patch10
print('OK  page Service : URL, clé masquée, affichage et copie à la demande')

apk = (PROJ / 'scripts/check_apk.py').read_text(encoding='utf-8')
for marqueur in ('APT::Sandbox::Seccomp', 'deb.debian.org/debian trixie',
                 '/fm/ot/key'):
    assert marqueur in apk, 'garde-fou APK absent : ' + marqueur
print('OK  garde-fous APK P187 présents')

print('=== P187 OK ===')
