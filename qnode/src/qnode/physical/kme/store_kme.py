"""OPCIÓN B (Equipo 3): KME ETSI GS QKD 014 respaldado por un almacén de claves BB84.

Mismas rutas y JSON que el simulador proporcionado -> el cliente (Equipo 2) no cambia.
Añade el endpoint interno que alimenta el almacén (el `addKeys` del pseudocódigo):

    POST /kme/v1/keys      {"keys":[{"key_ID": "...", "key": "<b64>"}]}   (BB84 -> KME)
    GET  /api/v1/keys/{slave_SAE_ID}/enc_keys?number=1&size=256          (ETSI 014)
    GET  /api/v1/keys/{master_SAE_ID}/dec_keys?key_ID=...                (ETSI 014)
    GET  /api/v1/keys/{slave_SAE_ID}/status                              (ETSI 014)
    GET  /api/v1/qrng                                                    (reutiliza el del simulador)

Diferencias con el simulador: la clave SÍ viene de BB84, cada clave se entrega una sola
vez por lado (luego se borra) y el pool puede agotarse (503).
"""
from __future__ import annotations

import base64
import threading
from collections import OrderedDict
from typing import Annotated, List
from uuid import UUID

from fastapi import FastAPI, HTTPException, Path, Query, status
from pydantic import BaseModel

KEY_SIZE_BITS = 256


class KeyDTO(BaseModel):
    key_ID: UUID
    key: str  # base64


class KeyContainerDTO(BaseModel):
    keys: List[KeyDTO]


class KeyStore:
    """Almacén thread-safe. Orden FIFO para que A y B consuman en el mismo orden."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ready: OrderedDict[UUID, bytes] = OrderedDict()

    def add(self, key_id: UUID, key: bytes) -> None:
        if len(key) * 8 != KEY_SIZE_BITS:
            raise ValueError(f"La clave debe tener {KEY_SIZE_BITS} bits")
        with self._lock:
            if key_id in self._ready:
                raise ValueError(f"key_ID duplicado: {key_id}")
            self._ready[key_id] = key

    def pop_next(self, n: int) -> list[tuple[UUID, bytes]]:
        with self._lock:
            if len(self._ready) < n:
                raise LookupError
            return [self._ready.popitem(last=False) for _ in range(n)]

    def pop(self, key_id: UUID) -> bytes:
        with self._lock:
            return self._ready.pop(key_id)  # KeyError si no existe

    def __len__(self) -> int:
        with self._lock:
            return len(self._ready)


def create_store_kme_app(kme_id: str, max_keys: int = 10_000) -> FastAPI:
    from quantummadrid_upm_hackathon_qiskit_fall_fest_2025_qkd.routers import qrng

    store = KeyStore()
    app = FastAPI(title=f"KME {kme_id} (ETSI GS QKD 014, respaldado por BB84)")
    app.include_router(qrng.router)
    app.state.store = store

    @app.post("/kme/v1/keys", status_code=status.HTTP_201_CREATED)
    def add_keys(body: KeyContainerDTO) -> dict[str, int]:
        try:
            for k in body.keys:
                store.add(k.key_ID, base64.b64decode(k.key))
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        return {"stored_key_count": len(store)}

    @app.get("/api/v1/keys/{slave_sae_id}/enc_keys", response_model=KeyContainerDTO)
    def get_enc_keys(
        slave_sae_id: Annotated[str, Path()],
        number: Annotated[int, Query(ge=1)] = 1,
        size: Annotated[int, Query()] = KEY_SIZE_BITS,
    ) -> KeyContainerDTO:
        if size != KEY_SIZE_BITS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"size fijo a {KEY_SIZE_BITS}")
        try:
            keys = store.pop_next(number)
        except LookupError:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "Pool de claves QKD agotado", headers={"Retry-After": "1"}
            ) from None
        return KeyContainerDTO(keys=[KeyDTO(key_ID=i, key=base64.b64encode(k).decode()) for i, k in keys])

    @app.get("/api/v1/keys/{master_sae_id}/dec_keys", response_model=KeyContainerDTO)
    def get_dec_keys(master_sae_id: Annotated[str, Path()], key_ID: Annotated[UUID, Query()]) -> KeyContainerDTO:
        try:
            key = store.pop(key_ID)
        except KeyError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"key_ID desconocido o ya consumido: {key_ID}") from None
        return KeyContainerDTO(keys=[KeyDTO(key_ID=key_ID, key=base64.b64encode(key).decode())])

    @app.get("/api/v1/keys/{slave_sae_id}/status")
    def get_status(slave_sae_id: Annotated[str, Path()]) -> dict[str, object]:
        return {
            "source_KME_ID": kme_id,
            "slave_SAE_ID": slave_sae_id,
            "key_size": KEY_SIZE_BITS,
            "stored_key_count": len(store),
            "max_key_count": max_keys,
            "max_key_per_request": 1,
        }

    return app
