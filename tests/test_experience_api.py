from auth_client import TestClient
import io
import zipfile
from survey_ginf.arcgis_service import ArcGISUnavailable
from survey_ginf.web_api import create_api
from test_deep_audit import release_fixture


def test_download_only_current_verified_form(tmp_path):
    _, candidate = release_fixture(tmp_path)
    app = create_api(tmp_path / 'web')
    state = app.state.session_store.create()
    state.release_candidate = candidate.directory
    state.release_id = candidate.release_id
    with TestClient(app) as client:
        base = f'/api/sessions/{state.id}/arcgis/release'
        response = client.get(f'{base}/{candidate.release_id}/form')
        assert response.status_code == 200, response.text
        assert response.headers['content-type'] == 'application/zip'
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            prefix = candidate.directory.name + '/'
            assert archive.read(prefix + 'form/standardized.xlsx') == (candidate.directory / 'form/standardized.xlsx').read_bytes()
            assert prefix + 'EXPEDIENTE_DISTRITAL/CONTROL_DISTRITAL.json' in archive.namelist()
        assert client.get(f'{base}/wrong-id/form').status_code == 409
        (candidate.directory / 'form/standardized.xlsx').write_bytes(b'changed')
        assert client.get(f'{base}/{candidate.release_id}/form').status_code == 409


def test_missing_arcgis_has_actionable_message(tmp_path, monkeypatch):
    app = create_api(tmp_path / 'web')
    state = app.state.session_store.create()
    def unavailable(*args, **kwargs):
        raise ArcGISUnavailable('SDK unavailable')
    monkeypatch.setattr(state.arcgis, 'connect', unavailable)
    with TestClient(app) as client:
        response = client.post(f'/api/sessions/{state.id}/arcgis/connect', json={'profile': 'test'})
        assert response.status_code == 503
        assert 'Instala o habilita ArcGIS API for Python' in response.json()['detail']
