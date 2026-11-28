"""Secret sharing para MPC (Equipo 1 · Capa 1).

- AdditiveSecretSharing: n-de-n. Cada share por separado es ruido uniforme; solo la suma da el secreto.
- ShamirSecretSharing: t-de-n. Tolera la caída de nodos (Disponibilidad en el diagrama CIA).
Todas las operaciones son módulo un primo p (por defecto, 2**127 - 1).
"""
from __future__ import annotations

import json
import secrets
from dataclasses import asdict, dataclass
from typing import Protocol, Sequence

PRIMO_DEFECTO = 2**127 - 1  # primo de Mersenne: cabe un secreto de 126 bits


@dataclass(frozen=True)
class Share:
    session_id: str
    index: int          # Posición del participante (1..n).
    value: int          # Elemento del cuerpo finito.
    modulus: int

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True).encode()

    @classmethod
    def from_bytes(cls, data: bytes) -> "Share":
        d = json.loads(data)
        return cls(session_id=str(d["session_id"]), index=int(d["index"]), value=int(d["value"]),
                   modulus=int(d["modulus"]))


class SecretSharingScheme(Protocol):
    def split(self, secret: int, n: int, threshold: int, session_id: str = "") -> list[Share]: ...
    def reconstruct(self, shares: Sequence[Share]) -> int: ...


def _check(secret: int, p: int, n: int, threshold: int) -> None:
    if not 0 <= secret < p:
        raise ValueError("El secreto debe estar en [0, p)")
    if not 1 <= threshold <= n or n < 2:
        raise ValueError("Se requiere n >= 2 y 1 <= threshold <= n")


class AdditiveSecretSharing(SecretSharingScheme):
    """n-de-n aditivo mod p. Simple, ideal para sumas privadas."""

    def __init__(self, modulus: int = PRIMO_DEFECTO) -> None:
        self._p = modulus

    def split(self, secret: int, n: int, threshold: int, session_id: str = "") -> list[Share]:
        _check(secret, self._p, n, threshold)
        if threshold != n:
            raise ValueError("El esquema aditivo es n-de-n: threshold debe ser n")
        valores = [secrets.randbelow(self._p) for _ in range(n - 1)]
        valores.append((secret - sum(valores)) % self._p)
        return [Share(session_id, i + 1, v, self._p) for i, v in enumerate(valores)]

    def reconstruct(self, shares: Sequence[Share]) -> int:
        return sum(s.value for s in shares) % self._p


class ShamirSecretSharing(SecretSharingScheme):
    """t-de-n (Shamir). Tolera la caída de nodos -> Disponibilidad (diagrama CIA)."""

    def __init__(self, modulus: int = PRIMO_DEFECTO) -> None:
        self._p = modulus

    def split(self, secret: int, n: int, threshold: int, session_id: str = "") -> list[Share]:
        _check(secret, self._p, n, threshold)
        coef = [secret] + [secrets.randbelow(self._p) for _ in range(threshold - 1)]
        return [Share(session_id, x, sum(c * pow(x, k, self._p) for k, c in enumerate(coef)) % self._p, self._p)
                for x in range(1, n + 1)]

    def reconstruct(self, shares: Sequence[Share]) -> int:
        # Interpolación de Lagrange en x = 0
        total = 0
        for i, si in enumerate(shares):
            num = den = 1
            for j, sj in enumerate(shares):
                if i != j:
                    num = num * (-sj.index) % self._p
                    den = den * (si.index - sj.index) % self._p
            total = (total + si.value * num * pow(den, -1, self._p)) % self._p
        return total
