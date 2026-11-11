import io
import json
from types import SimpleNamespace

import pandas as pd
import pytest
from pyproj import Transformer
from auth_client import TestClient
from survey_ginf.web_api import create_api
from survey_ginf.table_union import UnionPlan, assemble, catalog, verify_evidence
from survey_ginf.attestation import verify_attestation


def state_for(tmp_path, frames):
    files={}
    for i,frame in enumerate(frames):
        identifier=f'{i+1:032x}'
        path=tmp_path/f'{i}.xlsx'
        frame.to_excel(path,index=False,sheet_name='Datos')
        files[identifier]=path
    return SimpleNamespace(files=files,file_names={},file_info={},id='source')


def plan_for(state):
    data=catalog(state)
    return UnionPlan(tables=[{**{k:t[k] for k in ['file_id','sheet','x','y','crs']},'columns':dict(zip(t['columns'],t['columns']))} for t in data['tables']],same_entity=True)


def test_union_preserves_values_and_row_provenance(tmp_path):
    state=state_for(tmp_path,[pd.DataFrame({'GlobalID':['a','b'],'Nombre':['Ana','Luis']}),pd.DataFrame({'GlobalID':['c'],'persona':['Eva'],'edad':[22]})])
    plan=plan_for(state)
    plan.tables[0].columns['Nombre']='persona'
    result,excluded,summary=assemble(state,plan)
    assert list(result['persona'])==['Ana','Luis','Eva']
    assert len(result)==3 and excluded.empty and summary['balanced']
    assert list(result['u_fila'])==[2,3,2]
    assert summary['missing_by_column']['edad']==2
    assert result['u_sha256'].str.len().eq(64).all()


def test_exact_duplicates_only_with_reason_and_conflicting_ids_kept(tmp_path):
    state=state_for(tmp_path,[pd.DataFrame({'GlobalID':['a','a'],'respuesta':['igual','distinta']}),pd.DataFrame({'GlobalID':['a'],'respuesta':['igual']})])
    plan=plan_for(state)
    frame,excluded,summary=assemble(state,plan)
    assert len(frame)==3 and summary['exact_duplicates']==1 and len(excluded)==0
    plan.duplicates='remove_exact'
    with pytest.raises(ValueError,match='Explique'):
        assemble(state,plan)
    plan.exclusion_reason='Se cargó la misma respuesta dos veces.'
    frame,excluded,summary=assemble(state,plan)
    assert len(frame)==2 and len(excluded)==1 and summary['balanced']
    assert summary['repeated_id_rows']==2
    assert frame['respuesta'].tolist()==['igual','distinta']


def test_collisions_dropped_columns_unacknowledged_and_bad_crs_rejected(tmp_path):
    state=state_for(tmp_path,[pd.DataFrame({'a':[1],'b':[2]})])
    plan=plan_for(state)
    plan.tables[0].columns={'a':'same','b':'same'}
    with pytest.raises(ValueError,match='misma tabla'):
        assemble(state,plan)
    plan.tables[0].columns={'a':'a'}
    with pytest.raises(ValueError,match='todas las columnas'):
        assemble(state,plan)
    plan=plan_for(state);plan.same_entity=False
    with pytest.raises(ValueError,match='misma clase'):
        assemble(state,plan)
    plan.same_entity=True;plan.tables[0].x='a';plan.tables[0].y='b';plan.tables[0].crs='invalid'
    with pytest.raises(ValueError,match='Sistema de coordenadas'):
        assemble(state,plan)


def test_each_source_transforms_its_own_crs(tmp_path):
    x,y=Transformer.from_crs(4326,9377,always_xy=True).transform(-75.57,6.24)
    state=state_for(tmp_path,[pd.DataFrame({'longitud':[-75.57],'latitud':[6.24]}),pd.DataFrame({'x':[x],'y':[y]})])
    plan=plan_for(state)
    plan.tables[1].x='x';plan.tables[1].y='y';plan.tables[1].crs='EPSG:9377'
    result,_,_=assemble(state,plan)
    assert result['u_longitud'].astype(float).tolist()==pytest.approx([-75.57,-75.57],abs=1e-6)
    assert result['u_latitud'].astype(float).tolist()==pytest.approx([6.24,6.24],abs=1e-6)


def test_api_preview_staleness_and_single_table_district_delivery(tmp_path):
    app=create_api(tmp_path)
    with TestClient(app) as client:
        sid=client.post('/api/sessions').json()['id'];base=f'/api/sessions/{sid}'
        for name,rows in [('a.csv','a,Popular,Santo Domingo,-75.56,6.24,2026-08-25 10:00:00'),('b.csv','b,Popular,Santo Domingo,-75.56,6.24,2026-08-25 10:00:00')]:
            content=('GlobalID,Comuna,Barrio,longitud,latitud,CreationDate\n'+rows+'\n').encode()
            assert client.post(base+'/files',files=[('files',(name,content))]).status_code==200
        state=app.state.session_store.get(sid)
        plan=plan_for(state).model_dump()
        assert client.put(base+'/union/draft',json=plan).status_code==200
        assert client.get(base+'/union/catalog').json()['draft']==plan
        preview=client.post(base+'/union/preview',json=plan)
        assert preview.status_code==200,preview.text
        token=preview.json()['token']
        source_file=next(iter(state.files.values()))
        original=source_file.read_bytes()
        source_file.write_bytes(original+b'c,Popular,Santo Domingo,-75.56,6.24,2026-08-25 10:00:00\n')
        assert client.post(base+'/union/create',json={'plan':plan,'token':token}).status_code==422
        source_file.write_bytes(original)
        assert client.post(base+'/union/create',json={'plan':plan,'token':'0'*64}).status_code==422
        response=client.post(base+'/union/create',json={'plan':plan,'token':token})
        assert response.status_code==200,response.text
        target=response.json()['session'];newbase=f"/api/sessions/{target['id']}"
        assert len(target['files'])==1 and target['union']['input_rows']==2
        assert len(client.get(base).json()['files'])==2
        target_state=app.state.session_store.get(target['id'])
        verify_evidence(target_state.root/'union_evidence',next(iter(target_state.files.values())))
        analysis=client.post(newbase+'/analyze').json()
        assert len(analysis['structures'])==1
        structure=analysis['structures'][0]
        values={f['name']:f['selected'] for f in structure['fields']}
        assert values['longitud']==['u_longitud']
        mapping=client.put(newbase+'/structures/'+structure['fingerprint']+'/mapping',json={'values':values,'coordinate_authority':'WGS84'})
        assert mapping.status_code==200,mapping.text
        delivery=client.post(newbase+'/run')
        assert delivery.status_code==200,delivery.text
        result=delivery.json();assert result['ok'] and result['union'] and result['rows']==2
        assert len(result['layers'])==1
        folder=__import__('pathlib').Path(result['definitiveOutput'])
        assert verify_attestation(folder/'ATTESTATION_GINF.json')['ok']
        evidence=folder/'EVIDENCIA'/'UNIFICACION'
        assert len(list((evidence/'originales').iterdir()))==2
        assert client.get(newbase+'/district-delivery/unified-table').status_code==200
        assert client.get(newbase+'/district-delivery/dictionary').status_code==200
        book=client.get(newbase+'/district-delivery/unified-table').content
        output=pd.read_excel(io.BytesIO(book),sheet_name='datos_estandar')
        assert len(output)==2
        assert {'id_enc','coord_x','coord_y'}<=set(output.columns)
        assert output['orig__GlobalID'].tolist()==['a','b']
        import sqlite3
        with sqlite3.connect(folder/'DATOS_SIG'/'entrega_revision.gpkg') as db:
            table=db.execute('SELECT table_name FROM gpkg_contents').fetchone()[0]
            dictionary=json.loads((folder/'EXPEDIENTE_DISTRITAL'/'DICCIONARIO_TECNICO.json').read_text(encoding='utf-8'))
            field=next(c['campo_gpkg'] for c in dictionary if c['campo_origen']=='orig__GlobalID')
            rows=db.execute('SELECT "'+field.replace(chr(34),chr(34)*2)+'" FROM "'+table.replace(chr(34),chr(34)*2)+'"').fetchall()
            assert rows==[('a',),('b',)]
        # An altered original blocks both evidence verification and delivery downloads.
        next((evidence/'originales').iterdir()).write_bytes(b'changed')
        assert client.get(newbase+'/district-delivery/unified-table').status_code==409


def test_multiple_sheets_exclusions_and_recovered_session(tmp_path):
    book=io.BytesIO()
    with pd.ExcelWriter(book) as writer:
        pd.DataFrame({'GlobalID':['a'],'valor':['uno']}).to_excel(writer,sheet_name='Enero',index=False)
        pd.DataFrame({'GlobalID':['a','b'],'valor':['uno','dos']}).to_excel(writer,sheet_name='Febrero',index=False)
    app=create_api(tmp_path)
    with TestClient(app) as client:
        sid=client.post('/api/sessions').json()['id'];base=f'/api/sessions/{sid}'
        assert client.post(base+'/files',files=[('files',('meses.xlsx',book.getvalue()))]).status_code==200
        source=app.state.session_store.get(sid)
        plan=plan_for(source);assert len(plan.tables)==2
        plan.duplicates='remove_exact';plan.exclusion_reason='Enero está incluido en febrero.'
        preview=client.post(base+'/union/preview',json=plan.model_dump()).json()
        assert (preview['input_rows'],preview['output_rows'],preview['excluded_rows'])==(3,2,1)
        new=client.post(base+'/union/create',json={'plan':plan.model_dump(),'token':preview['token']}).json()['session']
        target=app.state.session_store.get(new['id'])
        excluded=pd.read_excel(target.root/'union_evidence'/'EXCLUSIONES_JUSTIFICADAS.xlsx')
        assert len(excluded)==1 and excluded['u_hoja'][0]=='Febrero'
        assert list(pd.ExcelFile(next(iter(target.files.values()))).sheet_names)==['datos_unificados']
        evidence=target.root/'union_evidence'
        verify_evidence(evidence,next(iter(target.files.values())))
    restored=create_api(tmp_path)
    with TestClient(restored) as client:
        data=client.get(f"/api/sessions/{new['id']}").json()
        assert data['union']['output_rows']==2 and len(data['files'])==1
        assert client.get(base+'/union/catalog').json()['draft']['duplicates']=='remove_exact'


def test_source_change_after_preview_and_limits(tmp_path,monkeypatch):
    state=state_for(tmp_path,[pd.DataFrame({'GlobalID':['a']})])
    plan=plan_for(state)
    _,_,before=assemble(state,plan)
    next(iter(state.files.values())).write_bytes(b'changed')
    with pytest.raises(ValueError):
        assemble(state,plan)
    state=state_for(tmp_path,[pd.DataFrame({'GlobalID':['a','b']})])
    plan=plan_for(state)
    monkeypatch.setattr('survey_ginf.table_union.MAX_ROWS',1)
    with pytest.raises(ValueError,match='200.000'):
        assemble(state,plan)


def test_auto_is_a_real_sheet_name_not_automatic_selection(tmp_path):
    path=tmp_path/'auto.xlsx'
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({'GlobalID':['correcto']}).to_excel(writer,sheet_name='AUTO',index=False)
        pd.DataFrame({'GlobalID':['incorrecto'],'longitud':[-75.5],'latitud':[6.2]}).to_excel(writer,sheet_name='Otra',index=False)
    state=SimpleNamespace(files={'a'*32:path},file_names={},file_info={})
    plan=UnionPlan(tables=[{'file_id':'a'*32,'sheet':'AUTO','columns':{'GlobalID':'GlobalID'}}],same_entity=True)
    result,_,_=assemble(state,plan)
    assert result['GlobalID'].tolist()==['correcto']


def test_excel_boolean_and_integer_are_not_duplicate_answers(tmp_path):
    state=state_for(tmp_path,[pd.DataFrame({'respuesta':pd.Series([True,1,False,0],dtype=object)})])
    plan=plan_for(state);plan.duplicates='remove_exact';plan.exclusion_reason='Solo copias idénticas.'
    result,excluded,summary=assemble(state,plan)
    assert len(result)==4 and excluded.empty
    assert [type(v) for v in result['respuesta']]==[bool,int,bool,int]


def test_uncached_formula_excel_error_and_duplicate_headers_blocked(tmp_path):
    from openpyxl import Workbook
    for headers,value,match in [(['id','respuesta'],'=1+1','fórmula'),(['id','respuesta'],'#DIV/0!','error de Excel'),(['id','id'],'valor','encabezados')]:
        path=tmp_path/'bad.xlsx';book=Workbook();ws=book.active;ws.title='Datos';ws.append(headers);ws.append(['a',value]);book.save(path)
        state=SimpleNamespace(files={'a'*32:path},file_names={},file_info={})
        plan=UnionPlan(tables=[{'file_id':'a'*32,'sheet':'Datos','columns':{'id':'id','respuesta':'respuesta'}}],same_entity=True)
        with pytest.raises(ValueError,match=match):
            assemble(state,plan)


def test_destination_names_cannot_collide_after_excel_escape(tmp_path):
    state=state_for(tmp_path,[pd.DataFrame({'a':[1]}),pd.DataFrame({'b':[2]})])
    plan=plan_for(state);plan.tables[0].columns={'a':'=campo'};plan.tables[1].columns={'b':"'=campo"}
    with pytest.raises(ValueError,match='ambiguos'):
        assemble(state,plan)


def test_cell_integrity_detects_wrong_mapping_even_when_row_counts_match(tmp_path):
    from survey_ginf.union_integrity import verify_written,verify_final_cells,storage_frame
    from survey_ginf.io_utils import write_safe_excel_sheet,read_table
    from openpyxl import load_workbook
    original=pd.DataFrame({'id':pd.Series([12345678901234567,True,1],dtype=object),'codigo':['0001','NA','=SUM(1,1)']},dtype=object)
    stored,conversions=storage_frame(original)
    path=tmp_path/'union.xlsx'
    with pd.ExcelWriter(path) as writer:write_safe_excel_sheet(stored,writer,sheet_name='datos_unificados',index=False)
    summary={'cell_verification':verify_written(stored,path,'datos_unificados')}
    assert conversions=={'id':1}
    data=read_table(path,sheet_name='datos_unificados')
    assert data.id.tolist()==['12345678901234567',True,1]
    assert data.codigo.tolist()==['0001','NA',"'=SUM(1,1)"]
    final=tmp_path/'final.xlsx'
    data.columns=['orig__'+c for c in data.columns]
    with pd.ExcelWriter(final) as writer:write_safe_excel_sheet(data,writer,sheet_name='datos_estandar',index=False)
    verify_final_cells(summary,final)
    book=load_workbook(final);book['datos_estandar']['B2']='changed';book.save(final)
    with pytest.raises(ValueError,match='cambió valores'):
        verify_final_cells(summary,final)
