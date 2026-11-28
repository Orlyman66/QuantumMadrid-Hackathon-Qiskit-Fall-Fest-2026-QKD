"""Fichero de clave BB84 (Equipo 3): puente entre una ejecución externa (Colab / IBM) y el KME.

Formato (el del equipo, `key_BB84.json`), un objeto por clave:
    {"key_ID": "<uuid>", "protocol": "BB84", "platform": "...", "key": "<base64 32 B>",
     "key_bits": 256, "encoding": "base64", "fingerprint_sha256": "<hex>",
     "status": "PASS", "verified": true, "mode": "DEMO_ONLY", "production_ready": false}

El fichero contiene MATERIAL DE CLAVE EN CLARO: no se versiona (ver .gitignore), se crea con
permisos 600 y conviene borrarlo tras depositarlo en los KMEs.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

KEY_BITS = 256


class KeyFileError(ValueError):
    pass


@dataclass(frozen=True)
class KeyFileRecord:
    key_id: str
    key: bytes
    platform: str
    mode: str
    production_ready: bool


def export_key_json(path: Path, key_id: str, key: bytes, platform: str = "qnode BB84 simulation",
                    verified: bool = True, mode: str = "DEMO_ONLY") -> dict[str, Any]:
    if len(key) * 8 != KEY_BITS:
        raise KeyFileError(f"La clave debe tener {KEY_BITS} bits")
    data = {
        "key_ID": str(uuid.UUID(key_id)),
        "protocol": "BB84",
        "platform": platform,
        "key": base64.b64encode(key).decode(),
        "key_bits": KEY_BITS,
        "encoding": "base64",
        "fingerprint_sha256": hashlib.sha256(key).hexdigest(),
        "status": "PASS",
        "verified": verified,
        "mode": mode,
        "production_ready": False,
    }
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    return data


def load_key_json(path: Path) -> KeyFileRecord:
    """Lee y valida un fichero de clave. Raises KeyFileError si no es una clave BB84 aceptada."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KeyFileError(f"No se puede leer {path}: {exc}") from exc
    if not isinstance(d, dict):
        raise KeyFileError("El fichero debe contener un objeto JSON")
    if d.get("protocol") != "BB84" or d.get("encoding", "base64") != "base64":
        raise KeyFileError("Solo se admiten claves BB84 codificadas en base64")
    if d.get("status") != "PASS" or d.get("verified") is False:
        raise KeyFileError("La clave no superó la estimación de QBER o la verificación")
    try:
        key_id = str(uuid.UUID(str(d["key_ID"])))
        key = base64.b64decode(str(d["key"]), validate=True)
    except (KeyError, ValueError, binascii.Error) as exc:
        raise KeyFileError(f"key_ID o key inválidos: {exc}") from exc
    if len(key) * 8 != KEY_BITS or d.get("key_bits", KEY_BITS) != KEY_BITS:
        raise KeyFileError(f"La clave debe tener {KEY_BITS} bits")
    fp = d.get("fingerprint_sha256")
    if fp is not None and fp != hashlib.sha256(key).hexdigest():
        raise KeyFileError("fingerprint_sha256 no coincide: fichero corrupto o manipulado")
    return KeyFileRecord(key_id, key, str(d.get("platform", "desconocida")), str(d.get("mode", "DEMO_ONLY")),
                         bool(d.get("production_ready", False)))
