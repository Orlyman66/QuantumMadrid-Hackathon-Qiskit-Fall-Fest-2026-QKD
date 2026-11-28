"""Oblivious Transfer 1-de-2 (Equipo 1).

Nota de diseño: un OT necesita varias rondas (sender <-> receiver). Cada ronda es un
`OutboundMessage(content_type=OT_MESSAGE, correlation_id="<ot_session>:<round>")`
y CONSUME UNA CLAVE QKD. Ver riesgo R3 (consumo de claves) en docs/architecture/README.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from qnode.contracts import InboundMessage, NodeId, SecureChannelPort


class OtRole(str, Enum):
    SENDER = "sender"
    RECEIVER = "receiver"


@dataclass(frozen=True)
class OtRoundMessage:
    ot_session_id: str
    round: int
    body: bytes

    def to_bytes(self) -> bytes:
        raise NotImplementedError

    @classmethod
    def from_bytes(cls, data: bytes) -> "OtRoundMessage":
        raise NotImplementedError


class ObliviousTransferSender:
    def __init__(self, m0: bytes, m1: bytes) -> None:
        self._m0, self._m1 = m0, m1

    def next_message(self, incoming: OtRoundMessage | None) -> OtRoundMessage | None:
        raise NotImplementedError


class ObliviousTransferReceiver:
    def __init__(self, choice_bit: int) -> None:
        self._c = choice_bit

    def next_message(self, incoming: OtRoundMessage | None) -> OtRoundMessage | None:
        raise NotImplementedError

    def output(self) -> bytes:
        raise NotImplementedError


class ObliviousTransferService:
    """Orquesta sesiones OT sobre el SecureChannelPort."""

    def __init__(self, channel: SecureChannelPort) -> None:
        self._channel = channel

    def start_as_sender(self, peer: NodeId, m0: bytes, m1: bytes) -> str:
        raise NotImplementedError

    def start_as_receiver(self, peer: NodeId, choice_bit: int) -> str:
        raise NotImplementedError

    def handle_message(self, message: InboundMessage) -> None:
        raise NotImplementedError
