"""Mock C1 para el Equipo 1: entrega el mensaje en claro al handler del nodo destino
en el mismo proceso. Permite probar MPC/OT y la réplica A<->B sin QKD ni red.

    hub = LoopbackHub()
    chan_a = LoopbackSecureChannel("A", hub); chan_b = LoopbackSecureChannel("B", hub)
    hub.register("A", app_a); hub.register("B", app_b)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from qnode.contracts import (
    DeliveryReceipt,
    DeliveryStatus,
    InboundMessage,
    MessageHandlerPort,
    NodeId,
    OutboundMessage,
    SecureChannelPort,
)
from qnode.contracts.errors import DeliveryRejectedError, KeyExhaustedError


class LoopbackHub:
    def __init__(self) -> None:
        self._handlers: dict[NodeId, MessageHandlerPort] = {}

    def register(self, node: NodeId, handler: MessageHandlerPort) -> None:
        self._handlers[node] = handler

    def handler(self, node: NodeId) -> MessageHandlerPort:
        try:
            return self._handlers[node]
        except KeyError:
            raise DeliveryRejectedError(f"Nodo {node} no registrado en el hub") from None


class LoopbackSecureChannel(SecureChannelPort):
    def __init__(self, local_node: NodeId, hub: LoopbackHub, fail_every_n: int = 0) -> None:
        """fail_every_n > 0 simula KeyExhaustedError periódicos para probar reintentos."""
        self._local = local_node
        self._hub = hub
        self._fail_every_n = fail_every_n
        self._count = 0

    def send(self, message: OutboundMessage) -> DeliveryReceipt:
        self._count += 1
        if self._fail_every_n and self._count % self._fail_every_n == 0:
            raise KeyExhaustedError(retry_after_s=0.1)
        msg_id = uuid.uuid4()
        inbound = InboundMessage(
            msg_id=msg_id, src_node=self._local, payload=message.payload, content_type=message.content_type,
            correlation_id=message.correlation_id, metadata=dict(message.metadata), key_id=uuid.uuid4(),
            received_at=datetime.now(timezone.utc),
        )
        try:
            self._hub.handler(message.dst_node).on_message(inbound)
        except DeliveryRejectedError:
            raise
        except Exception as exc:
            return DeliveryReceipt(msg_id=msg_id, status=DeliveryStatus.REJECTED, reason=str(exc))
        return DeliveryReceipt(msg_id=msg_id, status=DeliveryStatus.DELIVERED, delivered_at=datetime.now(timezone.utc))
