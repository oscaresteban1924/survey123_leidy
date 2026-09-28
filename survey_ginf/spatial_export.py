from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math
import os
import shutil
import tempfile
import uuid
import zipfile

import pandas as pd
from pyproj import CRS

from .io_utils import file_sha256, write_safe_csv
from .schema import STANDARD_NAMES
from .district_delivery import build_district_delivery


@dataclass(frozen=True)
class ShapefileExport:
    directory: Path
    shp: Path
    zip_path: Path
    fields_json: Path
    records: int
    geometries: int
    null_geometries: int
    files_sha256: dict[str, str]
    truncations: dict[str, int]


_TEXT_WIDTHS = {
    "id_enc": 80, "cod_com": 16, "cod_bar": 32, "fecha": 10,
    "hr_inicio": 8, "hr_fin": 8, "disposit": 120, "cod_manz": 32,
    "observ": 254, "estado": 48, "hallazgos": 254,
}
_NUMERIC = {
    "longitud": (18, 6), "latitud": (18, 6),
    "coord_x": (20, 3), "coord_y": (20, 3), "calidad": (8, 2),
}
_DBF_NAMES = {
    "id_enc": "id_enc", "cod_com": "cod_com", "cod_bar": "cod_bar",
    "longitud": "longitud", "latitud": "latitud", "coord_x": "coord_x",
    "coord_y": "coord_y", "fecha": "fecha", "hr_inicio": "hr_inicio",
    "hr_fin": "hr_fin", "disposit": "disposit", "cod_manz": "cod_manz",
    "observ": "observ", "estado": "estado", "hallazgos": "hallazgos",
    "quality_score": "calidad",
}


def _clean_text(value, width: int) -> tuple[str, bool]:
    if value is None or pd.isna(value):
        return "", False
    text = str(value).replace("\x00", "").strip()
    encoded = text.encode("utf-8")
    if len(encoded) <= width:
        return text, False
    # DBF mide el ancho en bytes. ``ignore`` solo descarta el codepoint incompleto
    # del borde porque ``encoded`` proviene de un str Unicode válido.
    return encoded[:width].decode("utf-8", errors="ignore"), True


def _number(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _zip_directory(directory: Path, destination: Path) -> None:
    with tempfile.NamedTemporaryFile(prefix="ginf_shp_", suffix=".zip", dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(directory.iterdir()):
                if path.is_file():
                    archive.write(path, arcname=path.name)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def export_point_shapefile(
    data: pd.DataFrame,
    audit: pd.DataFrame | None,
    output_dir: str | Path,
    layer_name: str,
) -> ShapefileExport:
    """Exporta todos los registros como Point SHP EPSG:9377.

    Las filas sin un par X/Y válido se conservan como geometría NULL. El DBF usa
    únicamente el modelo estándar y tres campos de control para evitar nombres
    truncados ambiguos y el límite de columnas de los formatos heredados.
    """
    try:
        import shapefile
    except ImportError as exc:  # pragma: no cover - dependencia declarada
        raise RuntimeError("Falta la dependencia pyshp requerida para exportar SHP.") from exc

    root = Path(output_dir)
    layers_root = root / "ENTREGA_FINAL_GINF" / "CAPAS_SHP"
    layers_root.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in layer_name).strip("_")[:80] or "capa_ginf"
    final_dir = layers_root / safe_name
    final_zip = layers_root / f"{safe_name}_SHP.zip"

    export = data.loc[:, [name for name in STANDARD_NAMES if name in data.columns]].copy()
    if audit is not None:
        for source, target in (("estado", "estado"), ("hallazgos", "hallazgos"), ("quality_score", "quality_score")):
            if source in audit.columns:
                export[target] = audit[source].reindex(export.index)

    fields = list(export.columns)
    field_dictionary = []
    truncations = {field: 0 for field in fields if field not in _NUMERIC}
    geometries = 0
    with tempfile.TemporaryDirectory(prefix="ginf_shp_stage_", dir=layers_root) as temporary:
        stage = Path(temporary) / safe_name
        stage.mkdir()
        base = stage / safe_name
        writer = shapefile.Writer(str(base), shapeType=shapefile.POINT, encoding="utf-8")
        writer.autoBalance = 1
        for source in fields:
            dbf = _DBF_NAMES.get(source, source[:10].lower())
            if source in _NUMERIC:
                width, decimals = _NUMERIC[source]
                writer.field(dbf, "N", size=width, decimal=decimals)
                kind = "numérico"
            else:
                width = _TEXT_WIDTHS.get(source, 120)
                writer.field(dbf, "C", size=width)
                decimals = 0
                kind = "texto"
            field_dictionary.append({"campo_dbf": dbf, "campo_origen": source, "tipo": kind, "longitud": width, "decimales": decimals})

        for _, row in export.iterrows():
            x = _number(row.get("coord_x")); y = _number(row.get("coord_y"))
            if x is not None and y is not None:
                writer.point(x, y); geometries += 1
            else:
                writer.null()
            values = []
            for field in fields:
                if field in _NUMERIC:
                    values.append(_number(row.get(field)))
                else:
                    value, truncated = _clean_text(row.get(field), _TEXT_WIDTHS.get(field, 120))
                    values.append(value)
                    if truncated:
                        truncations[field] += 1
            writer.record(*values)
        writer.close()

        for item in field_dictionary:
            item["valores_truncados"] = int(truncations.get(str(item["campo_origen"]), 0))

        (stage / f"{safe_name}.prj").write_text(CRS.from_epsg(9377).to_wkt(version="WKT1_ESRI"), encoding="utf-8")
        (stage / f"{safe_name}.cpg").write_text("UTF-8", encoding="ascii")
        fields_path = stage / f"{safe_name}_campos.json"
        fields_path.write_text(json.dumps({
            "layer": safe_name, "crs": "EPSG:9377", "geometry": "Point",
            "records": len(export), "geometries": geometries,
            "null_geometries": len(export) - geometries,
            "truncamientos_dbf": {key: value for key, value in truncations.items() if value},
            "total_valores_truncados": int(sum(truncations.values())),
            "fields": field_dictionary,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        if final_dir.exists():
            shutil.rmtree(final_dir)
        shutil.move(str(stage), str(final_dir))

    _zip_directory(final_dir, final_zip)
    files_sha = {path.name: file_sha256(path) for path in sorted(final_dir.iterdir()) if path.is_file()}
    files_sha[final_zip.name] = file_sha256(final_zip)
    return ShapefileExport(
        final_dir, final_dir / f"{safe_name}.shp", final_zip,
        final_dir / f"{safe_name}_campos.json", len(export), geometries,
        len(export) - geometries, files_sha,
        {key: value for key, value in truncations.items() if value},
    )


def _stage_final_delivery(output_dir: str | Path, manifest: dict, delivery: Path) -> tuple[Path, Path]:
    """Construye el índice humano/máquina de la entrega definitiva."""
    root = Path(output_dir)
    tables = delivery / "TABLAS_XLSX"
    originals = delivery / "FUENTES_ORIGINALES"
    evidence = delivery / "EVIDENCIA"
    tables.mkdir(parents=True, exist_ok=True)
    originals.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)

    def delivery_path(path: Path) -> str:
        """Representa una ruta de la entrega sin amarrarla al equipo de origen."""
        try:
            relative = path.resolve().relative_to(delivery.resolve())
        except ValueError as exc:
            raise ValueError(f"La ruta no pertenece a ENTREGA_FINAL_GINF: {path}") from exc
        return relative.as_posix()

    def normalize_layer(value: object, *, is_shapefile: bool = False) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        source = Path(raw)
        if not source.is_file():
            raise FileNotFoundError(f"Falta el artefacto espacial de la entrega: {source}")
        try:
            relative = source.resolve().relative_to((root / "ENTREGA_FINAL_GINF").resolve())
        except ValueError:
            relative = Path("CAPAS_SHP") / source.parent.name / source.name
        target = delivery / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_shapefile:
            # Copiar solo componentes de esta capa, nunca residuos de otras capas.
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                sibling = source.with_suffix(suffix)
                if sibling.is_file():
                    shutil.copy2(sibling, target.with_suffix(suffix))
            dictionary = source.with_name(source.stem + "_campos.json")
            if dictionary.is_file():
                shutil.copy2(dictionary, target.with_name(target.stem + "_campos.json"))
        else:
            shutil.copy2(source, target)
        if not target.is_file():
            raise IOError(f"No fue posible incorporar el artefacto espacial: {source}")
        return delivery_path(target)

    layers = []
    for row in manifest.get("resultados") or []:
        if row.get("estado_lote") not in {"PROCESADO", "REUTILIZADO_CACHE"}:
            continue
        workbook = Path(str(row.get("salida") or ""))
        if not workbook.is_file():
            raise FileNotFoundError(f"Falta la tabla normalizada de la entrega: {workbook}")
        expected_output_sha = row.get("output_sha256")
        if expected_output_sha and file_sha256(workbook) != expected_output_sha:
            raise IOError(f"La tabla normalizada no coincide con el manifiesto: {workbook.name}")
        target = tables / workbook.name
        shutil.copy2(workbook, target)
        if expected_output_sha and file_sha256(target) != expected_output_sha:
            raise IOError(f"La copia de tabla no coincide con el manifiesto: {target.name}")
        source_archive = Path(str(row.get("fuente_preservada") or ""))
        expected_source_sha = str(row.get("source_sha256") or "")
        if not source_archive.is_file():
            raise FileNotFoundError(f"Falta la fuente binaria preservada: {source_archive}")
        if not expected_source_sha or file_sha256(source_archive) != expected_source_sha:
            raise IOError(f"La fuente preservada no coincide con el manifiesto: {source_archive.name}")
        original_target = originals / source_archive.name
        shutil.copy2(source_archive, original_target)
        if file_sha256(original_target) != expected_source_sha:
            raise IOError(f"La copia de entrega no coincide con la fuente: {source_archive.name}")
        layers.append({
            "archivo_fuente": row.get("archivo"), "registros": int(row.get("registros") or 0),
            "tabla_xlsx": delivery_path(target),
            "capa_shp": normalize_layer(row.get("capa_shp"), is_shapefile=True),
            "shapefile_zip": normalize_layer(row.get("capa_shp_zip")),
            "fuente_original": delivery_path(original_target), "source_sha256": expected_source_sha,
            "geometrias": int(row.get("geometrias") or 0),
            "sin_geometria": int(row.get("sin_geometria") or 0),
            "crs": "EPSG:9377",
        })
    for name in ("MANIFIESTO_LOTE_GINF.json", "RESUMEN_LOTE_GINF.csv", "BITACORA_GINF.jsonl", "REPORTE_EJECUTIVO_GINF.html",
                 "MANIFIESTO_BASE.json", "REVISION_APLICADA.json", "REVIEW_MANIFEST.json", "REVIEW_APPROVAL.json",
                 "REVIEW_DIFF.csv", "APPLY_RECEIPT.json", "COLA_REVISION_SNAPSHOT.xlsx"):
        source = root / name
        if source.is_file():
            shutil.copy2(source, evidence / name)
    district = build_district_delivery(delivery, layers, str(manifest.get("run_id") or "sin-identificador"))
    payload = {
        "format": "survey-ginf-final-delivery-v1", "run_id": manifest.get("run_id"),
        "directorio_definitivo": ".", "crs_capas": "EPSG:9377",
        "tipo_geometria": "Point", "capas": layers,
        "expediente_distrital": district,
        "nota": "La carpeta ENTREGA_FINAL_GINF es autocontenida: incluye fuentes binarias, tablas auditables, capas SIG, evidencia y atestación portable.",
    }
    index = delivery / "INDICE_ENTREGA_GINF.json"
    index.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_safe_csv(
        pd.DataFrame(layers), delivery / "INDICE_ENTREGA_GINF.csv",
        index=False, encoding="utf-8-sig",
    )
    readme = delivery / "LEEME_ENTREGA.txt"
    readme.write_text(
        "SALIDA DEFINITIVA SURVEY GINF\n\n"
        "EMPIECE POR EXPEDIENTE_DISTRITAL/EMPEZAR_AQUI.html: guía de revisión y pendientes.\n"
        "DATOS_SIG: GeoPackage punto EPSG:9377, sin truncamiento DBF.\n"
        "EXPEDIENTE_DISTRITAL: diccionario técnico, XML borrador e informe de calidad.\n"
        "Estado: pendiente de revisión distrital; no constituye aprobación normativa.\n\n"
        "1. CAPAS_SHP: capas punto EPSG:9377 completas y paquetes ZIP.\n"
        "2. TABLAS_XLSX: datos estándar, datos originales, auditoría y metadatos.\n"
        "3. FUENTES_ORIGINALES: copias binarias verificadas mediante SHA-256.\n"
        "4. EVIDENCIA: manifiesto, resumen, bitácora y reporte ejecutivo.\n"
        "5. ATTESTATION_GINF.json: sello portable de todos los archivos de esta entrega.\n\n"
        "Las filas sin coordenadas válidas se preservan como geometría nula y se contabilizan en el índice.\n",
        encoding="utf-8",
    )
    from .district_policy import seal_product
    seal_product(delivery, "DATOS_NORMALIZADOS")
    # Every standalone layer ZIP carries the same mandatory dossier.
    for layer in layers:
        if layer['shapefile_zip']:
            source = delivery / layer['shapefile_zip']
            target = source.with_name(source.stem + '_DISTRITAL.zip')
            with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
                for item in original.infolist():
                    if not item.filename.startswith('EXPEDIENTE_DISTRITAL/'):
                        archive.writestr(item, original.read(item))
                for path in sorted((delivery / 'EXPEDIENTE_DISTRITAL').rglob('*')):
                    if path.is_file():
                        archive.write(path, path.relative_to(delivery).as_posix())
            target.replace(source)
            layer['shapefile_zip'] = delivery_path(source)
    index.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    write_safe_csv(pd.DataFrame(layers), delivery / 'INDICE_ENTREGA_GINF.csv', index=False, encoding='utf-8-sig')
    return delivery, index


def build_final_delivery(output_dir: str | Path, manifest: dict) -> tuple[Path, Path]:
    """Reconstruye la entrega únicamente con los artefactos del manifiesto actual."""
    root = Path(output_dir).resolve()
    final = root / "ENTREGA_FINAL_GINF"
    if final.is_symlink() or final.resolve().parent != root:
        raise ValueError("La entrega debe ser un directorio propio de la salida")
    with tempfile.TemporaryDirectory(prefix=".delivery-stage-", dir=root) as temporary:
        staging = Path(temporary) / "new"
        _stage_final_delivery(root, manifest, staging)
        # El respaldo queda fuera del temporal: si también falla restaurarlo,
        # permanece disponible para recuperación en lugar de ser eliminado.
        previous = root / f".delivery-backup-{uuid.uuid4().hex}"
        if final.exists():
            final.rename(previous)
        try:
            staging.rename(final)
        except Exception:
            if previous.exists():
                previous.rename(final)
            raise
        if previous.exists():
            if previous.resolve().parent != root:
                raise ValueError("Respaldo de entrega fuera de la salida")
            shutil.rmtree(previous)
    return final, final / "INDICE_ENTREGA_GINF.json"
