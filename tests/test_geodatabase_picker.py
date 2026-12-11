import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf import geodatabase_picker as picker


def test_selection_requires_actual_gdb_directory_or_sde_file(tmp_path):
    folder=tmp_path/'Proyecto con espacios.gdb';folder.mkdir()
    connection=tmp_path/'corporativa.sde';connection.write_text('test')
    assert picker.validate_selection(str(folder),'gdb')['path']==str(folder.resolve())
    assert picker.validate_selection(str(connection),'sde')['path']==str(connection.resolve())
    assert picker.validate_selection('','gdb')=={'cancelled':True,'path':''}
    for path,kind in [(folder,'sde'),(connection,'gdb'),(tmp_path,'gdb'),(tmp_path/'ausente.gdb','gdb')]:
        with pytest.raises(ValueError):picker.validate_selection(str(path),kind)


def test_picker_uses_fixed_helper_and_preserves_unicode_paths(tmp_path,monkeypatch):
    folder=tmp_path/'Información territorial.gdb';folder.mkdir()
    def run(args,**kwargs):
        assert Path(args[1]).name=='geodatabase_picker.py'
        assert kwargs.get('shell',False) is False
        config=json.loads(Path(args[2]).read_text(encoding='utf-8'))
        assert config['kind']=='gdb' and config['initial']==str(tmp_path)
        Path(config['result']).write_text(json.dumps({'path':str(folder)}),encoding='utf-8')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(picker.subprocess,'run',run)
    assert picker.choose_geodatabase('gdb',str(folder))['path']==str(folder.resolve())


def test_only_one_native_dialog_and_lock_is_released_on_failure(monkeypatch):
    picker._dialog_lock.acquire()
    try:
        with pytest.raises(RuntimeError,match='Ya hay una ventana'):
            picker.choose_geodatabase('gdb')
    finally:picker._dialog_lock.release()
    def timeout(*args,**kwargs):raise picker.subprocess.TimeoutExpired('helper',300)
    monkeypatch.setattr(picker.subprocess,'run',timeout)
    with pytest.raises(RuntimeError,match='tiempo de espera'):picker.choose_geodatabase('gdb')
    assert not picker._dialog_lock.locked()


def test_picker_api_handles_cancel_and_invalid_types(tmp_path,monkeypatch):
    client=TestClient(create_api(tmp_path/'data'))
    sid=client.post('/api/sessions').json()['id']
    url=f'/api/sessions/{sid}/metadata/pick-geodatabase'
    monkeypatch.setattr(picker,'choose_geodatabase',lambda kind,current: {'cancelled':True,'path':''})
    assert client.post(url,json={'kind':'sde'}).json()['cancelled'] is True
    assert client.post(url,json={'kind':'exe'}).status_code==422
    assert client.post(url,json={'kind':'gdb'},headers={'Authorization':'Bearer invalid'}).status_code==401


def test_picker_api_returns_actionable_error(tmp_path,monkeypatch):
    client=TestClient(create_api(tmp_path/'data'))
    sid=client.post('/api/sessions').json()['id']
    def invalid(*args):raise ValueError('Seleccione la carpeta que termina en .gdb.')
    monkeypatch.setattr(picker,'choose_geodatabase',invalid)
    response=client.post(f'/api/sessions/{sid}/metadata/pick-geodatabase',json={'kind':'gdb'})
    assert response.status_code==422 and '.gdb' in response.json()['detail']
