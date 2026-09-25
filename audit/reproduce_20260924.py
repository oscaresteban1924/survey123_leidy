from pathlib import Path
from tempfile import TemporaryDirectory
import json
from types import SimpleNamespace
from survey_ginf.release import build_release_candidate
from openpyxl import Workbook, load_workbook
from fastapi.testclient import TestClient
from survey_ginf.survey_builder import SurveyDesign, build_pilot
from survey_ginf.territory import TerritoryResolver
from survey_ginf.xlsform import patch_xlsform
from survey_ginf.prospective import prospective_blockers
from survey_ginf.web_api import create_api


def records(path):
    wb=load_workbook(path); rows=list(wb['survey'].values); h=rows[0]
    result={r[h.index('name')]:dict(zip(h,r)) for r in rows[1:]}; wb.close(); return result


def form(path, gps=False):
    t=TerritoryResolver(); c=t.comunas[0]; b=next(b for b in t.barrios if b['comuna_code']==c['code'])
    wb=Workbook(); s=wb.active;s.title='survey'
    s.append(['type','name','label','required','constraint'])
    s.append(['select_one comunas','comuna','Comuna','yes',''])
    s.append(['select_one barrios','barrio_'+c['code'],'Barrio','yes',''])
    if gps:s.append(['geopoint','gps','Ubicacion','yes',"pulldata('@geopoint',.,'x') < -75.5"])
    ch=wb.create_sheet('choices');ch.append(['list_name','name','label']);ch.append(['comunas',c['code'],c['name']]);ch.append(['barrios',b['code'],b['name']])
    wb.save(path);wb.close()

with TemporaryDirectory(prefix='audit-ginf-') as tmp:
    root=Path(tmp);out={}
    for gps in [False,True]:
        name='existing_gps' if gps else 'added_gps';src=root/(name+'.xlsx');dst=root/(name+'_out.xlsx');form(src,gps)
        r=patch_xlsform(src,dst,TerritoryResolver(),root/name/'media',root/name/'scripts',gps_accuracy_threshold=5,gps_accuracy_block=True)
        fields=records(dst);out[name]={'constraint':fields[r.geopoint].get('constraint'),'accuracy':fields[r.geopoint].get('body::accuracyThreshold'),'blockers':r.blockers+prospective_blockers(dst,r,accuracy=5,accuracy_block=True)}
        class SourceService:
            def _source_item(self, item_id):
                return SimpleNamespace(id=item_id,title=name,owner='audit')
            def _extract_source(self, source, temporary):
                media=temporary/'media';scripts=temporary/'scripts';media.mkdir();scripts.mkdir()
                return src,None,media,scripts
        candidate=build_release_candidate(SourceService(),name,TerritoryResolver(),root/'release',strict_prospective=True,gps_accuracy_threshold=5,gps_accuracy_block=True)
        out[name]['release_status']=candidate.status

    d=SurveyDesign(title='Prueba',purpose='Auditoria',author='Audit',accuracy=5,accuracy_reason='Proyecto',manzana_reason='No aplica',questions=[dict(id='q_num',label='Medida',kind='decimal',minimum=1.234567,maximum=1.234568)])
    result=build_pilot(d,root/'pilots');out['rounding']={'minimum':d.questions[0].minimum,'maximum':d.questions[0].maximum,'generated':records(root/'pilots'/result['id']/'encuesta.xlsx')['q_num']['constraint']}
    app=create_api(root/'sessions');state=app.state.session_store.create();base=f'/api/sessions/{state.id}/designer'
    with TestClient(app,raise_server_exceptions=False) as client:
        out['save_before_corruption']=client.put(base,json=d.model_dump()).status_code
        built=client.post(base+'/build',json=d.model_dump()).json()
        (state.root/'survey_pilots'/built['id']/'receipt.json').write_text('{',encoding='utf-8')
        out['receipt_corruption']={'get':client.get(base).status_code,'save':client.put(base+'?revision=1',json=d.model_dump()).status_code}
    print(json.dumps(out,ensure_ascii=True,indent=2))
