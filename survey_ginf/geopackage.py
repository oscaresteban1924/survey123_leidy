"""Portable Point GeoPackage writer; no ArcPy/GDAL runtime dependency.

Core tables and binary geometries follow OGC GeoPackage 1.4. Attribute
identifiers are mapped, never interpolated from user input into SQL.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import math
from pathlib import Path
import re
import sqlite3
import struct
import unicodedata

import pandas as pd
from pyproj import CRS


def field_names(columns) -> list[str]:
    used = {"fid", "geom"}
    names = []
    for column in columns:
        base = unicodedata.normalize("NFKD", str(column)).encode("ascii", "ignore").decode().lower()
        base = re.sub(r"[^a-z0-9_]", "_", base).strip("_") or "campo"
        if not base[0].isalpha():
            base = "c_" + base
        name = base[:10]
        counter = 1
        while name in used:
            suffix = f"_{counter}"
            name = base[:10 - len(suffix)] + suffix
            counter += 1
        used.add(name)
        names.append(name)
    return names


def finite(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _scalar(value):
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    return str(value)


def write_geopackage(path: Path, datasets: list[tuple[str, pd.DataFrame]]) -> list[dict]:
    """Preserve all normalized attributes as TEXT, including leading zeros.

    Only X/Y columns use REAL affinity. The dictionary makes this storage
    decision explicit; no semantic types or coded domains are guessed.
    Caller owns staging and replacement of the complete delivery.
    """
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    reports = []
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA application_id=1196444487")
        db.execute("PRAGMA user_version=10400")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE gpkg_spatial_ref_sys (
          srs_name TEXT NOT NULL, srs_id INTEGER NOT NULL PRIMARY KEY,
          organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
          definition TEXT NOT NULL, description TEXT);
        CREATE TABLE gpkg_contents (
          table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL,
          identifier TEXT UNIQUE, description TEXT DEFAULT '',
          last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
          min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER,
          FOREIGN KEY(srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id));
        CREATE TABLE gpkg_geometry_columns (
          table_name TEXT NOT NULL, column_name TEXT NOT NULL,
          geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL,
          z TINYINT NOT NULL, m TINYINT NOT NULL,
          PRIMARY KEY(table_name,column_name), UNIQUE(table_name),
          FOREIGN KEY(table_name) REFERENCES gpkg_contents(table_name),
          FOREIGN KEY(srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id));
        """)
        for code, name in ((-1, "Undefined Cartesian"), (0, "Undefined Geographic")):
            db.execute("INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)",
                       (name, code, "NONE", code, "undefined", "undefined"))
        for code in (4326, 9377):
            crs = CRS.from_epsg(code)
            db.execute("INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)",
                       (crs.name, code, "EPSG", code, crs.to_wkt(version="WKT1_GDAL"), crs.name))
        for index, (source, frame) in enumerate(datasets, 1):
            table = f"encuesta_{index}"
            names = field_names(frame.columns)
            kinds = ["REAL" if str(c) in {"coord_x", "coord_y"} else "TEXT" for c in frame.columns]
            declaration = "".join(f', "{name}" {kind}' for name, kind in zip(names, kinds))
            db.execute(f'CREATE TABLE "{table}" (fid INTEGER PRIMARY KEY AUTOINCREMENT, geom POINT{declaration})')
            dictionary = [{"capa": table, "campo_origen": str(c), "campo_gpkg": n,
                           "tipo_almacenamiento": t, "nulos": int(frame[c].isna().sum()),
                           "definicion": "Pendiente de validación del responsable temático",
                           "dominio": "No inferido; requiere catálogo aprobado"}
                          for c, n, t in zip(frame.columns, names, kinds)]
            xs, ys = [], []
            placeholders = ",".join("?" for _ in range(len(names) + 1))
            for row in frame.itertuples(index=False, name=None):
                values = dict(zip(frame.columns, row))
                x, y = finite(values.get("coord_x")), finite(values.get("coord_y"))
                geometry = None
                if x is not None and y is not None:
                    # Standard little-endian GeoPackage header, no envelope; WKB Point.
                    geometry = b"GP\x00\x01" + struct.pack("<iBIdd", 9377, 1, 1, x, y)
                    xs.append(x); ys.append(y)
                attributes = [finite(v) if t == "REAL" else _scalar(v) for v, t in zip(row, kinds)]
                db.execute(f'INSERT INTO "{table}" VALUES (NULL,{placeholders})', [geometry, *attributes])
            extent = (min(xs), min(ys), max(xs), max(ys)) if xs else (None,) * 4
            db.execute("INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (table, "features", table, str(source), datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"), *extent, 9377))
            db.execute("INSERT INTO gpkg_geometry_columns VALUES (?,?,?,?,?,?)", (table, "geom", "POINT", 9377, 0, 0))
            reports.append({"capa": table, "fuente": str(source), "registros": len(frame),
                            "geometrias": len(xs), "sin_geometria": len(frame) - len(xs),
                            "extension_xy": list(extent), "campos": dictionary})
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("El GeoPackage no supera los controles de integridad SQLite")
    return reports
