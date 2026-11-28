"""Mock C3 para el Equipo 3 (KME): genera lotes "destilados" instantáneos con
secrets.token_bytes, idénticos para Alice y Bob si comparten `seed_channel`."""
from __future__ import annotations

from qnode.contracts import DistilledBatch, QkdLinkPort


class FakeQkdLink(QkdLinkPort):
    def __init__(self, keys_per_batch: int = 32, simulated_qber: float = 0.02) -> None:
        self._keys_per_batch = keys_per_batch
        self._qber = simulated_qber

    def run_batch(self, n_qubits: int) -> DistilledBatch:
        raise NotImplementedError
