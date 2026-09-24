"""Inspect complex XLSForms and change text without rewriting workbook structures."""
import hashlib
import html
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter
from .survey_project import rule_changes


def inspect(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        if len(members) > 2000 or len({m.filename for m in members}) != len(members) or sum(m.file_size for m in members) > 30 * 1024 * 1024:
            raise ValueError('El libro excede los límites o contiene archivos duplicados.')
        if any('vbaProject' in m.filename or '_xmlsignatures' in m.filename for m in members):
            raise ValueError('No se admiten libros con macros o firmas digitales.')
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        if 'survey' not in wb:
            raise ValueError('Falta la hoja survey de XLSForm.')
        cells, features = [], {'groups': 0, 'repeats': 0, 'calculations': 0, 'external_lists': 0}
        for sheet in wb:
            if (sheet.max_row or 0) > 5000 or (sheet.max_column or 0) > 100:
                raise ValueError('El libro admite hasta 5000 filas y 100 columnas por hoja.')
            rows = sheet.iter_rows()
            headers = [str(c.value or '') for c in next(rows, [])]
            for index, row in enumerate(rows, start=2):
                if index > 5000 or len(row) > 100:
                    raise ValueError('La hoja supera el tamaño admitido.')
                values = {h: c.value for h, c in zip(headers, row)}
                kind = str(values.get('type') or '').replace(' ', '_')
                if sheet.title == 'survey':
                    features['groups'] += kind.startswith('begin_group')
                    features['repeats'] += kind.startswith('begin_repeat')
                    features['calculations'] += bool(values.get('calculation'))
                    features['external_lists'] += '_from_file' in kind or kind.startswith('select_one_external')
                for header, cell in zip(headers, row):
                    if sheet.title in ('survey', 'choices') and header.split('::')[0] in ('label', 'hint') and cell.value is not None and cell.data_type != 'f':
                        cells.append({'sheet': sheet.title, 'cell': cell.coordinate, 'field': header,
                                      'name': str(values.get('name') or ''), 'value': str(cell.value)})
        return {'sha256': hashlib.sha256(data).hexdigest(), 'features': features, 'cells': cells,
                'pending': ['Pruebe las condiciones, cálculos y repeticiones en Survey123 Connect.',
                            'Conserve y copie la carpeta media y los scripts originales; este archivo no los incluye.',
                            'Revise requisitos territoriales, precisión y autorización antes de usar la copia.']}
    finally:
        wb.close()


def adapt(data, changes, rules=None):
    report = inspect(data)
    allowed = {(c['sheet'], c['cell']): c for c in report['cells']}
    additions, _ = rule_changes(data, rules or [])
    for change in additions:
        allowed[(change['sheet'], change['cell'])] = {'value': change['before']}
    changes = changes + [{k: v for k, v in c.items() if k != 'before'} for c in additions]
    seen, diffs = set(), []
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        rels = {r.attrib['Id']: r.attrib['Target'] for r in ET.fromstring(source.read('xl/_rels/workbook.xml.rels'))}
        paths = {}
        for sheet in ET.fromstring(source.read('xl/workbook.xml')).findall('m:sheets/m:sheet', ns):
            target = rels[sheet.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']]
            paths[sheet.attrib['name']] = target.lstrip('/') if target.startswith('/') else 'xl/' + target
        replacements = {}
        for change in changes:
            key = (change['sheet'], change['cell'])
            if key not in allowed or key in seen or len(change['value']) > 2000 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', change['value']):
                raise ValueError('Solo puede modificar textos existentes, sin duplicar celdas ni caracteres de control.')
            seen.add(key)
            old = allowed[key]['value']
            if old == change['value']:
                continue
            path = paths[change['sheet']]
            xml = replacements.get(path, source.read(path).decode('utf-8'))
            pattern = re.compile(r'<(?P<prefix>\w+:)?c\b(?P<attrs>[^>]*\br="' + re.escape(change['cell']) + r'"[^>]*?)(?:/>|>.*?</(?:\w+:)?c>)', re.S)
            def replace(match):
                prefix = match['prefix'] or ''
                attrs = re.sub(r'\s+t="[^"]*"', '', match['attrs'])
                return f'<{prefix}c{attrs} t="inlineStr"><{prefix}is><{prefix}t xml:space="preserve">{html.escape(change["value"])}</{prefix}t></{prefix}is></{prefix}c>'
            xml, count = pattern.subn(replace, xml)
            if count == 0 and any(c['cell'] == change['cell'] for c in additions):
                row_number = re.search(r'\d+$', change['cell'])[0]
                row_pattern = re.compile(r'(<(?P<prefix>\w+:)?row\b[^>]*\br="' + row_number + r'"[^>]*>)(.*?)(</(?:\w+:)?row>)', re.S)
                def insert(match):
                    prefix = match['prefix'] or ''
                    cell = f'<{prefix}c r="{change["cell"]}" t="inlineStr"><{prefix}is><{prefix}t xml:space="preserve">{html.escape(change["value"])}</{prefix}t></{prefix}is></{prefix}c>'
                    body = match[3]
                    column = column_index_from_string(re.match(r'[A-Z]+', change['cell'])[0])
                    offset = len(body)
                    for item in re.finditer(r'<(?:\w+:)?c\b[^>]*\br="([A-Z]+)\d+"', body):
                        if column_index_from_string(item[1]) > column:
                            offset = item.start(); break
                    return re.sub(r'\s+spans="[^"]*"', '', match[1]) + body[:offset] + cell + body[offset:] + match[4]
                xml, count = row_pattern.subn(insert, xml)
            if count != 1:
                raise ValueError('La estructura XML de esta celda requiere adaptación técnica; no se creó una copia.')
            coordinates = re.findall(r'<(?:\w+:)?c\b[^>]*\br="([A-Z]+)(\d+)"', xml)
            if coordinates:
                last = get_column_letter(max(column_index_from_string(c) for c, r in coordinates)) + str(max(int(r) for c, r in coordinates))
                xml = re.sub(r'(<(?:\w+:)?dimension\b[^>]*\bref=")[^"]+("[^>]*/>)', lambda m: m[1] + 'A1:' + last + m[2], xml)
            ET.fromstring(xml)
            replacements[path] = xml
            diffs.append({**change, 'before': old})
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as result:
            for member in source.infolist():
                result.writestr(member, replacements[member.filename].encode() if member.filename in replacements else source.read(member.filename))
    return output.getvalue(), {'source_sha256': report['sha256'], 'changes': diffs, 'features': report['features'], 'pending': report['pending']}
