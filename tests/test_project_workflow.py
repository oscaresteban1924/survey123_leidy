import io
import zipfile
import pytest
from openpyxl import Workbook, load_workbook
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.survey_project import unpack_project, dependencies
from survey_ginf.local_adaptation import adapt
from survey_ginf.version_validation import validate_responses


def book():
    wb=Workbook(); ws=wb.active; ws.title='survey'
    ws.append(['type','name','label','required','relevant','constraint'])
    ws.append(['integer','age','Edad','yes','','. >= 0 and . <= 120'])
    ws.append(['select_one states','state','Estado','yes','',''])
    ws.append(['text','detail','Detalle','yes',"${state} = 'bad'",''])
    cs=wb.create_sheet('choices');cs.append(['list_name','name','label']);cs.append(['states','good','Bueno']);cs.append(['states','bad','Malo'])
    stream=io.BytesIO();wb.save(stream);return stream.getvalue()


def test_project_assets_and_paths():
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:
        archive.writestr('project/form.xlsx',book());archive.writestr('project/media/photo.png',b'image');archive.writestr('project/scripts/check.js',b'not executed')
    form,assets,name=unpack_project(data.getvalue())
    assert form==book() or load_workbook(io.BytesIO(form))['survey']['B2'].value=='age'
    assert assets['scripts/check.js']==b'not executed'
    assert name=='form.xlsx'
    unsafe=io.BytesIO()
    with zipfile.ZipFile(unsafe,'w') as archive: archive.writestr('../bad.txt',b'x')
    with pytest.raises(ValueError): unpack_project(unsafe.getvalue())


def test_guided_rules_add_headers_without_losing_cells():
    original=book()
    changed,report=adapt(original,[],[{'name':'detail','mode':'greater','parent':'age','value':'18','required':False}])
    wb=load_workbook(io.BytesIO(changed)); rows=list(wb['survey'].values)
    assert rows[3][4]=='${age} > 18' and rows[3][3]=='no'
    assert rows[1][5]=='. >= 0 and . <= 120'
    source=Workbook(); ws=source.active;ws.title='survey';ws.append(['type','name','label']);ws.append(['begin repeat','people','Personas']);ws.append(['text','person','Nombre']);ws.append(['end repeat','',''])
    data=io.BytesIO();source.save(data)
    changed,_=adapt(data.getvalue(),[],[{'name':'people','repeat_count':3},{'name':'person','required':True}])
    wb=load_workbook(io.BytesIO(changed)); rows=list(wb['survey'].values)
    assert rows[0][3:] == ('repeat_count','required')
    assert rows[1][3]=='3' and rows[2][4]=='yes'
    with pytest.raises(ValueError): adapt(original,[],[{'name':'age','mode':'equals','parent':'detail','value':'x'}])


def test_response_validation_required_visibility_options_range_and_unknown():
    result=validate_responses(book(),b'age,state,detail\n30,good,\n121,bad,\n20,invalid,x', 'test.csv')
    assert result['errors']==3, result
    assert {f['field'] for f in result['findings']}=={'age','state','detail'}
    assert validate_responses(book(),b'age,state,detail\n30,good,','test.csv')['errors']==0
    with pytest.raises(ValueError): validate_responses(book(),b'age,age\n1,2','test.csv')


def test_decision_is_bound_to_latest_report_and_version(tmp_path):
    app=create_api(tmp_path); state=app.state.session_store.create()
    base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        source=client.post(base+'/adaptations',files={'file':('form.xlsx',book())}).json()
        output=client.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Ana'}).json()
        key='adapt_'+source['id']+'_'+output['id']; endpoint=base+'/version-work/'+key
        bad=client.post(endpoint+'/responses',files={'file':('answers.csv',b'age,state,detail\n200,bad,')}).json()
        decision=dict(reviewer='Revisor',role='Supervisor',decision='accept',note='Se revisaron las pruebas reales y los pendientes.',evidence_reference='ACTA-123',manual_checks_confirmed=True,report_id=bad['id'])
        assert client.post(endpoint+'/review',json=decision).status_code==409
        good=client.post(endpoint+'/responses',files={'file':('answers.csv',b'age,state,detail\n20,good,')}).json()
        decision['report_id']=good['id']
        assert client.post(endpoint+'/review',json=decision|{'reviewer':' ana '}).status_code==409
        response=client.post(endpoint+'/review',json=decision);assert response.status_code==200,response.text
        assert client.get(endpoint).json()['decision_current'] is True
        client.post(endpoint+'/responses',files={'file':('answers.csv',b'age,state,detail\n21,good,')})
        assert client.get(endpoint).json()['decision_current'] is False
        new=client.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Ana'}).json()
        assert client.get(base+'/version-work/adapt_'+source['id']+'_'+new['id']).json()['events']==[]
        assert len(client.get(base+'/projects').json()['items'])==2


def test_complete_project_roundtrip_missing_assets_and_continuation(tmp_path):
    wb=load_workbook(io.BytesIO(book())); ws=wb['survey'];ws.append(['select_one_from_file places.csv','place','Lugar','','',''])
    stream=io.BytesIO();wb.save(stream)
    project=io.BytesIO()
    with zipfile.ZipFile(project,'w') as archive:
        archive.writestr('survey/form.xlsx',stream.getvalue());archive.writestr('survey/media/places.csv',b'name,label\na,Lugar A')
        archive.writestr('survey/resources/readme.txt',b'keep this file')
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        missing=client.post(base+'/adaptations',files={'file':('form.xlsx',stream.getvalue())}).json()
        assert missing['dependencies']['missing']==['media/places.csv']
        source=client.post(base+'/adaptations',files={'file':('project.zip',project.getvalue())}).json()
        assert source['dependencies']['missing']==[]
        output=client.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Ana'}).json()
        downloaded=client.get(base+'/adaptations/'+source['id']+'/'+output['id']+'/download').content
        _,assets,_=unpack_project(downloaded)
        assert assets['resources/readme.txt']==b'keep this file'
        key='adapt_'+source['id']+'_'+output['id']
        copy=client.post(base+'/version-work/'+key+'/copy').json()
        assert copy['parent_version']==key
        assert any(f['name']=='resources/readme.txt' for f in copy['dependencies']['files'])
        output2=client.post(base+'/adaptations/'+copy['id'],json={'changes':[],'prepared_by':'Ana'}).json()
        assert output2['parent_version']==key
        assert output2['project_id']==output['project_id']


def test_validation_leaves_unsupported_expressions_pending_and_detects_tampered_responses(tmp_path):
    wb=load_workbook(io.BytesIO(book()));wb['survey']['E4']="selected(${state}, 'bad')"
    stream=io.BytesIO();wb.save(stream)
    result=validate_responses(stream.getvalue(),b'age,state,detail\n20,good,','test.csv')
    assert result['status']=='REVISION_MANUAL' and result['pending']
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        source=client.post(base+'/adaptations',files={'file':('form.xlsx',book())}).json()
        version=client.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Ana'}).json()
        key='adapt_'+source['id']+'_'+version['id'];route=base+'/version-work/'+key
        record=client.post(route+'/responses',files={'file':('test.csv',b'age,state,detail\n20,good,')}).json()
        (state.root/'version_work'/key/record['id']/'responses.bin').write_bytes(b'changed')
        state_response=client.get(route).json()
        assert state_response['warnings'] and state_response['events']==[]
