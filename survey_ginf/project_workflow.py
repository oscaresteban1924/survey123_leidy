"""Version-bound response checks and declared institutional decisions."""
import csv
from xml.etree.ElementTree import ParseError
from openpyxl.utils.exceptions import InvalidFileException
import hashlib
import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from .survey_builder import _write_json
from .survey_project import schema, dependencies, safe_archive
from .path_security import confined
from .event_repository import read_events, record_event
from .local_adaptation import inspect as inspect_local
from .version_validation import validate_responses
from .repeat_validation import repeat_definitions


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reviewer: str = Field(min_length=2, max_length=120)
    role: str = Field(min_length=2, max_length=120)
    decision: Literal['accept', 'changes', 'pending']
    note: str = Field(min_length=15, max_length=4000)
    report_id: str = Field(default='', max_length=32)
    relation_id: str = Field(default='', max_length=32)
    guidance_id: str = Field(default='', max_length=32)
    evidence_reference: str = Field(min_length=5, max_length=1000)
    manual_checks_confirmed: bool = False


def resolve(root, key):
    if re.fullmatch(r'pilot_[a-f0-9]{32}', key):
        identifier = key[6:]
        directory = root / 'survey_pilots' / identifier
        path, receipt_path = directory / 'piloto.zip', directory / 'receipt.json'
        workbook_name, report_name = 'encuesta.xlsx', 'diseno.json'
    elif re.fullmatch(r'adapt_[a-f0-9]{32}_[a-f0-9]{32}', key):
        _, identifier, version = key.split('_')
        directory = root / 'adaptations' / identifier
        path, receipt_path = directory / (version + '.zip'), directory / (version + '.json')
        workbook_name, report_name = 'adaptado.xlsx', 'cambios.json'
    else:
        raise ValueError('Versión no encontrada.')
    data = confined(root, path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    receipt = json.loads(confined(root, receipt_path).read_text(encoding='utf-8'))
    if digest != receipt['sha256']:
        raise ValueError('El paquete cambió o está dañado. Genere otra versión.')
    with safe_archive(data) as archive:
        from .district_policy import require_archive
        require_archive(archive)
        book = archive.read(workbook_name)
        report = json.loads(archive.read(report_name))
        assets = {n: archive.read(n) for n in archive.namelist() if not n.endswith('/') and (n.startswith(('media/', 'scripts/')) if key.startswith('pilot_') else n not in {'original.xlsx', 'adaptado.xlsx', 'cambios.json', 'LEEME.txt'})}
    return {'key': key, 'sha256': digest, 'book': book, 'assets': assets, 'path': path,
            'prepared_by': report.get('author', report.get('prepared_by', '')),
            'title': report.get('title') or ('Formulario adaptado ' + identifier[:8]),
            'group': report.get('project_id', key if key.startswith('pilot_') else 'adapt_' + identifier),
            'created_at': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
            'changes': report.get('changes', []), 'parent_version': report.get('parent_version', '')}


def summary(root, version):
    events, warnings = read_events(root, version['key'], version['sha256'])
    field_evidence = []
    if version['key'].startswith('pilot_'):
        for path in (root / 'survey_pilots' / version['key'][6:] / 'evidence').glob('*/record.json'):
            try:
                record = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(record, dict) or any(not isinstance(record.get(field), str) for field in ('id', 'reviewer', 'device', 'observations', 'filename', 'sha256', 'bundle_sha256')):
                    raise ValueError('Evidencia incompleta')
                if record['bundle_sha256'] != version['sha256'] or record['id'] != path.parent.name or hashlib.sha256((path.parent / 'attachment').read_bytes()).hexdigest() != record['sha256']:
                    raise ValueError('Evidencia alterada')
                field_evidence.append(record)
            except (OSError, ValueError, KeyError, TypeError):
                warnings.append('Una evidencia de campo está dañada y requiere revisión.')
    latest_report = next((e for e in events if e['kind'] == 'responses'), None)
    latest_review = next((e for e in events if e['kind'] == 'review'), None)
    reviewed = bool(latest_report and latest_review and latest_review['decision'] == 'accept' and latest_review['report_id'] == latest_report['id'] and not warnings)
    repeats = repeat_definitions(version['book'])
    latest_relation = next((e for e in events if e['kind'] == 'relations' and latest_report and e['root_report_id'] == latest_report['id']), None)
    relations_ok = not repeats or bool(latest_relation and not latest_relation['result']['errors'])
    reviewed = reviewed and relations_ok and (not repeats or latest_review.get('relation_id') == latest_relation['id'])
    guidance = next((e for e in events if e['kind'] in ('test','requirement')), None)
    latest_tests, latest_requirements = {}, {}
    for event in events:
        if event['kind'] == 'test': latest_tests.setdefault(event['case_id'], event)
        if event['kind'] == 'requirement': latest_requirements.setdefault(event['code'], event)
    guidance_blocked = any(e['outcome'] == 'changes_required' for e in latest_tests.values()) or any(e['applicable'] and not e['evidence_reference'] for e in latest_requirements.values())
    guidance_id = guidance['id'] if guidance else ''
    reviewed = reviewed and not guidance_blocked and (not guidance or latest_review.get('guidance_id') == guidance_id)
    dep = dependencies(version['book'], version['assets'])
    next_action = ('Resolver archivos de apoyo faltantes' if dep['missing'] else 'Revisar la integridad de los registros' if warnings else
                   'Cargar respuestas de prueba' if not latest_report else 'Corregir respuestas y volver a comprobar' if latest_report['result']['errors'] else
                   'Comprobar las tablas de repeticiones' if not relations_ok else 'Resolver pruebas o requisitos pendientes' if guidance_blocked else 'Decisión registrada; confirmar entrega institucional' if reviewed else 'Solicitar revisión del responsable')
    return {k: v for k, v in version.items() if k not in ('book', 'assets', 'path')} | {
        'events': events, 'field_evidence': field_evidence, 'warnings': warnings, 'dependencies': dep, 'next_action': next_action,
        'repeats': [{'name': q['name'], 'label': q.get('label') or q['name'], 'parent': q['_scope'][-1] if q['_scope'] else ''} for q in repeats],
        'guidance_id': guidance_id, 'guidance_blocked': guidance_blocked,
        'relations_current': latest_relation, 'decision_current': reviewed, 'production_ready': False,
        'review_notice': 'La identidad y autoridad del declarante no se autentican. El registro no sustituye el acta institucional.'}


def register_project_routes(app, store):
    def checked(state, key):
        try:
            return resolve(state.root, key)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            raise HTTPException(409, 'No se pudo verificar esta versión: ' + str(exc)) from exc

    @app.get('/api/sessions/{session_id}/projects')
    def projects(session_id: str):
        state = store.get(session_id)
        keys = ['pilot_' + p.parent.name for p in (state.root / 'survey_pilots').glob('*/receipt.json')]
        keys += ['adapt_' + p.parent.name + '_' + p.stem for p in (state.root / 'adaptations').glob('*/*.zip')]
        items, warnings = [], []
        with state.lock:
            for key in keys:
                try:
                    info = summary(state.root, resolve(state.root, key))
                    items.append({k: v for k, v in info.items() if k not in ('events', 'changes', 'field_evidence')})
                except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
                    warnings.append('No se pudo recuperar una versión. El archivo se conservó para revisión técnica.')
        return {'items': sorted(items, key=lambda i: i['created_at'], reverse=True), 'warnings': warnings}

    @app.get('/api/sessions/{session_id}/version-work/{key}')
    def get_version_work(session_id: str, key: str):
        state = store.get(session_id)
        with state.lock:
            return summary(state.root, checked(state, key))

    @app.post('/api/sessions/{session_id}/version-work/{key}/copy')
    def continue_from_version(session_id: str, key: str):
        state = store.get(session_id)
        with state.lock:
            version = checked(state, key)
            identifier = uuid.uuid4().hex
            directory = state.root / 'adaptations' / identifier
            directory.mkdir(parents=True)
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('encuesta.xlsx', version['book'])
                for name, content in version['assets'].items():
                    archive.writestr(name, content)
            uploaded = stream.getvalue()
            tables = schema(version['book'])
            report = inspect_local(version['book']) | {'id': identifier, 'project_id': version['group'], 'parent_version': key,
                'filename': 'encuesta.xlsx', 'title': version['title'], 'questions': tables['survey']['rows'], 'choices': tables.get('choices', {}).get('rows', []),
                'dependencies': dependencies(version['book'], version['assets']), 'input_sha256': hashlib.sha256(uploaded).hexdigest()}
            (directory / 'original.xlsx').write_bytes(version['book'])
            (directory / 'project.bin').write_bytes(uploaded)
            _write_json(directory / 'inspection.json', report)
            return report

    @app.post('/api/sessions/{session_id}/version-work/{key}/responses')
    async def check_responses(session_id: str, key: str, file: UploadFile = File(...)):
        state = store.get(session_id)
        with state.lock:
            version = checked(state, key)
        data = await file.read(10 * 1024 * 1024 + 1)
        await file.close()
        if not data or len(data) > 10 * 1024 * 1024:
            raise HTTPException(413, 'Seleccione respuestas CSV o XLSX de hasta 10 MB.')
        try:
            result = await run_in_threadpool(validate_responses, version['book'], data, file.filename or '', version['assets'])
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, csv.Error, ParseError, InvalidFileException) as exc:
            raise HTTPException(422, str(exc)) from exc
        with state.lock:
            current = checked(state, key)
            if current['sha256'] != version['sha256']:
                raise HTTPException(409, 'La versión cambió durante la comprobación.')
            return record_event(state.root, key, version['sha256'], {'kind': 'responses', 'filename': (file.filename or '')[:250], 'result': result}, data)

    @app.post('/api/sessions/{session_id}/version-work/{key}/review')
    def register_review(session_id: str, key: str, decision: ReviewDecision):
        state = store.get(session_id)
        with state.lock:
            version = checked(state, key)
            info = summary(state.root, version)
            latest = next((r for r in info['events'] if r['kind'] == 'responses'), None)
            if decision.decision == 'accept':
                if not version['prepared_by'] or ' '.join(version['prepared_by'].casefold().split()) == ' '.join(decision.reviewer.casefold().split()):
                    raise HTTPException(409, 'Identifique al preparador y registre la revisión con otra persona.')
                if info['warnings'] or info['dependencies']['missing'] or not latest or latest['id'] != decision.report_id or latest['result']['errors']:
                    raise HTTPException(409, 'Resuelva los errores, adjunte las dependencias y use la comprobación más reciente de esta versión.')
                if info['repeats'] and (not info['relations_current'] or info['relations_current']['result']['errors'] or decision.relation_id != info['relations_current']['id']):
                    raise HTTPException(409, 'Compruebe las tablas de repeticiones y use su informe más reciente sin errores.')
                if info['guidance_blocked'] or decision.guidance_id != info['guidance_id']:
                    raise HTTPException(409, 'Resuelva las pruebas y requisitos pendientes y utilice el expediente más reciente.')
                if not decision.manual_checks_confirmed:
                    raise HTTPException(409, 'Confirme la revisión de campo y de los puntos no verificables automáticamente, indicando el acta o evidencia.')
            elif decision.report_id and (not latest or latest['id'] != decision.report_id):
                raise HTTPException(409, 'La comprobación cambió. Actualice la ficha antes de registrar la decisión.')
            return record_event(state.root, key, version['sha256'], {'kind': 'review', **decision.model_dump(), 'identity_verified': False})

    @app.get('/api/sessions/{session_id}/version-work/{key}/records/{record_id}')
    def download_record(session_id: str, key: str, record_id: str):
        state = store.get(session_id)
        with state.lock:
            info = summary(state.root, checked(state, key))
            if not re.fullmatch(r'[a-f0-9]{32}', record_id) or not any(e['id'] == record_id for e in info['events']):
                raise HTTPException(409, 'Registro inexistente o dañado.')
            return FileResponse(state.root / 'version_work' / key / record_id / 'record.json', filename='registro_revision.json', media_type='application/json')
