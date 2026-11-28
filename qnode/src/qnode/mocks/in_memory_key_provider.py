"""Mock C2 para el Equipo 2: un pool compartido en memoria entre dos "KMEs" lógicos.
Permite simular pool agotado, key_ID desconocido y latencia."""
from __future__ import annotations

from typing import List, Optional, Sequence

from qnode.contracts import KeyId, KeyProviderPort, QKey, SaeId
from qnode.contracts.integration_kme import Etsi014StatusDTO


class SharedKeyPool:
    def __init__(self, capacity: int = 100) -> None:
        self._capacity = capacity


class InMemoryKeyProvider(KeyProviderPort):
    def __init__(self, local_sae: SaeId, pool: SharedKeyPool, latency_s: float = 0.0) -> None:
        self._local_sae = local_sae
        self._pool = pool
        self._latency_s = latency_s

    def get_enc_keys(self, slave_sae_id: SaeId, number: int = 1) -> List[QKey]:
        raise NotImplementedError

    def get_dec_keys(self, master_sae_id: SaeId, key_ids: Sequence[KeyId]) -> List[QKey]:
        raise NotImplementedError

    def get_status(self, slave_sae_id: SaeId) -> Optional[Etsi014StatusDTO]:
        raise NotImplementedError
