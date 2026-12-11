"""Regresiones de los defectos encontrados en la auditoría de 7.2.3.

Ejecutar: .venv/Scripts/python.exe -m pytest tests/test_audit_regressions.py -v
Todos los datos son sintéticos y se escriben en temporales de pytest.
"""
import json
from unittest.mock import patch

import pandas as pd
import pytest
from auth_client import TestClient

from survey_ginf.batch import process_batch, process_file
from survey_ginf.custom_rules import load_rulepack
from survey_ginf.governance import GovernanceLedger
from survey_ginf.harmonizer import harmonize_dataframe
from survey_ginf.io_utils import file_sha256, read_table, write_normalized_xlsx
from survey_ginf.quality import evaluate_quality
from survey_ginf.policy import QualityPolicy
from survey_ginf.review import write_review_queue
from survey_ginf.review_control import (
    apply_review_packet, approve_review_packet, prepare_review_packet,
)
from survey_ginf.schema import MappingRecipe
from survey_ginf.territory import TerritoryResolver
from survey_ginf.web_api import create_api


def source_frame(identifier='g1', barrio='Santo Domingo Savio No. 1'):
    return pd.DataFrame([{
        'GlobalID': identifier, 'Comuna': 'Popular', 'Barrio': barrio,
        'longitud': -75.56, 'latitud': 6.24,
        'CreationDate': '2026-08-25 10:00:00', 'observ': 'original',
    }])


def review_fixture(root, justification='Revisión documentada'):
    territory = TerritoryResolver()
    data = source_frame(barrio='BARRIO INEXISTENTE XYZ')
    recipe = MappingRecipe(id_source='GlobalID', comuna_source='Comuna',
                           barrio_sources=['Barrio'], lon_source='longitud',
                           lat_source='latitud', fecha_source='CreationDate',
                           observ_source='observ')
    normalized = harmonize_dataframe(data, recipe, territory)
    quality = evaluate_quality(normalized.data, normalized.provenance, territory)
    output = root / 'base.xlsx'
    write_normalized_xlsx(normalized.data, output, quality.rows, original=data)
    queue = write_review_queue([(root / 'source.xlsx', normalized.data, quality.rows,
                                 output, file_sha256(output), 'synthetic', 'run')], root)
    q = pd.read_excel(queue, sheet_name='revision').astype(object)
    assert len(q) == 1
    q.loc[0, 'decision'] = 'CORREGIR'
    q.loc[0, 'corregir__observ'] = 'cambio aprobado'
    q.loc[0, 'justificacion_revision'] = justification
    q.to_excel(queue, sheet_name='revision', index=False)
    return territory, queue


def test_reject_snapshot_modified_after_approval(tmp_path):
    territory, queue = review_fixture(tmp_path)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    q = pd.read_excel(packet.queue_snapshot, sheet_name='revision').astype(object)
    q.loc[0, 'corregir__observ'] = 'CAMBIO NO APROBADO'
    q.to_excel(packet.queue_snapshot, sheet_name='revision', index=False)
    with pytest.raises((ValueError, RuntimeError), match='(?i)(hash|snapshot|cambi|alter|integr)'):
        result, _ = apply_review_packet(packet.directory, territory, actor='bob')
        actual = pd.read_excel(result.outputs[0], sheet_name='datos_estandar')
        print('Valor aplicado sin aprobación:', actual.loc[0, 'observ'])


def test_blank_justification_blocks_review_packet(tmp_path):
    _, queue = review_fixture(tmp_path, justification='')
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    assert packet.status == 'BLOCKED', packet
    assert any(x.startswith('SIN_JUSTIFICACION') for x in packet.blockers)


def test_fallback_port_allows_same_origin_posts(tmp_path):
    client = TestClient(create_api(tmp_path), base_url='http://127.0.0.1:54321')
    response = client.post('/api/sessions', headers={'Origin': 'http://127.0.0.1:54321'})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize('extension', ['xlsx', 'csv'])
def test_text_ids_are_preserved_on_input(tmp_path, extension):
    path = tmp_path / f'source.{extension}'
    data = source_frame(identifier='00123')
    if extension == 'xlsx':
        data.to_excel(path, index=False)
    else:
        data.to_csv(path, index=False)
    actual = read_table(path)
    assert str(actual.loc[0, 'GlobalID']) == '00123', repr(actual.loc[0, 'GlobalID'])


@pytest.mark.parametrize('workers', [1, 2])
def test_batch_keeps_distinct_sources_with_same_basename(tmp_path, workers):
    paths = []
    for directory, identifier in [('a', 'g1'), ('b', 'g2')]:
        path = tmp_path / directory / 'survey.xlsx'
        path.parent.mkdir()
        source_frame(identifier).to_excel(path, index=False)
        paths.append(path)
    _, manifest_path, manifest = process_batch(paths, tmp_path / 'out', TerritoryResolver(),
                                              require_approved_recipe=False, resume=False, workers=workers)
    assert list(manifest['estado_lote']) == ['PROCESADO', 'PROCESADO'], manifest.to_dict('records')
    layers = json.loads((tmp_path / 'out' / 'ENTREGA_FINAL_GINF' / 'INDICE_ENTREGA_GINF.json').read_text())['capas']
    assert len({row['tabla_xlsx'] for row in layers}) == 2, layers
    for row in manifest.to_dict('records'):
        assert file_sha256(row['salida']) == row['output_sha256']
    assert {pd.read_excel(row['salida']).loc[0, 'id_enc'] for row in manifest.to_dict('records')} == {'g1', 'g2'}


def test_cache_rejects_modified_audit(tmp_path):
    source = tmp_path / 'source.xlsx'
    source_frame(barrio='BARRIO INEXISTENTE XYZ').to_excel(source, index=False)
    ledger = GovernanceLedger(tmp_path / 'control.sqlite')
    first = process_file(source, tmp_path / 'out', TerritoryResolver(), ledger=ledger)
    audit = pd.read_csv(first.audit_csv)
    assert audit.loc[0, 'estado'] == 'REQUIERE_REVISION'
    audit.loc[0, 'estado'] = 'CONFORME_VERIFICABLE'
    audit.to_csv(first.audit_csv, index=False)
    second = process_file(source, tmp_path / 'out', TerritoryResolver(), ledger=ledger)
    assert not second.cache_hit, second.audit['estado'].tolist()


def test_review_keeps_custom_error_rule(tmp_path):
    source = tmp_path / 'source.xlsx'
    source_frame().to_excel(source, index=False)
    rules = tmp_path / 'rules.toml'
    rules.write_text('[rulepack]\nid="AUDIT"\nversion="1"\n[[rule]]\nid="AUDIT-OBS"\nfield="observ"\noperator="allowed_values"\nvalues=["VALIDADO"]\nseverity="ERROR"\nmessage="Solo VALIDADO"\n', encoding='utf-8')
    territory = TerritoryResolver()
    result = process_file(source, tmp_path / 'out', territory, rulepack=load_rulepack(rules))
    assert result.audit.loc[0, 'estado'] == 'REQUIERE_REVISION'
    queue = write_review_queue([(source, result.data, result.audit, result.output,
                                 result.output_sha256, file_sha256(source), 'run')], tmp_path)
    q = pd.read_excel(queue, sheet_name='revision').astype(object)
    q.loc[0, 'decision'] = 'APROBAR_SIN_CAMBIO'
    q.loc[0, 'justificacion_revision'] = 'Aceptar sin ocultar el hallazgo técnico'
    q.to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    applied, _ = apply_review_packet(packet.directory, territory, actor='bob')
    audit = pd.read_excel(applied.outputs[0], sheet_name='auditoria')
    assert audit.loc[0, 'estado'] == 'REQUIERE_REVISION', audit[['estado', 'hallazgos']].to_dict('records')
    assert 'AUDIT-OBS' in str(audit.to_dict('records'))


@pytest.mark.parametrize('origin', ['https://evil.example', 'null', 'http://127.0.0.1:54322'])
def test_fallback_port_still_rejects_foreign_origins(tmp_path, origin):
    client = TestClient(create_api(tmp_path), base_url='http://127.0.0.1:54321')
    assert client.post('/api/sessions', headers={'Origin': origin}).status_code == 403


def test_modified_diff_rejected_before_apply(tmp_path):
    territory, queue = review_fixture(tmp_path)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    packet.diff_csv.write_text('alterado', encoding='utf-8')
    with pytest.raises(RuntimeError, match='diff'):
        apply_review_packet(packet.directory, territory)
    assert not list(tmp_path.glob('*_REVISADO.xlsx'))


def test_apply_uses_verified_bytes_even_if_disk_changes(tmp_path):
    from survey_ginf.review import apply_review_queue
    territory, queue = review_fixture(tmp_path)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    def change_after_verification(*args, **kwargs):
        q = pd.read_excel(packet.queue_snapshot, sheet_name='revision', dtype=object)
        q.loc[0, 'corregir__observ'] = 'alterado después de verificar'
        q.to_excel(packet.queue_snapshot, sheet_name='revision', index=False)
        return apply_review_queue(*args, **kwargs)
    with patch('survey_ginf.review_control.apply_review_queue', side_effect=change_after_verification):
        applied, _ = apply_review_packet(packet.directory, territory)
    assert pd.read_excel(applied.outputs[0]).loc[0, 'observ'] == 'cambio aprobado'


@pytest.mark.parametrize('sidecar', ['audit_csv', 'summary_json', 'lineage_csv', 'lineage_json'])
def test_cache_validates_every_sidecar(tmp_path, sidecar):
    source = tmp_path / 'source.xlsx'
    source_frame().to_excel(source, index=False)
    ledger = GovernanceLedger(tmp_path / 'control.sqlite')
    territory = TerritoryResolver()
    first = process_file(source, tmp_path / 'out', territory, ledger=ledger)
    assert process_file(source, tmp_path / 'out', territory, ledger=ledger).cache_hit
    getattr(first, sidecar).write_text('alterado', encoding='utf-8')
    assert not process_file(source, tmp_path / 'out', territory, ledger=ledger).cache_hit


def test_original_policy_survives_review_without_external_file(tmp_path):
    source = tmp_path / 'source.xlsx'
    source_frame(barrio='BARRIO INEXISTENTE XYZ').to_excel(source, index=False)
    policy = QualityPolicy(review_score_threshold=99.0, coordinate_tolerance_m=0.2)
    territory = TerritoryResolver()
    first = process_file(source, tmp_path / 'out', territory, policy=policy)
    queue = write_review_queue([(source, first.data, first.audit, first.output,
                                 first.output_sha256, file_sha256(source), 'run')], tmp_path)
    q = pd.read_excel(queue, sheet_name='revision', dtype=object)
    q.loc[0, 'decision'] = 'APROBAR_SIN_CAMBIO'
    q.loc[0, 'justificacion_revision'] = 'Excepción documentada'
    q.to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    applied, _ = apply_review_packet(packet.directory, territory)
    audit = pd.read_excel(applied.outputs[0], sheet_name='auditoria')
    assert audit.loc[0, 'policy_fingerprint'] == policy.fingerprint
    with pytest.raises(RuntimeError, match='política'):
        apply_review_packet(packet.directory, territory, policy=QualityPolicy())


@pytest.mark.parametrize('identifier', ['00123', 'NA', 'N/A'])
def test_ids_survive_cache_and_review_queue(tmp_path, identifier):
    source = tmp_path / 'source.xlsx'
    source_frame(identifier=identifier, barrio='BARRIO INEXISTENTE XYZ').to_excel(source, index=False)
    territory = TerritoryResolver()
    ledger = GovernanceLedger(tmp_path / 'control.sqlite')
    first = process_file(source, tmp_path / 'out', territory, ledger=ledger)
    cached = process_file(source, tmp_path / 'out', territory, ledger=ledger)
    assert cached.cache_hit
    assert cached.data.loc[0, 'id_enc'] == identifier
    queue = write_review_queue([(source, None, None, first.output, first.output_sha256,
                                 file_sha256(source), 'run', first.audit_csv)], tmp_path)
    q = pd.read_excel(queue, sheet_name='revision', dtype=object, keep_default_na=False)
    assert q.loc[0, 'record_id'] == identifier
    q.loc[0, 'decision'] = 'APROBAR_SIN_CAMBIO'
    q.loc[0, 'justificacion_revision'] = 'Excepción documentada'
    q.to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Verificado')
    result, _ = apply_review_packet(packet.directory, territory)
    assert pd.read_excel(result.outputs[0], dtype=object, keep_default_na=False).loc[0, 'id_enc'] == identifier
