"""'Alg. Optimización' del diagrama (Equipo 3): ajusta parámetros del enlace para
maximizar tasa de clave segura (bits finales / s) dado ruido y demanda."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LinkParameters:
    n_qubits_per_batch: int
    qber_sample_ratio: float
    cascade_passes: int


@dataclass(frozen=True)
class LinkTelemetry:
    last_qber: float
    last_secure_rate_bps: float
    pool_ready: int
    consumption_rate_kps: float   # Claves/s consumidas por el Equipo 2.


class LinkOptimizer:
    def next_parameters(self, telemetry: LinkTelemetry, current: LinkParameters) -> LinkParameters:
        raise NotImplementedError
