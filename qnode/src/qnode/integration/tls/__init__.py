"""Capa 2 · Acceso mTLS: contextos TLS 1.3, PKI de desarrollo y puerta mTLS con identidad y revocación."""
from .contexts import client_ssl_context, server_ssl_context
from .gateway import IDENTITY_HEADER, MtlsGateway, RevocationList

__all__ = ["IDENTITY_HEADER", "MtlsGateway", "RevocationList", "client_ssl_context", "server_ssl_context"]
