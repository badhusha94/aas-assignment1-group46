"""Baseline validation tests for shared Pydantic contracts and synthetic datasets."""

import json
from pathlib import Path

from contracts.schemas import (
    EmployeeProfile,
    LearningModule,
    ScheduleDisruptionEvent,
    ScheduleFeed,
)

ROOT = Path(__file__).resolve().parent.parent


def test_flagship_cases_parse_cleanly():
    for fname in [
        "case1_newhire_onboarding.json",
        "case2_internal_promotion.json",
        "case3_workstack_poc_shift.json",
    ]:
        data = json.loads((ROOT / "data" / "profiles" / fname).read_text())
        profile = EmployeeProfile(**data)
        assert profile.pii_consent_granted is True
        assert profile.target_jd_version == "v2026.1"


def test_case4_malformed_records_present():
    data = json.loads((ROOT / "data" / "profiles" / "case4_malformed_quarantine.json").read_text())
    records = data["malformed_records"]
    assert len(records) == 3
    parsed = [EmployeeProfile(**r) for r in records]
    assert parsed[0].target_jd_version is None
    assert "4821-9302-1184" in parsed[0].resume_summary
    assert parsed[1].target_jd_version == "v2024.0-DEPRECATED"
    assert parsed[2].pii_consent_granted is False


def test_learning_modules_and_prerequisite_dag_acyclic():
    data = json.loads((ROOT / "data" / "catalogues" / "learning_modules.json").read_text())
    modules = [LearningModule(**m) for m in data["learning_modules"]]
    ids = {m.module_id for m in modules}
    for m in modules:
        for pre in m.prerequisites:
            assert pre in ids, f"Missing prerequisite {pre} for {m.module_id}"
            assert pre != m.module_id


def test_schedules_and_disruption_events_valid():
    feeds = json.loads((ROOT / "data" / "schedules" / "hrms_schedule_feeds.json").read_text())
    parsed_feeds = [ScheduleFeed(**f) for f in feeds["schedule_feeds"]]
    assert len(parsed_feeds) >= 6

    events = json.loads((ROOT / "data" / "schedules" / "schedule_disruption_events.json").read_text())
    parsed_events = [ScheduleDisruptionEvent(**e) for e in events["disruption_events"]]
    assert len(parsed_events) == 3
    assert parsed_events[0].new_weekly_learning_hours == 1.5


def test_adhoc_docs_exist():
    adhoc_dir = ROOT / "data" / "adhoc_docs"
    files = list(adhoc_dir.iterdir())
    assert len(files) >= 3


def test_extra_test_data_files_valid():
    extra_dir = ROOT / "data" / "extra_test_cases"
    for fname in [
        "newhire_cloud_ops_emp6001.json",
        "promotion_mlops_lead_emp6002.json",
        "poc_rag_benchmark_emp6003.json",
    ]:
        data = json.loads((extra_dir / fname).read_text())
        profile = EmployeeProfile(**data)
        assert profile.pii_consent_granted is True

    malformed = json.loads((extra_dir / "malformed_edge_cases.json").read_text())
    m_prof = EmployeeProfile(**malformed["malformed_records"][0])
    assert m_prof.pii_consent_granted is False

