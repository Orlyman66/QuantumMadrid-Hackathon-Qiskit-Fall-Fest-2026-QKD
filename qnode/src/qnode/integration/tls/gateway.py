"""Puerta mTLS (Capa 2) delante de cualquier app FastAPI del nodo.

- Exige TLS 1.3 y certificado de cliente de la CA del despliegue.
- Rechaza certificados revocados (por número de serie) aunque no hayan caducado.
- Extrae la identidad (CN) del certificado y la pasa a la app en la cabecera
  `X-Peer-Identity`, descartando cualquier valor que envíe el cliente.
  La app (p. ej. peer_api) comprueba que esa identidad coincide con lo que el sobre dice ser.
Escucha por defecto solo en 127.0.0.1.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable, Optional

from fastapi import FastAPI
from fastapi.testclient import TestClient

from .contexts import server_ssl_context

IDENTITY_HEADER = "X-Peer-Identity"


class RevocationList:
    """Lista de revocación mínima (CRL local) por número de serie en hexadecimal."""

    def __init__(self, serials: Iterable[str] = ()) -> None:
        # Se comparan como enteros: OpenSSL puede devolver el número de serie con ceros a la izquierda.
        self._serials = {int(s, 16) for s in serials}
        self._lock = threading.Lock()

    def revoke(self, serial_hex: str) -> None:
        with self._lock:
            self._serials.add(int(serial_hex, 16))

    def is_revoked(self, serial_hex: str) -> bool:
        with self._lock:
            return int(serial_hex, 16) in self._serials


def _handler(app_client: TestClient, revoked: RevocationList) -> type[BaseHTTPRequestHandler]:
    class Puerta(BaseHTTPRequestHandler):
        def _peer(self) -> tuple[str, str]:
            cert = self.connection.getpeercert()  # ya verificado contra la CA por TLS
            cn = dict(x[0] for x in cert["subject"])["commonName"]
            return cn, cert["serialNumber"]

        def _send(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _forward(self, method: str) -> None:
            cn, serial = self._peer()
            if revoked.is_revoked(serial):
                error = {"code": "CERT_REVOKED", "detail": f"certificado de {cn} revocado"}
                self._send(403, json.dumps(error).encode())
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            headers = {k: v for k, v in self.headers.items() if k.lower() != IDENTITY_HEADER.lower()}
            headers[IDENTITY_HEADER] = cn
            r = app_client.request(method, self.path, content=body or None, headers=headers)
            self._send(r.status_code, r.content)

        def do_GET(self) -> None:
            self._forward("GET")

        def do_POST(self) -> None:
            self._forward("POST")

        def log_message(self, *args: object) -> None:
            pass

    return Puerta


class MtlsGateway:
    def __init__(self, app: FastAPI, cert: Path, key: Path, ca_cert: Path,
                 revoked: Optional[RevocationList] = None, host: str = "127.0.0.1", port: int = 0) -> None:
        self.revoked = revoked or RevocationList()
        self._server = ThreadingHTTPServer((host, port), _handler(TestClient(app), self.revoked))
        self._server.socket = server_ssl_context(cert, key, ca_cert).wrap_socket(self._server.socket, server_side=True)
        self.url = f"https://{host}:{self._server.server_address[1]}"

    def start(self) -> "MtlsGateway":
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
