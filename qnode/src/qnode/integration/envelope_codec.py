"""Construcción y serialización canónica de sobres C4 (Equipo 2 · Capa 2).

Toda la cabecera (key_ID, origen, destino, msg_id, fecha, metadatos) se autentica como
AAD de AES-GCM: si alguien la modifica en tránsito, el descifrado falla (riesgo R8).
"""
from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone

from qnode.contracts import KeyId, OutboundMessage, SaeId
from qnode.contracts.errors import QNodeError
from qnode.contracts.peer_envelope import ENVELOPE_VERSION, CipherSuite, EnvelopeHeader, SecureEnvelope


class EnvelopeVersionError(QNodeError):
    """Versión o formato de sobre no soportado."""


class EnvelopeCodec:
    def build_header(
        self, message: OutboundMessage, src_node: str, src_sae: SaeId, dst_sae: SaeId, key_id: KeyId
    ) -> EnvelopeHeader:
        return EnvelopeHeader(
            msg_id=uuid.uuid4(),
            src_node=src_node,
            dst_node=message.dst_node,
            src_sae_id=src_sae,
            dst_sae_id=dst_sae,
            key_ids=[key_id],
            content_type=message.content_type,
            correlation_id=message.correlation_id,
            metadata=dict(message.metadata),
            timestamp=datetime.now(timezone.utc),
        )

    def aad(self, header: EnvelopeHeader) -> bytes:
        """JSON canónico (claves ordenadas, sin espacios, UTF-8). Ambos nodos DEBEN
        producir exactamente los mismos bytes o el tag GCM fallará."""
        datos = header.model_dump(mode="json")
        return json.dumps(datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def seal(self, header: EnvelopeHeader, nonce: bytes, ciphertext: bytes) -> SecureEnvelope:
        return SecureEnvelope(
            header=header,
            nonce=base64.b64encode(nonce).decode(),
            ciphertext=base64.b64encode(ciphertext).decode(),
        )

    def open(self, envelope: SecureEnvelope) -> tuple[EnvelopeHeader, bytes, bytes]:
        """Returns (header, nonce, ciphertext). Valida versión, suite y número de claves."""
        header = envelope.header
        if header.version != ENVELOPE_VERSION:
            raise EnvelopeVersionError(f"Versión de sobre {header.version} no soportada")
        if header.cipher_suite != CipherSuite.AES_256_GCM:
            raise EnvelopeVersionError(f"Suite {header.cipher_suite.value} no soportada")
        if len(header.key_ids) != 1:
            # Si no, un emisor podría hacer que el receptor consuma (y queme) varias claves por sobre.
            raise EnvelopeVersionError("AES-256-GCM usa exactamente 1 key_ID por sobre")
        return envelope.header, base64.b64decode(envelope.nonce), base64.b64decode(envelope.ciphertext)
