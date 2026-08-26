from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from datetime import datetime, timezone
import json
import shutil

from .io_utils import file_sha256
from .policy import load_policy
from .custom_rules import load_rulepack
from .schema import APP_VERSION
from .territory import TerritoryResolver


@dataclass(frozen=True)
class ProjectValidation:
    ok: bool
    issues: list[str]
    project_file: Path


class SurveyProject:
    """Workspace reproducible para campañas de decenas de encuestas."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.project_file = self.root / "survey_ginf_project.json"
        if not self.project_file.exists():
            raise FileNotFoundError(f"No existe proyecto Survey GINF en {self.root}")
        self.config = json.loads(self.project_file.read_text(encoding="utf-8"))

    @classmethod
    def init(cls, root: str | Path, *, comunas: str | Path | None = None, barrios: str | Path | None = None,
             barrios_csv: str | Path | None = None, policy: str | Path | None = None,
             rules: str | Path | None = None) -> "SurveyProject":
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        for d in ("catalogs", "policy", "rules", "inputs", "outputs", "releases", "review", "logs", ".survey_ginf_recipes", ".survey_ginf"):
            (root / d).mkdir(exist_ok=True)
        files = {}
        if comunas or barrios:
            if not (comunas and barrios):
                raise ValueError("Para usar un catálogo externo deben indicarse comunas y barrios juntos.")
            for key, src in (("comunas", comunas), ("barrios", barrios), ("barrios_csv", barrios_csv)):
                if not src: continue
                src = Path(src)
                dst = root / "catalogs" / src.name
                shutil.copy2(src, dst)
                files[key] = {"path": str(dst.relative_to(root)), "sha256": file_sha256(dst), "mode": "EXTERNAL"}
        else:
            from importlib import resources
            data = resources.files("survey_ginf").joinpath("resources/territory_catalog_medellin_v1.json").read_bytes()
            dst = root / "catalogs" / "territory_catalog_medellin_v1.json"
            dst.write_bytes(data)
            resolver = TerritoryResolver()
            files["embedded"] = {
                "path": str(dst.relative_to(root)), "sha256": file_sha256(dst), "mode": "EMBEDDED",
                "catalog_id": resolver.catalog_id, "catalog_version": resolver.catalog_version,
                "catalog_fingerprint": resolver.catalog_fingerprint,
            }
        if policy:
            src = Path(policy); dst = root / "policy" / src.name; shutil.copy2(src, dst)
        else:
            default = Path(__file__).resolve().parent / "resources" / "policy_v7.toml"
            dst = root / "policy" / "policy_v7.toml"
            if default.exists(): shutil.copy2(default, dst)
            else: dst.write_text('[policy]\nid="DE-GINF-018-10.4"\nversion="7.0"\n', encoding="utf-8")
        pol = load_policy(dst)
        if rules:
            rsrc = Path(rules); rdst = root / "rules" / rsrc.name; shutil.copy2(rsrc, rdst)
        else:
            rsrc = Path(__file__).resolve().parent / "resources" / "custom_rules_v7.toml"
            rdst = root / "rules" / "custom_rules_v7.toml"
            if rsrc.exists(): shutil.copy2(rsrc, rdst)
            else: rdst.write_text('[rulepack]\nid="GINF-CUSTOM"\nversion="7.0"\n', encoding="utf-8")
        rpack = load_rulepack(rdst)
        config = {
            "format": "survey-ginf-project-v7", "app_version_created": APP_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(), "catalogs": files,
            "policy": {"path": str(dst.relative_to(root)), "fingerprint": pol.fingerprint},
            "rules": {"path": str(rdst.relative_to(root)), "fingerprint": rpack.fingerprint},
            "inputs": [], "notes": "Fuente inmutable; outputs y decisiones se generan como derivados trazables.",
        }
        (root / "survey_ginf_project.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        return cls(root)

    @property
    def output_dir(self) -> Path: return self.root / "outputs"
    @property
    def recipes_dir(self) -> Path: return self.root / ".survey_ginf_recipes"
    @property
    def ledger_path(self) -> Path: return self.root / ".survey_ginf" / "control_v7.sqlite"
    @property
    def policy_path(self) -> Path: return self.root / self.config["policy"]["path"]

    def catalog_path(self, key: str) -> Path | None:
        item = (self.config.get("catalogs") or {}).get(key)
        return self.root / item["path"] if item else None

    def register_inputs(self, files: list[str | Path], *, copy_into_project: bool = False) -> None:
        known = {x.get("sha256") for x in self.config.get("inputs", [])}
        for f in files:
            p = Path(f).resolve(); sha = file_sha256(p)
            if sha in known: continue
            stored = p
            if copy_into_project:
                stored = self.root / "inputs" / p.name
                if stored.exists() and file_sha256(stored) != sha:
                    stored = self.root / "inputs" / f"{p.stem}_{sha[:8]}{p.suffix}"
                shutil.copy2(p, stored)
            self.config.setdefault("inputs", []).append({
                "name": p.name, "path": str(stored), "sha256": sha,
                "registered_at_utc": datetime.now(timezone.utc).isoformat(),
            })
            known.add(sha)
        self.project_file.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")

    def validate(self) -> ProjectValidation:
        issues: list[str] = []
        if self.config.get("format") != "survey-ginf-project-v7": issues.append("FORMATO_PROYECTO_INVALIDO")
        for key, item in (self.config.get("catalogs") or {}).items():
            p = self.root / item["path"]
            if not p.exists(): issues.append(f"CATALOGO_FALTA:{key}")
            elif file_sha256(p) != item.get("sha256"): issues.append(f"CATALOGO_CAMBIO:{key}")
        pp = self.policy_path
        if not pp.exists(): issues.append("POLICY_FALTA")
        else:
            try:
                fp = load_policy(pp).fingerprint
                if fp != self.config.get("policy", {}).get("fingerprint"): issues.append("POLICY_CAMBIO")
            except Exception as exc: issues.append(f"POLICY_INVALIDA:{exc}")
        rules_cfg = self.config.get("rules") or {}
        if rules_cfg:
            rp = self.root / rules_cfg.get("path", "")
            if not rp.exists(): issues.append("RULEPACK_FALTA")
            else:
                try:
                    rfp = load_rulepack(rp).fingerprint
                    if rfp != rules_cfg.get("fingerprint"): issues.append("RULEPACK_CAMBIO")
                except Exception as exc: issues.append(f"RULEPACK_INVALIDO:{exc}")
        for item in self.config.get("inputs", []):
            p = Path(item["path"])
            if not p.exists(): issues.append(f"INPUT_FALTA:{item.get('name')}")
            elif file_sha256(p) != item.get("sha256"): issues.append(f"INPUT_CAMBIO:{item.get('name')}")
        return ProjectValidation(not issues, issues, self.project_file)
