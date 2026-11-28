"""Capa 1 (Aplicación): secret sharing, MPC y réplica, probados contra el mock C1 (sin QKD ni red)."""
import hashlib

import pytest

from qnode.application.mpc.secret_sharing import AdditiveSecretSharing, ShamirSecretSharing, Share
from qnode.application.replica.replicacion import ReplicaService
from qnode.application.service import ApplicationService
from qnode.contracts import DeliveryStatus
from qnode.mocks.loopback_channel import LoopbackHub, LoopbackSecureChannel


def test_aditivo_reconstruye_y_una_share_no_es_el_secreto():
    s = AdditiveSecretSharing()
    shares = s.split(42, 3, 3, session_id="x")
    assert s.reconstruct(shares) == 42
    assert all(sh.value != 42 for sh in shares)


def test_shamir_t_de_n():
    s = ShamirSecretSharing()
    shares = s.split(987654321, 5, 3, session_id="x")
    assert s.reconstruct(shares[:3]) == 987654321
    assert s.reconstruct([shares[0], shares[2], shares[4]]) == 987654321


def test_share_serializa():
    sh = Share("s", 2, 123, 7919)
    assert Share.from_bytes(sh.to_bytes()) == sh


@pytest.fixture
def par(tmp_path):  # type: ignore[no-untyped-def]
    hub = LoopbackHub()
    a = ApplicationService("A", LoopbackSecureChannel("A", hub), replica=ReplicaService(tmp_path / "a"))
    b = ApplicationService("B", LoopbackSecureChannel("B", hub), replica=ReplicaService(tmp_path / "b"))
    hub.register("A", a)
    hub.register("B", b)
    return a, b


def test_mpc_2_de_2_cofirma(par):  # type: ignore[no-untyped-def]
    a, b = par
    a.submit_private_input("f1", 31337, ["B"])
    with pytest.raises(ValueError):
        a.mpc.result("f1")  # falta la share de B
    b.return_share("f1", "A")
    assert a.mpc.result("f1") == 31337


def test_replica_verifica_hash(par, tmp_path):  # type: ignore[no-untyped-def]
    a, b = par
    f = tmp_path / "copia.bin"
    f.write_bytes(b"\x01" * 1000)
    assert a.replicate_file("B", f).status == DeliveryStatus.DELIVERED
    recibido = b._replica.recibidas[-1]
    assert hashlib.sha256(recibido.read_bytes()).digest() == hashlib.sha256(f.read_bytes()).digest()


def test_replica_rechaza_nombre_con_ruta(par, tmp_path):  # type: ignore[no-untyped-def]
    from qnode.contracts import ContentType, OutboundMessage
    a, _ = par
    data = b"abc"
    meta = {"nombre": "../fuera.bin", "sha256": hashlib.sha256(data).hexdigest()}
    r = a._channel.send(OutboundMessage(dst_node="B", payload=data, content_type=ContentType.HSM_BACKUP, metadata=meta))
    assert r.status == DeliveryStatus.REJECTED


def test_tipo_no_soportado_se_rechaza(par):  # type: ignore[no-untyped-def]
    from qnode.contracts import ContentType, OutboundMessage
    a, _ = par
    r = a._channel.send(OutboundMessage(dst_node="B", payload=b"x", content_type=ContentType.OT_MESSAGE))
    assert r.status == DeliveryStatus.REJECTED


def test_mpc_rechaza_share_con_indice_de_un_tercero():
    """Regresión: un participante podía aportar la share de otro índice y falsear la reconstrucción."""
    import uuid
    from datetime import datetime, timezone

    from qnode.application.mpc.engine import MpcEngine
    from qnode.contracts import ContentType, InboundMessage

    b = MpcEngine(local_node="B")
    b.open_session("s", ["A", "B", "C"], threshold=3)

    def de(src: str, index: int) -> InboundMessage:
        return InboundMessage(msg_id=uuid.uuid4(), src_node=src, payload=Share("s", index, 1, 7919).to_bytes(),
                              content_type=ContentType.MPC_SHARE, correlation_id="s", key_id=uuid.uuid4(),
                              received_at=datetime.now(timezone.utc))

    with pytest.raises(ValueError, match="índice 3"):
        b.handle_share(de("A", 3))  # A intenta ocupar el hueco de C
    b.handle_share(de("C", 3))      # C aporta la suya: válido
