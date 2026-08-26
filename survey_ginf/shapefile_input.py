from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
import codecs
import hashlib
import stat
import struct
import tempfile
import zipfile

import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import shapefile


MAX_ARCHIVE_MEMBERS = 32
MAX_EXPANDED_BYTES = 768 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_FEATURES = 500_000
MAX_FIELDS = 256
MAX_CELLS = 5_000_000
REQUIRED_COMPONENTS = (".shp", ".shx", ".dbf", ".prj")
OPTIONAL_COMPONENTS = (".cpg",)
ALLOWED_COMPONENTS = REQUIRED_COMPONENTS + OPTIONAL_COMPONENTS
MEDELLIN_VALIDATION_BBOX = (-76.5, 5.5, -74.5, 7.0)
MEMBER_LIMITS = {
    ".shp": 512 * 1024 * 1024,
    ".shx": 64 * 1024 * 1024,
    ".dbf": 256 * 1024 * 1024,
    ".prj": 1024 * 1024,
    ".cpg": 4096,
}
POINT_SHAPE_TYPES = {
    shapefile.POINT: "Punto",
    shapefile.POINTM: "Punto M",
    shapefile.POINTZ: "Punto Z",
}


@dataclass(frozen=True)
class ShapefilePackageInfo:
    kind: str
    validation_status: str
    layer_name: str
    geometry_type: str
    source_crs: str
    target_crs: str
    feature_count: int
    null_geometries: int
    components: tuple[str, ...]
    component_sha256: dict[str, str]
    expanded_bytes: int
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class _ScannedPackage:
    layer_name: str
    members: dict[str, str]
    expanded_bytes: int


def _safe_member_name(raw_name: str) -> PurePosixPath:
    if "\x00" in raw_name or "\\" in raw_name:
        raise ValueError("El ZIP contiene una ruta no permitida.")
    member = PurePosixPath(raw_name)
    if (
        member.is_absolute() or len(raw_name) > 240 or len(member.parts) > 3
        or not member.parts or any(part in {"", ".", ".."} for part in member.parts)
        or (member.parts and ":" in member.parts[0])
    ):
        raise ValueError("El ZIP contiene una ruta insegura o demasiado profunda.")
    return member


def _canonical_crs(prj_path: Path) -> tuple[CRS, str]:
    raw = prj_path.read_bytes()
    try:
        text = raw.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        text = raw.decode("latin-1").strip()
    if not text:
        raise ValueError("El componente .prj está vacío; no se puede demostrar el CRS de la capa.")
    try:
        crs = CRS.from_wkt(text)
    except Exception as exc:
        raise ValueError("El componente .prj no contiene un sistema de coordenadas reconocible.") from exc
    epsg = crs.to_epsg()
    return crs, f"EPSG:{epsg}" if epsg else crs.to_string()


def _encoding_from_cpg(cpg_path: Path | None) -> str | None:
    if cpg_path is None or not cpg_path.is_file():
        return None
    label = cpg_path.read_text(encoding="ascii", errors="ignore").strip().strip('"').casefold()
    aliases = {
        "utf8": "utf-8", "utf-8": "utf-8", "65001": "utf-8",
        "1252": "cp1252", "windows-1252": "cp1252", "ansi 1252": "cp1252",
        "latin1": "latin-1", "latin-1": "latin-1", "iso-8859-1": "latin-1",
        "iso8859-1": "latin-1", "cp850": "cp850", "850": "cp850",
        "cp437": "cp437", "437": "cp437",
    }
    candidate = aliases.get(label, label)
    allowed = {"utf-8", "cp1252", "latin-1", "cp850", "cp437"}
    if candidate not in allowed:
        raise ValueError(f"El componente .cpg declara una codificación de texto no admitida: {label or 'vacía'}.")
    try:
        codecs.lookup(candidate)
    except LookupError as exc:
        raise ValueError(f"El componente .cpg declara una codificación no reconocida: {label or 'vacía'}.") from exc
    return candidate


def _scan_archive(path: Path) -> _ScannedPackage:
    try:
        with zipfile.ZipFile(path) as archive:
            members = [item for item in archive.infolist() if not item.is_dir()]
            if not members:
                raise ValueError("El ZIP está vacío.")
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise ValueError(f"El ZIP supera el límite seguro de {MAX_ARCHIVE_MEMBERS} componentes.")

            names_seen: set[str] = set()
            expanded = 0
            compressed = 0
            grouped: dict[str, dict[str, str]] = {}
            display_names: dict[str, str] = {}
            for item in members:
                member = _safe_member_name(item.filename)
                name_key = member.as_posix().casefold()
                if name_key in names_seen:
                    raise ValueError(f"El ZIP repite o colisiona el nombre {item.filename}.")
                names_seen.add(name_key)
                mode = item.external_attr >> 16
                if mode and stat.S_ISLNK(mode):
                    raise ValueError("El ZIP contiene enlaces simbólicos, que no están permitidos.")
                if item.flag_bits & 0x1:
                    raise ValueError("El ZIP contiene componentes cifrados, que no están permitidos.")
                if item.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise ValueError("El ZIP usa un método de compresión no admitido.")
                suffix = member.suffix.casefold()
                if suffix not in ALLOWED_COMPONENTS:
                    raise ValueError(
                        f"El ZIP contiene un archivo no permitido: {item.filename}. "
                        "Incluye únicamente .shp, .shx, .dbf, .prj y .cpg."
                    )
                expanded += item.file_size
                compressed += item.compress_size
                if item.file_size / max(1, item.compress_size) > MAX_COMPRESSION_RATIO:
                    raise ValueError(f"El componente {item.filename} tiene una relación de compresión sospechosa.")

                if item.file_size > MEMBER_LIMITS[suffix]:
                    raise ValueError(f"El componente {suffix} supera su límite seguro.")
                stem_path = member.with_suffix("")
                key = stem_path.as_posix().casefold()
                grouped.setdefault(key, {})
                if suffix in grouped[key]:
                    raise ValueError(f"El ZIP repite el componente {suffix} de la capa {stem_path.name}.")
                grouped[key][suffix] = item.filename
                display_names[key] = stem_path.name

            if expanded > MAX_EXPANDED_BYTES:
                raise ValueError("El contenido expandido del ZIP supera 768 MB.")
            if expanded / max(1, compressed) > MAX_COMPRESSION_RATIO:
                raise ValueError("El ZIP tiene una relación de compresión sospechosa.")
            candidates = {key: parts for key, parts in grouped.items() if ".shp" in parts}
            if not candidates:
                raise ValueError("El ZIP no contiene una capa .shp.")
            if len(candidates) != 1:
                names = ", ".join(sorted(display_names[key] for key in candidates))
                raise ValueError(f"Cada ZIP debe contener una sola capa Shapefile; se encontraron: {names}.")
            key, parts = next(iter(candidates.items()))
            missing = [suffix for suffix in REQUIRED_COMPONENTS if suffix not in parts]
            if missing:
                found = ", ".join(sorted(parts))
                raise ValueError(
                    f"La capa {display_names[key]} está incompleta: faltan {', '.join(missing)}. "
                    f"Componentes encontrados: {found}."
                )
            component_bytes = sum(archive.getinfo(name).file_size for name in parts.values())
            return _ScannedPackage(display_names[key], parts, component_bytes)
    except zipfile.BadZipFile as exc:
        raise ValueError("El archivo no es un ZIP válido.") from exc


@contextmanager
def _materialized_components(path: Path, package: _ScannedPackage):
    with tempfile.TemporaryDirectory(prefix="ginf_shp_input_") as temporary:
        base = Path(temporary) / "layer"
        hashes: dict[str, str] = {}
        try:
            with zipfile.ZipFile(path) as archive:
                for suffix, member_name in package.members.items():
                    target = base.with_suffix(suffix)
                    digest = hashlib.sha256()
                    written = 0
                    with archive.open(member_name) as source, target.open("wb") as output:
                        while chunk := source.read(1024 * 1024):
                            written += len(chunk)
                            if written > MEMBER_LIMITS[suffix]:
                                raise ValueError(f"El componente {suffix} excedió su límite durante la extracción.")
                            digest.update(chunk)
                            output.write(chunk)
                    expected = archive.getinfo(member_name).file_size
                    if written != expected:
                        raise ValueError(f"El componente {suffix} no coincide con el tamaño declarado por el ZIP.")
                    hashes[suffix] = digest.hexdigest()
        except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
            raise ValueError("El ZIP está corrupto o uno de sus componentes no supera la verificación CRC.") from exc
        yield base, hashes


def _open_reader(base: Path, encoding: str) -> shapefile.Reader:
    return shapefile.Reader(str(base), encoding=encoding, encodingErrors="strict")


def _validate_reader(reader: shapefile.Reader, *, collect: bool) -> tuple[list[str], list[list[object]], list[tuple[float, float]], list[tuple[float, float]], int]:
    feature_count = int(reader.numRecords or 0)
    if feature_count == 0:
        raise ValueError("La capa Shapefile no contiene registros para procesar.")
    if feature_count > MAX_FEATURES:
        raise ValueError(f"La capa supera el límite de {MAX_FEATURES:,} registros.")
    fields = [str(field[0]) for field in reader.fields[1:]]
    if len(fields) > MAX_FIELDS:
        raise ValueError(f"La tabla .dbf supera el límite de {MAX_FIELDS} campos.")
    if len({field.casefold() for field in fields}) != len(fields):
        raise ValueError("La tabla .dbf contiene nombres de campo duplicados.")
    if feature_count * max(1, len(fields)) > MAX_CELLS:
        raise ValueError(
            f"La capa supera el límite seguro de {MAX_CELLS:,} celdas de atributos; "
            "divídela en paquetes más pequeños."
        )
    shape_count = sum(1 for _ in reader.iterShapes())
    if shape_count != feature_count:
        raise ValueError(
            f"La cantidad de geometrías ({shape_count}) no coincide con los registros DBF ({feature_count})."
        )
    rows: list[list[object]] = []
    coordinates: list[tuple[float, float]] = []
    coordinate_sample: list[tuple[float, float]] = []
    null_geometries = 0
    for index in range(feature_count):
        record = reader.record(index)
        if record is None:
            raise ValueError("La tabla .dbf contiene registros eliminados; deben depurarse antes de procesar la capa.")
        shape = reader.shape(index)
        if shape.shapeType not in {*POINT_SHAPE_TYPES, shapefile.NULL}:
            actual = shapefile.SHAPETYPE_LOOKUP.get(shape.shapeType, f"tipo {shape.shapeType}")
            raise ValueError(f"La entidad {index + 1} usa una geometría no admitida: {actual}.")
        if shape.shapeType == shapefile.NULL or not shape.points:
            null_geometries += 1
        if shape.shapeType != shapefile.NULL and shape.points and len(coordinate_sample) < 1000:
            x, y = float(shape.points[0][0]), float(shape.points[0][1])
            if np.isfinite(x) and np.isfinite(y):
                coordinate_sample.append((x, y))
        if collect:
            rows.append(list(record))
            if shape.shapeType == shapefile.NULL or not shape.points:
                coordinates.append((np.nan, np.nan))
            else:
                coordinates.append((float(shape.points[0][0]), float(shape.points[0][1])))
    return fields, rows, coordinates, coordinate_sample, null_geometries


def _validate_crs_coordinates(crs: CRS, coordinates: list[tuple[float, float]]) -> None:
    if not coordinates:
        return
    median_x = float(np.median([point[0] for point in coordinates]))
    median_y = float(np.median([point[1] for point in coordinates]))
    try:
        lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(median_x, median_y)
    except Exception as exc:
        raise ValueError("No se pudo comprobar la coherencia entre el .prj y las coordenadas de la capa.") from exc
    min_lon, min_lat, max_lon, max_lat = MEDELLIN_VALIDATION_BBOX
    if not (np.isfinite(lon) and np.isfinite(lat) and min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
        raise ValueError(
            "SHP_CRS_COORDINATES_INCOHERENT: las coordenadas no ubican la capa en Medellín "
            "al interpretarlas con el CRS declarado en .prj."
        )


def _package_info(
    package: _ScannedPackage,
    base: Path,
    hashes: dict[str, str],
    shape_type: int,
    feature_count: int,
    encoding: str,
    declared_encoding: str | None,
    coordinate_sample: list[tuple[float, float]],
    null_geometries: int,
) -> ShapefilePackageInfo:
    crs, crs_name = _canonical_crs(base.with_suffix(".prj"))
    if shape_type not in POINT_SHAPE_TYPES:
        actual = shapefile.SHAPETYPE_LOOKUP.get(shape_type, f"tipo {shape_type}")
        raise ValueError(
            f"La geometría {actual} no está admitida. Esta aplicación procesa encuestas puntuales; "
            "convierte la capa a Punto antes de cargarla, sin usar centroides silenciosos."
        )
    _validate_crs_coordinates(crs, coordinate_sample)
    warnings: list[str] = []
    if declared_encoding is None:
        warnings.append(f"La capa no incluye .cpg; se usará {encoding} para leer la tabla DBF.")
    if shape_type in {shapefile.POINTM, shapefile.POINTZ}:
        warnings.append("La salida conserva X/Y; los valores M/Z permanecen preservados en el ZIP fuente.")
    if crs.to_epsg() is None:
        warnings.append("El CRS es válido pero no tiene código EPSG identificable; se conservará su definición WKT.")
    return ShapefilePackageInfo(
        kind="shapefile", validation_status="VALIDADO", layer_name=package.layer_name,
        geometry_type=POINT_SHAPE_TYPES[shape_type], source_crs=crs_name,
        target_crs="EPSG:9377", feature_count=feature_count, null_geometries=null_geometries,
        components=tuple(sorted(package.members)), component_sha256=hashes,
        expanded_bytes=package.expanded_bytes, warnings=tuple(warnings),
    )


def inspect_shapefile_archive(path: str | Path) -> ShapefilePackageInfo:
    """Valida estructura, seguridad, geometría, atributos y CRS de un SHP ZIP."""
    path = Path(path)
    package = _scan_archive(path)
    with _materialized_components(path, package) as (base, hashes):
        declared_encoding = _encoding_from_cpg(base.with_suffix(".cpg") if ".cpg" in package.members else None)
        encoding = declared_encoding or "utf-8"
        try:
            reader = _open_reader(base, encoding)
            try:
                _, _, _, coordinate_sample, null_geometries = _validate_reader(reader, collect=False)
                return _package_info(package, base, hashes, reader.shapeType, int(reader.numRecords or 0), encoding, declared_encoding, coordinate_sample, null_geometries)
            finally:
                reader.close()
        except UnicodeDecodeError:
            if declared_encoding:
                raise ValueError(f"La tabla .dbf no puede leerse con la codificación declarada ({encoding}).")
            encoding = "cp1252"
            reader = _open_reader(base, encoding)
            try:
                _, _, _, coordinate_sample, null_geometries = _validate_reader(reader, collect=False)
                return _package_info(package, base, hashes, reader.shapeType, int(reader.numRecords or 0), encoding, None, coordinate_sample, null_geometries)
            finally:
                reader.close()
        except (OSError, shapefile.ShapefileException, struct.error) as exc:
            raise ValueError("Los componentes SHP/SHX/DBF no forman una capa válida y coherente.") from exc


def _coordinate_column(columns: list[str], preferred: str) -> str:
    taken = {str(column).casefold() for column in columns}
    if preferred.casefold() not in taken:
        return preferred
    number = 2
    while f"{preferred}_{number}".casefold() in taken:
        number += 1
    return f"{preferred}_{number}"


def read_shapefile_table(path: str | Path) -> pd.DataFrame:
    """Lee atributos y coordenadas de una capa puntual preservando el ZIP original."""
    path = Path(path)
    package = _scan_archive(path)
    with _materialized_components(path, package) as (base, hashes):
        declared_encoding = _encoding_from_cpg(base.with_suffix(".cpg") if ".cpg" in package.members else None)
        encoding = declared_encoding or "utf-8"

        def load(reader_encoding: str) -> tuple[list[str], list[list[object]], list[tuple[float, float]], list[tuple[float, float]], int, int]:
            reader = _open_reader(base, reader_encoding)
            try:
                fields, rows, coordinates, coordinate_sample, null_geometries = _validate_reader(reader, collect=True)
                return fields, rows, coordinates, coordinate_sample, null_geometries, reader.shapeType
            finally:
                reader.close()

        try:
            fields, rows, coordinates, coordinate_sample, null_geometries, shape_type = load(encoding)
        except UnicodeDecodeError:
            if declared_encoding:
                raise ValueError(f"La tabla .dbf no puede leerse con la codificación declarada ({encoding}).")
            encoding = "cp1252"
            fields, rows, coordinates, coordinate_sample, null_geometries, shape_type = load(encoding)
        except (OSError, shapefile.ShapefileException, struct.error) as exc:
            raise ValueError("No se pudieron asociar correctamente geometrías y atributos del Shapefile.") from exc

        info = _package_info(package, base, hashes, shape_type, len(rows), encoding, declared_encoding, coordinate_sample, null_geometries)
        frame = pd.DataFrame(rows, columns=fields)
        crs, crs_name = _canonical_crs(base.with_suffix(".prj"))

    is_wgs84 = crs.equals(CRS.from_epsg(4326), ignore_axis_order=True)
    x_name = _coordinate_column(list(frame.columns), "__shp_longitud" if is_wgs84 else "__shp_x")
    y_name = _coordinate_column(list(frame.columns) + [x_name], "__shp_latitud" if is_wgs84 else "__shp_y")
    xs: list[float] = []
    ys: list[float] = []
    null_geometries = 0
    for x, y in coordinates:
        xs.append(x)
        ys.append(y)
        if not (np.isfinite(x) and np.isfinite(y)):
            null_geometries += 1
    frame[x_name] = xs
    frame[y_name] = ys
    frame.attrs.update({
        "source_sheet": f"SHP:{package.layer_name}", "source_format": "SHP_ZIP",
        "source_layer": package.layer_name, "source_crs": crs_name,
        "geometry_type": info.geometry_type, "geometry_x_column": x_name,
        "geometry_y_column": y_name, "geometry_is_wgs84": is_wgs84,
        "null_geometries": null_geometries, "dbf_encoding": encoding,
        "shapefile_components": list(info.components),
        "shapefile_component_sha256": info.component_sha256,
    })
    return frame
