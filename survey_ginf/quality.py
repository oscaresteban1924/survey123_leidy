from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re

import numpy as np
import pandas as pd
from pyproj import Transformer

from .harmonizer import NO_DATA
from .territory import TerritoryResolver
from .anomalies import add_anomaly_signals
from .policy import QualityPolicy


@dataclass
class QualityResult:
    rows: pd.DataFrame
    summary: dict[str, object]


def _present(value: object) -> bool:
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass
    return str(value).strip() not in {"", NO_DATA}


def _valid_date(value: object) -> bool:
    if not _present(value) or not re.fullmatch(r"\d{4}/\d{2}/\d{2}", str(value).strip()):
        return False
    try:
        datetime.strptime(str(value).strip(), "%Y/%m/%d")
        return True
    except ValueError:
        return False


def _valid_time(value: object) -> bool:
    if not _present(value) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?", str(value).strip()):
        return False
    return True


def _six_decimal_aligned(value: object) -> bool:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return False
    if not np.isfinite(x):
        return False
    return abs(x * 1_000_000 - round(x * 1_000_000)) < 1e-5


def evaluate_quality(
    data: pd.DataFrame,
    provenance: pd.DataFrame,
    territory: TerritoryResolver,
    manzana_aplica: bool = False,
    coordinate_tolerance_m: float = 1.0,
    medellin_bbox: tuple[float, float, float, float] = (-75.75, 6.05, -75.45, 6.40),
    capture_mode: str = "HISTORICAL_EXPORT",  # HISTORICAL_EXPORT | PROSPECTIVE_CONTROLLED
    policy: QualityPolicy | None = None,
) -> QualityResult:
    if policy is None:
        policy = QualityPolicy(coordinate_tolerance_m=coordinate_tolerance_m, medellin_bbox=medellin_bbox)
    coordinate_tolerance_m = float(policy.coordinate_tolerance_m)
    medellin_bbox = tuple(policy.medellin_bbox)
    audit = pd.DataFrame(index=data.index)
    audit["fila"] = np.arange(2, len(data) + 2)

    for col in (
        "comuna_fuente", "barrio_fuente", "comuna_nombre", "barrio_nombre",
        "comuna_metodo", "barrio_metodo", "comuna_conf", "barrio_conf",
        "comuna_alternativas", "barrio_alternativas", "coord_fuente_crs",
        "coord_x_fuente_raw", "coord_y_fuente_raw", "coord_fuente_residual_m",
    ):
        if col in provenance.columns:
            audit[col] = provenance[col]
    audit["cod_com_prov"] = provenance["cod_com"].astype(str)
    audit["cod_bar_prov"] = provenance["cod_bar"].astype(str)

    audit["id_ok"] = data["id_enc"].map(_present) & ~data["id_enc"].duplicated(keep=False)
    audit["id_derivado"] = provenance["id_enc"].astype(str).str.startswith("derivado:")
    audit["comuna_ok"] = data["cod_com"].astype(str).isin(territory.comuna_codes)
    audit["barrio_ok"] = data["cod_bar"].astype(str).isin(territory.barrio_codes)

    relations = [
        territory.barrio_comuna_relation(b, c) if bool(b_ok) and bool(c_ok) else "NO_VERIFICABLE"
        for b, c, b_ok, c_ok in zip(data["cod_bar"], data["cod_com"], audit["barrio_ok"], audit["comuna_ok"])
    ]
    audit["territorio_rel_estado"] = relations
    audit["territorio_rel_ok"] = audit["territorio_rel_estado"].eq("OK")

    lon = pd.to_numeric(data["longitud"], errors="coerce")
    lat = pd.to_numeric(data["latitud"], errors="coerce")
    audit["wgs84_ok"] = lon.between(-180, 180) & lat.between(-90, 90)
    audit["dec_6_ok"] = [
        _six_decimal_aligned(lo) and _six_decimal_aligned(la) and bool(ok)
        for lo, la, ok in zip(lon, lat, audit["wgs84_ok"])
    ]

    min_lon, min_lat, max_lon, max_lat = medellin_bbox
    audit["ubicacion_medellin_ok"] = audit["wgs84_ok"] & lon.between(min_lon, max_lon) & lat.between(min_lat, max_lat)
    audit["alerta_fuera_medellin"] = audit["wgs84_ok"] & ~audit["ubicacion_medellin_ok"]
    audit["alerta_cero_cero"] = audit["wgs84_ok"] & lon.abs().lt(1e-12) & lat.abs().lt(1e-12)

    xx = pd.to_numeric(data["coord_x"], errors="coerce")
    yy = pd.to_numeric(data["coord_y"], errors="coerce")
    audit["magna_ok"] = xx.between(3_600_000, 5_800_000) & yy.between(1_000_000, 3_400_000)

    dist = pd.Series(np.nan, index=data.index, dtype=float)
    valid_pair = audit["wgs84_ok"] & audit["magna_ok"]
    if valid_pair.any():
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:9377", always_xy=True)
        px, py = transformer.transform(lon[valid_pair].tolist(), lat[valid_pair].tolist())
        dist.loc[valid_pair] = np.hypot(np.asarray(px, dtype=float) - xx[valid_pair].to_numpy(dtype=float), np.asarray(py, dtype=float) - yy[valid_pair].to_numpy(dtype=float))
    audit["coord_consistencia_m"] = dist.round(3)
    audit["coord_pair_ok"] = valid_pair & dist.le(coordinate_tolerance_m)

    if "coord_fuente_residual_m" in provenance.columns:
        source_res = pd.to_numeric(provenance["coord_fuente_residual_m"], errors="coerce")
        audit["coord_fuente_conflicto"] = source_res.notna() & source_res.gt(coordinate_tolerance_m)
    else:
        audit["coord_fuente_conflicto"] = False

    audit["fecha_ok"] = data["fecha"].map(_valid_date)
    audit["inicio_ok"] = data["hr_inicio"].map(_valid_time)
    audit["fin_ok"] = data["hr_fin"].map(_valid_time)
    audit["device_ok"] = data["disposit"].map(_present)
    audit["observ_tiene_valor"] = data["observ"].map(_present)
    # El campo observaciones existe siempre en el modelo; una nota vacia es valida.
    audit["observ_atributo_ok"] = "observ" in data.columns
    audit["manzana_ok"] = data["cod_manz"].map(_present) if manzana_aplica else True

    audit["lonlat_prov"] = provenance["longitud"].astype(str)
    audit["fecha_prov"] = provenance["fecha"].astype(str)
    audit["inicio_prov"] = provenance["hr_inicio"].astype(str)
    audit["fin_prov"] = provenance["hr_fin"].astype(str)
    audit["device_prov"] = provenance["disposit"].astype(str)
    audit["observ_prov"] = provenance["observ"].astype(str)

    controlled = capture_mode.upper() == "PROSPECTIVE_CONTROLLED"
    audit["control_asterisco"] = "VERIFICADO_POR_MODELO_CONTROLADO" if controlled else "NO_VERIFICABLE_EN_EXPORT_HISTORICO"
    audit["control_asterisco_ok"] = bool(controlled)

    required_data_checks = [
        "id_ok", "comuna_ok", "barrio_ok", "territorio_rel_ok",
        "wgs84_ok", "dec_6_ok", "magna_ok", "coord_pair_ok",
        "fecha_ok", "inicio_ok", "fin_ok", "device_ok", "observ_atributo_ok", "manzana_ok",
    ]
    audit["conforme_datos"] = audit[required_data_checks].all(axis=1) & ~audit["coord_fuente_conflicto"]
    audit["conforme_verificable"] = audit["conforme_datos"] & audit["control_asterisco_ok"]
    # Alias de compatibilidad: en v4 "conforme" significa estrictamente verificable.
    audit["conforme"] = audit["conforme_verificable"]

    base_checks = [
        "id_ok", "comuna_ok", "barrio_ok", "territorio_rel_ok",
        "wgs84_ok", "dec_6_ok", "magna_ok", "coord_pair_ok", "fecha_ok", "observ_atributo_ok",
    ]
    audit["base_geo_ok"] = audit[base_checks].all(axis=1) & ~audit["coord_fuente_conflicto"]
    historic_gap_checks = ["inicio_ok", "fin_ok", "device_ok", "manzana_ok"]
    audit["brecha_hist"] = ~audit[historic_gap_checks].all(axis=1)

    labels = {
        "id_ok": "ID", "comuna_ok": "cod_com", "barrio_ok": "cod_bar",
        "territorio_rel_ok": "barrio_comuna", "wgs84_ok": "WGS84",
        "dec_6_ok": "6_dec", "magna_ok": "EPSG9377", "coord_pair_ok": "coordenadas_no_coinciden",
        "fecha_ok": "fecha", "inicio_ok": "hr_inicio", "fin_ok": "hr_fin",
        "device_ok": "disposit", "observ_atributo_ok": "atributo_observ", "manzana_ok": "cod_manz",
    }

    def missing_list(row: pd.Series) -> str:
        issues = [labels[c] for c in required_data_checks if not bool(row[c])]
        if bool(row.get("coord_fuente_conflicto", False)):
            issues.append("XY_fuente_conflicta_con_WGS84")
        if bool(row.get("alerta_fuera_medellin", False)):
            issues.append("ALERTA_fuera_Medellin")
        if bool(row.get("alerta_cero_cero", False)):
            issues.append("ALERTA_0_0")
        if bool(row.get("id_derivado", False)):
            issues.append("ID_derivado")
        return ", ".join(issues) or "-"

    audit["hallazgos"] = audit.apply(missing_list, axis=1)
    audit["estado"] = np.select(
        [
            audit["conforme_verificable"],
            audit["conforme_datos"] & ~audit["control_asterisco_ok"],
            audit["base_geo_ok"] & audit["brecha_hist"],
        ],
        [
            "CONFORME_VERIFICABLE",
            "CONFORME_DATOS_NO_VERIFICABLE_ORIGEN",
            "ESTANDARIZADO_BRECHA_HIST",
        ],
        default="REQUIERE_REVISION",
    )

    # V6: senales de anomalia y puntuacion explicable. No corrigen ni descartan
    # registros automaticamente; priorizan la cola de revision humana.
    audit, anomaly_summary = add_anomaly_signals(data, audit, policy=policy)
    extra_issue_cols = {
        "posible_lonlat_invertidas": "ALERTA_lonlat_invertidas",
        "alerta_coordenada_muy_repetida": "ALERTA_coordenada_repetida",
        "firma_estandar_repetida": "ALERTA_firma_estandar_repetida",
        "alerta_duracion_extrema": "ALERTA_duracion_extrema",
    }
    for col, label in extra_issue_cols.items():
        audit.loc[audit[col].astype(bool), "hallazgos"] = audit.loc[audit[col].astype(bool), "hallazgos"].apply(
            lambda x, label=label: label if x in {"", "-"} else f"{x}, {label}"
        )

    # V6: cada hallazgo queda ligado a una regla estable. Esto permite cambiar
    # mensajes o umbrales sin perder la trazabilidad normativa de la decisión.
    failure_checks = list(required_data_checks)
    alert_true = [
        "coord_fuente_conflicto", "posible_lonlat_invertidas",
        "alerta_coordenada_muy_repetida", "firma_estandar_repetida",
        "alerta_duracion_extrema",
    ]
    def _codes(row: pd.Series) -> str:
        codes: list[str] = []
        for c in failure_checks:
            if c in row and not bool(row[c]):
                code = policy.rule_codes.get(c)
                if code:
                    codes.append(code)
        for c in alert_true:
            if c in row and bool(row[c]):
                code = policy.rule_codes.get(c)
                if code:
                    codes.append(code)
        return ";".join(dict.fromkeys(codes)) or "-"
    audit["reglas_ginf"] = audit.apply(_codes, axis=1)
    audit["policy_id"] = policy.policy_id
    audit["policy_version"] = policy.version
    audit["policy_fingerprint"] = policy.fingerprint

    n = len(audit)
    summary = {
        "registros": n,
        "conformes_verificables": int(audit["conforme_verificable"].sum()),
        "conformes_datos_no_verificables_origen": int((audit["estado"] == "CONFORME_DATOS_NO_VERIFICABLE_ORIGEN").sum()),
        # compatibilidad con consumidores v3
        "conformes": int(audit["conforme_verificable"].sum()),
        "no_conformes": int((~audit["conforme_verificable"]).sum()),
        "porcentaje_conforme_verificable": round(float(audit["conforme_verificable"].mean() * 100), 2) if n else 0.0,
        "estandarizados_con_brecha_historica": int((audit["estado"] == "ESTANDARIZADO_BRECHA_HIST").sum()),
        "requieren_revision": int((audit["estado"] == "REQUIERE_REVISION").sum()),
        "porcentaje_base_geo_ok": round(float(audit["base_geo_ok"].mean() * 100), 2) if n else 0.0,
        "faltan_inicio": int((~audit["inicio_ok"]).sum()),
        "faltan_fin": int((~audit["fin_ok"]).sum()),
        "faltan_dispositivo": int((~audit["device_ok"]).sum()),
        "observaciones_con_valor": int(audit["observ_tiene_valor"].sum()),
        "observaciones_vacias": int((~audit["observ_tiene_valor"]).sum()),
        "faltan_manzana": int((~audit["manzana_ok"]).sum()) if manzana_aplica else 0,
        "barrios_no_resueltos": int((~audit["barrio_ok"]).sum()),
        "comunas_no_resueltas": int((~audit["comuna_ok"]).sum()),
        "relaciones_barrio_comuna_inconsistentes": int((audit["territorio_rel_estado"] == "INCONSISTENTE").sum()),
        "relaciones_barrio_comuna_no_verificables": int((audit["territorio_rel_estado"] == "NO_VERIFICABLE").sum()),
        "coordenadas_wgs84_invalidas_o_faltantes": int((~audit["wgs84_ok"]).sum()),
        "coordenadas_magna_invalidas_o_faltantes": int((~audit["magna_ok"]).sum()),
        "pares_coordenadas_inconsistentes": int((audit["wgs84_ok"] & audit["magna_ok"] & ~audit["coord_pair_ok"]).sum()),
        "pares_fuente_xy_conflictivos": int(audit["coord_fuente_conflicto"].sum()),
        "alertas_fuera_bbox_medellin": int(audit["alerta_fuera_medellin"].sum()),
        "alertas_cero_cero": int(audit["alerta_cero_cero"].sum()),
        "ids_derivados": int(audit["id_derivado"].sum()),
        "bbox_medellin_advertencia": [min_lon, min_lat, max_lon, max_lat],
        "tolerancia_coordenadas_m": coordinate_tolerance_m,
        "policy": policy.as_dict(),
        "capture_mode": capture_mode,
        "catalogos": territory.catalog_summary(),
        "nota_trazabilidad": (
            "El cumplimiento de valores y el cumplimiento del mecanismo de captura se reportan por separado. "
            "Un export historico, por si solo, no demuestra que longitud/latitud o fecha/hora no hayan sido manipulados en el dispositivo."
        ),
        "anomalias_v7": anomaly_summary,
        "anomalias_v6": anomaly_summary,
        "anomalias_v5": anomaly_summary,
    }
    return QualityResult(rows=audit, summary=summary)
