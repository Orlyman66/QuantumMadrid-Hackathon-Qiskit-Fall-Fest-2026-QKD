"""Endpoint del canal clásico (Equipo 2). C4 lado servidor.

    POST /peer/v1/envelopes  -> 202 DeliveryReceipt | 409 | 422 | 400
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/peer/v1", tags=["peer"])

# @router.post("/envelopes", status_code=202, response_model=DeliveryReceipt)
# def receive_envelope(envelope: SecureEnvelope, receiver: EnvelopeReceiver = Depends(...)): ...
