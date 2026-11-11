from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
from typing import Iterable

import numpy as np
import pandas as pd
from pyproj import Transformer
from pyproj.aoi import AreaOfInterest
from pyproj.database import query_crs_info
from pyproj.enums import PJType

from .schema import MappingRecipe
from .textnorm import normalize_header, normalize_text

MEDELLIN_BBOX = (-75.75, 6.05, -75.45, 6.40)


@dataclass(frozen=True)
class CRSGuess:
    crs: str
    name: str
    score: float
    lon: float | None = None
    lat: float | None = None
    residual_m: float | None = None


@dataclass
class Detection:
    recipe: MappingRecipe
    confidence: dict[str, int]
    notes: dict[str, str]
    crs_candidates: list[CRSGuess] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def schema_fingerprint(columns: Iterable[str]) -> str:
    normalized = "|".join(sorted(normalize_header(c) for c in columns))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _coarse_dtype(series: pd.Series, column_name: str = "") -> str:
    nonnull = series.dropna()
    if nonnull.empty:
        return "empty"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    numeric = pd.to_numeric(nonnull.iloc[:500], errors="coerce")
    ratio_num = float(numeric.notna().mean())
    if ratio_num >= 0.95:
        return "numeric"
    # No intentar parsear como fecha cada columna textual: ademas de ser costoso,
    # pandas puede interpretar accidentalmente codigos/nombres como fechas.
    header = normalize_header(column_name)
    if any(token in header for token in ("fecha", "date", "time", "hora", "inicio", "fin", "start", "end")):
        parsed = pd.to_datetime(nonnull.iloc[:200], errors="coerce", format="mixed")
        if float(parsed.notna().mean()) >= 0.90:
            return "datetime"
    return "text"


def semantic_signature(df: pd.DataFrame) -> str:
    """Huella mas fuerte que el fingerprint de columnas.

    Incluye tipos gruesos y rol espacial aparente. No pretende identificar el
    contenido; sirve para detectar que una receta se intenta reutilizar sobre un
    archivo que *parece* el mismo esquema pero cambió de semantica.
    """
    payload: list[dict[str, object]] = []
    for col in df.columns:
        s = df[col]
        role = ""
        if _looks_lon(s):
            role = "lon"
        elif _looks_lat(s):
            role = "lat"
        elif _looks_projected(s):
            role = "projected"
        payload.append({"name": normalize_header(col), "dtype": _coarse_dtype(s, str(col)), "role": role})
    source_semantics = {
        "source_format": df.attrs.get("source_format"),
        "source_crs": df.attrs.get("source_crs"),
        "geometry_type": df.attrs.get("geometry_type"),
        "geometry_is_wgs84": df.attrs.get("geometry_is_wgs84"),
    }
    raw = json.dumps(
        {"columns": sorted(payload, key=lambda x: str(x["name"])), "source": source_semantics},
        ensure_ascii=False, sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _header_map(df: pd.DataFrame) -> dict[str, str]:
    return {normalize_header(c): str(c) for c in df.columns}


def _pick(hmap: dict[str, str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        key = normalize_header(candidate)
        if key in hmap:
            return hmap[key]
    return None


def _numeric_profile(series: pd.Series) -> tuple[float, float, float] | None:
    vals = pd.to_numeric(series, errors="coerce").dropna()
    if vals.empty:
        return None
    sample = vals.iloc[: min(500, len(vals))]
    return float(sample.median()), float(sample.min()), float(sample.max())


def _looks_lon(series: pd.Series) -> bool:
    prof = _numeric_profile(series)
    if not prof:
        return False
    med, lo, hi = prof
    return -180 <= lo <= 180 and -180 <= hi <= 180 and -90 <= med <= -50


def _looks_lat(series: pd.Series) -> bool:
    prof = _numeric_profile(series)
    if not prof:
        return False
    med, lo, hi = prof
    return -90 <= lo <= 90 and -90 <= hi <= 90 and -10 <= med <= 20


def _looks_projected(series: pd.Series) -> bool:
    prof = _numeric_profile(series)
    if not prof:
        return False
    med, _, _ = prof
    return abs(med) > 100000


def _median_xy(x: pd.Series, y: pd.Series) -> tuple[float, float] | None:
    xx = pd.to_numeric(x, errors="coerce")
    yy = pd.to_numeric(y, errors="coerce")
    ok = xx.notna() & yy.notna() & np.isfinite(xx) & np.isfinite(yy)
    if not ok.any():
        return None
    return float(xx[ok].median()), float(yy[ok].median())


def _meters_between(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    # Aproximacion local suficiente para ranking de candidatos CRS.
    mean_lat = math.radians((lat1 + lat2) / 2.0)
    dx = (lon2 - lon1) * 111_320.0 * math.cos(mean_lat)
    dy = (lat2 - lat1) * 110_540.0
    return float(math.hypot(dx, dy))


def projected_crs_candidates(
    x: pd.Series,
    y: pd.Series,
    lon: pd.Series | None = None,
    lat: pd.Series | None = None,
    bbox: tuple[float, float, float, float] = MEDELLIN_BBOX,
    max_results: int = 8,
) -> list[CRSGuess]:
    """Busca CRS EPSG proyectados compatibles con Medellin usando la base PROJ local.

    Si también existe WGS84 fuente, el ranking usa la distancia residual entre
    ambos pares. Esto evita asumir que cualquier X/Y grande es EPSG:9377.
    """
    med = _median_xy(x, y)
    if med is None:
        return []
    mx, my = med
    min_lon, min_lat, max_lon, max_lat = bbox
    aoi = AreaOfInterest(min_lon, min_lat, max_lon, max_lat)
    infos = query_crs_info(auth_name="EPSG", pj_types=[PJType.PROJECTED_CRS], area_of_interest=aoi, contains=False)

    ref: tuple[float, float] | None = None
    if lon is not None and lat is not None:
        llon = pd.to_numeric(lon, errors="coerce")
        llat = pd.to_numeric(lat, errors="coerce")
        ok = llon.notna() & llat.notna() & llon.between(-180, 180) & llat.between(-90, 90)
        if ok.any():
            ref = (float(llon[ok].median()), float(llat[ok].median()))

    guesses: list[CRSGuess] = []
    for info in infos:
        crs = f"EPSG:{info.code}"
        try:
            lo, la = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(mx, my)
        except Exception:
            continue
        if not (np.isfinite(lo) and np.isfinite(la)):
            continue
        if not (min_lon <= lo <= max_lon and min_lat <= la <= max_lat):
            continue
        residual = _meters_between(ref[0], ref[1], lo, la) if ref else None
        # Con WGS84 fuente, menor residual = mayor score. Sin referencia, un CRS que
        # ubica el centro en Medellin es plausible pero no necesariamente unico.
        score = max(0.0, 100.0 - (residual or 0.0)) if ref else 80.0
        if str(info.code) == "9377":
            score += 0.01  # desempate minimo; no convierte una ambiguedad en certeza.
        guesses.append(CRSGuess(crs=crs, name=info.name, score=round(score, 3), lon=float(lo), lat=float(la), residual_m=None if residual is None else round(residual, 3)))

    guesses.sort(key=lambda g: (g.residual_m is None, g.residual_m if g.residual_m is not None else 0.0, -g.score, g.crs))
    return guesses[:max_results]


def _coordinate_detection(df: pd.DataFrame, h: dict[str, str], recipe: MappingRecipe, conf: dict[str, int], notes: dict[str, str]) -> tuple[list[CRSGuess], list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []

    # Nombres explicitos. A diferencia de v3, se conservan AMBOS pares si existen.
    geometry_x = df.attrs.get("geometry_x_column")
    geometry_y = df.attrs.get("geometry_y_column")
    geometry_is_wgs84 = bool(df.attrs.get("geometry_is_wgs84"))
    if geometry_x in df.columns and geometry_y in df.columns:
        if geometry_is_wgs84:
            recipe.lon_source, recipe.lat_source = str(geometry_x), str(geometry_y)
            conf["longitud"] = conf["latitud"] = 100
            notes["longitud"] = notes["latitud"] = "Obtenida de la geometría de la capa Shapefile (CRS origen WGS84)."
        else:
            recipe.x_source, recipe.y_source = str(geometry_x), str(geometry_y)
            recipe.input_crs = str(df.attrs.get("source_crs") or "AUTO")
            conf["coord_x"] = conf["coord_y"] = 100
            notes["coord_x"] = notes["coord_y"] = f"Obtenida de la geometría de la capa Shapefile ({recipe.input_crs})."

    recipe.lon_source = recipe.lon_source or _pick(h, ["longitud", "d_longitud", "longitude", "lon", "long", "x_wgs84", "__shp_longitud"])
    recipe.lat_source = recipe.lat_source or _pick(h, ["latitud", "d_latitud", "latitude", "lat", "y_wgs84", "__shp_latitud"])
    recipe.x_source = recipe.x_source or _pick(h, ["coord_x", "d_coord_x", "coordenada x", "x magna", "x_origen_nacional", "este", "easting", "__shp_x"])
    recipe.y_source = recipe.y_source or _pick(h, ["coord_y", "d_coord_y", "coordenada y", "y magna", "y_origen_nacional", "norte", "northing", "__shp_y"])

    raw_x = _pick(h, ["x"])
    raw_y = _pick(h, ["y"])
    if raw_x and raw_y:
        if not recipe.lon_source and not recipe.lat_source and _looks_lon(df[raw_x]) and _looks_lat(df[raw_y]):
            recipe.lon_source, recipe.lat_source = raw_x, raw_y
            conf["longitud"] = conf["latitud"] = 98
            notes["longitud"] = notes["latitud"] = "X/Y detectados como WGS84 por rango y distribucion de valores."
        elif not recipe.x_source and not recipe.y_source and _looks_projected(df[raw_x]) and _looks_projected(df[raw_y]):
            recipe.x_source, recipe.y_source = raw_x, raw_y

    has_wgs = bool(recipe.lon_source and recipe.lat_source)
    has_xy = bool(recipe.x_source and recipe.y_source)
    candidates: list[CRSGuess] = []

    if has_wgs:
        conf.setdefault("longitud", 95)
        conf.setdefault("latitud", 95)
        notes.setdefault("longitud", "Par WGS84 fuente detectado por nombre/semantica.")
        notes.setdefault("latitud", "Par WGS84 fuente detectado por nombre/semantica.")

    if has_xy:
        candidates = projected_crs_candidates(
            df[recipe.x_source], df[recipe.y_source],
            df[recipe.lon_source] if has_wgs else None,
            df[recipe.lat_source] if has_wgs else None,
        )
        explicit_geometry_crs = bool(
            df.attrs.get("source_format") == "SHP_ZIP"
            and recipe.input_crs
            and recipe.input_crs.upper() not in {"AUTO", "UNRESOLVED"}
        )
        if explicit_geometry_crs:
            conf["coord_x"] = conf["coord_y"] = 100
            notes["coord_x"] = notes["coord_y"] = (
                f"Coordenadas leídas de la geometría Shapefile; CRS demostrado por .prj: {recipe.input_crs}."
            )
        elif has_wgs:
            # WGS es suficiente para generar el estandar; X/Y queda como evidencia independiente.
            conf["coord_x"] = conf["coord_y"] = 100
            notes["coord_x"] = notes["coord_y"] = "Existe X/Y fuente adicional: se conservara como evidencia y se comparara con WGS84 cuando el CRS sea conocido."
            if candidates:
                top = candidates[0]
                notes["coord_x"] += f" Mejor candidato CRS: {top.crs} ({top.name}), residual mediano {top.residual_m} m."
        else:
            if len(candidates) == 1:
                recipe.input_crs = candidates[0].crs
                conf["coord_x"] = conf["coord_y"] = 99
                notes["coord_x"] = notes["coord_y"] = f"CRS proyectado inferido univocamente por ubicacion: {candidates[0].crs} - {candidates[0].name}."
            elif len(candidates) > 1:
                recipe.input_crs = "AUTO"
                conf["coord_x"] = conf["coord_y"] = 55
                choices = ", ".join(g.crs for g in candidates[:5])
                notes["coord_x"] = notes["coord_y"] = f"X/Y proyectadas con CRS ambiguo. Candidatos: {choices}. Seleccione EPSG explicitamente."
                blockers.append("CRS_PROYECTADO_AMBIGUO")
            else:
                recipe.input_crs = "AUTO"
                conf["coord_x"] = conf["coord_y"] = 30
                notes["coord_x"] = notes["coord_y"] = "X/Y parecen proyectadas, pero no se pudo demostrar un CRS compatible con Medellin."
                blockers.append("CRS_PROYECTADO_NO_RESUELTO")

    if has_wgs:
        # El par target 9377 siempre es derivable de WGS84, aunque el X/Y fuente tenga otro CRS.
        conf["coord_x"] = max(conf.get("coord_x", 0), 100)
        conf["coord_y"] = max(conf.get("coord_y", 0), 100)
        if not has_xy:
            notes["coord_x"] = notes["coord_y"] = "Derivable de WGS84 mediante transformacion a EPSG:9377."

    if not has_wgs and not has_xy:
        blockers.append("SIN_COORDENADAS_RECONOCIBLES")
        notes["longitud"] = notes["latitud"] = "No se detecto un par de coordenadas utilizable."

    # Solo una coordenada de un par es un error estructural; no mezclar columnas de pares distintos.
    if bool(recipe.lon_source) ^ bool(recipe.lat_source):
        blockers.append("PAR_WGS84_INCOMPLETO")
    if bool(recipe.x_source) ^ bool(recipe.y_source):
        blockers.append("PAR_XY_INCOMPLETO")

    return candidates, blockers, warnings


def detect_mapping(df: pd.DataFrame) -> Detection:
    h = _header_map(df)
    conf: dict[str, int] = {}
    notes: dict[str, str] = {}
    recipe = MappingRecipe(sheet_name=df.attrs.get("source_sheet", "AUTO"))

    recipe.id_source = _pick(h, ["GlobalID", "global_id", "id_enc", "d_id_enc", "uuid", "guid", "id encuesta", "id"])
    if recipe.id_source:
        conf["id_enc"] = 100 if normalize_header(recipe.id_source) in {"globalid", "global_id", "id_enc"} else 85
        notes["id_enc"] = "Se prioriza GlobalID/UUID; ObjectID no se usa como identificador estandar."
    else:
        conf["id_enc"] = 60
        notes["id_enc"] = "No existe ID estable; el historico recibira UUID5 deterministico basado en el contenido de la fila."

    recipe.comuna_source = _pick(h, [
        "cod_com", "d_cod_com", "Comuna o corregimiento", "comuna_corregimiento", "comuna", "codigo comuna", "cod_com", "codcomuna"
    ])
    if recipe.comuna_source:
        conf["cod_com"] = 95
        notes["cod_com"] = "Se valida y normaliza contra la tabla oficial de comunas/corregimientos."

    barrio_sources: list[str] = []
    for col in df.columns:
        norm = normalize_text(col)
        if re.search(r"\b(barrio|vereda)\b", norm) and not re.search(r"codigo|cod\b", norm):
            barrio_sources.append(str(col))
    single = _pick(h, ["cod_bar", "d_cod_bar", "barrio", "vereda", "barrio o vereda", "nombre barrio", "nombre vereda"])
    if single and single not in barrio_sources:
        barrio_sources.insert(0, single)
    recipe.barrio_sources = barrio_sources
    if barrio_sources:
        conf["cod_bar"] = 92
        notes["cod_bar"] = "Se toma el primer campo barrio/vereda diligenciado y se resuelve contra el catalogo oficial."

    candidates, coord_blockers, coord_warnings = _coordinate_detection(df, h, recipe, conf, notes)

    recipe.fecha_source = _pick(h, ["fecha", "d_fecha", "fecha encuesta", "fecha captura", "CreationDate", "creation date"])
    if recipe.fecha_source:
        conf["fecha"] = 85 if normalize_header(recipe.fecha_source) == "creationdate" else 95
        notes["fecha"] = "CreationDate puede respaldar la fecha de creacion, pero no sustituye los metadatos start/end."

    recipe.start_source = _pick(h, ["inicio_dt", "d_inicio_dt", "hr_inicio", "d_hr_inicio", "start", "inicio", "fecha inicio", "hora inicio", "starttime", "f_inicio"])
    recipe.end_source = _pick(h, ["hr_fin", "d_hr_fin", "fin_dt", "end", "fin", "fecha fin", "hora fin", "endtime", "f_fin"])
    if recipe.start_source:
        conf["hr_inicio"] = 100
    else:
        conf["hr_inicio"] = 0
        notes["hr_inicio"] = "No se sintetiza desde CreationDate: se requiere start/hora inicio real."
    if recipe.end_source:
        conf["hr_fin"] = 100
    else:
        conf["hr_fin"] = 0
        notes["hr_fin"] = "No se sintetiza desde EditDate: una edicion posterior no equivale al fin de captura."

    recipe.device_source = _pick(h, ["disposit", "d_disposit", "deviceid", "device id", "dispositivo", "dispositivo utilizado", "disposit"])
    if recipe.device_source:
        conf["disposit"] = 100
    else:
        conf["disposit"] = 0
        notes["disposit"] = "No recuperable si el Survey original no capturo deviceid u otro campo equivalente."

    recipe.manzana_source = _pick(h, ["d_cod_manz", "codigo manzana", "cod_manz", "manzana", "manzana catastral"])
    conf["cod_manz"] = 100 if recipe.manzana_source else 0

    recipe.observ_source = _pick(h, ["d_observ", "observaciones", "observacion", "obs", "notas referenciador", "observ"])
    if recipe.observ_source:
        conf["observ"] = 90
    else:
        # El campo es obligatorio en el modelo, pero el valor puede quedar vacio si no existe una nota.
        conf["observ"] = 0
        notes["observ"] = "No se reutilizan respuestas tematicas como observaciones del referenciador. El campo se crea, pero una celda vacia no se interpreta como error de calidad."

    blockers = list(dict.fromkeys(coord_blockers))
    warnings = list(dict.fromkeys(coord_warnings))
    return Detection(recipe=recipe, confidence=conf, notes=notes, crs_candidates=candidates, blockers=blockers, warnings=warnings)


def recipe_column_compatibility(df: pd.DataFrame, recipe: MappingRecipe) -> tuple[bool, list[str]]:
    missing: list[str] = []
    for attr in (
        "id_source", "comuna_source", "lon_source", "lat_source", "x_source", "y_source",
        "fecha_source", "start_source", "end_source", "device_source", "manzana_source", "observ_source",
    ):
        val = getattr(recipe, attr)
        if val and val not in df.columns:
            missing.append(f"{attr}:{val}")
    for val in recipe.barrio_sources or []:
        if val not in df.columns:
            missing.append(f"barrio_sources:{val}")
    return (not missing), missing
