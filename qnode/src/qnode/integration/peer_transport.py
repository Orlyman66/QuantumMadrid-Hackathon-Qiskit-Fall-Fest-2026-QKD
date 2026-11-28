"""Transporte del canal clásico entre Integraciones (Equipo 2). C4 lado cliente."""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Protocol

from qnode.contracts import DeliveryReceipt
from qnode.contracts.peer_envelope import SecureEnvelope


class PeerTransportPort(Protocol):
    def post_envelope(self, peer_url: str, envelope: SecureEnvelope) -> DeliveryReceipt:
        """Raises PeerUnreachableError, DeliveryRejectedError, KeyNotFoundError (409)."""
        ...


class HttpPeerTransport(PeerTransportPort):
    """POST {peer_url}/peer/v1/envelopes sobre HTTPS TLS 1.3 (mTLS entre nodos)."""

    def __init__(
        self,
        client_cert: Optional[Path] = None,
        client_key: Optional[Path] = None,
        ca_cert: Optional[Path] = None,
        timeout_s: float = 5.0,
    ) -> None:
        self._client_cert = client_cert
        self._client_key = client_key
        self._ca_cert = ca_cert
        self._timeout_s = timeout_s

    def post_envelope(self, peer_url: str, envelope: SecureEnvelope) -> DeliveryReceipt:
        raise NotImplementedError
