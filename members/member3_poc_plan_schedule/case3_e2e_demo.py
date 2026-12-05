"""Case 3 (Rohan Kulkarni PoC Shift) & All-Cases Before/After Disruption Walkthrough (Member 3)."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    FeatureVector,
    JourneyTrack,
    LearningModule,
    ScheduleDisruptionEvent,
)
from members.member3_poc_plan_schedule.plan_generator import generate_learning_plan
from members.member3_poc_plan_schedule.rubric_mapper import format_plan_comparison_table
from members.member3_poc_plan_schedule.schedule_engine import apply_schedule_disruption


def run_case3_and_all_disruptions(db_path: Path | None = None) -> dict[str, Any]:
    """Generate v1 plans for Cases 1-3, apply disruption events, and return comparison table."""
    modules_raw = json.loads(
        (REPO_ROOT / "data" / "catalogues" / "learning_modules.json").read_text(encoding="utf-8")
    )["learning_modules"]
    modules = [LearningModule(**m) for m in modules_raw]

    events_raw = json.loads(
        (REPO_ROOT / "data" / "schedules" / "schedule_disruption_events.json").read_text(encoding="utf-8")
    )["disruption_events"]
    events = {e["employee_id"]: ScheduleDisruptionEvent(**e) for e in events_raw}

    now = datetime.now(timezone.utc)
    sample_vectors = [
        FeatureVector(
            employee_id="EMP-1001",
            track=JourneyTrack.ONBOARDING,
            as_of_timestamp=now,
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
        ),
        FeatureVector(
            employee_id="EMP-2042",
            track=JourneyTrack.PROMOTION,
            as_of_timestamp=now,
            jd_skill_match_score=0.71,
            critical_skill_gap_count=4,
            interview_or_appraisal_gap_severity=0.45,
            week1_unsaid_delta_score=0.0,
            promotion_readiness_gap=0.29,
            workstack_delta_score=0.0,
            ramp_up_urgency_score=0.0,
            weekly_available_hours=6.0,
            upcoming_high_load_days=4,
            missing_skills=["system_architecture_tradeoffs", "multi_region_dr_finops", "llm_rag_governance", "executive_stakeholder_comms", "dpdp_data_governance"],
        ),
        FeatureVector(
            employee_id="EMP-3088",
            track=JourneyTrack.WORKSTACK_POC,
            as_of_timestamp=now,
            jd_skill_match_score=0.42,
            critical_skill_gap_count=5,
            interview_or_appraisal_gap_severity=0.2,
            week1_unsaid_delta_score=0.0,
            promotion_readiness_gap=0.0,
            workstack_delta_score=0.58,
            ramp_up_urgency_score=0.95,
            weekly_available_hours=8.0,
            upcoming_high_load_days=1,
            missing_skills=["python", "fastapi", "vector_databases", "rag_evaluation", "llm_rag_governance", "docker_deployment"],
        ),
    ]

    v1_plans = [generate_learning_plan(fv, modules, start_date=date(2026, 12, 1)) for fv in sample_vectors]
    v2_plans = []
    diffs = []
    for p1 in v1_plans:
        p2, diff = apply_schedule_disruption(p1, events[p1.employee_id], modules, db_path=db_path)
        v2_plans.append(p2)
        diffs.append(diff)

    return {
        "v1_plans": v1_plans,
        "v2_plans": v2_plans,
        "diffs": diffs,
        "comparison_table": format_plan_comparison_table(v1_plans, v2_plans, diffs),
    }


if __name__ == "__main__":
    out = run_case3_and_all_disruptions()
    print(json.dumps(out["comparison_table"], indent=2))
