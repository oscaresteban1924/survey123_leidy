"""Optional question controls and their explicit XLSForm column contract."""
import re

QUESTION_COLUMNS = {
    'input_mask': 'body::esri:inputMask',
    'accepted_files': 'body::accept',
    'visible_expression': 'body::esri:visible',
    'warning_expression': 'bind::esri:warning',
    'warning_message': 'bind::esri:warning_message',
    'field_alias': 'bind::esri:fieldAlias',
}
EXPRESSION_FIELDS = ('required_expression', 'readonly_expression', 'visible_expression', 'warning_expression')
DEFAULTS = {**{key: '' for key in QUESTION_COLUMNS}, 'required_expression': '', 'readonly_expression': '', 'attachment_max_mb': None, 'audio_max_seconds': None}


def option_issues(q, target):
    issues = []
    if q.attachment_max_mb is not None:
        compatible = (q.kind == 'audio' and target in {'FIELD', 'MOBILE'}) or (q.kind in {'image', 'file'} and target == 'WEB')
        if not compatible: issues.append('el límite de tamaño requiere audio en aplicación, o imagen/archivo en navegador')
    if q.audio_max_seconds is not None and q.kind != 'audio':
        issues.append('la duración máxima solo aplica a grabaciones de audio')
    if q.input_mask and q.kind != 'text':
        issues.append('el formato de entrada solo se configura en preguntas de texto')
    if q.accepted_files:
        if q.kind != 'file':
            issues.append('los formatos admitidos solo se configuran en preguntas de archivo')
        if not re.fullmatch(r'\.[A-Za-z0-9]+(?:\s*,\s*\.[A-Za-z0-9]+)*', q.accepted_files):
            issues.append('indique extensiones separadas por coma, por ejemplo .pdf,.docx')
    if bool(q.warning_expression) != bool(q.warning_message):
        issues.append('la advertencia necesita una condición y un mensaje')
    if q.warning_expression or q.warning_message:
        if q.kind != 'geopoint':
            issues.append('la advertencia de ubicación solo funciona en Punto en el mapa; para otros datos use una nota con condición de visibilidad o una restricción que impida respuestas inválidas')
        elif target == 'WEB':
            issues.append('las advertencias de ubicación no funcionan en navegador; seleccione captura en aplicación o retire la advertencia')
    if q.readonly_expression and q.readonly:
        issues.append('elija solo lectura permanente o condicional, no ambas')
    if q.required_expression and q.kind in {'note', 'calculate', 'hidden', 'username', 'email', 'start', 'end', 'deviceid'}:
        issues.append('los campos informativos o automáticos no admiten obligación condicional')
    return issues


def attachment_parameters(q):
    values = []
    if q.attachment_max_mb is not None: values.append(f'max-size={q.attachment_max_mb}')
    if q.audio_max_seconds is not None: values.append(f'max-duration={q.audio_max_seconds}')
    return ' '.join(values)


def repeat_parameters(module):
    values = []
    if module.allow_adds is not None: values.append('allowAdds=' + str(module.allow_adds).lower())
    if module.allow_updates is not None: values.append('allowUpdates=' + str(module.allow_updates).lower())
    if module.load_existing: values.append('query')
    return ' '.join(values)
