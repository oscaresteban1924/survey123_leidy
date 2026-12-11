from openpyxl import load_workbook

from scripts.build_connect_validation import validation_design
from survey_ginf.survey_builder import build_pilot
from survey_ginf.design_fidelity import verify_design_export
from survey_ginf.xlsform_pages import normalize_pages


def test_paged_catalog_covers_institutional_questions_and_repeats(tmp_path):
    design = validation_design()
    result = build_pilot(design, tmp_path)
    path = tmp_path / result['id'] / 'encuesta.xlsx'
    workbook = load_workbook(path)
    sheet = workbook['survey']
    headers = [cell.value for cell in sheet[1]]
    rows = [dict(zip(headers, row)) for row in sheet.iter_rows(min_row=2, values_only=True)]
    stack = []
    for row in rows:
        kind = row['type']
        if kind in ('begin group', 'begin repeat'):
            stack.append(row)
        elif kind in ('end group', 'end repeat'):
            stack.pop()
        else:
            assert any(r.get('appearance') == 'field-list' for r in stack), row['name']
        if row['name'] in ('m_geopoint', 'm_geotrace', 'm_geoshape'):
            assert kind == 'begin repeat'
            assert row['appearance'] == 'field-list'
    assert not stack
    original = list(sheet.values)
    normalize_pages(sheet)
    assert list(sheet.values) == original
    workbook.close()
    assert verify_design_export(design, path)['ok']


def test_fidelity_rejects_missing_institutional_page(tmp_path):
    design = validation_design()
    result = build_pilot(design, tmp_path)
    path = tmp_path / result['id'] / 'encuesta.xlsx'
    workbook = load_workbook(path)
    sheet = workbook['survey']
    headers = {cell.value: cell.column for cell in sheet[1]}
    for row in range(2, sheet.max_row + 1):
        if sheet.cell(row, headers['name']).value == 'ginf_page_1':
            sheet.cell(row, headers['appearance']).value = None
    workbook.save(path)
    workbook.close()
    result = verify_design_export(design, path)
    assert not result['ok']
    assert any('ubicacion_gps: pregunta fuera de una página' in x for x in result['differences'])
