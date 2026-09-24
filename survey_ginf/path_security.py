"""Filesystem trust boundaries shared by project storage and restore."""
import re
from pathlib import Path


def confined(root, path):
    root, path = Path(root).absolute(), Path(path).absolute()
    if not path.is_relative_to(root) or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Ruta fuera del proyecto.')
    for part in (path, *path.parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError('No se admiten enlaces en el proyecto.')
        if part == root:
            break
    return path


def validate_event(record, key, identifier):
    if not isinstance(record, dict) or not re.fullmatch(r'[a-f0-9]{32}', identifier):
        raise ValueError('Identificador de registro inválido.')
    if record.get('id') != identifier or record.get('version') != key:
        raise ValueError('El registro no corresponde a su ubicación.')
    if record.get('kind') not in {'responses', 'relations', 'review', 'test', 'requirement'}:
        raise ValueError('Tipo de registro desconocido.')
    if not isinstance(record.get('created_at'), str):
        raise ValueError('Fecha de registro inválida.')

    required = {
        'responses': {'filename': str, 'response_sha256': str, 'result': dict},
        'relations': {'root_report_id': str, 'result': dict},
        'review': {'decision': str, 'report_id': str, 'reviewer': str, 'role': str},
        'test': {'case_id': str, 'outcome': str},
        'requirement': {'code': str, 'title': str, 'applicable': bool, 'evidence_reference': str},
    }
    for field, kind in required[record['kind']].items():
        if not isinstance(record.get(field), kind):
            raise ValueError('Registro incompleto: ' + field)
    if record['kind'] in {'responses', 'relations'} and not isinstance(record['result'].get('errors'), int):
        raise ValueError('Resultado de comprobación inválido.')
