"""API de negocio del nodo (Equipo 1): punto de entrada para usuarios/demo.

    POST /app/v1/messages        {dst_node, payload_b64}       -> DeliveryReceipt
    POST /app/v1/mpc/sessions    {session_id, value, peers}    -> [DeliveryReceipt]
    GET  /app/v1/mpc/sessions/{id}                             -> estado / resultado
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/app/v1", tags=["application"])
