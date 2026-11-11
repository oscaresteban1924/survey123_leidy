"""Documented, reproducible district delivery; never an automatic certification."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
import json
from .branding import add_report_cover
from pathlib import Path
import xml.etree.ElementTree as ET

import pandas as pd

from .geopackage import write_geopackage
from .io_utils import write_safe_csv, read_table
from .requirement_trace import STANDARD_URL

METADATA_GUIDE_URL = "https://www.medellin.gov.co/es/wp-content/uploads/2024/10/DE-GINF-033-Guia-para-la-creacion-y-administracion-de-metadatos-V3.pdf"


def metadata_checklist(docs: Path) -> None:
    fields = [
        ("5.2.1.1", "Título, miniatura, propósito, descripción, créditos institucionales y restricciones"),
        ("5.2.1.2", "Categorías, palabras temáticas, disciplina MinTIC y esquema corporativo cuando aplique"),
        ("5.2.1.3–5.2.1.4", "Fecha de creación de los datos; propietario y autor institucional"),
        ("5.2.2", "Responsable y documentación del metadato"),
        ("5.2.3.1–5.2.3.3", "Estado, escala, extensión y contacto del recurso"),
        ("5.2.3.4–5.2.3.7", "Mantenimiento, evaluación de calidad, linaje y distribución"),
    ]
    write_safe_csv(pd.DataFrame([{"apartado_guia_v3": section, "informacion_por_revisar": label,
                                 "valor_o_evidencia": "", "estado": "PENDIENTE",
                                 "referencia": METADATA_GUIDE_URL} for section, label in fields]),
                   docs / "METADATOS_POR_COMPLETAR.csv", index=False, encoding="utf-8-sig")


PENDING = [
    ("5 y 6", "Escala y exactitud", "Aportar escala, tolerancia acordada y mediciones contra puntos de control. La presencia de coordenadas no demuestra exactitud."),
    ("10.4", "Captura móvil", "Adjuntar autorización del supervisor y pruebas de GPS, reloj, dispositivo y trabajo sin conexión."),
    ("11", "Modelo y relaciones", "Confirmar identificadores propios, dominios y relaciones de repeticiones con el modelo aprobado. Este contenedor exporta las tablas normalizadas como capas punto independientes."),
    ("11.2", "Nombre contractual", "Acordar el identificador del contenedor c##########_yyyy_nombre. El archivo entrega_revision.gpkg usa un nombre provisional, sin inventar contrato."),
    ("13.1", "Metadatos oficiales", "Completar responsable, propósito, fechas del recurso, restricciones, linaje y cobertura; contrastar el XML borrador con DE-GINF-033 y validar su esquema."),
    ("13.2", "Diccionario oficial", "Completar las celdas pendientes del Excel FO-GINF-041 V2 incluido, verificar definiciones y dominios con las fuentes oficiales y obtener revisión del responsable."),
    ("14", "Calidad temática y topológica", "Aportar universo esperado, reglas temáticas y topológicas y criterios de aceptación; la revisión automática de puntos no evalúa redes, polígonos ni cobertura esperada."),
    ("15", "Aceptación de la entrega", "Revisar el expediente con el supervisor y registrar su concepto. La huella de integridad no equivale a aprobación normativa."),
]


def _json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def metadata_draft(path: Path, title: str, identifier: str, purpose: str = "", *, metadata_date: str | None = None) -> None:
    """ISO 19139 namespace skeleton, explicitly incomplete, not XSD-certified."""
    ns = {"gmd": "http://www.isotc211.org/2005/gmd", "gco": "http://www.isotc211.org/2005/gco"}
    for prefix, uri in ns.items():
        ET.register_namespace(prefix, uri)
    def node(parent, name, value=None, kind="CharacterString"):
        item = ET.SubElement(parent, f"{{{ns['gmd']}}}{name}")
        if value is None:
            item.set(f"{{{ns['gco']}}}nilReason", "missing")
        else:
            ET.SubElement(item, f"{{{ns['gco']}}}{kind}").text = value
        return item
    root = ET.Element(f"{{{ns['gmd']}}}MD_Metadata")
    root.append(ET.Comment("BORRADOR INCOMPLETO. No acredita DE-GINF-033 ni validación ISO. Completar y validar antes de entrega oficial."))
    node(root, "fileIdentifier", identifier)
    node(root, "language", "spa")
    node(root, "contact")
    node(root, "dateStamp", datetime.now(timezone.utc).date().isoformat() if metadata_date is None else metadata_date or None, "Date")
    node(root, "metadataStandardName", "ISO 19115 / ISO 19139")
    node(root, "metadataStandardVersion", "ISO 19139:2007")
    identification = ET.SubElement(ET.SubElement(root, f"{{{ns['gmd']}}}identificationInfo"), f"{{{ns['gmd']}}}MD_DataIdentification")
    citation = ET.SubElement(ET.SubElement(identification, f"{{{ns['gmd']}}}citation"), f"{{{ns['gmd']}}}CI_Citation")
    node(citation, "title", title)
    node(citation, "date")
    node(identification, "abstract")
    node(identification, "purpose", purpose or None)
    node(identification, "language", "spa")
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def prepare_design_dossier(directory: Path, design, bundle_id: str) -> None:
    """Prepare the delivery checklist at design time, without inventing responses."""
    docs = directory / "EXPEDIENTE_DISTRITAL"
    docs.mkdir()
    metadata_checklist(docs)
    metadata_draft(docs / "METADATOS_BORRADOR.xml", design.title, bundle_id, design.purpose)
    _json(docs / "PLAN_DE_ENTREGA.json", {
        "estado": "PLANIFICACION_SIN_DATOS_CAPTURADOS", "aprobacion_automatica": False,
        "titulo": design.title, "responsable_diseno": design.author, "objetivo": design.purpose,
        "norma": STANDARD_URL,
        "pendientes": [{"apartado": section, "requisito": title, "accion": action} for section, title, action in PENDING],
    })
    checklist = "\n".join(f"- [ ] {title} ({section}): {action}" for section, title, action in PENDING)
    (docs / "EMPEZAR_AQUI.md").write_text(
        "# Planifique la entrega distrital desde el diseño\n\n"
        "Este paquete es un piloto sin respuestas capturadas. No contiene un producto geográfico final ni aprobación normativa.\n\n"
        "1. Revise el modelo de preguntas, grupos y repeticiones en encuesta.xlsx y diccionario.json.\n"
        "2. Complete y valide METADATOS_BORRADOR.xml con DE-GINF-033. El responsable del diseño no se declara automáticamente custodio del recurso.\n"
        "3. Acuerde los requisitos siguientes con el supervisor antes de capturar datos.\n"
        "4. Tras las pruebas y la captura, exporte las respuestas y utilice Unificar archivos para generar el GeoPackage punto, el diccionario FO-GINF-041 y el informe de calidad.\n"
        "5. Revise por separado las relaciones de repeticiones, adjuntos, líneas y polígonos; la unificación de puntos no los reconstruye.\n\n"
        + checklist + "\n", encoding="utf-8")


def build_district_delivery(delivery: Path, layers: list[dict], run_id: str) -> dict:
    docs = delivery / "EXPEDIENTE_DISTRITAL"
    docs.mkdir()
    metadata_checklist(docs)
    metadata = docs / "METADATOS_BORRADOR"
    metadata.mkdir()
    datasets = []
    for layer in layers:
        # Read normalized Excel, never the DBF (which can truncate long text).
        frame = read_table(delivery / layer["tabla_xlsx"], sheet_name="datos_estandar")
        if len(frame) != layer["registros"]:
            raise ValueError("El número de registros de la tabla no coincide con el manifiesto")
        datasets.append((layer["archivo_fuente"], frame))
    gpkg = "DATOS_SIG/entrega_revision.gpkg"
    reports = write_geopackage(delivery / gpkg, datasets) if datasets else []
    if not reports:
        metadata_draft(metadata / "sin_datos.xml", "Ejecución sin datos procesados", run_id)
    dictionary = []
    for layer, report, (_, frame) in zip(layers, reports, datasets):
        dictionary.extend(report["campos"])
        ids = frame["id_enc"] if "id_enc" in frame else pd.Series([None] * len(frame), dtype=object)
        ids = ids.map(lambda value: "" if pd.isna(value) else str(value).strip())
        report["id_ausente"] = int(ids.eq("").sum())
        report["filas_con_id_duplicado"] = int((ids.ne("") & ids.duplicated(keep=False)).sum())
        report["celdas_vacias"] = sum(int(frame[c].map(lambda value: pd.isna(value) or (isinstance(value, str) and not value.strip())).sum()) for c in frame)
        report["estado_automatico"] = "REQUIERE_CORRECCION" if (report["sin_geometria"] or report["id_ausente"] or report["filas_con_id_duplicado"] or report["celdas_vacias"]) else "CONTROLES_BASICOS_SUPERADOS"
        layer["geopackage"] = gpkg
        layer["capa_gpkg"] = report["capa"]
        metadata_draft(metadata / f"{report['capa']}.xml", str(report["fuente"]), f"{run_id}:{report['capa']}")
    write_safe_csv(pd.DataFrame(dictionary, columns=["capa", "campo_origen", "campo_gpkg", "tipo_almacenamiento", "nulos", "definicion", "dominio"]),
                   docs / "DICCIONARIO_TECNICO.csv", index=False, encoding="utf-8-sig")
    _json(docs / "DICCIONARIO_TECNICO.json", dictionary)
    from .official_dictionary import from_delivery
    official_dictionary = from_delivery(delivery, docs, layers, reports, datasets)
    payload = {"dictionary": {"file": "DICCIONARIO_FO_GINF_041.xlsx", "structure_valid": official_dictionary["structure_valid"], "pending_count": len(official_dictionary["pending"])}, "formato": "survey-ginf-district-delivery-v1", "run_id": run_id,
               "norma": "DE-GINF-018 V4", "fuente_normativa": STANDARD_URL,
               "estado": "PENDIENTE_REVISION_DISTRITAL", "aprobacion_automatica": False,
               "crs": "EPSG:9377", "capas": reports,
               "pendientes": [{"apartado": section, "requisito": title, "accion": action} for section, title, action in PENDING],
               "limites": ["Atributos conservados desde el XLSX normalizado, incluido su escape de seguridad para hojas de cálculo.",
                           "FID es una clave técnica y no reemplaza id_enc.",
                           "No se imputan valores ausentes ni códigos especiales sin conocer su causa.",
                           "No se reconstruyen relaciones ni geometrías línea/polígono desde tablas punto."]}
    _json(docs / "INFORME_CALIDAD.json", payload)
    rows = "".join(f"<tr><th scope='row'>{escape(r['capa'])}</th><td>{r['registros']}</td><td>{r['sin_geometria']}</td><td>{r['id_ausente']}</td><td>{r['filas_con_id_duplicado']}</td><td>{r['celdas_vacias']}</td></tr>" for r in reports)
    steps = "".join(f"<details><summary>{escape(title)} · apartado {section}</summary><p>{escape(action)}</p></details>" for section, title, action in PENDING)
    html = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisión de entrega distrital</title><style>body{font:17px/1.6 system-ui,sans-serif;background:#f3f6f8;color:#172d3b;margin:0}main{max-width:1080px;margin:auto;padding:40px 24px}h1{line-height:1.2}section,details{background:white;padding:20px;border:1px solid #ccd8df;border-radius:12px;margin:16px 0}a{color:#075c7e}summary{cursor:pointer;font-weight:650}table{width:100%;border-collapse:collapse}td,th{padding:12px;text-align:left;border-bottom:1px solid #ccd8df}.scroll{overflow:auto}.status{background:#fff0d2;padding:16px;border-radius:8px}small{color:#445968}@media print{details{break-inside:avoid}}</style><main>
<small>SURVEY GINF · DE-GINF-018 V4</small><h1>Prepare su entrega para revisión</h1>
<p class="status"><strong>Pendiente de revisión distrital.</strong> Los archivos están preparados para comprobación técnica. No constituyen una certificación ni un aval del supervisor.</p>
<section><h2>1. Abra y compruebe los datos</h2><p>Abra <a href="../DATOS_SIG/entrega_revision.gpkg">el GeoPackage</a> en su aplicación SIG. Compruebe las capas punto en EPSG:9377 y sus atributos completos. El nombre del contenedor es provisional.</p><p>Se conserva cada fila, incluso cuando no tiene geometría. Los nombres de campos tienen hasta diez caracteres; consulte su correspondencia en el <a href="DICCIONARIO_TECNICO.csv">diccionario técnico</a>.</p></section>
<section><h2>2. Revise los hallazgos</h2><p>Las cifras son conteos sobre lo recibido; no miden exactitud de campo ni completitud respecto a un universo desconocido. Los identificadores duplicados se cuentan por fila dentro de cada capa.</p><div class="scroll"><table><thead><tr><th>Capa</th><th>Filas</th><th>Sin geometría</th><th>Sin ID</th><th>ID duplicado</th><th>Celdas vacías</th></tr></thead><tbody>""" + rows + """</tbody></table></div><p>Corrija las fuentes o utilice el flujo de revisión de la aplicación y genere nuevamente la entrega. No reemplace vacíos por códigos especiales sin confirmar la causa.</p><a href="INFORME_CALIDAD.json">Consultar evidencia detallada</a></section>
<section><h2>3. Complete el expediente con el responsable</h2><p>Descargue el <a href="DICCIONARIO_FO_GINF_041.xlsx">diccionario en el formato oficial FO-GINF-041 V2</a> y consulte las <a href="VALIDACION_DICCIONARIO.json">celdas pendientes</a>. Se preservan el instructivo, las listas y las hojas oficiales. Su diligenciamiento no equivale a aprobación distrital.</p><p>Abra cada requisito para conocer la siguiente acción. Los XML de METADATOS_BORRADOR contienen campos ausentes explícitos; deben completarse y validarse antes de una entrega oficial.</p>""" + steps + """</section><section><h2>4. Obtenga y conserve la aprobación</h2><p>Preserve esta carpeta original y su atestación. Trabaje los documentos oficiales en una copia separada y conserve el concepto del supervisor. Modificar archivos de la carpeta atestada invalida su verificación de integridad.</p><p>Este expediente no incluye pruebas móviles, publicación de repeticiones ni validación de roles de ArcGIS.</p></section></main></html>"""
    if not reports:
        html = html.replace('<a href="../DATOS_SIG/entrega_revision.gpkg">el GeoPackage</a>',
                            'el contenedor cuando existan datos procesados (no se generó GeoPackage en esta ejecución)')
    (docs / "EMPEZAR_AQUI.html").write_text(add_report_cover(html, "Expediente de entrega distrital", "Datos, diccionario y controles para revisión"), encoding="utf-8")
    return {"estado": payload["estado"], "guia": "EXPEDIENTE_DISTRITAL/EMPEZAR_AQUI.html",
            "informe": "EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json", "geopackage": gpkg if reports else None,
            "capas": len(reports)}
