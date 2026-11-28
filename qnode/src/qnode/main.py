"""Simulación end-to-end Alice (Nodo A) -> Bob (Nodo B).

    python -m qnode.main                      # OPCIÓN A: KMEs = simulador ETSI 014 proporcionado
    python -m qnode.main --mode bb84          # OPCIÓN B: KMEs con almacén alimentado por BB84
    python -m qnode.main --eve                # Eve intercepta -> QBER ~25 % -> se aborta
    python -m qnode.main --kme-a-url https://localhost:22222 --kme-b-url https://localhost:22223
                                              # usar KMEs ya arrancados (qstart-https-service)

Opción A: BB84 se ejecuta como demostración (QBER, espía), pero la clave de cifrado
la genera el simulador; su clave NO es segura (se deriva del key_ID, que viaja en claro).
Opción B: la clave BB84 se deposita en ambos KMEs y es la que realmente cifra el mensaje.
"""
from __future__ import annotations

import argparse
import socket
import threading
import time
from typing import Optional

import uvicorn
from fastapi import FastAPI

from qnode.application.messages import app_prepare, app_receive
from qnode.integration.cipher import aes_gcm_decrypt, aes_gcm_encrypt
from qnode.integration.classical_channel import Packet, transmit
from qnode.integration.etsi014_client import dec_keys, enc_keys, kme_add_key
from qnode.physical.bb84.protocol import QberTooHighError, ReconciliationError, run_bb84
from qnode.physical.rng.qrng import qrng_bits

SAE_A = "sae-alice"
SAE_B = "sae-bob"


# ====================================================================== infraestructura
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_kme(app: FastAPI, name: str) -> str:
    """Arranca un KME en un hilo (HTTP local) y devuelve su URL."""
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, name=name, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}"


def build_kme(mode: str, kme_id: str) -> FastAPI:
    if mode == "sim":
        # Dos instancias independientes del simulador: dan la misma clave para el mismo key_ID.
        from quantummadrid_upm_hackathon_qiskit_fall_fest_2025_qkd.api import app as simulator_app

        return simulator_app
    from qnode.physical.kme.store_kme import create_store_kme_app

    return create_store_kme_app(kme_id)


def step(n: str, text: str) -> None:
    print(f"  [{n}] {text}")


# ====================================================================== flujo
def run(mode: str, message: str, n_qubits: int, noise: float, eve: bool,
        kme_a_url: Optional[str], kme_b_url: Optional[str]) -> None:
    # 0. Lanzamos las entidades: un KME por nodo
    kme_a = kme_a_url or start_kme(build_kme(mode, "KME-A"), "kme-a")
    kme_b = kme_b_url or start_kme(build_kme(mode, "KME-B"), "kme-b")
    print(f"\n== Modo {'A (simulador ETSI 014)' if mode == 'sim' else 'B (KME alimentado por BB84)'} ==")
    print(f"   KME-A: {kme_a}   KME-B: {kme_b}\n")

    # ------------------------------------------------------------------ CAPA FÍSICA (Equipo 3)
    print("-- Capa Física: distribución de clave BB84 --")
    # 1. QRNG: bits y bases de Alice, bases de Bob (cada uno con SU propio QRNG)
    bits_a = qrng_bits(kme_a, n_qubits)
    bases_a = qrng_bits(kme_a, n_qubits)
    bases_b = qrng_bits(kme_b, n_qubits)
    step("1", f"QRNG: {n_qubits} bits + bases para Alice, {n_qubits} bases para Bob")

    # 2-3. BB84: una única ejecución deja la clave en Alice Y en Bob.
    #      Un lote que no se reconcilia se descarta y se repite (QBER alto = espía: no se reintenta).
    for attempt in range(1, 4):
        try:
            bb = run_bb84(bits_a, bases_a, bases_b, noise=noise, eve=eve)
            break
        except QberTooHighError as exc:
            step("2", f"ABORTADO: {exc}")
            return
        except ReconciliationError as exc:
            step("2", f"Intento {attempt}: {exc}")
            bits_a, bases_a, bases_b = (qrng_bits(kme_a, n_qubits), qrng_bits(kme_a, n_qubits),
                                        qrng_bits(kme_b, n_qubits))
    else:
        step("2", "ABORTADO: no se pudo reconciliar tras 3 lotes")
        return
    step("2", f"Canal cuántico + sifting: {bb.sifted_bits}/{bb.n_qubits} bits con base coincidente")
    step("3", f"QBER={bb.qber:.2%} | Cascade corrigió {bb.corrected_errors} errores revelando "
              f"{bb.leaked_parity_bits} paridades en {bb.reconciliation_passes} pasadas")
    step("3", f"Clave Alice == clave Bob: {bb.key_alice == bb.key_bob}")

    # 4. Almacenar en los KMEs con el MISMO key_ID en ambos lados
    if mode == "bb84":
        kme_add_key(kme_a, bb.key_id, bb.key_alice)
        kme_add_key(kme_b, bb.key_id, bb.key_bob)
        step("4", f"Clave depositada en KME-A y KME-B con key_ID={bb.key_id}")
    else:
        step("4", "(Opción A) El simulador no admite claves externas: BB84 queda como demostración")

    # ------------------------------------------------------------------ ALICE (Equipos 1 y 2)
    print("\n-- Alice (Nodo A) --")
    # 5. La capa de aplicación pasa el mensaje a la capa intermedia
    payload = app_prepare(message)
    step("5", f"Aplicación -> Integración: {message!r}")
    # 6. Se pide una clave al KME: él elige la clave y DEVUELVE el key_ID
    key_id, key = enc_keys(kme_a, slave_sae_id=SAE_B)
    step("6", f"ETSI 014 enc_keys -> key_ID={key_id}")
    # 7. Se cifra el mensaje (el key_ID va autenticado como AAD)
    nonce, ciphertext = aes_gcm_encrypt(key, payload, aad=key_id.encode())
    step("7", f"AES-256-GCM: {len(ciphertext)} bytes de criptograma")
    # 8. Envío por el canal clásico: key_ID + nonce + criptograma, NUNCA la clave
    wire, received = transmit(Packet(key_id, nonce, ciphertext))
    step("8", f"Canal clásico -> {wire}")

    # ------------------------------------------------------------------ BOB (Equipos 2 y 1)
    print("\n-- Bob (Nodo B) --")
    # 5. Se rescata el key_ID del mensaje recibido
    step("5", f"key_ID recibido: {received.key_id}")
    # 6. Se consulta la clave con el key_ID
    key_b = dec_keys(kme_b, master_sae_id=SAE_A, key_id=received.key_id)
    step("6", "ETSI 014 dec_keys -> clave recuperada")
    # 7. Se descifra (falla si el criptograma o el key_ID se manipularon)
    plaintext = aes_gcm_decrypt(key_b, received.nonce, received.ciphertext, aad=received.key_id.encode())
    step("7", "AES-256-GCM: tag verificado, mensaje íntegro")
    # 8. Se pasa a la capa de aplicación
    result = app_receive(plaintext)
    step("8", f"Integración -> Aplicación: {result!r}")

    ok = result == message
    print(f"\n== {'OK: Bob recibió exactamente el mensaje de Alice' if ok else 'ERROR: el mensaje no coincide'} ==")
    if mode == "bb84":
        print(f"   La clave usada es la de BB84: {key == bb.key_alice}")


def main() -> None:
    p = argparse.ArgumentParser(description="Simulación QKD end-to-end Alice -> Bob")
    p.add_argument("--mode", choices=["sim", "bb84"], default="sim",
                   help="sim = opción A (simulador proporcionado), bb84 = opción B (KME con almacén BB84)")
    p.add_argument("--message", default="Hello World")
    p.add_argument("--qubits", type=int, default=4096, help="Qubits enviados (>= ~1500 para 256 bits)")
    p.add_argument("--noise", type=float, default=0.02, help="Probabilidad de bit-flip del canal")
    p.add_argument("--eve", action="store_true", help="Activa un espía intercept-resend")
    p.add_argument("--kme-a-url", help="URL de un KME-A ya arrancado (si no, se lanza uno local)")
    p.add_argument("--kme-b-url", help="URL de un KME-B ya arrancado")
    a = p.parse_args()
    run(a.mode, a.message, a.qubits, a.noise, a.eve, a.kme_a_url, a.kme_b_url)


if __name__ == "__main__":
    main()
