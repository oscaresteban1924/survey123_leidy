from __future__ import annotations

from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

import uvicorn
from fastapi.staticfiles import StaticFiles

from .web_api import create_api


def _available_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


def run_web_app() -> int:
    static_dir = Path(__file__).resolve().parent / "web_dist"
    if not (static_dir / "index.html").exists():
        raise RuntimeError("La interfaz React no está compilada. Ejecuta el build del directorio web.")
    app = create_api()
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="react")
    port = _available_port()
    url = f"http://127.0.0.1:{port}/#access_token={app.state.access_token}"

    def open_when_ready():
        time.sleep(0.8)
        webbrowser.open(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning",
                log_config=None if sys.stderr is None else uvicorn.config.LOGGING_CONFIG)
    return 0
