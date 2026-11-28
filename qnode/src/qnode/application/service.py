"""Fachada de la Capa de Aplicación (Equipo 1).

- Saliente: usa `SecureChannelPort` (inyectado) para hablar con otros nodos.
- Entrante: implementa `MessageHandlerPort` y despacha por `content_type`.
"""
from __future__ import annotations

from qnode.contracts import (
    ContentType,
    DeliveryReceipt,
    InboundMessage,
    MessageHandlerPort,
    NodeId,
    SecureChannelPort,
)

from .ledger.ledger import Ledger
from .mpc.engine import MpcEngine
from .ot.oblivious_transfer import ObliviousTransferService


class ApplicationService(MessageHandlerPort):
    def __init__(
        self,
        node_id: NodeId,
        channel: SecureChannelPort,
        mpc: MpcEngine,
        ot: ObliviousTransferService,
        ledger: Ledger,
    ) -> None:
        self._node_id = node_id
        self._channel = channel
        self._mpc = mpc
        self._ot = ot
        self._ledger = ledger

    # ---------------------------------------------------------------- casos de uso
    def submit_private_input(self, session_id: str, value: int, peers: list[NodeId]) -> list[DeliveryReceipt]:
        """Reparte `value` en shares MPC y envía una share cifrada a cada peer."""
        raise NotImplementedError

    def send_raw(self, dst_node: NodeId, payload: bytes) -> DeliveryReceipt:
        """Caso de uso mínimo para la demo A -> B (sin MPC)."""
        raise NotImplementedError

    # ---------------------------------------------------------------- MessageHandlerPort
    def on_message(self, message: InboundMessage) -> None:
        handlers = {
            ContentType.MPC_SHARE: self._mpc.handle_share,
            ContentType.OT_MESSAGE: self._ot.handle_message,
            ContentType.LEDGER_BLOCK: self._ledger.handle_block,
        }
        raise NotImplementedError(f"Despachar a {handlers}")
