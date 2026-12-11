from pathlib import Path
import json
import tempfile
import unittest
import zipfile

import pandas as pd
import shapefile
from auth_client import TestClient

from survey_ginf.io_utils import file_sha256
from survey_ginf.web_api import create_api
from survey_ginf.spatial_export import export_point_shapefile


class WebApiTests(unittest.TestCase):
    @staticmethod
    def _approve_all(client, session_id):
        analysis = client.post(f"/api/sessions/{session_id}/analyze").json()
        for structure in analysis["structures"]:
            values = {field["name"]: field["selected"] for field in structure["fields"]}
            response = client.put(
                f"/api/sessions/{session_id}/structures/{structure['fingerprint']}/mapping",
                json={"values": values, "actor": "prueba", "approval_note": "Mapping revisado en prueba."},
            )
            assert response.status_code == 200, response.text
        return analysis

    def test_react_api_flow_runs_pipeline_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "encuesta_web.xlsx"
            pd.DataFrame({
                "GlobalID": ["g1", "g2"],
                "Comuna": ["Popular", "Santa Cruz"],
                "Barrio": ["Santo Domingo", "La Isla"],
                "longitud": [-75.56, -75.57],
                "latitud": [6.24, 6.25],
                "CreationDate": ["2026-08-25 10:00:00", "2026-08-25 11:00:00"],
                "respuesta_libre": ["Debe preservarse", "También debe preservarse"],
            }).to_excel(source, index=False)
            source_hash = file_sha256(source)
            client = TestClient(create_api(root / "web-data"))

            session = client.post("/api/sessions").json()
            session_id = session["id"]
            with source.open("rb") as handle:
                response = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[("files", (source.name, handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
                )
            self.assertEqual(response.status_code, 200)

            analysis = client.post(f"/api/sessions/{session_id}/analyze").json()
            self.assertEqual(analysis["total"], 1)
            structure = analysis["structures"][0]
            values = {field["name"]: field["selected"] for field in structure["fields"]}
            saved = client.put(
                f"/api/sessions/{session_id}/structures/{structure['fingerprint']}/mapping",
                json={"values": values},
            )
            self.assertEqual(saved.status_code, 200)

            preflight = client.post(f"/api/sessions/{session_id}/preflight")
            self.assertEqual(preflight.status_code, 200)
            self.assertTrue(preflight.json()["ok"])
            result = client.post(f"/api/sessions/{session_id}/run")
            self.assertEqual(result.status_code, 200)
            payload = result.json()
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["preservation"], "COMPLETA")
            self.assertTrue(Path(payload["definitiveOutput"]).is_dir())
            self.assertEqual(len(payload["layers"]), 1)
            layer = payload["layers"][0]
            self.assertEqual(layer["crs"], "EPSG:9377")
            self.assertEqual(layer["geometries"], 2)
            shp = Path(layer["shp"])
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                self.assertTrue(shp.with_suffix(suffix).is_file(), suffix)
            self.assertTrue(Path(layer["zip"]).is_file())
            downloaded = client.get(layer["downloadUrl"])
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(downloaded.headers["content-type"], "application/zip")
            import io
            from survey_ginf.district_policy import require_archive
            with zipfile.ZipFile(io.BytesIO(downloaded.content)) as district_archive:
                self.assertTrue(require_archive(district_archive)['mandatory'])
            manifest = payload["manifest"][0]
            self.assertEqual(manifest["run_id"], payload["runId"])
            governance = client.post(f"/api/sessions/{session_id}/governance/verify")
            self.assertEqual(governance.status_code, 200)
            self.assertTrue(governance.json()["ok"])
            self.assertGreater(governance.json()["events"], 1)
            self.assertEqual(file_sha256(Path(manifest["fuente_preservada"])), source_hash)
            output = Path(manifest["salida"])
            with pd.ExcelFile(output) as workbook:
                self.assertIn("datos_originales", workbook.sheet_names)
            self.assertIn("orig__respuesta_libre", pd.read_excel(output, sheet_name="datos_estandar").columns)
            district_url = payload["districtDelivery"]["baseUrl"]
            for artifact in ("geopackage", "quality", "dictionary"):
                response = client.get(f"{district_url}/{artifact}")
                self.assertEqual(response.status_code, 200, response.text[:100] if artifact != "geopackage" else "GeoPackage")
            self.assertEqual(client.get(f"{district_url}/unauthorized").status_code, 404)
            gpkg = Path(payload["definitiveOutput"]) / "DATOS_SIG/entrega_revision.gpkg"
            with gpkg.open("ab") as handle:
                handle.write(b"tampered")
            self.assertEqual(client.get(f"{district_url}/geopackage").status_code, 409)

    def test_shapefile_keeps_rows_with_missing_coordinates_as_null_geometry(self):
        with tempfile.TemporaryDirectory() as td:
            data = pd.DataFrame([
                {"id_enc": "a", "cod_com": "1", "cod_bar": "101", "longitud": -75.56, "latitud": 6.24,
                 "coord_x": 4716800.0, "coord_y": 2248200.0, "fecha": "2026/08/26", "hr_inicio": "08:00:00",
                 "hr_fin": "09:00:00", "disposit": "móvil", "cod_manz": "", "observ": "válida"},
                {"id_enc": "b", "cod_com": "1", "cod_bar": "101", "longitud": None, "latitud": None,
                 "coord_x": None, "coord_y": None, "fecha": "2026/08/26", "hr_inicio": "", "hr_fin": "",
                 "disposit": "", "cod_manz": "", "observ": "sin coordenadas"},
            ])
            audit = pd.DataFrame({"estado": ["CONFORME_VERIFICABLE", "REQUIERE_REVISION"], "hallazgos": ["-", "SIN_COORDENADAS"]})
            result = export_point_shapefile(data, audit, td, "capa_prueba")
            self.assertEqual(result.records, 2)
            self.assertEqual(result.geometries, 1)
            self.assertEqual(result.null_geometries, 1)
            with shapefile.Reader(str(result.shp), encoding="utf-8") as reader:
                self.assertEqual(len(reader.records()), 2)
                self.assertEqual(reader.shapes()[0].shapeType, shapefile.POINT)
                self.assertEqual(reader.shapes()[1].shapeType, shapefile.NULL)
            self.assertIn("PROJCS", result.shp.with_suffix(".prj").read_text(encoding="utf-8"))
            with zipfile.ZipFile(result.zip_path) as archive:
                names = set(archive.namelist())
            self.assertTrue({"capa_prueba.shp", "capa_prueba.shx", "capa_prueba.dbf", "capa_prueba.prj", "capa_prueba.cpg"}.issubset(names))

    def test_duplicate_visible_names_never_overwrite_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            left, right = root / "a", root / "b"
            left.mkdir(); right.mkdir()
            sources = []
            for folder, marker in ((left, "fuente-A"), (right, "fuente-B")):
                source = folder / "encuesta.xlsx"
                pd.DataFrame({
                    "GlobalID": [marker], "Comuna": ["Popular"], "Barrio": ["Santo Domingo"],
                    "longitud": [-75.56], "latitud": [6.24], "marca": [marker],
                }).to_excel(source, index=False)
                sources.append(source)
            hashes = {file_sha256(source) for source in sources}
            client = TestClient(create_api(root / "web-data"))
            session_id = client.post("/api/sessions").json()["id"]
            handles = [source.open("rb") for source in sources]
            try:
                response = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[("files", ("encuesta.xlsx", handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")) for handle in handles],
                )
            finally:
                for handle in handles: handle.close()
            self.assertEqual(response.status_code, 200)
            self._approve_all(client, session_id)
            result = client.post(f"/api/sessions/{session_id}/run")
            self.assertEqual(result.status_code, 200, result.text)
            rows = result.json()["manifest"]
            self.assertEqual(len(rows), 2)
            self.assertEqual(len({row["salida"] for row in rows}), 2)
            self.assertEqual({row["source_sha256"] for row in rows}, hashes)
            for row in rows:
                self.assertEqual(file_sha256(Path(row["salida"])), row["output_sha256"])
                self.assertEqual(file_sha256(Path(row["fuente_preservada"])), row["source_sha256"])

    def test_settings_are_editable_and_frontend_has_no_future_modules(self):
        with tempfile.TemporaryDirectory() as td:
            client = TestClient(create_api(Path(td) / "web-data"))
            session_id = client.post("/api/sessions").json()["id"]
            updated = client.patch(f"/api/sessions/{session_id}/settings", json={
                "workers": 1, "resume": False, "require_approved_recipe": True,
            })
            self.assertEqual(updated.status_code, 200)
            settings = client.get(f"/api/sessions/{session_id}/settings").json()
            self.assertEqual(settings["workers"], 1)
            self.assertFalse(settings["resume"])
        source = (Path(__file__).parents[1] / "web" / "src" / "App.jsx").read_text(encoding="utf-8")
        self.assertNotIn("Próximamente", source)
        self.assertNotIn("proximamente", source.casefold())
        self.assertNotIn("function Placeholder", source)
        self.assertIn("const isCompleteDelivery", source)
        self.assertIn("result?.preservation === 'COMPLETA'", source)
        self.assertIn("aria-label={label}", source)
        self.assertIn("role={toast.type === 'error' ? 'alert' : 'status'}", source)
        self.assertIn("async function recoverSession", source)
        self.assertIn("request('/api/sessions/latest')", source)
        self.assertIn("survey-ginf-session-id", source)


if __name__ == "__main__":
    unittest.main()
