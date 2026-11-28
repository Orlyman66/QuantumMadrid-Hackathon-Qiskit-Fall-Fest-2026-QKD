"""Análisis de seguridad BB84 (Equipo 3). Origen: `BB84_IBM_Qiskit.py` del equipo (Q-Sentinel).

Modelo: fotones individuales ideales y ataque colectivo de Pauli. Dos piezas:
  1. Ataque óptimo de Eve: isometría de Pauli y su información de Holevo sobre la base Z.
  2. Cotas de clave finita: cota superior de Clopper-Pearson sobre el QBER observado en
     cada base y fracción de clave secreta r = 1 - f_EC·h(Qz) - h(Qx).

Sin afirmaciones de clave finita completas ni de producción: es un modelo de demostración.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import beta as beta_dist

I2 = np.eye(2, dtype=complex)
PAULI_X = np.array([[0, 1], [1, 0]], complex)
PAULI_Y = np.array([[0, -1j], [1j, 0]], complex)
PAULI_Z = np.diag([1, -1]).astype(complex)
HADAMARD = np.array([[1, 1], [1, -1]], complex) / np.sqrt(2)
PAULIS = [I2, PAULI_X, PAULI_Y, PAULI_Z]
BASIS_CHANGE = {"Z": I2, "X": HADAMARD}

FEC = 1.16                 # Ineficiencia de la corrección de errores (f_EC).
QBER_ABORT_UPPER = 0.08    # Umbral sobre la COTA SUPERIOR del QBER (más estricto que el 11 % asintótico).
DEFAULT_DELTA = 0.001 / 2  # Probabilidad de fallo de cada cota de confianza.


# ------------------------------------------------------------------ entropías
def shannon(p: Sequence[float]) -> float:
    arr = np.asarray(p, float)
    arr = arr[arr > 1e-15]
    return float(-np.sum(arr * np.log2(arr)))


def binary_entropy(q: float) -> float:
    return shannon([q, 1 - q])


def von_neumann(rho: np.ndarray) -> float:
    ev = np.linalg.eigvalsh((rho + rho.conj().T) / 2)
    if ev.min() < -1e-9:
        raise ValueError("Estado no físico")
    return shannon(np.clip(ev, 0, None).tolist())


# ------------------------------------------------------------------ ataque de Pauli
def pauli_probabilities(qx: float, qz: float, t: float) -> np.ndarray:
    """Probabilidades (I, X, Y, Z) del canal de Pauli compatibles con (Qx, Qz); t = p(Y)."""
    p = np.array([1 - qx - qz + t, qz - t, t, qx - t])
    if p.min() < -1e-10:
        raise ValueError("Probabilidades de Pauli inválidas")
    return np.asarray(np.maximum(p, 0))


def isometry(p: np.ndarray) -> np.ndarray:
    """Isometría 2 -> 8 de Eve. Bob es el qubit menos significativo (q0); el entorno es q2q1."""
    return np.vstack([np.sqrt(v) * P for v, P in zip(p, PAULIS, strict=True)])


def joint_state(p: np.ndarray, bit: int, basis: str) -> np.ndarray:
    return np.asarray(isometry(p) @ BASIS_CHANGE[basis][:, bit])


def reduced_eve(v: np.ndarray) -> np.ndarray:
    a = np.asarray(v).reshape(4, 2)
    return np.asarray(a @ a.conj().T)


def holevo(states: Sequence[np.ndarray]) -> float:
    mixed = np.mean(np.stack(states), axis=0)
    return von_neumann(mixed) - float(np.mean([von_neumann(s) for s in states]))


def holevo_z(p: np.ndarray) -> float:
    """Información de Holevo de Eve sobre los bits en base Z (cálculo matricial)."""
    return holevo([reduced_eve(joint_state(p, b, "Z")) for b in (0, 1)])


def holevo_z_reference(p: np.ndarray) -> float:
    """Fórmula cerrada equivalente, usada para validar el cálculo matricial."""
    return shannon(p.tolist()) - binary_entropy(p[1] + p[2])


def optimize_eve(qx: float, qz: float) -> dict[str, Any]:
    """Ataque de Pauli que maximiza la información de Eve para unos QBER dados."""
    lo, hi = max(0.0, qx + qz - 1), min(qx, qz)
    if hi - lo < 1e-12:
        t = lo
    else:
        opt = minimize_scalar(lambda t: -holevo_z(pauli_probabilities(qx, qz, t)), bounds=(lo, hi),
                              method="bounded", options={"xatol": 1e-13})
        t = max([lo, hi, float(opt.x)], key=lambda v: holevo_z(pauli_probabilities(qx, qz, v)))
    p = pauli_probabilities(qx, qz, t)
    chi = holevo_z(p)
    if not np.isclose(chi, binary_entropy(qx), atol=1e-8):
        raise ArithmeticError("El óptimo numérico no coincide con el analítico h(Qx)")
    return dict(qx=qx, qz=qz, t=t, t_exact=qx * qz, holevo=float(chi), holevo_exact=binary_entropy(qx),
                secret_fraction=1 - FEC * binary_entropy(qz) - chi, probabilities=p.tolist())


# ------------------------------------------------------------------ clave finita
def upper_bound(errors: int, n: int, delta: float) -> float:
    """Cota superior de Clopper-Pearson del QBER con confianza 1 - delta."""
    if n <= 0 or errors == n:
        return 1.0
    return float(beta_dist.ppf(1 - delta, errors + 1, n - errors))


@dataclass(frozen=True)
class FiniteKeyEstimate:
    errors_z: int
    tested_z: int
    errors_x: int
    tested_x: int
    upper_z: float
    upper_x: float
    rate: float
    passed: bool

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate(kz: int, nz: int, kx: int, nx: int, delta: float = DEFAULT_DELTA) -> FiniteKeyEstimate:
    """Decide PASS/ABORT a partir de los errores observados en cada base."""
    uz, ux = upper_bound(kz, nz, delta), upper_bound(kx, nx, delta)
    rate = 1 - FEC * binary_entropy(min(uz, 0.5)) - binary_entropy(min(ux, 0.5))
    passed = bool(rate > 0 and max(uz, ux) <= QBER_ABORT_UPPER)
    return FiniteKeyEstimate(kz, nz, kx, nx, uz, ux, max(0.0, rate) if passed else 0.0, passed)
