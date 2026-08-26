from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
from typing import Any

from .io_utils import file_sha256


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


@dataclass(frozen=True)
class ApprovalVerification:
    ok: bool
    reason: str | None
    approval: dict[str, Any] | None


def subject_hash(path: str | Path) -> str:
    p = Path(path)
    if p.is_file():
        return file_sha256(p)
    if not p.is_dir():
        raise FileNotFoundError(p)
    entries: list[tuple[str, str]] = []
    for f in sorted(p.rglob("*")):
        if f.is_file() and f.name not in {"APPROVAL.json", "RELEASE_APPROVAL.json", "REVIEW_APPROVAL.json"}:
            entries.append((str(f.relative_to(p)).replace("\\", "/"), file_sha256(f)))
    return hashlib.sha256(canonical_json(entries).encode("utf-8")).hexdigest()


def write_approval(
    output: str | Path,
    *,
    subject_type: str,
    subject_id: str,
    subject_sha256: str,
    actor: str,
    note: str,
    proposer: str | None = None,
    require_separation: bool = True,
    override_reason: str | None = None,
) -> Path:
    actor = str(actor or "").strip()
    note = str(note or "").strip()
    proposer = str(proposer or "").strip() or None
    if not actor:
        raise ValueError("La aprobación exige actor")
    if not note:
        raise ValueError("La aprobación exige una nota/justificación")
    if require_separation and proposer and actor.casefold() == proposer.casefold():
        raise ValueError("CONTROL_DUAL: el aprobador debe ser distinto del proponente")
    payload = {
        "format": "survey-ginf-approval-v7",
        "subject_type": subject_type,
        "subject_id": subject_id,
        "subject_sha256": subject_sha256,
        "actor": actor,
        "proposer": proposer,
        "require_separation": bool(require_separation),
        "note": note,
        "override_reason": str(override_reason or "").strip() or None,
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
        "identity_assurance": "SELF_ASSERTED_LOCAL_ACTOR",
        "identity_note": (
            "El nombre del actor es una declaración local; no equivale a autenticación corporativa ni firma digital. "
            "Integre identidad empresarial si necesita no repudio jurídico."
        ),
    }
    payload["approval_sha256"] = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def verify_approval(
    path: str | Path,
    *,
    subject_type: str,
    subject_id: str,
    subject_sha256: str,
    proposer: str | None = None,
    require_separation: bool = True,
) -> ApprovalVerification:
    p = Path(path)
    if not p.exists():
        return ApprovalVerification(False, "APROBACION_FALTA", None)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return ApprovalVerification(False, f"APROBACION_JSON_INVALIDO:{exc}", None)
    if data.get("format") != "survey-ginf-approval-v7":
        return ApprovalVerification(False, "APROBACION_FORMATO_INVALIDO", data)
    stored = data.get("approval_sha256")
    base = dict(data); base.pop("approval_sha256", None)
    expected = hashlib.sha256(canonical_json(base).encode("utf-8")).hexdigest()
    if stored != expected:
        return ApprovalVerification(False, "APROBACION_HASH_INVALIDO", data)
    if data.get("subject_type") != subject_type or data.get("subject_id") != subject_id:
        return ApprovalVerification(False, "APROBACION_SUJETO_NO_COINCIDE", data)
    if data.get("subject_sha256") != subject_sha256:
        return ApprovalVerification(False, "APROBACION_ARTEFACTO_CAMBIO", data)
    actor = str(data.get("actor") or "")
    prop = str(proposer or data.get("proposer") or "")
    if require_separation and prop and actor.casefold() == prop.casefold():
        return ApprovalVerification(False, "CONTROL_DUAL_VIOLADO", data)
    return ApprovalVerification(True, None, data)
