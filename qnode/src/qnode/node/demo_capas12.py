"""Demo de las Capas 1 y 2 de la arquitectura: CPD1 -> CPD2 con mTLS real entre nodos.

    python -m qnode.node.demo_capas12

Escenas:
  1. Réplica HSM: CPD1 replica una copia de seguridad; CPD2 verifica su SHA-256.
  2. Co-firmante MPC 2-de-2: el secreto se reparte entre CPD1 y CPD2; cada share viaja con
     una clave QKD distinta y solo juntas lo reconstruyen.
  3. Ataques a la Capa 2: cabecera manipulada, reenvío, sin certificado, CA ajena,
     suplantación con certificado válido, certificado revocado y configuración insegura.
Todo escucha solo en 127.0.0.1. Los certificados de desarrollo se crean en un directorio temporal.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from qnode.contracts import OutboundMessage
from qnode.contracts.errors import DeliveryRejectedError, PeerUnreachableError, QNodeError
from qnode.integration.crypto.aead import AesGcmCipher
from qnode.integration.envelope_codec import EnvelopeCodec
from qnode.integration.kme_client import Etsi014HttpKeyProvider
from qnode.integration.peer_transport import HttpPeerTransport
from qnode.integration.tls.pki_dev import generate
from qnode.node.local_cluster import build_cluster

MIEMBROS = {"CPD1": "replicacion-cpd1", "CPD2": "replicacion-cpd2"}


def titulo(t: str) -> None:
    print("\n" + "=" * 76 + f"\n{t}\n" + "=" * 76)


def resultado(nombre: str, atacante_gana: bool, detalle: str) -> None:
    print(f"  {nombre:<52} {'ÉXITO DEL ATACANTE' if atacante_gana else 'BLOQUEADO':<20} {detalle}")


def intento(nombre: str, accion) -> None:  # type: ignore[no-untyped-def]
    try:
        r = accion()
        resultado(nombre, True, f"{r.status.value}")
    except PeerUnreachableError:
        resultado(nombre, False, "TLS rechaza la conexión")
    except (DeliveryRejectedError, QNodeError, ValueError) as exc:
        texto = str(exc)
        resultado(nombre, False, texto.split(":")[0] + (" · " + texto.split(":")[1].strip() if ":" in texto else ""))


def main() -> None:
    trabajo = Path(tempfile.mkdtemp(prefix="qnode-demo-"))
    pki = generate(trabajo / "certs")
    cluster = build_cluster(MIEMBROS, pki, trabajo)
    cpd1, cpd2 = cluster.nodes["CPD1"], cluster.nodes["CPD2"]
    ca = pki["ca"].cert

    titulo("CAPAS 1 y 2 · CPD1 -> CPD2 (mTLS TLS 1.3 entre nodos, KME en memoria)")
    print(f"  CPD1 canal C4: {cpd1.gateway.url}\n  CPD2 canal C4: {cpd2.gateway.url}")

    # ------------------------------------------------------------ escena 1
    titulo("Escena 1 · Réplica HSM de una copia de seguridad")
    copia = trabajo / "copia-material-claves.bin"
    copia.write_bytes(os.urandom(64 * 1024))
    recibo = cpd1.app.replicate_file("CPD2", copia)
    assert cpd2.app._replica is not None  # noqa: SLF001 (demo)
    llegada = cpd2.app._replica.recibidas[-1]  # noqa: SLF001 (demo)
    print(f"  Envío: {copia.name} ({copia.stat().st_size} bytes) -> recibo {recibo.status.value}")
    print(f"  SHA-256 origen : {hashlib.sha256(copia.read_bytes()).hexdigest()[:32]}...")
    print(f"  SHA-256 destino: {hashlib.sha256(llegada.read_bytes()).hexdigest()[:32]}...")
    env = cpd1.channel.last_envelope
    assert env is not None
    print(f"  Por la red viaja: key_ID={env.header.key_ids[0]}  cabecera autenticada (AAD), clave nunca")

    # ------------------------------------------------------------ escena 2
    titulo("Escena 2 · Co-firmante MPC 2-de-2")
    secreto = int.from_bytes(os.urandom(15), "big")
    cpd1.app.submit_private_input("firma-001", secreto, ["CPD2"])
    s1 = cpd1.app.mpc.local_share("firma-001").value
    s2 = cpd2.app.mpc.local_share("firma-001").value
    print(f"  Secreto            : {secreto}")
    print(f"  Share en CPD1      : {s1}")
    print(f"  Share en CPD2      : {s2}   (ninguna por separado revela el secreto)")
    cpd2.app.return_share("firma-001", "CPD1")
    print(f"  CPD2 devuelve su share por el canal QKD -> CPD1 reconstruye: {cpd1.app.mpc.result('firma-001')}")

    # ------------------------------------------------------------ escena 3
    titulo("Escena 3 · Ataques a la Capa 2 (contra el canal de CPD2)")
    codec, cipher = EnvelopeCodec(), AesGcmCipher()

    def sobre(src_sae: str, src_node: str = "CPD1"):  # type: ignore[no-untyped-def]
        k = cpd1.key_provider.get_enc_keys("replicacion-cpd2", 1)[0]
        h = codec.build_header(OutboundMessage(dst_node="CPD2", payload=b"x"), src_node, src_sae, "replicacion-cpd2",
                               k.key_id)
        n, ct = cipher.encrypt(k.material, b"copia legitima", codec.aad(h))
        return codec.seal(h, n, ct)

    t_cpd1 = HttpPeerTransport(pki["replicacion-cpd1"].cert, pki["replicacion-cpd1"].key, ca)
    t_moni = HttpPeerTransport(pki["monitorizacion"].cert, pki["monitorizacion"].key, ca)
    t_ajena = HttpPeerTransport(pki["ajena-replicacion-cpd2"].cert, pki["ajena-replicacion-cpd2"].key, ca)
    t_sin = HttpPeerTransport(None, None, ca)
    url2 = cpd2.gateway.url

    e = sobre("replicacion-cpd1")
    manipulado = e.model_copy(update={"header": e.header.model_copy(update={"metadata": {"sha256": "falso"}})})
    intento("1. Manipula la cabecera en tránsito", lambda: t_cpd1.post_envelope(url2, manipulado))

    e = sobre("replicacion-cpd1")
    t_cpd1.post_envelope(url2, e)
    intento("2. Reenvía un sobre ya entregado", lambda: t_cpd1.post_envelope(url2, e))

    intento("3. Se conecta sin certificado", lambda: t_sin.post_envelope(url2, sobre("replicacion-cpd1")))
    intento("4. Certificado 'replicacion-cpd2' de otra CA",
            lambda: t_ajena.post_envelope(url2, sobre("replicacion-cpd1")))
    intento("5. Monitorización firma como CPD1 (cert válido)",
            lambda: t_moni.post_envelope(url2, sobre("replicacion-cpd1")))

    cpd2.gateway.revoked.revoke(pki["replicacion-cpd1"].serial_hex)
    intento("6. Certificado de CPD1 robado y revocado", lambda: cpd1.app.send_raw("CPD2", b"copia"))

    try:
        Etsi014HttpKeyProvider("https://127.0.0.1:22222")
        resultado("7. Cliente KME sin CA (verify=False)", True, "aceptado")
    except ValueError:
        resultado("7. Cliente KME sin CA (verify=False)", False, "configuración rechazada")

    titulo("Resumen")
    print(f"  Claves QKD restantes en el pool: {cluster.pool.remaining() if cluster.pool else 'n/d'}")
    print(f"  Certificados de desarrollo en: {trabajo / 'certs'} (no versionar)")
    cluster.stop()


if __name__ == "__main__":
    main()
