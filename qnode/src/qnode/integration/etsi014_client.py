"""Cliente ETSI GS QKD 014 (Equipo 2). Funciona igual contra el simulador (opción A)
y contra el KME con almacén BB84 (opción B)."""
from __future__ import annotations

import base64

import httpx


class KmeError(Exception):
    pass


class KeyPoolExhaustedError(KmeError):
    """503 del KME: no quedan claves. Reintentable."""


def _client(kme_url: str, verify: bool) -> httpx.Client:
    return httpx.Client(base_url=kme_url, verify=verify, timeout=5.0)


def _first_key(resp: httpx.Response) -> tuple[str, bytes]:
    if resp.status_code == 503:
        raise KeyPoolExhaustedError(resp.text)
    if resp.status_code != 200:
        raise KmeError(f"KME respondió {resp.status_code}: {resp.text}")
    key = resp.json()["keys"][0]
    return str(key["key_ID"]), base64.b64decode(key["key"])


def enc_keys(kme_url: str, slave_sae_id: str, verify: bool = False) -> tuple[str, bytes]:
    """Lado emisor (Alice, master SAE). El KME elige la clave y DEVUELVE su key_ID."""
    with _client(kme_url, verify) as c:
        return _first_key(c.get(f"/api/v1/keys/{slave_sae_id}/enc_keys", params={"number": 1, "size": 256}))


def dec_keys(kme_url: str, master_sae_id: str, key_id: str, verify: bool = False) -> bytes:
    """Lado receptor (Bob, slave SAE). Recupera la misma clave a partir del key_ID."""
    with _client(kme_url, verify) as c:
        _, key = _first_key(c.get(f"/api/v1/keys/{master_sae_id}/dec_keys", params={"key_ID": key_id}))
        return key


def kme_add_key(kme_url: str, key_id: str, key: bytes, verify: bool = False) -> None:
    """OPCIÓN B: deposita una clave BB84 en el KME (no forma parte de ETSI 014)."""
    body = {"keys": [{"key_ID": key_id, "key": base64.b64encode(key).decode()}]}
    with _client(kme_url, verify) as c:
        resp = c.post("/kme/v1/keys", json=body)
        if resp.status_code != 201:
            raise KmeError(f"No se pudo depositar la clave: {resp.status_code} {resp.text}")
