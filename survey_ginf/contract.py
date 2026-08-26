from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import hashlib
import math
import re
from typing import Any

import pandas as pd

from .schema import APP_VERSION, STANDARD_FIELDS, STANDARD_NAMES


DATE_RE = re.compile(r"^\d{4}/\d{2}/\d{2}$")
TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$")


@dataclass
class ContractIssue:
    severity: str
    code: str
    message: str
    row: int | None = None
    field: str | None = None


@dataclass
class ContractReport:
    ok: bool
    rows: int
    issues: list[ContractIssue] = field(default_factory=list)
    historical_sentinels: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract": "DE-GINF-018-10.4",
            "survey_ginf_version": APP_VERSION,
            "ok": self.ok,
            "rows": self.rows,
            "historical_sentinels": self.historical_sentinels,
            "issue_counts": {code: sum(1 for x in self.issues if x.code == code) for code in sorted({x.code for x in self.issues})},
            "issues": [x.__dict__ for x in self.issues[:100]],
        }


def data_contract() -> dict[str, Any]:
    """Portable, machine-readable contract for normalized outputs."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:survey-ginf:de-ginf-018:10.4:v7",
        "title": "Survey GINF normalized record",
        "description": "Contrato de datos operativo derivado del capitulo 10.4 de DE-GINF-018 V4.",
        "type": "object",
        "required": [f.name for f in STANDARD_FIELDS if f.required],
        "properties": {
            "id_enc": {"type": ["string", "null"], "description": "ID normalizado; para Survey123 prospectivo GlobalID es canonico."},
            "cod_com": {"type": ["string", "null"]},
            "cod_bar": {"type": ["string", "null"]},
            "longitud": {"type": ["number", "null"], "minimum": -180, "maximum": 180},
            "latitud": {"type": ["number", "null"], "minimum": -90, "maximum": 90},
            "coord_x": {"type": ["number", "null"], "description": "EPSG:9377 metros"},
            "coord_y": {"type": ["number", "null"], "description": "EPSG:9377 metros"},
            "fecha": {"type": ["string", "null"], "pattern": r"^(?:No disponible|\\d{4}/\\d{2}/\\d{2})$"},
            "hr_inicio": {"type": ["string", "null"], "pattern": r"^(?:No disponible|(?:[01]\\d|2[0-3]):[0-5]\\d(?::[0-5]\\d)?)$"},
            "hr_fin": {"type": ["string", "null"], "pattern": r"^(?:No disponible|(?:[01]\\d|2[0-3]):[0-5]\\d(?::[0-5]\\d)?)$"},
            "disposit": {"type": ["string", "null"]},
            "cod_manz": {"type": ["string", "null"]},
            "observ": {"type": ["string", "null"]},
        },
        "x-survey-ginf": {
            "version": APP_VERSION,
            "coordinate_reference": {"geographic": "EPSG:4326", "projected": "EPSG:9377"},
            "longitude_latitude_decimals": 6,
            "canonical_survey123_id": "GlobalID",
            "historical_missing_sentinel": "No disponible",
            "notes": "El contrato define estructura y dominios basicos. 'No disponible' se admite solo como brecha historica trazada; no equivale a conformidad. La conformidad territorial y el origen no manipulable se validan con la auditoria GINF.",
        },
    }



def contract_fingerprint() -> str:
    raw = json.dumps(data_contract(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def write_contract(path: str | Path) -> Path:
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data_contract(), ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() == ""


def validate_frame(df: pd.DataFrame, *, max_issues: int = 1000) -> ContractReport:
    issues: list[ContractIssue] = []
    missing = [c for c in STANDARD_NAMES if c not in df.columns]
    for c in missing:
        issues.append(ContractIssue("BLOCKER", "CONTRACT_MISSING_FIELD", f"Falta el campo estandar {c}.", field=c))
    if missing:
        return ContractReport(False, len(df), issues, {})

    def add(code: str, msg: str, idx: int, field: str):
        if len(issues) < max_issues:
            issues.append(ContractIssue("BLOCKER", code, msg, row=int(idx) + 2, field=field))

    sentinels: dict[str, int] = {}
    for field_name in STANDARD_NAMES:
        sentinels[field_name] = int(df[field_name].astype(str).str.strip().eq("No disponible").sum())
    sentinels = {k: v for k, v in sentinels.items() if v}

    for idx, row in df.iterrows():
        for field_name, lo, hi in (("longitud", -180, 180), ("latitud", -90, 90)):
            v = row[field_name]
            if _blank(v):
                continue
            try:
                x = float(v)
                if not math.isfinite(x) or not (lo <= x <= hi):
                    add("CONTRACT_COORD_RANGE", f"{field_name} fuera de rango: {v}", idx, field_name)
            except Exception:
                add("CONTRACT_COORD_TYPE", f"{field_name} no numerico: {v}", idx, field_name)
        for field_name in ("coord_x", "coord_y"):
            v = row[field_name]
            if _blank(v):
                continue
            try:
                if not math.isfinite(float(v)):
                    add("CONTRACT_PROJECTED_TYPE", f"{field_name} no finito: {v}", idx, field_name)
            except Exception:
                add("CONTRACT_PROJECTED_TYPE", f"{field_name} no numerico: {v}", idx, field_name)
        fecha_text = str(row["fecha"]).strip()
        if not _blank(row["fecha"]) and fecha_text != "No disponible" and not DATE_RE.match(fecha_text):
            add("CONTRACT_DATE_FORMAT", f"Fecha fuera de AAAA/MM/DD: {row['fecha']}", idx, "fecha")
        for field_name in ("hr_inicio", "hr_fin"):
            time_text = str(row[field_name]).strip()
            if not _blank(row[field_name]) and time_text != "No disponible" and not TIME_RE.match(time_text):
                add("CONTRACT_TIME_FORMAT", f"{field_name} fuera de formato 24 h: {row[field_name]}", idx, field_name)
        if len(issues) >= max_issues:
            break
    return ContractReport(not any(x.severity == "BLOCKER" for x in issues), len(df), issues, sentinels)


def validate_file(path: str | Path, sheet_name: str = "datos_estandar") -> ContractReport:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p)
    else:
        try:
            df = pd.read_excel(p, sheet_name=sheet_name)
        except ValueError:
            df = pd.read_excel(p)
    return validate_frame(df)
