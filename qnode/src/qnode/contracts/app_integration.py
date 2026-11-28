"""CONTRATO C1: Capa de Aplicación (Equipo 1) <-> Capa de Integración (Equipo 2).

La Aplicación ve un "canal seguro punto a punto entre nodos". No sabe nada de
QKD, KMEs, key_IDs para cifrar, ni AES. Solo envía bytes opacos y recibe bytes opacos.

  - Equipo 1 programa contra `SecureChannelPort` y usa `mocks.LoopbackSecureChannel`.
  - Equipo 2 implementa `SecureChannelPort` en `integration.QkdSecureChannel`
    y llama a `MessageHandlerPort` cuando llega un mensaje.

PROPIEDAD: compartida (Equipo 1 + Equipo 2).
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, Optional, Protocol, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, Field

from .common import KeyId, NodeId

MAX_PAYLOAD_BYTES = 1 * 1024 * 1024  # 1 MiB. Mensajes MPC más grandes -> trocear en Capa 1.


class ContentType(str, Enum):
    """Tipos de payload de negocio. El Equipo 1 puede añadir valores (PR compartida)."""

    MPC_SHARE = "application/x-mpc-share"
    OT_MESSAGE = "application/x-ot-message"
    LEDGER_BLOCK = "application/x-ledger-block"
    HSM_BACKUP = "application/x-hsm-backup"  # Capa 1: réplica de copia de seguridad entre CPD
    RAW = "application/octet-stream"


class OutboundMessage(BaseModel):
    """Lo que la Aplicación entrega a la Integración para enviar."""

    dst_node: NodeId
    payload: bytes = Field(max_length=MAX_PAYLOAD_BYTES)
    content_type: ContentType = ContentType.RAW
    # Permite a la Capa 1 asociar rondas de un protocolo MPC/OT (sesión, ronda, paso).
    correlation_id: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)  # Viaja autenticado (AAD), NO cifrado.


class DeliveryStatus(str, Enum):
    DELIVERED = "delivered"      # B descifró y su Aplicación aceptó el mensaje.
    REJECTED = "rejected"        # B rechazó (integridad, replay, handler error).


class DeliveryReceipt(BaseModel):
    msg_id: UUID
    status: DeliveryStatus
    delivered_at: Optional[datetime] = None
    reason: Optional[str] = None


class InboundMessage(BaseModel):
    """Lo que la Integración entrega a la Aplicación tras descifrar."""

    msg_id: UUID
    src_node: NodeId
    payload: bytes
    content_type: ContentType
    correlation_id: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)
    key_id: KeyId  # Informativo/auditoría (trazabilidad de qué clave QKD protegió el mensaje).
    received_at: datetime


@runtime_checkable
class SecureChannelPort(Protocol):
    """Puerto de salida de la Capa de Aplicación. Implementado por el Equipo 2."""

    def send(self, message: OutboundMessage) -> DeliveryReceipt:
        """Cifra con clave QKD y entrega el mensaje al nodo destino.

        Pre:  message.dst_node es un peer configurado y != nodo local.
        Post: devuelve DeliveryReceipt con status DELIVERED, o lanza:
              - KeyExhaustedError (retryable) si no hay claves QKD.
              - PeerUnreachableError (retryable).
              - DeliveryRejectedError (no retryable).
        Garantía: cada llamada consume exactamente UNA clave QKD nueva.
        Garantía: la Aplicación nunca recibe ni ve material de clave.
        """
        ...


@runtime_checkable
class MessageHandlerPort(Protocol):
    """Puerto de entrada de la Capa de Aplicación. Implementado por el Equipo 1."""

    def on_message(self, message: InboundMessage) -> None:
        """Invocado por la Integración tras descifrar y verificar un mensaje.

        Pre:  el mensaje ya pasó verificación AES-GCM y anti-replay.
        Post: si retorna sin excepción, se responde DELIVERED al emisor.
              Si lanza, se responde REJECTED con el mensaje de la excepción.
        Debe ser rápido (< 1 s): el trabajo pesado de MPC se encola en Capa 1.
        """
        ...
