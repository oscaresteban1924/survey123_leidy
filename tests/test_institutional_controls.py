from pathlib import Path
import tempfile
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from survey_ginf.web_api import create_api


class InstitutionalControlTests(unittest.TestCase):
    def test_cross_origin_state_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            client = TestClient(create_api(Path(td) / "data"))
            response = client.post("/api/sessions", headers={"Origin": "https://malicioso.example"})
            self.assertEqual(response.status_code, 403)

    def test_upload_batch_is_transactional(self):
        with tempfile.TemporaryDirectory() as td:
            client = TestClient(create_api(Path(td) / "data"))
            session_id = client.post("/api/sessions").json()["id"]
            response = client.post(
                f"/api/sessions/{session_id}/files",
                files=[
                    ("files", ("valido.csv", b"id,valor\n1,ok\n", "text/csv")),
                    ("files", ("invalido.exe", b"no", "application/octet-stream")),
                ],
            )
            self.assertEqual(response.status_code, 400)
            state = client.get(f"/api/sessions/{session_id}").json()
            self.assertEqual(state["files"], [])

    def test_session_is_recovered_after_api_restart(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "data"
            first = TestClient(create_api(root))
            session_id = first.post("/api/sessions").json()["id"]
            uploaded = first.post(
                f"/api/sessions/{session_id}/files",
                files=[("files", ("encuesta.csv", b"id,valor\n1,ok\n", "text/csv"))],
            )
            self.assertEqual(uploaded.status_code, 200, uploaded.text)

            restarted = TestClient(create_api(root))
            recovered = restarted.get("/api/sessions/latest")
            self.assertEqual(recovered.status_code, 200, recovered.text)
            self.assertEqual(recovered.json()["id"], session_id)
            self.assertEqual(recovered.json()["files"][0]["name"], "encuesta.csv")

    def test_semantic_variants_with_same_columns_are_independently_approvable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            numeric = root / "numeric.xlsx"
            textual = root / "textual.xlsx"
            base = {
                "GlobalID": ["g1"], "Comuna": ["Popular"], "Barrio": ["Santo Domingo"],
                "longitud": [-75.56], "latitud": [6.24],
                "CreationDate": ["2026-08-25 10:00:00"],
            }
            pd.DataFrame({**base, "variable_misma": [123]}).to_excel(numeric, index=False)
            pd.DataFrame({**base, "variable_misma": ["texto"]}).to_excel(textual, index=False)
            client = TestClient(create_api(root / "data"))
            session_id = client.post("/api/sessions").json()["id"]
            handles = [numeric.open("rb"), textual.open("rb")]
            try:
                response = client.post(
                    f"/api/sessions/{session_id}/files",
                    files=[("files", (path.name, handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
                           for path, handle in zip((numeric, textual), handles)],
                )
            finally:
                for handle in handles:
                    handle.close()
            self.assertEqual(response.status_code, 200, response.text)
            analysis = client.post(f"/api/sessions/{session_id}/analyze").json()
            self.assertEqual(analysis["total"], 2)
            self.assertEqual(len({item["schemaFingerprint"] for item in analysis["structures"]}), 1)
            for structure in analysis["structures"]:
                values = {field["name"]: field["selected"] for field in structure["fields"]}
                saved = client.put(
                    f"/api/sessions/{session_id}/structures/{structure['fingerprint']}/mapping",
                    json={"values": values, "actor": "auditor", "approval_note": "Variante revisada."},
                )
                self.assertEqual(saved.status_code, 200, saved.text)
            preflight = client.post(f"/api/sessions/{session_id}/preflight")
            self.assertEqual(preflight.status_code, 200, preflight.text)
            self.assertEqual(preflight.json()["ready"], 2)
            self.assertEqual(preflight.json()["blocked"], 0)

    def test_review_decisions_do_not_collide_across_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = create_api(root / "data")
            client = TestClient(app)
            session_id = client.post("/api/sessions").json()["id"]
            state = app.state.session_store.get(session_id)
            queue = state.output_dir / "COLA_REVISION_GINF.xlsx"
            revision = pd.DataFrame([
                {"run_id": "run-1", "output_sha256": "sha-a", "record_id": "MISMO", "archivo_fuente": "a.xlsx", "decision": "PENDIENTE"},
                {"run_id": "run-1", "output_sha256": "sha-b", "record_id": "MISMO", "archivo_fuente": "b.xlsx", "decision": "PENDIENTE"},
            ])
            with pd.ExcelWriter(queue, engine="openpyxl") as writer:
                revision.to_excel(writer, index=False, sheet_name="revision")
                pd.DataFrame({"decision": ["PENDIENTE"]}).to_excel(writer, index=False, sheet_name="instrucciones")
                pd.DataFrame({"archivo_fuente": ["a.xlsx", "b.xlsx"]}).to_excel(writer, index=False, sheet_name="artefactos")
            payload = {"records": [
                {**revision.iloc[0].to_dict(), "decision": "APROBAR_SIN_CAMBIO", "justificacion_revision": "A", "revisor": "uno"},
                {**revision.iloc[1].to_dict(), "decision": "DESCARTAR", "justificacion_revision": "B", "revisor": "dos"},
            ]}
            response = client.put(f"/api/sessions/{session_id}/reviews", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            saved = pd.read_excel(queue, sheet_name="revision")
            self.assertEqual(saved["decision"].tolist(), ["APROBAR_SIN_CAMBIO", "DESCARTAR"])


if __name__ == "__main__":
    unittest.main()
