"""Bounded project archives and guided rule changes. Scripts are never executed."""
import hashlib
import io
import re
import zipfile
from pathlib import PurePosixPath
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def safe_archive(data, maximum=60 * 1024 * 1024):
    archive = zipfile.ZipFile(io.BytesIO(data))
    members = archive.infolist()
    names = [m.filename for m in members]
    if len(members) > 3000 or sum(m.file_size for m in members) > maximum or len({n.casefold() for n in names}) != len(names):
        archive.close()
        raise ValueError('El ZIP supera los límites o contiene nombres duplicados.')
    for member in members:
        name = member.filename
        segments = name.rstrip('/').split('/')
        if any(not part or part in ('.', '..') or part.endswith((' ', '.')) or re.fullmatch(r'(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', part, re.I) for part in segments):
            archive.close()
            raise ValueError('El ZIP contiene nombres de archivo ambiguos o reservados.')
        if (any(char in name for char in '\\:<>"|?*') or name.startswith('/') or '..' in PurePosixPath(name).parts
                or any(ord(c) < 32 for c in name) or (member.external_attr >> 16) & 0o170000 == 0o120000):
            archive.close()
            raise ValueError('El ZIP contiene rutas no admitidas o enlaces simbólicos.')
    return archive


def unpack_project(data):
    with safe_archive(data) as archive:
        if '[Content_Types].xml' in archive.namelist():
            return data, {}, 'encuesta.xlsx'
        generated = {'original.xlsx', 'adaptado.xlsx', 'cambios.json', 'LEEME.txt'} <= set(archive.namelist())
        books = [n for n in archive.namelist() if n.lower().endswith('.xlsx') and not PurePosixPath(n).name.startswith('~$')]
        from .official_dictionary import FILENAME, validate_dictionary
        for name in list(books):
            if PurePosixPath(name).name == FILENAME and 'EXPEDIENTE_DISTRITAL' in PurePosixPath(name).parts:
                validate_dictionary(archive.read(name))
                books.remove(name)
        if generated and set(books) == {'original.xlsx', 'adaptado.xlsx'}:
            books = ['adaptado.xlsx']
        if len(books) != 1:
            raise ValueError('El proyecto debe incluir exactamente un XLSForm .xlsx. Retire copias antiguas del ZIP.')
        book = books[0]
        root = str(PurePosixPath(book).parent)
        prefix = '' if root == '.' else root + '/'
        assets = {}
        for member in archive.infolist():
            if member.is_dir() or member.filename == book or generated and member.filename in {'original.xlsx', 'cambios.json', 'LEEME.txt'}:
                continue
            if prefix and not member.filename.startswith(prefix):
                raise ValueError('Todos los archivos deben estar dentro de la carpeta del formulario.')
            relative = member.filename[len(prefix):]
            if relative.casefold() in {'original.xlsx', 'adaptado.xlsx', 'cambios.json', 'leeme.txt'}:
                raise ValueError('Retire archivos de una exportación anterior antes de importar el proyecto.')
            assets[relative] = archive.read(member)
        return archive.read(book), assets, PurePosixPath(book).name


def schema(data):
    with safe_archive(data, 30 * 1024 * 1024):
        pass
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        if 'survey' not in workbook:
            raise ValueError('Falta la hoja survey.')
        tables = {}
        for sheet in workbook:
            if (sheet.max_row or 0) > 5000 or (sheet.max_column or 0) > 100:
                raise ValueError('El libro supera 5000 filas o 100 columnas.')
            iterator = sheet.iter_rows(values_only=True)
            headers = [str(value or '').strip() for value in next(iterator, [])]
            if {'_row', '_scope', '_parents'} & set(headers):
                raise ValueError('El libro usa encabezados reservados por el editor.')
            if len([h for h in headers if h]) != len(set(h for h in headers if h)):
                raise ValueError('Hay encabezados duplicados.')
            records = []
            for index, values in enumerate(iterator, start=2):
                if index > 5000 or len(values) > 100:
                    raise ValueError('El libro supera los límites de lectura.')
                if any(v is not None for v in values):
                    records.append({'_row': index, **{h: str(v).strip() if v is not None else '' for h, v in zip(headers, values) if h}})
            tables[sheet.title] = {'headers': headers, 'rows': records}
        rows = tables['survey']['rows']
        stack, names = [], set()
        for row in rows:
            kind = row.get('type', '').replace('_', ' ')
            row['_scope'] = [r['name'] for r in stack if r['kind'] == 'begin repeat']
            row['_parents'] = [r['name'] for r in stack]
            if kind in ('end group', 'end repeat'):
                if not stack or stack[-1]['kind'].replace('begin', 'end') != kind:
                    raise ValueError('Los cierres de grupos y repeticiones no coinciden.')
                stack.pop()
                continue
            name = row.get('name', '')
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) or name in names:
                raise ValueError('Las preguntas y grupos necesitan nombres válidos y únicos.')
            names.add(name)
            if kind in ('begin group', 'begin repeat'):
                stack.append({'name': name, 'kind': kind})
        if stack:
            raise ValueError('Hay grupos o repeticiones sin cerrar.')
        return tables
    finally:
        workbook.close()


def dependencies(data, assets):
    tables = schema(data)
    required, unresolved = set(), []
    for table in tables.values():
        for row in table['rows']:
            kind = row.get('type', '').split()
            if kind and kind[0] in ('select_one_from_file', 'select_multiple_from_file') and len(kind) >= 2:
                required.add('media/' + kind[1])
            for field, value in row.items():
                if field.startswith('media::') and value:
                    if '${' in value or value.startswith(('http:', 'https:')):
                        unresolved.append('Referencia multimedia dinámica o remota: ' + value)
                    else:
                        required.add('media/' + value)
                if isinstance(value, str):
                    for reference in re.findall(r"pulldata\(\s*['\"]([^'\"]+)['\"]", value):
                        if not reference.startswith('@'):
                            required.add('media/' + reference + '.csv')
                    for script in re.findall(r"pulldata\(\s*['\"]@javascript['\"]\s*,\s*['\"]([^'\"]+)['\"]", value):
                        required.add('scripts/' + script)
                    if 'jr:choice-name' not in value and ('instance(' in value or 'search(' in value):
                        unresolved.append('Referencia dinámica: ' + row.get('name', field))
    if any(name.startswith('scripts/') for name in assets):
        unresolved.append('Revise las dependencias y el funcionamiento de los scripts en Survey123; no se ejecutan ni se analizan todas sus referencias dinámicas.')
    return {'required': sorted(required), 'missing': sorted(required - assets.keys()),
            'unresolved': sorted(set(unresolved)),
            'files': [{'name': name, 'sha256': hashlib.sha256(content).hexdigest()} for name, content in sorted(assets.items())]}


def rule_changes(data, rules):
    tables = schema(data)
    headers = list(tables['survey']['headers'])
    rows = tables['survey']['rows']
    by_name = {r.get('name'): r for r in rows if r.get('name')}
    changes, seen = [], set()

    def assign(row, field, value):
        if field not in headers:
            headers.append(field)
            if len(headers) > 100:
                raise ValueError('No se pueden agregar más columnas al libro.')
            changes.append({'sheet': 'survey', 'cell': get_column_letter(len(headers)) + '1', 'value': field, 'before': ''})
        cell = get_column_letter(headers.index(field) + 1) + str(row['_row'])
        changes.append({'sheet': 'survey', 'cell': cell, 'value': value, 'before': row.get(field, '')})

    for rule in rules:
        name = rule['name']
        if name not in by_name or name in seen:
            raise ValueError('La pregunta de la regla no existe o está repetida.')
        seen.add(name)
        target = by_name[name]
        mode = rule.get('mode', 'keep')
        if mode != 'keep':
            relevant = ''
            if mode != 'always':
                parent = by_name.get(rule.get('parent'))
                if not parent or parent['_row'] >= target['_row'] or parent['_scope'] != target['_scope'][:len(parent['_scope'])]:
                    raise ValueError('La condición debe usar una pregunta anterior del mismo ámbito o de un ámbito superior.')
                kind = parent.get('type', '').split()[0]
                if kind not in ('text', 'integer', 'decimal', 'select_one'):
                    raise ValueError('Seleccione una pregunta de texto, numérica o de selección única.')
                value = rule.get('value', '')
                if mode == 'answered':
                    relevant = f"${{{parent['name']}}} != ''"
                elif mode == 'equals':
                    if not value or "'" in value or any(ord(c) < 32 for c in value):
                        raise ValueError('Indique un valor sin comillas simples ni caracteres de control.')
                    if kind == 'select_one':
                        list_name = parent['type'].split()[1]
                        if value not in {c.get('name') for c in tables.get('choices', {}).get('rows', []) if c.get('list_name') == list_name}:
                            raise ValueError('Seleccione un código de opción válido.')
                    relevant = f"${{{parent['name']}}} = '{value}'"
                elif mode in ('greater', 'less'):
                    if kind not in ('integer', 'decimal') or not re.fullmatch(r'-?\d+(?:\.\d+)?', value):
                        raise ValueError('La comparación necesita una pregunta numérica y un número válido.')
                    relevant = f"${{{parent['name']}}} {'>' if mode == 'greater' else '<'} {value}"
                else:
                    raise ValueError('Condición no admitida.')
            assign(target, 'relevant', relevant)
        if rule.get('required') is not None:
            if target.get('type', '').replace('_', ' ') in ('begin group', 'begin repeat', 'calculate', 'note'):
                raise ValueError('La obligatoriedad solo se configura en preguntas de respuesta.')
            assign(target, 'required', 'yes' if rule['required'] else 'no')
        if rule.get('repeat_count') is not None:
            if target.get('type', '').replace('_', ' ') != 'begin repeat' or not 1 <= rule['repeat_count'] <= 100:
                raise ValueError('El número de repeticiones debe estar entre 1 y 100 en un bloque repetido.')
            assign(target, 'repeat_count', str(rule['repeat_count']))
    return changes, tables
