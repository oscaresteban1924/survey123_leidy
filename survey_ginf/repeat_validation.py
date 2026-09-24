"""Relational checks for repeat exports; never execute XLSForm expressions."""
import re
from collections import Counter, defaultdict
from .survey_project import schema
from .version_validation import response_table, relevant


def repeat_definitions(book):
    return [q for q in schema(book)['survey']['rows'] if q.get('type', '').replace('_', ' ').strip() == 'begin repeat']


def identifier(value):
    value = value.strip()
    if re.fullmatch(r'\{?[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}\}?', value):
        return value.strip('{}').lower()
    return value


def validate_relations(book, root_data, root_filename, relations, files):
    definitions = repeat_definitions(book)
    questions = {q.get('name'): q for q in schema(book)['survey']['rows'] if q.get('name')}
    if not definitions:
        raise ValueError('Esta versión no contiene repeticiones.')
    if len({r['repeat'] for r in relations}) != len(relations) or {r['repeat'] for r in relations} != {q['name'] for q in definitions}:
        raise ValueError('Incluya exactamente una tabla por cada repetición de esta versión.')
    root_headers, root_rows = response_table(root_data, root_filename)
    tables = {'': (root_headers, root_rows)}
    context = {'': {i: row for i, row in root_rows}}
    findings, pending, counts, total = [], set(), [], 0

    def issue(table, row, field, message):
        nonlocal total
        total += 1
        if len(findings) < 500:
            findings.append(dict(table=table, row=row, field=field, message=message))

    mapping = {r['repeat']: r for r in relations}
    for q in definitions:
        name = q['name']; config = mapping[name]
        parent = q['_scope'][-1] if q['_scope'] else ''
        parent_headers, parent_rows = tables[parent]
        if config['filename'] not in files:
            raise ValueError('Falta el archivo de la repetición ' + name)
        headers, rows = response_table(files[config['filename']], config['filename'], allow_empty=True)
        if config['parent_key'] not in parent_headers or any(config[k] not in headers for k in ('id_field', 'parent_field')):
            raise ValueError('Revise las columnas de identificación y vínculo de ' + name)
        if config['id_field'] == config['parent_field']:
            raise ValueError('El identificador propio y el vínculo al registro principal deben ser columnas diferentes.')
        tables[name] = (headers, rows); context[name] = {}
        parents = defaultdict(list)
        for i, row in parent_rows:
            value = identifier(row[config['parent_key']])
            parents[value].append((i, row))
            if not value:
                issue(parent or 'Principal', i, config['parent_key'], 'El identificador del registro principal está vacío.')
        for value, entries in parents.items():
            if value and len(entries) > 1:
                for i, _ in entries:
                    issue(parent or 'Principal', i, config['parent_key'], 'Identificador duplicado; el vínculo no es inequívoco.')
        own = Counter(identifier(row[config['id_field']]) for _, row in rows)
        linked = Counter()
        for i, row in rows:
            value = identifier(row[config['id_field']]); parent_id = identifier(row[config['parent_field']])
            if not value or own[value] > 1:
                issue(name, i, config['id_field'], 'Identificador vacío o duplicado en esta repetición.')
            matches = parents.get(parent_id, []) if parent_id else []
            if len(matches) != 1:
                issue(name, i, config['parent_field'], 'Registro sin vínculo válido: principal ausente o ambiguo.')
                continue
            pi, parent_row = matches[0]
            linked[pi] += 1
            if pi in context[parent]:
                context[name][i] = context[parent][pi] | row
        for i, row in parent_rows:
            values = context[parent].get(i)
            if values is None:
                pending.add('No se pudo evaluar el número esperado de ' + name + ' por vínculos anteriores inválidos.')
                continue
            visibility = [relevant(questions[n].get('relevant', ''), values) for n in q['_parents'] + [name]]
            visible = False if False in visibility else None if None in visibility else True
            expression = q.get('repeat_count', '').strip()
            match = re.fullmatch(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}', expression)
            count = values.get(match[1], '') if match else expression
            expected = 0 if visible is False else int(count) if visible is True and re.fullmatch(r'\d+', count or '') else None
            if expected is not None and expected != linked[i]:
                issue(parent or 'Principal', i, name, f'Se esperan {expected} registros relacionados y se encontraron {linked[i]}.')
            elif visible is None or expression and expected is None:
                pending.add('Revisar manualmente la condición o el número esperado de ' + name + '.')
        counts.append(dict(repeat=name, rows=len(rows), linked=sum(linked.values())))
    pending.add('La revisión comprueba vínculos y cantidades; las respuestas y expresiones dentro de cada repetición requieren prueba funcional en Survey123.')
    return dict(errors=total, findings=findings, truncated=total > len(findings), counts=counts, pending=sorted(pending))
