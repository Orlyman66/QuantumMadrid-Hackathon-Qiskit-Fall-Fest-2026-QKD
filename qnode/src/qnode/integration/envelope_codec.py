"""Construcción y serialización canónica de sobres C4 (Equipo 2)."""
from __future__ import annotations

from qnode.contracts import KeyId, OutboundMessage, SaeId
from qnode.contracts.peer_envelope import EnvelopeHeader, SecureEnvelope


class EnvelopeCodec:
    def build_header(
        self, message: OutboundMessage, src_node: str, src_sae: SaeId, dst_sae: SaeId, key_id: KeyId
    ) -> EnvelopeHeader:
        raise NotImplementedError

    def aad(self, header: EnvelopeHeader) -> bytes:
        """JSON canónico (claves ordenadas, sin espacios, UTF-8). Ambos nodos DEBEN
        producir exactamente los mismos bytes o el tag GCM fallará."""
        raise NotImplementedError

    def seal(self, header: EnvelopeHeader, nonce: bytes, ciphertext: bytes) -> SecureEnvelope:
        raise NotImplementedError

    def open(self, envelope: SecureEnvelope) -> tuple[EnvelopeHeader, bytes, bytes]:
        """Returns (header, nonce, ciphertext). Valida versión soportada."""
        raise NotImplementedError
