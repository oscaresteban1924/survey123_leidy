from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import getpass
import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import uuid
import zipfile

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .arcgis_service import Survey123Service
from .batch import process_batch
from .detector import detect_mapping, schema_fingerprint, semantic_signature
from .intelligence import mapping_evidence
from .io_utils import file_sha256, read_table, write_safe_excel_sheet
from .preflight import preflight_file
from .preflight import write_preflight_report
from .governance import GovernanceLedger
from .portfolio import scan_survey_portfolio
from .release import approve_release_candidate, verify_release_candidate
from .reporting import generate_html_report
from .review import CORRECTABLE
from .review_control import prepare_review_packet, approve_review_packet, apply_review_packet
from .recipes import RecipeStore
from .schema import APP_VERSION, MappingRecipe, STANDARD_FIELDS
from .territory import TerritoryResolver
from .policy import load_policy
from .custom_rules import load_rulepack
from .shapefile_input import inspect_shapefile_archive


SUPPORTED = {".xlsx", ".xls", ".csv", ".zip"}
MAX_FILES_PER_SESSION = 100
MAX_FILE_BYTES = 250 * 1024 * 1024
MAX_SESSION_BYTES = 2 * 1024 * 1024 * 1024
MAX_XLSX_EXPANDED_BYTES = 2 * 1024 * 1024 * 1024
MAX_XLSX_COMPRESSION_RATIO = 200
PIPELINE_SEMAPHORE = threading.BoundedSemaphore(2)
MAP_ATTR = {
    "id_enc": "id_source", "cod_com": "comuna_source", "cod_bar": "barrio_sources",
    "longitud": "lon_source", "latitud": "lat_source", "coord_x": "x_source",
    "coord_y": "y_source", "fecha": "fecha_source", "hr_inicio": "start_source",
    "hr_fin": "end_source", "disposit": "device_source", "cod_manz": "manzana_source",
    "observ": "observ_source",
}
FIELD_LABELS = {
    "id_enc": "Identificador de la encuesta", "cod_com": "Comuna o corregimiento",
    "cod_bar": "Barrio o vereda", "longitud": "Longitud", "latitud": "Latitud",
    "coord_x": "Coordenada X", "coord_y": "Coordenada Y", "fecha": "Fecha",
    "hr_inicio": "Hora de inicio", "hr_fin": "Hora de finalización",
    "disposit": "Dispositivo utilizado", "cod_manz": "Manzana catastral",
    "observ": "Observaciones",
}
FIELD_DESCRIPTIONS = {
    "id_enc": "Código único que identifica cada respuesta.",
    "cod_com": "Nombre o código de la comuna o corregimiento.",
    "cod_bar": "Nombre o código del barrio o vereda. Puede combinar varias columnas.",
    "longitud": "Coordenada geográfica en grados decimales.",
    "latitud": "Coordenada geográfica en grados decimales.",
    "coord_x": "Coordenada X proyectada, expresada en metros.",
    "coord_y": "Coordenada Y proyectada, expresada en metros.",
    "fecha": "Fecha en la que se realizó la encuesta.",
    "hr_inicio": "Hora en que comenzó la captura.",
    "hr_fin": "Hora en que terminó la captura.",
    "disposit": "Equipo o aplicación utilizada para capturar la encuesta.",
    "cod_manz": "Código de manzana catastral, cuando aplica.",
    "observ": "Comentarios u observaciones de campo.",
}


@dataclass
class SessionState:
    id: str
    root: Path
    upload_dir: Path
    output_dir: Path
    files: dict[str, Path] = field(default_factory=dict)
    file_names: dict[str, str] = field(default_factory=dict)
    file_info: dict[str, dict] = field(default_factory=dict)
    structures: dict[str, dict] = field(default_factory=dict)
    arcgis: Survey123Service = field(default_factory=Survey123Service)
    arcgis_user: str | None = None
    surveys: list[dict] = field(default_factory=list)
    release_candidate: Path | None = None
    release_id: str | None = None
    release_context_sha256: str | None = None
    review_packet: Path | None = None
    latest_run_dir: Path | None = None
    running: bool = False
    workers: int = 2
    resume: bool = True
    require_approved_recipe: bool = True
    policy_path: str | None = None
    rules_path: str | None = None
    lock: threading.RLock = field(default_factory=threading.RLock)

    @property
    def recipe_store(self) -> RecipeStore:
        return RecipeStore(self.output_dir / ".survey_ginf_recipes")


class SessionStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, SessionState] = {}
        self.lock = threading.RLock()
        self._load_existing()

    def _load_existing(self) -> None:
        for session_root in sorted(self.root.iterdir()) if self.root.exists() else []:
            if not session_root.is_dir():
                continue
            upload_dir = session_root / "entradas"
            output_dir = session_root / "resultados"
            if not upload_dir.is_dir() or not output_dir.is_dir():
                continue
            state = SessionState(session_root.name, session_root, upload_dir, output_dir)
            meta_path = session_root / ".session.json"
            metadata: dict = {}
            if meta_path.is_file():
                try:
                    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    metadata = {}
            for path in sorted(upload_dir.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED or ".staging-" in str(path):
                    continue
                file_id = path.parent.name
                state.files[file_id] = path
                saved_name = (metadata.get("file_names") or {}).get(file_id)
                suffix = path.suffix.lower()
                inferred = re.sub(rf"__{re.escape(file_id)}$", "", path.stem) + suffix
                state.file_names[file_id] = saved_name or inferred
                if suffix == ".zip":
                    try:
                        state.file_info[file_id] = inspect_shapefile_archive(path).as_dict()
                    except ValueError as exc:
                        state.file_info[file_id] = {
                            "kind": "shapefile", "validation_status": "ERROR",
                            "warnings": [str(exc)],
                        }
            run_dirs = [p for p in (output_dir / "ejecuciones").glob("*") if p.is_dir()] if (output_dir / "ejecuciones").is_dir() else []
            valid_runs = [p for p in run_dirs if (p / "MANIFIESTO_LOTE_GINF.json").is_file()]
            if valid_runs:
                state.latest_run_dir = max(valid_runs, key=lambda p: p.stat().st_mtime)
            state.workers = max(1, min(8, int(metadata.get("workers", 2))))
            state.resume = bool(metadata.get("resume", True))
            state.require_approved_recipe = bool(metadata.get("require_approved_recipe", True))
            state.policy_path = metadata.get("policy_path")
            state.rules_path = metadata.get("rules_path")
            self.sessions[state.id] = state

    def save(self, state: SessionState) -> None:
        payload = {
            "id": state.id, "file_names": state.file_names, "file_info": state.file_info,
            "latest_run_dir": str(state.latest_run_dir) if state.latest_run_dir else None,
            "workers": state.workers, "resume": state.resume,
            "require_approved_recipe": state.require_approved_recipe,
            "policy_path": state.policy_path, "rules_path": state.rules_path,
        }
        target = state.root / ".session.json"
        temporary = state.root / f".session.{uuid.uuid4().hex}.tmp"
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(target)

    def create(self) -> SessionState:
        session_id = uuid.uuid4().hex
        root = self.root / session_id
        state = SessionState(session_id, root, root / "entradas", root / "resultados")
        state.upload_dir.mkdir(parents=True)
        state.output_dir.mkdir(parents=True)
        with self.lock:
            self.sessions[session_id] = state
        self.save(state)
        return state

    def latest(self) -> SessionState | None:
        with self.lock:
            states = list(self.sessions.values())
        return max(states, key=lambda item: item.root.stat().st_mtime) if states else None

    def get(self, session_id: str) -> SessionState:
        with self.lock:
            state = self.sessions.get(session_id)
        if state is None:
            raise HTTPException(404, "La sesión ya no existe. Crea una nueva.")
        return state


class MappingPayload(BaseModel):
    values: dict[str, list[str]] = Field(default_factory=dict)
    input_crs: str = "AUTO"
    coordinate_authority: str = "AUTO"
    manzana_aplica: bool = False
    actor: str = "usuario-web"
    approval_note: str = "Correspondencias confirmadas desde la interfaz web."


class ArcGISConnectPayload(BaseModel):
    portal: str = "https://www.arcgis.com"
    username: str | None = None
    password: str | None = None
    profile: str | None = None
    save_profile: bool = False


class SurveyOptions(BaseModel):
    survey_id: str
    capture_target: str = "HYBRID"
    manzana_aplica: bool = False
    use_js_projection: bool = True
    gps_accuracy_threshold: float | None = None
    gps_accuracy_block: bool = False
    prepared_by: str = "usuario-web"


class ReleaseApprovalPayload(BaseModel):
    approver: str
    note: str
    release_id: str | None = None


class ReleasePublishPayload(BaseModel):
    new_title: str | None = None
    folder: str | None = None
    release_id: str | None = None


class ReleaseVerifyPayload(BaseModel):
    release_id: str | None = None


class ReviewSavePayload(BaseModel):
    records: list[dict] = Field(default_factory=list)


class ReviewProposalPayload(BaseModel):
    proposer: str
    note: str = ""


class ReviewApprovalPayload(BaseModel):
    approver: str
    note: str


class ReviewApplyPayload(BaseModel):
    actor: str | None = None


class SettingsPayload(BaseModel):
    workers: int = Field(default=2, ge=1, le=8)
    resume: bool = True
    require_approved_recipe: bool = True
    policy_path: str | None = None
    rules_path: str | None = None


def _safe_name(name: str) -> str:
    clean = Path(name or "archivo").name
    clean = re.sub(r"[^A-Za-z0-9áéíóúÁÉÍÓÚñÑ._ -]+", "_", clean).strip(" .")
    return clean or "archivo"


def _selected(recipe: MappingRecipe, field_name: str) -> list[str]:
    value = getattr(recipe, MAP_ATTR[field_name])
    if isinstance(value, list):
        return [str(x) for x in value]
    return [str(value)] if value else []


def _examples(frame, columns: list[str]) -> list[str]:
    examples: list[str] = []
    for column in columns[:3]:
        if column not in frame.columns:
            continue
        values = frame[column].dropna().astype(str)
        values = values[values.str.strip() != ""].drop_duplicates().head(3).tolist()
        examples.extend(values)
    return examples[:5]


def _assert_mutable(state: SessionState) -> None:
    with state.lock:
        if state.running:
            raise HTTPException(409, "La ejecución está activa. Espera a que termine antes de modificar la sesión.")


def _survey_context(payload: SurveyOptions) -> str:
    raw = json.dumps(payload.model_dump(exclude={"prepared_by"}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _invalidate_release(state: SessionState) -> None:
    state.release_candidate = None
    state.release_id = None
    state.release_context_sha256 = None


def _require_release(state: SessionState, release_id: str | None) -> Path:
    if state.release_candidate is None or state.release_id is None:
        raise HTTPException(409, "Primero prepara un Release Candidate válido.")
    if release_id and release_id != state.release_id:
        raise HTTPException(409, "El Release Candidate solicitado no coincide con el candidato activo.")
    return state.release_candidate


def _validate_xlsx_archive(path: Path) -> None:
    if path.suffix.lower() != ".xlsx":
        return
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            expanded = sum(item.file_size for item in members)
            compressed = max(1, sum(item.compress_size for item in members))
            if len(members) > 20_000 or expanded > MAX_XLSX_EXPANDED_BYTES:
                raise HTTPException(413, f"{path.name}: el libro expandido supera el límite seguro.")
            if expanded / compressed > MAX_XLSX_COMPRESSION_RATIO:
                raise HTTPException(413, f"{path.name}: relación de compresión sospechosa.")
    except zipfile.BadZipFile as exc:
        raise HTTPException(400, f"{path.name}: no es un archivo XLSX válido.") from exc


def _source_info(path: Path, display_name: str | None = None) -> dict[str, object]:
    if path.suffix.lower() == ".zip":
        try:
            return inspect_shapefile_archive(path).as_dict()
        except ValueError as exc:
            raise HTTPException(400, f"{display_name or path.name}: {exc}") from exc
    return {
        "kind": "table", "validation_status": "VALIDADO",
        "source_format": path.suffix.lower().lstrip(".").upper(),
    }


def _review_key(row: dict | pd.Series) -> tuple[str, str, str, str]:
    def clean(value: object) -> str:
        if value is None:
            return ""
        try:
            if pd.isna(value):
                return ""
        except (TypeError, ValueError):
            pass
        return str(value).strip()
    record_id = clean(row.get("record_id")) or clean(row.get("actual__id_enc"))
    return (
        clean(row.get("run_id")), clean(row.get("output_sha256")),
        record_id, clean(row.get("archivo_fuente")),
    )


def create_api(data_root: str | Path | None = None) -> FastAPI:
    root = Path(data_root) if data_root else Path.cwd() / "resultados_web"
    store = SessionStore(root)
    territory = TerritoryResolver()
    app = FastAPI(title="Survey GINF Web", version=APP_VERSION)
    app.state.session_store = store
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"], allow_headers=["*"], allow_credentials=True,
    )

    @app.middleware("http")
    async def local_origin_and_security_headers(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":", 1)[0].casefold()
        if host and host not in {"127.0.0.1", "localhost", "testserver"}:
            return JSONResponse(status_code=400, content={"detail": "Host no autorizado."})
        origin = request.headers.get("origin")
        if origin and origin not in {
            "http://localhost:5173", "http://127.0.0.1:5173",
            "http://localhost:8765", "http://127.0.0.1:8765",
        }:
            return JSONResponse(status_code=403, content={"detail": "Origen no autorizado."})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(Exception)
    async def application_error(_request, exc: Exception):
        incident_id = uuid.uuid4().hex
        return JSONResponse(
            status_code=500,
            content={"detail": "Ocurrió un error interno. La operación no se confirmó.", "incidentId": incident_id},
        )

    @app.get("/api/health")
    def health():
        catalog = territory.catalog_summary()
        validation = territory.catalog_validation()
        return {
            "ok": True, "version": APP_VERSION,
            "capabilities": {
                "inputs": {
                    "tables": {"extensions": [".xlsx", ".xls", ".csv"]},
                    "shapefile": {
                        "extension": ".zip", "layersPerArchive": 1,
                        "requiredComponents": [".shp", ".shx", ".dbf", ".prj"],
                        "optionalComponents": [".cpg"],
                        "geometryTypes": ["Point", "PointM", "PointZ"],
                        "requiresPrj": True, "targetCrs": "EPSG:9377",
                        "maxFileBytes": MAX_FILE_BYTES, "maxSessionBytes": MAX_SESSION_BYTES,
                        "ordinatePolicy": "La salida usa X/Y; M/Z se preservan únicamente en la fuente original.",
                    },
                }
            },
            "catalog": {
                "territories": catalog["barrios_veredas"],
                "districts": catalog["comunas_corregimientos_con_nombre"],
                "fingerprint": territory.catalog_fingerprint,
                "valid": validation["ok"], "issues": validation.get("issues", []),
            },
        }

    @app.post("/api/sessions")
    def create_session():
        state = store.create()
        return {"id": state.id, "outputDir": str(state.output_dir), "files": []}

    @app.get("/api/sessions/latest")
    def latest_session():
        state = store.latest()
        if state is None:
            raise HTTPException(404, "No existe una sesión recuperable.")
        return get_session(state.id)

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str):
        state = store.get(session_id)
        return {
            "id": state.id, "outputDir": str(state.output_dir),
            "files": [{
                "id": key, "name": state.file_names.get(key, path.name), "size": path.stat().st_size,
                **state.file_info.get(key, {
                    "kind": "table", "validation_status": "VALIDADO",
                    "source_format": path.suffix.lower().lstrip(".").upper(),
                }),
            } for key, path in state.files.items()],
            "structures": list(state.structures.values()),
        }

    @app.post("/api/sessions/{session_id}/files")
    async def upload_files(session_id: str, files: list[UploadFile] = File(...)):
        state = store.get(session_id)
        _assert_mutable(state)
        if not files:
            raise HTTPException(400, "Selecciona al menos un archivo.")
        if len(state.files) + len(files) > MAX_FILES_PER_SESSION:
            raise HTTPException(413, f"La sesión admite máximo {MAX_FILES_PER_SESSION} archivos.")
        incoming_meta = [(_safe_name(item.filename or "archivo"), item) for item in files]
        for name, _incoming in incoming_meta:
            if Path(name).suffix.lower() not in SUPPORTED:
                raise HTTPException(400, f"{name}: usa Excel, CSV o un paquete Shapefile ZIP.")
        existing_bytes = sum(path.stat().st_size for path in state.files.values() if path.exists())
        stage = state.upload_dir / f".staging-{uuid.uuid4().hex}"
        stage.mkdir(parents=True)
        prepared: list[tuple[str, str, Path, int, str, dict[str, object]]] = []
        batch_bytes = 0
        try:
            for name, incoming in incoming_meta:
                file_id = uuid.uuid4().hex
                visible = Path(name)
                target = stage / file_id / f"{visible.stem}__{file_id}{visible.suffix.lower()}"
                target.parent.mkdir(parents=True)
                size = 0
                with target.open("wb") as output:
                    while chunk := await incoming.read(1024 * 1024):
                        size += len(chunk)
                        batch_bytes += len(chunk)
                        if size > MAX_FILE_BYTES:
                            raise HTTPException(413, f"{name}: supera el límite de 250 MB.")
                        if existing_bytes + batch_bytes > MAX_SESSION_BYTES:
                            raise HTTPException(413, "La sesión supera la cuota máxima de 2 GB.")
                        output.write(chunk)
                _validate_xlsx_archive(target)
                source_info = await run_in_threadpool(_source_info, target, name)
                prepared.append((file_id, name, target, size, file_sha256(target), source_info))
            uploaded = []
            with state.lock:
                if state.running:
                    raise HTTPException(409, "La ejecución inició durante la carga; no se incorporó ningún archivo.")
                if len(state.files) + len(prepared) > MAX_FILES_PER_SESSION:
                    raise HTTPException(413, f"La sesión admite máximo {MAX_FILES_PER_SESSION} archivos.")
                current_bytes = sum(path.stat().st_size for path in state.files.values() if path.exists())
                if current_bytes + batch_bytes > MAX_SESSION_BYTES:
                    raise HTTPException(413, "La sesión supera la cuota máxima de 2 GB.")
                for file_id, name, staged, size, sha, source_info in prepared:
                    final_dir = state.upload_dir / file_id
                    staged.parent.replace(final_dir)
                    target = final_dir / staged.name
                    state.files[file_id] = target
                    state.file_names[file_id] = name
                    state.file_info[file_id] = source_info
                    uploaded.append({"id": file_id, "name": name, "size": size, "sha256": sha, **source_info})
                state.structures.clear()
                store.save(state)
            return {"files": uploaded, "total": len(state.files)}
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    @app.delete("/api/sessions/{session_id}/files/{file_id}")
    def delete_file(session_id: str, file_id: str):
        state = store.get(session_id)
        _assert_mutable(state)
        path = state.files.pop(file_id, None)
        if path is None:
            raise HTTPException(404, "Archivo no encontrado.")
        shutil.rmtree(path.parent, ignore_errors=True)
        state.file_names.pop(file_id, None)
        state.file_info.pop(file_id, None)
        state.structures.clear()
        store.save(state)
        return {"ok": True, "total": len(state.files)}

    @app.post("/api/sessions/{session_id}/analyze")
    def analyze(session_id: str):
        state = store.get(session_id)
        _assert_mutable(state)
        if not state.files:
            raise HTTPException(400, "Agrega al menos un archivo.")
        invalid = [
            state.file_names.get(file_id, path.name)
            for file_id, path in state.files.items()
            if state.file_info.get(file_id, {}).get("validation_status") == "ERROR"
        ]
        if invalid:
            raise HTTPException(400, "Quita o reemplaza los archivos inválidos antes de analizar: " + ", ".join(invalid))
        grouped: dict[str, dict] = {}
        for file_id, path in state.files.items():
            frame = read_table(path)
            detection = detect_mapping(frame)
            fingerprint = schema_fingerprint(frame.columns)
            semantic = semantic_signature(frame)
            structure_id = f"{fingerprint}--{semantic}"
            if structure_id not in grouped:
                evidence = mapping_evidence(frame, territory=territory, top_n=5)
                fields = []
                for spec in STANDARD_FIELDS:
                    selected = _selected(detection.recipe, spec.name)
                    candidates = []
                    if not evidence.empty:
                        subset = evidence[evidence["campo_estandar"] == spec.name].sort_values("rank")
                        candidates = subset["columna_fuente"].astype(str).drop_duplicates().head(5).tolist()
                    fields.append({
                        "name": spec.name, "label": FIELD_LABELS[spec.name],
                        "description": FIELD_DESCRIPTIONS[spec.name],
                        "required": spec.required, "multiple": spec.name == "cod_bar",
                        "selected": selected, "confidence": int(detection.confidence.get(spec.name, 0) or 0),
                        "reason": detection.notes.get(spec.name, ""),
                        "examples": _examples(frame, selected), "candidates": candidates,
                    })
                grouped[structure_id] = {
                    "fingerprint": structure_id, "schemaFingerprint": fingerprint, "semanticSignature": semantic,
                    "representativeFileId": file_id, "representativeName": state.file_names.get(file_id, path.name),
                    "fileIds": [], "fileCount": 0, "rowCount": 0,
                    "columns": [str(x) for x in frame.columns], "fields": fields,
                    "sourceSheet": frame.attrs.get("source_sheet"),
                    "sourceFormat": frame.attrs.get("source_format") or path.suffix.lower().lstrip(".").upper(),
                    "sourceLayer": frame.attrs.get("source_layer"),
                    "sourceCrs": frame.attrs.get("source_crs"),
                    "geometryType": frame.attrs.get("geometry_type"),
                    "geometryXColumn": frame.attrs.get("geometry_x_column"),
                    "geometryYColumn": frame.attrs.get("geometry_y_column"),
                    "inputCrs": detection.recipe.input_crs,
                    "coordinateAuthority": detection.recipe.coordinate_authority,
                    "reviewed": False, "blockers": detection.blockers,
                }
            grouped[structure_id]["fileIds"].append(file_id)
            grouped[structure_id]["fileCount"] += 1
            grouped[structure_id]["rowCount"] += len(frame)
        state.structures = grouped
        inventory = state.output_dir / "inventario_estructuras_web.json"
        inventory.write_text(json.dumps(list(grouped.values()), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"structures": list(grouped.values()), "total": len(grouped), "inventory": str(inventory)}

    @app.put("/api/sessions/{session_id}/structures/{fingerprint}/mapping")
    def save_mapping(session_id: str, fingerprint: str, payload: MappingPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        structure = state.structures.get(fingerprint)
        if structure is None:
            raise HTTPException(404, "Estructura no encontrada. Analiza los archivos nuevamente.")
        allowed = set(structure["columns"])
        unknown = sorted({str(x) for values in payload.values.values() for x in values if str(x) not in allowed})
        if unknown:
            raise HTTPException(400, "Estas columnas ya no existen: " + ", ".join(unknown))
        recipe = MappingRecipe(
            input_crs=payload.input_crs or "AUTO",
            coordinate_authority=payload.coordinate_authority or "AUTO",
            manzana_aplica=payload.manzana_aplica, keep_original=True,
            sheet_name=structure.get("sourceSheet"),
        )
        for spec in STANDARD_FIELDS:
            values = [str(x) for x in payload.values.get(spec.name, []) if str(x) in allowed]
            attr = MAP_ATTR[spec.name]
            setattr(recipe, attr, values if attr == "barrio_sources" else (values[0] if values else None))
        confidence = {item["name"]: int(item.get("confidence") or 0) for item in structure["fields"]}
        notes = {item["name"]: str(item.get("reason") or "") for item in structure["fields"]}
        schema_fp = structure.get("schemaFingerprint") or fingerprint
        path = state.recipe_store.save(
            schema_fp, recipe, approved=True,
            semantic_signature=structure["semanticSignature"],
            catalog_fingerprint=territory.catalog_fingerprint,
            confidence=confidence, notes=notes,
            approved_by=payload.actor or getpass.getuser(),
            approval_note=payload.approval_note.strip() or "Correspondencias confirmadas desde la interfaz web.",
        )
        record = state.recipe_store.load_record(schema_fp, structure["semanticSignature"])
        GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite").append("RECIPE_APPROVED", {
            "fingerprint": schema_fp, "structure_id": fingerprint,
            "semantic_signature": structure["semanticSignature"],
            "catalog_fingerprint": territory.catalog_fingerprint,
            "recipe_sha256": record.recipe_sha256 if record else None, "path": str(path),
            "note": payload.approval_note,
        }, actor=payload.actor or getpass.getuser())
        structure["reviewed"] = True
        for item in structure["fields"]:
            item["selected"] = payload.values.get(item["name"], [])
        return {"ok": True, "reviewed": True}

    @app.post("/api/sessions/{session_id}/preflight")
    def preflight(session_id: str):
        state = store.get(session_id)
        _assert_mutable(state)
        if not state.files:
            raise HTTPException(400, "No hay archivos para comprobar.")
        pending = [item["fingerprint"] for item in state.structures.values() if not item.get("reviewed")]
        if pending:
            raise HTTPException(409, "Confirma las correspondencias de todas las estructuras.")
        report_dir = state.output_dir / "comprobaciones"
        csv_path, json_path, _ = write_preflight_report(
            list(state.files.values()), report_dir, territory, recipes=state.recipe_store,
            require_approved_recipe=state.require_approved_recipe,
        )
        report = json.loads(json_path.read_text(encoding="utf-8"))
        results = report["resultados"]
        ready = sum(1 for item in results if item["ok"])
        return {"ok": ready == len(results), "ready": ready, "blocked": len(results) - ready, "files": results,
                "artifacts": {"csv": str(csv_path), "json": str(json_path)}}

    @app.post("/api/sessions/{session_id}/run")
    def run_pipeline(session_id: str):
        state = store.get(session_id)
        with state.lock:
            if state.running:
                raise HTTPException(409, "Ya hay una ejecución activa en esta sesión.")
            preflight_result = preflight(session_id)
            if not preflight_result["ok"]:
                raise HTTPException(409, "La comprobación tiene bloqueos. Revísalos antes de ejecutar.")
            state.running = True
        run_id = str(uuid.uuid4())
        run_dir = state.output_dir / "ejecuciones" / run_id
        if not PIPELINE_SEMAPHORE.acquire(blocking=False):
            with state.lock:
                state.running = False
            raise HTTPException(429, "Ya hay dos procesos institucionales activos. Espera a que uno termine.")
        try:
            contains_shapefile = any(path.suffix.lower() == ".zip" for path in state.files.values())
            _, _, manifest = process_batch(
                list(state.files.values()), run_dir, territory,
                recipes=state.recipe_store, require_approved_recipe=state.require_approved_recipe,
                workers=1 if contains_shapefile else min(state.workers, max(1, len(state.files))), resume=state.resume,
                policy=load_policy(state.policy_path), rulepack=load_rulepack(state.rules_path),
                ledger=GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"),
                run_id=run_id,
            )
            state.latest_run_dir = run_dir
            store.save(state)
        finally:
            with state.lock:
                state.running = False
            PIPELINE_SEMAPHORE.release()
        records = json.loads(manifest.to_json(orient="records", force_ascii=False))
        processed = sum(1 for row in records if row.get("estado_lote") in {"PROCESADO", "REUTILIZADO_CACHE"})
        blocked = sum(1 for row in records if row.get("estado_lote") == "BLOQUEADO/ERROR")
        return {
            "ok": blocked == 0, "processed": processed, "blocked": blocked,
            "rows": int(manifest["registros"].sum()) if not manifest.empty else 0,
            "outputDir": str(run_dir), "manifest": records, "runId": run_id,
            "definitiveOutput": str(run_dir / "ENTREGA_FINAL_GINF"),
            "deliveryIndex": str(run_dir / "ENTREGA_FINAL_GINF" / "INDICE_ENTREGA_GINF.json"),
            "layers": [{
                "name": Path(str(row.get("capa_shp") or "capa")).stem,
                "shp": row.get("capa_shp"), "zip": row.get("capa_shp_zip"),
                "records": int(row.get("registros") or 0),
                "geometries": int(row.get("geometrias") or 0),
                "nullGeometries": int(row.get("sin_geometria") or 0),
                "crs": "EPSG:9377", "downloadUrl": f"/api/sessions/{session_id}/deliverables/{index}",
            } for index, row in enumerate([item for item in records if item.get("capa_shp_zip")])],
            "preservation": "COMPLETA" if blocked == 0 else "PARCIAL",
        }

    def _open_path(path: Path) -> None:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    @app.post("/api/sessions/{session_id}/open-output")
    def open_output(session_id: str):
        state = store.get(session_id)
        _open_path(state.latest_run_dir or state.output_dir)
        return {"ok": True}

    @app.post("/api/sessions/{session_id}/open-delivery")
    def open_delivery(session_id: str):
        state = store.get(session_id)
        if state.latest_run_dir is None:
            raise HTTPException(404, "Todavía no existe una entrega definitiva en esta sesión.")
        delivery = state.latest_run_dir / "ENTREGA_FINAL_GINF"
        if not delivery.is_dir():
            raise HTTPException(404, "No se encontró la carpeta de entrega definitiva.")
        _open_path(delivery)
        return {"ok": True, "path": str(delivery)}

    @app.get("/api/sessions/{session_id}/deliverables")
    def list_deliverables(session_id: str):
        state = store.get(session_id)
        if state.latest_run_dir is None:
            return {"available": False, "layers": []}
        index = state.latest_run_dir / "ENTREGA_FINAL_GINF" / "INDICE_ENTREGA_GINF.json"
        if not index.is_file():
            return {"available": False, "layers": []}
        payload = json.loads(index.read_text(encoding="utf-8"))
        return {"available": True, "path": str(index.parent), "crs": payload.get("crs_capas"), "layers": payload.get("capas") or []}

    @app.get("/api/sessions/{session_id}/deliverables/{layer_index}")
    def download_deliverable(session_id: str, layer_index: int):
        state = store.get(session_id)
        if state.latest_run_dir is None:
            raise HTTPException(404, "No hay una entrega disponible.")
        delivery = (state.latest_run_dir / "ENTREGA_FINAL_GINF").resolve()
        index = delivery / "INDICE_ENTREGA_GINF.json"
        if not index.is_file():
            raise HTTPException(404, "No existe el índice de entrega.")
        layers = json.loads(index.read_text(encoding="utf-8")).get("capas") or []
        if layer_index < 0 or layer_index >= len(layers):
            raise HTTPException(404, "Capa no encontrada.")
        archive_ref = Path(str(layers[layer_index].get("shapefile_zip") or ""))
        archive = (archive_ref if archive_ref.is_absolute() else delivery / archive_ref).resolve()
        if delivery not in archive.parents or not archive.is_file():
            raise HTTPException(404, "El paquete SHP no está disponible.")
        return FileResponse(archive, media_type="application/zip", filename=archive.name)

    @app.post("/api/sessions/{session_id}/arcgis/connect")
    def arcgis_connect(session_id: str, payload: ArcGISConnectPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        _invalidate_release(state)
        user = state.arcgis.connect(
            payload.portal or "https://www.arcgis.com", username=payload.username or None,
            password=payload.password or None, profile=payload.profile or None,
            save_profile=payload.save_profile,
        )
        surveys = state.arcgis.list_surveys()
        state.arcgis_user = user
        state.surveys = [
            {"id": item.item_id, "title": item.title, "owner": item.owner,
             "typeKeywords": item.type_keywords} for item in surveys
        ]
        return {"ok": True, "user": user, "surveys": state.surveys}

    @app.get("/api/sessions/{session_id}/arcgis")
    def arcgis_state(session_id: str):
        state = store.get(session_id)
        return {"connected": bool(state.arcgis_user), "user": state.arcgis_user, "surveys": state.surveys}

    @app.post("/api/sessions/{session_id}/arcgis/portfolio")
    def arcgis_portfolio(session_id: str, payload: SurveyOptions):
        state = store.get(session_id)
        _assert_mutable(state)
        if state.release_context_sha256 and state.release_context_sha256 != _survey_context(payload):
            _invalidate_release(state)
        csv_path, json_path, frame = scan_survey_portfolio(
            state.arcgis, territory, state.output_dir / "portfolio_survey123",
            capture_target=payload.capture_target, manzana_aplica=payload.manzana_aplica,
            use_js_projection=payload.use_js_projection,
            gps_accuracy_threshold=payload.gps_accuracy_threshold,
            gps_accuracy_block=payload.gps_accuracy_block,
        )
        records = json.loads(frame.to_json(orient="records", force_ascii=False))
        return {"ok": True, "csv": str(csv_path), "json": str(json_path), "records": records}

    @app.post("/api/sessions/{session_id}/arcgis/preflight")
    def arcgis_preflight(session_id: str, payload: SurveyOptions):
        state = store.get(session_id)
        _assert_mutable(state)
        if state.release_context_sha256 and state.release_context_sha256 != _survey_context(payload):
            _invalidate_release(state)
        result = state.arcgis.preflight_standardized_copy(
            payload.survey_id, territory, manzana_aplica=payload.manzana_aplica,
            use_js_projection=payload.use_js_projection,
            gps_accuracy_threshold=payload.gps_accuracy_threshold,
            gps_accuracy_block=payload.gps_accuracy_block, capture_target=payload.capture_target,
        )
        return {
            "ok": result.ok, "sourceId": result.source_id, "sourceTitle": result.source_title,
            "blockers": list(result.patch_report.blockers),
            "unresolvedChoices": len(result.patch_report.unresolved_choices),
            "warnings": result.warnings,
        }

    @app.post("/api/sessions/{session_id}/arcgis/release/prepare")
    def release_prepare(session_id: str, payload: SurveyOptions):
        state = store.get(session_id)
        _assert_mutable(state)
        _invalidate_release(state)
        candidate = state.arcgis.prepare_release_candidate(
            payload.survey_id, territory, state.output_dir / "releases",
            manzana_aplica=payload.manzana_aplica, use_js_projection=payload.use_js_projection,
            gps_accuracy_threshold=payload.gps_accuracy_threshold,
            gps_accuracy_block=payload.gps_accuracy_block, capture_target=payload.capture_target,
            prepared_by=payload.prepared_by or "usuario-web",
        )
        if not candidate.blockers:
            state.release_candidate = candidate.directory
            state.release_id = candidate.release_id
            state.release_context_sha256 = _survey_context(payload)
        return {
            "ok": not candidate.blockers, "status": candidate.status,
            "releaseId": candidate.release_id, "directory": str(candidate.directory),
            "zip": str(candidate.zip_path), "blockers": candidate.blockers,
            "warnings": candidate.warnings,
            "context": {
                "surveyId": payload.survey_id, "captureTarget": payload.capture_target,
                "manzanaAplica": payload.manzana_aplica, "preparedBy": payload.prepared_by,
                "contextSha256": _survey_context(payload),
            },
        }

    @app.post("/api/sessions/{session_id}/arcgis/release/approve")
    def release_approve(session_id: str, payload: ReleaseApprovalPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        candidate_path = _require_release(state, payload.release_id)
        path = approve_release_candidate(
            candidate_path, approver=payload.approver.strip(), note=payload.note.strip()
        )
        return {"ok": True, "approval": str(path), "releaseId": state.release_id}

    @app.post("/api/sessions/{session_id}/arcgis/release/verify")
    def release_verify(session_id: str, payload: ReleaseVerifyPayload | None = None):
        state = store.get(session_id)
        candidate_path = _require_release(state, payload.release_id if payload else None)
        result = verify_release_candidate(candidate_path)
        return {"ok": result["ok"], "failures": result["failures"], "manifest": result["manifest"],
                "releaseId": state.release_id}

    @app.post("/api/sessions/{session_id}/arcgis/release/publish")
    def release_publish(session_id: str, payload: ReleasePublishPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        candidate_path = _require_release(state, payload.release_id)
        verification = verify_release_candidate(candidate_path)
        if not verification["ok"]:
            raise HTTPException(409, "El Release Candidate no supera la verificación de integridad.")
        receipt = state.arcgis.publish_release_candidate(
            candidate_path, new_title=payload.new_title or None, folder=payload.folder or None
        )
        return {
            "ok": True, "itemId": receipt.new_item_id, "title": receipt.title,
            "receipt": str(receipt.receipt_path), "releaseId": state.release_id,
        }

    def review_queue(state: SessionState) -> Path:
        return (state.latest_run_dir or state.output_dir) / "COLA_REVISION_GINF.xlsx"

    @app.get("/api/sessions/{session_id}/reviews")
    def get_reviews(session_id: str):
        state = store.get(session_id)
        queue = review_queue(state)
        if not queue.exists():
            return {"available": False, "records": [], "queue": str(queue), "correctable": list(CORRECTABLE)}
        frame = pd.read_excel(queue, sheet_name="revision").astype(object)
        frame = frame.where(pd.notna(frame), None)
        records = frame.to_dict("records")
        return {
            "available": True, "records": records, "queue": str(queue),
            "correctable": list(CORRECTABLE),
            "pending": sum(str(row.get("decision") or "PENDIENTE").upper() == "PENDIENTE" for row in records),
        }

    @app.put("/api/sessions/{session_id}/reviews")
    def save_reviews(session_id: str, payload: ReviewSavePayload):
        state = store.get(session_id)
        _assert_mutable(state)
        queue = review_queue(state)
        if not queue.exists():
            raise HTTPException(404, "No existe una cola de revisión para esta sesión.")
        revision = pd.read_excel(queue, sheet_name="revision").astype(object)
        instructions = pd.read_excel(queue, sheet_name="instrucciones")
        artifacts = pd.read_excel(queue, sheet_name="artefactos")
        allowed = {"decision", "justificacion_revision", "revisor", *[f"corregir__{x}" for x in CORRECTABLE]}
        keyed = [(_review_key(row), row) for row in payload.records]
        keys = [key for key, _row in keyed]
        if any(not all(key) for key in keys):
            raise HTTPException(400, "Cada decisión debe conservar run_id, archivo, hash de salida e ID de registro.")
        if len(set(keys)) != len(keys):
            raise HTTPException(409, "El envío contiene identidades de revisión duplicadas.")
        by_key = dict(keyed)
        revision_keys = [_review_key(row) for _, row in revision.iterrows()]
        if len(set(revision_keys)) != len(revision_keys):
            raise HTTPException(409, "La cola contiene identidades duplicadas; debe regenerarse antes de decidir.")
        for index, row in revision.iterrows():
            changes = by_key.get(_review_key(row))
            if not changes:
                continue
            for key in allowed:
                if key in changes:
                    revision.at[index, key] = changes[key]
        temporary = queue.with_name(f".{queue.name}.{uuid.uuid4().hex}.tmp.xlsx")
        try:
            with pd.ExcelWriter(temporary, engine="openpyxl") as writer:
                write_safe_excel_sheet(revision, writer, index=False, sheet_name="revision")
                write_safe_excel_sheet(instructions, writer, index=False, sheet_name="instrucciones")
                write_safe_excel_sheet(artifacts, writer, index=False, sheet_name="artefactos")
            temporary.replace(queue)
        finally:
            temporary.unlink(missing_ok=True)
        return {"ok": True, "saved": len(payload.records), "queue": str(queue)}

    @app.post("/api/sessions/{session_id}/reviews/propose")
    def propose_reviews(session_id: str, payload: ReviewProposalPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        packet = prepare_review_packet(
            review_queue(state), state.output_dir / "review",
            proposer=payload.proposer.strip(), note=payload.note.strip(),
        )
        state.review_packet = packet.directory
        return {
            "ok": not packet.blockers, "status": packet.status, "packetId": packet.packet_id,
            "directory": str(packet.directory), "blockers": packet.blockers,
        }

    @app.post("/api/sessions/{session_id}/reviews/approve")
    def approve_reviews(session_id: str, payload: ReviewApprovalPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        if state.review_packet is None:
            raise HTTPException(409, "Primero propón un paquete de revisión.")
        approval = approve_review_packet(
            state.review_packet, approver=payload.approver.strip(), note=payload.note.strip()
        )
        return {"ok": True, "approval": str(approval)}

    @app.post("/api/sessions/{session_id}/reviews/apply")
    def apply_reviews(session_id: str, payload: ReviewApplyPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        if state.review_packet is None:
            raise HTTPException(409, "Primero propón y aprueba un paquete de revisión.")
        result, receipt = apply_review_packet(
            state.review_packet, territory,
            ledger=GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"),
            actor=payload.actor,
        )
        return {
            "ok": True, "applied": result.applied, "approved": result.approved_without_change,
            "discarded": result.discard_proposals, "pending": result.pending,
            "outputs": [str(x) for x in result.outputs], "receipt": str(receipt),
        }

    @app.get("/api/sessions/{session_id}/settings")
    def settings(session_id: str):
        state = store.get(session_id)
        catalog = territory.catalog_summary()
        validation = territory.catalog_validation()
        return {
            "version": APP_VERSION, "outputDir": str(state.output_dir),
            "catalog": catalog, "catalogVersion": territory.catalog_version,
            "catalogFingerprint": territory.catalog_fingerprint, "catalogValid": validation["ok"],
            "policy": str(Path(__file__).resolve().parent / "resources" / "policy_v7.toml"),
            "rules": str(Path(__file__).resolve().parent / "resources" / "custom_rules_v7.toml"),
            "workers": state.workers, "resume": state.resume,
            "requireApprovedRecipe": state.require_approved_recipe,
            "selectedPolicy": state.policy_path, "selectedRules": state.rules_path,
        }

    @app.patch("/api/sessions/{session_id}/settings")
    def update_settings(session_id: str, payload: SettingsPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        for candidate, label in ((payload.policy_path, "política"), (payload.rules_path, "reglas")):
            if candidate and not Path(candidate).expanduser().is_file():
                raise HTTPException(400, f"No existe el archivo de {label}: {candidate}")
        state.workers = payload.workers
        state.resume = payload.resume
        state.require_approved_recipe = payload.require_approved_recipe
        state.policy_path = str(Path(payload.policy_path).expanduser().resolve()) if payload.policy_path else None
        state.rules_path = str(Path(payload.rules_path).expanduser().resolve()) if payload.rules_path else None
        store.save(state)
        return {"ok": True, "workers": state.workers, "resume": state.resume,
                "requireApprovedRecipe": state.require_approved_recipe,
                "selectedPolicy": state.policy_path, "selectedRules": state.rules_path}

    @app.post("/api/sessions/{session_id}/governance/verify")
    def verify_governance(session_id: str):
        state = store.get(session_id)
        result = GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite").verify()
        return {"ok": result.ok, "events": result.events, "firstBadEvent": result.first_bad_event, "reason": result.reason}

    @app.post("/api/sessions/{session_id}/governance/export")
    def export_governance(session_id: str):
        state = store.get(session_id)
        path = GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite").export_jsonl(state.output_dir / "BITACORA_GINF.jsonl")
        return {"ok": True, "path": str(path)}

    @app.post("/api/sessions/{session_id}/governance/report")
    def report_governance(session_id: str):
        state = store.get(session_id)
        if state.latest_run_dir is None:
            raise HTTPException(404, "Aún no existe una ejecución para generar el reporte.")
        path = generate_html_report(state.latest_run_dir)
        return {"ok": True, "path": str(path)}

    return app


app = create_api()
