"""Regresiones de aprobaciones, concurrencia y recuperación.

Datos temporales y servicios simulados; no modifica ArcGIS.
"""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from auth_client import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from test_audit_regressions import source_frame, review_fixture
from test_deep_audit import release_fixture
from survey_ginf.batch import process_batch, process_file
from survey_ginf.detector import detect_mapping, schema_fingerprint, semantic_signature
from survey_ginf.io_utils import read_table, file_sha256
from survey_ginf.recipes import RecipeStore
from survey_ginf.release import publish_release_candidate
from survey_ginf.review_control import prepare_review_packet, approve_review_packet, apply_review_packet
from survey_ginf.territory import TerritoryResolver
from survey_ginf.web_api import SessionStore, create_api


def test_concurrent_publications_create_only_one_form(tmp_path):
    service, candidate = release_fixture(tmp_path)
    entered = threading.Event()
    release = threading.Event()
    lock = threading.Lock()
    created = []
    def search(**kwargs):
        entered.set()
        assert release.wait(timeout=15)
        return []
    def create(**kwargs):
        with lock:
            form_id = f'form-{len(created) + 1}'
            created.append(form_id)
        return SimpleNamespace(properties={'id': form_id},
                               publish=lambda **kwargs: SimpleNamespace(properties={'id': form_id}))
    service.gis = SimpleNamespace(users=service.gis.users, content=SimpleNamespace(search=search))
    service.manager = SimpleNamespace(create=create)
    def publish():
        try:
            return publish_release_candidate(service, candidate.directory).new_item_id
        except RuntimeError as exc:
            return f'BLOCKED: {exc}'
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(publish)
        assert entered.wait(timeout=10)
        try:
            second = executor.submit(publish).result(timeout=10)
            assert second.startswith('BLOCKED: PUBLICACION_RESERVADA')
        finally:
            release.set()
        results = [first.result(timeout=10), second]
    print('Solicitudes concurrentes, resultados y formularios:', results, created)
    assert len(created) == 1, 'Dos formularios del mismo candidato aprobado'


def test_modified_approved_recipe_is_rejected(tmp_path):
    source = tmp_path / 'source.xlsx'
    data = source_frame()
    data['observ_alternativa'] = 'DATO NO APROBADO'
    data.to_excel(source, index=False)
    frame = read_table(source)
    recipe = detect_mapping(frame).recipe
    recipe.observ_source = 'observ'
    store = RecipeStore(tmp_path / 'recipes')
    path = store.save(schema_fingerprint(frame.columns), recipe, approved=True,
                      semantic_signature=semantic_signature(frame), approved_by='alice',
                      approval_note='Observaciones de la columna observ verificadas')
    original = json.loads(path.read_text(encoding='utf-8'))
    original['recipe']['observ_source'] = 'observ_alternativa'
    path.write_text(json.dumps(original), encoding='utf-8')
    try:
        result = process_file(source, tmp_path / 'out', TerritoryResolver(), recipes=store,
                              require_approved_recipe=True)
    except (ValueError, RuntimeError):
        return
    print('Receta cambiada, estado y valor:', result.preflight.recipe_status, result.data.loc[0, 'observ'])
    assert False, 'Se procesó una receta alterada con aprobación y hash antiguos'


def test_review_diff_before_value_matches_verified_base(tmp_path):
    territory, queue = review_fixture(tmp_path)
    frame = pd.read_excel(queue, sheet_name='revision', dtype=object)
    base = Path(frame.loc[0, 'output_file'])
    actual = pd.read_excel(base, sheet_name='datos_estandar').loc[0, 'observ']
    frame.loc[0, 'actual__observ'] = 'VALOR ANTERIOR FALSO'
    frame.to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    if packet.blockers:
        return
    diff = pd.read_csv(packet.diff_csv)
    before = diff.loc[diff['campo'].eq('observ'), 'antes'].iloc[0]
    print('Base verificada y antes presentado al aprobador:', actual, before)
    approve_review_packet(packet.directory, approver='bob', note='Comparación revisada')
    applied, _ = apply_review_packet(packet.directory, territory, actor='bob')
    assert applied.applied == 1
    assert before == actual, 'El diff confía en actual__ editable sin cotejar la base'


def web_review_fixture(tmp_path):
    app = create_api(tmp_path / 'web')
    state = app.state.session_store.create()
    source = tmp_path / 'source.xlsx'
    source_frame(barrio='BARRIO INEXISTENTE XYZ').to_excel(source, index=False)
    run = state.output_dir / 'ejecuciones' / 'run1'
    process_batch([source], run, TerritoryResolver(), require_approved_recipe=False)
    state.latest_run_dir = run
    app.state.session_store.save(state)
    return app, state


def save_decision(client, state, value):
    response = client.get(f'/api/sessions/{state.id}/reviews')
    assert response.status_code == 200, response.text
    records = response.json()['records']
    assert len(records) == 1
    records[0].update(decision='CORREGIR', corregir__observ=value,
                      justificacion_revision='Corrección documentada', revisor='alice')
    saved = client.put(f'/api/sessions/{state.id}/reviews', json={'records': records})
    assert saved.status_code == 200, saved.text


def propose(client, state):
    response = client.post(f'/api/sessions/{state.id}/reviews/propose',
                           json={'proposer': 'alice', 'note': 'Datos verificados'})
    assert response.status_code == 200 and response.json()['ok'], response.text
    return response.json()


def test_saving_new_decisions_invalidates_approved_packet(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app) as client:
        save_decision(client, state, 'DECISIÓN A')
        packet = propose(client, state)
        binding = {'packet_id': packet['packetId'], 'manifest_sha256': packet['manifestSha256']}
        approved = client.post(f'/api/sessions/{state.id}/reviews/approve',
                               json={'approver': 'bob', 'note': 'Aprobada la decisión A', **binding})
        assert approved.status_code == 200, approved.text
        save_decision(client, state, 'DECISIÓN B')
        response = client.post(f'/api/sessions/{state.id}/reviews/apply', json={'actor': 'bob', **binding})
        if response.status_code == 409:
            return
        assert response.status_code == 200, response.text
        result = response.json()
        applied = pd.read_excel(result['outputs'][0], sheet_name='datos_estandar').loc[0, 'observ']
        print('Valor guardado B, respuesta de aplicación y valor aplicado:', result['ok'], applied)
        assert False, 'Debe solicitar aprobación de la cola nueva antes de aplicar'


def test_approval_is_bound_to_packet_seen_by_reviewer(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app) as client:
        save_decision(client, state, 'PROPUESTA A')
        first = propose(client, state)
        save_decision(client, state, 'PROPUESTA B')
        second = propose(client, state)
        assert first['packetId'] != second['packetId']
        response = client.post(f'/api/sessions/{state.id}/reviews/approve', json={
            'approver': 'bob', 'note': 'Revisé solamente A', 'packet_id': first['packetId'], 'manifest_sha256': first['manifestSha256']})
        if response.status_code in (409, 422):
            return
        approved = json.loads((Path(second['directory']) / 'REVIEW_APPROVAL.json').read_text())
        print('Paquete que vio el aprobador / paquete aprobado:', first['packetId'], approved['subject_id'])
        assert False, 'El servidor ignora la identidad enviada y aprueba el paquete vigente B'


@pytest.mark.parametrize('metadata', [{'workers': 'inválido'}, []])
def test_corrupt_session_does_not_prevent_app_start(tmp_path, metadata):
    store = SessionStore(tmp_path / 'web')
    state = store.create()
    (state.root / '.session.json').write_text(json.dumps(metadata), encoding='utf-8')
    try:
        app = create_api(tmp_path / 'web')
    except (ValueError, AttributeError, TypeError) as exc:
        pytest.fail(f'Una sesión corrupta impide iniciar toda la API: {type(exc).__name__}: {exc}')
    assert app is not None


def test_restart_does_not_select_unfinished_run(tmp_path):
    import os
    from unittest.mock import patch
    store = SessionStore(tmp_path / 'web')
    state = store.create()
    source = tmp_path / 'source.xlsx'
    source_frame().to_excel(source, index=False)
    complete = state.output_dir / 'ejecuciones' / 'complete'
    process_batch([source], complete, TerritoryResolver(), require_approved_recipe=False)
    state.latest_run_dir = complete
    store.save(state)
    incomplete = complete.parent / 'incomplete'
    # Error real del flujo de finalización, inyectado después de procesar los datos.
    with patch('survey_ginf.batch.build_final_delivery', side_effect=OSError('fallo de cierre simulado')):
        with pytest.raises(OSError, match='cierre'):
            process_batch([source], incomplete, TerritoryResolver(), require_approved_recipe=False)
    assert (incomplete / 'MANIFIESTO_LOTE_GINF.json').is_file()
    assert not (incomplete / 'ATTESTATION_GINF.json').exists()
    os.utime(incomplete, (complete.stat().st_mtime + 10, complete.stat().st_mtime + 10))
    recovered = SessionStore(tmp_path / 'web').get(state.id)
    print('Última ejecución guardada / recuperada:', state.latest_run_dir, recovered.latest_run_dir)
    assert recovered.latest_run_dir == complete


def test_control_unchanged_recipe_processes(tmp_path):
    source = tmp_path / 'source.xlsx'
    source_frame().to_excel(source, index=False)
    frame = read_table(source)
    store = RecipeStore(tmp_path / 'recipes')
    store.save(schema_fingerprint(frame.columns), detect_mapping(frame).recipe,
               semantic_signature=semantic_signature(frame), approved=True)
    assert process_file(source, tmp_path / 'out', TerritoryResolver(), recipes=store,
                        require_approved_recipe=True).preflight.recipe_status == 'APPROVED'


def test_control_changed_base_blocks_proposal(tmp_path):
    _, queue = review_fixture(tmp_path)
    base = tmp_path / 'base.xlsx'
    with base.open('ab') as handle:
        handle.write(b'alterado')
    assert prepare_review_packet(queue, tmp_path / 'packets', proposer='alice').blockers


def test_control_valid_session_recovers(tmp_path):
    state = SessionStore(tmp_path).create()
    assert SessionStore(tmp_path).get(state.id).workers == 2


def test_current_packet_can_be_approved_and_applied(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app) as client:
        save_decision(client, state, 'VALOR VIGENTE')
        packet = propose(client, state)
        binding = {'packet_id': packet['packetId'], 'manifest_sha256': packet['manifestSha256']}
        response = client.post(f'/api/sessions/{state.id}/reviews/approve',
                               json={**binding, 'approver': 'bob', 'note': 'Paquete vigente revisado'})
        assert response.status_code == 200, response.text
        response = client.post(f'/api/sessions/{state.id}/reviews/apply', json={**binding, 'actor': 'bob'})
        assert response.status_code == 200, response.text
        result = response.json()
        assert pd.read_excel(result['outputs'][0], sheet_name='datos_estandar').loc[0, 'observ'] == 'VALOR VIGENTE'
        recovered = SessionStore(tmp_path / 'web').get(state.id)
        assert recovered.latest_run_dir == state.latest_run_dir


def test_wrong_manifest_or_missing_identity_cannot_approve(tmp_path):
    app, state = web_review_fixture(tmp_path)
    with TestClient(app) as client:
        save_decision(client, state, 'A')
        packet = propose(client, state)
        route = f'/api/sessions/{state.id}/reviews/approve'
        identity = {'approver': 'bob', 'note': 'Revisado'}
        assert client.post(route, json=identity).status_code == 422
        response = client.post(route, json={**identity, 'packet_id': packet['packetId'], 'manifest_sha256': '0' * 64})
        assert response.status_code == 409
        assert not (Path(packet['directory']) / 'REVIEW_APPROVAL.json').exists()


def test_missing_recipe_hash_requires_new_approval(tmp_path):
    from survey_ginf.schema import MappingRecipe
    store = RecipeStore(tmp_path)
    path = store.save('schema', MappingRecipe(id_source='GlobalID'), approved=True)
    saved = json.loads(path.read_text())
    del saved['recipe_sha256']
    path.write_text(json.dumps(saved), encoding='utf-8')
    assert not store.load_record('schema').approved
    assert store.load('schema', require_approved=True) is None


def test_duplicate_decisions_block_proposal(tmp_path):
    _, queue = review_fixture(tmp_path)
    rows = pd.read_excel(queue, sheet_name='revision', dtype=object)
    pd.concat([rows, rows], ignore_index=True).to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    assert any('DECISION_DUPLICADA' in blocker for blocker in packet.blockers)


def test_old_packet_requires_reproposal(tmp_path):
    _, queue = review_fixture(tmp_path)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    manifest = json.loads(packet.manifest_path.read_text())
    del manifest['validation_version']
    packet.manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(RuntimeError, match='validación anterior'):
        approve_review_packet(packet.directory, approver='bob', note='Revisado')


def test_damaged_metadata_preserved_and_other_session_available(tmp_path):
    store = SessionStore(tmp_path)
    damaged = store.create()
    healthy = store.create()
    raw = b'{"workers":"broken","resume":"false"}'
    (damaged.root / '.session.json').write_bytes(raw)
    recovered = SessionStore(tmp_path)
    assert recovered.get(healthy.id).workers == 2
    assert recovered.get(damaged.id).require_approved_recipe
    assert recovered.get(damaged.id).recovery_warnings
    assert next(damaged.root.glob('.session.invalid.*.json')).read_bytes() == raw
    assert (damaged.root / '.session.json').read_bytes() == raw


def test_publication_reservation_survives_process_boundaries(tmp_path):
    import subprocess
    from survey_ginf.publication_guard import PublicationReservation
    child = '''
from survey_ginf.publication_guard import PublicationReservation
try:
    with PublicationReservation("same-release"):
        print("UNEXPECTED")
except RuntimeError as exc:
    print(str(exc))
'''
    with PublicationReservation('same-release') as attempt:
        result = subprocess.run([sys.executable, '-c', child], capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stderr
        assert 'PUBLICACION_RESERVADA' in result.stdout
        attempt.update('CREATING')
    # El proceso original ya terminó su contexto; el resultado remoto es incierto.
    result = subprocess.run([sys.executable, '-c', child], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert 'PUBLICACION_RESERVADA' in result.stdout


def test_publication_failure_before_create_can_retry():
    from survey_ginf.publication_guard import PublicationReservation
    with pytest.raises(ValueError):
        with PublicationReservation('before-create'):
            raise ValueError('portal inaccesible antes de crear')
    with PublicationReservation('before-create'):
        pass


def test_remote_failure_keeps_draft_and_blocks_retry(tmp_path):
    service, candidate = release_fixture(tmp_path)
    created = []
    def create(**kwargs):
        created.append('draft1')
        def fail(**kwargs):
            raise RuntimeError('respuesta del portal incierta')
        return SimpleNamespace(properties={'id': 'draft1'}, publish=fail)
    service.gis = SimpleNamespace(users=service.gis.users, content=SimpleNamespace(search=lambda **kwargs: []))
    service.manager = SimpleNamespace(create=create)
    with pytest.raises(RuntimeError, match='Fallo la publicacion'):
        publish_release_candidate(service, candidate.directory)
    with pytest.raises(RuntimeError, match='PUBLICACION_RESERVADA'):
        publish_release_candidate(service, candidate.directory)
    assert created == ['draft1']
    receipt = next(candidate.directory.parent.glob('PUBLICATION_FAILED_*.json'))
    assert json.loads(receipt.read_text())['draft_form_item_id'] == 'draft1'
