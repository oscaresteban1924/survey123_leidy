"""Explain differences between verified versions."""
import hashlib
from .survey_project import schema

LABELS = {'label':'Texto', 'hint':'Ayuda', 'required':'Obligatoriedad', 'relevant':'Condición de visualización', 'repeat_count':'Número de repeticiones', 'type':'Tipo de pregunta', 'calculation':'Cálculo', 'constraint':'Validación', 'choice_filter':'Filtro de opciones', '_scope':'Ubicación en repeticiones', '_parents':'Ubicación en grupos'}


def compare(before, after, old_assets, new_assets):
    old, new = schema(before), schema(after)
    a = {q['name']: q for q in old['survey']['rows'] if q.get('name')}
    b = {q['name']: q for q in new['survey']['rows'] if q.get('name')}
    changes, tests = [], set()
    for name in dict.fromkeys([*a, *b]):
        if name not in a or name not in b:
            changes.append(dict(subject=name, field='Pregunta', before='Presente' if name in a else 'Ausente', after='Presente' if name in b else 'Ausente'))
            tests.add('Recorrer el formulario completo y comprobar preguntas añadidas o retiradas.')
            continue
        for field in sorted(set(a[name]) | set(b[name])):
            if field in ('_row', 'name') or a[name].get(field, '') == b[name].get(field, ''):
                continue
            changes.append(dict(subject=name, field=LABELS.get(field, field), before=a[name].get(field, ''), after=b[name].get(field, '')))
            tests.add('Comprobar la presentación y comprensión de los textos.')
            if field in ('relevant', 'required', 'constraint', 'choice_filter', 'calculation', 'type', '_scope', '_parents', 'repeat_count'):
                tests.add('Probar respuestas válidas, inválidas, vacías y cada condición de visualización.')
            if field in ('repeat_count', '_scope', '_parents'):
                tests.add('Probar repeticiones vacías, múltiples y anidadas, y exportar sus vínculos.')
    choices_a = {(q.get('list_name', ''), q.get('name', '')): q for q in old.get('choices', {}).get('rows', [])}
    choices_b = {(q.get('list_name', ''), q.get('name', '')): q for q in new.get('choices', {}).get('rows', [])}
    for key in sorted(set(choices_a) | set(choices_b)):
        left, right = choices_a.get(key, {}), choices_b.get(key, {})
        for field in sorted((set(left) | set(right)) - {'_row'}):
            if left.get(field, '') != right.get(field, ''):
                changes.append(dict(subject='choices · ' + ' / '.join(key), field=LABELS.get(field, field), before=left.get(field, ''), after=right.get(field, '')))
                tests.add('Revisar opciones, traducciones y configuración de publicación.')
    # Includes settings, translations and other workbook sheets.
    for sheet in sorted((set(old) | set(new)) - {'survey'}):
        if old.get(sheet) != new.get(sheet):
            changes.append(dict(subject=sheet, field='Contenido de la hoja', before='Versión anterior', after='Contenido modificado'))
            tests.add('Revisar opciones, traducciones y configuración de publicación.')
    if [q.get('name') for q in old['survey']['rows']] != [q.get('name') for q in new['survey']['rows']]:
        changes.append(dict(subject='survey', field='Orden de preguntas y bloques', before='Secuencia anterior', after='Secuencia modificada'))
        tests.add('Revisar el orden de navegación y los saltos entre preguntas.')
    for name in sorted(set(old_assets) | set(new_assets)):
        if old_assets.get(name) != new_assets.get(name):
            changes.append(dict(subject=name, field='Archivo de apoyo', before='Presente' if name in old_assets else 'Ausente', after='Modificado' if name in old_assets and name in new_assets else 'Añadido' if name in new_assets else 'Retirado'))
            tests.add('Comprobar archivos de apoyo, listas externas y funcionamiento sin conexión.')
    tests.add('Registrar una comprobación y revisión propias para esta versión.')
    return dict(changes=changes, recommended_tests=sorted(tests), before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(after).hexdigest())
