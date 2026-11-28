"""Cifrado autenticado (Equipo 2 · Capa 2). Usa `cryptography` (AESGCM); nunca AES a mano."""
from __future__ import annotations

import os
from typing import Protocol, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from qnode.contracts.errors import IntegrityError
from qnode.contracts.peer_envelope import CipherSuite

NONCE_BYTES = 12
TAG_BYTES = 16
KEY_BYTES = 32


class AeadCipher(Protocol):
    suite: CipherSuite

    def encrypt(self, key: bytes, plaintext: bytes, aad: bytes) -> Tuple[bytes, bytes]:
        """Returns (nonce, ciphertext||tag). Pre: len(key) == 32."""
        ...

    def decrypt(self, key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
        """Raises IntegrityError si el tag no verifica."""
        ...


class AesGcmCipher(AeadCipher):
    suite = CipherSuite.AES_256_GCM

    def encrypt(self, key: bytes, plaintext: bytes, aad: bytes) -> Tuple[bytes, bytes]:
        if len(key) != KEY_BYTES:
            raise ValueError("AES-256-GCM requiere una clave de 32 bytes")
        nonce = os.urandom(NONCE_BYTES)  # aleatorio: defensa en profundidad aunque la clave sea de un solo uso
        return nonce, AESGCM(bytes(key)).encrypt(nonce, plaintext, aad)

    def decrypt(self, key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
        if len(key) != KEY_BYTES or len(nonce) != NONCE_BYTES:
            raise IntegrityError("Clave o nonce con tamaño inválido")
        try:
            return AESGCM(bytes(key)).decrypt(nonce, ciphertext, aad)
        except InvalidTag as exc:
            raise IntegrityError("Tag AES-GCM inválido: sobre manipulado o clave distinta") from exc


class HybridQkdPqcKeyDeriver:
    """(Futuro) clave_sesión = HKDF-SHA256(qkd_key || ml_kem_shared_secret, info=header).
    Si QKD o PQC se rompen por separado, la clave sigue siendo segura."""

    def derive(self, qkd_key: bytes, pqc_secret: bytes, info: bytes) -> bytes:
        raise NotImplementedError


def zeroize(buf: bytearray) -> None:
    """Best-effort: sobrescribe material de clave tras su uso (Python no garantiza que no queden copias)."""
    for i in range(len(buf)):
        buf[i] = 0
