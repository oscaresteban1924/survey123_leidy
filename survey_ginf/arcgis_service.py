from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import tempfile
import zipfile

from openpyxl import load_workbook

from .territory import TerritoryResolver
from .xlsform import PatchReport, patch_xlsform


class ArcGISUnavailable(RuntimeError):
    pass


@dataclass
class SurveyInfo:
    item_id: str
    title: str
    owner: str
    type_keywords: list[str] = field(default_factory=list)


@dataclass
class OnlinePreflight:
    source_id: str
    source_title: str
    patch_report: PatchReport
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.patch_report.blockers


@dataclass
class CopyResult:
    source_id: str
    new_item_id: str
    new_title: str
    patch_report: PatchReport
    warnings: list[str]


class Survey123Service:
    def __init__(self):
        self.gis = None
        self.manager = None

    @staticmethod
    def _imports():
        try:
            from arcgis.gis import GIS
            from arcgis.apps.survey123 import SurveyManager
            return GIS, SurveyManager
        except Exception as exc:
            raise ArcGISUnavailable(
                "No esta instalado 'arcgis'. Instale ArcGIS API for Python antes de usar el modulo online."
            ) from exc

    def connect(
        self,
        portal_url: str = "https://www.arcgis.com",
        username: str | None = None,
        password: str | None = None,
        profile: str | None = None,
        save_profile: bool = False,
    ) -> str:
        from urllib.parse import urlsplit
        parsed = urlsplit(portal_url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('El portal debe ser una dirección HTTPS sin credenciales ni parámetros.')
        import os
        approved = {host.strip().casefold() for host in os.environ.get('SURVEY_GINF_PORTAL_HOSTS', '').split(',') if host.strip()}
        host = parsed.hostname.casefold()
        if host != 'www.arcgis.com' and not host.endswith('.maps.arcgis.com') and host not in approved:
            raise ValueError('Portal no autorizado. El administrador debe incluir su dominio en SURVEY_GINF_PORTAL_HOSTS.')
        self.gis = None
        self.manager = None
        GIS, SurveyManager = self._imports()
        if profile and not username and not password:
            self.gis = GIS(profile=profile)
        elif save_profile and profile:
            self.gis = GIS(url=portal_url, username=username, password=password, profile=profile)
        else:
            self.gis = GIS(url=portal_url, username=username, password=password)
        self.manager = SurveyManager(self.gis)
        me = self.gis.users.me
        if me is None or not getattr(me, "username", None):
            self.gis = None
            self.manager = None
            raise RuntimeError("ArcGIS did not establish an authenticated session")
        return me.username

    def _require(self):
        if self.gis is None or self.manager is None:
            raise RuntimeError("Primero debe autenticarse en ArcGIS.")

    def list_surveys(self) -> list[SurveyInfo]:
        self._require()
        result: list[SurveyInfo] = []
        # Listing metadata must not open every form's related feature services.
        owner = self.gis.users.me.username.replace('\\', '\\\\').replace('"', '\\"')
        query = f'type:"Form" AND NOT tags:"noxlsform" AND NOT tags:"draft" AND NOT typekeywords:"draft" AND owner:"{owner}"'
        for p in self.gis.content.search(query=query, max_items=10000, outside_org=False):
            result.append(SurveyInfo(
                item_id=str(p.get("id")),
                title=str(p.get("title")),
                owner=str(p.get("owner")),
                type_keywords=list(p.get("typeKeywords") or []),
            ))
        return sorted(result, key=lambda x: x.title.lower())

    @staticmethod
    def _is_xlsform(path: Path) -> bool:
        try:
            wb = load_workbook(path, read_only=True, data_only=False)
            names = {s.lower() for s in wb.sheetnames}
            wb.close()
            return "survey" in names
        except Exception:
            return False

    @classmethod
    def _find_xlsform(cls, root: Path) -> Path | None:
        candidates = [p for p in root.rglob("*.xlsx") if "media" not in {part.lower() for part in p.parts}]
        for p in candidates:
            if cls._is_xlsform(p):
                return p
        return None

    @staticmethod
    def _find_info(root: Path) -> dict | None:
        for p in root.rglob("*.info"):
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
        return None

    def _source_item(self, source_item_id: str):
        self._require()
        source = self.gis.content.get(source_item_id)
        if source is None:
            raise ValueError(f"No existe el item {source_item_id}.")
        if str(source.type).lower() != "form":
            raise ValueError(f"El item {source_item_id} no es de tipo Form: {source.type}")
        return source

    def download_editable_project(self, source_item_id: str) -> bytes:
        """Download a read-only working copy; never creates or updates portal items."""
        source = self._source_item(source_item_id)
        with tempfile.TemporaryDirectory(prefix="survey_ginf_edit_") as directory:
            destination = Path(directory).resolve()
            downloaded = source.download(save_path=str(destination), file_name="project.zip")
            if not downloaded:
                raise ValueError('ArcGIS no devolvió el proyecto del formulario.')
            package = Path(downloaded).resolve()
            if destination not in package.parents or not package.is_file():
                raise ValueError('ArcGIS devolvió una ruta de descarga no válida.')
            if not 0 < package.stat().st_size <= 25 * 1024 * 1024:
                raise ValueError('El proyecto supera 25 MB. Descárguelo desde Connect para revisar sus archivos de apoyo.')
            return package.read_bytes()

    def _extract_source(self, source, tmp: Path) -> tuple[Path, dict | None, Path, Path]:
        downloaded = source.download(save_path=str(tmp), file_name=f"{source.id}.zip")
        if not downloaded:
            raise RuntimeError("ArcGIS no devolvio el paquete del formulario.")
        package = Path(downloaded)
        extract = tmp / "source"
        extract.mkdir(parents=True, exist_ok=True)
        try:
            from .survey_project import safe_archive
            if package.stat().st_size > 60 * 1024 * 1024:
                raise ValueError('El paquete ArcGIS supera 60 MB.')
            with safe_archive(package.read_bytes()) as zf:
                root = extract.resolve()
                for member in zf.infolist():
                    target = (extract / member.filename).resolve()
                    if target != root and root not in target.parents:
                        raise RuntimeError(f"ZIP Survey123 contiene ruta insegura: {member.filename}")
                zf.extractall(extract)
        except ValueError as exc:
            raise RuntimeError("ZIP Survey123 contiene ruta insegura o supera los límites de seguridad.") from exc
        except zipfile.BadZipFile as exc:
            raise RuntimeError("El item Form descargado no es un ZIP Survey123 valido.") from exc

        xlsform = self._find_xlsform(extract)
        if xlsform is None:
            raise RuntimeError(
                "El formulario no contiene un XLSForm editable. Probablemente fue creado solo con Web Designer. "
                "La herramienta no lo reconstruira a ciegas: gestione una copia con Survey123 Connect/Studio "
                "o use el flujo de normalizacion/postproceso."
            )
        source_info = self._find_info(extract)
        media = next((p for p in extract.rglob("media") if p.is_dir()), extract / "media")
        scripts = next((p for p in extract.rglob("scripts") if p.is_dir()), extract / "scripts")
        media.mkdir(parents=True, exist_ok=True)
        scripts.mkdir(parents=True, exist_ok=True)
        return xlsform, source_info, media, scripts

    def preflight_standardized_copy(
        self,
        source_item_id: str,
        territory: TerritoryResolver,
        *,
        manzana_aplica: bool = False,
        use_js_projection: bool = True,
        gps_accuracy_threshold: float | None = None,
        gps_accuracy_block: bool = False,
        capture_target: str = "HYBRID",
    ) -> OnlinePreflight:
        """Analiza y parchea una copia temporal. No crea ni modifica items en ArcGIS."""
        source = self._source_item(source_item_id)
        warnings: list[str] = []
        with tempfile.TemporaryDirectory(prefix="survey_ginf_preflight_") as td:
            tmp = Path(td)
            xlsform, source_info, media, scripts = self._extract_source(source, tmp)
            patched = tmp / "standardized_preflight.xlsx"
            report = patch_xlsform(
                xlsform,
                patched,
                territory,
                media_dir=media,
                scripts_dir=scripts,
                manzana_aplica=manzana_aplica,
                use_js_projection=use_js_projection,
                gps_accuracy_threshold=gps_accuracy_threshold,
                gps_accuracy_block=gps_accuracy_block,
                capture_target=capture_target,
            )
            warnings.extend(report.warnings)
            warnings.extend(report.compatibility_notes)
            if source_info is None:
                warnings.append("No se encontro archivo .info; Inbox, Sent, mapas y ajustes avanzados deberan revisarse en la copia.")
            warnings.append("X/Y se calculan con fórmulas nativas, sin scripts externos.")
            return OnlinePreflight(str(source.id), str(source.title), report, list(dict.fromkeys(warnings)))

    def prepare_release_candidate(self, source_item_id: str, territory: TerritoryResolver, output_dir: str | Path, **kwargs):
        from .release import build_release_candidate
        return build_release_candidate(self, source_item_id, territory, output_dir, **kwargs)

    def publish_release_candidate(self, candidate_dir: str | Path, **kwargs):
        from .release import publish_release_candidate
        return publish_release_candidate(self, candidate_dir, **kwargs)

    def create_standardized_copy(
        self,
        source_item_id: str,
        territory: TerritoryResolver,
        new_title: str | None = None,
        folder: str | None = None,
        manzana_aplica: bool = False,
        use_js_projection: bool = True,
        enable_delete_protection: bool = True,
        gps_accuracy_threshold: float | None = None,
        gps_accuracy_block: bool = False,
        capture_target: str = "HYBRID",
        unsafe_bypass_governance: bool = False,
    ) -> CopyResult:
        """Ruta heredada de creación directa.

        V7.1 la bloquea por defecto porque omite Release Candidate + aprobación maker-checker.
        Use ``prepare_release_candidate`` y ``publish_release_candidate``. Solo existe para
        recuperación técnica explícita y nunca se expone en el flujo normal.
        """
        if unsafe_bypass_governance:
            raise RuntimeError("CONTROL_DISTRITAL_OBLIGATORIO: la ruta directa no puede omitir el expediente; prepare un Release Candidate.")
        if not unsafe_bypass_governance:
            raise RuntimeError(
                "RUTA_DIRECTA_DESHABILITADA_V7_1: use Release Candidate -> aprobación -> publicación"
            )
        source = self._source_item(source_item_id)
        warnings: list[str] = []
        with tempfile.TemporaryDirectory(prefix="survey_ginf_") as td:
            tmp = Path(td)
            xlsform, source_info, media, scripts = self._extract_source(source, tmp)
            patched = tmp / "standardized.xlsx"
            report = patch_xlsform(
                xlsform,
                patched,
                territory,
                media_dir=media,
                scripts_dir=scripts,
                manzana_aplica=manzana_aplica,
                use_js_projection=use_js_projection,
                gps_accuracy_threshold=gps_accuracy_threshold,
                gps_accuracy_block=gps_accuracy_block,
                capture_target=capture_target,
            )
            warnings.extend(report.warnings)
            warnings.extend(report.compatibility_notes)

            if report.blockers:
                details = " | ".join(report.blockers)
                if report.unresolved_choices:
                    details += f" | opciones sin codigo: {len(report.unresolved_choices)}"
                raise RuntimeError(
                    "Preflight Survey123 BLOQUEADO. No se creo ningun item. " + details
                )

            title = new_title or f"{source.title} - GINF"
            tags = list(getattr(source, "tags", []) or [])
            if "GINF" not in tags:
                tags.append("GINF")
            summary = getattr(source, "snippet", None) or "Copia normalizada al estandar DE-GINF-018."
            description = getattr(source, "description", None) or ""
            description = (
                f"{description}\n\nCopia creada por Survey GINF v7. "
                f"La encuesta fuente {source_item_id} no fue modificada."
            ).strip()

            # A partir de aqui existe una mutacion: solo se llega si el preflight fue limpio.
            new_survey = self.manager.create(
                title=title,
                folder=folder,
                tags=", ".join(tags),
                summary=str(summary)[:250],
                description=description,
            )
            try:
                published = new_survey.publish(
                    xlsform=str(patched),
                    info=source_info,
                    media=str(media) if any(media.iterdir()) else None,
                    scripts=str(scripts) if any(scripts.iterdir()) else None,
                    create_web_form=True,
                    enable_delete_protection=enable_delete_protection,
                    schema_changes=False,
                )
            except Exception as exc:
                new_id = str(new_survey.properties.get("id", "desconocido"))
                related = []
                try:
                    item = self.gis.content.get(new_id)
                    if item is not None:
                        for rel in ("Survey2Service", "Survey2Data"):
                            for it in item.related_items(rel, "forward") or []:
                                related.append({"relationship": rel, "id": str(it.id), "title": str(it.title), "type": str(it.type)})
                except Exception:
                    pass
                receipt = {"form_item_id": new_id, "related_items": related, "source_item_id": source_item_id}
                raise RuntimeError(
                    "El preflight fue correcto pero fallo la publicacion. La fuente permanece intacta. "
                    f"RECIBO_BORRADOR={json.dumps(receipt, ensure_ascii=False)} | ERROR={exc}. "
                    "No se elimina automaticamente ningun item: el recibo permite una limpieza controlada y auditable."
                ) from exc

            new_id = str(published.properties.get("id") or new_survey.properties.get("id"))
            if source_info is None:
                warnings.append("No se encontro un archivo .info reutilizable; revise Inbox, Sent, mapas y otros ajustes de Survey123.")
            warnings.append("La comparticion no se copia automaticamente: revise grupos/publico antes de uso productivo.")
            warnings.append("La copia queda administrada por el XLSForm publicado para los componentes gestionados por Connect/Studio.")
            warnings.append("X/Y se calculan con fórmulas nativas; compruebe el destino elegido en Survey123.")

            return CopyResult(str(source.id), new_id, title, report, list(dict.fromkeys(warnings)))
