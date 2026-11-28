"""CANAL CLÁSICO de post-procesado BB84 (Equipo 3). Público pero DEBE ser AUTENTICADO
(si no, man-in-the-middle trivial). Distinto del canal de mensajes del Equipo 2.

Mensajes: bases, máscara de sifting, muestra QBER, paridades Cascade, seed PA, key_IDs.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Protocol

from pydantic import BaseModel


class Bb84MsgType(str, Enum):
    BASES = "bases"
    SIFT_MASK = "sift_mask"
    QBER_SAMPLE = "qber_sample"
    QBER_RESULT = "qber_result"
    CASCADE_PARITY_REQ = "cascade_parity_req"
    CASCADE_PARITY_RESP = "cascade_parity_resp"
    PA_SEED = "pa_seed"
    KEY_IDS = "key_ids"
    CONFIRM_HASH = "confirm_hash"
    ABORT = "abort"


class Bb84ClassicalMessage(BaseModel):
    session_id: str
    seq: int
    type: Bb84MsgType
    body: dict[str, Any]
    mac: str  # HMAC/Wegman-Carter con clave pre-compartida o reservada del pool anterior.


class ClassicalChannelPort(Protocol):
    def send(self, msg: Bb84ClassicalMessage) -> None: ...
    def receive(self, expected: Bb84MsgType, timeout_s: float = 5.0) -> Bb84ClassicalMessage: ...


class InProcessClassicalChannel(ClassicalChannelPort):
    """Alice y Bob en el mismo proceso (simulación rápida, tests)."""

    def send(self, msg: Bb84ClassicalMessage) -> None:
        raise NotImplementedError

    def receive(self, expected: Bb84MsgType, timeout_s: float = 5.0) -> Bb84ClassicalMessage:
        raise NotImplementedError


class HttpClassicalChannel(ClassicalChannelPort):
    """Alice y Bob en contenedores distintos (kme-a <-> kme-b)."""

    def __init__(self, peer_url: str, auth_key: bytes) -> None:
        self._peer_url = peer_url
        self._auth_key = auth_key

    def send(self, msg: Bb84ClassicalMessage) -> None:
        raise NotImplementedError

    def receive(self, expected: Bb84MsgType, timeout_s: float = 5.0) -> Bb84ClassicalMessage:
        raise NotImplementedError
