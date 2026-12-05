"""Acceptance and unit tests for Member 2: Case 2 + Unified Feature Store & Guards."""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from contracts.schemas import (
    EmployeeProfile,
    GovernanceRole,
    JourneyTrack,
    LearningPlan,
    ScheduleFeed,
    UnstructuredDoc,
)
from members.member2_promotion_feature_store.case2_e2e_demo import (
    _load_inputs,
    run_case2_e2e_demo,
)
from members.member2_promotion_feature_store.fairness_audit import (
    run_fairness_parity_check,
)
from members.member2_promotion_feature_store.feature_store import (
    get_online_features,
    materialize_offline_features,
    verify_offline_online_parity,
    write_online_features,
)
from members.member2_promotion_feature_store.feature_transforms import compute_features
from members.member2_promotion_feature_store.hitl_guard import validate_hitl_action
from members.member2_promotion_feature_store.leakage_guard import strip_future_leakage

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"


def test_scenario1_zero_training_serving_skew(tmp_path: Path):
    """EMP-1001, EMP-2042, EMP-3088 have < 1e-6 diff between Offline Parquet and Online SQLite."""
    profiles, jds_by_id, schedules_by_emp, _, reconciled_docs = _load_inputs(DATA_DIR)
    flagship_ids = {"EMP-1001", "EMP-2042", "EMP-3088"}
    vectors = [
        compute_features(
            profile=p,
            target_jd=jds_by_id[p.target_jd_id],
            schedule=schedules_by_emp[p.employee_id],
            reconciled_docs=reconciled_docs,
        )
        for p in profiles
        if p.employee_id in flagship_ids
    ]

    offline_path = tmp_path / "offline_features.parquet"
    db_path = tmp_path / "ld_operational.db"
    materialize_offline_features(vectors, output_path=offline_path)
    write_online_features(vectors, db_path=db_path)

    for emp_id in flagship_ids:
        parity = verify_offline_online_parity(
            emp_id, offline_path=offline_path, online_db_path=db_path
        )
        assert parity["employee_id"] == emp_id
        assert parity["max_abs_diff"] < 1e-6
        assert parity["skew_detected"] is False
        assert "jd_skill_match_score" in parity["checked_fields"]

        online_vec = get_online_features(emp_id, db_path=db_path)
        assert online_vec.employee_id == emp_id


def test_parity_check_detects_injected_skew(tmp_path: Path):
    """Parity verification flags skew_detected=True when online store drifts >= 1e-6."""
    profiles, jds_by_id, schedules_by_emp, _, _ = _load_inputs(DATA_DIR)
    priya = next(p for p in profiles if p.employee_id == "EMP-2042")
    vec = compute_features(
        priya, jds_by_id[priya.target_jd_id], schedules_by_emp["EMP-2042"]
    )

    offline_path = tmp_path / "offline.parquet"
    db_path = tmp_path / "online.db"
    materialize_offline_features([vec], output_path=offline_path)
    write_online_features([vec], db_path=db_path)

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE online_features SET jd_skill_match_score = jd_skill_match_score + 0.05 WHERE employee_id = ?",
            ("EMP-2042",),
        )
        conn.commit()

    parity = verify_offline_online_parity(
        "EMP-2042", offline_path=offline_path, online_db_path=db_path
    )
    assert parity["max_abs_diff"] >= 1e-6
    assert parity["skew_detected"] is True


def test_scenario2_future_leakage_stripping_and_invariance():
    """batch_cohort.json future_* keys are stripped, logged, and never alter numeric features."""
    profiles, jds_by_id, schedules_by_emp, _, _ = _load_inputs(DATA_DIR)
    cohort = [p for p in profiles if p.employee_id.startswith("EMP-500")]
    assert len(cohort) == 3

    for profile in cohort:
        original_keys = dict(profile.raw_metadata)
        vec = compute_features(
            profile=profile,
            target_jd=jds_by_id[profile.target_jd_id],
            schedule=schedules_by_emp[profile.employee_id],
        )
        expected_stripped = sorted(k for k in original_keys if k.startswith("future_"))
        assert vec.excluded_future_outcome_fields == expected_stripped
        assert len(vec.excluded_future_outcome_fields) >= 2
        # Original input model must remain unmodified
        assert profile.raw_metadata == original_keys

        # Mutating future_* values must produce identical numeric features
        altered = profile.model_copy(deep=True)
        for key in expected_stripped:
            altered.raw_metadata[key] = 0.0 if isinstance(altered.raw_metadata[key], float) else "REJECTED"
        vec_altered = compute_features(
            profile=altered,
            target_jd=jds_by_id[altered.target_jd_id],
            schedule=schedules_by_emp[altered.employee_id],
        )
        assert vec.jd_skill_match_score == vec_altered.jd_skill_match_score
        assert vec.promotion_readiness_gap == vec_altered.promotion_readiness_gap
        assert vec.critical_skill_gap_count == vec_altered.critical_skill_gap_count


def test_point_in_time_future_schedule_raises_value_error():
    """Schedule timestamp newer than profile.as_of_timestamp triggers point-in-time ValueError."""
    profiles, _, schedules_by_emp, _, _ = _load_inputs(DATA_DIR)
    priya = next(p for p in profiles if p.employee_id == "EMP-2042")
    future_sched = schedules_by_emp["EMP-2042"].model_copy(
        update={"as_of_timestamp": priya.as_of_timestamp + timedelta(minutes=1)}
    )
    with pytest.raises(ValueError, match="Point-in-time leakage"):
        strip_future_leakage(priya, future_sched)


def test_scenario3_hitl_and_fairness_guards():
    """HITL blocks automated decisions/invalid roles; fairness audit verifies shift/leave neutralization."""
    profiles, jds_by_id, schedules_by_emp, _, reconciled_docs = _load_inputs(DATA_DIR)
    vectors = [
        compute_features(
            profile=p,
            target_jd=jds_by_id[p.target_jd_id],
            schedule=schedules_by_emp[p.employee_id],
            reconciled_docs=reconciled_docs,
        )
        for p in profiles
    ]

    priya_vec = next(v for v in vectors if v.employee_id == "EMP-2042")
    dummy_plan = LearningPlan(
        plan_id="PLAN-2042",
        employee_id="EMP-2042",
        track=JourneyTrack.PROMOTION,
        generated_at=priya_vec.as_of_timestamp,
        weekly_bandwidth_hours=priya_vec.weekly_available_hours,
        rationale_summary="Promotion readiness plan",
    )

    with pytest.raises(PermissionError, match="HITL Violation"):
        validate_hitl_action(dummy_plan, "AUTO_APPROVE_PROMOTION", None)

    with pytest.raises(PermissionError, match="HITL Violation"):
        validate_hitl_action(dummy_plan, "AUTO_FAIL_PROBATION", GovernanceRole.MANAGER)

    with pytest.raises(PermissionError, match="HITL Violation"):
        validate_hitl_action(dummy_plan, "APPROVE_PLAN", GovernanceRole.EMPLOYEE)

    assert validate_hitl_action(dummy_plan, "APPROVE_PLAN", GovernanceRole.MANAGER) is True
    assert validate_hitl_action(dummy_plan, "APPROVE_PLAN", GovernanceRole.LD_PARTNER) is True

    fairness = run_fairness_parity_check(vectors, schedules_by_emp)
    assert fairness["regular_count"] >= 2
    assert fairness["shift_or_leave_count"] >= 3
    assert fairness["passed"] is True

    # Counterfactual check: adding rotational shift + leave must not alter fitment/readiness
    priya_profile = next(p for p in profiles if p.employee_id == "EMP-2042")
    shifted_sched = ScheduleFeed(
        employee_id="EMP-2042",
        as_of_timestamp=schedules_by_emp["EMP-2042"].as_of_timestamp,
        base_weekly_learning_hours=6.0,
        rotational_shift_flag=True,
        approved_leave_days=12,
        high_load_windows=schedules_by_emp["EMP-2042"].high_load_windows,
        effective_weekly_hours=4.0,
    )
    shifted_vec = compute_features(
        priya_profile, jds_by_id[priya_profile.target_jd_id], shifted_sched, reconciled_docs
    )
    assert shifted_vec.jd_skill_match_score == priya_vec.jd_skill_match_score
    assert shifted_vec.promotion_readiness_gap == priya_vec.promotion_readiness_gap
    assert (
        shifted_vec.interview_or_appraisal_gap_severity
        == priya_vec.interview_or_appraisal_gap_severity
    )
    assert set(shifted_vec.fairness_neutralized_fields) == {
        "rotational_shift_flag",
        "approved_leave_days",
    }


def test_week1_unsaid_and_reconciled_docs_and_registry():
    """Verify week1_unsaid_delta_score, reconciled_docs union, and feature_registry.json."""
    profiles, jds_by_id, schedules_by_emp, _, _ = _load_inputs(DATA_DIR)
    aarav = next(p for p in profiles if p.employee_id == "EMP-1001")
    kt_doc = UnstructuredDoc(
        doc_id="DOC-1001-KT",
        employee_id="EMP-1001",
        track=JourneyTrack.ONBOARDING,
        doc_type="week1_kt_transcript",
        source_system="slack_kt_export",
        captured_at=aarav.as_of_timestamp,
        title="Week-1 KT Transcript",
        content="finops_dp_ prefix and Monday CAB sign-off",
        extracted_skills=["apache_airflow", "week1_unsaid_ops"],
        reconciled_jd_id="JD-DE-L2",
    )
    vec = compute_features(
        aarav, jds_by_id[aarav.target_jd_id], schedules_by_emp["EMP-1001"], [kt_doc]
    )
    assert vec.week1_unsaid_delta_score > 0.0
    assert "week1_unsaid_ops" in vec.missing_skills
    assert vec.upcoming_high_load_days == 5

    registry_path = Path(__file__).resolve().parent / "feature_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registered_names = {f["name"] for f in registry["features"]}
    assert {
        "jd_skill_match_score",
        "critical_skill_gap_count",
        "promotion_readiness_gap",
        "excluded_future_outcome_fields",
        "fairness_neutralized_fields",
        "missing_skills",
    }.issubset(registered_names)


def test_case2_e2e_demo_runs(tmp_path: Path):
    """End-to-end Case 2 demo script completes with zero skew and HITL/fairness passing."""
    result = run_case2_e2e_demo(
        data_dir=DATA_DIR,
        offline_path=tmp_path / "offline.parquet",
        online_db_path=tmp_path / "online.db",
    )
    assert result["parity_results"]["EMP-2042"]["skew_detected"] is False
    assert result["fairness_report"]["passed"] is True
    assert result["hitl_check"]["auto_approve_blocked"] is True
    assert result["hitl_check"]["manager_review_allowed"] is True
