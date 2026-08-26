from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pyproj import CRS

from .detector import (
    CRSGuess, detect_mapping, projected_crs_candidates, recipe_column_compatibility,
    schema_fingerprint, semantic_signature,
)
from .io_utils import file_sha256, read_table, write_safe_csv
from .recipes import RecipeRecord, RecipeStore
from .schema import MappingRecipe
from .territory import TerritoryResolver
from .intelligence import mapping_evidence, mapping_risk_summary


@dataclass
class PreflightResult:
    source: Path
    fingerprint: str
    semantic_signature: str
    source_hash: str
    sheet_name: str | int | None
    recipe: MappingRecipe
    recipe_status: str
    runtime_input_crs: str | None
    crs_candidates: list[CRSGuess] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detection_confidence: dict[str, int] = field(default_factory=dict)
    detection_notes: dict[str, str] = field(default_factory=dict)
    mapping_risks: list[str] = field(default_factory=list)
    mapping_low_confidence: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.blockers

    def as_dict(self) -> dict[str, object]:
        return {
            "archivo": self.source.name,
            "fingerprint": self.fingerprint,
            "semantic_signature": self.semantic_signature,
            "source_sha256": self.source_hash,
            "hoja": self.sheet_name,
            "recipe_status": self.recipe_status,
            "runtime_input_crs": self.runtime_input_crs,
            "crs_candidates": [
                {"crs": g.crs, "name": g.name, "score": g.score, "residual_m": g.residual_m}
                for g in self.crs_candidates
            ],
            "ok": self.ok,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "mapping_risks": self.mapping_risks,
            "mapping_low_confidence": self.mapping_low_confidence,
        }


def _validate_crs(value: str) -> str:
    try:
        crs = CRS.from_user_input(value)
    except Exception as exc:
        raise ValueError(f"CRS no valido: {value}") from exc
    epsg = crs.to_epsg()
    return f"EPSG:{epsg}" if epsg else crs.to_string()


def preflight_file(
    source: str | Path,
    territory: TerritoryResolver,
    recipes: RecipeStore | None = None,
    recipe_override: MappingRecipe | None = None,
    *,
    require_approved_recipe: bool = True,
) -> PreflightResult:
    source = Path(source)
    df = read_table(source, sheet_name=recipe_override.sheet_name if recipe_override else "AUTO")
    fp = schema_fingerprint(df.columns)
    sem = semantic_signature(df)
    det = detect_mapping(df)

    record: RecipeRecord | None = recipes.load_record(fp, sem) if recipes else None
    recipe_status = "AUTO_DETECTED"
    recipe = recipe_override
    if recipe is not None:
        recipe_status = "OVERRIDE_APROBADO_EN_GUI"
    elif record is not None and record.approved:
        recipe = record.recipe
        recipe_status = "APPROVED"
    elif record is not None:
        recipe = record.recipe
        recipe_status = record.status
    else:
        recipe = det.recipe

    evidence = mapping_evidence(df, territory=territory, top_n=2)
    mapping_risk = mapping_risk_summary(evidence)

    result = PreflightResult(
        source=source,
        fingerprint=fp,
        semantic_signature=sem,
        source_hash=file_sha256(source),
        sheet_name=df.attrs.get("source_sheet"),
        recipe=recipe,
        recipe_status=recipe_status,
        runtime_input_crs=None,
        detection_confidence=det.confidence,
        detection_notes=det.notes,
        mapping_risks=list(mapping_risk["risks"]),
        mapping_low_confidence=list(mapping_risk["fields_low_confidence"]),
    )

    source_crs = str(df.attrs.get("source_crs") or "").strip()
    if source_crs and recipe.x_source and recipe.y_source and (not recipe.input_crs or recipe.input_crs.upper() in {"AUTO", "UNRESOLVED"}):
        recipe.input_crs = source_crs

    # La inteligencia sirve para revisar mappings nuevos. Una receta ya aprobada por
    # una persona no debe generar ruido operativo por candidatos alternativos; si cambia
    # la semantica, el control de firma semantica la bloqueará mas abajo.
    if result.mapping_risks and not (record is not None and record.approved):
        result.warnings.append("Inteligencia de mapeo V7: " + "; ".join(result.mapping_risks))

    # Catálogos autoritativos: si internamente colisionan, no conviene seguir.
    cat = territory.catalog_validation()
    if not cat["ok"]:
        result.blockers.append("CATALOGO_TERRITORIAL_INCONSISTENTE")
        result.warnings.extend(str(x) for x in cat["issues"][:20])

    if require_approved_recipe and recipe_override is None and (record is None or not record.approved):
        result.blockers.append("RECETA_NO_APROBADA")
        result.warnings.append("Analice esta estructura y pulse 'Aprobar y guardar receta' antes de procesarla en modo seguro.")

    if record is not None and record.approved:
        if record.semantic_signature and record.semantic_signature != sem:
            result.blockers.append("SEMANTICA_CAMBIO_CON_MISMO_ESQUEMA")
            result.warnings.append(
                "Las columnas coinciden con una receta aprobada, pero cambiaron perfiles de tipo/rol espacial. Revise la estructura antes de reutilizarla."
            )
        if record.catalog_fingerprint and record.catalog_fingerprint != territory.catalog_fingerprint:
            result.warnings.append(
                "El catalogo territorial cambió desde la aprobación de la receta. La receta de columnas sigue siendo utilizable, pero los resultados territoriales pueden variar."
            )

    compatible, missing = recipe_column_compatibility(df, recipe)
    if not compatible:
        result.blockers.append("COLUMNAS_DE_RECETA_AUSENTES")
        result.warnings.append("; ".join(missing))

    has_wgs = bool(recipe.lon_source and recipe.lat_source and recipe.lon_source in df.columns and recipe.lat_source in df.columns)
    has_xy = bool(recipe.x_source and recipe.y_source and recipe.x_source in df.columns and recipe.y_source in df.columns)
    if not has_wgs and not has_xy:
        result.blockers.append("SIN_PAR_COORDENADAS_UTILIZABLE")

    if has_xy:
        result.crs_candidates = projected_crs_candidates(
            df[recipe.x_source], df[recipe.y_source],
            df[recipe.lon_source] if has_wgs else None,
            df[recipe.lat_source] if has_wgs else None,
        )
        if recipe.input_crs and recipe.input_crs.upper() not in {"AUTO", "UNRESOLVED"}:
            try:
                result.runtime_input_crs = _validate_crs(recipe.input_crs)
            except ValueError:
                result.blockers.append("CRS_EXPLICITO_INVALIDO")
        elif len(result.crs_candidates) == 1:
            result.runtime_input_crs = result.crs_candidates[0].crs
            result.warnings.append(f"CRS AUTO demostrado de forma unica: {result.runtime_input_crs}.")
        elif has_wgs:
            # No bloquea: el estándar se puede construir desde WGS84. El par X/Y queda
            # como evidencia independiente, no como fuente de verdad.
            result.warnings.append(
                "El CRS del X/Y fuente no es univoco. Como existe WGS84, la salida EPSG:9377 se derivara de WGS84 y el X/Y fuente solo se conservara para diagnostico."
            )
        else:
            result.blockers.append("CRS_PROYECTADO_AMBIGUO_O_DESCONOCIDO")
            if result.crs_candidates:
                result.warnings.append("Candidatos: " + ", ".join(g.crs for g in result.crs_candidates))
            else:
                result.warnings.append("No se identifico ningun CRS proyectado compatible con la ubicacion esperada.")

    # Si se indicó autoridad PROJECTED, el CRS debe estar resuelto incluso si existe WGS84.
    if recipe.coordinate_authority.upper() == "PROJECTED" and has_xy and not result.runtime_input_crs:
        result.blockers.append("AUTORIDAD_PROJECTED_SIN_CRS")

    result.blockers = list(dict.fromkeys(result.blockers))
    result.warnings = list(dict.fromkeys(result.warnings))
    return result


def write_preflight_report(
    files: list[str | Path],
    output_dir: str | Path,
    territory: TerritoryResolver,
    recipes: RecipeStore | None = None,
    *,
    require_approved_recipe: bool = True,
):
    """Prevalida un lote sin escribir datasets normalizados."""
    import json
    import pandas as pd

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    details: list[dict[str, object]] = []
    for source in files:
        try:
            pf = preflight_file(
                source, territory, recipes=recipes,
                require_approved_recipe=require_approved_recipe,
            )
            d = pf.as_dict()
            details.append(d)
            rows.append({
                "archivo": d["archivo"],
                "estado": "LISTO" if d["ok"] else "BLOQUEADO",
                "fingerprint": d["fingerprint"],
                "recipe_status": d["recipe_status"],
                "runtime_input_crs": d["runtime_input_crs"] or "",
                "bloqueadores": ";".join(d["blockers"]),
                "advertencias": ";".join(d["warnings"]),
            })
        except Exception as exc:
            rows.append({
                "archivo": Path(source).name,
                "estado": "ERROR",
                "fingerprint": "",
                "recipe_status": "",
                "runtime_input_crs": "",
                "bloqueadores": "ERROR_PREVALIDACION",
                "advertencias": str(exc),
            })
            details.append({"archivo": Path(source).name, "ok": False, "error": str(exc)})

    frame = pd.DataFrame(rows)
    csv_path = output_dir / "PREFLIGHT_LOTE_GINF.csv"
    json_path = output_dir / "PREFLIGHT_LOTE_GINF.json"
    write_safe_csv(frame, csv_path, index=False, encoding="utf-8-sig")
    payload = {
        "archivos": len(rows),
        "listos": sum(1 for r in rows if r["estado"] == "LISTO"),
        "bloqueados": sum(1 for r in rows if r["estado"] == "BLOQUEADO"),
        "errores": sum(1 for r in rows if r["estado"] == "ERROR"),
        "catalog_fingerprint": territory.catalog_fingerprint,
        "resultados": details,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path, frame
