"""Contratos entre capas (Design by Contract). ÚNICA dependencia permitida entre equipos.

Regla de dependencias (verificable con import-linter):
    application  -> contracts
    integration  -> contracts
    physical     -> contracts
    node         -> application, integration, physical, mocks, contracts (composition root)
    application  -X-> integration / physical   (PROHIBIDO)
    integration  -X-> application / physical   (PROHIBIDO)
"""
from .app_integration import (
    ContentType,
    DeliveryReceipt,
    DeliveryStatus,
    InboundMessage,
    MessageHandlerPort,
    OutboundMessage,
    SecureChannelPort,
)
from .common import CONTRACT_VERSION, KeyId, KeyState, NodeId, QKey, SaeId
from .integration_kme import KeyProviderPort
from .qkd_kme import DistilledBatch, KeySinkPort, QkdLinkPort

__all__ = [
    "CONTRACT_VERSION",
    "ContentType",
    "DeliveryReceipt",
    "DeliveryStatus",
    "DistilledBatch",
    "InboundMessage",
    "KeyId",
    "KeyProviderPort",
    "KeySinkPort",
    "KeyState",
    "MessageHandlerPort",
    "NodeId",
    "OutboundMessage",
    "QKey",
    "QkdLinkPort",
    "SaeId",
    "SecureChannelPort",
]
