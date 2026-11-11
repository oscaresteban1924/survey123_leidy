from types import SimpleNamespace as NS
from pathlib import Path
import pytest
from openpyxl import load_workbook
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.survey_responses import download_responses

FORM = "a" * 32
OTHER = "b" * 32


class Layer:
    def __init__(self, count=501, geometry=True, incomplete=False):
        self.count, self.incomplete = count, incomplete
        self.calls = []
        self.properties = dict(id=0, name="Respuestas", objectIdField="OBJECTID",
                               fields=[{"name": n} for n in ["OBJECTID", "GlobalID", "parentglobalid", "respuesta"]],
                               relationships=[{"id": 1, "relatedTableId": 1}])
        if geometry:
            self.properties["geometryType"] = "esriGeometryPoint"

    def query(self, **kw):
        self.calls.append(kw)
        if kw.get("return_ids_only"):
            return dict(objectIds=list(range(self.count)), objectIdFieldName="OBJECTID")
        ids = list(map(int, kw["object_ids"].split(",")))
        if self.incomplete:
            ids = ids[:-1]
        return NS(features=[NS(attributes=dict(OBJECTID=i, GlobalID=f"g{i}", parentglobalid="parent", respuesta="=1+1"), geometry={"x": -75.57, "y": 6.24}) for i in ids])


def service_for(layer, repeats=None):
    source = NS(id="service", layers=[layer], tables=repeats or [])
    form = NS(type="Form", title="Encuesta de prueba", related_items=lambda *a, **k: [source])
    return NS(_require=lambda: None, gis=NS(content=NS(get=lambda _id: form)))


def test_paginated_responses_and_repeat_links_preserved(tmp_path):
    layer = Layer()
    path, source = download_responses(service_for(layer, [Layer(2, False)]), FORM, tmp_path)
    wb = load_workbook(path)
    assert len(wb.sheetnames) == 2
    sheet = wb.worksheets[0]
    assert sheet.max_row == 502
    assert sheet['D2'].data_type == 's'  # Untrusted replies cannot become formulas.
    assert sheet['E2'].value == -75.57
    assert wb.worksheets[1]['C2'].value == 'parent'
    assert source['records'] == 503
    assert len(layer.calls) == 3
    assert layer.calls[1]['out_sr'] == 4326


@pytest.mark.parametrize('count,incomplete,message', [(2, True, 'incompletos'), (0, False, 'no tiene respuestas')])
def test_refuses_partial_or_empty_download(tmp_path, count, incomplete, message):
    with pytest.raises(ValueError, match=message):
        download_responses(service_for(Layer(count, incomplete=incomplete)), FORM, tmp_path)


def test_no_silent_conversion_of_polygons(tmp_path):
    layer = Layer(1)
    layer.properties['geometryType'] = 'esriGeometryPolygon'
    with pytest.raises(ValueError, match='líneas o polígonos'):
        download_responses(service_for(layer), FORM, tmp_path)


def test_import_enters_normal_pipeline_and_prevents_duplicates(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    state.arcgis_user = 'user'
    state.arcgis = service_for(Layer(2))
    state.surveys = [{'id': FORM}]
    with TestClient(app) as client:
        base = f'/api/sessions/{state.id}'
        response = client.post(base+'/arcgis/import-responses', json={'survey_ids':[FORM]})
        assert response.status_code == 200, response.text
        files = client.get(base).json()['files']
        assert len(files) == 1
        assert files[0]['survey_source']['records'] == 2
        analysis = client.post(base+'/analyze')
        assert analysis.status_code == 200, analysis.text
        assert analysis.json()['structures']
        assert client.post(base+'/arcgis/import-responses', json={'survey_ids':[FORM]}).status_code == 409


def test_failed_second_form_never_registers_partial_batch(tmp_path, monkeypatch):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    state.arcgis_user = 'user'
    state.arcgis = service_for(Layer(2))
    state.surveys = [{'id': FORM}, {'id': OTHER}]
    def download(service, survey_id, directory):
        if survey_id == OTHER:
            raise ValueError('Formulario inaccesible')
        return download_responses(service, survey_id, directory)
    monkeypatch.setattr('survey_ginf.survey_import_api.download_responses', download)
    with TestClient(app) as client:
        result = client.post(f'/api/sessions/{state.id}/arcgis/import-responses', json={'survey_ids':[FORM, OTHER]})
    assert result.status_code == 400
    assert not state.files
    assert not state.importing_responses


def test_repeats_are_separate_inputs_and_provenance_survives_restart(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    state.arcgis_user = 'user'
    state.arcgis = service_for(Layer(2), [Layer(3, False)])
    state.surveys = [{'id': FORM}]
    with TestClient(app) as client:
        result = client.post(f'/api/sessions/{state.id}/arcgis/import-responses', json={'survey_ids':[FORM]})
        assert result.status_code == 200, result.text
    assert len(state.files) == 2
    assert sorted(i['survey_source']['imported_table']['records'] for i in state.file_info.values()) == [2, 3]
    restored = create_api(tmp_path).state.session_store.get(state.id)
    assert len(restored.files) == 2
    assert all(i['survey_source']['survey_id'] == FORM for i in restored.file_info.values())


def test_unconnected_or_unlisted_forms_rejected(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    with TestClient(app) as client:
        url = f'/api/sessions/{state.id}/arcgis/import-responses'
        assert client.post(url, json={'survey_ids':[FORM]}).status_code == 409
        state.arcgis_user = 'user'
        assert client.post(url, json={'survey_ids':[FORM]}).status_code == 400
