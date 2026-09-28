"""Conservative XLSForm import: reject semantics the guided editor cannot retain."""
import io
import re
import zipfile

from openpyxl import load_workbook

from .survey_builder import Question, SurveyDesign


def import_xlsform(data: bytes) -> SurveyDesign:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if len(archive.infolist()) > 2000 or sum(i.file_size for i in archive.infolist()) > 30 * 1024 * 1024:
            raise ValueError('El libro supera el tamaño admitido para importación.')
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        if 'survey' not in wb.sheetnames:
            raise ValueError('El archivo no contiene la hoja survey de XLSForm.')

        def rows(sheet):
            if sheet not in wb:
                return []
            iterator = wb[sheet].iter_rows(values_only=True)
            headers = list(next(iterator, ()))
            if len(headers) > 100 or len([h for h in headers if h]) != len(set(h for h in headers if h)):
                raise ValueError('El libro contiene encabezados duplicados o demasiadas columnas.')
            records = []
            for values in iterator:
                if len(records) >= 2000:
                    raise ValueError('El libro contiene demasiadas filas.')
                if any(v is not None for v in values):
                    if any(v is not None and not h for h, v in zip(headers, values)):
                        raise ValueError('Hay valores en columnas sin encabezado.')
                    records.append({str(h): str(v).strip() for h, v in zip(headers, values) if h and v is not None})
            return records

        choices = rows('choices')
        for row in choices:
            if set(row) - {'list_name', 'name', 'label'}:
                raise ValueError('Las listas contienen filtros o traducciones que requieren adaptación técnica.')
        source = rows('survey')
        if len(source) > 100:
            raise ValueError('El editor admite hasta 100 preguntas propias.')
        names = [row.get('name', '') for row in source]
        if any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name) for name in names) or len(set(names)) != len(names):
            raise ValueError('Los nombres de pregunta deben ser válidos y únicos.')
        mapping = {name: f'q_import_{i+1}' for i, name in enumerate(names)}
        questions = []
        for index, row in enumerate(source):
            unsupported = set(row) - {'type', 'name', 'label', 'hint', 'required', 'relevant'}
            if unsupported:
                raise ValueError(f"Pregunta {index+1}: no se pueden conservar estas propiedades en el editor: {', '.join(sorted(unsupported))}. No se importó el formulario.")
            parts = row.get('type', '').split()
            kind = parts[0] if parts else ''
            if kind not in {'text', 'integer', 'decimal', 'date', 'image', 'select_one', 'select_multiple'}:
                raise ValueError(f'Pregunta {index+1}: el tipo {kind} requiere adaptación técnica. No se simplificó el formulario.')
            if row.get('required', '').lower() not in ('', 'yes', 'no', 'true', 'false'):
                raise ValueError(f'Pregunta {index+1}: la obligatoriedad condicional requiere adaptación técnica.')
            selected = []
            if kind.startswith('select_'):
                if len(parts) != 2:
                    raise ValueError('La lista de opciones no está definida correctamente.')
                selected = [c for c in choices if c.get('list_name') == parts[1]]
                codes = [c.get('name', '') for c in selected]
                if not codes or any(not code for code in codes) or len(codes) != len(set(codes)):
                    raise ValueError('La lista contiene códigos vacíos, duplicados o inexistentes.')
            elif len(parts) != 1:
                raise ValueError('El tipo de pregunta contiene parámetros no admitidos.')
            q = Question(id=mapping[row['name']], label=row.get('label', ''), hint=row.get('hint', ''), kind=kind,
                         required=row.get('required', '').lower() in ('yes', 'true'), choices=[c.get('label', '') for c in selected], choice_codes=[c['name'] for c in selected])
            if row.get('relevant'):
                condition = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}\s*=\s*'([^']+)'", row['relevant'])
                if not condition or condition[1] not in names[:index]:
                    raise ValueError(f'Pregunta {index+1}: condición no compatible; no se importó el formulario.')
                parent_index = names.index(condition[1])
                parent = source[parent_index]
                parent_type = parent.get('type', '').split()
                if len(parent_type) != 2 or parent_type[0] != 'select_one':
                    raise ValueError('La condición debe referirse a una pregunta anterior de selección única.')
                parent_codes = [c.get('name') for c in choices if c.get('list_name') == parent_type[1]]
                if condition[2] not in parent_codes:
                    raise ValueError('La condición usa una opción inexistente.')
                q.show_if, q.show_value = mapping[condition[1]], parent_codes.index(condition[2]) + 1
            questions.append(q)
        settings = rows('settings')
        if len(settings) > 1 or any(set(row) - {'form_title'} for row in settings):
            raise ValueError('La configuración del formulario contiene propiedades que requieren adaptación técnica.')
        if any(name not in {'survey', 'choices', 'settings'} for name in wb.sheetnames):
            raise ValueError('El libro contiene hojas adicionales que requieren revisión técnica.')
        return SurveyDesign(title=settings[0].get('form_title', '') if settings else '', questions=questions)
    finally:
        wb.close()
