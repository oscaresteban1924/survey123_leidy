from contextlib import closing
import json
import sqlite3
import struct
import xml.etree.ElementTree as ET

import pandas as pd
import pytest

from survey_ginf.district_delivery import build_district_delivery
from survey_ginf.geopackage import field_names, write_geopackage


def test_geopackage_preserves_long_text_leading_zeros_null_geometry_and_safe_names(tmp_path):
    frame = pd.DataFrame({"id_enc": ["001", "002"], "coord_x": [4715731.871, float("inf")],
                          "coord_y": [2249307.747, 2], 'x"); DROP TABLE abc;--': ["😀" * 400, "=1+1"],
                          "geom": ["retained", "retained"], "FID": ["03", "04"]})
    path = tmp_path / "data.gpkg"
    report = write_geopackage(path, [("../untrusted.xlsx", frame)])[0]
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA application_id").fetchone()[0] == 0x47504B47
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        rows = db.execute("SELECT * FROM encuesta_1 ORDER BY fid").fetchall()
        assert rows[0][2] == "001"
        assert rows[0][5] == "😀" * 400
        assert rows[1][1] is None
        assert rows[1][5] == "=1+1"
        geometry = rows[0][1]
        assert geometry[:4] == b"GP\x00\x01"
        assert struct.unpack("<iBIdd", geometry[4:]) == (9377, 1, 1, 4715731.871, 2249307.747)
    assert report["sin_geometria"] == 1
    names = field_names(["á", "a", "A", "geom", "fid", "123", "very_long_column_1", "very_long_column_2"])
    assert len(set(names)) == len(names)
    assert all(len(n) <= 10 and n.isascii() for n in names)


def test_district_reports_observed_failures_without_approving_and_escapes_html(tmp_path):
    frame = pd.DataFrame({"id_enc": ["a", "a", ""], "coord_x": [1, 2, None],
                          "coord_y": [3, 4, None], "observ": ["=1+1", "a" * 500, "<script>alert(1)</script>"]})
    frame.to_excel(tmp_path / "data.xlsx", sheet_name="datos_estandar", index=False)
    layers = [{"tabla_xlsx": "data.xlsx", "archivo_fuente": "<script>bad</script>", "registros": 3}]
    result = build_district_delivery(tmp_path, layers, "run-test")
    quality = json.loads((tmp_path / result["informe"]).read_text(encoding="utf-8"))
    assert quality["aprobacion_automatica"] is False
    report = quality["capas"][0]
    assert report["id_ausente"] == 1
    assert report["filas_con_id_duplicado"] == 2
    assert report["sin_geometria"] == 1
    assert report["estado_automatico"] == "REQUIERE_CORRECCION"
    html = (tmp_path / result["guia"]).read_text(encoding="utf-8")
    assert "<script>" not in html
    root = ET.parse(tmp_path / "EXPEDIENTE_DISTRITAL/METADATOS_BORRADOR/encuesta_1.xml").getroot()
    assert root.findall(".//*[@{http://www.isotc211.org/2005/gco}nilReason='missing']")
    assert root.find(".//{http://www.isotc211.org/2005/gmd}title/{http://www.isotc211.org/2005/gco}CharacterString").text == "<script>bad</script>"


def test_district_rejects_mismatching_counts(tmp_path):
    pd.DataFrame({"id_enc": ["a"]}).to_excel(tmp_path / "data.xlsx", sheet_name="datos_estandar", index=False)
    with pytest.raises(ValueError, match="registros"):
        build_district_delivery(tmp_path, [{"tabla_xlsx": "data.xlsx", "archivo_fuente": "a", "registros": 2}], "r")


def test_empty_geopackage_layer_retains_declared_crs(tmp_path):
    path = tmp_path / "empty.gpkg"
    write_geopackage(path, [("empty", pd.DataFrame(columns=["id_enc", "coord_x", "coord_y"]))])
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT srs_id,min_x,max_x FROM gpkg_contents").fetchone() == (9377, None, None)
        assert db.execute("SELECT count(*) FROM encuesta_1").fetchone()[0] == 0
