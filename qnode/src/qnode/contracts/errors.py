"""Jerarquía de errores del contrato. Cada capa SOLO lanza errores de esta jerarquía
hacia la capa superior (nunca excepciones de requests, cryptography, qiskit...).

PROPIEDAD: compartida.
"""
from __future__ import annotations

from typing import Optional


class QNodeError(Exception):
    """Raíz de todos los errores del sistema."""

    retryable: bool = False


# ---------------------------------------------------------------- C1 (App <-> Integración)
class SecureChannelError(QNodeError):
    """Error genérico del canal seguro visto por la Capa de Aplicación."""


class PeerUnreachableError(SecureChannelError):
    retryable = True


class DeliveryRejectedError(SecureChannelError):
    """El nodo destino rechazó el sobre (integridad, replay, versión...)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- C2 (Integración <-> KME)
class KeyProviderError(QNodeError):
    """Error al obtener claves vía ETSI GS QKD 014."""


class KeyExhaustedError(KeyProviderError):
    """Pool de claves agotado (HTTP 503 del KME). Se propaga a C1 como reintentable."""

    retryable = True

    def __init__(self, retry_after_s: Optional[float] = None) -> None:
        super().__init__(f"QKD key pool exhausted (retry_after={retry_after_s})")
        self.retry_after_s = retry_after_s


class KeyNotFoundError(KeyProviderError):
    """key_ID desconocido o no sincronizado en el KME del receptor."""


class KmeUnavailableError(KeyProviderError):
    retryable = True


# ---------------------------------------------------------------- C3 (QKD link -> KME)
class QkdLinkError(QNodeError):
    """Error en la generación/destilación de claves (Capa Física)."""


class QberThresholdExceededError(QkdLinkError):
    """QBER por encima del umbral: posible espía, el lote se descarta."""

    def __init__(self, qber: float, threshold: float) -> None:
        super().__init__(f"QBER {qber:.4f} > {threshold:.4f}")
        self.qber = qber
        self.threshold = threshold


# ---------------------------------------------------------------- Cripto (interno a Integración)
class IntegrityError(QNodeError):
    """Tag AES-GCM inválido: el mensaje fue manipulado o la clave no coincide."""
