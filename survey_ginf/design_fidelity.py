"""Read the finished XLSForm and compare supported design properties, before packaging.

This is a structural contract check, not execution of Survey123 or visual equivalence.
"""
from decimal import Decimal
import hashlib
import csv
import base64
from openpyxl import load_workbook
from .choice_contract import choice_code, list_name
from .question_options import QUESTION_COLUMNS
from .design_structure import structure_events
from .design_extensions import language_columns, translated_values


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
            result = [dict(zip(headers, row)) for row in rows]
            if design.languages and name in {'survey', 'choices'}:
                for row in result:
                    for field in ['label', 'hint', 'guidance_hint', 'required_message', 'constraint_message']:
                        check(field not in row, f'{name}: columna {field} sin idioma en formulario multilingüe')
                        row[field] = row.get(f'{field}::Español (es)', '')
            return result
        rows = records('survey')
        choices = records('choices')
        settings = records('settings')
        by_name = {row.get('name'): row for row in rows if row.get('name')}
        check(bool(settings) and settings[0].get('form_title') == design.title, 'Título de encuesta diferente')
        check(value(settings[0], 'instance_name') == design.instance_name, 'Identificación de respuesta diferente')
        check(by_name.get('design_introduction', {}).get('label') == design.purpose, 'Introducción diferente')
        own = [row for row in rows if str(row.get('name', '')).startswith('q_')]
        check([r.get('name') for r in own] == [q.id for q in design.questions], 'Orden o identificadores de elementos diferentes')
        layout, active = [], ''
        modules = {m.id: m for m in design.modules}
        def expected_type(q):
            if q.kind.endswith('_from_file'): return f'{q.kind} opciones_{q.id}.csv'
            return f'{q.kind} {list_name(q)}' if q.kind in {'select_one', 'select_multiple', 'rank'} else q.kind
        for event, item in structure_events(design):
            layout.append((expected_type(item), item.id) if event == 'question' else (f'{event} {item.kind}', item.id if event == 'begin' else ''))
        # Generated pages are presentation wrappers, not user modules or repeats.
        layout_rows, wrapper_stack, page_stack = [], [], []
        paginated = any(m.page for m in design.modules)
        for row in rows:
            kind = value(row, 'type').replace('_', ' ')
            if kind in {'begin group', 'begin repeat'}:
                generated = kind == 'begin group' and value(row, 'name').startswith('ginf_page_')
                wrapper_stack.append(generated)
                page_stack.append(value(row, 'appearance') == 'field-list')
                if not generated: layout_rows.append(row)
            elif kind in {'end group', 'end repeat'}:
                generated = wrapper_stack.pop() if wrapper_stack else False
                if page_stack: page_stack.pop()
                if not generated: layout_rows.append(row)
            else:
                if paginated:
                    check(any(page_stack), f"{value(row, 'name')}: pregunta fuera de una página")
                layout_rows.append(row)
        start = next((i for i, row in enumerate(layout_rows) if value(row, 'name') in {q.id for q in design.questions} | {m.id for m in design.modules}), len(layout_rows))
        check([(value(row, 'type'), value(row, 'name')) for row in layout_rows[start:]] == layout, 'Estructura de elementos propios diferente o elementos adicionales')
        module_stack, membership, module_order = [], {}, []
        for row in rows:
            kind, name = value(row, 'type').replace('_', ' '), value(row, 'name')
            if kind in {'begin group', 'begin repeat'}:
                if name in modules:
                    check((module_stack[-1] if module_stack else '') == modules[name].parent, f'{name}: módulo contenedor diferente')
                module_stack.append(name)
                if name.startswith('m_'):
                    module_order.append(name)
            elif kind in {'end group', 'end repeat'}:
                check(bool(module_stack), 'Cierre de grupo sin apertura')
                if module_stack:
                    module_stack.pop()
            elif name.startswith('q_'):
                membership[name] = next((key for key in reversed(module_stack) if key.startswith('m_')), '')
        check(not module_stack, 'Grupo sin cierre')
        check(module_order == [item.id for event,item in structure_events(design) if event=='begin'], 'Orden de módulos diferente')
        for module in design.modules:
            row = by_name.get(module.id, {})
            check(value(row, 'label') == module.label and value(row, 'hint') == module.hint, f'{module.id}: título o ayuda del módulo diferente')
            check(value(row, 'repeat_count') == (module.repeat_expression or (module.repeat_count if module.repeat_count is not None else '')), f'{module.id}: cantidad de repeticiones diferente')
            expected_parameters = ' '.join([*(['allowAdds='+str(module.allow_adds).lower()] if module.allow_adds is not None else []), *(['allowUpdates='+str(module.allow_updates).lower()] if module.allow_updates is not None else []), *(['query'] if module.load_existing else [])])
            check(value(row, 'bind::esri:parameters') == expected_parameters, f'{module.id}: edición de registros diferente')
            check(value(row, 'appearance') == ('field-list' if paginated and not module.parent else module.presentation), f'{module.id}: presentación de página diferente')
        check(value(settings[0], 'style') == ('pages' if any(m.page for m in design.modules) else ''), 'Paginación diferente')
        questions = {q.id: q for q in design.questions}
        for q in design.questions:
            row = by_name.get(q.id, {})
            expected_appearance=q.appearance or ('minimal' if q.kind=='select_one' else '')
            if q.module in modules and modules[q.module].presentation == 'table-list': expected_appearance=''
            if q.dynamic_choices:
                source=q.dynamic_choices
                args=[f"'remote_{q.id}?url={source.url}'"]
                if source.filter_question: args.extend(["'matches'",f"'{source.filter_field}'",'${'+source.filter_question+'}'])
                expected_appearance='search('+', '.join(args)+')'
            for key, expected in [('type', expected_type(q)), ('label', q.label), ('hint', q.hint), ('required', q.required_expression or ('yes' if q.required else '')), ('appearance', expected_appearance), ('calculation', q.calculation), ('default', q.default), ('readonly', q.readonly_expression or ('yes' if q.readonly else '')), ('required_message', q.required_message), ('guidance_hint', q.guidance_hint), ('bind::esri:fieldType', q.field_type or ('esriFieldTypeDouble' if q.kind == 'range' else ''))]:
                check(value(row, key) == expected, f'{q.id}: {key} diferente')
            expected_parameters = ' '.join([*([f'max-size={q.attachment_max_mb}'] if q.attachment_max_mb is not None else []), *([f'max-duration={q.audio_max_seconds}'] if q.audio_max_seconds is not None else [])])
            check(value(row, 'bind::esri:parameters') == expected_parameters, f'{q.id}: límites de adjuntos diferentes')
            for field, column in QUESTION_COLUMNS.items():
                check(value(row, column) == getattr(q, field), f'{q.id}: {column} diferente')
            check(value(row, 'parameters') == (f'start={number(q.minimum)} end={number(q.maximum)} step={number(q.range_step)}' if q.kind == 'range' else ''), f'{q.id}: parámetros diferentes')
            check(membership.get(q.id) == q.module, f'{q.id}: módulo diferente')
            check(value(row, 'choice_filter') == (f'parent_code=${{{q.filter_by}}}' if q.filter_by else ''), f'{q.id}: filtro de opciones diferente')
            check(value(row, 'media::image') == q.media_image, f'{q.id}: imagen diferente')
            check(value(row, 'media::audio') == q.media_audio, f'{q.id}: audio diferente')
            check(value(row, 'media::video') == q.media_video, f'{q.id}: vídeo diferente')
            predicates, parent, visited = ([f'({q.relevant})'] if q.relevant else []), q, set()
            while parent.show_if:
                if parent.id in visited or parent.show_if not in questions:
                    predicates.append('INVALID'); break
                visited.add(parent.id)
                predicates.append("${%s} = '%s'" % (parent.show_if, choice_code(questions[parent.show_if], parent.show_value)))
                parent = questions[parent.show_if]
                if parent.relevant: predicates.append(f'({parent.relevant})')
            check(value(row, 'relevant') == ' and '.join(predicates), f'{q.id}: condición diferente')
            bounds = []
            for limit, operator in [(q.minimum, '>='), (q.maximum, '<=')]:
                if limit is not None:
                    bounds.append(f'. {operator} {number(limit)}')
            for low, high, expression in [(q.min_length, (q.max_length or 255) if q.kind == 'text' else None, 'string-length(.)'), (q.min_selections, q.max_selections, 'count-selected(.)')]:
                if low is not None: bounds.append(f'{expression} >= {low}')
                if high is not None: bounds.append(f'{expression} <= {high}')
            if q.constraint: bounds.append(f'({q.constraint})')
            check(value(row, 'constraint') == ' and '.join(bounds), f'{q.id}: restricciones diferentes')
            fallback = 'Revise la longitud del texto.' if q.kind == 'text' else 'Revise la cantidad de opciones seleccionadas.' if q.kind == 'select_multiple' else 'Revise el valor: está fuera del rango permitido.'
            check(value(row, 'constraint_message') == ((q.constraint_message or fallback) if bounds else ''), f'{q.id}: mensaje de validación diferente')
            if q.kind == 'text':
                check(value(row, 'bind::esri:fieldLength') == max(255, (q.max_length or 254)+1), f'{q.id}: longitud de almacenamiento diferente')
            if q.kind in {'select_multiple', 'select_multiple_from_file', 'rank'}:
                expected_length=max(255, sum(len(choice_code(q,i)) for i in range(1, len(q.choices)+1)) + len(q.choices))
                check(value(row, 'bind::esri:fieldLength') == expected_length, f'{q.id}: longitud de almacenamiento de opciones diferente')
            if q.kind.endswith('_from_file'):
                external = path.parent / 'media' / f'opciones_{q.id}.csv'
                try:
                    with external.open(encoding='utf-8', newline='') as stream:
                        actual = list(csv.DictReader(stream))
                    expected=[]
                    for i,label in enumerate(q.choices,1):
                        item={'name':choice_code(q,i),'label':label.strip()}
                        if q.filter_by: item['parent_code']=choice_code(questions[q.filter_by],q.choice_parents[i-1])
                        for code,language in language_columns(design):
                            options=translated_values(q,code).get('choices',[])
                            item[f'label::{language}']=(options[i-1] if options else '') or label.strip()
                        expected.append(item)
                    check(actual == expected, f'{q.id}: lista externa diferente')
                except (OSError, UnicodeError, csv.Error):
                    check(False, f'{q.id}: lista externa ausente o ilegible')
            elif q.dynamic_choices:
                own_choices=[r for r in choices if r.get('list_name')==list_name(q)]
                check([(value(r,'name'),value(r,'label')) for r in own_choices]==[(q.dynamic_choices.value_field,q.dynamic_choices.label_field)],f'{q.id}: campos de lista remota diferentes')
                for code,language in language_columns(design):
                    check([value(r,f'label::{language}') for r in own_choices]==[q.dynamic_choices.label_field],f'{q.id}: etiqueta remota traducida incorrectamente')
            elif q.kind in {'select_one', 'select_multiple', 'rank'}:
                actual = [(r.get('name'), r.get('label')) for r in choices if r.get('list_name') == list_name(q)]
                check(actual == [(choice_code(q,i), label.strip()) for i, label in enumerate(q.choices, 1)], f'{q.id}: códigos, etiquetas u orden de opciones diferentes')
                own_choices=[r for r in choices if r.get('list_name')==list_name(q)]
                check([value(r,'parent_code') for r in own_choices] == [choice_code(questions[q.filter_by],p) if q.filter_by else '' for p in (q.choice_parents if q.filter_by else [0]*len(q.choices))], f'{q.id}: relaciones de opciones diferentes')
                for code,language in language_columns(design):
                    options=translated_values(q,code).get('choices',[])
                    check([value(r,f'label::{language}') for r in own_choices] == [(options[i] if options else '') or label.strip() for i,label in enumerate(q.choices)], f'{q.id}: traducción de opciones diferente')
        languages=language_columns(design)
        if languages:
            check(value(settings[0], 'default_language') == dict(languages)[design.default_language], 'Idioma inicial diferente')
            items={item.id:item for item in [*design.questions,*design.modules]}
            for row in rows:
                item=items.get(value(row,'name'))
                for code,language in languages:
                    for field in ['label','hint','guidance_hint','required_message','constraint_message']:
                        translated=translated_values(item,code).get(field) if item else ''
                        check(value(row,f'{field}::{language}') == (translated or value(row,field)), f'{value(row,"name")}: traducción {field} {code} diferente')
        for resource in design.resources:
            target=path.parent/('scripts' if resource.name.endswith('.js') else 'media')/resource.name
            check(target.is_file() and target.read_bytes()==base64.b64decode(resource.content,validate=True), f'Recurso ausente o modificado: {resource.name}')
        return {'ok': not differences, 'differences': differences, 'questions_checked': len(design.questions), 'modules_checked': len(design.modules),
                'workbook_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'scope': 'Estructura y propiedades del XLSForm; no certifica apariencia ni ejecución en Survey123.'}
    finally:
        workbook.close()
