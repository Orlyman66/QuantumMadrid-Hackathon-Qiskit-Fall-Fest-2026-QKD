"""CONTRATO C2: Capa de Integración (Equipo 2) <-> KME (Equipo 3). ETSI GS QKD 014.

Dos niveles de contrato:
  1. WIRE (HTTP/JSON): exactamente el subconjunto ETSI 014 que expone el simulador
     proporcionado (`quantummadrid_upm_hackathon_qiskit_fall_fest_2025_qkd`):
        GET /api/v1/keys/{slave_SAE_ID}/enc_keys?number=N&size=256
        GET /api/v1/keys/{master_SAE_ID}/dec_keys?key_ID=<uuid>
        -> 200 {"keys": [{"key_ID": "<uuid>", "key": "<base64>"}]}
     El KME real del Equipo 3 DEBE exponer exactamente esto (+ /status opcional),
     así el Equipo 2 integra hoy contra el simulador y mañana contra el KME BB84
     cambiando solo una URL.
  2. CÓDIGO: `KeyProviderPort`, que abstrae el cliente HTTP.

Códigos HTTP acordados (el simulador no los emite todos; el KME real sí):
  400 parámetros inválidos | 401 SAE no autorizado | 404 key_ID desconocido
  503 pool agotado (cabecera Retry-After opcional)

PROPIEDAD: compartida (Equipo 2 + Equipo 3).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel

from .common import KeyId, QKey, SaeId


# ------------------------------------------------------------------ DTOs wire (ETSI 014 §6)
class Etsi014KeyDTO(BaseModel):
    key_ID: KeyId
    key: str  # base64 estándar, sin '\n'


class Etsi014KeyContainerDTO(BaseModel):
    keys: List[Etsi014KeyDTO]


class Etsi014StatusDTO(BaseModel):
    """ETSI 014 §6.1 (Status). No lo implementa el simulador; sí el KME del Equipo 3."""

    source_KME_ID: str
    target_KME_ID: str
    master_SAE_ID: SaeId
    slave_SAE_ID: SaeId
    key_size: int
    stored_key_count: int
    max_key_count: int
    max_key_per_request: int
    max_key_size: int
    min_key_size: int


class Etsi014ErrorDTO(BaseModel):
    message: str
    details: Optional[List[Dict[str, Any]]] = None


# ------------------------------------------------------------------ Puerto (código)
@runtime_checkable
class KeyProviderPort(Protocol):
    """Lo que la Integración necesita de un KME. Implementaciones:
    - integration.kme_client.Etsi014HttpKeyProvider (real, HTTP)
    - mocks.InMemoryKeyProvider (tests unitarios, sin red)
    """

    def get_enc_keys(self, slave_sae_id: SaeId, number: int = 1) -> List[QKey]:
        """Lado emisor (master SAE). Obtiene claves nuevas compartidas con slave_sae_id.

        Pre:  number >= 1
        Post: len(result) == number; cada key_id es nuevo y ya está disponible
              (o lo estará) en el KME del slave.
        Raises: KeyExhaustedError, KmeUnavailableError, KeyProviderError.
        """
        ...

    def get_dec_keys(self, master_sae_id: SaeId, key_ids: Sequence[KeyId]) -> List[QKey]:
        """Lado receptor (slave SAE). Recupera claves por key_ID.

        Pre:  key_ids no vacío.
        Post: mismo orden y mismo material que recibió el master.
        Raises: KeyNotFoundError, KmeUnavailableError, KeyProviderError.
        """
        ...

    def get_status(self, slave_sae_id: SaeId) -> Optional[Etsi014StatusDTO]:
        """Devuelve None si el KME no soporta /status (p. ej. el simulador)."""
        ...
