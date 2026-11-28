"""Capa de Aplicación MVP (Equipo 1). Aquí entrará MPC/OT: de momento solo codifica texto."""
from __future__ import annotations


def app_prepare(message: str) -> bytes:
    """Alice: prepara el payload de negocio. Futuro: shares MPC / mensajes OT."""
    return message.encode("utf-8")


def app_receive(payload: bytes) -> str:
    """Bob: recibe el payload descifrado. Futuro: combinar shares / completar OT."""
    return payload.decode("utf-8")
