"""Protección anti-replay (Equipo 2): ventana temporal + msg_id/key_ID ya vistos."""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from qnode.contracts.errors import QNodeError


class ReplayError(QNodeError):
    pass


class ReplayGuard:
    def __init__(self, window: timedelta = timedelta(seconds=60)) -> None:
        self._window = window
        self._seen: dict[UUID, datetime] = {}

    def check_and_register(self, msg_id: UUID, timestamp: datetime) -> None:
        """Raises ReplayError si msg_id ya visto o timestamp fuera de ventana."""
        raise NotImplementedError

    def purge_expired(self) -> None:
        raise NotImplementedError
