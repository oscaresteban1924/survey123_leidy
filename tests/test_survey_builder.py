import hashlib
import io
import json
import zipfile

import pytest
from auth_client import TestClient
from openpyxl import load_workbook

from survey_ginf.survey_builder import SurveyDesign, assess, build_pilot
from survey_ginf.territory import TerritoryResolver
from survey_ginf.web_api import create_api


def design(**changes):
    values = dict(title='Visitas comunitarias', purpose='Priorizar mantenimiento', author='Ana', accuracy=5,
                  accuracy_reason='Precisión requerida por el proyecto', manzana_reason='No corresponde a esta unidad de observación',
                  questions=[dict(id='q_estado', label='Estado del barrio', kind='select_one', choices=['Bueno', 'Malo']),
                             dict(id='q_detalle', label='=Detalle', show_if='q_estado', show_value=2),
                             dict(id='q_cantidad', label='Cantidad', kind='integer', minimum=1, maximum=10)])
    return SurveyDesign(**(values | changes))


@pytest.mark.parametrize('change,code', [({'audience': 'public'}, 'PRIVATE'), ({'accuracy': None}, 'ACCURACY'),
                                       ({'manzana_reason': ''}, 'MANZANA'), ({'purpose': ''}, 'PROJECT'),
                                       ({'questions': []}, 'QUESTIONS')])
def test_cannot_bypass_prospective_requirements(tmp_path, change, code):
    d = design(**change)
    assert any(c['code'] == code and c['status'] == 'BLOCK' for c in assess(d)['checks'])
    with pytest.raises(ValueError):
        build_pilot(d, tmp_path)
    assert not list(tmp_path.iterdir())


def test_conditional_order_and_invalid_choices_are_blocked():
    d = design()
    d.questions.reverse()
    assert not assess(d)['can_export']
    d = design()
    d.questions[0].choices = ['Sí', ' sí ']
    assert not assess(d)['can_export']
    d = design()
    d.questions[2].minimum = 15
    assert not assess(d)['can_export']


@pytest.mark.parametrize('target', ['MOBILE', 'WEB', 'HYBRID'])
def test_generated_form_contains_protected_controls_and_real_questions(tmp_path, target):
    result = build_pilot(design(capture_target=target), tmp_path)
    assert result['assessment']['can_export']
    assert result['assessment']['production_ready'] is False
    directory = tmp_path / result['id']
    wb = load_workbook(directory / 'encuesta.xlsx')
    headers = [c.value for c in wb['survey'][1]]
    records = {row[headers.index('name')]: dict(zip(headers, row)) for row in list(wb['survey'].values)[1:]}
    assert records['ubicacion_gps']['required'] == 'yes'
    assert records['ubicacion_gps']['readonly'] == 'yes'
    assert 'horizontalAccuracy' in records['ubicacion_gps']['constraint']
    assert records['cod_com']['calculation'] == '${comuna}'
    assert records['cod_bar']['calculation'].startswith("if(${comuna}=")
    assert records['coord_x']['calculation'] != "''"
    assert records['coord_y']['calculation'] != "''"
    assert records['q_detalle']['relevant'] == "${q_estado} = 'o2'"
    assert records['q_cantidad']['constraint'] == '. >= 1 and . <= 10'
    assert records['q_detalle']['label'] == '=Detalle'
    assert records['observ']['type'] == 'text'
    assert all(cell.data_type != 'f' for tab in wb for row in tab for cell in row)
    t = TerritoryResolver()
    options = list(wb['choices'].values)[1:]
    for b in t.barrios:
        if b['comuna_code']:
            assert (f"barrios_{b['comuna_code']}", b['code'], b['name']) in options
    wb.close()
    with zipfile.ZipFile(directory / 'piloto.zip') as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert any(name.startswith('scripts/') for name in manifest)
        assert 'EXPEDIENTE_DISTRITAL/METADATOS_BORRADOR.xml' in manifest
        plan = json.loads(archive.read('EXPEDIENTE_DISTRITAL/PLAN_DE_ENTREGA.json'))
        assert plan['aprobacion_automatica'] is False
        assert plan['objetivo'] == 'Priorizar mantenimiento'
        assert all(hashlib.sha256(archive.read(name)).hexdigest() == digest for name, digest in manifest.items())


def test_draft_recovery_conflict_and_package_integrity(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/designer'
    payload = design().model_dump()
    with TestClient(app) as client:
        assert client.get(base).json()['revision'] == 0
        assert client.put(base, json=payload).json()['revision'] == 1
        assert client.put(base, json=payload).status_code == 409
        response = client.post(base + '/build', json=payload)
        assert response.status_code == 200, response.text
        result = response.json()
        download = base + '/' + result['id'] + '/download'
        assert client.get(download).status_code == 200
        assert client.get(base).json()['bundle']['id'] == result['id']
    # A new app instance recovers the saved design and matching bundle.
    with TestClient(create_api(tmp_path)) as client:
        assert client.get(base).json()['design']['title'] == payload['title']
        archive = state.root / 'survey_pilots' / result['id'] / 'piloto.zip'
        archive.write_bytes(b'changed')
        assert client.get(download).status_code == 409
        assert client.get(base + '/not-a-package/download').status_code == 404


def test_validation_rejects_reserved_ids_and_nonfinite_values(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/designer'
    payload = design().model_dump()
    payload['questions'][0]['id'] = 'cod_com'
    with TestClient(app) as client:
        assert client.post(base + '/build', json=payload).status_code == 422
        assert client.put(base, json=payload).status_code == 422


def test_strict_adaptation_blocks_incomplete_coordinates(tmp_path):
    from test_deep_audit import release_fixture
    from survey_ginf.release import build_release_candidate, approve_release_candidate
    service, _ = release_fixture(tmp_path)
    candidate = build_release_candidate(service, 'src1', TerritoryResolver(), tmp_path / 'strict',
                                        use_js_projection=False, strict_prospective=True,
                                        gps_accuracy_threshold=5, gps_accuracy_block=True)
    assert candidate.status == 'BLOCKED'
    assert any('coord_x' in b for b in candidate.blockers)
    repeated = build_release_candidate(service, 'src1', TerritoryResolver(), tmp_path / 'strict',
                                       use_js_projection=False, strict_prospective=True,
                                       gps_accuracy_threshold=5, gps_accuracy_block=True)
    assert repeated.release_id == candidate.release_id
    assert repeated.blockers == candidate.blockers
    with pytest.raises(Exception):
        approve_release_candidate(candidate.directory, approver='bob', note='Cannot approve missing X/Y')


def test_personal_questions_cannot_replace_automatic_metadata(tmp_path):
    d = design(questions=[{'id': 'q_usuario', 'kind': 'text', 'label': 'Dispositivo fecha observaciones manzana'},
                          {'id': 'q_opcion', 'kind': 'select_one', 'label': 'Barrio preferido', 'choices': ['Otro', 'Ninguno']}])
    result = build_pilot(d, tmp_path)
    assert result['assessment']['can_export']
    assert not result['assessment']['production_ready']
    assert (tmp_path / result['id'] / 'requisitos.html').exists()


def test_illegal_workbook_characters_are_validation_errors():
    with pytest.raises(ValueError, match='caracteres de control'):
        design(title='Invalid\x00text')
