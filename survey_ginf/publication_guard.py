"""Reserva durable entre procesos del mismo usuario/equipo antes de mutar ArcGIS."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sqlite3
import uuid


class PublicationReservation:
    def __init__(self, key: str, *, allow_duplicate: bool = False, resume_attempt_id: str | None = None):
        self.path = Path(os.environ.get(
            "SURVEY_GINF_PUBLICATION_DB", str(Path.home() / ".survey_ginf" / "publications.sqlite")))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.key = key
        self.allow_duplicate = allow_duplicate
        self.attempt_id = uuid.uuid4().hex
        self.status = "RESERVED"
        self.resume_attempt_id = resume_attempt_id
        self.details = {}

    def __enter__(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS publications (seq INTEGER PRIMARY KEY, "
                        "attempt_id TEXT UNIQUE, subject TEXT, status TEXT, updated TEXT, details TEXT)")
            con.execute("BEGIN IMMEDIATE")
            if self.resume_attempt_id:
                previous = con.execute("SELECT subject,status,details FROM publications WHERE attempt_id=?",
                                       (self.resume_attempt_id,)).fetchone()
                if not previous or previous[0] != self.key or previous[1] != "CREATED":
                    raise RuntimeError("El intento no es un borrador recuperable de esta cuenta y candidato")
                self.details = json.loads(previous[2])
                if not self.details.get("draft_id"):
                    raise RuntimeError("No se conoce el borrador; compruebe el estado remoto")
                self.attempt_id = self.resume_attempt_id
                con.execute("UPDATE publications SET status='RESUMING' WHERE attempt_id=?", (self.attempt_id,))
                self.status = "RESUMING"
                return self
            previous = con.execute("SELECT status FROM publications WHERE subject=? ORDER BY seq DESC LIMIT 1",
                                   (self.key,)).fetchone()
            if previous and not (self.allow_duplicate and previous[0] == "PUBLISHED"):
                raise RuntimeError(f"PUBLICACION_RESERVADA: estado {previous[0]}; "
                                   f"revise el intento anterior antes de reintentar. Registro: {self.path}")
            con.execute("INSERT INTO publications(attempt_id,subject,status,updated,details) VALUES(?,?,?,?,?)",
                        (self.attempt_id, self.key, self.status, datetime.now(timezone.utc).isoformat(), "{}"))
        return self

    def update(self, status: str, **details):
        self.details.update(details)
        with closing(sqlite3.connect(self.path, timeout=30)) as con, con:
            con.execute("UPDATE publications SET status=?,updated=?,details=? WHERE attempt_id=?",
                        (status, datetime.now(timezone.utc).isoformat(), json.dumps(self.details), self.attempt_id))
        self.status = status

    def __exit__(self, exc_type, exc, traceback):
        if self.status == "RESUMING":
            # Una comprobación fallida antes de publish no mutó el borrador.
            self.update("CREATED")
        # Solo se libera si todavía no se intentó ninguna creación remota.
        if self.status == "RESERVED":
            with closing(sqlite3.connect(self.path, timeout=30)) as con, con:
                con.execute("DELETE FROM publications WHERE attempt_id=?", (self.attempt_id,))
        # CREATING/CREATED quedan bloqueados incluso ante muerte del proceso.
        # El ID del borrador y los recibos permiten reconciliar el intento remoto.
        return False


def list_publications() -> list[dict]:
    path = Path(os.environ.get("SURVEY_GINF_PUBLICATION_DB", str(Path.home() / ".survey_ginf" / "publications.sqlite")))
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute("SELECT attempt_id,subject,status,updated,details FROM publications ORDER BY seq DESC").fetchall()
    return [{**dict(row), "subject": json.loads(row["subject"]), "details": json.loads(row["details"])} for row in rows]


def inspect_publication(service, attempt_id: str) -> dict:
    service._require()
    entry = next((row for row in list_publications() if row["attempt_id"] == attempt_id), None)
    if entry is None:
        raise ValueError("Intento no encontrado")
    portal, owner, release_id = entry["subject"]
    actual_portal = str(getattr(service.gis, "url", "https://www.arcgis.com")).rstrip("/").casefold()
    if portal != actual_portal or owner != str(service.gis.users.me.username).casefold():
        raise ValueError("Conecta el portal y propietario originales antes de recuperar")
    hits = service.gis.content.search(query=f'tags:"GINF_RC_{release_id[:24]}" AND owner:{owner}', item_type="Form", max_items=100)
    items = [{"id": str(item.id), "title": str(item.title), "owner": str(item.owner)} for item in hits]
    return {"attempt": entry, "remoteItems": items,
            "canResume": entry["status"] == "CREATED" and len(items) == 1
            and items[0]["id"] == entry["details"].get("draft_id"),
            "note": "La consulta confirma presencia, no demuestra que el formulario esté publicado o vacío."}
