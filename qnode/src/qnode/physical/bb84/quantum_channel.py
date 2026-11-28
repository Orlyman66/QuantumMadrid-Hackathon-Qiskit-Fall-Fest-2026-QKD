"""CANAL CUÁNTICO simulado (Equipo 3). Solo transporta qubits; nunca datos clásicos.

Base Z (rectilínea, 0): |0>, |1>      Base X (diagonal, 1): |+>, |->
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, Sequence


@dataclass(frozen=True)
class QubitPreparation:
    bit: int
    basis: int


class EavesdropperPort(Protocol):
    """Eve intercept-resend: introduce ~25 % QBER en los bits interceptados."""

    def intercept(self, preparations: Sequence[QubitPreparation]) -> Sequence[QubitPreparation]: ...


class QuantumChannelPort(Protocol):
    def transmit_and_measure(
        self, preparations: Sequence[QubitPreparation], bob_bases: Sequence[int]
    ) -> list[int]:
        """Prepara en Alice, propaga (ruido/pérdidas/Eve) y mide en Bob. Devuelve bits de Bob."""
        ...


class QiskitQuantumChannel(QuantumChannelPort):
    """Simulación con Qiskit Aer. Construir circuitos por lotes (no 1 circuito por qubit:
    ver riesgo R5 de latencia)."""

    def __init__(
        self,
        depolarizing_p: float = 0.0,
        loss_p: float = 0.0,
        eavesdropper: Optional[EavesdropperPort] = None,
        shots_batch: int = 1024,
    ) -> None:
        self._p = depolarizing_p
        self._loss = loss_p
        self._eve = eavesdropper
        self._batch = shots_batch

    def transmit_and_measure(
        self, preparations: Sequence[QubitPreparation], bob_bases: Sequence[int]
    ) -> list[int]:
        raise NotImplementedError


class InterceptResendEavesdropper(EavesdropperPort):
    def __init__(self, intercept_ratio: float = 1.0) -> None:
        self._ratio = intercept_ratio

    def intercept(self, preparations: Sequence[QubitPreparation]) -> Sequence[QubitPreparation]:
        raise NotImplementedError
