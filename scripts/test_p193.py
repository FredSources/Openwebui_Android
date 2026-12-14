"""Validation locale P193 : émulation ONLCR/ICRNL du repli pipe (pas de PTY).

Usage : .venv313/bin/python3 scripts/test_p193.py

Sur l'appareil, `pty.openpty()` échoue (« out of pty devices ») : toute
session passe en backend `pipe` (tubes bruts, sans discipline de terminal).
Deux symptômes réels signalés sur appareil :

1. La sortie affiche un *escalier* : chaque ligne reçoit un `\\n` sans `\\r`
   (un PTY appliquerait ONLCR, `\\n` → `\\r\\n`).
2. Impossible de valider quoi que ce soit (Entrée n'agit pas), y compris les
   prompts `[Y/n]` d'`apt upgrade` : le client (xterm.js) envoie `\\r` sur la
   touche Entrée, or sans tty il n'y a pas d'ICRNL (`\\r` → `\\n`) et bash/apt
   lisent ligne à ligne sur le tube : un `\\r` n'est pas un terminateur.

Le correctif émule ces deux traitements du noyau dans open_terminal/main.py :

- `_PIPE_ONLCR` : `re.sub(rb"(?<!\\r)\\n", b"\\r\\n")` sur les blocs lus
  (ne double pas les `\\r\\n` déjà présents, préserve les `\\r` de progression) ;
- entrée : `data.replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")` avant
  écriture sur le tube (normalise tous les retours à la ligne en `\\n`).

NB — pas de proot imbriqué : le test lance le *bash natif de l'hôte* via des
tubes (exactement le même contrat stdio que le repli pipe), jamais le binaire
proot embarqué (écueil ptrace_stop documenté par P190/P191).

Le test prouve les deux symptômes corrigés : une commande envoyée en `\\r`
s'exécute (`P193_OK`), une réponse de prompt envoyée en `\\r` est lue par
`read` (`REP=y`), et la sortie traduite ne contient aucun `\\n` nu.
"""
import re
import subprocess
import sys
import threading
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]

print("=== P193 — émulation ONLCR/ICRNL du repli pipe (pas de PTY) ===")

# 1. Marqueurs sources.
_main = (PROJ / 'src/open_terminal/main.py').read_text(encoding='utf-8')
for morceau in ('_PIPE_ONLCR', '_PIPE_ICRNL_MARK',
                'rb"(?<!\\r)\\n"', '"P193 repli pipe : émulation ONLCR/ICRNL active'):
    assert morceau in _main, 'main.py : marqueur P193 absent — ' + repr(morceau)
assert '_PIPE_ONLCR.sub(b"\\r\\n", data)' in _main, \
    'main.py : application ONLCR absente'
assert 'data.replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")' in _main, \
    'main.py : normalisation ICRNL absente'
print('OK  main.py : constantes _PIPE_ONLCR/_PIPE_ICRNL_MARK, '
      'ONLCR en lecture, ICRNL en écriture')

# 2. Source de vérité : le patch du correctif (consolidé dans 02-android-proot-main.patch).
patch02 = (PROJ / 'patches/open-terminal/02-android-proot-main.patch') \
    .read_text(encoding='utf-8')
for morceau in ('_PIPE_ONLCR', 'data.replace(b"\\r\\n", b"\\n")'):
    assert morceau in patch02, 'patch 02 : morceau absent — ' + morceau
print('OK  patch 02 : ONLCR/ICRNL présents dans les patchs open-terminal')

# 3. Sémantique unitaire des deux transformations (mêmes expressions que le
#    code réel — échantillons représentatifs du post-debug sur l'appareil).
_ONLCR = re.compile(rb"(?<!\r)\n")


def onlcr(data: bytes) -> bytes:
    return _ONLCR.sub(b"\r\n", data)


def icrnl(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


# 3a. Sortie : \n nu -> \r\n ; \r\n déjà présent inchangé ; \r de progression
#     (barre apt/wget) préservé.
out = onlcr(b"total 4\n-rw-r--r-- 1 root root 0 Dec\n")
assert out == b"total 4\r\n-rw-r--r-- 1 root root 0 Dec\r\n", out
out = onlcr(b"ligne avec \\r\\n deja presente\r\net une nouvelle\n")
assert out == b"ligne avec \\r\\n deja presente\r\net une nouvelle\r\n", out
out = onlcr(b"50%\r60%\r\ntermine\n")
assert out == b"50%\r60%\r\ntermine\r\n", out
print('OK  ONLCR : \\n nu -> \\r\\n, [[:r:][:n:]] inchangé, '
      '[:r:] de progression préservé')

# 3b. Entrée : la touche Entrée du client (\\r) devient \\n (bash/apt lisent
#     ligne à ligne), \\r\\n et \\n déjà normaux restent des \\n uniques.
assert icrnl(b"echo ok\r") == b"echo ok\n"
assert icrnl(b"y\r") == b"y\n"
assert icrnl(b"apt install foo\r\n") == b"apt install foo\n"   # xterm.js n'envoie pas ce cas, mais normalisé
assert icrnl(b"echo ok\n") == b"echo ok\n"
print('OK  ICRNL : \\r -> \\n (Entrée valide), \\r\\n -> \\n unique')

# 4. Intégration réelle : bash -i natif via tubes, pipeline exact du repli
#    (lecture -> filtre P185 -> ONLCR ; écriture -> ICRNL). Preuve que \r
#    VALIDE une commande et une réponse de prompt.
if not (Path('/bin/bash').exists() or Path('/usr/bin/bash').exists()):
    print('SKIP intégration : pas de bash natif sur cet hôte')
else:
    proc = subprocess.Popen(
        ['bash', '-i'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, bufsize=0, start_new_session=True)
    sortie = bytearray()
    lock = threading.Lock()
    stopped = threading.Event()

    def lecteur():
        try:
            while True:
                bloc = proc.stdout.read(4096)
                if not bloc:
                    break
                # Même pipeline que _read_terminal_output (filtre P185 puis ONLCR).
                bloc = b"".join(
                    ligne for ligne in bloc.splitlines(keepends=True)
                    if b"cannot set terminal process group" not in ligne
                    and b"no job control in this shell" not in ligne)
                bloc = _ONLCR.sub(b"\r\n", bloc)
                with lock:
                    sortie.extend(bloc)
                stopped.set()
        except Exception:
            pass
        finally:
            stopped.set()

    t = threading.Thread(target=lecteur, daemon=True)
    t.start()

    try:
        def ecrire(texte: bytes):
            proc.stdin.write(icrnl(texte))
            proc.stdin.flush()

        ecrire(b"echo P193_OK\r")
        ecrire(b"read -p 'Q? [Y/n] ' r && echo \"REP=$r\"\r")
        ecrire(b"y\r")
        ecrire(b"exit\r")
        try:
            proc.stdin.close()
        except OSError:
            pass
        # EOF délibéré après exit : bash -i rend la main, wait borné.
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise AssertionError('bash -i natif ne se termine pas (régression ?)')
        t.join(timeout=10)
        with lock:
            tout = bytes(sortie)

        assert b"P193_OK" in tout, ('commande envoyée en \\r non exécutée — '
                                    'sortie=%r' % tout[-400:])
        print('OK  intégration : commande envoyée en \\r exécutée (P193_OK)')
        assert b"REP=y" in tout, ('réponse de prompt envoyée en \\r non lue par '
                                  'read — sortie=%r' % tout[-400:])
        print('OK  intégration : \'read\' valide la réponse [Y/n] (REP=y) '
              '— preuve apt upgrade')
        nus = _ONLCR.findall(tout)
        assert not nus, ('sortie traduite = escalier (\\n nu) : %d occurrence(s) '
                         '— sortie=%r' % (len(nus), tout[-400:]))
        print('OK  intégration : aucun \\n nu dans la sortie traduite '
              '(plus d\'escalier)')
    finally:
        for f in (proc.stdin, proc.stdout):
            try:
                f.close()
            except Exception:
                pass
        if proc.poll() is None:
            proc.kill()

print("\nTous les cas P193 sont valides.")
