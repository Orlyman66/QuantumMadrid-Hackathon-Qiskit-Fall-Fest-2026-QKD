"""Cliente ETSI GS QKD 014 (Equipo 2 · Capa 2). Implementa C2.KeyProviderPort sobre HTTPS con mTLS.

El SAE se autentica ante el KME con su certificado (ETSI 014 §5). La CA es obligatoria:
`verify=False` solo es posible con `allow_insecure_dev=True` explícito (riesgo R11).

Mapeo de errores HTTP -> contrato:
    503 -> KeyExhaustedError(retry_after)   404 -> KeyNotFoundError
    401/403 -> KeyProviderError (SAE no autorizado)
    5xx/timeout/conexión/TLS -> KmeUnavailableError   otros -> KeyProviderError
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import List, Optional, Sequence

import httpx

from qnode.contracts import KeyId, KeyProviderPort, QKey, SaeId
from qnode.contracts.errors import KeyExhaustedError, KeyNotFoundError, KeyProviderError, KmeUnavailableError
from qnode.contracts.integration_kme import Etsi014KeyContainerDTO, Etsi014StatusDTO

from .tls.contexts import client_ssl_context


class Etsi014HttpKeyProvider(KeyProviderPort):
    def __init__(
        self,
        base_url: str,
        client_cert: Optional[Path] = None,   # mTLS: el SAE se autentica ante el KME (ETSI 014 §5)
        client_key: Optional[Path] = None,
        ca_cert: Optional[Path] = None,
        timeout_s: float = 2.0,
        key_size_bits: int = 256,
        allow_insecure_dev: bool = False,     # SOLO desarrollo contra el simulador autofirmado
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client_cert = client_cert
        self._client_key = client_key
        self._ca_cert = ca_cert
        self._timeout_s = timeout_s
        self._key_size_bits = key_size_bits
        if ca_cert is None and self._base_url.startswith("https") and not allow_insecure_dev:
            raise ValueError("Se requiere ca_cert para verificar al KME (verify=False no está permitido)")
        if ca_cert is not None:
            self._verify: object = client_ssl_context(ca_cert, client_cert, client_key)
        else:
            self._verify = False

    # ------------------------------------------------------------------ API C2
    def get_enc_keys(self, slave_sae_id: SaeId, number: int = 1) -> List[QKey]:
        if number < 1:
            raise ValueError("number >= 1")
        r = self._get(f"/api/v1/keys/{slave_sae_id}/enc_keys", {"number": number, "size": self._key_size_bits})
        return self._to_qkeys(Etsi014KeyContainerDTO.model_validate(r.json()))

    def get_dec_keys(self, master_sae_id: SaeId, key_ids: Sequence[KeyId]) -> List[QKey]:
        if not key_ids:
            raise ValueError("key_ids no puede estar vacío")
        # El simulador y el KME del equipo 3 solo implementan la variante GET (una clave por llamada).
        keys: List[QKey] = []
        for kid in key_ids:
            r = self._get(f"/api/v1/keys/{master_sae_id}/dec_keys", {"key_ID": str(kid)})
            keys.extend(self._to_qkeys(Etsi014KeyContainerDTO.model_validate(r.json())))
        return keys

    def get_status(self, slave_sae_id: SaeId) -> Optional[Etsi014StatusDTO]:
        try:
            r = self._get(f"/api/v1/keys/{slave_sae_id}/status", {})
        except KeyNotFoundError:
            return None  # el simulador no implementa /status
        try:
            return Etsi014StatusDTO.model_validate(r.json())
        except ValueError:
            return None

    # ------------------------------------------------------------------ interno
    def _get(self, path: str, params: dict) -> httpx.Response:  # type: ignore[type-arg]
        try:
            with httpx.Client(base_url=self._base_url, verify=self._verify, timeout=self._timeout_s) as c:  # type: ignore[arg-type]
                r = c.get(path, params=params)
        except (httpx.TransportError, OSError) as exc:  # conexión, timeout o TLS rechazado
            raise KmeUnavailableError(f"KME no disponible: {type(exc).__name__}") from exc
        if r.status_code == 200:
            return r
        if r.status_code == 503:
            ra = r.headers.get("Retry-After")
            raise KeyExhaustedError(float(ra) if ra and ra.replace(".", "", 1).isdigit() else None)
        if r.status_code == 404:
            raise KeyNotFoundError(r.text)
        if r.status_code in (401, 403):
            raise KeyProviderError(f"SAE no autorizado por el KME ({r.status_code})")
        if r.status_code >= 500:
            raise KmeUnavailableError(f"KME respondió {r.status_code}")
        raise KeyProviderError(f"KME respondió {r.status_code}: {r.text}")

    @staticmethod
    def _to_qkeys(dto: Etsi014KeyContainerDTO) -> List[QKey]:
        return [QKey(key_id=k.key_ID, material=base64.b64decode(k.key)) for k in dto.keys]
