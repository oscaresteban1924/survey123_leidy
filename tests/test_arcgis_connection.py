from types import SimpleNamespace
from auth_client import TestClient
from survey_ginf.arcgis_service import Survey123Service
from survey_ginf.web_api import create_api


def test_listing_uses_only_metadata():
    calls = []
    class Manager:
        @property
        def surveys(self):
            raise AssertionError("Related feature services must not be opened")
    service = Survey123Service()
    service.manager = Manager()
    def search(**kwargs):
        calls.append(kwargs)
        return [dict(id="abc", title="Encuesta", owner="owner", typeKeywords=["Survey123"])]
    service.gis = SimpleNamespace(users=SimpleNamespace(me=SimpleNamespace(username="owner")),
                                  content=SimpleNamespace(search=search))
    assert service.list_surveys()[0].item_id == "abc"
    assert 'owner:"owner"' in calls[0]["query"]


def test_connection_failure_diagnostic_does_not_store_secrets(tmp_path, monkeypatch):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    def fail(*args, **kwargs):
        raise RuntimeError("invalid credentials password=SECRET_TEST token=SECRET_TOKEN")
    monkeypatch.setattr(state.arcgis, "connect", fail)
    with TestClient(app) as client:
        response = client.post(f"/api/sessions/{state.id}/arcgis/connect", json={"username":"u", "password":"SECRET_TEST"})
    assert response.status_code == 502
    assert "rechazó las credenciales" in response.json()["detail"]
    report = next((tmp_path / "diagnosticos").glob("*.json")).read_text()
    assert "authentication" in report
    assert "SECRET" not in report + response.text
    assert state.arcgis.gis is None


def test_list_failure_is_distinguished_from_login(tmp_path, monkeypatch):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    monkeypatch.setattr(state.arcgis, "connect", lambda *a, **k: "user")
    def fail():
        raise RuntimeError("restricted service")
    monkeypatch.setattr(state.arcgis, "list_surveys", fail)
    with TestClient(app) as client:
        response = client.post(f"/api/sessions/{state.id}/arcgis/connect", json={"profile":"test"})
    assert response.status_code == 502
    assert "aceptó el inicio" in response.json()["detail"]
    assert state.surveys == []
