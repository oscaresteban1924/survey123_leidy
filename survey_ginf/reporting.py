from __future__ import annotations

from .branding import add_report_cover
from pathlib import Path
from datetime import datetime, timezone
import html
import json

import pandas as pd

from .schema import APP_VERSION


def _esc(x) -> str: return html.escape(str(x))


def _num(df: pd.DataFrame, col: str) -> int:
    if df.empty or col not in df: return 0
    return int(pd.to_numeric(df[col], errors="coerce").fillna(0).sum())


def generate_html_report(output_dir: str | Path, report_path: str | Path | None = None) -> Path:
    out = Path(output_dir)
    manifest_path = out / "MANIFIESTO_LOTE_GINF.json"
    if not manifest_path.exists(): raise FileNotFoundError(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = pd.DataFrame(manifest.get("resultados") or [])
    review_path = out / "COLA_REVISION_GINF.xlsx"
    try: review = pd.read_excel(review_path, sheet_name="revision") if review_path.exists() else pd.DataFrame()
    except Exception: review = pd.DataFrame()
    processed = int(manifest.get("procesados", 0)); blocked = int(manifest.get("bloqueados_error", 0)); cache = int(manifest.get("cache_hits", 0))
    records = _num(results,"registros"); review_n = len(review); custom_errors = _num(results,"custom_rule_errors")
    qseries = pd.to_numeric(results.get("quality_score_promedio", pd.Series(dtype=float)), errors="coerce").replace(0,pd.NA).dropna() if not results.empty else pd.Series(dtype=float)
    qavg = round(float(qseries.mean()),2) if not qseries.empty else 0
    historic = _num(results,"brecha_historica")
    review_pct = round(review_n / records * 100, 2) if records else 0
    rows_html = "".join(
        f"<tr><td>{_esc(r.get('archivo',''))}</td><td><span class='pill'>{_esc(r.get('estado_lote',''))}</span></td>"
        f"<td>{_esc(r.get('registros',0))}</td><td>{_esc(r.get('requieren_revision',0))}</td>"
        f"<td>{_esc(r.get('brecha_historica',0))}</td><td>{_esc(r.get('quality_score_promedio',0))}</td>"
        f"<td>{_esc(r.get('custom_rule_errors',0))}</td></tr>" for _, r in results.iterrows())
    policy = manifest.get("policy") or {}; rules = manifest.get("rulepack") or {}
    att_text = "Se genera al cerrar la corrida y sella este reporte junto con los demas artefactos"
    health = "LISTO" if blocked == 0 else "CON BLOQUEOS"
    body = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Survey GINF {APP_VERSION} · Reporte</title>
<style>
:root{{--fg:#15202b;--muted:#5d6b78;--line:#dfe5eb;--panel:#f7f9fb;--accent:#1f4b75}}*{{box-sizing:border-box}}body{{font-family:Inter,Segoe UI,Arial,sans-serif;margin:0;color:var(--fg);background:white}}main{{max-width:1200px;margin:auto;padding:34px}}h1{{margin-bottom:4px}}h2{{margin-top:34px}}.muted{{color:var(--muted)}}.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:24px 0}}.k{{border:1px solid var(--line);border-radius:12px;padding:16px;background:var(--panel)}}.n{{font-size:28px;font-weight:750}}table{{border-collapse:collapse;width:100%;margin-top:14px}}th,td{{border-bottom:1px solid var(--line);padding:10px;text-align:left}}th{{background:var(--panel);position:sticky;top:0}}code{{font-size:11px;word-break:break-all}}.pill{{border:1px solid var(--line);border-radius:999px;padding:3px 8px;font-size:12px}}.box{{border:1px solid var(--line);border-radius:12px;padding:18px;margin:12px 0}}.bar{{height:9px;border-radius:99px;background:#e7edf3;overflow:hidden}}.bar>span{{display:block;height:100%;background:var(--accent);width:{min(100,review_pct)}%}}</style></head><body><main>
<h1>Survey GINF {APP_VERSION} · Reporte ejecutivo</h1><p class="muted">Run {_esc(manifest.get('run_id',''))} · generado {datetime.now(timezone.utc).isoformat()} · estado <b>{health}</b></p>
<div class="kpis"><div class="k"><div class="n">{processed}</div>archivos procesados</div><div class="k"><div class="n">{blocked}</div>bloqueados</div><div class="k"><div class="n">{records}</div>registros</div><div class="k"><div class="n">{review_n}</div>en revisión</div><div class="k"><div class="n">{historic}</div>brecha histórica</div><div class="k"><div class="n">{qavg}</div>quality score</div><div class="k"><div class="n">{cache}</div>cache hits</div><div class="k"><div class="n">{manifest.get('workers',1)}</div>workers</div></div>
<div class="box"><b>Carga de revisión: {review_pct}%</b><div class="bar"><span></span></div><p class="muted">La cola contiene únicamente registros que requieren intervención; una brecha histórica no se convierte automáticamente en error.</p></div>
<h2>Gobernanza</h2><div class="box"><p>Catálogo<br><code>{_esc(manifest.get('catalog_fingerprint',''))}</code></p><p>Política: <b>{_esc(policy.get('policy_id',''))} v{_esc(policy.get('version',''))}</b><br><code>{_esc(policy.get('fingerprint',''))}</code></p><p>Reglas adicionales: <b>{_esc(rules.get('pack_id',''))} v{_esc(rules.get('version',''))}</b> · errores: <b>{custom_errors}</b><br><code>{_esc(rules.get('fingerprint',''))}</code></p><p>Atestación V7: <b>{att_text}</b></p></div>
<h2>Archivos</h2><table><thead><tr><th>Archivo</th><th>Estado</th><th>Registros</th><th>Revisión</th><th>Brecha</th><th>Score</th><th>Reglas custom</th></tr></thead><tbody>{rows_html}</tbody></table>
<h2>Interpretación</h2><p class="muted">El quality score sirve para priorizar revisión; no sustituye la evaluación de conformidad. En históricos, la existencia de un valor no demuestra por sí sola que los campos automáticos hayan sido capturados sin manipulación. El control dual V7 y la atestación SHA-256 aportan trazabilidad técnica, pero los nombres de actor locales no equivalen a identidad corporativa ni firma digital certificada.</p>
</main></body></html>'''
    report = Path(report_path) if report_path else out / "REPORTE_EJECUTIVO_GINF.html"
    report.write_text(add_report_cover(body, "Reporte ejecutivo", "Resultados del procesamiento y revisión de datos"), encoding="utf-8")
    from .district_policy import prepare_report_dossier
    prepare_report_dossier(report.parent, "Reporte ejecutivo", str(manifest.get('run_id') or 'reporte'))
    return report
