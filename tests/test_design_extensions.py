import base64
import csv
import hashlib
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from survey_ginf.survey_builder import SurveyDesign, assess, build_pilot, compatible_design_hashes
from survey_ginf.design_fidelity import verify_design_export


def design():
    return SurveyDesign.model_validate(dict(title='Viviendas',purpose='Registrar hogares',author='Ana',capture_target='FIELD',accuracy=5,accuracy_reason='Prueba',manzana_reason='No aplica',
        languages=[{'code':'en','name':'English'}],default_language='en',
        modules=[{'id':'m_home','label':'Viviendas','kind':'repeat','page':True,'repeat_expression':'${q_number}'},
                 {'id':'m_people','parent':'m_home','label':'Personas','kind':'repeat','translations':{'en':{'label':'People'}}}],
        questions=[{'id':'q_number','label':'Número de viviendas','kind':'integer'},
                   {'id':'q_city','label':'Ciudad','kind':'select_one','module':'m_home','choices':['Medellín','Bogotá'],'translations':{'en':{'label':'City','choices':['Medellin','Bogota']}}},
                   {'id':'q_district','label':'Sector','kind':'select_one_from_file','module':'m_home','choices':['Norte','Sur'],'filter_by':'q_city','choice_parents':[1,2],'translations':{'en':{'label':'District','choices':['North','South']}}},
                   {'id':'q_person','label':'Nombre','module':'m_people','translations':{'en':{'label':'Name','hint':'Full name'}}}]))


def rows(path):
    wb=load_workbook(path)
    try:
        result={}
        for sheet in ('survey','choices','settings'):
            iterator=wb[sheet].iter_rows(values_only=True);headers=next(iterator)
            result[sheet]=[dict(zip(headers,row)) for row in iterator]
        return result
    finally: wb.close()


def test_nested_multilingual_cascade_and_repeat_expression(tmp_path):
    source=design();assert assess(source)['can_export']
    bundle=build_pilot(source,tmp_path);directory=tmp_path/bundle['id'];data=rows(directory/'encuesta.xlsx')
    own=[r for r in data['survey'] if str(r.get('name')or'').startswith(('q_','m_')) or r.get('type')=='end repeat']
    assert [(r['type'],r['name']) for r in own]==[('integer','q_number'),('begin repeat','m_home'),('select_one opciones_q_city','q_city'),('select_one_from_file opciones_q_district.csv','q_district'),('begin repeat','m_people'),('text','q_person'),('end repeat',None),('end repeat',None)]
    by_id={r['name']:r for r in own}
    assert by_id['m_home']['repeat_count']=='${q_number}'
    assert by_id['q_person']['label::English (en)']=='Name'
    assert by_id['q_person']['label::Español (es)']=='Nombre'
    assert by_id['q_district']['choice_filter']=='parent_code=${q_city}'
    assert data['settings'][0]['style']=='pages'
    assert data['settings'][0]['default_language']=='English (en)'
    with (directory/'media'/'opciones_q_district.csv').open(encoding='utf-8',newline='') as stream:
        options=list(csv.DictReader(stream))
    assert options[1]['parent_code']=='o2' and options[1]['label::English (en)']=='South'
    assert verify_design_export(source,directory/'encuesta.xlsx')['ok']


@pytest.mark.parametrize('change',['cycle','unknown_parent','self_count','child_count','missing_relation','missing_language','child_page','other_scope'])
def test_invalid_structures_block_export(tmp_path,change):
    source=design()
    if change=='cycle': source.modules[0].parent='m_people'
    if change=='unknown_parent': source.modules[1].parent='m_missing'
    if change=='self_count': source.modules[0].repeat_expression='count(${q_person})'
    if change=='child_count': source.modules[0].repeat_expression='count(${m_people})'
    if change=='missing_relation': source.questions[2].choice_parents=[1]
    if change=='missing_language': source.languages=[]
    if change=='child_page': source.modules[1].page=True
    if change=='other_scope': source.questions[2].filter_by='q_person'
    assert not assess(source)['can_export']
    with pytest.raises(ValueError): build_pilot(source,tmp_path)


def test_multilingual_export_has_no_ambiguous_unqualified_columns(tmp_path):
    source = design()
    bundle = build_pilot(source, tmp_path)
    path = tmp_path / bundle['id'] / 'encuesta.xlsx'
    data = rows(path)
    fields = {'label', 'hint', 'guidance_hint', 'required_message', 'constraint_message'}
    for sheet in ('survey', 'choices'):
        assert not fields.intersection(data[sheet][0])
        assert 'label::Español (es)' in data[sheet][0]
    workbook = load_workbook(path)
    sheet = workbook['survey']
    column = sheet.max_column + 1
    sheet.cell(1, column, 'label')
    sheet.cell(2, column, 'Conflicting default label')
    workbook.save(path)
    workbook.close()
    assert not verify_design_export(source, path)['ok']


def test_unverified_support_video_cannot_silently_export(tmp_path):
    from survey_ginf.design_extensions import Resource, extension_issues
    source = design()
    source.resources.append(Resource(name='user_example.mp4', content=base64.b64encode(b'video fixture').decode()))
    source.questions[0].media_video = 'user_example.mp4'
    assert any('reproducción validada' in issue for issue in extension_issues(source))
    assert not assess(source)['can_export']
    with pytest.raises(ValueError):
        build_pilot(source, tmp_path)


def test_real_connect_fixture_covers_catalogue(tmp_path):
    from scripts.build_connect_validation import validation_design
    from survey_ginf.survey_builder import Question
    source = validation_design()
    assert {q.kind for q in source.questions} == set(Question.model_fields['kind'].annotation.__args__)
    bundle = build_pilot(source, tmp_path)
    assert verify_design_export(source, tmp_path / bundle['id'] / 'encuesta.xlsx')['ok']


def test_uploaded_scripts_and_images_are_packaged_without_execution(tmp_path):
    source=design()
    payload={'name':'user_math.js','content':base64.b64encode(b'function double(n) { return n * 2; }').decode()}
    source=SurveyDesign.model_validate(source.model_dump()|{'resources':[payload], 'questions':source.model_dump()['questions']+[{'id':'q_js','label':'Resultado','kind':'calculate','required':False,'module':'m_people','calculation':"pulldata('@javascript','user_math.js','double',2)"}]})
    assert assess(source)['can_export']
    result=build_pilot(source,tmp_path);directory=tmp_path/result['id']
    assert (directory/'scripts'/'user_math.js').read_bytes()==base64.b64decode(payload['content'])
    (directory/'scripts'/'user_math.js').write_text('altered',encoding='utf-8')
    assert not verify_design_export(source,directory/'encuesta.xlsx')['ok']


@pytest.mark.parametrize('name',['../bad.js','user_bad.svg','user_bad.exe','user_bad.js/other','user_math.js:stream'])
def test_resource_paths_and_active_image_formats_are_rejected(name):
    with pytest.raises(ValidationError): SurveyDesign(resources=[{'name':name,'content':'eA=='}])


def test_dynamic_service_is_exported_and_not_queried(tmp_path):
    source=design()
    source.questions=[];source.modules=[]
    values=source.model_dump()|{'questions':[{'id':'q_remote','label':'Aeropuertos','kind':'select_one','dynamic_choices':{'url':'https://services.arcgis.com/demo/arcgis/rest/services/Airports/FeatureServer/0','value_field':'CODE','label_field':'NAME'}}]}
    source=SurveyDesign.model_validate(values)
    result=build_pilot(source,tmp_path);directory=tmp_path/result['id'];data=rows(directory/'encuesta.xlsx')
    row=next(r for r in data['survey'] if r['name']=='q_remote')
    assert row['appearance']=="search('remote_q_remote?url=https://services.arcgis.com/demo/arcgis/rest/services/Airports/FeatureServer/0')"
    assert any(r['name']=='CODE' and r['label::Español (es)']=='NAME' for r in data['choices'])
    source.questions[0].dynamic_choices.url+='?token=secret'
    assert not assess(source)['can_export']


def test_pre_extension_fingerprint_preserved_without_features():
    source=SurveyDesign(questions=[{'id':'q_name','label':'Name'}])
    legacy=source.model_dump()
    # Freeze the pre-extension schema, excluding controls introduced afterwards.
    legacy.pop('instance_name')
    from survey_ginf.question_options import DEFAULTS
    for q in legacy['questions']:
        for key in (*DEFAULTS, 'choice_codes', 'choice_list'): q.pop(key)
    for key in ('languages','default_language','resources'): legacy.pop(key)
    for q in legacy['questions']:
        for key in ('filter_by','choice_parents','translations','media_image','media_audio','media_video','dynamic_choices'): q.pop(key)
    digest=hashlib.sha256(json.dumps(legacy,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    assert digest in compatible_design_hashes(source)
    assert SurveyDesign.model_validate_json(source.model_dump_json()).model_dump_json()==source.model_dump_json()


def test_indirect_repeat_count_cycle_and_cross_repeat_filter_are_rejected():
    source=design()
    source.questions[0].kind='calculate'
    source.questions[0].calculation='count(${q_person})'
    assert not assess(source)['can_export']
    source=design()
    source.questions[2].module='m_people'
    assert assess(source)['can_export']  # An inner record can filter using its parent.
    source.modules[1].parent=''
    assert not assess(source)['can_export']  # Sibling records have no unique parent answer.


@pytest.mark.parametrize('change',['translation','parent_filter','repeat_count','media'])
def test_export_readback_detects_changed_properties(tmp_path,change):
    source=design()
    payload=base64.b64encode(b'\x89PNG\r\n\x1a\nexample').decode()
    source=SurveyDesign.model_validate(source.model_dump()|{'resources':[{'name':'user_picture.png','content':payload}]})
    source.questions[-1].media_image='user_picture.png'
    bundle=build_pilot(source,tmp_path);path=tmp_path/bundle['id']/'encuesta.xlsx'
    wb=load_workbook(path);sheet=wb['survey'];headers={c.value:c.column for c in sheet[1]}
    target={'translation':('q_person','label::English (en)','Wrong'), 'parent_filter':('q_district','choice_filter',''), 'repeat_count':('m_home','repeat_count','99'), 'media':('q_person','media::image','missing.png')}[change]
    for row in range(2,sheet.max_row+1):
        if sheet.cell(row,headers['name']).value==target[0]: sheet.cell(row,headers[target[1]],target[2])
    wb.save(path);wb.close()
    assert not verify_design_export(source,path)['ok']


def test_pulldata_requires_verifiable_resources():
    from survey_ginf.connect_controls import expression_issues
    assert expression_issues('pulldata(${q_city}, "code", "name", 1)', {'q_city'})
    assert expression_issues("pulldata('user_missing','code','name',1)", set())
    assert not expression_issues("pulldata('user_data','code','name',1)", set(), {'user_data.csv'})
    assert not expression_issues("pulldata( '@property','mode')", set())
