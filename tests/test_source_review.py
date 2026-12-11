import io
import pandas as pd
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.source_review import review_sources


def test_review_duplicates_empty_cells_and_schema_without_mutation(tmp_path):
    first = tmp_path / 'a.csv'
    first.write_text('GlobalID,longitud,latitud,vacio\ng1,-75.5,6.2,\ng1,-75.5,6.2,\n,-75.6,6.3,\n', encoding='utf-8')
    second = tmp_path / 'b.csv'; second.write_bytes(first.read_bytes())
    third = tmp_path / 'c.csv'; third.write_text('GlobalID,otra\ng2,x\n', encoding='utf-8')
    before = first.read_bytes()
    result = review_sources({'a':first,'b':second,'c':third}, {}, {})
    assert result['total_rows'] == 7
    assert result['duplicate_files'] == [['a','b']]
    assert result['schema_count'] == 2
    assert result['common_columns'] == ['GlobalID']
    item = result['files'][0]
    assert item['repeated_rows'] == 2
    assert item['repeated_ids'] == 2
    assert item['missing_ids'] == 1
    assert item['empty_columns'] == ['vacio']
    assert first.read_bytes() == before


def test_bad_source_does_not_hide_other_sources_and_no_id_is_not_zero(tmp_path):
    broken = tmp_path / 'bad.xlsx'; broken.write_bytes(b'broken')
    valid = tmp_path / 'good.csv'; valid.write_text('respuesta\ntexto\n', encoding='utf-8')
    result = review_sources({'bad':broken,'good':valid}, {}, {})
    assert result['unreadable'] == 1
    assert result['readable'] == 1
    assert result['files'][1]['repeated_ids'] is None
    assert result['files'][1]['missing_ids'] is None


def test_profile_sampling_is_explicit_and_preview_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr('survey_ginf.source_review.PROFILE_LIMIT',2)
    source = tmp_path / 'large.csv'
    pd.DataFrame({'GlobalID':['a','b','b'], 'text':['x'*250,'y','z']}).to_csv(source,index=False)
    item = review_sources({'a':source},{},{})['files'][0]
    assert item['sampled'] and item['checked_rows'] == 2 and item['rows'] == 3
    assert item['repeated_ids'] == 0
    assert len(item['preview'][0]['text']) == 200


def test_workbook_reports_selected_and_other_sheets(tmp_path):
    source = tmp_path / 'book.xlsx'
    with pd.ExcelWriter(source) as writer:
        pd.DataFrame({'GlobalID':['a'], 'longitud':[-75.5]}).to_excel(writer,sheet_name='Datos',index=False)
        pd.DataFrame({'nota':['Ejemplo']}).to_excel(writer,sheet_name='Notas',index=False)
    item = review_sources({'a':source},{},{})['files'][0]
    assert item['sheet'] == 'Datos'
    assert item['available_sheets'] == ['Datos','Notas']
    assert any('varias hojas' in text for text in item['warnings'])


def test_review_endpoint_and_empty_session(tmp_path):
    app = create_api(tmp_path)
    with TestClient(app) as client:
        session = client.post('/api/sessions').json()['id']
        base = f'/api/sessions/{session}'
        assert client.get(base+'/source-review').json()['total_rows'] == 0
        uploaded = client.post(base+'/files', files=[('files',('test.csv',b'GlobalID,longitud,latitud\na,-75.5,6.2\n'))])
        assert uploaded.status_code == 200
        report = client.get(base+'/source-review')
        assert report.status_code == 200
        assert report.json()['total_rows'] == 1
        assert report.json()['files'][0]['name'] == 'test.csv'
