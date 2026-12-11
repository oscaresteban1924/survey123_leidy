import io
import math
import re

import pytest
from openpyxl import Workbook, load_workbook
from pyproj import Proj
from lxml import etree
from auth_client import TestClient

from survey_ginf.district_template import base_rows, complete_missing, validate_base
from survey_ginf.web_api import create_api


def original():
    w = Workbook(); s = w.active; s.title = 'survey'
    s.append(['type', 'name', 'label', 'relevant', 'calculation'])
    s.append(['geopoint', 'residence', 'Dirección de la organización'])
    s.append(['text', 'comuna_participacion', 'Comuna sobre la que opina'])
    s.append(['start', 'started', 'Inicio'])
    c = w.create_sheet('choices'); c.append(['list_name', 'name', 'label'])
    c.append(['original', 'one', 'Original'])
    out = io.BytesIO(); w.save(out); return out.getvalue()


def test_completion_preserves_original_and_is_idempotent():
    data = original(); result, report = complete_missing(data)
    a = load_workbook(io.BytesIO(data)); b = load_workbook(io.BytesIO(result))
    for sheet in a:
        for row in sheet:
            for cell in row:
                assert cell.value == b[sheet.title][cell.coordinate].value
    records = {r[1]:r for r in b['survey'].values if r[1]}
    assert records['d_hr_fin'][0] == 'end'
    assert records['d_observ'][0] == 'text'
    assert 'd_inicio_dt' not in records
    assert '${started}' in str(records['d_fecha'])
    assert '${residence}' in str(records['d_latitud'])
    assert b['survey']['A5'].fill.fgColor.rgb == '00FCE4EC'
    again, second = complete_missing(result)
    assert not second['added_fields']
    assert len(report['added_fields']) > 13  # Necessary projection/query helpers.


def test_completion_refuses_ambiguous_or_repeated_map():
    w = load_workbook(io.BytesIO(original()))
    w['survey'].append(['geopoint', 'other', 'Otro'])
    out = io.BytesIO(); w.save(out)
    with pytest.raises(ValueError, match='único mapa'): complete_missing(out.getvalue())


def test_native_projection_matches_independent_proj():
    rows = base_rows()
    env = {k:getattr(math, k) for k in ['sin','cos','tan','sqrt','pow']}
    env['pi'] = lambda: math.pi
    ref = Proj('EPSG:9377')
    for lon,lat in [(-75.7,6.3),(-75.564693,6.245555),(-75.8,6),(-75.4,6.5)]:
        values = {'longitud':lon,'latitud':lat}
        for row in rows:
            name = row['name']
            if not (name.startswith('tm_') or name in {'coord_x','coord_y'}): continue
            formula = row['calculation']
            if name.startswith('coord_'): formula = formula.split('round(',1)[1][:-4]
            formula = re.sub(r'\$\{([^}]+)\}',lambda m:repr(values[m[1]]),formula).replace(' div ',' / ')
            values[name] = eval(formula, {'__builtins__':{}}, env)
        x,y = ref(lon,lat)
        assert math.hypot(x-values['coord_x'],y-values['coord_y']) < .002


@pytest.mark.parametrize('count,kind,parent,expected', [('0','2','50','no_aplica_rural'),('', '2','50','pendiente'),('error','2','50','pendiente'),('0','1','50','pendiente'),('0','2','60','pendiente'),('2','2','50','pendiente')])
def test_rural_absence_is_not_missing_data(count,kind,parent,expected):
    expr = next(r['calculation'] for r in base_rows() if r['name']=='man_estado')
    values = dict(n_com=1,n_bar=1,bar_com=parent,cod_com='50',n_man=count,tipo_terr=kind,cod_manz='',man_bar='',cod_bar='5001')
    expr = re.sub(r'\$\{([^}]+)\}',lambda m:"'"+str(values[m[1]])+"'",expr)
    etree.FunctionNamespace(None)['if'] = lambda ctx,c,a,b:a if c else b
    assert etree.XML('<r/>').xpath(expr) == expected


def test_native_gate_rejects_tampered_chain():
    fields = {r['name']:r for r in base_rows(5,'FIELD')}
    assert validate_base(fields,5,'FIELD') == []
    fields['man_estado']['calculation'] = "'no_aplica_rural'"
    fields['hr_fin']['type'] = 'calculate'
    assert len(validate_base(fields,5,'FIELD')) == 2


def test_final_time_round_trip_arcgis_and_excel():
    from survey_ginf.harmonizer import _format_time, _format_date
    for value in [1792429729662, '1792429729662', '2026-10-19T17:08:49.662Z', '2026-10-19T12:08:49.662-05:00']:
        assert _format_time(value) == '12:08:49'
        assert _format_date(value) == '2026/10/19'
    assert _format_time('2026-10-19 12:08:49') == '12:08:49'


def test_import_prefers_geographic_codes_over_participation_answers():
    import pandas as pd
    from survey_ginf.detector import detect_mapping
    frame = pd.DataFrame([dict(d_id_enc='test-id', d_cod_com='50', d_cod_bar='5001',
        comuna='10', barrio='La Candelaria', d_longitud=-75.7, d_latitud=6.3,
        d_hr_fin=1792429729662, d_hr_inicio='12:07:08')])
    recipe = detect_mapping(frame).recipe
    assert recipe.id_source == 'd_id_enc'
    assert recipe.comuna_source == 'd_cod_com'
    assert recipe.barrio_sources[0] == 'd_cod_bar'
    assert recipe.end_source == 'd_hr_fin'


def test_public_base_has_no_script_or_empty_coordinates(tmp_path):
    from test_survey_builder import design
    from survey_ginf.survey_builder import build_pilot
    import zipfile
    result = build_pilot(design(audience='public', capture_target='WEB', manzana_reason=''),tmp_path)
    with zipfile.ZipFile(tmp_path/result['id']/'piloto.zip') as archive:
        assert not any(n.endswith('.js') for n in archive.namelist())
        w = load_workbook(io.BytesIO(archive.read('encuesta.xlsx')))
        assert all('@javascript' not in str(c.value) for row in w['survey'] for c in row)


def test_missing_only_completion_available_from_api(tmp_path):
    with TestClient(create_api(tmp_path)) as client:
        sid = client.post('/api/sessions').json()['id']
        base = f'/api/sessions/{sid}/adaptations'
        response = client.post(base,files={'file':('original.xlsx',original(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        assert response.status_code == 200, response.text
        source = response.json()['id']
        result = client.post(base+'/'+source,json={'changes':[], 'complete_district':True,'prepared_by':'Prueba'})
        assert result.status_code == 200, result.text
        assert 'd_hr_fin' in result.json()['district_additions']['added_fields']
