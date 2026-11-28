"""Transporte del canal clásico entre Integraciones (Equipo 2 · Capa 2). C4 lado cliente.

POST {peer_url}/peer/v1/envelopes sobre HTTPS TLS 1.3 con mTLS entre nodos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Protocol

import httpx

from qnode.contracts import DeliveryReceipt
from qnode.contracts.errors import DeliveryRejectedError, KeyNotFoundError, PeerUnreachableError
from qnode.contracts.peer_envelope import SecureEnvelope

from .tls.contexts import client_ssl_context


class PeerTransportPort(Protocol):
    def post_envelope(self, peer_url: str, envelope: SecureEnvelope) -> DeliveryReceipt:
        """Raises PeerUnreachableError, DeliveryRejectedError, KeyNotFoundError (409)."""
        ...


class HttpPeerTransport(PeerTransportPort):
    def __init__(
        self,
        client_cert: Optional[Path] = None,
        client_key: Optional[Path] = None,
        ca_cert: Optional[Path] = None,
        timeout_s: float = 5.0,
    ) -> None:
        if ca_cert is None:
            raise ValueError("El canal entre nodos exige ca_cert (mTLS); no se admite verify=False")
        self._ssl = client_ssl_context(ca_cert, client_cert, client_key)
        self._timeout_s = timeout_s

    def post_envelope(self, peer_url: str, envelope: SecureEnvelope) -> DeliveryReceipt:
        try:
            with httpx.Client(verify=self._ssl, timeout=self._timeout_s) as c:
                r = c.post(f"{peer_url.rstrip('/')}/peer/v1/envelopes", json=envelope.model_dump(mode="json"))
        except (httpx.TransportError, OSError) as exc:
            raise PeerUnreachableError(f"Nodo {peer_url} inaccesible: {type(exc).__name__}") from exc
        if r.status_code == 202:
            return DeliveryReceipt.model_validate(r.json())
        detalle = _detalle(r)
        if r.status_code == 409:
            raise KeyNotFoundError(detalle)
        raise DeliveryRejectedError(f"HTTP {r.status_code}: {detalle}")


def _detalle(r: httpx.Response) -> str:
    try:
        d = r.json()
    except ValueError:
        return r.text
    if isinstance(d, dict) and isinstance(d.get("detail"), dict):
        d = d["detail"]  # FastAPI envuelve el PeerErrorDTO en {"detail": ...}
    if isinstance(d, dict) and "code" in d:
        return f"{d['code']}: {d.get('detail')}"
    return str(d)
