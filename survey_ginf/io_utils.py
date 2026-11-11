from __future__ import annotations

from pathlib import Path
import hashlib
import re
import warnings

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


SUPPORTED = {".xlsx", ".xls", ".csv", ".zip"}
_SPREADSHEET_FORMULA_PREFIX = re.compile(r"^\s*[=+\-@]")


def neutralize_spreadsheet_value(value: object) -> object:
    """Convierte texto potencialmente ejecutable en un literal de hoja de calculo.

    Excel y otros visores pueden interpretar como formula una celda cuyo primer
    caracter significativo sea =, +, - o @. El apostrofo inicial es el escape
    compatible con XLSX/CSV y se aplica solamente a strings; los numeros y demas
    tipos conservan su representacion nativa.
    """
    if isinstance(value, str) and _SPREADSHEET_FORMULA_PREFIX.match(value):
        return "'" + value
    return value


def neutralize_tabular_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Devuelve una copia segura para exportacion, incluidos sus encabezados."""
    # DataFrame.map aparece en pandas 2.1; applymap mantiene compatibilidad con
    # el minimo 2.0 declarado por el proyecto.
    frame_map = getattr(frame, "map", None)
    safe = frame_map(neutralize_spreadsheet_value) if callable(frame_map) else frame.applymap(
        neutralize_spreadsheet_value
    )
    safe.columns = [neutralize_spreadsheet_value(column) for column in safe.columns]
    return safe


def write_safe_excel_sheet(frame: pd.DataFrame, writer, **kwargs) -> None:
    """Escribe un DataFrame a XLSX sin permitir formulas provenientes de datos."""
    neutralize_tabular_frame(frame).to_excel(writer, **kwargs)


def write_safe_csv(frame: pd.DataFrame, path_or_buf, **kwargs) -> None:
    """Escribe un CSV neutralizado con la misma politica usada para XLSX."""
    neutralize_tabular_frame(frame).to_csv(path_or_buf, **kwargs)


def file_sha256(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _sheet_score(columns: list[object], rows: int) -> int:
    norms = [re.sub(r"[^a-z0-9]+", "", str(c).lower()) for c in columns]
    joined = "|".join(norms)
    score = min(rows, 1000) // 10
    keywords = {
        "globalid": 80, "objectid": 15, "creationdate": 30, "editdate": 10,
        "comuna": 40, "corregimiento": 40, "barrio": 40, "vereda": 40,
        "longitud": 30, "latitud": 30, "coordx": 30, "coordy": 30,
    }
    for key, weight in keywords.items():
        if key in joined:
            score += weight
    return int(score)


def _excel_call(func, *args, **kwargs):
    # Algunos exports de Survey123 no traen estilo por defecto. openpyxl lo
    # reconstruye correctamente; el warning no es un problema de datos.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Workbook contains no default style.*", category=UserWarning)
        return func(*args, **kwargs)


def read_excel_typed(path, sheet_name=0):
    """Preserve Excel cell types: pandas can merge bools and integers in object columns."""
    if Path(path).suffix.lower() != '.xlsx':
        return _excel_call(pd.read_excel, path, sheet_name=sheet_name, dtype=object, keep_default_na=False, na_values=[''])
    from openpyxl import load_workbook
    headers=list(_excel_call(pd.read_excel, path, sheet_name=sheet_name, nrows=0).columns)
    book=load_workbook(path, read_only=True, data_only=True)
    try:
        sheet=book.worksheets[sheet_name] if isinstance(sheet_name,int) else book[sheet_name]
        rows=[list(row[:len(headers)]) for row in sheet.iter_rows(min_row=2,values_only=True)]
        while rows and all(v is None for v in rows[-1]):
            rows.pop()
        return pd.DataFrame([[float('nan') if v is None or v=='' else v for v in row] for row in rows],columns=headers,dtype=object)
    finally:
        book.close()


def read_table(path: str | Path, sheet_name: str | int | None = "AUTO") -> pd.DataFrame:
    """Lee Excel/CSV/SHP ZIP y conserva metadatos trazables de la fuente."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Formato no soportado: {suffix}")
    if suffix == ".zip":
        from .shapefile_input import read_shapefile_table
        return read_shapefile_table(path)
    if suffix in {".xlsx", ".xls"}:
        if sheet_name not in {None, "AUTO"}:
            df = read_excel_typed(path, sheet_name)
            df.attrs["source_sheet"] = sheet_name
            return df
        xls = _excel_call(pd.ExcelFile, path)
        try:
            sheet_names = list(xls.sheet_names)
        finally:
            xls.close()
        if not sheet_names:
            raise ValueError(f"El libro {path.name} no contiene hojas.")
        best_name = sheet_names[0]
        best_score = -1
        for name in sheet_names:
            try:
                sample = _excel_call(pd.read_excel, path, sheet_name=name, nrows=40)
            except Exception:
                continue
            score = _sheet_score(list(sample.columns), len(sample))
            if score > best_score:
                best_score = score
                best_name = name
        df = read_excel_typed(path, best_name)
        df.attrs["source_sheet"] = best_name
        df.attrs["available_sheets"] = sheet_names
        return df

    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            df = pd.read_csv(path, encoding=encoding, skip_blank_lines=True, dtype=object, keep_default_na=False, na_values=[""])
            df.attrs["source_sheet"] = "CSV"
            df.attrs["source_encoding"] = encoding
            return df
        except UnicodeDecodeError:
            continue
    df = pd.read_csv(path, encoding="latin-1", skip_blank_lines=True, dtype=object, keep_default_na=False, na_values=[""])
    df.attrs["source_sheet"] = "CSV"
    df.attrs["source_encoding"] = "latin-1"
    return df


def _format_sheet(ws, numeric_formats: dict[str, str] | None = None) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    headers = {cell.value: cell.column for cell in ws[1]}
    for name, fmt in (numeric_formats or {}).items():
        col = headers.get(name)
        if not col:
            continue
        for row in range(2, ws.max_row + 1):
            ws.cell(row=row, column=col).number_format = fmt

    for col_idx in range(1, ws.max_column + 1):
        letter = get_column_letter(col_idx)
        max_len = 0
        for row in range(1, min(ws.max_row, 250) + 1):
            value = ws.cell(row=row, column=col_idx).value
            if value is not None:
                max_len = max(max_len, len(str(value)))
        ws.column_dimensions[letter].width = min(max(max_len + 2, 11), 42)


def write_normalized_xlsx(
    df: pd.DataFrame,
    path: str | Path,
    audit: pd.DataFrame | None = None,
    metadata: dict[str, object] | None = None,
    original: pd.DataFrame | None = None,
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        write_safe_excel_sheet(df, writer, index=False, sheet_name="datos_estandar")
        if original is not None:
            write_safe_excel_sheet(original, writer, index=False, sheet_name="datos_originales")
        if audit is not None:
            write_safe_excel_sheet(audit, writer, index=False, sheet_name="auditoria")
        if metadata:
            meta = pd.DataFrame([[k, str(v)] for k, v in metadata.items()], columns=["clave", "valor"])
            write_safe_excel_sheet(meta, writer, index=False, sheet_name="metadatos")
        _format_sheet(
            writer.book["datos_estandar"],
            {"longitud": "0.000000", "latitud": "0.000000", "coord_x": "0.000", "coord_y": "0.000"},
        )
        if audit is not None:
            _format_sheet(writer.book["auditoria"], {
                "coord_consistencia_m": "0.000",
                "coord_fuente_residual_m": "0.000",
            })
        if original is not None:
            _format_sheet(writer.book["datos_originales"])
        if metadata:
            _format_sheet(writer.book["metadatos"])
    return path
