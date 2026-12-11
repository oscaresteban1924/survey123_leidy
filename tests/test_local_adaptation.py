import io
import zipfile
import pytest
from openpyxl import Workbook, load_workbook
from auth_client import TestClient
from survey_ginf.local_adaptation import inspect, adapt
from survey_ginf.web_api import create_api
from survey_ginf.survey_builder import SurveyDesign, assess


def workbook():
    wb = Workbook(); ws = wb.active; ws.title = 'survey'
    ws.append(['type', 'name', 'label', 'calculation', 'relevant'])
    ws.append(['begin group', 'group', 'Visita', '', ''])
    ws.append(['begin repeat', 'people', 'Personas', '', ''])
    ws.append(['integer', 'age', 'Edad', '', ''])
    ws.append(['calculate', 'double_age', '', '${age} * 2', ''])
    ws.append(['select_one_from_file places.csv', 'place', 'Lugar', '', '${age} > 18'])
    ws.append(['end repeat', '', '', '', ''])
    ws.append(['end group', '', '', '', ''])
    result = io.BytesIO(); wb.save(result)
    with zipfile.ZipFile(result, 'a') as archive:
        archive.writestr('custom/preserved.xml', '<original>unchanged</original>')
    return result.getvalue()


def test_preserves_complex_semantics_and_all_other_zip_members():
    data = workbook()
    report = inspect(data)
    assert report['features'] == dict(groups=1, repeats=1, calculations=1, external_lists=1)
    output, changes = adapt(data, [{'sheet':'survey','cell':'C4','value':'Edad en años <cumplidos>'}])
    with zipfile.ZipFile(io.BytesIO(data)) as original, zipfile.ZipFile(io.BytesIO(output)) as changed:
        assert original.namelist() == changed.namelist()
        for name in original.namelist():
            if name != 'xl/worksheets/sheet1.xml':
                assert original.read(name) == changed.read(name)
    wb = load_workbook(io.BytesIO(output))
    assert wb['survey']['C4'].value == 'Edad en años <cumplidos>'
    assert wb['survey']['D5'].value == '${age} * 2'
    assert wb['survey']['E6'].value == '${age} > 18'
    assert changes['changes'][0]['before'] == 'Edad'
    with pytest.raises(ValueError):
        adapt(data, [{'sheet':'survey','cell':'D5','value':'0'}])


def test_adaptation_api_exports_version_and_rejects_tampering(tmp_path):
    app = create_api(tmp_path); state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/adaptations'
    with TestClient(app) as client:
        imported = client.post(base, files={'file':('form.xlsx',workbook())})
        assert imported.status_code == 200, imported.text
        record = imported.json()
        response = client.post(base+'/'+record['id'], json={'changes':[{'sheet':'survey','cell':'C4','value':'Edad actual'}]})
        assert response.status_code == 200, response.text
        version = response.json()['id']
        url = base+'/'+record['id']+'/'+version+'/download'
        assert client.get(url).status_code == 200
        (state.root/'adaptations'/record['id']/(version+'.zip')).write_bytes(b'changed')
        assert client.get(url).status_code == 409
        (state.root/'adaptations'/record['id']/'original.xlsx').write_bytes(b'changed')
        assert client.post(base+'/'+record['id'],json={'changes':[]}).status_code == 409


def test_traceability_does_not_label_editor_rules_as_district_requirements():
    checks = {c['code']:c for c in assess(SurveyDesign(manzana_reason='Observación sin unidad catastral'))['checks']}
    assert checks['MANZANA']['traceability']['applicability'] == 'Consulta espacial: manzana o excepción rural verificada'
    assert checks['SUPERVISOR']['traceability']['section'].startswith('10.4')
    assert checks['QUESTIONS']['traceability']['source'] is None


def test_exportable_design_does_not_certify_district_delivery():
    from scripts.build_connect_validation import validation_design
    result = assess(validation_design())
    assert result['can_export']
    assert result['production_ready'] is False
    checks = {c['code']: c for c in result['checks']}
    for code in ('DELIVERY', 'DELIVERY_STRUCTURE', 'DELIVERY_METADATA', 'DELIVERY_QUALITY'):
        assert checks[code]['status'] == 'PENDING'
        assert checks[code]['traceability']['source'].endswith('_V4.docx')
        assert '#page=' not in checks[code]['traceability']['source']
    assert 'ISO 19115/19139' in checks['DELIVERY_METADATA']['action']
    assert 'ObjectID' in checks['DELIVERY_STRUCTURE']['action']


def test_arcgis_working_copy_preserves_assets_and_requires_listed_form(tmp_path, monkeypatch):
    from survey_ginf.arcgis_service import Survey123Service
    package = io.BytesIO()
    with zipfile.ZipFile(package, 'w') as archive:
        archive.writestr('form.xlsx', workbook())
        archive.writestr('media/places.csv', 'name,label\n1,Centro')
    calls = []
    def download(service, identifier):
        calls.append(identifier)
        return package.getvalue()
    monkeypatch.setattr(Survey123Service, 'download_editable_project', download)
    app = create_api(tmp_path); state = app.state.session_store.create()
    identifier = 'a' * 32
    url = f'/api/sessions/{state.id}/arcgis/forms/{identifier}/adapt'
    with TestClient(app) as client:
        assert client.post(url).status_code == 409
        state.arcgis_user = 'ana'
        assert client.post(url).status_code == 404
        assert not calls
        state.surveys = [{'id': identifier}]
        response = client.post(url)
        assert response.status_code == 200, response.text
        folder = state.root / 'adaptations' / response.json()['adaptationId']
        assert (folder / 'original.xlsx').read_bytes() == workbook_bytes_from(package.getvalue())
        assert (folder / 'project.bin').read_bytes() == package.getvalue()
        inspected = __import__('json').loads((folder / 'inspection.json').read_text())
        assert inspected['dependencies']['missing'] == []
        assert calls == [identifier]
        monkeypatch.setattr(Survey123Service, 'download_editable_project', lambda *args: b'invalid zip')
        assert client.post(url).status_code == 422
        assert len(list(folder.parent.iterdir())) == 1


def workbook_bytes_from(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read('form.xlsx')


def test_download_editable_project_is_read_only_and_bounded(tmp_path):
    from types import SimpleNamespace
    from survey_ginf.arcgis_service import Survey123Service
    service = Survey123Service()
    class Source:
        def download(self, save_path, file_name):
            target = __import__('pathlib').Path(save_path) / file_name
            target.write_bytes(b'project')
            return str(target)
    service._source_item = lambda identifier: Source()
    assert service.download_editable_project('a' * 32) == b'project'
    service._source_item = lambda identifier: SimpleNamespace(download=lambda **kwargs: str(tmp_path / 'outside.zip'))
    with pytest.raises(ValueError, match='ruta'):
        service.download_editable_project('a' * 32)
