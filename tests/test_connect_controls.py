import csv
import json
import zipfile

import pytest
from openpyxl import load_workbook

from survey_ginf.survey_builder import SurveyDesign, Question, SurveyModule, assess, build_pilot, compatible_design_hashes
from survey_ginf.design_fidelity import verify_design_export


def sample():
    return SurveyDesign(title='Inventario de campo', purpose='Registrar elementos', author='Ana', accuracy=5,
                        accuracy_reason='Necesidad del proyecto', manzana_reason='No aplica',
                        modules=[SurveyModule(id='m_items',label='Elementos',kind='repeat',repeat_count=3)],
                        questions=[Question(id='q_units',label='Cantidad',kind='integer',module='m_items'),
                                   Question(id='q_total',label='Doble',kind='calculate',required=False,module='m_items',calculation='${q_units} * 2',field_type='esriFieldTypeDouble')])


def test_defaults_keep_fingerprint_when_reopened():
    design=sample()
    assert SurveyDesign.model_validate_json(design.model_dump_json()).model_dump_json()==design.model_dump_json()


def records(path):
    wb=load_workbook(path)
    try:
        rows=wb['survey'].iter_rows(values_only=True)
        headers=next(rows)
        return {row[headers.index('name')]:dict(zip(headers,row)) for row in rows}
    finally:
        wb.close()


def test_connect_catalog_exports_every_type_and_resources(tmp_path):
    design=sample()
    hidden={'calculate','hidden','username','email','start','end','deviceid'}
    kinds=Question.model_fields['kind'].annotation.__args__
    for n,kind in enumerate(kinds):
        extra={}
        if kind.startswith('select_') or kind=='rank': extra['choices']=['Primera, con coma','Segunda ñ']
        if kind=='range': extra.update(minimum=0,maximum=10,range_step=0.5)
        if kind=='calculate': extra['calculation']='${q_units} + 1'
        if kind in {'geopoint','geotrace','geoshape'}:
            module=f'm_geo{n}'
            design.modules.append(SurveyModule(id=module,label=kind,kind='repeat'))
        else: module='m_items'
        design.questions.append(Question(id=f'q_type{n}',label=kind,kind=kind,required=kind not in hidden|{'note'},module=module,**extra))
    design.questions.sort(key=lambda q:[m.id for m in design.modules].index(q.module))
    assert assess(design)['can_export']
    bundle=build_pilot(design,tmp_path)
    directory=tmp_path/bundle['id']; path=directory/'encuesta.xlsx'
    rows=records(path)
    assert rows['m_items']['type']=='begin repeat'
    assert rows['m_items']['repeat_count']==3
    assert rows['q_total']['calculation']=='${q_units} * 2'
    for q in design.questions:
        if q.kind=='range':
            assert rows[q.id]['parameters']=='start=0 end=10 step=0.5'
            assert rows[q.id]['bind::esri:fieldType']=='esriFieldTypeDouble'
        if q.kind.endswith('_from_file'):
            assert rows[q.id]['type']==f'{q.kind} opciones_{q.id}.csv'
            with (directory/'media'/f'opciones_{q.id}.csv').open(encoding='utf-8',newline='') as stream:
                assert list(csv.DictReader(stream))==[{'name':'o1','label':'Primera, con coma'},{'name':'o2','label':'Segunda ñ'}]
    assert verify_design_export(design,path)['ok']
    with zipfile.ZipFile(directory/'piloto.zip') as archive:
        assert any(name.endswith('.csv') for name in archive.namelist())
        assert json.loads(archive.read('correspondencia.json'))['ok']


@pytest.mark.parametrize('change',[
    {'calculation':'${missing} + 1'}, {'calculation':'${q_total} + 1'},
    {'calculation':'if(${q_units} > 0, 1, 0'}, {'calculation':"pulldata('@javascript', 'missing.js', 'run')"},
    {'calculation':''}, {'required':True}, {'appearance':'signature'},
])
def test_invalid_calculations_or_properties_block_export(tmp_path,change):
    design=sample()
    design.questions[1]=design.questions[1].model_copy(update=change)
    assert not assess(design)['can_export']
    with pytest.raises(ValueError): build_pilot(design,tmp_path)
    assert not list(tmp_path.rglob('piloto.zip'))


def test_geometry_collision_and_cycles_are_blocked():
    design=sample()
    design.questions[0].calculation='${q_total}'
    assert not assess(design)['can_export']
    design=sample()
    design.questions.append(Question(id='q_map',label='Mapa',kind='geopoint'))
    design.questions.sort(key=lambda q:bool(q.module))
    assert not assess(design)['can_export']
    design.questions[0].field_type='null'
    assert assess(design)['can_export']


@pytest.mark.parametrize('column,value',[('calculation','1'),('bind::esri:fieldType','esriFieldTypeString'),('readonly','yes'),('required_message','Cambio')])
def test_advanced_property_corruption_is_detected(tmp_path,column,value):
    design=sample();bundle=build_pilot(design,tmp_path);path=tmp_path/bundle['id']/'encuesta.xlsx'
    wb=load_workbook(path);sheet=wb['survey'];headers={c.value:c.column for c in sheet[1]}
    index=next(i for i in range(2,sheet.max_row+1) if sheet.cell(i,headers['name']).value=='q_total')
    sheet.cell(index,headers[column],value);wb.save(path);wb.close()
    assert not verify_design_export(design,path)['ok']


def test_deleted_csv_is_detected(tmp_path):
    design=sample();design.questions.append(Question(id='q_csv',label='Lista',kind='select_one_from_file',choices=['Uno','Dos'],module='m_items'))
    result=build_pilot(design,tmp_path);directory=tmp_path/result['id']
    (directory/'media'/'opciones_q_csv.csv').unlink()
    assert not verify_design_export(design,directory/'encuesta.xlsx')['ok']


def test_initial_text_and_external_choice_conditions_survive(tmp_path):
    design=sample()
    design.questions.extend([
        Question(id='q_country',label='País',kind='select_one_from_file',choices=['Uno','Dos'],module='m_items'),
        Question(id='q_name',label='Nombre',module='m_items',default="O'Brien",show_if='q_country',show_value=2),
        Question(id='q_many',label='Opciones',kind='select_multiple_from_file',module='m_items',choices=[f'Opción {i}' for i in range(100)],min_selections=1,max_selections=100),
    ])
    result=build_pilot(design,tmp_path)
    data=records(tmp_path/result['id']/'encuesta.xlsx')
    assert data['q_name']['default']=="O'Brien"
    assert data['q_name']['relevant']=="${q_country} = 'o2'"
    assert data['q_many']['bind::esri:fieldLength']>=392
    assert data['q_many']['constraint']=='count-selected(.) >= 1 and count-selected(.) <= 100'
