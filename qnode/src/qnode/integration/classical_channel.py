"""Canal clásico Alice -> Bob (Equipo 2).

v1 (actual): en el mismo proceso, pero serializando a JSON para que lo que "viaja"
sea exactamente lo que viajaría por la red: key_ID + nonce + ciphertext, NUNCA la clave.
v2: sustituir `transmit` por un POST HTTPS a la FastAPI de Bob con el mismo JSON.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Packet:
    key_id: str
    nonce: bytes
    ciphertext: bytes

    def to_json(self) -> str:
        return json.dumps({
            "key_ID": self.key_id,
            "nonce": base64.b64encode(self.nonce).decode(),
            "ciphertext": base64.b64encode(self.ciphertext).decode(),
        })

    @classmethod
    def from_json(cls, raw: str) -> "Packet":
        d = json.loads(raw)
        return cls(d["key_ID"], base64.b64decode(d["nonce"]), base64.b64decode(d["ciphertext"]))


def transmit(packet: Packet) -> tuple[str, Packet]:
    """Devuelve (lo_que_viaja_por_el_cable, paquete_reconstruido_en_Bob)."""
    wire = packet.to_json()
    return wire, Packet.from_json(wire)
