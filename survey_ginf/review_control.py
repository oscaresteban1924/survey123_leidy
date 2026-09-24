from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
from io import BytesIO
import json

import pandas as pd

from .approval import canonical_json, verify_approval, write_approval
from .governance import GovernanceLedger
from .io_utils import file_sha256, write_safe_csv
from .policy import QualityPolicy
from .review import CORRECTABLE, VALID_DECISIONS, apply_review_queue
from .territory import TerritoryResolver


@dataclass(frozen=True)
class ReviewPacket:
    directory: Path
    manifest_path: Path
    diff_csv: Path
    queue_snapshot: Path
    packet_id: str
    status: str
    blockers: list[str]


def _blank(v: object) -> bool:
    if v is None: return True
    try:
        if pd.isna(v): return True
    except Exception: pass
    return str(v).strip() == ""


def prepare_review_packet(queue_path: str | Path, output_dir: str | Path, *, proposer: str, note: str = "") -> ReviewPacket:
    queue_path = Path(queue_path)
    if _blank(proposer):
        raise ValueError("La propuesta exige un proponente")
    proposer = str(proposer).strip()
    snapshot = queue_path.read_bytes()
    q = pd.read_excel(BytesIO(snapshot), sheet_name="revision", dtype=object, keep_default_na=False, na_values=[""])
    if q.empty: raise ValueError("La cola de revisión está vacía")
    q["decision"] = q["decision"].fillna("PENDIENTE").astype(str).str.strip().str.upper()
    bad = sorted(set(q["decision"]) - VALID_DECISIONS)
    if bad: raise ValueError(f"Decisiones inválidas: {bad}")
    blockers: list[str] = []
    diffs: list[dict[str, object]] = []
    decided = q[q["decision"] != "PENDIENTE"].copy()
    if decided.empty: blockers.append("SIN_DECISIONES")
    bases: dict[Path, tuple[str, pd.DataFrame]] = {}
    seen: set[tuple[Path, str]] = set()
    for _, row in decided.iterrows():
        rid = str(row.get("record_id") or row.get("actual__id_enc") or "").strip()
        output_file = Path(str(row.get("output_file") or "")).resolve()
        identity = (output_file, rid)
        if identity in seen:
            blockers.append(f"DECISION_DUPLICADA:{rid}")
        seen.add(identity)
        if output_file not in bases:
            try:
                content = output_file.read_bytes()
                base = pd.read_excel(BytesIO(content), sheet_name="datos_estandar", dtype=object,
                                     keep_default_na=False, na_values=[""])
                bases[output_file] = (hashlib.sha256(content).hexdigest(), base)
            except (OSError, ValueError):
                blockers.append(f"ARTEFACTO_NO_LEIBLE:{output_file}")
                continue
        actual_sha, base = bases[output_file]
        if actual_sha != str(row.get("output_sha256") or ""):
            blockers.append(f"ARTEFACTO_CAMBIO:{output_file.name}")
            continue
        matches = base.loc[base["id_enc"].astype(str).eq(rid)]
        if len(matches) != 1:
            blockers.append(f"REGISTRO_NO_UNICO:{rid}")
            continue
        original = matches.iloc[0]
        just = "" if _blank(row.get("justificacion_revision")) else str(row["justificacion_revision"]).strip()
        if not just: blockers.append(f"SIN_JUSTIFICACION:{rid}")
        decision = str(row["decision"])
        if decision == "CORREGIR":
            changed = 0
            for col in CORRECTABLE:
                new = row.get(f"corregir__{col}")
                if not _blank(new):
                    old = original.get(col)
                    supplied = row.get(f"actual__{col}")
                    if not (_blank(old) and _blank(supplied)) and str(old) != str(supplied):
                        # Las cifras de Excel pueden volver como int en lugar de float.
                        try:
                            equivalent = float(old) == float(supplied)
                        except (ValueError, TypeError):
                            equivalent = False
                        if not equivalent:
                            blockers.append(f"VALOR_ANTERIOR_NO_COINCIDE:{rid}:{col}")
                    diffs.append({"archivo_fuente": row.get("archivo_fuente", ""), "record_id": rid,
                                  "campo": col, "antes": old, "despues": new, "decision": decision,
                                  "justificacion": just, "proponente": proposer})
                    changed += 1
            if changed == 0: blockers.append(f"CORREGIR_SIN_CAMBIOS:{rid}")
        else:
            diffs.append({"archivo_fuente": row.get("archivo_fuente", ""), "record_id": rid,
                          "campo": "*", "antes": "", "despues": "", "decision": decision,
                          "justificacion": just, "proponente": proposer})

    queue_sha = hashlib.sha256(snapshot).hexdigest()
    pre = {"validation_version": 2, "queue_sha256": queue_sha, "proposer": proposer, "decisions": int(len(decided)),
           "diffs": int(len(diffs)), "blockers": sorted(set(blockers))}
    packet_id = hashlib.sha256(canonical_json(pre).encode("utf-8")).hexdigest()
    root = Path(output_dir) / f"REVIEW_PACKET_{packet_id[:12]}"
    if root.exists():
        existing = json.loads((root / "REVIEW_MANIFEST.json").read_text(encoding="utf-8"))
        if existing.get("packet_id") != packet_id or file_sha256(root / "COLA_REVISION_SNAPSHOT.xlsx") != queue_sha:
            raise RuntimeError("El paquete existente cambió; no se sobrescribe")
        if file_sha256(root / "REVIEW_DIFF.csv") != existing.get("diff_sha256"):
            raise RuntimeError("El diff existente cambió; no se sobrescribe")
        return ReviewPacket(root, root / "REVIEW_MANIFEST.json", root / "REVIEW_DIFF.csv",
                            root / "COLA_REVISION_SNAPSHOT.xlsx", packet_id,
                            str(existing["status"]), list(existing["blockers"]))
    root.mkdir(parents=True)
    snap = root / "COLA_REVISION_SNAPSHOT.xlsx"; snap.write_bytes(snapshot)
    diff_csv = root / "REVIEW_DIFF.csv"
    write_safe_csv(pd.DataFrame(diffs), diff_csv, index=False, encoding="utf-8-sig")
    status = "READY_FOR_APPROVAL" if not blockers else "BLOCKED"
    manifest = {"format": "survey-ginf-review-packet-v7", "validation_version": 2, "packet_id": packet_id, "status": status,
                "created_at_utc": datetime.now(timezone.utc).isoformat(), "proposer": proposer, "note": note,
                "queue_sha256": queue_sha, "queue_snapshot_sha256": file_sha256(snap),
                "diff_sha256": file_sha256(diff_csv), "decisions": int(len(decided)), "diffs": int(len(diffs)),
                "blockers": sorted(set(blockers))}
    mp = root / "REVIEW_MANIFEST.json"; mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return ReviewPacket(root, mp, diff_csv, snap, packet_id, status, sorted(set(blockers)))


def _verified_packet(root: Path) -> tuple[dict, str, bytes]:
    manifest_bytes = (root / "REVIEW_MANIFEST.json").read_bytes()
    m = json.loads(manifest_bytes)
    if m.get("format") != "survey-ginf-review-packet-v7": raise ValueError("Formato de paquete no reconocido")
    if m.get("validation_version") != 2:
        raise RuntimeError("El paquete usa una validación anterior; vuelva a proponer y aprobar la cola")
    if m.get("status") != "READY_FOR_APPROVAL": raise RuntimeError("El paquete de revisión está bloqueado")
    snapshot = (root / "COLA_REVISION_SNAPSHOT.xlsx").read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != m.get("queue_snapshot_sha256"): raise RuntimeError("La cola snapshot cambió")
    if file_sha256(root / "REVIEW_DIFF.csv") != m.get("diff_sha256"): raise RuntimeError("El diff cambió")
    return m, hashlib.sha256(manifest_bytes).hexdigest(), snapshot


def approve_review_packet(packet_dir: str | Path, *, approver: str, note: str, allow_same_actor: bool = False) -> Path:
    root = Path(packet_dir)
    m, manifest_sha, _ = _verified_packet(root)
    return write_approval(root / "REVIEW_APPROVAL.json", subject_type="REVIEW_PACKET", subject_id=str(m["packet_id"]),
                          subject_sha256=manifest_sha, actor=approver, proposer=str(m.get("proposer") or ""),
                          note=note, require_separation=not allow_same_actor)


def apply_review_packet(packet_dir: str | Path, territory: TerritoryResolver, *, policy: QualityPolicy | None = None,
                        ledger: GovernanceLedger | None = None, actor: str | None = None,
                        allow_same_actor: bool = False):
    root = Path(packet_dir)
    m, manifest_sha, snapshot = _verified_packet(root)
    approval = verify_approval(root / "REVIEW_APPROVAL.json", subject_type="REVIEW_PACKET",
                               subject_id=str(m.get("packet_id")), subject_sha256=manifest_sha,
                               proposer=str(m.get("proposer") or ""), require_separation=not allow_same_actor)
    if not approval.ok: raise RuntimeError(f"Paquete sin aprobación válida: {approval.reason}")
    result = apply_review_queue(root / "COLA_REVISION_SNAPSHOT.xlsx", territory, policy=policy,
                               ledger=ledger, actor=actor, _queue_bytes=snapshot)
    receipt = {"format": "survey-ginf-review-apply-v7", "packet_id": m.get("packet_id"),
               "applied_at_utc": datetime.now(timezone.utc).isoformat(), "approval": approval.approval,
               "outputs": [str(x) for x in result.outputs], "receipt_json": str(result.receipt_json),
               "receipt_json_sha256": file_sha256(result.receipt_json)}
    p = root / "APPLY_RECEIPT.json"; p.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    if ledger: ledger.append("REVIEW_PACKET_APPLIED", {"packet_id": m.get("packet_id"), "receipt": str(p)})
    return result, p
