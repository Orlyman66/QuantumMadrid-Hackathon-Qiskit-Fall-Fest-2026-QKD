"""Interfaz web de la demo: sirve la página y ejecuta qnode.main.run() con cada escenario."""
from fastapi.testclient import TestClient

from qnode.ui.app import app

client = TestClient(app)


def test_pagina():
    r = client.get("/")
    assert r.status_code == 200 and "Enviar mensaje" in r.text


def test_canal_normal_entrega_el_mensaje():
    d = client.post("/api/run", json={"mode": "bb84", "message": "hola", "noise": 0.02}).json()
    assert d["ok"] and "Integración -> Aplicación: 'hola'" in d["output"]


def test_espia_aborta():
    d = client.post("/api/run", json={"mode": "bb84", "eve": True}).json()
    assert not d["ok"] and "ABORTADO" in d["output"]


def test_parametros_fuera_de_rango():
    assert client.post("/api/run", json={"qubits": 10}).status_code == 422
    assert client.post("/api/run", json={"message": ""}).status_code == 422
