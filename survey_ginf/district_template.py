"""Shared native XLSForm base, promoted from the October 2026 field-tested template.

Capture timestamps remain dates; historical exports format them separately.
Territorial absence is not treated as an empty/error HTTP response.
"""
from copy import deepcopy, copy
import io
import json
from pathlib import Path
import re

from openpyxl import load_workbook
from openpyxl.styles import PatternFill

RESOURCES = Path(__file__).parent / 'resources'
PINK = PatternFill('solid', fgColor='FCE4EC')


def base_rows(accuracy=5, capture_target='FIELD'):
    rows = json.loads((RESOURCES / 'connect_base.json').read_text(encoding='utf-8'))
    rows = [r for r in rows if r.get('type') not in {'begin group', 'end group', 'note'}]
    for r in rows:
        if r['name'] == 'gps':
            r['name'] = 'ubicacion_gps'
            r['constraint_message'] = 'Revise la conexión y la ubicación. El GPS exige la precisión configurada; puede colocar el pin y solicitar revisión. En zona rural la manzana puede no aplicar.'
        for key, value in list(r.items()):
            if isinstance(value, str):
                r[key] = value.replace('${gps}', '${ubicacion_gps}')
        if r['name'] == 'max_acc':
            r['calculation'] = str(float(accuracy))
        if r['name'] == 'base_ver':
            r['calculation'] = "'7.28.0'"
        if r['name'] == 'id_enc' and capture_target != 'FIELD':
            r['calculation'] = 'uuid()'
            r['bind::esri:parameters'] = 'calculationMode=whenEmpty'
        if r['name'] == 'disposit' and capture_target in {'WEB', 'HYBRID'}:
            r.update(type='calculate', calculation="pulldata('@property','userAgent')",
                     **{'bind::esri:fieldType': 'esriFieldTypeString', 'bind::esri:fieldLength': 1000})
        if r['name'] in {'latitud', 'longitud'}:
            r['calculation'] = "if(string-length(${ubicacion_gps})>0," + r['calculation'] + ",'')"
        if r['name'] == 'estado':
            r['calculation'] = r['calculation'].replace('5 metros', f'{accuracy:g} metros')
    if capture_target in {'WEB', 'HYBRID'}:
        rows = [r for r in rows if r['name'] not in {'dev_model', 'dev_os'}]
    return rows


def projection_rows(geopoint):
    rows = [r for r in base_rows() if r['name'].startswith('tm_') or r['name'] in {'coord_x', 'coord_y'}]
    for row in rows:
        row['calculation'] = row['calculation'].replace('${ubicacion_gps}', '${' + geopoint + '}')
    return rows


def create_base(path, title, identity, accuracy, target, purpose=''):
    wb = load_workbook(RESOURCES / 'connect_official.xlsx')
    ws = wb['survey']
    headers = [c.value for c in ws[1]]
    original_styles = {ws.cell(i, headers.index('name') + 1).value:
                       [copy(c._style) for c in ws[i]] for i in range(2, ws.max_row + 1)}
    ws.delete_rows(2, ws.max_row)
    ws.append([{'type': 'note', 'name': 'design_introduction', 'label': purpose}.get(h, '') for h in headers])
    for values in base_rows(accuracy, target):
        ws.append([values.get(h, '') for h in headers])
        styles = original_styles.get('gps' if values['name'] == 'ubicacion_gps' else values['name'])
        if styles:
            for cell, style in zip(ws[ws.max_row], styles): cell._style = copy(style)
    settings = {c.value: c.column for c in wb['settings'][1]}
    for key, value in {'form_title': title, 'form_id': identity, 'version': '72800', 'instance_name': ''}.items():
        wb['settings'].cell(2, settings[key], value)
    wb.save(path)
    wb.close()


def validate_base(fields, accuracy, target):
    """Validate the actual chain, not just a marker field or the gate's existence."""
    issues = []
    for expected in base_rows(accuracy, target):
        actual = fields.get(expected['name'], {})
        for key in ('type', 'calculation', 'constraint', 'required', 'readonly', 'bind::esri:fieldType'):
            if str(actual.get(key) or '') != str(expected.get(key) or ''):
                issues.append(f"Base distrital alterada: {expected['name']} ({key}).")
    return issues


def complete_missing(data):
    """Append only missing fields, preserving original questions and marking additions.

    Existing canonical fields are not silently repaired or certified. Report them for
    review. A sole root geopoint is required: a repeat point is not a survey location.
    """
    wb = load_workbook(io.BytesIO(data))
    ws = wb['survey']
    headers = [c.value for c in ws[1]]
    original = [dict(zip(headers, row)) for row in ws.iter_rows(min_row=2, values_only=True)]
    existing = {r.get('name'): r for r in original if r.get('name')}
    points, depth = [], 0
    for row in original:
        kind = str(row.get('type') or '').strip()
        if kind == 'begin repeat': depth += 1
        if kind == 'geopoint' and depth == 0 and row.get('bind::esri:fieldType') != 'null': points.append(row['name'])
        if kind == 'end repeat': depth -= 1
    if len(points) != 1:
        wb.close()
        raise ValueError('Para completar automáticamente los campos se necesita un único mapa de punto fuera de las repeticiones. Revise las geometrías del original.')
    source = {r['name']: r for r in base_rows(capture_target='HYBRID')}
    required = ['id_enc', 'cod_com', 'cod_bar', 'latitud', 'longitud', 'coord_x', 'coord_y',
                'fecha', 'hr_inicio', 'hr_fin', 'disposit', 'cod_manz', 'observ']
    selected = set()
    mapping = {'ubicacion_gps': points[0]}
    def take(name):
        if name in mapping: return
        if name in existing:
            mapping[name] = name
            return
        if 'd_' + name in existing:
            mapping[name] = 'd_' + name
            return
        mapping[name] = 'd_' + name
        selected.add(name)
        for value in source[name].values():
            for dependency in re.findall(r'\$\{([^}]+)\}', str(value)):
                take(dependency)
    for name in required: take(name)
    if 'cod_manz' in selected: take('man_estado')
    rows = []
    for name, definition in source.items():
        if name not in selected: continue
        row = deepcopy(definition)
        if row['type'] in {'text', 'decimal'} and name != 'observ': row['type'] = 'calculate'
        row.pop('hint', None)
        row['name'] = mapping[name]
        for key, value in list(row.items()):
            if isinstance(value, str): row[key] = re.sub(r'\$\{([^}]+)\}', lambda m: '${' + mapping[m[1]] + '}', value)
        if 'constraint_message::default' in headers:
            row['constraint_message::default'] = row.pop('constraint_message', '')
        rows.append(row)
    # Native metadata are reused as dependencies when already present.
    for kind, canonical in [('start', 'inicio_dt')]:
        found = next((r['name'] for r in original if r.get('type') == kind), None)
        if found and canonical in selected:
            rows = [r for r in rows if r['name'] != mapping[canonical]]
            for r in rows:
                if r.get('calculation'): r['calculation'] = r['calculation'].replace('${' + mapping[canonical] + '}', '${' + found + '}')
    for row in rows:
        for h in row:
            if h not in headers:
                headers.append(h); ws.cell(1, len(headers), h)
        ws.append([row.get(h, '') for h in headers])
        for cell in ws[ws.max_row]:
            cell.fill = deepcopy(PINK)
            if isinstance(cell.value, str): cell.data_type = 's'
    stream = io.BytesIO()
    wb.save(stream); wb.close()
    return stream.getvalue(), {'added_fields': [r['name'] for r in rows],
        'existing_fields_for_review': [mapping[n] for n in required if n not in selected],
        'pending': ['Los campos existentes se conservan y requieren revisión; no se certifican por su nombre.',
                    'El mapa define el territorio geográfico, que puede diferir del territorio de participación.',
                    'Internet es necesario para las capas oficiales; pruebe consultas, envío y reapertura en Survey123.',
                    'Las observaciones son visibles y opcionales. Las adiciones aparecen en rosado en Excel.']}
