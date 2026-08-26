from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from importlib import resources
import hashlib
import json
import re

import pandas as pd
from rapidfuzz import fuzz, process

from .textnorm import normalize_text


@dataclass(frozen=True)
class TerritorialMatch:
    code: str | None
    name: str | None
    comuna_code: str | None
    confidence: float
    method: str
    alternatives: tuple[str, ...] = field(default_factory=tuple)


def _clean_code(value: object) -> str | None:
    """Preserva exactamente el codigo oficial del catalogo."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "<na>", "<null>", "null", "nulo"}:
        return None
    if re.fullmatch(r"[+-]?\d+(?:\.0+)?", text):
        return str(int(float(text)))
    return text


def _code_key(value: object) -> str:
    text = _clean_code(value)
    if not text:
        return ""
    if re.fullmatch(r"\d+", text):
        return str(int(text))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _find_col(columns: Iterable[str], *candidates: str) -> str | None:
    norm = {normalize_text(c): c for c in columns}
    for candidate in candidates:
        key = normalize_text(candidate)
        if key in norm:
            return norm[key]
    for candidate in candidates:
        key = normalize_text(candidate)
        for n, original in norm.items():
            if n.startswith(key) or key.startswith(n):
                return original
    return None


class TerritoryResolver:
    """Resuelve códigos territoriales usando, por defecto, el catálogo Medellín integrado.

    Los archivos externos siguen soportados como override administrativo, pero ninguna GUI/CLI
    necesita solicitarlos para el uso normal.
    """

    MIN_SAFE_PREFIX = 12
    FUZZY_COMUNA = 90
    FUZZY_BARRIO = 92
    BUILTIN_RESOURCE = "resources/territory_catalog_medellin_v1.json"

    def __init__(self, comuna_xlsx: str | Path | None = None, barrios_xlsx: str | Path | None = None, barrios_csv: str | Path | None = None):
        self.comuna_xlsx = Path(comuna_xlsx) if comuna_xlsx else None
        self.barrios_xlsx = Path(barrios_xlsx) if barrios_xlsx else None
        self.barrios_csv = Path(barrios_csv) if barrios_csv else None
        self.comunas: list[dict] = []
        self.barrios: list[dict] = []
        self._catalog_issues: list[str] = []
        self.catalog_mode = "EXTERNAL" if (self.comuna_xlsx or self.barrios_xlsx) else "EMBEDDED"
        self.catalog_id = "external"
        self.catalog_version = "external"
        self.source_metadata: dict[str, object] = {}
        if self.catalog_mode == "EMBEDDED":
            self._load_builtin()
        else:
            if not self.comuna_xlsx or not self.barrios_xlsx:
                raise ValueError("Para override externo deben indicarse ambos archivos: comunas y barrios.")
            self._load_external()
        self._finalize_indexes()

    @classmethod
    def builtin(cls) -> "TerritoryResolver":
        return cls()

    def _load_builtin(self) -> None:
        resource = resources.files("survey_ginf").joinpath(self.BUILTIN_RESOURCE)
        data = json.loads(resource.read_text(encoding="utf-8"))
        self.catalog_id = str(data.get("catalog_id") or "medellin-integrado")
        self.catalog_version = str(data.get("catalog_version") or "1")
        self.source_metadata = dict(data.get("source") or {})
        for item in data.get("comunas", []):
            code = _clean_code(item.get("code")); name = str(item.get("name") or "").strip()
            if code and normalize_text(name):
                self.comunas.append({"code": code, "code_key": _code_key(code), "name": name, "norm": normalize_text(name)})
        comuna_by_norm = {r["norm"]: r["code"] for r in self.comunas}
        for item in data.get("barrios", []):
            code = _clean_code(item.get("code")); name = str(item.get("name") or "").strip()
            if not code or not normalize_text(name):
                continue
            ccode = comuna_by_norm.get(normalize_text(item.get("comuna_name"))) if item.get("comuna_name") else None
            self.barrios.append({
                "code": code, "code_key": _code_key(code), "name": name, "norm": normalize_text(name),
                "comuna_code": ccode, "source": "embedded",
            })

    def _load_external(self) -> None:
        assert self.comuna_xlsx is not None and self.barrios_xlsx is not None
        self.catalog_id = "external-files"
        self.catalog_version = "override"
        com = pd.read_excel(self.comuna_xlsx, dtype=str)
        c_code = _find_col(com.columns, "CODIGO")
        c_name = _find_col(com.columns, "NOMBRE")
        if not c_code or not c_name:
            raise ValueError("COMUNA.xlsx debe contener columnas CODIGO y NOMBRE.")
        for _, row in com.iterrows():
            code = _clean_code(row[c_code])
            name = None if pd.isna(row[c_name]) else str(row[c_name]).strip()
            if code and name and normalize_text(name):
                self.comunas.append({"code": code, "code_key": _code_key(code), "name": name, "norm": normalize_text(name)})
        comuna_by_norm = {r["norm"]: r["code"] for r in self.comunas}

        if self.barrios_csv and self.barrios_csv.exists():
            b = None
            for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
                try:
                    b = pd.read_csv(self.barrios_csv, dtype=str, encoding=enc, skip_blank_lines=True)
                    break
                except UnicodeDecodeError:
                    continue
            if b is None:
                raise ValueError(f"No fue posible leer {self.barrios_csv}")
            b_code = _find_col(b.columns, "codigo"); b_name = _find_col(b.columns, "nombre"); b_com = _find_col(b.columns, "limitecomunacorregimientoid")
            if b_code and b_name:
                for _, row in b.iterrows():
                    code = _clean_code(row[b_code]); name = None if pd.isna(row[b_name]) else str(row[b_name]).strip()
                    ccode = _clean_code(row[b_com]) if b_com else None
                    if code and name and normalize_text(name):
                        self.barrios.append({"code": code, "code_key": _code_key(code), "name": name, "norm": normalize_text(name), "comuna_code": ccode, "source": "csv"})

        bx = pd.read_excel(self.barrios_xlsx, dtype=str)
        x_code = _find_col(bx.columns, "CODIGO"); x_name = _find_col(bx.columns, "Barrio", "NOMBRE"); x_com = _find_col(bx.columns, "NOMBRE_COMUNA_CORREGIMIENTO")
        if not x_code or not x_name:
            raise ValueError("barrios.xlsx debe contener CODIGO y Barrio/NOMBRE.")
        seen = {(r["code_key"], r["norm"]) for r in self.barrios}
        for _, row in bx.iterrows():
            code = _clean_code(row[x_code]); name = None if pd.isna(row[x_name]) else str(row[x_name]).strip()
            if not code or not name or not normalize_text(name):
                continue
            ccode = None
            if x_com and not pd.isna(row[x_com]):
                ccode = comuna_by_norm.get(normalize_text(row[x_com]))
            key = (_code_key(code), normalize_text(name))
            if key not in seen:
                self.barrios.append({"code": code, "code_key": key[0], "name": name, "norm": key[1], "comuna_code": ccode, "source": "xlsx"})
                seen.add(key)

    def _finalize_indexes(self) -> None:
        seen_code: dict[str, set[str]] = {}
        seen_name: dict[str, set[str]] = {}
        for r in self.comunas:
            seen_code.setdefault(r["code_key"], set()).add(r["norm"])
            seen_name.setdefault(r["norm"], set()).add(r["code"])
        for key, names in seen_code.items():
            if len(names) > 1:
                self._catalog_issues.append(f"COMUNA_CODIGO_DUPLICADO:{key}:{sorted(names)}")
        for name, codes in seen_name.items():
            if len(codes) > 1:
                self._catalog_issues.append(f"COMUNA_NOMBRE_MULTICODIGO:{name}:{sorted(codes)}")
        self._comuna_by_code_key = {r["code_key"]: r for r in self.comunas}
        self._comuna_by_norm = {r["norm"]: r for r in self.comunas}

        self._barrios_by_norm: dict[str, list[dict]] = {}
        self._barrios_by_code_key: dict[str, list[dict]] = {}
        for row in self.barrios:
            self._barrios_by_norm.setdefault(row["norm"], []).append(row)
            self._barrios_by_code_key.setdefault(row["code_key"], []).append(row)
            if row.get("comuna_code") and _code_key(row["comuna_code"]) not in self._comuna_by_code_key:
                self._catalog_issues.append(f"BARRIO_COMUNA_INEXISTENTE:{row['code']}:{row['comuna_code']}")
        for key, rows in self._barrios_by_code_key.items():
            names = {r["norm"] for r in rows}; comunas = {r.get("comuna_code") for r in rows if r.get("comuna_code")}
            if len(names) > 1:
                self._catalog_issues.append(f"BARRIO_CODIGO_MULTINOMBRE:{key}:{sorted(names)}")
            if len(comunas) > 1:
                self._catalog_issues.append(f"BARRIO_CODIGO_MULTICOMUNA:{key}:{sorted(comunas)}")

    def _official_comuna_code(self, value: object) -> str | None:
        key = _code_key(value)
        if not key:
            return None
        row = self._comuna_by_code_key.get(key)
        return row["code"] if row else None

    @property
    def comuna_codes(self) -> set[str]:
        return {r["code"] for r in self.comunas}

    @property
    def barrio_codes(self) -> set[str]:
        return {r["code"] for r in self.barrios}

    @property
    def catalog_fingerprint(self) -> str:
        payload = {
            "comunas": sorted((r["code"], r["norm"]) for r in self.comunas),
            "barrios": sorted((r["code"], r["norm"], r.get("comuna_code") or "") for r in self.barrios),
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

    def catalog_validation(self) -> dict[str, object]:
        return {
            "ok": not self._catalog_issues, "issues": sorted(set(self._catalog_issues)), "fingerprint": self.catalog_fingerprint,
            "catalog_mode": self.catalog_mode, "catalog_id": self.catalog_id, "catalog_version": self.catalog_version,
            "comunas": len(self.comunas), "barrios": len(self.barrios),
            "barrios_sin_comuna_asociada": sum(1 for r in self.barrios if not r.get("comuna_code")),
        }

    def catalog_summary(self) -> dict[str, object]:
        return {
            "comunas_corregimientos_con_nombre": len(self.comunas), "barrios_veredas": len(self.barrios),
            "barrios_sin_comuna_asociada": sum(1 for r in self.barrios if not r.get("comuna_code")),
            "comuna_catalogo": str(self.comuna_xlsx) if self.comuna_xlsx else "Integrado en Survey GINF",
            "barrio_catalogo": str(self.barrios_xlsx) if self.barrios_xlsx else "Integrado en Survey GINF",
            "catalog_mode": self.catalog_mode, "catalog_id": self.catalog_id, "catalog_version": self.catalog_version,
            "catalog_fingerprint": self.catalog_fingerprint, "catalog_issues": len(set(self._catalog_issues)),
        }

    def resolve_comuna(self, value: object) -> TerritorialMatch:
        text = "" if value is None else str(value).strip()
        if not normalize_text(text):
            return TerritorialMatch(None, None, None, 0.0, "missing")

        m = re.match(r"^\s*([A-Za-z]*\d{1,3}|\d{1,3})\b", text)
        if m:
            key = _code_key(m.group(1))
            if key in self._comuna_by_code_key:
                r = self._comuna_by_code_key[key]
                return TerritorialMatch(r["code"], r["name"], r["code"], 100.0, "prefix_code")
            return TerritorialMatch(None, None, None, 0.0, "prefix_code_fuera_catalogo")

        key = _code_key(text)
        if key in self._comuna_by_code_key:
            r = self._comuna_by_code_key[key]
            return TerritorialMatch(r["code"], r["name"], r["code"], 100.0, "code")

        norm = normalize_text(text)
        if norm in self._comuna_by_norm:
            r = self._comuna_by_norm[norm]
            return TerritorialMatch(r["code"], r["name"], r["code"], 100.0, "exact_name")

        choices = list(self._comuna_by_norm)
        hits = process.extract(norm, choices, scorer=fuzz.WRatio, limit=3)
        if hits and hits[0][1] >= self.FUZZY_COMUNA:
            r = self._comuna_by_norm[hits[0][0]]
            alternatives = tuple(f"{self._comuna_by_norm[h[0]]['code']}|{self._comuna_by_norm[h[0]]['name']}|{h[1]:.0f}" for h in hits[1:])
            return TerritorialMatch(r["code"], r["name"], r["code"], float(hits[0][1]), "fuzzy_name", alternatives)
        alternatives = tuple(f"{self._comuna_by_norm[h[0]]['code']}|{self._comuna_by_norm[h[0]]['name']}|{h[1]:.0f}" for h in hits)
        return TerritorialMatch(None, None, None, float(hits[0][1]) if hits else 0.0, "unresolved", alternatives)

    @staticmethod
    def _unique_prefix(pool: list[dict], norm: str, min_len: int) -> dict | None:
        if len(norm) < min_len:
            return None
        candidates = [r for r in pool if r["norm"].startswith(norm) or norm.startswith(r["norm"])]
        unique: dict[tuple[str, str], dict] = {(r["code_key"], r["norm"]): r for r in candidates}
        return next(iter(unique.values())) if len(unique) == 1 else None

    def resolve_barrio(self, value: object, comuna_code: str | None = None) -> TerritorialMatch:
        text = "" if value is None else str(value).strip()
        norm = normalize_text(text)
        if not norm:
            return TerritorialMatch(None, None, comuna_code, 0.0, "missing")

        comuna_code = self._official_comuna_code(comuna_code) if comuna_code else None

        direct_rows = self._barrios_by_code_key.get(_code_key(text), [])
        if direct_rows:
            row = self._choose_by_comuna(direct_rows, comuna_code)
            alternatives = tuple(f"{r['code']}|{r['name']}|{r.get('comuna_code') or ''}" for r in direct_rows if r is not row)
            confidence = 100.0 if not alternatives or comuna_code else 96.0
            return TerritorialMatch(row["code"], row["name"], row["comuna_code"], confidence, "code", alternatives)

        rows = self._barrios_by_norm.get(norm, [])
        if rows:
            row = self._choose_by_comuna(rows, comuna_code)
            alternatives = tuple(f"{r['code']}|{r['name']}|{r.get('comuna_code') or ''}" for r in rows if r is not row)
            confidence = 100.0 if len(rows) == 1 or comuna_code else 96.0
            return TerritorialMatch(row["code"], row["name"], row["comuna_code"], confidence, "exact_name", alternatives)

        pool = [r for r in self.barrios if not comuna_code or r["comuna_code"] in {None, comuna_code}]
        if not pool:
            pool = self.barrios

        prefix = self._unique_prefix(pool, norm, self.MIN_SAFE_PREFIX)
        if prefix:
            return TerritorialMatch(prefix["code"], prefix["name"], prefix["comuna_code"], 99.0, "unique_prefix_truncado")

        norms = list(dict.fromkeys(r["norm"] for r in pool))
        hits = process.extract(norm, norms, scorer=fuzz.WRatio, limit=4)
        if hits and hits[0][1] >= self.FUZZY_BARRIO:
            candidates = [r for r in pool if r["norm"] == hits[0][0]]
            row = self._choose_by_comuna(candidates, comuna_code)
            alts: list[str] = []
            for h in hits[1:]:
                for r in pool:
                    if r["norm"] == h[0]:
                        alts.append(f"{r['code']}|{r['name']}|{h[1]:.0f}")
                        break
            return TerritorialMatch(row["code"], row["name"], row["comuna_code"], float(hits[0][1]), "fuzzy_name", tuple(alts))
        alts = []
        for h in hits:
            for r in pool:
                if r["norm"] == h[0]:
                    alts.append(f"{r['code']}|{r['name']}|{h[1]:.0f}")
                    break
        return TerritorialMatch(None, None, comuna_code, float(hits[0][1]) if hits else 0.0, "unresolved", tuple(alts))

    def barrio_comuna_relation(self, barrio_code: object, comuna_code: object) -> str:
        b_rows = self._barrios_by_code_key.get(_code_key(barrio_code), [])
        c_official = self._official_comuna_code(comuna_code)
        if not b_rows or not c_official:
            return "NO_VERIFICABLE"
        known = [row.get("comuna_code") for row in b_rows if row.get("comuna_code")]
        if not known:
            return "NO_VERIFICABLE"
        return "OK" if c_official in known else "INCONSISTENTE"

    def barrio_belongs_to_comuna(self, barrio_code: object, comuna_code: object) -> bool:
        return self.barrio_comuna_relation(barrio_code, comuna_code) == "OK"

    @staticmethod
    def _choose_by_comuna(rows: list[dict], comuna_code: str | None) -> dict:
        if comuna_code:
            exact = [row for row in rows if row.get("comuna_code") == comuna_code]
            if exact:
                return exact[0]
        return rows[0]
