from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
from typing import Any

from .io_utils import file_sha256
from .workspace import SurveyProject


def _root_hash(files: dict[str, str]) -> str:
    raw = json.dumps(sorted(files.items()), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def freeze_project(project_root: str | Path, output: str | Path | None = None) -> Path:
    prj = SurveyProject(project_root)
    validation = prj.validate()
    if not validation.ok:
        raise RuntimeError("Proyecto inconsistente: " + ";".join(validation.issues))
    roots = [prj.project_file, prj.root / "catalogs", prj.root / "policy", prj.root / "rules", prj.root / ".survey_ginf_recipes", prj.root / "inputs"]
    files: dict[str, str] = {}
    for root in roots:
        if root.is_file():
            files[str(root.relative_to(prj.root)).replace("\\", "/")] = file_sha256(root)
        elif root.exists():
            for p in sorted(root.rglob("*")):
                if p.is_file(): files[str(p.relative_to(prj.root)).replace("\\", "/")] = file_sha256(p)
    payload = {"format": "survey-ginf-project-snapshot-v7", "created_at_utc": datetime.now(timezone.utc).isoformat(),
               "project": str(prj.root), "files": files, "root_sha256": _root_hash(files)}
    out = Path(output) if output else prj.root / "logs" / f"SNAPSHOT_{payload['root_sha256'][:12]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def compare_snapshots(a: str | Path, b: str | Path) -> dict[str, Any]:
    aa = json.loads(Path(a).read_text(encoding="utf-8")); bb = json.loads(Path(b).read_text(encoding="utf-8"))
    fa, fb = aa.get("files", {}), bb.get("files", {})
    keys = sorted(set(fa) | set(fb))
    return {"same_root": aa.get("root_sha256") == bb.get("root_sha256"),
            "added": [k for k in keys if k not in fa], "removed": [k for k in keys if k not in fb],
            "changed": [k for k in keys if k in fa and k in fb and fa[k] != fb[k]],
            "a_root": aa.get("root_sha256"), "b_root": bb.get("root_sha256")}
