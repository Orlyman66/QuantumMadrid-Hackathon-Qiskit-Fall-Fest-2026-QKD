"""Tests de contrato C1: LoopbackSecureChannel y QkdSecureChannel deben comportarse igual
vistos desde la Capa de Aplicación."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.skip(reason="Esqueleto")


@pytest.fixture(params=["loopback", "qkd_with_memory_kme"])
def channel_pair(request):  # type: ignore[no-untyped-def]
    raise NotImplementedError


def test_payload_arrives_byte_identical(channel_pair) -> None:  # type: ignore[no-untyped-def]
    ...


def test_metadata_and_correlation_id_preserved(channel_pair) -> None:  # type: ignore[no-untyped-def]
    ...


def test_handler_exception_yields_rejected_receipt(channel_pair) -> None:  # type: ignore[no-untyped-def]
    ...


def test_key_exhaustion_surfaces_as_retryable_error(channel_pair) -> None:  # type: ignore[no-untyped-def]
    ...
