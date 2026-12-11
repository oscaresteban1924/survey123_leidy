"""Version event persistence independent of HTTP route registration."""
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException
from .path_security import confined, validate_event
from .survey_builder import _write_json

def read_events(root, key, digest):
    records, warnings = [], []
    for path in (root / 'version_work' / key).glob('*/record.json'):
        try:
            record = json.loads(confined(root, path).read_text(encoding='utf-8'))
            validate_event(record, key, path.parent.name)
            content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if content_hash != confined(root, path.parent / 'record.sha256').read_text().strip() or record['version_sha256'] != digest:
                raise ValueError('Registro alterado')
            if record['kind'] == 'responses' and hashlib.sha256(confined(root, path.parent / 'responses.bin').read_bytes()).hexdigest() != record['response_sha256']:
                raise ValueError('Respuestas alteradas')
            for attachment in record.get('attachments', []):
                if not re.fullmatch(r'related-[0-9]+[.]bin', attachment['path']) or hashlib.sha256(confined(root, path.parent / attachment['path']).read_bytes()).hexdigest() != attachment['sha256']:
                    raise ValueError('Tabla relacionada alterada')
            records.append(record)
        except (OSError, ValueError, KeyError, TypeError):
            warnings.append('Un registro está dañado o no corresponde a esta versión; requiere revisión técnica.')
    return sorted(records, key=lambda r: r['created_at'], reverse=True), warnings


def record_event(root, key, digest, fields, data=None, attachments=None):
    if sum(1 for _ in (root / 'version_work' / key).glob('*/record.json')) >= 1000:
        raise HTTPException(429, 'Esta versión alcanzó 1000 registros. Conserve un respaldo antes de continuar en otra versión.')
    directory = root / 'version_work' / key / uuid.uuid4().hex
    directory.mkdir(parents=True)
    record = dict(id=directory.name, version=key, version_sha256=digest,
                  created_at=datetime.now(timezone.utc).isoformat(), **fields)
    record['district'] = {'mandatory': True, 'status': 'PENDIENTE_REVISION_DISTRITAL',
                          'official_delivery_allowed': False, 'product_version_sha256': digest,
                          'scope': 'Evidencia asociada al expediente obligatorio de esta versión; no es aprobación distrital.'}
    if data is not None:
        (directory / 'responses.bin').write_bytes(data)
        record['response_sha256'] = hashlib.sha256(data).hexdigest()
    if attachments:
        record['attachments'] = []
        for index, (name, content) in enumerate(attachments.items()):
            path = f'related-{index}.bin'
            (directory / path).write_bytes(content)
            record['attachments'].append(dict(name=name, path=path, sha256=hashlib.sha256(content).hexdigest()))
    _write_json(directory / 'record.json', record)
    (directory / 'record.sha256').write_text(hashlib.sha256((directory / 'record.json').read_bytes()).hexdigest())
    return record


