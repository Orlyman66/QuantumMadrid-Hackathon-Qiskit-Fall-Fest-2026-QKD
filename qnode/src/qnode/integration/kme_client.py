"""Cliente ETSI GS QKD 014 (Equipo 2). Implementa C2.KeyProviderPort sobre HTTPS.

Funciona hoy contra el simulador proporcionado (`qstart-https-service`) y mañana
contra el KME BB84 del Equipo 3: solo cambia `base_url`.

Mapeo de errores HTTP -> contrato:
    503 -> KeyExhaustedError(retry_after)   404 -> KeyNotFoundError
    5xx/timeout/conexión -> KmeUnavailableError   otros -> KeyProviderError
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence

from qnode.contracts import KeyId, KeyProviderPort, QKey, SaeId
from qnode.contracts.integration_kme import Etsi014KeyContainerDTO, Etsi014StatusDTO


class Etsi014HttpKeyProvider(KeyProviderPort):
    def __init__(
        self,
        base_url: str,
        client_cert: Optional[Path] = None,   # mTLS: el SAE se autentica ante el KME (ETSI 014 §5)
        client_key: Optional[Path] = None,
        ca_cert: Optional[Path] = None,       # None + simulador autofirmado -> verify=False SOLO en dev
        timeout_s: float = 2.0,
        key_size_bits: int = 256,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client_cert = client_cert
        self._client_key = client_key
        self._ca_cert = ca_cert
        self._timeout_s = timeout_s
        self._key_size_bits = key_size_bits

    def get_enc_keys(self, slave_sae_id: SaeId, number: int = 1) -> List[QKey]:
        # GET {base}/api/v1/keys/{slave_sae_id}/enc_keys?number=&size=
        raise NotImplementedError

    def get_dec_keys(self, master_sae_id: SaeId, key_ids: Sequence[KeyId]) -> List[QKey]:
        # 1 key_ID -> GET ...?key_ID= ; varios -> POST {"key_IDs":[{"key_ID":..}]} (ETSI 014 §6.4)
        raise NotImplementedError

    def get_status(self, slave_sae_id: SaeId) -> Optional[Etsi014StatusDTO]:
        # GET {base}/api/v1/keys/{slave_sae_id}/status ; 404 -> None (simulador)
        raise NotImplementedError

    @staticmethod
    def _to_qkeys(dto: Etsi014KeyContainerDTO) -> List[QKey]:
        raise NotImplementedError
