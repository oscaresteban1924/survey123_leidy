"""Read the finished XLSForm and compare supported design properties, before packaging.

This is a structural contract check, not execution of Survey123 or visual equivalence.
"""
from decimal import Decimal
import hashlib
from openpyxl import load_workbook


def verify_design_export(design, path):
    differences = []
    def check(ok, message):
        if not ok:
            differences.append(message)
    def value(row, key):
        return row.get(key) if row.get(key) is not None else ''
    def number(n):
        result = format(Decimal(str(n)), 'f')
        return result.rstrip('0').rstrip('.') if '.' in result else result
    workbook = load_workbook(path, data_only=False)
    try:
        def records(name):
            sheet = workbook[name]
            rows = sheet.iter_rows(values_only=True)
            headers = next(rows)
            return [dict(zip(headers, row)) for row in rows]
        rows = records('survey')
        choices = records('choices')
        settings = records('settings')
        by_name = {row.get('name'): row for row in rows if row.get('name')}
        check(bool(settings) and settings[0].get('form_title') == design.title, 'Título de encuesta diferente')
        check(by_name.get('design_introduction', {}).get('label') == design.purpose, 'Introducción diferente')
        own = [row for row in rows if str(row.get('name', '')).startswith('q_')]
        check([r.get('name') for r in own] == [q.id for q in design.questions], 'Orden o identificadores de elementos diferentes')
        layout, active = [], ''
        for q in design.questions:
            if q.module != active:
                if active: layout.append(('end group', ''))
                active = q.module
                if active: layout.append(('begin group', active))
            layout.append((f'{q.kind} opciones_{q.id}' if q.kind.startswith('select_') else q.kind, q.id))
        if active: layout.append(('end group', ''))
        start = next((i for i, row in enumerate(rows) if value(row, 'name') in {q.id for q in design.questions} | {m.id for m in design.modules}), len(rows))
        check([(value(row, 'type'), value(row, 'name')) for row in rows[start:]] == layout, 'Estructura de elementos propios diferente o elementos adicionales')
        module_stack, membership, module_order = [], {}, []
        for row in rows:
            kind, name = value(row, 'type').replace('_', ' '), value(row, 'name')
            if kind == 'begin group':
                module_stack.append(name)
                if name.startswith('m_'):
                    module_order.append(name)
            elif kind == 'end group':
                check(bool(module_stack), 'Cierre de grupo sin apertura')
                if module_stack:
                    module_stack.pop()
            elif name.startswith('q_'):
                membership[name] = next((key for key in reversed(module_stack) if key.startswith('m_')), '')
        check(not module_stack, 'Grupo sin cierre')
        check(module_order == [m.id for m in design.modules], 'Orden de módulos diferente')
        for module in design.modules:
            row = by_name.get(module.id, {})
            check(value(row, 'label') == module.label and value(row, 'hint') == module.hint, f'{module.id}: título o ayuda del módulo diferente')
        questions = {q.id: q for q in design.questions}
        for q in design.questions:
            row = by_name.get(q.id, {})
            expected_type = f'{q.kind} opciones_{q.id}' if q.kind.startswith('select_') else q.kind
            for key, expected in [('type', expected_type), ('label', q.label), ('hint', q.hint), ('required', 'yes' if q.required else ''), ('appearance', 'minimal' if q.kind == 'select_one' else q.appearance)]:
                check(value(row, key) == expected, f'{q.id}: {key} diferente')
            check(membership.get(q.id) == q.module, f'{q.id}: módulo diferente')
            predicates, parent, visited = [], q, set()
            while parent.show_if:
                if parent.id in visited or parent.show_if not in questions:
                    predicates.append('INVALID'); break
                visited.add(parent.id)
                predicates.append("${%s} = 'o%s'" % (parent.show_if, parent.show_value))
                parent = questions[parent.show_if]
            check(value(row, 'relevant') == ' and '.join(predicates), f'{q.id}: condición diferente')
            bounds = []
            for limit, operator in [(q.minimum, '>='), (q.maximum, '<=')]:
                if limit is not None:
                    bounds.append(f'. {operator} {number(limit)}')
            for low, high, expression in [(q.min_length, (q.max_length or 255) if q.kind == 'text' else None, 'string-length(.)'), (q.min_selections, q.max_selections, 'count-selected(.)')]:
                if low is not None: bounds.append(f'{expression} >= {low}')
                if high is not None: bounds.append(f'{expression} <= {high}')
            check(value(row, 'constraint') == ' and '.join(bounds), f'{q.id}: restricciones diferentes')
            fallback = 'Revise la longitud del texto.' if q.kind == 'text' else 'Revise la cantidad de opciones seleccionadas.' if q.kind == 'select_multiple' else 'Revise el valor: está fuera del rango permitido.'
            check(value(row, 'constraint_message') == ((q.constraint_message or fallback) if bounds else ''), f'{q.id}: mensaje de validación diferente')
            if q.kind == 'text':
                check(value(row, 'bind::esri:fieldLength') == max(255, (q.max_length or 254)+1), f'{q.id}: longitud de almacenamiento diferente')
            if q.kind.startswith('select_'):
                actual = [(r.get('name'), r.get('label')) for r in choices if r.get('list_name') == f'opciones_{q.id}']
                check(actual == [(f'o{i}', label.strip()) for i, label in enumerate(q.choices, 1)], f'{q.id}: códigos, etiquetas u orden de opciones diferentes')
        return {'ok': not differences, 'differences': differences, 'questions_checked': len(design.questions), 'modules_checked': len(design.modules),
                'workbook_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'scope': 'Estructura y propiedades del XLSForm; no certifica apariencia ni ejecución en Survey123.'}
    finally:
        workbook.close()
