from pathlib import Path
from unittest.mock import patch
import zipfile
from openpyxl import load_workbook
from auth_client import TestClient
from survey_ginf.web_api import create_api


def test_template_real_workbook_preserves_draft_and_opens_verified_copy(tmp_path):
    client=TestClient(create_api(tmp_path))
    sid=client.post('/api/sessions').json()['id']
    base=f'/api/sessions/{sid}'
    before=client.get(base+'/designer').json()
    project=dict(title='Preforma de visita',purpose='Registrar la visita',author='Equipo',accuracy=5,accuracy_reason='Prueba del proyecto',manzana=True)
    response=client.post(base+'/connect-template',json=project)
    assert response.status_code==200,response.text
    ident=response.json()['id']
    data=client.get(base+f'/designer/{ident}/download')
    assert data.status_code==200
    import io
    with zipfile.ZipFile(io.BytesIO(data.content)) as archive:
        assert 'encuesta.xlsx' in archive.namelist()
        assert any(n.startswith('scripts/') for n in archive.namelist())
        workbook=load_workbook(io.BytesIO(archive.read('encuesta.xlsx')))
        rows=list(workbook['survey'].values);headers=rows[0]
        names={r[headers.index('name')] for r in rows[1:]}
        assert {'ubicacion_gps','comuna','cod_com','cod_bar','m_proyecto','q_instrucciones'}<=names
        workbook.close()
    assert client.get(base+'/designer').json()==before
    with patch('survey_ginf.connect_template.launch_connect',return_value=True),patch('survey_ginf.web_api.subprocess.Popen') as opener:
        opened=client.post(base+f'/connect-template/{ident}/open')
        assert opened.status_code==200,opened.text
        assert Path(opened.json()['workbook']).is_file()
        assert opener.called
    project['accuracy']=None
    assert client.post(base+'/connect-template',json=project).status_code==409
    assert client.post(base+'/connect-template/not-an-id/open').status_code==404
