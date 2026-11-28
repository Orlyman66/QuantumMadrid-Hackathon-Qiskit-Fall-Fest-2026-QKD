"""Motor MPC (Equipo 1 · Capa 1): custodia distribuida de un secreto entre nodos.

Caso de uso de la arquitectura: un fragmento de la clave de firma (co-firmante MPC) se reparte
entre CPD1 y CPD2. Cada share viaja cifrada con una clave QKD distinta, por el canal seguro (Capa 2).
Ningún nodo por separado conoce el secreto; solo juntando `threshold` shares se reconstruye.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from qnode.contracts import InboundMessage, NodeId

from .secret_sharing import AdditiveSecretSharing, SecretSharingScheme, Share


class MpcSessionState(str, Enum):
    COLLECTING = "collecting"
    COMPUTING = "computing"
    DONE = "done"
    FAILED = "failed"


@dataclass
class MpcSession:
    session_id: str
    participants: list[NodeId]
    threshold: int = 0
    state: MpcSessionState = MpcSessionState.COLLECTING
    received: dict[int, Share] = field(default_factory=dict)  # por índice de participante


class MpcEngine:
    def __init__(self, scheme: Optional[SecretSharingScheme] = None, local_node: Optional[NodeId] = None) -> None:
        self._scheme = scheme or AdditiveSecretSharing()
        self._local = local_node
        self._sessions: dict[str, MpcSession] = {}
        self._lock = threading.Lock()

    def open_session(self, session_id: str, participants: list[NodeId], threshold: Optional[int] = None) -> MpcSession:
        if len(set(participants)) != len(participants) or len(participants) < 2:
            raise ValueError("Se necesitan al menos 2 participantes distintos")
        with self._lock:
            ses = self._sessions.get(session_id)
            if ses is None:
                ses = MpcSession(session_id, list(participants), threshold or len(participants))
                self._sessions[session_id] = ses
            return ses

    def create_shares(self, session_id: str, secret: int) -> dict[NodeId, Share]:
        ses = self._session(session_id)
        shares = self._scheme.split(secret, len(ses.participants), ses.threshold, session_id=session_id)
        por_nodo = dict(zip(ses.participants, shares, strict=True))
        if self._local in por_nodo:
            self._store(session_id, por_nodo[self._local])  # el nodo conserva su propia share
        return por_nodo

    def local_share(self, session_id: str) -> Share:
        """La share que custodia este nodo (para devolverla en una reconstrucción)."""
        ses = self._session(session_id)
        if self._local not in ses.participants:
            raise ValueError("Este nodo no participa en la sesión")
        indice = ses.participants.index(self._local) + 1
        try:
            return ses.received[indice]
        except KeyError:
            raise ValueError("Este nodo aún no tiene su share") from None

    def handle_share(self, message: InboundMessage) -> None:
        """Deserializa la share (correlation_id = session_id) y la acumula."""
        share = Share.from_bytes(message.payload)
        if message.correlation_id != share.session_id:
            raise ValueError("correlation_id no coincide con la sesión de la share")
        if share.session_id not in self._sessions:
            # Primer contacto: el emisor abre la sesión con él como participante 1 y este nodo como 2.
            if self._local is None:
                raise ValueError("Nodo local no configurado")
            self.open_session(share.session_id, [message.src_node, self._local])
        ses = self._session(share.session_id)
        if message.src_node not in ses.participants:
            raise ValueError(f"{message.src_node} no participa en la sesión {share.session_id}")
        # Una share solo puede ser la del emisor (devolución en co-firma) o la de este nodo (reparto).
        # Si no, un participante podría ocupar el hueco de un tercero y falsear la reconstrucción.
        permitidos = {ses.participants.index(message.src_node) + 1}
        if self._local in ses.participants:
            permitidos.add(ses.participants.index(self._local) + 1)
        if share.index not in permitidos:
            raise ValueError(f"{message.src_node} no puede aportar la share de índice {share.index}")
        self._store(share.session_id, share)

    def result(self, session_id: str) -> int:
        ses = self._session(session_id)
        if len(ses.received) < ses.threshold:
            raise ValueError(f"Faltan shares: {len(ses.received)}/{ses.threshold}")
        ses.state = MpcSessionState.DONE
        return self._scheme.reconstruct(list(ses.received.values()))

    def _session(self, session_id: str) -> MpcSession:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise ValueError(f"Sesión MPC {session_id} no abierta") from None

    def _store(self, session_id: str, share: Share) -> None:
        with self._lock:
            ses = self._sessions[session_id]
            if share.index in ses.received:
                raise ValueError(f"Share duplicada (índice {share.index}) en la sesión {session_id}")
            ses.received[share.index] = share
