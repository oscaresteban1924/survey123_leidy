"""Checksummed, revision-controlled adaptation drafts."""
import hashlib
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field
from .survey_builder import _write_json


class ProgressRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    mode: str = Field(default="keep", pattern="^(keep|always|answered|equals|greater|less)$")
    parent: str = Field(default="", max_length=100)
    value: str = Field(default="", max_length=250)
    required: bool | None = None
    repeat_count: int | None = Field(default=None, ge=1, le=100)


class ProgressData(BaseModel):
    model_config = ConfigDict(extra='forbid')
    edits: dict[str, str] = Field(default_factory=dict, max_length=10000)
    rules: list[ProgressRule] = Field(default_factory=list, max_length=1000)
    prepared_by: str = Field(default='', max_length=120)
    objective: str = Field(default='texts', pattern='^(texts|choices|rules|project)$')
    step: str = Field(default='edit', pattern='^(edit|review)$')
    complete_district: bool = False
    result_id: str = Field(default='', pattern='^([a-f0-9]{32})?$')


class ProgressSave(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=0)
    draft: ProgressData


def seal(record):
    return {'record': record, 'sha256': hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def read(path):
    envelope = json.loads(path.read_text(encoding='utf-8'))
    record = envelope['record']
    if seal(record)['sha256'] != envelope['sha256'] or type(record['revision']) is not int or record['revision'] < 0:
        raise ValueError('El avance no supera la comprobación de integridad.')
    record['draft'] = ProgressData.model_validate(record['draft']).model_dump()
    return record


def persist(directory, record):
    history = directory / 'progress_history'
    history.mkdir(exist_ok=True)
    _write_json(history / f"{record['revision']:012d}.json", seal(record))
    _write_json(directory / 'progress.json', seal(record))
    return record


def load(directory, source_hash):
    path = directory / 'progress.json'
    versions, high = [], 0
    for item in (directory / 'progress_history').glob('*.json'):
        if item.stem.isdigit():
            high = max(high, int(item.stem))
        try:
            record = read(item)
            if record['source_sha256'] == source_hash:
                versions.append(record)
        except (ValueError, KeyError, TypeError, OSError):
            pass
    try:
        current = read(path)
        if current['source_sha256'] != source_hash:
            raise ValueError('El formulario original cambió.')
        if current['revision'] >= high:
            return current | {'warnings': []}
    except (ValueError, KeyError, TypeError, OSError):
        if not path.exists() and not versions and high == 0:
            return {'revision': 0, 'draft': ProgressData().model_dump(), 'source_sha256': source_hash, 'saved_at': '', 'warnings': []}
    if path.exists():
        shutil.copy2(path, directory / ('progress.damaged-' + uuid.uuid4().hex + '.json'))
    latest = max(versions, key=lambda r: r['revision']) if versions else None
    record = persist(directory, {'revision': high + 1, 'draft': latest['draft'] if latest else ProgressData().model_dump(),
                                 'source_sha256': source_hash, 'saved_at': datetime.now(timezone.utc).isoformat()})
    return record | {'warnings': ['Se conservó el avance dañado y se recuperó la última copia válida.' if latest else 'No había una copia válida del avance. El original se conserva; revise las modificaciones.']}


def register_progress_routes(app, store):
    from fastapi import HTTPException

    def directory_for(state, identifier):
        if not re.fullmatch(r'[a-f0-9]{32}', identifier):
            raise HTTPException(404, 'Adaptación no encontrada.')
        directory = state.root / 'adaptations' / identifier
        try:
            source = json.loads((directory / 'inspection.json').read_text(encoding='utf-8'))
            if hashlib.sha256((directory / 'original.xlsx').read_bytes()).hexdigest() != source['sha256']:
                raise ValueError('Original alterado')
            if hashlib.sha256((directory / 'project.bin').read_bytes()).hexdigest() != source['input_sha256']:
                raise ValueError('Archivos de apoyo alterados')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(409, 'La adaptación está dañada; no se sobrescribió el archivo.') from exc
        return directory, source

    @app.get('/api/sessions/{session_id}/adaptations')
    def list_progress(session_id: str):
        state = store.get(session_id)
        items, warnings = [], []
        with state.lock:
            for path in (state.root / 'adaptations').glob('*/inspection.json'):
                try:
                    directory, source = directory_for(state, path.parent.name)
                    progress = load(directory, source['sha256'])
                    items.append({'id': directory.name, 'title': source.get('title', source.get('filename', 'Formulario')),
                                  'saved_at': progress['saved_at'], 'step': progress['draft']['step'], 'revision': progress['revision']})
                    warnings.extend(progress['warnings'])
                except HTTPException:
                    warnings.append('Una adaptación no pudo recuperarse; sus archivos se conservaron.')
        return {'items': sorted(items, key=lambda i: i['saved_at'], reverse=True), 'warnings': warnings}

    @app.get('/api/sessions/{session_id}/adaptations/{identifier}/progress')
    def get_progress(session_id: str, identifier: str):
        state = store.get(session_id)
        with state.lock:
            directory, source = directory_for(state, identifier)
            progress = load(directory, source['sha256'])
            result = None
            result_id = progress['draft']['result_id']
            if result_id:
                try:
                    receipt = json.loads((directory / (result_id + '.json')).read_text(encoding='utf-8'))
                    if hashlib.sha256((directory / (result_id + '.zip')).read_bytes()).hexdigest() != receipt['sha256']:
                        raise ValueError('Copia alterada')
                    result = receipt['report']
                except (OSError, ValueError, KeyError, TypeError):
                    progress['warnings'].append('La copia generada no pudo recuperarse; vuelva a generarla.')
            return {**progress, 'source': source | {'id': identifier}, 'result': result}

    @app.put('/api/sessions/{session_id}/adaptations/{identifier}/progress')
    def save_progress(session_id: str, identifier: str, payload: ProgressSave):
        state = store.get(session_id)
        if len(payload.model_dump_json()) > 2 * 1024 * 1024 or any(len(v) > 2000 for v in payload.draft.edits.values()):
            raise HTTPException(413, 'El avance supera el tamaño admitido.')
        with state.lock:
            directory, source = directory_for(state, identifier)
            current = load(directory, source['sha256'])
            if current['revision'] != payload.revision:
                raise HTTPException(409, 'El avance cambió en otra ventana o fue recuperado. Conserve sus cambios y recargue la versión guardada.')
            return persist(directory, {'revision': payload.revision + 1, 'draft': payload.draft.model_dump(),
                                       'source_sha256': source['sha256'], 'saved_at': datetime.now(timezone.utc).isoformat()})
