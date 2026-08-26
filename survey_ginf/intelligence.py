from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

from .textnorm import normalize_header
from .territory import TerritoryResolver


ALIASES: dict[str, tuple[str, ...]] = {
    "id_enc": ("globalid", "global id", "id encuesta", "uuid", "guid", "objectid", "id"),
    "cod_com": ("codigo comuna", "cod comuna", "comuna", "corregimiento", "comuna o corregimiento"),
    "cod_bar": ("codigo barrio", "cod barrio", "barrio", "vereda", "barrio vereda"),
    "longitud": ("longitud", "longitude", "lon", "x gps", "x wgs84", "x"),
    "latitud": ("latitud", "latitude", "lat", "y gps", "y wgs84", "y"),
    "coord_x": ("coordenada x", "coord x", "este", "easting", "x magna", "x origen nacional"),
    "coord_y": ("coordenada y", "coord y", "norte", "northing", "y magna", "y origen nacional"),
    "fecha": ("fecha", "creationdate", "fecha captura", "fecha encuesta"),
    "hr_inicio": ("hora inicio", "inicio", "start", "starttime", "fecha inicio"),
    "hr_fin": ("hora fin", "fin", "end", "endtime", "fecha fin"),
    "disposit": ("dispositivo", "deviceid", "device id", "device", "useragent", "modelo dispositivo"),
    "cod_manz": ("codigo manzana", "cod manzana", "manzana", "manzana catastral"),
    "observ": ("observaciones", "observacion", "notas", "nota referenciador", "comentarios"),
}


@dataclass(frozen=True)
class CandidateEvidence:
    standard_field: str
    source_column: str
    score: float
    header_score: float
    type_score: float
    value_score: float
    evidence: str


def _numeric_ratio(s: pd.Series) -> float:
    if s.dropna().empty:
        return 0.0
    return float(pd.to_numeric(s.dropna().iloc[:500], errors="coerce").notna().mean())


def _datetime_ratio(s: pd.Series) -> float:
    vals = s.dropna().iloc[:300]
    if vals.empty:
        return 0.0
    try:
        return float(pd.to_datetime(vals, errors="coerce", format="mixed").notna().mean())
    except Exception:
        return 0.0


def _unique_ratio(s: pd.Series) -> float:
    vals = s.dropna().astype(str)
    return float(vals.nunique() / len(vals)) if len(vals) else 0.0


def _header_score(field: str, col: str) -> float:
    c = normalize_header(col)
    return max(float(fuzz.token_set_ratio(c, normalize_header(alias))) for alias in ALIASES[field])


def _type_score(field: str, s: pd.Series) -> float:
    nr = _numeric_ratio(s)
    dr = _datetime_ratio(s) if field in {"fecha", "hr_inicio", "hr_fin"} else 0.0
    if field in {"longitud", "latitud", "coord_x", "coord_y"}:
        return 100.0 * nr
    if field in {"fecha", "hr_inicio", "hr_fin"}:
        return 100.0 * dr
    if field == "id_enc":
        return 100.0 * _unique_ratio(s)
    return 90.0 if nr < 0.95 else 55.0


def _territory_hit_rate(s: pd.Series, territory: TerritoryResolver, field: str) -> float:
    vals = s.dropna().astype(str).head(200)
    if vals.empty:
        return 0.0
    good = 0
    for value in vals:
        m = territory.resolve_comuna(value) if field == "cod_com" else territory.resolve_barrio(value)
        good += int(bool(m.code))
    return 100.0 * good / len(vals)


def _value_score(field: str, s: pd.Series, territory: TerritoryResolver | None) -> tuple[float, str]:
    vals = pd.to_numeric(s, errors="coerce")
    num = vals.dropna()
    if field == "longitud" and len(num):
        p = float(num.between(-75.9, -75.2).mean())
        return 100.0 * p, f"{p:.0%} en rango longitudinal Antioquia/Medellin"
    if field == "latitud" and len(num):
        p = float(num.between(5.8, 6.7).mean())
        return 100.0 * p, f"{p:.0%} en rango latitudinal Antioquia/Medellin"
    if field in {"coord_x", "coord_y"} and len(num):
        p = float((num.abs() > 100000).mean())
        return 100.0 * p, f"{p:.0%} con magnitud proyectada"
    if field in {"cod_com", "cod_bar"} and territory is not None:
        hit = _territory_hit_rate(s, territory, field)
        return hit, f"{hit:.1f}% resuelve contra catalogo"
    if field == "id_enc":
        u = 100.0 * _unique_ratio(s)
        return u, f"{u:.1f}% valores unicos"
    if field in {"fecha", "hr_inicio", "hr_fin"}:
        d = 100.0 * _datetime_ratio(s)
        return d, f"{d:.1f}% parseable fecha/hora"
    nonempty = float(s.notna().mean()) * 100.0
    return nonempty, f"{nonempty:.1f}% no vacio"


def mapping_evidence(df: pd.DataFrame, territory: TerritoryResolver | None = None,
                     fields: Iterable[str] | None = None, top_n: int = 5) -> pd.DataFrame:
    """Ranking explicable con poda en dos etapas.

    Primero usa nombre+tipo (barato) y luego ejecuta evidencia de valores/territorio
    solo sobre una lista corta. Esto es importante para XLSForm/exports con cientos de
    columnas y evita O(campos_estandar * columnas * filas * fuzzy_catalogo).
    """
    rows: list[dict[str, object]] = []
    shortlist_n = max(10, top_n * 3)
    for field in (fields or ALIASES.keys()):
        preliminary = []
        for col in df.columns:
            hs = _header_score(field, str(col))
            ts = _type_score(field, df[col])
            pre = 0.75 * hs + 0.25 * ts
            preliminary.append((pre, str(col), hs, ts))
        preliminary.sort(reverse=True)
        candidates: list[CandidateEvidence] = []
        for _, col, hs, ts in preliminary[:shortlist_n]:
            vs, ev = _value_score(field, df[col], territory)
            score = 0.55 * hs + 0.20 * ts + 0.25 * vs
            if field in {"cod_com", "cod_bar"} and territory is not None:
                score = 0.45 * hs + 0.15 * ts + 0.40 * vs
            candidates.append(CandidateEvidence(field, col, round(score, 2), round(hs, 2), round(ts, 2), round(vs, 2), ev))
        candidates.sort(key=lambda x: x.score, reverse=True)
        for rank, c in enumerate(candidates[:top_n], 1):
            rows.append({
                "campo_estandar": c.standard_field, "rank": rank, "columna_fuente": c.source_column,
                "score": c.score, "score_nombre": c.header_score, "score_tipo": c.type_score,
                "score_valores": c.value_score, "evidencia": c.evidence,
            })
    return pd.DataFrame(rows)


def mapping_risk_summary(evidence: pd.DataFrame, auto_threshold: float = 82.0, margin_threshold: float = 10.0) -> dict[str, object]:
    risks: list[str] = []
    if evidence.empty:
        return {"ok": False, "risks": ["SIN_EVIDENCIA"], "fields_low_confidence": []}
    lows: list[str] = []
    for field, group in evidence.groupby("campo_estandar"):
        g = group.sort_values("rank")
        top = float(g.iloc[0]["score"])
        second = float(g.iloc[1]["score"]) if len(g) > 1 else 0.0
        # cod_bar suele estar distribuido en varias columnas condicionales (una por
        # comuna/corregimiento); varios candidatos altos son esperables, no ambiguos.
        if str(field) == "cod_bar":
            if top < 70.0:
                lows.append(str(field))
        elif top < auto_threshold or top - second < margin_threshold:
            lows.append(str(field))
    if lows:
        risks.append("MAPPING_AMBIGUO:" + ",".join(lows))
    return {"ok": not risks, "risks": risks, "fields_low_confidence": lows}
