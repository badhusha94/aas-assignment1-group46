"""Acceptance tests for Member 4: quarantine, storage, RBAC and ingestion."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from contracts.schemas import EmployeeProfile, GovernanceRole, QualityStatus
from members.member4_quarantine_storage_dq.pii_scrubber import (
    scrub_profile_pii,
    scrub_text,
)
from members.member4_quarantine_storage_dq.rbac_policy import filter_for_role
from members.member4_quarantine_storage_dq.quality_gates import evaluate_quality_gate
from members.member4_quarantine_storage_dq import ingestion
from members.member4_quarantine_storage_dq.storage_layers import (
    write_bronze,
    write_oltp_records,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _load_case4_profiles():
    payload = _read_json(DATA_DIR / "profiles" / "case4_malformed_quarantine.json")
    return [EmployeeProfile.model_validate(item) for item in payload["malformed_records"]]


def _load_reference_data():
    jd = _read_json(DATA_DIR / "catalogues" / "job_descriptions.json")
    schedules = _read_json(DATA_DIR / "schedules" / "hrms_schedule_feeds.json")
    jd_map = {
        f'{item["jd_id"]}::{item["version"]}': item
        for item in jd["job_descriptions"]
    }
    schedule_ids = {item["employee_id"] for item in schedules["schedule_feeds"]}
    return jd_map, schedule_ids


def test_scrub_text_masks_all_supported_pii():
    text = "Aadhaar 4821-9302-1184 PAN ABCDE1234F email a@b.com phone +91-9845012345"
    cleaned, types = scrub_text(text)
    assert "[MASKED_AADHAAR]" in cleaned
    assert "[MASKED_PAN]" in cleaned
    assert "[MASKED_EMAIL]" in cleaned
    assert "[MASKED_PHONE]" in cleaned
    assert types == ["AADHAAR", "EMAIL", "PAN", "PHONE"]
    assert "4821-9302-1184" not in cleaned


def test_profile_scrubbing_does_not_mutate_original():
    profile = _load_case4_profiles()[0]
    original = profile.resume_summary
    cleaned, types = scrub_profile_pii(profile)
    assert profile.resume_summary == original
    assert cleaned.resume_summary != original
    assert set(types) == {"AADHAAR", "EMAIL", "PAN", "PHONE"}


def test_employee_and_sme_rbac_remove_restricted_fields():
    payload = {
        "employee_id": "EMP-1",
        "feedback_360_notes": ["private feedback"],
        "interview_positives": ["positive"],
        "interview_gaps": ["gap"],
        "appraisal_ratings": [4.8],
        "approved_leave_days": 12,
        "rotational_shift_flag": True,
        "raw_metadata": {"future_salary": 100},
    }
    employee_view = filter_for_role(payload, GovernanceRole.EMPLOYEE)
    sme_view = filter_for_role(payload, GovernanceRole.SME_ASSESSOR)
    assert "feedback_360_notes" not in employee_view
    assert "interview_positives" not in employee_view
    assert "appraisal_ratings" not in sme_view
    assert "approved_leave_days" not in sme_view
    assert "rotational_shift_flag" not in sme_view
    assert payload["feedback_360_notes"] == ["private feedback"]  # no mutation


def test_ld_partner_redacts_name_and_manager_removes_future_metadata():
    payload = {
        "employee_id": "EMP-42",
        "full_name": "Example Person",
        "appraisal_ratings": [5],
        "email": "person@example.com",
        "raw_metadata": {"future_salary": 1, "source": "hrms"},
    }
    ld_view = filter_for_role(payload, GovernanceRole.LD_PARTNER)
    manager_view = filter_for_role(payload, GovernanceRole.MANAGER)
    assert ld_view["full_name"] == "REDACTED_EMP-42"
    assert "appraisal_ratings" not in ld_view
    assert "email" not in manager_view
    assert "future_salary" not in manager_view["raw_metadata"]
    assert manager_view["raw_metadata"]["source"] == "hrms"


def test_case4_records_are_quarantined_and_pii_is_masked(tmp_path):
    active_jds, schedule_ids = _load_reference_data()
    results = [
        evaluate_quality_gate(p, active_jds, schedule_ids, quarantine_dir=tmp_path)
        for p in _load_case4_profiles()
    ]
    assert {r.record_id for r in results} == {"REC-4001", "REC-4002", "REC-4003"}
    assert all(r.status == QualityStatus.QUARANTINED for r in results)
    assert all(r.cleaned_profile is None for r in results)

    rec4001 = json.loads((tmp_path / "REC-4001.json").read_text(encoding="utf-8"))
    serialized = json.dumps(rec4001)
    for token in ("[MASKED_AADHAAR]", "[MASKED_PAN]", "[MASKED_PHONE]", "[MASKED_EMAIL]"):
        assert token in serialized
    for raw_value in ("4821-9302-1184", "ABCDE1234F", "9845012345", "vikram.personal99@gmail.com"):
        assert raw_value not in serialized


def test_bronze_writes_checksum_and_preserves_existing_batch(tmp_path):
    records = [{"record_id": "R-1", "text": "sample"}]
    first = write_bronze(records, "unit_test", tmp_path)
    first_bytes = first.read_bytes()
    second = write_bronze([{"record_id": "R-2"}], "unit_test", tmp_path)

    assert first.exists() and second.exists() and first != second
    assert first.read_bytes() == first_bytes  # append-only: earlier batch unchanged
    envelope = json.loads(first.read_text(encoding="utf-8"))
    expected = hashlib.sha256(
        json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert envelope["sha256"] == expected
    assert envelope["record_count"] == 1


def test_oltp_persistence_is_additive_and_audits_pass_and_quarantine(tmp_path):
    active_jds, schedule_ids = _load_reference_data()
    profiles = _load_case4_profiles()
    results = [
        evaluate_quality_gate(p, active_jds, schedule_ids, quarantine_dir=tmp_path / "q")
        for p in profiles
    ]
    db = tmp_path / "operational.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE online_features (employee_id TEXT PRIMARY KEY, feature_json TEXT)")
        con.execute("INSERT INTO online_features VALUES ('KEEP', '{}')")
    write_oltp_records(results, db)

    with sqlite3.connect(db) as con:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"online_features", "employees_active", "quality_gate_audit"} <= tables
        assert con.execute("SELECT COUNT(*) FROM online_features").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM quality_gate_audit").fetchone()[0] == 3
        assert con.execute("SELECT COUNT(*) FROM employees_active").fetchone()[0] == 0


def test_ingestion_routes_six_valid_and_three_quarantined_records(tmp_path, monkeypatch):
    # Isolate all generated files from the checked-in project data.
    test_data = tmp_path / "data"
    shutil.copytree(DATA_DIR, test_data)

    # Exercise the real Bronze and SQLite persistence. Stub only the optional
    # PyArrow and DuckDB engine calls so this acceptance test also runs in a
    # minimal environment without those optional packages installed.
    silver_written = {}

    def fake_silver(profiles, silver_path=None):
        silver_written["profiles"] = list(profiles)
        path = Path(silver_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test-only parquet placeholder", encoding="utf-8")
        return path

    def fake_olap(silver_path=None, duckdb_path=None):
        return {
            "total_profiles": len(silver_written["profiles"]),
            "by_track": {},
            "silver_path": str(silver_path),
            "duckdb_path": str(duckdb_path),
        }

    monkeypatch.setattr(ingestion, "write_silver_parquet", fake_silver)
    monkeypatch.setattr(ingestion, "refresh_olap_duckdb", fake_olap)

    result = ingestion.run_ingestion_pipeline(test_data)
    summary = result["summary"]

    assert summary["total_profiles"] == 9
    assert summary["passed_count"] == 6
    assert summary["quarantined_count"] == 3
    assert len(result["passed"]) == 6
    assert {item.record_id for item in result["quarantined"]} == {
        "REC-4001", "REC-4002", "REC-4003"
    }
    assert len(silver_written["profiles"]) == 6
    assert all(p.pii_consent_granted for p in result["passed"])
    assert len(list((tmp_path / "storage" / "bronze").glob("*.json"))) == 5
    assert (tmp_path / "storage" / "ops" / "ingestion_audit.jsonl").exists()

    with sqlite3.connect(tmp_path / "storage" / "oltp" / "ld_operational.db") as con:
        assert con.execute("SELECT COUNT(*) FROM quality_gate_audit").fetchone()[0] == 9
        assert con.execute("SELECT COUNT(*) FROM employees_active").fetchone()[0] == 6


def test_optional_storage_dependencies_fail_with_actionable_message(tmp_path):
    import importlib.util
    from members.member4_quarantine_storage_dq.storage_layers import (
        write_silver_parquet,
        refresh_olap_duckdb,
    )

    if importlib.util.find_spec("pyarrow") is None:
        profile = _load_case4_profiles()[0]
        with pytest.raises(RuntimeError, match="pyarrow"):
            write_silver_parquet([profile], tmp_path / "silver.parquet")

    if importlib.util.find_spec("duckdb") is None:
        with pytest.raises(RuntimeError, match="duckdb"):
            refresh_olap_duckdb(tmp_path / "missing.parquet", tmp_path / "olap.db")
