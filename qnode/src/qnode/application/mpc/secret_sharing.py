"""Secret sharing para MPC (Equipo 1). Diseño pendiente: aditivo vs Shamir."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


@dataclass(frozen=True)
class Share:
    session_id: str
    index: int          # Posición del participante (1..n).
    value: int          # Elemento del cuerpo finito.
    modulus: int


class SecretSharingScheme(Protocol):
    def split(self, secret: int, n: int, threshold: int) -> list[Share]: ...
    def reconstruct(self, shares: Sequence[Share]) -> int: ...


class AdditiveSecretSharing(SecretSharingScheme):
    """n-de-n aditivo mod p. Simple, ideal para sumas privadas."""

    def __init__(self, modulus: int) -> None:
        self._p = modulus

    def split(self, secret: int, n: int, threshold: int) -> list[Share]:
        raise NotImplementedError

    def reconstruct(self, shares: Sequence[Share]) -> int:
        raise NotImplementedError


class ShamirSecretSharing(SecretSharingScheme):
    """t-de-n (Shamir). Tolera la caída de nodos -> Disponibilidad (diagrama CIA)."""

    def __init__(self, modulus: int) -> None:
        self._p = modulus

    def split(self, secret: int, n: int, threshold: int) -> list[Share]:
        raise NotImplementedError

    def reconstruct(self, shares: Sequence[Share]) -> int:
        raise NotImplementedError
