from __future__ import annotations

from dataclasses import dataclass
from datetime import time
import hashlib
import json
import uuid

import numpy as np
import pandas as pd
from pyproj import Transformer

from .schema import MappingRecipe, STANDARD_NAMES
from .territory import TerritoryResolver

NO_DATA = "No disponible"
NO_APLICA = "No aplica"


@dataclass
class HarmonizeResult:
    data: pd.DataFrame
    provenance: pd.DataFrame


def _is_empty(value: object) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except Exception:
        pass
    return str(value).strip().lower() in {"", "nan", "none", "<na>", "<null>", "null"}


def _first_nonempty(row: pd.Series, columns: list[str]) -> object | None:
    for col in columns:
        if col in row.index and not _is_empty(row[col]):
            return row[col]
    return None


def _to_datetime(value: object) -> pd.Timestamp | None:
    if _is_empty(value):
        return None
    # ArcGIS Date values arrive as UTC epoch milliseconds (also in CSV strings).
    # Keep Excel serial dates and already-local naive dates on the existing path.
    try:
        numeric = float(value)
        if 100_000_000_000 <= numeric <= 10_000_000_000_000:
            return pd.Timestamp(pd.to_datetime(numeric, unit='ms', utc=True)).tz_convert('America/Bogota')
    except (TypeError, ValueError, OverflowError):
        pass
    if isinstance(value, (int, float, np.integer, np.floating)):
        try:
            return pd.Timestamp("1899-12-30") + pd.to_timedelta(float(value), unit="D")
        except Exception:
            pass
    try:
        ts = pd.to_datetime(value, errors="coerce")
        if pd.isna(ts):
            return None
        timestamp = pd.Timestamp(ts)
        return timestamp.tz_convert('America/Bogota') if timestamp.tzinfo is not None else timestamp
    except Exception:
        return None


def _format_date(value: object) -> str:
    ts = _to_datetime(value)
    return ts.strftime("%Y/%m/%d") if ts is not None else NO_DATA


def _format_time(value: object) -> str:
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    ts = _to_datetime(value)
    if ts is not None:
        return ts.strftime("%H:%M:%S")
    return NO_DATA


def _canonical_cell(value: object) -> object:
    if _is_empty(value):
        return None
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not np.isfinite(value) else float(value)
    return str(value).strip()


def _row_content_hash(row: pd.Series) -> str:
    payload = [(str(k), _canonical_cell(v)) for k, v in row.items()]
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _deterministic_ids(df: pd.DataFrame) -> list[str]:
    hashes = [_row_content_hash(row) for _, row in df.iterrows()]
    seen: dict[str, int] = {}
    ids: list[str] = []
    for h in hashes:
        occurrence = seen.get(h, 0)
        seen[h] = occurrence + 1
        ids.append(str(uuid.uuid5(uuid.NAMESPACE_URL, f"survey-ginf-row:{h}:{occurrence}")))
    return ids


def _xy_distance(x1: pd.Series, y1: pd.Series, x2: pd.Series, y2: pd.Series) -> pd.Series:
    return np.hypot(x1 - x2, y1 - y2)


def harmonize_dataframe(
    df: pd.DataFrame,
    recipe: MappingRecipe,
    territory: TerritoryResolver,
    source_name: str = "survey",
    runtime_input_crs: str | None = None,
) -> HarmonizeResult:
    out = pd.DataFrame(index=df.index)
    prov = pd.DataFrame(index=df.index)

    # ID. Si no existe un ID real, el UUID deriva del contenido de la fila, no del
    # nombre del archivo: renombrar el Excel no cambia los IDs generados.
    generated_ids = _deterministic_ids(df)
    ids: list[str] = []
    id_src: list[str] = []
    for pos, (_, row) in enumerate(df.iterrows()):
        value = row.get(recipe.id_source) if recipe.id_source and recipe.id_source in df.columns else None
        if not _is_empty(value):
            ids.append(str(value).strip())
            id_src.append(f"fuente:{recipe.id_source}")
        else:
            ids.append(generated_ids[pos])
            id_src.append("derivado:uuid5_contenido_fila")
    out["id_enc"] = ids
    prov["id_enc"] = id_src

    # Territorio.
    comuna_codes: list[str] = []
    barrio_codes: list[str] = []
    diag: dict[str, list] = {k: [] for k in (
        "cod_com", "cod_bar", "comuna_fuente", "barrio_fuente", "comuna_metodo", "barrio_metodo",
        "comuna_nombre", "barrio_nombre", "comuna_conf", "barrio_conf", "comuna_alternativas", "barrio_alternativas",
    )}
    barrio_sources = recipe.barrio_sources or []

    for _, row in df.iterrows():
        c_value = row.get(recipe.comuna_source) if recipe.comuna_source and recipe.comuna_source in df.columns else None
        c_match = territory.resolve_comuna(c_value)
        b_value = _first_nonempty(row, barrio_sources)
        b_match = territory.resolve_barrio(b_value, c_match.code)
        c_code = c_match.code or b_match.comuna_code

        comuna_codes.append(c_code or NO_DATA)
        barrio_codes.append(b_match.code or NO_DATA)
        if c_match.code:
            cprov = f"{recipe.comuna_source or 'sin_fuente'}:{c_match.method}:{c_match.confidence:.0f}"
            cmethod, cname, cconfidence = c_match.method, c_match.name or "", c_match.confidence
        elif b_match.comuna_code:
            cm = territory.resolve_comuna(b_match.comuna_code)
            cprov = f"derivado_barrio:{b_match.comuna_code}"
            cmethod, cname, cconfidence = "derivado_barrio", cm.name or "", b_match.confidence
        else:
            cprov = f"{recipe.comuna_source or 'sin_fuente'}:{c_match.method}:{c_match.confidence:.0f}"
            cmethod, cname, cconfidence = c_match.method, "", c_match.confidence

        diag["cod_com"].append(cprov)
        diag["cod_bar"].append(f"barrio:{b_match.method}:{b_match.confidence:.0f}")
        diag["comuna_fuente"].append("" if _is_empty(c_value) else str(c_value).strip())
        diag["barrio_fuente"].append("" if _is_empty(b_value) else str(b_value).strip())
        diag["comuna_metodo"].append(cmethod)
        diag["barrio_metodo"].append(b_match.method)
        diag["comuna_nombre"].append(cname)
        diag["barrio_nombre"].append(b_match.name or "")
        diag["comuna_conf"].append(float(cconfidence))
        diag["barrio_conf"].append(float(b_match.confidence))
        diag["comuna_alternativas"].append(";".join(c_match.alternatives))
        diag["barrio_alternativas"].append(";".join(b_match.alternatives))

    out["cod_com"] = comuna_codes
    out["cod_bar"] = barrio_codes
    for key, values in diag.items():
        prov[key] = values

    # --- Coordenadas: pares independientes, sin descartar evidencia fuente. ---
    wgs_lon = pd.Series(np.nan, index=df.index, dtype=float)
    wgs_lat = pd.Series(np.nan, index=df.index, dtype=float)
    raw_x = pd.Series(np.nan, index=df.index, dtype=float)
    raw_y = pd.Series(np.nan, index=df.index, dtype=float)

    has_wgs = bool(recipe.lon_source and recipe.lat_source and recipe.lon_source in df.columns and recipe.lat_source in df.columns)
    has_xy = bool(recipe.x_source and recipe.y_source and recipe.x_source in df.columns and recipe.y_source in df.columns)
    if has_wgs:
        wgs_lon = pd.to_numeric(df[recipe.lon_source], errors="coerce")
        wgs_lat = pd.to_numeric(df[recipe.lat_source], errors="coerce")
        prov["longitud_fuente_raw"] = wgs_lon
        prov["latitud_fuente_raw"] = wgs_lat
    if has_xy:
        raw_x = pd.to_numeric(df[recipe.x_source], errors="coerce")
        raw_y = pd.to_numeric(df[recipe.y_source], errors="coerce")
        prov["coord_x_fuente_raw"] = raw_x
        prov["coord_y_fuente_raw"] = raw_y
    else:
        prov["coord_x_fuente_raw"] = np.nan
        prov["coord_y_fuente_raw"] = np.nan

    proj_lon = pd.Series(np.nan, index=df.index, dtype=float)
    proj_lat = pd.Series(np.nan, index=df.index, dtype=float)
    source_9377_x = pd.Series(np.nan, index=df.index, dtype=float)
    source_9377_y = pd.Series(np.nan, index=df.index, dtype=float)
    if has_xy and runtime_input_crs:
        try:
            to_wgs = Transformer.from_crs(runtime_input_crs, "EPSG:4326", always_xy=True)
            to_9377 = Transformer.from_crs(runtime_input_crs, "EPSG:9377", always_xy=True)
        except Exception as exc:
            raise ValueError(f"No se pudo construir transformacion desde {runtime_input_crs}: {exc}") from exc
        valid_xy = raw_x.notna() & raw_y.notna() & np.isfinite(raw_x) & np.isfinite(raw_y)
        if valid_xy.any():
            lo, la = to_wgs.transform(raw_x[valid_xy].tolist(), raw_y[valid_xy].tolist())
            tx, ty = to_9377.transform(raw_x[valid_xy].tolist(), raw_y[valid_xy].tolist())
            proj_lon.loc[valid_xy] = lo
            proj_lat.loc[valid_xy] = la
            source_9377_x.loc[valid_xy] = tx
            source_9377_y.loc[valid_xy] = ty
        prov["coord_fuente_crs"] = runtime_input_crs
    else:
        prov["coord_fuente_crs"] = "NO_RESUELTO" if has_xy else "NO_APLICA"

    authority = (recipe.coordinate_authority or "AUTO").upper()
    if authority not in {"AUTO", "WGS84", "PROJECTED"}:
        raise ValueError(f"coordinate_authority invalida: {recipe.coordinate_authority}")

    std_lon = pd.Series(np.nan, index=df.index, dtype=float)
    std_lat = pd.Series(np.nan, index=df.index, dtype=float)
    if authority == "PROJECTED":
        if not has_xy or not runtime_input_crs:
            raise ValueError("La receta exige PROJECTED como autoridad pero el CRS fuente no esta resuelto.")
        std_lon, std_lat = proj_lon.copy(), proj_lat.copy()
        prov["longitud"] = f"derivado:{runtime_input_crs}->EPSG4326"
        prov["latitud"] = f"derivado:{runtime_input_crs}->EPSG4326"
    elif has_wgs:
        std_lon, std_lat = wgs_lon.copy(), wgs_lat.copy()
        prov["longitud"] = f"fuente:{recipe.lon_source}"
        prov["latitud"] = f"fuente:{recipe.lat_source}"
    elif has_xy and runtime_input_crs:
        std_lon, std_lat = proj_lon.copy(), proj_lat.copy()
        prov["longitud"] = f"derivado:{runtime_input_crs}->EPSG4326"
        prov["latitud"] = f"derivado:{runtime_input_crs}->EPSG4326"
    else:
        prov["longitud"] = "no_disponible"
        prov["latitud"] = "no_disponible"

    target_x = pd.Series(np.nan, index=df.index, dtype=float)
    target_y = pd.Series(np.nan, index=df.index, dtype=float)
    valid_wgs = std_lon.notna() & std_lat.notna() & std_lon.between(-180, 180) & std_lat.between(-90, 90)
    if valid_wgs.any():
        to_9377_std = Transformer.from_crs("EPSG:4326", "EPSG:9377", always_xy=True)
        xx, yy = to_9377_std.transform(std_lon[valid_wgs].tolist(), std_lat[valid_wgs].tolist())
        target_x.loc[valid_wgs] = xx
        target_y.loc[valid_wgs] = yy
        prov["coord_x"] = "derivado:EPSG4326->EPSG9377"
        prov["coord_y"] = "derivado:EPSG4326->EPSG9377"
    else:
        prov["coord_x"] = "no_disponible"
        prov["coord_y"] = "no_disponible"

    # Residual del par proyectado fuente contra la salida target, solo si conocemos su CRS.
    if has_xy and runtime_input_crs:
        residual = _xy_distance(target_x, target_y, source_9377_x, source_9377_y)
        prov["coord_fuente_residual_m"] = residual.round(3)
    else:
        prov["coord_fuente_residual_m"] = np.nan

    out["longitud"] = std_lon.round(6)
    out["latitud"] = std_lat.round(6)
    out["coord_x"] = target_x.round(3)
    out["coord_y"] = target_y.round(3)

    # Fecha y horas. CreationDate puede respaldar fecha, nunca start/end.
    if recipe.fecha_source and recipe.fecha_source in df.columns:
        out["fecha"] = df[recipe.fecha_source].map(_format_date)
        prov["fecha"] = f"fuente:{recipe.fecha_source}"
    elif recipe.start_source and recipe.start_source in df.columns:
        out["fecha"] = df[recipe.start_source].map(_format_date)
        prov["fecha"] = f"derivado:{recipe.start_source}"
    else:
        out["fecha"] = NO_DATA
        prov["fecha"] = "no_disponible"

    if recipe.start_source and recipe.start_source in df.columns:
        out["hr_inicio"] = df[recipe.start_source].map(_format_time)
        prov["hr_inicio"] = f"metadato:{recipe.start_source}"
    else:
        out["hr_inicio"] = NO_DATA
        prov["hr_inicio"] = "no_recuperable"

    if recipe.end_source and recipe.end_source in df.columns:
        out["hr_fin"] = df[recipe.end_source].map(_format_time)
        prov["hr_fin"] = f"metadato:{recipe.end_source}"
    else:
        out["hr_fin"] = NO_DATA
        prov["hr_fin"] = "no_recuperable"

    def _copy_text(source: str | None, default: str = NO_DATA) -> pd.Series:
        if source and source in df.columns:
            return df[source].apply(lambda v: default if _is_empty(v) else str(v).strip())
        return pd.Series(default, index=df.index, dtype=object)

    out["disposit"] = _copy_text(recipe.device_source)
    prov["disposit"] = f"metadato:{recipe.device_source}" if recipe.device_source else "no_recuperable"

    if recipe.manzana_source:
        out["cod_manz"] = _copy_text(recipe.manzana_source)
        prov["cod_manz"] = f"fuente:{recipe.manzana_source}"
    elif recipe.manzana_aplica:
        out["cod_manz"] = NO_DATA
        prov["cod_manz"] = "no_recuperable"
    else:
        out["cod_manz"] = NO_APLICA
        prov["cod_manz"] = "no_aplica"

    # Observaciones: el ATRIBUTO debe existir. Una celda vacia es valida cuando no
    # hay nota aclaratoria; nunca se rellena artificialmente con "No aplica".
    if recipe.observ_source and recipe.observ_source in df.columns:
        out["observ"] = df[recipe.observ_source].apply(lambda v: "" if _is_empty(v) else str(v).strip())
        prov["observ"] = f"fuente:{recipe.observ_source}"
    else:
        out["observ"] = ""
        prov["observ"] = "campo_creado_sin_fuente_historica"

    out = out[list(STANDARD_NAMES)]

    # Regla de no perdida (7.2.1): todas las columnas y celdas leidas de la fuente
    # viajan siempre junto a la salida estandar. ``keep_original`` se conserva en
    # la receta solo por compatibilidad, pero ya no puede desactivar esta garantia.
    originals = df.copy()
    used: dict[str, int] = {}
    cols: list[str] = []
    for c in originals.columns:
        base = f"orig__{c}"
        used[base] = used.get(base, 0) + 1
        cols.append(base if used[base] == 1 else f"{base}__{used[base]}")
    originals.columns = cols
    out = pd.concat([out, originals], axis=1)

    return HarmonizeResult(data=out, provenance=prov)
