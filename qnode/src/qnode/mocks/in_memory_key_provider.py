"""Mock C2 para el Equipo 2: un pool compartido en memoria entre "KMEs" lógicos.

Se comporta como un KME endurecido (Capa 3 de la arquitectura):
  - la clave queda ligada a (master, slave) al pedirla con enc_keys;
  - solo el slave registrado puede recuperarla, y una única vez;
  - el pool tiene capacidad finita (KeyExhaustedError al agotarse).
Permite simular pool agotado, key_ID desconocido y latencia sin red.
"""
from __future__ import annotations

import secrets
import threading
import time
import uuid
from typing import List, Optional, Sequence

from qnode.contracts import KeyId, KeyProviderPort, QKey, SaeId
from qnode.contracts.errors import KeyExhaustedError, KeyNotFoundError, KeyProviderError
from qnode.contracts.integration_kme import Etsi014StatusDTO


class SharedKeyPool:
    def __init__(self, capacity: int = 100) -> None:
        self._capacity = capacity
        self._issued = 0
        self._keys: dict[KeyId, tuple[bytes, SaeId, SaeId]] = {}
        self._lock = threading.Lock()

    def issue(self, master: SaeId, slave: SaeId) -> QKey:
        with self._lock:
            if self._issued >= self._capacity:
                raise KeyExhaustedError(retry_after_s=1.0)
            self._issued += 1
            kid, material = uuid.uuid4(), secrets.token_bytes(32)
            self._keys[kid] = (material, master, slave)
            return QKey(key_id=kid, material=material)

    def consume(self, key_id: KeyId, master: SaeId, requester: SaeId) -> QKey:
        with self._lock:
            entry = self._keys.get(key_id)
            if entry is None:
                raise KeyNotFoundError(f"key_ID {key_id} desconocido o ya consumido")
            material, m, s = entry
            if requester != s or master != m:
                raise KeyProviderError(f"SAE {requester} no autorizado para la clave {key_id}")
            del self._keys[key_id]
            return QKey(key_id=key_id, material=material)

    def remaining(self) -> int:
        with self._lock:
            return self._capacity - self._issued


class InMemoryKeyProvider(KeyProviderPort):
    def __init__(self, local_sae: SaeId, pool: SharedKeyPool, latency_s: float = 0.0) -> None:
        self._local_sae = local_sae
        self._pool = pool
        self._latency_s = latency_s

    def get_enc_keys(self, slave_sae_id: SaeId, number: int = 1) -> List[QKey]:
        time.sleep(self._latency_s)
        return [self._pool.issue(self._local_sae, slave_sae_id) for _ in range(number)]

    def get_dec_keys(self, master_sae_id: SaeId, key_ids: Sequence[KeyId]) -> List[QKey]:
        time.sleep(self._latency_s)
        return [self._pool.consume(k, master_sae_id, self._local_sae) for k in key_ids]

    def get_status(self, slave_sae_id: SaeId) -> Optional[Etsi014StatusDTO]:
        return None
