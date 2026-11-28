import pytest

from qnode.integration.tls.pki_dev import generate


@pytest.fixture(scope="session")
def pki(tmp_path_factory):  # type: ignore[no-untyped-def]
    return generate(tmp_path_factory.mktemp("certs"))
