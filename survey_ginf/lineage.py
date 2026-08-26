from __future__ import annotations

from pathlib import Path
import json
from typing import Any

import pandas as pd

from .io_utils import write_safe_csv
from .schema import MappingRecipe, STANDARD_FIELDS
from .policy import QualityPolicy


def _sources(recipe: MappingRecipe, field: str) -> list[str]:
    mapping = {
        "id_enc": [recipe.id_source],
        "cod_com": [recipe.comuna_source] + list(recipe.barrio_sources or []),
        "cod_bar": list(recipe.barrio_sources or []),
        "longitud": [recipe.lon_source, recipe.x_source, recipe.y_source],
        "latitud": [recipe.lat_source, recipe.x_source, recipe.y_source],
        "coord_x": [recipe.lon_source, recipe.lat_source, recipe.x_source, recipe.y_source],
        "coord_y": [recipe.lon_source, recipe.lat_source, recipe.x_source, recipe.y_source],
        "fecha": [recipe.fecha_source, recipe.start_source],
        "hr_inicio": [recipe.start_source],
        "hr_fin": [recipe.end_source],
        "disposit": [recipe.device_source],
        "cod_manz": [recipe.manzana_source],
        "observ": [recipe.observ_source],
    }
    return [str(x) for x in mapping.get(field, []) if x]


def _transform(field: str, recipe: MappingRecipe, runtime_input_crs: str | None) -> str:
    if field == "id_enc":
        return "copiar ID fuente; si falta, UUID5 deterministico por contenido de fila"
    if field == "cod_com":
        return "resolver contra catalogo oficial; puede derivarse del barrio cuando la relacion es univoca"
    if field == "cod_bar":
        return "resolver barrio/vereda contra catalogo oficial con contexto de comuna/corregimiento"
    if field in {"longitud", "latitud"}:
        if recipe.coordinate_authority.upper() == "PROJECTED" or (not recipe.lon_source and runtime_input_crs):
            return f"transformar {runtime_input_crs or recipe.input_crs} -> EPSG:4326; redondear a 6 decimales"
        return "copiar WGS84 fuente validado; redondear a 6 decimales"
    if field in {"coord_x", "coord_y"}:
        return "derivar desde WGS84 estandarizado a EPSG:9377; redondear a milimetros"
    if field == "fecha":
        return "usar fecha fuente real; alternativamente derivar de start real; nunca usar EditDate como hora de captura"
    if field in {"hr_inicio", "hr_fin"}:
        return "usar metadata temporal real; si no existe, marcar no recuperable"
    if field == "disposit":
        return "usar metadata de dispositivo real; si no existe en historico, marcar no recuperable"
    if field == "cod_manz":
        return "copiar fuente si aplica; de lo contrario No aplica"
    if field == "observ":
        return "copiar observacion real; si no existe, crear atributo vacio sin inventar contenido"
    return ""


def build_lineage(
    recipe: MappingRecipe,
    provenance: pd.DataFrame,
    *,
    runtime_input_crs: str | None,
    source_sha256: str,
    recipe_sha256: str,
    catalog_fingerprint: str,
    policy: QualityPolicy,
    run_id: str | None = None,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for spec in STANDARD_FIELDS:
        prov_values: list[str] = []
        if spec.name in provenance.columns:
            prov_values = sorted({str(x) for x in provenance[spec.name].dropna().astype(str).unique()})[:25]
        rows.append({
            "campo_estandar": spec.name,
            "alias": spec.alias,
            "obligatorio_atributo": spec.required,
            "valor_obligatorio_fila": spec.row_value_required,
            "fuentes": ";".join(_sources(recipe, spec.name)) or "SIN_FUENTE",
            "transformacion": _transform(spec.name, recipe, runtime_input_crs),
            "provenance_modes": ";".join(prov_values) or "SIN_EVIDENCIA",
            "source_sha256": source_sha256,
            "recipe_sha256": recipe_sha256,
            "catalog_fingerprint": catalog_fingerprint,
            "policy_fingerprint": policy.fingerprint,
            "run_id": run_id or "",
        })
    return pd.DataFrame(rows)


def write_lineage(frame: pd.DataFrame, output_base: str | Path) -> tuple[Path, Path]:
    base = Path(output_base)
    csv_path = base.with_suffix(".csv")
    json_path = base.with_suffix(".json")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_safe_csv(frame, csv_path, index=False, encoding="utf-8-sig")
    json_path.write_text(json.dumps(frame.to_dict(orient="records"), ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path
