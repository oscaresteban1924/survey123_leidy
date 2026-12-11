from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import getpass
import hashlib
import json

from .schema import APP_VERSION, MappingRecipe


def recipe_sha256(recipe: MappingRecipe) -> str:
    raw = json.dumps(recipe.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class RecipeRecord:
    fingerprint: str
    recipe: MappingRecipe
    status: str = "DRAFT"
    semantic_signature: str | None = None
    catalog_fingerprint: str | None = None
    approved_at: str | None = None
    approved_by: str | None = None
    approval_note: str | None = None
    app_version: str = APP_VERSION
    confidence: dict[str, int] | None = None
    notes: dict[str, str] | None = None
    recipe_sha256: str | None = None
    supersedes_sha256: str | None = None

    @property
    def approved(self) -> bool:
        return self.status == "APPROVED" and self.recipe_sha256 == recipe_sha256(self.recipe)

    def as_dict(self) -> dict:
        return {
            "format": "survey-ginf-recipe-v7",
            "fingerprint": self.fingerprint,
            "status": self.status,
            "semantic_signature": self.semantic_signature,
            "catalog_fingerprint": self.catalog_fingerprint,
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
            "approval_note": self.approval_note,
            "app_version": self.app_version,
            "confidence": self.confidence or {},
            "notes": self.notes or {},
            "recipe_sha256": self.recipe_sha256 or recipe_sha256(self.recipe),
            "supersedes_sha256": self.supersedes_sha256,
            "recipe": self.recipe.as_dict(),
        }


class RecipeStore:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.history = self.folder / "_history"
        self.history.mkdir(parents=True, exist_ok=True)

    def path_for(self, fingerprint: str, semantic_signature: str | None = None) -> Path:
        """Ruta estable de una receta.

        V7.2.3 permite varias recetas para las mismas columnas cuando el perfil
        semántico cambia. Los ficheros históricos sin firma siguen siendo
        legibles y se usan como fallback explícito.
        """
        key = f"{fingerprint}__{semantic_signature}" if semantic_signature else fingerprint
        return self.folder / f"{key}.json"

    def load_record(self, fingerprint: str, semantic_signature: str | None = None) -> RecipeRecord | None:
        path = self.path_for(fingerprint, semantic_signature)
        if not path.exists() and semantic_signature:
            # Compatibilidad con recetas aprobadas antes de introducir variantes.
            path = self.path_for(fingerprint)
        elif not path.exists() and semantic_signature is None:
            variants = sorted(self.folder.glob(f"{fingerprint}__*.json"))
            # Un caller legado puede resolver una única variante sin ambigüedad.
            if len(variants) == 1:
                path = variants[0]
        if not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "recipe" in raw:
            recipe = MappingRecipe.from_dict(raw.get("recipe") or {})
            stored_sha = raw.get("recipe_sha256")
            if stored_sha and stored_sha != recipe_sha256(recipe):
                raise ValueError(f"RECETA_ALTERADA: {path.name}; vuelva a revisar y aprobar el mapeo")
            return RecipeRecord(
                fingerprint=str(raw.get("fingerprint") or fingerprint), recipe=recipe,
                status=str(raw.get("status") or "DRAFT") if stored_sha else "LEGACY_UNAPPROVED",
                semantic_signature=raw.get("semantic_signature"),
                catalog_fingerprint=raw.get("catalog_fingerprint"), approved_at=raw.get("approved_at"),
                approved_by=raw.get("approved_by"), approval_note=raw.get("approval_note"), app_version=str(raw.get("app_version") or APP_VERSION),
                confidence=dict(raw.get("confidence") or {}), notes=dict(raw.get("notes") or {}),
                recipe_sha256=stored_sha,
                supersedes_sha256=raw.get("supersedes_sha256"),
            )
        return RecipeRecord(fingerprint=fingerprint, recipe=MappingRecipe.from_dict(raw),
                            status="LEGACY_UNAPPROVED", app_version="<4.0.0")

    def load(self, fingerprint: str, require_approved: bool = True,
             semantic_signature: str | None = None) -> MappingRecipe | None:
        record = self.load_record(fingerprint, semantic_signature)
        if record is None or (require_approved and not record.approved):
            return None
        return record.recipe

    def _archive_current(self, fingerprint: str, semantic_signature: str | None = None) -> str | None:
        path = self.path_for(fingerprint, semantic_signature)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            prev_sha = raw.get("recipe_sha256")
            if not prev_sha and isinstance(raw, dict) and "recipe" in raw:
                prev_sha = recipe_sha256(MappingRecipe.from_dict(raw["recipe"]))
        except Exception:
            prev_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        folder = self.history / (f"{fingerprint}__{semantic_signature}" if semantic_signature else fingerprint)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = folder / f"{stamp}_{(prev_sha or 'unknown')[:12]}.json"
        target.write_bytes(path.read_bytes())
        return prev_sha

    def save(self, fingerprint: str, recipe: MappingRecipe, *, approved: bool = True,
             semantic_signature: str | None = None, catalog_fingerprint: str | None = None,
             confidence: dict[str, int] | None = None, notes: dict[str, str] | None = None,
             approved_by: str | None = None, approval_note: str | None = None) -> Path:
        supersedes = self._archive_current(fingerprint, semantic_signature)
        status = "APPROVED" if approved else "DRAFT"
        record = RecipeRecord(
            fingerprint=fingerprint, recipe=recipe, status=status,
            semantic_signature=semantic_signature, catalog_fingerprint=catalog_fingerprint,
            approved_at=datetime.now(timezone.utc).isoformat() if approved else None,
            approved_by=(approved_by or getpass.getuser()) if approved else None,
            approval_note=(str(approval_note).strip() if approval_note else None) if approved else None,
            confidence=confidence, notes=notes, recipe_sha256=recipe_sha256(recipe),
            supersedes_sha256=supersedes,
        )
        path = self.path_for(fingerprint, semantic_signature)
        path.write_text(json.dumps(record.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path
