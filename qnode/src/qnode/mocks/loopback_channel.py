"""Mock C1 para el Equipo 1: entrega el mensaje en claro al handler del nodo destino
en el mismo proceso. Permite probar MPC/OT A<->B sin QKD ni red.

    hub = LoopbackHub()
    chan_a = LoopbackSecureChannel("A", hub); chan_b = LoopbackSecureChannel("B", hub)
    hub.register("A", app_a); hub.register("B", app_b)
"""
from __future__ import annotations

from qnode.contracts import DeliveryReceipt, MessageHandlerPort, NodeId, OutboundMessage, SecureChannelPort


class LoopbackHub:
    def __init__(self) -> None:
        self._handlers: dict[NodeId, MessageHandlerPort] = {}

    def register(self, node: NodeId, handler: MessageHandlerPort) -> None:
        raise NotImplementedError


class LoopbackSecureChannel(SecureChannelPort):
    def __init__(self, local_node: NodeId, hub: LoopbackHub, fail_every_n: int = 0) -> None:
        """fail_every_n > 0 simula KeyExhaustedError periódicos para probar reintentos."""
        self._local = local_node
        self._hub = hub
        self._fail_every_n = fail_every_n

    def send(self, message: OutboundMessage) -> DeliveryReceipt:
        raise NotImplementedError
