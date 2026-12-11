from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

APP_VERSION = "7.41.0"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    alias: str
    required: bool = True
    row_value_required: bool = True
    description: str = ""


# Los nombres fisicos cortos son una convencion de interoperabilidad de la herramienta,
# no una exigencia literal del DE-GINF-018. El alias conserva el nombre institucional.
STANDARD_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("id_enc", "ID Encuesta", True, True, "Identificador unico de la encuesta."),
    FieldSpec("cod_com", "Codigo Comuna", True, True, "Codigo oficial de comuna/corregimiento."),
    FieldSpec("cod_bar", "Codigo Barrio", True, True, "Codigo oficial de barrio/vereda."),
    FieldSpec("longitud", "Longitud", True, True, "WGS84, grados decimales, 6 decimales."),
    FieldSpec("latitud", "Latitud", True, True, "WGS84, grados decimales, 6 decimales."),
    FieldSpec("coord_x", "Coordenada X", True, True, "MAGNA-SIRGAS 2018 / Origen-Nacional, metros."),
    FieldSpec("coord_y", "Coordenada Y", True, True, "MAGNA-SIRGAS 2018 / Origen-Nacional, metros."),
    FieldSpec("fecha", "Fecha", True, True, "AAAA/MM/DD."),
    FieldSpec("hr_inicio", "Hora Inicio", True, True, "Hora de inicio, formato 24 horas."),
    FieldSpec("hr_fin", "Hora Fin", True, True, "Hora de fin, formato 24 horas."),
    FieldSpec("disposit", "Dispositivo Utilizado", True, True, "Evidencia automatica del dispositivo/cliente Survey123; el mecanismo depende del perfil Mobile/Web/Hybrid."),
    FieldSpec("cod_manz", "Codigo Manzana", False, False, "Codigo de manzana catastral, si aplica."),
    # El atributo debe existir, pero una observacion vacia puede ser valida: no toda visita
    # requiere una nota aclaratoria. Por eso row_value_required=False.
    FieldSpec("observ", "Observaciones", True, False, "Notas aclaratorias que registra el referenciador, cuando existan."),
)

STANDARD_NAMES = tuple(field.name for field in STANDARD_FIELDS)


@dataclass
class MappingRecipe:
    """Describe como convertir una estructura fuente al modelo estandar.

    ``input_crs=AUTO`` ya no significa "asuma EPSG:9377". En v4 AUTO solo se
    acepta cuando el CRS puede demostrarse de forma suficientemente univoca; si
    hay varias posibilidades, el preflight bloquea el lote hasta que el usuario
    seleccione un EPSG explicito.
    """

    id_source: str | None = None
    comuna_source: str | None = None
    barrio_sources: list[str] | None = None
    lon_source: str | None = None
    lat_source: str | None = None
    x_source: str | None = None
    y_source: str | None = None
    fecha_source: str | None = None
    start_source: str | None = None
    end_source: str | None = None
    device_source: str | None = None
    manzana_source: str | None = None
    observ_source: str | None = None
    input_crs: str = "AUTO"
    coordinate_authority: str = "AUTO"  # AUTO | WGS84 | PROJECTED
    manzana_aplica: bool = False
    # Compatibilidad de serializacion. Desde 7.2.1 la preservacion es obligatoria
    # y el pipeline ignora cualquier valor False proveniente de recetas antiguas.
    keep_original: bool = True
    sheet_name: str | int | None = "AUTO"

    def as_dict(self) -> dict:
        return {
            "id_source": self.id_source,
            "comuna_source": self.comuna_source,
            "barrio_sources": self.barrio_sources or [],
            "lon_source": self.lon_source,
            "lat_source": self.lat_source,
            "x_source": self.x_source,
            "y_source": self.y_source,
            "fecha_source": self.fecha_source,
            "start_source": self.start_source,
            "end_source": self.end_source,
            "device_source": self.device_source,
            "manzana_source": self.manzana_source,
            "observ_source": self.observ_source,
            "input_crs": self.input_crs,
            "coordinate_authority": self.coordinate_authority,
            "manzana_aplica": self.manzana_aplica,
            "keep_original": self.keep_original,
            "sheet_name": self.sheet_name,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MappingRecipe":
        # Compatibilidad hacia atras con recetas v2/v3.
        allowed = set(cls.__dataclass_fields__)
        clean = {k: v for k, v in dict(data).items() if k in allowed}
        clean["barrio_sources"] = list(clean.get("barrio_sources") or [])
        clean.setdefault("input_crs", "AUTO")
        clean.setdefault("coordinate_authority", "AUTO")
        clean.setdefault("sheet_name", "AUTO")
        clean["keep_original"] = True
        return cls(**clean)


def validate_physical_names(names: Iterable[str]) -> None:
    for name in names:
        if len(name) > 10:
            raise ValueError(f"El campo '{name}' supera 10 caracteres.")
        if not name.replace("_", "").isalnum() or name.lower() != name:
            raise ValueError(f"Nombre fisico no valido: '{name}'.")
