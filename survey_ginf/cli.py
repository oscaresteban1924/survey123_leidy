from __future__ import annotations

import argparse
from pathlib import Path
import getpass
import json
import sys
import os

from .arcgis_service import Survey123Service
from .attestation import attest_run, verify_attestation
from .batch import process_batch
from .compatibility import scan_xlsform
from .contract import validate_file as validate_contract_file, write_contract
from .custom_rules import load_rulepack
from .detector import detect_mapping, schema_fingerprint, semantic_signature
from .governance import GovernanceLedger
from .inventory import write_structure_inventory
from .io_utils import read_table
from .metrics import write_metrics
from .policy import load_policy
from .portfolio import scan_survey_portfolio
from .preflight import write_preflight_report
from .recipes import RecipeStore
from .release import approve_release_candidate, verify_release_candidate
from .reporting import generate_html_report
from .review import apply_review_queue
from .review_control import approve_review_packet, apply_review_packet, prepare_review_packet
from .snapshot import compare_snapshots, freeze_project
from .territory import TerritoryResolver
from .workspace import SurveyProject
from .xlsform import patch_xlsform


def _territory(args) -> TerritoryResolver:
    return TerritoryResolver(getattr(args, "comunas", None), getattr(args, "barrios", None), getattr(args, "barrios_csv", None))


def _policy(args):
    return load_policy(getattr(args, "policy", None))


def _rulepack(args):
    return load_rulepack(getattr(args, "rules", None))


def _add_catalog_args(p):
    p.add_argument("--comunas", help="Override administrativo de COMUNA.xlsx; si se omite usa el catálogo integrado")
    p.add_argument("--barrios", help="Override administrativo de barrios.xlsx; si se omite usa el catálogo integrado")
    p.add_argument("--barrios-csv", help="CSV barrios/veredas opcional para override administrativo")


def _add_policy_arg(p):
    p.add_argument("--policy", help="Politica TOML V7; si se omite usa defaults conservadores")


def _add_rules_arg(p):
    p.add_argument("--rules", help="Rule pack TOML opcional para reglas adicionales del proyecto")


def _add_arcgis_auth(p):
    p.add_argument("--portal", default="https://www.arcgis.com")
    p.add_argument("--profile", help="Perfil ArcGIS API for Python")
    p.add_argument("--username", help="Usuario; la contrasena se solicita de forma interactiva")


def _connect_service(args) -> Survey123Service:
    svc = Survey123Service()
    if args.profile:
        svc.connect(portal_url=args.portal, profile=args.profile)
    elif args.username:
        password = getpass.getpass("Contrasena ArcGIS: ")
        svc.connect(portal_url=args.portal, username=args.username, password=password)
    else:
        raise ValueError("Use --profile o --username para autenticarse")
    return svc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="survey-ginf", description="Survey GINF V7.2 - plataforma institucional de normalizacion, control de cambios y Survey123")
    sub = p.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("inventory", help="Inventariar estructuras y evidencia de mapping")
    _add_catalog_args(inv); inv.add_argument("--out", required=True); inv.add_argument("files", nargs="+")

    pre = sub.add_parser("preflight", help="Prevalidar lote sin escribir datasets normalizados")
    _add_catalog_args(pre); _add_policy_arg(pre); pre.add_argument("--out", required=True); pre.add_argument("--allow-unapproved", action="store_true"); pre.add_argument("files", nargs="+")

    norm = sub.add_parser("normalize", help="Normalizar lote seguro, atomico, reanudable y paralelo")
    _add_catalog_args(norm); _add_policy_arg(norm); _add_rules_arg(norm)
    norm.add_argument("--out", required=True); norm.add_argument("--allow-unapproved", action="store_true")
    norm.add_argument("--no-resume", action="store_true"); norm.add_argument("--workers", type=int, default=1, help="Archivos simultaneos; use 1 para maxima conservacion de recursos")
    norm.add_argument("files", nargs="+")

    appr = sub.add_parser("approve-recipe", help="Aprobar explicitamente la deteccion de una estructura")
    _add_catalog_args(appr); appr.add_argument("--out", required=True); appr.add_argument("--file", required=True)
    appr.add_argument("--yes-i-reviewed", action="store_true")
    appr.add_argument("--actor", required=True, help="Persona que revisó y aprueba la receta")
    appr.add_argument("--note", required=True, help="Justificación de la aprobación")

    led = sub.add_parser("ledger-verify", help="Verificar cadena SHA-256 de la bitacora")
    led.add_argument("--out", required=True)

    cs = sub.add_parser("compat-scan", help="Gate estatico de compatibilidad Survey123 2026")
    cs.add_argument("--xlsform", required=True); cs.add_argument("--capture-target", choices=["HYBRID", "MOBILE", "WEB"], default="HYBRID"); cs.add_argument("--public", action="store_true")

    cv = sub.add_parser("contract-validate", help="Validar dataset contra contrato DE-GINF-018 10.4")
    cv.add_argument("--file", required=True); cv.add_argument("--sheet", default="datos_estandar")
    ce = sub.add_parser("contract-export", help="Exportar contrato de datos JSON Schema V7")
    ce.add_argument("--output", required=True)

    patch = sub.add_parser("patch-xlsform", help="Generar XLSForm estandarizado local, sin ArcGIS")
    _add_catalog_args(patch); patch.add_argument("--source", required=True); patch.add_argument("--output", required=True)
    patch.add_argument("--media", required=True); patch.add_argument("--scripts", required=True)
    patch.add_argument("--capture-target", choices=["HYBRID", "MOBILE", "WEB"], default="HYBRID")
    patch.add_argument("--public", action="store_true"); patch.add_argument("--gps-threshold", type=float); patch.add_argument("--gps-block", action="store_true"); patch.add_argument("--manzana-aplica", action="store_true")

    # V7 maker-checker para revision humana.
    rprep = sub.add_parser("review-propose", help="Congelar decisiones de revision y generar diff inmutable")
    rprep.add_argument("--queue", required=True); rprep.add_argument("--out", required=True); rprep.add_argument("--proposer", required=True); rprep.add_argument("--note", default="")
    rapp = sub.add_parser("review-approve", help="Aprobar paquete de revision con control dual")
    rapp.add_argument("--packet", required=True); rapp.add_argument("--approver", required=True); rapp.add_argument("--note", required=True); rapp.add_argument("--allow-same-actor", action="store_true")
    rappl = sub.add_parser("review-apply-packet", help="Aplicar solo un paquete de revision aprobado")
    _add_catalog_args(rappl); _add_policy_arg(rappl); rappl.add_argument("--packet", required=True); rappl.add_argument("--actor"); rappl.add_argument("--allow-same-actor", action="store_true")
    # Modo heredado, disponible para compatibilidad pero no recomendado.
    review = sub.add_parser("review-apply", help="LEGACY/BREAK-GLASS: aplicar cola directamente, sin maker-checker")
    _add_catalog_args(review); _add_policy_arg(review); review.add_argument("--queue", required=True); review.add_argument("--actor")
    review.add_argument("--unsafe-legacy", action="store_true"); review.add_argument("--override-reason")

    report = sub.add_parser("report", help="Generar reporte ejecutivo HTML desde un lote")
    report.add_argument("--out", required=True); report.add_argument("--output")
    met = sub.add_parser("metrics", help="Exportar metricas JSON y formato Prometheus")
    met.add_argument("--manifest", required=True); met.add_argument("--out", required=True)
    att = sub.add_parser("attest", help="Sellar criptograficamente artefactos de una ejecucion")
    att.add_argument("--out", required=True); att.add_argument("--actor", default=getpass.getuser())
    atv = sub.add_parser("attest-verify", help="Verificar una atestacion V7 y todos sus artefactos")
    atv.add_argument("--attestation", required=True)

    pi = sub.add_parser("project-init", help="Crear workspace institucional reproducible")
    _add_catalog_args(pi); _add_policy_arg(pi); _add_rules_arg(pi); pi.add_argument("--project", required=True)
    pd = sub.add_parser("project-doctor", help="Verificar hashes y consistencia de un workspace")
    pd.add_argument("--project", required=True)
    pa = sub.add_parser("project-add", help="Registrar inputs en un workspace")
    pa.add_argument("--project", required=True); pa.add_argument("--copy", action="store_true"); pa.add_argument("files", nargs="+")
    pfz = sub.add_parser("project-freeze", help="Congelar una fotografia criptografica del proyecto")
    pfz.add_argument("--project", required=True); pfz.add_argument("--output")
    pdi = sub.add_parser("project-diff", help="Comparar dos snapshots de proyecto")
    pdi.add_argument("--a", required=True); pdi.add_argument("--b", required=True)

    port = sub.add_parser("portfolio-scan", help="Inventariar todos los Survey123 accesibles y ejecutar preflight sin mutaciones")
    _add_catalog_args(port); _add_arcgis_auth(port); port.add_argument("--out", required=True)
    port.add_argument("--item-id", action="append", dest="item_ids"); port.add_argument("--capture-target", choices=["HYBRID","MOBILE","WEB"], default="HYBRID")
    port.add_argument("--public", action="store_true"); port.add_argument("--gps-threshold", type=float); port.add_argument("--gps-block", action="store_true"); port.add_argument("--manzana-aplica", action="store_true")

    rp = sub.add_parser("release-prepare", help="Crear Release Candidate Survey123 sin mutar ArcGIS")
    _add_catalog_args(rp); _add_arcgis_auth(rp); rp.add_argument("--source-item-id", required=True); rp.add_argument("--out", required=True)
    rp.add_argument("--capture-profile", choices=["new", "historical"], default="new", help="new exige controles prospectivos; historical conserva el perfil de compatibilidad")
    rp.add_argument("--prepared-by", default=getpass.getuser()); rp.add_argument("--capture-target", choices=["HYBRID", "MOBILE", "WEB"], default="HYBRID")
    rp.add_argument("--public", action="store_true"); rp.add_argument("--gps-threshold", type=float); rp.add_argument("--gps-block", action="store_true"); rp.add_argument("--manzana-aplica", action="store_true")
    rv = sub.add_parser("release-verify", help="Verificar hashes y bloqueadores de Release Candidate")
    rv.add_argument("--candidate", required=True)
    ra = sub.add_parser("release-approve", help="Aprobar Release Candidate antes de publicar")
    ra.add_argument("--candidate", required=True); ra.add_argument("--approver", required=True); ra.add_argument("--note", required=True); ra.add_argument("--allow-same-actor", action="store_true")
    pub = sub.add_parser("release-publish", help="Publicar exactamente un Release Candidate aprobado")
    _add_arcgis_auth(pub); pub.add_argument("--candidate", required=True); pub.add_argument("--title"); pub.add_argument("--folder"); pub.add_argument("--allow-duplicate", action="store_true")
    pub.add_argument("--emergency-unapproved", action="store_true"); pub.add_argument("--override-reason", help="Justificación break-glass")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.cmd == "ledger-verify":
        result = GovernanceLedger(Path(args.out) / ".survey_ginf" / "control_v7.sqlite").verify(); print(result); return 0 if result.ok else 2
    if args.cmd == "compat-scan":
        result = scan_xlsform(args.xlsform, target=args.capture_target, public=args.public); print(result.as_dict()); return 0 if result.ok else 2
    if args.cmd == "contract-validate":
        result = validate_contract_file(args.file, sheet_name=args.sheet); print(result.as_dict()); return 0 if result.ok else 2
    if args.cmd == "contract-export": print(write_contract(args.output)); return 0
    if args.cmd == "report": print(generate_html_report(args.out, args.output)); return 0
    if args.cmd == "metrics": print(write_metrics(args.manifest, args.out)); return 0
    if args.cmd == "attest": print(attest_run(args.out, actor=args.actor)); return 0
    if args.cmd == "attest-verify":
        r = verify_attestation(args.attestation); print(r); return 0 if r["ok"] else 2
    if args.cmd == "project-init":
        prj = SurveyProject.init(args.project, comunas=args.comunas, barrios=args.barrios, barrios_csv=args.barrios_csv, policy=args.policy, rules=args.rules); print(prj.project_file); return 0
    if args.cmd == "project-doctor":
        r = SurveyProject(args.project).validate(); print(r); return 0 if r.ok else 2
    if args.cmd == "project-add":
        prj = SurveyProject(args.project); prj.register_inputs(args.files, copy_into_project=args.copy); print(prj.project_file); return 0
    if args.cmd == "project-freeze": print(freeze_project(args.project, args.output)); return 0
    if args.cmd == "project-diff": print(json.dumps(compare_snapshots(args.a, args.b), ensure_ascii=False, indent=2)); return 0
    if args.cmd == "review-propose":
        r = prepare_review_packet(args.queue, args.out, proposer=args.proposer, note=args.note); print(r.manifest_path); return 0 if r.status == "READY_FOR_APPROVAL" else 2
    if args.cmd == "review-approve": print(approve_review_packet(args.packet, approver=args.approver, note=args.note, allow_same_actor=args.allow_same_actor)); return 0
    if args.cmd == "release-verify":
        result = verify_release_candidate(args.candidate); print(result); return 0 if result["ok"] else 2
    if args.cmd == "release-approve": print(approve_release_candidate(args.candidate, approver=args.approver, note=args.note, require_separation=not args.allow_same_actor)); return 0
    if args.cmd == "release-publish":
        if args.emergency_unapproved:
            if os.environ.get("SURVEY_GINF_BREAK_GLASS") != "I_ACCEPT_UNAPPROVED_PUBLICATION":
                print("ERROR: break-glass bloqueado. Defina SURVEY_GINF_BREAK_GLASS=I_ACCEPT_UNAPPROVED_PUBLICATION solo bajo procedimiento de emergencia.", file=sys.stderr)
                return 2
            if not (args.override_reason or "").strip() or len(args.override_reason.strip()) < 20:
                print("ERROR: --override-reason debe documentar la emergencia (mínimo 20 caracteres).", file=sys.stderr)
                return 2
        svc = _connect_service(args)
        receipt = svc.publish_release_candidate(args.candidate, new_title=args.title, folder=args.folder, allow_duplicate=args.allow_duplicate,
                                                require_approval=not args.emergency_unapproved, emergency_override_reason=args.override_reason)
        print(receipt.receipt_path); return 0

    territory = _territory(args)
    out = Path(args.out) if hasattr(args, "out") else None
    store = RecipeStore(out / ".survey_ginf_recipes") if out else None

    if args.cmd == "portfolio-scan":
        svc = _connect_service(args)
        csv, _, frame = scan_survey_portfolio(svc, territory, args.out, item_ids=args.item_ids, manzana_aplica=args.manzana_aplica,
                                              use_js_projection=not args.public, gps_accuracy_threshold=args.gps_threshold,
                                              gps_accuracy_block=args.gps_block, capture_target=args.capture_target)
        print(csv); return 0 if frame.empty or not (frame["status"] == "ERROR").any() else 2
    if args.cmd == "inventory":
        paths = write_structure_inventory(args.files, out, recipes=store, territory=territory); print(paths[0]); return 0
    if args.cmd == "preflight":
        csv, _, frame = write_preflight_report(args.files, out, territory, recipes=store, require_approved_recipe=not args.allow_unapproved)
        print(csv); return 0 if not (frame["estado"] != "LISTO").any() else 2
    if args.cmd == "normalize":
        csv, _, frame = process_batch(args.files, out, territory, recipes=store, require_approved_recipe=not args.allow_unapproved,
                                      policy=_policy(args), rulepack=_rulepack(args), resume=not args.no_resume, workers=args.workers)
        print(csv); return 0 if not (frame["estado_lote"] == "BLOQUEADO/ERROR").any() else 2
    if args.cmd == "approve-recipe":
        if not args.yes_i_reviewed:
            print("ERROR: use --yes-i-reviewed solo despues de revisar la deteccion.", file=sys.stderr); return 2
        df = read_table(args.file); det = detect_mapping(df); fp = schema_fingerprint(df.columns)
        path = store.save(fp, det.recipe, approved=True, semantic_signature=semantic_signature(df), catalog_fingerprint=territory.catalog_fingerprint, confidence=det.confidence, notes=det.notes, approved_by=args.actor, approval_note=args.note)
        ledger = GovernanceLedger(out / ".survey_ginf" / "control_v7.sqlite"); rec = store.load_record(fp)
        ledger.append("RECIPE_APPROVED_CLI", {"fingerprint": fp, "recipe_sha256": rec.recipe_sha256 if rec else None, "file": args.file, "note": args.note}, actor=args.actor); print(path); return 0
    if args.cmd == "patch-xlsform":
        report = patch_xlsform(args.source, args.output, territory, args.media, args.scripts, manzana_aplica=args.manzana_aplica, use_js_projection=not args.public, gps_accuracy_threshold=args.gps_threshold, gps_accuracy_block=args.gps_block, capture_target=args.capture_target)
        print("BLOCKERS=", report.blockers); print("WARNINGS=", report.warnings + report.compatibility_notes); return 0 if not report.blockers else 2
    if args.cmd == "review-apply":
        if not args.unsafe_legacy or os.environ.get("SURVEY_GINF_BREAK_GLASS") != "I_ACCEPT_LEGACY_REVIEW":
            print("ERROR: review-apply legacy está bloqueado. Use review-propose -> review-approve -> review-apply-packet.", file=sys.stderr)
            return 2
        if not (args.override_reason or "").strip() or len(args.override_reason.strip()) < 20:
            print("ERROR: --override-reason debe documentar la emergencia (mínimo 20 caracteres).", file=sys.stderr)
            return 2
        queue = Path(args.queue); ledger = GovernanceLedger(queue.parent / ".survey_ginf" / "control_v7.sqlite")
        ledger.append("BREAK_GLASS_LEGACY_REVIEW", {"queue": str(queue), "reason": args.override_reason}, actor=args.actor or "local")
        result = apply_review_queue(queue, territory, policy=_policy(args), ledger=ledger, actor=args.actor); print(result.receipt_json); return 0
    if args.cmd == "review-apply-packet":
        root = Path(args.packet); ledger = GovernanceLedger(root.parent / ".survey_ginf" / "control_v7.sqlite")
        result, receipt = apply_review_packet(root, territory, policy=_policy(args), ledger=ledger, actor=args.actor, allow_same_actor=args.allow_same_actor)
        print(receipt); return 0
    if args.cmd == "release-prepare":
        svc = _connect_service(args)
        rc = svc.prepare_release_candidate(args.source_item_id, territory, args.out, manzana_aplica=args.manzana_aplica, use_js_projection=not args.public,
                                           gps_accuracy_threshold=args.gps_threshold, gps_accuracy_block=args.gps_block,
                                           capture_target=args.capture_target, prepared_by=args.prepared_by, strict_prospective=args.capture_profile == "new")
        print(rc.zip_path); return 0 if rc.status == "READY" else 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
