from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
import uuid
from typing import Any

from .io_utils import file_sha256
from .schema import APP_VERSION
from .territory import TerritoryResolver
from .xlsform import PatchReport, patch_xlsform
from .approval import verify_approval, write_approval
from .publication_guard import PublicationReservation
from .district_policy import prepare_form_dossier, require_product


@dataclass(frozen=True)
class ReleaseCandidate:
    directory: Path
    zip_path: Path
    manifest_path: Path
    release_id: str
    status: str
    source_item_id: str
    patched_xlsform_sha256: str
    blockers: list[str]
    warnings: list[str]


@dataclass(frozen=True)
class PublicationReceipt:
    release_id: str
    source_item_id: str
    new_item_id: str
    title: str
    published_at_utc: str
    receipt_path: Path


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._-")
    return s[:80] or "survey"


def _tree_hashes(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)).replace("\\", "/"): file_sha256(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


def _jsonable_report(report: PatchReport) -> dict[str, Any]:
    """Serializa el reporte sin rutas temporales no reproducibles."""
    d = asdict(report)
    d["output_xlsx"] = "form/standardized.xlsx"
    d["media_dir"] = "media"
    d["scripts_dir"] = "scripts"
    return d


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _write_deterministic_zip(root: Path, zip_path: Path) -> None:
    """ZIP reproducible: orden, timestamp y permisos normalizados."""
    if zip_path.exists():
        zip_path.unlink()
    base = root.parent
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            arcname = str(f.relative_to(base)).replace("\\", "/")
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100644 & 0xFFFF) << 16
            zf.writestr(info, f.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def _content_identity(root: Path, *, source_item_id: str, catalog_fingerprint: str, settings: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Identidad del release basada en TODOS los bytes publicables/auditables."""
    files = _tree_hashes(root)
    payload = {
        "source_item_id": str(source_item_id),
        "catalog_fingerprint": catalog_fingerprint,
        "settings": settings,
        "app_version": APP_VERSION,
        "files_sha256": files,
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest(), files


def build_release_candidate(
    service: Any,
    source_item_id: str,
    territory: TerritoryResolver,
    output_dir: str | Path,
    *,
    manzana_aplica: bool = False,
    use_js_projection: bool = True,
    gps_accuracy_threshold: float | None = None,
    gps_accuracy_block: bool = False,
    capture_target: str = "HYBRID",
    prepared_by: str = "local",
    strict_prospective: bool = False,
) -> ReleaseCandidate:
    """Materializa exactamente lo que se publicaría, sin mutar ArcGIS.

    V7.1: la identidad incluye XLSForm, media, scripts, info y reporte de parche.
    Un release existente e íntegro se reutiliza; nunca se destruye una aprobación previa.
    """
    source = service._source_item(source_item_id)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="survey_ginf_rc_") as td:
        tmp = Path(td)
        xlsform, source_info, media, scripts = service._extract_source(source, tmp)
        patched = tmp / "standardized.xlsx"
        report = patch_xlsform(
            xlsform, patched, territory, media_dir=media, scripts_dir=scripts,
            manzana_aplica=manzana_aplica, use_js_projection=use_js_projection,
            gps_accuracy_threshold=gps_accuracy_threshold, gps_accuracy_block=gps_accuracy_block,
            capture_target=capture_target,
        )
        if strict_prospective:
            from .prospective import prospective_blockers
            report.blockers.extend(prospective_blockers(patched, report, accuracy=gps_accuracy_threshold, accuracy_block=gps_accuracy_block))
        settings = {
            "manzana_aplica": bool(manzana_aplica), "use_js_projection": bool(use_js_projection),
            "gps_accuracy_threshold": gps_accuracy_threshold, "gps_accuracy_block": bool(gps_accuracy_block),
            "capture_target": str(capture_target).upper(),
            "strict_prospective": strict_prospective,
        }

        staging = tmp / "candidate_content"
        (staging / "form").mkdir(parents=True)
        shutil.copy2(patched, staging / "form" / "standardized.xlsx")
        if any(media.iterdir()):
            shutil.copytree(media, staging / "media")
        else:
            (staging / "media").mkdir()
        if any(scripts.iterdir()):
            shutil.copytree(scripts, staging / "scripts")
        else:
            (staging / "scripts").mkdir()
        if source_info is not None:
            (staging / "info.json").write_text(json.dumps(source_info, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        (staging / "PATCH_REPORT.json").write_text(
            json.dumps(_jsonable_report(report), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )

        prepare_form_dossier(staging, staging / "form" / "standardized.xlsx", str(source.title), str(source.id))
        release_id, content_hashes = _content_identity(
            staging, source_item_id=str(source.id), catalog_fingerprint=territory.catalog_fingerprint, settings=settings
        )
        candidate = out / f"RC_{_slug(str(source.title))}_{release_id[:12]}"
        zip_path = out / f"{candidate.name}.zip"

        # Si ya existe, debe ser el MISMO release íntegro. Nunca se borra una aprobación.
        if candidate.exists():
            try:
                existing = verify_release_candidate(candidate)
            except Exception as exc:
                raise RuntimeError(f"RELEASE_EXISTENTE_NO_VERIFICABLE:{candidate}") from exc
            existing_manifest = existing["manifest"]
            if str(existing_manifest.get("release_id")) != release_id:
                raise RuntimeError("RELEASE_EXISTENTE_IDENTIDAD_NO_COINCIDE")
            expected_status = "BLOCKED" if report.blockers else "READY"
            if existing["failures"] or existing_manifest.get("status") != expected_status or list(existing_manifest.get("blockers") or []) != list(report.blockers):
                raise RuntimeError("RELEASE_EXISTENTE_ALTERADO_O_BLOQUEADO:" + ";".join(existing["failures"] + list(existing_manifest.get("blockers") or [])))
            _write_deterministic_zip(candidate, zip_path)
            return ReleaseCandidate(
                candidate, zip_path, candidate / "RELEASE_MANIFEST.json", release_id,
                str(existing_manifest.get("status")), str(source.id),
                str(existing_manifest.get("patched_xlsform_sha256")),
                list(existing_manifest.get("blockers") or []), list(existing_manifest.get("warnings") or []),
            )

        shutil.copytree(staging, candidate)
        status = "READY" if not report.blockers else "BLOCKED"
        manifest = {
            "format": "survey-ginf-release-candidate-v7.1", "app_version": APP_VERSION,
            "release_id": release_id, "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "prepared_by": str(prepared_by or "local"),
            "source": {
                "item_id": str(source.id), "title": str(source.title), "owner": str(getattr(source, "owner", "")),
                "xlsform_sha256": file_sha256(xlsform),
            },
            "catalog_fingerprint": territory.catalog_fingerprint, "settings": settings,
            "patched_xlsform_sha256": file_sha256(candidate / "form" / "standardized.xlsx"),
            "content_identity_sha256": release_id,
            "blockers": list(report.blockers),
            "warnings": list(dict.fromkeys(report.warnings + report.compatibility_notes)),
            "files_sha256": content_hashes,
        }
        manifest_path = candidate / "RELEASE_MANIFEST.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        _write_deterministic_zip(candidate, zip_path)
        return ReleaseCandidate(
            candidate, zip_path, manifest_path, release_id, status, str(source.id),
            manifest["patched_xlsform_sha256"], list(report.blockers), manifest["warnings"]
        )

def verify_release_candidate(candidate_dir: str | Path) -> dict[str, Any]:
    root = Path(candidate_dir)
    manifest_path = root / "RELEASE_MANIFEST.json"
    if not manifest_path.exists():
        raise FileNotFoundError("Falta RELEASE_MANIFEST.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") not in {"survey-ginf-release-candidate-v7", "survey-ginf-release-candidate-v7.1"}:
        raise ValueError("Formato de release candidate no reconocido")
    failures: list[str] = []
    try:
        require_product(root)
    except ValueError:
        failures.append("CONTROL_DISTRITAL_OBLIGATORIO")
    expected_files = dict(manifest.get("files_sha256") or {})
    for rel, expected in expected_files.items():
        p = root / rel
        if not p.exists(): failures.append(f"FALTA:{rel}")
        elif file_sha256(p) != expected: failures.append(f"HASH:{rel}")
    # Fail-closed: un archivo NUEVO en form/media/scripts también altera lo que se publicaría.
    allowed_untracked = {"RELEASE_MANIFEST.json", "RELEASE_APPROVAL.json"}
    actual_files = {str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*") if p.is_file() and p.relative_to(root).as_posix() not in allowed_untracked}
    unexpected = sorted(actual_files - set(expected_files))
    for rel in unexpected:
        failures.append(f"ARCHIVO_NO_MANIFESTADO:{rel}")
    patched = root / "form" / "standardized.xlsx"
    if not patched.exists() or file_sha256(patched) != manifest.get("patched_xlsform_sha256"):
        failures.append("HASH_XLSFORM")
    return {"ok": not failures and manifest.get("status") == "READY", "failures": failures, "manifest": manifest}


def approve_release_candidate(candidate_dir: str | Path, *, approver: str, note: str,
                              require_separation: bool = True) -> Path:
    """Aprueba un Release Candidate inmutable antes de publicar.

    El actor es una declaracion local; esta barrera no sustituye identidad corporativa
    ni una firma digital certificada.
    """
    root = Path(candidate_dir)
    verified = verify_release_candidate(root)
    manifest = verified["manifest"]
    if not verified["ok"]:
        raise RuntimeError("No se puede aprobar un Release Candidate bloqueado o alterado")
    proposer = str(manifest.get("prepared_by") or "") or None
    approval_path = write_approval(
        root / "RELEASE_APPROVAL.json",
        subject_type="SURVEY123_RELEASE",
        subject_id=str(manifest["release_id"]),
        subject_sha256=file_sha256(root / "RELEASE_MANIFEST.json"),
        actor=approver,
        proposer=proposer,
        note=note,
        require_separation=require_separation,
    )
    # Regenera el ZIP de archivo para incluir la aprobacion, sin modificar los bytes
    # del XLSForm ni el manifiesto que fueron revisados.
    zip_path = root.parent / f"{root.name}.zip"
    _write_deterministic_zip(root, zip_path)
    return approval_path


def _publish_snapshot(
    service: Any,
    candidate_dir: str | Path,
    *,
    receipt_root: Path,
    new_title: str | None = None,
    folder: str | None = None,
    enable_delete_protection: bool = True,
    allow_duplicate: bool = False,
    require_approval: bool = True,
    emergency_override_reason: str | None = None,
    resume_attempt_id: str | None = None,
) -> PublicationReceipt:
    """Publica los mismos bytes revisados en el release candidate."""
    service._require()
    root = Path(candidate_dir)
    verified = verify_release_candidate(root)
    manifest = verified["manifest"]
    if not verified["ok"]:
        raise RuntimeError("Release candidate no publicable: " + ";".join(verified["failures"] + list(manifest.get("blockers") or [])))
    approval = verify_approval(
        root / "RELEASE_APPROVAL.json", subject_type="SURVEY123_RELEASE",
        subject_id=str(manifest["release_id"]), subject_sha256=file_sha256(root / "RELEASE_MANIFEST.json"),
        proposer=str(manifest.get("prepared_by") or "") or None, require_separation=True,
    )
    if require_approval and not approval.ok:
        raise RuntimeError(f"CONTROL_DUAL: Release Candidate sin aprobacion valida: {approval.reason}")
    if not require_approval and not emergency_override_reason:
        raise RuntimeError("El override de aprobacion exige emergency_override_reason")
    portal = str(getattr(service.gis, "url", "https://www.arcgis.com")).rstrip("/").casefold()
    owner = str(service.gis.users.me.username).casefold()
    key = _canonical_json([portal, owner, manifest["release_id"]])
    with PublicationReservation(key, allow_duplicate=allow_duplicate, resume_attempt_id=resume_attempt_id) as reservation:
        source = service._source_item(str(manifest["source"]["item_id"]))
        release_id = str(manifest["release_id"])
        release_tag = f"GINF_RC_{release_id[:24]}"
        source_tag = f"GINF_SOURCE_{source.id}"
        me = service.gis.users.me
        if not allow_duplicate and not resume_attempt_id:
            try:
                hits = service.gis.content.search(query=f'tags:"{release_tag}" AND owner:{me.username}', item_type="Form", max_items=10)
            except Exception as exc:
                raise RuntimeError("NO_SE_PUDO_VERIFICAR_IDEMPOTENCIA_EN_ARCGIS; publicacion abortada en modo fail-closed") from exc
            if hits:
                raise RuntimeError(f"Ya existe una publicacion para este release candidate: {getattr(hits[0], 'id', '')}")

        title = new_title or f"{source.title} - GINF"
        tags = list(getattr(source, "tags", []) or [])
        for tag in ("GINF", "GINF_V7", "GINF_PENDIENTE_REVISION_DISTRITAL", release_tag, source_tag):
            if tag not in tags: tags.append(tag)
        description = (getattr(source, "description", None) or "").strip()
        description = (description + f"\n\nCopia creada por Survey GINF {APP_VERSION}. Release {release_id}. Fuente {source.id} intacta.").strip()
        summary = "Piloto pendiente de revisión distrital. No constituye una entrega oficial aprobada."
        description += "\n\nRevisión distrital obligatoria pendiente. El expediente se conserva con el Release Candidate; la publicación no acredita conformidad institucional."

        if resume_attempt_id:
            from .publication_guard import inspect_publication
            # La reserva ya está RESUMING; cotejar identidad y ausencia de copias extra.
            observed = inspect_publication(service, resume_attempt_id)
            draft_id = reservation.details["draft_id"]
            if draft_id == str(source.id):
                raise RuntimeError("El formulario fuente nunca puede usarse como borrador")
            if len(observed["remoteItems"]) != 1 or observed["remoteItems"][0]["id"] != draft_id:
                raise RuntimeError("El borrador remoto no coincide o existen duplicados; se requiere revisión")
            item = service.gis.content.get(draft_id)
            if item is None or str(item.owner).casefold() != owner or release_tag not in (item.tags or []):
                raise RuntimeError("El borrador no conserva la identidad del intento")
            new_survey = service.manager.get(draft_id)
        else:
            reservation.update("CREATING", candidate=str(receipt_root))
            new_survey = service.manager.create(title=title, folder=folder, tags=", ".join(tags), summary=summary, description=description)
        reservation.update("PUBLISHING", draft_id=str(new_survey.properties.get("id", "")), candidate=str(receipt_root))
        try:
            info_path = root / "info.json"
            info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else None
            media = root / "media"; scripts = root / "scripts"
            published = new_survey.publish(
                xlsform=str(root / "form" / "standardized.xlsx"), info=info,
                media=str(media) if any(media.iterdir()) else None,
                scripts=str(scripts) if any(scripts.iterdir()) else None,
                create_web_form=True, enable_delete_protection=enable_delete_protection, schema_changes=False,
            )
            new_id = str(published.properties.get("id") or new_survey.properties.get("id"))
        except Exception as exc:
            draft_id = str(new_survey.properties.get("id", "desconocido"))
            reservation.update("CREATED", draft_id=draft_id, error=str(exc))
            receipt = {"release_id": release_id, "source_item_id": str(source.id), "draft_form_item_id": draft_id,
                       "error": str(exc), "candidate": str(receipt_root)}
            failure = receipt_root.parent / f"PUBLICATION_FAILED_{release_id[:12]}_{reservation.attempt_id[:12]}_{uuid.uuid4().hex[:8]}.json"
            failure.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
            raise RuntimeError(f"Fallo la publicacion; fuente intacta. Recibo: {failure}") from exc

        receipt_path = receipt_root.parent / f"PUBLICATION_RECEIPT_{release_id[:12]}_{reservation.attempt_id[:12]}.json"
        payload = {"release_id": release_id, "source_item_id": str(source.id), "new_item_id": new_id, "title": title,
                   "district_status": "PENDIENTE_REVISION_DISTRITAL", "official_delivery_allowed": False,
                   "district_control_sha256": file_sha256(root / "EXPEDIENTE_DISTRITAL" / "CONTROL_DISTRITAL.json"),
                   "published_at_utc": datetime.now(timezone.utc).isoformat(), "candidate": str(receipt_root),
                   "candidate_manifest_sha256": file_sha256(root / "RELEASE_MANIFEST.json"),
                   "approval": approval.approval if approval.ok else None,
                   "emergency_override_reason": emergency_override_reason if not require_approval else None}
        receipt_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        reservation.update("PUBLISHED", item_id=new_id, receipt=str(receipt_path))
        return PublicationReceipt(release_id, str(source.id), new_id, title, payload["published_at_utc"], receipt_path)


def publish_release_candidate(
    service: Any,
    candidate_dir: str | Path,
    *,
    new_title: str | None = None,
    folder: str | None = None,
    enable_delete_protection: bool = True,
    allow_duplicate: bool = False,
    require_approval: bool = True,
    emergency_override_reason: str | None = None,
    resume_attempt_id: str | None = None,
) -> PublicationReceipt:
    """Verifica y publica una copia privada; el candidato puede editarse sin alterar el envío."""
    original = Path(candidate_dir).resolve()
    with tempfile.TemporaryDirectory(prefix="ginf_publish_") as temporary:
        snapshot = Path(temporary) / "candidate"
        shutil.copytree(original, snapshot)
        # La copia completa se valida DESPUÉS de capturar sus bytes, antes del portal.
        return _publish_snapshot(
            service, snapshot, receipt_root=original, new_title=new_title, folder=folder,
            enable_delete_protection=enable_delete_protection, allow_duplicate=allow_duplicate,
            require_approval=require_approval, emergency_override_reason=emergency_override_reason,
            resume_attempt_id=resume_attempt_id,
        )
