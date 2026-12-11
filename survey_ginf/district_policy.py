"""Mandatory district dossier gate shared by product generators and downloads."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile
import tempfile

from .io_utils import file_sha256

CONTROL = "EXPEDIENTE_DISTRITAL/CONTROL_DISTRITAL.json"
STATUS = "PENDIENTE_REVISION_DISTRITAL"
REQUIRED = {"METADATOS_POR_COMPLETAR.csv"}


def seal_product(root: Path, kind: str) -> dict:
    docs = root / "EXPEDIENTE_DISTRITAL"
    files = {p.relative_to(root).as_posix(): file_sha256(p) for p in sorted(docs.rglob("*"))
             if p.is_file() and p.name != "CONTROL_DISTRITAL.json"}
    payload = {"format": "ginf-district-gate-v1", "product": kind, "mandatory": True,
               "status": STATUS, "official_delivery_allowed": False,
               "next_step": "Complete los pendientes y obtenga revisión institucional; la aprobación técnica no acredita conformidad distrital.",
               "files_sha256": files}
    (root / CONTROL).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    require_product(root)
    return payload


def _check(read, names):
    try:
        value = json.loads(read(CONTROL))
        if (value.get("format") != "ginf-district-gate-v1" or value.get("mandatory") is not True
                or value.get("status") != STATUS or value.get("official_delivery_allowed") is not False):
            raise ValueError("Estado distrital inválido")
        hashes = value["files_sha256"]
        if not isinstance(hashes, dict) or not hashes:
            raise ValueError("Expediente sin documentos")
        expected = set(hashes)
        if not {"EXPEDIENTE_DISTRITAL/" + name for name in REQUIRED} <= expected:
            raise ValueError("Falta la lista de metadatos")
        if not any(name.endswith(".xml") for name in expected):
            raise ValueError("Faltan metadatos XML")
        if not any("EMPEZAR_AQUI" in name for name in expected):
            raise ValueError("Falta la guía de revisión")
        if not any("DICCIONARIO" in name for name in expected):
            raise ValueError("Falta el diccionario")
        if "EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json" not in expected:
            raise ValueError("Falta el informe de calidad")
        from .official_dictionary import FILENAME, REPORT, validate_dictionary
        dictionary_path = "EXPEDIENTE_DISTRITAL/" + FILENAME
        report_path = "EXPEDIENTE_DISTRITAL/" + REPORT
        if not {dictionary_path, report_path} <= expected:
            raise ValueError("Falta el formato oficial FO-GINF-041 o su validación")
        dictionary_report = json.loads(read(report_path))
        if dictionary_report.get("structure_valid") is not True or dictionary_report.get("official_delivery_allowed") is not False:
            raise ValueError("Estado de diccionario inválido")
        dictionary_content = read(dictionary_path)
        if hashlib.sha256(dictionary_content).hexdigest() != dictionary_report.get("workbook_sha256"):
            raise ValueError("El diccionario no coincide con su validación")
        validate_dictionary(dictionary_content, dictionary_report.get("field_count"))
        actual = {name for name in names if name.startswith("EXPEDIENTE_DISTRITAL/") and not name.endswith("/") and name != CONTROL}
        if expected != actual:
            raise ValueError("El expediente tiene documentos ausentes o no registrados")
        for name, digest in hashes.items():
            if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or "\\" in name:
                raise ValueError("Ruta de expediente inválida")
            if hashlib.sha256(read(name)).hexdigest() != digest:
                raise ValueError("El expediente cambió")
        return value
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("CONTROL_DISTRITAL: expediente obligatorio ausente, incompleto o alterado. Genere nuevamente el producto.") from exc


def require_product(root: Path) -> dict:
    root = root.resolve()
    def read(name):
        path = root / name
        if root not in path.resolve().parents or path.is_symlink():
            raise ValueError("Ruta inválida")
        return path.read_bytes()
    return _check(read, {p.relative_to(root).as_posix() for p in (root / "EXPEDIENTE_DISTRITAL").rglob("*") if p.is_file()})


def require_archive(archive: zipfile.ZipFile) -> dict:
    if len(archive.namelist()) != len(set(archive.namelist())):
        raise ValueError("CONTROL_DISTRITAL: entradas duplicadas")
    return _check(archive.read, set(archive.namelist()))


def prepare_form_dossier(root: Path, form: Path, title: str, identity: str) -> dict:
    from .district_delivery import metadata_checklist, metadata_draft, PENDING
    import pandas as pd
    from .io_utils import write_safe_csv
    docs = root / "EXPEDIENTE_DISTRITAL"
    docs.mkdir(exist_ok=True)
    metadata_checklist(docs)
    if not (docs / "METADATOS_BORRADOR.xml").exists():
        metadata_draft(docs / "METADATOS_BORRADOR.xml", title, identity, metadata_date="")
    fields = pd.read_excel(form, sheet_name="survey", dtype=object, keep_default_na=False)
    write_safe_csv(fields, docs / "DICCIONARIO_XLSFORM.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelFile(form) as workbook:
        for sheet, filename in [('choices', 'DOMINIOS_XLSFORM.csv'), ('settings', 'CONFIGURACION_XLSFORM.csv')]:
            if sheet in workbook.sheet_names:
                write_safe_csv(pd.read_excel(workbook, sheet_name=sheet, dtype=object, keep_default_na=False),
                               docs / filename, index=False, encoding='utf-8-sig')
    from .official_dictionary import from_xlsform
    dictionary_check = from_xlsform(form, docs, title, identity)
    quality = {"dictionary": {"structure_valid": dictionary_check["structure_valid"], "pending_count": len(dictionary_check["pending"])}, "status": STATUS, "scope": "Diseño XLSForm; no evalúa respuestas capturadas",
               "rows": len(fields), "official_delivery_allowed": False,
               "pending": [{"section": s, "requirement": t, "action": a} for s, t, a in PENDING]}
    (docs / "INFORME_CALIDAD.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    (docs / "EMPEZAR_AQUI.md").write_text(
        "# Revisión distrital obligatoria\n\nEstado: PENDIENTE DE REVISIÓN DISTRITAL.\n\n"
        "1. Revise el diccionario y las reglas del XLSForm.\n"
        "2. Complete los metadatos y contraste DE-GINF-033 y FO-GINF-041.\n"
        "3. Documente las pruebas reales, la calidad y los pendientes del informe.\n"
        "4. Obtenga el concepto del supervisor antes de la entrega oficial.\n\n"
        "Este producto es material para revisión o piloto; no acredita cumplimiento. "
        "La aprobación para publicar un piloto no equivale a aprobación distrital. "
        "Conserve el paquete original. Cambiar su contenido invalida su integridad.\n", encoding="utf-8")
    return seal_product(root, "FORMULARIO")


def form_dossier_entries(content: bytes, title: str, identity: str) -> dict[str, bytes]:
    with tempfile.TemporaryDirectory(prefix="ginf-district-") as temp:
        root = Path(temp)
        form = root / "form.xlsx"
        form.write_bytes(content)
        prepare_form_dossier(root, form, title, identity)
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / "EXPEDIENTE_DISTRITAL").rglob("*") if p.is_file()}


def prepare_report_dossier(root: Path, title: str, identity: str) -> dict:
    """Evidence/report products have a documentary profile, not fictitious geometry."""
    from .district_delivery import metadata_checklist, metadata_draft, PENDING
    docs = root / 'EXPEDIENTE_DISTRITAL'
    docs.mkdir(exist_ok=True)
    metadata_checklist(docs)
    metadata_draft(docs / 'METADATOS_BORRADOR.xml', title, identity)
    inventory = [{"archivo": p.relative_to(root).as_posix(), "sha256": file_sha256(p)}
                 for p in sorted(root.iterdir()) if p.is_file() and p.name != 'ATTESTATION_GINF.json']
    (docs / 'DICCIONARIO_DOCUMENTAL.json').write_text(json.dumps({
        "perfil": "EVIDENCIA_DOCUMENTAL", "campos": {"archivo": "Ruta relativa del documento", "sha256": "Huella de integridad del documento"},
        "documentos": inventory}, ensure_ascii=False, indent=2), encoding='utf-8')
    from .official_dictionary import write_dictionary
    write_dictionary(docs, [{"name": "inventario_documental", "alias": title, "description": "Inventario de los documentos de esta entrega", "count": len(inventory),
        "notes": "Tabla documental sin geometría; sistema de coordenadas no aplicable.", "fields": [
        {"name": "archivo", "type": "Texto/String", "description": "Ruta relativa del documento", "nullable": False},
        {"name": "sha256", "type": "Texto/String", "length": 64, "description": "Huella SHA-256 del archivo", "nullable": False}]}], scope="INVENTARIO_DOCUMENTAL")
    (docs / 'INFORME_CALIDAD.json').write_text(json.dumps({
        "status": STATUS, "official_delivery_allowed": False,
        "alcance": "Inventario y trazabilidad documental. No representa validación geográfica o normativa.",
        "pendientes": [dict(apartado=s, requisito=t, accion=a) for s, t, a in PENDING]}, ensure_ascii=False, indent=2), encoding='utf-8')
    (docs / 'EMPEZAR_AQUI.md').write_text(
        '# Revisión obligatoria de evidencia\n\nCompruebe el inventario, el origen y el alcance de estos documentos. '
        'Vincule los informes al expediente del producto correspondiente. Complete los metadatos y obtenga revisión institucional. '
        'Esta evidencia no es una entrega geográfica aprobada; no requiere inventar geometrías ni mediciones de campo.\n', encoding='utf-8')
    return seal_product(root, 'EVIDENCIA_DOCUMENTAL')
