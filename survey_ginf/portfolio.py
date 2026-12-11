from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
from typing import Any

import pandas as pd

from .io_utils import write_safe_csv
from .territory import TerritoryResolver


def scan_survey_portfolio(
    service: Any,
    territory: TerritoryResolver,
    output_dir: str | Path,
    *,
    item_ids: list[str] | None = None,
    manzana_aplica: bool = False,
    use_js_projection: bool = True,
    gps_accuracy_threshold: float | None = None,
    gps_accuracy_block: bool = False,
    capture_target: str = "HYBRID",
) -> tuple[Path, Path, pd.DataFrame]:
    """Inventaria Survey123 accesibles y ejecuta preflight sin crear/modificar items."""
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    surveys = service.list_surveys()
    wanted = {str(x) for x in item_ids or []}
    if wanted: surveys = [x for x in surveys if str(x.item_id) in wanted]
    rows: list[dict[str, Any]] = []
    for s in surveys:
        try:
            pf = service.preflight_standardized_copy(
                s.item_id, territory, manzana_aplica=manzana_aplica, use_js_projection=use_js_projection,
                gps_accuracy_threshold=gps_accuracy_threshold, gps_accuracy_block=gps_accuracy_block,
                capture_target=capture_target,
            )
            rows.append({
                "item_id": s.item_id, "title": s.title, "owner": s.owner,
                "status": "READY" if pf.ok else "BLOCKED",
                "blockers": " | ".join(pf.patch_report.blockers),
                "warnings": " | ".join(pf.warnings),
                "unresolved_territory_choices": len(pf.patch_report.unresolved_choices),
                "capture_target": capture_target, "error": "",
            })
        except Exception as exc:
            rows.append({"item_id": s.item_id, "title": s.title, "owner": s.owner, "status": "ERROR",
                         "blockers": "", "warnings": "", "unresolved_territory_choices": 0,
                         "capture_target": capture_target, "error": str(exc)})
    frame = pd.DataFrame(rows)
    csv = out / "PORTAFOLIO_SURVEY123_GINF.csv"
    write_safe_csv(frame, csv, index=False, encoding="utf-8-sig")
    payload = {"format":"survey-ginf-survey123-portfolio-v7", "created_at_utc":datetime.now(timezone.utc).isoformat(),
               "catalog_fingerprint":territory.catalog_fingerprint, "capture_target":capture_target,
               "surveys":len(frame), "ready":int((frame.get("status",pd.Series(dtype=str))=="READY").sum()) if not frame.empty else 0,
               "blocked":int((frame.get("status",pd.Series(dtype=str))=="BLOCKED").sum()) if not frame.empty else 0,
               "errors":int((frame.get("status",pd.Series(dtype=str))=="ERROR").sum()) if not frame.empty else 0,
               "rows":rows}
    js=out/"PORTAFOLIO_SURVEY123_GINF.json"; js.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    from .district_policy import prepare_report_dossier
    prepare_report_dossier(out, "Diagnóstico del portafolio Survey123", "portafolio")
    return csv,js,frame
