"""Version-specific field test plans and declared project requirements."""
import json
import zipfile
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from .project_workflow import resolve
from .event_repository import read_events, record_event
from .survey_project import schema


def test_plan(book):
    cases=[]
    for q in schema(book)['survey']['rows']:
        name=q.get('name'); kind=q.get('type','').replace('_',' ')
        if not name or kind.startswith('end '):
            continue
        label=q.get('label') or name
        for field,title,instruction,expected in (
            ('required','Respuesta obligatoria','Deje la respuesta vacía cuando la pregunta esté visible e intente enviar.','El envío debe respetar la obligatoriedad configurada.'),
            ('relevant','Condición de visualización','Pruebe respuestas que cumplen y que no cumplen la condición; vuelva atrás y cambie la respuesta.','La pregunta debe mostrarse y ocultarse según su condición, sin exigir respuestas ocultas.'),
            ('constraint','Límites de respuesta','Introduzca un valor válido, otro inválido y los valores de frontera.','Los valores inválidos deben bloquearse con un mensaje comprensible.')):
            expression=q.get(field,'')
            if not expression or field=='required' and expression.lower() in ('no','false','0'):
                continue
            cases.append(dict(id=field+':'+name,title=title+' · '+label,field=name,instruction=instruction,expected=expected,expression=expression))
        if kind=='begin repeat':
            cases.append(dict(id='repeat:'+name,title='Registros relacionados · '+label,field=name,instruction='Pruebe cero, uno y varios registros; guarde, reabra y exporte las tablas.',expected='Las cantidades y los vínculos deben coincidir con los registros principales.',expression=q.get('repeat_count','Variable')))
    cases.append(dict(id='send',title='Guardar, reabrir y enviar',field='',instruction='Complete una respuesta, guárdela como borrador, cierre Survey123, reábrala y envíela.',expected='La respuesta recibida debe conservar los datos y su identificación.',expression=''))
    return cases


class TestRecord(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    case_id: str=Field(min_length=1,max_length=200)
    reviewer: str=Field(min_length=2,max_length=120)
    environment: str=Field(min_length=5,max_length=500)
    outcome: Literal['tested','changes_required']
    observations: str=Field(min_length=15,max_length=4000)
    evidence_reference: str=Field(min_length=5,max_length=1000)


class RequirementRecord(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    code: str=Field(pattern='^[A-Za-z0-9_-]{1,80}$')
    title: str=Field(min_length=5,max_length=250)
    source: str=Field(min_length=5,max_length=1000)
    document_version: str=Field(min_length=1,max_length=100)
    section: str=Field(min_length=1,max_length=200)
    responsible: str=Field(min_length=2,max_length=120)
    applicable: bool=True
    justification: str=Field(default='',max_length=2000)
    evidence_reference: str=Field(default='',max_length=1000)
    previous_id: str=Field(default='',pattern='^([a-f0-9]{32})?$')


def register_guidance_routes(app,store):
    def load(state,key):
        try:
            version=resolve(state.root,key)
            events,warnings=read_events(state.root,key,version['sha256'])
            if warnings:
                raise ValueError('Resuelva los avisos de integridad antes de registrar nuevas evidencias.')
            return version,events
        except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile) as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.get('/api/sessions/{session_id}/version-work/{key}/guidance')
    def guidance(session_id:str,key:str):
        state=store.get(session_id)
        with state.lock:
            version,events=load(state,key)
            tests={};requirements={};automatic=[]
            for event in events:
                if event['kind']=='test':tests.setdefault(event['case_id'],event)
                if event['kind']=='requirement':requirements.setdefault(event['code'],event)
            if key.startswith('pilot_'):
                receipt=json.loads((state.root/'survey_pilots'/key[6:]/'receipt.json').read_text(encoding='utf-8'))
                automatic=receipt.get('assessment',{}).get('checks',[])
            return dict(cases=test_plan(version['book']),tests=tests,requirements=list(requirements.values()),automatic=automatic)

    @app.post('/api/sessions/{session_id}/version-work/{key}/field-tests')
    def add_test(session_id:str,key:str,payload:TestRecord):
        state=store.get(session_id)
        with state.lock:
            version,_=load(state,key)
            if payload.case_id not in {case['id'] for case in test_plan(version['book'])}:
                raise HTTPException(422,'El caso no pertenece a esta versión.')
            return record_event(state.root,key,version['sha256'],dict(kind='test',**payload.model_dump(),independently_verified=False))

    @app.post('/api/sessions/{session_id}/version-work/{key}/requirements')
    def add_requirement(session_id:str,key:str,payload:RequirementRecord):
        state=store.get(session_id)
        with state.lock:
            version,events=load(state,key)
            previous=next((e for e in events if e['kind']=='requirement' and e['code']==payload.code),None)
            if (previous['id'] if previous else '') != payload.previous_id:
                raise HTTPException(409,'El requisito cambió. Actualice la ficha antes de modificarlo.')
            if not payload.applicable and len(payload.justification)<15:
                raise HTTPException(422,'Justifique por qué el requisito no aplica, con al menos 15 caracteres.')
            status='Requiere revisión institucional' if payload.evidence_reference or not payload.applicable else 'Pendiente de evidencia'
            return record_event(state.root,key,version['sha256'],dict(kind='requirement',**payload.model_dump(),status=status,independently_verified=False))
