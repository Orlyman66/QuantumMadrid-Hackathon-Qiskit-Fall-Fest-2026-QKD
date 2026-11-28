"""Contextos TLS 1.3 con autenticación mutua. Sin `verify=False`: la CA es obligatoria (riesgo R11)."""
from __future__ import annotations

import ssl
from pathlib import Path
from typing import Optional


def client_ssl_context(ca_cert: Path, client_cert: Optional[Path] = None,
                       client_key: Optional[Path] = None) -> ssl.SSLContext:
    """Contexto de cliente: verifica al servidor contra `ca_cert` y presenta el certificado propio."""
    ctx = ssl.create_default_context(cafile=str(ca_cert))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    if client_cert:
        ctx.load_cert_chain(str(client_cert), str(client_key) if client_key else None)
    return ctx


def server_ssl_context(cert: Path, key: Path, ca_cert: Path) -> ssl.SSLContext:
    """Contexto de servidor: TLS 1.3 y certificado de cliente OBLIGATORIO firmado por `ca_cert`."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(str(cert), str(key))
    ctx.load_verify_locations(str(ca_cert))
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx
