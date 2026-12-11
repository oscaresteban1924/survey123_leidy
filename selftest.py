"""Pruebas de regresion Survey GINF sin credenciales ArcGIS.

Ejecutar desde la raiz:
    python selftest.py
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import zipfile

import pandas as pd
from openpyxl import Workbook, load_workbook
from pyproj import Transformer

from survey_ginf.detector import detect_mapping, projected_crs_candidates, schema_fingerprint, semantic_signature
from survey_ginf.harmonizer import harmonize_dataframe
from survey_ginf.preflight import preflight_file
from survey_ginf.quality import evaluate_quality
from survey_ginf.recipes import RecipeStore
from survey_ginf.schema import APP_VERSION, MappingRecipe
from survey_ginf.territory import TerritoryResolver
from survey_ginf.textnorm import normalize_text
from survey_ginf.xlsform import patch_xlsform
from survey_ginf.arcgis_service import Survey123Service
from survey_ginf.governance import GovernanceLedger
from survey_ginf.intelligence import mapping_evidence, mapping_risk_summary
from survey_ginf.review import write_review_queue


def _make_xlsform(path: Path, spatial_type: str = "geopoint", bad_choice: bool = False):
    wb = Workbook()
    ws = wb.active
    ws.title = "survey"
    ws.append(["type", "name", "label", "calculation", "default", "bind::esri:fieldType"])
    ws.append([spatial_type, "ubicacion", "Ubicacion", "", "", ""])
    ws.append(["select_one comunas", "comuna", "Comuna o corregimiento", "", "", ""])
    ws.append(["select_one barrios_6", "barrio_6", "Barrio Comuna 6", "", "", ""])
    ch = wb.create_sheet("choices")
    ch.append(["list_name", "name", "label"])
    ch.append(["comunas", "c6", "Doce de Octubre"])
    ch.append(["barrios_6", "b610", "Mirador del Doce"])
    if bad_choice:
        ch.append(["barrios_6", "bogus", "Barrio que no existe en catalogo"])
    settings = wb.create_sheet("settings")
    settings.append(["form_title", "form_id"])
    settings.append(["Prueba GINF", "prueba_ginf"])
    wb.save(path)



class _FakeContent:
    def __init__(self, source): self.source = source
    def get(self, item_id): return self.source if item_id == self.source.id else None


class _FakeGIS:
    def __init__(self, source): self.content = _FakeContent(source)


class _FakeSource:
    type = "Form"
    tags = ["prueba"]
    snippet = "prueba"
    description = ""
    def __init__(self, item_id: str, title: str, package: Path):
        self.id, self.title, self.package = item_id, title, package
    def download(self, save_path: str, file_name: str):
        target = Path(save_path) / file_name
        shutil.copy2(self.package, target)
        return str(target)


class _FakePublishedSurvey:
    def __init__(self, item_id="new_form"):
        self.properties = {"id": item_id}
        self.publish_calls = 0
    def publish(self, **kwargs):
        self.publish_calls += 1
        assert Path(kwargs["xlsform"]).exists()
        return self


class _FakeManager:
    def __init__(self):
        self.create_calls = 0
        self.last = None
    def create(self, **kwargs):
        self.create_calls += 1
        self.last = _FakePublishedSurvey(f"new_{self.create_calls}")
        return self.last


def _package_form(xlsx: Path, zip_path: Path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(xlsx, arcname=xlsx.name)


def main() -> int:
    assert APP_VERSION == (Path(__file__).resolve().parent / "VERSION").read_text(encoding="utf-8").strip()

    # Regresion de normalizacion: nunca romper palabras que comienzan por "no".
    assert normalize_text("Nombre completo") == "nombre completo"
    assert normalize_text("El Noral") == "el noral"
    assert normalize_text("Versalles No.1") == "versalles no 1"
    assert normalize_text("Santo Domingo Savio N°2") == "santo domingo savio no 2"

    with TemporaryDirectory(prefix="survey_ginf_selftest_") as td:
        d = Path(td)
        pd.DataFrame({
            "CODIGO *": [6, 11, 60, 80],
            "NOMBRE *": ["Doce de Octubre", "Laureles Estadio", "Corregimiento de San Cristóbal", "Corregimiento de San Antonio de Prado"],
        }).to_excel(d / "com.xlsx", index=False)
        pd.DataFrame({
            "CODIGO *": [610, "Inst_15", "AE7", "AUC1"],
            "Barrio": ["Mirador del Doce", "U.P.B", "Área de Expansión San Antonio de Prado", "Cabecera Urbana Corregimiento San Cristóbal"],
            "NOMBRE_COMUNA_CORREGIMIENTO": ["Doce de Octubre", "Laureles Estadio", "Corregimiento de San Antonio de Prado", "Corregimiento de San Cristóbal"],
        }).to_excel(d / "bar.xlsx", index=False)

        territory = TerritoryResolver(d / "com.xlsx", d / "bar.xlsx")
        assert territory.catalog_validation()["ok"]
        assert territory.resolve_comuna("06").code == "6"
        assert territory.resolve_barrio("0610", "06").code == "610"
        assert territory.resolve_barrio("Inst_15", "11").code == "Inst_15"

        # Textos truncados observados en los casos reales suministrados.
        m = territory.resolve_barrio("Área de Expansión San Antonio d", "80")
        assert m.code == "AE7" and m.method == "unique_prefix_truncado"
        m = territory.resolve_barrio("Cabecera Urbana Corregimiento S", "60")
        assert m.code == "AUC1" and m.method == "unique_prefix_truncado"

        assert territory.resolve_comuna("99 Todo el Distrito").code is None
        assert territory.resolve_comuna("99 Todo el Distrito").method == "prefix_code_fuera_catalogo"

        # Deteccion: x/y geograficos NO se confunden con coordenadas proyectadas.
        df = pd.DataFrame({
            "Comuna o corregimiento": ["6 Doce de Octubre"],
            "Barrio": ["Mirador del Doce"],
            "x": [-75.57], "y": [6.25], "CreationDate": ["2026-08-25"],
        })
        det = detect_mapping(df)
        assert det.recipe.lon_source == "x" and det.recipe.lat_source == "y"
        assert det.recipe.x_source is None and det.recipe.y_source is None
        assert det.recipe.start_source is None and det.recipe.end_source is None

        # CRS: Origen Nacional es demostrable por rango/ubicacion; antiguo Bogota zone no.
        x9377, y9377 = Transformer.from_crs("EPSG:4326", "EPSG:9377", always_xy=True).transform(-75.57, 6.25)
        guesses = projected_crs_candidates(pd.Series([x9377]), pd.Series([y9377]))
        assert len(guesses) == 1 and guesses[0].crs == "EPSG:9377"
        x3116, y3116 = Transformer.from_crs("EPSG:4326", "EPSG:3116", always_xy=True).transform(-75.57, 6.25)
        guesses = projected_crs_candidates(pd.Series([x3116]), pd.Series([y3116]))
        assert len(guesses) > 1 and any(g.crs == "EPSG:3116" for g in guesses)

        # ID derivado estable ante cambio de nombre de archivo y observaciones vacias permitidas.
        recipe = MappingRecipe(
            comuna_source="Comuna o corregimiento", barrio_sources=["Barrio"],
            lon_source="x", lat_source="y", fecha_source="CreationDate",
        )
        h1 = harmonize_dataframe(df, recipe, territory, source_name="uno.xlsx")
        h2 = harmonize_dataframe(df, recipe, territory, source_name="renombrado.xlsx")
        assert h1.data.loc[0, "id_enc"] == h2.data.loc[0, "id_enc"]
        assert h1.data.loc[0, "observ"] == ""
        q = evaluate_quality(h1.data, h1.provenance, territory)
        assert bool(q.rows.loc[0, "observ_atributo_ok"])
        assert not bool(q.rows.loc[0, "observ_tiene_valor"])
        assert q.rows.loc[0, "estado"] == "ESTANDARIZADO_BRECHA_HIST"

        # Receta: deteccion != aprobacion. El modo seguro bloquea borradores.
        source = d / "source.xlsx"
        df.to_excel(source, index=False)
        loaded = pd.read_excel(source)
        fp = schema_fingerprint(loaded.columns)
        sem = semantic_signature(loaded)
        store = RecipeStore(d / "recipes")
        store.save(fp, recipe, approved=False, semantic_signature=sem, catalog_fingerprint=territory.catalog_fingerprint)
        pf = preflight_file(source, territory, recipes=store, require_approved_recipe=True)
        assert "RECETA_NO_APROBADA" in pf.blockers
        store.save(fp, recipe, approved=True, semantic_signature=sem, catalog_fingerprint=territory.catalog_fingerprint)
        pf = preflight_file(source, territory, recipes=store, require_approved_recipe=True)
        assert pf.ok
        rec = store.load_record(fp, sem)
        assert rec and rec.recipe_sha256 and rec.approved_by
        # Guardar otra version conserva la anterior en _history.
        store.save(fp, recipe, approved=True, semantic_signature=sem, catalog_fingerprint=territory.catalog_fingerprint)
        assert list((d / "recipes" / "_history" / f"{fp}__{sem}").glob("*.json"))

        # Inteligencia explicable: x/y deben quedar como candidatos fuertes a lon/lat.
        ev = mapping_evidence(df, territory=territory, top_n=3)
        lon_top = ev[(ev.campo_estandar == "longitud") & (ev["rank"] == 1)].iloc[0]
        lat_top = ev[(ev.campo_estandar == "latitud") & (ev["rank"] == 1)].iloc[0]
        assert lon_top.columna_fuente == "x" and lat_top.columna_fuente == "y"
        assert isinstance(mapping_risk_summary(ev)["risks"], list)

        # XLSForm controlado: geopoint obligatorio/read-only/position + trazabilidad.
        source_form = d / "form.xlsx"
        patched = d / "patched.xlsx"
        _make_xlsform(source_form)
        report = patch_xlsform(source_form, patched, territory, d / "media", d / "scripts", gps_accuracy_threshold=10)
        assert not report.blockers, report.blockers
        assert report.prospective_status == "MODELO_NATIVO_EPSG9377"
        wb = load_workbook(patched, data_only=False)
        ws = wb["survey"]
        headers = {str(c.value): c.column for c in ws[1] if c.value is not None}
        rows = {str(ws.cell(r, headers["name"]).value): r for r in range(2, ws.max_row + 1)}
        gr = rows["ubicacion"]
        assert ws.cell(gr, headers["required"]).value == "yes"
        assert ws.cell(gr, headers["readonly"]).value == "yes"
        assert ws.cell(gr, headers["default"]).value == "position"
        assert float(ws.cell(gr, headers["body::accuracyThreshold"]).value) == 10.0
        for name in ("id_enc", "fecha", "hr_inicio", "hr_fin", "disposit", "dev_app", "dev_tz", "longitud", "latitud", "coord_x", "coord_y", "gps_acc", "ginf_ver", "ginf_cat", "ginf_ctrl", "observ"):
            assert name in rows, name
        assert "userAgent" in str(ws.cell(rows["disposit"], headers["calculation"]).value)
        assert str(ws.cell(rows["id_enc"], headers["calculation"]).value).strip() == "uuid()"
        assert "once(" not in str(ws.cell(rows["id_enc"], headers["calculation"]).value).lower()
        assert "pulldata('territorio'" not in str(ws.cell(rows["cod_com"], headers["calculation"]).value).lower()
        assert "pulldata('territorio'" not in str(ws.cell(rows["cod_bar"], headers["calculation"]).value).lower()
        assert report.territory_lookup_mode == "INLINE_FORMULA"
        assert not [x for x in report.compatibility_issues if x.get("severity") == "BLOCKER"], report.compatibility_issues
        assert report.capture_target == "HYBRID"
        assert not ws.cell(rows["observ"], headers["required"]).value
        wb.close()

        mobile_patched = d / "mobile_patched.xlsx"
        mobile_report = patch_xlsform(source_form, mobile_patched, territory, d / "mm", d / "ss", capture_target="MOBILE")
        mwb = load_workbook(mobile_patched, data_only=False); mws = mwb["survey"]
        mh = {str(c.value): c.column for c in mws[1] if c.value is not None}
        mrows = {str(mws.cell(r, mh["name"]).value): r for r in range(2, mws.max_row + 1)}
        assert mws.cell(mrows["disposit"], mh["type"]).value == "deviceid"
        assert "dev_model" in mrows and "dev_os" in mrows
        assert mobile_report.capture_target == "MOBILE"
        mwb.close()

        # Nunca convertir geotrace/geoshape automaticamente a geopoint.
        geotrace = d / "geotrace.xlsx"
        _make_xlsform(geotrace, spatial_type="geotrace")
        report2 = patch_xlsform(geotrace, d / "geotrace_patched.xlsx", territory, d / "m2", d / "s2")
        assert "GEOMETRIA_NO_PUNTUAL" in report2.blockers

        # Una opcion territorial sin codigo oficial bloquea publicacion prospectiva.
        bad = d / "bad.xlsx"
        _make_xlsform(bad, bad_choice=True)
        report3 = patch_xlsform(bad, d / "bad_patched.xlsx", territory, d / "m3", d / "s3")
        assert "OPCIONES_TERRITORIALES_SIN_CODIGO_OFICIAL" in report3.blockers
        assert report3.unresolved_choices

        # Garantia transaccional: si preflight falla, NO se llama create() en ArcGIS.
        bad_zip = d / "bad_form.zip"
        _package_form(geotrace, bad_zip)
        bad_source = _FakeSource("bad_id", "Bad survey", bad_zip)
        svc = Survey123Service(); svc.gis = _FakeGIS(bad_source); svc.manager = _FakeManager()
        try:
            svc.create_standardized_copy("bad_id", territory)
            raise AssertionError("La ruta directa debe estar deshabilitada por gobernanza")
        except RuntimeError as exc:
            assert "RUTA_DIRECTA_DESHABILITADA" in str(exc)
        assert svc.manager.create_calls == 0
        try:
            svc.create_standardized_copy("bad_id", territory, unsafe_bypass_governance=True)
            raise AssertionError("El geotrace debio bloquear la copia incluso en bypass técnico")
        except RuntimeError as exc:
            assert "CONTROL_DISTRITAL_OBLIGATORIO" in str(exc)
        assert svc.manager.create_calls == 0

        # La ruta directa solo existe como bypass técnico explícito; el flujo normal usa Release Candidate.
        good_zip = d / "good_form.zip"
        _package_form(source_form, good_zip)
        good_source = _FakeSource("good_id", "Good survey", good_zip)
        svc2 = Survey123Service(); svc2.gis = _FakeGIS(good_source); svc2.manager = _FakeManager()
        try:
            svc2.create_standardized_copy("good_id", territory, gps_accuracy_threshold=10, unsafe_bypass_governance=True)
            raise AssertionError("Ni una encuesta válida puede omitir el expediente obligatorio")
        except RuntimeError as exc:
            assert "CONTROL_DISTRITAL_OBLIGATORIO" in str(exc)
        assert svc2.manager.create_calls == 0

        # Bitacora encadenada y cola de revision.
        ledger = GovernanceLedger(d / "control.sqlite")
        run = ledger.start_run(APP_VERSION, territory.catalog_fingerprint, 1)
        ledger.append("TEST_EVENT", {"ok": True}, run_id=run)
        ledger.finish_run(run, status="COMPLETED", processed=1, blocked=0)
        assert ledger.verify().ok and ledger.verify().events >= 3
        exported = ledger.export_jsonl(d / "ledger.jsonl")
        assert exported.exists() and exported.stat().st_size > 0

        review_path = write_review_queue([(source, h1.data, q.rows)], d)
        assert review_path.exists()
        review_df = pd.read_excel(review_path, sheet_name="revision")
        assert len(review_df) == 0  # este registro queda brecha historica, no REQUIERE_REVISION

    print("SELFTEST_OK", APP_VERSION)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
