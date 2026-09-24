import io
import json
import zipfile
import pytest
from openpyxl import Workbook, load_workbook
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.project_extensions import export_backup, inspect_backup
from survey_ginf.repeat_validation import validate_relations
from survey_ginf.version_compare import compare
from test_project_workflow import book


def setup(client, base, workbook=None):
    source=client.post(base+'/adaptations',files={'file':('form.xlsx',workbook or book())}).json()
    output=client.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Ana'}).json()
    endpoint=base+'/version-work/adapt_'+source['id']+'_'+output['id']
    return source,output,endpoint


def repeat_book():
    wb=Workbook();ws=wb.active;ws.title='survey'
    ws.append(['type','name','label','repeat_count','relevant'])
    ws.append(['text','globalid','ID','',''])
    ws.append(['integer','number','Cantidad','',''])
    ws.append(['begin repeat','people','Personas','${number}',''])
    ws.append(['text','person','Nombre','',''])
    ws.append(['begin repeat','visits','Visitas','1',''])
    ws.append(['text','visit','Visita','',''])
    ws.append(['end repeat','','','','']);ws.append(['end repeat','','','',''])
    stream=io.BytesIO();wb.save(stream);return stream.getvalue()


def relations():
    return [dict(repeat=n,filename=n+'.csv',id_field='globalid',parent_field='parentglobalid',parent_key='globalid') for n in ('people','visits')]


def test_progress_resume_cas_recovery_and_integrity(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        source,output,_=setup(client,base);url=base+'/adaptations/'+source['id']+'/progress'
        initial=client.get(url).json();assert initial['revision']==0
        draft=initial['draft'] | dict(edits={'survey:C2':'Edad revisada'},rules=[dict(name='age',mode='keep',required=False)],prepared_by='Ana',step='review',result_id=output['id'])
        saved=client.put(url,json=dict(revision=0,draft=draft));assert saved.status_code==200,saved.text
        recovered=client.get(url).json();assert recovered['draft']['edits']==draft['edits'];assert recovered['result']['id']==output['id']
        assert client.put(url,json=dict(revision=0,draft=draft)).status_code==409
        assert client.put(url,json=dict(revision=1,draft=draft|{'rules':[{'mode':'unknown'}]})).status_code==422
        directory=state.root/'adaptations'/source['id'];(directory/'progress.json').write_text('{broken')
        recovered=client.get(url).json();assert recovered['revision']==2 and recovered['warnings'];assert recovered['draft']['edits']==draft['edits']
        assert list(directory.glob('progress.damaged-*'))
    app2=create_api(tmp_path)
    with TestClient(app2) as client:
        assert client.get(url).json()['draft']['prepared_by']=='Ana'
        (directory/'original.xlsx').write_bytes(b'changed')
        assert client.get(url).status_code==409


def test_corrections_preserve_original_and_formula_literals(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base)
        original=b'age,state,detail\n200,bad,'
        report=client.post(endpoint+'/responses',files={'file':('answers.csv',original)}).json();assert report['result']['errors']==2
        path=endpoint+'/responses/'+report['id']
        assert client.get(path+'/table').json()['rows'][0]['row']==2
        change=dict(actor='Ana',reason='Corrección documentada de prueba',changes=[dict(row=2,field='age',before='200',value='20'),dict(row=2,field='detail',before='',value='=1+1')])
        response=client.post(path+'/correct',json=change);assert response.status_code==200,response.text
        result=response.json();assert result['result']['errors']==0 and result['source_report_id']==report['id']
        assert client.get(path+'/download').content==original
        corrected=client.get(endpoint+'/responses/'+result['id']+'/download').content
        wb=load_workbook(io.BytesIO(corrected));assert wb.active['C2'].value=='=1+1' and wb.active['C2'].data_type=='s'
        assert client.post(path+'/correct',json=change).status_code==409
        assert client.post(endpoint+'/responses/'+result['id']+'/correct',json=change).status_code==409


def test_nested_repeat_counts_orphans_duplicates_empty_and_uuid():
    form=repeat_book();root=b'globalid,number\nA,1'
    files={'people.csv':b'globalid,parentglobalid,person\nP,A,Ana','visits.csv':b'globalid,parentglobalid,visit\nV,P,Primera'}
    assert validate_relations(form,root,'root.csv',relations(),files)['errors']==0
    bad=files|{'people.csv':b'globalid,parentglobalid,person\nP,absent,Ana\nP,A,Ana'}
    result=validate_relations(form,root,'root.csv',relations(),bad)
    assert result['errors']>=4 and any('principal ausente' in f['message'] for f in result['findings'])
    empty={'people.csv':b'globalid,parentglobalid,person\n','visits.csv':b'globalid,parentglobalid,visit\n'}
    assert validate_relations(form,b'globalid,number\nA,0','root.csv',relations(),empty)['errors']==0
    assert validate_relations(form,root,'root.csv',relations(),empty)['errors']==1
    uuid='12345678-abcd-abcd-abcd-123456789abc'
    files['people.csv']=('globalid,parentglobalid,person\nP,{'+uuid.upper()+'},Ana').encode()
    assert validate_relations(form,('globalid,number\n'+uuid+',1').encode(),'root.csv',relations(),files)['errors']==0


def test_relations_bound_to_report_and_review_and_attachment_integrity(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base,repeat_book())
        report=client.post(endpoint+'/responses',files={'file':('root.csv',b'globalid,number\nA,1')}).json()
        decision=dict(reviewer='Revisor',role='Supervisor',decision='accept',note='Revisión de campo declarada para esta prueba.',evidence_reference='ACTA-prueba',manual_checks_confirmed=True,report_id=report['id'])
        assert client.post(endpoint+'/review',json=decision).status_code==409
        files=[('files',('people.csv',b'globalid,parentglobalid,person\nP,A,Ana')),('files',('visits.csv',b'globalid,parentglobalid,visit\nV,P,Primera'))]
        result=client.post(endpoint+'/relations',data={'mapping':json.dumps(dict(report_id=report['id'],relations=relations()))},files=files)
        assert result.status_code==200,result.text
        relation=result.json();assert relation['result']['errors']==0
        assert client.post(endpoint+'/review',json=decision|{'relation_id':relation['id']}).status_code==200
        assert client.get(endpoint).json()['decision_current']
        second=client.post(endpoint+'/relations',data={'mapping':json.dumps(dict(report_id=report['id'],relations=relations()))},files=files).json()
        assert not client.get(endpoint).json()['decision_current']
        attachment=state.root/'version_work'/second['version']/second['id']/'related-0.bin';attachment.write_bytes(b'changed')
        assert client.get(endpoint).json()['warnings']
        assert client.post(endpoint+'/review',json=decision|{'relation_id':relation['id']}).status_code==409


def test_backup_roundtrip_and_reject_damage_without_creating_session(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        source,_,endpoint=setup(client,base)
        report=client.post(endpoint+'/responses',files={'file':('answers.csv',b'age,state,detail\n20,good,')}).json()
        backup=client.get(base+'/survey-backup');assert backup.status_code==200
        payload=inspect_backup(backup.content);assert any(n.endswith('responses.bin') for n in payload)
        assert all(not n.startswith('entradas') for n in payload)
        response=client.post('/api/survey-backups/restore',files={'file':('backup.zip',backup.content)})
        assert response.status_code==200,response.text
        restored=response.json()['id'];assert restored!=state.id
        restored_endpoint=endpoint.replace(state.id,restored)
        assert client.get(restored_endpoint).json()['events'][0]['id']==report['id']
        assert client.get(restored_endpoint+'/responses/'+report['id']+'/download').content==b'age,state,detail\n20,good,'
        stream=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(backup.content)) as before, zipfile.ZipFile(stream,'w') as after:
            for name in before.namelist(): after.writestr(name,b'bad' if name.endswith('responses.bin') else before.read(name))
        count=len(app.state.session_store.sessions)
        assert client.post('/api/survey-backups/restore',files={'file':('bad.zip',stream.getvalue())}).status_code==422
        assert len(app.state.session_store.sessions)==count
        assert client.get(endpoint).json()['events'][0]['id']==report['id']


def test_backup_rejects_unlisted_and_traversal(tmp_path):
    original=export_backup(tmp_path)
    for name in ('../evil.txt','extra.txt','adaptations/A/../../escape'):
        stream=io.BytesIO(original)
        with zipfile.ZipFile(stream,'a') as archive:archive.writestr(name,b'bad')
        with pytest.raises(ValueError):inspect_backup(stream.getvalue())


def test_compare_rules_choices_and_files(tmp_path):
    old=book();wb=load_workbook(io.BytesIO(old));wb['survey']['D2']='no';wb['choices']['C2']='Adecuado';stream=io.BytesIO();wb.save(stream)
    result=compare(old,stream.getvalue(),{'media/a.csv':b'old'},{'media/a.csv':b'new'})
    assert any(c['field']=='Obligatoriedad' for c in result['changes'])
    assert any(c['subject']=='choices' for c in result['changes'])
    assert any(c['subject']=='media/a.csv' for c in result['changes'])
    assert len(result['recommended_tests'])>=4


def test_corrections_keep_unchanged_spaces_and_reject_control_characters(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base)
        report=client.post(endpoint+'/responses',files={'file':('answers.csv',b'age,state,detail\n200,good,  preservar  ')}).json()
        path=endpoint+'/responses/'+report['id']
        assert client.get(path+'/table').json()['rows'][0]['values']['detail']=='  preservar  '
        correction=dict(actor='Ana',reason='Corregir edad documentada',changes=[dict(row=2,field='age',before='200',value='20')])
        bad=correction | {'changes':[dict(row=2,field='age',before='200',value='20\x00')]}
        assert client.post(path+'/correct',json=bad).status_code==422
        result=client.post(path+'/correct',json=correction).json()
        data=client.get(endpoint+'/responses/'+result['id']+'/download').content
        assert load_workbook(io.BytesIO(data)).active['C2'].value=='  preservar  '


def test_repeat_hidden_group_expects_zero():
    wb=load_workbook(io.BytesIO(repeat_book()));ws=wb['survey'];ws.insert_rows(4)
    for col,value in enumerate(['begin group','conditional','Condicional','',"${number} = 0"],1):ws.cell(4,col,value)
    ws.append(['end group','','','','']);stream=io.BytesIO();wb.save(stream)
    files={'people.csv':b'globalid,parentglobalid,person\n','visits.csv':b'globalid,parentglobalid,visit\n'}
    assert validate_relations(stream.getvalue(),b'globalid,number\nA,2','root.csv',relations(),files)['errors']==0


def test_new_root_responses_invalidate_repeat_check(tmp_path):
    app=create_api(tmp_path);state=app.state.session_store.create();base=f'/api/sessions/{state.id}'
    with TestClient(app) as client:
        _,_,endpoint=setup(client,base,repeat_book())
        first=client.post(endpoint+'/responses',files={'file':('root.csv',b'globalid,number\nA,0')}).json()
        files=[('files',(n+'.csv',b'globalid,parentglobalid,name\n')) for n in ('people','visits')]
        config=dict(report_id=first['id'],relations=relations())
        assert client.post(endpoint+'/relations',data={'mapping':json.dumps(config)},files=files).status_code==200
        assert client.get(endpoint).json()['relations_current']
        client.post(endpoint+'/responses',files={'file':('root.csv',b'globalid,number\nB,0')})
        assert client.get(endpoint).json()['relations_current'] is None
        assert client.post(endpoint+'/relations',data={'mapping':json.dumps(config)},files=files).status_code==409
