"""Interfaz web mínima para la demo: ejecuta `qnode.main.run()` y muestra su salida por capas.

    python -m qnode.ui            # abre http://127.0.0.1:8000

Solo para demostración local: escucha en 127.0.0.1 y ejecuta una simulación cada vez.
"""
from __future__ import annotations

import contextlib
import io
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from qnode.main import run

_PAGE = Path(__file__).with_name("index.html")
_lock = threading.Lock()  # main.run escribe en stdout: una ejecución cada vez

app = FastAPI(title="qnode · demo QKD", docs_url=None, redoc_url=None)


class RunRequest(BaseModel):
    mode: Literal["sim", "bb84"] = "bb84"
    message: str = Field("Hello World", min_length=1, max_length=500)
    qubits: int = Field(32768, ge=4096, le=65536)
    noise: float = Field(0.02, ge=0.0, le=0.3)
    eve: bool = False
    reconciler: Literal["cascade", "hamming"] = "cascade"


class RunResponse(BaseModel):
    ok: bool
    output: str


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index() -> str:
    return _PAGE.read_text(encoding="utf-8")


@app.post("/api/run", response_model=RunResponse)
def run_demo(req: RunRequest) -> RunResponse:
    buf = io.StringIO()
    with _lock, contextlib.redirect_stdout(buf):
        try:
            run(req.mode, req.message, req.qubits, req.noise, req.eve, None, None, req.reconciler)
        except Exception as exc:  # noqa: BLE001 - se muestra en la interfaz
            print(f"\n== ERROR: {type(exc).__name__}: {exc} ==")
    out = buf.getvalue()
    return RunResponse(ok="== OK" in out, output=out)
