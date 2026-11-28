"""Entrypoints: `qnode-node` (Nodo A/B) y `qnode-kme` (KME BB84 del Equipo 3)."""
from __future__ import annotations


def main() -> None:
    """NodeSettings.from_env() -> build_app() -> uvicorn.run(ssl...)."""
    raise NotImplementedError


def kme_main() -> None:
    """Arranca KmeService + KeyPoolReplenisher (Bb84Session o FakeQkdLink)."""
    raise NotImplementedError


if __name__ == "__main__":
    main()
