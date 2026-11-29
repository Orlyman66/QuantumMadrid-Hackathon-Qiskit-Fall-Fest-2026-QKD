"""python -m qnode.ui [--port 8000] [--no-browser]"""
from __future__ import annotations

import argparse
import threading
import webbrowser

import uvicorn


def main() -> None:
    ap = argparse.ArgumentParser(description="Interfaz web de la demo qnode")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true", help="No abrir el navegador automáticamente")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}"
    print(f"Demo qnode en {url}  (Ctrl+C para salir)")
    if not a.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run("qnode.ui.app:app", host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
