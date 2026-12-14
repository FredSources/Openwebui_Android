"""pydantic_monty — shim Android (le sandbox « Monty » n'est pas embarqué).

Open WebUI 0.14.0 importe `AsyncMonty`/`MontyError` au niveau module
(`utils/automations.py`, `utils/tool_sandbox.py`, `run_program`). Le vrai paquet
`pydantic-monty` est un métapaquet tirant deux binaires Rust
(`pydantic-monty-client` cp313 et `pydantic-monty-runtime` manylinux), sans
wheel Android dans le dépôt Chaquopy. Ce shim laisse l'import réussir ; le
sandbox étant désactivé par défaut (`ENABLE_TOOL_SANDBOX=false`), `AsyncMonty`
n'est jamais instancié. Toute instanciation réelle lève une erreur claire :
exécuter des « actions code » ou des « outils de workspace » dans le sandbox
Monty est indisponible sur cet appareil.
"""
from __future__ import annotations


class MontyError(Exception):
    """Erreur du sandbox Monty (runtime Rust absent de l'APK Android)."""


class AsyncMonty:
    """Stub du pool Monty — non disponible sur Android.

    L'import (`from pydantic_monty import AsyncMonty, MontyError`) réussit, mais
    toute utilisation réelle (une action code d'automatisation ou un outil de
    workspace exécuté dans le sandbox) échoue immédiatement avec un message
    explicite.
    """

    def __init__(self, *args, **kwargs):
        raise MontyError(
            "Le sandbox Monty (actions code / outils de workspace) n'est pas "
            "disponible sur cet appareil : il requiert un runtime Rust absent "
            "de l'APK Android. Utilisez des outils standards ou une action "
            "d'automatisation de type planificateur/webhook."
        )

    async def __aenter__(self):
        raise MontyError("sandbox Monty indisponible sur Android")

    async def __aexit__(self, *exc):
        return False
