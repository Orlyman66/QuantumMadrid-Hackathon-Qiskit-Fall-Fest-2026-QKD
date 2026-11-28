"""CONTRATO C4: Integración A <-> Integración B por el CANAL CLÁSICO (wire format).

Endpoint expuesto por cada nodo:
    POST /peer/v1/envelopes   body: SecureEnvelope   -> 202 DeliveryReceipt
                                                     -> 409 KEY_NOT_AVAILABLE
                                                     -> 422 INTEGRITY_FAILURE
                                                     -> 400 VALIDATION / REPLAY
                                                     -> 403 IDENTITY_MISMATCH (el certificado mTLS
                                                        no corresponde a header.src_sae_id)

Reglas:
  - La CLAVE NUNCA viaja. Solo el key_ID (público, no secreto).
  - Todo el `header` se serializa canónicamente y se usa como AAD de AES-GCM,
    así cualquier manipulación de key_ID, src, dst, ts... invalida el tag.
  - nonce: 12 bytes aleatorios. Con una clave nueva por mensaje el riesgo de
    reutilización de nonce es nulo, pero se mantiene aleatorio por defensa en profundidad.

PROPIEDAD: Equipo 2 (ambos extremos son suyos). Documentado aquí por ser contrato entre nodos.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from .app_integration import ContentType
from .common import KeyId, NodeId, SaeId

ENVELOPE_VERSION = 1


class CipherSuite(str, Enum):
    AES_256_GCM = "AES-256-GCM"
    # Futuro: híbrido QKD + PQC (ML-KEM) -> clave = HKDF(qkd_key || mlkem_secret)
    AES_256_GCM_HYBRID_MLKEM = "AES-256-GCM+ML-KEM-768"


class EnvelopeHeader(BaseModel):
    """Autenticado (AAD) pero NO cifrado."""

    version: int = ENVELOPE_VERSION
    msg_id: UUID
    src_node: NodeId
    dst_node: NodeId
    src_sae_id: SaeId     # El receptor lo usa como master_SAE_ID en dec_keys.
    dst_sae_id: SaeId
    key_ids: List[KeyId] = Field(min_length=1)  # Normalmente 1; lista por si se combinan claves.
    cipher_suite: CipherSuite = CipherSuite.AES_256_GCM
    content_type: ContentType
    correlation_id: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)
    timestamp: datetime   # Ventana anti-replay.


class SecureEnvelope(BaseModel):
    header: EnvelopeHeader
    nonce: str        # base64(12 bytes)
    ciphertext: str   # base64(ct || tag16)


class PeerErrorCode(str, Enum):
    KEY_NOT_AVAILABLE = "KEY_NOT_AVAILABLE"
    INTEGRITY_FAILURE = "INTEGRITY_FAILURE"
    REPLAY_DETECTED = "REPLAY_DETECTED"
    UNSUPPORTED_VERSION = "UNSUPPORTED_VERSION"
    HANDLER_REJECTED = "HANDLER_REJECTED"
    IDENTITY_MISMATCH = "IDENTITY_MISMATCH"  # Capa 2: el emisor autenticado por mTLS no es quien dice el sobre
    WRONG_DESTINATION = "WRONG_DESTINATION"


class PeerErrorDTO(BaseModel):
    code: PeerErrorCode
    msg_id: Optional[UUID] = None
    detail: Optional[str] = None
