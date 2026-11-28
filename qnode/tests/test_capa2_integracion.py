"""Capa 2 (Integración y acceso mTLS): sobre, anti-replay, cliente KME y canal entre nodos con mTLS."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from qnode.contracts import OutboundMessage, QKey
from qnode.contracts.errors import DeliveryRejectedError, IntegrityError, PeerUnreachableError
from qnode.integration.crypto.aead import AesGcmCipher, zeroize
from qnode.integration.envelope_codec import EnvelopeCodec
from qnode.integration.kme_client import Etsi014HttpKeyProvider
from qnode.integration.peer_transport import HttpPeerTransport
from qnode.integration.replay_guard import ReplayError, ReplayGuard
from qnode.node.local_cluster import build_cluster

MIEMBROS = {"CPD1": "replicacion-cpd1", "CPD2": "replicacion-cpd2"}


def test_qkey_valida_tamano():
    with pytest.raises(ValueError):
        QKey(key_id=uuid.uuid4(), material=b"corta")


def test_aad_canonica_y_manipulacion_detectada():
    codec, cipher, key = EnvelopeCodec(), AesGcmCipher(), b"k" * 32
    h = codec.build_header(OutboundMessage(dst_node="B", payload=b"p"), "A", "sae-a", "sae-b", uuid.uuid4())
    assert codec.aad(h) == codec.aad(h.model_copy())
    n, ct = cipher.encrypt(key, b"secreto", codec.aad(h))
    otro = h.model_copy(update={"dst_sae_id": "sae-x"})
    with pytest.raises(IntegrityError):
        cipher.decrypt(key, n, ct, codec.aad(otro))


def test_zeroize():
    b = bytearray(b"clave")
    zeroize(b)
    assert b == bytearray(5)


def test_replay_guard():
    g, mid, ahora = ReplayGuard(), uuid.uuid4(), datetime.now(timezone.utc)
    g.check_and_register(mid, ahora)
    with pytest.raises(ReplayError):
        g.check_and_register(mid, ahora)
    with pytest.raises(ReplayError):
        g.check_and_register(uuid.uuid4(), ahora - timedelta(minutes=5))
    with pytest.raises(ReplayError):
        g.check_and_register(uuid.uuid4(), ahora + timedelta(minutes=5))


def test_cliente_kme_exige_ca():
    with pytest.raises(ValueError):
        Etsi014HttpKeyProvider("https://127.0.0.1:22222")
    Etsi014HttpKeyProvider("https://127.0.0.1:22222", allow_insecure_dev=True)  # solo con opt-in explícito


@pytest.fixture
def cluster(pki, tmp_path):  # type: ignore[no-untyped-def]
    c = build_cluster(MIEMBROS, pki, tmp_path)
    yield c
    c.stop()


def _sobre(cluster, src_sae="replicacion-cpd1"):  # type: ignore[no-untyped-def]
    codec, cipher = EnvelopeCodec(), AesGcmCipher()
    k = cluster.nodes["CPD1"].key_provider.get_enc_keys("replicacion-cpd2", 1)[0]
    msg = OutboundMessage(dst_node="CPD2", payload=b"x")
    h = codec.build_header(msg, "CPD1", src_sae, "replicacion-cpd2", k.key_id)
    n, ct = cipher.encrypt(k.material, b"hola", codec.aad(h))
    return codec.seal(h, n, ct)


def test_envio_mtls_extremo_a_extremo(cluster):  # type: ignore[no-untyped-def]
    r = cluster.nodes["CPD1"].app.send_raw("CPD2", b"hola CPD2")
    assert r.status.value == "delivered"
    assert cluster.nodes["CPD2"].app.inbox[-1].payload == b"hola CPD2"


def test_ataques_canal(cluster, pki):  # type: ignore[no-untyped-def]
    ca, url = pki["ca"].cert, cluster.nodes["CPD2"].gateway.url
    t1 = HttpPeerTransport(pki["replicacion-cpd1"].cert, pki["replicacion-cpd1"].key, ca)
    e = _sobre(cluster)
    mal = e.model_copy(update={"header": e.header.model_copy(update={"metadata": {"a": "b"}})})
    with pytest.raises(DeliveryRejectedError, match="INTEGRITY_FAILURE"):
        t1.post_envelope(url, mal)
    e = _sobre(cluster)
    t1.post_envelope(url, e)
    with pytest.raises(DeliveryRejectedError, match="REPLAY_DETECTED"):
        t1.post_envelope(url, e)
    with pytest.raises(PeerUnreachableError):
        HttpPeerTransport(None, None, ca).post_envelope(url, _sobre(cluster))
    with pytest.raises(PeerUnreachableError):
        HttpPeerTransport(pki["ajena-replicacion-cpd2"].cert, pki["ajena-replicacion-cpd2"].key, ca).post_envelope(
            url, _sobre(cluster))
    with pytest.raises(DeliveryRejectedError, match="IDENTITY_MISMATCH"):
        HttpPeerTransport(pki["monitorizacion"].cert, pki["monitorizacion"].key, ca).post_envelope(url, _sobre(cluster))


def test_identidad_del_sobre_debe_coincidir_con_el_certificado(cluster, pki):  # type: ignore[no-untyped-def]
    t1 = HttpPeerTransport(pki["replicacion-cpd1"].cert, pki["replicacion-cpd1"].key, pki["ca"].cert)
    with pytest.raises(DeliveryRejectedError, match="IDENTITY_MISMATCH"):
        t1.post_envelope(cluster.nodes["CPD2"].gateway.url, _sobre(cluster, src_sae="replicacion-cpd2"))


def test_certificado_revocado(cluster, pki):  # type: ignore[no-untyped-def]
    cluster.nodes["CPD2"].gateway.revoked.revoke(pki["replicacion-cpd1"].serial_hex)
    with pytest.raises(DeliveryRejectedError, match="CERT_REVOKED"):
        cluster.nodes["CPD1"].app.send_raw("CPD2", b"x")


def test_nodo_autorizado_no_puede_suplantar_a_otro_nodo(pki, tmp_path):  # type: ignore[no-untyped-def]
    """Regresión: un peer con certificado válido declaraba src_node de otro nodo y la app lo creía."""
    c = build_cluster({**MIEMBROS, "MON": "monitorizacion"}, pki, tmp_path)
    try:
        codec, cipher = EnvelopeCodec(), AesGcmCipher()
        k = c.nodes["MON"].key_provider.get_enc_keys("replicacion-cpd2", 1)[0]
        h = codec.build_header(OutboundMessage(dst_node="CPD2", payload=b"x"), "CPD1",  # miente: dice ser CPD1
                               "monitorizacion", "replicacion-cpd2", k.key_id)
        n, ct = cipher.encrypt(k.material, b"orden falsa", codec.aad(h))
        t = HttpPeerTransport(pki["monitorizacion"].cert, pki["monitorizacion"].key, pki["ca"].cert)
        with pytest.raises(DeliveryRejectedError, match="IDENTITY_MISMATCH"):
            t.post_envelope(c.nodes["CPD2"].gateway.url, codec.seal(h, n, ct))
        assert c.nodes["CPD2"].app.inbox == []
    finally:
        c.stop()


def test_sobre_con_varios_key_ids_se_rechaza_sin_consumir_claves(cluster, pki):  # type: ignore[no-untyped-def]
    kp = cluster.nodes["CPD1"].key_provider
    extra = kp.get_enc_keys("replicacion-cpd2", 1)[0]
    e = _sobre(cluster)
    h = e.header.model_copy(update={"key_ids": [*e.header.key_ids, extra.key_id]})
    t1 = HttpPeerTransport(pki["replicacion-cpd1"].cert, pki["replicacion-cpd1"].key, pki["ca"].cert)
    with pytest.raises(DeliveryRejectedError, match="UNSUPPORTED_VERSION"):
        t1.post_envelope(cluster.nodes["CPD2"].gateway.url, e.model_copy(update={"header": h}))
    # La clave extra sigue disponible para CPD2: no se ha quemado.
    cluster.nodes["CPD2"].key_provider.get_dec_keys("replicacion-cpd1", [extra.key_id])


def test_sobre_con_sae_destino_ajeno_se_rechaza(cluster, pki):  # type: ignore[no-untyped-def]
    e = _sobre(cluster)
    h = e.header.model_copy(update={"dst_sae_id": "monitorizacion"})
    t1 = HttpPeerTransport(pki["replicacion-cpd1"].cert, pki["replicacion-cpd1"].key, pki["ca"].cert)
    with pytest.raises(DeliveryRejectedError, match="WRONG_DESTINATION"):
        t1.post_envelope(cluster.nodes["CPD2"].gateway.url, e.model_copy(update={"header": h}))
