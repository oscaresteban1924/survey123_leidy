from pathlib import Path
import io
import json
import zipfile
import pytest
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf import metadata_management as service
from survey_ginf.metadata_engine.libro import Book


def test_atomic_progress_retries_windows_reader_lock(tmp_path, monkeypatch):
    path = tmp_path / 'job.json'
    path.write_text('{"status":"running"}', encoding='utf-8')
    original = Path.replace
    calls = []
    def replace(source, destination):
        calls.append(source)
        if len(calls) < 3:
            assert json.loads(path.read_text())['status'] == 'running'
            raise PermissionError('Simulated Windows reader lock')
        return original(source, destination)
    monkeypatch.setattr(Path, 'replace', replace)
    service.save_json(path, {'status': 'completed'})
    assert json.loads(path.read_text())['status'] == 'completed'
    assert len(calls) == 3 and not list(tmp_path.glob('*.tmp'))


def test_progress_read_retries_windows_replace_lock(tmp_path, monkeypatch):
    path = tmp_path / 'job.json'
    service.save_json(path, {'status': 'completed'})
    original = Path.read_text
    calls = []
    def read(source, *args, **kwargs):
        calls.append(source)
        if len(calls) < 3:
            raise PermissionError('Simulated replacement lock')
        return original(source, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', read)
    assert service.read_json(path)['status'] == 'completed'
    assert len(calls) == 3


@pytest.fixture
def client(tmp_path):
    return TestClient(create_api(tmp_path / 'data'))


def test_supplied_resources_preserved_and_criteria(client):
    catalog = client.get('/api/metadata/catalog').json()
    assert len(catalog['criteria']) == 44
    assert client.get('/api/metadata/resources/template').content == service.asset('template')
    assert client.get('/api/metadata/resources/toolbox').content == service.ARCHIVE.read_bytes()
    assert client.get('/api/metadata/resources/no-such-file').status_code == 404


def test_book_review_and_invalid_upload(client):
    sid = client.post('/api/sessions').json()['id']
    url = f'/api/sessions/{sid}/metadata'
    response = client.post(url + '/books', files={'files': ('ejemplo.xlsx', service.asset('example'))})
    assert response.status_code == 200, response.text
    book = response.json()
    assert book['layers'][0]['name'] == 'Zonas_Verdes_Barriales_DEMO'
    assert book['layers'][0]['domains'] == 5
    assert book['status'] == 'PENDIENTE_REVISION_DISTRITAL'
    assert client.get(url).json()['books'][0]['id'] == book['id']
    assert client.post(url + '/books', files={'files': ('../escape.xlsx', b'invalid')}).status_code == 422
    assert client.post(url + '/books', files={'files': ('bad.xlsx', b'invalid')}).status_code == 400
    assert len(client.get(url).json()['books']) == 1


def test_application_requires_matching_successful_simulation(client, tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'pro_python', lambda: 'unused-python')
    sid = client.post('/api/sessions').json()['id']
    base = f'/api/sessions/{sid}/metadata'
    book = client.post(base + '/books', files={'files': ('ejemplo.xlsx', service.asset('example'))}).json()
    gdb = tmp_path / 'ensayo.gdb'
    gdb.mkdir()
    response = client.post(base + '/jobs', json={'mode':'apply','gdb':str(gdb),'book_id':book['id'],'confirm':True})
    assert response.status_code == 404
    assert not client.get(base).json()['jobs']


def test_missing_export_base_rejected(client, tmp_path):
    sid = client.post('/api/sessions').json()['id']
    # Change only the export marker in a disposable fixture, preserving all other parts.
    source = io.BytesIO(service.asset('example'))
    output = io.BytesIO()
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(output, 'w') as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == 'xl/workbook.xml':
                data = data.replace(b'</definedNames>', b'<definedName name="_SIG_Exportacion" hidden="1">"test-export"</definedName></definedNames>')
            dst.writestr(info, data)
    response = client.post(f'/api/sessions/{sid}/metadata/books', files={'files': ('exportado.xlsx', output.getvalue())})
    assert response.status_code == 422, response.text
    assert '.base.json' in response.text


def test_result_download_integrity_and_district_gate(client, tmp_path):
    sid = client.post('/api/sessions').json()['id']
    state = client.app.state.session_store.get(sid)
    key = 'a' * 32
    directory = state.root / 'metadata' / key
    output = directory / 'resultados'
    output.mkdir(parents=True)
    job = {'id':key,'status':'completed','mode':'simulate','rows':[]}
    job['package_sha256'] = service.finish_package(output, job)
    service.save_json(directory / 'job.json', job)
    url = f'/api/sessions/{sid}/metadata/jobs/{key}/download'
    assert client.get(url).status_code == 200
    with (directory / 'resultado.zip').open('ab') as handle: handle.write(b'tampered')
    assert client.get(url).status_code == 409


def test_xml_changes_keep_unrelated_metadata():
    from survey_ginf.metadata_engine.modelo import parse, prep, get, change, TITLE
    root = parse('<metadata><custom>conservar</custom><dataIdInfo><idAbs>Descripción original</idAbs></dataIdInfo></metadata>')
    plan = prep(root, {'B':'Título nuevo'}, {}, {}, [], [], [], {}, {})
    for path,value in plan.values.items(): change(root,path,value)
    assert get(root,TITLE) == 'Título nuevo'
    assert root.findtext('custom') == 'conservar'
    assert root.findtext('dataIdInfo/idAbs') == 'Descripción original'


def test_native_worker_blocks_stale_simulation_before_writing(tmp_path, monkeypatch):
    from survey_ginf import metadata_worker
    snapshot = tmp_path / 'snapshot.json'
    snapshot.write_text('{"capa":"original"}')
    monkeypatch.setattr(metadata_worker, 'snapshot', lambda *args: {'capa':'changed'})
    def forbidden(*args, **kwargs):
        pytest.fail('No debe iniciarse la escritura cuando cambia el XML.')
    monkeypatch.setattr(metadata_worker, 'run', forbidden)
    with pytest.raises(ValueError, match='cambió después'):
        metadata_worker.execute(dict(mode='apply', gdb='unused', selection='', snapshot=str(snapshot)))


def test_thumbnail_cannot_read_arbitrary_local_paths(tmp_path, monkeypatch):
    class FakeBook:
        rows = {'Extras':[{'B':'Miniatura externa','C':'../private.png'}]}
    monkeypatch.setattr(service, 'Book', lambda path: FakeBook())
    with pytest.raises(ValueError, match='sin carpetas'):
        service.check_images(tmp_path / 'libro.xlsx')
