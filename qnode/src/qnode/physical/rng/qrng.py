"""QRNG (Equipo 3): bits aleatorios desde el endpoint proporcionado GET /api/v1/qrng."""
from __future__ import annotations

import base64

import httpx

MAX_BITS_PER_REQUEST = 8192


def qrng_bits(kme_url: str, n_bits: int, verify: bool = False) -> list[int]:
    """Devuelve `n_bits` bits (0/1) pidiéndolos al QRNG del KME en trozos.

    El parámetro `size` del endpoint va en BITS y debe ser múltiplo de 8.
    """
    bits: list[int] = []
    with httpx.Client(base_url=kme_url, verify=verify, timeout=5.0) as client:
        while len(bits) < n_bits:
            remaining = n_bits - len(bits)
            size = min(MAX_BITS_PER_REQUEST, ((remaining + 7) // 8) * 8)
            resp = client.get("/api/v1/qrng", params={"size": size})
            resp.raise_for_status()
            raw = base64.b64decode(resp.json()["key"])
            for byte in raw:
                bits.extend((byte >> (7 - i)) & 1 for i in range(8))
    return bits[:n_bits]
