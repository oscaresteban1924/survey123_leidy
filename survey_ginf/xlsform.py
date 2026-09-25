from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import csv
import math
import os
import re
import tempfile
import zipfile
from xml.etree import ElementTree

from openpyxl import load_workbook

from .territory import TerritoryResolver
from .textnorm import normalize_text
from .compatibility import scan_xlsform


def _normalize_xlsx_archive(path: Path) -> None:
    """Make the OOXML container byte-stable across repeated saves.

    openpyxl writes current ZIP timestamps even when workbook content is identical.
    Release identity hashes the complete XLSX, so timestamps must be normalized.
    """
    handle = tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False)
    tmp = Path(handle.name); handle.close()
    try:
        with zipfile.ZipFile(path, "r") as source, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
            for member in sorted(source.infolist(), key=lambda item: item.filename):
                info = zipfile.ZipInfo(member.filename, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = (0o100644 & 0xFFFF) << 16
                data = source.read(member.filename)
                if member.filename == "docProps/core.xml":
                    # openpyxl también cambia la hora dentro del XML al guardar.
                    # La fecha de preparación real queda en RELEASE_MANIFEST.json.
                    # xsi:type contiene el QName dcterms:W3CDTF: conservar su prefijo.
                    ElementTree.register_namespace("dcterms", "http://purl.org/dc/terms/")
                    core = ElementTree.fromstring(data)
                    for modified in core.findall("{http://purl.org/dc/terms/}modified"):
                        modified.text = "1980-01-01T00:00:00Z"
                    data = ElementTree.tostring(core, encoding="utf-8")
                target.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        os.replace(tmp, path)
    finally:
        if tmp.exists(): tmp.unlink()


JS_ORIGEN_NACIONAL = r'''// Survey GINF - MAGNA-SIRGAS 2018 / Origen-Nacional (EPSG:9377)
// Forward Transverse Mercator sobre GRS80.
// Parametros: lat0=4, lon0=-73, k0=0.9992, FE=5000000, FN=2000000.

function _project9377(lon, lat) {
    lon = Number(lon);
    lat = Number(lat);
    if (!isFinite(lon) || !isFinite(lat)) { return null; }

    var a = 6378137.0;
    var invF = 298.257222101;
    var f = 1.0 / invF;
    var e2 = f * (2.0 - f);
    var ep2 = e2 / (1.0 - e2);
    var k0 = 0.9992;
    var lon0 = -73.0 * Math.PI / 180.0;
    var lat0 = 4.0 * Math.PI / 180.0;
    var falseE = 5000000.0;
    var falseN = 2000000.0;

    var phi = lat * Math.PI / 180.0;
    var lam = lon * Math.PI / 180.0;

    function meridionalArc(p) {
        var e4 = e2 * e2;
        var e6 = e4 * e2;
        return a * (
            (1 - e2/4 - 3*e4/64 - 5*e6/256) * p
            - (3*e2/8 + 3*e4/32 + 45*e6/1024) * Math.sin(2*p)
            + (15*e4/256 + 45*e6/1024) * Math.sin(4*p)
            - (35*e6/3072) * Math.sin(6*p)
        );
    }

    var sinPhi = Math.sin(phi);
    var cosPhi = Math.cos(phi);
    var tanPhi = Math.tan(phi);
    var N = a / Math.sqrt(1 - e2 * sinPhi * sinPhi);
    var T = tanPhi * tanPhi;
    var C = ep2 * cosPhi * cosPhi;
    var A = (lam - lon0) * cosPhi;
    var M = meridionalArc(phi);
    var M0 = meridionalArc(lat0);

    var x = falseE + k0 * N * (
        A + (1 - T + C) * Math.pow(A, 3) / 6
        + (5 - 18*T + T*T + 72*C - 58*ep2) * Math.pow(A, 5) / 120
    );

    var y = falseN + k0 * (
        (M - M0) + N * tanPhi * (
            A*A/2
            + (5 - T + 9*C + 4*C*C) * Math.pow(A, 4) / 24
            + (61 - 58*T + T*T + 600*C - 330*ep2) * Math.pow(A, 6) / 720
        )
    );

    return {x: x, y: y};
}

function x9377(lon, lat) {
    var p = _project9377(lon, lat);
    return p === null ? null : Math.round(p.x * 1000) / 1000;
}

function y9377(lon, lat) {
    var p = _project9377(lon, lat);
    return p === null ? null : Math.round(p.y * 1000) / 1000;
}
'''


@dataclass
class PatchReport:
    output_xlsx: Path
    media_dir: Path
    scripts_dir: Path
    geopoint: str | None = None
    comuna_question: str | None = None
    barrio_questions: list[str] = field(default_factory=list)
    added_fields: list[str] = field(default_factory=list)
    updated_fields: list[str] = field(default_factory=list)
    existing_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    territorio_rows: int = 0
    js_projection: bool = True
    blockers: list[str] = field(default_factory=list)
    unresolved_choices: list[str] = field(default_factory=list)
    prospective_status: str = "PENDIENTE"
    capture_target: str = "HYBRID"
    compatibility_notes: list[str] = field(default_factory=list)
    compatibility_issues: list[dict] = field(default_factory=list)
    territory_lookup_mode: str = "INLINE_FORMULA"
    id_strategy: str = "GLOBALID_CANONICAL_UUID_AUX"


def _sheet(wb, name: str):
    for ws in wb.worksheets:
        if ws.title.strip().lower() == name.lower():
            return ws
    return None


def _headers(ws) -> tuple[dict[str, int], int]:
    result = {}
    for cell in ws[1]:
        if cell.value is not None:
            result[str(cell.value).strip()] = cell.column
    return result, ws.max_column


def _find_header(headers: dict[str, int], exact: str, starts: str | None = None) -> str | None:
    for h in headers:
        if h.strip().lower() == exact.lower():
            return h
    if starts:
        for h in headers:
            if h.strip().lower().startswith(starts.lower()):
                return h
    return None


def _ensure_headers(ws, required: list[str]) -> dict[str, int]:
    headers, _ = _headers(ws)
    for name in required:
        if name not in headers:
            ws.cell(row=1, column=ws.max_column + 1, value=name)
            headers[name] = ws.max_column
    return headers


def _survey_records(ws, headers: dict[str, int]) -> list[dict]:
    type_h = _find_header(headers, "type") or "type"
    name_h = _find_header(headers, "name") or "name"
    label_h = _find_header(headers, "label", "label")
    optional = {
        "field_type": _find_header(headers, "bind::esri:fieldType"),
        "calculation": _find_header(headers, "calculation"),
        "default": _find_header(headers, "default"),
        "readonly": _find_header(headers, "readonly"),
        "required": _find_header(headers, "required"),
        "relevant": _find_header(headers, "relevant"),
    }
    records = []
    for row in range(2, ws.max_row + 1):
        typ = ws.cell(row, headers[type_h]).value
        name = ws.cell(row, headers[name_h]).value
        if typ is None and name is None:
            continue
        label = ws.cell(row, headers[label_h]).value if label_h else None
        rec = {"row": row, "type": str(typ or "").strip(), "name": str(name or "").strip(), "label": str(label or "").strip()}
        for key, header in optional.items():
            rec[key] = str(ws.cell(row, headers[header]).value or "").strip() if header else ""
        records.append(rec)
    return records


def _append_row(ws, headers: dict[str, int], values: dict[str, object]) -> int:
    row = ws.max_row + 1
    for key, value in values.items():
        if key not in headers:
            ws.cell(row=1, column=ws.max_column + 1, value=key)
            headers[key] = ws.max_column
        ws.cell(row=row, column=headers[key], value=value)
    return row


def _select_list(type_value: str) -> str | None:
    text = type_value.strip()
    m = re.match(r"^select_one\s+(.+)$", text, flags=re.I)
    return m.group(1).strip() if m else None


def _candidate(records: list[dict], keywords: tuple[str, ...], require_select: bool = False) -> dict | None:
    scored = []
    for rec in records:
        text = normalize_text(f"{rec['name']} {rec['label']}")
        score = sum(1 for k in keywords if normalize_text(k) in text)
        if score and (not require_select or _select_list(rec["type"])):
            scored.append((score, rec))
    return max(scored, key=lambda x: x[0])[1] if scored else None


def _barrio_candidates(records: list[dict]) -> list[dict]:
    out = []
    for rec in records:
        text = normalize_text(f"{rec['name']} {rec['label']}")
        if ("barrio" in text or "vereda" in text) and "codigo" not in text:
            if _select_list(rec["type"]):
                out.append(rec)
    return out


def _choice_rows(choices_ws, headers: dict[str, int]) -> list[dict]:
    list_h = _find_header(headers, "list_name") or _find_header(headers, "list name")
    name_h = _find_header(headers, "name")
    label_h = _find_header(headers, "label", "label")
    if not list_h or not name_h:
        return []
    rows = []
    for r in range(2, choices_ws.max_row + 1):
        list_name = choices_ws.cell(r, headers[list_h]).value
        name = choices_ws.cell(r, headers[name_h]).value
        if list_name is None or name is None:
            continue
        label = choices_ws.cell(r, headers[label_h]).value if label_h else name
        rows.append({"list_name": str(list_name).strip(), "name": str(name).strip(), "label": str(label or name).strip()})
    return rows


def _infer_comuna_hint(rec: dict) -> str | None:
    text = f"{rec['name']} {rec['label']}"
    m = re.search(r"(?:comuna|corregimiento)[^0-9]*(\d{1,2})\b", text, flags=re.I)
    if m:
        return m.group(1)
    # Para preguntas tipo barrio_6 / barrio6. El resolver tolera ceros a la izquierda,
    # pero devuelve siempre el codigo exacto del catalogo oficial.
    m = re.search(r"(?:barrio|vereda)[_\- ]*(\d{1,2})\b", text, flags=re.I)
    return m.group(1) if m else None


def _xpath_literal(value: object) -> str:
    text = str(value or "")
    if "'" not in text:
        return "'" + text + "'"
    if '"' not in text:
        return '"' + text + '"'
    parts = text.split("'")
    args = []
    for i, part in enumerate(parts):
        if part:
            args.append("'" + part + "'")
        if i < len(parts) - 1:
            args.append('"\'"')
    return "concat(" + ",".join(args) + ")"


def _inline_choice_map(question: str, mapping: dict[str, str]) -> str:
    """Map a select_one choice name to an official code without external CSV.

    Survey123 Studio/Mobile (2026 generation) does not currently support pulldata()
    from CSV files. selected() + nested if() stays inside standard form expressions.
    """
    expr = "''"
    for choice_name, code in reversed(list(mapping.items())):
        expr = (
            f"if(selected(${{{question}}},{_xpath_literal(choice_name)}),"
            f"{_xpath_literal(code)},{expr})"
        )
    return expr


def _inline_multi_question_map(question_maps: list[tuple[str, dict[str, str]]]) -> str:
    expr = "''"
    for question, mapping in reversed(question_maps):
        mapped = _inline_choice_map(question, mapping)
        expr = f"if(string-length(string(${{{question}}})) > 0,{mapped},{expr})"
    return expr


def patch_xlsform(
    source_xlsx: str | Path,
    output_xlsx: str | Path,
    territory: TerritoryResolver,
    media_dir: str | Path,
    scripts_dir: str | Path,
    manzana_aplica: bool = False,
    use_js_projection: bool = True,
    gps_accuracy_threshold: float | None = None,
    gps_accuracy_block: bool = False,
    capture_target: str = "HYBRID",  # HYBRID | MOBILE | WEB
) -> PatchReport:
    """Crea una copia XLSForm con el modelo DE-GINF-018 sin tocar el original.

    Los campos automaticos se *imponen* incluso si ya existian con el mismo nombre,
    porque encontrar una columna no garantiza que su forma de captura sea conforme.
    """
    source_xlsx = Path(source_xlsx)
    output_xlsx = Path(output_xlsx)
    media_dir = Path(media_dir)
    scripts_dir = Path(scripts_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    scripts_dir.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(source_xlsx)
    survey = _sheet(wb, "survey")
    choices = _sheet(wb, "choices")
    if survey is None:
        raise ValueError("El XLSForm no contiene una hoja 'survey'.")

    required_cols = [
        "type", "name", "label", "calculation", "required", "readonly", "default", "appearance",
        "bind::esri:fieldType", "bind::esri:fieldLength", "bind::esri:parameters", "relevant",
        "constraint", "constraint_message", "bind::esri:warning", "bind::esri:warning_message", "body::accuracyThreshold",
    ]
    sh = _ensure_headers(survey, required_cols)
    records = _survey_records(survey, sh)
    by_name = {r["name"]: r for r in records if r["name"]}
    names = set(by_name)

    capture_target = str(capture_target or "HYBRID").upper()
    if capture_target not in {"HYBRID", "MOBILE", "WEB", "FIELD"}:
        raise ValueError(f"capture_target invalido: {capture_target}")
    report = PatchReport(output_xlsx, media_dir, scripts_dir, js_projection=use_js_projection, capture_target=capture_target)
    if capture_target == "HYBRID":
        report.compatibility_notes.append("Modelo comun para Survey123 Mobile/field y web: dispositivo se registra mediante userAgent; deviceid no se exige porque no esta soportado en web.")
    elif capture_target in {"MOBILE", "FIELD"}:
        report.compatibility_notes.append("Perfil Mobile/field: se captura deviceid y propiedades tecnicas del dispositivo.")
    else:
        report.compatibility_notes.append("Perfil Web: deviceid no se inserta; dispositivo se registra mediante userAgent y version de app web.")

    def upsert(values: dict[str, object], enforce: bool = False) -> int:
        """Agrega campo o, si enforce=True, fuerza sus propiedades en el campo existente."""
        name = str(values.get("name") or "")
        if name in by_name:
            report.existing_fields.append(name)
            row = int(by_name[name]["row"])
            if enforce:
                for key, value in values.items():
                    if key not in sh:
                        survey.cell(row=1, column=survey.max_column + 1, value=key)
                        sh[key] = survey.max_column
                    survey.cell(row=row, column=sh[key], value=value)
                if name not in report.updated_fields:
                    report.updated_fields.append(name)
            return row
        row = _append_row(survey, sh, values)
        rec = {
            "row": row,
            "type": str(values.get("type") or "").strip(),
            "name": name,
            "label": str(values.get("label") or "").strip(),
        }
        records.append(rec)
        by_name[name] = rec
        names.add(name)
        report.added_fields.append(name)
        return row

    # --- Geometria principal: proteger semantica antes de imponer GPS automatico. ---
    spatial = [r for r in records if r["type"].lower().split()[0] in {"geopoint", "geotrace", "geoshape"}]
    geometry_candidates = [
        r for r in spatial
        if str(r.get("field_type") or "").strip().lower() not in {"null", "esrifieldtypenull"}
    ]
    if not geometry_candidates and len(spatial) == 1:
        # XLSForms antiguos suelen omitir bind::esri:fieldType en la geometria principal.
        geometry_candidates = spatial[:]
    if len(geometry_candidates) > 1:
        report.blockers.append("MULTIPLES_GEOMETRIAS_PRINCIPALES")
        report.warnings.append("Se detectaron varias preguntas espaciales que podrian persistir geometria. No se selecciona una a ciegas.")
        geopoint = geometry_candidates[0]
    elif geometry_candidates:
        geopoint = geometry_candidates[0]
    elif spatial:
        geopoint = spatial[0]
    else:
        geopoint = None

    if geopoint and not geopoint["type"].lower().startswith("geopoint"):
        report.blockers.append("GEOMETRIA_NO_PUNTUAL")
        report.warnings.append(
            f"La geometria principal es {geopoint['type']} ('{geopoint['name']}'). Convertirla a geopoint alteraria la semantica del Survey; se bloquea la copia automatica."
        )

    if geopoint and geopoint["type"].lower().startswith("geopoint"):
        if geopoint.get("calculation"):
            report.blockers.append("GEOPOINT_CON_CALCULO_PREEXISTENTE")
            report.warnings.append(
                f"El geopoint '{geopoint['name']}' tiene un calculo preexistente. No se reemplaza por posicion del dispositivo sin revision humana."
            )
        default_existing = str(geopoint.get("default") or "").strip()
        if default_existing and default_existing.lower() not in {"position"}:
            report.blockers.append("GEOPOINT_DEFAULT_NO_DISPOSITIVO")
            report.warnings.append(
                f"El geopoint '{geopoint['name']}' tiene default='{default_existing}'. Se requiere revision antes de imponer captura automatica."
            )
        row = int(geopoint["row"])
        survey.cell(row=row, column=sh["required"], value="yes")
        survey.cell(row=row, column=sh["readonly"], value="yes")
        # position mejora la captura al abrir desde Inbox/Drafts/relevancia; sigue siendo solo lectura.
        survey.cell(row=row, column=sh["default"], value="position")
        if geopoint["name"] not in report.updated_fields:
            report.updated_fields.append(geopoint["name"])
    elif geopoint is None:
        row = upsert({
            "type": "geopoint", "name": "ubicacion_gps", "label": "Ubicacion GPS automatica",
            "required": "yes", "readonly": "yes", "default": "position",
        }, enforce=True)
        geopoint = {"row": row, "type": "geopoint", "name": "ubicacion_gps", "label": "Ubicacion GPS automatica", "field_type": "", "calculation": "", "default": "position"}
        report.warnings.append(
            "El formulario no tenia pregunta espacial; se agrego 'ubicacion_gps' obligatorio y de solo lectura para captura del dispositivo."
        )
    if geopoint and geopoint["type"].lower().startswith("geopoint") and gps_accuracy_threshold is not None:
        row = int(geopoint["row"])
        threshold = float(gps_accuracy_threshold)
        if not math.isfinite(threshold) or threshold <= 0:
            report.blockers.append("UMBRAL_GPS_INVALIDO")
        else:
            survey.cell(row=row, column=sh["body::accuracyThreshold"], value=threshold)
            expr = f"pulldata('@geopoint',.,'horizontalAccuracy') <= {threshold}"
            if gps_accuracy_block:
                original = str(survey.cell(row=row, column=sh["constraint"]).value or "").strip()
                combined = expr if not original or original == expr else f"({original}) and ({expr})"
                survey.cell(row=row, column=sh["constraint"], value=combined)
                survey.cell(row=row, column=sh["constraint_message"], value=(str(survey.cell(row=row, column=sh["constraint_message"]).value or "").strip() + f" La precision horizontal debe ser <= {threshold} m.").strip())
            else:
                survey.cell(row=row, column=sh["bind::esri:warning"], value=expr)
                survey.cell(row=row, column=sh["bind::esri:warning_message"], value=f"Precision GPS superior a {threshold:g} m; espere una mejor posicion si el proyecto lo exige.")
    report.geopoint = geopoint["name"] if geopoint else None

    # Detectar preguntas territoriales originales (no las calculadas GINF).
    comuna_q = _candidate(records, ("comuna", "corregimiento"), require_select=True)
    barrio_qs = _barrio_candidates(records)
    report.comuna_question = comuna_q["name"] if comuna_q else None
    report.barrio_questions = [q["name"] for q in barrio_qs]
    if not comuna_q:
        report.warnings.append("No se detecto una pregunta select_one de comuna/corregimiento; cod_com requerira revision o postproceso.")
    if not barrio_qs:
        report.warnings.append("No se detectaron preguntas select_one de barrio/vereda; cod_bar requerira revision o postproceso.")

    # Tabla de lookup a partir de las listas de opciones existentes.
    territory_rows: list[dict[str, str]] = []
    choice_data: list[dict] = []
    if choices is not None:
        ch, _ = _headers(choices)
        choice_data = _choice_rows(choices, ch)

    if comuna_q:
        list_name = _select_list(comuna_q["type"])
        for choice in choice_data:
            if choice["list_name"] != list_name:
                continue
            match = territory.resolve_comuna(choice["label"])
            if match.code:
                territory_rows.append({
                    "clave": f"C|{comuna_q['name']}|{choice['name']}",
                    "cod_com": match.code,
                    "cod_bar": "",
                })
            elif str(choice["name"]).strip():
                report.unresolved_choices.append(f"COMUNA|{comuna_q['name']}|{choice['name']}|{choice['label']}")

    for q in barrio_qs:
        list_name = _select_list(q["type"])
        hint = _infer_comuna_hint(q)
        for choice in choice_data:
            if choice["list_name"] != list_name:
                continue
            match = territory.resolve_barrio(choice["label"], hint)
            if match.code:
                territory_rows.append({
                    "clave": f"B|{q['name']}|{choice['name']}",
                    "cod_com": match.comuna_code or (territory.resolve_comuna(hint).code if hint else "") or "",
                    "cod_bar": match.code,
                })
            elif str(choice["name"]).strip():
                report.unresolved_choices.append(f"BARRIO|{q['name']}|{choice['name']}|{choice['label']}")

    unique = {}
    for row in territory_rows:
        unique.setdefault(row["clave"], row)
    territory_rows = list(unique.values())
    report.territorio_rows = len(territory_rows)
    if report.unresolved_choices:
        report.blockers.append("OPCIONES_TERRITORIALES_SIN_CODIGO_OFICIAL")
        report.warnings.append(
            f"Hay {len(report.unresolved_choices)} opciones territoriales que no pueden asociarse a los catalogos oficiales. La publicacion queda bloqueada hasta revisar esas opciones."
        )
    with (media_dir / "territorio.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["clave", "cod_com", "cod_bar"])
        writer.writeheader()
        writer.writerows(territory_rows)

    if use_js_projection:
        (scripts_dir / "origen_nacional.js").write_text(JS_ORIGEN_NACIONAL, encoding="utf-8")

    # --- Metadatos automaticos ---
    start_existing = next((r for r in records if r["type"].lower() == "start"), None)
    end_existing = next((r for r in records if r["type"].lower() == "end"), None)
    dev_existing = next((r for r in records if r["type"].lower() == "deviceid"), None)

    start_name = start_existing["name"] if start_existing else "inicio_dt"
    end_name = end_existing["name"] if end_existing else "fin_dt"
    if not start_existing:
        upsert({"type": "start", "name": start_name, "label": "Inicio automatico"}, enforce=True)
    if not end_existing:
        upsert({"type": "end", "name": end_name, "label": "Fin automatico"}, enforce=True)

    # V7 distingue apps. Survey123 documenta deviceid para Mobile/field, pero no
    # para la web app. userAgent y appVersion permiten una evidencia automatica
    # compatible con web y Mobile sin exponer un campo editable.
    if capture_target in {"MOBILE", "FIELD"}:
        if dev_existing and dev_existing["name"] != "disposit":
            upsert({
                "type": "calculate", "name": "disposit", "label": "Dispositivo Utilizado",
                "calculation": f"${{{dev_existing['name']}}}", "bind::esri:fieldType": "esriFieldTypeString",
                "bind::esri:fieldLength": 255,
            }, enforce=True)
        else:
            upsert({"type": "deviceid", "name": "disposit", "label": "Dispositivo Utilizado",
                    "bind::esri:fieldLength": 255}, enforce=True)
        upsert({"type": "calculate", "name": "dev_model", "label": "Modelo dispositivo",
                "calculation": "pulldata('@property','deviceModel')", "bind::esri:fieldType": "esriFieldTypeString",
                "bind::esri:fieldLength": 255}, enforce=True)
        upsert({"type": "calculate", "name": "dev_os", "label": "Sistema operativo",
                "calculation": "pulldata('@property','OS')", "bind::esri:fieldType": "esriFieldTypeString",
                "bind::esri:fieldLength": 100}, enforce=True)
    else:
        upsert({"type": "calculate", "name": "disposit", "label": "Dispositivo Utilizado",
                "calculation": "pulldata('@property','userAgent')", "bind::esri:fieldType": "esriFieldTypeString",
                "bind::esri:fieldLength": 500}, enforce=True)

    upsert({"type": "calculate", "name": "dev_app", "label": "Version aplicacion Survey123",
            "calculation": "pulldata('@property','appVersion')", "bind::esri:fieldType": "esriFieldTypeString",
            "bind::esri:fieldLength": 100}, enforce=True)
    upsert({"type": "calculate", "name": "dev_tz", "label": "Zona horaria dispositivo",
            "calculation": "pulldata('@property','timeZone')", "bind::esri:fieldType": "esriFieldTypeString",
            "bind::esri:fieldLength": 100}, enforce=True)

    # ID y tiempo normalizado. Se fuerzan para que un campo preexistente con el mismo nombre
    # no quede editable o con otra semantica.
    # GlobalID del feature service es el identificador canonico. id_enc se conserva
    # como UUID auxiliar de captura. Se evita once(uuid()) porque once() no esta
    # soportado actualmente por Survey123 Studio/Mobile. El normalizador siempre
    # prioriza GlobalID cuando esta presente.
    upsert({
        "type": "calculate", "name": "id_enc", "label": "ID Encuesta auxiliar", "calculation": "uuid()",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 36,
    }, enforce=True)
    report.compatibility_notes.append(
        "ID canonico: GlobalID del feature service. id_enc usa uuid() como identificador auxiliar; no se usa once() por compatibilidad con Survey123 Studio/Mobile 2026."
    )
    upsert({
        "type": "calculate", "name": "fecha", "label": "Fecha",
        "calculation": f"format-date(${{{start_name}}},'%Y/%m/%d')",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 10,
    }, enforce=True)
    upsert({
        "type": "calculate", "name": "hr_inicio", "label": "Hora Inicio",
        "calculation": f"format-date(${{{start_name}}},'%H:%M:%S')",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 8,
    }, enforce=True)
    upsert({
        "type": "calculate", "name": "hr_fin", "label": "Hora Fin",
        "calculation": f"format-date(${{{end_name}}},'%H:%M:%S')",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 8,
    }, enforce=True)

    # Territorio normalizado sin pulldata() de CSV. En la generacion Survey123
    # Studio/Mobile 2026 esa funcion aun no esta soportada. Generamos expresiones
    # inline deterministicas a partir de las mismas opciones del formulario.
    comuna_map: dict[str, str] = {}
    barrio_maps_bar: list[tuple[str, dict[str, str]]] = []
    barrio_maps_com: list[tuple[str, dict[str, str]]] = []
    if comuna_q:
        prefix = f"C|{comuna_q['name']}|"
        for tr in territory_rows:
            if tr["clave"].startswith(prefix) and tr.get("cod_com"):
                comuna_map[tr["clave"][len(prefix):]] = tr["cod_com"]
    for q in barrio_qs:
        prefix = f"B|{q['name']}|"
        bm_bar: dict[str, str] = {}
        bm_com: dict[str, str] = {}
        for tr in territory_rows:
            if tr["clave"].startswith(prefix):
                choice = tr["clave"][len(prefix):]
                if tr.get("cod_bar"):
                    bm_bar[choice] = tr["cod_bar"]
                if tr.get("cod_com"):
                    bm_com[choice] = tr["cod_com"]
        if bm_bar:
            barrio_maps_bar.append((q["name"], bm_bar))
        if bm_com:
            barrio_maps_com.append((q["name"], bm_com))

    direct_c = _inline_choice_map(comuna_q["name"], comuna_map) if comuna_q and comuna_map else "''"
    barrio_com = _inline_multi_question_map(barrio_maps_com) if barrio_maps_com else "''"
    if direct_c != "''" and barrio_com != "''":
        ccalc = f"if(string-length(string({direct_c})) > 0,{direct_c},{barrio_com})"
    else:
        ccalc = direct_c if direct_c != "''" else barrio_com
    bcalc = _inline_multi_question_map(barrio_maps_bar) if barrio_maps_bar else "''"

    # Excel stores at most 32,767 chars per cell. Stay below that hard limit and
    # block publication instead of silently truncating a territorial rule.
    for field_name, expr in (("cod_com", ccalc), ("cod_bar", bcalc)):
        if len(expr) > 30000:
            report.blockers.append("FORMULA_TERRITORIAL_EXCESIVA")
            report.warnings.append(
                f"La formula inline de {field_name} tiene {len(expr)} caracteres. Use una tabla territorial publicada y pulldata('@layer') o revise el modelo antes de publicar."
            )

    upsert({
        "type": "calculate", "name": "cod_com", "label": "Codigo Comuna", "calculation": ccalc if len(ccalc) <= 30000 else "''",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 10,
    }, enforce=True)
    upsert({
        "type": "calculate", "name": "cod_bar", "label": "Codigo Barrio", "calculation": bcalc if len(bcalc) <= 30000 else "''",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 20,
    }, enforce=True)
    report.compatibility_notes.append(
        "Codigos territoriales calculados con expresiones inline; territorio.csv se conserva solo como evidencia/auditoria y no es dependencia de ejecucion."
    )

    # Coordenadas derivadas del geopoint bloqueado.
    g = geopoint["name"] if geopoint else "ubicacion_gps"
    upsert({
        "type": "calculate", "name": "longitud", "label": "Longitud",
        "calculation": f"round(pulldata('@geopoint',${{{g}}},'x'),6)", "bind::esri:fieldType": "esriFieldTypeDouble",
    }, enforce=True)
    upsert({
        "type": "calculate", "name": "latitud", "label": "Latitud",
        "calculation": f"round(pulldata('@geopoint',${{{g}}},'y'),6)", "bind::esri:fieldType": "esriFieldTypeDouble",
    }, enforce=True)
    if use_js_projection:
        upsert({
            "type": "calculate", "name": "coord_x", "label": "Coordenada X",
            "calculation": "pulldata('@javascript','origen_nacional.js','x9377',${longitud},${latitud})",
            "bind::esri:fieldType": "esriFieldTypeDouble",
        }, enforce=True)
        upsert({
            "type": "calculate", "name": "coord_y", "label": "Coordenada Y",
            "calculation": "pulldata('@javascript','origen_nacional.js','y9377',${longitud},${latitud})",
            "bind::esri:fieldType": "esriFieldTypeDouble",
        }, enforce=True)
    else:
        upsert({
            "type": "calculate", "name": "coord_x", "label": "Coordenada X", "calculation": "''",
            "bind::esri:fieldType": "esriFieldTypeDouble",
        }, enforce=True)
        upsert({
            "type": "calculate", "name": "coord_y", "label": "Coordenada Y", "calculation": "''",
            "bind::esri:fieldType": "esriFieldTypeDouble",
        }, enforce=True)
        report.warnings.append(
            "Proyeccion JS deshabilitada: coord_x/coord_y quedan para postproceso Python. Esto evita una funcion no soportada en encuestas publicas."
        )

    # Manzana y observaciones: se reutiliza equivalencia clara; si no, se crea campo controlado.
    manz = _candidate(records, ("manzana",), require_select=False)
    if "cod_manz" in by_name:
        report.existing_fields.append("cod_manz")
    elif manz and manz["name"] != "cod_manz":
        upsert({
            "type": "calculate", "name": "cod_manz", "label": "Codigo Manzana",
            "calculation": f"${{{manz['name']}}}", "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 30,
        })
    elif manzana_aplica:
        upsert({
            "type": "text", "name": "cod_manz", "label": "Codigo de Manzana Catastral", "required": "yes",
            "bind::esri:fieldLength": 30,
        })
    else:
        upsert({
            "type": "calculate", "name": "cod_manz", "label": "Codigo Manzana", "calculation": "'No aplica'",
            "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 30,
        })

    obs = _candidate(records, ("observacion", "observaciones", "nota referenciador"), require_select=False)
    if "observ" in by_name:
        report.existing_fields.append("observ")
    elif obs and obs["name"] != "observ":
        upsert({
            "type": "calculate", "name": "observ", "label": "Observaciones",
            "calculation": f"${{{obs['name']}}}", "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 500,
        })
    else:
        upsert({
            "type": "text", "name": "observ", "label": "Observaciones del referenciador",
            "required": "", "appearance": "multiline", "bind::esri:fieldLength": 500,
        })

    upsert({
        "type": "calculate", "name": "gps_acc", "label": "Exactitud GPS m",
        "calculation": f"pulldata('@geopoint',${{{g}}},'horizontalAccuracy')", "bind::esri:fieldType": "esriFieldTypeDouble",
    }, enforce=True)

    # Campos tecnicos de trazabilidad: permiten demostrar en futuros exports qué
    # modelo y catalogo generaron los atributos automaticos.
    from .schema import APP_VERSION
    upsert({
        "type": "calculate", "name": "ginf_ver", "label": "Version Survey GINF",
        "calculation": f"'{APP_VERSION}'", "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 20,
    }, enforce=True)
    upsert({
        "type": "calculate", "name": "ginf_cat", "label": "Huella catalogo territorial",
        "calculation": f"'{territory.catalog_fingerprint}'", "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 40,
    }, enforce=True)
    control_device = "DEVICEID" if capture_target in {"MOBILE", "FIELD"} else "USERAGENT"
    upsert({
        "type": "calculate", "name": "ginf_ctrl", "label": "Control captura GINF",
        "calculation": f"'GPS_READONLY|START_END_METADATA|{control_device}|TARGET_{capture_target}'",
        "bind::esri:fieldType": "esriFieldTypeString", "bind::esri:fieldLength": 120,
    }, enforce=True)

    if use_js_projection:
        report.prospective_status = "MODELO_CONTROLADO_ORGANIZACIONAL"
    else:
        report.prospective_status = "POSTPROCESO_EPSG9377_REQUERIDO"
        report.warnings.append(
            "La encuesta no usa JavaScript para EPSG:9377; coord_x/coord_y se completan en postproceso y la captura no es autocontenida respecto a esos dos atributos."
        )

    output_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_xlsx)
    wb.close()
    _normalize_xlsx_archive(output_xlsx)

    compatibility = scan_xlsform(output_xlsx, target=capture_target, public=not use_js_projection)
    report.compatibility_issues = [x.__dict__ for x in compatibility.issues]
    for issue in compatibility.blockers:
        code = issue.code
        if code not in report.blockers:
            report.blockers.append(code)
        report.warnings.append(f"Compatibilidad {code}: {issue.message}")
    for issue in compatibility.warnings:
        report.warnings.append(f"Compatibilidad {issue.code}: {issue.message}")
    if compatibility.ok:
        report.compatibility_notes.append(f"Gate estatico Survey123 {capture_target}: PASS")
    else:
        report.prospective_status = "BLOQUEADO_COMPATIBILIDAD"
    return report
