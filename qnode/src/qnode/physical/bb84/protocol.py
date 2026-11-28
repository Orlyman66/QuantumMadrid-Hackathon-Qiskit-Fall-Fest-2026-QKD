"""BB84 simulado (Equipo 3). Versión MVP en Python puro, sin Qiskit.

Una ÚNICA ejecución del protocolo produce la clave en Alice Y en Bob (no se llama
a qkd() por separado en cada lado). Pasos:
  1. Canal cuántico: Alice prepara qubits (bit, base); Eve opcional; Bob mide en su base.
  2. Canal clásico: intercambio de bases -> sifting.
  3. Canal clásico: estimación de QBER sobre una muestra revelada (y descartada).
  4. Canal clásico: reconciliación (Cascade simplificado) + verificación por hash.
  5. Amplificación de privacidad -> 256 bits (SHA-256 aquí; Toeplitz en la versión completa).

Sustituir `_quantum_transmission` por un circuito Qiskit no cambia la interfaz.
"""
from __future__ import annotations

import hashlib
import random
import secrets
import uuid
from dataclasses import dataclass, field
from typing import Optional, Sequence

QBER_ABORT_THRESHOLD = 0.11
KEY_SIZE_BITS = 256


class ReconciliationError(Exception):
    def __init__(self, passes: int) -> None:
        super().__init__(f"Las claves no coinciden tras {passes} pasadas de reconciliación: se descarta el lote")


class QberTooHighError(Exception):
    def __init__(self, qber: float) -> None:
        super().__init__(f"QBER {qber:.2%} > {QBER_ABORT_THRESHOLD:.0%}: posible espía, se aborta")
        self.qber = qber


@dataclass
class Bb84Result:
    key_id: str
    key_alice: bytes = field(repr=False)
    key_bob: bytes = field(repr=False)
    qber: float
    n_qubits: int
    sifted_bits: int
    corrected_errors: int
    leaked_parity_bits: int
    reconciliation_passes: int


# ------------------------------------------------------------------ 1. canal cuántico
def _quantum_transmission(
    bits_a: Sequence[int],
    bases_a: Sequence[int],
    bases_b: Sequence[int],
    noise: float,
    eve: bool,
    rng: random.Random,
) -> list[int]:
    """Simula preparación + propagación + medida. Base 0 = Z (|0>,|1>), base 1 = X (|+>,|->)."""
    bits_b = []
    for bit, base_a, base_b in zip(bits_a, bases_a, bases_b, strict=True):
        sent_bit, sent_base = bit, base_a
        if eve:  # intercept-resend: Eve mide en base aleatoria y reenvía lo que obtuvo
            eve_base = rng.randint(0, 1)
            if eve_base != sent_base:
                sent_bit = rng.randint(0, 1)
            sent_base = eve_base
        measured = sent_bit if base_b == sent_base else rng.randint(0, 1)
        if rng.random() < noise:  # ruido del canal (bit-flip)
            measured ^= 1
        bits_b.append(measured)
    return bits_b


# ------------------------------------------------------------------ 4. reconciliación
def _parity(bits: Sequence[int], idx: Sequence[int]) -> int:
    return sum(bits[i] for i in idx) % 2


def _verify(alice: Sequence[int], bob: Sequence[int], seed: bytes) -> bool:
    """Verificación de errores: Alice publica un hash de su clave y Bob compara."""
    return hashlib.sha256(seed + bytes(alice)).digest() == hashlib.sha256(seed + bytes(bob)).digest()


def _cascade_lite(
    alice: list[int], bob: list[int], qber: float, max_passes: int, rng: random.Random
) -> tuple[int, int, int]:
    """Corrige `bob` in-place con paridades por bloques + bisección (Cascade sin backtracking).

    Sin backtracking, un bloque con un número PAR de errores pasa desapercibido; por eso se
    repiten pasadas con permutaciones aleatorias hasta que la verificación por hash coincide.
    Devuelve (errores_corregidos, bits_de_paridad_revelados, pasadas). Raises ReconciliationError.
    """
    corrected = leaked = 0
    base_block = max(4, int(0.73 / max(qber, 1e-3)))
    order = list(range(len(alice)))
    for n_pass in range(1, max_passes + 1):
        block = base_block * min(2 ** (n_pass - 1), 4)
        for start in range(0, len(order), block):
            idx = order[start:start + block]
            leaked += 1
            if _parity(alice, idx) == _parity(bob, idx):
                continue
            while len(idx) > 1:  # bisección hasta aislar el bit erróneo
                half = idx[: len(idx) // 2]
                leaked += 1
                idx = half if _parity(alice, half) != _parity(bob, half) else idx[len(idx) // 2:]
            bob[idx[0]] ^= 1
            corrected += 1
        rng.shuffle(order)
        if n_pass >= 4 and _verify(alice, bob, rng.randbytes(16)):
            return corrected, leaked, n_pass
    raise ReconciliationError(max_passes)


# ------------------------------------------------------------------ 5. amplificación de privacidad
def _privacy_amplification(bits: Sequence[int], seed: bytes) -> bytes:
    return hashlib.sha256(seed + bytes(bits)).digest()[: KEY_SIZE_BITS // 8]


# ------------------------------------------------------------------ orquestación
def run_bb84(
    bits_a: Sequence[int],
    bases_a: Sequence[int],
    bases_b: Sequence[int],
    noise: float = 0.0,
    eve: bool = False,
    sample_ratio: float = 0.1,
    max_passes: int = 16,
    seed: Optional[int] = None,
) -> Bb84Result:
    """Ejecuta BB84 completo. Raises QberTooHighError (espía/ruido) o ReconciliationError."""
    if not (len(bits_a) == len(bases_a) == len(bases_b)):
        raise ValueError("bits_a, bases_a y bases_b deben tener la misma longitud")
    rng = random.Random(seed if seed is not None else secrets.randbits(64))

    bits_b = _quantum_transmission(bits_a, bases_a, bases_b, noise, eve, rng)

    # 2. sifting (Bob publica bases, Alice responde qué posiciones coinciden)
    keep = [i for i in range(len(bits_a)) if bases_a[i] == bases_b[i]]
    alice = [bits_a[i] for i in keep]
    bob = [bits_b[i] for i in keep]

    # 3. QBER sobre una muestra que se revela y se descarta
    sample = set(rng.sample(range(len(alice)), max(1, int(len(alice) * sample_ratio))))
    errors = sum(alice[i] != bob[i] for i in sample)
    qber = errors / len(sample)
    if qber > QBER_ABORT_THRESHOLD:
        raise QberTooHighError(qber)
    alice = [b for i, b in enumerate(alice) if i not in sample]
    bob = [b for i, b in enumerate(bob) if i not in sample]
    if len(alice) < KEY_SIZE_BITS * 2:
        raise ValueError(f"Solo quedan {len(alice)} bits tras sifting/QBER: aumenta n_qubits")

    # 4. reconciliación
    corrected, leaked, n_passes = _cascade_lite(alice, bob, qber, max_passes, rng)

    # 5. amplificación (semilla pública, compartida por canal clásico)
    pa_seed = secrets.token_bytes(16)
    return Bb84Result(
        key_id=str(uuid.uuid4()),  # Alice asigna el key_ID y lo comunica por canal clásico
        key_alice=_privacy_amplification(alice, pa_seed),
        key_bob=_privacy_amplification(bob, pa_seed),
        qber=qber,
        n_qubits=len(bits_a),
        sifted_bits=len(keep),
        corrected_errors=corrected,
        leaked_parity_bits=leaked,
        reconciliation_passes=n_passes,
    )
