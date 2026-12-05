import json
from pathlib import Path

import pytest
from contracts.schemas import EmployeeProfile, QualityStatus
from members.member4_quarantine_storage_dq.quality_gates import evaluate_quality_gate


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def catalogue():
    data = json.loads((ROOT / "data/catalogues/job_descriptions.json").read_text())
    return {"job_descriptions": data["job_descriptions"]}


@pytest.fixture
def schedule_ids():
    data = json.loads((ROOT / "data/schedules/hrms_schedule_feeds.json").read_text())
    feeds = data.get("schedule_feeds", data if isinstance(data, list) else [])
    return {item["employee_id"] for item in feeds}


def load_profiles(path, key=None):
    data = json.loads(path.read_text())
    if key is None:
        records = [data]
    else:
        records = data[key]
    return [EmployeeProfile.model_validate(item) for item in records]


def test_actual_case4_records_are_quarantined_and_masked(catalogue, schedule_ids, tmp_path):
    path = ROOT / "data/profiles/case4_malformed_quarantine.json"
    profiles = load_profiles(path, "malformed_records")

    results = [
        evaluate_quality_gate(p, catalogue, schedule_ids, tmp_path)
        for p in profiles
    ]

    assert [r.record_id for r in results] == ["REC-4001", "REC-4002", "REC-4003"]
    assert all(r.status == QualityStatus.QUARANTINED for r in results)
    assert all(r.cleaned_profile is None for r in results)

    rec4001 = json.loads((tmp_path / "REC-4001.json").read_text())
    serialized = json.dumps(rec4001)
    for token in (
        "[MASKED_AADHAAR]",
        "[MASKED_PAN]",
        "[MASKED_PHONE]",
        "[MASKED_EMAIL]",
    ):
        assert token in serialized

    assert "4821-9302-1184" not in serialized
    assert "ABCDE1234F" not in serialized
    assert "vikram.personal99@gmail.com" not in serialized


def test_actual_valid_cases_pass(catalogue, schedule_ids, tmp_path):
    profiles = []
    for filename in (
        "case1_newhire_onboarding.json",
        "case2_internal_promotion.json",
        "case3_workstack_poc_shift.json",
    ):
        profiles.extend(load_profiles(ROOT / "data/profiles" / filename))

    profiles.extend(
        load_profiles(ROOT / "data/profiles" / "batch_cohort.json", "cohort_records")
    )

    results = [
        evaluate_quality_gate(p, catalogue, schedule_ids, tmp_path)
        for p in profiles
    ]
    assert len(results) == 6
    assert all(r.status in (QualityStatus.PASSED, QualityStatus.PASSED_WITH_MASKING) for r in results)
    assert all(r.cleaned_profile is not None for r in results)


def test_missing_schedule_is_reported(catalogue, tmp_path):
    profile = EmployeeProfile(
        record_id="REC-NOSCHEDULE",
        employee_id="EMP-NO-SCHEDULE",
        full_name="Test",
        track="new_hire_onboarding",
        role_title="Engineer",
        target_jd_id="JD-DE-L2",
        target_jd_version="v2026.1",
        as_of_timestamp="2026-11-24T09:30:00+05:30",
        skills={"python": 3.0},
    )
    result = evaluate_quality_gate(profile, catalogue, set(), tmp_path)
    assert result.status == QualityStatus.QUARANTINED
    assert "SCHEDULE_FEED_PRESENT" in result.failure_reasons
    assert result.cleaned_profile is None
