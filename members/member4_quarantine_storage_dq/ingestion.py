"""Retry-safe orchestration for Member 4's ingestion and quality-gate stage."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

from contracts.schemas import (
    AuditLogEntry, EmployeeProfile, GovernanceRole, QualityGateResult,
    QualityStatus,
)
from .quality_gates import evaluate_quality_gate
from .storage_layers import (
    refresh_olap_duckdb, write_bronze, write_oltp_records,
    write_silver_parquet,
)

T = TypeVar("T")


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _retry(operation: Callable[[], T], *, attempts: int = 3,
           delay_seconds: float = 0.1) -> tuple[T, int]:
    """Retry transient stage errors up to three total attempts."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return operation(), attempt
        except Exception as exc:
            last_error = exc
            if attempt < attempts and delay_seconds:
                time.sleep(delay_seconds * attempt)
    assert last_error is not None
    raise last_error


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _records_from_profile_file(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        # Batch files may wrap profiles under a named collection.
        for key in ("profiles", "employees", "records", "cohort_records", "malformed_records"):
            if isinstance(payload.get(key), list):
                return payload[key]
        # A single profile record.
        if "record_id" in payload and "employee_id" in payload:
            return [payload]
    raise ValueError("Profile JSON must contain a profile object or a list of profiles")


def _load_jd_catalogue(path: Path) -> dict[str, dict]:
    payload = _read_json(path)
    entries = payload.get("job_descriptions", []) if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        raise ValueError("job_descriptions.json must contain a job_descriptions list")
    # The quality gate supports a JD-ID keyed mapping. Keep version in each entry.
    return {
        f"{item.get('jd_id')}::{item.get('version')}": item
        for item in entries if isinstance(item, dict)
    }


def _load_schedule_ids(path: Path) -> set[str]:
    payload = _read_json(path)
    if isinstance(payload, dict):
        for key in ("schedules", "schedule_feeds", "records", "employees"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
    if not isinstance(payload, list):
        raise ValueError("HRMS schedule feed must contain a list of schedule records")
    return {
        str(item["employee_id"]) for item in payload
        if isinstance(item, dict) and item.get("employee_id")
    }


def _append_audit(entries: list[AuditLogEntry], audit_path: Path) -> None:
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(entry.model_dump_json() + "\n")


def run_ingestion_pipeline(data_dir: Path | None = None) -> dict:
    """Ingest profiles, apply gates, and persist accepted/quarantined outcomes.

    The function deliberately keeps raw source records in Bronze, while only
    scrubbed profiles that pass all quality checks are sent to Silver/OLAP.
    """
    root = Path(data_dir) if data_dir is not None else _project_root() / "data"
    profiles_dir = root / "profiles"
    catalogue_path = root / "catalogues" / "job_descriptions.json"
    schedule_path = root / "schedules" / "hrms_schedule_feeds.json"
    storage_root = root.parent / "storage"
    quarantine_dir = storage_root / "quarantine"

    required = [catalogue_path, schedule_path]
    missing = [str(path) for path in required if not path.exists()]
    if not profiles_dir.exists():
        missing.append(str(profiles_dir))
    if missing:
        raise FileNotFoundError("Required ingestion input(s) not found: " + ", ".join(missing))

    audit_entries: list[AuditLogEntry] = []
    stage_attempts: dict[str, int] = {}
    all_gate_results: list[QualityGateResult] = []
    passed_profiles: list[EmployeeProfile] = []
    quarantined: list[QualityGateResult] = []
    source_files = sorted(profiles_dir.glob("*.json"))
    if not source_files:
        raise FileNotFoundError(f"No profile JSON files found in {profiles_dir}")

    def audit(stage: str, action: str, record_id: str, status: str,
              details: dict | None = None) -> None:
        audit_entries.append(AuditLogEntry(
            log_id=str(uuid.uuid4()),
            timestamp=datetime.now(timezone.utc),
            stage=stage,
            actor_role=GovernanceRole.LD_PARTNER,
            action=action,
            record_id=record_id,
            status=status,
            details=details or {},
        ))

    # Stage 1: read source data and preserve the untouched input in Bronze.
    raw_batches: list[tuple[str, list[dict]]] = []
    profiles: list[EmployeeProfile] = []
    seen_record_ids: set[str] = set()
    for source_path in source_files:
        raw_payload = _read_json(source_path)
        raw_records = _records_from_profile_file(raw_payload)
        raw_batches.append((source_path.stem, raw_records))
        for raw in raw_records:
            profile = EmployeeProfile.model_validate(raw)
            # Cohort files and individual case files can overlap. Process a
            # record only once, preserving first-seen source ordering.
            if profile.record_id not in seen_record_ids:
                seen_record_ids.add(profile.record_id)
                profiles.append(profile)

    for source_name, raw_records in raw_batches:
        _, attempts = _retry(lambda r=raw_records, n=source_name:
                             write_bronze(r, n, storage_root / "bronze"))
        stage_attempts[f"bronze:{source_name}"] = attempts
        audit("BRONZE_INGESTION", "WRITE_RAW_BATCH", source_name, "SUCCESS",
              {"record_count": len(raw_records), "attempts": attempts})

    active_jds, jd_attempts = _retry(lambda: _load_jd_catalogue(catalogue_path))
    schedule_ids, schedule_attempts = _retry(lambda: _load_schedule_ids(schedule_path))
    stage_attempts["load_catalogues_and_schedules"] = max(jd_attempts, schedule_attempts)
    audit("SOURCE_CONNECTORS", "LOAD_JD_AND_SCHEDULE_FEEDS", "CATALOGUES",
          "SUCCESS", {"active_jd_versions": len(active_jds),
                      "schedule_employee_count": len(schedule_ids),
                      "attempts": stage_attempts["load_catalogues_and_schedules"]})

    # Stage 2: deterministic quality gates; quarantine records never enter Silver.
    for profile in profiles:
        result, attempts = _retry(lambda p=profile: evaluate_quality_gate(
            p, active_jds, schedule_ids, quarantine_dir=quarantine_dir
        ))
        stage_attempts[f"quality_gate:{profile.record_id}"] = attempts
        all_gate_results.append(result)
        if result.status == QualityStatus.QUARANTINED:
            quarantined.append(result)
        elif result.cleaned_profile is not None:
            passed_profiles.append(result.cleaned_profile)
        audit("QUALITY_GATES", "EVALUATE_PROFILE", profile.record_id,
              result.status.value,
              {"employee_id": profile.employee_id,
               "checks_passed": result.checks_passed,
               "failure_reasons": result.failure_reasons,
               "pii_fields_masked": result.pii_fields_masked,
               "attempts": attempts})

    # Stage 3: Silver, OLAP and OLTP. Silver is not written if no profile passed.
    silver_path = None
    olap_summary: dict = {"total_profiles": 0, "by_track": {}}
    if passed_profiles:
        silver_path, attempts = _retry(lambda: write_silver_parquet(
            passed_profiles, storage_root / "silver" / "cleansed_profiles.parquet"
        ))
        stage_attempts["silver_parquet"] = attempts
        olap_summary, attempts = _retry(lambda: refresh_olap_duckdb(
            silver_path, storage_root / "olap" / "ld_analytics.duckdb"
        ))
        stage_attempts["olap_duckdb"] = attempts
    _, attempts = _retry(lambda: write_oltp_records(
        all_gate_results, storage_root / "oltp" / "ld_operational.db"
    ))
    stage_attempts["oltp_sqlite"] = attempts

    audit("SILVER_STORAGE", "WRITE_VALIDATED_PROFILES",
          "CLEansed_PROFILES", "SUCCESS" if passed_profiles else "SKIPPED",
          {"profile_count": len(passed_profiles),
           "path": str(silver_path) if silver_path else None,
           "attempts": stage_attempts.get("silver_parquet", 0)})
    audit("OLAP_STORAGE", "REFRESH_COHORT_ANALYTICS", "COHORT_SUMMARY",
          "SUCCESS" if passed_profiles else "SKIPPED", olap_summary)
    audit("OLTP_STORAGE", "UPSERT_EMPLOYEES_AND_GATE_AUDIT", "QUALITY_GATE_AUDIT",
          "SUCCESS", {"gate_result_count": len(all_gate_results), "attempts": attempts})

    audit_path = storage_root / "ops" / "ingestion_audit.jsonl"
    _append_audit(audit_entries, audit_path)

    summary = {
        "total_profiles": len(profiles),
        "passed_count": len(passed_profiles),
        "quarantined_count": len(quarantined),
        "pii_masked_count": sum(bool(r.pii_fields_masked) for r in all_gate_results),
        "bronze_batches": len(raw_batches),
        "silver_path": str(silver_path) if silver_path else None,
        "olap": olap_summary,
        "oltp_path": str(storage_root / "oltp" / "ld_operational.db"),
        "quarantine_dir": str(quarantine_dir),
        "audit_log_path": str(audit_path),
        "stage_attempts": stage_attempts,
        "audit_entries_written": len(audit_entries),
    }
    return {"passed": passed_profiles, "quarantined": quarantined, "summary": summary}
