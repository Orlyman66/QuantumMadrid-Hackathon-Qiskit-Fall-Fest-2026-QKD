"""Orquestador BB84 (Equipo 3). Implementa C3.QkdLinkPort."""
from __future__ import annotations

from enum import Enum

from qnode.contracts import DistilledBatch, QkdLinkPort

from ..rng.random_source import RandomSourcePort
from .classical_channel import ClassicalChannelPort
from .postprocessing import CascadeReconciler, ToeplitzPrivacyAmplifier
from .quantum_channel import QuantumChannelPort


class Bb84Role(str, Enum):
    ALICE = "alice"   # Emisor de qubits y quien asigna key_IDs.
    BOB = "bob"


class Bb84Session(QkdLinkPort):
    def __init__(
        self,
        role: Bb84Role,
        rng: RandomSourcePort,
        quantum: QuantumChannelPort,
        classical: ClassicalChannelPort,
        reconciler: CascadeReconciler,
        amplifier: ToeplitzPrivacyAmplifier,
        key_size_bits: int = 256,
    ) -> None:
        self._role = role
        self._rng = rng
        self._quantum = quantum
        self._classical = classical
        self._reconciler = reconciler
        self._amplifier = amplifier
        self._key_size_bits = key_size_bits

    def run_batch(self, n_qubits: int) -> DistilledBatch:
        # ALICE: bits+bases (rng) -> quantum -> recibe bases Bob -> máscara -> QBER
        #        -> Cascade -> PA -> trocea en bloques 256 -> asigna UUID -> envía KEY_IDS
        # BOB:   bases (rng) -> mide -> envía bases -> ... -> recibe KEY_IDS
        raise NotImplementedError
