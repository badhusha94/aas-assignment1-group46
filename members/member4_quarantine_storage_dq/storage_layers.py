"""Multi-layer persistence for Member 4's governed ingestion pipeline.

Bronze is append-only; Silver contains only already validated/masked profiles.
SQLite tables are created additively so Member 2's online_features table and
Member 5's operational tables are never dropped or replaced.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contracts.schemas import EmployeeProfile, QualityGateResult, QualityStatus


def _project_root() -> Path:
    # .../members/member4_quarantine_storage_dq/storage_layers.py -> project root
    return Path(__file__).resolve().parents[2]


def _json_default(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def write_bronze(
    raw_records: list[dict],
    source_name: str,
    bronze_dir: Path | None = None,
) -> Path:
    """Append one immutable JSON batch envelope and its SHA-256 checksum."""
    directory = Path(bronze_dir) if bronze_dir is not None else _project_root() / "storage" / "bronze"
    captured_at = datetime.now(timezone.utc).isoformat()
    raw_bytes = json.dumps(raw_records, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, default=_json_default).encode("utf-8")
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    safe_source = re.sub(r"[^A-Za-z0-9_.-]+", "_", source_name).strip("._") or "source"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = directory / f"{safe_source}_{stamp}_{checksum[:12]}.json"
    envelope = {
        "source_name": source_name,
        "ingested_at": captured_at,
        "sha256": checksum,
        "record_count": len(raw_records),
        "records": raw_records,
    }
    encoded = (json.dumps(envelope, indent=2, ensure_ascii=False, default=_json_default) + "\n").encode("utf-8")
    # Exclusive creation protects the append-only/immutable Bronze contract.
    directory.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    return path


def write_silver_parquet(
    profiles: list[EmployeeProfile],
    silver_path: Path | None = None,
) -> Path:
    """Write validated, PII-masked EmployeeProfile rows as Parquet."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Silver Parquet requires pyarrow. Install it with `pip install pyarrow`.") from exc

    path = Path(silver_path) if silver_path is not None else _project_root() / "storage" / "silver" / "cleansed_profiles.parquet"
    rows = [p.model_dump(mode="json") for p in profiles]
    # Stable JSON strings retain nested/list/map fields without lossy flattening.
    rows_for_arrow = [{"employee_id": row["employee_id"], "record_id": row["record_id"],
                       "track": row["track"], "as_of_timestamp": row["as_of_timestamp"],
                       "profile_json": json.dumps(row, sort_keys=True, ensure_ascii=False)}
                      for row in rows]
    table = pa.Table.from_pylist(rows_for_arrow)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".parquet", dir=str(path.parent))
    os.close(fd)
    try:
        pq.write_table(table, temp_name, compression="snappy")
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
    return path


def refresh_olap_duckdb(
    silver_path: Path | None = None,
    duckdb_path: Path | None = None,
) -> dict:
    """Refresh an analytical DuckDB view/table over the Silver Parquet file."""
    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError("OLAP refresh requires duckdb. Install it with `pip install duckdb`.") from exc

    source = Path(silver_path) if silver_path is not None else _project_root() / "storage" / "silver" / "cleansed_profiles.parquet"
    target = Path(duckdb_path) if duckdb_path is not None else _project_root() / "storage" / "olap" / "ld_analytics.duckdb"
    if not source.exists():
        raise FileNotFoundError(f"Silver Parquet file not found: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(target))
    try:
        parquet_literal = str(source.resolve()).replace("'", "''")
        con.execute(f"CREATE OR REPLACE VIEW cleansed_profiles AS SELECT * FROM read_parquet('{parquet_literal}')")
        con.execute("CREATE OR REPLACE TABLE cohort_summary AS SELECT track, COUNT(*) AS employee_count FROM cleansed_profiles GROUP BY track ORDER BY track")
        total = con.execute("SELECT COUNT(*) FROM cleansed_profiles").fetchone()[0]
        by_track = {str(track): int(count) for track, count in con.execute("SELECT track, employee_count FROM cohort_summary").fetchall()}
        return {"total_profiles": int(total), "by_track": by_track, "silver_path": str(source), "duckdb_path": str(target)}
    finally:
        con.close()


def write_oltp_records(
    gate_results: list[QualityGateResult],
    db_path: Path | None = None,
) -> None:
    """Persist passed employees and gate audit rows without disturbing peer tables."""
    path = Path(db_path) if db_path is not None else _project_root() / "storage" / "oltp" / "ld_operational.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS employees_active (
                employee_id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL,
                full_name TEXT NOT NULL,
                track TEXT NOT NULL,
                role_title TEXT NOT NULL,
                target_jd_id TEXT NOT NULL,
                target_jd_version TEXT,
                as_of_timestamp TEXT NOT NULL,
                profile_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS quality_gate_audit (
                record_id TEXT PRIMARY KEY,
                employee_id TEXT NOT NULL,
                status TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                checks_passed_json TEXT NOT NULL,
                failure_reasons_json TEXT NOT NULL,
                pii_fields_masked_json TEXT NOT NULL,
                quarantine_path TEXT,
                details_json TEXT NOT NULL
            );
        """)
        now = datetime.now(timezone.utc).isoformat()
        for result in gate_results:
            status = result.status.value if hasattr(result.status, "value") else str(result.status)
            connection.execute("""INSERT INTO quality_gate_audit
                (record_id, employee_id, status, checked_at, checks_passed_json,
                 failure_reasons_json, pii_fields_masked_json, quarantine_path, details_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(record_id) DO UPDATE SET employee_id=excluded.employee_id,
                status=excluded.status, checked_at=excluded.checked_at,
                checks_passed_json=excluded.checks_passed_json,
                failure_reasons_json=excluded.failure_reasons_json,
                pii_fields_masked_json=excluded.pii_fields_masked_json,
                quarantine_path=excluded.quarantine_path, details_json=excluded.details_json""",
                (result.record_id, result.employee_id, status, result.checked_at.isoformat(),
                 json.dumps(result.checks_passed), json.dumps(result.failure_reasons),
                 json.dumps(result.pii_fields_masked), result.quarantine_path,
                 json.dumps({"record_id": result.record_id, "employee_id": result.employee_id,
                             "status": status, "checked_at": result.checked_at.isoformat(),
                             "checks_passed": result.checks_passed,
                             "failure_reasons": result.failure_reasons,
                             "pii_fields_masked": result.pii_fields_masked,
                             "quarantine_path": result.quarantine_path})))
            profile = result.cleaned_profile
            if status != QualityStatus.QUARANTINED.value and profile is not None:
                payload = profile.model_dump(mode="json")
                connection.execute("""INSERT INTO employees_active
                    (employee_id, record_id, full_name, track, role_title, target_jd_id,
                     target_jd_version, as_of_timestamp, profile_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(employee_id) DO UPDATE SET record_id=excluded.record_id,
                    full_name=excluded.full_name, track=excluded.track, role_title=excluded.role_title,
                    target_jd_id=excluded.target_jd_id, target_jd_version=excluded.target_jd_version,
                    as_of_timestamp=excluded.as_of_timestamp, profile_json=excluded.profile_json,
                    updated_at=excluded.updated_at""",
                    (profile.employee_id, profile.record_id, profile.full_name,
                     profile.track.value if hasattr(profile.track, "value") else str(profile.track),
                     profile.role_title, profile.target_jd_id, profile.target_jd_version,
                     profile.as_of_timestamp.isoformat(), json.dumps(payload, sort_keys=True), now))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
