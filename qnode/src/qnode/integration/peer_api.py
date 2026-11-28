"""Endpoint del canal clásico (Equipo 2 · Capa 2). C4 lado servidor.

    POST /peer/v1/envelopes  -> 202 DeliveryReceipt | 400 | 403 | 409 | 422

Debe servirse detrás de `tls.MtlsGateway`, que autentica al emisor por certificado
y añade la cabecera `X-Peer-Identity`. Aquí se comprueba que esa identidad coincide
con `header.src_sae_id`: un SAE con certificado válido no puede firmar sobres en nombre de otro.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, FastAPI, Header, HTTPException

from qnode.contracts import DeliveryReceipt
from qnode.contracts.errors import IntegrityError, KeyNotFoundError
from qnode.contracts.peer_envelope import PeerErrorCode, PeerErrorDTO, SecureEnvelope

from .envelope_codec import EnvelopeVersionError
from .replay_guard import ReplayError
from .secure_channel import EnvelopeReceiver, SenderMismatchError, WrongDestinationError
from .tls.gateway import IDENTITY_HEADER


def _error(status: int, code: PeerErrorCode, envelope: SecureEnvelope, detail: str) -> HTTPException:
    dto = PeerErrorDTO(code=code, msg_id=envelope.header.msg_id, detail=detail)
    return HTTPException(status, dto.model_dump(mode="json"))


def create_router(receiver: EnvelopeReceiver, allowed_peers: Optional[set[str]] = None) -> APIRouter:
    """`allowed_peers`: SAE IDs autorizados a enviar a este nodo (None = cualquiera con certificado válido)."""
    router = APIRouter(prefix="/peer/v1", tags=["peer"])

    @router.post("/envelopes", status_code=202, response_model=DeliveryReceipt)
    def receive_envelope(
        envelope: SecureEnvelope,
        peer_identity: str = Header(..., alias=IDENTITY_HEADER),
    ) -> DeliveryReceipt:
        if allowed_peers is not None and peer_identity not in allowed_peers:
            raise _error(403, PeerErrorCode.IDENTITY_MISMATCH, envelope,
                         f"'{peer_identity}' no está autorizado a enviar a este nodo")
        if peer_identity != envelope.header.src_sae_id:
            raise _error(403, PeerErrorCode.IDENTITY_MISMATCH, envelope,
                         f"certificado de '{peer_identity}' pero el sobre dice venir de '{envelope.header.src_sae_id}'")
        try:
            return receiver.receive(envelope)
        except KeyNotFoundError as exc:
            raise _error(409, PeerErrorCode.KEY_NOT_AVAILABLE, envelope, str(exc)) from exc
        except IntegrityError as exc:
            raise _error(422, PeerErrorCode.INTEGRITY_FAILURE, envelope, str(exc)) from exc
        except ReplayError as exc:
            raise _error(400, PeerErrorCode.REPLAY_DETECTED, envelope, str(exc)) from exc
        except EnvelopeVersionError as exc:
            raise _error(400, PeerErrorCode.UNSUPPORTED_VERSION, envelope, str(exc)) from exc
        except SenderMismatchError as exc:
            raise _error(403, PeerErrorCode.IDENTITY_MISMATCH, envelope, str(exc)) from exc
        except WrongDestinationError as exc:
            raise _error(400, PeerErrorCode.WRONG_DESTINATION, envelope, str(exc)) from exc

    return router


def create_peer_app(receiver: EnvelopeReceiver, allowed_peers: Optional[set[str]] = None) -> FastAPI:
    app = FastAPI(title="qnode · canal entre nodos (C4)")
    app.include_router(create_router(receiver, allowed_peers))
    return app
