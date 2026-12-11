import hashlib
import json

import pytest
from openpyxl import load_workbook

from survey_ginf.survey_builder import Question, SurveyDesign, SurveyModule, assess, build_pilot, compatible_design_hashes
from survey_ginf.design_fidelity import verify_design_export
from survey_ginf.question_options import DEFAULTS


def design(**kwargs):
    return SurveyDesign(title='Revisión', purpose='Prueba de cobertura', author='Equipo', accuracy=5,
                        accuracy_reason='Prueba', manzana_reason='No aplica', capture_target='FIELD', **kwargs)


def records(path, tab='survey'):
    wb = load_workbook(path)
    try:
        rows = wb[tab].iter_rows(values_only=True)
        headers = next(rows)
        return [dict(zip(headers, row)) for row in rows]
    finally:
        wb.close()


def test_question_options_export_and_tampering(tmp_path):
    source = design(questions=[Question(id='q_id', label='Código', input_mask='0000', field_alias='Código del activo',
        required_expression='1 = 1', readonly_expression='1 = 0', visible_expression='1 = 1')],
        instance_name="concat('Activo ', ${q_id})")
    package = build_pilot(source, tmp_path)
    path = tmp_path/package['id']/'encuesta.xlsx'
    row = next(r for r in records(path) if r['name'] == 'q_id')
    assert row['required'] == '1 = 1'
    assert row['readonly'] == '1 = 0'
    assert row['body::esri:inputMask'] == '0000'
    assert row['body::esri:visible'] == '1 = 1'
    assert not row['bind::esri:warning_message']
    assert records(path, 'settings')[0]['instance_name'] == source.instance_name
    assert verify_design_export(source, path)['ok']
    wb = load_workbook(path)
    sheet = wb['survey']; headers = {c.value:c.column for c in sheet[1]}
    for index in range(2, sheet.max_row+1):
        if sheet.cell(index, headers['name']).value == 'q_id':
            sheet.cell(index, headers['body::esri:inputMask'], '9999')
    wb.save(path); wb.close()
    assert not verify_design_export(source, path)['ok']


def test_shared_table_codes_translations_and_conditions(tmp_path):
    source = design(languages=[{'code':'en','name':'English'}], modules=[SurveyModule(id='m_table', label='Estado', presentation='table-list')], questions=[
        Question(id='q_a',label='Puerta',kind='select_one',module='m_table',choices=['Bien','Mal'],choice_codes=['OK','BAD'],choice_list='estado',translations={'en':{'choices':['Good','Bad']}}),
        Question(id='q_b',label='Ventana',kind='select_one',module='m_table',choices=['Bien','Mal'],choice_codes=['OK','BAD'],choice_list='estado',translations={'en':{'choices':['Good','Bad']}},show_if='q_a',show_value=2),
    ])
    result = build_pilot(source,tmp_path); path=tmp_path/result['id']/'encuesta.xlsx'
    rows = {r['name']:r for r in records(path)}
    assert rows['m_table']['appearance'] == 'table-list'
    assert rows['q_a']['type'] == rows['q_b']['type'] == 'select_one shared_estado'
    assert rows['q_b']['relevant'] == "${q_a} = 'BAD'"
    choices = [r for r in records(path,'choices') if r['list_name']=='shared_estado']
    assert [(r['name'],r['label::English (en)']) for r in choices] == [('OK','Good'),('BAD','Bad')]
    assert verify_design_export(source,path)['ok']
    source.questions[1].choices[0] = 'Otro'
    assert not assess(source)['can_export']


def test_codes_in_external_list_and_cascade(tmp_path):
    source = design(questions=[
        Question(id='q_parent',label='Zona',kind='select_one',choices=['Norte','Sur'],choice_codes=['N','S']),
        Question(id='q_child',label='Lugar',kind='select_one_from_file',choices=['Uno','Dos'],choice_codes=['LOC_1','LOC_2'],filter_by='q_parent',choice_parents=[1,2]),
    ])
    result = build_pilot(source,tmp_path)
    path = tmp_path/result['id']/'encuesta.xlsx'
    assert verify_design_export(source,path)['ok']
    text = (path.parent/'media'/'opciones_q_child.csv').read_text(encoding='utf-8')
    assert 'LOC_1,Uno,N' in text and 'LOC_2,Dos,S' in text


def test_attachments_and_repeat_edit_parameters(tmp_path):
    source = design(modules=[SurveyModule(id='m_audio',label='Audios',kind='repeat',allow_adds=False,allow_updates=True,load_existing=True)],
                    questions=[Question(id='q_audio',label='Grabación',kind='audio',module='m_audio',attachment_max_mb=5,audio_max_seconds=45)])
    result = build_pilot(source,tmp_path); path=tmp_path/result['id']/'encuesta.xlsx'
    rows={r['name']:r for r in records(path)}
    assert rows['q_audio']['bind::esri:parameters']=='max-size=5 max-duration=45'
    assert rows['m_audio']['bind::esri:parameters']=='allowAdds=false allowUpdates=true query'
    assert verify_design_export(source,path)['ok']


@pytest.mark.parametrize('question', [
    {'kind':'integer','input_mask':'000'}, {'kind':'file','accepted_files':'exe;*'},
    {'warning_expression':'. > 0'}, {'readonly':True,'readonly_expression':'1 = 0'},
    {'required_expression':'${missing} > 0'}, {'kind':'image','appearance':'signature annotate'},
    {'kind':'select_one','choices':['Uno','Dos'],'choice_codes':['A','A']},
    {'kind':'select_one','choices':['Uno','Dos'],'choice_codes':['A']},
])
def test_invalid_controls_block_export(question):
    assert not assess(design(questions=[Question(id='q_test',label='Prueba',**question)]))['can_export']


@pytest.mark.parametrize('kind,appearance,target,valid', [
    ('text','geocode','FIELD',True), ('text','geocode','MOBILE',False),
    ('integer','calculator','FIELD',True), ('integer','calculator','WEB',False),
    ('image','annotate new-rear multiline','FIELD',True), ('image','new-rear','WEB',False),
])
def test_presentation_destination(kind,appearance,target,valid):
    source=design(questions=[Question(id='q_test',label='Prueba',kind=kind,appearance=appearance)])
    source.capture_target=target
    assert assess(source)['can_export'] is valid


def test_previous_design_hash_stays_valid_only_without_new_configuration():
    source=design(questions=[Question(id='q_test',label='Prueba')])
    old=source.model_dump();old.pop('instance_name')
    for q in old['questions']:
        for key in (*DEFAULTS,'choice_codes','choice_list'):q.pop(key)
    digest=hashlib.sha256(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    assert digest in compatible_design_hashes(source)
    source.questions[0].input_mask='0000'
    assert digest not in compatible_design_hashes(source)


def test_visibility_expression_does_not_bypass_client_compatibility(tmp_path):
    source = design(questions=[Question(id='q_test',label='Prueba',visible_expression='once(1) = 1')])
    source.capture_target='MOBILE'
    with pytest.raises(ValueError):
        build_pilot(source,tmp_path)


@pytest.mark.parametrize('kind,target,valid', [('integer','FIELD',False),('text','FIELD',False),('geopoint','WEB',False),('geopoint','FIELD',True),('geopoint','MOBILE',True)])
def test_location_warning_only_on_supported_controls(tmp_path,kind,target,valid):
    source=design(questions=[Question(id='q_warning',label='Calidad de ubicación',kind=kind,field_type='null',warning_expression='1 = 0',warning_message='Revise la ubicación.')])
    source.capture_target=target
    assert assess(source)['can_export'] is valid
    if valid:
        package=build_pilot(source,tmp_path)
        path=tmp_path/package['id']/'encuesta.xlsx'
        row=next(r for r in records(path) if r['name']=='q_warning')
        assert row['bind::esri:warning']=='1 = 0'
        assert row['bind::esri:warning_message']=='Revise la ubicación.'
        assert verify_design_export(source,path)['ok']
    else:
        with pytest.raises(ValueError):
            build_pilot(source,tmp_path)
