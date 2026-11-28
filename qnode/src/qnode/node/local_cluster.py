"""Composition root para un clúster local de nodos (Capa 1 + Capa 2) con mTLS real entre ellos.

Cablea, por nodo: ApplicationService (Capa 1) <-> QkdSecureChannel / EnvelopeReceiver (Capa 2)
y expone el canal C4 detrás de una MtlsGateway en 127.0.0.1.

El KME (Capa 3) se representa con `mocks.InMemoryKeyProvider`, que aplica las mismas reglas que
un KME endurecido (destinatario registrado, entrega única). Para usar un KME real basta con pasar
`key_provider_factory` que devuelva `integration.kme_client.Etsi014HttpKeyProvider` con mTLS.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from qnode.application.replica.replicacion import ReplicaService
from qnode.application.service import ApplicationService
from qnode.contracts import KeyProviderPort, NodeId, SaeId
from qnode.integration.crypto.aead import AesGcmCipher
from qnode.integration.envelope_codec import EnvelopeCodec
from qnode.integration.peer_api import create_peer_app
from qnode.integration.peer_transport import HttpPeerTransport
from qnode.integration.replay_guard import ReplayGuard
from qnode.integration.secure_channel import EnvelopeReceiver, PeerDirectory, QkdSecureChannel
from qnode.integration.tls import MtlsGateway
from qnode.integration.tls.pki_dev import Identity
from qnode.mocks.in_memory_key_provider import InMemoryKeyProvider, SharedKeyPool


@dataclass
class Node:
    node_id: NodeId
    sae_id: SaeId
    app: ApplicationService
    channel: QkdSecureChannel
    receiver: EnvelopeReceiver
    gateway: MtlsGateway
    key_provider: KeyProviderPort
    peers: dict[NodeId, tuple[SaeId, str]] = field(default_factory=dict)


@dataclass
class LocalCluster:
    nodes: dict[NodeId, Node]
    pool: Optional[SharedKeyPool]

    def stop(self) -> None:
        for n in self.nodes.values():
            n.gateway.stop()


def build_cluster(
    members: dict[NodeId, SaeId],
    pki: dict[str, Identity],
    work_dir: Path,
    key_provider_factory: Optional[Callable[[SaeId], KeyProviderPort]] = None,
    pool_capacity: int = 100,
) -> LocalCluster:
    pool = None
    if key_provider_factory is None:
        pool = SharedKeyPool(capacity=pool_capacity)
        key_provider_factory = lambda sae: InMemoryKeyProvider(sae, pool)  # noqa: E731
    ca = pki["ca"].cert
    cipher, codec = AesGcmCipher(), EnvelopeCodec()

    # 1. Receptores y gateways (necesitan su URL antes de construir los directorios de peers)
    parciales = {}
    for node_id, sae in members.items():
        kp = key_provider_factory(sae)
        app = ApplicationService(node_id, replica=ReplicaService(work_dir / f"recibido-{node_id}"))
        remitentes = {s: n for n, s in members.items() if n != node_id}
        receiver = EnvelopeReceiver(node_id, sae, remitentes, kp, cipher, codec, ReplayGuard(), handler=app)
        otros = set(remitentes)
        gateway = MtlsGateway(create_peer_app(receiver, allowed_peers=otros),
                              pki[sae].cert, pki[sae].key, ca).start()
        parciales[node_id] = (sae, kp, app, receiver, gateway)

    # 2. Canales salientes con mTLS hacia los demás nodos
    nodes = {}
    for node_id, (sae, kp, app, receiver, gateway) in parciales.items():
        peers = {n: (p[0], p[4].url) for n, p in parciales.items() if n != node_id}
        transport = HttpPeerTransport(pki[sae].cert, pki[sae].key, ca)
        channel = QkdSecureChannel(node_id, sae, kp, cipher, codec, transport, PeerDirectory(peers))
        app.set_channel(channel)
        nodes[node_id] = Node(node_id, sae, app, channel, receiver, gateway, kp, peers)
    return LocalCluster(nodes, pool)
