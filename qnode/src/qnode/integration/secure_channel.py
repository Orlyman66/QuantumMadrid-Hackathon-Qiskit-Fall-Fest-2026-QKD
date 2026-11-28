"""Núcleo de la Capa de Integración (Equipo 2).

QkdSecureChannel  -> lado emisor  (implementa C1.SecureChannelPort)
EnvelopeReceiver  -> lado receptor (procesa C4.SecureEnvelope y llama a C1.MessageHandlerPort)
"""
from __future__ import annotations

from qnode.contracts import (
    DeliveryReceipt,
    KeyProviderPort,
    MessageHandlerPort,
    NodeId,
    OutboundMessage,
    SaeId,
    SecureChannelPort,
)
from qnode.contracts.peer_envelope import SecureEnvelope

from .crypto.aead import AeadCipher
from .envelope_codec import EnvelopeCodec
from .peer_transport import PeerTransportPort
from .replay_guard import ReplayGuard


class PeerDirectory:
    """Resuelve NodeId -> (SAE ID, URL del canal clásico). Cargado desde config."""

    def __init__(self, peers: dict[NodeId, tuple[SaeId, str]]) -> None:
        self._peers = peers

    def sae_id(self, node: NodeId) -> SaeId:
        raise NotImplementedError

    def url(self, node: NodeId) -> str:
        raise NotImplementedError

    def node_for_sae(self, sae_id: SaeId) -> NodeId:
        raise NotImplementedError


class QkdSecureChannel(SecureChannelPort):
    """Flujo send(): enc_keys -> AES-GCM -> envelope -> POST peer -> receipt."""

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

    def send(self, message: OutboundMessage) -> DeliveryReceipt:
        # 1. dst_sae = peers.sae_id(message.dst_node)
        # 2. key = keys.get_enc_keys(dst_sae, 1)[0]
        # 3. header = codec.build_header(...); aad = codec.aad(header)
        # 4. nonce, ct = cipher.encrypt(key.material, message.payload, aad); zeroize(key)
        # 5. receipt = transport.post_envelope(peers.url(dst), envelope)
        # 6. si KEY_NOT_AVAILABLE -> reintentar con clave nueva (max_key_retries)
        raise NotImplementedError


class EnvelopeReceiver:
    """Flujo inbound: valida -> anti-replay -> dec_keys -> AES-GCM decrypt -> handler."""

    def __init__(
        self,
        local_node: NodeId,
        key_provider: KeyProviderPort,
        cipher: AeadCipher,
        codec: EnvelopeCodec,
        replay_guard: ReplayGuard,
        handler: MessageHandlerPort,
    ) -> None:
        self._local_node = local_node
        self._keys = key_provider
        self._cipher = cipher
        self._codec = codec
        self._replay = replay_guard
        self._handler = handler

    def receive(self, envelope: SecureEnvelope) -> DeliveryReceipt:
        """Raises (mapeados a HTTP en peer_api): KeyNotFoundError->409,
        IntegrityError->422, ReplayError->400, otros->500."""
        raise NotImplementedError
