from __future__ import annotations

from collections import Counter
from pathlib import Path
import json

import pandas as pd

from .detector import detect_mapping, schema_fingerprint, semantic_signature
from .io_utils import file_sha256, read_table, write_safe_csv
from .recipes import RecipeStore
from .schema import STANDARD_FIELDS
from .territory import TerritoryResolver
from .intelligence import mapping_evidence, mapping_risk_summary
from .families import cluster_schema_families


_MAP_ATTR = {
    "id_enc": "id_source", "cod_com": "comuna_source", "cod_bar": "barrio_sources",
    "longitud": "lon_source", "latitud": "lat_source", "coord_x": "x_source", "coord_y": "y_source",
    "fecha": "fecha_source", "hr_inicio": "start_source", "hr_fin": "end_source",
    "disposit": "device_source", "cod_manz": "manzana_source", "observ": "observ_source",
}


def _render_source(value) -> str:
    if isinstance(value, list):
        return "; ".join(str(x) for x in value)
    return "" if value is None else str(value)


def build_structure_inventory(files: list[str | Path], recipes: RecipeStore | None = None, territory: TerritoryResolver | None = None) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for source in files:
        source = Path(source)
        df = read_table(source)
        det = detect_mapping(df)
        fp = schema_fingerprint(df.columns)
        sem = semantic_signature(df)
        structure_id = f"{fp}--{sem}"
        record = recipes.load_record(fp, sem) if recipes else None
        recipe = record.recipe if record and record.approved else det.recipe
        evidence = mapping_evidence(df, territory=territory, top_n=2)
        risk = mapping_risk_summary(evidence)

        mapped = 0
        missing: list[str] = []
        has_wgs = bool(recipe.lon_source and recipe.lat_source)
        has_xy = bool(recipe.x_source and recipe.y_source)
        for spec in STANDARD_FIELDS:
            value = getattr(recipe, _MAP_ATTR[spec.name])
            ok = bool(value)
            if spec.name in {"longitud", "latitud", "coord_x", "coord_y"}:
                ok = has_wgs or has_xy
            if spec.name == "observ":
                # El atributo siempre se crea; el contenido puede estar vacio.
                ok = True
            if ok:
                mapped += 1
            elif spec.required:
                missing.append(spec.name)

        recipe_state = record.status if record else "SIN_RECETA"
        coord_mode = (
            "WGS84+XY" if has_wgs and has_xy else
            "WGS84->9377" if has_wgs else
            f"XY({recipe.input_crs})" if has_xy else "SIN_COORDENADAS"
        )
        rows.append({
            "archivo": source.name,
            "sha256": file_sha256(source),
            "hoja": df.attrs.get("source_sheet"),
            "fingerprint": fp,
            "structure_id": structure_id,
            "semantic_signature": sem,
            "receta": recipe_state,
            "registros": len(df),
            "columnas": len(df.columns),
            "campos_detectados": mapped,
            "faltantes_requeridos": ";".join(missing),
            "modo_coordenadas": coord_mode,
            "crs_candidatos": ";".join(g.crs for g in det.crs_candidates),
            "bloqueadores_deteccion": ";".join(det.blockers),
            "riesgo_mapping_v7": ";".join(risk["risks"]),
            "campos_mapping_ambiguo": ";".join(risk["fields_low_confidence"]),
        })

    result = pd.DataFrame(rows)
    if not result.empty:
        counts = Counter(result["structure_id"])
        result["archivos_misma_estructura"] = result["structure_id"].map(counts)
        result = result.sort_values(["structure_id", "archivo"]).reset_index(drop=True)
    return result


def build_equivalence_matrix(files: list[str | Path], recipes: RecipeStore | None = None, territory: TerritoryResolver | None = None) -> pd.DataFrame:
    """Una fila por estructura: matriz maestra para revisar 70+ encuestas por esquema."""
    grouped: dict[str, dict[str, object]] = {}
    for source in files:
        source = Path(source)
        df = read_table(source)
        fp = schema_fingerprint(df.columns)
        sem = semantic_signature(df)
        structure_id = f"{fp}--{sem}"
        if structure_id not in grouped:
            det = detect_mapping(df)
            evidence = mapping_evidence(df, territory=territory, top_n=2)
            risk = mapping_risk_summary(evidence)
            record = recipes.load_record(fp, sem) if recipes else None
            recipe = record.recipe if record and record.approved else det.recipe
            row: dict[str, object] = {
                "fingerprint": fp,
                "structure_id": structure_id,
                "semantic_signature": sem,
                "receta": record.status if record else "SIN_RECETA",
                "archivo_representativo": source.name,
                "archivos": 0,
                "registros": 0,
                "hoja": df.attrs.get("source_sheet"),
                "input_crs": recipe.input_crs,
                "coordinate_authority": recipe.coordinate_authority,
                "bloqueadores_deteccion": ";".join(det.blockers),
                "riesgo_mapping_v7": ";".join(risk["risks"]),
                "campos_mapping_ambiguo": ";".join(risk["fields_low_confidence"]),
            }
            for spec in STANDARD_FIELDS:
                row[f"map_{spec.name}"] = _render_source(getattr(recipe, _MAP_ATTR[spec.name]))
                row[f"conf_{spec.name}"] = (record.confidence or {}).get(spec.name, det.confidence.get(spec.name, 0)) if record else det.confidence.get(spec.name, 0)
            grouped[structure_id] = row
        grouped[structure_id]["archivos"] = int(grouped[structure_id]["archivos"]) + 1
        grouped[structure_id]["registros"] = int(grouped[structure_id]["registros"]) + len(df)

    if not grouped:
        return pd.DataFrame()
    return pd.DataFrame(grouped.values()).sort_values(["receta", "fingerprint"]).reset_index(drop=True)


def write_structure_inventory(files: list[str | Path], output_dir: str | Path, recipes: RecipeStore | None = None, territory: TerritoryResolver | None = None) -> tuple[Path, Path, pd.DataFrame]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    df = build_structure_inventory(files, recipes=recipes, territory=territory)
    eq = build_equivalence_matrix(files, recipes=recipes, territory=territory)

    csv_path = output_dir / "inventario_estructuras_GINF.csv"
    json_path = output_dir / "inventario_estructuras_GINF.json"
    eq_csv = output_dir / "matriz_equivalencias_GINF.csv"
    eq_json = output_dir / "matriz_equivalencias_GINF.json"
    write_safe_csv(df, csv_path, index=False, encoding="utf-8-sig")
    write_safe_csv(eq, eq_csv, index=False, encoding="utf-8-sig")
    eq_json.write_text(json.dumps(eq.to_dict("records"), ensure_ascii=False, indent=2), encoding="utf-8")

    # Evidencia explicable por estructura: no autoaprueba, muestra por que una columna
    # fue candidata y donde existen alternativas cercanas.
    evidence_frames = []
    seen_fp = set()
    for source in files:
        frame = read_table(source)
        fp = schema_fingerprint(frame.columns)
        sem = semantic_signature(frame)
        structure_id = f"{fp}--{sem}"
        if structure_id in seen_fp:
            continue
        seen_fp.add(structure_id)
        ev = mapping_evidence(frame, territory=territory, top_n=5)
        ev.insert(0, "fingerprint", fp)
        ev.insert(1, "structure_id", structure_id)
        ev.insert(2, "archivo_representativo", Path(source).name)
        evidence_frames.append(ev)
    evidence = pd.concat(evidence_frames, ignore_index=True) if evidence_frames else pd.DataFrame()
    evidence_csv = output_dir / "evidencia_mapping_GINF.csv"
    write_safe_csv(evidence, evidence_csv, index=False, encoding="utf-8-sig")

    families = cluster_schema_families(files)
    families_csv = output_dir / "familias_esquema_GINF.csv"
    families_json = output_dir / "familias_esquema_GINF.json"
    write_safe_csv(families, families_csv, index=False, encoding="utf-8-sig")
    families_json.write_text(json.dumps(families.to_dict("records"), ensure_ascii=False, indent=2), encoding="utf-8")
    if not df.empty and not families.empty:
        df = df.merge(families[["archivo", "familia_esquema", "representante_familia", "similitud_columnas"]], on="archivo", how="left")
        # Reescribir inventario enriquecido con familias sugeridas.
        write_safe_csv(df, csv_path, index=False, encoding="utf-8-sig")

    summary = {
        "archivos": int(len(df)),
        "estructuras_unicas": int(df["structure_id"].nunique()) if not df.empty else 0,
        "registros_totales": int(df["registros"].sum()) if not df.empty else 0,
        "estructuras_sin_receta_aprobada": int(df.loc[df["receta"] != "APPROVED", "structure_id"].nunique()) if not df.empty else 0,
        "matriz_equivalencias": str(eq_csv),
        "evidencia_mapping": str(evidence_csv),
        "familias_esquema": str(families_csv),
        "familias_sugeridas": int(families["familia_esquema"].nunique()) if not families.empty else 0,
        "estructuras": (
            df.groupby(["structure_id", "fingerprint"]).agg(
                archivos=("archivo", "count"), registros=("registros", "sum"),
                receta=("receta", "first"), semantic_signature=("semantic_signature", "first"),
            ).reset_index().to_dict("records") if not df.empty else []
        ),
    }
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path, df
