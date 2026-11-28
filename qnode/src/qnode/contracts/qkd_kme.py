"""CONTRATO C3 (interno al Equipo 3): enlace QKD (BB84) -> KME.

Separa "generar claves" (física/simulación, lento, puede fallar por QBER) de
"servir claves" (KME, rápido, ETSI 014). Permite desarrollar el KME con un
generador falso (`mocks.FakeQkdLink`) mientras BB84 madura.

PROPIEDAD: Equipo 3.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Protocol, Sequence, runtime_checkable

from .common import KeyId, QKey


@dataclass(frozen=True)
class DistilledBatch:
    """Resultado de una ejecución BB84 completa (tras Cascade + Privacy Amplification)."""

    batch_id: str
    keys: List[QKey]            # Troceadas en bloques de QKD_KEY_SIZE_BITS, key_ID asignado por Alice.
    qber: float
    raw_bits: int               # Qubits enviados.
    sifted_bits: int
    final_bits: int             # Tras PA. Tasa = final_bits / raw_bits.
    leaked_bits_ec: int         # Bits revelados en reconciliación (entra en el cálculo de PA).


@runtime_checkable
class KeySinkPort(Protocol):
    """Implementado por el KME. El enlace QKD deposita aquí."""

    def deposit(self, batch: DistilledBatch) -> None:
        """Pre: claves idénticas depositadas (o a depositar) en el KME par con los mismos key_IDs.
        Post: claves en estado PENDING hasta confirmar sincronía con el KME par.
        """
        ...

    def confirm(self, key_ids: Sequence[KeyId]) -> None:
        """Pasa a READY las claves confirmadas por el KME par."""
        ...

    def available(self) -> int:
        """Número de claves READY. Usado por el scheduler para decidir si lanzar BB84."""
        ...


@runtime_checkable
class QkdLinkPort(Protocol):
    """Implementado por physical.bb84.Bb84Session (real) o mocks.FakeQkdLink."""

    def run_batch(self, n_qubits: int) -> DistilledBatch:
        """Ejecuta una ronda completa BB84 con el peer.

        Raises: QberThresholdExceededError (lote descartado), QkdLinkError.
        """
        ...
