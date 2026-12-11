"""Static gates for a future capture, distinct from historical-data repair."""
import math
from openpyxl import load_workbook

from .schema import STANDARD_FIELDS


def _enforces_accuracy(constraint, expected):
    """Recognize the exact generated condition, including a preserved left operand."""
    text = str(constraint or '').strip()
    if text == expected:
        return True
    if not text.startswith('('):
        return False
    depth, quote = 0, None
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return text[index + 1:] == f' and ({expected})'
    return False


def prospective_blockers(path, report, *, accuracy=None, accuracy_block=False):
    issues = []
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        rows = list(workbook['survey'].values)
        headers = list(rows[0])
        records = [dict(zip(headers, row)) for row in rows[1:] if any(row)]
        fields = {r.get('name'): r for r in records}
        if report.territory_lookup_mode == 'OFFICIAL_SPATIAL_QUERY':
            from .district_template import validate_base
            if not accuracy or not math.isfinite(accuracy) or accuracy <= 0 or not accuracy_block:
                return ['Defina una precisión GPS máxima y active su control.']
            return validate_base(fields, accuracy, report.capture_target)
        for spec in STANDARD_FIELDS:
            if spec.required and spec.name not in fields:
                issues.append(f'Falta el campo obligatorio: {spec.alias}.')
        for name in ('id_enc', 'longitud', 'latitud', 'coord_x', 'coord_y', 'fecha', 'hr_inicio'):
            field = fields.get(name, {})
            if field.get('type') != 'calculate' or str(field.get('calculation') or '').strip() in {'', "''", '""'}:
                issues.append(f'{name}: necesita un cálculo automático completo antes de la captura.')
        if fields.get('hr_fin', {}).get('type') != 'end' or fields.get('hr_fin', {}).get('bind::esri:fieldType') != 'esriFieldTypeDate':
            issues.append('hr_fin: necesita el metadato nativo end de fecha y hora.')
        if not report.comuna_question or not report.barrio_questions:
            issues.append('Faltan preguntas de comuna y barrio con opciones oficiales. Utilice el creador de encuestas o complete el formulario original.')
        for name in [report.comuna_question, *report.barrio_questions]:
            if name and str(fields.get(name, {}).get('required') or '').lower() not in {'yes', 'true', 'true()', '1'}:
                issues.append(f'La pregunta territorial {name} debe ser obligatoria cuando se muestra.')
        gps = fields.get(report.geopoint, {})
        if gps.get('readonly') != 'yes' or gps.get('required') != 'yes' or gps.get('default') != 'position':
            issues.append('La ubicación debe ser obligatoria, automática y de solo lectura.')
        if not accuracy or not math.isfinite(accuracy) or accuracy <= 0 or not accuracy_block:
            issues.append('Defina una precisión GPS máxima y active el bloqueo de capturas que no la alcancen.')
        else:
            expected = f"pulldata('@geopoint',.,'horizontalAccuracy') <= {float(accuracy)}"
            if gps.get('body::accuracyThreshold') != accuracy or not _enforces_accuracy(gps.get('constraint'), expected):
                issues.append('El formulario final no contiene el bloqueo de precisión GPS solicitado.')
        device = fields.get('disposit', {})
        if device.get('type') != 'deviceid' and not device.get('calculation'):
            issues.append('Falta el registro automático del dispositivo.')
    finally:
        workbook.close()
    return issues
