"""Almacén de claves del KME (Equipo 3). Implementa C3.KeySinkPort.

Máquina de estados por clave: PENDING -> READY -> RESERVED -> CONSUMED (-> borrada).
Debe ser thread-safe (FastAPI atiende peticiones concurrentes).
"""
from __future__ import annotations

from typing import Optional, Sequence

from qnode.contracts import DistilledBatch, KeyId, KeySinkPort, KeyState, QKey, SaeId


class InMemoryKeyStore(KeySinkPort):
    def __init__(self, max_keys: int = 10_000) -> None:
        self._max_keys = max_keys

    # ---- C3 (alimentado por BB84)
    def deposit(self, batch: DistilledBatch) -> None:
        raise NotImplementedError

    def confirm(self, key_ids: Sequence[KeyId]) -> None:
        raise NotImplementedError

    def available(self) -> int:
        raise NotImplementedError

    # ---- usado por KmeService (lado ETSI 014)
    def reserve_next(self, master_sae: SaeId, slave_sae: SaeId, n: int) -> list[QKey]:
        """READY -> RESERVED. Raises KeyExhaustedError si no hay n claves READY."""
        raise NotImplementedError

    def consume(self, key_id: KeyId, requester_sae: SaeId) -> QKey:
        """-> CONSUMED y borrado. Raises KeyNotFoundError. Verifica que requester sea el slave."""
        raise NotImplementedError

    def state_of(self, key_id: KeyId) -> Optional[KeyState]:
        raise NotImplementedError
