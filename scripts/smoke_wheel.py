"""Instala el wheel en un venv limpio y comprueba recursos y API fuera del repo."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv

root = Path(__file__).resolve().parents[1]
version = (root / 'VERSION').read_text().strip()
wheel = root / 'dist' / f'survey_ginf-{version}-py3-none-any.whl'
if not wheel.is_file():
    raise SystemExit(f'Falta {wheel}')
with TemporaryDirectory(prefix='ginf-wheel-test-') as temporary:
    target = Path(temporary)
    venv.EnvBuilder(with_pip=True).create(target / 'env')
    python = target / 'env' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    subprocess.run([str(python), '-m', 'pip', 'install', '--upgrade', 'pip>=26.2'], check=True)
    subprocess.run([str(python), '-m', 'pip', 'install', f"{wheel}[{'web,arcgis' if '--arcgis' in sys.argv else 'web'}]"], check=True)
    if '--arcgis' in sys.argv:
        subprocess.run([str(python), '-c', 'from survey_ginf.arcgis_service import Survey123Service; Survey123Service._imports(); print("ARCGIS_CONNECTOR_SMOKE_OK")'], cwd=target, check=True)
    code = '''
from pathlib import Path
from fastapi.testclient import TestClient
from fastapi.staticfiles import StaticFiles
import survey_ginf
from survey_ginf.schema import APP_VERSION
from survey_ginf.web_api import create_api
package = Path(survey_ginf.__file__).resolve().parent
assert 'site-packages' in str(package), package
assert APP_VERSION == EXPECTED_VERSION
assert (package / 'web_dist/index.html').is_file()
assert list((package / 'web_dist/assets').glob('*.js'))
assert list((package / 'resources').glob('*.json'))
assert (package / 'resources/connect_official.xlsx').is_file()
from survey_ginf.official_dictionary import source
assert source()[1]['code'] == 'FO-GINF-041'
assert (package / 'resources/connect_base.json').is_file()
app = create_api(Path('sessions'))
app.mount('/', StaticFiles(directory=package / 'web_dist', html=True), name='ui')
with TestClient(app, headers={"Authorization": "Bearer " + app.state.access_token}) as client:
    assert client.get('/api/health').status_code == 200
    assert client.get('/').status_code == 200
    session = client.post('/api/sessions').json()['id']
    base = f'/api/sessions/{session}'
    draft = {'title': 'Piloto instalado', 'purpose': 'Verificar el paquete instalado', 'author': 'Prueba',
             'accuracy': 5, 'accuracy_reason': 'Prueba técnica', 'manzana_reason': 'Prueba sin manzanas',
             'questions': [{'id': 'q_estado', 'label': 'Estado del elemento'}]}
    assert client.put(base+'/designer', json=draft).status_code == 200
    pilot = client.post(base+'/designer/build', json=draft)
    assert pilot.status_code == 200, pilot.text
    assert client.get(base+'/designer/'+pilot.json()['id']+'/download').status_code == 200
    data = b'GlobalID,Comuna,Barrio,longitud,latitud\\na1,Popular,Santo Domingo,-75.56,6.24\\n'
    assert client.post(base+'/files', files={'files': ('test.csv', data, 'text/csv')}).status_code == 200
    analysis = client.post(base+'/analyze').json()
    for structure in analysis['structures']:
        values = {field['name']: field['selected'] for field in structure['fields']}
        response = client.put(base+'/structures/'+structure['fingerprint']+'/mapping', json={'values': values, 'actor': 'smoke', 'approval_note': 'Prueba instalada'})
        assert response.status_code == 200, response.text
    response = client.post(base+'/run')
    assert response.status_code == 200 and response.json()['ok'], response.text
    assert client.get(base+'/deliverables/0').status_code == 200
print('WHEEL_INSTALL_SMOKE_OK', APP_VERSION, package)
'''.replace('EXPECTED_VERSION', repr(version))
    subprocess.run([str(python), '-I', '-c', code], cwd=target, check=True)
