"""Fuente de aleatoriedad para BB84 (Equipo 3). Diagrama: "RNDGNR".

QrngHttpSource usa el endpoint proporcionado GET /api/v1/qrng?size=<bits>.
"""
from __future__ import annotations

from typing import Protocol


class RandomSourcePort(Protocol):
    def random_bits(self, n: int) -> list[int]: ...


class QrngHttpSource(RandomSourcePort):
    def __init__(self, base_url: str, chunk_bits: int = 4096) -> None:
        self._base_url = base_url
        self._chunk_bits = chunk_bits

    def random_bits(self, n: int) -> list[int]:
        raise NotImplementedError


class LocalCsprngSource(RandomSourcePort):
    """Fallback/tests: secrets.token_bytes."""

    def random_bits(self, n: int) -> list[int]:
        raise NotImplementedError


class SeededSource(RandomSourcePort):
    """Solo tests deterministas. NUNCA en producción."""

    def __init__(self, seed: int) -> None:
        self._seed = seed

    def random_bits(self, n: int) -> list[int]:
        raise NotImplementedError
