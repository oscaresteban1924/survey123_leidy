"""Non-destructive audit: synthetic data in a temporary directory only."""
import ast
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from fastapi.testclient import TestClient
from survey_ginf.web_api import create_api
from test_project_extensions import setup


def archive_files(files):
    files=dict(files)
    files['manifest.json']=json.dumps({'format':'survey-ginf-workspace','version':1,'files':{n:{'size':len(data),'sha256':hashlib.sha256(data).hexdigest()} for n,data in files.items()}}).encode()
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in files.items():archive.writestr(name,data)
    return stream.getvalue()


results={}
with tempfile.TemporaryDirectory(prefix='ginf-security-audit-') as temporary:
    root=Path(temporary);app=create_api(root/'sessions')
    with TestClient(app,raise_server_exceptions=False) as owner, TestClient(app,raise_server_exceptions=False) as stranger:
        session=owner.post('/api/sessions').json();sid=session['id'];base='/api/sessions/'+sid
        source,version,endpoint=setup(owner,base)
        report=owner.post(endpoint+'/responses',files={'file':('synthetic.csv',b'age,state,detail\n20,good,AUDIT_SYNTHETIC')}).json()
        latest=stranger.get('/api/sessions/latest')
        read=stranger.get(endpoint+'/responses/'+report['id']+'/download')
        mutate=stranger.post(base+'/adaptations/'+source['id'],json={'changes':[],'prepared_by':'Unverified actor'})
        results['unauthenticated_access']={'latest_status':latest.status_code,'discovers_session':latest.json().get('id')==sid,'response_read_status':read.status_code,'reads_synthetic_data':b'AUDIT_SYNTHETIC' in read.content,'mutation_status':mutate.status_code}
        results['existing_controls']={'untrusted_origin':stranger.post('/api/sessions',headers={'Origin':'https://audit.invalid'}).status_code,'untrusted_host':stranger.get('/api/health',headers={'Host':'audit.invalid'}).status_code,'csp_present':'Content-Security-Policy' in stranger.get('/api/health').headers}
        backup=owner.get(base+'/survey-backup').content
        with zipfile.ZipFile(io.BytesIO(backup)) as archive:
            contents={n:archive.read(n) for n in archive.namelist() if n!='manifest.json'}
        key=endpoint.rsplit('/',1)[-1]
        record_path='version_work/'+key+'/'+report['id']+'/record.json'
        victim=root/'outside-session';victim.mkdir();marker=b'AUDIT_ONLY_EXTERNAL_MARKER';(victim/'responses.bin').write_bytes(marker)
        changed=json.loads(contents[record_path]);changed['id']=str(victim.resolve())
        contents[record_path]=json.dumps(changed).encode()
        contents[record_path.replace('record.json','record.sha256')]=hashlib.sha256(contents[record_path]).hexdigest().encode()
        restored=owner.post('/api/survey-backups/restore',files={'file':('synthetic-backup.zip',archive_files(contents))})
        new_sid=restored.json().get('id')
        attempted=owner.get('/api/sessions/'+new_sid+'/version-work/'+key+'/responses/'+quote(changed['id'],safe='')+'/download')
        results['backup_record_path_escape']={'restore_status':restored.status_code,'download_status':attempted.status_code,'escaped_session_root':attempted.content==marker,'platform':sys.platform}
        before=len(app.state.session_store.sessions)
        collision=owner.post('/api/survey-backups/restore',files={'file':('collision.zip',archive_files({'adaptations/collision':b'a','adaptations/collision/nested.txt':b'b'}))})
        results['non_atomic_restore']={'status':collision.status_code,'sessions_added':len(app.state.session_store.sessions)-before,'original_session_intact':owner.get(base).status_code==200}
        recent=stranger.get('/api/sessions/latest').json()
        results['non_atomic_restore']['partial_session_becomes_latest']=recent.get('id') not in (sid,new_sid)
        session_count=len(app.state.session_store.sessions)
        codes=[stranger.post('/api/sessions').status_code for _ in range(20)]
        results['unbounded_sessions_small_probe']={'requests':20,'successful':codes.count(200),'sessions_added':len(app.state.session_store.sessions)-session_count}

# Bound pathological regex execution in our own disposable subprocess.
code="""
import json,sys,time
import pandas as pd
from survey_ginf.custom_rules import CustomRule,RulePack,evaluate_rulepack
print('READY',flush=True)
payload=json.loads(sys.stdin.readline())
start=time.perf_counter()
evaluate_rulepack(pd.DataFrame({'field':[payload['value']]}),RulePack(rules=(CustomRule(rule_id='audit',field='field',operator='regex',pattern=payload['pattern']),)))
print(time.perf_counter()-start,flush=True)
"""
regex=[]
for pattern,value in [('a+','a'*30+'!'),('(a+)+$','a'*30+'!')]:
    process=subprocess.Popen([sys.executable,'-c',code],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    assert process.stdout.readline().strip()=='READY'
    try:
        out,err=process.communicate(json.dumps({'pattern':pattern,'value':value})+'\n',timeout=2)
        regex.append({'pattern':pattern,'timed_out':False,'seconds':float(out.strip())})
    except subprocess.TimeoutExpired:
        process.kill();process.communicate();regex.append({'pattern':pattern,'timed_out':True,'limit_seconds':2})
results['regex_resource_exhaustion']=regex
metrics=[]
for name in ['web_api.py','project_extensions.py','project_workflow.py','workspace_guidance.py']:
    path=ROOT/'survey_ginf'/name;source=path.read_text(encoding='utf-8');tree=ast.parse(source)
    functions=sorted([(n.end_lineno-n.lineno+1,n.name,n.lineno) for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))],reverse=True)
    metrics.append({'file':name,'lines':len(source.splitlines()),'largest_functions':functions[:3]})
results['solid_metrics']=metrics
output=ROOT/'audit'/'security-solid-790-results.json';output.write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(results,indent=2,ensure_ascii=False))
