from pathlib import Path
import json
import zipfile
import pandas as pd
import pytest
from openpyxl import load_workbook
from survey_ginf.pro_native import execute
from survey_ginf.district_policy import require_archive


def check(result):
    with zipfile.ZipFile(result['archive']) as archive:
        require_archive(archive)


def project(tmp_path, operation='create_design'):
    return dict(workspace=str(tmp_path), operation=operation, title='Visita de campo', purpose='Registrar visitas',
                author='Equipo',accuracy=5,accuracy_reason='Definición del proyecto',capture_target='FIELD',
                modules=[['m_visita','Visita','group','']],
                questions=[['q_nombre','Nombre','text','m_visita',True,'']])


def test_create_and_reedit_keep_advanced_options(tmp_path):
    request=project(tmp_path)
    request['properties']=[['q_nombre','max_length','75']]
    first=execute(request);check(first)
    saved=json.loads(Path(first['design']).read_text(encoding='utf-8'))
    assert saved['questions'][0]['max_length']==75
    second=execute(dict(workspace=str(tmp_path),operation='create_design',design=first['design'],
                        questions=[['q_nombre','Nombre completo','text','m_visita',True,'']]))
    check(second)
    saved=json.loads(Path(second['design']).read_text(encoding='utf-8'))
    assert saved['questions'][0]['max_length']==75
    with zipfile.ZipFile(second['archive']) as archive:
        assert 'encuesta.xlsx' in archive.namelist()
    assert Path(second['preview_table']).is_file()


def test_template_and_inspection_without_browser(tmp_path):
    result=execute(project(tmp_path,'template'));check(result)
    book=Path(result['directory'])/'encuesta.xlsx'
    inspection=execute(dict(operation='inspect_form',workspace=str(tmp_path),source=str(book)))
    check(inspection)
    assert 'q_instrucciones' in Path(inspection['preview_table']).read_text(encoding='utf-8-sig')
    metadata=json.loads((Path(inspection['directory'])/'CAMPOS_EDITABLES.json').read_text(encoding='utf-8'))
    cell=next(c for c in metadata['cells'] if c['name']=='q_instrucciones' and c['field']=='label')
    before=book.read_bytes()
    changed=execute(dict(operation='adapt_form',workspace=str(tmp_path),source=str(book),author='Ana',
                         changes=[[cell['sheet'],cell['cell'],'Complete la visita']],complete_district=False))
    check(changed)
    wb=load_workbook(Path(changed['directory'])/'form.xlsx')
    assert wb[cell['sheet']][cell['cell']].value=='Complete la visita'
    wb.close()
    assert book.read_bytes()==before


def test_union_mapping_preservation_and_changed_source_block(tmp_path):
    a=tmp_path/'a.csv';b=tmp_path/'b.csv'
    a.write_text('codigo,nombre\n001,Ana\n002,Luz\n',encoding='utf-8')
    b.write_text('codigo,persona\n003,Sol\n',encoding='utf-8')
    preview=execute(dict(operation='union_preview',workspace=str(tmp_path),files=[str(a),str(b)],same_entity=True,
                         mapping=[[str(b),'AUTO','persona','nombre']]))
    check(preview)
    plan=Path(preview['directory'])/'PLAN_UNIFICACION.json'
    with pytest.raises(ValueError,match='confirme'):
        execute(dict(operation='union_apply',workspace=str(tmp_path),plan=str(plan),confirm=False))
    result=execute(dict(operation='union_apply',workspace=str(tmp_path),plan=str(plan),confirm=True));check(result)
    frame=pd.read_excel(Path(result['directory'])/'tabla_unificada.xlsx',dtype=str)
    assert len(frame)==3 and frame['nombre'].tolist()==['Ana','Luz','Sol']
    assert frame['codigo'].tolist()==['001','002','003']
    a.write_text('codigo,nombre\n004,Otra\n',encoding='utf-8')
    with pytest.raises(ValueError,match='cambiaron'):
        execute(dict(operation='union_apply',workspace=str(tmp_path),plan=str(plan),confirm=True))


def test_unknown_option_and_missing_approval_do_not_generate_form(tmp_path):
    request=project(tmp_path)
    request['properties']=[['q_nombre','unknown_option','abc']]
    with pytest.raises(ValueError):execute(request)
    request=project(tmp_path);request['accuracy_reason']=''
    with pytest.raises(ValueError,match='bloqueadores'):execute(request)
    assert not list(tmp_path.rglob('piloto.zip'))


def test_metadata_cell_edit_preserves_other_workbook_parts(tmp_path):
    from survey_ginf.metadata_management import asset
    source=tmp_path/'ejemplo.xlsx';source.write_bytes(asset('example'))
    result=execute(dict(operation='edit_metadata',workspace=str(tmp_path),book=str(source),
                        edits=[['Entrada','B5','Título revisado']]))
    check(result)
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(Path(result['directory'])/'libro.xlsx') as new:
        changed=[n for n in old.namelist() if old.read(n)!=new.read(n)]
        assert len(changed)==1 and changed[0].startswith('xl/worksheets/')
    with pytest.raises(ValueError,match='entrada'):
        execute(dict(operation='edit_metadata',workspace=str(tmp_path),book=str(source),edits=[['Ficha','A1','Cambio']]))


def test_metadata_apply_requires_unchanged_reviewed_inputs(tmp_path,monkeypatch):
    from survey_ginf.metadata_management import asset
    source=tmp_path/'ejemplo.xlsx';source.write_bytes(asset('example'))
    gdb=tmp_path/'prueba.gdb';gdb.mkdir()
    simulation=tmp_path/'simulacion';simulation.mkdir()
    (simulation/'job.json').write_text(json.dumps({'mode':'simulate','status':'completed','gdb':str(gdb),'inputs':{},'selection':''}))
    with pytest.raises(ValueError,match='cambiaron'):
        execute(dict(operation='metadata',mode='apply',workspace=str(tmp_path),book=str(source),gdb=str(gdb),simulation=str(simulation),confirm=True))


def test_isolated_runner_preserves_accents_and_unicode_paths(tmp_path):
    import subprocess,sys
    workspace=tmp_path/'Área de gestión';workspace.mkdir()
    request=project(workspace,'review_design')
    request['title']='Inspección y diseño'
    request['questions'][0][1]='Nombre del niño'
    runner=Path(__file__).resolve().parents[1]/'arcgis_toolbox/runner.py'
    result=subprocess.run([sys.executable,'-I',str(runner),'native'],input=json.dumps(request,ensure_ascii=False),
                          encoding='utf-8',capture_output=True)
    assert result.returncode==0,result.stderr
    output=json.loads(result.stdout)
    design=json.loads((Path(output['directory'])/'diseno.json').read_text(encoding='utf-8'))
    assert design['title']=='Inspección y diseño'
    assert design['questions'][0]['label']=='Nombre del niño'
