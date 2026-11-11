from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from threading import Event
from typing import Callable

import pandas as pd

from .governance import GovernanceLedger
from .contract import validate_frame as validate_contract_frame, contract_fingerprint
from .custom_rules import RulePack, apply_rulepack
from .harmonizer import harmonize_dataframe
from .io_utils import file_sha256, read_table, write_normalized_xlsx, write_safe_csv
from .lineage import build_lineage, write_lineage
from .policy import QualityPolicy
from .preflight import PreflightResult, preflight_file
from .quality import evaluate_quality
from .recipes import RecipeStore
from .review import write_review_queue
from .metrics import write_metrics
from .attestation import attest_delivery, attest_run, verify_attestation
from .reporting import generate_html_report
from .schema import APP_VERSION, MappingRecipe
from .spatial_export import export_point_shapefile, build_final_delivery
from .territory import TerritoryResolver


def _recipe_hash(recipe: MappingRecipe) -> str:
    raw = json.dumps(recipe.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class ProcessedFile:
    source: Path
    output: Path
    audit_csv: Path
    summary_json: Path
    lineage_csv: Path
    lineage_json: Path
    fingerprint: str
    summary: dict
    preflight: PreflightResult
    data: pd.DataFrame
    audit: pd.DataFrame
    output_sha256: str
    recipe_sha256: str
    artifact_signature: str
    cache_hit: bool = False


def _atomic_replace(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(src, dst)


def process_file(
    source: str | Path,
    output_dir: str | Path,
    territory: TerritoryResolver,
    recipes: RecipeStore | None = None,
    recipe_override: MappingRecipe | None = None,
    *,
    require_approved_recipe: bool = False,
    ledger: GovernanceLedger | None = None,
    run_id: str | None = None,
    policy: QualityPolicy | None = None,
    rulepack: RulePack | None = None,
    resume: bool = True,
) -> ProcessedFile:
    source = Path(source)
    outdir = Path(output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    policy = policy or QualityPolicy()
    rulepack = rulepack or RulePack()

    pf = preflight_file(
        source, territory, recipes=recipes, recipe_override=recipe_override,
        require_approved_recipe=require_approved_recipe,
    )
    if ledger:
        ledger.append("FILE_PREFLIGHT", {**pf.as_dict(), "policy_fingerprint": policy.fingerprint}, run_id=run_id)
    if not pf.ok:
        raise ValueError(f"Preflight bloqueado para {source.name}: {', '.join(pf.blockers)}")

    recipe_sha = _recipe_hash(pf.recipe)
    contract_sha = contract_fingerprint()
    signature = GovernanceLedger.artifact_signature(
        pf.source_hash, recipe_sha, territory.catalog_fingerprint, policy.fingerprint, APP_VERSION, contract_sha,
        rulepack.fingerprint
    )
    # La misma fuente conserva su nombre; fuentes distintas no comparten artefactos,
    # aunque tengan igual nombre o contenido. Invalida cachés del formato anterior.
    source_identity = hashlib.sha256(str(source.resolve()).encode("utf-8")).hexdigest()
    signature = hashlib.sha256(f"integrity-v3|{signature}|{source_identity}".encode()).hexdigest()
    stem = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in source.stem)[:40] or "fuente"
    output_stem = f"{stem}__{source_identity[:24]}_GINF"

    # V6: reanudacion idempotente. Solo reutiliza si todas las huellas coinciden y
    # el artefacto en disco conserva el SHA-256 registrado.
    if resume and ledger:
        cached = ledger.cache_lookup(signature)
        if cached:
            output = Path(cached["output_path"])
            audit_csv = Path(cached.get("audit_path") or "")
            summary_json = Path(cached.get("summary_path") or "")
            lineage_csv = Path(cached.get("lineage_csv") or "")
            lineage_json = lineage_csv.with_suffix(".json") if lineage_csv else outdir / f"{source.stem}_GINF_linaje.json"
            try:
                hashes = json.loads(cached.get("files_sha256") or "{}")
                sidecars_ok = all(
                    p.is_file() and hashes.get(str(p)) == file_sha256(p)
                    for p in (audit_csv, summary_json, lineage_csv, lineage_json)
                )
            except (OSError, ValueError, TypeError):
                sidecars_ok = False
            if output.is_file() and file_sha256(output) == cached["output_sha256"] and sidecars_ok:
                summary = json.loads(summary_json.read_text(encoding="utf-8"))
                archive_text = str(summary.get("source_archive") or "")
                archive = Path(archive_text) if archive_text else None
                archive_ok = bool(
                    archive and archive.exists()
                    and file_sha256(archive) == pf.source_hash
                    and summary.get("preservation_status") == "VERIFICADO"
                )
                if archive_ok:
                    data = read_table(output, sheet_name="datos_estandar")
                    audit = pd.read_csv(audit_csv, encoding="utf-8-sig")
                    ledger.append("FILE_CACHE_HIT", {"source": source.name, "signature": signature,
                                                      "output": str(output)}, run_id=run_id)
                    return ProcessedFile(
                        source, output, audit_csv, summary_json, lineage_csv, lineage_json,
                        pf.fingerprint, summary, pf, data, audit, cached["output_sha256"],
                        recipe_sha, signature, True,
                    )
                ledger.append("FILE_CACHE_REJECTED", {
                    "source": source.name, "signature": signature,
                    "reason": "SOURCE_ARCHIVE_MISSING_OR_INVALID",
                }, run_id=run_id)

    df = read_table(source, sheet_name=pf.recipe.sheet_name or "AUTO")
    result = harmonize_dataframe(
        df, pf.recipe, territory, source_name=source.name,
        runtime_input_crs=pf.runtime_input_crs,
    )
    quality = evaluate_quality(
        result.data, result.provenance, territory,
        manzana_aplica=pf.recipe.manzana_aplica,
        capture_mode="HISTORICAL_EXPORT",
        policy=policy,
    )
    quality.rows, custom_rule_summary, custom_rule_hits = apply_rulepack(result.data, quality.rows, rulepack)
    # Una regla ERROR que no puede asociarse a una fila (p. ej. campo inexistente)
    # es un error de configuracion, no una incidencia de datos. Se bloquea el archivo
    # para impedir que una politica mal escrita parezca haberse aplicado correctamente.
    if not custom_rule_hits.empty and {"row_index", "severity"}.issubset(custom_rule_hits.columns):
        schema_errors = custom_rule_hits[custom_rule_hits["row_index"].isna() & (custom_rule_hits["severity"].astype(str).str.upper() == "ERROR")]
        if not schema_errors.empty:
            codes = sorted(set(schema_errors.get("rule_id", schema_errors.index.astype(str)).astype(str)))
            raise ValueError("RULEPACK_SCHEMA_ERROR: reglas ERROR no evaluables: " + ",".join(codes))
    # Recalcula el conteo de revision despues de reglas de proyecto.
    quality.summary["requieren_revision"] = int((quality.rows["estado"] == "REQUIERE_REVISION").sum())
    quality.summary["custom_rules_v7"] = custom_rule_summary

    contract_report = validate_contract_frame(result.data)
    if not contract_report.ok:
        codes = sorted({x.code for x in contract_report.issues})
        raise ValueError("Contrato de datos V7 incumplido: " + ",".join(codes))

    final_output = outdir / f"{output_stem}.xlsx"
    final_audit = outdir / f"{output_stem}_auditoria.csv"
    final_summary = outdir / f"{output_stem}_resumen.json"
    final_lineage_base = outdir / f"{output_stem}_linaje"
    final_lineage_csv = final_lineage_base.with_suffix(".csv")
    final_lineage_json = final_lineage_base.with_suffix(".json")
    archive_dir = outdir / "fuentes_originales"
    archived_source = archive_dir / f"{source.stem}__{pf.source_hash[:12]}{source.suffix.lower()}"

    metadata = {
        "survey_ginf_version": APP_VERSION,
        "archivo_fuente": source.name,
        "sha256_fuente": pf.source_hash,
        "hoja_fuente": pf.sheet_name,
        "fingerprint_esquema": pf.fingerprint,
        "semantic_signature": pf.semantic_signature,
        "estado_receta": pf.recipe_status,
        "sha256_receta": recipe_sha,
        "crs_xy_fuente_resuelto": pf.runtime_input_crs or "NO_RESUELTO/NO_NECESARIO",
        "catalog_fingerprint": territory.catalog_fingerprint,
        "policy_id": policy.policy_id,
        "policy_version": policy.version,
        "policy_fingerprint": policy.fingerprint,
        "rulepack_id": rulepack.pack_id,
        "rulepack_version": rulepack.version,
        "rulepack_fingerprint": rulepack.fingerprint,
        "review_context_json": json.dumps({
            "policy": asdict(policy), "rulepack": asdict(rulepack),
            "manzana_aplica": pf.recipe.manzana_aplica,
            "catalog_fingerprint": territory.catalog_fingerprint,
        }, ensure_ascii=False, sort_keys=True),
        "contract_fingerprint": contract_sha,
        "control_asterisco": "NO_VERIFICABLE_EN_EXPORT_HISTORICO",
        "run_id": run_id or "SIN_LEDGER",
        "artifact_signature": signature,
        "preservacion_original": "COLUMNAS_EN_SALIDA+HOJA_ORIGINAL+COPIA_BINARIA_SHA256",
        "columnas_originales": len(df.columns),
        "filas_originales": len(df),
        "copia_fuente": str(archived_source),
        "formato_fuente": df.attrs.get("source_format") or source.suffix.lower().lstrip(".").upper(),
        "capa_fuente": df.attrs.get("source_layer") or "NO_APLICA",
        "geometria_fuente": df.attrs.get("geometry_type") or "NO_APLICA",
        "crs_capa_fuente": df.attrs.get("source_crs") or "NO_APLICA",
        "codificacion_dbf": df.attrs.get("dbf_encoding") or "NO_APLICA",
        "componentes_shp_sha256": json.dumps(
            df.attrs.get("shapefile_component_sha256") or {}, sort_keys=True, ensure_ascii=False,
        ),
    }

    lineage = build_lineage(
        pf.recipe, result.provenance, runtime_input_crs=pf.runtime_input_crs,
        source_sha256=pf.source_hash, recipe_sha256=recipe_sha,
        catalog_fingerprint=territory.catalog_fingerprint, policy=policy, run_id=run_id,
    )

    # V6: commit atomico por archivo. Un fallo antes del os.replace no deja un XLSX
    # aparentemente final junto a un resumen incompleto.
    with tempfile.TemporaryDirectory(prefix=f"ginf_{source.stem}_", dir=str(outdir)) as td:
        tmp = Path(td)
        tmp_output = tmp / final_output.name
        tmp_audit = tmp / final_audit.name
        tmp_summary = tmp / final_summary.name
        tmp_lineage_base = tmp / final_lineage_base.name
        tmp_source = tmp / archived_source.name

        # Tres capas de preservacion: columnas orig__ en la hoja estandar, una
        # hoja legible con encabezados originales y una copia binaria verificable.
        shutil.copy2(source, tmp_source)
        archived_sha = file_sha256(tmp_source)
        if archived_sha != pf.source_hash:
            raise IOError(f"La copia de preservacion no coincide con la fuente: {source.name}")
        write_normalized_xlsx(result.data, tmp_output, quality.rows, metadata=metadata, original=df)
        write_safe_csv(quality.rows, tmp_audit, index=False, encoding="utf-8-sig")
        tmp_lineage_csv, tmp_lineage_json = write_lineage(lineage, tmp_lineage_base)
        output_sha = file_sha256(tmp_output)

        summary = dict(quality.summary)
        summary.update({
            "survey_ginf_version": APP_VERSION,
            "source_sha256": pf.source_hash,
            "output_sha256": output_sha,
            "recipe_sha256": recipe_sha,
            "fingerprint": pf.fingerprint,
            "semantic_signature": pf.semantic_signature,
            "recipe_status": pf.recipe_status,
            "runtime_input_crs": pf.runtime_input_crs,
            "preflight_warnings": pf.warnings,
            "run_id": run_id,
            "artifact_signature": signature,
            "policy_fingerprint": policy.fingerprint,
            "rulepack": rulepack.as_dict(),
            "custom_rule_hits": int(len(custom_rule_hits)),
            "custom_rule_errors": int((custom_rule_hits["severity"] == "ERROR").sum()) if not custom_rule_hits.empty else 0,
            "contract_fingerprint": contract_sha,
            "contract_validation": contract_report.as_dict(),
            "lineage_csv": str(final_lineage_csv),
            "preservation_status": "VERIFICADO",
            "original_rows": int(len(df)),
            "original_columns": int(len(df.columns)),
            "source_archive": str(archived_source),
            "source_archive_sha256": archived_sha,
            "source_format": df.attrs.get("source_format") or source.suffix.lower().lstrip(".").upper(),
            "source_layer": df.attrs.get("source_layer"),
            "source_geometry_type": df.attrs.get("geometry_type"),
            "source_crs": df.attrs.get("source_crs"),
            "source_null_geometries": int(df.attrs.get("null_geometries") or 0),
            "dbf_encoding": df.attrs.get("dbf_encoding"),
            "shapefile_components": df.attrs.get("shapefile_components") or [],
            "shapefile_component_sha256": df.attrs.get("shapefile_component_sha256") or {},
        })
        tmp_summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        _atomic_replace(tmp_output, final_output)
        _atomic_replace(tmp_audit, final_audit)
        _atomic_replace(tmp_summary, final_summary)
        _atomic_replace(tmp_lineage_csv, final_lineage_csv)
        _atomic_replace(tmp_lineage_json, final_lineage_json)
        _atomic_replace(tmp_source, archived_source)

    if ledger:
        ledger.cache_record(
            signature=signature, source_sha256=pf.source_hash, recipe_sha256=recipe_sha,
            catalog_fingerprint=territory.catalog_fingerprint, policy_fingerprint=policy.fingerprint,
            app_version=APP_VERSION, output_path=str(final_output), output_sha256=output_sha,
            audit_path=str(final_audit), summary_path=str(final_summary),
            lineage_csv=str(final_lineage_csv), run_id=run_id,
        )
        ledger.append("FILE_PROCESSED", {
            "source": source.name, "source_sha256": pf.source_hash, "output": str(final_output),
            "output_sha256": output_sha, "recipe_sha256": recipe_sha,
            "policy_fingerprint": policy.fingerprint, "rulepack_fingerprint": rulepack.fingerprint,
            "artifact_signature": signature,
            "fingerprint": pf.fingerprint, "summary": summary,
            "source_archive": str(archived_source), "preservation_status": "VERIFICADO",
        }, run_id=run_id)

    return ProcessedFile(
        source, final_output, final_audit, final_summary, final_lineage_csv, final_lineage_json,
        pf.fingerprint, summary, pf, result.data, quality.rows, output_sha, recipe_sha, signature, False,
    )


class BatchCancelled(RuntimeError):
    """Cancelación cooperativa: nunca confirma una entrega parcial."""


def process_batch(
    files: list[str | Path],
    output_dir: str | Path,
    territory: TerritoryResolver,
    recipes: RecipeStore | None = None,
    *,
    require_approved_recipe: bool = True,
    ledger: GovernanceLedger | None = None,
    policy: QualityPolicy | None = None,
    rulepack: RulePack | None = None,
    resume: bool = True,
    workers: int = 1,
    run_id: str | None = None,
    cancel_event: Event | None = None,
    progress: Callable[[dict], None] | None = None,
    union_evidence: Path | None = None,
) -> tuple[Path, Path, pd.DataFrame]:
    """Procesa un lote V7 con cache, reglas declarativas y paralelismo por archivo.

    El trabajo de datos puede ejecutarse en paralelo. El ledger serializa su cadena
    criptografica para mantener una unica historia coherente.
    """
    outdir = Path(output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    identities = [str(Path(path).resolve()).casefold() if os.name == "nt" else str(Path(path).resolve()) for path in files]
    if len(set(identities)) != len(identities):
        raise ValueError("El lote contiene la misma fuente más de una vez")
    policy = policy or QualityPolicy()
    rulepack = rulepack or RulePack()
    workers = max(1, int(workers or 1))
    ledger = ledger or GovernanceLedger(outdir / ".survey_ginf" / "control_v7.sqlite")
    run_id = ledger.start_run(APP_VERSION, territory.catalog_fingerprint, len(files), run_id=run_id)
    ledger.append("POLICY_BOUND", policy.as_dict(), run_id=run_id)
    ledger.append("RULEPACK_BOUND", rulepack.as_dict(), run_id=run_id)
    ledger.append("EXECUTION_PLAN", {"workers": workers, "resume": bool(resume), "files": len(files)}, run_id=run_id)

    rows: list[dict[str, object]] = []
    review_items: list[tuple] = []

    def check_cancel():
        if cancel_event is not None and cancel_event.is_set():
            raise BatchCancelled("Lote cancelado; se conserva la entrega anterior")

    def report(completed: int, phase: str, filename: str = ""):
        if progress:
            progress({"completed": completed, "total": len(files), "phase": phase, "file": filename, "run_id": run_id})

    def one(source: str | Path):
        p = Path(source)
        try:
            check_cancel()
            res = process_file(
                p, outdir, territory, recipes=recipes,
                require_approved_recipe=require_approved_recipe,
                ledger=ledger, run_id=run_id, policy=policy, rulepack=rulepack, resume=resume,
            )
            check_cancel()
            spatial = export_point_shapefile(res.data, res.audit, outdir, res.output.stem)
            summary_custom = res.summary.get("custom_rules_v7") or {}
            row = {
                "run_id": run_id, "archivo": p.name, "estado_lote": "REUTILIZADO_CACHE" if res.cache_hit else "PROCESADO",
                "fingerprint": res.fingerprint, "registros": res.summary.get("registros", 0),
                "requieren_revision": res.summary.get("requieren_revision", 0),
                "brecha_historica": res.summary.get("estandarizados_con_brecha_historica", 0),
                "conforme_datos_no_verificable": res.summary.get("conformes_datos_no_verificables_origen", 0),
                "quality_score_promedio": (res.summary.get("anomalias_v7") or res.summary.get("anomalias_v6") or {}).get("quality_score_promedio", 0),
                "custom_rule_errors": int(summary_custom.get("errors", 0)),
                "source_sha256": res.preflight.source_hash, "recipe_sha256": res.recipe_sha256,
                "policy_fingerprint": policy.fingerprint, "rulepack_fingerprint": rulepack.fingerprint,
                "artifact_signature": res.artifact_signature, "output_sha256": res.output_sha256,
                "salida": str(res.output), "linaje": str(res.lineage_csv),
                "capa_shp": str(spatial.shp), "capa_shp_zip": str(spatial.zip_path),
                "geometrias": spatial.geometries, "sin_geometria": spatial.null_geometries,
                "truncamientos_dbf": int(sum(spatial.truncations.values())),
                "fuente_preservada": str(res.summary.get("source_archive", "")),
                "preservacion": str(res.summary.get("preservation_status", "")), "error": "",
            }
            # No retener los DataFrames completos de todos los archivos hasta el fin
            # del lote. La cola relee cada artefacto de forma secuencial y conserva
            # únicamente las filas que requieren revisión.
            review = (p, None, None, res.output, res.output_sha256,
                      res.preflight.source_hash, run_id, res.audit_csv)
            return row, review
        except BatchCancelled:
            raise
        except Exception as exc:
            ledger.append("FILE_BLOCKED", {"source": p.name, "error": str(exc)}, run_id=run_id)
            row = {
                "run_id": run_id, "archivo": p.name, "estado_lote": "BLOQUEADO/ERROR", "fingerprint": "",
                "registros": 0, "requieren_revision": 0, "brecha_historica": 0,
                "conforme_datos_no_verificable": 0, "quality_score_promedio": 0, "custom_rule_errors": 0,
                "source_sha256": file_sha256(p) if p.exists() else "", "recipe_sha256": "",
                "policy_fingerprint": policy.fingerprint, "rulepack_fingerprint": rulepack.fingerprint,
                "artifact_signature": "", "output_sha256": "", "salida": "", "linaje": "",
                "capa_shp": "", "capa_shp_zip": "", "geometrias": 0, "sin_geometria": 0,
                "truncamientos_dbf": 0,
                "fuente_preservada": "", "preservacion": "NO_GENERADA", "error": str(exc),
            }
            return row, None

    results = []
    report(0, "PROCESSING")
    try:
        if workers == 1:
            for source in files:
                check_cancel()
                results.append(one(source))
                report(len(results), "PROCESSING", Path(source).name)
        else:
            # Como máximo workers archivos en vuelo; no se encola todo el lote.
            pending_sources = iter(files)
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="survey-ginf") as ex:
                futures = {}
                for source in pending_sources:
                    check_cancel()
                    futures[ex.submit(one, source)] = source
                    if len(futures) == workers:
                        break
                while futures:
                    check_cancel()
                    done, _ = wait(futures, return_when=FIRST_COMPLETED)
                    for future in done:
                        source = futures.pop(future)
                        results.append(future.result())
                        report(len(results), "PROCESSING", Path(source).name)
                    for _ in range(workers - len(futures)):
                        check_cancel()
                        source = next(pending_sources, None)
                        if source is None:
                            break
                        futures[ex.submit(one, source)] = source
        check_cancel()
    except BatchCancelled:
        ledger.finish_run(run_id, status="CANCELLED", processed=len(results), blocked=0)
        (outdir / "CANCELLED_RUN.json").write_text(json.dumps({"run_id": run_id, "completed": len(results), "total": len(files)}), encoding="utf-8")
        report(len(results), "CANCELLED")
        raise
    report(len(results), "FINALIZING")
    # Orden estable del manifiesto aunque la ejecucion haya sido concurrente.
    results.sort(key=lambda x: str(x[0].get("archivo", "")).casefold())
    for row, review in results:
        rows.append(row)
        if review is not None: review_items.append(review)

    manifest = pd.DataFrame(rows)
    csv_path = outdir / "RESUMEN_LOTE_GINF.csv"
    json_path = outdir / "MANIFIESTO_LOTE_GINF.json"
    review_path = write_review_queue(review_items, outdir)
    write_safe_csv(manifest, csv_path, index=False, encoding="utf-8-sig")
    definitive_output = outdir / "ENTREGA_FINAL_GINF"
    delivery_index = definitive_output / "INDICE_ENTREGA_GINF.json"
    payload = {
        "survey_ginf_version": APP_VERSION, "run_id": run_id, "archivos": len(rows), "workers": workers,
        "procesados": sum(1 for r in rows if r["estado_lote"] in {"PROCESADO", "REUTILIZADO_CACHE"}),
        "cache_hits": sum(1 for r in rows if r["estado_lote"] == "REUTILIZADO_CACHE"),
        "bloqueados_error": sum(1 for r in rows if r["estado_lote"] == "BLOQUEADO/ERROR"),
        "catalog_fingerprint": territory.catalog_fingerprint, "policy": policy.as_dict(),
        "rulepack": rulepack.as_dict(), "review_queue": str(review_path), "ledger": str(ledger.path),
        "definitive_output": str(definitive_output), "delivery_index": str(delivery_index),
        "spatial_format": "ESRI Shapefile", "spatial_crs": "EPSG:9377",
        "resultados": rows,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest_sha = file_sha256(json_path)
    processed = int(payload["procesados"]); blocked = int(payload["bloqueados_error"])
    target_status = "COMPLETED" if blocked == 0 else "COMPLETED_WITH_BLOCKERS"
    delivery = definitive_output

    def seal_current_state() -> None:
        nonlocal delivery
        delivery, _ = build_final_delivery(outdir, payload)
        if union_evidence is not None and blocked == 0:
            from .table_union import attach_evidence
            attach_evidence(union_evidence, delivery)
        delivery_attestation = attest_delivery(delivery, payload, actor="survey-ginf-batch")
        run_attestation = attest_run(outdir, actor="survey-ginf-batch")
        delivery_check = verify_attestation(delivery_attestation)
        run_check = verify_attestation(run_attestation)
        failures = list(delivery_check["failures"]) + list(run_check["failures"])
        if failures:
            raise IOError("ATTESTATION_VERIFICATION_FAILED: " + ";".join(failures))

    try:
        ledger.export_jsonl(outdir / "BITACORA_GINF.jsonl")
        write_metrics(json_path, outdir)
        generate_html_report(outdir)
        # Primera barrera: la entrega física y ambos sellos deben existir y verificarse
        # antes de que la corrida pueda abandonar RUNNING.
        seal_current_state()
        ledger.finish_run(
            run_id, status=target_status, processed=processed, blocked=blocked,
            manifest_path=str(json_path), manifest_sha256=manifest_sha,
        )
        # El cierre modifica la bitácora. Se exporta y sella de nuevo para que la
        # entrega definitiva contenga también el evento RUN_FINISHED.
        ledger.export_jsonl(outdir / "BITACORA_GINF.jsonl")
        seal_current_state()
    except Exception:
        (outdir / "ATTESTATION_GINF.json").unlink(missing_ok=True)
        (delivery / "ATTESTATION_GINF.json").unlink(missing_ok=True)
        try:
            ledger.finish_run(
                run_id, status="FINALIZATION_FAILED", processed=processed, blocked=blocked,
                manifest_path=str(json_path), manifest_sha256=manifest_sha,
            )
        except Exception:
            pass
        raise
    report(len(results), "COMPLETED")
    return csv_path, json_path, manifest
