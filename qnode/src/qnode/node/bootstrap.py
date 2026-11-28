"""Composition root: ÚNICO sitio que conoce las implementaciones concretas de todas
las capas y las cablea según NodeSettings (mock vs real). Propiedad: integración conjunta."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import FastAPI

from qnode.contracts import KeyProviderPort, MessageHandlerPort, SecureChannelPort

from .config import NodeSettings


@dataclass
class NodeContainer:
    settings: NodeSettings
    key_provider: KeyProviderPort
    channel: SecureChannelPort
    app_handler: MessageHandlerPort


def build_key_provider(settings: NodeSettings) -> KeyProviderPort:
    raise NotImplementedError


def build_container(settings: NodeSettings) -> NodeContainer:
    # Orden: key_provider -> channel (necesita handler: romper ciclo con setter o lazy)
    #        -> ApplicationService(channel) -> EnvelopeReceiver(handler=app)
    raise NotImplementedError


def build_app(settings: NodeSettings) -> FastAPI:
    """Monta application.api.router + integration.peer_api.router + /health."""
    raise NotImplementedError
