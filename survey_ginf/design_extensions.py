"""Validated data for multilingual, dependent and resource-backed forms."""
import base64
import binascii
from .choice_contract import choice_code, list_name as choice_list_name
import re
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator

LanguageCode = Annotated[str, Field(pattern=r'^[a-z]{2,3}(?:-[A-Z]{2})?$')]


class Language(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    code: LanguageCode
    name: str = Field(min_length=1, max_length=50, pattern=r'^[\w À-ÿ-]+$')

    @property
    def column(self): return f'{self.name} ({self.code})'


class Translation(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    label: str = Field(default='', max_length=250)
    hint: str = Field(default='', max_length=500)
    guidance_hint: str = Field(default='', max_length=1000)
    required_message: str = Field(default='', max_length=500)
    constraint_message: str = Field(default='', max_length=500)
    choices: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=100)


class DynamicChoices(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    url: str = Field(default='', max_length=1000)
    value_field: str = Field(default='', pattern=r'^(|[A-Za-z_][A-Za-z0-9_]{0,63})$')
    label_field: str = Field(default='', pattern=r'^(|[A-Za-z_][A-Za-z0-9_]{0,63})$')
    filter_field: str = Field(default='', pattern=r'^(|[A-Za-z_][A-Za-z0-9_]{0,63})$')
    filter_question: str = Field(default='', pattern=r'^(|q_[a-z0-9_]{1,28})$')


def dynamic_appearance(q):
    source=q.dynamic_choices
    expression=f"search('remote_{q.id}?url={source.url}'"
    if source.filter_question:
        expression+=f", 'matches', '{source.filter_field}', ${{{source.filter_question}}}"
    return expression+')'


class Resource(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(pattern=r'^user_[a-zA-Z0-9_-]{1,70}\.(?:png|jpg|jpeg|mp3|mp4|csv|js)$')
    content: str = Field(max_length=1_400_000)

    @model_validator(mode='after')
    def valid_resource(self):
        try: raw = base64.b64decode(self.content, validate=True)
        except (ValueError, binascii.Error): raise ValueError('El archivo no contiene datos base64 válidos.')
        if not raw or len(raw) > 1_000_000: raise ValueError('Cada recurso debe ocupar entre 1 byte y 1 MB.')
        extension = self.name.rsplit('.', 1)[1]
        if extension in {'csv', 'js'}:
            try: text = raw.decode('utf-8-sig')
            except UnicodeError: raise ValueError('Los CSV y scripts deben usar UTF-8.')
            if '\x00' in text: raise ValueError('El archivo de texto contiene datos binarios.')
        elif extension == 'png' and not raw.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('El archivo no tiene cabecera PNG.')
        elif extension in {'jpg','jpeg'} and not raw.startswith(b'\xff\xd8\xff'):
            raise ValueError('El archivo no tiene cabecera JPEG.')
        return self


def translated_values(item, language):
    translation = item.translations.get(language)
    return translation.model_dump() if translation else {}


def language_columns(design):
    return [('es', 'Español (es)'), *((language.code, language.column) for language in design.languages)] if design.languages else []


def extension_issues(design):
    issues = []
    codes = [language.code for language in design.languages]
    if 'es' in codes or len(codes) != len(set(codes)):
        issues.append('Español es el idioma base; agregue idiomas adicionales distintos.')
    if design.default_language not in ['es', *codes]: issues.append('Seleccione un idioma inicial disponible.')
    names = [resource.name for resource in design.resources]
    if len(names) != len(set(name.casefold() for name in names)):
        issues.append('Los nombres de recursos deben ser únicos, incluso entre mayúsculas y minúsculas.')
    if sum(len(resource.content) for resource in design.resources) > 4_000_000:
        issues.append('El conjunto de recursos supera el límite de 3 MB aproximados.')
    for item in [*design.questions, *design.modules]:
        if set(item.translations) - set(codes): issues.append(f'{item.id}: hay traducciones para idiomas retirados.')
        for translation in item.translations.values():
            values = [value for key, value in translation.model_dump().items() if key != 'choices'] + translation.choices
            if any(re.search(r'<[A-Za-z/!]|\$\{', value) for value in values):
                issues.append(f'{item.id}: use texto plano en las traducciones.')
            if hasattr(item, 'choices') and translation.choices and len(translation.choices) != len(item.choices):
                issues.append(f'{item.id}: traduzca las opciones en su orden original.')
    for q in design.questions:
        if q.media_video:
            issues.append(f'{q.id}: el video de apoyo no tiene reproducción validada en Survey123; retire esta referencia y use una imagen o audio. Para recibir videos, use una pregunta de archivo.')
        if q.media_image and (q.media_image not in names or not q.media_image.endswith(('.png','.jpg','.jpeg'))):
            issues.append(f'{q.id}: seleccione una imagen cargada.')
        for field, extension in [('media_audio','.mp3'),('media_video','.mp4')]:
            name=getattr(q,field)
            if name and (name not in names or not name.endswith(extension)): issues.append(f'{q.id}: seleccione un recurso {extension} cargado.')
        if design.capture_target in {'WEB','HYBRID'} and q.kind.endswith('_from_file') and any(t.choices for t in q.translations.values()):
            issues.append(f'{q.id}: el cliente web no traduce listas CSV; use opciones internas o un destino de campo.')
        if q.dynamic_choices:
            source=q.dynamic_choices
            if design.capture_target != 'FIELD': issues.append(f'{q.id}: seleccione el destino aplicación de campo clásica (Connect) para listas dinámicas.')
            if q.kind not in {'select_one','select_multiple'} or q.choices or q.filter_by or q.appearance:
                issues.append(f'{q.id}: la lista dinámica requiere selección única/múltiple sin opciones locales, filtro local ni otra presentación.')
            if not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]{2,5})?/[A-Za-z0-9_./%~-]+/(?:FeatureServer|MapServer)/[0-9]+',source.url):
                issues.append(f'{q.id}: indique una URL HTTPS de capa, sin consultas, claves ni credenciales.')
            if not source.value_field or not source.label_field: issues.append(f'{q.id}: indique los campos de código y etiqueta del servicio.')
            if bool(source.filter_field) != bool(source.filter_question): issues.append(f'{q.id}: complete ambos campos del filtro remoto.')
            if q.min_selections is not None or q.max_selections is not None: issues.append(f'{q.id}: los límites de opciones remotas se configuran mediante restricción avanzada.')
            if any(t.choices for t in q.translations.values()): issues.append(f'{q.id}: las etiquetas de opciones remotas proceden del servicio.')
    return issues


def apply_languages(workbook, design, directory):
    import csv
    languages = language_columns(design)
    if not languages: return
    objects = {item.id: item for item in [*design.questions, *design.modules]}
    translated_fields = ['label', 'hint', 'guidance_hint', 'required_message', 'constraint_message']
    survey = workbook['survey']
    headers = {c.value:c.column for c in survey[1]}
    for code, language in languages:
        for field in translated_fields:
            column = survey.max_column+1
            survey.cell(1,column,f'{field}::{language}')
            for index in range(2,survey.max_row+1):
                item = objects.get(survey.cell(index,headers['name']).value)
                base = survey.cell(index,headers[field]).value if field in headers else ''
                translation = translated_values(item,code).get(field) if item else None
                survey.cell(index,column,translation or base or '')
    choices = workbook['choices']
    headers = {c.value:c.column for c in choices[1]}
    for code, language in languages:
        column=choices.max_column+1
        choices.cell(1,column,f'label::{language}')
        for index in range(2,choices.max_row+1):
            list_name = str(choices.cell(index,headers['list_name']).value or '')
            item = next((q for q in design.questions if choice_list_name(q) == list_name), None)
            value=choices.cell(index,headers['label']).value or ''
            if item:
                options=translated_values(item,code).get('choices', [])
                option=choices.cell(index,headers['name']).value
                codes=[choice_code(item,n) for n in range(1,len(item.choices)+1)]
                if options and option in codes:
                    value=options[codes.index(option)] or value
            choices.cell(index,column,value)
    for q in design.questions:
        if not q.kind.endswith('_from_file'): continue
        path=directory/'media'/f'opciones_{q.id}.csv'
        with path.open(encoding='utf-8',newline='') as stream: rows=list(csv.DictReader(stream))
        for index,row in enumerate(rows):
            for code,language in languages:
                options=translated_values(q,code).get('choices',[])
                row[f'label::{language}']=(options[index] if options else '') or row['label']
        with path.open('w',encoding='utf-8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    # Unqualified text columns conflict with explicit language columns in Connect.
    for sheet in (survey, choices):
        for column in range(sheet.max_column, 0, -1):
            if sheet.cell(1, column).value in translated_fields:
                sheet.delete_cols(column)
    settings=workbook['settings'];column=settings.max_column+1
    settings.cell(1,column,'default_language')
    settings.cell(2,column,dict(languages)[design.default_language])
