"""BB84 simulado (Equipo 3).

Una ÚNICA ejecución del protocolo produce las claves en Alice Y en Bob:
  1. Canal cuántico: Alice prepara qubits (bit, base); Eve opcional; Bob mide en su base.
  2. Canal clásico: intercambio de bases -> sifting.
  3. Canal clásico: muestra de test revelada (y descartada) -> QBER por base (Z y X) y cotas
     de clave finita de Clopper-Pearson (`security.evaluate`). Aborta si la cota supera el 8 %.
  4. Canal clásico: reconciliación (Cascade o Hamming) + verificación por hash de Toeplitz.
  5. Amplificación de privacidad (Toeplitz) al presupuesto secreto n·(1-h(Qx)) - fugas - margen,
     troceado en claves de 256 bits (una por key_ID).

El canal se simula con NumPy. Los circuitos Qiskit / IBM (`qiskit_channel.py`) caracterizan el
canal con el ataque de Eve; no se usan qubit a qubit para generar la clave.
"""
from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass, field
from typing import Literal, Optional, Sequence, Union

import numpy as np

from .postprocessing import CascadeReconciler, HammingReconciler, ReconcilerPort, ToeplitzPrivacyAmplifier
from .security import DEFAULT_DELTA, QBER_ABORT_UPPER, FiniteKeyEstimate, evaluate

KEY_SIZE_BITS = 256
BitsLike = Union[Sequence[int], np.ndarray]
QBER_ABORT_THRESHOLD = QBER_ABORT_UPPER  # compatibilidad: el umbral se aplica a la cota superior


class QberTooHighError(Exception):
    def __init__(self, qber: float, estimate: Optional[FiniteKeyEstimate] = None) -> None:
        cota = f" (cota superior Z={estimate.upper_z:.2%}, X={estimate.upper_x:.2%})" if estimate else ""
        # Si el QBER observado es bajo, lo que supera el umbral es la incertidumbre estadística.
        self.small_sample = qber <= QBER_ABORT_UPPER / 2
        causa = ("muestra de test insuficiente para acotar el QBER: envía más qubits (--qubits)"
                 if self.small_sample else "posible espía")
        super().__init__(f"QBER {qber:.2%}{cota} > {QBER_ABORT_UPPER:.0%}: {causa}, se aborta")
        self.qber = qber
        self.estimate = estimate


class ReconciliationError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(f"{reason}: se descarta el lote")


@dataclass
class Bb84Result:
    key_ids: list[str]
    keys_alice: list[bytes] = field(repr=False)
    keys_bob: list[bytes] = field(repr=False)
    qber: float
    estimate: FiniteKeyEstimate
    n_qubits: int
    sifted_bits: int
    test_bits: int
    reconciled_bits: int
    corrected_errors: int
    leaked_bits: int
    reconciliation_passes: int
    secret_budget_bits: int

    # Compatibilidad: primera clave del lote.
    @property
    def key_id(self) -> str:
        return self.key_ids[0]

    @property
    def key_alice(self) -> bytes:
        return self.keys_alice[0]

    @property
    def key_bob(self) -> bytes:
        return self.keys_bob[0]


# ------------------------------------------------------------------ 1. canal cuántico
def _quantum_transmission(bits_a: np.ndarray, bases_a: np.ndarray, bases_b: np.ndarray,
                          noise: float, eve: bool, rng: np.random.Generator) -> np.ndarray:
    """Base 0 = Z (|0>,|1>), base 1 = X (|+>,|->). Medir en otra base da un bit aleatorio."""
    n = len(bits_a)
    sent_bit, sent_base = bits_a.copy(), bases_a.copy()
    if eve:  # intercept-resend: Eve mide en base aleatoria y reenvía lo que obtuvo
        eve_base = rng.integers(0, 2, n, dtype=np.uint8)
        sent_bit = np.where(eve_base == sent_base, sent_bit, rng.integers(0, 2, n, dtype=np.uint8))
        sent_base = eve_base
    measured = np.where(bases_b == sent_base, sent_bit, rng.integers(0, 2, n, dtype=np.uint8))
    return (measured ^ (rng.random(n) < noise)).astype(np.uint8)  # ruido del canal (bit-flip)


def _reconciler(kind: Literal["cascade", "hamming"]) -> ReconcilerPort:
    return CascadeReconciler() if kind == "cascade" else HammingReconciler()


# ------------------------------------------------------------------ orquestación
def run_bb84(
    bits_a: BitsLike,
    bases_a: BitsLike,
    bases_b: BitsLike,
    noise: float = 0.0,
    eve: bool = False,
    sample_ratio: float = 0.25,
    reconciler: Literal["cascade", "hamming"] = "cascade",
    delta: float = DEFAULT_DELTA,
    max_keys: Optional[int] = None,
    seed: Optional[int] = None,
) -> Bb84Result:
    """Ejecuta BB84 completo.

    `seed` solo para tests reproducibles: con semilla fija la clave es PREDECIBLE.
    Raises QberTooHighError (espía/ruido) o ReconciliationError (no se reconcilia o no hay presupuesto).
    """
    a_bits, a_bases, b_bases = (np.asarray(x, dtype=np.uint8) for x in (bits_a, bases_a, bases_b))
    if not (len(a_bits) == len(a_bases) == len(b_bases)):
        raise ValueError("bits_a, bases_a y bases_b deben tener la misma longitud")
    rng = np.random.default_rng(seed if seed is not None else secrets.randbits(128))

    b_bits = _quantum_transmission(a_bits, a_bases, b_bases, noise, eve, rng)

    # 2. sifting (Bob publica bases, Alice responde qué posiciones coinciden)
    sifted = np.flatnonzero(a_bases == b_bases)

    # 3. estimación de parámetros por base sobre una muestra revelada
    order = rng.permutation(sifted)
    n_test = int(len(order) * sample_ratio)
    test, rest = order[:n_test], np.sort(order[n_test:])
    errors = a_bits[test] != b_bits[test]
    in_z = a_bases[test] == 0
    est = evaluate(int(errors[in_z].sum()), int(in_z.sum()), int(errors[~in_z].sum()), int((~in_z).sum()), delta)
    qber = float(errors.mean()) if n_test else 1.0
    if not est.passed:
        raise QberTooHighError(qber, est)

    # 4. reconciliación (longitud múltiplo de 7 para que valga cualquier reconciliador)
    rest = rest[: len(rest) - len(rest) % 7]
    alice, bob = a_bits[rest], b_bits[rest]
    rec = _reconciler(reconciler).reconcile(alice, bob, qber, rng)
    if not rec.verified:
        raise ReconciliationError(f"Las claves no coinciden tras {rec.passes} pasadas de reconciliación")

    # 5. amplificación de privacidad al presupuesto secreto
    pa = ToeplitzPrivacyAmplifier()
    budget = pa.secret_budget(len(alice), est.upper_x, rec.leaked_bits)
    n_keys = budget // KEY_SIZE_BITS
    if max_keys is not None:
        n_keys = min(n_keys, max_keys)
    if n_keys < 1:
        raise ReconciliationError(f"Presupuesto secreto insuficiente ({budget} bits < {KEY_SIZE_BITS})")
    out_bits = n_keys * KEY_SIZE_BITS
    pa_seed = np.frombuffer(secrets.token_bytes(len(alice) + out_bits - 1), dtype=np.uint8) & 1  # semilla pública
    ka, kb = pa.amplify(alice, out_bits, pa_seed), pa.amplify(rec.bob_corrected, out_bits, pa_seed)
    if ka != kb:
        raise ReconciliationError("Las claves amplificadas no coinciden")
    step = KEY_SIZE_BITS // 8
    return Bb84Result(
        key_ids=[str(uuid.uuid4()) for _ in range(n_keys)],  # Alice asigna los key_ID
        keys_alice=[ka[i:i + step] for i in range(0, len(ka), step)],
        keys_bob=[kb[i:i + step] for i in range(0, len(kb), step)],
        qber=qber,
        estimate=est,
        n_qubits=len(a_bits),
        sifted_bits=len(sifted),
        test_bits=n_test,
        reconciled_bits=len(alice),
        corrected_errors=rec.corrected_errors,
        leaked_bits=rec.leaked_bits,
        reconciliation_passes=rec.passes,
        secret_budget_bits=budget,
    )
