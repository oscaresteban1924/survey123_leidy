from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
from typing import Any

from .io_utils import file_sha256


RUN_FORMAT = "survey-ginf-run-attestation-v7"
DELIVERY_FORMAT = "survey-ginf-delivery-attestation-v1"
ATTESTATION_NAME = "ATTESTATION_GINF.json"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _root_hash(files: dict[str, str]) -> str:
    return hashlib.sha256(_canonical(sorted(files.items())).encode("utf-8")).hexdigest()


def _relative_files(root: Path, attestation_path: Path) -> dict[str, Path]:
    """Enumera exactamente el alcance sellado, excluyendo solo el sello mismo."""
    root = root.resolve()
    attestation_path = attestation_path.resolve()
    return {
        str(path.relative_to(root)).replace("\\", "/"): path
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.resolve() != attestation_path
    }


def _write_attestation(root: Path, payload: dict[str, Any], output: Path) -> Path:
    root = root.resolve()
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = {rel: file_sha256(path) for rel, path in _relative_files(root, output).items()}
    payload.update({
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "files_sha256": files,
        "artifact_root_sha256": _root_hash(files),
        "identity_assurance": "SELF_ASSERTED_LOCAL_ACTOR",
    })
    base = dict(payload)
    payload["attestation_sha256"] = hashlib.sha256(_canonical(base).encode("utf-8")).hexdigest()
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def attest_run(output_dir: str | Path, *, actor: str = "local") -> Path:
    root = Path(output_dir).resolve()
    manifest_path = root / "MANIFIESTO_LOTE_GINF.json"
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    from .district_policy import prepare_report_dossier
    prepare_report_dossier(root, "Resultados y evidencia de ejecución", str(manifest.get('run_id') or 'ejecucion'))
    return _write_attestation(root, {
        "format": RUN_FORMAT,
        "scope": ".",
        "survey_ginf_version": manifest.get("survey_ginf_version"),
        "run_id": manifest.get("run_id"),
        "actor": actor,
        "catalog_fingerprint": manifest.get("catalog_fingerprint"),
        "policy_fingerprint": (manifest.get("policy") or {}).get("fingerprint"),
        "rulepack_fingerprint": (manifest.get("rulepack") or {}).get("fingerprint"),
    }, root / ATTESTATION_NAME)


def attest_delivery(delivery_dir: str | Path, manifest: dict[str, Any], *, actor: str = "local") -> Path:
    """Sella una entrega autocontenida con rutas relativas a su propia carpeta."""
    root = Path(delivery_dir).resolve()
    index = root / "INDICE_ENTREGA_GINF.json"
    if not index.is_file():
        raise FileNotFoundError(index)
    from .district_policy import require_product
    require_product(root)
    return _write_attestation(root, {
        "format": DELIVERY_FORMAT,
        "scope": ".",
        "survey_ginf_version": manifest.get("survey_ginf_version"),
        "run_id": manifest.get("run_id"),
        "actor": actor,
        "catalog_fingerprint": manifest.get("catalog_fingerprint"),
        "policy_fingerprint": (manifest.get("policy") or {}).get("fingerprint"),
        "rulepack_fingerprint": (manifest.get("rulepack") or {}).get("fingerprint"),
        "delivery_index": "INDICE_ENTREGA_GINF.json",
    }, root / ATTESTATION_NAME)


def verify_attestation(path: str | Path) -> dict[str, Any]:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    root = p.parent
    failures: list[str] = []
    if data.get("format") not in {RUN_FORMAT, DELIVERY_FORMAT}:
        failures.append("FORMATO")
    stored = data.get("attestation_sha256")
    base = dict(data)
    base.pop("attestation_sha256", None)
    if stored != hashlib.sha256(_canonical(base).encode("utf-8")).hexdigest():
        failures.append("HASH_ATTESTATION")

    expected = dict(data.get("files_sha256") or {})
    actual_paths = _relative_files(root, p)
    expected_names = set(expected)
    actual_names = set(actual_paths)
    for rel in sorted(expected_names - actual_names):
        failures.append(f"FALTA:{rel}")
    for rel in sorted(actual_names - expected_names):
        failures.append(f"ARCHIVO_NO_MANIFESTADO:{rel}")

    current: dict[str, str] = {}
    for rel in sorted(expected_names & actual_names):
        candidate = actual_paths[rel].resolve()
        if root not in candidate.parents:
            failures.append(f"RUTA_INVALIDA:{rel}")
            continue
        sha = file_sha256(candidate)
        current[rel] = sha
        if sha != expected[rel]:
            failures.append(f"HASH:{rel}")
    if current != expected or _root_hash(current) != data.get("artifact_root_sha256"):
        failures.append("ROOT_HASH")
    failures = list(dict.fromkeys(failures))
    return {
        "ok": not failures,
        "failures": failures,
        "run_id": data.get("run_id"),
        "artifact_root_sha256": data.get("artifact_root_sha256"),
        "files": len(expected),
        "format": data.get("format"),
    }
