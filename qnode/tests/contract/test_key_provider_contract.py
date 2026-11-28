"""Tests de contrato C2: TODA implementación de KeyProviderPort debe pasarlos
(InMemoryKeyProvider, Etsi014HttpKeyProvider->simulador, Etsi014HttpKeyProvider->KME BB84).
Si el KME del Equipo 3 pasa esta suite, el Equipo 2 no tiene que cambiar nada.

Implementado: "memory". Pendiente (Equipo 3): fixtures que levanten el simulador y el KME BB84 con mTLS.
"""
from __future__ import annotations

import uuid

import pytest

from qnode.contracts.errors import KeyExhaustedError, KeyNotFoundError
from qnode.mocks.in_memory_key_provider import InMemoryKeyProvider, SharedKeyPool


@pytest.fixture(params=["memory", "etsi014_simulator", "etsi014_bb84"])
def provider(request):  # type: ignore[no-untyped-def]
    if request.param != "memory":
        pytest.skip(f"Fixture {request.param} pendiente del Equipo 3")
    pool = SharedKeyPool(capacity=3)
    return InMemoryKeyProvider("sae-a", pool), InMemoryKeyProvider("sae-b", pool)


def test_enc_then_dec_returns_same_material(provider) -> None:  # type: ignore[no-untyped-def]
    a, b = provider
    k = a.get_enc_keys("sae-b", 1)[0]
    assert b.get_dec_keys("sae-a", [k.key_id])[0].material == k.material


def test_enc_keys_returns_256_bit_keys_with_unique_ids(provider) -> None:  # type: ignore[no-untyped-def]
    a, _ = provider
    ks = a.get_enc_keys("sae-b", 2)
    assert all(len(k.material) == 32 for k in ks) and len({k.key_id for k in ks}) == 2


def test_dec_unknown_key_id_raises_key_not_found(provider) -> None:  # type: ignore[no-untyped-def]
    _, b = provider
    with pytest.raises(KeyNotFoundError):
        b.get_dec_keys("sae-a", [uuid.uuid4()])


def test_exhausted_pool_raises_retryable_key_exhausted(provider) -> None:  # type: ignore[no-untyped-def]
    a, _ = provider
    a.get_enc_keys("sae-b", 3)
    with pytest.raises(KeyExhaustedError) as e:
        a.get_enc_keys("sae-b", 1)
    assert e.value.retryable


def test_key_cannot_be_consumed_twice(provider) -> None:  # type: ignore[no-untyped-def]
    """El simulador proporcionado FALLA este test (es stateless): esperado, marcar xfail."""
    a, b = provider
    k = a.get_enc_keys("sae-b", 1)[0]
    b.get_dec_keys("sae-a", [k.key_id])
    with pytest.raises(KeyNotFoundError):
        b.get_dec_keys("sae-a", [k.key_id])
