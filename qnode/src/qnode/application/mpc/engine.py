"""Motor MPC (Equipo 1): gestiona sesiones, rondas y combinación de shares."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from qnode.contracts import InboundMessage, NodeId

from .secret_sharing import SecretSharingScheme, Share


class MpcSessionState(str, Enum):
    COLLECTING = "collecting"
    COMPUTING = "computing"
    DONE = "done"
    FAILED = "failed"


@dataclass
class MpcSession:
    session_id: str
    participants: list[NodeId]
    state: MpcSessionState = MpcSessionState.COLLECTING
    received: dict[NodeId, Share] = field(default_factory=dict)


class MpcEngine:
    def __init__(self, scheme: SecretSharingScheme) -> None:
        self._scheme = scheme
        self._sessions: dict[str, MpcSession] = {}

    def open_session(self, session_id: str, participants: list[NodeId]) -> MpcSession:
        raise NotImplementedError

    def create_shares(self, session_id: str, secret: int) -> dict[NodeId, Share]:
        raise NotImplementedError

    def handle_share(self, message: InboundMessage) -> None:
        """Deserializa la share (correlation_id = session_id) y la acumula."""
        raise NotImplementedError

    def result(self, session_id: str) -> int:
        raise NotImplementedError
