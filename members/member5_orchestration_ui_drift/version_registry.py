"""Version & Lineage Registry with SHA-256 dataset hashing and SQLite OLTP plan rollback."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import LearningPlan

DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_REGISTRY_PATH = REPO_ROOT / "storage" / "ops" / "version_registry.json"
DEFAULT_OLTP_DB_PATH = REPO_ROOT / "storage" / "oltp" / "ld_operational.db"


def compute_dataset_checksums(data_dir: Path | None = None) -> dict[str, str]:
    """Compute deterministic SHA-256 checksums for all dataset files under data/."""
    target_dir = data_dir or DEFAULT_DATA_DIR
    checksums: dict[str, str] = {}
    for file_path in sorted(target_dir.rglob("*")):
        if file_path.is_file() and file_path.suffix.lower() in {".json", ".md", ".txt", ".csv"}:
            rel_key = file_path.relative_to(target_dir).as_posix()
            checksums[rel_key] = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return checksums


def record_lineage_snapshot(
    run_id: str,
    dataset_hashes: dict[str, str],
    feature_version: str = "v1.0.0",
    scoring_rule_version: str = "v1.0.0",
    plan_versions: dict[str, int] | None = None,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Append a reproducible lineage snapshot to storage/ops/version_registry.json."""
    target_path = registry_path or DEFAULT_REGISTRY_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists():
        existing = json.loads(target_path.read_text(encoding="utf-8"))
        snapshots: list[dict[str, Any]] = existing.get("snapshots", [])
    else:
        snapshots = []

    bundle_digest = hashlib.sha256(
        json.dumps(
            {
                "dataset_hashes": dataset_hashes,
                "feature_version": feature_version,
                "scoring_rule_version": scoring_rule_version,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    entry: dict[str, Any] = {
        "run_id": run_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "bundle_sha256": bundle_digest,
        "feature_version": feature_version,
        "scoring_rule_version": scoring_rule_version,
        "plan_versions": plan_versions or {},
        "dataset_hashes": dataset_hashes,
    }
    snapshots.append(entry)
    target_path.write_text(json.dumps({"snapshots": snapshots}, indent=2), encoding="utf-8")
    return entry


def get_lineage_history(registry_path: Path | None = None) -> list[dict[str, Any]]:
    """Return all recorded lineage snapshots."""
    target_path = registry_path or DEFAULT_REGISTRY_PATH
    if not target_path.exists():
        return []
    payload = json.loads(target_path.read_text(encoding="utf-8"))
    return list(payload.get("snapshots", []))


def _ensure_plans_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS learning_plans (
            employee_id TEXT NOT NULL,
            plan_version INTEGER NOT NULL,
            plan_id TEXT NOT NULL,
            track TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            PRIMARY KEY (employee_id, plan_version)
        )
        """
    )


def save_plan_version(
    plan: LearningPlan,
    db_path: Path | None = None,
    is_active: bool = True,
) -> None:
    """Persist a versioned LearningPlan into the SQLite OLTP store."""
    target_db = db_path or DEFAULT_OLTP_DB_PATH
    target_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target_db) as conn:
        _ensure_plans_table(conn)
        if is_active:
            conn.execute(
                "UPDATE learning_plans SET is_active = 0 WHERE employee_id = ?",
                (plan.employee_id,),
            )
        conn.execute(
            """
            INSERT OR REPLACE INTO learning_plans
            (employee_id, plan_version, plan_id, track, is_active, created_at, plan_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan.employee_id,
                plan.plan_version,
                plan.plan_id,
                plan.track.value,
                1 if is_active else 0,
                plan.generated_at.isoformat(),
                plan.model_dump_json(),
            ),
        )
        conn.commit()


def get_active_plan(employee_id: str, db_path: Path | None = None) -> LearningPlan | None:
    """Fetch the currently active LearningPlan for an employee from SQLite OLTP."""
    target_db = db_path or DEFAULT_OLTP_DB_PATH
    if not target_db.exists():
        return None
    with sqlite3.connect(target_db) as conn:
        _ensure_plans_table(conn)
        row = conn.execute(
            """
            SELECT plan_json FROM learning_plans
            WHERE employee_id = ? AND is_active = 1
            ORDER BY plan_version DESC LIMIT 1
            """,
            (employee_id,),
        ).fetchone()
        if not row:
            return None
        return LearningPlan.model_validate_json(row[0])


def rollback_plan(
    employee_id: str,
    target_version: int,
    db_path: Path | None = None,
) -> LearningPlan:
    """Roll back active LearningPlan in SQLite OLTP to a historical version (e.g. v2 -> v1)."""
    target_db = db_path or DEFAULT_OLTP_DB_PATH
    if not target_db.exists():
        raise FileNotFoundError(f"OLTP database not found at {target_db}")

    with sqlite3.connect(target_db) as conn:
        _ensure_plans_table(conn)
        row = conn.execute(
            "SELECT plan_json FROM learning_plans WHERE employee_id = ? AND plan_version = ?",
            (employee_id, target_version),
        ).fetchone()
        if not row:
            raise ValueError(
                f"No stored plan found for employee_id={employee_id}, plan_version={target_version}"
            )
        conn.execute(
            "UPDATE learning_plans SET is_active = 0 WHERE employee_id = ?",
            (employee_id,),
        )
        conn.execute(
            "UPDATE learning_plans SET is_active = 1 WHERE employee_id = ? AND plan_version = ?",
            (employee_id, target_version),
        )
        conn.commit()
        return LearningPlan.model_validate_json(row[0])
