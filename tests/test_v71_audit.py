from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd
from openpyxl import Workbook

from survey_ginf.arcgis_service import Survey123Service
from survey_ginf.approval import verify_approval
from survey_ginf.cli import build_parser, main as cli_main
from survey_ginf.io_utils import file_sha256
from survey_ginf.recipes import RecipeStore
from survey_ginf.release import (
    approve_release_candidate,
    build_release_candidate,
    publish_release_candidate,
    verify_release_candidate,
)
from survey_ginf.schema import MappingRecipe
from survey_ginf.territory import TerritoryResolver


class Source:
    id = "src1"
    title = "Survey Audit"
    owner = "owner"
    tags = ["audit"]
    snippet = "audit"
    description = "audit"
    type = "Form"


class AssetService:
    def __init__(self, xls: Path, asset_bytes: bytes = b"asset"):
        self.xls = xls
        self.asset_bytes = asset_bytes
    def _source_item(self, item_id):
        return Source()
    def _extract_source(self, source, tmp: Path):
        media = tmp / "media"; scripts = tmp / "scripts"; media.mkdir(); scripts.mkdir()
        (media / "asset.txt").write_bytes(self.asset_bytes)
        return self.xls, {"queryInfo": {"mode": "manual"}}, media, scripts


def catalogs(root: Path):
    c = root / "COMUNA.xlsx"; b = root / "barrios.xlsx"
    pd.DataFrame({"CODIGO *": [1], "NOMBRE *": ["Popular"]}).to_excel(c, index=False)
    pd.DataFrame({"CODIGO *": [101], "Barrio": ["Santo Domingo"], "NOMBRE_COMUNA_CORREGIMIENTO": ["Popular"]}).to_excel(b, index=False)
    return c, b


def xlsform(path: Path):
    wb = Workbook(); ws = wb.active; ws.title = "survey"
    ws.append(["type","name","label","required","readonly","default","calculation","bind::esri:fieldType"])
    ws.append(["geopoint","gps","GPS","","","","",""])
    ws.append(["select_one comunas","comuna","Comuna","","","","",""])
    ws.append(["select_one barrios","barrio","Barrio","","","","",""])
    ch = wb.create_sheet("choices"); ch.append(["list_name","name","label"])
    ch.append(["comunas","c1","Popular"]); ch.append(["barrios","b1","Santo Domingo"])
    wb.save(path); wb.close()


class Props(dict):
    pass


class Published:
    properties = Props(id="published1")


class CreatedSurvey:
    properties = Props(id="draft1")
    def publish(self, **kwargs):
        return Published()


class Manager:
    def __init__(self): self.calls = 0
    def create(self, **kwargs): self.calls += 1; return CreatedSurvey()


class FailingSearchContent:
    def search(self, **kwargs):
        raise RuntimeError("portal unavailable")


class Users:
    class Me: username = "publisher"
    me = Me()


class GIS:
    users = Users()
    content = FailingSearchContent()


class PublishService(AssetService):
    def __init__(self, xls: Path):
        super().__init__(xls); self.manager = Manager(); self.gis = GIS()
    def _require(self): return None


class TestFinalAudit(unittest.TestCase):
    def test_release_identity_includes_media_assets(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); c,b = catalogs(root); territory = TerritoryResolver(c,b); x = root/"s.xlsx"; xlsform(x)
            rc1 = build_release_candidate(AssetService(x,b"A"),"src1",territory,root/"r1",use_js_projection=False)
            rc2 = build_release_candidate(AssetService(x,b"B"),"src1",territory,root/"r2",use_js_projection=False)
            self.assertNotEqual(rc1.release_id, rc2.release_id)
            self.assertTrue(verify_release_candidate(rc1.directory)["ok"])
            self.assertTrue(verify_release_candidate(rc2.directory)["ok"])

    def test_reprepare_same_release_preserves_approval_and_zip_is_stable(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=catalogs(root); territory=TerritoryResolver(c,b); x=root/"s.xlsx"; xlsform(x); svc=AssetService(x)
            clock = SimpleNamespace(datetime=Mock(wraps=datetime), timezone=timezone)
            clock.datetime.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            with patch("openpyxl.writer.excel.datetime", clock):
                rc1=build_release_candidate(svc,"src1",territory,root/"rel",use_js_projection=False,prepared_by="alice")
            approve_release_candidate(rc1.directory,approver="bob",note="revisión independiente completa")
            zip_hash_approved=file_sha256(rc1.zip_path)
            clock.datetime.now.return_value = datetime(2026, 1, 2, tzinfo=timezone.utc)
            with patch("openpyxl.writer.excel.datetime", clock):
                rc2=build_release_candidate(svc,"src1",territory,root/"rel",use_js_projection=False,prepared_by="alice")
            self.assertEqual(rc1.release_id,rc2.release_id)
            self.assertTrue((rc2.directory/"RELEASE_APPROVAL.json").exists())
            self.assertEqual(zip_hash_approved,file_sha256(rc2.zip_path))

    def test_unmanifested_file_invalidates_release(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=catalogs(root); territory=TerritoryResolver(c,b); x=root/"s.xlsx"; xlsform(x)
            rc=build_release_candidate(AssetService(x),"src1",territory,root/"rel",use_js_projection=False)
            (rc.directory/"scripts"/"injected.js").write_text("evil")
            v=verify_release_candidate(rc.directory)
            self.assertFalse(v["ok"])
            self.assertTrue(any("ARCHIVO_NO_MANIFESTADO" in f for f in v["failures"]))

    def test_duplicate_verification_fails_closed_before_create(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); c,b=catalogs(root); territory=TerritoryResolver(c,b); x=root/"s.xlsx"; xlsform(x); svc=PublishService(x)
            rc=build_release_candidate(svc,"src1",territory,root/"rel",use_js_projection=False,prepared_by="alice")
            approve_release_candidate(rc.directory,approver="bob",note="revisión independiente completa")
            with self.assertRaisesRegex(RuntimeError,"fail-closed"):
                publish_release_candidate(svc,rc.directory)
            self.assertEqual(svc.manager.calls,0)

    def test_direct_create_route_is_governance_blocked(self):
        svc=Survey123Service()
        with self.assertRaisesRegex(RuntimeError,"RUTA_DIRECTA_DESHABILITADA"):
            svc.create_standardized_copy("x",None)  # gate occurs before ArcGIS access

    def test_recipe_approval_records_actor_and_note(self):
        with tempfile.TemporaryDirectory() as td:
            store=RecipeStore(Path(td)/"recipes")
            store.save("abc",MappingRecipe(id_source="GlobalID"),approved=True,approved_by="carla",approval_note="Comparé columnas y dominios oficiales")
            r=store.load_record("abc")
            self.assertEqual(r.approved_by,"carla")
            self.assertEqual(r.approval_note,"Comparé columnas y dominios oficiales")

    def test_cli_breakglass_is_not_usable_by_single_flag(self):
        old=os.environ.pop("SURVEY_GINF_BREAK_GLASS",None)
        try:
            code=cli_main(["release-publish","--profile","x","--candidate","dummy","--emergency-unapproved","--override-reason","emergencia documentada suficientemente larga"])
            self.assertEqual(code,2)
        finally:
            if old is not None: os.environ["SURVEY_GINF_BREAK_GLASS"]=old

    def test_cli_parser_exposes_final_governance_commands(self):
        parser=build_parser()
        for argv in [
            ["review-propose","--queue","q.xlsx","--out","o","--proposer","a"],
            ["release-approve","--candidate","c","--approver","b","--note","ok"],
            ["portfolio-scan","--comunas","c","--barrios","b","--out","o","--profile","p"],
        ]:
            ns=parser.parse_args(argv)
            self.assertTrue(ns.cmd)

    def test_extract_source_rejects_zip_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); z=root/"evil.zip"
            with zipfile.ZipFile(z,"w") as f: f.writestr("../escape.txt","x")
            class DownloadSource:
                id="evil"
                def download(self,save_path,file_name): return str(z)
            svc=Survey123Service()
            with self.assertRaisesRegex(RuntimeError,"ruta insegura"):
                svc._extract_source(DownloadSource(),root/"tmp")


if __name__ == "__main__":
    unittest.main()
