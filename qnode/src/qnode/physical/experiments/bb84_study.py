"""Estudio BB84 completo (Equipo 3). Sustituye a `run()` de BB84_IBM_Qiskit.py (Q-Sentinel).

    python -m qnode.physical.experiments.bb84_study                  # NumPy/SciPy
    python -m qnode.physical.experiments.bb84_study --qiskit         # + validación Statevector
    python -m qnode.physical.experiments.bb84_study --hardware       # + QPU de IBM (consume cuota)

Genera en --out: eve_optimum.json, eve_sweep.csv, controller.csv, validation.csv, key_demo.json,
key_abort.json, kme.json, qiskit.csv, ibm_hardware.csv, external.json, summary.json y gráficas.
Las claves NUNCA se escriben en los resultados: solo su huella SHA-256.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import secrets
import uuid
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..bb84.protocol import QberTooHighError, ReconciliationError, run_bb84
from ..bb84.security import holevo_z, holevo_z_reference, optimize_eve, pauli_probabilities
from ..optimization.adaptive_controller import simulate, validate


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _save_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, default=lambda x: x.item() if hasattr(x, "item") else str(x)),
                    encoding="utf-8")


def _random_bits(n: int) -> np.ndarray:
    return np.frombuffer(secrets.token_bytes(n), dtype=np.uint8) & 1


def bb84_run_summary(noise: float, n_qubits: int = 32768, eve: bool = False) -> dict[str, Any]:
    """Ejecuta BB84 y resume el resultado sin exponer material de clave."""
    try:
        r = run_bb84(_random_bits(n_qubits), _random_bits(n_qubits), _random_bits(n_qubits), noise=noise, eve=eve)
    except (QberTooHighError, ReconciliationError) as exc:
        return dict(noise=noise, eve=eve, accepted=False, reason=str(exc))
    return dict(noise=noise, eve=eve, accepted=True, qber=r.qber, **r.estimate.as_dict(),
                sifted_bits=r.sifted_bits, reconciled_bits=r.reconciled_bits, leaked_bits=r.leaked_bits,
                passes=r.reconciliation_passes, secret_budget_bits=r.secret_budget_bits, keys=len(r.key_ids),
                keys_match=r.keys_alice == r.keys_bob,
                fingerprints_sha256=[hashlib.sha256(k).hexdigest() for k in r.keys_alice])


def kme_check(key_id: str, key: bytes) -> dict[str, Any]:
    """Comprueba contra NUESTRO KME (contrato C2) las garantías que validaba el KME de demo original:
    misma clave en ambos extremos y entrega única. La autenticación del SAE es mTLS (Capa 2)."""
    from fastapi.testclient import TestClient

    from ..kme.store_kme import create_store_kme_app

    # Un KME por nodo, como en el despliegue: BB84 deposita la misma clave en ambos.
    kme_a, kme_b = TestClient(create_store_kme_app("KME-A")), TestClient(create_store_kme_app("KME-B"))
    body = {"keys": [{"key_ID": key_id, "key": base64.b64encode(key).decode()}]}
    for kme in (kme_a, kme_b):
        kme.post("/kme/v1/keys", json=body)
    a = kme_a.get("/api/v1/keys/sae-b/enc_keys").json()["keys"][0]
    dec = f"/api/v1/keys/sae-a/dec_keys?key_ID={a['key_ID']}"
    b = kme_b.get(dec).json()["keys"][0]
    return dict(status="passed", matching_keys=a == b, second_retrieval_denied=kme_b.get(dec).status_code == 404,
                exhausted_pool_503=kme_a.get("/api/v1/keys/sae-b/enc_keys").status_code == 503,
                production_ready=False, transport="ETSI GS QKD 014 (qnode store_kme)")


def run_study(out: Path | str = "results_bb84", qiskit: bool = False, hardware: bool = False, shots: int = 2048,
              backend_name: Optional[str] = None, service: Any = None, plots: bool = True) -> dict[str, Any]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    # 1. Ataque óptimo de Eve al 8 % y barrido del parámetro libre
    opt = optimize_eve(0.08, 0.08)
    p = np.array(opt["probabilities"])
    for qx, qz in [(0, 0), (0.02, 0.03), (0.08, 0.08), (0.15, 0.10)]:
        optimize_eve(qx, qz)
    _save_json(out / "eve_optimum.json", opt)
    sweep = [dict(t=t, holevo=holevo_z(pauli_probabilities(0.08, 0.08, t)),
                  reference=holevo_z_reference(pauli_probabilities(0.08, 0.08, t))) for t in np.linspace(0, 0.08, 161)]
    _write_csv(out / "eve_sweep.csv", sweep)

    # 2. Controlador adaptativo (Alg. Optimización)
    rows = simulate()
    _write_csv(out / "controller.csv", rows)
    validation = validate()
    _write_csv(out / "validation.csv", validation)

    # 3. Generación de clave: canal limpio (acepta) y canal degradado (aborta)
    demo, bad = bb84_run_summary(noise=0.01), bb84_run_summary(noise=0.12)
    _save_json(out / "key_demo.json", demo)
    _save_json(out / "key_abort.json", bad)

    # 4. KME (contrato C2) con una clave de prueba
    kme = kme_check(str(uuid.uuid4()), secrets.token_bytes(32))
    _save_json(out / "kme.json", kme)

    checks = dict(demo_accepted=demo["accepted"] and demo.get("keys_match", False), stress_aborted=not bad["accepted"],
                  kme_ok=kme["matching_keys"] and kme["second_retrieval_denied"],
                  controller_safe=all(v["unsafe_accepts"] == 0 for v in validation))

    # 5. Qiskit / IBM
    external: dict[str, Any] = {"qiskit": "not requested", "hardware": "not requested"}
    if qiskit or hardware:
        from ..bb84.qiskit_channel import qiskit_benchmark

        try:
            bench, qrows = qiskit_benchmark(p)
            _write_csv(out / "qiskit.csv", qrows)
            external["qiskit"] = bench
        except Exception as exc:  # noqa: BLE001 - se informa en external.json
            external["qiskit"] = {"status": "error", "message": str(exc)}
    if hardware:
        from ..bb84.qiskit_channel import ibm_hardware

        try:
            hrows = ibm_hardware(p, shots, backend_name, service)
            _write_csv(out / "ibm_hardware.csv", hrows)
            external["hardware"] = {"status": "executed", "backend": hrows[0]["backend"], "job_id": hrows[0]["job_id"],
                                    "shots": shots, "qber_mean": float(np.mean([r["qber"] for r in hrows])),
                                    "qber_ideal_mean": float(np.mean([r["qber_ideal"] for r in hrows]))}
        except Exception as exc:  # noqa: BLE001
            external["hardware"] = {"status": "error", "message": str(exc)}
    _save_json(out / "external.json", external)

    if plots:
        _plots(out, sweep, opt, rows)
    summary = dict(protocol="BB84, ideal single-photon, Pauli collective attack", eve=opt, validation=validation,
                   key=demo, key_abort=bad, kme=kme, external=external, checks=checks, production_ready=False)
    _save_json(out / "summary.json", summary)
    return summary


def _plots(out: Path, sweep: list[dict[str, Any]], opt: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot([r["t"] for r in sweep], [r["holevo"] for r in sweep])
    ax.axvline(opt["t_exact"], ls="--", label="Máximo analítico")
    ax.set(xlabel="Probabilidad Pauli Y", ylabel="Holevo (bits)", title="BB84: peor ataque de Pauli compatible")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "eve.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
    ax[0].plot([r["T"] for r in rows], label="Transmitancia")
    ax[0].plot([r["qx_true"] for r in rows], label="Qx real (solo evaluación)")
    ax[0].legend()
    ax[1].plot([r["adaptive_rate"] for r in rows], label="Adaptativo")
    ax[1].plot([r["fixed_rate"] for r in rows], label="Fijo")
    ax[1].legend()
    ax[1].set(xlabel="Bloque", ylabel="Fracción secreta del modelo")
    fig.tight_layout()
    fig.savefig(out / "controller.png", dpi=160)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results_bb84")
    ap.add_argument("--qiskit", action="store_true", help="Validación con Qiskit Statevector")
    ap.add_argument("--hardware", action="store_true", help="QPU real de IBM con la cuenta guardada (consume cuota)")
    ap.add_argument("--shots", type=int, default=2048)
    ap.add_argument("--backend")
    ap.add_argument("--no-plots", action="store_true")
    a = ap.parse_args()
    s = run_study(a.out, a.qiskit, a.hardware, a.shots, a.backend, plots=not a.no_plots)
    print(json.dumps({"checks": s["checks"], "external": s["external"]}, indent=2))
    if not all(s["checks"].values()):
        raise SystemExit("Alguna comprobación del estudio ha fallado")


if __name__ == "__main__":
    main()
