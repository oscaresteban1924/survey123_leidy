from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd
from openpyxl import Workbook

from survey_ginf.approval import verify_approval
from survey_ginf.attestation import attest_run, verify_attestation
from survey_ginf.batch import process_batch
from survey_ginf.custom_rules import apply_rulepack, load_rulepack
from survey_ginf.governance import GovernanceLedger
from survey_ginf.io_utils import file_sha256, read_table, write_normalized_xlsx
from survey_ginf.schema import MappingRecipe
from survey_ginf.metrics import build_metrics
from survey_ginf.policy import QualityPolicy
from survey_ginf.portfolio import scan_survey_portfolio
from survey_ginf.release import approve_release_candidate, build_release_candidate, publish_release_candidate
from survey_ginf.review import write_review_queue
from survey_ginf.review_control import approve_review_packet, apply_review_packet, prepare_review_packet
from survey_ginf.snapshot import compare_snapshots, freeze_project
from survey_ginf.territory import TerritoryResolver
from survey_ginf.workspace import SurveyProject


class DummySource:
    id = "abc123"
    title = "Survey Test"
    owner = "tester"
    tags = ["test"]
    snippet = "test"
    description = "test"


class DummyService:
    def __init__(self, xlsform: Path): self.xlsform = xlsform
    def _source_item(self, source_item_id): return DummySource()
    def _extract_source(self, source, tmp: Path):
        media = tmp / "media"; scripts = tmp / "scripts"; media.mkdir(); scripts.mkdir()
        return self.xlsform, None, media, scripts


def make_catalogs(root: Path):
    comunas = root / "COMUNA.xlsx"; barrios = root / "barrios.xlsx"
    pd.DataFrame({"CODIGO *": [1, 2], "NOMBRE *": ["Popular", "Santa Cruz"]}).to_excel(comunas, index=False)
    pd.DataFrame({"CODIGO *": [101, 201], "Barrio": ["Santo Domingo", "La Isla"],
                  "NOMBRE_COMUNA_CORREGIMIENTO": ["Popular", "Santa Cruz"]}).to_excel(barrios, index=False)
    return comunas, barrios


def make_xlsform(path: Path):
    wb = Workbook(); ws = wb.active; ws.title = "survey"
    ws.append(["type","name","label","required","readonly","default","calculation","bind::esri:fieldType"])
    ws.append(["geopoint","gps","GPS","","","","",""])
    ws.append(["select_one comunas","comuna","Comuna","","","","",""])
    ws.append(["select_one barrios","barrio","Barrio","","","","",""])
    ch = wb.create_sheet("choices"); ch.append(["list_name","name","label"])
    ch.append(["comunas","c1","Popular"]); ch.append(["barrios","b1","Santo Domingo"])
    wb.save(path); wb.close()


def base_data():
    return pd.DataFrame([{"id_enc":"id1","cod_com":"1","cod_bar":"No disponible","longitud":-75.56,"latitud":6.24,
                          "coord_x":4716800.0,"coord_y":2248200.0,"fecha":"2026/08/25","hr_inicio":"No disponible",
                          "hr_fin":"No disponible","disposit":"No disponible","cod_manz":"No aplica","observ":""}])


def base_audit():
    return pd.DataFrame([{"estado":"REQUIERE_REVISION","fila":2,"id_derivado":False,"cod_com_prov":"fuente",
                           "cod_bar_prov":"missing","lonlat_prov":"fuente","fecha_prov":"fuente","inicio_prov":"no_recuperable",
                           "fin_prov":"no_recuperable","device_prov":"no_recuperable","observ_prov":"vacio","hallazgos":"cod_bar"}])


class TestV7(unittest.TestCase):
    def test_pipeline_always_preserves_original_data_and_source_file(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b)
            source=root/"encuesta_completa.xlsx"
            pd.DataFrame({
                "GlobalID":["g1","g2"], "Comuna":["Popular","Santa Cruz"],
                "Barrio":["Santo Domingo","La Isla"], "longitud":[-75.56,-75.57],
                "latitud":[6.24,6.25], "CreationDate":["2026-08-25 10:00:00","2026-08-25 11:00:00"],
                "respuesta_libre":["Texto que no pertenece al estándar",None],
                "codigo_con_ceros":["00123","00456"],
            }).to_excel(source,index=False)
            source_hash=file_sha256(source); loaded=read_table(source)

            _,_,manifest=process_batch([source],root/"out",territory,require_approved_recipe=False,policy=QualityPolicy())

            self.assertEqual(manifest.iloc[0]["preservacion"],"VERIFICADO")
            self.assertEqual(file_sha256(source),source_hash)
            archived=Path(manifest.iloc[0]["fuente_preservada"])
            self.assertTrue(archived.exists()); self.assertEqual(file_sha256(archived),source_hash)
            output=Path(manifest.iloc[0]["salida"])
            standardized=pd.read_excel(output,sheet_name="datos_estandar")
            original_sheet=pd.read_excel(output,sheet_name="datos_originales",dtype=object)
            pd.testing.assert_frame_equal(original_sheet,loaded,check_dtype=False)
            self.assertEqual(original_sheet["codigo_con_ceros"].tolist(), ["00123", "00456"])
            for column in loaded.columns:
                self.assertIn(f"orig__{column}",standardized.columns)

            # Una receta antigua no puede volver a desactivar la garantía.
            self.assertTrue(MappingRecipe.from_dict({"keep_original":False}).keep_original)

            # La caché no es válida si alguien elimina la copia preservada.
            archived.unlink()
            _,_,rerun=process_batch([source],root/"out",territory,require_approved_recipe=False,policy=QualityPolicy())
            self.assertEqual(rerun.iloc[0]["estado_lote"],"PROCESADO")
            self.assertTrue(Path(rerun.iloc[0]["fuente_preservada"]).exists())

    def test_custom_rulepack_escalates_error(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rules.toml"
            p.write_text('''[rulepack]\nid="X"\nversion="1"\n[[rule]]\nid="X-OBS"\nfield="observ"\noperator="required"\nseverity="ERROR"\nmessage="Observacion requerida"\n''')
            pack = load_rulepack(p)
            data = base_data(); audit = base_audit(); audit.loc[0,"estado"] = "ESTANDARIZADO_BRECHA_HIST"
            out, summary, hits = apply_rulepack(data, audit, pack)
            self.assertEqual(out.loc[0,"estado"], "REQUIERE_REVISION")
            self.assertEqual(summary["errors"], 1)
            self.assertEqual(hits.iloc[0]["rule_id"], "X-OBS")

    def test_rulepack_schema_error_blocks_file(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b)
            source=root/"s.xlsx"
            pd.DataFrame([{"GlobalID":"g1","Comuna":"Popular","Barrio":"Santo Domingo","longitud":-75.56,"latitud":6.24,"CreationDate":"2026-08-25 10:00:00"}]).to_excel(source,index=False)
            rp=root/"rules.toml"
            rp.write_text('[rulepack]\nid="BROKEN"\nversion="1"\n[[rule]]\nid="MISSING"\nfield="campo_que_no_existe"\noperator="required"\nseverity="ERROR"\nmessage="Debe existir"\n')
            pack=load_rulepack(rp)
            _,_,manifest=process_batch([source],root/"out",territory,require_approved_recipe=False,policy=QualityPolicy(),rulepack=pack)
            self.assertEqual(manifest.iloc[0]["estado_lote"],"BLOQUEADO/ERROR")
            self.assertIn("RULEPACK_SCHEMA_ERROR",str(manifest.iloc[0]["error"]))

    def test_review_packet_enforces_dual_control(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); c,b = make_catalogs(root); territory = TerritoryResolver(c,b)
            data=base_data(); audit=base_audit(); out=root/"survey_GINF.xlsx"; write_normalized_xlsx(data,out,audit,{"x":"y"}); base_hash=file_sha256(out)
            queue=write_review_queue([(root/"survey.xlsx",data,audit,out,base_hash,"sourcehash","run")],root)
            q=pd.read_excel(queue,sheet_name="revision").astype(object); q.loc[0,"decision"]="CORREGIR"; q.loc[0,"corregir__cod_bar"]="101"; q.loc[0,"justificacion_revision"]="Catalogo oficial"; q.loc[0,"revisor"]="alice"
            instr=pd.read_excel(queue,sheet_name="instrucciones"); arts=pd.read_excel(queue,sheet_name="artefactos")
            with pd.ExcelWriter(queue,engine="openpyxl") as w:
                q.to_excel(w,index=False,sheet_name="revision"); instr.to_excel(w,index=False,sheet_name="instrucciones"); arts.to_excel(w,index=False,sheet_name="artefactos")
            pkt=prepare_review_packet(queue,root/"review",proposer="alice",note="propuesta")
            self.assertEqual(pkt.status,"READY_FOR_APPROVAL")
            with self.assertRaises(ValueError): approve_review_packet(pkt.directory,approver="alice",note="autoaprobacion")
            approval=approve_review_packet(pkt.directory,approver="bob",note="revisado")
            self.assertTrue(approval.exists())
            result,receipt=apply_review_packet(pkt.directory,territory,policy=QualityPolicy(),actor="bob")
            self.assertEqual(file_sha256(out),base_hash)
            self.assertEqual(result.applied,1); self.assertTrue(receipt.exists())

    def test_release_candidate_requires_separate_approver(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b); x=root/"source.xlsx"; make_xlsform(x)
            rc=build_release_candidate(DummyService(x),"abc123",territory,root/"releases",capture_target="HYBRID",use_js_projection=False,prepared_by="alice")
            with self.assertRaises(ValueError): approve_release_candidate(rc.directory,approver="alice",note="same")
            ap=approve_release_candidate(rc.directory,approver="bob",note="second pair of eyes")
            m=json.loads((rc.directory/"RELEASE_MANIFEST.json").read_text())
            v=verify_approval(ap,subject_type="SURVEY123_RELEASE",subject_id=m["release_id"],subject_sha256=file_sha256(rc.directory/"RELEASE_MANIFEST.json"),proposer="alice")
            self.assertTrue(v.ok)
            self.assertTrue(rc.zip_path.exists())

    def test_project_snapshot_detects_change(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); prj=SurveyProject.init(root/"prj",comunas=c,barrios=b)
            s1=freeze_project(prj.root)
            f=root/"input.csv"; f.write_text("a\n1\n"); prj.register_inputs([f],copy_into_project=True)
            s2=freeze_project(prj.root,prj.root/"logs"/"snapshot2.json")
            d=compare_snapshots(s1,s2)
            self.assertFalse(d["same_root"]); self.assertTrue(any("inputs/" in x for x in d["added"]))

    def test_parallel_batch_keeps_ledger_chain(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b)
            # Nombres exactos ayudan al detector; horas/dispositivo ausentes se registran como brecha historica.
            rows=[{"GlobalID":"g1","Comuna":"Popular","Barrio":"Santo Domingo","longitud":-75.56,"latitud":6.24,"CreationDate":"2026-08-25 10:00:00"}]
            files=[]
            for i in range(2):
                f=root/f"s{i}.xlsx"; pd.DataFrame(rows).to_excel(f,index=False); files.append(f)
            out=root/"out"; led=GovernanceLedger(out/".survey_ginf"/"control_v7.sqlite")
            csv,j,manifest=process_batch(files,out,territory,require_approved_recipe=False,ledger=led,policy=QualityPolicy(),workers=2)
            self.assertTrue(led.verify().ok)
            self.assertEqual(len(manifest),2)
            self.assertTrue((out/"METRICAS_GINF.json").exists())
            met=build_metrics(j); self.assertEqual(met["workers"],2); self.assertEqual(met["files_processed"],2)

    def test_attestation_detects_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/"MANIFIESTO_LOTE_GINF.json").write_text(json.dumps({"survey_ginf_version":"7.1.0","run_id":"r","catalog_fingerprint":"c","policy":{"fingerprint":"p"},"rulepack":{"fingerprint":"q"}}))
            (root/"RESUMEN_LOTE_GINF.csv").write_text("a\n1\n")
            att=attest_run(root,actor="tester")
            self.assertTrue(verify_attestation(att)["ok"])
            (root/"RESUMEN_LOTE_GINF.csv").write_text("a\n2\n")
            self.assertFalse(verify_attestation(att)["ok"])

    def test_publish_never_creates_before_valid_approval(self):
        class Props(dict):
            pass
        class DummyPublished:
            properties = Props(id="new123")
        class DummySurvey:
            properties = Props(id="draft123")
            def publish(self, **kwargs): return DummyPublished()
        class Manager:
            def __init__(self): self.calls=0
            def create(self, **kwargs): self.calls+=1; return DummySurvey()
        class Content:
            def search(self, **kwargs): return []
        class Users:
            class Me: username="publisher"
            me=Me()
        class GIS:
            users=Users(); content=Content()
        class PublishService(DummyService):
            def __init__(self,xls): super().__init__(xls); self.manager=Manager(); self.gis=GIS()
            def _require(self): return None
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b); x=root/"source.xlsx"; make_xlsform(x)
            svc=PublishService(x)
            rc=build_release_candidate(svc,"abc123",territory,root/"releases",capture_target="HYBRID",use_js_projection=False,prepared_by="alice")
            with self.assertRaises(RuntimeError): publish_release_candidate(svc,rc.directory)
            self.assertEqual(svc.manager.calls,0)
            approve_release_candidate(rc.directory,approver="bob",note="checked")
            receipt=publish_release_candidate(svc,rc.directory)
            self.assertEqual(svc.manager.calls,1); self.assertEqual(receipt.new_item_id,"new123")

    def test_portfolio_scan_is_read_only_inventory(self):
        class PortfolioSvc:
            def list_surveys(self):
                from survey_ginf.arcgis_service import SurveyInfo
                return [SurveyInfo("a","A","owner"),SurveyInfo("b","B","owner")]
            def preflight_standardized_copy(self,item_id,territory,**kwargs):
                class PR: blockers=[]; unresolved_choices=[]
                class PF:
                    ok=True; patch_report=PR(); warnings=[]
                return PF()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=make_catalogs(root); territory=TerritoryResolver(c,b)
            csv,js,frame=scan_survey_portfolio(PortfolioSvc(),territory,root)
            self.assertEqual(len(frame),2); self.assertTrue((frame["status"]=="READY").all())
            self.assertTrue(csv.exists()); self.assertTrue(js.exists())


if __name__ == "__main__": unittest.main()
