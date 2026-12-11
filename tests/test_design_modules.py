import pytest
from openpyxl import load_workbook
from survey_ginf.survey_builder import SurveyDesign, build_pilot, assess
from survey_ginf.design_fidelity import verify_design_export


def sample():
    return SurveyDesign.model_validate(dict(title='Visita',purpose='Conocer necesidades',author='Ana',accuracy=5,accuracy_reason='Prueba',manzana_reason='No aplica',
      modules=[dict(id='m_intro',label='Introducción',hint='Lea antes de responder'),dict(id='m_capture',label='Captura')],
      questions=[dict(id='q_note',label='Observe el entorno',kind='note',required=False,module='m_intro'),
                 dict(id='q_text',label='Descripción',kind='text',appearance='multiline',module='m_intro',max_length=500),
                 dict(id='q_state',label='Estado',kind='select_one',choices=['Bueno','Malo'],module='m_capture'),
                 dict(id='q_time',label='Hora',kind='time',module='m_capture',show_if='q_state',show_value=2)]))


def test_modules_types_and_properties_survive_export(tmp_path):
    design=sample()
    bundle=build_pilot(design,tmp_path)
    assert bundle['assessment']['fidelity']['ok']
    assert bundle['assessment']['fidelity']['modules_checked']==2
    path=tmp_path/bundle['id']/'encuesta.xlsx'
    wb=load_workbook(path)
    headers=[c.value for c in wb['survey'][1]]
    records=[dict(zip(headers,row)) for row in wb['survey'].iter_rows(min_row=2,values_only=True)]
    user=[r for r in records if str(r.get('name') or '').startswith(('q_','m_'))]
    assert [(r['name'],r['type']) for r in user]==[('m_intro','begin group'),('q_note','note'),('q_text','text'),('m_capture','begin group'),('q_state','select_one opciones_q_state'),('q_time','time')]
    assert next(r for r in user if r['name']=='q_text')['appearance']=='multiline'
    assert next(r for r in user if r['name']=='q_state')['appearance']=='minimal'
    assert next(r for r in user if r['name']=='q_time')['relevant']=="${q_state} = 'o2'"
    assert next(r for r in records if r['name']=='design_introduction')['label']==design.purpose
    assert not next(r for r in user if r['name']=='q_note')['required']
    wb.close()
    assert (tmp_path/bundle['id']/'correspondencia.json').is_file()


@pytest.mark.parametrize('column,value',[('type','integer'),('label','Cambió'),('appearance',''),('required',''),('constraint',''),('hint','Distinta'),('relevant',"${q_state} = 'o1'")])
def test_fidelity_detects_export_mutations(tmp_path,column,value):
    design=sample();bundle=build_pilot(design,tmp_path);path=tmp_path/bundle['id']/'encuesta.xlsx'
    wb=load_workbook(path);ws=wb['survey'];headers={c.value:c.column for c in ws[1]}
    row=next(i for i in range(2,ws.max_row+1) if ws.cell(i,headers['name']).value=='q_text')
    ws.cell(row,headers[column],value);wb.save(path);wb.close()
    report=verify_design_export(design,path)
    assert not report['ok']
    assert any(column in difference or (column=='constraint' and 'restricciones' in difference) or (column=='relevant' and 'condición' in difference) for difference in report['differences'])


def test_export_gate_blocks_packaging(monkeypatch,tmp_path):
    monkeypatch.setattr('survey_ginf.design_fidelity.verify_design_export',lambda *args:{'ok':False,'differences':['Pregunta perdida']})
    with pytest.raises(ValueError,match='Pregunta perdida'):
        build_pilot(sample(),tmp_path)
    assert not list(tmp_path.rglob('piloto.zip'))


@pytest.mark.parametrize('mutation',['empty','split','missing','note_required','appearance','markup'])
def test_invalid_structures_are_blocked(mutation):
    design=sample()
    if mutation=='empty': design.modules[1].label=''
    if mutation=='split': design.questions[1].module='m_capture';design.questions[2].module='m_intro'
    if mutation=='missing': design.questions[1].module='m_missing'
    if mutation=='note_required': design.questions[0].required=True
    if mutation=='appearance': design.questions[3].appearance='multiline'
    if mutation=='markup': design.questions[0].label='<b>HTML no admitido</b>'
    assert not assess(design)['can_export']


def test_unexpected_element_is_detected(tmp_path):
    design=sample();bundle=build_pilot(design,tmp_path);path=tmp_path/bundle['id']/'encuesta.xlsx'
    wb=load_workbook(path);ws=wb['survey'];headers=[c.value for c in ws[1]]
    ws.append([{'type':'text','name':'unexpected_field','label':'No estaba en el diseño'}.get(h,'') for h in headers])
    wb.save(path);wb.close()
    assert not verify_design_export(design,path)['ok']
