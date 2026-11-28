"""Post-procesado clásico BB84 (Equipo 3): reconciliación, verificación y amplificación de privacidad.

Todo lo que se publica por el canal clásico se contabiliza como bits filtrados (`leaked`) y se
descuenta en la amplificación de privacidad. Dos reconciliadores intercambiables:
  - CascadeReconciler: paridades por bloques + bisección. Eficiente con QBER de ~1-5 %.
  - HammingReconciler: síndromes Hamming(7,4) (código del equipo, Q-Sentinel). Filtra 3/7 de
    los bits por pasada: solo compensa con QBER muy bajo (< ~0,5 %).
Ambos terminan con una verificación por hash universal (Toeplitz, 64 bits).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

VERIFY_BITS = 64


def toeplitz_hash(bits: np.ndarray, seed: np.ndarray, m: int) -> np.ndarray:
    """Hash universal-2 de Toeplitz: m bits de salida. Requiere len(seed) == len(bits) + m - 1."""
    bits = np.asarray(bits, dtype=np.uint8)
    seed = np.asarray(seed, dtype=np.uint8)
    n = len(bits)
    if len(seed) != n + m - 1:
        raise ValueError("La semilla Toeplitz debe medir len(bits) + m - 1")
    windows = np.lib.stride_tricks.sliding_window_view(seed, n)[:m, ::-1]
    out = np.empty(m, dtype=np.uint8)
    for start in range(0, m, 256):  # por trozos: no materializar una matriz m x n
        out[start:start + 256] = (windows[start:start + 256].astype(np.int64) @ bits) % 2
    return out


@dataclass(frozen=True)
class ReconciliationResult:
    bob_corrected: np.ndarray
    leaked_bits: int
    passes: int
    corrected_errors: int
    verified: bool


class ReconcilerPort(Protocol):
    def reconcile(self, alice: np.ndarray, bob: np.ndarray, qber: float,
                  rng: np.random.Generator) -> ReconciliationResult:
        """Simulación: recibe ambos lados, pero solo usa de Alice lo que ella publicaría."""
        ...


def _verify(alice: np.ndarray, bob: np.ndarray, rng: np.random.Generator) -> bool:
    seed = rng.integers(0, 2, len(alice) + VERIFY_BITS - 1, dtype=np.uint8)
    return bool(np.array_equal(toeplitz_hash(alice, seed, VERIFY_BITS), toeplitz_hash(bob, seed, VERIFY_BITS)))


class CascadeReconciler(ReconcilerPort):
    """Cascade simplificado (sin backtracking): pasadas con permutación aleatoria hasta verificar."""

    def __init__(self, max_passes: int = 16, min_passes: int = 4) -> None:
        self._max_passes = max_passes
        self._min_passes = min_passes

    def reconcile(self, alice: np.ndarray, bob: np.ndarray, qber: float,
                  rng: np.random.Generator) -> ReconciliationResult:
        a = np.asarray(alice, dtype=np.uint8)
        b = np.asarray(bob, dtype=np.uint8).copy()
        leaked = corrected = 0
        base_block = max(4, int(0.73 / max(qber, 1e-3)))
        order = np.arange(len(a))
        for n_pass in range(1, self._max_passes + 1):
            block = base_block * min(2 ** (n_pass - 1), 4)
            for start in range(0, len(order), block):
                idx = order[start:start + block]
                leaked += 1
                if a[idx].sum() % 2 == b[idx].sum() % 2:
                    continue
                while len(idx) > 1:  # bisección hasta aislar el bit erróneo
                    half = idx[: len(idx) // 2]
                    leaked += 1
                    idx = half if a[half].sum() % 2 != b[half].sum() % 2 else idx[len(idx) // 2:]
                b[idx[0]] ^= 1
                corrected += 1
            order = rng.permutation(len(a))
            if n_pass >= self._min_passes:
                leaked += VERIFY_BITS
                if _verify(a, b, rng):
                    return ReconciliationResult(b, leaked, n_pass, corrected, True)
        return ReconciliationResult(b, leaked, self._max_passes, corrected, False)


class HammingReconciler(ReconcilerPort):
    """Síndromes Hamming(7,4) sobre bloques permutados (código del equipo). len(alice) % 7 == 0."""

    _H = np.array([[(j >> i) & 1 for j in range(1, 8)] for i in range(3)], dtype=np.uint8)

    def __init__(self, max_passes: int = 4) -> None:
        self._max_passes = max_passes

    def reconcile(self, alice: np.ndarray, bob: np.ndarray, qber: float,
                  rng: np.random.Generator) -> ReconciliationResult:
        a = np.asarray(alice, dtype=np.uint8)
        b = np.asarray(bob, dtype=np.uint8).copy()
        if len(a) % 7:
            raise ValueError("HammingReconciler necesita una longitud múltiplo de 7")
        leaked = corrected = 0
        for n_pass in range(1, self._max_passes + 1):
            blocks = rng.permutation(len(a)).reshape(-1, 7)
            public = (a[blocks] @ self._H.T) % 2   # síndromes que Alice publica
            local = (b[blocks] @ self._H.T) % 2
            leaked += public.size
            syndrome = (public ^ local) @ np.array([1, 2, 4])
            bad = np.flatnonzero(syndrome)
            b[blocks[bad, syndrome[bad] - 1]] ^= 1
            corrected += len(bad)
            leaked += VERIFY_BITS
            if _verify(a, b, rng):
                return ReconciliationResult(b, leaked, n_pass, corrected, True)
        return ReconciliationResult(b, leaked, self._max_passes, corrected, False)


class ToeplitzPrivacyAmplifier:
    """Amplificación de privacidad con hash de Toeplitz y presupuesto de clave finita."""

    def __init__(self, security_margin_bits: int = 128) -> None:
        self._margin = security_margin_bits

    def secret_budget(self, n: int, phase_error_upper: float, leaked_bits: int) -> int:
        """Bits secretos extraíbles: n·(1 - h(Qx_sup)) - fugas - margen."""
        from .security import binary_entropy

        return int(n * (1 - binary_entropy(min(phase_error_upper, 0.5))) - leaked_bits - self._margin)

    def amplify(self, bits: np.ndarray, out_bits: int, seed: np.ndarray) -> bytes:
        return np.packbits(toeplitz_hash(bits, seed, out_bits)).tobytes()
