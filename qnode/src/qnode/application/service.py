"""Fachada de la Capa de Aplicación (Equipo 1 · Capa 1 de la arquitectura).

- Saliente: usa `SecureChannelPort` (inyectado) para hablar con otros nodos. Nunca ve claves.
- Entrante: implementa `MessageHandlerPort` y despacha por `content_type`.
Casos de uso: réplica de copias de seguridad entre CPD y custodia MPC de un secreto.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from qnode.contracts import (
    ContentType,
    DeliveryReceipt,
    InboundMessage,
    MessageHandlerPort,
    NodeId,
    OutboundMessage,
    SecureChannelPort,
)

from .ledger.ledger import Ledger
from .mpc.engine import MpcEngine
from .ot.oblivious_transfer import ObliviousTransferService
from .replica.replicacion import ReplicaService


class ApplicationService(MessageHandlerPort):
    def __init__(
        self,
        node_id: NodeId,
        channel: Optional[SecureChannelPort] = None,
        mpc: Optional[MpcEngine] = None,
        ot: Optional[ObliviousTransferService] = None,
        ledger: Optional[Ledger] = None,
        replica: Optional[ReplicaService] = None,
    ) -> None:
        self._node_id = node_id
        self._channel = channel
        self._mpc = mpc or MpcEngine(local_node=node_id)
        self._ot = ot
        self._ledger = ledger
        self._replica = replica
        self.inbox: list[InboundMessage] = []

    def set_channel(self, channel: SecureChannelPort) -> None:
        """Inyección diferida (riesgo R13)."""
        self._channel = channel

    @property
    def mpc(self) -> MpcEngine:
        return self._mpc

    # ---------------------------------------------------------------- casos de uso
    def send_raw(self, dst_node: NodeId, payload: bytes) -> DeliveryReceipt:
        """Caso de uso mínimo para la demo A -> B (sin MPC)."""
        return self._ch().send(OutboundMessage(dst_node=dst_node, payload=payload))

    def replicate_file(self, dst_node: NodeId, path: Path) -> DeliveryReceipt:
        """Réplica HSM: envía una copia de seguridad; el destino verifica su SHA-256."""
        data, meta = ReplicaService.prepare(path)
        return self._ch().send(OutboundMessage(dst_node=dst_node, payload=data,
                                               content_type=ContentType.HSM_BACKUP, metadata=meta))

    def submit_private_input(self, session_id: str, value: int, peers: list[NodeId]) -> list[DeliveryReceipt]:
        """Reparte `value` en shares MPC y envía una share cifrada (clave QKD distinta) a cada peer."""
        participantes = [self._node_id] + [p for p in peers if p != self._node_id]
        self._mpc.open_session(session_id, participantes)
        shares = self._mpc.create_shares(session_id, value)
        return [
            self._ch().send(OutboundMessage(dst_node=nodo, payload=share.to_bytes(),
                                            content_type=ContentType.MPC_SHARE, correlation_id=session_id))
            for nodo, share in shares.items() if nodo != self._node_id
        ]

    def return_share(self, session_id: str, dst_node: NodeId) -> DeliveryReceipt:
        """Co-firma: este nodo entrega su share al nodo que debe reconstruir (por el canal QKD)."""
        share = self._mpc.local_share(session_id)
        return self._ch().send(OutboundMessage(dst_node=dst_node, payload=share.to_bytes(),
                                               content_type=ContentType.MPC_SHARE, correlation_id=session_id))

    # ---------------------------------------------------------------- MessageHandlerPort
    def on_message(self, message: InboundMessage) -> None:
        if message.content_type == ContentType.MPC_SHARE:
            return self._mpc.handle_share(message)
        if message.content_type == ContentType.HSM_BACKUP:
            if self._replica is None:
                raise ValueError("Este nodo no acepta réplicas")
            self._replica.receive(message)
            return None
        if message.content_type == ContentType.RAW:
            self.inbox.append(message)
            return None
        if message.content_type == ContentType.OT_MESSAGE and self._ot is not None:
            return self._ot.handle_message(message)
        if message.content_type == ContentType.LEDGER_BLOCK and self._ledger is not None:
            return self._ledger.handle_block(message)
        raise ValueError(f"Tipo {message.content_type.value} no soportado en este nodo")

    def _ch(self) -> SecureChannelPort:
        if self._channel is None:
            raise RuntimeError("Canal seguro no configurado")
        return self._channel
