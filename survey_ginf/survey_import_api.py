from contextlib import ExitStack, contextmanager
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from fastapi import HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from .survey_responses import download_responses
from .connection_diagnostics import record_connection_failure
from openpyxl import load_workbook, Workbook


class SurveyImportRequest(BaseModel):
    survey_ids: list[str] = Field(min_length=1, max_length=10)


@contextmanager
def reserve_import(state):
    with state.lock:
        if getattr(state, "importing_responses", False):
            raise HTTPException(409, "Ya hay una importación de respuestas en curso. Espere a que termine.")
        state.importing_responses = True
    try:
        yield
    finally:
        with state.lock:
            state.importing_responses = False


def register_survey_import_routes(app, store, upload_files, assert_mutable):
    @app.post("/api/sessions/{session_id}/arcgis/import-responses")
    async def import_responses(session_id: str, payload: SurveyImportRequest):
        state = store.get(session_id)
        assert_mutable(state)
        if not state.arcgis_user:
            raise HTTPException(409, "Conecte su cuenta de ArcGIS antes de importar respuestas.")
        ids = payload.survey_ids
        available = {s["id"] for s in state.surveys}
        if any(not re.fullmatch(r"[a-fA-F0-9]{32}", value) for value in ids):
            raise HTTPException(400, "Identificador de formulario no válido.")
        if len(set(ids)) != len(ids) or not set(ids) <= available:
            raise HTTPException(400, "Seleccione formularios de la lista de su cuenta, sin duplicarlos.")
        imported = {info.get("survey_source", {}).get("survey_id") for info in state.file_info.values()}
        if set(ids) & imported:
            raise HTTPException(409, "Uno de los formularios ya está agregado. Quite su archivo antes de traer una copia actualizada.")
        with reserve_import(state), TemporaryDirectory(prefix="survey-responses-") as temporary, ExitStack() as handles:
            sources, files, file_sources = [], [], []
            for survey_id in ids:
                try:
                    path, source = await run_in_threadpool(download_responses, state.arcgis, survey_id, Path(temporary))
                except ValueError as exc:
                    raise HTTPException(400, str(exc)) from None
                except Exception as exc:
                    incident, _ = record_connection_failure(state.output_dir / "diagnosticos", "import_responses", exc)
                    raise HTTPException(502, f"No se pudieron consultar las respuestas de ArcGIS. Revise los permisos y la conexión. No se incorporó el lote. Referencia: {incident}.") from None
                source["imported_at"] = datetime.now(timezone.utc).isoformat()
                sources.append(source)
                # The pipeline processes one table per input: register every repeat,
                # rather than letting AUTO choose one sheet and omit the others.
                workbook = load_workbook(path, read_only=True)
                try:
                    for index, table in enumerate(source["tables"]):
                        if table["records"] == 0:
                            continue
                        target = path.with_name(f"{path.stem}_tabla_{index + 1}.xlsx")
                        book = Workbook()
                        sheet = book.active
                        sheet.title = table["sheet"]
                        for row in workbook[table["sheet"]].iter_rows(values_only=True):
                            sheet.append(row)
                        book.save(target)
                        files.append(UploadFile(file=handles.enter_context(target.open("rb")), filename=target.name))
                        file_sources.append({**source, "imported_table": table})
                finally:
                    workbook.close()
            # Reuse the existing validation, quota checks and atomic batch registration.
            result = await upload_files(session_id, files)
            with state.lock:
                for uploaded, source in zip(result["files"], file_sources):
                    state.file_info[uploaded["id"]]["survey_source"] = source
                store.save(state)
            return {"ok": True, "files": result["files"], "sources": sources,
                    "records": sum(s["records"] for s in sources)}
