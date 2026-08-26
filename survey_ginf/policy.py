from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import hashlib
import json
import tomllib
from typing import Any


DEFAULT_WEIGHTS = {
    "id_ok": 10,
    "comuna_ok": 8,
    "barrio_ok": 8,
    "territorio_rel_ok": 8,
    "wgs84_ok": 10,
    "magna_ok": 8,
    "coord_pair_ok": 10,
    "fecha_ok": 6,
    "inicio_ok": 5,
    "fin_ok": 5,
    "device_ok": 5,
    "observ_atributo_ok": 2,
    "manzana_ok": 3,
    "control_asterisco_ok": 6,
    "ubicacion_medellin_ok": 6,
}

DEFAULT_PENALTIES = {
    "posible_lonlat_invertidas": 20,
    "alerta_coordenada_muy_repetida": 5,
    "firma_estandar_repetida": 2,
    "alerta_duracion_extrema": 5,
}

DEFAULT_RULE_CODES = {
    "id_ok": "GINF-10.4-ID",
    "comuna_ok": "GINF-10.4-COM",
    "barrio_ok": "GINF-10.4-BAR",
    "territorio_rel_ok": "GINF-10.4-TERR",
    "wgs84_ok": "GINF-10.4-WGS84",
    "dec_6_ok": "GINF-10.4-DEC6",
    "magna_ok": "GINF-10.4-ON",
    "coord_pair_ok": "GINF-10.4-COORD-CONS",
    "fecha_ok": "GINF-10.4-FECHA",
    "inicio_ok": "GINF-10.4-INICIO",
    "fin_ok": "GINF-10.4-FIN",
    "device_ok": "GINF-10.4-DISP",
    "observ_atributo_ok": "GINF-10.4-OBS",
    "manzana_ok": "GINF-10.4-MANZ",
    "control_asterisco_ok": "GINF-10.4-NOMANIP",
    "ubicacion_medellin_ok": "GINF-SPATIAL-BBOX",
    "coord_fuente_conflicto": "GINF-SPATIAL-SOURCE-CONFLICT",
    "posible_lonlat_invertidas": "GINF-SPATIAL-SWAP",
    "alerta_coordenada_muy_repetida": "GINF-SPATIAL-REPEAT",
    "firma_estandar_repetida": "GINF-DATA-DUP-SIGNATURE",
    "alerta_duracion_extrema": "GINF-TIME-DURATION",
}


@dataclass(frozen=True)
class QualityPolicy:
    policy_id: str = "DE-GINF-018-10.4"
    version: str = "7.0"
    coordinate_tolerance_m: float = 1.0
    medellin_bbox: tuple[float, float, float, float] = (-75.75, 6.05, -75.45, 6.40)
    duplicate_coordinate_threshold: int = 25
    min_duration_seconds: float = 5.0
    max_duration_minutes: float = 480.0
    review_score_threshold: float = 70.0
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    penalties: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_PENALTIES))
    rule_codes: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_RULE_CODES))
    source_path: str | None = None

    @property
    def fingerprint(self) -> str:
        payload = {
            "policy_id": self.policy_id,
            "version": self.version,
            "coordinate_tolerance_m": self.coordinate_tolerance_m,
            "medellin_bbox": list(self.medellin_bbox),
            "duplicate_coordinate_threshold": self.duplicate_coordinate_threshold,
            "min_duration_seconds": self.min_duration_seconds,
            "max_duration_minutes": self.max_duration_minutes,
            "review_score_threshold": self.review_score_threshold,
            "weights": self.weights,
            "penalties": self.penalties,
            "rule_codes": self.rule_codes,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "version": self.version,
            "fingerprint": self.fingerprint,
            "coordinate_tolerance_m": self.coordinate_tolerance_m,
            "medellin_bbox": list(self.medellin_bbox),
            "duplicate_coordinate_threshold": self.duplicate_coordinate_threshold,
            "min_duration_seconds": self.min_duration_seconds,
            "max_duration_minutes": self.max_duration_minutes,
            "review_score_threshold": self.review_score_threshold,
            "weights": self.weights,
            "penalties": self.penalties,
            "rule_codes": self.rule_codes,
            "source_path": self.source_path,
        }


def load_policy(path: str | Path | None = None) -> QualityPolicy:
    if path is None:
        return QualityPolicy()
    p = Path(path)
    raw = tomllib.loads(p.read_text(encoding="utf-8"))
    meta = raw.get("policy") or {}
    spatial = raw.get("spatial") or {}
    temporal = raw.get("temporal") or {}
    review = raw.get("review") or {}
    quality = raw.get("quality") or {}
    rules = raw.get("rules") or {}

    bbox = tuple(float(x) for x in spatial.get("medellin_bbox", QualityPolicy.medellin_bbox))
    if len(bbox) != 4:
        raise ValueError("policy.spatial.medellin_bbox debe tener 4 valores")
    weights = dict(DEFAULT_WEIGHTS)
    weights.update({str(k): float(v) for k, v in (quality.get("weights") or {}).items()})
    penalties = dict(DEFAULT_PENALTIES)
    penalties.update({str(k): float(v) for k, v in (quality.get("penalties") or {}).items()})
    rule_codes = dict(DEFAULT_RULE_CODES)
    rule_codes.update({str(k): str(v) for k, v in rules.items()})

    return QualityPolicy(
        policy_id=str(meta.get("id", "DE-GINF-018-10.4")),
        version=str(meta.get("version", "7.0")),
        coordinate_tolerance_m=float(spatial.get("coordinate_tolerance_m", 1.0)),
        medellin_bbox=bbox,  # type: ignore[arg-type]
        duplicate_coordinate_threshold=int(spatial.get("duplicate_coordinate_threshold", 25)),
        min_duration_seconds=float(temporal.get("min_duration_seconds", 5.0)),
        max_duration_minutes=float(temporal.get("max_duration_minutes", 480.0)),
        review_score_threshold=float(review.get("quality_score_threshold", 70.0)),
        weights=weights,
        penalties=penalties,
        rule_codes=rule_codes,
        source_path=str(p.resolve()),
    )
