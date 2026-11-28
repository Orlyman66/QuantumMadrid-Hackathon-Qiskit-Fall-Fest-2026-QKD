"""Capa 3 (Física): BB84, análisis de seguridad, reconciliación, controlador y fichero de clave."""
import base64
import json
import secrets
import stat
import uuid

import numpy as np
import pytest

from qnode.physical.bb84.postprocessing import CascadeReconciler, HammingReconciler, toeplitz_hash
from qnode.physical.bb84.protocol import QberTooHighError, ReconciliationError, run_bb84
from qnode.physical.bb84.security import binary_entropy, evaluate, optimize_eve, upper_bound
from qnode.physical.kme.key_file import KeyFileError, export_key_json, load_key_json
from qnode.physical.optimization.adaptive_controller import validate

N = 32768


def _bits(n: int = N) -> np.ndarray:
    return np.frombuffer(secrets.token_bytes(n), dtype=np.uint8) & 1


# ------------------------------------------------------------------ seguridad
def test_eve_optimo_coincide_con_el_analitico():
    opt = optimize_eve(0.08, 0.08)
    assert opt["holevo"] == pytest.approx(binary_entropy(0.08))
    assert opt["t"] == pytest.approx(opt["t_exact"], abs=1e-6)


def test_cota_superior_y_umbral():
    assert upper_bound(10, 3000, 1e-3) > 10 / 3000
    assert evaluate(30, 3000, 30, 3000).passed          # ~1 %
    assert not evaluate(300, 3000, 300, 3000).passed    # ~10 % > 8 %


# ------------------------------------------------------------------ post-procesado
def test_toeplitz_es_lineal():
    rng = np.random.default_rng(0)
    a, b = rng.integers(0, 2, 500, dtype=np.uint8), rng.integers(0, 2, 500, dtype=np.uint8)
    seed = rng.integers(0, 2, 500 + 64 - 1, dtype=np.uint8)
    assert np.array_equal(toeplitz_hash(a ^ b, seed, 64), toeplitz_hash(a, seed, 64) ^ toeplitz_hash(b, seed, 64))


@pytest.mark.parametrize("rec,qber", [(CascadeReconciler(), 0.03), (HammingReconciler(), 0.002)])
def test_reconciliadores_igualan_las_claves(rec, qber):  # type: ignore[no-untyped-def]
    rng = np.random.default_rng()
    a = rng.integers(0, 2, 7 * 1500, dtype=np.uint8)
    b = a ^ (rng.random(len(a)) < qber).astype(np.uint8)
    r = rec.reconcile(a, b, qber, rng)
    assert r.verified and np.array_equal(r.bob_corrected, a) and r.leaked_bits > 0


# ------------------------------------------------------------------ protocolo completo
def test_bb84_genera_un_lote_de_claves_identicas():
    r = run_bb84(_bits(), _bits(), _bits(), noise=0.02)
    assert len(r.key_ids) > 1 and r.keys_alice == r.keys_bob
    assert all(len(k) == 32 for k in r.keys_alice) and len(set(r.key_ids)) == len(r.key_ids)
    assert r.secret_budget_bits >= 256 * len(r.key_ids)


def test_bb84_sin_semilla_no_es_reproducible():
    """Regresión: key_demo() del código original usaba seed=2026 fijo -> clave predecible."""
    bits = (_bits(), _bits(), _bits())
    assert run_bb84(*bits, noise=0.01).key_alice != run_bb84(*bits, noise=0.01).key_alice


def test_bb84_aborta_con_espia():
    with pytest.raises(QberTooHighError):
        run_bb84(_bits(), _bits(), _bits(), eve=True)


def test_hamming_con_qber_alto_no_produce_clave():
    with pytest.raises(ReconciliationError):
        run_bb84(_bits(), _bits(), _bits(), noise=0.03, reconciler="hamming")


def test_controlador_adaptativo_nunca_acepta_bloques_inseguros():
    assert all(v["unsafe_accepts"] == 0 for v in validate(range(42, 44), blocks=24, n=50_000))


# ------------------------------------------------------------------ fichero de clave
def test_fichero_de_clave_ida_y_vuelta(tmp_path):  # type: ignore[no-untyped-def]
    p, kid, key = tmp_path / "key_BB84.json", str(uuid.uuid4()), secrets.token_bytes(32)
    export_key_json(p, kid, key)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    rec = load_key_json(p)
    assert (rec.key_id, rec.key, rec.mode) == (kid, key, "DEMO_ONLY")


def test_formato_original_del_equipo_se_acepta(tmp_path):  # type: ignore[no-untyped-def]
    """El JSON de tmp/ (sin fingerprint ni platform) sigue siendo válido."""
    d = {"key_ID": str(uuid.uuid4()), "protocol": "BB84", "key": base64.b64encode(secrets.token_bytes(32)).decode(),
         "key_bits": 256, "encoding": "base64", "status": "PASS", "mode": "DEMO_ONLY", "production_ready": False}
    (tmp_path / "k.json").write_text(json.dumps(d))
    assert load_key_json(tmp_path / "k.json").platform == "desconocida"


@pytest.mark.parametrize("cambio", [
    {"status": "HOLD"}, {"protocol": "E91"}, {"key": base64.b64encode(b"corta").decode()},
    {"key_ID": "no-es-uuid"}, {"fingerprint_sha256": "00" * 32}, {"verified": False},
])
def test_fichero_de_clave_invalido_se_rechaza(tmp_path, cambio):  # type: ignore[no-untyped-def]
    p = tmp_path / "k.json"
    export_key_json(p, str(uuid.uuid4()), secrets.token_bytes(32))
    p.write_text(json.dumps({**json.loads(p.read_text()), **cambio}))
    with pytest.raises(KeyFileError):
        load_key_json(p)


# ------------------------------------------------------------------ Qiskit (opcional)
def test_circuito_qiskit_reproduce_el_modelo():
    pytest.importorskip("qiskit")
    from qnode.physical.bb84.qiskit_channel import qiskit_benchmark

    p = np.array(optimize_eve(0.08, 0.08)["probabilities"])
    bench, rows = qiskit_benchmark(p)
    assert bench["holevo"] == pytest.approx(bench["reference"])
    assert all(r["qber"] == pytest.approx(r["qber_ideal"]) for r in rows)
