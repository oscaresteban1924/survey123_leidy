from __future__ import annotations

import numpy as np
import pandas as pd

from .policy import QualityPolicy


def _parse_seconds(value: object) -> float | None:
    try:
        parts = [int(x) for x in str(value).split(":")]
        if len(parts) == 2:
            h, m = parts; s = 0
        elif len(parts) == 3:
            h, m, s = parts
        else:
            return None
        if not (0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59):
            return None
        return h * 3600 + m * 60 + s
    except Exception:
        return None


def add_anomaly_signals(data: pd.DataFrame, audit: pd.DataFrame, policy: QualityPolicy | None = None) -> tuple[pd.DataFrame, dict[str, object]]:
    policy = policy or QualityPolicy()
    a = audit.copy()
    lon = pd.to_numeric(data.get("longitud"), errors="coerce")
    lat = pd.to_numeric(data.get("latitud"), errors="coerce")

    min_lon, min_lat, max_lon, max_lat = policy.medellin_bbox
    swapped_med = lat.between(min_lon, max_lon) & lon.between(min_lat, max_lat)
    a["posible_lonlat_invertidas"] = (~a.get("ubicacion_medellin_ok", False).astype(bool)) & swapped_med.fillna(False)

    coords = pd.DataFrame({"lon": lon.round(6), "lat": lat.round(6)})
    valid = lon.notna() & lat.notna()
    counts = coords[valid].groupby(["lon", "lat"]).size()
    key_counts = {(float(k[0]), float(k[1])): int(v) for k, v in counts.items()}
    a["repeticiones_misma_coordenada"] = [key_counts.get((float(x), float(y)), 0) if pd.notna(x) and pd.notna(y) else 0 for x, y in zip(coords.lon, coords.lat)]
    # Umbral alto: solo señal, nunca bloquea por sí sola.
    a["alerta_coordenada_muy_repetida"] = a["repeticiones_misma_coordenada"].ge(policy.duplicate_coordinate_threshold)

    std_cols = [c for c in ("cod_com", "cod_bar", "longitud", "latitud", "fecha", "hr_inicio", "hr_fin", "disposit") if c in data.columns]
    canon = data[std_cols].copy()
    missing_tokens = {"", "No disponible", "No aplica", "nan", "None", "<NA>"}
    completeness = canon.apply(lambda r: sum(str(v).strip() not in missing_tokens for v in r), axis=1)
    content_hash = pd.util.hash_pandas_object(canon.fillna("<NA>").astype(str), index=False)
    # Solo se trata como firma repetida cuando hay suficiente informacion para comparar.
    # Evita llamar "duplicadas" a encuestas historicas que comparten muchos campos faltantes.
    a["firma_estandar_repetida"] = content_hash.duplicated(keep=False) & completeness.ge(max(6, len(std_cols)-1))

    start_s = data["hr_inicio"].map(_parse_seconds) if "hr_inicio" in data else pd.Series(None, index=data.index)
    end_s = data["hr_fin"].map(_parse_seconds) if "hr_fin" in data else pd.Series(None, index=data.index)
    duration = []
    end_before = []
    for s, e in zip(start_s, end_s):
        if s is None or e is None:
            duration.append(np.nan); end_before.append(False); continue
        end_before.append(e < s)
        d = e - s if e >= s else (e + 86400 - s)
        duration.append(d / 60.0)
    a["duracion_min"] = duration
    a["hora_fin_anterior_inicio"] = end_before
    a["alerta_duracion_extrema"] = pd.to_numeric(a["duracion_min"], errors="coerce").apply(lambda x: False if pd.isna(x) else x < (policy.min_duration_seconds/60.0) or x > policy.max_duration_minutes)

    weights = policy.weights
    score = pd.Series(0.0, index=a.index)
    denom = 0.0
    for col, weight in weights.items():
        if col in a.columns:
            score += a[col].astype(bool).astype(float) * float(weight)
            denom += float(weight)
    score = 100.0 * score / max(denom, 1.0)
    penalty = pd.Series(0.0, index=a.index)
    for col, weight in policy.penalties.items():
        if col in a.columns:
            penalty += a[col].astype(bool).astype(float) * float(weight)
    a["quality_score"] = (score - penalty).clip(0, 100).round(1)
    a["severidad"] = pd.cut(a["quality_score"], bins=[-1, 49.9, 69.9, 84.9, 100], labels=["CRITICA", "ALTA", "MEDIA", "BAJA"]).astype(str)

    summary = {
        "posibles_lonlat_invertidas": int(a["posible_lonlat_invertidas"].sum()),
        "coordenadas_muy_repetidas_registros": int(a["alerta_coordenada_muy_repetida"].sum()),
        "firmas_estandar_repetidas": int(a["firma_estandar_repetida"].sum()),
        "duraciones_extremas": int(a["alerta_duracion_extrema"].sum()),
        "quality_score_promedio": round(float(a["quality_score"].mean()), 2) if len(a) else 0.0,
        "quality_score_p10": round(float(a["quality_score"].quantile(.10)), 2) if len(a) else 0.0,
        "policy_fingerprint": policy.fingerprint,
        "duplicate_coordinate_threshold": policy.duplicate_coordinate_threshold,
        "duration_range": [policy.min_duration_seconds, policy.max_duration_minutes],
    }
    return a, summary
