# Check des tools — environnement Terminal (contre-expertise pydoide)

Date : 2026-12-01 14:20 UTC — Agent : opencode (mode terminal, hôte proot Termux→Debian)

## Contexte

Le rapport du harness **pydoide** signale `run_command` en panne :
`{"error": "HTTP error 500: Internal Server Error"}` sur une commande triviale
(`echo OK && date`, `wait:15`). Cette fiche vérifie l'environnement **réel** de
l'hôte (canal `shell` + binaires + filesystem + oracles Typst) pour déterminer
ce qui est opérationnel ici.

## 1. Canal de commande (contrat run_command)

| Cas | Commande | Résultat | Code |
|-----|----------|----------|------|
| Nominal | `echo OK && date` | `OK` + date | 0 |
| Attente (wait) | `sleep 3; echo fini_apres_wait` | sortie après 3 s | 0 |
| Échec | `command_inexistante_xyz` | `command not found` | 127 |

Le shell (/bin/bash 5.2.37, aarch64) exécute, attend et remonte les codes de
sortie : le contrat `run_command` est **satisfait** côté hôte. L'outil
`run_command` n'est pas un tool OpenCode local (seule permission commande :
`action: shell` dans `opencode.jsonc`) — c'est un canal du harness pydoide ;
le 500 est une défaillance de sa couche serveur, pas du terminal.

## 2. Binaires et versions

| Outil | Chemin | Version |
|-------|--------|---------|
| bash | /usr/bin/bash | 5.2.37 |
| python3 (outils) | /opt/opencode-venv/bin/python3 | 3.13.5 |
| python3 (projet) | .venv313/bin/python3 | 3.13.5 |
| typst | /usr/local/bin/typst | 0.15.1 |
| typstyle | /usr/local/bin/typstyle | présent |
| mmdc | /usr/bin/mmdc | 12.0.0 |
| git | /usr/bin/git | 2.47.3 |
| gh | /usr/bin/gh | 2.103.3 |
| curl | /usr/bin/curl | 8.14.1 |
| jq | /usr/bin/jq | 1.7 |

## 3. Filesystem (écriture)

| Chemin | État |
|--------|------|
| /tmp | écriture OK |
| /tmp/opencode | écriture OK |
| /root | écriture OK |
| /workspace | absent (chemin pydoide, non applicable en mode terminal) |
| /mnt/uploads | absent (idem) |

## 4. Oracles Typst

- `typst compile` (probe avec `@preview/ilm:2.1.0`) : **OK**, PDF 17 158 octets.
- `typstyle --check` / `--diff` : fonctionne ; détecte les écarts de format et
  propose le diff canonique (probe écrit en une ligne vs format multi-ligne).

## Conclusion

L'environnement terminal est **sain** : shell opérationnel (nominal/wait/échec),
binaires présents, filesystem écrivable sur les chemins effectifs, oracles Typst
fonctionnels. La panne `run_command` est localisée dans l'infrastructure du
harness pydoide (HTTP 500 hors de ce terminal) ; elle n'affecte ni le dépôt
openwebui-android ni ses skills, dont les validations passent par le canal
`shell` local (batterie 34/34 + test_fm.py, docs recompilées, CI GitHub verte).
