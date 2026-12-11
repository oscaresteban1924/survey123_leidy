"""Regresiones de los nueve hallazgos de la auditoría profunda.

Datos temporales y servicios ArcGIS simulados; no publica ni modifica producción.
"""
import sys
from pathlib import Path
from datetime import time
from types import SimpleNamespace

import pandas as pd
import pytest
from auth_client import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from test_audit_regressions import source_frame, review_fixture
from test_v71_audit import catalogs, xlsform, PublishService, Published
from survey_ginf.custom_rules import CustomRule, RulePack, evaluate_rulepack
from survey_ginf.io_utils import read_table, file_sha256
from survey_ginf.harmonizer import harmonize_dataframe
from survey_ginf.schema import MappingRecipe
from survey_ginf.territory import TerritoryResolver
from survey_ginf.release import build_release_candidate, approve_release_candidate, verify_release_candidate, publish_release_candidate
from survey_ginf.review_control import prepare_review_packet, approve_review_packet, apply_review_packet
from survey_ginf.batch import process_batch
from survey_ginf.attestation import verify_attestation
from survey_ginf.web_api import create_api
import json


@pytest.mark.parametrize('missing', ['field', 'when_field'])
def test_error_rule_reports_missing_configuration(missing):
    args = dict(rule_id='EDAD', field='edad', operator='range', severity='ERROR', min_value=18)
    args[missing] = 'columna_inexistente'
    hits = evaluate_rulepack(pd.DataFrame({'edad': [10]}), RulePack(rules=(CustomRule(**args),)))
    print('Hallazgos con configuración inválida:', hits.to_dict('records'))
    assert not hits.empty, 'La regla ERROR desaparece silenciosamente'


@pytest.mark.parametrize('extension', ['xlsx', 'csv'])
def test_literal_na_survives_input(tmp_path, extension):
    path = tmp_path / ('source.' + extension)
    frame = source_frame('NA')
    if extension == 'xlsx': frame.to_excel(path, index=False)
    else: frame.to_csv(path, index=False)
    actual = read_table(path).loc[0, 'GlobalID']
    print('Identificador leído:', repr(actual))
    assert actual == 'NA'


def test_excel_native_time_survives_normalization(tmp_path):
    frame = source_frame()
    frame['inicio'] = [time(9, 30, 15)]
    path = tmp_path / 'source.xlsx'
    frame.to_excel(path, index=False)
    from openpyxl import load_workbook
    wb = load_workbook(path)
    wb.active.cell(2, len(frame.columns), time(9, 30, 15))
    wb.save(path)
    wb.close()
    loaded = read_table(path)
    assert loaded.loc[0, 'inicio'] == time(9, 30, 15)
    result = harmonize_dataframe(loaded, MappingRecipe(id_source='GlobalID', start_source='inicio'), TerritoryResolver())
    print('Hora original/normalizada:', loaded.loc[0, 'inicio'], result.data.loc[0, 'hr_inicio'])
    assert result.data.loc[0, 'hr_inicio'] == '09:30:15'


def release_fixture(root):
    c, b = catalogs(root)
    x = root / 'source.xlsx'
    xlsform(x)
    service = PublishService(x)
    candidate = build_release_candidate(service, 'src1', TerritoryResolver(c, b), root / 'releases',
                                        use_js_projection=False, prepared_by='alice')
    approve_release_candidate(candidate.directory, approver='bob', note='Revisión independiente de prueba')
    assert verify_release_candidate(candidate.directory)['ok']
    return service, candidate


def test_reserved_filename_in_media_is_not_exempt(tmp_path):
    _, candidate = release_fixture(tmp_path)
    (candidate.directory / 'media' / 'RELEASE_APPROVAL.json').write_text('{"extra":true}')
    result = verify_release_candidate(candidate.directory)
    print('Verificación con archivo extra en media:', result['ok'], result['failures'])
    assert not result['ok']


def test_publish_uses_only_verified_bytes(tmp_path):
    service, candidate = release_fixture(tmp_path)
    form = candidate.directory / 'form' / 'standardized.xlsx'
    approved_hash = file_sha256(form)
    observed = []
    def search(**kwargs):
        # Simula una edición local mientras la consulta remota está en curso.
        from openpyxl import load_workbook
        wb = load_workbook(form)
        wb['survey']['C2'] = 'ETIQUETA NO APROBADA'
        wb.save(form)
        wb.close()
        return []
    class CapturingSurvey:
        properties = {'id': 'draft-simulado'}
        def publish(self, **kwargs):
            observed.append(file_sha256(Path(kwargs['xlsform'])))
            return Published()
    service.gis = SimpleNamespace(users=service.gis.users, content=SimpleNamespace(search=search))
    service.manager = SimpleNamespace(create=lambda **kwargs: CapturingSurvey())
    try:
        publish_release_candidate(service, candidate.directory)
    except RuntimeError:
        assert not observed, 'El bloqueo llegó después de publicar'
        return
    print('Hash aprobado/publicado:', approved_hash, observed)
    assert observed == [approved_hash]


def test_second_packet_preserves_first_review_output(tmp_path):
    territory, queue = review_fixture(tmp_path)
    first = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(first.directory, approver='bob', note='Primera revisión verificada')
    result, _ = apply_review_packet(first.directory, territory, actor='bob')
    first_output = result.outputs[0]
    first_hash = file_sha256(first_output)
    frame = pd.read_excel(queue, sheet_name='revision', dtype=object)
    frame.loc[0, 'corregir__observ'] = 'segunda revisión'
    frame.to_excel(queue, sheet_name='revision', index=False)
    second = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(second.directory, approver='bob', note='Segunda revisión verificada')
    result2, _ = apply_review_packet(second.directory, territory, actor='bob')
    print('Salidas de paquetes distintos:', first_output, result2.outputs[0])
    assert file_sha256(first_output) == first_hash, 'La segunda revisión sobrescribió la primera'
    receipt = json.loads(result.receipt_json.read_text(encoding='utf-8'))
    assert receipt['outputs_sha256'][str(first_output)] == first_hash
    assert result2.outputs[0] != first_output


def test_reused_delivery_contains_only_current_batch(tmp_path):
    sources = []
    for name in ('a', 'b'):
        path = tmp_path / (name + '.xlsx')
        source_frame(name).to_excel(path, index=False)
        sources.append(path)
    out = tmp_path / 'out'
    territory = TerritoryResolver()
    for batch in (sources, sources[:1]):
        _, _, manifest = process_batch(batch, out, territory, require_approved_recipe=False, resume=False)
        assert set(manifest['estado_lote']) == {'PROCESADO'}
    delivery = out / 'ENTREGA_FINAL_GINF'
    index = json.loads((delivery / 'INDICE_ENTREGA_GINF.json').read_text())
    listed = {layer['tabla_xlsx'] for layer in index['capas']}
    present = {p.relative_to(delivery).as_posix() for p in (delivery / 'TABLAS_XLSX').glob('*.xlsx')}
    seal = verify_attestation(delivery / 'ATTESTATION_GINF.json')
    print('Tablas indexadas/presentes; sello:', listed, present, seal['ok'])
    assert present == listed, 'La entrega conserva tablas de entradas excluidas del lote actual'
    assert seal['ok']
    assert len(list((delivery / 'CAPAS_SHP').rglob('*.shp'))) == 1
    assert len(list((delivery / 'CAPAS_SHP').glob('*.zip'))) == 1
    assert len(list((delivery / 'FUENTES_ORIGINALES').glob('*.xlsx'))) == 1


def test_web_mapping_supports_equal_structure_different_sheet_names(tmp_path):
    with TestClient(create_api(tmp_path / 'web')) as client:
        sid = client.post('/api/sessions').json()['id']
        for name in ('Hoja_A', 'Hoja_B'):
            path = tmp_path / (name + '.xlsx')
            source_frame().to_excel(path, sheet_name=name, index=False)
            with path.open('rb') as handle:
                response = client.post(f'/api/sessions/{sid}/files', files=[('files', (path.name, handle))])
            assert response.status_code == 200, response.text
        analysis = client.post(f'/api/sessions/{sid}/analyze').json()
        for structure in analysis['structures']:
            values = {f['name']: f['selected'] for f in structure['fields']}
            response = client.put(f"/api/sessions/{sid}/structures/{structure['fingerprint']}/mapping",
                                  json={'values': values, 'actor': 'alice', 'approval_note': 'Mapeo de prueba verificado'})
            assert response.status_code == 200, response.text
        response = client.post(f'/api/sessions/{sid}/run')
        print('Resultado con hojas diferentes:', response.status_code,
              [(r['archivo'], r['estado_lote'], r['error']) for r in response.json().get('manifest', [])])
        assert response.status_code == 200
        assert response.json()['ok']
        assert len(response.json()['layers']) == 2


def test_review_failure_leaves_no_partial_outputs(tmp_path):
    parts = []
    for name in ('a', 'b'):
        root = tmp_path / name
        root.mkdir()
        territory, queue = review_fixture(root)
        parts.append(pd.read_excel(queue, sheet_name='revision', dtype=object))
    queue = tmp_path / 'combined.xlsx'
    pd.concat(parts, ignore_index=True).to_excel(queue, sheet_name='revision', index=False)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Dos archivos verificados')
    # El segundo artefacto cambia después de aprobar: debe abortar toda la aplicación.
    second_base = tmp_path / 'b' / 'base.xlsx'
    with second_base.open('ab') as handle:
        handle.write(b'changed-after-approval')
    with pytest.raises(RuntimeError, match='cambio'):
        apply_review_packet(packet.directory, territory, actor='bob')
    leftovers = list(tmp_path.rglob('*_REVISADO.xlsx'))
    print('Salidas después de abortar; recibo:', leftovers, (packet.directory / 'APPLY_RECEIPT.json').exists())
    assert not leftovers, 'Se aplicó parcialmente una operación que informó fallo'


def test_control_valid_error_rule_detects_underage():
    rule = CustomRule(rule_id='EDAD', field='edad', operator='range', severity='ERROR', min_value=18)
    hits = evaluate_rulepack(pd.DataFrame({'edad': [10]}), RulePack(rules=(rule,)))
    assert len(hits) == 1
    assert hits.iloc[0]['severity'] == 'ERROR'


def test_control_normal_extra_file_is_rejected(tmp_path):
    _, candidate = release_fixture(tmp_path)
    (candidate.directory / 'media' / 'extra.json').write_text('{}')
    assert not verify_release_candidate(candidate.directory)['ok']


def test_review_write_failure_is_atomic(tmp_path, monkeypatch):
    import survey_ginf.review as review
    frames = []
    for name in ('a', 'b'):
        directory = tmp_path / name
        directory.mkdir()
        territory, queue = review_fixture(directory)
        frames.append(pd.read_excel(queue, sheet_name='revision', dtype=object))
    queue = tmp_path / 'combined.xlsx'
    pd.concat(frames, ignore_index=True).to_excel(queue, sheet_name='revision', index=False)
    original_write = review.write_normalized_xlsx
    calls = []
    def fail_second(*args, **kwargs):
        calls.append(args[1])
        if len(calls) == 2:
            raise OSError('disco simulado sin espacio')
        return original_write(*args, **kwargs)
    monkeypatch.setattr(review, 'write_normalized_xlsx', fail_second)
    with pytest.raises(OSError, match='disco'):
        review.apply_review_queue(queue, territory)
    assert len(calls) == 2
    assert not list(tmp_path.rglob('*_REVISADO.xlsx'))
    assert not list(tmp_path.glob('REVISION_*'))
    assert not list(tmp_path.rglob('RECIBO_REVISION_GINF.json'))


def test_reapplying_packet_cannot_overwrite_result(tmp_path):
    territory, queue = review_fixture(tmp_path)
    packet = prepare_review_packet(queue, tmp_path / 'packets', proposer='alice')
    approve_review_packet(packet.directory, approver='bob', note='Revisión verificada')
    result, receipt = apply_review_packet(packet.directory, territory, actor='bob')
    protected = {p: file_sha256(p) for p in [*result.outputs, result.receipt_json, receipt]}
    with pytest.raises(RuntimeError, match='ya fue aplicada'):
        apply_review_packet(packet.directory, territory, actor='bob')
    assert all(file_sha256(p) == expected for p, expected in protected.items())


def test_failed_delivery_rebuild_preserves_previous_delivery(tmp_path):
    from survey_ginf.spatial_export import build_final_delivery
    source = tmp_path / 'a.xlsx'
    source_frame().to_excel(source, index=False)
    out = tmp_path / 'out'
    _, manifest_path, _ = process_batch([source], out, TerritoryResolver(), require_approved_recipe=False)
    delivery = out / 'ENTREGA_FINAL_GINF'
    before = {p.relative_to(delivery): file_sha256(p) for p in delivery.rglob('*') if p.is_file()}
    payload = json.loads(manifest_path.read_text(encoding='utf-8'))
    payload['resultados'][0]['output_sha256'] = 'incorrecto'
    with pytest.raises(IOError, match='manifiesto'):
        build_final_delivery(out, payload)
    after = {p.relative_to(delivery): file_sha256(p) for p in delivery.rglob('*') if p.is_file()}
    assert after == before
    assert verify_attestation(delivery / 'ATTESTATION_GINF.json')['ok']


def test_publish_snapshot_captures_media_scripts_and_info(tmp_path):
    from test_v71_audit import AssetService
    c, b = catalogs(tmp_path)
    x = tmp_path / 'source.xlsx'
    xlsform(x)
    class WithScript(AssetService):
        def _extract_source(self, source, temporary):
            xls, info, media, scripts = super()._extract_source(source, temporary)
            (scripts / 'calculation.js').write_text('return 1;')
            return xls, info, media, scripts
    candidate = build_release_candidate(WithScript(x), 'src1', TerritoryResolver(c, b),
                                        tmp_path / 'releases', use_js_projection=False, prepared_by='alice')
    approve_release_candidate(candidate.directory, approver='bob', note='Contenido completo verificado')
    expected_info = json.loads((candidate.directory / 'info.json').read_text())
    observed = []
    def search(**kwargs):
        (candidate.directory / 'media' / 'asset.txt').write_text('changed')
        (candidate.directory / 'scripts' / 'calculation.js').write_text('return 999;')
        (candidate.directory / 'info.json').write_text('{}')
        return []
    class Capture:
        properties = {'id': 'draft'}
        def publish(self, **kwargs):
            assert Path(kwargs['media'], 'asset.txt').read_bytes() == b'asset'
            assert Path(kwargs['scripts'], 'calculation.js').read_text() == 'return 1;'
            assert kwargs['info'] == expected_info
            observed.append(True)
            return Published()
    service = PublishService(x)
    service.gis = SimpleNamespace(users=service.gis.users, content=SimpleNamespace(search=search))
    service.manager = SimpleNamespace(create=lambda **kwargs: Capture())
    receipt = publish_release_candidate(service, candidate.directory)
    assert observed == [True]
    assert receipt.receipt_path.is_file()


def test_rule_schema_error_blocks_processing(tmp_path):
    from survey_ginf.batch import process_file
    source = tmp_path / 'source.xlsx'
    source_frame().to_excel(source, index=False)
    rule = CustomRule(rule_id='MISSING', field='id_enc', operator='regex', pattern='.*',
                      severity='ERROR', when_field='missing')
    with pytest.raises(ValueError, match='RULEPACK_SCHEMA_ERROR'):
        process_file(source, tmp_path / 'out', TerritoryResolver(), rulepack=RulePack(rules=(rule,)))
    assert not list((tmp_path / 'out').glob('*_GINF.xlsx'))
