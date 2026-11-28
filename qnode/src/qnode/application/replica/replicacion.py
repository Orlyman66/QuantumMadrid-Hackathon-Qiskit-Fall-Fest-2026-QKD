"""Réplica de copias de seguridad entre CPD (Equipo 1 · Capa 1).

Caso de uso de la arquitectura: el servicio de réplica del CPD1 envía cada noche la copia
cifrada del material de claves al CPD2. La Capa 1 solo prepara bytes y metadatos:
  - metadatos (nombre, tamaño, SHA-256) viajan AUTENTICADOS como AAD por la Capa 2;
  - el receptor verifica el SHA-256 antes de aceptar el archivo y nunca escribe fuera
    de su directorio (sin rutas relativas ni absolutas en el nombre).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from qnode.contracts import InboundMessage
from qnode.contracts.app_integration import MAX_PAYLOAD_BYTES


class ReplicaError(ValueError):
    pass


class ReplicaService:
    def __init__(self, inbox_dir: Path) -> None:
        self._inbox = inbox_dir
        self.recibidas: list[Path] = []

    @staticmethod
    def prepare(path: Path) -> tuple[bytes, dict[str, str]]:
        data = path.read_bytes()
        if len(data) > MAX_PAYLOAD_BYTES:
            raise ReplicaError(f"{path.name} supera {MAX_PAYLOAD_BYTES} bytes: trocear (pendiente)")
        meta = {"nombre": path.name, "bytes": str(len(data)), "sha256": hashlib.sha256(data).hexdigest()}
        return data, meta

    def receive(self, message: InboundMessage) -> Path:
        nombre = message.metadata.get("nombre", "")
        if not nombre or Path(nombre).name != nombre or nombre in (".", ".."):
            raise ReplicaError(f"Nombre de archivo no permitido: {nombre!r}")
        if hashlib.sha256(message.payload).hexdigest() != message.metadata.get("sha256"):
            raise ReplicaError("SHA-256 no coincide: copia corrupta, se rechaza")
        self._inbox.mkdir(parents=True, exist_ok=True)
        destino = self._inbox / nombre
        destino.write_bytes(message.payload)
        self.recibidas.append(destino)
        return destino
