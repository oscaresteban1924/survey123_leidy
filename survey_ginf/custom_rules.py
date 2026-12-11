from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import re
import regex
import time
import tomllib
from typing import Any

import pandas as pd

NO_DATA_VALUES = {"", "no disponible", "nan", "none", "null", "<na>"}
ALLOWED_OPERATORS = {"required", "regex", "range", "allowed_values", "equals_field", "not_equals_field"}
ALLOWED_SEVERITY = {"INFO", "WARN", "ERROR"}


@dataclass(frozen=True)
class CustomRule:
    rule_id: str
    field: str
    operator: str
    severity: str = "WARN"
    message: str = ""
    pattern: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    values: tuple[str, ...] = ()
    other_field: str | None = None
    when_field: str | None = None
    when_values: tuple[str, ...] = ()


@dataclass(frozen=True)
class RulePack:
    pack_id: str = "GINF-CUSTOM"
    version: str = "7.0"
    rules: tuple[CustomRule, ...] = ()
    source_path: str | None = None

    @property
    def fingerprint(self) -> str:
        payload = {
            "pack_id": self.pack_id,
            "version": self.version,
            "rules": [r.__dict__ for r in self.rules],
        }
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    def as_dict(self) -> dict[str, Any]:
        return {"pack_id": self.pack_id, "version": self.version, "fingerprint": self.fingerprint,
                "rule_count": len(self.rules), "source_path": self.source_path}


def load_rulepack(path: str | Path | None = None) -> RulePack:
    if path is None:
        return RulePack()
    p = Path(path)
    raw = tomllib.loads(p.read_text(encoding="utf-8"))
    meta = raw.get("rulepack") or {}
    rules_raw = raw.get("rule") or []
    rules: list[CustomRule] = []
    ids: set[str] = set()
    for item in rules_raw:
        rid = str(item.get("id") or "").strip()
        field = str(item.get("field") or "").strip()
        op = str(item.get("operator") or "").strip().lower()
        severity = str(item.get("severity") or "WARN").strip().upper()
        if not rid or not field: raise ValueError("Cada regla requiere id y field")
        if rid in ids: raise ValueError(f"ID de regla duplicado: {rid}")
        if op not in ALLOWED_OPERATORS: raise ValueError(f"Operador no permitido en {rid}: {op}")
        if severity not in ALLOWED_SEVERITY: raise ValueError(f"Severidad no permitida en {rid}: {severity}")
        ids.add(rid)
        rules.append(CustomRule(
            rule_id=rid, field=field, operator=op, severity=severity,
            message=str(item.get("message") or rid),
            pattern=str(item["pattern"]) if item.get("pattern") is not None else None,
            min_value=float(item["min"]) if item.get("min") is not None else None,
            max_value=float(item["max"]) if item.get("max") is not None else None,
            values=tuple(str(x) for x in (item.get("values") or [])),
            other_field=str(item["other_field"]) if item.get("other_field") else None,
            when_field=str(item["when_field"]) if item.get("when_field") else None,
            when_values=tuple(str(x) for x in (item.get("when_values") or [])),
        ))
    return RulePack(str(meta.get("id") or "GINF-CUSTOM"), str(meta.get("version") or "7.0"), tuple(rules), str(p.resolve()))


def _blank_series(s: pd.Series) -> pd.Series:
    return s.isna() | s.astype(str).str.strip().str.casefold().isin(NO_DATA_VALUES)


def _scope_mask(df: pd.DataFrame, rule: CustomRule) -> pd.Series:
    mask = pd.Series(True, index=df.index)
    if rule.when_field:
        if rule.when_field not in df.columns:
            return pd.Series(False, index=df.index)
        if rule.when_values:
            vals = {x.casefold() for x in rule.when_values}
            mask &= df[rule.when_field].astype(str).str.strip().str.casefold().isin(vals)
        else:
            mask &= ~_blank_series(df[rule.when_field])
    return mask


def evaluate_rulepack(df: pd.DataFrame, pack: RulePack) -> pd.DataFrame:
    hits: list[dict[str, Any]] = []
    deadline = time.monotonic() + 5
    for r in pack.rules:
        referenced = [r.field]
        if r.when_field:
            referenced.append(r.when_field)
        if r.operator in {"equals_field", "not_equals_field"}:
            referenced.append(r.other_field or "")
        missing = [name for name in referenced if name not in df.columns]
        if missing:
            hits.append({"row_index": None, "id_enc": "", "rule_id": r.rule_id, "severity": r.severity,
                         "field": r.field, "message": f"CAMPO_NO_EXISTE: {missing}: {r.message}", "value": ""})
            continue
        s = df[r.field]
        scope = _scope_mask(df, r)
        fail = pd.Series(False, index=df.index)
        if r.operator == "required":
            fail = _blank_series(s)
        elif r.operator == "regex":
            if not r.pattern: raise ValueError(f"{r.rule_id}: regex exige pattern")
            if len(r.pattern) > 1000:
                raise ValueError(f'{r.rule_id}: expresión demasiado extensa (máximo 1000 caracteres).')
            try:
                pattern = regex.compile(r.pattern, regex.VERSION0)
                def matches(value):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or len(value) > 32767:
                        raise TimeoutError()
                    return bool(pattern.fullmatch(value, timeout=min(0.05, remaining)))
                fail = ~s.astype(str).map(matches)
            except (TimeoutError, regex.error, RecursionError) as exc:
                raise ValueError(f'{r.rule_id}: no se pudo completar la expresión dentro de los límites de seguridad; simplifíquela.') from exc
        elif r.operator == "range":
            n = pd.to_numeric(s, errors="coerce")
            fail = n.isna()
            if r.min_value is not None: fail |= n < r.min_value
            if r.max_value is not None: fail |= n > r.max_value
        elif r.operator == "allowed_values":
            vals = {x.casefold() for x in r.values}
            fail = ~s.astype(str).str.strip().str.casefold().isin(vals)
        elif r.operator in {"equals_field", "not_equals_field"}:
            if not r.other_field or r.other_field not in df.columns:
                raise ValueError(f"{r.rule_id}: {r.operator} exige other_field existente")
            eq = s.astype(str).str.strip().eq(df[r.other_field].astype(str).str.strip())
            fail = ~eq if r.operator == "equals_field" else eq
        fail &= scope
        for idx in df.index[fail]:
            hits.append({"row_index": int(idx) if isinstance(idx, int) else str(idx),
                         "id_enc": str(df.at[idx, "id_enc"]) if "id_enc" in df.columns else "",
                         "rule_id": r.rule_id, "severity": r.severity, "field": r.field,
                         "message": r.message, "value": str(df.at[idx, r.field])})
    return pd.DataFrame(hits, columns=["row_index", "id_enc", "rule_id", "severity", "field", "message", "value"])


def apply_rulepack(df: pd.DataFrame, audit: pd.DataFrame, pack: RulePack) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    out = audit.copy()
    out["custom_rules"] = "-"
    hits = evaluate_rulepack(df, pack)
    if hits.empty:
        return out, {"rulepack": pack.as_dict(), "hits": 0, "errors": 0, "warnings": 0}, hits
    row_hits = hits[hits["row_index"].notna()].copy()
    for idx, grp in row_hits.groupby("row_index"):
        try: i = int(idx)
        except Exception: continue
        codes = ";".join(grp["rule_id"].astype(str).tolist())
        out.at[i, "custom_rules"] = codes
        if (grp["severity"] == "ERROR").any():
            out.at[i, "estado"] = "REQUIERE_REVISION"
            old = str(out.at[i, "hallazgos"]) if "hallazgos" in out.columns else "-"
            label = "REGLA_CUSTOM:" + codes
            out.at[i, "hallazgos"] = label if old in {"", "-"} else f"{old}, {label}"
    summary = {"rulepack": pack.as_dict(), "hits": int(len(hits)),
               "errors": int((hits["severity"] == "ERROR").sum()),
               "warnings": int((hits["severity"] == "WARN").sum())}
    return out, summary, hits
