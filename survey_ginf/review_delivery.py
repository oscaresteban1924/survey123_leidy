"""Entrega nueva e independiente a partir de una revisión aplicada y verificada."""
from pathlib import Path
import json
import shutil
import uuid

import pandas as pd

from .attestation import attest_delivery, attest_run, verify_attestation
from .governance import GovernanceLedger
from .custom_rules import CustomRule, RulePack, evaluate_rulepack
from .io_utils import file_sha256, write_safe_csv
from .metrics import write_metrics
from .reporting import generate_html_report
from .review import write_review_queue
from .review_control import _verified_packet
from .approval import verify_approval
from .schema import APP_VERSION
from .spatial_export import build_final_delivery, export_point_shapefile


def _copy_verified(source: Path, target: Path, expected: str) -> None:
    if not expected or file_sha256(source) != expected:
        raise ValueError(f"Artefacto de revisión alterado: {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    if file_sha256(target) != expected:
        raise ValueError(f"Copia de revisión alterada: {source.name}")


def build_review_delivery(packet_dir: Path, executions_dir: Path, ledger: GovernanceLedger) -> Path:
    packet_dir = Path(packet_dir).resolve()
    packet, manifest_sha, _ = _verified_packet(packet_dir)
    approval = verify_approval(packet_dir / "REVIEW_APPROVAL.json", subject_type="REVIEW_PACKET",
                               subject_id=packet["packet_id"], subject_sha256=manifest_sha,
                               proposer=packet["proposer"], require_separation=True)
    if not approval.ok:
        raise ValueError(f"Aprobación de revisión inválida: {approval.reason}")
    completed = packet_dir / "DELIVERY_RECEIPT.json"
    if completed.exists():
        saved = json.loads(completed.read_text(encoding="utf-8"))
        out = Path(saved["run_dir"])
        if out.resolve().parent != Path(executions_dir).resolve():
            raise ValueError("Entrega fuera del directorio de ejecuciones")
        if (file_sha256(out / "MANIFIESTO_LOTE_GINF.json") == saved["manifest_sha256"]
                and verify_attestation(out / "ENTREGA_FINAL_GINF" / "ATTESTATION_GINF.json")["ok"]):
            return out
        raise ValueError("La entrega revisada existente cambió; no se sobrescribe")

    context = json.loads((packet_dir / "DELIVERY_CONTEXT.json").read_text(encoding="utf-8"))
    base_dir = Path(context["base_run_dir"])
    base_manifest = base_dir / "MANIFIESTO_LOTE_GINF.json"
    if file_sha256(base_manifest) != context["base_manifest_sha256"]:
        raise ValueError("El manifiesto de la entrega base cambió")
    if not verify_attestation(base_dir / "ENTREGA_FINAL_GINF" / "ATTESTATION_GINF.json")["ok"]:
        raise ValueError("La entrega base no conserva su integridad")
    base = json.loads(base_manifest.read_text(encoding="utf-8"))
    sealed_run = json.loads((base_dir / "ATTESTATION_GINF.json").read_text(encoding="utf-8"))
    applied = json.loads((packet_dir / "APPLY_RECEIPT.json").read_text(encoding="utf-8"))
    if applied["packet_id"] != packet["packet_id"] or applied["approval"] != approval.approval:
        raise ValueError("El recibo no corresponde al paquete aprobado")
    receipt_path = Path(applied["receipt_json"])
    if packet_dir not in receipt_path.resolve().parents or file_sha256(receipt_path) != applied["receipt_json_sha256"]:
        raise ValueError("El recibo aplicado cambió o está fuera del paquete")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt["queue_sha256"] != packet["queue_snapshot_sha256"]:
        raise ValueError("El recibo no corresponde a la cola aprobada")
    replacements = {}
    for output, digest in receipt["outputs_sha256"].items():
        path = Path(output)
        if packet_dir not in path.resolve().parents or file_sha256(path) != digest:
            raise ValueError("La salida revisada cambió o está fuera del paquete")
        meta = pd.read_excel(path, sheet_name="metadatos", keep_default_na=False)
        metadata = dict(zip(meta.iloc[:, 0], meta.iloc[:, 1]))
        replacements[str(Path(metadata["base_output"]).resolve())] = (path, digest)
    available = {str(Path(r["salida"]).resolve()) for r in base["resultados"] if r.get("salida")}
    if not replacements or not set(replacements).issubset(available):
        raise ValueError("La revisión no pertenece a la entrega base")

    run_id = str(uuid.uuid4())
    out = Path(executions_dir) / run_id
    out.mkdir(parents=True)
    ledger.start_run(APP_VERSION, base["catalog_fingerprint"], len(base["resultados"]), run_id=run_id)
    rows, review_items = [], []
    try:
        for original_row in base["resultados"]:
            row = dict(original_row, run_id=run_id)
            if row["estado_lote"] not in {"PROCESADO", "REUTILIZADO_CACHE"}:
                rows.append(row)
                continue
            old_path = Path(row["salida"])
            source, digest = replacements.get(str(old_path.resolve()), (old_path, row["output_sha256"]))
            output = out / old_path.name
            _copy_verified(source, output, digest)
            archive = out / "fuentes_originales" / Path(row["fuente_preservada"]).name
            _copy_verified(Path(row["fuente_preservada"]), archive, row["source_sha256"])
            data = pd.read_excel(output, sheet_name="datos_estandar", dtype=object, keep_default_na=False, na_values=[""])
            audit = pd.read_excel(output, sheet_name="auditoria", keep_default_na=False)
            spatial = export_point_shapefile(data, audit, out, output.stem)
            audit_path = output.with_name(output.stem + "_auditoria.csv")
            write_safe_csv(audit, audit_path, index=False, encoding="utf-8-sig")
            state = audit["estado"].astype(str)
            meta = pd.read_excel(output, sheet_name="metadatos", keep_default_na=False)
            metadata = dict(zip(meta.iloc[:, 0], meta.iloc[:, 1]))
            context_json = metadata.get("review_context_json")
            rule_errors = row.get("custom_rule_errors", 0)
            if context_json:
                raw = json.loads(context_json)["rulepack"]
                raw["rules"] = tuple(CustomRule(**rule) for rule in raw["rules"])
                hits = evaluate_rulepack(data, RulePack(**raw))
                rule_errors = int(hits["severity"].eq("ERROR").sum())
            lineage = ""
            if row.get("linaje") and Path(row["linaje"]).is_file():
                lineage_file = out / (output.stem + "_linaje_base.csv")
                lineage_source = Path(row["linaje"]).resolve()
                relative = lineage_source.relative_to(base_dir.resolve()).as_posix()
                _copy_verified(lineage_source, lineage_file, sealed_run["files_sha256"].get(relative, ""))
                lineage = str(lineage_file)
            row.update(estado_lote="PROCESADO", salida=str(output), output_sha256=digest,
                       fuente_preservada=str(archive), capa_shp=str(spatial.shp), capa_shp_zip=str(spatial.zip_path),
                       geometrias=spatial.geometries, sin_geometria=spatial.null_geometries,
                       truncamientos_dbf=int(sum(spatial.truncations.values())),
                       registros=len(data), requieren_revision=int(state.eq("REQUIERE_REVISION").sum()),
                       quality_score_promedio=float(pd.to_numeric(audit["quality_score"], errors="coerce").mean()),
                       linaje=lineage, artifact_signature="", lineage_kind="BASE_PLUS_APPROVED_REVIEW",
                       brecha_historica=int(state.eq("ESTANDARIZADO_BRECHA_HIST").sum()),
                       conforme_datos_no_verificable=int(state.eq("CONFORME_DATOS_NO_VERIFICABLE_ORIGEN").sum()),
                       custom_rule_errors=rule_errors,
                       revision_packet_id=applied["packet_id"], base_output_sha256=original_row["output_sha256"])
            rows.append(row)
            review_items.append((Path(row["archivo"]), None, None, output, digest,
                                 row["source_sha256"], run_id, audit_path))
        queue = write_review_queue(review_items, out)
        for name in ("REVIEW_MANIFEST.json", "REVIEW_APPROVAL.json", "REVIEW_DIFF.csv", "APPLY_RECEIPT.json", "COLA_REVISION_SNAPSHOT.xlsx"):
            shutil.copy2(packet_dir / name, out / name)
        shutil.copy2(receipt_path, out / "REVISION_APLICADA.json")
        shutil.copy2(base_manifest, out / "MANIFIESTO_BASE.json")
        payload = dict(base, survey_ginf_version=APP_VERSION, run_id=run_id, base_run_id=base["run_id"],
                       review_packet_id=applied["packet_id"], resultados=rows, cache_hits=0, workers=1,
                       review_queue=str(queue), ledger=str(ledger.path),
                       definitive_output=str(out / "ENTREGA_FINAL_GINF"),
                       delivery_index=str(out / "ENTREGA_FINAL_GINF" / "INDICE_ENTREGA_GINF.json"))
        manifest = out / "MANIFIESTO_LOTE_GINF.json"
        manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        write_safe_csv(pd.DataFrame(rows), out / "RESUMEN_LOTE_GINF.csv", index=False, encoding="utf-8-sig")
        write_metrics(manifest, out)
        generate_html_report(out)
        ledger.append("REVIEW_DELIVERY_CREATED", {"packet_id": applied["packet_id"], "base_run_id": base["run_id"]}, run_id=run_id)
        def seal():
            ledger.export_jsonl(out / "BITACORA_GINF.jsonl")
            delivery, _ = build_final_delivery(out, payload)
            for stamp in (attest_delivery(delivery, payload), attest_run(out)):
                if not verify_attestation(stamp)["ok"]:
                    raise ValueError("No se pudo verificar la nueva entrega")
        seal()
        ledger.finish_run(run_id, status="COMPLETED" if not payload["bloqueados_error"] else "COMPLETED_WITH_BLOCKERS",
                          processed=payload["procesados"], blocked=payload["bloqueados_error"],
                          manifest_path=str(manifest), manifest_sha256=file_sha256(manifest))
        seal()
        temporary = completed.with_suffix(".tmp")
        temporary.write_text(json.dumps({"run_dir": str(out), "manifest_sha256": file_sha256(manifest),
                                         "packet_id": applied["packet_id"]}), encoding="utf-8")
        temporary.replace(completed)
        return out
    except Exception:
        (out / "ATTESTATION_GINF.json").unlink(missing_ok=True)
        (out / "ENTREGA_FINAL_GINF" / "ATTESTATION_GINF.json").unlink(missing_ok=True)
        ledger.finish_run(run_id, status="FINALIZATION_FAILED", processed=0, blocked=0)
        raise
