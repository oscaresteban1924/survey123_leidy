import pytest
from auth_client import TestClient
from survey_ginf.web_api import create_api
from test_project_extensions import setup


def test_guidance_is_derived_and_acceptance_tracks_latest_evidence(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base)
        plan=client.get(endpoint+'/guidance').json()
        assert {'required:age','constraint:age','relevant:detail','send'} <= {c['id'] for c in plan['cases']}
        report=client.post(endpoint+'/responses',files={'file':('responses.csv',b'age,state,detail\n20,good,')}).json()
        decision=dict(reviewer='Revisor',role='Supervisor',decision='accept',note='Revisión declarada para comprobar el flujo.',evidence_reference='ACTA-prueba',manual_checks_confirmed=True,report_id=report['id'])
        assert client.post(endpoint+'/review',json=decision).status_code==200
        evidence=dict(case_id='required:age',reviewer='Ana',environment='Survey123, dispositivo de prueba',outcome='changes_required',observations='La respuesta vacía produjo un resultado inesperado.',evidence_reference='REGISTRO-001')
        bad=client.post(endpoint+'/field-tests',json=evidence).json()
        assert not client.get(endpoint).json()['decision_current']
        assert client.post(endpoint+'/review',json=decision|{'guidance_id':bad['id']}).status_code==409
        good=client.post(endpoint+'/field-tests',json=evidence|{'outcome':'tested'}).json()
        assert good['independently_verified'] is False
        assert client.post(endpoint+'/review',json=decision|{'guidance_id':bad['id']}).status_code==409
        assert client.post(endpoint+'/review',json=decision|{'guidance_id':good['id']}).status_code==200
        assert client.get(endpoint).json()['decision_current']
        assert client.post(endpoint+'/field-tests',json=evidence|{'case_id':'invented'}).status_code==422


def test_requirements_need_sources_evidence_and_concurrency_check(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base)
        requirement=dict(code='R1',title='Requisito de prueba',source='Documento de prueba',document_version='1',section='2',responsible='Supervisor',applicable=True)
        saved=client.post(endpoint+'/requirements',json=requirement);assert saved.status_code==200,saved.text
        assert saved.json()['status']=='Pendiente de evidencia'
        assert client.get(endpoint).json()['guidance_blocked']
        assert client.post(endpoint+'/requirements',json=requirement).status_code==409
        revision=requirement|dict(previous_id=saved.json()['id'],evidence_reference='Acta de prueba')
        updated=client.post(endpoint+'/requirements',json=revision).json()
        assert updated['status']=='Requiere revisión institucional'
        assert not client.get(endpoint).json()['guidance_blocked']
        assert len(client.get(endpoint+'/guidance').json()['requirements'])==1
        assert client.post(endpoint+'/requirements',json=requirement|{'code':'R2','applicable':False}).status_code==422
        assert client.post(endpoint+'/requirements',json=requirement|{'code':'R2','applicable':False,'justification':'No aplica según el alcance documentado.'}).status_code==200
        assert client.post(endpoint+'/requirements',json=requirement|{'code':'R3','source':''}).status_code==422


def test_error_jump_uses_physical_row_not_page_arithmetic(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base)
        report=client.post(endpoint+'/responses',files={'file':('responses.csv',b'age,state,detail\n20,good,\n\n\n200,bad,')}).json()
        url=endpoint+'/responses/'+report['id']+'/table'
        table=client.get(url+'?row=5&limit=1').json()
        assert table['offset']==1 and table['rows'][0]['row']==5
        assert client.get(url+'?row=3').status_code==404
