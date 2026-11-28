"""Configuración del nodo por variables de entorno (QNODE_*). Mismo binario para A y B."""
from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel


class KeyProviderMode(str, Enum):
    MEMORY = "memory"     # mocks.InMemoryKeyProvider (tests, sin red)
    ETSI014 = "etsi014"   # integration.Etsi014HttpKeyProvider (simulador o KME BB84)


class ChannelMode(str, Enum):
    LOOPBACK = "loopback" # mocks.LoopbackSecureChannel (Equipo 1 aislado)
    QKD = "qkd"           # integration.QkdSecureChannel


class PeerConfig(BaseModel):
    node_id: str          # "B"
    sae_id: str           # "sae-b"
    url: str              # "https://node-b:8443"


class NodeSettings(BaseModel):
    node_id: str                          # QNODE_NODE_ID=A
    sae_id: str                           # QNODE_SAE_ID=sae-a
    listen_port: int = 8443
    kme_url: str                          # QNODE_KME_URL=https://kme-a:22222
    key_provider: KeyProviderMode = KeyProviderMode.ETSI014
    channel: ChannelMode = ChannelMode.QKD
    peers: list[PeerConfig] = []          # QNODE_PEERS='[{"node_id":"B",...}]'
    tls_cert: Optional[Path] = None
    tls_key: Optional[Path] = None
    tls_ca: Optional[Path] = None

    @classmethod
    def from_env(cls) -> "NodeSettings":
        raise NotImplementedError
