"""Unified Offline (Parquet) + Online (SQLite OLTP) Feature Store with parity verification."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from contracts.schemas import FeatureVector, JourneyTrack

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OFFLINE_PATH = REPO_ROOT / "storage" / "silver" / "offline_features.parquet"
DEFAULT_ONLINE_DB_PATH = REPO_ROOT / "storage" / "oltp" / "ld_operational.db"

NUMERIC_FEATURE_FIELDS = [
    "jd_skill_match_score",
    "critical_skill_gap_count",
    "interview_or_appraisal_gap_severity",
    "week1_unsaid_delta_score",
    "promotion_readiness_gap",
    "workstack_delta_score",
    "ramp_up_urgency_score",
    "weekly_available_hours",
    "upcoming_high_load_days",
]

_PARQUET_SCHEMA = pa.schema(
    [
        ("employee_id", pa.string()),
        ("track", pa.string()),
        ("feature_version", pa.string()),
        ("as_of_timestamp", pa.string()),
        ("jd_skill_match_score", pa.float64()),
        ("critical_skill_gap_count", pa.int64()),
        ("interview_or_appraisal_gap_severity", pa.float64()),
        ("week1_unsaid_delta_score", pa.float64()),
        ("promotion_readiness_gap", pa.float64()),
        ("workstack_delta_score", pa.float64()),
        ("ramp_up_urgency_score", pa.float64()),
        ("weekly_available_hours", pa.float64()),
        ("upcoming_high_load_days", pa.int64()),
        ("excluded_future_outcome_fields", pa.list_(pa.string())),
        ("fairness_neutralized_fields", pa.list_(pa.string())),
        ("missing_skills", pa.list_(pa.string())),
    ]
)


def _vector_to_record(vec: FeatureVector) -> dict:
    return {
        "employee_id": vec.employee_id,
        "track": vec.track.value,
        "feature_version": vec.feature_version,
        "as_of_timestamp": vec.as_of_timestamp.isoformat(),
        "jd_skill_match_score": float(vec.jd_skill_match_score),
        "critical_skill_gap_count": int(vec.critical_skill_gap_count),
        "interview_or_appraisal_gap_severity": float(
            vec.interview_or_appraisal_gap_severity
        ),
        "week1_unsaid_delta_score": float(vec.week1_unsaid_delta_score),
        "promotion_readiness_gap": float(vec.promotion_readiness_gap),
        "workstack_delta_score": float(vec.workstack_delta_score),
        "ramp_up_urgency_score": float(vec.ramp_up_urgency_score),
        "weekly_available_hours": float(vec.weekly_available_hours),
        "upcoming_high_load_days": int(vec.upcoming_high_load_days),
        "excluded_future_outcome_fields": list(vec.excluded_future_outcome_fields),
        "fairness_neutralized_fields": list(vec.fairness_neutralized_fields),
        "missing_skills": list(vec.missing_skills),
    }


def _ensure_online_table(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(online_features)").fetchall()}
    if cols and "track" not in cols:
        conn.execute("DROP TABLE online_features")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS online_features (
            employee_id TEXT PRIMARY KEY,
            track TEXT NOT NULL,
            feature_version TEXT NOT NULL,
            as_of_timestamp TEXT NOT NULL,
            jd_skill_match_score REAL NOT NULL,
            critical_skill_gap_count INTEGER NOT NULL,
            interview_or_appraisal_gap_severity REAL NOT NULL,
            week1_unsaid_delta_score REAL NOT NULL,
            promotion_readiness_gap REAL NOT NULL,
            workstack_delta_score REAL NOT NULL,
            ramp_up_urgency_score REAL NOT NULL,
            weekly_available_hours REAL NOT NULL,
            upcoming_high_load_days INTEGER NOT NULL,
            excluded_future_outcome_fields TEXT NOT NULL,
            fairness_neutralized_fields TEXT NOT NULL,
            missing_skills TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def materialize_offline_features(
    vectors: list[FeatureVector],
    output_path: Path | None = None,
) -> Path:
    """Persist feature vectors to the Offline Silver Parquet store."""
    target_path = Path(output_path) if output_path is not None else DEFAULT_OFFLINE_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    records = [_vector_to_record(v) for v in vectors]
    table = pa.Table.from_pylist(records, schema=_PARQUET_SCHEMA)
    pq.write_table(table, target_path)
    return target_path


def write_online_features(
    vectors: list[FeatureVector],
    db_path: Path | None = None,
) -> None:
    """Upsert feature vectors into the Online SQLite OLTP operational store."""
    target_db = Path(db_path) if db_path is not None else DEFAULT_ONLINE_DB_PATH
    target_db.parent.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(target_db) as conn:
        _ensure_online_table(conn)
        for vec in vectors:
            rec = _vector_to_record(vec)
            conn.execute(
                """
                INSERT OR REPLACE INTO online_features (
                    employee_id,
                    track,
                    feature_version,
                    as_of_timestamp,
                    jd_skill_match_score,
                    critical_skill_gap_count,
                    interview_or_appraisal_gap_severity,
                    week1_unsaid_delta_score,
                    promotion_readiness_gap,
                    workstack_delta_score,
                    ramp_up_urgency_score,
                    weekly_available_hours,
                    upcoming_high_load_days,
                    excluded_future_outcome_fields,
                    fairness_neutralized_fields,
                    missing_skills,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["employee_id"],
                    rec["track"],
                    rec["feature_version"],
                    rec["as_of_timestamp"],
                    rec["jd_skill_match_score"],
                    rec["critical_skill_gap_count"],
                    rec["interview_or_appraisal_gap_severity"],
                    rec["week1_unsaid_delta_score"],
                    rec["promotion_readiness_gap"],
                    rec["workstack_delta_score"],
                    rec["ramp_up_urgency_score"],
                    rec["weekly_available_hours"],
                    rec["upcoming_high_load_days"],
                    json.dumps(rec["excluded_future_outcome_fields"]),
                    json.dumps(rec["fairness_neutralized_fields"]),
                    json.dumps(rec["missing_skills"]),
                    now_iso,
                ),
            )
        conn.commit()


def get_online_features(
    employee_id: str,
    db_path: Path | None = None,
) -> FeatureVector:
    """Fetch a single employee's FeatureVector from the Online SQLite OLTP store."""
    target_db = Path(db_path) if db_path is not None else DEFAULT_ONLINE_DB_PATH
    if not target_db.exists():
        raise FileNotFoundError(f"Online feature DB not found at {target_db}")

    with sqlite3.connect(target_db) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM online_features WHERE employee_id = ?",
            (employee_id,),
        ).fetchone()

    if row is None:
        raise KeyError(f"Online features not found for employee_id={employee_id}")

    return FeatureVector(
        employee_id=row["employee_id"],
        track=JourneyTrack(row["track"]),
        feature_version=row["feature_version"],
        as_of_timestamp=datetime.fromisoformat(row["as_of_timestamp"]),
        jd_skill_match_score=float(row["jd_skill_match_score"]),
        critical_skill_gap_count=int(row["critical_skill_gap_count"]),
        interview_or_appraisal_gap_severity=float(
            row["interview_or_appraisal_gap_severity"]
        ),
        week1_unsaid_delta_score=float(row["week1_unsaid_delta_score"]),
        promotion_readiness_gap=float(row["promotion_readiness_gap"]),
        workstack_delta_score=float(row["workstack_delta_score"]),
        ramp_up_urgency_score=float(row["ramp_up_urgency_score"]),
        weekly_available_hours=float(row["weekly_available_hours"]),
        upcoming_high_load_days=int(row["upcoming_high_load_days"]),
        excluded_future_outcome_fields=json.loads(
            row["excluded_future_outcome_fields"]
        ),
        fairness_neutralized_fields=json.loads(row["fairness_neutralized_fields"]),
        missing_skills=json.loads(row["missing_skills"]),
    )


def verify_offline_online_parity(
    employee_id: str,
    offline_path: Path | None = None,
    online_db_path: Path | None = None,
) -> dict:
    """Compare offline Parquet and online SQLite feature values for zero training-serving skew."""
    target_offline = (
        Path(offline_path) if offline_path is not None else DEFAULT_OFFLINE_PATH
    )
    if not target_offline.exists():
        raise FileNotFoundError(f"Offline feature Parquet not found at {target_offline}")

    df = pd.read_parquet(target_offline)
    emp_df = df[df["employee_id"] == employee_id]
    if emp_df.empty:
        raise KeyError(f"Offline features not found for employee_id={employee_id}")

    offline_row = emp_df.sort_values("as_of_timestamp").iloc[-1]
    online_vec = get_online_features(employee_id, db_path=online_db_path)

    diffs = [
        abs(float(offline_row[field]) - float(getattr(online_vec, field)))
        for field in NUMERIC_FEATURE_FIELDS
    ]
    max_abs_diff = max(diffs) if diffs else 0.0

    return {
        "employee_id": employee_id,
        "max_abs_diff": float(max_abs_diff),
        "skew_detected": bool(max_abs_diff >= 1e-6),
        "checked_fields": list(NUMERIC_FEATURE_FIELDS),
    }
