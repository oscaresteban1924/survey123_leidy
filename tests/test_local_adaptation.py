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
    assert checks['MANZANA']['traceability']['applicability'] == 'No aplica, con justificación'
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
