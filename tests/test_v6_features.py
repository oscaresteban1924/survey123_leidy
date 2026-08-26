from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import unittest

import pandas as pd
from openpyxl import Workbook

from survey_ginf.governance import GovernanceLedger
from survey_ginf.io_utils import file_sha256, write_normalized_xlsx
from survey_ginf.policy import QualityPolicy, load_policy
from survey_ginf.release import build_release_candidate, verify_release_candidate
from survey_ginf.review import apply_review_queue, write_review_queue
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
    wb.save(path)


class TestV6(unittest.TestCase):
    def test_policy_fingerprint_changes(self):
        a = QualityPolicy(); b = QualityPolicy(coordinate_tolerance_m=2.0)
        self.assertNotEqual(a.fingerprint, b.fingerprint)

    def test_workspace_detects_catalog_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); c,b = make_catalogs(root)
            prj = SurveyProject.init(root / "prj", comunas=c, barrios=b)
            self.assertTrue(prj.validate().ok)
            cp = prj.catalog_path("comunas"); assert cp
            cp.write_bytes(cp.read_bytes() + b"x")
            r = prj.validate(); self.assertFalse(r.ok); self.assertTrue(any("CATALOGO_CAMBIO" in x for x in r.issues))

    def test_ledger_cache(self):
        with tempfile.TemporaryDirectory() as td:
            led = GovernanceLedger(Path(td) / "c.sqlite")
            sig = led.artifact_signature("s","r","c","p","6")
            out = Path(td) / "o.txt"; out.write_text("ok")
            led.cache_record(signature=sig, source_sha256="s", recipe_sha256="r", catalog_fingerprint="c",
                             policy_fingerprint="p", app_version="6", output_path=str(out), output_sha256=file_sha256(out))
            self.assertEqual(led.cache_lookup(sig)["output_path"], str(out))
            self.assertTrue(led.verify().ok)

    def test_release_candidate_is_reproducible_and_verifiable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); c,b = make_catalogs(root); territory = TerritoryResolver(c,b)
            x = root / "source.xlsx"; make_xlsform(x)
            svc = DummyService(x)
            rc = build_release_candidate(svc, "abc123", territory, root / "releases", capture_target="HYBRID", use_js_projection=False)
            self.assertEqual(rc.status, "READY")
            self.assertTrue(rc.zip_path.exists())
            self.assertTrue(verify_release_candidate(rc.directory)["ok"])
            # cualquier cambio rompe la verificacion
            p = rc.directory / "form" / "standardized.xlsx"; p.write_bytes(p.read_bytes()+b"x")
            self.assertFalse(verify_release_candidate(rc.directory)["ok"])

    def test_review_apply_never_overwrites_base(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); c,b = make_catalogs(root); territory = TerritoryResolver(c,b)
            data = pd.DataFrame([{"id_enc":"id1","cod_com":"1","cod_bar":"No disponible","longitud":-75.56,"latitud":6.24,
                                  "coord_x":4716800.0,"coord_y":2248200.0,"fecha":"2026/08/25","hr_inicio":"No disponible",
                                  "hr_fin":"No disponible","disposit":"No disponible","cod_manz":"No aplica","observ":""}])
            audit = pd.DataFrame([{"estado":"REQUIERE_REVISION","fila":2,"id_derivado":False,"cod_com_prov":"fuente",
                                   "cod_bar_prov":"missing","lonlat_prov":"fuente","fecha_prov":"fuente","inicio_prov":"no_recuperable",
                                   "fin_prov":"no_recuperable","device_prov":"no_recuperable","observ_prov":"vacio","hallazgos":"cod_bar"}])
            out = root / "survey_GINF.xlsx"; write_normalized_xlsx(data,out,audit,{"x":"y"}); base_hash=file_sha256(out)
            queue = write_review_queue([(root/"survey.xlsx",data,audit,out,base_hash,"sourcehash","run")],root)
            q = pd.read_excel(queue, sheet_name="revision").astype(object); q.loc[0,"decision"]="CORREGIR"; q.loc[0,"corregir__cod_bar"]="101"; q.loc[0,"justificacion_revision"]="Validado contra catalogo"; q.loc[0,"revisor"]="tester"
            instr=pd.read_excel(queue,sheet_name="instrucciones"); arts=pd.read_excel(queue,sheet_name="artefactos")
            with pd.ExcelWriter(queue,engine="openpyxl") as w:
                q.to_excel(w,index=False,sheet_name="revision"); instr.to_excel(w,index=False,sheet_name="instrucciones"); arts.to_excel(w,index=False,sheet_name="artefactos")
            result=apply_review_queue(queue,territory,policy=QualityPolicy())
            self.assertEqual(file_sha256(out),base_hash)
            self.assertEqual(result.applied,1); self.assertTrue(result.outputs[0].exists())
            revised=pd.read_excel(result.outputs[0],sheet_name="datos_estandar")
            self.assertEqual(str(revised.loc[0,"cod_bar"]),"101")


    def test_compatibility_gate_blocks_2026_gaps(self):
        from openpyxl import Workbook
        from survey_ginf.compatibility import scan_xlsform
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "legacy.xlsx"
            wb = Workbook(); ws = wb.active; ws.title = "survey"
            ws.append(["type", "name", "label", "calculation"])
            ws.append(["calculate", "id_enc", "ID", "once(uuid())"])
            ws.append(["calculate", "cod", "Codigo", "pulldata('territorio','cod','k',${x})"])
            wb.save(p); wb.close()
            r = scan_xlsform(p, target="MOBILE", public=False)
            codes = {x.code for x in r.blockers}
            self.assertIn("S123_2026_ONCE_UNSUPPORTED", codes)
            self.assertIn("S123_2026_CSV_PULLDATA_UNSUPPORTED", codes)


if __name__ == "__main__": unittest.main()
