import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pandas as pd
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication
    from survey_ginf.detector import detect_mapping
    from survey_ginf.gui import MainWindow, SourceSelector
    GUI_AVAILABLE = True
except ImportError:
    GUI_AVAILABLE = False


@unittest.skipUnless(GUI_AVAILABLE, "PySide6 no está instalado")
class GuiMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_source_selector_never_invents_a_column(self):
        selector = SourceSelector(allow_multiple=True)
        selector.set_options(["Comuna", "Barrio", "Barrio alterno"])
        selector.set_value(["Barrio", "Barrio alterno", "INEXISTENTE"])
        self.assertEqual(selector.value(), ["Barrio", "Barrio alterno"])

    def test_manual_selection_updates_recipe_and_examples(self):
        window = MainWindow()
        frame = pd.DataFrame({"identificador": ["A-1", "A-2"], "comuna_real": ["4", "4"]})
        detection = detect_mapping(frame)
        window.current_df = frame
        window.current_detection = detection
        window.current_fingerprint = "gui-test"
        window._fill_mapping(detection.recipe, detection.confidence, detection.notes)

        selector = window.mapping_selectors[0]
        selector.combo.setCurrentIndex(selector.combo.findData("identificador"))
        recipe = window._recipe_from_table()

        self.assertEqual(recipe.id_source, "identificador")
        self.assertIn("A-1", window.mapping_example_values[0])
        self.assertIn("manualmente", window.mapping_status_values[0].lower())
        window.close()

    def test_wizard_gates_each_step(self):
        window = MainWindow()
        self.assertEqual(window.history_stack.count(), 4)
        self.assertFalse(window.history_next_btn.isEnabled())
        window.files = ["/tmp/encuesta.csv"]
        window.out_path.edit.setText("/tmp/salida_ginf")
        window._update_action_states()
        self.assertTrue(window.history_next_btn.isEnabled())
        window._set_history_step(1)
        self.assertFalse(window.history_next_btn.isEnabled())
        window.close()

    def test_inventory_is_presented_by_unique_structure(self):
        window = MainWindow()
        window.files = ["/tmp/a.csv", "/tmp/b.csv", "/tmp/c.csv"]
        inventory = pd.DataFrame([
            {"archivo": "a.csv", "fingerprint": "fp1", "receta": "APPROVED"},
            {"archivo": "b.csv", "fingerprint": "fp1", "receta": "APPROVED"},
            {"archivo": "c.csv", "fingerprint": "fp2", "receta": "SIN_RECETA"},
        ])
        window._populate_structure_combo(inventory)
        self.assertEqual(window.history_file_combo.count(), 2)
        self.assertIn("2 archivos", window.history_file_combo.itemText(0))
        self.assertTrue(any("pendiente" in window.history_file_combo.itemText(i) for i in range(2)))
        window.close()

    def test_wizard_chains_inventory_and_detection(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "encuesta.csv"
            pd.DataFrame({
                "ID Encuesta": ["A1", "A2"], "Comuna": ["4", "4"],
                "Barrio": ["La Piñuela", "La Piñuela"],
                "Longitud": [-75.56, -75.57], "Latitud": [6.25, 6.26],
            }).to_csv(source, index=False)
            window = MainWindow()
            window._accept_files([str(source)])
            window._history_next()
            loop = QEventLoop()
            attempts = {"count": 0}

            def poll():
                attempts["count"] += 1
                if (not window._busy and window.current_df is not None) or attempts["count"] > 200:
                    loop.quit()
                else:
                    QTimer.singleShot(25, poll)

            QTimer.singleShot(25, poll)
            loop.exec()
            self.assertIsNotNone(window.current_df)
            self.assertEqual(window.history_stack.currentIndex(), 1)
            self.assertEqual(window.mapping_selectors[0].value(), ["ID Encuesta"])
            window.close()


if __name__ == "__main__":
    unittest.main()
