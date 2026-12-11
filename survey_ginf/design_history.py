"""Durable draft revisions; callers serialize access with the session lock."""
import json
import shutil
import uuid
from pathlib import Path

from .survey_builder import SurveyDesign, _write_json


def history(root: Path):
    records = []
    for path in (root / 'survey_design_history').glob('*.json'):
        try:
            record = read_record(path)
            if path.stem == str(record['revision']).zfill(12):
                records.append(record)
        except (ValueError, OSError, TypeError, KeyError):
            continue
    return sorted(records, key=lambda record: record['revision'], reverse=True)


def read_record(path):
    record = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(record, dict) or type(record.get('revision')) is not int or record['revision'] < 0:
        raise ValueError('RevisiÃ³n invÃ¡lida')
    return {'revision': record['revision'], 'design': SurveyDesign.model_validate(record['design']).model_dump()}


def write_record(root, record):
    directory = root / 'survey_design_history'
    directory.mkdir(parents=True, exist_ok=True)
    _write_json(directory / f"{record['revision']:012d}.json", record)
    _write_json(root / 'survey_design.json', record)
    return record


def load_record(root):
    path = root / 'survey_design.json'
    versions = history(root)
    warnings = []
    if path.exists():
        try:
            record = read_record(path)
            if not versions or versions[0]['revision'] <= record['revision']:
                return record, warnings
        except (ValueError, OSError, TypeError, KeyError):
            pass
        backup = root / f'survey_design.damaged-{uuid.uuid4().hex}.json'
        shutil.copy2(path, backup)
        warnings.append('Se conservÃ³ una copia del borrador daÃ±ado o desactualizado y se recuperÃ³ la Ãºltima versiÃ³n vÃ¡lida disponible. Revise el contenido antes de continuar.')
    elif not versions:
        return {'revision': 0, 'design': SurveyDesign().model_dump()}, warnings
    else:
        warnings.append('Se recuperÃ³ el borrador desde el historial de versiones.')
    high_water = max((int(p.stem) for p in (root / 'survey_design_history').glob('*.json') if p.stem.isdigit()), default=0)
    record = {'revision': high_water + 1,
              'design': versions[0]['design'] if versions else SurveyDesign().model_dump()}
    if not versions:
        warnings.append('No existÃ­a una versiÃ³n vÃ¡lida anterior. Se abriÃ³ un borrador vacÃ­o; el archivo original se conserva para revisiÃ³n tÃ©cnica.')
    return write_record(root, record), warnings
