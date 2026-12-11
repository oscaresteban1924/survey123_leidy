"""Run with ArcGIS Pro Python; writes only to a new isolated test folder.

Usage: python validate_pro_toolbox.py TOOLBOX.pyt SURVEY_PYTHON.exe OUTPUT_FOLDER
No portal publication, credentials, or existing geodatabase is used.
"""
import json
from pathlib import Path
import sys
import uuid


def validate(toolbox, runtime, output):
    import arcpy
    work = Path(output).resolve() / ('ensayo_pro_' + uuid.uuid4().hex)
    work.mkdir(parents=True)
    arcpy.ImportToolbox(str(Path(toolbox).resolve()))
    names = arcpy.ListTools('*_surveyginf')
    assert 'AbrirAplicacion_surveyginf' not in names
    assert {'GenerarDiccionario_surveyginf','CmdReleasePublish_surveyginf'} <= set(names)
    assert not {'native_surveyginf','tool_surveyginf'} & set(names)
    for name in names:
        arcpy.GetParameterInfo(name)
    common = dict(python_runtime=str(Path(runtime).resolve()), workspace=str(work))
    created = arcpy.surveyginf.CrearEncuesta(**common, title='Inspección nativa', purpose='Ensayo técnico',
        author='Equipo', accuracy=5, accuracy_reason='Ensayo', capture_target='FIELD',
        modules=[['m_visita','Visita','group','']], questions=[['q_nombre','Nombre del niño','text','m_visita',True,'']],
        properties=[['q_nombre','max_length','80']])
    design = json.loads((Path(created.getOutput(0))/'diseno.json').read_text(encoding='utf-8'))
    assert design['questions'][0]['label']=='Nombre del niño'
    assert design['questions'][0]['max_length']==80
    a,b=work/'a.csv',work/'b.csv'
    a.write_text('codigo,nombre\n001,Ana\n002,Luz\n',encoding='utf-8')
    b.write_text('codigo,persona\n003,Sol\n',encoding='utf-8')
    preview=arcpy.surveyginf.RevisarUnificacion(**common,files=[str(a),str(b)],same_entity=True,
                                              mapping=[[str(b),'AUTO','persona','nombre']])
    plan=Path(preview.getOutput(0))/'PLAN_UNIFICACION.json'
    union=arcpy.surveyginf.UnificarTablas(**common,plan=str(plan),confirm=True)
    assert (Path(union.getOutput(0))/'tabla_unificada.xlsx').is_file()
    gdb=arcpy.management.CreateFileGDB(str(work),'ensayo.gdb')[0]
    feature=arcpy.management.CreateFeatureclass(gdb,'puntos','POINT',spatial_reference=arcpy.SpatialReference(9377))[0]
    arcpy.management.AddField(feature,'codigo','TEXT',field_length=10)
    md=arcpy.metadata.Metadata(feature);md.title='Título inicial';md.description='Ensayo sintético';md.save()
    exported=arcpy.surveyginf.ExportarMetadatosExcel(**common,gdb=gdb)
    book=next(Path(exported.getOutput(0)).rglob('Metadatos_exportados.xlsx'))
    edited=arcpy.surveyginf.EditarLibroMetadatos(**common,book=str(book),edits=[['Entrada','B5','Título revisado en ArcGIS Pro']])
    book=Path(edited.getOutput(0))/'libro.xlsx'
    simulation=arcpy.surveyginf.SimularMetadatos(**common,gdb=gdb,book=str(book))
    md.reload();assert md.title=='Título inicial'
    arcpy.surveyginf.AplicarMetadatos(**common,gdb=gdb,book=str(book),simulation=simulation.getOutput(0),confirm=True)
    md.reload();assert md.title=='Título revisado en ArcGIS Pro',repr(md.title)
    dictionary=arcpy.surveyginf.GenerarDiccionario(**common,tables=[feature])
    assert list(Path(dictionary.getOutput(0)).rglob('*.xlsx'))
    report=dict(status='PASS',tools=len(names),checked=['parameter_definitions','unicode','design','union','metadata_export',
                'metadata_edit','metadata_simulate','metadata_apply','dictionary'],portal_tested=False)
    (work/'VALIDACION.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'result':report,'directory':str(work)},ensure_ascii=False))


if __name__=='__main__':
    validate(*sys.argv[1:])
