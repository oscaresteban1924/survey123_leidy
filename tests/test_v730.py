"""Integración de entregas, recuperación y cancelación con datos temporales."""
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest
import shapefile
from auth_client import TestClient

from test_audit_regressions import source_frame
from test_deep_audit import release_fixture
from test_third_audit import web_review_fixture, save_decision, propose
from survey_ginf.attestation import verify_attestation
from survey_ginf.batch import BatchCancelled, process_batch
from survey_ginf.io_utils import file_sha256
from survey_ginf.publication_guard import list_publications, inspect_publication
from survey_ginf.release import publish_release_candidate
from survey_ginf.territory import TerritoryResolver


def approved(client, state):
    save_decision(client, state, 'CORREGIDO Y APROBADO')
    packet = propose(client, state)
    binding = {'packet_id': packet['packetId'], 'manifest_sha256': packet['manifestSha256']}
    response = client.post(f'/api/sessions/{state.id}/reviews/approve', json={**binding, 'approver': 'bob', 'note': 'Revisado'})
    assert response.status_code == 200, response.text
    return packet, binding


def snapshot(root):
    return {str(p.relative_to(root)): file_sha256(p) for p in root.rglob('*') if p.is_file()}


def test_review_creates_new_complete_delivery_without_altering_previous(tmp_path):
    app, state = web_review_fixture(tmp_path)
    previous = state.latest_run_dir
    before = snapshot(previous / 'ENTREGA_FINAL_GINF')
    with TestClient(app) as client:
        packet, binding = approved(client, state)
        response = client.post(f'/api/sessions/{state.id}/reviews/apply', json=binding)
        assert response.status_code == 200, response.text
        current = state.latest_run_dir
        assert current != previous
        assert snapshot(previous / 'ENTREGA_FINAL_GINF') == before
        assert verify_attestation(current / 'ENTREGA_FINAL_GINF/ATTESTATION_GINF.json')['ok']
        manifest = json.loads((current / 'MANIFIESTO_LOTE_GINF.json').read_text())
        assert manifest['review_packet_id'] == packet['packetId']
        row = manifest['resultados'][0]
        assert pd.read_excel(row['salida'], sheet_name='datos_estandar').loc[0, 'observ'] == 'CORREGIDO Y APROBADO'
        with shapefile.Reader(row['capa_shp'], encoding='utf-8') as reader:
            assert reader.record(0).as_dict()['observ'] == 'CORREGIDO Y APROBADO'
        assert (current / 'ENTREGA_FINAL_GINF/EVIDENCIA/COLA_REVISION_SNAPSHOT.xlsx').is_file()
        restored = client.post(f"/api/sessions/{state.id}/recovery/reviews/{packet['packetId']}")
        assert restored.status_code == 200, restored.text
        assert state.latest_run_dir == current


def test_failed_delivery_can_recover_without_reapplying_decisions(tmp_path):
    app, state = web_review_fixture(tmp_path)
    previous = state.latest_run_dir
    with TestClient(app, raise_server_exceptions=False) as client:
        packet, binding = approved(client, state)
        with patch('survey_ginf.review_delivery.build_final_delivery', side_effect=OSError('fallo de disco simulado')):
            response = client.post(f'/api/sessions/{state.id}/reviews/apply', json=binding)
        assert response.status_code >= 400
        assert state.latest_run_dir == previous
        assert (Path(packet['directory']) / 'APPLY_RECEIPT.json').is_file()
        recovery = client.get(f'/api/sessions/{state.id}/recovery').json()
        assert recovery['reviews'][0]['pending']
        response = client.post(f"/api/sessions/{state.id}/recovery/reviews/{packet['packetId']}")
        assert response.status_code == 200, response.text
        assert state.latest_run_dir != previous
        assert app.state.session_store._confirmed_run(state.latest_run_dir)


def test_recovery_rejects_changed_approval(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app, raise_server_exceptions=False) as client:
        packet, binding = approved(client, state)
        with patch('survey_ginf.web_api.build_review_delivery', side_effect=OSError('simulado')):
            client.post(f'/api/sessions/{state.id}/reviews/apply', json=binding)
        approval = Path(packet['directory']) / 'REVIEW_APPROVAL.json'
        approval.write_text('{}')
        response = client.post(f"/api/sessions/{state.id}/recovery/reviews/{packet['packetId']}")
        assert response.status_code >= 400
        assert not (Path(packet['directory']) / 'DELIVERY_RECEIPT.json').exists()


def test_cancel_finishes_current_file_and_never_seals_partial_delivery(tmp_path):
    sources = []
    for i in range(3):
        source = tmp_path / f'source{i}.xlsx'
        source_frame(str(i)).to_excel(source, index=False)
        sources.append(source)
    before = {p: file_sha256(p) for p in sources}
    cancel = Event()
    events = []
    def progress(event):
        events.append(event)
        if event['completed'] == 1:
            cancel.set()
    out = tmp_path / 'run'
    with pytest.raises(BatchCancelled):
        process_batch(sources, out, TerritoryResolver(), require_approved_recipe=False,
                      workers=1, cancel_event=cancel, progress=progress)
    assert events[-1]['phase'] == 'CANCELLED'
    assert json.loads((out / 'CANCELLED_RUN.json').read_text())['completed'] == 1
    assert not (out / 'ENTREGA_FINAL_GINF/ATTESTATION_GINF.json').exists()
    assert {p: file_sha256(p) for p in sources} == before


def test_cancel_api_only_accepts_processing_phase(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app) as client:
        route = f'/api/sessions/{state.id}/cancel'
        assert client.post(route).status_code == 409
        state.running = True
        state.progress = {'phase': 'FINALIZING'}
        assert client.post(route).status_code == 409
        state.progress = {'phase': 'PROCESSING'}
        assert client.post(route).status_code == 200
        assert state.cancel_event.is_set()


def test_recovery_page_survives_corrupt_packet_and_registry(tmp_path, monkeypatch):
    app, state = web_review_fixture(tmp_path)
    packet = state.output_dir / 'review/REVIEW_PACKET_damaged'
    packet.mkdir(parents=True)
    for name in ('APPLY_RECEIPT.json', 'DELIVERY_CONTEXT.json', 'REVIEW_MANIFEST.json'):
        (packet / name).write_text('invalid json')
    registry = tmp_path / 'damaged.sqlite'
    registry.write_bytes(b'not a sqlite database')
    monkeypatch.setenv('SURVEY_GINF_PUBLICATION_DB', str(registry))
    with TestClient(app) as client:
        response = client.get(f'/api/sessions/{state.id}/recovery')
        assert response.status_code == 200, response.text
        assert len(response.json()['warnings']) == 2
        assert response.json()['runs'][0]['valid']
        assert registry.read_bytes() == b'not a sqlite database'


def test_resume_publication_reuses_exact_draft_and_preserves_source(tmp_path):
    service, candidate = release_fixture(tmp_path)
    created = []
    remote = []
    draft = SimpleNamespace(properties={'id': 'draft1'})
    def create(**kwargs):
        created.append('draft1')
        remote.append(SimpleNamespace(id='draft1', title='Prueba', owner=service.gis.users.me.username,
                                      tags=kwargs['tags'].split(', ')))
        return draft
    def fail(**kwargs):
        raise RuntimeError('fallo de red simulado')
    draft.publish = fail
    service.gis = SimpleNamespace(url='https://www.arcgis.com', users=service.gis.users,
                                 content=SimpleNamespace(search=lambda **kwargs: remote, get=lambda item: remote[0]))
    service.manager = SimpleNamespace(create=create, get=lambda item: draft)
    with pytest.raises(RuntimeError, match='Fallo la publicacion'):
        publish_release_candidate(service, candidate.directory)
    attempt = list_publications()[0]
    assert inspect_publication(service, attempt['attempt_id'])['canResume']
    draft.publish = lambda **kwargs: draft
    receipt = publish_release_candidate(service, candidate.directory, resume_attempt_id=attempt['attempt_id'])
    assert receipt.new_item_id == 'draft1'
    assert created == ['draft1']
    assert list_publications()[0]['status'] == 'PUBLISHED'
    with pytest.raises(RuntimeError):
        publish_release_candidate(service, candidate.directory, resume_attempt_id=attempt['attempt_id'])
    assert created == ['draft1']
