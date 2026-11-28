"""Dobles de prueba para desarrollo en paralelo. Cada uno implementa UN contrato.

| Mock                    | Contrato              | Lo usa      | Sustituye a                    |
|-------------------------|-----------------------|-------------|--------------------------------|
| LoopbackSecureChannel   | C1 SecureChannelPort  | Equipo 1    | Capa de Integración completa   |
| InMemoryKeyProvider     | C2 KeyProviderPort    | Equipo 2    | KME (tests unitarios sin red)  |
| (simulador proporcionado)| C2 wire ETSI 014     | Equipo 2    | KME (integración HTTP real)    |
| FakeQkdLink             | C3 QkdLinkPort        | Equipo 3    | BB84 (para desarrollar el KME) |
"""
from .fake_qkd_link import FakeQkdLink
from .in_memory_key_provider import InMemoryKeyProvider
from .loopback_channel import LoopbackSecureChannel

__all__ = ["FakeQkdLink", "InMemoryKeyProvider", "LoopbackSecureChannel"]
