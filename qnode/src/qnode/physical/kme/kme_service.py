"""KME (Equipo 3): servidor ETSI GS QKD 014 respaldado por claves BB84 reales.

Debe ser drop-in replacement del simulador proporcionado: MISMAS rutas y JSON (contrato C2).
    GET /api/v1/keys/{slave_SAE_ID}/enc_keys?number=&size=
    GET /api/v1/keys/{master_SAE_ID}/dec_keys?key_ID=
    POST /api/v1/keys/{master_SAE_ID}/dec_keys   {"key_IDs":[{"key_ID":...}]}
    GET /api/v1/keys/{slave_SAE_ID}/status
Interno (KME <-> KME, no ETSI 014):
    POST /kme/v1/sync/confirm     {key_ids}   (confirmación de sincronía)
    POST /kme/v1/bb84/messages    Bb84ClassicalMessage   (canal clásico BB84)
"""
from __future__ import annotations

from fastapi import APIRouter

from qnode.contracts import QkdLinkPort, SaeId

from .key_store import InMemoryKeyStore

etsi014_router = APIRouter(prefix="/api/v1/keys", tags=["etsi-gs-qkd-014"])
internal_router = APIRouter(prefix="/kme/v1", tags=["kme-internal"])


class KeyPoolReplenisher:
    """Tarea de fondo: si store.available() < low_watermark, ejecuta link.run_batch()
    hasta high_watermark. Gestiona QberThresholdExceededError (reintenta + alerta)."""

    def __init__(self, store: InMemoryKeyStore, link: QkdLinkPort, low: int = 50, high: int = 500) -> None:
        self._store = store
        self._link = link
        self._low = low
        self._high = high

    async def run_forever(self) -> None:
        raise NotImplementedError


class KmeService:
    def __init__(self, kme_id: str, local_sae: SaeId, peer_kme_url: str, store: InMemoryKeyStore) -> None:
        self._kme_id = kme_id
        self._local_sae = local_sae
        self._peer_kme_url = peer_kme_url
        self._store = store
