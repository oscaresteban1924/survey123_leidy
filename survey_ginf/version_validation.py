"""Conservative checks against an exact XLSForm; unsupported expressions stay pending."""
import csv
import io
import math
import re
from datetime import date
from openpyxl import load_workbook
from pyproj import Transformer
from .survey_project import schema, safe_archive
from .territory import TerritoryResolver


def response_table(data, filename, allow_empty=False, preserve_values=False):
    if filename.lower().endswith('.csv'):
        text = data.decode('utf-8-sig')
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        rows = csv.reader(io.StringIO(text), dialect)
        workbook = None
    elif filename.lower().endswith('.xlsx'):
        with safe_archive(data, 30 * 1024 * 1024):
            pass
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
        if len(workbook.sheetnames) != 1:
            workbook.close()
            raise ValueError('Exporte una tabla por archivo. Las tablas de repeticiones necesitan revisión separada.')
        rows = workbook.active.iter_rows(values_only=True)
    else:
        raise ValueError('Adjunte respuestas CSV UTF-8 o XLSX de una sola hoja.')
    try:
        headers = [str(v).strip() if v is not None else '' for v in next(rows, [])]
        if not headers or len(headers) > 1000 or any(not h for h in headers) or len(set(headers)) != len(headers):
            raise ValueError('Las columnas deben tener nombres únicos y no vacíos, hasta 1000 columnas.')
        records = []
        for index, row in enumerate(rows, start=2):
            if index > 10001:
                raise ValueError('Revise hasta 10000 respuestas por archivo.')
            if not any(v is not None and str(v).strip() for v in row):
                continue
            if len(row) != len(headers):
                raise ValueError(f'La fila {index} no tiene el mismo número de columnas que el encabezado.')
            records.append((index, {h: (str(v) if preserve_values else str(v).strip()) if v is not None else '' for h, v in zip(headers, row)}))
        if not records and not allow_empty:
            raise ValueError('El archivo no contiene respuestas.')
        return headers, records
    finally:
        if workbook:
            workbook.close()


def comparison(left, operator, right):
    return {'=': lambda: left == right, '!=': lambda: left != right,
            '>': lambda: left > right, '<': lambda: left < right,
            '>=': lambda: left >= right, '<=': lambda: left <= right}[operator]()


def relevant(expression, record):
    if not expression:
        return True
    results = []
    for term in re.split(r'\s+and\s+', expression):
        match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}\s*(=|!=|>=|<=|>|<)\s*(?:'([^']*)'|(-?\d+(?:\.\d+)?))", term.strip())
        if not match or match[1] not in record:
            results.append(None); continue
        left = record[match[1]]
        right = match[3]
        if match[4] is not None:
            try:
                left, right = float(left), float(match[4])
                if not math.isfinite(left):
                    raise ValueError()
            except ValueError:
                results.append(None); continue
        results.append(comparison(left, match[2], right))
    return False if False in results else None if None in results else True


def validate_responses(book, data, filename, assets=None):
    tables = schema(book)
    questions = tables['survey']['rows']
    by_name = {q.get('name'): q for q in questions if q.get('name')}
    headers, rows = response_table(data, filename)
    if len(rows) * len(questions) > 1000000:
        raise ValueError('Divida las respuestas en archivos más pequeños para este formulario.')
    external_cache = {}
    findings, pending, counts = [], set(), {'errors': 0}

    def issue(row, field, message):
        counts['errors'] += 1
        if len(findings) < 500:
            findings.append({'row': row, 'field': field, 'message': message})

    catalog = TerritoryResolver()
    comunas = {c['code'] for c in catalog.comunas}
    barrios = {b['code']: b['comuna_code'] for b in catalog.barrios}
    transformer = Transformer.from_crs('EPSG:4326', 'EPSG:9377', always_xy=True)
    ids = set()
    choices = tables.get('choices', {}).get('rows', [])
    for q in questions:
        kind = q.get('type', '').replace('_', ' ')
        name = q.get('name', '')
        if q['_scope']:
            pending.add('Repeticiones: revisar sus tablas relacionadas, cardinalidad y vínculo con la respuesta principal.')
            continue
        if kind in ('begin group', 'end group', 'begin repeat', 'end repeat', 'note'):
            continue
        if name not in headers:
            if kind == 'geopoint':
                pending.add('La geometría no está en una columna geopoint; revise la geometría exportada y la precisión de captura.')
            else:
                issue(1, name, 'Falta esta columna de la versión seleccionada. Exporte las respuestas con nombres de campo originales.')
            continue
        if kind in ('geopoint', 'geotrace', 'geoshape', 'image', 'audio', 'file', 'video', 'barcode'):
            pending.add('Verifique geometría, archivo o captura especializada: ' + name)
        if q.get('calculation'):
            pending.add('Verifique el cálculo de ' + name + ' en Survey123; no se ejecutan fórmulas arbitrarias.')
        for row_number, record in rows:
            active = [relevant(q.get('relevant', ''), record)]
            active.extend(relevant(by_name[parent].get('relevant', ''), record) for parent in q['_parents'])
            if False in active:
                continue
            if None in active:
                pending.add('Condición no evaluable automáticamente: ' + name)
                continue
            value = record[name]
            required = q.get('required', '').lower()
            if required not in ('', 'yes', 'no', 'true', 'false'):
                pending.add('Obligatoriedad condicional: ' + name)
            if required in ('yes', 'true') and not value:
                issue(row_number, name, 'Complete esta respuesta obligatoria y visible.')
            if not value:
                continue
            numeric = None
            if kind in ('integer', 'decimal'):
                try:
                    numeric = float(value)
                    if not math.isfinite(numeric) or kind == 'integer' and numeric != int(numeric):
                        raise ValueError()
                except ValueError:
                    issue(row_number, name, 'Use un número válido' + (' entero.' if kind == 'integer' else '.'))
            parts = q.get('type', '').split()
            if parts and parts[0] in ('select_one', 'select_multiple') and len(parts) >= 2:
                options = {c.get('name') for c in choices if c.get('list_name') == parts[1]}
                selected = value.split() if parts[0] == 'select_multiple' else [value]
                if not options or any(v not in options for v in selected):
                    issue(row_number, name, 'La respuesta no corresponde a los códigos de opción de esta versión.')
            elif parts and parts[0] in ('select_one_from_file', 'select_multiple_from_file') and len(parts) >= 2:
                content = (assets or {}).get('media/' + parts[1])
                if content:
                    try:
                        if parts[1] not in external_cache:
                            external_headers, external_rows = response_table(content, parts[1])
                            external_cache[parts[1]] = {r['name'] for _, r in external_rows} if 'name' in external_headers else set()
                        options = external_cache[parts[1]]
                        selected = value.split() if parts[0] == 'select_multiple_from_file' else [value]
                        if not options:
                            pending.add('Lista externa sin códigos verificables: ' + name)
                        elif any(v not in options for v in selected):
                            issue(row_number, name, 'Código ausente de la lista externa de esta versión.')
                    except (ValueError, csv.Error, UnicodeError):
                        pending.add('No se pudo validar la lista externa: ' + name)
                else:
                    pending.add('Lista externa ausente: ' + name)
            if q.get('choice_filter'):
                pending.add('Revise el filtro de opciones: ' + name)
            if kind == 'date':
                try:
                    date.fromisoformat(value[:10])
                except ValueError:
                    issue(row_number, name, 'La fecha no es válida en formato ISO (AAAA-MM-DD).')
            constraint = q.get('constraint', '')
            if constraint:
                terms = re.split(r'\s+and\s+', constraint)
                matches = [re.fullmatch(r'\.\s*(>=|<=|>|<|=|!=)\s*(-?\d+(?:\.\d+)?)', t.strip()) for t in terms]
                if numeric is not None and all(matches):
                    if not all(comparison(numeric, m[1], float(m[2])) for m in matches):
                        issue(row_number, name, 'El valor incumple el rango o restricción numérica de esta versión.')
                else:
                    pending.add('Restricción que requiere prueba en Survey123: ' + name)
    for row_number, record in rows:
        if 'id_enc' in headers:
            if not record['id_enc'] or record['id_enc'] in ids:
                issue(row_number, 'id_enc', 'El identificador debe estar completo y no repetirse.')
            ids.add(record['id_enc'])
        if {'cod_com', 'cod_bar'} <= set(headers):
            if record['cod_com'] not in comunas or record['cod_bar'] not in barrios or barrios.get(record['cod_bar']) != record['cod_com']:
                issue(row_number, 'cod_com/cod_bar', 'Revise los códigos oficiales y la relación entre comuna y barrio.')
        if {'longitud', 'latitud', 'coord_x', 'coord_y'} <= set(headers):
            try:
                lon, lat, x, y = (float(record[k]) for k in ('longitud', 'latitud', 'coord_x', 'coord_y'))
                if not all(math.isfinite(v) for v in (lon, lat, x, y)) or not -180 <= lon <= 180 or not -90 <= lat <= 90:
                    raise ValueError()
                expected_x, expected_y = transformer.transform(lon, lat)
                if not math.isfinite(expected_x) or math.hypot(x - expected_x, y - expected_y) > 1:
                    issue(row_number, 'coord_x/coord_y', 'X/Y difieren más de 1 m de la proyección EPSG:9377 de longitud/latitud. Revise el sistema y las columnas.')
            except ValueError:
                issue(row_number, 'coordenadas', 'Hay coordenadas vacías, fuera de rango o no numéricas.')
    return {'rows': len(rows), 'errors': counts['errors'], 'findings': findings, 'truncated': counts['errors'] > len(findings),
            'pending': sorted(pending), 'status': 'CORREGIR' if counts['errors'] else 'REVISION_MANUAL' if pending else 'SIN_ERRORES_DETECTADOS',
            'scope': 'Validación estática contra esta versión. No acredita procedencia del archivo, captura real, precisión GPS ni cumplimiento institucional. Coherencia X/Y: tolerancia numérica de 1 m.'}
