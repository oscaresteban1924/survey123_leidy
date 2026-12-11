from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.survey_builder import SurveyDesign, Question, question_relevance


def test_corrupt_draft_recovers_history_and_rejects_stale_writer(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/designer'
    with TestClient(app) as client:
        assert client.put(base, json=SurveyDesign(title='Original').model_dump()).status_code == 200
        (state.root / 'survey_design.json').write_text('{', encoding='utf-8')
        saved = client.get(base).json()
        assert saved['design']['title'] == 'Original'
        assert saved['revision'] == 2 and saved['warnings']
        assert list(state.root.glob('survey_design.damaged-*.json'))[0].read_text() == '{'
        assert client.put(base+'?revision=1', json=SurveyDesign(title='Stale').model_dump()).status_code == 409
        assert client.put(base+'?revision=2', json=SurveyDesign(title='Recovered').model_dump()).status_code == 200
        assert len(client.get(base+'/history').json()) == 3


def test_no_backup_preserves_corrupt_file_and_opens_empty_draft(tmp_path):
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    (state.root / 'survey_design.json').write_text('null', encoding='utf-8')
    with TestClient(app) as client:
        response = client.get(f'/api/sessions/{state.id}/designer')
        assert response.status_code == 200
        assert response.json()['design']['title'] == ''
        assert len(response.json()['warnings']) == 2


def test_relevance_includes_all_ancestors():
    a = Question(id='q_a', kind='select_one', choices=['Sí','No'])
    b = Question(id='q_b', kind='select_one', choices=['Sí','No'], show_if='q_a', show_value=1)
    c = Question(id='q_c', show_if='q_b', show_value=2)
    assert question_relevance(c, [a,b,c]) == "${q_b} = 'o2' and ${q_a} = 'o1'"


def test_library_and_evidence_are_bound_to_exact_bundle(tmp_path):
    import hashlib
    import json
    from survey_ginf.survey_builder import build_pilot
    app = create_api(tmp_path)
    state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/designer'
    design = SurveyDesign(title='Campo', purpose='Prueba', author='Ana', accuracy=5, accuracy_reason='Prueba',
                          manzana_reason='No aplica', questions=[Question(id='q_a', label='Estado')])
    with TestClient(app) as client:
        saved = client.post(base+'/library', json=design.model_dump()).json()
        assert client.get(base+'/library').json()['items'][0]['id'] == saved['id']
        bundle = build_pilot(design, state.root / 'survey_pilots')
        endpoint = base+'/'+bundle['id']+'/evidence'
        response = client.post(endpoint, params={'reviewer':'Revisor', 'device':'Dispositivo de prueba',
            'observations':'Pendiente autorización', 'outcome':'tested', 'case_id':'logic'}, files={'file':('prueba.csv',b'a,b\n1,2')})
        assert response.status_code == 200, response.text
        record = response.json()
        assert record['case_id'] == 'logic'
        assert record['bundle_sha256'] == bundle['sha256']
        assert record['sha256'] == hashlib.sha256(b'a,b\n1,2').hexdigest()
        dossier = client.get(endpoint).json()
        assert len(dossier['test_cases']) == 8
        assert dossier['production_ready'] is False
        assert dossier['records'][0]['integrity_ok'] is True
        assert client.get(endpoint+'/'+record['id']).content == b'a,b\n1,2'
        path = state.root / 'survey_pilots' / bundle['id'] / 'evidence' / record['id'] / 'attachment'
        path.write_bytes(b'changed')
        assert client.get(endpoint).json()['records'][0]['integrity_ok'] is False
        assert client.get(endpoint+'/'+record['id']).status_code == 409


def test_xlsform_import_preserves_basic_conditions_and_refuses_unsupported_semantics():
    import io
    from openpyxl import Workbook
    from survey_ginf.design_import import import_xlsform
    import pytest
    wb = Workbook(); ws = wb.active; ws.title = 'survey'
    ws.append(['type','name','label','required','relevant'])
    ws.append(['select_one states','state','Estado','yes',''])
    ws.append(['text','detail','Detalle','',"${state} = 'bad'"])
    cs = wb.create_sheet('choices'); cs.append(['list_name','name','label'])
    cs.append(['states','good','Bueno']); cs.append(['states','bad','Malo'])
    output = io.BytesIO(); wb.save(output)
    design = import_xlsform(output.getvalue())
    assert design.questions[0].choice_codes == ['good', 'bad']
    assert design.questions[1].show_if == 'q_import_1'
    assert design.questions[1].show_value == 2
    assert design.questions[1].required is False
    ws.cell(1,6,'calculation'); ws.cell(3,6,'1+1')
    output = io.BytesIO(); wb.save(output)
    with pytest.raises(ValueError, match='calculation'):
        import_xlsform(output.getvalue())
