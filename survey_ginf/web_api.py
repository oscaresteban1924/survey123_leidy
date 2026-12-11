from __future__ import annotations

from dataclasses import dataclass, field
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone
import getpass
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import uuid
import zipfile
from xml.etree.ElementTree import ParseError
from openpyxl.utils.exceptions import InvalidFileException

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from .district_policy import form_dossier_entries, require_archive, require_product
from pydantic import BaseModel, Field, ConfigDict
from starlette.concurrency import run_in_threadpool

from .arcgis_service import Survey123Service, ArcGISUnavailable
from .batch import process_batch, BatchCancelled
from .review_delivery import build_review_delivery
from .publication_guard import list_publications, inspect_publication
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
from .attestation import verify_attestation
from .survey_builder import SurveyDesign, assess as assess_design, build_pilot, _write_json, compatible_design_hashes
from .design_history import load_record, write_record, history
from .design_import import import_xlsform
from .requirement_trace import TEST_CASES
from .project_workflow import register_project_routes
from .project_progress import register_progress_routes
from .workspace_guidance import register_guidance_routes
from .project_extensions import register_extension_routes
from .survey_project import unpack_project, schema as project_schema, dependencies
from .local_adaptation import inspect as inspect_local, adapt as adapt_local


class TextChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sheet: str
    cell: str
    value: str = Field(max_length=2000)


class GuidedRule(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(max_length=100)
    mode: str = Field(default='keep', pattern=r'^(keep|always|answered|equals|greater|less)$')
    parent: str = Field(default='', max_length=100)
    value: str = Field(default='', max_length=250)
    required: bool | None = None
    repeat_count: int | None = Field(default=None, ge=1, le=100)


class AdaptChanges(BaseModel):
    model_config = ConfigDict(extra='forbid')
    changes: list[TextChange] = Field(max_length=10000)
    rules: list[GuidedRule] = Field(default_factory=list, max_length=1000)
    complete_district: bool = False
    prepared_by: str = Field(default='', max_length=120)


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
    cancel_event: threading.Event = field(default_factory=threading.Event)
    progress: dict = field(default_factory=lambda: {"phase": "IDLE", "completed": 0, "total": 0})
    workers: int = 2
    resume: bool = True
    require_approved_recipe: bool = True
    policy_path: str | None = None
    rules_path: str | None = None
    recovery_warnings: list[str] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)

    @property
    def recipe_store(self) -> RecipeStore:
        return RecipeStore(self.output_dir / ".survey_ginf_recipes")


class SessionMetadata(BaseModel):
    model_config = ConfigDict(strict=True)
    file_names: dict[str, str] = Field(default_factory=dict)
    file_info: dict[str, dict] = Field(default_factory=dict)
    workers: int = Field(default=2, ge=1, le=8)
    resume: bool = True
    require_approved_recipe: bool = True
    policy_path: str | None = None
    rules_path: str | None = None
    latest_run_dir: str | None = None
    recovery_warnings: list[str] = Field(default_factory=list)


class SessionStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, SessionState] = {}
        self.lock = threading.RLock()
        self._load_existing()

    def _load_existing(self) -> None:
        for session_root in sorted(self.root.iterdir()) if self.root.exists() else []:
            if session_root.name.startswith(".staging-") or not session_root.is_dir():
                continue
            upload_dir = session_root / "entradas"
            output_dir = session_root / "resultados"
            if not upload_dir.is_dir() or not output_dir.is_dir():
                continue
            state = SessionState(session_root.name, session_root, upload_dir, output_dir)
            meta_path = session_root / ".session.json"
            metadata: dict = {}
            if meta_path.is_file():
                raw = None
                try:
                    raw = meta_path.read_bytes()
                    metadata = SessionMetadata.model_validate(json.loads(raw)).model_dump()
                except (OSError, ValueError, TypeError):
                    metadata = {}
                    state.recovery_warnings.append("Configuración de sesión inválida; se recuperaron valores seguros.")
                    if raw is not None:
                        backup = meta_path.with_name(f".session.invalid.{hashlib.sha256(raw).hexdigest()[:12]}.json")
                        try:
                            if not backup.exists():
                                backup.write_bytes(raw)
                        except OSError:
                            state.recovery_warnings.append("No se pudo copiar la configuración dañada; el original se conserva.")
            state.recovery_warnings.extend(metadata.get("recovery_warnings", []))
            for path in sorted(upload_dir.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED or ".staging-" in str(path):
                    continue
                file_id = path.parent.name
                state.files[file_id] = path
                saved_name = (metadata.get("file_names") or {}).get(file_id)
                if file_id in metadata.get("file_info", {}):
                    saved_source = metadata["file_info"][file_id].get("survey_source")
                    if isinstance(saved_source, dict):
                        state.file_info[file_id] = {"kind": "table", "survey_source": saved_source}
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
            valid_runs = [p for p in run_dirs if self._confirmed_run(p)]
            if valid_runs:
                saved = metadata.get("latest_run_dir")
                state.latest_run_dir = next((p for p in valid_runs if saved and p.resolve() == Path(saved).resolve()),
                                            max(valid_runs, key=lambda p: p.stat().st_mtime))
            if len(valid_runs) != len(run_dirs):
                state.recovery_warnings.append("Se omitieron ejecuciones incompletas o con entrega no verificable.")
            state.workers = max(1, min(8, int(metadata.get("workers", 2))))
            state.resume = bool(metadata.get("resume", True))
            state.require_approved_recipe = bool(metadata.get("require_approved_recipe", True))
            state.policy_path = metadata.get("policy_path")
            state.rules_path = metadata.get("rules_path")
            self.sessions[state.id] = state

    @staticmethod
    def _confirmed_run(directory: Path) -> bool:
        try:
            manifest_path = directory / "MANIFIESTO_LOTE_GINF.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            delivery = directory / "ENTREGA_FINAL_GINF"
            check = verify_attestation(delivery / "ATTESTATION_GINF.json")
            if not check["ok"] or check["run_id"] != manifest["run_id"]:
                return False
            if not (delivery / "INDICE_ENTREGA_GINF.json").is_file():
                return False
            ledger = Path(manifest["ledger"]).resolve()
            with closing(sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True)) as con:
                run = con.execute("SELECT status,manifest_sha256 FROM runs WHERE run_id=?",
                                  (manifest["run_id"],)).fetchone()
            return bool(run and run[0] in {"COMPLETED", "COMPLETED_WITH_BLOCKERS"}
                        and run[1] == file_sha256(manifest_path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error):
            return False

    def save(self, state: SessionState) -> None:
        payload = {
            "id": state.id, "file_names": state.file_names, "file_info": state.file_info,
            "latest_run_dir": str(state.latest_run_dir) if state.latest_run_dir else None,
            "workers": state.workers, "resume": state.resume,
            "require_approved_recipe": state.require_approved_recipe,
            "policy_path": state.policy_path, "rules_path": state.rules_path,
            "recovery_warnings": state.recovery_warnings,
        }
        target = state.root / ".session.json"
        temporary = state.root / f".session.{uuid.uuid4().hex}.tmp"
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(target)

    def create(self) -> SessionState:
        return self.restore({}, {})

    def restore(self, payload, metadata) -> SessionState:
        import shutil
        import os
        with self.lock:
            if len(self.sessions) >= 100:
                raise HTTPException(429, 'Se alcanzó el límite de 100 sesiones. Archive los proyectos antes de continuar.')
            session_id = uuid.uuid4().hex
            staging = self.root / ('.staging-' + session_id)
            target = self.root / session_id
            try:
                staging.mkdir()
                for name, content in payload.items():
                    from .path_security import confined
                    path = confined(staging, staging / name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
                    stamp = metadata[name].get('mtime')
                    if stamp is not None:
                        os.utime(path, (stamp, stamp))
                from .project_workflow import resolve
                from .event_repository import read_events
                for directory in (staging / 'version_work').glob('*'):
                    version = resolve(staging, directory.name)
                    _, warnings = read_events(staging, directory.name, version['sha256'])
                    if warnings:
                        raise ValueError('El respaldo contiene registros inválidos.')
                state = SessionState(session_id, staging, staging / 'entradas', staging / 'resultados')
                state.upload_dir.mkdir()
                state.output_dir.mkdir()
                self.save(state)
                staging.rename(target)
                state.root = target
                state.upload_dir = target / 'entradas'
                state.output_dir = target / 'resultados'
                self.sessions[session_id] = state
                return state
            except Exception:
                # Only this operation's private staging directory is removed.
                if staging.exists() and staging.parent == self.root:
                    shutil.rmtree(staging)
                raise

    def latest(self) -> SessionState | None:
        with self.lock:
            states = list(self.sessions.values())
        return max(states, key=lambda item: item.root.stat().st_mtime) if states else None

    def get(self, session_id: str) -> SessionState:
        with self.lock:
            state = self.sessions.get(session_id)
        if state is None:
            raise HTTPException(404, "La sesión ya no existe. Cree una nueva.")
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
    capture_target: str = Field(default="HYBRID", pattern=r'^(HYBRID|MOBILE|WEB)$')
    manzana_aplica: bool = False
    use_js_projection: bool = True
    gps_accuracy_threshold: float | None = Field(default=None, gt=0, allow_inf_nan=False)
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
    model_config = ConfigDict(extra="forbid")
    packet_id: str
    manifest_sha256: str
    approver: str
    note: str


class ReviewApplyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    packet_id: str
    manifest_sha256: str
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
            raise HTTPException(409, "La ejecución está activa. Espere a que termine antes de modificar la sesión.")


def _survey_context(payload: SurveyOptions) -> str:
    raw = json.dumps(payload.model_dump(exclude={"prepared_by"}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _invalidate_release(state: SessionState) -> None:
    state.release_candidate = None
    state.release_id = None
    state.release_context_sha256 = None


def _require_release(state: SessionState, release_id: str | None) -> Path:
    if state.release_candidate is None or state.release_id is None:
        raise HTTPException(409, "Primero prepare un Release Candidate válido.")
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


def create_api(data_root: str | Path | None = None, *, access_token: str | None = None) -> FastAPI:
    root = Path(data_root) if data_root else Path.cwd() / "resultados_web"
    store = SessionStore(root)
    territory = TerritoryResolver()
    app = FastAPI(title="Survey GINF Web", version=APP_VERSION)
    import secrets
    from .local_security import LocalAccess
    app.state.access_token = access_token or secrets.token_urlsafe(32)
    app.add_middleware(LocalAccess, token=app.state.access_token, root=root)
    app.state.session_store = store
    register_project_routes(app, store)
    register_progress_routes(app, store)
    register_guidance_routes(app, store)
    register_extension_routes(app, store)
    from .metadata_api import register_metadata_routes
    register_metadata_routes(app, store, _validate_xlsx_archive)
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
        same_origin = str(request.base_url).rstrip("/")
        if origin and origin not in {
            same_origin,
            "http://localhost:5173", "http://127.0.0.1:5173",
            "http://localhost:8765", "http://127.0.0.1:8765",
        }:
            return JSONResponse(status_code=403, content={"detail": "Origen no autorizado."})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; media-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(Exception)
    async def application_error(_request, exc: Exception):
        incident_id = uuid.uuid4().hex
        import logging
        logging.getLogger(__name__).error('Internal incident %s (%s)', incident_id, type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"detail": "Ocurrió un error interno. La operación no se confirmó.", "incidentId": incident_id},
        )

    @app.exception_handler(ArcGISUnavailable)
    async def arcgis_not_installed(_request, _exc):
        return JSONResponse(status_code=503, content={
            "detail": "Este equipo todavía no tiene disponible la conexión de ArcGIS. "
                      "Instala o habilita ArcGIS API for Python en el entorno de la aplicación y vuelve a conectar."
        })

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
                        "ordinatePolicy": "La salida utiliza X/Y; M/Z se preservan únicamente en la fuente original.",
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

    @app.get("/api/sessions/{session_id}/designer")
    def get_design(session_id: str):
        state = store.get(session_id)
        with state.lock:
            saved, recovery_warnings = load_record(state.root)
            design_hashes = compatible_design_hashes(SurveyDesign.model_validate(saved['design']))
            receipts = sorted((state.root / 'survey_pilots').glob('*/receipt.json'), key=lambda p: p.stat().st_mtime, reverse=True)
            saved['bundle'] = None
            saved['warnings'] = recovery_warnings
            for receipt_path in receipts:
                try:
                    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
                    if (not isinstance(receipt, dict) or receipt.get('id') != receipt_path.parent.name
                            or not isinstance(receipt.get('assessment'), dict)
                            or not re.fullmatch(r'[a-f0-9]{32}', str(receipt.get('id', '')))
                            or not re.fullmatch(r'[a-f0-9]{64}', str(receipt.get('sha256', '')))
                            or not re.fullmatch(r'[a-f0-9]{64}', str(receipt['assessment'].get('design_sha256', '')))
                            or not isinstance(receipt['assessment'].get('checks'), list)
                            or any(not isinstance(check, dict)
                                   or not all(isinstance(check.get(k), str) for k in ('code', 'title', 'action'))
                                   or check.get('status') not in ('PASS', 'BLOCK', 'PENDING')
                                   or type(check.get('step')) is not int or not 0 <= check['step'] <= 3
                                   for check in receipt['assessment'].get('checks', []))):
                        raise ValueError('Recibo incompleto')
                    if receipt['assessment']['design_sha256'] in design_hashes and saved['bundle'] is None:
                        saved['bundle'] = receipt
                except (OSError, ValueError, TypeError):
                    saved['warnings'].append('Se omitió un recibo de piloto dañado. Su borrador se conserva; puede generar otro paquete.')
            return saved

    @app.put("/api/sessions/{session_id}/designer")
    def save_design(session_id: str, design: SurveyDesign, revision: int = 0):
        state = store.get(session_id)
        with state.lock:
            current, warnings = load_record(state.root)
            if revision != current['revision']:
                raise HTTPException(409, 'El borrador cambió o fue recuperado. Recargue el borrador antes de guardar; sus cambios no se han sobrescrito.')
            if current['revision'] > 0:
                write_record(state.root, current)
            saved = write_record(state.root, {'revision': revision + 1, 'design': design.model_dump()})
            return saved | {'warnings': warnings}

    @app.get("/api/sessions/{session_id}/designer/history")
    def design_versions(session_id: str):
        state = store.get(session_id)
        with state.lock:
            return history(state.root)

    @app.get("/api/sessions/{session_id}/designer/library")
    def design_library(session_id: str):
        state = store.get(session_id)
        records, warnings = [], []
        with state.lock:
            for path in (state.root / 'survey_library').glob('*.json'):
                try:
                    record = json.loads(path.read_text(encoding='utf-8'))
                    record['design'] = SurveyDesign.model_validate(record['design']).model_dump()
                    if record['id'] != path.stem:
                        raise ValueError('Identificador inválido')
                    records.append(record)
                except (ValueError, KeyError, TypeError, OSError):
                    warnings.append('Un diseño de la biblioteca está dañado y se conservó para revisión técnica.')
        return {'items': records, 'warnings': warnings}

    @app.post("/api/sessions/{session_id}/designer/library")
    def add_library_design(session_id: str, design: SurveyDesign):
        state = store.get(session_id)
        with state.lock:
            directory = state.root / 'survey_library'
            directory.mkdir(exist_ok=True)
            if len(list(directory.glob('*.json'))) >= 200:
                raise HTTPException(409, 'La biblioteca alcanzó 200 diseños. Conserve copias externas antes de crear otra sesión.')
            record = {'id': uuid.uuid4().hex, 'design': design.model_dump(), 'created_at': datetime.now(timezone.utc).isoformat()}
            _write_json(directory / (record['id'] + '.json'), record)
            return record

    @app.post("/api/sessions/{session_id}/designer/import-xlsform")
    async def import_design_file(session_id: str, file: UploadFile = File(...)):
        state = store.get(session_id)
        data = await file.read(5 * 1024 * 1024 + 1)
        await file.close()
        if not data or len(data) > 5 * 1024 * 1024:
            raise HTTPException(413, 'El XLSForm debe ocupar entre 1 byte y 5 MB.')
        try:
            design = await run_in_threadpool(import_xlsform, data)
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, ParseError, InvalidFileException) as exc:
            raise HTTPException(422, str(exc)) from exc
        with state.lock:
            record = add_library_design(session_id, design)
            (state.root / 'survey_library' / (record['id'] + '.xlsx')).write_bytes(data)
        return record

    @app.post("/api/sessions/{session_id}/adaptations")
    async def upload_adaptation(session_id: str, file: UploadFile = File(...)):
        state = store.get(session_id)
        uploaded = await file.read(25 * 1024 * 1024 + 1)
        await file.close()
        if not uploaded or len(uploaded) > 25 * 1024 * 1024:
            raise HTTPException(413, 'Seleccione un XLSForm o proyecto ZIP de hasta 25 MB.')
        return await run_in_threadpool(register_adaptation, state, uploaded)

    def register_adaptation(state, uploaded):
        try:
            data, assets, filename = unpack_project(uploaded)
            report = inspect_local(data)
            tables = project_schema(data)
            report.update(title=(tables.get('settings', {}).get('rows') or [{}])[0].get('form_title') or filename, dependencies=dependencies(data, assets), questions=tables['survey']['rows'],
                          choices=tables.get('choices', {}).get('rows', []), filename=filename,
                          input_sha256=hashlib.sha256(uploaded).hexdigest())
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, ParseError, InvalidFileException) as exc:
            raise HTTPException(422, str(exc)) from exc
        identifier = uuid.uuid4().hex
        directory = state.root / 'adaptations' / identifier
        directory.mkdir(parents=True)
        (directory / 'original.xlsx').write_bytes(data)
        (directory / 'project.bin').write_bytes(uploaded)
        _write_json(directory / 'inspection.json', report)
        return {'id': identifier, **report}

    @app.post("/api/sessions/{session_id}/adaptations/{adaptation_id}")
    def create_adaptation(session_id: str, adaptation_id: str, payload: AdaptChanges):
        state = store.get(session_id)
        if not re.fullmatch(r'[a-f0-9]{32}', adaptation_id):
            raise HTTPException(404, 'Formulario no encontrado.')
        directory = state.root / 'adaptations' / adaptation_id
        with state.lock:
            if not (directory / 'original.xlsx').is_file():
                raise HTTPException(404, 'Formulario no encontrado.')
            data = (directory / 'original.xlsx').read_bytes()
            inspected = json.loads((directory / 'inspection.json').read_text(encoding='utf-8'))
            if hashlib.sha256(data).hexdigest() != inspected['sha256']:
                raise HTTPException(409, 'El original cambió. Vuelva a cargarlo para revisar los cambios.')
            try:
                assets = {}
                if (directory / 'project.bin').exists():
                    uploaded = (directory / 'project.bin').read_bytes()
                    if hashlib.sha256(uploaded).hexdigest() != inspected.get('input_sha256'):
                        raise ValueError('Los archivos de apoyo cambiaron. Vuelva a importar el proyecto.')
                    _, assets, _ = unpack_project(uploaded)
                output, report = adapt_local(data, [c.model_dump() for c in payload.changes], [r.model_dump() for r in payload.rules])
                if payload.complete_district:
                    from .district_template import complete_missing
                    output, additions = complete_missing(output)
                    report['district_additions'] = additions
                report['dependencies'] = dependencies(output, assets)
            except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, ParseError) as exc:
                raise HTTPException(422, str(exc)) from exc
            version = uuid.uuid4().hex
            report['id'] = version
            report['prepared_by'] = payload.prepared_by.strip()
            report['project_id'] = inspected.get('project_id', 'adapt_' + adaptation_id)
            report['parent_version'] = inspected.get('parent_version', '')
            report['created_at'] = datetime.now(timezone.utc).isoformat()
            report['title'] = inspected.get('title') or inspected.get('filename', 'Formulario adaptado')
            report['pending'] = ['Pruebe el formulario en Survey123 y registre las respuestas de esta versión.', 'Solicite revisión de otra persona; la copia no acredita cumplimiento institucional.']
            if report['dependencies']['missing']:
                report['pending'].append('Faltan archivos: ' + ', '.join(report['dependencies']['missing']))
            report['pending'].extend(report['dependencies']['unresolved'])
            report['pending'].extend(report.get('district_additions', {}).get('pending', []))
            report['output_sha256'] = hashlib.sha256(output).hexdigest()
            archive = directory / (version + '.zip')
            dossier = form_dossier_entries(output, report['title'], version)
            report['district'] = json.loads(dossier['EXPEDIENTE_DISTRITAL/CONTROL_DISTRITAL.json'])
            with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
                bundle.writestr('original.xlsx', data)
                bundle.writestr('adaptado.xlsx', output)
                for name, content in assets.items():
                    if name.startswith('EXPEDIENTE_DISTRITAL/'):
                        name = 'EVIDENCIA_ANTERIOR/' + version + '/' + name
                    bundle.writestr(name, content)
                bundle.writestr('cambios.json', json.dumps(report, ensure_ascii=False, indent=2))
                bundle.writestr('LEEME.txt', 'Abra adaptado.xlsx y conserve las carpetas de apoyo incluidas. Copia para prueba; no acredita cumplimiento institucional.\n' + '\n'.join(report['pending']))
                for name, content in dossier.items():
                    bundle.writestr(name, content)
            _write_json(directory / (version + '.json'), {'sha256': file_sha256(archive), 'report': report})
            return report

    @app.get("/api/sessions/{session_id}/adaptations/{adaptation_id}/{version}/download")
    def download_adaptation(session_id: str, adaptation_id: str, version: str):
        if not all(re.fullmatch(r'[a-f0-9]{32}', value) for value in (adaptation_id, version)):
            raise HTTPException(404, 'Copia no encontrada.')
        directory = store.get(session_id).root / 'adaptations' / adaptation_id
        archive = directory / (version + '.zip')
        try:
            receipt = json.loads((directory / (version + '.json')).read_text(encoding='utf-8'))
            if file_sha256(archive) != receipt['sha256']:
                raise ValueError('Integridad inválida')
            with zipfile.ZipFile(archive) as bundle:
                require_archive(bundle)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            raise HTTPException(409, 'La copia no existe o está dañada. Genere una nueva.')
        return FileResponse(archive, filename='formulario_adaptado.zip', media_type='application/zip')

    @app.post("/api/sessions/{session_id}/designer/check")
    def check_design(session_id: str, design: SurveyDesign):
        store.get(session_id)
        return assess_design(design)

    @app.post("/api/sessions/{session_id}/designer/build")
    def prepare_design(session_id: str, design: SurveyDesign):
        state = store.get(session_id)
        with state.lock:
            try:
                return build_pilot(design, state.root / 'survey_pilots')
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc

    @app.post("/api/sessions/{session_id}/connect-template")
    def prepare_connect_template(session_id: str, project: SurveyDesign):
        from .connect_template import build_template
        state = store.get(session_id)
        with state.lock:
            try:
                result = build_template(project, state.root / 'survey_pilots')
                _write_json(state.root / 'survey_pilots' / result['id'] / 'connect-template.json', {'id': result['id']})
                return result
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc

    @app.post("/api/sessions/{session_id}/connect-template/{bundle_id}/open")
    def open_connect_template(session_id: str, bundle_id: str):
        from .connect_template import launch_connect
        # Validate the package and session ownership before launching anything.
        download_design(session_id, bundle_id)
        directory = store.get(session_id).root / 'survey_pilots' / bundle_id
        if not (directory / 'connect-template.json').is_file():
            raise HTTPException(404, 'Preforma no encontrada.')
        # Unpack the verified archive into a fresh editable directory; never open
        # mutable loose originals as if they still matched their receipt.
        destination = directory / ('editar_' + uuid.uuid4().hex[:12])
        destination.mkdir()
        with zipfile.ZipFile(directory / 'piloto.zip') as archive:
            for name in archive.namelist():
                relative = Path(name)
                if relative.is_absolute() or '..' in relative.parts or ':' in name or '\\' in name:
                    raise HTTPException(409, 'Ruta no válida en la preforma.')
            archive.extractall(destination)
        opened = launch_connect()
        _open_path(destination)
        return {'connect_opened': opened, 'path': str(destination), 'workbook': str(destination / 'encuesta.xlsx')}

    @app.get("/api/sessions/{session_id}/designer/{bundle_id}/download")
    def download_design(session_id: str, bundle_id: str):
        state = store.get(session_id)
        if not re.fullmatch(r'[a-f0-9]{32}', bundle_id):
            raise HTTPException(404, 'Paquete no encontrado.')
        directory = state.root / 'survey_pilots' / bundle_id
        archive = directory / 'piloto.zip'
        if not archive.is_file():
            raise HTTPException(404, 'Paquete no encontrado.')
        try:
            receipt = json.loads((directory / 'receipt.json').read_text(encoding='utf-8'))
            if not isinstance(receipt, dict) or not isinstance(receipt.get('assessment'), dict) or not re.fullmatch(r'[a-f0-9]{64}', str(receipt['assessment'].get('design_sha256', ''))):
                raise ValueError('Recibo incompleto')
            if hashlib.sha256(archive.read_bytes()).hexdigest() != receipt['sha256']:
                raise ValueError('Paquete distinto del generado')
            with zipfile.ZipFile(archive) as bundle:
                require_archive(bundle)
                manifest = json.loads(bundle.read('manifest.json'))
                if set(bundle.namelist()) != set(manifest) | {'manifest.json'}:
                    raise ValueError('Archivos inesperados')
                if any(hashlib.sha256(bundle.read(name)).hexdigest() != digest for name, digest in manifest.items()):
                    raise ValueError('Contenido modificado')
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            raise HTTPException(409, 'El paquete fue modificado o está dañado; genera uno nuevo.') from exc
        return FileResponse(archive, filename='encuesta_piloto.zip', media_type='application/zip')

    @app.get("/api/sessions/{session_id}/designer/{bundle_id}/evidence")
    def list_design_evidence(session_id: str, bundle_id: str):
        download_design(session_id, bundle_id)
        state = store.get(session_id)
        records = []
        receipt = json.loads((state.root / 'survey_pilots' / bundle_id / 'receipt.json').read_text(encoding='utf-8'))
        with state.lock:
            for path in (state.root / 'survey_pilots' / bundle_id / 'evidence').glob('*/record.json'):
                try:
                    record = json.loads(path.read_text(encoding='utf-8'))
                    if not isinstance(record, dict) or any(not isinstance(record.get(key), str) for key in ('id', 'reviewer', 'device', 'observations', 'outcome', 'filename', 'created_at', 'sha256')):
                        raise ValueError('Evidencia incompleta')
                    evidence = path.parent / 'attachment'
                    record['integrity_ok'] = (record.get('id') == path.parent.name
                        and record.get('bundle_id') == bundle_id and record.get('bundle_sha256') == receipt['sha256']
                        and record.get('design_sha256') == receipt['assessment']['design_sha256']
                        and evidence.is_file() and file_sha256(evidence) == record['sha256'])
                    records.append(record)
                except (ValueError, KeyError, OSError, TypeError):
                    records.append({'integrity_ok': False, 'observations': 'Registro dañado; requiere revisión técnica.'})
        return {'bundle_id': bundle_id, 'production_ready': False, 'records': records, 'test_cases': TEST_CASES}

    @app.post("/api/sessions/{session_id}/designer/{bundle_id}/evidence")
    async def add_design_evidence(session_id: str, bundle_id: str, reviewer: str, device: str,
                                  observations: str, outcome: str, file: UploadFile = File(...), case_id: str = "general"):
        download_design(session_id, bundle_id)
        if case_id not in {'general', *(case['id'] for case in TEST_CASES)}:
            raise HTTPException(422, 'Seleccione un caso de prueba válido.')
        if outcome not in ('observations', 'tested', 'changes_required') or any(not v.strip() or len(v) > 2000 for v in (reviewer, device, observations)):
            raise HTTPException(422, 'Complete responsable, dispositivo o entorno, resultado y observaciones.')
        data = await file.read(10 * 1024 * 1024 + 1)
        await file.close()
        if not data or len(data) > 10 * 1024 * 1024:
            raise HTTPException(413, 'Adjunte una evidencia no vacía de hasta 10 MB.')
        state = store.get(session_id)
        with state.lock:
            # Recheck integrity after reading the upload, before linking evidence.
            download_design(session_id, bundle_id)
            root = state.root / 'survey_pilots' / bundle_id
            receipt = json.loads((root / 'receipt.json').read_text(encoding='utf-8'))
            if len(list((root / 'evidence').glob('*/record.json'))) >= 200:
                raise HTTPException(409, 'Este expediente alcanzó 200 evidencias.')
            directory = root / 'evidence' / uuid.uuid4().hex
            directory.mkdir(parents=True)
            (directory / 'attachment').write_bytes(data)
            record = {'id': directory.name, 'bundle_id': bundle_id, 'bundle_sha256': receipt['sha256'],
                      'design_sha256': receipt['assessment']['design_sha256'],
                      'reviewer': reviewer.strip(), 'device': device.strip(), 'observations': observations.strip(),
                      'outcome': outcome, 'case_id': case_id, 'filename': (file.filename or 'evidencia')[:250],
                      'sha256': hashlib.sha256(data).hexdigest(), 'created_at': datetime.now(timezone.utc).isoformat(),
                      'verification': 'REGISTERED_NOT_INDEPENDENTLY_VERIFIED'}
            _write_json(directory / 'record.json', record)
            return record

    @app.get("/api/sessions/{session_id}/designer/{bundle_id}/evidence/{evidence_id}")
    def download_design_evidence(session_id: str, bundle_id: str, evidence_id: str):
        if not re.fullmatch(r'[a-f0-9]{32}', evidence_id):
            raise HTTPException(404, 'Evidencia no encontrada.')
        dossier = list_design_evidence(session_id, bundle_id)
        record = next((r for r in dossier['records'] if r.get('id') == evidence_id and r.get('integrity_ok')), None)
        if not record:
            raise HTTPException(409, 'Evidencia inexistente o dañada.')
        path = store.get(session_id).root / 'survey_pilots' / bundle_id / 'evidence' / evidence_id / 'attachment'
        suffix = Path(record.get('filename', '')).suffix.lower()
        if suffix not in {'.csv', '.xlsx', '.json', '.txt', '.pdf', '.png', '.jpg', '.jpeg', '.zip'}:
            suffix = '.bin'
        return FileResponse(path, filename='evidencia' + suffix, media_type='application/octet-stream')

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
            "recoveryWarnings": state.recovery_warnings,
            "union": json.loads((state.root/'union_evidence'/'CONCILIACION_UNIFICACION.json').read_text(encoding='utf-8')) if (state.root/'union_evidence'/'CONCILIACION_UNIFICACION.json').is_file() else None,
        }

    from .table_union_api import register_union_routes
    register_union_routes(app, store, _assert_mutable, get_session)

    @app.post("/api/sessions/{session_id}/files")
    async def upload_files(session_id: str, files: list[UploadFile] = File(...)):
        state = store.get(session_id)
        _assert_mutable(state)
        if not files:
            raise HTTPException(400, "Seleccione al menos un archivo.")
        if len(state.files) + len(files) > MAX_FILES_PER_SESSION:
            raise HTTPException(413, f"La sesión admite máximo {MAX_FILES_PER_SESSION} archivos.")
        incoming_meta = [(_safe_name(item.filename or "archivo"), item) for item in files]
        for name, _incoming in incoming_meta:
            if Path(name).suffix.lower() not in SUPPORTED:
                raise HTTPException(400, f"{name}: utilice Excel, CSV o un paquete Shapefile ZIP.")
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

    from .survey_import_api import register_survey_import_routes
    register_survey_import_routes(app, store, upload_files, _assert_mutable)

    @app.delete("/api/sessions/{session_id}/files/{file_id}")
    def delete_file(session_id: str, file_id: str):
        state = store.get(session_id)
        with state.lock:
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

    @app.get("/api/sessions/{session_id}/source-review")
    def source_review(session_id: str):
        from .source_review import review_sources
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            return review_sources(dict(state.files), dict(state.file_names), dict(state.file_info))

    @app.post("/api/sessions/{session_id}/analyze")
    def analyze(session_id: str):
        state = store.get(session_id)
        _assert_mutable(state)
        if not state.files:
            raise HTTPException(400, "Agregue al menos un archivo.")
        invalid = [
            state.file_names.get(file_id, path.name)
            for file_id, path in state.files.items()
            if state.file_info.get(file_id, {}).get("validation_status") == "ERROR"
        ]
        if invalid:
            raise HTTPException(400, "Quite o reemplace los archivos inválidos antes de analizar: " + ", ".join(invalid))
        grouped: dict[str, dict] = {}
        for file_id, path in state.files.items():
            frame = read_table(path)
            detection = detect_mapping(frame)
            if (state.root/'union_evidence').exists():
                detection.recipe.lon_source='u_longitud'
                detection.recipe.lat_source='u_latitud'
                detection.recipe.x_source=None
                detection.recipe.y_source=None
                detection.recipe.coordinate_authority='WGS84'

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
            # La receta agrupa columnas; cada libro resuelve su propia hoja AUTO.
            sheet_name="AUTO",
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
            raise HTTPException(409, "Confirme las correspondencias de todas las estructuras.")
        if (state.root/'union_evidence').exists():
            from .table_union import verify_evidence
            if len(state.files)!=1:
                raise HTTPException(409,'La sesión de tabla unificada debe contener una sola fuente. Regrese a las fuentes originales para cambiar la selección.')
            try:
                verify_evidence(state.root/'union_evidence',next(iter(state.files.values())))
            except (OSError,ValueError,KeyError) as exc:
                raise HTTPException(409,'La evidencia de unificación cambió. Vuelva a crear la tabla desde sus fuentes.') from exc
        report_dir = state.output_dir / "comprobaciones"
        csv_path, json_path, _ = write_preflight_report(
            list(state.files.values()), report_dir, territory, recipes=state.recipe_store,
            require_approved_recipe=state.require_approved_recipe,
        )
        report = json.loads(json_path.read_text(encoding="utf-8"))
        results = report["resultados"]
        display_names = {path.name: state.file_names.get(identifier, path.name) for identifier, path in state.files.items()}
        for item in results:
            item['display_name'] = display_names.get(item['archivo'], item['archivo'])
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
            state.cancel_event.clear()
            state.progress = {"phase": "PROCESSING", "completed": 0, "total": len(state.files)}
        run_id = str(uuid.uuid4())
        run_dir = state.output_dir / "ejecuciones" / run_id
        if not PIPELINE_SEMAPHORE.acquire(blocking=False):
            with state.lock:
                state.running = False
            raise HTTPException(429, "Ya hay dos procesos institucionales activos. Espere a que uno termine.")
        try:
            def progress(value):
                with state.lock:
                    state.progress = value
            contains_shapefile = any(path.suffix.lower() == ".zip" for path in state.files.values())
            _, _, manifest = process_batch(
                list(state.files.values()), run_dir, territory,
                recipes=state.recipe_store, require_approved_recipe=state.require_approved_recipe,
                workers=1 if contains_shapefile else min(state.workers, max(1, len(state.files))), resume=state.resume,
                policy=load_policy(state.policy_path), rulepack=load_rulepack(state.rules_path),
                ledger=GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"),
                run_id=run_id,
                cancel_event=state.cancel_event, progress=progress,
                union_evidence=state.root/'union_evidence' if (state.root/'union_evidence').exists() else None,
            )
            state.latest_run_dir = run_dir
            store.save(state)
        except BatchCancelled:
            return {"ok": False, "cancelled": True, "runId": run_id,
                    "message": "Cancelado entre archivos; la entrega anterior permanece vigente."}
        except Exception:
            state.progress = {**state.progress, "phase": "FAILED"}
            raise
        finally:
            with state.lock:
                state.running = False
            PIPELINE_SEMAPHORE.release()
        records = json.loads(manifest.to_json(orient="records", force_ascii=False))
        processed = sum(1 for row in records if row.get("estado_lote") in {"PROCESADO", "REUTILIZADO_CACHE"})
        blocked = sum(1 for row in records if row.get("estado_lote") == "BLOQUEADO/ERROR")
        return {
            "ok": blocked == 0, "processed": processed, "blocked": blocked,
            "union": (state.root/"union_evidence").exists(),
            "rows": int(manifest["registros"].sum()) if not manifest.empty else 0,
            "outputDir": str(run_dir), "manifest": records, "runId": run_id,
            "definitiveOutput": str(run_dir / "ENTREGA_FINAL_GINF"),
            "deliveryIndex": str(run_dir / "ENTREGA_FINAL_GINF" / "INDICE_ENTREGA_GINF.json"),
            "districtDelivery": {"status": "PENDIENTE_REVISION_DISTRITAL",
                                 "baseUrl": f"/api/sessions/{session_id}/district-delivery"} if blocked == 0 and processed > 0 else None,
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

    @app.get("/api/sessions/{session_id}/district-delivery/{artifact}")
    def download_district_artifact(session_id: str, artifact: str):
        allowed = {
            "union-reconciliation": ("EVIDENCIA/UNIFICACION/CONCILIACION_UNIFICACION.json", "application/json"),
            "geopackage": ("DATOS_SIG/entrega_revision.gpkg", "application/geopackage+sqlite3"),
            "quality": ("EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json", "application/json"),
            "dictionary": ("EXPEDIENTE_DISTRITAL/DICCIONARIO_FO_GINF_041.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "dictionary-review": ("EXPEDIENTE_DISTRITAL/VALIDACION_DICCIONARIO.json", "application/json"),
        }
        state = store.get(session_id)
        if artifact=='unified-table' and state.latest_run_dir is not None and (state.root/'union_evidence').exists():
            books=list((state.latest_run_dir/'ENTREGA_FINAL_GINF'/'TABLAS_XLSX').glob('*.xlsx'))
            if len(books)==1:
                allowed[artifact]=('TABLAS_XLSX/'+books[0].name,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        if artifact not in allowed or state.latest_run_dir is None:
            raise HTTPException(404, "Documento de entrega no disponible.")
        delivery = (state.latest_run_dir / "ENTREGA_FINAL_GINF").resolve()
        relative, media_type = allowed[artifact]
        path = (delivery / relative).resolve()
        if delivery not in path.parents or not path.is_file():
            raise HTTPException(404, "Documento de entrega no disponible.")
        if not verify_attestation(delivery / "ATTESTATION_GINF.json")["ok"]:
            raise HTTPException(409, "La integridad de la entrega cambió. Genere nuevamente los archivos antes de descargarlos.")
        try:
            require_product(delivery)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return FileResponse(path, media_type=media_type, filename=path.name)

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
        try:
            require_product(delivery)
            if not verify_attestation(delivery / "ATTESTATION_GINF.json")["ok"]:
                raise ValueError("La entrega cambió. Genere nuevamente los archivos.")
        except (OSError, ValueError, KeyError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return FileResponse(archive, media_type="application/zip", filename=archive.name)

    @app.post("/api/sessions/{session_id}/arcgis/connect")
    def arcgis_connect(session_id: str, payload: ArcGISConnectPayload):
        state = store.get(session_id)
        _assert_mutable(state)
        _invalidate_release(state)
        state.arcgis_user = None
        state.surveys = []
        stage = "authentication"
        try:
            user = state.arcgis.connect(
                payload.portal or "https://www.arcgis.com", username=payload.username or None,
                password=payload.password or None, profile=payload.profile or None,
                save_profile=payload.save_profile,
            )
            stage = "list_surveys"
            surveys = state.arcgis.list_surveys()
        except ArcGISUnavailable:
            raise
        except Exception as exc:
            from .connection_diagnostics import record_connection_failure
            incident, detail = record_connection_failure(root / "diagnosticos", stage, exc)
            state.arcgis.gis = None
            state.arcgis.manager = None
            raise HTTPException(502, f"{detail} Referencia: {incident}.") from None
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

    @app.post("/api/sessions/{session_id}/arcgis/forms/{survey_id}/adapt")
    def import_arcgis_adaptation(session_id: str, survey_id: str):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            if not state.arcgis_user:
                raise HTTPException(409, 'Conecte su cuenta de ArcGIS para abrir el formulario.')
            if not re.fullmatch(r'[a-f0-9]{32}', survey_id) or not any(item['id'] == survey_id for item in state.surveys):
                raise HTTPException(404, 'Seleccione un formulario disponible en la cuenta conectada.')
            try:
                uploaded = state.arcgis.download_editable_project(survey_id)
            except Exception as exc:
                from .connection_diagnostics import record_connection_failure
                incident, _ = record_connection_failure(root / 'diagnosticos', 'download_adaptation', exc)
                raise HTTPException(502, f'No se pudo descargar el formulario. Compruebe la conexión y los permisos. Referencia: {incident}.') from None
            record = register_adaptation(state, uploaded)
            record['arcgis_source'] = {'id': survey_id, 'title': next(item.get('title', '') for item in state.surveys if item['id'] == survey_id), 'imported_at': datetime.now(timezone.utc).isoformat()}
            _write_json(state.root / 'adaptations' / record['id'] / 'inspection.json', {key: value for key, value in record.items() if key != 'id'})
            return {'ok': True, 'adaptationId': record['id']}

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
            strict_prospective=True,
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

    @app.get("/api/sessions/{session_id}/arcgis/release/{release_id}/form")
    def download_prepared_form(session_id: str, release_id: str):
        state = store.get(session_id)
        with state.lock:
            candidate = _require_release(state, release_id)
            if not verify_release_candidate(candidate)["ok"]:
                raise HTTPException(409, "El formulario preparado cambió. Prepara y revise la copia nuevamente.")
            from .release import _write_deterministic_zip
            archive = candidate.parent / (candidate.name + '.zip')
            _write_deterministic_zip(candidate, archive)
            return FileResponse(archive, filename="formulario_y_expediente.zip", media_type="application/zip")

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

    def require_current_packet(state: SessionState, payload) -> None:
        root = state.review_packet
        if root is None:
            raise HTTPException(409, "Proponga y apruebe de nuevo las decisiones vigentes.")
        try:
            manifest_bytes = (root / "REVIEW_MANIFEST.json").read_bytes()
            manifest = json.loads(manifest_bytes)
            valid = (manifest["packet_id"] == payload.packet_id
                     and hashlib.sha256(manifest_bytes).hexdigest() == payload.manifest_sha256
                     and file_sha256(review_queue(state)) == manifest["queue_sha256"])
        except (OSError, ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise HTTPException(409, "El paquete o la cola cambiaron; revise y proponga el paquete vigente.")

    @app.get("/api/sessions/{session_id}/reviews")
    def get_reviews(session_id: str):
        state = store.get(session_id)
        queue = review_queue(state)
        if not queue.exists():
            return {"available": False, "records": [], "queue": str(queue), "correctable": list(CORRECTABLE)}
        frame = pd.read_excel(queue, sheet_name="revision", dtype=object, keep_default_na=False, na_values=[""])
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
        with state.lock:
            _assert_mutable(state)
            queue = review_queue(state)
            if not queue.exists():
                raise HTTPException(404, "No existe una cola de revisión para esta sesión.")
            revision = pd.read_excel(queue, sheet_name="revision", dtype=object, keep_default_na=False, na_values=[""])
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
            state.review_packet = None
            return {"ok": True, "saved": len(payload.records), "queue": str(queue)}

    @app.post("/api/sessions/{session_id}/reviews/propose")
    def propose_reviews(session_id: str, payload: ReviewProposalPayload):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            packet = prepare_review_packet(
                review_queue(state), state.output_dir / "review",
                proposer=payload.proposer.strip(), note=payload.note.strip(),
            )
            state.review_packet = packet.directory
            return {
                "ok": not packet.blockers, "status": packet.status, "packetId": packet.packet_id,
                "directory": str(packet.directory), "blockers": packet.blockers,
                "manifestSha256": file_sha256(packet.manifest_path),
            }

    @app.post("/api/sessions/{session_id}/reviews/approve")
    def approve_reviews(session_id: str, payload: ReviewApprovalPayload):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            require_current_packet(state, payload)
            if state.review_packet is None:
                raise HTTPException(409, "Primero proponga un paquete de revisión.")
            approval = approve_review_packet(
                state.review_packet, approver=payload.approver.strip(), note=payload.note.strip()
            )
            return {"ok": True, "approval": str(approval)}

    @app.post("/api/sessions/{session_id}/reviews/apply")
    def apply_reviews(session_id: str, payload: ReviewApplyPayload):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            require_current_packet(state, payload)
            if state.review_packet is None:
                raise HTTPException(409, "Primero proponga y apruebe un paquete de revisión.")
            if state.latest_run_dir is None:
                raise HTTPException(409, "No hay una entrega base para esta revisión.")
            context = {"base_run_dir": str(state.latest_run_dir),
                       "base_manifest_sha256": file_sha256(state.latest_run_dir / "MANIFIESTO_LOTE_GINF.json")}
            context_path = state.review_packet / "DELIVERY_CONTEXT.json"
            if not context_path.exists():
                context_path.write_text(json.dumps(context), encoding="utf-8")
            result, receipt = apply_review_packet(
                state.review_packet, territory,
                ledger=GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"),
                actor=payload.actor,
            )
            delivery_run = build_review_delivery(state.review_packet, state.output_dir / "ejecuciones",
                                                GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"))
            state.latest_run_dir = delivery_run
            store.save(state)
            return {
                "ok": True, "applied": result.applied, "approved": result.approved_without_change,
                "discarded": result.discard_proposals, "pending": result.pending,
                "outputs": [str(x) for x in result.outputs], "receipt": str(receipt),
                "delivery": str(delivery_run / "ENTREGA_FINAL_GINF"), "runId": delivery_run.name,
            }

    @app.get("/api/sessions/{session_id}/progress")
    def run_progress(session_id: str):
        state = store.get(session_id)
        with state.lock:
            return {**state.progress, "running": state.running}

    @app.post("/api/sessions/{session_id}/cancel")
    def cancel_run(session_id: str):
        state = store.get(session_id)
        with state.lock:
            if not state.running or state.progress.get("phase") != "PROCESSING":
                raise HTTPException(409, "La ejecución no está en una fase cancelable.")
            state.cancel_event.set()
        return {"ok": True, "message": "Se detendrá al terminar los archivos que están en curso."}

    @app.get("/api/sessions/{session_id}/recovery")
    def recovery_state(session_id: str):
        state = store.get(session_id)
        runs = []
        for path in sorted((state.output_dir / "ejecuciones").glob("*")):
            if path.is_dir():
                valid = store._confirmed_run(path)
                runs.append({"id": path.name, "valid": valid, "current": path == state.latest_run_dir,
                             "status": "COMPLETED" if valid else "INCOMPLETE", "path": str(path)})
        reviews = []
        warnings = list(state.recovery_warnings)
        for path in sorted((state.output_dir / "review").glob("REVIEW_PACKET_*")):
            if (path / "APPLY_RECEIPT.json").is_file() and (path / "DELIVERY_CONTEXT.json").is_file():
                try:
                    m = json.loads((path / "REVIEW_MANIFEST.json").read_text(encoding="utf-8"))
                    if not re.fullmatch(r"[0-9a-f]{64}", m["packet_id"]):
                        raise ValueError("Identidad inválida")
                    reviews.append({"id": m["packet_id"], "pending": not (path / "DELIVERY_RECEIPT.json").exists()})
                except (OSError, ValueError, KeyError, TypeError):
                    warnings.append(f"Paquete no verificable: {path.name}; se conserva para revisión manual.")
        try:
            publications = list_publications()
        except (sqlite3.Error, ValueError, TypeError):
            publications = []
            warnings.append("El registro de publicaciones no es legible; la recuperación remota está bloqueada.")
        return {"runs": runs, "reviews": reviews, "publications": publications,
                "warnings": warnings, "arcgisConnected": bool(state.arcgis_user)}

    @app.post("/api/sessions/{session_id}/recovery/runs/{run_id}/select")
    def select_recovered_run(session_id: str, run_id: str):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            path = (state.output_dir / "ejecuciones" / run_id).resolve()
            if path.parent != (state.output_dir / "ejecuciones").resolve() or not store._confirmed_run(path):
                raise HTTPException(409, "La ejecución no conserva una entrega confirmada.")
            state.latest_run_dir = path
            state.review_packet = None
            store.save(state)
        return {"ok": True, "path": str(path / "ENTREGA_FINAL_GINF")}

    @app.post("/api/sessions/{session_id}/recovery/reviews/{packet_id}")
    def recover_review_delivery(session_id: str, packet_id: str):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            packet = state.output_dir / "review" / f"REVIEW_PACKET_{packet_id[:12]}"
            if not re.fullmatch(r"[0-9a-f]{64}", packet_id) or not (packet / "REVIEW_MANIFEST.json").exists():
                raise HTTPException(404, "Paquete no encontrado")
            if json.loads((packet / "REVIEW_MANIFEST.json").read_text())["packet_id"] != packet_id:
                raise HTTPException(409, "La identidad del paquete cambió")
            run = build_review_delivery(packet, state.output_dir / "ejecuciones",
                                        GovernanceLedger(state.output_dir / ".survey_ginf" / "control_v7.sqlite"))
            state.latest_run_dir = run
            state.review_packet = None
            store.save(state)
            return {"ok": True, "path": str(run / "ENTREGA_FINAL_GINF")}

    @app.post("/api/sessions/{session_id}/recovery/publications/{attempt_id}/check")
    def check_publication(session_id: str, attempt_id: str):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            return inspect_publication(state.arcgis, attempt_id)

    @app.post("/api/sessions/{session_id}/recovery/publications/{attempt_id}/resume")
    def resume_publication(session_id: str, attempt_id: str):
        state = store.get(session_id)
        with state.lock:
            _assert_mutable(state)
            check = inspect_publication(state.arcgis, attempt_id)
            if not check["canResume"]:
                raise HTTPException(409, "El estado remoto no permite reanudar el borrador de forma segura.")
            receipt = state.arcgis.publish_release_candidate(check["attempt"]["details"]["candidate"], resume_attempt_id=attempt_id)
            return {"ok": True, "itemId": receipt.new_item_id, "receipt": str(receipt.receipt_path)}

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
