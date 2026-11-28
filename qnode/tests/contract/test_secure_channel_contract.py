"""Tests de contrato C1: LoopbackSecureChannel y QkdSecureChannel deben comportarse igual
vistos desde la Capa de Aplicación."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import pytest

from qnode.contracts import (
    ContentType,
    DeliveryStatus,
    InboundMessage,
    OutboundMessage,
    SecureChannelPort,
)
from qnode.contracts.errors import KeyExhaustedError
from qnode.mocks.loopback_channel import LoopbackHub, LoopbackSecureChannel
from qnode.node.local_cluster import build_cluster


@dataclass
class Recorder:
    received: list[InboundMessage] = field(default_factory=list)
    fail: bool = False

    def on_message(self, message: InboundMessage) -> None:
        if self.fail:
            raise ValueError("rechazado por la aplicación")
        self.received.append(message)


@dataclass
class Pair:
    channel: SecureChannelPort
    handler_b: Recorder
    exhaust: Callable[[], None]


@pytest.fixture(params=["loopback", "qkd_with_memory_kme"])
def channel_pair(request, pki, tmp_path):  # type: ignore[no-untyped-def]
    rec = Recorder()
    if request.param == "loopback":
        hub = LoopbackHub()
        chan = LoopbackSecureChannel("A", hub)
        hub.register("B", rec)

        def exhaust() -> None:
            chan._fail_every_n = 1  # noqa: SLF001

        yield Pair(chan, rec, exhaust)
        return
    # Los certificados del fixture son de replicacion-cpd1/2: se usan sus SAE IDs reales.
    cluster = build_cluster({"A": "replicacion-cpd1", "B": "replicacion-cpd2"}, pki, tmp_path)
    cluster.nodes["B"].receiver.set_handler(rec)

    def exhaust() -> None:
        cluster.pool._issued = cluster.pool._capacity  # noqa: SLF001

    yield Pair(cluster.nodes["A"].channel, rec, exhaust)
    cluster.stop()


def test_payload_arrives_byte_identical(channel_pair) -> None:  # type: ignore[no-untyped-def]
    payload = bytes(range(256)) * 4
    r = channel_pair.channel.send(OutboundMessage(dst_node="B", payload=payload))
    assert r.status == DeliveryStatus.DELIVERED
    assert channel_pair.handler_b.received[-1].payload == payload


def test_metadata_and_correlation_id_preserved(channel_pair) -> None:  # type: ignore[no-untyped-def]
    m = OutboundMessage(dst_node="B", payload=b"x", content_type=ContentType.MPC_SHARE,
                        correlation_id="sesion:1", metadata={"k": "v"})
    channel_pair.channel.send(m)
    got = channel_pair.handler_b.received[-1]
    assert (got.correlation_id, got.metadata, got.content_type, got.src_node) == ("sesion:1", {"k": "v"},
                                                                                   ContentType.MPC_SHARE, "A")


def test_handler_exception_yields_rejected_receipt(channel_pair) -> None:  # type: ignore[no-untyped-def]
    channel_pair.handler_b.fail = True
    r = channel_pair.channel.send(OutboundMessage(dst_node="B", payload=b"x"))
    assert r.status == DeliveryStatus.REJECTED and "rechazado" in (r.reason or "")


def test_key_exhaustion_surfaces_as_retryable_error(channel_pair) -> None:  # type: ignore[no-untyped-def]
    channel_pair.exhaust()
    with pytest.raises(KeyExhaustedError) as e:
        channel_pair.channel.send(OutboundMessage(dst_node="B", payload=b"x"))
    assert e.value.retryable
