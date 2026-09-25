import pytest
from openpyxl import load_workbook
from survey_ginf.survey_builder import Question, SurveyDesign, assess, build_pilot


def design(*questions):
    return SurveyDesign(title='Controles',purpose='Prueba',author='Ana',accuracy=5,
                        accuracy_reason='Prueba',manzana_reason='No aplica',questions=list(questions))


@pytest.mark.parametrize('patch',[
    {'kind':'text','min_length':20,'max_length':10},
    {'kind':'text','min_length':300},
    {'kind':'integer','max_length':20},
    {'kind':'select_multiple','choices':['A','B'],'min_selections':3},
    {'kind':'select_multiple','choices':['A','B'],'min_selections':2,'max_selections':1},
    {'kind':'text','choices':['A','B']},
])
def test_invalid_limits_block_export(patch):
    result=assess(design(Question(id='q_a',label='Pregunta',**patch)))
    assert not result['can_export']
    assert next(c for c in result['checks'] if c['code']=='q_a')['status']=='BLOCK'


def test_limits_exported_to_actual_workbook(tmp_path):
    source=design(Question(id='q_text',label='Descripción',min_length=10,max_length=600,
                          constraint_message='Escriba entre 10 y 600 caracteres.'),
                  Question(id='q_options',label='Servicios',kind='select_multiple',choices=['A','B','C'],
                           min_selections=1,max_selections=2,constraint_message='Elija una o dos opciones.'))
    bundle=build_pilot(source,tmp_path)
    wb=load_workbook(tmp_path/bundle['id']/'encuesta.xlsx')
    headers=[c.value for c in wb['survey'][1]]
    rows={r[headers.index('name')]:dict(zip(headers,r)) for r in wb['survey'].iter_rows(min_row=2,values_only=True)}
    assert rows['q_text']['constraint']=='string-length(.) >= 10 and string-length(.) <= 600'
    assert rows['q_text']['bind::esri:fieldLength']>=600
    assert rows['q_options']['constraint']=='count-selected(.) >= 1 and count-selected(.) <= 2'
    assert rows['q_options']['constraint_message']=='Elija una o dos opciones.'
    assert rows['q_text']['constraint_message']=='Escriba entre 10 y 600 caracteres.'
    wb.close()


def test_old_design_remains_compatible():
    old=SurveyDesign.model_validate({'questions':[{'id':'q_a','label':'Dato'}]})
    assert old.questions[0].max_length is None
    assert old.questions[0].constraint_message==''


def test_legacy_fingerprint_only_matches_without_new_constraints():
    import hashlib
    import json
    from survey_ginf.survey_builder import compatible_design_hashes
    original=design(Question(id='q_a',label='Dato'))
    historical_fields = ['title','purpose','author','capture_target','audience','accuracy','accuracy_reason','manzana','manzana_reason','questions']
    historical_question = ['id','label','kind','hint','required','choices','minimum','maximum','show_if','show_value']
    current = original.model_dump()
    legacy = {key: current[key] for key in historical_fields}
    legacy['questions'] = [{key: q[key] for key in historical_question} for q in current['questions']]
    old_hash=hashlib.sha256(json.dumps(legacy,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    assert old_hash in compatible_design_hashes(original)
    original.questions[0].max_length=100
    assert old_hash not in compatible_design_hashes(original)
