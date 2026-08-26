from __future__ import annotations

from pathlib import Path
from io import BytesIO
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from fastapi.testclient import TestClient
from pyproj import CRS, Transformer
import shapefile

from survey_ginf.detector import detect_mapping, semantic_signature
from survey_ginf.io_utils import file_sha256, read_table
from survey_ginf.shapefile_input import inspect_shapefile_archive
from survey_ginf.web_api import create_api


def make_shapefile_zip(
    root: Path,
    *,
    epsg: int = 4326,
    geometry_epsg: int | None = None,
    shape_type: int = shapefile.POINT,
    include_prj: bool = True,
    name: str = "encuestas",
    feature_count: int = 1,
    null_geometry: bool = False,
) -> Path:
    components = root / f"{name}_componentes"
    components.mkdir()
    base = components / name
    writer = shapefile.Writer(str(base), shapeType=shape_type, encoding="utf-8")
    writer.field("GlobalID", "C", size=40)
    writer.field("comuna", "C", size=40)
    writer.field("barrio", "C", size=80)
    writer.field("observ", "C", size=80)
    coordinate_epsg = geometry_epsg or epsg
    if coordinate_epsg == 4326:
        x, y = -75.5812, 6.2442
    else:
        x, y = Transformer.from_crs("EPSG:4326", f"EPSG:{coordinate_epsg}", always_xy=True).transform(-75.5812, 6.2442)
    for index in range(feature_count):
        px, py = x + index * 0.00001, y + index * 0.00001
        if null_geometry:
            writer.null()
        elif shape_type == shapefile.POLYGON:
            writer.poly([[[px, py], [px + 1, py], [px + 1, py + 1], [px, py],]])
        elif shape_type == shapefile.POINTZ:
            writer.pointz(px, py, 1500)
        else:
            writer.point(px, py)
        writer.record(f"gid-{index + 1}", "La Candelaria", "Boston", "Medellín")
    writer.close()
    if include_prj:
        base.with_suffix(".prj").write_text(CRS.from_epsg(epsg).to_wkt(version="WKT1_ESRI"), encoding="utf-8")
    base.with_suffix(".cpg").write_text("UTF-8", encoding="ascii")
    archive = root / f"{name}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for component in sorted(components.iterdir()):
            target.write(component, component.name)
    return archive


class ShapefileInputTests(unittest.TestCase):
    def test_reads_wgs84_point_geometry_as_authoritative_coordinates(self):
        with tempfile.TemporaryDirectory() as td:
            archive = make_shapefile_zip(Path(td))
            info = inspect_shapefile_archive(archive)
            frame = read_table(archive)
            detection = detect_mapping(frame)

            self.assertEqual(info.geometry_type, "Punto")
            self.assertEqual(info.source_crs, "EPSG:4326")
            self.assertEqual(info.feature_count, 1)
            self.assertEqual(frame.attrs["source_format"], "SHP_ZIP")
            self.assertEqual(detection.recipe.lon_source, frame.attrs["geometry_x_column"])
            self.assertEqual(detection.recipe.lat_source, frame.attrs["geometry_y_column"])
            self.assertAlmostEqual(float(frame.iloc[0][detection.recipe.lon_source]), -75.5812, places=5)
            self.assertIn("Medellín", frame["observ"].tolist())

    def test_reads_projected_geometry_and_pins_prj_crs(self):
        with tempfile.TemporaryDirectory() as td:
            archive = make_shapefile_zip(Path(td), epsg=9377)
            frame = read_table(archive)
            detection = detect_mapping(frame)

            self.assertEqual(frame.attrs["source_crs"], "EPSG:9377")
            self.assertEqual(detection.recipe.input_crs, "EPSG:9377")
            self.assertEqual(detection.recipe.x_source, frame.attrs["geometry_x_column"])
            self.assertEqual(detection.recipe.y_source, frame.attrs["geometry_y_column"])
            self.assertNotIn("CRS_PROYECTADO_AMBIGUO", detection.blockers)

    def test_pointz_warning_and_null_geometry_are_explicit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pointz = make_shapefile_zip(root, shape_type=shapefile.POINTZ, name="punto_z")
            pointz_info = inspect_shapefile_archive(pointz)
            self.assertEqual(pointz_info.geometry_type, "Punto Z")
            self.assertTrue(any("M/Z" in warning for warning in pointz_info.warnings))

            null_layer = make_shapefile_zip(root, name="sin_geometria", null_geometry=True)
            null_info = inspect_shapefile_archive(null_layer)
            null_frame = read_table(null_layer)
            self.assertEqual(null_info.null_geometries, 1)
            self.assertEqual(int(null_frame.attrs["null_geometries"]), 1)
            self.assertTrue(null_frame[null_frame.attrs["geometry_x_column"]].isna().all())

    def test_semantic_signature_changes_when_prj_changes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wgs = make_shapefile_zip(root, epsg=4326, name="wgs")
            projected = make_shapefile_zip(root, epsg=9377, name="projected")
            self.assertNotEqual(semantic_signature(read_table(wgs)), semantic_signature(read_table(projected)))

    def test_rejects_missing_prj_traversal_and_polygon(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            missing = make_shapefile_zip(root, include_prj=False, name="sin_prj")
            with self.assertRaisesRegex(ValueError, "faltan .prj"):
                inspect_shapefile_archive(missing)

            polygon = make_shapefile_zip(root, shape_type=shapefile.POLYGON, name="poligono")
            with self.assertRaisesRegex(ValueError, "no admitida"):
                inspect_shapefile_archive(polygon)

            valid = make_shapefile_zip(root, name="traversal_base")
            unsafe = root / "traversal.zip"
            with zipfile.ZipFile(valid) as source, zipfile.ZipFile(unsafe, "w") as target:
                for member in source.infolist():
                    target.writestr(member, source.read(member))
                target.writestr("../escape.txt", "x")
            with self.assertRaisesRegex(ValueError, "ruta insegura"):
                inspect_shapefile_archive(unsafe)

    def test_rejects_crs_coordinate_incoherence_and_unallowlisted_members(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            incoherent = make_shapefile_zip(root, epsg=9377, geometry_epsg=4326, name="crs_falso")
            with self.assertRaisesRegex(ValueError, "SHP_CRS_COORDINATES_INCOHERENT"):
                inspect_shapefile_archive(incoherent)

            valid = make_shapefile_zip(root, name="contenido_activo_base")
            active = root / "contenido_activo.zip"
            with zipfile.ZipFile(valid) as source, zipfile.ZipFile(active, "w") as target:
                for member in source.infolist():
                    target.writestr(member, source.read(member))
                target.writestr("autorun.exe", b"MZ")
            with self.assertRaisesRegex(ValueError, "archivo no permitido: autorun.exe"):
                inspect_shapefile_archive(active)

    def test_rejects_shape_record_mismatch_unsafe_codec_and_excessive_cells(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            one = make_shapefile_zip(root, name="una", feature_count=1)
            two = make_shapefile_zip(root, name="dos", feature_count=2)
            mismatch = root / "mismatch.zip"
            with zipfile.ZipFile(one) as one_zip, zipfile.ZipFile(two) as two_zip, zipfile.ZipFile(mismatch, "w") as target:
                one_by_suffix = {Path(name).suffix.lower(): name for name in one_zip.namelist()}
                two_by_suffix = {Path(name).suffix.lower(): name for name in two_zip.namelist()}
                for suffix in (".shp", ".shx"):
                    target.writestr(f"mismatch{suffix}", two_zip.read(two_by_suffix[suffix]))
                for suffix in (".dbf", ".prj", ".cpg"):
                    target.writestr(f"mismatch{suffix}", one_zip.read(one_by_suffix[suffix]))
            with self.assertRaisesRegex(ValueError, r"geometrías \(2\).*registros DBF \(1\)"):
                inspect_shapefile_archive(mismatch)

            unsafe_codec = root / "codec.zip"
            with zipfile.ZipFile(one) as source, zipfile.ZipFile(unsafe_codec, "w") as target:
                for member in source.infolist():
                    payload = b"hex_codec" if Path(member.filename).suffix.lower() == ".cpg" else source.read(member)
                    target.writestr(member, payload)
            with self.assertRaisesRegex(ValueError, "codificación de texto no admitida"):
                inspect_shapefile_archive(unsafe_codec)

            with patch("survey_ginf.shapefile_input.MAX_CELLS", 1):
                with self.assertRaisesRegex(ValueError, "límite seguro de 1 celdas"):
                    inspect_shapefile_archive(one)

    def test_web_flow_preserves_zip_and_exports_final_shapefile(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = make_shapefile_zip(root)
            source_hash = file_sha256(archive)
            client = TestClient(create_api(root / "web_data"))
            session_id = client.post("/api/sessions").json()["id"]
            with archive.open("rb") as handle:
                upload = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[("files", (archive.name, handle, "application/zip"))],
                )
            self.assertEqual(upload.status_code, 200, upload.text)
            uploaded = upload.json()["files"][0]
            self.assertEqual(uploaded["kind"], "shapefile")
            self.assertEqual(uploaded["sha256"], source_hash)

            analyzed = client.post(f"/api/sessions/{session_id}/analyze")
            self.assertEqual(analyzed.status_code, 200, analyzed.text)
            structure = analyzed.json()["structures"][0]
            values = {field["name"]: field["selected"] for field in structure["fields"]}
            saved = client.put(
                f"/api/sessions/{session_id}/structures/{structure['fingerprint']}/mapping",
                json={
                    "values": values,
                    "input_crs": structure["inputCrs"],
                    "coordinate_authority": structure["coordinateAuthority"],
                },
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            preflight = client.post(f"/api/sessions/{session_id}/preflight")
            self.assertEqual(preflight.status_code, 200, preflight.text)
            self.assertTrue(preflight.json()["ok"], preflight.text)
            result = client.post(f"/api/sessions/{session_id}/run")
            self.assertEqual(result.status_code, 200, result.text)
            payload = result.json()
            self.assertTrue(payload["ok"], payload)
            self.assertEqual(payload["preservation"], "COMPLETA")
            self.assertEqual(len(payload["layers"]), 1)
            delivery = Path(payload["definitiveOutput"])
            originals = list((delivery / "FUENTES_ORIGINALES").glob("*.zip"))
            self.assertEqual(len(originals), 1)
            self.assertEqual(file_sha256(originals[0]), source_hash)
            final_zip = Path(payload["layers"][0]["zip"])
            self.assertTrue(final_zip.is_file())
            with zipfile.ZipFile(final_zip) as final_archive:
                self.assertIsNone(final_archive.testzip())
                member_names = {Path(name).suffix.lower() for name in final_archive.namelist()}
                self.assertTrue({".shp", ".shx", ".dbf", ".prj", ".cpg"}.issubset(member_names))
                by_suffix = {Path(name).suffix.lower(): name for name in final_archive.namelist()}
                final_reader = shapefile.Reader(
                    shp=BytesIO(final_archive.read(by_suffix[".shp"])),
                    shx=BytesIO(final_archive.read(by_suffix[".shx"])),
                    dbf=BytesIO(final_archive.read(by_suffix[".dbf"])),
                    encoding="utf-8",
                )
                try:
                    final_point = final_reader.shape(0).points[0]
                    expected = Transformer.from_crs("EPSG:4326", "EPSG:9377", always_xy=True).transform(-75.5812, 6.2442)
                    self.assertAlmostEqual(final_point[0], expected[0], places=3)
                    self.assertAlmostEqual(final_point[1], expected[1], places=3)
                    self.assertEqual(final_reader.numRecords, 1)
                finally:
                    final_reader.close()
                self.assertEqual(CRS.from_wkt(final_archive.read(by_suffix[".prj"]).decode("utf-8")).to_epsg(), 9377)

    def test_invalid_shp_keeps_multi_upload_transaction_empty(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            invalid = make_shapefile_zip(root, include_prj=False)
            csv_path = root / "tabla.csv"
            csv_path.write_text("id,valor\n1,ok\n", encoding="utf-8")
            client = TestClient(create_api(root / "web_data"))
            session_id = client.post("/api/sessions").json()["id"]
            with csv_path.open("rb") as csv_handle, invalid.open("rb") as zip_handle:
                response = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[
                        ("files", (csv_path.name, csv_handle, "text/csv")),
                        ("files", (invalid.name, zip_handle, "application/zip")),
                    ],
                )
            self.assertEqual(response.status_code, 400, response.text)
            recovered = client.get(f"/api/sessions/{session_id}").json()
            self.assertEqual(recovered["files"], [])

    def test_recovered_tampered_shp_is_marked_invalid_and_cannot_be_analyzed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = make_shapefile_zip(root)
            data_root = root / "web_data"
            app = create_api(data_root)
            client = TestClient(app)
            session_id = client.post("/api/sessions").json()["id"]
            with archive.open("rb") as handle:
                response = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[("files", (archive.name, handle, "application/zip"))],
                )
            self.assertEqual(response.status_code, 200, response.text)
            stored = next(iter(app.state.session_store.get(session_id).files.values()))
            stored.write_bytes(b"ZIP ALTERADO")

            recovered_client = TestClient(create_api(data_root))
            recovered = recovered_client.get(f"/api/sessions/{session_id}")
            self.assertEqual(recovered.status_code, 200, recovered.text)
            self.assertEqual(recovered.json()["files"][0]["validation_status"], "ERROR")
            analyze = recovered_client.post(f"/api/sessions/{session_id}/analyze")
            self.assertEqual(analyze.status_code, 400, analyze.text)
            self.assertIn("archivos inválidos", analyze.text)


if __name__ == "__main__":
    unittest.main()
