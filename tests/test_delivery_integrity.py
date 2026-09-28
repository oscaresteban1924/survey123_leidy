from pathlib import Path
from contextlib import closing
import json
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
import shapefile

from survey_ginf.attestation import attest_delivery, attest_run, verify_attestation
from survey_ginf.batch import process_batch
from survey_ginf.detector import detect_mapping, schema_fingerprint, semantic_signature
from survey_ginf.io_utils import file_sha256, read_table
from survey_ginf.recipes import RecipeStore
from survey_ginf.spatial_export import build_final_delivery, export_point_shapefile
from survey_ginf.territory import TerritoryResolver


class DeliveryIntegrityTests(unittest.TestCase):
    def test_dbf_truncation_preserves_utf8_and_reports_each_cut(self):
        with tempfile.TemporaryDirectory() as td:
            data = pd.DataFrame([{
                "id_enc": "a", "cod_com": "1", "cod_bar": "101",
                "longitud": -75.56, "latitud": 6.24,
                "coord_x": 4_716_800.0, "coord_y": 2_248_200.0,
                "fecha": "2026/08/26", "hr_inicio": "08:00:00", "hr_fin": "09:00:00",
                "disposit": "móvil", "cod_manz": "", "observ": "a" * 253 + "😀",
            }])
            audit = pd.DataFrame([{"estado": "OK", "hallazgos": "-"}])
            result = export_point_shapefile(data, audit, td, "utf8_seguro")

            record = shapefile.Reader(str(result.shp), encoding="utf-8").records()[0]
            self.assertLessEqual(len(str(record[12]).encode("utf-8")), 254)
            self.assertEqual(result.truncations, {"observ": 1})
            report = json.loads(result.fields_json.read_text(encoding="utf-8"))
            self.assertEqual(report["total_valores_truncados"], 1)
            self.assertEqual(report["truncamientos_dbf"], {"observ": 1})
            observ = next(item for item in report["fields"] if item["campo_origen"] == "observ")
            self.assertEqual(observ["valores_truncados"], 1)

    def test_delivery_is_portable_contains_sources_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "run"
            root.mkdir()
            archive = root / "fuentes_originales" / "encuesta__hash.xlsx"
            archive.parent.mkdir()
            archive.write_bytes(b"fuente-binaria-exacta")
            workbook = root / "encuesta_GINF.xlsx"
            pd.DataFrame([{"id_enc": "g1", "coord_x": 4_716_800.0, "coord_y": 2_248_200.0}]).to_excel(workbook, sheet_name="datos_estandar", index=False)
            source_sha = file_sha256(archive)
            spatial = export_point_shapefile(pd.DataFrame([{
                "id_enc": "g1", "coord_x": 4_716_800.0, "coord_y": 2_248_200.0,
            }]), None, root, "encuesta_GINF")
            payload = {
                "survey_ginf_version": "7.2.1", "run_id": "run-prueba",
                "catalog_fingerprint": "catalogo", "policy": {"fingerprint": "politica"},
                "rulepack": {"fingerprint": "reglas"},
                "resultados": [{
                    "estado_lote": "PROCESADO", "archivo": "encuesta.xlsx", "registros": 1,
                    "salida": str(workbook), "capa_shp": str(spatial.shp),
                    "capa_shp_zip": str(spatial.zip_path),
                    "geometrias": 1, "sin_geometria": 0,
                    "fuente_preservada": str(archive), "source_sha256": source_sha,
                }],
            }
            (root / "MANIFIESTO_LOTE_GINF.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            delivery, _ = build_final_delivery(root, payload)
            copied_source = delivery / "FUENTES_ORIGINALES" / archive.name
            self.assertEqual(file_sha256(copied_source), source_sha)

            index_payload = json.loads(
                (delivery / "INDICE_ENTREGA_GINF.json").read_text(encoding="utf-8")
            )
            self.assertEqual(index_payload["directorio_definitivo"], ".")
            indexed_paths = [
                index_payload["capas"][0][key]
                for key in ("tabla_xlsx", "fuente_original", "capa_shp", "shapefile_zip")
                if index_payload["capas"][0][key]
            ]
            self.assertEqual(len(indexed_paths), 4)
            for indexed in indexed_paths:
                self.assertFalse(Path(indexed).is_absolute(), indexed)
                self.assertEqual(Path(indexed).as_posix(), indexed)
                self.assertTrue((delivery / indexed).is_file(), indexed)
            csv_index = pd.read_csv(delivery / "INDICE_ENTREGA_GINF.csv").fillna("")
            for key in ("tabla_xlsx", "fuente_original", "capa_shp", "shapefile_zip"):
                csv_path = str(csv_index.iloc[0][key])
                self.assertFalse(Path(csv_path).is_absolute(), csv_path)
                self.assertEqual(Path(csv_path).as_posix(), csv_path)
                self.assertTrue((delivery / csv_path).is_file(), csv_path)

            delivery_att = attest_delivery(delivery, payload, actor="tester")
            self.assertTrue(verify_attestation(delivery_att)["ok"])
            moved = Path(td) / "entrega_movida"
            shutil.copytree(delivery, moved)
            moved_att = moved / "ATTESTATION_GINF.json"
            self.assertTrue(verify_attestation(moved_att)["ok"])
            for indexed in indexed_paths:
                self.assertTrue((moved / indexed).is_file(), indexed)

            unexpected = moved / "archivo_inesperado.exe"
            unexpected.write_bytes(b"no manifestado")
            unexpected_result = verify_attestation(moved_att)
            self.assertFalse(unexpected_result["ok"])
            self.assertTrue(any(x.startswith("ARCHIVO_NO_MANIFESTADO:") for x in unexpected_result["failures"]))
            unexpected.unlink()
            (moved / "FUENTES_ORIGINALES" / archive.name).unlink()
            self.assertFalse(verify_attestation(moved_att)["ok"])

            run_att = attest_run(root, actor="tester")
            self.assertTrue(verify_attestation(run_att)["ok"])
            archive.unlink()
            self.assertFalse(verify_attestation(run_att)["ok"])

    def test_run_is_marked_failed_when_delivery_attestation_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "encuesta.xlsx"
            pd.DataFrame({
                "GlobalID": ["g1"], "Comuna": ["Popular"], "Barrio": ["Santo Domingo"],
                "longitud": [-75.56], "latitud": [6.24],
            }).to_excel(source, index=False)
            territory = TerritoryResolver()
            frame = read_table(source)
            detection = detect_mapping(frame)
            recipes = RecipeStore(root / "recetas")
            recipes.save(
                schema_fingerprint(frame.columns), detection.recipe, approved=True,
                semantic_signature=semantic_signature(frame),
                catalog_fingerprint=territory.catalog_fingerprint,
            )
            output = root / "salida"
            with patch("survey_ginf.batch.attest_delivery", side_effect=IOError("sello fallido")):
                with self.assertRaisesRegex(IOError, "sello fallido"):
                    process_batch([source], output, territory, recipes=recipes, workers=1)

            ledger = output / ".survey_ginf" / "control_v7.sqlite"
            with closing(sqlite3.connect(ledger)) as connection:
                statuses = [row[0] for row in connection.execute("SELECT status FROM runs")]
            self.assertEqual(statuses, ["FINALIZATION_FAILED"])
            self.assertFalse((output / "ATTESTATION_GINF.json").exists())
            self.assertFalse((output / "ENTREGA_FINAL_GINF" / "ATTESTATION_GINF.json").exists())


if __name__ == "__main__":
    unittest.main()
