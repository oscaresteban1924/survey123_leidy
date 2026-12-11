from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from datetime import datetime, timezone
import getpass
import hashlib
from io import BytesIO
import json
import tempfile

import numpy as np
import pandas as pd
from pyproj import Transformer

from .governance import GovernanceLedger
from .custom_rules import CustomRule, RulePack, apply_rulepack
from .io_utils import file_sha256, write_normalized_xlsx, write_safe_csv, write_safe_excel_sheet
from .policy import QualityPolicy
from .quality import evaluate_quality
from .territory import TerritoryResolver


CORRECTABLE = ("cod_com", "cod_bar", "longitud", "latitud", "coord_x", "coord_y", "fecha", "hr_inicio", "hr_fin", "disposit", "cod_manz", "observ")
VALID_DECISIONS = {"PENDIENTE", "APROBAR_SIN_CAMBIO", "CORREGIR", "DESCARTAR"}


@dataclass(frozen=True)
class ReviewApplyResult:
    receipt_csv: Path
    receipt_json: Path
    outputs: list[Path]
    applied: int
    approved_without_change: int
    discard_proposals: int
    pending: int


def write_review_queue(items: list[tuple], output_dir: str | Path) -> Path:
    """Consolida excepciones con anclas criptograficas al artefacto revisado.

    Admite tuples V5/V6 y V7
    (source, data, audit, output_path, output_sha256, source_sha256, run_id).
    """
    outdir = Path(output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    frames: list[pd.DataFrame] = []
    meta_rows: list[dict[str, object]] = []
    for item in items:
        source, data, audit = item[:3]
        output_path = Path(item[3]) if len(item) > 3 and item[3] else outdir / f"{Path(source).stem}_GINF.xlsx"
        output_sha = str(item[4]) if len(item) > 4 else (file_sha256(output_path) if output_path.exists() else "")
        source_sha = str(item[5]) if len(item) > 5 else ""
        run_id = str(item[6]) if len(item) > 6 else ""
        # El batch V7.2.1 entrega rutas para limitar el pico de RAM. Mantiene
        # compatibilidad con callers antiguos que todavía entregan DataFrames.
        if data is None:
            data = pd.read_excel(output_path, sheet_name="datos_estandar", dtype=object, keep_default_na=False, na_values=[""])
        if audit is None:
            audit_path = Path(item[7]) if len(item) > 7 and item[7] else output_path.with_name(f"{output_path.stem}_auditoria.csv")
            audit = pd.read_csv(audit_path, encoding="utf-8-sig")
        if audit.empty or "estado" not in audit.columns:
            continue
        mask = audit["estado"].astype(str).eq("REQUIERE_REVISION")
        if not mask.any():
            continue
        base = data.loc[mask].reset_index(drop=True).copy()
        aud = audit.loc[mask].reset_index(drop=True).copy()
        merged = pd.concat([base.add_prefix("actual__"), aud.add_prefix("audit__")], axis=1)
        merged.insert(0, "archivo_fuente", Path(source).name)
        merged.insert(1, "output_file", str(output_path))
        merged.insert(2, "output_sha256", output_sha)
        merged.insert(3, "source_sha256", source_sha)
        merged.insert(4, "run_id", run_id)
        merged.insert(5, "record_id", base["id_enc"].astype(str).values if "id_enc" in base else "")
        merged.insert(6, "decision", "PENDIENTE")
        for col in CORRECTABLE:
            merged[f"corregir__{col}"] = ""
        merged["justificacion_revision"] = ""
        merged["revisor"] = ""
        frames.append(merged)
        meta_rows.append({"archivo_fuente": Path(source).name, "output_file": str(output_path),
                          "output_sha256": output_sha, "source_sha256": source_sha, "run_id": run_id,
                          "registros_revision": int(mask.sum())})

    queue = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["archivo_fuente", "decision", "justificacion_revision"])
    path = outdir / "COLA_REVISION_GINF.xlsx"
    instructions = pd.DataFrame([
        ["PENDIENTE", "No aplica cambios; registro sigue pendiente."],
        ["APROBAR_SIN_CAMBIO", "Documenta una excepcion aceptada; no cambia el dato ni oculta el hallazgo tecnico."],
        ["CORREGIR", "Diligencie solo corregir__* y justifique. Los pares de coordenadas deben ser completos."],
        ["DESCARTAR", "Propone exclusion; V7 nunca borra automaticamente el registro."],
    ], columns=["decision", "descripcion"])
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        write_safe_excel_sheet(queue, writer, index=False, sheet_name="revision")
        write_safe_excel_sheet(instructions, writer, index=False, sheet_name="instrucciones")
        write_safe_excel_sheet(pd.DataFrame(meta_rows), writer, index=False, sheet_name="artefactos")
    return path


def _blank(v: object) -> bool:
    if v is None:
        return True
    try:
        if pd.isna(v):
            return True
    except Exception:
        pass
    return str(v).strip() == ""


def _provenance_from_audit(audit: pd.DataFrame, data: pd.DataFrame) -> pd.DataFrame:
    p = pd.DataFrame(index=data.index)
    p["id_enc"] = np.where(audit.get("id_derivado", False), "derivado:historico", "fuente:historica")
    p["cod_com"] = audit.get("cod_com_prov", "historico")
    p["cod_bar"] = audit.get("cod_bar_prov", "historico")
    for col in ("comuna_fuente", "barrio_fuente", "comuna_nombre", "barrio_nombre", "comuna_metodo", "barrio_metodo",
                "comuna_conf", "barrio_conf", "comuna_alternativas", "barrio_alternativas", "coord_fuente_crs",
                "coord_x_fuente_raw", "coord_y_fuente_raw", "coord_fuente_residual_m"):
        if col in audit:
            p[col] = audit[col]
    p["longitud"] = audit.get("lonlat_prov", "historico")
    p["latitud"] = audit.get("lonlat_prov", "historico")
    p["coord_x"] = "derivado/revisado"
    p["coord_y"] = "derivado/revisado"
    p["fecha"] = audit.get("fecha_prov", "historico")
    p["hr_inicio"] = audit.get("inicio_prov", "historico")
    p["hr_fin"] = audit.get("fin_prov", "historico")
    p["disposit"] = audit.get("device_prov", "historico")
    p["cod_manz"] = "historico"
    p["observ"] = audit.get("observ_prov", "historico")
    return p


def _apply_coordinate_pair(row: pd.Series, data: pd.DataFrame, idx: int, changed: set[str]) -> None:
    lon_set = not _blank(row.get("corregir__longitud")); lat_set = not _blank(row.get("corregir__latitud"))
    x_set = not _blank(row.get("corregir__coord_x")); y_set = not _blank(row.get("corregir__coord_y"))
    if lon_set != lat_set:
        raise ValueError("corregir__longitud y corregir__latitud deben diligenciarse juntos")
    if x_set != y_set:
        raise ValueError("corregir__coord_x y corregir__coord_y deben diligenciarse juntos")
    if lon_set:
        lon = float(row["corregir__longitud"]); lat = float(row["corregir__latitud"])
        data.at[idx, "longitud"] = round(lon, 6); data.at[idx, "latitud"] = round(lat, 6)
        changed.update({"longitud", "latitud"})
        if not x_set:
            t = Transformer.from_crs("EPSG:4326", "EPSG:9377", always_xy=True)
            x, y = t.transform(lon, lat)
            data.at[idx, "coord_x"] = round(float(x), 3); data.at[idx, "coord_y"] = round(float(y), 3)
            changed.update({"coord_x", "coord_y"})
    if x_set:
        x = float(row["corregir__coord_x"]); y = float(row["corregir__coord_y"])
        data.at[idx, "coord_x"] = round(x, 3); data.at[idx, "coord_y"] = round(y, 3)
        changed.update({"coord_x", "coord_y"})
        if not lon_set:
            t = Transformer.from_crs("EPSG:9377", "EPSG:4326", always_xy=True)
            lon, lat = t.transform(x, y)
            data.at[idx, "longitud"] = round(float(lon), 6); data.at[idx, "latitud"] = round(float(lat), 6)
            changed.update({"longitud", "latitud"})


def _stage_review_queue(
    queue_path: str | Path,
    territory: TerritoryResolver,
    *,
    policy: QualityPolicy | None = None,
    ledger: GovernanceLedger | None = None,
    actor: str | None = None,
    _queue_bytes: bytes | None = None,
    staging: Path,
    destination: Path,
) -> ReviewApplyResult:
    """Aplica decisiones a COPIAS revisadas; nunca reescribe los artefactos normalizados base."""
    queue_path = Path(queue_path)
    actor = actor or getpass.getuser()
    queue_bytes = queue_path.read_bytes() if _queue_bytes is None else _queue_bytes
    queue_sha = hashlib.sha256(queue_bytes).hexdigest()
    q = pd.read_excel(BytesIO(queue_bytes), sheet_name="revision", dtype=object, keep_default_na=False, na_values=[""])
    if q.empty:
        raise ValueError("La cola de revision esta vacia")
    q["decision"] = q["decision"].fillna("PENDIENTE").astype(str).str.strip().str.upper()
    bad = sorted(set(q["decision"]) - VALID_DECISIONS)
    if bad:
        raise ValueError(f"Decisiones invalidas: {bad}")

    receipts: list[dict[str, object]] = []
    outputs: list[Path] = []
    applied = approved = discarded = pending = 0
    contexts: dict[str, dict] = {}
    for output_file, group in q.groupby("output_file", dropna=False):
        output = Path(str(output_file))
        if not output.exists():
            raise FileNotFoundError(f"No existe artefacto base: {output}")
        expected_hashes = {str(x) for x in group["output_sha256"].dropna().astype(str) if str(x)}
        base_bytes = output.read_bytes()
        actual_hash = hashlib.sha256(base_bytes).hexdigest()
        if expected_hashes != {actual_hash}:
            raise RuntimeError(f"El artefacto {output.name} cambio desde que se genero la cola; no se aplican decisiones")

        data = pd.read_excel(BytesIO(base_bytes), sheet_name="datos_estandar", dtype=object, keep_default_na=False, na_values=[""])
        old_audit = pd.read_excel(BytesIO(base_bytes), sheet_name="auditoria")
        try:
            meta = pd.read_excel(BytesIO(base_bytes), sheet_name="metadatos")
            metadata = {str(k): str(v) for k, v in zip(meta.iloc[:,0], meta.iloc[:,1])}
        except Exception:
            metadata = {}
        context_text = metadata.get("review_context_json")
        effective_policy = policy or QualityPolicy()
        rulepack = RulePack()
        manzana_aplica = False
        if context_text:
            context = json.loads(context_text)
            effective_policy = QualityPolicy(**context["policy"])
            raw_pack = dict(context["rulepack"])
            raw_pack["rules"] = tuple(CustomRule(**rule) for rule in raw_pack["rules"])
            rulepack = RulePack(**raw_pack)
            manzana_aplica = bool(context["manzana_aplica"])
            if context["catalog_fingerprint"] != territory.catalog_fingerprint:
                raise RuntimeError("El catálogo cambió desde el procesamiento original")
            if policy is not None and policy.fingerprint != effective_policy.fingerprint:
                raise RuntimeError("La política de revisión no coincide con la original")
        else:
            # Artefactos antiguos: nunca borrar reglas que no podemos reconstruir.
            custom = old_audit.get("custom_rules", pd.Series(dtype=str)).fillna("").astype(str)
            if (~custom.isin(["", "-", "'-"])).any():
                raise RuntimeError("Falta el contexto de reglas original; regenere el artefacto antes de revisar")
        for key, expected in (("policy_fingerprint", effective_policy.fingerprint),
                              ("rulepack_fingerprint", rulepack.fingerprint)):
            if metadata.get(key) and metadata[key] != expected:
                raise RuntimeError(f"El contexto de revisión no coincide: {key}")
        contexts[str(output)] = {"policy": effective_policy.as_dict(), "rulepack": rulepack.as_dict(),
                                 "manzana_aplica": manzana_aplica}
        if data["id_enc"].astype(str).duplicated().any():
            raise RuntimeError(f"{output.name}: id_enc duplicado; no es seguro aplicar cola por ID")
        id_to_idx = {str(v): i for i, v in data["id_enc"].items()}
        provenance = _provenance_from_audit(old_audit, data)
        decisions_by_id: dict[str, tuple[str, str, str]] = {}
        exclusions: list[dict[str, object]] = []

        for _, row in group.iterrows():
            decision = str(row["decision"])
            rid = str(row.get("record_id") or row.get("actual__id_enc") or "").strip()
            if decision == "PENDIENTE":
                pending += 1; continue
            if rid not in id_to_idx:
                raise KeyError(f"record_id {rid} no existe en {output.name}")
            idx = id_to_idx[rid]
            justification = "" if _blank(row.get("justificacion_revision")) else str(row["justificacion_revision"]).strip()
            reviewer = actor if _blank(row.get("revisor")) else str(row["revisor"]).strip()
            if not justification:
                raise ValueError(f"{output.name}/{rid}: toda decision no pendiente exige justificacion")
            if decision == "APROBAR_SIN_CAMBIO":
                approved += 1
                decisions_by_id[rid] = (decision, justification, reviewer)
            elif decision == "DESCARTAR":
                discarded += 1
                exclusions.append({"id_enc": rid, "justificacion": justification, "revisor": reviewer})
                decisions_by_id[rid] = (decision, justification, reviewer)
            elif decision == "CORREGIR":
                changed: set[str] = set()
                _apply_coordinate_pair(row, data, idx, changed)
                for col in CORRECTABLE:
                    if col in {"longitud", "latitud", "coord_x", "coord_y"}:
                        continue
                    v = row.get(f"corregir__{col}")
                    if not _blank(v):
                        data.at[idx, col] = str(v).strip() if col not in {"longitud", "latitud", "coord_x", "coord_y"} else v
                        changed.add(col)
                if not changed:
                    raise ValueError(f"{output.name}/{rid}: decision CORREGIR sin valores corregidos")
                for col in changed:
                    if col in provenance.columns:
                        provenance.at[idx, col] = f"correccion_humana:{reviewer}"
                applied += 1
                decisions_by_id[rid] = (decision, justification, reviewer)
            receipts.append({"output_base": str(output), "output_base_sha256": actual_hash, "id_enc": rid,
                             "decision": decision, "justificacion": justification, "revisor": reviewer,
                             "ts_utc": datetime.now(timezone.utc).isoformat()})

        quality = evaluate_quality(data, provenance, territory, policy=effective_policy,
                                   manzana_aplica=manzana_aplica, capture_mode="HISTORICAL_EXPORT")
        quality.rows, _, hits = apply_rulepack(data, quality.rows, rulepack)
        if not hits.empty and (hits["row_index"].isna() & hits["severity"].eq("ERROR")).any():
            raise RuntimeError("RULEPACK_SCHEMA_ERROR: reglas originales no evaluables")
        quality.rows["decision_humana"] = [decisions_by_id.get(str(v), ("", "", ""))[0] for v in data["id_enc"]]
        quality.rows["justificacion_humana"] = [decisions_by_id.get(str(v), ("", "", ""))[1] for v in data["id_enc"]]
        quality.rows["revisor"] = [decisions_by_id.get(str(v), ("", "", ""))[2] for v in data["id_enc"]]

        source_id = hashlib.sha256(str(output.resolve()).encode()).hexdigest()[:16]
        revised = staging / f"{output.stem[:60]}_{source_id}_REVISADO.xlsx"
        metadata.update({
            "review_queue": str(queue_path), "review_queue_sha256": queue_sha,
            "base_output": str(output), "base_output_sha256": actual_hash,
            "policy_fingerprint_revision": effective_policy.fingerprint,
            "rulepack_fingerprint_revision": rulepack.fingerprint,
            "revision_actor": actor, "revision_ts_utc": datetime.now(timezone.utc).isoformat(),
        })
        try:
            original = pd.read_excel(BytesIO(base_bytes), sheet_name="datos_originales", dtype=object, keep_default_na=False, na_values=[""])
        except ValueError:
            original = None
        write_normalized_xlsx(data, revised, quality.rows, metadata=metadata, original=original)
        if exclusions:
            # Agrega hoja de exclusiones propuestas sin eliminar datos.
            with pd.ExcelWriter(revised, engine="openpyxl", mode="a", if_sheet_exists="replace") as writer:
                write_safe_excel_sheet(
                    pd.DataFrame(exclusions), writer, index=False, sheet_name="exclusiones_propuestas"
                )
        outputs.append(destination / revised.name)
    receipt_csv = staging / "RECIBO_REVISION_GINF.csv"
    receipt_json = staging / "RECIBO_REVISION_GINF.json"
    write_safe_csv(pd.DataFrame(receipts), receipt_csv, index=False, encoding="utf-8-sig")
    policies = {context["policy"]["fingerprint"]: context["policy"] for context in contexts.values()}
    receipt_json.write_text(json.dumps({"queue": str(queue_path), "queue_sha256": queue_sha,
        "policy": next(iter(policies.values())) if len(policies) == 1 else None,
        "contexts": contexts, "applied": applied, "approved_without_change": approved,
        "discard_proposals": discarded, "pending": pending, "outputs": [str(x) for x in outputs],
        "outputs_sha256": {str(path): file_sha256(staging / path.name) for path in outputs},
        "decisions": receipts}, ensure_ascii=False, indent=2), encoding="utf-8")
    return ReviewApplyResult(destination / receipt_csv.name, destination / receipt_json.name, outputs, applied, approved, discarded, pending)


def apply_review_queue(
    queue_path: str | Path,
    territory: TerritoryResolver,
    *,
    policy: QualityPolicy | None = None,
    ledger: GovernanceLedger | None = None,
    actor: str | None = None,
    _queue_bytes: bytes | None = None,
) -> ReviewApplyResult:
    """Confirma juntas las salidas y su recibo; nunca reemplaza una revisión anterior."""
    queue_path = Path(queue_path)
    snapshot = queue_path.read_bytes() if _queue_bytes is None else _queue_bytes
    identity = hashlib.sha256(snapshot).hexdigest()
    destination = queue_path.parent / f"REVISION_{identity[:24]}"
    with tempfile.TemporaryDirectory(prefix=".review-stage-", dir=queue_path.parent) as temporary:
        staging = Path(temporary) / "result"
        staging.mkdir()
        result = _stage_review_queue(
            queue_path, territory, policy=policy, actor=actor, _queue_bytes=snapshot,
            staging=staging, destination=destination,
        )
        if destination.exists():
            raise RuntimeError("La revisión ya fue aplicada; sus resultados no se sobrescriben")
        # Un solo rename en el mismo volumen hace visibles resultados y recibos juntos.
        staging.rename(destination)
    if ledger:
        ledger.append("REVIEW_APPLIED", {
            "queue_sha256": identity, "receipt": str(result.receipt_json),
            "receipt_sha256": file_sha256(result.receipt_json),
            "outputs_sha256": {str(path): file_sha256(path) for path in result.outputs},
        }, actor=actor or getpass.getuser())
    return result
