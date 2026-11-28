"""Cifrado autenticado (Equipo 2). Usar `cryptography` (AESGCM); nunca implementar AES a mano."""
from __future__ import annotations

from typing import Protocol, Tuple

from qnode.contracts.peer_envelope import CipherSuite

NONCE_BYTES = 12
TAG_BYTES = 16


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
        raise NotImplementedError

    def decrypt(self, key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
        raise NotImplementedError


class HybridQkdPqcKeyDeriver:
    """(Futuro) clave_sesión = HKDF-SHA256(qkd_key || ml_kem_shared_secret, info=header).
    Si QKD o PQC se rompen por separado, la clave sigue siendo segura."""

    def derive(self, qkd_key: bytes, pqc_secret: bytes, info: bytes) -> bytes:
        raise NotImplementedError


def zeroize(buf: bytearray) -> None:
    """Best-effort: sobrescribe material de clave tras su uso (Python no lo garantiza)."""
    raise NotImplementedError
