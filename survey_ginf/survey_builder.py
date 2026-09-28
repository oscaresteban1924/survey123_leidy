"""Guided, prospective survey design. Exports are pilots, never certifications."""
from __future__ import annotations

import hashlib
import csv
import base64
from decimal import Decimal
import html
import json
import re
import uuid
import zipfile
from pathlib import Path
from typing import Literal

from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .choice_contract import choice_code, list_name, choice_issues
from .question_options import QUESTION_COLUMNS, EXPRESSION_FIELDS, DEFAULTS as OPTION_DEFAULTS, option_issues, attachment_parameters, repeat_parameters
from .territory import TerritoryResolver
from .requirement_trace import annotate
from .xlsform import patch_xlsform
from .connect_controls import CHOICE_KINDS, HIDDEN_KINDS, GEOMETRY_KINDS, appearance_issues, type_name, appearance, expression_issues, reference_cycles, storage_length
from .design_structure import module_path, repeat_scope, structure_events
from .design_extensions import Language, LanguageCode, Translation, Resource, DynamicChoices, extension_issues, language_columns, translated_values

STANDARD_URL = 'https://www.medellin.gov.co/es/wp-content/uploads/2022/08/Estandares-Basicos-de-Informacion-Geografica-v4.pdf'


class Question(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: str = Field(pattern=r'^q_[a-z0-9_]{1,28}$')
    label: str = Field(default='', max_length=250)
    kind: Literal['text', 'integer', 'decimal', 'select_one', 'select_multiple', 'date', 'time', 'dateTime', 'image', 'note', 'audio', 'file', 'barcode', 'range', 'rank', 'geopoint', 'geotrace', 'geoshape', 'calculate', 'hidden', 'username', 'email', 'start', 'end', 'deviceid', 'select_one_from_file', 'select_multiple_from_file'] = 'text'
    hint: str = Field(default='', max_length=500)
    required: bool = True
    choices: list[str] = Field(default_factory=list, max_length=100)
    choice_codes: list[str] = Field(default_factory=list, max_length=100)
    choice_list: str = Field(default='', pattern=r'^(|[a-z][a-z0-9_]{0,39})$')
    minimum: float | None = Field(default=None, allow_inf_nan=False)
    maximum: float | None = Field(default=None, allow_inf_nan=False)
    min_length: int | None = Field(default=None, ge=0, le=4000)
    max_length: int | None = Field(default=None, ge=1, le=4000)
    min_selections: int | None = Field(default=None, ge=0, le=100)
    max_selections: int | None = Field(default=None, ge=1, le=100)
    constraint_message: str = Field(default='', max_length=500)
    show_if: str = ''
    show_value: int | None = Field(default=None, ge=1, le=100)
    module: str = Field(default='', pattern=r'^(|m_[a-z0-9_]{1,28})$')
    appearance: str = Field(default='', max_length=100)
    calculation: str = Field(default='', max_length=2000)
    relevant: str = Field(default='', max_length=2000)
    constraint: str = Field(default='', max_length=2000)
    default: str = Field(default='', max_length=2000)
    readonly: bool = False
    required_expression: str = Field(default='', max_length=2000)
    readonly_expression: str = Field(default='', max_length=2000)
    visible_expression: str = Field(default='', max_length=2000)
    warning_expression: str = Field(default='', max_length=2000)
    warning_message: str = Field(default='', max_length=500)
    input_mask: str = Field(default='', max_length=100)
    accepted_files: str = Field(default='', max_length=250)
    field_alias: str = Field(default='', max_length=250)
    attachment_max_mb: int | None = Field(default=None, ge=1, le=100)
    audio_max_seconds: int | None = Field(default=None, ge=1, le=86400)
    required_message: str = Field(default='', max_length=500)
    guidance_hint: str = Field(default='', max_length=1000)
    range_step: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    field_type: Literal['', 'null', 'esriFieldTypeString', 'esriFieldTypeInteger', 'esriFieldTypeDouble', 'esriFieldTypeDate'] = ''
    filter_by: str = Field(default='', pattern=r'^(|q_[a-z0-9_]{1,28})$')
    choice_parents: list[int] = Field(default_factory=list, max_length=100)
    translations: dict[LanguageCode, Translation] = Field(default_factory=dict, max_length=8)
    media_image: str = Field(default='', max_length=85)
    media_audio: str = Field(default='', max_length=85)
    media_video: str = Field(default='', max_length=85)
    dynamic_choices: DynamicChoices | None = None


class SurveyModule(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: str = Field(pattern=r'^m_[a-z0-9_]{1,28}$')
    label: str = Field(default='', max_length=120)
    hint: str = Field(default='', max_length=500)
    kind: Literal['group', 'repeat'] = 'group'
    allow_adds: bool | None = None
    allow_updates: bool | None = None
    load_existing: bool = False
    presentation: Literal['', 'compact', 'minimal', 'minimal compact', 'table-list'] = ''
    repeat_count: int | None = Field(default=None, ge=1, le=1000)
    parent: str = Field(default='', pattern=r'^(|m_[a-z0-9_]{1,28})$')
    repeat_expression: str = Field(default='', max_length=2000)
    page: bool = False
    translations: dict[LanguageCode, Translation] = Field(default_factory=dict, max_length=8)


class SurveyDesign(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(default='', max_length=120)
    instance_name: str = Field(default='', max_length=2000)
    purpose: str = Field(default='', max_length=1500)
    author: str = Field(default='', max_length=120)
    capture_target: Literal['MOBILE', 'WEB', 'HYBRID', 'FIELD'] = 'MOBILE'
    audience: Literal['organization', 'public'] = 'organization'
    accuracy: float | None = Field(default=None, gt=0, le=1000, allow_inf_nan=False)
    accuracy_reason: str = Field(default='', max_length=1000)
    manzana: bool = False
    manzana_reason: str = Field(default='', max_length=500)
    questions: list[Question] = Field(default_factory=list, max_length=100)
    modules: list[SurveyModule] = Field(default_factory=list, max_length=20)
    languages: list[Language] = Field(default_factory=list, max_length=8)
    default_language: LanguageCode = 'es'
    resources: list[Resource] = Field(default_factory=list, max_length=12)

    @model_validator(mode='after')
    def safe_text(self):
        if re.search(r'\\u00(?:0[0-8bcef]|1[0-9a-f])', self.model_dump_json(), re.I):
            raise ValueError('El diseño contiene caracteres de control no admitidos. Vuelva a escribir el texto afectado.')
        return self



def compatible_design_hashes(design: SurveyDesign) -> set[str]:
    """Match pre-limit pilots only when no new constraint has been configured."""
    hashes = {hashlib.sha256(design.model_dump_json().encode()).hexdigest()}
    legacy = design.model_dump()
    if design.instance_name or any(m.presentation or m.allow_adds is not None or m.allow_updates is not None or m.load_existing for m in design.modules): return hashes
    legacy.pop('instance_name')
    for m in legacy['modules']:
        for key in ('presentation', 'allow_adds', 'allow_updates', 'load_existing'): m.pop(key)
    if any(any(getattr(q, key) != default for key, default in OPTION_DEFAULTS.items()) for q in design.questions):
        return hashes
    if any(q.choice_codes or q.choice_list for q in design.questions): return hashes
    for q in legacy['questions']:
        q.pop('choice_codes'); q.pop('choice_list')
        for key in OPTION_DEFAULTS: q.pop(key)
    hashes.add(hashlib.sha256(json.dumps(legacy, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
    if design.languages or design.resources or design.default_language != 'es' or any(q.filter_by or q.choice_parents or q.translations or q.media_image or q.media_audio or q.media_video or q.dynamic_choices for q in design.questions) or any(m.parent or m.repeat_expression or m.page or m.translations for m in design.modules):
        return hashes
    for key in ['languages', 'default_language', 'resources']: legacy.pop(key)
    for q in legacy['questions']:
        for key in ['filter_by', 'choice_parents', 'translations', 'media_image', 'media_audio', 'media_video', 'dynamic_choices']: q.pop(key)
    for m in legacy['modules']:
        for key in ['parent', 'repeat_expression', 'page', 'translations']: m.pop(key)
    hashes.add(hashlib.sha256(json.dumps(legacy, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
    advanced = {'calculation': '', 'relevant': '', 'constraint': '', 'default': '', 'readonly': False, 'required_message': '', 'guidance_hint': '', 'range_step': 1.0, 'field_type': ''}
    if any(any(getattr(q, key) != default for key, default in advanced.items()) for q in design.questions) or any(m.kind != 'group' or m.repeat_count is not None for m in design.modules):
        return hashes
    for q in legacy['questions']:
        for key in advanced: q.pop(key)
    for module in legacy['modules']:
        module.pop('kind'); module.pop('repeat_count')
    hashes.add(hashlib.sha256(json.dumps(legacy, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
    if design.modules or any(q.module or q.appearance for q in design.questions):
        return hashes
    legacy.pop('modules')
    for question in legacy['questions']:
        question.pop('module'); question.pop('appearance')
    hashes.add(hashlib.sha256(json.dumps(legacy, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
    fields = {'min_length', 'max_length', 'min_selections', 'max_selections', 'constraint_message'}
    if all(all(getattr(q, field) in (None, '') for field in fields) for q in design.questions):
        for question in legacy['questions']:
            for field in fields:
                question.pop(field)
        hashes.add(hashlib.sha256(json.dumps(legacy, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
    return hashes


def question_relevance(question, questions):
    by_id = {q.id: q for q in questions}
    terms, seen = ([f'({question.relevant})'] if question.relevant else []), set()
    while question.show_if:
        if question.id in seen or question.show_if not in by_id:
            raise ValueError('La condición contiene un ciclo o una pregunta inexistente.')
        seen.add(question.id)
        terms.append(f"${{{question.show_if}}} = '{choice_code(by_id[question.show_if], question.show_value)}'")
        question = by_id[question.show_if]
        if question.relevant: terms.append(f'({question.relevant})')
    return ' and '.join(terms)


def assess(design: SurveyDesign, territory: TerritoryResolver | None = None) -> dict:
    territory = territory or TerritoryResolver()
    checks = []

    def check(code, title, passed, action, step):
        checks.append(dict(code=code, title=title, status='PASS' if passed else 'BLOCK', action=action, step=step))

    literal_texts = [design.purpose, *(m.label for m in design.modules), *(m.hint for m in design.modules), *(text for q in design.questions for text in [q.label, q.hint, q.constraint_message, q.required_message, q.guidance_hint, *q.choices])]
    check('LITERAL_TEXT', 'Textos sin instrucciones de presentación no admitidas', not any(re.search(r'<[A-Za-z/!]|\$\{', text) for text in literal_texts), 'Utilice texto plano. Las etiquetas HTML y referencias ${...} no se representan en esta vista previa.', 2)
    check('PROJECT', 'Objetivo y responsable identificados', bool(design.title and design.purpose and design.author),
          'Complete el nombre, el objetivo y la persona responsable.', 0)
    check('ACCURACY', 'Precisión definida para este proyecto', bool(design.accuracy and design.accuracy_reason),
          'Indique la precisión máxima y explique por qué es adecuada. No existe un valor universal para todos los proyectos.', 1)
    check('PRIVATE', 'Cálculo X/Y compatible con el acceso', design.audience == 'organization',
          'Este generador calcula X/Y con JavaScript, no disponible en encuestas públicas. Seleccione acceso organizacional; el diseño público se puede guardar, pero no exportar con este perfil.', 1)
    check('MANZANA', 'Aplicabilidad de manzana documentada', bool(design.manzana or design.manzana_reason),
          'Incluya manzana catastral o explique por qué no aplica al proyecto.', 1)
    validation = territory.catalog_validation()
    check('CATALOG', 'Catálogo territorial íntegro y relacionado', bool(validation['ok']) and all(any(b['comuna_code'] == c['code'] for b in territory.barrios) for c in territory.comunas),
          'El catálogo debe contener relaciones completas entre barrios y comunas. Solicite revisión técnica si aparece este bloqueo.', 1)
    ids = [q.id for q in design.questions]
    check('QUESTIONS', 'Preguntas del proyecto', bool(ids) and len(ids) == len(set(ids)),
          'Agregue al menos una pregunta; los identificadores no pueden repetirse.', 2)
    module_ids = [m.id for m in design.modules]
    structure_error = ''
    try:
        events = structure_events(design)
        if [item.id for kind, item in events if kind == 'question'] != ids or any(not m.label or not any(q.module == m.id for q in design.questions) and not any(child.parent == m.id for child in design.modules) for m in design.modules):
            structure_error = 'Nombre cada módulo y ordene sus preguntas antes de los módulos que contiene. Los módulos vacíos requieren un elemento o un módulo hijo.'
    except ValueError as error: structure_error = str(error)
    check('MODULES', 'Módulos definidos y ordenados', not structure_error, structure_error, 2)
    additions = extension_issues(design)
    check('EXTENSIONS', 'Idiomas y recursos coherentes', not additions, '; '.join(additions), 2)
    preceding = {}
    cycles = reference_cycles(design.questions)
    names = set(ids) | set(module_ids)
    repeated = {m.id for m in design.modules if m.kind == 'repeat'}
    geometry_scopes = {''}  # The institutional root layer already has ubicacion_gps.
    repeat_issues = []
    for m in design.modules:
        if (m.allow_adds is not None or m.allow_updates is not None or m.load_existing) and (m.kind != 'repeat' or design.capture_target != 'FIELD'): repeat_issues.append(f'{m.label}: editar registros existentes requiere repetición y aplicación clásica')
        if m.kind != 'repeat' and (m.repeat_count is not None or m.repeat_expression): repeat_issues.append(f'{m.label}: la cantidad solo aplica a registros repetidos')
        if m.repeat_expression and m.repeat_count is not None: repeat_issues.append(f'{m.label}: elija cantidad fija o expresión')
        repeat_issues.extend(expression_issues(m.repeat_expression, names, {r.name for r in design.resources}))
        if m.repeat_expression and not structure_error:
            descendants = {q.id for q in design.questions if m.id in module_path(q.module, design.modules)} | {child.id for child in design.modules if m.id in module_path(child.id, design.modules)}
            dependencies = set(re.findall(r'\$\{([^}]+)\}', m.repeat_expression))
            pending=list(dependencies)
            while pending:
                dependency=pending.pop()
                source=next((q for q in design.questions if q.id==dependency),None)
                if source:
                    for name in re.findall(r'\$\{([^}]+)\}',source.calculation+' '+source.default):
                        if name not in dependencies: dependencies.add(name);pending.append(name)
            if dependencies & descendants: repeat_issues.append(f'{m.label}: la cantidad no puede depender de sus propios registros, ni mediante otro cálculo')
        if m.presentation and any(module.page for module in design.modules): repeat_issues.append(f'{m.label}: no combine tablas o módulos compactos con páginas en este editor')
        if m.presentation in {'minimal', 'minimal compact'} and m.kind != 'repeat': repeat_issues.append(f'{m.label}: la presentación mínima requiere registros repetidos')
        if m.presentation == 'table-list':
            children = [q for q in design.questions if q.module == m.id]
            if m.kind != 'group' or any(child.parent == m.id for child in design.modules) or not children or any(q.kind != 'select_one' or q.appearance or not q.choice_list or q.choice_list != children[0].choice_list for q in children):
                repeat_issues.append(f'{m.label}: una tabla requiere un grupo de selección única con la misma lista compartida y sin submódulos')
            if design.capture_target == 'MOBILE': repeat_issues.append(f'{m.label}: la tabla requiere aplicación clásica o navegador')
        if m.page and m.parent: repeat_issues.append(f'{m.label}: las páginas deben estar en el nivel principal')
    instance_issues = expression_issues(design.instance_name, names, {r.name for r in design.resources})
    check('INSTANCE_NAME', 'Identificación de las respuestas', not instance_issues, '; '.join(instance_issues), 2)
    check('REPEATS', 'Configuración de registros repetidos', not repeat_issues, '; '.join(repeat_issues), 2)
    for index, q in enumerate(design.questions):
        issues = option_issues(q, design.capture_target) + choice_issues(q, design.questions)
        default_expression = q.default if '${' in q.default or re.match(r'^[\w:-]+\s*\(', q.default) else ''
        for expression in (q.calculation, q.relevant, q.constraint, default_expression, *(getattr(q, field) for field in EXPRESSION_FIELDS)):
            issues.extend(expression_issues(expression, names, {r.name for r in design.resources}))
        if q.id in cycles: issues.append('hay una dependencia circular; revise cálculos y condiciones')
        if q.kind == 'calculate' and not q.calculation: issues.append('escriba el cálculo de este campo')
        if q.kind in CHOICE_KINDS and q.field_type not in {'', 'null', 'esriFieldTypeString'}:
            issues.append('las opciones de este editor deben almacenarse como texto para conservar sus códigos')
        if q.kind == 'range' and q.field_type not in {'', 'null', 'esriFieldTypeDouble'}:
            issues.append('el deslizador se almacena como decimal para conservar sus incrementos')
        if q.kind in {'image', 'audio', 'file'} and q.field_type:
            issues.append('los adjuntos no admiten cambiar el tipo de almacenamiento')
        if q.readonly and q.required and not (q.default or q.calculation):
            issues.append('una pregunta obligatoria de solo lectura necesita un valor inicial o cálculo')
        if q.kind in HIDDEN_KINDS and q.required: issues.append('los campos automáticos u ocultos no pueden ser obligatorios')
        if q.kind == 'deviceid' and design.capture_target in {'WEB', 'HYBRID'}:
            issues.append('deviceid no está disponible en el cliente web; utilice el campo institucional de dispositivo incluido')
        if q.guidance_hint and not q.hint: issues.append('agregue una ayuda breve antes de la ayuda ampliada')
        if q.kind in GEOMETRY_KINDS:
            scope = repeat_scope(q.module, design.modules) if not structure_error else q.module
            if q.field_type not in {'', 'null'}: issues.append('la geometría solo admite almacenamiento geométrico o null')
            if q.field_type != 'null':
                if scope in geometry_scopes: issues.append('solo puede almacenar una geometría por capa; ubique este mapa en un módulo repetido o elija no almacenar')
                geometry_scopes.add(scope)
        if q.kind == 'range' and (q.minimum is None or q.maximum is None or q.minimum >= q.maximum):
            issues.append('el deslizador necesita un mínimo menor que el máximo')
        if q.module and q.module not in module_ids:
            issues.append('seleccione un módulo existente')
        issues.extend(appearance_issues(q, design.capture_target))
        if q.kind == 'note' and q.required:
            issues.append('una nota informativa no puede ser obligatoria')
        if not q.label:
            issues.append('escriba el texto de la pregunta')
        if q.kind in CHOICE_KINDS and not q.dynamic_choices and (len(q.choices) < 2 or any(not c.strip() or len(c) > 200 for c in q.choices) or len({c.strip().casefold() for c in q.choices}) != len(q.choices)):
            issues.append('incluya entre 2 y 100 opciones distintas y no vacías, de hasta 200 caracteres')
        if q.kind in {'integer', 'decimal', 'range'}:
            if q.minimum is not None and q.maximum is not None and q.minimum > q.maximum:
                issues.append('el mínimo no puede superar el máximo')
            if q.kind == 'integer' and any(v is not None and v != int(v) for v in (q.minimum, q.maximum)):
                issues.append('los límites de un número entero deben ser enteros')
        elif q.minimum is not None or q.maximum is not None:
            issues.append('los límites solo aplican a números')
        for expected, low, high, description in [
            ('text', q.min_length, q.max_length, 'longitud del texto'),
            ('select_multiple', q.min_selections, q.max_selections, 'cantidad de opciones'),
        ]:
            if q.kind.replace('_from_file', '') != expected and (low is not None or high is not None):
                issues.append(f'los límites de {description} no aplican a este tipo de respuesta')
            if low is not None and high is not None and low > high:
                issues.append(f'el mínimo de {description} no puede superar el máximo')
        if q.kind == 'text' and q.min_length is not None and q.min_length > (q.max_length or 255):
            issues.append('defina un máximo de texto que permita alcanzar el mínimo')
        if q.kind in {'select_multiple', 'select_multiple_from_file'} and any(n is not None and n > len(q.choices) for n in (q.min_selections, q.max_selections)):
            issues.append('la cantidad de selecciones no puede superar las opciones disponibles')
        if q.kind not in CHOICE_KINDS and q.choices:
            issues.append('retire las opciones que no aplican a este tipo de respuesta')
        if q.show_if:
            parent = preceding.get(q.show_if)
            if not parent or parent.kind not in {'select_one', 'select_one_from_file'} or not q.show_value or q.show_value > len(parent.choices):
                issues.append('seleccione una opción válida de una pregunta anterior de respuesta única')
            if parent and not structure_error and repeat_scope(parent.module, design.modules) not in ['',*module_path(q.module, design.modules)]:
                issues.append('una condición guiada no puede depender de otro registro repetido; utilice una expresión agregada en Connect')
        elif q.show_value is not None:
            issues.append('seleccione la pregunta de la condición')
        if q.filter_by:
            parent = preceding.get(q.filter_by)
            if q.kind not in CHOICE_KINDS - {'rank'} or not parent or parent.kind not in {'select_one','select_one_from_file'}:
                issues.append('una lista dependiente necesita una selección única anterior')
            elif len(q.choice_parents) != len(q.choices) or any(i < 1 or i > len(parent.choices) for i in q.choice_parents):
                issues.append('asigne cada opción a una respuesta válida de la lista principal')
            elif not structure_error and repeat_scope(parent.module, design.modules) not in ['',*module_path(q.module, design.modules)]:
                issues.append('las listas dependientes deben compartir el ámbito de repetición')
        elif q.choice_parents: issues.append('seleccione la pregunta que filtra las opciones')
        if q.dynamic_choices and q.dynamic_choices.filter_question:
            parent=preceding.get(q.dynamic_choices.filter_question)
            if not parent: issues.append('el filtro remoto necesita una pregunta anterior')
            elif not structure_error and repeat_scope(parent.module,design.modules) not in ['',*module_path(q.module,design.modules)]:
                issues.append('el filtro remoto debe utilizar el mismo ámbito de repetición')
        check(q.id, f'Pregunta {index + 1}: {q.label or "Sin título"}', not issues, '; '.join(issues), 2)
        preceding[q.id] = q
    for code, title, action in [
        ('PILOT', 'Prueba real en Survey123', 'Importe el paquete en Survey123 Connect y pruebe cada destino elegido: permisos de ubicación, GPS, X/Y, tiempos, dispositivo, saltos y envío. Conserve respuestas de prueba y resultados.'),
        ('SUPERVISOR', 'Autorización del responsable', 'El supervisor o interventor debe evaluar la precisión y autorizar el uso del dispositivo para el proyecto.'),
        ('DELIVERY', 'Formato y sistema de referencia de la entrega', 'Acuerde GDB o GPKG, entregue la información en MAGNA-SIRGAS Origen Nacional y organice los archivos según el capítulo 15. El XLSForm, las coordenadas X/Y y un SHP no constituyen por sí solos la entrega distrital.'),
        ('DELIVERY_STRUCTURE', 'Estructura y nombres institucionales', 'Revise el modelo aprobado, nombres de capas y campos, identificadores propios distintos de ObjectID, relaciones, dominios y tratamiento de valores ausentes. Los nombres técnicos de Survey123 pueden requerir adaptación para la entrega; conserve la correspondencia.'),
        ('DELIVERY_METADATA', 'Metadatos y diccionario institucional', 'Prepare XML compatible con ISO 19115/19139 conforme a DE-GINF-033 y el diccionario FO-GINF-041. El resumen y el diccionario del piloto son apoyos, no sustitutos verificados de esos documentos.'),
        ('DELIVERY_QUALITY', 'Evaluación de calidad del producto', 'Documente exactitud posicional, completitud, consistencia temática y topológica, criterios de aceptación y resultados según el capítulo 14. La precisión indicada por el GPS no demuestra por sí sola la exactitud del producto.'),
    ]:
        checks.append(dict(code=code, title=title, status='PENDING', action=action, step=3))
    if validation['barrios_sin_comuna_asociada']:
        checks.append(dict(code='CATALOG_EXCLUSIONS', title='Entradas territoriales sin relación excluidas', status='PENDING', action=f"Se excluyen {validation['barrios_sin_comuna_asociada']} entradas sin comuna asociada. Confirme que el catálogo cubre su zona; no se inventan relaciones.", step=1))
    return dict(can_export=all(c['status'] != 'BLOCK' for c in checks), production_ready=False,
                status='PENDIENTE_VALIDACION_REAL', checks=annotate(checks, design), standard='DE-GINF-018 V4 · apartado 10.4',
                source=STANDARD_URL, catalog=validation)


def _number_literal(value):
    text = format(Decimal(str(value)), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _write_json(path: Path, data):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def build_pilot(design: SurveyDesign, root: Path) -> dict:
    territory = TerritoryResolver()
    assessment = assess(design, territory)
    if not assessment['can_export']:
        raise ValueError('Resuelva los requisitos bloqueantes antes de preparar el piloto.')
    bundle_id = uuid.uuid4().hex
    directory = root / bundle_id
    directory.mkdir(parents=True)
    workbook = Workbook()
    survey = workbook.active
    survey.title = 'survey'
    headers = ['type', 'name', 'label', 'hint', 'required', 'relevant', 'constraint', 'constraint_message', 'default', 'readonly']
    survey.append(headers)

    def add(**values):
        survey.append([values.get(h, '') for h in headers])

    add(type='note', name='design_introduction', label=design.purpose)
    add(type='geopoint', name='ubicacion_gps', label='Espere a que el GPS encuentre su ubicación',
        hint='La posición se toma del dispositivo. Si la precisión no alcanza el límite, espere o busque un lugar con mejor señal.',
        required='yes', default='position', readonly='yes')
    add(type='select_one comunas', name='comuna', label='¿En qué comuna o corregimiento estás?', required='yes')
    choices = workbook.create_sheet('choices')
    choices.append(['list_name', 'name', 'label'])
    for comuna in territory.comunas:
        code = comuna['code']
        choices.append(['comunas', code, comuna['name']])
        add(type=f'select_one barrios_{code}', name=f'barrio_{code}', label=f'Barrio o vereda · comuna {code}',
            required='yes', relevant=f"${{comuna}} = '{code}'")
        for barrio in territory.barrios:
            if barrio['comuna_code'] == code:
                choices.append([f'barrios_{code}', barrio['code'], barrio['name']])
    settings = workbook.create_sheet('settings')
    settings.append(['form_title', 'form_id', 'version'])
    settings.append([design.title, f'encuesta_{bundle_id[:12]}', '1'])
    # User labels are literal Excel strings, including labels beginning with '='.
    for sheet in workbook:
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = 's'
    source = directory / 'base.xlsx'
    workbook.save(source)
    workbook.close()
    report = patch_xlsform(source, directory / 'encuesta.xlsx', territory, directory / 'media', directory / 'scripts',
                           manzana_aplica=design.manzana, use_js_projection=True,
                           gps_accuracy_threshold=design.accuracy, gps_accuracy_block=True, capture_target=design.capture_target)
    source.unlink()
    if report.blockers:
        raise ValueError('La revisión técnica bloqueó el piloto: ' + ', '.join(report.blockers))
    # Use official codes directly. A change of comuna cannot preserve a hidden old barrio.
    workbook = load_workbook(directory / 'encuesta.xlsx')
    sheet = workbook['survey']
    columns = {cell.value: cell.column for cell in sheet[1]}
    choices = workbook['choices']

    def add(**values):
        sheet.append([values.get(cell.value, '') for cell in sheet[1]])

    if 'bind::esri:fieldLength' not in columns:
        sheet.cell(1, sheet.max_column + 1, 'bind::esri:fieldLength')
    if 'appearance' not in columns:
        sheet.cell(1, sheet.max_column + 1, 'appearance')
    for column in ['bind::esri:parameters', *QUESTION_COLUMNS.values(), 'parameters', 'bind::esri:fieldType', 'required_message', 'guidance_hint', 'repeat_count', 'choice_filter', 'media::image', 'media::audio', 'media::video']:
        if column not in {cell.value for cell in sheet[1]}:
            sheet.cell(1, sheet.max_column + 1, column)
    if any(q.filter_by for q in design.questions):
        choices.cell(1, choices.max_column + 1, 'parent_code')
    emitted_lists = set()
    question_map = {q.id: q for q in design.questions}
    for event, item in structure_events(design):
        if event == 'begin':
            add(type=f'begin {item.kind}', name=item.id, label=item.label, hint=item.hint, appearance='field-list' if item.page else item.presentation, repeat_count=item.repeat_expression or (item.repeat_count if item.repeat_count is not None else ''), **{'bind::esri:parameters': repeat_parameters(item)})
            continue
        if event == 'end':
            add(type=f'end {item.kind}')
            continue
        q = item
        kind = type_name(q)
        if q.kind.endswith('_from_file'):
            media = directory / 'media'
            media.mkdir(exist_ok=True)
            with (media / f'opciones_{q.id}.csv').open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['name', 'label', *(['parent_code'] if q.filter_by else [])])
                writer.writerows([choice_code(q,n), label.strip(), *([choice_code(question_map[q.filter_by], q.choice_parents[n-1])] if q.filter_by else [])] for n, label in enumerate(q.choices, 1))
        elif q.dynamic_choices:
            values={'list_name':f'opciones_{q.id}','name':q.dynamic_choices.value_field,'label':q.dynamic_choices.label_field}
            choices.append([values.get(cell.value,'') for cell in choices[1]])
        elif q.kind in CHOICE_KINDS and list_name(q) not in emitted_lists:
            emitted_lists.add(list_name(q))
            for n, label in enumerate(q.choices, 1):
                values={'list_name': list_name(q), 'name': choice_code(q,n), 'label': label.strip(), 'parent_code': choice_code(question_map[q.filter_by], q.choice_parents[n-1]) if q.filter_by else ''}
                choices.append([values.get(cell.value, '') for cell in choices[1]])
        bounds = []
        if q.minimum is not None:
            bounds.append(f". >= {_number_literal(q.minimum)}")
        if q.maximum is not None:
            bounds.append(f". <= {_number_literal(q.maximum)}")
        if q.kind == 'text':
            if q.min_length is not None:
                bounds.append(f'string-length(.) >= {q.min_length}')
            bounds.append(f'string-length(.) <= {q.max_length or 255}')
        if q.kind in {'select_multiple', 'select_multiple_from_file'}:
            if q.min_selections is not None:
                bounds.append(f'count-selected(.) >= {q.min_selections}')
            if q.max_selections is not None:
                bounds.append(f'count-selected(.) <= {q.max_selections}')
        if q.constraint: bounds.append(f'({q.constraint})')
        default_message = 'Revise la longitud del texto.' if q.kind == 'text' else 'Revise la cantidad de opciones seleccionadas.' if q.kind == 'select_multiple' else 'Revise el valor: está fuera del rango permitido.'
        add(type=kind, name=q.id, appearance='' if any(m.id == q.module and m.presentation == 'table-list' for m in design.modules) else appearance(q), label=q.label, hint=q.hint, required=q.required_expression or ('yes' if q.required else ''),
            relevant=question_relevance(q, design.questions),
            choice_filter=f'parent_code=${{{q.filter_by}}}' if q.filter_by else '',
            calculation=q.calculation, default=q.default, readonly=q.readonly_expression or ('yes' if q.readonly else ''), required_message=q.required_message, guidance_hint=q.guidance_hint,
            parameters=f'start={_number_literal(q.minimum)} end={_number_literal(q.maximum)} step={_number_literal(q.range_step)}' if q.kind == 'range' else '',
            constraint=' and '.join(bounds), constraint_message=(q.constraint_message or default_message) if bounds else '',
            **{'bind::esri:parameters': attachment_parameters(q), **{column: getattr(q, key) for key, column in QUESTION_COLUMNS.items()}, 'bind::esri:fieldLength': storage_length(q), 'bind::esri:fieldType': q.field_type or ('esriFieldTypeDouble' if q.kind == 'range' else ''), 'media::image': q.media_image, 'media::audio': q.media_audio, 'media::video': q.media_video})
    from .design_extensions import apply_languages
    settings_sheet = workbook['settings']
    if design.instance_name:
        column = settings_sheet.max_column + 1
        settings_sheet.cell(1, column, 'instance_name'); settings_sheet.cell(2, column, design.instance_name)
    if any(m.page for m in design.modules):
        header = {c.value: c.column for c in settings_sheet[1]}
        column = header.get('style', settings_sheet.max_column + 1)
        settings_sheet.cell(1, column, 'style'); settings_sheet.cell(2, column, 'pages')
        from .xlsform_pages import normalize_pages
        normalize_pages(sheet)
    for resource in design.resources:
        target = directory / ('scripts' if resource.name.endswith('.js') else 'media')
        target.mkdir(exist_ok=True)
        (target / resource.name).write_bytes(base64.b64decode(resource.content, validate=True))
    barrio_formula = "''"
    for comuna in reversed(territory.comunas):
        code = comuna['code']
        barrio_formula = f"if(${{comuna}}='{code}',${{barrio_{code}}},{barrio_formula})"
    dictionary = []
    for row in range(2, sheet.max_row + 1):
        name = sheet.cell(row, columns['name']).value
        if name in {'cod_com', 'cod_bar'}:
            sheet.cell(row, columns['calculation'], '${comuna}' if name == 'cod_com' else barrio_formula)
        dictionary.append({key: sheet.cell(row, columns[key]).value for key in ['name', 'type', 'label', 'required', 'calculation']})
    apply_languages(workbook, design, directory)
    for tab in workbook:
        for row in tab:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = 's'
    workbook.save(directory / 'encuesta.xlsx')
    workbook.close()
    from .prospective import prospective_blockers
    from .compatibility import scan_xlsform
    issues = prospective_blockers(directory / 'encuesta.xlsx', report, accuracy=design.accuracy, accuracy_block=True)
    issues.extend(x.message for x in scan_xlsform(directory / 'encuesta.xlsx', target=design.capture_target, public=False).blockers)
    if issues:
        raise ValueError('El formulario generado no superó los controles: ' + '; '.join(issues))
    from .design_fidelity import verify_design_export
    fidelity = verify_design_export(design, directory / 'encuesta.xlsx')
    if not fidelity['ok']:
        raise ValueError('El XLSForm no coincide con el diseño: ' + '; '.join(fidelity['differences']))
    _write_json(directory / 'correspondencia.json', fidelity)
    assessment['fidelity'] = fidelity
    assessment['checks'].extend(dict(code=code, title=title, status='PASS', action=action, step=3) for code, title, action in [
        ('GENERATED_GPS', 'GPS obligatorio, precisión y edición protegida', 'Comprobado en encuesta.xlsx; falta la prueba en dispositivo.'),
        ('GENERATED_TERRITORY', 'Comuna y barrio obligatorios, con códigos relacionados', 'Códigos tomados del catálogo; el cálculo de barrio depende de la comuna actual.'),
        ('GENERATED_AUTO', 'Identificador, coordenadas, fecha, horas y dispositivo automáticos', 'Campos y fórmulas comprobados en encuesta.xlsx; no valida autenticidad del dispositivo.'),
    ])
    annotate(assessment['checks'], design)
    assessment['warnings'] = report.warnings
    assessment['bundle_id'] = bundle_id
    assessment['design_sha256'] = hashlib.sha256(design.model_dump_json().encode()).hexdigest()
    _write_json(directory / 'diseno.json', design.model_dump())
    _write_json(directory / 'requisitos.json', assessment)
    _write_json(directory / 'diccionario.json', dictionary)
    labels = {'PASS': 'Comprobado en el diseño', 'BLOCK': 'Bloqueado', 'PENDING': 'Revisión externa pendiente'}
    table = ''.join(f'<tr><td>{html.escape(c["title"])}</td><td>{labels[c["status"]]}</td><td>{html.escape(c["action"])}</td></tr>' for c in assessment['checks'])
    document = f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Revisión del piloto</title><style>body{{font:16px system-ui;max-width:1100px;margin:40px auto;padding:20px;color:#173044}}table{{border-collapse:collapse;width:100%}}td,th{{padding:14px;border:1px solid #ccc;text-align:left}}h1{{line-height:1.2}}@media print{{body{{margin:0}}}}</style><h1>{html.escape(design.title)}</h1><p>Formulario para validación. Pendiente de prueba real y autorización. No es una certificación distrital.</p><p>Responsable del diseño: {html.escape(design.author)}.</p><p>Objetivo: {html.escape(design.purpose)}</p><table><thead><tr><th>Requisito</th><th>Estado</th><th>Evidencia o siguiente acción</th></tr></thead><tbody>{table}</tbody></table><p>Catálogo: {territory.catalog_fingerprint}. Paquete: {bundle_id}.</p><p><a href="{STANDARD_URL}">DE-GINF-018 V4</a></p></html>'''
    (directory / 'requisitos.html').write_text(document, encoding='utf-8')
    (directory / 'PRUEBA_CAMPO.md').write_text('''# Registro de la prueba real\n\nComplete este registro para cada destino y dispositivo elegido. Adjunte las respuestas exportadas. No marca automáticamente conformidad ni sustituye la aprobación del responsable.\n\n- Persona que prueba:\n- Fecha, versión de Survey123 y dispositivo:\n- ID y enlace del piloto restringido:\n- Registros de prueba y archivos de evidencia:\n\n| Caso | Resultado esperado | Resultado observado y evidencia |\n|---|---|---|\n| Sin permiso de ubicación | No se puede enviar una posición vacía | |\n| GPS fuera de precisión | No se permite enviar hasta alcanzar el límite | |\n| Cambio de comuna | Solo se solicita su barrio y cod_bar coincide | |\n| Coordenadas X/Y | Se calculan y coinciden con una referencia EPSG:9377 | |\n| Fecha, horas y dispositivo | Se registran automáticamente y coinciden con la prueba | |\n| Preguntas obligatorias | Las visibles no permiten omitir respuesta | |\n| Condiciones y rangos | Saltos correctos y rechazo de valores fuera del rango | |\n| Guardar, reabrir y enviar | La identidad se conserva ni se pierden respuestas | |\n\n## Revisión del supervisor o interventor\n\n- Nombre y rol:\n- Decisión y justificación de precisión y uso del dispositivo:\n- Restricciones y pendientes:\n- Referencia al acta o autorización institucional:\n''', encoding='utf-8')
    instructions = f'''# {design.title}\n\nFORMULARIO PARA VALIDACIÓN — PENDIENTE DE PRUEBA REAL. No es una certificación distrital.\n\n1. Descomprima este paquete en una carpeta.\n2. En Survey123 Connect, cree una encuesta desde el archivo encuesta.xlsx.\n3. Abra la carpeta de esa encuesta y copie allí las carpetas media y scripts de este paquete.\n4. Inicie sesión con una cuenta organizacional. Revise la vista previa y publique únicamente un piloto de acceso restringido.\n5. Pruebe todos los destinos elegidos ({design.capture_target}). Compruebe GPS y precisión, X/Y, fecha, hora, dispositivo, cambios de comuna, preguntas condicionales y envío.\n6. Conserve las respuestas de prueba y compárelas con el diccionario y requisitos.json.\n7. Solicite la evaluación y autorización del supervisor o interventor antes de usarla en producción.\n\nEl límite de precisión ({design.accuracy} m) fue definido para este proyecto, no es un umbral universal del Distrito.\nLos datos territoriales proceden del catálogo integrado {territory.catalog_fingerprint}; confirme su vigencia para su proyecto.\nLa vista previa de esta aplicación es orientativa: no ejecuta el motor de Survey123.\nLos controles del formulario no prueban por sí solos la autenticidad del GPS ni impiden cambios al reloj del sistema.\n\nReferencia: {STANDARD_URL}\nCompatibilidad: https://doc.arcgis.com/en/survey123/create/main/pulldatajavascript.htm\n'''
    (directory / 'LEEME.md').write_text(instructions, encoding='utf-8')
    from .district_delivery import prepare_design_dossier
    prepare_design_dossier(directory, design, bundle_id)
    from .district_policy import prepare_form_dossier
    assessment['district'] = prepare_form_dossier(directory, directory / 'encuesta.xlsx', design.title, bundle_id)
    with (directory / 'LEEME.md').open('a', encoding='utf-8') as handle:
        handle.write('\nPlan de entrega distrital: consulte EXPEDIENTE_DISTRITAL/EMPEZAR_AQUI.md antes de iniciar la captura.\n')
    manifest = {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.rglob('*') if p.is_file()}
    _write_json(directory / 'manifest.json', manifest)
    archive = directory / 'piloto.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for p in directory.rglob('*'):
            if p.is_file() and p != archive:
                output.write(p, p.relative_to(directory))
    result = dict(id=bundle_id, assessment=assessment, sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    _write_json(directory / 'receipt.json', result)
    return result
