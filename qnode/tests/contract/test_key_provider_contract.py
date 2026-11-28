"""Tests de contrato C2: TODA implementación de KeyProviderPort debe pasarlos
(InMemoryKeyProvider, Etsi014HttpKeyProvider->simulador, Etsi014HttpKeyProvider->KME BB84).
Si el KME del Equipo 3 pasa esta suite, el Equipo 2 no tiene que cambiar nada."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.skip(reason="Esqueleto: implementar fixtures por implementación")


@pytest.fixture(params=["memory", "etsi014_simulator", "etsi014_bb84"])
def provider(request):  # type: ignore[no-untyped-def]
    raise NotImplementedError


def test_enc_then_dec_returns_same_material(provider) -> None:  # type: ignore[no-untyped-def]
    ...


def test_enc_keys_returns_256_bit_keys_with_unique_ids(provider) -> None:  # type: ignore[no-untyped-def]
    ...


def test_dec_unknown_key_id_raises_key_not_found(provider) -> None:  # type: ignore[no-untyped-def]
    ...


def test_exhausted_pool_raises_retryable_key_exhausted(provider) -> None:  # type: ignore[no-untyped-def]
    ...


def test_key_cannot_be_consumed_twice(provider) -> None:  # type: ignore[no-untyped-def]
    """El simulador proporcionado FALLA este test (es stateless): esperado, marcar xfail."""
