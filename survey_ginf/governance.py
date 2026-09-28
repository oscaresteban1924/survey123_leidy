from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sqlite3
import uuid
import threading
from contextlib import contextmanager
from typing import Any


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


@dataclass(frozen=True)
class LedgerVerification:
    ok: bool
    events: int
    first_bad_event: str | None = None
    reason: str | None = None


class GovernanceLedger:
    """Bitacora append-only con cadena SHA-256.

    No pretende reemplazar una firma digital institucional. Su objetivo es detectar
    alteraciones accidentales o manuales en la secuencia local de decisiones y ejecuciones.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._append_lock = threading.RLock()
        self._init_db()

    @contextmanager
    def _connect(self):
        con = sqlite3.connect(self.path, timeout=30.0)
        con.execute("PRAGMA busy_timeout=30000")
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _init_db(self) -> None:
        with self._connect() as con:
            con.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    ts_utc TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    run_id TEXT,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                );
                CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id);
                CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    started_at_utc TEXT NOT NULL,
                    finished_at_utc TEXT,
                    status TEXT NOT NULL,
                    app_version TEXT NOT NULL,
                    catalog_fingerprint TEXT,
                    input_count INTEGER DEFAULT 0,
                    processed_count INTEGER DEFAULT 0,
                    blocked_count INTEGER DEFAULT 0,
                    manifest_path TEXT,
                    manifest_sha256 TEXT
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    signature TEXT PRIMARY KEY,
                    source_sha256 TEXT NOT NULL,
                    recipe_sha256 TEXT NOT NULL,
                    catalog_fingerprint TEXT NOT NULL,
                    policy_fingerprint TEXT NOT NULL,
                    app_version TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    output_sha256 TEXT NOT NULL,
                    audit_path TEXT,
                    summary_path TEXT,
                    lineage_csv TEXT,
                    created_at_utc TEXT NOT NULL,
                    run_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_artifacts_source ON artifacts(source_sha256);
                """
            )
            columns = {row[1] for row in con.execute("PRAGMA table_info(artifacts)")}
            if "files_sha256" not in columns:
                con.execute("ALTER TABLE artifacts ADD COLUMN files_sha256 TEXT")

    @staticmethod
    def _event_hash(event_id: str, ts: str, event_type: str, actor: str, run_id: str | None,
                    payload_json: str, prev_hash: str) -> str:
        raw = "|".join([event_id, ts, event_type, actor, run_id or "", payload_json, prev_hash])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def append(self, event_type: str, payload: dict[str, Any] | None = None, *,
               actor: str = "local", run_id: str | None = None) -> str:
        payload_json = _canonical_json(payload or {})
        event_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        with self._append_lock:
            with self._connect() as con:
                row = con.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
                prev_hash = row[0] if row else "GENESIS"
                event_hash = self._event_hash(event_id, ts, event_type, actor, run_id, payload_json, prev_hash)
                con.execute(
                    "INSERT INTO events(event_id,ts_utc,event_type,actor,run_id,payload_json,prev_hash,event_hash) VALUES(?,?,?,?,?,?,?,?)",
                    (event_id, ts, event_type, actor, run_id, payload_json, prev_hash, event_hash),
                )
        return event_id

    def start_run(self, app_version: str, catalog_fingerprint: str | None, input_count: int, *,
                  actor: str = "local", run_id: str | None = None) -> str:
        run_id = run_id or str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        with self._connect() as con:
            con.execute(
                "INSERT INTO runs(run_id,started_at_utc,status,app_version,catalog_fingerprint,input_count) VALUES(?,?,?,?,?,?)",
                (run_id, ts, "RUNNING", app_version, catalog_fingerprint, int(input_count)),
            )
        self.append("RUN_STARTED", {"input_count": input_count, "app_version": app_version,
                                    "catalog_fingerprint": catalog_fingerprint}, actor=actor, run_id=run_id)
        return run_id

    def finish_run(self, run_id: str, *, status: str, processed: int, blocked: int,
                   manifest_path: str | None = None, manifest_sha256: str | None = None,
                   actor: str = "local") -> None:
        ts = datetime.now(timezone.utc).isoformat()
        with self._connect() as con:
            con.execute(
                "UPDATE runs SET finished_at_utc=?,status=?,processed_count=?,blocked_count=?,manifest_path=?,manifest_sha256=? WHERE run_id=?",
                (ts, status, int(processed), int(blocked), manifest_path, manifest_sha256, run_id),
            )
        self.append("RUN_FINISHED", {"status": status, "processed": processed, "blocked": blocked,
                                     "manifest_path": manifest_path, "manifest_sha256": manifest_sha256},
                    actor=actor, run_id=run_id)

    def verify(self) -> LedgerVerification:
        prev = "GENESIS"
        count = 0
        with self._connect() as con:
            rows = con.execute("SELECT * FROM events ORDER BY seq").fetchall()
        for row in rows:
            count += 1
            if row["prev_hash"] != prev:
                return LedgerVerification(False, count, row["event_id"], "PREV_HASH_NO_COINCIDE")
            expected = self._event_hash(row["event_id"], row["ts_utc"], row["event_type"], row["actor"],
                                        row["run_id"], row["payload_json"], row["prev_hash"])
            if expected != row["event_hash"]:
                return LedgerVerification(False, count, row["event_id"], "EVENT_HASH_NO_COINCIDE")
            prev = row["event_hash"]
        return LedgerVerification(True, count)


    @staticmethod
    def artifact_signature(source_sha256: str, recipe_sha256: str, catalog_fingerprint: str,
                           policy_fingerprint: str, app_version: str, contract_fingerprint: str = "",
                           rulepack_fingerprint: str = "") -> str:
        raw = "|".join([source_sha256, recipe_sha256, catalog_fingerprint, policy_fingerprint,
                        app_version, contract_fingerprint, rulepack_fingerprint])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def cache_lookup(self, signature: str) -> dict[str, Any] | None:
        with self._connect() as con:
            row = con.execute("SELECT * FROM artifacts WHERE signature=?", (signature,)).fetchone()
        return dict(row) if row else None

    def cache_record(self, *, signature: str, source_sha256: str, recipe_sha256: str,
                     catalog_fingerprint: str, policy_fingerprint: str, app_version: str,
                     output_path: str, output_sha256: str, audit_path: str | None = None,
                     summary_path: str | None = None, lineage_csv: str | None = None,
                     run_id: str | None = None) -> None:
        from .io_utils import file_sha256

        paths = [audit_path, summary_path, lineage_csv]
        if lineage_csv:
            paths.append(str(Path(lineage_csv).with_suffix(".json")))
        hashes = {str(p): file_sha256(p) for p in paths if p and Path(p).is_file()}
        ts = datetime.now(timezone.utc).isoformat()
        with self._connect() as con:
            con.execute(
                """INSERT OR REPLACE INTO artifacts(signature,source_sha256,recipe_sha256,catalog_fingerprint,
                   policy_fingerprint,app_version,output_path,output_sha256,audit_path,summary_path,lineage_csv,created_at_utc,run_id,files_sha256)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (signature, source_sha256, recipe_sha256, catalog_fingerprint, policy_fingerprint,
                 app_version, output_path, output_sha256, audit_path, summary_path, lineage_csv, ts, run_id,
                 _canonical_json(hashes)),
            )
        self.append("ARTIFACT_CACHED", {"signature": signature, "output_path": output_path,
                    "output_sha256": output_sha256}, run_id=run_id)

    def export_jsonl(self, output: str | Path) -> Path:
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con, output.open("w", encoding="utf-8") as f:
            for row in con.execute("SELECT * FROM events ORDER BY seq"):
                f.write(_canonical_json(dict(row)) + "\n")
        from .district_policy import prepare_report_dossier
        prepare_report_dossier(output.parent, "Bitácora de gobernanza", output.stem)
        return output
