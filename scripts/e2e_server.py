"""Servidor de pruebas de navegador; todos los datos son temporales."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import uvicorn
from fastapi.staticfiles import StaticFiles
from survey_ginf.web_api import create_api

with TemporaryDirectory(prefix="ginf-e2e-") as directory:
    root = Path(directory)
    os.environ["SURVEY_GINF_PUBLICATION_DB"] = str(root / "publications.sqlite")
    app = create_api(root / "sessions", access_token=os.environ["GINF_E2E_TOKEN"])
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "survey_ginf/web_dist", html=True), name="ui")
    uvicorn.run(app, host="127.0.0.1", port=8766)
