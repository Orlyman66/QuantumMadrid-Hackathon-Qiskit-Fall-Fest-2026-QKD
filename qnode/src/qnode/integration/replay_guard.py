"""Protección anti-replay (Equipo 2 · Capa 2): ventana temporal + msg_id ya vistos (riesgo R10)."""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from uuid import UUID

from qnode.contracts.errors import QNodeError


class ReplayError(QNodeError):
    pass


class ReplayGuard:
    def __init__(self, window: timedelta = timedelta(seconds=60), max_skew: timedelta = timedelta(seconds=5)) -> None:
        self._window = window
        self._max_skew = max_skew  # tolerancia a relojes adelantados
        self._seen: dict[UUID, datetime] = {}
        self._lock = threading.Lock()

    def check_and_register(self, msg_id: UUID, timestamp: datetime) -> None:
        """Raises ReplayError si msg_id ya visto o timestamp fuera de ventana."""
        self.check(msg_id, timestamp)
        self.register(msg_id, timestamp)

    def register(self, msg_id: UUID, timestamp: datetime) -> None:
        """Registra un msg_id ya verificado. Raises ReplayError si otro hilo se adelantó."""
        with self._lock:
            if msg_id in self._seen:
                raise ReplayError(f"msg_id {msg_id} ya recibido: reenvío detectado")
            self._seen[msg_id] = timestamp

    def check(self, msg_id: UUID, timestamp: datetime) -> None:
        """Comprueba sin registrar (para registrar solo tras verificar la integridad)."""
        ahora = datetime.now(timezone.utc)
        if timestamp.tzinfo is None:
            raise ReplayError("Marca de tiempo sin zona horaria")
        if timestamp < ahora - self._window:
            raise ReplayError(f"Sobre caducado: fuera de la ventana de {self._window.total_seconds():.0f} s")
        if timestamp > ahora + self._max_skew:
            raise ReplayError("Sobre con fecha futura")
        with self._lock:
            self._purge(ahora)
            if msg_id in self._seen:
                raise ReplayError(f"msg_id {msg_id} ya recibido: reenvío detectado")

    def purge_expired(self) -> None:
        with self._lock:
            self._purge(datetime.now(timezone.utc))

    def _purge(self, ahora: datetime) -> None:
        limite = ahora - self._window - self._max_skew
        for mid in [m for m, ts in self._seen.items() if ts < limite]:
            del self._seen[mid]
