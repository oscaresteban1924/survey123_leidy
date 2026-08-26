from pathlib import Path
import tempfile
import unittest

from survey_ginf.territory import TerritoryResolver
from survey_ginf.cli import build_parser
from survey_ginf.workspace import SurveyProject


class V72CatalogAndUiTests(unittest.TestCase):
    def test_builtin_catalog_is_valid_and_expected_size(self):
        t = TerritoryResolver()
        v = t.catalog_validation()
        self.assertTrue(v["ok"], v["issues"])
        self.assertEqual(v["comunas"], 21)
        self.assertEqual(v["barrios"], 332)
        self.assertEqual(t.resolve_barrio("La Piñuela", "4").code, "412")
        self.assertEqual(t.resolve_barrio("Área de Expansión San Antonio d", "80").code, "AE7")
        self.assertEqual(t.resolve_barrio("Cabecera Urbana Corregimiento S", "60").code, "AUC1")

    def test_catalog_args_are_optional(self):
        parser = build_parser()
        args = parser.parse_args(["inventory", "--out", "salida", "encuesta.xlsx"])
        self.assertIsNone(args.comunas)
        self.assertIsNone(args.barrios)

    def test_project_can_initialize_with_embedded_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            p = SurveyProject.init(td)
            self.assertTrue(p.validate().ok)
            self.assertIn("embedded", p.config["catalogs"])
            self.assertEqual(p.config["catalogs"]["embedded"]["mode"], "EMBEDDED")

    def test_gui_no_longer_requests_catalog_files(self):
        gui = Path(__file__).resolve().parents[1] / "survey_ginf" / "gui.py"
        text = gui.read_text(encoding="utf-8")
        self.assertNotIn("self.comuna_path", text)
        self.assertNotIn("self.barrios_path", text)
        self.assertIn("TerritoryResolver()", text)
        self.assertIn("Catálogo territorial integrado", text)
        self.assertIn("QStackedWidget", text)
        self.assertIn("DropZone", text)

    def test_gui_has_non_blocking_guided_workflow(self):
        gui = Path(__file__).resolve().parents[1] / "survey_ginf" / "gui.py"
        text = gui.read_text(encoding="utf-8")
        self.assertIn("class TaskWorker", text)
        self.assertIn("QThread", text)
        self.assertIn("_start_task", text)
        self.assertIn("class StepLabel", text)
        self.assertIn("QListWidget", text)
        self.assertIn("_update_action_states", text)
        self.assertIn("_selected_source_file", text)
        self.assertIn("itemDoubleClicked", text)
        self.assertIn("class SourceSelector", text)
        self.assertIn("_mapping_examples", text)
        self.assertIn("_validate_mapping_ui", text)
        self.assertIn("Guardar correspondencias", text)
        self.assertIn("Operación en curso", text)


if __name__ == "__main__":
    unittest.main()
