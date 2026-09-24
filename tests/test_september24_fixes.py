import json
from decimal import Decimal

import pytest
from auth_client import TestClient
from openpyxl import Workbook, load_workbook

from survey_ginf.xlsform import patch_xlsform
from survey_ginf.prospective import prospective_blockers, _enforces_accuracy
from survey_ginf.territory import TerritoryResolver
from survey_ginf.survey_builder import build_pilot, _number_literal
from survey_ginf.web_api import create_api
from test_survey_builder import design


@pytest.mark.parametrize('original', [None, "pulldata('@geopoint',.,'x') < -75.5"])
def test_gps_control_applies_to_added_and_existing_points(tmp_path, original):
    wb = Workbook(); ws = wb.active; ws.title = 'survey'
    ws.append(['type', 'name', 'label', 'constraint', 'constraint_message'])
    if original:
        ws.append(['geopoint', 'gps', 'Ubicación', original, 'Zona autorizada'])
    else:
        ws.append(['text', 'respuesta', 'Respuesta'])
    source = tmp_path / 'source.xlsx'; output = tmp_path / 'output.xlsx'
    wb.save(source); wb.close()
    report = patch_xlsform(source, output, TerritoryResolver(), tmp_path/'media', tmp_path/'scripts',
                           gps_accuracy_threshold=5, gps_accuracy_block=True)
    wb = load_workbook(output); ws = wb['survey']; headers = [c.value for c in ws[1]]
    gps_row = next(r for r in range(2, ws.max_row+1) if ws.cell(r, headers.index('name')+1).value == report.geopoint)
    record = dict(zip(headers, [c.value for c in ws[gps_row]]))
    expected = "pulldata('@geopoint',.,'horizontalAccuracy') <= 5.0"
    assert record['body::accuracyThreshold'] == 5
    assert record['constraint'] == (f'({original}) and ({expected})' if original else expected)
    if original:
        assert 'Zona autorizada' in record['constraint_message']
    assert not any('precisión GPS' in message for message in prospective_blockers(output, report, accuracy=5, accuracy_block=True))
    # A later omission must be caught by inspection, even with valid requested options.
    ws.cell(gps_row, headers.index('constraint')+1).value = None
    wb.save(output); wb.close()
    assert any('formulario final' in message for message in prospective_blockers(output, report, accuracy=5, accuracy_block=True))


def test_accuracy_gate_does_not_accept_or_bypass():
    expected = "pulldata('@geopoint',.,'horizontalAccuracy') <= 5.0"
    assert _enforces_accuracy(f'(true()) and ({expected})', expected)
    assert not _enforces_accuracy(f'(false()) or (true()) and ({expected})', expected)
    assert not _enforces_accuracy(f'({expected}) or true()', expected)


@pytest.mark.parametrize('low,high', [(1.234567, 1.234568), (1234567, 1234568), (0.0000001234567, 0.0000001234568)])
def test_export_preserves_numeric_interval(tmp_path, low, high):
    d = design(questions=[dict(id='q_num', label='Medida', kind='decimal', minimum=low, maximum=high)])
    result = build_pilot(d, tmp_path)
    wb = load_workbook(tmp_path/result['id']/'encuesta.xlsx')
    rows = list(wb['survey'].values); h = rows[0]
    row = next(r for r in rows[1:] if r[h.index('name')] == 'q_num')
    literal_low, literal_high = row[h.index('constraint')].replace('. >= ', '').split(' and . <= ')
    assert Decimal(literal_low) == Decimal(str(low))
    assert Decimal(literal_high) == Decimal(str(high))
    wb.close()


@pytest.mark.parametrize('bad_receipt', ['{', 'null', '{}', '{"assessment": []}'])
def test_corrupt_receipt_does_not_prevent_recovery_or_save(tmp_path, bad_receipt):
    app = create_api(tmp_path); state = app.state.session_store.create()
    base = f'/api/sessions/{state.id}/designer'; payload = design().model_dump()
    with TestClient(app) as client:
        assert client.put(base, json=payload).status_code == 200
        good = client.post(base+'/build', json=payload).json()
        bad_dir = state.root/'survey_pilots'/('f'*32); bad_dir.mkdir()
        (bad_dir/'receipt.json').write_text(bad_receipt, encoding='utf-8')
        restored = client.get(base)
        assert restored.status_code == 200
        assert restored.json()['bundle']['id'] == good['id']
        assert restored.json()['warnings']
        assert client.put(base+'?revision=1', json=payload).status_code == 200
        assert client.put(base+'?revision=1', json=payload).status_code == 409
        assert client.get(base+'/'+good['id']+'/download').status_code == 200
