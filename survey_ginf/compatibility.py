from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from openpyxl import load_workbook


@dataclass(frozen=True)
class CompatibilityIssue:
    severity: str  # BLOCKER | WARNING | INFO
    code: str
    message: str
    sheet: str = "survey"
    row: int | None = None
    field: str | None = None


@dataclass
class CompatibilityReport:
    target: str
    public: bool
    issues: list[CompatibilityIssue] = field(default_factory=list)

    @property
    def blockers(self) -> list[CompatibilityIssue]:
        return [x for x in self.issues if x.severity == "BLOCKER"]

    @property
    def warnings(self) -> list[CompatibilityIssue]:
        return [x for x in self.issues if x.severity == "WARNING"]

    @property
    def ok(self) -> bool:
        return not self.blockers

    def as_dict(self) -> dict:
        return {
            "target": self.target,
            "public": self.public,
            "ok": self.ok,
            "blockers": [x.__dict__ for x in self.blockers],
            "warnings": [x.__dict__ for x in self.warnings],
            "issues": [x.__dict__ for x in self.issues],
        }


def _sheet(wb, name: str):
    for ws in wb.worksheets:
        if ws.title.strip().lower() == name.lower():
            return ws
    return None


def _headers(ws) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in ws[1]:
        if c.value is not None:
            out[str(c.value).strip()] = c.column
    return out


def _header(headers: dict[str, int], name: str) -> str | None:
    wanted = name.lower()
    for h in headers:
        if h.lower() == wanted:
            return h
    return None


def scan_xlsform(path: str | Path, target: str = "HYBRID", public: bool = False) -> CompatibilityReport:
    """Static compatibility gate for the 2026 Survey123 app generation.

    This scanner deliberately blocks only constructs that are documented as unsupported
    for the requested submission target. It does not claim to validate every XLSForm
    feature; it is an explicit release gate for known high-risk incompatibilities.
    """
    target = str(target or "HYBRID").upper()
    if target not in {"HYBRID", "MOBILE", "WEB", "FIELD"}:
        raise ValueError(f"capture target invalido: {target}")

    wb = load_workbook(Path(path), data_only=False, read_only=False)
    ws = _sheet(wb, "survey")
    report = CompatibilityReport(target=target, public=bool(public))
    if ws is None:
        report.issues.append(CompatibilityIssue("BLOCKER", "NO_SURVEY_SHEET", "El XLSForm no contiene hoja survey."))
        return report

    h = _headers(ws)
    name_h = _header(h, "name")
    type_h = _header(h, "type")
    expression_headers = [
        x for x in h
        if x.lower() in {
            "calculation", "default", "relevant", "constraint", "bind::esri:warning",
            "choice_filter", "required", "readonly", "body::esri:visible"
        }
    ]

    geometry_names: set[str] = set()
    if name_h and type_h:
        for r in range(2, ws.max_row + 1):
            typ = str(ws.cell(r, h[type_h]).value or "").strip().lower()
            name = str(ws.cell(r, h[name_h]).value or "").strip()
            if name and typ.split(" ", 1)[0] in {"geopoint", "geotrace", "geoshape"}:
                geometry_names.add(name)

    repeat_depth = 0
    for r in range(2, ws.max_row + 1):
        typ = str(ws.cell(r, h[type_h]).value or "").strip() if type_h else ""
        name = str(ws.cell(r, h[name_h]).value or "").strip() if name_h else ""
        tl = typ.lower()
        if tl.startswith("begin repeat"):
            repeat_depth += 1

        for eh in expression_headers:
            value = ws.cell(r, h[eh]).value
            if value is None:
                continue
            expr = str(value)
            low = expr.lower()

            if target in {"MOBILE", "HYBRID"} and re.search(r"\bonce\s*\(", low):
                report.issues.append(CompatibilityIssue(
                    "BLOCKER", "S123_2026_ONCE_UNSUPPORTED",
                    "once() no esta soportado actualmente en Survey123 Studio/Mobile.",
                    row=r, field=name,
                ))

            # CSV pulldata has a first argument not beginning with @.
            if re.search(r"pulldata\s*\(\s*['\"](?!@)[^'\"]+['\"]\s*,", expr, flags=re.I):
                if target in {"MOBILE", "HYBRID"}:
                    sev = "BLOCKER"
                    code = "S123_2026_CSV_PULLDATA_UNSUPPORTED"
                    msg = "pulldata() desde CSV externo no esta soportado actualmente en Survey123 Studio/Mobile."
                elif target == "WEB" and repeat_depth > 0:
                    sev = "BLOCKER"
                    code = "S123_WEB_CSV_PULLDATA_IN_REPEAT"
                    msg = "pulldata() desde CSV dentro de repeat no es compatible con la app web."
                else:
                    sev = "INFO"
                    code = "S123_CSV_PULLDATA"
                    msg = "El formulario usa pulldata() desde CSV externo."
                report.issues.append(CompatibilityIssue(sev, code, msg, row=r, field=name))

            if "pulldata('@javascript'" in low or 'pulldata("@javascript"' in low:
                if public:
                    report.issues.append(CompatibilityIssue(
                        "BLOCKER", "S123_PUBLIC_JAVASCRIPT_UNSUPPORTED",
                        "Las funciones JavaScript no son compatibles con encuestas publicas.", row=r, field=name,
                    ))
                if target in {"MOBILE", "HYBRID"}:
                    for geom in geometry_names:
                        if re.search(r"\$\{\s*" + re.escape(geom) + r"\s*\}", expr):
                            report.issues.append(CompatibilityIssue(
                                "BLOCKER", "S123_2026_GEOMETRY_AS_JS_ARG",
                                f"La geometria ${{{geom}}} se pasa directamente a JavaScript; la nueva generacion Mobile/Studio no admite ese patron.",
                                row=r, field=name,
                            ))

            if target in {"WEB", "HYBRID"} and "pulldata('@property'" in low:
                if re.search(r"['\"](?:deviceid|devicemodel|os)['\"]", low):
                    report.issues.append(CompatibilityIssue(
                        "BLOCKER", "S123_WEB_DEVICE_PROPERTY_UNSUPPORTED",
                        "deviceId/deviceModel/OS no estan soportados por Survey123 web; use userAgent/appVersion para perfiles web/hibridos.",
                        row=r, field=name,
                    ))

            if target in {"MOBILE", "HYBRID"}:
                # Known gaps in the 2026 next-generation applications. We block only
                # functions with documented semantic impact, not generic substrings.
                for fn, code in (
                    ("indexed-repeat", "S123_2026_INDEXED_REPEAT_UNSUPPORTED"),
                    ("join", "S123_2026_REPEAT_AGGREGATE_UNSUPPORTED"),
                ):
                    if re.search(r"\b" + re.escape(fn) + r"\s*\(", low):
                        report.issues.append(CompatibilityIssue(
                            "BLOCKER", code,
                            f"{fn}() no esta disponible actualmente en Survey123 Studio/Mobile.", row=r, field=name,
                        ))

        if tl.startswith("end repeat"):
            repeat_depth = max(0, repeat_depth - 1)

    # Deduplicate exact issues so a construct referenced in several expression columns
    # does not create noise in the release report.
    seen = set()
    unique: list[CompatibilityIssue] = []
    for issue in report.issues:
        key = (issue.severity, issue.code, issue.row, issue.field, issue.message)
        if key not in seen:
            seen.add(key)
            unique.append(issue)
    report.issues = unique
    return report
