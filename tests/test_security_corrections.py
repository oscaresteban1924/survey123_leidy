import hashlib
import io
import json
import time
import zipfile
from pathlib import Path
import pandas as pd
import pytest
from fastapi.testclient import TestClient as RawClient
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.backup_storage import inspect_backup
from survey_ginf.custom_rules import CustomRule, RulePack, evaluate_rulepack
from test_project_extensions import setup


def archive(payload):
    stream = io.BytesIO()
    manifest = {'format': 'survey-ginf-workspace', 'version': 1, 'files': {
        name: {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in payload.items()}}
    with zipfile.ZipFile(stream, 'w') as output:
        for name, data in payload.items(): output.writestr(name, data)
        output.writestr('manifest.json', json.dumps(manifest))
    return stream.getvalue()


def test_uncredentialed_clients_and_restarted_key(tmp_path):
    app = create_api(tmp_path)
    with RawClient(app) as visitor, TestClient(app) as owner:
        sid = owner.post('/api/sessions').json()['id']
        for url in ['/api/sessions/latest', f'/api/sessions/{sid}', f'/api/sessions/{sid}/survey-backup']:
            assert visitor.get(url).status_code == 401
        assert visitor.post('/api/sessions').status_code == 401
        assert visitor.get('/api/health').status_code == 200
        assert owner.get('/api/sessions/latest').status_code == 200
    restarted = create_api(tmp_path)
    with RawClient(restarted) as visitor:
        assert visitor.get('/api/sessions/latest', headers={'Authorization': 'Bearer ' + app.state.access_token}).status_code == 401


def test_forged_record_id_rejected_even_with_recomputed_hashes(tmp_path):
    app = create_api(tmp_path / 'data')
    store = app.state.session_store
    state = store.create()
    marker = tmp_path / 'private'; marker.mkdir(); (marker / 'responses.bin').write_bytes(b'PRIVATE')
    with TestClient(app) as client:
        _, _, endpoint = setup(client, f'/api/sessions/{state.id}')
        report = client.post(endpoint + '/responses', files={'file': ('answers.csv', b'age,state,detail\n20,good,')}).json()
        backup = client.get(f'/api/sessions/{state.id}/survey-backup').content
        payload = inspect_backup(backup)
        name = next(n for n in payload if n.endswith('/record.json'))
        forged = json.loads(payload[name]); forged['id'] = str(marker)
        payload[name] = json.dumps(forged).encode()
        payload[name.replace('record.json', 'record.sha256')] = hashlib.sha256(payload[name]).hexdigest().encode()
        assert client.post('/api/survey-backups/restore', files={'file': ('bad.zip', archive(payload))}).status_code == 422
        assert len(store.sessions) == 1 and store.latest().id == state.id
        local = state.root / name
        local.write_bytes(payload[name]); local.with_name('record.sha256').write_bytes(payload[name.replace('record.json', 'record.sha256')])
        assert client.get(endpoint + '/responses/' + report['id'] + '/download').status_code == 409
        assert (marker / 'responses.bin').read_bytes() == b'PRIVATE'


def test_collisions_and_write_failure_preserve_latest(tmp_path, monkeypatch):
    app = create_api(tmp_path); store = app.state.session_store; original = store.create()
    with TestClient(app) as client:
        payload = {'adaptations/collision': b'x', 'adaptations/collision/child': b'y'}
        assert client.post('/api/survey-backups/restore', files={'file': ('bad.zip', archive(payload))}).status_code == 422
        real_write = Path.write_bytes
        def fail(path, data):
            if path.name == 'fail.bin': raise OSError('simulated disk failure')
            return real_write(path, data)
        monkeypatch.setattr(Path, 'write_bytes', fail)
        payload = {'adaptations/good.bin': b'x', 'adaptations/fail.bin': b'y'}
        assert client.post('/api/survey-backups/restore', files={'file': ('bad.zip', archive(payload))}).status_code == 422
    assert list(store.sessions) == [original.id]
    assert store.latest().id == original.id
    assert not list(tmp_path.glob('.staging-*'))
    assert list(create_api(tmp_path).state.session_store.sessions) == [original.id]


def test_regex_is_bounded_and_normal_rules_work():
    normal = RulePack(rules=(CustomRule('R', 'value', 'regex', pattern=r'[0-9]{3}'),))
    assert len(evaluate_rulepack(pd.DataFrame({'value': ['123', 'bad']}), normal)) == 1
    hostile = RulePack(rules=(CustomRule('R', 'value', 'regex', pattern=r'(a|aa)+$'),))
    started = time.monotonic()
    with pytest.raises(ValueError, match='límites de seguridad'):
        evaluate_rulepack(pd.DataFrame({'value': ['a' * 1000 + '!']}), hostile)
    assert time.monotonic() - started < 2


def test_request_and_storage_limits(tmp_path, monkeypatch):
    import survey_ginf.local_security as security
    monkeypatch.setattr(security, 'MAX_BODY', 16)
    app = create_api(tmp_path)
    with TestClient(app) as client:
        assert client.post('/api/sessions', content=b'x' * 17).status_code == 413
        assert not app.state.session_store.sessions
        monkeypatch.setattr(security, 'MAX_FILES', 1)
        (tmp_path / 'marker').write_bytes(b'x')
        assert client.post('/api/sessions').status_code == 507
        assert client.get('/api/health').status_code == 200


def test_session_quota_does_not_create_partial_directory(tmp_path):
    app = create_api(tmp_path); store = app.state.session_store
    store.sessions = {str(i): None for i in range(100)}
    with TestClient(app) as client:
        assert client.post('/api/sessions').status_code == 429
    assert not list(tmp_path.iterdir())


def test_portal_rejected_before_sdk_or_credentials(monkeypatch):
    from survey_ginf.arcgis_service import Survey123Service
    service = Survey123Service()
    monkeypatch.setattr(service, '_imports', lambda: pytest.fail('SDK must not be reached'))
    for url in ['http://www.arcgis.com', 'https://www.arcgis.com@evil.test', 'https://evil.test', 'https://127.0.0.1']:
        with pytest.raises(ValueError):
            service.connect(portal_url=url, username='test', password='synthetic')


def test_concurrency_has_bounded_queue_and_recovers(tmp_path):
    import asyncio
    from starlette.responses import JSONResponse
    from survey_ginf.local_security import LocalAccess
    async def exercise():
        release = asyncio.Event()
        started = asyncio.Event()
        running = peak = 0
        async def downstream(scope, receive, send):
            nonlocal running, peak
            running += 1; peak = max(peak, running)
            if running == 4: started.set()
            await release.wait()
            await JSONResponse({'ok': True})(scope, receive, send)
            running -= 1
        middleware = LocalAccess(downstream, 'test-token', tmp_path)
        async def request():
            codes = []
            async def receive(): return {'type': 'http.request', 'body': b'', 'more_body': False}
            async def send(message):
                if message['type'] == 'http.response.start': codes.append(message['status'])
            await middleware({'type': 'http', 'path': '/api/test', 'method': 'GET', 'headers': [(b'authorization', b'Bearer test-token')]}, receive, send)
            return codes[0]
        tasks = [asyncio.create_task(request()) for _ in range(24)]
        await asyncio.wait_for(started.wait(), 3)
        release.set()
        results = await asyncio.gather(*tasks)
        assert peak == 4 and results.count(429) == 4 and results.count(200) == 20
        assert await request() == 200 and middleware.active == 0
    asyncio.run(exercise())
