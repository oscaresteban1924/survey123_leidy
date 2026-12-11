import io
import json
import time
import zipfile
from types import SimpleNamespace
import pytest
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf import metadata_online as online

ITEM = 'a' * 32
MISSING = 'b' * 32
FORBIDDEN = 'c' * 32
XML = b'<?xml version="1.0"?><metadata><custom>Keep original bytes</custom></metadata>'


class Response:
    def __init__(self, data=XML, status=200): self.data,self.status_code,self.closed=data,status,False
    def iter_content(self,chunk_size): yield self.data
    def close(self): self.closed=True


class Content:
    def get(self,item_id): return {'id':item_id}
    def advanced_search(self,**kwargs):
        self.last=kwargs
        return {'results':[{'id':ITEM,'title':'Capa','owner':'tester','type':'Feature Service'},
                           {'id':MISSING,'title':'Sin ficha','owner':'tester','type':'Web Map'},
                           {'id':FORBIDDEN,'title':'Privado','owner':'tester','type':'Feature Service'}],
                'total':3,'nextStart':-1}


def fake_gis():
    def get(url,**kwargs):
        assert kwargs['allow_redirects'] is False and kwargs['stream'] is True
        assert url.startswith('https://www.arcgis.com/sharing/rest/content/items/')
        if MISSING in url:return Response(status=404,data=b'')
        if FORBIDDEN in url:return Response(status=403,data=b'secret should never leak')
        return Response()
    return SimpleNamespace(url='https://www.arcgis.com',properties={'id':'org'},content=Content(),session=SimpleNamespace(get=get))


def test_read_original_xml_and_search_scope():
    gis=fake_gis()
    assert online.metadata_bytes(gis,ITEM)==XML
    assert online.metadata_bytes(gis,MISSING) is None
    with pytest.raises(online.MetadataReadError,match='acceso'):online.metadata_bytes(gis,FORBIDDEN)
    online.search_items(gis,'tester','a" OR owner:other','organization',51)
    assert gis.content.last['query'].startswith('orgid:"org" AND title:')
    assert '\\"' in gis.content.last['query'] and gis.content.last['start']==51


@pytest.mark.parametrize('data,status',[(b'<html>Sign in</html>',200),(b'<!DOCTYPE metadata [<!ENTITY secret SYSTEM "file:///secrets">]><metadata>&secret;</metadata>',200),
    (b'{"error":{"code":498,"message":"secret-token"}}',200),(XML,302)])
def test_rejects_non_metadata_entities_authentication_and_redirects(data,status):
    gis=fake_gis();response=Response(data,status)
    gis.session.get=lambda *args,**kwargs: response
    with pytest.raises(online.MetadataReadError) as error:online.metadata_bytes(gis,ITEM)
    assert 'secret' not in str(error.value) and response.closed


def test_limit_and_untrusted_portal(monkeypatch):
    gis=fake_gis()
    monkeypatch.setattr(online,'MAX_XML_BYTES',5)
    with pytest.raises(online.MetadataReadError,match='límite'):online.metadata_bytes(gis,ITEM)
    gis.url='https://attacker.example'
    with pytest.raises(online.MetadataReadError,match='autorizado'):online.portal_url(gis)


def test_api_reuse_search_export_partial_and_account_change(tmp_path):
    client=TestClient(create_api(tmp_path/'data'))
    sid=client.post('/api/sessions').json()['id'];base=f'/api/sessions/{sid}/metadata'
    state=client.app.state.session_store.get(sid)
    state.arcgis_user='tester';state.arcgis.gis=fake_gis()
    connected=client.post(base+'/online/connect',json={'reuse':True}).json()
    assert connected['connected']
    searched=client.post(base+'/online/search',json={}).json()
    assert len(searched['items'])==3
    unknown=client.post(base+'/online/export',json={'connection_id':connected['connection_id'],'item_ids':['d'*32]})
    assert unknown.status_code==422
    result=client.post(base+'/online/export',json={'connection_id':connected['connection_id'],'item_ids':[ITEM,MISSING,FORBIDDEN]})
    assert result.status_code==200,result.text
    job_id=result.json()['id']
    for _ in range(100):
        job=next(job for job in client.get(base).json()['jobs'] if job['id']==job_id)
        if job['status']!='running':break
        time.sleep(.05)
    assert job['status']=='failed' and len(job['xml_files'])==1,job
    assert job.get('package_sha256'), job
    assert {row['Estado'] for row in job['rows']}=={'XML exportado','Sin XML disponible','Requiere atención'}
    download=client.get(base+'/jobs/'+job_id+'/download')
    assert download.status_code==200,download.text
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert archive.read('XML/'+ITEM+'.xml')==XML
        assert b'secret' not in archive.read('resultado.csv')
    again=client.post(base+'/online/connect',json={'reuse':True})
    assert again.status_code==200
    assert client.post(base+'/online/export',json={'connection_id':connected['connection_id'],'item_ids':[ITEM]}).status_code==409


def test_connection_errors_never_echo_credentials(tmp_path,monkeypatch):
    from survey_ginf.arcgis_service import Survey123Service
    def fail(*args,**kwargs):raise RuntimeError('password=NEVER_ECHO token=PRIVATE_TOKEN')
    monkeypatch.setattr(Survey123Service,'connect',fail)
    client=TestClient(create_api(tmp_path/'data'))
    sid=client.post('/api/sessions').json()['id']
    response=client.post(f'/api/sessions/{sid}/metadata/online/connect',json={'username':'tester','password':'NEVER_ECHO'})
    assert response.status_code==502 and 'NEVER_ECHO' not in response.text
    for path in (tmp_path/'data').rglob('*.json'):
        assert 'PRIVATE_TOKEN' not in path.read_text(encoding='utf-8')
