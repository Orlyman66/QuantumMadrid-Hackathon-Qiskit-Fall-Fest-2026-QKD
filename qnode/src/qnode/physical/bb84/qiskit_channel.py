"""Canal BB84 con el ataque de Eve en Qiskit e IBM Quantum (Equipo 3). Origen: Q-Sentinel.

La isometría de Pauli de Eve (8x2) se extiende a un unitario 8x8 sobre 3 qubits:
Bob = q0, Eve = q1/q2 (ancillas en |00>, nunca medidas antes de trazar).
  - `qiskit_benchmark`: valida con Statevector que el circuito reproduce el modelo analítico.
  - `ibm_hardware`: ejecuta los 4 estados BB84 en un QPU real y mide el QBER de Bob.
Sirve para CARACTERIZAR el canal; la clave se genera en `protocol.run_bb84`.

Requiere el extra `physical` (qiskit, qiskit-ibm-runtime). Imports diferidos: el resto de la
capa física funciona sin Qiskit instalado.
"""
from __future__ import annotations

import json
from typing import Any, Optional

import numpy as np
from scipy.linalg import null_space

from .security import BASIS_CHANGE, holevo, holevo_z_reference, isometry, joint_state, reduced_eve

BB84_STATES = [("Z", 0), ("Z", 1), ("X", 0), ("X", 1)]


def eve_circuit(p: np.ndarray, bit: int, basis: str, measure: bool = False) -> Any:
    """Circuito que prepara (bit, base), aplica el ataque de Eve y, opcionalmente, mide a Bob."""
    from qiskit import QuantumCircuit

    V = isometry(p)
    U = np.column_stack([V, null_space(V.conj().T)])
    if not np.allclose(U.conj().T @ U, np.eye(8)):
        raise ArithmeticError("La extensión de la isometría no es unitaria")
    qc = QuantumCircuit(3, 1) if measure else QuantumCircuit(3)
    if bit:
        qc.x(0)
    if basis == "X":
        qc.h(0)
    qc.unitary(U, [0, 1, 2], label="Eve Pauli isometry")
    if measure:
        if basis == "X":
            qc.h(0)
        qc.measure(0, 0)
    return qc


def qber_ideal(p: np.ndarray, basis: str) -> float:
    """QBER teórico de Bob en cada base bajo el ataque de Pauli `p`."""
    return float(p[2] + (p[1] if basis == "Z" else p[3]))


def qiskit_benchmark(p: np.ndarray) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Simulación exacta (Statevector): fidelidad con el modelo, QBER y coste del circuito."""
    from qiskit import transpile
    from qiskit.quantum_info import Statevector

    states, rows = [], []
    for basis, bit in BB84_STATES:
        qc = eve_circuit(p, bit, basis)
        v = Statevector.from_instruction(qc).data
        fid = float(abs(np.vdot(joint_state(p, bit, basis), v)) ** 2)
        if fid < 1 - 1e-9:
            raise ArithmeticError(f"Fidelidad {fid} con el modelo analítico en {basis}{bit}")
        if basis == "Z":
            states.append(reduced_eve(v))
        p_error = float(np.sum(abs(v.reshape(4, 2) @ BASIS_CHANGE[basis][:, 1 - bit].conj()) ** 2))
        tq = transpile(qc, basis_gates=["u", "cx"], optimization_level=1)
        rows.append(dict(basis=basis, bit=bit, fidelity=fid, qber=p_error, qber_ideal=qber_ideal(p, basis),
                         depth=tq.depth(), cx=tq.count_ops().get("cx", 0), status="ok"))
    value = holevo(states)
    if not np.isclose(value, holevo_z_reference(p), atol=1e-9):
        raise ArithmeticError("El Holevo del circuito no coincide con la referencia")
    return dict(backend="Qiskit Statevector", holevo=float(value), reference=holevo_z_reference(p)), rows


def ibm_hardware(p: np.ndarray, shots: int = 2048, backend_name: Optional[str] = None,
                 service: Any = None) -> list[dict[str, Any]]:
    """Ejecuta los 4 estados en un QPU de IBM. CONSUME CUOTA.

    `service`: un `QiskitRuntimeService` ya autenticado (p. ej. el del Colab). Si es None se usa la
    cuenta guardada con `QiskitRuntimeService.save_account`. Las credenciales nunca se escriben en código.
    """
    from qiskit.transpiler import generate_preset_pass_manager
    from qiskit_ibm_runtime import QiskitRuntimeService
    from qiskit_ibm_runtime import SamplerV2 as Sampler

    service = service or QiskitRuntimeService()
    backend = (service.backend(backend_name) if backend_name
               else service.least_busy(operational=True, simulator=False, min_num_qubits=3))
    circuits = [eve_circuit(p, bit, basis, measure=True) for basis, bit in BB84_STATES]
    isa = generate_preset_pass_manager(backend=backend, optimization_level=1).run(circuits)
    job = Sampler(mode=backend).run(isa, shots=shots)
    print("IBM job ID:", job.job_id(), flush=True)
    rows = []
    for (basis, bit), pub, qc in zip(BB84_STATES, job.result(), isa, strict=True):
        counts = pub.data.c.get_counts()
        total = sum(counts.values())
        rows.append(dict(backend=backend.name, job_id=job.job_id(), basis=basis, bit=bit, shots=total,
                         qber=counts.get(str(1 - bit), 0) / total, qber_ideal=qber_ideal(p, basis),
                         depth=qc.depth(), counts=json.dumps(counts)))
    return rows
