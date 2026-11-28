"""Post-procesado clásico BB84 (Equipo 3): sifting -> QBER -> Cascade -> Privacy Amplification.
Funciones puras -> fáciles de testear sin Qiskit ni red."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

QBER_ABORT_THRESHOLD = 0.11  # Límite teórico BB84 (Shor-Preskill).


def sift(bits: Sequence[int], bases_self: Sequence[int], bases_peer: Sequence[int]) -> list[int]:
    """Conserva solo posiciones con base coincidente (~50 %)."""
    raise NotImplementedError


@dataclass(frozen=True)
class QberEstimate:
    qber: float
    sample_indices: list[int]   # Se DESCARTAN de la clave tras revelarlos.


def estimate_qber(alice: Sequence[int], bob: Sequence[int], sample_ratio: float, seed: int) -> QberEstimate:
    raise NotImplementedError


class ReconcilerPort(Protocol):
    def reconcile(self, key: list[int], qber: float) -> tuple[list[int], int]:
        """Returns (clave_corregida, bits_filtrados_al_canal)."""
        ...


class CascadeReconciler(ReconcilerPort):
    def __init__(self, passes: int = 4) -> None:
        self._passes = passes

    def reconcile(self, key: list[int], qber: float) -> tuple[list[int], int]:
        raise NotImplementedError


class ToeplitzPrivacyAmplifier:
    """Hash universal 2 (Toeplitz). Longitud final ≈ n·(1 - h(QBER)) - leaked_ec - margen."""

    def final_length(self, n: int, qber: float, leaked_ec: int, security_margin: int = 64) -> int:
        raise NotImplementedError

    def amplify(self, key: Sequence[int], out_len: int, seed: bytes) -> bytes:
        raise NotImplementedError
