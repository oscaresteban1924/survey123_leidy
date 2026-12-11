"""Authenticated session routes for metadata workbooks and ArcGIS Pro jobs."""
from pathlib import Path
from typing import Literal
from datetime import datetime, timezone
import json
import re
import shutil
import threading
import uuid
import zipfile
from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from . import metadata_management as service


class Operation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['export', 'simulate', 'apply', 'inspect', 'xml']
    layers: list[str] = Field(default_factory=list, max_length=10000)
    connection_id: str = Field(default='', pattern=r'^([a-f0-9]{32})?$')
    book_id: str = Field(default='', pattern=r'^([a-f0-9]{32})?$')
    gdb: str = Field(min_length=1, max_length=1024)
    selection: str = Field(default='', max_length=250)
    simulation_id: str = Field(default='', pattern=r'^([a-f0-9]{32})?$')
    confirm: bool = False


class PickerRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['gdb', 'sde'] = 'gdb'
    current: str = Field(default='', max_length=1024)


def register_metadata_routes(app, store, validate_xlsx):
    gate = threading.Lock()

    @app.post('/api/sessions/{session_id}/metadata/pick-geodatabase')
    def pick_geodatabase(session_id: str, payload: PickerRequest):
        store.get(session_id)
        from .geodatabase_picker import choose_geodatabase
        try:
            return choose_geodatabase(payload.kind, payload.current)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error

    def home(session_id):
        root = store.get(session_id).root / 'metadata'
        root.mkdir(exist_ok=True)
        return root

    def item(root, key, filename):
        if not re.fullmatch('[a-f0-9]{32}', key):
            raise HTTPException(404, 'Registro de metadatos inexistente.')
        target = root / key / filename
        if not target.is_file(): raise HTTPException(404, 'Registro de metadatos inexistente.')
        return target

    from .metadata_online_api import register_online_metadata_routes
    register_online_metadata_routes(app, store, home, gate)

    @app.get('/api/metadata/catalog')
    def catalog():
        return {'pro_available': bool(service.pro_python()), 'criteria': service.criteria(),
                'source': json.loads((service.RESOURCE / 'source.json').read_text(encoding='utf-8'))}

    @app.get('/api/metadata/resources/{key}')
    def resource(key: str):
        if key == 'toolbox': return FileResponse(service.ARCHIVE, filename=service.ARCHIVE.name)
        if key not in service.ASSETS: raise HTTPException(404, 'Recurso inexistente.')
        return Response(service.asset(key), media_type='application/octet-stream',
                        headers={'Content-Disposition': 'attachment; filename="' + service.ASSETS[key] + '"'})

    @app.get('/api/sessions/{session_id}/metadata')
    def list_work(session_id: str):
        root = home(session_id)
        books = sorted([json.loads(p.read_text(encoding='utf-8')) for p in root.glob('*/book.json')], key=lambda row: row.get('created_at', ''))
        jobs = sorted([json.loads(p.read_text(encoding='utf-8')) for p in root.glob('*/job.json')], key=lambda row: row.get('created_at', ''))
        for job in jobs:
            if job['status'] == 'running' and not gate.locked():
                job.update(status='interrupted', error='La aplicación se reinició. Revise los resultados locales antes de repetir.')
        return {'books': books, 'jobs': jobs}

    @app.post('/api/sessions/{session_id}/metadata/books')
    async def upload(session_id: str, files: list[UploadFile] = File(...)):
        root = home(session_id)
        if not 1 <= len(files) <= 22: raise HTTPException(422, 'Adjunte un Excel, su base JSON si existe y hasta 20 miniaturas.')
        if len(list(root.glob('*/book.json'))) >= 50: raise HTTPException(413, 'Esta sesión ya tiene 50 libros. Cree otra sesión.')
        key = uuid.uuid4().hex
        directory = root / key
        directory.mkdir()
        total = 0
        names = set()
        try:
            books = [f for f in files if (f.filename or '').lower().endswith('.xlsx')]
            if len(books) != 1: raise ValueError('Seleccione exactamente un libro XLSX V9.1.')
            original = books[0].filename
            for upload in files:
                name = upload.filename or ''
                if '/' in name or '\\' in name or ':' in name or name.startswith('.') or name.casefold() in names:
                    raise ValueError('Nombre de adjunto no válido o repetido.')
                names.add(name.casefold())
                if upload is books[0]: target = directory / 'libro.xlsx'
                elif name == Path(original).with_suffix('.base.json').name: target = directory / 'libro.base.json'
                elif Path(name).suffix.lower() in {'.png', '.jpg', '.jpeg'}: target = directory / name
                else: raise ValueError('Adjunto no admitido. Use XLSX, su .base.json y miniaturas PNG o JPG.')
                data = await upload.read(30 * 1024 * 1024 + 1)
                total += len(data)
                if len(data) > 30 * 1024 * 1024 or total > 60 * 1024 * 1024:
                    raise HTTPException(413, 'Límite: 30 MB por archivo y 60 MB por carga.')
                target.write_bytes(data)
            validate_xlsx(directory / 'libro.xlsx')
            review = await run_in_threadpool(service.inspect_book, directory / 'libro.xlsx')
            service.check_images(directory / 'libro.xlsx')
            if review['export_id']:
                base = directory / 'libro.base.json'
                if not base.exists(): raise ValueError('Este libro fue exportado. Adjunte su archivo .base.json para conservar la comparación histórica.')
                baseline = json.loads(base.read_text(encoding='utf-8-sig'))
                if baseline.get('export_id') != review['export_id']:
                    raise ValueError('La base JSON pertenece a otra exportación.')
            review.update(id=key, filename=original, created_at=datetime.now(timezone.utc).isoformat())
            service.save_json(directory / 'book.json', review)
            return review
        except HTTPException:
            shutil.rmtree(directory)
            raise
        except Exception as error:
            shutil.rmtree(directory)
            raise HTTPException(422, 'No se pudo revisar el libro: ' + str(error)) from error

    @app.post('/api/sessions/{session_id}/metadata/jobs')
    def start_job(session_id: str, payload: Operation):
        root = home(session_id)
        if not service.pro_python(): raise HTTPException(409, 'No se encontró el entorno de ArcGIS Pro. Puede usar el Excel y la caja de herramientas descargables.')
        gdb = Path(payload.gdb.strip().strip('"')).resolve()
        if gdb.suffix.lower() not in {'.gdb', '.sde'} or not gdb.exists():
            raise HTTPException(422, 'Indique una geodatabase existente (.gdb o conexión .sde).')
        if not gate.acquire(blocking=False): raise HTTPException(409, 'Hay una operación de metadatos en curso. Espere a que termine.')
        try:
            if payload.mode in {'export', 'inspect', 'xml'}:
                book = None
            else:
                book = item(root, payload.book_id, 'libro.xlsx')
                review = json.loads(item(root, payload.book_id, 'book.json').read_text(encoding='utf-8'))
                if service.digest(book) != review['sha256']: raise HTTPException(409, 'El libro cambió. Cargue y revise una copia nueva.')
                if not review['layers']: raise HTTPException(422, 'Complete al menos una capa en la hoja Entrada.')
            previous = None
            if payload.mode == 'xml':
                connection = json.loads(item(root, payload.connection_id, 'job.json').read_text(encoding='utf-8'))
                allowed = {layer['name'] for layer in connection.get('layers', []) if not layer.get('error')}
                if connection['mode'] != 'inspect' or connection['status'] != 'completed' or connection['gdb'] != str(gdb):
                    raise HTTPException(409, 'Vuelva a conectar la geodatabase antes de exportar sus XML.')
                if not payload.layers or len(set(payload.layers)) != len(payload.layers) or not set(payload.layers) <= allowed:
                    raise HTTPException(422, 'Seleccione capas disponibles de la geodatabase conectada.')
            if payload.mode == 'apply':
                previous = json.loads(item(root, payload.simulation_id, 'job.json').read_text(encoding='utf-8'))
                if not payload.confirm or previous['mode'] != 'simulate' or previous['status'] != 'completed':
                    raise HTTPException(409, 'Primero complete la simulación, revise los cambios y confirme su aplicación.')
                if (previous['book_id'], previous['gdb'], previous['selection']) != (payload.book_id, str(gdb), payload.selection):
                    raise HTTPException(409, 'El libro, la geodatabase o la selección cambiaron. Repita la simulación.')
                snapshot = item(root, payload.simulation_id, 'snapshot.json')
            key = uuid.uuid4().hex
            directory = root / key
            directory.mkdir()
            output = directory / 'resultados'
            output.mkdir()
            if book is None:
                book = directory / 'plantilla.xlsx'
                if payload.mode == 'export': book.write_bytes(service.asset('template'))
            inputs = {p.name: service.digest(p) for p in book.parent.iterdir() if p.is_file() and p.name != 'book.json'}
            if previous and previous.get('inputs') != inputs:
                raise HTTPException(409, 'Los adjuntos cambiaron desde la simulación. Repita la revisión.')
            job = dict(id=key, mode=payload.mode, book_id=payload.book_id, gdb=str(gdb), selection=payload.selection,
                       status='running', rows=[], inputs=inputs, created_at=datetime.now(timezone.utc).isoformat())
            config = dict(mode=payload.mode, book=str(book), gdb=str(gdb), selection=payload.selection,
                          layers=payload.layers,
                          output=str(output), response=str(directory / 'response.json'),
                          snapshot=str(snapshot if previous else directory / 'snapshot.json'))
            service.save_json(directory / 'job.json', job)
            def run():
                try: service.launch_job(directory, job, config)
                finally: gate.release()
            threading.Thread(target=run, daemon=True).start()
            return job
        except Exception:
            gate.release()
            raise

    @app.get('/api/sessions/{session_id}/metadata/jobs/{job_id}/download')
    def download(session_id: str, job_id: str):
        root = home(session_id)
        job = json.loads(item(root, job_id, 'job.json').read_text(encoding='utf-8'))
        path = item(root, job_id, 'resultado.zip')
        if not job.get('package_sha256') or service.digest(path) != job['package_sha256']:
            raise HTTPException(409, 'El resultado no coincide con su registro de integridad.')
        from .district_policy import require_archive
        with zipfile.ZipFile(path) as archive:
            require_archive(archive)
        prefix = 'XML_metadatos_' if job['mode'] in {'xml', 'online_xml'} else 'metadatos_'
        return FileResponse(path, filename=prefix + job_id[:8] + '.zip')
