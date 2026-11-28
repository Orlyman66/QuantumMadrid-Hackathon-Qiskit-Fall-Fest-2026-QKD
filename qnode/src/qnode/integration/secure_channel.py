"""Núcleo de la Capa de Integración (Equipo 2 · Capa 2 de la arquitectura).

QkdSecureChannel  -> lado emisor  (implementa C1.SecureChannelPort)
EnvelopeReceiver  -> lado receptor (procesa C4.SecureEnvelope y llama a C1.MessageHandlerPort)

La Aplicación (Capa 1) nunca ve claves ni key_IDs: entrega bytes y recibe bytes.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone

from qnode.contracts import (
    DeliveryReceipt,
    DeliveryStatus,
    InboundMessage,
    KeyProviderPort,
    MessageHandlerPort,
    NodeId,
    OutboundMessage,
    SaeId,
    SecureChannelPort,
)
from qnode.contracts.errors import DeliveryRejectedError, KeyNotFoundError, QNodeError
from qnode.contracts.peer_envelope import SecureEnvelope

from .crypto.aead import AeadCipher, zeroize
from .envelope_codec import EnvelopeCodec
from .peer_transport import PeerTransportPort
from .replay_guard import ReplayGuard


class WrongDestinationError(QNodeError):
    """El sobre va dirigido a otro nodo."""


class SenderMismatchError(QNodeError):
    """El nodo de origen declarado no corresponde al SAE autenticado por mTLS."""


class PeerDirectory:
    """Resuelve NodeId -> (SAE ID, URL del canal clásico). Cargado desde config."""

    def __init__(self, peers: dict[NodeId, tuple[SaeId, str]]) -> None:
        self._peers = dict(peers)

    def sae_id(self, node: NodeId) -> SaeId:
        try:
            return self._peers[node][0]
        except KeyError:
            raise DeliveryRejectedError(f"Nodo {node} no configurado como peer") from None

    def url(self, node: NodeId) -> str:
        try:
            return self._peers[node][1]
        except KeyError:
            raise DeliveryRejectedError(f"Nodo {node} no configurado como peer") from None

    def node_for_sae(self, sae_id: SaeId) -> NodeId:
        for node, (sae, _) in self._peers.items():
            if sae == sae_id:
                return node
        raise DeliveryRejectedError(f"SAE {sae_id} desconocido")


class QkdSecureChannel(SecureChannelPort):
    """Flujo send(): enc_keys -> AES-GCM (cabecera como AAD) -> sobre -> POST peer (mTLS) -> receipt."""

    def __init__(
        self,
        local_node: NodeId,
        local_sae_id: SaeId,
        key_provider: KeyProviderPort,
        cipher: AeadCipher,
        codec: EnvelopeCodec,
        transport: PeerTransportPort,
        peers: PeerDirectory,
        max_key_retries: int = 2,
    ) -> None:
        self._local_node = local_node
        self._local_sae_id = local_sae_id
        self._keys = key_provider
        self._cipher = cipher
        self._codec = codec
        self._transport = transport
        self._peers = peers
        self._max_key_retries = max_key_retries
        self.last_envelope: SecureEnvelope | None = None  # solo para demo/auditoría: no contiene la clave

    def send(self, message: OutboundMessage) -> DeliveryReceipt:
        if message.dst_node == self._local_node:
            raise DeliveryRejectedError("El destino no puede ser el nodo local")
        dst_sae = self._peers.sae_id(message.dst_node)
        url = self._peers.url(message.dst_node)
        for intento in range(self._max_key_retries + 1):
            qkey = self._keys.get_enc_keys(dst_sae, 1)[0]  # una clave QKD nueva por mensaje
            header = self._codec.build_header(message, self._local_node, self._local_sae_id, dst_sae, qkey.key_id)
            material = bytearray(qkey.material)
            try:
                nonce, ct = self._cipher.encrypt(bytes(material), message.payload, self._codec.aad(header))
            finally:
                zeroize(material)
            envelope = self._codec.seal(header, nonce, ct)
            self.last_envelope = envelope
            try:
                return self._transport.post_envelope(url, envelope)
            except KeyNotFoundError:
                if intento == self._max_key_retries:
                    raise DeliveryRejectedError("KEY_NOT_AVAILABLE: el KME del receptor no tiene la clave") from None
        raise DeliveryRejectedError("No se pudo entregar el mensaje")  # inalcanzable


class EnvelopeReceiver:
    """Flujo inbound: valida -> anti-replay -> dec_keys -> AES-GCM decrypt -> registra msg_id -> handler."""

    def __init__(
        self,
        local_node: NodeId,
        local_sae_id: SaeId,
        known_senders: Mapping[SaeId, NodeId],
        key_provider: KeyProviderPort,
        cipher: AeadCipher,
        codec: EnvelopeCodec,
        replay_guard: ReplayGuard,
        handler: MessageHandlerPort,
    ) -> None:
        self._local_node = local_node
        self._local_sae_id = local_sae_id
        # SAE -> nodo: la identidad del nodo emisor se DERIVA del SAE autenticado, nunca se cree a la cabecera.
        self._known_senders = dict(known_senders)
        self._keys = key_provider
        self._cipher = cipher
        self._codec = codec
        self._replay = replay_guard
        self._handler = handler

    def set_handler(self, handler: MessageHandlerPort) -> None:
        """Inyección diferida para romper el ciclo canal <-> aplicación (riesgo R13)."""
        self._handler = handler

    def receive(self, envelope: SecureEnvelope) -> DeliveryReceipt:
        """Pre: header.src_sae_id ya autenticado por mTLS (peer_api lo compara con el certificado).

        Raises (mapeados a HTTP en peer_api): KeyNotFoundError->409, IntegrityError->422,
        ReplayError->400, WrongDestinationError->400, SenderMismatchError->403.
        Todas las validaciones de cabecera van ANTES de dec_keys: un sobre inválido no consume claves.
        """
        header, nonce, ct = self._codec.open(envelope)
        if header.dst_node != self._local_node or header.dst_sae_id != self._local_sae_id:
            raise WrongDestinationError(
                f"Sobre para {header.dst_node}/{header.dst_sae_id}, "
                f"este nodo es {self._local_node}/{self._local_sae_id}"
            )
        if self._known_senders.get(header.src_sae_id) != header.src_node:
            raise SenderMismatchError(
                f"El SAE '{header.src_sae_id}' no corresponde al nodo de origen declarado '{header.src_node}'"
            )
        self._replay.check(header.msg_id, header.timestamp)
        qkeys = self._keys.get_dec_keys(header.src_sae_id, header.key_ids)
        material = bytearray(qkeys[0].material)
        try:
            payload = self._cipher.decrypt(bytes(material), nonce, ct, self._codec.aad(header))
        finally:
            zeroize(material)
        self._replay.register(header.msg_id, header.timestamp)  # solo tras verificar la integridad
        inbound = InboundMessage(
            msg_id=header.msg_id, src_node=header.src_node, payload=payload, content_type=header.content_type,
            correlation_id=header.correlation_id, metadata=header.metadata, key_id=header.key_ids[0],
            received_at=datetime.now(timezone.utc),
        )
        try:
            self._handler.on_message(inbound)
        except Exception as exc:  # el contrato C1 convierte cualquier rechazo de la Aplicación en REJECTED
            return DeliveryReceipt(msg_id=header.msg_id, status=DeliveryStatus.REJECTED, reason=str(exc))
        return DeliveryReceipt(msg_id=header.msg_id, status=DeliveryStatus.DELIVERED,
                               delivered_at=datetime.now(timezone.utc))
