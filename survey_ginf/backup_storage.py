"""Portable workspace archive validation, separate from HTTP routes."""
import hashlib
import io
import json
import math
import zipfile
from pathlib import PurePosixPath
from .path_security import validate_event
from .survey_project import safe_archive

BACKUP_ROOTS = {'adaptations', 'survey_pilots', 'version_work', 'survey_library', 'survey_design_history'}
MAX_BACKUP = 200 * 1024 * 1024


def allowed_backup(name):
    parts = PurePosixPath(name).parts
    return name == 'survey_design.json' or len(parts) > 1 and parts[0] in BACKUP_ROOTS


def export_backup(root):
    payload = {}; timestamps = {}; total = 0
    for name in sorted(BACKUP_ROOTS | {'survey_design.json'}):
        base = root / name
        if base.is_symlink() or base.is_junction():
            raise ValueError('El respaldo no admite enlaces simbólicos.')
        paths = sorted(base.rglob('*')) if base.is_dir() else [base] if base.is_file() else []
        for path in paths:
            if path.is_symlink() or path.is_junction() or any((p.is_symlink() or p.is_junction()) for p in path.parents if p != root and root in p.parents):
                raise ValueError('El respaldo no admite enlaces simbólicos.')
            if not path.is_file():
                continue
            total += path.stat().st_size
            if total > MAX_BACKUP or len(payload) >= 2999:
                raise ValueError('El respaldo supera 200 MB o 2999 archivos. Archive proyectos anteriores por separado.')
            relative = path.relative_to(root).as_posix()
            payload[relative] = path.read_bytes()
            timestamps[relative] = path.stat().st_mtime
    manifest = {'format': 'survey-ginf-workspace', 'version': 1, 'files': {name: {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data), 'mtime': timestamps[name]} for name, data in payload.items()}}
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
        for name, data in payload.items():
            archive.writestr(name, data)
    return stream.getvalue()


def inspect_backup(data):
    with safe_archive(data, MAX_BACKUP + 2 * 1024 * 1024) as archive:
        if 'manifest.json' not in archive.namelist() or archive.getinfo('manifest.json').file_size > 2 * 1024 * 1024:
            raise ValueError('Falta el manifiesto de integridad o supera el tamaño admitido.')
        manifest = json.loads(archive.read('manifest.json'))
        if not isinstance(manifest, dict):
            raise ValueError('Manifiesto inválido.')
        if manifest['format'] != 'survey-ginf-workspace' or manifest['version'] != 1 or not isinstance(manifest['files'], dict):
            raise ValueError('Formato de respaldo no admitido.')
        if set(archive.namelist()) != set(manifest['files']) | {'manifest.json'}:
            raise ValueError('El respaldo tiene archivos faltantes o no declarados.')
        payload = {}
        for name, expected in manifest['files'].items():
            if not isinstance(expected, dict):
                raise ValueError('Ficha de archivo inválida en el respaldo.')
            if not allowed_backup(name):
                raise ValueError('El respaldo contiene rutas ajenas al proyecto de encuestas.')
            content = archive.read(name)
            if len(content) != expected['size'] or hashlib.sha256(content).hexdigest() != expected['sha256']:
                raise ValueError('Un archivo no supera la comprobación de integridad: ' + name)
            stamp = expected.get('mtime', 0)
            if type(stamp) not in (int, float) or not math.isfinite(stamp) or not 0 <= stamp <= 253402300799:
                raise ValueError('Fecha de archivo inválida en el respaldo.')
            payload[name] = content
        names = {name.casefold() for name in payload}
        for name, content in payload.items():
            parts = PurePosixPath(name).parts
            if any('/'.join(parts[:i]).casefold() in names for i in range(1, len(parts))):
                raise ValueError('El respaldo contiene un conflicto entre archivo y carpeta.')
            if parts[0] == 'version_work' and parts[-1] == 'record.json':
                if len(parts) != 4:
                    raise ValueError('Ubicación de registro inválida.')
                validate_event(json.loads(content), parts[1], parts[2])
        return payload


