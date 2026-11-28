"""Tipos comunes compartidos por los tres equipos.

PROPIEDAD: compartida. Cualquier cambio aquí requiere PR revisada por los 3 equipos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

CONTRACT_VERSION = "1.0.0"

# Identificador lógico de nodo ("A", "B", ...). Usado por la Capa de Aplicación.
NodeId = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]

# Identificador de SAE (Secure Application Entity) según ETSI GS QKD 014.
# Mismo patrón que el simulador proporcionado (routers/etsi_gs_qkd_014.py).
SaeId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._-]+$")]

KeyId = UUID

QKD_KEY_SIZE_BITS = 256  # Fijado por el simulador proporcionado y por AES-256.


class KeyState(str, Enum):
    """Ciclo de vida de una clave dentro de un KME (Capa 3)."""

    PENDING = "pending"        # Destilada localmente, aún no confirmada por el KME par.
    READY = "ready"            # Confirmada en ambos KMEs; puede entregarse por enc_keys.
    RESERVED = "reserved"      # Entregada al SAE master (A) vía enc_keys.
    CONSUMED = "consumed"      # Entregada al SAE slave (B) vía dec_keys. Debe borrarse.


@dataclass(frozen=True)
class QKey:
    """Material de clave simétrica entregado por un KME.

    Invariantes:
      - len(material) * 8 == QKD_KEY_SIZE_BITS
      - Un mismo key_id NUNCA se usa para cifrar dos mensajes distintos.
    """

    key_id: KeyId
    material: bytes = field(repr=False)  # repr=False: nunca loguear la clave.

    def __post_init__(self) -> None:
        if len(self.material) * 8 != QKD_KEY_SIZE_BITS:
            raise ValueError(f"Una QKey debe tener {QKD_KEY_SIZE_BITS} bits, no {len(self.material) * 8}")
