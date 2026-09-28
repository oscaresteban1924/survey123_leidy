from __future__ import annotations

from pathlib import Path
import json
import time
from typing import Any

import pandas as pd


def build_metrics(manifest_path: str | Path) -> dict[str, Any]:
    p = Path(manifest_path)
    m = json.loads(p.read_text(encoding="utf-8"))
    rows = pd.DataFrame(m.get("resultados") or [])
    def total(col: str) -> int:
        if rows.empty or col not in rows: return 0
        return int(pd.to_numeric(rows[col], errors="coerce").fillna(0).sum())
    return {
        "generated_unix": int(time.time()),
        "run_id": m.get("run_id"),
        "survey_ginf_version": m.get("survey_ginf_version"),
        "files_total": int(m.get("archivos", 0)),
        "files_processed": int(m.get("procesados", 0)),
        "files_blocked": int(m.get("bloqueados_error", 0)),
        "cache_hits": int(m.get("cache_hits", 0)),
        "records_total": total("registros"),
        "records_review": total("requieren_revision"),
        "records_historic_gap": total("brecha_historica"),
        "custom_rule_errors": total("custom_rule_errors"),
        "workers": int(m.get("workers", 1)),
    }


def write_metrics(manifest_path: str | Path, output_dir: str | Path) -> tuple[Path, Path]:
    metrics = build_metrics(manifest_path)
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    j = out / "METRICAS_GINF.json"
    prom = out / "METRICAS_GINF.prom"
    j.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = []
    for k, v in metrics.items():
        if isinstance(v, (int, float)):
            lines.append(f"survey_ginf_{k} {v}")
    prom.write_text("\n".join(lines) + "\n", encoding="utf-8")
    from .district_policy import prepare_report_dossier
    prepare_report_dossier(out, "Métricas de ejecución", str(metrics.get('run_id') or 'metricas'))
    return j, prom
