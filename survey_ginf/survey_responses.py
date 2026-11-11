"""Read-only Survey123 responses, staged locally before entering the normal pipeline."""
from pathlib import Path
import json
import re
import pandas as pd
from .io_utils import write_safe_excel_sheet

MAX_ROWS = 100_000


def download_responses(service, survey_id: str, destination: Path):
    service._require()
    form = service.gis.content.get(survey_id)
    if form is None or form.type != "Form":
        raise ValueError("El formulario ya no está disponible para esta cuenta.")
    related = form.related_items("Survey2Service", direction="forward")
    if len(related) != 1:
        raise ValueError("El formulario debe tener un único servicio de respuestas asociado. Revise sus relaciones en ArcGIS.")
    source = related[0]
    units = list(source.layers or []) + list(source.tables or [])
    if not units:
        raise ValueError("El servicio no tiene capas ni tablas de respuestas disponibles.")
    if len(units) > 100:
        raise ValueError("El formulario supera el límite de 100 capas y tablas por importación.")
    title = re.sub(r"[^\w .-]", "_", str(form.title))[:70].strip(" .") or "Encuesta"
    path = destination / f"{title}_{survey_id}.xlsx"
    total = 0
    estimated_bytes = 0
    manifest = []
    warnings = ["Se importan respuestas y vínculos de repeticiones; no se descargan fotografías ni otros adjuntos.",
                "Es una copia de los datos accesibles para esta cuenta durante la consulta. No se sincroniza automáticamente."]
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        placeholder = writer.book.create_sheet("_preparacion")
        for index, layer in enumerate(units):
            properties = layer.properties
            geometry_type = properties.get("geometryType")
            if geometry_type and geometry_type != "esriGeometryPoint":
                raise ValueError("Esta unificación admite capas de puntos y tablas. El formulario contiene líneas o polígonos; no se importó parcialmente.")
            ids_result = layer.query(where="1=1", return_ids_only=True)
            if not isinstance(ids_result, dict) or "objectIds" not in ids_result:
                raise ValueError("ArcGIS no confirmó la lista de registros. No se incorporaron datos parciales.")
            ids = ids_result["objectIds"] or []
            oid = ids_result.get("objectIdFieldName") or properties.get("objectIdField")
            if not oid or len(ids) != len(set(ids)):
                raise ValueError("No fue posible verificar los identificadores del servicio.")
            total += len(ids)
            if total > MAX_ROWS:
                raise ValueError("El formulario supera 100.000 registros entre capas y tablas. Prepare un extracto más pequeño.")
            columns = [f["name"] for f in properties.get("fields", [])]
            if len(columns) > 16000:
                raise ValueError("La tabla supera la capacidad de columnas admitida para Excel.")
            records = []
            xy_names = ["longitud", "latitud"]
            if geometry_type:
                while any(name in columns for name in xy_names):
                    xy_names = ["gps_" + name for name in xy_names]
            for start in range(0, len(ids), 500):
                batch = ids[start:start + 500]
                features = layer.query(object_ids=",".join(map(str, batch)), out_fields="*",
                                       return_geometry=bool(geometry_type), out_sr=4326,
                                       return_all_records=True).features
                actual = [f.attributes.get(oid) for f in features]
                if len(actual) != len(batch) or set(actual) != set(batch):
                    raise ValueError("ArcGIS devolvió registros incompletos o los datos cambiaron durante la consulta. Vuelva a importar.")
                for feature in features:
                    row = dict(feature.attributes)
                    for key, value in row.items():
                        if isinstance(value, (dict, list)):
                            row[key] = json.dumps(value, ensure_ascii=False)
                        elif isinstance(value, int) and abs(value) >= 10**15:
                            row[key] = str(value)
                        elif isinstance(value, str) and len(value) > 32767:
                            raise ValueError("Hay una respuesta que supera la capacidad de una celda Excel; no se recortaron los datos.")
                    if geometry_type:
                        geometry = feature.geometry or {}
                        row[xy_names[0]] = geometry.get("x")
                        row[xy_names[1]] = geometry.get("y")
                    estimated_bytes += len(json.dumps(row, ensure_ascii=False, default=str).encode("utf-8"))
                    if estimated_bytes > 250 * 1024 * 1024:
                        raise ValueError("Las respuestas superan el límite de 250 MB para esta importación.")
                    records.append(row)
            name = re.sub(r"[\\/*?:\[\]]", "_", str(properties.get("name", "Respuestas")))
            sheet = f"{index + 1}_{name}"[:31]
            frame = pd.DataFrame(records, columns=columns + (xy_names if geometry_type else []), dtype=object)
            write_safe_excel_sheet(frame, writer, sheet_name=sheet, index=False)
            manifest.append({"sheet": sheet, "layer_id": properties.get("id"), "records": len(records),
                             "relationships": [dict(r) for r in properties.get("relationships", [])],
                             "coordinate_fields": xy_names if geometry_type else []})
        writer.book.remove(placeholder)
    if total == 0:
        raise ValueError("El formulario no tiene respuestas accesibles para importar.")
    return path, {"survey_id": survey_id, "service_id": source.id, "title": form.title,
                  "records": total, "tables": manifest, "warnings": warnings}
