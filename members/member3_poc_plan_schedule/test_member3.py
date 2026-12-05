"""Acceptance tests for Member 3: Prerequisite DAG Plan, SME Rubrics & Dynamic Schedule Engine."""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    EvaluationRubric,
    FeatureVector,
    GovernanceRole,
    JourneyTrack,
    LearningModule,
    ScheduleDisruptionEvent,
)
from members.member3_poc_plan_schedule.case3_e2e_demo import run_case3_and_all_disruptions
from members.member3_poc_plan_schedule.plan_generator import (
    generate_learning_plan,
    topological_sort_modules,
)
from members.member3_poc_plan_schedule.schedule_engine import apply_schedule_disruption


def _load_modules() -> list[LearningModule]:
    raw = json.loads(
        (REPO_ROOT / "data" / "catalogues" / "learning_modules.json").read_text(encoding="utf-8")
    )["learning_modules"]
    return [LearningModule(**m) for m in raw]


def test_scenario1_prerequisite_dag_ordering_case3_rohan():
    modules = _load_modules()
    fv = FeatureVector(
        employee_id="EMP-3088",
        track=JourneyTrack.WORKSTACK_POC,
        as_of_timestamp=datetime.now(timezone.utc),
        jd_skill_match_score=0.42,
        critical_skill_gap_count=5,
        interview_or_appraisal_gap_severity=0.2,
        week1_unsaid_delta_score=0.0,
        promotion_readiness_gap=0.0,
        workstack_delta_score=0.58,
        ramp_up_urgency_score=0.95,
        weekly_available_hours=8.0,
        upcoming_high_load_days=1,
        missing_skills=[
            "python",
            "fastapi",
            "vector_databases",
            "rag_evaluation",
            "llm_rag_governance",
            "docker_deployment",
        ],
    )
    plan = generate_learning_plan(fv, modules, start_date=date(2026, 12, 1))
    order = [m.module_id for m in plan.modules]

    assert order.index("MOD-POC-01") < order.index("MOD-POC-02")
    assert order.index("MOD-GOV-DPDP") < order.index("MOD-PRM-02")
    assert order.index("MOD-POC-02") < order.index("MOD-POC-03")
    assert order.index("MOD-PRM-02") < order.index("MOD-POC-03")


def test_cycle_detection_in_dag_raises_value_error():
    rubric = EvaluationRubric(
        rubric_id="R1",
        module_id="M1",
        hands_on_deliverable="Task",
        pass_threshold_score=4.0,
        reviewer_role=GovernanceRole.SME_ASSESSOR,
    )
    m1 = LearningModule(
        module_id="M1",
        title="M1",
        track_tags=[JourneyTrack.ONBOARDING],
        skills_covered=["python"],
        prerequisites=["M2"],
        duration_hours=2.0,
        difficulty="Intermediate",
        rubric=rubric,
    )
    m2 = LearningModule(
        module_id="M2",
        title="M2",
        track_tags=[JourneyTrack.ONBOARDING],
        skills_covered=["sql"],
        prerequisites=["M1"],
        duration_hours=2.0,
        difficulty="Intermediate",
        rubric=rubric.model_copy(update={"module_id": "M2", "rubric_id": "R2"}),
    )
    with pytest.raises(ValueError, match="Cycle"):
        topological_sort_modules([m1, m2], {"M1": m1, "M2": m2})


def test_scenario2_evaluation_rubrics_and_hitl_attached(tmp_path: Path):
    out = run_case3_and_all_disruptions(db_path=tmp_path / "oltp.db")
    for plan in out["v1_plans"]:
        assert plan.hitl_approval_required is True
        assert len(plan.modules) >= 3
        for item in plan.modules:
            assert item.rubric.hands_on_deliverable
            assert item.rubric.pass_threshold_score >= 4.0
            assert item.rubric.reviewer_role in set(GovernanceRole)
            assert item.hitl_signoff_status == "PENDING_HUMAN_REVIEW"


def test_scenario3_live_disruption_crunch_preserves_prereqs_and_persists_versions(tmp_path: Path):
    modules = _load_modules()
    db_path = tmp_path / "oltp.db"
    fv = FeatureVector(
        employee_id="EMP-1001",
        track=JourneyTrack.ONBOARDING,
        as_of_timestamp=datetime.now(timezone.utc),
        jd_skill_match_score=0.68,
        critical_skill_gap_count=4,
        interview_or_appraisal_gap_severity=0.4,
        week1_unsaid_delta_score=0.75,
        promotion_readiness_gap=0.0,
        workstack_delta_score=0.0,
        ramp_up_urgency_score=0.0,
        weekly_available_hours=6.0,
        upcoming_high_load_days=5,
        missing_skills=["apache_airflow", "feature_store", "kubernetes_observability", "dpdp_data_governance", "week1_unsaid_ops"],
    )
    v1 = generate_learning_plan(fv, modules, start_date=date(2026, 12, 1))
    evt = ScheduleDisruptionEvent(
        event_id="EVT-CRUNCH-1001",
        employee_id="EMP-1001",
        event_type="release_crunch",
        occurred_at=datetime.now(timezone.utc),
        start_date=date(2026, 12, 7),
        end_date=date(2026, 12, 21),
        new_weekly_learning_hours=1.5,
        reason="Two-week release crunch",
    )

    v2, diff = apply_schedule_disruption(v1, evt, modules, db_path=db_path)
    assert v2.plan_version == 2
    assert diff.from_version == 1 and diff.to_version == 2
    assert diff.prerequisites_preserved is True
    assert any(s["delta_days"] > 0 for s in diff.module_shifts)

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT plan_version, is_active FROM learning_plans WHERE employee_id='EMP-1001' ORDER BY plan_version"
        ).fetchall()
    assert rows == [(1, 0), (2, 1)]
