"""FO-GINF-041: populate the published OOXML without dropping Excel extensions."""
from copy import deepcopy
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import re
import math
from lxml import etree as ET

RESOURCES = Path(__file__).parent / "resources"
FILENAME = "DICCIONARIO_FO_GINF_041.xlsx"
REPORT = "VALIDACION_DICCIONARIO.json"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "xm": "http://schemas.microsoft.com/office/excel/2006/main"}
S = "{" + NS["s"] + "}"
PARTS = {"DiccionarioDatos": "xl/worksheets/sheet1.xml", "Dominios": "xl/worksheets/sheet2.xml"}


def parse(data):
    return ET.fromstring(data, parser=ET.XMLParser(resolve_entities=False, no_network=True))


def source():
    metadata = json.loads((RESOURCES / "fo_ginf_041_source.json").read_text(encoding="utf-8"))
    content = (RESOURCES / "fo_ginf_041_v2.xlsx").read_bytes()
    if hashlib.sha256(content).hexdigest() != metadata["sha256"]:
        raise ValueError("La plantilla FO-GINF-041 instalada no coincide con la fuente verificada.")
    return content, metadata


def _cell(row, column, value):
    ref = f"{column}{row.get('r')}"
    cell = next((c for c in row if c.get("r") == ref), None)
    if cell is None:
        cell = ET.SubElement(row, S + "c", r=ref)
    for child in list(cell):
        cell.remove(child)
    cell.attrib.pop("t", None)
    if value is None or value == "":
        return
    if isinstance(value, (int, float)):
        ET.SubElement(cell, S + "v").text = str(value)
    else:
        text = str(value)
        if len(text) > 32767 or any(ord(c) < 32 and c not in '\t\n\r' for c in text):
            raise ValueError("Un texto del diccionario excede la capacidad de Excel o contiene caracteres no válidos.")
        cell.set("t", "inlineStr")  # Literal even when labels begin with '='.
        ET.SubElement(ET.SubElement(cell, S + "is"), S + "t").text = text


def _wrapped_styles(data):
    root = parse(data)
    formats = root.find('s:cellXfs', NS)
    mapping = {}
    for index, item in enumerate(list(formats)):
        clone = deepcopy(item)
        alignment = clone.find('s:alignment', NS)
        if alignment is None:
            alignment = ET.SubElement(clone, S+'alignment')
        alignment.set('wrapText', '1')
        alignment.set('vertical', 'top')
        clone.set('applyAlignment', '1')
        mapping[str(index)] = str(len(formats))
        formats.append(clone)
    formats.set('count', str(len(formats)))
    return ET.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True), mapping


def _populate(data, rows, last_column, original_last, style_map):
    root = parse(data)
    sheet_data = root.find("s:sheetData", NS)
    original = sheet_data.find("s:row[@r='8']", NS)
    sample = deepcopy(original)
    existing_rows = {int(row.get("r")): deepcopy(row) for row in sheet_data if int(row.get("r")) >= 8}
    last = max(original_last, 7 + len(rows))
    widths = {}
    for col in root.findall('s:cols/s:col', NS):
        for index in range(int(col.get('min')), int(col.get('max'))+1):
            widths[index] = float(col.get('width', '20'))
    for row in list(sheet_data):
        if int(row.get("r")) >= 8:
            sheet_data.remove(row)
    for number in range(8, last + 1):
        row = deepcopy(existing_rows.get(number, sample))
        row.set("r", str(number))
        for cell in row:
            cell.set("r", re.sub(r"\d+$", str(number), cell.get("r")))
            for child in list(cell):
                cell.remove(child)
            cell.attrib.pop("t", None)
        if number - 8 < len(rows):
            height = float(row.get('ht', '17.1'))
            for column, value in rows[number - 8].items():
                _cell(row, column, value)
                cell = next(c for c in row if c.get('r') == f'{column}{number}')
                cell.set('s', style_map.get(cell.get('s', '0'), '0'))
                index = sum((ord(ch)-64)*26**p for p,ch in enumerate(reversed(column)))
                lines = sum(max(1, math.ceil(len(line)/max(8, widths.get(index,20)*0.8))) for line in str(value or '').split('\n'))
                height = max(height, min(409, lines*14+8))
            row.set('ht', str(height))
            row.set('customHeight', '1')
        sheet_data.append(row)
    root.find("s:dimension", NS).set("ref", f"B2:{last_column}{last}")
    # Preserve both traditional and x14 validations, expanding their target ranges.
    for node in root.xpath(".//xm:sqref | .//s:dataValidation", namespaces=NS):
        text = node.text if ET.QName(node).localname == "sqref" else node.get("sqref", "")
        text = re.sub(rf"(:[A-Z]+){original_last}(?=\s|$)", lambda m: m[1] + str(last), text or "")
        if ET.QName(node).localname == "sqref":
            node.text = text
        else:
            node.set("sqref", text)
    return ET.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), last


def _table(data, last):
    root = parse(data)
    root.set("ref", re.sub(r"\d+$", str(last), root.get("ref")))
    for node in root.findall("s:autoFilter", NS):
        node.set("ref", root.get("ref"))
    return ET.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def write_dictionary(directory: Path, datasets: list[dict], domains=None, scope="DATOS_GENERADOS"):
    template, metadata = source()
    rows, pending = [], []
    valid_types = {"Texto/String", "Entero corto/Short integer", "Entero largo/Long integer", "Doble/Double", "Fecha/Date"}
    for dataset in datasets:
        for field in dataset.get("fields", []):
            row_number = len(rows) + 8
            native = field.get("storage", "")
            dtype = field.get("type", "Seleccione")
            if dtype not in valid_types:
                dtype = "Seleccione"
            row = {"B": dataset.get("container", ""), "C": dataset["name"],
                   "D": dataset.get("alias", dataset["name"]), "E": dataset.get("geometry", "Tablas"),
                   "F": dataset.get("count"), "G": dataset.get("description", ""), "H": "Seleccione",
                   "I": "", "J": dataset.get("crs_choice", "Seleccione"), "K": date.today().isoformat(),
                   "L": "Seleccione", "M": "", "N": "", "O": field["name"], "P": dtype,
                   "Q": field.get("length"), "R": field.get("alias", field["name"]),
                   "S": field.get("description", ""),
                   "T": "Si  " if field.get("nullable") is True else "No" if field.get("nullable") is False else "Seleccione",
                   "U": field.get("domain", ""), "V": "Seleccione", "W": "Seleccione", "X": "Seleccione",
                   "Y": "; ".join(v for v in [dataset.get("notes", ""), field.get("notes", ""),
                           f"Tipo de almacenamiento: {native}" if native else ""] if v)}
            rows.append(row)
            missing = {"H": "Dependencia responsable", "I": "Correo de contacto", "L": "Validación topológica",
                       "V": "Autorización para publicar la capa", "W": "Autorización para publicar el campo", "X": "Clasificación de la información"}
            for col, label in {"F": "Cantidad de elementos", "G": "Descripción del conjunto", "J": "Sistema de coordenadas o no aplicabilidad", "P": "Tipo de dato", "Q": "Longitud declarada",
                               "S": "Definición del campo", "T": "Permite valores nulos"}.items():
                if row.get(col) in (None, "", "Seleccione"):
                    missing[col] = label
            for col, label in missing.items():
                pending.append({"sheet": "DiccionarioDatos", "cell": f"{col}{row_number}", "field": field["name"], "requirement": label})
    domain_rows = [{"B": d["name"], "C": d.get("type", "Texto/String"), "D": d.get("default", ""),
                    "E": d.get("description", ""), "F": d["code"], "G": d["label"], "H": d.get("code_description", d["label"])} for d in (domains or [])]
    with ZipFile(BytesIO(template)) as archive:
        changed = {}
        changed['xl/styles.xml'], style_map = _wrapped_styles(archive.read('xl/styles.xml'))
        for sheet, records, column, last, table in [
            ("DiccionarioDatos", rows, "Y", 50, "xl/tables/table1.xml"),
            ("Dominios", domain_rows, "H", 29, "xl/tables/table2.xml")]:
            part = PARTS[sheet]
            changed[part], final = _populate(archive.read(part), records, column, last, style_map)
            changed[table] = _table(archive.read(table), final)
        target = directory / FILENAME
        with ZipFile(target, "w", ZIP_DEFLATED) as out:
            for item in archive.infolist():
                out.writestr(item, changed.get(item.filename, archive.read(item.filename)))
    report = {"format": "FO-GINF-041", "published_version": 2, "source": metadata, "scope": scope,
              "status": "FORMATO_OFICIAL_CON_PENDIENTES", "official_delivery_allowed": False,
              "field_count": len(rows), "domain_value_count": len(domain_rows), "pending": pending,
              "notes": ["No se deducen permisos de publicación ni clasificación a partir de los datos.",
                        "Las hojas auxiliares se conservan como están publicadas, incluidos sus encabezados de versión 1."]}
    report["structure_valid"] = validate_dictionary(target.read_bytes(), expected_fields=len(rows))
    report["workbook_sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    (directory / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def validate_dictionary(content: bytes, expected_fields=None):
    """Reject missing original parts, changed instructions/lists, or broken populated tables."""
    original, _ = source()
    allowed = set(PARTS.values()) | {"xl/tables/table1.xml", "xl/tables/table2.xml", "xl/styles.xml"}
    with ZipFile(BytesIO(original)) as base, ZipFile(BytesIO(content)) as actual:
        if set(base.namelist()) != set(actual.namelist()):
            raise ValueError("El diccionario no conserva las partes de la plantilla oficial.")
        for name in base.namelist():
            if name not in allowed and base.read(name) != actual.read(name):
                raise ValueError(f"Se alteró una parte protegida de FO-GINF-041: {name}")
        if actual.read('xl/styles.xml') != _wrapped_styles(base.read('xl/styles.xml'))[0]:
            raise ValueError('Se alteraron los estilos oficiales del diccionario.')
        for part in PARTS.values():
            before, after = parse(base.read(part)), parse(actual.read(part))
            original_last = 50 if part == PARTS['DiccionarioDatos'] else 29
            column = 'O' if original_last == 50 else 'B'
            used = after.xpath(f'.//s:row[number(@r)>=8][s:c[starts-with(@r,"{column}")]/s:is/s:t]', namespaces=NS)
            final = max([original_last] + [int(row.get('r')) for row in used])
            old_refs = before.xpath('.//xm:sqref', namespaces=NS)
            new_refs = after.xpath('.//xm:sqref', namespaces=NS)
            expected_refs = [re.sub(rf'(:[A-Z]+){original_last}(?=\s|$)', lambda m: m[1]+str(final), n.text or '') for n in old_refs]
            if expected_refs != [n.text for n in new_refs]:
                raise ValueError('Las listas oficiales no cubren todas las filas del diccionario.')
            table_part = 'xl/tables/table1.xml' if original_last == 50 else 'xl/tables/table2.xml'
            expected_ref = f'B7:{"Y" if original_last == 50 else "H"}{final}'
            if parse(actual.read(table_part)).get('ref') != expected_ref:
                raise ValueError('La tabla oficial no cubre todos los campos.')
            for row in range(1, 8):
                a = before.find(f"s:sheetData/s:row[@r='{row}']", NS)
                b = after.find(f"s:sheetData/s:row[@r='{row}']", NS)
                if (a is None) != (b is None) or (a is not None and ET.tostring(a) != ET.tostring(b)):
                    raise ValueError("Los encabezados del diccionario oficial fueron alterados.")
            for tag in ["mergeCells", "cols", "drawing", "pageSetup", "tableParts"]:
                a, b = before.find("s:"+tag, NS), after.find("s:"+tag, NS)
                if (a is None) != (b is None) or (a is not None and ET.tostring(a) != ET.tostring(b)):
                    raise ValueError("El formato oficial del diccionario fue alterado.")
            if len(before.xpath('.//xm:sqref', namespaces=NS)) != len(after.xpath('.//xm:sqref', namespaces=NS)):
                raise ValueError("Faltan las listas desplegables oficiales.")
            for root in (before, after):
                for node in root.xpath('.//xm:sqref', namespaces=NS):
                    node.text = "RANGO"
            a, b = before.find('s:extLst', NS), after.find('s:extLst', NS)
            if (a is None) != (b is None) or (a is not None and ET.tostring(a) != ET.tostring(b)):
                raise ValueError("Se modificaron las opciones o las reglas de las listas oficiales.")
        main = parse(actual.read(PARTS["DiccionarioDatos"]))
        populated = main.xpath('.//s:row[number(@r)>=8]/s:c[starts-with(@r,"O")]/s:is/s:t', namespaces=NS)
        if expected_fields is not None and len(populated) != expected_fields:
            raise ValueError("El diccionario no documenta todos los campos esperados.")
    return True


def from_xlsform(form: Path, directory: Path, title: str, identity: str):
    from openpyxl import load_workbook
    workbook = load_workbook(form, read_only=True, data_only=True)
    def records(sheet):
        if sheet not in workbook.sheetnames:
            return []
        values = list(workbook[sheet].values)
        return [dict(zip(values[0], row)) for row in values[1:]] if values else []
    survey, choices = records("survey"), records("choices")
    workbook.close()
    datasets = {identity: {"name": identity, "alias": title, "geometry": "Tablas", "fields": [],
                           "notes": "Modelo XLSForm previo a publicación; comprobar nombres y tipos en el servicio final.", "description": title}}
    stack, domains = [identity], []
    types = {"text": "Texto/String", "select_one": "Texto/String", "select_multiple": "Texto/String",
             "integer": "Entero largo/Long integer", "decimal": "Doble/Double", "date": "Fecha/Date",
             "dateTime": "Fecha/Date", "start": "Fecha/Date", "end": "Fecha/Date", "today": "Fecha/Date",
             "deviceid": "Texto/String", "username": "Texto/String", "hidden": "Texto/String", "time": "Texto/String"}
    esri = {"esriFieldTypeString": "Texto/String", "esriFieldTypeInteger": "Entero largo/Long integer",
            "esriFieldTypeSmallInteger": "Entero corto/Short integer", "esriFieldTypeDouble": "Doble/Double",
            "esriFieldTypeDate": "Fecha/Date", "esriFieldTypeGUID": "Texto/String"}
    for row in survey:
        kind = str(row.get("type") or "").strip()
        name = str(row.get("name") or "").strip()
        if kind in {"begin repeat", "begin_repeat"}:
            key = stack[-1] + "/" + name
            datasets[key] = {"name": key, "alias": name, "geometry": "Tablas", "fields": [], "description": "Repetición " + name,
                             "notes": "Tabla relacionada; validar relación y campos generados por Survey123 al publicar."}
            stack.append(key)
            continue
        if kind in {"end repeat", "end_repeat"}:
            if len(stack) > 1:
                stack.pop()
            continue
        if not name or kind in {"begin group", "end group", "begin_group", "end_group", "note"} or str(row.get("bind::esri:fieldType") or "").casefold() in {"null", "esrifieldtypenull"}:
            continue
        base_kind = kind.split()[0] if kind else ""
        if base_kind in {"geopoint", "geotrace", "geoshape"}:
            datasets[stack[-1]]["geometry"] = {"geopoint": "Punto", "geotrace": "Línea", "geoshape": "Polígono"}[base_kind]
            datasets[stack[-1]]["crs_choice"] = "WGS84"
            continue
        label = row.get("label") or next((v for k,v in row.items() if str(k).startswith('label::') and v), None)
        field = {"name": name, "alias": label or name, "description": label or "", "length": row.get("bind::esri:fieldLength"),
                 "type": esri.get(row.get("bind::esri:fieldType"), types.get(base_kind, "Seleccione")),
                 "storage": kind, "notes": "Restricciones de captura: " + str(row.get("constraint") or "Sin restricción declarada")}
        # XLSForm required is a UI rule, not a database nullable declaration.
        if base_kind in {"select_one", "select_multiple"} and len(kind.split()) > 1:
            list_name = kind.split()[1]
            field["domain"] = list_name
            if base_kind == "select_multiple":
                field["notes"] += "; selección múltiple: conjunto de códigos, no dominio simple del servicio"
            for choice in choices:
                if choice.get("list_name") == list_name:
                    option = choice.get("label") or next((v for k,v in choice.items() if str(k).startswith('label::') and v), choice.get("name"))
                    domain = {"name": list_name, "code": str(choice.get("name") or ""), "label": str(option or ""), "description": "Opciones declaradas en XLSForm"}
                    if domain not in domains:
                        domains.append(domain)
        datasets[stack[-1]]["fields"].append(field)
    return write_dictionary(directory, list(datasets.values()), domains, "MODELO_XLSFORM_PREVIO_A_PUBLICACION")


def from_delivery(delivery: Path, directory: Path, layers, reports, frames):
    import shapefile
    definitions = {
        "id_enc": "Identificador de la encuesta.", "cod_com": "Código de comuna o corregimiento.",
        "cod_bar": "Código de barrio o vereda.", "coord_x": "Coordenada Este en MAGNA-SIRGAS / Origen Nacional (EPSG:9377), metros.",
        "coord_y": "Coordenada Norte en MAGNA-SIRGAS / Origen Nacional (EPSG:9377), metros.",
        "longitud": "Longitud geográfica WGS84, grados decimales.", "latitud": "Latitud geográfica WGS84, grados decimales.",
        "fecha": "Fecha de captura.", "hr_inicio": "Hora de inicio de la captura.", "hr_fin": "Hora de finalización de la captura.",
        "disposit": "Dispositivo utilizado para la captura.", "cod_manz": "Código de manzana catastral, cuando aplica.",
        "observ": "Observaciones registradas durante la captura.",
    }
    datasets = []
    for layer, report, (_, frame) in zip(layers, reports, frames):
        fields = [{"name": "fid", "storage": "SQLite INTEGER PRIMARY KEY (64 bits)", "length": 8,
                   "nullable": False, "description": "Identificador técnico de fila generado por el GeoPackage; no sustituye id_enc.",
                   "notes": "El catálogo original no incluye una opción específica para enteros de 64 bits; revisar la correspondencia."}]
        for item in report["campos"]:
            fields.append({"name": item["campo_gpkg"], "alias": item["campo_origen"],
                           "storage": item["tipo_almacenamiento"], "nullable": True,
                           "type": "Doble/Double" if item["tipo_almacenamiento"] == "REAL" else "Texto/String",
                           "description": definitions.get(item["campo_origen"], ""),
                           "notes": "Longitud no restringida por el esquema SQLite. Validar definición temática y dominio de origen."})
        datasets.append({"container": "entrega_revision.gpkg", "name": report["capa"], "alias": report["fuente"],
                         "geometry": "Punto", "count": report["registros"], "crs_choice": "Otro",
                         "description": "Capa de puntos normalizada desde " + str(report["fuente"]),
                         "notes": "CRS: EPSG:9377, MAGNA-SIRGAS / Origen Nacional. geom es la columna de geometría POINT. No se han evaluado reglas topológicas.",
                         "fields": fields})
        datasets.append({"container": layer["tabla_xlsx"], "name": "datos_estandar", "alias": report["fuente"],
                         "geometry": "Tablas", "count": len(frame), "description": "Tabla de atributos normalizados de " + str(report["fuente"]),
                         "notes": "Tabla Excel sin esquema de tipos, longitudes ni nulabilidad obligatorio. Coordenadas X/Y en EPSG:9377.",
                         "fields": [{"name": str(c), "storage": "Celda Excel, sin tipo declarado", "description": definitions.get(str(c), "")} for c in frame.columns]})
        shp = layer.get("capa_shp")
        if shp and (delivery / shp).with_suffix('.dbf').is_file():
            with shapefile.Reader(str(delivery / shp), encoding="utf-8") as reader:
                shape_fields = [{"name": name, "length": width, "storage": f"DBF {kind}, decimales {decimals}",
                                 "type": {"C": "Texto/String", "F": "Doble/Double", "D": "Fecha/Date"}.get(kind, "Seleccione"),
                                 "description": definitions.get(name, ""), "notes": "Verificar nulabilidad y definición con el responsable temático."}
                                for name, kind, width, decimals in reader.fields[1:]]
                datasets.append({"container": shp, "name": Path(shp).stem, "geometry": "Punto", "count": len(reader),
                                 "description": "Representación Shapefile de " + str(report["fuente"]),
                                 "notes": "CRS: EPSG:9377. Restricciones de nombres y longitud propias de DBF; consultar originales Excel.", "fields": shape_fields})
    return write_dictionary(directory, datasets, scope="CAPAS_Y_TABLAS_DE_LA_ENTREGA")
