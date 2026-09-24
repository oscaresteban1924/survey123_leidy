"""Recoverable response corrections, repeat checks and portable workspace backups."""
import hashlib
import csv
from xml.etree.ElementTree import ParseError
from openpyxl.utils.exceptions import InvalidFileException
import io
import os
import math
import json
import re
import zipfile
from pathlib import PurePosixPath
from fastapi import File, Form, HTTPException, UploadFile, Query
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .path_security import confined, validate_event
from .project_workflow import resolve
from .event_repository import read_events, record_event
from .survey_project import safe_archive, unpack_project
from .version_validation import response_table, validate_responses
from .repeat_validation import validate_relations
from .version_compare import compare


class CellCorrection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    row: int = Field(ge=2, le=10001)
    field: str = Field(min_length=1, max_length=1000)
    before: str = Field(max_length=32767)
    value: str = Field(max_length=32767)

    @field_validator('value')
    @classmethod
    def valid_excel_text(cls, value):
        if re.search(r'[\x00-\x08\x0b-\x0c\x0e-\x1f]', value):
            raise ValueError('El texto contiene caracteres de control no admitidos.')
        return value


class Correction(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=10, max_length=2000)
    changes: list[CellCorrection] = Field(min_length=1, max_length=10000)


class Relation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    repeat: str = Field(min_length=1, max_length=100)
    filename: str = Field(min_length=1, max_length=250)
    id_field: str = Field(min_length=1, max_length=1000)
    parent_field: str = Field(min_length=1, max_length=1000)
    parent_key: str = Field(min_length=1, max_length=1000)


class Relations(BaseModel):
    model_config = ConfigDict(extra='forbid')
    report_id: str = Field(pattern='^[a-f0-9]{32}$')
    relations: list[Relation] = Field(min_length=1, max_length=100)


from .backup_storage import MAX_BACKUP, export_backup, inspect_backup


def register_extension_routes(app, store):
    def version_and_report(state, key, report_id=None, latest=False):
        try:
            version = resolve(state.root, key)
            events, warnings = read_events(state.root, key, version['sha256'])
            reports = [e for e in events if e['kind'] == 'responses']
            report = next((e for e in reports if not report_id or e['id'] == report_id), None)
            if warnings or not report or latest and report != reports[0]:
                raise ValueError('Use la comprobación más reciente y resuelva los avisos de integridad.')
            data = confined(state.root, state.root / 'version_work' / key / report['id'] / 'responses.bin').read_bytes()
            return version, report, data
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get('/api/sessions/{session_id}/version-work/{key}/responses/{record_id}/table')
    def get_table(session_id: str, key: str, record_id: str, offset: int = Query(default=0, ge=0), limit: int = Query(default=25, ge=1, le=50), row: int | None = Query(default=None, ge=2, le=10001)):
        state = store.get(session_id)
        with state.lock:
            _, report, data = version_and_report(state, key, record_id)
            headers, rows = response_table(data, report['filename'], preserve_values=True)
            if row is not None:
                index = next((index for index, (number, _) in enumerate(rows) if number == row), None)
                if index is None:
                    raise HTTPException(404, 'La fila no existe en esta comprobación.')
                offset = index // limit * limit
            return dict(headers=headers, rows=[dict(row=i, values=r) for i, r in rows[offset:offset+limit]], total=len(rows), offset=offset)

    @app.get('/api/sessions/{session_id}/version-work/{key}/responses/{record_id}/download')
    def download_responses(session_id: str, key: str, record_id: str):
        state = store.get(session_id)
        with state.lock:
            _, report, data = version_and_report(state, key, record_id)
            suffix = '.xlsx' if report['filename'].lower().endswith('.xlsx') else '.csv'
            return Response(data, media_type='application/octet-stream', headers={'Content-Disposition': 'attachment; filename="respuestas' + suffix + '"'})

    @app.post('/api/sessions/{session_id}/version-work/{key}/responses/{record_id}/correct')
    def correct_responses(session_id: str, key: str, record_id: str, payload: Correction):
        state = store.get(session_id)
        with state.lock:
            version, report, original = version_and_report(state, key, record_id, latest=True)
            headers, rows = response_table(original, report['filename'], preserve_values=True)
            records = dict(rows); seen = set(); changes = []
            for change in payload.changes:
                cell = (change.row, change.field)
                if cell in seen or change.row not in records or change.field not in headers or records[change.row][change.field] != change.before:
                    raise HTTPException(409, 'Una celda cambió o no existe. Recargue la tabla antes de corregir.')
                seen.add(cell)
                if change.value != change.before:
                    records[change.row][change.field] = change.value
                    changes.append(change.model_dump())
            if not changes:
                raise HTTPException(422, 'No hay cambios para guardar.')
            # Strings remain literal, including leading =, +, -, @; no formulas execute.
            workbook = Workbook(); sheet = workbook.active; sheet.title = 'respuestas'
            for col, name in enumerate(headers, 1):
                sheet.cell(1, col, name).data_type = 's'
            for row, values in rows:
                for col, name in enumerate(headers, 1):
                    sheet.cell(row, col, values[name]).data_type = 's'
            stream = io.BytesIO()
            try:
                workbook.save(stream)
                data = stream.getvalue()
                if len(data) > 10 * 1024 * 1024:
                    raise ValueError('La copia supera 10 MB.')
                result = validate_responses(version['book'], data, 'respuestas_corregidas.xlsx', version['assets'])
            except (ValueError, TypeError) as exc:
                raise HTTPException(422, str(exc)) from exc
            finally:
                workbook.close()
            return record_event(state.root, key, version['sha256'], dict(kind='responses', filename='respuestas_corregidas.xlsx', result=result,
                source_report_id=record_id, corrections=changes, actor=payload.actor, reason=payload.reason), data)

    @app.post('/api/sessions/{session_id}/version-work/{key}/relations')
    async def check_relations(session_id: str, key: str, mapping: str = Form(...), files: list[UploadFile] = File(...)):
        state = store.get(session_id)
        contents = {}; total = 0
        try:
            config = Relations.model_validate_json(mapping)
            if len(files) > 100 or len({r.filename for r in config.relations}) != len(config.relations):
                raise ValueError('Use una tabla diferente por repetición, hasta 100 tablas.')
            for file in files:
                content = await file.read(10 * 1024 * 1024 + 1)
                total += len(content)
                if total > 20 * 1024 * 1024 or len(content) > 10 * 1024 * 1024:
                    raise ValueError('Las tablas superan 10 MB por archivo o 20 MB en total.')
                if file.filename in contents:
                    raise ValueError('Use nombres de archivo diferentes para cada repetición.')
                contents[file.filename] = content
            if set(contents) != {r.filename for r in config.relations}:
                raise ValueError('Seleccione exactamente los archivos declarados en las relaciones.')
            def validate_and_record():
                with state.lock:
                    version, report, data = version_and_report(state, key, config.report_id, latest=True)
                    result = validate_relations(version['book'], data, report['filename'], [r.model_dump() for r in config.relations], contents)
                    return record_event(state.root, key, version['sha256'], dict(kind='relations', root_report_id=report['id'], mapping=config.model_dump(), result=result), attachments=contents)
            return await run_in_threadpool(validate_and_record)
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, csv.Error, ParseError, InvalidFileException) as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            for file in files:
                await file.close()

    @app.get('/api/sessions/{session_id}/version-work/{key}/compare')
    def compare_version(session_id: str, key: str, against: str = ''):
        state = store.get(session_id)
        with state.lock:
            try:
                version = resolve(state.root, key)
                prior = against or version['parent_version']
                if prior:
                    previous = resolve(state.root, prior)
                    if previous['group'] != version['group']:
                        raise ValueError('Seleccione otra versión del mismo proyecto.')
                    book, assets, label = previous['book'], previous['assets'], 'Versión ' + prior[-8:]
                elif key.startswith('adapt_'):
                    directory = state.root / 'adaptations' / key.split('_')[1]
                    source = json.loads((directory / 'inspection.json').read_text(encoding='utf-8'))
                    raw = (directory / 'project.bin').read_bytes()
                    if hashlib.sha256(raw).hexdigest() != source['input_sha256']:
                        raise ValueError('El proyecto original está dañado.')
                    book, assets, _ = unpack_project(raw); label = 'Formulario original importado'
                else:
                    return dict(changes=[], recommended_tests=['Es la primera versión: realice el recorrido completo y las pruebas de campo.'], compared_to='Primera versión')
                return compare(book, version['book'], assets, version['assets']) | {'compared_to': label}
            except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
                raise HTTPException(409, str(exc)) from exc

    @app.get('/api/sessions/{session_id}/survey-backup')
    def backup(session_id: str):
        state = store.get(session_id)
        with state.lock:
            try:
                data = export_backup(state.root)
            except (OSError, ValueError) as exc:
                raise HTTPException(409, str(exc)) from exc
        return Response(data, media_type='application/zip', headers={'Content-Disposition': 'attachment; filename="respaldo_encuestas.zip"'})

    @app.post('/api/survey-backups/restore')
    async def restore(file: UploadFile = File(...)):
        try:
            data = await file.read(MAX_BACKUP + 1)
            if len(data) > MAX_BACKUP:
                raise ValueError('El respaldo supera 200 MB.')
            payload = await run_in_threadpool(inspect_backup, data)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                metadata = json.loads(archive.read('manifest.json'))['files']
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            raise HTTPException(422, 'No se restauró el respaldo: ' + str(exc)) from exc
        finally:
            await file.close()
        try:
            state = await run_in_threadpool(store.restore, payload, metadata)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            raise HTTPException(422, 'No se restauró el respaldo; la sesión anterior se conserva.') from exc
        return dict(id=state.id, files=len(payload), message='Respaldo verificado y restaurado en una sesión nueva. La sesión anterior se conserva.')
