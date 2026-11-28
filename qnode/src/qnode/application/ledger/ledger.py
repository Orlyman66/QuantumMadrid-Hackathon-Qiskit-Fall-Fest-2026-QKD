"""Blockchain + firma (Equipo 1). Diagrama: "Capa Aplicación Blockchain + PQC" y
"Firma digital cuántica". Diseño pendiente; aquí solo se fija la forma."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from qnode.contracts import InboundMessage, NodeId


class SignerPort(Protocol):
    """Firma de bloques. Implementaciones previstas: ML-DSA (PQC) o firma cuántica."""

    def sign(self, data: bytes) -> bytes: ...
    def verify(self, data: bytes, signature: bytes, signer: NodeId) -> bool: ...


@dataclass(frozen=True)
class Block:
    index: int
    prev_hash: str
    timestamp: float
    payload: bytes
    proposer: NodeId
    signature: bytes = b""

    def hash(self) -> str:
        raise NotImplementedError

    def to_bytes(self) -> bytes:
        raise NotImplementedError

    @classmethod
    def from_bytes(cls, data: bytes) -> "Block":
        raise NotImplementedError


class MlDsaSigner(SignerPort):
    def sign(self, data: bytes) -> bytes:
        raise NotImplementedError

    def verify(self, data: bytes, signature: bytes, signer: NodeId) -> bool:
        raise NotImplementedError


class Ledger:
    def __init__(self, node_id: NodeId, signer: SignerPort) -> None:
        self._node_id = node_id
        self._signer = signer
        self._chain: list[Block] = []

    def propose(self, payload: bytes) -> Block:
        raise NotImplementedError

    def handle_block(self, message: InboundMessage) -> None:
        raise NotImplementedError

    def validate_chain(self) -> bool:
        raise NotImplementedError
