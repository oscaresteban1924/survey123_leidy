"""Read-only workbook review and traceable, isolated metadata operations."""
from pathlib import Path
import csv
import hashlib
import io
import json
import os
import subprocess
import zipfile
import time
import uuid
import threading
from .metadata_engine.libro import Book
from .metadata_engine.modelo import parse, prep, text

RESOURCE = Path(__file__).parent / 'resources' / 'metadata'
ARCHIVE = RESOURCE / 'Metadatos_ArcGIS_Pro_Doble_Via_1_1.zip'
ASSETS = {'template': 'Metadatos_V9_1_Plantilla.xlsx', 'example': 'Metadatos_V9_1_Ejemplo.xlsx',
          'guide': 'LEEME.md', 'coverage': 'Cobertura_44_criterios.csv', 'audit': 'Auditoria.md'}


def asset(key):
    with zipfile.ZipFile(ARCHIVE) as package:
        return package.read('Metadatos_SIG/' + ASSETS[key])


def criteria():
    return list(csv.DictReader(io.StringIO(asset('coverage').decode('utf-8-sig'))))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


JSON_LOCK = threading.RLock()


def read_json(path):
    with JSON_LOCK:
        for attempt in range(20):
            try:
                return json.loads(path.read_text(encoding='utf-8'))
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)


def save_json(path, value):
    with JSON_LOCK:
        _save_json(path, value)


def _save_json(path, value):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
        # Windows may briefly hold the destination open while the UI polls progress.
        for attempt in range(20):
            try:
                temporary.replace(path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    finally:
        temporary.unlink(missing_ok=True)


def pro_python():
    # Administrator-managed setting; never accept an executable from an HTTP request.
    configured = os.environ.get('SURVEY_GINF_ARCGIS_PYTHON')
    candidates = [Path(configured)] if configured else [
        Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'ArcGIS/Pro/bin/Python/envs/arcgispro-py3/python.exe']
    return next((str(p) for p in candidates if p.is_file()), None)


def inspect_book(path):
    with zipfile.ZipFile(path) as package:
        members = package.infolist()
        if len(members) > 1000 or sum(m.file_size for m in members) > 150 * 1024 * 1024:
            raise ValueError('El libro excede el tamaño admitido para metadatos.')
        for member in members:
            if member.filename.endswith(('.xml', '.rels')):
                data = package.read(member).upper()
                if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
                    raise ValueError('El libro contiene declaraciones XML no admitidas.')
            if 'vbaproject' in member.filename.casefold():
                raise ValueError('Use un XLSX sin macros.')
    book = Book(path)
    layers = []
    # Placeholder keys are used only for structural validation, never written as native codes.
    types = {kind: kind for kind in ('Consistencia topológica', 'Consistencia conceptual', 'Consistencia de dominio')}
    for name, bundle in book.bundles():
        entry, profile, overrides, extras, fields, domains, contacts = bundle
        plan = prep(parse(''), *bundle, types)
        missing = [label for value, label in [
            (entry.get('B'), 'Título (Entrada B)'), (entry.get('C'), 'Propósito (Entrada C)'),
            (entry.get('D'), 'Descripción (Entrada D)'), (profile.get('C'), 'Proyecto (Perfiles C)'),
            (profile.get('E'), 'Créditos (Perfiles E)'), (profile.get('F'), 'Limitaciones de uso (Perfiles F)'),
            (overrides.get('I'), 'Escala (Lotes D o Excepciones I)'),
            (overrides.get('H'), 'Fecha de creación (Lotes C o Excepciones H)'),
            (overrides.get('L'), 'Linaje (Lotes G o Excepciones L)')]
            if not text(value)]
        layers.append({'name': name, 'title': text(entry.get('B')), 'purpose': text(entry.get('C')),
                       'description': text(entry.get('D')), 'fields': len(fields), 'domains': len(domains),
                       'pending': missing, 'warnings': plan.warnings})
    return {'layers': layers, 'counts': {name: len(rows) for name, rows in book.rows.items()},
            'export_id': book.export_id, 'empty': not any(book.rows.values()),
            'status': 'PENDIENTE_REVISION_DISTRITAL', 'sha256': digest(path)}


def check_images(path):
    """Uploaded workbooks cannot request arbitrary local files through thumbnail paths."""
    for row in Book(path).rows['Extras']:
        if row.get('B') == 'Miniatura externa':
            name = str(row.get('C', ''))
            if not name or '/' in name or '\\' in name or ':' in name or Path(name).suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
                raise ValueError('Miniatura externa: use solo el nombre de un PNG o JPG adjunto, sin carpetas.')
            if not (path.parent / name).is_file():
                raise ValueError('Adjunte también la miniatura: ' + name)


def finish_package(directory, job):
    from .district_delivery import metadata_checklist, metadata_draft
    from .official_dictionary import write_dictionary
    from .district_policy import seal_product
    from .branding import add_report_cover
    from html import escape
    docs = directory / 'EXPEDIENTE_DISTRITAL'
    docs.mkdir()
    metadata_checklist(docs)
    metadata_draft(docs / 'METADATOS_OPERACION.xml', 'Intercambio de metadatos', job['id'],
                   'Registro de operación; los metadatos de las capas se conservan en los resultados nativos.')
    write_dictionary(docs, [], scope='METADATOS_SIN_TRANSFORMACION_DE_DATOS')
    (docs / 'Cobertura_44_criterios.csv').write_bytes(asset('coverage'))
    save_json(docs / 'INFORME_CALIDAD.json', {**job, 'official_delivery_allowed': False,
              'scope': 'Intercambio de metadatos. No se auditó la exactitud geográfica ni el esquema físico.'})
    html = '<!doctype html><meta charset="utf-8"><main><h2>Revisión pendiente</h2><p>' + escape(
        'Revise resultado.csv, los XML y la ficha en ArcGIS Pro. Abra el Excel exportado para recalcular Ficha y Verificar. '
        'Conserve el archivo .base.json y las miniaturas junto al Excel. El diccionario adjunto es un formato por completar; '
        'no se infiere el esquema físico de la capa. La matriz de 44 criterios procede del paquete V9.1 aportado.') + '</p></main>'
    (docs / 'EMPEZAR_AQUI.html').write_text(add_report_cover(html, 'Gestión de metadatos', 'Evidencia del intercambio'), encoding='utf-8')
    seal_product(directory, 'gestion_metadatos')
    files = {p.relative_to(directory).as_posix(): digest(p) for p in directory.rglob('*') if p.is_file()}
    save_json(directory / 'MANIFIESTO.json', {'files_sha256': files, 'official_delivery_allowed': False})
    target = directory.parent / 'resultado.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(directory.rglob('*')):
            if path.is_file(): archive.write(path, path.relative_to(directory).as_posix())
    return digest(target)


def launch_job(directory, job, config):
    """Runs off the request thread. Persists partial results as well as failures."""
    try:
        worker = Path(__file__).with_name('metadata_worker.py')
        save_json(directory / 'request.json', config)
        with (directory / 'process.log').open('w', encoding='utf-8') as log:
            completed = subprocess.run([pro_python(), str(worker), str(directory / 'request.json')],
                                       stdout=log, stderr=log, timeout=1800,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        response_path = Path(config['response'])
        response = json.loads(response_path.read_text(encoding='utf-8')) if response_path.exists() else {
            'ok': False, 'error': 'ArcGIS Pro no terminó la operación. Revise su licencia y el entorno Python.'}
        job.update(status='completed' if response.get('ok') and completed.returncode == 0 else 'failed',
                   error=response.get('error', ''))
        job['layers'] = response.get('layers', [])
    except subprocess.TimeoutExpired:
        job.update(status='failed', error='Se agotó el tiempo de ejecución. Revise los resultados parciales antes de repetir.')
    except Exception as error:
        job.update(status='failed', error=str(error))
    try:
        output = Path(config['output'])
        if config['mode'] == 'inspect':
            save_json(directory / 'job.json', job)
            return
        reports = []
        for report in output.rglob('resultado.csv'):
            with report.open(encoding='utf-8-sig', newline='') as handle:
                reports.extend(csv.DictReader(handle))
        job['rows'] = reports
        index = output / 'INDICE_XML.json'
        if index.exists(): job['xml_files'] = json.loads(index.read_text(encoding='utf-8'))
        job['package_sha256'] = finish_package(output, job)
    except Exception as error:
        job.update(status='failed', error=job.get('error') or str(error))
    save_json(directory / 'job.json', job)
